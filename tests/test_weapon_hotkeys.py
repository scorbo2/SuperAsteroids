"""The slot hotkeys (``weapons/hotkeys.py``) - issue #2's key contract.

The switching BEHAVIOUR (what a press does to the arsenal, and that an empty
slot refuses the press) is covered in ``test_game_state_weapons.py`` and
``test_weapon_arsenal.py``. What is pinned here is the table itself: which key
means which slot, in what order, and which digits are deliberately reserved.
"""

import pygame

from superasteroids.weapons import (DEFAULT_WEAPON_NAME, WEAPON_TYPES,
                                    WeaponArsenal, is_weapon_cycle_key,
                                    weapon_cycle_step, weapon_slot_for_key)
from superasteroids.weapons.hotkeys import (WEAPON_CYCLE_KEYS,
                                            WEAPON_CYCLE_STEPS,
                                            WEAPON_SLOT_KEYS)

# The main-row digits, in slot order.
MAIN_ROW = (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4, pygame.K_5,
            pygame.K_6, pygame.K_7, pygame.K_8, pygame.K_9)
NUMPAD = (pygame.K_KP_1, pygame.K_KP_2, pygame.K_KP_3, pygame.K_KP_4,
          pygame.K_KP_5, pygame.K_KP_6, pygame.K_KP_7, pygame.K_KP_8,
          pygame.K_KP_9)

# The mapping as the README documents it, spelled out rather than derived from
# the code under test: a silent re-ordering of WEAPON_TYPES would otherwise
# move a weapon out from under a player's finger with every test green.
EXPECTED_SLOT_NAMES = ("Cannon", "Laser", "Shield", "Shrapnel mines",
                       "Gravity wells", "Homing missiles", "Tesla arcs",
                       "Time freeze")


class TestSlotTable:
    def test_the_table_should_reserve_nine_slots_for_the_arsenal(self):
        # GIVEN the hotkey table, THEN it covers nine slots while the game has
        # eight weapons: the spare digits are claimed and empty ON PURPOSE, so
        # a future weapon gets a free key instead of reassigning one that a
        # player is already pressing (key 7 started as exactly such a
        # reservation and key 8 spent theirs - that design working, not
        # eroding):
        assert len(WEAPON_SLOT_KEYS) == 9
        assert len(WEAPON_SLOT_KEYS) > len(WEAPON_TYPES)

    def test_the_slot_order_should_be_the_catalogue_order(self):
        # GIVEN a fresh arsenal (whose names ARE the catalogue order), THEN key
        # "1" draws slot 0 and so on up to "8" - the order the HUD prints its
        # rows in, the order the icons drop in, and the order the player learns
        # by pressing:
        arsenal = WeaponArsenal(WEAPON_TYPES, DEFAULT_WEAPON_NAME)
        assert arsenal.names == EXPECTED_SLOT_NAMES
        for slot, name in enumerate(EXPECTED_SLOT_NAMES):
            assert arsenal.names[weapon_slot_for_key(MAIN_ROW[slot])] == name

    def test_the_numpad_should_draw_exactly_what_the_main_row_draws(self):
        # GIVEN any of the nine slots, THEN its numpad twin resolves to the
        # same slot - the left hand and the right hand must not get two
        # different games:
        for slot, (main, numpad) in enumerate(zip(MAIN_ROW, NUMPAD)):
            assert weapon_slot_for_key(main) == slot
            assert weapon_slot_for_key(numpad) == slot

    def test_the_spare_digits_should_be_claimed_by_no_weapon(self):
        # GIVEN a fresh arsenal, THEN the still-reserved digits point PAST its
        # last slot: the press is a harmless miss (``WeaponArsenal.slot``
        # answers None for an out-of-range index) rather than wrapping to a
        # weapon. The slice is derived from the catalogue, so the digit the
        # seventh weapon just claimed drops out of the check by itself:
        arsenal = WeaponArsenal(WEAPON_TYPES, DEFAULT_WEAPON_NAME)
        first_spare = len(WEAPON_TYPES)
        for key in MAIN_ROW[first_spare:] + NUMPAD[first_spare:]:
            slot = weapon_slot_for_key(key)
            assert slot is not None, "the digit must stay reserved"
            assert arsenal.slot(slot) is None
            assert slot >= len(arsenal.names)


