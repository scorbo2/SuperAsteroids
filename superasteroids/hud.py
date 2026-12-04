"""Heads-up display (spec: "Heads-up display"), rendered in Game Mode only.

Everything - rounded cyan border AND text - is composited on one transparent
surface and blitted at alpha 153 (~60%), so the HUD tints the scene behind it
instead of hard-covering it. The HUD is hidden when the window is too small to
fit it (spec: resize handling).

The weapon block (issue #6) is the panel's centre of gravity and occupies
FOUR permanent rows: the "Weapons" header, the weapon in hand (hotkey, name
and power level at the readable HUD_FONT_SIZE), that weapon's charge bar (a
row reserved even when the weapon in hand has no meter, so switching or
acquiring never makes anything below it jump), and one powerup-style icon per
weapon type - filled with the weapon's own colour once acquired, plain gray
before, and squared by a thin white frame while it is in hand.

Because the block is four rows no matter how many weapon types exist, the
panel's height does not depend on the weapon count (issue #2's one-row-per-
slot table did, which is what crowded the panel in the first place). A new
weapon type only shrinks the icons inside the row: `weapon_icon_layout` packs
them evenly across the panel's inner width, and `hotkeys.py` claiming only
digits 1-9 is what bounds the shrink.

`build_hud_data(field, sound_on=..., game_time_frames=...)` is the panel's
front door for data: it reads the level, score, arsenal and fuel tank straight
off the `GameField`, so no mode has to translate its own world into HUD words.
Only the two values that are not the world - the app's sound switch and the
mode's own play clock - are passed in by the caller.
"""

from dataclasses import dataclass
from typing import Optional

import pygame

from superasteroids.font_manager import get_font
from superasteroids.weapons.base import ChargedWeapon
from superasteroids.constants import (
    CYAN,
    FPS,
    FUEL_BAR_BG,
    FUEL_BAR_BG_CRITICAL,
    FUEL_BAR_BG_LOW,
    FUEL_BAR_FG,
    FUEL_BAR_FG_CRITICAL,
    FUEL_BAR_FG_LOW,
    FUEL_CRITICAL_FRACTION,
    FUEL_LOW_FRACTION,
    FUEL_MAX,
    GREEN,
    HUD_ACTIVE_WEAPON_BORDER_COLOR,
    HUD_ACTIVE_WEAPON_BORDER_WIDTH,
    HUD_ALPHA,
    HUD_BORDER_WIDTH,
    HUD_CHARGE_BAR_BG,
    HUD_CHARGE_BAR_HEIGHT,
    HUD_CORNER_RADIUS,
    HUD_FONT_SIZE,
    HUD_FUEL_LINES,
    HUD_LINE_SPACING,
    HUD_MARGIN,
    HUD_MIN_FONT_SIZE,
    HUD_TABLE_HEADER_LINES,
    HUD_TEXT_PADDING,
    HUD_UNEARNED_ICON_COLOR,
    HUD_WEAPON_ICON_GAP,
    HUD_WEAPON_ICON_MAX_SIZE,
    HUD_WEAPON_ICON_ROW_HEIGHT,
    HUD_WEAPON_LINES,
    HUD_WEAPON_TABLE_HEADER,
    HUD_WIDTH,
    POWERUP_COLORS,
    POWERUP_LETTERS,
    WHITE,
)


@dataclass
class CurrentWeaponStatus:
    """The weapon-in-hand row and the charge row beneath it.

    The weapon in hand is never missing (the starting weapon's slot can
    never be given away), so unlike issue #2's per-slot rows this status
    carries no "earned" flag: name, power and colour always exist.

    ``charged`` says whether a meter exists at all and ``charge_fraction``
    is the bar's fill - None whenever there is nothing to fill it with. The
    row below the weapon is reserved either way, so the panel never reshuffles
    mid-run.
    """
    hotkey: int
    name: str
    power_level: int
    label_color: tuple
    charged: bool
    charge_fraction: Optional[float] = None


@dataclass
class WeaponIconStatus:
    """One icon in the arsenal row.

    ``letter`` and ``color`` come from the powerup drop table (the same
    strings and colours a drifting powerup icon carries), so the HUD row and
    the in-world icons can never disagree about which icon is which weapon.
    ``color`` is what the icon paints WHEN ACQUIRED - the HUD owns the gray it
    substitutes before that, so no weapon class has to know that it can be
    uncollected.
    """
    hotkey: int
    name: str
    letter: str
    color: tuple
    acquired: bool
    is_active: bool


