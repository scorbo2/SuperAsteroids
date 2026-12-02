"""Enemy UFOs: the drift, the deflection, the firing cadence, the spawn rule.

Spec: SuperAsteroids2.md -> "Enemy UFOs". The saucer has no velocity of its
own - it drifts at a constant 2 px/frame along a heading - so everything that
shoves it (a gravity well) rides in a separate push vector. That split is a
contract worth testing, because a well that could overwrite the heading would
make the saucer unreadable (and un-dodgeable).

The stealing and shooting ARBITRATION (a UFO taking a powerup, its bullet
killing the craft) is game-state work: see
``tests/test_game_state_ufos.py``.
"""

import math

import pytest

import superasteroids.entities.ufo as ufo_module
from superasteroids.constants import (
    CANNON_PROJECTILE_DISTANCE,
    CANNON_PROJECTILE_SIZE,
    CANNON_PROJECTILE_SPEED,
    CRAFT_SPAWN_SAFE_DISTANCE,
    PLAYER_RADIUS,
    UFO_DIRECTION_CHANGE_INTERVAL,
    UFO_FIRE_INTERVAL,
    UFO_MAX_PUSH_SPEED,
    UFO_OVAL_HEIGHT,
    UFO_OVAL_WIDTH,
    UFO_PROJECTILE_DISTANCE,
    UFO_RADIUS,
    UFO_SPAWN_ATTEMPTS,
    UFO_SPEED,
    UFO_TURN_MAX_DEGREES,
    YELLOW,
)
from superasteroids.entities.projectile import CannonProjectile
from superasteroids.entities.ufo import UFO, player_hits_ufo, spawn_ufo
from superasteroids.position_utils import torus_distance

SCREEN = (800, 600)


def make_ufo(x=400.0, y=300.0, heading=0.0):
    return UFO(x=x, y=y, heading=heading)


# ------------------------------------------------------------- the drift law

class TestUfoDrift:
    def test_should_drift_at_the_spec_speed_along_its_heading(self):
        # GIVEN saucers on four headings, THEN every one moves at exactly 2
        # px/frame (the speed is a property of the saucer, not of the roll):
        for heading in (0.0, 90.0, 180.0, 315.0):
            ufo = make_ufo(heading=heading)
            assert math.hypot(*ufo.velocity()) == pytest.approx(UFO_SPEED)

    def test_update_should_move_it_along_its_heading(self):
        # GIVEN a saucer heading straight DOWN the screen (screen angles: +Y
        # is down), THEN one frame carries it 2 px in +Y and not at all in X:
        ufo = make_ufo(x=400.0, y=300.0, heading=90.0)
        ufo.update(*SCREEN)
        assert (ufo.x, ufo.y) == pytest.approx((400.0, 302.0))

    def test_update_should_wrap_the_saucer(self):
        # GIVEN a saucer fully off the right edge by one pixel past its
        # bounding radius, THEN it re-enters from the left (the spec: screen
        # wrap on all edges):
        # Heading straight down so the saucer's own 2 px/frame drift cannot
        # move it along the axis being wrapped (update() moves first, wraps
        # second - the same order every entity uses):
        ufo = make_ufo(x=SCREEN[0] + UFO_RADIUS, heading=90.0)
        ufo.update(*SCREEN)
        assert ufo.x == pytest.approx(-UFO_RADIUS)

    def test_should_expose_velocity_as_plain_vx_vy_for_targeting(self):
        # GIVEN the missile's lead targeting reads ``obj.vx`` / ``obj.vy`` off
        # any target, THEN the saucer answers with its drift (asteroids carry
        # real attributes; the UFO computes them - same interface, one less
        # special case in the missile):
        ufo = make_ufo(heading=0.0)
        assert ufo.vx == pytest.approx(UFO_SPEED)
        assert ufo.vy == pytest.approx(0.0)


# ---------------------------------------------------------------- deflection

