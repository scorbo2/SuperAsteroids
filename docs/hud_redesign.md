# HUD redesign (issue #6)

The HUD has grown more cluttered and less visually useful as the game has
grown. It's time to redesign the HUD to make it great again.

## Current state (before this proposal)

The HUD currently shows:

1. Current 1-based level number ("Level: 1")
2. Number of shots the player has fired ("Shots fired: 0")
3. Number of hits the player has landed ("Hits: 0")
4. The player's hit percentage rate ("Hit rate: 0%")
5. The player's dynamic nickname ("Nickname: New recruit")
6. A boolean indicator of audio status ("Sound: on")
7. The game timer ("Game time: 0:01")
8. A "Weapons" header label
9. N smaller-font rows, where N is the number of supported weapons.
  Each of these smaller-font rows displays: weapon hotkey number 1-N,
  weapon name, weapon power level, and charge bar if appropriate.
  Example: "1 Cannon L1"
10. A fuel indicator (label + fuel bar)

The problem is that the decision to show ALL weapon types in the
HUD at all times, with not-yet-acquired weapons rendered in dark
gray text, means that the HUD must have vertical room for all
N rows. This is proving more difficult as more weapon types are added.

## Proposed state

There should be **exactly four rows** to cover the weapons display:

1. The "Weapons" header label (same as before)
2. The current weapon number, name and power level (example: "1 Cannon: L1"),
  rendered in the weapon's own `LABEL_COLOR`. This row renders at
  `HUD_FONT_SIZE` (18 px), NOT the shrunken `HUD_WEAPON_FONT_SIZE` (14 px):
  recovering a readable font is the point of this exercise (issue #6's
  "too small to read"). Long names ("Homing missiles") rely on the
  existing `_fit_render` shrink-to-fit.
3. A row reserved for the charge bar (blank if not applicable).
  This row is always present even if empty, to prevent the next
  row from "jumping" up and down to accommodate a charge bar. The HUD
  height never changes - neither mid-game (switching weapons, acquiring
  a type) nor as weapon types are added. With the per-slot rows gone,
  the old column constants (`HUD_WEAPON_LABEL_WIDTH`,
  `HUD_WEAPON_POWER_WIDTH`) are retired and the charge bar spans the
  panel's full inner width, like the fuel bar.
4. A row of icons representing all weapon types. The active weapon
  should have a square 1px white border around it. Not-yet-acquired
  weapons should have a `GRAY` filled icon with a white letter indicating
  the weapon type. Acquired weapons should have an icon with the color
  of that weapon (light blue for laser, red for ramming shield, etc.
  from `POWERUP_COLORS`/`POWERUP_LETTERS` or the equivalent `LABEL_COLOR`
  already on `WeaponSlotStatus`).
  
The fourth row should be scaled such that the weapon icons can exist
in one horizontal row that fills the width of the HUD, with a reasonable
margin on either side and between each icon.

### Icon display

- Keep at least a 4px gap between icons
- Use the same left/right margins as for other HUD rows
- Scale icons as needed to fill the row horizontally, capped at a maximum
  icon size so a two-weapon arsenal does not paint dinner plates.
- The icon letters scale with the icon size (a fixed ratio of the
  diameter), so a 9-weapon row stays legible.
- The icon row's height contributes a CONSTANT height to
  `hud_panel_height` - the row height does not depend on the number of
  weapons. Weapon count only changes the icon diameter and spacing
  within that fixed row.
- Worst case is bounded: `hotkeys.py` claims only digits 1-9, so the
  arsenal is capped at nine icons (~16 px each in the 184 px content
  width).

## Benefits

- the player can see how many weapon types are available in the game,
  even if not yet acquired, by counting the icons in the row.
- the player can visually distinguished between weapons that have been
  acquired and weapons not yet acquired, by observing the color of the icons.
- the player can see at a glance which weapon is active by looking for
  the icon with a white square border around it.
- Adding a new weapon does not require additional vertical space. Instead,
  just scale the icon row down until an additional icon for the new weapon
  type fits into the same row as the others.

### Fuel line position

The fuel indicator (label + bar) moves from the bottom of the panel to
the line slot directly below the stat lines, ABOVE the "Weapons" header.
The weapon block is then the panel's last item, so the fuel bar no
longer reads as part of the arsenal (found in manual testing of the
first cut).

