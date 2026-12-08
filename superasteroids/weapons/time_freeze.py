"""Time freeze: the eighth weapon, and the only one with nothing to fire.

Issue #13 (``Time Freeze``) asks for a weapon that "freezes the entire world
for a period of time". Everything else in this package is a shape that joins a
world list and gets arbitrated by a collision pass; this one has no shape, so
its two halves live apart and meet only in the kernel:

  - HERE, the meter: activation needs a FULL bar and empties it, and the bar
    refills over exactly ``cooldown_frames`` - the ticket's "the weapon needs to
    be recharged" is the inherited charge machine, so the HUD's bar, the hotkey
    row and the ``--debug`` icon all work with no new machinery anywhere;
  - over on ``GameField``, the stopwatch (``entities/time_freeze.py``): how
    much frozen time is left, and the flash that announces the fire. The field
    owns it rather than this weapon because the freeze has to OUTLIVE the
    weapon that started it - the ticket lets the player switch weapons while
    the world is stopped, and a holstered weapon has no say in the frame.

The kernel's press routing (``GameState._on_weapon_press``) is the seam: it
asks this weapon "may I?" (``on_press``), then asks the FIELD to stop the world
(``GameField.freeze_time``) with the duration this weapon's table names.

Two rules that are easy to lose:

  - a freeze is NOT a shot (``COUNTS_AS_SHOT = False``), so the score's
    shots-fired tally and the per-weapon column never see one. Shots fired
    DURING a freeze by any other weapon score as always;
  - the cooldown overlaps the freeze rather than starting after it: the bar is
    refilling while the world is stopped, which is what makes power 5 (8 s of
    freeze behind a 10 s cooldown) a two-second gap instead of an eighteen. An
    icon grabbed mid-freeze refills the bar at once (``on_pickup``), and a
    second activation then simply restarts the countdown - it pays the whole
    cooldown again, so it is never free.
"""

from superasteroids.constants import (
    TIME_FREEZE_COOLDOWN_BY_LEVEL,
    TIME_FREEZE_FRAMES_BY_LEVEL,
    TIME_FREEZE_LABEL_COLOR,
)
from superasteroids.weapons.base import ChargedWeapon


class TimeFreezeWeapon(ChargedWeapon):
    """The meter, and nothing else: no projectile, no beam, no draw."""

    NAME = "Time freeze"
    LABEL_COLOR = TIME_FREEZE_LABEL_COLOR
    COUNTS_AS_SHOT = False

    def __init__(self, power_level: int = 1):
        super().__init__(power_level)
        # Frames since the bar was spent. The bar is DERIVED from it rather
        # than added to every frame, because the cooldown is not a whole number
        # of charge units (100 / 1200 is 0.0833...): a hundred additions of it
        # leave the bar at 99.99999... and "full" - the press gate - would then
        # be unreachable, which is a weapon that can never fire again. Counting
        # frames and dividing once at the end cannot drift (tests pin exactly
        # this: full on the cooldown's frame, not a frame later).
        self._frames_recharging = 0

    @property
    def freeze_frames(self) -> int:
        """How long THIS power level stops the world (the field's number)."""
        return TIME_FREEZE_FRAMES_BY_LEVEL[self.index()]

    @property
    def cooldown_frames(self) -> int:
        """Frames the bar takes to refill from empty at this power level."""
        return TIME_FREEZE_COOLDOWN_BY_LEVEL[self.index()]

    @property
    def drain_rate(self) -> float:
        """Zero: nothing here drains. There is no firing state and no held
        key - SPACE is one press, and the effect belongs to the field."""
        return 0.0

    @property
    def recharge_rate(self) -> float:
        """Charge units per frame this meter wants back.

        Nothing in the game adds this per frame - ``update`` counts frames and
        divides once, because ``CHARGE_MAX / cooldown_frames`` is 0.0833... and
        a lifetime of adding it never lands on "full". It is implemented
        anyway: the inherited answer is ``NotImplementedError``, and a charged
        weapon that blows up when a future HUD asks how fast it refills is a
        worse trade than one more property hanging off the same single fact
        (the cooldown this class already reads everywhere else).
        """
        return self.CHARGE_MAX / self.cooldown_frames

    def on_press(self, craft, projectiles_in_play) -> bool:
        """True iff the bar is FULL, which empties it and returns.

        Overriding the inherited gate on purpose: a charged weapon normally
        fires at 20 units, but this weapon's bar IS its cooldown, so "20%
        recharged" would mean "20% of the cooldown elapsed". Requiring the
        full bar is what makes the bar readable at a glance.

        ``projectiles_in_play`` is the list the kernel hands every press and
        is ignored: there is nothing to cap and nowhere to put anything."""
        if self.charge < self.CHARGE_MAX:
            return False  # still recharging: a blocked press, silent and free
        self.activate()
        return True

    def activate(self) -> None:
        """Spend the bar. The world stopping is the FIELD's verb to perform -
        this only records that the press was spent (``states/game.py`` reads
        the True from ``on_press`` and calls ``GameField.freeze_time``)."""
        self.charge = 0.0
        self._frames_recharging = 0

    def on_pickup(self) -> None:
        """An icon of this type refills the bar on the spot (issue #13), so a
        freeze caught mid-cooldown is ready the moment it is in hand. The frame
        count that derives the bar goes back with it - the two fields are one
        fact, and ``reset_active`` says why they move together."""
        self.charge = self.CHARGE_MAX
        self._frames_recharging = 0

    def reset_active(self) -> None:
        """The level sweep: the inherited bar comes back to full, and the frame
        count that derives it comes back with it.

        ``update`` only reads the count while the bar is short of full, so a
        stale one survives today - but the bar is DERIVED from the count, and a
        meter whose halves disagree is a bug parked for the next caller that
        reads the count directly. This and ``on_pickup`` are the only two doors
        that refill the bar besides the count itself, so they are the two that
        owe the count a reset.
        """
        super().reset_active()
        self._frames_recharging = 0

    def update(self, space_held: bool) -> None:
        """Refill, key held or not, at exactly the cooldown's rate.

        Deliberately NOT the inherited version, for two reasons:

        - a ChargedWeapon stops recharging while SPACE is held down (its drain
          rule), and a weapon with no held-key effect would otherwise sit on an
          empty bar for as long as the player rests a finger on the fire key;
        - the bar is computed from a frame COUNT rather than added to every
          frame, so "full" lands on the cooldown's exact frame instead of a
          hundredth of a charge unit short of it forever.

        A full bar is left alone: that is what stops a refill (``on_pickup``,
        the level's ``reset_active``) from being overwritten by the count on
        the frame after it - and both of those doors zero the count as they
        refill, so the two halves of this meter never disagree about the weapon
        being ready."""
        if self.charge >= self.CHARGE_MAX:
            return
        self._frames_recharging += 1
        self.charge = min(self.CHARGE_MAX,
                          self.CHARGE_MAX * self._frames_recharging
                          / self.cooldown_frames)

    def holstered_update(self) -> None:
        """Out of the craft's hand: the bar keeps refilling, and the freeze it
        started keeps running (the field owns that clock, not this slot)."""
        self.update(space_held=False)
