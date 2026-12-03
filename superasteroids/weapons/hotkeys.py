"""Which number key draws which arsenal slot (issue #2).

The arsenal binds slot N to one weapon type in catalogue order, so the hotkeys
fall straight out of ``WEAPON_TYPES``: 1 Cannon, 2 Laser, 3 Ramming shield,
4 Shrapnel mines, 5 Gravity wells, 6 Homing missiles, 7 Tesla arcs. This
table lives here so the game state's input handling can ask one question -
"what slot does this key draw?" - instead of owning the mapping, and so an
eighth weapon's hotkey is a row added HERE rather than a branch nobody
remembered to write.

Keys 8 and 9 are deliberately CLAIMED AND EMPTY (key 7 was reserved the same
way until the seventh weapon landed and spent the reservation - exactly how
it was engineered to work). Pressing an empty one today is a harmless miss
(the arsenal refuses an empty slot, silently - sfx/README.md defines no
"denied" cue to invent). Leaving digits unclaimed instead would mean a
future weapon could be quietly reassigned under a player's fingers.
"""

from typing import Optional

import pygame

# One entry per weapon SLOT, in catalogue order; two keys per slot - the
# main-row digit and its numpad twin, because where a player's hand happens to
# be is none of the game's business.
WEAPON_SLOT_KEYS = (
    (pygame.K_1, pygame.K_KP_1),
    (pygame.K_2, pygame.K_KP_2),
    (pygame.K_3, pygame.K_KP_3),
    (pygame.K_4, pygame.K_KP_4),
    (pygame.K_5, pygame.K_KP_5),
    (pygame.K_6, pygame.K_KP_6),
    (pygame.K_7, pygame.K_KP_7),
    (pygame.K_8, pygame.K_KP_8),
    (pygame.K_9, pygame.K_KP_9),
)


# Issue #6's cycling key: TAB walks the EARNED slots in order (the rule
# itself lives in ``WeaponArsenal.cycle_forward``, because the arsenal owns
# slot selection). Deliberately not a digit: the digits are a direct
# address - "slot N" - while TAB is relative motion, and binding both to
# digits would put a cycling key under a player's number-of-slot muscle
# memory. One key, no numpad twin: TAB sits where the hand already is.
WEAPON_CYCLE_KEYS = (pygame.K_TAB,)


def is_weapon_cycle_key(key: int) -> bool:
    """Is this key the weapon-cycle key? Asked once per KEYDOWN, like the
    slot lookup, so ``GameState.handle_events`` keeps its branches flat."""
    return key in WEAPON_CYCLE_KEYS


def weapon_slot_for_key(key: int) -> Optional[int]:
    """The weapon slot a key draws, or None if the key is no weapon hotkey.

    Cheap to answer, and answering it in one place is what lets
    ``GameState.handle_events`` keep the debug-key catch-all out of the
    hotkey branch (a stray ``C`` must not read as "slot 3").
    """
    for slot, slot_keys in enumerate(WEAPON_SLOT_KEYS):
        if key in slot_keys:
            return slot
    return None
