# Versioning

Semantic Versioning (`MAJOR.MINOR.PATCH`). Record each release in the changelog below and tag it `vX.Y.Z`.

## When to bump

- **PATCH**: corrections. A wrong citation or line number, a quirk moved to "fixed upstream", typos, audit false positives fixed, wording in field descriptions.
- **MINOR**: more coverage. A cache rebuild for a new WeaponCore or CoreParts commit, new quirks, new audit checks, new script options, new references.
- **MAJOR**: breaking changes for callers. Renamed or removed scripts or options, a changed cache format (`wc_definition_cache.json` keys), a restructured `SKILL.md` that moves sections other skills link to.

## Rules

- A cache rebuild records the WeaponCore and CoreParts commits it read (in the cache metadata and in the generated files' headers). Name both in the changelog line.
- Every quirk keeps its tag: **[HARD]** only with a source citation; anything else is **[SOFT]**.
- Keep `SKILL.md` under about 5,000 tokens (`Update-WcSkill.ps1` warns).

## Changelog

- **1.0.0** (2026-12-05): first release. Cache from WeaponCore `6e01748` (2026-11-16) and CoreParts `2a19046` (2026-11-16); Workshop fork checked at `3736895` (2026-12-04).
