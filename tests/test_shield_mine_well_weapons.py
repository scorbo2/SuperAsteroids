"""The ramming shield, shrapnel-mine and gravity-well weapon objects.

Spec: SuperAsteroids2.md -> "Weapons". These three share a quirk the cannon does
not have: ``on_press`` is handed the list of objects already in play (rings have
none, mines and wells have their own), and a press that would breach the level's
in-play cap must return False so the owning state records no shot and plays no
fire cue. The cap tables - and the fact that a blocked press is not a "shot" -
are much of what these tests pin.
"""

import pytest

from superasteroids.constants import (
    GRAVITY_WELL_LAUNCH_DISTANCE,
    GRAVITY_WELL_LABEL_COLOR,
    GRAVITY_WELL_LEVEL_SPECS,
    MINE_BACK_LAUNCH_SPEED,
    MINE_LEVEL_SPECS,
    MINE_RADIUS,
    PLAYER_SHAPE_HEIGHT,
    RED,
    SHIELD_BOUNCE_DIVISORS,
    SHIELD_BORDER_WIDTHS,
    SHIELD_DRAIN,
    SHIELD_RADII,
    SHIELD_RECHARGE,
    WEAPON_CHARGE_MAX,
    WEAPON_MIN_ACTIVATE_CHARGE,
)
from superasteroids.entities.gravity_well import GravityWell
from superasteroids.entities.mine import ShrapnelMine
from superasteroids.weapons import make_weapon
from superasteroids.weapons.base import ChargedWeapon

UP = 270.0  # pygame's screen angles: +y is down, so 270 points up
SHIP_X, SHIP_Y = 400.0, 300.0


@pytest.fixture
def ship(fake_craft):
    """A craft mid-field with its nose up. A real instance: the fixture hands
    back the class, and these tests move the ship around."""
    return fake_craft(x=SHIP_X, y=SHIP_Y, angle=UP)


def _press(weapon, craft, in_play):
    """Press the bar and hand back the object the weapon added, if any."""
    return in_play[-1] if weapon.on_press(craft, in_play) else None


# ------------------------------------------------------------ ramming shield

