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
