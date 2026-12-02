"""Game Mode: shrapnel mines - contacts, proximity, fuses, and the burst.

Spec: SuperAsteroids2.md -> "Weapons -> Shrapnel Mines". The arbitration here
is the most branchy in the game, and two of its rules are easy to break by
accident, so they get their own tests:

  * a CONTACT detonates instantly and bypasses the fuse - and during the launch
    grace only the CRAFT is exempt from that (a rock can still kill a fresh
    mine);
  * the 150 px proximity band only ARMS (latching) - it never detonates, and
    mines and powerup icons are deliberately not in the activation set.
"""

import math

import pytest

from superasteroids.constants import (
    MINE_ACTIVATION_RADIUS,
    MINE_BURST_ANGLES,
    MINE_BURST_PROJECTILE_DISTANCE,
    MINE_FRIENDLY_FIRE_MESSAGE,
    MINE_DETONATION_PARTICLE_COUNT,
    MINE_GRACE,
    MINE_LEVEL_SPECS,
    MINE_RADIUS,
)
from superasteroids.states.passes import mines
from superasteroids.entities.mine import ShrapnelMine
from superasteroids.entities.projectile import CannonProjectile
from superasteroids.sound import (
    SFX_MINE_ACTIVATED,
    SFX_MINE_DETONATE,
    SFX_UFO_DESTROYED,
)
from superasteroids.weapons import make_weapon
from weapon_setup import equip

WIDTH, HEIGHT = 800, 600
# The ship's default berth is the middle of the screen, which is where a mine
# naturally goes - and a mine sitting on the craft ends the frame before any
# other rule gets a vote. Every test here parks it out of the way and drags it
# back only when the friendly fire IS the point.
CRAFT_BERTH = (60.0, 540.0)


@pytest.fixture(autouse=True)
def parked_craft(game_state):
    """Keep the player out of the crossfire unless a test says otherwise."""
    game_state._craft.x, game_state._craft.y = CRAFT_BERTH
    return game_state._craft


def _mine(x=400.0, y=300.0, vx=0.0, vy=0.0, power_level=1, grace=0):
    """A mine, by default already out of its launch grace (armed and dangerous)."""
    mine = ShrapnelMine(x=x, y=y, vx=vx, vy=vy, power_level=power_level)
    mine.grace_frames = grace
    return mine


def _shot(x=400.0, y=300.0, vx=0.0, vy=0.0, burst=False):
    """A shrapnel-like slug. `burst=True` gives it the mine burst's own
    500 px budget instead of the cannon's 3000 px."""
    limit = MINE_BURST_PROJECTILE_DISTANCE if burst else None
    return CannonProjectile(x=x, y=y, vx=vx, vy=vy, grace_frames=0,
                            **({} if limit is None else {"distance_limit": limit}))


def _shield_up(game_state, power=1):
    weapon = equip(game_state, "Shield", power_level=power)
    weapon.on_press(game_state._craft, [])
    return weapon


# ---------------------------------------------------- contact detonations

