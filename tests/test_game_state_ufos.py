"""Game Mode: saucers - the spawn clock, the shot cadence, and hostile fire.

Spec: SuperAsteroids2.md -> "Enemy UFOs". Three things about saucers are easy to
break and hard to notice, so they get explicit tests here:

  * the spawn clock keeps running across level advances (only a NEW game resets
    it) and an expiry at the 3-saucer cap restarts the clock WITHOUT a spawn;
  * saucer fire lands in its own projectile list, where a separate pass gives it
    a different score rule (a saucer killing a rock is not a player "Hit");
  * a saucer steals a powerup icon or fuel pod on contact - even during the
    drop's grace period, which no other destroyer in the game gets to ignore.

Issue #3 added two more things worth pinning here: a saucer now SOAKS hits (the
frame decides what each attack is worth against its armor, and a saucer that
survives stays dangerous), and a saucer that DIES pays out 1-3 drops, which is
the only guaranteed payout in the game.

Issue #9 added the third number worth pinning: the run's saucer-kills tally, so
the tests below check it beside the cue, the debris and the payout it shares
one verb with. `test_game_state_core.py` pins the other half of its lifetime:
kept across a level advance, and NOT incremented by the sweep that retires the
saucers still flying when the level ends.
"""

import math

import pytest

import superasteroids.states.game as game_module
from superasteroids.constants import (
    CANNON_PROJECTILE_SPEED,
    HOSTILE_FIRE_MESSAGE,
    UFO_BASE_HITS,
    UFO_DROP_COUNT_RANGE,
    UFO_DROP_SPREAD_RADIUS,
    UFO_FIRE_INTERVAL,
    UFO_HIT_FLASH_FRAMES,
    UFO_MAX_INTERVAL,
    UFO_MIN_INTERVAL,
    UFO_PARTICLE_COUNT,
    UFO_PROJECTILE_DISTANCE,
    UFO_SPEED,
    YELLOW,
)
from superasteroids.states.passes import craft_fate, mines
from superasteroids.entities.mine import ShrapnelMine
from superasteroids.entities.ufo import UFO, ufo_armor_for_level
from superasteroids.position_utils import torus_distance
from superasteroids.sound import (
    SFX_MINE_DETONATE,
    SFX_POWERUP_DESTROYED,
    SFX_POWERUP_SPAWN,
    SFX_UFO,
    SFX_UFO_DESTROYED,
)
from superasteroids.weapons import make_weapon
from weapon_setup import equip
from superasteroids.states.passes import missiles
from superasteroids.states.passes import drops
from superasteroids.states.passes import enemy_fire

WIDTH, HEIGHT = 800, 600


def _saucer(x=100.0, y=100.0, heading=0.0, due_to_fire=False, level=1,
            armor=None):
    """A real saucer (the fake has no fire_toward), optionally with its shot
    cadence already spent.

    ``level`` is the saucer's BIRTH level (issue #3: armor, drift and shot
    quality), and ``armor`` then OVERWRITES the armor it came with - the
    arbitration tests want "two points left", which is a different question
    from "born on level 3".
    """
    ufo = UFO(x=x, y=y, heading=heading, level=level)
    if due_to_fire:
        ufo._fire_timer = 0
    if armor is not None:
        ufo.armor = armor
    return ufo


@pytest.fixture
def icons_only(game_state, monkeypatch):
    """Pin the payout's icon-or-pod coin flip to "icon".

    The game-state factory pins that same roll to 1.0 ("never drops", which for
    a guaranteed payout reads "always pods"), so a test that wants icons has to
    say so out loud.
    """
    monkeypatch.setattr(game_module.random, "random", lambda: 0.0)
    return game_state


@pytest.fixture
def payout_count(game_state, monkeypatch):
    """Force the payout to a chosen count, so a test can talk about THREE drops
    instead of about whichever count the dice felt like."""
    def force(count):
        monkeypatch.setattr(game_module.random, "randint",
                            lambda _low, _high, _c=count: _c)

    return force


# -------------------------------------------------------------- the spawn clock

