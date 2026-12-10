"""Help Screen Mode (issue #10): a read-only tour of the field.

Reached ONLY from the title screen (``H``); ESC hands control straight back.
Nothing is simulated here - the starfield is the only thing that moves, and the
app advances that in every mode - and the title screen's tumbling asteroids are
deliberately absent: they would compete with the pictures this screen exists to
show. Asteroids themselves get no row either; the ticket's subject is the other
things in the field, the ones a first run has to learn.

WHAT THE SCREEN SAYS is ``help_rows()``: one ``HelpRow`` per weapon type in
slot order, then the saucer, then the fuel pod. That is a module function
rather than draw-call trivia for the same reason ``report_stat_lines`` is
(issue #9) - the words, the numbering and the order ARE the contract, and a
test should read them without painting a single pixel.

THE PICTURES ARE THE REAL THINGS. Each row's glyph is painted by the very
entity the player meets in Game Mode - ``Powerup``, ``UFO``, ``FuelPod`` - into
a throwaway surface, cropped to what it actually drew, and cached. So a
weapon's icon colour, its badge letter, a saucer's rim lights and a pod's 20 px
footprint cannot disagree with the field, because none of them is copied here.
The one thing this screen adds is scaling: the crops are the entities' true
footprints and are only ever shrunk (never enlarged) when the window squeezes
the block, so at the default size the saucer row shows exactly the disc, dome
and rim lights that come to get you.

Sizing is ONE knob - the row font - with the heading, the row pitch, the row
gap and the pictures all keyed off it. ``game_over.py``'s argument applies
verbatim: a legal window can be as small as MIN_WINDOW_WIDTH x
MIN_WINDOW_HEIGHT, and this screen, unlike the HUD, has no "hide myself when
small" option. Below the floor the block overflows, and the overflow is
documented rather than fought.
"""

from dataclasses import dataclass

import pygame

from superasteroids.constants import (
    BLACK,
    HEADING_FONT_SIZE,
    HELP_BLOCK_MARGIN,
    HELP_FUEL_POD_LINE,
    HELP_HEADING_MIN_FONT_SIZE,
    HELP_ROW_FONT_SIZE,
    HELP_ROW_GAP,
    HELP_ROW_MIN_FONT_SIZE,
    HELP_TEXT_GAP,
    HELP_UFO_LINE,
    WEAPON_HELP_LINES,
    WHITE,
)
from superasteroids.entities.fuel_pod import FuelPod
from superasteroids.entities.powerup import Powerup
from superasteroids.entities.ufo import UFO
from superasteroids.font_manager import (
    blit_centered,
    get_font,
    line_height,
    render_text,
)
from superasteroids.states.base import GameModeState
from superasteroids.weapons.catalogue import WEAPON_TYPES

# The two hazard rows' glyph keys. A WEAPON row's glyph IS its weapon name
# (looked up exactly as the HUD's icon row looks up colour and badge), so
# these sentinels are the only names this module invents - and
# tests/test_help_screen.py pins that no weapon type ever takes one.
GLYPH_UFO = "UFO"
GLYPH_FUEL_POD = "Fuel pod"


@dataclass(frozen=True)
class HelpRow:
    """One row of the Help screen: the thing to draw, and the sentence about
    it (its weapon number and name already folded in)."""

    glyph: str
    text: str


def help_rows() -> tuple:
    """Every row in screen order: the arsenal first, then the hostile, then
    the fuel pod.

    The weapon rows run in ``WEAPON_TYPES`` order, which IS slot/hotkey order,
    so the number printed beside an icon is the key that draws it - the same
    number the HUD prints in its weapon-in-hand row.
    """
    weapons = tuple(HelpRow(name, f"{slot} {name} - {WEAPON_HELP_LINES[name]}")
                    for slot, name in enumerate(WEAPON_TYPES, start=1))
    return weapons + (HelpRow(GLYPH_UFO, HELP_UFO_LINE),
                      HelpRow(GLYPH_FUEL_POD, HELP_FUEL_POD_LINE))


# --------------------------------------------------------------- the pictures

