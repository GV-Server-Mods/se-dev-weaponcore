# WeaponCore quirks: Targeting, point defence and aiming

Tags and citation rules: `references/quirks.md`. Citations are `file:line` at WeaponCore `6e01748`, paths under `Data/Scripts/CoreSystems/`.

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
- **`AimLeadingPrediction`: `Advanced` is the same as `Accurate`, and `Basic` still leads acceleration.** [HARD] No code tells `Advanced` from `Accurate` (every check is "not `Off`" or "above 1"). `Basic` turret aim still uses the target's acceleration and the projectile's acceleration time; it loses only the advanced grid and PD solvers (`WeaponTracking.cs:943-944`) and acceleration in the threat scan. Full trace: `references/docs-vs-source/aim-prediction.md`.
- **`DeviateShotAngle` is a uniform random angle in a cone**, not a bell curve. [HARD] `EntityComp/Parts/Weapon/WeaponShoot.cs:211-230`.
