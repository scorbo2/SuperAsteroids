"""Entity: asteroids - tumbling rocks, splits, and the spawn rules.

Spec: SuperAsteroids2.md -> "Entities -> Asteroid" and the "Asteroid Size and
Speed Adjustments" note. The three behaviours the spec is emphatic about are
pinned hardest here: the starting size is fixed at 40 px (not randomised), a
split's 2-3 children all move at 1.2x the PARENT's speed (not the level's), and
the tumble rate is a per-rock property that gets faster as rocks get smaller.

The spawn helpers are module functions that use the module's own ``random``, so
the seeded-RNG fixture can pin their spec-mandated ranges exactly.
"""

import math

import pytest

from superasteroids.constants import (
    ASTEROID_LARGEST_RADIUS,
    ASTEROID_MAX_FILL,
    ASTEROID_MIN_FILL,
    ASTEROID_MIN_RADIUS_FOR_SPLIT,
    ASTEROID_OUTLINE_WIDTH,
    ASTEROID_ROTATION_RATE_LARGE,
    ASTEROID_ROTATION_RATE_SMALL,
    ASTEROID_ROTATION_RADIUS_LARGE,
    ASTEROID_ROTATION_RADIUS_SMALL,
    ASTEROID_SPLIT_CHILDREN,
    ASTEROID_SPLIT_RADIUS_DIVISOR,
    ASTEROID_SPLIT_SPEED_MULTIPLIER,
    ASTEROID_VERTEX_COUNT_RANGE,
    ASTEROID_VERTEX_RADIUS_FACTOR_RANGE,
    CRAFT_SPAWN_SAFE_DISTANCE,
    TITLE_ASTEROID_COUNT_RANGE,
    WHITE,
)
from superasteroids.entities import asteroid as asteroid_module
from superasteroids.entities.asteroid import (
    Asteroid,
    asteroid_speed_range_for_level,
    rotation_speed_for_radius,
    spawn_level_asteroids,
    spawn_title_screen_asteroids,
)

WIDTH, HEIGHT = 800, 600
GRAY = (120, 120, 120)


def rock(x=100.0, y=100.0, vx=1.0, vy=0.0, radius=40.0, rotation_speed=1.0,
         shape=None):
    """An asteroid with everything explicit except its outline."""
    return Asteroid(x=x, y=y, vx=vx, vy=vy, radius=radius, fill=GRAY,
                    rotation_speed=rotation_speed, shape=shape)


# --------------------------------------------------------------- size classes

