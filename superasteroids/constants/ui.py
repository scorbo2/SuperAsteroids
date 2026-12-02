"""Text and layout for the title, pause, level-intro, debug and HUD screens."""

from superasteroids.constants.colors import DARK_GRAY, GRAY, WHITE

GAME_TITLE = "SuperAsteroids"
TITLE_SCREEN_CONTROL_LINES = (
    "Left/Right: rotate  |  Up: thrust  |  Space: weapon",
    "1-6: switch weapon",
    "F11: full screen  |  F2: sound on/off",
    "ESC: exit",
)
TITLE_SCREEN_START_PROMPT = "Press Enter to start"

# -------------------------------------------------------------- debug
# --debug hotkeys: C/L/S/M/G/H spawn a powerup of that type (no cap), F
# spawns a fuel pod (no cap), U spawns a UFO if under the active cap. Spawned
# powerup and pod positions avoid the craft's safe distance.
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
# There is deliberately no HUD_HEIGHT any more. The spec's panel was 220 px
# tall because it reported ONE weapon; issue #2 made the weapon table one row
# per weapon type, so the panel is now exactly as tall as its own content (see
# hud.hud_panel_height) and grows on its own when a seventh weapon arrives.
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

# ------------------------------------------------- HUD weapon table (issue #2)
# The arsenal: one permanent row per weapon type, showing hotkey, name, power
# level and (for the charged weapons) the charge bar. Rows are never added or
# removed mid-game, so a pickup cannot make the panel jump around.
HUD_WEAPON_TABLE_HEADER = "Weapons"    # label above the table
HUD_TABLE_HEADER_LINES = 1             # lines the header occupies
HUD_FUEL_LINES = 1                     # lines the always-last fuel bar occupies
HUD_WEAPON_FONT_SIZE = 14              # smaller than HUD_FONT_SIZE: the rows
                                       # sit tighter than the stat lines
HUD_WEAPON_ROW_SPACING = 14            # px per weapon row (16 until the
                                       # seventh weapon: at 16 the six-row
                                       # panel left only 6 px of slack under
                                       # MIN_WINDOW_HEIGHT, and the seventh
                                       # row spent it - test_hud pins that
                                       # the arsenal survives the smallest
                                       # window, so the rows tighten rather
                                       # than the window growing)
HUD_WEAPON_LABEL_WIDTH = 112           # px column for "<hotkey> <name>" (the
                                       # name shrinks to fit, never the bar)
HUD_WEAPON_POWER_WIDTH = 18            # px column for the "L<power>" marker
HUD_CHARGE_BAR_BG = DARK_GRAY          # empty trough behind a charge fill
HUD_UNEARNED_LABEL_COLOR = GRAY        # a slot the craft has not collected yet
HUD_ACTIVE_WEAPON_BORDER_COLOR = WHITE
HUD_ACTIVE_WEAPON_BORDER_WIDTH = 1     # "a thin white border" around the row
                                       # of the weapon currently in hand
