"""What the craft carries: one slot per weapon type, exactly one in hand.

Issue #2's model of an arsenal, in one object, because the rules below are
load-bearing for the whole game and none of them belong in the game state:

  - a slot is permanently bound to one weapon type, so the hotkey of a weapon
    never moves and an earned weapon can never be lost (there is no way to
    un-equip; you simply hold a different one);
  - a brand-new craft owns exactly one slot - the default weapon at power 1
    (``grant_all`` is the one exception, and the one deliberate way issue #20's
    ``--cheat`` starts a run with the whole rack: it fills slots, it does not
    add a rule, so nothing outside this class has to know a cheat happened);
  - ``acquire`` is what a powerup icon does: a type the craft already owns is
    boosted in its OWN slot, a new type arrives at power 1 in its own slot,
    and either way that slot becomes the one in hand. Nothing else in the
    arsenal is touched, which is the whole "an icon is never a punishment"
    rule;
  - only one slot is in hand at a time, and selecting an empty slot is refused
    rather than silently half-switching;
  - a weapon that goes out of hand stops firing but KEEPS its charge, and
    recharges while holstered.

What deliberately stays OUT of this class: what a weapon does to the world
(projectiles, beams, wells, mines - all owned by the game state), and which
perks the weapon in hand grants. Those read ``active`` and treat it exactly the
way the single-weapon game treated its one weapon: a power-5 perk belongs to
the weapon you are holding, and swapping hands hands the old one its teeth back.

Neither does THE ANNOUNCEMENT that belongs to a real switch: a weapon that comes
to hand says its own name (assets/speech/), and that rule lives with the three
``GameField`` hand-changing verbs (``select_weapon_slot``, ``cycle_weapons``,
``acquire_weapon``) - which is why the game goes through THEM rather than
through ``select`` / ``cycle_forward`` / ``acquire``. Reaching past the verbs to
the arsenal still works; it just switches in silence.
"""

from typing import Optional

from superasteroids.constants import MAX_WEAPON_POWER
from superasteroids.weapons.base import Weapon
from superasteroids.weapons.catalogue import (
    DEFAULT_WEAPON_NAME,
    WEAPON_TYPES,
    make_weapon,
    weapon_is_charged,
)


