"""The heads-up display: what it prints, where, and when it refuses to.

Spec: SuperAsteroids2.md -> "Heads-up display", plus issue #2's weapon table.
The HUD is Game-Mode-only, is composited on one transparent panel, is hidden
when the window is too small to hold it, and keeps its "Fuel:" bar as the LAST
line always. Its weapon table shows one row per arsenal SLOT - every weapon type
in the game, earned or not - so these tests also pin the panel's HEIGHT, which
is derived from that row count instead of being a constant.

These paint into a real surface (the dummy driver is enough) rather than mocking
pygame, because "did it draw at all, and did it stay inside its panel" is the
whole contract. Colors are matched loosely on purpose: the whole panel is
composited at HUD_ALPHA, so no shipped palette color ever lands on a pixel
exactly.
"""

from dataclasses import replace

import pytest
import pygame

from superasteroids.constants import (
    CYAN,
    FUEL_BAR_FG,
    HUD_ACTIVE_WEAPON_BORDER_COLOR,
    HUD_ALPHA,
    HUD_BORDER_WIDTH,
    HUD_CHARGE_BAR_BG,
    HUD_CHARGE_BAR_HEIGHT,
    HUD_LINE_SPACING,
    HUD_MARGIN,
    HUD_MIN_FONT_SIZE,
    HUD_TEXT_PADDING,
    HUD_WEAPON_POWER_WIDTH,
    HUD_WEAPON_ROW_SPACING,
    HUD_WIDTH,
    MIN_WINDOW_HEIGHT,
    MIN_WINDOW_WIDTH,
    RED,
    WHITE,
)
from superasteroids.hud import (
    WEAPON_ROW_BAR_WIDTH,
    WEAPON_ROW_BAR_X,
    WEAPON_ROW_POWER_X,
    HudData,
    WeaponSlotStatus,
    _format_game_time,
    draw_game_hud,
    hud_panel_height,
)
from superasteroids.weapons import WEAPON_TYPES, weapon_class


def _slot(name, equipped=True, is_active=False, power_level=1,
          label_color=None, charge_fraction=None):
    """One weapon row, defaulted to "earned, level 1, charge bar per its type"
    so every test spells out only the part it is about."""
    charged = weapon_class(name).CHARGED
    return WeaponSlotStatus(
        hotkey=WEAPON_TYPES.index(name) + 1,
        name=name,
        equipped=equipped,
        is_active=is_active,
        power_level=power_level if equipped else None,
        label_color=(label_color if label_color is not None
                     else weapon_class(name).LABEL_COLOR if equipped else None),
        charged=charged,
        charge_fraction=charge_fraction if equipped else None,
    )


def _rows(**changes):
    """The six rows of a partly-earned arsenal, with per-weapon overrides:
    ``_rows(Shield=dict(equipped=False))``."""
    rows = [_slot(name) for name in WEAPON_TYPES]
    for name, changes_for_name in changes.items():
        rows = [replace(row, **changes_for_name) if row.name == name else row
                for row in rows]
    return tuple(rows)


def _data(**overrides):
    """A plausible HUD frame: a mid-game run with every weapon earned, the
    laser drawn at half charge, and half a tank of fuel."""
    values = dict(
        level=3,
        shots_fired=42,
        hits=21,
        hit_rate_text="50.0%",
        nickname="Sharpshooter",
        sound_on=True,
        game_time_seconds=95,
        weapon_slots=_rows(Cannon=dict(charge_fraction=None),
                           Laser=dict(is_active=True, power_level=2,
                                      charge_fraction=0.5),
                           Shield=dict(power_level=3, charge_fraction=1.0),
                           **{"Shrapnel mines": dict(charge_fraction=None),
                              "Gravity wells": dict(charge_fraction=None),
                              "Homing missiles": dict(charge_fraction=None)}),
        fuel_fraction=0.5,
    )
    values.update(overrides)
    return HudData(**values)


def _screen(data, size=(HUD_WIDTH + 2 * HUD_MARGIN, 0)):
    """A surface just big enough for the panel (plus margins), so the pixel
    loops below stay small."""
    width = size[0]
    height = size[1] or hud_panel_height(data) + 2 * HUD_MARGIN
    return pygame.Surface((width, height))


def _painted_pixels(surface):
    return sum(1 for x in range(surface.get_width())
               for y in range(surface.get_height())
               if surface.get_at((x, y))[:3] != (0, 0, 0))


