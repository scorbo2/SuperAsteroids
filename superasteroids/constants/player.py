"""The player craft: shape, and its full movement model."""

# The craft is an elongated triangle, 20 px wide (base) by 30 px tall
# (apex to base), drawn with a white outline and light gray fill.
PLAYER_SHAPE_WIDTH = 20
PLAYER_SHAPE_HEIGHT = 30
PLAYER_OUTLINE_WIDTH = 2
# Bounding circle for ALL collision checks, and the wrap margin (spec:
# "Collision detection" -> "Player craft: a simple 20px radius circle").
PLAYER_RADIUS = 20
# Screen-angle convention (degrees): 0 = +X axis, positive toward +Y
# (screen coordinates). "Up" is therefore -90, the craft's start heading.
PLAYER_START_ANGLE = -90.0
PLAYER_ROTATION_SPEED = 5.0            # degrees/frame while left/right held
PLAYER_ACCELERATION = 0.3              # px/frame^2 in facing dir while Up held
PLAYER_MAX_SPEED = 8.0                 # px/frame, clamped after thrust
PLAYER_FRICTION = 0.98                 # velocity multiplier/frame when not thrusting
PLAYER_STALL_SPEED = 0.05              # px/frame; below this, speed snaps to 0
# Issue #22's --newtonian hands the craft THIS rate instead of the 0.98 above:
# a velocity multiplier of 1.0 decays nothing, and the craft reads "at or
# above 1.0" as "no friction at all" - which retires PLAYER_STALL_SPEED with
# it, because a coast-to-stop snap under a frictionless sky would be the one
# dissipative rule left in the world. A RATE rather than a branch, for the
# same reason the fuel cheat is one: every physics rule keeps reading a number
# it already reads, and none of them learns a command line exists. Craft-only
# on purpose - mines and homing missiles coast under their own tuned drag, and
# the gravity-well tables are balanced against it (see
# constants/gravity_wells.py).
NEWTONIAN_FRICTION = 1.0               # velocity multiplier/frame: frictionless
