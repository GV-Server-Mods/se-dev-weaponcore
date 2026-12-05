#!/usr/bin/env python3
"""Rebuild the field cache and the generated references from WeaponCore, CoreParts and the WeaponCore wiki.

Usage:
  python scripts/build_wc_cache.py [--weaponcore DIR] [--coreparts DIR] [--wiki DIR]
  python scripts/build_wc_cache.py --check     # exit 1 if a generated file would change

Writes scripts/wc_definition_cache.json, references/definition_fields.md (index) with its parts in
references/definition_fields/, references/api_methods.md and references/docs-vs-source/coverage.md.
The cache keeps a hash of each field's CoreParts template comment and the wiki pages that name the field, never
their text (both are CC BY-NC-SA). A rebuild prints the comments and wiki pages that changed since the last one:
recheck those rows in references/docs-vs-source.md. Without a wiki clone the previous wiki data is kept.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from cs_schema import (
    ROOT_TYPES, ListNode, ObjNode, Raw, Schema, TypeInfo, Value, is_array, parse_definition_files, parse_schema,
)
from wc_sources import (
    API_DOC, CACHE_FILE, COVERAGE_DOC, CP_SCRIPTS, CP_STRUCTURE, FIELDS_DIR, FIELDS_DOC, NOTES_FILE, WATCHED_CP,
    WATCHED_WC, WC_API_BASE, WC_API_PB, WC_DEFS, WC_SCRIPTS, SourcePaths, file_hash, find_sources, git_state,
)

NUMERIC = {"int", "uint", "float", "double", "long", "ulong", "short", "byte"}
API_METHOD_RE = re.compile(r"^\s*public\s+(?!class|struct|enum|partial|readonly|event|delegate)([\w<>\[\],.?\s]+?)\s+(\w+)\s*\(([^)]*)\)?")
READ_RE = re.compile(r"\.([A-Z]\w*)\b")
READ_EXCLUDE = ("Definitions/CoreDefinitions.cs", "Api/", "Coreparts/Definitions/", "Coreparts/AutoConverter.cs")
WIKI_SKIP = ("_Sidebar", "_Footer", "Current-WeaponCore-ModList")

# Parts of the field reference: (file stem, title, type prefixes). A type goes to the part with the longest
# prefix that matches it whole or up to a dot; check_skill.py keeps each part under its size budget.
W, H, A = "WeaponDefinition", "WeaponDefinition.HardPointDef", "WeaponDefinition.AmmoDef"
PARTS: list[tuple[str, str, list[str]]] = [
    ("weapon", "Weapon, model and targeting", [W, f"{W}.ModelAssignmentsDef", f"{W}.TargetingDef"]),
    ("animation", "Animations", [f"{W}.AnimationDef"]),
    ("hardpoint", "Hardpoint: aim, loading, AI and hardware", [H, f"{H}.LoadingDef", f"{H}.AiDef", f"{H}.HardwareDef"]),
    ("hardpoint-other", "Hardpoint: UI, audio, particles, other and upgrades",
     [f"{H}.UiDef", f"{H}.HardPointAudioDef", f"{H}.HardPointParticleDef", f"{H}.OtherDef", f"{W}.ParticleDef",
      f"{W}.ParticleOptionDef", f"{W}.UpgradeValues"]),
    ("ammo", "Ammo: core fields, shape, beams, audio, ejection, sync",
     [A, f"{A}.CustomBlocksDef", f"{A}.ShapeDef", f"{A}.ObjectsHitDef", f"{A}.Randomize", f"{A}.BeamDef",
      f"{A}.SynchronizeDef", f"{A}.AmmoAudioDef", f"{A}.EjectionDef"]),
    ("ammo-damage", "Ammo: damage scales and area of damage", [f"{A}.DamageScaleDef", f"{A}.AreaOfDamageDef"]),
    ("ammo-effects", "Ammo: legacy area damage, fragments, patterns, EWAR",
     [f"{A}.AreaDamageDef", f"{A}.FragmentDef", f"{A}.PatternDef", f"{A}.EwarDef"]),
    ("ammo-trajectory", "Ammo: trajectory, smarts, mines, on-hit", [f"{A}.TrajectoryDef"]),
    ("ammo-approach", "Ammo: approach stages", [f"{A}.TrajectoryDef.ApproachDef"]),
    ("ammo-graphics", "Ammo: graphics, lines, trails, decals", [f"{A}.GraphicDef"]),
    ("ammo-billboards", "Ammo: advanced billboards", [f"{A}.GraphicDef.AdvBillboardsDef"]),
    ("armor-upgrade-support", "Armor, upgrade, support and consumable definitions",
     ["ArmorDefinition", "UpgradeDefinition", "SupportDefinition", "ConsumeableDef"]),
    ("container-tags", "Container and projectile tags",
     ["ContainerDefinition", "ProjectileTagDefinition", "ProjectileTagAssignment"]),
]


@dataclass
class Notes:
    fields: dict[str, str]
    types: dict[str, str]
    api: dict[str, str]
    documented: dict[str, str]

    @classmethod
    def load(cls, path: Path) -> "Notes":
        """Read `[section]` headers and `Key :: text` lines; `#` lines are comments."""
        notes = cls({}, {}, {}, {})
        if not path.exists():
            return notes
        sections = {"[fields]": notes.fields, "[types]": notes.types, "[api]": notes.api,
                    "[documented]": notes.documented}
        section: dict[str, str] = notes.fields
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("[") and line.endswith("]"):
                section = sections[line]
                continue
            key, _, text = line.partition(" :: ")
            section[key.strip()] = text.strip()
        return notes


@dataclass
class DocSources:
    """What the two documentation sources say per field, reduced to hashes and page names."""
    comment_hashes: dict[str, str]
    wiki_pages: dict[str, list[str]]
    wiki_meta: dict


def short_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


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
        wdesc = describe(wmap.get(proto))
        cdesc = describe(cmap.get(proto))
        if wdesc != cdesc:
            out.append({"type": w.qname, "kind": "field", "proto": proto, "coreparts": cdesc, "weaponcore": wdesc})
    return out


def describe(f) -> str | None:
    if f is None:
        return None
    text = f"{f.type} {f.name}"
    return text + " (commented out)" if f.commented_out else text


def template_files(cp_root: Path) -> list[Path]:
    return sorted((cp_root / CP_SCRIPTS).glob("*.cs"))


def template_values(cp: Schema, cp_root: Path) -> dict[str, str]:
    """First value each field gets in the CoreParts example parts."""
    values: dict[str, str] = {}
    for member in parse_definition_files(template_files(cp_root), cp):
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


def template_comments(cp: Schema, cp_root: Path) -> dict[str, str]:
    """Hash of the comment on each field's first line in the CoreParts example parts (inline plus follow-on lines)."""
    lines = {path: path.read_text(encoding="utf-8-sig").splitlines() for path in template_files(cp_root)}
    found: dict[str, str] = {}
    for member in parse_definition_files(list(lines), cp):
        collect_comments(member.value, lines[member.file], found)
    return {key: short_hash(text) for key, text in found.items() if text}


