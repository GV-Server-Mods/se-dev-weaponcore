# What the docs say vs what WeaponCore does

Read this before trusting a CoreParts comment or a WeaponCore wiki page about a field. Each row gives what both docs claim, what the source does, and a verdict. Fields with a wrong doc also carry a **Documented as** note in the field reference (`references/definition_fields.md`).

## Sources

- **CoreParts comments:** the `//` notes beside each field in the example parts of Ash-LikeSnow/CoreParts (`Data/Scripts/CoreParts/*.cs`), checked at `1954d58` (2026-12-21).
- **WeaponCore wiki:** the GitHub wiki of Ash-LikeSnow/WeaponCore, https://github.com/Ash-LikeSnow/WeaponCore/wiki (git clone `https://github.com/Ash-LikeSnow/WeaponCore.wiki.git`), checked at `6c321da` (2026-12-21). It is the official documentation; the Steam guides only link to its Player-Tips page. Several of its pages paste the CoreParts comments into code blocks, so the two often agree with each other while both differ from the source.
- **Source:** Ash-LikeSnow/WeaponCore `6e01748`, paths under `Data/Scripts/CoreSystems/`. Every source column is [HARD].

Both docs are CC BY-NC-SA 4.0 (© Shane R. Stixrud). The rows paraphrase them and name the wiki page; nothing is copied.

## Verdicts

- **agrees:** the doc's claim matches the source. A default the doc leaves out is noted in the row.
- **comment wrong** / **wiki wrong** / **both wrong:** that doc states something the source does not do.
- **undocumented:** neither doc explains the field's meaning or units.

| Part | Rows | agrees | comment wrong | wiki wrong | both wrong | undocumented |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| [Weapon, hardpoint, targeting](docs-vs-source/weapon.md) | 17 | 8 | 5 | 1 | 0 | 3 |
| [Ammo](docs-vs-source/ammo.md) | 25 | 15 | 5 | 2 | 3 | 0 |
| **All** | **42** | **23** | **10** | **3** | **3** | **3** |

Rows cover the fields where a doc makes a checkable claim (units, defaults, ranges, enum meanings, behaviour). The other parts:

- [`references/docs-vs-source/aim-prediction.md`](docs-vs-source/aim-prediction.md): what each `AimLeadingPrediction` mode does, traced through targeting and aiming.
- [`references/docs-vs-source/undocumented.md`](docs-vs-source/undocumented.md): 15 behaviours neither doc mentions, with the quirks entry for each.
- [`references/docs-vs-source/coverage.md`](docs-vs-source/coverage.md) (generated): per part of the field reference, how many fields have a CoreParts comment, a wiki mention, both or neither, and the list with neither.

## The wrong docs that cost most

1. **`AimLeadingPrediction`:** `Advanced` is the same as `Accurate`, and `Basic` turret aim still uses target and projectile acceleration (wiki wrong).
2. **`DamageScales.Grids`:** there is no 4× small-vs-large buff, only the 25% cut on large-grid weapons hitting small grids, and only when both scales are below 0 (both wrong).
3. **`LockedSmartOnly`:** skips the missiles locked on its own grid, the opposite of the comment (comment wrong).
4. **`MaxTargetDistance`:** 0 is not unlimited; the ammo's `MaxTrajectory` and the server's focus range still cap it (comment wrong).
5. **`AimingTolerance`:** 0 means 180°, firing at any angle (comment wrong).
6. **`DamageScales.Characters`:** 0 deals full damage, not none (comment wrong).
7. **`EnergyMagazineSize`:** counts rounds, and every barrel spends one, so two barrels halve the shots (comment wrong).
8. **`Smarts.SteeringLimit`:** caps the angle between heading and thrust, not degrees turned per tick (wiki wrong).

## Keeping it current

`scripts/build_wc_cache.py` stores a hash of each field's CoreParts comment and the wiki pages that name it, plus a hash per wiki page, in `scripts/wc_definition_cache.json`. After `check_wc_sync.py --fetch` pulls new commits, a rebuild prints `[DOCS]` lines for each changed comment or page: recheck those rows, then the verdict counts above. Verdict notes for the field reference live in the `[documented]` section of `scripts/wc_field_notes.txt`.
