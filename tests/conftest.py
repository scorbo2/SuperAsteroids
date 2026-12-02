"""Shared pytest configuration and fixtures.

Hermeticity contract
-------------------
Every test in this directory runs against SDL's DUMMY video and audio
drivers, set here - before pytest imports a single test module, and therefore
before anything can ``import pygame``. Without this a test run on a desktop
machine would pop a real window, grab the real audio device, and (worse) pass
on a developer's box while failing on a headless one. Forcing the variables
rather than defaulting them is deliberate: the suite must be identical
everywhere, and no test has any business showing the user a window.

``pygame.init()`` runs once per session so fonts, the display, and the mixer
are all available to whichever test wants them (the game's own startup does
the same call; it is idempotent).

Game-state fixtures
-------------------
``game_state`` hands over a ``GameState`` already in the PLAYING phase with an
EMPTY field, and with every asteroid-impact drop roll pinned to a known value
(see ``game_state_factory``). Rules about the world are tested one object at a
time, so the field starts clear; the spawners and the level flow have their
own tests that build their own fields.
"""

import os

# Must precede any pygame import anywhere in the run, hence module level.
os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"

import os
import random
import sys

import pytest  # noqa: E402  (imports below need the SDL env above)
import pygame  # noqa: E402

import superasteroids.states.game as game_module  # noqa: E402
from superasteroids.states.game import GameState  # noqa: E402

# A conftest is imported before pytest's prepend import mode puts this
# directory on sys.path for the first test module, so the shared fakes are
# made importable by hand here (and thereby in every test module too).
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fakes import (  # noqa: E402
    FakeApp,
    FakeAsteroid,
    FakeCraft,
    FakeDrop,
    FakeUfo,
)


@pytest.fixture(scope="session", autouse=True)
def pygame_headless():
    """One pygame init for the whole session, on the dummy drivers.

    Deliberately never ``pygame.quit()``: surfaces, fonts, and cached glyph
    surfaces outlive individual tests (the game caches fonts and powerup
    labels module-globally), and tearing the library down mid-session would
    only poison whichever test runs next.
    """
    pygame.init()
    return pygame


# ------------------------------------------------------------- doubles

@pytest.fixture
def fake_app():
    """A ``SuperAsteroidsApp`` stand-in that records transitions and sounds."""
    return FakeApp()


@pytest.fixture
def fake_asteroid():
    return FakeAsteroid


@pytest.fixture
def fake_ufo():
    return FakeUfo


@pytest.fixture
def fake_drop():
    """A powerup icon / fuel pod stand-in (both are duck-typed alike)."""
    return FakeDrop


@pytest.fixture
def fake_craft():
    return FakeCraft


@pytest.fixture
def surface():
    """A real 800x600 surface for the draw tests that check pixels."""
    return pygame.Surface((800, 600))


# ------------------------------------------------------------- randomness

@pytest.fixture
def stub_random(monkeypatch):
    """Replace a module's ``random`` with a seeded ``random.Random``.

    Usage: ``rng = stub_random(asteroid_module)``. The entities all do
    ``import random`` and call ``random.uniform(...)``, so swapping the module
    attribute for a ``Random`` instance redirects every draw that module makes
    - and monkeypatch puts the real module back afterwards.

    Use it when the test cares about WHAT was random (a shape, a heading);
    use ``game_state_factory``'s ``drop_roll`` when it cares about whether a
    random ROLL succeeded.
    """
    def stub(module, seed=1234):
        rng = random.Random(seed)
        monkeypatch.setattr(module, "random", rng)
        return rng

    return stub


# ------------------------------------------------------------ game state

# Every world list the game state owns. A test's "GIVEN an empty field" is
# this tuple, and a spawner test's "GIVEN the field the game just built" is
# its absence - so the two never drift apart as weapons are added.
WORLD_LISTS = (
    "_asteroids", "_projectiles", "_ufo_projectiles", "_mines",
    "_mine_projectiles", "_missiles", "_wells", "_arcs", "_powerups",
    "_fuel_pods", "_ufos", "_particles",
)


@pytest.fixture
def game_state_factory(fake_app, monkeypatch):
    """Build a ``GameState`` with the world under this fixture's control.

    ``drop_roll`` pins ``random.random()`` in the game-state module, so the
    powerup/fuel-pod rolls that every asteroid impact makes cannot add a drop
    a test is not about. Pass 1.0 (the default) for "never drops", 0.0 for
    "always drops", or None to leave randomness alone.
    """
    def make(phase=GameState.PHASE_PLAYING, drop_roll=1.0, clear_field=True):
        if drop_roll is not None:
            monkeypatch.setattr(game_module.random, "random",
                                lambda: drop_roll)
        state = GameState(fake_app)
        state._phase = phase
        if clear_field:
            for name in WORLD_LISTS:
                setattr(state, name, [])
        return state

    return make


@pytest.fixture
def game_state(game_state_factory):
    """A playing-phase game: empty field, craft at the screen centre, and
    asteroid impacts that never release a powerup or fuel pod."""
    return game_state_factory()


@pytest.fixture
def no_saucer_payout(game_state, monkeypatch):
    """Take the issue #3 payout out of a saucer's death.

    Killing a saucer now pops 1-3 drops and one spawn cue each, which is pure
    noise for a test that is about something else (which of five targets a mine
    burst reaps, say) - and noise is what turns a sharp ``== []`` assertion
    into a mushy ``len(...) >= 1`` one. Tests that ARE about the payout leave
    this fixture alone and read the drops.
    """
    # The payout is a world event now (``states/field.py`` owns the verb that
    # pays it), so the seam to mute is on the field, not on the game state.
    monkeypatch.setattr(game_state._field, "spawn_ufo_rewards",
                        lambda _x, _y: None)
    return game_state


@pytest.fixture
def keep_level_alive(game_state, fake_asteroid):
    """Park one stationary rock so ``update()`` cannot advance the level.

    An EMPTY asteroid field is the level-advance trigger, so any test that
    drives frames for some other reason needs one rock on screen - and the
    tests that DO advance the level are the ones that deliberately leave the
    field clear.
    """
    rock = fake_asteroid(60.0, 60.0)
    game_state._asteroids.append(rock)
    return rock


@pytest.fixture
def real_missile():
    """Build real homing missiles (they carry radius, fuel, and ``touching``).

    There is no fake for these: the missile passes are exactly the code a fake
    would let drift out of sync with the entity, so the tests use the real
    ``HomingMissile`` and the entity's own behaviour is covered in
    ``tests/test_homing_missiles.py``.
    """
    from superasteroids.entities.missile import HomingMissile

    def make(x, y, **kwargs):
        kwargs.setdefault("vx", 0.0)
        kwargs.setdefault("vy", 0.0)
        kwargs.setdefault("angle", 0.0)
        return HomingMissile(x=x, y=y, **kwargs)

    return make
