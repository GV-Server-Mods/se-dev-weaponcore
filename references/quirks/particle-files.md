# WeaponCore quirks: particle files (SBC) used by weapons and ammo

Tags and citation rules: `references/quirks.md`. How the game reads the particle effects a CoreParts definition names. Citations are decompiled game code (1.211.019) or shaders under the game's `Content/Shaders/`, unless they name `CoreSystems/`. Timer length and emitter places: §15 ([`ammo-visuals.md`](ammo-visuals.md)).

## 17. Particle files: keys, loops, lights and emitters

[HARD], read in code, unless a bullet is tagged [SOFT]. Short paths: `Particles/` is `VRage.Render11/VRage/Render11/Particles/`; `Render.hlsl`, `Emit.hlsl`, `Globals.hlsli` and `Simulation.hlsli` are in `Transparent/GPUParticles/`.

A changed particle `.sbc` needs only a world reload, not a game restart: the game empties its particle library as a world closes (`Sandbox.Game/Sandbox/Game/World/MySession.cs:4959`) and fills it from the files at the next load (`Sandbox.Game/Sandbox/Definitions/MyDefinitionManager.cs:6184-6224`).

### Time

- **Outer keys are seconds; keys inside a `Value2D` are fractions of each particle's life.** Nothing rescales either by `Length` or `DurationMin` (`VRageRender/Animations/MyAnimatedProperty.cs:735`, `Globals.hlsli:238-241`). Values run in a straight line between keys. A `Particles per second` key at 0.02 in a 5 s effect is reached after 0.02 s, about one frame.
- **Curves inside a `Value2D` have exactly four keys:** `Color`, `Color intensity`, `Acceleration factor`, `Radius`, `Thickness`, `Emissivity`. The first counts as birth and the fourth as death whatever `Time` they carry; only the second and third use theirs (`VRage.Render/VRage/Render/Particles/MyParticleGPUGenerationData.cs:1001-1040`). Keys past the fourth are ignored, and missing ones read 0 when the property has one outer key, or whatever another curve left there when it has more, so a two-key curve meant to hold its value fades out. Fill a short curve up to four by repeating its last value, or with points along its straight line.
- **`Loop` repeats every `DurationMin` (or a random time up to `DurationMax`), never every `Length`** (`Particles/MyRenderParticleEffect.cs:112-116`, `:354-360`).
- **A loop restarts only lights and `Particles per frame`** (`Particles/MyParticleLight.cs:156-182`, `Particles/MyParticleGPUGeneration.cs:153-166`). `Particles per second` and the other part settings run on from the effect's start (`:125`, `:149`).
- **A low `Particles per second` starts dark.** [HARD] The first particle comes 1 / rate seconds after the effect starts, because the count builds up from 0 (`VRageRender/MyGPUEmitter.cs:132-134`), and an ammo effect starts over each time its round comes back on screen ("Off screen" below). For a flame of a few long-lived sprites, give the rate a second key: high at 0, falling to the normal rate at 0.1 s. A `Particles per frame` key can't do this in a loop, since it fires again on every loop.
- **To show a layer on only some shots, let `Life var` reach below zero.** [HARD] A particle lives `Life` + `Life var` x a random number from -1 to 1 (`Globals.hlsli:228-235`), and one whose life is no longer than a frame dies before it is ever drawn (`Simulation.hlsli:89`, `Simulation.hlsl:79`). For a layer seen on a share p of shots and lasting at most T seconds, at 60 frames a second: `Life var` = (T - 1/60) / (2p), `Life` = T - `Life var`. A negative `Life` is fine; keep `DurationMin` above T. Each layer rolls for itself, and the share shifts a little with frame rate.
- **Low shader quality makes a quarter of the particles.** [HARD] `VRageRender/MyGPUEmitters.cs:68-71`. An emitter whose rate x `Life` is below 4 blinks there.
- **`Loop` on with `DurationMin` 0 restarts every frame**, so a light stays on its first key and never fades in. `Loop` off with `DurationMin` and `DurationMax` 0 plays the keys once and then holds the last one, without end.
- **An ammo effect that ends by itself is let go.** WeaponCore keeps hold of an ammo particle only if it loops or its `DurationMax` is 0 (`CoreSystems/AudioVisual/AvShot.cs:1108-1110`); any other plays out where it was started, or on the round's model if it has one.
- **An ammo or muzzle effect's pictures outlive it unless `Extras.Restart` is on.** `Restart` doesn't restart anything: it clears the live particles at once when the round ends (`CoreSystems/AudioVisual/AvShot.cs:1304`) or the gun stops firing (`CoreSystems/AudioVisual/RunAv.cs:1361`). Off, emitting stops but particles already out live their whole `Life`, and with `Motion inheritance` 1 they then hang still in the air. Turn it on for a short-lived round that carries an effect along, such as a drone's muzzle flash.
- **A muzzle effect (`HardPoint.Graphics.Effect1`, `Effect2`) loops when its file says so, whatever `Extras.Loop` says** (`CoreSystems/AudioVisual/RunAv.cs:1385-1403`, `CoreSystems/EntityComp/Parts/Weapon/WeaponShoot.cs:185`). A looping file gives one effect from the first shot until firing stops, with its own rhythm. For a flash in step with every shot, use a file with `Loop` off and a `DurationMin` above 0, and vary it with random parts (`Angle var`, `Velocity var`), since atlas frames are the same at every shot.

