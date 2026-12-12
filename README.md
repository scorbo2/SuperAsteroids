# SuperAsteroids

A clone of the classic "Asteroids" arcade game, but with some cool improvements and new features.

Moved here from the [https://github.com/scorbo2/ai-playground](ai-playground) as it's getting quite large.

Work in progress.

## Quick start

The game's only dependency is `pygame-ce` (pinned in `requirements.txt`). If you don't already have it, you can set up a venv very easily. On Linux, it looks like this:

```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Then, launch the game as a module from the project root:

```
python -m superasteroids
```

Flags: `--test` (boot the title screen, exit after 250 ms with code 0), `--debug`
(cheat hotkeys), `--cheat` (start with every weapon at power 5), `--no-fuel`
(unlimited fuel), `--newtonian` (Newtonian flight - see below), `--nosound`
(start muted; `F2` toggles sound - including the weapons' spoken names - at any
time).

## Tests

Run the tests with pytest. Dev requirements are separate from the game's, so a
player's install stays a single package:

```
pip install -r requirements-dev.txt
python -m pytest tests -q            # 1,000+ tests, about 3 seconds
python -m pytest -m "not integration" -q   # skip the subprocess boot checks
```

The suite is hermetic: `tests/conftest.py` forces `SDL_VIDEODRIVER=dummy` and
`SDL_AUDIODRIVER=dummy` before pygame is imported, so no window ever opens and
the mixer talks to a stub device. Nothing in it opens a window, grabs audio,
reads the clock, or needs a display - CI can run it headless as-is. See
[tests/README.md](tests/README.md) for the fixtures, the doubles, and the list of
places where the code and the `docs/` spec disagree (pinned by tests, not
quietly "fixed").

Note that `superasteroids` is not yet an installable distribution (there is no
`pyproject.toml`), so `python -m superasteroids` and `python -m pytest` must be
run from this project's root, or `PYTHONPATH` must point at it.

## Working on the code?

[AGENTS.md](AGENTS.md) has the source layout, the rules the test suite enforces
(where the world lives, what a collision pass may and may not do, why the frame
order stays in one function), and a "where to look first" table. Human or robot,
you will want it before touching `superasteroids/states/`.

## Help screen (press `H` on the title screen)

The title screen offers two keys: `Enter` starts a game, and `H` opens a
one-screen tour of everything out there that you can shoot, collect, or regret
bumping into (issue
[#10](https://github.com/scorbo2/SuperAsteroids/issues/10)):

* one row per weapon icon, in hotkey order - the icon, its number, and a
  one-line description (that number is the key you press in game, same as the
  HUD's `2 Laser: L2` style numbering);
* the enemy saucer, on its own row, with the warning it deserves;
* the fuel pod, on its own row, with what it does to your tank.

Asteroids get no row: you meet those first, and they need no introduction. The
starfield keeps twinkling behind the list, `ESC` returns you to the title
screen, and that is the only other thing this screen does - nothing moves,
nothing shoots, nothing dies. Every picture is drawn by the same code that draws the real object in Game
Mode, so the icon you read about is the icon you pick up. See
[docs/help_screen.md](docs/help_screen.md) for how that screen is put together.

## Weapons (eight, and you keep them all)

There are eight weapon types in the game. Each has five power levels. The player starts with the Cannon on power level 1.

| Hotkey | Weapon | Icon | What it does |
| --- | --- | --- | --- |
| `1` | Cannon | white **C** on yellow | press-based square shots, in-flight caps, 20-degree fan from level 2 |
| `2` | Laser | white **L** on light blue | a charged beam that stops at the first thing it touches |
| `3` | Ramming shield | white **S** on red | a charged ring that destroys and bounces, and blocks enemy shots |
| `4` | Shrapnel mines | white **M** on brown | one proximity-fused mine per press, 8-way shrapnel burst |
| `5` | Gravity wells | white **G** on magenta | plants a singularity that drags the field into it |
| `6` | Homing missiles | white **H** on dodger blue | fire-and-forget rockets that hunt the nearest rock or saucer and detonate on it |
| `7` | Tesla arcs | white **T** on green | instant chain lightning: one bolt strikes the 1-4 hazards nearest the spot it was cast from, on a reload cadence |
| `8` | Time freeze | white **F** on cyan | no projectile at all: the world stops moving for 3-8 seconds while yours keeps flying |

### The arsenal: pick up everything, lose nothing

Your ship carries an **arsenal** - one slot per weapon type, one weapon in hand
(issue [#2](https://github.com/scorbo2/SuperAsteroids/issues/2)):

* Picking up an icon **never costs you anything**. A type you already own gains
  a power level in its own slot; a new type arrives at level 1 in its own slot.
  Either way it goes into hand automatically.
* `1`-`8` (numpad included) switch to any weapon you have earned, and `TAB`
  cycles through the weapons you have earned (skipping the ones you have not,
  and wrapping around) - `SHIFT`+`TAB` cycles the same list backwards. `9` is
  reserved for a future weapon. A digit for a weapon you have not found
  yet is a harmless miss; `TAB` never misses - with only one weapon earned it
  simply does nothing, in either direction.
* You can't un-learn a weapon: switching just puts one down. A weapon you put
  down stops firing but keeps its charge - and keeps recharging while holstered,
  so switching back never lands on a dead meter.
* Switching never pulls the trigger for you: the new weapon needs its own space
  press.
* Each weapon **says its own name** when it comes to hand - on a number key, on
  `TAB`, or when you pick up an icon that draws something different. A pickup
  plays its usual chime *and* the name (two sounds, one event); an icon of the
  weapon you already hold just powers it up and stays quiet. Muted by `F2` like
  everything else.
* Perks belong to the weapon **in hand**. Want the level-5 immunity to your own
  mines? Hold the mine weapon.
* The HUD's weapon block (issue
  [#6](https://github.com/scorbo2/SuperAsteroids/issues/6)) is four permanent
  rows: a `Weapons` header, the weapon in hand with its slot number and power
  level ("2 Laser: L2", in the weapon's own colour), its charge bar (the row
  stays reserved even when the weapon in hand has no meter), and one
  powerup-style icon per weapon type in the game. Acquired icons wear the
  weapon's colour, unearned ones are gray with a white letter, and the icon of
  the weapon you are holding wears a thin white frame. Adding a weapon type
  shrinks the icons; the panel itself never grows.

See [docs/weapon_switching.md](docs/weapon_switching.md) for the arsenal model
and the gotchas, and [docs/hud_redesign.md](docs/hud_redesign.md) for the
weapon block's design (issue #6).

### Cannon

Simple projectile weapon. At higher levels, fires three shots at once
in an arc pattern. Higher power levels make your projectiles larger
and travel faster.

### Laser

Cuts through almost anything. At higher power levels, the beam is longer
and can destroy even large asteroids with a single contact.

Note: the laser deactivates automatically on the first contact with any
target. You have to reactivate it manually!

### Ramming sheild

Hold space to activate the shield, and then fly directly into any enemy
to damage or destroy it! At higher power levels, the shield grows larger
and holds its charge better. Keep an eye on the charge level in the HUD!
If it falls too low, the shield will lower until it recharges!

### Shrapnel mines

Your best friend and your worst enemy. Press space to drop one behind
your ship, but watch out! Anything that comes too near the mine will
activate its detonator, sending shrapnel everywhere! At power level 5,
you gain immunity to your own mines.

### Gravity wells

Press space to plant a mini black hole 200ps behind your ship. It will
attract and crush any ship or asteroid that falls within its grasp - even
your own ship! A gravity well is both a slingshot and a hazard in one
keypress.

### Homing missiles

Pressing space launches a rocket. It leaves from your ship carrying your
velocity, locks onto the nearest asteroid or UFO and steers towards it.
Homing missiles have limited fuel. If they run out of fuel, they coast to
a stop and become dangerous mines - warheads still active, will explode
on contact with any ship, projectile, or asteroid.

### Time freeze

The one weapon that fires nothing. Press space with a full charge bar and the
world says **STOP**: rocks, saucers, enemy shots, icons and fuel pods hold
station, the screen flashes cyan and the world's clock ticks away the freeze.

**You** do not stop. You can turn, thrust, shoot and switch weapons all the way
through, so a freeze is how you get out of a corner or line up a shot - not a
pause button. Everything you set in motion before the freeze keeps going, and so
do your mines, wells, arcs and missiles.

The charge bar IS the cooldown: activating empties it, it refills over 20 seconds
at power 1 down to 10 at power 5, and the weapon only fires again at a full bar.
Grabbing another freeze icon refills it on the spot, which is the only way to
freeze twice in a row. A freeze does not count as a "shot" on the Game Over
stats, and when it wears off the screen flashes once more and the world starts
moving again.

See [docs/time_freeze.md](docs/time_freeze.md) for the numbers and the rules the
ticket left open.

## Enemy saucers (they bite back)

A saucer is not the one-hit nuisance the original arcade game handed you. Each
one is built for the level it spawns on, so a level-1 saucer is still the
classic target and a level-9 one is a small siege:

| Level | Hits to kill | Notes |
| --- | --- | --- |
| 1 | 1 | spec-era saucer: 2 px/frame drift, yellow slug, half your range |
| 3-4 | 2 | slugs turn orange and start out-ranging a level-1 cannon shot |
| 5+ | 3 (up to 8) | red slugs, full-length reach, faster drift |

How to read one at a glance: its six rim lights are the armor gauge (they burn
out as you chip it), and a hit that failed to kill flashes the whole disc red for
a moment. Its bullet's color tells you how far that bullet will travel.

What hits hardest: a homing missile warhead, a power-3+ laser beam, and a power-3+
ramming ring each take two armor points; everything else takes one. A gravity
well's core takes all of them at once - the core does not negotiate.

Kill one and it pays out: **1-3 powerup icons and/or fuel pods**, spread around
the wreck. That is the only guaranteed drop in the game, which is the point - if
you can survive the saucers, a kill should be worth the detour. Watch out for a
second saucer parked on the wreck, though: saucers steal drops on contact, grace
period or not, and they will eat your paycheck.

See [docs/ufo_enhancements.md](docs/ufo_enhancements.md) for the numbers, the
tuning knobs, and the deliberate weirdnesses.

## Fuel (the gauge, and the tank that talks)

A fresh run starts with **600 units of fuel** and spends one unit for every
frame you actually thrust. Out of fuel costs you thrust *only*: you can still
turn, still shoot, and still coast on momentum - you just cannot push your way
out of a rock field. Pods pay out 60 units each, every level advance tips you
120 more, and a weapon in hand at power level 5 drips fuel back while you coast
(all capped at 600).

The HUD's `Fuel:` gauge is a three-band warning light now, and the tank narrates
it ([issue #8](https://github.com/scorbo2/SuperAsteroids/issues/8)):

| Fuel in the tank | The gauge (fill on its trough) | What you hear |
| --- | --- | --- |
| above 25% | green on dark green | nothing |
| 10% up to 25% | yellow on dark yellow | "Low fuel", as the burn drops you under 25% |
| under 10% | red on dark red | "Critical fuel" under 10%, "Fuel depleted" at zero |

The whole bar changes together, so a low tank turns the *gauge* yellow rather
than just the sliver of fuel left in it. Both halves key off the same two
numbers (`FUEL_LOW_FRACTION` and `FUEL_CRITICAL_FRACTION` in
`constants/fuel.py`), so the bar cannot look safe while the voice says
otherwise. The warnings are spoken clips from
`assets/speech/` - the same folder your weapons talk out of - so one speaks at a
time and `F2` mutes the lot.

Two small rules make this bearable to listen to. Refuelling is silent, and each
warning fires per *downward* crossing: drain under a quarter, grab a pod, drain
under a quarter again, and you hear "Low fuel" twice. But a warning stays quiet
until the tank has climbed 2% of its capacity back over the line it warned
about, so feathering the throttle on the 25% line says it once rather than
clicking along with your right hand.

See [docs/fuel_warnings.md](docs/fuel_warnings.md) for the bands, the latching,
and where each piece lives.

## "Debug mode" (cheating)

Starting the game with the `--debug` argument enters "debug mode", where
you can try all the different weapon types easily.

`C`/`L`/`S`/`M`/`G`/`H`/`T`/`Z` spawn Cannon/Laser/Shield/Mines/Wells/Missile/
Tesla/Time-freeze icons, `F` spawns a fuel pod, `U` spawns an enemy UFO (at the
current level, armor and all - which makes it the quickest way to try the armored
saucers).

`Z` rather than `F` for the Time freeze: the weapon's icon badge is `F`, but `F`
is the fuel pod's cheat key from the original spec's debug option, and the two
would fight over one key.

## Bigger cheats: `--cheat` and `--no-fuel`

`--debug` hands you a powerup icon and hopes you catch it. Two more flags skip
that part entirely (issue #20):

```
python -m superasteroids --cheat                # all eight weapons, power 5
python -m superasteroids --no-fuel              # the tank never goes down
python -m superasteroids --cheat --no-fuel --debug   # the full arsenal, and
                                                    # the spawn hotkeys too
```

`--cheat` starts the run with every weapon type equipped at power level 5. All
eight slots are live from the first frame, so `1`-`8` draw any of them, `TAB`
cycles the whole rack, and every power-5 perk (fuel regen, immunity to your own
mines/wells/missiles, unlimited mines and wells) is already in effect - keyed, as
always, on the weapon you are actually holding.

`--no-fuel` sets the craft's fuel consumption to zero. Thrust, exhaust puffs and
the thruster loop all behave exactly as they do now; fuel simply never leaves the
tank, so the fuel bar stays full and the spoken fuel warnings never fire.

Three things these cheats deliberately do NOT do:

* they do not make you invincible. Rocks, saucers and your own shrapnel all
  still kill you, and a Game Over still shows your real hit rate.
* they do not refill anything you have already spent. A level advance still
  hands out its usual fuel bonus (onto a tank that cannot go down), and
  homing missiles still burn their own independent fuel - `--no-fuel` is about
  the *craft's* tank, which is the only one the fuel HUD shows.
* they do not change what you score or how a run is reported. The Game Over
  screen counts the shots you actually fired.

Both flags apply when a run is *built*, so they reach every game started by that
invocation - including a restart after Game Over - and a run started without them
is unaffected. Pause and resume change nothing: a paused cheat comes back the same
cheated world it was.

See [docs/cheat_modes.md](docs/cheat_modes.md) for where each flag is read and
why neither one needed a new rule.

## Newtonian flight: `--newtonian`

Not a cheat - a different sky. The honest ship coasts to a stop: release thrust
and friction bleeds the speed away until the stall rule parks you. `--newtonian`
retires exactly that (issue #22):

```
python -m superasteroids --newtonian            # momentum carries you
```

With the flag on, releasing thrust no longer applies any friction, so the craft
keeps the velocity it earned and drifts until you burn it off - retro-thrust,
or a gravity well, is the only brake left. The maximum speed still applies (the
cap lives in the thrust rule, not the friction rule), rotation, weapons, fuel
and the wrap all behave exactly as they do in the honest sky.

Two things it deliberately does NOT change:

* it is craft-only. Mines and homing missiles coast under their own tuned drag,
  and a gravity well in this mode stops being a drag you fight and becomes a
  slingshot that accumulates - up to the craft's max speed, which the well's
  clamp still holds.
* it does not touch the fuel economy. A dry tank in a frictionless sky means
  you drift forever on momentum you cannot add to; the tank still reads the
  same, still warns the same.

Like the cheats, the flag applies when a run is *built*: it reaches every game
started by that invocation - restarts included - and pause/resume change
nothing. See [docs/newtonian_mode.md](docs/newtonian_mode.md) for where the
flag is read and why the mode is a rate rather than a branch.
