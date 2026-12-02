"""Fuel pods and the fuel budget they replenish."""

# The craft's tank (spec: "Fuel"): fresh games start full; one unit is
# consumed per frame the craft ACTUALLY thrusts; at 0 the craft cannot
# thrust at all (no acceleration, no exhaust puffs, no thruster sound -
# rotation and weapons keep working). Between levels the tank CARRIES OVER
# and receives a flat bonus; a brand-new game constructs a fresh craft,
# which is what "restores" it to max - level starts must NOT refill it.
FUEL_MAX = 600                             # units, a fresh game's tank
FUEL_CONSUMPTION_PER_FRAME = 1             # per thrusting frame
# The missile weapon's own tank (homing_missiles_enhancements.md - Fuel
# limit): every launch starts with HALF the craft's fresh-game fuel and is
# entirely independent of the craft's tank (launching never subtracts from
# it, and missiles cannot refuel - a fuel pod they touch still just
# detonates both). Lives here rather than in the missile section above
# because it derives from FUEL_MAX, which this section defines.
# Integer units on purpose: the craft's tank deals in whole units, and
# entities/missile clamps every burn at zero, so a fractional tank can never go
# negative even if FUEL_MAX or the rate stops being even (flooring the spec's
# FUEL_MAX / 2 is then at most one frame short of an exact half tank).
MISSILE_FUEL_MAX = FUEL_MAX // 2           # units, per missile at launch
FUEL_LEVEL_END_BONUS = 120                 # added on every level advance (clamped)
FUEL_POD_PICKUP = 60                       # added per pod collected (clamped)
# Passive regen granted when the player holds any weapon at power level 5.
# 5 units/second at 60 FPS = 1/12 unit per frame. The power level that unlocks
# it is spelled out (like the three own-weapon immunity levels) so the perk
# gate never has to compare against a bare 5.
FUEL_MAX_POWER_REGEN_POWER = 5
FUEL_MAX_POWER_REGEN_PER_FRAME = 5 / 60   # units/frame, capped at FUEL_MAX
# Independent per-event roll, applied to EVERY asteroid split or
# destruction event, whatever delivered the hit (spec: Fuel).
FUEL_POD_DROP_CHANCE = 0.02
# The pod itself (spec: Fuel): a rounded 20 px square drawn with a white
# border and a self-oscillating green fill. It drifts, wraps, and collides
# EXACTLY like a powerup icon, so the speed/grace constants are the shared
# powerup ones (POWERUP_SPEED, POWERUP_GRACE).
FUEL_POD_SIZE = 20                         # px, the drawn square
FUEL_POD_CORNER_RADIUS = 6
FUEL_POD_BORDER_WIDTH = 4                  # white border
# Bounding circle for ALL collision checks (spec: "Collision detection" -
# 12 px from the pod's center, regardless of the drawn square).
FUEL_POD_RADIUS = 12
# Fill color ping-pongs 0,128,0 -> 0,255,0 -> 0,128,0 ... at one green
# channel unit per frame (spec: Fuel).
FUEL_POD_GREEN_MIN = 128
FUEL_POD_GREEN_MAX = 255
