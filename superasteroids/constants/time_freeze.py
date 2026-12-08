"""Time freeze: the eighth weapon's hold on the whole world.

Every other weapon's effect is an OBJECT - a slug, a beam, a mine, a well, a
rocket, a bolt - that joins a world list and is arbitrated by a collision pass.
The freeze has no object of its own: it is a property of the field ("the world
is stopped right now"), so its state lives on ``GameField`` (counted by
``entities/time_freeze.py``) and this module only carries the numbers.

Three contracts worth knowing before tuning anything here:

  - the weapon's meter IS its cooldown (issue #13's "the weapon needs to be
    recharged"): activation empties the bar and it refills over exactly
    ``TIME_FREEZE_COOLDOWN_BY_LEVEL``, so "ready" means "the cooldown has
    elapsed" and the HUD's charge bar reads as the ticket's bar with no extra
    HUD code (issue #6 reserves the row for any ChargedWeapon);
  - every cooldown is longer than every freeze, so a freeze cannot be re-fired
    the moment it wears off: the bar is still refilling when the world starts
    moving again, and a powerup icon of this type is what refills it on the
    spot (``Weapon.on_pickup``) - which is what makes the icon load-bearing
    for freezing twice in a row;
  - activation is NOT a shot (``Weapon.COUNTS_AS_SHOT``): "activating the freeze
    time weapon does not count as a 'shot'". Shots fired DURING a freeze by
    the other weapons score as always.

Geometry: there is none. The only thing this weapon puts on screen is the
flash - a solid overlay whose alpha falls linearly to zero over
``TIME_FREEZE_FLASH_FRAMES``, fired at the moment of activation only.
"""

from superasteroids.constants.colors import CYAN
from superasteroids.constants.display import FPS

# HUD label + powerup icon color, named so POWERUP_TYPES and TimeFreeze's
# LABEL_COLOR can never drift apart (same trick as TESLA_LABEL_COLOR). CYAN is
# the one palette colour no other weapon had claimed, and it is also the
# coldest thing in the pack, which is the message.
TIME_FREEZE_LABEL_COLOR = CYAN

# Peak opacity of the activation flash (issue #13: "the screen should flash"),
# and the frames it takes to fade to nothing. A tint rather than a blackout:
# the overlay is drawn over the HUD too, so at full white the player would lose
# the very screen they are reading to plan the next shot.
TIME_FREEZE_FLASH_ALPHA = 128
TIME_FREEZE_FLASH_FRAMES = 30

# One entry per power level, indexed by ``weapon.index()`` - the convention
# every other weapon table follows (SHIELD_RADII, MINE_LEVEL_SPECS, ...).
# The ticket's numbers, at FPS=60: 3/4/5/6/8 seconds of frozen world behind a
# 20/16/12/10/10 second cooldown.
TIME_FREEZE_FRAMES_BY_LEVEL = (
    3 * FPS,   # 180 frozen frames
    4 * FPS,   # 240
    5 * FPS,   # 300
    6 * FPS,   # 360
    8 * FPS,   # 480
)
TIME_FREEZE_COOLDOWN_BY_LEVEL = (
    20 * FPS,  # 1200 frames of recharge
    16 * FPS,  # 960
    12 * FPS,  # 720
    10 * FPS,  # 600
    10 * FPS,  # 600
)
