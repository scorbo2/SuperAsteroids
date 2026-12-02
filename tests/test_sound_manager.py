"""The sound manager: the global switch, the loop ledger, and graceful ruin.

Spec: SuperAsteroids2.md -> "Sound". Two behaviours are the reason this class
exists instead of a dict of Sounds: (a) a machine with no audio - or a missing
sfx/ directory - must degrade to silence with a warning rather than crash, and
(b) the per-frame `set_active_loops` call must only touch loops that CHANGED, or
the saucer hum would stutter 60 times a second.

These tests never load the shipped WAVs: the whole point is the manager's own
bookkeeping, so the "device" and the "sounds" are both faked.
"""

import pathlib

import pytest

import superasteroids.sound as sound_module
from superasteroids.sound import (
    ALL_SOUNDS,
    SFX_THRUSTERS,
    SFX_UFO,
    SoundManager,
)


class FakeSoundObject:
    """A ``pygame.mixer.Sound`` stand-in that records loop/one-shot use."""

    def __init__(self):
        self.loop_starts = 0
        self.stops = 0
        self.one_shots = 0

    def play(self, loops=0):
        if loops == -1:
            self.loop_starts += 1
        else:
            self.one_shots += 1

    def stop(self):
        self.stops += 1


@pytest.fixture
def manager(monkeypatch):
    """A manager with a working 'device' but NO files loaded.

    ``_ensure_mixer`` is stubbed to True so the tests exercise the playback
    paths, and no sfx directory is ever read, so a missing or renamed WAV can
    never break this file (test_assets.py owns that contract).
    """
    monkeypatch.setattr(SoundManager, "_ensure_mixer",
                        staticmethod(lambda: True))
    made = SoundManager(sound_on=True)
    made._sounds = {}
    return made


def _give(manager, *names):
    for name in names:
        manager._sounds[name] = FakeSoundObject()
    return manager


class TestTheGlobalSwitch:
    def test_a_manager_should_start_with_the_switch_it_was_handed(self,
                                                                monkeypatch):
        # GIVEN --nosound (sound_on=False), THEN the manager reports itself off
        # from the first frame. The app's HUD reads this property, so the switch
        # has exactly one source of truth:
        monkeypatch.setattr(SoundManager, "_ensure_mixer",
                            staticmethod(lambda: True))
        assert SoundManager(sound_on=False).sound_on is False
        assert SoundManager(sound_on=True).sound_on is True

    def test_toggling_should_flip_and_report_the_new_state(self, manager):
        # GIVEN F2, THEN the switch flips and the call returns the NEW value
        # (the app uses the return to update nothing - the HUD re-reads the
        # property - but a stale return value would be a trap):
        assert manager.toggle() is False
        assert manager.sound_on is False
        assert manager.toggle() is True

    def test_a_one_shot_should_be_silent_while_the_switch_is_off(self,
                                                                manager):
        # GIVEN the switch off and a loaded effect, THEN play() touches nothing.
        # A sound that leaks through the switch could not be explained to the
        # player who just pressed F2:
        _give(manager, SFX_UFO)
        manager.toggle()  # -> off
        manager.play(SFX_UFO)
        assert manager._sounds[SFX_UFO].one_shots == 0

    def test_a_one_shot_should_play_once_when_the_switch_is_on(self, manager):
        _give(manager, SFX_UFO)
        manager.play(SFX_UFO)
        assert manager._sounds[SFX_UFO].one_shots == 1


class TestUnknownAndUnavailable:
    def test_an_unknown_effect_name_should_be_silent_not_fatal(self, manager):
        # GIVEN a name that never loaded (or was never declared), THEN play()
        # shrugs. A KeyError here would turn an audio hiccup at startup into a
        # crash in the middle of a frame:
        manager.play("no_such_sound")
        assert manager.has_sound("no_such_sound") is False

    def test_a_missing_sfx_directory_should_cost_silence_not_a_crash(
            self, monkeypatch, capsys):
        # GIVEN a manager pointed at a directory that does not exist, THEN the
        # manager still constructs, warns once, and knows no sounds. The spec
        # makes audio failures non-fatal; this is the whole game running on a
        # checkout without the sfx/ folder:
        monkeypatch.setattr(SoundManager, "_ensure_mixer",
                            staticmethod(lambda: True))
        manager = SoundManager(sfx_dir=pathlib.Path("/no/such/sfx_directory"))
        warnings = capsys.readouterr().err
        assert manager.sound_on is True
        assert manager._sounds == {}
        assert "sfx directory not found" in warnings
        manager.play(SFX_UFO)  # must not raise

    def test_a_dead_audio_device_should_be_survivable(self, monkeypatch,
                                                   capsys):
        # GIVEN a mixer that cannot initialise at all (a headless box with no
        # audio device), THEN `_ensure_mixer` reports the failure once and every
        # playback method becomes a no-op. This is the path the SDL dummy driver
        # cannot exercise, so the failure branch is driven by hand:
        monkeypatch.setattr(sound_module.pygame.mixer, "get_init",
                            lambda: None)

        def explode():
            raise sound_module.pygame.error("no audio device")

        monkeypatch.setattr(sound_module.pygame.mixer, "init", explode)
        assert SoundManager._ensure_mixer() is False

    def test_a_sound_that_failed_to_load_should_be_remembered_as_absent(
            self, monkeypatch, tmp_path):
        # GIVEN a sfx directory with nothing usable in it, THEN every declared
        # effect is warned about and none is loaded - so `has_sound` and every
        # later play() agree with reality instead of retrying per frame:
        monkeypatch.setattr(SoundManager, "_ensure_mixer",
                            staticmethod(lambda: True))
        monkeypatch.setattr(sound_module.pygame.mixer, "Sound",
                            lambda path: (_ for _ in ()).throw(
                                __import__("pygame").error("bad wav")))
        manager = SoundManager(sfx_dir=tmp_path)
        assert manager._sounds == {}
        assert not any(manager.has_sound(name) for name in ALL_SOUNDS)


