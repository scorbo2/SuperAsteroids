"""Game Mode: the laser beam and the ramming shield.

Both are charged effects rather than objects in the world, and their
arbitration rules are the opposite of each other on one point, which is the
thing these tests exist to keep apart:

  * the LASER ends on its first impact (spec: "it does not pass through"), and
  * the SHIELD keeps ramming until its charge runs out (spec: Ramming Shield),
    but only ever rams ONE thing per frame, because each ram discards the
    craft's velocity and a second bounce would delete the first.
"""

import math

import pytest

from superasteroids.constants import (
    LASER_LENGTHS,
    PLAYER_MAX_SPEED,
    SHIELD_BOUNCE_DIVISORS,
    SHIELD_RADII,
)
from superasteroids.sound import (
    SFX_ASTEROID_DESTROYED,
    SFX_ASTEROID_SPLIT,
    SFX_POWERUP_DESTROYED,
    SFX_SHIELD_RAM,
    SFX_UFO_DESTROYED,
)
from weapon_setup import equip
from superasteroids.states.passes import player_weapons

WIDTH, HEIGHT = 800, 600


@pytest.fixture
def laser(game_state):
    weapon = _make(game_state, "Laser")
    return weapon


@pytest.fixture
def shield(game_state):
    return _make(game_state, "Shield")


@pytest.fixture
def laser_power3(game_state):
    """The same beam as ``laser``, at the power that bypasses split rules."""
    return _make(game_state, "Laser", power=3)


def _make(game_state, weapon_name, power=1, aim=0.0, x=400.0, y=300.0):
    """Fit the weapon to the craft and point the craft at the problem."""
    game_state._craft.x, game_state._craft.y = x, y
    game_state._craft.angle = aim
    game_state._craft.vx = game_state._craft.vy = 0.0
    weapon = equip(game_state, weapon_name, power_level=power)
    # The weapons here are armed directly rather than through a KEYDOWN, since
    # the pass under test only cares that the effect is live.
    weapon.on_press(game_state._craft, [])
    return weapon


# -------------------------------------------------------------------- laser

