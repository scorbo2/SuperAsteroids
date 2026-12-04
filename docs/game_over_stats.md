# The Game Over run report (issue #9)

Before issue #9, dying drew three things: a red `GAME OVER`, a green line about
how you died, and the R/ESC hints. Issue #9 keeps all three and puts the run's
numbers between them.

The spec never described this screen's stats, so the issue is the spec for this
feature, and it shipped in two PRs: the tallies first (`score.py`,
`states/field.py`), then the screen (`states/game_over.py`). The split is why
some of the links below point at code that the screen only *reads*.

## What the screen shows, and who owns the number

Eight lines, in the issue's order. The screen computes nothing:
`build_game_over_report(field, game_time_frames)` reads the finished world, and
`report_stat_lines(report)` turns the values into sentences.

| Line on screen | Owner of the number | Notes |
| --- | --- | --- |
| `Game time:` | `GameState._game_time_frames` | ACTIVE play time only, converted at `FPS` in the builder; printed by `hud.format_game_time` |
| `Shots fired:` | `ScoreTracker.shots_fired` | successful activations, all weapon types pooled |
| `Hit rate:` | `ScoreTracker.hit_rate_text()` | arrives pre-rounded to one decimal, like `HudData` |
| `Favorite weapon:` | `ScoreTracker.weapon_preferences().favorite` | most shots fired, ties alphabetical |
| `Least favorite weapon:` | `ScoreTracker.weapon_preferences().least_favorite` | least shots fired among weapons that fired AT ALL |
| `Asteroids hit:` | `ScoreTracker.hits` | renamed for clarity; the HUD still says `Hits:` |
| `UFOs destroyed:` | `GameField.ufo_kills` | player kills only, see below |
| `Nickname:` | `ScoreTracker.nickname` | reused verbatim from the HUD |

Two of these are worth calling out because they were free:

- **"Asteroids hit" IS `score.hits`.** The tracker already counted asteroid
  splits *and* destructions caused by player weapons only, and already ignored
  powerup-vs-rock and saucer-vs-rock contacts. Only the label changed.
- **The nickname is not re-rolled for the screen.** Issue #9 says "pick randomly
  from the set for the player's hit rate", which would let the Game Over screen
  contradict the nickname the HUD printed all run. `score.nickname` already
  re-rolls exactly once per tier crossing, so the screen prints it verbatim.

## Lifetime

Every number belongs to the RUN: it survives a level advance (the `GameField`
and its `ScoreTracker` are never rebuilt by `_advance_level`) and resets because
`app.to_game()` builds a brand-new `GameState`. No stat has a reset function;
there is nothing to forget to call.

**A saucer only counts when the player kills it.** `ufo_kills` is incremented
inside `GameField.destroy_ufo`, after the list removal succeeds - so several
weapons reaching the same saucer in one frame counts once. The level-end sweep
(`clear_objects`) blanks `ufos` without going through the verb, which is how
"saucers removed at the end of a level do not count" is true by structure rather
than by a flag every caller must pass. A gravity well's crush counts too: it is
the one destruction path that calls `destroy_ufo` directly instead of
`damage_ufo`, but it is still a player weapon doing the killing.

## Weapon names and ties

`_alphabetization_key` in `score.py` resolves the issue's tie rules. It folds
case AND strips accents, because weapon names are prose and issue #14's
"Überraschung!" is already on order - a raw comparison (or a bare
`casefold()`) sorts `ü` behind every ASCII letter, which would file that weapon
after "Zephyr" on nothing but a code point.

The remaining tie rules, all owned by `weapon_preferences()` and none by the
screen: a weapon that never fired is not "least favorite"; no shots at all means
both answers are `NO_WEAPON` (`"N/A"`); and when one weapon is both the favorite
and the least-fired, the least favorite is `N/A` rather than the same name twice.

## The hand-off

`app.to_game_over()` asks the mode it is replacing for its report *before* it
swaps the state out:

```python
report = self._state.run_report()      # GameModeState default: None
self._state = GameOverState(self, special_message, report)
```

This is the same courtesy `to_pause()` already asks of `on_pause()`, and it is
the only moment the numbers still exist - `to_game()` afterwards builds a whole
new world. The hook lives on `GameModeState` and defaults to `None`, so Title
and Pause answer honestly and no `isinstance` check appears in the app. The
clock is why the report is built by the MODE rather than the field:
`GameField` deliberately does not own the run clock (`build_hud_data` is handed
it the same way for the same reason).

## Layout: why the block is measured

The old screen parked the heading at `height // 2 - 60` and the hints at
`height // 2 + 40`. Fine for three lines. Eleven lines at those offsets overlap
each other.

`_lines()` now builds the whole screen as one `(text, size, color)` stack and
hands it to `draw_centered_lines`, which centers whatever it is given - so the
block stays balanced on any window and the magic offsets are gone. The window
floor is the harder problem: `MIN_WINDOW_HEIGHT` is 300 px and a 48 px heading
plus ten 22 px lines does not fit in 300 px at any legible size. Unlike the HUD,
this screen cannot hide itself when the window is small.

So the **stat lines alone** shrink, from `GAME_OVER_STAT_FONT_SIZE` (18, what
you see at 800x600) down to `GAME_OVER_STAT_MIN_FONT_SIZE` (10) - the heading,
the death message and the hints never change size, so the lines issue #9 added
are the ones that pay for a squeezed window. Both axes are checked: at 400 px
wide, "Least favorite weapon: Shrapnel mines" is the line that decides it.

The measuring uses `font_manager.line_height` / `block_height` and
`get_font(size).size(text)` - the drawer's own metric, so the fit check cannot
disagree with what the draw call then produces. `hud_panel_height` exists for
the identical reason.

## Gotchas

- **`GameOverState.report` may be `None`.** A mode with no run answers `None`,
  and the screen draws the pre-issue layout (heading, message, hints). Dead in
  normal play; pinned in `test_game_over.py` so it stays a real branch.
- **Below the floor, the block just overflows.** 320x240 is not a window the
  resize clamp allows; the shrink stops at the floor rather than rendering
  unreadable text.
- **Do not re-roll the nickname at death**, and do not re-derive the hit rate
  from the shot and hit counts on the screen: both would drift from the HUD.
- **`format_game_time` is shared with the HUD.** A second `m:ss` formatter is
  how two screens end up disagreeing about the same run.
- **Never count a kill outside `destroy_ufo`.** A pass that increments a tally
  itself is how a saucer killed by two weapons in one frame gets paid twice.

## Where the pins live

- `tests/test_game_over.py` - the report's content (labels, order, `N/A`s,
  shared clock), the world reads, the layout fit at `MIN_WINDOW_WIDTH` /
  `MIN_WINDOW_HEIGHT`, the floor, which lines shrink, and measured-vs-painted
  agreement.
- `tests/test_app.py` - the hand-off: the dying `GameState`'s numbers reach the
  `GameOverState`, a mode with no run reports `None`, and a restart starts
  clean.
- `tests/test_score.py` - the tally and every tie-break rule, each mutation-
  checked.
- `tests/test_game_state_ufos.py` / `_gravity_wells.py` / `_core.py` - counted
  once per kill, the crush counts, the level sweep does not, and the tally
  survives a level advance.
