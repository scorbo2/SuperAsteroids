"""The application shell: the mode graph, the window rules, the frame loop.

Spec: SuperAsteroids2.md -> "Game modes", "Window management", "Sound". The
state machine is small enough to test exhaustively: every transition, who gets
notified, and what survives.

The window itself is fake - pygame.display.set_mode is replaced with a plain
surface and the sound bank with a recorder - so these tests exercise the app's
decisions (which size to request, which SFX to play, when to rebuild the sky)
without a display, exactly like the --test boot check does.
"""

import pygame
import pytest

from superasteroids import app as app_module
from superasteroids.app import SuperAsteroidsApp
from superasteroids.constants import (
    FUEL_CONSUMPTION_PER_FRAME,
    FUEL_MAX,
    FPS,
    FRIENDLY_FIRE_MESSAGE,
    GRAVITY_WELL_FRIENDLY_FIRE_MESSAGE,
    MAX_WEAPON_POWER,
    MINE_FRIENDLY_FIRE_MESSAGE,
    MIN_WINDOW_HEIGHT,
    MIN_WINDOW_WIDTH,
    NEWTONIAN_FRICTION,
    UNLIMITED_FUEL_CONSUMPTION_PER_FRAME,
)
from superasteroids.sound import (
    SFX_SHIP_DESTROYED_ASTEROID,
    SFX_SHIP_DESTROYED_FRIENDLY_FIRE,
    SFX_TITLE_SCREEN,
)
from superasteroids.states import (
    GameOverState,
    GameState,
    HelpScreenState,
    PauseState,
    TitleScreenState,
)
from superasteroids.weapons import WEAPON_TYPES

from fakes import FakeSound, FakeUfo


@pytest.fixture
def set_mode_calls(monkeypatch):
    """Capture every pygame.display.set_mode() request, hand back a surface.

    The whole point is to see WHEN the app thinks it must resize the window: the
    spec's implementation warning says calling set_mode() in response to a legal
    resize makes the window unresizable, so "no call" is often the assertion.

    ``display.flip`` is stubbed in the same place: without a real window there is
    nothing to page-flip, and the frame loop's behaviour is what is under test.
    """
    calls = []

    def fake_set_mode(size, flags=0):
        calls.append((size, flags))
        return pygame.Surface(size)

    monkeypatch.setattr(pygame.display, "set_mode", fake_set_mode)
    monkeypatch.setattr(pygame.display, "flip", lambda: None)
    monkeypatch.setattr(pygame.display, "set_caption", lambda *args: None)
    return calls


@pytest.fixture
def app(set_mode_calls, monkeypatch):
    """A real SuperAsteroidsApp: real state machine, stubbed sound bank."""
    # The 25 WAV loads are SoundManager's business (tests/test_sound_manager.py);
    # here they would only cost time and hide the app's own calls.
    monkeypatch.setattr(app_module, "SoundManager",
                        lambda sound_on=True: FakeSound())
    return SuperAsteroidsApp()


def _key(key):
    return pygame.event.Event(pygame.KEYDOWN, {"key": key})


@pytest.fixture
def two_monitors(monkeypatch):
    """A dual-head desktop: a 1920-wide primary with a 1280-wide second."""
    monkeypatch.setattr(pygame.display, "get_desktop_sizes",
                        lambda: [(1920, 1080), (1280, 1024)])


