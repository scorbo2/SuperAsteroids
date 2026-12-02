"""The collision passes of Game Mode, one module per subsystem.

A pass is a plain function of the world: it reads and mutates a
``GameField`` and never a ``GameState``. Every one of them takes the same
arguments and follows the same convention -

    def some_pass(field, width: int, height: int) -> bool | None

``width``/``height`` are the LIVE window size, so every wrap check is correct
on the frame after a resize. The return value is the frame-order contract: a
pass that can end the game returns ``False`` to say "the craft is gone, the
app has been asked for Game Over, and the rest of this frame must not run";
``True`` means keep going; ``None`` means the pass cannot end the game at all.

Three rules keep this package honest:

  * **Nothing here imports the game state.** The frame order - which pass runs
    before which, and which target wins a contested sample point - IS the
    gameplay specification, so it stays declared in exactly one readable
    place: the loop in ``GameState.update``. A pass that reached back for the
    state would move that order into two files, and it would be found by a
    player rather than by a reviewer.
  * **Everything a pass changes in the world goes through a ``GameField``
    verb** (``apply_asteroid_impact``, ``detonate_mine``, ``destroy_drop``,
    ``game_over``, ...), which is where the "exactly once per frame" rules
    live. Several passes reach the same object in one frame by design.
  * **Every public pass is called by the frame order.** A pass that
    ``GameState.update`` never runs is a rule that is not in the game, however
    green its own tests are - which is the signature failure of a refactor by
    extraction, so it is checked rather than hoped.

The game state still owns the movement loops, the spawn clocks, the level
sweep, the input and the HUD; the passes move here one subsystem at a time.
"""
