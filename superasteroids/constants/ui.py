"""Text and layout for the title, pause, level-intro, debug and HUD screens."""

from superasteroids.constants.colors import DARK_GRAY, GRAY, WHITE

GAME_TITLE = "SuperAsteroids"
TITLE_SCREEN_CONTROL_LINES = (
    "Left/Right: rotate  |  Up: thrust  |  Space: weapon",
    "1-7 or TAB: switch weapon  |  Shift+TAB: reverse",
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
