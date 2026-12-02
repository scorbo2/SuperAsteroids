"""The cheat spawns (``states/debug.py``), driven directly.

``test_game_state_core.py`` covers the two GATES (``--debug`` off, and the
level intro) through ``handle_events``. What is pinned here is the module
behind the gate: the key map, the saucer cap, the craft-clearance rule a cheat
drop obeys, and the level scaling a cheat saucer is born with - the four rules
that moved out of the game state and would otherwise have no owner.
"""

import pygame
import pytest

from superasteroids.constants import (CRAFT_SPAWN_SAFE_DISTANCE,
                                      UFO_MAX_ACTIVE)
from superasteroids.entities.ufo import ufo_armor_for_level
from superasteroids.position_utils import torus_distance
from superasteroids.sound import SFX_POWERUP_SPAWN
import superasteroids.states.debug as debug_module
from superasteroids.states.debug import (FUEL_POD_KEY, SAUCER_KEY,
                                         WEAPON_ICON_KEYS, spawn_for_key)
from superasteroids.weapons import WEAPON_TYPES

WIDTH, HEIGHT = 800, 600  # the size conftest's FakeApp hands over


class TestKeyMap:
    def test_every_weapon_should_own_exactly_one_icon_key(self):
        # GIVEN the game's weapons, THEN the cheat map hands each one - and
        # only that one - a letter. This is the assertion
        # test_weapon_registry.py promises when it says the icon badges double
        # as the debug map: a new weapon has to show up here too (and the
        # eighth one will, which is why the comparison reads off WEAPON_TYPES
        # rather than a spelled-out six):
        spawned = [name for _key, name in WEAPON_ICON_KEYS]
        assert sorted(spawned) == sorted(WEAPON_TYPES)
        assert len(spawned) == len(set(spawned))

    @pytest.mark.parametrize("key,weapon_name", WEAPON_ICON_KEYS)
    def test_each_letter_should_spawn_the_icon_it_names(
            self, game_state, fake_app, key, weapon_name):
        # GIVEN a key the map binds to a weapon, THEN the spawn lands in the
        # world (cue included - the cue belongs to the event, not to the
        # legitimacy of its cause):
        field = game_state._field

        assert spawn_for_key(field, key) is True

        assert [icon.weapon_name for icon in field.powerups] == [weapon_name]
        assert fake_app.sound.played == [SFX_POWERUP_SPAWN]

    def test_an_unbound_key_should_spawn_nothing_and_say_so(self, game_state,
                                                            fake_app):
        # GIVEN a key the map does not bind, THEN the caller is told False (so
        # a future caller can tell a miss from a spawn) and the world is
        # untouched - including its sound:
        field = game_state._field

        assert spawn_for_key(field, pygame.K_q) is False

        assert field.powerups == []
        assert field.fuel_pods == []
        assert field.ufos == []
        assert fake_app.sound.played == []


class TestCraftClearance:
    @pytest.mark.parametrize("key", [key for key, _name in WEAPON_ICON_KEYS]
                             + [FUEL_POD_KEY])
    def test_a_cheat_drop_should_land_clear_of_the_craft(
            self, game_state, key):
        # GIVEN any icon or pod hotkey, THEN the drop is at least
        # CRAFT_SPAWN_SAFE_DISTANCE from the ship (wrap-aware). "Debug" is no
        # licence to hand the player hardware in their own lap - this is the
        # same clearance the honest spawners keep:
        field = game_state._field

        spawn_for_key(field, key)

        drops = list(field.powerups) + list(field.fuel_pods)
        assert len(drops) == 1
        distance = torus_distance(drops[0].x, drops[0].y,
                                  field.craft.x, field.craft.y,
                                  WIDTH, HEIGHT)
        assert distance >= CRAFT_SPAWN_SAFE_DISTANCE


    def test_a_packed_screen_should_still_spawn_something(
            self, game_state, stub_random, monkeypatch):
        # GIVEN every random point the spawner tries is the ship's own spot (a
        # screen so packed that no clear point exists), THEN the cheat still
        # drops its icon on board rather than silently spawning nothing. That
        # escape hatch is debug-only - never a gameplay path - and this is the
        # test that says so out loud:
        field = game_state._field
        rng = stub_random(debug_module)
        monkeypatch.setattr(rng, "uniform", lambda _low, _high: field.craft.x)

        spawn_for_key(field, FUEL_POD_KEY)

        assert len(field.fuel_pods) == 1
        distance = torus_distance(field.fuel_pods[0].x, field.fuel_pods[0].y,
                                  field.craft.x, field.craft.y,
                                  WIDTH, HEIGHT)
        assert distance < CRAFT_SPAWN_SAFE_DISTANCE


class TestSaucerKey:
    def test_a_cheat_saucer_should_be_born_on_the_level_it_appears_on(
            self, game_state):
        # GIVEN a game deep enough for a tougher saucer, THEN the cheat spawn
        # scales with that level rather than handing out a level-1 disc: the
        # only honest way to playtest issue #3 is to fight what the level
        # actually sends:
        field = game_state._field
        game_state.level = 5

        assert spawn_for_key(field, SAUCER_KEY) is True

        assert len(field.ufos) == 1
        assert field.ufos[0].armor == ufo_armor_for_level(5)

    def test_the_saucer_cap_should_hold_against_the_cheat_too(
            self, game_state, fake_ufo):
        # GIVEN the field already at the cap, THEN another press adds nothing
        # and reports the press as handled anyway (the cap is a property of the
        # game, not of whichever code path spawned):
        field = game_state._field
        field.ufos = [fake_ufo(100.0, 100.0) for _ in range(UFO_MAX_ACTIVE)]

        assert spawn_for_key(field, SAUCER_KEY) is True

        assert len(field.ufos) == UFO_MAX_ACTIVE


class TestFuelPodKey:
    def test_the_pod_key_should_spawn_the_pod_it_names(self, game_state,
                                                       fake_app):
        # GIVEN the pod hotkey, THEN one pod appears with the shared spawn cue
        # (sfx/README covers "a powerup icon or fuel pod"), and unlike the
        # saucer it has no cap to respect:
        field = game_state._field

        assert spawn_for_key(field, FUEL_POD_KEY) is True

        assert len(field.fuel_pods) == 1
        assert field.powerups == []
        assert fake_app.sound.played == [SFX_POWERUP_SPAWN]
