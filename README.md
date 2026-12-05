# se-dev-weaponcore

An agent skill for building and debugging [WeaponCore](https://github.com/Ash-LikeSnow/WeaponCore) weapons in Space Engineers 1: [CoreParts](https://github.com/Ash-LikeSnow/CoreParts) weapon, ammo, armor and upgrade definitions, turrets, targeting and point defence, guided ammo and drones, damage, and the WeaponCore API for mods, plugins and PB scripts.

Agents load `SKILL.md`, a short router, and read the references it points to. Every claim is tagged **[HARD]** (read in WeaponCore source, with a `file:line` citation) or **[SOFT]** (field report or inference).

## What's inside

| Path | Contents |
| :--- | :--- |
| `SKILL.md` | Router: mental model, top pitfalls, tooling. |
| `references/definition_fields.md` | All 841 CoreParts definition fields (141 types): type, `ProtoMember` number, default when unset, template value, description, retired fields. Generated from source. |
| `references/definition_model.md` | How definitions reach WeaponCore and which one wins. |
| `references/quirks.md` | Verified pitfalls by area, fixed-upstream history, unconfirmed reports. |
| `references/api.md`, `references/api_methods.md` | Using the mod/plugin and PB APIs; every public method (generated). |
| `scripts/audit_coreparts.py` | Lints a mod's CoreParts folder. Read-only. |
| `scripts/query_wc_fields.py` | Field and API lookup. |
| `scripts/check_wc_sync.py`, `scripts/build_wc_cache.py`, `scripts/Update-WcSkill.ps1` | Keep the cache in step with upstream. |
| `scripts/wc_field_notes.txt` | Hand-written field descriptions the generator merges in. |

## Install

Clone into your agent's skills folder, for example:

```
git clone https://github.com/GV-Server-Mods/se-dev-weaponcore ~/.claude/skills/se-dev-weaponcore
```

The scripts need Python 3.10+ and git, and clones of WeaponCore and CoreParts. `python scripts/check_wc_sync.py --fetch` makes them under `~/.se-dev/weaponcore/` (or set `WEAPONCORE_SRC` / `COREPARTS_SRC`).

## Usage

```
python scripts/query_wc_fields.py RotateRate
python scripts/audit_coreparts.py --path <your mod>/Data/Scripts/CoreParts --min WARN
python scripts/check_wc_sync.py
```

## Refreshing after a WeaponCore update

1. `python scripts/check_wc_sync.py --fetch`. Exit 0: nothing to do. Exit 1: it lists the new upstream commits and any watched file that changed (`CoreDefinitions.cs`, the API files, CoreParts `Structure.cs`, `PartCompile.cs`, `Slave.cs`). It also prints the Workshop fork's head and any fork commit touching definitions or the API.
2. `powershell -ExecutionPolicy Bypass -File scripts/Update-WcSkill.ps1` rebuilds the cache and the generated references, runs the audit on the CoreParts template, and checks `SKILL.md` size.
3. New fields show "(undocumented)" in `definition_fields.md`: add a line for each to `scripts/wc_field_notes.txt` and rebuild.
4. Read the listed commits for behaviour changes; update `references/quirks.md` (line numbers, and move fixed items to §12 with the fixing commit).
5. Bump the version per `VERSIONING.md` and commit.

`build_wc_cache.py --check` exits 1 when the generated files are stale, for CI or a scheduled check.

## Related skills

- [se-dev-mes](https://github.com/GV-Server-Mods/se-dev-mes): Modular Encounters Systems NPCs, including how MES drives WeaponCore weapons.
- [CometWorks skills](https://github.com/CometWorks/skills): `se-dev-mod`, `se-dev-game-code` and others for general mod work.

## Licences

This skill's own text and scripts are MIT (`LICENSE`).

WeaponCore and CoreParts are © Shane R. Stixrud, licensed under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). This skill copies no source files from them. It records facts about their interfaces (field names, types, numbers, defaults, method signatures, file and line references) and describes behaviour in its own words; short template values are quoted for reference. Read the upstream repositories for the code itself.
