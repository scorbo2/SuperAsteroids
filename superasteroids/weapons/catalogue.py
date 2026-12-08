"""The weapon catalogue: type name -> class, plus the slot order.

The weapon TYPE is carried through the game as a string (a powerup icon says
"Gravity wells", the HUD prints the same string, the arsenal indexes its slots
by it), so every name->class translation in the game happens here.

This lives in its own module rather than in ``weapons/__init__.py`` for one
reason: the arsenal needs the factory, and ``weapons/__init__.py`` re-exports
the arsenal. Keeping the catalogue below both means nobody has to care about
import order.

``WEAPON_TYPES`` is derived from ``POWERUP_TYPES`` - the drop table - because a
weapon that cannot drop cannot be collected, and the collected set and the
dropped set must be one table, not two that drift (see
tests/test_weapon_registry.py, which asserts they already agree).

One more name-keyed table lives here for the same reason: ``WEAPON_VOICES``,
the clip each weapon says when it comes to hand. A new weapon type registers
its class, its slot and its voice in this one file.
"""

from typing import Optional

from superasteroids.constants import POWERUP_TYPES
from superasteroids.sound import (
    SPEECH_CANNON,
    SPEECH_LASER,
    SPEECH_MINES,
    SPEECH_MISSILES,
    SPEECH_SHIELD,
    SPEECH_TESLA,
    SPEECH_TIME_FREEZE,
    SPEECH_WELLS,
)
from superasteroids.weapons.base import ChargedWeapon, Weapon
from superasteroids.weapons.cannon import Cannon
from superasteroids.weapons.gravity_well import GravityWells
from superasteroids.weapons.laser import Laser
from superasteroids.weapons.mine import ShrapnelMines
from superasteroids.weapons.missiles import HomingMissiles
from superasteroids.weapons.shield import RammingShield
from superasteroids.weapons.tesla import TeslaArcs
from superasteroids.weapons.time_freeze import TimeFreezeWeapon

# Powerup icons carry a weapon TYPE by name; this table turns that name back
# into a weapon class. The NAMES are the single source of truth (POWERUP_TYPES
# in constants/powerups.py uses the same strings).
_WEAPONS = {
    Cannon.NAME: Cannon,
    Laser.NAME: Laser,
    RammingShield.NAME: RammingShield,
    ShrapnelMines.NAME: ShrapnelMines,
    GravityWells.NAME: GravityWells,
    HomingMissiles.NAME: HomingMissiles,
    TeslaArcs.NAME: TeslaArcs,
    TimeFreezeWeapon.NAME: TimeFreezeWeapon,
}

# Every weapon type in the game, in slot order: slot 0's weapon is hotkey "1",
# and so on (issue #2). An eighth weapon only has to appear in POWERUP_TYPES to
# get its own slot, hotkey and HUD row.
WEAPON_TYPES = tuple(name for name, _color, _letter in POWERUP_TYPES)

# Each weapon's spoken name, played whenever it COMES TO HAND (a hotkey, a
# TAB cycle, or an icon that draws a different type - see GameField's
# hand-changing verbs). The keys are the same NAME strings the icons and the
# HUD carry; the values are the clips in assets/speech/, whose stems are slot
# numbers plus a short label, so this table (not a filename convention) is the
# mapping. ``tests/test_weapon_registry.py`` pins that every weapon type in
# WEAPON_TYPES has a row here.
WEAPON_VOICES = {
    Cannon.NAME: SPEECH_CANNON,
    Laser.NAME: SPEECH_LASER,
    RammingShield.NAME: SPEECH_SHIELD,
    ShrapnelMines.NAME: SPEECH_MINES,
    GravityWells.NAME: SPEECH_WELLS,
    HomingMissiles.NAME: SPEECH_MISSILES,
    TeslaArcs.NAME: SPEECH_TESLA,
    TimeFreezeWeapon.NAME: SPEECH_TIME_FREEZE,
}


# What a brand-new craft is holding (spec: Powerups - "the player starts with
# the cannon at level 1").
DEFAULT_WEAPON_NAME = Cannon.NAME


_DEFAULT_WEAPON_CLASS = _WEAPONS[DEFAULT_WEAPON_NAME]


def weapon_class(weapon_name: str) -> type:
    """The class of ``weapon_name``, falling back to the default weapon class.

    The fallback is a name the game should never ask for: it means the drop
    table and this catalogue stopped agreeing. Answering with the default
    weapon is still better than crashing mid-game over a string.
    """
    return _WEAPONS.get(weapon_name, _DEFAULT_WEAPON_CLASS)


def make_weapon(weapon_name: str, power_level: int = 1) -> Weapon:
    """A fresh weapon of ``weapon_name`` type at ``power_level``."""
    return weapon_class(weapon_name)(power_level)


def weapon_voice(weapon_name: str) -> Optional[str]:
    """The clip that says ``weapon_name`` out loud, or None if it has no voice.

    Unlike ``weapon_class`` this does NOT fall back to the cannon on an
    unknown name: a weapon nobody recorded a voice for should switch in
    silence, not announce "Cannon" every time the player draws something else.
    """
    return WEAPON_VOICES.get(weapon_name)


def weapon_is_charged(weapon_name: str) -> bool:
    """Does this weapon type own a charge bar?

    Answered from the CLASS so the HUD can ask about a slot the craft has not
    acquired yet (issue #2 reserves a row for every weapon type, earned or
    not)."""
    return issubclass(weapon_class(weapon_name), ChargedWeapon)
