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
weapon in hand. Icons grow the arsenal; number keys and TAB switch hands;
nothing is ever thrown away.

## Where it lives

| Concern | Module |
| --- | --- |
| Slots, selection, acquire/boost, holster rules | `superasteroids/weapons/arsenal.py` |
| Type name -> class, slot order, "is it charged?" | `superasteroids/weapons/catalogue.py` |
| Charge/holster state machine | `superasteroids/weapons/base.py` |
| Hotkey branches, press routing | `superasteroids/states/game.py` |
| The cycle rule (`cycle_forward`) | `superasteroids/weapons/arsenal.py` |
| Changing hands + the spoken name that goes with it | `states/field.py` (`select_weapon_slot`, `cycle_weapons`, `acquire_weapon`) |
| Weapon name -> spoken clip | `superasteroids/weapons/catalogue.py` (`WEAPON_VOICES`), files in `assets/speech/` |
| The weapon block on screen | `superasteroids/hud.py` (`CurrentWeaponStatus`, `WeaponIconStatus`) |
| Layout knobs | `superasteroids/constants/ui.py` |

`WeaponArsenal` knows nothing about asteroids, saucers, or the frame order, and
`GameState` knows nothing about slot bookkeeping. The game state asks one
question of the arsenal, over and over: `arsenal.active` - the weapon in hand.

```python
self._arsenal = WeaponArsenal(WEAPON_TYPES, DEFAULT_WEAPON_NAME)
```

## Hotkeys

Slot order is `WEAPON_TYPES`, which **is** the powerup drop table
(`constants/powerups.py`) - so the icons, the HUD icon row, and the hotkeys
all come from one list. Adding a weapon type gives it a slot, a hotkey, and an
icon without touching any of the three files that display them.

| Key | Weapon | Key | Weapon |
| --- | --- | --- | --- |
| `1` | Cannon | `6` | Homing missiles |
| `2` | Laser | `7` | Tesla arcs |
| `3` | Ramming shield | `8` | Time freeze |
| `4` | Shrapnel mines | `9` | reserved (bound, no weapon yet) |
| `5` | Gravity wells | | |

The numpad digits are aliases (`K_KP_1`... `K_KP_9`). Key `9` is claimed now so
that a ninth weapon does not have to share or steal a binding later.

