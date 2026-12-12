"""The player craft: the classic flight model, the fuel tank, and the bounce.

Spec: SuperAsteroids2.md - "Ship physics", "Fuel", "Ramming Shield" (the
bounce), "Collision detection". The craft owns NO weapons, so nothing here
touches projectiles.
"""

import math

import pytest

from superasteroids.constants import (
    FUEL_CONSUMPTION_PER_FRAME,
    FUEL_CRITICAL_FRACTION,
    FUEL_LOW_FRACTION,
    FUEL_MAX,
    FUEL_MAX_POWER_REGEN_PER_FRAME,
    FUEL_POD_PICKUP,
    FUEL_WARNING_REARM_FRACTION,
    NEWTONIAN_FRICTION,
    PLAYER_ACCELERATION,
    PLAYER_FRICTION,
    PLAYER_MAX_SPEED,
    PLAYER_RADIUS,
    PLAYER_ROTATION_SPEED,
    PLAYER_STALL_SPEED,
    PLAYER_START_ANGLE,
    UNLIMITED_FUEL_CONSUMPTION_PER_FRAME,
)
from superasteroids.entities.player import PlayerCraft, player_hits_asteroid
from superasteroids.sound import (
    SPEECH_FUEL_CRITICAL,
    SPEECH_FUEL_DEPLETED,
    SPEECH_FUEL_LOW,
)

SCREEN = (800, 600)
WIDTH, HEIGHT = SCREEN
UP = -1      # ``turning`` is -1 / 0 / +1, never a key code (see craft docstring)
RIGHT = 1


# ------------------------------------------------------------------ rotation

class TestRotation:
    def test_construction_should_face_up_with_no_velocity(self):
        # GIVEN a craft at (100, 200) - a level start
        craft = PlayerCraft(100.0, 200.0)

        # THEN it is parked, facing up (screen angles: -90 is "up"), with a
        # full tank (a brand-new game restores fuel; see TestFuel):
        assert (craft.x, craft.y) == (100.0, 200.0)
        assert craft.angle == PLAYER_START_ANGLE
        assert (craft.vx, craft.vy) == (0.0, 0.0)
        assert craft.fuel == FUEL_MAX

    @pytest.mark.parametrize("turning, expected_delta", [
        (UP, -PLAYER_ROTATION_SPEED),
        (RIGHT, +PLAYER_ROTATION_SPEED),
        (0, 0.0),
    ])
    def test_update_should_turn_by_exactly_one_frames_rate(self, turning,
                                                           expected_delta):
        # GIVEN a craft facing up
        craft = PlayerCraft(400.0, 300.0)
        before = craft.angle

        # WHEN one frame runs with a turn intent, THEN the nose moved by the
        # spec's 5 deg/frame and nothing else moved:
        craft.update(thrusting=False, turning=turning, width=WIDTH, height=HEIGHT)
        assert (craft.angle - before + 180.0) % 360.0 - 180.0 == \
            pytest.approx(expected_delta)
        assert (craft.x, craft.y) == (400.0, 300.0)

    def test_update_with_no_turn_key_should_stop_turning_immediately(self):
        # GIVEN a craft that was turning, WHEN the key is released (turning
        # 0), THEN rotation stops on that very frame (spec: "release stops
        # rotation"):
        craft = PlayerCraft(400.0, 300.0)
        craft.update(thrusting=False, turning=RIGHT, width=WIDTH, height=HEIGHT)
        after_release = craft.angle
        craft.update(thrusting=False, turning=0, width=WIDTH, height=HEIGHT)
        assert craft.angle == after_release

    def test_update_should_keep_wrapping_the_heading(self):
        # GIVEN a craft facing 358 deg, WHEN it turns right for three frames,
        # THEN the heading stays inside [0, 360) rather than running off to
        # 373 (every consumer takes cos/sin of it, but the HUD-less sanity
        # matters for the missile's turn math too):
        craft = PlayerCraft(400.0, 300.0)
        craft.angle = 358.0
        for _ in range(3):
            craft.update(thrusting=False, turning=RIGHT, width=WIDTH, height=HEIGHT)
        assert 0.0 <= craft.angle < 360.0
        assert craft.angle == pytest.approx((358.0 + 3 * PLAYER_ROTATION_SPEED)
                                            % 360.0)


