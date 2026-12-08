"""Which number key draws which arsenal slot (issue #2).

The arsenal binds slot N to one weapon type in catalogue order, so the hotkeys
fall straight out of ``WEAPON_TYPES``: 1 Cannon, 2 Laser, 3 Ramming shield,
4 Shrapnel mines, 5 Gravity wells, 6 Homing missiles, 7 Tesla arcs, 8 Time
freeze. This table lives here so the game state's input handling can ask one
question - "what slot does this key draw?" - instead of owning the mapping, and
so a ninth weapon's hotkey is a row added HERE rather than a branch nobody
remembered to write.

Key 9 is deliberately CLAIMED AND EMPTY (key 8 was reserved the same way until
the eighth weapon landed and spent the reservation - exactly how it was
engineered to work). Pressing an empty one today is a harmless miss (the
arsenal refuses an empty slot, silently - sfx/README.md defines no "denied"
cue to invent). Leaving digits unclaimed instead would mean a future weapon
could be quietly reassigned under a player's fingers.

The cycling bindings at the bottom of the module (issue #6's TAB and its
Shift+TAB mirror) live here for the same reason: the game state asks "which
way does this press cycle?" and gets an answer, instead of owning a key table
its own branches would have to keep in sync.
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


# Issue #6's cycling keys: TAB walks the EARNED slots forward,
# Shift+TAB walks them backward (the symmetrical hotkey - same motion, the
# other direction, so paging the arsenal never costs a second reach). The
# rule itself lives in ``WeaponArsenal.cycle_forward`` /
# ``cycle_backward``, because the arsenal owns slot selection. Deliberately
# not digits: the digits are a direct address - "slot N" - while TAB is
# relative motion, and binding both to digits would put a cycling key under
# a player's number-of-slot muscle memory. One key, no numpad twin: TAB sits
# where the hand already is.
#
# Each row is (key, modifier keys that make it mean this, direction), and a
# row matches when AT LEAST ONE of its listed modifier bits is in the press's
# mask - an ANY test, so the one KMOD_SHIFT entry covers Left Shift, Right
# Shift AND the union the backends report together. It cannot express "these
# two at once"; the day a binding wants Ctrl AND Alt, add a row shape that
# can, rather than quietly reading Ctrl+Alt as one binding.
#
# Rows are tried top to bottom and the FIRST match wins, which is why the
# shifted row sits in front of the bare one (whose empty mask matches any
# press): Shift+TAB asked to go backward must not fall through to the forward
# row just because it is still TAB. The ANY test is also what keeps an
# unrelated latch (Caps Lock, Num Lock, a stray Alt) from being mistaken for
# the reverse binding - and what keeps one from blocking the forward one.
WEAPON_CYCLE_STEPS = (
    (pygame.K_TAB, pygame.KMOD_SHIFT, -1),
    (pygame.K_TAB, pygame.KMOD_NONE, +1),
)

# The keys that cycle at all, derived from the bindings above so the two
# cannot drift into disagreeing about what TAB means. ``dict.fromkeys``
# rather than ``set`` because TAB is bound twice and the binding order is
# the order a reader should see.
WEAPON_CYCLE_KEYS = tuple(dict.fromkeys(
    key for key, _mods, _step in WEAPON_CYCLE_STEPS))


def is_weapon_cycle_key(key: int) -> bool:
    """Is this key a cycling key, in either direction? Asked once per
    KEYDOWN, like the slot lookup, so ``GameState.handle_events`` keeps its
    branches flat - and so the modifier mask is only ever asked for of a key
    that actually cycles."""
    return key in WEAPON_CYCLE_KEYS


def weapon_cycle_step(key: int, mods: int = pygame.KMOD_NONE) -> Optional[int]:
    """Which way this press cycles: +1 forward, -1 backward, None if it does
    not cycle at all.

    ``mods`` is the press's own modifier mask (``event.mod``), deliberately
    NOT ``pygame.key.get_mods()``: a KEYDOWN carries the modifiers that were
    down when it happened, so the answer stays a pure function of the event
    and the game state never has to reach for global keyboard state (which
    the dummy SDL driver could not answer faithfully anyway, and a test can
    hand a mask directly).

    pygame reports Shift+TAB as ``K_TAB`` with ``KMOD_SHIFT`` in the mask -
    SDL 2 has no separate keysym for it (SDL 1.2's ``K_STAB`` is long gone),
    and layouts whose XKB mapping hands Shift+Tab in as ``ISO_Left_Tab``
    land on the same TAB scancode SDL reports here. So the mask IS the
    binding; there is no "shift-tab key" to list in the table.
    """
    for cycle_key, held_mods, step in WEAPON_CYCLE_STEPS:
        if key == cycle_key and (not held_mods or mods & held_mods):
            return step
    return None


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
