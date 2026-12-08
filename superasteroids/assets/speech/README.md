# Speech assets: weapon names and fuel warnings

Two families of spoken clips live here. The **weapon names** say which
weapon came to hand - by its number key, by `TAB` / `SHIFT`+`TAB`, or by
picking up a powerup icon that draws a different type (see
[`docs/weapon_switching.md`](../../../docs/weapon_switching.md), "And it says
its name"). The **fuel warnings** (issue #8) are the tank talking about
itself: they fire as the craft's burn drops the fuel level through a
threshold.

These are the only clips that are *information* rather than *effect*: the
player hears which weapon they are now holding, or how much thrust is left,
without taking their eyes off the rocks. That is also why a pickup plays two
sounds - `powerup_collected` from `sfx/` is the event, and this folder's clip
is the name. Neither replaces the other.

## The weapon names

|File|Slot|Weapon|Length|
| --- | --- | --- | --- |
|`1-cannon.wav`|1|Cannon|0.70 s|
|`2-laser.wav`|2|Laser|0.63 s|
|`3-ramming-shield.wav`|3|Ramming shield|1.13 s|
|`4-shrapnel-mines.wav`|4|Shrapnel mines|1.25 s|
|`5-gravity-wells.wav`|5|Gravity wells|1.10 s|
|`6-homing-missile.wav`|6|Homing missiles|1.20 s|
|`7-tesla-arc.wav`|7|Tesla arcs|0.92 s|
|`8-time-freeze.wav`|8|Time freeze|0.88s|

## The fuel warnings

|File|Cue|Fires when (issue #8)|Length|
| --- | --- | --- | --- |
|`fuel_low.wav`|"Low fuel"|a burn drops the tank below 25%|1.02 s|
|`fuel_critical.wav`|"Critical fuel"|a burn drops the tank below 10%|1.50 s|
|`fuel_depleted.wav`|"Fuel depleted"|a burn takes the tank to 0|1.11 s|

Each cue fires per DOWNWARD crossing of its threshold, and only on downward
crossings: drop below 25%, grab a fuel pod while still thrusting, and drop
below 25% again - you hear "low fuel" twice. Refuelling upward is silent.

"Per crossing" comes with a mute: a cue cannot be said again until the tank has
climbed 2% of its capacity back ABOVE the line it warned about
(`FUEL_WARNING_REARM_FRACTION`). A pod (+60 units, 10% of a fresh tank) clears
that margin and re-arms the cue; feathering the throttle on the line does not,
so the tank reports a crossing rather than narrating your right foot. At most
one cue is spoken per frame - a tank that somehow fell through two bands at
once is standing in the lower one, and two queued voices means the second cuts
the first off unheard.

The craft decides all of that (`PlayerCraft._burn_fuel`,
`PlayerCraft.fuel_warnings`) and the game kernel plays it through the field's
`play` verb. See [docs/fuel_warnings.md](../../../docs/fuel_warnings.md) for
the bands, the latching, and the reasoning.

All twelve clips are mono, 24000 Hz, signed 16-bit PCM. `pygame.mixer.Sound`
resamples them to the mixer's 44100 Hz at load time, so they sit at the same
level as the 44.1 kHz effects in [`../sfx/`](../sfx/) - no conversion step is
needed here (and none is wanted: the clips are voice, and resampling
artifacts in a voice are what make it sound like a voice).

## Freezing time

|File|Cue|Fires when (issue #13)|Length|
| --- | --- | --- | --- |
|`STOP.wav`|"Stop"|the freeze is activated (the space press that lands)|0.46 s|

One clip, one moment: the world being TOLD to stop. It is the eighth weapon's
activation cue - the press that otherwise launches nothing has a voice instead
of a launch sound - and it lands on the same frame as the cyan flash, ahead of
`ticktock.wav` in `../sfx/`, which then loops for as long as the world obeys.
A second press inside the same freeze (which costs an icon) says it again,
because that is a new activation. Nothing is spoken when the freeze ends: the
flash returns and the ticking stops.

The kernel plays it from its activation-sound hook, in the same branch that
names every other weapon's cue, so the press that is deliberately NOT a shot is
still the only thing that can make the weapon talk. See
[docs/time_freeze.md](../../../docs/time_freeze.md).

## The gotchas

* **The weapon-name stem is a slot number plus a short label, and neither is
  derived from the code.** `Weapon.NAME` for the shield is `"Shield"`, not
  `"Ramming shield"`; the missiles and the tesla are plural in code and
  singular in the file names. So there is no filename convention to
  reverse-engineer: `WEAPON_VOICES` in `superasteroids/weapons/catalogue.py`
  is the one mapping from a weapon's `NAME` to its clip, and it is keyed by
  that exact string. Rename a `NAME` and you have to move the row (and the
  file) deliberately. The fuel warnings belong to no slot, so their stems
  carry no number - the `SPEECH_FUEL_*` names in `sound.py` are the mapping,
  and `PlayerCraft._burn_fuel` is what picks between them.
* **Adding a weapon does not give it a voice by itself.** Add the `.wav` here,
  add the `SPEECH_*` name to `sound.py` **and** to `ALL_SPEECH` (not
  `ALL_SFX` - the loader looks for effects and voices in two different
  directories), and add the row to `WEAPON_VOICES`. A weapon with no row is
  not broken: it switches in silence. `tests/test_weapon_registry.py` is what
  notices.
* **One voice at a time - warnings included.** `SoundManager.play()` stops the
  previous spoken clip before starting the next one, so mashing the hotkeys
  cannot layer two weapon names into mush, and a fuel warning cuts in over a
  weapon name (and vice versa) instead of talking over it. Effects are never
  cut off this way, and a voice never cuts off an effect - the pickup bang and
  the name are meant to overlap.
* **Naming style differs from `sfx/` on purpose**: hyphens and a numeric
  prefix keep the folder readable in a file listing (`ls` shows the hotkey
  next to the weapon). Cues are still addressed by file stem with no
  extension, exactly like effects - `"3-ramming-shield"`, and the hyphen is
  part of the name.
* Silence is the only failure mode: a missing file, a missing directory, `F2`
  muted or `--nosound` all just mean the warning goes unspoken. Nothing in
  the game depends on hearing a name - or a fuel report.