def _pixels_matching(surface, predicate):
    """(x, y) of every pixel in the panel's column the predicate accepts."""
    left = surface.get_width() - HUD_MARGIN - HUD_WIDTH
    return {(x, y)
            for y in range(surface.get_height())
            for x in range(left, left + HUD_WIDTH)
            if predicate(surface.get_at((x, y)))}


def _on_panel(color):
    """What ``color`` actually lands on the screen as.

    The whole panel is composited at HUD_ALPHA over the (black) play field, so
    NO palette color ever appears at full strength - a HUD test that looks for
    WHITE looks for gray and concludes the HUD is broken.
    """
    return tuple(round(channel * HUD_ALPHA / 255) for channel in color)


def _near(color, tolerance=60):
    target = _on_panel(color)

    def matches(pixel):
        return all(abs(pixel[channel] - target[channel]) <= tolerance
                   for channel in range(3))
    return matches


def _row_top(data, index):
    """The screen y of the top of weapon row ``index``.

    Derived from the bottom rather than the top: the weapon table is the block
    of rows directly above the always-last fuel line, and ``hud_panel_height``
    is public, so this does not have to know how many stat lines there are.
    """
    table_bottom = (HUD_MARGIN + hud_panel_height(data)
                    - HUD_TEXT_PADDING - HUD_LINE_SPACING)
    return table_bottom - (len(data.weapon_slots) - index) * HUD_WEAPON_ROW_SPACING


def _panel_left(surface=None):
    """The panel's own x origin: it hangs off the right edge of the screen."""
    width = (HUD_WIDTH + 2 * HUD_MARGIN if surface is None
             else surface.get_width())
    return width - HUD_MARGIN - HUD_WIDTH


