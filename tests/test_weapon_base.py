"""The weapon base classes: power levels and the shared charge machine.

Spec: SuperAsteroids2.md -> "Weapons" (activation rules, the 100-unit charge,
the "cannot activate below 20" rule, and the "keep draining until release"
rule for a beam that ended early). The six concrete weapons inherit this and
only add ballistics, so the state machine is tested here ONCE rather than six
times over.
"""

import pytest

from superasteroids.constants import (
    MAX_WEAPON_POWER,
    WEAPON_CHARGE_MAX,
    WEAPON_MIN_ACTIVATE_CHARGE,
)
from superasteroids.weapons.base import ChargedWeapon, Weapon


class _Simple(Weapon):
    """A weapon that adds nothing: lets the base contract be read on its own."""


class _Charged(ChargedWeapon):
    """Charged behaviour with round numbers, so the drain/recharge frames are
    countable on your fingers instead of cross-checked against a table."""

    NAME = "Test charge"

    @property
    def drain_rate(self):
        return 10.0

    @property
    def recharge_rate(self):
        return 5.0


# ------------------------------------------------------------- power levels

class TestWeaponPowerLevel:
    def test_should_report_a_power_of_one_by_default(self):
        assert _Simple().power() == 1

    @pytest.mark.parametrize("stored, expected", [
        (-5, 1), (0, 1), (1, 1), (3, 3), (5, 5), (6, MAX_WEAPON_POWER),
        (99, MAX_WEAPON_POWER),
    ])
    def test_power_should_be_clamped_into_the_table_band(self, stored,
                                                        expected):
        # GIVEN a weapon whose stored level has been corrupted by a bad
        # pickup, a bad save, or a future tuning change, THEN ``power()`` can
        # never hand a caller an index outside the per-level spec tuples:
        weapon = _Simple()
        weapon.power_level = stored
        assert weapon.power() == expected

    @pytest.mark.parametrize("power", range(1, MAX_WEAPON_POWER + 1))
    def test_index_should_be_the_zero_based_table_row(self, power):
        assert _Simple(power).index() == power - 1

    def test_boost_should_raise_the_power_by_one(self):
        weapon = _Simple(2)
        weapon.boost()
        assert weapon.power() == 3

    def test_boost_should_stop_at_the_top_power_level(self):
        # GIVEN the spec's "power +1, capped" rule (the cap is MAX_WEAPON_POWER
        # now that the game has five levels, not the three the original spec
        # described), THEN spamming boosts cannot walk off the table:
        weapon = _Simple(MAX_WEAPON_POWER)
        for _ in range(10):
            weapon.boost()
        assert weapon.power() == MAX_WEAPON_POWER

    def test_a_plain_weapon_should_never_fire_on_its_own(self):
        # GIVEN the base contract (``on_press`` returns True ONLY for a
        # successful activation, and the game state scores exactly one shot
        # per True), THEN the default is "nothing happened":
        assert _Simple().on_press(object(), []) is False
        assert _Simple().update(space_held=True) is None
        assert _Simple().reset_active() is None


# ------------------------------------------------------- charge: activation

class TestChargedActivation:
    def test_should_start_fully_charged_and_idle(self):
        weapon = _Charged()
        assert weapon.charge == pytest.approx(float(WEAPON_CHARGE_MAX))
        assert weapon.firing is False

    def test_a_press_should_activate_and_count_as_the_one_shot(self):
        # GIVEN a ready charged weapon, THEN one press fires (the game state
        # turns that True into exactly one recorded shot and one SFX):
        weapon = _Charged()
        assert weapon.on_press(object(), []) is True
        assert weapon.firing is True

    def test_a_second_press_while_firing_should_be_blocked(self):
        # GIVEN a firing weapon, THEN hammering the bar adds nothing - no
        # second activation, and therefore no second "shot fired":
        weapon = _Charged()
        weapon.on_press(object(), [])
        assert weapon.on_press(object(), []) is False

    def test_a_press_below_the_minimum_charge_should_be_blocked(self):
        # GIVEN the spec's 20-unit floor, THEN a weapon that is too dim to
        # fire cannot be forced to, and its charge is untouched:
        weapon = _Charged()
        weapon.charge = WEAPON_MIN_ACTIVATE_CHARGE - 0.5
        assert weapon.on_press(object(), []) is False
        assert weapon.firing is False
        assert weapon.charge == pytest.approx(WEAPON_MIN_ACTIVATE_CHARGE - 0.5)

    def test_a_press_at_exactly_the_minimum_should_be_allowed(self):
        # GIVEN the boundary is "blocked BELOW 20" (inclusive at 20), so a
        # player who waits for exactly the threshold is not cheated:
        weapon = _Charged()
        weapon.charge = WEAPON_MIN_ACTIVATE_CHARGE
        assert weapon.on_press(object(), []) is True


# ---------------------------------------------------------- charge: draining

