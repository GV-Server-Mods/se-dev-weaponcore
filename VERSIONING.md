# Versioning

Semantic Versioning (`MAJOR.MINOR.PATCH`). Record each release in the changelog below and tag it `vX.Y.Z`.

## When to bump

- **PATCH**: corrections. A wrong citation or line number, a quirk moved to "fixed upstream", typos, audit false positives fixed, wording in field descriptions.
- **MINOR**: more coverage. A cache rebuild for a new WeaponCore or CoreParts commit, new quirks, new audit checks, new script options, new references.
- **MAJOR**: breaking changes for callers. Renamed or removed scripts or options, a changed cache format (`wc_definition_cache.json` keys), a restructured `SKILL.md` that moves sections other skills link to.

## Rules

- A cache rebuild records the WeaponCore and CoreParts commits it read (in the cache metadata and in the generated files' headers). Name both in the changelog line.
- Every quirk keeps its tag: **[HARD]** only with a source citation; anything else is **[SOFT]**.
- `python tools/check_skill.py` passes (`Update-WcSkill.ps1` fails otherwise): `SKILL.md` description plus body at most 7,500 characters (Cline cuts the middle out of anything over 8,000), at most about 5,000 tokens and 500 lines; each reference under about 5,000 tokens, 800 lines and 46,080 bytes, lines under 2,000 characters; every path and quoted section reference resolves. A topic that outgrows a reference becomes an index at its path plus parts in a folder of the same name.
- `python -m unittest discover tests` passes.
- A docs-vs-source row names the CoreParts and wiki commits it was checked at; recheck the rows a rebuild's `[DOCS]` lines name.

## Changelog

- **1.4.0** (2026-12-13): new and corrected quirks, checked against WeaponCore `6e01748` (cache unchanged: CoreParts `0bf2c39`, wiki `ff23f9b`). Own-grid damage with `SelfDamage`: shots can still hit thin blocks of the shooter's own grid in the cells the ray crosses, and the line-of-fire guard rechecks only every 30 ticks; admin Untargetable hides a player from WeaponCore turrets, Invulnerable does not (quirks §3, §7). Corrected: a reload restarts the burst count only in burst mode; ammo whose box `Capacity` is below `ShotsInBurst`, with `DelayAfterBurst` above 0, runs in shot-delay mode, where the count carries across reloads and `FireSoundNoBurst` has no effect (quirks §6, field notes for `ShotsInBurst` and `FireSoundNoBurst`).
- **1.3.0** (2026-12-10): cache rebuilt against WeaponCore `6e01748` (2026-11-16), CoreParts `0bf2c39` (2026-12-10) and WeaponCore wiki `ff23f9b` (2026-12-10); Workshop fork checked at `065c096` (2026-12-10). Documented `SmartsDef.InheritShooterSpeed` (#27) and `BleedInheritedSpeed` (#28) in quirks §8 and as pending entries in `wc_field_notes.txt` (in CoreParts `0bf2c39` and the Workshop fork, not yet on Ash-LikeSnow master). Includes quirks added since 1.2.1: `MagsToLoad` inventory cap, `DelayUntilFire` repeat and DPS overstatement, `WC_Shoot Mode` terminal property and guided/turret `ToggleWeaponFire` hold, and handheld weapon ammo loading, blank-magazine drain and smart-lock rules.
- **1.2.1** (2026-12-05): the audit's `small-vs-large` INFO and the damage quirk say -1/-1 grid scales are often an intended balance choice (the 25% small-vs-large cut, `DisableSmallVsLargeBuff`), not a defect to fix.
- **1.2.0** (2026-12-05): facts from a full CoreParts comment review (GVK Weapons strip). New docs-vs-source row: `EnableOverload` only adds 2% self-damage on overheat, no damage, power or heat change (39 rows). The 25% small-grid cut: grid AI shooters only, ignores `NoGridOrArmorScaling`, direct damage only. `OtherDef.Debug` also logs ammo stats and shield-hit damage. Checked against WeaponCore `6e01748`, CoreParts `2a19046`.
- **1.1.0** (2026-12-05): `references/docs-vs-source.md` with parts: 38 per-field verdicts on the CoreParts comments (`2a19046`) and the WeaponCore wiki (`284485e`) against WeaponCore `6e01748`, the aim prediction trace (`Advanced` = `Accurate`), 15 behaviours neither doc covers, and a generated coverage count. "Documented as" notes in the field reference and `query_wc_fields.py`; field descriptions that repeated doc errors corrected. The cache stores CoreParts comment hashes and wiki mentions, and a rebuild reports their drift; `check_wc_sync.py --fetch` clones the wiki. Built to se-dev-blender's size budgets: `SKILL.md` is a lean router, the field reference and the quirks are split into parts, `tools/check_skill.py` and `scripts/how.py` (adapted from se-dev-blender), unit tests, and `Update-WcSkill.ps1` fails on a check breach.
- **1.0.0** (2026-12-05): first release. Cache from WeaponCore `6e01748` (2026-11-16) and CoreParts `2a19046` (2026-11-16); Workshop fork checked at `3736895` (2026-12-04).
