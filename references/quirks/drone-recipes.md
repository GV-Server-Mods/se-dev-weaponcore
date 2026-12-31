# WeaponCore quirks: flying a whole drone sortie

Tags and citation rules: `references/quirks.md`. How a stage steers, and the settings behind each step below: §19 ([`approach-flight.md`](approach-flight.md)). Guns: §8 ([`guided-ammo.md`](guided-ammo.md)).

## 21. A drone sortie from launch to landing

[SOFT] unless marked [HARD]: worked out on one propeller fighter (120 m/s, 40 km `MaxTrajectory`) with simulations, engine test runs and flights in game. Take the method, and work out the numbers again for your own drone.

### Keep rounds and stages few

- **Use as few approach stages and round hand-overs as will sell the flight.** Every transition is a possible multiplayer desync and one more thing to get wrong. Add a round, leg or stage only when it visibly improves the flight.
- [HARD] Each player's game decides the stage changes itself. With full sync the server sends position and velocity at each stage end (`Projectiles/Projectile.cs:1788-1791`), but no stage number (`Definitions/SerializedConfigs/PacketTypes.cs:463`), unless `SyncApproachChanges` is on (fork `df11cd7`, below).

### Sync the drone's rounds

[HARD] Set `Sync = new SynchronizeDef` on every round that flies the drone (take-off, flying, landing), not on its bullets. It does nothing in single player (`Definitions/SerializedConfigs/AmmoConstants.cs:618`), so check it on a server with a second player. It costs bandwidth (§11).

| Field in `Sync` | Set | What it does |
| :--- | :--- | :--- |
| `Full` | `true` | The server sends other players each launch and hand-over, which their games then stop doing themselves (`EntityComp/Parts/Weapon/WeaponShoot.cs:305`, `Projectiles/ProjectileTypes.cs:625`), and each target change (`Projectiles/Projectile.cs:2918`). The other fields need it. |
| `PointDefense` | `true` for a drone with health | Sends its death to point defence (`Definitions/SerializedConfigs/AmmoConstants.cs:619`). |
| `OnHitDeath` | `true` | Sends its death on a hit (`Definitions/SerializedConfigs/AmmoConstants.cs:620`). |
| `PositionSyncInterval` | above 0 | Sends position and velocity every that many ticks (`Projectiles/Projectiles.cs:340-343`). |
| `PositionPatchWindow` | above 0, below the interval | Blends a correction in over that many ticks; 0 snaps (`Session/SessionNetworkCMethods.cs:757-759`). |
| `PositionUpdateOnRandomize` | `true` only with random target offsets | Sends position and velocity when an offset re-rolls (`Projectiles/Projectile.cs:2807-2809`). |
| `SyncApproachChanges` | `true` when a stage change matters and depends on more than age | The server sends each stage change with its run count and stored position, and other players' games follow it instead of ending stages themselves (`Projectiles/Projectile.cs:1583-1590`, `:2122-2147`). |
| `UseAltPositionPatch` | `true` only if corrections look jerky | Eases the error out like a spring, with no jump in speed, and ignores `PositionPatchWindow` (`Session/SessionNetworkCMethods.cs:853-885`). |
| `AltPatchTimeConstant` | 2 is the template's value | How fast that spring closes: higher is quicker and rougher. 0 or unset means 6 (`Definitions/SerializedConfigs/AmmoConstants.cs:646`). |

The last three rows are cited at the Workshop fork `df11cd7` and need CoreParts `52449ce`'s `Structure.cs`; master `6e01748` ignores them. [HARD] on that fork:

- **With `PositionSyncInterval` above 0, each update also carries the round's random state, health, age and fragment count,** each only when the ammo needs it (`Definitions/SerializedConfigs/AmmoConstants.cs:676-680`). No field turns this on.
- **Other players' games no longer pick targets for a full-sync round;** they wait for the server's (`Projectiles/Projectile.cs:3232-3236`).
- **Rounds and their fragments stay synced after their launcher is destroyed** (`Projectiles/ProjectileTypes.cs:641-645`, `Session/SessionNetworkCMethods.cs:586-622`).

