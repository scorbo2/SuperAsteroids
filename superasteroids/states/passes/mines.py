"""The shrapnel-mine passes: contact, fuse, and the burst that follows.

Two passes, called from ``GameState.update`` in the frame order the game
documents:

  * ``resolve_interactions`` - step 6: what a mine that is still sitting in
    the world touches (a saucer's armor, a projectile, a rocket, a rock, the
    craft), the fuse expiries, and the 150 px proximity activation that arms
    a mine exactly once;
  * ``resolve_projectile_hits`` - step 8: what the burst shots from a
    detonation hit on their way out, including the other mines they chain.

What the ENTITY owns (its grace, fuse, activation latch, radius, pulse) is
documented in ``entities/mine.py``; the detonation itself - the burst, the
score, the one cue, the idempotence guard that keeps a mine reached by three
passes in one frame from exploding three times - is a ``GameField`` verb. What
lives here is the arbitration: who contacts what, in which order, and whether
the craft survives it.
"""

from superasteroids.constants import (
    MINE_FRIENDLY_FIRE_MESSAGE,
    PLAYER_RADIUS,
)
from superasteroids.position_utils import shortest_delta
from superasteroids.sound import SFX_MINE_ACTIVATED


def resolve_interactions(field, width: int, height: int) -> bool:
    """Contact detonations, proximity activations, and fuse expiries
    (spec: Shrapnel Mines). Returns False iff the craft died to a
    mine's detonation (GameOver already triggered).

    Contact is checked FIRST for each mine (it bypasses the grace for
    everything except the craft). The 150 px proximity activation is
    checked LAST (it only arms the fuse, does not detonate).

    Side effects on the contacted object:
      - Asteroid: no effect (the rock continues)
      - UFO: takes one armor point (a kill pays the usual destruction cue;
        a survivor just flashes), whatever the mine's burst does next
      - Craft: game over (or bounce if the shield is raised)
      - Projectile (any type): consumed
      - Homing missile: consumed along with the mine (spec: Homing
        Missiles puts mines on the list of things that shoot one down)
    """
    shield = field.raised_shield()
    for mine in list(field.mines):
        if mine not in field.mines:
            continue  # already detonated by an earlier pass this frame

        # -- Contact: instantaneous detonation (bypasses fuse) --
        # UFOs
        ufo = next((u for u in field.ufos
                    if mine.touching(u.x, u.y, u.radius,
                                     width, height)), None)
        if ufo is not None:
            # A mine blast is worth one armor point; the mine detonates
            # whether or not the saucer walks away from it.
            field.damage_ufo(ufo)
            field.mine_projectiles.extend(field.detonate_mine(mine))
            continue
        # Craft (the ONLY object immune to contact during grace)
        if not mine.in_grace and mine.touching(
                field.craft.x, field.craft.y, PLAYER_RADIUS,
                width, height):
            field.mine_projectiles.extend(field.detonate_mine(mine))
            if shield:
                dx = shortest_delta(field.craft.x - mine.x, width)
                dy = shortest_delta(field.craft.y - mine.y, height)
                field.craft.bounce(
                    dx, dy, mine.radius / shield.bounce_divisor)
            else:
                field.game_over(MINE_FRIENDLY_FIRE_MESSAGE)
                return False
            continue
        # Player projectiles
        proj = next(
            (p for p in field.projectiles
             if p.hits_circle(mine.x, mine.y, mine.radius,
                              width, height)),
            None,
        )
        if proj is not None:
            field.projectiles.remove(proj)
            field.mine_projectiles.extend(field.detonate_mine(mine))
            continue
        # UFO projectiles
        ufo_proj = next(
            (p for p in field.ufo_projectiles
             if p.hits_circle(mine.x, mine.y, mine.radius,
                              width, height)),
            None,
        )
        if ufo_proj is not None:
            field.ufo_projectiles.remove(ufo_proj)
            field.mine_projectiles.extend(field.detonate_mine(mine))
            continue
        # Mine projectiles (burst shots from other mines)
        mine_proj = next(
            (p for p in field.mine_projectiles
             if p.hits_circle(mine.x, mine.y, mine.radius,
                              width, height)),
            None,
        )
        if mine_proj is not None:
            field.mine_projectiles.remove(mine_proj)
            field.mine_projectiles.extend(field.detonate_mine(mine))
            continue
        # Homing missiles (contact detonates the mine AND the missile)
        missile = next(
            (m for m in field.missiles
             if mine.touching(m.x, m.y, m.radius, width, height)),
            None,
        )
        if missile is not None:
            field.mine_projectiles.extend(field.detonate_mine(mine))
            field.destroy_missile(missile)
            continue
        # Asteroids (contact detonates the mine; the rock continues)
        asteroid = next(
            (a for a in field.asteroids
             if mine.touching(a.x, a.y, a.radius,
                              width, height)),
            None,
        )
        if asteroid is not None:
            field.mine_projectiles.extend(field.detonate_mine(mine))
            continue

        # -- Fuse expiry: activated mine whose countdown hit 0 --
        if mine.activated and mine.detonation_timer <= 0:
            field.mine_projectiles.extend(field.detonate_mine(mine))
            continue

        # -- Proximity activation: 150px, latching, once per mine --
        # During grace NO object can activate the mine (spec).
        if not mine.in_grace and not mine.activated:
            if _in_activation_range(field, mine, width, height):
                mine.activate()
                field.play(SFX_MINE_ACTIVATED)
    return True


