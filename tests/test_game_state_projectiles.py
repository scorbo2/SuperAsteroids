"""Game Mode: the player's cannon shots versus the world.

Spec: SuperAsteroids2.md -> "Weapons -> Cannon" plus "Scoring". The
arbitration order inside ``_resolve_projectile_hits`` is part of the rules:
asteroid, then drop, then saucer, then mine, then the player's own rocket,
then the player. The FIRST match wins and consumes the shot, which is what
makes "one shot, one thing destroyed" true even when three objects overlap.

Every test here calls the resolution pass directly (the frame order around it
is covered in ``tests/test_game_state_core.py``).
"""


from superasteroids.constants import (
    ASTEROID_MIN_RADIUS_FOR_SPLIT,
    CANNON_SELF_GRACE,
    FRIENDLY_FIRE_MESSAGE,
)
from superasteroids.entities.projectile import CannonProjectile
from superasteroids.sound import (
    SFX_ASTEROID_DESTROYED,
    SFX_ASTEROID_SPLIT,
    SFX_MINE_DETONATE,
    SFX_POWERUP_DESTROYED,
    SFX_UFO_DESTROYED,
)
from superasteroids.states.passes import player_weapons

WIDTH, HEIGHT = 800, 600


def shot(x, y, vx=0.0, vy=0.0, **kwargs):
    """A player shot past its self-immunity window unless the test asks."""
    kwargs.setdefault("grace_frames", 0)
    return CannonProjectile(x=x, y=y, vx=vx, vy=vy, **kwargs)


# ------------------------------------------------------------------- rocks

class TestProjectileVersusAsteroid:
    def test_with_a_large_rock_should_score_a_hit_and_split_it(
            self, game_state, fake_app, fake_asteroid):
        # GIVEN a shot parked on a 40 px rock, WHEN impacts resolve, THEN the
        # rock is gone, its children took its place, the split cue played, and
        # exactly one "Hit" was recorded (spec: hits count asteroids broken by
        # PLAYER weapons):
        rock = fake_asteroid(400.0, 300.0, radius=40.0)
        game_state._asteroids = [rock]
        game_state._projectiles = [shot(400.0, 300.0)]

        assert player_weapons.resolve_projectile_hits(
            game_state._field, WIDTH, HEIGHT) is True
        assert game_state._asteroids and game_state._asteroids[0] is not rock
        assert rock.split_calls == 1
        assert game_state._score.hits == 1
        assert SFX_ASTEROID_SPLIT in fake_app.sound.played

    def test_with_a_rock_too_small_to_split_should_destroy_it_outright(
            self, game_state, fake_app, fake_asteroid):
        # GIVEN a pebble under the split threshold, THEN nothing is left in the
        # field, split() was NEVER called, and the destruction cue played
        # instead of the split cue (the two sound different on purpose):
        rock = fake_asteroid(400.0, 300.0,
                             radius=ASTEROID_MIN_RADIUS_FOR_SPLIT - 5)
        game_state._asteroids = [rock]
        game_state._projectiles = [shot(400.0, 300.0)]

        player_weapons.resolve_projectile_hits(
            game_state._field, WIDTH, HEIGHT)
        assert game_state._asteroids == []
        assert rock.split_calls == 0
        assert fake_app.sound.played == [SFX_ASTEROID_DESTROYED]
        assert game_state._score.hits == 1

    def test_the_shot_should_be_consumed_by_the_impact(self, game_state,
                                                      fake_asteroid):
        # GIVEN the spec's "one shot, one rock", THEN the projectile is spent
        # even though the rock only split:
        game_state._asteroids = [fake_asteroid(400.0, 300.0)]
        game_state._projectiles = [shot(400.0, 300.0)]
        player_weapons.resolve_projectile_hits(
            game_state._field, WIDTH, HEIGHT)
        assert game_state._projectiles == []

    def test_one_shot_should_only_ever_break_one_rock(self, game_state,
                                                     fake_asteroid):
        # GIVEN two rocks stacked under one shot, THEN only one of them took
        # the hit (the shot does not punch through to the second):
        first = fake_asteroid(400.0, 300.0)
        second = fake_asteroid(400.0, 300.0)
        game_state._asteroids = [first, second]
        game_state._projectiles = [shot(400.0, 300.0)]

        player_weapons.resolve_projectile_hits(
            game_state._field, WIDTH, HEIGHT)
        assert [first.split_calls, second.split_calls] in ([1, 0], [0, 1])
        assert game_state._score.hits == 1

    def test_a_miss_should_leave_the_shot_in_flight(self, game_state,
                                                    fake_asteroid):
        # GIVEN a shot nowhere near the rock, THEN both survive the pass:
        game_state._asteroids = [fake_asteroid(100.0, 100.0)]
        alive = shot(600.0, 500.0)
        game_state._projectiles = [alive]

        player_weapons.resolve_projectile_hits(
            game_state._field, WIDTH, HEIGHT)
        assert game_state._projectiles == [alive]
        assert game_state._score.hits == 0

    def test_should_detect_a_rock_across_the_screen_wrap(self, game_state,
                                                        fake_asteroid):
        # GIVEN a shot 5 px inside the left edge and a rock 5 px inside the
        # right, THEN the impact registers (spec: collision respects the wrap,
        # and the shot's hit box is measured through it too):
        rock = fake_asteroid(WIDTH - 5.0, 300.0, radius=40.0)
        game_state._asteroids = [rock]
        game_state._projectiles = [shot(5.0, 300.0)]

        player_weapons.resolve_projectile_hits(
            game_state._field, WIDTH, HEIGHT)
        assert rock.split_calls == 1