class TestModeGraph:
    def test_the_app_should_open_on_the_title_screen(self, app):
        # GIVEN a freshly built app, THEN the mode is Title (spec: "Mode: Title"
        # is the startup mode) and nothing has been frozen yet:
        assert isinstance(app.state, TitleScreenState)
        assert app._paused_state is None

    def test_to_game_should_start_a_brand_new_level(self, app):
        # GIVEN a game in progress, THEN to_game() throws it away and builds a
        # fresh GameState. The spec says the title screen's START begins a NEW
        # game, so a leftover frozen level must never leak into it:
        app.to_game()
        first = app.state
        assert isinstance(first, GameState)
        app.to_pause()
        app.to_game()
        assert isinstance(app.state, GameState)
        assert app.state is not first
        assert app._paused_state is None

    def test_to_help_should_swap_the_mode_and_leave_the_world_alone(self, app):
        # GIVEN the title screen, THEN to_help() installs the Help mode and
        # touches nothing else: no frozen game to keep or drop (to_title()
        # already discarded one), and no loop to silence (issue #10's screen
        # is reachable from this one door only):
        app.sound.active_loops.add("engine_loop")

        app.to_help()

        assert isinstance(app.state, HelpScreenState)
        assert app._paused_state is None
        # The loops were already stopped on the way INTO the title screen, so
        # this transition neither starts nor stops any - it only changes mode.
        assert app.sound.active_loops == {"engine_loop"}

    def test_to_pause_should_freeze_the_current_game(self, app):
        # GIVEN a running game, THEN Pause saves that exact GameState object for
        # resume() and gives the mode a chance to drop its held keys (on_pause)
        # before the freeze:
        app.to_game()
        game = app.state
        on_pause_calls = []
        game.on_pause = lambda: on_pause_calls.append(True)
        app.to_pause()
        assert isinstance(app.state, PauseState)
        assert app._paused_state is game
        assert on_pause_calls == [True]

    def test_resume_should_restore_the_frozen_game_by_identity(self, app):
        # GIVEN a paused game, THEN resume() puts back the SAME GameState object
        # - not a copy and not a rebuild - because the spec's "frozen in place"
        # means the player's score, fuel, weapons, rocks and all must be exactly
        # where they were:
        app.to_game()
        game = app.state
        game.score = 12345
        app.to_pause()
        app.resume()
        assert app.state is game
        assert app.state.score == 12345
        assert app._paused_state is None

    def test_resume_without_a_frozen_game_should_change_nothing(self, app):
        # GIVEN the title screen and nothing frozen, THEN resume() is a no-op
        # rather than a crash or a jump into Game Mode. The P/ESC hotkey can reach
        # the app from any mode:
        before = app.state
        app.resume()
        assert app.state is before

    def test_to_title_should_drop_a_frozen_game_and_its_loops(self, app):
        # GIVEN a paused game, THEN going back to Title discards the frozen level
        # and silences the engine/thrust loops, which would otherwise keep humming
        # under the title screen (the spec's loops follow Game Mode):
        app.to_game()
        app.to_pause()
        app.sound.active_loops.add("engine_loop")
        app.to_title()
        assert isinstance(app.state, TitleScreenState)
        assert app._paused_state is None
        assert app.sound.active_loops == set()

    def test_to_game_over_should_remember_the_special_message(self, app):
        # GIVEN a death with a special message (later stages), THEN Game Over
        # shows that message instead of "Game Over":
        app.to_game()
        app.to_game_over("You flew into that on purpose.")
        assert isinstance(app.state, GameOverState)
        assert app.state.special_message == "You flew into that on purpose."

    def test_the_game_over_screen_should_carry_the_dying_run_s_numbers(
            self, app):
        # GIVEN a run in which the craft fired twice, hit once and killed one
        # saucer, THEN the Game Over screen holds a report describing THAT run
        # (issue #9). The hand-off must happen before the state swap: the
        # finished GameState is dropped here, and to_game() builds a brand-new
        # world, so a report read afterwards would describe nothing:
        app.to_game()
        game = app.state
        game._score.record_shot("Cannon")
        game._score.record_shot("Cannon")
        game._score.record_hit()
        game._game_time_frames = 5 * FPS
        saucer = FakeUfo(200.0, 200.0)
        game._field.ufos = [saucer]
        game._field.destroy_ufo(saucer)

        app.to_game_over(None)

        report = app.state.report
        assert (report.shots_fired, report.asteroids_hit,
                report.ufo_kills) == (2, 1, 1)
        assert report.game_time_seconds == 5
        assert report.favorite_weapon == "Cannon"

    def test_a_game_over_from_a_mode_with_no_run_should_report_nothing(
            self, app):
        # GIVEN no game in progress (the title screen is the outgoing mode),
        # THEN the screen still builds, with no report: the app asks whatever
        # mode it is replacing, so "I have no run" has to be a plain None
        # rather than an AttributeError on the way out of a mode change:
        assert isinstance(app.state, TitleScreenState)

        app.to_game_over(None)

        assert isinstance(app.state, GameOverState)
        assert app.state.report is None

    def test_the_run_report_should_be_replaced_by_the_next_run(self, app):
        # GIVEN a finished run, THEN restarting hands the NEW game a clean
        # slate - the old report belongs to the old run only, and a report that
        # leaked into the next GameState would show last run's score on this
        # run's HUD:
        app.to_game()
        app.state._score.record_shot("Cannon")
        app.to_game_over(None)
        first_report = app.state.report

        app.to_game()

        assert first_report.shots_fired == 1
        assert app.state.run_report().shots_fired == 0

    @pytest.mark.parametrize("message", [
        FRIENDLY_FIRE_MESSAGE,
        MINE_FRIENDLY_FIRE_MESSAGE,
        GRAVITY_WELL_FRIENDLY_FIRE_MESSAGE,
    ])
    def test_a_friendly_fire_death_should_play_the_friendly_fire_blast(
            self, app, message):
        # GIVEN each of the three self-inflicted deaths (own shot, own mine, own
        # gravity well), THEN the distinct friendly-fire SFX is the one heard
        # (spec: Sound - "only used when... shot by their own projectile"):
        app.to_game()
        app.to_game_over(message)
        assert app.sound.count(SFX_SHIP_DESTROYED_FRIENDLY_FIRE) == 1
        assert app.sound.count(SFX_SHIP_DESTROYED_ASTEROID) == 0

    @pytest.mark.parametrize("message", [
        None, "You flew into that on purpose.",
        "Killed by a UFO missile.", "Shot down by a UFO.",
    ])
    def test_every_other_death_should_play_the_generic_blast(self, app,
                                                            message):
        # GIVEN an ordinary death (rock, saucer, saucer fire) or the plain Game
        # Over line, THEN the generic explosion plays once and the friendly-fire
        # cue stays silent:
        app.to_game()
        app.to_game_over(message)
        assert app.sound.count(SFX_SHIP_DESTROYED_ASTEROID) == 1
        assert app.sound.count(SFX_SHIP_DESTROYED_FRIENDLY_FIRE) == 0

    def test_any_game_over_should_silence_the_loops(self, app):
        # GIVEN a game with the engine loop live, THEN dying stops the loops: a
        # ship wreck floating on the Game Over screen must not idle in "loop"
        # sounds forever:
        app.to_game()
        app.sound.set_active_loops(["engine_loop", "thrust_loop"])
        app.to_game_over(None)
        assert app.sound.active_loops == set()

    def test_quitting_should_end_the_main_loop(self, app):
        # GIVEN a running app, THEN quit() flips the loop condition (and run()
        # reports the exit code 0 the spec demands for a normal termination):
        assert app._running is True
        app.quit()
        assert app._running is False


