"""Powerup icons: spawn placement, the grace period, and the drift.

Spec: SuperAsteroids2.md - "Weapons -> Powerups" (the placement rule and the
90-frame grace). The COLLECTION rules (upgrade vs. switch) are a game-state
concern and live in ``tests/test_game_state_drops.py``.
"""

import math

import pytest
import pygame

import superasteroids.entities.powerup as powerup_module
from superasteroids.constants import (
    PLAYER_RADIUS,
    POWERUP_COLORS,
    POWERUP_GRACE,
    POWERUP_RADIUS,
    POWERUP_SPAWN_ATTEMPTS,
    POWERUP_SPEED,
    POWERUP_TYPES,
    WHITE,
)
from superasteroids.entities.powerup import (
    Powerup,
    random_powerup,
    spawn_drop_powerup,
    spawn_timer_powerup,
)
from superasteroids.position_utils import torus_distance

from pixel_check import colors_on

SCREEN = (800, 600)
SHIP = (400.0, 300.0)


class Rock:
    """An asteroid as far as the placement rule cares: x, y, radius."""

    def __init__(self, x, y, radius=40.0):
        self.x, self.y, self.radius = x, y, radius


# --------------------------------------------------------------- construction

class TestPowerupConstruction:
    def test_should_carry_the_weapons_colour_and_letter_of_its_type(self):
        # GIVEN an icon for each weapon in the game, THEN its fill is that
        # weapon's HUD colour (the icon and the HUD line must never disagree)
        # and it knows the weapon name it will hand to the collection pass:
        for name, _color, _letter in POWERUP_TYPES:
            icon = Powerup(100.0, 100.0, name)
            assert icon.weapon_name == name
            assert icon.fill == POWERUP_COLORS[name]

    def test_should_use_the_spec_bounding_circle_and_grace(self):
        icon = Powerup(100.0, 100.0, "Cannon")
        assert icon.radius == POWERUP_RADIUS
        assert icon.grace_frames == POWERUP_GRACE
        assert icon.in_grace is True

    def test_should_drift_at_the_shared_powerup_speed_in_a_random_heading(
            self, stub_random):
        # GIVEN icons built from different seeds, THEN every one drifts at
        # exactly the spec's 2 px/frame (only the DIRECTION is random):
        for seed in (1, 7, 99):
            stub_random(powerup_module, seed=seed)
            icon = Powerup(400.0, 300.0, "Cannon")
            assert math.hypot(icon.vx, icon.vy) == pytest.approx(
                POWERUP_SPEED)

    def test_with_an_explicit_heading_should_drift_without_a_dice_roll(
            self, stub_random):
        # GIVEN an icon built to be LOOKED AT rather than collected (the Help
        # screen's legend paints icons, and hands one a heading), THEN its
        # drift is exactly that heading and the module's RNG was never asked.
        # The constructor's roll belongs to SPAWNING; a picture is not a spawn,
        # and drawing a legend must not advance the stream the rest of the
        # suite draws from:
        rng = stub_random(powerup_module)
        untouched = rng.getstate()

        icon = Powerup(0.0, 0.0, "Cannon", heading=0.0)

        assert icon.vx == pytest.approx(POWERUP_SPEED)
        assert icon.vy == pytest.approx(0.0)
        assert rng.getstate() == untouched

    def test_with_no_heading_should_still_roll_one_as_spawns_always_have(
            self, stub_random):
        # GIVEN an icon built the way every spawner builds one, THEN the RNG is
        # still consulted exactly once per icon - the new optional argument
        # must not have quietly stilled the drift for ordinary call sites (the
        # placement-roll spies in this file still count that 2*pi roll as the
        # one call that is not a screen coordinate):
        rng = stub_random(powerup_module)
        before = rng.getstate()

        icon = Powerup(400.0, 300.0, "Cannon")

        assert rng.getstate() != before
        assert math.hypot(icon.vx, icon.vy) == pytest.approx(POWERUP_SPEED)

    def test_with_an_unknown_weapon_name_should_raise(self):
        # GIVEN a name no powerup type carries, THEN construction fails loudly
        # rather than drawing a colorless circle (POWERUP_COLORS is keyed by
        # the same strings POWERUP_TYPES declares):
        with pytest.raises(KeyError):
            Powerup(10.0, 10.0, "Flamethrower")


