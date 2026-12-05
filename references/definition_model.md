# How CoreParts definitions reach WeaponCore

Read this before writing or reorganising a CoreParts mod, or when a definition "does nothing". Citations: WeaponCore `6e01748`, paths under `Data/Scripts/CoreSystems/`; CoreParts `2a19046`, paths under `Data/Scripts/CoreParts/`. Field-by-field reference: [`definition_fields.md`](definition_fields.md).

## 1. Delivery

1. Every CoreParts mod compiles the same `Parts` class into its own mod script. The `Parts()` constructor in `MasterConfig.cs` calls `PartDefinitions(...)`, `ArmorDefinitions(...)`, `SupportDefinitions(...)`, `UpgradeDefinitions(...)`, `ProjectileTags(...)` and `ProjectileTagAssignments(...)`; each fills one array of a `ContainerDefinition` (`script/PartCompile.cs:18-50`). Each call **replaces** its array, so one call per kind.
2. `script/Slave.cs` serializes that container with `MyAPIGateway.Utilities.SerializeToBinary` (protobuf) and sends it as mod message **7771**. It sends on load and again whenever WeaponCore asks with message **7772**, so load order between WeaponCore and part mods does not matter for delivery (WeaponCore registers and asks at `Session/SessionRun.cs:412-413`).
3. WeaponCore deserializes it in `Session/SessionModHandlers.cs:21`. A failure is swallowed and the old `WeaponDefinition[]` format is tried; a mod with a broken `Structure.cs` simply contributes nothing.
4. `SetModPath` stores the sending mod's folder in each definition (`ModPath`); WeaponCore joins model, particle and texture paths that start with `\` to it.

## 2. Protobuf rules that bite

- **Numbers, not names.** WeaponCore reads each field by its `[ProtoMember(n)]` number from its own `Definitions/CoreDefinitions.cs`. Your mod's `script/Structure.cs` must give every field the same number and a compatible type. Enums travel as integers, so an enum whose members are numbered differently arrives as a different member (the `ModelRelativeTo` shift in [`quirks.md`](quirks.md) §1).
- **Unset means the C# default.** Protobuf sends nothing for a default value, so WeaponCore sees `0`, `false`, `null` or the zero enum member. Several fields treat 0 as "use a fallback" (`InventoryFillAmount` → 0.75, `DurabilityMod` → 0.25/0.05, `EnergyMagazineSize` → derived); `definition_fields.md` notes them.
- **Fields WeaponCore no longer reads** keep their number but are commented out in `CoreDefinitions.cs` (`OtherDef.MuzzleCheck`). Setting them does nothing.
- **Keeping `Structure.cs` current**: copy `Data/Scripts/CoreParts/script/` from upstream CoreParts when WeaponCore adds fields; never edit numbers by hand. `audit_coreparts.py` compares your copy with WeaponCore's.

## 3. Which definition wins

| Situation | Result | Source |
| :--- | :--- | :--- |
| Two weapon definitions on one block subtype, same `PartName` and same `HardWare.Type` | The higher `DefinitionPriority` replaces the other; on a tie the first loaded stays | `Session/SessionInit.cs:330-359` |
| Same subtype, different `PartName`s | Both load: a multi-weapon block | same |
| A mod definition on a vanilla weapon subtype | Competes with WeaponCore's built-in definition (priority `int.MinValue`, so any mod value wins) | same |
| A mount on a vanilla subtype with a different `PartName`, or a non-`BlockWeapon` type | Split into a definition carrying the built-in `PartName` | `Session/SessionModHandlers.cs:136-200` |
| Upgrade or support definitions | Attached to the weapon or armor with the matching `PartName` | `Session/SessionModHandlers.cs:204-260`, `Session/SessionInit.cs:662`, `:823` |
| Two projectile tag namespaces with the same name | Higher `DefinitionPriority` wins | `Session/SessionModHandlers.cs:115` |

Use priority on purpose: a balance pack that overrides another mod's weapon sets a higher `DefinitionPriority` and the same `PartName`. A unique `PartName` keeps definitions apart.

## 4. Names and keys

- **`PartName`** identifies a weapon part: priority matching, upgrades, server weapon overrides (`WeaponOverride.PartName`, `Definitions/SerializedConfigs/CoreSettings.cs:149`) and anything that looks weapons up by name.
- **`AmmoRound`** identifies an ammo: fragment and pattern lookups (inside the weapon's `Ammos` list only), server ammo overrides (`AmmoOverride.AmmoName`, `CoreSettings.cs:81`), and the terminal name when `TerminalName` is empty. Keep it unique within each weapon.
- **`AmmoMagazine`** is the SBC magazine subtype; `"Energy"` means no physical ammo.
- **`MountPoints[].SubtypeId`** is the block subtype from the CubeBlocks SBC. Subpart names (`AzimuthPartId`, `ElevationPartId`, `MuzzlePartId`) drop the `subpart_` prefix.

## 5. Server overrides

The server's `CoreSystemsServer.cfg` (in the world's `Storage` folder for WeaponCore) can scale damage per block type and per ship size, and override single fields of named ammo, weapons and armor (`CoreSettings.cs:28-200`; expanded in the Workshop fork `9f0ef98`, 2026-10-20). Overrides are keyed by `AmmoRound` and `PartName`, so renaming either silently drops a server's override.

## 6. Built-in definitions

WeaponCore carries definitions for Keen's weapons (under `Coreparts/Definitions/`). Read them for working examples of vanilla blocks, including the Warfare 2 and 3 launchers. They are not shipped in CoreParts.

## 7. Where to look next

- Field meanings: [`definition_fields.md`](definition_fields.md) or `python scripts/query_wc_fields.py <name>`.
- Pitfalls by area: [`quirks.md`](quirks.md).
- Lint a mod: `python scripts/audit_coreparts.py --path <mod>/Data/Scripts/CoreParts`.
