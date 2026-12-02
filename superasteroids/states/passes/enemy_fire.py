"""The enemy saucers' shot pass: hostile bullets vs. everything else.

Frame step 9. Arbitration order: asteroids split/destroy WITHOUT scoring the
player (the "Hits" stat counts rocks broken by PLAYER weapons only), an
out-of-grace icon or pod is destroyed, a live mine is detonated, a homing
missile in the way is shot down and the bullet consumed with it, the raised
ring ABSORBS a shot (spec exception: nothing penetrates it, and there is no
bounce because bounces belong to the ring ramming things), and finally the
craft dies with "HOSTILE FIRE!".

Hostile shots deliberately pass through the saucers that fired them - there is
no friendly fire among hostiles (spec: Enemy UFOs). What a saucer owns (its
drift, its fire cadence, its armor) lives in ``entities/ufo.py``; the impact
event, the mine detonation and the shoot-down are ``GameField`` verbs. What
lives here is only the order those rules are asked in.
"""

from superasteroids.constants import (
    HOSTILE_FIRE_MESSAGE,
    PLAYER_RADIUS,
)


def resolve_hostile_shots(field, width: int, height: int) -> bool:
    """Hostile shots vs. the world (spec: Enemy UFOs). Returns False iff
    the craft died to a hostile shot (GameOver already triggered).

    Rules, in arbitration order: asteroids split/destroy WITHOUT
    scoring the player; powerup icons are destroyed (out of grace
    only); a homing missile in the way is shot down (spec: Homing
    Missiles - enemy fire destroys one on contact, and the bullet with
    it); the craft dies with "HOSTILE FIRE!" - unless the ramming
    shield is raised, which BLOCKS a shot (spec exception: shots
    "cannot penetrate" it; the projectile is absorbed, with no
    bounce - the bounce rules cover the shield ramming things, not
    things landing on the shield). Enemy projectiles pass through
    enemy UFOs: no friendly fire among hostiles (spec).
    """
    shield = field.raised_shield()
    live = list(field.asteroids)
    replacements: list = []
    survivors: list = []
    for projectile in field.ufo_projectiles:
        asteroid = next(
            (a for a in live
             if projectile.hits_circle(a.x, a.y, a.radius,
                                        width, height)),
            None,
        )
        if asteroid is not None:
            # Same impact event as player weapons, but no "Hit": the
            # stat counts asteroids destroyed by PLAYER weapons only.
            live.remove(asteroid)
            replacements.extend(field.apply_asteroid_impact(
                asteroid, score=False, destroy_outright=False,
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
            field.destroy_drop(drop)
            continue
        mine = next(
            (m for m in field.mines
             if projectile.hits_circle(m.x, m.y, m.radius,
                                       width, height)),
            None,
        )
        if mine is not None:
            # A UFO projectile touching a mine detonates it
            # (spec: Shrapnel Mines - contact set).
            field.mine_projectiles.extend(field.detonate_mine(mine))
            continue
        missile = next(
            (m for m in field.missiles
             if projectile.hits_circle(m.x, m.y, m.radius,
                                       width, height)),
            None,
        )
        if missile is not None:
            # Hostile fire shoots missiles down on contact (spec: Homing
            # Missiles) - the saucer's bullet is consumed with it, the
            # same mutual kill every other shoot-down in this file pays.
            field.destroy_missile(missile)
            continue
        if shield and projectile.hits_circle(
                field.craft.x, field.craft.y, shield.shield_radius,
                width, height):
            continue  # absorbed by the raised shield (spec)
        if projectile.hits_circle(field.craft.x, field.craft.y,
                                   PLAYER_RADIUS, width, height):
            field.game_over(HOSTILE_FIRE_MESSAGE)
            return False
        if not projectile.expired:
            survivors.append(projectile)
    field.ufo_projectiles = survivors
    field.asteroids = live + replacements
    return True
