"""Game Mode under issue #13's Time freeze: what stops, what does not, and
what the world says while it is stopped.

The freeze is the one weapon with no collision pass and no world list, so its
rules live in the frame order (``states/game.py`` step 1), in the field's two
verbs (``states/field.py``) and nowhere else - which is exactly why they get a
file of their own rather than a class bolted onto an existing one.

What is pinned here, and why each of them is easy to lose:

  - WHICH objects the freeze holds still (rocks, saucers, saucer shots, icons,
    pods) and which it does not (the craft, the player's shots, the mines, the
    wells, the arcs, the missiles). A freeze that held the PLAYER still would
    be a death sentence rather than a weapon;
  - the length: N frames of stopped world, not N-1 and not N+1. The countdown
    ticks after the movers, and that placement IS the number;
  - it outlives a weapon switch (the ticket allows it) and dies at a level
    boundary;
  - it is not a shot, and a shot fired during a freeze scores as always;
  - the tick-tock loop runs only while frozen, STOP is spoken exactly once and
    on the press frame itself, and the thaw says nothing;
  - the spawn clocks wait with the world, so a freeze cannot be spent waiting
    for a saucer;
  - the flash is drawn over everything, at BOTH ends of the freeze, and only
    for its own 30 frames at each end.

Every object here is REAL where its motion is the assertion: ``FakeAsteroid``
and ``FakeUfo`` are deliberately stationary, so "the freeze held it still"
would pass against a double that never moved in the first place.
"""

import pygame
import pytest

from superasteroids.constants import (
    GRAY,
    POWERUP_INTERVAL,
    TIME_FREEZE_FRAMES_BY_LEVEL,
    TIME_FREEZE_LABEL_COLOR,
)
from superasteroids.entities import spawn_drop_powerup
from superasteroids.entities.asteroid import Asteroid
from superasteroids.entities.gravity_well import GravityWell
from superasteroids.entities.mine import ShrapnelMine
from superasteroids.entities.missile import HomingMissile
from superasteroids.entities.projectile import CannonProjectile
from superasteroids.entities.tesla_arc import TeslaArc
from superasteroids.entities.ufo import UFO
from superasteroids.sound import SPEECH_STOP, SFX_TIME_FREEZE_TICK
from weapon_setup import equip

WIDTH, HEIGHT = 800, 600  # the size conftest's FakeApp hands over

# A rock parked in the far corner: every test that watches motion needs a rock
# that would otherwise move, and none of them may sit anywhere near the craft
# (a frozen rock the hull touches is a Game Over, not a measurement).
ROCK_X, ROCK_Y = 120.0, 480.0
ROCK_VX, ROCK_VY = 2.0, -1.0


def _rock():
    """A real, drifting rock (the fake one is stationary by design)."""
    return Asteroid(ROCK_X, ROCK_Y, ROCK_VX, ROCK_VY, 40.0, GRAY, 0.5)


def _saucer_due_to_fire(x=620.0, y=120.0, heading=180.0):
    """A real saucer whose shot cadence is already spent, so one frame of
    ``update`` is all it takes for it to fire."""
    ufo = UFO(x=x, y=y, heading=heading, level=1)
    ufo._fire_timer = 0
    return ufo


def _freeze(state, weapon="Time freeze", power=1):
    """Equip the freeze and press SPACE the way the keyboard does.

    The press goes through ``handle_events`` rather than through the kernel's
    private routing: the whole point of these tests is that a real key press
    with a real bar in hand stops the world, and a test that called the private
    method directly could not notice the wiring coming loose.
    """
    equip(state, weapon, power)
    state.handle_events([pygame.event.Event(pygame.KEYDOWN,
                                            key=pygame.K_SPACE,
                                            mod=pygame.KMOD_NONE)])
    return state._field.time_freeze


