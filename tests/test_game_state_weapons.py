"""Game Mode and the six weapons: firing, scoring, and the sound of each.

The contract these pin is the small one everything else depends on (see
``Weapon.on_press``): a press either ACTIVATES the weapon - one recorded shot,
one cue, one thing added to the world - or it is BLOCKED and the frame must be
indistinguishable from a frame in which the player never touched the bar.

Each weapon measures its own press gate against a different in-play list
(projectiles, mines, wells, or nothing at all), and ``_press_target_list`` is
the only place that decides who gets what, so that routing is pinned here too.
"""

import pytest
import pygame

from superasteroids.sound import (
    SFX_CANNON_BY_LEVEL,
    SFX_GRAVITY_WELL_ACTIVATED,
    SFX_LASER_BY_LEVEL,
    SFX_MINE_PULSE,
    SFX_MISSILE_LAUNCH,
    SFX_SHIELD_ACTIVATED,
)
from superasteroids.states.game import GameState
from superasteroids.weapons import make_weapon


def keydown(key):
    return pygame.event.Event(pygame.KEYDOWN, key=key)


# ------------------------------------------------- one press, one activation

@pytest.mark.parametrize("weapon_name, world_list, expected_objects, sfx", [
    ("Cannon", "_projectiles", 1, SFX_CANNON_BY_LEVEL[0]),
    ("Shrapnel mines", "_mines", 1, None),
    ("Gravity wells", "_wells", 1, SFX_GRAVITY_WELL_ACTIVATED),
    ("Homing missiles", "_missiles", 1, SFX_MISSILE_LAUNCH),
])
def test_a_press_should_add_one_thing_to_the_right_world_list(
        game_state, fake_app, weapon_name, world_list, expected_objects, sfx):
    # GIVEN each press-based weapon, ready to fire, THEN one press puts its
    # world object into ITS OWN list (never the projectile list, which is why
    # the game state picks the list rather than the weapon reaching in),
    # records exactly one shot, and plays its one activation cue:
    game_state._weapon = make_weapon(weapon_name, power_level=1)

    game_state.handle_events([keydown(pygame.K_SPACE)])

    assert len(getattr(game_state, world_list)) == expected_objects
    other_lists = [name for name in ("_projectiles", "_mines", "_wells",
                                     "_missiles") if name != world_list]
    for name in other_lists:
        assert getattr(game_state, name) == [], name
    assert game_state._score.shots_fired == 1
    expected_cues = [] if sfx is None else [sfx]
    assert fake_app.sound.played == expected_cues


@pytest.mark.parametrize("weapon_name", ["Laser", "Shield"])
def test_a_press_should_arm_a_charged_weapon_and_count_one_shot(
        game_state, fake_app, weapon_name):
    # GIVEN the two hold-based weapons, THEN a press ARMS the effect (there is
    # no world object to add: the beam and the ring belong to the craft), and
    # the activation cue is the weapon's own:
    game_state._weapon = make_weapon(weapon_name, power_level=1)
    expected_sfx = (SFX_LASER_BY_LEVEL[0] if weapon_name == "Laser"
                    else SFX_SHIELD_ACTIVATED)

    game_state.handle_events([keydown(pygame.K_SPACE)])

    assert game_state._weapon.firing is True
    assert game_state._score.shots_fired == 1
    assert fake_app.sound.played == [expected_sfx]


def test_the_mine_weapon_should_have_no_activation_cue_of_its_own(
        game_state, fake_app):
    # GIVEN a mine dropped, THEN the press itself is silent (its sounds are the
    # mine's own pulse / arm / detonate events) - but the shot is still
    # counted, because "shots fired" counts activations, not noises:
    game_state._weapon = make_weapon("Shrapnel mines", power_level=1)
    game_state.handle_events([keydown(pygame.K_SPACE)])
    assert fake_app.sound.played == []
    assert game_state._score.shots_fired == 1
    assert len(game_state._mines) == 1


def test_each_scanning_mine_should_pulse_once_per_frame_at_most(game_state,
                                                              fake_app):
    # GIVEN two unactivated mines whose pulse edge arrives on the same frame,
    # THEN the "scanning" cue plays ONCE (spec: one pulse sound per frame is
    # plenty - the break in the loop is deliberate):
    mine_module_mines = [make_mine_stub(pulse=True) for _ in range(2)]
    game_state._mines = mine_module_mines
    game_state._asteroids = [_rock()]

    game_state.update()
    assert fake_app.sound.played == [SFX_MINE_PULSE]