[HARD] The separate `AmmoDef.Synchronize` switch is never read: it is declared and nothing else (`Definitions/CoreDefinitions.cs:751`).

### Plan the rounds

- **Give each phase its own round, chained by `Fragment.AmmoRound`:** take-off, flying and fighting, landing. Smart settings, top speed and health belong to a round, not to a stage.
  - Take-off: no `SteeringLimit`, which at walking pace swings the run off its line.
  - Flying: `SteeringLimit`, so the drone turns like a plane instead of braking and flipping.
  - Landing: `Aggressiveness` 0, so the last target's speed doesn't pull it off the line.
- **Pass a direction on by flying it.** The new round starts with no stored positions. Fly level along the deck at the hand-over, store a position in the new round's first stage, and take the line back to it.

### Fly it in legs

- **Split a turn, climb or dive into the fewest short stages that look flown, each with its own speed and pull** (`SpeedCapMulti`, `AccelMulti`). WeaponCore takes no speed for a turn or climb, gives none for a dive, and pulls at full strength at once, so one long stage looks like a missile.
- **Make a turn's first leg gentle** (here 0.6 s at half the full pull), so the wings roll over before the hard pull.
- **Get the numbers from the real craft:** fly the blueprint in an engine test and measure level, dive and climb speed, and the pull it can hold. Allow more pull than that near the ground; with the real figure, planes flew into it.

### Attack passes

- **Break off before the target and climb over it.** A drone dies on what it hits. Breaking off 110 m short and passing 150 m above cut ramming from 10 a minute to 0.7.
- **Tie the fly-past height to the ground, not to the target:** two duelling drones tied to each other climbed past 2,000 m.
- **Dogfight only targets with room below them** (here 170 m above the ground), and strafe the rest.
- **A strafing pass that looked right at 120 to 140 m/s:** run in 280 m up, dive from 1,180 m, fire from 720 to 300 m, pull up below 90 m, and turn back 1,250 m past the target. Diving from 1,500 m looked too far away.
- **Too close for a run?** Fly straight on to make room, then turn back.

### Measure with one-tick stages

Each measurement adds transitions, so measure only where the flight must branch. A stage that lasts one tick (`RelativeLifetime` 0) can put its goal where a distance condition reads a height or an angle, then branch with `ForceRestart` and `RestartList`. Give it a small `AccelMulti` and a `ModelMaximumAngleToRotate` of about 30, or the drone lurches.

- **Is the target in the air?** `PositionB = PositionA`, `PositionC = Target`, `Elevation = Surface`, `ElevationRelativeToC` and `TrajectoryRelativeToB` on, `DesiredElevation` 0. `DistanceToEndTrajectory` is then the target's height above ground or water.
- **Is the target behind?** Put the goal 1,000 m ahead and from there 1,000 m toward the target. Under 845 m from the drone means more than about 130 degrees off the nose.
- **Is the drone climbing?** Put the goal 1,000 m up and 1,000 m back along the path: the steeper the climb, the closer the goal.

### Land it

1. Turn for home on `Lifetime`, target or not, and start no new attack in the last 25 s.
2. Hand over to a landing round that can't hurt anything (`DamageScales.MaxIntegrity` tiny).
3. Circle until behind the ship and near its centre line. Store points on the ship with the `...LocalPosition` types, so they follow it as it moves.
4. Fly down a 5 degree slope in stages that end on `DesiredElevation`, slowing in as few steps as look smooth, since a speed cut is instant. Off the line at the last check: go round again.
5. Touch down, end the round soon after while it still rolls, and let the model fade out (§19, "A stage's look"). One model with the gear down does for the whole approach. A full stop in many small steps, with a model swap for each, streaked and looked worse in game. The rolling end itself has not been flown yet.

### Test it before anyone launches it by hand

Flight faults are rare ones (1 plane in 8, 10 in 300), so a few launches in game miss them.

- **An engine run** (SETestKit runs the real WeaponCore without the game) finds what a simulator leaves out, such as a valley behind the target.
- **A simulator built from the steering code** flies hundreds of sorties and counts: hit the ground, steepest dive, hardest pull, seconds to the first shot. Report those counts before and after each change.
