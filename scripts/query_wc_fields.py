#!/usr/bin/env python3
"""Look up CoreParts definition fields in the cache: type, ProtoMember number, default, description, read sites,
and where the CoreParts comments or the WeaponCore wiki describe the field wrongly.

Usage:
  python scripts/query_wc_fields.py RotateRate            # every field with that name
  python scripts/query_wc_fields.py --type HardwareDef    # all fields of one struct
  python scripts/query_wc_fields.py --search "orbit"      # fields whose name or description matches
  python scripts/query_wc_fields.py --api GetMaxWeaponRange
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass

from build_wc_cache import Notes
from wc_sources import CACHE_FILE, NOTES_FILE


@dataclass
class FieldHit:
    qname: str
    field: dict
    note: str
    paths: list[str]
    documented: str


def load() -> tuple[dict, Notes]:
    if not CACHE_FILE.exists():
        sys.exit(f"No cache at {CACHE_FILE}; run scripts/build_wc_cache.py first.")
    return json.loads(CACHE_FILE.read_text(encoding="utf-8")), Notes.load(NOTES_FILE)


def all_fields(cache: dict, notes: Notes) -> list[FieldHit]:
    hits: list[FieldHit] = []
    for qname, info in cache["types"].items():
        for f in info.get("fields", []):
            key = f"{qname}.{f['name']}"
            hits.append(FieldHit(qname, f, notes.fields.get(key, "(undocumented)"), cache["paths"].get(qname, []),
                                 notes.documented.get(key, "")))
    return hits


def print_field(hit: FieldHit) -> None:
    f = hit.field
    flags = []
    if f.get("commented_out"):
        flags.append("COMMENTED OUT in WeaponCore: never read")
    if f.get("deprecated"):
        flags.append("deprecated")
    print(f"{hit.qname}.{f['name']}  [{f['type']}, #{f['proto']}, default {f['default']}]" + (f"  ({'; '.join(flags)})" if flags else ""))
    for path in hit.paths[:2]:
        print(f"  path: {path}.{f['name']}")
    if f.get("template") is not None:
        print(f"  template: {f['template']}")
    print(f"  {hit.note}")
    if hit.documented:
        print(f"  documented as: {hit.documented} (references/docs-vs-source.md)")
    sites = f.get("read_sites") or []
    if sites:
        print(f"  read in WeaponCore: {', '.join(sites[:6])}" + (" ..." if len(sites) > 6 else ""))
    elif f.get("reads") == 0:
        print("  no read site found by name (it may be read through a cached constant)")
    print()


def print_api(cache: dict, notes: Notes, name: str) -> int:
    found = [m for m in cache["api"] if m["name"].lower() == name.lower()]
    for m in found:
        print(f"[{m['api']}] {m['returns']} {m['name']}({m['params']})  {m['file']}:{m['line']}")
        note = notes.api.get(m["name"])
        if note:
            print(f"  {note}")
    return 0 if found else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("name", nargs="?", help="field name (case-insensitive)")
    parser.add_argument("--type", help="struct short or qualified name")
    parser.add_argument("--search", help="substring of a field name or description")
    parser.add_argument("--api", help="API method name")
    args = parser.parse_args()
    cache, notes = load()
    if args.api:
        return print_api(cache, notes, args.api)
    hits = all_fields(cache, notes)
    if args.name:
        hits = [h for h in hits if h.field["name"].lower() == args.name.lower()]
    if args.type:
        wanted = args.type.lower()
        hits = [h for h in hits if h.qname.lower() == wanted or h.qname.lower().endswith("." + wanted)]
    if args.search:
        needle = args.search.lower()
        hits = [h for h in hits if needle in h.field["name"].lower() or needle in h.note.lower()]
    if not (args.name or args.type or args.search):
        parser.print_help()
        return 2
    for hit in hits:
        print_field(hit)
    meta = cache["metadata"]
    print(f"{len(hits)} field(s). Cache: WeaponCore {meta['weaponcore']['sha'][:7]}, CoreParts {meta['coreparts']['sha'][:7]}.")
    return 0 if hits else 1


if __name__ == "__main__":
    sys.exit(main())
