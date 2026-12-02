"""The tesla-arc pass: the bolt strikes on the frame it lands.

ONE public pass. Unlike every other subsystem here, the arc does not
travel into anything - the collision is not a contact to be noticed but a
strike to be DELIVERED, the instant the bolt exists. So this pass does
what the movement-then-collision split usually keeps apart: it ranks the
hazards (nearest to the bolt's anchor first, reusing the missiles'
wrap-aware ranking because "nearest object to a point" is one rule, not
two), deals the damage through the field verbs, tells the bolt what it
hit (so its drawing tracks its victims), and sweeps the spent light show
when its lifetime is up.

Two rules this module owns and the weapon does not:

  * a hazard is struck by at most ONE bolt per frame (the claimed set),
    and so is the debris its own split just spawned - the children are
    claimed the moment they exist, because a second bolt lightning-riding
    a rock's newborn child to generation three IN ONE FRAME is the same
    double-dip wearing a party hat;
  * the bolt can never end the game (it only damages rocks and saucers),
    which is why the verdict is ``None`` and the frame order may ignore
    the return value.

The damage itself is all existing verbs: ``apply_asteroid_impact`` (with
the bolt's own split-bypass perk, the laser/shield shape) and
``damage_ufo`` with the warhead-tier heavy hit (the missiles' precedent).
Saucer kills pay their own payout inside ``destroy_ufo`` and score nothing
for the "Hit" stat - the stat counts rocks.
"""

from superasteroids.constants import UFO_DAMAGE_HEAVY
from superasteroids.entities.missile import rank_targets_by_distance


def resolve_arcs(field, width: int, height: int) -> None:
    """Fire every unspent bolt at the hazards nearest its anchor (step 5).

    Unspent means "cast on this frame" in practice - the kernel ticks and
    draws bolts, but only this pass fires them, once - so the strike lands
    one update after the press, in the frame slot right after the player
    weapons'. A hazard already claimed by an earlier bolt this frame is
    skipped (see the module docstring); a bolt with fewer hazards than its
    budget simply strikes fewer, it never pads the count.
    """
    claimed: set = set()
    for arc in field.arcs:
        if arc.spent:
            continue
        targets = _free_targets_for(field, arc, claimed, width, height)
        claimed.update(id(target) for target in targets)
        for target in targets:
            # A split's children are hazards the moment they exist, and
            # they inherit their parent's claim (see the module docstring).
            claimed.update(id(child)
                           for child in _strike(field, arc, target))
        # fire_at LAST: the bolt's drawing reads the victims' live
        # positions, and a split parent is fine to keep pointing at.
        arc.fire_at(targets)
    field.arcs = [arc for arc in field.arcs if not arc.expired]


def _free_targets_for(field, arc, claimed: set, width: int, height: int):
    """The nearest ``arc.zap_budget`` hazards to the bolt's anchor that no
    earlier bolt has claimed.

    Ranking from the ANCHOR rather than the craft: the two coincide on the
    cast frame (the bolt spawns on the ship), and after that the bolt is
    an object with its own place in the world - the same reasoning that
    gives a well its own pull anchor.
    """
    hazards = list(field.asteroids) + list(field.ufos)
    ranked = rank_targets_by_distance(arc.x, arc.y, hazards, width, height)
    free = [target for target in ranked if id(target) not in claimed]
    return free[:arc.zap_budget]


def _strike(field, arc, target) -> list:
    """Deliver one bolt's damage to one hazard, through the shared verbs.

    Returns whatever NEW hazards the strike spawned (a split's children),
    which the caller claims for the frame. Nothing else spawns here: a
    saucer's death pays out drops, not things the tesla pass could bite.

    Rocks and saucers are told apart by IDENTITY, not duck-typing: the
    pass owns both lists and can ask them directly which kind of thing it
    is deleting (a fake rock and a fake saucer both carry x/y/radius, so
    hasattr-style branching would test nothing).
    """
    if any(target is asteroid for asteroid in field.asteroids):
        field.asteroids.remove(target)
        children = field.apply_asteroid_impact(
            target,
            score=True,
            destroy_outright=arc.destroys_asteroids_outright,
            impact_point=(target.x, target.y),
        )
        field.asteroids.extend(children)
        return children
    # The heavy case (issue #3's armor tiers): a warhead-tier strike that
    # a tough saucer can survive - the bolt is still spent on it, because
    # the shot was aimed and lightning does not re-aim itself.
    field.damage_ufo(target, UFO_DAMAGE_HEAVY)
    return []