class TestShieldWeapon:
    def test_a_press_should_raise_the_ring(self, ship):
        # GIVEN a shield weapon, THEN a press puts the ring up. The game state
        # reads the same `firing` flag for the ram arbitration and the draw, so
        # a painted ring and an active hitbox can never disagree:
        weapon = make_weapon("Shield", power_level=1)
        assert weapon.on_press(ship, []) is True
        assert weapon.firing is True

    def test_the_shield_should_be_a_charged_weapon(self):
        # GIVEN the second of the two charged weapons, THEN it shares the
        # laser's economy: 100 units of charge and a 20 unit activation floor
        # (spec: "charge rules match the laser's")
        weapon = make_weapon("Shield", power_level=1)
        assert isinstance(weapon, ChargedWeapon)
        assert weapon.CHARGE_MAX == WEAPON_CHARGE_MAX == 100
        assert weapon.ACTIVATE_MIN == WEAPON_MIN_ACTIVATE_CHARGE == 20

    def test_a_press_below_the_charge_minimum_should_be_refused(self, ship):
        # GIVEN a nearly drained ring, THEN the press is refused and what charge
        # is left is NOT spent (spec: cannot activate below 20). This floor is
        # what stops a player dribbling one-charge rams forever:
        weapon = make_weapon("Shield", power_level=1)
        weapon.charge = WEAPON_MIN_ACTIVATE_CHARGE - 1
        assert weapon.on_press(ship, []) is False
        assert weapon.firing is False
        assert weapon.charge == WEAPON_MIN_ACTIVATE_CHARGE - 1

    def test_holding_the_bar_should_drain_and_releasing_should_refill(self,
                                                                     ship):
        # GIVEN a raised ring, THEN it burns the level's drain per frame while
        # the bar is held, refills at its recharge rate the moment the bar is
        # up, and drops by itself when the charge runs out (spec: the shield is
        # a meter, not a magazine):
        weapon = make_weapon("Shield", power_level=1)
        weapon.on_press(ship, [])
        weapon.update(True)
        assert weapon.charge == pytest.approx(
            WEAPON_CHARGE_MAX - SHIELD_DRAIN[0])
        for _ in range(40):
            weapon.update(True)
        assert weapon.firing is False, "a drained ring must drop on its own"
        assert weapon.charge == pytest.approx(0.0)
        weapon.update(False)
        assert weapon.charge == pytest.approx(SHIELD_RECHARGE[0])

    @pytest.mark.parametrize("power,expected", [(1, 35.0), (2, 35.0),
                                                (3, 40.0), (4, 50.0),
                                                (5, 100.0)])
    def test_the_ring_should_follow_its_own_geometry_table(self, ship, power,
                                                          expected):
        # GIVEN the five levels, THEN the ring radius is 35/35/40/50/100 px
        # (constants note: the spec text sketched 35 -> 60; the shipped table
        # plateaus at 35 for level 2 and triples it at level 5). Level 1 and 2
        # are the same SIZE and differ only in charge and bounce:
        weapon = make_weapon("Shield", power_level=power)
        assert weapon.shield_radius == expected
        assert SHIELD_RADII == (35, 35, 40, 50, 100)

    def test_higher_levels_should_bounce_gently_and_draw_thickly(self, ship):
        # GIVEN the tables, THEN the bounce DIVISOR is 5/8/10/10/10 (a bigger
        # divisor means a GENTLER shove: the state divides the obstacle radius
        # by it) and the ring border is 1/2/4/5/10 px. Note level 2 is the odd
        # one: same ring as level 1 but half the knock-back:
        for power in range(1, 6):
            weapon = make_weapon("Shield", power_level=power)
            assert weapon.bounce_divisor == pytest.approx(
                SHIELD_BOUNCE_DIVISORS[power - 1])
            assert weapon.border_width == SHIELD_BORDER_WIDTHS[power - 1]
        assert make_weapon("Shield", power_level=1).bounce_divisor < (
            make_weapon("Shield", power_level=2).bounce_divisor)

    def test_only_level_five_should_go_orange(self, ship):
        # GIVEN the ring's colour rule, THEN levels 1-4 are red and level 5 is
        # orange (spec: Colour change) - the same "last level is a different
        # colour" trick the laser uses, on a much bigger ring:
        assert make_weapon("Shield", power_level=1).shield_color == RED
        assert make_weapon("Shield", power_level=4).shield_color == RED
        assert make_weapon("Shield", power_level=5).shield_color == (
            255, 165, 0)

    def test_only_level_three_and_up_should_bypass_the_split_rules(self, ship):
        # GIVEN the same threshold the laser uses, THEN a level-3 ring erases
        # rocks instead of splitting them (spec: "at power level 3, shield
        # impacts destroy asteroids outright"), while 1-2 obey the usual rules:
        assert make_weapon("Shield", power_level=2).destroys_on_hit() is False
        assert make_weapon("Shield", power_level=3).destroys_on_hit() is True

    def test_clearing_a_level_should_drop_the_ring_and_refill_it(self, ship):
        # GIVEN a partly drained, raised ring and the level-advancement sweep,
        # THEN the ring comes down AND the charge is restored. The spec calls
        # this out explicitly for both charged weapons: you start the new level
        # with a full meter, not the scrap you finished on:
        weapon = make_weapon("Shield", power_level=1)
        weapon.on_press(ship, [])
        weapon.update(True)
        assert weapon.charge < WEAPON_CHARGE_MAX
        weapon.reset_active()
        assert weapon.firing is False
        assert weapon.charge == pytest.approx(WEAPON_CHARGE_MAX)


# -------------------------------------------------------------- shrapnel mines