def _bar_sample(data, index):
    """A point in the middle of where row ``index``'s charge bar lives (on a
    surface built by ``_screen``, which is the only size these samples solve
    for)."""
    return (_panel_left() + WEAPON_ROW_BAR_X + WEAPON_ROW_BAR_WIDTH // 2,
            _row_top(data, index) + HUD_WEAPON_ROW_SPACING // 2)


def _brightness(screen):
    """Total channel value over the panel. A drained trough and a filled bar both
    paint PIXELS, so pixel counts cannot tell a meter apart - brightness can."""
    return sum(sum(screen.get_at((x, y))[:3])
               for x in range(screen.get_width())
               for y in range(screen.get_height()))


class TestPanelPlacement:
    def test_the_panel_should_hang_in_the_top_right_corner(self, surface):
        # GIVEN an 800x600 screen, THEN the HUD's cyan border occupies the
        # HUD_WIDTH-wide panel inset by HUD_MARGIN from the top-right corner -
        # and the left half of the screen is untouched, because the HUD must
        # never cover the play field it reports on:
        data = _data()
        draw_game_hud(surface, data)
        right = surface.get_width() - HUD_MARGIN
        top = HUD_MARGIN
        border = surface.get_at((right - 1,
                                 top + hud_panel_height(data) // 2))
        assert border[3] > 0 or border[:3] != (0, 0, 0), "no right border"
        assert surface.get_at((0, 0))[:3] == (0, 0, 0)
        assert surface.get_at((200, 300))[:3] == (0, 0, 0)

    def test_a_window_too_narrow_for_the_panel_should_hide_it(self):
        # GIVEN a window one pixel narrower than the panel plus its margins,
        # THEN the HUD draws NOTHING at all. The spec's answer to "the HUD does
        # not fit" is to drop it rather than overlap the game or clip the text:
        data = _data()
        narrow = HUD_WIDTH + 2 * HUD_MARGIN - 1
        screen = pygame.Surface((narrow,
                                 hud_panel_height(data) + 2 * HUD_MARGIN))
        draw_game_hud(screen, data)
        assert _painted_pixels(screen) == 0

    def test_a_window_too_short_for_the_panel_should_hide_it_too(self):
        # GIVEN a window one pixel shorter than the panel needs, THEN again
        # nothing is painted. The panel's height comes from the weapon-row count
        # (issue #2), so this measures the panel the data asks for rather than
        # trusting a constant:
        data = _data()
        short = hud_panel_height(data) + 2 * HUD_MARGIN - 1
        screen = pygame.Surface((HUD_WIDTH + 2 * HUD_MARGIN, short))
        draw_game_hud(screen, data)
        assert _painted_pixels(screen) == 0

    def test_the_smallest_window_that_fits_should_show_everything(self):
        # GIVEN a window exactly wide and tall enough, THEN the panel is painted
        # (the boundary is inclusive). Pinning the boundary because a `<` versus
        # `<=` slip here makes the HUD vanish at exactly the size the resize
        # clamp allows:
        data = _data()
        screen = pygame.Surface((HUD_WIDTH + 2 * HUD_MARGIN,
                                 hud_panel_height(data) + 2 * HUD_MARGIN))
        draw_game_hud(screen, data)
        assert _painted_pixels(screen) > 0

    def test_the_panel_should_still_fit_the_smallest_window_the_game_allows(
            self):
        # GIVEN the smallest window the app accepts, THEN the weapon table still
        # fits. This is the regression test for "six weapon rows made the panel
        # too tall to ever be shown at all" - the weapon rows are deliberately
        # tighter than the stat lines so the arsenal survives MIN_WINDOW_HEIGHT:
        data = _data()
        screen = pygame.Surface((MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT))
        draw_game_hud(screen, data)
        assert _painted_pixels(screen) > 0
        assert hud_panel_height(data) + 2 * HUD_MARGIN <= MIN_WINDOW_HEIGHT

    def test_the_panel_height_should_grow_by_one_row_per_weapon_slot(self):
        # GIVEN one extra weapon row, THEN the panel is exactly one row taller:
        # height is derived from the arsenal, so a seventh weapon grows the panel
        # (and the "too small" rule above measures the same number) instead of
        # pushing the fuel line out of the bottom:
        data = _data()
        one_more = _data(weapon_slots=data.weapon_slots + (_slot(
            WEAPON_TYPES[-1], power_level=1),))
        assert (hud_panel_height(one_more) - hud_panel_height(data)
                == HUD_WEAPON_ROW_SPACING)

    def test_the_panel_should_be_translucent_not_opaque(self, surface):
        # GIVEN a bright background behind the panel, THEN the pixels the HUD
        # paints keep some of the background: the whole panel is composited at
        # HUD_ALPHA (153, about 60%), so the game stays readable underneath it
        # (spec: "semi-transparent"). An opaque HUD would hide rocks:
        data = _data()
        background = pygame.Surface((surface.get_width(),
                                     surface.get_height()))
        background.fill((255, 255, 255))
        draw_game_hud(background, data)
        # The panel's cyan border, blended over white, is neither pure cyan nor
        # pure white:
        right = background.get_width() - HUD_MARGIN
        pixel = background.get_at(
            (right - 1, HUD_MARGIN + hud_panel_height(data) // 2))[:3]
        assert pixel != CYAN
        assert pixel != (255, 255, 255)
        assert sum(pixel) < 3 * 255
        assert HUD_ALPHA == 153


class TestWeaponTable:
    def test_every_weapon_slot_should_get_a_row_whether_earned_or_not(self):
        # GIVEN one frame with the whole arsenal earned and one with nothing but
        # the starting cannon, THEN both panels are the SAME height: rows are
        # never added or removed, so a pickup cannot make the fuel line (or
        # anything else) jump down the screen (issue #2's "show everything"):
        earned = _data()
        unearned = _data(weapon_slots=_rows(
            **{name: dict(equipped=False, power_level=None,
                          label_color=None, charge_fraction=None)
               for name in WEAPON_TYPES if name != "Cannon"}))
        assert hud_panel_height(earned) == hud_panel_height(unearned)
        full = _screen(unearned)
        draw_game_hud(full, unearned)
        assert _painted_pixels(full) > 0, "grayed-out rows drew nothing"

    def test_the_active_weapon_row_should_be_framed_and_the_others_not(self):
        # GIVEN the laser in hand versus the shield in hand, THEN the panel gains
        # white frame pixels EITHER way (one row is always framed) and the frame
        # is in a different place - i.e. the highlight really marks exactly one
        # row and moves with the weapon in hand (issue #2's proposal):
        rows = _rows(Laser=dict(is_active=True, charge_fraction=0.5),
                     Shield=dict(charge_fraction=1.0))
        laser_in_hand = _data(weapon_slots=rows)
        shield_in_hand = _data(weapon_slots=_rows(
            Laser=dict(is_active=False, charge_fraction=0.5),
            Shield=dict(is_active=True, charge_fraction=1.0)))
        first, second = _screen(laser_in_hand), _screen(shield_in_hand)
        draw_game_hud(first, laser_in_hand)
        draw_game_hud(second, shield_in_hand)

        def frame_rows(data, screen):
            """The y values inside the weapon table painted in the frame color.
            (The stat lines above the table are white text too, so the search is
            cut off at the top of the table.)"""
            matches = _near(HUD_ACTIVE_WEAPON_BORDER_COLOR, tolerance=12)
            left = screen.get_width() - HUD_MARGIN - HUD_WIDTH
            # The frame is drawn a couple of px outside the row itself, so the
            # search box starts a little above row 0 (and stops above the fuel
            # line, whose white label is the same color):
            table_top = _row_top(data, 0) - 4
            table_bottom = (_row_top(data, len(data.weapon_slots) - 1)
                            + HUD_WEAPON_ROW_SPACING)
            return {y
                    for y in range(table_top, table_bottom)
                    for x in range(left, left + HUD_WIDTH)
                    if matches(screen.get_at((x, y)))}

        first_rows = frame_rows(laser_in_hand, first)
        second_rows = frame_rows(shield_in_hand, second)
        # A row-high frame (its top and bottom edges), one per frame, that moved
        # when the weapon in hand moved:
        assert max(first_rows) - min(first_rows) <= HUD_WEAPON_ROW_SPACING, \
            "the frame is taller than one row"
        assert max(second_rows) - min(second_rows) <= HUD_WEAPON_ROW_SPACING
        assert first_rows and second_rows, "no frame painted"
        assert first_rows != second_rows, "the frame did not move"
        assert HUD_ACTIVE_WEAPON_BORDER_COLOR == WHITE
        # And only ONE row is framed: the laser's row in the first frame...
        laser_row = WEAPON_TYPES.index("Laser")
        assert min(first_rows) in range(_row_top(laser_in_hand, laser_row) - 4,
                                        _row_top(laser_in_hand, laser_row) + 4)

    def test_only_the_charged_weapon_rows_should_get_a_bar(self):
        # GIVEN every weapon earned, THEN there is something painted in the bar
        # column of every CHARGED row (the laser and the shield - spec) and
        # NOTHING in that column of the other four. Sampling the column per row
        # is how "four rows have no bar at all" gets told apart from "four rows
        # have empty bars":
        data = _data()
        screen = _screen(data)
        draw_game_hud(screen, data)
        charged = [index for index, row in enumerate(data.weapon_slots)
                   if row.charged]
        uncharged = [index for index, row in enumerate(data.weapon_slots)
                     if not row.charged]
        assert [WEAPON_TYPES[index] for index in charged] == [
            "Laser", "Shield"]  # spelled out: a silent deletion fails here
        for index in charged:
            assert screen.get_at(_bar_sample(data, index))[:3] != (0, 0, 0), \
                f"{WEAPON_TYPES[index]} has no charge bar"
        for index in uncharged:
            assert screen.get_at(_bar_sample(data, index))[:3] == (0, 0, 0), \
                f"{WEAPON_TYPES[index]} grew a charge bar out of nowhere"

    def test_an_unearned_charged_row_should_still_reserve_its_bar(self):
        # GIVEN an arsenal where only the starting cannon is earned, THEN the
        # laser and shield rows still paint their (empty) troughs: the rows are
        # permanent, so a first pickup cannot make the table reshuffle:
        data = _data(weapon_slots=_rows(
            **{name: dict(equipped=False, power_level=None, label_color=None,
                          charge_fraction=None)
               for name in WEAPON_TYPES if name != "Cannon"}))
        screen = _screen(data)
        draw_game_hud(screen, data)
        for index, row in enumerate(data.weapon_slots):
            sample = screen.get_at(_bar_sample(data, index))[:3]
            if row.charged:
                assert sample == _on_panel(HUD_CHARGE_BAR_BG), \
                    f"{row.name} lost its trough"
            else:
                assert sample == (0, 0, 0)

    def test_a_full_meter_should_paint_the_row_in_the_weapons_own_color(self):
        # GIVEN a fully charged shield row, THEN the middle of its bar is the
        # shield's red, and with the meter drained the same point is the trough's
        # dark gray. The fill colour comes from the weapon, so the HUD and the
        # powerup icon can never disagree about which row is which:
        full = _data(weapon_slots=_rows(Shield=dict(charge_fraction=1.0)))
        empty = _data(weapon_slots=_rows(Shield=dict(charge_fraction=0.0)))
        full_screen, empty_screen = _screen(full), _screen(empty)
        draw_game_hud(full_screen, full)
        draw_game_hud(empty_screen, empty)
        shield_index = WEAPON_TYPES.index("Shield")
        point = _bar_sample(full, shield_index)
        assert full_screen.get_at(point)[:3] == _on_panel(RED)
        assert empty_screen.get_at(point)[:3] == _on_panel(HUD_CHARGE_BAR_BG)

    def test_a_charge_fill_should_appear_only_while_a_meter_has_charge(self):
        # GIVEN the same table with full meters and with drained ones, THEN the
        # full one paints strictly more pixels: the troughs are identical and the
        # FILLS are the difference (a charge bar that drew itself full no matter
        # what would paint the same pixels both times):
        full = _data(weapon_slots=_rows(Laser=dict(charge_fraction=1.0),
                                        Shield=dict(charge_fraction=1.0),
                                        Cannon=dict(power_level=5),
                                        **{"Shrapnel mines": dict(power_level=5),
                                           "Gravity wells": dict(power_level=5),
                                           "Homing missiles": dict(
                                               power_level=5)}))
        empty = _data(weapon_slots=_rows(Laser=dict(charge_fraction=0.0),
                                         Shield=dict(charge_fraction=0.0),
                                         Cannon=dict(power_level=5),
                                         **{"Shrapnel mines": dict(
                                             power_level=5),
                                            "Gravity wells": dict(
                                                power_level=5),
                                            "Homing missiles": dict(
                                                power_level=5)}))
        full_screen, empty_screen = _screen(full), _screen(empty)
        draw_game_hud(full_screen, full)
        draw_game_hud(empty_screen, empty)
        assert _brightness(full_screen) > _brightness(empty_screen)

    def test_only_earned_rows_should_show_a_power_level(self):
        # GIVEN three weapons earned and three never touched, THEN the power
        # column has ink in it for the earned rows and is empty for the rest:
        # a grayed-out row says "nothing yet", not "level 1 that you lost".
        data = _data(weapon_slots=_rows(
            **{name: dict(equipped=False, power_level=None, label_color=None,
                          charge_fraction=None)
               for name in WEAPON_TYPES
               if name not in ("Cannon", "Laser", "Shield")}))
        screen = _screen(data)
        draw_game_hud(screen, data)
        for index, row in enumerate(data.weapon_slots):
            column = [
                screen.get_at((x, y))[:3]
                for y in range(_row_top(data, index),
                               _row_top(data, index) + HUD_WEAPON_ROW_SPACING)
                for x in range(_panel_left(screen) + WEAPON_ROW_POWER_X,
                               _panel_left(screen) + WEAPON_ROW_POWER_X
                               + HUD_WEAPON_POWER_WIDTH)]
            painted = any(pixel != (0, 0, 0) for pixel in column)
            assert painted == row.equipped, row.name

    def test_an_empty_charge_bar_should_still_paint_its_trough(self):
        # GIVEN an earned laser and shield with completely drained meters, THEN
        # both troughs are still painted: a bar that vanished at zero would take
        # away the one clue about why the beam will not fire:
        data = _data(weapon_slots=_rows(Laser=dict(charge_fraction=0.0),
                                        Shield=dict(charge_fraction=0.0)))
        screen = _screen(data)
        draw_game_hud(screen, data)
        trough = _on_panel(HUD_CHARGE_BAR_BG)
        for name in ("Laser", "Shield"):
            assert screen.get_at(_bar_sample(data, WEAPON_TYPES.index(name)))[
                :3] == trough, f"{name}'s drained bar vanished"

    def test_a_charge_fraction_outside_zero_to_one_should_be_clamped(self):
        # GIVEN a nonsense charge of 5.0, THEN its row paints exactly like a full
        # bar instead of overrunning the panel. A weapon's meter cannot actually
        # exceed its max, but the HUD is the last place that would notice:
        sane = _data(weapon_slots=_rows(Laser=dict(charge_fraction=1.0)))
        crazy = _data(weapon_slots=_rows(Laser=dict(charge_fraction=5.0)))
        sane_screen, crazy_screen = _screen(sane), _screen(crazy)
        draw_game_hud(sane_screen, sane)
        draw_game_hud(crazy_screen, crazy)
        assert _painted_pixels(crazy_screen) == _painted_pixels(sane_screen)

    def test_nothing_should_escape_the_panel(self):
        # GIVEN the full arsenal, THEN every painted pixel is inside the panel's
        # own box. The weapon table is the widest thing the HUD draws (a name
        # like "6 Homing missiles" beside a charge bar), so this is where column
        # widths that do not add up would show up - the long names are exactly
        # why the label column shrinks its FONT rather than the bar:
        data = _data()
        screen = pygame.Surface((HUD_WIDTH + 2 * HUD_MARGIN,
                                 hud_panel_height(data) + 2 * HUD_MARGIN))
        draw_game_hud(screen, data)
        left = screen.get_width() - HUD_MARGIN - HUD_WIDTH
        top = HUD_MARGIN
        outside = [
            (x, y) for y in range(screen.get_height())
            for x in range(screen.get_width())
            if screen.get_at((x, y))[:3] != (0, 0, 0)
            and not (left - HUD_BORDER_WIDTH <= x
                     <= left + HUD_WIDTH + HUD_BORDER_WIDTH
                     and top - HUD_BORDER_WIDTH <= y
                     <= top + hud_panel_height(data) + HUD_BORDER_WIDTH)]
        assert not outside, f"HUD painted {len(outside)} pixels outside itself"


class TestLines:
    def test_the_fuel_bar_should_be_the_last_line(self):
        # GIVEN a full tank, THEN the fuel green appears in the LAST line slot
        # of the panel and nowhere above it (spec: "Fuel:" is always the last
        # line of the HUD, and since issue #2 it sits below the weapon table):
        data = _data(fuel_fraction=1.0)
        screen = _screen(data)
        draw_game_hud(screen, data)

        def greenish(pixel):
            return pixel[1] > 100 and 2 * pixel[0] < pixel[1] \
                and 2 * pixel[2] < pixel[1]

        pixels = _pixels_matching(screen, greenish)
        assert pixels, "no fuel bar painted at all"
        panel_bottom = HUD_MARGIN + hud_panel_height(data)
        last_line_top = panel_bottom - HUD_TEXT_PADDING - HUD_LINE_SPACING
        in_last_line = {y for _x, y in pixels if y > last_line_top}
        # The bar itself (all of its rows) lives in the panel's LAST line slot,
        # and nothing green does anything below it:
        assert in_last_line, "the fuel bar is not in the last line slot"
        assert len(in_last_line) >= HUD_CHARGE_BAR_HEIGHT - 2
        assert max(y for _x, y in pixels) <= panel_bottom - HUD_TEXT_PADDING
        assert FUEL_BAR_FG == (0, 255, 0)

    def test_an_empty_tank_should_still_paint_the_bar_frame(self):
        # GIVEN fuel_fraction 0.0, THEN the fuel line still exists (its label and
        # the dark trough) even though nothing of the fill is drawn:
        data = _data(fuel_fraction=0.0)
        screen = _screen(data)
        draw_game_hud(screen, data)
        assert _painted_pixels(screen) > 0

    def test_a_fuel_fraction_outside_zero_to_one_should_be_clamped(self):
        # GIVEN a nonsense fraction of 5.0, THEN the drawing is identical to a
        # full bar instead of overrunning the panel:
        sane, crazy = _data(fuel_fraction=1.0), _data(fuel_fraction=5.0)
        sane_screen, crazy_screen = _screen(sane), _screen(crazy)
        draw_game_hud(sane_screen, sane)
        draw_game_hud(crazy_screen, crazy)
        assert _painted_pixels(crazy_screen) == _painted_pixels(sane_screen)

    def test_the_sound_line_should_read_on_or_off(self):
        # GIVEN the sound switch off, THEN the panel still paints (the line flips
        # to "Off"), i.e. a muted game does not lose its HUD:
        data = _data(sound_on=False)
        screen = _screen(data)
        draw_game_hud(screen, data)
        assert _painted_pixels(screen) > 0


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
        # steps the font size down until the line fits (spec: "font size scales
        # to fit"), down to the constants' minimum:
        draw_game_hud(surface, _data(nickname="Supercalifragilisticexpialidocious"
                                              " Extra Long"))
        left_of_panel = surface.get_width() - HUD_WIDTH - HUD_MARGIN - 5
        assert not any(
            surface.get_at((x, y))[:3] != (0, 0, 0)
            for x in range(0, max(0, left_of_panel))
            for y in range(0, surface.get_height())), "HUD text escaped left"
        assert HUD_MIN_FONT_SIZE == 10

    def test_an_unknown_weapon_color_should_still_be_printed(self, surface):
        # GIVEN a weapon colour the palette does not know about, THEN the HUD
        # paints it anyway. The HUD takes its colours from the weapon object, so
        # a new weapon cannot make the panel disappear just because nobody added
        # it to a lookup:
        draw_game_hud(surface, _data(weapon_slots=_rows(
            **{"Gravity wells": dict(label_color=(255, 0, 255))})))
        assert _painted_pixels(surface) > 0
