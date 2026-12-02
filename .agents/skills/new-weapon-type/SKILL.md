---
name: new-weapon-type
description: Checklist for adding a new (seventh+) weapon type to SuperAsteroids - the cannon/laser/shield/mines/wells/missiles system. Use when adding a weapon, its power-level tables, entity, collision pass, powerup icon, HUD slot, hotkey, sound cue, and the tests that pin every table together.
---

# Adding a new weapon type

This repo currently ships six weapons (Cannon, Laser, Shield, Shrapnel
mines, Gravity wells, Homing missiles). Every one of them is stitched into
the same ~12 touchpoints. The codebase anticipates a seventh (slot 7 /
hotkey "7" is reserved, the HUD panel sizes itself from the weapon count,
the registry test's docstring literally says "a seventh weapon has to show
up here too"), so follow the grooves that already exist rather than
inventing new ones.

Study one existing weapon end-to-end before writing anything. Good
models by kind:

| If the new weapon is... | Steal patterns from |
| --- | --- |
| a projectile spawner with a cap | `superasteroids/weapons/cannon.py` |
| a held, draining effect drawn by the weapon itself | `weapons/laser.py`, `weapons/shield.py` (both `ChargedWeapon`) |
| a placed object with its own entity + pass | `weapons/mine.py` + `entities/mine.py` + `states/passes/mines.py` |
| a field-altering object | `weapons/gravity_well.py` + `entities/gravity_well.py` + `states/passes/gravity_wells.py` |
| a smart projectile with reload + own movement | `weapons/missiles.py` + `entities/missile.py` + `states/passes/missiles.py` |

## Step 0 - Write the rules down first

Before touching code, decide (and put in the design write-up, `docs/`,
following `docs/homing_missiles.md` as a template):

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
  own-missile kills are not.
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
- Badge letters C/L/S/M/G/H are claimed; pick a free one (and see step
  7's debug key).

Nothing else needed for drops to work: the powerup spawner, collection,
UFO payouts and debug cheats all read `POWERUP_TYPES`.

## Step 3 - The entity (only if the weapon spawns world objects)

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

Hotkeys: **do nothing.** `weapons/hotkeys.py` already reserves keys 7-9
(main row + numpad twin); slot 6 (the 7th) is key "7" automatically.
Verify with `tests/test_weapon_hotkeys.py`.

## Step 6 - World lists (`states/field.py`)

If the weapon spawns a new kind of object, give it a list:

- New attribute in `GameField.__init__` (with a comment on why it needs
  its own list, as `missiles` and `wells` have).
- Add it to `clear_objects()` - one line, and the field's docstring
  explicitly says this is "the only line it has to grow by" per new list.
- Add a `_WorldView` descriptor on `GameState` (`_drones =
  _WorldView("drones")`) so the kernel and the white-box tests read one
  world.
- If other systems must ask "is one of mine in flight near X?", extend
  `all_projectiles` or add a fresh read-only view rather than reaching
  into lists.

## Step 7 - Kernel wiring (`states/game.py`)

Three small branches, all in existing methods:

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

New module, one per subsystem. The contract (`passes/__init__.py`,
enforced by `tests/test_pass_contract.py` reading the AST) is strict:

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
  docstring. Only the kernel may import a pass.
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
- New continuous loops go through `set_active_loops()` in
  `GameState._sync_sound_loops`, not `play()`.

## Step 10 - HUD

Usually **zero code**: `hud.py::_weapon_slots` builds one row per arsenal
slot from `arsenal.names`, colours come from `LABEL_COLOR`, charge bars
from `CHARGED`/`weapon_is_charged`, panel height derives from the row
count. Just run `tests/test_hud.py` and confirm the new row behaves.

## Step 11 - Debug cheat (`states/debug.py`)

Add `(pygame.K_<letter>, "<Weapon NAME>")` to `WEAPON_ICON_KEYS` using
your badge letter. `tests/test_debug_spawns.py` pins that the cheat map
covers every weapon.

## Step 12 - Tests (this is where the work actually is)

The suite is white-box and deliberately annoying about coherence -
expect to update these *existing* files, which is the point (each one is
a pin that fails until every table agrees):

- `tests/test_weapon_registry.py`: `EXPECTED_CATALOGUE`,
  `EXPECTED_BADGES`, and the firing-gate tables. Read its docstring; it
  is the map of every table that must grow together.
- `tests/test_weapon_hotkeys.py`, `tests/test_weapon_arsenal.py`,
  `tests/test_debug_spawns.py`, `tests/test_hud.py` - slot order and
  letter claims.
- New files mirroring your sources (tests/README.md has the mapping):
  `tests/test_<weapon>_weapon.py`, `tests/test_<entity>.py`,
  `tests/test_game_state_<subsystem>.py` (call passes directly with
  `state._field`).
- `tests/test_pass_contract.py` and `tests/test_kernel_seams.py` need no
  edits - they will simply fail if you broke the contract.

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
- **`field.clear_objects()`** forgetting your list leaks this level's
  hazards into next level.
- **Five rows exactly** in every per-level table (`MAX_WEAPON_POWER`).
- Do not add test-only forwarding seams to `GameState` (rule 5 in
  AGENTS.md; `test_kernel_seams.py` will find them).
- New constants go in `constants/<domain>.py` - never as literals in a
  pass or a weapon method.

## Verify

```bash
python -m pytest tests -q            # everything, including the guards
python -m pytest tests/test_weapon_registry.py tests/test_pass_contract.py \
    tests/test_kernel_seams.py tests/test_constants.py -q   # the coherence pins
python -m superasteroids --debug     # press 7, hit H to spawn your icon
```

Everything green, plus one seeded multi-frame `update()` comparison if
you moved existing behaviour - then hand it over for review.
