"""Module entry point for ``python -m superasteroids``.

Deliberately two lines of logic: all argument parsing and startup lives in
:mod:`superasteroids.cli` so it stays importable and testable.
"""

from superasteroids.cli import main

raise SystemExit(main())