@dataclass
class HudData:
    """One frame's worth of HUD values.

    ``weapon_icons`` holds one ``WeaponIconStatus`` per arsenal slot, in
    hotkey order (issue #6's icon row).

    ``fuel_fraction`` (0..1) is the "Fuel:" progress-bar line - fill AND
    trough wear the issue #8 colour band as a pair (green above 25%, yellow
    down to 10% inclusive, red below; see ``fuel_bar_colors``), so the gauge
    reads as one warning light rather than a coloured stick in a green
    groove. It sits between the stat lines and the weapon block. The
    spec ("The fuel line is always the last line in the HUD") predates the
    icon row; with the arsenal now ending the panel, a trailing fuel bar
    read as part of the weapon display, so the weapon block is last and the
    fuel line moved up (see docs/hud_redesign.md)."""
    level: int
    shots_fired: int
    hits: int
    hit_rate_text: str
    nickname: str
    sound_on: bool
    game_time_seconds: int
    current_weapon: Optional[CurrentWeaponStatus] = None
    weapon_icons: tuple = ()
    fuel_fraction: float = 1.0


def build_hud_data(field, sound_on: bool, game_time_frames: int) -> HudData:
    """One frame's HUD values, read from the world rather than from a mode.

    The field carries everything the panel reports about the GAME - level,
    score, arsenal, fuel tank - so the HUD asks it directly and Game Mode
    holds no HUD-shaped code of its own. The two arguments that are NOT the
    world have to come from the caller, and they are exactly the two that are
    not the world: the app's global sound switch, and how long this run has
    been in play (a mode clock, which the field deliberately does not own).

    Scaling lives here, never in the entities: the tank deals in whole fuel
    units and the HUD line wants a 0..1 fraction (spec: Fuel).
    """
    return HudData(
        level=field.level,
        shots_fired=field.score.shots_fired,
        hits=field.score.hits,
        hit_rate_text=field.score.hit_rate_text(),
        nickname=field.score.nickname,
        current_weapon=_current_weapon(field.arsenal),
        weapon_icons=_weapon_icons(field.arsenal),
        sound_on=sound_on,
        game_time_seconds=game_time_frames // FPS,
        # Clamped to the 0..1 HudData promises: the tank may legitimately read
        # as empty, never as a negative fraction of itself. (fuel_bar_colors'
        # bands are only defined on that interval, and a gauge that can be
        # "more empty than empty" invites a fill width of its own.)
        fuel_fraction=min(1.0, max(0.0, field.craft.fuel / FUEL_MAX)),
    )


def _current_weapon(arsenal) -> CurrentWeaponStatus:
    """The weapon in hand, in HUD words."""
    weapon = arsenal.active
    return CurrentWeaponStatus(
        hotkey=arsenal.active_index + 1,
        name=arsenal.names[arsenal.active_index],
        power_level=weapon.power(),
        label_color=weapon.LABEL_COLOR,
        charged=arsenal.slot_is_charged(arsenal.active_index),
        charge_fraction=(weapon.charge / weapon.CHARGE_MAX
                         if isinstance(weapon, ChargedWeapon) else None),
    )


def _weapon_icons(arsenal) -> tuple:
    """One icon per arsenal slot, in hotkey order (issue #6).

    Every slot is reported, earned or not: the row is what tells the player
    how many weapon types exist, so an icon is never added or removed as
    powerups land.
    """
    icons = []
    for slot, weapon_name in enumerate(arsenal.names):
        # The arsenal's names and these two tables come from the same tuple
        # (constants/powerups.py), so the fallbacks are for a hand-built
        # arsenal (tests) rather than the game's. Same spirit as
        # catalogue.weapon_class's default: answer something sane rather
        # than crash over a string.
        icons.append(WeaponIconStatus(
            hotkey=slot + 1,
            name=weapon_name,
            letter=POWERUP_LETTERS.get(
                weapon_name, weapon_name[:1].upper()),
            color=POWERUP_COLORS.get(weapon_name, WHITE),
            acquired=arsenal.slot(slot) is not None,
            is_active=slot == arsenal.active_index,
        ))
    return tuple(icons)


def format_game_time(seconds: int) -> str:
    """The run clock as ``m:ss`` (spec: "minutes:seconds", active game time).

    Public and shared (issue #9): the HUD prints this clock while the run is
    live and the Game Over screen prints it once the run is finished. Those
    two must never show different numbers for the same run, so there is one
    formatter and neither screen writes its own.
    """
    return f"{seconds // 60}:{seconds % 60:02d}"


