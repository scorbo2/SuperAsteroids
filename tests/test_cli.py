"""Command-line contract tests.

The argument parser moved from the deleted top-level main.py into
superasteroids.cli as part of the packaging change, so its flag mapping is
pinned here. parse_args is pure, so no window or mixer is needed.

Run from the project root with:

    python -m unittest discover -s tests -v
"""

import os
import re
import unittest

import pygame
import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from superasteroids import cli as cli_module  # noqa: E402
from superasteroids.cli import main, parse_args  # noqa: E402
from superasteroids.states.debug import (  # noqa: E402
    FUEL_POD_KEY,
    SAUCER_KEY,
    WEAPON_ICON_KEYS,
)
from superasteroids.weapons import WEAPON_TYPES  # noqa: E402


class ParseArgsTests(unittest.TestCase):
    def test_defaults_are_all_off(self):
        args = parse_args([])
        self.assertFalse(args.test)
        self.assertFalse(args.debug)
        self.assertFalse(args.cheat)
        self.assertFalse(args.no_fuel)
        self.assertFalse(args.newtonian)
        self.assertFalse(args.nosound)

    def test_sound_defaults_on(self):
        """Spec: sound is ON unless --nosound is given."""
        self.assertTrue(not parse_args([]).nosound)
        self.assertTrue(parse_args(["--nosound"]).nosound)

    def test_each_flag_is_independent(self):
        args = parse_args(["--test", "--debug"])
        self.assertTrue(args.test)
        self.assertTrue(args.debug)
        self.assertFalse(args.cheat)
        self.assertFalse(args.no_fuel)
        self.assertFalse(args.nosound)

    def test_cheat_flag_is_off_unless_asked_for(self):
        """Issue #20: --cheat equips the whole rack; saying nothing does not.

        The flag is a plain boolean all the way to the app shell, so this is
        the whole contract at this layer - what it CONFIGURES is pinned in
        test_game_state_core.py::TestCheatModes.
        """
        self.assertTrue(parse_args(["--cheat"]).cheat)
        self.assertFalse(parse_args([]).cheat)

    def test_no_fuel_flag_lands_on_the_no_fuel_dest(self):
        """Issue #20: --no-fuel (with the hyphen) is the unlimited-fuel switch.

        argparse turns the hyphen into ``no_fuel``, and main() reads exactly
        that name to build the app's ``unlimited_fuel`` switch - a typo here is
        an AttributeError at startup, so the attribute is the assertion.
        """
        self.assertTrue(parse_args(["--no-fuel"]).no_fuel)
        self.assertFalse(parse_args([]).no_fuel)

    def test_both_cheat_flags_may_be_combined(self):
        """Issue #20's two cheats are independent switches, and the obvious
        way to play with them is together."""
        args = parse_args(["--cheat", "--no-fuel"])
        self.assertTrue(args.cheat)
        self.assertTrue(args.no_fuel)

    def test_newtonian_flag_is_off_unless_asked_for(self):
        """Issue #22: --newtonian hands the craft a frictionless sky.

        A plain boolean to the shell like the other world switches; the RATE
        it becomes on the craft is pinned in
        test_player_craft.py::TestNewtonianFlight.
        """
        self.assertTrue(parse_args(["--newtonian"]).newtonian)
        self.assertFalse(parse_args([]).newtonian)

    def test_unknown_flag_is_rejected(self):
        """argparse exits 2 on a bad flag rather than silently ignoring it."""
        with self.assertRaises(SystemExit) as caught:
            parse_args(["--nope"])
        self.assertEqual(caught.exception.code, 2)


# --------------------------------------------------------- flag -> app wiring

def _app_kwargs_for(monkeypatch, argv):
    """The kwargs ``main(argv)`` handed to the app shell.

    The CLI's whole job is that translation, and the real shell opens a window
    and inits the mixer to do it, so the shell is replaced by a recorder.
    """
    built = {}

    class RecordingApp:
        def __init__(self, **kwargs):
            built.update(kwargs)

        def run(self):
            return 0

    monkeypatch.setattr(cli_module, "SuperAsteroidsApp", RecordingApp)
    assert main(argv) == 0, "main should hand the shell's exit code back"
    return built


def test_main_should_hand_the_cheat_flags_to_the_app_shell(monkeypatch):
    """Issue #20: the flags are only useful once they reach the shell.

    This pins the ONE translation the CLI owns (``--cheat`` -> ``cheat_mode``,
    ``--no-fuel`` -> ``unlimited_fuel``). What the shell does with them is
    ``test_app.py``, and what the game state builds from them is
    ``test_game_state_core.py::TestCheatModes``.
    """
    # WHEN the two cheats are asked for, THEN they arrive named for what they
    # configure, not as the hyphenated command-line spellings:
    built = _app_kwargs_for(monkeypatch, ["--cheat", "--no-fuel"])
    assert built["cheat_mode"] is True
    assert built["unlimited_fuel"] is True


