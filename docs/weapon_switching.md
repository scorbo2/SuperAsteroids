# Weapon switching (issue #2)

Until now the craft held exactly one weapon. Picking up an icon of a *different*
type replaced it at power 1 - so drifting into a stray drop could cost you a
level-5 cannon, and "should I shoot that icon or fly around it?" was a real
question.

This doc covers the model that replaced it, the knobs, and the gotchas.

The brief, as filed:

> - the player's ship should have N weapons slots, where N is the number of
>   weapon types in the game
> - initially, the player starts with the cannon at level 1
> - picking up a powerup icon of a different type does NOT remove your current
>   weapon. It simply activates the weapon in that other slot
> - only one weapon can be *active* at a time. Use the number keys 1 through N
>   to pick any weapon that you have equipped
> - the HUD should be extended to show all weapon slots/charge bars at once.
>   Slots that are not yet active should be grayed out
> - picking up a powerup icon switches to that weapon type automatically
> - there's no way to remove a weapon once it's equipped
> - weapon power levels can only be incremented, starting at 1

## The one-sentence version

The craft carries an **arsenal**: one permanent slot per weapon type, one
weapon in hand. Icons grow the arsenal; number keys switch hands; nothing is
ever thrown away.

## Where it lives

| Concern | Module |
| --- | --- |
| Slots, selection, acquire/boost, holster rules | `superasteroids/weapons/arsenal.py` |
| Type name -> class, slot order, "is it charged?" | `superasteroids/weapons/catalogue.py` |
| Charge/holster state machine | `superasteroids/weapons/base.py` |
| Hotkeys, press routing, HUD rows | `superasteroids/states/game.py` |
| The weapon table on screen | `superasteroids/hud.py` (`WeaponSlotStatus`) |
| Layout knobs | `superasteroids/constants/ui.py` |

`WeaponArsenal` knows nothing about asteroids, saucers, or the frame order, and
`GameState` knows nothing about slot bookkeeping. The game state asks one
question of the arsenal, over and over: `arsenal.active` - the weapon in hand.

```python
self._arsenal = WeaponArsenal(WEAPON_TYPES, DEFAULT_WEAPON_NAME)
```

## Hotkeys

Slot order is `WEAPON_TYPES`, which **is** the powerup drop table
(`constants/powerups.py`) - so the icons, the HUD rows, and the hotkeys all come
from one list. Adding a seventh weapon gives it a slot, a hotkey, and a HUD row
without touching any of the three files that display them.

| Key | Weapon | Key | Weapon |
| --- | --- | --- | --- |
| `1` | Cannon | `4` | Shrapnel mines |
| `2` | Laser | `5` | Gravity wells |
| `3` | Ramming shield | `6` | Homing missiles |
| `7`-`9` | reserved (bound, no weapon yet) | | |

The numpad digits are aliases (`K_KP_1`... `K_KP_9`). Keys `7`-`9` are claimed
now so that a seventh weapon does not have to share or steal a binding later.

