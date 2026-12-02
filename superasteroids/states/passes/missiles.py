"""The homing-missile pass: a warhead takes whatever it hits with it.

Frame step 5. The lock work - who hunts what, which rock a loose rocket
re-acquires - happens on the MOVEMENT step in the kernel, because a lock is
weapon state, not a collision; this pass only spends the rocket.

The order is the specification: asteroid (destroyed outright - a warhead does
not mulch, it deletes, which is the one impact that scores a "Hit"), saucer
(heavy armor, rocket spent either way, and no "Hit" - the stat counts rocks),
out-of-grace drop, the owner's own raised ring (the missile dies, the ring
never does), then the craft, gated by the 30-frame launch grace and, at power
5, by the owner's immunity. Mines and gravity-well cores shoot rockets down
too, but that arbitration belongs to `mines` and `gravity_wells`: whoever owns
the object owns the kill.

Fuel state changes NOTHING here - a spent, coasting missile is exactly as
armed as a burning one, so there is deliberately no fuel check in this pass.
Gating an impact on a dry tank would be a live warhead going on strike.
"""

from superasteroids.constants import (
    FRIENDLY_FIRE_MESSAGE,
    PLAYER_RADIUS,
    UFO_DAMAGE_HEAVY,
)


def resolve_hits(field, width: int, height: int) -> bool:
    """Homing missiles vs. the world (spec: Homing Missiles). Returns
    False iff a missile caught its own craft (GameOver already triggered).

    A missile takes whatever it hits with it, and rocks skip the split
    rules entirely: a warhead does not mulch an asteroid, it deletes it
    (which also means a missile can clear a field no cannon can be
    bothered with). Arbitration order: asteroid (destroy outright, the
    one impact kind that scores a "Hit"), saucer (heavy armor damage, the
    rocket spent either way, NO "Hit" - the stat counts asteroids only),
    out-of-grace drop (destroy, no "Hit"),
    the player's own raised shield (the missile dies, the ring does not),
    then the craft - gated by the 30-frame launch grace and, at power 5,
    by the owner's immunity.

    Mines and gravity-well cores also shoot missiles down; they are
    arbitrated in their own passes below, which is also where a missile
    that hits a mine hands over the resulting burst.

    Fuel state changes NOTHING here: a spent, coasting missile is exactly
    as armed as a burning one - its warhead is live until impact, and a
    fuel pod it clips is destroyed rather than consumed (spec: Homing
    Missile Enhancements - Fuel limit). So there is deliberately no
    fuel check in this pass: gating an impact on a dry tank would be a
    live missile's warhead quietly going on strike.
    """
    shield = field.raised_shield()
    owner_immune = field.craft_is_immune_to_own_missiles()
    for missile in list(field.missiles):
        asteroid = next(
            (a for a in field.asteroids
             if missile.touching(a.x, a.y, a.radius, width, height)),
            None,
        )
        if asteroid is not None:
            # Debris bursts from the missile's own position: the contact.
            field.asteroids.remove(asteroid)
            field.asteroids.extend(field.apply_asteroid_impact(
                asteroid, score=True, destroy_outright=True,
                impact_point=(missile.x, missile.y)))
            field.destroy_missile(missile)
            continue
        ufo = next(
            (u for u in field.ufos
             if missile.touching(u.x, u.y, u.radius, width, height)),
            None,
        )
        if ufo is not None:
            # A warhead is the heavy case: it deletes asteroids outright,
            # so it takes UFO_DAMAGE_HEAVY off a saucer's armor (issue #3).
            # A tough saucer survives the rocket and the missile is spent
            # on it - the mutual trade the player paid the fuel for. No
            # "Hit" either way (the stat counts asteroids only).
            field.damage_ufo(ufo, UFO_DAMAGE_HEAVY)
            field.destroy_missile(missile)
            continue
        drop = next(
            (p for p in field.drops
             if not p.in_grace
             and missile.touching(p.x, p.y, p.radius, width, height)),
            None,
        )
        if drop is not None:
            # Out of grace only: a fresh icon is still immortal, and the
            # missile flies on through it looking for a real target.
            field.destroy_drop(drop)
            field.destroy_missile(missile)
            continue
        if (shield
                and missile.touching(field.craft.x, field.craft.y,
                                     shield.shield_radius,
                                     width, height)):
            # The player's own ring shoots it down at any power level.
            # Nothing bounces: a rocket arrives, it does not ram, and the
            # shield is the one thing in this pass that is never consumed.
            field.destroy_missile(missile)
            continue
        if (not missile.in_grace
                and not owner_immune
                and missile.touching(field.craft.x, field.craft.y,
                                     PLAYER_RADIUS, width, height)):
            field.game_over(FRIENDLY_FIRE_MESSAGE)
            return False
    return True
