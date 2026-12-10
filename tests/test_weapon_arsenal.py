"""The weapon arsenal: slots, hotkey selection, and what a powerup costs.

Issue #2's rules live here (see weapons/arsenal.py), and they are the rules a
player argues with the game about:

  * an icon you pick up by accident can never cost you a weapon or a power
    level you already earned;
  * a new type arrives at power 1 in its OWN slot and goes into hand;
  * a hotkey for a slot you have not earned does nothing at all;
  * only one weapon is in hand, and putting one down ends its effect but keeps
    its charge, and holstering is where the recharge happens.

The slot ORDER is the powerup drop table's, so the hotkey assertions below read
the same table rather than hard-coding "Cannon is 1" - except in one place,
where the point of the test is that the numbering did NOT move.
"""

import pytest

from fakes import FakeCraft
from superasteroids.constants import MAX_WEAPON_POWER
from superasteroids.weapons import (
    DEFAULT_WEAPON_NAME,
    WEAPON_TYPES,
    WeaponArsenal,
    weapon_is_charged,
)


def _arsenal():
    return WeaponArsenal(WEAPON_TYPES, DEFAULT_WEAPON_NAME)


def _laser(arsenal):
    """A laser in hand, mid-beam, at a third of its charge."""
    laser = arsenal.acquire("Laser")
    laser.firing = True
    laser.charge = laser.CHARGE_MAX / 3
    return laser


# ------------------------------------------------------------- construction

class TestConstruction:
    def test_a_fresh_arsenal_should_hold_only_the_default_weapon(self):
        # GIVEN a brand-new game, THEN exactly one slot is filled - the cannon,
        # at power 1 - and it is the one in hand (spec: Powerups):
        arsenal = _arsenal()
        assert arsenal.slot_count == len(WEAPON_TYPES)
        assert [arsenal.slot(index) is not None
                for index in range(arsenal.slot_count)] == [
                    True] + [False] * (len(WEAPON_TYPES) - 1)
        assert arsenal.active.NAME == "Cannon"
        assert arsenal.active.power() == 1
        assert arsenal.active_index == WEAPON_TYPES.index("Cannon")

    def test_the_slot_order_should_be_the_powerup_drop_tables(self):
        # GIVEN the arsenal's slot order, THEN it IS the drop table's order:
        # one weapon type means one row, one hotkey, and one icon type, and
        # this is the seam that keeps those three from drifting apart:
        assert _arsenal().names == WEAPON_TYPES

    def test_the_hotkey_numbering_should_not_move(self):
        # GIVEN the shipped eight weapons, THEN the number keys a player
        # learns are 1 Cannon, 2 Laser, 3 Shield, 4 Mines, 5 Wells, 6
        # Missiles, 7 Tesla arcs, 8 Time freeze (issue #2's list, spelled out;
        # the eighth row is the reserved digit 8 finally spent). A reorder
        # would be a silent control change:
        assert [f"{index + 1} {name}"
                for index, name in enumerate(WEAPON_TYPES)] == [
                    "1 Cannon",
                    "2 Laser",
                    "3 Shield",
                    "4 Shrapnel mines",
                    "5 Gravity wells",
                    "6 Homing missiles",
                    "7 Tesla arcs",
                    "8 Time freeze",
                ]

    @pytest.mark.parametrize("names, starting", [
        ((), "Cannon"),
        (WEAPON_TYPES, "Not A Weapon"),
    ])
    def test_constructing_should_reject_an_arsenal_it_could_not_fill(
            self, names, starting):
        # GIVEN a slot list with no room for the starting weapon (or no slots at
        # all), THEN construction raises rather than building an arsenal whose
        # ``active`` would be None mid-game:
        with pytest.raises(ValueError):
            WeaponArsenal(names, starting)


# ------------------------------------------------------------------- cheating

