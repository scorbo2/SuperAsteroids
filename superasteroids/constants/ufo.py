"""Enemy UFOs: movement, shooting, lights and spawning."""

from superasteroids.constants.colors import CYAN, GREEN, RED, YELLOW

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
# The saucer's bounding circle for EVERY collision check (craft contact,
# every weapon, mines, gravity wells, powerup theft). Deliberately generous:
# the painted disc is 60x18, so this circle reaches 30 px past each side of it
# and 51 px past its top and bottom. It grew from the original spec's 30 px
# together with the disc-and-dome redesign: how scary a saucer is, is a
# difficulty knob, and this is the one that got turned.
UFO_RADIUS = 60
UFO_SPEED = 2                          # px/frame, straight-line drift
# A UFO has no velocity of its own - it drifts at the spec's constant 2
# px/frame along its heading - so anything that shoves it (a gravity well)
# accumulates a separate PUSH vector. This is that push's speed ceiling: the
# spec's own drift is never capped, only the external shove, so a well can
# definitely drag a saucer around but cannot launch it out of the game.
UFO_MAX_PUSH_SPEED = 5.0
UFO_SPAWN_ATTEMPTS = 50                # random tries for a safe spawn spot
UFO_MIN_INTERVAL = 15 * 60            # 900 frames (15s minimum between spawns)
UFO_MAX_INTERVAL = 60 * 60            # 3600 frames (60s maximum between spawns)
UFO_MAX_ACTIVE = 3                     # cap; an expired timer at cap just resets
UFO_DIRECTION_CHANGE_INTERVAL = 300    # frames between random deflections
UFO_TURN_MAX_DEGREES = 30              # max deflection, random left/right
UFO_FIRE_INTERVAL = 120                # frames between hostile shots
UFO_PROJECTILE_DISTANCE = 500          # half of the player's level 1 range
HOSTILE_FIRE_MESSAGE = "HOSTILE FIRE!"