class TestContactDetonation:
    def test_a_saucer_touching_a_mine_should_die_with_it(self, game_state,
                                                        fake_app,
                                                        fake_ufo):
        # GIVEN a saucer inside the mine's 12 px contact circle, THEN both are
        # gone and the burst is live (the saucer is destroyed by the same rules
        # as any other UFO kill - no score, usual cue):
        mine = _mine()
        game_state._mines = [mine]
        game_state._ufos = [fake_ufo(400.0 + MINE_RADIUS, 300.0)]

        assert mines.resolve_interactions(
            game_state._field, WIDTH, HEIGHT) is True
        assert game_state._mines == []
        assert game_state._ufos == []
        assert len(game_state._mine_projectiles) == 8
        assert SFX_UFO_DESTROYED in fake_app.sound.played

    def test_a_rock_touching_a_mine_should_survive_the_blast(self, game_state,
                                                            fake_asteroid):
        # GIVEN a rock that brushed a mine, THEN the mine is gone but the rock
        # carries on untouched (spec: the rock "continues" - a mine is not a
        # weapon aimed at asteroids, it is a weapon aimed at whatever flies
        # into it):
        rock = fake_asteroid(400.0 + MINE_RADIUS, 300.0)
        game_state._mines = [_mine()]
        game_state._asteroids = [rock]

        mines.resolve_interactions(game_state._field, WIDTH, HEIGHT)
        assert game_state._mines == []
        assert game_state._asteroids == [rock]
        assert rock.split_calls == 0

    def test_a_player_shot_touching_a_mine_should_be_spent_on_it(
            self, game_state):
        game_state._mines = [_mine()]
        game_state._projectiles = [_shot()]

        mines.resolve_interactions(game_state._field, WIDTH, HEIGHT)
        assert game_state._mines == []
        assert game_state._projectiles == []
        assert len(game_state._mine_projectiles) == 8

    def test_a_hostile_shot_touching_a_mine_should_trigger_it(
            self, game_state):
        # GIVEN a saucer bullet, THEN it is consumed and the mine bursts (the
        # mine does not care who fired it):
        game_state._mines = [_mine()]
        game_state._ufo_projectiles = [_shot()]

        mines.resolve_interactions(game_state._field, WIDTH, HEIGHT)
        assert game_state._ufo_projectiles == []
        assert len(game_state._mine_projectiles) == 8

    def test_a_burst_shot_should_chain_into_the_next_mine(self, game_state):
        # GIVEN one mine's shrapnel already in flight and a second mine in its
        # path, THEN the second detonates too and the shrapnel that triggered
        # it is spent (a chain reaction costs shrapnel, it does not multiply it
        # for free):
        game_state._mines = [_mine(400.0, 300.0)]
        game_state._mine_projectiles = [_shot(400.0, 300.0)]

        mines.resolve_interactions(game_state._field, WIDTH, HEIGHT)
        assert game_state._mines == []
        assert len(game_state._mine_projectiles) == 8  # the new burst, not 9

    def test_a_homing_missile_touching_a_mine_should_be_destroyed_with_it(
            self, game_state, real_missile):
        # GIVEN the player's own rocket flying into a mine, THEN both go (the
        # missile's warhead does not save it):
        game_state._mines = [_mine()]
        game_state._missiles = [real_missile(400.0 + MINE_RADIUS, 300.0)]

        mines.resolve_interactions(game_state._field, WIDTH, HEIGHT)
        assert game_state._mines == []
        assert game_state._missiles == []
        assert len(game_state._mine_projectiles) == 8

    def test_the_craft_touching_an_armed_mine_should_be_friendly_fire(
            self, game_state, fake_app):
        # GIVEN the player's own mine, out of grace, touching the ship, THEN
        # the frame aborts with the mine's OWN message (the game over screen
        # tells the player which weapon killed them):
        game_state._mines = [_mine(game_state._craft.x,
                                 game_state._craft.y)]

        assert mines.resolve_interactions(
            game_state._field, WIDTH, HEIGHT) is False
        assert fake_app.game_over_message == MINE_FRIENDLY_FIRE_MESSAGE

    def test_the_shield_should_survive_the_contact_and_bounce_the_craft(
            self, game_state, fake_app):
        # GIVEN the ring raised, THEN the mine still detonates (a shield is not
        # a mine disarmer) but the craft only takes the usual bounce away from
        # the blast:
        _shield_up(game_state)
        craft = game_state._craft
        game_state._mines = [_mine(craft.x + MINE_RADIUS + 4.0, craft.y)]

        assert mines.resolve_interactions(
            game_state._field, WIDTH, HEIGHT) is True
        assert fake_app.game_over_message is None
        assert len(game_state._mine_projectiles) == 8
        assert craft.vx < 0.0  # thrown away from the mine
        assert math.hypot(craft.vx, craft.vy) == pytest.approx(
            MINE_RADIUS / game_state._arsenal.active.bounce_divisor)

    def test_the_craft_should_be_exempt_during_the_launch_grace(
            self, game_state, fake_app):
        # GIVEN a mine dropped THIS frame (its 90-frame grace running) with the
        # ship still parked on it, THEN nothing happens at all (spec: during
        # grace the craft is the ONE object immune to a contact detonation,
        # which is what lets you drop mines without suicide):
        mine = _mine(game_state._craft.x, game_state._craft.y,
                     grace=MINE_GRACE)
        game_state._mines = [mine]

        assert mines.resolve_interactions(
            game_state._field, WIDTH, HEIGHT) is True
        assert game_state._mines == [mine]
        assert fake_app.game_over_message is None

    def test_every_OTHER_object_should_still_kill_a_mine_during_grace(
            self, game_state, fake_asteroid):
        # GIVEN the same fresh mine with a rock on it, THEN it detonates
        # immediately (the grace protects the CRAFT, not the mine's other
        # neighbours):
        mine = _mine(400.0, 300.0, grace=MINE_GRACE - 1)
        game_state._mines = [mine]
        game_state._asteroids = [fake_asteroid(400.0 + MINE_RADIUS, 300.0)]

        mines.resolve_interactions(game_state._field, WIDTH, HEIGHT)
        assert game_state._mines == []
        assert len(game_state._mine_projectiles) == 8