# ---------------------------------------------------------------- movement

class TestThrustAndFriction:
    def test_update_with_thrust_should_accelerate_along_the_heading(self):
        # GIVEN a craft facing up, parked
        craft = PlayerCraft(400.0, 300.0)

        # WHEN it thrusts for one frame, THEN it gained the spec's 0.3
        # px/frame^2 straight along its nose (up is -Y in screen space):
        thrust_applied = craft.update(thrusting=True, turning=0, width=WIDTH, height=HEIGHT)
        assert thrust_applied is True
        assert craft.vx == pytest.approx(0.0)
        assert craft.vy == pytest.approx(-PLAYER_ACCELERATION)

    def test_update_with_thrust_should_never_exceed_max_speed(self):
        # GIVEN a craft pinned against its ceiling
        craft = PlayerCraft(400.0, 300.0)
        craft.angle = 0.0

        # WHEN it burns for 500 frames - hundreds of them past the cap -
        # THEN the speed never rises above the spec's 8 px/frame:
        for _ in range(500):
            craft.update(thrusting=True, turning=0, width=WIDTH, height=HEIGHT)
            assert craft.speed <= PLAYER_MAX_SPEED + 1e-9
        assert craft.speed == pytest.approx(PLAYER_MAX_SPEED)

    def test_update_with_thrust_should_preserve_heading_when_capping(self):
        # GIVEN a craft already at max speed diagonally, nose along that same
        # diagonal (screen angles: +45 is down-and-right):
        craft = PlayerCraft(400.0, 300.0)
        craft.angle = 45.0
        craft.vx = PLAYER_MAX_SPEED / math.sqrt(2)
        craft.vy = PLAYER_MAX_SPEED / math.sqrt(2)
        before = math.atan2(craft.vy, craft.vx)

        # WHEN it thrusts along the same diagonal, THEN the cap scales the
        # vector rather than rotating it (a hard clamp on vx alone would
        # bend the ship off its own heading):
        craft.update(thrusting=True, turning=0, width=WIDTH, height=HEIGHT)
        assert math.atan2(craft.vy, craft.vx) == pytest.approx(before)
        assert craft.speed == pytest.approx(PLAYER_MAX_SPEED)

    def test_update_without_thrust_should_apply_friction(self):
        # GIVEN a drifting craft, WHEN a coasting frame runs, THEN the
        # velocity was multiplied by the friction constant (spec: gradual
        # slowing) and nothing accelerated:
        craft = PlayerCraft(400.0, 300.0)
        craft.vx = 4.0
        craft.update(thrusting=False, turning=0, width=WIDTH, height=HEIGHT)
        assert craft.vx == pytest.approx(4.0 * PLAYER_FRICTION)

    def test_update_without_thrust_should_snap_to_a_clean_stop(self):
        # GIVEN a craft creeping under the stall threshold, WHEN it coasts,
        # THEN the velocity snaps to exactly zero (spec: "stop cleanly
        # instead of coasting forever"):
        craft = PlayerCraft(400.0, 300.0)
        craft.vx = PLAYER_STALL_SPEED / 2
        craft.vy = PLAYER_STALL_SPEED / 2
        craft.update(thrusting=False, turning=0, width=WIDTH, height=HEIGHT)
        assert (craft.vx, craft.vy) == (0.0, 0.0)

    def test_update_should_integrate_position_after_the_velocity_change(self):
        # GIVEN a parked craft facing right, WHEN it thrusts, THEN it moved by
        # the velocity the frame just gave it (one step of Euler integration,
        # i.e. 0.3 px, not 0):
        craft = PlayerCraft(400.0, 300.0)
        craft.angle = 0.0
        craft.update(thrusting=True, turning=0, width=WIDTH, height=HEIGHT)
        assert craft.x == pytest.approx(400.0 + PLAYER_ACCELERATION)

    def test_update_should_wrap_with_the_bounding_circle_margin(self):
        # GIVEN a craft whose bounding circle is fully past the right edge,
        # WHEN a frame runs, THEN it re-enters from the left at the mirrored
        # margin (20 px, the collision radius - not the hull's tip):
        craft = PlayerCraft(SCREEN[0] + PLAYER_RADIUS, 300.0)
        craft.update(thrusting=False, turning=0, width=WIDTH, height=HEIGHT)
        assert craft.x == pytest.approx(-PLAYER_RADIUS)

        craft = PlayerCraft(0.0, SCREEN[1] + PLAYER_RADIUS)
        craft.update(thrusting=False, turning=0, width=WIDTH, height=HEIGHT)
        assert craft.y == pytest.approx(-PLAYER_RADIUS)


