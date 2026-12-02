"""The craft's own two fatal contacts: a rock, or a saucer.

Frame step 10. Every other way the craft can die already called
``GameField.game_over`` inside its own pass - hostile fire, a weapon's friendly
fire, a mine burst, a collapsing well - so by the time this pass runs, the only
deaths left unaccounted for are the two bare hull collisions the spec states
outright: touching an asteroid, and touching an enemy saucer ("Player craft
collides with enemy UFO: instant game over", which notably has no special
message of its own).

Running this LAST is the point. A ring, a mine or a saucer each get their own
pass because which contact happens first decides who survives; the plain hull
collision is the fallback that only applies to whatever those passes did not
already settle.

While the ramming shield is raised, this pass skips both checks: the ring's
radius (35-40px) fully covers the craft's 20px hull, so any rock or saucer
touching the ship was ALREADY resolved as a ram-bounce in step 4's shield pass,
and re-judging it here would credit the same contact twice.
"""

from superasteroids.entities import player_hits_asteroid, player_hits_ufo


def resolve_craft_deaths(field, width: int, height: int) -> bool:
    """Returns True if the craft died this frame (state already swapped).

    While the shield is up, its radius (35-40px) fully covers the
    craft's 20px bounding circle, so any asteroid OR UFO touching the
    craft was ALREADY resolved as a ram-bounce earlier this frame -
    the fatal-contact checks are skipped for that frame (and hostile
    bullets were stopped at the shield in step 4).
    """
    if field.raised_shield() is not None:
        return False
    if any(player_hits_asteroid(field.craft, a, width, height)
           for a in field.asteroids):
        field.game_over()
        return True
    # Spec: "Player craft collides with enemy UFO: instant game over."
    # No special message is defined for this one (only the FRIENDLY /
    # HOSTILE FIRE strings exist).
    if any(player_hits_ufo(field.craft, u, width, height)
           for u in field.ufos):
        field.game_over()
        return True
    return False
