"""The player-weapon pass: what the cannon, the beam and the ring hit.

One documented frame step (step 4), three sub-passes, and the order between
them is part of the step: the projectiles resolve first (they are the only
sub-pass that can end the run, so friendly fire is answered before the beam or
the ring spends itself), then the beam samples outward, then the ring grinds
whatever is still touching the hull. ``resolve_projectile_hits`` answers with
the frame-order verdict; the beam and the ring cannot end the game, so they
answer with nothing at all.

What each WEAPON owns - the beam geometry and its `deactivate_after_hit`, the
ring's `bounce_divisor` and `destroys_on_hit`, the charge that decides whether
either is in play at all (`GameField.firing_effect`, `GameField.raised_shield`)
- is documented in `weapons/`. The one-shot-per-frame rule for saucer armor
lives in `GameField.damage_ufo`, and the asteroid impact event (split, score,
debris) in `GameField.apply_asteroid_impact`. What lives here is the sampling
and the arbitration: which target a 2 px beam sample claims first, which rock
the ring is allowed to ram this frame, and whose turn it is to be spent.
"""

import math

from superasteroids.constants import (
    FRIENDLY_FIRE_MESSAGE,
    LASER_SAMPLE_STEP,
    PLAYER_RADIUS,
    UFO_DAMAGE_HEAVY,
    UFO_DAMAGE_STANDARD,
)
from superasteroids.position_utils import shortest_delta, torus_distance, \
    wrap_around
from superasteroids.sound import SFX_SHIELD_RAM
from superasteroids.weapons import Laser, RammingShield


def resolve_projectile_hits(field, width: int,
                            height: int) -> bool:
    """Projectiles vs. asteroids (impact events), powerup icons
    (out-of-grace destruction), enemy saucers (one armor point per shot),
    the player's OWN homing missiles (shot down, at any power
    level), and its own craft (friendly fire, grace-gated). Returns
    False if Game Over was triggered."""
    live = list(field.asteroids)
    replacements: list = []
    survivors: list = []
    for projectile in field.projectiles:
        asteroid = next(
            (a for a in live
             if projectile.hits_circle(a.x, a.y, a.radius,
                                       width, height)),
            None,
        )
        if asteroid is not None:
            # Asteroid impact event: the projectile is consumed, the
            # rock is replaced by its split children (or none, if too
            # small to split - then it is simply destroyed). Impacts
            # by player weapons are what "Hits" count. Debris bursts
            # from the projectile's position: the actual contact point.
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
            # The projectile consumes the icon or fuel pod (spec:
            # Cannon / Fuel - pods share the icon's rules). No shot or
            # hit is recorded - an impact, not an activation.
            field.destroy_drop(drop)
            continue
        ufo = next(
            (u for u in field.ufos
             if projectile.hits_circle(u.x, u.y, u.radius,
                                       width, height)),
            None,
        )
        if ufo is not None:
            # Any player weapon HITS a saucer, and one armor point is what
            # a cannon shot is worth (issue #3). No "Hit" is recorded - the
            # stat counts asteroids only - and the destruction explosion is
            # a Stage 8 effect.
            field.damage_ufo(ufo)
            continue
        mine = next(
            (m for m in field.mines
             if projectile.hits_circle(m.x, m.y, m.radius,
                                       width, height)),
            None,
        )
        if mine is not None:
            # A player projectile touching a mine detonates it
            # (spec: Shrapnel Mines - contact set). The projectile is
            # consumed; the burst shots land in the mine projectile
            # list for the next resolution pass.
            field.mine_projectiles.extend(field.detonate_mine(mine))
            continue
        missile = next(
            (m for m in field.missiles
             if projectile.hits_circle(m.x, m.y, m.radius,
                                       width, height)),
            None,
        )
        if missile is not None:
            # Homing missiles can be shot down (spec: Homing Missiles):
            # a cannon shot at ANY power level kills one and is spent on
            # it. This is the whole reason a player who wants their
            # missiles put back in the box switches weapons first.
            field.destroy_missile(missile)
            continue
        if (projectile.can_hit_player
                and projectile.hits_circle(field.craft.x, field.craft.y,
                                           PLAYER_RADIUS, width, height)):
            field.game_over(FRIENDLY_FIRE_MESSAGE)
            return False
        if not projectile.expired:
            survivors.append(projectile)
    field.projectiles = survivors
    field.asteroids = live + replacements
    return True


