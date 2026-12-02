"""The homing-missile pass: a warhead takes whatever it hits with it.

Two passes, in frame order.

``reacquire_lost_locks`` runs on the MOVEMENT step (1): a rocket keeps its
lock until the object it chases leaves play, and then re-acquires the
nearest one nobody has claimed yet. It lives here rather than in the kernel
for the same reason the collisions do - nothing about a lock needs the phase
machine, and the ranking rule belongs next to the warhead rule.

``resolve_hits`` runs at step 5 and spends the rocket.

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
from superasteroids.entities.missile import rank_targets_by_distance


def reacquire_lost_locks(field, width: int, height: int) -> None:
    """Give every lock-less missile something to hunt (step 1).

    Locks are ranked by wrap-aware distance from the CRAFT: the spec defines
    the launch lock as "the nearest asteroid or UFO to the player craft", and
    a re-lock uses the same anchor so the two rules can never disagree about
    which rock is "next nearest".

    Missiles that come loose in the SAME frame claim DIFFERENT targets while
    different targets exist. That one rule is what makes a power-3 salvo take
    "the nearest and the next-nearest" without the weapon ever seeing an
    asteroid list - and what lets two missiles share a target only when the
    field has nothing else to hand them (spec).
    """
    unlocked = [m for m in field.missiles
                if not _target_still_in_play(field, m.target)]
    if not unlocked:
        return
    ranked = rank_targets_by_distance(
        field.craft.x, field.craft.y,
        list(field.asteroids) + list(field.ufos), width, height)
    claimed: set = set()
    for missile in unlocked:
        target = _claim_nearest_free(ranked, claimed)
        if target is None and ranked:
            # Every object left is already somebody's target: share the
            # nearest rather than send a missile off with no lock at all
            # (spec: two rockets "may lock onto the same object if there
            # is only one asteroid or UFO in play").
            target = ranked[0]
        missile.lock_onto(target)
        if target is not None:
            claimed.add(id(target))


def _target_still_in_play(field, target) -> bool:
    """Is a missile's lock still a live asteroid or saucer?

    Identity, not equality: a rock that was destroyed and replaced by a
    split child of the same size and color is a DIFFERENT object, and a
    missile should re-acquire rather than chase a ghost.
    """
    if target is None:
        return False
    return (any(target is asteroid for asteroid in field.asteroids)
            or any(target is ufo for ufo in field.ufos))


def _claim_nearest_free(ranked: list, claimed: set):
    """The nearest target in a ranked list that nobody has claimed yet, or
    None if the field is empty.

    When EVERY object in play is already spoken for, this still returns None
    rather than falling back to the nearest claimed one - and the caller then
    has to decide. This module does fall back (two missiles may share the last
    rock standing, because a missile with no lock is just a firework), and it
    does that in the one place that documents the rule.
    """
    for candidate in ranked:
        if id(candidate) not in claimed:
            return candidate
    return None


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
