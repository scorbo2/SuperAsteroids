"""SuperAsteroids command-line interface.

Run the game from the project root with:

    python -m superasteroids [--test] [--debug] [--cheat] [--no-fuel]
                             [--newtonian] [--nosound]

``main`` takes ``argv`` so the argument contract stays testable; ``__main__``
is the only thing that turns its return code into a process exit.

This module is also where a flag STOPS being a flag: ``--nosound`` arrives at
the app as ``sound_on=True/False`` and ``--no-fuel`` as the app's unlimited-fuel
switch, so nothing deeper in the game has to read a command line. The cheats
(issue #20) stay plain booleans for the same reason ``--debug`` already does -
they configure a world, and only ``states/game.py`` builds one. Issue #22's
``--newtonian`` rides the same contract: a plain boolean the shell carries and
``GameState.__init__`` turns into the craft's friction rate.
"""

import argparse
import sys

from superasteroids.app import SuperAsteroidsApp


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m superasteroids",
        description="A derivative of the classic Asteroids arcade game.",
    )
    parser.add_argument(
        "--test",
        action="store_true",
        help="start the title screen, then exit after 250 ms with exit code 0 "
              "(confirms the game starts up correctly)",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="enable cheat hotkeys in Game Mode: C/L/S/M/G/H/T/Z spawn a "
             "Cannon/Laser/Shield/Mines/Wells/Missiles/Tesla/Time-freeze "
             "powerup, F spawns a fuel pod, U spawns an enemy UFO",
    )
    parser.add_argument(
        "--cheat",
        action="store_true",
        help="start every weapon type equipped at power level 5 (issue #20)",
    )
    parser.add_argument(
        "--no-fuel",
        action="store_true",
        help="unlimited fuel: the craft's tank stops going down (issue #20)",
    )
    parser.add_argument(
        "--newtonian",
        action="store_true",
        help="Newtonian flight (issue #22): the craft keeps its momentum when "
             "you release thrust - no friction, no automatic stop - while the "
             "maximum speed still applies",
    )
    parser.add_argument(
        "--nosound",
        action="store_true",
        help="start with sound off; F2 still toggles sound on/off at any time",
    )
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    app = SuperAsteroidsApp(
        test_mode=args.test,
        debug_mode=args.debug,
        # Issue #20's two cheat modes. They are booleans here and configuration
        # from here on: the app carries them, and the game state is the only
        # place that turns them into an arsenal and a fuel rate.
        cheat_mode=args.cheat,
        unlimited_fuel=args.no_fuel,
        # Issue #22's flight-model option. A boolean here and configuration
        # from here on, exactly like the two cheats: the app carries it, and
        # the game state turns it into the craft's friction rate.
        newtonian=args.newtonian,
        # Spec (Sound): sound defaults ON; --nosound starts it off.
        sound_on=not args.nosound,
    )
    return app.run()


if __name__ == "__main__":
    sys.exit(main())
