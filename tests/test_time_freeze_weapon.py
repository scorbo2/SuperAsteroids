"""The TimeFreezeWeapon WEAPON class (``weapons/time_freeze.py``) - issue #13.

The weapon's half of the freeze is a CHARGE BAR and nothing else: no projectile,
no beam, no world list, no drawing. The stopwatch it spends is
``entities/time_freeze.py`` (``tests/test_time_freeze.py``) and the frame's
gating is ``tests/test_game_state_time_freeze.py``.

What is load-bearing here:

  - the meter IS the cooldown (issue #13's "the weapon needs to be recharged"):
    the bar refills at ``CHARGE_MAX / cooldown_frames``, so "ready" and "the
    cooldown has elapsed" are the same fact read off the HUD's own bar;
  - the press gate is the FULL bar, not the inherited 20% minimum - 20% of a
    cooldown is not "recharged";
  - it never counts as a shot (``COUNTS_AS_SHOT``), which is the ticket's
    "activating the freeze time weapon does not count as a 'shot'";
  - it recharges with SPACE held, which the inherited ChargedWeapon would not;
  - an icon of its own type refills the bar on the spot (``on_pickup``).
"""

import pytest

from superasteroids.constants import (
    FPS,
    TIME_FREEZE_COOLDOWN_BY_LEVEL,
    TIME_FREEZE_FRAMES_BY_LEVEL,
    TIME_FREEZE_LABEL_COLOR,
)
from superasteroids.weapons import ChargedWeapon, TimeFreezeWeapon, Weapon, \
    make_weapon
from fakes import FakeCraft


def _recharged(weapon, frames):
    """Run ``frames`` of per-frame ticks the way the arsenal does."""
    for _ in range(frames):
        weapon.update(space_held=False)


class TestTables:
    def test_the_tables_should_be_the_tickets_numbers_in_seconds(self):
        # GIVEN both per-power tables, THEN each row is the ticket's seconds of
        # freeze behind its seconds of cooldown, at the game's frame rate -
        # asserted once, here, because the numbers ARE the weapon's balance and
        # a retuned row should fail loudly rather than quietly change the game:
        assert TIME_FREEZE_FRAMES_BY_LEVEL == (
            3 * FPS, 4 * FPS, 5 * FPS, 6 * FPS, 8 * FPS)
        assert TIME_FREEZE_COOLDOWN_BY_LEVEL == (
            20 * FPS, 16 * FPS, 12 * FPS, 10 * FPS, 10 * FPS)

    def test_every_cooldown_should_be_longer_than_the_freeze_it_pays_for(self):
        # GIVEN every power level, THEN the bar cannot refill before the freeze
        # it bought has worn off - which is what makes an icon, not time, the
        # way to freeze twice in a row at the same power level:
        for freeze, cooldown in zip(TIME_FREEZE_FRAMES_BY_LEVEL,
                                    TIME_FREEZE_COOLDOWN_BY_LEVEL):
            assert cooldown > freeze

    @pytest.mark.parametrize("power", [1, 2, 3, 4, 5])
    def test_each_power_level_should_read_its_own_row(self, power):
        # GIVEN a weapon built at each power, THEN both numbers come from that
        # row (a weapon at power 4 that still froze for level 1's 3 seconds
        # would be invisible to every other test in the game):
        weapon = make_weapon("Time freeze", power_level=power)

        assert weapon.freeze_frames == TIME_FREEZE_FRAMES_BY_LEVEL[power - 1]
        assert weapon.cooldown_frames == \
            TIME_FREEZE_COOLDOWN_BY_LEVEL[power - 1]


