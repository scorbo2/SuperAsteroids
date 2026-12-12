"""Shared test doubles for the game's collaborators.

Why hand-written fakes instead of ``unittest.mock``: nearly every object the
game touches is consulted by Duck-typed ATTRIBUTE READS (a collision check
wants "a thing with x, y, radius"; a weapon wants "a thing with x, y, angle,
vx, vy"), and a ``Mock`` answers any attribute read with another ``Mock``.
That is exactly the wrong property here - a typo'd attribute in the code
under test would sail through a Mock and only be caught by a human. These
fakes carry the same public surface the real objects do and NOTHING else, so
a test that asks a fake for something the real object lacks fails loudly.

The game states' sound/starfield/window collaborators are faked for the
opposite reason: they are side-effect sinks (mixer, display). Recording what
they were asked to do IS the assertion, which is why they keep plain lists
and sets rather than assertion helpers.

These fakes deliberately mirror the ones in ``tests/test_homing_missiles.py``
(which predates pytest and carries its own copies). See ``tests/README.md``
for the migration plan.
"""

import math

from superasteroids.constants import (
    UFO_BASE_HITS,
    UFO_DAMAGE_STANDARD,
    UFO_MAX_PUSH_SPEED,
)


class FakeScreen:
    """``pygame.Surface`` is only ever asked for its size by the game state."""

    def __init__(self, width=800, height=600):
        self._size = (width, height)

    def get_size(self):
        return self._size

    def get_width(self):
        return self._size[0]

    def get_height(self):
        return self._size[1]


class FakeStarfield:
    """The app owns the starfield; every state only ever draws it."""

    def __init__(self):
        self.draw_calls = 0

    def draw(self, screen):
        self.draw_calls += 1


class FakeSound:
    """Records playback instead of touching the mixer.

    ``played`` is a list, not a set: how MANY times an event made noise is
    load-bearing in this codebase (a salvo of two rockets must play exactly
    one launch cue; a mine detonated by three passes in one frame must play
    exactly one detonation).
    """

    def __init__(self, sound_on: bool = True):
        self.played: list = []
        self.active_loops: set = set()
        # The GLOBAL switch the app shell exposes as ``app.sound_on`` (F2).
        self.sound_on = sound_on

    def play(self, name):
        self.played.append(name)

    def toggle(self):
        self.sound_on = not self.sound_on

    def set_active_loops(self, names):
        self.active_loops = set(names)

    def stop_loops(self):
        self.set_active_loops(frozenset())

    def count(self, name) -> int:
        return self.played.count(name)


class FakeApp:
    """Everything the game states ask of the app shell, minus pygame.

    Transitions are recorded rather than performed: a state's contract is
    "ask the app for the mode change", and the app's own state machine is
    covered separately in ``tests/test_app.py``.
    """

    def __init__(self, width=800, height=600, debug_mode=True,
                 cheat_mode=False, unlimited_fuel=False, newtonian=False):
        self.screen = FakeScreen(width, height)
        self.sound = FakeSound()
        self.starfield = FakeStarfield()
        self.debug_mode = debug_mode
        # Issue #20's two cheat switches. Deliberately OFF by default, unlike
        # debug_mode: a test that wants a cheated arsenal or an unlimited tank
        # asks for it, and every other test keeps asserting what an honest run
        # does (one of those is "the cannon is the only weapon in it").
        self.cheat_mode = cheat_mode
        self.unlimited_fuel = unlimited_fuel
        # Issue #22's flight-model switch, same carry contract as the two
        # cheats above and OFF for the same reason: a test that wants the
        # frictionless sky asks for it, and every other test keeps asserting
        # what an honest coasting run does.
        self.newtonian = newtonian
        self.sound_on = True
        # ``("to_game_over", FRIENDLY_FIRE_MESSAGE)``, ``("to_pause", None)``...
        self.transitions: list = []

    # ------------------------------------------------------------- transitions

    def to_game_over(self, special_message=None):
        self.transitions.append(("to_game_over", special_message))

    def to_pause(self):
        self.transitions.append(("to_pause", None))

    def to_title(self):
        self.transitions.append(("to_title", None))

    def to_help(self):
        self.transitions.append(("to_help", None))

    def to_game(self):
        self.transitions.append(("to_game", None))

    def quit(self):
        self.transitions.append(("quit", None))

    # ----------------------------------------------------------------- helpers

    @property
    def game_over_message(self):
        """The last special message the state asked Game Over to show.

        ``None`` when no game-over was requested, so "did not die" reads as
        ``assert state_app.game_over_message is None``.
        """
        for name, message in reversed(self.transitions):
            if name == "to_game_over":
                return message
        return None

    def transition_names(self) -> list:
        return [name for name, _message in self.transitions]