class TestGrantAll:
    """``grant_all`` - issue #20's ``--cheat``, which is the only thing in the
    game that calls it. The point of these tests is the point of the method:
    a cheated rack is an ordinary rack, so every ordinary arsenal rule has to
    still hold on it."""

    def test_grant_all_should_fill_every_slot_with_its_own_type_at_the_level(
            self):
        # GIVEN a fresh arsenal asked for the whole rack at max power,
        # THEN each slot holds ITS OWN type (the hotkey order intact) at that
        # level, with no gaps:
        arsenal = _arsenal()

        arsenal.grant_all(MAX_WEAPON_POWER)

        assert [arsenal.slot(index).NAME
                for index in range(arsenal.slot_count)] == list(WEAPON_TYPES)
        assert [arsenal.slot(index).power()
                for index in range(arsenal.slot_count)] == [
                    MAX_WEAPON_POWER] * len(WEAPON_TYPES)

    def test_grant_all_should_leave_the_starting_weapon_in_hand(self):
        # GIVEN the same cheat, THEN the weapon in hand is still the default:
        # handing out hardware is not drawing it, and a cheat that switched
        # hands would be a run that starts holding something the player never
        # pressed for:
        arsenal = _arsenal()

        arsenal.grant_all(MAX_WEAPON_POWER)

        assert arsenal.active.NAME == DEFAULT_WEAPON_NAME
        assert arsenal.active_index == WEAPON_TYPES.index(DEFAULT_WEAPON_NAME)

    def test_grant_all_should_already_be_able_to_cycle(self):
        # GIVEN a cheated arsenal, THEN TAB walks the whole ring of eight
        # (the cycle skips unearned slots, and after the cheat there are none -
        # proof the slots are real weapons rather than a HUD-side lie):
        arsenal = _arsenal()
        arsenal.grant_all(MAX_WEAPON_POWER)

        names = [arsenal.active.NAME]
        for _ in range(len(WEAPON_TYPES) - 1):
            arsenal.cycle_forward()
            names.append(arsenal.active.NAME)

        assert sorted(names) == sorted(WEAPON_TYPES)

    def test_grant_all_should_only_ever_raise_a_slots_power(self):
        # GIVEN a rack already at max, WHEN a SMALLER grant is asked for,
        # THEN nothing comes back down: ``acquire``'s "an icon is never a
        # punishment" rule applies to a cheat too, so calling the grant twice
        # (or after some honest pickups) can never lose a level:
        arsenal = _arsenal()
        arsenal.grant_all(MAX_WEAPON_POWER)
        before = [arsenal.slot(index).power()
                  for index in range(arsenal.slot_count)]

        arsenal.grant_all(2)

        assert [arsenal.slot(index).power()
                for index in range(arsenal.slot_count)] == before

    def test_grant_all_should_clamp_at_the_top_power_instead_of_spinning(
            self):
        # GIVEN a level the game cannot build, THEN the top-up stops at
        # MAX_WEAPON_POWER. ``boost`` clamps there, so an exit condition keyed
        # only on the REQUEST would never terminate (the trap
        # tests/weapon_setup.py documents): this test is that tripwire, and it
        # passing at all is the assertion:
        arsenal = _arsenal()

        arsenal.grant_all(MAX_WEAPON_POWER + 5)

        assert arsenal.active.power() == MAX_WEAPON_POWER

    def test_a_granted_charged_weapon_should_arrive_with_a_full_meter(self):
        # GIVEN a cheated laser, THEN it is a freshly built weapon (full
        # charge), which is the whole point of building slots through the
        # catalogue's factory instead of hand-rolling them here:
        arsenal = _arsenal()
        arsenal.grant_all(MAX_WEAPON_POWER)

        laser = arsenal.slot(WEAPON_TYPES.index("Laser"))

        assert laser.CHARGED is True
        assert laser.charge == laser.CHARGE_MAX


# ------------------------------------------------------------------ selecting

