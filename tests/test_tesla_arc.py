"""The TeslaArc entity (``entities/tesla_arc.py``): budget, perk, lifespan.

The entity knows its power level (carried from the cast), its target budget
and split-bypass perk read off the table, its anchor (it never moves and
therefore never wraps), and whether it has fired. Firing ITSELF - choosing
and damaging targets - is the pass's, covered in
``tests/test_game_state_tesla.py``; ``fire_at`` here is only the bolt
REMEMBERING its victims so the drawn bolt can track them.
"""

import pytest

from superasteroids.constants import (
    TESLA_ARC_LIFETIME,
    TESLA_ARC_SPLIT_BYPASS_POWER,
    TESLA_LEVEL_SPECS,
)
from superasteroids.entities.tesla_arc import TeslaArc


class _Target:
    """The only thing a bolt's drawing asks of a victim: a position."""

    def __init__(self, x, y):
        self.x = float(x)
        self.y = float(y)


def _arc(power=1, lifetime=TESLA_ARC_LIFETIME):
    return TeslaArc(x=100.0, y=100.0, power_level=power, lifetime=lifetime)


class TestBudgetAndPerk:
    @pytest.mark.parametrize("power", [1, 2, 3, 4, 5])
    def test_the_zap_budget_should_be_the_cast_powers_table_row(self, power):
        # GIVEN a bolt cast at each power, THEN its budget is row [0] of the
        # POWER IT WAS CAST WITH - not the weapon's current power (the pass
        # asks the bolt, and the bolt answers from its own memory):
        assert _arc(power=power).zap_budget == TESLA_LEVEL_SPECS[power - 1][0]

    @pytest.mark.parametrize("power,expected", [
        (1, False), (2, False),
        (3, True), (4, True), (5, True),
    ])
    def test_only_top_rows_should_delete_rocks_outright(self, power,
                                                        expected):
        # GIVEN each power, THEN the split-bypass perk flips on at
        # TESLA_ARC_SPLIT_BYPASS_POWER (the laser/shield perk shape; the
        # threshold is a constant precisely so this table can be argued
        # without touching code):
        assert _arc(power=power).destroys_asteroids_outright is expected


class TestLifespan:
    def test_a_fresh_bolt_should_be_unspent_unexpired_and_targetless(self):
        # GIVEN a bolt that has just been spawned, THEN it has NOT fired yet
        # (the pass fires it on this frame's update), has its whole lifetime
        # left, and remembers nothing:
        arc = _arc()
        assert arc.spent is False
        assert arc.expired is False
        assert arc.targets == []

    def test_it_should_age_exactly_one_frame_per_update(self):
        # GIVEN a lifetime-3 bolt, THEN it survives two updates and is expired
        # on the third - the unit of a bolt is frames, not seconds, and the
        # pass sweeps on `expired`, so this count IS the light show's length:
        arc = _arc(lifetime=3)

        arc.update(800, 600)
        assert arc.expired is False
        arc.update(800, 600)
        assert arc.expired is False
        arc.update(800, 600)
        assert arc.expired is True

    def test_the_default_lifetime_should_be_the_constants_row(self):
        # GIVEN a bolt built with no explicit lifetime, THEN it lives
        # TESLA_ARC_LIFETIME frames (the tunable lives in constants/, so a
        # test with 3 hard-coded frames here would only prove today's number):
        arc = _arc()
        for _ in range(TESLA_ARC_LIFETIME - 1):
            arc.update(800, 600)
        assert arc.expired is False
        arc.update(800, 600)
        assert arc.expired is True


class TestFireAt:
    def test_firing_should_spend_the_bolt_and_keep_its_victims(self):
        # GIVEN a bolt aimed at two hazards, THEN fire_at marks it spent (so
        # the pass never fires it twice) and remembers WHO - by identity,
        # since the drawn bolt tracks the victims' live positions:
        arc = _arc(power=2)
        first, second = _Target(200.0, 100.0), _Target(300.0, 400.0)

        arc.fire_at([first, second])

        assert arc.spent is True
        assert arc.targets == [first, second]

    def test_a_bolt_that_struck_nothing_should_still_be_spent(self):
        # GIVEN an empty field (nothing to claim), THEN fire_at([]) still
        # spends the bolt: a bolt that stays "unspent" with nothing to hit
        # would re-roll targets every frame and zap anything wandering by -
        # a free second weapon the player never pressed for:
        arc = _arc()

        arc.fire_at([])

        assert arc.spent is True
        assert arc.targets == []

    def test_firing_should_be_its_own_zap_marker_for_the_draw(self):
        # GIVEN a bolt fired at one target, THEN it carries one kink-set per
        # victim (the jitter is rolled ONCE at fire time so the bolt
        # crackles stationary instead of boiling every frame):
        arc = _arc(power=1)

        arc.fire_at([_Target(150.0, 120.0), _Target(160.0, 130.0)])

        assert len(arc._kinks) == 2
