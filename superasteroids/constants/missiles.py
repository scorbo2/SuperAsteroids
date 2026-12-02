"""Homing missiles: airframe, fuel, guidance and per-level specs."""

from superasteroids.constants.colors import DODGER_BLUE, LIGHT_GRAY, WHITE
from superasteroids.constants.player import PLAYER_MAX_SPEED

# The sixth weapon: a rocket you fire and forget. One press launches one (or,
# from level 3, two) light gray cylinder(s) from the craft's tip; each one
# locks onto the nearest asteroid or UFO (wrap-aware, see
# entities/missile.rank_targets_by_distance) and steers into it. Anything it
# touches dies outright - a missile is a warhead, so the usual asteroid split
# rules are skipped, and the rock is destroyed whole.
#
# The flight law is deliberately the CRAFT's, not a new one: the spec gives
# the missile "the same ... acceleration/max speed characteristics as the
# player's ship" and "the same rotation rate", so MISSILE thrust reuses
# PLAYER_ACCELERATION / PLAYER_MAX_SPEED and MISSILE steering reuses
# PLAYER_ROTATION_SPEED. Nothing here duplicates those numbers; the missile
# entity imports them. Tuning the craft's flight model therefore re-tunes the
# missile weapon on purpose.
#
# Contracts worth knowing before tuning anything here:
#   - each missile carries its OWN fuel (MISSILE_FUEL_MAX, defined in the
#     fuel section below because it derives from FUEL_MAX), consumed at the
#     craft's rate while it thrusts. It never touches the craft's tank -
#     launching never subtracts from it, and missiles still fly when the
#     craft is on fumes - and a missile that runs dry coasts to a stop under
#     the craft's friction law instead of parking at speed. It still never
#     expires on distance the way a cannon shot does: it leaves play only by
#     hitting something, being shot down, or the end of the level;
#   - the warhead stays armed after the fuel is gone: ANY game object that
#     touches a spent missile (mines, wells, shots, rocks, saucers, out-of-
#     grace drops - even the craft, below power 5) still detonates it under
#     the usual rules. That keeps the thruster SFX loop keyed on ACTUAL
#     burning, not mere presence: it runs while the craft thrusts OR any
#     missile is still burning;
#   - missiles LEAD their lock (see MISSILE_LEAD_FACTOR below): they steer at
#     a point ahead of the target rather than at the target, recomputed every
#     frame, with the aim point never further AHEAD of the target than the
#     current missile-target gap (MISSILE_LEAD_MAX_TARGET_SPEED). Neither the
#     lead nor the aim point is ever drawn, per spec;
#   - NO IN-PLAY CAP, only a reload cadence. The press gate is the per-level
#     RELOAD below, not a count of live missiles - so a blocked press is a
#     press inside the reload window, and (like every other blocked
#     activation) it scores no shot and plays no sound;
#   - missiles are NOT immune to gravity-well pull, and their own crush cores
#     shoot them down like any other hazard;
#   - missiles pass through EACH OTHER (they never engage a sibling), and
#     below power 5 through nothing else: a missile that comes back around
#     onto the ship that fired it is a FRIENDLY FIRE game over.
#
# Geometry. The drawn silhouette is exactly MISSILE_LENGTH x MISSILE_WIDTH
# (a 20x6 cylinder with a chamfered nose so the heading is legible); the
# bounding circle used for EVERY collision check is MISSILE_RADIUS, half the
# length - the same "bounding circle, not exact shape" rule the craft and
# the UFOs live by.
MISSILE_LENGTH = 20                      # px, nose to tail
MISSILE_WIDTH = 6                        # px, across
MISSILE_RADIUS = 10                      # px, bounding circle for collisions
MISSILE_BODY_COLOR = LIGHT_GRAY          # spec: the missile itself is light
                                         # gray - DODGER_BLUE belongs to the
                                         # icon and the HUD, never the body
