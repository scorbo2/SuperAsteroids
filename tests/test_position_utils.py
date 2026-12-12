"""``superasteroids.position_utils`` - the one place the wrap math lives.

Every entity's "does it wrap, does it hit across the seam" behaviour is a
consequence of these five functions, so a wrong sign here would show up as
half the suite going red at once. Pinned directly, with plain literals rather
than the game constants, so a reader can check the arithmetic by eye.
"""

import math

import pytest

from superasteroids.position_utils import (
    shortest_delta,
    torus_distance,
    wrap_around,
    wrap_around_box,
    wrapped_circle_hits_box,
)

WIDTH = 100
HEIGHT = 50


# --------------------------------------------------------------- wrap_around

class TestWrapAround:
    def test_with_point_inside_bounds_should_be_unchanged(self):
        # GIVEN a point comfortably inside the field
        # WHEN it is wrapped, THEN it has not moved an inch:
        assert wrap_around(40.0, 25.0, 0.0, WIDTH, HEIGHT) == (40.0, 25.0)

    @pytest.mark.parametrize("x, expected", [
        (110.0, 10.0),    # off the right edge: re-enters from the left
        (-10.0, 90.0),    # off the left edge: re-enters from the right
        (210.0, 10.0),    # a full screen further on (a resize, a teleport)
        (-110.0, 90.0),
    ])
    def test_with_point_outside_bounds_should_re_enter_on_the_opposite_side(
            self, x, expected):
        # WHEN a point well outside the field is wrapped, THEN it lands back
        # inside it on the far side - modulo math, so several screens' worth
        # of overshoot is still handled in one call:
        wrapped_x, _y = wrap_around(x, 25.0, 0.0, WIDTH, HEIGHT)
        assert wrapped_x == pytest.approx(expected)

    @pytest.mark.parametrize("x, expected", [
        # A radius-10 object on a 100 wide field lives in [-10, 110): it may
        # hang half off an edge (that is how a wrap LOOKS), and only the frame
        # it is FULLY off-screen does it re-enter on the far side.
        (109.9, 109.9),
        (110.0, -10.0),
        (-10.0, -10.0),
        (-10.1, 109.9),
    ])
    def test_with_radius_should_let_the_bounding_circle_hang_off_an_edge(
            self, x, expected):
        # WHEN a point inside the padded band is wrapped, THEN it stays put;
        # when it steps out of the band, THEN it re-enters at the far margin:
        wrapped_x, _y = wrap_around(x, 25.0, 10.0, WIDTH, HEIGHT)
        assert wrapped_x == pytest.approx(expected)

    def test_repeatedly_should_stay_in_the_wrapped_band(self):
        # GIVEN a fast-moving point integrated frame by frame
        x, y = 0.0, 0.0
        # WHEN it is integrated for 500 frames at 7.5 px/frame, wrapping each
        # time, THEN it never escapes the [-radius, extent+radius) band:
        for _ in range(500):
            x += 7.5
            y -= 4.25
            x, y = wrap_around(x, y, 5.0, WIDTH, HEIGHT)
            assert -5.0 <= x < WIDTH + 5.0
            assert -5.0 <= y < HEIGHT + 5.0


# ------------------------------------------------------------ wrap_around_box


