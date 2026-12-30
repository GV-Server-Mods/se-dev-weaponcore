# WeaponCore quirks: sound

Tags and citation rules: `references/quirks.md`. Citations are `file:line` at the Workshop fork `a379304`, paths under `Data/Scripts/CoreSystems/`, or decompiled game code (1.211.019). Firing sounds during bursts and overlapping shots: §6 ([`firing-damage.md`](firing-damage.md)).

## 20. Flight, pre-fire and scripted sound

[HARD] unless tagged.

### A round's `TravelSound`

- **It starts once, and again at every approach stage change** (`AudioVisual/AvShot.cs:1075-1084`, `:1196-1200`; `AudioVisual/RunAv.cs:145-152`).
  - A cue's `DistantSounds` are picked at each start only: never again on a round without approaches, once per stage change on one with them.
  - Each restart plays the cue from its beginning, its `Start` wave included. Cut an intro in later stages with `AlternateSound`.
- **It can fail to start, and is not tried again before the next stage change.** WeaponCore marks it as playing whatever the game answered. Two rounds stay silent:
  - One with a model that is off screen and more than 15 m away as the sound starts: its model is out of the scene (`RunAv.cs:125-127`), and the game refuses a sound there. `Particles.Ammo.DisableCameraCulling = true` keeps it in the scene (cost: §17, "Off screen").
  - The farther of two rounds that start the same cue within the cue's `PreventSynchronization` frames.
- **It has no Doppler:** WeaponCore never tells the sound how fast the round flies.
- **The default `VolumeCurve` cuts a passing engine off.** `Custom_1` is still at 83% at 77% of `MaxDistance`, then falls to nothing. `Poly2` fades evenly. A flight sound wants `Poly2`, a long `MaxDistance` and no `DistantSounds`.

### `PreFiringSound`

- **Make the cue loopable, or it is chopped off as the weapon fires.** WeaponCore stops it at the shot (`EntityComp/Parts/Weapon/WeaponAv.cs:467-479`). The game cuts a cue with `Loopable` false dead, and fades a loopable one out over a few updates, then plays its `End` wave (`VRage.Audio/MySourceVoice.cs:375-394`). Give it `<Loopable>true</Loopable>`, a `Loop` wave and an `End` wave, which may be a short silence.

### How far a round is heard

- **A round that starts beyond the sync distance makes no sound or effect at all, not even where it lands next to the player.** WeaponCore measures once, from the camera to the round's start point (`Projectiles/Projectile.cs:133`), against the world's `SyncDistance` in multiplayer and `ViewDistance` in single player (`Session/SessionInit.cs:58`). A longer `MaxDistance` helps only rounds that start inside it. A fragment is measured from where it spawns.
- **A per-shot firing sound ends at the longest `MaxTrajectory` of the weapon's ammos** (`AudioVisual/AvShot.cs:1057`, `Definitions/CoreSystems.cs:709-764`), or at the cue's own range if that is shorter. WeaponCore reads the cue's `MaxDistance` for this only when the sound definition is named `Arc` plus the name in the weapon (`ArcMyShot` for `FiringSound = "MyShot"`), so name a cue that must carry past the gun's range that way. A looping firing sound (`FiringSoundPerShot = false`) has only the cue's range.

### Hit, burst and splash sounds

- **An `EndOfLife.CustomSound` plays only while the round is on screen, and never with `NoVisuals` on** (`AudioVisual/AvShot.cs:1304-1322`). A bomb that lands behind the player is silent. `AmmoAudio.HitSound` has no screen test (`:995-1023`), so a round that bursts on contact is heard from every side with its burst there. It then also sounds when it hits before it is armed. With both set, both play.
  - A round that bursts in the air has no hit and needs the end-of-life sound. If it draws a tracer, `Lines.Tracer.AlwaysDraw = true` counts it as on screen (`:324-325`).
- **`WaterHitSound`, like the voxel, player, shield and floating-object sounds, plays only on a round that also has a `HitSound`**, and replaces it (`:995-1011`). The `HitSound`'s one `HitPlayChance` roll and its range count for all of them. Water hits need the Water Mod and `IgnoreWater` off. Without a `WaterHitSound`, water plays the `HitSound`, ricochets included.
  - For an `UnderwaterOnly` round a water hit is the round **leaving** the water (`Projectiles/ProjectileHits.cs:351`), so a torpedo's `WaterHitSound` plays only when it breaks the surface.

