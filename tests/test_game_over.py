"""Game Over Mode: the run report (issue #9) and a block that fits any window.

Two contracts live here, and they are deliberately different shapes.

WHAT THE SCREEN SAYS is a data question, so it is tested without pixels:
``build_game_over_report`` reads the finished ``GameField`` (score, saucer
tally, weapon preferences) plus the caller's frame clock, and
``report_stat_lines`` turns that into the eight sentences the ticket lists, in
the ticket's order. A screen that renames "Asteroids hit" back to "Hits", or
re-rolls the nickname, or reformats the clock, fails here rather than in a
screenshot review.

HOW THE BLOCK FITS is a layout question with a hard constraint: the window may
be resized down to MIN_WINDOW_WIDTH x MIN_WINDOW_HEIGHT, and the Game Over
screen - unlike the HUD - has no "hide myself when small" option. So the stat
lines shrink to fit, and the tests ask the layout's own functions (rather than
counting pixels) whether the answer is "fits" and "never below the floor".

The mode hand-off (``GameModeState.run_report`` -> ``app.to_game_over``) is
covered in ``tests/test_app.py``, which owns the real app's state machine.
"""

import pygame
import pytest

from superasteroids.constants import (
    BODY_FONT_SIZE,
    FPS,
    GAME_OVER_STAT_FONT_SIZE,
    GAME_OVER_STAT_MIN_FONT_SIZE,
    GREEN,
    HEADING_FONT_SIZE,
    MIN_WINDOW_HEIGHT,
    MIN_WINDOW_WIDTH,
    RED,
    WHITE,
)
from superasteroids.font_manager import block_height
from superasteroids.hud import format_game_time
from superasteroids.score import NEW_RECRUIT, NO_WEAPON
from superasteroids.states.game_over import (
    GameOverReport,
    GameOverState,
    build_game_over_report,
    report_stat_lines,
)
from superasteroids.states.pause import PauseState
from superasteroids.states.title_screen import TitleScreenState
from pixel_check import painted_span
from weapon_setup import equip


# A window the resize clamp would never hand the game. The minimum moved to
# 640x480 (docs/minimum_window_size.md), and at that floor the report already
# fits at its PREFERRED font - so the shrink path is insurance now (the report
# can gain a line; the minimum can move again). The tests that still need to
# exercise it ask for a squeezed window directly rather than pretending the
# clamp allows one.
SQUEEZED_WINDOW = (500, 360)


def _report(**overrides):
    """A report with every line distinguishable, one field at a time over."""
    values = dict(game_time_seconds=247, shots_fired=137,
                  hit_rate_text="36.5%", favorite_weapon="Cannon",
                  least_favorite_weapon="Gravity wells", asteroids_hit=50,
                  ufo_kills=3, nickname="Sharpshooter")
    values.update(overrides)
    return GameOverReport(**values)


@pytest.fixture
def game_over_state(fake_app):
    """A Game Over screen with a full report and a death message."""
    return GameOverState(fake_app, "HOSTILE FIRE!", _report())


# ------------------------------------------------- reading the finished run

class TestBuildGameOverReport:
    def test_a_run_that_never_started_should_report_zeros_and_no_names(
            self, game_state):
        # GIVEN a freshly built game that has not fired or killed anything,
        # THEN every number is zero, the rate is the tracker's "0.0%", the
        # nickname is the fixed default, and neither weapon category claims a
        # name (issue #9: "N/A" when nothing was fired):
        report = build_game_over_report(game_state._field, 0)

        assert report == GameOverReport(
            game_time_seconds=0, shots_fired=0, hit_rate_text="0.0%",
            favorite_weapon=NO_WEAPON, least_favorite_weapon=NO_WEAPON,
            asteroids_hit=0, ufo_kills=0, nickname=NEW_RECRUIT)

    def test_the_report_should_read_the_world_it_was_handed(self, game_state,
                                                            fake_ufo):
        # GIVEN a field with shots, asteroid hits and two saucers destroyed by
        # the world's own verb, THEN each number comes from the field rather
        # than being re-tallied here - in particular "asteroids hit" IS
        # score.hits, the tracker that already counts splits and destructions
        # by player weapons only:
        score = game_state._field.score
        score.record_shot("Cannon")
        score.record_shot("Cannon")
        score.record_shot("Laser")
        score.record_hit()
        score.record_hit()
        saucers = [fake_ufo(200.0, 200.0), fake_ufo(400.0, 200.0)]
        game_state._ufos = list(saucers)
        for saucer in saucers:
            game_state._field.destroy_ufo(saucer)

        report = build_game_over_report(game_state._field, 0)

        assert (report.shots_fired, report.asteroids_hit,
                report.ufo_kills) == (3, 2, 2)
        assert report.hit_rate_text == score.hit_rate_text()
        assert report.nickname == score.nickname

    def test_frames_should_become_whole_seconds_at_the_frame_rate(
            self, game_state):
        # GIVEN a run clock measured in frames (the game's only unit of time),
        # THEN the report converts at FPS so no screen has to know the frame
        # rate - and it truncates, so "1:00" cannot appear a frame early:
        report = build_game_over_report(game_state._field, 599)
        assert report.game_time_seconds == 9
        report = build_game_over_report(game_state._field, 600)
        assert report.game_time_seconds == 10

    def test_the_weapon_pair_should_be_the_score_tracker_s_answer(
            self, game_state):
        # GIVEN a cannon-heavy run with one laser shot, THEN the report carries
        # the tracker's resolved favorite/least-favorite pair verbatim - the
        # tie-break rules belong to score.py and the screen must not have an
        # opinion of its own:
        score = game_state._field.score
        for _ in range(9):
            score.record_shot("Cannon")
        score.record_shot("Laser")

        report = build_game_over_report(game_state._field, 0)

        assert (report.favorite_weapon,
                report.least_favorite_weapon) == ("Cannon", "Laser")

    def test_a_level_advance_should_not_shorten_the_report(self, game_state):
        # GIVEN shots fired on two different levels, THEN the report describes
        # the RUN, not the level just cleared (spec: "stats carry over from
        # level to level"), which is why the tally lives on the field that
        # survives the sweep:
        score = game_state._field.score
        score.record_shot("Cannon")
        game_state._advance_level()
        score.record_shot("Cannon")

        report = build_game_over_report(game_state._field, 0)

        assert report.shots_fired == 2


