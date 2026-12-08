"""The world's stopwatch: how much frozen time is left, and the flash.

Not a world OBJECT in the sense the other entities are - it has no position,
nothing to collide with, and no entry in any of ``GameField``'s twelve lists -
but it is the one piece of state issue #13 (``Time Freeze``) has to count, so
it lives here with the things that count, and ``GameField`` holds the single
instance (``field.frozen``, ``field.freeze_time``, ``field.cancel_time_freeze``).

What it owns:

  - ``_frames_frozen`` - frozen time left, counting down once per playing
    frame. It never goes negative and it is the ONLY thing the frame's motion
    rules read (``states/game.py`` asks ``field.frozen``);
  - ``_flash_frames`` - the activation overlay's own, shorter countdown. A
    separate clock because the two lengths differ: the ticket wants the screen
    to flash when the weapon fires, and a flash that lasted the whole freeze
    would be a stain rather than an announcement;
  - ``thawed`` - a one-frame report that the countdown just ran out, which is
    how the kernel learns to say STOP out loud without owning the arithmetic.
    Same shape as ``ShrapnelMine.pulse_onset`` (AGENTS rule 4): the entity
    reports, the kernel names the cue.

What it does NOT own: the meter that gates the next freeze (that is the weapon,
``weapons/time_freeze.py`` - a freeze the player switched away from still has
to wear off, and a holstered weapon has no frame to tick), which objects stop
moving (the kernel, per object, from ``frozen``), and the flash's pixels
(``GameState._draw_time_freeze_flash``).

Frames are the unit of time throughout (AGENTS: "frame counts are the unit of
time"), so a pause and the level intro suspend the countdown for free - neither
of them ticks this.
"""

from superasteroids.constants import (
    TIME_FREEZE_FLASH_ALPHA,
    TIME_FREEZE_FLASH_FRAMES,
)


class TimeFreeze:
    """One stopwatch for the whole world."""

    def __init__(self):
        self._frames_frozen = 0
        self._flash_frames = 0
        self._thawed = False

    # --------------------------------------------------------------- reading

    @property
    def frozen(self) -> bool:
        """True while the world is stopped - the one predicate the frame's
        motion rules read."""
        return self._frames_frozen > 0

    @property
    def frames_frozen(self) -> int:
        """Frozen frames left, never negative."""
        return self._frames_frozen

    @property
    def thawed(self) -> bool:
        """True on the ONE frame the countdown ran out (and only then): the
        kernel turns it into ``SPEECH_STOP``. Cleared by every ``update``, so
        it cannot outlive the frame that earned it."""
        return self._thawed

    @property
    def flashing(self) -> bool:
        """True while the overlay still has something to draw."""
        return self._flash_frames > 0

    @property
    def flash_alpha(self) -> int:
        """The overlay's opacity, falling linearly to zero over
        ``TIME_FREEZE_FLASH_FRAMES`` (issue #13's own words). Zero means "draw
        nothing", which is how the kernel skips the blit on every other frame
        of the run."""
        if self._flash_frames <= 0:
            return 0
        return (TIME_FREEZE_FLASH_ALPHA * self._flash_frames
                // TIME_FREEZE_FLASH_FRAMES)

    # ------------------------------------------------------------- commands

    def begin(self, frames: int) -> None:
        """Stop the world for ``frames`` frames and flash.

        A second activation while already frozen RESTARTS the countdown rather
        than stacking onto it or being refused: it costs the whole cooldown
        again, so it is never free, and "the clock was set again" is a rule a
        player can predict. Nothing here can be reached while the weapon's bar
        is empty, which is why this is a restart and not a cap."""
        self._frames_frozen = max(0, int(frames))
        self._flash_frames = TIME_FREEZE_FLASH_FRAMES
        self._thawed = False

    def cancel(self) -> None:
        """End the freeze with no cue and no flash: what a level boundary or a
        new run wants (``GameField.clear_objects``), because the next level must
        not inherit the last one's stopped clock. The weapon's meter is
        deliberately left alone - the sweep hands every bar back anyway
        (``Weapon.reset_active``), and a freeze that was mid-flight when the
        level ended is not a debt."""
        self._frames_frozen = 0
        self._flash_frames = 0
        self._thawed = False

    # ------------------------------------------------------------ simulation

    def update(self) -> None:
        """Tick one frame of playing time.

        The kernel calls this AFTER every mover has had its (possibly skipped)
        frame, so a freeze of N frames really is N frames of stopped world, and
        BEFORE the sound-loop sync, so the tick-tock stops and STOP is spoken on
        the very frame the world starts moving again."""
        self._thawed = False
        if self._frames_frozen > 0:
            self._frames_frozen -= 1
            self._thawed = self._frames_frozen == 0
        if self._flash_frames > 0:
            self._flash_frames -= 1