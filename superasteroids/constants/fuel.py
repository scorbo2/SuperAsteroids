"""Fuel pods and the fuel budget they replenish."""

# The craft's tank (spec: "Fuel"): fresh games start full; one unit is
# consumed per frame the craft ACTUALLY thrusts; at 0 the craft cannot
# thrust at all (no acceleration, no exhaust puffs, no thruster sound -
# rotation and weapons keep working). Between levels the tank CARRIES OVER
# and receives a flat bonus; a brand-new game constructs a fresh craft,
# which is what "restores" it to max - level starts must NOT refill it.
FUEL_MAX = 600                             # units, a fresh game's tank
FUEL_CONSUMPTION_PER_FRAME = 1             # per thrusting frame
# Issue #20's ``--no-fuel``: the rate handed to a craft whose tank is
# unlimited. It lives here rather than as a bare 0 at the wiring because a
# consumption RATE belongs beside the rate it replaces, and because this zero
# is load-bearing in a way a literal never is. A craft at this rate still
# reports itself as thrusting (so the exhaust puffs and the thruster loop stay
# honest), it simply never has anything to lose. Zero is also the only value
# that leaves issue #8's warning bands alone: a tank that cannot fall cannot
# cross a line downward, so an unlimited craft goes silent for free rather than
# by a special case added to the warning table.
UNLIMITED_FUEL_CONSUMPTION_PER_FRAME = 0
# The missile weapon's own tank (homing_missiles_enhancements.md - Fuel
# limit): every launch starts with HALF the craft's fresh-game fuel and is
# entirely independent of the craft's tank (launching never subtracts from
# it, and missiles cannot refuel - a fuel pod they touch still just
# detonates both). Lives here rather than in the missile section above
# because it derives from FUEL_MAX, which this section defines.
# Integer units on purpose: entities/missile clamps every burn at zero, so a
# fractional tank can never go negative even if FUEL_MAX or the rate stops
# being even (flooring the spec's FUEL_MAX / 2 is then at most one frame short
# of an exact half tank). The craft's tank has clamped the same way ever since
# issue #8 - its burns used to be the only unclamped fuel subtraction in the
# game, which mattered as soon as the power-5 regen perk made the tank
# fractional (a dry craft then burned straight past zero into a negative tank).
MISSILE_FUEL_MAX = FUEL_MAX // 2           # units, per missile at launch
FUEL_LEVEL_END_BONUS = 120                 # added on every level advance (clamped)
FUEL_POD_PICKUP = 60                       # added per pod collected (clamped)
# The two thresholds the whole fuel-warning system shares (issue #8): the
# HUD bar changes colour AT them and the spoken warnings fire as the tank
# DROPS THROUGH them (once per crossing, subject to the re-arm margin below).
# Kept as fractions of the tank so the HUD's 0..1 bar
# and the craft's unit tank compare against the same numbers however
# FUEL_MAX changes. Note the deliberate asymmetry the issue spells out:
# the yellow band INCLUDES its edges (25% and 10% are yellow), while a cue
# fires only strictly BELOW its threshold - sitting at exactly a quarter
# tank paints yellow in silence.
FUEL_LOW_FRACTION = 0.25                   # 25%: yellow band, "low fuel" cue
FUEL_CRITICAL_FRACTION = 0.10              # 10%: red band, "critical fuel" cue
# How far ABOVE its line the tank has to climb before a warning cue may be
# spoken again (issue #8's "each time the threshold is crossed"). The
# margin is what separates "crossed again" from "wobbled on the line": a fuel
# pod is +60 units - 10% of a fresh tank, so the issue's refuel-then-drain
# scenario re-arms every band it lifts past - while the power-5 regen perk
# drips 5/60 of a unit per coasting frame and cannot lift the tank this far
# before the next burn. Without it, tapping the throttle on a dry tank with a
# level-5 weapon in hand said "fuel depleted" several times a second.
FUEL_WARNING_REARM_FRACTION = 0.02         # 12 units of a 600-unit tank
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