class TestSelection:
    def test_selecting_an_earned_slot_should_put_it_in_hand(self):
        # GIVEN both the cannon and a laser earned, THEN selecting the laser's
        # slot makes it active, and the cannon keeps its slot and power:
        arsenal = _arsenal()
        cannon = arsenal.active
        laser = arsenal.acquire("Laser")
        arsenal.select(WEAPON_TYPES.index("Cannon"))
        assert arsenal.active is cannon
        arsenal.select(WEAPON_TYPES.index("Laser"))
        assert arsenal.active is laser
        assert cannon.power() == 1

    @pytest.mark.parametrize("slot", [
        -1, WEAPON_TYPES.index("Shield"), 99, 999,
    ])
    def test_selecting_a_slot_that_is_not_earned_should_change_nothing(
            self, slot):
        # GIVEN a hotkey pressed for a slot that was never earned (or an index
        # off either end of the arsenal), THEN the selection is refused: nothing
        # is in hand but what already was, and the press cannot even holster the
        # weapon that was firing:
        arsenal = _arsenal()
        laser = _laser(arsenal)
        before = arsenal.active
        slot_before = arsenal.active_index

        assert arsenal.select(slot) is None
        assert arsenal.active is before
        assert arsenal.active_index == slot_before
        assert arsenal.active is laser
        assert laser.firing is True

    def test_selecting_the_slot_already_in_hand_should_not_interrupt_it(self):
        # GIVEN the laser mid-beam and its OWN hotkey pressed again, THEN the
        # beam survives: re-selecting what you hold is a no-op, not a way to
        # cancel your own shot:
        arsenal = _arsenal()
        laser = _laser(arsenal)

        arsenal.select(arsenal.active_index)
        assert arsenal.active is laser
        assert laser.firing is True

    def test_putting_a_weapon_down_should_end_its_effect_and_keep_its_charge(
            self):
        # GIVEN a laser mid-beam at a third of its charge, THEN switching away
        # ends the beam (it must never linger as an invisible/live effect) but
        # leaves the charge exactly where it was: switching away and back is not
        # a refill trick:
        arsenal = _arsenal()
        laser = _laser(arsenal)
        charge_before = laser.charge

        arsenal.select(WEAPON_TYPES.index("Cannon"))
        assert laser.firing is False
        assert laser.charge == pytest.approx(charge_before)

    def test_the_arsenal_should_always_have_a_weapon_in_hand(self):
        # GIVEN every weapon earned and then shuffled through, THEN ``active``
        # is never None and no slot is ever emptied - an earned weapon cannot be
        # given away, only set down (issue #2):
        arsenal = _arsenal()
        for name in WEAPON_TYPES:
            arsenal.acquire(name)
        for slot in range(arsenal.slot_count):
            assert arsenal.select(slot) is not None
            assert arsenal.active is arsenal.slot(slot)
        assert all(arsenal.slot(slot) is not None
                   for slot in range(arsenal.slot_count))


# ------------------------------------------------------------------ acquiring