### Sound files: `.xwm` and `.wav`

- **A world reload picks up changed sound files and cues; the game needs no restart.** Loading a world reads the audio definitions and their wave files again (`Sandbox.Game/Sandbox/Definitions/MyDefinitionManager.cs:5196-5219`, `VRage.Audio/MyXAudio2.cs:981-999`).
- **A loop works as `.xwm` only if it decodes to exactly its own length.** `xWMAEncode` pads the last block with silence, up to 46 ms at 44.1 kHz, so an ordinary converted loop has a hole each round. Resample the loop, and a `Start` wave it follows, to a multiple of 2048 samples first. One-shots need nothing. (Measured with the game's own encoder and sound library.)
  - **Whole blocks are not enough for sharp shots.** Of 120 gunfire loops cut to whole blocks, 110 still came out 512 to 960 near-silent samples (12 to 22 ms) too long; a steady engine loop came out exact. Decode each file (`xWMAEncode in.xwm out.wav`) and compare its sample count with the source. [SOFT] That the gap is heard in game.
  - **ADPCM keeps a loop's length**, and many of the game's own loops use it. Make the cue's `Start`, `Loop` and `End` with the Mod SDK's `Tools/AdpcmEncode.exe -b 512 in.wav out.wav`, `Start` and `Loop` a whole number of 512-sample blocks. The game's sound library refuses longer blocks, which some other encoders write.
- **Encode every `.xwm` at 48 kbit/s (`-b 48000`), as all of the game's are.** The game shares voices between sounds by encoding, channels and sample rate and ignores the bitrate (`VRage.Audio/MyWaveFormat.cs`, `Equals`; `MyCueBank.cs`, `GetVoicePool`), and a voice made for one bitrate plays another as silence. One odd file can silence other cues too.
- **At most 128 sounds of one format play at once; the next one is not played at all**, near or far, the player's own gun included (`VRage.Audio/MySourceVoicePool.cs`, `NextAvailable`). A format is encoding, channels and sample rate; ADPCM counts as one whatever its rate. Game, HUD and music sounds have separate pools, and a mod's sounds share theirs with the game's own and every other mod's of that format.
  - **`SoundLimit` frees none of the 128.** The game only mutes the voices past the limit, and they play on to their end (`Update` in the same file).
- **`xWMAEncode` picks the sample rate from the bitrate, without a warning.** For mono, `-b 48000` and `-b 32000` always give 44.1 kHz, and `-b 20000` gives 22.05 or 32 kHz. (Measured.)
- **A 3D cue takes mono files only;** a stereo one is left out with an error (`MyWaveBank.cs`, `CheckWaveErrors`).
- **A cue's `Start`, `Loop` and `End` waves must share one encoding,** or the game leaves a part out ("Inconsistent encodings", `MyCueBank.cs`, `GetVoice`). The file ending doesn't tell: many of the game's `.xwm` files hold ADPCM, and 16-bit and float `.wav` don't mix either.

### Sounds for a fight with many guns

[SOFT] advice, built on the 128-sound limit above.

- **Give distant shots a format of their own,** so a big fight can't use up the places the player's own guns and near shots need. In a simulated 4v4 dogfight the player's guns lost 9 to 28% of their shots when near and distant shots shared one format, and none with two.
  - Good spares: mono `.xwm` at 22.05 kHz (`-b 20000`), or 16-bit mono `.wav`, where each sample rate is a format of its own (44 to 64 KB a second).
  - No spare: ADPCM, whose sample rates all share one set of 128. By ear, 16 kHz is too dull for gunshots and 11 kHz unusable.
- **Keep a list in the mod's notes of which sound uses which format,** and update it with every sound you add or convert. Nothing in game shows that a format is full: shots just go missing.
- **A firing loop can be built from single shots,** one every `3600 / rate` ticks at the rate the gun really fires (§6). Never lay two nearly identical shots a few milliseconds apart: they comb-filter and sound hollow. Vary the shots instead.
- **A single-shot gun's distant sound still wants a delay.** A short silence at the front of the file feels right even though one fixed wait can't match every distance.

### Changing a playing sound's pitch from a mod script

- **A mod can't touch the voice:** `emitter.Sound` and its `FrequencyRatio` are off the whitelist. `MyEntity3DSoundEmitter` with `SetPosition`, `SetVelocity`, `VolumeMultiplier`, `PlaySound` and `StopSound` is allowed.
- **Bend the pitch with a claimed speed.** The game multiplies a 3D voice's pitch by a Doppler factor held between 0.9 and 1 (`VRage.Audio/MyXAudio2.cs`, `Apply3D`), worked out from `emitter.Velocity`, so a claimed receding speed lowers it smoothly by up to 10%. For more range, use several audio definitions of one wave with different `<Pitch>` values, each less than 1 / 0.9 from the next.
  - Pass the emitter's constructor a `dopplerScaler` of 0.001 to take the listener's own speed out, and claim 343.5 x (1 / factor - 1) / 0.001 m/s along the line from listener to emitter.
- **Follow rounds with the API's `AddMonitorProjectile`.** It reports every round of that weapon, fragments included. An exception in the end callback is not caught (`Projectiles/ProjectileTypes.cs:118`), and the monitors are lost when the weapon is removed, so sign up again now and then.

### An engine sound that holds up in a fight

Start with `TravelSound` and tell the user what it can and cannot do. Write a sound script only if they ask for what it cannot.

**It can:**

- [HARD] **Play an intro once, loop, then end.** With `Loopable` true the game queues `<Start>`, then `<Loop>` on repeat (`VRage.Audio/MySourceVoice.cs:263-274`, `MyInMemoryWave.cs:55-58`, `MyWaveBank.cs:84-89`), and WeaponCore plays `<End>` as the round dies (`AudioVisual/AvShot.cs:1373-1383`). Without `Loopable`, `<Start>` plays alone.
- [HARD] **Wait a fixed time before the engine is heard.** Put the silence at the front of the `<Start>` file: it plays once, while silence in `<Loop>` comes round on every pass. [SOFT] Not yet listened to in game.
  - The file fixes the wait, whatever the distance, and afterwards the sound comes from where the round is by then (`AudioVisual/RunAv.cs:154`).
  - A round that dies during the wait is heard only as `<End>`, at once.
  - Every restart waits again. Give later approach stages an `AlternateSound` cue without `Start`; a stage change during the wait then cuts it short.
  - Leave `StreamSound` off: a streamed cue's `<Start>` repeats too, so `<Loop>` is never reached (`VRage.Audio/MyWaveBank.cs:118-131`, `MyInMemoryWave.cs:55-58`).
  - Give the silent-fronted file to `Start` only: the game loads a file once, and the first cue to list it decides whether it loops (`MyWaveBank.cs:73-90`).

**It cannot** (see "A round's `TravelSound`" above):

- carry on through an approach stage change. [SOFT] A drone with many stages stutters;
- bend its pitch as the round changes speed, dives or passes;
- keep a delay or a near/far mix in step with the distance as the round flies.

**Opt-in: an engine script,** for a user who wants one of those. [SOFT] recipe, tuned by ear on one propeller fighter. Leave `TravelSound` empty and play the engine from a small client-only script fed by `AddMonitorProjectile` and `GetProjectileState`.

- **Take start, run-up, loops and stop from one engine's recordings.** Mixed engines sound mismatched. Join two recordings where the loudest notes match, not where the engine speeds do, and leave their speed alone: a slowed one sounds stretched.
- **List each loop at several starting points,** and take another one at each pitch step. A sound always starts at its beginning, so a close pass repeats the same opening a dozen times.
- **Bend the pitch with speed, more in a dive and less in a climb.** A drone's speed hardly changes, so speed alone leaves the engine flat.
- **For the sound's travel time, play from where the drone was when the sound left it** (about 3 s per km), at that moment's pitch and loudness. The script holds that wait, so the loop files carry no silence.
- **Cross from near to far slowly,** on an S-curve from 300 to 1,500 m. A cubed curve changed over in 2 s and stood out.
- **At a hand-over, match the new round to the ended one by position,** so the engine plays on.
- **Guns: one sound for each shot, delayed by distance, with a separate distant cue.** Cap how many play at once.
