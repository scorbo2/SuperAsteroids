"""Heads-up display (spec: "Heads-up display"), rendered in Game Mode only.

Everything - rounded cyan border AND text - is composited on one transparent
surface and blitted at alpha 153 (~60%), so the HUD tints the scene behind it
instead of hard-covering it. The HUD is hidden when the window is too small to
fit it (spec: resize handling).

The weapon table (issue #2) is the panel's centre of gravity: since the craft
now CARRIES every weapon instead of holding one, the old "Weapon: / Power: /
Charge:" trio became one permanent row per weapon type - hotkey, name, power
level and charge bar. A row is never added or removed mid-game (that would make
everything below it jump every time a powerup landed), so a slot the craft has
not earned yet is drawn grayed out, and the row of the weapon currently in hand
gets a thin white frame.

Because the table's row count is the WEAPON COUNT, the panel's height is
derived from its own content rather than being a constant: a seventh weapon
adds a row, and the "hide the HUD when it does not fit" rule keeps measuring
the panel the layout actually built.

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
    FUEL_BAR_FG,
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
    HUD_UNEARNED_LABEL_COLOR,
    HUD_WEAPON_FONT_SIZE,
    HUD_WEAPON_LABEL_WIDTH,
    HUD_WEAPON_POWER_WIDTH,
    HUD_WEAPON_ROW_SPACING,
    HUD_WEAPON_TABLE_HEADER,
    HUD_WIDTH,
    WHITE,
)


@dataclass
class WeaponSlotStatus:
    """One row of the weapon table: what one arsenal slot holds this frame.

    ``label_color`` carries the weapon's own colour when the craft has earned
    that slot and None when it has not - the HUD owns the gray it substitutes,
    so no weapon class has to know that it can be uncollected.

    ``charged`` is asked of the weapon TYPE (an unearned laser row still
    reserves its trough, so the table does not reshuffle when the first laser
    icon lands), and ``charge_fraction`` is that bar's fill - None whenever
    there is nothing to fill it with.
    """
    hotkey: int
    name: str
    equipped: bool
    is_active: bool
    power_level: Optional[int] = None
    label_color: Optional[tuple] = None
    charged: bool = False
    charge_fraction: Optional[float] = None


@dataclass
class HudData:
    """One frame's worth of HUD values.

    ``weapon_slots`` holds one ``WeaponSlotStatus`` per arsenal slot, in hotkey
    order (issue #2).

    ``fuel_fraction`` (0..1) is the "Fuel:" progress-bar line - bright green on
    dark green, and ALWAYS the last line of the HUD (spec: Fuel)."""
    level: int
    shots_fired: int
    hits: int
    hit_rate_text: str
    nickname: str
    sound_on: bool
    game_time_seconds: int
    weapon_slots: tuple = ()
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
        weapon_slots=_weapon_slots(field.arsenal),
        sound_on=sound_on,
        game_time_seconds=game_time_frames // FPS,
        fuel_fraction=field.craft.fuel / FUEL_MAX,
    )


def _weapon_slots(arsenal) -> tuple:
    """One row per arsenal slot, in hotkey order (issue #2).

    Every slot is reported, earned or not: the panel must not grow, shrink or
    reorder itself as powerups land, and a player who has not found a gravity
    well yet benefits from seeing that one exists.
    """
    rows = []
    for slot, weapon_name in enumerate(arsenal.names):
        weapon = arsenal.slot(slot)
        rows.append(WeaponSlotStatus(
            hotkey=slot + 1,
            name=weapon_name,
            equipped=weapon is not None,
            is_active=slot == arsenal.active_index,
            power_level=None if weapon is None else weapon.power(),
            label_color=None if weapon is None else weapon.LABEL_COLOR,
            charged=arsenal.slot_is_charged(slot),
            charge_fraction=(weapon.charge / weapon.CHARGE_MAX
                             if isinstance(weapon, ChargedWeapon) else None),
        ))
    return tuple(rows)


def _format_game_time(seconds: int) -> str:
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
    keep them agreeing is for one of them to ask the other."""
    return _panel_height(len(_stat_lines(data)), len(data.weapon_slots))


def _panel_height(stat_line_count: int, slot_count: int) -> int:
    return (2 * HUD_TEXT_PADDING
            + (stat_line_count + HUD_TABLE_HEADER_LINES + HUD_FUEL_LINES)
            * HUD_LINE_SPACING
            + slot_count * HUD_WEAPON_ROW_SPACING)


def draw_game_hud(screen: pygame.Surface, data: HudData) -> None:
    stat_lines = _stat_lines(data)
    panel_height = _panel_height(len(stat_lines), len(data.weapon_slots))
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
    y = _draw_weapon_table(surface, data.weapon_slots, y, available_width)
    # The fuel line is ALWAYS last (spec: Fuel), below the weapon table.
    _draw_progress_line(surface, y, "Fuel:", data.fuel_fraction,
                        FUEL_BAR_FG, FUEL_BAR_BG, available_width)

    surface.set_alpha(HUD_ALPHA)
    screen.blit(surface, rect.topleft)


def _stat_lines(data: HudData) -> tuple:
    """The panel's non-weapon lines, in spec order. The weapon lines that used
    to live here ("Weapon:", "Power:", and the Laser/Shield "Charge:" bar)
    moved into the table below, which reports them per slot (issue #2)."""
    return (
        (f"Level: {data.level}", WHITE),
        (f"Shots fired: {data.shots_fired}", WHITE),
        (f"Hits: {data.hits}", WHITE),
        (f"Hit rate: {data.hit_rate_text}", WHITE),
        (f"Nickname: {data.nickname}", WHITE),
        (f"Sound: {'On' if data.sound_on else 'Off'}", WHITE),
        (f"Game time: {_format_game_time(data.game_time_seconds)}", GREEN),
    )


def _draw_weapon_table(surface: pygame.Surface, slots: tuple, y: int,
                       available_width: int) -> int:
    """The arsenal: one row per weapon slot, in hotkey order. Returns the y
    below the table (the fuel line's slot)."""
    surface.blit(_fit_render(HUD_WEAPON_TABLE_HEADER, CYAN, available_width),
                 (HUD_TEXT_PADDING, y))
    y += HUD_LINE_SPACING
    for slot in slots:
        _draw_weapon_row(surface, slot, y)
        y += HUD_WEAPON_ROW_SPACING
    return y


# The three columns of a weapon row, in x order. Fixed positions (rather than
# "whatever the label needed") are what lines the bars up into a column, and
# they are public because "did this row get a bar, and is it filled?" is only
# answerable by sampling one - which needs to know where "one" is.
WEAPON_ROW_POWER_X = HUD_TEXT_PADDING + HUD_WEAPON_LABEL_WIDTH
WEAPON_ROW_BAR_X = WEAPON_ROW_POWER_X + HUD_WEAPON_POWER_WIDTH + 4
WEAPON_ROW_BAR_WIDTH = max(10, HUD_WIDTH - HUD_TEXT_PADDING - WEAPON_ROW_BAR_X)


def _draw_weapon_row(surface: pygame.Surface, slot: WeaponSlotStatus,
                     y: int) -> None:
    """One arsenal row: "<hotkey> <name>", its power level, its charge bar -
    plus the thin white frame that says "this is the one you are holding".

    An unearned row is fully laid out (name, trough) in gray rather than
    blank: a player should be able to see what is still out there to find, and
    the table must not reshuffle itself when it finally shows up."""
    color = slot.label_color if slot.equipped else HUD_UNEARNED_LABEL_COLOR
    surface.blit(
        _fit_render(f"{slot.hotkey} {slot.name}", color,
                    HUD_WEAPON_LABEL_WIDTH, HUD_WEAPON_FONT_SIZE),
        (HUD_TEXT_PADDING, y))
    if slot.power_level is not None:
        surface.blit(
            _fit_render(f"L{slot.power_level}", color,
                        HUD_WEAPON_POWER_WIDTH, HUD_WEAPON_FONT_SIZE),
            (WEAPON_ROW_POWER_X, y))
    if slot.charged:
        _draw_row_charge_bar(surface, slot, y)
    if slot.is_active:
        pygame.draw.rect(
            surface, HUD_ACTIVE_WEAPON_BORDER_COLOR,
            (HUD_TEXT_PADDING - 4, y - 2,
             HUD_WIDTH - 2 * (HUD_TEXT_PADDING - 4),
             HUD_WEAPON_ROW_SPACING - 2),
            width=HUD_ACTIVE_WEAPON_BORDER_WIDTH)


def _draw_row_charge_bar(surface: pygame.Surface, slot: WeaponSlotStatus,
                         y: int) -> None:
    """The row's charge bar: a trough that is always there for a charged
    weapon type, filled with the weapon's own colour when the craft owns it."""
    bar_y = y + (HUD_WEAPON_ROW_SPACING - HUD_CHARGE_BAR_HEIGHT) // 2
    pygame.draw.rect(surface, HUD_CHARGE_BAR_BG,
                     (WEAPON_ROW_BAR_X, bar_y, WEAPON_ROW_BAR_WIDTH,
                          HUD_CHARGE_BAR_HEIGHT))
    fraction = slot.charge_fraction or 0.0
    fill_width = int(round((WEAPON_ROW_BAR_WIDTH - 2)
                             * max(0.0, min(1.0, fraction))))
    if fill_width > 0 and slot.label_color is not None:
        pygame.draw.rect(surface, slot.label_color,
                         (WEAPON_ROW_BAR_X + 1, bar_y + 1, fill_width,
                          HUD_CHARGE_BAR_HEIGHT - 2))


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