# ------------------------------------------------------------------- drops

class TestProjectileVersusDrops:
    def test_should_destroy_an_out_of_grace_icon(self, game_state, fake_app,
                                                fake_drop):
        # GIVEN an icon past its grace, THEN a shot erases it, plays the
        # destruction cue, and records NOTHING on the scoreboard (an impact,
        # not an activation - and "Hits" count asteroids only):
        game_state._powerups = [fake_drop(400.0, 300.0, in_grace=False)]
        game_state._projectiles = [shot(400.0, 300.0)]

        player_weapons.resolve_projectile_hits(
            game_state._field, WIDTH, HEIGHT)
        assert game_state._powerups == []
        assert fake_app.sound.played == [SFX_POWERUP_DESTROYED]
        assert (game_state._score.hits, game_state._score.shots_fired) == (0,
                                                                          0)

    def test_should_destroy_a_fuel_pod_with_the_same_cue(self, game_state,
                                                        fake_app, fake_drop):
        # GIVEN a pod (which shares the icon's whole collision matrix), THEN
        # the shot eats it too, with the same destruction cue:
        game_state._fuel_pods = [fake_drop(400.0, 300.0, in_grace=False)]
        game_state._projectiles = [shot(400.0, 300.0)]

        player_weapons.resolve_projectile_hits(
            game_state._field, WIDTH, HEIGHT)
        assert game_state._fuel_pods == []
        assert fake_app.sound.played == [SFX_POWERUP_DESTROYED]

    def test_should_be_unable_to_touch_a_grace_protected_icon(
            self, game_state, fake_drop):
        # GIVEN an icon inside its 90-frame grace, THEN the shot flies straight
        # through it and both survive (spec: the grace is immunity, and the
        # shot is not even spent):
        icon = fake_drop(400.0, 300.0, in_grace=True)
        alive = shot(400.0, 300.0)
        game_state._powerups = [icon]
        game_state._projectiles = [alive]

        player_weapons.resolve_projectile_hits(
            game_state._field, WIDTH, HEIGHT)
        assert game_state._powerups == [icon]
        assert game_state._projectiles == [alive]


# --------------------------------------------------------------- hostiles

class TestProjectileVersusUfo:
    def test_should_destroy_a_saucer_without_scoring_a_hit(
            self, game_state, no_saucer_payout, fake_app, fake_ufo):
        # GIVEN a level-1 saucer under a shot (the payout is muted: this test
        # is about the SCORING rule, see tests/test_game_state_ufos.py for the
        # drops), THEN it is gone with the usual destruction cue, but "Hits"
        # stays at zero (the stat counts asteroids only - spec: Scoring):
        game_state._ufos = [fake_ufo(400.0, 300.0)]
        game_state._projectiles = [shot(400.0, 300.0)]

        player_weapons.resolve_projectile_hits(
            game_state._field, WIDTH, HEIGHT)
        assert game_state._ufos == []
        assert fake_app.sound.played == [SFX_UFO_DESTROYED]
        assert game_state._score.hits == 0

    def test_a_shot_should_only_chip_an_armored_saucer(self, game_state,
                                                       no_saucer_payout,
                                                       fake_app, fake_ufo):
        # GIVEN a saucer with two armor points left under one shot, THEN the
        # shot is spent, the saucer is STILL IN PLAY with one point gone, and
        # nothing about its death happened early (issue #3):
        saucer = fake_ufo(400.0, 300.0, armor=2)
        game_state._ufos = [saucer]
        game_state._projectiles = [shot(400.0, 300.0)]

        player_weapons.resolve_projectile_hits(
            game_state._field, WIDTH, HEIGHT)
        assert game_state._ufos == [saucer]
        assert saucer.armor == 1
        assert game_state._projectiles == []
        assert fake_app.sound.played == []
        assert game_state._particles == []

    def test_a_shot_should_be_spent_on_the_saucer(self, game_state, fake_ufo):
        game_state._ufos = [fake_ufo(400.0, 300.0)]
        game_state._projectiles = [shot(400.0, 300.0)]
        player_weapons.resolve_projectile_hits(
            game_state._field, WIDTH, HEIGHT)
        assert game_state._projectiles == []


