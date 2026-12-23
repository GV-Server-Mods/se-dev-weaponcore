#!/usr/bin/env python3
"""Locate the WeaponCore, CoreParts and wiki clones and the installed Workshop copy, and read their state."""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import sys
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

SE_APP_ID = "244850"
WC_WORKSHOP_ID = "3154371364"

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


@dataclass
class WorkshopCopy:
    root: Path
    updated: int  # Unix time of the installed upload; 0 when Steam's record is missing


def steam_root() -> Path | None:
    if sys.platform == "win32":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
                return Path(winreg.QueryValueEx(key, "SteamPath")[0])
        except FileNotFoundError:
            return None
    candidates = [Path.home() / ".steam/steam", Path.home() / ".local/share/Steam"]
    return next((path for path in candidates if path.exists()), None)


def steam_libraries(root: Path) -> list[Path]:
    listing = root / "steamapps" / "libraryfolders.vdf"
    if not listing.exists():
        return [root]
    paths = re.findall(r'"path"\s+"([^"]+)"', listing.read_text(encoding="utf-8"))
    return [Path(path.replace("\\\\", "\\")) for path in paths]


def installed_update_time(workshop_dir: Path) -> int:
    record = workshop_dir / f"appworkshop_{SE_APP_ID}.acf"
    if not record.exists():
        return 0
    match = re.search(rf'"{WC_WORKSHOP_ID}"\s*{{[^}}]*?"timeupdated"\s+"(\d+)"', record.read_text(encoding="utf-8"))
    return int(match.group(1)) if match else 0


def find_workshop_copy() -> WorkshopCopy | None:
    """WeaponCore as Steam installed it: WEAPONCORE_WORKSHOP, else the first Steam library that holds it."""
    override = os.environ.get("WEAPONCORE_WORKSHOP")
    if override:
        root = Path(override)
        return WorkshopCopy(root, installed_update_time(root.parent.parent.parent))
    steam = steam_root()
    for library in steam_libraries(steam) if steam else []:
        workshop_dir = library / "steamapps" / "workshop"
        root = workshop_dir / "content" / SE_APP_ID / WC_WORKSHOP_ID
        if root.exists():
            return WorkshopCopy(root, installed_update_time(workshop_dir))
    return None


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
