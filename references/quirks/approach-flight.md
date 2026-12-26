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