def test_a_mine_outside_its_pulse_edge_should_be_silent(game_state, fake_app):
    # GIVEN a mine whose pulse cycle is mid-swing, THEN no cue plays (the
    # entity reports WHEN, the state decides whether to make noise):
    game_state._mines = [make_mine_stub(pulse=False)]
    game_state._asteroids = [_rock()]
    game_state.update()
    assert fake_app.sound.played == []


# ------------------------------------------------------- blocked presses

def test_a_cannon_press_at_the_in_flight_cap_should_be_nothing_at_all(
        game_state, fake_app):
    # GIVEN three shots already in flight (the level-1 cap), THEN the press is
    # not an activation: no shot recorded, no cue, and the same three shots:
    game_state._weapon = make_weapon("Cannon", power_level=1)
    game_state._projectiles = ["a", "b", "c"]

    game_state.handle_events([keydown(pygame.K_SPACE)])
    assert game_state._score.shots_fired == 0
    assert fake_app.sound.played == []
    assert len(game_state._projectiles) == 3


def test_a_charged_press_below_the_minimum_should_be_nothing_at_all(
        game_state, fake_app):
    # GIVEN a laser too dim to activate (below the spec's 20 units), THEN the
    # press neither fires nor scores:
    laser = make_weapon("Laser", power_level=1)
    laser.charge = 10.0
    game_state._weapon = laser

    game_state.handle_events([keydown(pygame.K_SPACE)])
    assert laser.firing is False
    assert game_state._score.shots_fired == 0
    assert fake_app.sound.played == []


def test_a_mine_press_at_the_in_play_cap_should_be_nothing_at_all(
        game_state, fake_app):
    # GIVEN the level-1 mine cap (one mine) already satisfied, THEN a second
    # press is refused and the existing mine is untouched:
    game_state._weapon = make_weapon("Shrapnel mines", power_level=1)
    game_state._mines = [make_mine_stub(pulse=False)]

    game_state.handle_events([keydown(pygame.K_SPACE)])
    assert len(game_state._mines) == 1
    assert game_state._score.shots_fired == 0


def test_a_well_press_at_the_in_play_cap_should_be_nothing_at_all(
        game_state, fake_app):
    # GIVEN the level-1 well cap (one well) already satisfied, THEN the press
    # is refused (the cap is measured against live WELLS, not projectiles):
    game_state._weapon = make_weapon("Gravity wells", power_level=1)
    game_state._wells = [_well_stub()]

    game_state.handle_events([keydown(pygame.K_SPACE)])
    assert len(game_state._wells) == 1
    assert game_state._score.shots_fired == 0


def test_a_missile_press_inside_the_reload_should_be_nothing_at_all(
        game_state, fake_app):
    # GIVEN a missile weapon that has just fired (its own reload window is the
    # press gate - there is no in-play cap), THEN a second press on the same
    # frame is refused: no extra rocket, no shot, no launch cue:
    game_state._weapon = make_weapon("Homing missiles", power_level=1)
    game_state.handle_events([keydown(pygame.K_SPACE)])
    before = list(game_state._missiles)

    game_state.handle_events([keydown(pygame.K_SPACE)])
    assert game_state._missiles == before
    assert game_state._score.shots_fired == 1
    assert fake_app.sound.played == [SFX_MISSILE_LAUNCH]


# ------------------------------------------------------------- sound ladder

@pytest.mark.parametrize("power", [1, 2, 3, 4, 5])
def test_the_cannon_should_play_its_power_levels_cue(game_state, fake_app,
                                                    power):
    # GIVEN each power level, THEN the cue follows the published ladder (three
    # distinct samples, with the top levels reusing the third - the table, not
    # a coincidence):
    game_state._weapon = make_weapon("Cannon", power_level=power)
    game_state.handle_events([keydown(pygame.K_SPACE)])
    assert fake_app.sound.played == [SFX_CANNON_BY_LEVEL[power - 1]]


