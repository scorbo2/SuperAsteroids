"""Entity: shrapnel mines.

Spec: SuperAsteroids2.md -> "Weapons -> Shrapnel Mines". The mine object owns
two independent clocks (a 90-frame launch grace and a 60-frame fuse that only
runs once something arms it), friction that brakes it to a dead stop, and the
pulsing crosshair whose 120-frame cycle doubles as the game state's "scanning"
sound cue. The activation/detonation *decisions* are the game state's job and
are tested in test_game_state_mines.py.
"""

import math

import pytest

from superasteroids.constants import (
    MINE_ACTIVATION_RADIUS,
    MINE_CROSSHAIR_ACTIVE,
    MINE_CROSSHAIR_IDLE,
    MINE_CROSSHAIR_PULSE_INTERVAL,
    MINE_CROSSHAIR_PULSE_YELLOWS,
    MINE_DETONATION_DELAY,
    MINE_GRACE,
    MINE_RADIUS,
    PLAYER_FRICTION,
    PLAYER_STALL_SPEED,
    YELLOW,
)
from superasteroids.entities.mine import ShrapnelMine

WIDTH, HEIGHT = 800, 600


@pytest.fixture
def mine():
    """A stationary mine mid-screen, freshly dropped."""
    return ShrapnelMine(x=400.0, y=300.0, vx=0.0, vy=0.0, power_level=1)


class TestGeometry:
    def test_a_mine_should_be_a_12_px_body_with_an_invisible_150_px_fuse(
            self, mine):
        # GIVEN a mine straight out of the weapon, THEN its drawn body is 12 px
        # and its activation band 150 px - the two numbers the spec gives, and
        # the source of the "mine looks smaller than its trigger" surprise
        # (only the body can be TOUCHED, only the band can ARM it):
        assert mine.radius == MINE_RADIUS == 12
        assert mine.activation_radius == MINE_ACTIVATION_RADIUS == 150

    def test_a_fresh_mine_should_be_graced_unarmed_and_counting_down(
            self, mine):
        # GIVEN a mine dropped this frame, THEN it is inside its 90-frame
        # launch grace, not yet armed, and carrying a 60-frame fuse. The fuse
        # value is present but frozen until something arms it (spec: the mine
        # does not activate the moment it is dropped):
        assert mine.in_grace is True
        assert mine.grace_frames == MINE_GRACE == 90
        assert mine.activated is False
        assert mine.detonation_timer == MINE_DETONATION_DELAY == 60

    @pytest.mark.parametrize("power", [1, 2, 3, 4, 5])
    def test_a_mine_should_carry_its_launch_power(self, power):
        # GIVEN the weapon's power at the moment of the drop, THEN the mine
        # keeps it for life: the level picks the shrapnel's size and speed when
        # it eventually bursts, so a mid-flight weapon change cannot re-arm a
        # mine already in play (spec: "power level at launch")
        mine = ShrapnelMine(x=0.0, y=0.0, vx=0.0, vy=0.0, power_level=power)
        assert mine.power_level == power


class TestGraceAndFuse:
    def test_the_grace_should_count_down_and_then_expire(self, mine):
        # GIVEN the launch grace, THEN it burns one frame per tick and the mine
        # becomes live on the frame after it runs out. The grace is what makes
        # dropping mines survivable at all (spec: the craft is immune during it)
        for _ in range(MINE_GRACE):
            mine.update(WIDTH, HEIGHT)
        assert mine.in_grace is False
        assert mine.grace_frames == 0

    def test_the_grace_should_not_start_the_fuse(self, mine):
        # GIVEN a mine ticked past its whole grace with nothing nearby, THEN
        # the fuse is still sitting at its full 60 frames. The two clocks are
        # deliberately independent, so a "detonates 150 frames after launch"
        # reading of the spec is wrong:
        for _ in range(MINE_GRACE + 30):
            mine.update(WIDTH, HEIGHT)
        assert mine.detonation_timer == MINE_DETONATION_DELAY

    def test_activating_should_light_a_full_60_frame_fuse(self, mine):
        # GIVEN an unarmed mine, THEN arming it starts (not continues) the
        # countdown at 60, and it then ticks once per frame:
        mine.activate()
        assert mine.activated is True
        assert mine.detonation_timer == MINE_DETONATION_DELAY
        mine.update(WIDTH, HEIGHT)
        assert mine.detonation_timer == MINE_DETONATION_DELAY - 1

    def test_activating_twice_should_not_re_light_the_fuse(self, mine):
        # GIVEN a mine already armed and ticking, THEN a second activation is a
        # no-op (spec: arming is latching). Without the latch, an object sitting
        # in the activation band would keep the mine permanently 60 frames from
        # exploding and it would never go off:
        mine.activate()
        for _ in range(20):
            mine.update(WIDTH, HEIGHT)
        mine.activate()
        assert mine.detonation_timer == MINE_DETONATION_DELAY - 20

    def test_an_armed_mine_should_keep_counting_past_zero(self, mine):
        # GIVEN the fuse running out, THEN the mine itself just reports a
        # negative timer: removing it and spawning the burst is the game
        # state's job (this pins the contract the state's `<= 0` check relies
        # on):
        mine.activate()
        for _ in range(MINE_DETONATION_DELAY):
            mine.update(WIDTH, HEIGHT)
        assert mine.detonation_timer == 0
        mine.update(WIDTH, HEIGHT)
        assert mine.detonation_timer == -1

    def test_activating_during_the_grace_should_be_allowed(self, mine):
        # GIVEN a mine still inside its grace, THEN arming still works. The
        # grace protects the CRAFT from a contact detonation; it is not a
        # general invulnerability (spec: during grace the craft is the ONE
        # object immune to contact):
        mine.activate()
        assert mine.activated is True
        assert mine.in_grace is True