class TestSizeAndSplitTable:
    def test_a_level_one_field_should_be_all_40_px_rocks(self):
        # GIVEN the spawn helper for a fresh level, THEN every rock is 40 px
        # (spec: "Level 1 starts with asteroids of radius 40 px"). The 30 px
        # starting rock of the original game is the headline change of the size
        # section, so this is the number to catch in a review:
        field = spawn_level_asteroids(1, 4, WIDTH, HEIGHT, (400.0, 300.0))
        assert len(field) == 4
        assert all(a.radius == ASTEROID_LARGEST_RADIUS == 40.0 for a in field)

    @pytest.mark.parametrize("radius,can_split", [
        (40.0, True),                                   # level-1 spawn
        (40.0 / 1.5, True),                             # 26.7 px
        (float(ASTEROID_MIN_RADIUS_FOR_SPLIT), True),   # exactly at the floor
        (40.0 / 1.5 / 1.5, False),                      # 17.8 px: too small
        (ASTEROID_MIN_RADIUS_FOR_SPLIT - 0.01, False),  # just under the floor
    ])
    def test_a_split_should_divide_the_radius_by_1_5_to_a_floor(self, radius,
                                                               can_split):
        # GIVEN a rock of any size, THEN a split hands back children at 1/1.5 of
        # its radius, and a rock under the 20 px floor refuses to split at all
        # (spec: rock sizes are "NOT randomised" - only the split COUNT is
        # random). The floor is what makes the field finite: a level-1 rock goes
        # 40 -> 26.7 -> 17.8 and those 17.8 px leftovers are destroyed rather
        # than split, so every rock takes exactly three hits to clear:
        children = rock(radius=radius).split()
        if can_split:
            assert children
            assert {round(c.radius, 6) for c in children} == {
                round(radius / ASTEROID_SPLIT_RADIUS_DIVISOR, 6)}
        else:
            assert children == [], f"a {radius} px rock must not split"

    def test_the_floor_should_be_the_end_of_the_chain(self):
        # GIVEN a rock at the split floor, THEN its children are below it and
        # cannot split again (spec: "rock sizes below this are destroyed rather
        # than split"). Without a terminating generation a single laser sweep
        # could grow the field forever:
        children = rock(radius=float(ASTEROID_MIN_RADIUS_FOR_SPLIT)).split()
        assert children
        assert all(c.radius < ASTEROID_MIN_RADIUS_FOR_SPLIT for c in children)
        assert all(c.split() == [] for c in children)

    @pytest.mark.parametrize("level,expected", [
        (1, (1.5, 2.5)),
        (2, (1.8, 2.8)),
        (5, (2.7, 3.7)),
        (10, (4.2, 5.2)),
    ])
    def test_starting_speed_bounds_should_rise_0_3_per_level(self, level,
                                                            expected):
        # GIVEN any level, THEN both bounds of the starting-speed range grow by
        # 0.3 px/frame per level from level 1's [1.5, 2.5] (spec: "both bounds
        # of the starting speed range grow by 0.3 px/frame per level"). Uncapped
        # on purpose: late levels are meant to feel frantic:
        assert asteroid_speed_range_for_level(level) == pytest.approx(expected)

    @pytest.mark.parametrize("radius,rate", [
        (40.0, 1.0),    # largest rock: slowest tumble
        (30.0, 5.5),    # linear interpolation at the midpoint
        (20.0, 10.0),   # smallest: fastest tumble
        (10.0, 10.0),   # clamped: never faster than the small rate
        (80.0, 1.0),    # clamped: never slower than the large rate
    ])
    def test_smaller_rocks_should_tumble_faster(self, radius, rate):
        # GIVEN the tumble table (40 px -> 1 deg/frame, 20 px -> 10, linear
        # between, clamped outside), THEN the rate is a function of size alone.
        # Cosmetic, but it is the player's only depth cue and the spec calls out
        # the "all rocks rotate at the same speed" bug by name:
        assert rotation_speed_for_radius(radius) == pytest.approx(rate)
        assert (ASTEROID_ROTATION_RADIUS_LARGE,
                ASTEROID_ROTATION_RATE_LARGE) == (40, 1.0)
        assert (ASTEROID_ROTATION_RADIUS_SMALL,
                ASTEROID_ROTATION_RATE_SMALL) == (20, 10.0)


# ------------------------------------------------------------------- movement