def _fit_render(text: str, color, available_width: int,
                base_size: int = HUD_FONT_SIZE) -> pygame.Surface:
    """Render at ``base_size``, shrinking the size until the line fits
    (spec: font size "scale to fit"). Only the font manager's cache grows, and
    only by fonts actually needed."""
    size = base_size
    font = get_font(size)
    while font.size(text)[0] > available_width and size > HUD_MIN_FONT_SIZE:
        size -= 1
        font = get_font(size)
    return font.render(text, True, color)


def hud_panel_height(data: HudData) -> int:
    """How tall the panel for ``data`` needs to be.

    Public because the "is the window big enough for a HUD" rule and the panel
    itself must never disagree about the answer, and the only honest way to
    keep them agreeing is for one of them to ask the other.

    Note the absence of a weapon-count term (issue #6): the weapon block is
    a fixed four rows, so the height a game with three weapons computes is
    the height a game with nine computes.
    """
    return (2 * HUD_TEXT_PADDING
            + (len(_stat_lines(data)) + HUD_TABLE_HEADER_LINES
               + HUD_WEAPON_LINES + HUD_FUEL_LINES) * HUD_LINE_SPACING
            + HUD_WEAPON_ICON_ROW_HEIGHT)


def draw_game_hud(screen: pygame.Surface, data: HudData) -> None:
    stat_lines = _stat_lines(data)
    panel_height = hud_panel_height(data)
    if (screen.get_width() < HUD_WIDTH + 2 * HUD_MARGIN
            or screen.get_height() < panel_height + 2 * HUD_MARGIN):
        return  # spec: hide the HUD when the window is too small

    rect = pygame.Rect(0, 0, HUD_WIDTH, panel_height)
    rect.right = screen.get_width() - HUD_MARGIN
    rect.top = HUD_MARGIN

    surface = pygame.Surface((HUD_WIDTH, panel_height), pygame.SRCALPHA)
    pygame.draw.rect(surface, CYAN, (0, 0, HUD_WIDTH, panel_height),
                     width=HUD_BORDER_WIDTH, border_radius=HUD_CORNER_RADIUS)

    available_width = HUD_WIDTH - 2 * HUD_TEXT_PADDING
    y = HUD_TEXT_PADDING
    for text, color in stat_lines:
        surface.blit(_fit_render(text, color, available_width),
                     (HUD_TEXT_PADDING, y))
        y += HUD_LINE_SPACING
    # The fuel line sits below the stats and ABOVE the weapon block: spec:
    # Fuel said "always the last line", but the spec's panel had no icon
    # row - a fuel bar trailing the arsenal read as part of it (manual
    # testing, issue #6), so the weapon block is now the panel's last item.
    # One call picks BOTH halves of the gauge: fill and trough are a pair, and
    # the pairing is why there is no separate background choice to get wrong.
    fuel_fill, fuel_trough = fuel_bar_colors(data.fuel_fraction)
    _draw_progress_line(surface, y, "Fuel:", data.fuel_fraction,
                        fuel_fill, fuel_trough, available_width)
    y += HUD_LINE_SPACING
    surface.blit(_fit_render(HUD_WEAPON_TABLE_HEADER, CYAN, available_width),
                 (HUD_TEXT_PADDING, y))
    y += HUD_LINE_SPACING
    _draw_current_weapon(surface, data.current_weapon, y, available_width)
    y += HUD_LINE_SPACING
    _draw_charge_line(surface, data.current_weapon, y)
    y += HUD_LINE_SPACING
    _draw_icon_row(surface, data.weapon_icons, y, available_width)

    surface.set_alpha(HUD_ALPHA)
    screen.blit(surface, rect.topleft)


def _stat_lines(data: HudData) -> tuple:
    """The panel's non-weapon lines, in spec order. The weapon lines that used
    to live here ("Weapon:", "Power:", and the Laser/Shield "Charge:") moved
    into the weapon block below."""
    return (
        (f"Level: {data.level}", WHITE),
        (f"Shots fired: {data.shots_fired}", WHITE),
        (f"Hits: {data.hits}", WHITE),
        (f"Hit rate: {data.hit_rate_text}", WHITE),
        (f"Nickname: {data.nickname}", WHITE),
        (f"Sound: {'On' if data.sound_on else 'Off'}", WHITE),
        (f"Game time: {format_game_time(data.game_time_seconds)}", GREEN),
    )


