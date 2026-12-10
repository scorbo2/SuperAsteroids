# Test suite

Hermetic pytest suite for SuperAsteroids. No window opens, no speaker makes a
sound, no test sleeps, and the whole thing runs in about three seconds.

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt      # pulls in requirements.txt too
python -m pytest tests -q                # the whole suite
python -m pytest -m "not integration" -q # skip the subprocess boot checks
python -m pytest tests/test_laser_weapon.py -k seam -q
python -m pytest --cov=superasteroids --cov-report=term-missing
```

`pytest.ini` pins `testpaths = tests`, puts the project root on `pythonpath`
(the package is deliberately not installable yet), and enables
`--strict-markers`. The only custom marker is `integration`.

`python -m unittest discover -s tests` still passes, but it is not a way to run
this suite: `unittest` only collects `TestCase` subclasses, so it silently runs
the 89 legacy tests and ignores every pytest-style file - and it does not force
the dummy SDL drivers.

## The hermetic contract

`tests/conftest.py` sets, **at import time and by assignment (not
`setdefault`)**, before anything imports pygame:

```python
os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
```

Assignment rather than `setdefault` is the point: a developer who exports a real
driver into their shell does not want the suite quietly painting on their
desktop. If you ever need to see the game while debugging a draw test, run the
game itself (`python -m superasteroids --debug`), not the test.

Consequences worth knowing:

* `pygame.display.set_mode()` works and returns a real surface, so draw tests
  paint into real surfaces and assert on pixels. Only `tests/test_app.py` stubs
  `set_mode`/`flip`, because there the question is *which* mode the app asked
  for, not what it looked like.
* `pygame.mixer.init()` succeeds against the dummy driver, so `SoundManager`
  really loads the 39 shipped WAVs (27 effects in `assets/sfx/`, 12 spoken cues
  in `assets/speech/`: eight weapon names, `STOP`, three fuel warnings). Tests
  that care about *decisions* use `fakes.FakeSound`, which records a list of
  names (`played`, not `played_set`: how **many** times one event made noise is
  load-bearing here).
* Full-screen requests fail under the dummy driver. `tests/test_app.py` pins the
  fallback (warn on stderr, stay windowed) instead of skipping it.
* Nothing reads the wall clock or `time.monotonic()` in a test. Frame counts are
  the unit of time; `--test` mode's 250 ms deadline is only exercised in the
  subprocess boot check.
* Randomness: use the `stub_random` fixture (patches a named module's `random`)
  or the `game_state_factory`'s `drop_roll=` argument. Never seed global random.

## Layout

Each test file mirrors one source module (or one cross-cutting rule), so
"what covers this file?" is answerable by name alone.

| Source                                        | Tests |
| --------------------------------------------- | ----- |
| `position_utils.py`                           | `test_position_utils.py` |
| `constants/`                                  | `test_constants.py` |
| `cli.py`                                      | `test_cli.py` |
| `app.py`                                      | `test_app.py` |
| `hud.py` (drawing + `build_hud_data`)         | `test_hud.py`, plus `test_game_state_core.py`'s `TestHudData` for the data builder |
| `score.py`                                    | `test_score.py` |
| `sound.py` + `assets/sfx/` + `assets/speech/` | `test_sound_manager.py`, `test_assets.py` |
| `entities/asteroid.py`                        | `test_asteroid.py` |
| `entities/player.py`                          | `test_player_craft.py` |
| `entities/ufo.py`                             | `test_ufo.py` |
| `entities/projectile.py`                      | `test_projectile.py` |
| `entities/mine.py`                            | `test_mine.py` |
| `entities/gravity_well.py`                    | `test_gravity_well.py` |
| `entities/tesla_arc.py`                       | `test_tesla_arc.py` |
| `entities/missile.py` (+ its targeting pass)  | `test_homing_missiles.py` |
| `entities/time_freeze.py` (the world's stopwatch) | `test_time_freeze.py`, plus `test_game_state_time_freeze.py` for the frame order and `test_homing_missiles.py` for the frozen lead point |
| `entities/powerup.py`, `entities/fuel_pod.py` | `test_powerup.py`, `test_fuel_pod.py` |
| `weapons/` (base, factory, per-weapon tables) | `test_weapon_base.py`, `test_weapon_registry.py`, `test_cannon_weapon.py`, `test_laser_weapon.py`, `test_shield_mine_well_weapons.py`, `test_time_freeze_weapon.py` |
| `weapons/arsenal.py`, `weapons/catalogue.py` (issue #2) | `test_weapon_arsenal.py` |
| `weapons/hotkeys.py` (slot hotkeys, TAB cycle key) | `test_weapon_hotkeys.py` |
| `states/debug.py` (`--debug` cheat spawns)   | `test_debug_spawns.py` (the gates are in `test_game_state_core.py`) |
| `states/game.py`                              | `test_game_state_core.py` plus one file per subsystem: `_weapons`, `_projectiles`, `_laser_shield`, `_mines`, `_gravity_wells`, `_ufos`, `_drops`, `_time_freeze`, `_craft_fate` |
| `states/field.py` (the world + its verbs)     | no file of its own yet: every verb is covered through those same `test_game_state_*` files, called on `state._field` |
| `states/game_over.py` (the run report + layout) | `test_game_over.py`; the mode hand-off (`run_report` -> `to_game_over`) is in `test_app.py` |
| `states/help_screen.py` (issue #10's tour + block fit) | `test_help_screen.py`; the two mode changes (title -> help on `H`, help -> title on ESC) are in `test_app.py` |
| `states/passes/gravity_wells.py`              | no file of its own yet: both passes are driven directly by `test_game_state_gravity_wells.py` (and two rules in `test_homing_missiles.py`) |
| `states/passes/mines.py`                      | no file of its own yet: both passes are driven directly by `test_game_state_mines.py` (and two rules in `test_homing_missiles.py`, one in `test_game_state_ufos.py`) |
| `states/passes/player_weapons.py`             | no file of its own yet: the three sub-passes are driven directly by `test_game_state_projectiles.py` and `test_game_state_laser_shield.py` (plus one missile shoot-down rule in each from `test_homing_missiles.py`) |
| `states/passes/missiles.py`                   | no file of its own yet: both passes are driven directly by `test_homing_missiles.py` (and one saucer rule in `test_game_state_ufos.py`) |
| `states/passes/enemy_fire.py`                 | no file of its own yet: `resolve_hostile_shots` is driven directly by `test_game_state_ufos.py` (and one missile shoot-down in `test_homing_missiles.py`) |
| `states/passes/drops.py`                      | no file of its own yet: the three passes are driven by `test_game_state_drops.py`, by `test_game_state_ufos.py` for the thefts, and by one collection rule each in `test_game_state_core.py` and `test_homing_missiles.py`. One more way a drop leaves play - eaten by a crush core - lives in `gravity_wells.py` and is asserted in `test_game_state_gravity_wells.py` (issue #12, and see `docs/powerups_in_gravity_wells.md`) |
| `states/passes/craft_fate.py`                 | `test_game_state_craft_fate.py` (the rock half, and the ring standing down) plus `test_game_state_ufos.py`'s body-slam class for the saucer half |
| `states/passes/tesla.py`                      | `test_game_state_tesla.py` |
| `states/passes/` (the pass contract)          | `test_pass_contract.py` - architecture guard: pass signatures, kernel isolation, who may call a pass, and that every pass is wired into the frame order |
| `states/game.py`'s verb seams (there are none) | `test_kernel_seams.py` - architecture guard: an empty registry, and four checks that keep it empty |
| `tests/architecture.py` (guard plumbing)      | no tests of its own: the two guards above are its only callers, and a bug in it shows up as a guard that stops finding things |
| `effects/`                                    | `test_effects.py` |
| boot as a process                             | `test_smoke_boot.py` (`integration`) |

`states/game.py` is still the largest module, so it is split by subsystem rather
than by line count. Everything in those files goes through the same
`game_state_factory` fixture, which builds a real `GameState` with `pygame.init`
costs avoided, an empty-or-seeded field, and a clock that only moves when a test
calls `state.update()`.

The world itself lives in `states/field.py` (`GameField`): the twelve object
lists, the craft, its arsenal, its score and saucer tally, the seven verbs
every collision pass shares (asteroid impacts, saucer damage and destruction,
missile shoot-downs, mine detonations, drop destruction, the saucer payout), the
world's stopwatch (`freeze_time` / `cancel_time_freeze`, issue #13) and the
level sweep.
`GameState` still owns the frame order, the level flow, the input and the HUD.
Two input-side slices have also left the file: the `--debug` cheat spawns
(`states/debug.py`, tested by `test_debug_spawns.py`) and the slot hotkey table
(`weapons/hotkeys.py`, tested by `test_weapon_hotkeys.py`). Eight pass modules
have followed, all of them named in `update()` in the order the spec
declares: `passes/player_weapons.py` (frame step 4's three sub-passes,
`resolve_projectile_hits`, `resolve_laser_hits`, `resolve_shield_hits`),
`passes/tesla.py` (`resolve_arcs` at 5 - the instant-strike shape: the bolt
damages on the frame it lands, never by contact),
`passes/missiles.py` (`reacquire_lost_locks` on the movement step, then
`resolve_hits` at 6), `passes/mines.py`
(`resolve_interactions` at 7, and `resolve_burst_hits` at 9 - the shots a
detonation throws, not the shots the player fired), `passes/gravity_wells.py`
(`apply_pull` at 2, `resolve_contacts` at 8), `passes/enemy_fire.py`
(`resolve_hostile_shots`, step 10), `passes/craft_fate.py`
(`resolve_craft_deaths`, step 11 - the hull's two remaining fatal contacts,
deliberately last) and `passes/drops.py` (`collect_drops`,
`resolve_asteroid_hits`, `steal_drops` for steps 12-14 - grouped by the object
they retire rather than by the weapon that fires).

A pass is now just a function of the field and the screen size that answers
with a verdict - `False` means "the craft died, stop the frame". Passes take
the field and never the game state, so a pass cannot reach past the kernel
into the phase machine - and
`test_pass_contract.py` enforces that rather than trusting the next reader to
enjoy the prose. `test_kernel_seams.py` guards the other half of the same
boundary from the kernel's side, and it has nothing to guard: the one-line verb
seams that used to forward `state._destroy_ufo` and friends to the field are
all deleted, and the registry in that file is an empty dict whose job is to stay
one.

For tests this is mostly invisible: `state._asteroids` and friends are
read/write views onto `state._field.asteroids` (so `WORLD_LISTS`, appends and
`state._mines = [...]` all still behave exactly as they always did). The verbs,
though, are called by their real name now: `state._field.destroy_ufo(...)`,
`state._field.apply_asteroid_impact(...)`, `state._field.drops`. That is not
busywork - the seam names were the only thing keeping a duplicated signature
alive, and a test that reads the field's name reads the rule that owns it. The
last of them went with `_detonate_mine`'s successors:
`state._apply_asteroid_impact`, `state._powerup_drop_chance`,
`state._damage_ufo`, `state._destroy_ufo`, `state._destroy_drop` and the
`state._drops` property. If a forwarding method
creeps back into `GameState`, `test_kernel_seams.py` fails until it is either
deleted or named in the registry with a reason and a test that calls it.

## Shared helpers

* `tests/conftest.py` — fixtures only. The important ones:
  * `pygame_headless` (autouse) — asserts the dummy drivers are live.
  * `game_state_factory(phase=..., drop_roll=..., clear_field=...)` — a
    `GameState` with the level-start intro skipped or kept, and the powerup drop
    roll pinned (`1.0` = never drops, `0.0` = always drops).
  * `keep_level_alive` — the field must never be observed empty, or
    `_advance_level()` fires and refills `_asteroids`.
  * `no_saucer_payout` — mutes the guaranteed 1-3 drop burst a killed saucer
    pays out (issue #3). Use it on any test that is not about the payout and
    asserts on `_powerups`, `_fuel_pods` or an exact `sound.played` list. It
    patches `state._field.spawn_ufo_rewards` — the payout is a world event, so
    the seam is on the field, not on the game state.
  * `fake_app`, `fake_asteroid`, `fake_ufo`, `fake_drop`, `fake_craft`,
    `surface` (800x600), `stub_random`, `real_missile`.
* `tests/architecture.py` — the plumbing the two architecture guards share:
  the repo paths, `tree_of(path)`/`module_tree(module)` (parse from disk, never
  from a cached import), `class_def`/`method_def` for finding a class or a
  method in a tree, and `dotted_name(path)`. It holds NO rules: a rule in a
  helper is only enforced by whichever test passed the right arguments, which is
  the arrangement the guards exist to replace. Add a structural question here
  when a second guard would otherwise parse the same file to ask it.
* `tests/weapon_setup.py` — `equip(state, weapon_name, power_level=1)` puts a
  weapon in the game state's arsenal, at the power the test wants, in hand, and
  hands back the weapon object so the test can keep poking its charge. White-box
  tests used to write `state._weapon = make_weapon(...)`; with an arsenal the
  honest route is the arsenal's own API, and this is that route spelled once. It
  is idempotent on purpose: arming a weapon the arsenal already owns never hands
  a test an accidental extra power level (that is what `acquire`, the icon
  pickup, is for - tests about the pickup call it directly).
* `tests/hud_setup.py` — `hud_data(state)` builds the frame's `HudData` the way
  `draw()` does: the world off `state._field`, plus the two values that are not
  the world (`app.sound_on`, the mode's play clock). Nine HUD assertions across
  two files read better with that spelled once.
* `tests/fakes.py` — the doubles. `FakeApp` records transitions instead of
  performing them; `FakeUfo` carries a real `apply_push` (mirroring the cap in
  `UFO.apply_push`) so the gravity-well pull branch is genuinely exercised rather
  than silently `AttributeError`-swallowed, and a real `hit(armor)` (mirroring
  `UFO.hit`) so the armor arithmetic in the hit passes is exercised too. Build an
  armored one with `fake_ufo(x, y, armor=3)`.
* `tests/pixel_check.py` — `colors_on`, `has_color`, `painted_span`. Pass a small
  surface (120x120) centred on the object, not an 800x600 window, or these
  O(w*h) `get_at` loops get slow. No numpy on purpose.

## House rules

* **White-box is fine here.** Tests call a collision pass directly with
  `state._field`, and read or replace `state._asteroids`, `state._craft`,
  `state._arsenal` and friends. The frame order *is* the specification (which
  pass runs first decides who survives), and a black-box test could not express
  "the mine contact pass runs before the proximity pass". What tests do NOT get
  any more are kernel forwarding seams: there is no `state._damage_ufo(...)`,
  only `state._field.damage_ufo(...)` - the verb is where the rule lives, and
  `test_kernel_seams.py` keeps it that way.
* **Pin real behaviour, not the prose.** `docs/SuperAsteroids2.md` is the
  original brief and the code has moved past it in places. Where they disagree,
  the test asserts what the code does and the comment says the spec disagrees.
  The list below is that set. None of them is claimed to be a bug; they are
  reported, not silently "fixed" by a test.
* **Assertion style.** Bare `assert` with a message for the non-obvious case.
  Test names read as sentences because the suite is `pytest`, not `unittest`.
* **Copy the fixture, don't re-derive the constants.** Tables (`LASER_LENGTHS`,
  `MINE_LEVEL_SPECS`, ...) are asserted once, in the file that owns them, and
  otherwise referenced by name.

## Where the code and the original spec disagree

**The code is the source of truth.** `docs/SuperAsteroids2.md` is the original
brief; the weapons were powered up and the saucer redesigned long afterwards, by
hand, in `constants/`. Nothing on this list is a bug to revert - and the code
comments now describe the implementation instead of reciting the spec, so a
stale docstring is no longer a thing to trip over. If you need a gameplay
number, read `constants/`, never `docs/`.

1. **Cannon shots have a hitbox 8x their sprite.** `CannonProjectile.octo_size`
   is `size * 8` and is what `hits_circle` passes to `wrapped_circle_hits_box`
   as each half-extent, so a 2x2 yellow block reaches 17 px out from its centre
   (and a 40 px rock is destroyed from 56 px away, centre to centre).
   Deliberate current balance, documented on the property; pinned in
   `test_projectile.py` so it cannot creep or be "restored" silently. The name
   is a fossil from an octagon experiment that no longer exists.
2. **Asteroids stop splitting at 20 px** (`ASTEROID_MIN_RADIUS_FOR_SPLIT`), not
   the spec's 15. A 40 px rock therefore takes 40 → 26.67 → 17.78 → destroyed:
   three hits, not four.
3. **The saucer is a 60x18 silver disc with a cyan dome and six rim lights, and
   a 60 px collision circle** (`UFO_RADIUS`), versus the spec's small red oval
   with a 30 px circle. The hit zone extends a full disc width past the painted
   top and bottom.
4. **Five power levels, not three** (`MAX_WEAPON_POWER`), and the level 4-5 rows
   are where the big jumps live: unlimited cannon salvos, 100 px shields,
   two-rocket missile salvos, unlimited mines and wells.
5. **`SHIELD_RADII` is `(35, 35, 40, 50, 100)`** - level 5 triples the level-4
   growth in one step, draws 10 px thick, and turns orange.
6. **Mine and gravity-well caps differ** despite the docs treating them alike:
   mines `(1, 3, 5, None, None)`, wells `(1, 2, 3, None, None)`. And the missile
   weapon has **no in-flight cap at all** - it gates on a reload countdown
   `(90, 30, 30, 15, 15)` instead.
7. **Gravity wells have no strength ramp.** The enhancement doc describes a
   build-up; the code pulls at full strength from the first frame.
8. **A 0.0% hit rate lands in the "-1 / New recruit" slot** in `ScoreTracker`
   even with a hundred shots fired, so the bottom nickname tier starts at 0.1%.
9. **`shortest_delta`'s band is `(-extent/2, +extent/2]`**: an exact half-axis
   tie resolves to the positive side.
10. **The well's field is drawn translucent** (fill alpha 20, rim 70), so a
    pixel probe on black reads `(20, 0, 20)`, not `MAGENTA`.
11. **A fuel pod's collision radius (12) exceeds its drawn half-width (10)** -
    pods are collected slightly before they look touched.
12. **One weapon at a time is over** (issue #2). The spec has the craft holding
    a single weapon, with "player picks up powerup of a different type: current
    weapon is replaced at power 1" - i.e. an accidental pickup could cost you a
    level-5 cannon. The code gives the craft an **arsenal** (`weapons/arsenal.py`):
    one permanent slot per weapon type in `WEAPON_TYPES` order, one weapon in
    hand, number keys (and numpad) `1`-`8` switching hands, `9` reserved. An
    icon boosts its own slot in place or fills it at power 1, and either way goes
    into hand; nothing is ever removed or downgraded. Power-5 perks (own-mine
    immunity, own-well immunity, own-missile pass-through, the passive fuel
    trickle) still read the weapon **in hand**, not "any slot at level 5".
    A weapon that goes out of hand is holstered: effect ends, charge kept, and it
    recharges while holstered - and the missile weapon's launch reload keeps
    counting while set down (its cadence is a launcher cooldown, not a
    key-holding state). See `docs/weapon_switching.md`. Pinned in
    `test_weapon_arsenal.py` (the model) and the switching section of
    `test_game_state_weapons.py` (hotkeys, per-frame ticks, the level sweep).
13. **The HUD's weapon block is four fixed rows** (issue #6, replacing
    issue #2's one-row-per-slot table). `hud.hud_panel_height(data)` still
    derives the panel height and the spec's "hide the HUD when the window is
    too small" rule still measures that same number - but the weapon block is
    header / weapon-in-hand / reserved charge line / icon row, so the height
    no longer depends on the weapon count AT ALL. The panel is 240 px (260 with
    margins) against a `MIN_WINDOW_HEIGHT` of 480
    (`docs/minimum_window_size.md`). `test_hud.py` pins the
    identical height for three-, seven- and nine-weapon arsenals (the
    successor to the old "grows by one row per slot" pin), the icon-row gap
    and bounds, the acquired/unearned icon colours, and the white frame on
    the icon in hand.
14. **A saucer is not a one-hit nuisance any more** (issue #3). The spec says
    "player weapon of any type collides with UFO: UFO is destroyed"; the code
    gives a saucer `ufo_armor_for_level(level)` armor points (1 at level 1, +1
    every 2 levels, capped at `UFO_MAX_HITS`), scales its drift speed and its
    slug's speed/reach/color by that same birth level, and pays a guaranteed
    `UFO_DROP_COUNT_RANGE` (1-3) powerup icons and/or fuel pods on the kill. A
    power-3+ beam or ring and a missile warhead are the heavy hits (2 points);
    a gravity well's core still ignores armor entirely. Pinned in
    `test_ufo.py` (the saucer's own math) and `test_game_state_ufos.py` (what
    each attack is worth, and the payout).
15. **The fuel gauge is a three-band warning light, fill AND trough** (issue #8,
    the trough added afterwards by hand). The spec's "bright green foreground
    ... on a dark green background" is now the ABOVE-25% band only:
    `hud.fuel_bar_colors()` answers with a (fill, trough) pair per band - green
    on dark green above 25%, yellow on dark yellow from 25% down to 10%
    inclusive, red on dark red below - keyed on the same `FUEL_LOW_FRACTION` /
    `FUEL_CRITICAL_FRACTION` the spoken warnings use, each trough being its own
    fill at 64/255. Two related rules the spec never had: `build_hud_data`
    clamps the gauge to 0..1, and the craft's burn never takes the tank below 0
    (see `docs/fuel_warnings.md` for the latching that goes with the cues).
    Pinned in `test_hud.py` (band edges, the fill/trough pairing, and what
    actually lands on the pixels) and `test_player_craft.py` (the cues and the
    tank floor).
16. **The Help screen draws its pictures with the entities themselves** (issue
    #10). Every row's art is that entity's own `draw()` call, painted once onto
    a scratch surface, cropped by `Surface.get_bounding_rect()` and cached
    (`states/help_screen.py::_paint_glyph`) - so a weapon's icon colour, its
    badge letter, a saucer's rim lights and a fuel pod's 20 px footprint cannot
    drift from the field, because none of them is copied into the screen. The
    pictures are scaled DOWN only (the crop IS the in-game footprint), and the
    one sizing knob is the row font: heading, row pitch, gaps and pictures all
    key off it, which is what lets the block fit any legal window - the
    640x480 minimum takes it at 16 pt of a preferred 20, comfortably off
    `HELP_ROW_MIN_FONT_SIZE` (`docs/minimum_window_size.md`).
    `test_help_screen.py` pins the row table (one row
    per weapon in slot order, then the saucer, then the pod - and no asteroid
    ROW, which is not the same rule as "the word appears nowhere": the Shield's
    description names asteroids because ramming them is the weapon), that
    `WEAPON_HELP_LINES` and `WEAPON_TYPES` cover the same names (the new-weapon
    pin), that each picture carries its entity's own colour, the fit at the
    minimum window, that the minimum does not need the font floor (headroom:
    the next row is noticed in a test rather than in a screenshot), and the
    never-below-the-floor rule. Because `draw()` re-asks
    the whole sizing question every frame, the answers are memoised per window
    size and per `(glyph, row_font_size)`, and `TestCaches` pins the keys: same
    window in, the same `_Block` object out; a smaller window after a bigger one
    gets its own smaller font, not the stale answer; a different row font is a
    different picture surface; and the per-window table stays bounded. Painting
    an entity is also NOT spawning one: `_paint_glyph` hands all three a
    `heading`, which is why `Powerup`/`FuelPod` take an optional one (radians,
    random when omitted, same shape on both because they duck-type one
    interface). That pin is split three ways - `test_help_screen.py` asserts a
    cold repaint leaves the GLOBAL RNG stream untouched, while `test_powerup.py`
    and `test_fuel_pod.py` each hold both halves (explicit heading spends no
    roll; omitted heading still rolls, as every spawner has always done).
17. **The Game Over block is measured before it is drawn** (issue #9). The run
    report is eleven lines tall at the largest, and the window may legally be
    resized down to `MIN_WINDOW_WIDTH`/`MIN_WINDOW_HEIGHT` - a screen the HUD
    can hide from but Game Over cannot. At that minimum the report still fits
    at its preferred size, so the shrink is insurance (a ninth stat line, or a
    floor that moves again) rather than the everyday path, and a test that
    wants a squeezed window asks for one explicitly (`SQUEEZED_WINDOW`) instead
    of pretending the clamp allows it.
    So the stat lines shrink from `GAME_OVER_STAT_FONT_SIZE` toward
    `GAME_OVER_STAT_MIN_FONT_SIZE` until `GameOverState._block_fits` says yes,
    and they measure with `font_manager.line_height`/`block_height` - the
    drawer's OWN row metric - rather than a local copy that could disagree
    (same reasoning as `hud.hud_panel_height`). Only the report shrinks: the
    heading and the hints keep their sizes. `test_game_over.py` pins the fit at
    `MIN_WINDOW_WIDTH`/`MIN_WINDOW_HEIGHT`, that the minimum leaves the stat
    font at its preferred size, the never-below-the-floor rule, the
    which-lines-shrink rule, and that the measured height bounds what actually
    lands on the pixels. The stat CONTENT is pinned separately in
    `report_stat_lines` - labels, order, the shared `hud.format_game_time`
    clock, and the `"N/A"` weapon answers.
18. **The eighth weapon freezes the world instead of shooting** (issue #13).
    The spec has no time-freeze weapon at all, so three rules here are the
    code's own and are worth knowing before you touch it:
    * It is **not a `ChargedWeapon` firing a projectile**: `TimeFreezeWeapon`
      owns the meter and nothing else, and the stopwatch itself is
      `entities/time_freeze.py::TimeFreeze`, a plain entity on `GameField`.
      That split is what lets a freeze outlive the weapon in hand - switching
      away mid-freeze does not thaw the world.
    * `Weapon.COUNTS_AS_SHOT` is `False` for it, so a press is not a shot: no
      `shots_fired` and no entry in `_press_target_list`. Its cue is the press
      itself: `SPEECH_STOP`, played by the kernel's activation-sound hook on
      the frame the press lands (the activation, not the thaw) next to the
      flash, and the tick-tock **loop** (`SFX_TIME_FREEZE_TICK`, started and
      stopped by `_sync_sound_loops`) runs for as long as the world obeys it.
      The freeze has nothing to report and no one-frame flag about it: the
      thaw's flash is armed inside `TimeFreeze.update` and the draw pass reads
      `flash_alpha` without asking which end of the effect lit it.
    * The **cooldown overlaps the freeze**, so power 5 is an 8 s freeze with a
      2 s gap rather than 8 s plus 10 s. The bar is counted in frames and
      divided once per frame; adding `CHARGE_MAX / 1200` repeatedly left it at
      `99.99999999999854` and made the full-bar press gate unreachable.
    Frozen: rocks, powerups, fuel pods, saucers (no drift, no fire, no timer) and
    enemy projectiles - which stay in `_ufo_projectiles` and stay lethal. Not
    frozen: the craft, its projectiles, mines, mine projectiles, wells, arcs,
    missiles (a frozen target collapses a missile's lead point onto the target's
    own position, so it hits what it sees), particles and the spawn clocks.
    Pinned in `test_time_freeze.py` (the stopwatch), `test_time_freeze_weapon.py`
    (the meter) and `test_game_state_time_freeze.py` (what the frame order
    actually does with it); see `docs/time_freeze.md`.

### Comment/docstring corrections already made

Cannon hitbox (`entities/projectile.py`), box-test half-extents
(`position_utils.wrapped_circle_hits_box`), `shortest_delta`'s band
(`position_utils`), saucer size/shape/collision (`entities/ufo.py`,
`constants/ufo.py`, `states/game.py`, `weapons/shield.py`), the single-weapon
assumptions in `states/game.py` and `weapons/*` (issue #2), shield level-5 radius
(`constants/weapons.py`), power cap (`weapons/base.boost`), HUD label palette
(`weapons/base.LABEL_COLOR`), and the 0.0% nickname slot (`score.py`). Each was
verified comment-and-docstring-only by diffing the pre-change AST against the
post-change one with docstrings removed: identical dumps, and 875 tests still
pass without an edit.

## Gotchas for whoever writes the next test

* `GameState._asteroids` is **rebound**, not mutated, by the impact passes. To
  assert on the objects you created, hand the state a copy
  (`state._asteroids = list(both)`) or read the state's list afterwards.
* An empty `_asteroids` at the end of a frame **advances the level** and refills
  the field. Use `keep_level_alive`.
* A cheat flag has to be on `fake_app` **before** `game_state_factory()` is
  called: `--cheat` and `--no-fuel` are read once, by `GameState.__init__`, and
  `FakeApp`'s copies of them default to `False` (unlike `debug_mode`, which is
  `True` because most hotkey tests want the gate open). A state built first and
  flagged second is an ordinary run wearing a cheat's name.
* A craft's fuel rate is its **own attribute**
  (`craft.fuel_consumption_per_frame`, issue #20), so patching
  `player_module.FUEL_CONSUMPTION_PER_FRAME` no longer makes an existing craft
  thirstier - it only ever reaches crafts constructed after the patch. Assign the
  attribute on the instance instead.
* At power 3+, the laser, shield and mine passes **destroy rocks outright**
  (`split_calls == 0`) instead of splitting them.
* Killing a saucer **spawns drops and one spawn cue each**
  (`GameField.destroy_ufo` owns the payout), so an exact
  `sound.played == [SFX_UFO_DESTROYED]` assertion needs
  the `no_saucer_payout` fixture - unless the test is about the payout, in which
  case `payout_count(n)` and `icons_only` in `test_game_state_ufos.py` make the
  dice deterministic.
* A saucer's armor/speed are **fixed at spawn**: `UFO(..., level=n)` never
  re-reads `GameState.level`. A test that wants "two points left" should set
  `saucer.armor` (or `_saucer(..., armor=2)`), not hunt for the right level.
* A saucer or rock sitting within the well's 60 px radius is **eaten** by the
  crush pass before the collapse-eviction kick can apply. Move targets outward
  when testing eviction.
* `_collapse_gravity_well`'s eviction kick applies even to a power-5 caster who
  is otherwise immune to their own well.
* Bounces are clamped to `PLAYER_MAX_SPEED`, and the bounce direction is
  `shortest_delta(craft - obstacle)`.
* `wrap_around` keeps a sprite's *centre* inside `[-r, w+r)`, so a wrapped object
  legitimately hangs off-screen.
* `SoundManager._ensure_mixer` only calls `pygame.mixer.init()` when
  `pygame.mixer.get_init()` is falsy — patch **both** when testing the loader.
* **Freeze tests need a rock in frame**, not just `keep_level_alive`: the
  stopwatch is ticked after the spawn clocks, so a frame that empties the field
  also advances the level, and `clear_objects()` cancels the freeze.
* `FakeAsteroid`/`FakeUfo` are stationary and have no `draw()`, so they cannot
  assert "it did not move" on their own - use a real entity when the motion IS
  the assertion.
* Test methods inside a class still need `self`. (`pytest` will happily report
  the resulting failure as a missing attribute on the *test object*.)

## Follow-ups

* `tests/test_homing_missiles.py` predates this suite: it is `unittest`-style and
  carries eight of its own doubles (lines 67-170: `FakeScreen`, `FakeStarfield`,
  `FakeSound`, `FakeApp`, `FakeAsteroid`, `FakeUfo`, `FakePowerup`, `FakeCraft`)
  plus its own pixel helpers. It passes and is not touched. Migrating it means
  deleting those local doubles in favour of `fakes.py` + `pixel_check.py`, then
  folding its `GameStateMissileTest` cases into a `test_game_state_missiles.py`
  so the `states/game.py` mapping above stays complete.
* The title, pause and game-over modes have their **hotkeys** covered
  (`test_app.py::TestModeHotkeys`) but not their **layout**: heading placement,
  the control-instruction lines, and the green special-message line on Game Over
  are only checked by eye. A draw test per mode, painted into a small surface and
  probed with `pixel_check`, would close that.
* `ParticleEffect` in the spec's class list does not exist; the code has
  `Particle`, `ExplosionParticle` and `ThrusterPuff`. If the docs are ever
  regenerated from the code, `test_smoke_boot.py` will fail on that name first —
  which is the intended canary.
