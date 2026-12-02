"""SuperAsteroids: a derivative of the classic Asteroids arcade game.

This package is the single import root for all game code. Everything is
imported as ``superasteroids.<module>`` (e.g. ``superasteroids.game_constants``)
so no generic module name such as ``sound``, ``score`` or ``hud`` ever lands in
the global import namespace.

The game is launched as a module, not as a script::

    python -m superasteroids [--test] [--debug] [--nosound]

See :mod:`superasteroids.cli` for the command-line interface and
:mod:`superasteroids.app` for the application object.
"""

__version__ = "0.1.0"