def collect_comments(node: Value, src: list[str], found: dict[str, str]) -> None:
    if isinstance(node, ListNode):
        for item in node.items:
            collect_comments(item, src, found)
        return
    if not isinstance(node, ObjNode) or node.type is None:
        return
    for name, child in node.fields.items():
        key = f"{node.type}.{name}"
        if key not in found:
            found[key] = comment_at(src, node.field_lines[name])
        collect_comments(child, src, found)


def comment_at(src: list[str], line: int) -> str:
    parts: list[str] = []
    text = src[line - 1]
    if "//" in text:
        parts.append(text.split("//", 1)[1].strip())
    nxt = line
    while nxt < len(src) and src[nxt].strip().startswith("//"):
        parts.append(src[nxt].strip()[2:].strip())
        nxt += 1
    return " ".join(" ".join(parts).split())


def wiki_index(wiki_root: Path, names: set[str]) -> tuple[dict[str, list[str]], dict]:
    """Wiki pages that name each field (whole word), and the wiki's commit and page hashes."""
    pages: dict[str, list[str]] = defaultdict(list)
    hashes: dict[str, str] = {}
    word = re.compile(r"\b[A-Za-z_]\w*\b")
    for path in sorted(wiki_root.glob("*.md")):
        if path.stem in WIKI_SKIP:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        hashes[path.stem] = file_hash(path)
        for name in set(word.findall(text)) & names:
            pages[name].append(path.stem)
    state = git_state(wiki_root)
    meta = {"repo": "Ash-LikeSnow/WeaponCore.wiki", **state.__dict__, "pages": hashes}
    return dict(pages), meta