# ------------------------------------------------------------- what it says

class TestReportStatLines:
    def test_the_screen_should_list_the_stats_in_the_ticket_s_order(
            self):
        # GIVEN a full report, THEN the eight lines read out in the order the
        # issue lists them, with the labels it asks for - including
        # "Asteroids hit:", which is the HUD's "Hits" renamed for clarity
        # (review decision on issue #9):
        assert [text for text, _color in report_stat_lines(_report())] == [
            "Game time: 4:07",
            "Shots fired: 137",
            "Hit rate: 36.5%",
            "Favorite weapon: Cannon",
            "Least favorite weapon: Gravity wells",
            "Asteroids hit: 50",
            "UFOs destroyed: 3",
            "Nickname: Sharpshooter",
        ]

    def test_the_clock_line_should_use_the_hud_s_formatter(self):
        # GIVEN the same run clock on both screens, THEN Game Over prints it
        # through the HUD's own formatter rather than a second mm:ss
        # implementation that could round differently on its own schedule:
        line, color = report_stat_lines(_report(game_time_seconds=65))[0]

        assert line == f"Game time: {format_game_time(65)}"
        assert line == "Game time: 1:05"
        # The clock wears the HUD's green too, so the two screens' clocks read
        # as the same instrument:
        assert color == GREEN

    def test_only_the_clock_line_should_be_green(self):
        # GIVEN the block's colours, THEN the seven count lines stay white: the
        # death message above them is already green, and a wall of green would
        # read as one warning rather than eight numbers:
        colors = [color for _text, color in report_stat_lines(_report())]

        assert colors.count(GREEN) == 1
        assert colors.count(WHITE) == len(colors) - 1

    def test_unanswerable_weapon_lines_should_print_what_they_received(self):
        # GIVEN a run that fired exactly one shot (so the lone favorite is also
        # the least-fired weapon, which score.py resolves to "N/A"), THEN the
        # screen prints what it was handed rather than inventing a second
        # answer:
        lines = {text.split(":")[0]: text
                 for text, _color in report_stat_lines(
                     _report(shots_fired=1, favorite_weapon="Cannon",
                             least_favorite_weapon=NO_WEAPON))}

        assert lines["Favorite weapon"] == "Favorite weapon: Cannon"
        assert lines["Least favorite weapon"] == "Least favorite weapon: N/A"


# ------------------------------------------------------ the game's hand-off

class TestGameStateRunReport:
    def test_the_run_report_should_quote_the_mode_s_game_clock(self,
                                                               game_state):
        # GIVEN a run that has been in play for two seconds of ACTIVE time,
        # THEN the report's clock follows the game state's frame counter - the
        # reason the report is built by the mode and not by the field, which
        # deliberately does not own the clock:
        game_state._game_time_frames = 2 * FPS

        assert game_state.run_report().game_time_seconds == 2

    def test_the_run_report_should_count_the_weapons_the_craft_actually_fired(
            self, game_state):
        # GIVEN a cannon fired three times and a shield once, THEN the report's
        # favorite is the cannon - built through the real press path, so a
        # rename of the report's wiring (or a shot recorded without a weapon
        # name) fails here as well as in test_game_state_weapons.py:
        for _ in range(3):
            game_state.handle_events([pygame.event.Event(
                pygame.KEYDOWN, key=pygame.K_SPACE, mod=pygame.KMOD_NONE)])
        equip(game_state, "Shield", power_level=1)
        game_state.handle_events([pygame.event.Event(
            pygame.KEYDOWN, key=pygame.K_SPACE, mod=pygame.KMOD_NONE)])

        report = game_state.run_report()

        assert (report.shots_fired, report.favorite_weapon,
                report.least_favorite_weapon) == (4, "Cannon", "Shield")

    @pytest.mark.parametrize("mode", ["title", "pause"])
    def test_a_mode_with_no_run_should_report_nothing(self, fake_app, mode):
        # GIVEN a mode that never ran a game, THEN its run_report is None: the
        # app asks every outgoing mode, so "no run" has to be an answer rather
        # than an AttributeError:
        state = (TitleScreenState(fake_app) if mode == "title"
                 else PauseState(fake_app))

        assert state.run_report() is None


