"""Tesla arc: a stationary chain-lightning bolt, spent and lingering.

The entity behind the seventh weapon (see weapons/tesla.py). The bolt IS
the damage record: the owning pass (`states/passes/tesla.py`) hands it the
list of hazards it struck, and everything after that is light and shade -
a jagged polyline from the anchor to each victim, drawn for
TESLA_ARC_LIFETIME frames and then swept.

Deliberately NOT here: target choice (the pass ranks, per the missiles'
contract that weapons never see object lists), damage application (the
GameField verbs), and removal (the pass sweeps expired bolts, because
the owner of the object owns its end of life - same arrangement as the
wells and their collapse).
"""

import math
import random

import pygame

from superasteroids.constants import (
    TESLA_ARC_JITTER,
    TESLA_ARC_LIFETIME,
    TESLA_ARC_SEGMENTS,
    TESLA_ARC_SPLIT_BYPASS_POWER,
    TESLA_ARC_WIDTH,
    TESLA_LABEL_COLOR,
    TESLA_LEVEL_SPECS,
)


class TeslaArc:
    """One bolt: an anchor point, a power level, and who it hit."""

    def __init__(self, x: float, y: float, power_level: int,
                 lifetime: int = TESLA_ARC_LIFETIME):
        # The anchor is the craft's position AT THE CAST; the bolt never
        # moves, and it does not care where the craft goes afterwards.
        self.x = float(x)
        self.y = float(y)
        self.power_level = power_level
        self.frames_remaining = lifetime
        # The bolt deals its damage exactly once, on the frame it resolves;
        # `spent` is what stops the pass from re-firing it every frame after.
        self.spent = False
        # The hazards this bolt struck, kept (positions read live) purely
        # so the drawn bolt tracks them while they still move.
        self.targets: list = []
        # Per-target kink offsets, rolled when the bolt fires: the jitter
        # is fixed for the bolt's lifetime so it CRACKLES stationary rather
        # than boiling every frame.
        self._kinks: list = []

    # ----------------------------------------------------------------- reading

    @property
    def zap_budget(self) -> int:
        """How many hazards one cast of THIS power may strike."""
        return TESLA_LEVEL_SPECS[self.power_level - 1][0]

    @property
    def destroys_asteroids_outright(self) -> bool:
        """Power 3+ bypasses the split rules (spec: Tesla arcs)."""
        return self.power_level >= TESLA_ARC_SPLIT_BYPASS_POWER

    @property
    def expired(self) -> bool:
        return self.frames_remaining <= 0

    # ---------------------------------------------------------------- writing

    def fire_at(self, targets) -> None:
        """Record the strike: this bolt is spent, these are its victims.

        The pass has already dealt the damage by the time this is called;
        `fire_at` is the bolt remembering WHAT it hit so it can keep drawn
        lightning honest for the rest of its short life.
        """
        self.spent = True
        self.targets = list(targets)
        self._kinks = [[random.uniform(-TESLA_ARC_JITTER, TESLA_ARC_JITTER)
                        for _ in range(TESLA_ARC_SEGMENTS)]
                       for _ in self.targets]

    def update(self, width: int, height: int) -> None:
        """Lifetime tick only - a bolt never moves, so it never wraps."""
        self.frames_remaining -= 1

    # ------------------------------------------------------------------- view

    def draw(self, screen: pygame.Surface) -> None:
        """One jagged bolt per victim, anchor to victim's CURRENT position.

        Drawn as the crow flies (no wrap splitting): lightning between two
        visible points may cross the window on a torus and that reads fine
        - the beam's wrap-splitting care exists because a LASER tracks the
        craft forever; a bolt lives eight frames.
        """
        for target, kinks in zip(self.targets, self._kinks):
            points = self._bolt_points(target, kinks)
            if len(points) > 1:
                pygame.draw.lines(screen, TESLA_LABEL_COLOR, False, points,
                                  TESLA_ARC_WIDTH)

    def _bolt_points(self, target, kinks: list) -> list:
        """The polyline: anchor, kinked interior samples, victim."""
        dx = target.x - self.x
        dy = target.y - self.y
        length = math.hypot(dx, dy)
        points = [(int(round(self.x)), int(round(self.y)))]
        if length > 0.0:
            # Perpendicular unit vector: the sideways of the bolt's axis.
            perp_x, perp_y = -dy / length, dx / length
            for step in range(1, TESLA_ARC_SEGMENTS + 1):
                t = step / (TESLA_ARC_SEGMENTS + 1)
                kink = kinks[step - 1]
                points.append((
                    int(round(self.x + dx * t + perp_x * kink)),
                    int(round(self.y + dy * t + perp_y * kink)),
                ))
        points.append((int(round(target.x)), int(round(target.y))))
        return points