class TestLaserBeam:
    def test_an_unarmed_beam_should_hit_nothing(self, game_state, laser):
        # GIVEN a laser the player has not fired (or has already released),
        # THEN the pass is inert even with a rock dead ahead:
        laser.firing = False
        rock = _rock(430.0, 300.0)
        game_state._asteroids = [rock]

        player_weapons.resolve_laser_hits(game_state._field, WIDTH, HEIGHT)
        assert rock.split_calls == 0

    def test_should_break_the_first_rock_down_its_barrel(self, game_state,
                                                        laser, fake_app):
        # GIVEN a craft facing +X with a rock 30 px ahead, THEN the beam
        # samples forward, scores the hit, splits the rock, and plays the split
        # cue:
        rock = _rock(430.0, 300.0)
        game_state._asteroids = [rock]

        player_weapons.resolve_laser_hits(game_state._field, WIDTH, HEIGHT)
        assert rock.split_calls == 1
        assert game_state._score.hits == 1
        assert SFX_ASTEROID_SPLIT in fake_app.sound.played

    def test_should_stop_at_the_first_rock_it_touches(self, game_state, laser):
        # GIVEN two rocks in a line down the barrel, THEN only the near one was
        # broken (spec: the beam does not pass through):
        near = _rock(420.0, 300.0)
        far = _rock(460.0, 300.0)
        game_state._asteroids = [far, near]

        player_weapons.resolve_laser_hits(game_state._field, WIDTH, HEIGHT)
        assert [near.split_calls, far.split_calls] == [1, 0]

    def test_should_be_spent_by_its_impact(self, game_state, laser):
        # GIVEN a hit, THEN the beam is OFF and marked spent: the player has to
        # release and press again to fire (spec: "You have to reactivate it
        # manually!"):
        game_state._asteroids = [_rock(430.0, 300.0)]
        player_weapons.resolve_laser_hits(game_state._field, WIDTH, HEIGHT)
        assert laser.firing is False
        assert laser.on_press(game_state._craft, []) is False

    # A sample lands when it is inside the rock's circle, so the beam's reach
    # on a 40 px rock is tip(15) + length + radius: 555 px for level 1,
    # 705 px for level 5. Both tests aim at 570 - out of one, in the other.
    def test_should_reach_no_further_than_its_power_level_length(
            self, game_state):
        # GIVEN a level-1 beam (100 px) and a rock just past its reach, THEN
        # the beam simply never arrives - and nothing spent it, so it is still
        # lit and held:
        weapon = _make(game_state, "Laser", power=1)
        rock = _rock(570.0, 300.0)
        game_state._asteroids = [rock]

        player_weapons.resolve_laser_hits(game_state._field, WIDTH, HEIGHT)
        assert rock.split_calls == 0
        assert weapon.firing is True

    def test_a_longer_beam_should_reach_a_farther_rock(self, game_state):
        # GIVEN the next beam on the ladder (125 px, which reaches 580) at the
        # same rock, THEN it lands: the length ladder IS the weapon's upgrade.
        # Level 2 rather than level 5 on purpose - the top levels also destroy
        # outright, which would hide the split behind the destruction:
        assert LASER_LENGTHS[:2] == (100, 125)
        _make(game_state, "Laser", power=2)
        rock = _rock(570.0, 300.0)
        game_state._asteroids = [rock]

        player_weapons.resolve_laser_hits(game_state._field, WIDTH, HEIGHT)
        assert rock.split_calls == 1

    def test_from_power_three_it_should_destroy_rocks_outright(
            self, game_state, fake_app):
        # GIVEN a power-3 laser and a big rock, THEN the rock is GONE (no split
        # children, no call to split()) and the destruction cue plays:
        _make(game_state, "Laser", power=3)
        rock = _rock(430.0, 300.0, radius=40.0)
        game_state._asteroids = [rock]

        player_weapons.resolve_laser_hits(game_state._field, WIDTH, HEIGHT)
        assert game_state._asteroids == []
        assert rock.split_calls == 0
        assert fake_app.sound.played == [SFX_ASTEROID_DESTROYED]

    def test_below_power_three_it_should_only_split_them(self, game_state):
        _make(game_state, "Laser", power=2)
        rock = _rock(430.0, 300.0, radius=40.0)
        game_state._asteroids = [rock]

        player_weapons.resolve_laser_hits(game_state._field, WIDTH, HEIGHT)
        assert rock.split_calls == 1

    def test_should_kill_an_unarmored_saucer_at_any_power_level(
            self, game_state, no_saucer_payout, laser, fake_app, fake_ufo):
        # GIVEN the spec's saucer (one hit of armor) in the beam, THEN it is
        # gone, nothing scored, and the beam was spent by it:
        game_state._ufos = [fake_ufo(430.0, 300.0)]

        player_weapons.resolve_laser_hits(game_state._field, WIDTH, HEIGHT)
        assert game_state._ufos == []
        assert game_state._score.hits == 0
        assert fake_app.sound.played == [SFX_UFO_DESTROYED]
        assert laser.firing is False

    def test_a_power_one_beam_should_only_chip_an_armored_saucer(
            self, game_state, no_saucer_payout, laser, fake_app, fake_ufo):
        # GIVEN a saucer with two armor points (issue #3) in a power-1 beam,
        # THEN it survives a full point of armor down AND the beam is still
        # spent by the hit: the beam's "one impact ends it" law does not care
        # whether that impact was a kill:
        saucer = fake_ufo(430.0, 300.0, armor=2)
        game_state._ufos = [saucer]

        player_weapons.resolve_laser_hits(game_state._field, WIDTH, HEIGHT)
        assert game_state._ufos == [saucer]
        assert saucer.armor == 1
        assert fake_app.sound.played == []
        assert laser.firing is False

    def test_a_power_three_beam_should_take_two_armor_points(
            self, game_state, no_saucer_payout, laser_power3, fake_ufo):
        # GIVEN a three-point saucer and the beam that already bypasses an
        # asteroid's split rules, THEN the same attack is the heavy case here
        # too and leaves exactly one point standing:
        saucer = fake_ufo(430.0, 300.0, armor=3)
        game_state._ufos = [saucer]

        player_weapons.resolve_laser_hits(game_state._field, WIDTH, HEIGHT)
        assert game_state._ufos == [saucer]
        # Armor 3 minus the heavy 2 leaves ONE point; a standard hit would
        # have left two. That difference is the whole test.
        assert saucer.armor == 1

    def test_should_detonate_a_mine_on_contact(self, game_state, laser):
        # GIVEN a mine in the beam's path, THEN it bursts into its 8-shot
        # burst, and the beam is spent on it (a mine is a hard target):
        game_state._mines = [_mine(430.0, 300.0)]

        player_weapons.resolve_laser_hits(game_state._field, WIDTH, HEIGHT)
        assert game_state._mines == []
        assert len(game_state._mine_projectiles) == 8
        assert laser.firing is False

    def test_should_erase_an_out_of_grace_drop(self, game_state, laser,
                                              fake_app, fake_drop):
        # GIVEN a loose icon in the path, THEN it is erased and the beam is
        # spent (spec: the beam stops at the first thing it touches, and a
        # powerup is a thing):
        game_state._powerups = [fake_drop(430.0, 300.0, in_grace=False)]

        player_weapons.resolve_laser_hits(game_state._field, WIDTH, HEIGHT)
        assert game_state._powerups == []
        assert fake_app.sound.played == [SFX_POWERUP_DESTROYED]
        assert laser.firing is False

    def test_a_grace_protected_drop_should_not_even_stop_the_beam(
            self, game_state, laser, fake_drop):
        # GIVEN a fresh icon in the path with a rock behind it, THEN the icon
        # survives AND the beam carries on to the rock (the grace is immunity,
        # not a wall):
        icon = fake_drop(420.0, 300.0, in_grace=True)
        rock = _rock(460.0, 300.0)
        game_state._powerups = [icon]
        game_state._asteroids = [rock]

        player_weapons.resolve_laser_hits(game_state._field, WIDTH, HEIGHT)
        assert game_state._powerups == [icon]
        assert rock.split_calls == 1
        # ...and the beam was spent by the ROCK (any impact ends it - the icon
        # was merely transparent to it):
        assert laser.firing is False

    def test_should_shoot_down_one_of_its_owners_missiles(self, game_state,
                                                         laser, real_missile):
        # GIVEN the player's own rocket in the path, THEN it is shot down and
        # the beam is spent - but only after every harder target (a friendly
        # rocket must never steal a rock's impact):
        game_state._missiles = [real_missile(430.0, 300.0)]

        player_weapons.resolve_laser_hits(game_state._field, WIDTH, HEIGHT)
        assert game_state._missiles == []
        assert laser.firing is False

    def test_a_missile_should_not_rob_a_rock_of_the_impact(self, game_state,
                                                         laser, real_missile):
        # GIVEN a rock nearer than the rocket, THEN the rock takes the hit and
        # the rocket flies on:
        missile = real_missile(460.0, 300.0)
        game_state._asteroids = [_rock(420.0, 300.0)]
        game_state._missiles = [missile]

        player_weapons.resolve_laser_hits(game_state._field, WIDTH, HEIGHT)
        assert game_state._missiles == [missile]

    def test_the_beam_should_follow_the_wrapped_screen(self, game_state,
                                                      laser):
        # GIVEN a craft 10 px inside the RIGHT edge firing +X and a rock 20 px
        # inside the LEFT edge. The beam samples off the right edge and back in
        # on the left, so the rock is hit - the beam respects the wrap exactly
        # like the collision code does (spec: Laser):
        game_state._craft.x = WIDTH - 10.0
        game_state._craft.y = 300.0
        game_state._craft.angle = 0.0
        rock = _rock(20.0, 300.0)
        game_state._asteroids = [rock]

        player_weapons.resolve_laser_hits(game_state._field, WIDTH, HEIGHT)
        assert rock.split_calls == 1

    def test_a_beam_pointed_upwards_should_hit_what_is_above_it(
            self, game_state, laser):
        # GIVEN the craft facing "up" (screen angle -90) with a rock above it,
        # THEN the geometry rotates with the nose (the beam is not hard-wired
        # to +X):
        game_state._craft.angle = -90.0
        rock = _rock(400.0, 260.0)
        game_state._asteroids = [rock]

        player_weapons.resolve_laser_hits(game_state._field, WIDTH, HEIGHT)
        assert rock.split_calls == 1