def _draw_current_weapon(surface: pygame.Surface, weapon, y: int,
                         available_width: int) -> None:
    """The weapon in hand: "<hotkey> <name>: L<power>" in the weapon's own
    colour, at the readable HUD_FONT_SIZE (issue #6's "too small to read"
    was the whole point of giving up the per-slot table). Long names shrink
    their font to fit; short ones do not."""
    if weapon is None:
        return
    text = f"{weapon.hotkey} {weapon.name}: L{weapon.power_level}"
    surface.blit(_fit_render(text, weapon.label_color, available_width),
                 (HUD_TEXT_PADDING, y))


# The charge bar's horizontal box: the full inner width (the per-slot
# table's label and power columns died with issue #2's layout). Its y is
# wherever the charge row happens to be, which both the drawing cursor and
# charge_bar_rect() derive from the same row geometry.
CHARGE_BAR_X = HUD_TEXT_PADDING
CHARGE_BAR_WIDTH = HUD_WIDTH - 2 * HUD_TEXT_PADDING


def charge_bar_rect(data: HudData) -> pygame.Rect:
    """Where the weapon-in-hand charge bar lives, in panel coordinates.

    Public because "did this weapon get a bar, and is it filled?" is only
    answerable by sampling one - which needs to know where "one" is."""
    icons_top, _row_height = _icon_row_bounds(data)
    return _charge_bar_rect_at(icons_top - HUD_LINE_SPACING)


def _charge_bar_rect_at(row_top: int) -> pygame.Rect:
    return pygame.Rect(CHARGE_BAR_X,
                       row_top + (HUD_LINE_SPACING - HUD_CHARGE_BAR_HEIGHT)
                       // 2,
                       CHARGE_BAR_WIDTH, HUD_CHARGE_BAR_HEIGHT)


def _draw_charge_line(surface: pygame.Surface, weapon, y: int) -> None:
    """The reserved charge row: a full-width trough in the panel, filled with
    the weapon's own colour, whenever the weapon in hand carries a meter.
    A weapon without one leaves the row BLANK but present - the point of the
    reserved row is that nothing below it ever moves."""
    if weapon is None or not weapon.charged:
        return
    bar = _charge_bar_rect_at(y)
    pygame.draw.rect(surface, HUD_CHARGE_BAR_BG, bar)
    fraction = max(0.0, min(1.0, weapon.charge_fraction or 0.0))
    fill_width = int(round((bar.width - 2) * fraction))
    if fill_width > 0:
        pygame.draw.rect(surface, weapon.label_color,
                         (bar.x + 1, bar.y + 1, fill_width, bar.height - 2))


def _icon_row_bounds(data: HudData) -> tuple:
    """(top, height) of the icon row in panel coordinates. Derived from the
    bottom: the weapon block ends the panel and the icon row is the block's
    last row, so this does not have to know how many stat lines (or fuel
    lines) sit above it."""
    return (hud_panel_height(data) - HUD_TEXT_PADDING
            - HUD_WEAPON_ICON_ROW_HEIGHT,
            HUD_WEAPON_ICON_ROW_HEIGHT)