class TestUfoDeflection:
    def test_heading_should_hold_between_the_deflection_intervals(self):
        # GIVEN a saucer, THEN its heading is untouched until the interval
        # comes round (spec: every N frames, not a continuous wander):
        ufo = make_ufo(heading=45.0)
        for _ in range(UFO_DIRECTION_CHANGE_INTERVAL - 1):
            ufo.update(*SCREEN)
            assert ufo.heading == pytest.approx(45.0)

    def test_heading_should_deflect_by_at_most_the_max_on_the_interval(self,
                                                                      stub_random):
        # GIVEN either sign of random deflection, THEN on the interval frame
        # the heading moved by no more than the spec's 30 degrees...
        for seed, expected_sign in ((3, +1), (4, -1)):
            rng = stub_random(ufo_module, seed=seed)
            rng.uniform = lambda _low, _high, _s=expected_sign: (
                _s * UFO_TURN_MAX_DEGREES)
            ufo = make_ufo(heading=45.0)
            for _ in range(UFO_DIRECTION_CHANGE_INTERVAL):
                ufo.update(*SCREEN)
            turned = (ufo.heading - 45.0 + 180.0) % 360.0 - 180.0
            assert abs(turned) <= UFO_TURN_MAX_DEGREES + 1e-9
            assert turned == pytest.approx(expected_sign
                                           * UFO_TURN_MAX_DEGREES)

    def test_deflection_should_be_a_full_circle_safe_wrap(self, stub_random):
        # GIVEN a saucer about to deflect past 360, THEN the heading stays
        # inside [0, 360) (cos/sin survive either way, but the interval timer
        # and the missile's bearing math both assume the normalised range):
        rng = stub_random(ufo_module, seed=1)
        rng.uniform = lambda _low, _high: 20.0
        ufo = make_ufo(heading=350.0)
        for _ in range(UFO_DIRECTION_CHANGE_INTERVAL):
            ufo.update(*SCREEN)
        assert 0.0 <= ufo.heading < 360.0
        assert ufo.heading == pytest.approx(10.0)

    def test_deflection_timer_should_restart_after_each_turn(self, stub_random):
        # GIVEN two intervals' worth of frames, THEN the heading changed
        # exactly twice (a timer that failed to restart would leave the
        # saucer flying straight forever):
        rng = stub_random(ufo_module, seed=2)
        turns = []
        ufo = make_ufo(heading=0.0)

        def deflect(_low, high):
            turns.append(high)
            return UFO_TURN_MAX_DEGREES

        rng.uniform = deflect
        for _ in range(UFO_DIRECTION_CHANGE_INTERVAL * 2):
            ufo.update(*SCREEN)
        assert len(turns) == 2


# -------------------------------------------------------------------- firing

