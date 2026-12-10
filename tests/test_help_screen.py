"""Help Screen Mode (issue #10): the tour of the field, and a block that fits.

Four contracts, four shapes.

WHAT THE SCREEN SAYS is data: ``help_rows()`` builds one row per weapon type in
slot order, then the saucer, then the fuel pod, and nothing else. The ticket's
list is the specification, so the rows are read as values - glyphs, numbering,
wording - without rendering a pixel. Two of these rows are growth pins: a new
weapon type that forgets its ``WEAPON_HELP_LINES`` row, or one that names its
glyph "UFO", fails here rather than in a screenshot review.

HOW THE BLOCK FITS is a layout question with the same hard constraint as
Game Over: a legal window can be as small as MIN_WINDOW_WIDTH x
MIN_WINDOW_HEIGHT, and this screen cannot hide itself the way the HUD does.
The tests ask the layout's own functions (``_block_for`` / ``_fits``) rather
than counting pixels, and pin the floor: below it the block overflows by
design, so "never smaller than the floor" is the assertion that keeps the
surrender honest.

WHOSE PICTURE IT IS is the design decision worth defending: every row's art
comes from the entity itself (``Powerup``, ``UFO``, ``FuelPod``), so this file
asserts the actual colours of those objects show up in the actual pictures.
A copy of the palette in the help screen would pass a screenshot review and
rot the first time a weapon's colour changed.

THAT THE ANSWERS ARE CACHED is the fourth, and it is only a question of keys:
the block is measured once per window size and each picture scaled once per row
size, both re-asked by every frame. A cache key that leaves anything out hands
a resized window the layout the window before it earned, so the cache tests
assert object identity across repeats and inequality across real changes.

The mode changes themselves (title -> help -> title) are covered in
``tests/test_app.py``, which owns the real app's state machine.
"""

import random

import pygame
import pytest

from superasteroids.constants import (
    FUEL_POD_GREEN_MIN,
    HEADING_FONT_SIZE,
    HELP_FUEL_POD_LINE,
    HELP_ROW_FONT_SIZE,
    HELP_ROW_MIN_FONT_SIZE,
    HELP_UFO_LINE,
    INITIAL_WINDOW_SIZE,
    MIN_WINDOW_HEIGHT,
    MIN_WINDOW_WIDTH,
    POWERUP_COLORS,
    POWERUP_RADIUS,
    UFO_BODY_COLOR,
    WEAPON_HELP_LINES,
    WHITE,
)
from superasteroids.states.help_screen import (
    _GLYPHS,
    _SCALED_GLYPHS,
    GLYPH_FUEL_POD,
    GLYPH_UFO,
    HelpScreenState,
    _fits,
    _glyph_size,
    _glyph_surface,
    _natural_glyph,
    help_rows,
)
from superasteroids.states.title_screen import TitleScreenState
from superasteroids.weapons.catalogue import WEAPON_TYPES
from pixel_check import has_color, painted_span


def _key(key):
    return pygame.event.Event(pygame.KEYDOWN, {"key": key})


@pytest.fixture
def help_state(fake_app):
    """A Help screen on the standard 800x600 fake window."""
    return HelpScreenState(fake_app)


def _weapon_rows() -> tuple:
    return help_rows()[:len(WEAPON_TYPES)]


def _hazard_rows() -> tuple:
    return help_rows()[len(WEAPON_TYPES):]


