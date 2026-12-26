# WeaponCore quirks: advanced trails and flight sound

Tags and citation rules: `references/quirks.md`. Citations are `file:line` at the Workshop fork `a379304`, paths under `Data/Scripts/CoreSystems/`. Lines, tracers and texture colour: §14 ([`ammo-visuals.md`](ammo-visuals.md)).

## 18. Advanced trails (`AdvancedLines` trails) and flight sound

[HARD] unless tagged. `RunAv.cs` and `AvShot.cs` are in `AudioVisual/`.

- **The standard trail starts as a square end at the launch point.** Every piece is drawn at full width and colour, with `Textures[0]` only. To soften the start, use an advanced trail.
- **An advanced trail piece picks its material once, when it is made:** `Materials[(age / (effects level + DelayBetweenSpawns + 1)) % count]` (`RunAv.cs`, the `av.TrailDefs` loop). So the first entries can be fade-in pictures and the rest the normal trail texture.
  - The list wraps: make entries x (`DelayBetweenSpawns` + 1) longer than `MaxLifeTime`, or the fade-in plays again in flight. A higher effects level only slows the stepping.
  - A piece's texture runs from its newest end (x = 0) to its oldest (x = 1). For one even ramp over n pictures, picture k (from 0) fades from (k + 1) / n at x = 0 to k / n at x = 1.
  - Give each fade-in picture its own texture file. `UVOffset` and `UVSize` in a TransparentMaterial load without an error and do nothing: the game never copies them (`Sandbox.Game/Sandbox/Definitions/MyDefinitionManager.cs:7129`; `VRage.Render/VRageRender/MyTransparentMaterial.cs:89-90` sets 0 and 1).
- **`ColorFade` or `WidthFade` alone fades both** colour and width as a piece ages (`RunAv.cs:1028-1033`), on advanced lines too. The standard trail with `UseColorFade` keeps its width.
- **An advanced trail has no minimum width far away.** The standard one widens with camera distance (`AvShot.cs:752-755`). For a trail that shows from afar, use two or three entries with `MinViewDistance` and `MaxViewDistance`, wider each time.
- **A piece ends at the round's last position**, not at what it hit, so an advanced trail can run past the target by up to one tick of travel: 10 m at 600 m/s, 50 m at 3,000 m/s. [SOFT] For a railgun, a `P0.Z` of half a tick of travel splits the error.
- **A round's `TravelSound` is chosen once, at its start** (`AvShot.cs:1075`). WeaponCore never calls the emitter's `Update()`, so a cue's `DistantSounds` don't swap in as the round flies away.