class TestUfoFiring:
    def test_should_not_be_ready_to_fire_on_spawn(self):
        # GIVEN a fresh saucer, THEN its cadence clock is full (spec: the
        # first shot comes a full interval after it appears - no instant
        # alpha-strike on a player who just spotted it):
        ufo = make_ufo()
        assert ufo.fire_ready is False

    def test_should_be_ready_after_exactly_one_firing_interval(self):
        ufo = make_ufo()
        for _ in range(UFO_FIRE_INTERVAL - 1):
            ufo.update(*SCREEN)
            assert ufo.fire_ready is False
        ufo.update(*SCREEN)
        assert ufo.fire_ready is True

    def test_firing_should_restart_the_cadence(self):
        # GIVEN a saucer that is ready, WHEN it fires, THEN the clock is full
        # again - the shot itself, not the frame counter, sets the pace (so a
        # saucer that could not fire still ages, but one that fires starts
        # its next interval from the shot):
        ufo = make_ufo()
        for _ in range(UFO_FIRE_INTERVAL):
            ufo.update(*SCREEN)
        ufo.fire_toward(700.0, 300.0, *SCREEN)
        assert ufo.fire_ready is False

    def test_fire_should_be_a_level_one_cannon_shot_with_half_the_range(self):
        # GIVEN the spec's "level 1 cannon projectile" with half the player's
        # travel budget, THEN the hostile shot is a 2x2 yellow block at 6
        # px/frame with a 500 px budget - and it is exactly HALF the player's
        # 1000 px, which is the balance the spec asks for:
        ufo = make_ufo(x=400.0, y=300.0, heading=0.0)
        shot = ufo.fire_toward(700.0, 300.0, *SCREEN)
        assert isinstance(shot, CannonProjectile)
        assert shot.size == CANNON_PROJECTILE_SIZE
        assert shot.color == YELLOW
        assert shot.distance_limit == UFO_PROJECTILE_DISTANCE
        assert UFO_PROJECTILE_DISTANCE == CANNON_PROJECTILE_DISTANCE / 2

    def test_fire_should_add_the_saucers_own_velocity(self):
        # GIVEN a saucer drifting up-screen at 2 px/frame that fires straight
        # up, THEN the bullet leaves at its drift PLUS the shot speed (the
        # same "craft velocity + projectile speed" law the player's cannon
        # uses, applied to the shooter):
        ufo = make_ufo(x=400.0, y=300.0, heading=270.0)
        shot = ufo.fire_toward(400.0, 100.0, *SCREEN)
        assert shot.vy == pytest.approx(-(UFO_SPEED + CANNON_PROJECTILE_SPEED))
        assert shot.vx == pytest.approx(0.0, abs=1e-9)

    def test_fire_should_aim_by_the_short_wrap_aware_path(self):
        # GIVEN a saucer 30 px inside the right edge and a craft 30 px inside
        # the left: 740 px apart in raw coordinates, 60 px apart through the
        # seam. THEN the shot is fired to the RIGHT - off the right edge and
        # back in on the left - because that is the short way to its target.
        # A saucer that aimed along raw coordinates would hit nothing but
        # open sky:
        ufo = make_ufo(x=SCREEN[0] - 30.0, y=300.0, heading=0.0)
        shot = ufo.fire_toward(30.0, 300.0, *SCREEN)
        assert shot.vx > 0.0
        assert shot.vx == pytest.approx(UFO_SPEED + CANNON_PROJECTILE_SPEED)
        assert shot.vy == pytest.approx(0.0, abs=1e-9)

    def test_hostile_shots_should_be_live_from_the_first_frame(self):
        # GIVEN the shooter needs no self-immunity window (enemy shots pass
        # through enemy saucers), THEN the bullet can hit the player
        # immediately:
        ufo = make_ufo()
        assert ufo.fire_toward(700.0, 300.0, *SCREEN).can_hit_player is True


# ------------------------------------------------------------------ pushes

class TestUfoPushes:
    def test_a_push_should_add_to_the_drift_without_touching_the_heading(self):
        # GIVEN a gravity well shoves a saucer, THEN the push shows up in the
        # velocity but the heading (and therefore the spec's 2 px/frame
        # drift) is untouched - the two are kept apart deliberately so a
        # field can never rewrite the saucer's own flight law:
        ufo = make_ufo(heading=0.0)
        ufo.apply_push(1.0, 1.0)
        assert ufo.vx == pytest.approx(UFO_SPEED + 1.0)
        assert ufo.vy == pytest.approx(1.0)
        assert ufo.heading == 0.0

    def test_pushes_should_accumulate_but_be_capped(self):
        # GIVEN repeated shoves from a big well, THEN the accumulated PUSH is
        # clamped to the ceiling (the saucer can be dragged around but never
        # launched out of the game as shrapnel)...
        # Pushed along +X, i.e. the same ray as the saucer's own drift, so
        # the two magnitudes add without a square root in the way:
        ufo = make_ufo(heading=0.0)
        for _ in range(50):
            ufo.apply_push(2.0, 0.0)
        assert ufo.vx == pytest.approx(UFO_SPEED + UFO_MAX_PUSH_SPEED)
        assert ufo.vy == pytest.approx(0.0)

        # ...and the cap covers the PUSH only: the total speed is the saucer's
        # own 2 px/frame ON TOP of the ceiling (the spec's drift is never
        # capped, only the external shove):
        assert math.hypot(ufo.vx, ufo.vy) == pytest.approx(
            UFO_SPEED + UFO_MAX_PUSH_SPEED)

    def test_a_push_should_move_the_saucer_on_the_next_frame(self):
        # GIVEN the pull is velocity-only (a well bends the path, it does not
        # teleport), THEN the displacement shows up when the saucer next
        # moves:
        ufo = make_ufo(x=400.0, y=300.0, heading=0.0)
        ufo.apply_push(3.0, 0.0)
        ufo.update(*SCREEN)
        assert (ufo.x, ufo.y) == pytest.approx((405.0, 300.0))

    def test_a_push_should_also_wrap_the_saucer(self):
        # GIVEN a shove big enough to carry a saucer clean off the field in
        # one frame, THEN it still re-enters from the other side (it does not
        # escape into the coordinates off-screen, where nothing could ever
        # reach it):
        ufo = make_ufo(x=SCREEN[0] + UFO_RADIUS, y=300.0, heading=90.0)
        ufo.apply_push(20.0, 0.0)
        ufo.update(*SCREEN)
        assert -UFO_RADIUS <= ufo.x < 0.0


