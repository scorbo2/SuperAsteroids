# Notes for coding agents

How to run the thing, where the code lives, and the handful of rules that keep
the design from sliding back. The user-facing docs are
[README.md](README.md); the original gameplay brief is
[docs/SuperAsteroids2.md](docs/SuperAsteroids2.md); the test suite's own guide
is [tests/README.md](tests/README.md).

## Run it

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest tests -q              # 1,000+ tests, ~3 s, fully headless
python -m pytest -m "not integration"  # skip the subprocess boot checks
python -m superasteroids --debug       # play it (dummy-free, needs a display)
```

`superasteroids` is deliberately **not** an installable distribution (there is
no `pyproject.toml`), so run both commands from the repo root. `pytest.ini` puts
the root on `pythonpath` and sets `--strict-markers`; the only custom marker is
`integration`.

## Layout

All game code lives under the single `superasteroids/` import root, so no
generic module name (`sound`, `score`, `hud`, ...) is ever imported from the
bare top level:

```
.
├── superasteroids/         # the one import root
│   ├── __main__.py         # entry hook for `python -m superasteroids`
│   ├── cli.py              # argument parsing (--test, --debug, --cheat,
│   │                       #   --no-fuel, --newtonian, --nosound)
│   ├── app.py              # window, game loop, state transitions (to_game,
│   │                       # to_pause, to_game_over), the sound switch
│   ├── assets/sfx/         # bundled .wav files, addressed via resources.py
│   ├── assets/speech/      # the eight spoken weapon names (+ the freeze's
│   │                       # STOP), same loader
│   ├── effects/            # starfield.py, particles.py (cosmetic only)
│   ├── entities/           # one file per thing that moves: asteroid,
│   │                       # player, ufo, projectile, mine, missile,
│   │                       # gravity_well, tesla_arc, powerup, fuel_pod -
│   │                       # and time_freeze, which moves nothing and owns
│   │                       # the countdown of a world that has stopped
│   ├── states/             # title_screen, help_screen, pause, game_over,
│   │   │                   #   base, and game.py = Game Mode's kernel
│   │   │                   #   (frame order)
│   │   ├── field.py        #   GameField: the 12 object lists, the craft,
│   │   │                   #   its arsenal, score, level + the world VERBS
│   │   ├── debug.py        #   the --debug cheat spawns
│   │   └── passes/         #   collision passes, one module per subsystem
│   ├── weapons/            # base.py (Weapon/ChargedWeapon), one module per
│   │                       # weapon, catalogue.py (tables + factory),
│   │                       # arsenal.py (slots), hotkeys.py
│   ├── constants/          # tunables, one module per domain; __init__
│   │                       # re-exports all of them (audited by a test)
│   ├── font_manager.py     # cached pygame fonts
│   ├── hud.py              # HudData + build_hud_data + the drawing
│   ├── position_utils.py   # torus_distance, shortest_delta (screen wrap)
│   ├── resources.py        # asset paths, relative to the package
│   ├── score.py            # ScoreTracker: shots, hits, hit rate, nickname
│   └── sound.py            # SoundManager + the SFX_*/SPEECH_* name table
├── docs/                   # SuperAsteroids2.md = original spec, plus the
│                           # per-feature write-ups and known spec disagreements
└── tests/                  # hermetic pytest suite (see tests/README.md)
```

Tests mirror source modules by name (`entities/ufo.py` →
`tests/test_ufo.py`), so "what covers this file?" is answerable by name alone.
`tests/README.md` has the full mapping table.

## The rules that hold the design up

**1. `GameField` owns the world, and its verbs are the only way to change it.**
The twelve object lists, the craft, its arsenal, the score and the level live on
`states/field.py`. Anything that destroys an asteroid, kills a saucer, detonates
a mine, retires a drop, plays a cue, changes the weapon in hand, or ends the run
does it through a *named* verb (`apply_asteroid_impact`, `destroy_ufo`,
`detonate_mine`, `destroy_drop`, `play`, `select_weapon_slot`, `cycle_weapons`,
`acquire_weapon`, `freeze_time`, `cancel_time_freeze`, `game_over`), because that is where the "exactly once per frame" and
idempotence rules live. Several passes legitimately reach the same object in one
frame; the verb is what stops them double-killing it.

**2. A pass is a plain function of the world.** Every pass in `states/passes/`
takes `(field, width, height)` and answers with a verdict: `False` means "the
craft is gone, Game Over has been asked for, stop the frame", `True` means keep
going, `None` means the pass cannot end the game. `width`/`height` are the *live*
window size so a resize cannot make a wrap check stale. Passes never import or
name `GameState`, never touch `field.app`, and only `states/game.py` may call
one.

**3. The frame order lives in exactly one place: `GameState.update()`.** Which
pass runs first decides who survives, so the order IS gameplay spec. Do not
build an event bus, a self-registering handler list, or a per-pass scheduler -
and do not "temporarily" call a pass from a weapon or the HUD. The order and the
reason each step sits where it does are documented at the top of `game.py`.

**4. Entities carry their own state; the owner arbitrates the kill.** A saucer
knows its armor, drift and fire cadence (`entities/ufo.py`); a mine knows its
fuse; a missile knows its fuel and lead point. A pass decides *whether* something
dies this frame and calls the owning verb. Conversely, whoever owns an object
owns the effect on it: a gravity-well core and a mine blast shoot a missile down
inside their own passes, not in `missiles.py`.

An entity may also report *which* sound cue it owes (issue #8:
`PlayerCraft.fuel_warnings`). That is a deliberate, recorded exception to
"the kernel names the sound": the mine-pulse relay reports a boolean
(`mine.pulse_onset`) and the kernel supplies `SFX_MINE_PULSE`, while the craft
names its own cue. Cue names are string constants in `sound.py`, the kernel
still owns the `field.play(...)` call, and a threshold-to-cue table would have
exactly one caller. Two rules come with it: an entity reports at most ONE cue
per frame (`SoundManager` cuts a voice off when the next starts, so two queued
cues means hearing the second), and the report is reset by the entity's own
`update()` so it cannot outlive the frame that earned it.

**5. No forwarding seams for tests.** `GameState` has no `_damage_ufo`-style
one-liners onto field verbs, and no world lists of its own. Tests read
`state._field.asteroids` (or the `_WorldView` descriptors like
`state._asteroids`) and call `state._field.<verb>(...)`. If a guard tells you a
seam appeared, delete the seam and fix the call site.

None of that is a code of honour - three guards enforce it:

| Guard | Keeps |
| --- | --- |
| `tests/test_pass_contract.py` | pass signatures and verdicts; no kernel coupling inside `passes/`; only the kernel imports a pass; **every public pass is actually called by `update()`** (read from the AST, so a commented-out call fails) |
| `tests/test_kernel_seams.py` | `GameState`'s test-only seam registry stays the empty dict it is |
| `tests/test_constants.py` | no duplicate constant names, no `__all__` drift, no import cycles in the `constants/` facade |

Their shared AST plumbing is `tests/architecture.py`, which holds no rules - add
a helper there when a second guard would otherwise parse the same file.

## Where to look first

| I want to... | Go here |
| --- | --- |
| change what a weapon does | `weapons/<weapon>.py` (its own numbers), then its pass in `states/passes/` |
| change a collision rule | the pass that owns it in `states/passes/` |
| add a rule that destroys something | add/extend a `GameField` verb, then call it from the pass |
| change the order passes run in | `states/game.py`, `update()` - and expect the guards to argue |
| change what the HUD shows | `hud.py` (`build_hud_data` reads the world; `HudData` is its vocabulary) |
| change what Game Over shows | `states/game_over.py` (`build_game_over_report` reads the finished world; `GameOverReport` is its vocabulary, and `run_report` is how it crosses the transition) |
| change what the Help screen says | `constants/ui.py` (`WEAPON_HELP_LINES`, the two hazard lines); `states/help_screen.py` owns the row order, the pictures and the block's one sizing knob |
| change a tunable | `constants/<domain>.py`, never a literal in a pass |
| add a cheat key | `states/debug.py` (+ its gate in `game.handle_events`) |
| change what a cheat mode grants | `cli.py` (the flag), `app.py` (the switch it becomes), `states/game.py::__init__` (the only reader); the rules themselves live with `weapons/arsenal.py::grant_all` and `entities/player.py` - see `docs/cheat_modes.md` |
| change what the flight-model option grants | `cli.py` (the flag), `app.py` (the switch it becomes), `states/game.py::__init__` (the only reader); the rate itself lives in `constants/player.py` and the craft reads it in `entities/player.py` - see `docs/newtonian_mode.md` |
| add a sound | `sound.py` name table, `assets/sfx/`, then `field.play(...)` from the owner |
| voice a weapon (or add one) | `assets/speech/`, its `SPEECH_*` names in `sound.py`, and the `WEAPON_VOICES` row in `weapons/catalogue.py` |
| change what the Time freeze holds still | `states/game.py` step 1 (`_update_when_unfrozen`, `_update_saucers`); the countdown itself is `entities/time_freeze.py` |

## Testing conventions

* Hermetic: `tests/conftest.py` forces the dummy SDL drivers at import time. No
  window, no audio device, no wall clock. **Frame counts are the unit of time.**
* Randomness: use the `stub_random` fixture or `game_state_factory(drop_roll=...)`.
  Never seed global random.
* White-box on purpose: tests call a pass directly with `state._field`, and read
  private attributes. A black-box test cannot express "the mine contact pass runs
  before the proximity pass".
* Shared helpers: `tests/conftest.py` (fixtures), `tests/fakes.py`
  (`FakeApp`, `FakeSound`, `FakeAsteroid`, ...), `weapon_setup.equip`,
  `hud_setup.hud_data`, `architecture.py` (AST plumbing).
* Names read as sentences; bare `assert` with a message when the case is not
  obvious; tables are asserted once, in the file that owns them.

## Style

Roughly 79 columns, one blank line between class members, two between top-level
defs. Comments and docstrings explain *why* and cite the spec by section
(`# spec: Enemy UFOs`) - the codebase's habit is a paragraph of reasoning above a
surprising constant, not a summary of the next line. Prefer the boring fix that
keeps the layering; no speculative abstractions, no framework for one caller.

## Before handing work over

Run the whole suite (`python -m pytest tests -q`) and the guards. If you moved
behaviour, prove it: the suite is white-box and cheap, and a seeded
multi-frame `update()` comparison is the usual evidence that a refactor changed
nothing. The user reviews and commits each change, so keep diffs reviewable and
avoid unrelated reformatting.