class TestCoasting:
    def test_a_dropped_mine_should_coast_to_a_dead_stop(self):
        # GIVEN a mine kicked backward at 2 px/frame, THEN it uses the same
        # friction and stall threshold as the player craft and ends up exactly
        # stationary (spec: the mine "decelerates to a stop"). Pinning the
        # shared constants here: an early build left mines drifting forever,
        # which turns a placed weapon into a moving hazard:
        mine = ShrapnelMine(x=400.0, y=300.0, vx=2.0, vy=0.0, power_level=1)
        start = (mine.x, mine.y)
        # The same geometric decay the entity applies, summed by hand: each
        # frame multiplies first, then moves, and the tail is cut off by the
        # stall threshold.
        expected = 0.0
        speed = 2.0
        while True:
            speed *= PLAYER_FRICTION
            if speed < PLAYER_STALL_SPEED:
                break  # the entity snaps to a dead stop instead of moving
            expected += speed
        for _ in range(600):
            mine.update(WIDTH, HEIGHT)
        assert (mine.vx, mine.vy) == (0.0, 0.0)
        assert math.hypot(mine.x - start[0], mine.y - start[1]) == (
            pytest.approx(expected, abs=1e-9))

    def test_a_stopped_mine_should_hang_in_place(self, mine):
        # GIVEN a stationary mine, THEN ticking it changes nothing but its
        # clocks (a well-placed mine stays where it was placed):
        before = (mine.x, mine.y, mine.vx, mine.vy)
        for _ in range(60):
            mine.update(WIDTH, HEIGHT)
        assert (mine.x, mine.y, mine.vx, mine.vy) == before

    def test_a_coasting_mine_should_wrap_its_body(self, mine):
        # GIVEN a mine aimed at the right edge, THEN it reappears inside the
        # LEFT edge using its own radius as the margin:
        mine.x, mine.y, mine.vx, mine.vy = 795.0, 300.0, 20.0, 0.0
        mine.update(WIDTH, HEIGHT)
        # wrap_around's convention: the CENTRE lives in [-radius, width+radius),
        # so a wrapped sprite hangs partly off-screen at both edges instead of
        # being snapped fully inside (it re-enters only when fully off-screen).
        assert -MINE_RADIUS <= mine.x < -MINE_RADIUS + 20.0, (
            f"mine reappeared at x={mine.x}, not just outside the left edge")

    def test_friction_should_be_applied_before_the_move(self, mine):
        # GIVEN a mine kicked at (3, 0), THEN the first tick moves it by the
        # FRICTIONED speed, not the launch speed. Trivial order detail, but it
        # decides whether the first frame of a drop matches the drawn kick:
        mine.vx, mine.vy = 3.0, 0.0
        mine.update(WIDTH, HEIGHT)
        assert mine.x == pytest.approx(400.0 + 3.0 * PLAYER_FRICTION)


# -------------------------------------------------------------- contact tests

class TestTouching:
    def test_contact_should_use_the_drawn_body_radius(self, mine):
        # GIVEN the mine at the origin, THEN a 10 px object is touching at
        # exactly 22 px centre-to-centre and not at 22.1 (radius 12 + 10). The
        # body is the ONLY contact test: getting this wrong would make the
        # invisible 150 px band a kill zone:
        assert mine.touching(412.0 + 10.0, 300.0, 10.0, WIDTH, HEIGHT) is True
        assert mine.touching(412.0 + 10.1, 300.0, 10.0, WIDTH, HEIGHT) is False

    def test_the_activation_band_should_be_measured_centre_to_centre(
            self, mine):
        # GIVEN the 150 px band, THEN an object counts at centre-to-centre
        # 150 + its own radius and not one beyond. Note the code adds the
        # OTHER object's radius (mine centre to object centre + radius), so a
        # big rock arms the mine from further out than its near edge - a
        # quirk worth knowing about when tuning the radius:
        assert mine.within_activation_radius(550.0 + 10.0, 300.0, 10.0,
                                            WIDTH, HEIGHT) is True
        assert mine.within_activation_radius(550.0 + 10.1, 300.0, 10.0,
                                            WIDTH, HEIGHT) is False

    def test_both_radii_should_reach_through_the_screen_wrap(self, mine):
        # GIVEN a mine 5 px inside the left edge, THEN both tests see an object
        # near the right edge (spec: everything here is wrap-aware, and a mine
        # in a corner that only works from one side is half a mine):
        mine.x = 5.0
        assert mine.touching(WIDTH - 7.0, 300.0, 10.0, WIDTH,
                             HEIGHT) is True
        assert mine.within_activation_radius(WIDTH - 100.0, 300.0, 10.0,
                                            WIDTH, HEIGHT) is True
        assert mine.within_activation_radius(WIDTH - 200.0, 300.0, 10.0,
                                            WIDTH, HEIGHT) is False


