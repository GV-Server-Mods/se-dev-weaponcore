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

### Sound files: `.xwm` and `.wav`

- **A loop works as `.xwm` once it fills whole blocks.** `xWMAEncode` pads the last block with silence, up to 46 ms at 44.1 kHz, so an ordinary converted loop has a hole each round. Resample the loop, and a `Start` wave it follows, to a multiple of 2048 samples first. One-shots need nothing. (Measured with the game's own encoder and sound library.)
- **Encode every `.xwm` at 48 kbit/s (`-b 48000`), as all of the game's are.** The game shares voices between sounds by encoding, channels and sample rate and ignores the bitrate (`VRage.Audio/MyWaveFormat.cs`, `Equals`; `MyCueBank.cs`, `GetVoicePool`), and a voice made for one bitrate plays another as silence. One odd file can silence other cues too.
- **A cue's `Start`, `Loop` and `End` waves must share one encoding,** or the game leaves a part out ("Inconsistent encodings", `MyCueBank.cs`, `GetVoice`). The file ending doesn't tell: many of the game's `.xwm` files hold ADPCM, and 16-bit and float `.wav` don't mix either.

### Changing a playing sound's pitch from a mod script

- **A mod can't touch the voice:** `emitter.Sound` and its `FrequencyRatio` are off the whitelist. `MyEntity3DSoundEmitter` with `SetPosition`, `SetVelocity`, `VolumeMultiplier`, `PlaySound` and `StopSound` is allowed.
- **Bend the pitch with a claimed speed.** The game multiplies a 3D voice's pitch by a Doppler factor held between 0.9 and 1 (`VRage.Audio/MyXAudio2.cs`, `Apply3D`), worked out from `emitter.Velocity`, so a claimed receding speed lowers it smoothly by up to 10%. For more range, use several audio definitions of one wave with different `<Pitch>` values, each less than 1 / 0.9 from the next.
  - Pass the emitter's constructor a `dopplerScaler` of 0.001 to take the listener's own speed out, and claim 343.5 x (1 / factor - 1) / 0.001 m/s along the line from listener to emitter.
- **Follow rounds with the API's `AddMonitorProjectile`.** It reports every round of that weapon, fragments included. An exception in the end callback is not caught (`Projectiles/ProjectileTypes.cs:118`), and the monitors are lost when the weapon is removed, so sign up again now and then.
