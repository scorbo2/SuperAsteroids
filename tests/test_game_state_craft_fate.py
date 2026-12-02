"""Game Mode: the craft's own fatal contacts - a rock, or a saucer.

Spec: SuperAsteroids2.md -> "Collision Detection" ("Player craft collides with
asteroid: game over") and "Enemy UFOs" ("Player craft collides with enemy UFO:
instant game over"). The saucer half has always had its test (it lives with the
other saucer rules in `test_game_state_ufos.py`); the ROCK half is the single
most famous rule in this game and it had never been pinned directly - the
geometry helper has its own tests in `test_player_craft.py`, and the pass that
turns a hit into a Game Over was only ever observed dying incidentally, by the
thousands, in seeded frame-order runs.

So: two tests. A rock on the hull ends the run with the DEFAULT game-over
message (the special messages are only the friendly-fire and hostile-fire
ones), and the ramming ring holds a rock off exactly as it holds a saucer off -
the
ring's own ram-bounce rules are in `test_game_state_laser_shield.py`, and what
matters here is that `passes/craft_fate.py` stands down while it is raised
rather than crediting the same contact a second time.
"""

from superasteroids.states.passes import craft_fate
from weapon_setup import equip

WIDTH, HEIGHT = 800, 600


class TestCraftFate:
    def test_a_rock_on_the_hull_should_end_the_run_with_no_special_message(
            self, game_state, fake_app, fake_asteroid):
        # GIVEN a rock parked on the ship (a 40 px radius circle on a 20 px
        # hull), THEN the pass reports the death, Game Over is asked for
        # exactly once, and with no special message:
        craft = game_state._craft
        rock = fake_asteroid(craft.x, craft.y)
        game_state._asteroids = [rock]

        assert craft_fate.resolve_craft_deaths(
            game_state._field, WIDTH, HEIGHT) is True
        assert fake_app.game_over_message is None
        assert fake_app.transition_names().count("to_game_over") == 1

    def test_the_raised_ring_should_hold_off_a_rock_too(self, game_state,
                                                        fake_app,
                                                        fake_asteroid):
        # GIVEN the ring raised with a rock sitting on the ship, THEN no death
        # is reported, nothing leaves the world, and the app is not touched:
        # the ring already settled this contact as a ram-bounce in the shield
        # pass earlier in the frame:
        weapon = equip(game_state, "Shield", power_level=1)
        weapon.on_press(game_state._craft, [])
        craft = game_state._craft
        rock = fake_asteroid(craft.x, craft.y)
        game_state._asteroids = [rock]

        assert craft_fate.resolve_craft_deaths(
            game_state._field, WIDTH, HEIGHT) is False
        assert game_state._asteroids == [rock]
        assert fake_app.transitions == []