# ------------------------------------------------------------------ movement

class TestPowerupMovement:
    def test_update_should_drift_and_wrap(self):
        # GIVEN an icon one pixel off the fully-off-screen band, WHEN a frame
        # passes, THEN it re-enters from the opposite edge (icons are live
        # objects, not decals - a lost icon is an uncollectable upgrade):
        icon = Powerup(SCREEN[0] + POWERUP_RADIUS, 300.0, "Cannon")
        icon.vx, icon.vy = 0.0, 0.0
        icon.update(*SCREEN)
        assert icon.x == pytest.approx(-POWERUP_RADIUS)

    def test_update_should_count_the_grace_down_to_exactly_zero(self):
        # GIVEN a fresh icon, WHEN POWERUP_GRACE frames pass, THEN the grace
        # has just expired - not one frame earlier (the grace IS its
        # invulnerability window, every destroyer checks it):
        icon = Powerup(400.0, 300.0, "Laser")
        for frame in range(1, POWERUP_GRACE):
            icon.update(*SCREEN)
            assert icon.grace_frames == POWERUP_GRACE - frame
            assert icon.in_grace is True
        icon.update(*SCREEN)
        assert icon.grace_frames == 0
        assert icon.in_grace is False

    def test_update_after_the_grace_should_keep_drifting_without_going_negative(
            self):
        # GIVEN an out-of-grace icon, WHEN more frames pass, THEN the clock
        # stays at zero rather than counting into the negatives (the destroy
        # passes read ``not in_grace``; a negative would work but only by
        # accident):
        icon = Powerup(400.0, 300.0, "Laser", grace_frames=1)
        for _ in range(5):
            icon.update(*SCREEN)
        assert icon.grace_frames == 0
        assert icon.in_grace is False


# ------------------------------------------------------------------ collision

class TestPowerupOverlap:
    def test_with_a_circle_touching_the_bounding_circle_should_overlap(self):
        icon = Powerup(400.0, 300.0, "Cannon")
        # GIVEN the craft's 20 px circle exactly tangent at 20+20 px:
        assert icon.overlaps_circle(440.0, 300.0, PLAYER_RADIUS, *SCREEN)

    def test_with_a_circle_clear_of_it_should_not_overlap(self):
        icon = Powerup(400.0, 300.0, "Cannon")
        assert not icon.overlaps_circle(441.0, 300.0, PLAYER_RADIUS, *SCREEN)

    def test_across_the_seam_should_overlap(self):
        # GIVEN an icon tucked into the left edge and a craft tucked into the
        # right, THEN they overlap (every drop rule is wrap-aware, and the
        # collection pass would otherwise stop working at the seam):
        icon = Powerup(4.0, 300.0, "Cannon")
        assert icon.overlaps_circle(SCREEN[0] - 4.0, 300.0, PLAYER_RADIUS,
                                    *SCREEN)


# ------------------------------------------------------------------- spawners

class TestRandomPowerup:
    def test_should_pick_one_of_the_declared_weapon_types(self, stub_random):
        # GIVEN enough rolls, THEN the pool of names drawn is EXACTLY the
        # declared POWERUP_TYPES set (a new weapon whose name is missing from
        # the table would otherwise be silently uncollectable):
        stub_random(powerup_module, seed=5)
        seen = {random_powerup(10.0, 10.0).weapon_name for _ in range(400)}
        assert seen == {name for name, _c, _l in POWERUP_TYPES}


