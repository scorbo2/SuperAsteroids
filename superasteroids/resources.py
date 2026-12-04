"""Asset location helpers.

Every bundled asset is addressed relative to this module rather than to the
process working directory or to an individual loading module. That keeps the
game runnable from any cwd, and it means an asset can never silently go missing
just because the code that loads it moved directories (the failure mode that
previously lived in ``sound.py``).

Loaders take a ``Path`` argument, so callers may override the directory (tests,
modded asset packs) without touching this module.
"""

from pathlib import Path

# Root of the package's bundled data (superasteroids/assets/).
ASSET_ROOT: Path = Path(__file__).resolve().parent / "assets"

# One sub-directory per asset kind. Sound effects are named by file base name,
# with no extension (see superasteroids/assets/sfx/README.md).
SFX_DIR: Path = ASSET_ROOT / "sfx"
# The spoken weapon names (see superasteroids/assets/speech/README.md). Kept
# apart from the effects because they are a different kind of asset: recorded
# speech in a different sample format, named after the weapon slot rather than
# after an event. They still go through the same SoundManager, so the global
# sound switch and the non-fatal load rules cover them for free.
SPEECH_DIR: Path = ASSET_ROOT / "speech"