class TestHelpRows:
    def test_the_rows_should_be_one_per_weapon_then_the_saucer_and_the_pod(
            self):
        # GIVEN the screen's table, THEN it is exactly the arsenal in slot
        # order followed by the two hazards (issue #10's list) - no asteroids,
        # no projectiles, nothing the ticket did not ask for:
        assert tuple(row.glyph for row in help_rows()) == (
            tuple(WEAPON_TYPES) + (GLYPH_UFO, GLYPH_FUEL_POD))

    def test_the_weapon_rows_should_open_with_their_slot_number(self):
        # GIVEN the weapon rows, THEN each opens with its slot number
        # and name - the same number the HUD prints and the same key that
        # draws the slot (weapons/hotkeys.py), because a help screen that
        # numbers its list differently from the game teaches the wrong key:
        for slot, row in enumerate(_weapon_rows(), start=1):
            assert row.text.startswith(f"{slot} {WEAPON_TYPES[slot - 1]} - ")

    def test_every_weapon_type_should_have_a_help_line_of_its_own(self):
        # GIVEN the drop table and this screen's description table, THEN they
        # cover exactly the same names, and no weapon is described by an empty
        # string. A new weapon type without a row is a KeyError in the screen
        # a player opens precisely to learn what your weapon does:
        assert set(WEAPON_HELP_LINES) == set(WEAPON_TYPES)
        assert all(line.strip() for line in WEAPON_HELP_LINES.values())

    def test_every_weapon_glyph_should_be_a_real_powerup_icon(self):
        # GIVEN each weapon row's glyph key, THEN the powerup colour table
        # carries it - that table is what the picture lookup builds its icon
        # from, so a weapon type that is not in the drop table would raise
        # KeyError from inside the Help screen's draw path:
        assert all(row.glyph in POWERUP_COLORS for row in _weapon_rows())

    def test_no_weapon_should_ever_collide_with_a_hazard_glyph_key(self):
        # GIVEN the two sentinel glyph keys, THEN no weapon type is ever
        # named after one (the picture lookup tries weapons first, so a
        # weapon called "UFO" would silently borrow the saucer's art):
        assert GLYPH_UFO not in WEAPON_TYPES
        assert GLYPH_FUEL_POD not in WEAPON_TYPES

    def test_asteroids_get_no_row_of_their_own(self):
        # GIVEN the ticket's subject ("the game objects OTHER than asteroids"),
        # THEN no row STANDS FOR an asteroid: no glyph key names one, and the
        # exact glyph tuple pinned above is all that can add a row at all.
        #
        # What is deliberately NOT scanned is the prose. The Ramming shield's
        # description names asteroids because ramming into them IS the shield
        # (constants/ui.py), and the first version of this guard asserted the
        # word appeared nowhere - which rejected correct copy, failed the
        # suite, and passed no rule. The row TABLE is the contract; the
        # sentences beside it are copy, and copy is free to name the rocks.
        assert not [row for row in help_rows()
                    if "asteroid" in row.glyph.lower()]

    def test_every_row_should_carry_a_picture_and_a_sentence(self):
        # GIVEN every row, THEN neither half is ever missing - a row with no
        # glyph leaves a hole in the picture column, and the column width is
        # the widest picture (see _layout):
        assert all(row.glyph and row.text for row in help_rows())

    def test_the_saucer_row_should_warn_about_the_saucer(self):
        # GIVEN the saucer row, THEN it says the saucer attacks (issue #10's
        # wording) - and says it about the thing with the rim lights:
        saucer_row = _hazard_rows()[0]
        assert saucer_row.glyph == GLYPH_UFO
        assert saucer_row.text == HELP_UFO_LINE
        assert "attack" in saucer_row.text.lower()

    def test_the_fuel_pod_row_should_explain_what_the_pod_is_for(self):
        # GIVEN the fuel pod row, THEN it names fuel: the pod is the one
        # object in the field the player is meant to fly INTO for a resource:
        pod_row = _hazard_rows()[1]
        assert pod_row.glyph == GLYPH_FUEL_POD
        assert pod_row.text == HELP_FUEL_POD_LINE
        assert "fuel" in pod_row.text.lower()


