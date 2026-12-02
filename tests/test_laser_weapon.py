"""The laser weapon object: beam maths, charge rates, and the draw.

Spec: SuperAsteroids2.md -> "Weapons -> Laser". The beam LENGTHS, WIDTHS,
DRAIN and RECHARGE tables live in constants and are pinned here, because the
only visible difference between a level-1 and a level-5 laser is these four
numbers plus its colour - and the game state does all the hitting, so the
geometry has to be exactly what the collision sampler will use.
"""

import math

import pytest

from superasteroids.constants import (
    LASER_DRAIN,
    LASER_LENGTHS,
    LASER_RECHARGE,
    LASER_SAMPLE_STEP,
    LASER_WIDTHS,
    LIGHT_BLUE,
    ORANGE,
    PLAYER_SHAPE_HEIGHT,
    WHITE,
)
from superasteroids.weapons import make_weapon
from superasteroids.weapons.base import ChargedWeapon

# Ship used by the geometry/draw tests: mid-field, nose straight up (pygame's
# 270 degrees, because +y is down).
SHIP_X, SHIP_Y = 100.0, 400.0
UP = 270.0


@pytest.fixture
def laser(fake_craft):
    """A level-1 beam already attached to a craft at the screen centre."""
    weapon = make_weapon("Laser", power_level=1)
    weapon.on_press(fake_craft, [])
    return weapon


def _aim(fake_craft, angle=UP, x=SHIP_X, y=SHIP_Y):
    fake_craft.x, fake_craft.y, fake_craft.angle = x, y, angle


def _lit(surface, spot):
    """True if the pixel is not the black background."""
    return surface.get_at((int(spot[0]), int(spot[1])))[:3] != (0, 0, 0)


def _lit_pixels(surface):
    return sum(1 for x in range(surface.get_width())
               for y in range(surface.get_height())
               if _lit(surface, (x, y)))


# ------------------------------------------------------------- level tables

class TestLevelTable:
    def test_the_beam_should_stretch_and_thicken_with_power(self):
        # GIVEN the five power levels, THEN the beam is 100/125/150/200/250 px
        # from the craft's TIP (not its center) and 1..5 px thick (spec:
        # "measured from the tip of the ship", thickness = level):
        beams = [(make_weapon("Laser", power_level=p).beam_length,
                  make_weapon("Laser", power_level=p).beam_width)
                 for p in range(1, 6)]
        assert beams == [(float(length), width)
                         for length, width in zip(LASER_LENGTHS,
                                                  LASER_WIDTHS)]
        assert LASER_LENGTHS == (100, 125, 150, 200, 250)
        assert LASER_WIDTHS == (1, 2, 3, 4, 5)

    def test_the_charge_economy_should_be_worst_at_level_one(self):
        # GIVEN the drain/recharge tables, THEN level 1 is the crippled case -
        # it burns 3 units/frame and refills at only 1, while every better
        # level drains and refills at 2 (so a level-1 laser is a short burst
        # and a level-2+ laser is a sustained weapon):
        drains = [make_weapon("Laser", power_level=p).drain_rate
                  for p in range(1, 6)]
        recharges = [make_weapon("Laser", power_level=p).recharge_rate
                     for p in range(1, 6)]
        assert drains == list(LASER_DRAIN) == [3, 2, 2, 2, 2]
        assert recharges == list(LASER_RECHARGE) == [1, 2, 2, 2, 2]

    @pytest.mark.parametrize("power,color", [
        (1, LIGHT_BLUE), (2, LIGHT_BLUE), (3, WHITE), (4, WHITE),
        (5, ORANGE),
    ])
    def test_the_beam_should_signal_its_level_by_colour(self, power, color):
        # GIVEN any level, THEN light blue at 1-2, white at 3-4 and orange at 5
        # (spec: Colour change). The same colour is reused for the HUD label,
        # so changing it moves two things at once:
        assert make_weapon("Laser", power_level=power).beam_color == color

    def test_only_level_three_and_up_should_bypass_the_split_rules(self):
        # GIVEN the level-3 threshold, THEN levels 1-2 split rocks as usual and
        # 3+ deletes them (spec: "at power level 3, destroys asteroids
        # outright"). That is the single biggest power jump in the game: 150 px
        # of beam becomes an eraser:
        assert make_weapon("Laser", power_level=1).destroys_on_hit() is False
        assert make_weapon("Laser", power_level=2).destroys_on_hit() is False
        assert make_weapon("Laser", power_level=3).destroys_on_hit() is True
        assert make_weapon("Laser", power_level=5).destroys_on_hit() is True

    def test_the_laser_should_be_a_charge_gated_beam(self, fake_craft):
        # GIVEN a fresh laser, THEN it is one of the two charged weapons and a
        # press below the activation minimum is refused outright - no beam, no
        # charge spent, and therefore no shot counted by the owning state
        # (spec: one activation per shot, 20 charge to light up):
        weapon = make_weapon("Laser", power_level=1)
        assert isinstance(weapon, ChargedWeapon)
        fake_craft.x, fake_craft.y, fake_craft.angle = SHIP_X, SHIP_Y, UP
        weapon.charge = weapon.ACTIVATE_MIN - 1
        assert weapon.on_press(fake_craft, []) is False
        assert weapon.firing is False
        assert weapon.charge == weapon.ACTIVATE_MIN - 1


