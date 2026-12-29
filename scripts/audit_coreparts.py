#!/usr/bin/env python3
"""Lint a mod's CoreParts definitions against WeaponCore's source and the known pitfalls in references/quirks.md.

Usage:
  python scripts/audit_coreparts.py --path <mod>/Data/Scripts/CoreParts     # or the mod root
  python scripts/audit_coreparts.py --path <dir> --min WARN                  # hide INFO lines

Reads only; never edits the mod. Exit 1 if any ERROR is found.
Needs a WeaponCore clone (see check_wc_sync.py --fetch) to compare the mod's Structure.cs with WeaponCore's.
"""

from __future__ import annotations

import argparse
import copy
import math
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from build_wc_cache import compare_schemas
from cs_schema import (DefinitionParser, ListNode, Member, ObjNode, Raw, Schema, Value, parse_definition_files,
                       parse_schema, tokenize)
from wc_sources import WC_DEFS, find_sources

LEVELS = {"INFO": 0, "WARN": 1, "ERROR": 2}
COMPILE_CALLS = ("PartDefinitions", "ArmorDefinitions", "SupportDefinitions", "UpgradeDefinitions", "ProjectileTags",
                 "ProjectileTagAssignments")
DEF_TYPES = {"WeaponDefinition": "PartDefinitions", "ArmorDefinition": "ArmorDefinitions",
             "SupportDefinition": "SupportDefinitions", "UpgradeDefinition": "UpgradeDefinitions",
             "ProjectileTagDefinition": "ProjectileTags"}
MANY_FRAGMENTS = 10
SHIFTED_ENUM_NAMES = ("ModelRelativeToOriginDirection", "ModelAcceleration")
COMMENT_RE = re.compile(r"//[^\n]*|/\*.*?\*/", re.S)
STRING_RE = re.compile(r'"(?:[^"\\\n]|\\.)*"')
CALL_RE = re.compile(r"\b(" + "|".join(COMPILE_CALLS) + r")\s*\(([^;]*)\)\s*;", re.S)
DERIVED_RE = re.compile(
    r"\b(?P<type>WeaponDefinition|AmmoDef|ArmorDefinition|UpgradeDefinition|SupportDefinition)\s+(?P<name>\w+)\s*"
    r"\{\s*get\s*\{\s*var\s+(?P<var>\w+)\s*=\s*(?P<base>\w+)\s*;(?P<body>.*?)\breturn\s+(?P=var)\s*;", re.S)


@dataclass
class Finding:
    level: str
    code: str
    where: str
    text: str


@dataclass
class ModParts:
    root: Path
    structure: Path | None
    files: list[Path]
    master: Path | None


@dataclass
class Audit:
    findings: list[Finding] = field(default_factory=list)

    def add(self, level: str, code: str, where: str, text: str) -> None:
        finding = Finding(level, code, where, text)
        if finding not in self.findings:
            self.findings.append(finding)


def find_mod_parts(path: Path) -> ModParts:
    """Accept the CoreParts folder, a Data/Scripts folder or the mod root."""
    structures = [p for p in path.rglob("Structure.cs") if "bin" not in p.parts and "obj" not in p.parts]
    structure = structures[0] if structures else None
    root = structure.parent.parent if structure else path
    files = sorted(p for p in root.glob("*.cs"))
    masters = [p for p in files if "masterconfig" in p.name.lower()]
    return ModParts(root, structure, files, masters[0] if masters else None)


def where(member: Member, line: int | None = None) -> str:
    return f"{member.file.name}:{line or member.line} {member.name}"


def get(node: Value | None, dotted: str) -> Value | None:
    for part in dotted.split("."):
        if not isinstance(node, ObjNode):
            return None
        node = node.fields.get(part)
    return node


def text(node: Value | None) -> str | None:
    if not isinstance(node, Raw):
        return None
    return node.text.strip()


def enum_name(node: Value | None) -> str | None:
    value = text(node)
    return value.split(".")[-1] if value else None


def number(node: Value | None) -> float | None:
    value = text(node)
    if value is None:
        return None
    try:
        return float(value.rstrip("fFdDmM"))
    except ValueError:
        return None


def string(node: Value | None) -> str | None:
    value = text(node)
    if value is None or not value.startswith('"'):
        return None
    return value.strip('"')