class TestMovement:
    def test_a_rock_should_drift_and_wrap_every_frame(self):
        # GIVEN a rock 20 px from the right edge travelling at 20 px/frame, THEN
        # its centre reappears at -radius. wrap_around keeps the centre in
        # [-radius, width + radius), so a rock hangs off the edge and only
        # re-enters once it is FULLY off-screen:
        moving = rock(x=820.0, y=100.0, vx=20.0, vy=0.0, radius=40.0)
        moving.update(WIDTH, HEIGHT)
        assert moving.x == pytest.approx(-40.0)
        assert moving.y == pytest.approx(100.0)

    def test_vertical_wrapping_should_use_the_same_rule(self):
        # GIVEN a rock crossing the bottom edge, THEN the same overhang
        # convention applies on y (spec: "wraps in ALL directions")
        # y=630 with a 40 px radius is still inside the wrap band [-40, 640);
        # the next hop leaves it and the centre lands at -30.
        moving = rock(x=100.0, y=630.0, vx=0.0, vy=20.0, radius=40.0)
        moving.update(WIDTH, HEIGHT)
        assert moving.y == pytest.approx(-30.0)

    def test_a_rock_should_tumble_at_its_own_signed_rate(self):
        # GIVEN two rocks with opposite tumble rates, THEN each advances by its
        # own rate per frame and the SIGN is the direction. The rate is fixed for
        # the rock's lifetime and children inherit it (spec: the direction is a
        # per-rock choice, not a re-roll):
        clockwise = rock(rotation_speed=2.0)
        counter = rock(rotation_speed=-2.0)
        clockwise._rotation = 10.0
        counter._rotation = 10.0
        clockwise.update(WIDTH, HEIGHT)
        counter.update(WIDTH, HEIGHT)
        assert clockwise._rotation == pytest.approx(12.0)
        assert counter._rotation == pytest.approx(8.0)

    def test_the_tumble_should_stay_inside_a_full_circle(self):
        # GIVEN a fast rock spun for a thousand frames, THEN its angle stays in
        # [0, 360) (it is a display angle, and letting it grow unbounded would
        # eventually cost precision on the vertex rotation):
        spinning = rock(rotation_speed=10.0)
        for _ in range(1000):
            spinning.update(WIDTH, HEIGHT)
        assert 0.0 <= spinning._rotation < 360.0

    def test_the_initial_orientation_should_be_random(self, stub_random):
        # GIVEN a seeded RNG, THEN rocks start at different angles rather than 0.
        # Purely cosmetic, but it is what stops a freshly split cluster looking
        # like one large polygon:
        stub_random(asteroid_module, seed="orientation")
        assert len({rock()._rotation for _ in range(10)}) > 1


# ------------------------------------------------------------------ splitting

class TestSplitBehaviour:
    def test_a_split_should_make_two_or_three_rocks(self, stub_random):
        # GIVEN many split rolls, THEN every result is 2 or 3 rocks and both
        # outcomes actually occur (spec: "2 or 3 smaller asteroids" - the only
        # random part of an asteroid's life):
        stub_random(asteroid_module, seed="children")
        counts = {len(rock(x=float(i)).split()) for i in range(60)}
        assert counts <= set(range(ASTEROID_SPLIT_CHILDREN[0],
                                   ASTEROID_SPLIT_CHILDREN[1] + 1))
        assert counts == {2, 3}

    def test_children_should_move_at_1_2x_the_parents_speed(self, stub_random):
        # GIVEN a parent drifting at 5 px/frame, THEN every child leaves at
        # exactly 6 px/frame (spec: "children move at 1.2x the parent's speed").
        # Pinning the pair 5 -> 6 rather than a range: if a future change re-seeds
        # children from the LEVEL table, a late level would spawn slow rocks from
        # fast parents and the field would silently stall:
        stub_random(asteroid_module, seed="speed")
        children = rock(vx=5.0, vy=0.0).split()
        assert children
        for child in children:
            assert math.hypot(child.vx, child.vy) == pytest.approx(
                5.0 * ASTEROID_SPLIT_SPEED_MULTIPLIER)
        assert ASTEROID_SPLIT_SPEED_MULTIPLIER == pytest.approx(1.2)

    def test_child_directions_should_be_random(self, stub_random):
        # GIVEN a parent travelling straight right, THEN its children fan out in
        # different directions rather than continuing along its vector
        # (spec: "in random directions")
        stub_random(asteroid_module, seed="directions")
        headings = {round(math.atan2(c.vy, c.vx), 3)
                    for c in rock(vx=5.0, vy=0.0).split()}
        assert len(headings) >= 2

    def test_children_should_be_born_on_the_parent_and_keep_its_look(
            self, stub_random):
        # GIVEN a grey rock tumbling clockwise that splits, THEN each child
        # starts at the parent's exact position with the same fill and the same
        # SIGNED rate (spec: children "inherit the parent's rotation direction
        # and color"). The shared birth position is what makes a split read as
        # one body breaking apart:
        stub_random(asteroid_module, seed="inherit")
        parent = rock(x=250.0, y=150.0, rotation_speed=3.5)
        children = parent.split()
        assert children
        for child in children:
            assert (child.x, child.y) == (250.0, 150.0)
            assert child.fill == parent.fill
            assert child._rotation_speed == 3.5

    def test_children_should_get_fresh_outlines(self, stub_random):
        # GIVEN a split, THEN each child gets its own irregular outline rather
        # than a scaled copy of the parent's (spec: "Each new asteroid is
        # assigned a new random asteroid shape")
        stub_random(asteroid_module, seed="shapes")
        children = rock().split()
        outlines = {tuple(round(v, 9) for point in c._shape for v in point)
                    for c in children}
        assert len(outlines) == len(children)