class TestWindowRules:
    def test_a_legal_resize_should_not_re_request_the_display_mode(
            self, app, set_mode_calls):
        # GIVEN a resize to a size at or above the MIN_WINDOW_* minimum, THEN
        # the app does NOT call set_mode(). pygame has already resized the
        # surface, and
        # the spec's implementation warning says fighting the window manager's
        # resize gesture makes the window unresizable:
        before = len(set_mode_calls)
        app._on_video_resize((MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT))
        app._on_video_resize((1920, 1080))
        assert len(set_mode_calls) == before

    def test_an_under_minimum_resize_should_be_pushed_back_up(self, app,
                                                             set_mode_calls):
        # GIVEN a drag below the minimum, THEN set_mode() is called exactly once
        # with the clamped size, and each axis is clamped independently (a wide,
        # stubby window keeps its width):
        app._on_video_resize((100, 100))
        assert set_mode_calls[-1] == ((MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT),
                                      pygame.RESIZABLE)
        app._on_video_resize((1000, 50))
        assert set_mode_calls[-1][0] == (1000, MIN_WINDOW_HEIGHT)

    def test_the_starfield_should_be_regenerated_for_new_window_area(
            self, app):
        # GIVEN the drawing area growing, THEN a new Starfield covers the whole
        # new size (spec: "the game may regenerate the entire starfield to cover
        # new areas"):
        old = app.starfield
        app.screen = pygame.Surface((1000, 700))
        app._rebuild_starfield()
        assert app.starfield is not old
        assert app._starfield_size == (1000, 700)

    def test_a_repeated_resize_to_the_same_size_should_leave_the_sky_alone(
            self, app):
        # GIVEN a VIDEORESIZE that does not change the size (they arrive in
        # bursts while the user drags an edge), THEN the field is NOT re-scattered
        # - otherwise the background shimmers for the whole drag:
        old = app.starfield
        app._rebuild_starfield()
        app._rebuild_starfield()
        assert app.starfield is old

    def test_the_fullscreen_fallback_should_survive_a_driver_that_refuses(
            self, app, monkeypatch, capsys):
        # GIVEN a driver that cannot go full screen (the dummy driver raises),
        # THEN the app warns on stderr and keeps playing windowed instead of
        # crashing. This is the only reason a headless --test run can boot at all:
        def refuse(size, flags=0):
            raise pygame.error("no fullscreen")

        monkeypatch.setattr(pygame.display, "set_mode", refuse)
        app._enter_fullscreen()
        assert app._is_fullscreen is False
        assert "could not enter full screen" in capsys.readouterr().err

    def test_f11_should_toggle_fullscreen_and_restore_the_window_size(
            self, app, set_mode_calls, two_monitors):
        # GIVEN a windowed 800x600 game on a 1920x1080 desktop, THEN the first
        # F11 requests the desktop size with FULLSCREEN and the second asks for
        # the saved window geometry back with RESIZABLE (spec: "toggling back
        # restores the previous size and position"):
        app._window_size = (800, 600)
        app._handle_window_events([_key(pygame.K_F11)])
        assert app._is_fullscreen is True
        assert set_mode_calls[-1] == ((1920, 1080), pygame.FULLSCREEN)
        app._handle_window_events([_key(pygame.K_F11)])
        assert app._is_fullscreen is False
        assert set_mode_calls[-1] == ((800, 600), pygame.RESIZABLE)

    def test_fullscreen_should_pick_the_display_the_window_is_actually_on(
            self, app, two_monitors):
        # GIVEN a dual-head desktop (1920 wide, then 1280) and a window whose
        # left edge sits at x=2000, THEN "full screen" means the SECOND display's
        # resolution. Requesting the exact desktop size is what makes pygame do a
        # borderless fullscreen instead of a real mode change on the wrong monitor:
        app._window_position = (2000, 10)
        assert app._full_screen_resolution() == (1280, 1024)
        app._window_position = (10, 10)
        assert app._full_screen_resolution() == (1920, 1080)

    def test_an_unplaceable_window_should_fall_back_to_the_primary_display(
            self, app, two_monitors):
        # GIVEN a window position the display layout cannot contain (a detached
        # or unreported position), THEN the primary display is used rather than an
        # index error:
        app._window_position = (99999, 0)
        assert app._full_screen_resolution() == (1920, 1080)


