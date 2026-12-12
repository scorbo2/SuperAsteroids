# Newtonian flight (issue #22)

> The game currently "coasts slowly to a stop": release thrust and
> `PLAYER_FRICTION` (0.98/frame) bleeds the speed away until the stall rule
> (`PLAYER_STALL_SPEED`) parks the craft. Add a `--newtonian` option that
> reduces friction to zero: the player craft's maximum speed still applies,
> but releasing the thrust key no longer applies friction.

A one-flag feature, and like issue #20's cheats it is one line of physics
wearing a design question: does the mode get its own rules, or does it
configure the ordinary ones? It configures them, the same way `--no-fuel`
does - by handing the craft a RATE instead of a branch.

## What the flag does

* The craft's coasting friction becomes `NEWTONIAN_FRICTION` (1.0), a velocity
  multiplier that decays nothing. `PlayerCraft` reads "at or above 1.0" as
  "no friction at all".
* The stall snap is retired WITH the friction. "Coast to a clean stop" is one
  mechanism in two halves, and a frictionless sky that still parked slow
  drifts would be the one dissipative rule left in the world.
* The maximum speed still applies: `PLAYER_MAX_SPEED` is enforced in
  `_thrust`, in `bounce` (ramming shield) and in the gravity-well pass -
  nowhere in the friction rule the mode stands down.
* Everything else is untouched: rotation, weapons, fuel, the wrap, the
  exhaust puffs and the thruster loop (they gate on the thrusting report,
  which the mode never touches). A dry tank in a frictionless sky means you
  drift forever on momentum you cannot add to.

## Scope: the craft only

`PLAYER_FRICTION` is shared: mines (`entities/mine.py`) and homing missiles
(`entities/missile.py`) coast under the same multiplier AND the same stall
rule. The mode retires it for the CRAFT only. Mines and rockets keep their
tuned drag - those tables were balanced against it, and the flight model is
the craft's, not the world's (AGENTS.md rule 4: an entity owns its own
state).

## The gravity-well coupling

`constants/gravity_wells.py` tunes `GRAVITY_WELL_MIN_CRAFT_PULL` against the
0.98 friction: a pull settles at ~3 px/frame of drift against the craft's
thrust, which is what makes a well "a drag you fight". Under `--newtonian`
there is no drag to fight - the pull ACCUMULATES frame after frame and rides
the craft up to `PLAYER_MAX_SPEED`, which the pass's clamp
(`_add_velocity_and_clamp`) still holds. The hazard becomes a slingshot you
can actually reach. Deliberate, and commented at the constant; nothing else
about the well tables changes, because they were never balanced against the
flag.

## Where the flag is read

Same table shape as [cheat_modes.md](cheat_modes.md), one flag instead of two:

| Layer | File | What it does with the flag |
| --- | --- | --- |
| parse | `superasteroids/cli.py` | `--newtonian` -> `newtonian`. This is where a flag stops being a command-line spelling. |
| carry | `superasteroids/app.py` | Stores it, like `cheat_mode` and `sound_on`. The shell never interprets it. |
| apply | `superasteroids/states/game.py`, `GameState.__init__` | The ONLY reader: turns the boolean into the craft's friction RATE. |
| craft | `superasteroids/entities/player.py` | `friction` (defaults to the spec's `PLAYER_FRICTION`); `_apply_friction` stands down at 1.0. |

The consequences fall out of the single reader, exactly as they do for the
cheats: the mode cannot leak into an honest run; every run from one
invocation is frictionless (`to_game()` rebuilds the world and re-reads the
switch, so `R` at Game Over restarts a frictionless game); pause/resume needs
no thought; and the level sweep never touches the craft, so the rate survives
every level the player gets to.

## Why a rate and not a branch

`PlayerCraft` already does this for fuel: `--no-fuel` hands it
`fuel_consumption_per_frame=0` rather than a flag, because every rule the
tank feeds reads one number and none of them should learn a command line
exists. Friction gets the same treatment for the same reason - `_apply_friction`
keeps reading one number per coasting frame, and the only new knowledge in
the craft is the single comparison `friction >= NEWTONIAN_FRICTION`. A
`self.newtonian` boolean read from inside the physics would have put the
command line one layer deeper than the app shell, which is the one thing
this codebase's layering forbids.

## Where it is tested

| File | What it pins |
| --- | --- |
| `tests/test_cli.py` | the flag parses, defaults off, and reaches the app shell's constructor under the right name |
| `tests/test_app.py::TestNewtonianFlag` | the shell carries it (default off), and the worlds its transitions build come out frictionless - including a restart after Game Over |
| `tests/test_game_state_core.py::TestNewtonianMode` | the kernel wiring: an ordinary world still hands the craft `PLAYER_FRICTION`, a flagged world hands it `NEWTONIAN_FRICTION` |
| `tests/test_player_craft.py::TestNewtonianFlight` | the physics: coasting preserves velocity exactly, no stall snap under the threshold, the max-speed cap still holds over 500 thrust frames, and a dry tank coasts too |
| `tests/test_smoke_boot.py` | the real package boots with the flag (and with `--debug`), and `--help` advertises it |