class TestTimerSpawnPlacement:
    def test_should_land_clear_of_the_craft_and_every_rock(self, stub_random):
        # GIVEN a partly busy screen, THEN the periodic spawn hunts a spot
        # that touches neither the craft nor any asteroid (spec: the timer
        # spawn may not land on the ship or in contact with a rock):
        rocks = [Rock(200.0, 150.0), Rock(600.0, 450.0)]
        for seed in range(6):
            stub_random(powerup_module, seed=seed)
            icon = spawn_timer_powerup(*SCREEN, SHIP, rocks)
            assert torus_distance(icon.x, icon.y, *SHIP, *SCREEN) >= (
                PLAYER_RADIUS + POWERUP_RADIUS)
            for rock in rocks:
                assert torus_distance(icon.x, icon.y, rock.x, rock.y,
                                      *SCREEN) >= rock.radius + POWERUP_RADIUS

    def test_should_give_up_after_the_fixed_number_of_attempts(
            self, monkeypatch):
        # GIVEN a screen where every candidate is on top of the craft (the
        # "packed solid" edge case), THEN the spawner falls back to a plain
        # random spot rather than looping, after exactly the declared number
        # of attempts:
        # Every candidate is pinned ONTO the craft itself (x from the width
        # roll, y from the height roll), so no spot is ever clear:
        rolls = _pin_uniform(
            monkeypatch, lambda _a, high: SHIP[0] if high == SCREEN[0]
            else SHIP[1])

        icon = spawn_timer_powerup(*SCREEN, SHIP, [])
        # One (x, y) pair per attempt, plus the one fallback pair:
        assert len(_placement_rolls(rolls)) == (POWERUP_SPAWN_ATTEMPTS + 1) * 2
        assert icon is not None

    def test_with_a_clear_screen_should_take_the_first_candidate(
            self, monkeypatch):
        # GIVEN a distant first candidate, THEN no second roll is wasted:
        rolls = _pin_uniform(monkeypatch, lambda _a, _b: 5.0)
        spawn_timer_powerup(*SCREEN, SHIP, [])
        assert len(_placement_rolls(rolls)) == 2


class TestDropSpawn:
    def test_should_sit_exactly_on_the_event_point(self):
        # GIVEN a spawn caused BY an asteroid event, THEN it is at that event
        # (the clearance rule is only for timer spawns - a rock that dies at
        # the ship's nose still owes the player their drop):
        icon = spawn_drop_powerup(123.0, 456.0)
        assert (icon.x, icon.y) == (123.0, 456.0)

    def test_should_arrive_in_grace_like_every_other_icon(self):
        # GIVEN an event drop right on top of the craft, THEN it is still
        # grace-protected (the grace is about not being destroyed instantly,
        # not about where it appeared):
        icon = spawn_drop_powerup(*SHIP)
        assert icon.in_grace is True
        assert icon.grace_frames == POWERUP_GRACE


# --------------------------------------------------------------------- draw

class TestPowerupDraw:
    def test_should_paint_its_weapon_colour_with_a_white_label(self):
        # GIVEN a 100 px square around an icon at the centre, THEN the draw
        # leaves both the weapon's fill and the white letter on it (an icon
        # with no letter is a colour guess for colour-blind players):
        small = pygame.Surface((100, 100))
        Powerup(50.0, 50.0, "Shield").draw(small)
        painted = colors_on(small)
        assert POWERUP_COLORS["Shield"] in painted
        assert WHITE in painted


# ------------------------------------------------------- placement roll spies

def _pin_uniform(monkeypatch, pick):
    """Pin the spawner module's ``uniform`` to ``pick``, recording every call.

    Returns the raw call list; see :func:`_placement_rolls` for filtering out
    the one roll that is not a placement (the icon's own drift heading).
    """
    calls = []

    def spy(low, high):
        calls.append((low, high))
        return pick(low, high)

    monkeypatch.setattr(powerup_module.random, "uniform", spy)
    return calls


def _placement_rolls(calls):
    """The ``uniform`` calls that asked for a screen coordinate.

    The icon's own drift heading is one more ``uniform`` call, bounded by
    2*pi, so it cannot be mistaken for a placement roll.
    """
    return [call for call in calls if call[1] in SCREEN]