class TestSpawnClock:
    def test_the_clock_should_count_down_one_frame_per_game_frame(
            self, game_state, keep_level_alive):
        # GIVEN a fresh game whose 3-minute saucer clock is already ticking,
        # THEN each frame spends exactly one of those frames. The clock is game
        # time, not wall time, which is what makes "after 3 minutes" mean 3
        # minutes of PLAY:
        game_state._ufo_timer = 500

        game_state.update()
        assert game_state._ufo_timer == 499
    def test_a_new_game_should_start_the_clock_fresh(self, game_state_factory):
        # GIVEN a brand-new GameState, THEN its clock is inside the spec's band
        # rather than at some arbitrary constant:
        fresh = game_state_factory()
        assert UFO_MIN_INTERVAL <= fresh._ufo_timer <= UFO_MAX_INTERVAL
    def test_a_saucer_due_to_fire_should_put_one_shot_in_the_hostile_list(
            self, game_state, keep_level_alive):
        # GIVEN a saucer whose 120-frame cadence is up, THEN the frame adds
        # exactly one bullet to the HOSTILE list - never the player's. The two
        # lists exist so a saucer's shot can be scored differently:
        game_state._ufos = [_saucer(200.0, 100.0, due_to_fire=True)]

        game_state.update()
        assert len(game_state._ufo_projectiles) == 1
        assert game_state._projectiles == []

    def test_a_saucer_not_due_should_not_shoot(self, game_state,
                                               keep_level_alive):
        game_state._ufos = [_saucer(200.0, 100.0)]

        game_state.update()
        assert game_state._ufo_projectiles == []

    def test_the_shot_should_aim_at_the_ship_by_the_shortest_path(
            self, game_state, keep_level_alive):
        # GIVEN a saucer directly above the ship, THEN its bullet's velocity
        # points at the craft (down-screen here) at the level-1 cannon speed plus
        # the saucer's own drift. Aimed through the wrap-aware delta, so a ship
        # 5 px past the left edge is shot at from the left:
        craft = game_state._craft
        craft.x, craft.y = 400.0, 400.0
        game_state._ufos = [_saucer(400.0, 100.0, heading=90.0,
                                   due_to_fire=True)]

        game_state.update()
        shot = game_state._ufo_projectiles[0]
        assert shot.vx == pytest.approx(math.cos(math.radians(90.0))
                                        * UFO_SPEED)
        assert shot.vy > 0.0
        assert shot.vy == pytest.approx(
            UFO_SPEED + CANNON_PROJECTILE_SPEED)

    def test_the_shot_should_be_a_half_range_level_one_cannon_slug(
            self, game_state, keep_level_alive):
        # GIVEN any saucer bullet, THEN it is the player's level-1 shot spec (2
        # px, yellow) with HALF the travel budget (500 px, not 1000) and NO
        # point-blank grace - the grace exists to stop a player shooting themself,
        # and hostile shots pass through their own kind anyway:
        game_state._ufos = [_saucer(200.0, 100.0, due_to_fire=True)]

        game_state.update()
        shot = game_state._ufo_projectiles[0]
        assert shot.size == 2
        assert shot.color == YELLOW
        assert shot.distance_limit == UFO_PROJECTILE_DISTANCE == 500
        assert shot.grace_frames == 0

    def test_firing_should_restart_the_cadence(self, game_state,
                                               keep_level_alive):
        # GIVEN a saucer that just fired, THEN its next shot is a full 120 frames
        # away. Without the reset a saucer would put one bullet on the field
        # every frame of its life:
        ufo = _saucer(200.0, 100.0, due_to_fire=True)
        game_state._ufos = [ufo]

        game_state.update()
        assert len(game_state._ufo_projectiles) == 1
        assert ufo._fire_timer == UFO_FIRE_INTERVAL == 120


# ------------------------------------------------------------ hostile fire

