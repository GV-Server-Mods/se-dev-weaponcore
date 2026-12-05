---
name: se-dev-weaponcore
description: >-
  Use this skill when writing, editing, balancing, linting or debugging Space Engineers WeaponCore
  (CoreSystems) weapons: CoreParts weapon, ammo, armor, upgrade and support definitions (the C# part files,
  MasterConfig, Structure.cs), turrets and their subparts, targeting and point defence, guided missiles
  and drones, damage and area effects, server overrides, and mods, plugins or PB scripts that call the
  WeaponCore API. Covers all 841 definition fields extracted from source with defaults, how definitions
  load and override each other, and quirks verified against WeaponCore source, with a CoreParts audit
  script. Use it whenever a task mentions WeaponCore, WC, CoreParts, CoreSystems, a weapon or ammo
  definition, turrets, targeting or PD, even without naming WeaponCore.
---

# SE Dev WeaponCore & CoreParts Guide

**Applies to Space Engineers version 1 with WeaponCore (Ash-LikeSnow/WeaponCore, the "CoreSystems" mod) and CoreParts definition mods.**

**Claim classification**:
- **[HARD]** = read in WeaponCore or CoreParts source; the `file:line` citation is the proof.
- **[SOFT]** = field report or inference, not pinned to code. Recheck after a WeaponCore update.

---

## 1. Source of Truth & Reference Library

> [!IMPORTANT]
> **The WeaponCore C# source is the sole source of truth.** The CoreParts example comments and the WeaponCore wiki are often out of date (wrong units, retired fields, renumbered enums). This skill's field table is generated from `Definitions/CoreDefinitions.cs` and CoreParts `script/Structure.cs`.

The Steam Workshop build (item 3154371364) comes from the BDCarrillo/WeaponCore fork, which runs ahead of Ash-LikeSnow master. Definitions and the API match; other files may differ. `check_wc_sync.py` shows both heads.

| Reference | Read it when |
| :--- | :--- |
| [definition_model.md](references/definition_model.md) | **Start here for a new or reorganised mod.** How definitions travel (mod message 7771, protobuf by `ProtoMember` number), MasterConfig, which definition wins (`DefinitionPriority`, `PartName`, vanilla subtypes), names that act as keys, server overrides. |
| [definition_fields.md](references/definition_fields.md) | Every CoreParts field: type, `ProtoMember` number, default when unset, template value, what it does, retired fields. Generated; large, so search it or use `query_wc_fields.py`. |
| [quirks.md](references/quirks.md) | **Before tuning targeting, PD, turrets, guided ammo, damage or the API.** Verified pitfalls by area, fixed-upstream history, and unconfirmed reports. |
| [api.md](references/api.md) | Calling WeaponCore from a mod, Torch plugin or PB script: loading, readiness, networking, pitfalls. |
| [api_methods.md](references/api_methods.md) | Every public API method with signature and line. Generated. |

**MES encounters** that use WeaponCore weapons (800 m range clamp, `[SetWeaponsToMaxRange:]`, shoot mode for NPC fixed guns, flare detection, weapon randomizer): the `se-dev-mes` skill, `references/third_party_integrations.md` §1 and `wc_shootmode.py`.

---

## 2. Mental Model

- **A CoreParts mod is a sender.** Its `Parts()` constructor fills one `ContainerDefinition`; `Slave.cs` serializes it and sends it to WeaponCore, which re-requests it on load, so delivery ignores load order. Fields match by **number**, never by name; unset fields arrive as C# defaults. → [`definition_model.md`](references/definition_model.md) §1-2
- **One block, several parts.** Each `WeaponDefinition` is a part; parts on the same subtype with different `PartName`s stack; same `PartName` and type means the higher `DefinitionPriority` replaces the other (tie: first loaded). → §3 there
- **Ammo is per weapon.** Fragments and patterns resolve by `AmmoRound` inside the weapon's own `Ammos` list, and `AmmoRound` is also the server-override key.
- **Angles are radians where speed is concerned**: `RotateRate`/`ElevateRate` are radians per tick; limits (`MinAzimuth`...) are degrees.

---

## 3. Top Pitfalls

Each is **[HARD]** unless marked; detail and citations in [`quirks.md`](references/quirks.md).