class TestBlockSizing:
    def test_the_default_window_should_get_the_preferred_sizes(self,
                                                              help_state):
        # GIVEN the 800x600 window the game starts in, THEN the block is drawn
        # at its preferred row font and the standard heading size - a player
        # on a normal window never pays for the ones that are not:
        block = help_state._block_for(*INITIAL_WINDOW_SIZE)
        assert block.row_font_size == HELP_ROW_FONT_SIZE
        assert block.heading_size == HEADING_FONT_SIZE
        assert _fits(block, *INITIAL_WINDOW_SIZE)

    def test_the_pictures_should_be_their_in_game_footprints(self):
        # GIVEN the preferred row size, THEN a weapon icon is exactly the
        # POWERUP_RADIUS circle that drifts around in Game Mode (40 px across):
        assert _glyph_size("Cannon", HELP_ROW_FONT_SIZE) == (
            2 * POWERUP_RADIUS, 2 * POWERUP_RADIUS)

    def test_the_whole_block_should_still_fit_the_smallest_legal_window(
            self, help_state):
        # GIVEN a window at the minimum the resize handler enforces, THEN the
        # block still fits - the screen has no "hide myself when small" option,
        # so the shrinking has to reach the answer before it runs out of room:
        block = help_state._block_for(MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT)
        assert _fits(block, MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT)

    def test_the_smallest_window_should_not_need_the_font_floor(
            self, help_state):
        # GIVEN the minimum window, THEN the rows are still ABOVE their floor:
        # the old 400x300 minimum sat 1 px above the block's floor measurement,
        # so the tenth row had nowhere to go and the smallest legal window was
        # also the smallest legible one (docs/minimum_window_size.md). The
        # minimum has slack now, and this is the guard that says so:
        assert help_state._block_for(
            MIN_WINDOW_WIDTH,
            MIN_WINDOW_HEIGHT).row_font_size > HELP_ROW_MIN_FONT_SIZE

    def test_a_tighter_window_should_never_gain_a_bigger_font(self,
                                                             help_state):
        # GIVEN four windows from full size down to the floor, THEN the row
        # font only ever goes one way. The sizing loop starts at the top and
        # steps DOWN, so a step the wrong way would mean a squeezed window
        # somehow winning the room race:
        sizes = [help_state._block_for(width, height).row_font_size
                 for width, height in [(1920, 1080), (800, 600),
                                       (MIN_WINDOW_WIDTH + 80,
                                        MIN_WINDOW_HEIGHT + 60),
                                       (MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT)]]
        assert sizes == sorted(sizes, reverse=True)
        assert len(set(sizes)) > 1        # and the ladder really does step

    def test_an_impossible_window_should_stop_at_the_floor_not_at_a_crash(
            self, help_state):
        # GIVEN a window no legible block can fit (half the legal minimum),
        # THEN the answer is the floor - the block overflows, which is
        # game_over.py's documented surrender - rather than a font size of 4
        # or an exception from the sizing loop:
        block = help_state._block_for(200, 150)
        assert block.row_font_size == HELP_ROW_MIN_FONT_SIZE
        assert not _fits(block, 200, 150)


class TestCaches:
    """The screen is drawn every frame and its layout moves only when the
    window does, so both answers are memoised - and each cache is only as
    correct as its key. These are the tests that fail when a key starts
    leaving something out."""

    def test_the_same_window_should_get_the_same_block_object_back(
            self, help_state):
        # GIVEN one window size asked about twice, THEN the second answer IS
        # the first (identity, not merely equality): a window that resizes and
        # then sits still must not run the whole shrink loop sixty times a
        # second, which is exactly what it did before this cache existed:
        first = help_state._block_for(*INITIAL_WINDOW_SIZE)
        assert help_state._block_for(*INITIAL_WINDOW_SIZE) is first

    def test_a_shrunken_window_should_not_keep_the_old_windows_block(
            self, help_state):
        # GIVEN the full window asked FIRST and the minimum window second,
        # THEN the second answer is the smaller font its own window needs.
        # The classic cache bug is a key that forgets an axis, and the full
        # window is asked first precisely so it would poison the answer:
        wide = help_state._block_for(*INITIAL_WINDOW_SIZE)
        narrow = help_state._block_for(MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT)
        assert narrow.row_font_size < wide.row_font_size
        assert _fits(narrow, MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT)
        # AND the first answer survives its neighbour untouched:
        assert help_state._block_for(*INITIAL_WINDOW_SIZE) is wide

    def test_two_windows_of_the_same_answer_should_share_one_measurement(
            self, help_state):
        # GIVEN two window sizes whose answer is the same row font, THEN the
        # measurement behind them is one object. This is the half of the memo
        # that survives the per-window table being cleared after a long resize
        # drag, so it has to be keyed on the font and not on the window:
        huge = help_state._block_for(1920, 1080)
        default = help_state._block_for(*INITIAL_WINDOW_SIZE)
        assert huge.row_font_size == default.row_font_size
        assert help_state._measured[huge.row_font_size] is default

    def test_the_remembered_windows_should_be_forgotten_not_accumulated(
            self, help_state):
        # GIVEN more distinct window sizes than the mode agrees to hold, THEN
        # the per-window table stays bounded. A resize drag offers a new size
        # per pixel of pointer motion, and the mode outliving one must not
        # grow with it - while the answers must stay right afterwards:
        for width in range(400, 400 + 4 * help_state._MAX_REMEMBERED_WINDOWS,
                           4):
            help_state._block_for(width, 600)
        assert len(help_state._fitted) <= help_state._MAX_REMEMBERED_WINDOWS
        assert help_state._block_for(
            *INITIAL_WINDOW_SIZE).row_font_size == HELP_ROW_FONT_SIZE

    def test_a_picture_should_be_scaled_once_per_row_size(self, help_state):
        # GIVEN one glyph at one squeezed row size, twice, THEN it is the same
        # surface both times (one smoothscale rather than nine per frame) and a
        # DIFFERENT row size is a different surface - the key is the glyph AND
        # the size it was drawn for, never the glyph alone:
        squeezed = _glyph_surface("Cannon", HELP_ROW_MIN_FONT_SIZE)
        assert _glyph_surface("Cannon", HELP_ROW_MIN_FONT_SIZE) is squeezed
        assert _glyph_surface("Cannon", HELP_ROW_FONT_SIZE) is not squeezed

    def test_the_preferred_size_should_paint_the_unscaled_crop_itself(self):
        # GIVEN the preferred row size, THEN the picture IS the entity's own
        # crop and not a scaled copy of it - the never-scale-up promise,
        # asserted on the cache rather than on pixels:
        assert _glyph_surface("Cannon", HELP_ROW_FONT_SIZE) is _natural_glyph(
            "Cannon")


