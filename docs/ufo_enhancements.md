# Enemy UFO enhancements (issue #3)

Saucers used to be a one-hit nuisance: any weapon, any level, one touch and 100
light-red particles. They also paid nothing extra for the trouble.

This doc covers what changed:

1. Saucers **soak hits** (armor), scaling with the level they spawn on.
2. Saucers **shoot harder** as the level climbs: faster slugs, longer reach.
3. Saucers **drift faster** as the level climbs.
4. A destroyed saucer **pays out** 1-3 powerup icons and/or fuel pods.

Everything else about saucers is unchanged: the 15-60 s spawn clock (max 3 in
play, survives level advances), the periodic 30-degree deflection, drop theft,
the collision matrix, and the fact that touching one with the shield down is
fatal.

The brief, as filed:

> UFOs should spawn multiple powerup icons and/or fuel pods when they are
> destroyed. Also: UFOs should be harder to destroy, requiring multiple hits.
> This should scale up according to the current level. UFOs that spawn on higher
> levels should move faster, shoot farther, and require more hits to destroy.

## A saucer is a creature of its birth level

A saucer's level is fixed **at spawn** and never revisited, exactly like an
asteroid's speed. A level-2 saucer does not quietly mutate into a more
dangerous one because the player cleared the field: what you were already
dodging stays exactly as dodgeable as it looked.

`spawn_ufo(width, height, ship_position, level)` is the only place the level
enters, and the game state hands over its current `level` (including for the
`--debug` `U` hotkey, so a cheat saucer is as tough as the level it appeared on).

The scaling functions live next to the entity (`superasteroids/entities/ufo.py`)
and every number they use lives in `superasteroids/constants/ufo.py`. **The
constants are the source of truth**; the table below is a snapshot of them.

| Level | Armor | Drift (px/frame) | Slug speed | Slug reach | Slug color |
| --- | --- | --- | --- | --- | --- |
| 1 | 1 | 2.00 | 6.0 | 500 | yellow |
| 2 | 1 | 2.25 | 6.5 | 625 | yellow |
| 3 | 2 | 2.50 | 7.0 | 750 | orange |
| 4 | 2 | 2.75 | 7.5 | 875 | orange |
| 5 | 3 | 3.00 | 8.0 | 1000 | red |
| ... | +1 every 2 levels | +0.25 | +0.5 | +125 | one band per 2 levels |
| cap | 8 | 4.0 | 9.0 | 1000 | red |

Why the ceilings, when the asteroid speed rule is famously uncapped: a saucer's
heading is something the player *reads* to survive it, and every hostile slug in
this game is resolved by per-frame collision steps (there is no swept test).
Uncapped scaling produces a bullet that leaves the physics of the game behind.
The slug's reach ceiling is deliberately the **player's own level-1 range**
(`CANNON_PROJECTILE_DISTANCE`): a late saucer may out-range a level-1 cannon
shot, never a player standing their ground.

## Armor, and what each attack is worth

`UFO.hit(damage)` is the single door damage comes through. It decrements armor
and answers `True` if *this* hit was the kill; the game state owns the answer,
because the explosion, the cue and the payout belong to the world rather than to
the victim. All hit arbitration passes go through `GameField.damage_ufo` in
`states/field.py` - the passes call the verb on the field directly, as
everything else does.

| Attack | Armor points | Why |
| --- | --- | --- |
| Any cannon shot (any power) | 1 (`UFO_DAMAGE_STANDARD`) | one slug, one chip |
| Mine contact, mine shrapnel | 1 | a blast is a hit, not an execution |
| Laser beam, power 1-2 | 1 | |
| Laser beam, power 3+ | 2 (`UFO_DAMAGE_HEAVY`) | the same beam already bypasses an asteroid's split rules |
| Ramming ring, power 1-2 | 1 | the ring grinds a saucer down one ram per frame |
| Ramming ring, power 3+ | 2 | as above |
| Homing missile warhead | 2 | the same warhead deletes an asteroid outright |
| Gravity well **core** | all of it | not damage: the core consumes the saucer, armor and all |

Deliberate consequences worth knowing before you "fix" them:

- A saucer that survives a **shield ram** still bounces the craft. The ring never
  claims a bounce it did not survive, and a shield that let a live saucer keep
  touching the hull would be a lie about what the shield protects.
- A **missile is spent** whether or not its warhead killed the saucer. That is
  the trade the player paid the missile's own fuel for.
- The **beam is spent** by a non-lethal hit, like every other non-lethal impact
  it makes.
- A saucer that survives keeps shooting on its normal cadence, and remains
  instantly lethal to a craft that flies into it.

## Damage feedback

