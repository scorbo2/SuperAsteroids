"""Text and layout for the title, help, pause, level-intro, debug and HUD
screens."""

from superasteroids.constants.colors import DARK_GRAY, GRAY, WHITE

GAME_TITLE = "SuperAsteroids"
TITLE_SCREEN_CONTROL_LINES = (
    "Left/Right: rotate  |  Up: thrust  |  Space: weapon",
    "1-8 or TAB: switch weapon  |  Shift+TAB: reverse",
    "F11: full screen  |  F2: sound on/off",
    "ESC: exit",
)
TITLE_SCREEN_START_PROMPT = "Press Enter to start"
# Issue #10: the help offer sits directly above the start prompt (see
# states/title_screen.py, which draws the two as one centred block).
TITLE_SCREEN_HELP_PROMPT = "Press H for help"

# ------------------------------------------------------------- help screen
# Issue #10: "Press H" opens a read-only tour of everything in the field the
# player can interact with (asteroids excepted - they need no introduction).
# The pictures are painted by the real entities; these are the WORDS beside
# them, one per weapon type, keyed by the weapon NAME strings that
# weapons/catalogue.py's WEAPON_TYPES carries (itself derived from the
# POWERUP_TYPES drop table, so one name rules all three tables).
#
# Keyed rather than positional on purpose: WEAPON_TYPES' order IS the slot
# order, so the number this screen prints beside an icon is its hotkey, while
# a description follows the WEAPON it belongs to even if the slot order ever
# has to move. tests/test_help_screen.py pins that every weapon type has a
# row - a new weapon with no line here is a KeyError in the one screen the
# player opens to find out what your weapon does.
#
# The Shield line names asteroids and stays that way: ramming into them is
# what the shield IS, and the screen's "no asteroids here" rule is about the
# row table (asteroids get no row of their own), never about the vocabulary.
# tests/test_help_screen.py::test_asteroids_get_no_row_of_their_own says so.
WEAPON_HELP_LINES = {
    "Cannon": "Conventional projectiles. Simple but effective.",
    "Laser": "A laser beam with a short range but immense power.",
    "Shield": "Hold space to raise the shield and ram into asteroids!",
    "Shrapnel mines": "Dangerous mines with a proximity sensor.",
    "Gravity wells": "Plants a singularity that drags objects into it.",
    "Homing missiles": "Fire-and-forget rockets that hunt the nearest target",
    "Tesla arcs": "Instant chain lightning to the hazards around you",
    "Time freeze": "Stop the world in its tracks - then shoot what is left",
}
# The two hazards, each on its own row (issue #10's wording for the saucer,
# with the one habit the ticket left out that a first run cannot guess at).
HELP_UFO_LINE = "Enemy UFOs will attack you on sight - and steal powerups!"
HELP_FUEL_POD_LINE = "Fuel pod: pick them up to refuel!"

# Layout. The row font is the block's ONLY sizing knob: the heading, the row
# pitch and the pictures all scale with it (see states/help_screen.py), so
# the fit test and the pixels cannot disagree about the answer. Preferred at
# the 800x600 default, where the pictures are drawn at exactly their in-game
# footprints; only a squeezed window pays in points, and below the floor the
# block overflows - the same surrender game_over.py documents.
HELP_ROW_FONT_SIZE = 20                  # preferred row font
HELP_ROW_MIN_FONT_SIZE = 10              # floor (HUD_MIN_FONT_SIZE's shape)
HELP_HEADING_MIN_FONT_SIZE = 24          # the heading shrinks, never that far
HELP_ROW_GAP = 8                         # px between rows at the preferred
                                         # size - the row gap shrinks with the
                                         # block (states/help_screen.py)
HELP_TEXT_GAP = 12                       # px between the picture column and
                                         # the (left-aligned) text column.
                                         # Fixed rather than scaled: today the
                                         # block's binding axis is the HEIGHT
                                         # at both the 800x600 default (72% of
                                         # the usable width) and the 640x480
                                         # minimum (75%), so points spent here
                                         # buy nothing. _fits still checks both
                                         # axes, and a two-column layout would
                                         # make width the tight one - revisit
                                         # this constant in that change, not
                                         # before it
# A fit CHECK margin, not a layout offset: the block is centred, so this only
# decides when the rows have to start shrinking (GameOverState's BLOCK_MARGIN
# argument, unchanged).
#
# 6 px, down from the 8 this screen shipped with: issue #13's eighth weapon
# adds the tenth row (eight weapons, a saucer and a fuel pod), and at the font
# floor that block measures 287 px - against the 284 px the 400x300 minimum
# window of the day left after an 8 px margin, so the row that fitted nine
# weapons no longer fitted ten (docs/help_screen.md predicted this to the
# pixel). 6 px left 288 and the block fitted again. The margin is the only
# number here that moves NO pixel of layout at any window size - it is a fit
# CHECK, not a layout offset - so it was the one that gave way; the row font,
# the gap and the pictures all kept their sizes.
#
# Left at 6 rather than restored to 8, even though the minimum is 640x480 now
# and the font floor leaves 181 px of vertical headroom there (287 px of block
# against 468 usable) where the 400x300 floor left exactly 1. Raising the
# margin would make the check STRICTER, which is a sizing change at the small
# end that nothing asked for; this constant is exactly where a future row
# should spend points, and it has room again: docs/minimum_window_size.md.
HELP_BLOCK_MARGIN = 6

