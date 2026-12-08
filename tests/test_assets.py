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

from superasteroids.resources import (  # noqa: E402
    ASSET_ROOT,
    SFX_DIR,
    SPEECH_DIR,
)
from superasteroids.sound import ALL_SFX, ALL_SPEECH  # noqa: E402

# Every declared cue name against the directory it must be found in. Effects
# and spoken cues (weapon names, fuel warnings) are two folders on purpose (see
# assets/speech's README): different recording format, different naming scheme,
# and SoundManager looks in exactly one directory per kind.
DECLARED_IN = (
    ("effects", ALL_SFX, SFX_DIR),
    ("spoken cues", ALL_SPEECH, SPEECH_DIR),
)

PACKAGE_DIR = Path(__file__).resolve().parent.parent / "superasteroids"


class AssetLayoutTests(unittest.TestCase):
    def test_sfx_directory_exists(self):
        """A moved/renamed asset dir used to mean 'warn and play silently'."""
        self.assertTrue(
            SFX_DIR.is_dir(),
            f"sound effects directory not found at {SFX_DIR}; assets must "
            f"live inside the superasteroids package",
        )

    def test_speech_directory_exists(self):
        """The twelve spoken cues (eight weapon names, ``STOP``, three fuel
        warnings) need a home of their own.

        A missing speech folder is not fatal by design (the game switches
        weapons and reports a dry tank in silence), which is exactly why it is
        asserted here.
        """
        self.assertTrue(
            SPEECH_DIR.is_dir(),
            f"weapon voice directory not found at {SPEECH_DIR}",
        )

    def test_assets_stay_inside_the_package(self):
        """Assets must ship with the package, not sit at the repo root.

        Otherwise an install (or any move of the loading module) strands them.
        """
        self.assertTrue(ASSET_ROOT.is_relative_to(PACKAGE_DIR),
                        f"{ASSET_ROOT} is not inside {PACKAGE_DIR}")

    def test_every_declared_sound_has_a_file(self):
        """Every name the game can ask to play must exist in ITS OWN folder.

        Both declared tuples may repeat a name (the per-level cannon/laser
        tables reuse one file across several power levels), so compare as sets.
        Checking per folder rather than against the union matters: a voice
        declared as an effect (or shipped into the wrong folder) loads nothing,
        and the loader only warns.
        """
        for kind, declared, directory in DECLARED_IN:
            present = {path.stem for path in directory.glob("*.wav")}
            missing = set(declared) - present
            self.assertFalse(
                missing,
                f"no .wav in {directory} for {kind}: {sorted(missing)}",
            )

    def test_no_unreferenced_sound_files(self):
        """Catches a renamed constant leaving an orphaned file behind."""
        for kind, declared, directory in DECLARED_IN:
            present = {path.stem for path in directory.glob("*.wav")}
            orphans = present - set(declared)
            self.assertFalse(
                orphans,
                f"{kind} file(s) nothing can play in {directory}: "
                f"{sorted(orphans)}",
            )


if __name__ == "__main__":
    unittest.main()