def doc_sources(sources: SourcePaths, cp: Schema, wc: Schema, old: dict) -> DocSources:
    comments = template_comments(cp, sources.coreparts)
    names = {f.name for info in wc.types.values() for f in info.fields}
    if (sources.wiki / ".git").exists():
        pages, meta = wiki_index(sources.wiki, names)
        return DocSources(comments, pages, meta)
    print(f"[WARN] no wiki clone at {sources.wiki}; keeping the wiki data from the previous cache.")
    kept: dict[str, list[str]] = {}
    for info in old.get("types", {}).values():
        for f in info.get("fields", []):
            if f.get("wiki"):
                kept[f["name"]] = f["wiki"]
    return DocSources(comments, kept, old.get("metadata", {}).get("wiki", {}))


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


@dataclass
class FieldContext:
    templates: dict[str, str]
    reads: dict[str, list[str]]
    name_owners: dict[str, int]
    docs: DocSources


def build(sources: SourcePaths, old: dict) -> dict:
    wc = parse_schema(sources.weaponcore / WC_DEFS)
    cp = parse_schema(sources.coreparts / CP_STRUCTURE)
    name_owners: dict[str, int] = defaultdict(int)
    for info in wc.types.values():
        for f in info.fields:
            name_owners[f.name] += 1
    ctx = FieldContext(template_values(cp, sources.coreparts), read_sites(sources.weaponcore), name_owners,
                       doc_sources(sources, cp, wc, old))
    types: dict[str, dict] = {}
    for qname, info in wc.types.items():
        entry: dict = {"kind": info.kind, "line": info.line}
        if info.kind == "enum":
            entry["members"] = [[n, v] for n, v in info.enum_members]
        else:
            entry["fields"] = [field_entry(wc, qname, f, ctx) for f in info.fields]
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
            "wiki": ctx.docs.wiki_meta,
            "field_count": sum(len([f for f in i.fields if not f.commented_out]) for i in wc.types.values()),
            "type_count": len(wc.types),
        },
        "types": types,
        "paths": access_paths(wc),
        "mismatches": compare_schemas(wc, cp),
        "api": api_methods(sources.weaponcore),
    }


def field_entry(wc: Schema, qname: str, f, ctx: FieldContext) -> dict:
    entry = {"name": f.name, "type": f.type, "proto": f.proto, "line": f.line,
             "default": default_for(wc, qname, f.type)}
    ref = wc.resolve(qname, f.type)
    if ref:
        entry["ref"] = ref
    key = f"{qname}.{f.name}"
    template = ctx.templates.get(key)
    if template is not None:
        entry["template"] = template
    if f.commented_out:
        entry["commented_out"] = True
    if f.deprecated:
        entry["deprecated"] = True
    sites = ctx.reads.get(f.name, [])
    entry["reads"] = len(sites)
    if ctx.name_owners[f.name] <= 2:
        entry["read_sites"] = sites[:3]
    if key in ctx.docs.comment_hashes:
        entry["comment"] = ctx.docs.comment_hashes[key]
    if f.name in ctx.docs.wiki_pages:
        entry["wiki"] = sorted(ctx.docs.wiki_pages[f.name])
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


def part_of(qname: str) -> str:
    """File stem of the field-reference part that holds `qname` (longest matching prefix)."""
    best, best_len = "", -1
    for stem, _, prefixes in PARTS:
        for prefix in prefixes:
            if (qname == prefix or qname.startswith(prefix + ".")) and len(prefix) > best_len:
                best, best_len = stem, len(prefix)
    if not best:
        raise ValueError(f"{qname} matches no entry in PARTS; add its prefix")
    return best


def ordered_types(cache: dict) -> list[str]:
    seen = list(cache["paths"])
    rest = sorted(q for q, t in cache["types"].items() if q not in seen and t["kind"] != "enum")
    enums = sorted(q for q, t in cache["types"].items() if t["kind"] == "enum")
    return seen + rest + enums