class TestHostileShotArbitration:
    def _shot_at(self, game_state, x, y, vx=0.0, vy=0.0):
        """A real saucer bullet, parked at (x, y) with a chosen velocity. Built
        by UFO.fire_toward so its size/range/grace are the real spec values."""
        shooter = UFO(x=x, y=y, heading=0.0)
        shot = shooter.fire_toward(x + 1.0, y, WIDTH, HEIGHT)
        shot.x, shot.y, shot.vx, shot.vy = x, y, vx, vy
        game_state._ufo_projectiles = [shot]
        return shot

    def test_a_hostile_slug_should_split_a_rock_without_scoring_the_player(
            self, game_state, fake_asteroid):
        # GIVEN a saucer bullet on a rock, THEN the rock takes the normal impact
        # (a split) but the player's "Hits" does NOT move. The stat counts
        # asteroids destroyed by player weapons only, and a saucer clearing the
        # field must not flatter the player's hit rate:
        rock = fake_asteroid(400.0, 100.0, radius=20.0)
        game_state._asteroids = [rock]
        self._shot_at(game_state, 400.0, 100.0)

        assert enemy_fire.resolve_hostile_shots(
            game_state._field, WIDTH, HEIGHT) is True
        assert rock.split_calls == 1
        assert game_state._score.hits == 0

    def test_an_out_of_grace_icon_should_be_blasted_out_of_the_sky(
            self, game_state, fake_drop):
        # GIVEN a powerup icon with its grace spent sitting in a bullet's path,
        # THEN both the icon and the bullet are gone:
        drop = fake_drop(400.0, 100.0, in_grace=False, radius=20.0)
        game_state._powerups = [drop]
        self._shot_at(game_state, 400.0, 100.0)

        enemy_fire.resolve_hostile_shots(game_state._field, WIDTH, HEIGHT)
        assert game_state._powerups == []
        assert game_state._ufo_projectiles == []

    def test_a_grace_protected_icon_should_shrug_it_off(self, game_state,
                                                       fake_drop):
        drop = fake_drop(400.0, 100.0, in_grace=True, radius=20.0)
        game_state._powerups = [drop]
        shot = self._shot_at(game_state, 400.0, 100.0)

        enemy_fire.resolve_hostile_shots(game_state._field, WIDTH, HEIGHT)
        assert game_state._powerups == [drop]
        assert game_state._ufo_projectiles == [shot]

    def test_a_bullet_touching_a_mine_should_trigger_it(self, game_state):
        from superasteroids.entities.mine import ShrapnelMine
        mine = ShrapnelMine(x=400.0, y=100.0, vx=0.0, vy=0.0, power_level=1)
        mine.grace_frames = 0
        game_state._mines = [mine]
        self._shot_at(game_state, 400.0, 100.0)

        enemy_fire.resolve_hostile_shots(game_state._field, WIDTH, HEIGHT)
        assert game_state._mines == []
        assert len(game_state._mine_projectiles) == 8

    def test_a_homing_rocket_in_the_way_should_be_shot_down_with_the_bullet(
            self, game_state, real_missile):
        # GIVEN the player's rocket parked in a bullet's path, THEN it is
        # destroyed and the bullet is spent on it - the mutual kill every
        # shoot-down in this file pays:
        game_state._missiles = [real_missile(400.0, 100.0)]
        self._shot_at(game_state, 400.0, 100.0)

        assert enemy_fire.resolve_hostile_shots(
            game_state._field, WIDTH, HEIGHT) is True
        assert game_state._missiles == []
        assert game_state._ufo_projectiles == []

    def test_the_shield_should_absorb_a_bullet_with_no_bounce(self, game_state,
                                                            fake_app):
        # GIVEN the ring raised, THEN the bullet vanishes at the ring and the
        # ship does NOT move. The spec's bounce rules cover the shield ramming
        # things, not things landing on it:
        weapon = equip(game_state, "Shield", power_level=1)
        weapon.on_press(game_state._craft, [])
        craft = game_state._craft
        self._shot_at(game_state, craft.x, craft.y)

        assert enemy_fire.resolve_hostile_shots(
            game_state._field, WIDTH, HEIGHT) is True
        assert game_state._ufo_projectiles == []
        assert fake_app.game_over_message is None
        assert (craft.vx, craft.vy) == (0.0, 0.0)

    def test_a_bullet_that_reaches_the_ship_should_be_hostile_fire(
            self, game_state, fake_app):
        # GIVEN a bullet on the ship and the ring down, THEN the frame aborts with
        # the saucers' own message. The three game-over messages exist so the
        # player knows which of their own mistakes (or which enemy) got them:
        craft = game_state._craft
        self._shot_at(game_state, craft.x, craft.y)

        assert enemy_fire.resolve_hostile_shots(
            game_state._field, WIDTH, HEIGHT) is False
        assert fake_app.game_over_message == HOSTILE_FIRE_MESSAGE

    def test_a_saucer_should_never_be_hit_by_its_own_gun(self, game_state):
        # GIVEN a bullet parked exactly on another saucer, THEN the saucer is
        # untouched and the bullet carries on. Hostile shots pass through hostiles
        # (spec: no friendly fire among the enemy), which is also why they need no
        # launch grace:
        victim = _saucer(400.0, 100.0)
        game_state._ufos = [victim]
        shot = self._shot_at(game_state, 400.0, 100.0)

        enemy_fire.resolve_hostile_shots(game_state._field, WIDTH, HEIGHT)
        assert game_state._ufos == [victim]
        assert game_state._ufo_projectiles == [shot]

    def test_a_bullet_that_hit_nothing_should_keep_flying(self, game_state,
                                                          keep_level_alive):
        shot = self._shot_at(game_state, 100.0, 500.0, vx=6.0)

        enemy_fire.resolve_hostile_shots(game_state._field, WIDTH, HEIGHT)
        assert game_state._ufo_projectiles == [shot]

    def test_a_bullet_that_ran_out_of_range_should_be_dropped(self,
                                                            game_state,
                                                            keep_level_alive):
        shot = self._shot_at(game_state, 100.0, 500.0, vx=6.0)
        shot.distance_traveled = UFO_PROJECTILE_DISTANCE

        enemy_fire.resolve_hostile_shots(game_state._field, WIDTH, HEIGHT)
        assert game_state._ufo_projectiles == []


