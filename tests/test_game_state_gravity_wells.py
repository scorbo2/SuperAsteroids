"""Game Mode: gravity wells - the pull, the crush core, and the collapse.

Spec: SuperAsteroids2.md -> "Weapons -> Gravity Wells" (the constants module is
the detailed source). Two rules in here are load-bearing and easy to undo by
accident:

  * the field BENDS and only the CORE KILLS - so the pull is velocity-only and
    the lethal radius is the tiny core, never the visible field;
  * the craft feels exactly ONE well at a time (the nearest), while everything
    else in the world stacks every field it is inside. That asymmetry is the
    difference between a tool and a punishment.

Both passes are `states/passes/gravity_wells.py` functions, driven here as
`gravity_wells.apply_pull(state._field, ...)` / `.resolve_contacts(...)`.
"""

import math

import pytest

from superasteroids.constants import (
    GRAVITY_WELL_FRIENDLY_FIRE_MESSAGE,
    GRAVITY_WELL_MAX_PULLED_SPEED,
    PLAYER_MAX_SPEED,
    UFO_MAX_PUSH_SPEED,
)
from superasteroids.sound import (
    SFX_ASTEROID_DESTROYED,
    SFX_GRAVITY_WELL_COLLAPSED,
    SFX_UFO_DESTROYED,
)
from superasteroids.entities.gravity_well import GravityWell
from superasteroids.states.passes import gravity_wells
from superasteroids.entities.mine import ShrapnelMine
from superasteroids.weapons import make_weapon
from weapon_setup import equip

WIDTH, HEIGHT = 800, 600
CRAFT = (400.0, 300.0)  # where GameState parks the ship


def _well(x=100.0, y=100.0, power_level=1, frames=None):
    well = GravityWell(x=x, y=y, power_level=power_level)
    if frames is not None:
        well.frames_remaining = frames
    return well


def _mine(x=100.0, y=100.0):
    mine = ShrapnelMine(x=x, y=y, vx=0.0, vy=0.0, power_level=1)
    mine.grace_frames = 0
    return mine


# ------------------------------------------------------------- the pull pass