# ------------------------------------------------------------- beam geometry

class TestBeamGeometry:
    def test_the_beam_should_start_at_the_crafts_tip(self, laser, fake_craft):
        # GIVEN a ship at 270 degrees (straight up), THEN the beam's origin is
        # its nose, half a shape above the center - not the center itself,
        # which would let a laser hit a rock the ship is already inside:
        _aim(fake_craft)
        tip_x, tip_y, dir_x, dir_y = laser.beam_geometry(fake_craft)
        assert (tip_x, tip_y) == pytest.approx(
            (SHIP_X, SHIP_Y - PLAYER_SHAPE_HEIGHT / 2))
        assert (dir_x, dir_y) == pytest.approx((0.0, -1.0))

    def test_the_geometry_should_be_raw_so_a_wrap_splits_the_beam(
            self, laser, fake_craft):
        # GIVEN a ship 10 px inside the top edge pointing up, THEN the geometry
        # still reports the UNWRAPPED nose position (which is now off-screen)
        # and the direction, leaving the seam split to the caller (the state
        # and the renderer each break the line at the edge - a pre-wrapped
        # origin would teleport the beam's base to the bottom edge and light up
        # the wrong half of the field):
        _aim(fake_craft, y=10.0)
        tip_x, tip_y, dir_x, dir_y = laser.beam_geometry(fake_craft)
        assert tip_y < 0.0
        assert dir_y == pytest.approx(-1.0)

    @pytest.mark.parametrize("angle,direction", [
        (0.0, (1.0, 0.0)),      # right
        (90.0, (0.0, 1.0)),     # down (+y is down in pygame)
        (180.0, (-1.0, 0.0)),   # left
        (270.0, (0.0, -1.0)),   # up
        (45.0, (math.sqrt(0.5), math.sqrt(0.5))),
    ])
    def test_the_tip_should_swivel_with_the_heading(self, laser, fake_craft,
                                                   angle, direction):
        # GIVEN any heading, THEN the origin sits half a shape along it and the
        # direction is the unit vector (this pair is the ONLY thing the state's
        # sampler needs, so a sign error here aims every laser in the game
        # backwards):
        _aim(fake_craft, angle=angle)
        tip_x, tip_y, dir_x, dir_y = laser.beam_geometry(fake_craft)
        assert (dir_x, dir_y) == pytest.approx(direction, abs=1e-6)
        assert (tip_x, tip_y) == pytest.approx(
            (SHIP_X + direction[0] * PLAYER_SHAPE_HEIGHT / 2,
             SHIP_Y + direction[1] * PLAYER_SHAPE_HEIGHT / 2), abs=1e-6)

    def test_the_reach_should_be_tip_plus_length(self, laser, fake_craft):
        # GIVEN a level-1 beam, THEN its far end is exactly beam_length past the
        # nose, i.e. 159 px above the ship's center for a level-1 laser:
        _aim(fake_craft)
        tip_x, tip_y = laser.beam_geometry(fake_craft)[:2]
        assert tip_y - laser.beam_length == pytest.approx(
            SHIP_Y - PLAYER_SHAPE_HEIGHT / 2 - 100.0)


# --------------------------------------------------------------------- draw