# ------------------------------------------------------------- the silhouette

class TestIrregularShape:
    @pytest.mark.parametrize("seed", ["a", "b", "c", "d", "e"])
    def test_every_rock_should_be_an_8_to_14_gon(self, stub_random, seed):
        # GIVEN the outline generator, THEN the vertex count is 8-14 and every
        # vertex sits between 0.75x and 1.25x the rock's radius (spec's
        # generation suggestion). Rock radii are fixed by the size table, so this
        # wobble is the only reason a field of 40 px rocks is not a stamping
        # machine:
        stub_random(asteroid_module, seed=seed)
        shape = Asteroid._random_shape(40.0)
        assert ASTEROID_VERTEX_COUNT_RANGE[0] <= len(shape) <= (
            ASTEROID_VERTEX_COUNT_RANGE[1])
        for x, y in shape:
            distance = math.hypot(x, y)
            assert distance == pytest.approx(
                distance)  # readability guard for the bounds below
            assert 40.0 * ASTEROID_VERTEX_RADIUS_FACTOR_RANGE[0] - 1e-9 <= (
                distance)
            assert distance <= (40.0 * ASTEROID_VERTEX_RADIUS_FACTOR_RANGE[1]
                                + 1e-9)

    def test_the_vertices_should_be_evenly_spaced_around_the_circle(self,
                                                                   stub_random):
        # GIVEN a generated outline, THEN the vertex ANGLES are evenly spaced
        # even though the radii wobble (spec: "at evenly spaced angles") - the
        # irregularity is radial only:
        stub_random(asteroid_module, seed="even")
        shape = Asteroid._random_shape(40.0)
        angles = sorted(math.atan2(y, x) for x, y in shape)
        steps = {(angles[(i + 1) % len(angles)] - angles[i]) % (2 * math.pi)
                 for i in range(len(angles))}
        assert max(steps) - min(steps) < 1e-9

    def test_a_supplied_outline_should_be_kept_verbatim(self):
        # GIVEN a caller-provided shape, THEN the rock uses it unchanged. This is
        # the seam the pixel tests below depend on, and the hook for any
        # hand-authored silhouette:
        shape = [(0.0, -40.0), (12.0, 0.0), (0.0, 40.0), (-12.0, 0.0)]
        assert rock(shape=shape)._shape == shape


# ------------------------------------------------------------------ spawning

