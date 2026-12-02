"""Tesla arcs weapon: instant chain lightning from the craft's position.

The seventh weapon, and the only one whose shot never travels: the cannon
throws slugs, the laser paints a beam, the mines/wells plant objects and the
missiles launch rockets - all of them set something in motion and let a
later frame settle the accounts. A tesla bolt instead STRIKES: the owning
pass resolves its targets on the frame it lands, and the arc object that
survives is a light show with a lifetime.

Per the power-level table (TESLA_LEVEL_SPECS in constants/tesla.py):
  - each PRESS casts exactly ONE bolt at the craft's current position
    (holding the bar does nothing - the owning state only fires on KEYDOWN,
    as every other weapon does);
  - the press gate is a per-power-level RELOAD, not an in-play cap (the
    missiles' rule shape, for the same reason: bolts are cheap and short-
    lived, so counting live ones would gate nothing). A press inside the
    window is BLOCKED - not a successful activation - so the owning state
    records no shot and plays no cue;
  - the weapon deliberately does NOT pick the bolt's targets. It spawns the
    bolt with its power level (which carries the target budget and the
    split-bypass perk, exactly like a mine carries its burst size), and the
    tesla pass ranks hazards by distance from the bolt's anchor - the
    nearest first, and never the same hazard twice in one frame across all
    live bolts, which is a rule of the PASS because it is a rule about who
    else is shooting this frame;
  - like the missiles' reload, the countdown ticks in frames of ACTIVE play
    and keeps counting while holstered (issue #2): a detour through another
    slot must never cost the player the wait.

Contract note: the base ``on_press`` receives "the in-play list this press
feeds" (see ``GameState._press_target_list``). For this weapon that is the
live-ARC list - handed over for the new bolt to join, never measured
against.
"""

from superasteroids.constants import TESLA_LABEL_COLOR, TESLA_LEVEL_SPECS
from superasteroids.entities.tesla_arc import TeslaArc
from superasteroids.weapons.base import Weapon


class TeslaArcs(Weapon):

    NAME = "Tesla arcs"
    LABEL_COLOR = TESLA_LABEL_COLOR

    def __init__(self, power_level: int = 1):
        super().__init__(power_level)
        # Frames until the next cast is permitted. 0 = ready to fire.
        self._frames_until_reloaded = 0

    # ----------------------------------------------------------------- reading

    @property
    def reloading(self) -> bool:
        return self._frames_until_reloaded > 0

    # ----------------------------------------------------------------- firing

    def on_press(self, craft, arcs_in_play) -> bool:
        if self.reloading:
            return False  # inside the reload window: NOT a shot (spec: Weapons)
        # Arming the reload happens here, not in the spawn, for the missiles'
        # reason: the cadence is spent even by a cast the caller discards.
        self._frames_until_reloaded = self.reload_frames
        # The bolt anchors on the craft's CURRENT position and carries this
        # weapon's power: budget and split-bypass ride with the bolt, not
        # with whatever weapon the player is holding when it resolves.
        arcs_in_play.append(TeslaArc(
            x=craft.x, y=craft.y, power_level=self.power()))
        return True

    @property
    def reload_frames(self) -> int:
        return TESLA_LEVEL_SPECS[self.index()][1]

    def update(self, space_held: bool) -> None:
        """Tick the reload. A bolt is cast and gone; the bar's state is
        irrelevant afterwards, and this hook only runs in the playing phase -
        so the cadence counts frames of ACTIVE play for free (the missiles'
        reasoning, unchanged)."""
        if self.reloading:
            self._frames_until_reloaded -= 1

    def holstered_update(self) -> None:
        """Out of hand, the cadence keeps counting (issue #2) - see
        HomingMissiles.holstered_update for why freezing it would charge
        the player for a weapon-switch they already paid for."""
        self.update(space_held=False)
