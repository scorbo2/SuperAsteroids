"""Enemy UFOs: movement, shooting, armor, rewards and spawning."""

from superasteroids.constants.colors import (
    CYAN,
    GREEN,
    LIGHT_RED,
    ORANGE,
    RED,
    YELLOW,
)
from superasteroids.constants.weapons import CANNON_PROJECTILE_DISTANCE

# Per the spec ("Enemy UFOs"): a hostile that drifts in a straight line,
# deflects periodically, and fires at the craft. Every timer here is counted
# in frames of ACTIVE play, so pause (and level intros) suspend it for free.
UFO_OVAL_WIDTH = 60                    # px, saucer disc is 60 wide...
UFO_OVAL_HEIGHT = 18                   # ...by 18 tall (flat disc shape)
UFO_OUTLINE_WIDTH = 2                  # px, matches the other outlines
UFO_BODY_COLOR = (180, 180, 200)       # metallic silver-gray saucer body
UFO_DOME_WIDTH = 30                    # px, the dome on top of the disc
UFO_DOME_HEIGHT = 20                   # px, dome height
UFO_DOME_COLOR = (80, 220, 255)        # cyan-blue dome
UFO_LIGHT_COUNT = 6                    # colored lights around the disc rim
UFO_LIGHT_RADIUS = 3                   # px per light
UFO_LIGHT_COLORS = (YELLOW, GREEN, RED, CYAN)  # cycling rim light colors
UFO_LIGHT_DEAD_COLOR = (60, 60, 70)    # a burned-out rim light (armor gone)
# The saucer's bounding circle for EVERY collision check (craft contact,
# every weapon, mines, gravity wells, powerup theft). Deliberately generous:
# the painted disc is 60x18, so this circle reaches 30 px past each side of it
# and 51 px past its top and bottom. It grew from the original spec's 30 px
# together with the disc-and-dome redesign: how scary a saucer is, is a
# difficulty knob, and this is the one that got turned.
UFO_RADIUS = 60
# The saucer's PAINT reach on each axis: how far the drawn disc and dome
# extend from the centre, and therefore the margin the screen wrap uses. Kept
# deliberately apart from UFO_RADIUS above - that circle says how far the
# DANGER reaches, these say how far the PICTURE reaches. Conflating the two let
# a saucer drift 30 px (horizontally) to 51 px (vertically) with nothing
# rendered at all while its hum loop kept playing, which is not a difficulty
# knob but a rendering hole with a hitbox attached to it. Wrapping by the paint
# reach means the saucer hangs off the seam, clipped, and is never fully
# invisible - which is how a wrap is supposed to LOOK.
#
# The vertical margin is the counter-intuitive one. From the centre the shape
# reaches 16 px UP (the dome) but only 9 px DOWN (the disc's bottom edge), and
# it is the SMALLER reach that must gate the wrap: give the centre 16 px past
# the top edge and the disc re-enters with all of its paint still off-screen.
# The disc is symmetric horizontally, so half its width is the reach there.
#
# Both values then drop ONE more pixel, and that is not fudge: a pygame Rect of
# width W centred at x occupies columns x-W/2 .. x+W/2-1, so a 60 px disc
# centred at -30 covers -60..-1 - nothing on screen - and only at -29 does its
# first column appear. Half the extent is the reach of the geometry, one less
# is the reach of the PIXELS, and the wrap has to follow the pixels.
# tests/test_ufo.py::TestWrapVisibility renders every position the band allows
# and reads the result back, which is what found this.
UFO_WRAP_MARGIN_X = UFO_OVAL_WIDTH // 2 - 1   # 29 px
UFO_WRAP_MARGIN_Y = UFO_OVAL_HEIGHT // 2 - 1  # 8 px, the disc's DOWNWARD reach
# A saucer's OWN drift speed. Level 1 keeps the spec's 2 px/frame; the
# increment below is what makes a level-6 saucer a different proposition than
# a level-1 one (issue #3), and the ceiling is what keeps one readable: a
# saucer teleports around the field at 8 px/frame and the player can no
# longer read where it is going.
UFO_SPEED = 2                          # px/frame, level 1 straight-line drift
UFO_SPEED_INCREMENT_PER_LEVEL = 0.25   # px/frame per level past the first
UFO_MAX_SPEED = 4.0                    # px/frame ceiling, whatever the level
# A saucer has no velocity of its own - it drifts at its level's speed along
# its heading - so anything that shoves it (a gravity well) accumulates a
# separate PUSH vector. This is that push's speed ceiling: the spec's own drift
# is never capped, only the external shove, so a well can definitely drag a
# saucer around but cannot launch it out of the game.
UFO_MAX_PUSH_SPEED = 5.0
UFO_SPAWN_ATTEMPTS = 50                # random tries for a safe spawn spot
UFO_MIN_INTERVAL = 15 * 60            # 900 frames (15s minimum between spawns)
UFO_MAX_INTERVAL = 60 * 60            # 3600 frames (60s maximum between spawns)
UFO_MAX_ACTIVE = 3                     # cap; an expired timer at cap just resets
UFO_DIRECTION_CHANGE_INTERVAL = 300    # frames between random deflections
UFO_TURN_MAX_DEGREES = 30              # max deflection, random left/right
UFO_FIRE_INTERVAL = 120                # frames between hostile shots

