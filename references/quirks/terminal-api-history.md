# WeaponCore quirks: Terminal, API, multiplayer, history and unconfirmed reports

Tags and citation rules: `references/quirks.md`. Citations are `file:line` at WeaponCore `6e01748`, paths under `Data/Scripts/CoreSystems/`.

## 9. Terminal, HUD and saved settings

- **A fixed weapon with unguided ammo has no targeting controls.** [HARD] `EntityComp/Controls/TerminalHelpers.cs:449-519` show target-type toggles only when the weapon tracks or has guided ammo.
- **Weapon settings live in the block's mod storage and survive a subtype swap.** [HARD] `EntityComp/EntityData.cs:23-38` stores them under WeaponCore's storage GUID (`75bbb4f5-4fb9-4230-beef-bb79c9811501`); on load `ProtoWeapon.cs:28-45` turns off target types the new weapon cannot track. Shoot mode, ranges and overrides carry over into a replaced block.
- **The shoot mode defaults to `AiShoot` ("Auto (AI Controlled)").** [HARD] `ProtoWeapon.cs:616`. See §10 for why that matters to scripts.
- **The reticle and click-to-target work only while the game's camera is the controlled cockpit's, a remote control's, a turret's or a camera block's.** [HARD] `Session/SessionRun.cs:205`. A mod that switches to its own camera (spectator view) turns them off.
- **In third person and camera-block view WeaponCore aims from the camera, not the cockpit.** [HARD] `Ui/Targeting/TargetUiSelect.cs:103-113`: the target ray starts at the camera and runs through the pointer. In first person it runs along the cockpit's forward, unless Alt is held. So a plugin camera that leaves the cockpit in control and in third person aims WeaponCore where it looks.
- **WeaponCore's client keys** [HARD] (defaults in `Definitions/SerializedConfigs/CoreSettings.cs:234-245`, read in `Ui/UiInput.cs:108-245`; players can rebind the named ones). Check a mod's or plugin's own bind against them:

| Key | Does |
| :--- | :--- |
| Left mouse; right mouse | Fires; selects the target. |
| Middle mouse (`MenuButton`) | Handheld weapons: paints or locks a target (§3). |
| Mouse wheel; Page Down, Page Up (`CycleNextKey`, `CyclePrevKey`) | Next or previous target, unless the server sets `DisableTargetCycle`. Blocked while Ctrl or Shift is held (`TargetUiSelect.cs:381`); the wheel also while Alt is held, and in camera-block view (`:85`). |
| Ctrl released in third person | Steps the reticle: none, dot, crosshair (`TargetUiSelect.cs:22-35`). |
| Alt held, Shift released | Clears the focus target (`TargetUiSelect.cs:79`). |
| Ctrl + R (`ControlKey`) | Weapon debug report, when not controlling a WeaponCore grid. |
| Numpad 0 (`ActionKey`), Numpad . or Delete (`InfoKey`) | Held with the arrows or + and -, moves and sizes the HUD; switches the HUD's detail. Only while controlling a WeaponCore grid. |

  So a plugin's own Alt + wheel is free, while a plain wheel also changes the target and Ctrl + wheel steps the reticle when Ctrl is released. `/`, `'` and `\` are bound by neither WeaponCore nor the game's defaults (`Sandbox.Game/Sandbox/MySandboxGame.cs:1155-1276`), which use every letter.
- **Your own terminal control or toolbar action on a WeaponCore block must wait until WeaponCore has made its own.** [HARD] fork `a379304`. All conveyor sorter weapons share the game's one control list for sorters, and WeaponCore edits it once, when the first sorter weapon appears (`Session/SessionEvents.cs:79-83`; for weapons in the world at load, `EarlyInitControls`). Every control already there is hidden on WeaponCore blocks (`Session/SessionControls.cs:651-668`), and every action without `OnOff`, `WC_` or `Control` in its id is switched off on them (`:394-403`; ids holding `Shoot` have rules of their own).
  - **Symptom:** a control added too early is missing from your weapon, and its action shows on plain conveyor sorters instead.
  - **When:** the edit is queued with `InvokeOnGameThread`, so a mod that adds its controls in the block's first `UpdateOnceBeforeFrame` can get there first when the session's first sorter weapon is placed by hand, added to a grid already there, or pasted. Weapons already in the world at load are safe. Reproduced in a test-harness run, 2026-12-30.
  - **Fix:** add yours only once `block.GetProperty("WC_Projectiles") != null`; WeaponCore creates that property right after the edit. Saved toolbar slots survive the wait, since the game looks the action up by id each time.
- **WeaponCore saves no round in flight,** nor the magazine a reload has already taken out of the inventory. [HARD] `EntityComp/Parts/Weapon/WeaponReload.cs:367` removes it when the reload starts, and a load resets the reload counters (`ProtoWeapon.cs:76-83`). A mod whose rounds are worth keeping (drones, aircraft) has to save and return them itself.
- **[SOFT] Mods that rewrite block storage can wipe WeaponCore settings** (a ship-core mod did, 2024).

## 10. API calls

Loading and method list: [`api.md`](../api.md) and [`api_methods.md`](../api_methods.md).

- **`ToggleWeaponFire(on)` is ignored while the weapon is on `AiShoot`.** [HARD] `Session/SessionUpdate.cs:576`: an "On" trigger counts only when the shoot mode is not `AiShoot` or the signal is manual. The API has no setter for the mode, but a mod can set it through WeaponCore's own terminal combobox: `block.SetValue<long>("WC_Shoot Mode", 1)` (the `ShootModes` enum: 0 `AiShoot`, 1 `MouseControl`, 2 `KeyToggle`, 3 `KeyFire`). The control id is `"WC_" + "Shoot Mode"` (`EntityComp/Controls/TerminalHelpers.cs:19`, `:1131`), and its setter `RequestShootModes` (`EntityComp/Controls/Weapon/WeaponUi.cs:615-620`) does nothing until the platform is ready and no shoot request is pending. On the server it applies at once; on a client it is sent to the server (`EntityComp/Parts/Weapon/WeaponComp.cs:591-600`). Without such a mod, save the weapon on Mouse Control.
- **`ToggleWeaponFire(on)` waits for a target on guided ammo and on turrets.** [HARD] `Definitions/SerializedConfigs/AmmoConstants.cs:454` sets `RequiresTarget` when the active ammo's `Guidance` is not `None` (and not `OverrideTarget`) or the weapon tracks targets. `Session/SessionUpdate.cs:841` then fires only with a target, `AllowNoTargetFiring`, or a manual signal, and `ToggleWeaponFire` sends `Signals.On` (`Api/ApiBackend.cs:1157`). A fixed gun with AI off fires its unguided ammo on the call but holds its Smart ammo forever. [SOFT] seen in a test-harness run, 2026-12-07: the same fixed flak gun fired 0 shells on Smart ammo and a full clip on unguided ammo.
- **`GetMaxWeaponRange` returns 0 until the weapon is ready.** [HARD] `Api/ApiBackend.cs:1180` checks `Platform.State == Ready`; right after spawn or placement the platform is still initialising. Retry later.
- **`SetBlockTrackingRange` clamps and can do nothing.** [HARD] `ApiBackend.cs:1258` onward: the range is clamped to `min(MaxTargetDistance, max trajectory)` and the call is skipped while the platform is not ready.
- **`SetProjectileState` either ends a round or changes it, never both in one call.** [HARD] `Api/ApiBackend.cs:1624-1652` at fork `a379304`. It works only on rounds of a weapon you watch with `MonitorProjectileCallback`.
  - **End (`true`):** position, velocity and damage are ignored. To turn a round and end it, call twice.
  - **Change (`false`):** the velocity is **added** to the round's own. Pass `Vector3D.MinValue` or `float.MinValue` to leave a value alone.
  - **An ended round still spawns its on-end fragment** under the usual arming rule ([`approach-flight.md`](approach-flight.md), "Ending a stage or a round"). The fragment flies along the parent's velocity plus one tick of its own `AccelPerSec` in the parent's old `Direction` (`Projectiles/Projectile.cs:309-320`; ammo with no acceleration adds its full `DesiredSpeed` instead). Subtract that for an exact heading.
  - **To give a drone an order in flight,** end its round and let a fragment with other approach stages take over. No approach condition reads a signal from a script; moving the round only shifts the distance conditions (`Projectile.cs:1561-1682`).
  - **In multiplayer with `Sync.Full`** the server spawns the fragment and sends it to clients (`ProjectileTypes.cs:626`, `:696`), but it does not send an end made through the API: death packets go out only for hits and rounds shot down (`Projectile.cs:403-406`, `Session/SessionDamageMgr.cs:77`, `:125`). End the parent on each client too, or it flies on there.
- **The mod API copy (`CoreSystemsApiDefs.cs`) lags CoreParts.** [HARD] At `6e01748` it lacks `ValidControlModes` (29) and `AllowAnyAmmmo`/`AllowAnyAmmmoDefault` (32/33). Reading those through `GetCoreWeapons` definitions returns defaults.

## 11. Multiplayer and performance

- **Animating your own part on a vanilla turret subpart makes WeaponCore keep every part of that weapon up to date.** [HARD] `EntityComp/PlatformInit.cs:255-263`, `EntityComp/ModelSupport/RecursiveSubparts.cs:81-96`: when an animated part sits directly under a vanilla turret subpart (missile or gatling base or barrels; the Workshop fork `4da52ab` adds the interior and autocannon turrets, `Session/SessionFields.cs:224`), and the block is not a conveyor sorter, all the weapon's named parts get `NeedsWorldMatrix`. They are then recalculated whenever the turret or its grid moves. WeaponCore logs "is forcing NeedsWorld on all subparts" and says it will "greatly increase cpu usage"; the cost has not been measured. Under a subpart with any other name it does not happen. The flag is never cleared when a block is removed (`PlatformInit.cs:62-75`), and WeaponCore reuses the object, so a later block of another type can inherit it.
- **[SOFT] WeaponCore's projectile sync options (`Full`, `PointDefense`, `OnHitDeath`) were unfinished for years** and caused desync when tried (2023-2024). Full sync works on recent builds but costs bandwidth: use it for few, long-lived projectiles (torpedoes, drones), not missile swarms.
- **[SOFT] Some players cannot fire a turret they control while others can** (upstream issue #186, open).
- **[SOFT] Weapon sequence IDs have multiplayer input problems** (upstream issue #187, open).
- **[SOFT] Keen's turret target search keeps running on vanilla turret types under WeaponCore** (every 10 ticks, server side), work WeaponCore then ignores; a server plugin can skip it.
- **A round that jumps forward and back at a steady speed: check two outside causes before changing its definition.** WeaponCore moves a round once per tick and places its model and lines at that same point ([HARD] `Projectiles/Projectiles.cs:271-272`, `:447`, `:588-596`), so in single player a steady round moves evenly.
  - **A frame-smoothing client plugin:** ask whether the player runs one, and have them turn it off and look again. [SOFT] It was the cause for a 200 m/s torpedo (2026-12-20).
  - **An old Workshop copy of WeaponCore:** in the upload of 2026-12-21 carrying fork `4da52ab`, before the 17:30 UTC one, a legacy-guided Smart round (no `DegreesPerSecLimit`) over its speed cap flies at 1 m/s (§12). [HARD] `BDCarrillo/WeaponCore` `4da52ab` `Projectiles/Projectile.cs:924`; the 17:30 UTC upload adds parentheses there, so `speedCap` scales legacy guidance too (read in the installed copy). `python scripts/check_wc_sync.py --fetch` on that PC prints its copy's upload time; "same code as fork head `4da52ab`" means the copy has the bug.
  - In multiplayer, `Full` sync also corrects a round's position in steps (`Projectiles/Projectiles.cs:274-287`).

## 12. Fixed upstream (history)

| Problem | Fixed in |
| :--- | :--- |
| Point-defence fire distribution never moved a turret off a live target: a turret got its assignment only when it next looked for one. The loop that hands out new targets lost its caller in `f2377db` (2026-04-11), and master `6e01748` still has none. Balance tests of fire distribution from before the fix need a rerun. | Workshop fork `f8ec868` (2026-12-29, on the Workshop 2026-12-31) (§4). |
| `TotalAcceleration` was not the metres per second it says: WeaponCore added up the squares of the speed changes, launch speed included, and compared them with the square of the limit (`Projectiles/Projectile.cs:872-876`, `Projectiles/Projectiles.cs:249-251`), so a round's budget lasted far longer than written. | Workshop fork `ecfa305` (2026-12-31); not on master at `6e01748`. Ammo tuned before then runs out of thrust sooner: set the limit again. |
| Full-sync rounds and their fragments stopped updating for other players once their launcher was destroyed. | Workshop fork `df11cd7` (2026-12-31) (§21). |
| A grid already under one field EWAR effect ignored any second type of effect (`Session/SessionEwar.cs:160`). | Workshop fork `eb6c843` (2026-12-28); not on master at `6e01748`. |
| Placing the first `SmallMissileLauncherReload` hid WeaponCore's terminal controls on every `SmallMissileLauncher` weapon until the world reloaded (`AlterControls` wrapped WeaponCore's own shared controls, `Session/SessionControls.cs:651`). | Workshop fork `98e3bf7` (2026-11-27); not on Ash-LikeSnow master at `6e01748`. |
| Workshop fork `0b0b547` (2026-12-19) to `edc89ad` (2026-12-20) read `MaxLateralThrust` as a heading turn limit in radians per tick: 1 or more left a basic Smart round with no thrust or steering, 0 meant 0.0001 rad/tick, and at `0b0b547` Advanced steering never updated the heading. | Reverted in Workshop fork `4da52ab` (2026-12-21); its replacement is `DegreesPerSecLimit` (§8). |
| Workshop fork `4da52ab` capped Smart rounds without `DegreesPerSecLimit` at 1 m/s instead of their speed cap (`Projectiles/Projectile.cs:924` multiplied only the `DegreesPerSecLimit` branch by `speedCap`), so they re-accelerated from 1 m/s each time they reached top speed. | Workshop upload of 2026-12-21 17:30 UTC (one-line fix by BDCarrillo; on GitHub since fork `a379304`, 2026-12-23). |
| A fragment pattern with `AdvOffset` added each fragment's offset to the next one's origin, so offsets stacked (`Projectiles/Projectile.cs`, spawn loop). | Workshop fork `8d967ff` (2026-12-17); not on master at `6e01748`. |
| The Force Reload action and terminal button were missing on weapons whose `MagazineSize` is 1 but load several magazines (`MagsToLoad` above 1) (`EntityComp/Controls/TerminalHelpers.cs:266`, `:299`). | Workshop fork `06dea64`, `f35e738` (2026-12-11); not on master at `6e01748`. |
| The first block line-of-sight ray ignored voxels, so turrets with unguided ammo could pick blocks behind terrain (§3). | Workshop fork `4420bcd` (2026-12-19); not on master at `6e01748`. |
| WeaponCore's built-in vanilla torpedo and some vanilla ammo had no shield damage settings (`Coreparts/Definitions/AmmoTorps.cs`, `AmmoTypes.cs`). | Workshop fork `06dea64`, `9b1470a` (2026-12-11, 2026-12-18). |
| Turrets firing Smart rounds at projectiles ignored `AimingTolerance` (issue #175). | `95b8095` (2026-06-09) |
| End-of-life particles and travel sounds needed a tracer (`TracerBase.Enable`) (issue #176). | `2f9b7d4` (2026-06-08) |
| Clients missed shots of heat-based weapons on dedicated servers (issue #172). | Heat sync, `d85bd04` (2026-05-01) and later |
| `TimedSpawns` with `GroupSize` or `GroupDelay` 0 gave NaN DPS, zeroing the threat score so turrets ignored the weapon. | Guarded now: `AmmoConstants.cs:1851-1852` treats 0 as 1. |
| [SOFT] `GiveUpAfter` made turrets stop after one burst; `ClosestFirst` misbehaved (2023). | Unknown; recheck before relying on either. |
| [SOFT] A laser's first hit did no damage, so packs added a second beam or fragment (2022). | Unknown. |
| [SOFT] EWAR effects and explosion damage broke in WeaponCore 2 updates (2022). | Fixed later; EWAR stayed unreliable enough that servers test it first. |

## 13. Reported but not confirmed

Field reports this skill could not confirm in source at `6e01748`. Test before acting on them.

- "Armor `DamageScales` do not apply to area damage" (2025): current source applies them per block (§7, `references/quirks/firing-damage.md`).
- `Beams.VirtualBeams`, `ConvergeBeams` and `RotateRealBeam` "broken": not traced.
- Gatling turrets on enemy grids could not be picked by subsystem targeting (2022): not traced.
- `DecayPerShot` not working on warheads (2023): not traced.
- Weapons built as conveyor sorters did not group with other weapons in the terminal (2022): not traced.
- `ArgumentNullException` in `RecursiveSubparts.CheckSubparts()` on world load (upstream issue #189, open).