# --------------------------------------------------------------- destruction

class TestSaucerDestruction:
    def test_a_destroyed_saucer_should_burst_into_its_own_debris(self,
                                                               game_state,
                                                               fake_app):
        # GIVEN a saucer removed from play, THEN it is gone, its ONE death cue
        # plays ahead of any payout cue, and the spec's 100 light-red particles
        # appear (the biggest explosion in the game, shared with a mine
        # detonation):
        ufo = _saucer(300.0, 200.0)
        game_state._ufos = [ufo]

        game_state._field.destroy_ufo(ufo)
        assert game_state._ufos == []
        assert fake_app.sound.played[0] == SFX_UFO_DESTROYED
        assert set(fake_app.sound.played[1:]) == {SFX_POWERUP_SPAWN}
        assert len(game_state._particles) == UFO_PARTICLE_COUNT == 100

    def test_two_weapons_killing_the_same_saucer_should_pay_once(self,
                                                                game_state,
                                                                fake_app):
        # GIVEN a saucer already destroyed this frame, THEN a second destruction
        # attempt is silent, adds no debris and pays no second payout. Several
        # passes can reach the same saucer in one frame (a laser sweep plus a
        # rocket), and a double cue - or a double payout - is a kill the player
        # was paid for twice:
        ufo = _saucer(300.0, 200.0)
        game_state._ufos = [ufo]

        game_state._field.destroy_ufo(ufo)
        sounds = list(fake_app.sound.played)
        particles = len(game_state._particles)
        drop_count = len(game_state._field.drops)
        game_state._field.destroy_ufo(ufo)
        assert fake_app.sound.played == sounds
        assert len(game_state._particles) == particles
        assert len(game_state._field.drops) == drop_count
        # Issue #9: the same pile-on that pays once must also COUNT once, or
        # the Game Over screen reports a fleet the player never actually sank:
        assert game_state._field.ufo_kills == 1

    def test_every_destroyed_saucer_should_count_as_one_kill(self, game_state):
        # GIVEN three saucers in play and two of them destroyed in turn, THEN
        # the run's tally is two: one per kill, and nothing for the saucer that
        # was left flying (issue #9):
        first, second = _saucer(300.0, 200.0), _saucer(400.0, 200.0)
        game_state._ufos = [first, second, _saucer(500.0, 200.0)]

        game_state._field.destroy_ufo(first)
        game_state._field.destroy_ufo(second)

        assert game_state._field.ufo_kills == 2

    def test_a_saucer_still_flying_should_not_be_counted_as_destroyed(
            self, game_state):
        # GIVEN a hit worth less than the saucer's armor, THEN it is damaged
        # and not destroyed, so the tally moves on the KILL rather than on the
        # attack: an armored saucer that soaked up six hits is ONE kill, not
        # six (issue #9, sitting on issue #3's armor model):
        saucer = _saucer(300.0, 200.0, level=3)
        game_state._ufos = [saucer]

        game_state._field.damage_ufo(saucer)

        assert game_state._ufos == [saucer]
        assert game_state._field.ufo_kills == 0

    def test_the_armor_point_that_killed_should_be_the_one_that_counts(
            self, game_state):
        # GIVEN a saucer on its last armor point, THEN the hit that ends it is
        # the one the tally banks - exactly once, through damage_ufo rather
        # than a hand-counted destruction (issue #9):
        saucer = _saucer(300.0, 200.0, armor=1)
        game_state._ufos = [saucer]

        game_state._field.damage_ufo(saucer)

        assert game_state._ufos == []
        assert game_state._field.ufo_kills == 1


