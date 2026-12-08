---
name: new-weapon-type
description: Checklist for adding a new weapon type to SuperAsteroids - the cannon/laser/shield/mines/wells/missiles/tesla/time-freeze system. Use when adding a weapon, its power-level tables, entity, collision pass, powerup icon, HUD slot, hotkey, sound cue, and the tests that pin every table together.
---

# Adding a new weapon type

This repo ships eight weapons (Cannon, Laser, Shield, Shrapnel mines,
Gravity wells, Homing missiles, Tesla arcs, Time freeze). The seventh and
eighth both arrived via this very checklist, so every step below is
field-tested - including the parts the first draft got wrong, which are marked
where they bit.
Every weapon is stitched into the same ~12 touchpoints, but the touchpoints
are a *maximum*, not a quota: the eighth weapon has no projectile, no world
list and no pass (it does have an activation cue - the press that launches
nothing says STOP), and two steps below reduce to "check, move on". One
slot/hotkey reservation remains (digit 9), the HUD's weapon block is a fixed
four rows whatever the weapon count (issue #6 - a new type
only shrinks the icon row), and the registry tests treat the newest weapon as
the template for the next, so follow the grooves that already exist rather
than inventing new ones.

Study one existing weapon end-to-end before writing anything. Good
models by kind:

| If the new weapon is... | Steal patterns from |
| --- | --- |
| a projectile spawner with a cap | `superasteroids/weapons/cannon.py` |
| a held, draining effect drawn by the weapon itself | `weapons/laser.py`, `weapons/shield.py` (both `ChargedWeapon`) |
| a placed object with its own entity + pass | `weapons/mine.py` + `entities/mine.py` + `states/passes/mines.py` |
| a field-altering object | `weapons/gravity_well.py` + `entities/gravity_well.py` + `states/passes/gravity_wells.py` |
| a smart projectile with reload + own movement | `weapons/missiles.py` + `entities/missile.py` + `states/passes/missiles.py` |
| a rule change instead of an object | `weapons/time_freeze.py` + `entities/time_freeze.py` (no pass, no world list - the kernel's own update/draw gates do the work) |

## Step 0 - Write the rules down first

Before touching code, decide (and put in the design write-up, `docs/`,
following `docs/homing_missiles.md` or the newer `docs/tesla_arcs.md`):

Decide your weapon's **growth axis** too - the six existing ones already
use: in-flight caps (cannon/mines/wells), reload cadence + salvo size
(missiles), charge drain (laser/shield), and target budget per strike
(tesla). A seventh growth axis needs a new press-gate test shape in step
12; reusing an existing one saves you that.

- **Press behaviour**: what one SPACE press does. Every weapon fires on
  KEYDOWN only; holding the bar does nothing except drain charged ones.
- **The press gate**: in-play cap (cannon/mines/wells), reload frames
  (missiles), or charge minimum (laser/shield). A *blocked* press must
  return `False` from `on_press` = no shot recorded, no SFX. This is a
  game-wide contract.
- **Five power levels**: `MAX_WEAPON_POWER` is 5 and every per-level
  table is five rows wide, indexed `weapon.index()` (= power - 1). Design
  a perk for level 5 (existing pattern: self-immunity perks, `destroy
  outright`, unlimited caps) and put it on the CURRENT weapon in hand, not
  on any slot in the arsenal.
- **Scoring**: one successful press = exactly one "shot" (a multi-rock
  salvo is still one shot). Asteroid destruction via
  `field.apply_asteroid_impact(score=True)` is a "hit"; UFO, drop and
  own-missile kills are not. `_on_weapon_press` also tallies the shot to
  `weapon.NAME` (issue #9's favorite/least-favorite stats), so your weapon
  is tallied by existing code the moment its `NAME` is registered - it
  needs no scoring row, table, or counter of its own.
- **Friendly fire**: does it endanger the player's own craft? If yes, it
  needs a grace period and/or a level-5 immunity, and its own pass calls
  `field.game_over(FRIENDLY_FIRE_MESSAGE)` and returns `False`.
- **Identity**: `NAME` string, HUD/powerup colour, one-letter powerup
  badge, activation cue.

## Step 1 - Constants (`superasteroids/constants/<weapon>.py`)

One module per domain. Per-level numbers live in a tuple named
`<WEAPON>_LEVEL_SPECS`, one row per power level, index 0 = power 1.
Define the colour as a named constant (e.g. `MISSILE_LABEL_COLOR =
DODGER_BLUE`) so `POWERUP_TYPES` and the class's `LABEL_COLOR` import the
*same name* and can never drift.

Then re-export every new name from `constants/__init__.py` - both the
`from ... import (...)` block and the `__all__` list.
`tests/test_constants.py` audits duplicates, `__all__` drift and import
cycles; it will be louder than you are. Passes must never contain literal
numbers - constants only.

## Step 2 - Powerup icon row (`constants/powerups.py`)

Add a row to `POWERUP_TYPES`: `(NAME, LABEL_COLOR, "B")`. This one tuple
is the drop table, the slot order, and (indirectly) the hotkey order:

- The name must **exactly** match your `Weapon.NAME` - lookups are by
  string, and a mismatch does not crash, it silently hands the player a
  cannon via the catalogue's fallback.
- **Append at the end.** Inserting mid-table silently re-maps everyone's
  hotkeys (slot N = key N+1).
- Badge letters C/L/S/M/G/H/T/F are claimed; pick a free one (and see step
  7's debug key). `tests/test_weapon_hotkeys.py` pins that no debug
  letter is ever a slot hotkey.
- **Same name, one more table**: `constants/ui.py::WEAPON_HELP_LINES` needs
  your row or `help_rows()` raises `KeyError` while painting the Help screen
  - the one screen a player opens to learn what your weapon does.
  `test_every_weapon_type_should_have_a_help_line_of_its_own` fails first.
  Mind the block's headroom too (docs/help_screen.md): that page predicted
  one row past nine to overflow the 400x300 minimum window by 3 px, which is
  what happened - paid for by `HELP_BLOCK_MARGIN` 8 -> 6 (a fit CHECK margin,
  so no pixel of layout moves at any window size).

Nothing else needed for drops to work: the powerup spawner, collection,
UFO payouts and debug cheats all read `POWERUP_TYPES`.

## Step 3 - The entity (only if the weapon spawns world objects)

"World objects" includes state that is not an object on screen: an entity may
be a plain stopwatch or tally holder with no `draw()` and no position. What
still applies is the split in step 4 - the meter stays on the weapon, the
countdown goes here - and rule 4 in AGENTS.md.

`superasteroids/entities/<thing>.py`, exported from `entities/__init__.py`
(import + `__all__`). The rules that make an entity fit in (copy from
`entities/mine.py` or `entities/missile.py`):

- It carries its own state, **including the weapon power level AT
  LAUNCH**, so the effect survives the player switching weapons.
- `update(width, height)` wraps via `wrap_around`; collisions compare via
  `torus_distance` / an `overlaps_circle`-style method - screen wrap is
  universal.
- One bounding circle for all collision checks, like everything else.
- It does NOT delete itself or make sounds; its owning pass + a `GameField`
  verb do that (rule 4 in AGENTS.md).

## Step 4 - The weapon class (`superasteroids/weapons/<weapon>.py`)

Subclass `Weapon` (or `ChargedWeapon` if it owns a charge bar - inheriting
that also gives it a HUD bar and the 20-charge press gate for free, which
`tests/test_weapon_registry.py` asserts belongs to Laser and Shield
*only*, so don't inherit it casually).

- Set `NAME` (the load-bearing string) and `LABEL_COLOR`.
- `on_press(craft, in_play_list) -> bool`: append to the list you were
  handed, return True **iff** activation succeeded. Blocked = False.
- Override `update()` for per-frame state (see missiles' reload tick) and
  `holstered_update()` for what happens while out of hand (missiles keep
  counting their reload; charged weapons recharge). If in doubt, read the
  two docstrings in `weapons/missiles.py` - they explain why.
- Override `draw(screen, craft)` only for self-drawn effects (beam, ring).
- Numbers come from `<WEAPON>_LEVEL_SPECS[self.index()]`, never literals.

## Step 5 - The catalogue (`weapons/catalogue.py` + `weapons/__init__.py`)

Add the class to the `_WEAPONS` dict. `WEAPON_TYPES` derives itself from
`POWERUP_TYPES`; the factory, `weapon_is_charged`, and the arsenal all
follow. Then re-export the class from `weapons/__init__.py` (import +
`__all__`) so `from superasteroids.weapons import <NewWeapon>` works for
game.py and the tests.

Hotkeys: **no production code** - `weapons/hotkeys.py` still reserves digit
9 (main row + numpad twin), so the next weapon's key lands automatically.
If your weapon spends that last reservation, the reservation table itself
goes away and the docstring's key-by-key list has to say so.

The TESTS do change though (this is where the first draft of this skill said
"do nothing" and got a red run): `EXPECTED_SLOT_NAMES`
grows, the "reserved digits point past the last slot" test must derive
its slice from `WEAPON_TYPES` (a reservation that your weapon just spent
is the design *working*, not eroding), and the docstring's key-by-key
list gains a line.

## Step 6 - World lists (`states/field.py`)

If the weapon spawns a new kind of object, give it a list:

- New attribute in `GameField.__init__` (with a comment on why it needs
  its own list, as `missiles` and `wells` have).
- Add it to `clear_objects()` - one line, and the field's docstring
  explicitly says this is "the only line it has to grow by" per new list.
- Add a `_WorldView` descriptor on `GameState` (`_drones =
  _WorldView("drones")`) so the kernel and the white-box tests read one
  world.
- Add the private name to **`tests/conftest.py::WORLD_LISTS`** (missed in
  the first draft; a silent one). The `game_state_factory` fixture clears
  the field by assigning `[]` to exactly those names - miss yours and
  every "GIVEN an empty field" test inherits a stale object from whatever
  ran before it in the same session.
- If other systems must ask "is one of mine in flight near X?", extend
  `all_projectiles` or add a fresh read-only view rather than reaching
  into lists.

## Step 7 - Kernel wiring (`states/game.py`)

Three small branches, all in existing methods (the eighth weapon needed four,
because "no projectile" means `_press_target_list` returns an empty list, the
cue helper returns early, a world-clock gate is new, and the flash is drawn
after the HUD):

1. `_press_target_list()`: which in-play list does your cap count (or
   just receive your spawns)? Add the `isinstance` branch.
2. `_play_weapon_activation_sound()`: map your weapon to its `SFX_*`
   name. (Precedent for *no* activation cue: mines, whose sounds come
   from the objects themselves.)
3. `update()` + `draw()`: movement loop and draw loop for your new list,
   at a deliberately chosen point (see step 8), and the object's own
   timers if it has any.

`_on_weapon_press` itself is generic - it records exactly one shot and
the cue on `True`. Do not add per-weapon scoring there.

If your weapon has a power-5 perk, add a `craft_is_immune_to_own_*`-style
helper to `GameField` using the existing `perk_active(weapon_type, power)`
shape - keyed on the weapon **in hand**.

## Step 8 - The collision pass (`states/passes/<subsystem>.py`)

A weapon that collides with nothing needs no pass at all - the time freeze has
none, and `test_pass_contract.py` is unchanged by it. What you still owe is the
frame-order decision: which clocks the effect suspends, and where in
`GameState.update()` the effect's own countdown ticks. Tick it LAST among the
world's clocks (after every mover and every spawn clock, before the arsenal
and the passes) or the frozen frame count is off by one somewhere.

New module, one per subsystem, if you do need one. The contract
(`passes/__init__.py`, enforced by `tests/test_pass_contract.py` reading the
AST) is strict:

- Public pass signature is exactly `(field, width, height)`, positional,
  no defaults, **with a return annotation**: `-> bool` (False = "craft is
  gone, Game Over asked for, stop the frame") or `-> None` (cannot end
  the game).
- Never import or name `GameState`; never touch `field.app` - use
  `field.play(...)` / `field.game_over(...)` verbs.
- All world changes go through `GameField` verbs. To destroy something
  shared, call the existing verb (`apply_asteroid_impact`, `damage_ufo`,
  `destroy_ufo`, `destroy_drop`, `detonate_mine`, `destroy_missile`). To
  destroy your OWN new object type from several places, add a new verb to
  `GameField` with the `try/remove/except ValueError: return` idempotence
  guard - several passes legitimately reach the same object per frame.
- **Every public pass must be called by `GameState.update()`.** Pick the
  frame-order slot where your pass runs (who-sees-the-collision-first
  decides who survives - e.g. mines run before enemy fire; a warhead
  pass runs before the mine fuse pass so mutual kills resolve in order),
  wire it in, and update the numbered order list in `game.py`'s module
  docstring. Inserting a step renumbers everything below it - in that
  docstring AND in `tests/README.md`, which recites the step numbers.
  Only the kernel may import a pass.
- **Frame-order gotcha the first draft never imagined:** if your pass
  splits asteroids, decide what happens when a second live object in the
  SAME pass reaches that rock's freshly-spawned child (the tesla pass
  claims split children into its per-frame claimed set, so one rock is
  one strike per frame "whether directly or via its own newborn"). The
  verbs won't save you: `apply_asteroid_impact` happily scores a hit for
  every call, idempotence guard or not.
- Whoever owns an object owns the kill: if your weapon's blasts can
  destroy a missile, that code lives in *your* pass, not in
  `missiles.py`.

## Step 9 - Sound (`sound.py` + `assets/sfx/`)

- Drop `<cue>.wav` in `superasteroids/assets/sfx/` (mono, 44100 Hz,
  signed 16-bit PCM, peak amplitude ~7000 - see `assets/sfx/README.md`;
  the gravity-well cues were synthesized in-project with stdlib `wave`,
  so that's the fallback when the arcade pack has nothing suitable).
- Add `SFX_<NAME> = "<cue>"` to the name table AND to `ALL_SOUNDS`.
  `tests/test_assets.py` fails both directions: declared-but-missing and
  file-but-undeclared.
- Update the `assets/sfx/README.md` table - that README is the
  authority on which events get cues. Precedent: inventing no cue is
  legitimate (missile shoot-downs are deliberately silent *because* the
  README defines no sample for them).
- **The eighth weapon also needs a voice**, and it is three separate
  registrations: the clip in `superasteroids/assets/speech/`, its
  `SPEECH_*` name in `sound.py` **plus `ALL_SPEECH`** (not `ALL_SFX` -
  the loader reads two directories, and a name in the wrong one loads
  nothing), and the `WEAPON_VOICES[<NAME>]` row in
  `weapons/catalogue.py`. Nothing crashes if you skip it: the weapon
  switches in silence, and `tests/test_weapon_registry.py` is the only
  thing that notices. The switch cue itself is already wired -
  `GameField`'s hand-changing verbs voice any type that has a row, so
  no new call site is needed.
- New continuous loops go through `set_active_loops()` in
  `GameState._sync_sound_loops`, not `play()`. Precedent: the time freeze's
  tick-tock, started when the world freezes and stopped when it thaws.
- A cue may be reported by an ENTITY rather than named by the kernel
  (AGENTS.md rule 4's recorded exception): at most one per frame, and the
  entity's own `update()` clears the report. Precedent:
  `PlayerCraft.fuel_warnings` and the mine's `pulse_onset`. Reach for it last:
  the time freeze started that way and then moved its cue onto the press, which
  deleted the flag, the kernel branch and the "which frame owns it" question
  along with it. An entity should only report a cue the kernel cannot possibly
  know about.

## Step 10 - HUD

**Zero code** as of issue #6: `hud.py::_weapon_icons` builds one icon per
arsenal slot from `arsenal.names`, the letter and colour come from
`POWERUP_LETTERS`/`POWERUP_COLORS` (which are keyed off the same
`POWERUP_TYPES` row you added in step 2), the weapon-in-hand row and the
charge line read `arsenal.active`, and the panel's four weapon rows cost
the same whatever the arsenal holds.

**Still check the fit** - the free step of one release is the trap of the
next. `test_hud.py` pins that the panel + margins fits `MIN_WINDOW_HEIGHT`
and that the icon row keeps its minimum gap and stays inside the panel. New
weapons are absorbed by the icon DIAMETER shrinking (nine icons at ~16 px
is the designed worst case, because `hotkeys.py` claims digits 1-9 only);
if a future change ever raises that digit cap, icons shrink toward
`HUD_MIN_FONT_SIZE` before anything else moves. Do NOT let yourself be
talked into "the HUD just hides at tiny windows, who cares" - the regression
tests exist precisely because a hidden HUD is a dead game.

## Step 11 - Debug cheat (`states/debug.py`)

Add `(pygame.K_<letter>, "<Weapon NAME>")` to `WEAPON_ICON_KEYS` using
your badge letter. `tests/test_debug_spawns.py` pins that the cheat map
covers every weapon.

**The key and the badge are two different letters.** `FUEL_POD_KEY` is
`K_f`, and `spawn_for_key` checks `WEAPON_ICON_KEYS` first, so a weapon
badged `F` has to take some other key (the time freeze took `K_z`) with a
comment saying why. The badge is what the Help screen and the HUD print;
the key is only the cheat.

## Step 12 - Tests (this is where the work actually is)

The suite is white-box and deliberately annoying about coherence -
expect to update these *existing* files, which is the point (each one is
a pin that fails until every table agrees):

- `tests/test_weapon_registry.py`: `EXPECTED_CATALOGUE`,
  `EXPECTED_BADGES`, and the firing-gate tables. Read its docstring; it
  is the map of every table that must grow together.
- `tests/test_weapon_hotkeys.py`, `tests/test_weapon_arsenal.py`,
  `tests/test_debug_spawns.py`, `tests/test_hud.py` - slot order and
  letter claims (`test_debug_spawns.py` and the HUD icon-row tests derive
  from `WEAPON_TYPES` and need no edits; the hotkey reservation test does).
- `tests/conftest.py::WORLD_LISTS` - see step 6; it is a fixture list, so
  forgetting it produces cross-test contamination, not a clean failure.
- New files mirroring your sources (tests/README.md has the mapping):
  `tests/test_<weapon>_weapon.py`, `tests/test_<entity>.py`,
  `tests/test_game_state_<subsystem>.py` (call passes directly with
  `state._field`).
- `tests/test_pass_contract.py` and `tests/test_kernel_seams.py` need no
  edits - they will simply fail if you broke the contract (and a weapon with
  no pass adds nothing to either, which is fine).
- The "seven/eight weapons" prose in OTHER test docstrings is not audited by
  anything. Grep for it anyway (`grep -rniI 'seven' tests/`); a stale count in
  a docstring is how the next person learns the wrong number.

Conventions: hermetic (SDL dummy drivers come from conftest), frames are
the unit of time, `game_state_factory` / `stub_random` /
`weapon_setup.equip(state, name, power)` for setup, `FakeApp.played`
counts sound plays ("exactly once" is testable), no global random seeding.

## Gotchas that will bite you

- **Silent string fallbacks**: `weapon_class()` and `arsenal.acquire()`
  degrade gracefully on unknown names - a typo'd `NAME`/`POWERUP_TYPES`
  pair yields "collect X, receive Cannon", not a crash. The registry
  test is your only tripwire; do not weaken it.
- **Table order IS the hotkey map.** Append weapons; never insert.
- **Blocked presses** must not spawn, score, or sound. Test all three.
- **One press = one shot** even for salvos; one activation cue even for
  salvos (`_on_weapon_press` runs once per press - keep it that way).
- **Weapon names are sort keys** (issue #9's favorite/least-favorite
  pair). `score._alphabetization_key` folds case AND strips accents, so an
  accented `NAME` (issue #14's "Überraschung!") files under its plain
  letter. Do not "simplify" that to `sorted()`.
- **`field.clear_objects()`** forgetting your list leaks this level's
  hazards into next level.
- **Five rows exactly** in every per-level table (`MAX_WEAPON_POWER`).
- Do not add test-only forwarding seams to `GameState` (rule 5 in
  AGENTS.md; `test_kernel_seams.py` will find them).
- New constants go in `constants/<domain>.py` - never as literals in a
  pass or a weapon method.
- **A mid-reload power-up does not re-arm the reload**: the armed counter
  is what the cast armed it to, and `boost()` neither refunds nor
  extends. Any "cast twice at different powers" test must wait out the
  ARMED value, not the post-boost table row (this bit the tesla tests).
- **A blocked-press test that re-creates the in-play list per press**
  silently measures nothing (each `on_press` appends to a fresh throwaway
  list). Keep ONE list across the press sequence.
- **Count frames, divide once.** `charge += CHARGE_MAX / 1200` per frame left
  a full bar at `99.99999999999854`, so a full-bar press gate was
  unreachable and its test failed for the wrong reason. Any per-frame
  accrual that has to land EXACTLY on a round number is a counter plus one
  division.
- **An effect with two ends lights both of them.** A freeze (like a shield
  window or a well's life) announces itself when it starts AND when it ends, and
  the easiest way to ship only one of the two is to hang the second announcement
  on a branch nobody wrote. Let the entity own one overlay clock and re-arm it at
  each end; let the draw pass read the alpha and never ask which end lit it. Age
  the old flash BEFORE re-arming it, or the two ends visibly differ (a 123/128
  thaw against a 128 activation).
- **Two fields that are one fact move together.** This weapon's bar is DERIVED
  from a frame count, so every door that refills the bar (`on_pickup`, the
  level's `reset_active`) owes that count a reset. A stale count is only
  harmless today because `update` ignores it at a full bar - a fact about the
  reading code, not an invariant in the writing code.
- **State that must outlive the weapon in hand does not live on the weapon.**
  The time freeze's countdown is `entities/time_freeze.py::TimeFreeze` on
  `GameField`, not an attribute of `TimeFreezeWeapon`, because holstered
  weapons stop ticking and switching hands must not thaw the world. If your
  weapon's effect survives a switch, split the two classes before you write
  the meter.
- **A frame-driving test with an EMPTY asteroid field advances the level**,
  and the level sweep calls `clear_objects()`. Use `keep_level_alive` or put a
  real rock in frame.
- The HUD panel-vs-`MIN_WINDOW_HEIGHT` fit is a WEAPON-COUNT property,
  not a HUD code property - see step 10.

## Step 13 - Chase the counts out of the docs

The repo recites its own numbers in prose, and no test audits prose. The
seventh weapon had to correct, in one pass: `AGENTS.md` (the tree's
"11 object lists", the "eleven object lists" rule), `states/game.py` and
`states/field.py` docstrings (same count), `weapons/__init__.py` ("All
six weapons"), `weapons/hotkeys.py` and `states/debug.py` docstrings (the
key/letter lists), `tests/README.md` (the WAV count, the frame-step
numbers, the HUD-fit numbers, and its source->test mapping table - add a
row for each new source file), `README.md` (the user-facing weapon table
and heading), and this very SKILL.md. The eighth weapon added: the two
`assets/*/README.md` pages, `sound.py`'s cue counts, `docs/weapon_switching.md`
(the hotkey table and the speech-clip count), `docs/help_screen.md` (its
headroom prediction), and the test docstrings. Grep for `six`, `seven`,
`eleven`, `11`, and the old WAV count; the hits are your checklist.

Docs that PREDICTED the change are worth reading before you start - they
save you a discovery. `docs/help_screen.md` gave the overflowing row's exact
pixel deficit before the row existed.

## Verify

```bash
python -m pytest tests -q            # everything, including the guards
python -m pytest tests/test_weapon_registry.py tests/test_pass_contract.py \
    tests/test_kernel_seams.py tests/test_constants.py -q   # the coherence pins
python -m superasteroids --debug     # press 7, hit H to spawn your icon
```

Everything green, plus one seeded multi-frame `update()` comparison if
you moved existing behaviour - then hand it over for review.
