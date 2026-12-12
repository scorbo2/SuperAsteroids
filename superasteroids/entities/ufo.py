"""Enemy UFO: a drifting hostile that fires at the player's craft.

The docs/ spec's "Enemy UFOs" section describes an earlier, smaller red oval
that died to a single hit; the constants in constants/ufo.py are the current
truth, and issue #3 turned the difficulty and payout knobs.

Look:
  - a flat 60x18 metallic silver-gray disc (UFO_OVAL_WIDTH/HEIGHT) with a 2 px
    white outline, a 30x20 cyan-blue dome set on it, and six colored lights
    evenly spaced around the rim (UFO_LIGHT_COLORS by index, so they are
    static rather than animated);
  - the COLLISION shape is a single circle of UFO_RADIUS (60 px), deliberately
    larger than the painted disc - see constants/ufo.py;
  - the screen wrap margin is NOT that circle: it is the saucer's paint reach
    (UFO_WRAP_MARGIN_X/Y, 29 px and 8 px), so the disc hangs off a seam
    clipped rather than drifting unrendered - see constants/ufo.py;
  - a saucer's armor is readable with no HUD widget: rim lights burn off as
    armor points are lost (all UFO_LIGHT_COUNT when pristine, never fewer than
    one while it still flies), and a hit that failed to kill it flashes the
    disc and dome red for UFO_HIT_FLASH_FRAMES.

Behaviour - a saucer is a creature of the level it was BORN on (issue #3).
Those stats are fixed at spawn, exactly like an asteroid's speed, so a
level-2 saucer does not mutate into a level-3 one when the player advances:
  - straight-line drift at ufo_speed_for_level(level) px/frame in a random
    heading; every UFO_DIRECTION_CHANGE_INTERVAL frames the heading deflects
    by up to 30 degrees, random left or right; screen wrap on all edges;
  - passes THROUGH asteroids (no collision with them);
  - "steals" powerups on contact - the icon is removed from play, the UFO
    is unaffected, and this works even during the icon's grace period;
  - every UFO_FIRE_INTERVAL frames fires a cannon shot at the craft. At level
    1 that is the spec's "level 1 cannon projectile with half the range"
    (2x2 yellow, 6 px/frame, 500 px); higher levels add speed and travel
    budget (capped) and shift the slug's color, since a travel budget is
    invisible and the player deserves to know which saucer out-ranges them;
  - carries ufo_armor_for_level(level) armor points. ``hit`` is the only
    damage entry point, and the game state's hit-arbitration passes are its
    only callers - they own deciding what each attack is worth
    (UFO_DAMAGE_STANDARD vs. UFO_DAMAGE_HEAVY);
  - dying to the last armor point (or to a gravity well's core, which ignores
    armor entirely) pays out a burst of drops: the game state rolls and spawns
    them, because it owns the drop lists;
  - a craft touching one dies - unless the shield is raised, which grinds the
    saucer down one ram at a time. The 100-particle light red destruction
    explosion is raised by the game state, which is where all impact events
    are resolved.
"""

import math
import random

import pygame

from superasteroids.entities.player import PlayerCraft
from superasteroids.entities.projectile import CannonProjectile
from superasteroids.constants import (
    CANNON_PROJECTILE_SIZE,
    CRAFT_SPAWN_SAFE_DISTANCE,
    PLAYER_RADIUS,
    UFO_BASE_HITS,
    UFO_BODY_COLOR,
    UFO_DAMAGE_STANDARD,
    UFO_DIRECTION_CHANGE_INTERVAL,
    UFO_DOME_COLOR,
    UFO_DOME_HEIGHT,
    UFO_DOME_WIDTH,
    UFO_EXTRA_HIT_EVERY_LEVELS,
    UFO_FIRE_INTERVAL,
    UFO_HIT_FLASH_COLOR,
    UFO_HIT_FLASH_FRAMES,
    UFO_LIGHT_COLORS,
    UFO_LIGHT_COUNT,
    UFO_LIGHT_DEAD_COLOR,
    UFO_LIGHT_RADIUS,
    UFO_MAX_HITS,
    UFO_MAX_PUSH_SPEED,
    UFO_MAX_SPEED,
    UFO_OVAL_HEIGHT,
    UFO_OVAL_WIDTH,
    UFO_OUTLINE_WIDTH,
    UFO_PROJECTILE_COLOR_LEVEL_BAND,
    UFO_PROJECTILE_COLORS,
    UFO_PROJECTILE_DISTANCE,
    UFO_PROJECTILE_DISTANCE_INCREMENT_PER_LEVEL,
    UFO_PROJECTILE_MAX_DISTANCE,
    UFO_PROJECTILE_MAX_SPEED,
    UFO_PROJECTILE_SPEED,
    UFO_PROJECTILE_SPEED_INCREMENT_PER_LEVEL,
    UFO_RADIUS,
    UFO_SPAWN_ATTEMPTS,
    UFO_SPEED,
    UFO_SPEED_INCREMENT_PER_LEVEL,
    UFO_TURN_MAX_DEGREES,
    UFO_WRAP_MARGIN_X,
    UFO_WRAP_MARGIN_Y,
    WHITE,
)
from superasteroids.position_utils import (
    shortest_delta,
    torus_distance,
    wrap_around_box,
)


