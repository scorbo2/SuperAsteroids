# Tesla arcs

Your task is to add a new weapon type to this game: Tesla arcs. Each PRESS
of the space bar casts a bolt of lightning from the craft: at the moment the
bolt resolves, it strikes up to N asteroids or UFOs nearest the point it was
cast from (N depends on the power level), hitting each one exactly once and
each hazard no more than once per frame across all live bolts. The bolt then
stays visible for a few frames as a jagged green line from the anchor point
to every thing it struck, and leaves play when its lifetime runs out.
Unlike the other weapons, the tesla arc is not a projectile that travels: it
is an instant, radius-free, nearest-first chain strike, and it cannot
endanger the player who casts it.

## Damage rules

- An asteroid struck by a bolt takes the normal impact treatment (it splits,
  scores a "Hit", rolls the drop chances); from power level 3 the bolt
  destroys the asteroid outright, bypassing the split rules (the same perk
  shape the laser and shield use).
- A UFO struck takes UFO_DAMAGE_HEAVY off its armor (a bolt is a warhead,
  like a missile's). UFO kills never count as "Hits" (the stat counts rocks).
- Bolts never hit drops, mines, wells, missiles, other bolts, or the craft.

## Power levels

The press gate is a RELOAD cadence (the homing missiles' rule shape):

1. Power 1: 1 target per bolt, reload 90 frames.
2. Power 2: 2 targets, reload 60 frames.
3. Power 3: 2 targets, reload 45 frames; asteroids now die outright.
4. Power 4: 3 targets, reload 30 frames.
5. Power 5: 4 targets, reload 20 frames.

Like the missiles' reload, the countdown runs in frames of ACTIVE play and
keeps counting while the weapon is holstered (issue #2).

## Scoring and audio

One press is one shot; one activation plays `tesla_zap.wav` exactly once.
Each asteroid the bolt deletes counts as a "Hit".

## Color and icon

Use GREEN for the HUD label and the powerup icon. The icon is a green
circle with a white "T". The --debug cheat key is T. Slot 7, hotkey "7".

## Frame order

The bolt's damage resolves right after the player-weapons step (it is a
player weapon), before the missiles' warhead step, so a bolt and a rocket
that want the same rock in the same frame are arbitrated by the frame order,
not by luck.