def resolve_laser_hits(field, width: int, height: int) -> None:
    """The beam samples along its length (2px steps per spec suggestion),
    wraps each sample point, and acts on the FIRST object it touches -
    it does not pass through asteroids. Any successful impact deactivates
    the beam for this activation (spec: Laser)."""
    weapon = field.firing_effect(Laser)
    if weapon is None:
        return
    x, y, dir_x, dir_y = weapon.beam_geometry(field.craft)
    travelled = 0.0
    while travelled < weapon.beam_length:
        travelled += LASER_SAMPLE_STEP
        x += LASER_SAMPLE_STEP * dir_x
        y += LASER_SAMPLE_STEP * dir_y
        sx, sy = wrap_around(x, y, 0.0, width, height)
        # Asteroids before powerups at the same sample: a rock is the
        # harder target and gets the impact event.
        asteroid = next(
            (a for a in field.asteroids
             if torus_distance(sx, sy, a.x, a.y, width, height)
             <= a.radius),
            None,
        )
        if asteroid is not None:
            # (sx, sy) is the sample that touched the rock - the beam's
            # true contact point.
            field.asteroids.remove(asteroid)
            field.asteroids.extend(field.apply_asteroid_impact(
                asteroid, score=True,
                destroy_outright=weapon.destroys_on_hit(),
                impact_point=(sx, sy)))
            weapon.deactivate_after_hit()
            return
        drop = next(
            (p for p in field.drops
             if not p.in_grace
             and torus_distance(sx, sy, p.x, p.y, width, height)
             <= p.radius),
            None,
        )
        if drop is not None:
            # A fuel pod is a game object to the beam, just like an
            # icon: destroyed, and the beam is spent by the hit
            # (spec: Laser / Fuel).
            field.destroy_drop(drop)
            weapon.deactivate_after_hit()
            return
        mine = next(
            (m for m in field.mines
             if torus_distance(sx, sy, m.x, m.y, width, height)
             <= m.radius),
            None,
        )
        if mine is not None:
            # The laser detonates mines on contact (spec: Shrapnel
            # Mines). The beam is spent by the hit, like every other
            # target.
            field.mine_projectiles.extend(field.detonate_mine(mine))
            weapon.deactivate_after_hit()
            return
        ufo = next(
            (u for u in field.ufos
             if torus_distance(sx, sy, u.x, u.y, width, height)
             <= u.radius),
            None,
        )
        if ufo is not None:
            # The beam no longer deletes a saucer outright (issue #3): it
            # takes armor. A power-3+ beam is the heavy case for exactly
            # the reason it bypasses an asteroid's split rules. Like every
            # other target the beam is SPENT by the hit, kill or no kill,
            # and no "Hit" is recorded (asteroids only).
            field.damage_ufo(
                ufo, UFO_DAMAGE_HEAVY if weapon.destroys_on_hit()
                else UFO_DAMAGE_STANDARD)
            weapon.deactivate_after_hit()
            return
        missile = next(
            (m for m in field.missiles
             if torus_distance(sx, sy, m.x, m.y, width, height)
             <= m.radius),
            None,
        )
        if missile is not None:
            # The beam shoots a missile down at ANY power level and is
            # deactivated by the hit (spec: Homing Missiles). Last in the
            # sampling order on purpose: a friendly rocket should never
            # steal an impact from a rock, a hostile, or a live mine.
            field.destroy_missile(missile)
            weapon.deactivate_after_hit()
            return


def resolve_shield_hits(field, width: int, height: int) -> None:
    """The ring rams asteroids (destroy + bounce) and saucers (armor
    damage + bounce) and shreds out-of-grace powerup icons and fuel pods.
    Unlike the laser, it stays ACTIVE after impacts until its charge runs
    out (spec: Ramming Shield / Fuel) - which is also what lets a raised
    ring grind an armored saucer down over several frames."""
    shield = field.raised_shield()
    if shield is None:
        return
    # At most one ram per frame: each bounce DISCARDS the craft's
    # current velocity, so a second simultaneous impact would only
    # throw the first bounce away. Asteroids keep first dibs, then
    # mines, then UFOs; the rest queue for next frame.
    if not _shield_rams_asteroid(field, shield, width, height):
        if not _shield_rams_mine(field, shield, width, height):
            _shield_rams_ufo(field, shield, width, height)
    # Icons/pods touching the ring outside their grace period are
    # destroyed - through the field's destroy_drop so they get the same
    # destruction cue as every other destroy path (spec: "by any
    # means"). In-grace drops are untouched: the craft may still
    # collect them in drops.collect_drops() while the shield is raised.
    field.powerups = _survive_shield_ring(field,
        shield, field.powerups, width, height)
    field.fuel_pods = _survive_shield_ring(field,
        shield, field.fuel_pods, width, height)


