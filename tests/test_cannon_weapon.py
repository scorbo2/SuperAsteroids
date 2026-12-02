"""The Cannon: shot sets, the in-flight caps, and the launch geometry.

Spec: SuperAsteroids2.md -> "Weapons -> Cannon" (constants/weapons.py holds
the per-level table). The weapon is pure ballistics: it reads the craft and
appends to the projectile list it is handed, and it returns True for exactly
one successful activation (the game state scores one "shot" per True).
"""

import math

import pytest

from superasteroids.constants import (
    CANNON_ARC_DEGREES_L2,
    CANNON_LEVEL_SPECS,
    CANNON_MAX_PROJECTILES_L1,
    CANNON_MAX_PROJECTILES_L2,
    CANNON_PROJECTILE_DISTANCE,
    CANNON_PROJECTILE_SIZE,
    CANNON_PROJECTILE_SIZE_L3,
    CANNON_PROJECTILE_SIZE_L4,
    CANNON_PROJECTILE_SIZE_L5,
    CANNON_PROJECTILE_SPEED,
    CANNON_PROJECTILE_SPEED_L3,
    CANNON_PROJECTILE_SPEED_L4,
    CYAN,
    MAX_WEAPON_POWER,
    ORANGE,
    PLAYER_SHAPE_HEIGHT,
    WHITE,
    YELLOW,
)
from superasteroids.weapons.cannon import Cannon

TIP = PLAYER_SHAPE_HEIGHT / 2


# ------------------------------------------------------------ shot geometry

class TestLaunchGeometry:
    def test_a_level_one_press_should_spawn_one_shot_at_the_crafts_nose(
            self, fake_craft):
        # GIVEN a craft at (400, 300) facing +X and drifting at (1, 2):
        craft = fake_craft(x=400.0, y=300.0, angle=0.0, vx=1.0, vy=2.0)
        shots = []

        # WHEN the bar is pressed, THEN one 2x2 yellow block appears at the
        # TIP of the triangle (not at the centre) carrying the craft's
        # velocity PLUS 6 px/frame along the heading (spec):
        assert Cannon(1).on_press(craft, shots) is True
        assert len(shots) == 1
        shot = shots[0]
        assert (shot.x, shot.y) == pytest.approx((400.0 + TIP, 300.0))
        assert (shot.vx, shot.vy) == pytest.approx(
            (1.0 + CANNON_PROJECTILE_SPEED, 2.0))
        assert shot.size == CANNON_PROJECTILE_SIZE
        assert shot.color == YELLOW
        assert shot.distance_limit == CANNON_PROJECTILE_DISTANCE

    def test_the_nose_anchor_should_rotate_with_the_heading(self, fake_craft):
        # GIVEN the same craft facing "up" (screen angle -90), THEN the shot
        # leaves above the ship and travels in -Y (the anchor is on the
        # heading, not a fixed offset):
        craft = fake_craft(x=400.0, y=300.0, angle=-90.0, vx=0.0, vy=0.0)
        shots = []
        Cannon(1).on_press(craft, shots)
        assert (shots[0].x, shots[0].y) == pytest.approx((400.0, 300.0 - TIP))
        assert (shots[0].vx, shots[0].vy) == pytest.approx(
            (0.0, -CANNON_PROJECTILE_SPEED))

    def test_a_level_two_press_should_fan_three_shots_over_twenty_degrees(
            self, fake_craft):
        # GIVEN a power-2 cannon, THEN one press makes three shots spread
        # across the spec's 20 degree arc, SYMMETRIC about the heading (the
        # middle one goes straight down the nose):
        craft = fake_craft(x=400.0, y=300.0, angle=0.0)
        shots = []
        assert Cannon(2).on_press(craft, shots) is True
        assert len(shots) == 3
        headings = [math.degrees(math.atan2(s.vy, s.vx)) for s in shots]
        assert headings == pytest.approx([-CANNON_ARC_DEGREES_L2 / 2, 0.0,
                                          CANNON_ARC_DEGREES_L2 / 2])
        # AND each shot leaves from the nose measured along ITS OWN ray, so
        # the three muzzles sit on a 15 px arc around the ship rather than on
        # one point (the middle shot is dead ahead; the outer two are canted
        # with the fan):
        for shot in shots:
            ray = math.hypot(shot.vx, shot.vy)
            assert math.hypot(shot.x - 400.0, shot.y - 300.0) == \
                pytest.approx(TIP)
            assert math.atan2(shot.y - 300.0, shot.x - 400.0) == \
                pytest.approx(math.atan2(shot.vy / ray, shot.vx / ray))

    def test_the_fan_should_be_built_from_the_projectile_speed_not_the_size(
            self, fake_craft):
        # GIVEN the fan, THEN each shot's velocity vector has the same
        # magnitude along its own ray (a fan whose shots were slower would
        # look like a spread of decelerating shots):
        craft = fake_craft(x=400.0, y=300.0, angle=45.0)
        shots = []
        Cannon(2).on_press(craft, shots)
        speeds = [math.hypot(shot.vx, shot.vy) for shot in shots]
        assert speeds == pytest.approx([CANNON_PROJECTILE_SPEED] * 3)

    def test_a_press_should_ignore_the_hold_state(self, fake_craft):
        # GIVEN the spec's "holding does nothing" rule (the game state only
        # calls on_press on KEYDOWN), THEN a second press after five hundred
        # update() frames is judged purely on the in-flight cap:
        craft = fake_craft()
        weapon = Cannon(1)
        shots = []
        weapon.on_press(craft, shots)
        for _ in range(500):
            weapon.update(space_held=True)
        assert weapon.on_press(craft, shots) is True
        assert len(shots) == 2