# -------------------------------------------------------------------- fuel

class TestFuel:
    def test_update_with_thrust_should_consume_one_unit_per_frame(self):
        # GIVEN a full tank
        craft = PlayerCraft(400.0, 300.0)

        # WHEN it thrusts, THEN one unit burned at the spec's rate:
        craft.update(thrusting=True, turning=0, width=WIDTH, height=HEIGHT)
        assert craft.fuel == FUEL_MAX - FUEL_CONSUMPTION_PER_FRAME

    def test_update_with_an_empty_tank_should_report_no_thrust_and_not_accelerate(
            self):
        # GIVEN a dry tank, WHEN thrust is REQUESTED, THEN the craft reports
        # it did not thrust (the state uses that flag to suppress the exhaust
        # puffs and the thruster loop) and friction, not acceleration, was
        # applied:
        craft = PlayerCraft(400.0, 300.0)
        craft.fuel = 0
        craft.vx = 2.0
        thrust_applied = craft.update(thrusting=True, turning=0, width=WIDTH, height=HEIGHT)
        assert thrust_applied is False
        assert craft.vx == pytest.approx(2.0 * PLAYER_FRICTION)

    def test_update_with_exactly_one_unit_left_should_burn_that_frame(self):
        # GIVEN a tank with one frame of fuel left, THEN the frame that
        # empties it still counted as a burn (consumption happens AFTER the
        # burn - the craft's own bookkeeping), and the next one does not:
        craft = PlayerCraft(400.0, 300.0)
        craft.fuel = FUEL_CONSUMPTION_PER_FRAME
        assert craft.update(thrusting=True, turning=0, width=WIDTH, height=HEIGHT) is True
        assert craft.fuel == 0
        assert craft.update(thrusting=True, turning=0, width=WIDTH, height=HEIGHT) is False

    def test_update_with_an_empty_tank_should_still_turn_and_keep_moving(
            self):
        # GIVEN a dry craft under way, WHEN frames pass, THEN rotation still
        # works and momentum still carries the ship (spec: a dry tank costs
        # thrust only - weapons and steering keep working):
        craft = PlayerCraft(400.0, 300.0)
        craft.fuel = 0
        craft.vx = 5.0
        craft.update(thrusting=True, turning=RIGHT, width=WIDTH, height=HEIGHT)
        assert craft.angle == pytest.approx((PLAYER_START_ANGLE
                                             + PLAYER_ROTATION_SPEED) % 360.0)
        assert craft.vx > 0.0

    def test_update_should_drain_a_whole_tank_in_exactly_fuel_max_frames(self):
        # GIVEN a full tank and a held throttle, THEN the tank is dry after
        # FUEL_MAX/consumption frames and not one frame sooner (the fuel
        # budget end to end):
        craft = PlayerCraft(400.0, 300.0)
        frames = FUEL_MAX // FUEL_CONSUMPTION_PER_FRAME
        thrust_flags = [craft.update(thrusting=True, turning=0, width=WIDTH, height=HEIGHT)
                        for _ in range(frames)]
        assert all(thrust_flags)
        assert craft.fuel == 0
        assert craft.update(thrusting=True, turning=0, width=WIDTH, height=HEIGHT) is False

    def test_add_fuel_should_top_up_but_never_exceed_the_cap(self):
        # GIVEN a partially drained tank, THEN a pod tops it up and the
        # spec's "max 600 units" clamp holds even for an over-large pickup:
        craft = PlayerCraft(400.0, 300.0)
        craft.fuel = 100
        craft.add_fuel(60)
        assert craft.fuel == 160
        craft.add_fuel(10_000)
        assert craft.fuel == FUEL_MAX

    def test_reset_should_carry_the_tank_over(self):
        # GIVEN a partly drained craft (mid-level respawn / level start),
        # WHEN it is reset, THEN the flight state is cleared but the FUEL IS
        # NOT refilled - only building a new craft (a new game) starts the
        # tank full (spec: Fuel):
        craft = PlayerCraft(400.0, 300.0)
        craft.fuel = 42
        craft.vx = 7.0
        craft.angle = 123.0

        craft.reset(10.0, 20.0)
        assert (craft.x, craft.y) == (10.0, 20.0)
        assert (craft.vx, craft.vy) == (0.0, 0.0)
        assert craft.angle == PLAYER_START_ANGLE
        assert craft.fuel == 42