# A picture is painted once, on a scratch surface comfortably bigger than any
# entity's footprint (so nothing can clip), then cropped to what its draw()
# actually put down. Cached like the font manager caches fonts: the entities
# are constructed here for their ART only - none of them is in the world, none
# is ever updated, none of them is given a random drift heading, and a saucer's
# heading is flight, not art.
_GLYPH_SCRATCH_SIZE = 200
_GLYPHS: dict = {}

# The same crops again, keyed by the row size they were scaled to. Needed
# because the natural crop is only free at the preferred size: below it every
# frame used to smoothscale the whole glyph set from scratch, sixty times a
# second, to the same size as the frame before. No eviction rule: a glyph can
# only be drawn at a row size between HELP_ROW_MIN_FONT_SIZE and
# HELP_ROW_FONT_SIZE, so the table holds at most one entry per glyph per legal
# point and stops growing there.
_SCALED_GLYPHS: dict = {}


def _natural_glyph(glyph: str) -> pygame.Surface:
    """``glyph``'s unscaled picture, built once and cached.

    The entities are painted on the first request and never again; the scaled
    copies ``draw()`` actually blits are cached beside them in
    ``_glyph_surface`` (which is what makes a per-frame draw of the whole glyph
    set cost nothing at ANY window size, not just the preferred one).
    """
    natural = _GLYPHS.get(glyph)
    if natural is None:
        natural = _paint_glyph(glyph)
        _GLYPHS[glyph] = natural
    return natural


def _glyph_surface(glyph: str, row_font_size: int) -> pygame.Surface:
    """``glyph``'s picture at this row size: its own drawing, scaled DOWN to
    the window and never up (the unscaled crop IS the in-game footprint).

    Cached on ``(glyph, row_font_size)`` - the whole question, because the
    size is the only thing that can make two answers differ, and a cache
    keyed on the glyph alone would hand a resized window the picture the
    window before it asked for.
    """
    key = (glyph, row_font_size)
    surface = _SCALED_GLYPHS.get(key)
    if surface is None:
        natural = _natural_glyph(glyph)
        scale = _block_scale(row_font_size)
        surface = (natural if scale >= 1.0 else
                   pygame.transform.smoothscale(natural,
                                                _scaled_size(natural, scale)))
        _SCALED_GLYPHS[key] = surface
    return surface


def _paint_glyph(glyph: str) -> pygame.Surface:
    """The entity's own drawing, cropped to its painted bounding box.

    ``get_bounding_rect`` does the cropping so this file never re-derives
    another module's geometry: a weapon icon grows a bigger badge, or the
    saucer's dome changes height, and the row picture follows for free. The
    ``copy()`` detaches the crop from its scratch surface, or nine cached
    pictures would each pin a 200x200 RGBA parent in memory as well.
    """
    surface = pygame.Surface((_GLYPH_SCRATCH_SIZE, _GLYPH_SCRATCH_SIZE),
                             pygame.SRCALPHA)
    centre = _GLYPH_SCRATCH_SIZE // 2
    # heading=0.0 on all three: no sprite here rotates, so the value is only
    # there to stop the constructor ROLLING a drift heading. A drop rolls one
    # when the FIELD spawns it and this is not a spawn - painting a legend used
    # to move the global RNG, which puts an unrelated test's random sequence at
    # the mercy of test order. The entities take the heading instead, so the
    # rule lives with them (entities/powerup.py, entities/fuel_pod.py).
    #
    # Units differ and 0.0 hides it: a saucer steers in DEGREES, the two drops
    # drift in RADIANS. One literal serves all three only because zero is the
    # same bearing either way; tilt a picture and you convert twice.
    if glyph == GLYPH_UFO:
        UFO(centre, centre, heading=0.0).draw(surface)
    elif glyph == GLYPH_FUEL_POD:
        FuelPod(centre, centre, heading=0.0).draw(surface)
    else:
        # Every other glyph key is a weapon type name: ``help_rows`` builds
        # them from WEAPON_TYPES, and every one of those is in POWERUP_COLORS
        # (pinned in tests/test_help_screen.py). An unknown name fails right
        # here, in the icon table that should have carried it.
        Powerup(centre, centre, glyph, heading=0.0).draw(surface)
    return surface.subsurface(surface.get_bounding_rect()).copy()


def _glyph_size(glyph: str, row_font_size: int) -> tuple:
    """(width, height) of ``glyph``'s picture at this row size."""
    return _scaled_size(_natural_glyph(glyph), _block_scale(row_font_size))