def is_true(node: Value | None) -> bool:
    return text(node) == "true"


def list_names(node: Value | None) -> list[str]:
    if not isinstance(node, ListNode):
        return []
    return [item.text.strip() for item in node.items if isinstance(item, Raw)]


def check_schema(audit: Audit, mod: ModParts, wc_schema: Schema) -> Schema | None:
    if mod.structure is None:
        audit.add("ERROR", "no-structure", str(mod.root), "No script/Structure.cs found; is this a CoreParts mod?")
        return None
    mod_schema = parse_schema(mod.structure)
    for m in compare_schemas(wc_schema, mod_schema):
        known_retired = m["kind"] == "field" and "(commented out)" in str(m.get("weaponcore"))
        mod_older = m.get("coreparts") is None
        shifted = m["kind"] == "enum-value"
        level = "INFO" if known_retired or mod_older else "WARN" if shifted else "ERROR"
        audit.add(level, f"schema-{m['kind']}", f"{mod.structure.name} {m['type']}",
                  f"#{m.get('proto', m.get('value'))}: mod has {m.get('coreparts')}, WeaponCore reads {m.get('weaponcore')}")
    return mod_schema


def names_used_elsewhere(mod: ModParts, members: list[Member]) -> set[str]:
    """Definitions some other code names, such as a listed property that returns them or a method that builds them."""
    code = "\n".join(STRING_RE.sub('""', COMMENT_RE.sub("", p.read_text(encoding="utf-8-sig"))) for p in mod.files)
    uses = Counter(re.findall(r"\w+", code))
    declared = Counter(m.name for m in members)
    return {name for name, count in declared.items() if uses[name] > count}


def check_master(audit: Audit, mod: ModParts, members: list[Member]) -> list[str]:
    """Check MasterConfig's calls; return the names passed to the last PartDefinitions(...), in order."""
    if mod.master is None:
        audit.add("ERROR", "no-master", str(mod.root), "No MasterConfig file: nothing is sent to WeaponCore.")
        return []
    code = COMMENT_RE.sub("", mod.master.read_text(encoding="utf-8-sig"))
    listed: dict[str, set[str]] = defaultdict(set)
    calls: dict[str, int] = defaultdict(int)
    part_order: list[str] = []
    for call, args in CALL_RE.findall(code):
        calls[call] += 1
        names = [a.strip() for a in args.split(",") if a.strip()]
        listed[call].update(names)
        if call == "PartDefinitions":
            part_order = names
    for call, count in calls.items():
        if count > 1:
            audit.add("ERROR", "master-repeat", mod.master.name,
                      f"{call}(...) is called {count} times; each call replaces the list, so only the last one loads.")
    used = names_used_elsewhere(mod, members)
    for member in members:
        call = DEF_TYPES.get(member.declared_type)
        if call and member.name not in listed[call] and member.name not in used:
            audit.add("WARN", "not-in-master", where(member),
                      f"{member.declared_type} is never passed to {call}(...), so WeaponCore never receives it.")
    return part_order


def blank_comments(code: str) -> str:
    """Replace comments with spaces, keeping newlines so offsets still map to line numbers."""
    return COMMENT_RE.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), code)


def set_path(node: ObjNode, path: str, value: Value) -> None:
    parts = path.split(".")
    for i, part in enumerate(parts):
        name, _, index = part.partition("[")
        last = i == len(parts) - 1
        if not index:
            if last:
                node.fields[name] = value
                return
            child = node.fields.get(name)
            if not isinstance(child, ObjNode):
                child = ObjNode(None, {}, node.line)
                node.fields[name] = child
            node = child
            continue
        items = node.fields.get(name)
        pos = int(index.rstrip("]")) if index.rstrip("]").isdigit() else -1
        if not isinstance(items, ListNode) or not 0 <= pos < len(items.items):
            return
        if last:
            items.items[pos] = value
            return
        target = items.items[pos]
        if not isinstance(target, ObjNode):
            return
        node = target


def parse_assigned(expr: str, line: int, schema: Schema, path: Path) -> Value:
    expr = expr.strip()
    if not re.match(r"new\b", expr):
        return Raw(expr, line)
    tokens = tokenize(expr + ";")
    for token in tokens:
        token.line += line - 1
    value, _ = DefinitionParser(tokens, schema, path).value(0, None, None)
    return value