A hit that fails to kill flashes the disc and dome `UFO_HIT_FLASH_COLOR` for
`UFO_HIT_FLASH_FRAMES` frames, so a player who emptied a magazine into a saucer
knows every shot landed. The flash means "still flying", so a **lethal** hit
leaves no flash state behind - the game state deletes the wreck the same frame,
and a dead saucer holding "I survived that" state is only ever a future bug.

Armor is also readable with no HUD widget: the six rim lights burn out as armor
is lost (`UFO.lit_light_count`), never below one. A saucer with no lights is not
a state the game can produce - a wreck leaves the field, it does not go dark.
The same property never exceeds the six lights a saucer has: `armor` is a plain
attribute that a test or a future debug "elite" saucer can push above the level
the saucer was scaled for, and a light *count* of 30 would be unusable for
anything that iterates it. Over-pristine armor reads as a fully-lit rim.

The hostile slug **grows in color, not in size**. A `CannonProjectile`'s hitbox
is `octo_size` - eight times the drawn size on each half-axis - so "scaling up
the sprite" would have quietly doubled a hostile bullet's reach (and quadrupled
what it can touch). Color is the safe knob, and a yellow / orange / red band is
legible at a glance.

## The payout

`GameField.destroy_ufo` calls `spawn_ufo_rewards`, which pops
`UFO_DROP_COUNT_RANGE` (1-3) drops, each slot independently an upgrade icon
(`UFO_DROP_POWERUP_CHANCE`) or a fuel pod. This is the only **guaranteed** drop in
the game: an asteroid's drop is a level-based chance roll, a saucer's is a
paycheck. That is the balance argument for the armor - up to eight hits has to
end with something the player can use.

Details:

- Drops are placed on a ring of `UFO_DROP_SPREAD_RADIUS` px around the wreck,
  one random bearing for the whole burst and then evenly spaced. Three icons
  stacked on one pixel are one pickup run, which is what the ring prevents.
- Ring positions are wrapped, so a kill in a corner does not pay out off-screen.
- Every drop arrives with the usual `POWERUP_GRACE`.
- One `powerup_spawn` cue per drop, one `ufo_destroyed` cue per kill - and one
  payout per kill, even when three passes reach the same saucer in one frame
  (the `ValueError` guard in `destroy_ufo` pays the winner only).
- **Gotcha:** the ring is smaller than `UFO_RADIUS`, and the drop-theft pass
  ignores grace by design. A second saucer parked on the wreck can therefore
  swallow the entire payout on the same frame. Parking a hostile on a fresh kill
  is a real, self-inflicted way to lose a reward.
- Saucers removed by a **level advance** never pay: the level sweep empties the
  list directly rather than destroying anything (spec: "those UFOs are simply
  removed").

## Where it all lives

| Concern | File |
| --- | --- |
| Numbers (armor curve, ceilings, damage, payout) | `superasteroids/constants/ufo.py` |
| Level scaling, `UFO.hit`, armor tell in the sprite | `superasteroids/entities/ufo.py` |
| What each attack is worth, the payout spawn | `superasteroids/states/field.py` (`damage_ufo`, `destroy_ufo`, `spawn_ufo_rewards`); the attacks themselves are arbitrated in `states/game.py` |
| The saucer's own math | `tests/test_ufo.py` |
| Frame-side arbitration and the payout | `tests/test_game_state_ufos.py` (see the `no_saucer_payout`, `icons_only` and `payout_count` fixtures) |

## Tuning knobs, in the order you probably want to turn them

1. `UFO_EXTRA_HIT_EVERY_LEVELS` - the armor ramp. Halving it (armor every level)
   makes mid-game saucers near-cannon-proof; raising it makes issue #3 vanish by
   level 6.
2. `UFO_DROP_COUNT_RANGE` / `UFO_DROP_POWERUP_CHANCE` - the reward. Widening the
   range makes saucers a farming target; the balance question is "is hunting a
   saucer better than hunting rocks?", and the answer should be "yes, but you
   have to survive it".
3. `UFO_PROJECTILE_DISTANCE_INCREMENT_PER_LEVEL` - pressure. Combined with
   `UFO_MAX_DISTANCE`, this decides when a saucer outranges your shots.
4. `UFO_SPEED_INCREMENT_PER_LEVEL` / `UFO_MAX_SPEED` - readability. Above the
   cap, a saucer crosses the screen faster than its heading can be read.

## Known gaps

- Saucer **fire cadence** (`UFO_FIRE_INTERVAL`, 120 frames) is deliberately not
  level-scaled: the issue asked for harder shots, not a bullet hose. If play
  testing says a level-8 saucer is a threat but never a *busy* one, a per-level
  cadence is the obvious next knob.
- Armor is invisible on screen except through the rim lights. A per-saucer pip
  bar would be honest but noisy; six lights already read at a glance.
- Nothing tracks saucers killed, so there is no "hostiles destroyed" stat and no
  score for them. Scoring stays asteroid-only (spec: Scoring) - the payout is the
  reward.