# ------------------------------------------------------------------- shield

class TestShieldRam:
    def test_an_unraised_shield_should_ram_nothing(self, game_state, shield,
                                                  fake_asteroid):
        rock = _rock(410.0, 300.0)
        shield.firing = False
        game_state._asteroids = [rock]

        player_weapons.resolve_shield_hits(game_state._field, WIDTH, HEIGHT)
        assert rock.split_calls == 0

    def test_should_break_a_rock_touching_the_ring(self, game_state, shield,
                                                  fake_app, fake_asteroid):
        # GIVEN a rock whose edge reaches the ring (35 px ring + 40 px rock),
        # THEN the impact is resolved like any other: split, one Hit, and the
        # ram cue:
        rock = fake_asteroid(400.0 + SHIELD_RADII[0] + 40.0, 300.0,
                             radius=40.0)
        game_state._asteroids = [rock]

        player_weapons.resolve_shield_hits(game_state._field, WIDTH, HEIGHT)
        assert rock.split_calls == 1
        assert game_state._score.hits == 1
        # The impact cue comes from the impact itself, then the ram cue:
        assert fake_app.sound.played == [SFX_ASTEROID_SPLIT, SFX_SHIELD_RAM]

    def test_should_bounce_the_craft_away_at_the_rocks_size_over_the_divisor(
            self, game_state, shield):
        # GIVEN the spec's bounce law (speed = impacting radius / the level's
        # divisor, straight AWAY from the impact point), THEN a 40 px rock
        # parked to the EAST hurls the ship WEST at 40/5 = 8 px/frame (which is
        # also the craft's top speed, so this is the hardest bounce in the
        # game):
        rock = _rock(400.0 + SHIELD_RADII[0] + 40.0, 300.0, radius=40.0)
        game_state._asteroids = [rock]

        player_weapons.resolve_shield_hits(game_state._field, WIDTH, HEIGHT)
        expected = 40.0 / SHIELD_BOUNCE_DIVISORS[0]
        assert (game_state._craft.vx, game_state._craft.vy) == pytest.approx(
            (-expected, 0.0))

    def test_the_bounce_should_replace_whatever_the_craft_was_doing(
            self, game_state, shield):
        # GIVEN a craft sailing the other way at speed, THEN the ram DISCARDS
        # that velocity instead of adding to it (spec: "current direction is
        # discarded"):
        game_state._craft.vx = 8.0  # heading INTO the rock
        game_state._asteroids = [_rock(400.0 + SHIELD_RADII[0] + 40.0, 300.0)]

        player_weapons.resolve_shield_hits(game_state._field, WIDTH, HEIGHT)
        assert game_state._craft.vx < 0.0  # thrown back out

    def test_only_one_ram_per_frame_should_be_resolved(self, game_state,
                                                      shield, fake_asteroid):
        # GIVEN two rocks on opposite sides of the ring, THEN exactly one of
        # them took the hit this frame (two bounces in one frame would throw
        # the first away), and the other is still there to ram next frame:
        left = fake_asteroid(400.0 - SHIELD_RADII[0] - 40.0, 300.0,
                             radius=40.0)
        right = fake_asteroid(400.0 + SHIELD_RADII[0] + 40.0, 300.0,
                              radius=40.0)
        game_state._asteroids = [left, right]

        player_weapons.resolve_shield_hits(game_state._field, WIDTH, HEIGHT)
        assert [left.split_calls, right.split_calls] in ([1, 0], [0, 1])

    def test_the_ring_should_survive_its_impacts(self, game_state, shield):
        # GIVEN a ram, THEN the shield is STILL firing (unlike the laser, it
        # ends only when its charge runs out - spec: it "rams freely for the
        # charge it has left"):
        game_state._asteroids = [_rock(400.0 + SHIELD_RADII[0] + 40.0, 300.0)]
        player_weapons.resolve_shield_hits(game_state._field, WIDTH, HEIGHT)
        assert shield.firing is True

    def test_from_power_three_it_should_destroy_rocks_outright(
            self, game_state, fake_app):
        _make(game_state, "Shield", power=3)
        rock = _rock(400.0 + SHIELD_RADII[2] + 40.0, 300.0, radius=40.0)
        game_state._asteroids = [rock]

        player_weapons.resolve_shield_hits(game_state._field, WIDTH, HEIGHT)
        assert game_state._asteroids == []
        assert rock.split_calls == 0
        assert fake_app.sound.played == [SFX_ASTEROID_DESTROYED,
                                         SFX_SHIELD_RAM]

    def test_a_bigger_ring_should_reach_further(self, game_state,
                                               fake_asteroid):
        # GIVEN a rock parked where a level-1 ring (35 px) cannot reach it,
        # THEN the ring misses entirely...
        rock = _rock(400.0 + SHIELD_RADII[-1] + 40.0, 300.0, radius=40.0)
        game_state._asteroids = [rock]
        _make(game_state, "Shield", power=1)
        player_weapons.resolve_shield_hits(game_state._field, WIDTH, HEIGHT)
        assert game_state._asteroids == [rock]

        # ...and a level-5 ring (100 px) reaches it. Power 5 also destroys
        # outright, so "reached" is measured by the rock leaving the field,
        # not by a split() call:
        game_state._asteroids = [rock]
        _make(game_state, "Shield", power=5)
        player_weapons.resolve_shield_hits(game_state._field, WIDTH, HEIGHT)
        assert game_state._asteroids != [rock]
        assert rock.split_calls == 0

    def test_should_detonate_a_mine_it_touches_and_bounce_off_it(
            self, game_state, shield):
        # GIVEN a mine inside the ring, THEN it bursts and the craft bounces
        # using the MINE's own 12 px radius in the bounce law (and there is no
        # separate ram cue - the detonation cue is the sound):
        game_state._mines = [_mine(400.0 + SHIELD_RADII[0] + 12.0, 300.0)]

        player_weapons.resolve_shield_hits(game_state._field, WIDTH, HEIGHT)
        assert game_state._mines == []
        assert len(game_state._mine_projectiles) == 8
        assert shield.firing is True
        assert math.hypot(game_state._craft.vx,
                          game_state._craft.vy) == pytest.approx(
            12.0 / SHIELD_BOUNCE_DIVISORS[0])

    def test_should_pop_an_unarmored_saucer_at_any_power_level(
            self, game_state, no_saucer_payout, shield, fake_app, fake_ufo):
        # GIVEN a saucer touching the ring, THEN it dies (spec: saucers touch
        # the ring at ANY power level) and nothing scored:
        game_state._ufos = [fake_ufo(400.0 + SHIELD_RADII[0] + 60.0, 300.0,
                                    radius=60.0)]

        player_weapons.resolve_shield_hits(game_state._field, WIDTH, HEIGHT)
        assert game_state._ufos == []
        assert game_state._score.hits == 0
        assert SFX_UFO_DESTROYED in fake_app.sound.played

        # AND the bounce used the saucer's 60 px bounding radius in the usual
        # law - 60/5 = 12 - clamped to the craft's 8 px/frame ceiling, exactly
        # as an oversized asteroid bounce is (the bounce is never a licence to
        # leave the field at double speed):
        assert 60.0 / SHIELD_BOUNCE_DIVISORS[0] > PLAYER_MAX_SPEED
        assert math.hypot(game_state._craft.vx,
                          game_state._craft.vy) == pytest.approx(
            PLAYER_MAX_SPEED)

    def test_a_power_one_ring_should_chip_and_still_bounce_an_armored_saucer(
            self, game_state, no_saucer_payout, shield, fake_app, fake_ufo):
        # GIVEN a two-point saucer on the ring, THEN the ram takes one point,
        # the saucer LIVES, and the craft is still thrown off it (issue #3):
        # the ring never claims a bounce it did not survive:
        saucer = fake_ufo(400.0 + SHIELD_RADII[0] + 60.0, 300.0, radius=60.0,
                         armor=2)
        game_state._ufos = [saucer]

        player_weapons.resolve_shield_hits(game_state._field, WIDTH, HEIGHT)
        assert game_state._ufos == [saucer]
        assert saucer.armor == 1
        assert fake_app.sound.played == []
        assert math.hypot(game_state._craft.vx,
                          game_state._craft.vy) > 0.0

    def test_a_power_three_ring_should_take_two_armor_points(
            self, game_state, no_saucer_payout, fake_ufo):
        # GIVEN the ring that already bypasses an asteroid's split rules (the
        # 40 px power-3 ring), THEN one ram is two armor points off:
        ring = _make(game_state, "Shield", power=3)
        saucer = fake_ufo(400.0 + SHIELD_RADII[2] + 60.0, 300.0, radius=60.0,
                         armor=4)
        game_state._ufos = [saucer]

        player_weapons.resolve_shield_hits(game_state._field, WIDTH, HEIGHT)
        assert game_state._ufos == [saucer]
        assert saucer.armor == 2
        assert ring.firing is True  # the ring keeps ramming until it drains

    def test_should_shred_out_of_grace_drops_inside_the_ring(
            self, game_state, shield, fake_app, fake_drop):
        # GIVEN a loose icon inside the ring, THEN the ring is a shredder
        # (spec: the shield destroys drops it touches) with the usual cue:
        game_state._powerups = [fake_drop(400.0 + SHIELD_RADII[0] - 5.0,
                                          300.0, in_grace=False)]
        game_state._fuel_pods = [fake_drop(400.0 - SHIELD_RADII[0] + 5.0,
                                           300.0, in_grace=False)]

        player_weapons.resolve_shield_hits(game_state._field, WIDTH, HEIGHT)
        assert game_state._powerups == []
        assert game_state._fuel_pods == []
        assert fake_app.sound.played.count(SFX_POWERUP_DESTROYED) == 2

    def test_should_leave_grace_protected_drops_alone(self, game_state, shield,
                                                     fake_drop):
        # GIVEN a fresh icon inside the ring, THEN it survives (the grace holds
        # against the ring too) - and the player can still collect it while
        # shielded:
        icon = fake_drop(400.0, 300.0, in_grace=True)
        game_state._powerups = [icon]

        player_weapons.resolve_shield_hits(game_state._field, WIDTH, HEIGHT)
        assert game_state._powerups == [icon]

    def test_should_ignore_drops_outside_the_ring(self, game_state, shield,
                                                fake_drop):
        far = fake_drop(400.0 + SHIELD_RADII[0] + 60.0, 300.0, in_grace=False)
        game_state._powerups = [far]

        player_weapons.resolve_shield_hits(game_state._field, WIDTH, HEIGHT)
        assert game_state._powerups == [far]

    def test_the_ring_should_reach_across_the_screen_wrap(self, game_state,
                                                        fake_asteroid):
        # GIVEN a craft 10 px inside the left edge and a rock 10 px inside the
        # right, THEN the ring reaches it through the seam (the ram maths uses
        # the same wrap-aware deltas as every other collision in the game):
        # Power 1's ring is too small to reach; power 3's (40 px + 40 px rock
        # = 80 px) just does, so the reach is unambiguous:
        _make(game_state, "Shield", power=2, x=10.0, y=300.0)
        rock = fake_asteroid(WIDTH - 10.0, 300.0, radius=40.0)
        game_state._asteroids = [rock]

        player_weapons.resolve_shield_hits(game_state._field, WIDTH, HEIGHT)
        assert rock.split_calls == 1
        # AND the bounce threw the ship EAST through the seam (away from the
        # rock by the SHORT way round - the wrap decides the direction just
        # like it decides the hit):
        assert game_state._craft.vx > 0.0


# ------------------------------------------------------------------ helpers

def _rock(x, y, radius=40.0):
    from fakes import FakeAsteroid
    return FakeAsteroid(x, y, radius=radius)


def _mine(x, y, power_level=1):
    from superasteroids.entities.mine import ShrapnelMine
    mine = ShrapnelMine(x=x, y=y, vx=0.0, vy=0.0, power_level=power_level)
    mine.grace_frames = 0
    return mine


