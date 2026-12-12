"""Game Mode lifecycle: the level intro, the timers, level advance, pauses,
debug hotkeys, HUD data, and the fuel economy.

These are the rules the frame order is built around (see the module docstring
in ``superasteroids/states/game.py``), so the tests drive the real
``GameState.update()`` against a fake app rather than poking the private
methods: what is being pinned is WHEN the simulation runs, not what it
computes.

A trap worth knowing before adding tests here: an EMPTY asteroid field is the
level-advance trigger. ``game_state`` starts with a clear field, so any test
that calls ``update()`` needs a rock in play (the ``keep_level_alive``
fixture) unless advancing the level is the point of the test.
"""

import pytest
import pygame

from superasteroids.constants import (
    FUEL_CONSUMPTION_PER_FRAME,
    FUEL_CRITICAL_FRACTION,
    FUEL_LEVEL_END_BONUS,
    FUEL_LOW_FRACTION,
    FUEL_MAX,
    FUEL_MAX_POWER_REGEN_PER_FRAME,
    FUEL_POD_PICKUP,
    LEVEL_1_ASTEROID_COUNT,
    LEVEL_ASTEROID_COUNT_INCREMENT,
    LEVEL_INTRO_FADE,
    LEVEL_INTRO_HOLD,
    MAX_WEAPON_POWER,
    MISSILE_FUEL_MAX,
    NEWTONIAN_FRICTION,
    PLAYER_FRICTION,
    POWERUP_INTERVAL,
    UFO_MAX_ACTIVE,
)
import superasteroids.states.game as game_module
from superasteroids.hud import build_hud_data
from superasteroids.sound import (
    SFX_POWERUP_SPAWN,
    SFX_THRUSTERS,
    SFX_UFO,
    SPEECH_FUEL_CRITICAL,
    SPEECH_FUEL_DEPLETED,
    SPEECH_FUEL_LOW,
)
from superasteroids.states.game import GameState
from superasteroids.weapons import WEAPON_TYPES
from weapon_setup import equip
from superasteroids.states.passes import drops
from hud_setup import hud_data


def keydown(key, mod=pygame.KMOD_NONE):
    # Real KEYDOWN events carry their modifier mask (the kernel's cycling
    # branch reads it), so the hand-built ones do too.
    return pygame.event.Event(pygame.KEYDOWN, key=key, mod=mod)


def keyup(key, mod=pygame.KMOD_NONE):
    return pygame.event.Event(pygame.KEYUP, key=key, mod=mod)


# ------------------------------------------------------------- level intro

class TestLevelIntro:
    def test_a_new_game_should_open_on_the_intro_with_a_full_field(
            self, fake_app):
        # GIVEN a GameState built the way the app builds one (an INTEGRATION
        # concern - the rest of these tests start inside a playing phase),
        # THEN it opens frozen on "BEGIN LEVEL 1" with the level-1 field
        # already spawned behind the text:
        state = GameState(fake_app)
        assert state._phase == GameState.PHASE_INTRO
        assert state.level == GameState.LEVEL_1
        assert len(state._asteroids) == LEVEL_1_ASTEROID_COUNT
        assert state._craft.x == fake_app.screen.get_size()[0] // 2

    def test_intro_should_release_control_after_hold_plus_fade(self,
                                                              game_state_factory):
        # GIVEN the spec's 90 hold + 30 fade frames, THEN the phase flips on
        # the frame AFTER the last drawn one (the ">" comparison is what makes
        # the text get exactly HOLD opaque frames and FADE fading ones):
        state = game_state_factory(phase=GameState.PHASE_INTRO)
        frames = 0
        while state._phase == GameState.PHASE_INTRO:
            state.update()
            frames += 1
            assert frames < LEVEL_INTRO_HOLD + LEVEL_INTRO_FADE + 10
        assert frames == LEVEL_INTRO_HOLD + LEVEL_INTRO_FADE + 1

    def test_intro_should_freeze_the_field_and_every_timer(self,
                                                          game_state_factory):
        # GIVEN an intro with a rock in play, THEN no game time accrues, the
        # spawn timers do not tick, and the asteroid does not move (spec: the
        # field is drawn frozen and no timers advance):
        state = game_state_factory(phase=GameState.PHASE_INTRO,
                                   clear_field=False)
        rock = state._asteroids[0]
        before = (rock.x, rock.y)
        powerup_timer, game_time = state._powerup_timer, state._game_time_frames

        for _ in range(30):
            state.update()

        assert state._game_time_frames == game_time
        assert state._powerup_timer == powerup_timer
        assert (rock.x, rock.y) == before

    def test_intro_should_silence_the_loops_of_the_previous_level(
            self, game_state_factory, fake_app):
        # GIVEN a thruster loop left running and Up held, THEN the intro
        # pushes the EMPTY set to the sound manager (nothing may be heard
        # under the "BEGIN LEVEL N" text):
        state = game_state_factory(phase=GameState.PHASE_INTRO)
        state._held_keys.add(pygame.K_UP)
        fake_app.sound.set_active_loops(frozenset({SFX_THRUSTERS}))
        state.update()
        assert fake_app.sound.active_loops == set()

    def test_intro_should_clear_held_keys_as_it_releases(self,
                                                        game_state_factory):
        # GIVEN a player holding keys through the whole intro, THEN control
        # starts fresh (the craft was invisible, so nothing they may have
        # pressed can count as having been pressed):
        state = game_state_factory(phase=GameState.PHASE_INTRO)
        state._held_keys.update({pygame.K_UP, pygame.K_LEFT})
        state._space_held = True
        for _ in range(LEVEL_INTRO_HOLD + LEVEL_INTRO_FADE + 1):
            state.update()
        assert state._phase == GameState.PHASE_PLAYING
        assert state._held_keys == set()
        assert state._space_held is False


