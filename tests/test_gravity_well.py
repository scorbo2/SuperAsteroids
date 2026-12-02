"""Entity: gravity wells.

Spec: SuperAsteroids2.md -> "Weapons -> Gravity Wells" (the fifth weapon, which
the spec file itself only carries as a changelog line - the constants module
constants/gravity_wells.py is the detailed source, and the game state applies
the resulting vectors in states/game.py).

The object is deliberately inert: a well is a fixed singularity with a lifetime
that only reports vectors. Applying them, killing the player on the core, and
collapsing the well are the game state's job and are tested in
test_game_state_gravity_wells.py.
"""

import math

import pytest

from superasteroids.constants import (
    BLACK,
    GRAVITY_WELL_COLLAPSE_KICK,
    GRAVITY_WELL_CRAFT_PULL_FACTOR,
    GRAVITY_WELL_INFALL_INTERVAL,
    GRAVITY_WELL_LEVEL_SPECS,
    GRAVITY_WELL_MIN_CRAFT_PULL,
    GRAVITY_WELL_SPIN_DEGREES_PER_FRAME,
    GRAVITY_WELL_STRENGTH_MIN,
    WHITE,
)
from superasteroids.entities.gravity_well import GravityWell

WIDTH, HEIGHT = 800, 600


@pytest.fixture
def well():
    """A level-1 well anchored at the centre of a 800 x 600 field."""
    return GravityWell(x=400.0, y=300.0, power_level=1)


class TestGeometryAndLifetime:
    def test_a_level_one_well_should_be_120_px_of_pull_around_a_14_px_core(
            self, well):
        # GIVEN a freshly deployed level-1 well, THEN the invisible field is 120
        # px, the lethal core is 14 px, the pull strength is 0.08 px/frame^2 and
        # it lives for 240 frames (4 s). The two radii are the whole weapon: the
        # field only bends paths, only the core kills (spec):
        assert well.power_level == 1
        assert well.pull_radius == 120
        assert well.core_radius == 14
        assert well.pull_strength == pytest.approx(0.08)
        assert well.frames_remaining == 240

    def test_the_well_should_be_fixed_in_place(self, well):
        # GIVEN a well deployed from a moving ship, THEN the well itself has no
        # velocity at all and never moves: the singularity is painted onto the
        # world (spec: "placed at a fixed distance"). A drifting well would drag
        # the whole rock field across the screen:
        assert (well.x, well.y) == (400.0, 300.0)
        for _ in range(50):
            well.update(WIDTH, HEIGHT)
        assert (well.x, well.y) == (400.0, 300.0)

    def test_the_lifetime_should_tick_down_once_per_frame(self, well):
        # GIVEN a well alive for 100 frames, THEN it spent exactly 100 of its
        # 240 frames and is not yet expired (the state owns the collapse):
        for _ in range(100):
            well.update(WIDTH, HEIGHT)
        assert well.frames_remaining == 140
        assert well.expired is False

    def test_a_well_should_report_expired_only_after_its_whole_life(self, well):
        # GIVEN the full lifetime, THEN the well is expired at exactly zero
        # frames remaining and stays expired beyond it (the state's sweep uses
        # `expired`, so a well must never go out early):
        for _ in range(well.frames_remaining - 1):
            well.update(WIDTH, HEIGHT)
        assert well.expired is False
        well.update(WIDTH, HEIGHT)
        assert well.expired is True
        well.update(WIDTH, HEIGHT)
        assert well.expired is True

    def test_the_vortex_should_turn_a_fixed_amount_per_frame(self, well):
        # GIVEN a stationary well, THEN its decorative spin advances every frame
        # (the only thing a well actually does on its own):
        first = well._spin
        well.update(WIDTH, HEIGHT)
        assert well._spin == pytest.approx(
            (first + GRAVITY_WELL_SPIN_DEGREES_PER_FRAME) % 360.0)

    def test_the_infall_puff_should_be_an_edge_on_an_eight_frame_cycle(
            self, well):
        # GIVEN the well's age counter, THEN it reports `infall_due` once every
        # 8 frames and never in between. Like a mine's pulse, the entity only
        # says WHEN; the state decides whether a puff happens (spec: the
        # cosmetic infall stream):
        due = []
        for frame in range(GRAVITY_WELL_INFALL_INTERVAL * 3):
            if well.infall_due:
                due.append(frame)
            well.update(WIDTH, HEIGHT)
        assert due == [0, 8, 16]


