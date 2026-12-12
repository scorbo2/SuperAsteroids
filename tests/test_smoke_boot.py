"""End-to-end boot checks: the real package, in a real subprocess.

These are the only tests here that run the game as a process rather than as
objects. That is deliberate: they are the tests that would notice a broken
import order, a constant that only exists after some other module loads, or a
startup path that needs a display nobody asked for. The spec's own definition of
success for ``--test`` is "terminate normally with exit code 0", which is exactly
what a subprocess can assert and an in-process test cannot.

Marked ``integration`` because each case pays for interpreter startup and a real
pygame init: ``pytest -m "not integration"`` skips them.
"""

import subprocess
import sys
from pathlib import Path

import pytest

import superasteroids
from superasteroids.constants import MIN_WINDOW_HEIGHT, MIN_WINDOW_WIDTH

REPO_ROOT = Path(superasteroids.__file__).resolve().parent.parent


def _run(*args, timeout=60):
    """Run the package as a module in a fully headless environment."""
    env = {
        "SDL_VIDEODRIVER": "dummy",
        "SDL_AUDIODRIVER": "dummy",
        "HOME": str(Path.home()),
        "PATH": "/usr/bin:/bin",
        "PYTHONPATH": str(REPO_ROOT),
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    return subprocess.run(
        [sys.executable, "-m", "superasteroids", *args],
        cwd=str(REPO_ROOT), env=env, capture_output=True, text=True,
        timeout=timeout,
    )


@pytest.mark.integration
class TestBoot:
    def test_test_mode_should_exit_zero_without_opening_a_window(self):
        # GIVEN the package launched with --test under the dummy drivers, THEN it
        # exits 0 on its own (the app self-terminates after 250 ms) and says
        # nothing on stderr. This is the spec's Stage 1 acceptance criterion:
        result = _run("--test", "--nosound")
        assert result.returncode == 0, result.stderr
        assert result.stderr == "", "a clean boot should be silent"

    def test_test_mode_should_boot_with_sound_enabled(self):
        # GIVEN --test WITHOUT --nosound, THEN the boot still succeeds headlessly.
        # The mixer must degrade quietly when the audio driver is a stub, because
        # sound defaults ON (spec: Sound) and a broken sound card is no reason for
        # the game to refuse to start:
        result = _run("--test")
        assert result.returncode == 0, result.stderr

    @pytest.mark.parametrize("flags", [
        ["--debug"],
        ["--debug", "--nosound"],
    ])
    def test_debug_mode_should_boot_the_same_way(self, flags):
        # GIVEN --debug (the cheat-key build), THEN startup is equally clean. The
        # flag reaches the app shell, not the game state, so a typo in its wiring
        # would only show up here:
        result = _run("--test", *flags)
        assert result.returncode == 0, result.stderr

    @pytest.mark.parametrize("flags", [
        ["--cheat"],
        ["--no-fuel"],
        ["--cheat", "--no-fuel", "--debug"],
    ])
    def test_the_issue_20_cheat_flags_should_boot_the_same_way(self, flags):
        # GIVEN either or both of issue #20's cheat modes, THEN the whole
        # package still boots cleanly. This is the only check that the flags
        # survive the real argparse run - the in-process tests hand parse_args
        # a list, and a hyphenated dest that main() misread would be an
        # AttributeError at startup rather than a failed assert:
        result = _run("--test", *flags)
        assert result.returncode == 0, result.stderr

    @pytest.mark.parametrize("flags", [
        ["--newtonian"],
        ["--newtonian", "--debug"],
    ])
    def test_the_issue_22_newtonian_flag_should_boot_the_same_way(self,
                                                                  flags):
        # GIVEN issue #22's flight-model flag, THEN the whole package still
        # boots cleanly. Same reasoning as the cheats' boot check: this is the
        # only place the flag survives a REAL argparse run:
        result = _run("--test", *flags)
        assert result.returncode == 0, result.stderr

    def test_the_help_text_should_exit_zero(self):
        # GIVEN --help, THEN argparse prints usage and exits 0 (the shell's
        # convention for "I was asked for help, not for a game"):
        result = _run("--help")
        assert result.returncode == 0
        assert "usage:" in result.stdout.lower()
        assert "--test" in result.stdout
        assert "--cheat" in result.stdout
        assert "--no-fuel" in result.stdout
        assert "--newtonian" in result.stdout

    def test_an_unknown_flag_should_exit_with_code_two(self):
        # GIVEN a flag the parser does not know, THEN the process fails with
        # argparse's usage-error code 2 rather than a traceback:
        result = _run("--hyperspace")
        assert result.returncode == 2
        assert "unrecognized arguments" in result.stderr

    def test_the_package_should_import_without_touching_a_display(self):
        # GIVEN a bare "import superasteroids" with NO SDL variables in the
        # environment at all, THEN the import succeeds. A module that called
        # pygame.init() or display.set_mode() at import time would break every
        # headless consumer (and this very test suite) - only main() may open a
        # window:
        result = subprocess.run(
            [sys.executable, "-c",
             "import superasteroids, pygame; "
             "print(pygame.display.get_init())"],
            cwd=str(REPO_ROOT),
            env={"HOME": str(Path.home()), "PATH": "/usr/bin:/bin",
                 "PYTHONPATH": str(REPO_ROOT)},
            capture_output=True, text=True, timeout=60,
        )
        assert result.returncode == 0, result.stderr
        # pygame prints its banner on import; the answer we asked for is last:
        assert result.stdout.strip().splitlines()[-1] == "False", \
            "import initialised pygame"

    def test_the_documented_entry_points_should_be_importable_by_name(self):
        # GIVEN the names the spec's "Key Classes and Functions" section tells a
        # reader to use, THEN each is importable from the module that documents
        # it. The package root deliberately exports nothing but __version__ (its
        # docstring: everything arrives as superasteroids.<module>), so this is
        # also the guard that the import ROOT convention the docs promise is the
        # real one:
        from superasteroids.app import SuperAsteroidsApp
        from superasteroids.cli import parse_args
        from superasteroids.constants import INITIAL_WINDOW_SIZE  # noqa: F401
        from superasteroids.entities.asteroid import Asteroid
        from superasteroids.entities.projectile import CannonProjectile
        from superasteroids.entities.ufo import UFO
        from superasteroids.effects.particles import ExplosionParticle
        from superasteroids.effects.starfield import Starfield
        from superasteroids.hud import draw_game_hud
        from superasteroids.score import ScoreTracker
        from superasteroids.sound import SoundManager
        from superasteroids.states import (
            GameModeState,
            GameOverState,
            GameState,
            HelpScreenState,
            PauseState,
            TitleScreenState,
        )
        from superasteroids.weapons import Weapon, make_weapon

        for cls in (SuperAsteroidsApp, Asteroid, UFO, CannonProjectile,
                    ExplosionParticle, Starfield, SoundManager, ScoreTracker,
                    GameModeState, GameState, TitleScreenState, PauseState,
                    GameOverState, HelpScreenState):
            assert isinstance(cls, type), cls
        assert callable(parse_args) and callable(draw_game_hud)
        assert callable(make_weapon)
        assert isinstance(Weapon, type)

    def test_the_window_defaults_should_honour_the_size_floor(self):
        # GIVEN the shipped window constants, THEN the initial window is legal
        # against the minimum the resize handler enforces. A starting size below
        # the floor would make the first resize event jump the window:
        from superasteroids.constants import INITIAL_WINDOW_SIZE
        assert INITIAL_WINDOW_SIZE[0] >= MIN_WINDOW_WIDTH
        assert INITIAL_WINDOW_SIZE[1] >= MIN_WINDOW_HEIGHT