class TestControlsDuringIntro:
    def test_space_should_not_fire_during_the_intro(self, game_state_factory,
                                                   fake_app):
        # GIVEN an intro, THEN a SPACE press is ignored entirely - no shot,
        # no projectile, no SFX (spec: controls are dead during the intro):
        state = game_state_factory(phase=GameState.PHASE_INTRO)
        state.handle_events([keydown(pygame.K_SPACE)])
        assert state._score.shots_fired == 0
        assert state._projectiles == []
        assert fake_app.sound.played == []

    def test_escape_should_still_pause_during_the_intro(
            self, game_state_factory, fake_app):
        # GIVEN the same frozen intro, THEN ESC is NOT one of the dead
        # controls: pausing out of a level intro has to work or the player is
        # trapped for two seconds:
        state = game_state_factory(phase=GameState.PHASE_INTRO)
        state.handle_events([keydown(pygame.K_ESCAPE)])
        assert fake_app.transition_names() == ["to_pause"]


# ------------------------------------------------------------- game clock

class TestGameTime:
    def test_game_time_should_advance_only_while_playing(self,
                                                       game_state_factory):
        # GIVEN ten update() calls in the intro and sixty in play, THEN only
        # the sixty counted (the HUD's "Game time" is ACTIVE play, not
        # wall-clock - spec: Timers):
        state = game_state_factory(phase=GameState.PHASE_INTRO)
        for _ in range(10):
            state.update()
        assert state._game_time_frames == 0

        state._asteroids = [_parked_rock()]  # an empty field ends the level
        state._phase = GameState.PHASE_PLAYING
        for _ in range(60):
            state.update()
        assert state._game_time_frames == 60

    def test_hud_should_report_whole_seconds(self, game_state):
        # GIVEN two minutes of active play, THEN the HUD line is built from
        # whole seconds at the game's frame rate:
        game_state._game_time_frames = 120
        assert hud_data(game_state).game_time_seconds == 2

    def test_pause_hygiene_should_drop_every_held_key(self, game_state):
        # GIVEN keys and space held, WHEN the app freezes the game, THEN they
        # are all dropped (otherwise a resume would wake the craft up
        # "thrusting" on a key the player released three minutes ago):
        game_state._held_keys.update({pygame.K_UP, pygame.K_RIGHT})
        game_state._space_held = True
        game_state.on_pause()
        assert game_state._held_keys == set()
        assert game_state._space_held is False

    def test_losing_window_focus_should_drop_every_held_key(self, game_state):
        # GIVEN keys held, WHEN the window loses focus, THEN they are dropped
        # (no KEYUP ever arrives for keys released while unfocused):
        game_state._held_keys.update({pygame.K_UP})
        game_state._space_held = True
        focus_lost = pygame.event.Event(pygame.WINDOWFOCUSLOST)
        game_state.handle_events([focus_lost])
        assert game_state._held_keys == set()
        assert game_state._space_held is False

    def test_a_key_released_should_stop_thrusting_immediately(self, game_state,
                                                             keep_level_alive):
        # GIVEN a held Up key, WHEN its KEYUP arrives, THEN the very next
        # frame has no thrust intent (the held-key set is the only source of
        # intent, and it must be exact):
        game_state.handle_events([keydown(pygame.K_UP)])
        assert game_state._craft_intents()[0] is True
        game_state.handle_events([keyup(pygame.K_UP)])
        assert game_state._craft_intents()[0] is False


# ------------------------------------------------------------- sound loops

class TestSoundLoopSync:
    def test_thruster_loop_should_run_only_while_the_craft_thrusts(
            self, game_state, fake_app):
        # GIVEN the shared thruster loop, THEN it follows the CRAFT's actual
        # burn report (an empty tank means no loop - the puffs and the sound
        # share that one flag):
        game_state._sync_sound_loops(craft_thrusting=True)
        assert SFX_THRUSTERS in fake_app.sound.active_loops
        game_state._sync_sound_loops(craft_thrusting=False)
        assert SFX_THRUSTERS not in fake_app.sound.active_loops

    def test_ufo_hum_should_run_while_any_saucer_is_alive(self, game_state,
                                                         fake_app, fake_ufo):
        # GIVEN two saucers, THEN one loop; given none, no loop (the hum is a
        # single shared sample, so several saucers must not stack it):
        game_state._ufos = [fake_ufo(100.0, 100.0), fake_ufo(600.0, 100.0)]
        game_state._sync_sound_loops(craft_thrusting=False)
        assert fake_app.sound.active_loops == {SFX_UFO}

        game_state._ufos = []
        game_state._sync_sound_loops(craft_thrusting=False)
        assert fake_app.sound.active_loops == set()

    def test_no_loop_should_be_started_when_nothing_makes_a_sound(
            self, game_state, fake_app, keep_level_alive):
        # GIVEN a quiet frame, THEN the per-frame sync pushes an empty set
        # (a loop that is never explicitly released is a loop that plays
        # through the pause screen):
        game_state.update()
        assert fake_app.sound.active_loops == set()


# ------------------------------------------------------------- spawn timers

