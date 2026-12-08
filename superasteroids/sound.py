"""Sound engine: load every effect from ``assets/sfx/`` and every spoken cue
(weapon names and fuel warnings) from ``assets/speech/`` into memory at
startup, and play one-shots plus the continuous loops (thrusters, UFO hum,
mine pulse).

Per the spec (SuperAsteroids2.md -> "Sound"):
  - all effects are loaded into memory when the game starts;
  - load errors and I/O errors are NOT fatal: a warning is logged for each
    file that fails and the game proceeds without that sound (if the audio
    device itself is unavailable, the game proceeds with no audio at all);
  - there is one global on/off switch, toggled with F2 from ANY mode, that
    persists until toggled again ("Sound" line in the HUD reports it);
  - ``--nosound`` does not disable the sound system, it just starts the
    switch off.

Loop discipline: the game state calls ``set_active_loops()`` with the set
of loops that should be audible right now (the thruster loop while the Up
key drives thrust OR while any homing missile is still burning fuel - a
spent missile coasts silently - and the UFO loop while at least one UFO is
active). The
mine-pulse sound is NOT a loop - it is a one-shot that fires once every
120 frames while at least one unactivated mine is "scanning" for a target
(the game state plays it as a discrete event). The app clears the set on
every pause / game-over / mode transition, so no loop can survive a frozen
or abandoned game. Toggling sound off stops every loop immediately;
toggling back on re-establishes whatever the game state asked for (the
per-frame sync call keeps that set current).
"""

import sys
from pathlib import Path

import pygame

from superasteroids.resources import SFX_DIR, SPEECH_DIR

# -------------------------------------------------------------------- names
# A sound is referenced by the base name of its file in assets/sfx/, with no
# extension. Keeping them as constants (instead of free strings at call sites) means a
# typo cannot silently no-op: it is a NameError, not a missing bang.

SFX_TITLE_SCREEN = "title_screen"
SFX_CANNON_L1 = "cannon_lvl1"
SFX_CANNON_L2 = "cannon_lvl2"
SFX_CANNON_L3 = "cannon_lvl3"
SFX_LASER_L1 = "laser_lvl1"
SFX_LASER_L2 = "laser_lvl2"
SFX_LASER_L3 = "laser_lvl3"
SFX_SHIELD_ACTIVATED = "shield_activated"
SFX_SHIELD_RAM = "shield_ram"
SFX_ASTEROID_SPLIT = "asteroid_split"
SFX_ASTEROID_DESTROYED = "asteroid_destroyed"
SFX_POWERUP_SPAWN = "powerup_spawn"
SFX_POWERUP_DESTROYED = "powerup_destroyed"
SFX_POWERUP_COLLECTED = "powerup_collected"
SFX_SHIP_DESTROYED_ASTEROID = "ship_destroyed_asteroid"
SFX_SHIP_DESTROYED_FRIENDLY_FIRE = "ship_destroyed_friendly_fire"
SFX_MINE_ACTIVATED = "mine_activated"
SFX_MINE_PULSE = "mine_pulse"
SFX_MINE_DETONATE = "mine_detonate"
# The fifth weapon's cues. Like the shield, one activation sound covers every
# power level; the second cue marks the well reaching the end of its life.
SFX_GRAVITY_WELL_ACTIVATED = "gravity_well_activated"
SFX_GRAVITY_WELL_COLLAPSED = "gravity_well_collapsed"
# The sixth weapon's launch cue. One cue per LAUNCH, not per rocket: a
# power-3+ salvo of two missiles is one press, one shot, one sound (and a
# missile being shot down has no cue at all - see constants/missiles.py).
SFX_MISSILE_LAUNCH = "missile_launch"
# The seventh weapon's cast cue. One crack per CAST, not per struck hazard
# - same once-per-press rule as the missile launch (spec: Tesla arcs).
SFX_TESLA_ZAP = "tesla_zap"
# The world's own clock while issue #13's freeze is holding: a tick-tock per
# second of frozen time, so "still frozen" reads as a sound and not only as a
# picture (docs/time_freeze.md -> "Audio").
SFX_TIME_FREEZE_TICK = "ticktock"
SFX_UFO = "ufo"
SFX_UFO_DESTROYED = "ufo_destroyed"
SFX_THRUSTERS = "thrusters"

# Cannon/laser fire sounds are indexed by the weapon's 0-based power level.
SFX_CANNON_BY_LEVEL = (SFX_CANNON_L1, SFX_CANNON_L2, SFX_CANNON_L3, SFX_CANNON_L3, SFX_CANNON_L3)
SFX_LASER_BY_LEVEL = (SFX_LASER_L1, SFX_LASER_L2, SFX_LASER_L3, SFX_LASER_L3, SFX_LASER_L3)