class TestCycling:
    """issue #6's TAB rule: the next EARNED slot comes to hand, wrapping (and
    Shift+TAB's mirror: the previous one)."""

    def test_cycling_should_walk_the_earned_slots_in_order_and_wrap(self):
        # GIVEN cannon, laser and shield earned and the cannon in hand, THEN
        # repeated cycles walk the slot order and wrap back to the start:
        arsenal = _arsenal()
        arsenal.acquire("Laser")
        arsenal.acquire("Shield")
        arsenal.select(0)
        in_hand = []
        for _ in range(4):
            weapon = arsenal.cycle_forward()
            in_hand.append(arsenal.active.NAME)
            assert weapon is arsenal.active
        assert in_hand == ["Laser", "Shield", "Cannon", "Laser"]

    def test_cycling_should_skip_slots_the_craft_never_earned(self):
        # GIVEN an arsenal holding only the cannon and the shield (the middle
        # slots never found), THEN the cycle steps straight from one to the
        # other - an unearned slot is skipped, never landed on, which is what
        # keeps TAB from ever being the "harmless miss" a number key can be:
        arsenal = _arsenal()
        arsenal.acquire("Shield")
        arsenal.select(0)
        weapon = arsenal.cycle_forward()
        assert weapon is arsenal.active
        assert arsenal.active.NAME == "Shield"
        assert arsenal.active_index == WEAPON_TYPES.index("Shield")
        assert arsenal.cycle_forward().NAME == "Cannon"

    def test_cycling_an_arsenal_of_one_should_do_nothing_at_all(self):
        # GIVEN a fresh game (only the starting cannon), THEN the cycle
        # refuses: nothing moved, nothing changed, and the answer is None -
        # the no-op the issue #6 proposal promises, not a wrap to itself:
        arsenal = _arsenal()
        cannon = arsenal.active
        assert arsenal.cycle_forward() is None
        assert arsenal.active is cannon
        assert arsenal.active_index == WEAPON_TYPES.index("Cannon")

    def test_cycling_backwards_should_walk_the_earned_slots_and_wrap(self):
        # GIVEN cannon, laser and shield earned and the cannon in hand, THEN
        # repeated reverse cycles walk the slot order BACKWARDS and wrap past
        # the first earned slot to the last one - the same ring the forward
        # cycle walks, just entered the other end:
        arsenal = _arsenal()
        arsenal.acquire("Laser")
        arsenal.acquire("Shield")
        arsenal.select(0)
        in_hand = []
        for _ in range(4):
            weapon = arsenal.cycle_backward()
            in_hand.append(arsenal.active.NAME)
            assert weapon is arsenal.active
        assert in_hand == ["Shield", "Laser", "Cannon", "Shield"]

    def test_cycling_backwards_should_skip_slots_the_craft_never_earned(
            self):
        # GIVEN an arsenal holding only the cannon and the shield, THEN the
        # reverse cycle steps straight from the cannon to the shield over the
        # six unearned slots between them - the skip rule is the same in both
        # directions, so a reverse cycle is never the "miss" a digit can be:
        arsenal = _arsenal()
        arsenal.acquire("Shield")
        arsenal.select(0)
        weapon = arsenal.cycle_backward()
        assert weapon is arsenal.active
        assert arsenal.active.NAME == "Shield"
        assert arsenal.active_index == WEAPON_TYPES.index("Shield")
        assert arsenal.cycle_backward().NAME == "Cannon"

    def test_cycling_backwards_an_arsenal_of_one_should_do_nothing(self):
        # GIVEN a fresh game (only the starting cannon), THEN the reverse
        # cycle refuses exactly like the forward one: no wrap to itself, and
        # the answer is None:
        arsenal = _arsenal()
        cannon = arsenal.active
        assert arsenal.cycle_backward() is None
        assert arsenal.active is cannon
        assert arsenal.active_index == WEAPON_TYPES.index("Cannon")

    def test_a_step_and_its_reverse_should_preserve_the_weapon_instance(
            self):
        # GIVEN a partially charged laser, THEN cycling away and straight back
        # returns the SAME object at the SAME charge - the reverse cycle walks
        # the slot list, it never rebuilds a weapon (which would hand out a
        # full meter for the trouble of pressing a key twice):
        arsenal = _arsenal()
        laser = _laser(arsenal)
        laser.charge = laser.CHARGE_MAX / 3
        charge = laser.charge

        arsenal.cycle_backward()
        arsenal.cycle_forward()
        assert arsenal.active is laser
        assert laser.charge == pytest.approx(charge)

    def test_both_cycle_directions_should_visit_the_same_slots(self):
        # GIVEN an arbitrary spread of earned slots, THEN the two directions
        # are inverses: forward-then-backward from any earned slot is that
        # same slot again, which is the property a player paging an arsenal
        # "by feel" is relying on:
        arsenal = _arsenal()
        for name in ("Shield", "Homing missiles", "Tesla arcs"):
            arsenal.acquire(name)
        earned = [index for index, name in enumerate(arsenal.names)
                  if arsenal.slot(index) is not None]
        for index in earned:
            arsenal.select(index)
            arsenal.cycle_forward()
            arsenal.cycle_backward()
            assert arsenal.active_index == index, arsenal.names[index]

    def test_cycling_should_cost_no_power_no_charge_and_no_firing(self):
        # GIVEN a laser mid-beam at partial charge and a holstered charged
        # shield, THEN cycling the shield to hand puts the beam down with its
        # charge kept (the same holster contract a hotkey switch honours) and
        # touches nobody's power level:
        arsenal = _arsenal()
        laser = _laser(arsenal)
        shield = arsenal.acquire("Shield")
        shield_charge = shield.charge
        arsenal.select(WEAPON_TYPES.index("Laser"))
        laser.charge = laser.CHARGE_MAX / 3
        laser.firing = True
        laser_charge = laser.charge

        arsenal.cycle_forward()
        assert arsenal.active is shield
        assert laser.firing is False
        assert laser.charge == pytest.approx(laser_charge)
        assert shield.charge == pytest.approx(shield_charge)
        assert laser.power() == shield.power() == 1