def source_line(cache: dict) -> str:
    wc, cp = cache["metadata"]["weaponcore"], cache["metadata"]["coreparts"]
    return (f"Generated by `scripts/build_wc_cache.py` from WeaponCore `{wc['sha'][:7]}` ({wc['date']}, "
            f"`{WC_DEFS.as_posix()}`) and CoreParts `{cp['sha'][:7]}` ({cp['date']}, `{CP_STRUCTURE.as_posix()}`). "
            "Do not edit by hand: descriptions live in `scripts/wc_field_notes.txt`; rebuild after editing it.")


def render_fields_index(cache: dict, notes: Notes, by_part: dict[str, list[str]]) -> str:
    meta = cache["metadata"]
    lines = [
        "# CoreParts definition fields (generated)", "", source_line(cache), "",
        f"{meta['field_count']} fields in {meta['type_count']} types, split by definition section into the parts "
        "below. Every row is [HARD] for its name, type, number and default (read in source). Descriptions are "
        "paraphrased and are [SOFT] unless they cite code; before relying on one, check the read sites "
        "`query_wc_fields.py` prints.", "",
        "- **#** is the `ProtoMember` number. WeaponCore deserializes by number, not name (see "
        "`references/definition_model.md`).",
        "- **Default** is what WeaponCore receives when a definition leaves the field out (C# default). Several "
        "fields treat 0 as \"use a fallback\"; the description says so where known.",
        "- **Template** is the value in the CoreParts example parts, a starting point, not a default.",
        "- **Documented as** marks a field whose CoreParts comment or wiki text disagrees with the source; the "
        "row in `references/docs-vs-source.md` has the detail.",
        "- Look a field up with `python scripts/query_wc_fields.py <name>` (also shows where WeaponCore reads it).",
        "", "## Parts", "",
    ]
    for stem, title, _ in PARTS:
        names = ", ".join(q.rsplit(".", 1)[-1] for q in by_part[stem])
        lines.append(f"- [{title}](definition_fields/{stem}.md): {names}")
    lines += ["", "## CoreParts template vs WeaponCore", "",
              "Where the CoreParts `Structure.cs` a mod copies differs from what WeaponCore deserializes. "
              "Enum values travel as numbers, so a renumbered enum member means a different setting in game.", "",
              "| Type | Kind | # / value | CoreParts | WeaponCore |", "| --- | --- | --- | --- | --- |"]
    for m in cache["mismatches"]:
        key = m.get("proto", m.get("value", ""))
        lines.append(f"| `{m['type']}` | {m['kind']} | {key} | {md_cell(str(m.get('coreparts')))} | "
                     f"{md_cell(str(m.get('weaponcore')))} |")
    return "\n".join(lines) + "\n"


def render_part(cache: dict, notes: Notes, stem: str, title: str, qnames: list[str]) -> str:
    lines = [f"# CoreParts fields: {title} (generated)", "", source_line(cache), "",
             "Columns and the other parts: `references/definition_fields.md`.", ""]
    for qname in qnames:
        lines += render_type(cache, qname, notes, stem)
    return "\n".join(lines) + "\n"


def type_link(qname: str, current: str) -> str:
    stem = part_of(qname)
    target = f"#{anchor(qname)}" if stem == current else f"{stem}.md#{anchor(qname)}"
    return target


def render_type(cache: dict, qname: str, notes: Notes, stem: str) -> list[str]:
    info = cache["types"][qname]
    lines = [f"## {qname}", ""]
    if qname in notes.types:
        lines += [notes.types[qname], ""]
    if info["kind"] == "enum":
        members = ", ".join(f"`{n}` = {v}" for n, v in info["members"])
        return lines + [f"Enum (line {info['line']}): {members}", ""]
    paths = cache["paths"].get(qname, [])
    if paths:
        lines += ["Reached as: " + ", ".join(f"`{p}`" for p in paths[:4]), ""]
    lines += ["| Field | Type | # | Default | Template | What it does |", "| --- | --- | --- | --- | --- | --- |"]
    for f in info["fields"]:
        desc = field_description(qname, f, notes)
        ftype = f"[{f['type']}]({type_link(f['ref'], stem)})" if f.get("ref") else f"`{f['type']}`"
        template = f"`{md_cell(short(f['template']))}`" if "template" in f else ""
        lines.append(f"| `{f['name']}` | {ftype} | {f['proto']} | {f['default']} | {template} | {md_cell(desc)} |")
    return lines + [""]