def _scaled_size(surface: pygame.Surface, scale: float) -> tuple:
    """``surface``'s size at ``scale``, never below one pixel to an axis."""
    return (max(1, round(surface.get_width() * scale)),
            max(1, round(surface.get_height() * scale)))


# ---------------------------------------------------------------- the layout

@dataclass(frozen=True)
class _Block:
    """Where the help block goes in a window, at one row font size.

    Distances are from the block's own top-left; the draw call translates them
    by the centring offset. Built once per candidate size and then drawn, so
    the fit test and the pixels cannot disagree (the ``hud_panel_height``
    rule, applied to a screen)."""

    row_font_size: int
    heading_size: int
    pitch: int
    picture_width: int
    width: int
    height: int
    heading_centre: int
    first_row_centre: int
    hint_centre: int


def _block_scale(row_font_size: int) -> float:
    """How big everything is at this row size: 1.0 (true in-game footprints,
    preferred font) falling towards the font floor.

    One knob for the whole block, on purpose. Sizing text and pictures
    independently is two rules that have to agree about whether the block
    fits, and two rules is where screens start overlapping themselves.
    """
    return row_font_size / HELP_ROW_FONT_SIZE


def _heading_size(row_font_size: int) -> int:
    """The heading shrinks in step with the rows, but never as far: the mode
    name stays the biggest thing on the screen whatever the window size."""
    return max(HELP_HEADING_MIN_FONT_SIZE,
               round(HEADING_FONT_SIZE * _block_scale(row_font_size)))


def _layout(rows: tuple, row_font_size: int) -> _Block:
    """Measure the block for ``rows`` at ``row_font_size`` (nothing drawn).

    Row height is the taller of a text line and the biggest picture - so an
    icon never overruns the row above or below it - and the pitch is uniform
    for every row, because a list whose rows are each a different height is
    only a list by accident.
    """
    glyph_boxes = [_glyph_size(row.glyph, row_font_size) for row in rows]
    picture_width = max(width for width, _height in glyph_boxes)
    text_width = max(get_font(row_font_size).size(row.text)[0] for row in rows)
    heading_size = _heading_size(row_font_size)
    heading_height = line_height(heading_size)
    hint_height = line_height(row_font_size)
    # The gap between rows shrinks with everything else, so one knob really
    # is one knob: at the font floor it is 4 px rather than 8, and that is the
    # difference between the block fitting a squeezed window and spilling off
    # the bottom of it.
    pitch = (max(line_height(row_font_size),
                 max(height for _width, height in glyph_boxes))
             + max(1, round(HELP_ROW_GAP * _block_scale(row_font_size))))
    height = heading_height + len(rows) * pitch + hint_height
    return _Block(
        row_font_size=row_font_size,
        heading_size=heading_size,
        pitch=pitch,
        picture_width=picture_width,
        width=picture_width + HELP_TEXT_GAP + text_width,
        height=height,
        heading_centre=heading_height // 2,
        first_row_centre=heading_height + pitch // 2,
        hint_centre=height - hint_height // 2,
    )


def _fits(block: _Block, width: int, height: int) -> bool:
    """Would this block stay inside the window, margin included?

    Both axes are checked even though HEIGHT is the one that binds today (the
    block takes 72% of the usable width at 800x600 and 75% at the 640x480
    minimum, against 97% at both): the minimum width is a real window and "6
    Homing missiles - fire-and-forget rockets that hunt the nearest target" is
    a long line, so a copy edit could make width bind without anyone touching
    this function. Same story as HELP_TEXT_GAP's comment in constants/ui.py.

    Below the font floor neither answer can be improved, and the block
    overflows (see this module's docstring).
    """
    return (block.height <= height - 2 * HELP_BLOCK_MARGIN
            and block.width <= width - 2 * HELP_BLOCK_MARGIN)


# -------------------------------------------------------------------- the mode