class TestGlobalHotkeysAndLoop:
    def test_the_close_button_should_stop_the_loop(self, app):
        # GIVEN a QUIT event, THEN the window handler reports "shut down" and the
        # loop flag is cleared. The main loop breaks BEFORE updating the current
        # mode, so a closing window cannot trigger one more game tick:
        assert app._handle_window_events(
            [pygame.event.Event(pygame.QUIT, {})]) is True
        assert app._running is False

    def test_f2_should_toggle_sound_in_any_mode(self, app):
        # GIVEN the title screen (no game mode involved), THEN F2 flips the sound
        # switch. The spec makes sound a GLOBAL switch, available everywhere
        # including Title and Pause:
        was = app.sound_on
        handled = app._handle_window_events([_key(pygame.K_F2)])
        assert handled is False
        assert app.sound_on is not was

    def test_unrelated_events_should_be_left_for_the_current_mode(self, app):
        # GIVEN ordinary events, THEN the window handler claims none of them, so
        # the active mode still sees them:
        assert app._handle_window_events([_key(pygame.K_SPACE),
                                          _key(pygame.K_UP)]) is False

    def test_the_main_loop_should_run_until_a_quit_and_report_zero(
            self, app, monkeypatch):
        # GIVEN a QUIT event on the very first frame, THEN run() returns the
        # process exit code 0 (spec: "--test ... exit code 0") and the mode was
        # still given the chance to draw the frame it did run:
        monkeypatch.setattr(pygame.event, "get", lambda: [
            pygame.event.Event(pygame.QUIT, {})])
        assert app.run() == 0
        assert app._running is False

    def test_the_starfield_should_tween_even_while_paused(self, app,
                                                          monkeypatch):
        # GIVEN one frame while paused, THEN the app advances the starfield but
        # does NOT advance the frozen GameState. Pause freezes gameplay, but the
        # spec's "background twinkle ... does not stop" applies to every mode,
        # which is why the sky is the app's responsibility and not the game
        # state's:
        app.to_game()
        game = app.state
        game_ticks = []
        game.update = lambda: game_ticks.append(True)
        app.to_pause()
        ticks = []
        app._starfield.update = lambda: ticks.append(True)
        frames = []

        def fake_events():
            frames.append(True)
            if len(frames) > 1:
                return [pygame.event.Event(pygame.QUIT, {})]
            return []

        monkeypatch.setattr(pygame.event, "get", fake_events)
        app.run()
        assert ticks == [True]
        assert game_ticks == [], "a paused game must not tick"

    def test_test_mode_should_stop_itself_after_a_short_boot(self, app,
                                                            monkeypatch):
        # GIVEN --test (a boot check), THEN the app schedules its own shutdown
        # after TEST_MODE_DURATION_SECONDS instead of running forever. The deadline
        # is what lets a headless run terminate with exit code 0:
        from superasteroids.constants import TEST_MODE_DURATION_SECONDS
        assert app._test_deadline is None
        app._test_deadline = 0.0   # pretend the 250 ms already passed
        monkeypatch.setattr(pygame.event, "get", lambda: [])
        assert app.run() == 0
        assert app._running is False
        assert TEST_MODE_DURATION_SECONDS == 0.25