class TestPictures:
    @pytest.mark.parametrize("weapon_name", WEAPON_TYPES)
    def test_a_weapon_picture_should_be_the_icon_the_field_draws(
            self, weapon_name):
        # GIVEN a weapon row's picture, THEN it carries the colour the powerup
        # icon carries in Game Mode - the picture IS a Powerup's own draw()
        # call, so it cannot drift from the drop table the way a copy of the
        # palette would:
        picture = _glyph_surface(weapon_name, HELP_ROW_FONT_SIZE)
        assert has_color(picture, POWERUP_COLORS[weapon_name])

    def test_the_saucer_picture_should_be_the_real_saucer(self):
        # GIVEN the saucer row's picture, THEN it is painted in the saucer's
        # own hull colour and is wider than it is tall - the flat disc-and-dome
        # the player actually has to dodge, cropped to what it really covers:
        picture = _glyph_surface(GLYPH_UFO, HELP_ROW_FONT_SIZE)
        assert has_color(picture, UFO_BODY_COLOR)
        assert picture.get_width() > picture.get_height()

    def test_the_fuel_pod_picture_should_be_the_real_pod(self):
        # GIVEN the pod row's picture, THEN it carries the pod's own green -
        # the fill it is BORN with, since a display pod is never updated and
        # so never starts its ping-pong towards FUEL_POD_GREEN_MAX:
        picture = _glyph_surface(GLYPH_FUEL_POD, HELP_ROW_FONT_SIZE)
        assert has_color(picture, (0, FUEL_POD_GREEN_MIN, 0))

    def test_the_pictures_should_shrink_but_never_grow(self):
        # GIVEN the same glyph at the preferred size and at the floor, THEN
        # the squeezed one is smaller and the preferred one is never larger
        # than the entity's own footprint (an enlarged icon would promise an
        # object bigger than the one that can hit the player):
        preferred = _glyph_size("Cannon", HELP_ROW_FONT_SIZE)
        floor = _glyph_size("Cannon", HELP_ROW_MIN_FONT_SIZE)
        assert floor[0] < preferred[0] == 2 * POWERUP_RADIUS

    def test_painting_the_pictures_should_spend_no_randomness(self,
                                                              help_state):
        # GIVEN every row's picture repainted from cold caches, THEN the global
        # RNG stream comes out exactly as it went in. Powerup and FuelPod roll
        # a drift heading when the field spawns one, and the first draft of
        # this screen built them for their art with no heading to give them -
        # whichever test happened to paint a legend first advanced the single
        # stream the whole suite draws from, and the failure it caused would
        # have pointed at a random-number assertion in an unrelated file.
        # Asserted on the STREAM rather than on a stubbed module, because the
        # point is that nobody downstream pays for this screen:
        _GLYPHS.clear()
        _SCALED_GLYPHS.clear()
        before = random.getstate()

        for row in help_rows():
            _glyph_surface(row.glyph, HELP_ROW_MIN_FONT_SIZE)
            _glyph_surface(row.glyph, HELP_ROW_FONT_SIZE)

        assert random.getstate() == before
        # AND the repaint really did happen, or the assertion above would pass
        # on a screen that painted nothing at all:
        assert len(_GLYPHS) == len(help_rows())
        assert len(_SCALED_GLYPHS) == 2 * len(help_rows())

    def test_the_screen_should_paint_every_row_and_the_heading(
            self, help_state, surface):
        # GIVEN a draw of the whole screen on a real surface, THEN the saucer,
        # a weapon icon and the pod are all on it (their own colours), the sky
        # was asked for, and something was actually painted:
        help_state.draw(surface)
        assert help_state.app.starfield.draw_calls == 1
        assert has_color(surface, UFO_BODY_COLOR)
        assert has_color(surface, POWERUP_COLORS["Tesla arcs"])
        assert has_color(surface, (0, FUEL_POD_GREEN_MIN, 0))
        assert has_color(surface, WHITE)
        assert painted_span(surface)[1] > 0

    def test_the_screen_should_not_tumble_any_asteroids(self, help_state):
        # GIVEN the Help screen next to the title screen it came from, THEN it
        # owns no decorative rocks at all. The title's tumbling field is
        # scenery; here the pictures ARE the content and a drifting asteroid
        # would sit on top of them:
        assert hasattr(TitleScreenState(help_state.app), "_asteroids")
        assert not hasattr(help_state, "_asteroids")


