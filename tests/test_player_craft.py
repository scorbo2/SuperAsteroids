"""The player craft: the classic flight model, the fuel tank, and the bounce.

Spec: SuperAsteroids2.md - "Ship physics", "Fuel", "Ramming Shield" (the
bounce), "Collision detection". The craft owns NO weapons, so nothing here
touches projectiles.
"""

import math

import pytest

from superasteroids.constants import (
    FUEL_CONSUMPTION_PER_FRAME,
    FUEL_MAX,
    PLAYER_ACCELERATION,
    PLAYER_FRICTION,
    PLAYER_MAX_SPEED,
    PLAYER_RADIUS,
    PLAYER_ROTATION_SPEED,
    PLAYER_STALL_SPEED,
    PLAYER_START_ANGLE,
)
from superasteroids.entities.player import PlayerCraft, player_hits_asteroid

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