def _corner_block_is_tinted(surface, size=40):
    """Is the top-left corner washed toward cyan?

    The flash is a full-screen tint, so EVERY pixel of that block carries it -
    black becomes a dark cyan and a starfield dot becomes a pale one, and both
    have less red than green. Sampling a corner rather than the whole surface
    is the difference between a millisecond and a second of suite time.
    """
    for y in range(size):
        for x in range(size):
            red, green, _blue = surface.get_at((x, y))[:3]
            if red >= green:
                return False
    return True


class TestWhatStops:
    def test_a_frozen_world_should_hold_the_rocks_still(self, game_state):
        # GIVEN a drifting rock and the world stopped, WHEN frames run, THEN
        # the rock does not move one pixel - and its velocity is untouched, so
        # it leaves on the same heading the moment time resumes:
        rock = _rock()
        game_state._asteroids.append(rock)
        _freeze(game_state)

        for _ in range(10):
            game_state.update()

        assert (rock.x, rock.y) == (ROCK_X, ROCK_Y)
        assert (rock.vx, rock.vy) == (ROCK_VX, ROCK_VY)

    def test_the_craft_should_keep_flying_while_the_world_is_stopped(
            self, game_state, keep_level_alive):
        # GIVEN the thrust key held during a freeze, THEN the craft still
        # accelerates: a weapon that held the PLAYER still would be a death
        # sentence rather than a way out of a corner. (The parked rock is not
        # decoration - an empty field is the level-advance trigger, and a level
        # boundary resets the craft to centre and cancels the freeze.)
        game_state._held_keys.add(pygame.K_UP)
        start_y = game_state._craft.y
        _freeze(game_state)

        for _ in range(10):
            game_state.update()

        assert game_state._craft.y < start_y

    def test_the_players_own_shots_should_keep_flying(self, game_state):
        # GIVEN a cannon slug in flight when the world stops, THEN it keeps
        # travelling: the shots already loose are the player's, and the ticket
        # wants a freeze to be a chance to SHOOT, not a pause:
        slug = CannonProjectile(x=600.0, y=480.0, vx=4.0, vy=0.0)
        game_state._projectiles.append(slug)
        _freeze(game_state)

        for _ in range(10):
            game_state.update()

        assert slug.x > 600.0

    def test_a_hostile_shot_should_hold_station_and_stay_lethal(
            self, game_state, keep_level_alive):
        # GIVEN a saucer's slug in flight when the world stops, THEN it does not
        # move - but it is still in the enemy-fire list, where the frame's step
        # 10 keeps arbitrating it: a freeze parks the shot rather than disarming
        # it, which is the honest reading of "freezes the entire world" for
        # anything already committed to flying:
        slug = CannonProjectile(x=600.0, y=120.0, vx=-4.0, vy=0.0,
                                grace_frames=0)
        game_state._ufo_projectiles.append(slug)
        _freeze(game_state)

        for _ in range(10):
            game_state.update()

        assert slug.x == 600.0
        assert slug in game_state._ufo_projectiles

    def test_a_frozen_saucer_should_neither_drift_nor_fire(self, game_state):
        # GIVEN a saucer that is due to shoot, WHEN the world is stopped, THEN
        # it holds station AND keeps its peace - and because its fire timer is
        # not ticked either, it does not answer the freeze the instant the
        # world starts moving again:
        ufo = _saucer_due_to_fire()
        game_state._ufos.append(ufo)
        _freeze(game_state)

        for _ in range(10):
            game_state.update()

        assert (ufo.x, ufo.y) == (620.0, 120.0)
        assert game_state._ufo_projectiles == []

    def test_a_frozen_saucer_should_fire_the_frame_the_world_thaws(self,
                                                                  game_state,
                                                                  keep_level_alive):
        # GIVEN the same saucer after the freeze has worn off, THEN its spent
        # cadence fires on the first unfrozen frame - the timer waited with it:
        ufo = _saucer_due_to_fire()
        game_state._ufos.append(ufo)
        freeze = _freeze(game_state)
        for _ in range(freeze.frames_frozen):
            game_state.update()
        assert game_state._ufo_projectiles == []

        game_state.update()  # the first frame the world moves again

        assert len(game_state._ufo_projectiles) == 1

    def test_frozen_icons_and_pods_should_stop_drifting(self, game_state):
        # GIVEN a drifting icon and a pod, WHEN the world is stopped, THEN
        # neither one slides an inch (their velocities are still there - a well's
        # pull is step 2 of the frame order and does not wait for the freeze):
        icon = spawn_drop_powerup(600.0, 480.0)
        icon.vx, icon.vy = 1.5, -1.5  # drift of its own, the way a well would leave it
        game_state._powerups.append(icon)
        pod = spawn_drop_powerup(640.0, 520.0)
        pod.vx, pod.vy = -1.5, 1.5
        game_state._fuel_pods.append(pod)
        _freeze(game_state)

        for _ in range(10):
            game_state.update()

        assert (icon.x, icon.y) == (600.0, 480.0)
        assert (pod.x, pod.y) == (640.0, 520.0)

    def test_mines_wells_and_arcs_should_keep_ticking(self, game_state):
        # GIVEN one of each of the weapons the freeze does NOT hold, THEN all
        # three of their clocks still run: the freeze stops MOTION, not every
        # clock in the world - a mine still arms and a well still expires:
        mine = ShrapnelMine(x=600.0, y=480.0, vx=0.0, vy=0.0, power_level=1)
        well = GravityWell(x=640.0, y=520.0, power_level=1)
        arc = TeslaArc(x=660.0, y=440.0, power_level=1)
        pulses, remaining = mine._pulse_frame, well.frames_remaining
        game_state._mines.append(mine)
        game_state._wells.append(well)
        game_state._arcs.append(arc)
        _freeze(game_state)

        for _ in range(10):
            game_state.update()

        assert mine._pulse_frame > pulses
        assert well.frames_remaining < remaining
        assert arc.frames_remaining < 10  # the bolt aged with everything else

    def test_missiles_should_keep_hunting_through_a_freeze(
            self, game_state, keep_level_alive):
        # GIVEN a rocket in flight, WHEN the world stops, THEN it keeps burning
        # toward its prey - the freeze is a weapon for the PLAYER, and their
        # missiles are not part of the world that stopped:
        missile = HomingMissile(x=600.0, y=480.0, vx=6.0, vy=0.0, angle=0.0)
        game_state._missiles.append(missile)
        _freeze(game_state)

        for _ in range(10):
            game_state.update()

        assert missile.x > 600.0
        assert missile.fuel < 600.0  # it burned fuel the whole time