def _icon_geometry(count: int, available_width: int) -> tuple:
    """``(diameter, gap, first_center_x)`` for ``count`` icons.

    The diameter is what fills the row at the minimum gap, capped so a small
    arsenal does not paint dinner plates and floored so a letter always fits
    inside the circle it labels (nine icons is the practical worst case -
    ``hotkeys.py`` claims digits 1-9 and no more). Whatever the minimum gaps
    leave over is spread evenly, so the icons FILL the panel width instead
    of clustering left."""
    diameter = min(HUD_WEAPON_ICON_MAX_SIZE,
                   (available_width - (count + 1) * HUD_WEAPON_ICON_GAP)
                   // max(count, 1))
    diameter = max(HUD_MIN_FONT_SIZE, diameter)
    gap = (HUD_WEAPON_ICON_GAP
           + (available_width
              - count * diameter - (count + 1) * HUD_WEAPON_ICON_GAP)
           // (count + 1))
    return diameter, gap, HUD_TEXT_PADDING + gap + diameter // 2


def weapon_icon_layout(data: HudData) -> tuple:
    """``(diameter, ((x, y) per icon, in hotkey order))`` in panel
    coordinates.

    Public for the same reason ``charge_bar_rect`` is: "is this icon gray or
    in its weapon's colour, and is it the framed one?" is only answerable by
    sampling one, and sampling needs the geometry. The diameter shrinks with
    the weapon count; the ROW does not (see ``hud_panel_height``)."""
    diameter, gap, first_center = _icon_geometry(
        len(data.weapon_icons), HUD_WIDTH - 2 * HUD_TEXT_PADDING)
    row_top, row_height = _icon_row_bounds(data)
    cy = row_top + row_height // 2
    centres = tuple((first_center + index * (diameter + gap), cy)
                    for index in range(len(data.weapon_icons)))
    return diameter, centres


def _draw_icon_row(surface: pygame.Surface, icons: tuple, row_top: int,
                   available_width: int) -> None:
    """One icon per weapon type, evenly spread across the panel. Same visual
    vocabulary as the drifting powerup icons (a coloured circle, a white
    letter) so the row reads as "the pickups, lined up" at a glance."""
    if not icons:
        return
    diameter, gap, first_center = _icon_geometry(len(icons), available_width)
    radius = diameter // 2
    cy = row_top + HUD_WEAPON_ICON_ROW_HEIGHT // 2
    # The letter scales with its icon (a fixed ratio of the diameter,
    # floored at the panel's minimum font) so the row stays legible as the
    # arsenal grows and the icons shrink.
    font = get_font(max(HUD_MIN_FONT_SIZE, diameter - 4))
    for index, icon in enumerate(icons):
        centre_x = first_center + index * (diameter + gap)
        _draw_weapon_icon(surface, icon, centre_x, cy, radius, font)


def _draw_weapon_icon(surface: pygame.Surface, icon: WeaponIconStatus,
                      cx: int, cy: int, radius: int,
                      font: pygame.font.Font) -> None:
    fill = icon.color if icon.acquired else HUD_UNEARNED_ICON_COLOR
    pygame.draw.circle(surface, fill, (cx, cy), radius)
    label = font.render(icon.letter, True, WHITE)
    surface.blit(label, label.get_rect(center=(cx, cy)))
    if icon.is_active:
        # Issue #6 asked for a light gray square; the proposal overrules it
        # and keeps the weapon table's existing thin white frame (see
        # docs/hud_redesign.md) - white survives on the yellow Cannon icon.
        half = radius + 1 + HUD_ACTIVE_WEAPON_BORDER_WIDTH
        pygame.draw.rect(
            surface, HUD_ACTIVE_WEAPON_BORDER_COLOR,
            pygame.Rect(cx - half, cy - half, 2 * half, 2 * half),
            width=HUD_ACTIVE_WEAPON_BORDER_WIDTH)


def fuel_bar_colors(fraction: float) -> tuple[tuple, tuple]:
    """The fuel gauge's ``(fill, trough)`` for a 0..1 tank fraction (issue #8).

    Green above 25%, yellow from 25% down to 10% (both edges inclusive), red
    below 10% - the same two thresholds the spoken warnings key off
    (constants/fuel.py), so the bar and the voice cannot disagree about where
    "low" starts.

    Both halves of the bar leave this ONE function together because they are a
    pair, not a colour and a backdrop: every trough is its own band's fill at
    64/255 (constants/colors.py), which is what keeps the fill the brightest
    thing in the bar in all three bands. A call site that took the fill from
    here and the background from a constant could paint a red fill in a green
    groove, and no test would notice until someone squinted at it.

    Public for the tests: the band edges are the contract, and sampling the
    function is the honest way to pin them.
    """
    if fraction > FUEL_LOW_FRACTION:
        return FUEL_BAR_FG, FUEL_BAR_BG
    if fraction >= FUEL_CRITICAL_FRACTION:
        return FUEL_BAR_FG_LOW, FUEL_BAR_BG_LOW
    return FUEL_BAR_FG_CRITICAL, FUEL_BAR_BG_CRITICAL


def _draw_progress_line(surface: pygame.Surface, y: int, label: str,
                        fraction: float, fill_color, background_color,
                        available_width: int) -> None:
    """One progress-bar line (the HUD's fuel line): white label on the left, a
    bar filled with ``fill_color`` on ``background_color`` to its right
    (spec: Fuel)."""
    label_surface = _fit_render(label, WHITE, available_width)
    surface.blit(label_surface, (HUD_TEXT_PADDING, y))
    bar_x = HUD_TEXT_PADDING + label_surface.get_width() + 4
    bar_width = max(10, available_width - label_surface.get_width() - 4)
    bar_y = y + (HUD_LINE_SPACING - HUD_CHARGE_BAR_HEIGHT) // 2
    outer = pygame.Rect(bar_x, bar_y, bar_width, HUD_CHARGE_BAR_HEIGHT)
    pygame.draw.rect(surface, background_color, outer)
    fill_width = int(round((outer.width - 2) * max(0.0, min(1.0, fraction))))
    if fill_width > 0:
        pygame.draw.rect(surface, fill_color,
                         (outer.x + 1, outer.y + 1, fill_width,
                          outer.height - 2))