- **Loading**: a second `PartDefinitions(...)` call replaces the first; a definition missing from MasterConfig never loads; a stale `Structure.cs` fails silently. CoreParts' `ModelRelativeTo` enum (11, 14) is numbered differently from WeaponCore's (11, 14, 15). `OtherDef.MuzzleCheck` is not read. → §1
- **Vanilla subtypes**: WeaponCore renames a mod definition on a vanilla weapon subtype back to its built-in `PartName`. → §1
- **Units and fallbacks**: `RotateRate` 0.03 ≈ 103°/s; `DurabilityMod` unset = 0.25 (large) / 0.05 (small) damage taken; conveyors fill to 75%; hit particles vanish beyond 600 m without `Extras.MaxDistance`. → §2
- **Targeting**: grids with `OffenseRating` 0 are ignored unless painted; `TopTargets > 0` shuffles; range is capped by the server's `MaxHudFocusDistance`; vanilla `<TargetingGroups>` are ignored; armor class comes from subtype names. → §2-3
- **Point defence**: `LockedSmartOnly` is inverted (skips missiles locked on its own grid): use `DisableSupportingPD = true` instead; a fixed weapon auto-fires at missiles only with Smart or Drone ammo; anti-smart flares also decoy allied missiles unless they set `IgnoreAntiSmarts`. → §4
- **Turret parts**: fire direction is the muzzle dummy's forward axis; elevation-only parts need `RotateRate = 0`; follower parts need limits as wide as the turret's and `DisableLosCheck`. → §5
- **Ammo use**: each barrel in `BarrelsPerShot` spends a round; a reload restarts the burst count. → §6
- **Damage**: large-grid weapons deal 25% to small grids only when both grid scales are unset (−1); end-of-life bursts hit projectiles for a flat `HealthHitModifier`. → §7
- **Drones**: `TargetLossDegree` must be 0 on orbiting `DroneAdvanced` ammo. → §8
- **API**: `ToggleWeaponFire` is ignored in "Auto (AI Controlled)" shoot mode; `GetMaxWeaponRange` is 0 until the weapon is ready. → §10
- **[SOFT]** Projectile sync (`Full`) costs bandwidth: keep it for few, long-lived projectiles. → §11

---

## 4. Tooling

Run the scripts from the skill root with Python 3.10+ (`python scripts/<name>.py`, or `uv run`); they read only, except the cache rebuild. Source clones default to `~/.se-dev/weaponcore/{WeaponCore,CoreParts}` (override with `WEAPONCORE_SRC`, `COREPARTS_SRC` or `--weaponcore`/`--coreparts`).

**Before WeaponCore work, run `check_wc_sync.py`.** Exit 1 means upstream moved: run `Update-WcSkill.ps1`, then recheck `quirks.md` against the listed commits.

| Tool | Purpose |
| :--- | :--- |
| `query_wc_fields.py` | Field lookup: `RotateRate`, `--type HardwareDef`, `--search orbit`, `--api GetMaxWeaponRange`; prints where WeaponCore reads it |
| `audit_coreparts.py` | Lint a mod's CoreParts folder (`--path <mod>/Data/Scripts/CoreParts`, `--min WARN`): Structure.cs vs WeaponCore numbering, MasterConfig coverage and repeats, shifted enums, missing fragment/pattern ammo, duplicate `PartName`/`AmmoRound`, `LockedSmartOnly`, elevation-only rotation, fixed PD without smart ammo, drone `TargetLossDegree`, rate units, hit-particle culling |
| `check_wc_sync.py` | Cache vs local clones and upstream (`--fetch` clones or pulls, and fetches the Workshop fork) |
| `build_wc_cache.py` | Rebuild `wc_definition_cache.json`, `definition_fields.md`, `api_methods.md` (`--check` for CI); descriptions live in `scripts/wc_field_notes.txt` |
| `Update-WcSkill.ps1` | Fetch, rebuild, audit smoke test, SKILL.md size check |

The audit follows `var x = Base; x.Field = ...; return x;` copies, but not definitions assembled inside helper methods; its last line says how many it parsed.

---

## 5. Writing and Testing Definitions

- Start from the upstream CoreParts example parts and the built-in vanilla definitions in WeaponCore's `Data/Scripts/CoreSystems/Coreparts/Definitions/`; copy `script/` from the CoreParts version that matches the WeaponCore build.
- Change one thing at a time and lint with `audit_coreparts.py` before loading the world.
- In game, WeaponCore's debug report (Ctrl+R aimed at a weapon) and its logs in WeaponCore's folder under `%AppData%\SpaceEngineers\Storage` (named `<Workshop ID>.sbm_...`) show load errors, priority overrides ("was overriden for ...") and per-weapon state.
- A definition that "does nothing": check the log for its `PartName`, then MasterConfig, then priority, then the `Structure.cs` numbering.
