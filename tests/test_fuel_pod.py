"""Fuel pods: the drop that feeds the tank instead of the gun.

Spec: SuperAsteroids2.md -> "Fuel" (constants/fuel.py). A pod is a powerup
icon in every respect except what it does when collected - so the important
assertions here are that it SHARES the icon's numbers (drift speed, grace,
collision matrix) and that its own geometry is the spec's 12 px bounding
circle, not the 20 px square it draws.
"""

import math

import pytest
import pygame

import superasteroids.entities.fuel_pod as fuel_pod_module
from superasteroids.constants import (
    FUEL_POD_BORDER_WIDTH,
    FUEL_POD_GREEN_MAX,
    FUEL_POD_GREEN_MIN,
    FUEL_POD_RADIUS,
    FUEL_POD_SIZE,
    PLAYER_RADIUS,
    POWERUP_GRACE,
    POWERUP_SPEED,
    WHITE,
)
from superasteroids.entities.fuel_pod import FuelPod, spawn_fuel_pod
from superasteroids.entities.powerup import Powerup

SCREEN = (800, 600)


# ---------------------------------------------------------------- geometry

class TestFuelPodGeometry:
    def test_should_collision_as_the_twelve_pixel_circle_not_the_drawn_square(
            self):
        # GIVEN the spec's collision rule, THEN the pod's bounding circle is
        # 12 px even though the game draws a 20 px rounded square. The gap is
        # deliberate (spec: "Collision detection"), and a pod that grew its
        # hitbox to its sprite would start stealing pickups the player was
        # trying to dodge:
        pod = spawn_fuel_pod(100.0, 100.0)
        assert pod.radius == FUEL_POD_RADIUS
        # 12 px sits BETWEEN the square's 10 px half-width and its 14.1 px
        # corner distance: a round hitbox that clips the corners but lets the
        # edges breathe (spec's numbers, pinned so a "make the hitbox match
        # the sprite" tweak is a conscious change, not a drive-by):
        assert FUEL_POD_SIZE / 2 < FUEL_POD_RADIUS < (
            FUEL_POD_SIZE / 2) * math.sqrt(2)

    def test_should_start_in_grace_with_the_shared_icon_grace(self):
        # GIVEN the pod's grace is the POWER icon's constant (the spec gives
        # them the same immunity window, and the destroy passes compare
        # ``in_grace`` for both kinds):
        pod = spawn_fuel_pod(10.0, 10.0)
        assert pod.grace_frames == POWERUP_GRACE
        assert pod.in_grace is True

    def test_should_drift_at_the_shared_icon_speed(self):
        # GIVEN several independently built pods, THEN every one drifts at the
        # icon's 2 px/frame - only the heading is random (the pod shares the
        # powerup constants so a tuning change moves both kinds together):
        for _ in range(5):
            pod = FuelPod(0.0, 0.0)
            assert math.hypot(pod.vx, pod.vy) == pytest.approx(POWERUP_SPEED)

    def test_should_drift_without_a_roll_when_its_heading_is_given(
            self, stub_random):
        # GIVEN a pod built to be LOOKED AT rather than spawned - the Help
        # screen's legend paints this pod, and hands it a heading - THEN its
        # drift is that heading and the module's RNG was never consulted.
        # The pod carries the icon's rule in the same shape because the two
        # duck-type one interface, and a legend painter must be able to build
        # either without touching the shared stream:
        rng = stub_random(fuel_pod_module)
        untouched = rng.getstate()

        pod = FuelPod(0.0, 0.0, heading=0.0)

        assert pod.vx == pytest.approx(POWERUP_SPEED)
        assert pod.vy == pytest.approx(0.0)
        assert rng.getstate() == untouched

    def test_should_duck_type_exactly_like_a_powerup_icon(self):
        # GIVEN the game state's collision passes treat both drop kinds
        # through one list (the field's ``drops``), THEN every attribute those
        # passes touch exists on both, with the same call signature:
        pod = FuelPod(0.0, 0.0)
        icon = Powerup(0.0, 0.0, "Cannon")
        for attribute in ("x", "y", "radius", "in_grace", "update",
                          "overlaps_circle", "draw"):
            assert hasattr(pod, attribute), attribute
            assert hasattr(icon, attribute), attribute

    def test_spawn_should_place_it_on_the_event_point(self):
        # GIVEN an asteroid-death drop, THEN the pod appears AT the event
        # (the timer spawn's clearance rule does not apply to event drops):
        pod = spawn_fuel_pod(123.0, 45.0)
        assert (pod.x, pod.y) == (123.0, 45.0)


# -------------------------------------------------------------------- pulse

