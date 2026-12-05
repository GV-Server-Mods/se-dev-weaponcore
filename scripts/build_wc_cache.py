#!/usr/bin/env python3
"""Rebuild the field cache and the generated references from WeaponCore and CoreParts source.

Usage:
  python scripts/build_wc_cache.py [--weaponcore DIR] [--coreparts DIR]
  python scripts/build_wc_cache.py --check     # exit 1 if a generated file would change
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from cs_schema import (
    ROOT_TYPES, ListNode, ObjNode, Raw, Schema, TypeInfo, Value, base_type, is_array,
    parse_definition_files, parse_schema,
)
from wc_sources import (
    API_DOC, CACHE_FILE, CP_SCRIPTS, CP_STRUCTURE, FIELDS_DOC, NOTES_FILE, WATCHED_CP, WATCHED_WC,
    WC_API_BASE, WC_API_PB, WC_DEFS, WC_SCRIPTS, SourcePaths, file_hash, find_sources, git_state,
)

NUMERIC = {"int", "uint", "float", "double", "long", "ulong", "short", "byte"}
API_METHOD_RE = re.compile(r"^\s*public\s+(?!class|struct|enum|partial|readonly|event|delegate)([\w<>\[\],.?\s]+?)\s+(\w+)\s*\(([^)]*)\)?")
READ_RE = re.compile(r"\.([A-Z]\w*)\b")
READ_EXCLUDE = ("Definitions/CoreDefinitions.cs", "Api/", "Coreparts/Definitions/", "Coreparts/AutoConverter.cs")


@dataclass
class Notes:
    fields: dict[str, str]
    types: dict[str, str]
    api: dict[str, str]

    @classmethod
    def load(cls, path: Path) -> "Notes":
        """Read `[section]` headers and `Key :: text` lines; `#` lines are comments."""
        notes = cls({}, {}, {})
        if not path.exists():
            return notes
        section: dict[str, str] = notes.fields
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("[") and line.endswith("]"):
                section = {"[fields]": notes.fields, "[types]": notes.types, "[api]": notes.api}[line]
                continue
            key, _, text = line.partition(" :: ")
            section[key.strip()] = text.strip()
        return notes


def default_for(schema: Schema, scope: str, type_name: str) -> str:
    """Value a field has when the definition leaves it out (C# default, sent as nothing)."""
    if is_array(type_name) or "<" in type_name or type_name == "string":
        return "null"
    if type_name == "bool":
        return "false"
    if type_name in NUMERIC:
        return "0"
    qname = schema.resolve(scope, type_name)
    if qname and schema.types[qname].kind == "enum":
        members = schema.types[qname].enum_members
        zero = [n for n, v in members if v == 0]
        return zero[0] if zero else "0"
    return "zeroed"


def compare_schemas(wc: Schema, cp: Schema) -> list[dict]:
    """Fields and enum values where the CoreParts template and WeaponCore disagree."""
    out: list[dict] = []
    for qname in sorted(set(wc.types) | set(cp.types)):
        w = wc.types.get(qname)
        c = cp.types.get(qname)
        if w is None or c is None:
            out.append({"type": qname, "kind": "type-missing", "weaponcore": bool(w), "coreparts": bool(c)})
            continue
        if w.kind == "enum":
            out.extend(compare_enums(w, c))
        else:
            out.extend(compare_fields(w, c))
    return out


def compare_enums(w: TypeInfo, c: TypeInfo) -> list[dict]:
    out: list[dict] = []
    wmap = {v: n for n, v in w.enum_members}
    cmap = {v: n for n, v in c.enum_members}
    for value in sorted(set(wmap) | set(cmap)):
        if wmap.get(value) != cmap.get(value):
            out.append({"type": w.qname, "kind": "enum-value", "value": value,
                        "coreparts": cmap.get(value), "weaponcore": wmap.get(value)})
    return out


def compare_fields(w: TypeInfo, c: TypeInfo) -> list[dict]:
    out: list[dict] = []
    wmap = {f.proto: f for f in w.fields}
    cmap = {f.proto: f for f in c.fields}
    for proto in sorted(set(wmap) | set(cmap)):
        wf, cf = wmap.get(proto), cmap.get(proto)
        wdesc = describe(wf)
        cdesc = describe(cf)
        if wdesc != cdesc:
            out.append({"type": w.qname, "kind": "field", "proto": proto, "coreparts": cdesc, "weaponcore": wdesc})
    return out


def describe(f) -> str | None:
    if f is None:
        return None
    text = f"{f.type} {f.name}"
    return text + " (commented out)" if f.commented_out else text


def template_values(cp: Schema, cp_root: Path) -> dict[str, str]:
    """First value each field gets in the CoreParts example parts."""
    files = sorted(p for p in (cp_root / CP_SCRIPTS).glob("*.cs"))
    values: dict[str, str] = {}
    for member in parse_definition_files(files, cp):
        collect_values(member.value, values)
    return values


def collect_values(node: Value, values: dict[str, str]) -> None:
    if isinstance(node, ListNode):
        for item in node.items:
            collect_values(item, values)
        return
    if not isinstance(node, ObjNode) or node.type is None:
        return
    for name, child in node.fields.items():
        key = f"{node.type}.{name}"
        if isinstance(child, Raw) and key not in values:
            values[key] = child.text
        elif isinstance(child, ListNode) and key not in values and all(isinstance(i, Raw) for i in child.items):
            values[key] = "[" + ", ".join(i.text for i in child.items) + "]"
        collect_values(child, values)


def access_paths(schema: Schema) -> dict[str, list[str]]:
    """How each struct is reached from a root definition, e.g. WeaponDefinition.Ammos[].Trajectory."""
    paths: dict[str, list[str]] = defaultdict(list)
    for root in ROOT_TYPES:
        if root in schema.types:
            walk_paths(schema, root, root, paths, {root})
    return paths


def walk_paths(schema: Schema, qname: str, path: str, paths: dict[str, list[str]], seen: set[str]) -> None:
    paths[qname].append(path)
    for f in schema.types[qname].fields:
        if f.commented_out:
            continue
        child = schema.resolve(qname, f.type)
        if child is None or schema.types[child].kind == "enum" or child in seen:
            continue
        suffix = "[]" if is_array(f.type) else ""
        walk_paths(schema, child, f"{path}.{f.name}{suffix}", paths, seen | {child})


def read_sites(wc_root: Path) -> dict[str, list[str]]:
    """Where WeaponCore code reads `.Name`, per member name (excluding the definition and API files)."""
    sites: dict[str, list[str]] = defaultdict(list)
    base = wc_root / WC_SCRIPTS
    for path in sorted(base.rglob("*.cs")):
        rel = path.relative_to(base).as_posix()
        if any(rel.startswith(x) or rel == x for x in READ_EXCLUDE):
            continue
        for lineno, line in enumerate(path.read_text(encoding="utf-8-sig", errors="replace").splitlines(), 1):
            for name in set(READ_RE.findall(line)):
                sites[name].append(f"{rel}:{lineno}")
    return sites


def api_methods(wc_root: Path) -> list[dict]:
    out: list[dict] = []
    for rel, kind in ((WC_API_BASE, "mod"), (WC_API_PB, "pb")):
        path = wc_root / rel
        for lineno, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
            m = API_METHOD_RE.match(line)
            if not m or "=" in m.group(1):
                continue
            ret, name, params = m.groups()
            out.append({"api": kind, "name": name, "returns": " ".join(ret.split()),
                        "params": " ".join(params.split()), "file": rel.as_posix(), "line": lineno})
    return out


def build(sources: SourcePaths) -> dict:
    wc = parse_schema(sources.weaponcore / WC_DEFS)
    cp = parse_schema(sources.coreparts / CP_STRUCTURE)
    templates = template_values(cp, sources.coreparts)
    reads = read_sites(sources.weaponcore)
    name_owners: dict[str, int] = defaultdict(int)
    for info in wc.types.values():
        for f in info.fields:
            name_owners[f.name] += 1
    types: dict[str, dict] = {}
    for qname, info in wc.types.items():
        entry: dict = {"kind": info.kind, "line": info.line}
        if info.kind == "enum":
            entry["members"] = [[n, v] for n, v in info.enum_members]
        else:
            entry["fields"] = [field_entry(wc, qname, f, templates, reads, name_owners) for f in info.fields]
        types[qname] = entry
    wc_git = git_state(sources.weaponcore)
    cp_git = git_state(sources.coreparts)
    return {
        "metadata": {
            "generated_at": date.today().isoformat(),
            "weaponcore": {"repo": "Ash-LikeSnow/WeaponCore", **wc_git.__dict__,
                           "hashes": {p.as_posix(): file_hash(sources.weaponcore / p) for p in WATCHED_WC}},
            "coreparts": {"repo": "Ash-LikeSnow/CoreParts", **cp_git.__dict__,
                          "hashes": {p.as_posix(): file_hash(sources.coreparts / p) for p in WATCHED_CP}},
            "field_count": sum(len([f for f in i.fields if not f.commented_out]) for i in wc.types.values()),
            "type_count": len(wc.types),
        },
        "types": types,
        "paths": access_paths(wc),
        "mismatches": compare_schemas(wc, cp),
        "api": api_methods(sources.weaponcore),
    }


def field_entry(wc: Schema, qname: str, f, templates: dict[str, str], reads: dict[str, list[str]],
                name_owners: dict[str, int]) -> dict:
    entry = {"name": f.name, "type": f.type, "proto": f.proto, "line": f.line,
             "default": default_for(wc, qname, f.type)}
    ref = wc.resolve(qname, f.type)
    if ref:
        entry["ref"] = ref
    template = templates.get(f"{qname}.{f.name}")
    if template is not None:
        entry["template"] = template
    if f.commented_out:
        entry["commented_out"] = True
    if f.deprecated:
        entry["deprecated"] = True
    sites = reads.get(f.name, [])
    entry["reads"] = len(sites)
    if name_owners[f.name] <= 2:
        entry["read_sites"] = sites[:3]
    return entry


# ---------------------------------------------------------------------------
# Markdown
# ---------------------------------------------------------------------------

def anchor(qname: str) -> str:
    return qname.lower().replace(".", "")


def md_cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def short(text: str, limit: int = 40) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def render_fields_doc(cache: dict, notes: Notes) -> str:
    meta = cache["metadata"]
    wc, cp = meta["weaponcore"], meta["coreparts"]
    order = ordered_types(cache)
    lines = [
        "# CoreParts definition fields (generated)",
        "",
        f"Generated by `scripts/build_wc_cache.py` from WeaponCore `{wc['sha'][:7]}` ({wc['date']}, "
        f"`{WC_DEFS.as_posix()}`) and CoreParts `{cp['sha'][:7]}` ({cp['date']}, `{CP_STRUCTURE.as_posix()}`). "
        "Do not edit by hand: descriptions live in `scripts/wc_field_notes.txt`; rebuild after editing it.",
        "",
        f"{meta['field_count']} fields in {meta['type_count']} types. Every row is [HARD] for its name, type, "
        "number and default (read in source). Descriptions are paraphrased from the CoreParts example comments "
        "and are [SOFT] unless they cite code; before relying on one, check the read sites `query_wc_fields.py` prints.",
        "",
        "- **#** is the `ProtoMember` number. WeaponCore deserializes by number, not name (see `definition_model.md` §2).",
        "- **Default** is what WeaponCore receives when a definition leaves the field out (C# default). Several "
        "fields treat 0 as \"use a fallback\"; the description says so where known.",
        "- **Template** is the value in the CoreParts example parts, a starting point, not a default.",
        "- Look a field up with `python scripts/query_wc_fields.py <name>` (also shows where WeaponCore reads it).",
        "",
        "## Contents",
        "",
    ]
    for qname in order:
        lines.append(f"- [{qname}](#{anchor(qname)})")
    lines += ["", "## CoreParts template vs WeaponCore", "",
              "Where the CoreParts `Structure.cs` a mod copies differs from what WeaponCore deserializes. "
              "Enum values travel as numbers, so a renumbered enum member means a different setting in game.", "",
              "| Type | Kind | # / value | CoreParts | WeaponCore |", "| --- | --- | --- | --- | --- |"]
    for m in cache["mismatches"]:
        key = m.get("proto", m.get("value", ""))
        lines.append(f"| `{m['type']}` | {m['kind']} | {key} | {md_cell(str(m.get('coreparts')))} | "
                     f"{md_cell(str(m.get('weaponcore')))} |")
    for qname in order:
        lines += render_type(cache, qname, notes)
    return "\n".join(lines) + "\n"


def ordered_types(cache: dict) -> list[str]:
    seen = list(cache["paths"])
    rest = sorted(q for q, t in cache["types"].items() if q not in seen and t["kind"] != "enum")
    enums = sorted(q for q, t in cache["types"].items() if t["kind"] == "enum")
    return seen + rest + enums


def render_type(cache: dict, qname: str, notes: Notes) -> list[str]:
    info = cache["types"][qname]
    lines = ["", f"## {qname}", ""]
    if qname in notes.types:
        lines += [notes.types[qname], ""]
    if info["kind"] == "enum":
        members = ", ".join(f"`{n}` = {v}" for n, v in info["members"])
        lines.append(f"Enum (line {info['line']}): {members}")
        return lines
    paths = cache["paths"].get(qname, [])
    if paths:
        lines += ["Reached as: " + ", ".join(f"`{p}`" for p in paths[:4]), ""]
    lines += ["| Field | Type | # | Default | Template | What it does |", "| --- | --- | --- | --- | --- | --- |"]
    for f in info["fields"]:
        note = notes.fields.get(f"{qname}.{f['name']}", "")
        flags = []
        if f.get("commented_out"):
            flags.append("**commented out in WeaponCore: never read**")
        if f.get("deprecated"):
            flags.append("deprecated")
        if f.get("reads", 0) == 0 and not f.get("ref"):
            flags.append("no read site found")
        desc = "; ".join([x for x in [note] + flags if x]) or "(undocumented)"
        ftype = f"[{f['type']}](#{anchor(f['ref'])})" if f.get("ref") else f"`{f['type']}`"
        template = f"`{md_cell(short(f['template']))}`" if "template" in f else ""
        lines.append(f"| `{f['name']}` | {ftype} | {f['proto']} | {f['default']} | {template} | {md_cell(desc)} |")
    return lines


def render_api_doc(cache: dict, notes: Notes) -> str:
    wc = cache["metadata"]["weaponcore"]
    lines = [
        "# WeaponCore API methods (generated)",
        "",
        f"Generated by `scripts/build_wc_cache.py` from WeaponCore `{wc['sha'][:7]}` ({wc['date']}). "
        "Do not edit by hand. How to load and use the API: `api.md`.",
        "",
    ]
    for kind, title, rel in (("mod", "Mod/plugin API (`WcApi`)", WC_API_BASE), ("pb", "Programmable block API", WC_API_PB)):
        lines += [f"## {title}", "", f"Source: `{rel.as_posix()}`", "",
                  "| Method | Returns | Parameters | Line | Notes |", "| --- | --- | --- | --- | --- |"]
        for m in cache["api"]:
            if m["api"] != kind:
                continue
            note = notes.api.get(m["name"], "")
            lines.append(f"| `{m['name']}` | `{md_cell(m['returns'])}` | `{md_cell(m['params'])}` | {m['line']} | {md_cell(note)} |")
        lines.append("")
    return "\n".join(lines)


def write_if_changed(path: Path, text: str, check: bool) -> bool:
    old = path.read_text(encoding="utf-8") if path.exists() else None
    if old == text:
        return False
    if not check:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--weaponcore", help="WeaponCore clone (default: WEAPONCORE_SRC or ~/.se-dev/weaponcore/WeaponCore)")
    parser.add_argument("--coreparts", help="CoreParts clone (default: COREPARTS_SRC or ~/.se-dev/weaponcore/CoreParts)")
    parser.add_argument("--check", action="store_true", help="exit 1 if a generated file is out of date")
    args = parser.parse_args()
    sources = find_sources(args.weaponcore, args.coreparts)
    for path in (sources.weaponcore / WC_DEFS, sources.coreparts / CP_STRUCTURE):
        if not path.exists():
            print(f"[ERROR] missing {path}. Run check_wc_sync.py --fetch or pass --weaponcore/--coreparts.")
            return 2
    cache = build(sources)
    notes = Notes.load(NOTES_FILE)
    if args.check:
        old = json.loads(CACHE_FILE.read_text(encoding="utf-8")) if CACHE_FILE.exists() else {}
        cache["metadata"]["generated_at"] = old.get("metadata", {}).get("generated_at", "")
    changed = []
    if write_if_changed(CACHE_FILE, json.dumps(cache, indent=1) + "\n", args.check):
        changed.append(CACHE_FILE.name)
    if write_if_changed(FIELDS_DOC, render_fields_doc(cache, notes), args.check):
        changed.append(FIELDS_DOC.name)
    if write_if_changed(API_DOC, render_api_doc(cache, notes), args.check):
        changed.append(API_DOC.name)
    undocumented = [f"{q}.{f['name']}" for q, t in cache["types"].items() for f in t.get("fields", [])
                    if f"{q}.{f['name']}" not in notes.fields]
    meta = cache["metadata"]
    print(f"WeaponCore {meta['weaponcore']['sha'][:7]}, CoreParts {meta['coreparts']['sha'][:7]}: "
          f"{meta['field_count']} fields, {len(cache['mismatches'])} template mismatches, "
          f"{len(cache['api'])} API methods, {len(undocumented)} fields without a description.")
    if args.check:
        print("Out of date: " + ", ".join(changed) if changed else "Generated files are current.")
        return 1 if changed else 0
    print("Updated: " + (", ".join(changed) or "nothing"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
