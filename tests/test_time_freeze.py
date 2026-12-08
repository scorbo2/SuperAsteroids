"""The world's stopwatch (``entities/time_freeze.py``) - issue #13's countdown.

Three numbers and no geometry: how much frozen time is left, how much flash is
left, and the one-frame report that the freeze ran out. The kernel side (which
objects the freeze holds still, and what it says out loud) is
``tests/test_game_state_time_freeze.py``; the meter that gates the next freeze
is ``tests/test_time_freeze_weapon.py``.

What is worth pinning here and nowhere else:

  - a freeze of N frames is N frames of stopped world: the countdown decrements
    once per tick and never runs the world's motion twice or none of it;
  - ``thawed`` fires on EXACTLY one frame, because the kernel turns it into the
    STOP cue and a two-frame report would say it twice;
  - the flash is a SEPARATE, shorter clock than the freeze, and it falls to
    zero on the table's frame count - zero is the kernel's "draw nothing";
  - a second ``begin`` restarts rather than stacks, and ``cancel`` leaves no
    cue and no flash behind (a level boundary is not an event).
"""

import pytest

from superasteroids.constants import (
    TIME_FREEZE_FLASH_ALPHA,
    TIME_FREEZE_FLASH_FRAMES,
)
from superasteroids.entities.time_freeze import TimeFreeze


class TestFreshStopwatch:
    def test_a_brand_new_stopwatch_should_hold_the_world_still_not(self):
        # GIVEN a stopwatch nobody has started, THEN the world moves, nothing
        # flashes and nothing has thawed - the state a brand-new run begins in:
        stopwatch = TimeFreeze()

        assert stopwatch.frozen is False
        assert stopwatch.frames_frozen == 0
        assert stopwatch.flashing is False
        assert stopwatch.flash_alpha == 0
        assert stopwatch.thawed is False


class TestCountdown:
    def test_begin_should_stop_the_world_for_exactly_the_frames_asked(self):
        # GIVEN a stopwatch, WHEN it is started for 5 frames, THEN it is frozen
        # for those 5 ticks and thawed on the 5th - the count the kernel drives
        # is the count the world spends stopped, not one off it:
        stopwatch = TimeFreeze()

        stopwatch.begin(5)

        assert stopwatch.frozen is True
        assert stopwatch.frames_frozen == 5

        for _ in range(4):
            stopwatch.update()
            assert stopwatch.frozen is True
            assert stopwatch.thawed is False

        stopwatch.update()  # the fifth and last frozen frame

        assert stopwatch.frames_frozen == 0
        assert stopwatch.frozen is False
        assert stopwatch.thawed is True

    def test_thawed_should_be_reported_on_exactly_one_frame(self):
        # GIVEN a freeze that has just run out, THEN the report is True on that
        # frame alone: the kernel plays SPEECH_STOP off it, and a report that
        # outlived its frame would say STOP again on the next one:
        stopwatch = TimeFreeze()
        stopwatch.begin(2)
        stopwatch.update()
        stopwatch.update()

        assert stopwatch.thawed is True

        stopwatch.update()

        assert stopwatch.thawed is False

    def test_ticks_after_the_freeze_should_never_drive_the_count_negative(self):
        # GIVEN a world already moving, THEN a hundred more ticks leave the
        # countdown at zero rather than at -100: ``frozen`` is ``> 0``, but the
        # number is also what a test (and the HUD, someday) reads:
        stopwatch = TimeFreeze()

        for _ in range(100):
            stopwatch.update()

        assert stopwatch.frames_frozen == 0
        assert stopwatch.frozen is False

    @pytest.mark.parametrize("frames", [-5, 0])
    def test_begin_should_refuse_to_store_a_negative_freeze(self, frames):
        # GIVEN a caller handing over nonsense (no power level can produce it,
        # but the verb takes an int from the kernel), THEN the stopwatch clamps
        # instead of freezing "for -5 frames", which reads as unfrozen anyway
        # but would leave a negative number lying about the world's state:
        stopwatch = TimeFreeze()

        stopwatch.begin(frames)

        assert stopwatch.frames_frozen == max(0, frames)
        assert stopwatch.frozen is False

    def test_a_second_begin_should_restart_rather_than_stack(self):
        # GIVEN a world that is already stopped, WHEN it is frozen again, THEN
        # the countdown is SET to the new length rather than added to the old
        # one - the rule the field verb documents, and the reason a re-arming
        # press costs the whole cooldown instead of buying extra freeze:
        stopwatch = TimeFreeze()
        stopwatch.begin(10)
        for _ in range(6):
            stopwatch.update()

        stopwatch.begin(3)

        assert stopwatch.frames_frozen == 3


class TestCancel:
    def test_cancel_should_end_the_freeze_with_no_cue_and_no_flash(self):
        # GIVEN a freeze in flight with a flash still burning, WHEN the level
        # boundary cancels it, THEN the world moves at once and there is nothing
        # left to draw or to hear - the next level inherits neither:
        stopwatch = TimeFreeze()
        stopwatch.begin(60)
        stopwatch.update()

        stopwatch.cancel()

        assert stopwatch.frozen is False
        assert stopwatch.frames_frozen == 0
        assert stopwatch.flashing is False
        assert stopwatch.flash_alpha == 0
        assert stopwatch.thawed is False

        stopwatch.update()  # and it stays thawed
        assert stopwatch.frozen is False


class TestFlash:
    def test_the_flash_should_fall_linearly_to_zero_over_the_table_frames(self):
        # GIVEN a fresh activation, THEN the overlay starts at the table's peak
        # alpha and decays by a fixed step per frame, reaching exactly zero on
        # TIME_FREEZE_FLASH_FRAMES (issue #13: "alpha decreasing linearly to 0
        # over 30 frames"):
        stopwatch = TimeFreeze()

        stopwatch.begin(10)

        assert stopwatch.flash_alpha == TIME_FREEZE_FLASH_ALPHA

        seen = [stopwatch.flash_alpha]
        for _ in range(TIME_FREEZE_FLASH_FRAMES):
            stopwatch.update()
            seen.append(stopwatch.flash_alpha)

        assert seen == sorted(seen, reverse=True)  # never brightens again
        assert seen[-1] == 0
        assert stopwatch.flashing is False

    def test_the_flash_is_its_own_clock_and_ignores_the_freeze_length(self):
        # GIVEN a 300-frame freeze, THEN the flash is still gone long before it
        # does: the two are separate counters on purpose, so a long freeze is
        # not a long stain over the HUD:
        stopwatch = TimeFreeze()
        stopwatch.begin(300)
        for _ in range(TIME_FREEZE_FLASH_FRAMES):
            stopwatch.update()

        assert stopwatch.frozen is True
        assert stopwatch.flash_alpha == 0

    def test_a_cancelled_freeze_should_not_flash_either(self):
        # GIVEN a freeze cancelled before its flash had run out, THEN there is
        # nothing to draw: ``cancel`` clears the flash clock with the countdown:
        stopwatch = TimeFreeze()
        stopwatch.begin(10)
        stopwatch.update()

        stopwatch.cancel()

        assert stopwatch.flash_alpha == 0