# -------------------------------------------------------------- debug
# --debug hotkeys: C/L/S/M/G/H/T/Z spawn a powerup of that type (no cap - the
# Time freeze's badge is F but its key is Z, see states/debug.py), F spawns a
# fuel pod (no cap), U spawns a UFO if under the active cap. Spawned powerup
# and pod positions avoid the craft's safe distance.
DEBUG_SPAWN_ATTEMPTS = 50

# -------------------------------------------------------- level intro
# "BEGIN LEVEL N" sequence at the start of every level (spec: Game Mode):
# full opacity for the hold, then a linear fade out.
LEVEL_INTRO_HOLD = 90                  # frames at full opacity
LEVEL_INTRO_FADE = 30                  # frames to fade to invisible

# ---------------------------------------------------------------- HUD
# Upper-right HUD (spec: "Heads-up display"). Everything is drawn at a single
# ~60% opacity (alpha 153) on a transparent surface.
#
# There is deliberately no HUD_HEIGHT any more: the panel is exactly as tall
# as its own content (see hud.hud_panel_height). Since issue #6 the weapon
# block is FOUR fixed rows - header, weapon in hand, charge bar, icon row -
# so the panel height no longer depends on the weapon count at all, and a
# new weapon type only shrinks the icons in the row.
HUD_WIDTH = 200
HUD_MARGIN = 10
HUD_CORNER_RADIUS = 12
HUD_BORDER_WIDTH = 4
HUD_ALPHA = 153                        # ~60% for border AND contents
HUD_FONT_SIZE = 18                     # "scale to fit": lines shrink to fit
HUD_LINE_SPACING = 18
HUD_TEXT_PADDING = 8
HUD_MIN_FONT_SIZE = 10                 # floor for the fit-to-width shrink
HUD_CHARGE_BAR_HEIGHT = 10             # px tall, inside its 18px line slot

# ------------------------------------------------- HUD weapon block (issue #6)
# The arsenal in four permanent rows: the "Weapons" header, the weapon in
# hand (name, power level, at the readable HUD_FONT_SIZE - issue #6's "too
# small to read"), its charge bar (a reserved row, blank when the weapon in
# hand does not carry a meter), and one icon per weapon type. Nothing is ever
# added or removed, so neither a pickup nor a switch can make the panel jump.
HUD_WEAPON_TABLE_HEADER = "Weapons"    # label above the block
HUD_TABLE_HEADER_LINES = 1             # lines the header occupies
HUD_FUEL_LINES = 1                     # lines the fuel bar occupies
HUD_WEAPON_LINES = 2                   # lines the weapon-in-hand row and the
                                       # charge-bar row occupy (the charge row
                                       # is reserved even when blank)
# The icon row: N icons in one row filling the panel's inner width. The
# diameter shrinks with the weapon count (never below what a letter fits in),
# capped so a small arsenal does not paint dinner plates. The ROW HEIGHT is a
# constant regardless of the count - the weapon count changes the icons
# inside the row, never the panel's height. hotkeys.py claims digits 1-9, so
# nine icons (~16 px each at 200 px wide) is the worst case by construction.
HUD_WEAPON_ICON_GAP = 4                # px, minimum gap between icons AND
                                       # between an icon and the panel margin
HUD_WEAPON_ICON_MAX_SIZE = 22          # px diameter cap for one icon
HUD_WEAPON_ICON_ROW_HEIGHT = 26        # px the icon row contributes to the
                                       # panel (max icon + the active-weapon
                                       # frame + padding)
HUD_CHARGE_BAR_BG = DARK_GRAY          # empty trough behind a charge fill
HUD_UNEARNED_ICON_COLOR = GRAY         # an icon of a type not collected yet
                                       # (GRAY, not DARK_GRAY: the panel is
                                       # composited at HUD_ALPHA over black,
                                       # and DARK_GRAY would vanish there)
HUD_ACTIVE_WEAPON_BORDER_COLOR = WHITE  # the square around the active icon.
                                        # Issue #6 asked for light gray; the
                                        # proposal overrules it (see
                                        # docs/hud_redesign.md): white stays
                                        # visible on the yellow Cannon icon
HUD_ACTIVE_WEAPON_BORDER_WIDTH = 1     # "a thin white border" around the
                                       # icon of the weapon currently in hand
