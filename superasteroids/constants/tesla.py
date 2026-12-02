"""Tesla arcs: the seventh weapon's chain-lightning bolt.

The shape of this weapon is new even if none of its parts are: it is the
only one whose damage is INSTANTANEOUS. The cannon, the mines, the wells and
the missiles all put a travelling or placed object between the craft and the
world and let a later frame settle the accounts; the tesla arc resolves the
moment it is cast and then lingers purely for the player's eyes. The arc
object therefore carries no ballistics at all - only the anchor point, the
power level AT CAST (so a bolt keeps the budget it was cast with even after
the player switches weapons, exactly like a mine's burst), and the list of
things it struck (which is all the drawing needs).

Contracts worth knowing before tuning anything here:

  - the press gate is a RELOAD cadence, the homing missiles' rule shape:
    any number of bolts may be live at once, but two casts can never be
    closer together than the table's reload. A blocked press scores no shot
    and plays no cue (spec: Weapons);
  - targets are chosen by the OWNING PASS, never by the weapon (same
    contract the missiles' salvo honors): the pass ranks the hazards by
    wrap-aware distance from the arc's ANCHOR - the spot the craft held when
    the bolt was cast - and hands the bolt up to its budget;
  - a hazard is struck by at most ONE bolt per frame (the pass keeps a
    claimed set), so two overlapping bolts pay out twice as many rocks, not
    the same rock twice;
  - the bolt cannot end the game: it only ever damages asteroids and saucers,
    so its pass answers ``None``.

Geometry: an arc never moves and never wraps; the bolt is drawn as the crow
flies between the anchor and each victim's CURRENT position, so a struck
rock that drifts takes its lightning with it (cosmetic, deliberate).
"""

from superasteroids.constants.colors import GREEN

# HUD label + powerup icon color, named so POWERUP_TYPES and TeslaArcs
# .LABEL_COLOR can never drift apart (same trick as MISSILE_LABEL_COLOR).
# GREEN is the palette's one weapon color nobody had claimed; it doubles as
# the fuel bar's color, but the two never share a screen region (the fuel
# line is the HUD's last row, the weapon row is not).
TESLA_LABEL_COLOR = GREEN

# Frames a spent bolt stays visible after it has resolved (its damage is
# dealt on the frame it is cast; what lingers is the light show).
TESLA_ARC_LIFETIME = 8
# Zigzag geometry of the drawn bolt: perpendicular kinks evenly spaced along
# the anchor->victim line. Purely cosmetic - no collision reads these.
TESLA_ARC_SEGMENTS = 6                # kinks per bolt
TESLA_ARC_JITTER = 14                 # px, max sideways kink offset
TESLA_ARC_WIDTH = 2                   # px, line width

# Power at which a bolt stops bothering with the split rules and deletes the
# rock whole (the laser/shield power-3 perk, same number by precedent).
TESLA_ARC_SPLIT_BYPASS_POWER = 3

# One row per power level (index = power_level - 1):
#   (targets per bolt, reload frames between casts).
# Reload is the ONLY press gate; the target budget is the weapon's growth.
TESLA_LEVEL_SPECS = (
    (1, 90),
    (2, 60),
    (2, 45),
    (3, 30),
    (4, 20),
)
