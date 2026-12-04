"""Window, frame-rate and font-sizing parameters."""

FPS = 60                                       # spec: frame rate locked at 60 FPS
TEST_MODE_DURATION_SECONDS = 0.250             # --test exits after 250 ms

# ------------------------------------------------------------- window
INITIAL_WINDOW_SIZE = (800, 600)
MIN_WINDOW_WIDTH = 400                         # resizes below this are rejected
MIN_WINDOW_HEIGHT = 300

# -------------------------------------------------------------- fonts
# Pixel sizes for pygame's built-in font.
TITLE_FONT_SIZE = 96                           # "SuperAsteroids" on the title screen
HEADING_FONT_SIZE = 48                         # mode headings (GAME MODE / PAUSE / GAME OVER)
BODY_FONT_SIZE = 22                            # control instructions, on-screen hints

# Game Over's run report (issue #9): the eight stat lines between the death
# message and the hints. The size is a PREFERENCE, not a promise - the block
# shrinks one point at a time (never past the floor) until it fits the window,
# because this screen cannot be hidden when the window is small the way the HUD
# can: MIN_WINDOW_HEIGHT is 300 px, and a heading plus ten 22 px lines does not
# fit in 300 px at any legible size. On the 800x600 default the
# preference is what you get; only a squeezed window pays in points. The floor
# is HUD_MIN_FONT_SIZE's shape - below it the block simply overflows.
GAME_OVER_STAT_FONT_SIZE = 18
GAME_OVER_STAT_MIN_FONT_SIZE = 10