class TestLevelTable:
    @pytest.mark.parametrize("power,cap,field,strength,core,lifetime,color", [
        (1, 1, 120, 0.08, 14, 240, (255, 0, 255)),
        (2, 2, 150, 0.11, 16, 300, (255, 0, 255)),
        (3, 3, 180, 0.15, 18, 360, (255, 255, 255)),
        (4, None, 220, 0.20, 20, 420, (0, 255, 255)),
        (5, None, 300, 0.30, 24, 600, (255, 165, 0)),
    ])
    def test_every_level_should_have_its_own_field_and_appetite(
            self, power, cap, field, strength, core, lifetime, color):
        # GIVEN the five levels, THEN the field grows 120 -> 300 px, the pull
        # 0.08 -> 0.30, the lethal core 14 -> 24 px, and the lifetime 240 -> 600
        # frames; the cap (1/2/3/None/None) lives in the table but is enforced by
        # the WEAPON, not the well. Colour shifts magenta -> white -> cyan ->
        # orange. The spec text only sketched levels 1-3 (cap 3 at level 3):
        assert GRAVITY_WELL_LEVEL_SPECS[power - 1] == (
            cap, field, strength, core, lifetime, color)
        well = GravityWell(x=0.0, y=0.0, power_level=power)
        assert well.pull_radius == field
        assert well.pull_strength == pytest.approx(strength)
        assert well.core_radius == core
        assert well.frames_remaining == lifetime
        assert well.color == color

    def test_a_level_beyond_the_table_should_clamp_instead_of_crashing(self):
        # GIVEN a stray power level of 99, THEN the well builds itself as level 5
        # (MAX_WEAPON_POWER clamps, mirroring the mine's constructor). Without it
        # a stray pickup would IndexError mid-frame:
        well = GravityWell(x=0.0, y=0.0, power_level=99)
        assert well.power_level == 5
        assert well.pull_radius == 300

    def test_a_strong_pull_floor_should_protect_the_player_and_mines(self):
        # GIVEN the table's weakest strength, THEN no well is ever built below
        # GRAVITY_WELL_STRENGTH_MIN. The floor is not a buff: the craft and
        # mines apply friction and snap sub-stall speeds to zero, so a weaker
        # pull would be literally invisible rather than merely gentle:
        assert GRAVITY_WELL_LEVEL_SPECS[0][2] >= GRAVITY_WELL_STRENGTH_MIN
        weak = GravityWell(x=0.0, y=0.0, power_level=1)
        assert weak.pull_strength >= GRAVITY_WELL_STRENGTH_MIN


