"""Asset-resolution guards.

These exist because audio loading is deliberately non-fatal: a missing asset
directory prints a warning and the game carries on, silently mute. A smoke test
that only checks the exit code cannot see that, so these assertions check the
filesystem instead - no mixer, no window, no audio device required.

Run from the project root with:

    python -m unittest discover -s tests -v
"""

import os
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from superasteroids.resources import ASSET_ROOT, SFX_DIR  # noqa: E402
from superasteroids.sound import ALL_SOUNDS  # noqa: E402

PACKAGE_DIR = Path(__file__).resolve().parent.parent / "superasteroids"


class AssetLayoutTests(unittest.TestCase):
    def test_sfx_directory_exists(self):
        """A moved/renamed asset dir used to mean 'warn and play silently'."""
        self.assertTrue(
            SFX_DIR.is_dir(),
            f"sound effects directory not found at {SFX_DIR}; assets must "
            f"live inside the superasteroids package",
        )

    def test_assets_stay_inside_the_package(self):
        """Assets must ship with the package, not sit at the repo root.

        Otherwise an install (or any move of the loading module) strands them.
        """
        self.assertTrue(ASSET_ROOT.is_relative_to(PACKAGE_DIR),
                        f"{ASSET_ROOT} is not inside {PACKAGE_DIR}")

    def test_every_declared_sound_has_a_file(self):
        """Every name the game can ask to play must exist on disk.

        ALL_SOUNDS may repeat a name (the per-level cannon/laser tuples reuse
        one file across several power levels), so compare as sets.
        """
        present = {path.stem for path in SFX_DIR.glob("*.wav")}
        missing = set(ALL_SOUNDS) - present
        self.assertFalse(missing, f"no .wav file for sound(s): {sorted(missing)}")

    def test_no_unreferenced_sound_files(self):
        """Catches a renamed constant leaving an orphaned file behind."""
        present = {path.stem for path in SFX_DIR.glob("*.wav")}
        orphans = present - set(ALL_SOUNDS)
        self.assertFalse(orphans,
                         f"sound file(s) nothing can play: {sorted(orphans)}")


if __name__ == "__main__":
    unittest.main()
