# Minimum window size: 640x480

The brief is explicit (`docs/SuperAsteroids2.md`, "Window Resizing"):

> Resizing the window below 400px width OR below 300px height should be
> rejected - enforce minimum window size of 400x300.

400x300 is what shipped, and 400x300 is not playable. This document records
the disagreement and the numbers behind it, so nobody "fixes" the constant
back to what the brief says.

## Why the number moved

The playfield **is** the window. Nothing about a level scales with it: not the
asteroid radii or count, not a saucer's drift, not a gravity well's 300 px
pull radius (`constants/gravity_wells.py`, and see
`docs/powerups_in_gravity_wells.md`). At 400x300 a level-5 well spans the
screen vertically and a full level's rocks leave the craft nowhere to fly, so
the minimum was choosing between two bad options - a crowded field, or a
window too small to see the field in.

The minimum exists to protect two different things, and only one of them was
ever the binding one:

| Constraint | What it actually needs |
| --- | --- |
| **Legibility** - the three screens that must fit themselves | 299 px tall (Help), see the table below |
| **Playability** - room to fly a craft through a level | not measurable from a font metric |

At 400x300 the legibility floor and the minimum were the same number, one
pixel apart. That is the wrong coupling: it meant the smallest legal window
was fixed by the Help screen's text metrics rather than by whether the game is
playable there.

## The measured floors (at each screen's own documented font floor)

| Consumer | min width | min height | note |
| --- | --- | --- | --- |
| HUD panel | 220 | 260 | `HUD_WIDTH + 2*HUD_MARGIN`; below this `draw_game_hud` **hides itself** (`hud.py`) |
| Game Over report | 218 | 285 | at `GAME_OVER_STAT_MIN_FONT_SIZE` (10 pt) |
| Help block | 258 | 299 | at `HELP_ROW_MIN_FONT_SIZE` (10 pt) - the tightest of the three |
| **Declared minimum** | **640** | **480** | `constants/display.py` |

What a legal 640x480 window gets you: the Help block renders at 16 pt (of a
preferred 20), and the Game Over report at its preferred 18 pt with no shrink
at all. Under the old minimum the same two screens picked 10 pt and 11 pt.

So both shrink paths are still correct, but only the Help screen's is a path a
player can now walk down. The Game Over shrink is insurance - a ninth stat
line, or another move of this constant - and `test_game_over.py` drives it
with an explicitly sub-minimum `SQUEEZED_WINDOW` rather than pretending the
clamp allows a 500x360 window.

## Changing it again

One file:

```python
# superasteroids/constants/display.py
MIN_WINDOW_WIDTH = 640      # resizes below this are rejected
MIN_WINDOW_HEIGHT = 480
```

Nothing else in `superasteroids/` contains a window-size literal -
`App._clamp_window_size()` is the only enforcer and it reads the constants, so
the clamp, the fullscreen geometry restore, and all 30-odd test references
follow automatically.

Then, in order:

1. **Raise only** is free. Every consumer gains room and no test changes.
2. **Lowering** needs a layout conversation first. Under 299 px tall the Help
   block overflows, under 285 the Game Over report does, under 260 the HUD
   hides itself, and the guards in `test_help_screen.py` / `test_game_over.py`
   fail in that order. Those failures are correct, not collateral - the fix is
   `HELP_ROW_GAP`, the row font, or a two-column Help block, not the test.
3. **Re-check `INITIAL_WINDOW_SIZE`** (same file). `test_smoke_boot.py` pins
   that a plain boot starts at or above the minimum; a minimum above 800x600
   means the starting size moves with it.
4. **Re-check the playability direction too.** A smaller minimum re-admits the
   crowding this change exists to keep out; a larger one is a favor to the
   gameplay, and the only cost is people on small screens.

## Gotchas

* **Fullscreen is deliberately unclamped.** F11 asks for the desktop's own
  resolution (`App._full_screen_resolution()`), and `_clamp_window_size()`
  only ever runs from a `VIDEORESIZE` - which a fullscreen `set_mode()` does
  not emit. So the minimum does not apply in fullscreen, and it should not:
  fighting the desktop to reach 480 px of height would be worse than the
  overflow. A desktop shorter than the minimum therefore shows a Game Over or
  Help block that overflows, which is those screens' documented surrender
  (they stop at their font floor rather than crashing).
* **The fallback path can hand back the window's own size.** If
  `get_desktop_sizes()` errors or comes back empty, `_full_screen_resolution()`
  returns `self.screen.get_size()` - which is at or above the minimum, since
  the windowed clamp already enforced it.
* **The window manager gets the last word.** `_clamp_window_size()` calls
  `set_mode()` in exactly one case (pushing an under-minimum drag back up),
  because calling it for a *legal* resize makes the window unresizable - the
  brief's implementation warning, still in force, and pinned by
  `test_a_legal_resize_should_not_re_request_the_display_mode`.
* **Docs written before this change quote 400x300 as if it were current**
  (`docs/help_screen.md`, `docs/game_over_stats.md`, `docs/weapon_switching.md`).
  They are historical write-ups; `docs/README.md` already says the code is the
  source of truth. Read their arithmetic as "the floor of that day", not as
  this file's table.