class TestFieldBendsTheWorld:
    def test_a_rock_inside_the_field_should_gain_velocity_toward_the_core(
            self, game_state, fake_asteroid):
        # GIVEN a stationary rock 60 px to the right of a level-1 core, THEN one
        # pull pass nudges it by the table's 0.08 px/frame^2 straight at the
        # core. The pull is velocity-only: the rock's position is untouched this
        # frame, which is what makes the fall read as a curve:
        well = _well(100.0, 100.0)
        rock = fake_asteroid(160.0, 100.0, radius=20.0)
        game_state._wells = [well]
        game_state._asteroids = [rock]

        gravity_wells.apply_pull(game_state._field, WIDTH, HEIGHT)
        assert (rock.vx, rock.vy) == pytest.approx((-0.08, 0.0))
        assert (rock.x, rock.y) == (160.0, 100.0)

    def test_a_rock_outside_the_field_should_be_left_alone(self, game_state,
                                                          fake_asteroid):
        # GIVEN a rock just past the 120 px rim, THEN no velocity at all. The
        # field is invisible, so an out-of-range pull would read as random
        # drift:
        rock = fake_asteroid(100.0 + 120.0 + 20.0 + 1.0, 100.0, radius=20.0)
        game_state._wells = [_well()]
        game_state._asteroids = [rock]

        gravity_wells.apply_pull(game_state._field, WIDTH, HEIGHT)
        assert (rock.vx, rock.vy) == (0.0, 0.0)

    def test_the_pull_should_reach_through_the_screen_wrap(self, game_state,
                                                          fake_asteroid):
        # GIVEN a well 10 px inside the left edge and a rock 10 px inside the
        # right, THEN the rock is pulled LEFT, through the seam:
        well = _well(10.0, 100.0)
        rock = fake_asteroid(WIDTH - 10.0, 100.0, radius=20.0)
        game_state._wells = [well]
        game_state._asteroids = [rock]

        gravity_wells.apply_pull(game_state._field, WIDTH, HEIGHT)
        # The core at x=10 is 20 px to the RIGHT of the rock once the seam is
        # folded, so the rock is pulled to the right, out through the edge.
        assert rock.vx == pytest.approx(0.08)

    def test_a_pulled_rock_should_never_exceed_escape_velocity(self, game_state,
                                                        fake_asteroid):
        # GIVEN a rock left in the field for a thousand frames, THEN its speed
        # is capped at the pulled-hazard ceiling. Without a cap a well parked on
        # the field turns one rock into a railgun slug:
        rock = fake_asteroid(160.0, 100.0, radius=20.0)
        game_state._wells = [_well()]
        game_state._asteroids = [rock]

        for _ in range(1000):
            gravity_wells.apply_pull(game_state._field, WIDTH, HEIGHT)
        assert math.hypot(rock.vx, rock.vy) == pytest.approx(
            GRAVITY_WELL_MAX_PULLED_SPEED, rel=1e-3)

    def test_every_field_should_stack_on_a_rock(self, game_state,
                                                fake_asteroid):
        # GIVEN three overlapping wells, THEN the rock feels all three (0.24 px
        # per frame). The stacking is deliberate - it is a large part of why the
        # uncapped high levels are the overpowered ones:
        rock = fake_asteroid(160.0, 100.0, radius=20.0)
        game_state._wells = [_well(100.0, 100.0), _well(90.0, 110.0),
                             _well(110.0, 90.0)]
        game_state._asteroids = [rock]

        gravity_wells.apply_pull(game_state._field, WIDTH, HEIGHT)
        # 0.24 nominal; a hair less because the three cores are not collinear
        # with the rock, so the three unit vectors do not point identical ways.
        assert math.hypot(rock.vx, rock.vy) == pytest.approx(0.24, rel=0.02)

    @pytest.mark.parametrize("list_name", ["_projectiles", "_ufo_projectiles",
                                           "_mine_projectiles", "_powerups",
                                           "_fuel_pods"])
    def test_projectiles_and_drops_should_be_exempt(self, game_state,
                                                   list_name):
        # GIVEN the two deliberately exempt groups, THEN a well cannot bend a
        # shot or fling an icon. Bending a projectile would falsify the
        # cumulative travel distance the spec counts, and a powerup thrown
        # around by a singularity turns collection into luck:
        from fakes import FakeDrop
        from superasteroids.entities.projectile import CannonProjectile
        if "projectile" in list_name:
            items = [CannonProjectile(x=160.0, y=100.0, vx=0.0, vy=0.0,
                                      grace_frames=0)]
        else:
            items = [FakeDrop(160.0, 100.0, radius=20.0)]
        setattr(game_state, list_name, items)
        game_state._wells = [_well(100.0, 100.0)]

        gravity_wells.apply_pull(game_state._field, WIDTH, HEIGHT)
        assert getattr(game_state, list_name) == items, "nothing was eaten"
        if "projectile" in list_name:
            assert (items[0].vx, items[0].vy) == (0.0, 0.0)

    def test_a_saucer_should_be_pushed_rather_than_accelerated(self, game_state,
                                                             fake_ufo):
        # GIVEN a saucer inside the field, THEN the well's pull lands on the
        # UFO's external-push channel rather than its velocity. A saucer flies
        # at the spec's constant 2 px/frame, and overwriting that would break
        # its own flight law (and the player's read of where it is going):
        # The saucer's own drift is 2 px/frame to the left; the well's pull is
        # 0.08 to the left as well, and it must land on the PUSH channel so the
        # drift underneath it survives:
        ufo = fake_ufo(160.0, 100.0, vx=-2.0, vy=0.0)
        game_state._ufos = [ufo]
        game_state._wells = [_well(100.0, 100.0)]

        gravity_wells.apply_pull(game_state._field, WIDTH, HEIGHT)
        assert (ufo._push_vx, ufo._push_vy) == pytest.approx((-0.08, 0.0))
        assert (ufo.vx, ufo.vy) == pytest.approx((-2.08, 0.0))

    def test_a_homing_rocket_should_feel_the_field_and_clamp_at_ship_speed(
            self, game_state, real_missile):
        # GIVEN a rocket parked in the field, THEN it is pulled (spec: "homing
        # missiles are not immune to gravity well pull") and the clamp is the
        # CRAFT's top speed, not the pulled-hazard ceiling, because a rocket's
        # flight law is the ship's:
        missile = real_missile(160.0, 100.0)
        game_state._missiles = [missile]
        game_state._wells = [_well(100.0, 100.0)]

        for _ in range(2000):
            gravity_wells.apply_pull(game_state._field, WIDTH, HEIGHT)
        assert math.hypot(missile.vx, missile.vy) == pytest.approx(
            PLAYER_MAX_SPEED, rel=1e-3)

    def test_the_craft_should_feel_the_nearest_well_only(self, game_state):
        # GIVEN two overlapping fields on the ship, THEN it accelerates by ONE
        # well's craft-scaled pull. Fields genuinely stack for everything else;
        # on the player they would compound past what the thrusters can answer:
        craft = game_state._craft
        craft.x, craft.y = 200.0, 100.0
        game_state._wells = [_well(100.0, 100.0), _well(210.0, 100.0)]

        gravity_wells.apply_pull(game_state._field, WIDTH, HEIGHT)
        # The well at x=210 is the NEAR one, so the ship is tugged to the RIGHT
        # at the level-1 craft floor of 0.06 - not 0.12 for both fields:
        assert craft.vx == pytest.approx(0.06)
        assert craft.vy == pytest.approx(0.0)

    def test_a_level_five_well_should_let_its_caster_alone(self, game_state):
        # GIVEN the caster holding a level-5 wells weapon, THEN the same field
        # does not tug them at all (the weapon's level-5 perk, keyed on the
        # CURRENT weapon exactly like the mine weapon's shrapnel immunity):
        equip(game_state, "Gravity wells", power_level=5)
        game_state._craft.x, game_state._craft.y = 200.0, 100.0
        game_state._wells = [_well(100.0, 100.0)]

        gravity_wells.apply_pull(game_state._field, WIDTH, HEIGHT)
        assert (game_state._craft.vx, game_state._craft.vy) == (0.0, 0.0)

    def test_switching_weapons_should_hand_the_old_well_its_teeth_back(
            self, game_state):
        # GIVEN the same level-1 field and the caster holding some other weapon,
        # THEN the immunity is gone and the pull returns. A perk you keep after
        # switching would be invisible to test but for this:
        equip(game_state, "Cannon", power_level=5)
        game_state._craft.x, game_state._craft.y = 200.0, 100.0
        game_state._wells = [_well(100.0, 100.0)]

        gravity_wells.apply_pull(game_state._field, WIDTH, HEIGHT)
        assert game_state._craft.vx == pytest.approx(-0.06)

    def test_the_field_should_puff_infall_specks_on_its_own_cadence(
            self, game_state):
        # GIVEN a freshly deployed well, THEN the pull pass seeds the cosmetic
        # infall stream on the well's own interval and not on every frame. The
        # field is invisible by design; without these specks the weapon just
        # looks like random drift:
        from superasteroids.constants import GRAVITY_WELL_INFALL_PARTICLES
        well = _well(100.0, 100.0)
        game_state._wells = [well]

        gravity_wells.apply_pull(game_state._field, WIDTH, HEIGHT)
        first = len(game_state._particles)
        assert first >= GRAVITY_WELL_INFALL_PARTICLES
        # The cadence belongs to the well's own age counter, which the frame
        # order advances in the movement pass - NOT in the pull pass. So two
        # pulls on an un-aged well both puff, and the frame that ages it off the
        # interval does not:
        well.update(WIDTH, HEIGHT)
        assert well.infall_due is False
        gravity_wells.apply_pull(game_state._field, WIDTH, HEIGHT)
        assert len(game_state._particles) == first, "off the cadence, no puff"


