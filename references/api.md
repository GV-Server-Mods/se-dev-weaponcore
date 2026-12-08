# Calling WeaponCore from a mod, plugin or PB script

Read this before writing code that talks to WeaponCore. Every method with its signature: [`api_methods.md`](api_methods.md) (generated) or `python scripts/query_wc_fields.py --api <Method>`. Citations: WeaponCore `6e01748`, paths under `Data/Scripts/CoreSystems/`.

## 1. Which API

| Caller | File to copy | Entry point |
| :--- | :--- | :--- |
| Mod script (ModAPI) or Torch plugin | `Api/CoreSystemsApiBase.cs` and `Api/CoreSystemsApiDefs.cs` (namespace `CoreSystems.Api`, class `WcApi`) | `Load(readyCallback, getWeaponDefinitions)` |
| Programmable block | `Api/CoreSystemsPbApi.cs` (class `WcPbApi`) | `Activate(Me)` |

Copy the files from the WeaponCore version your players run (the Workshop build comes from the BDCarrillo fork) and keep them unmodified, so the delegate names match.

## 2. Mod and plugin API

- **Load once per session, after WeaponCore is up.** `Load()` registers on mod message channel `67549756549` and sends `"ApiEndpointRequest"`; WeaponCore answers with a dictionary of delegates and `IsReady` turns true (`Api/CoreSystemsApiBase.cs:551-680`). Call it from `LoadData` or `BeforeStart`, use `readyCallback` to start work, and call `Unload()` in `UnloadData`. A second `Load()` without `Unload()` throws.
- **Every method is a no-op until ready.** The wrappers are `_delegate?.Invoke(...)`, so before the reply they return defaults (0, false, null) without an error. Check `IsReady`.
- **Mod messages never leave the machine.** The API works wherever WeaponCore runs: on the server for authority, on clients for display. A client-side call that changes state (`SetAiFocus`, `ToggleWeaponFire`) is not automatically sent to the server; check each method's comment, and `SetValidateWeaponTargetFunc` says outright it is not networked.
- **Definitions through the API** come from `GetAllWeaponDefinitions` as protobuf bytes; `Load(getWeaponDefinitions: true)` fills `WeaponDefinitions` using `CoreSystemsApiDefs.cs`. That copy lags CoreParts (it lacks `ValidControlModes`, `AllowAnyAmmmo` and `AllowAnyAmmmoDefault` at `6e01748`), so those read as defaults.
- **Weapon IDs.** Methods taking `weaponId` mean the part index on a multi-part block; get the map with `GetBlockWeaponMap`.

## 3. Programmable block API

- `Activate(Me)` reads the PB's `WcPbAPI` terminal property and fills the delegates (`Api/CoreSystemsPbApi.cs:78-80`). It returns false when WeaponCore is not loaded or the PB API is turned off.
- PB calls take terminal blocks and entity IDs and return `MyDetectedEntityInfo`; servers can conceal block names and sizes in target info (Workshop fork `3593880`).
- `GetSortedThreats` and friends see only what the grid's WeaponCore AI sees, inside the server's targeting cap (`Ai/AiSupport.cs:221`).

## 4. Pitfalls

Details and code in [`quirks.md`](quirks.md) §10:

- `ToggleWeaponFire(on)` does nothing on a weapon in **Auto (AI Controlled)** shoot mode. The API has no setter for the mode; a mod sets it with the terminal property `WC_Shoot Mode`, otherwise save the block on Mouse Control.
- `ToggleWeaponFire(on)` on guided ammo or a turret waits for a target unless the weapon has `AllowNoTargetFiring`.
- `GetMaxWeaponRange` returns 0 and `SetBlockTrackingRange` is skipped until the weapon platform is ready, which takes a moment after a grid spawns or a block is built.
- `SetBlockTrackingRange` clamps to the weapon's own maximum.
- Threat lists skip grids with no threat score (unarmed or unpowered) unless painted.

## 5. MES and other frameworks

How Modular Encounters Systems drives WeaponCore weapons (range clamping, shoot mode, flares) lives in the se-dev-mes skill, its `third_party_integrations.md` §1. That skill's `wc_shootmode.py` reads and sets saved shoot modes in prefabs.
