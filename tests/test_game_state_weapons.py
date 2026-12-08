"""Game Mode and the weapons: firing, scoring, and the sound of each -
both the cue a press makes and the name a weapon says when it comes to hand.

The eighth weapon (``test_game_state_time_freeze.py``) is the one that answers
neither of those two - it has no projectile, no cue and no world list - so its
case lives next door rather than in this file.

The contract these pin is the small one everything else depends on (see
``Weapon.on_press``): a press either ACTIVATES the weapon - one recorded shot,
one cue, one thing added to the world - or it is BLOCKED and the frame must be
indistinguishable from a frame in which the player never touched the bar.

Each weapon measures its own press gate against a different in-play list
(projectiles, mines, wells, or nothing at all), and ``_press_target_list`` is
the only place that decides who gets what, so that routing is pinned here too.

Issue #9's per-weapon tally rides along here because the very same ``if`` that
decides whether a press activated also records whose shot it was: a blocked
press must add nothing to a weapon's column, and no other test file can see
both halves of that at once.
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
    SFX_TESLA_ZAP,
    SPEECH_LASER,
    SPEECH_SHIELD,
)
from superasteroids.states.game import GameState
from superasteroids.weapons import WEAPON_TYPES, WEAPON_VOICES
from weapon_setup import equip


def keydown(key, mod=pygame.KMOD_NONE):
    # A real KEYDOWN always carries its modifier mask, and the cycling branch
    # reads it, so a hand-built event that left it out would be a synthetic
    # event no player ever produced (and an AttributeError to match).
    return pygame.event.Event(pygame.KEYDOWN, key=key, mod=mod)


# ------------------------------------------------- one press, one activation

@pytest.mark.parametrize("weapon_name, world_list, expected_objects, sfx", [
    ("Cannon", "_projectiles", 1, SFX_CANNON_BY_LEVEL[0]),
    ("Shrapnel mines", "_mines", 1, None),
    ("Gravity wells", "_wells", 1, SFX_GRAVITY_WELL_ACTIVATED),
    ("Homing missiles", "_missiles", 1, SFX_MISSILE_LAUNCH),
    ("Tesla arcs", "_arcs", 1, SFX_TESLA_ZAP),
])
def test_a_press_should_add_one_thing_to_the_right_world_list(
        game_state, fake_app, weapon_name, world_list, expected_objects, sfx):
    # GIVEN each press-based weapon, ready to fire, THEN one press puts its
    # world object into ITS OWN list (never the projectile list, which is why
    # the game state picks the list rather than the weapon reaching in),
    # records exactly one shot, and plays its one activation cue:
    equip(game_state, weapon_name, power_level=1)

    game_state.handle_events([keydown(pygame.K_SPACE)])

    assert len(getattr(game_state, world_list)) == expected_objects
    other_lists = [name for name in ("_projectiles", "_mines", "_wells",
                                     "_missiles", "_arcs")
                   if name != world_list]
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
    equip(game_state, weapon_name, power_level=1)
    expected_sfx = (SFX_LASER_BY_LEVEL[0] if weapon_name == "Laser"
                    else SFX_SHIELD_ACTIVATED)

    game_state.handle_events([keydown(pygame.K_SPACE)])

    assert game_state._arsenal.active.firing is True
    assert game_state._score.shots_fired == 1
    assert fake_app.sound.played == [expected_sfx]


def test_the_mine_weapon_should_have_no_activation_cue_of_its_own(
        game_state, fake_app):
    # GIVEN a mine dropped, THEN the press itself is silent (its sounds are the
    # mine's own pulse / arm / detonate events) - but the shot is still
    # counted, because "shots fired" counts activations, not noises:
    equip(game_state, "Shrapnel mines", power_level=1)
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
    equip(game_state, "Cannon", power_level=1)
    game_state._projectiles = ["a", "b", "c"]

    game_state.handle_events([keydown(pygame.K_SPACE)])
    assert game_state._score.shots_fired == 0
    assert fake_app.sound.played == []
    assert len(game_state._projectiles) == 3


def test_a_charged_press_below_the_minimum_should_be_nothing_at_all(
        game_state, fake_app):
    # GIVEN a laser too dim to activate (below the spec's 20 units), THEN the
    # press neither fires nor scores:
    laser = equip(game_state, "Laser", power_level=1)
    laser.charge = 10.0

    game_state.handle_events([keydown(pygame.K_SPACE)])
    assert laser.firing is False
    assert game_state._score.shots_fired == 0
    assert fake_app.sound.played == []


def test_a_mine_press_at_the_in_play_cap_should_be_nothing_at_all(
        game_state, fake_app):
    # GIVEN the level-1 mine cap (one mine) already satisfied, THEN a second
    # press is refused and the existing mine is untouched:
    equip(game_state, "Shrapnel mines", power_level=1)
    game_state._mines = [make_mine_stub(pulse=False)]

    game_state.handle_events([keydown(pygame.K_SPACE)])
    assert len(game_state._mines) == 1
    assert game_state._score.shots_fired == 0


def test_a_well_press_at_the_in_play_cap_should_be_nothing_at_all(
        game_state, fake_app):
    # GIVEN the level-1 well cap (one well) already satisfied, THEN the press
    # is refused (the cap is measured against live WELLS, not projectiles):
    equip(game_state, "Gravity wells", power_level=1)
    game_state._wells = [_well_stub()]

    game_state.handle_events([keydown(pygame.K_SPACE)])
    assert len(game_state._wells) == 1
    assert game_state._score.shots_fired == 0


def test_a_missile_press_inside_the_reload_should_be_nothing_at_all(
        game_state, fake_app):
    # GIVEN a missile weapon that has just fired (its own reload window is the
    # press gate - there is no in-play cap), THEN a second press on the same
    # frame is refused: no extra rocket, no shot, no launch cue:
    equip(game_state, "Homing missiles", power_level=1)
    game_state.handle_events([keydown(pygame.K_SPACE)])
    before = list(game_state._missiles)

    game_state.handle_events([keydown(pygame.K_SPACE)])
    assert game_state._missiles == before
    assert game_state._score.shots_fired == 1
    assert fake_app.sound.played == [SFX_MISSILE_LAUNCH]


def test_a_tesla_press_inside_the_reload_should_be_nothing_at_all(
        game_state, fake_app):
    # GIVEN the tesla weapon mid-reload (the missiles' gate shape, second
    # user), THEN the second press is nothing at all - no second bolt, no
    # second shot, no second crack:
    equip(game_state, "Tesla arcs", power_level=1)
    game_state.handle_events([keydown(pygame.K_SPACE)])
    before = list(game_state._arcs)

    game_state.handle_events([keydown(pygame.K_SPACE)])
    assert game_state._arcs == before
    assert game_state._score.shots_fired == 1
    assert fake_app.sound.played == [SFX_TESLA_ZAP]


# ------------------------------------------------------------- sound ladder

@pytest.mark.parametrize("power", [1, 2, 3, 4, 5])
def test_the_cannon_should_play_its_power_levels_cue(game_state, fake_app,
                                                    power):
    # GIVEN each power level, THEN the cue follows the published ladder (three
    # distinct samples, with the top levels reusing the third - the table, not
    # a coincidence):
    equip(game_state, "Cannon", power_level=power)
    game_state.handle_events([keydown(pygame.K_SPACE)])
    assert fake_app.sound.played == [SFX_CANNON_BY_LEVEL[power - 1]]


@pytest.mark.parametrize("power", [1, 2, 3, 4, 5])
def test_the_laser_should_play_its_power_levels_cue(game_state, fake_app,
                                                   power):
    equip(game_state, "Laser", power_level=power)
    game_state.handle_events([keydown(pygame.K_SPACE)])
    assert fake_app.sound.played == [SFX_LASER_BY_LEVEL[power - 1]]


def test_a_missile_salvo_should_be_one_shot_and_one_cue(game_state, fake_app):
    # GIVEN the power-3 weapon (two rockets per launch), THEN one press is ONE
    # activation for scoring and ONE launch cue for audio - the same contract
    # the cannon's three-shot fan already honours:
    equip(game_state, "Homing missiles", power_level=3)
    game_state.handle_events([keydown(pygame.K_SPACE)])
    assert len(game_state._missiles) == 2
    assert game_state._score.shots_fired == 1
    assert fake_app.sound.played == [SFX_MISSILE_LAUNCH]


def test_a_cannon_fan_should_be_one_shot_and_one_cue(game_state, fake_app):
    # GIVEN the power-2 cannon's three-shot fan, THEN likewise one shot, one
    # cue, three projectiles:
    equip(game_state, "Cannon", power_level=2)
    game_state.handle_events([keydown(pygame.K_SPACE)])
    assert len(game_state._projectiles) == 3
    assert game_state._score.shots_fired == 1
    assert fake_app.sound.played == [SFX_CANNON_BY_LEVEL[1]]


# ------------------------------------------- per-weapon shot tally (issue #9)

def test_a_press_should_tally_its_shot_to_the_weapon_in_hand(game_state):
    # GIVEN the cannon firing three times and the missile weapon once, THEN
    # each weapon's column holds its own shots and the run's favorite is the
    # cannon. The column keys are the weapon TYPE names the powerup icons and
    # the HUD already print, so the Game Over screen can name a favorite
    # without learning a name table of its own:
    equip(game_state, "Cannon", power_level=1)
    for _ in range(3):
        game_state.handle_events([keydown(pygame.K_SPACE)])
    equip(game_state, "Homing missiles", power_level=1)
    game_state.handle_events([keydown(pygame.K_SPACE)])

    assert game_state._score.shots_by_weapon == {"Cannon": 3,
                                                 "Homing missiles": 1}
    assert game_state._score.weapon_preferences().favorite == "Cannon"


def test_a_blocked_press_should_add_nothing_to_its_weapon_tally(game_state):
    # GIVEN the missile weapon mid-reload (its own press gate), THEN the
    # refused second press adds no shot to the total AND no entry beyond the
    # launch that actually happened. A blocked activation is "the player never
    # touched the bar", and a favorite inflated by presses the weapon refused
    # would be a lie printed on the Game Over screen:
    equip(game_state, "Homing missiles", power_level=1)
    game_state.handle_events([keydown(pygame.K_SPACE)])

    game_state.handle_events([keydown(pygame.K_SPACE)])

    assert game_state._score.shots_fired == 1
    assert game_state._score.shots_by_weapon == {"Homing missiles": 1}


def test_a_multi_projectile_salvo_should_fill_one_column_with_one_shot(
        game_state):
    # GIVEN the power-2 cannon's three-shot fan, THEN its column grows by one
    # however many rocks went up: the tally shares the shot counter's single
    # counting site, which is the only reason the two can never disagree about
    # how many shots the run contained:
    equip(game_state, "Cannon", power_level=2)

    game_state.handle_events([keydown(pygame.K_SPACE)])

    assert len(game_state._projectiles) == 3
    assert game_state._score.shots_by_weapon == {"Cannon": 1}


# --------------------------------------------------- weapon switching (issue #2)

def keyup(key):
    return pygame.event.Event(pygame.KEYUP, key=key)


def _slot_key(weapon_name):
    """The number key bound to a weapon type (slot order = WEAPON_TYPES)."""
    return getattr(pygame, f"K_{WEAPON_TYPES.index(weapon_name) + 1}")


def test_a_number_key_should_draw_the_weapon_of_that_slot(game_state):
    # GIVEN the cannon and a laser both earned, THEN 1 and 2 move the weapon in
    # hand between them - and the arsenal keeps both (issue #2's hotkeys):
    equip(game_state, "Laser", power_level=1)
    cannon = game_state._arsenal.slot(WEAPON_TYPES.index("Cannon"))
    laser = game_state._arsenal.active

    game_state.handle_events([keydown(_slot_key("Cannon"))])
    assert game_state._arsenal.active is cannon
    game_state.handle_events([keydown(_slot_key("Laser"))])
    assert game_state._arsenal.active is laser


def test_the_numpad_should_draw_the_same_slot_as_the_number_row(game_state):
    # GIVEN the same weapon, THEN the keypad digit is an alias for the main-row
    # one (right-hand players live on the numpad):
    equip(game_state, "Shield", power_level=1)
    equip(game_state, "Cannon", power_level=1)
    shield = game_state._arsenal.slot(WEAPON_TYPES.index("Shield"))

    game_state.handle_events([
        keydown(getattr(pygame, f"K_KP_{WEAPON_TYPES.index('Shield') + 1}"))])
    assert game_state._arsenal.active is shield


def test_a_number_key_for_a_weapon_never_earned_should_do_nothing(
        game_state, fake_app):
    # GIVEN a fresh arsenal (cannon only) and the hotkey of a weapon the ship has
    # not collected, THEN the weapon in hand does not change, nothing is scored,
    # and nothing is heard - a miss, not a punishment:
    cannon = game_state._arsenal.active

    game_state.handle_events([keydown(_slot_key("Homing missiles"))])
    assert game_state._arsenal.active is cannon
    assert game_state._score.shots_fired == 0
    assert fake_app.sound.played == []


def test_switching_weapons_should_never_fire_the_new_one(game_state, fake_app):
    # GIVEN the space bar already held and a switch to the laser, THEN the laser
    # does NOT activate: activations are SPACE presses, and a hotkey is not one
    # (the same contract a powerup icon's automatic switch already honours):
    equip(game_state, "Laser", power_level=1)
    equip(game_state, "Cannon", power_level=1)
    game_state.handle_events([keydown(pygame.K_SPACE)])
    assert game_state._space_held is True
    fake_app.sound.played.clear()

    game_state.handle_events([keydown(_slot_key("Laser"))])
    assert game_state._arsenal.active.NAME == "Laser"
    assert game_state._arsenal.active.firing is False
    assert game_state._score.shots_fired == 1  # the cannon's press, only
    # The only noise a switch makes is the weapon's own name: no laser cue,
    # because nothing fired (the spoken name is pinned in its own section).
    assert fake_app.sound.played == [SPEECH_LASER]


def test_a_hotkey_should_be_dead_during_the_level_intro(game_state):
    # GIVEN the frozen intro phase (where controls are dead), THEN a switch hotkey
    # changes nothing - the player cannot pre-select a weapon behind the "BEGIN
    # LEVEL" text and ambush the level with it:
    equip(game_state, "Laser", power_level=1)
    game_state._phase = GameState.PHASE_INTRO
    laser = game_state._arsenal.active
    game_state.handle_events([keydown(_slot_key("Cannon"))])
    assert game_state._arsenal.active is laser


# -------------------------------------------- TAB / Shift+TAB cycling (#6)

def test_tab_should_cycle_the_earned_weapons_in_slot_order(game_state):
    # GIVEN the cannon, laser and shield earned and the cannon in hand, THEN
    # successive TABs walk the earned slots in numerical order and wrap back
    # to the start (issue #6's cycling hotkey):
    equip(game_state, "Laser", power_level=1)
    equip(game_state, "Shield", power_level=1)
    game_state._arsenal.select(WEAPON_TYPES.index("Cannon"))
    seen = []
    for _ in range(3):
        game_state.handle_events([keydown(pygame.K_TAB)])
        seen.append(game_state._arsenal.active.NAME)
    assert seen == ["Laser", "Shield", "Cannon"]


def test_tab_should_skip_weapons_that_were_never_earned(game_state):
    # GIVEN an arsenal of only the cannon and the shield (the digits between
    # them never found), THEN TAB steps straight from one to the other - an
    # unearned slot is skipped, never landed on, so TAB is never the "miss"
    # a number key can be:
    equip(game_state, "Shield", power_level=1)
    game_state._arsenal.select(WEAPON_TYPES.index("Cannon"))
    game_state.handle_events([keydown(pygame.K_TAB)])
    assert game_state._arsenal.active.NAME == "Shield"
    game_state.handle_events([keydown(pygame.K_TAB)])
    assert game_state._arsenal.active.NAME == "Cannon"


def test_tab_should_do_nothing_when_only_the_starting_weapon_is_earned(
        game_state, fake_app):
    # GIVEN a fresh arsenal (cannon only), THEN TAB is a no-op: the weapon in
    # hand does not change, nothing is scored and nothing is heard:
    cannon = game_state._arsenal.active
    game_state.handle_events([keydown(pygame.K_TAB)])
    assert game_state._arsenal.active is cannon
    assert game_state._score.shots_fired == 0
    assert fake_app.sound.played == []


def test_tab_should_never_fire_the_new_weapon(game_state, fake_app):
    # GIVEN a cannon shot already away and a switch pending, THEN TAB draws
    # the laser but does NOT activate it - activations are SPACE presses,
    # and TAB is a switch like any hotkey (same contract, pinned separately
    # because TAB reaches the arsenal through its own branch):
    equip(game_state, "Laser", power_level=1)
    equip(game_state, "Cannon", power_level=1)
    game_state.handle_events([keydown(pygame.K_SPACE)])
    fake_app.sound.played.clear()
    shots = game_state._score.shots_fired

    game_state.handle_events([keydown(pygame.K_TAB)])
    assert game_state._arsenal.active.NAME == "Laser"
    assert game_state._arsenal.active.firing is False
    assert game_state._score.shots_fired == shots
    # ...and the spoken weapon name is the only thing it said: TAB changes
    # hands, it does not pull the trigger:
    assert fake_app.sound.played == [SPEECH_LASER]


def test_tab_should_be_dead_during_the_level_intro(game_state):
    # GIVEN the frozen intro phase, THEN TAB changes nothing - the player
    # cannot pre-select a weapon behind the "BEGIN LEVEL" text (the same
    # gate the number keys honour, gated per branch rather than globally):
    equip(game_state, "Laser", power_level=1)
    game_state._phase = GameState.PHASE_INTRO
    laser = game_state._arsenal.active
    game_state.handle_events([keydown(pygame.K_TAB)])
    assert game_state._arsenal.active is laser


def test_shift_tab_should_cycle_the_earned_weapons_backwards(game_state):
    # GIVEN the same three earned weapons with the cannon in hand, THEN
    # successive Shift+TABs walk the earned slots in REVERSE slot order and
    # wrap back to the start - the symmetrical hotkey, so paging the arsenal
    # never needs a second key shape:
    equip(game_state, "Laser", power_level=1)
    equip(game_state, "Shield", power_level=1)
    game_state._arsenal.select(WEAPON_TYPES.index("Cannon"))
    seen = []
    for _ in range(3):
        game_state.handle_events([keydown(pygame.K_TAB, pygame.KMOD_SHIFT)])
        seen.append(game_state._arsenal.active.NAME)
    assert seen == ["Shield", "Laser", "Cannon"]


def test_shift_tab_should_wrap_backwards_past_the_first_earned_slot(
        game_state):
    # GIVEN only the cannon and the shield earned (the digits between them
    # never found) with the cannon in hand, THEN Shift+TAB steps to the
    # shield and back over the cannon - the ring wraps in both directions and
    # skips the same unearned slots either way:
    equip(game_state, "Shield", power_level=1)
    game_state._arsenal.select(WEAPON_TYPES.index("Cannon"))
    game_state.handle_events([keydown(pygame.K_TAB, pygame.KMOD_SHIFT)])
    assert game_state._arsenal.active.NAME == "Shield"
    game_state.handle_events([keydown(pygame.K_TAB, pygame.KMOD_SHIFT)])
    assert game_state._arsenal.active.NAME == "Cannon"


def test_a_cycle_and_its_reverse_should_land_back_on_the_same_instance(
        game_state):
    # GIVEN the cannon in hand and a laser earned, THEN a TAB and a Shift+TAB
    # cancel out AND land back on the cannon object the player was already
    # holding - power level and remaining charge live on the instance, so a
    # "reverse" that materialised a fresh weapon would be a free meter refill:
    equip(game_state, "Laser", power_level=1)
    game_state._arsenal.select(WEAPON_TYPES.index("Cannon"))
    cannon = game_state._arsenal.active
    game_state.handle_events([keydown(pygame.K_TAB)])
    assert game_state._arsenal.active.NAME == "Laser"

    game_state.handle_events([keydown(pygame.K_TAB, pygame.KMOD_SHIFT)])
    assert game_state._arsenal.active is cannon


def test_shift_tab_should_do_nothing_when_only_the_starting_weapon_is_earned(
        game_state, fake_app):
    # GIVEN a fresh arsenal (cannon only), THEN the reverse cycle is the same
    # no-op the forward one is: an arsenal of one has nowhere to go in either
    # direction, so it says and sounds and scores nothing:
    cannon = game_state._arsenal.active
    game_state.handle_events([keydown(pygame.K_TAB, pygame.KMOD_SHIFT)])
    assert game_state._arsenal.active is cannon
    assert game_state._score.shots_fired == 0
    assert fake_app.sound.played == []


def test_a_caps_lock_tab_should_still_cycle_forward(game_state):
    # GIVEN TAB pressed with a latch and a half-held modifier on (the mask a
    # Caps Lock keyboard actually reports), THEN it still means forward: the
    # reverse binding asks for SHIFT specifically, so it cannot turn every
    # latched keyboard into a backwards-cycling one:
    equip(game_state, "Laser", power_level=1)
    game_state._arsenal.select(WEAPON_TYPES.index("Cannon"))
    game_state.handle_events([keydown(pygame.K_TAB, pygame.KMOD_CAPS)])
    assert game_state._arsenal.active.NAME == "Laser"


def test_shift_tab_should_be_dead_during_the_level_intro(game_state):
    # GIVEN the frozen intro phase, THEN the reverse hotkey honours the same
    # gate the forward one does - the player cannot pre-select a weapon behind
    # the "BEGIN LEVEL" text in either direction:
    equip(game_state, "Laser", power_level=1)
    game_state._phase = GameState.PHASE_INTRO
    laser = game_state._arsenal.active
    game_state.handle_events([keydown(pygame.K_TAB, pygame.KMOD_SHIFT)])
    assert game_state._arsenal.active is laser


def test_shift_with_a_slot_hotkey_should_still_select_that_slot(game_state):
    # GIVEN a digit pressed with Shift held (a player reaching past the tab
    # key, or a shifted keyboard), THEN it still draws its slot: Shift is only
    # load-bearing for TAB, and the digits are direct addresses whose meaning
    # no modifier is allowed to move:
    equip(game_state, "Laser", power_level=1)
    game_state._arsenal.select(WEAPON_TYPES.index("Cannon"))
    game_state.handle_events([keydown(_slot_key("Laser"), pygame.KMOD_SHIFT)])
    assert game_state._arsenal.active.NAME == "Laser"


# ------------------------------------------- switching says the weapon's name
# Every change of hands is also an announcement (assets/speech/README.md): the
# player's eyes are on the rocks, not on the HUD's weapon row. The clip belongs
# to the EVENT, and the event is "a DIFFERENT weapon came to hand" - so the
# silent cases below (an unearned slot, a repeat press, a one-weapon cycle) are
# that one rule, not exceptions to it. They are pinned per hotkey because the
# three routes into the arsenal (digit, TAB, Shift+TAB) are three branches.

@pytest.mark.parametrize("weapon_name", WEAPON_TYPES)
def test_a_slot_hotkey_should_say_the_name_of_the_weapon_it_drew(
        game_state, fake_app, weapon_name):
    # GIVEN the target weapon and the NEXT weapon in slot order earned, with
    # that next weapon in hand, THEN the target's digit plays the target's own
    # clip and nothing else. All seven types are walked so a voice wired to the
    # wrong slot (or a clip copied from a neighbour) cannot pass:
    target_index = WEAPON_TYPES.index(weapon_name)
    other_name = WEAPON_TYPES[(target_index + 1) % len(WEAPON_TYPES)]
    equip(game_state, weapon_name, power_level=1)
    equip(game_state, other_name, power_level=1)
    fake_app.sound.played.clear()  # the two pickups above

    game_state.handle_events([keydown(_slot_key(weapon_name))])

    assert game_state._arsenal.active.NAME == weapon_name
    assert fake_app.sound.played == [WEAPON_VOICES[weapon_name]]


def test_re_pressing_the_slot_already_in_hand_should_say_nothing(
        game_state, fake_app):
    # GIVEN the cannon in hand and its own digit pressed again, THEN the frame
    # is silent. A switch that landed on the weapon you were already holding is
    # not a change of hands, and a weapon that repeated its name under a held
    # key would be a nuisance, not an announcement:
    equip(game_state, "Laser", power_level=1)
    game_state._arsenal.select(WEAPON_TYPES.index("Cannon"))
    fake_app.sound.played.clear()

    game_state.handle_events([keydown(_slot_key("Cannon"))])

    assert game_state._arsenal.active.NAME == "Cannon"
    assert fake_app.sound.played == []


def test_a_hotkey_for_an_unearned_slot_should_say_nothing(game_state,
                                                         fake_app):
    # GIVEN a digit for a weapon the craft never earned, THEN the refused
    # selection is silent as well as inert (the arsenal keeps the cannon in
    # hand) - a name for a weapon that did not arrive would be a lie:
    equip(game_state, "Laser", power_level=1)
    game_state._arsenal.select(WEAPON_TYPES.index("Cannon"))
    fake_app.sound.played.clear()

    game_state.handle_events([keydown(_slot_key("Homing missiles"))])

    assert game_state._arsenal.active.NAME == "Cannon"
    assert fake_app.sound.played == []


def test_tab_should_say_the_name_of_the_weapon_that_came_to_hand(
        game_state, fake_app):
    # GIVEN the laser and the shield earned with the cannon in hand, THEN each
    # TAB says the name of the weapon that just arrived, in the order they
    # arrived - the cycle is a switch, so it is voiced like one:
    equip(game_state, "Laser", power_level=1)
    equip(game_state, "Shield", power_level=1)
    game_state._arsenal.select(WEAPON_TYPES.index("Cannon"))
    fake_app.sound.played.clear()

    game_state.handle_events([keydown(pygame.K_TAB)])

    assert fake_app.sound.played == [SPEECH_LASER]
    game_state.handle_events([keydown(pygame.K_TAB)])
    assert fake_app.sound.played == [SPEECH_LASER, SPEECH_SHIELD]


def test_shift_tab_should_say_the_name_of_the_weapon_that_came_to_hand(
        game_state, fake_app):
    # GIVEN the same three weapons, THEN the reverse cycle voices the weapon it
    # landed on too: the two cycling keys share the field verb, and a voice on
    # one leg only would be a half-implemented hotkey:
    equip(game_state, "Laser", power_level=1)
    equip(game_state, "Shield", power_level=1)
    game_state._arsenal.select(WEAPON_TYPES.index("Cannon"))
    fake_app.sound.played.clear()

    game_state.handle_events([keydown(pygame.K_TAB, pygame.KMOD_SHIFT)])

    assert game_state._arsenal.active.NAME == "Shield"
    assert fake_app.sound.played == [SPEECH_SHIELD]


def test_two_switches_should_say_two_names(game_state, fake_app):
    # GIVEN a switch and a second switch straight back, THEN both names are
    # asked for. Whether the first clip is CUT OFF by the second is the sound
    # manager's promise (tests/test_sound_manager.py); the game state's job is
    # to ask once per switch and never twice for one switch:
    equip(game_state, "Laser", power_level=1)
    game_state._arsenal.select(WEAPON_TYPES.index("Cannon"))
    fake_app.sound.played.clear()

    game_state.handle_events([keydown(_slot_key("Laser"))])
    game_state.handle_events([keydown(_slot_key("Cannon"))])

    assert fake_app.sound.played == [SPEECH_LASER, WEAPON_VOICES["Cannon"]]


def test_a_switch_should_stay_dead_during_the_level_intro(game_state,
                                                        fake_app):
    # GIVEN the frozen intro phase and a switch hotkey, THEN nothing is said:
    # the gate that refuses the switch has to come before the announcement, or
    # the game would name a weapon the player cannot have yet:
    equip(game_state, "Laser", power_level=1)
    game_state._arsenal.select(WEAPON_TYPES.index("Cannon"))
    game_state._phase = GameState.PHASE_INTRO
    fake_app.sound.played.clear()

    game_state.handle_events([keydown(_slot_key("Laser"))])

    assert game_state._arsenal.active.NAME == "Cannon"
    assert fake_app.sound.played == []


def test_switching_away_should_end_a_beam_and_keep_its_charge(game_state):
    # GIVEN a laser mid-beam, THEN a hotkey switch puts the beam down at the
    # charge it had (a live-but-hidden beam would be the worst possible bug) and
    # switching back does NOT re-arm it - the player has to press again:
    laser = equip(game_state, "Laser", power_level=1)
    game_state.handle_events([keydown(pygame.K_SPACE)])
    assert laser.firing is True
    charge = laser.charge

    game_state.handle_events([keydown(_slot_key("Cannon"))])
    assert laser.firing is False
    assert laser.charge == pytest.approx(charge)

    game_state.handle_events([keydown(_slot_key("Laser"))])
    assert laser.firing is False


def test_the_frame_should_drain_the_weapon_in_hand_and_recharge_the_rest(
        game_state, keep_level_alive):
    # GIVEN an earned laser drained to 50 and set down, and the cannon held at
    # the bar, THEN the laser's meter climbs every frame while the cannon does
    # whatever it does: the arsenal is on the clock, but only the weapon in hand
    # drains:
    laser = equip(game_state, "Laser", power_level=1)
    equip(game_state, "Cannon", power_level=1)
    laser.charge = 50.0
    rate = laser.recharge_rate
    game_state._space_held = True

    for _ in range(4):
        game_state.update()
    assert laser.charge == pytest.approx(50.0 + 4 * rate)


def test_a_top_power_perk_should_belong_to_the_weapon_in_hand(game_state,
                                                             keep_level_alive):
    # GIVEN a power-5 cannon and a power-1 laser in hand, THEN the max-power fuel
    # regen does NOT run (issue #2 moved the perks onto slots, not onto the
    # ship: a perk you switched away from is a perk you are not using):
    equip(game_state, "Cannon", power_level=5)
    equip(game_state, "Laser", power_level=1)
    game_state._craft.fuel = 100

    game_state.update()
    assert game_state._craft.fuel == pytest.approx(100)


def test_a_level_advance_should_refill_every_earned_slot(game_state):
    # GIVEN three earned weapons - two of them charged and drained, one firing -
    # THEN the level sweep refills and disarms every meter AND leaves every power
    # level alone: the sweep is per arsenal now, not per weapon in hand:
    laser = equip(game_state, "Laser", power_level=2)
    shield = equip(game_state, "Shield", power_level=3)
    missile = equip(game_state, "Homing missiles", power_level=1)
    for weapon in (laser, shield):
        weapon.charge = 10.0
        weapon.firing = True

    game_state._advance_level()
    assert laser.charge == pytest.approx(laser.CHARGE_MAX)
    assert shield.charge == pytest.approx(shield.CHARGE_MAX)
    assert laser.firing is False and shield.firing is False
    assert (laser.power(), shield.power(), missile.power()) == (2, 3, 1)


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
        "Tesla arcs": "_arcs",
    }
    for weapon_name, list_name in expectations.items():
        equip(game_state, weapon_name, power_level=1)
        assert game_state._press_target_list() is getattr(
            game_state, list_name), weapon_name


def test_holding_the_bar_should_never_fire_again(game_state,
                                               keep_level_alive):
    # GIVEN the spec's "press, not hold" rule, THEN the weapon is activated
    # once by the KEYDOWN and the mere HOLD state (which feeds the charged
    # weapons' drain) never spawns a second anything:
    equip(game_state, "Cannon", power_level=1)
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