# ------------------------------------------------------------- the crush core

class TestCrushCore:
    def test_the_craft_touching_the_core_should_be_friendly_fire(
            self, game_state, fake_app):
        # GIVEN the ship on a level-1 core (14 px + the 20 px ship circle = 34
        # px), THEN the frame aborts with the well's OWN game-over message:
        craft = game_state._craft
        game_state._wells = [_well(craft.x, craft.y + 30.0)]

        assert gravity_wells.resolve_contacts(
            game_state._field, WIDTH, HEIGHT) is False
        assert fake_app.game_over_message == GRAVITY_WELL_FRIENDLY_FIRE_MESSAGE

    def test_the_field_radius_should_never_kill_on_its_own(self, game_state,
                                                           fake_app):
        # GIVEN the ship inside the 120 px field but a hundred px clear of the
        # core, THEN it is bent, not buried. This is the whole balance of the
        # weapon and one constant away from being a massacre:
        craft = game_state._craft
        craft.x, craft.y = 300.0, 100.0
        game_state._wells = [_well(100.0, 100.0)]

        assert gravity_wells.resolve_contacts(
            game_state._field, WIDTH, HEIGHT) is True
        assert fake_app.game_over_message is None

    def test_the_shield_should_hold_against_the_core_and_bounce(self,
                                                              game_state,
                                                              fake_app):
        # GIVEN the ring raised on the core, THEN the craft survives and is
        # thrown away from the singularity using the CORE radius in place of a
        # rock's (spec: nothing penetrates the ring):
        weapon = equip(game_state, "Shield", power_level=1)
        weapon.on_press(game_state._craft, [])
        craft = game_state._craft
        game_state._wells = [_well(craft.x, craft.y + 30.0)]

        assert gravity_wells.resolve_contacts(
            game_state._field, WIDTH, HEIGHT) is True
        assert fake_app.game_over_message is None
        assert craft.vy < 0.0  # shoved up, away from the well underneath
        assert math.hypot(craft.vx, craft.vy) == pytest.approx(
            _well().core_radius / weapon.bounce_divisor)

    def test_a_level_five_caster_should_stand_on_their_own_core(self,
                                                               game_state,
                                                               fake_app):
        # GIVEN the level-5 perk, THEN even the crush core is harmless to the
        # caster. Pinning the perk's full scope: it is not just the tug:
        equip(game_state, "Gravity wells", power_level=5)
        craft = game_state._craft
        game_state._wells = [_well(craft.x, craft.y)]

        assert gravity_wells.resolve_contacts(
            game_state._field, WIDTH, HEIGHT) is True
        assert fake_app.game_over_message is None

    def test_a_rock_that_reaches_the_core_should_be_eaten_whole(
            self, game_state, fake_asteroid, fake_app):
        # GIVEN a level-1 rock on the core, THEN it is destroyed OUTRIGHT - no
        # split, and scored. Splitting inside the field would just feed the core
        # a dozen more rocks a frame later:
        rock = fake_asteroid(100.0, 100.0, radius=20.0)
        game_state._wells = [_well()]
        game_state._asteroids = [rock]

        gravity_wells.resolve_contacts(game_state._field, WIDTH, HEIGHT)
        assert game_state._asteroids == []
        assert rock.split_calls == 0
        assert game_state._score.hits == 1
        assert SFX_ASTEROID_DESTROYED in fake_app.sound.played

    def test_a_saucer_that_reaches_the_core_should_die(self, game_state,
                                                      fake_ufo, fake_app):
        # GIVEN a saucer that reached the event horizon, THEN it is gone, the
        # core's cue played - and the run counts it as a destroyed saucer: the
        # crush is not "damage", but a PLAYER weapon did the killing,
        # which is the only test issue #9's kill tally applies (this is the one
        # destruction path that calls destroy_ufo directly, so it counts by
        # passing through the same verb as every beam and rocket):
        game_state._wells = [_well()]
        game_state._ufos = [fake_ufo(100.0, 100.0)]

        gravity_wells.resolve_contacts(game_state._field, WIDTH, HEIGHT)
        assert game_state._ufos == []
        assert SFX_UFO_DESTROYED in fake_app.sound.played
        assert game_state._field.ufo_kills == 1

    def test_a_mine_on_the_core_should_detonate(self, game_state):
        # GIVEN a mine sitting on the core, THEN the well is a chain-reaction
        # trigger: the mine bursts and its shrapnel joins the list the next pass
        # arbitrates (the burst does not get to hit things in this frame):
        game_state._wells = [_well()]
        game_state._mines = [_mine()]

        gravity_wells.resolve_contacts(game_state._field, WIDTH, HEIGHT)
        assert game_state._mines == []
        assert len(game_state._mine_projectiles) == 8

    def test_the_event_horizon_should_swallow_a_homing_rocket(
            self, game_state, real_missile):
        # GIVEN the player's own rocket flying into the core, THEN it is shot
        # down and the well is untouched - the one shoot-down in the game the
        # player cannot argue with, since they cannot shoot the well back:
        well = _well()
        game_state._wells = [well]
        game_state._missiles = [real_missile(100.0, 100.0)]

        gravity_wells.resolve_contacts(game_state._field, WIDTH, HEIGHT)
        assert game_state._missiles == []
        assert game_state._wells == [well]
        assert well.frames_remaining > 0

    def test_a_powerup_riding_the_field_should_be_uneaten(self, game_state,
                                                         fake_drop):
        # GIVEN an icon parked exactly on the core, THEN it survives: drops are
        # exempt from the pull AND the core (otherwise a well would quietly
        # delete the game's only weapon supply):
        drop = fake_drop(100.0, 100.0, in_grace=False, radius=20.0)
        game_state._wells = [_well()]
        game_state._powerups = [drop]

        gravity_wells.resolve_contacts(game_state._field, WIDTH, HEIGHT)
        assert game_state._powerups == [drop]


