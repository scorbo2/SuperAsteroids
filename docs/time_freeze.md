# Time freeze (issue #13)

Your task is to add a new weapon type to this game: **Time freeze**. Unlike the
other seven, it launches nothing. One press of the space bar stops the world:
every asteroid, powerup icon, fuel pod, saucer and enemy shot freezes in place
for a number of frames set by the power level, and then the world starts again.

The craft itself is never frozen - it can still turn, thrust, change weapons and
shoot - and neither is anything the *player* put in motion before the freeze:
player shots, shrapnel mines and their bursts, gravity wells, tesla arcs and
homing missiles all carry on exactly as they were.

That single sentence is the whole architecture of this weapon, and it is why
issue #13 needed code the other seven did not: every existing weapon's effect is
an object that joins a world list, so the weapon hands the kernel something to
put in `_mines` or `_arcs`. A freeze has no object. It is a property of the
field, so it lives on the field.

## The rules

### Press and cooldown

- One press starts the freeze. The weapon's meter is its **cooldown**, drawn as
  a charge bar exactly like the laser's and the shield's: activating empties it,
  it refills over exactly `cooldown_frames`, and the weapon is ready again only
  at FULL charge. The bar is *counted*, not added to - `CHARGE_MAX / 1200` is
  `0.0833...`, and a hundred additions of that leave the bar at 99.99999...,
  which would make "full" unreachable and the weapon unfireable forever.
- A press at less than full charge is BLOCKED - no shot, no cue, no freeze.
- Activation does **not** count as a shot (`Weapon.COUNTS_AS_SHOT = False`). The
  only weapon in the game that spends its press on the world rather than on an
  object, and the ticket says so outright: "activating the freeze time weapon
  does not count as a 'shot'". Everything the player shoots *during* the freeze
  scores normally, because that scoring is the other weapons'.
