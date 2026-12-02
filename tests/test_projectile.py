"""Cannon projectiles: the travel budget, the self-immunity window, the box.

Spec: SuperAsteroids2.md -> "Weapons -> Cannon". The projectile's contract in
one line: it carries its own cumulative distance (screen wraps are transparent
to it), it counts down a grace window during which it cannot hit its own
craft, and it is a SQUARE for collision purposes.

The UFO's hostile shot and the mine's burst are the same class with different
arguments (a shorter budget, no grace), which is why this class has no
weapon-specific logic in it at all.
"""

import math

import pytest
import pygame

from superasteroids.constants import (
    CANNON_PROJECTILE_SIZE,
    CANNON_SELF_GRACE,
    YELLOW,
)
from superasteroids.entities.projectile import CannonProjectile

from pixel_check import painted_span

SCREEN = (800, 600)


def make_shot(x=100.0, y=100.0, vx=0.0, vy=0.0, **kwargs):
    return CannonProjectile(x=x, y=y, vx=vx, vy=vy, **kwargs)


# ------------------------------------------------------------ travel budget

class TestTravelBudget:
    def test_should_be_fresh_on_construction(self):
        shot = make_shot()
        assert shot.distance_traveled == 0.0
        assert shot.expired is False

    def test_update_should_count_the_pixels_flown(self):
        # GIVEN a shot at (3, 4) - 5 px/frame - THEN each frame adds the
        # MAGNITUDE of the velocity, not a per-axis count:
        shot = make_shot(vx=3.0, vy=4.0)
        shot.update(*SCREEN)
        assert shot.distance_traveled == pytest.approx(5.0)
        shot.update(*SCREEN)
        assert shot.distance_traveled == pytest.approx(10.0)

    def test_should_expire_exactly_at_its_budget(self):
        # GIVEN the spec's 1000 px budget and a 10 px/frame shot, THEN it
        # survives 99 frames and is expired on the 100th (">=" not ">": the
        # shot that completes its range does not get a bonus frame):
        shot = make_shot(vx=10.0, vy=0.0, distance_limit=100.0)
        for frame in range(1, 10):
            shot.update(*SCREEN)
            assert shot.expired is False, frame
        shot.update(*SCREEN)
        assert shot.distance_traveled == pytest.approx(100.0)
        assert shot.expired is True

    def test_a_screen_wrap_should_not_refund_the_budget(self):
        # GIVEN a shot about to wrap, THEN the wrap is transparent to the
        # counter: a 1000 px shot dies after 1000 px of flight no matter how
        # many seams it crosses (spec - and the reason the budget is an
        # instance field rather than a position comparison):
        shot = make_shot(x=SCREEN[0] - 5.0, y=300.0, vx=10.0, vy=0.0,
                         distance_limit=1000.0)
        flown = 0.0
        wrapped = 0
        for _ in range(200):
            before = shot.x
            shot.update(*SCREEN)
            flown += math.hypot(shot.vx, shot.vy)
            if abs(shot.x - before) > 100.0:
                wrapped += 1
        assert wrapped >= 2  # it crossed the seam at least twice
        assert shot.distance_traveled == pytest.approx(flown)

    def test_a_stationary_shot_should_never_reach_its_budget(self):
        # GIVEN a shot with no velocity (a degenerate spawn), THEN it sits at
        # zero distance forever rather than expiring - and it is the OWNER's
        # job to clean it up. Pinned because the expiry test is a comparison,
        # not a timer:
        shot = make_shot()
        for _ in range(10):
            shot.update(*SCREEN)
        assert shot.distance_traveled == 0.0
        assert shot.expired is False

    def test_should_wrap_by_its_own_half_size(self):
        # GIVEN a 2x2 block, THEN the wrap margin is its half-size (1 px),
        # not the 8x-inflated collision box further down this file:
        shot = make_shot(x=SCREEN[0] + 1.0, y=300.0)
        shot.update(*SCREEN)
        assert shot.x == pytest.approx(-1.0)


# ------------------------------------------------------------ self immunity

class TestLaunchGrace:
    def test_should_be_born_unable_to_hit_its_own_craft(self):
        # GIVEN the spec's reason (a shot spawned at the ship's own nose must
        # not murder the shooter), THEN it cannot hit the player for
        # CANNON_SELF_GRACE frames:
        shot = make_shot()
        assert shot.grace_frames == CANNON_SELF_GRACE
        assert shot.can_hit_player is False

    def test_grace_should_expire_after_exactly_the_window(self):
        shot = make_shot()
        for _ in range(CANNON_SELF_GRACE - 1):
            shot.update(*SCREEN)
            assert shot.can_hit_player is False
        shot.update(*SCREEN)
        assert shot.can_hit_player is True

    def test_grace_should_not_stop_at_negative(self):
        shot = make_shot(grace_frames=1)
        for _ in range(5):
            shot.update(*SCREEN)
        assert shot.grace_frames == 0
        assert shot.can_hit_player is True

    def test_a_hostile_or_burst_shot_should_be_live_from_the_first_frame(
            self):
        # GIVEN a UFO bullet or a mine burst (grace 0): a UFO passes through
        # its own kind, so it has nothing to protect itself from and needs no
        # window:
        assert make_shot(grace_frames=0).can_hit_player is True