def _normalize_level(level: int) -> int:
    """Levels are 1-based; anything lower is treated as level 1 rather than
    being allowed to scale a saucer DOWN into a stub (or negative, which would
    hand out negative armor)."""
    return max(1, int(level))


def _scaled_for_level(base: float, increment: float, level: int,
                      ceiling: float) -> float:
    """Linear level scaling with a ceiling: level 1 gets the base value, and
    every level past it adds ``increment`` until ``ceiling`` stops it.

    The ceilings are balance decisions, not overflow guards: an uncapped
    scaling makes a level-20 saucer a bullet that no longer obeys any
    dodgeable speed, and the whole point of the per-level growth is a
    difficulty RAMP, not an arms race that ends the game by itself.
    """
    return min(base + (_normalize_level(level) - 1) * increment, ceiling)


def ufo_armor_for_level(level: int) -> int:
    """Armor points a saucer is born with (issue #3): one at level 1, +1 every
    UFO_EXTRA_HIT_EVERY_LEVELS levels, capped at UFO_MAX_HITS.

    Steeper curves were tested and rejected: three saucers are allowed in
    play at once, and armor that grew every level meant a level-6 field of
    saucers no cannon could be pointed at usefully.
    """
    return min(UFO_BASE_HITS
               + (_normalize_level(level) - 1) // UFO_EXTRA_HIT_EVERY_LEVELS,
               UFO_MAX_HITS)


def ufo_speed_for_level(level: int) -> float:
    """The saucer's own drift speed, +0.25 px/frame per level past the first.

    Deliberately NOT derived from the asteroid speed rule (which is uncapped):
    the player reads a saucer's heading to survive it, and above
    UFO_MAX_SPEED one crosses the screen faster than that reading works.
    """
    return _scaled_for_level(UFO_SPEED, UFO_SPEED_INCREMENT_PER_LEVEL,
                             level, UFO_MAX_SPEED)


def ufo_projectile_speed_for_level(level: int) -> float:
    """Hostile shot speed: the player's own level-1 slug speed at level 1,
    +0.5 px/frame per level, capped (see constants/ufo.py)."""
    return _scaled_for_level(UFO_PROJECTILE_SPEED,
                             UFO_PROJECTILE_SPEED_INCREMENT_PER_LEVEL,
                             level, UFO_PROJECTILE_MAX_SPEED)


def ufo_projectile_distance_for_level(level: int) -> float:
    """Hostile shot travel budget: the spec's half-range 500 px at level 1,
    +125 px per level, capped at the PLAYER's level-1 range. A saucer may
    therefore out-range a level-1 cannon shot (500 px) but never a player who
    is standing their ground with a full-length shot.
    """
    return _scaled_for_level(UFO_PROJECTILE_DISTANCE,
                             UFO_PROJECTILE_DISTANCE_INCREMENT_PER_LEVEL,
                             level, UFO_PROJECTILE_MAX_DISTANCE)