@pytest.mark.parametrize("power", [1, 2, 3, 4, 5])
def test_the_laser_should_play_its_power_levels_cue(game_state, fake_app,
                                                   power):
    game_state._weapon = make_weapon("Laser", power_level=power)
    game_state.handle_events([keydown(pygame.K_SPACE)])
    assert fake_app.sound.played == [SFX_LASER_BY_LEVEL[power - 1]]


def test_a_missile_salvo_should_be_one_shot_and_one_cue(game_state, fake_app):
    # GIVEN the power-3 weapon (two rockets per launch), THEN one press is ONE
    # activation for scoring and ONE launch cue for audio - the same contract
    # the cannon's three-shot fan already honours:
    game_state._weapon = make_weapon("Homing missiles", power_level=3)
    game_state.handle_events([keydown(pygame.K_SPACE)])
    assert len(game_state._missiles) == 2
    assert game_state._score.shots_fired == 1
    assert fake_app.sound.played == [SFX_MISSILE_LAUNCH]


def test_a_cannon_fan_should_be_one_shot_and_one_cue(game_state, fake_app):
    # GIVEN the power-2 cannon's three-shot fan, THEN likewise one shot, one
    # cue, three projectiles:
    game_state._weapon = make_weapon("Cannon", power_level=2)
    game_state.handle_events([keydown(pygame.K_SPACE)])
    assert len(game_state._projectiles) == 3
    assert game_state._score.shots_fired == 1
    assert fake_app.sound.played == [SFX_CANNON_BY_LEVEL[1]]


# ------------------------------------------------------------ press routing

def test_the_press_target_list_should_follow_the_current_weapon(game_state):
    # GIVEN each weapon in turn, THEN the list the game state hands to
    # ``on_press`` is the one whose cap that weapon measures (this is the
    # single seam between the weapons and the world lists - see
    # ``GameState._press_target_list``):
    expectations = {
        "Cannon": "_projectiles",
        "Laser": "_projectiles",
        "Shield": "_projectiles",
        "Shrapnel mines": "_mines",
        "Gravity wells": "_wells",
        "Homing missiles": "_missiles",
    }
    for weapon_name, list_name in expectations.items():
        game_state._weapon = make_weapon(weapon_name, power_level=1)
        assert game_state._press_target_list() is getattr(
            game_state, list_name), weapon_name


def test_holding_the_bar_should_never_fire_again(game_state,
                                               keep_level_alive):
    # GIVEN the spec's "press, not hold" rule, THEN the weapon is activated
    # once by the KEYDOWN and the mere HOLD state (which feeds the charged
    # weapons' drain) never spawns a second anything:
    game_state._weapon = make_weapon("Cannon", power_level=1)
    game_state.handle_events([keydown(pygame.K_SPACE)])
    for _ in range(30):
        game_state.update()

    assert game_state._score.shots_fired == 1
    assert len(game_state._projectiles) == 1


# ------------------------------------------------------------------ helpers

def _rock(x=100.0, y=100.0):
    from fakes import FakeAsteroid
    return FakeAsteroid(x, y)


class _MineStub:
    """A mine that only has to answer the two questions the frame asks it."""

    def __init__(self, pulse):
        self.activated = False
        self.pulse_onset = pulse
        self.detonation_timer = 99
        self.x = self.y = 0.0
        self.vx = self.vy = 0.0
        self.radius = 12.0
        self.activation_radius = 150.0
        self.in_grace = True

    def update(self, width, height):
        pass

    def touching(self, cx, cy, radius, width, height):
        return False

    def within_activation_radius(self, cx, cy, radius, width, height):
        return False


class _WellStub:
    def __init__(self):
        self.x = self.y = 0.0
        self.pull_radius = 120.0
        self.core_radius = 14.0
        self.color = (255, 0, 255)
        self.frames_remaining = 100
        self.infall_due = False

    def update(self, width, height):
        self.frames_remaining -= 1

    def touching(self, cx, cy, radius, width, height):
        return False

    def within_pull_radius(self, cx, cy, radius, width, height):
        return False

    @property
    def expired(self):
        return self.frames_remaining <= 0


def make_mine_stub(pulse):
    return _MineStub(pulse)


def _well_stub():
    return _WellStub()