class TestCycleKey:
    """issue #6's TAB binding and Shift+TAB's mirror. The cycling BEHAVIOUR
    lives with the arsenal (``test_weapon_arsenal.TestCycling``) and the game
    state (``test_game_state_weapons``); what is pinned here is the binding
    table - which key plus which modifiers means which direction."""

    def test_tab_should_be_the_only_cycle_key(self):
        # GIVEN the cycle table, THEN TAB is the only key that cycles in either
        # direction - one key, no numpad twin, because TAB sits where the
        # cycling hand already is:
        assert WEAPON_CYCLE_KEYS == (pygame.K_TAB,)
        assert is_weapon_cycle_key(pygame.K_TAB)

    def test_the_cycle_key_list_should_be_derived_from_the_bindings(self):
        # GIVEN the two cycle tables, THEN the key list is exactly the keys the
        # bindings use, deduplicated: a third direction added to the bindings
        # must show up in the gate the game state uses, not sit unreachable
        # behind a key list nobody regenerated:
        assert WEAPON_CYCLE_KEYS == tuple(dict.fromkeys(
            key for key, _mods, _step in WEAPON_CYCLE_STEPS))
        assert all(is_weapon_cycle_key(key) for key, _, _ in
                   WEAPON_CYCLE_STEPS)

    def test_the_bindings_should_be_shifted_tab_then_bare_tab(self):
        # GIVEN the binding rows, THEN the SHIFT row comes FIRST and the bare
        # row requires no modifier at all: rows are tried in order and the
        # first match wins, so a table that listed bare TAB first would make
        # Shift+TAB a forward cycle and the reverse binding dead code:
        assert WEAPON_CYCLE_STEPS == (
            (pygame.K_TAB, pygame.KMOD_SHIFT, -1),
            (pygame.K_TAB, pygame.KMOD_NONE, +1),
        )

    def test_a_bare_tab_should_step_forward_and_a_shifted_one_back(self):
        # GIVEN the same key with and without Shift, THEN the direction flips:
        # the mask is the whole binding, because SDL reports Shift+TAB as
        # K_TAB (there is no shift-tab keycode to bind since SDL 1.2's K_STAB):
        assert weapon_cycle_step(pygame.K_TAB) == 1
        assert weapon_cycle_step(pygame.K_TAB, pygame.KMOD_NONE) == 1
        assert weapon_cycle_step(pygame.K_TAB, pygame.KMOD_SHIFT) == -1

    def test_either_shift_key_should_be_enough_for_the_reverse_step(self):
        # GIVEN the LEFT or RIGHT Shift reported on its own (KMOD_SHIFT is the
        # union of the two), THEN the reverse cycle still fires - a player who
        # happened to reach with the other hand is still asking for the same
        # direction:
        for mods in (pygame.KMOD_SHIFT, pygame.KMOD_LSHIFT,
                     pygame.KMOD_RSHIFT):
            assert weapon_cycle_step(pygame.K_TAB, mods) == -1

    def test_an_unrelated_modifier_should_not_reverse_the_cycle(self):
        # GIVEN TAB with a latch or a different modifier on (what a Caps Lock
        # or Num Lock keyboard really reports alongside a plain press), THEN
        # the step stays forward: the reverse binding tests for SHIFT inside
        # the mask, not for "the mask is empty":
        for mods in (pygame.KMOD_CAPS, pygame.KMOD_NUM, pygame.KMOD_ALT,
                     pygame.KMOD_CTRL, pygame.KMOD_GUI, pygame.KMOD_MODE,
                     pygame.KMOD_CAPS | pygame.KMOD_NUM):
            assert weapon_cycle_step(pygame.K_TAB, mods) == 1, mods

    def test_no_modifier_should_make_an_other_key_cycle(self):
        # GIVEN the keys the game already uses, pressed with Shift, Alt or
        # Ctrl held, THEN none of them gains a cycle direction: only TAB's row
        # is in the table, so a modifier cannot recruit the escape key or a
        # digit into being a cycling hotkey:
        for key in (pygame.K_SPACE, pygame.K_ESCAPE, pygame.K_RETURN,
                    pygame.K_LEFT, pygame.K_RIGHT, pygame.K_UP, pygame.K_1,
                    pygame.K_7, pygame.K_KP_1, pygame.K_TAB + 1):
            for mods in (pygame.KMOD_SHIFT, pygame.KMOD_ALT, pygame.KMOD_CTRL,
                         pygame.KMOD_ALT | pygame.KMOD_SHIFT):
                assert weapon_cycle_step(key, mods) is None, (key, mods)

    def test_the_cycle_key_should_not_also_be_a_slot_hotkey(self):
        # GIVEN TAB, THEN it draws no slot. The game state tries the slot
        # lookup before the cycle branch, so a key bound to both would make
        # "which one did the player mean?" unanswerable:
        assert weapon_slot_for_key(pygame.K_TAB) is None

    def test_no_everyday_key_should_be_a_cycle_key(self):
        # GIVEN the keys the game already uses (and the digits, which are
        # DIRECT slot addresses, not relative motion), THEN none of them is
        # a cycle key:
        for key in (pygame.K_SPACE, pygame.K_ESCAPE, pygame.K_RETURN,
                    pygame.K_LEFT, pygame.K_RIGHT, pygame.K_UP,
                    pygame.K_1, pygame.K_7, pygame.K_KP_1):
            assert not is_weapon_cycle_key(key), key


class TestNonHotkeys:
    def test_the_debug_letters_should_not_draw_a_slot(self):
        # GIVEN the --debug weapon keys (C/L/S/M/G/H/T), THEN none of them is a
        # slot hotkey. The game state tries the slot lookup FIRST and falls
        # through to the debug catch-all, so a collision here would silently
        # trade a cheat spawn for a weapon switch:
        from superasteroids.states.debug import WEAPON_ICON_KEYS

        for key, _weapon_name in WEAPON_ICON_KEYS:
            assert weapon_slot_for_key(key) is None, key

    def test_everyday_keys_should_not_draw_a_slot(self):
        # GIVEN the keys the game actually uses for other things (and a digit
        # nobody claimed), THEN the lookup declines to answer:
        for key in (pygame.K_SPACE, pygame.K_ESCAPE, pygame.K_LEFT,
                    pygame.K_RIGHT, pygame.K_UP, pygame.K_RETURN, pygame.K_0):
            assert weapon_slot_for_key(key) is None, key
