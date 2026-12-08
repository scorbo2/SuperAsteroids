# Help screen — issue #10

[Issue #10](https://github.com/scorbo2/SuperAsteroids/issues/10) asks for one
new thing: a line above "Press Enter to start" that says "Press H for help",
and a read-only screen behind it showing "all powerup icon types, one per row,
with the weapon name and number and a very brief description", plus a saucer
row, a fuel pod row, and ESC back to the title.

All of that is implemented verbatim. This file records the three decisions the
ticket left open, because each one is a rule somebody will be tempted to
"improve" later.

## What the mode is

`states/help_screen.py::HelpScreenState`, entered by `app.to_help()` from the
title screen only, left by `app.to_title()` on ESC only. It is the fifth mode
in the graph and the second with no world: like Pause and Game Over it draws
the app's starfield and simulates nothing (`update()` is not overridden, so the
base no-op stands). The title screen's tumbling asteroids are deliberately
absent — they are scenery there, and here they would sit on top of the
pictures this screen exists to show.

The row table is `help_rows()`:

| Order | Glyph | Text |
| --- | --- | --- |
| 1…N (slot order) | that weapon's powerup icon | `"3 Shield - Hold space to raise the shield and ram into asteroids!"` |
| N+1 | `GLYPH_UFO` | `HELP_UFO_LINE` |
| N+2 | `GLYPH_FUEL_POD` | `HELP_FUEL_POD_LINE` |

Slot order, because the number in the text is the number on the key
(`weapons/hotkeys.py` binds digit N+1 to slot N, and `hud.py` prints the same
pair as `2 Laser: L2`).

Asteroids get no row — the ticket's subject is the objects *other* than
asteroids, and `test_help_screen.py::test_asteroids_get_no_row_of_their_own`
keeps it that way. Note what that guard does and does not do: it bans an
asteroid **row** (no glyph key names one, and the pinned glyph tuple is all
that can add a row at all). It does not scan the descriptions, because the
Shield's description names asteroids on purpose — ramming into them *is* the
shield. The first draft of that test asserted the word appeared nowhere in any
row, rejected correct copy, and went red.

## Decision 1 — the pictures ARE the entities

Every row's art is that entity's own `draw()` call, made once onto a scratch
surface, cropped by `Surface.get_bounding_rect()`, and cached
(`_paint_glyph`). Not a copy of the palette, not a re-drawn circle:

```python
# heading=0.0 on all three: no sprite here rotates, so the value is there to
# keep the CONSTRUCTOR from rolling a drift heading (see below).
Powerup(centre, centre, glyph, heading=0.0).draw(surface)  # icon, colours, badge
UFO(centre, centre, heading=0.0).draw(surface)   # the real disc, dome, rim lights
FuelPod(centre, centre, heading=0.0).draw(surface)          # the real 20 px square
```

So a weapon's icon colour, its badge letter, a saucer's six rim lights and a
pod's footprint cannot disagree with Game Mode — they are the same call sites.
`get_bounding_rect` does the cropping for the same reason: if the saucer's dome
grows a pixel, the row picture follows without anyone editing this file.

The entities are constructed for their **art** only. None of them enters a
`GameField` list, none is ever `update()`d (so a pod sits at its born-green
`FUEL_POD_GREEN_MIN` rather than mid-ping-pong, and a saucer keeps a full
armor-lit rim), a saucer's `heading` argument is flight rather than
composition, and **none of them rolls dice**.

That last one is a rule, not an accident: all three constructions in
`_paint_glyph` pass `heading=0.0`. None of these sprites rotates, so the value
paints the same picture either way — it exists to stop the *constructor* rolling
a drift heading. `Powerup` and `FuelPod` take an optional `heading` (radians,
random when omitted, same shape on both because they duck-type one interface)
so that a spawn can leave it out and a legend painter can supply it. Without it,
drawing a screen consumed randomness as a side effect of being drawn, which
means whichever test happened to paint a legend first advanced the one RNG stream
the whole suite shares — and the failure it produced would name a random-number
assertion in some unrelated file. `test_painting_the_pictures_should_spend_no_randomness`
pins the stream, and each entity's own test file pins both halves of the new
argument (explicit heading = no roll; omitted heading = roll, as every spawner
has always done).

The trade-off you are buying: pictures are the entities' true footprints, which
are *not* uniform — measured crops of 20x20 for a pod, 40x40 for an icon and
60x25 for a saucer. That is honest (the field really does contain objects of
three sizes) and it is why the text column starts after the widest picture
rather than after a uniform icon box, and why the row pitch has to be the taller
of a text line and the tallest picture.

## Decision 2 — one sizing knob, and a documented surrender

Nine rows plus a heading plus a hint do not fit in the 400x300 window the
resize handler allows, and this screen — unlike the HUD — has no "hide myself
when small" option. So it borrows `game_over.py`'s shape: measure, then shrink,
starting at the preferred size.