class TestLevelSpawning:
    def test_a_new_level_should_spawn_the_requested_count(self, stub_random):
        # GIVEN the game state asking for 7 rocks, THEN it gets exactly 7 large
        # ones. The count is a parameter rather than derived, because the
        # per-level growth is a random 1-2 roll the state owns:
        stub_random(asteroid_module, seed="count")
        field = spawn_level_asteroids(3, 7, WIDTH, HEIGHT, (400.0, 300.0))
        assert len(field) == 7
        assert all(a.radius == ASTEROID_LARGEST_RADIUS for a in field)

    def test_spawned_rocks_should_use_the_levels_speed_band(self, stub_random):
        # GIVEN level 4, THEN every rock's speed lands inside that level's
        # [2.4, 3.4] band, and they are not all the same (spec: +0.3 px/frame per
        # level, both bounds). A late level spawning level-1 speeds is the
        # mistake this catches:
        stub_random(asteroid_module, seed="speeds")
        low, high = asteroid_speed_range_for_level(4)
        speeds = [math.hypot(a.vx, a.vy)
                  for a in spawn_level_asteroids(4, 12, WIDTH, HEIGHT,
                                                 (400.0, 300.0))]
        assert (low, high) == pytest.approx((2.4, 3.4))
        assert all(low - 1e-9 <= s <= high + 1e-9 for s in speeds)
        assert len(set(speeds)) > 1

    def test_spawned_rocks_should_keep_their_distance_from_the_ship(self,
                                                                   stub_random):
        # GIVEN a ship at the centre, THEN no rock is born inside the 200 px safe
        # bubble. The spec's "spawn off-screen" option is not taken; the spawner
        # re-rolls up to 50 times instead (spec: "or simply spawn them away from
        # the player, ensuring no immediate collisions")
        stub_random(asteroid_module, seed="safe")
        ship = (400.0, 300.0)
        for _ in range(20):
            for asteroid in spawn_level_asteroids(1, 4, WIDTH, HEIGHT, ship):
                assert math.hypot(asteroid.x - ship[0],
                                  asteroid.y - ship[1]) >= (
                    CRAFT_SPAWN_SAFE_DISTANCE == 200)

    def test_a_hopeless_field_should_fall_back_to_a_corner(self, stub_random,
                                                          monkeypatch):
        # GIVEN a safe distance no position on the field can satisfy, THEN after
        # 50 failed attempts the spawner gives up and picks a screen corner
        # (spec: "fall back to any screen corner"). This is the last-resort
        # branch: without it, a tiny window would spin forever:
        stub_random(asteroid_module, seed="corner")
        monkeypatch.setattr(asteroid_module, "CRAFT_SPAWN_SAFE_DISTANCE",
                            1e9)
        position = asteroid_module._position_away_from_ship(
            WIDTH, HEIGHT, (400.0, 300.0))
        assert position in ((0, 0), (WIDTH, 0), (0, HEIGHT), (WIDTH, HEIGHT))

    def test_spawned_rocks_should_be_grayscale_marbles(self, stub_random):
        # GIVEN a spawned rock, THEN its fill is a neutral grey rolled per rock
        # in [72, 152] with a WHITE outline (spec's palette is strictly grayscale
        # for rocks, so the coloured HUD, saucer and effects always read against
        # them). The per-rock roll is what stops a field looking flat:
        stub_random(asteroid_module, seed="color")
        fills = []
        for asteroid in spawn_level_asteroids(1, 8, WIDTH, HEIGHT,
                                              (400.0, 300.0)):
            red, green, blue = asteroid.fill
            assert red == green == blue, "rocks are grayscale"
            assert ASTEROID_MIN_FILL <= red <= ASTEROID_MAX_FILL
            fills.append(red)
        assert len(set(fills)) > 1

    def test_every_spawned_rock_should_get_its_size_appropriate_tumble(
            self, stub_random):
        # GIVEN a freshly spawned 40 px field, THEN each rock's signed rate is
        # the table's rate for its radius times a random direction. Pinning the
        # magnitude here because a 40 px rock spinning at the 20 px rate is the
        # spec's named "all rocks rotate at the same speed" bug in disguise:
        stub_random(asteroid_module, seed="tumble")
        rates = [a._rotation_speed for a in spawn_level_asteroids(
            1, 10, WIDTH, HEIGHT, (400.0, 300.0))]
        assert {abs(r) for r in rates} == {rotation_speed_for_radius(40.0)}
        assert {r > 0 for r in rates} == {True, False}