# ------------------------------------------------------ proximity activation

class TestProximityActivation:
    def test_an_object_in_the_band_should_arm_the_mine(self, game_state,
                                                      fake_app,
                                                      fake_asteroid):
        # GIVEN a rock inside the invisible 150 px band (but NOT touching),
        # THEN the mine is armed, the arming cue plays, and the rock is
        # untouched (proximity arms a fuse, it does not detonate):
        mine = _mine(400.0, 300.0)
        game_state._mines = [mine]
        game_state._asteroids = [fake_asteroid(
            400.0 + MINE_ACTIVATION_RADIUS, 300.0, radius=1.0)]

        mines.resolve_interactions(game_state._field, WIDTH, HEIGHT)
        assert mine.activated is True
        assert mine.detonation_timer > 0  # the fuse is lit, not yet out
        assert fake_app.sound.played == [SFX_MINE_ACTIVATED]

    def test_nothing_should_arm_a_mine_during_its_launch_grace(
            self, game_state, fake_app, fake_asteroid):
        # GIVEN the same rock in the band and a mine still graced, THEN the
        # mine stays unarmed and silent (spec: during grace NO object may
        # activate the mine):
        mine = _mine(400.0, 300.0, grace=MINE_GRACE - 1)
        game_state._mines = [mine]
        game_state._asteroids = [fake_asteroid(
            400.0 + MINE_ACTIVATION_RADIUS, 300.0, radius=1.0)]

        mines.resolve_interactions(game_state._field, WIDTH, HEIGHT)
        assert mine.activated is False
        assert fake_app.sound.played == []

    def test_an_object_outside_the_band_should_leave_it_quiet(self, game_state,
                                                             fake_asteroid):
        # GIVEN a rock one pixel past the band (measured to the rock's edge),
        # THEN the mine keeps scanning:
        mine = _mine(400.0, 300.0)
        game_state._mines = [mine]
        game_state._asteroids = [fake_asteroid(
            400.0 + MINE_ACTIVATION_RADIUS + 4.0, 300.0, radius=1.0)]

        mines.resolve_interactions(game_state._field, WIDTH, HEIGHT)
        assert mine.activated is False

    def test_a_second_trigger_should_not_re_announce_the_same_mine(
            self, game_state, fake_app, fake_asteroid):
        # GIVEN an already-armed mine, THEN more traffic in the band plays no
        # second arming cue (the latch is what keeps a crowded field from
        # machine-gunning the same sound):
        mine = _mine(400.0, 300.0)
        mine.activate()
        game_state._mines = [mine]
        game_state._asteroids = [fake_asteroid(
            400.0 + MINE_ACTIVATION_RADIUS, 300.0, radius=1.0)]

        mines.resolve_interactions(game_state._field, WIDTH, HEIGHT)
        assert fake_app.sound.played == []

    @pytest.mark.parametrize("neighbour", ["mine", "powerup", "fuel_pod"])
    def test_mines_and_drops_should_not_be_in_the_activation_set(
            self, game_state, fake_app, fake_drop, neighbour):
        # GIVEN the three kinds the spec EXCLUDES from the proximity fuse
        # (another mine, a powerup icon, a fuel pod) parked in the band, THEN
        # the mine stays unarmed (spec: mines pass through each other, and a
        # drifting icon would otherwise arm every mine it floats past):
        game_state._mines = [_mine(400.0, 300.0)]
        neighbour_mine = _mine(400.0 + MINE_ACTIVATION_RADIUS, 300.0)
        drop = fake_drop(400.0 + MINE_ACTIVATION_RADIUS, 300.0, radius=1.0)
        if neighbour == "mine":
            game_state._mines.append(neighbour_mine)
        elif neighbour == "powerup":
            game_state._powerups = [drop]
        else:
            game_state._fuel_pods = [drop]

        mines.resolve_interactions(game_state._field, WIDTH, HEIGHT)
        assert game_state._mines[0].activated is False
        assert fake_app.sound.played == []

    @pytest.mark.parametrize("kind", ["ufo", "projectile", "ufo_projectile",
                                     "mine_projectile", "missile", "craft"])
    def test_every_hostile_and_flying_object_should_arm_it(
            self, game_state, fake_app, real_missile, fake_ufo, parked_craft,
            kind):
        # GIVEN the activation set the spec DOES define (the craft, saucers,
        # every kind of projectile, and a homing rocket) brought into the band,
        # THEN the mine arms:
        mine = _mine(400.0, 300.0)
        game_state._mines = [mine]
        edge = 400.0 + MINE_ACTIVATION_RADIUS
        if kind == "ufo":
            game_state._ufos = [fake_ufo(edge, 300.0, radius=1.0)]
        elif kind == "projectile":
            game_state._projectiles = [_shot(edge, 300.0)]
        elif kind == "ufo_projectile":
            game_state._ufo_projectiles = [_shot(edge, 300.0)]
        elif kind == "mine_projectile":
            game_state._mine_projectiles = [_shot(edge, 300.0)]
        elif kind == "missile":
            game_state._missiles = [real_missile(edge, 300.0)]
        else:
            game_state._craft.x = 400.0 + MINE_ACTIVATION_RADIUS - 1.0
            game_state._craft.y = 300.0

        mines.resolve_interactions(game_state._field, WIDTH, HEIGHT)
        assert mine.activated is True, kind

    def test_the_band_should_reach_across_the_screen_wrap(self, game_state,
                                                         fake_asteroid):
        # GIVEN a mine 5 px inside the left edge and a rock 5 px inside the
        # right, THEN the band reaches through the seam (spec: the activation
        # radius is wrap-aware - otherwise a mine in a corner is only half a
        # mine):
        mine = _mine(5.0, 300.0)
        game_state._mines = [mine]
        game_state._asteroids = [fake_asteroid(WIDTH - 45.0, 300.0,
                                              radius=1.0)]

        mines.resolve_interactions(game_state._field, WIDTH, HEIGHT)
        assert mine.activated is True


