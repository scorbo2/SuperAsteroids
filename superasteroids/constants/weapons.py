"""Shared weapon-system budget plus the cannon, laser and shield weapons."""

from superasteroids.constants.colors import CYAN, ORANGE, WHITE, YELLOW

# Shared by the charged weapons (Laser + Ramming Shield): 100 units of
# charge, activation blocked below 20, power levels capped at 4.
WEAPON_CHARGE_MAX = 100
WEAPON_MIN_ACTIVATE_CHARGE = 20
MAX_WEAPON_POWER = 5

# ------------------------------------------------------------- cannon
CANNON_PROJECTILE_SIZE = 2             # px: projectiles are 2x2 square blocks
CANNON_PROJECTILE_SPEED = 6            # px/frame added to craft velocity
CANNON_PROJECTILE_DISTANCE = 1000      # px cumulative travel before expiring
                                        # (wraps are transparent to this counter)
CANNON_MAX_PROJECTILES_L1 = 3          # in-flight cap at power level 1
CANNON_PROJECTILE_SIZE_L3 = 4          # px: level 3 projectiles are 4x4 blocks
CANNON_PROJECTILE_SPEED_L3 = 8         # px/frame (levels 1-2 stay at 6)
CANNON_PROJECTILE_SIZE_L4 = 6          # px: level 4 projectiles are 6x6 blocks (+2 from L3)
CANNON_PROJECTILE_SPEED_L4 = 10        # px/frame (+2 from L3)
CANNON_PROJECTILE_SIZE_L5 = 8          # px: level 5 projectiles are 8x8 blocks (+2 from L4)
CANNON_ARC_DEGREES_L2 = 20             # the 3-shot fan, levels 2 and 3
CANNON_MAX_PROJECTILES_L2 = 9          # in-flight cap at power level 2
# One row per power level (index = power_level - 1):
# (shots per press, arc degrees, projectile size, speed, color, in-flight cap).
# cap None = unlimited (level 3). A press is blocked when in_flight +
# shots_per_press would exceed the cap - which reproduces the spec's level 1
# rule ("cap of 3") and level 2 rule ("more than 6 in flight -> nothing").
CANNON_LEVEL_SPECS = (
    (1, 0, CANNON_PROJECTILE_SIZE, CANNON_PROJECTILE_SPEED, YELLOW,
     CANNON_MAX_PROJECTILES_L1),
    (3, CANNON_ARC_DEGREES_L2, CANNON_PROJECTILE_SIZE, CANNON_PROJECTILE_SPEED,
     ORANGE, CANNON_MAX_PROJECTILES_L2),
    (3, CANNON_ARC_DEGREES_L2, CANNON_PROJECTILE_SIZE_L3,
     CANNON_PROJECTILE_SPEED_L3, WHITE, None),
    (3, CANNON_ARC_DEGREES_L2, CANNON_PROJECTILE_SIZE_L4,
     CANNON_PROJECTILE_SPEED_L4, CYAN, None),
    (3, CANNON_ARC_DEGREES_L2, CANNON_PROJECTILE_SIZE_L5,
     CANNON_PROJECTILE_SPEED_L4, ORANGE, None),
)
CANNON_SELF_GRACE = 30                 # frames a projectile cannot hit its own craft
FRIENDLY_FIRE_MESSAGE = "FRIENDLY FIRE!"

# -------------------------------------------------------------- laser
# One tuple per power level (index = power_level - 1). Level 3 keeps level 2's
# drain/recharge rates and goes white (the beam color is derived in Laser).
# Level 4 extends the beam to 200 px; level 5 extends to 250 px and turns orange.
LASER_WIDTHS = (1, 2, 3, 4, 5)         # px
LASER_LENGTHS = (100, 125, 150, 200, 250)  # px, from the craft's tip
LASER_DRAIN = (3, 2, 2, 2, 2)          # charge units/frame while the key is held
LASER_RECHARGE = (1, 2, 2, 2, 2)       # charge units/frame once released
LASER_SAMPLE_STEP = 2                  # px per collision sample (spec suggestion)

# ------------------------------------------------------------- shield
# One value per power level (index = power_level - 1). The ring grows modestly
# (35, 35, 40, 50 px) and then jumps 50 px in one step at level 5, where it is
# also drawn 10 px thick and turns orange (RammingShield.shield_color; levels
# 1-4 are red). Drain eases from 5 to 2 units/frame, recharge steps from 1 to 3
# at level 2 and stays there. The big level-5 ring is the weapon's "walk
# through the asteroid field" reward, and it is what the bounce divisors below
# were rebalanced around.
SHIELD_RADII = (35, 35, 40, 50, 100)    # px around the craft
SHIELD_BORDER_WIDTHS = (1, 2, 4, 5, 10) # px
SHIELD_DRAIN = (5, 3, 3, 2, 2)         # charge units/frame while the key is held
SHIELD_RECHARGE = (1, 3, 3, 3, 3)      # charge units/frame once released
# Ramming bounce speed = impacting radius / divisor (spec: 40 px rock at
# level 1 -> 40/5 = 8 px/frame, the craft's max speed).
SHIELD_BOUNCE_DIVISORS = (5, 8, 10, 10, 10)