class TestLength:
    def test_the_world_should_be_stopped_for_exactly_the_tables_frames(
            self, game_state):
        # GIVEN a power-1 freeze, THEN the rocks hold still for exactly
        # TIME_FREEZE_FRAMES_BY_LEVEL[0] frames and move on the very next one:
        # the countdown ticks AFTER the movers, and that placement is the whole
        # difference between 180 and 179:
        rock = _rock()
        game_state._asteroids.append(rock)
        freeze = _freeze(game_state, power=1)
        frozen_frames = TIME_FREEZE_FRAMES_BY_LEVEL[0]
        assert freeze.frames_frozen == frozen_frames

        # Every one of those frames moves the world's motion section BEFORE the
        # stopwatch ticks it down, so the rock is held still on all of them -
        # including the last, whose tick is what ends the freeze.
        for _ in range(frozen_frames):
            game_state.update()
            assert (rock.x, rock.y) == (ROCK_X, ROCK_Y), "thawed early"

        assert game_state._field.frozen is False

        game_state.update()  # and the first unfrozen one
        assert rock.x != ROCK_X

    @pytest.mark.parametrize("power", [1, 2, 3, 4, 5])
    def test_each_power_level_should_stop_the_world_for_its_own_row(
            self, game_state, power):
        # GIVEN each power level, THEN the stopwatch is armed with that row's
        # number of frames (a power-5 weapon that still froze for 3 seconds
        # would be invisible to every other test in the game):
        _freeze(game_state, power=power)

        assert game_state._field.time_freeze.frames_frozen == \
            TIME_FREEZE_FRAMES_BY_LEVEL[power - 1]