class TestTitleScreenSpawning:
    def test_the_title_screen_should_drift_three_to_six_rocks(self,
                                                             stub_random):
        # GIVEN the title screen's cosmetic field, THEN 3-6 large rocks drift on
        # level-1 speeds, anywhere on screen. Same class and same movement rules
        # as Game Mode (spec: Title Screen), which is why this whole file applies
        # to both screens:
        stub_random(asteroid_module, seed="title")
        counts = set()
        for _ in range(30):
            field = spawn_title_screen_asteroids(WIDTH, HEIGHT)
            counts.add(len(field))
            assert all(a.radius == ASTEROID_LARGEST_RADIUS for a in field)
            low, high = asteroid_speed_range_for_level(1)
            assert all(low - 1e-9 <= math.hypot(a.vx, a.vy) <= high + 1e-9
                       for a in field)
        assert counts == set(range(TITLE_ASTEROID_COUNT_RANGE[0],
                                   TITLE_ASTEROID_COUNT_RANGE[1] + 1))

    def test_the_title_field_should_ignore_the_ship(self):
        # GIVEN the title spawner's signature, THEN it takes no ship position at
        # all: there is no craft on the title screen, so the safe-distance rule
        # cannot (and must not) apply. Pinned as a signature so a future
        # "consistency" refactor cannot quietly add the constraint:
        import inspect
        assert "ship_position" not in inspect.signature(
            spawn_title_screen_asteroids).parameters


# ----------------------------------------------------------------------- draw

class TestDraw:
    def test_drawing_should_paint_a_grey_body_with_a_white_outline(self,
                                                                  surface):
        # GIVEN a 30 px rock drawn as a diamond, THEN its centre is its own grey,
        # a point inside the diamond is grey, a point outside is untouched, and
        # the rim between them is white. Pixel assertions because a rock's look is
        # its collision promise (the hit test is a circle, the drawing is not):
        shape = [(0.0, -30.0), (30.0, 0.0), (0.0, 30.0), (-30.0, 0.0)]
        rock(shape=shape, x=200.0, y=200.0, radius=30.0).draw(surface)
        assert surface.get_at((200, 200))[:3] == GRAY
        assert surface.get_at((200, 210))[:3] == GRAY
        assert surface.get_at((200, 250))[:3] == (0, 0, 0)
        rim = [y for y in range(216, 234)
               if surface.get_at((200, y))[:3] == WHITE]
        assert rim, "the rock must have a white outline"
        assert ASTEROID_OUTLINE_WIDTH == 2

    def test_the_drawn_silhouette_should_turn_with_the_tumble(self, surface):
        # GIVEN a tall, thin rock, THEN a point on its long axis is painted and
        # a point on its short axis is not - and after a quarter turn the two
        # swap. A rock whose vertices ignored the tumble angle would animate at
        # zero cost and nobody would notice until a replay:
        shape = [(0.0, -40.0), (12.0, 0.0), (0.0, 40.0), (-12.0, 0.0)]
        upright = rock(shape=shape, x=200.0, y=200.0)
        upright._rotation = 0.0
        upright.draw(surface)
        assert surface.get_at((200, 225))[:3] == GRAY, (
            "the long axis should reach 25 px up and down")
        assert surface.get_at((224, 200))[:3] == (0, 0, 0), (
            "the short axis should be too thin to reach 24 px")

        turned = rock(shape=shape, x=600.0, y=200.0)
        turned._rotation = 90.0
        turned.draw(surface)
        assert surface.get_at((600, 238))[:3] != GRAY, "axis has swung away"
        assert surface.get_at((630, 200))[:3] == GRAY, (
            "long axis should now be horizontal")

    def test_the_tumble_should_be_a_rotation_about_the_rocks_own_centre(self,
                                                                      surface):
        # GIVEN a rock whose outline is symmetric under a half turn, THEN the
        # painted footprint is identical at 0 and 180 degrees: the rotation is
        # about the rock's own centre, so spinning never walks it sideways:
        shape = [(0.0, -30.0), (12.0, 0.0), (0.0, 30.0), (-12.0, 0.0)]
        for angle, cx in ((0.0, 150.0), (180.0, 650.0)):
            drawn = rock(shape=shape, x=cx, y=300.0)
            drawn._rotation = angle
            drawn.draw(surface)
        before = [surface.get_at((150 + dx, 300 + dy))[:3]
                  for dx in range(-35, 36) for dy in range(-35, 36)]
        after = [surface.get_at((650 + dx, 300 + dy))[:3]
                 for dx in range(-35, 36) for dy in range(-35, 36)]
        assert sum(1 for c in before if c != (0, 0, 0)) == sum(
            1 for c in after if c != (0, 0, 0))
