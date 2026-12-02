"""Text and layout for the title, pause, level-intro, debug and HUD screens."""

GAME_TITLE = "SuperAsteroids"
TITLE_SCREEN_CONTROL_LINES = (
    "Left/Right: rotate  |  Up: thrust  |  Space: weapon",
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
HUD_WIDTH = 200
HUD_HEIGHT = 220                        # spec value; the Stage 10 fuel line
                                        # (always the LAST line) needs it
HUD_MARGIN = 10
HUD_CORNER_RADIUS = 12
HUD_BORDER_WIDTH = 4
HUD_ALPHA = 153                        # ~60% for border AND contents
HUD_FONT_SIZE = 18                     # "scale to fit": lines shrink to fit
HUD_LINE_SPACING = 18
HUD_TEXT_PADDING = 8
HUD_MIN_FONT_SIZE = 10                 # floor for the fit-to-width shrink
HUD_CHARGE_BAR_HEIGHT = 10             # px tall, inside its 18px line slot
