# WeaponCore quirks: flying a round with approach stages

Tags and citation rules: `references/quirks.md`. Citations are `file:line` at the Workshop fork `a379304`, paths under `Data/Scripts/CoreSystems/`; `Projectile.cs` is in `Projectiles/`. Steering modes and drones in general: §8 ([`guided-ammo.md`](guided-ammo.md)). Turning the model: §14 ([`ammo-visuals.md`](ammo-visuals.md)).

## 19. Approach stages: how the round really steers

[HARD] unless tagged.

### Start and steering

- **A round with `AccelPerSec` above 0 starts at `AccelPerSec` / 60 m/s plus the shooter's velocity** (`Projectile.cs:306-322`). No field sets a start speed; `AccelPerSec` 0 starts at `DesiredSpeed`.
- **Every stage steers for the target's speed, even when its goal is not the target** (`Projectile.cs:668`, `:712-745`: the target's last velocity minus the round's). A moving target pulls the round sideways during a take-off or a patrol, and the value stays after the target is lost. The pull shrinks as the goal gets farther away. [SOFT, simulated] A target crossing at 100 m/s moved a straight run 72 m sideways with a `LeadDistance` of 500 m, and 2.4 m with 50,000 m.
- **An orbiting round steers at a point 9 degrees further round the circle, always clockwise seen from above** (`Projectile.cs:1873`; the comment there says 5 degrees), only about 0.16 x `OrbitRadius` ahead: some 50 m on a 300 m orbit. It turns right to join whichever way is shorter, so a short orbit stage used to turn toward a target on its left turns away first. `OffsetMinRadius` and `OffsetMaxRadius` move the circle's middle at once every `OffsetTime` ticks, so judge an offset against that distance, not against the radius.

### Directions and conditions

- **`ForwardRelativeToShooter` is the weapon block's Up**, and `ForwardRelativeToBlock` the muzzle's up at launch (`Projectile.cs:1050-1062`). No setting gives "ahead of the block".
- **`AngleOffset` counts half turns, and replaces Up and Forward instead of turning them** (`Projectile.cs:1156-1177`). 1 is 180 degrees. Both directions become ones square to the old, at an angle fixed to the world, not to the round. With Up away from the planet, the new Up is level, which gives a stage a sideways direction. 0 switches it off: for "no angle" write 0.00001.
- **The `DesiredElevation` condition is met between |value - tolerance| and value + tolerance, never near 0 when the value is smaller than its tolerance** (`:1570-1575` squares both limits). Value 0 with tolerance 600 never fires. For "anywhere below h", set value and tolerance both to h / 2.
- **The distance conditions on `PositionB` and `PositionC` measure to a line when that position has a height offset**, not to the point (`Projectile.cs:1576-1600`): how far off the line through the position and its raised twin the round is.

### Ending a stage or a round

- **`ReloadRefund` gives no ammo back.** It only lowers the count of lifetime loads (`Projectile.cs:1700-1708`, `:1809-1815`).
- **`DockOnEnd` ends the round quietly, with no fragments** (`:1761-1771`). The round does not go back into the launcher.
- **A round shot down also spawns its on-end fragment** once it is older than `EndOfLife.MinArmingTime`, or at any age with `Fragment.IgnoreArming` (`:449`). When one round hands over to the next, set the arming time to about the hand-over time and leave `IgnoreArming` off.
- **`MaxTrajectory` counts metres flown, not distance from the launcher** (`Projectiles/Projectiles.cs:322`). At 120 m/s a drone uses up 20,000 m in under 3 minutes, however near it circles. Set it to top speed x lifetime plus a margin. Only the weapon's own ammo sets the targeting range, so a fragment round can have a large value.

### A stage's look

- **`AlternateModel` swaps the round's model at once when the stage starts;** empty means the round's own `ModelName` (`AudioVisual/AvShot.cs:1178-1183`, `AmmoConstants.cs:2298-2308`). A projectile's parts can't be animated, so folded gear or a stopped propeller is a model of its own. On the launcher block, hiding a part does not hide a subpart nested in it: give that one its own `Hide` and `Show`.
- **`AlternateParticle` plays only if the ammo has a `Particles.Ammo` of its own** (`AudioVisual/RunAv.cs:263-266`, `AvShot.cs:1300-1303`), **and `StartParticle` does nothing** (`AmmoConstants.cs:2243` fills a flag nothing reads). For smoke in one stage only, give the ammo a looping particle that emits nothing, and that stage the smoke.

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