class TestSpawnTimers:
    def test_the_powerup_clock_should_spawn_and_rearm_itself(
            self, game_state, fake_app, keep_level_alive):
        # GIVEN the 30-second clock at its last frame, WHEN it expires, THEN
        # exactly one icon appears, the cue plays, and the clock is reared to
        # a full interval (not left to run on into the negatives):
        game_state._powerup_timer = 1
        game_state.update()
        assert len(game_state._powerups) == 1
        assert fake_app.sound.played == [SFX_POWERUP_SPAWN]
        assert game_state._powerup_timer == POWERUP_INTERVAL

    def test_the_powerup_clock_should_survive_a_level_advance(self,
                                                             game_state):
        # GIVEN a clock part-way through its interval, THEN clearing the level
        # does not reset it (spec: the 30-second timer is per GAME, not per
        # level - a long level must not starve the player of pickups). The one
        # unit it loses is the frame of active play that ended the level:
        game_state._powerup_timer = 500
        game_state._asteroids = []
        game_state.update()
        assert game_state.level == 2
        assert game_state._powerup_timer == 499

    def test_the_ufo_clock_should_spawn_a_saucer(self, game_state,
                                                keep_level_alive):
        # GIVEN the saucer clock at its last frame (with a rock left in play -
        # clearing the field would sweep the new saucer away with the level),
        # THEN one UFO appears and the clock rears:
        game_state._ufo_timer = 1
        game_state.update()
        assert len(game_state._ufos) == 1
        assert game_state._ufo_timer > 1

    def test_the_ufo_clock_should_only_reset_at_the_active_cap(
            self, game_state, fake_ufo, keep_level_alive):
        # GIVEN three saucers already on screen (the spec's cap), WHEN the
        # clock expires, THEN no fourth appears and the clock simply rears
        # (spec: an expiration at the cap does NOT carry over):
        game_state._ufos = [fake_ufo(100.0, 100.0), fake_ufo(400.0, 100.0),
                            fake_ufo(700.0, 500.0)]
        game_state._ufo_timer = 1
        game_state.update()
        assert len(game_state._ufos) == UFO_MAX_ACTIVE
        assert game_state._ufo_timer > 1

    def test_the_ufo_clock_should_survive_a_level_advance(self, game_state):
        # GIVEN the spec's "saucers are removed at level end but the spawn
        # timer persists", THEN the clock keeps its remaining frames
        # (otherwise a player who clears levels quickly would never meet a
        # saucer at all). The one unit lost is the frame that ended the level:
        game_state._ufo_timer = 900
        game_state._asteroids = []
        game_state.update()
        assert game_state.level == 2
        assert game_state._ufos == []  # the saucers themselves did leave
        assert game_state._ufo_timer == 899


def _parked_rock(x=60.0, y=60.0):
    """A stationary rock: the cheapest way to say "the field is not empty".

    (An empty asteroid field is the level-advance trigger, so a test that
    drives frames without meaning to advance a level needs one.)
    """
    from fakes import FakeAsteroid
    return FakeAsteroid(x, y)


# ----------------------------------------------------------- level advance

