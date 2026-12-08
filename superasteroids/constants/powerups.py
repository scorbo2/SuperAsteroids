"""Powerup icons: types, spawn cadence and lifetimes."""

from superasteroids.constants.colors import BROWN, LIGHT_BLUE, RED, YELLOW
from superasteroids.constants.gravity_wells import GRAVITY_WELL_LABEL_COLOR
from superasteroids.constants.missiles import MISSILE_LABEL_COLOR
from superasteroids.constants.tesla import TESLA_LABEL_COLOR
from superasteroids.constants.time_freeze import TIME_FREEZE_LABEL_COLOR

POWERUP_RADIUS = 20                    # px
POWERUP_SPEED = 2                      # px/frame drift
POWERUP_INTERVAL = 30 * 60             # 1800 frames of active play
POWERUP_GRACE = 90                     # frames a fresh icon cannot be destroyed
POWERUP_SPAWN_ATTEMPTS = 50            # clearance-check tries for timer spawns
POWERUP_TYPES = (
    ("Cannon", YELLOW, "C"),           # (weapon name, icon color, label letter)
    ("Laser", LIGHT_BLUE, "L"),
    ("Shield", RED, "S"),
    # Shrapnel mine icon (spec: Powerups): brown circle, white "M". The name
    # matches ShrapnelMines.NAME so the HUD and powerup share one string.
    ("Shrapnel mines", BROWN, "M"),
    # Fifth weapon (not in the original spec's icon list): magenta circle,
    # white "G". The name matches GravityWells.NAME, as above.
    ("Gravity wells", GRAVITY_WELL_LABEL_COLOR, "G"),
    # Sixth weapon: dodger blue circle, white "H". The name matches
    # HomingMissiles.NAME, as above.
    ("Homing missiles", MISSILE_LABEL_COLOR, "H"),
    # Seventh weapon (appended, never inserted: this tuple's order IS the
    # slot/hotkey order). Green circle, white "T". The name matches
    # TeslaArcs.NAME, as above.
    ("Tesla arcs", TESLA_LABEL_COLOR, "T"),
    # Eighth weapon (issue #13), appended like every one before it: a cyan
    # circle with a white "F". The name matches TimeFreeze.NAME, as above.
    # F is claimed here and ONLY here as a badge - the --debug fuel-pod cheat
    # keeps F (see states/debug.py, which spells out why the eighth weapon's
    # cheat key had to be a different letter).
    ("Time freeze", TIME_FREEZE_LABEL_COLOR, "F"),
)
POWERUP_COLORS = {name: color for name, color, _letter in POWERUP_TYPES}
POWERUP_LETTERS = {name: letter for name, _color, letter in POWERUP_TYPES}
# Chance of a powerup drop on every asteroid split/destruction event, by
# level; level 5+ clamps to the last entry (1%).
POWERUP_DROP_CHANCES = (0.08, 0.06, 0.04, 0.02, 0.01)
