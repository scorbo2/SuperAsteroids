"""Player craft: an elongated triangle with the classic Asteroids flight model.

Screen angles are used throughout (degrees, 0 = +X axis, positive toward
+Y in screen coordinates), the same convention that orients asteroid
polygons - so "up" is PLAYER_START_ANGLE (-90) and the rotation math below
is identical in spirit to the asteroid tumble.

The craft owns no weapons: Space handling, projectile spawning, and beam
geography all live in the weapons package, which reads the craft's
position/velocity/angle through plain attributes.
"""

import math

import pygame

from superasteroids.constants import (
    FUEL_CONSUMPTION_PER_FRAME,
    FUEL_CRITICAL_FRACTION,
    FUEL_LOW_FRACTION,
    FUEL_MAX,
    FUEL_WARNING_REARM_FRACTION,
    LIGHT_GRAY,
    NEWTONIAN_FRICTION,
    PLAYER_ACCELERATION,
    PLAYER_FRICTION,
    PLAYER_MAX_SPEED,
    PLAYER_OUTLINE_WIDTH,
    PLAYER_RADIUS,
    PLAYER_ROTATION_SPEED,
    PLAYER_SHAPE_HEIGHT,
    PLAYER_SHAPE_WIDTH,
    PLAYER_START_ANGLE,
    PLAYER_STALL_SPEED,
    WHITE,
)
from superasteroids.position_utils import wrap_around
from superasteroids.sound import (
    SPEECH_FUEL_CRITICAL,
    SPEECH_FUEL_DEPLETED,
    SPEECH_FUEL_LOW,
)

# The fuel warnings of issue #8, in SEVERITY order: how full the tank has to
# be to sit above a line (as a fraction of a full tank) paired with the cue
# that announces dropping under it. The order is load-bearing twice: it is the
# order the cues are queued in, and _burn_fuel keeps only the LAST one, so the
# bottom of the list has to be the worst news. The depleted band's line is 0.0
# - the floor of the tank rather than a line inside it - which is why
# _dropped_under closes that one with <= where the other two are strictly
# below (issue #8: "fuel HITS 0%" versus "drops below 25%").
_FUEL_WARNING_BANDS = (
    (FUEL_LOW_FRACTION, SPEECH_FUEL_LOW),
    (FUEL_CRITICAL_FRACTION, SPEECH_FUEL_CRITICAL),
    (0.0, SPEECH_FUEL_DEPLETED),
)

# Vertices relative to the craft's center, defined in the "facing RIGHT"
# (angle 0) pose: apex forward, base 20 px wide aft. The per-frame rotation
# below orients them to the current heading ("up" at start).
_CRAFT_POINTS = (
    (PLAYER_SHAPE_HEIGHT / 2, 0.0),
    (-PLAYER_SHAPE_HEIGHT / 2, PLAYER_SHAPE_WIDTH / 2),
    (-PLAYER_SHAPE_HEIGHT / 2, -PLAYER_SHAPE_WIDTH / 2),
)


