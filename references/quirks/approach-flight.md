# WeaponCore quirks: flying a round with approach stages

Tags and citation rules: `references/quirks.md`. Citations are `file:line` at the Workshop fork `a379304`, paths under `Data/Scripts/CoreSystems/`; `Projectile.cs` is in `Projectiles/`. Steering modes and drones in general: §8 ([`guided-ammo.md`](guided-ammo.md)). Turning the model: §14 ([`ammo-visuals.md`](ammo-visuals.md)).

## 19. Approach stages: how the round really steers

[HARD] unless tagged.

### Start and steering

- **A round with `AccelPerSec` above 0 starts at `AccelPerSec` / 60 m/s plus the shooter's velocity** (`Projectile.cs:306-322`). No field sets a start speed; `AccelPerSec` 0 starts at `DesiredSpeed`.
- **Every stage steers for the target's speed, even when its goal is not the target** (`Projectile.cs:668`, `:712-745`: the target's last velocity minus the round's). A moving target pulls the round sideways during a take-off or a patrol, and the value stays after the target is lost. The pull shrinks as the goal gets farther away. [SOFT, simulated] A target crossing at 100 m/s moved a straight run 72 m sideways with a `LeadDistance` of 500 m, and 2.4 m with 50,000 m.
- **`Smarts.Aggressiveness` 0 switches that pull off**, with `NavAcceleration` 0 or below (its default follows `Aggressiveness`; `Projectile.cs:729-746`, `AmmoConstants.cs:874-880`). The round then thrusts at its goal and nothing corrects a sideways drift it already has. Both belong to the round, not to a stage, so a drone that only flies to places, such as one landing, needs a round of its own.
- **`SpeedCapMulti` above 1 works: the round speeds up past `DesiredSpeed`**, at the stage's acceleration (`Projectile.cs:911-926`; the CoreParts comment says to stay at 1). It multiplies the round's current limit (next bullet). Below the current speed it cuts at once, so slow down in several small steps.
- **A fragment born faster than its own `DesiredSpeed` can fly at about twice that.** Its limit starts at its parent's speed plus its own `DesiredSpeed` (`Projectile.cs:308-310`), and falls back only on a tick when its speed is at or below `DesiredSpeed` (`:907-908`; Smart steering only, unguided rounds never reset). When one round hands over to the next, give the next a `DesiredSpeed` a little above the speed at the hand-over, or slow the first one down before it. Weapons compare this limit with the fastest target they may shoot at (`Ai/AiTargeting.cs:667`), so a doubled one can also hide the drone from guns.
- **An orbiting round steers at a point 9 degrees further round the circle, always clockwise seen from above** (`Projectile.cs:1873`; the comment there says 5 degrees), only about 0.16 x `OrbitRadius` ahead: some 50 m on a 300 m orbit. It turns right to join whichever way is shorter, so a short orbit stage used to turn toward a target on its left turns away first. `OffsetMinRadius` and `OffsetMaxRadius` move the circle's middle at once every `OffsetTime` ticks, so judge an offset against that distance, not against the radius.
- **An offset's first draw is zero, and it outlives its stage.** Each draw uses the radius drawn before it, so the first real offset comes one `OffsetTime` late (`Projectile.cs:1317-1324`, `:1999-2009`). The offset passes to the next stage that has both `OffsetMinRadius` and `OffsetTime` above 0, so a stage with small radii starts with the large offset of the one before.
  - It points in any direction, up and down included; `Elevation = Surface` or `Shooter` takes the vertical part out.
  - The draw runs on the round's age, so rounds launched together shift on the same tick.
- **`Trajectory.SpeedVariance` spreads rounds launched together, Smart ones too, for the whole flight** (`Projectile.cs:269-277`, `AmmoConstants.cs:491`). Negative values work, but it is on only when `Start` or `End` is above 0.

### Directions and conditions

- **`ForwardRelativeToShooter` is the weapon block's Up**, and `ForwardRelativeToBlock` the muzzle's up at launch (`Projectile.cs:1050-1062`). No setting gives "ahead of the block".
- **`AngleOffset` counts half turns, and replaces Up and Forward instead of turning them** (`Projectile.cs:1156-1177`). 1 is 180 degrees. Both directions become ones square to the old, at an angle fixed to the world, not to the round. With Up away from the planet, the new Up is level, which gives a stage a sideways direction. 0 switches it off, unless `AngleVariance` is set: for "no angle" write 0.00001.
- **A random `AngleVariance` angle stays on the round.** It is rolled when a stage that has one starts, and every later stage with an angle adds it until a stage with its own `AngleVariance` rolls again (`Projectile.cs:1158-1165`). The later legs of one random turn can rely on it; a later stage that needs a fixed direction can't.
- **The `DesiredElevation` condition is met between |value - tolerance| and value + tolerance, never near 0 when the value is smaller than its tolerance** (`:1570-1575` squares both limits). Value 0 with tolerance 600 never fires. For "anywhere below h", set value and tolerance both to h / 2.
- **Every distance condition takes the round's `CollisionSize` off first** (`:1576-1611`), and `TrackingDelay` counts in it. Check stage distances again after changing `Shape`.
- **Health conditions: `RelativeHealthLost` counts from the start of the stage, `HealthRemaining` is met at or below its value** (`:1004`, `:1618-1622`). Give `RelativeHealthLost` a value above 0, since 0 is always true, to break away when hit. For a drone that falls burning, add the wreck's share to `Health` and branch at that value; a hit that takes all the health left skips the branch.
- **The distance conditions on `PositionB` and `PositionC` measure to a line when that position has a height offset**, not to the point (`Projectile.cs:1576-1600`): how far off the line through the position and its raised twin the round is.

