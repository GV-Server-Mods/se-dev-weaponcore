#!/usr/bin/env python3
"""Check the skill's cache against the WeaponCore, CoreParts and WeaponCore wiki sources and their upstream heads.

Usage:
  python scripts/check_wc_sync.py            # compare cache with the local clones
  python scripts/check_wc_sync.py --fetch    # clone or fast-forward the three clones first, fetch the Workshop fork,
                                             # and ask Steam whether the installed Workshop copy is the latest

It also compares the WeaponCore that Steam installed with the fork's head: an upload can hold code that was never pushed.
A difference or an old copy is a WARNING line and does not change the exit code.

Exit 0: in sync. Exit 1: drift (a watched file changed, or upstream has commits the cache has not seen).
On drift run scripts/Update-WcSkill.ps1 (or build_wc_cache.py), then recheck references/quirks.md and, when the
wiki or the CoreParts comments moved, references/docs-vs-source.md.
"""

from __future__ import annotations

import argparse
import io
import json
import subprocess
import sys
import tarfile
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from wc_sources import (
    CACHE_FILE, COREPARTS_REPO, WATCHED_CP, WATCHED_WC, WC_WORKSHOP_ID, WEAPONCORE_REPO, WIKI_REPO, WORKSHOP_FORK,
    WorkshopCopy, ensure_clone, file_hash, find_sources, find_workshop_copy, git, git_state,
)

WORKSHOP_REMOTE = "workshop"
MOD_CODE = "Data/Scripts"
STEAM_DETAILS_URL = "https://api.steampowered.com/ISteamRemoteStorage/GetPublishedFileDetails/v1/"
STEAM_TIMEOUT = 10.0
MAX_LISTED = 12


@dataclass
class RepoCheck:
    label: str
    root: Path
    cached_sha: str
    cached_hashes: dict[str, str]
    watched: list[Path]


def ensure_workshop_remote(wc_root: Path) -> None:
    remotes = git(wc_root, "remote").split()
    if WORKSHOP_REMOTE not in remotes:
        git(wc_root, "remote", "add", WORKSHOP_REMOTE, WORKSHOP_FORK)
    git(wc_root, "fetch", "--quiet", WORKSHOP_REMOTE)


def ref_exists(root: Path, ref: str) -> bool:
    result = subprocess.run(["git", "-C", str(root), "rev-parse", "--verify", "--quiet", ref], capture_output=True)
    return result.returncode == 0


def commits_between(root: Path, old: str, new: str, paths: list[Path]) -> list[str]:
    try:
        out = git(root, "log", "--format=%h %cs %s", f"{old}..{new}", "--", *[p.as_posix() for p in paths])
    except subprocess.CalledProcessError:
        return [f"(cannot compare {old[:7]}..{new}: cached commit missing from this clone)"]
    return [line for line in out.splitlines() if line]


def check_repo(check: RepoCheck) -> list[str]:
    problems: list[str] = []
    if not (check.root / ".git").exists():
        return [f"{check.label}: no clone at {check.root} (run with --fetch)"]
    head = git_state(check.root)
    for rel in check.watched:
        path = check.root / rel
        key = rel.as_posix()
        if not path.exists():
            problems.append(f"{check.label}: watched file missing: {key}")
        elif check.cached_hashes.get(key) != file_hash(path):
            problems.append(f"{check.label}: {key} changed since the cache ({check.cached_sha[:7]} -> {head.sha[:7]})")
    upstream = "origin/HEAD" if ref_exists(check.root, "origin/HEAD") else "origin/master"
    for line in commits_between(check.root, check.cached_sha, upstream, []):
        problems.append(f"{check.label}: upstream commit not in cache: {line}")
    return problems


def workshop_report(wc_root: Path, cached_sha: str) -> list[str]:
    """The Workshop build comes from the fork; list fork-only commits that touch watched files (informational)."""
    ref = f"{WORKSHOP_REMOTE}/master"
    if not ref_exists(wc_root, ref):
        return [f"Workshop fork: no '{WORKSHOP_REMOTE}' remote fetched (run with --fetch)"]
    lines = commits_between(wc_root, cached_sha, ref, WATCHED_WC)
    head = git_state(wc_root, ref)
    info = [f"Workshop fork head {head.sha[:7]} ({head.date}): {head.subject}"]
    info += [f"  fork commit touching definitions/API: {line}" for line in lines]
    return info