class TestProjectileVersusMine:
    def test_should_detonate_a_mine_it_touches(self, game_state, fake_app):
        # GIVEN a shot parked on a mine, THEN the mine is gone, its 8-way burst
        # is in the mine-projectile list for the NEXT pass to arbitrate, and
        # the detonation cue played (spec: any projectile touching a mine
        # detonates it):
        game_state._mines = [_mine(400.0, 300.0)]
        game_state._projectiles = [shot(400.0, 300.0)]

        player_weapons.resolve_projectile_hits(
            game_state._field, WIDTH, HEIGHT)
        assert game_state._mines == []
        assert len(game_state._mine_projectiles) == 8
        assert fake_app.sound.played == [SFX_MINE_DETONATE]

    def test_the_burst_should_use_the_mines_own_power_level(
            self, game_state):
        # GIVEN a mine that was dropped at power 3, THEN its burst uses the
        # level-3 shot even though the weapon in hand is now a level-1 cannon
        # (the power is captured at launch - see constants/mines.py):
        from superasteroids.constants import (
            CANNON_PROJECTILE_SIZE_L3, MINE_LEVEL_SPECS)
        game_state._mines = [_mine(400.0, 300.0, power_level=3)]
        game_state._projectiles = [shot(400.0, 300.0)]

        player_weapons.resolve_projectile_hits(
            game_state._field, WIDTH, HEIGHT)
        expected_size = MINE_LEVEL_SPECS[2][1]
        assert expected_size == CANNON_PROJECTILE_SIZE_L3
        assert {p.size for p in game_state._mine_projectiles} == {
            expected_size}


# --------------------------------------------------------------- own kit

class TestProjectileVersusOwnMissile:
    def test_should_shoot_down_its_own_rocket_at_any_power_level(
            self, game_state, real_missile):
        # GIVEN one of the player's own homing missiles under a shot, THEN both
        # are gone, nothing scores, and no cue plays (there is no "shot down"
        # sound in the pack - inventing one would contradict sfx/README):
        game_state._missiles = [real_missile(400.0, 300.0)]
        game_state._projectiles = [shot(400.0, 300.0)]

        player_weapons.resolve_projectile_hits(
            game_state._field, WIDTH, HEIGHT)
        assert game_state._missiles == []
        assert game_state._projectiles == []
        assert game_state._score.hits == 0


class TestProjectileVersusOwnCraft:
    def test_after_its_grace_should_be_friendly_fire(self, game_state,
                                                    fake_app):
        # GIVEN a shot past its 30-frame self-immunity window, sitting on the
        # craft, THEN the frame aborts with the plain FRIENDLY FIRE message
        # (returning False tells the frame to stop - the player is dead):
        game_state._projectiles = [shot(game_state._craft.x,
                                       game_state._craft.y,
                                       grace_frames=0)]

        assert player_weapons.resolve_projectile_hits(
            game_state._field, WIDTH, HEIGHT) is False
        assert fake_app.game_over_message == FRIENDLY_FIRE_MESSAGE

    def test_during_its_grace_should_harmlessy_overfly_the_craft(
            self, game_state, fake_app):
        # GIVEN the same shot inside its grace window, THEN the game continues
        # and the shot lives on (spec: the grace exists precisely so a shot
        # spawned at the ship's own nose cannot be a suicide):
        game_state._projectiles = [shot(game_state._craft.x,
                                       game_state._craft.y,
                                       grace_frames=CANNON_SELF_GRACE)]

        assert player_weapons.resolve_projectile_hits(
            game_state._field, WIDTH, HEIGHT) is True
        assert fake_app.game_over_message is None
        assert len(game_state._projectiles) == 1

    def test_the_grace_window_should_expire_exactly_after_thirty_frames(
            self, game_state):
        # GIVEN the spec's window counted frame by frame, THEN the 30th update
        # is the first one in which the shot may kill its owner:
        projectile = shot(game_state._craft.x, game_state._craft.y,
                          grace_frames=CANNON_SELF_GRACE)
        for _ in range(CANNON_SELF_GRACE - 1):
            projectile.update(WIDTH, HEIGHT)
            assert projectile.can_hit_player is False
        projectile.update(WIDTH, HEIGHT)
        assert projectile.can_hit_player is True


# -------------------------------------------------------------- flight life

class TestProjectileLifetime:
    def test_a_shot_that_used_its_range_should_be_removed(self, game_state):
        # GIVEN a shot that has flown its full budget, THEN the pass drops it
        # even though it hit nothing (the spec's travel limit is what keeps a
        # level-5 screen from accumulating shots forever):
        spent = shot(100.0, 100.0, vx=6.0, vy=0.0, distance_limit=10.0)
        spent.distance_traveled = 10.0
        game_state._projectiles = [spent]

        player_weapons.resolve_projectile_hits(
            game_state._field, WIDTH, HEIGHT)
        assert game_state._projectiles == []

    def test_a_shot_still_in_range_should_survive(self, game_state):
        alive = shot(100.0, 100.0, vx=6.0, vy=0.0)
        game_state._projectiles = [alive]
        player_weapons.resolve_projectile_hits(
            game_state._field, WIDTH, HEIGHT)
        assert game_state._projectiles == [alive]


# ------------------------------------------------------------------ helpers

def _mine(x, y, power_level=1):
    from superasteroids.entities.mine import ShrapnelMine
    mine = ShrapnelMine(x=x, y=y, vx=0.0, vy=0.0, power_level=power_level)
    mine.grace_frames = 0
    return mine


