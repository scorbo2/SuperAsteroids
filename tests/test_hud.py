"""The heads-up display: what it prints, where, and when it refuses to.

Spec: SuperAsteroids2.md -> "Heads-up display", plus issue #6's four-row
weapon block. The HUD is Game-Mode-only, is composited on one transparent
panel, and is hidden when the window is too small to hold it; its weapon
block is FOUR rows whatever the arsenal holds - header, weapon in hand,
reserved charge line, and one icon per weapon type - it ENDS the panel (the
spec's "fuel line is always last" predates the icon row; see the fuel test
and docs/hud_redesign.md), and the panel's HEIGHT no longer depends on the
weapon count at all.

These paint into a real surface (the dummy driver is enough) rather than
mocking pygame, because "did it draw at all, and did it stay inside its
panel" is the whole contract. Colors are matched loosely on purpose: the
whole panel is composited at HUD_ALPHA, so no shipped palette color ever
lands on a pixel exactly (solid fills - bars, icons, frames - land at the
exact blended value, which `_on_panel` spells out).
"""

from dataclasses import replace

import pytest
import pygame

from superasteroids.constants import (
    FUEL_BAR_BG,
    FUEL_BAR_BG_CRITICAL,
    FUEL_BAR_BG_LOW,
    FUEL_BAR_FG,
    FUEL_BAR_FG_CRITICAL,
    FUEL_BAR_FG_LOW,
    FUEL_CRITICAL_FRACTION,
    FUEL_LOW_FRACTION,
    GRAY,
    HUD_ACTIVE_WEAPON_BORDER_COLOR,
    HUD_ALPHA,
    HUD_BORDER_WIDTH,
    HUD_CHARGE_BAR_BG,
    HUD_CHARGE_BAR_HEIGHT,
    HUD_FONT_SIZE,
    HUD_LINE_SPACING,
    HUD_MARGIN,
    HUD_MIN_FONT_SIZE,
    HUD_TEXT_PADDING,
    HUD_UNEARNED_ICON_COLOR,
    HUD_WEAPON_ICON_GAP,
    HUD_WEAPON_ICON_MAX_SIZE,
    HUD_WEAPON_ICON_ROW_HEIGHT,
    HUD_WIDTH,
    MIN_WINDOW_HEIGHT,
    MIN_WINDOW_WIDTH,
    POWERUP_COLORS,
    POWERUP_LETTERS,
    RED,
    WHITE,
)
from superasteroids.font_manager import get_font
from superasteroids.hud import (
    CurrentWeaponStatus,
    HudData,
    WeaponIconStatus,
    _format_game_time,
    _stat_lines,
    charge_bar_rect,
    draw_game_hud,
    fuel_bar_colors,
    hud_panel_height,
    weapon_icon_layout,
)
from superasteroids.weapons import WEAPON_TYPES, weapon_class


def _icon(name, acquired=True, is_active=False):
    """One icon of the row, defaulted to "acquired, not in hand" so every
    test spells out only the part it is about."""
    return WeaponIconStatus(
        hotkey=WEAPON_TYPES.index(name) + 1,
        name=name,
        letter=POWERUP_LETTERS[name],
        color=POWERUP_COLORS[name],
        acquired=acquired,
        is_active=is_active)


def _icon_row(active="Laser", unacquired=()):
    """The whole arsenal as icons, with the usual suspects overridden."""
    return tuple(_icon(name,
                       acquired=name not in unacquired,
                       is_active=name == active)
                 for name in WEAPON_TYPES)


def _weapon(name="Laser", power_level=2, charge_fraction=0.5,
            label_color=None):
    """The weapon-in-hand status, defaulted to the laser at half charge (the
    mid-game frame every test starts from)."""
    weapon_class(name)  # a name the catalogue does not know should fail HERE
    return CurrentWeaponStatus(
        hotkey=WEAPON_TYPES.index(name) + 1,
        name=name,
        power_level=power_level,
        label_color=(label_color if label_color is not None
                     else weapon_class(name).LABEL_COLOR),
        charged=weapon_class(name).CHARGED,
        charge_fraction=(charge_fraction
                         if weapon_class(name).CHARGED else None))


