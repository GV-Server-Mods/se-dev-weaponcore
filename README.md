<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset=".github/assets/banner-dark.png"><img src=".github/assets/banner-light.png" width="100%" alt="se-dev-weaponcore: Write and debug WeaponCore weapon and ammo definitions."></picture></p>

An agent skill for building and debugging [WeaponCore](https://github.com/Ash-LikeSnow/WeaponCore) weapons in Space Engineers 1: [CoreParts](https://github.com/Ash-LikeSnow/CoreParts) weapon, ammo, armor and upgrade definitions, turrets, targeting and point defence, guided ammo and drones, damage, and the WeaponCore API for mods, plugins and PB scripts.

Every claim is tagged **[HARD]** (read in WeaponCore source, with a `file:line` citation) or **[SOFT]** (field report or inference). Where the CoreParts comments or the [WeaponCore wiki](https://github.com/Ash-LikeSnow/WeaponCore/wiki) disagree with the source, the skill says so field by field.

## Files

The skill is built to load in any agent that reads Agent Skills. `SKILL.md` is a short map, about 6,500 characters with its description (`python tools/check_skill.py --sizes` prints the figure): the workflow, the defaults that bite, and which reference to read when. That keeps it whole in Cline, which cuts the middle out of any skill over 8,000 characters. Each reference holds one topic and stays under about 5,000 tokens. A big topic is an index at its usual path plus parts in a folder of the same name (`references/quirks.md` and `references/quirks/`), so links to the old paths still land.

| Path | What it holds |
| :--- | :--- |
| [`SKILL.md`](./SKILL.md) | Workflow, defaults, which reference to read when |
| `references/definition_model.md` | How definitions reach WeaponCore and which one wins |
| `references/definition_fields.md` and `references/definition_fields/` | All 841 CoreParts definition fields in 141 types, in 13 parts by definition section: type, `ProtoMember` number, default when unset, template value, description, "Documented as" warnings. Generated from source |
| `references/quirks.md` and `references/quirks/` | Verified pitfalls by area in eight parts, fixed-upstream history, unconfirmed reports |
| `references/docs-vs-source.md` and `references/docs-vs-source/` | What the CoreParts comments and the WeaponCore wiki say per field against what the source does, the aim prediction trace, behaviour neither covers, and a generated coverage count |
| `references/api.md`, `references/api_methods.md` | Using the mod/plugin and PB APIs; every public method (generated) |
| `scripts/how.py` | Prints the sections of the skill whose headings have the given words (`python <skill>/scripts/how.py locked smart`), for agents that read files whole |
| `scripts/query_wc_fields.py`, `scripts/audit_coreparts.py` | Field and API lookup; CoreParts lint (read-only) |
| `scripts/check_wc_sync.py`, `scripts/build_wc_cache.py`, `scripts/Update-WcSkill.ps1` | Keep the cache and the generated references in step with upstream, and show where the installed Workshop copy differs from its GitHub fork |
| `scripts/wc_field_notes.txt` | Hand-written field descriptions and "Documented as" verdicts the generator merges in |
| `tools/check_skill.py` | Maintainer check: size budgets, frontmatter limits, every path and every quoted section reference |
| `tests/` | Unit tests for the scripts: `python -m unittest discover tests` |

## Install

Clone into a folder named `se-dev-weaponcore` (the name must match the skill's `name`; Cline skips a skill whose folder name differs) inside your agent's skills folder, for example:

```
git clone https://github.com/GV-Server-Mods/se-dev-weaponcore ~/.claude/skills/se-dev-weaponcore
```

The scripts need Python 3.10+ and git. The cache rebuild also needs clones of WeaponCore, CoreParts and the WeaponCore wiki: `python scripts/check_wc_sync.py --fetch` makes them under `~/.se-dev/weaponcore/` (or set `WEAPONCORE_SRC`, `COREPARTS_SRC`, `WEAPONCORE_WIKI`).

## Usage

```
python scripts/query_wc_fields.py RotateRate
python scripts/audit_coreparts.py --path <your mod>/Data/Scripts/CoreParts --min WARN
python scripts/how.py aim prediction
python scripts/check_wc_sync.py
```

## Refreshing after a WeaponCore update

1. `python scripts/check_wc_sync.py --fetch`. Exit 0: nothing to do. Exit 1: it lists the new upstream commits (WeaponCore, CoreParts and the wiki) and any watched file that changed (`CoreDefinitions.cs`, the API files, CoreParts `Structure.cs`, `PartCompile.cs`, `Slave.cs`). It also prints the Workshop fork's head and any fork commit touching definitions or the API.
2. `powershell -ExecutionPolicy Bypass -File scripts/Update-WcSkill.ps1` rebuilds the cache and the generated references, runs the audit on the CoreParts template, the unit tests and `tools/check_skill.py`, and stops on any failure. The rebuild prints a `[DOCS]` line for each CoreParts comment or wiki page that changed.
3. New fields show "(undocumented)" in the field reference: add a line for each to `scripts/wc_field_notes.txt` and rebuild.
4. Read the listed commits for behaviour changes; update `references/quirks/` (line numbers, and move fixed items to §12 with the fixing commit) and the `references/docs-vs-source/` rows the `[DOCS]` lines name.
5. Bump the version per [VERSIONING.md](./VERSIONING.md) and commit.

`build_wc_cache.py --check` exits 1 when the generated files are stale, for CI or a scheduled check.

## Related skills

- [se-dev-mes](https://github.com/GV-Server-Mods/se-dev-mes): Modular Encounters Systems NPCs, including how MES drives WeaponCore weapons.
- [se-dev-blender](https://github.com/GV-Server-Mods/se-dev-blender): block and turret models in Blender; `tools/check_skill.py` and `scripts/how.py` here are adapted from it.
- [se-dev-audio](https://github.com/GV-Server-Mods/se-dev-audio): finding, making and encoding sounds for any Space Engineers mod. Which WeaponCore field plays which sound is here, in quirks §20.
- [CometWorks skills](https://github.com/CometWorks/skills): `se-dev-mod`, `se-dev-game-code` and others for general mod work.

## Licences

This skill's own text and scripts are MIT (`LICENSE`).

WeaponCore, CoreParts and the WeaponCore wiki are © Shane R. Stixrud, licensed under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). This skill copies no source files, comments or wiki text from them. It records facts about their interfaces (field names, types, numbers, defaults, method signatures, file and line references), stores hashes of the comments and wiki pages rather than their text, and describes behaviour and what each doc claims in its own words; short template values are quoted for reference. Read the upstream repositories for the code and docs themselves.
