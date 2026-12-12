"""Position helpers shared by every wrapping entity.

Asteroids, the player craft, cannon projectiles, powerups, and UFOs all
wrap the screen; the modulo math lives in exactly one place, and the two
entry points below are one rule - "re-enter once nothing is left on screen"
- read two ways: a single radius, or a per-axis paint reach. (Cosmetic
particles deliberately do NOT wrap - they die within seconds of the event
that spawns them, so wrap support would be spend without benefit.)
"""

import math


def wrap_around(x: float, y: float, radius: float,
                width: int, height: int) -> tuple:
    """Wrap a point so its bounding circle re-enters from the opposite edge
    as soon as it is fully off-screen.

    Modulo math (rather than a pair of if/else checks) stays correct even
    when a window resize - or returning from full screen - leaves the point
    far outside the new bounds. Every entity calls this once per frame, so
    the spec's "forced re-wrap right after a resize" happens on the very
    next frame with no dedicated resize handler.
    """
    return (
        (x + radius) % (width + 2 * radius) - radius,
        (y + radius) % (height + 2 * radius) - radius,
    )


def wrap_around_box(x: float, y: float, margin_x: float, margin_y: float,
                    width: int, height: int) -> tuple:
    """Per-axis variant of ``wrap_around`` for entities that are not circles.

    Same rule as ``wrap_around`` - re-enter on the far side only once the
    entity has nothing left on screen - but the two axes get their own margin,
    because a drawn sprite is rarely round. A saucer is a 60x18 disc with a
    dome, so one margin cannot describe both of its axes.

    The margins here are the entity's PAINT reach, which is a different number
    from its collision radius, and keeping them apart is the entire point of
    this function: wrapping a saucer by its 60 px hitbox leaves a 30 px band
    where it is fully rendered as nothing. Collisions stay circle-based (see
    ``wrapped_circle_hits_box``); only the re-entry point moves closer to the
    edge.
    """
    return (
        (x + margin_x) % (width + 2 * margin_x) - margin_x,
        (y + margin_y) % (height + 2 * margin_y) - margin_y,
    )


def shortest_delta(delta: float, extent: float) -> float:
    """Signed SHORTEST offset from one point to another ``delta`` units apart
    along a wrapping axis of size ``extent``.

    The band is (-extent/2, +extent/2]: an exact tie (the two points are
    precisely half an axis apart) resolves to the POSITIVE side, so -extent/2
    folds to +extent/2 and is never returned as -extent/2. Callers measure
    magnitudes, so the sign of a perfect tie is inert - but it is the
    behaviour, and the tests pin it.

    Collision detection must respect screen wrap (spec), so every cross-object
    distance is measured through this fold first.
    """
    delta = delta % extent
    if delta > extent / 2:
        delta -= extent
    return delta


def torus_distance(x1: float, y1: float, x2: float, y2: float,
                   width: int, height: int) -> float:
    """Center-to-center distance between two points on the wrapped screen.

    Each axis folds across the wrap first, so a craft 5 px from the left
    edge is correctly seen as close to an object 5 px from the right edge.
    """
    dx = abs(shortest_delta(x1 - x2, width))
    dy = abs(shortest_delta(y1 - y2, height))
    return math.hypot(dx, dy)


def wrapped_circle_hits_box(cx: float, cy: float, radius: float,
                            box_x: float, box_y: float,
                            half_w: float, half_h: float,
                            width: int, height: int) -> bool:
    """Wrap-aware circle vs. axis-aligned box test.

    The classic test: distance from the circle center to the nearest box point
    (the clamped delta vector), with each axis folded across the wrap first.

    The half-extents are entirely the CALLER's business - this function takes
    the box it is handed and never assumes it matches a sprite. Worth knowing
    before reading a call site: ``CannonProjectile.hits_circle`` passes
    ``octo_size`` (8x the drawn square), so a hit here does not mean the
    pictures touched.
    """
    dx = shortest_delta(box_x - cx, width)
    dy = shortest_delta(box_y - cy, height)
    nearest_x = max(-half_w, min(half_w, dx))
    nearest_y = max(-half_h, min(half_h, dy))
    return (dx - nearest_x) ** 2 + (dy - nearest_y) ** 2 <= radius ** 2