class TestCheatModeFlags:
    """Issue #20's ``--cheat`` / ``--no-fuel`` as the app shell carries them.

    The shell is the only thing that sees the command line, and its contract is
    to CARRY the two switches and hand them to every game it builds - which is
    why the interesting assertion is about the WORLD a transition produces, not
    about the attributes.
    """

    def _app_with(self, set_mode_calls, monkeypatch, **flags):
        monkeypatch.setattr(app_module, "SoundManager",
                            lambda sound_on=True: FakeSound())
        return SuperAsteroidsApp(**flags)

    def test_a_plain_boot_should_carry_no_cheats(self, set_mode_calls,
                                                monkeypatch):
        # GIVEN the shell built the way an ordinary run builds it, THEN both
        # switches are off (the defaults are the honest game):
        app = self._app_with(set_mode_calls, monkeypatch)
        assert app.cheat_mode is False
        assert app.unlimited_fuel is False

    def test_the_cheat_flags_should_be_carried_by_the_shell(
            self, set_mode_calls, monkeypatch):
        # GIVEN both cheats on the command line, THEN the shell holds them:
        app = self._app_with(set_mode_calls, monkeypatch, cheat_mode=True,
                             unlimited_fuel=True)
        assert app.cheat_mode is True
        assert app.unlimited_fuel is True

    def test_a_cheated_game_should_start_with_the_whole_rack(self, app):
        # GIVEN --cheat, WHEN a game is started through the app, THEN its
        # arsenal already holds every weapon type at the top power level.
        # to_game() is the only door into a run, so a cheat that reached the
        # shell but not the world would fail here rather than in the CLI:
        app.cheat_mode = True
        app.to_game()
        arsenal = app.state._field.arsenal
        assert [arsenal.slot(index).NAME
                for index in range(arsenal.slot_count)] == list(WEAPON_TYPES)
        assert [arsenal.slot(index).power()
                for index in range(arsenal.slot_count)] == [
                    MAX_WEAPON_POWER] * len(WEAPON_TYPES)

    def test_a_cheated_game_should_still_have_an_ordinary_fuel_rate(self, app):
        # GIVEN ONLY --cheat, THEN the tank is untouched: the two cheats are
        # independent, and an arsenal this generous does not also get to
        # decide that fuel does not apply:
        app.cheat_mode = True
        app.to_game()
        assert (app.state._field.craft.fuel_consumption_per_frame
                == FUEL_CONSUMPTION_PER_FRAME)

    def test_an_unlimited_fuel_game_should_hand_the_craft_a_zero_rate(self,
                                                                       app):
        # GIVEN --no-fuel, THEN the game's craft burns nothing while the
        # arsenal stays the spec's single cannon:
        app.unlimited_fuel = True
        app.to_game()
        craft = app.state._field.craft
        assert (craft.fuel_consumption_per_frame
                == UNLIMITED_FUEL_CONSUMPTION_PER_FRAME)
        assert craft.fuel == FUEL_MAX, "the tank still starts full"
        arsenal = app.state._field.arsenal
        assert [arsenal.slot(index) is not None
                for index in range(arsenal.slot_count)] == (
            [True] + [False] * (len(WEAPON_TYPES) - 1))

    def test_a_restart_after_a_cheated_run_should_stay_cheated(self, app):
        # GIVEN --cheat and a game over, WHEN the player restarts, THEN the new
        # run is cheated too: the flag belongs to the INVOCATION, not to one
        # run, and to_game() builds the world from scratch every time:
        app.cheat_mode = True
        app.to_game()
        app.to_game_over(None)
        app.to_game()
        frozen_slot = app.state._field.arsenal.slot(
            WEAPON_TYPES.index("Time freeze"))
        assert frozen_slot is not None
        assert frozen_slot.power() == MAX_WEAPON_POWER

    def test_a_resumed_game_should_not_lose_its_cheated_arsenal(self, app):
        # GIVEN a cheated run that was paused and resumed, THEN the SAME world
        # comes back (spec: Pause freezes gameplay in place). The pause does not
        # re-apply the cheat - it preserves the arsenal the cheat already built,
        # which is the difference between a cheat and a bug:
        app.cheat_mode = True
        app.to_game()
        arsenal = app.state._field.arsenal
        app.to_pause()
        app.resume()
        assert app.state._field.arsenal is arsenal
        assert arsenal.slot(WEAPON_TYPES.index("Gravity wells")) is not None