The knob is the row font (`HELP_ROW_FONT_SIZE` 20 → `HELP_ROW_MIN_FONT_SIZE`
10), and everything else keys off it via `_block_scale(size / preferred)`: the
heading (`HELP_HEADING_MIN_FONT_SIZE` keeps it the biggest thing on screen),
the row pitch, the inter-row gap, and every picture's scale. One knob is the
point — text and pictures sized independently is two rules that have to agree
about whether the block fits, and two rules is where screens overlap
themselves. Pictures shrink and never grow: an enlarged icon would promise an
object bigger than the one that can hit you.

`_layout()` produces a `_Block` that both the fit test (`_fits`) and the draw
call read, so they cannot disagree — the `hud.hud_panel_height` argument,
applied to a screen. At 800x600 the answer is the preferred size; at 400x300 it
is the floor, and it still fits — barely, and only because the row gap shrinks
with the block: with `HELP_ROW_GAP` still at 8 px the block would measure 299 px
against the 288 px the 300 px window leaves after `HELP_BLOCK_MARGIN`, and the
halved 4 px gap buys the 36 px that closes that 11 px deficit. Below the floor
the block overflows, which is the same documented surrender Game Over makes.

`HELP_BLOCK_MARGIN` used to be 8 px, which left 284. Issue #13's tenth row
needed 287 at the same font floor, so the margin gave way to 6 and every
layout knob kept its size — see the comment on the constant for why the margin
is the one that gives way.

**Height is the binding axis, not width.** The block takes 73% of the usable
width at 800x600 and 64% at 400x300, against 90% and 93% of the usable height.
Anything that wants room must ask for height.

### The caches, and what they are keyed on

`draw()` runs the whole sizing question sixty times a second, and nothing about
it changes except the window, so the answers are memoised in three places:

| Cache | Key | Bound |
| --- | --- | --- |
| `_GLYPHS` | glyph | one per row |
| `_SCALED_GLYPHS` | `(glyph, row_font_size)` | one per glyph per legal font point |
| `HelpScreenState._fitted` | `(width, height)` | `_MAX_REMEMBERED_WINDOWS`, then cleared |
| `HelpScreenState._measured` | `row_font_size` | one per legal font point |

Two keys are worth the warning: the scaled-picture cache keyed on the glyph
alone would hand a resized window the art the window before it asked for, and
`_measured` is only sound because `self._rows` is read once in `__init__` — a
font size is not a complete key if the rows ever become mutable. The per-window
table is wholesale-cleared rather than evicted because a resize drag offers a new
size per pixel of pointer motion; the measurements it is built from survive the
clear. `TestCaches` in `tests/test_help_screen.py` asserts identity across
repeats and inequality across real changes.

## Decision 3 — the copy lives in `constants/ui.py`

`WEAPON_HELP_LINES` (keyed by weapon NAME, like `WEAPON_VOICES` is),
`HELP_UFO_LINE`, `HELP_FUEL_POD_LINE`. The screen assembles the sentences; the
numbers come from slot order, so nothing in `constants/` duplicates a slot.

## Adding a weapon: the one line you owe

A new weapon type must add a row here or the Help screen raises `KeyError`
while building its rows — loudly, in the one screen a player opens to find out
what your weapon does. Add it to `constants/ui.py`:

```python
WEAPON_HELP_LINES = {
    ...
    "Plasma lashes": "A short whip of charged plasma, chained or thrown",
}
```

Nothing else: `help_rows()` iterates `WEAPON_TYPES`, and
`test_help_screen.py::test_every_weapon_type_should_have_a_help_line_of_its_own`
is the pin that fails first. See the `new-weapon-type` skill for the rest of the
touchpoints.

That prediction came true, and it is worth recording how it was paid: the
eighth weapon's row made the block 287 px against the 284 px of usable height
the 8 px margin allowed. The failure announced itself as
`test_the_whole_block_should_still_fit_the_smallest_legal_window` failing by
3 px — which reads like "you regressed a fit" and means "this layout is out of
room." `HELP_BLOCK_MARGIN` dropped from 8 to 6 (288 px of usable height) and
the fit passed again without a pixel of layout moving. The next weapon will
need the same conversation about `HELP_ROW_GAP` or the row font, because the
margin is now down to 6 px.

## Gotchas

- **`H` is a `--debug` cheat key in Game Mode** (`states/debug.py` spawns a
  Homing missiles icon). No conflict: modes own their keys, and the Help screen
  listens for nothing but ESC. Do not "unify" the two.
- **The screen has exactly one door out.** No Enter (that is the title's start),
  no R (Game Over's restart), no X (Pause's abandon).
  `test_no_key_should_do_anything_but_ask_for_the_title` pins it.
- **If Help ever grows a second door in**, `app.to_help()`'s comment is where
  you decide what that door leaves behind — today it preserves and mutes
  nothing, which is only correct because `to_title()` already dropped the
  frozen game and stopped the loops.
- **Building an entity for its picture means passing a `heading`.** The next
  art-only construction (an inventory, a weapon loadout screen, a tutorial
  callout) must hand `Powerup`/`FuelPod` a heading or it is back to burning the
  global RNG from a draw path. The fix belongs on the entity, not in a
  `random.getstate()`/`setstate()` sandwich at the drawing site.
- **`Surface.subsurface(...).copy()`** — the `copy()` detaches the cropped
  picture from its 200x200 scratch parent; without it nine cached glyphs pin
  nine scratch surfaces in memory.