- The cooldown keeps counting while the weapon is holstered (issue #2's rule),
  and the level sweep refills it (`WeaponArsenal.reset_active`) - which is the
  ticket's "the cooldown of this weapon is always reset when a level is cleared".
  It also counts *during* the freeze rather than starting when it ends: at power
  5 the world moves for two seconds between freezes, and at power 1 for seventeen.
- Picking up a freeze icon refills the meter instantly
  (`Weapon.on_pickup`, the hook this weapon adds). That is the ONLY way to
  freeze twice in a row: every cooldown is longer than every freeze duration,
  so re-activating inside one freeze - which the ticket explicitly wants, and
  which replays the flash and restarts the countdown rather than stacking -
  always costs an icon.

### Power levels

Frames at 60 FPS; the seconds are the ticket's, spelled out in
`constants/time_freeze.py`:

1. Power 1: freeze 3 s (180 frames), cooldown 20 s (1200 frames).
2. Power 2: freeze 4 s (240), cooldown 16 s (960).
3. Power 3: freeze 5 s (300), cooldown 12 s (720).
4. Power 4: freeze 6 s (360), cooldown 10 s (600).
5. Power 5: freeze 8 s (480), cooldown 10 s (600).

### What freezes, and what does not

Frozen (they keep their positions, their velocities and their rotation):
asteroids, powerup icons, fuel pods, saucers, enemy shots. A frozen saucer does
not fire either - the ticket says so, and the kernel's saucer branch is gated as
a whole rather than just its movement.

Not frozen: the craft, player shots, mines, mine bursts, gravity wells, tesla
arcs, homing missiles - and the cosmetic particle field, which is light and
debris rather than a hazard, and which fades out on its own schedule anyway.

Rules that still apply throughout the freeze, because positions are what the
collision passes read:

- every craft collision rule (a rock, a saucer or a frozen enemy shot still
  kills the craft unless the ring is up);
- every player weapon, gravity wells included (the craft can still be reeled
  into one);
- the mine's proximity arming, shrapnel bursts and fuse;
- asteroid splits and destruction, and the collection of drops.

Split children born during the freeze carry the velocity a split always gives
them and simply do not integrate it until the thaw - which is the ticket's
"small asteroids ... are given a random initial speed and direction as usual for
a split event", arriving for free rather than as a special case.

### Homing missiles

A frozen rock still carries the `vx`/`vy` it *would* have had, so `lead_point()`
happily aims at where the rock would be by now. `HomingMissile.update(width,
height, targets_frozen=False)` drops the lead to zero and aims dead at the
target instead (the ticket's own suggestion), which is also what the rock's
position means while the world is stopped.

### The flash

Both ends of the freeze get one: a solid overlay over the whole screen in the
weapon's own cyan, whose alpha falls linearly to zero over
`TIME_FREEZE_FLASH_FRAMES` (30) frames. Activation lights it from
`TimeFreeze.begin`, the thaw relights it from `TimeFreeze.update` on the frame
the countdown runs out (issue #13: "at the end of the freeze time effect, the
screen flashes again"), and a re-activation mid-freeze replays it like the
second announcement it is. The overlay ages first and the crossing relights it
second, which is the difference between the thaw opening at the same peak the
activation got and starting a visible shade dimmer.

It is its own clock, deliberately shorter than the freeze: a flash that lasted
eight seconds would be a stain over the HUD rather than an announcement. A
level-boundary cancel flashes neither end - the ticket says "no screen flash
effect needed", and a boundary that ate a freeze is not an event the player
watched happen.

The overlay is drawn LAST, over the HUD as well as the field: the ticket says
"the screen should flash", and a flash that politely stops short of the player's
instruments is a different effect than the one asked for.

### The countdown

It counts frames of ACTIVE play, like every other clock in the game: the level
intro and the pause suspend it for free, because `GameState.update()` is not
running in either. The tick-tock loop is re-established per frame by
`_sync_sound_loops`, and the app clears loops on every pause and transition.

The tick is the LAST of the world's clocks in the frame - after the movers,
after the spawn clocks, before the collision passes - so the freeze holds all of
them for the same N whole frames, and the frame it runs out on is the frame the
thaw's flash is painted on.

## Decisions the ticket left open

Recorded here so a disagreement is an argument rather than a surprise:

- **The spawn clocks stop too.** A saucer arriving mid-freeze would be the only
  new thing in a stopped world, and it would arrive *moving*. The ticket lists
  what is frozen and says nothing about spawns; "freeze time" is the reading.
- **A gravity well still pulls.** Wells keep working (the ticket's rule), and
  `apply_pull` only ever bends velocities - so a well spent winding up a frozen
  rock hands it a head start at the thaw. That is a consequence of the rule, not
  a special case, and it is the fun one.
- **The particles keep moving.** They are cosmetic, they are not in the
  ticket's frozen list, and freezing them would stall every explosion's fade.
- **The stopwatch outlives the weapon.** The ticket allows a weapon switch
  mid-freeze, so "the world is stopped" is field state (`GameField.frozen`) and
  the countdown lives in `entities/time_freeze.py`, which the field holds. The
  weapon owns the meter and nothing else; a holstered weapon has no frame in
  which to count down.
- **Grace periods freeze with their object.** An icon or a fuel pod spawned a
  moment before the press is skipped by the same `update` that carries its
  drift, so its 90-frame immunity to asteroids, saucer fire and a well's core
  lasts the whole freeze on top. Grace is a frame budget and the freeze stops
  that clock with every other one; the ticket never mentions it, and a newborn
  icon surviving a stopped world is the friendly reading. Mines are the mirror
  case: the player's own mines are not frozen, so their grace burns down
  normally while the world waits.

## Scoring, audio and identity

- Identity: HUD label and icon colour CYAN (the palette's one weapon colour
  nobody had claimed), badge letter **F**, slot 8, hotkey `8`.
- **STOP is the activation cue** (`speech/STOP.wav`), spoken once per press on
  the frame the press lands - the ticket's "activation should play a sound
  effect", in the one voice the game already has for telling the world what to
  do. It belongs at the START: the word is what the rocks, saucers and slugs are
  obeying, and the tick-tock that follows is the sound of them obeying it. A
  re-activation inside a freeze says it again, because that press is a fresh
  activation and not an extension. Nothing is said when the freeze ends: the
  flash returns and the ticking stops, and a second word would put the effect's
  only voice at the wrong end of it.
- The tick-tock loop (`sfx/ticktock.wav`) runs while the freeze is on and stops
  on the frame it ends - a loop rather than a cue per frame, so three seconds and
  eight seconds sound identical and neither stutters.
- The weapon says its own name when it comes to hand (`8-time-freeze`).
- The `--debug` icon key is **Z**, not F: `F` is the fuel pod's cheat from the
  original spec's debug option, and the debug map answers `WEAPON_ICON_KEYS`
  before `FUEL_POD_KEY`, so a second claim on F would silently delete the pod.

## Frame order

Nothing new. The freeze changes which objects *move*, and the passes are
unchanged - they read positions, and a frozen object's position is simply not
changing. No pass module is added, and `test_pass_contract.py` therefore has one
fewer thing to police.