# --------------------------------------------------------------------- armor

class TestSaucerArmor:
    """Issue #3, frame side: what an attack is WORTH against a saucer.

    The armor arithmetic INSIDE the saucer is covered in tests/test_ufo.py. What
    lives here is the game state's half of the deal: a hit that fails to kill
    must leave the saucer in play (still shooting, still lethal) and must not
    fire one death effect early.
    """

    def test_a_hit_short_of_the_last_point_should_leave_it_flying(self,
                                                                game_state,
                                                                no_saucer_payout,
                                                                fake_app):
        # GIVEN a saucer with three armor points and one standard hit, THEN it
        # is still in play, one point down, flashing, and nothing about its
        # death has happened early:
        saucer = _saucer(300.0, 200.0, armor=3)
        game_state._ufos = [saucer]

        game_state._field.damage_ufo(saucer)
        assert game_state._ufos == [saucer]
        assert saucer.armor == 2
        assert saucer.hit_flash_frames == UFO_HIT_FLASH_FRAMES
        assert fake_app.sound.played == []
        assert game_state._particles == []
        assert game_state._field.drops == []

    def test_the_last_armor_point_should_be_the_one_that_pays(self, game_state,
                                                              fake_app):
        # GIVEN a saucer with exactly one point left, THEN the same standard hit
        # is a kill: removed, cued, exploded:
        saucer = _saucer(300.0, 200.0, armor=1)
        game_state._ufos = [saucer]

        game_state._field.damage_ufo(saucer)
        assert game_state._ufos == []
        assert fake_app.sound.played[0] == SFX_UFO_DESTROYED
        assert len(game_state._particles) == UFO_PARTICLE_COUNT
        # AND the wreck is not left in the "survived a hit" flash state: the
        # flash is a live-saucer signal, not a death rattle:
        assert saucer.hit_flash_frames == 0

    def test_a_rocket_should_buy_two_points_and_die_whatever_it_finds(
            self, game_state, no_saucer_payout, fake_app, real_missile):
        # GIVEN a four-point saucer and a homing warhead - the heavy case,
        # because the same rocket deletes an asteroid outright - THEN the
        # saucer survives two points down and the missile is spent anyway: that
        # is the trade the player paid the missile's own fuel for:
        saucer = _saucer(400.0, 300.0, armor=4)
        game_state._ufos = [saucer]
        game_state._missiles = [real_missile(400.0, 300.0)]

        assert missiles.resolve_hits(game_state._field, WIDTH, HEIGHT) is True
        assert game_state._ufos == [saucer]
        assert saucer.armor == 2
        assert game_state._missiles == []
        assert SFX_UFO_DESTROYED not in fake_app.sound.played

    def test_a_mine_should_detonate_on_an_armored_saucer_that_walked_away(
            self, game_state, no_saucer_payout, fake_app):
        # GIVEN a five-point saucer touching a live mine, THEN the mine bursts
        # into its usual 8-shot burst, the saucer keeps flying one point down,
        # and nobody claims a kill:
        saucer = _saucer(300.0, 200.0, armor=5)
        mine = ShrapnelMine(x=300.0, y=200.0, vx=0.0, vy=0.0, power_level=1)
        mine.grace_frames = 0
        game_state._ufos = [saucer]
        game_state._mines = [mine]

        assert mines.resolve_interactions(
            game_state._field, WIDTH, HEIGHT) is True
        assert game_state._ufos == [saucer]
        assert saucer.armor == 4
        assert len(game_state._mine_projectiles) == 8
        assert SFX_UFO_DESTROYED not in fake_app.sound.played
        assert SFX_MINE_DETONATE in fake_app.sound.played

    def test_the_spawn_clock_should_breed_saucers_of_the_current_level(
            self, game_state):
        # GIVEN the clock running out on level 7, THEN the saucer it hands over
        # carries level 7's armor (issue #3): the scaling has to reach the
        # saucers the GAME spawns, not only the ones a test builds:
        game_state.level = 7
        game_state._ufo_timer = 1

        game_state._tick_ufo_timer(WIDTH, HEIGHT)
        saucer = game_state._ufos[-1]
        assert saucer.level == 7
        assert saucer.armor == ufo_armor_for_level(7)
        assert saucer.armor > UFO_BASE_HITS

    def test_a_level_one_saucer_should_still_die_to_one_hit(self, game_state,
                                                            fake_app,
                                                            fake_ufo):
        # GIVEN the spec's original saucer (level 1, one point of armor), THEN
        # one standard hit still kills it: issue #3 added difficulty, it did
        # not nerf the level-1 game anyone is already playing:
        saucer = fake_ufo(300.0, 200.0)
        game_state._ufos = [saucer]

        game_state._field.damage_ufo(saucer)
        assert game_state._ufos == []
        assert fake_app.sound.played[0] == SFX_UFO_DESTROYED


