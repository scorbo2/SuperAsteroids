"""The palette: every RGB tuple the game draws with."""

BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
RED = (255, 0, 0)
GREEN = (0, 255, 0)
YELLOW = (255, 255, 0)
ORANGE = (255, 165, 0)
BROWN = (139, 69, 19)
LIGHT_BLUE = (173, 216, 230)
DODGER_BLUE = (30, 144, 255)             # homing missile HUD + powerup icon
CYAN = (0, 255, 255)
MAGENTA = (255, 0, 255)
LIGHT_RED = (255, 127, 127)
LIGHT_GRAY = (200, 200, 200)
DARK_GRAY = (64, 64, 64)
GRAY = (128, 128, 128)
ASTEROID_MIN_FILL = 72                         # 72,72,72  (random asteroid fills)
ASTEROID_MAX_FILL = 152                        # 152,152,152
FUEL_BAR_FG = (0, 255, 0)                      # bright green (same value as
                                               # GREEN; named per the spec's
                                               # suggested constants)
# Issue #8 retired the spec's "always bright green" bar: the fill wears the
# fuel warning bands (thresholds in constants/fuel.py) - yellow from 25% down
# to 10% inclusive, red below 10%. The trough follows the fill (a later,
# deliberate widening of the same idea): the gauge should read as one warning
# light, not as a coloured stick in a green groove. The spec's "dark green
# background" survives only as the green band's trough, and both departures sit
# on the disagreement list in tests/README.md.
FUEL_BAR_FG_LOW = YELLOW                       # the 10-25% "low fuel" band
FUEL_BAR_FG_CRITICAL = RED                     # below 10%, "critical fuel"
# Each trough is its own band's fill with the bright channels taken to
# 64/255 (~25%) - the recipe the spec's (0, 64, 0) already used for green.
# Keeping that one rule for all three bands is what guarantees the fill stays
# the brightest thing in the bar, so a yellow fill on a dark-yellow trough has
# the same contrast as a green fill ever had on dark green.
FUEL_BAR_BG = (0, 64, 0)                       # dark green (green band)
FUEL_BAR_BG_LOW = (64, 64, 0)                  # dark yellow (10-25% band)
FUEL_BAR_BG_CRITICAL = (64, 0, 0)              # dark red (below 10% band)
