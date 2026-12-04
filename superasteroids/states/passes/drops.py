"""How a drop leaves play: collected, shot, or stolen.

Three passes for frame steps 12, 13 and 14 - all three are about the same
object's exit, and the order between them is the spec's: the craft collects
first (a pickup is collectable even during its own grace period, which is the
whole reason the other two passes have to check grace at all), then a drifting
out-of-grace icon or pod touching a rock is destroyed while the rock takes the
normal impact, then a saucer "steals" anything it touches.

The steal is the odd one: it is the only destroyer in the game that ignores a
drop's grace, and the saucer is UNaffected by the theft - no damage, no bounce,
no split. Both kinds of drop are the same shape to these passes
(`GameField.drops` is the concatenation), which is deliberate: fuel pods share
the icons' rules (spec: Fuel), and the only difference is what a collection
does - grow the arsenal, or top the tank up. Those rules live in
``weapons/arsenal.py`` and ``entities/player.py``; the destruction cue and the
impact event are ``GameField`` verbs.

One exit is not in this file: a gravity well's crush core consumes an
out-of-grace drop too (issue #12), and that rule sits with the rest of the
well's arbitration in ``states/passes/gravity_wells.py`` - a drop cannot
dodge the field by being a drop. It still leaves through the same
``destroy_drop`` verb.
"""

from superasteroids.constants import (
    FUEL_POD_PICKUP,
    PLAYER_RADIUS,
)
from superasteroids.position_utils import torus_distance
from superasteroids.sound import SFX_POWERUP_COLLECTED


def collect_drops(field, width: int, height: int) -> None:
    """The craft may collect powerup icons AND fuel pods ANY time -
    even during their grace period (spec: Powerups / Fuel).

    An icon GROWS THE ARSENAL (issue #2): a type the craft already owns is
    boosted in its own slot, a new type joins at power 1 in its own slot,
    and either way the icon's weapon goes in hand. Nothing else is ever
    thrown away, which is the point - an icon you landed on by accident can
    no longer cost you a level-5 cannon. Pods add FUEL_POD_PICKUP to the
    tank (capped at FUEL_MAX). Neither kind has a cap, so several can be
    collected in one frame (each is applied, so the LAST one is what ends up
    in hand; the cue plays per pickup - pygame simply re-fires the channel).

    An icon that draws a weapon the craft was NOT holding also says that
    weapon's name, ON TOP of the collection cue (two sounds - the icon is the
    event, the spoken name is the information - and neither replaces the
    other). That announcement is ``GameField.acquire_weapon``'s, so the only
    mute pickup left is an icon of the weapon already in hand: a boost is not
    a switch.
    """
    powerup_survivors = []
    for powerup in field.powerups:
        if powerup.overlaps_circle(field.craft.x, field.craft.y,
                                   PLAYER_RADIUS, width, height):
            # All of the pickup's weapon rules (boost in place vs. fill an
            # empty slot, draw what just landed, and voice a real switch) live
            # behind the field verb, on the arsenal that owns them. The pickup
            # cue is this pass's own and stays here: the verb adds a name, it
            # never swallows the bang.
            field.acquire_weapon(powerup.weapon_name)
            field.play(SFX_POWERUP_COLLECTED)
        else:
            powerup_survivors.append(powerup)
    field.powerups = powerup_survivors
    pod_survivors = []
    for pod in field.fuel_pods:
        if pod.overlaps_circle(field.craft.x, field.craft.y,
                               PLAYER_RADIUS, width, height):
            # sfx/README: the pickup cue covers fuel pods too.
            field.craft.add_fuel(FUEL_POD_PICKUP)
            field.play(SFX_POWERUP_COLLECTED)
        else:
            pod_survivors.append(pod)
    field.fuel_pods = pod_survivors


def resolve_asteroid_hits(field, width: int, height: int) -> None:
    """A drifting out-of-grace icon or fuel pod touching an asteroid is
    destroyed, and the asteroid splits/destroys per the normal impact
    rules - without scoring the player (spec: Powerups / Fuel /
    Scoring). Each drop and rock is consumed at most once per frame."""
    consumed_drops: set = set()
    # Rock id -> the drop position that hit it (the debris origin).
    impacted_rocks: dict = {}
    for drop in field.drops:
        if drop.in_grace:
            continue
        for asteroid in field.asteroids:
            if id(asteroid) in impacted_rocks:
                continue
            if drop.overlaps_circle(asteroid.x, asteroid.y,
                                    asteroid.radius, width, height):
                consumed_drops.add(id(drop))
                impacted_rocks[id(asteroid)] = (drop.x, drop.y)
                break  # one rock per drop per frame
    # A second FRESH snapshot: GameField.destroy_drop mutates the backing
    # lists, and the first concatenation is stale by now.
    for drop in field.drops:
        if id(drop) in consumed_drops:
            field.destroy_drop(drop)
    # Iterate a SNAPSHOT: the loop body rebuilds field.asteroids, and
    # removing elements from a list mid-iteration would skip the rock
    # sitting right after each removed one.
    for asteroid in list(field.asteroids):
        if id(asteroid) in impacted_rocks:
            field.asteroids.remove(asteroid)
            field.asteroids.extend(field.apply_asteroid_impact(
                asteroid, score=False, destroy_outright=False,
                impact_point=impacted_rocks[id(asteroid)]))


def steal_drops(field, width: int, height: int) -> None:
    """A UFO "steals" a powerup icon or fuel pod on contact: the drop
    is removed from play, the UFO is UNaffected (no split, no damage,
    no bounce), and - unlike every other destroyer in the game - this
    works even during the drop's grace period (spec: Enemy UFOs /
    Fuel - pods share the icons' rules)."""
    for ufo in field.ufos:
        # field.drops is a fresh concatenation, so destroy_drop mutating
        # either backing list is safe mid-iteration.
        for drop in field.drops:
            if (torus_distance(ufo.x, ufo.y, drop.x, drop.y,
                               width, height)
                    <= ufo.radius + drop.radius):
                field.destroy_drop(drop)