def ufo_projectile_color_for_level(level: int) -> tuple:
    """Hostile slug color, one band of UFO_PROJECTILE_COLOR_LEVEL_BAND levels
    at a time (yellow, then orange, then red forever).

    The drawn size deliberately does NOT grow with the level, whatever the
    player's cannon does: a projectile's hitbox is ``octo_size`` - eight times
    its drawn size on each half-axis - so a "cosmetic" 2 px growth would have
    quietly doubled a hostile bullet's reach.
    """
    band = (_normalize_level(level) - 1) // UFO_PROJECTILE_COLOR_LEVEL_BAND
    return UFO_PROJECTILE_COLORS[min(band, len(UFO_PROJECTILE_COLORS) - 1)]


class UFO:
    """Enemy UFO: drifts straight, deflects periodically, fires at the craft,
    and soaks damage until its level's armor runs out."""

    def __init__(self, x: float, y: float, heading: float, level: int = 1):
        self.x = float(x)
        self.y = float(y)
        # Degrees, same convention as the craft and asteroids
        # (0 = +X axis, positive toward +Y in screen coordinates).
        self.heading = heading
        # Everything below is fixed at spawn (see this module's docstring):
        # a saucer's level is where it came from, not where the game is now.
        self.level = _normalize_level(level)
        self.speed = ufo_speed_for_level(self.level)
        self.armor = ufo_armor_for_level(self.level)
        # Frames left of "you hit me, and it did not kill me" feedback.
        self.hit_flash_frames = 0
        # Collision is a single circle of UFO_RADIUS for EVERY collision
        # check; the dome, disc and lights are decoration. The circle is bigger
        # than the disc's half-height on purpose (see constants/ufo.py).
        # Unlike every other wrapping entity, this saucer does NOT also wrap by
        # this radius - the wrap follows the paint instead, so that a generous
        # hitbox does not quietly buy a band of invisibility.
        self.radius = UFO_RADIUS
        # First deflection and first shot on a full interval after spawn.
        self._turn_timer = UFO_DIRECTION_CHANGE_INTERVAL
        self._fire_timer = UFO_FIRE_INTERVAL
        # External shove (a gravity well's pull, its collapse kick), kept
        # SEPARATE from the heading: the spec's constant drift is a property
        # of the saucer, the push is something the world does to it, and
        # keeping them apart means a well can never overwrite the UFO's own
        # flight law (or the player's ability to read where it is going).
        self._push_vx = 0.0
        self._push_vy = 0.0

    @property
    def fire_ready(self) -> bool:
        """True once this saucer's firing cadence is up (spec)."""
        return self._fire_timer <= 0

    @property
    def lit_light_count(self) -> int:
        """How many rim lights still burn, always inside
        [1, UFO_LIGHT_COUNT]: the armor fraction of the rim, rounded UP.

        Both clamps are load-bearing, and neither is decoration:
        - the ceiling exists because ``armor`` is a plain attribute. A test,
          a debug buff, or a future "elite" saucer can hand a saucer more
          armor than the level it was scaled for, and a "light count" above
          the number of lights the saucer HAS is a nonsense value for anything
          that iterates it (the draw loop happens to be bounded by
          UFO_LIGHT_COUNT, which is exactly the kind of accident that keeps a
          wrong property alive). More than pristine armor therefore reads as
          a fully-lit rim, which is the honest answer.
        - the floor exists because a saucer that is still alive always shows
          at least one light, so "no lights" is not a state the player can
          mistake for a kill - the wreck leaves the field, it does not go dark.
        """
        full_armor = ufo_armor_for_level(self.level)
        armor_fraction = min(1.0, max(0, self.armor) / full_armor)
        return max(1, math.ceil(UFO_LIGHT_COUNT * armor_fraction))

    def velocity(self) -> tuple:
        """Own heading drift plus whatever the world is currently pushing it
        with (see ``apply_push``)."""
        rad = math.radians(self.heading)
        return (math.cos(rad) * self.speed + self._push_vx,
                math.sin(rad) * self.speed + self._push_vy)

    @property
    def vx(self) -> float:
        """Current X velocity (drift plus any external push), exposed in the
        asteroids' plain vx/vy style so the missile's lead targeting can
        read any target's velocity through one uniform interface."""
        return self.velocity()[0]

    @property
    def vy(self) -> float:
        """Current Y velocity (see ``vx``)."""
        return self.velocity()[1]

    def hit(self, damage: int = UFO_DAMAGE_STANDARD) -> bool:
        """Take ``damage`` points off the armor; True iff THIS hit killed it.

        Overkill is allowed to drive armor negative: nothing reads the value
        as an unsigned count (see ``lit_light_count``), and clamping here
        would throw away the information that a warhead wasted a point or two
        on a saucer that was already done.

        A hit that failed to kill still flashes: a player who cannot tell a
        ricochet from a kill learns it by dying. A hit that DID kill leaves no
        flash behind - the game state removes the saucer in the same frame, so
        today the write is invisible either way, but a wreck holding "I got hit
        and I survived" state is a lie waiting for the first caller that ever
        destroys a saucer with a delay (a death animation, a lingering hull),
        and one `if` is cheaper than discovering that.
        """
        if damage <= 0:
            return False  # a toothless "hit" must not even flash the hull
        self.armor -= damage
        if self.armor > 0:
            self.hit_flash_frames = UFO_HIT_FLASH_FRAMES
        return self.armor <= 0

    def apply_push(self, dvx: float, dvy: float) -> None:
        """Add an external shove (a gravity well dragging it in, or the
        well's collapse kick flinging it out). The accumulated push is
        clamped to UFO_MAX_PUSH_SPEED so no field can turn a saucer into
        shrapnel; the saucer's own drift is untouched."""
        self._push_vx += dvx
        self._push_vy += dvy
        pushed_speed = math.hypot(self._push_vx, self._push_vy)
        if pushed_speed > UFO_MAX_PUSH_SPEED:
            scale = UFO_MAX_PUSH_SPEED / pushed_speed
            self._push_vx *= scale
            self._push_vy *= scale

    def update(self, width: int, height: int) -> None:
        vx, vy = self.velocity()
        self.x += vx
        self.y += vy
        # Wrapped by its PAINT reach, not by self.radius. The collision circle
        # is 60 px on a 60x18 disc, so wrapping by it let the saucer sit fully
        # off the picture for up to 51 px of drift - unseeable, still shooting,
        # still lethal, and still humming (the loop keys on the saucer's
        # EXISTENCE, which is correct: the sound means "a saucer is in play",
        # not "a saucer is on screen"). See constants/ufo.py.
        self.x, self.y = wrap_around_box(self.x, self.y, UFO_WRAP_MARGIN_X,
                                         UFO_WRAP_MARGIN_Y, width, height)
        self._turn_timer -= 1
        if self._turn_timer <= 0:
            self._turn_timer = UFO_DIRECTION_CHANGE_INTERVAL
            # "Up to 30 degrees randomly left/right": magnitude AND sign
            # are random, so the deflection range is -30..+30 (spec).
            self.heading = (self.heading
                            + random.uniform(-UFO_TURN_MAX_DEGREES,
                                             UFO_TURN_MAX_DEGREES)) % 360.0
        self._fire_timer -= 1
        if self.hit_flash_frames > 0:
            self.hit_flash_frames -= 1

    def fire_toward(self, target_x: float, target_y: float,
                    width: int, height: int) -> CannonProjectile:
        """One hostile shot aimed at the craft's position via the SHORTEST
        on-screen path (the wrap-aware delta, like every collision in the
        game - a craft 5 px past the left edge is fired at from the left).

        At level 1 the shot is the player's level 1 projectile spec: the
        shooter's own velocity plus 6 px/frame along the shot, a 2x2 yellow
        block - but with only HALF the travel budget (500 px). Higher levels
        raise the speed and the budget and recolor the slug
        (see ufo_projectile_*_for_level).

        Enemy shots carry no self-immunity grace: they pass through enemy
        UFOs, so there is nothing to protect the shooter from.
        """
        dx = shortest_delta(target_x - self.x, width)
        dy = shortest_delta(target_y - self.y, height)
        rad = math.atan2(dy, dx)
        vx, vy = self.velocity()
        shot_speed = ufo_projectile_speed_for_level(self.level)
        self._fire_timer = UFO_FIRE_INTERVAL  # cadence restarts per shot
        return CannonProjectile(
            x=self.x,
            y=self.y,
            vx=vx + shot_speed * math.cos(rad),
            vy=vy + shot_speed * math.sin(rad),
            size=CANNON_PROJECTILE_SIZE,
            color=ufo_projectile_color_for_level(self.level),
            distance_limit=ufo_projectile_distance_for_level(self.level),
            grace_frames=0,
        )

    def draw(self, screen: pygame.Surface) -> None:
        cx = int(round(self.x))
        cy = int(round(self.y))
        # A surviving hit turns the whole saucer red for a few frames; the
        # outline stays white so a flashing disc still reads as a disc.
        hull = UFO_HIT_FLASH_COLOR if self.hit_flash_frames else UFO_BODY_COLOR
        dome = UFO_HIT_FLASH_COLOR if self.hit_flash_frames else UFO_DOME_COLOR

        # Flat saucer disc (body)
        body_rect = pygame.Rect(0, 0, UFO_OVAL_WIDTH, UFO_OVAL_HEIGHT)
        body_rect.center = (cx, cy)
        pygame.draw.ellipse(screen, hull, body_rect)
        pygame.draw.ellipse(screen, WHITE, body_rect, width=UFO_OUTLINE_WIDTH)

        # Dome sitting on top of the disc
        dome_rect = pygame.Rect(0, 0, UFO_DOME_WIDTH, UFO_DOME_HEIGHT)
        dome_rect.centerx = cx
        dome_rect.bottom = cy + 4  # overlap disc center by 4 px
        pygame.draw.ellipse(screen, dome, dome_rect)
        pygame.draw.ellipse(screen, WHITE, dome_rect, width=UFO_OUTLINE_WIDTH)

        # Colored lights evenly spaced around the disc rim. The rim lights are
        # the armor gauge (see ``lit_light_count``), so the far side of the rim
        # is what goes dark first - and the light COLORS stay index-fixed, so
        # a damaged saucer is dimmer rather than differently colored.
        lit = self.lit_light_count
        for i in range(UFO_LIGHT_COUNT):
            angle = (i / UFO_LIGHT_COUNT) * 2 * math.pi
            lx = cx + int((UFO_OVAL_WIDTH / 2 - UFO_LIGHT_RADIUS) * math.cos(angle))
            ly = cy + int((UFO_OVAL_HEIGHT / 2 - 2) * math.sin(angle))
            color = (UFO_LIGHT_COLORS[i % len(UFO_LIGHT_COLORS)]
                     if i < lit else UFO_LIGHT_DEAD_COLOR)
            pygame.draw.circle(screen, color, (lx, ly), UFO_LIGHT_RADIUS)


