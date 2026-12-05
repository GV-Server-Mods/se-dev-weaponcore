# WeaponCore and CoreParts quirks and pitfalls

Behaviour that surprises modders, with the code that causes it. Read the section for your task; run `scripts/audit_coreparts.py` to catch the ones a lint can see (marked **audit**).

**Tags.** **[HARD]** = read in WeaponCore source at the commit below; the citation is the proof. **[SOFT]** = field report or inference only; recheck before you rely on it. **History** = fixed upstream; kept so old advice and old workarounds make sense.

**Citations** are `file:line` at Ash-LikeSnow/WeaponCore `6e01748` (2026-11-16), paths under `Data/Scripts/CoreSystems/`. The Steam Workshop build (item 3154371364) is built from the BDCarrillo/WeaponCore fork, which was ahead of that commit on 2026-12-04 (head `3736895`). The fork's definitions and API files are unchanged; some other files moved (`Session/SessionDamageMgr.cs` lines shift by about 150). Line numbers drift: when one is off, search for the quoted expression. `check_wc_sync.py` lists the upstream commits since.

## Contents

1. [Definition loading](#1-definition-loading)
2. [Units, defaults and names](#2-units-defaults-and-names)
3. [Targeting](#3-targeting)
4. [Point defence and flares](#4-point-defence-and-flares)
5. [Aiming and turret parts](#5-aiming-and-turret-parts)
6. [Firing, ammo use and reload](#6-firing-ammo-use-and-reload)
7. [Damage](#7-damage)
8. [Guided ammo and drones](#8-guided-ammo-and-drones)
9. [Terminal, HUD and saved settings](#9-terminal-hud-and-saved-settings)
10. [API calls](#10-api-calls)
11. [Multiplayer and performance](#11-multiplayer-and-performance)
12. [Fixed upstream (history)](#12-fixed-upstream-history)
13. [Reported but not confirmed](#13-reported-but-not-confirmed)

---

## 1. Definition loading

How a definition travels from a CoreParts mod to WeaponCore is in [`definition_model.md`](definition_model.md). The traps:

- **Calling `PartDefinitions(...)` twice keeps only the last list.** [HARD] CoreParts `script/PartCompile.cs:18-20` assigns `Container.WeaponDefs = defs`; the same holds for `ArmorDefinitions`, `SupportDefinitions`, `UpgradeDefinitions` and `ProjectileTags`. Put every definition in one call. **audit**
- **A definition not passed to MasterConfig never reaches WeaponCore.** [HARD] Only the `Container` built in the `Parts()` constructor is serialized (CoreParts `script/Slave.cs`). Compiling is not loading. **audit**
- **A bad payload fails silently.** [HARD] `Session/SessionModHandlers.cs:21` wraps `SerializeFromBinary<ContainerDefinition>` in an empty catch, then tries the legacy `WeaponDefinition[]` format. A mod whose `Structure.cs` no longer matches WeaponCore's numbering loads nothing, or loads wrong values, with no log line. Keep `script/Structure.cs` current with upstream CoreParts. **audit**
- **Fields are matched by `ProtoMember` number, not by name.** [HARD] Protobuf sends numbers; enums travel as integers. Renaming a field in your copy of `Structure.cs` changes nothing; renumbering it breaks it.
- **`ModelRelativeTo` enum values differ between CoreParts and WeaponCore.** [HARD] At CoreParts `2a19046` value 11 is `ModelRelativeToOriginDirection` and 14 is `ModelAcceleration`; WeaponCore `Definitions/CoreDefinitions.cs` reads 11 as `ModelRelativeToShooterDirection`, 14 as `ModelRelativeToOriginDirection` and 15 as `ModelAcceleration`. An approach using either name from the CoreParts template arrives as a different mode, and `ModelAcceleration` cannot be reached at all. Write the integer WeaponCore expects (`(ModelRelativeTo)15`) or fix your `Structure.cs`. **audit**
- **`OtherDef.MuzzleCheck` does nothing.** [HARD] Its `ProtoMember(4)` line is commented out in `Definitions/CoreDefinitions.cs`, so the value is dropped. `TargetingDef` `ExportTargets`, `ChannelId` and `ExportLimit` are commented out in both repos. **audit**
- **Same block, same `PartName`: priority decides, a tie keeps the first loaded.** [HARD] `Session/SessionInit.cs:332-359` (and `:664` for upgrades) replaces an earlier definition only when the new `DefinitionPriority` is strictly higher. Different `PartName`s on one subtype stack as separate weapons on one block. Mod load order is the tie-breaker. **audit**
- **WeaponCore renames definitions that sit on vanilla weapon subtypes.** [HARD] `Session/SessionModHandlers.cs:136-200` (`VanillaPartNames` lookup at `:153`): a mount on a vanilla subtype whose `PartName` differs from WeaponCore's built-in one (or whose `HardWare.Type` is not `BlockWeapon`) is split into a definition carrying the built-in name. Anything that finds a definition by `PartName` (an MES restock, for example) then sees the built-in name; give your definition a unique `PartName` on modded copies of the block and expect the vanilla mount to report the built-in one.
- **WeaponCore ships its own definitions for vanilla weapons**, so a mod overriding one competes with them by priority (built-ins use `int.MinValue`, so any mod value wins). [HARD] `Session/SessionInit.cs` priority compare. [SOFT] Field reports say a block definition mod that also changes those vanilla blocks must load after WeaponCore.
- **Fragments and patterns are looked up by `AmmoRound` inside the same weapon's `Ammos` list.** [HARD] `Definitions/SerializedConfigs/AmmoConstants.cs:401-405`. A fragment ammo that is not in that list, or a `Fragment.AmmoRound` of `""`, never spawns, with no error. List every primary, fragment and pattern ammo in `Ammos`. **audit**
- **`ModelName` without a leading backslash loads from the game's own content.** [HARD] `AmmoConstants.cs:1253-1255`: a path starting with `\` is joined to the mod's folder, anything else is passed through as a game path. Use this to reuse Keen's projectile models.

## 2. Units, defaults and names

- **`RotateRate` and `ElevateRate` are radians per tick.** [HARD] Used raw as per-tick steps at `Definitions/CoreSystems.cs:572-573`; WeaponCore's own stats convert them with `× 180/π × 60` to degrees per second (`AmmoConstants.cs:1599-1601`). 0.03 is about 103°/s. **audit** (flags values above 0.5)
- **`DurabilityMod` unset means 0.25 on large blocks and 0.05 on small ones.** [HARD] `Session/SessionInit.cs:588` sets the block's `GeneralDamageMultiplier` from it, so an unset weapon block takes a quarter (large) or a twentieth (small) of incoming damage. Some branches use 0.25 for both (`:772`).
- **Conveyors fill a weapon to 75% of its inventory by default.** [HARD] `Definitions/CoreSystems.cs:300`: `InventoryFillAmount`, when 0, means 0.75. Size `InventorySize` for that share.
- **`TerminalName` falls back to `AmmoRound`.** [HARD] `AmmoConstants.cs:446`. `AmmoRound` is also the key that server overrides and fragment lookups use, so renaming it breaks both. **audit** (info)
- **An energy weapon with `EnergyMagazineSize` 0 gets a derived magazine.** [HARD] `AmmoConstants.cs:1384-1393`: `ceil(EnergyCost × BaseDamage × RateOfFire/3600 × BarrelsPerShot × TrajectilesPerBarrel × ReloadTime)` (EWAR uses its strength instead of `BaseDamage`).
- **Which blocks count as armor comes from their subtype names.** [HARD] `Session/SessionSupport.cs:130-138`: a subtype containing `Armor` counts as armor when it also contains `ArmorBlock`, `HeavyArmor` or `BlockArmor`, starts with `LargeRoundArmor`, or is one of the small blast-door armor names; it is heavy when the name contains `Heavy`. A modded armor block with another name is non-armor to `DamageScales.Armor` unless an `ArmorDefinition` lists it.
- **Blocks without an `ArmorDefinition` have no extra resistance.** [HARD] `Session/SessionDamageMgr.cs:672` applies kinetic or energy resistance only for subtypes in an `ArmorDefinition`; vanilla light and heavy armor have none, so a kinetic/energy split on modded armor does not touch the armor most grids are built from.
- **Hit particles are culled beyond 600 m unless you set a distance.** [HARD] `AudioVisual/AvShot.cs:981-992` draws a hit particle on screen only within 600 m (`distToCameraSqr < 360000`) or within `Extras.MaxDistance`, which defaults to 0 (`AmmoConstants.cs:470`). Set `MaxDistance` for long-range weapons, or `DisableCameraCulling`. **audit** (info)
- **The mount `Offset` moves the aim pivot.** [SOFT] Field-tested: an elevation part pivots on its subpart's box centre by default, so barrels set off that centre shoot high or low by the difference; a `MountPointDef` offset corrects it.

## 3. Targeting

- **Targets with no threat score are ignored.** [HARD] `Ai/AiTargeting.cs:234` and `:904` skip any grid whose `OffenseRating` is 0 or less unless it is the focus target. Unarmed or unpowered grids can be invisible to turrets until painted.
- **`TopTargets` above 0 shuffles the target list.** [HARD] `Ai/AiSupport.cs:230`: the first `TopTargets` entries are shuffled, so turrets do not pick the closest one. Set 0 for nearest-first.
- **Targeting range is capped by the server.** [HARD] `Ai/AiSupport.cs:221`: `MaxTargetingRange = min(max trajectory, MaxHudFocusDistance)` from the server config. A long-range weapon cannot see past that cap, nor can mods that read WeaponCore targets (radar HUDs).
- **Turrets use faction relations; `Neutrals` widens them.** [HARD] `Ai/AiDatabase.cs:105` and `:399` rate targets with `GetRelationPlayerBlock`; `Ai/AiTargeting.cs:654` skips neutral factions unless the weapon's `Neutrals` override is on. A weapon with `Neutrals` on fires at every neutral grid in range.
- **Vanilla `<TargetingGroups>` in block SBCs are ignored.** [HARD] No WeaponCore code reads them (searched `TargetingGroup` at `6e01748`); subsystem targeting uses WeaponCore's own block classes.
- **[SOFT] Turrets go for grids before characters**, so an anti-personnel turret needs `Threats` limited to characters (field report, 2021; not rechecked).

## 4. Point defence and flares

- **`LockedSmartOnly` is inverted.** [HARD] `Ai/AiTargeting.cs:684` (`AcquireProjectile`) skips a smart projectile when its target block is on the weapon's own construct: exactly the missiles the option is meant to shoot. Leave it `false`. **audit**
- **To defend only your own grid, use `DisableSupportingPD = true`.** [HARD] It forces the Supporting PD override off on load (`Definitions/SerializedConfigs/Weapon/ProtoWeapon.cs:44`), so the weapon reads `ProjectileLockedCache`, the missiles locked on its own construct (`Ai/AiSupport.cs:255-272`).
- **A fixed weapon auto-fires at projectiles only with Smart or Drone ammo.** [HARD] `Session/SessionUpdate.cs:817-825`: the projectile branch of `AiShooting` needs `aConst.IsSmart || aConst.IsDrone`. A fixed flare or PD gun with unguided ammo never fires at missiles on its own. **audit**
- **Anti-smart flares skip their own construct's missiles but hit everyone else's.** [HARD] `Projectiles/Projectile.cs:3256` (`AntiSmart`) and `:3294` (`AntiSmartv2`) skip only projectiles from the same construct and projectiles aimed at projectiles; allied missiles in the radius are decoyed too. Ammo opts out with `Trajectory.Smarts.IgnoreAntiSmarts` or a stage's `IgnoreAntiSmart` (`:3260`).
- **[SOFT] Neutral grids' missiles count as hostile projectiles**, so a proximity burst can hit them (code check reported at `eaa4ff9`, not rechecked here).
- **[SOFT] Slowing a PD turret's traverse can stop it firing at close range**: the target crosses faster than the turret turns and never enters `AimingTolerance`. Cut per-hit damage instead of turn rate to weaken PD.

## 5. Aiming and turret parts

- **Fire direction is the muzzle dummy's forward axis.** [HARD] `EntityComp/ModelSupport/Dummies.cs:145` (`dummyMatrix.Forward`). A muzzle empty rotated in the model fires that way.
- **Fixed weapons fire when the target is inside `AimingTolerance`.** [HARD] `EntityComp/Parts/Weapon/WeaponTracking.cs:296` and `:433`. A wide tolerance plus lead prediction is how Keen AI-block drones hit with fixed WeaponCore guns ("fake gimbal") [SOFT: field-tested].
- **Azimuth-only and elevation-only parts get a tolerance window on the fixed axis.** [HARD] `WeaponTracking.cs:1674-1692` (`InitTracking`): an azimuth-only turret widens its elevation limits by `AimingTolerance`; an elevation-only part (`MinAzimuth == MaxAzimuth`) with `RotateRate > 0` gets a ±tolerance azimuth window. Set `RotateRate = 0` on elevation-only parts. **audit**
- **Azimuth-only turrets:** use the same subpart for azimuth and elevation with `MinElevation == MaxElevation`; `ElevationPartId = "None"` aims from the block matrix. [HARD] `WeaponTracking.cs` `InitTracking` and the part lookup in `EntityComp/Parts/Weapon/WeaponController.cs`.
- **Follower parts reset the shared target at their limits.** [HARD] `Session/SessionUpdate.cs:997` (`AimAi`): a part with `TrackTargets = false` and `TurretAttached = true` follows its turret's aim; when it hits its own limits it clears the shared target. Give followers limits at least as wide as the turret's and `DisableLosCheck = true`, or their own line-of-sight check blocks the shot. **audit** (info)
- **`AimLeadingPrediction`: `Accurate` and `Advanced` behave the same for grids; `Basic` drops acceleration.** [HARD] `WeaponTracking.cs:943-944`: the advanced grid solver runs for any mode above `Basic`; the advanced projectile (PD) solver also needs `UseLimitlessPDSolver`.
- **`DeviateShotAngle` is a uniform random angle in a cone**, not a bell curve. [HARD] `EntityComp/Parts/Weapon/WeaponShoot.cs:211-230`.

## 6. Firing, ammo use and reload

- **Each barrel in `BarrelsPerShot` spends one round.** [HARD] `WeaponShoot.cs:88-108` decrements the magazine once per barrel. An energy magazine of 480 on a two-barrel shot gives 240 shots.
- **Muzzles fire in turn, not all at once.** [HARD] `WeaponShoot.cs:345`: the next muzzle is `(current + SkipBarrels + 1) % muzzles`. More muzzles change where shots leave, not the rate.
- **A reload restarts the burst count.** [HARD] `EntityComp/Parts/Weapon/WeaponReload.cs:494` sets `ShotsFired = 0`, so `ShotsInBurst` counts from the start of every magazine.
- **[SOFT] Heat-based weapons on Keen AI blocks fired once and stopped** (field report, 2025); a plain reload worked.
- **[SOFT] "INSUFFICIENT POWER" after `DisableRequiredPower`** is a display leftover; the weapon fires.
- **[SOFT] Keen's `VisualAmmoComponent` (the ammo models shown on Warfare launchers) stays empty under WeaponCore**, which does its own loading.

## 7. Damage

- **Large-grid weapons deal 25% to small grids only when both grid scales are unset.** [HARD] `Session/SessionDamageMgr.cs:494-495`: the cut applies when the shooter is a large grid, the target a small grid, `DamageScales.Grids.Large` and `.Small` are both below 0, and the server's `DisableSmallVsLargeBuff` is false. Setting either scale turns it off. **audit** (info)
- **Area damage uses each block's own scales.** [HARD] `SessionDamageMgr.cs:674-805` computes `damageScale` per block hit (grid size, armor, custom scales, falloff) and multiplies the area share by it (`:805`).
- **End-of-life bursts against projectiles hit each projectile in the radius for the flat `HealthHitModifier`, with no falloff.** [HARD] `SessionDamageMgr.cs` `DetonateProjectile`/`DamageProjectile`. `Health` is a float and `HealthHitModifier` a double, so fractions work; `FallOff` also scales `HealthHitModifier` on direct hits.
- **[SOFT] The world's "turret friendly fire" setting and Keen's block explosion multiplier do not affect WeaponCore damage**; WeaponCore applies its own rules (server config sweep, 2026).
- **[SOFT] Very large blocks (5×5×5 and up) can stop WeaponCore hits on blocks near them** (field report, 2025).

## 8. Guided ammo and drones

- **`TargetLossDegree` other than 0 breaks orbiting drones.** [HARD] `Projectiles/Projectile.cs:655-657` and `:2769-2782` drop the target when the projectile's heading leaves that cone; an orbiting drone faces away from its target half the time. Leave it 0 on `DroneAdvanced` ammo. **audit**
- **`NoTargetApproach` and an empty target position.** [HARD] `Projectiles/Projectile.cs:562` and `:936`: with `NoTargetApproach` off, approach stages wait while the target position is (0,0,0); with it on, stages run toward that origin if nothing is set.
- **`AllowNoTargetFiring`** lets a weapon fire with no target, for blind Smart launches. [HARD] `Session/SessionUpdate.cs:840` and `EntityComp/Controls/Weapon/WeaponActions.cs:134`.
- **Terrain-following orbits.** [HARD] `Projectile.cs:1146-1303` (`RelativeTo.Surface` cases): elevation relative to `Surface` with `PositionB = Surface` cancels to 0; a `LeadDistance` above 0 is needed in orbit; `TrajectoryRelativeToB` with an orbit makes the drone orbit itself. A working recipe needs elevation from the target with a surface offset; see the CoreParts drone example and test in game.
- **`PointType` `Direct` vs `Lead`** decides whether timed fragments aim at the target or at its predicted position. [HARD] `Projectiles/Projectile.cs:2952-2999`.
- **[SOFT] Turning `ElevationRelativeToC` on made drones orbit at ground level** (field report, 2026).
- **[SOFT] Keen's "incoming missile" event controller does not see WeaponCore missiles**, which are not entities.

## 9. Terminal, HUD and saved settings

- **A fixed weapon with unguided ammo has no targeting controls.** [HARD] `EntityComp/Controls/TerminalHelpers.cs:449-519` show target-type toggles only when the weapon tracks or has guided ammo.
- **Weapon settings live in the block's mod storage and survive a subtype swap.** [HARD] `EntityComp/EntityData.cs:23-38` stores them under WeaponCore's storage GUID (`75bbb4f5-4fb9-4230-beef-bb79c9811501`); on load `ProtoWeapon.cs:28-45` turns off target types the new weapon cannot track. Shoot mode, ranges and overrides carry over into a replaced block.
- **The shoot mode defaults to `AiShoot` ("Auto (AI Controlled)").** [HARD] `ProtoWeapon.cs:616`. See §10 for why that matters to scripts.
- **The reticle and click-to-target work only while the camera is the cockpit's own.** [HARD] `Session/SessionRun.cs:205`. A mod that moves the camera (spectator view) turns them off.
- **[SOFT] Mods that rewrite block storage can wipe WeaponCore settings** (a ship-core mod did, 2024).

## 10. API calls

Loading and method list: [`api.md`](api.md) and [`api_methods.md`](api_methods.md).

- **`ToggleWeaponFire(on)` is ignored while the weapon is on `AiShoot`.** [HARD] `Session/SessionUpdate.cs:576`: an "On" trigger counts only when the shoot mode is not `AiShoot` or the signal is manual. Save weapons on Mouse Control (`ShootModes.MouseControl`) if a script or NPC AI must fire them; the API has no setter for the mode.
- **`GetMaxWeaponRange` returns 0 until the weapon is ready.** [HARD] `Api/ApiBackend.cs:1180` checks `Platform.State == Ready`; right after spawn or placement the platform is still initialising. Retry later.
- **`SetBlockTrackingRange` clamps and can do nothing.** [HARD] `ApiBackend.cs:1258` onward: the range is clamped to `min(MaxTargetDistance, max trajectory)` and the call is skipped while the platform is not ready.
- **The mod API copy (`CoreSystemsApiDefs.cs`) lags CoreParts.** [HARD] At `6e01748` it lacks `ValidControlModes` (29) and `AllowAnyAmmmo`/`AllowAnyAmmmoDefault` (32/33). Reading those through `GetCoreWeapons` definitions returns defaults.

## 11. Multiplayer and performance

- **[SOFT] WeaponCore's projectile sync options (`Full`, `PointDefense`, `OnHitDeath`) were unfinished for years** and caused desync when tried (2023-2024). Full sync works on recent builds but costs bandwidth: use it for few, long-lived projectiles (torpedoes, drones), not missile swarms.
- **[SOFT] Some players cannot fire a turret they control while others can** (upstream issue #186, open).
- **[SOFT] Weapon sequence IDs have multiplayer input problems** (upstream issue #187, open).
- **[SOFT] Keen's turret target search keeps running on vanilla turret types under WeaponCore** (every 10 ticks, server side), work WeaponCore then ignores; a server plugin can skip it.

## 12. Fixed upstream (history)

| Problem | Fixed in |
| :--- | :--- |
| Placing the first `SmallMissileLauncherReload` hid WeaponCore's terminal controls on every `SmallMissileLauncher` weapon until the world reloaded (`AlterControls` wrapped WeaponCore's own shared controls, `Session/SessionControls.cs:651`). | Workshop fork `98e3bf7` (2026-11-27); not on Ash-LikeSnow master at `6e01748`. |
| Turrets firing Smart rounds at projectiles ignored `AimingTolerance` (issue #175). | `95b8095` (2026-06-09) |
| End-of-life particles and travel sounds needed a tracer (`TracerBase.Enable`) (issue #176). | `2f9b7d4` (2026-06-08) |
| Clients missed shots of heat-based weapons on dedicated servers (issue #172). | Heat sync, `d85bd04` (2026-05-01) and later |
| `TimedSpawns` with `GroupSize` or `GroupDelay` 0 gave NaN DPS, zeroing the threat score so turrets ignored the weapon. | Guarded now: `AmmoConstants.cs:1851-1852` treats 0 as 1. |
| [SOFT] `GiveUpAfter` made turrets stop after one burst; `ClosestFirst` misbehaved (2023). | Unknown; recheck before relying on either. |
| [SOFT] A laser's first hit did no damage, so packs added a second beam or fragment (2022). | Unknown. |
| [SOFT] EWAR effects and explosion damage broke in WeaponCore 2 updates (2022). | Fixed later; EWAR stayed unreliable enough that servers test it first. |

## 13. Reported but not confirmed

Field reports this skill could not confirm in source at `6e01748`. Test before acting on them.

- "Armor `DamageScales` do not apply to area damage" (2025): current source applies them per block (§7).
- `Beams.VirtualBeams`, `ConvergeBeams` and `RotateRealBeam` "broken": not traced.
- Gatling turrets on enemy grids could not be picked by subsystem targeting (2022): not traced.
- `DecayPerShot` not working on warheads (2023): not traced.
- Weapons built as conveyor sorters did not group with other weapons in the terminal (2022): not traced.
- `ArgumentNullException` in `RecursiveSubparts.CheckSubparts()` on world load (upstream issue #189, open).