Pressing the hotkey of a weapon you have **not** earned is a silent miss: it
cannot drop what you were holding, cannot cancel a firing effect, and makes no
noise (there is no "denied" cue in `assets/sfx`, and inventing one is not this
feature's business).

## What a pickup does

`WeaponArsenal.acquire(weapon_name)` is the whole rule, and `_collect_drops` is
its only caller in the game:

| You pick up... | ...and the slot is empty | ...and the slot is earned |
| --- | --- | --- |
| any icon | the slot fills at **power 1** | that slot's power **+1** (capped at `MAX_WEAPON_POWER`) |

Either way the icon's weapon goes into hand, and every other slot keeps its
power level and its charge. Icons are never a downgrade, which was the point.

The **instance** is preserved on a same-type pickup, and that is load-bearing: a
charged weapon's remaining charge lives on the object, so replacing it would
hand out free meter.

## Switching hands

`arsenal.select(slot)` refuses empty slots. When it does switch, the weapon that
goes out of hand is **holstered**:

* `Weapon.holster()` ends any live effect (a beam or ring that is not drawn and
  cannot hit things must not stay "firing") but **keeps the charge exactly
  where it was**. Switch away and back is therefore not an infinite-charge
  trick.
* `Weapon.holstered_update()` runs every frame for the weapons that are NOT in
  hand: they stay un-firing and recharge at their own rate. Switching back to a
  weapon should never land on the dead meter you left it on. The same rule
  covers the missile weapon's launch **reload**: `HomingMissiles` ticks its
  cadence from `holstered_update()` too, because the cooldown belongs to the
  launcher and a rocket already in flight cannot tell which weapon is holding
  the bar. Any weapon that grows per-frame state of its own (a cooldown, a
  spin-up, a magazine) must tick it in `holstered_update()` as well as in
  `update()` - `WeaponArsenal.update` only ever calls one of the two.
* The weapon in hand is the only one whose `update()` runs, and the only one
  `on_press` is ever asked. A hotkey is not a space-bar press, so **switching
  never fires**: the new weapon needs its own press.
* Re-selecting the slot already in hand is a no-op - it does not interrupt your
  own shot.

## Perks still belong to the weapon in hand

Every power-5 perk in the game keeps reading `arsenal.active`, exactly as it
read the single weapon before:

| Perk | Where |
| --- | --- |
| Level-5 mines are harmless to their owner | `ShrapnelMines` in hand |
| A level-5 well does not pull or crush the ship that cast it | `GravityWells` in hand |
| Level-5 missiles fly through their owner | `HomingMissiles` in hand |
| Passive fuel trickle while not thrusting | any weapon at level 5 in hand |

This is a deliberate reading of "the weapon you are holding", and it is the
conservative one: the perks became *cheaper* to keep the moment they were
attached to slots, so they stay tied to actually using the weapon. If you want
the mine immunity, hold the mine weapon.

Level advancement sweeps the **whole arsenal** (`reset_active`): every earned
slot is deactivated and refilled, and no power level changes. The level boundary
is where charges come back, and which slot happened to be in hand is not part of
that bargain.

## The HUD's weapon table

The old `Weapon: / Power: / Charge:` trio is gone. In its place, one permanent
row per weapon type, above the always-last `Fuel:` bar:

```
 Weapons
╔══════════════════════════════╗
║ 1 Cannon             L2      ║   <- earned: yellow label, white frame (in hand)
║ 2 Laser              L1 ████ ║   <- charged: trough + light-blue fill
║ 3 Shield             L3 ████ ║
║ 4 Shrapnel mines             ║   <- unearned: gray, no power level
║ 5 Gravity wells      L1 ░░░░ ║   <- unearned but charged: trough reserved
║ 6 Homing missiles    L1      ║
╚══════════════════════════════╝
```

* Rows are **never** added or removed: unearned rows are drawn in
  `HUD_UNEARNED_LABEL_COLOR` with no power marker. Nothing below the table ever
  jumps, so a pickup cannot reshuffle the panel.
* A charged weapon's trough is drawn even before the weapon is earned, so the
  table is fully laid out from the first frame.
* The row in hand gets a `HUD_ACTIVE_WEAPON_BORDER_WIDTH` frame in
  `HUD_ACTIVE_WEAPON_BORDER_COLOR` (thin white) - issue #2's own proposal.
* Names shrink their **font** to fit `HUD_WEAPON_LABEL_WIDTH`; the charge bar
  never shrinks. That is why `6 Homing missiles` fits in a 200 px panel.

### The panel height is derived

The spec's panel was 200x220 because it reported one weapon. There is no
`HUD_HEIGHT` constant any more: `hud.hud_panel_height(data)` computes the height
from the stat lines, one row per weapon slot, and the fuel line. The
"hide the HUD when the window is too small" rule (spec: resize handling)
measures that same function, so the layout and the hide rule cannot disagree,
and a seventh weapon grows the panel by exactly one row.

Current numbers: 274 px tall with six weapons, 294 px including margins, against
`MIN_WINDOW_HEIGHT = 300` - the weapon rows are packed (`HUD_WEAPON_ROW_SPACING
= 16`, `HUD_WEAPON_FONT_SIZE = 14`) precisely so the arsenal stays visible at
the smallest window the game allows. `test_hud.py` pins that, because "six rows
made the HUD disappear entirely at the minimum window size" is the regression
this design was at risk of.

## Tuning

In `superasteroids/constants/ui.py`:

```python
HUD_WEAPON_TABLE_HEADER = "Weapons"  # label above the table
HUD_WEAPON_FONT_SIZE = 14            # rows sit tighter than stat lines
HUD_WEAPON_ROW_SPACING = 16          # px per row: the panel-height knob
HUD_WEAPON_LABEL_WIDTH = 112         # px column for "<hotkey> <name>"
HUD_WEAPON_POWER_WIDTH = 18          # px column for "L<power>"
HUD_CHARGE_BAR_BG = DARK_GRAY        # the empty trough
HUD_UNEARNED_LABEL_COLOR = GRAY      # a slot you have not earned
HUD_ACTIVE_WEAPON_BORDER_COLOR = WHITE
HUD_ACTIVE_WEAPON_BORDER_WIDTH = 1   # 0 would remove the highlight
```

The bar width is not a constant: it is whatever is left of `HUD_WIDTH` after the
label and power columns (`hud.WEAPON_ROW_BAR_WIDTH`).

## Gotchas

* **A holster is not a level advance.** `holster()` keeps the charge;
  `reset_active()` refills it. Calling the wrong one either freezes a meter or
  hands out free charge.
* **`arsenal.active` is never None.** The starting weapon's slot is filled for
  the whole game and can never be given away, so the dozen `isinstance(...)`
  perk checks in `states/game.py` never have to null-check.
* **`select()` refuses; it does not half-switch.** An out-of-range index reads
  as an empty slot (`arsenal.slot(-1)`, `arsenal.slot(999)`), because the caller
  is a keyboard.
* **`acquire` with a name that has no slot** boosts the weapon in hand instead
  of raising. Slots and icon types come from the same table, so the only way to
  reach that branch is for the drop table and the catalogue to stop agreeing -
  and `test_weapon_registry.py` / `test_weapon_arsenal.py` are what stop that
  earlier.
* **Switching mid-hold does not fire**, and the outgoing effect is over. A
  player who holds space and taps `2` gets the new weapon *armed and waiting*,
  not firing. Same contract as the automatic switch a powerup pickup performs.
* **The `_spent` flag models a held key**, so holstering clears it: a holstered
  laser must not stay blocked waiting for a release that already happened while
  some other weapon was in hand.
* The HUD reads `charged` off the weapon **class** (`Weapon.CHARGED`) rather
  than off an instance, because it has to reserve a trough for a weapon that
  does not exist yet.
