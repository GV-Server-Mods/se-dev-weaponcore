# Aim prediction: what each mode does

`HardPointDef.AimLeadingPrediction` has four values: `Off` = 0, `Basic` = 1, `Accurate` = 2, `Advanced` = 3 (`Definitions/CoreDefinitions.cs:521-527`). Traced in WeaponCore `6e01748`; paths under `Data/Scripts/CoreSystems/`. All of it is [HARD].

## Advanced is the same as Accurate

Every check on the mode is either "not `Off`" or "above 1" (`(int)mode > 1`). No code compares against `Advanced` or tests "above 2", so `Advanced` and `Accurate` take every branch the same way. The only code that names `Advanced` is the vanilla weapon converter, which writes it into the definitions it builds (`Coreparts/AutoConverter.cs:732`).

## Where the mode is read

1. **Copied once** to `System.Prediction` (`Definitions/CoreSystems.cs:313`).
2. **Threat scan** (choosing targets, `Ai/AiTargeting.cs`): the target's acceleration goes into the lead estimate only when the mode is above `Basic` (`:127` with `:248`, `:401` with `:465`, `:1990` with `:2047`, and `:1190`, `:1284`). The estimate itself runs for any mode but `Off`, when the ammo is not a beam and has a speed (`:288`, `:478`, `:2059`).
3. **Turret aim** (`EntityComp/Parts/Weapon/WeaponTracking.cs`): `TrackTarget` (`:257-285`), `CanShootTarget` and the other aim checks (`:348`) call `TrajectoryEstimation` for any mode but `Off`, and `TrackTarget` passes the target's acceleration in every mode, `Basic` included (`:274`, `:279`).
4. **Solver choice** inside `TrajectoryEstimation` (`:943-944`): a mode above `Basic` allows the advanced grid solver; the advanced projectile solver (for point defence) also needs `UseLimitlessPDSolver`.

## What each mode gets in turret aim

| Mode | Lead for relative velocity | Gravity drop | Target acceleration and projectile acceleration time | Advanced solvers |
| :--- | :--- | :--- | :--- | :--- |
| `Off` | No: aims at the target's position now | No | No | No |
| `Basic` | Yes | Yes | Yes, by the crude solver | No |
| `Accurate`, `Advanced` | Yes | Yes | Yes | Yes, when the target qualifies |

- **The crude solver** (all modes but `Off`): when the ammo accelerates (`AccelPerSec > 0`) and the target accelerates faster than about 1.58 m/s², it solves a quartic for the time to intercept using the target's acceleration, adds the projectile's time to reach full speed, then leads along the relative velocity for that time (`:902`, `:1007-1022`). Otherwise it leads for velocity only. So with ammo that starts at full speed, every mode ignores target acceleration in the crude solver.
- **Gravity** applies in every mode but `Off` when the ammo feels gravity and the weapon is in a planet's gravity (`:899`, `:1033-1098`).
- **The advanced grid solver** (`Accurate`/`Advanced` only) runs when the target grid turns (angular velocity squared above 0.0003) or both its acceleration and velocity squared exceed 100 (`:836-870`, `:859`). It follows a grid's curving path, such as a strafing ship. Otherwise these modes fall back to the crude solver, exactly like `Basic`.
- **The advanced projectile solver** needs `UseLimitlessPDSolver` too, and a projectile target whose two previous velocities squared both exceed 100.
- Beams and ammo with no speed never lead, whatever the mode.

## In practice

- `Basic` already leads accelerating targets with accelerating ammo. Against a target flying straight, all three leading modes aim the same.
- `Accurate` pays off against turning or hard-accelerating grids. Pick it over `Advanced`; they are the same.
- The wiki's split (`Basic` without target acceleration or projectile acceleration time) holds only for the threat scan, not for where the turret aims.