def _in_activation_range(field, mine, width: int,
                         height: int) -> bool:
    """True if any object in the activation set is within the mine's
    invisible 150 px radius (wrap-aware). Mines and powerups are NOT in
    the activation set (spec: Shrapnel Mines); homing missiles are, since
    a missile is just a projectile with opinions."""
    if mine.within_activation_radius(field.craft.x, field.craft.y,
                                     PLAYER_RADIUS, width, height):
        return True
    for ufo in field.ufos:
        if mine.within_activation_radius(
                ufo.x, ufo.y, ufo.radius, width, height):
            return True
    for asteroid in field.asteroids:
        if mine.within_activation_radius(
                asteroid.x, asteroid.y, asteroid.radius, width, height):
            return True
    # Every slug in flight, whichever pass owns the list it came from: the
    # mine's fuse does not care who fired it (spec: Shrapnel Mines).
    for proj in field.all_projectiles:
        if mine.within_activation_radius(
                proj.x, proj.y, proj.half_size, width, height):
            return True
    for missile in field.missiles:
        # A rocket hunting the field counts as "anything nearby" for the
        # proximity fuse, exactly like the projectiles it outruns.
        if mine.within_activation_radius(missile.x, missile.y,
                                         missile.radius, width, height):
            return True
    return False


def resolve_projectile_hits(field, width: int,
                            height: int) -> bool:
    """Mine burst projectiles vs. the world (spec: Shrapnel Mines).
    Returns False iff the craft died to a friendly-fire burst shot.

    Arbitration order: asteroid (score), powerup (destroy), saucer
    (one armor point), other mine (detonate), homing missile (shot down,
    and the shrapnel is spent on it), shield (absorb), craft
    (game over). A detonated mine's new burst projectiles accumulate
    in ``new_bursts`` and are appended after the pass (they have not
    yet moved, and extending ``field.mine_projectiles`` mid-iteration
    would corrupt the ``survivors`` assignment).
    """
    shield = field.raised_shield()
    mine_immune = field.craft_is_immune_to_own_mine_blasts()
    live = list(field.asteroids)
    replacements: list = []
    survivors: list = []
    new_bursts: list = []
    for projectile in field.mine_projectiles:
        asteroid = next(
            (a for a in live
             if projectile.hits_circle(a.x, a.y, a.radius,
                                       width, height)),
            None,
        )
        if asteroid is not None:
            live.remove(asteroid)
            replacements.extend(field.apply_asteroid_impact(
                asteroid, score=True, destroy_outright=False,
                impact_point=(projectile.x, projectile.y)))
            continue
        drop = next(
            (p for p in field.drops
             if not p.in_grace
             and projectile.hits_circle(p.x, p.y, p.radius,
                                        width, height)),
            None,
        )
        if drop is not None:
            # Burst shots shred icons and fuel pods exactly as player
            # projectiles do (spec: Fuel - same rules as icons).
            field.destroy_drop(drop)
            continue
        ufo = next(
            (u for u in field.ufos
             if projectile.hits_circle(u.x, u.y, u.radius,
                                       width, height)),
            None,
        )
        if ufo is not None:
            # Shrapnel chips armor like any other slug; the shot is spent.
            field.damage_ufo(ufo)
            continue
        mine = next(
            (m for m in field.mines
             if projectile.hits_circle(m.x, m.y, m.radius,
                                       width, height)),
            None,
        )
        if mine is not None:
            new_bursts.extend(field.detonate_mine(mine))
            continue
        missile = next(
            (m for m in field.missiles
             if projectile.hits_circle(m.x, m.y, m.radius,
                                       width, height)),
            None,
        )
        if missile is not None:
            # A mine's shrapnel shoots a missile down and the shrapnel is
            # spent on it (spec: Homing Missiles).
            field.destroy_missile(missile)
            continue
        if shield and projectile.hits_circle(
                field.craft.x, field.craft.y,
                shield.shield_radius, width, height):
            continue  # absorbed by the raised shield
        if mine_immune and projectile.hits_circle(
                field.craft.x, field.craft.y,
                PLAYER_RADIUS, width, height):
            continue  # level-5 mines: player is immune to own burst shots
        if projectile.hits_circle(field.craft.x, field.craft.y,
                                  PLAYER_RADIUS, width, height):
            field.game_over(MINE_FRIENDLY_FIRE_MESSAGE)
            return False
        if not projectile.expired:
            survivors.append(projectile)
    field.mine_projectiles = survivors + new_bursts
    field.asteroids = live + replacements
    return True