def field_description(qname: str, f: dict, notes: Notes) -> str:
    key = f"{qname}.{f['name']}"
    parts = [notes.fields.get(key, "")]
    if key in notes.documented:
        parts.append(f"**Documented as:** {notes.documented[key]}")
    if f.get("commented_out"):
        parts.append("**commented out in WeaponCore: never read**")
    if f.get("deprecated"):
        parts.append("deprecated")
    if f.get("reads", 0) == 0 and not f.get("ref"):
        parts.append("no read site found")
    return "; ".join(p for p in parts if p) or "(undocumented)"


def render_api_doc(cache: dict, notes: Notes) -> str:
    wc = cache["metadata"]["weaponcore"]
    lines = [
        "# WeaponCore API methods (generated)",
        "",
        f"Generated by `scripts/build_wc_cache.py` from WeaponCore `{wc['sha'][:7]}` ({wc['date']}). "
        "Do not edit by hand. How to load and use the API: `references/api.md`.",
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


def render_coverage(cache: dict, notes: Notes, by_part: dict[str, list[str]]) -> str:
    """Per part: fields with a CoreParts comment, a wiki mention, both, neither; and the fields with neither."""
    meta = cache["metadata"]
    wiki = meta.get("wiki", {})
    lines = [
        "# Docs coverage per field (generated)", "",
        f"Generated by `scripts/build_wc_cache.py` from CoreParts `{meta['coreparts']['sha'][:7]}` and the "
        f"WeaponCore wiki `{wiki.get('sha', '?')[:7]}` ({wiki.get('date', '?')}). Do not edit by hand.", "",
        "**Comment**: the field carries a comment in the CoreParts example parts. **Wiki**: a wiki page names the "
        "field. A name that several types share (`Enable`, `Radius`) counts as named wherever any page uses it, "
        "so the wiki column overcounts and the undocumented list undercounts. **Doc wrong**: a doc disagrees with "
        "the source and the field carries a **Documented as** note (rows in `references/docs-vs-source.md`).", "",
        "| Part | Fields | Comment | Wiki | Both | Neither | Doc wrong |", "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    undocumented: list[str] = []
    totals = [0] * 6
    for stem, title, _ in PARTS:
        row = [0] * 6
        for qname in by_part[stem]:
            for f in cache["types"][qname].get("fields", []):
                if f.get("commented_out"):
                    continue
                has_c, has_w = "comment" in f, "wiki" in f
                row[0] += 1
                row[1] += has_c
                row[2] += has_w
                row[3] += has_c and has_w
                row[4] += not (has_c or has_w)
                row[5] += f"{qname}.{f['name']}" in notes.documented
            names = [f["name"] for f in cache["types"][qname].get("fields", [])
                     if not f.get("commented_out") and "comment" not in f and "wiki" not in f]
            if names:
                undocumented.append(f"- `{qname}`: " + ", ".join(names))
        totals = [a + b for a, b in zip(totals, row)]
        lines.append(f"| [{stem}](../definition_fields/{stem}.md) | " + " | ".join(map(str, row)) + " |")
    lines.append("| **All** | " + " | ".join(f"**{n}**" for n in totals) + " |")
    lines += ["", "## Fields neither source documents", "",
              "No CoreParts comment and no wiki page names them. The field reference's own description is the "
              "only documentation; where it says \"(undocumented)\" nothing explains the field.", ""]
    return "\n".join(lines + undocumented) + "\n"


def write_if_changed(path: Path, text: str, check: bool) -> bool:
    old = path.read_text(encoding="utf-8") if path.exists() else None
    if old == text:
        return False
    if not check:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\r\n")
    return True


def doc_drift(old: dict, new: dict) -> list[str]:
    """CoreParts comments and wiki pages that changed since the previous cache."""
    def comments(cache: dict) -> dict[str, str]:
        return {f"{q}.{f['name']}": f.get("comment", "") for q, t in cache.get("types", {}).items()
                for f in t.get("fields", [])}
    if "wiki" not in old.get("metadata", {}):
        return []  # the previous cache predates comment and wiki tracking
    before, after = comments(old), comments(new)
    out = [f"CoreParts comment changed: {k}" for k in sorted(after) if k in before and before[k] != after[k]]
    old_pages = old.get("metadata", {}).get("wiki", {}).get("pages", {})
    new_pages = new["metadata"].get("wiki", {}).get("pages", {})
    out += [f"wiki page changed: {p}" for p in sorted(new_pages) if old_pages.get(p) != new_pages[p]]
    out += [f"wiki page removed: {p}" for p in sorted(set(old_pages) - set(new_pages))]
    return out


def outputs(cache: dict, notes: Notes) -> dict[Path, str]:
    by_part: dict[str, list[str]] = {stem: [] for stem, _, _ in PARTS}
    for qname in ordered_types(cache):
        by_part[part_of(qname)].append(qname)
    files = {CACHE_FILE: json.dumps(cache, indent=1) + "\n",
             FIELDS_DOC: render_fields_index(cache, notes, by_part),
             API_DOC: render_api_doc(cache, notes),
             COVERAGE_DOC: render_coverage(cache, notes, by_part)}
    for stem, title, _ in PARTS:
        files[FIELDS_DIR / f"{stem}.md"] = render_part(cache, notes, stem, title, by_part[stem])
    return files


def unknown_note_keys(cache: dict, notes: Notes) -> list[str]:
    known = {f"{q}.{f['name']}" for q, t in cache["types"].items() for f in t.get("fields", [])}
    return sorted(k for k in list(notes.fields) + list(notes.documented) if k not in known)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--weaponcore", help="WeaponCore clone (default: WEAPONCORE_SRC or ~/.se-dev/weaponcore/WeaponCore)")
    parser.add_argument("--coreparts", help="CoreParts clone (default: COREPARTS_SRC or ~/.se-dev/weaponcore/CoreParts)")
    parser.add_argument("--wiki", help="WeaponCore wiki clone (default: WEAPONCORE_WIKI or ~/.se-dev/weaponcore/WeaponCore.wiki)")
    parser.add_argument("--check", action="store_true", help="exit 1 if a generated file is out of date")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # wiki page names hold non-ASCII dashes
    sources = find_sources(args.weaponcore, args.coreparts, args.wiki)
    for path in (sources.weaponcore / WC_DEFS, sources.coreparts / CP_STRUCTURE):
        if not path.exists():
            print(f"[ERROR] missing {path}. Run check_wc_sync.py --fetch or pass --weaponcore/--coreparts.")
            return 2
    old = json.loads(CACHE_FILE.read_text(encoding="utf-8")) if CACHE_FILE.exists() else {}
    cache = build(sources, old)
    notes = Notes.load(NOTES_FILE)
    if args.check:
        cache["metadata"]["generated_at"] = old.get("metadata", {}).get("generated_at", "")
    files = outputs(cache, notes)
    changed = [path.relative_to(CACHE_FILE.parent.parent).as_posix() for path, text in files.items()
               if write_if_changed(path, text, args.check)]
    stale = sorted(set(FIELDS_DIR.glob("*.md")) - set(files))
    if stale and not args.check:
        for path in stale:
            path.unlink()
    changed += [f"{p.name} (stale part)" for p in stale]
    undocumented = [f"{q}.{f['name']}" for q, t in cache["types"].items() for f in t.get("fields", [])
                    if f"{q}.{f['name']}" not in notes.fields]
    meta = cache["metadata"]
    print(f"WeaponCore {meta['weaponcore']['sha'][:7]}, CoreParts {meta['coreparts']['sha'][:7]}, "
          f"wiki {meta.get('wiki', {}).get('sha', '?')[:7]}: {meta['field_count']} fields, "
          f"{len(cache['mismatches'])} template mismatches, {len(cache['api'])} API methods, "
          f"{len(undocumented)} fields without a description, {len(notes.documented)} with a docs verdict.")
    for key in unknown_note_keys(cache, notes):
        print(f"[WARN] wc_field_notes.txt names a field WeaponCore no longer has: {key}")
    drift = doc_drift(old, cache)
    for line in drift:
        print(f"[DOCS] {line}: recheck its rows in references/docs-vs-source.md.")
    if args.check:
        print("Out of date: " + ", ".join(changed) if changed else "Generated files are current.")
        return 1 if changed else 0
    print("Updated: " + (", ".join(changed) or "nothing"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