class WeaponArsenal:
    """The craft's weapon slots, in hotkey order (slot 0 == key "1")."""

    def __init__(self, weapon_names=WEAPON_TYPES,
                 starting_weapon_name=DEFAULT_WEAPON_NAME):
        if not weapon_names:
            raise ValueError("an arsenal needs at least one weapon slot")
        if starting_weapon_name not in weapon_names:
            raise ValueError(
                f"the starting weapon {starting_weapon_name!r} has no slot in "
                f"{tuple(weapon_names)}")
        self._names = tuple(weapon_names)
        self._slots: list = [None] * len(self._names)
        self._active_index = self._names.index(starting_weapon_name)
        self._slots[self._active_index] = make_weapon(starting_weapon_name)

    # ----------------------------------------------------------------- reading

    @property
    def names(self) -> tuple:
        """The weapon type bound to each slot, in slot (hotkey) order."""
        return self._names

    @property
    def slot_count(self) -> int:
        return len(self._names)

    @property
    def active(self) -> Weapon:
        """The weapon in hand - never None, because the starting weapon's
        slot is filled for the whole game and can never be given away."""
        return self._slots[self._active_index]

    @property
    def active_index(self) -> int:
        return self._active_index

    def slot(self, index: int) -> Optional[Weapon]:
        """The weapon in ``index``, or None if that slot is still empty.

        An out-of-range index reads as an empty slot instead of raising: the
        callers are hotkeys (someone mashing 9) and the HUD (a row for a slot
        that does not exist yet), and neither should end a game.
        """
        if 0 <= index < len(self._slots):
            return self._slots[index]
        return None

    def slot_is_charged(self, index: int) -> bool:
        """Does the type in ``index`` own a charge bar? Asked of the class when
        the slot is still empty, so an unearned row can still reserve its bar.
        """
        weapon = self.slot(index)
        if weapon is not None:
            return weapon.CHARGED
        return weapon_is_charged(self._names[index])

    # ---------------------------------------------------------------- writing

    def select(self, index: int) -> Optional[Weapon]:
        """Put the weapon in slot ``index`` in hand.

        Returns the weapon, or None when that slot is empty or does not exist
        - a refused selection changes absolutely nothing, which is what makes
        a hotkey for an unearned weapon a harmless miss rather than a way to
        drop what you were holding.
        """
        weapon = self.slot(index)
        if weapon is None:
            return None
        if index != self._active_index:
            self.active.holster()
            self._active_index = index
        return weapon

    def cycle_forward(self) -> Optional[Weapon]:
        """TAB (issue #6): put the NEXT EARNED slot in hand, wrapping around.

        Returns the weapon that came to hand, or None when there is nowhere
        to cycle. See ``_cycle`` for the rule itself.
        """
        return self._cycle(+1)

    def cycle_backward(self) -> Optional[Weapon]:
        """Shift+TAB: put the PREVIOUS EARNED slot in hand, wrapping around.

        The exact mirror of ``cycle_forward`` - same skip rule, same wrap,
        same refusal for an arsenal of one - so paging the arsenal in either
        direction visits the same slots in the same ring, only walked the
        other way.
        """
        return self._cycle(-1)

    def _cycle(self, step: int) -> Optional[Weapon]:
        """Walk the EARNED slots ``step`` positions around the ring.

        Unearned slots are skipped, never landed on, which is what separates
        a cycle from a raw ``select`` on the next index: the number keys can
        be a "harmless miss" on an empty slot, but a cycle that stalls on
        nothing would read as a broken key. Wrapping always lands somewhere
        because the starting weapon's slot can never be given away, in either
        direction (Python's ``%`` wraps a negative step into the ring too).

        Returns the weapon that came to hand, or None when there is nowhere
        to cycle - an arsenal of one (a fresh game with only the Cannon)
        has exactly one weapon, and cycling it "to the next one" - or "to the
        previous one" - is the no-op the issue's proposal promises.
        """
        earned = [index for index, weapon in enumerate(self._slots)
                  if weapon is not None]
        if len(earned) < 2:
            return None
        position = (earned.index(self._active_index) + step) % len(earned)
        return self.select(earned[position])

    def acquire(self, weapon_name: str) -> Weapon:
        """A powerup icon of ``weapon_name`` reached the craft: grow the
        arsenal and put the result in hand.

        An icon of a type the craft already owns boosts THAT slot on the
        existing instance (a charged weapon's remaining charge lives on the
        object, so replacing it would refill the meter for free). An icon of a
        new type fills its slot at power 1. Either way the other slots keep
        their power, and the icon's weapon ends up in hand (issue #2's "just
        switch; the player can switch back with the number keys").

        ``on_pickup`` is the weapon's own last word on coming to hand: the
        arsenal asks, the weapon answers, and only the Time freeze says
        anything (issue #13 wants an icon that resets its cooldown on the spot).
        It runs AFTER the boost so a hook cannot have to know whether this was
        a new slot or a grown one.

        A name with no slot boosts the weapon in hand instead of crashing:
        slots and icon types come from the same table (see
        weapons/catalogue.py), so the only way to get here is for those tables
        to stop agreeing, and a wrong icon should not end a run.
        """
        index = self._index_of(weapon_name)
        if index is None:
            index = self._active_index
        weapon = self._slots[index]
        if weapon is None:
            self._slots[index] = weapon = make_weapon(weapon_name)
        else:
            weapon.boost()
        weapon.on_pickup()
        self.select(index)
        return weapon

    def grant_all(self, power_level: int) -> None:
        """Issue #20's ``--cheat``: fill every EMPTY slot and top every slot
        up to ``power_level``, without touching the hand.

        Built through the catalogue's own ``make_weapon`` factory and the
        weapons' own ``boost``, which is the whole point of doing it here: a
        cheat arsenal is then not a second implementation of a weapon rack. The
        hotkeys, the TAB ring, the charge meters, the HUD's icon row and the
        power-5 perks all read slots they already understood, so nothing in the
        game has to learn that a cheat exists.

        The weapon in hand deliberately stays in hand - this hands out
        hardware, it does not draw it. ``acquire`` (a powerup icon) is the verb
        that announces a switch and voices a name, and a cheat that picked
        something up mid-construction would be a run that starts already
        holding the wrong weapon.

        Power only ever goes UP, exactly as it does for an icon: a slot already
        above ``power_level`` keeps what it has, so calling this twice (or on a
        craft that has already earned something) can never hand out a level
        twice. The top-up is bounded by ``MAX_WEAPON_POWER`` rather than by the
        request - ``boost`` clamps there, so a requested level the game cannot
        build would otherwise spin this loop forever (the trap
        ``tests/weapon_setup.py`` documents for the same reason).
        """
        for index, weapon_name in enumerate(self._names):
            weapon = self._slots[index]
            if weapon is None:
                weapon = self._slots[index] = make_weapon(weapon_name)
            while (weapon.power() < power_level
                   and weapon.power() < MAX_WEAPON_POWER):
                weapon.boost()

    def update(self, space_held: bool) -> None:
        """Per-frame hooks: the weapon in hand gets the frame, the holstered
        ones get their recharge."""
        for index, weapon in enumerate(self._slots):
            if weapon is None:
                continue
            if index == self._active_index:
                weapon.update(space_held)
            else:
                weapon.holstered_update()

    def reset_active(self) -> None:
        """Level-advancement sweep (spec: Game Mode) across EVERY slot.

        Every weapon in the arsenal is restored, not just the one in hand:
        the level boundary is the one place a charge is handed back, so it
        would be arbitrary for it to depend on which slot happened to be out
        at the time.
        """
        for weapon in self._slots:
            if weapon is not None:
                weapon.reset_active()

    # ----------------------------------------------------------------- private

    def _index_of(self, weapon_name: str) -> Optional[int]:
        """The slot bound to ``weapon_name``, or None if no slot is."""
        try:
            return self._names.index(weapon_name)
        except ValueError:
            return None