class TestPressGate:
    def test_a_first_press_should_spend_the_whole_bar(self):
        # GIVEN a freshly collected weapon (its bar starts full, like every
        # ChargedWeapon), THEN one press activates and empties it - and puts
        # NOTHING in the world list it was handed, because the freeze's effect
        # is not an object:
        weapon = make_weapon("Time freeze")
        projectiles = []

        activated = weapon.on_press(FakeCraft(), projectiles)

        assert activated is True
        assert weapon.charge == 0.0
        assert projectiles == []

    def test_a_press_on_a_partly_refilled_bar_should_be_refused(self):
        # GIVEN a weapon that is 99% recharged, THEN the press is refused: the
        # inherited ChargedWeapon gate (20 units) would let a player freeze
        # again after a fifth of a cooldown, which is not "recharged":
        weapon = make_weapon("Time freeze")
        _recharged(weapon, 1)
        weapon.charge = weapon.CHARGE_MAX - 1

        assert weapon.on_press(FakeCraft(), []) is False
        assert weapon.charge == weapon.CHARGE_MAX - 1  # and nothing was spent

    @pytest.mark.parametrize("power", [1, 2, 3, 4, 5])
    def test_the_bar_should_be_full_again_in_exactly_the_cooldown(self,
                                                                  power):
        # GIVEN a spent weapon at each power level, THEN the bar is exactly
        # full after its own cooldown and one frame short of it - the meter and
        # the cooldown are one rule, so the HUD's bar is the timer:
        weapon = make_weapon("Time freeze", power_level=power)
        weapon.on_press(FakeCraft(), [])

        _recharged(weapon, weapon.cooldown_frames - 1)
        assert weapon.charge < weapon.CHARGE_MAX
        assert weapon.on_press(FakeCraft(), []) is False

        _recharged(weapon, 1)
        assert weapon.charge == weapon.CHARGE_MAX
        assert weapon.on_press(FakeCraft(), []) is True

    def test_the_bar_should_refill_with_the_fire_key_still_held(self):
        # GIVEN SPACE held down, THEN the bar still refills: the inherited
        # ChargedWeapon stops recharging under a held key (its drain rule), and
        # a weapon with no held-key effect would sit empty for as long as the
        # player rests a finger on the bar:
        weapon = make_weapon("Time freeze")
        weapon.on_press(FakeCraft(), [])

        weapon.update(space_held=True)

        assert weapon.charge == pytest.approx(
            100.0 / weapon.cooldown_frames)

    def test_a_holstered_freeze_should_keep_refilling(self):
        # GIVEN the weapon switched away from mid-cooldown, THEN the bar keeps
        # filling (issue #2's "switching back must never land on a dead meter")
        # and the freeze it started is none of this slot's business:
        weapon = make_weapon("Time freeze")
        weapon.on_press(FakeCraft(), [])

        weapon.holstered_update()

        assert weapon.charge == pytest.approx(
            100.0 / weapon.cooldown_frames)


class TestPickupAndSweep:
    def test_an_icon_of_its_own_type_should_refill_the_bar(self):
        # GIVEN a spent weapon, WHEN its powerup icon reaches the craft, THEN
        # the bar is full on the spot (issue #13 asks for the icon to reset the
        # cooldown) - and the power goes up as well, like every other icon:
        weapon = make_weapon("Time freeze", power_level=2)
        weapon.on_press(FakeCraft(), [])

        weapon.boost()
        weapon.on_pickup()

        assert weapon.charge == weapon.CHARGE_MAX
        assert weapon._frames_recharging == 0  # the count the bar is derived
        assert weapon.power() == 3             # from, refilled with it

    def test_a_level_sweep_should_hand_the_bar_back(self):
        # GIVEN a spent weapon, WHEN the level advances, THEN the inherited
        # ChargedWeapon sweep refills it - the freeze itself is cancelled by the
        # level sweep on the field (asserted in the kernel test), so the bar
        # coming back is not a way to keep a stopped world alive:
        weapon = make_weapon("Time freeze")
        weapon.on_press(FakeCraft(), [])

        weapon.reset_active()

        assert weapon.charge == weapon.CHARGE_MAX
        # The sweep refills the bar, so it owes the frame count that derives it
        # a reset too: the two fields are one fact and they move together, or
        # the next freeze's bar starts out already part-way down.
        assert weapon._frames_recharging == 0
        weapon.on_press(FakeCraft(), [])
        _recharged(weapon, weapon.cooldown_frames)
        assert weapon.charge == weapon.CHARGE_MAX


class TestIdentity:
    def test_the_freeze_should_be_the_one_weapon_that_is_not_a_shot(self):
        # GIVEN the class flag the kernel's press routing reads, THEN it is
        # False here and True on the base class - so an eighth weapon added
        # later counts as a shot by default and only this one opts out:
        assert TimeFreezeWeapon.COUNTS_AS_SHOT is False
        assert Weapon.COUNTS_AS_SHOT is True

    def test_it_should_be_a_charged_weapon_with_its_own_colour_and_name(self):
        # GIVEN the catalogue's two questions about a type (does it own a bar,
        # what does it print), THEN the answers are "yes" and the cyan the drop
        # table paints its icon with - a mismatch would print one thing and
        # drop another:
        assert issubclass(TimeFreezeWeapon, ChargedWeapon)
        assert TimeFreezeWeapon.NAME == "Time freeze"
        assert TimeFreezeWeapon.LABEL_COLOR == TIME_FREEZE_LABEL_COLOR

    def test_nothing_here_should_drain(self):
        # GIVEN the abstract drain the base class declares, THEN this weapon
        # answers zero rather than raising: there is no firing state and no
        # held key, so a caller that asks must not get a NotImplementedError:
        assert make_weapon("Time freeze").drain_rate == 0.0

    def test_the_meter_should_answer_its_own_recharge_rate(self):
        # GIVEN the other half of that abstract pair - which the base class
        # DOES answer with NotImplementedError - THEN the freeze derives a
        # rate from its cooldown instead of waiting to blow up the first time
        # a HUD asks a charged weapon how fast it refills. Nothing adds this
        # per frame (update counts frames and divides once); it exists so the
        # inherited API is answered rather than ducked:
        weapon = make_weapon("Time freeze", power_level=3)

        assert weapon.recharge_rate == pytest.approx(
            weapon.CHARGE_MAX / weapon.cooldown_frames)