class TestMineWeapon:
    def test_a_press_should_drop_one_mine_21_px_behind_the_ship(self, ship):
        # GIVEN a mine weapon and a ship pointing up, THEN one press hands the
        # state a single mine behind the tail (half the hull plus the mine's own
        # radius, so it cannot spawn inside the ship) kicked backward at 2 px per
        # frame. The rear anchor is the whole weapon: you lay a mine and fly away
        # from it (spec: "launched from the rear of the ship"):
        weapon = make_weapon("Shrapnel mines", power_level=1)
        mine = _press(weapon, ship, [])
        assert isinstance(mine, ShrapnelMine)
        assert mine.power_level == 1
        assert (mine.x, mine.y) == pytest.approx(
            (SHIP_X, SHIP_Y + MINE_RADIUS + PLAYER_SHAPE_HEIGHT / 2))
        assert (mine.vx, mine.vy) == pytest.approx(
            (0.0, MINE_BACK_LAUNCH_SPEED))

    def test_a_moving_ship_should_stamp_its_velocity_on_the_mine(self, ship):
        # GIVEN a ship drifting at (3, -4) and pointing right, THEN the mine
        # inherits the drift PLUS the backward kick along that heading - it is
        # dropped, not fired into a vacuum:
        weapon = make_weapon("Shrapnel mines", power_level=2)
        ship.angle = 0.0
        ship.vx, ship.vy = 3.0, -4.0
        mine = _press(weapon, ship, [])
        assert (mine.vx, mine.vy) == pytest.approx(
            (3.0 - MINE_BACK_LAUNCH_SPEED, -4.0))
        assert (mine.x, mine.y) == pytest.approx(
            (SHIP_X - MINE_RADIUS - PLAYER_SHAPE_HEIGHT / 2, SHIP_Y))
        assert mine.power_level == 2

    @pytest.mark.parametrize("power,cap", [(1, 1), (2, 3), (3, 5), (4, None),
                                           (5, None)])
    def test_the_in_play_cap_should_rise_with_power(self, ship, power, cap):
        # GIVEN each power level, THEN the mines allowed on the field at once
        # are 1 / 3 / 5 / unlimited / unlimited (spec: "mines in play per power
        # level"). Levels 4 and 5 trade the cap for bigger, faster shrapnel
        # rather than more mines:
        weapon = make_weapon("Shrapnel mines", power_level=power)
        assert MINE_LEVEL_SPECS[power - 1][0] == cap
        in_play = []
        attempts = 9 if cap is None else cap + 2
        accepted = sum(1 for _ in range(attempts)
                       if weapon.on_press(ship, in_play))
        assert accepted == (attempts if cap is None else cap)
        assert len(in_play) == accepted

    def test_a_press_at_the_cap_should_not_count_as_a_shot(self, ship):
        # GIVEN a level-1 weapon whose single mine is already on the field, THEN
        # the press returns False and adds nothing. The game state only records a
        # shot (and only plays the fire cue) on a True return, so "blocked" and
        # "spent" stay distinguishable:
        weapon = make_weapon("Shrapnel mines", power_level=1)
        in_play = []
        assert weapon.on_press(ship, in_play) is True
        assert weapon.on_press(ship, in_play) is False
        assert len(in_play) == 1

    def test_a_mine_should_keep_the_power_it_was_dropped_with(self, ship):
        # GIVEN a mine dropped by a level-1 weapon and a weapon then boosted to
        # level 3, THEN the mine already sitting on the field is still a level-1
        # mine. The level decides the shrapnel's size and speed at detonation, so
        # a mid-flight pickup must not re-arm a mine the player is dodging
        # (spec: power level is fixed at launch):
        weapon = make_weapon("Shrapnel mines", power_level=1)
        mine = _press(weapon, ship, [])
        weapon.boost()
        weapon.boost()
        assert weapon.power() == 3
        assert mine.power_level == 1
        # The shrapnel sizes the detonation will read for each mine's own level:
        assert MINE_LEVEL_SPECS[0][1] == 2 and MINE_LEVEL_SPECS[2][1] == 4

    def test_the_mine_label_should_be_brown(self):
        # GIVEN the HUD colour rule, THEN the mine weapon's label is brown,
        # matching the mine body (the HUD names the weapon in its own colour, so
        # a mismatch reads as a bug on the very first frame):
        assert make_weapon("Shrapnel mines").LABEL_COLOR == (139, 69, 19)


# --------------------------------------------------------------- gravity wells

