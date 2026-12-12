"""Enemy UFOs: the drift, the deflection, the firing cadence, the spawn rule.

Spec: SuperAsteroids2.md -> "Enemy UFOs". The saucer has no velocity of its
own - it drifts at a constant 2 px/frame along a heading - so everything that
shoves it (a gravity well) rides in a separate push vector. That split is a
contract worth testing, because a well that could overwrite the heading would
make the saucer unreadable (and un-dodgeable).

The stealing and shooting ARBITRATION (a UFO taking a powerup, its bullet
killing the craft) is game-state work: see
``tests/test_game_state_ufos.py``.

Issue #3 turned this entity from a one-hit nuisance into a level-scaled
hostile: armor, drift speed and shot quality are all fixed by the level it was
born on, and ``hit`` is the single door damage comes through. The LEVELS
themselves are handed over by the game state; what is pinned here is the
scaling math and the saucer's own answer to being shot at.
"""

import math

import pygame
import pytest

import superasteroids.entities.ufo as ufo_module
from superasteroids.constants import (
    BLACK,
    CANNON_PROJECTILE_DISTANCE,
    CANNON_PROJECTILE_SIZE,
    CANNON_PROJECTILE_SPEED,
    CRAFT_SPAWN_SAFE_DISTANCE,
    PLAYER_RADIUS,
    RED,
    UFO_BASE_HITS,
    UFO_DAMAGE_HEAVY,
    UFO_DAMAGE_STANDARD,
    UFO_DIRECTION_CHANGE_INTERVAL,
    UFO_FIRE_INTERVAL,
    UFO_HIT_FLASH_FRAMES,
    UFO_LIGHT_COUNT,
    UFO_MAX_HITS,
    UFO_MAX_PUSH_SPEED,
    UFO_MAX_SPEED,
    UFO_OVAL_HEIGHT,
    UFO_OVAL_WIDTH,
    UFO_PROJECTILE_COLOR_LEVEL_BAND,
    UFO_PROJECTILE_COLORS,
    UFO_PROJECTILE_DISTANCE,
    UFO_PROJECTILE_MAX_DISTANCE,
    UFO_PROJECTILE_MAX_SPEED,
    UFO_RADIUS,
    UFO_SPAWN_ATTEMPTS,
    UFO_SPEED,
    UFO_SPEED_INCREMENT_PER_LEVEL,
    UFO_TURN_MAX_DEGREES,
    UFO_WRAP_MARGIN_X,
    UFO_WRAP_MARGIN_Y,
    YELLOW,
)
from superasteroids.entities.projectile import CannonProjectile
from superasteroids.entities.ufo import (
    UFO,
    player_hits_ufo,
    spawn_ufo,
    ufo_armor_for_level,
    ufo_projectile_color_for_level,
    ufo_projectile_distance_for_level,
    ufo_projectile_speed_for_level,
    ufo_speed_for_level,
)
from superasteroids.position_utils import torus_distance, wrap_around_box

SCREEN = (800, 600)


def make_ufo(x=400.0, y=300.0, heading=0.0, level=1):
    return UFO(x=x, y=y, heading=heading, level=level)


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
        # GIVEN a saucer one pixel past the point where its PAINT has left the
        # right edge (its wrap margin, NOT its 60 px hitbox), THEN it re-enters
        # from the left (the spec: screen wrap on all edges). Wrapping by the
        # hitbox instead would park the saucer in a band where nothing renders:
        # Heading straight down so the saucer's own 2 px/frame drift cannot
        # move it along the axis being wrapped (update() moves first, wraps
        # second - the same order every entity uses):
        ufo = make_ufo(x=SCREEN[0] + UFO_WRAP_MARGIN_X, heading=90.0)
        ufo.update(*SCREEN)
        assert ufo.x == pytest.approx(-UFO_WRAP_MARGIN_X)

    def test_should_expose_velocity_as_plain_vx_vy_for_targeting(self):
        # GIVEN the missile's lead targeting reads ``obj.vx`` / ``obj.vy`` off
        # any target, THEN the saucer answers with its drift (asteroids carry
        # real attributes; the UFO computes them - same interface, one less
        # special case in the missile):
        ufo = make_ufo(heading=0.0)
        assert ufo.vx == pytest.approx(UFO_SPEED)
        assert ufo.vy == pytest.approx(0.0)