class PlayerCraft:
    """The player's craft: rotation, thrust, friction, max speed, screen wrap."""

    def __init__(self, x: float, y: float,
                 fuel_consumption_per_frame: float =
                 FUEL_CONSUMPTION_PER_FRAME,
                 friction: float = PLAYER_FRICTION):
        # A freshly constructed craft (a brand-new game) arrives with a full
        # tank (spec: Game Over / restart - "fuel is restored to max").
        # Fuel intentionally lives OUTSIDE reset(): level starts must not
        # refill the tank, they carry it over (spec: Fuel).
        self.fuel = FUEL_MAX
        # How much one thrusting frame costs. The default is the spec's rate;
        # issue #20's --no-fuel hands over UNLIMITED_FUEL_CONSUMPTION_PER_FRAME.
        # It is a RATE rather than a cheat flag on purpose: what "unlimited
        # fuel" means to this craft is precisely "nothing leaves the tank per
        # frame", and every rule the tank feeds (the warning bands, the
        # thrusting report, the missile tank's independence) keeps reading one
        # number instead of learning about a command line.
        self.fuel_consumption_per_frame = fuel_consumption_per_frame
        # The coasting friction multiplier (issue #22), handed over as a RATE
        # for exactly the same reason as the fuel rate above: _apply_friction
        # reads one number every coasting frame, and nothing else needs to
        # know where it came from. The default is the spec's 0.98; --newtonian
        # hands over NEWTONIAN_FRICTION (1.0), which stands the decay AND the
        # stall snap down - see _apply_friction.
        self.friction = friction
        # The fuel warning cue (issue #8) the LAST frame's burn dropped under,
        # as a one-item tuple - empty whenever a frame crossed no line. The
        # craft decides WHEN a warning is owed (it owns the tank) but never
        # makes noise itself: the kernel relays whatever this holds to the
        # field's play verb.
        self.fuel_warnings: tuple[str, ...] = ()
        # The cues already spoken while the tank stayed under their line, and
        # therefore may not be said again until it climbs back out (see
        # _rearm_fuel_warnings). Deliberately NOT cleared by reset(): the tank
        # itself survives a reset, and so does how much of it has already been
        # announced. A new game builds a new craft, which is the clean slate.
        self._fuel_cues_said: set[str] = set()
        self.reset(x, y)

    def reset(self, x: float, y: float) -> None:
        """Default flight state: at (x, y), facing up, velocity 0 (spec:
        Game Mode / level advancement). Used at new game and level starts.

        Note: fuel is deliberately NOT reset here. Between levels the tank
        carries over (plus the level-end bonus); only constructing a new
        craft - a new game - starts it full.
        """
        self.x = float(x)
        self.y = float(y)
        self.vx = 0.0
        self.vy = 0.0
        self.angle = PLAYER_START_ANGLE

    @property
    def speed(self) -> float:
        return math.hypot(self.vx, self.vy)

    def update(self, thrusting: bool, turning: int, width: int, height: int) -> bool:
        """Advance one frame. Returns True iff the craft ACTUALLY thrust
        this frame - thrust requested AND fuel to burn (spec: Fuel). The
        owning state uses that to gate the exhaust puffs and the thruster
        sound loop: an empty tank makes no effect.

        ``turning`` is -1 (left) / 0 (straight) / +1 (right) - the owning
        state decodes held keys into these intents, so the craft never sees
        raw pygame key codes.

        Also reports ``fuel_warnings``: the issue #8 cue (at most one) whose
        threshold this frame's burn dropped under. Reset every frame, so a
        warning can never outlive the crossing that earned it.
        """
        self.fuel_warnings = ()
        self._rotate(turning)
        actually_thrusting = thrusting and self.fuel > 0
        if actually_thrusting:
            self._thrust()
            # Consume after the burn: the frame that empties the tank was
            # still a thrust frame; the NEXT one cannot be (spec: Fuel).
            self._burn_fuel()
        else:
            # Friction applies both when the key is released AND when the
            # tank is empty (a held key does not count as thrusting then).
            self._apply_friction()
        self.x += self.vx
        self.y += self.vy
        self.x, self.y = wrap_around(self.x, self.y, PLAYER_RADIUS, width, height)
        return actually_thrusting

    def add_fuel(self, amount: float) -> None:
        """Top up the tank (fuel pod pickup, level-end bonus, the power-5
        regen drip), clamped at FUEL_MAX (spec: Fuel - both refuels say
        "max 600 units").

        Never warns: issue #8's cues key off downward crossings only, and
        every refuel in the game comes through here, so upward crossings are
        silent by construction rather than by a check.
        """
        self.fuel = min(self.fuel + amount, FUEL_MAX)

    def draw(self, screen: pygame.Surface) -> None:
        rad = math.radians(self.angle)
        cos_a, sin_a = math.cos(rad), math.sin(rad)
        points = [
            (int(round(self.x + px * cos_a - py * sin_a)),
             int(round(self.y + px * sin_a + py * cos_a)))
            for px, py in _CRAFT_POINTS
        ]
        pygame.draw.polygon(screen, LIGHT_GRAY, points)
        pygame.draw.polygon(screen, WHITE, points, width=PLAYER_OUTLINE_WIDTH)

    # ------------------------------------------------------------- internals

    def _burn_fuel(self) -> None:
        """Spend this frame's unit and report (issue #8) the warning cue the
        burn earned, if any.

        A cue is earned when the tank stood at or above its line before the
        burn and under it now, and the cue is not still muted by its last
        announcement (see _rearm_fuel_warnings). At most ONE cue comes out per
        frame: two cues queued in one frame means the second cuts the first
        off unheard (SoundManager's one-voice rule), and a tank that fell
        through two bands at once is standing in the lower one - so the cap
        keeps the news that matters. Refuels never warn: the tank only ever
        falls here.
        """
        before = self.fuel
        # Clamped at the floor: the frame that empties the tank empties it, it
        # does not overdraw. The subtraction used to be unclamped, which was
        # harmless while the tank was always whole and quite loud once the
        # power-5 regen perk started dripping fractions into it: a craft at
        # 1/12 of a unit finished the frame at -11/12, i.e. "empty" became a
        # depth you could be deeper in. entities/missile.py has always clamped
        # its own tank this way.
        self.fuel = max(0.0, before - self.fuel_consumption_per_frame)
        self._rearm_fuel_warnings(before)
        crossed = []
        for fraction, cue in _FUEL_WARNING_BANDS:
            if self._dropped_under(before, fraction):
                if cue not in self._fuel_cues_said:
                    crossed.append(cue)
                self._fuel_cues_said.add(cue)
        self.fuel_warnings = tuple(crossed[-1:])

    def _dropped_under(self, before: float, fraction: float) -> bool:
        """True if the burn just taken crossed ``fraction`` of a full tank
        downward: at or above it before, strictly below it now.

        The 0.0 band is the exception, and deliberately so: zero is the floor
        of the tank, so "reached it" IS the event, while the two lines inside
        the tank warn only strictly below them. That is the asymmetry the HUD
        colour bands rely on too (constants/fuel.py): a tank parked at exactly
        a quarter reads yellow in silence.
        """
        threshold = fraction * FUEL_MAX
        if fraction <= 0.0:
            return before > 0.0 and self.fuel <= 0.0
        return before >= threshold and self.fuel < threshold

    def _rearm_fuel_warnings(self, level: float) -> None:
        """Forget every announcement the tank has climbed back out of.

        A cue stays muted until the tank stands ``FUEL_WARNING_REARM_FRACTION``
        of its capacity ABOVE the line it warned about, which is what makes
        issue #8's "each time the threshold is crossed" mean *crossed* rather
        than *wobbled on the line*: a 60-unit pod (10% of a fresh tank) re-arms
        every band it lifts past, while the regen perk's 5/60-of-a-unit-per-
        frame drip needs 144 frames of coasting - 2.4 s - to climb the margin
        at all.

        Checked at the start of a burn, against the level BEFORE it - the only
        moment the tank can have risen since the last check is between burns,
        and the burn itself can only lower it.
        """
        margin = FUEL_WARNING_REARM_FRACTION * FUEL_MAX
        self._fuel_cues_said = {
            cue
            for fraction, cue in _FUEL_WARNING_BANDS
            if cue in self._fuel_cues_said
            and level < fraction * FUEL_MAX + margin
        }

    def _rotate(self, turning: int) -> None:
        if turning == 0:
            return  # release stops rotation immediately (spec)
        self.angle = (self.angle + turning * PLAYER_ROTATION_SPEED) % 360.0

    def _thrust(self) -> None:
        rad = math.radians(self.angle)
        self.vx += math.cos(rad) * PLAYER_ACCELERATION
        self.vy += math.sin(rad) * PLAYER_ACCELERATION
        if self.speed > PLAYER_MAX_SPEED:
            # Cap at max speed, preserving the heading.
            scale = PLAYER_MAX_SPEED / self.speed
            self.vx *= scale
            self.vy *= scale

    def _apply_friction(self) -> None:
        # Issue #22's --newtonian arrives as a friction rate of 1.0: a
        # multiplier that decays nothing. The stall snap is retired with it -
        # "coast to a clean stop" IS the friction this mode removed, and
        # keeping the snap would park a frictionless craft creeping under
        # PLAYER_STALL_SPEED while calling itself Newtonian.
        if self.friction >= NEWTONIAN_FRICTION:
            return
        self.vx *= self.friction
        self.vy *= self.friction
        # Spec: under the stall threshold, stop cleanly instead of coasting
        # at a creep speed forever.
        if self.speed < PLAYER_STALL_SPEED:
            self.vx = 0.0
            self.vy = 0.0

    def bounce(self, direction_x: float, direction_y: float, speed: float) -> None:
        """Ramming-shield response (spec: Weapons -> Ramming Shield): the
        craft's current direction/velocity is DISCARDED and replaced with
        ``speed`` px/frame directly away from the impact point, clamped to
        the max craft speed."""
        length = math.hypot(direction_x, direction_y)
        if length <= 1e-9:
            # Degenerate (centers coincident): no defined "away" direction.
            return
        self.vx = direction_x / length * speed
        self.vy = direction_y / length * speed
        if self.speed > PLAYER_MAX_SPEED:
            scale = PLAYER_MAX_SPEED / self.speed
            self.vx *= scale
            self.vy *= scale


def player_hits_asteroid(craft: PlayerCraft, asteroid,
                         width: int, height: int) -> bool:
    """Wrap-aware (torus) circle-circle collision between the craft's
    bounding circle and an asteroid's.

    Collision must respect screen wrap (spec: "Collision detection"), so
    each axis uses the SHORTER distance, straight across or around the wrap:
    e.g. the craft 5 px from the left edge and a 40 px asteroid 5 px from
    the right edge, same Y, are 10 px center-to-center -> a hit.
    """
    dx = abs(craft.x - asteroid.x)
    if dx > width / 2:
        dx = width - dx
    dy = abs(craft.y - asteroid.y)
    if dy > height / 2:
        dy = height - dy
    return math.hypot(dx, dy) < PLAYER_RADIUS + asteroid.radius