# ---------------------------------------------------------------- in-flight

class TestInFlightCaps:
    def test_level_one_should_stop_at_three_shots_in_flight(self, fake_craft):
        # GIVEN the spec's level-1 cap of 3, THEN a press that would EXCEED
        # it is blocked and reports "not a shot" (no score, no SFX):
        craft = fake_craft()
        weapon = Cannon(1)
        shots = []
        for expected in (1, 2, 3):
            assert weapon.on_press(craft, shots) is True
            assert len(shots) == expected
        assert weapon.on_press(craft, shots) is False
        assert len(shots) == CANNON_MAX_PROJECTILES_L1

    def test_level_two_should_allow_up_to_nine_shots(self, fake_craft):
        # GIVEN the level-2 cap of 9 with 3 shots per press, THEN the third
        # press (9 in flight) is fine and the fourth (12) is blocked:
        craft = fake_craft()
        weapon = Cannon(2)
        shots = []
        for _ in range(3):
            assert weapon.on_press(craft, shots) is True
        assert len(shots) == CANNON_MAX_PROJECTILES_L2
        assert weapon.on_press(craft, shots) is False

    def test_a_press_that_would_only_partially_fit_should_be_blocked(
            self, fake_craft):
        # GIVEN 8 of 9 slots used, THEN the whole press is refused rather than
        # firing a partial fan (the spec's rule is all-or-nothing, which is
        # also what keeps "one activation = one shot" honest):
        craft = fake_craft()
        shots = [object() for _ in range(CANNON_MAX_PROJECTILES_L2 - 1)]
        assert Cannon(2).on_press(craft, shots) is False
        assert len(shots) == CANNON_MAX_PROJECTILES_L2 - 1

    @pytest.mark.parametrize("power", [3, 4, 5])
    def test_from_level_three_on_there_should_be_no_cap(self, power,
                                                        fake_craft):
        # GIVEN the spec's "level 3: unlimited", THEN the cap column is None
        # and the bar can be hammered until the list is silly:
        assert CANNON_LEVEL_SPECS[power - 1][5] is None
        craft = fake_craft()
        weapon = Cannon(power)
        shots = []
        for _ in range(20):
            assert weapon.on_press(craft, shots) is True
        assert len(shots) == 20 * CANNON_LEVEL_SPECS[power - 1][0]


# ------------------------------------------------------------- power levels

class TestPerLevelBallistics:
    @pytest.mark.parametrize("power, size, speed, color", [
        (1, CANNON_PROJECTILE_SIZE, CANNON_PROJECTILE_SPEED, YELLOW),
        (2, CANNON_PROJECTILE_SIZE, CANNON_PROJECTILE_SPEED, ORANGE),
        (3, CANNON_PROJECTILE_SIZE_L3, CANNON_PROJECTILE_SPEED_L3, WHITE),
        (4, CANNON_PROJECTILE_SIZE_L4, CANNON_PROJECTILE_SPEED_L4, CYAN),
        (5, CANNON_PROJECTILE_SIZE_L5, CANNON_PROJECTILE_SPEED_L4, ORANGE),
    ])
    def test_each_level_should_fire_its_table_row(self, power, size, speed,
                                                 color, fake_craft):
        # GIVEN the five power levels, THEN the shot size / speed / colour are
        # the spec's ladder (bigger and faster as the player powers up, and
        # the colour is the player's only readout of which level is firing):
        shots = []
        Cannon(power).on_press(fake_craft(angle=0.0), shots)
        assert shots
        for shot in shots:
            assert shot.size == size
            assert shot.color == color
            assert math.hypot(shot.vx, shot.vy) == pytest.approx(speed)

    @pytest.mark.parametrize("power", range(1, MAX_WEAPON_POWER + 1))
    def test_the_table_should_have_a_row_for_every_power_level(self, power):
        # GIVEN the weapon's own index maths, THEN there is a row to read (a
        # new MAX_WEAPON_POWER without a matching row would be an IndexError
        # in the middle of a frame):
        row = CANNON_LEVEL_SPECS[Cannon(power).index()]
        shots_per_press, _arc, _size, _speed, _color, cap = row
        assert shots_per_press >= 1
        assert cap is None or cap >= shots_per_press

    def test_boosting_should_upgrade_the_shot_in_place(self, fake_craft):
        # GIVEN a level-1 cannon that has already fired, THEN picking up a
        # matching icon upgrades the SAME weapon instance (its identity - and
        # therefore the game state's charge handling - survives):
        weapon = Cannon(1)
        shots = []
        weapon.on_press(fake_craft(angle=0.0), shots)
        weapon.boost()
        weapon.on_press(fake_craft(angle=0.0), shots)
        assert len(shots) == 1 + 3
        assert shots[-1].size == CANNON_PROJECTILE_SIZE
        assert shots[-1].color == ORANGE