def derived_members(files: list[Path], known: dict[str, Member], schema: Schema) -> list[Member]:
    """Resolve `Type Name { get { var x = Base; x.Path = value; ... return x; } }` copies of other definitions."""
    pending: list[tuple[str, str, str, str, Path, int, str]] = []
    for path in files:
        code = blank_comments(path.read_text(encoding="utf-8-sig"))
        for m in DERIVED_RE.finditer(code):
            line = code.count("\n", 0, m.start()) + 1
            pending.append((m.group("type"), m.group("name"), m.group("var"), m.group("base"), path, line, m.group("body")))
    found: list[Member] = []
    progress = True
    while pending and progress:
        progress = False
        for item in list(pending):
            decl, name, var, base, path, line, body = item
            if base not in known:
                continue
            value = copy.deepcopy(known[base].value)
            if isinstance(value, ObjNode):
                for a in re.finditer(rf"\b{var}\.([\w.\[\]]+)\s*=\s*([^;]+);", body):
                    set_path(value, a.group(1), parse_assigned(a.group(2), line, schema, path))
            member = Member(name, decl, value, path, line)
            known[name] = member
            found.append(member)
            pending.remove(item)
            progress = True
    return found


def ammo_lookup(members: list[Member]) -> dict[str, Member]:
    return {m.name: m for m in members if m.declared_type == "AmmoDef" and isinstance(m.value, ObjNode)}


def check_weapon(audit: Audit, member: Member, ammos: dict[str, Member]) -> None:
    w = member.value
    hw = get(w, "HardPoint.HardWare")
    min_az, max_az = number(get(hw, "MinAzimuth")) or 0, number(get(hw, "MaxAzimuth")) or 0
    min_el, max_el = number(get(hw, "MinElevation")) or 0, number(get(hw, "MaxElevation")) or 0
    rotate, elevate = number(get(hw, "RotateRate")) or 0, number(get(hw, "ElevateRate")) or 0
    for name, rate in (("RotateRate", rotate), ("ElevateRate", elevate)):
        if rate > 0.5:
            audit.add("WARN", "rate-units", where(member),
                      f"{name} = {rate:g} is radians per tick ({rate * 3437.7:,.0f} deg/s); degrees were probably meant.")
    if min_az == max_az and rotate > 0 and (min_el != max_el):
        audit.add("WARN", "elevation-only-rotate", where(member),
                  "Elevation-only part (MinAzimuth == MaxAzimuth) with RotateRate > 0: WeaponCore gives it an "
                  "azimuth window of +-AimingTolerance; set RotateRate = 0.")
    if is_true(get(w, "Targeting.LockedSmartOnly")):
        audit.add("WARN", "locked-smart-only", where(member),
                  "LockedSmartOnly = true skips exactly the missiles locked on this grid (inverted). See quirks.md.")
    if is_true(get(w, "HardPoint.Other.MuzzleCheck")):
        audit.add("INFO", "muzzle-check", where(member), "MuzzleCheck is commented out in WeaponCore: it does nothing.")
    ai = get(w, "HardPoint.Ai")
    if text(get(ai, "TrackTargets")) == "false" and is_true(get(ai, "TurretAttached")) \
            and not is_true(get(w, "HardPoint.Other.DisableLosCheck")):
        audit.add("INFO", "follower-los", where(member),
                  "Follower part (TrackTargets false, TurretAttached true) without DisableLosCheck: its own LOS check "
                  "can block the shared turret's fire.")
    threats = list_names(get(w, "Targeting.Threats"))
    fixed = min_az == max_az == min_el == max_el == 0
    player_fired = is_true(get(ai, "TrackTargets")) and is_true(get(w, "HardPoint.Other.AllowNoTargetFiring"))
    check_weapon_ammos(audit, member, ammos,
                       fixed and not player_fired and any(t.endswith("Projectiles") for t in threats))


