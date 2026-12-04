"""The gravity-well passes: the fifth weapon's whole trick.

Two passes, called from ``GameState.update`` in the frame order the game
documents:

  * ``apply_pull`` - step 2, immediately after everything has moved: every
    live well bends the field, and only velocities change, so the curve shows
    up on the NEXT frame;
  * ``resolve_contacts`` - step 8: the crush cores consume whatever reached
    them, and every well whose lifetime ran out collapses (inward flash, a ring
    of its own colour, and an outward eviction kick).

What the ENTITY owns - its geometry, its lifetime clock, and the pull/push
deltas themselves - is documented in ``entities/gravity_well.py``. Who gets
pulled, what a core eats, and whether the craft survives any of it is
arbitration, so it lives here and reaches the world only through
``GameField``.

Drops (powerup icons and fuel pods) joined the pulled-and-eaten list with
issue #12; the one clause of that ticket this pass does NOT implement is
"ignore the grace period", and ``_drops_in_play`` says why.
"""

import math

from superasteroids.constants import (
    GRAVITY_WELL_FRIENDLY_FIRE_MESSAGE,
    GRAVITY_WELL_MAX_PULLED_SPEED,
    PLAYER_MAX_SPEED,
    PLAYER_RADIUS,
)
from superasteroids.effects.particles import (spawn_gravity_well_collapse,
                                              spawn_gravity_well_infall)
from superasteroids.position_utils import shortest_delta, torus_distance
from superasteroids.sound import SFX_GRAVITY_WELL_COLLAPSED


def _add_velocity_and_clamp(obj, dvx: float, dvy: float,
                            max_speed: float) -> None:
    """Add one gravity field's nudge to an object's velocity, then cap the
    result.

    The cap deliberately never BRAKES anything: a high-level asteroid is
    already moving faster than the field's ceiling, and a well's job is to
    bend trajectories, not to impose a speed limit on the whole world. So the
    ceiling is "whatever the object already had, or ``max_speed``, whichever
    is larger" - which keeps the craft inside its own 8 px/frame law (spec:
    Ship physics) while letting a long-lived level-5 well actually reel in a
    rock over hundreds of frames instead of giving it one polite nudge.
    """
    speed_before = math.hypot(obj.vx, obj.vy)
    obj.vx += dvx
    obj.vy += dvy
    ceiling = max(speed_before, max_speed)
    speed_after = math.hypot(obj.vx, obj.vy)
    if speed_after > ceiling:
        scale = ceiling / speed_after
        obj.vx *= scale
        obj.vy *= scale


def apply_pull(field, width: int, height: int) -> None:
    """Every live well bends the field - the fifth weapon's whole trick.

    Asteroids, mines, UFOs and the craft gain velocity toward the core while
    they are inside the field. The change is velocity-only, so the visible
    motion (and therefore the crush-core contact) lands on the NEXT frame: the
    pull reads as a curve, not a teleport.

    Exempt on purpose: projectiles (bending one would falsify the cumulative
    travel distance the spec counts) and the two drop kinds INSIDE their grace
    window (``_drops_in_play``). Out of grace, an icon or a pod is just another
    drifting hazard and the field bends it like a rock (issue #12). Homing
    missiles are NOT exempt - the spec singles them out ("not immune to gravity
    well pull"), and a weapon that steers by velocity is exactly the kind of
    thing a singularity should be able to ruin.

    The craft feels it too - scaled down and floored by the entity's
    ``craft_pull_toward`` so a well is a threat you fight against rather than a
    vacuum you cannot argue with - but from only ONE well at a time (see
    ``_pull_craft_toward_wells``).
    """
    # Read once for the whole frame: the pull mutates nothing, and wells are
    # uncapped at power 4+ (constants/gravity_wells.py), so asking the field to
    # concatenate its two drop lists per well would be pure churn.
    drops = _drops_in_play(field)
    for well in field.wells:
        for asteroid in field.asteroids:
            _well_pulls(well, asteroid, asteroid.radius,
                        GRAVITY_WELL_MAX_PULLED_SPEED, width, height)
        for mine in field.mines:
            _well_pulls(well, mine, mine.radius,
                        GRAVITY_WELL_MAX_PULLED_SPEED, width, height)
        for ufo in field.ufos:
            # A UFO has no velocity of its own (it drifts at the spec's
            # constant 2 px/frame), so the field pushes it instead.
            if well.within_pull_radius(ufo.x, ufo.y, ufo.radius,
                                       width, height):
                ufo.apply_push(*well.pull_toward(ufo.x, ufo.y,
                                                 width, height))
        for missile in field.missiles:
            # "Homing missiles are not immune to gravity well pull!" -
            # and they clamp at the CRAFT's top speed rather than the
            # pulled-hazard ceiling, because a rocket's own flight law is
            # the ship's (constants/missiles.py).
            _well_pulls(well, missile, missile.radius,
                        PLAYER_MAX_SPEED, width, height)
        if well.infall_due:
            # Specks falling into the core: the field itself is invisible by
            # design, so without these the pull looks like random drift and the
            # weapon looks broken rather than strange.
            field.particles.extend(spawn_gravity_well_infall(well))
        for drop in drops:
            # Issue #12: an exposed pickup falls in like everything else, at
            # the pulled-hazard ceiling - a drop's flight law is drift with no
            # friction, exactly like a rock's.
            _well_pulls(well, drop, drop.radius,
                        GRAVITY_WELL_MAX_PULLED_SPEED, width, height)
    _pull_craft_toward_wells(field, width, height)