def _data(**overrides):
    """A plausible HUD frame: a mid-game run with every weapon earned, the
    laser in hand at half charge, and half a tank of fuel."""
    values = dict(
        level=3,
        shots_fired=42,
        hits=21,
        hit_rate_text="50.0%",
        nickname="Sharpshooter",
        sound_on=True,
        game_time_seconds=95,
        current_weapon=_weapon(),
        weapon_icons=_icon_row(),
        fuel_fraction=0.5,
    )
    values.update(overrides)
    return HudData(**values)


def _icons_only(count):
    """A frame whose arsenal has ``count`` synthetic weapon types - the
    shape a future weapon makes, without waiting for nine real ones."""
    return _data(weapon_icons=tuple(
        WeaponIconStatus(hotkey=index + 1, name=f"Weapon {index + 1}",
                         letter="W", color=RED, acquired=True,
                         is_active=index == 0)
        for index in range(count)))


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


def _on_panel(color):
    """What ``color`` actually lands on the screen as.

    The whole panel is composited at HUD_ALPHA over the (black) play field, so
    NO palette color ever appears at full strength - a HUD test that looks for
    WHITE looks for gray and concludes the HUD is broken.

    Compare with ``_near`` rather than ``==`` unless every channel lands on an
    exact multiple (WHITE and RED do; LIGHT_BLUE does not - SDL's blend
    dithers ±1 per pixel, which is exactly the kind of surprise a per-pixel
    equality assertion collects).
    """
    return tuple(round(channel * HUD_ALPHA / 255) for channel in color)


def _near(color, tolerance=60):
    target = _on_panel(color)

    def matches(pixel):
        return all(abs(pixel[channel] - target[channel]) <= tolerance
                   for channel in range(3))
    return matches


def _panel_point(data, point):
    """A point in panel coordinates (what ``weapon_icon_layout`` and
    ``charge_bar_rect`` answer in) as screen coordinates."""
    x, y = point
    return (int(x) + _panel_left(), int(y) + HUD_MARGIN)


def _panel_left(surface=None):
    """The panel's own x origin: it hangs off the right edge of the screen."""
    width = (HUD_WIDTH + 2 * HUD_MARGIN if surface is None
             else surface.get_width())
    return width - HUD_MARGIN - HUD_WIDTH


def _icons_top(data):
    """The panel-relative y of the icon row's top. Derived from the bottom:
    the weapon block ends the panel and the icon row is the block's last
    row, so this does not have to know how many stat or fuel lines sit
    above it."""
    return (hud_panel_height(data) - HUD_TEXT_PADDING
            - HUD_WEAPON_ICON_ROW_HEIGHT)


def _charge_fill_sample(data):
    """A point in the middle of the charge bar (on a surface built by
    ``_screen``, which is the only size these samples solve for)."""
    bar = charge_bar_rect(data)
    return _panel_point(data, (bar.centerx, bar.centery))


def _brightness(screen):
    """Total channel value over the panel. A drained trough and a filled bar
    both paint PIXELS, so pixel counts cannot tell a meter apart -
    brightness can."""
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
        # nothing is painted. The panel's height comes from its fixed row
        # inventory (issue #6), so this measures the panel the data asks for
        # rather than trusting a constant:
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
        # GIVEN the smallest window the app accepts, THEN the weapon block
        # still fits. This is the regression test for "the weapon rows grew
        # the panel too tall to ever be shown at all" - which is the exact
        # crowding issue #6 set out to end:
        data = _data()
        screen = pygame.Surface((MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT))
        draw_game_hud(screen, data)
        assert _painted_pixels(screen) > 0
        assert hud_panel_height(data) + 2 * HUD_MARGIN <= MIN_WINDOW_HEIGHT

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
        assert pixel != (0, 255, 255)
        assert pixel != (255, 255, 255)
        assert sum(pixel) < 3 * 255
        assert HUD_ALPHA == 153