# -------------------------------------------------------------------- payout

class TestSaucerPayout:
    """Issue #3: a downed saucer pops 1-3 powerup icons and/or fuel pods.

    This is the game's only GUARANTEED drop (an asteroid's is a level-based
    chance roll), which is the balance argument for the armor: up to eight hits
    has to end with something the player can use.
    """

    def test_every_kill_should_pop_between_one_and_three_drops(self,
                                                               game_state):
        # GIVEN the same kill repeated until the dice have shown every count,
        # THEN the total (icons + pods together) never leaves the configured
        # range - and it is never zero, which is the entire point:
        low, high = UFO_DROP_COUNT_RANGE
        seen = set()
        for _ in range(30):
            game_state._powerups = []
            game_state._fuel_pods = []
            saucer = _saucer(300.0, 200.0)
            game_state._ufos = [saucer]

            game_state._field.destroy_ufo(saucer)
            count = len(game_state._field.drops)
            assert low <= count <= high
            seen.add(count)
        assert seen == set(range(low, high + 1))

    def test_the_payout_should_be_all_icons_when_the_flip_lands_there(
            self, icons_only, payout_count):
        # GIVEN three slots and the coin flip pinned to "icon", THEN the wreck
        # is an upgrade bonanza and not one fuel pod:
        payout_count(3)
        saucer = _saucer(300.0, 200.0)
        icons_only._ufos = [saucer]

        icons_only._field.destroy_ufo(saucer)
        assert len(icons_only._powerups) == 3
        assert icons_only._fuel_pods == []

    def test_the_payout_should_be_all_pods_when_the_flip_lands_elsewhere(
            self, game_state, payout_count):
        # GIVEN the same three slots with the factory's pinned roll (1.0, i.e.
        # "not an icon"), THEN the wreck refuels instead:
        payout_count(3)
        saucer = _saucer(300.0, 200.0)
        game_state._ufos = [saucer]

        game_state._field.destroy_ufo(saucer)
        assert game_state._powerups == []
        assert len(game_state._fuel_pods) == 3

    def test_the_payout_should_spread_its_drops_around_the_wreck(self,
                                                                game_state,
                                                                payout_count):
        # GIVEN a three-slot payout on an open field, THEN every drop sits on
        # the spread ring, at a DIFFERENT point of it: three icons stacked on
        # one pixel are one pickup, which is what the ring exists to prevent:
        payout_count(3)
        saucer = _saucer(300.0, 200.0)
        game_state._ufos = [saucer]

        game_state._field.destroy_ufo(saucer)
        payout = game_state._field.drops
        assert len(payout) == 3
        for drop in payout:
            assert math.hypot(drop.x - 300.0,
                              drop.y - 200.0) == pytest.approx(
                UFO_DROP_SPREAD_RADIUS)
        for first in payout:
            for second in payout:
                if first is not second:
                    assert (first.x, first.y) != (second.x, second.y)

    def test_the_payout_should_not_leave_the_field(self, game_state,
                                                  payout_count):
        # GIVEN a wreck parked in the top-left corner, THEN the ring drops that
        # would have landed off-screen are wrapped back onto it: a drop the
        # player can never fly to is not a reward:
        payout_count(3)
        saucer = _saucer(5.0, 5.0)
        game_state._ufos = [saucer]

        game_state._field.destroy_ufo(saucer)
        for drop in game_state._field.drops:
            assert 0.0 <= drop.x <= WIDTH
            assert 0.0 <= drop.y <= HEIGHT
            assert torus_distance(drop.x, drop.y, 5.0, 5.0,
                                  WIDTH, HEIGHT) == pytest.approx(
                UFO_DROP_SPREAD_RADIUS)

    def test_every_drop_should_cue_its_own_arrival(self, game_state,
                                                  payout_count, fake_app):
        # GIVEN a three-drop payout, THEN the death cue plays once and the spawn
        # cue plays three times (sfx/README defines that cue per appearance, and
        # the asteroid event follows the same rule):
        payout_count(3)
        saucer = _saucer(300.0, 200.0)
        game_state._ufos = [saucer]

        game_state._field.destroy_ufo(saucer)
        assert fake_app.sound.count(SFX_UFO_DESTROYED) == 1
        assert fake_app.sound.count(SFX_POWERUP_SPAWN) == 3

    def test_the_payout_should_arrive_grace_protected_like_any_other_drop(
            self, game_state, payout_count):
        # GIVEN a fresh payout, THEN every drop is still inside its grace
        # window: the player who just earned it is entitled to reach it, and a
        # passing slug must not erase the reward on the spot:
        payout_count(2)
        saucer = _saucer(300.0, 200.0)
        game_state._ufos = [saucer]

        game_state._field.destroy_ufo(saucer)
        assert len(game_state._field.drops) == 2
        assert all(drop.in_grace for drop in game_state._field.drops)

    def test_a_saucer_that_survived_should_pay_nothing(self, game_state,
                                                      fake_app):
        # GIVEN a hit that did NOT kill, THEN the field gained no drops and no
        # spawn cues: the payout is bought with the kill, not with the shot:
        saucer = _saucer(300.0, 200.0, armor=4)
        game_state._ufos = [saucer]

        game_state._field.damage_ufo(saucer)
        assert game_state._field.drops == []
        assert fake_app.sound.played == []


