#!/usr/bin/env python3
"""Check the skill's cache against the WeaponCore, CoreParts and WeaponCore wiki sources and their upstream heads.

Usage:
  python scripts/check_wc_sync.py            # compare cache with the local clones
  python scripts/check_wc_sync.py --fetch    # clone or fast-forward the three clones first, and fetch the Workshop fork

Exit 0: in sync. Exit 1: drift (a watched file changed, or upstream has commits the cache has not seen).
On drift run scripts/Update-WcSkill.ps1 (or build_wc_cache.py), then recheck references/quirks.md and, when the
wiki or the CoreParts comments moved, references/docs-vs-source.md.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from wc_sources import (
    CACHE_FILE, COREPARTS_REPO, WATCHED_CP, WATCHED_WC, WEAPONCORE_REPO, WIKI_REPO, WORKSHOP_FORK, ensure_clone, file_hash,
    find_sources, git, git_state,
)

WORKSHOP_REMOTE = "workshop"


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