# ------------------------------------------------------------------- voices
# Each weapon says its own name when it comes to hand (docs/weapon_switching.md
# -> "And it says its name"). These clips live in assets/speech/, not
# assets/sfx/, and their file stems are the SLOT NUMBER plus a short label
# ("6-homing-missile"), which is why they cannot be derived from a weapon's
# NAME string: weapons/catalogue.py's WEAPON_VOICES is the mapping.
#
# They are still just cues as far as playback goes - ``play`` fires them and
# the F2 switch mutes them - with the one exception spelled out in the ``play``
# docstring: a voice cuts off the voice before it, so mashing the hotkeys
# cannot turn eight weapon names into soup.
SPEECH_CANNON = "1-cannon"
SPEECH_LASER = "2-laser"
SPEECH_SHIELD = "3-ramming-shield"
SPEECH_MINES = "4-shrapnel-mines"
SPEECH_WELLS = "5-gravity-wells"
SPEECH_MISSILES = "6-homing-missile"
SPEECH_TESLA = "7-tesla-arc"
SPEECH_TIME_FREEZE = "8-time-freeze"

# Not a weapon name but a state cue from the same directory (issue #13): the
# word the Time freeze says as it lands, so the world is told to hold still in
# the same voice that names every weapon. It belongs to no slot and its stem
# carries no number, like the fuel warnings below. docs/time_freeze.md records
# why the word belongs at the START of the freeze rather than the end.
SPEECH_STOP = "STOP"

# The fuel warnings (issue #8). Not weapon names - the tank talking about
# itself - but they are spoken clips from the same directory, so they load,
# mute and duck exactly like the voices above (see ALL_SPEECH). Their stems
# carry no slot number because they belong to no slot; the craft's threshold
# crossings (entities/player.py) are what fire them.
SPEECH_FUEL_LOW = "fuel_low"
SPEECH_FUEL_CRITICAL = "fuel_critical"
SPEECH_FUEL_DEPLETED = "fuel_depleted"

# Every effect the manager loads at startup, from assets/sfx/. Anything missing
# is skipped with a warning (spec: load failures are not fatal).
# Note: the per-level tuples above repeat a name across power levels, so this
# tuple is longer than the set of distinct sounds - the load loop just
# overwrites the same dict key. Use set(ALL_SOUNDS) when counting assets.
ALL_SFX = (
    SFX_TITLE_SCREEN,
    *SFX_CANNON_BY_LEVEL,
    *SFX_LASER_BY_LEVEL,
    SFX_SHIELD_ACTIVATED,
    SFX_SHIELD_RAM,
    SFX_ASTEROID_SPLIT,
    SFX_ASTEROID_DESTROYED,
    SFX_POWERUP_SPAWN,
    SFX_POWERUP_DESTROYED,
    SFX_TIME_FREEZE_TICK,
    SFX_POWERUP_COLLECTED,
    SFX_SHIP_DESTROYED_ASTEROID,
    SFX_SHIP_DESTROYED_FRIENDLY_FIRE,
    SFX_MINE_ACTIVATED,
    SFX_MINE_PULSE,
    SFX_MINE_DETONATE,
    SFX_GRAVITY_WELL_ACTIVATED,
    SFX_GRAVITY_WELL_COLLAPSED,
    SFX_MISSILE_LAUNCH,
    SFX_TESLA_ZAP,
    SFX_UFO,
    SFX_UFO_DESTROYED,
    SFX_THRUSTERS,
)

# Every spoken cue the manager loads at startup, from assets/speech/: the
# eight weapon names in slot order (the order the files are numbered in,
# which is WEAPON_TYPES order), then the freeze's activation word, then
# the three fuel warnings (issue #8).
ALL_SPEECH = (
    SPEECH_CANNON,
    SPEECH_LASER,
    SPEECH_SHIELD,
    SPEECH_MINES,
    SPEECH_WELLS,
    SPEECH_MISSILES,
    SPEECH_TESLA,
    SPEECH_TIME_FREEZE,
    SPEECH_STOP,
    SPEECH_FUEL_LOW,
    SPEECH_FUEL_CRITICAL,
    SPEECH_FUEL_DEPLETED,
)

# Everything the manager can be asked to play, in either directory. Tests that
# ask "is every declared name loadable (and every file declared)" use this and
# check each directory in turn (see tests/test_assets.py).
ALL_SOUNDS = ALL_SFX + ALL_SPEECH

# The cues that may cut off one of their own kind (see
# ``SoundManager.play``). Derived from the loaded list rather than written out
# again, so the two cannot disagree about what counts as speech.
VOICE_NAMES = frozenset(ALL_SPEECH)

# The bundled directories, resolved from the package (see resources.py), NOT
# from this module's own directory: audio used to break silently whenever this
# file moved.
DEFAULT_SFX_DIR = SFX_DIR
DEFAULT_SPEECH_DIR = SPEECH_DIR


