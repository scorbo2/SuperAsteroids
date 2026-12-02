"""The test suite's own arsenal helper, `tests/weapon_setup.py`.

Meta on purpose. `equip()` is the seam dozens of white-box tests reach through
to arm a weapon, and it feeds a weapon up to the requested power level by
calling `Weapon.boost()` in a loop. `boost()` clamps at `MAX_WEAPON_POWER`, and
`Weapon.power()` reports that same clamp - so the loop's exit condition,
`power() < requested`, can never be satisfied once the two meet. PR #5's Copilot
review found exactly that: a test asking for `power_level=6` would spin forever
(verified locally - the replica hit two million iterations with the condition
still true, and the first, more optimistic reproduction needed a `kill -9`,
because SDL installs a SIGTERM handler and `timeout` is a polite suggestion
to it).

A test helper may fail an assertion. It may not eat a CI runner. Every test
here therefore runs under the `boost_cap` fixture, so a regression in the
helper's bounds fails loudly instead of hanging.
"""

import pytest

from superasteroids.constants import MAX_WEAPON_POWER
from superasteroids.weapons.base import Weapon
from weapon_setup import equip


@pytest.fixture
def boost_cap(monkeypatch):
    """Record every `Weapon.boost()` call, and refuse to loop forever.

    Returns the recorded power levels, so a test can assert the top-up never
    even started. The cap is one boost more than a level-1 weapon needs to
    reach the top, so a legitimate `equip` cannot trip it by accident.
    """
    calls = []
    original_boost = Weapon.boost

    def counted_boost(weapon):
        calls.append(weapon.power())
        if len(calls) > MAX_WEAPON_POWER + 1:
            raise AssertionError(
                f"equip() called boost() {len(calls)} times: the top-up loop "
                f"is unbounded again, and this test would otherwise never end")
        original_boost(weapon)

    monkeypatch.setattr(Weapon, "boost", counted_boost)
    return calls


class TestEquip:
    def test_equip_with_a_power_level_above_the_game_cap_should_raise_not_spin(
            self, game_state, boost_cap):
        # GIVEN the helper asked for a power level the game cannot build (there
        # is no level 6 of anything - MAX_WEAPON_POWER is five), THEN it refuses
        # the request as a broken test rather than returning a weapon that
        # quietly is not the one the test asked for, THEN it never enters the
        # top-up loop at all (which is the difference between a red test and a
        # hung one):
        with pytest.raises(ValueError, match="has no power level 6"):
            equip(game_state, "Cannon", power_level=MAX_WEAPON_POWER + 1)
        assert boost_cap == []

    def test_equip_with_a_power_level_of_zero_should_raise(self, game_state,
                                                           boost_cap):
        # GIVEN a nonsense level at the other end of the range (weapons start at
        # 1), THEN the same refusal, rather than a silently level-1 weapon:
        with pytest.raises(ValueError, match="has no power level 0"):
            equip(game_state, "Laser", power_level=0)
        assert boost_cap == []

    def test_equip_with_a_negative_power_level_should_raise(self, game_state,
                                                            boost_cap):
        # GIVEN a level below zero, THEN the refusal names the level it was
        # handed rather than crashing inside the arsenal:
        with pytest.raises(ValueError, match="has no power level -3"):
            equip(game_state, "Cannon", power_level=-3)
        assert boost_cap == []

    def test_equip_with_the_top_power_level_should_boost_up_to_it_and_stop(
            self, game_state, boost_cap):
        # GIVEN the highest level the game has, THEN the loop lands exactly
        # there and quits - four boosts from the starting level 1, never a fifth
        # (the cap fixture is what makes "quits" provable):
        weapon = equip(game_state, "Cannon", power_level=MAX_WEAPON_POWER)
        assert weapon.power() == MAX_WEAPON_POWER
        assert boost_cap == [1, 2, 3, 4]

    def test_equip_with_a_level_the_weapon_already_has_should_touch_nothing(
            self, game_state, boost_cap):
        # GIVEN a weapon equipped at 3 twice over, THEN the second call neither
        # promotes nor demotes it (the game can only ever raise a power level,
        # and a helper that handed a test an extra level would be a lie):
        first = equip(game_state, "Shield", power_level=3)
        del boost_cap[:]
        second = equip(game_state, "Shield", power_level=3)
        assert second is first
        assert second.power() == 3
        assert boost_cap == []

    def test_equip_should_return_the_arsenals_own_instance(self, game_state):
        # GIVEN a weapon armed through the helper, THEN the arsenal holds that
        # exact object, so a test may keep poking its charge and firing flags:
        weapon = equip(game_state, "Gravity wells", power_level=2)
        slot = game_state._arsenal.names.index("Gravity wells")
        assert game_state._arsenal.slot(slot) is weapon
        assert game_state._arsenal.active is weapon
