"""The tesla pass (``states/passes/tesla.py``): instant damage, claimed rocks.

White-box, direct-pass style (see tests/README.md): the frame-order slot
itself is pinned by ``test_pass_contract.py`` (every public pass is called
by ``update()``), so these tests call ``resolve_arcs`` with the field and
interrogate what the world looks like after ONE call.

What is load-bearing here and nowhere else:
  - bolts strike the hazards NEAREST THEIR ANCHOR, budget-limited;
  - a hazard is struck by AT MOST ONE bolt per frame (the claimed set) -
    the rule that stops two overlapping bolts double-dipping one rock;
  - rock damage goes through ``apply_asteroid_impact`` (score, split vs.
    outright by the BOLT's cast power, debris and drops included) and saucer
    damage through ``damage_ufo`` with the warhead-tier heavy hit;
  - the bolt can never end the game, and no call ever asks the app to.

The ``game_state`` fixture pins ``drop_roll=1.0``, so the impact verbs never
release drops these assertions are not about.
"""

import pytest

from superasteroids.constants import (
    ASTEROID_MIN_RADIUS_FOR_SPLIT,
    UFO_DAMAGE_HEAVY,
)
from superasteroids.entities.tesla_arc import TeslaArc
from superasteroids.states.passes import tesla
from fakes import FakeAsteroid, FakeUfo

WIDTH, HEIGHT = 800, 600  # the size conftest's FakeApp hands over

BIG = ASTEROID_MIN_RADIUS_FOR_SPLIT + 60.0  # big enough to split, not pop


def _rock(x, y, radius=BIG):
    return FakeAsteroid(x, y, radius=radius)


def _saucer(x, y, armor=99):
    return FakeUfo(x, y, armor=armor)


def _arc(field, power=1, x=400.0, y=300.0):
    """A bolt cast at (x, y) - in play at the top of a frame, unspent."""
    arc = TeslaArc(x=x, y=y, power_level=power)
    field.arcs.append(arc)
    return arc


class TestStrikeSelection:
    def test_a_power_one_bolt_should_strike_only_the_nearest_rock(self,
                                                                  game_state):
        # GIVEN a power-1 bolt at the field centre and rocks at three
        # distances, THEN the nearest is gone from its post and the other two
        # never felt the weather (budget 1, nearest first, ranked from the
        # ANCHOR). The spared rocks are parked far from each other on
        # purpose: at BIG radii a mid/far pair would otherwise overlap, and
        # a split child spawned ON a spared rock's post would make "it was
        # spared" indistinguishable from "it was hit and replanted":
        # Distances from the (400, 300) anchor, wrap-aware: near 50,
        # mid 360, far 430 - and deliberately NOT collinear, so a pass that
        # ranked by raw dx would still get caught.
        field = game_state._field
        near = _rock(450.0, 300.0)
        mid = _rock(700.0, 100.0)
        far = _rock(50.0, 550.0)
        field.asteroids = [far, mid, near]  # deliberately unordered
        arc = _arc(field, power=1)

        tesla.resolve_arcs(field, WIDTH, HEIGHT)

        assert arc.targets == [near]
        assert near.split_calls == 1
        assert mid.split_calls == 0 and far.split_calls == 0
        assert mid in field.asteroids and far in field.asteroids

    def test_a_wider_budget_should_take_the_next_nearest_too(self,
                                                             game_state):
        # GIVEN a power-2 bolt and three rocks (far apart for the split-
        # child reason spelled out in the test above), THEN the two nearest
        # are struck and the third is spared - the budget is the GROWTH axis
        # of this weapon, so it must bite here and nowhere imaginary:
        # Same triangle as the test above (near 50, mid 360, far 430).
        field = game_state._field
        near = _rock(450.0, 300.0)
        mid = _rock(700.0, 100.0)
        far = _rock(50.0, 550.0)
        field.asteroids = [far, near, mid]
        _arc(field, power=2)

        tesla.resolve_arcs(field, WIDTH, HEIGHT)

        assert near.split_calls == 1
        assert mid.split_calls == 1
        assert far.split_calls == 0
        assert far in field.asteroids

    def test_a_bolt_never_strikes_the_same_rock_twice_for_missing_targets(
            self, game_state):
        # GIVEN fewer hazards than the budget, THEN the bolt simply strikes
        # what exists - it does not pad its count by re-hitting anything:
        field = game_state._field
        only = _rock(430.0, 300.0)
        field.asteroids = [only]
        arc = _arc(field, power=5)

        tesla.resolve_arcs(field, WIDTH, HEIGHT)

        # Struck once, deleted whole (power 5), and NOT padded out to the
        # budget of 4 with phantom repeats of the same victim:
        assert arc.targets == [only]
        assert field.asteroids == []
        assert game_state._score.hits == 1

    def test_two_bolts_in_one_frame_should_never_double_dip_one_rock(
            self, game_state):
        # GIVEN two power-1 bolts and ONE rock, THEN the first bolt takes it
        # and the second strikes nothing at all: the claimed set is what
        # keeps one corpse from being split twice into two sibling batches -
        # the exact double-kill the GameField idempotence rules were built
        # for, enforced one level up because the verb cannot see the frame:
        field = game_state._field
        rock = _rock(450.0, 300.0)
        field.asteroids = [rock]
        first = _arc(field, power=1, x=390.0, y=300.0)
        second = _arc(field, power=1, x=410.0, y=300.0)

        tesla.resolve_arcs(field, WIDTH, HEIGHT)

        assert first.targets == [rock]
        assert second.targets == []

    def test_a_second_frame_should_not_refire_an_already_spent_bolt(
            self, game_state):
        # GIVEN a bolt that resolved on a previous frame and a rock that has
        # since drifted back into range, THEN the spent bolt watches it pass
        # - a bolt that kept re-rolling targets would be a free second weapon
        # the player never pressed for (reload and all):
        field = game_state._field
        arc = _arc(field, power=1)
        tesla.resolve_arcs(field, WIDTH, HEIGHT)  # strikes nothing, spent
        rock = _rock(450.0, 300.0)
        field.asteroids = [rock]

        tesla.resolve_arcs(field, WIDTH, HEIGHT)

        assert rock.split_calls == 0
        assert arc.targets == []


