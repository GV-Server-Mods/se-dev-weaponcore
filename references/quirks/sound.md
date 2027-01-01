# WeaponCore quirks: sound

Tags and citation rules: `references/quirks.md`. Citations are `file:line` at the Workshop fork `a379304`, paths under `Data/Scripts/CoreSystems/`, or decompiled game code (1.211.019). Firing sounds during bursts and overlapping shots: §6 ([`firing-damage.md`](firing-damage.md)). Making, choosing and encoding sounds for any mod, near, middle and far versions included: the [`se-dev-audio`](https://github.com/GV-Server-Mods/se-dev-audio) skill.

## 20. Flight, pre-fire and scripted sound

[HARD] unless tagged.

### Firing sounds

- **An ammo's `ShotSound` replaces the weapon's `FiringSound` whenever it is set** (`Definitions/SerializedConfigs/AmmoConstants.cs:1418-1423`). When a gun ignores its new sound, look there first. `OverrideShotSound` with an empty `ShotSound` silences the gun for that ammo.
- **Per shot or loop:** `FiringSoundPerShot = true` plays the cue once for every projectile, tails overlapping, so a twin shot (`BarrelsPerShot` 2) plays it twice at once (§6). `false` starts one sound with the burst; give it a cue with `Loopable`, a `Loop` and an `End` wave.
  - [SOFT] Loop only a gun with a fixed rate: turn `Ui.RateOfFire` off, and keep `FiringSoundPerShot = true` where heat or barrels firing in turn change the rhythm. Build the loop at the rate the gun really fires, 3600 / whole ticks (§6).
- **Near or far is settled as a loop starts,** and a gun that opens fire out of earshot stays silent until its next burst: WeaponCore never updates the emitter (`EntityComp/Parts/Weapon/WeaponAv.cs:481-487`).
- **One sound for a whole salvo that rings on into the reload** needs `FiringSoundPerShot = false` and one of these. [SOFT] Read in source and built, not yet heard in game.
  - A cue without `Loopable`, and `FireSoundEndDelay` a few ticks shorter than the time to the next salvo. The sound is cut dead at that moment, salvo or not (`WeaponAv.cs:55-60`, `:543-544`), so the file must have faded by then.
  - A loopable cue with silence as `Loop` and the shot as `End`, with `FireSoundEndDelay` 0 and, in burst mode, `FireSoundNoBurst = false` (§6). WeaponCore ends the loop with the salvo and plays the shot as a sound of its own, which the next salvo leaves alone (`WeaponAv.cs:535-541`). For several salvos from one magazine.
- **A per-shot firing sound ends at the longest `MaxTrajectory` of the weapon's ammos** (`AudioVisual/AvShot.cs:1057`, `Definitions/CoreSystems.cs:709-764`), or at the cue's own range if that is shorter. WeaponCore reads the cue's `MaxDistance` for this only when the sound definition is named `Arc` plus the name in the weapon (`ArcMyShot` for `FiringSound = "MyShot"`), so name a cue that must carry past the gun's range that way. In a world with realistic sound on, the game plays `RealMyShot` in a vacuum (`Sandbox.Game/Sandbox/Game/Entities/MyEntity3DSoundEmitter.cs:638-664`): add a cue of that name, or the gun is silent there. A looping firing sound has only the cue's range.

### Hit, burst and splash sounds

- **A round without an `EndOfLife.CustomSound` bursts with the game's small-missile explosion,** fragments excepted (`AmmoConstants.cs:528-529`). `"None"` or `NoSound` silences it (`:529`, `:1435`).
- **An `EndOfLife.CustomSound` plays only while the round is on screen, and never with `NoVisuals` on** (`AudioVisual/AvShot.cs:1304-1322`). A bomb that lands behind the player is silent. `AmmoAudio.HitSound` has no screen test (`:995-1023`), so a round that bursts on contact is heard from every side with its burst there. It then also sounds when it hits before it is armed. With both set, both play.
  - A round that bursts in the air has no hit and needs the end-of-life sound. If it draws a tracer, `Lines.Tracer.AlwaysDraw = true` counts it as on screen (`:324-325`).
- **One hit plays one hit sound,** the first that fits: ground, player, floating object, shield, water, else `HitSound` (`:1000-1011`). So a splash or a dirt sound for a shell must hold the explosion too.
- **`WaterHitSound`, like the voxel, player, shield and floating-object sounds, plays only on a round that also has a `HitSound`**, and replaces it (`:995-1011`). The `HitSound`'s one `HitPlayChance` roll and its range count for all of them. Water hits need the Water Mod and `IgnoreWater` off. Without a `WaterHitSound`, water plays the `HitSound`, ricochets included.
  - For an `UnderwaterOnly` round a water hit is the round **leaving** the water (`Projectiles/ProjectileHits.cs:351`), so a torpedo's `WaterHitSound` plays only when it breaks the surface.
- **The range is the near cue's own `MaxDistance`;** that of its distant version doesn't count (`AmmoConstants.cs:1453-1476`). Give the near cue the full range.

### How far a round is heard

- **A round that starts beyond the sync distance makes no sound or effect at all, not even where it lands next to the player.** WeaponCore measures once, from the camera to the round's start point (`Projectiles/Projectile.cs:133`), against the world's `SyncDistance` in multiplayer and `ViewDistance` in single player (`Session/SessionInit.cs:58`). A longer `MaxDistance` helps only rounds that start inside it. A fragment is measured from where it spawns.

### Sound files

What decides whether a weapon's sound plays at all. Citations: the decompiled game, `VRage.Audio/VRage/Audio/`. How to make, choose and encode sounds: the [`se-dev-audio`](https://github.com/GV-Server-Mods/se-dev-audio) skill.

- **At most 128 sounds of one format play at once; the next one is not played at all,** near or far, the player's own gun included (`MySourceVoicePool.cs:104-126`). A format is encoding, channels and sample rate; ADPCM counts as one whatever its rate (`MyWaveFormat.cs:16-31`). A mod's sounds share the places with the game's and every other mod's of that format. A file holds its place to its end, muted by `SoundLimit` or not (`MySourceVoicePool.cs:209-241`), so shots a second x file length in seconds is what a gun takes.
  - [SOFT] For fast guns or big fights, use a firing loop or shorter tails, and give distant shots a sample rate of their own.
- **Encode every `.xwm` of one sample rate at one bitrate, 44.1 kHz ones at 48 kbit/s (`-b 48000`) as the game's own are.** Voices are shared without regard to bitrate (`MyWaveFormat.cs:16-31`), and a voice made for one bitrate plays another as silence.
- **Use mono files.** The game logs a stereo one in a `D3` wave as a mod error, but leaves it out only with `StreamSound` (`MyWaveBank.cs:50-54`, `:81-92`, `:138-142`).
- **A cue's `Start`, `Loop` and `End` waves must share one encoding,** or the game leaves a part out (`MyCueBank.cs:514-540`).
- **A firing or flight loop works as `.xwm` only if it decodes to exactly its own length.** `xWMAEncode` pads the last block with silence, so an ordinary converted loop has a gap each round. Compare each loop's sample count with its source. The Mod SDK's `AdpcmEncode.exe -b 512` keeps the length of a loop that is a whole number of 512-sample blocks. (Measured.)
- **`Volume` above 1 is allowed, but any `VolumeVariation` cuts the result to 1** (`MyXAudio2.cs:1826-1830`).
- **On stereo output every sound fades a second time,** by `1 - distance / MaxDistance` (`MyXAudio2.cs:1602-1609`), so a distant gun is much quieter there than on surround output.

- **It starts once, and again at every approach stage change** (`AudioVisual/AvShot.cs:1075-1084`, `:1196-1200`; `AudioVisual/RunAv.cs:145-152`).
  - A cue's `DistantSounds` are picked at each start only: never again on a round without approaches, once per stage change on one with them.
  - Each restart plays the cue from its beginning, its `Start` wave included. Cut an intro in later stages with `AlternateSound`.
- **It can fail to start, and is not tried again before the next stage change.** WeaponCore marks it as playing whatever the game answered. Two rounds stay silent:
  - One with a model that is off screen and more than 15 m away as the sound starts: its model is out of the scene (`RunAv.cs:125-127`), and the game refuses a sound there. `Particles.Ammo.DisableCameraCulling = true` keeps it in the scene (cost: §17, "Off screen").
  - The farther of two rounds that start the same cue within the cue's `PreventSynchronization` frames.
- **It has no Doppler:** WeaponCore never tells the sound how fast the round flies.
- **The default `VolumeCurve` cuts a passing engine off** on surround output: `Custom_1` is still at 83% at 77% of `MaxDistance`, then falls to nothing. `Poly2` fades evenly. A flight sound wants a long `MaxDistance` and no `DistantSounds`.

### `PreFiringSound`

- **Make the cue loopable, or it is chopped off as the weapon fires.** WeaponCore stops it at the shot (`WeaponAv.cs:467-479`), and the game cuts a cue with `Loopable` false dead. Give it `<Loopable>true</Loopable>`, a `Loop` wave and an `End` wave, which may be a short silence.

### An engine sound that holds up in a fight

Start with `TravelSound` and tell the user what it can and cannot do. Write a sound script only if they ask for what it cannot.

**It can:**

- [HARD] **Play an intro once, loop, then end.** With `Loopable` true the game queues `<Start>`, then `<Loop>` on repeat (`VRage.Audio/MySourceVoice.cs:263-274`, `MyInMemoryWave.cs:55-58`, `MyWaveBank.cs:84-89`), and WeaponCore plays `<End>` as the round dies (`AudioVisual/AvShot.cs:1373-1383`). Without `Loopable`, `<Start>` plays alone.
- [HARD] **Wait a fixed time before the engine is heard.** Put the silence at the front of the `<Start>` file. [SOFT] Not yet listened to in game.
  - The file fixes the wait, whatever the distance, and afterwards the sound comes from where the round is by then (`AudioVisual/RunAv.cs:154`).
  - A round that dies during the wait is heard only as `<End>`, at once.
  - Every restart waits again. Give later approach stages an `AlternateSound` cue without `Start`; a stage change during the wait then cuts it short.
  - Leave `StreamSound` off: a streamed cue's `<Start>` repeats too, so `<Loop>` is never reached (`VRage.Audio/MyWaveBank.cs:118-131`, `MyInMemoryWave.cs:55-58`).
  - Give the silent-fronted file to `Start` only: the game loads a file once, and the first cue to list it decides whether it loops (`MyWaveBank.cs:73-90`).

**It cannot** (see "A round's `TravelSound`" above):

- carry on through an approach stage change. [SOFT] A drone with many stages stutters;
- bend its pitch as the round changes speed, dives or passes;
- keep a delay or a near/far mix in step with the distance as the round flies.

**Opt-in: an engine script,** for a user who wants one of those. [SOFT] recipe; how loops, pitch and near and far should sound is in the `se-dev-audio` skill, "Engines and machines that run on". Leave `TravelSound` empty and play the engine from a small client-only script fed by `AddMonitorProjectile` and `GetProjectileState`.

- [HARD] **`AddMonitorProjectile` reports every round of that weapon,** fragments included. An exception in the end callback is not caught (`Projectiles/ProjectileTypes.cs:118`), and the monitors are lost when the weapon is removed, so sign up again now and then.
- **For the sound's travel time, play from where the drone was when the sound left it** (about 3 s per km), at that moment's pitch and loudness. The script holds that wait, so the loop files carry no silence.
- **At a hand-over, match the new round to the ended one by position,** so the engine plays on.
- **A close pass can have a recording of its own,** started early so that its peak meets the closest point, with the engine dipped under it.
- **Guns: one sound for each shot, delayed by distance, with a separate distant cue.** Cap how many play at once.
