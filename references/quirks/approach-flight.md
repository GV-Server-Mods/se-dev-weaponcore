# WeaponCore quirks: flying a round with approach stages

Tags and citation rules: `references/quirks.md`. Citations are `file:line` at the Workshop fork `a379304`, paths under `Data/Scripts/CoreSystems/`; `Projectile.cs` is in `Projectiles/`. Steering modes and drones in general: §8 ([`firing-damage-drones.md`](firing-damage-drones.md)). Turning the model: §14 ([`ammo-visuals.md`](ammo-visuals.md)).

## 19. Approach stages: how the round really steers

[HARD] unless tagged.

### Start and steering

- **A round with `AccelPerSec` above 0 starts at `AccelPerSec` / 60 m/s plus the shooter's velocity** (`Projectile.cs:306-322`). No field sets a start speed; `AccelPerSec` 0 starts at `DesiredSpeed`.
- **Every stage steers for the target's speed, even when its goal is not the target** (`Projectile.cs:668`, `:712-745`: the target's last velocity minus the round's). A moving target pulls the round sideways during a take-off or a patrol, and the value stays after the target is lost. The pull shrinks as the goal gets farther away. [SOFT, simulated] A target crossing at 100 m/s moved a straight run 72 m sideways with a `LeadDistance` of 500 m, and 2.4 m with 50,000 m.
- **An orbiting round steers at a point 9 degrees further round the circle** (`Projectile.cs:1873`), only about 0.16 x `OrbitRadius` ahead: some 50 m on a 300 m orbit. `OffsetMinRadius` and `OffsetMaxRadius` move the circle's middle at once every `OffsetTime` ticks, so judge an offset against that distance, not against the radius.

### Directions and conditions

- **`ForwardRelativeToShooter` is the weapon block's Up**, and `ForwardRelativeToBlock` the muzzle's up at launch (`Projectile.cs:1050-1062`). No setting gives "ahead of the block".
- **The distance conditions on `PositionB` and `PositionC` measure to a line when that position has a height offset**, not to the point (`Projectile.cs:1576-1600`): how far off the line through the position and its raised twin the round is.

### Ending a stage or a round

- **`ReloadRefund` gives no ammo back.** It only lowers the count of lifetime loads (`Projectile.cs:1700-1708`, `:1809-1815`).
- **`DockOnEnd` ends the round quietly, with no fragments** (`:1761-1771`). The round does not go back into the launcher.
- **A round shot down also spawns its on-end fragment** once it is older than `EndOfLife.MinArmingTime`, or at any age with `Fragment.IgnoreArming` (`:449`). When one round hands over to the next, set the arming time to about the hand-over time and leave `IgnoreArming` off.

### Timed fragments that aim

- **`TimedSpawns.DirectAimCone` works only with `PointType = Direct`** (`Definitions/SerializedConfigs/AmmoConstants.cs:1096`), and `Direct` aims at the target's centre with no lead. With `Lead` the cone is ignored, so a gun plane fires sideways and backwards.
- **The cone is tested against the stage's goal, not the target** (`Projectile.cs:3478-3506`).

### How to build it

The settings below follow from the code above; the flights were simulated, so check each in game. [SOFT]

- **Leave the gun faster without changing the turns:** raise `AccelPerSec`, and set each stage's `AccelMulti` to the old value divided by the new one, since a stage steers with `AccelPerSec` x `AccelMulti`. Flight outside a stage uses the full `AccelPerSec`, so end with a stage that has no end condition: `PositionC = Target`, `Elevation = Nothing`, `Orbit = false`.
- **Fly a straight run past a moving target:** put the goal very far ahead (`LeadDistance` in the tens of thousands).
- **Steer from the first tick, target or not:** `TrackingDelay = 0` and `NoTargetApproach = true`.
- **Hold a model at an angle to its path, such as a tail-down take-off:**
  1. Pitch the muzzle dummy to the parked angle a. Set `ModelForwards = ModelOriginForwards` and `ModelUp = ModelOriginUp`.
  2. To run level from it: `LeadRotateElevatePositionC`, `Up = UpRelativeToBlock`, `DesiredElevation` = -`LeadDistance` x tan(a).
  3. Give the first stage a huge `ModelMaximumAngleToRotate`, since the model starts from no rotation, and a later stage `ModelForwards = ModelNone` with a small one, which turns the nose smoothly onto the path.
- **Keep the nose on the path in turns:** hold `ModelMaximumAngleToRotate` above the path's own turn rate, about 57 x `AccelPerSec` x `AccelMulti` / speed degrees a second. Below it, the model slides sideways.
- **Keep an orbit steady:** make the offsets small against 0.16 x `OrbitRadius`, and `OffsetTime` long.
- **End a stage at a height above ground, to pull up:** `PositionB = Surface`, end condition `DesiredElevation`, with its value and `ElevationTolerance` both half the height. It needs a planet.
- **Fire timed fragments with `Lead` only when they point at the target:**
  1. A short chase stage with `StartEvent = StorePositionA` and `StoredStartType = Nothing` stores the round's own position.
  2. A one-tick stage with `Up = UpStoredStartPosition` (that stage's number), `PositionC = Target`, a `DesiredElevation` other than 0 and `LeadRotateElevatePositionC`. Its `DistanceFromPositionC` is then how far the target lies off the flight line. Add `DistanceToEndTrajectory` with a forward offset to reject a target behind.
  3. `RestartList` goes on to a firing stage (`NoTimedSpawns = false`) or back to the chase.