class TestDraw:
    def test_a_beam_that_is_not_firing_should_draw_nothing(self, fake_craft,
                                                          surface):
        # GIVEN a laser with the bar released, THEN the renderer paints zero
        # pixels (a leftover beam would be a lie about the hitbox - the state
        # stops hitting with the same flag):
        weapon = make_weapon("Laser", power_level=1)
        _aim(fake_craft)
        weapon.on_press(fake_craft, [])
        weapon.update(False)  # the bar is not held: the beam is off
        assert weapon.firing is False
        weapon.draw(surface, fake_craft)
        assert _lit_pixels(surface) == 0

    def test_a_firing_beam_should_paint_straight_up_from_the_nose(self, laser,
                                                                fake_craft,
                                                                surface):
        # GIVEN a level-1 beam fired upward from mid-field, THEN every pixel
        # column on the axis is lit from the nose to exactly beam_length away,
        # and nothing beyond it is:
        _aim(fake_craft)
        nose = int(SHIP_Y - PLAYER_SHAPE_HEIGHT / 2)
        far = int(nose - laser.beam_length)
        laser.draw(surface, fake_craft)
        for y in range(nose, far + 2, -1):
            assert _lit(surface, (SHIP_X, y)), f"missing beam at y={y}"
        assert not _lit(surface, (SHIP_X, far - 6)), "beam overshot its length"
        assert not _lit(surface, (SHIP_X + 20, nose - 50)), "beam painted off-axis"

    @pytest.mark.parametrize("power,expected_width", [(1, 1), (3, 3), (5, 5)])
    def test_the_drawn_beam_should_be_the_levels_width(self, fake_craft,
                                                      surface, power,
                                                      expected_width):
        # GIVEN each power level, THEN the painted run across the beam is the
        # level's own thickness in pixels (spec: "thickness is the power
        # level"), which is the difference between a hairline and a lightsaber:
        weapon = make_weapon("Laser", power_level=power)
        _aim(fake_craft)
        weapon.on_press(fake_craft, [])
        weapon.draw(surface, fake_craft)
        y = int(SHIP_Y - PLAYER_SHAPE_HEIGHT / 2 - 20)
        lit_across = [dx for dx in range(-4, 5)
                      if _lit(surface, (SHIP_X + dx, y))]
        assert len(lit_across) == expected_width, lit_across

    def test_a_level_five_beam_should_paint_in_orange(self, fake_craft,
                                                     surface):
        weapon = make_weapon("Laser", power_level=5)
        _aim(fake_craft)
        weapon.on_press(fake_craft, [])
        weapon.draw(surface, fake_craft)
        assert surface.get_at((int(SHIP_X),
                               int(SHIP_Y - PLAYER_SHAPE_HEIGHT / 2 - 20)))[
            :3] == ORANGE

    def test_a_beam_across_the_seam_should_wrap_rather_than_slash(self, laser,
                                                                fake_craft,
                                                                surface):
        # GIVEN a ship 20 px from the top edge firing up with a 100 px beam,
        # THEN the beam stops at the top edge and reappears at the bottom
        # instead of slashing a long line across the window (the state's hit
        # test splits at the same seam, and the two must agree or the player
        # gets shot by an invisible beam):
        _aim(fake_craft, y=20.0)
        laser.draw(surface, fake_craft)
        assert _lit(surface, (SHIP_X, 4)), "no beam approaching the top edge"
        assert _lit(surface, (SHIP_X, surface.get_height() - 4)), (
            "beam did not reappear at the bottom")
        assert not _lit(surface, (400, 300)), "beam slashed across the field"

    def test_the_drawn_length_should_be_the_collision_length(self, laser,
                                                           fake_craft,
                                                           surface):
        # GIVEN the same beam measured back out of the pixels, THEN its lit run
        # equals beam_length within a couple of sample steps. Draw and hit test
        # deliberately march with the SAME LASER_SAMPLE_STEP, and this test is
        # the tripwire if someone "just" makes the beam look longer than it
        # kills:
        _aim(fake_craft)
        laser.draw(surface, fake_craft)
        lit = [y for y in range(surface.get_height())
               if _lit(surface, (SHIP_X, y))]
        assert max(lit) - min(lit) == pytest.approx(
            laser.beam_length, abs=LASER_SAMPLE_STEP * 3)