class TestLoopLedger:
    def test_a_new_loop_should_be_started_once(self, manager):
        # GIVEN the game asking for the thruster loop, THEN the effect is started
        # with loops=-1 (forever):
        _give(manager, SFX_THRUSTERS)
        manager.set_active_loops(frozenset({SFX_THRUSTERS}))
        assert manager._sounds[SFX_THRUSTERS].loop_starts == 1

    def test_an_unchanged_set_should_not_restart_a_running_loop(self,
                                                               manager):
        # GIVEN the same request repeated for a hundred frames (which is exactly
        # what the game state does), THEN the loop is started ONCE. Re-issuing
        # play() per frame would stutter the thruster hum into static:
        _give(manager, SFX_THRUSTERS)
        for _ in range(100):
            manager.set_active_loops(frozenset({SFX_THRUSTERS}))
        assert manager._sounds[SFX_THRUSTERS].loop_starts == 1

    def test_a_leaving_loop_should_be_stopped_once(self, manager):
        # GIVEN the thruster loop requested and then dropped, THEN the effect is
        # stopped exactly once and the ledger forgets it:
        _give(manager, SFX_THRUSTERS)
        manager.set_active_loops(frozenset({SFX_THRUSTERS}))
        manager.set_active_loops(frozenset())
        assert manager._sounds[SFX_THRUSTERS].stops == 1

    def test_several_loops_should_coexist(self, manager):
        # GIVEN a ship thrusting while a saucer is on screen, THEN both loops run
        # at once (the spec's "several loops" case) and stopping one leaves the
        # other alone:
        _give(manager, SFX_THRUSTERS, SFX_UFO)
        manager.set_active_loops(frozenset({SFX_THRUSTERS, SFX_UFO}))
        manager.set_active_loops(frozenset({SFX_UFO}))
        assert manager._sounds[SFX_UFO].loop_starts == 1
        assert manager._sounds[SFX_UFO].stops == 0
        assert manager._sounds[SFX_THRUSTERS].stops == 1

    def test_turning_the_sound_off_should_stop_what_is_playing(self, manager):
        # GIVEN a running loop and F2, THEN the audible loop stops immediately
        # while the REQUEST is remembered. On the way back on, the loop resumes
        # without the game state having to re-ask (spec: one global switch, and
        # the state keeps asking every frame anyway):
        _give(manager, SFX_THRUSTERS)
        manager.set_active_loops(frozenset({SFX_THRUSTERS}))
        manager.toggle()
        assert manager._sounds[SFX_THRUSTERS].stops == 1
        manager.toggle()
        assert manager._sounds[SFX_THRUSTERS].loop_starts == 2

    def test_stop_loops_should_silence_everything(self, manager):
        # GIVEN the app leaving a mode (pause, game over, title), THEN every loop
        # stops so nothing can outlive the mode that started it:
        _give(manager, SFX_THRUSTERS, SFX_UFO)
        manager.set_active_loops(frozenset({SFX_THRUSTERS, SFX_UFO}))
        manager.stop_loops()
        assert manager._sounds[SFX_THRUSTERS].stops == 1
        assert manager._sounds[SFX_UFO].stops == 1

    def test_a_requested_loop_that_never_loaded_should_be_ignored(self,
                                                                 manager):
        # GIVEN the game asking for a loop whose file is missing, THEN nothing is
        # played and nothing crashes. The desired/active ledger still records the
        # request, so a later load success would just work:
        manager.set_active_loops(frozenset({SFX_UFO}))
        assert manager._active_loops == set()
        manager.play(SFX_UFO)