class TestWrapAroundBox:
    """The per-axis variant: the same rule, a different margin per axis.

    This exists because a saucer is a 60x18 disc, which no single margin
    describes. Pinned here (rather than only through the UFO) is the ARITHMETIC
    - the axes staying independent - because that property is easy to collapse
    back into one number by an edit that looks harmless.
    """

    def test_with_point_inside_both_bands_should_be_unchanged(self):
        # GIVEN a point inside the padded band on both axes, THEN it has not
        # moved an inch:
        assert wrap_around_box(40.0, 25.0, 10.0, 4.0, WIDTH, HEIGHT) == (
            40.0, 25.0)

    @pytest.mark.parametrize("y, expected", [
        # A margin-4 object on a 50 tall field lives in [-4, 54): it may hang
        # off an edge, and only the step out of the band re-enters at the far
        # margin (the same half-open band wrap_around leaves):
        (53.9, 53.9),
        (54.0, -4.0),
        (-4.0, -4.0),
        (-4.1, 53.9),
    ])
    def test_with_a_step_past_the_band_should_re_enter_at_the_far_margin(
            self, y, expected):
        # WHEN a point steps out of the padded band, THEN it re-enters at the
        # far margin rather than at the raw edge:
        _x, wrapped_y = wrap_around_box(40.0, y, 10.0, 4.0, WIDTH, HEIGHT)
        assert wrapped_y == pytest.approx(expected)

    def test_with_margins_of_their_own_should_move_each_axis_independently(
            self):
        # GIVEN one point that is comfortably inside a 20 px X band but well
        # outside a 5 px Y band, THEN only the axis whose margin ran out
        # re-enters. This independence is the whole reason the variant exists:
        # the saucer wraps at 29 px horizontally and 8 px vertically:
        wrapped_x, wrapped_y = wrap_around_box(
            112.0, 57.0, 20.0, 5.0, WIDTH, HEIGHT)
        assert wrapped_x == pytest.approx(112.0)
        assert wrapped_y == pytest.approx(-3.0)

    @pytest.mark.parametrize("x, y", [
        (112.0, -7.0),
        (-25.0, 61.0),
        (40.0, 25.0),
        (600.0, -300.0),
    ])
    def test_with_equal_margins_should_agree_with_wrap_around(self, x, y):
        # GIVEN the same margin handed to both variants, THEN they answer
        # identically - one rule spelled two ways, so the per-axis variant
        # cannot quietly grow its own wrapping semantics:
        assert (wrap_around_box(x, y, 10.0, 10.0, WIDTH, HEIGHT)
                == wrap_around(x, y, 10.0, WIDTH, HEIGHT))

    def test_with_a_screenful_of_overshoot_should_fold_in_one_call(self):
        # GIVEN a point a screen and a half outside the field (a resize, a
        # teleport), THEN modulo brings it back inside its padded band in a
        # single call, exactly as the single-radius variant does:
        x, y = wrap_around_box(-400.0, 400.0, 10.0, 5.0, WIDTH, HEIGHT)
        assert -10.0 <= x < WIDTH + 10.0
        assert -5.0 <= y < HEIGHT + 5.0


# -------------------------------------------------------------- torus rules

class TestShortestDelta:
    @pytest.mark.parametrize("delta, expected", [
        (0.0, 0.0),
        (10.0, 10.0),      # short hop right stays positive
        (-10.0, -10.0),    # short hop left stays negative
        (90.0, -10.0),     # 90 right on a 100 band is 10 left through the seam
        (-90.0, 10.0),
    ])
    def test_should_fold_to_the_signed_shortest_path(self, delta, expected):
        assert shortest_delta(delta, WIDTH) == pytest.approx(expected)

    def test_result_should_never_be_further_than_half_an_extent(self):
        # WHEN any offset is folded, THEN the answer is never further than
        # half the extent in either direction (the fold is total):
        for raw in range(-400, 401):
            folded = shortest_delta(float(raw), WIDTH)
            assert -WIDTH / 2 <= folded <= WIDTH / 2

    def test_with_exactly_half_an_extent_apart_should_stay_positive(self):
        # GIVEN the tie case: two objects exactly half an extent apart are
        # equally close in both directions, and the fold resolves the tie
        # TOWARD THE POSITIVE SIDE (so -50 folds to +50, it is never -50).
        # Nothing in the game depends on the sign of an exact tie - the
        # callers steer or compare distances, both of which read the same
        # magnitude either way - but the band edge is pinned anyway, so a
        # future "tidy up" of the fold has to be a decision rather than an
        # accident (position_utils documents this band explicitly):
        assert shortest_delta(50.0, WIDTH) == pytest.approx(50.0)
        assert shortest_delta(-50.0, WIDTH) == pytest.approx(50.0)