class TestPullVectors:
    def test_the_pull_should_point_at_the_core_at_the_tables_strength(self,
                                                                     well):
        # GIVEN a rock 60 px to the left of the core, THEN the vector the state
        # adds to it is the full pull strength aimed right, toward the core
        # (spec: objects "gain velocity toward the well"):
        dvx, dvy = well.pull_toward(340.0, 300.0, WIDTH, HEIGHT)
        assert (dvx, dvy) == pytest.approx((0.08, 0.0))

    def test_the_pull_should_be_uniform_with_distance(self, well):
        # GIVEN a rock at the field edge and one next to the core, THEN both get
        # the SAME delta per frame (only the direction differs). Pinning this
        # because gravity that fell off with distance would be the realistic
        # choice and this weapon deliberately is not (spec: constant "gain
        # velocity toward the well"):
        near = well.pull_toward(390.0, 300.0, WIDTH, HEIGHT)
        far = well.pull_toward(280.0, 300.0, WIDTH, HEIGHT)
        assert math.hypot(*near) == pytest.approx(math.hypot(*far))
        assert far[0] == pytest.approx(0.08)

    def test_the_pull_should_only_be_gated_by_the_states_radius_check(self,
                                                                     well):
        # GIVEN an object well outside the 120 px field, THEN the vector maths
        # still answers (the ENTITY does not gate on radius - `within_pull_radius`
        # is a separate question the state asks first). Two objects that cannot
        # be asked separately would let the state forget the gate:
        dvx, dvy = well.pull_toward(500.0, 300.0, WIDTH, HEIGHT)
        assert (dvx, dvy) == pytest.approx((-0.08, 0.0))

    def test_the_pull_should_reach_through_the_screen_wrap(self, well):
        # GIVEN a well 10 px inside the left edge and a rock 10 px inside the
        # right, THEN the pull points LEFT, through the seam (the same torus
        # maths as every other collision in the game). Without it a well in a
        # corner would suck rocks the wrong way across the screen:
        well.x, well.y = 10.0, 300.0
        # The core at x=10 is 20 px to the RIGHT of the object at x=790 once
        # the seam is taken into account, so the pull points +x.
        dvx, dvy = well.pull_toward(WIDTH - 10.0, 300.0, WIDTH, HEIGHT)
        assert (dvx, dvy) == pytest.approx((0.08, 0.0))

    def test_an_object_sitting_on_the_core_should_get_no_vector(self, well):
        # GIVEN a coincident object, THEN the pull is zero: there is no
        # direction to fall in, and the core's contact test is what resolves it
        # (defensive: a normalised zero vector would be a NaN):
        assert well.pull_toward(400.0, 300.0, WIDTH, HEIGHT) == (0.0, 0.0)

    def test_the_player_should_feel_half_the_pull_but_never_none_of_it(
            self, well):
        # GIVEN a level-1 well, THEN the craft gets the field's strength scaled
        # by GRAVITY_WELL_CRAFT_PULL_FACTOR - unless that lands under
        # GRAVITY_WELL_MIN_CRAFT_PULL, in which case the floor kicks in. Level 1
        # is exactly the case the floor exists for: 0.08 * 0.5 = 0.04 would be
        # below the craft's stall threshold and read as "wells do nothing to me"
        # (spec: the player is pulled, but should be able to fight out):
        craft = well.craft_pull_toward(340.0, 300.0, WIDTH, HEIGHT)
        assert math.hypot(*craft) == pytest.approx(GRAVITY_WELL_MIN_CRAFT_PULL)
        assert 0.08 * GRAVITY_WELL_CRAFT_PULL_FACTOR < (
            GRAVITY_WELL_MIN_CRAFT_PULL)

    def test_a_strong_well_should_not_need_the_floor(self):
        # GIVEN a level-5 well, THEN the half-scale pull (0.15) is comfortably
        # over the floor, so the player feels the raw scaled value:
        well = GravityWell(x=400.0, y=300.0, power_level=5)
        craft = well.craft_pull_toward(340.0, 300.0, WIDTH, HEIGHT)
        assert math.hypot(*craft) == pytest.approx(
            0.30 * GRAVITY_WELL_CRAFT_PULL_FACTOR)

    def test_a_wells_strength_should_be_fixed_for_its_whole_life(self, well):
        # GIVEN a well left running for 200 frames, THEN its pull strength and
        # field radius NEVER change - the level is decided at deployment. Pinning
        # this because the spec sketch talks about wells "getting stronger", but
        # the shipped model buys its danger from a bigger radius and a shorter
        # lifetime at higher levels, not from a ramp:
        strength, field = well.pull_strength, well.pull_radius
        for _ in range(200):
            well.update(WIDTH, HEIGHT)
        assert well.pull_strength == pytest.approx(strength)
        assert well.pull_radius == field


class TestRadiusTests:
    def test_the_core_should_be_the_lethal_part(self, well):
        # GIVEN a 14 px core, THEN a 20 px craft is "touching" at 34 px
        # centre-to-centre and not a hair beyond - that test is the game-over
        # trigger. The surrounding 120 px field never touches anything:
        assert well.touching(434.0, 300.0, 20.0, WIDTH, HEIGHT) is True
        assert well.touching(434.1, 300.0, 20.0, WIDTH, HEIGHT) is False

    def test_the_field_edge_should_be_measured_to_the_objects_centre(self,
                                                                    well):
        # GIVEN the 120 px field, THEN an object counts as inside at 120 px plus
        # its own radius. Pinning the "+ radius" because it means a big rock
        # starts falling in before its centre crosses the drawn ring:
        assert well.within_pull_radius(520.0 + 20.0, 300.0, 20.0, WIDTH,
                                      HEIGHT) is True
        assert well.within_pull_radius(520.0 + 20.1, 300.0, 20.0, WIDTH,
                                      HEIGHT) is False

    def test_both_radius_tests_should_be_wrap_aware(self, well):
        # GIVEN a well 5 px inside the left edge, THEN an object near the right
        # edge reads as inside the field (and inside the core) through the seam:
        well.x, well.y = 5.0, 300.0
        assert well.within_pull_radius(WIDTH - 100.0, 300.0, 1.0, WIDTH,
                                      HEIGHT) is True
        assert well.touching(WIDTH - 10.0, 300.0, 1.0, WIDTH, HEIGHT) is True

    def test_the_field_should_be_the_pull_gate_and_the_core_the_kill_gate(
            self, well):
        # GIVEN a point halfway between the core and the field edge, THEN it is
        # inside the field but NOT touching the core. Pinned because these two
        # questions must never be collapsed into one radius: everything in the
        # field falls, only what reaches the core dies:
        assert well.within_pull_radius(460.0, 300.0, 0.0, WIDTH,
                                      HEIGHT) is True
        assert well.touching(460.0, 300.0, 0.0, WIDTH, HEIGHT) is False