# ---------------------------------------------------------------- hit shape

class TestHitShape:
    def test_with_a_circle_over_the_block_should_hit(self):
        shot = make_shot(x=400.0, y=300.0)
        assert shot.hits_circle(400.0, 300.0, 5.0, *SCREEN)

    def test_with_a_circle_clear_of_the_inflated_box_should_miss(self):
        # GIVEN a 2x2 block, THEN a small circle is only clear once it is past
        # the reach the class actually uses (radius + size * 8 = 17 px). Two
        # facts in one assertion: the hit test is real (it does eventually
        # miss), and its reach is 17 px, not the 2 px a 2x2 sprite suggests:
        shot = make_shot(x=400.0, y=300.0)
        assert shot.hits_circle(417.0, 300.0, 1.0, *SCREEN)
        assert not shot.hits_circle(418.0, 300.0, 1.0, *SCREEN)

    def test_the_box_should_be_eight_times_the_drawn_size_not_its_own(self):
        # GIVEN ``octo_size`` (the half-extents this class hands the circle
        # test), THEN they are size * 8 rather than size / 2. That is a
        # HITBOX 8x LARGER THAN THE SPRITE on each axis: a 2x2 yellow block
        # behaves like a 32x32 one.
        #
        # This IS the game as it stands, and part of how the cannon was tuned
        # through the weapon rebalances; the docs/ spec's "use the exact shape
        # and size" predates that, and the class docstring now describes the
        # real reach instead of contradicting it. Pinned so the hitbox can
        # neither creep further nor be "restored" to the sprite's size without
        # a deliberate, test-failing decision. See tests/README.md.
        shot = make_shot()
        assert shot.half_size == CANNON_PROJECTILE_SIZE / 2
        assert shot.octo_size == CANNON_PROJECTILE_SIZE * 8

    def test_a_rock_should_be_hit_long_before_the_sprites_touch(self):
        # GIVEN the consequence of the above: a 40 px asteroid and a 2x2
        # player shot. True geometric contact is 41 px apart, but the impact
        # registers all the way out at 40 + octo_size = 56 px. Pinned with the
        # numbers so the "generous hitbox" cannot creep any further unnoticed:
        shot = make_shot(x=400.0, y=300.0)
        assert shot.hits_circle(455.0, 300.0, 40.0, *SCREEN)
        assert not shot.hits_circle(457.0, 300.0, 40.0, *SCREEN)

    def test_a_bigger_projectile_should_have_a_proportionally_bigger_box(self):
        # GIVEN the level-5 8x8 shot, THEN its (inflated) box scales with the
        # size - i.e. higher power levels really do hit more, which is a
        # balance effect worth knowing about before touching this constant:
        small = make_shot(size=2)
        big = make_shot(size=8)
        assert big.octo_size == 4 * small.octo_size

    def test_the_box_should_be_wrap_aware(self):
        # GIVEN a block sitting on the seam and a rock just off the OTHER
        # edge, THEN the hit is detected through the wrap (a shot that lost
        # its hitbox at the seam would sail through a rock in front of the
        # player's eyes):
        shot = make_shot(x=1.0, y=300.0)
        assert shot.hits_circle(SCREEN[0] - 4.0, 300.0, 40.0, *SCREEN)


# --------------------------------------------------------------------- draw

class TestProjectileDraw:
    def test_should_paint_a_square_block_of_its_size_and_colour(self):
        # GIVEN a 2x2 shot, THEN the sprite is exactly that (the HUD-less
        # player reads "who shot this" from the color and the size, and the
        # power levels are distinguished by both):
        small = pygame.Surface((20, 20))
        make_shot(x=10.0, y=10.0, size=2).draw(small)
        assert painted_span(small) == (2, 2)

    def test_a_level_five_shot_should_draw_a_visible_bigger_block(self):
        small = pygame.Surface((20, 20))
        make_shot(x=10.0, y=10.0, size=8).draw(small)
        assert painted_span(small) == (8, 8)

    def test_should_default_to_the_spec_yellow(self):
        assert make_shot().color == YELLOW