class TestNewtonianFlag:
    """Issue #22's ``--newtonian`` as the app shell carries it.

    Not a cheat - a flight-model option, not a shortcut - but it rides the
    identical contract: the switch defaults OFF, ``to_game()`` is the only
    door into a run, and the world the transition produces is where the flag
    has to land (``GameState.__init__`` is its only reader)."""

    def test_a_plain_boot_should_carry_the_switch_off(self, app):
        # GIVEN the shell built the way an ordinary run builds it, THEN the
        # switch is off - the honest sky is the default (the default RATE
        # itself is pinned in test_player_craft.py):
        assert app.newtonian is False

    def test_a_newtonian_game_should_hand_the_craft_a_frictionless_rate(
            self, app):
        # GIVEN --newtonian, WHEN a game is started through the app, THEN its
        # craft reads 1.0 as its friction. to_game() is the only door into a
        # run, so a flag that reached the shell but not the world would fail
        # here rather than in the CLI:
        app.newtonian = True
        app.to_game()
        assert app.state._field.craft.friction == NEWTONIAN_FRICTION

    def test_a_restart_after_a_newtonian_run_should_stay_newtonian(self, app):
        # GIVEN --newtonian and a game over, WHEN the player restarts, THEN
        # the new run is frictionless too: the switch belongs to the
        # INVOCATION, not to one run, and to_game() rebuilds the world -
        # reading the switch - from scratch every time:
        app.newtonian = True
        app.to_game()
        app.to_game_over(None)
        app.to_game()
        assert app.state._field.craft.friction == NEWTONIAN_FRICTION


