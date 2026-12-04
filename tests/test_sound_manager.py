"""The sound manager: the global switch, the loop ledger, and graceful ruin.

Spec: SuperAsteroids2.md -> "Sound". Three behaviours are the reason this class
exists instead of a dict of Sounds: (a) a machine with no audio - or a missing
assets/ directory - must degrade to silence with a warning rather than crash,
(b) the per-frame `set_active_loops` call must only touch loops that CHANGED, or
the saucer hum would stutter 60 times a second, and (c) the spoken weapon names
in `assets/speech/` must not talk over each other while still mixing with the
effects they fire alongside.

These tests never load the shipped WAVs: the whole point is the manager's own
bookkeeping, so the "device" and the "sounds" are both faked.
"""

import pathlib

import pytest

import superasteroids.sound as sound_module
from superasteroids.sound import (
    ALL_SFX,
    ALL_SOUNDS,
    ALL_SPEECH,
    SFX_POWERUP_COLLECTED,
    SFX_THRUSTERS,
    SFX_UFO,
    SPEECH_CANNON,
    SPEECH_FUEL_LOW,
    SPEECH_LASER,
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

    def test_a_missing_sound_directory_should_cost_silence_not_a_crash(
            self, monkeypatch, capsys):
        # GIVEN a manager pointed at BOTH of its directories and neither of
        # them existing, THEN the manager still constructs, warns once per
        # directory, and knows no cues. The spec makes audio failures
        # non-fatal; this is the whole game running on a checkout with no
        # assets/ folder at all:
        monkeypatch.setattr(SoundManager, "_ensure_mixer",
                            staticmethod(lambda: True))
        manager = SoundManager(sfx_dir=pathlib.Path("/no/such/sfx_directory"),
                               speech_dir=pathlib.Path("/no/such/speech_dir"))
        warnings = capsys.readouterr().err
        assert manager.sound_on is True
        assert manager._sounds == {}
        assert warnings.count("sound directory not found") == 2
        manager.play(SFX_UFO)  # must not raise

    def test_each_cue_should_load_from_its_own_directory(self, monkeypatch,
                                                        tmp_path):
        # GIVEN two real (empty) directories and a stand-in for the loader,
        # THEN every effect name is looked up under the sfx directory and every
        # spoken name under the speech one. The manager keeps ONE name->Sound
        # dict so no call site has to know which folder a cue was recorded
        # into - which also means a cue declared as the wrong kind loads
        # nothing and fails silently, so the routing is pinned here:
        monkeypatch.setattr(SoundManager, "_ensure_mixer",
                            staticmethod(lambda: True))
        sfx_dir = tmp_path / "sfx"
        speech_dir = tmp_path / "speech"
        sfx_dir.mkdir()
        speech_dir.mkdir()
        loaded = []
        monkeypatch.setattr(sound_module.pygame.mixer, "Sound",
                            lambda path: loaded.append(path) or object())

        SoundManager(sfx_dir=sfx_dir, speech_dir=speech_dir)

        home = {pathlib.Path(path).stem: pathlib.Path(path).parent
                for path in loaded}
        assert set(home) == set(ALL_SOUNDS)
        assert all(home[name] == sfx_dir for name in set(ALL_SFX)), \
            "an effect must live in the sfx directory"
        assert all(home[name] == speech_dir for name in ALL_SPEECH), \
            "a spoken weapon name must live in the speech directory"


class TestVoices:
    """The spoken weapon names: one at a time, but never alone.

    A voice is an ordinary one-shot cue in every other respect (the F2 switch
    mutes it, a missing file mutes it), so these tests only pin the two rules
    the speech pack actually needs: a voice mixes with an effect, and it does
    not mix with another voice.
    """

    def test_a_voice_should_mix_with_an_effect_cue(self, manager):
        # GIVEN a weapon name and the pickup cue of the same frame, THEN both
        # are fired and the voice is left alone. The pairing IS the feature -
        # the bang says "you got it", the name says "got what" - so an effect
        # must never be able to duck a voice (or vice versa):
        _give(manager, SPEECH_CANNON, SFX_POWERUP_COLLECTED)

        manager.play(SPEECH_CANNON)
        manager.play(SFX_POWERUP_COLLECTED)

        assert manager._sounds[SPEECH_CANNON].one_shots == 1
        assert manager._sounds[SFX_POWERUP_COLLECTED].one_shots == 1
        assert manager._sounds[SPEECH_CANNON].stops == 0

    def test_a_newer_voice_should_cut_off_the_one_before_it(self, manager):
        # GIVEN one weapon name still talking and a second switch, THEN the
        # first clip is stopped before the second starts. Two names at once is
        # not a faster announcement, it is two names nobody can make out:
        _give(manager, SPEECH_CANNON, SPEECH_LASER)

        manager.play(SPEECH_CANNON)
        manager.play(SPEECH_LASER)

        assert manager._sounds[SPEECH_CANNON].stops == 1
        assert manager._sounds[SPEECH_LASER].one_shots == 1

    def test_a_fuel_warning_should_duck_voices_like_any_other_voice(
            self, manager):
        # GIVEN the issue #8 fuel warnings sharing assets/speech/ with the
        # weapon names, THEN they obey the same one-at-a-time rule: a
        # warning cuts a name off mid-sentence, and the next name cuts the
        # warning off in turn - two spoken clips at once is soup either way
        # round:
        _give(manager, SPEECH_CANNON, SPEECH_FUEL_LOW, SPEECH_LASER)

        manager.play(SPEECH_CANNON)
        manager.play(SPEECH_FUEL_LOW)   # the tank talks over the name
        manager.play(SPEECH_LASER)      # ...and gets talked over in turn

        assert manager._sounds[SPEECH_CANNON].stops == 1
        assert manager._sounds[SPEECH_FUEL_LOW].stops == 1
        assert manager._sounds[SPEECH_LASER].one_shots == 1

    def test_a_voice_should_cut_itself_off_when_it_is_said_again(self,
                                                                manager):
        # GIVEN a switch away and back inside one clip's length, THEN the name
        # restarts rather than being swallowed by the copy already playing -
        # the player asked to hear it twice, they hear it twice:
        _give(manager, SPEECH_CANNON)

        manager.play(SPEECH_CANNON)
        manager.play(SPEECH_CANNON)

        assert manager._sounds[SPEECH_CANNON].stops == 1
        assert manager._sounds[SPEECH_CANNON].one_shots == 2

    def test_a_voice_should_stay_silent_while_the_switch_is_off(self, manager):
        # GIVEN F2 muted and a weapon switch, THEN the clip is not even started
        # (and so cannot cut off the previous one). The global switch covers
        # the speech pack exactly as it covers the effects - the spoken names
        # are not a separate volume:
        _give(manager, SPEECH_CANNON, SPEECH_LASER)
        manager.toggle()

        manager.play(SPEECH_CANNON)
        manager.play(SPEECH_LASER)

        assert manager._sounds[SPEECH_CANNON].one_shots == 0
        assert manager._sounds[SPEECH_LASER].one_shots == 0
        assert manager._sounds[SPEECH_CANNON].stops == 0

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