### Ending a stage or a round

- **`ReloadRefund` gives no ammo back.** It only lowers the count of lifetime loads (`Projectile.cs:1700-1708`, `:1809-1815`).
- **`DockOnEnd` ends the round quietly, with no fragments** (`:1761-1771`). The round does not go back into the launcher.
- **A round shot down also spawns its on-end fragment** once it is older than `EndOfLife.MinArmingTime`, or at any age with `Fragment.IgnoreArming` (`:449`). When one round hands over to the next, set the arming time to about the hand-over time and leave `IgnoreArming` off.
- **`MaxTrajectory` counts metres flown, not distance from the launcher** (`Projectiles/Projectiles.cs:322`). At 120 m/s a drone uses up 20,000 m in under 3 minutes, however near it circles. Set it to top speed x lifetime plus a margin. Only the weapon's own ammo sets the targeting range, so a fragment round can have a large value.

- **A hand-over round starts with no memory.** Stored positions, run counts, the random angle and its age are empty (`ProjectileTypes.cs:317-345`); velocity, muzzle up, last target and the lock on its grid carry over (`:560-668`). Positions stored with a `...LocalPosition` type sit in the frame of the grid the launcher is on, so they follow a ship that moves or turns (`Projectile.cs:1793-1799`).
- **`RestartList` picks in this order** (`AmmoConstants.cs:2362-2425`): the first entry whose met end condition has weight `double.MaxValue`, else the highest roll, else, if every roll is 0, the entry run least. With no list, or every entry at `MaxRuns`, the round restarts at stage 0.
  - **An `EndNWeightMod` multiplies the entry's `Weight`; it is not added** (`:2400-2413`). An entry with `Weight` 0 and a mod of 1000 always rolls 0, and an entry with a `Weight` above 0 can win while its condition isn't met.
  - To say "when this condition is met, go there", give the mod `double.MaxValue`. The first such entry in the list wins, so put distance checks nearest first.
- **After the last stage the model turns to face its travel**, which can flip a slow round backwards. End the round from a stage that restarts to itself, never by running out of stages (`Projectile.cs:711`, `:1829-1841`).

### A stage's look

- **`AlternateModel` swaps the round's model at once when the stage starts;** empty means the round's own `ModelName` (`AudioVisual/AvShot.cs:1178-1183`, `AmmoConstants.cs:2298-2308`). A projectile's parts can't be animated, so folded gear or a stopped propeller is a model of its own. Each stage that names one makes 64 model entities up front, for each weapon (`AmmoConstants.cs:2318`). On the launcher block, hiding a part does not hide a subpart nested in it: give that one its own `Hide` and `Show`.
- **Name an `AlternateModel` in every stage, or in none that can end the round.** A round that ends or is shot down in a stage with one hands that model to the pool of the round's own `ModelName`, and the next round of that ammo wears it in every stage without an `AlternateModel` (`AvShot.cs:1480-1483`).
- **To fade a model out as it disappears, set `Render.FadeOut = true` on its entity from a client script.** WeaponCore has no field for it, but removes models with `RemoveRenderObjects()`, which passes the flag to the renderer (`AvShot.cs:1395`, `:1470`; `MyRenderComponent.cs:120-126`).
  - Subscribe to `MyEntities.OnEntityAdd` in `LoadData` and match `entity.Model.AssetName`. The entities are pooled, so once is enough.
  - Every stage change removes the model, even when the next stage uses the same file (`AvShot.cs:1168-1187`), so a fading model leaves a ghost standing at each one. Give the last stage a model file of its own and set the flag only on that.
- **A round's model never gets the launcher's block paint.** [HARD] fork `a379304`: WeaponCore builds the entity itself and sets no color on it (`AmmoConstants.cs:1494-1507`).
  - To paint it, find its entity as for the fade above and set `Render.EnableColorMaskHsv = true` and `Render.ColorMaskHsv`; the render component keeps the color each time WeaponCore shows the model again (`MyRenderComponent.cs:105`).
  - The value is hue, saturation - 0.8, brightness - 0.45, all 0 to 1, and the model needs a paintable (`_Colorable`) material. The color belongs to the model, not to the block that fired it. [SOFT] The painted look has not been checked in game.