class FakeAsteroid:
    """A rock as far as the collision code cares: x, y, radius, vx, vy.

    ``split()`` counts calls rather than producing children, because the
    interesting question in the arbitration passes is WHICH destruction path
    ran (split vs. destroyed outright), not what the children look like -
    the real splitting rules are covered in ``tests/test_asteroid.py``.
    """

    def __init__(self, x, y, radius=40.0, vx=0.0, vy=0.0):
        self.x = float(x)
        self.y = float(y)
        self.radius = float(radius)
        self.vx = float(vx)
        self.vy = float(vy)
        self.split_calls = 0

    def split(self):
        self.split_calls += 1
        return [FakeAsteroid(self.x, self.y, self.radius / 1.5)]

    def update(self, width, height):
        """Deliberately stationary: frame-order tests need a rock that stays
        under whatever is being aimed at it. Drift is covered in
        ``tests/test_asteroid.py``."""


class FakeUfo:
    """x/y/radius plus the vx/vy pair the real UFO exposes as read-only
    properties (the missile's lead targeting reads any target's velocity
    through one uniform interface).

    ``apply_push`` mirrors ``UFO.apply_push`` - including the cap - because a
    saucer is the one moving object in the game with no velocity of its own to
    modify: a gravity well has to shove it, and the state's code path only
    exists. A fake without that method would let the state's UFO-pull branch
    rot unnoticed. ``hit`` mirrors ``UFO.hit`` for the same reason: the hit
    arbitration passes ask a saucer for its armor and nothing else, so the
    fake carries the armor and the answer rather than the saucer's level math.
    """

    def __init__(self, x, y, radius=60.0, vx=0.0, vy=0.0, fire_ready=False,
                 armor=UFO_BASE_HITS):
        self.x = float(x)
        self.y = float(y)
        self.radius = float(radius)
        self.armor = armor
        self.hits_taken: list = []
        # The saucer's own drift, kept separate from any external shove (exactly
        # as the real UFO does).
        self._drift_vx = float(vx)
        self._drift_vy = float(vy)
        self._push_vx = 0.0
        self._push_vy = 0.0
        self.vx = float(vx)
        self.vy = float(vy)
        # The frame order asks every saucer whether it is due to shoot; a
        # saucer that should shoot needs a real one (see the fire_ready
        # fixtures in tests/test_game_state_ufos.py).
        self.fire_ready = fire_ready

    def hit(self, damage=UFO_DAMAGE_STANDARD):
        """Take armor off and report whether THIS hit was the kill (same
        convention as ``UFO.hit``, overkill included). ``hits_taken`` lets a
        test see what an attack was WORTH, not just that it landed."""
        if damage <= 0:
            return False
        self.hits_taken.append(damage)
        self.armor -= damage
        return self.armor <= 0

    def apply_push(self, dvx, dvy):
        self._push_vx += dvx
        self._push_vy += dvy
        pushed = math.hypot(self._push_vx, self._push_vy)
        if pushed > UFO_MAX_PUSH_SPEED:
            scale = UFO_MAX_PUSH_SPEED / pushed
            self._push_vx *= scale
            self._push_vy *= scale
        self.vx = self._drift_vx + self._push_vx
        self.vy = self._drift_vy + self._push_vy

    def update(self, width, height):
        pass


class FakeDrop:
    """A powerup icon or fuel pod: the duck-typed pair both kinds expose.

    ``weapon_name`` only matters to the collection pass; the destruction
    passes never read it. ``vx``/``vy`` are there because the real drops carry
    their own drift and the gravity-well pass bends it (issue #12) - a drop has
    no friction, so whatever the field adds is permanent.
    """

    def __init__(self, x, y, in_grace=False, radius=20.0,
                 weapon_name="Cannon", vx=0.0, vy=0.0):
        self.x = float(x)
        self.y = float(y)
        self.radius = float(radius)
        self.in_grace = in_grace
        self.weapon_name = weapon_name
        self.vx = float(vx)
        self.vy = float(vy)

    def overlaps_circle(self, cx, cy, radius, width, height):
        from superasteroids.position_utils import torus_distance
        return (torus_distance(self.x, self.y, cx, cy, width, height)
                <= self.radius + radius)

    def update(self, width, height):
        # Drift and wrap like the real thing (issue #12's premise is that a
        # well can fling a drop, which is only observable if the drop obeys
        # its own velocity). Grace is a plain bool on this fake, so there is no
        # counter to tick - tests that need the grace EXPIRY use a real Powerup.
        from superasteroids.position_utils import wrap_around
        self.x += self.vx
        self.y += self.vy
        self.x, self.y = wrap_around(self.x, self.y, self.radius, width,
                                     height)


class FakeCraft:
    """Just enough craft for the weapons' launch geometry (they read the
    craft's x/y/angle/vx/vy and never call its methods)."""

    def __init__(self, x=400.0, y=300.0, angle=0.0, vx=0.0, vy=0.0):
        self.x = x
        self.y = y
        self.angle = angle
        self.vx = vx
        self.vy = vy