class TestAcquiring:
    def test_a_new_type_should_fill_its_own_slot_at_power_one(self):
        # GIVEN a fresh arsenal and a gravity-well icon, THEN the well slot (not
        # the first free slot, and not the cannon) holds a power-1 well, in hand:
        arsenal = _arsenal()
        well = arsenal.acquire("Gravity wells")
        assert arsenal.slot(WEAPON_TYPES.index("Gravity wells")) is well
        assert well.power() == 1
        assert arsenal.active is well

    def test_a_new_type_should_never_cost_an_earned_one(self):
        # GIVEN a power-5 cannon and a shield icon, THEN the shield arrives at
        # power 1 AND the cannon is still there at power 5. This is the whole
        # complaint issue #2 was written about:
        arsenal = _arsenal()
        cannon = arsenal.acquire("Cannon")
        for _ in range(MAX_WEAPON_POWER - 1):
            cannon.boost()
        assert cannon.power() == MAX_WEAPON_POWER

        shield = arsenal.acquire("Shield")
        assert shield.power() == 1
        assert arsenal.slot(WEAPON_TYPES.index("Cannon")) is cannon
        assert cannon.power() == MAX_WEAPON_POWER

    def test_a_repeat_type_should_boost_its_slot_in_place(self):
        # GIVEN an earned laser and a second laser icon, THEN the SAME instance
        # gains a power level - the object identity matters because a charged
        # weapon's remaining charge lives on the instance, and replacing it
        # would refill the meter for free (spec: same type = power +1):
        arsenal = _arsenal()
        laser = arsenal.acquire("Laser")
        laser.charge = 40.0

        boosted = arsenal.acquire("Laser")
        assert boosted is laser
        assert laser.power() == 2
        assert laser.charge == pytest.approx(40.0)

    def test_a_repeat_type_should_not_boost_any_other_slot(self):
        # GIVEN three earned weapons at level 1 and a third cannon icon, THEN
        # only the cannon moved (2 -> 3) - a pickup never ripples sideways:
        arsenal = _arsenal()
        cannon = arsenal.acquire("Cannon")
        laser = arsenal.acquire("Laser")
        shield = arsenal.acquire("Shield")
        arsenal.acquire("Cannon")

        assert cannon.power() == 3
        assert laser.power() == 1
        assert shield.power() == 1

    def test_a_top_power_icon_should_waste_itself_like_any_top_power_pickup(
            self):
        # GIVEN a weapon already at MAX_WEAPON_POWER and one more icon of it,
        # THEN the power stays capped and the weapon is still in hand (spec:
        # five levels, no sixth):
        arsenal = _arsenal()
        cannon = arsenal.acquire("Cannon")
        for _ in range(MAX_WEAPON_POWER):
            arsenal.acquire("Cannon")
        assert cannon.power() == MAX_WEAPON_POWER
        assert arsenal.active is cannon

    def test_an_icon_with_no_slot_should_boost_the_weapon_in_hand(self):
        # GIVEN an icon type the arsenal has no slot for (only reachable when
        # the drop table and the catalogue stop agreeing), THEN nothing raises
        # mid-game and the weapon in hand simply gains the level:
        arsenal = _arsenal()
        cannon = arsenal.active

        assert arsenal.acquire("Flamethrower") is cannon
        assert cannon.power() == 2


# --------------------------------------------------------------- frame ticks

