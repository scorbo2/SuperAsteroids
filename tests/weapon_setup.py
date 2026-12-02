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

def equip(state, weapon_name, power_level=1):
    """Put ``weapon_name`` in ``state``'s arsenal at ``power_level``, in hand.

    Idempotent on purpose: arming a weapon the arsenal already owns just draws
    it and tops its power up to the requested level, so two ``equip`` calls can
    never quietly hand a test an extra power level. (``acquire`` - the icon
    pickup - is the one that always boosts, and tests that are ABOUT that
    pickup call it directly.)

    Returns the weapon object so the test can keep poking it (charge, firing
    flags) after it joined the arsenal - the same object the arsenal holds.
    """
    arsenal = state._arsenal
    slot = arsenal.names.index(weapon_name)
    weapon = arsenal.slot(slot)
    if weapon is None:
        weapon = arsenal.acquire(weapon_name)
    else:
        arsenal.select(slot)
    while weapon.power() < power_level:
        weapon.boost()
    return weapon