def _drops_in_play(field) -> list:
    """The drops this pass may lawfully bend, eat or evict: the icons and pods
    whose ``POWERUP_GRACE`` is SPENT.

    Issue #12 asked for drops to obey "the same attraction and destruction
    rules as asteroids and UFOs", and they do - but not this ticket's "ignore
    the grace period!", for two reasons.

    The first is arithmetic the ticket could not have seen: the crush core
    grinds rocks with ``apply_asteroid_impact``, and that verb rolls the
    powerup drop at the WRECK'S POSITION (``states/field.py``) - the dead
    rock's centre, which is inside the crush ring whenever the eaten rock
    was small (contact reaches one rock radius past the core). Ignoring
    grace would therefore mint an icon and vaporise it in the SAME frame on
    every meal the drop roll blesses: a loot incinerator wired into the
    weapon's normal operation, making a sound for a pickup nobody ever saw.

    The second is that grace has to cover the PULL as well as the core, or it
    is decoration. A level-5 well's pull radius is 300 px and the field tops
    out at 9 px/frame, so an icon born at the rim is on the core long before
    its 90 frames are up; pulling a grace-immune drop would deliver it to
    the kill zone exactly when it becomes killable. Exempt from both, an
    icon gets a real 90-frame window in which the craft can still reach it
    (collection ignores grace always - ``drops.collect_drops``), and a well
    becomes the hardest place to land a pickup rather than a place where
    pickups cannot exist.

    The saucer theft in ``drops.steal_drops`` stays the game's one
    grace-ignoring destroyer, which keeps that exception countable at one.
    """
    return [drop for drop in field.drops if not drop.in_grace]


def _pull_craft_toward_wells(field, width: int, height: int) -> None:
    """The craft only ever feels the NEAREST well's field.

    Fields genuinely stack for everything else in the world - six wells really
    do bend a rock six times harder, and that stacking is a large part of why
    the high power levels are the overpowered ones. It must NOT stack on the
    player: overlapping pulls compound past what the craft's 0.3 px/frame^2 of
    thrust can answer, which would turn the weapon from a tool into a
    punishment for pressing the button twice. The crush cores still all count -
    standing between two wells is still lethal, it just does not vacuum you in.
    """
    if field.craft_is_immune_to_own_wells():
        return  # the power-5 perk: a caster's own wells let them alone
    nearest = None
    nearest_distance = None
    for well in field.wells:
        if not well.within_pull_radius(field.craft.x, field.craft.y,
                                       PLAYER_RADIUS, width, height):
            continue
        distance = torus_distance(field.craft.x, field.craft.y,
                                  well.x, well.y, width, height)
        if nearest_distance is None or distance < nearest_distance:
            nearest, nearest_distance = well, distance
    if nearest is None:
        return
    dvx, dvy = nearest.craft_pull_toward(field.craft.x, field.craft.y,
                                         width, height)
    _add_velocity_and_clamp(field.craft, dvx, dvy, PLAYER_MAX_SPEED)


def _well_pulls(well, target, target_radius: float, max_speed: float,
                width: int, height: int) -> None:
    """One inward nudge on anything that carries its own velocity."""
    if not well.within_pull_radius(target.x, target.y, target_radius,
                                   width, height):
        return
    dvx, dvy = well.pull_toward(target.x, target.y, width, height)
    _add_velocity_and_clamp(target, dvx, dvy, max_speed)


