"""The slot hotkeys (``weapons/hotkeys.py``) - issue #2's key contract.

The switching BEHAVIOUR (what a press does to the arsenal, and that an empty
slot refuses the press) is covered in ``test_game_state_weapons.py`` and
``test_weapon_arsenal.py``. What is pinned here is the table itself: which key
means which slot, in what order, and which digits are deliberately reserved.
"""

import pygame

from superasteroids.weapons import (DEFAULT_WEAPON_NAME, WEAPON_TYPES,
                                    WeaponArsenal, is_weapon_cycle_key,
                                    weapon_slot_for_key)
from superasteroids.weapons.hotkeys import (WEAPON_CYCLE_KEYS,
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
                       "Gravity wells", "Homing missiles", "Tesla arcs")


class TestSlotTable:
    def test_the_table_should_reserve_nine_slots_for_the_arsenal(self):
        # GIVEN the hotkey table, THEN it covers nine slots while the game has
        # seven weapons: the spare digits are claimed and empty ON PURPOSE, so
        # a future weapon gets a free key instead of reassigning one that a
        # player is already pressing (key 7 started as exactly such a
        # reservation, and the seventh weapon spending it is that design
        # working, not eroding):
        assert len(WEAPON_SLOT_KEYS) == 9
        assert len(WEAPON_SLOT_KEYS) > len(WEAPON_TYPES)

    def test_the_slot_order_should_be_the_catalogue_order(self):
        # GIVEN a fresh arsenal (whose names ARE the catalogue order), THEN key
        # "1" draws slot 0 and so on up to "7" - the order the HUD prints its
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
    """issue #6's TAB binding. The cycling BEHAVIOUR lives with the arsenal
    (``test_weapon_arsenal.TestCycling``) and the game state (``
    test_game_state_weapons``); what is pinned here is the key table."""

    def test_tab_should_be_the_only_cycle_key(self):
        # GIVEN the cycle table, THEN it is TAB alone - one key, no numpad
        # twin, because TAB sits where the cycling hand already is:
        assert WEAPON_CYCLE_KEYS == (pygame.K_TAB,)
        assert is_weapon_cycle_key(pygame.K_TAB)

    def test_the_cycle_key_should_not_also_be_a_slot_hotkey(self):
        # GIVEN TAB, THEN it draws no slot. The game state tries the slot
        # lookup before the cycle branch, so a key bound to both would make
        # "which one did the player mean?" unanswerable:
        assert weapon_slot_for_key(pygame.K_TAB) is None

    def test_no_everyday_key_should_trigger_a_cycle(self):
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
