# WeaponCore quirks: ammo visuals

Tags and citation rules: `references/quirks.md`. Citations are `file:line` at WeaponCore `6e01748`, paths under `Data/Scripts/CoreSystems/`; shader citations are files under the game's `Content/Shaders/`.

## 14. Tracers, trails and lines

- **Line, trail and tracer textures add their RGB as light; alpha only hides the background.** [HARD] WeaponCore hands each billboard the definition's `Color` (times the faction colour, if set) with `BlendType` `Standard` (`AudioVisual/RunAv.cs:706-715`). The game's `Transparent/Billboards.hlsl` `CalculateColor` multiplies the texture sample by that colour, and `Transparent/OIT/Globals.hlsli` writes the result as premultiplied ("Switch to premultiplied alpha"; `PremultAlpha` writes it as is). So texture RGB times `Color` RGB is added as light whatever the alpha.
  - A texture with near-white RGB and its shape only in alpha glows evenly out to a hard outline, and a low alpha lets the background show through the glow. [SOFT] seen in game on a missile plume (2026-12-20): an orange flame over blue sky read as a flat pink wedge.
  - For a glow, put the falloff in the texture's RGB (RGB = shape); raise alpha only to hide what is behind.
  - Smoke textures such as vanilla `WeaponTrail` (white RGB, falloff in alpha) work with a dark `Color`, which adds little light.
- **A line or trail's `Color` is fixed light: dark against a day sky, bright at night.** [SOFT] seen in game (2026-12-20): the sun does not light billboards, but eye adaptation scales the whole frame, so a trail at `Color` 0.4, 1, 2, 1 on `WeaponTrail` read as a dark blue band by day and a glowing light blue at night. Set RGB for the night look first (halve it if it glows), then lower `Color` alpha so the day sky shows through: alpha sets only coverage (above). Check every trail colour by day and by night.
