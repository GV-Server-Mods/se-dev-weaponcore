# WeaponCore and CoreParts quirks and pitfalls

Behaviour that surprises modders, with the code that causes it. Read the section for your task; run `scripts/audit_coreparts.py` to catch the ones a lint can see (marked **audit**).

**Tags.** **[HARD]** = read in WeaponCore source at the commit below; the citation is the proof. **[SOFT]** = field report or inference only; recheck before you rely on it. **History** = fixed upstream; kept so old advice and old workarounds make sense.

**Citations** are `file:line` at Ash-LikeSnow/WeaponCore `6e01748` (2026-11-16), paths under `Data/Scripts/CoreSystems/`. The Steam Workshop build (item 3154371364) is built from the BDCarrillo/WeaponCore fork, which was ahead of that commit on 2026-12-10 (head `065c096`). At `065c096` the fork added two opt-in `SmartsDef` fields (`InheritShooterSpeed` #27 and `BleedInheritedSpeed` #28) to `CoreDefinitions.cs` and `CoreSystemsApiDefs.cs` (matching CoreParts `0bf2c39`), and some other files moved (`Session/SessionDamageMgr.cs` lines shift by about 150). Fork `0b0b547` (2026-12-19, on the Workshop 2026-12-20) also changed the block line-of-sight ray, fragment offsets and the reload action (§3, §12). Fork head `4da52ab` (2026-12-21, on the Workshop the same day) reverted its Smart steering rewrite and added `SmartsDef.DegreesPerSecLimit` #29 (CoreParts `1954d58`) (§8, §12). Fork head `a379304` (2026-12-23, on the Workshop the same day) fixes its speed-cap bug (§12) and adds a definition for MES's NPC interior turret (§1). Fork head `df11cd7` (2026-12-31, on the Workshop the same day) restores point-defence fire distribution (§4), counts `TotalAcceleration` correctly (§12), and extends full projectile sync with three `SynchronizeDef` fields, #7-#9 (CoreParts `52449ce`) (§21). Line numbers drift: when one is off, search for the quoted expression. `check_wc_sync.py` lists the upstream commits since.

## Parts

| § | Topic | File |
| :--- | :--- | :--- |
| 1 | Definition loading | [`references/quirks/loading-units.md`](quirks/loading-units.md) |
| 2 | Units, defaults and names | [`references/quirks/loading-units.md`](quirks/loading-units.md) |
| 3 | Targeting | [`references/quirks/targeting-pd-aiming.md`](quirks/targeting-pd-aiming.md) |
| 4 | Point defence and flares | [`references/quirks/targeting-pd-aiming.md`](quirks/targeting-pd-aiming.md) |
| 5 | Aiming, turret parts and part animations | [`references/quirks/targeting-pd-aiming.md`](quirks/targeting-pd-aiming.md) |
| 6 | Firing, ammo use and reload | [`references/quirks/firing-damage.md`](quirks/firing-damage.md) |
| 7 | Damage | [`references/quirks/firing-damage.md`](quirks/firing-damage.md) |
| 8 | Guided ammo and drones | [`references/quirks/guided-ammo.md`](quirks/guided-ammo.md) |
| 9 | Terminal, HUD and saved settings | [`references/quirks/terminal-api-history.md`](quirks/terminal-api-history.md) |
| 10 | API calls | [`references/quirks/terminal-api-history.md`](quirks/terminal-api-history.md) |
| 11 | Multiplayer and performance | [`references/quirks/terminal-api-history.md`](quirks/terminal-api-history.md) |
| 12 | Fixed upstream (history) | [`references/quirks/terminal-api-history.md`](quirks/terminal-api-history.md) |
| 13 | Reported but not confirmed | [`references/quirks/terminal-api-history.md`](quirks/terminal-api-history.md) |
| 14 | Tracers, trails and lines (ammo visuals) | [`references/quirks/ammo-visuals.md`](quirks/ammo-visuals.md) |
| 15 | Particle effects: timer length, emitter places and drawing cost | [`references/quirks/ammo-visuals.md`](quirks/ammo-visuals.md) |
| 16 | Hit effects: when they play and which way they face | [`references/quirks/ammo-visuals.md`](quirks/ammo-visuals.md) |
| 17 | Particle files: keys, loops, lights and emitters | [`references/quirks/particle-files.md`](quirks/particle-files.md) |
| 18 | Advanced trails | [`references/quirks/trails.md`](quirks/trails.md) |
| 19 | Flying a round with approach stages | [`references/quirks/approach-flight.md`](quirks/approach-flight.md) |
| 20 | Firing, hit, flight, pre-fire and scripted sound; sound files | [`references/quirks/sound.md`](quirks/sound.md) |
| 21 | A drone sortie from launch to landing | [`references/quirks/drone-recipes.md`](quirks/drone-recipes.md) |

Each part keeps the section numbers (§) above, so a pointer such as "quirks §4" names its row in this table.
