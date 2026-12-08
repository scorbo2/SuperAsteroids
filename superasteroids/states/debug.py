"""The ``--debug`` cheat spawns (spec: "Debug option").

``C/L/S/M/G/H/T/Z`` drop a weapon icon, ``F`` a fuel pod, ``U`` a saucer. Only Game
Mode can honour them (every one of them needs the craft's position as its spawn
anchor) and only with ``--debug`` on - both of those are INPUT rules, so they
stay in ``GameState.handle_events`` while the spawns themselves live here.

What this module keeps is the part that has RULES in it. The saucer cap is a
property of the game rather than of whichever code path spawned, and a cheat
drop still keeps the spec's ``CRAFT_SPAWN_SAFE_DISTANCE`` clearance from the
ship: "debug" is not a licence to hand the player hardware sitting in their own
lap. Both rules are the ones the honest spawners follow, and keeping them next
to each other is what stops a cheat path from drifting away from the real one.

The letters are not invented here: they are the one-letter badges of the
weapons (``POWERUP_TYPES``, which ``tests/test_weapon_registry.py`` pins), so
the map below reads as weapon names.
"""

import random

import pygame

from superasteroids.constants import (
    CRAFT_SPAWN_SAFE_DISTANCE,
    DEBUG_SPAWN_ATTEMPTS,
    UFO_MAX_ACTIVE,
)
from superasteroids.entities import spawn_fuel_pod, spawn_ufo
from superasteroids.entities.powerup import Powerup
from superasteroids.position_utils import torus_distance
from superasteroids.sound import SFX_POWERUP_SPAWN

# The letter hotkeys and the weapon whose icon each one drops, in catalogue
# order. A table rather than a key-by-key ladder because its two columns are
# the whole contract, and a test can read them.
WEAPON_ICON_KEYS = (
    (pygame.K_c, "Cannon"),
    (pygame.K_l, "Laser"),
    (pygame.K_s, "Shield"),
    (pygame.K_m, "Shrapnel mines"),
    (pygame.K_g, "Gravity wells"),
    (pygame.K_h, "Homing missiles"),
    (pygame.K_t, "Tesla arcs"),
    # The eighth weapon's badge letter is F (issue #13), and F is ALREADY the
    # fuel-pod cheat from the original spec - so this one gets the next free
    # letter instead of a fight. ``spawn_for_key`` checks this table before
    # FUEL_POD_KEY, so claiming F here would silently delete the pod cheat
    # rather than both of them working (docs/time_freeze.md records the call).
    (pygame.K_z, "Time freeze"),
)
FUEL_POD_KEY = pygame.K_f
SAUCER_KEY = pygame.K_u


def spawn_for_key(field, key: int) -> bool:
    """Perform the cheat spawn bound to ``key``, or report that nothing is.

    The caller has already opened the two gates (--debug on, playing phase);
    this answers the binding and nothing else, which is why it takes the world
    rather than the game state.
    """
    for hotkey, weapon_name in WEAPON_ICON_KEYS:
        if key == hotkey:
            _spawn_powerup_icon(field, weapon_name)
            return True
    if key == FUEL_POD_KEY:
        _spawn_fuel_pod(field)
        return True
    if key == SAUCER_KEY:
        _spawn_saucer(field)
        return True
    return False


def _spawn_saucer(field) -> None:
    # Spec: 'U' spawns an enemy UFO "if not already at UFO cap" - the normal
    # 200px spawn clearance applies to cheat spawns too, and so does the level
    # scaling: a cheat saucer is as tough as the level it appeared on, which is
    # the only honest way to playtest issue #3.
    if len(field.ufos) >= UFO_MAX_ACTIVE:
        return
    width, height = field.app.screen.get_size()
    field.ufos.append(spawn_ufo(
        width, height, (field.craft.x, field.craft.y), field.level))


def _spawn_powerup_icon(field, weapon_name: str) -> None:
    width, height = field.app.screen.get_size()
    x, y = _spawn_point(field, width, height)
    field.powerups.append(Powerup(x, y, weapon_name))
    # A powerup icon has appeared - cheat or not, the same cue applies.
    field.play(SFX_POWERUP_SPAWN)


def _spawn_fuel_pod(field) -> None:
    # Like the powerup cheats: no cap, safe-distance placement, and the same
    # spawn cue (sfx/README defines it for "a powerup icon or fuel pod").
    width, height = field.app.screen.get_size()
    x, y = _spawn_point(field, width, height)
    field.fuel_pods.append(spawn_fuel_pod(x, y))
    field.play(SFX_POWERUP_SPAWN)


def _spawn_point(field, width: int, height: int) -> tuple:
    """A random screen point at least CRAFT_SPAWN_SAFE_DISTANCE from the craft
    (spec: --debug), falling back to any random point if a packed screen leaves
    no open spot (debug aid only - never a gameplay path)."""
    for _ in range(DEBUG_SPAWN_ATTEMPTS):
        x, y = random.uniform(0.0, width), random.uniform(0.0, height)
        if (torus_distance(x, y, field.craft.x, field.craft.y,
                           width, height) >= CRAFT_SPAWN_SAFE_DISTANCE):
            return (x, y)
    return (random.uniform(0.0, width), random.uniform(0.0, height))