class TestWeaponBlock:
    def test_the_block_should_keep_the_same_height_whatever_the_arsenal_holds(
            self):
        # GIVEN one frame with the whole arsenal earned and one with nothing but
        # the starting cannon, THEN both panels are the SAME height: rows and
        # icons are never added or removed, so a pickup cannot make the fuel
        # line (or anything else) jump down the screen:
        earned = _data()
        unearned = _data(weapon_icons=_icon_row(
            active="Cannon",
            unacquired=[name for name in WEAPON_TYPES if name != "Cannon"]))
        assert hud_panel_height(earned) == hud_panel_height(unearned)
        full = _screen(unearned)
        draw_game_hud(full, unearned)
        assert _painted_pixels(full) > 0, "grayed-out icons drew nothing"

    def test_the_panel_should_not_remeasure_itself_as_weapons_are_added(
            self):
        # GIVEN arsenals of three, seven and nine weapon types, THEN the panel
        # is the SAME height for all of them (issue #6's whole point: a new
        # weapon shrinks the icons, it does not grow the panel - replacing
        # issue #2's "one row taller per slot" rule):
        heights = {count: hud_panel_height(_icons_only(count))
                   for count in (3, len(WEAPON_TYPES), 9)}
        assert len(set(heights.values())) == 1, heights

    def test_the_icon_row_should_paint_every_type_acquired_or_not(self):
        # GIVEN an arsenal where only the Cannon and the Laser were earned,
        # THEN every weapon type has an icon painted in its slot: acquired
        # icons in the weapon's own colour, unacquired ones in the panel's
        # gray. The player counts icons to learn how many types exist (issue
        # #6's proposal), so an unearned type must never go missing:
        data = _data(weapon_icons=_icon_row(
            active="Laser",
            unacquired=[name for name in WEAPON_TYPES
                        if name not in ("Cannon", "Laser")]))
        screen = _screen(data)
        draw_game_hud(screen, data)
        diameter, centres = weapon_icon_layout(data)
        radius = diameter // 2
        for icon, centre in zip(data.weapon_icons, centres):
            sample = _panel_point(data, (centre[0],
                                         centre[1] + radius - 3))
            painted = screen.get_at(sample)[:3]
            # tolerance 2: enough for the blend's ±1 dither, far too tight to
            # confuse a weapon's colour with the unearned gray:
            expected = icon.color if icon.acquired else GRAY
            assert _near(expected, tolerance=2)(painted), (
                icon.name, painted, _on_panel(expected))
        assert HUD_UNEARNED_ICON_COLOR == GRAY

    def test_every_icon_should_carry_a_white_letter(self):
        # GIVEN the full icon row, THEN every icon's disc holds WHITE ink
        # (tight tolerance: the point is to tell a letter apart from a light
        # icon fill). The letters are what tell two gray "not yet" icons
        # apart, exactly as they tell two drifting powerups apart:
        data = _data()
        screen = _screen(data)
        draw_game_hud(screen, data)
        diameter, centres = weapon_icon_layout(data)
        lettered = _near(WHITE, tolerance=30)
        for icon, (cx, cy) in zip(data.weapon_icons, centres):
            inside = {(x, y)
                      for y in range(int(HUD_MARGIN + cy - diameter // 2),
                                     int(HUD_MARGIN + cy + diameter // 2) + 1)
                      for x in range(int(_panel_left() + cx - diameter // 2),
                                     int(_panel_left() + cx
                                         + diameter // 2) + 1)
                      if lettered(screen.get_at((x, y)))}
            assert inside, f"{icon.name}'s icon has no letter"

    def test_the_active_icon_should_wear_the_frame_and_the_others_should_not(
            self):
        # GIVEN the laser in hand versus the shield in hand, THEN the white
        # frame sits just outside the ACTIVE icon's circle and nowhere near
        # any other icon - and it moves with the weapon in hand. The frame is
        # the "which one am I holding" indicator (issue #6); the colour is
        # the documented override of the issue's "light gray" (see
        # docs/hud_redesign.md):
        assert HUD_ACTIVE_WEAPON_BORDER_COLOR == WHITE
        laser_in_hand = _data()
        shield_in_hand = _data(
            current_weapon=_weapon("Shield", power_level=3,
                                   charge_fraction=1.0),
            weapon_icons=_icon_row(active="Shield"))
        first, second = _screen(laser_in_hand), _screen(shield_in_hand)
        draw_game_hud(first, laser_in_hand)
        draw_game_hud(second, shield_in_hand)

        def framed(data, screen):
            """The icons whose frame sample point (one pixel past the circle
            on the right, inside the icon gap) is frame-white."""
            _diameter, centres = weapon_icon_layout(data)
            radius = _diameter // 2
            return {icon.name
                    for icon, (cx, cy) in zip(data.weapon_icons, centres)
                    if screen.get_at(_panel_point(
                        data, (cx + radius + 1, cy)))[:3]
                    == _on_panel(HUD_ACTIVE_WEAPON_BORDER_COLOR)}

        assert framed(laser_in_hand, first) == {"Laser"}
        assert framed(shield_in_hand, second) == {"Shield"}

    def test_the_icons_should_fill_the_row_without_escaping_the_panel(
            self):
        # GIVEN arsenals of three, seven and nine types, THEN the layout:
        # shrinks the diameter as the count grows (never below the minimum
        # font a letter needs), keeps at least the minimum gap, and keeps
        # every disc inside the panel's content box. Nine icons is the
        # worst case by construction - hotkeys.py claims digits 1-9 only:
        available = HUD_WIDTH - 2 * HUD_TEXT_PADDING
        diameter_nine = None
        for count in (3, len(WEAPON_TYPES), 9):
            data = _icons_only(count)
            screen = _screen(data)
            draw_game_hud(screen, data)
            diameter, centres = weapon_icon_layout(data)
            radius = diameter // 2
            gap_used = (centres[1][0] - centres[0][0] - diameter
                        if count > 1 else 0)
            assert gap_used >= HUD_WEAPON_ICON_GAP, count
            assert centres[0][0] - radius >= HUD_TEXT_PADDING, count
            assert centres[-1][0] + radius <= HUD_WIDTH - HUD_TEXT_PADDING
            assert diameter <= HUD_WEAPON_ICON_MAX_SIZE, count
            # and the drawing agrees with the layout it is given:
            sample = _panel_point(data, (centres[0][0],
                                         centres[0][1] + radius - 3))
            assert screen.get_at(sample)[:3] == _on_panel(RED), count
            if count == 9:
                assert diameter == min(HUD_WEAPON_ICON_MAX_SIZE,
                                       (available - 10 * HUD_WEAPON_ICON_GAP)
                                       // 9)
                assert diameter >= HUD_MIN_FONT_SIZE
                diameter_nine = diameter
            if count == 3:
                assert diameter == HUD_WEAPON_ICON_MAX_SIZE
        assert diameter_nine < HUD_WEAPON_ICON_MAX_SIZE

    def test_the_charge_row_should_paint_only_for_a_charged_weapon_in_hand(
            self):
        # GIVEN the laser (charged) in hand versus the cannon (not), THEN the
        # charge row holds a trough for the laser and NOTHING for the cannon,
        # while the icon row does not move between the two - the row is
        # RESERVED, which is what "blank if not applicable" means and what
        # keeps the fuel line from jumping:
        charged = _data()
        uncharged = _data(current_weapon=_weapon("Cannon", power_level=1,
                                                 charge_fraction=None))
        assert charge_bar_rect(charged).height == HUD_CHARGE_BAR_HEIGHT
        charged_screen = _screen(charged)
        draw_game_hud(charged_screen, charged)
        trough = _panel_point(charged, charge_bar_rect(charged).center)
        assert charged_screen.get_at(trough)[:3] != (0, 0, 0)

        uncharged_screen = _screen(uncharged)
        draw_game_hud(uncharged_screen, uncharged)
        charge_top = _icons_top(uncharged) - HUD_LINE_SPACING
        # The search box is the row's INTERIOR: the panel's own cyan border
        # runs down every row at both ends, and it is not the charge row.
        painted = {(x, y)
                   for y in range(HUD_MARGIN + charge_top,
                                  HUD_MARGIN + _icons_top(uncharged))
                   for x in range(_panel_left() + HUD_BORDER_WIDTH,
                                  _panel_left() + HUD_WIDTH
                                  - HUD_BORDER_WIDTH)
                   if uncharged_screen.get_at((x, y))[:3] != (0, 0, 0)}
        assert not painted, "an uncharged weapon painted the charge row"
        assert (weapon_icon_layout(charged)[1]
                == weapon_icon_layout(uncharged)[1]), "the icons jumped"

    def test_the_charge_fill_should_be_the_weapons_colour_over_the_trough(
            self):
        # GIVEN a fully charged laser in hand versus a drained one, THEN the
        # bar's centre is the laser's own light blue at full and the trough's
        # dark gray at empty. The fill colour comes from the weapon, so the
        # HUD and the powerup icon can never disagree about which weapon is
        # which:
        full = _data(current_weapon=_weapon(charge_fraction=1.0))
        empty = _data(current_weapon=_weapon(charge_fraction=0.0))
        full_screen, empty_screen = _screen(full), _screen(empty)
        draw_game_hud(full_screen, full)
        draw_game_hud(empty_screen, empty)
        point = _charge_fill_sample(full)
        assert _near(full.current_weapon.label_color,
                     tolerance=2)(full_screen.get_at(point)[:3]), \
            "the fill is not the weapon's own colour"
        assert _near(HUD_CHARGE_BAR_BG,
                     tolerance=2)(empty_screen.get_at(point)[:3]), \
            "the drained bar is not the trough"

    def test_a_full_meter_should_paint_more_ink_than_a_drained_one(self):
        # GIVEN the same panel with a full meter and a drained one, THEN the
        # full one paints strictly brighter: the troughs are identical and
        # the FILLS are the difference (a charge bar that drew itself full no
        # matter what would paint the same pixels both times):
        full = _data(current_weapon=_weapon(charge_fraction=1.0))
        empty = _data(current_weapon=_weapon(charge_fraction=0.0))
        full_screen, empty_screen = _screen(full), _screen(empty)
        draw_game_hud(full_screen, full)
        draw_game_hud(empty_screen, empty)
        assert _brightness(full_screen) > _brightness(empty_screen)

    def test_a_charge_fraction_outside_zero_to_one_should_be_clamped(self):
        # GIVEN a nonsense charge of 5.0, THEN the panel paints exactly like a
        # full bar instead of overrunning itself. A weapon's meter cannot
        # actually exceed its max, but the HUD is the last place that would
        # notice:
        sane = _data(current_weapon=_weapon(charge_fraction=1.0))
        crazy = _data(current_weapon=_weapon(charge_fraction=5.0))
        sane_screen, crazy_screen = _screen(sane), _screen(crazy)
        draw_game_hud(sane_screen, sane)
        draw_game_hud(crazy_screen, crazy)
        assert _painted_pixels(crazy_screen) == _painted_pixels(sane_screen)

    def test_the_charge_bar_should_span_the_panels_inner_width(self):
        # GIVEN the charge bar's box, THEN it runs the panel's whole content
        # width: the per-slot table's label and power columns died with
        # issue #6, and the bar was the first thing to inherit the space:
        bar = charge_bar_rect(_data())
        assert bar.x == HUD_TEXT_PADDING
        assert bar.width == HUD_WIDTH - 2 * HUD_TEXT_PADDING

    def test_the_weapon_in_hand_should_print_at_the_readable_font_size(
            self):
        # GIVEN "2 Laser: L2" as the weapon line, THEN the ink painted in its
        # row is WIDER than the same text rendered at issue #2's shrunken
        # table font, and no wider than the panel's stat font. Issue #6's
        # complaint was "too small to read"; this is the pin that says the
        # line came back at a readable size:
        data = _data()
        screen = _screen(data)
        draw_game_hud(screen, data)
        text = "2 Laser: L2"
        charge_top = _icons_top(data) - HUD_LINE_SPACING
        weapon_top = charge_top - HUD_LINE_SPACING
        # Interior columns only: the panel's cyan border paints every row.
        columns = [x for x in range(_panel_left() + HUD_BORDER_WIDTH,
                                    _panel_left() + HUD_WIDTH
                                    - HUD_BORDER_WIDTH)
                   if any(screen.get_at((x, y))[:3] != (0, 0, 0)
                          for y in range(HUD_MARGIN + weapon_top,
                                         HUD_MARGIN + charge_top))]
        assert columns, "the weapon line painted nothing"
        ink_width = max(columns) - min(columns) + 1
        small = get_font(HUD_FONT_SIZE - 4).size(text)[0]
        large = get_font(HUD_FONT_SIZE).size(text)[0]
        assert small < ink_width <= large, (ink_width, small, large)

    def test_nothing_should_escape_the_panel(self):
        # GIVEN the full arsenal, THEN every painted pixel is inside the panel's
        # own box. The icon row is the widest thing the HUD draws, so this is
        # where layout arithmetic that does not add up would show up:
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
    def test_the_fuel_line_should_sit_between_the_stats_and_the_weapon_block(
            self):
        # GIVEN a full tank, THEN the fuel bar fills the line slot BETWEEN the
        # stat lines and the "Weapons" header, and no bar-wide row of fuel
        # green appears anywhere below it. The spec ("The fuel line is always
        # the last line in the HUD") predates the icon row: a fuel bar
        # TRAILING the arsenal reads as part of the weapon display, so the
        # weapon block ends the panel now (recorded in docs/hud_redesign.md).
        # The Tesla icon is fuel-green too, which is why "the bar did not
        # drift down" is judged by row WIDTH, not by colour presence:
        data = _data(fuel_fraction=1.0)
        screen = _screen(data)
        draw_game_hud(screen, data)
        assert FUEL_BAR_FG == (0, 255, 0)
        fuel_green = _on_panel(FUEL_BAR_FG)  # an exact blend (0, 153, 0)

        fuel_top = (HUD_MARGIN + HUD_TEXT_PADDING
                    + len(_stat_lines(data)) * HUD_LINE_SPACING)
        fuel_bottom = fuel_top + HUD_LINE_SPACING

        def green_run(y):
            row = [x for x in range(_panel_left(), _panel_left() + HUD_WIDTH)
                   if screen.get_at((x, y))[:3] == fuel_green]
            return max(row) - min(row) + 1 if row else 0

        bar_rows = [y for y in range(fuel_top, fuel_bottom)
                    if green_run(y) > 0]
        assert bar_rows, "no fuel bar in its line slot"
        assert len(bar_rows) >= HUD_CHARGE_BAR_HEIGHT - 2
        assert max(green_run(y) for y in bar_rows) > 100, "not bar-sized"
        # Below the slot only the icon row may wear this green - and an icon
        # is disc-wide (<= its diameter), never bar-wide:
        panel_bottom = HUD_MARGIN + hud_panel_height(data)
        for y in range(fuel_bottom, panel_bottom):
            assert green_run(y) <= HUD_WEAPON_ICON_MAX_SIZE + 2, (
                f"a bar-wide fuel row leaked to y={y}")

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


class TestFuelBarColors:
    """Issue #8: the gauge wears the warning bands - green above 25%, yellow
    down to 10% inclusive, red below - and the trough shifts WITH the fill, so
    the bar reads as one warning light rather than a coloured stick in a green
    groove. The spec's fixed dark green survives only as the green band's
    trough; tests/README.md records the departure."""

    @pytest.mark.parametrize("fraction, expected", [
        (1.0, (FUEL_BAR_FG, FUEL_BAR_BG)),
        (0.26, (FUEL_BAR_FG, FUEL_BAR_BG)),       # above 25%: still green
        (FUEL_LOW_FRACTION,                      # 25% itself: yellow
         (FUEL_BAR_FG_LOW, FUEL_BAR_BG_LOW)),
        (0.2, (FUEL_BAR_FG_LOW, FUEL_BAR_BG_LOW)),
        (FUEL_CRITICAL_FRACTION,                 # 10% itself: yellow
         (FUEL_BAR_FG_LOW, FUEL_BAR_BG_LOW)),
        (0.09, (FUEL_BAR_FG_CRITICAL, FUEL_BAR_BG_CRITICAL)),
        (0.0, (FUEL_BAR_FG_CRITICAL, FUEL_BAR_BG_CRITICAL)),
    ])
    def test_the_bands_should_split_at_the_warning_thresholds(self,
                                                              fraction,
                                                              expected):
        # GIVEN a tank fraction anywhere along the gauge, THEN the band edges
        # land exactly where the issue (and the spoken warnings) put them -
        # the yellow band INCLUDES both of its edges - and the answer is always
        # a (fill, trough) pair from the same band:
        assert fuel_bar_colors(fraction) == expected

    def test_each_trough_should_be_its_own_band_fill_dimmed(self):
        # GIVEN the three bands, THEN each trough is that band's fill with its
        # bright channels taken to 64/255 - the single rule behind
        # constants/colors.py, and the reason a yellow or red fill stays the
        # brightest thing in the bar instead of drowning in someone else's
        # groove:
        dimmed = 64
        for fraction in (1.0, 0.2, 0.05):
            fill, trough = fuel_bar_colors(fraction)
            assert trough == tuple(dimmed if channel else 0
                                   for channel in fill)

    def _row_pixels_in(self, screen, data, color):
        """How many pixels of the fuel line's row slot land on ``color``
        EXACTLY (as blended onto the panel).

        Exact rather than ``_near``: blended down, the three troughs sit 38
        units apart in a single channel - well inside ``_near``'s 60-unit
        tolerance - so a loose match would call any trough a match for all
        three, which is precisely the thing being asserted here.
        """
        target = _on_panel(color)
        top = (HUD_MARGIN + HUD_TEXT_PADDING
               + len(_stat_lines(data)) * HUD_LINE_SPACING)
        return sum(
            1
            for y in range(top, top + HUD_LINE_SPACING)
            for x in range(_panel_left(), _panel_left() + HUD_WIDTH)
            if screen.get_at((x, y))[:3] == target)

    def _painted_bar_width(self, screen, data, color):
        """The widest run of ``color`` (as blended onto the panel) across
        the fuel line's row slot - the bar's own width, or 0 if absent."""
        matches = _near(color)
        top = (HUD_MARGIN + HUD_TEXT_PADDING
               + len(_stat_lines(data)) * HUD_LINE_SPACING)
        widths = []
        for y in range(top, top + HUD_LINE_SPACING):
            run = [x for x in range(_panel_left(),
                                    _panel_left() + HUD_WIDTH)
                   if matches(screen.get_at((x, y))[:3])]
            widths.append(max(run) - min(run) + 1 if run else 0)
        return max(widths)

    def test_a_low_tank_should_paint_its_bar_yellow(self):
        # GIVEN a tank at 20% - inside the yellow band - THEN the fuel line
        # paints a run of yellow (proportionally wide: the fill IS the tank,
        # the band test is about the hue, not the fill maths) and NEITHER of
        # the other two band colours shows up on that row at all:
        data = _data(fuel_fraction=0.2)
        screen = _screen(data)
        draw_game_hud(screen, data)
        assert self._painted_bar_width(screen, data,
                                       FUEL_BAR_FG_LOW) > 10
        for other in (FUEL_BAR_FG, FUEL_BAR_FG_CRITICAL):
            assert self._painted_bar_width(screen, data, other) <= 2
        # ...and the TROUGH moved with it: the groove around that yellow fill
        # is dark yellow, and no dark green or dark red is anywhere on the row:
        assert self._row_pixels_in(screen, data, FUEL_BAR_BG_LOW) > 100
        for other in (FUEL_BAR_BG, FUEL_BAR_BG_CRITICAL):
            assert self._row_pixels_in(screen, data, other) == 0

    def test_a_critical_tank_should_paint_its_bar_red(self):
        # GIVEN a tank at 5% - below the critical line - THEN the (narrow,
        # 5%-wide) fill is red and neither green nor yellow shows up on the
        # row at all:
        data = _data(fuel_fraction=0.05)
        screen = _screen(data)
        draw_game_hud(screen, data)
        assert self._painted_bar_width(screen, data,
                                       FUEL_BAR_FG_CRITICAL) > 3
        for other in (FUEL_BAR_FG, FUEL_BAR_FG_LOW):
            assert self._painted_bar_width(screen, data, other) <= 2
        # A 5%-wide fill leaves most of the bar as trough, and all of it is
        # dark red - the gauge is red even where there is no fuel left:
        assert self._row_pixels_in(screen, data, FUEL_BAR_BG_CRITICAL) > 100
        for other in (FUEL_BAR_BG, FUEL_BAR_BG_LOW):
            assert self._row_pixels_in(screen, data, other) == 0

    def test_a_full_tank_should_still_paint_its_bar_green(self):
        # GIVEN a full tank (the spec's original bar), THEN green survives
        # as the above-25% band, and the warning colours stay off the row:
        data = _data(fuel_fraction=1.0)
        screen = _screen(data)
        draw_game_hud(screen, data)
        assert self._painted_bar_width(screen, data, FUEL_BAR_FG) > 100
        for other in (FUEL_BAR_FG_LOW, FUEL_BAR_FG_CRITICAL):
            assert self._painted_bar_width(screen, data, other) <= 2
        # The spec's own bar, band and all: a full tank still shows the dark
        # green trough as the 1 px frame the fill leaves around it:
        assert self._row_pixels_in(screen, data, FUEL_BAR_BG) > 100
        for other in (FUEL_BAR_BG_LOW, FUEL_BAR_BG_CRITICAL):
            assert self._row_pixels_in(screen, data, other) == 0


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
        # paints it anyway. The HUD takes its colours from the weapon object,
        # so a new weapon cannot make the panel disappear just because nobody
        # added it to a lookup:
        data = _data()
        draw_game_hud(surface, _data(current_weapon=replace(
            data.current_weapon, label_color=(255, 0, 255))))
        assert _painted_pixels(surface) > 0
