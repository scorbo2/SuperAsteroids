"""Player weapons.

All eight weapons (Cannon, Laser, Ramming Shield, Shrapnel Mines, Gravity
Wells, Homing Missiles, Tesla Arcs, Time Freeze) are live, with power levels
1-5 driven by powerup pickups. Since issue #2 the craft CARRIES all of them: ``WeaponArsenal`` owns
the slots and which one is in hand, while ``make_weapon`` materializes a single
weapon from its spec name (what powerup icons carry).

The catalogue (name -> class, the slot order, and the spoken name each weapon
says when it comes to hand) lives in ``weapons/catalogue.py`` and the slot
hotkeys in ``weapons/hotkeys.py``; both are re-exported here so callers keep
importing from the package.
"""

from superasteroids.weapons.arsenal import WeaponArsenal
from superasteroids.weapons.base import ChargedWeapon, Weapon
from superasteroids.weapons.cannon import Cannon
from superasteroids.weapons.catalogue import (
    DEFAULT_WEAPON_NAME,
    WEAPON_TYPES,
    WEAPON_VOICES,
    _WEAPONS,
    make_weapon,
    weapon_class,
    weapon_is_charged,
    weapon_voice,
)
from superasteroids.weapons.gravity_well import GravityWells
from superasteroids.weapons.hotkeys import (
    WEAPON_CYCLE_KEYS,
    WEAPON_CYCLE_STEPS,
    WEAPON_SLOT_KEYS,
    is_weapon_cycle_key,
    weapon_cycle_step,
    weapon_slot_for_key,
)
from superasteroids.weapons.laser import Laser
from superasteroids.weapons.mine import ShrapnelMines
from superasteroids.weapons.missiles import HomingMissiles
from superasteroids.weapons.shield import RammingShield
from superasteroids.weapons.tesla import TeslaArcs
from superasteroids.weapons.time_freeze import TimeFreezeWeapon

__all__ = [
    "DEFAULT_WEAPON_NAME",
    "WEAPON_CYCLE_KEYS",
    "WEAPON_CYCLE_STEPS",
    "WEAPON_SLOT_KEYS",
    "Cannon",
    "ChargedWeapon",
    "GravityWells",
    "HomingMissiles",
    "Laser",
    "RammingShield",
    "ShrapnelMines",
    "TeslaArcs",
    "TimeFreezeWeapon",
    "WEAPON_TYPES",
    "WEAPON_VOICES",
    "Weapon",
    "WeaponArsenal",
    "_WEAPONS",
    "is_weapon_cycle_key",
    "make_weapon",
    "weapon_class",
    "weapon_cycle_step",
    "weapon_is_charged",
    "weapon_slot_for_key",
    "weapon_voice",
]