# -------------------------------------------------------------- collision

class TestPlayerHitsUfo:
    def test_with_overlapping_bounding_circles_should_be_a_hit(
            self, fake_craft):
        # GIVEN the craft's 20 px circle and the saucer's bounding circle
        # touching at exactly the sum of the radii (inclusive):
        reach = PLAYER_RADIUS + UFO_RADIUS
        assert player_hits_ufo(fake_craft(400.0, 300.0),
                               make_ufo(x=400.0 + reach, y=300.0), *SCREEN)

    def test_with_a_clear_saucer_should_not_be_a_hit(self, fake_craft):
        reach = PLAYER_RADIUS + UFO_RADIUS
        assert not player_hits_ufo(fake_craft(400.0, 300.0),
                                   make_ufo(x=401.0 + reach, y=300.0),
                                   *SCREEN)

    def test_across_the_seam_should_be_a_hit(self, fake_craft):
        # GIVEN the pair tucked into opposite edges, THEN they collide (the
        # bounding circle is much wider than the drawn oval, so the hit is
        # generous - but it is at least wrap-aware like the rest of the game):
        assert player_hits_ufo(fake_craft(5.0, 300.0),
                               make_ufo(x=SCREEN[0] - 5.0, y=300.0), *SCREEN)

    def test_the_bounding_circle_should_be_wider_than_the_drawn_oval(self):
        # GIVEN the saucer's single collision circle, THEN it covers the 60 px
        # disc (the oval+dome is the sprite, the circle is the hitbox - pinned
        # so a "make the hitbox fair" change is a deliberate one):
        assert UFO_RADIUS >= UFO_OVAL_WIDTH / 2
        assert UFO_RADIUS > UFO_OVAL_HEIGHT / 2


# --------------------------------------------------------------- spawn rule

class TestUfoSpawn:
    def test_should_appear_clear_of_the_craft(self, stub_random):
        # GIVEN the spec's 200 px spawn clearance (wrap-aware), THEN no
        # saucer appears closer, over many rolls:
        stub_random(ufo_module)
        ship = (400.0, 300.0)
        for _ in range(40):
            ufo = spawn_ufo(*SCREEN, ship)
            assert torus_distance(ufo.x, ufo.y, *ship, *SCREEN) >= (
                CRAFT_SPAWN_SAFE_DISTANCE)

    def test_should_have_a_heading_anywhere_on_the_compass(self, stub_random):
        stub_random(ufo_module)
        headings = {spawn_ufo(*SCREEN, (400.0, 300.0)).heading
                    for _ in range(50)}
        assert len(headings) > 1
        assert all(0.0 <= heading < 360.0 for heading in headings)

    def test_should_fall_back_to_a_screen_corner_when_nothing_is_clear(
            self, monkeypatch):
        # GIVEN a screen where every candidate lands on the craft, THEN the
        # spawner uses the spec's last resort (a corner) after a fixed number
        # of attempts rather than looping:
        attempts = []
        monkeypatch.setattr(ufo_module.random, "uniform",
                            lambda low, high: (
                                attempts.append((low, high))
                                or (400.0 if high == SCREEN[0] else 300.0)))
        ufo = spawn_ufo(*SCREEN, (400.0, 300.0))
        # Position rolls only (the heading roll is bounded by 360), and the
        # fallback itself picks a corner with random.choice - no extra rolls:
        assert len([a for a in attempts if a[1] in SCREEN]) == (
            UFO_SPAWN_ATTEMPTS * 2)
        assert (ufo.x, ufo.y) in ((0.0, 0.0), (float(SCREEN[0]), 0.0),
                                  (0.0, float(SCREEN[1])),
                                  (float(SCREEN[0]), float(SCREEN[1])))