# ----------------------------------------------------------------- the pulse

class TestCrosshairPulse:
    def test_the_crosshair_should_pulse_yellow_on_a_120_frame_cycle(self):
        # GIVEN a freshly dropped mine, THEN its crosshair is yellow for the
        # first 5 frames of each 120-frame cycle. The game state listens for the
        # cycle's first frame to play the "scanning" cue, so the period is a
        # contract with the audio, not just a visual:
        mine = ShrapnelMine(x=0.0, y=0.0, vx=0.0, vy=0.0, power_level=1)
        assert mine.pulse_onset is True, "a fresh mine starts on pulse frame 0"
        assert mine.crosshair_color() == YELLOW
        for _ in range(MINE_CROSSHAIR_PULSE_YELLOWS):
            mine.update(WIDTH, HEIGHT)
        assert mine.crosshair_color() == MINE_CROSSHAIR_IDLE
        assert mine.pulse_onset is False
        for _ in range(MINE_CROSSHAIR_PULSE_INTERVAL
                       - MINE_CROSSHAIR_PULSE_YELLOWS):
            mine.update(WIDTH, HEIGHT)
        assert mine.pulse_onset is True
        assert mine.crosshair_color() == YELLOW

    def test_an_armed_mine_should_read_red_between_pulses(self, mine):
        # GIVEN the same mine after arming, THEN the resting colour changes from
        # idle gray to light red - the player's only visual hint that the fuse
        # is lit (the pulse itself is the "scanning" phase):
        for _ in range(MINE_CROSSHAIR_PULSE_YELLOWS):
            mine.update(WIDTH, HEIGHT)
        assert mine.crosshair_color() == MINE_CROSSHAIR_IDLE
        mine.activate()
        assert mine.crosshair_color() == MINE_CROSSHAIR_ACTIVE

    def test_the_pulse_counter_should_never_reset_after_launch(self, mine):
        # GIVEN a mine that has been alive for a long time, THEN its pulse clock
        # keeps running monotonically even while the mine sits perfectly still.
        # It is a "live mine" heartbeat, not a motion indicator, and the SFX
        # cue depends on it not restarting:
        onsets = []
        for frame in range(500):
            if mine.pulse_onset:
                onsets.append(frame)
            mine.update(WIDTH, HEIGHT)
        assert onsets == [0, 120, 240, 360, 480]
        assert mine._pulse_frame == 500


# ---------------------------------------------------------------------- draw

class TestDraw:
    def test_drawing_should_paint_a_white_ringed_body_and_crosshair(self, mine,
                                                                   surface):
        # GIVEN a mine at (100, 100), THEN the drawing is a brown disc with a
        # white ring and a vertical plus horizontal crosshair line through the
        # centre (spec's exact description). A pixel test rather than a mock:
        # the crosshair is the mine's ONLY tell to the player:
        mine.x, mine.y = 100.0, 100.0
        mine.draw(surface)
        assert surface.get_at((100, 100))[:3] == YELLOW  # crosshair on pulse 0
        assert surface.get_at((106, 106))[:3] == (139, 69, 19)  # brown body
        assert surface.get_at((100, 100 + MINE_RADIUS - 1))[:3] == (
            255, 255, 255)  # white outline
        assert surface.get_at((100, 100 + MINE_RADIUS + 4))[:3] == (0, 0, 0)

    def test_the_crosshair_should_be_the_colour_of_its_state(self, mine,
                                                           surface):
        # GIVEN an armed mine between pulses, THEN the crosshair pixels actually
        # painted are the light-red active colour (the colour rule and the draw
        # have to agree - the state plays its cue off the same cycle):
        mine.x, mine.y = 100.0, 100.0
        mine.activate()
        for _ in range(MINE_CROSSHAIR_PULSE_YELLOWS):
            mine.update(WIDTH, HEIGHT)
        mine.draw(surface)
        assert surface.get_at((100, 100))[:3] == MINE_CROSSHAIR_ACTIVE