This deliberately overrides the original spec's "The fuel line is always
the last line in the HUD" (docs/SuperAsteroids2.md, Fuel): that sentence
predates the icon row, when "last" simply meant "below the one weapon's
lines". The invariant that survives is the one that mattered: the fuel
line's slot is fixed and nothing below it ever jumps.

### Deliberate deviation from issue #6

Issue #6 asks for a **light gray** border around the active weapon's
icon. We are overruling that and keeping the border **white**:
`HUD_ACTIVE_WEAPON_BORDER_COLOR` and `HUD_ACTIVE_WEAPON_BORDER_WIDTH`
(1 px) already exist from the current weapon table, white stays visible
even on the yellow Cannon icon, and reusing the constants means one
less tunable. Closing this issue should note the substitution.
  
## Additional change

This proposal also requests a new hotkey for the game:

- pressing TAB while in game mode should cycle through available
  (acquired) weapons in numerical order, from 1 through N. Pressing tab
  while the Nth weapon is selected will select weapon 1 (Cannon).
- Note that only acquired weapons are considered when pressing tab.
  If only one weapon is acquired (Cannon, as at the start of a new game),
  then pressing tab does nothing.
- Precisely: TAB advances to the **next acquired slot**, wrapping to the
  first acquired slot (today always the Cannon, because it is the
  starting weapon and can never be lost). Unacquired slots are skipped,
  never landed on - so TAB can never be a "harmless miss" the way a
  number key on an empty slot is.
- The tab key is gated to `PHASE_PLAYING` like the number keys. The
  cycling rule belongs in `WeaponArsenal`, since that owns slot-selection
  rules, and the key binding lives in `hotkeys.py` - not as a branch
  in `game.py`.
  
This new hotkey is in addition to, not instead of, the numeric hotkeys
that can be used to instantly select any desired weapon.

## Blast radius of this change

- Update the `new-weapon-type` skill (its "Step 10 - HUD" preaches one
  row per arsenal slot, panel height derived from the row count, and
  tightening `HUD_WEAPON_ROW_SPACING` - all of that becomes a lie).
  `AGENTS.md` needs nothing: its HUD lines ("HudData + build_hud_data +
  the drawing", "HudData is its vocabulary") survive the change as-is.
- Constants churn in `constants/ui.py` AND the `constants/__init__.py`
  facade (audited by `test_constants.py`'s no-`__all__`-drift guard):
  retire `HUD_WEAPON_LABEL_WIDTH`, `HUD_WEAPON_POWER_WIDTH`,
  `HUD_WEAPON_FONT_SIZE`, `HUD_WEAPON_ROW_SPACING` and
  `HUD_UNEARNED_LABEL_COLOR`; add the icon-row constants (gap, max
  icon size, fixed row height, unearned icon color).
- `hud.py`'s public column constants (`WEAPON_ROW_POWER_X`,
  `WEAPON_ROW_BAR_X`, `WEAPON_ROW_BAR_WIDTH`) exist *because* tests
  pixel-sample them; they and their tests are retired together, and
  the icon row gets its own public sampling helper.
- Tests: many rewrites, not just tweaks. `test_hud.py`'s weapon-table
  class is essentially re-specced (the row-per-slot, active-row-frame
  and per-row-bar tests pin behavior that no longer exists; e.g.
  `test_the_panel_height_should_grow_by_one_row_per_weapon_slot` is
  replaced by "panel height is the SAME at any weapon count").
  `tests/hud_setup.py` and the `HudData` readers in
  `test_game_state_core.py` and `test_homing_missiles.py` follow the
  `HudData` reshape.
- `hud.py` line order: the fuel line moves above the weapon block, and
  the icon-row geometry (currently derived from "the fuel line is
  always last") is re-anchored to "the icon row ends the panel".
  `test_hud.py`'s fuel-position pin follows (and must tell the fuel
  green apart from the Tesla icon's identical green by row width, not
  colour presence).
- Title screen control line: currently says "1-6: switch weapon",
  stale since Tesla Arcs spent the 7 slot - becomes
  "1-7 or TAB: switch weapon".
- `README.md`: the arsenal bullets ("`1`-`6` ... `7`-`9` reserved",
  "The HUD shows the whole arsenal at once, one row per slot ... a
  white frame", "panel height is now derived from the weapon count")
  all need rewriting, and TAB gets documented.
- `docs/weapon_switching.md`: the "The HUD's weapon table" and "The
  panel height is derived" sections are invalidated outright and get
  amended.

