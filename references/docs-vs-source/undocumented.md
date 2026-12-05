# Docs vs source: behaviour neither doc covers

Behaviour in WeaponCore `6e01748` that neither the CoreParts comments nor the WeaponCore wiki mention. Each is [HARD]; the citation and the workaround are in the quirks section named.

| Behaviour | Where |
| :--- | :--- |
| Grids with an `OffenseRating` of 0 or less are never auto-targeted unless they are the focus target. | `references/quirks/targeting-pd-aiming.md`, "Targets with no threat score are ignored" |
| The server's `MaxHudFocusDistance` caps every weapon's targeting range. | same file, "Targeting range is capped by the server" |
| Vanilla `<TargetingGroups>` in block SBCs are ignored. | same file, "Vanilla `<TargetingGroups>` in block SBCs are ignored" |
| Which blocks count as armor (and as heavy) comes from words in their subtype names. | `references/quirks/loading-units.md`, "Which blocks count as armor comes from their subtype names" |
| Hit particles are not drawn beyond 600 m unless `Extras.MaxDistance` is set; its default is 0. | same file, "Hit particles are culled beyond 600 m unless you set a distance" |
| WeaponCore renames a mod definition on a vanilla weapon subtype to its built-in `PartName`. | same file, "WeaponCore renames definitions that sit on vanilla weapon subtypes" |
| A second `PartDefinitions(...)` call replaces the first list. | same file, "Calling `PartDefinitions(...)` twice keeps only the last list" |
| A `ModelName` without a leading backslash loads from the game's own content. | same file, "`ModelName` without a leading backslash loads from the game's own content" |
| A fixed weapon auto-fires at projectiles only with Smart or Drone ammo. | `references/quirks/targeting-pd-aiming.md`, "A fixed weapon auto-fires at projectiles only with Smart or Drone ammo" |
| Anti-smart flares decoy allied missiles too; only the flare's own construct is spared. | same file, "Anti-smart flares skip their own construct's missiles but hit everyone else's" |
| A reload restarts the burst count, so `ShotsInBurst` counts from each new magazine. | `references/quirks/firing-damage-drones.md`, "A reload restarts the burst count" |
| Muzzles fire in turn, not together. | same file, "Muzzles fire in turn, not all at once" |
| End-of-life bursts take a flat `HealthHitModifier` from each projectile in the radius, with no falloff. | same file, "End-of-life bursts against projectiles hit each projectile in the radius for the flat `HealthHitModifier`, with no falloff" |
| `ToggleWeaponFire` from the API is ignored while the weapon is on "Auto (AI Controlled)". | `references/quirks/terminal-api-history.md`, "`ToggleWeaponFire(on)` is ignored while the weapon is on `AiShoot`" |
| Weapon settings live in block storage and survive a subtype swap. | same file, "Weapon settings live in the block's mod storage and survive a subtype swap" |