def resolve_contacts(field, width: int, height: int) -> bool:
    """Crush-core arbitration, then the collapse of every expired well.
    Returns False iff the craft was crushed (Game Over already requested).

    The craft is checked FIRST and the frame aborts on the crush, as the mine
    and mine-burst passes do: once the player is dead, eating the rest of the
    field is pointless.

    What the core consumes:
      - asteroid: destroyed OUTRIGHT (no split). A well grinds, it does not
        mulch - and splitting inside the field would just feed the core a
        dozen more rocks a frame later;
      - UFO: destroyed (same cue as any other destruction);
      - mine: detonated, so a well is a chain-reaction trigger. The burst shots
        join the list the very next pass arbitrates;
      - homing missile: shot down - the event horizon swallows it and the well
        is unaffected (spec: Homing Missiles);
      - drop (icon or pod): consumed, no score and no impact event, through the
        same ``destroy_drop`` verb every other drop destroyer uses.

    The well is checked against the world lists in this order, and the drops
    deliberately come LAST: a rock ground this frame has by then already minted
    its loot on the core, and reading ``field.drops`` afterwards means that
    newborn is in the list this frame - protected by the grace rule in
    ``_drops_in_play``, which is exactly what it is there for.
    """
    shield = field.raised_shield()
    self_immune = field.craft_is_immune_to_own_wells()
    for well in list(field.wells):
        if (not self_immune
                and well.touching(field.craft.x, field.craft.y,
                                  PLAYER_RADIUS, width, height)):
            if shield:
                # The ring holds (spec: nothing penetrates it) and the craft is
                # thrown off the core with the usual bounce rules, the well's
                # core radius standing in for the impacting rock's.
                dx = shortest_delta(field.craft.x - well.x, width)
                dy = shortest_delta(field.craft.y - well.y, height)
                field.craft.bounce(
                    dx, dy,
                    well.core_radius / shield.bounce_divisor)
            else:
                field.game_over(GRAVITY_WELL_FRIENDLY_FIRE_MESSAGE)
                return False
        for asteroid in list(field.asteroids):
            if well.touching(asteroid.x, asteroid.y, asteroid.radius,
                             width, height):
                field.asteroids.remove(asteroid)
                field.asteroids.extend(field.apply_asteroid_impact(
                    asteroid, score=True, destroy_outright=True,
                    impact_point=(well.x, well.y)))
        for ufo in list(field.ufos):
            if well.touching(ufo.x, ufo.y, ufo.radius, width, height):
                # NOT damage: the core consumes anything that reaches it, armor
                # and all. Issue #3's armor is a WEAPON-damage model, so this
                # stays the one destruction path that calls
                # GameField.destroy_ufo directly (everything else goes through
                # GameField.damage_ufo).
                field.destroy_ufo(ufo)
        for mine in list(field.mines):
            if well.touching(mine.x, mine.y, mine.radius, width, height):
                field.mine_projectiles.extend(field.detonate_mine(mine))
        for missile in list(field.missiles):
            if well.touching(missile.x, missile.y, missile.radius,
                             width, height):
                # The event horizon eats the rocket and is itself unaffected
                # (spec: Homing Missiles) - the one shoot-down in the game the
                # player cannot argue with, since they cannot shoot the well
                # back.
                field.destroy_missile(missile)
        for drop in _drops_in_play(field):
            if well.touching(drop.x, drop.y, drop.radius, width, height):
                # Read fresh per well, so the verb mutating the backing lists
                # mid-loop cannot skip a survivor. Note there is no score and
                # no impact event here: the well eats the pickup, it does not
                # "hit" anything, and the player's hit rate must not move.
                field.destroy_drop(drop)
        if well.expired:
            _collapse_gravity_well(field, well, width, height)
    return True


def _collapse_gravity_well(field, well, width: int, height: int) -> None:
    """A well's lifetime runs out: it flashes, bursts its own color outward,
    and evicts everything still inside the field.

    The ValueError guard matters for the same reason it does for mines: several
    passes can reach the same object in one frame, and a well must never
    collapse (and never make noise) twice.
    """
    try:
        field.wells.remove(well)
    except ValueError:
        return  # already collapsed this frame
    field.play(SFX_GRAVITY_WELL_COLLAPSED)
    field.particles.extend(spawn_gravity_well_collapse(well))
    _evict_gravity_well(field, well, width, height)


def _evict_gravity_well(field, well, width: int, height: int) -> None:
    """The collapse kick: everything still inside the field is shoved straight
    OUTWARD, linearly fading to nothing at the rim.

    Always away from the core, so the collapse can never be the thing that
    kills the player - it is the signal that the field let go, and a free shove
    clear of a well that has just finished chewing through the board. The craft
    gets it too (the shield is irrelevant here)."""
    for asteroid in field.asteroids:
        _well_kicks(well, asteroid, asteroid.radius,
                    GRAVITY_WELL_MAX_PULLED_SPEED, width, height)
    for mine in field.mines:
        _well_kicks(well, mine, mine.radius,
                    GRAVITY_WELL_MAX_PULLED_SPEED, width, height)
    for ufo in field.ufos:
        if well.within_pull_radius(ufo.x, ufo.y, ufo.radius,
                                   width, height):
            ufo.apply_push(*well.push_away(ufo.x, ufo.y, width, height))
    for drop in _drops_in_play(field):
        # Only the drops the field actually captured. A grace-protected icon
        # was never pulled, so releasing it would be a free fling - and drops
        # have no friction, so that unearned speed is permanent.
        _well_kicks(well, drop, drop.radius,
                    GRAVITY_WELL_MAX_PULLED_SPEED, width, height)
    _well_kicks(well, field.craft, PLAYER_RADIUS, PLAYER_MAX_SPEED,
                width, height)


def _well_kicks(well, target, target_radius: float, max_speed: float,
                width: int, height: int) -> None:
    """One outward nudge on anything that carries its own velocity."""
    if not well.within_pull_radius(target.x, target.y, target_radius,
                                   width, height):
        return
    dvx, dvy = well.push_away(target.x, target.y, width, height)
    _add_velocity_and_clamp(target, dvx, dvy, max_speed)