class TestCollapseKick:
    def test_the_collapse_kick_should_point_straight_outward(self, well):
        # GIVEN a rock 100 px to the left of the core when the well dies, THEN
        # the eviction kick pushes it further LEFT (spec: everything inside is
        # "flung outward"):
        dvx, dvy = well.push_away(300.0, 300.0, WIDTH, HEIGHT)
        assert dvx < 0.0 and dvy == pytest.approx(0.0)

    def test_the_kick_should_fade_to_nothing_at_the_field_edge(self, well):
        # GIVEN the same well, THEN the kick is strongest at the core and
        # reaches zero exactly at the 120 px field edge, so an object that
        # already escaped the field is not slapped on its way out (spec:
        # proportional falloff):
        at_core = well.push_away(401.0, 300.0, WIDTH, HEIGHT)
        halfway = well.push_away(460.0, 300.0, WIDTH, HEIGHT)
        at_edge = well.push_away(520.0, 300.0, WIDTH, HEIGHT)
        assert math.hypot(*at_core) == pytest.approx(GRAVITY_WELL_COLLAPSE_KICK,
                                                    abs=0.05)
        assert math.hypot(*halfway) == pytest.approx(
            GRAVITY_WELL_COLLAPSE_KICK / 2, abs=0.05)
        assert math.hypot(*at_edge) == pytest.approx(0.0, abs=1e-9)

    def test_the_kick_should_be_wrap_aware_too(self, well):
        # GIVEN a well and an object on opposite edges, THEN the eviction kick
        # sends it out through the nearest seam rather than across the map:
        well.x, well.y = 5.0, 300.0
        # The object at x=750 is 55 px from the core through the seam, so "away
        # from the core" means toward -x, out through the left edge.
        dvx, _ = well.push_away(WIDTH - 50.0, 300.0, WIDTH, HEIGHT)
        assert dvx < 0.0

    def test_a_coincident_object_should_get_no_kick(self, well):
        # GIVEN an object exactly on the core, THEN no direction exists and the
        # kick is zero rather than NaN (the state deletes or kills such objects
        # anyway):
        assert well.push_away(400.0, 300.0, WIDTH, HEIGHT) == (0.0, 0.0)


class TestDraw:
    def test_drawing_should_paint_the_field_ring_and_a_black_core(self, well,
                                                                 surface):
        # GIVEN a well at (200, 200), THEN the visible parts are the magenta
        # field ring at its own radius and a black "event horizon" at the core -
        # everything else is invisible, which is the point of the weapon. The
        # core is drawn black on a black background deliberately: the ring is the
        # tell, the core is the trap:
        well.x, well.y = 200.0, 200.0
        well.draw(surface)
        # The field is deliberately TRANSLUCENT (constants note it: the ring is
        # information, not a wall), so over the black background the interior
        # composites to the alpha value itself - 20 of magenta. Pinning the
        # faintness: a future "make the field solid" change would fog the whole
        # screen at level 5.
        assert surface.get_at((200 + well.pull_radius - 5, 200))[:3] == (
            20, 0, 20)
        assert surface.get_at((200, 200))[:3] == BLACK  # the hole itself
        assert surface.get_at((200 + well.core_radius, 200))[:3] == (
            WHITE)  # white outline on the core
        assert surface.get_at((200 + well.pull_radius + 30, 200))[:3] == (
            0, 0, 0), "the field ring is the outermost thing drawn"

    def test_an_expired_well_should_still_draw(self, well, surface):
        # GIVEN a well with no lifetime left, THEN it still paints: the state
        # removes it in the same frame it expires, so the entity must not decide
        # to vanish early (that would leave a one-frame flicker of a still-lethal
        # core):
        well.x, well.y = 200.0, 200.0
        well.frames_remaining = 0
        well.draw(surface)
        assert surface.get_at((200 + well.pull_radius - 5, 200))[:3] == (
            20, 0, 20)