class TestHolsterAndRecharge:
    def test_only_the_weapon_in_hand_should_be_able_to_fire(self):
        # GIVEN the laser holstered under a held space bar, THEN its update
        # never runs: a weapon that is not in hand cannot arm a beam, so the
        # press routing (which only ever asks the weapon in hand) is the only
        # way to start an effect:
        arsenal = _arsenal()
        laser = arsenal.acquire("Laser")
        arsenal.select(WEAPON_TYPES.index("Cannon"))

        for _ in range(10):
            arsenal.update(space_held=True)
        assert laser.firing is False

    def test_a_holstered_weapon_should_recharge_while_set_down(self):
        # GIVEN a drained laser set down for five frames, THEN its meter came
        # back by its own recharge rate per frame - switching BACK to a weapon
        # should never land on the dead meter you left it on:
        arsenal = _arsenal()
        laser = _laser(arsenal)
        laser.charge = 10.0
        rate = laser.recharge_rate
        arsenal.select(WEAPON_TYPES.index("Cannon"))

        for _ in range(5):
            arsenal.update(space_held=False)
        assert laser.charge == pytest.approx(10.0 + 5 * rate)

    def test_a_holstered_weapon_should_never_recharge_past_full(self):
        arsenal = _arsenal()
        laser = arsenal.acquire("Laser")
        laser.charge = laser.CHARGE_MAX - 1
        arsenal.select(WEAPON_TYPES.index("Cannon"))

        for _ in range(50):
            arsenal.update(space_held=False)
        assert laser.charge == pytest.approx(laser.CHARGE_MAX)

    def test_a_holstered_weapon_cannot_stay_firing(self):
        # GIVEN a weapon that was left ``firing`` by something other than the
        # normal switch (a stray poke, a future code path), THEN the holster
        # tick puts it out: an effect that is not drawn and cannot hit things
        # but is technically "firing" is exactly the invisible-beam bug:
        arsenal = _arsenal()
        laser = arsenal.acquire("Laser")
        arsenal.select(WEAPON_TYPES.index("Cannon"))
        laser.firing = True
        laser._spent = True

        arsenal.update(space_held=True)
        assert laser.firing is False
        assert laser._spent is False

    def test_a_holstered_missile_weapon_should_keep_counting_its_reload(self):
        # GIVEN a missile weapon that has just launched and has then been set
        # down for a while (the reload is a cooldown on the LAUNCHER, and the
        # rockets already in flight do not care which weapon holds the bar),
        # THEN its cadence keeps advancing the whole time it is out of hand:
        # swapping away for a look must never freeze the timer and bill the
        # player for the detour when they come back:
        arsenal = _arsenal()
        missiles = arsenal.acquire("Homing missiles")
        missiles.on_press(FakeCraft(), [])
        assert missiles.reloading is True
        frames_until_ready = missiles.reload_frames
        arsenal.select(WEAPON_TYPES.index("Cannon"))

        for _ in range(frames_until_ready - 1):
            arsenal.update(space_held=False)
        assert missiles.reloading is True

        # THEN the last frame of the window arrives on schedule, and the
        # weapon is immediately fireable once it is back in hand:
        arsenal.update(space_held=False)
        assert missiles.reloading is False
        arsenal.select(WEAPON_TYPES.index("Homing missiles"))
        assert missiles.on_press(FakeCraft(), []) is True

    def test_an_uncharged_weapon_should_ignore_the_holster_hooks(self):
        # GIVEN a holstered cannon (no charge state at all), THEN both holster
        # hooks are harmless no-ops rather than AttributeErrors:
        arsenal = _arsenal()
        arsenal.acquire("Laser")
        cannon = arsenal.slot(WEAPON_TYPES.index("Cannon"))

        cannon.holster()
        cannon.holstered_update()
        assert cannon.power() == 1


# ------------------------------------------------------------ level advance

class TestLevelSweep:
    def test_a_level_sweep_should_restore_every_slot_not_just_the_active_one(
            self):
        # GIVEN three earned weapons, one firing and two drained to different
        # degrees, THEN the level-advance sweep deactivates and refills ALL of
        # them: the level boundary is where charges come back, and which slot
        # happened to be in hand is not part of that bargain:
        arsenal = _arsenal()
        laser = arsenal.acquire("Laser")
        shield = arsenal.acquire("Shield")
        cannon = arsenal.slot(WEAPON_TYPES.index("Cannon"))
        shield.firing = True
        laser.charge, shield.charge = 5.0, 44.0

        arsenal.reset_active()
        assert shield.firing is False
        assert laser.charge == pytest.approx(laser.CHARGE_MAX)
        assert shield.charge == pytest.approx(laser.CHARGE_MAX)
        assert cannon.power() == 1

    def test_a_level_sweep_should_never_touch_power_levels(self):
        # GIVEN an arsenal of weapons at different power levels, THEN the sweep
        # changes charge and firing state only - power carries across levels
        # (spec: Powerups):
        arsenal = _arsenal()
        powers = {}
        for slot, name in enumerate(WEAPON_TYPES):
            weapon = arsenal.acquire(name)
            weapon.boost()
            powers[name] = weapon.power()

        arsenal.reset_active()
        assert {name: arsenal.slot(slot).power()
                for slot, name in enumerate(WEAPON_TYPES)} == powers


# ------------------------------------------------------------------ catalogue

class TestCatalogue:
    def test_the_charged_flag_should_agree_with_the_charge_bar_owners(self):
        # GIVEN the catalogue's answer to "does this type own a charge bar",
        # THEN it is True for the laser, the shield (spec: the HUD's Charge line
        # belongs to those two) and issue #13's Time freeze, whose bar IS its
        # cooldown - the HUD asks this of UNEARNED slots too, so it has to be
        # class knowledge:
        assert {name for name in WEAPON_TYPES if weapon_is_charged(name)} == {
            "Laser", "Shield", "Time freeze"}

    def test_every_slot_of_an_unknown_type_should_default_to_uncharged(self):
        # GIVEN a type nobody has heard of, THEN the catalogue answers with the
        # default weapon rather than raising: a HUD row for a mystery weapon
        # should be drawn plainly, not crash the panel:
        assert weapon_is_charged("Flamethrower") is False