# ---------------------------------------------------------- wrap visibility


class TestWrapVisibility:
    """A saucer must never be entirely unrenderable.

    The bug this pins: the saucer used to wrap by its 60 px COLLISION circle,
    so it could drift up to 30 px (horizontally) or 51 px (vertically) past an
    edge with nothing drawn at all - audible, because the hum loop keys on the
    saucer's EXISTENCE (which is correct), and lethal, because
    ``player_hits_ufo`` is wrap-aware. Invisible AND able to kill you is not a
    difficulty knob.

    Rendering the saucer at every position its own wrap band leaves reachable
    and reading the pixels back is the only check that cannot be satisfied by a
    number that merely looks like the sprite's size. It is also the only check
    that catches the off-by-one: a 60 px disc needs a 29 px margin, not 30,
    because a pygame Rect of width 60 centred at x covers x-30..x+29, so at
    x=-30 not one column of it is on screen.
    """

    FIELD = (140, 110)          # any small window; the band is relative to it

    def _pixels_on_screen(self, saucer):
        """Pixels this saucer's ``draw`` actually puts on a surface."""
        surface = pygame.Surface(self.FIELD)
        surface.fill(BLACK)
        saucer.draw(surface)
        black = pygame.mask.from_threshold(surface, BLACK, (8, 8, 8)).count()
        return self.FIELD[0] * self.FIELD[1] - black

    @staticmethod
    def _wrap_leaves_it_alone(x, y, width, height):
        """True iff the entity's own wrap would not move this position.

        Asking ``wrap_around_box`` instead of restating its band, so this test
        cannot quietly drift out of sync with the margins it is auditing.
        """
        wrapped_x, wrapped_y = wrap_around_box(
            x, y, UFO_WRAP_MARGIN_X, UFO_WRAP_MARGIN_Y, width, height)
        return (abs(wrapped_x - x) < 1e-9 and abs(wrapped_y - y) < 1e-9)

    @pytest.mark.parametrize("axis", ["x", "y"])
    def test_every_position_the_wrap_allows_should_show_paint(self, axis):
        width, height = self.FIELD
        extent, margin = ((width, UFO_WRAP_MARGIN_X) if axis == "x"
                          else (height, UFO_WRAP_MARGIN_Y))
        other = float(height // 2) if axis == "x" else float(width // 2)
        checked = 0
        # GIVEN every whole position in a range wider than the wrap band,
        # WHEN only those the wrap itself is content to leave alone are kept,
        # THEN each one renders at least one pixel of saucer:
        for offset in range(-2 * margin, extent + 2 * margin + 1):
            x, y = ((float(offset), other) if axis == "x"
                    else (other, float(offset)))
            if not self._wrap_leaves_it_alone(x, y, width, height):
                continue           # the wrap moves it: not a resting place
            checked += 1
            assert self._pixels_on_screen(make_ufo(x=x, y=y)) > 0, (
                f"a saucer centred at {axis}={offset} renders nothing: the "
                f"wrap margin no longer matches the drawn sprite"
            )
        # AND the sweep really did walk the whole band, so the loop above was
        # not vacuously satisfied by an empty set of positions:
        assert checked == extent + 2 * margin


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
        ufo = make_ufo(x=SCREEN[0] + UFO_WRAP_MARGIN_X, y=300.0,
                       heading=90.0)
        ufo.apply_push(20.0, 0.0)
        ufo.update(*SCREEN)
        assert -UFO_WRAP_MARGIN_X <= ufo.x < 0.0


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

    def test_should_be_built_at_the_level_it_was_asked_for(self, stub_random):
        # GIVEN a spawner call that names a level, THEN the saucer that comes
        # back carries that level's stats (issue #3): the level is a spawn
        # parameter precisely so nobody has to remember to update a saucer
        # later:
        stub_random(ufo_module)
        saucer = spawn_ufo(*SCREEN, (400.0, 300.0), level=6)
        assert saucer.level == 6
        assert saucer.armor == ufo_armor_for_level(6)
        assert saucer.speed == ufo_speed_for_level(6)

    def test_should_default_to_the_original_spec_saucer(self, stub_random):
        # GIVEN a caller with no level in hand, THEN it gets the level-1 saucer
        # the spec describes - 2 px/frame, one hit of armor:
        stub_random(ufo_module)
        saucer = spawn_ufo(*SCREEN, (400.0, 300.0))
        assert saucer.level == 1
        assert saucer.armor == UFO_BASE_HITS == 1
        assert saucer.speed == UFO_SPEED == 2


# ------------------------------------------------------- level scaling (#3)

class TestUfoLevelScaling:
    def test_armor_should_step_up_one_point_every_two_levels(self):
        # GIVEN the first seven levels, THEN armor grows slowly: a level-6
        # field of saucers has to stay beatable with a cannon, so the curve is
        # +1 every OTHER level rather than +1 every level:
        assert [ufo_armor_for_level(level) for level in range(1, 8)] == [
            1, 1, 2, 2, 3, 3, 4]

    def test_armor_should_stop_at_the_ceiling(self):
        # GIVEN an absurd level, THEN armor stops at the cap. Uncapped scaling
        # is a difficulty curve that plays itself:
        assert ufo_armor_for_level(999) == UFO_MAX_HITS

    def test_armor_should_not_go_below_one_for_a_stray_level(self):
        # GIVEN the kind of level no game state should ever pass (0, negative),
        # THEN the saucer is built at level 1 rather than with zero or negative
        # armor - which would make an immortal saucer out of a typo:
        for stray in (0, -5):
            assert ufo_armor_for_level(stray) == UFO_BASE_HITS
            assert make_ufo(level=stray).armor == UFO_BASE_HITS

    def test_speed_should_climb_with_the_level_and_then_stop(self):
        # GIVEN the drift law, THEN level 1 is still the spec's 2 px/frame,
        # level 3 has had two increments, and no level outruns the ceiling:
        assert ufo_speed_for_level(1) == UFO_SPEED
        assert ufo_speed_for_level(3) == pytest.approx(
            UFO_SPEED + 2 * UFO_SPEED_INCREMENT_PER_LEVEL)
        assert ufo_speed_for_level(999) == UFO_MAX_SPEED

    def test_a_saucer_should_drift_at_its_own_levels_speed(self):
        # GIVEN two saucers in the same frame, THEN each moves at the speed of
        # the level it was BORN on: a level-2 saucer does not mutate into a
        # level-3 one just because the player cleared the field (that would
        # make an old saucer silently more dangerous than the one the player
        # was already dodging):
        young, old = make_ufo(heading=0.0, level=1), make_ufo(heading=0.0,
                                                             level=5)
        assert math.hypot(*old.velocity()) > math.hypot(*young.velocity())
        assert math.hypot(*old.velocity()) == pytest.approx(
            ufo_speed_for_level(5))

    def test_hostile_shots_should_gain_speed_and_reach_with_the_level(self):
        # GIVEN a level-1 and a level-5 saucer firing straight down +X with no
        # drift contribution isolated, THEN the later slug is both faster and
        # longer-ranged (issue #3's "shoot farther, hit harder"):
        first = make_ufo(heading=0.0, level=1).fire_toward(700.0, 300.0,
                                                           *SCREEN)
        fifth = make_ufo(heading=0.0, level=5).fire_toward(700.0, 300.0,
                                                           *SCREEN)
        assert fifth.vx > first.vx
        assert fifth.distance_limit > first.distance_limit
        assert fifth.color != first.color

    def test_hostile_shot_speed_should_be_the_levels_own_number(self):
        # GIVEN a saucer drifting along +X that fires along +X, THEN the slug
        # leaves at the shooter's drift PLUS the level's shot speed - the same
        # "shooter velocity + projectile speed" law the player's cannon uses:
        for level in (1, 3, 5, 9):
            saucer = make_ufo(heading=0.0, level=level)
            shot = saucer.fire_toward(700.0, 300.0, *SCREEN)
            assert shot.vx - saucer.vx == pytest.approx(
                ufo_projectile_speed_for_level(level))
            assert shot.distance_limit == pytest.approx(
                ufo_projectile_distance_for_level(level))

    def test_hostile_shot_reach_should_stop_at_the_players_own_range(self):
        # GIVEN the travel budget's ceiling, THEN it is EXACTLY the player's
        # level-1 range: a saucer may out-range a level-1 cannon slug (500 px)
        # but never out-range a player standing their ground:
        assert UFO_PROJECTILE_MAX_DISTANCE == CANNON_PROJECTILE_DISTANCE
        assert ufo_projectile_distance_for_level(1) == UFO_PROJECTILE_DISTANCE
        assert ufo_projectile_distance_for_level(999) == (
            UFO_PROJECTILE_MAX_DISTANCE)
        assert ufo_projectile_speed_for_level(999) == UFO_PROJECTILE_MAX_SPEED

    def test_hostile_slug_color_should_warn_before_it_hurts(self):
        # GIVEN the color bands, THEN the slug goes yellow -> orange -> red as
        # the saucer's level climbs, and stays red forever (the player's only
        # readable cue that this one shoots further):
        second_band = 1 + UFO_PROJECTILE_COLOR_LEVEL_BAND
        assert ufo_projectile_color_for_level(1) == UFO_PROJECTILE_COLORS[0]
        assert ufo_projectile_color_for_level(second_band) == (
            UFO_PROJECTILE_COLORS[1])
        assert ufo_projectile_color_for_level(999) == RED
        assert make_ufo(level=999).fire_toward(700.0, 300.0,
                                               *SCREEN).color == RED

    def test_the_drawn_slug_should_not_grow_with_the_level(self):
        # GIVEN a level-1 and a level-99 slug, THEN both are the spec's 2x2
        # block: a projectile's hitbox is EIGHT times its drawn size, so
        # "scaling up the sprite" would have quietly doubled a hostile bullet's
        # reach (and quadrupled what it can touch). The color is the scaling
        # knob here, on purpose:
        assert make_ufo(level=1).fire_toward(700.0, 300.0, *SCREEN).size == (
            CANNON_PROJECTILE_SIZE)
        assert make_ufo(level=99).fire_toward(700.0, 300.0, *SCREEN).size == (
            CANNON_PROJECTILE_SIZE)

    def test_a_level_one_saucer_should_still_be_the_specs_original(self):
        # GIVEN the level-1 saucer, THEN every number is the one the spec (and
        # every game played before issue #3) expects: 2 px/frame drift, a 2x2
        # yellow slug at the player's level-1 speed with half the range:
        saucer = make_ufo(heading=0.0, level=1)
        shot = saucer.fire_toward(700.0, 300.0, *SCREEN)
        assert math.hypot(*saucer.velocity()) == UFO_SPEED
        assert shot.size == CANNON_PROJECTILE_SIZE
        assert shot.color == YELLOW
        assert shot.distance_limit == UFO_PROJECTILE_DISTANCE == 500
        assert shot.vx - saucer.vx == CANNON_PROJECTILE_SPEED


# ------------------------------------------------------------------- armor

class TestUfoArmor:
    def test_a_hit_short_of_zero_armor_should_leave_it_flying(self):
        # GIVEN a three-point saucer and a standard hit, THEN it reports "not
        # dead" and is one point down (the game state keys every death effect
        # off exactly that answer):
        saucer = make_ufo(level=9)
        saucer.armor = 3
        assert saucer.hit(UFO_DAMAGE_STANDARD) is False
        assert saucer.armor == 2

    def test_the_hit_that_takes_the_last_point_should_report_the_kill(self):
        saucer = make_ufo()
        saucer.armor = 1
        assert saucer.hit(UFO_DAMAGE_STANDARD) is True
        assert saucer.armor == 0

    def test_overkill_should_be_allowed_through(self):
        # GIVEN a one-point saucer under a warhead, THEN the kill is reported
        # and the armor is left negative rather than clamped: nothing counts on
        # armor being unsigned, and clamping would throw away the record of a
        # warhead that over-spent itself:
        saucer = make_ufo()
        saucer.armor = 1
        assert saucer.hit(UFO_DAMAGE_HEAVY) is True
        assert saucer.armor == 1 - UFO_DAMAGE_HEAVY

    def test_a_toothless_hit_should_do_nothing_at_all(self):
        # GIVEN zero (or negative, from any arithmetic slip upstream) damage,
        # THEN the saucer is untouched AND unflashed: a hit that cannot hurt
        # must not be able to hand the player feedback that a hit landed:
        for damage in (0, -3):
            saucer = make_ufo()
            assert saucer.hit(damage) is False
            assert saucer.armor == UFO_BASE_HITS
            assert saucer.hit_flash_frames == 0

    def test_hit_should_assume_the_standard_damage(self):
        # GIVEN the two-weapon split lives in the game state (it decides what
        # an attack is worth), THEN the saucer's own default is the light hit:
        saucer = make_ufo()
        saucer.armor = 2
        assert saucer.hit() is False
        assert saucer.hit() is True

    def test_a_surviving_hit_should_flash_for_the_configured_frames(self):
        # GIVEN a hit the saucer lived through, THEN the hull flashes, and the
        # flash runs itself down to zero with no help from the game state:
        saucer = make_ufo()
        saucer.armor = 5
        saucer.hit()
        assert saucer.hit_flash_frames == UFO_HIT_FLASH_FRAMES
        for frame in range(1, UFO_HIT_FLASH_FRAMES + 1):
            saucer.update(*SCREEN)
            assert saucer.hit_flash_frames == UFO_HIT_FLASH_FRAMES - frame

    def test_rim_lights_should_burn_out_as_armor_does(self):
        # GIVEN a pristine saucer, THEN all six lights burn, and each point of
        # armor lost takes lights with it (this is the armor gauge - the game
        # has no saucer HUD widget):
        saucer = make_ufo(level=9)          # 5 armor points at this level
        assert saucer.armor == ufo_armor_for_level(9)
        assert saucer.lit_light_count == UFO_LIGHT_COUNT
        previous = saucer.lit_light_count
        while saucer.armor > 1:
            saucer.armor -= 1
            current = saucer.lit_light_count
            assert current <= previous      # lights only ever go OUT
            previous = current
        assert saucer.lit_light_count < UFO_LIGHT_COUNT  # some HAVE gone dark

    def test_lights_should_never_ask_for_more_rims_than_the_saucer_has(self):
        # GIVEN armor ABOVE what the saucer's level was scaled for (which a
        # test, a debug buff, or a future "elite" saucer can hand it), THEN the
        # light count stops at the rim the saucer actually has: a "count" of 30
        # lights on a 6-light saucer is unusable for anything that iterates it:
        saucer = make_ufo(level=1)          # spawned with ONE armor point
        saucer.armor = 5
        assert saucer.lit_light_count == UFO_LIGHT_COUNT
        saucer.armor = 500
        assert saucer.lit_light_count == UFO_LIGHT_COUNT

        # AND the property stays a legal light count for every level/armor mix,
        # dead-negative armor included:
        for level in range(1, 20):
            for armor in range(-1, ufo_armor_for_level(level) + 3):
                probe = make_ufo(level=level)
                probe.armor = armor
                assert 1 <= probe.lit_light_count <= UFO_LIGHT_COUNT

    def test_a_fatal_hit_should_leave_no_flash_state_on_the_wreck(self):
        # GIVEN the hit that takes the LAST armor point, THEN the saucer reports
        # the kill and is not left in the "I was hit and I survived" flash
        # state. The game state deletes the wreck in the same frame, so nothing
        # renders it today - but the flash means "still flying", and a wreck
        # that claims that is a bug waiting for a death animation:
        saucer = make_ufo()
        saucer.armor = 1
        assert saucer.hit(UFO_DAMAGE_STANDARD) is True
        assert saucer.hit_flash_frames == 0

    def test_a_barely_alive_saucer_should_still_show_one_light(self):
        # GIVEN a single point of armor left, THEN at least one light still
        # burns: "no lights" must never be a state a player can mistake for a
        # kill that did not happen:
        saucer = make_ufo(level=15)         # the capped 8 points
        saucer.armor = 1
        assert saucer.lit_light_count == 1