def player_hits_ufo(craft: PlayerCraft, ufo: UFO,
                    width: int, height: int) -> bool:
    """Wrap-aware circle-circle test: the craft's PLAYER_RADIUS circle vs.
    the saucer's UFO_RADIUS circle (see constants/player.py and
    constants/ufo.py for the current numbers; neither matches the 20/30 px
    pair the original spec named)."""
    return (torus_distance(craft.x, craft.y, ufo.x, ufo.y, width, height)
            <= PLAYER_RADIUS + ufo.radius)


def spawn_ufo(width: int, height: int, ship_position: tuple,
              level: int = 1) -> UFO:
    """A random-heading saucer of the given LEVEL at a random screen position
    at least CRAFT_SPAWN_SAFE_DISTANCE from the craft (spec: Enemy UFOs).

    ``level`` fixes the saucer's armor, drift speed and shot quality for its
    whole life (issue #3), so the game state hands over the level the saucer
    appears on and never has to revisit it. Level 1 is the default so a
    caller with no level in hand (a debug spawn, a test) gets the spec's
    original saucer.

    Uses the wrap-aware (torus) distance so a craft near an edge is handled
    correctly. If a packed screen leaves no open spot, falls back to any
    screen corner - the same last-resort behavior as the level asteroid
    spawner (spec: Asteroids)."""
    ship_x, ship_y = ship_position
    for _ in range(UFO_SPAWN_ATTEMPTS):
        x = random.uniform(0.0, width)
        y = random.uniform(0.0, height)
        if (torus_distance(x, y, ship_x, ship_y, width, height)
                >= CRAFT_SPAWN_SAFE_DISTANCE):
            return UFO(x, y, random.uniform(0.0, 360.0), level=level)
    corner = random.choice(((0, 0), (width, 0), (0, height), (width, height)))
    return UFO(corner[0], corner[1], random.uniform(0.0, 360.0), level=level)