def utc(timestamp: int) -> str:
    return datetime.fromtimestamp(timestamp, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def code_at(root: Path, ref: str) -> dict[str, bytes]:
    """The mod's C# files at a commit, by path, with LF line endings."""
    archive = subprocess.run(["git", "-C", str(root), "archive", ref, MOD_CODE], capture_output=True, check=True).stdout
    files: dict[str, bytes] = {}
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        for member in tar.getmembers():
            data = tar.extractfile(member) if member.name.endswith(".cs") else None
            if data is not None:
                files[member.name] = data.read().replace(b"\r\n", b"\n")
    return files


def code_in(root: Path) -> dict[str, bytes]:
    return {path.relative_to(root).as_posix(): path.read_bytes().replace(b"\r\n", b"\n")
            for path in (root / MOD_CODE).rglob("*.cs")}


def compare_installed(wc_root: Path, copy: WorkshopCopy) -> list[str]:
    """Compare the installed Workshop code with the fork's head."""
    ref = f"{WORKSHOP_REMOTE}/master"
    if not ref_exists(wc_root, ref):
        return []
    pushed, installed = code_at(wc_root, ref), code_in(copy.root)
    head = git_state(wc_root, ref).sha[:7]
    uploaded = f"uploaded {utc(copy.updated)}" if copy.updated else "upload time unknown"
    differ = sorted(name for name in pushed.keys() | installed.keys() if pushed.get(name) != installed.get(name))
    if not differ:
        return [f"Installed Workshop copy ({uploaded}): same code as fork head {head}."]
    lines = [f"WARNING: installed Workshop copy ({uploaded}) differs from fork head {head} in {len(differ)} file(s). "
             f"Players run the installed code, so read these in {copy.root}:"]
    lines += [f"  {name}" for name in differ[:MAX_LISTED]]
    if len(differ) > MAX_LISTED:
        lines.append(f"  and {len(differ) - MAX_LISTED} more")
    return lines


def latest_upload_time() -> int:
    form = urllib.parse.urlencode({"itemcount": 1, "publishedfileids[0]": WC_WORKSHOP_ID}).encode()
    with urllib.request.urlopen(STEAM_DETAILS_URL, data=form, timeout=STEAM_TIMEOUT) as response:
        details = json.load(response)["response"]["publishedfiledetails"][0]
    return int(details["time_updated"])


def age_report(installed: int, latest: int) -> list[str]:
    if not installed or installed >= latest:
        return []
    return [f"WARNING: the installed Workshop copy ({utc(installed)}) is older than the latest upload ({utc(latest)}). "
            "Let Steam update it before testing; local tests run the old code."]


def installed_report(wc_root: Path, ask_steam: bool) -> list[str]:
    copy = find_workshop_copy()
    if copy is None:
        return ["Installed Workshop copy: none found (set WEAPONCORE_WORKSHOP to its folder to compare it)."]
    lines = compare_installed(wc_root, copy)
    if not ask_steam:
        return lines
    try:
        return lines + age_report(copy.updated, latest_upload_time())
    except (urllib.error.URLError, TimeoutError) as error:
        return lines + [f"Could not ask Steam for the latest upload time: {error}"]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--weaponcore", help="WeaponCore clone (default: $WEAPONCORE_SRC or ~/.se-dev/weaponcore/WeaponCore)")
    parser.add_argument("--coreparts", help="CoreParts clone (default: $COREPARTS_SRC or ~/.se-dev/weaponcore/CoreParts)")
    parser.add_argument("--wiki", help="WeaponCore wiki clone (default: $WEAPONCORE_WIKI or ~/.se-dev/weaponcore/WeaponCore.wiki)")
    parser.add_argument("--fetch", action="store_true", help="clone or fast-forward the repos and fetch the Workshop fork")
    args = parser.parse_args()

    sources = find_sources(args.weaponcore, args.coreparts, args.wiki)
    if args.fetch:
        ensure_clone(WEAPONCORE_REPO, sources.weaponcore)
        ensure_clone(COREPARTS_REPO, sources.coreparts)
        ensure_clone(WIKI_REPO, sources.wiki)
        ensure_workshop_remote(sources.weaponcore)
    cache = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    meta = cache["metadata"]
    checks = [
        RepoCheck("WeaponCore", sources.weaponcore, meta["weaponcore"]["sha"], meta["weaponcore"]["hashes"], WATCHED_WC),
        RepoCheck("CoreParts", sources.coreparts, meta["coreparts"]["sha"], meta["coreparts"]["hashes"], WATCHED_CP),
    ]
    if "wiki" in meta:
        checks.append(RepoCheck("WeaponCore wiki", sources.wiki, meta["wiki"]["sha"], {}, []))
    problems: list[str] = []
    for check in checks:
        problems += check_repo(check)
    print(f"Cache: WeaponCore {meta['weaponcore']['sha'][:7]} ({meta['weaponcore']['date']}), "
          f"CoreParts {meta['coreparts']['sha'][:7]} ({meta['coreparts']['date']}).")
    if (sources.weaponcore / ".git").exists():
        for line in workshop_report(sources.weaponcore, meta["weaponcore"]["sha"]):
            print(line)
        for line in installed_report(sources.weaponcore, args.fetch):
            print(line)
    if not problems:
        print("In sync.")
        return 0
    print("DRIFT:")
    for p in problems:
        print(f"  {p}")
    print("Next: run scripts/Update-WcSkill.ps1, then recheck references/quirks.md against the new commits"
          " and references/docs-vs-source.md for the comments and wiki pages the rebuild reports as changed.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