**TAB** (issue #6) cycles the EARNED slots in order, wrapping, and **Shift+TAB**
walks the same ring backwards. Unearned slots are skipped, never landed on, so
unlike a digit, TAB can never be a silent miss - with only the starting cannon
earned it simply does nothing, in either direction. The rules live in
`WeaponArsenal.cycle_forward()` / `cycle_backward()` (the arsenal owns slot
selection); the bindings live in `weapons/hotkeys.py` as `WEAPON_CYCLE_STEPS`
- `"TAB with Shift held" means one step back, `"TAB"` means one step forward,
first match wins - and `WEAPON_CYCLE_KEYS`, which is derived from those rows
and answers the game state's cheap "does this key cycle at all?" gate.

Shift is only load-bearing for TAB. A digit with Shift held still selects its
own slot, because the digits are direct addresses and no modifier is allowed to
move one.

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

## And it says its name

Every switch is also an announcement: the weapon that came to hand says so out
loud (`assets/speech/`, one clip per type - eight of them). The rule is one
sentence and it lives in exactly one place - `GameField._announce_hand`,
called by the three hand-changing verbs (`select_weapon_slot`,
`cycle_weapons`, `acquire_weapon`):

> if the weapon in hand is a DIFFERENT TYPE than it was, play that type's clip.

Which makes the silent cases consequences rather than special cases: a hotkey
for a slot that was never earned (the arsenal refuses the switch), a digit
re-pressed for the weapon already held, `TAB` on an arsenal of one, and - the
subtle one - **an icon of the weapon you are already holding**. That last pickup
is a power boost, not a switch: the player hears the collection cue and no name.

Two details worth knowing before touching it:

* **A pickup plays two sounds, never one instead of the other.** The
  `powerup_collected` cue is the event and the spoken name is the information;
  `collect_drops` plays the cue and the field verb adds the name on top.
* **The announcement belongs to the field verb, not to the key handler.** That
  is why `handle_events` calls `field.select_weapon_slot(...)` instead of
  `arsenal.select(...)`, and why `_cycle_weapon` hands its `+1`/`-1` to
  `field.cycle_weapons(...)`: three routes into the arsenal (digit, `TAB`,
  icon) share one implementation of "and say it". `WeaponArsenal` itself stays
  ignorant of sound, like everything else in the world layer - which also means
  mutating the arsenal directly skips the announcement, so use the verbs.

The type -> clip mapping is `weapons/catalogue.py::WEAPON_VOICES`, keyed by the
same `Weapon.NAME` string the icons and the HUD carry. The file stems are slot
numbers plus a marketing label (`3-ramming-shield` for `NAME = "Shield"`), so
there is no naming convention to derive - the table is the mapping, and
`tests/test_weapon_registry.py` pins that every weapon type has a row. Playback
itself is ordinary `SoundManager.play()`, with one exception: a voice stops the
voice before it, so rapid switching cannot layer two names into mush (effects
are never ducked). See `assets/speech/README.md`.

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

## The HUD's weapon block (issue #6)

Issue #2's table grew one row per weapon type and the panel crowded with every
weapon added. Issue #6 replaced it with FOUR permanent rows that END the
panel - below the stat lines and the `Fuel:` bar:

```
 Weapons
+----------------------------+
| 2 Laser: L2                |   <- in hand: its own colour, readable font
| ##############.......      |   <- its charge bar (row reserved when blank)
| (C)(L)(S)(M)(G)(H)(T)      |   <- one icon per type; frame = in hand
+----------------------------+
```

* The weapon in hand prints at `HUD_FONT_SIZE` as
  "`<hotkey> <name>: L<power>`" in the weapon's `LABEL_COLOR`. Issue #6's
  complaint was "too small to read"; that is what giving up the per-slot
  table bought back. Long names still shrink via the fit-to-width renderer.
* The charge row belongs to the weapon in hand only, and it stays **reserved**
  even when blank: nothing below it ever jumps, whether from switching hands
  or from a pickup.
* The icon row borrows the powerup's whole visual vocabulary (a circle with a
  white letter, from `POWERUP_COLORS`/`POWERUP_LETTERS`), so it reads as "the
  pickups, lined up". Acquired types wear their colour, unearned ones are
  `HUD_UNEARNED_ICON_COLOR` gray, and the weapon in hand gets the thin
  `HUD_ACTIVE_WEAPON_BORDER_*` square frame - white; issue #6 asked for light
  gray and the proposal overrules that (see `docs/hud_redesign.md`).
* The weapon block is the panel's LAST item and the `Fuel:` line sits above
  it. The spec's "the fuel line is always the last line" predates the icon
  row; a fuel bar trailing the arsenal read as part of the weapon display,
  so it moved up (also recorded in `docs/hud_redesign.md`).

### The panel height stopped caring about the weapon count

`hud.hud_panel_height(data)` still computes the height and the "hide the HUD
when the window is too small" rule (spec: resize handling) still measures that
same number - but the weapon block contributes a FIXED four rows (three text
lines plus `HUD_WEAPON_ICON_ROW_HEIGHT`) whatever the arsenal holds. A new
weapon type only shrinks the icons inside the row: `weapon_icon_layout` packs
them evenly across the panel's inner width (minimum gap
`HUD_WEAPON_ICON_GAP`, diameter floored at what a letter fits in and capped
at `HUD_WEAPON_ICON_MAX_SIZE`). `hotkeys.py` claiming digits `1`-`9` is what
bounds the shrink: nine icons (about 16 px each at this panel width) is the
worst case by construction.

Current numbers: 240 px tall, 260 px including margins, against
`MIN_WINDOW_HEIGHT = 300` - 40 px of slack where the seven-row table had 4.
`test_hud.py` pins that the height is the SAME for three-, seven- and
nine-weapon arsenals (replacing issue #2's "grows by one row per slot" rule),
and that unearned icons are gray while acquired ones wear their weapon's
colour.

## Tuning

In `superasteroids/constants/ui.py`:

```python
HUD_WEAPON_TABLE_HEADER = "Weapons"  # label above the block
HUD_TABLE_HEADER_LINES = 1           # lines the header occupies
HUD_WEAPON_LINES = 2                 # weapon-in-hand + reserved charge line
HUD_WEAPON_ICON_GAP = 4              # minimum gap between icons
HUD_WEAPON_ICON_MAX_SIZE = 22        # cap on one icon's diameter
HUD_WEAPON_ICON_ROW_HEIGHT = 26      # the icon row's panel contribution,
                                     # constant whatever the weapon count
HUD_CHARGE_BAR_BG = DARK_GRAY        # the empty trough
HUD_UNEARNED_ICON_COLOR = GRAY       # a type not collected yet
HUD_ACTIVE_WEAPON_BORDER_COLOR = WHITE  # issue #6 said light gray; the
                                        # proposal overrules it (see
                                        # docs/hud_redesign.md)
HUD_ACTIVE_WEAPON_BORDER_WIDTH = 1   # 0 would remove the highlight
```

The charge bar spans the panel's inner width (`hud.CHARGE_BAR_X` /
`CHARGE_BAR_WIDTH`), and the icon geometry is derived - `hud.weapon_icon_layout`
does the packing, and the icon DIAMETER is what absorbs new weapon types.
There is deliberately no panel-height knob: the block is four rows.

## Gotchas

* **There is no Shift+TAB key to bind.** SDL hands that press over as `K_TAB`
  with `KMOD_SHIFT` inside `event.mod` (SDL 1.2's separate `K_STAB` keysym is
  long gone, and layouts whose XKB mapping reports Shift+Tab as `ISO_Left_Tab`
  are resolved to the same TAB key by SDL). So the direction lives in the
  modifier mask, and `hotkeys.weapon_cycle_step` is the only place allowed to
  read it. Two consequences: the mask has to come off the **event** - the press
  carries the modifiers it happened with - rather than from
  `pygame.key.get_mods()`, which is global state a headless test cannot answer
  faithfully; and a hand-built `pygame.event.Event(pygame.KEYDOWN, key=...)`
  has **no** `mod` attribute at all unless you pass one, which surfaces as an
  `AttributeError` in the cycling branch. The suite's `keydown()` helpers pass
  `mod=pygame.KMOD_NONE` for exactly that reason.
* **Holding TAB does not page through the arsenal.** Nothing in the project
  calls `pygame.key.set_repeat`, so SDL sends one `KEYDOWN` per press and one
  press is one step - in either direction. A player who holds TAB to "scroll"
  gets one weapon and a pressed key; if that ever wants to change, it is a
  `set_repeat` call in `app.py` and a decision about whether the digits should
  repeat too.
* **Modifier matching is an ANY test** (`mods & held_mods`), so a Caps Lock or
  Num Lock latch neither turns a plain TAB backwards nor blocks it, and either
  Shift key works. What it cannot say is "both of these at once": a binding
  that needs Ctrl *and* Alt needs a new row shape, not a wider mask.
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
