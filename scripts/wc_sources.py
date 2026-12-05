#!/usr/bin/env python3
"""Locate the WeaponCore, CoreParts and WeaponCore wiki clones and read their git state."""

from __future__ import annotations

import hashlib
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
CACHE_FILE = SKILL_ROOT / "scripts" / "wc_definition_cache.json"
NOTES_FILE = SKILL_ROOT / "scripts" / "wc_field_notes.txt"
FIELDS_DOC = SKILL_ROOT / "references" / "definition_fields.md"
FIELDS_DIR = SKILL_ROOT / "references" / "definition_fields"
COVERAGE_DOC = SKILL_ROOT / "references" / "docs-vs-source" / "coverage.md"
API_DOC = SKILL_ROOT / "references" / "api_methods.md"

DEFAULT_HOME = Path.home() / ".se-dev" / "weaponcore"

WEAPONCORE_REPO = "https://github.com/Ash-LikeSnow/WeaponCore.git"
COREPARTS_REPO = "https://github.com/Ash-LikeSnow/CoreParts.git"
WORKSHOP_FORK = "https://github.com/BDCarrillo/WeaponCore.git"
WIKI_REPO = "https://github.com/Ash-LikeSnow/WeaponCore.wiki.git"

WC_SCRIPTS = Path("Data/Scripts/CoreSystems")
WC_DEFS = WC_SCRIPTS / "Definitions/CoreDefinitions.cs"
WC_API_BASE = WC_SCRIPTS / "Api/CoreSystemsApiBase.cs"
WC_API_PB = WC_SCRIPTS / "Api/CoreSystemsPbApi.cs"
WC_API_DEFS = WC_SCRIPTS / "Api/CoreSystemsApiDefs.cs"
CP_SCRIPTS = Path("Data/Scripts/CoreParts")
CP_STRUCTURE = CP_SCRIPTS / "script/Structure.cs"

# Files whose change means the cache or the quirks need a recheck.
WATCHED_WC = [WC_DEFS, WC_API_BASE, WC_API_PB, WC_API_DEFS]
WATCHED_CP = [CP_STRUCTURE, CP_SCRIPTS / "script/PartCompile.cs", CP_SCRIPTS / "script/Slave.cs"]


@dataclass
class SourcePaths:
    weaponcore: Path
    coreparts: Path
    wiki: Path


@dataclass
class GitState:
    sha: str
    date: str
    subject: str


def find_sources(weaponcore: str | None, coreparts: str | None, wiki: str | None = None) -> SourcePaths:
    """Resolve the clones from arguments, then WEAPONCORE_SRC/COREPARTS_SRC/WEAPONCORE_WIKI, then ~/.se-dev/weaponcore."""
    home = Path(os.environ.get("WEAPONCORE_HOME", DEFAULT_HOME))
    wc = Path(weaponcore or os.environ.get("WEAPONCORE_SRC") or home / "WeaponCore")
    cp = Path(coreparts or os.environ.get("COREPARTS_SRC") or home / "CoreParts")
    wk = Path(wiki or os.environ.get("WEAPONCORE_WIKI") or home / "WeaponCore.wiki")
    return SourcePaths(wc, cp, wk)


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True)
    return result.stdout.strip()


def git_state(repo: Path, ref: str = "HEAD") -> GitState:
    out = git(repo, "log", "-1", "--format=%H%x09%cs%x09%s", ref)
    sha, date, subject = out.split("\t", 2)
    return GitState(sha, date, subject)


def file_hash(path: Path) -> str:
    data = path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()[:16]


def ensure_clone(url: str, dest: Path) -> None:
    """Clone `url` into `dest` if missing, else fast-forward it."""
    if not (dest / ".git").exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "clone", "--quiet", url, str(dest)], check=True)
        return
    subprocess.run(["git", "-C", str(dest), "pull", "--ff-only", "--quiet"], check=True)
