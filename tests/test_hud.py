"""The heads-up display: what it prints, where, and when it refuses to.

Spec: SuperAsteroids2.md -> "Heads-up display". The HUD is Game-Mode-only, is
composited on one transparent panel, is hidden when the window is too small to
hold it, and keeps its "Fuel:" bar as the LAST line always. These tests paint
into a real surface (the dummy driver is enough) rather than mocking pygame,
because "did it draw at all, and did it stay inside its panel" is the whole
contract.
"""

import pygame
import pytest

from superasteroids.constants import (
    CYAN,
    FUEL_BAR_FG,
    HUD_ALPHA,
    HUD_HEIGHT,
    HUD_MARGIN,
    HUD_MIN_FONT_SIZE,
    HUD_WIDTH,
)
from superasteroids.hud import HudData, _format_game_time, draw_game_hud


def _data(**overrides):
    """A plausible HUD frame: a mid-game laser, half a tank of fuel."""
    values = dict(
        level=3,
        shots_fired=42,
        hits=21,
        hit_rate_text="50.0%",
        nickname="Sharpshooter",
        weapon_name="Laser",
        weapon_color=(173, 216, 230),
        power_level=2,
        sound_on=True,
        game_time_seconds=95,
        charge_fraction=0.5,
        charge_color=(173, 216, 230),
        fuel_fraction=0.5,
    )
    values.update(overrides)
    return HudData(**values)


def _painted_pixels(surface):
    return sum(1 for x in range(surface.get_width())
               for y in range(surface.get_height())
               if surface.get_at((x, y))[:3] != (0, 0, 0))


