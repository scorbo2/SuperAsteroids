"""The TeslaArcs WEAPON class (``weapons/tesla.py``): gates and launches.

The kernel side (press -> one shot, one cue, one arc - see
``test_game_state_weapons.py``) and the pass side (``test_game_state_tesla.py``)
are covered elsewhere. What lives here is the weapon's own contract: the
reload gate that answers a press with True/False, the reload's counting
rules (ACTIVE frames only, and while holstered - issue #2's missile rule,
which tesla adopts verbatim), and the bolt landing on the list it was
handed with its cast-time power on board.
"""

import pytest

from superasteroids.constants import TESLA_LEVEL_SPECS
from superasteroids.weapons import make_weapon
from superasteroids.weapons.tesla import TeslaArcs
from fakes import FakeCraft


def _press(weapon, arcs, craft=None):
    """One press against the CALLER'S in-play list (the kernel's
    _press_target_list is covered in test_game_state_weapons.py, and a
    throwaway list per press would silently discard the bolt the test
    is about, so every sequence keeps ONE list across its presses)."""
    craft = FakeCraft() if craft is None else craft
    return weapon.on_press(craft, arcs), arcs


class TestPressGate:
    def test_a_first_press_should_cast_exactly_one_bolt(self):
        # GIVEN a fresh power-1 tesla weapon, THEN one press activates: True,
        # one bolt in the list it was handed, nothing anywhere else:
        weapon = make_weapon("Tesla arcs", power_level=1)
        arcs = []

        activated, arcs = _press(weapon, arcs)

        assert activated is True
        assert len(arcs) == 1
        assert arcs[0].power_level == 1

    def test_a_second_press_inside_the_reload_should_be_refused(self):
        # GIVEN a weapon that has just cast, THEN every press inside the whole
        # reload window answers False and spawns nothing - a blocked press is
        # not a shot (the game-wide on_press contract):
        weapon = make_weapon("Tesla arcs", power_level=1)
        _targets, reload_frames = TESLA_LEVEL_SPECS[0]
        arcs = []
        _press(weapon, arcs)

        for _ in range(reload_frames - 1):  # update() not run the last time
            weapon.update(space_held=False)
            activated, _arcs = _press(weapon, arcs)
            assert activated is False
            assert len(arcs) == 1

    def test_a_press_on_the_frame_the_reload_ends_should_cast_again(self):
        # GIVEN the same weapon, THEN exactly reload_frames of update() make
        # the next press good: the cadence is the ONLY gate, and its length is
        # the table's number, not a coincidence:
        weapon = make_weapon("Tesla arcs", power_level=1)
        _targets, reload_frames = TESLA_LEVEL_SPECS[0]
        arcs = []
        _press(weapon, arcs)

        for _ in range(reload_frames):
            weapon.update(space_held=False)
        activated, _arcs = _press(weapon, arcs)

        assert activated is True
        assert len(arcs) == 2

    @pytest.mark.parametrize("power", [1, 2, 3, 4, 5])
    def test_each_power_level_should_use_its_own_reload_row(self, power):
        # GIVEN each power level, THEN the reload that arms after the next
        # cast is the table's row for THAT power (a weapon built at power 4
        # that still waited level 1's 90 frames would be invisible to every
        # other test in the game):
        weapon = make_weapon("Tesla arcs", power_level=power)
        expected_reload = TESLA_LEVEL_SPECS[power - 1][1]

        _press(weapon, [])
        # The counter the gate consults is armed to exactly the row's value.
        assert weapon._frames_until_reloaded == expected_reload


class TestReloadKeepsCounting:
    def test_holding_the_bar_should_not_speed_or_block_the_reload(self):
        # GIVEN the bar held (which feeds the CHARGED weapons' drain), THEN
        # the reload still counts one frame per update: a bolt is cast and
        # gone, and the key state is nobody's business afterwards:
        weapon = make_weapon("Tesla arcs", power_level=1)
        _targets, reload_frames = TESLA_LEVEL_SPECS[0]
        _press(weapon, [])

        for _ in range(reload_frames - 1):
            weapon.update(space_held=True)
        assert weapon.reloading is True
        weapon.update(space_held=True)
        assert weapon.reloading is False

    def test_a_holstered_reload_should_keep_counting(self):
        # GIVEN a cast followed only by holstered_update() calls (the player
        # is shooting a different weapon), THEN the reload finishes anyway:
        # freezing it would charge the player for a detour they already paid
        # for - issue #2's rule, inherited from HomingMissiles:
        weapon = make_weapon("Tesla arcs", power_level=1)
        _targets, reload_frames = TESLA_LEVEL_SPECS[0]
        _press(weapon, [])

        for _ in range(reload_frames):
            weapon.holstered_update()

        assert weapon.reloading is False
        activated, arcs = _press(weapon, [])
        assert activated is True
        assert len(arcs) == 1


class TestBoltLaunch:
    def test_the_bolt_should_anchor_on_the_craft_and_its_cast_time_power(
            self):
        # GIVEN a press with the craft at a known spot, THEN the bolt's anchor
        # IS that spot (it never moves afterwards) and its power is the
        # weapon's AT THE CAST - so switching weapons later cannot restock a
        # bolt's target budget or strip its split-bypass perk:
        weapon = make_weapon("Tesla arcs", power_level=3)
        craft = FakeCraft(x=123.0, y=456.0)
        arcs = []

        _press(weapon, arcs, craft=craft)
        weapon.boost()  # a same-type pickup AFTER the cast
        # Wait out cast 1's cadence (the gate is the test above's subject;
        # here it is only the thing that would silently swallow cast 2).
        # Counted off the ARMED value, not the post-boost row's number:
        # boost() lengthens neither wait nor discount - the reload is what
        # the cast armed it to. (And yes, that is a behaviour this careless
        # test nearly coded by accident.)
        for _ in range(weapon._frames_until_reloaded):
            weapon.update(space_held=False)
        activated, _arcs = _press(weapon, arcs, craft=craft)

        assert activated is True
        assert arcs[0].x == 123.0 and arcs[0].y == 456.0
        assert arcs[0].power_level == 3      # cast 1: power 3
        assert arcs[1].power_level == 4      # cast 2: after boost()


class TestClassShape:
    def test_tesla_arcs_should_be_a_plain_weapon(self):
        # GIVEN the class, THEN it is NOT one of the charge holders (its gate
        # is the reload, and ChargedWeapon would hand it a charge bar and a
        # 20-unit press minimum nobody asked for - test_weapon_registry pins
        # the charged SET, this pins WHY tesla is not in it):
        assert issubclass(TeslaArcs, object)
        assert TeslaArcs.CHARGED is False