def check_rate_of_fire(audit: Audit, member: Member) -> None:
    """member is a weapon, or a LoadingDef field that weapons share."""
    path = "RateOfFire" if member.declared_type == "LoadingDef" else "HardPoint.Loading.RateOfFire"
    written = int(number(get(member.value, path)) or 0)
    if written < 1:
        return
    ticks = max(3600 // written, 1)
    fired, slower = 3600 // ticks, 3600 // (ticks + 1)
    if fired == written:
        return
    spin = "" if number(get(member.value, path.replace("RateOfFire", "BarrelSpinRate"))) else \
        f" If its barrels spin, set BarrelSpinRate = {written} to keep their speed."
    audit.add("WARN", "rate-whole-ticks", where(member),
              f"RateOfFire = {written} fires {fired:,} a minute: shots land on whole ticks. Write {fired} (as it fires "
              f"now) or {slower} (the next slower rate), so WeaponCore's DPS and rate figures are right.{spin} "
              "See quirks.md §6.")


def check_weapon_ammos(audit: Audit, member: Member, ammos: dict[str, Member], fixed_pd: bool) -> None:
    names = list_names(get(member.value, "Ammos"))
    rounds: dict[str, str] = {}
    for name in names:
        ammo = ammos.get(name)
        if ammo is None:
            continue
        rnd = string(get(ammo.value, "AmmoRound"))
        if rnd is not None and rnd in rounds and rounds[rnd] != name:
            audit.add("WARN", "duplicate-ammoround", where(member),
                      f'Ammos {rounds[rnd]} and {name} share AmmoRound "{rnd}"; lookups by AmmoRound take one of them.')
        if rnd is not None:
            rounds[rnd] = name
    smart_any = False
    for name in names:
        ammo = ammos.get(name)
        if ammo is None:
            continue
        a = ammo.value
        guidance = enum_name(get(a, "Trajectory.Guidance")) or "None"
        smart_any |= guidance in ("Smart", "DetectSmart", "DroneAdvanced")
        frag_count = number(get(a, "Fragment.Fragments")) or 0
        frag_round = string(get(a, "Fragment.AmmoRound"))
        if frag_count > 0 and frag_round == "":
            audit.add("WARN", "fragment-empty", where(ammo), 'Fragment.Fragments > 0 but Fragment.AmmoRound is "": no fragment spawns.')
        elif frag_count > 0 and frag_round and frag_round not in rounds:
            audit.add("ERROR", "fragment-missing", where(ammo),
                      f'Fragment.AmmoRound "{frag_round}" is not the AmmoRound of any ammo in {member.name}.Ammos.')
        fragment = ammos.get(rounds.get(frag_round or "", ""))
        if fragment is not None:
            check_fragment_blasts(audit, ammo, fragment, frag_count)
        if is_true(get(a, "Pattern.Enable")):
            for pat in [p.strip('"') for p in list_names(get(a, "Pattern.Patterns"))]:
                if pat and pat not in rounds:
                    audit.add("ERROR", "pattern-missing", where(ammo),
                              f'Pattern entry "{pat}" is not the AmmoRound of any ammo in {member.name}.Ammos.')
        loss = number(get(a, "Trajectory.TargetLossDegree")) or 0
        if guidance == "DroneAdvanced" and loss and math.cos(math.radians(loss)) > 1e-6:
            audit.add("WARN", "drone-target-loss", where(ammo),
                      "TargetLossDegree below 90 on DroneAdvanced ammo: orbiting drones drop their target when it is behind them.")
    if fixed_pd and not smart_any:
        audit.add("WARN", "fixed-pd-dumb", where(member),
                  "Fixed weapon targets Projectiles but has no Smart/Drone ammo: WeaponCore never auto-fires it at projectiles. "
                  "For a gun players fire, set TrackTargets and AllowNoTargetFiring. See quirks.md §4.")


def blast_particle(ammo: Member) -> str:
    """The particle this ammo's EndOfLife draws, or "" when it draws none."""
    end_of_life = get(ammo.value, "AreaOfDamage.EndOfLife")
    if not is_true(get(end_of_life, "Enable")) or is_true(get(end_of_life, "NoVisuals")):
        return ""
    return string(get(end_of_life, "CustomParticle")) or ""


def check_fragment_blasts(audit: Audit, parent: Member, fragment: Member, count: float) -> None:
    particle = blast_particle(fragment)
    if count < MANY_FRAGMENTS or not particle or is_true(get(fragment.value, "AreaOfDamage.EndOfLife.ArmOnlyOnHit")):
        return
    audit.add("INFO", "fragment-blasts", where(parent),
              f'Each of the {count:g} {fragment.name} fragments plays its own EndOfLife effect "{particle}", hit or not, '
              "and the game draws 1,024 particle emitters in all. If the parent's blast is the picture, set "
              "EndOfLife.NoVisuals = true on the fragment. See quirks.md §7.")


def check_double_blast(audit: Audit, ammo: Member) -> None:
    particle = blast_particle(ammo)
    if particle and particle == string(get(ammo.value, "AmmoGraphics.Particles.Hit.Name")):
        audit.add("INFO", "double-blast", where(ammo),
                  f'"{particle}" is both the Hit particle and EndOfLife.CustomParticle: every hit draws it twice. '
                  "Leave one of them empty. See quirks.md §7.")


def check_ammo(audit: Audit, ammo: Member) -> None:
    a = ammo.value
    if string(get(a, "TerminalName")) in (None, ""):
        audit.add("INFO", "no-terminal-name", where(ammo), "No TerminalName: the terminal shows AmmoRound.")
    large, small = number(get(a, "DamageScales.Grids.Large")), number(get(a, "DamageScales.Grids.Small"))
    if large == -1 and small == -1:
        audit.add("INFO", "small-vs-large", where(ammo),
                  "Both grid scales are -1: WeaponCore's small-vs-large cut applies (large-grid shooters deal 25% "
                  "direct damage to small grids unless the server sets DisableSmallVsLargeBuff). Often intended "
                  "server balance; not a defect, so don't set scales just to clear this.")
    if enum_name(get(a, "Trajectory.Guidance")) in ("Smart", "DetectSmart"):
        check_smart_steering(audit, ammo)
    check_model_turning(audit, ammo)
    check_smoke_trail_culling(audit, ammo)
    check_hit_only_fragments(audit, ammo)
    check_double_blast(audit, ammo)
    check_advanced_lines(audit, ammo)
    hit_name = string(get(a, "AmmoGraphics.Particles.Hit.Name"))
    if hit_name and not number(get(a, "AmmoGraphics.Particles.Hit.Extras.MaxDistance")):
        audit.add("INFO", "hit-particle-cull", where(ammo),
                  f'Hit particle "{hit_name}" has no Extras.MaxDistance: it is not drawn beyond 600 m from the camera.')


def check_smart_steering(audit: Audit, ammo: Member) -> None:
    smarts = get(ammo.value, "Trajectory.Smarts")
    limit = number(get(smarts, "SteeringLimit")) or 0
    degrees_per_sec = number(get(smarts, "DegreesPerSecLimit")) or 0
    lateral = number(get(smarts, "MaxLateralThrust")) or 0
    if 0 < lateral < 1 and (limit > 0 or degrees_per_sec > 0):
        audit.add("INFO", "lateral-thrust-unread", where(ammo),
                  f"MaxLateralThrust = {lateral:g} is not read: "
                  f"{'DegreesPerSecLimit' if degrees_per_sec > 0 else 'SteeringLimit'} is above 0. See quirks.md §8.")
    if degrees_per_sec > 0:
        return  # degrees-per-second steering ignores SteeringLimit and turns the nose at a capped rate
    if limit > 0 and not number(get(smarts, "MinTurnSpeed")):
        audit.add("INFO", "advanced-launch-flip", where(ammo),
                  "SteeringLimit > 0 with MinTurnSpeed 0: near a standstill the first steering tick can swing the "
                  "nose over 60 degrees and flip the model backwards. Set MinTurnSpeed (about 80 m/s), or steer with "
                  "DegreesPerSecLimit on the Workshop build. See quirks.md §8.")


def check_model_turning(audit: Audit, ammo: Member) -> None:
    stages = get(ammo.value, "Trajectory.Approaches")
    for i, stage in enumerate(stages.items if isinstance(stages, ListNode) else []):
        if not isinstance(stage, ObjNode) or not is_true(get(stage, "AlternateModelForwardUp")):
            continue
        turns = [get(stage, name) for name in ("ModelRotateTime", "ModelMaximumAngleToRotate")]
        if all(turn is None or number(turn) == 0 for turn in turns):
            audit.add("INFO", "model-turn-unread", where(ammo, stage.line),
                      f"Approaches[{i}]: ModelForwards and ModelUp are not read while ModelRotateTime and "
                      "ModelMaximumAngleToRotate are both 0. See quirks.md §14.")
            continue
        gravity = get(ammo.value, "Trajectory.GravityMultiplier")
        if enum_name(get(stage, "ModelUp")) == "ModelAcceleration" and (gravity is None or number(gravity) == 0):
            audit.add("INFO", "bank-without-gravity", where(ammo, stage.line),
                      f"Approaches[{i}]: ModelUp = ModelAcceleration leaves gravity out while GravityMultiplier is 0, so "
                      "the model lies on its side in level turns. Any value above 0 (such as 0.001) counts gravity "
                      "in full. See quirks.md §14.")


def check_smoke_trail_culling(audit: Audit, ammo: Member) -> None:
    particle = get(ammo.value, "AmmoGraphics.Particles.Ammo")
    name = string(get(particle, "Name")) or ""
    if not re.search(r"smoke|trail", name, re.I) or is_true(get(particle, "DisableCameraCulling")):
        return
    if is_true(get(ammo.value, "AmmoGraphics.Lines.Trail.Enable")):
        return  # a round with a standard trail counts as on screen once it has been seen
    audit.add("INFO", "smoke-trail-culled", where(ammo),
              f'Ammo particle "{name}" emits nothing while the round is off screen, leaving a gap in its smoke. Only for a '
              "long, long-lived trail where that gap would show, set Particles.Ammo.DisableCameraCulling = true. "
              "See quirks.md §17.")


def check_hit_only_fragments(audit: Audit, ammo: Member) -> None:
    end_of_life = get(ammo.value, "AreaOfDamage.EndOfLife")
    fragment = get(ammo.value, "Fragment")
    if is_true(get(end_of_life, "Enable")) and is_true(get(end_of_life, "ArmOnlyOnHit")) \
            and (number(get(fragment, "Fragments")) or 0) > 0 and is_true(get(fragment, "IgnoreArming")):
        audit.add("INFO", "fragment-ignores-arming", where(ammo),
                  "EndOfLife.ArmOnlyOnHit is on but Fragment.IgnoreArming is true: the blast waits for a hit, the "
                  "fragments also spawn at range end or when shot down. Set IgnoreArming = false if they should wait too. "
                  "See quirks.md §7.")


def check_advanced_lines(audit: Audit, ammo: Member) -> None:
    advanced = get(ammo.value, "AmmoGraphics.AdvancedLines")
    if not is_true(get(advanced, "Enable")):
        return
    for name in ("AdvLines", "AdvTrails", "Billboards"):
        entries = get(advanced, name)
        for i, entry in enumerate(entries.items if isinstance(entries, ListNode) else []):
            if not isinstance(entry, ObjNode):
                continue  # built by a helper: its fields are not visible here
            materials = entry.fields.get("Materials")
            if materials is None or isinstance(materials, ListNode) and not materials.items:
                audit.add("ERROR", "advline-no-material", where(ammo, entry.line),
                          f"AdvancedLines.{name}[{i}] has no Materials: WeaponCore divides by zero when it draws the "
                          "round. See quirks.md §14.")


def check_enum_uses(audit: Audit, mod: ModParts, mod_schema: Schema | None) -> None:
    if mod_schema is None:
        return
    enum = mod_schema.types.get("WeaponDefinition.AmmoDef.TrajectoryDef.ApproachDef.ModelRelativeTo")
    if enum is None or dict(enum.enum_members).get("ModelAcceleration") != 14:
        return
    for path in mod.files:
        for n, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
            code = line.split("//", 1)[0]
            for name in SHIFTED_ENUM_NAMES:
                if re.search(rf"\b{name}\b", code):
                    audit.add("ERROR", "shifted-enum", f"{path.name}:{n}",
                              f"{name} has a different number in WeaponCore: it arrives as a different mode.")


def check_partnames(audit: Audit, weapons: list[Member]) -> None:
    seen: dict[tuple[str, str], Member] = {}
    for member in weapons:
        part = string(get(member.value, "HardPoint.PartName")) or ""
        mounts = get(member.value, "Assignments.MountPoints")
        items = mounts.items if isinstance(mounts, ListNode) else []
        for mp in items:
            subtype = string(get(mp, "SubtypeId"))
            if subtype is None:
                continue
            key = (subtype, part)
            if key in seen and seen[key].name != member.name:
                audit.add("WARN", "duplicate-partname", where(member),
                          f'PartName "{part}" on {subtype} is also in {seen[key].name}: DefinitionPriority decides, a tie keeps the first loaded.')
            seen.setdefault(key, member)


def mount_subtypes(member: Member) -> list[str]:
    mounts = get(member.value, "Assignments.MountPoints")
    items = mounts.items if isinstance(mounts, ListNode) else []
    return [s for s in (string(get(mp, "SubtypeId")) for mp in items) if s is not None]


def is_lead(member: Member) -> bool:
    return is_true(get(member.value, "HardPoint.Ai.PrimaryTracking"))


def is_slaved(member: Member) -> bool:
    """TurretAttached without TrackTargets: WeaponCore copies the lead part's target while building it."""
    ai = get(member.value, "HardPoint.Ai")
    return is_true(get(ai, "TurretAttached")) and not is_true(get(ai, "TrackTargets"))


def check_lead_part_order(audit: Audit, weapons: list[Member], part_order: list[str]) -> None:
    by_name = {m.name: m for m in weapons}
    ordered = [by_name[name] for name in part_order if name in by_name]
    with_lead = {s for m in ordered if is_lead(m) for s in mount_subtypes(m)}
    lead_built: set[str] = set()
    for member in ordered:
        early = [s for s in mount_subtypes(member) if s in with_lead and s not in lead_built]
        if is_slaved(member) and early:
            audit.add("ERROR", "slaved-before-lead", where(member),
                      f"PartDefinitions(...) lists {member.name} before the PrimaryTracking part on {', '.join(early)}; "
                      "WeaponCore throws a NullReferenceException when the block is built. List the lead part first.")
        if is_lead(member):
            lead_built.update(mount_subtypes(member))


def run(mod_path: Path, wc_root: Path) -> Audit:
    audit = Audit()
    mod = find_mod_parts(mod_path)
    wc_file = wc_root / WC_DEFS
    if not wc_file.exists():
        sys.exit(f"WeaponCore source not found at {wc_file}; run check_wc_sync.py --fetch or pass --weaponcore.")
    mod_schema = check_schema(audit, mod, parse_schema(wc_file))
    schema = mod_schema or parse_schema(wc_file)
    members = parse_definition_files(mod.files, schema)
    members += derived_members(mod.files, {m.name: m for m in members}, schema)
    part_order = check_master(audit, mod, members)
    check_enum_uses(audit, mod, mod_schema)
    ammos = ammo_lookup(members)
    weapons = [m for m in members if m.declared_type == "WeaponDefinition" and isinstance(m.value, ObjNode)]
    for weapon in weapons:
        check_weapon(audit, weapon, ammos)
    for member in members:
        if member.declared_type in ("WeaponDefinition", "LoadingDef") and isinstance(member.value, ObjNode):
            check_rate_of_fire(audit, member)
    for ammo in ammos.values():
        check_ammo(audit, ammo)
    check_partnames(audit, weapons)
    check_lead_part_order(audit, weapons, part_order)
    audit.add("INFO", "coverage", str(mod.root),
              f"Parsed {len(weapons)} weapons and {len(ammos)} ammos in {len(mod.files)} files; "
              "definitions built in method bodies are not seen.")
    return audit


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--path", required=True, help="CoreParts folder, Data/Scripts folder or mod root")
    parser.add_argument("--weaponcore", help="WeaponCore clone (default: $WEAPONCORE_SRC or ~/.se-dev/weaponcore/WeaponCore)")
    parser.add_argument("--min", choices=list(LEVELS), default="INFO", help="lowest level to print")
    args = parser.parse_args()
    audit = run(Path(args.path), find_sources(args.weaponcore, None).weaponcore)
    shown = [f for f in audit.findings if LEVELS[f.level] >= LEVELS[args.min]]
    shown.sort(key=lambda f: (-LEVELS[f.level], f.code, f.where))
    for f in shown:
        print(f"{f.level:5} {f.code:22} {f.where}: {f.text}")
    counts = {lvl: sum(1 for f in audit.findings if f.level == lvl) for lvl in LEVELS}
    print(f"\n{counts['ERROR']} error(s), {counts['WARN']} warning(s), {counts['INFO']} info.")
    return 1 if counts["ERROR"] else 0


if __name__ == "__main__":
    sys.exit(main())