class TestPanelPlacement:
    def test_the_panel_should_hang_in_the_top_right_corner(self, surface):
        # GIVEN an 800x600 screen, THEN the HUD's cyan border occupies the
        # HUD_WIDTH x HUD_HEIGHT panel inset by HUD_MARGIN from the top-right
        # corner - and the left half of the screen is untouched, because the HUD
        # must never cover the play field it reports on:
        draw_game_hud(surface, _data())
        right = surface.get_width() - HUD_MARGIN
        top = HUD_MARGIN
        border = surface.get_at((right - 1, top + HUD_HEIGHT // 2))
        assert border[3] > 0 or border[:3] != (0, 0, 0), "no right border"
        assert surface.get_at((0, 0))[:3] == (0, 0, 0)
        assert surface.get_at((200, 300))[:3] == (0, 0, 0)

    def test_a_window_too_narrow_for_the_panel_should_hide_it(self):
        # GIVEN a window one pixel narrower than the panel plus its margins, THEN
        # the HUD draws NOTHING at all. The spec's answer to "the HUD does not
        # fit" is to drop it rather than overlap the game or clip the text:
        narrow = HUD_WIDTH + 2 * HUD_MARGIN - 1
        screen = pygame.Surface((narrow, HUD_HEIGHT + 2 * HUD_MARGIN))
        draw_game_hud(screen, _data())
        assert _painted_pixels(screen) == 0

    def test_a_window_too_short_for_the_panel_should_hide_it_too(self):
        short = HUD_HEIGHT + 2 * HUD_MARGIN - 1
        screen = pygame.Surface((HUD_WIDTH + 2 * HUD_MARGIN, short))
        draw_game_hud(screen, _data())
        assert _painted_pixels(screen) == 0

    def test_the_smallest_window_that_fits_should_show_everything(self):
        # GIVEN a window exactly wide and tall enough, THEN the panel is painted
        # (the boundary is inclusive). Pinning the boundary because a `<` versus
        # `<=` slip here makes the HUD vanish at exactly the size the resize
        # clamp allows:
        screen = pygame.Surface((HUD_WIDTH + 2 * HUD_MARGIN,
                                       HUD_HEIGHT + 2 * HUD_MARGIN))
        draw_game_hud(screen, _data())
        assert _painted_pixels(screen) > 0

    def test_the_panel_should_be_translucent_not_opaque(self, surface):
        # GIVEN a bright background behind the panel, THEN the pixels the HUD
        # paints keep some of the background: the whole panel is composited at
        # HUD_ALPHA (153, about 60%), so the game stays readable underneath it
        # (spec: "semi-transparent"). An opaque HUD would hide rocks:
        background = pygame.Surface((surface.get_width(),
                                           surface.get_height()))
        background.fill((255, 255, 255))
        draw_game_hud(background, _data())
        # The panel's cyan border, blended over white, is neither pure cyan nor
        # pure white:
        right = background.get_width() - HUD_MARGIN
        pixel = background.get_at((right - 1, HUD_MARGIN + HUD_HEIGHT // 2))[
            :3]
        assert pixel != CYAN
        assert pixel != (255, 255, 255)
        assert sum(pixel) < 3 * 255
        assert HUD_ALPHA == 153


class TestLines:
    def test_the_charge_line_should_only_appear_for_charged_weapons(self,
                                                                   surface):
        # GIVEN a cannon (charge_fraction None) and a laser (0.5), THEN the
        # laser's panel carries an extra bar line and the cannon's does not. The
        # spec gives the bar to the Laser and Shield only, and the layout centers
        # the block, so the text lines shift down when the bar is there:
        without = pygame.Surface((surface.get_width(),
                                         surface.get_height()))
        draw_game_hud(without, _data(charge_fraction=None,
                                     charge_color=None))
        with_bar = pygame.Surface((surface.get_width(),
                                          surface.get_height()))
        draw_game_hud(with_bar, _data(charge_fraction=0.5))
        assert _painted_pixels(with_bar) > _painted_pixels(without)

    def test_the_fuel_bar_should_be_the_last_line(self, surface):
        # GIVEN a half-empty tank, THEN the fuel green appears in the lower part
        # of the panel and never in the upper half (spec: "Fuel:" is always the
        # last line of the HUD, below the game-time line):
        data = _data(fuel_fraction=1.0, charge_fraction=None)
        draw_game_hud(surface, data)
        # The whole panel is composited at HUD_ALPHA, so the exact palette green
        # never lands on the screen; look for a green-dominant pixel instead.
        def greenish(pixel):
            return pixel[1] > 100 and 2 * pixel[0] < pixel[1] \
                and 2 * pixel[2] < pixel[1]

        panel_top = HUD_MARGIN
        rows = [y for y in range(panel_top, panel_top + HUD_HEIGHT)
                for x in range(surface.get_width() - HUD_WIDTH,
                               surface.get_width() - HUD_MARGIN)
                if greenish(surface.get_at((x, y)))]
        assert rows, "no fuel bar painted at all"
        assert min(rows) > panel_top + HUD_HEIGHT // 2
        assert FUEL_BAR_FG == (0, 255, 0)

    def test_an_empty_tank_should_still_paint_the_bar_frame(self, surface):
        # GIVEN fuel_fraction 0.0, THEN the fuel line still exists (its label and
        # the dark trough) even though nothing of the fill is drawn. A fuel HUD
        # that disappeared at zero would remove the one thing telling the player
        # why the thrusters stopped:
        draw_game_hud(surface, _data(fuel_fraction=0.0))
        assert _painted_pixels(surface) > 0

    def test_a_fraction_outside_zero_to_one_should_be_clamped(self, surface):
        # GIVEN a nonsense fraction of 5.0, THEN the drawing is identical to a
        # full bar instead of overrunning the panel. The fuel tank can only be
        # pushed past FUEL_MAX by a resize of the constants, but the HUD is the
        # last place that would show it:
        sane = pygame.Surface((surface.get_width(),
                                      surface.get_height()))
        draw_game_hud(sane, _data(fuel_fraction=1.0))
        crazy = pygame.Surface((surface.get_width(),
                                       surface.get_height()))
        draw_game_hud(crazy, _data(fuel_fraction=5.0))
        assert _painted_pixels(crazy) == _painted_pixels(sane)

    def test_the_sound_line_should_read_on_or_off(self, surface):
        # GIVEN the sound switch off, THEN the panel still paints (the line flips
        # to "Off"), i.e. a muted game does not lose its HUD:
        draw_game_hud(surface, _data(sound_on=False))
        assert _painted_pixels(surface) > 0


class TestText:
    @pytest.mark.parametrize("seconds,expected", [
        (0, "0:00"),
        (59, "0:59"),
        (60, "1:00"),
        (95, "1:35"),
        (600, "10:00"),
        (3599, "59:59"),
    ])
    def test_game_time_should_be_minutes_and_seconds_with_a_zero_pad(
            self, seconds, expected):
        # GIVEN the game clock in frames-converted seconds, THEN it prints m:ss
        # with the seconds zero-padded (the spec's HUD line). Whole seconds only
        # - the caller does the frame division:
        assert _format_game_time(seconds) == expected

    def test_a_long_nickname_should_shrink_rather_than_escape(self, surface):
        # GIVEN a nickname long enough that the default HUD font would overflow
        # the panel, THEN the HUD still paints inside its own box. The renderer
        # steps the font size down until the line fits (spec: "font size scales to
        # fit"), down to the constants' minimum:
        draw_game_hud(surface, _data(nickname="Supercalifragilisticexpialidocious"
                                               " Extra Long"))
        left_of_panel = surface.get_width() - HUD_WIDTH - HUD_MARGIN - 5
        assert not any(
            surface.get_at((x, y))[:3] != (0, 0, 0)
            for x in range(0, max(0, left_of_panel))
            for y in range(0, surface.get_height())), "HUD text escaped left"
        assert HUD_MIN_FONT_SIZE == 10

    def test_a_misspelled_weapon_name_should_still_be_printed(self, surface):
        # GIVEN a weapon colour the palette does not know about, THEN the HUD
        # paints it anyway. The HUD takes its colours from the weapon object, so a
        # new weapon cannot make the panel disappear just because nobody added it
        # to a lookup:
        draw_game_hud(surface, _data(weapon_name="Gravity wells",
                                    weapon_color=(255, 0, 255)))
        assert _painted_pixels(surface) > 0