- **A gun has one muzzle-effect distance: the larger `Extras.MaxDistance` of `Effect1` and `Effect2`.** Within it both effects play, beyond it neither, checked every 20 ticks against the block (`CoreSystems/Definitions/CoreSystems.cs:701-706`, `CoreSystems/Session/SessionUpdate.cs:602-611`). With neither set it is 0 and the gun shows no muzzle effect. The particle file's own `DistanceMax` applies on top.

### Lights

- **A higher light `Falloff` gives a flatter light, a lower one a light bunched at its centre.** The game turns the written number F into 1 / (0.001 + (F / 1.5)³) (`VRage.Render11/VRage/Render11/Scene/Components/MyLightComponent.cs:185-186`), and the shader fades by 1 / (1 + that x d²) times (1 - d⁴)³, d being distance / range (`Lighting/LightingModel.hlsli:18-27`). Brightness halfway out, against the centre: F 0.5 = 11%, F 1 = 45%, F 3 = 80%, F 25 = 82%.
- **Light variance is rolled again every `Variance Timeout` seconds** (default 0.1), as plus or minus the written amount for range and intensity (`Particles/MyParticleLight.cs:137-185`).
- **Start a light at `Falloff` 1 and tune it in game in a particle editor.** [SOFT] For a softer light, lower the intensity over a longer range; raising `Falloff` flattens it into a disc.
- **Flicker little and often.** [SOFT] Start with `Variance Timeout` about 0.05 s, `Range var` up to about 10% of the range and `Intensity var` up to about 30% of the intensity. Larger swings strobe, a risk for players with photosensitive epilepsy.
- **To fade a light in, key its intensity from 0 with `Loop` off and `DurationMin` and `DurationMax` 0.** It then rises once and holds. It rises again each time the round comes back on screen (below).

### Size and shape

- **`Distance scaling factor` multiplies a particle's size by 1 + factor x metres from the camera** (`Render.hlsl:72`; default 0). At 1 km, 0.001 doubles it and 0.01 makes it 11 times larger. A streak grows in length as well as width.
- **A particle fades out as it nears a surface behind it, over 0.3 m x `Soft particle distance scale`** (default 1; `Math.hlsli:249-256`). A lamp on a hull therefore loses its middle: use about 0.05 for a hard edge, or a `Camera bias`, which moves the emitter that many metres, times the effect's scale, toward the viewer (`MyGPUEmitter.cs:172-177`).
- **`Radius var` is not a random spread:** every particle's size is multiplied by 1 + `Radius var` (`Globals.hlsli:288`).
- **A streak is 2 x radius wide and radius x speed x `Streak multiplier` long, reaching forward from the particle** (`Render.hlsl:81-90`). Its length runs along the texture cell's **vertical** axis, the cell's top at the particle. Streaks ignore rotation, `Angle`, thickness and alpha anisotropy, and work only with `Rotation reference` Camera (`VRage.Render/VRage/Render/Particles/MyParticleGPUGenerationData.cs:962-967`).
- **Atlas frames follow the particle's age only** (`Render.hlsl:76`, `Globals.hlsli:185-190`), so particles of one age show one frame. Streaks animate too.
- **`Use Alpha Anisotropy` fades a flat particle seen edge-on:** full to 60° off its face, then falling to nothing (`Render.hlsl:121-128`). It works only with `Rotation reference` Local or Local and camera.
- **`Emitter size` and `Offset` are multiplied by the effect's scale** (`Emit.hlsl`, `r = emitter.Scale * ...`; `Particles/MyParticleGPUGeneration.cs:97`), so `Extras.Scale` moves and stretches the spawn region too.
- **A streak's length grows with the square of `Extras.Scale`:** scale multiplies both its radius and its start speed (`Emit.hlsl:110`, `Globals.hlsli:288`). At 0.7 it is 0.7 as wide and 0.49 as long. When the length matters, make one effect per size and use it at scale 1.
- **Keep `Distance scaling factor` at 0, or at most 0.001.** [SOFT] Higher values make an effect look far too large from a distance, streaks worst.
- **Keep an ammo spark's spawn length under one tick of flight: |`Emitter size` Z| x `Extras.Scale` below `DesiredSpeed` / 60.** The first frame is drawn about that far from the muzzle, so a longer emitter puts sparks behind the shooter. [SOFT] seen in game on a pistol and two rifles (2026-12-22): 8 m at 400 m/s started behind the player, 4 m did not. A long vehicle barrel hides some excess.

### Motion