class TestLifetime:
    def test_switching_weapons_should_not_thaw_the_world(self, game_state,
                                                         keep_level_alive):
        # GIVEN a freeze in flight, WHEN the player draws a different weapon,
        # THEN the world stays stopped: the ticket allows a switch mid-freeze,
        # and this is the rule that makes the stopwatch a FIELD property rather
        # than a property of the weapon in hand:
        rock = _rock()
        game_state._asteroids.append(rock)
        _freeze(game_state)
        for _ in range(3):
            game_state.update()

        equip(game_state, "Cannon")

        assert game_state._field.frozen is True
        game_state.update()
        assert (rock.x, rock.y) == (ROCK_X, ROCK_Y)

    def test_a_level_advance_should_start_the_world_moving(self, game_state,
                                                           fake_asteroid):
        # GIVEN a freeze in flight at the moment the last rock dies, THEN the
        # next level begins moving: a stopped world inherited across a boundary
        # would freeze the level the player just earned:
        game_state._asteroids.append(fake_asteroid(120.0, 480.0))
        _freeze(game_state)
        game_state.update()
        assert game_state._field.frozen is True

        game_state._asteroids = []  # the level-advance trigger
        game_state.update()

        assert game_state._field.frozen is False
        assert game_state._field.time_freeze.flash_alpha == 0

    def test_a_brand_new_world_should_start_thawed(self, game_state):
        # GIVEN a field nobody has fired anything on, THEN it is moving: the
        # stopwatch exists from the first frame, so no caller has to remember
        # to build one before asking ``frozen``:
        assert game_state._field.frozen is False
        assert game_state._field.time_freeze is not None


class TestScoring:
    def test_activating_the_freeze_should_not_count_as_a_shot(self, game_state,
                                                              keep_level_alive):
        # GIVEN the freeze in hand with a full bar, WHEN it is fired, THEN the
        # shot tally does not move and no column grows (issue #13: "activating
        # the freeze time weapon does not count as a 'shot'"). The weapon DOES
        # make a noise - its cue lives in TestSound, and a press that is not a
        # shot is still a press that is heard:
        before = game_state._score.shots_fired
        _freeze(game_state)

        game_state.update()

        assert game_state._score.shots_fired == before
        assert game_state._score.shots_by_weapon.get("Time freeze", 0) == 0

    def test_a_shot_fired_during_a_freeze_should_score_as_always(
            self, game_state, keep_level_alive):
        # GIVEN the cannon in hand while the world is stopped, THEN its shot is
        # recorded and hits as usual: the freeze changes what MOVES, not what
        # the player is allowed to do about it. Order matters - freezing first
        # and switching second is also the ticket's own case (a weapon switch
        # mid-freeze is allowed, and the freeze is none of the new hand's
        # business):
        _freeze(game_state, power=1)
        equip(game_state, "Cannon")
        game_state.update()
        assert game_state._field.frozen is True

        state_before = game_state._score.shots_fired
        game_state.handle_events([pygame.event.Event(pygame.KEYDOWN,
                                                    key=pygame.K_SPACE,
                                                    mod=pygame.KMOD_NONE)])

        assert game_state._score.shots_fired == state_before + 1