class TestUnlimitedFuel:
    """Issue #20's ``--no-fuel``: a craft built at
    ``UNLIMITED_FUEL_CONSUMPTION_PER_FRAME``. The cheat is a RATE and not a
    branch, so what these pin is that every rule the tank feeds - the thrusting
    report, the exhaust gate, issue #8's warning bands - keeps holding without
    ever being asked about a command line."""

    def test_a_default_craft_should_burn_at_the_specs_rate(self):
        # GIVEN a craft built with no argument, THEN it carries the spec's
        # rate: the cheat is opt-in, and this is the wiring the game state
        # depends on when it hands over the other constant:
        assert (PlayerCraft(400.0, 300.0).fuel_consumption_per_frame
                == FUEL_CONSUMPTION_PER_FRAME)

    def test_a_zero_rate_craft_should_never_lose_a_unit_of_fuel(self):
        # GIVEN an unlimited tank and a held throttle for longer than the whole
        # tank would last, THEN the tank is exactly as full as it started:
        craft = PlayerCraft(
            400.0, 300.0,
            fuel_consumption_per_frame=UNLIMITED_FUEL_CONSUMPTION_PER_FRAME)

        for _ in range(FUEL_MAX // FUEL_CONSUMPTION_PER_FRAME + 1):
            craft.update(thrusting=True, turning=0, width=WIDTH, height=HEIGHT)

        assert craft.fuel == FUEL_MAX

    def test_a_zero_rate_craft_should_still_thrust_and_report_it(self):
        # GIVEN the same craft, THEN thrust still accelerates it and still
        # REPORTS as thrusting - the flag the state uses to decide on exhaust
        # puffs and the thruster loop - because unlimited fuel is "nothing
        # leaves the tank", never "the engines are off":
        craft = PlayerCraft(400.0, 300.0, fuel_consumption_per_frame=0.0)

        thrust_applied = craft.update(thrusting=True, turning=0, width=WIDTH,
                                      height=HEIGHT)

        assert thrust_applied is True
        assert craft.speed == pytest.approx(PLAYER_ACCELERATION)

    def test_a_zero_rate_craft_should_never_warn_about_fuel(self):
        # GIVEN an unlimited craft burned past every warning line, THEN not one
        # cue is ever owed: issue #8's bands fire on DOWNWARD crossings, and a
        # tank that cannot fall crosses nothing (this is why the cheat is a
        # zero rate rather than a refill-every-frame trick):
        craft = PlayerCraft(400.0, 300.0, fuel_consumption_per_frame=0.0)
        craft.fuel = FUEL_LOW_FRACTION * FUEL_MAX  # parked on the 25% line

        warnings = []
        for _ in range(10):
            craft.update(thrusting=True, turning=0, width=WIDTH, height=HEIGHT)
            warnings.extend(craft.fuel_warnings)

        assert warnings == []


class TestNewtonianFlight:
    """Issue #22's ``--newtonian``: a craft built at ``NEWTONIAN_FRICTION``.

    Like the fuel cheat, the mode is a RATE and not a branch: the craft keeps
    reading one friction number per coasting frame, and what these pin is that
    at 1.0 every dissipative rule - the decay AND the stall snap - stands
    down, while everything the mode must NOT touch (the max-speed cap, the
    thrust report, the tank) keeps holding."""

    def test_a_default_craft_should_carry_the_specs_friction(self):
        # GIVEN a craft built with no argument, THEN it coasts under the
        # spec's 0.98: the mode is opt-in, and this is the wiring the game
        # state depends on when it hands over the other constant:
        assert PlayerCraft(400.0, 300.0).friction == PLAYER_FRICTION

    def test_a_newtonian_craft_should_keep_its_velocity_when_coasting(self):
        # GIVEN a frictionless craft under way, WHEN it coasts for a dozen
        # frames, THEN the velocity is EXACTLY what it was - no decay, and
        # the position integrates the unchanged velocity every frame:
        craft = PlayerCraft(400.0, 300.0, friction=NEWTONIAN_FRICTION)
        craft.vx, craft.vy = 4.0, -2.0

        for _ in range(12):
            craft.update(thrusting=False, turning=0, width=WIDTH,
                         height=HEIGHT)

        assert (craft.vx, craft.vy) == pytest.approx((4.0, -2.0))

    def test_a_newtonian_craft_should_not_snap_below_the_stall_speed(self):
        # GIVEN a frictionless craft creeping under the stall threshold,
        # WHEN it coasts, THEN it keeps creeping: the snap-to-zero is half
        # of "coast to a stop", and a frictionless sky that still parked
        # slow drifts would be the one dissipative rule left in the world:
        craft = PlayerCraft(400.0, 300.0, friction=NEWTONIAN_FRICTION)
        craft.vx = PLAYER_STALL_SPEED / 2
        craft.vy = PLAYER_STALL_SPEED / 2

        craft.update(thrusting=False, turning=0, width=WIDTH, height=HEIGHT)

        assert (craft.vx, craft.vy) == pytest.approx(
            (PLAYER_STALL_SPEED / 2, PLAYER_STALL_SPEED / 2))

    def test_a_newtonian_craft_should_still_obey_the_max_speed_cap(self):
        # GIVEN a frictionless craft with the throttle held for 500 frames -
        # hundreds of them past the cap - THEN the speed still never rises
        # above the spec's 8 px/frame: the cap lives in _thrust, not in the
        # friction rule this mode stands down:
        craft = PlayerCraft(400.0, 300.0, friction=NEWTONIAN_FRICTION)
        craft.angle = 0.0

        for _ in range(500):
            craft.update(thrusting=True, turning=0, width=WIDTH,
                         height=HEIGHT)
            assert craft.speed <= PLAYER_MAX_SPEED + 1e-9
        assert craft.speed == pytest.approx(PLAYER_MAX_SPEED)

    def test_a_newtonian_craft_with_an_empty_tank_should_still_coast(self):
        # GIVEN a dry frictionless craft, WHEN a frame runs, THEN the dry
        # tank branch (which is also where friction applies) decays nothing:
        # the ship coasts on momentum alone, as an empty tank always has:
        craft = PlayerCraft(400.0, 300.0, friction=NEWTONIAN_FRICTION)
        craft.fuel = 0
        craft.vx = 3.0

        craft.update(thrusting=True, turning=0, width=WIDTH, height=HEIGHT)

        assert craft.vx == pytest.approx(3.0)


# ---------------------------------------------------------------- warnings

class TestFuelWarnings:
    """Issue #8: every frame's burn reports the warning cues whose
    thresholds it dropped through (``craft.fuel_warnings``). The craft owns
    the tank, so it owns the crossings; playing the cues is the kernel's
    business (pinned in tests/test_game_state_core.py)."""

    LOW_LINE = FUEL_LOW_FRACTION * FUEL_MAX          # 150 units = 25%
    CRITICAL_LINE = FUEL_CRITICAL_FRACTION * FUEL_MAX  # 60 units = 10%

    def _burn_one_frame(self, craft):
        return craft.update(thrusting=True, turning=0, width=WIDTH,
                            height=HEIGHT)

    def test_a_fresh_tank_burning_should_warn_of_nothing(self):
        # GIVEN a full tank, WHEN it burns, THEN no threshold is anywhere
        # near and the report stays empty:
        craft = PlayerCraft(400.0, 300.0)
        self._burn_one_frame(craft)
        assert craft.fuel_warnings == ()

    def test_sitting_on_the_line_is_silent_but_the_next_unit_warns(self):
        # GIVEN a tank one unit above the 25% line:
        craft = PlayerCraft(400.0, 300.0)
        craft.fuel = self.LOW_LINE + 1
        # WHEN the burn lands exactly ON the line, THEN silence: the issue
        # says the cue fires when fuel "drops BELOW" the threshold (the bar
        # turns yellow at the line, the voice waits for the first unit
        # under it):
        self._burn_one_frame(craft)
        assert craft.fuel == self.LOW_LINE
        assert craft.fuel_warnings == ()
        # WHEN the next unit takes it below, THEN "low fuel" fires - once:
        self._burn_one_frame(craft)
        assert craft.fuel_warnings == (SPEECH_FUEL_LOW,)
        # AND the frames after, while the tank keeps falling toward the
        # critical line, report nothing more:
        self._burn_one_frame(craft)
        assert craft.fuel_warnings == ()

    def test_dropping_below_a_tenth_should_warn_critical(self):
        # GIVEN a tank one unit above the 10% line:
        craft = PlayerCraft(400.0, 300.0)
        craft.fuel = self.CRITICAL_LINE + 1
        # WHEN the burn lands exactly on the line, THEN silence (the band
        # INCLUDES 10%, the cue does not - the issue's own wording):
        self._burn_one_frame(craft)
        assert craft.fuel_warnings == ()
        # WHEN the next unit takes it below, THEN "critical fuel":
        self._burn_one_frame(craft)
        assert craft.fuel_warnings == (SPEECH_FUEL_CRITICAL,)

    def test_the_last_unit_should_warn_depleted(self):
        # GIVEN one unit of fuel, WHEN the burn takes the tank to zero,
        # THEN the depletion cue fires - and only that one, since no
        # threshold line sits between one unit and none:
        craft = PlayerCraft(400.0, 300.0)
        craft.fuel = FUEL_CONSUMPTION_PER_FRAME
        assert self._burn_one_frame(craft) is True
        assert craft.fuel == 0
        assert craft.fuel_warnings == (SPEECH_FUEL_DEPLETED,)
        # GIVEN the dry tank the NEXT frame, THEN there is no burn to warn
        # about and the report is empty:
        assert self._burn_one_frame(craft) is False
        assert craft.fuel_warnings == ()

    def test_refuelling_and_dropping_again_should_warn_twice(self):
        # GIVEN the issue's scenario - drop below 25%, top the tank up while
        # still thrusting, drop below 25% again - THEN the cue fires once
        # per downward crossing, not once per session:
        craft = PlayerCraft(400.0, 300.0)
        craft.fuel = self.LOW_LINE + 1
        cues = []
        for _ in range(2):
            # burn from wherever the tank stands to one unit PAST the line:
            for _ in range(int(craft.fuel - self.LOW_LINE) + 1):
                self._burn_one_frame(craft)
            cues.extend(craft.fuel_warnings)
            craft.add_fuel(FUEL_POD_PICKUP)  # the pod, mid-thrust
        assert cues == [SPEECH_FUEL_LOW, SPEECH_FUEL_LOW]

    def test_refuelling_upward_should_warn_nothing(self):
        # GIVEN a nearly empty tank topped up across every threshold, THEN
        # the next frame reports nothing: upward crossings are silent by
        # design (issue #8), and the report resets every frame anyway:
        craft = PlayerCraft(400.0, 300.0)
        craft.fuel = 1.0
        craft.add_fuel(FUEL_POD_PICKUP)
        craft.update(thrusting=False, turning=0, width=WIDTH, height=HEIGHT)
        assert craft.fuel == 1.0 + FUEL_POD_PICKUP
        assert craft.fuel_warnings == ()

    def test_draining_a_full_tank_should_warn_each_threshold_in_order(self):
        # GIVEN a full tank under a held throttle, WHEN it runs dry, THEN
        # exactly the three cues fire - once each, low, critical, depleted,
        # and nothing in between or after:
        craft = PlayerCraft(400.0, 300.0)
        cues = []
        while self._burn_one_frame(craft):
            cues.extend(craft.fuel_warnings)
        assert cues == [SPEECH_FUEL_LOW, SPEECH_FUEL_CRITICAL,
                        SPEECH_FUEL_DEPLETED]

    # ------------------------------------------- the tank's floor and latching

    def _burn_under_the_low_line(self, craft):
        """Burn (one unit per frame) until the tank sits a unit below the 25%
        line, and return the cues said on the way down."""
        cues = []
        while craft.fuel > self.LOW_LINE - 1:
            self._burn_one_frame(craft)
            cues.extend(craft.fuel_warnings)
        return cues

    def test_the_last_burn_of_a_fractional_tank_should_land_on_zero(self):
        # GIVEN a twelfth of a unit left in the tank (the power-5 regen perk
        # is the only thing that makes the tank fractional), WHEN it is
        # burned, THEN the tank lands on exactly 0 instead of overdrawing into
        # a negative depth - the craft's burn clamps at the floor the way
        # entities/missile.py's always has:
        craft = PlayerCraft(400.0, 300.0)
        craft.fuel = FUEL_MAX_POWER_REGEN_PER_FRAME
        assert self._burn_one_frame(craft) is True
        assert craft.fuel == 0
        assert craft.fuel_warnings == (SPEECH_FUEL_DEPLETED,)

    def test_a_burn_through_two_lines_should_report_only_the_lower_one(self):
        # GIVEN a burn greedy enough to fall through the 25% AND the 10% lines
        # in one frame (no legal rate can; the cap is pinned anyway, because a
        # FUEL_MAX or rate change makes it legal), THEN the report carries only
        # "critical fuel": two cues queued in one frame is two voices, and
        # SoundManager cuts the first off unheard - so the cap keeps the band
        # the tank actually ended up in:
        craft = PlayerCraft(400.0, 300.0)
        # The rate is the craft's own number (issue #20 gave it to it), so the
        # greedy burn is built by handing this craft a rate rather than by
        # patching the module constant out from under every craft at once.
        craft.fuel_consumption_per_frame = int(self.CRITICAL_LINE) + 40
        craft.fuel = self.LOW_LINE + 1
        self._burn_one_frame(craft)
        assert craft.fuel == self.LOW_LINE + 1 - (self.CRITICAL_LINE + 40)
        assert craft.fuel_warnings == (SPEECH_FUEL_CRITICAL,)

    def test_a_top_up_inside_the_rearm_margin_should_keep_the_cue_muted(self):
        # GIVEN "low fuel" already said, WHEN the tank is lifted back over the
        # line but stays inside the re-arm margin and drops under it again,
        # THEN the way down is SILENT; AND WHEN a pod-sized top-up clears the
        # margin, THEN the next drop says the cue. This is what turns issue
        # #8's "each time the threshold is crossed" into a crossing rather
        # than a wobble:
        craft = PlayerCraft(400.0, 300.0)
        craft.fuel = self.LOW_LINE + 1
        assert self._burn_under_the_low_line(craft) == [SPEECH_FUEL_LOW]
        craft.fuel = self.LOW_LINE + 1        # a dribble back over the line
        assert self._burn_under_the_low_line(craft) == []
        craft.add_fuel(FUEL_POD_PICKUP)       # ...then a real pod
        assert self._burn_under_the_low_line(craft) == [SPEECH_FUEL_LOW]

    def test_dipping_to_empty_repeatedly_should_say_depleted_once(self):
        # GIVEN a dry tank topped up only by the regen perk's drip, WHEN the
        # throttle is tapped over and over, THEN "fuel depleted" is said ONCE:
        # the drip cannot clear the re-arm margin, so the cue stays muted
        # however many times the tank touches bottom (it used to re-fire every
        # few tenths of a second off an overdrawn, negative tank):
        craft = PlayerCraft(400.0, 300.0)
        craft.fuel = 0.0
        cues = []
        for _ in range(6):
            for _ in range(8):   # less than one unit of regen: a dribble
                craft.add_fuel(FUEL_MAX_POWER_REGEN_PER_FRAME)
                craft.update(thrusting=False, turning=0, width=WIDTH,
                             height=HEIGHT)
            self._burn_one_frame(craft)
            cues.extend(craft.fuel_warnings)
        assert cues == [SPEECH_FUEL_DEPLETED]
        assert craft.fuel == 0

    def test_a_pod_should_clear_the_rearm_margin_and_a_regen_drip_not(self):
        # GIVEN the margin the latching is built on, THEN the issue's own
        # refuel clears it and the regen perk's drip cannot - the arithmetic
        # behind the two tests above, pinned where the constant is read:
        margin = FUEL_WARNING_REARM_FRACTION * FUEL_MAX
        assert FUEL_POD_PICKUP > margin
        assert FUEL_MAX_POWER_REGEN_PER_FRAME < margin


# ------------------------------------------------------------- ramming bounce

class TestBounce:
    def test_bounce_should_replace_the_velocity_with_a_pure_escape_vector(
            self):
        # GIVEN a craft with an arbitrary old velocity (the spec's "current
        # direction is discarded"), WHEN it is bounced straight away from an
        # impact at 8 px/frame, THEN the old motion is gone entirely:
        craft = PlayerCraft(400.0, 300.0)
        craft.vx = -6.0
        craft.vy = 6.0
        craft.bounce(1.0, 0.0, 8.0)
        assert (craft.vx, craft.vy) == pytest.approx((8.0, 0.0))

    def test_bounce_should_normalise_a_non_unit_direction(self):
        # GIVEN a direction vector of arbitrary length (it comes out of a
        # pixel delta in the game), THEN only its BEARING is used:
        craft = PlayerCraft(400.0, 300.0)
        craft.bounce(0.0, -3.0, 5.0)
        assert (craft.vx, craft.vy) == pytest.approx((0.0, -5.0))

    def test_bounce_should_clamp_to_max_craft_speed(self):
        # GIVEN the spec's example (a 40 px rock at divisor 5 = 8 px/frame)
        # and then a nonsense speed, THEN the craft never leaves the field at
        # 40 px/frame:
        craft = PlayerCraft(400.0, 300.0)
        craft.bounce(1.0, 0.0, 40.0 / 5.0)
        assert craft.speed == pytest.approx(PLAYER_MAX_SPEED)

        craft.bounce(1.0, 0.0, 400.0)
        assert craft.speed == pytest.approx(PLAYER_MAX_SPEED)

    def test_bounce_with_coincident_centres_should_do_nothing(self):
        # GIVEN the degenerate case (an impact exactly on the craft's centre
        # - there is no "away" to bounce along), THEN the craft keeps its
        # velocity rather than being divided-by-zero'd into a NaN:
        craft = PlayerCraft(400.0, 300.0)
        craft.vx = 3.0
        craft.bounce(0.0, 0.0, 8.0)
        assert (craft.vx, craft.vy) == pytest.approx((3.0, 0.0))


# -------------------------------------------------------------- collision

class TestPlayerHitsAsteroid:
    class _Rock:
        def __init__(self, x, y, radius=40.0):
            self.x, self.y, self.radius = x, y, radius

    def test_with_overlapping_circles_should_be_a_hit(self):
        # GIVEN the craft's 20 px circle and a 40 px rock 59 px away:
        craft = PlayerCraft(400.0, 300.0)
        assert player_hits_asteroid(craft, self._Rock(459.0, 300.0), *SCREEN)

    def test_with_circles_just_clear_should_not_be_a_hit(self):
        craft = PlayerCraft(400.0, 300.0)
        assert not player_hits_asteroid(craft, self._Rock(461.0, 300.0),
                                        *SCREEN)

    def test_across_the_seam_should_be_a_hit(self):
        # GIVEN a craft 5 px off the left edge and a rock 5 px off the right:
        # 790 apart in raw coordinates, 10 apart through the wrap, so this is
        # a hit and the game-over branch depends on it (spec: collision must
        # respect screen wrap):
        craft = PlayerCraft(5.0, 300.0)
        assert player_hits_asteroid(craft, self._Rock(795.0, 300.0), *SCREEN)

    def test_straddling_the_halfway_point_should_use_the_short_way_round(
            self):
        # GIVEN the pair sitting either side of the halfway line (so the raw
        # delta is the LONG way): THEN the wrap-aware branch is the one that
        # decides, and a rock clearly elsewhere does not hit:
        craft = PlayerCraft(400.0, 300.0)
        assert not player_hits_asteroid(craft, self._Rock(5.0, 300.0), *SCREEN)