- **`Motion inheritance` does nothing with `Motion interpolation` off** (on by default): the emitter's movement is passed on only when it is on (`VRageRender/MyGPUEmitter.cs:179-186`, `Simulation.hlsli:111`).
- **`Motion interpolation` spreads the particles made in one frame along the emitter's path, times 1 - `Motion inheritance`** (`Emit.hlsl:56`, `:104-107`). The first one each frame stays put, so an emitter making one particle a frame or fewer shows no spread.
- **A slanted `Direction` comes out with its Z part reversed:** (1, 0, 1) flies toward (1, 0, -1), while a direction straight along X, Y or Z is right (`Emit.hlsl:80-99`). Flip the sign of Z in a slanted one.

### Colour and textures

- **A particle draws at (`Color intensity` + `Emissivity`) x `Color` x texture** (`Render.hlsl:164-216`, `:246-248`). With `Light` on, the intensity is first multiplied by sun, shadow and ambient light, so it changes with day and night; `Emissivity` is not.
- **WeaponCore converts a line or tracer `Color` from sRGB to linear light, also above 1** (`CoreSystems/Definitions/SerializedConfigs/AmmoConstants.cs:690`, `:898`; `VRage.Math/VRageMath/ColorExtensions.cs:187`). Particle colours are used as written, so the same numbers give different colours.
- **Overlapping particles are averaged, not painted over each other in order** (`Transparent/OIT/Globals.hlsli:3-31`, `Resolve.hlsl`). Within a few metres a nearly opaque particle counts up to 100 times more than thin smoke, so a flare or spark shows through the smoke around it. Past about 30 m all count alike.
  - A pixel with alpha below 0.0001 is dropped however bright its colour, so a flame ends where its alpha reaches 0.
  - Very bright particles also glow: the glow grows steeply up to brightness 5 (`Postprocess/Bloom/PreFilter.hlsl`, `BloomLumaThreshold` in `Environment.sbc`). Sparks with a `Color intensity` in the hundreds rely on it.
  - A preview made outside the game must do all three. One that paints layers back to front hides flares and sparks behind the smoke.
- **Particle atlas frames are premultiplied:** RGB must fall to 0 where alpha does (`Transparent/OIT/Globals.hlsli:10-23`), as for billboards (§14). Flat RGB with only alpha shaped draws glowing squares.
- **All particle atlases share one texture array, so a custom one must match the vanilla ones exactly:** 8192 x 8192, 14 mip levels, BC7 sRGB. Any other is replaced by a placeholder and logged (`VRageRender/MyGPUEmitters.cs:263`, `VRage.Render11/VRage/Render11/Resources/Internal/MyFileArrayTexture.cs:265-286`).
- **Vanilla fire pictures keep their orange, because `Color` only multiplies them.** [HARD] Measured in `Atlas_D_01_ca.dds`, cells counted from 0. To match a flash of another colour, use the colourless ones.
  - On the 16 x 16 grid: 0-63 orange fire, 64-135 colourless puffs, 144-175 pale orange muzzle flashes (only the first 6 of each row of 16 hold a picture).
  - On the 32 x 16 grid: 480-495 a colourless smoke plume, 496-511 blue thruster flames.
- **To match a particle to a tracer's colour and brightness:** `Light` off, `Emissivity` 0, `Color` = the tracer's colour in linear light divided by its brightest channel, and `Color intensity` = that brightest channel x the tracer texture's average brightness (divide by the particle texture's, if it is not white). Linear is ((c + 0.055) / 1.055)^2.4 per channel. With `Light` on no setting matches at every hour. The brightness step is a starting point: check it side by side in game. [SOFT]

### Off screen

- **An ammo particle stops when its round leaves the screen and starts over when it returns** (`CoreSystems/AudioVisual/AvShot.cs:446-455`, `:1127-1137`). [HARD] No timeout wipes smoke: particles already out live on for their `Life`, so a trail gets a gap only where nothing was emitted, while the light goes at once and start-up keys play again. [HARD] A round is on screen while its tracer is in view (`:327`) or a 200 m sphere around its front reaches into view (`:121`, `:360-362`), for the rest of its flight once a tracer round with `Lines.Trail.Enable` on has had its line in view (`:329-339`), and always with `Particles.Ammo.DisableCameraCulling` on (`:354-356`). A particle kept playing holds its emitter places (§15).
- **Leave `Particles.Ammo.DisableCameraCulling` off. Turn it on only for a long, long-lived smoke trail on a round with no WeaponCore trail, where a gap would show after looking away.** Keep it off for glows, lights and sparks, which would cost drawing time unseen. [SOFT] The gap was seen in game on a heavy missile (2026-12-20). **audit** (info, for "smoke" or "trail" particle names on ammo with no WeaponCore trail)
- **A trail that shows as a chain of separate balls needs overlap, not motion settings:** use soft-edged frames and stretch `Emitter size` along the flight path. Keep `Motion inheritance` 0 on smoke, or the whole trail slides along with the round. [SOFT]