# ------------------------------------------------------------------ the fuse

class TestFuseExpiry:
    def test_an_armed_mine_should_detonate_when_its_countdown_ends(
            self, game_state, fake_app):
        # GIVEN an armed mine whose countdown has run out (the ENTITY counts it
        # down; the state only reads it), THEN the pass detonates it:
        mine = _mine()
        mine.activate()
        mine.detonation_timer = 0
        game_state._mines = [mine]

        mines.resolve_interactions(game_state._field, WIDTH, HEIGHT)
        assert game_state._mines == []
        assert len(game_state._mine_projectiles) == 8
        assert SFX_MINE_DETONATE in fake_app.sound.played

    def test_an_unarmed_mine_should_never_detonate_on_the_timer(
            self, game_state):
        # GIVEN a mine whose countdown was never started, THEN it stays put:
        # the fuse belongs to the arming, and the pass must not read an
        # untouched timer as "expired":
        mine = _mine()
        game_state._mines = [mine]

        mines.resolve_interactions(game_state._field, WIDTH, HEIGHT)
        assert game_state._mines == [mine]
        assert game_state._mine_projectiles == []

    def test_a_mine_detonated_twice_in_one_frame_should_only_burst_once(
            self, game_state, fake_app, fake_asteroid):
        # GIVEN a mine that several passes could reach in the same frame (here:
        # a rock on it AND a shot through it), THEN the ValueError guards hold:
        # one burst, one cue:
        game_state._mines = [_mine(400.0, 300.0)]
        game_state._projectiles = [_shot(400.0, 300.0), _shot(400.0, 300.0)]

        mines.resolve_interactions(game_state._field, WIDTH, HEIGHT)
        assert len(game_state._mine_projectiles) == 8
        assert fake_app.sound.played.count(SFX_MINE_DETONATE) == 1