class TestChargedDraining:
    def test_should_drain_every_frame_the_bar_is_held(self):
        weapon = _Charged()
        weapon.on_press(object(), [])
        for expected in (90.0, 80.0, 70.0):
            weapon.update(space_held=True)
            assert weapon.charge == pytest.approx(expected)
        assert weapon.firing is True

    def test_should_stop_firing_when_the_charge_runs_out(self):
        # GIVEN a weapon with one frame of charge left, THEN that frame drains
        # it and ends the effect, marking it "spent" (which keeps the drain
        # going but blocks a re-activation until the bar is released):
        weapon = _Charged()
        weapon.on_press(object(), [])
        weapon.charge = weapon.drain_rate
        weapon.update(space_held=True)
        assert weapon.charge == pytest.approx(0.0)
        assert weapon.firing is False
        weapon.update(space_held=True)
        assert weapon.charge == pytest.approx(0.0)

    def test_a_hit_ended_effect_should_keep_draining_under_a_held_bar(self):
        # GIVEN the laser's "consumed by the first impact" rule (modelled here
        # by deactivate_after_hit), THEN the charge keeps falling while the
        # player's finger is still down, and the weapon cannot be re-fired
        # until they release (spec: Weapons -> Laser):
        weapon = _Charged()
        weapon.on_press(object(), [])
        weapon.deactivate_after_hit()
        assert weapon.firing is False

        weapon.update(space_held=True)
        assert weapon.charge == pytest.approx(90.0)
        assert weapon.on_press(object(), []) is False

    def test_a_blocked_press_should_neither_drain_nor_recharge(self):
        # GIVEN a held bar, a weapon that is NOT firing and NOT spent (i.e.
        # the player pressed again too early), THEN the charge is frozen:
        # recharging while the bar is down would let a player refill by
        # holding the fire key (spec: "cannot activate below 20"):
        weapon = _Charged()
        weapon.charge = 50.0
        weapon.update(space_held=True)
        assert weapon.charge == pytest.approx(50.0)

    def test_charge_should_never_go_negative_under_endless_drain(self):
        weapon = _Charged()
        weapon.on_press(object(), [])
        for _ in range(200):
            weapon.update(space_held=True)
        assert weapon.charge == pytest.approx(0.0)


# -------------------------------------------------------- charge: recovering

class TestChargedRecovery:
    def test_releasing_the_bar_should_end_the_effect_and_recharge(self):
        weapon = _Charged()
        weapon.on_press(object(), [])
        weapon.update(space_held=True)
        weapon.update(space_held=False)
        assert weapon.firing is False
        assert weapon.charge == pytest.approx(95.0)

    def test_release_should_clear_the_spent_flag_and_allow_a_fresh_press(
            self):
        # GIVEN a beam that was consumed by a hit, THEN lifting the finger is
        # the ONLY way to re-arm it, and the very next press works (spec: the
        # player "has to reactivate it manually"):
        weapon = _Charged()
        weapon.on_press(object(), [])
        weapon.deactivate_after_hit()
        assert weapon.on_press(object(), []) is False

        weapon.update(space_held=False)
        assert weapon.on_press(object(), []) is True

    def test_charge_should_never_exceed_the_maximum(self):
        weapon = _Charged()
        weapon.charge = 99.0
        for _ in range(50):
            weapon.update(space_held=False)
        assert weapon.charge == pytest.approx(float(WEAPON_CHARGE_MAX))

    def test_recharge_should_resume_from_wherever_the_drain_left_it(self):
        weapon = _Charged()
        weapon.on_press(object(), [])
        for _ in range(5):
            weapon.update(space_held=True)  # 100 - 50
        for _ in range(2):
            weapon.update(space_held=False)  # +10
        assert weapon.charge == pytest.approx(60.0)


# --------------------------------------------------------- level-end sweep

class TestChargedLevelSweep:
    def test_reset_active_should_deactivate_and_restore_full_charge(self):
        # GIVEN a half-drained weapon mid-fire, THEN the level-advance sweep
        # leaves it idle AND fully charged (spec: an active laser/shield
        # deactivates at level end with its charge restored):
        weapon = _Charged()
        weapon.on_press(object(), [])
        for _ in range(4):
            weapon.update(space_held=True)
        weapon.reset_active()
        assert weapon.firing is False
        assert weapon.charge == pytest.approx(float(WEAPON_CHARGE_MAX))

    def test_reset_active_should_clear_the_spent_flag_too(self):
        # GIVEN a spent-but-still-held weapon, THEN the sweep must also clear
        # the spent flag: a weapon left "spent" across a level boundary could
        # never be re-armed, because the new level's first press would be
        # blocked and no KEYUP would ever arrive:
        weapon = _Charged()
        weapon.on_press(object(), [])
        weapon.deactivate_after_hit()
        weapon.reset_active()
        assert weapon.on_press(object(), []) is True

    def test_reset_active_should_survive_being_called_on_an_idle_weapon(self):
        # GIVEN the sweep runs every level whether or not anything was firing,
        # THEN it is idempotent:
        weapon = _Charged()
        weapon.reset_active()
        weapon.reset_active()
        assert weapon.charge == pytest.approx(float(WEAPON_CHARGE_MAX))