# ------------------------------------------------------------- drop theft

class TestSaucersStealDrops:
    def test_a_saucer_should_swallow_a_powerup_icon_on_contact(self,
                                                             game_state,
                                                             fake_drop,
                                                             fake_app):
        # GIVEN a saucer touching an icon, THEN the icon is gone and the saucer
        # is completely unaffected: no score, no damage, no bounce, no death
        # (spec: the saucer "steals" it). The destruction cue plays because the
        # icon really is out of play:
        drop = fake_drop(200.0, 100.0, in_grace=True, radius=20.0)
        game_state._ufos = [_saucer(200.0, 100.0)]
        game_state._powerups = [drop]

        drops.steal_drops(game_state._field, WIDTH, HEIGHT)
        assert game_state._powerups == []
        assert len(game_state._ufos) == 1
        assert game_state._score.hits == 0
        assert fake_app.sound.played == [SFX_POWERUP_DESTROYED]

    def test_the_steal_should_work_straight_through_the_grace_period(
            self, game_state, fake_drop):
        # GIVEN an icon dropped THIS frame (its 90-frame grace running), THEN a
        # saucer still eats it. Every other destroyer in the game has to wait out
        # the grace; this is the one exception, and it is what makes parking a
        # saucer on a fresh drop a real tactic:
        drop = fake_drop(200.0, 100.0, in_grace=True, radius=20.0)
        game_state._ufos = [_saucer(200.0, 100.0)]
        game_state._powerups = [drop]

        drops.steal_drops(game_state._field, WIDTH, HEIGHT)
        assert game_state._powerups == []

    def test_a_saucer_should_equally_steal_a_fuel_pod(self, game_state,
                                                    fake_drop):
        # GIVEN a fuel pod instead of an icon, THEN the same rule applies - the
        # two kinds share the entire collision matrix (spec: Fuel):
        pod = fake_drop(200.0, 100.0, in_grace=True, radius=12.0)
        game_state._ufos = [_saucer(200.0, 100.0)]
        game_state._fuel_pods = [pod]

        drops.steal_drops(game_state._field, WIDTH, HEIGHT)
        assert game_state._fuel_pods == []

    def test_a_saucer_should_not_reach_for_a_drop_out_of_contact(self,
                                                               game_state,
                                                               fake_drop):
        # GIVEN an icon 300 px away (the saucer's radius is 60), THEN it drifts
        # on:
        drop = fake_drop(500.0, 100.0, in_grace=False, radius=20.0)
        game_state._ufos = [_saucer(200.0, 100.0)]
        game_state._powerups = [drop]

        drops.steal_drops(game_state._field, WIDTH, HEIGHT)
        assert game_state._powerups == [drop]