def _survive_shield_ring(field, shield: RammingShield, drops: list,
                         width: int, height: int) -> list:
    """The drops (powerup icons and/or fuel pods) the raised ring did
    NOT shred this frame. An explicit loop rather than a comprehension
    filter: GameField.destroy_drop mutates the list backing each
    drop, which the loop must not race."""
    survivors = []
    for drop in drops:
        if (not drop.in_grace
                and drop.overlaps_circle(
                    field.craft.x, field.craft.y, shield.shield_radius,
                    width, height)):
            field.destroy_drop(drop)
        else:
            survivors.append(drop)
    return survivors


def _shield_rams_asteroid(field, shield: RammingShield,
                          width: int, height: int) -> bool:
    """First asteroid touching the ring: impact event + bounce.
    Returns True if a ram happened (so no Ufo can ram the same frame)."""
    for asteroid in field.asteroids:
        # Wrap-aware vector from the rock's center to the craft's:
        # exactly "directly away from the point of impact".
        dx = shortest_delta(field.craft.x - asteroid.x, width)
        dy = shortest_delta(field.craft.y - asteroid.y, height)
        length = math.hypot(dx, dy)
        if length <= shield.shield_radius + asteroid.radius:
            # Where the ring actually touches the rock: the debris
            # bursts from the contact, not from the rock's center.
            if length > 1e-9:
                impact = (field.craft.x - dx / length * shield.shield_radius,
                          field.craft.y - dy / length * shield.shield_radius)
            else:
                impact = (field.craft.x, field.craft.y)  # coincident centers
            field.asteroids.remove(asteroid)
            field.asteroids.extend(field.apply_asteroid_impact(
                asteroid, score=True,
                destroy_outright=shield.destroys_on_hit(),
                impact_point=impact))
            field.craft.bounce(
                dx, dy, asteroid.radius / shield.bounce_divisor)
            # sfx/README.md: shield_ram is the asteroid-ram cue (a UFO
            # ram has its own ufo_destroyed cue and no ram cue).
            field.play(SFX_SHIELD_RAM)
            return True
    return False


def _shield_rams_ufo(field, shield: RammingShield, width: int,
                     height: int) -> None:
    """First saucer touching the ring: takes armor damage (issue #3 - the
    spec's "instantly destroyed at ANY power level" is only true of a
    level-1 saucer now) and the craft bounces off either way. The bounce
    formula is the same as for asteroids, with the saucer's UFO_RADIUS
    bounding circle in place of the rock's. A ring held open stays in
    contact, so it keeps landing rams until the saucer is out of armor."""
    for ufo in field.ufos:
        dx = shortest_delta(field.craft.x - ufo.x, width)
        dy = shortest_delta(field.craft.y - ufo.y, height)
        if math.hypot(dx, dy) <= shield.shield_radius + ufo.radius:
            # The ring grinds a saucer down one ram at a time (issue #3);
            # power 3+ hits twice as hard, same rule as the beam. The
            # BOUNCE happens whether or not the saucer dies - the player
            # is still inside its bounding circle, and a ring that let
            # one live saucer keep touching the hull would be a lie about
            # what the shield protects.
            field.damage_ufo(
                ufo, UFO_DAMAGE_HEAVY if shield.destroys_on_hit()
                else UFO_DAMAGE_STANDARD)
            field.craft.bounce(
                dx, dy, ufo.radius / shield.bounce_divisor)
            return


def _shield_rams_mine(field, shield: RammingShield, width: int,
                      height: int) -> bool:
    """First mine touching the ring: detonated + bounce. Returns True
    if a ram happened (so no UFO can ram the same frame). The mine's
    own 12 px radius feeds the bounce formula. The detonation cue
    (SFX_MINE_DETONATE) plays from GameField.detonate_mine; no separate
    ram cue is used (same pattern as the UFO ram)."""
    for mine in list(field.mines):
        dx = shortest_delta(field.craft.x - mine.x, width)
        dy = shortest_delta(field.craft.y - mine.y, height)
        if math.hypot(dx, dy) <= shield.shield_radius + mine.radius:
            field.mine_projectiles.extend(field.detonate_mine(mine))
            field.craft.bounce(
                dx, dy, mine.radius / shield.bounce_divisor)
            return True
    return False
