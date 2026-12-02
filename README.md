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
(cheat hotkeys), `--nosound` (start muted; `F2` toggles sound at any time).

## Layout

All game code lives under the single `superasteroids/` import root, so no
generic module name (`sound`, `score`, `hud`, ...) is ever imported from the
bare top level:

```
.
├── superasteroids/         # the one import root
│   ├── __main__.py         # entry hook for `python -m superasteroids`
│   ├── cli.py              # argument parsing
│   ├── app.py              # window, game loop, state stack
│   ├── assets/sfx/         # bundled .wav files, addressed via resources.py
│   ├── effects/            # starfield, particles
│   ├── entities/           # asteroids, player, UFOs, projectiles, powerups
│   ├── states/             # title, playing, paused, game over
│   ├── weapons/            # the six weapon types
│   ├── constants/          # tunables, one module per domain; the package
│   │                       # __init__ re-exports all of them
│   ├── font_manager.py     # cached pygame fonts
│   ├── resources.py        # asset paths, relative to the package
│   └── hud.py score.py sound.py position_utils.py
└── tests/                  # hermetic pytest suite (see tests/README.md)
```

Run the tests with pytest. Dev requirements are separate from the game's, so a
player's install stays a single package:

```
pip install -r requirements-dev.txt
python -m pytest tests -q            # ~915 tests, about 3 seconds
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
`pyproject.toml`), so `python -m superasteroids` must be run from this project's
root, or `PYTHONPATH` must point at it.

## Weapons (six, not four)

There are six weapon types in the game. Each has five power levels. The player starts with the Cannon on power level 1.

| Weapon | Icon | What it does |
| --- | --- | --- |
| Cannon | white **C** on yellow | press-based square shots, in-flight caps, 20-degree fan from level 2 |
| Laser | white **L** on light blue | a charged beam that stops at the first thing it touches |
| Ramming shield | white **S** on red | a charged ring that destroys and bounces, and blocks enemy shots |
| Shrapnel mines | white **M** on brown | one proximity-fused mine per press, 8-way shrapnel burst |
| Gravity wells | white **G** on magenta | plants a singularity that drags the field into it |
| Homing missiles | white **H** on dodger blue | fire-and-forget rockets that hunt the nearest rock or saucer and detonate on it |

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

## "Debug mode" (cheating)

Starting the game with the `--debug` argument enters "debug mode", where
you can try all the different weapon types easily.

`C`/`L`/`S`/`M`/`G`/`H` spawn Cannon/Laser/Shield/Mines/Wells/Missile icons,
`F` spawns a fuel pod, `U` spawns an enemy UFO (at the current level, armor and
all - which makes it the quickest way to try the armored saucers).