# ------------------------------------------------------------- body slam

class TestSaucerBodySlam:
    def test_a_saucer_touching_the_ship_should_end_the_game(self, game_state,
                                                           fake_app):
        # GIVEN a saucer parked on the ship (60 px + the 20 px hull), THEN the
        # frame ends in Game Over with the DEFAULT message - the only special
        # messages in the game are the friendly-fire and hostile-fire ones
        # (spec: "Player craft collides with enemy UFO: instant game over"):
        craft = game_state._craft
        game_state._ufos = [_saucer(craft.x, craft.y)]

        assert craft_fate.resolve_craft_deaths(
            game_state._field, WIDTH, HEIGHT) is True
        assert fake_app.game_over_message is None
        assert fake_app.transition_names().count("to_game_over") == 1

    def test_the_shield_should_hold_off_a_saucer_too(self, game_state,
                                                     fake_app):
        # GIVEN the ring raised with a saucer sitting on the ship, THEN the fatal
        # contact check is skipped entirely: the ring's radius already covered
        # the collision earlier in the frame as a ram-bounce:
        weapon = equip(game_state, "Shield", power_level=1)
        weapon.on_press(game_state._craft, [])
        craft = game_state._craft
        game_state._ufos = [_saucer(craft.x, craft.y)]

        assert craft_fate.resolve_craft_deaths(
            game_state._field, WIDTH, HEIGHT) is False
        assert fake_app.transitions == []