class TestTorusDistance:
    def test_with_identical_points_should_be_zero(self):
        assert torus_distance(12.0, 34.0, 12.0, 34.0, WIDTH, HEIGHT) == 0.0

    def test_across_the_seam_should_be_the_gap_not_the_journey(self):
        # GIVEN two objects 5 px inside opposite edges: 90 apart in raw
        # coordinates, 10 apart through the wrap
        # WHEN they are measured, THEN the wrap distance wins:
        assert torus_distance(5.0, 25.0, 95.0, 25.0, WIDTH,
                              HEIGHT) == pytest.approx(10.0)

    def test_across_both_seams_should_fold_each_axis_independently(self):
        # GIVEN a diagonal seam crossing (10 px either way in each axis):
        # the hypotenuse of the folded deltas, not of the raw coordinates:
        expected = math.hypot(10.0, 10.0)
        assert torus_distance(5.0, 5.0, 95.0, 45.0, WIDTH,
                              HEIGHT) == pytest.approx(expected)

    def test_should_be_symmetric(self):
        forward = torus_distance(3.0, 7.0, 88.0, 41.0, WIDTH, HEIGHT)
        backward = torus_distance(88.0, 41.0, 3.0, 7.0, WIDTH, HEIGHT)
        assert forward == pytest.approx(backward)

    def test_in_the_middle_of_the_field_should_match_euclidean(self):
        # GIVEN two points nowhere near an edge, THEN the wrap-aware distance
        # degrades to plain Pythagoras (no accidental folding):
        assert torus_distance(20.0, 10.0, 50.0, 20.0, WIDTH,
                              HEIGHT) == pytest.approx(math.hypot(30.0, 10.0))


# --------------------------------------------------------- circle-vs-box hit

class TestWrappedCircleHitsBox:
    def test_with_circle_centred_on_box_should_hit(self):
        assert wrapped_circle_hits_box(50.0, 25.0, 5.0, 50.0, 25.0,
                                       1.0, 1.0, WIDTH, HEIGHT)

    def test_with_circle_just_touching_the_box_edge_should_hit(self):
        # GIVEN a radius-5 circle whose rim just reaches the box's edge
        # (box half-width 1, so 6.0 centre-to-centre is exactly contact):
        assert wrapped_circle_hits_box(44.0, 25.0, 5.0, 50.0, 25.0,
                                       1.0, 1.0, WIDTH, HEIGHT)

    def test_with_circle_clear_of_the_box_should_miss(self):
        # GIVEN the same setup one float further out: contact is a boundary,
        # and past it there is nothing to hit:
        assert not wrapped_circle_hits_box(43.9, 25.0, 5.0, 50.0, 25.0,
                                           1.0, 1.0, WIDTH, HEIGHT)

    def test_with_circle_off_a_corner_should_use_the_corner_distance(self):
        # GIVEN a circle clear of both edges but overlapping the box's
        # bounding SQUARE: the classic nearest-point test says "miss"...
        assert not wrapped_circle_hits_box(45.0, 20.0, 4.0, 50.0, 25.0,
                                           1.0, 1.0, WIDTH, HEIGHT)
        # ...and a slightly bigger radius reaches the corner itself:
        assert wrapped_circle_hits_box(45.0, 20.0, 6.0, 50.0, 25.0,
                                       1.0, 1.0, WIDTH, HEIGHT)

    @pytest.mark.parametrize("circle_x", [2.0, 98.0])
    def test_with_box_straddling_the_seam_should_hit_from_either_side(
            self, circle_x):
        # GIVEN a box sitting ON the seam (centre x = 0, half-width 2) and a
        # circle just off EITHER visual side of it, THEN both hit: the
        # nearest-point delta is folded across the wrap before the clamp, so
        # a wrapped projectile keeps its shape on both sides of the seam:
        assert wrapped_circle_hits_box(circle_x, 25.0, 1.0, 0.0, 25.0,
                                       2.0, 2.0, WIDTH, HEIGHT)