# ----------------------------------------------------------- fitting a window

class TestBlockLayout:
    def test_the_preferred_stat_size_should_be_used_when_there_is_room(
            self, game_over_state):
        # GIVEN the default 800x600 window, THEN the stats get the preferred
        # size and nothing has been shrunk:
        assert game_over_state._stat_font_size(800, 600) \
            == GAME_OVER_STAT_FONT_SIZE

    def test_the_block_should_fit_the_smallest_window_the_game_allows(
            self, game_over_state):
        # GIVEN the smallest window the resize handler accepts, and the death
        # message this screen can also be asked to show, THEN the size the
        # screen picks actually fits. This is the constraint the HUD does not
        # have - Game Over cannot hide itself when the window is small:
        size = game_over_state._stat_font_size(MIN_WINDOW_WIDTH,
                                               MIN_WINDOW_HEIGHT)

        assert size >= GAME_OVER_STAT_MIN_FONT_SIZE
        assert game_over_state._block_fits(size, MIN_WINDOW_WIDTH,
                                           MIN_WINDOW_HEIGHT)

    def test_the_smallest_window_should_not_need_the_stat_font_floor(
            self, game_over_state):
        # GIVEN the minimum window, THEN the report gets its preferred font:
        # under the old 400x300 minimum this screen paid 7 points of font size
        # for the privilege of showing eight stat lines, which is the crowding
        # the minimum was raised against. Pinning the headroom, so a future
        # ninth stat line or a lowered floor is noticed here rather than on a
        # player's screen:
        assert game_over_state._stat_font_size(MIN_WINDOW_WIDTH,
                                               MIN_WINDOW_HEIGHT) \
            == GAME_OVER_STAT_FONT_SIZE

    def test_the_stat_font_should_never_go_below_its_floor(self,
                                                           game_over_state):
        # GIVEN a window smaller than the game's own minimum (only reachable by
        # fighting the resize clamp), THEN the shrink stops at the floor: the
        # block may overflow, but the screen never renders 6 pt text the way a
        # missing floor would allow:
        assert game_over_state._stat_font_size(320, 240) \
            == GAME_OVER_STAT_MIN_FONT_SIZE

    def test_only_the_report_lines_should_shrink(self, game_over_state):
        # GIVEN a window squeezed below the game's own minimum, THEN the
        # heading keeps HEADING_FONT_SIZE and the hints keep BODY_FONT_SIZE:
        # the lines issue #9 ADDED pay for the small window, not the text that
        # was already on the screen:
        size = game_over_state._stat_font_size(*SQUEEZED_WINDOW)
        lines = game_over_state._lines(size)

        assert size < GAME_OVER_STAT_FONT_SIZE
        assert lines[0][1] == HEADING_FONT_SIZE                  # GAME OVER
        assert lines[-2][1] == BODY_FONT_SIZE                    # restart hint
        assert lines[-1][1] == BODY_FONT_SIZE                    # exit hint
        assert [line_size for _t, line_size, _c in lines[2:-2]] \
            == [size] * 8

    def test_the_measured_block_should_be_what_actually_gets_drawn(
            self, game_over_state, surface):
        # GIVEN the block drawn on a real surface, THEN its painted height
        # agrees with the measurement the fit check used - the reason the
        # screen asks font_manager for its row heights instead of deriving its
        # own metric:
        size = game_over_state._stat_font_size(800, 600)
        lines = game_over_state._lines(size)

        game_over_state.draw(surface)
        _width, painted_height = painted_span(surface)

        assert painted_height <= block_height(s for _, s, _ in lines)

    def test_a_report_less_game_over_should_still_draw_its_heading_and_hints(
            self, fake_app, surface):
        # GIVEN a Game Over asked for by a mode that had no run to report, THEN
        # the screen is the pre-issue one: heading, message, hints, and no stat
        # lines. Pinning the None branch rather than trusting it to stay dead:
        state = GameOverState(fake_app, "You flew into that on purpose.",
                              None)

        lines = state._lines(GAME_OVER_STAT_FONT_SIZE)

        assert [text for text, _size, _color in lines] == [
            GameOverState.HEADING,
            "You flew into that on purpose.",
            GameOverState.RESTART_HINT,
            GameOverState.EXIT_HINT,
        ]

    def test_the_whole_block_should_stay_inside_the_minimal_window(
            self, game_over_state):
        # GIVEN the smallest window drawn for real, THEN every painted pixel is
        # inside it - the end-to-end version of the fit check, on the surface
        # the game would actually blit to:
        screen = pygame.Surface((MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT))

        game_over_state.draw(screen)

        _width, painted_height = painted_span(screen)
        assert painted_height <= MIN_WINDOW_HEIGHT