- **`AlternateParticle` plays only if the ammo has a `Particles.Ammo` of its own** (`AudioVisual/RunAv.cs:263-266`, `AvShot.cs:1300-1303`), **and `StartParticle` does nothing** (`AmmoConstants.cs:2243` fills a flag nothing reads). For smoke in one stage only, give the ammo a looping particle that emits nothing, that stage the smoke, and the stage after it the empty particle again: a stage without an `AlternateParticle` keeps the last one running (`AvShot.cs:1191-1195`).

### Timed fragments that aim

- **`TimedSpawns.DirectAimCone` works only with `PointType = Direct`** (`Definitions/SerializedConfigs/AmmoConstants.cs:1096`), and `Direct` aims at the target's centre with no lead. With `Lead` the cone is ignored, so a gun plane fires sideways and backwards.
- **The cone is tested against the stage's goal, not the target**, and holds fire with `PointAtTarget` off too (`Projectile.cs:3452-3506`).

### Dropping a bomb

- **A round has one timed-spawn setup,** so guns and a single bomb need two rounds, or a bomb dropped as the end fragment.
- **A fragment keeps the parent's velocity** unless `DropVelocity` is set (`ProjectileTypes.cs:593`). With `AccelPerSec` 0 its `DesiredSpeed` comes on top at once.
- **Gravity is read once, at the launcher, and handed down.** The weapon reads it only when the ammo it launches, or that ammo's own fragment, has a `GravityMultiplier` above 0 (`AmmoConstants.cs:403-417`, `:520`, `ProjectileGen.cs:195-207`). For a bomb two hand-overs down, give the launched round 0.001.
- **Spawns run before the stage logic in a tick** (`Projectile.cs:553-558`, `:710`), so a drop leaves one tick after its stage's start condition is met, and `RelativeSpawns` does not count a spawn in the stage's first tick (`:1007`). End a one-tick drop stage on `RelativeLifetime` 0.
- **`StoredStartType = Target` stores the point the stage steers for, not the target** (`:1441-1447`, `:1713-1717`).
- **A lead without `Lead`:** store the target's position in one stage; in a later one set `PositionB` to it, `PositionC = Target`, `Elevation = Target`, `Up = UpElevationDirection`, `ElevationRelativeToC = true` and `DesiredElevation` 0. The goal is then as far past the target as the target has moved since (`:1346-1351`, `:1390-1398`). [SOFT]: worked out from the code, not flown.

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
- **Restart fire when the target's block dies** (§8, "Which target a round flies at"): end the firing stage on `SinceTimedSpawn` a little above the spawn interval, branch to a one-tick stage with `StartEvent = ForceRetarget`, then back. Start firing only inside `Proximity`, or it branches all the time.
- **Fire timed fragments with `Lead` only when they point at the target:**
  1. A short chase stage with `StartEvent = StorePositionA` and `StoredStartType = Nothing` stores the round's own position.
  2. A one-tick stage with `Up = UpStoredStartPosition` (that stage's number), `PositionC = Target`, a `DesiredElevation` other than 0 and `LeadRotateElevatePositionC`. Its `DistanceFromPositionC` is then how far the target lies off the flight line. Add `DistanceToEndTrajectory` with a forward offset to reject a target behind.
  3. `RestartList` goes on to a firing stage (`NoTimedSpawns = false`) or back to the chase.

### Turning like a plane

From simulations of the steering code, engine test runs and planes flown in game at 80 to 140 m/s. [SOFT]: check the numbers on your own round.

- **Never give a plane a goal almost straight behind it.** A round turns the shortest way to its goal in any direction and knows no level turn, so a small height difference makes a half loop or a dive. With the goal more than about 130 degrees off the nose, first fly a stage with a goal to the side at the same height (`AngleOffset` gives a level direction), then turn to the target.
- **Keep `Aggressiveness` x speed² / distance to the goal below the stage's acceleration** (`AccelPerSec` x `AccelMulti`). Above it, a goal behind the round pushes it straight away, jerking left and right. At 120 m/s, `Aggressiveness` 2.3 and 60 m/s², a goal behind must be more than 550 m off. A turn-in goal some 3.5 km out, in the target's direction, rolls most evenly.
- **To turn toward a target, aim at a point in its direction, never at an `Orbit`,** which always goes clockwise.
- **Start an `Orbit` from inside its circle, flying outward.** Fly to the centre, on past it, and start about halfway out. A round that joins on its way in, or the wrong way round, has the orbit's goal close behind it, loops, and can hit the ground.
- **Set a pull-up's height from the target, not from `Surface`.** `Elevation = Surface` measures at the goal's own place: with a goal past the target, over a valley, "180 m up" can lie below the round. Use `Elevation = Nothing` with `LeadRotateElevatePositionC` and `DesiredElevation` until the round is clear, then `Surface`. Put an overhead goal far up (4,000 m, not 400).
- **Set `ModelMaximumAngleToRotate` to about 100 in flying stages.** It limits nose and wings together: at 60 the wings come late and the plane seems to slide sideways, at 240 it jerks. In a one-tick stage, and one tick after it, use about 30, or the wings shake.
- **Use `ModelRelativeToGravity` where a dive starts.** `ModelAcceleration` rolls the plane onto its back there.
