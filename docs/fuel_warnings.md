# Fuel bar colors and warning cues (issue #8)

The spec ("Fuel") says the fuel bar has "a bright green foreground ... on a
dark green background", full stop. Issue #8 retired that: the bar is a gauge
now, both halves of it change with the tank, and the tank speaks when it runs
low. Neither departure is a secret - both are on the disagreement list in
`tests/README.md`.

## The color bands

Fill AND trough move together, and they move as a pair: `hud.fuel_bar_colors()`
answers with both, so a band cannot recolour the stick and forget the groove
around it.

| Fuel level (fraction of `FUEL_MAX`) | Fill | Trough |
| --- | --- | --- |
| above 25% | green (`FUEL_BAR_FG`) | dark green (`FUEL_BAR_BG`) |
| 10% up to and including 25% | yellow (`FUEL_BAR_FG_LOW`) | dark yellow (`FUEL_BAR_BG_LOW`) |
| below 10% | red (`FUEL_BAR_FG_CRITICAL`) | dark red (`FUEL_BAR_BG_CRITICAL`) |

Each trough is its own band's fill with the bright channels at 64/255 - the
recipe the spec's `(0, 64, 0)` already used for green. Keeping to that one rule
is what guarantees the fill stays the brightest thing in the bar in every band:
a yellow fill on dark yellow has the same contrast a green fill always had on
dark green, so the gauge never loses its own outline by matching its own
backdrop. `test_hud.py` pins the rule arithmetically, so a fourth band cannot
quietly fish a trough out of the palette.

The band edges live in `constants/fuel.py` as `FUEL_LOW_FRACTION` /
`FUEL_CRITICAL_FRACTION` - fractions of the tank, so the HUD's 0..1 bar and
the craft's unit tank compare against the same numbers if `FUEL_MAX` ever
moves. The choice is made in `hud.fuel_bar_colors()`, the one place that knows
the bands; `build_hud_data` is the one place that turns the tank into the
0..1 fraction it is handed (clamped, so a tank that somehow reads negative
still paints an empty gauge rather than a negative width).

## The spoken warnings

Three clips joined the weapon voices in `assets/speech/` (issue #8):
`fuel_low`, `fuel_critical`, `fuel_depleted`. They fire on DOWNWARD
threshold crossings only:

| Threshold | Cue |
| --- | --- |
| a burn drops the tank below 25% | `fuel_low` ("Low fuel") |
| a burn drops the tank below 10% | `fuel_critical` ("Critical fuel") |
| a burn takes the tank to 0 | `fuel_depleted` ("Fuel depleted") |

"Each time the threshold is crossed" is the issue's exact requirement: drop
below 25%, grab a fuel pod while still thrusting, drop below 25% again, and
the cue plays twice. Refuelling upward is silent.

### Latching: a crossing, not a wobble

A cue stays **muted** after it fires until the tank climbs back
`FUEL_WARNING_REARM_FRACTION` (2% of capacity - 12 units of a fresh 600)
ABOVE the line it warned about. Without that margin "each time the threshold is
crossed" turns into a metronome for anyone feathering the throttle on a line:

* a fuel pod is +60 units, 10% of a fresh tank, so it clears the margin and
  re-arms every band it lifts past - the issue's scenario still says "low fuel"
  twice;
* the power-5 regen perk drips 5/60 of a unit per coasting frame and needs 144
  frames (2.4 s) to cross the margin, so tapping the throttle on a dry tank
  says "fuel depleted" once instead of three times a second.

`PlayerCraft._fuel_cues_said` holds the mutes and
`PlayerCraft._rearm_fuel_warnings` drops them, checked at the start of each
burn against the level BEFORE the burn (the tank can only have risen between
burns). Neither is cleared by `reset()`: the tank itself survives a reset, so
how much of it has already been announced survives too. A new game builds a new
craft, and that is the clean slate.

### One cue per frame

`_burn_fuel` reports at most one cue, and `_FUEL_WARNING_BANDS` in
`entities/player.py` is ordered low -> critical -> depleted so that the single
survivor is the worst news. No legal burn rate crosses two of the three lines in
one frame (the lines are 90 units apart; a frame burns one), but two cues queued
in one frame would be two voices queued in one frame, and `SoundManager.play`
stops the first before it is audible. The cap costs nothing and removes a
"quiet because the constants happen to be far apart" dependency.

### The tank stops at empty

The craft's burn clamps at the floor: `max(0, before - FUEL_CONSUMPTION_PER_FRAME)`,
the way `entities/missile.py`'s always has. It matters because the regen perk
makes the tank fractional - an unclamped burn from 1/12 of a unit finished the
frame at -11/12, which made "empty" a depth you could be deeper in and let the
depleted cue re-trigger off every dribble back above zero.
`build_hud_data` clamps `fuel_fraction` into 0..1 for the mirror-image reason:
that is the interval `HudData` documents and the interval `fuel_bar_colors`'s
bands are defined on.

### The boundary asymmetry, deliberately

The color band INCLUDES its edges (25% and 10% are yellow), but a cue fires
only strictly BELOW its threshold ("drops below 25%", per the issue's wording,
which says "inclusive" for the colors and "below" for the sounds). Sitting
at exactly a quarter tank paints yellow in silence; the voice waits for the
first unit below the line. `PlayerCraft._dropped_through` is where that
reading lives.

## Where the pieces live

* `PlayerCraft` owns the tank, so it owns the crossings, the latching and the
  one-cue cap: every frame's burn goes through `_burn_fuel`, which reports the
  cue it dropped under in `craft.fuel_warnings` (reset every frame, so a
  warning cannot outlive its crossing). The tank only ever FALLS there, and
  only to zero - pod pickups, the level bonus and the power-5 regen all go
  through `add_fuel`, which never warns.
* The kernel (`GameState.update`) relays the report to `field.play(...)`, the
  one door every other cue takes: the entity decides WHEN, the kernel makes the
  noise. The craft does name its own cue, which is a recorded deviation from
  the nearest precedent - the mine-pulse relay reports a bare boolean
  (`mine.pulse_onset`) and the kernel supplies `SFX_MINE_PULSE`. Cue names are
  string constants, the kernel still owns the `play` call, and a
  threshold-to-cue table would have exactly one caller, so the names stay with
  the thing that owns the tank. See AGENTS.md rule 4.
* The cues are spoken clips, so they obey the speech pack's one-voice-at-a-
  time rule: a warning cuts a weapon name off and vice versa
  (`SoundManager.play`, `VOICE_NAMES`).