class TestGravityWellWeapon:
    def test_a_press_should_place_one_well_209_px_astern(self, ship):
        # GIVEN a well weapon and a ship pointing up, THEN the well lands 209 px
        # AFT of the ship's centre (half a hull plus the 200 px launch stand-off)
        # and does not inherit the ship's velocity. Aft, not under the hull: a
        # well you could not fly out of would be a self-inflicted loss on every
        # press (constants: "placed 200 px behind the ship", measured from the
        # tail):
        weapon = make_weapon("Gravity wells", power_level=1)
        well = _press(weapon, ship, [])
        assert isinstance(well, GravityWell)
        # The nose points up-screen at 270 degrees, so "astern" is BELOW the
        # ship: a deploy is a lay behind you, not a throw ahead. And a well has
        # no velocity at all - GravityWell has no vx/vy, it is anchored.
        assert well.x == pytest.approx(SHIP_X)
        assert well.y == pytest.approx(SHIP_Y + PLAYER_SHAPE_HEIGHT / 2
                                       + GRAVITY_WELL_LAUNCH_DISTANCE)
        assert not hasattr(well, "vx"), "wells are anchored, not thrown"

    def test_the_heading_should_pick_the_spot_but_never_the_drift(self, ship):
        # GIVEN a ship drifting at (5, 5) and pointing right, THEN the well is
        # dropped along the heading and keeps zero velocity. Unlike a mine, a
        # singularity that wanders would leave the fight it was thrown into:
        weapon = make_weapon("Gravity wells", power_level=1)
        ship.angle = 0.0  # pointing right: the well goes out to the left
        ship.vx, ship.vy = 5.0, 5.0
        well = _press(weapon, ship, [])
        assert (well.x, well.y) == pytest.approx(
            (SHIP_X - PLAYER_SHAPE_HEIGHT / 2 - GRAVITY_WELL_LAUNCH_DISTANCE,
             SHIP_Y))

    @pytest.mark.parametrize("power,cap,field,strength,lifetime", [
        (1, 1, 120, 0.08, 240),
        (2, 2, 150, 0.11, 300),
        (3, 3, 180, 0.15, 360),
        (4, None, 220, 0.20, 420),
        (5, None, 300, 0.30, 600),
    ])
    def test_the_well_table_should_be_the_weapons_whole_persona(
            self, ship, power, cap, field, strength, lifetime):
        # GIVEN each power level, THEN the in-play cap is 1/2/3/unlimited/
        # unlimited while the field grows 120 -> 300 px and the lifetime 240 ->
        # 600 frames. There are no projectiles to inspect, so this table IS the
        # weapon:
        weapon = make_weapon("Gravity wells", power_level=power)
        assert GRAVITY_WELL_LEVEL_SPECS[power - 1][0] == cap
        well = _press(weapon, ship, [])
        assert well.pull_radius == field
        assert well.pull_strength == pytest.approx(strength)
        assert well.frames_remaining == lifetime

    def test_a_press_at_the_cap_should_not_count_as_a_shot(self, ship):
        # GIVEN a level-2 weapon already holding its two wells, THEN the third
        # press is refused with no new well (spec: wells in play per power
        # level), leaving the state to skip the shot record and the SFX:
        weapon = make_weapon("Gravity wells", power_level=2)
        in_play = []
        assert weapon.on_press(ship, in_play) is True
        assert weapon.on_press(ship, in_play) is True
        assert weapon.on_press(ship, in_play) is False
        assert len(in_play) == 2

    def test_a_deployed_well_should_keep_the_radius_it_opened_with(self, ship):
        # GIVEN a level-1 well and a weapon later boosted to 5, THEN the well in
        # play keeps its 120 px field: the same launch-time snapshot the mines
        # use, so a field the player is already orbiting cannot silently grow:
        weapon = make_weapon("Gravity wells", power_level=1)
        well = _press(weapon, ship, [])
        for _ in range(4):
            weapon.boost()
        assert weapon.power() == 5
        assert well.power_level == 1
        assert well.pull_radius == 120

    def test_the_well_label_should_be_magenta(self):
        # GIVEN the fifth weapon's HUD colour, THEN magenta marks it out from the
        # original three (the spec's palette ran out before level 5, where the
        # well itself turns orange):
        assert make_weapon("Gravity wells").LABEL_COLOR == (
            GRAVITY_WELL_LABEL_COLOR)


# ------------------------------------------------------------------ drawing

class TestWeaponDrawContracts:
    def test_the_drop_weapons_should_paint_nothing_themselves(self, ship,
                                                             surface):
        # GIVEN both drop weapons after a press, THEN the weapon object paints
        # zero pixels. Unlike the beam and the ring, a mine and a well are WORLD
        # objects that draw themselves from the state's entity pass, so the
        # weapon's own draw() must stay empty or they get drawn twice:
        for kind in ("Shrapnel mines", "Gravity wells"):
            weapon = make_weapon(kind, power_level=3)
            weapon.on_press(ship, [])
            weapon.draw(surface, ship)
        assert all(surface.get_at((x, y))[:3] == (0, 0, 0)
                   for x in (int(SHIP_X), int(SHIP_X + 30))
                   for y in (int(SHIP_Y), int(SHIP_Y + 30)))

    def test_the_ring_should_be_painted_around_the_craft(self, ship, surface):
        # GIVEN a raised level-1 ring, THEN the pixels at the ring's own radius
        # are red while the ship's centre is untouched: the ring surrounds the
        # craft rather than covering it (the state draws the cyan inner ship
        # separately):
        weapon = make_weapon("Shield", power_level=1)
        weapon.on_press(ship, [])
        weapon.draw(surface, ship)
        # The ring is stroked INWARD from its radius (pygame draws a circle of
        # radius r inside r), so sample a pixel a hair inside it:
        radius = int(weapon.shield_radius)
        assert surface.get_at((int(SHIP_X) + radius - 1,
                               int(SHIP_Y)))[:3] == RED
        assert surface.get_at((int(SHIP_X), int(SHIP_Y)))[:3] != RED

    def test_a_lowered_shield_should_paint_nothing(self, ship, surface):
        # GIVEN a shield that never fired (or was dropped by a level clear), THEN
        # nothing is painted. The state stops ramming on the same `firing` flag,
        # so a painted ring would promise a hitbox that is not there:
        weapon = make_weapon("Shield", power_level=1)
        weapon.draw(surface, ship)
        assert all(surface.get_at((int(SHIP_X) + dx, int(SHIP_Y)))[
            :3] == (0, 0, 0) for dx in (0, 35, 100))
