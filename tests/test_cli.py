"""Command-line contract tests.

The argument parser moved from the deleted top-level main.py into
superasteroids.cli as part of the packaging change, so its flag mapping is
pinned here. parse_args is pure, so no window or mixer is needed.

Run from the project root with:

    python -m unittest discover -s tests -v
"""

import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from superasteroids.cli import parse_args  # noqa: E402


class ParseArgsTests(unittest.TestCase):
    def test_defaults_are_all_off(self):
        args = parse_args([])
        self.assertFalse(args.test)
        self.assertFalse(args.debug)
        self.assertFalse(args.nosound)

    def test_sound_defaults_on(self):
        """Spec: sound is ON unless --nosound is given."""
        self.assertTrue(not parse_args([]).nosound)
        self.assertTrue(parse_args(["--nosound"]).nosound)

    def test_each_flag_is_independent(self):
        args = parse_args(["--test", "--debug"])
        self.assertTrue(args.test)
        self.assertTrue(args.debug)
        self.assertFalse(args.nosound)

    def test_unknown_flag_is_rejected(self):
        """argparse exits 2 on a bad flag rather than silently ignoring it."""
        with self.assertRaises(SystemExit) as caught:
            parse_args(["--nope"])
        self.assertEqual(caught.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