class TestLevelAdvance:
    def test_the_level_should_advance_when_the_field_clears(self, game_state,
                                                           fake_app):
        # GIVEN the last asteroid gone (the pass that eats it leaves the list
        # empty), THEN the frame ends with the next level's intro running:
        game_state._asteroids = []
        game_state.update()
        assert game_state.level == 2
        assert game_state._phase == GameState.PHASE_INTRO

    def test_a_level_advance_should_sweep_every_transient_object(
            self, game_state, fake_ufo, fake_drop):
        # GIVEN a screen full of everything the game can put in flight, THEN
        # a level advance removes ALL of it - asteroids, projectiles of every
        # kind, mines, wells, missiles, drops, saucers, and the cosmetic
        # debris (spec: Game Mode's list of swept objects):
        state = game_state
        state._asteroids = []
        state._projectiles = ["shot"]
        state._ufo_projectiles = ["hostile shot"]
        state._mines = ["mine"]
        state._mine_projectiles = ["shrapnel"]
        state._missiles = ["rocket"]
        state._wells = ["well"]
        state._powerups = [fake_drop(10.0, 10.0)]
        state._fuel_pods = [fake_drop(20.0, 10.0)]
        state._ufos = [fake_ufo(30.0, 10.0)]
        state._particles = ["spark"]

        state._advance_level()
        for name in ("_projectiles", "_ufo_projectiles", "_mines",
                     "_mine_projectiles", "_missiles", "_wells", "_powerups",
                     "_fuel_pods", "_ufos", "_particles"):
            assert getattr(state, name) == [], name
        # The asteroid list is the ONE list that comes back non-empty: it now
        # holds the NEXT level's freshly spawned field:
        assert len(state._asteroids) == state._asteroid_count

    def test_a_level_advance_should_regrow_the_next_field(self, game_state):
        # GIVEN the spec's "+1 or +2 rocks per advancement", THEN the tracked
        # count grows by exactly that (the count is random per level, which is
        # why the game state tracks it instead of deriving it):
        before = game_state._asteroid_count
        game_state._advance_level()
        assert game_state._asteroid_count - before in range(
            LEVEL_ASTEROID_COUNT_INCREMENT[0],
            LEVEL_ASTEROID_COUNT_INCREMENT[1] + 1)

    def test_a_level_advance_should_reposition_the_craft_and_refuel_it(
            self, game_state):
        # GIVEN a partly drained tank, THEN the craft returns to the centre
        # facing up at zero velocity AND gets the flat level-end fuel bonus
        # (the tank carries over; reset() alone never refills it):
        game_state._craft.fuel = 100
        game_state._craft.vx = 6.0
        game_state._advance_level()
        width, height = game_state.app.screen.get_size()
        assert (game_state._craft.x, game_state._craft.y) == (width // 2,
                                                             height // 2)
        assert (game_state._craft.vx, game_state._craft.vy) == (0.0, 0.0)
        assert game_state._craft.fuel == 100 + FUEL_LEVEL_END_BONUS

    def test_a_level_advance_should_cap_the_fuel_bonus(self, game_state):
        # GIVEN a nearly full tank, THEN the bonus is clamped at FUEL_MAX (the
        # spec's "max 600 units", not "600 plus a bonus"):
        game_state._craft.fuel = FUEL_MAX - 10
        game_state._advance_level()
        assert game_state._craft.fuel == FUEL_MAX

    def test_a_level_advance_should_disarm_a_charged_weapon(self, game_state):
        # GIVEN a laser mid-beam at a third of its charge, THEN the sweep
        # deactivates it AND restores the charge (spec) - a beam carried
        # across a level boundary would be an invisible beam during the intro.
        # The weapon INSTANCE survives: power carries over:
        laser = equip(game_state, "Laser", power_level=3)
        laser.on_press(game_state._craft, [])
        laser.charge = 30.0
        game_state._space_held = True

        game_state._advance_level()
        assert game_state._arsenal.active is laser
        assert laser.firing is False
        assert laser.charge == pytest.approx(laser.CHARGE_MAX)
        assert game_state._space_held is False

    def test_a_level_advance_should_not_touch_the_score(self, game_state):
        # GIVEN a run in progress, THEN the score carries across levels (the
        # stats are per game, and the hit rate would be nonsense otherwise):
        game_state._score.record_shot("Cannon")
        game_state._score.record_hit()
        game_state._advance_level()
        assert (game_state._score.shots_fired, game_state._score.hits) == (1,
                                                                          1)

    def test_a_level_advance_should_not_touch_the_per_weapon_tally(
            self, game_state):
        # GIVEN two weapons that fired during the level just cleared, THEN the
        # columns still add up to the run's shots after the sweep, so the Game
        # Over screen's favorite/least-favorite pair describes the whole run
        # rather than the last level (issue #9):
        game_state._score.record_shot("Cannon")
        game_state._score.record_shot("Laser")
        game_state._score.record_shot("Laser")

        game_state._advance_level()

        assert game_state._score.shots_by_weapon == {"Cannon": 1, "Laser": 2}
        assert game_state._score.weapon_preferences().favorite == "Laser"

    def test_saucers_swept_by_a_level_advance_should_not_count_as_kills(
            self, game_state, fake_ufo):
        # GIVEN three saucers still flying when the last rock cleared, THEN the
        # level sweep retires them WITHOUT banking a kill each (issue #9: "UFOs
        # removed from play at the end of a level do not count"). The sweep and
        # the kill share no code, and this is the test that keeps them from
        # being merged into one convenient loop:
        game_state._ufos = [fake_ufo(100.0, 100.0),
                            fake_ufo(300.0, 100.0),
                            fake_ufo(500.0, 100.0)]

        game_state._advance_level()

        assert game_state._ufos == []
        assert game_state._field.ufo_kills == 0


# ------------------------------------------------------------ debug hotkeys

class TestDebugHotkeys:
    @pytest.mark.parametrize("key, weapon_name", [
        (pygame.K_c, "Cannon"),
        (pygame.K_l, "Laser"),
        (pygame.K_s, "Shield"),
        (pygame.K_m, "Shrapnel mines"),
        (pygame.K_g, "Gravity wells"),
        (pygame.K_h, "Homing missiles"),
    ])
    def test_each_letter_should_spawn_its_own_icon(self, game_state, fake_app,
                                                   key, weapon_name):
        # GIVEN --debug is on, THEN each hotkey drops the matching icon (with
        # the spawn cue, because the cue belongs to the event, not to the
        # legitimacy of its cause):
        game_state.handle_events([keydown(key)])
        assert [icon.weapon_name for icon in game_state._powerups] == [
            weapon_name]
        assert fake_app.sound.played == [SFX_POWERUP_SPAWN]

    @pytest.mark.parametrize("key", [pygame.K_c, pygame.K_u, pygame.K_f])
    def test_hotkeys_should_be_inert_without_debug_mode(self, fake_app,
                                                       game_state_factory,
                                                       key):
        # GIVEN debug mode OFF, THEN the same keys do nothing at all (the
        # cheats are a --debug opt-in, and a stray keypress must not be able
        # to hand out hardware):
        fake_app.debug_mode = False
        state = game_state_factory()
        state.handle_events([keydown(key)])
        assert state._powerups == []
        assert state._fuel_pods == []
        assert state._ufos == []

    def test_hotkeys_should_be_inert_during_the_intro(self,
                                                    game_state_factory):
        # GIVEN an intro (no craft on screen), THEN the hotkeys are dead -
        # they all need the craft's position as their spawn anchor:
        state = game_state_factory(phase=GameState.PHASE_INTRO)
        state.handle_events([keydown(pygame.K_c)])
        assert state._powerups == []

    def test_the_ufo_hotkey_should_respect_the_active_cap(self, game_state,
                                                         fake_ufo):
        # GIVEN the saucer cap already reached, THEN the hotkey adds nothing
        # (the same rule the spawn timer enforces - the cap is a property of
        # the game, not of the code path that spawns):
        game_state._ufos = [fake_ufo(100.0, 100.0)
                            for _ in range(UFO_MAX_ACTIVE)]
        game_state.handle_events([keydown(pygame.K_u)])
        assert len(game_state._ufos) == UFO_MAX_ACTIVE

    def test_the_fuel_hotkey_should_spawn_a_pod_with_the_spawn_cue(
            self, game_state, fake_app):
        # GIVEN the fuel-pod hotkey, THEN a pod appears and the shared
        # spawn cue plays (sfx/README covers "a powerup icon or fuel pod"):
        game_state.handle_events([keydown(pygame.K_f)])
        assert len(game_state._fuel_pods) == 1
        assert fake_app.sound.played == [SFX_POWERUP_SPAWN]

    def test_debug_spawns_should_keep_the_spec_clearance_from_the_craft(
            self, game_state):
        # GIVEN a cheat spawn, THEN it lands at least CRAFT_SPAWN_SAFE_DISTANCE
        # from the ship (the same clearance as the honest spawners, so a cheat
        # cannot drop a mine in the player's lap):
        from superasteroids.constants import CRAFT_SPAWN_SAFE_DISTANCE
        from superasteroids.position_utils import torus_distance
        for key in (pygame.K_c, pygame.K_f):
            game_state.handle_events([keydown(key)])
        for drop in game_state._field.drops:
            assert torus_distance(drop.x, drop.y, game_state._craft.x,
                                  game_state._craft.y,
                                  *game_state.app.screen.get_size()) >= (
                CRAFT_SPAWN_SAFE_DISTANCE)


# ----------------------------------------------------------------- cheat modes

class TestCheatModes:
    """Issue #20's ``--cheat`` and ``--no-fuel``, as the game state reads them

    Both flags are read in exactly one place - ``GameState.__init__`` - and
    only ever through the world's own vocabulary (fill the arsenal, hand the
    craft a fuel rate). What is pinned here is therefore the interesting half:
    that a cheated world is an ORDINARY world, so no rule downstream - the
    spoken weapon names, the level sweep, the power-5 perks, issue #8's
    warnings - had to learn about either flag.
    """

    def _cheating_state(self, fake_app, game_state_factory, fake_asteroid,
                        unlimited_fuel=False):
        """A playing-phase world whose app carries the cheat flags, with one
        stationary rock parked in it.

        ``keep_level_alive`` is unusable here: it parks its rock on the
        ``game_state`` fixture's own state, and a cheat test has to set the
        flags on the app BEFORE ``GameState.__init__`` runs, so it builds its
        own. The rock is parked by hand instead - and it has to be parked, or
        the first ``update()`` sees an empty field, advances the level and
        sweeps the very exhaust these tests then read.
        """
        fake_app.unlimited_fuel = unlimited_fuel
        state = game_state_factory()
        state._asteroids = [fake_asteroid(60.0, 60.0)]
        return state

    def test_cheat_mode_should_start_the_run_with_the_whole_rack_at_max_power(
            self, fake_app, game_state_factory):
        # GIVEN --cheat, THEN every slot holds its own weapon type at the top
        # power level and the default weapon is still the one in hand:
        fake_app.cheat_mode = True
        state = game_state_factory()

        arsenal = state._arsenal
        assert [arsenal.slot(index).NAME
                for index in range(arsenal.slot_count)] == list(WEAPON_TYPES)
        assert [arsenal.slot(index).power()
                for index in range(arsenal.slot_count)] == [
                    MAX_WEAPON_POWER] * len(WEAPON_TYPES)
        assert arsenal.active.NAME == "Cannon"

    def test_a_cheated_run_should_already_hold_the_power5_perks(
            self, fake_app, game_state_factory):
        # GIVEN --cheat, THEN the field's own perk question answers yes on the
        # first frame - and the missile immunity still answers no, because a
        # perk belongs to the weapon IN HAND (issue #2) and the cheated hand is
        # the cannon. Together they prove the cheat reached the WORLD rather
        # than a rack the rest of the game reads some other way:
        fake_app.cheat_mode = True
        state = game_state_factory()

        assert state._field.hand_at_power(MAX_WEAPON_POWER) is True
        assert state._field.craft_is_immune_to_own_missiles() is False

    def test_cheat_mode_should_construct_the_world_in_silence(
            self, fake_app, game_state_factory):
        # GIVEN --cheat, THEN building that world plays nothing: the spoken
        # weapon names belong to ``GameField``'s hand-changing verbs, and a
        # rack that announced eight weapons at the title screen would be a
        # cheat that changed a rule (spec: Sound - no cue for "you own this"):
        fake_app.cheat_mode = True

        game_state_factory()

        assert fake_app.sound.played == []

    def test_an_uncheated_run_should_still_start_with_only_the_cannon(
            self, game_state):
        # GIVEN no cheat flags (the default fixture), THEN the arsenal is still
        # the spec's single cannon at power 1 - the inert case, so a cheat that
        # leaked into an honest run cannot pass unnoticed:
        arsenal = game_state._arsenal
        assert [arsenal.slot(index) is not None
                for index in range(arsenal.slot_count)] == (
            [True] + [False] * (len(WEAPON_TYPES) - 1))
        assert game_state._craft.fuel_consumption_per_frame == (
            FUEL_CONSUMPTION_PER_FRAME)

    def test_no_fuel_should_keep_the_tank_full_for_longer_than_a_tank_lasts(
            self, fake_app, game_state_factory, fake_asteroid):
        # GIVEN --no-fuel and the throttle held for more frames than a full
        # tank would burn, THEN the tank never moves off full and never says a
        # word about it. Both spawn clocks are pushed out of the window so the
        # only thing happening in these frames is the burn:
        state = self._cheating_state(fake_app, game_state_factory,
                                     fake_asteroid, unlimited_fuel=True)
        state._powerup_timer = POWERUP_INTERVAL * 10
        state._ufo_timer = POWERUP_INTERVAL * 10
        state._held_keys.add(pygame.K_UP)

        for _ in range(FUEL_MAX // FUEL_CONSUMPTION_PER_FRAME + 1):
            state.update()

        assert state._craft.fuel == FUEL_MAX
        assert fake_app.game_over_message is None, (
            "a sixty-second burn should not have ended the run")
        assert [cue for cue in (SPEECH_FUEL_LOW, SPEECH_FUEL_CRITICAL,
                                SPEECH_FUEL_DEPLETED)
                if cue in fake_app.sound.played] == []

    def test_no_fuel_should_still_make_exhaust_and_the_thruster_loop(
            self, fake_app, game_state_factory, fake_asteroid):
        # GIVEN --no-fuel and one thrusting frame, THEN the exhaust puffs and
        # the thruster loop both happen: the cheat is "nothing leaves the
        # tank", not "the engines are off", and the craft's thrusting report
        # is what gates both (spec: Thrusters / Sound):
        state = self._cheating_state(fake_app, game_state_factory,
                                     fake_asteroid, unlimited_fuel=True)
        state._held_keys.add(pygame.K_UP)

        state.update()

        assert state._particles, "thrust should still make exhaust puffs"
        assert SFX_THRUSTERS in fake_app.sound.active_loops

    def test_no_fuel_should_not_touch_a_missiles_own_tank(self, fake_app,
                                                          game_state_factory):
        # GIVEN --no-fuel and a missile launch, THEN the rocket still starts
        # with its own MISSILE_FUEL_MAX: the missile tank has always been
        # independent of the craft's (homing_missiles_enhancements.md), and
        # issue #20 only ever promised the CRAFT's fuel would not run out:
        fake_app.unlimited_fuel = True
        state = game_state_factory()
        equip(state, "Homing missiles")

        state.handle_events([keydown(pygame.K_SPACE)])

        assert state._missiles, "the press should have launched a rocket"
        assert [missile.fuel for missile in state._missiles] == [
            MISSILE_FUEL_MAX] * len(state._missiles)


# ---------------------------------------------------------------- newtonian

class TestNewtonianMode:
    """Issue #22's ``--newtonian``, as the game state reads it.

    Same single-reader contract as issue #20's cheats: the flag is consulted
    only in ``GameState.__init__``, and only to hand the craft a friction
    RATE. The physics itself is pinned in test_player_craft.py's
    TestNewtonianFlight; what matters here is the wiring - and that an
    ordinary world still coasts under the spec's friction."""

    def test_an_ordinary_game_should_hand_the_craft_the_specs_friction(
            self, game_state):
        # GIVEN no flag (the default fixture), THEN the craft still carries
        # the spec's 0.98 - the inert case, so a default that drifted cannot
        # hand every player a frictionless sky unnoticed:
        assert game_state._craft.friction == PLAYER_FRICTION

    def test_a_newtonian_game_should_hand_the_craft_a_frictionless_rate(
            self, fake_app, game_state_factory):
        # GIVEN --newtonian, THEN the world's craft reads 1.0 as its friction
        # and every rule downstream keeps reading that one number - the mode
        # configures the ordinary rules instead of adding a branch to them:
        fake_app.newtonian = True
        state = game_state_factory()

        assert state._craft.friction == NEWTONIAN_FRICTION


# ------------------------------------------------------------------ intents

class TestCraftIntents:
    def test_opposing_turn_keys_should_cancel_out(self, game_state):
        # GIVEN both turn keys held, THEN the intent is "straight" (the spec's
        # ship has no preferred default, and a stuck-looking spin would be
        # worse):
        game_state._held_keys.update({pygame.K_LEFT, pygame.K_RIGHT})
        assert game_state._craft_intents() == (False, 0)

    def test_only_the_turn_direction_should_reach_the_craft(self, game_state):
        # GIVEN the craft is handed -1 / 0 / +1 and never a pygame key code
        # (the state decodes input; the craft stays testable without pygame),
        # THEN left is -1 and right is +1:
        game_state._held_keys.add(pygame.K_LEFT)
        assert game_state._craft_intents() == (False, -1)
        game_state._held_keys.clear()
        game_state._held_keys.add(pygame.K_RIGHT)
        assert game_state._craft_intents() == (False, 1)


# ------------------------------------------------------------------ hud data

class TestHudData:
    @staticmethod
    def _icon(data, weapon_name):
        """The HUD's icon-row entry for one weapon type."""
        return next(icon for icon in data.weapon_icons
                    if icon.name == weapon_name)

    def test_the_fuel_fraction_should_clamp_to_the_gauge_bounds(self,
                                                                game_state):
        # GIVEN a tank outside a sane tank (the low half is reachable: an
        # over-drawn burn used to push it negative), THEN HudData still hands
        # the gauge a 0..1 fraction - the interval HudData documents and
        # fuel_bar_colors' colour bands are defined on:
        game_state._craft.fuel = -12.0
        assert hud_data(game_state).fuel_fraction == 0.0
        game_state._craft.fuel = 2 * FUEL_MAX
        assert hud_data(game_state).fuel_fraction == 1.0

    def test_only_a_charged_weapon_in_hand_should_offer_a_charge_fraction(
            self, game_state):
        # GIVEN the cannon and the laser both earned and the laser in hand,
        # THEN the HUD's weapon-in-hand status carries a 0..1 charge fraction
        # in the weapon's own colour - and the same frame read with the cannon
        # in hand reports no meter at all (spec: the charge bar belongs to the
        # laser and the shield only; issue #6 reads it from the weapon in
        # hand, not per slot):
        equip(game_state, "Cannon", power_level=2)
        laser = equip(game_state, "Laser", power_level=4)
        laser.charge = laser.CHARGE_MAX * 0.4
        current = hud_data(game_state).current_weapon
        assert current.name == "Laser"
        assert current.charged is True
        assert current.charge_fraction == pytest.approx(0.4)
        assert current.label_color == laser.LABEL_COLOR
        game_state._arsenal.select(WEAPON_TYPES.index("Cannon"))
        current = hud_data(game_state).current_weapon
        assert current.name == "Cannon"
        assert current.charged is False
        assert current.charge_fraction is None

    def test_the_icon_row_should_have_one_icon_per_weapon_slot(
            self, game_state):
        # GIVEN a brand-new arsenal, THEN the HUD still reports an icon for
        # every weapon type in the game, exactly one of them acquired and
        # active (issue #6: the icon row is the arsenal on show, so a pickup
        # can never make icons appear or disappear):
        icons = hud_data(game_state).weapon_icons
        assert [icon.name for icon in icons] == list(WEAPON_TYPES)
        assert [icon.hotkey for icon in icons] == list(
            range(1, len(icons) + 1))
        assert [icon.acquired for icon in icons] == (
            [True] + [False] * (len(icons) - 1))
        assert [icon.is_active for icon in icons] == (
            [True] + [False] * (len(icons) - 1))

    def test_the_fuel_line_should_be_a_fraction_of_the_full_tank(
            self, game_state):
        # GIVEN a half-empty tank, THEN the HUD reports the FRACTION (the HUD
        # owns the scaling; the tank itself only deals in whole units):
        game_state._craft.fuel = FUEL_MAX / 2
        assert hud_data(game_state).fuel_fraction == pytest.approx(0.5)

    def test_the_hud_should_mirror_the_weapon_in_hand_and_its_power(
            self, game_state):
        # GIVEN a power-3 shield in hand, THEN the weapon-in-hand status
        # carries its slot number, name and red (the same strings the powerup
        # icon carries, so the HUD and the icons can never drift apart), and
        # the shield's icon is the acquired, framed one:
        equip(game_state, "Shield", power_level=3)
        data = hud_data(game_state)
        current = data.current_weapon
        assert current.hotkey == WEAPON_TYPES.index("Shield") + 1
        assert current.name == "Shield"
        assert current.power_level == 3
        assert current.label_color == game_state._arsenal.active.LABEL_COLOR
        icon = self._icon(data, "Shield")
        assert icon.acquired is True
        assert icon.is_active is True

    def test_the_hud_should_mark_only_the_weapon_in_hand_as_active(
            self, game_state):
        # GIVEN two earned slots and the second one drawn, THEN exactly that
        # icon is active and the other is merely acquired (issue #6: the frame
        # around an icon IS the "in hand" indicator, so it must move with the
        # hotkeys and never frame two icons at once):
        equip(game_state, "Laser", power_level=1)
        equip(game_state, "Shield", power_level=1)
        game_state._arsenal.select(0)
        icons = {icon.name: icon
                 for icon in hud_data(game_state).weapon_icons}
        assert icons["Cannon"].is_active is True
        assert icons["Laser"].is_active is False
        assert icons["Laser"].acquired is True
        assert [icon.is_active for icon in icons.values()].count(True) == 1
        assert hud_data(game_state).current_weapon.name == "Cannon"

    def test_draw_should_hand_the_hud_its_world_and_the_two_mode_values(
            self, game_state, fake_app, surface, monkeypatch):
        # GIVEN a run two seconds in with the sound switched off, and the HUD's
        # two collaborators in the kernel replaced by a recorder (what the
        # panel looks like is test_hud.py's business - this pins the wiring):
        game_state._game_time_frames = 120
        fake_app.sound_on = False
        seen = {}

        def record(field, sound_on, game_time_frames):
            seen.update(field=field, sound_on=sound_on,
                        game_time_frames=game_time_frames)
            return build_hud_data(field, sound_on=sound_on,
                                  game_time_frames=game_time_frames)

        monkeypatch.setattr(game_module, "build_hud_data", record)
        monkeypatch.setattr(game_module, "draw_game_hud",
                            lambda screen, data: None)

        # WHEN a frame is drawn, THEN the kernel hands the HUD its own world
        # plus exactly the two values that world does not carry: the app's
        # global sound switch and the mode's own play clock (spec: Heads-up
        # display - the "Sound:" line is one switch for every mode, and
        # "Game time:" counts active play only):
        game_state.draw(surface)
        assert seen["field"] is game_state._field
        assert seen["sound_on"] is False
        assert seen["game_time_frames"] == 120

    def test_the_hud_should_report_the_sound_switch(self, game_state,
                                                   fake_app):
        # GIVEN the app's global sound switch, THEN the HUD's "Sound:" line
        # reads it from the app (one switch for every mode - spec):
        fake_app.sound_on = False
        assert hud_data(game_state).sound_on is False
        fake_app.sound_on = True
        assert hud_data(game_state).sound_on is True


# ---------------------------------------------------------------- fuel use

class TestFuelEconomy:
    def test_thrusting_should_drain_the_tank_frame_by_frame(self, game_state,
                                                           keep_level_alive):
        # GIVEN the Up key held, THEN one unit per frame of actual thrust:
        game_state._held_keys.add(pygame.K_UP)
        before = game_state._craft.fuel
        game_state.update()
        assert game_state._craft.fuel == before - 1

    def test_an_empty_tank_should_make_no_exhaust_and_no_thruster_loop(
            self, game_state, fake_app):
        # GIVEN a dry tank and the Up key held, THEN the craft reports no burn
        # so the shared thruster loop is dropped (spec: no exhaust, no sound,
        # rotation and weapons unaffected):
        game_state._craft.fuel = 0
        game_state._held_keys.add(pygame.K_UP)
        game_state._asteroids = [_parked_rock()]
        game_state.update()
        assert SFX_THRUSTERS not in fake_app.sound.active_loops

    def test_a_top_power_weapon_should_trickle_fuel_back_while_coasting(
            self, game_state, keep_level_alive):
        # GIVEN a power-5 weapon and NO thrust, THEN the passive max-power
        # regen is credited (the perk that pays for the fuel the other four
        # levels never get):
        equip(game_state, "Cannon", power_level=5)
        game_state._craft.fuel = 100
        game_state.update()
        assert game_state._craft.fuel == pytest.approx(
            100 + FUEL_MAX_POWER_REGEN_PER_FRAME)

    def test_below_top_power_there_should_be_no_free_fuel(self, game_state,
                                                         keep_level_alive):
        # GIVEN a power-4 weapon and no thrust, THEN not one unit comes back
        # (the regen is the level-5 perk and nothing else):
        equip(game_state, "Cannon", power_level=4)
        game_state._craft.fuel = 100
        game_state.update()
        assert game_state._craft.fuel == 100

    def test_the_top_power_regen_should_stop_at_a_full_tank(self, game_state,
                                                           keep_level_alive):
        # GIVEN a full tank and the perk active, THEN the trickle is clamped
        # (spec: "max 600 units" applies to every source of fuel):
        equip(game_state, "Cannon", power_level=5)
        game_state._craft.fuel = FUEL_MAX
        for _ in range(10):
            game_state.update()
        assert game_state._craft.fuel == FUEL_MAX

    def test_a_fuel_pod_should_top_the_tank_up_on_contact(self, game_state,
                                                         fake_drop):
        # GIVEN a pod parked on the craft, THEN collecting it adds the spec's
        # FUEL_POD_PICKUP and consumes the pod (any time, grace included - the
        # craft may always pick things up):
        game_state._craft.fuel = 200
        pod = fake_drop(game_state._craft.x, game_state._craft.y,
                        in_grace=True)
        game_state._fuel_pods = [pod]
        drops.collect_drops(game_state._field,
                          *game_state.app.screen.get_size())
        assert game_state._craft.fuel == 200 + FUEL_POD_PICKUP
        assert game_state._fuel_pods == []

    def test_dropping_below_a_quarter_tank_should_play_the_low_fuel_cue(
            self, game_state, keep_level_alive, fake_app):
        # GIVEN a tank standing exactly on the 25% line and the Up key held,
        # THEN the frame that burns below it plays "low fuel" exactly once
        # (issue #8: the kernel relays the craft's crossing report through
        # the field's play verb):
        game_state._craft.fuel = FUEL_LOW_FRACTION * FUEL_MAX
        game_state._held_keys.add(pygame.K_UP)
        game_state.update()
        assert fake_app.sound.played.count(SPEECH_FUEL_LOW) == 1

    def test_dropping_below_a_tenth_should_play_the_critical_fuel_cue(
            self, game_state, keep_level_alive, fake_app):
        # GIVEN a tank on the 10% line and a held throttle, THEN the frame
        # below it plays "critical fuel" - and NOT "low fuel" with it, the
        # low line being far above and already crossed in any real run:
        game_state._craft.fuel = FUEL_CRITICAL_FRACTION * FUEL_MAX
        game_state._held_keys.add(pygame.K_UP)
        game_state.update()
        assert fake_app.sound.played.count(SPEECH_FUEL_CRITICAL) == 1
        assert SPEECH_FUEL_LOW not in fake_app.sound.played

    def test_refuelling_and_dropping_again_should_replay_the_low_fuel_cue(
            self, game_state, keep_level_alive, fake_app):
        # GIVEN the issue's scenario verbatim - cross the 25% line, collect a
        # pod's worth of fuel while still thrusting, cross the line again -
        # THEN the cue plays once per crossing, not once per session:
        game_state._held_keys.add(pygame.K_UP)
        game_state._craft.fuel = FUEL_LOW_FRACTION * FUEL_MAX
        game_state.update()  # 150 -> 149: the first "low fuel"
        game_state._craft.add_fuel(FUEL_POD_PICKUP)  # what a pod hands over
        for _ in range(FUEL_POD_PICKUP):  # 209 -> 149: across the line again
            game_state.update()
        assert fake_app.sound.played.count(SPEECH_FUEL_LOW) == 2

    def test_feathering_the_throttle_over_a_line_should_replay_nothing(
            self, game_state, keep_level_alive, fake_app):
        # GIVEN the low-fuel cue already said, WHEN the tank is nudged back
        # over the line by less than the re-arm margin and dropped under it
        # again and again, THEN the cue has still only been played once: issue
        # #8 wants a warning per CROSSING, and a player wobbling the throttle
        # on the line gets one (the pod test above covers a real crossing):
        game_state._craft.fuel = FUEL_LOW_FRACTION * FUEL_MAX
        game_state._held_keys.add(pygame.K_UP)
        game_state.update()  # 150 -> 149: "low fuel", and the cue is muted
        for _ in range(3):
            game_state._craft.fuel = FUEL_LOW_FRACTION * FUEL_MAX
            game_state.update()  # 150 -> 149 again, in silence
        assert fake_app.sound.played.count(SPEECH_FUEL_LOW) == 1

    def test_refuelling_upward_should_play_no_fuel_cue(self, game_state,
                                                       keep_level_alive,
                                                       fake_app):
        # GIVEN a nearly empty tank topped up across every threshold, THEN
        # the frame plays nothing at all: upward crossings are silent by
        # design (issue #8):
        game_state._craft.fuel = 1.0
        game_state._craft.add_fuel(FUEL_POD_PICKUP)
        game_state.update()
        fuel_cues = (SPEECH_FUEL_LOW, SPEECH_FUEL_CRITICAL,
                     SPEECH_FUEL_DEPLETED)
        assert not [cue for cue in fake_app.sound.played
                    if cue in fuel_cues]

    def test_draining_the_whole_tank_should_play_the_three_cues_in_order(
            self, game_state, keep_level_alive, fake_app):
        # GIVEN a full tank and a held throttle, WHEN the run goes dry, THEN
        # exactly the three cues fire - once each, in threshold order, and
        # nothing fuel-shaped before or after:
        game_state._held_keys.add(pygame.K_UP)
        for _ in range(FUEL_MAX + 2):
            game_state.update()
        fuel_cues = [cue for cue in fake_app.sound.played
                     if cue in (SPEECH_FUEL_LOW, SPEECH_FUEL_CRITICAL,
                                SPEECH_FUEL_DEPLETED)]
        assert fuel_cues == [SPEECH_FUEL_LOW, SPEECH_FUEL_CRITICAL,
                             SPEECH_FUEL_DEPLETED]