def test_an_ordinary_run_should_ask_for_no_cheats(monkeypatch):
    """The inert case, spelled out because a default that drifted would hand
    every player the whole rack without a single flag being raised."""
    built = _app_kwargs_for(monkeypatch, [])
    assert built["cheat_mode"] is False
    assert built["unlimited_fuel"] is False


def test_main_should_hand_newtonian_to_the_app_shell(monkeypatch):
    """Issue #22 rides the CLI's one translation job: the flag arrives at the
    shell named for what it configures, not as its hyphenated spelling."""
    built = _app_kwargs_for(monkeypatch, ["--newtonian"])
    assert built["newtonian"] is True


def test_an_ordinary_run_should_keep_the_craft_under_friction(monkeypatch):
    """The inert case: no flag, an honest sky. Same reasoning as the cheats'
    inert case - a default that drifted would hand every player a frictionless
    ship without a single flag being raised."""
    built = _app_kwargs_for(monkeypatch, [])
    assert built["newtonian"] is False


# --------------------------------------------------------------- --debug help

def _help_text(monkeypatch, capsys):
    """The full ``--help`` output, unwrapped.

    argparse wraps its help at the terminal width, which would split the very
    lists this file is about to assert on across two lines. ``COLUMNS`` is the
    knob argparse's formatter reads (through ``shutil.get_terminal_size``), so
    asking for a wide terminal is how the lists stay one string - and it keeps
    the assertions about WORDS rather than about a column count.
    """
    monkeypatch.setenv("COLUMNS", "240")
    with pytest.raises(SystemExit) as caught:
        parse_args(["--help"])      # --help is argparse's exit-0 path
    assert caught.value.code == 0
    return capsys.readouterr().out


def _option_help(help_text, option):
    """The help argparse printed for ONE option, continuation lines joined.

    Asserting on one option's own block - rather than on the whole screen - is
    what keeps this file's guard honest: the usage line and the other options
    contain their own slash-separated text (``--nosound`` says "sound on/off"),
    and a scan of the whole page finds those too.
    """
    lines = help_text.splitlines()
    first = next(index for index, line in enumerate(lines)
                 if line.lstrip().startswith(option))
    block = [lines[first].split(option, 1)[1]]
    for line in lines[first + 1:]:
        # The next option, or the blank line that ends the section:
        if not line.strip() or line.lstrip().startswith("-"):
            break
        block.append(line)
    return " ".join(part.strip() for part in block)


def test_the_debug_help_should_advertise_every_cheat_key(capsys, monkeypatch):
    """``--help`` used to advertise six of the eight cheat keys.

    The map in ``states/debug.py`` grew a Tesla key and a Time-freeze key and
    the help string did not - the kind of lie only a test that reads the OTHER
    table can catch. So the advertised letters are asserted against
    ``WEAPON_ICON_KEYS`` itself, in the map's own order. The weapon words are
    checked for COUNT only: their spellings here are shorthand ("Shrapnel
    mines" is advertised as "Mines"), which no table can derive.
    """
    # GIVEN the --debug option's own help, WHEN its two slash-separated lists
    # are pulled out of it, THEN they are the map's letters and one word per
    # weapon:
    debug_help = _option_help(_help_text(monkeypatch, capsys), "--debug")
    letter_run, weapon_run = re.findall(
        r"[A-Za-z][A-Za-z-]*(?:/[A-Za-z][A-Za-z-]*)+", debug_help)

    assert letter_run.split("/") == [
        pygame.key.name(key).upper() for key, _name in WEAPON_ICON_KEYS]
    assert len(weapon_run.split("/")) == len(WEAPON_TYPES), (
        f"{weapon_run} does not name every weapon")


def test_the_debug_help_should_promise_the_fuel_pod_and_the_saucer_keys(
        capsys, monkeypatch):
    """The two non-weapon cheats, pinned the same way.

    ``F`` and ``U`` are the oldest bindings in the debug map (they predate the
    weapon list) and the two a rebinding is most likely to move - the Time
    freeze's badge is ``F``, which ``states/debug.py`` explains at length, so
    the day that collision is resolved the help text has to move with it.
    """
    debug_help = _option_help(_help_text(monkeypatch, capsys), "--debug")

    for key, promise in ((FUEL_POD_KEY, "spawns a fuel pod"),
                         (SAUCER_KEY, "spawns an enemy UFO")):
        letter = pygame.key.name(key).upper()
        assert f"{letter} {promise}" in debug_help, (
            f"the {promise} cheat is bound to {letter}; --help says otherwise")


if __name__ == "__main__":
    unittest.main()