class TestSound:
    def test_the_tick_tock_should_run_only_while_the_world_is_stopped(
            self, game_state, keep_level_alive):
        # GIVEN a freeze, THEN the loop is in the wanted set for exactly the
        # frozen frames and gone the frame after - a loop rather than a cue per
        # frame, so a three-second freeze and an eight-second one sound the
        # same and neither stutters:
        _freeze(game_state)
        frozen_frames = game_state._field.time_freeze.frames_frozen

        for _ in range(frozen_frames):
            game_state.update()
            assert SFX_TIME_FREEZE_TICK in game_state.app.sound.active_loops

        game_state.update()  # the first frame the world moves again

        assert SFX_TIME_FREEZE_TICK not in game_state.app.sound.active_loops

    def test_firing_the_freeze_should_say_stop_once_on_the_press_frame(
            self, game_state, keep_level_alive):
        # GIVEN the freeze in hand at full charge, WHEN it is fired, THEN STOP
        # is the cue that press makes - on the frame the world is told to hold
        # still, next to the flash and ahead of the tick-tock loop. This is
        # issue #13's "activation should play a sound effect", and it is the
        # only cue the weapon has: there is no projectile to launch:
        _freeze(game_state)

        assert game_state.app.sound.played == [SPEECH_STOP]

    def test_the_freeze_wearing_off_should_say_nothing(
            self, game_state, keep_level_alive):
        # GIVEN a freeze that runs to the end of its countdown, THEN STOP was
        # spoken once, at the press, and the thaw adds nothing: the end of the
        # effect is shown (the flash again) and heard (the tick-tock stopping),
        # and a second word on the last frame would put the freeze's only cue
        # at the wrong end of it:
        _freeze(game_state)

        for _ in range(game_state._field.time_freeze.frames_frozen):
            game_state.update()
        assert game_state._field.frozen is False
        assert game_state.app.sound.count(SPEECH_STOP) == 1

        for _ in range(30):
            game_state.update()

        assert game_state.app.sound.count(SPEECH_STOP) == 1

    def test_a_freeze_restarted_mid_freeze_should_say_stop_again(
            self, game_state, keep_level_alive):
        # GIVEN a world already stopped and an icon that refilled the meter
        # (the only way to fire twice in one freeze), WHEN the player presses
        # again, THEN the press is announced exactly like a first one - a fresh
        # word, a fresh flash and a fresh countdown - because the ticket's
        # re-activation is a new activation, not an extension of the old one:
        _freeze(game_state)
        for _ in range(30):
            game_state.update()
        game_state._field.acquire_weapon("Time freeze")
        before = game_state._field.time_freeze.frames_frozen
        game_state.app.sound.played.clear()

        game_state.handle_events([pygame.event.Event(
            pygame.KEYDOWN, key=pygame.K_SPACE, mod=pygame.KMOD_NONE)])

        assert game_state.app.sound.played == [SPEECH_STOP]
        assert game_state._field.time_freeze.frames_frozen > before
        assert game_state._field.time_freeze.flash_alpha > 0

    def test_a_pause_should_silence_the_tick_tock_and_a_resume_restore_it(
            self, game_state, keep_level_alive):
        # GIVEN a frozen world and the loop running, WHEN the app clears the
        # loop set the way every pause/mode transition does (App.to_pause),
        # THEN the per-frame sync puts it back on resume - which is the whole
        # reason the loops are reconciled every frame instead of started once
        # (assets/sfx/README.md: "played on loop while time is frozen, but not
        # when the game is paused"):
        _freeze(game_state)
        game_state.update()
        assert SFX_TIME_FREEZE_TICK in game_state.app.sound.active_loops

        game_state.app.sound.stop_loops()
        assert game_state.app.sound.active_loops == set()

        game_state.update()

        assert game_state.app.sound.active_loops == {SFX_TIME_FREEZE_TICK}

    def test_a_freeze_that_never_happened_should_say_nothing(self, game_state,
                                                            keep_level_alive):
        # GIVEN a world that was never frozen, THEN no STOP is ever spoken: the
        # cue hangs off the press and nothing else, so neither a long run nor a
        # thaw can manufacture one:
        for _ in range(10):
            game_state.update()

        assert game_state.app.sound.count(SPEECH_STOP) == 0