MISSILE_OUTLINE_COLOR = WHITE
# Frames after launch during which a missile cannot hit its own craft (the
# spec's grace period; it impacts everything else from frame one).
MISSILE_SELF_GRACE = 30
# Lead targeting (homing_missiles_enhancements.md - Target tracking): the
# missile steers at a point AHEAD of its target, offset along the target's
# velocity by
#     lead_distance = distance(missile, target) * target_speed * MISSILE_LEAD_FACTOR
# so the lead grows in direct proportion to BOTH the missile-target distance
# and the target's speed (approaching zero for a slow and/or near target) and
# is recomputed every frame as the two close. The factor is the inverse of
# the craft's top speed: at 8 px/frame the rocket covers the gap in
# distance/8 frames, and the target moves target_speed * (distance/8) in that
# time - the classic intercept estimate, expressed in numbers the spec
# already owns rather than a fresh magic number.
MISSILE_LEAD_FACTOR = 1.0 / PLAYER_MAX_SPEED
# The lead's CEILING, expressed as a target speed (see
# entities/missile.lead_point, which clamps the target speed to this before
# scaling). The formula's own consequence is that a target moving at exactly
# the missile's top speed gets a lead of one full gap, so clamping the speed
# here is equivalent to "never aim further AHEAD of the target than the
# missile-target distance itself".
#
# Why it needs clamping at all: ASTEROID_SPEED_INCREMENT_PER_LEVEL has no cap,
# so by roughly level 20 rocks outrun the 8 px/frame rocket and the raw
# formula returns a lead LARGER than the gap - an aim point flung out past the
# intercept it is supposed to be estimating, wrapping to wherever the torus
# puts it. A missile can physically never catch a target faster than itself,
# so the ceiling gives away no lead the guidance could actually have used.
MISSILE_LEAD_MAX_TARGET_SPEED = PLAYER_MAX_SPEED
#
# KNOWN LIMITATION (inherited from the spec, NOT a regression - filed as an
# issue). The formula drives the lead towards zero as target speed falls (the
# spec asks for exactly that: "a very slow and/or very near target has a lead
# distance approaching zero"), so a nearly-parked rock is still pursued
# dead-on. Pure pursuit at PLAYER_MAX_SPEED / PLAYER_ROTATION_SPEED turns in
# ~92 px, against a MISSILE_RADIUS + asteroid contact radius of ~50 px, so the
# rocket can circle such a target indefinitely. Measured over 200 randomly
# aimed shots: a stationary asteroid connects 73/200 (identical to the
# pre-enhancement pure-pursuit build), while a MOVING one is where leading
# pays - a 1.5 px/frame rock goes 119/200 -> 176/200 and an 8 px/frame rock
# 136/200 -> 196/200. Curing the parked case needs a term the spec forbids (a
# constant lead floor, or a turn-radius-aware aim offset).

# A two-missile salvo is launched side by side rather than exactly on top of
# itself, so a level-3 press is visibly two rockets. Purely cosmetic: every
# lock is chosen by the state's targeting pass, never by spawn position.
MISSILE_SALVO_LATERAL_OFFSET = 6         # px, each side of the craft's axis
# HUD label + powerup icon color, named so POWERUP_TYPES and HomingMissiles
# .LABEL_COLOR can never drift apart (same trick as GRAVITY_WELL_LABEL_COLOR).
MISSILE_LABEL_COLOR = DODGER_BLUE
# Power level at which the player becomes immune to their OWN missiles (they
# pass through the craft harmlessly). Keyed on the CURRENT weapon, exactly
# like the mine and gravity-well level-5 perks: switching weapons hands the
# old missiles their teeth back.
MISSILE_SELF_IMMUNE_POWER = 5
# One row per power level (index = power_level - 1):
#   (missiles per launch, reload frames between launches).
# The cadence is the ONLY press gate, and it is counted in frames of ACTIVE
# play (the weapon's update() never runs during the level intro or a pause).
# Level 3 buys a second rocket for the same 30-frame cadence - the pair locks
# onto the nearest and the next-nearest hazards - and level 4 halves the wait.
# Level 5 keeps level 4's cadence and adds the self-immunity perk above.
MISSILE_LEVEL_SPECS = (
    (1, 90),
    (1, 30),
    (2, 30),
    (2, 15),
    (2, 15),
)
# A missile shot down by the player's own cannon/laser/shield/mine blast, by
# an enemy bullet, or by a gravity well makes NO sound: sfx/README.md defines
# no "missile destroyed" cue, and inventing one would put an unexplained
# sample in the pack. It does scatter a little light-gray wreckage (see
# effects.particles.spawn_destruction_explosion) so an interception is at
# least visible.