# ------------------------------------------------------- armor (issue #3)
# A saucer used to die to any single hit, which made it a nuisance rather
# than a threat. Armor points scale with the level the saucer spawned on
# (+1 every UFO_EXTRA_HIT_EVERY_LEVELS levels), so the saucers of a late game
# are worth the three powerups they pay out.
UFO_BASE_HITS = 1                      # a level-1 saucer still dies to one hit
UFO_EXTRA_HIT_EVERY_LEVELS = 2         # +1 armor point on this cadence
UFO_MAX_HITS = 8                       # ceiling: level 15 and beyond all take 8
# How much each kind of attack takes off the armor. "Heavy" is the damage an
# attack already does to an asteroid's split rules (a missile warhead deletes
# rocks outright, and a power-3 beam or ring bypasses the split entirely), so
# the same attacks punch through a saucer twice as hard.
UFO_DAMAGE_STANDARD = 1                # any cannon shot, mine, or shrapnel
UFO_DAMAGE_HEAVY = 2                   # missile warhead, power-3+ beam or ring
# Feedback for a hit that did NOT kill: the saucer flashes this long, so a
# player who emptied a magazine into one knows every shot landed.
UFO_HIT_FLASH_FRAMES = 12
UFO_HIT_FLASH_COLOR = LIGHT_RED

# ------------------------------------------------- hostile shot scaling
# The spec's "level 1 cannon projectile with half the range" is the LEVEL 1
# saucer's shot. Speed and travel budget both grow with the saucer's level;
# the travel budget's ceiling is deliberately the player's own level-1 range,
# so a saucer can reach as far as the player can throw a shot but never
# further. The speed ceiling keeps a late-game slug inside the range of the
# existing collision steps (nothing in the game does swept collision).
UFO_PROJECTILE_DISTANCE = 500          # level 1: half the player's range
UFO_PROJECTILE_DISTANCE_INCREMENT_PER_LEVEL = 125   # px, level 5 = player's own
UFO_PROJECTILE_MAX_DISTANCE = CANNON_PROJECTILE_DISTANCE  # px ceiling
# Level 1 hostile shots are the spec's plain yellow. The color band is the
# player's only cue that THIS saucer shoots harder than the last one, because
# a bullet's travel budget is invisible.
UFO_PROJECTILE_COLORS = (YELLOW, ORANGE, RED)
UFO_PROJECTILE_COLOR_LEVEL_BAND = 2    # levels per color step (1-2, 3-4, 5+)
UFO_PROJECTILE_SPEED = 6               # px/frame, level 1 (the player's own)
UFO_PROJECTILE_SPEED_INCREMENT_PER_LEVEL = 0.5
UFO_PROJECTILE_MAX_SPEED = 9.0         # px/frame ceiling

# ------------------------------------------------------ destruction payout
# A downed saucer ALWAYS pops this many drops (issue #3) - unlike an
# asteroid's drop, it is not a chance roll. Each slot is independently an
# upgrade icon or a fuel pod, which is why one wreck can pay fuel, upgrades,
# or the awkward mix of both.
UFO_DROP_COUNT_RANGE = (1, 3)          # random count per saucer destroyed
UFO_DROP_POWERUP_CHANCE = 0.5          # else a fuel pod, per drop
# Drops are spread evenly around the wreck on a ring this wide rather than
# stacked on its center: three icons in the same pixel are one pickup run, and
# the ring is smaller than UFO_RADIUS, so a second saucer parked on the wreck
# can still swallow the whole payout before the player reaches it.
UFO_DROP_SPREAD_RADIUS = 45            # px from the wreck's center

HOSTILE_FIRE_MESSAGE = "HOSTILE FIRE!"