class TestDamagePaths:
    def test_a_low_power_bolt_should_split_and_score_like_a_player_hit(
            self, game_state):
        # GIVEN a power-1 bolt on a big rock, THEN the impact is the FULL
        # player-weapon treatment through the shared verb: the rock split,
        # its children took its place, and the stat counted one "Hit":
        field = game_state._field
        rock = _rock(450.0, 300.0)
        field.asteroids = [rock]
        _arc(field, power=1)

        tesla.resolve_arcs(field, WIDTH, HEIGHT)

        assert rock.split_calls == 1
        assert field.asteroids and field.asteroids[0] is not rock
        assert game_state._score.hits == 1

    @pytest.mark.parametrize("power,expect_split", [(1, True), (2, True),
                                                    (3, False), (4, False),
                                                    (5, False)])
    def test_the_split_bypass_should_belong_to_the_bolts_cast_power(
            self, game_state, power, expect_split):
        # GIVEN each power, THEN the split-vs-outright branch follows the
        # BOLT's remembered power (a power-3 bolt cast before a same-type
        # pickup... and any later weapon swap - stays a power-3 bolt):
        field = game_state._field
        rock = _rock(450.0, 300.0)
        field.asteroids = [rock]
        _arc(field, power=power)

        tesla.resolve_arcs(field, WIDTH, HEIGHT)

        assert rock.split_calls == (1 if expect_split else 0)
        assert game_state._score.hits == 1

    def test_a_saucer_should_take_the_warhead_tier_hit_and_no_stat(
            self, game_state):
        # GIVEN a bolt whose only neighbour is a tough saucer, THEN it pays
        # UFO_DAMAGE_HEAVY (the missiles' precedent: instant-pair damage is
        # warhead-tier) and the "Hit" stat stays at zero - the stat counts
        # rocks (spec: Tesla arcs / Scoring):
        field = game_state._field
        saucer = _saucer(450.0, 300.0)
        field.ufos = [saucer]
        _arc(field, power=1)

        tesla.resolve_arcs(field, WIDTH, HEIGHT)

        assert saucer.hits_taken == [UFO_DAMAGE_HEAVY]
        assert game_state._score.hits == 0

    def test_the_bolt_should_never_touch_a_drop(self, game_state):
        # GIVEN a drop parked at the bolt's feet and no hazards, THEN the
        # drop survives untouched: the tesla pass reaps rocks and saucers
        # only (icon-kill tests live with the passes that DO own it):
        from fakes import FakeDrop
        field = game_state._field
        pod = FakeDrop(405.0, 300.0, in_grace=False)
        field.fuel_pods = [pod]

        tesla.resolve_arcs(field, WIDTH, HEIGHT)

        assert field.fuel_pods == [pod]

    def test_the_pass_should_never_end_the_game(self, game_state, fake_app):
        # GIVEN the nastiest strike the pass can deliver, THEN the app was
        # never asked for Game Over and the verdict stays None: the bolt
        # cannot hurt the craft, which is exactly why its verdict type is
        # None and the frame order ignores its return:
        field = game_state._field
        field.asteroids = [_rock(450.0, 300.0)]
        field.ufos = [_saucer(500.0, 300.0)]

        assert tesla.resolve_arcs(field, WIDTH, HEIGHT) is None
        assert fake_app.transitions == []


class TestSweep:
    def test_expired_bolts_should_be_swept_and_live_ones_kept(self,
                                                              game_state):
        # GIVEN one bolt aged past its lifetime and one still bright, THEN
        # the pass is the bolt's undertaker (the owner of the object owns
        # its end of life, the wells' arrangement) - and sweeping happens in
        # the same call that fires, not in a pass nobody wired up:
        field = game_state._field
        dead = _arc(field, power=1)
        live = _arc(field, power=1, x=410.0)
        for _ in range(dead.frames_remaining):
            dead.update(WIDTH, HEIGHT)

        tesla.resolve_arcs(field, WIDTH, HEIGHT)

        assert field.arcs == [live]

    def test_the_level_sweep_should_clear_bolts_with_everything_else(
            self, game_state):
        # GIVEN a field full of bolts, THEN the level-advance sweep clears
        # the arc list too - the one-line growth in GameField.clear_objects
        # that keeps last level's light show out of this one:
        field = game_state._field
        _arc(field)
        _arc(field, x=100.0)

        game_state._advance_level()

        assert field.arcs == []
