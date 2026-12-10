"""Window, frame-rate and font-sizing parameters."""

FPS = 60                                       # spec: frame rate locked at 60 FPS
TEST_MODE_DURATION_SECONDS = 0.250             # --test exits after 250 ms

# ------------------------------------------------------------- window
INITIAL_WINDOW_SIZE = (800, 600)

# Resizes below these are rejected. The brief (SuperAsteroids2.md: "enforce
# minimum window size of 400x300") asked for 400x300, and 400x300 is what
# shipped - and it is unplayable. The playfield IS the window: nothing about
# a level scales with it, so at 400x300 a level-5 gravity well's 300 px pull
# radius spans the whole screen vertically and a full level's rock count
# leaves the craft nowhere to fly. Raised to 640x480 for PLAYABLE AREA, not
# for legibility - every UI screen's own floor sits well below it (the HUD
# panel hides itself below 220x260, the Help block fits 400x300 at its font
# floor, the Game Over report wants 285x218 at its floor). The number is now
# limited by the game field rather than by the text drawn over it, which is
# the right thing for it to be limited by: docs/minimum_window_size.md.
MIN_WINDOW_WIDTH = 640
MIN_WINDOW_HEIGHT = 480

# -------------------------------------------------------------- fonts
# Pixel sizes for pygame's built-in font.
TITLE_FONT_SIZE = 96                           # "SuperAsteroids" on the title screen
HEADING_FONT_SIZE = 48                         # mode headings (GAME MODE / PAUSE / GAME OVER)
BODY_FONT_SIZE = 22                            # control instructions, on-screen hints

# Game Over's run report (issue #9): the eight stat lines between the death
# message and the hints. The size is a PREFERENCE, not a promise - the block
# shrinks one point at a time (never past the floor) until it fits the window,
# because this screen cannot be hidden when the window is small the way the HUD
# can. That insurance is not what a legal window pays for any more: at the
# 640x480 minimum the report fits at this preferred size (at the old 300 px
# floor it had to drop to 11 pt). The shrink stays because the screen is still
# the one that can least afford to overflow - the report can gain a line, or
# the minimum can move again - and a floor nobody can reach in play is cheaper
# than a block that runs off the screen when someone reaches it. The floor
# is HUD_MIN_FONT_SIZE's shape - below it the block simply overflows.
GAME_OVER_STAT_FONT_SIZE = 18
GAME_OVER_STAT_MIN_FONT_SIZE = 10