class TestFuelPodFillPulse:
    def test_should_start_at_the_dim_end_and_brighten(self):
        # GIVEN the spec's "ping-pong from 128 to 255 at one unit per frame",
        # THEN a fresh pod is dim and rising:
        pod = FuelPod(0.0, 0.0)
        assert pod.fill == (0, FUEL_POD_GREEN_MIN, 0)
        pod.update(*SCREEN)
        assert pod.fill == (0, FUEL_POD_GREEN_MIN + 1, 0)

    def test_should_hold_one_frame_at_each_end_then_reverse(self):
        # GIVEN a pod sitting on the brightest legal value, WHEN one frame
        # passes, THEN the value is clamped AT the top (the step overshoots
        # and is pulled back, so the extremes show for two frames rather than
        # one) and the direction has flipped; the next frame dims:
        pod = FuelPod(0.0, 0.0)
        pod._green = FUEL_POD_GREEN_MAX
        pod._green_direction = 1
        pod.update(*SCREEN)
        assert pod.fill[1] == FUEL_POD_GREEN_MAX
        pod.update(*SCREEN)
        assert pod.fill[1] == FUEL_POD_GREEN_MAX - 1

        # AND the same shape of bounce at the dim end (never below 128):
        pod._green = FUEL_POD_GREEN_MIN
        pod._green_direction = -1
        pod.update(*SCREEN)
        assert pod.fill[1] == FUEL_POD_GREEN_MIN
        pod.update(*SCREEN)
        assert pod.fill[1] == FUEL_POD_GREEN_MIN + 1

    def test_over_hundreds_of_frames_should_never_leave_the_band(self):
        # GIVEN a pod left to pulse for 10 cycles, THEN the green channel
        # stayed inside the spec's band the whole time (an out-of-range tuple
        # would raise inside pygame's draw call, i.e. crash the frame):
        pod = FuelPod(0.0, 0.0)
        for _ in range(1500):
            pod.update(*SCREEN)
            assert FUEL_POD_GREEN_MIN <= pod.fill[1] <= FUEL_POD_GREEN_MAX
            assert pod.fill[0] == pod.fill[2] == 0


# ----------------------------------------------------------------- movement

class TestFuelPodMovement:
    def test_update_should_wrap_with_the_collision_radius(self):
        # GIVEN a pod fully off the right edge by one pixel past its 12 px
        # margin, THEN it re-enters at -12 (the drawn square clips at the
        # seam on purpose - the COLLISION radius is what wraps):
        pod = FuelPod(SCREEN[0] + FUEL_POD_RADIUS, 300.0)
        pod.vx = pod.vy = 0.0
        pod.update(*SCREEN)
        assert pod.x == pytest.approx(-FUEL_POD_RADIUS)

    def test_update_should_count_the_grace_down(self):
        pod = FuelPod(0.0, 0.0, grace_frames=3)
        pod.update(*SCREEN)
        assert pod.grace_frames == 2 and pod.in_grace
        for _ in range(2):
            pod.update(*SCREEN)
        assert pod.grace_frames == 0 and not pod.in_grace

    def test_update_with_zero_grace_should_never_go_negative(self):
        pod = FuelPod(0.0, 0.0, grace_frames=0)
        for _ in range(4):
            pod.update(*SCREEN)
        assert pod.grace_frames == 0


# ---------------------------------------------------------------- collision

class TestFuelPodOverlap:
    def test_with_a_tangent_circle_should_overlap(self):
        pod = FuelPod(400.0, 300.0)
        assert pod.overlaps_circle(400.0 + FUEL_POD_RADIUS + PLAYER_RADIUS,
                                   300.0, PLAYER_RADIUS, *SCREEN)

    def test_with_a_clear_circle_should_not_overlap(self):
        pod = FuelPod(400.0, 300.0)
        assert not pod.overlaps_circle(
            401.0 + FUEL_POD_RADIUS + PLAYER_RADIUS, 300.0, PLAYER_RADIUS,
            *SCREEN)

    def test_across_the_seam_should_overlap(self):
        # GIVEN a pod and a craft tucked into opposite edges, THEN the pickup
        # rule still fires (the collection pass is wrap-aware like every
        # other distance in the game):
        pod = FuelPod(3.0, 300.0)
        assert pod.overlaps_circle(SCREEN[0] - 3.0, 300.0, PLAYER_RADIUS,
                                   *SCREEN)


# --------------------------------------------------------------------- draw

class TestFuelPodDraw:
    def test_should_paint_a_green_square_with_a_white_border(self):
        # GIVEN the pod's own fill and the white border, THEN both are on the
        # surface (the border is what makes a green square read as a pickup
        # against the starfield rather than as a UI artifact):
        small = pygame.Surface((60, 60))
        pod = FuelPod(30.0, 30.0)
        pod.draw(small)
        from pixel_check import colors_on
        painted = colors_on(small)
        assert pod.fill in painted
        assert WHITE in painted

    def test_the_drawn_square_should_be_wider_than_the_collision_circle(self):
        # GIVEN the sprite measured, THEN it is the spec's 20 px square (this
        # is the visual-vs-collision gap pinned from the other side, so a
        # change to either number has to be a deliberate one):
        from pixel_check import painted_span
        small = pygame.Surface((60, 60))
        FuelPod(30.0, 30.0).draw(small)
        width, height = painted_span(small)
        assert width == height == FUEL_POD_SIZE
        assert FUEL_POD_BORDER_WIDTH > 0