class TestModeHotkeys:
    """The keys each mode listens for, pressed for real.

    These are the only tests that drive ``handle_events`` on the title, pause and
    game-over modes. The state machine above covers what the app does when asked;
    this covers who asks, because the spec's control list is per mode.
    """

    @pytest.mark.parametrize("key", [pygame.K_RETURN, pygame.K_KP_ENTER])
    def test_enter_on_the_title_screen_should_start_a_fresh_game(self, app,
                                                                key):
        # GIVEN the title screen, THEN ENTER plays the title sting and drops the
        # player into level 1 of a new Game Mode. The sting is tied to THIS
        # transition (sfx/README.md): a level advance must not re-play it:
        app.state.handle_events([_key(key)])
        assert isinstance(app.state, GameState)
        assert app.state.level == 1
        assert app.sound.played[:1] == [SFX_TITLE_SCREEN]

    def test_escape_on_the_title_screen_should_exit_cleanly(self, app):
        # GIVEN the title screen, THEN ESC ends the app normally (the loop flag
        # drops, so run() returns its 0) rather than starting or pausing a game:
        app.state.handle_events([_key(pygame.K_ESCAPE)])
        assert app._running is False
        assert isinstance(app.state, TitleScreenState)

    def test_h_on_the_title_screen_should_open_the_help_screen(self, app):
        # GIVEN the title screen, THEN H opens the Help screen (issue #10) and
        # does NOT start a game or play the title sting - the sting belongs to
        # the title -> game transition, and a screen with nothing to hear
        # needs no cue (sfx/README.md defines none for it either):
        app.state.handle_events([_key(pygame.K_h)])
        assert isinstance(app.state, HelpScreenState)
        assert app.sound.played == []

    def test_escape_on_the_help_screen_should_return_to_the_title_screen(
            self, app):
        # GIVEN the Help screen, THEN ESC is the only door: back to the title,
        # where ENTER still starts a game and ESC still quits. The round trip
        # must leave the title screen fully functional, or browsing the help
        # strands the player:
        app.state.handle_events([_key(pygame.K_h)])
        app.state.handle_events([_key(pygame.K_ESCAPE)])
        assert isinstance(app.state, TitleScreenState)
        app.state.handle_events([_key(pygame.K_RETURN)])
        assert isinstance(app.state, GameState)

    def test_the_help_screen_should_ignore_every_key_but_escape(self, app):
        # GIVEN the Help screen, THEN the keys the OTHER read-only modes answer
        # do nothing here: no R (Game Over's restart), no X (Pause's abandon),
        # no ENTER (the title's start), and no second H. Issue #10 is explicit
        # that ESC is the only option on this screen:
        app.state.handle_events([_key(pygame.K_h)])
        help_state = app.state
        help_state.handle_events([_key(pygame.K_r), _key(pygame.K_x),
                                  _key(pygame.K_RETURN), _key(pygame.K_h)])
        assert app.state is help_state
        assert isinstance(app.state, HelpScreenState)

    def test_the_title_screen_should_not_respond_to_game_keys(self, app):
        # GIVEN the title screen, THEN the gameplay keys do nothing at all. Without
        # this guard a stray P on the title screen would "pause" a game that was
        # never started:
        state = app.state
        state.handle_events([_key(pygame.K_p), _key(pygame.K_SPACE),
                             _key(pygame.K_m)])
        assert app.state is state
        assert app._running is True

    def test_the_title_screen_should_tumble_a_small_cosmetic_field(self, app):
        # GIVEN the title screen, THEN it owns 3-6 decorative asteroids over the
        # real starfield. They never collide or split - a rock the player cannot
        # shoot had better be scenery:
        from superasteroids.constants import TITLE_ASTEROID_COUNT_RANGE
        asteroids = app.state._asteroids
        low, high = TITLE_ASTEROID_COUNT_RANGE
        assert low <= len(asteroids) <= high
        # Cosmetic ones still wrap with the window, or a resize strands them.
        # The wrap band is the centre inside [-radius, size + radius): a rock
        # straddling the seam legitimately sits off-screen, most of it visible.
        for rock in asteroids:
            rock.update(200, 150)
            assert -rock.radius <= rock.x < 200 + rock.radius
            assert -rock.radius <= rock.y < 150 + rock.radius

    def test_escape_while_paused_should_resume_the_same_game(self, app):
        # GIVEN a paused game, THEN ESC hands control back to the identical
        # GameState object (the mode calls app.resume(), it does not rebuild):
        app.to_game()
        game = app.state
        app.to_pause()
        app.state.handle_events([_key(pygame.K_ESCAPE)])
        assert app.state is game

    def test_x_while_paused_should_abandon_the_game_to_the_title(self, app):
        # GIVEN a paused game, THEN X returns to the title screen and throws the
        # frozen level away (spec: Pause Mode's "Press X to exit"):
        app.to_game()
        app.to_pause()
        app.state.handle_events([_key(pygame.K_x)])
        assert isinstance(app.state, TitleScreenState)
        assert app._paused_state is None

    def test_r_on_the_game_over_screen_should_start_over_at_level_one(
            self, app):
        # GIVEN a game over, THEN R builds a brand new Game Mode - and does NOT
        # re-play the title sting, which belongs to the title -> game transition
        # only:
        app.to_game()
        app.to_game_over(None)
        app.state.handle_events([_key(pygame.K_r)])
        assert isinstance(app.state, GameState)
        assert app.state.level == 1
        assert SFX_TITLE_SCREEN not in app.sound.played

    def test_escape_on_the_game_over_screen_should_return_to_the_title(
            self, app):
        # GIVEN a game over, THEN ESC backs out to the title screen instead of
        # restarting:
        app.to_game()
        app.to_game_over("You flew into that on purpose.")
        app.state.handle_events([_key(pygame.K_ESCAPE)])
        assert isinstance(app.state, TitleScreenState)