# ----------------------------------------------------------------- collapse

class TestCollapse:
    def test_an_expired_well_should_collapse_once_with_noise(self, game_state,
                                                            fake_app):
        # GIVEN a well with its lifetime spent, THEN the pass removes it, makes
        # its one collapse cue, and seeds the burst. A well must never collapse
        # (or make noise) twice in a frame:
        game_state._wells = [_well(frames=0)]

        assert gravity_wells.resolve_contacts(
            game_state._field, WIDTH, HEIGHT) is True
        assert game_state._wells == []
        assert fake_app.sound.played.count(SFX_GRAVITY_WELL_COLLAPSED) == 1
        assert game_state._particles

    def test_a_well_with_lifetime_left_should_stay_open(self, game_state,
                                                       fake_app):
        game_state._wells = [_well(frames=1)]

        gravity_wells.resolve_contacts(game_state._field, WIDTH, HEIGHT)
        assert len(game_state._wells) == 1
        assert fake_app.sound.played == []

    def test_the_collapse_should_evict_everything_outward(self, game_state,
                                                         fake_asteroid):
        # GIVEN a rock 60 px from the core when the well dies, THEN it is shoved
        # straight away from the core. Always outward, so a collapse can never
        # be the thing that kills you - it is the signal that the field let go:
        rock = fake_asteroid(160.0, 100.0, radius=20.0)
        game_state._wells = [_well(frames=0)]
        game_state._asteroids = [rock]

        gravity_wells.resolve_contacts(game_state._field, WIDTH, HEIGHT)
        assert rock.vx > 0.0
        assert rock.vy == pytest.approx(0.0)

    def test_the_eviction_kick_should_fade_out_at_the_rim(self, game_state,
                                                         fake_asteroid):
        # GIVEN two rocks, one near the core and one at the field edge, THEN the
        # distant one gets essentially nothing. Escaping a field is meant to be
        # free, and this is also why the kick can never fling a rock out of the
        # play area from a distance:
        # Both rocks must be OUTSIDE the crush core's reach or the contact pass
        # eats them before the eviction kick ever gets a turn.
        near = fake_asteroid(150.0, 100.0, radius=5.0)
        far = fake_asteroid(215.0, 100.0, radius=5.0)
        game_state._wells = [_well(frames=0)]
        game_state._asteroids = [near, far]

        gravity_wells.resolve_contacts(game_state._field, WIDTH, HEIGHT)
        # Linear falloff to nothing at the rim: 50 px out is 58% of the kick,
        # 115 px out is 4% (constants: the eviction "fades to nothing at the
        # field edge, so escaping the field is always free").
        assert math.hypot(near.vx, near.vy) == pytest.approx(
            2.0 * (1.0 - 50.0 / 120.0), abs=0.01)
        assert math.hypot(far.vx, far.vy) == pytest.approx(
            2.0 * (1.0 - 115.0 / 120.0), abs=0.01)

    def test_a_saucer_should_be_pushed_out_by_the_collapse(self, game_state,
                                                           fake_ufo):
        # GIVEN a saucer caught in a dying field, THEN the kick lands on its
        # push channel (capped by the UFO itself), never on its heading:
        # Far enough out that the crush core does not eat the saucer before the
        # collapse gets a chance to evict it.
        ufo = fake_ufo(200.0, 100.0)
        game_state._wells = [_well(frames=0)]
        game_state._ufos = [ufo]

        gravity_wells.resolve_contacts(game_state._field, WIDTH, HEIGHT)
        assert ufo._push_vx > 0.0
        assert math.hypot(ufo._push_vx, ufo._push_vy) <= UFO_MAX_PUSH_SPEED

    def test_the_collapse_should_shove_the_craft_even_for_its_owner(
            self, game_state):
        # GIVEN the level-5 caster standing inside their own dying field, THEN
        # the eviction kick still moves them. The immunity covers the pull and
        # the crush, not the free shove out - and the kick is always outward, so
        # it can only ever help:
        equip(game_state, "Gravity wells", power_level=5)
        game_state._craft.x, game_state._craft.y = 160.0, 100.0
        game_state._wells = [_well(frames=0)]

        gravity_wells.resolve_contacts(game_state._field, WIDTH, HEIGHT)
        assert game_state._craft.vx > 0.0

    def test_a_collapse_should_never_kill_the_player(self, game_state,
                                                     fake_app):
        # GIVEN the ship inside a dying field, a mine in the same field, and the
        # ring down, THEN the frame still ends without a game over: the kick is
        # the last thing a well does and it points the wrong way to hurt you:
        game_state._craft.x, game_state._craft.y = 160.0, 100.0
        game_state._wells = [_well(frames=0)]
        game_state._mines = [_mine(120.0, 160.0)]

        assert gravity_wells.resolve_contacts(
            game_state._field, WIDTH, HEIGHT) is True
        assert fake_app.game_over_message is None


# ------------------------------------------------------------- frame plumbing

class TestWellLifetimeInFrames:
    def test_a_wells_lifetime_should_tick_in_the_movement_pass(self,
                                                              game_state):
        # GIVEN a well deployed for 240 frames, THEN a game frame spends exactly
        # one of them (the entity ticks itself; the state only reads `expired`
        # in the contact pass):
        well = _well(60.0, 540.0)
        game_state._wells = [well]
        before = well.frames_remaining

        game_state.update()
        assert well.frames_remaining == before - 1

    def test_a_well_should_survive_a_level_advance_only_if_the_field_lets_it(
            self, game_state, fake_asteroid):
        # GIVEN a clear field (the level-advance trigger), THEN advancing the
        # level takes the wells out with the rest of the transient objects,
        # while the next level's rocks arrive:
        game_state._wells = [_well(60.0, 540.0)]
        game_state._asteroids = []

        game_state._advance_level()
        assert game_state._wells == []
        assert game_state._asteroids
