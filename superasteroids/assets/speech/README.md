# Speech assets: the weapons say their own names

Seven short clips, one per weapon type. Each one is played when that weapon
**comes to hand** - by its number key, by `TAB` / `SHIFT`+`TAB`, or by picking up
a powerup icon that draws a different type. See
[`docs/weapon_switching.md`](../../../docs/weapon_switching.md) ("And it says its
name") for the rule and its silent cases.

These are the only clips that are *information* rather than *effect*: the player
hears which weapon they are now holding without taking their eyes off the rocks.
That is also why a pickup plays two sounds - `powerup_collected` from `sfx/` is
the event, and this folder's clip is the name. Neither replaces the other.

## The clips

|File|Slot|Weapon|Length|
| --- | --- | --- | --- |
|`1-cannon.wav`|1|Cannon|0.70 s|
|`2-laser.wav`|2|Laser|0.63 s|
|`3-ramming-shield.wav`|3|Ramming shield|1.13 s|
|`4-shrapnel-mines.wav`|4|Shrapnel mines|1.25 s|
|`5-gravity-wells.wav`|5|Gravity wells|1.10 s|
|`6-homing-missile.wav`|6|Homing missiles|1.20 s|
|`7-tesla-arc.wav`|7|Tesla arcs|0.92 s|

All seven are mono, 24000 Hz, signed 16-bit PCM. `pygame.mixer.Sound` resamples
them to the mixer's 44100 Hz at load time, so they sit at the same level as the
44.1 kHz effects in [`../sfx/`](../sfx/) - no conversion step is needed here (and
none is wanted: the clips are voice, and resampling artifacts in a voice are what
make it sound like a voice).

## The gotchas

* **The stem is a slot number plus a short label, and neither is derived from
  the code.** `Weapon.NAME` for the shield is `"Shield"`, not
  `"Ramming shield"`; the missiles and the tesla are plural in code and singular
  in the file names. So there is no filename convention to reverse-engineer:
  `WEAPON_VOICES` in `superasteroids/weapons/catalogue.py` is the one mapping
  from a weapon's `NAME` to its clip, and it is keyed by that exact string.
  Rename a `NAME` and you have to move the row (and the file) deliberately.
* **Adding a weapon does not give it a voice by itself.** Add the `.wav` here,
  add the `SPEECH_*` name to `sound.py` **and** to `ALL_SPEECH` (not
  `ALL_SFX` - the loader looks for effects and voices in two different
  directories), and add the row to `WEAPON_VOICES`. A weapon with no row is not
  broken: it switches in silence. `tests/test_weapon_registry.py` is what
  notices.
* **One voice at a time.** `SoundManager.play()` stops the previous spoken clip
  before starting the next one, so mashing the hotkeys cannot layer two weapon
  names into mush. Effects are never cut off this way, and a voice never cuts
  off an effect - the pickup bang and the name are meant to overlap.
* **Naming style differs from `sfx/` on purpose**: hyphens and a numeric prefix
  keep the folder readable in a file listing (`ls` shows the hotkey next to the
  weapon). Cues are still addressed by file stem with no extension, exactly like
  effects - `"3-ramming-shield"`, and the hyphen is part of the name.
* Silence is the only failure mode: a missing file, a missing directory, `F2`
  muted or `--nosound` all just mean the switch happens quietly. Nothing in the
  game depends on hearing a name.