class SoundManager:
    """Owns all playback. Created once by the app, shared by every state.

    Safe to use on a machine with no audio: every method degrades to a
    no-op (one warning logged) rather than raising.
    """

    def __init__(self, sfx_dir: Path = DEFAULT_SFX_DIR,
                 speech_dir: Path = DEFAULT_SPEECH_DIR,
                 sound_on: bool = True):
        self._sounds: dict = {}
        self._sound_on = sound_on
        # What the game state asked for (persists while sound is turned off)
        # vs. what is actually playing right now.
        self._desired_loops: set = set()
        self._active_loops: set = set()
        # The clip that is currently saying a weapon's name, if any. Tracked so
        # the next switch can cut it off (see ``play``); ``None`` until the
        # first voice of the session.
        self._voice = None
        self._audio_available = self._ensure_mixer()
        if self._audio_available:
            self._load_sounds(((sfx_dir, ALL_SFX), (speech_dir, ALL_SPEECH)))

    # ------------------------------------------------------------- state API

    @property
    def sound_on(self) -> bool:
        return self._sound_on

    def has_sound(self, name: str) -> bool:
        """True if the named effect loaded successfully (a failed file is
        remembered as absent and its warnings were already logged).

        A plain method, not a property: it takes the sound name.
        """
        return name in self._sounds

    def toggle(self) -> bool:
        """F2 handler: flip the global switch and make the loops obey it
        immediately. Returns the NEW state."""
        self._sound_on = not self._sound_on
        self._sync_loops()
        return self._sound_on

    def play(self, name: str) -> None:
        """Fire a one-shot effect. No-ops when sound is off, the device is
        unavailable, or the file failed to load at startup.

        One-shot cues mix: a powerup pickup plays its ``powerup_collected``
        bang and that weapon's spoken name on top of it, which is the point of
        a single ``play()`` door. VOICES are the exception - a spoken name is
        unintelligible under another spoken name, so starting one stops the
        one still talking. Stopping the previous clip's own ``Sound`` (rather
        than the Channel it played on) is deliberate: pygame recycles channels,
        and a channel stopped by name could be carrying an explosion by now.
        """
        if not (self._sound_on and self._audio_available):
            return
        sound = self._sounds.get(name)
        if sound is None:
            return
        if name in VOICE_NAMES:
            if self._voice is not None:
                self._voice.stop()
            self._voice = sound
        sound.play()

    def set_active_loops(self, names: frozenset) -> None:
        """The set of loops that should be audible right now (spec: Sound).

        Idempotent per frame: only loops entering or leaving the set are
        touched, so an unchanged set never restarts (and re-stutters) an
        already-running loop.
        """
        self._desired_loops = set(names)
        self._sync_loops()

    def stop_loops(self) -> None:
        """The app calls this on every pause / game-over / mode transition,
        so no loop can outlive the mode that started it."""
        self.set_active_loops(frozenset())

    # ------------------------------------------------------------ internal

    @staticmethod
    def _ensure_mixer() -> bool:
        """True if the mixer is (or can be) initialized. Failure is a single
        non-fatal warning - the spec makes audio load errors non-fatal, and
        a headless machine with no audio device is the same family of event.
        """
        try:
            if pygame.mixer.get_init() is None:
                pygame.mixer.init()
            return True
        except pygame.error as err:
            print(f"Warning: audio device unavailable, continuing without "
                  f"sound: {err}", file=sys.stderr)
            return False

    def _load_sounds(self, sources: tuple) -> None:
        """Load ``((directory, names), ...)`` into the one name->Sound dict.

        Two directories, one dict: a cue is addressed by name everywhere in the
        game, and no caller should have to know which folder it was recorded
        into. A missing directory costs that folder's cues and nothing else -
        the other folder still loads (spec: load failures are not fatal).
        """
        for directory, names in sources:
            if not directory.is_dir():
                print(f"Warning: sound directory not found: {directory}, "
                      f"continuing without those sounds", file=sys.stderr)
                continue
            for name in names:
                path = directory / f"{name}.wav"
                try:
                    self._sounds[name] = pygame.mixer.Sound(str(path))
                except (pygame.error, OSError) as err:
                    # Spec: warn and proceed without THIS sound; the rest load.
                    print(f"Warning: could not load sound {path}: {err}",
                          file=sys.stderr)

    def _sync_loops(self) -> None:
        """Reconcile playing loops with the desired set (iff sound is on)."""
        if self._sound_on and self._audio_available:
            wanted = self._desired_loops & self._sounds.keys()
        else:
            wanted = set()
        for name in self._active_loops - wanted:
            self._sounds[name].stop()
        for name in wanted - self._active_loops:
            self._sounds[name].play(-1)
        self._active_loops = wanted