class TestSpawnClocks:
    def test_the_spawn_clocks_should_wait_with_the_world(self, game_state,
                                                         keep_level_alive):
        # GIVEN both clocks running, WHEN the world is stopped, THEN neither
        # ticks: a freeze spent waiting for a saucer to arrive would be a way to
        # farm the spawn table, and a saucer born mid-freeze would open fire the
        # instant it thawed:
        powerup_timer, ufo_timer = (game_state._powerup_timer,
                                    game_state._ufo_timer)
        _freeze(game_state)

        for _ in range(30):
            game_state.update()

        assert game_state._powerup_timer == powerup_timer
        assert game_state._ufo_timer == ufo_timer

    def test_the_clocks_should_resume_when_the_world_does(self, game_state,
                                                          keep_level_alive):
        # GIVEN the same two clocks after the freeze, THEN they run again from
        # where they were parked - suspended, not reset:
        _freeze(game_state)
        parked = game_state._powerup_timer
        for _ in range(game_state._field.time_freeze.frames_frozen):
            game_state.update()

        game_state.update()

        assert game_state._powerup_timer == parked - 1


class TestFlash:
    def test_the_flash_should_be_painted_over_the_whole_screen(self, game_state,
                                                              surface):
        # GIVEN a freeze that has just been fired, THEN drawing the frame tints
        # every corner of the screen - including over the HUD, because the
        # ticket says "the screen should flash". The rock is a real one because
        # ``draw()`` asks every object to paint itself, and a fake that cannot
        # draw would fail the frame rather than the flash:
        game_state._asteroids.append(_rock())
        _freeze(game_state)

        game_state.draw(surface)

        assert _corner_block_is_tinted(surface)

    def test_the_thaw_should_flash_the_screen_too(self, game_state, surface):
        # GIVEN a freeze that runs the whole way down to zero, THEN the frame
        # the world starts moving again is tinted as hard as the frame the
        # freeze began (issue #13: "at the end of the freeze time effect, the
        # screen flashes again"), and the 30 frames after that fade are not -
        # two announcements, not one long stain:
        game_state._asteroids.append(_rock())
        freeze = _freeze(game_state)

        for _ in range(freeze.frames_frozen):
            game_state.update()
        assert game_state._field.frozen is False

        surface.fill((0, 0, 0))
        game_state.draw(surface)

        assert _corner_block_is_tinted(surface)

        for _ in range(30):
            game_state.update()

        surface.fill((0, 0, 0))
        game_state.draw(surface)

        assert not _corner_block_is_tinted(surface)

    def test_the_flash_should_be_gone_after_its_own_frames(self, game_state,
                                                           surface):
        # GIVEN the same frame drawn after the flash has run out, THEN nothing
        # is tinted: the overlay is 30 frames of announcement, not a stain over
        # the rest of the freeze:
        game_state._asteroids.append(_rock())
        _freeze(game_state)
        for _ in range(30):
            game_state.update()

        surface.fill((0, 0, 0))
        game_state.draw(surface)

        assert not _corner_block_is_tinted(surface)

    def test_the_flash_colour_should_be_the_weapons_own_hud_colour(
            self, game_state, surface):
        # GIVEN the overlay, THEN it is the freeze's cyan and nothing else's:
        # the icon, the HUD label and the flash are one colour by construction
        # (POWERUP_TYPES and TimeFreezeWeapon.LABEL_COLOR), and a flash in some
        # other hue would be a fourth colour for one weapon:
        _freeze(game_state)
        surface.fill((0, 0, 0))

        game_state._draw_time_freeze_flash(surface)

        alpha = game_state._field.time_freeze.flash_alpha
        red, green, blue = surface.get_at((0, 0))[:3]
        # pygame's blitter rounds a tinted channel DOWN, so the wash lands a
        # unit under the arithmetic - within a unit of it, and unmistakably the
        # weapon's cyan rather than some other hue.
        assert red == 0
        assert green == pytest.approx(alpha, abs=1)
        assert blue == pytest.approx(alpha, abs=1)
        assert (red, green, blue) != (0, 0, 0)