class TestHelpScreenEvents:
    def test_escape_should_hand_control_back_to_the_title_screen(self,
                                                                help_state):
        # GIVEN the Help screen, THEN ESC asks the app for the title screen -
        # the ONLY transition this mode can request (issue #10):
        help_state.handle_events([_key(pygame.K_ESCAPE)])
        assert help_state.app.transitions == [("to_title", None)]

    @pytest.mark.parametrize("key", [pygame.K_RETURN, pygame.K_KP_ENTER,
                                     pygame.K_h, pygame.K_r, pygame.K_SPACE,
                                     pygame.K_ESCAPE, pygame.K_F2])
    def test_no_key_should_do_anything_but_ask_for_the_title(self, help_state,
                                                            key):
        # GIVEN any key at all, THEN either nothing happens or the ONE
        # sanctioned exit fires - never a game start (ENTER), never a restart
        # (R, which Game Over answers), and never the title screen's sting.
        # K_ESCAPE is in the list because its answer IS to_title: the screen
        # has exactly one door and this pins that it has exactly one door:
        help_state.handle_events([_key(key)])
        names = help_state.app.transition_names()
        assert names in ([], ["to_title"])

    def test_a_press_that_is_not_a_keydown_should_be_ignored(self, help_state):
        # GIVEN a mouse click and a key RELEASE, THEN the mode stays put - the
        # event filter is on KEYDOWN, like every other mode:
        click = pygame.event.Event(pygame.MOUSEBUTTONDOWN,
                                   {"button": 1, "pos": (0, 0)})
        release = pygame.event.Event(pygame.KEYUP, {"key": pygame.K_ESCAPE})
        help_state.handle_events([click, release])
        assert help_state.app.transitions == []

    def test_the_help_screen_should_advance_nothing_of_its_own(self,
                                                              help_state):
        # GIVEN the mode's per-frame step, THEN it is a no-op: the starfield is
        # the app's to advance (spec: all modes), and there is no world here to
        # simulate, so no update() override exists to drift into something.
        help_state.update()
        assert help_state.app.transitions == []
        assert help_state.app.sound.played == []
