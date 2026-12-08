# WeaponCore quirks: Firing, damage and guided ammo

Tags and citation rules: `references/quirks.md`. Citations are `file:line` at WeaponCore `6e01748`, paths under `Data/Scripts/CoreSystems/`.

## 6. Firing, ammo use and reload

- **Each barrel in `BarrelsPerShot` spends one round.** [HARD] `WeaponShoot.cs:88-108` decrements the magazine once per barrel. An energy magazine of 480 on a two-barrel shot gives 240 shots.
- **Muzzles fire in turn, not all at once.** [HARD] `WeaponShoot.cs:345`: the next muzzle is `(current + SkipBarrels + 1) % muzzles`. More muzzles change where shots leave, not the rate.
- **A reload restarts the burst count.** [HARD] `EntityComp/Parts/Weapon/WeaponReload.cs:494` sets `ShotsFired = 0`, so `ShotsInBurst` counts from the start of every magazine.
- **`DelayUntilFire` comes back before every magazine and burst, and WeaponCore's own rate figures leave it out.** [HARD] `EntityComp/Parts/Weapon/WeaponShoot.cs:25` holds each shot until the delay has counted up; emptying the magazine or finishing a burst calls `StopShooting` (`:398-415`), which resets the count (`WeaponState.cs:157`). `GetShotsPerSecond` (`Definitions/SerializedConfigs/AmmoConstants.cs:1645`, `:1914`) takes no delay term, so the terminal DPS and rate (`EntityComp/EntityEvents.cs:365-369`) and the API's DPS calls overstate a delayed weapon, most for small magazines. When comparing magazine sizes, add `DelayUntilFire` once per magazine and per burst by hand. [SOFT] example from a tick-by-tick replica: a flak turret WeaponCore rates at 70.2 shells a minute with an 8-shell magazine fires about 65.
- **[SOFT] Heat-based weapons on Keen AI blocks fired once and stopped** (field report, 2025); a plain reload worked.
- **[SOFT] "INSUFFICIENT POWER" after `DisableRequiredPower`** is a display leftover; the weapon fires.
- **[SOFT] Keen's `VisualAmmoComponent` (the ammo models shown on Warfare launchers) stays empty under WeaponCore**, which does its own loading.

## 7. Damage

- **Large-grid weapons deal 25% to small grids only when both grid scales are unset.** [HARD] `Session/SessionDamageMgr.cs:494-495`: the cut applies when the shooter is a large grid, the target a small grid, `DamageScales.Grids.Large` and `.Small` are both below 0, and the server's `DisableSmallVsLargeBuff` is false. Setting either scale turns it off. The shooter must be a grid AI, so hand-held weapons never get the cut; it ignores `NoGridOrArmorScaling`; and it multiplies direct damage only (`:797`), not area damage (`:805`). A scale set to 0 or more multiplies both direct and area damage (`:694-700`). Many servers keep -1/-1 on purpose for this cut, so treat it as a balance choice: check the server's intent before setting scales. **audit** (info)
- **Area damage uses each block's own scales.** [HARD] `SessionDamageMgr.cs:674-805` computes `damageScale` per block hit (grid size, armor, custom scales, falloff) and multiplies the area share by it (`:805`).
- **End-of-life bursts against projectiles hit each projectile in the radius for the flat `HealthHitModifier`, with no falloff.** [HARD] `SessionDamageMgr.cs` `DetonateProjectile`/`DamageProjectile`. `Health` is a float and `HealthHitModifier` a double, so fractions work; `FallOff` also scales `HealthHitModifier` on direct hits.
- **[SOFT] The world's "turret friendly fire" setting and Keen's block explosion multiplier do not affect WeaponCore damage**; WeaponCore applies its own rules (server config sweep, 2026).
- **[SOFT] Very large blocks (5×5×5 and up) can stop WeaponCore hits on blocks near them** (field report, 2025).

## 8. Guided ammo and drones

- **`TargetLossDegree` other than 0 breaks orbiting drones.** [HARD] `Projectiles/Projectile.cs:655-657` and `:2769-2782` drop the target when the projectile's heading leaves that cone; an orbiting drone faces away from its target half the time. Leave it 0 on `DroneAdvanced` ammo. **audit**
- **`NoTargetApproach` and an empty target position.** [HARD] `Projectiles/Projectile.cs:562` and `:936`: with `NoTargetApproach` off, approach stages wait while the target position is (0,0,0); with it on, stages run toward that origin if nothing is set.
- **`AllowNoTargetFiring`** lets a weapon fire with no target, for blind Smart launches, and lets `ToggleWeaponFire` fire guided ammo with no target (§10, [`terminal-api-history.md`](terminal-api-history.md)). [HARD] `Session/SessionUpdate.cs:840` and `EntityComp/Controls/Weapon/WeaponActions.cs:134`.
- **Terrain-following orbits.** [HARD] `Projectile.cs:1146-1303` (`RelativeTo.Surface` cases): elevation relative to `Surface` with `PositionB = Surface` cancels to 0; a `LeadDistance` above 0 is needed in orbit; `TrajectoryRelativeToB` with an orbit makes the drone orbit itself. A working recipe needs elevation from the target with a surface offset; see the CoreParts drone example and test in game.
- **`PointType` `Direct` vs `Lead`** decides whether timed fragments aim at the target or at its predicted position. [HARD] `Projectiles/Projectile.cs:2952-2999`.
- **[SOFT] Turning `ElevationRelativeToC` on made drones orbit at ground level** (field report, 2026).
- **[SOFT] Keen's "incoming missile" event controller does not see WeaponCore missiles**, which are not entities.
