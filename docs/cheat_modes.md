# Cheat modes (issue #20)

> The existing `--debug` option is fine for allowing the user to spawn powerups
> at will, but it feels like additional, even more powerful, cheat modes would be
> useful:
>
> - `--cheat` - the player craft starts with all weapon types equipped at power
>   level 5
> - `--no-fuel` - sets the player craft fuel consumption rate to 0 (unlimited
>   fuel)

Both are one-line features wearing a bigger design question: does a cheat get its
own rules, or does it configure the ordinary ones? Every cheat in this codebase
has answered "configure", and this issue is the cleanest case for it, because a
cheat that set `weapon.power = 5` from a side door would have had to re-decide
what a power level IS - the perks, the charge meters, the HUD rows and the drop
table all read that number.

## The two rules, in full

### `--cheat`

* Every weapon type in `WEAPON_TYPES` occupies its own slot at
  `MAX_WEAPON_POWER` (5) at the moment the world is built.
* The weapon IN HAND is unchanged - still the default cannon - because this hands
  out hardware, it does not draw it. Drawing is `acquire`'s job (a powerup icon),
  and drawing says the weapon's name out loud. A run that announced eight weapons
  over the level-intro text would be a cheat that changed a sound rule.
* Everything a real arsenal grants comes with it, unmodified: the `1`-`8` slot
  hotkeys, the `TAB`/`Shift+TAB` ring (all eight landable), per-weapon charge
  meters, and the power-5 perks - which stay keyed to the weapon IN HAND, exactly
  as issue #2 rules them (a perk you switched away from is a perk you are not
  using).
* A power level is never lowered. `grant_all` only ever raises a slot, so calling
  it after honest pickups - or twice - cannot hand out a level twice, and cannot
  take one back.

### `--no-fuel`

* The craft's consumption RATE becomes `UNLIMITED_FUEL_CONSUMPTION_PER_FRAME`
  (0). It is a rate, not a flag and not a per-frame refill.
* The tank still starts full and is still capped at `FUEL_MAX`; the level-end
  bonus still lands on it (and still hits the cap, doing nothing).
* Thrust still costs nothing but still *reports* thrusting, so exhaust puffs and
  the shared thruster loop behave identically. Unlimited fuel is not
  "engines off".
* Issue #8's warnings go quiet for free: its three cues fire on DOWNWARD
  crossings of a threshold, and a tank that cannot fall crosses nothing. No
  special case was added to the warning table, and none is needed.
* Homing missiles keep their own fuel budget (`MISSILE_FUEL_MAX` per rocket,
  independent of the craft's tank since it was introduced). The issue promised
  the CRAFT's fuel, and the missile tank is a different tank; a `--no-fuel` run
  can still run out of rocket burn and coast.

## Where each flag is read

| Layer | File | What it does with the flag |
| --- | --- | --- |
| parse | `superasteroids/cli.py` | `--cheat` -> `cheat_mode`, `--no-fuel` -> `unlimited_fuel` (argparse's `no_fuel` dest). This is where a flag stops being a command-line spelling. |
| carry | `superasteroids/app.py` | Stores both, like `debug_mode` and `sound_on`. The shell is the only thing that saw `argv`; it never interprets them. |
| apply | `superasteroids/states/game.py`, `GameState.__init__` | The ONLY reader of both flags, because it is the only place that builds a craft and an arsenal. |
| arsenal | `superasteroids/weapons/arsenal.py::grant_all` | Fills the empty slots through `make_weapon` and tops the rest up with `boost()`. |
| craft | `superasteroids/entities/player.py` | `fuel_consumption_per_frame` (defaults to the spec's rate) and spends it in `_burn_fuel`. |

`GameState.__init__` is deliberately the single `app.cheat_mode` /
`app.unlimited_fuel` reader. Consequences fall out of that rather than being
tracked:

* a cheat cannot leak into an honest run, because no other code path consults it;
* every run from one invocation is cheated (`to_game()` builds a new world), which
  is what makes `R` at Game Over restart a cheated game;
* pause/resume needs no thought at all - the pause preserves the world the cheat
  already built, and `--cheat` is not re-applied to it;
* the level sweep is safe: `clear_objects()` sweeps objects, never the arsenal, so
  a cheated rack survives every level the player gets to.

## Why not a `states/cheats.py`?

`states/debug.py` exists because `--debug` has RULES of its own (the saucer cap,
the craft-clearance rule a cheat spawn must obey, the key map). These two have
none. The arsenal rule behind "all weapons equipped" belongs to the arsenal, which
owns slots; the fuel rule belongs to the craft, which owns its tank. A module in
front of them would be two three-line functions with one caller each, and it would
make the interesting fact - that neither cheat has any rules - harder to see, not
easier.

## Gotchas

* **The consumption rate is now the craft's own attribute.** It used to be read
  from `FUEL_CONSUMPTION_PER_FRAME` at burn time, so the way to write "imagine a
  much thirstier craft" in a test was to monkeypatch the module constant. That no
  longer reaches a craft that has already been built (`PlayerCraft.__init__`
  captured the default at definition time). Set
  `craft.fuel_consumption_per_frame` on the instance instead - which is what
  `tests/test_player_craft.py` now does.
* **`grant_all` clamps its top-up loop at `MAX_WEAPON_POWER`, not at the requested
  level.** `Weapon.boost()` clamps there, so a request the game cannot build
  (`grant_all(9)`) would spin forever on an exit condition keyed to the request.
  `tests/test_weapon_arsenal.py` pins this; `tests/weapon_setup.py` documents the
  same trap for the same reason.
* **`--cheat` says nothing.** If a future change ever routes the starting rack
  through `GameField.acquire_weapon`, eight weapon names get spoken at level one.
  `test_cheat_mode_should_construct_the_world_in_silence` is that guard.
* **`--no-fuel` does not stop a death by fuel-throttling tactics** - it just
  removes the reason to throttle. The craft's speed cap, friction and every
  collision rule are untouched.
* **A cheat does not touch scoring.** A power-5 cannon still records one shot per
  press, so `--cheat` runs report an honest (and often better) hit rate.

## Where it is tested

| File | What it pins |
| --- | --- |
| `tests/test_cli.py` | both flags parse, are independent, default off, and reach the app shell's constructor under the right names |
| `tests/test_app.py::TestCheatModeFlags` | the shell carries them, and the worlds its transitions build come out cheated (whole rack, zero rate, restart, resume) |
| `tests/test_game_state_core.py::TestCheatModes` | the world-level consequences: rack contents and power, perks already live, silence on construction, a 601-frame burn that never moves the tank, exhaust and the thruster loop still running, and a missile's own tank left alone |
| `tests/test_weapon_arsenal.py::TestGrantAll` | `grant_all` fills the right slot with the right TYPE, never moves the hand, only raises power, clamps instead of spinning, and leaves a full charge meter |
| `tests/test_player_craft.py::TestUnlimitedFuel` | a zero-rate craft never loses a unit, still accelerates, still reports thrusting, and never owes a warning cue |
| `tests/test_smoke_boot.py` | the real package boots with each flag (and both together), and `--help` advertises them |
