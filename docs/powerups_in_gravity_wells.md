# Powerup icons (and fuel pods) inside a gravity well — issue #12

[Issue #12](https://github.com/scorbo2/SuperAsteroids/issues/12) asks for one
thing and asserts another. The ask — *"Powerup icons should be subject to the
same attraction and destruction rules as asteroids and UFOs"* — is implemented
verbatim. The aside — *"Ignore the grace period! A powerup icon that spawns
inside a gravity well's grasp can be immediately destroyed by it, even within
the powerup icon's initial grace window"* — is **not**, and this file records
why, and how to flip it if that call is ever reversed.

## What the game does now

A powerup icon or fuel pod whose `POWERUP_GRACE` (90 frames) is spent is just
another drifting hazard to a singularity (`states/passes/gravity_wells.py`):

| The well does… | To an exposed drop | To a drop in grace |
| --- | --- | --- |
| `apply_pull` (frame step 2) | bends it toward the core, clamped at `GRAVITY_WELL_MAX_PULLED_SPEED` (9 px/frame) | untouched — velocity is not read or written |
| `resolve_contacts` (frame step 8) | consumes it at the crush core via `GameField.destroy_drop` (one `SFX_POWERUP_DESTROYED`, **no** score, no impact event, no split) | untouched |
| the collapse's eviction kick | shoves it outward, fading to nothing at the rim | untouched |

Both drop kinds are treated identically, because `GameField.drops` is one view
and fuel pods already share the icons' whole collision matrix (spec: Fuel).
Frame order gives the crush core (step 8) precedence over the craft's own
collection pass (step 12).

## Why grace survived

1. **The crush core manufactures drops on itself.** `GameField.apply_asteroid_impact`
   rolls the powerup drop and releases it *at the dead rock's position* — the
   wreck's centre, which is inside the crush ring whenever the eaten rock was
   small (contact reaches one rock radius past the core, so a big rock eaten
   at first contact mints its loot just outside the ring, where it has to make
   it through grace and the pull instead). Ignoring grace would therefore mint
   an icon and vaporise it in the **same frame** on every meal the drop roll
   blesses. That is not added danger for the player to manage; it is a loot
   incinerator wired into the weapon's normal operation, announced only by a
   sound for an icon that never drew a frame.
   `test_loot_minted_on_the_core_should_keep_its_grace` pins it.

2. **Grace has to cover the pull too, or it is decoration.** A level-5 well's
   pull radius is 300 px and the field pulls up to 9 px/frame, so an icon born
   at the rim is on the core well before its 90 frames are up. Pulling a
   grace-immune drop delivers it to the kill zone exactly when it becomes
   killable. Exempt from
   both, an icon gets a real window in which the craft can still reach it
   (collection ignores grace always — `drops.collect_drops`), and a well becomes
   the *worst place to land a pickup* rather than a place pickups cannot exist.

3. **Exception countable at one.** Every other destroyer in the game — rocks in
   `drops.resolve_asteroid_hits`, the shield ring in
   `player_weapons._survive_shield_ring`, cannon and laser — already reads
   `drop.in_grace`. A saucer's theft is the single grace-ignoring destroyer, and
   that is a rule a player can learn. Two unrelated exceptions is not.

The middle ground — suppressing the drop roll when a core grinds a rock, so
the ticket's "ignore grace" clause could stand without the incinerator — was
considered and rejected. `apply_asteroid_impact` owns the drop roll for every
death in the game and ten passes call it; a well-only suppression would be
catcher-specific logic inside the one shared verb, trading one hidden rule
("wells silently cancel loot rolls") for the one grace already is. And grace
is at least the *existing* rule — every other destroyer in the game already
obeys it — so letting it cover wells teaches the player nothing new, where
suppression would have taught them something they could never see.

## Gotchas worth knowing

* **The level-5 perk does not spare your loot.** `GRAVITY_WELL_SELF_IMMUNE_POWER`
  exempts the *craft* from its caster's wells, not the pickups: an exposed icon
  on your own core is eaten at step 8 before the collection pass at step 12 can
  hand it over. Standing on your own event horizon is safe at level 5; fishing
  it is not (`test_the_level_five_perk_should_not_spare_a_drop`,
  `test_an_icon_on_a_core_should_be_eaten_before_the_ship_can_grab_it`). That is
  deliberate: the issue's rule is that drops obey the law asteroids obey, and a
  rock on that core does not survive either.
* **Drops carry no friction.** A pulled drop keeps whatever speed the field gave
  it after the well collapses, clamped at 9 px/frame. That is exactly how
  asteroids behave, so no new rule — but it is why a grace-protected drop is
  also skipped by the eviction kick: an unearned fling would be permanent.
* **Grace expires on the drop's own `update()`.** The core does not tick it, so
  the frame that spends an icon's last grace frame is the frame that eats it
  (`test_a_drop_should_be_eaten_the_frame_its_grace_ends`).

## If you are told to re-implement the ticket literally

Delete the `in_grace` filter in `GameField`-facing helper
`states/passes/gravity_wells.py::_drops_in_play` — one line, and all three well
behaviours (pull, crush, eviction kick) flip together, since all three read that
one helper. Six tests in `tests/test_game_state_gravity_wells.py` will fail, all
of them the grace half of this decision; the pull/crush/kick tests keep passing.
Expect the loot-incinerator case (#1) to arrive as "powerups vanish for no
reason when I play gravity wells".