class HelpScreenState(GameModeState):

    HEADING = "HELP"
    EXIT_HINT = "Press ESC to return to the title screen"

    # Distinct window sizes are unbounded in principle - a resize drag offers
    # a new one per pixel of pointer motion - so the per-window answers are
    # kept only until they stop being a handful. The measurements they are
    # built FROM are cached separately (``_measured``) and survive a clear,
    # so the cap costs a re-walk of the sizing loop, never a re-measurement.
    _MAX_REMEMBERED_WINDOWS = 16

    def __init__(self, app):
        super().__init__(app)
        # Read once: the rows are a table, not a world. The screen has no
        # state to advance, so it does not override update().
        self._rows = help_rows()
        # draw() asks "which block fits this window?" sixty times a second
        # and the answer only changes when the window does (see _block_for).
        self._fitted: dict = {}
        self._measured: dict = {}

    def handle_events(self, events: list) -> None:
        for event in events:
            if event.type != pygame.KEYDOWN:
                continue
            if event.key == pygame.K_ESCAPE:
                # The ONLY way out (issue #10). Note what is NOT here: no
                # Enter (that stays the title screen's "start a new game"),
                # and no weapon/debug keys - the debug cheats belong to Game
                # Mode, and this screen has no world to cheat.
                self.app.to_title()

    def draw(self, screen: pygame.Surface) -> None:
        screen.fill(BLACK)
        self.app.starfield.draw(screen)
        width, height = screen.get_size()
        block = self._block_for(width, height)
        left = (width - block.width) // 2
        top = (height - block.height) // 2

        blit_centered(screen,
                      render_text(self.HEADING, block.heading_size, WHITE),
                      (width // 2, top + block.heading_centre))
        picture_x = left + block.picture_width // 2
        text_x = left + block.picture_width + HELP_TEXT_GAP
        for index, row in enumerate(self._rows):
            centre_y = top + block.first_row_centre + index * block.pitch
            glyph = _glyph_surface(row.glyph, block.row_font_size)
            screen.blit(glyph, glyph.get_rect(center=(picture_x, centre_y)))
            # Text is centred on the row's own line but LEFT aligned: the
            # descriptions are a column to be scanned, not a poem.
            text = render_text(row.text, block.row_font_size, WHITE)
            screen.blit(text, text.get_rect(midleft=(text_x, centre_y)))
        blit_centered(screen,
                      render_text(self.EXIT_HINT, block.row_font_size, WHITE),
                      (width // 2, top + block.hint_centre))

    # ----------------------------------------------------------- block sizing

    def _block_for(self, width: int, height: int) -> _Block:
        """The biggest block that still fits this window.

        Starts at the preferred size and steps down a point at a time, so a
        full-size window never pays for the ones that are not (the exact shape
        ``GameOverState._stat_font_size`` uses).

        Memoised on the window size, which is the whole question: ``_fits``
        reads nothing but the block and these two numbers, so a frame after a
        resize can measure nothing, and a resize can measure once. Keyed on
        both axes together - keying on the height alone would give a narrow
        400x600 window the wide block a 1920x600 one earned.
        """
        key = (width, height)
        block = self._fitted.get(key)
        if block is None:
            size = HELP_ROW_FONT_SIZE
            block = self._block_at(size)
            while (size > HELP_ROW_MIN_FONT_SIZE
                   and not _fits(block, width, height)):
                size -= 1
                block = self._block_at(size)
            self._remember(key, block)
        return block

    def _remember(self, key: tuple, block: _Block) -> None:
        """Keep one window's answer, forgetting all of them when they pile up.

        Wholesale-clearing rather than least-recently-evicting: the entries
        are one frozen dataclass apiece, the cache exists to survive a still
        window rather than a scramble of drag sizes, and a half-measure of
        bookkeeping here would be a second rule to test.
        """
        if len(self._fitted) >= self._MAX_REMEMBERED_WINDOWS:
            self._fitted.clear()
        self._fitted[key] = block

    def _block_at(self, row_font_size: int) -> _Block:
        """The measured (never drawn) block at exactly ``row_font_size``.

        Split out because it is the question the tests want to ask on their
        own: the layout contract is "what does the block measure at this
        size", and asking it beats counting pixels.

        Cached per instance, which is sound because ``self._rows`` is read
        once in ``__init__`` and never touched again - a row size is only a
        complete key while the rows behind it are a constant. Two windows
        that settle on the same font (800x600 and 1920x1080 both land on the
        preferred size) share one measurement.
        """
        block = self._measured.get(row_font_size)
        if block is None:
            block = _layout(self._rows, row_font_size)
            self._measured[row_font_size] = block
        return block
