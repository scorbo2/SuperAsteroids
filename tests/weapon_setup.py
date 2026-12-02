"""Shared arsenal setup for tests (issue #2).

White-box tests used to hand a ``GameState`` its weapon directly
(``state._weapon = make_weapon("Shield", power_level=3)``). The craft now
carries a whole arsenal, so the honest way to reach the same starting point is
the arsenal's own API: ``acquire`` the type (which is what a powerup icon does)
and feed it up to the power level the test is about. ``equip`` is that two-step,
spelled once, so no test has to know how the slots are indexed.

Note the one rule that carries over from the game: equipping a type the arsenal
already owns raises its power and can never lower it, exactly as it does for the
player. Every helper here therefore starts from a fixture's fresh arsenal
(only the starting weapon in it), which is a state a game can really reach.
"""

from superasteroids.constants import MAX_WEAPON_POWER


def equip(state, weapon_name, power_level=1):
    """Put ``weapon_name`` in ``state``'s arsenal at ``power_level``, in hand.

    Idempotent on purpose: arming a weapon the arsenal already owns just draws
    it and tops its power up to the requested level, so two ``equip`` calls can
    never quietly hand a test an extra power level. (``acquire`` - the icon
    pickup - is the one that always boosts, and tests that are ABOUT that
    pickup call it directly.)

    A ``power_level`` the game cannot represent is a broken TEST, so it raises
    rather than quietly handing back a different weapon - and rather than
    spinning forever (PR #5's Copilot find): ``Weapon.boost()`` clamps at
    ``MAX_WEAPON_POWER`` and ``Weapon.power()`` reports that clamp, so a bare
    ``while power() < requested`` top-up never terminates once the two meet.

    Returns the weapon object so the test can keep poking it (charge, firing
    flags) after it joined the arsenal - the same object the arsenal holds.
    """
    if not 1 <= power_level <= MAX_WEAPON_POWER:
        raise ValueError(
            f"{weapon_name} has no power level {power_level}: the game equips "
            f"weapons from 1 to {MAX_WEAPON_POWER}. Ask for a level the game "
            f"can build, or the test is asserting on a weapon that cannot "
            f"exist.")
    arsenal = state._arsenal
    slot = arsenal.names.index(weapon_name)
    weapon = arsenal.slot(slot)
    if weapon is None:
        weapon = arsenal.acquire(weapon_name)
    else:
        arsenal.select(slot)
    # Bounded by construction, not by the validation above (which a future edit
    # could easily relax): the boost can never move the reported power past the
    # cap, so the cap belongs in the exit condition. A test helper is allowed to
    # fail an assertion; it is not allowed to eat a CI runner.
    while (weapon.power() < power_level
           and weapon.power() < MAX_WEAPON_POWER):
        weapon.boost()
    return weapon