# ---------------------------------------------------------------- the burst

class TestBurstProjectiles:
    def test_a_detonation_should_burst_eight_way_from_the_mine(self,
                                                              game_state):
        # GIVEN a stationary mine, THEN its burst is 8 shots on the compass
        # points at the level's burst speed, with no self-immunity window and
        # the spec's shorter 500 px range:
        mine = _mine(400.0, 300.0, power_level=1)
        game_state._mines = [mine]

        shots = game_state._field.detonate_mine(mine)
        assert len(shots) == len(MINE_BURST_ANGLES) == 8
        speed = MINE_LEVEL_SPECS[0][2]
        for shot, angle in zip(shots, MINE_BURST_ANGLES):
            assert (shot.x, shot.y) == pytest.approx((400.0, 300.0))
            radians = math.radians(angle)
            assert (shot.vx, shot.vy) == pytest.approx(
                (speed * math.cos(radians), speed * math.sin(radians)))
            assert shot.distance_limit == MINE_BURST_PROJECTILE_DISTANCE
            assert shot.grace_frames == 0

    def test_a_moving_mine_should_carry_its_drift_into_the_burst(
            self, game_state):
        # GIVEN a mine still coasting at (2, 0), THEN every burst shot starts
        # from that drift (the burst is symmetric in the MINE's frame, which is
        # what the spec's "mine velocity plus the burst speed" means):
        mine = _mine(400.0, 300.0, vx=2.0, vy=0.0)
        game_state._mines = [mine]

        speed = MINE_LEVEL_SPECS[0][2]
        shots = game_state._field.detonate_mine(mine)
        for shot, angle in zip(shots, MINE_BURST_ANGLES):
            radians = math.radians(angle)
            assert (shot.vx, shot.vy) == pytest.approx(
                (2.0 + speed * math.cos(radians), speed * math.sin(radians)))

    def test_the_burst_should_reap_everything_it_touches(self, game_state,
                                                       no_saucer_payout,
                                                       fake_app,
                                                       fake_asteroid,
                                                       fake_ufo, fake_drop,
                                                       real_missile):
        # GIVEN one burst shot parked on each kind of target, THEN the
        # arbitration is: rock = scored split, everything else = destroyed with
        # no score, and each shot is spent on what it hit:
        game_state._asteroids = [fake_asteroid(100.0, 100.0, radius=40.0)]
        game_state._powerups = [fake_drop(200.0, 100.0, in_grace=False,
                                         radius=1.0)]
        game_state._fuel_pods = [fake_drop(300.0, 100.0, in_grace=False,
                                          radius=1.0)]
        game_state._ufos = [fake_ufo(500.0, 100.0, radius=1.0)]
        game_state._missiles = [real_missile(600.0, 100.0)]
        game_state._mine_projectiles = [
            _shot(100.0, 100.0), _shot(200.0, 100.0), _shot(300.0, 100.0),
            _shot(500.0, 100.0), _shot(600.0, 100.0)]

        assert mines.resolve_projectile_hits(game_state._field, WIDTH,
                                                       HEIGHT) is True
        assert game_state._score.hits == 1  # the rock only
        assert game_state._powerups == []
        assert game_state._fuel_pods == []
        assert game_state._ufos == []
        assert game_state._missiles == []
        assert game_state._mine_projectiles == []

    def test_a_grace_protected_icon_should_shrug_the_shrapnel(self, game_state,
                                                            fake_drop):
        game_state._powerups = [fake_drop(200.0, 100.0, in_grace=True,
                                         radius=1.0)]
        alive = _shot(200.0, 100.0)
        game_state._mine_projectiles = [alive]

        mines.resolve_projectile_hits(game_state._field, WIDTH, HEIGHT)
        assert game_state._powerups and game_state._mine_projectiles == [alive]

    def test_the_burst_should_chain_into_another_mine(self, game_state):
        # GIVEN a burst shot on a second mine, THEN the second one bursts and
        # its own shots join the list for the NEXT frame (the pass appends the
        # new bursts after iterating, precisely so a chain reaction cannot
        # iterate itself into a loop):
        game_state._mines = [_mine(200.0, 100.0)]
        game_state._mine_projectiles = [_shot(200.0, 100.0)]

        mines.resolve_projectile_hits(game_state._field, WIDTH, HEIGHT)
        assert game_state._mines == []
        assert len(game_state._mine_projectiles) == 8

    def test_the_burst_should_kill_the_player_with_the_mine_message(
            self, game_state, fake_app):
        # GIVEN a shrapnel shot parked on the craft and no immunity, THEN the
        # frame aborts with the mine's friendly-fire message:
        craft = game_state._craft
        game_state._mine_projectiles = [_shot(craft.x, craft.y)]

        assert mines.resolve_projectile_hits(game_state._field, WIDTH,
                                                       HEIGHT) is False
        assert fake_app.game_over_message == MINE_FRIENDLY_FIRE_MESSAGE

    def test_the_shield_should_absorb_its_own_shrapnel(self, game_state,
                                                      fake_app):
        # GIVEN the ring raised, THEN the shot that would have killed the
        # player is absorbed with no bounce and no death (spec: nothing
        # penetrates the ring):
        _shield_up(game_state)
        craft = game_state._craft
        game_state._mine_projectiles = [_shot(craft.x, craft.y)]

        assert mines.resolve_projectile_hits(game_state._field, WIDTH,
                                                       HEIGHT) is True
        assert game_state._mine_projectiles == []
        assert fake_app.game_over_message is None
        assert (craft.vx, craft.vy) == (0.0, 0.0)

    def test_a_power_five_mine_weapon_should_immune_the_player(self, game_state,
                                                              fake_app):
        # GIVEN the level-5 perk of the mine weapon, THEN the player walks
        # through their own shrapnel unharmed. Note the shrapnel is still
        # SPENT on the pass-through (the immunity branch consumes the shot -
        # pinned here in case someone expects it to carry on out the other
        # side):
        equip(game_state, "Shrapnel mines", power_level=5)
        craft = game_state._craft
        game_state._mine_projectiles = [_shot(craft.x, craft.y)]

        assert mines.resolve_projectile_hits(game_state._field, WIDTH,
                                                       HEIGHT) is True
        assert fake_app.game_over_message is None
        assert game_state._mine_projectiles == []

    def test_below_power_five_the_same_shot_should_still_kill(self, game_state,
                                                             fake_app):
        equip(game_state, "Shrapnel mines", power_level=4)
        craft = game_state._craft
        game_state._mine_projectiles = [_shot(craft.x, craft.y)]

        assert mines.resolve_projectile_hits(game_state._field, WIDTH,
                                                       HEIGHT) is False

    def test_a_shot_that_ran_out_of_range_should_be_dropped(self, game_state):
        # GIVEN a shrapnel shot that has flown its 500 px with nothing to hit,
        # THEN it is removed (the shorter mine range is the spec's balance
        # against an unbounded mine blast):
        spent = _shot(400.0, 100.0, vx=6.0, burst=True)
        spent.distance_traveled = MINE_BURST_PROJECTILE_DISTANCE
        game_state._mine_projectiles = [spent]

        mines.resolve_projectile_hits(game_state._field, WIDTH, HEIGHT)
        assert game_state._mine_projectiles == []


# --------------------------------------------------------------- detonation

class TestDetonationEffects:
    def test_detonating_should_make_noise_and_debris_once(self, game_state,
                                                          fake_app):
        # GIVEN a mine detonated twice in a row (two passes reaching it), THEN
        # the second call is a silent no-op: no second cue, no second burst,
        # and no second helping of debris:
        mine = _mine()
        game_state._mines = [mine]

        first = game_state._field.detonate_mine(mine)
        particles_after_first = len(game_state._particles)
        second = game_state._field.detonate_mine(mine)

        assert len(first) == 8 and second == []
        assert fake_app.sound.played == [SFX_MINE_DETONATE]
        assert len(game_state._particles) == particles_after_first

    def test_a_detonation_should_scatter_the_brown_cloud(self, game_state):
        # GIVEN the spec's 100-particle brown explosion, THEN that many
        # particles joined the cosmetic field at the mine's position:
        mine = _mine(123.0, 45.0)
        game_state._mines = [mine]

        game_state._field.detonate_mine(mine)
        assert len(game_state._particles) == MINE_DETONATION_PARTICLE_COUNT
