"""The HUD's data side, spelled once for the tests (see tests/README.md).

`hud.build_hud_data(field, sound_on=..., game_time_frames=...)` reads the
level, score, arsenal and fuel tank off the `GameField`, and takes the two
values that are NOT the world from whoever is drawing: the app's sound switch
and the mode's own play clock. Game Mode passes `self.app.sound_on` and
`self._game_time_frames` from its `draw()`; a test wants exactly the same two
things from the state it just built, and repeating that at nine call sites
would bury the assertion each test is actually about.

Like `weapon_setup.equip`, this is a route spelled once - and it is a function
rather than a fixture, because the HUD values depend on state a test sets up
AFTER it asked for a game state.
"""

from superasteroids.hud import build_hud_data


def hud_data(state):
    """The HUD values Game Mode would draw right now for ``state``."""
    return build_hud_data(
        state._field,
        sound_on=state.app.sound_on,
        game_time_frames=state._game_time_frames,
    )
