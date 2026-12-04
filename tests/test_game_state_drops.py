"""Game Mode: powerup icons and fuel pods - releasing, collecting, losing.

Spec: SuperAsteroids2.md -> "Weapons -> Powerups" and "Fuel". The two kinds of
drop share the entire collision matrix, so the interesting rules are the few
places where they differ and the few where the game state deliberately treats
them as one list:

  * an asteroid impact rolls the powerup chance and the fuel chance
    SEPARATELY, so one event can release both;
  * the icon's grace period protects it from everything except the player's own
    hull and a saucer's gravity;
  * collecting an icon of the weapon you already hold upgrades it, and any other
    icon replaces your weapon at power 1 - there is no inventory.
"""

import pytest

from superasteroids.constants import (
    FUEL_MAX,
    FUEL_POD_DROP_CHANCE,
    FUEL_POD_PICKUP,
    PLAYER_RADIUS,
    POWERUP_DROP_CHANCES,
)
from superasteroids.sound import (
    SFX_POWERUP_COLLECTED,
    SFX_POWERUP_DESTROYED,
    SFX_POWERUP_SPAWN,
    SPEECH_LASER,
    SPEECH_SHIELD,
)
from superasteroids.weapons import WEAPON_VOICES
from weapon_setup import equip
from superasteroids.states.passes import drops
from superasteroids.states.passes import enemy_fire

WIDTH, HEIGHT = 800, 600


# ------------------------------------------------------------- releasing drops

class TestDropsFromAnImpact:
    def test_an_impact_should_roll_the_powerup_and_fuel_chances_separately(
            self, game_state_factory, fake_asteroid):
        # GIVEN an asteroid impact and a die that always succeeds, THEN the
        # single event releases BOTH a powerup icon and a fuel pod (spec: the pod
        # has its own independent 2% on every event - it is not a consolation
        # prize for a failed icon roll):
        state = game_state_factory(drop_roll=0.0)
        rock = fake_asteroid(300.0, 200.0, radius=40.0)

        state._field.apply_asteroid_impact(
            rock, score=True, destroy_outright=False,
            impact_point=(300.0, 200.0))
        assert len(state._powerups) == 1
        assert len(state._fuel_pods) == 1
        # Both use the spawn cue (sfx/README: one sample covers icon and pod):
        assert state.app.sound.played.count(SFX_POWERUP_SPAWN) == 2

    def test_both_drops_should_belong_to_the_rock_not_the_aim_point(
            self, game_state_factory, fake_asteroid):
        # GIVEN a shot that hit the LEFT side of a rock, THEN both drops appear
        # at the rock's centre. The debris uses the impact point; the loot
        # belongs to the rock that died (spec: released "at the location of the
        # destroyed or split asteroid"):
        state = game_state_factory(drop_roll=0.0)
        rock = fake_asteroid(500.0, 400.0, radius=40.0)

        state._field.apply_asteroid_impact(
            rock, score=True, destroy_outright=False,
            impact_point=(460.0, 400.0))
        assert [(d.x, d.y) for d in state._powerups] == [(500.0, 400.0)]
        assert [(d.x, d.y) for d in state._fuel_pods] == [(500.0, 400.0)]

    def test_a_losing_streak_should_release_nothing(self, game_state_factory,
                                                   fake_asteroid):
        # GIVEN the die always failing, THEN an impact still splits the rock and
        # makes debris but releases no loot at all:
        state = game_state_factory(drop_roll=1.0)
        rock = fake_asteroid(300.0, 200.0, radius=40.0)

        state._field.apply_asteroid_impact(
            rock, score=True, destroy_outright=False,
            impact_point=(300.0, 200.0))
        assert state._powerups == []
        assert state._fuel_pods == []

    @pytest.mark.parametrize("level,expected", [
        (1, 0.08), (2, 0.06), (3, 0.04), (4, 0.02), (5, 0.01), (6, 0.01),
        (99, 0.01),
    ])
    def test_the_icon_chance_should_fade_with_the_level_and_floor(
            self, game_state_factory, level, expected):
        # GIVEN any level, THEN the icon chance is the spec's 8/6/4/2% for levels
        # 1-4 and 1% for everything past that. The clamp is what keeps a
        # four-level tuple from IndexError-ing on level 5, so the "forever 1%"
        # rule needs a test of its own:
        state = game_state_factory()
        state.level = level
        assert state._field.powerup_drop_chance() == pytest.approx(expected)
        assert POWERUP_DROP_CHANCES == (0.08, 0.06, 0.04, 0.02, 0.01)

    def test_the_pod_chance_should_be_one_flat_two_percent_forever(self,
                                                                  game_state):
        # GIVEN the fuel pod, THEN its chance is a single constant that does not
        # know about levels. Icons get scarcer as the game gets harder; fuel does
        # not, because the tank's drain is what makes late levels hard:
        assert FUEL_POD_DROP_CHANCE == 0.02

    def test_a_split_and_a_destruction_should_both_be_loot_events(
            self, game_state_factory, fake_asteroid):
        # GIVEN the two ways an impact can end (split vs destroyed outright, e.g.
        # by a level-3 laser), THEN both roll for loot. The spec says "whenever
        # an asteroid is split or destroyed", and the destruction branch is
        # exactly where a careless implementation forgets the roll:
        for destroy_outright in (False, True):
            state = game_state_factory(drop_roll=0.0)
            rock = fake_asteroid(100.0, 100.0, radius=40.0)
            state._field.apply_asteroid_impact(
                rock, score=True, destroy_outright=destroy_outright,
                impact_point=(100.0, 100.0))
            assert state._powerups, f"destroy_outright={destroy_outright}"


# ---------------------------------------------------------------- collecting

class TestCollectingIcons:
    def test_the_ship_should_be_able_to_grab_a_drop_during_its_grace(
            self, game_state, fake_drop):
        # GIVEN an icon dropped THIS frame (90-frame grace running), THEN the
        # ship still collects it. The grace protects the icon from WEAPONS, never
        # from the player (spec), so a drop that spawns on top of you is a free
        # pickup rather than a wait:
        drop = fake_drop(game_state._craft.x, game_state._craft.y,
                         in_grace=True, weapon_name="Laser")
        game_state._powerups = [drop]

        drops.collect_drops(game_state._field, WIDTH, HEIGHT)
        assert game_state._powerups == []
        assert game_state._arsenal.active.NAME == "Laser"

    def test_an_icon_of_another_type_should_fill_its_own_slot_at_power_one(
            self, game_state, fake_drop):
        # GIVEN a level-5 cannon and a shield icon, THEN the ship holds a
        # level-1 shield AND still owns the level-5 cannon (issue #2): the icon
        # activates its own slot and switches to it, and the power the player
        # already earned is never the price of an accidental pickup:
        cannon = equip(game_state, "Cannon", power_level=5)
        game_state._powerups = [fake_drop(game_state._craft.x,
                                         game_state._craft.y,
                                         weapon_name="Shield")]

        drops.collect_drops(game_state._field, WIDTH, HEIGHT)
        assert game_state._arsenal.active.NAME == "Shield"
        assert game_state._arsenal.active.power() == 1
        assert game_state._arsenal.slot(0) is cannon
        assert cannon.power() == 5

    def test_an_icon_of_an_unequipped_type_should_not_disturb_the_other_slots(
            self, game_state, fake_drop):
        # GIVEN a level-4 cannon and a level-2 laser already earned, THEN a
        # mine icon brings mines in at level 1 and leaves BOTH of them exactly
        # where they were. One slot per weapon type is the whole feature: no
        # pickup can ripple sideways through the arsenal:
        cannon = equip(game_state, "Cannon", power_level=4)
        laser = equip(game_state, "Laser", power_level=2)
        game_state._powerups = [fake_drop(game_state._craft.x,
                                         game_state._craft.y,
                                         weapon_name="Shrapnel mines")]

        drops.collect_drops(game_state._field, WIDTH, HEIGHT)
        assert cannon.power() == 4
        assert laser.power() == 2
        assert game_state._arsenal.active.NAME == "Shrapnel mines"
        assert game_state._arsenal.active.power() == 1

    def test_an_icon_of_the_current_type_should_upgrade_it_in_place(
            self, game_state, fake_drop):
        # GIVEN a level-2 laser and a laser icon, THEN the power goes to 3 on the
        # SAME weapon instance. The instance has to survive because a charged
        # weapon's remaining charge lives on it - replacing it would refill the
        # meter for free (spec: same type = power +1):
        laser = equip(game_state, "Laser", power_level=2)
        charge_before = laser.charge
        game_state._powerups = [fake_drop(game_state._craft.x,
                                         game_state._craft.y,
                                         weapon_name="Laser")]

        drops.collect_drops(game_state._field, WIDTH, HEIGHT)
        assert game_state._arsenal.active is laser
        assert laser.power() == 3
        assert laser.charge == charge_before

    # ---------------------------- the spoken weapon name that a switch adds
    # (assets/speech/: a pickup that changes hands also SAYS the weapon it
    # drew, on top of the collection cue - two sounds for one event.)

    def test_an_icon_that_changed_hands_should_say_its_name_too(
            self, game_state, fake_app, fake_drop):
        # GIVEN the cannon in hand and a laser icon on the nose, THEN the frame
        # makes exactly TWO sounds - the collection cue AND the weapon's name.
        # Neither replaces the other: the bang is the event, the name is the
        # information the player asked for:
        craft = game_state._craft
        game_state._powerups = [fake_drop(craft.x, craft.y,
                                         weapon_name="Laser")]

        drops.collect_drops(game_state._field, WIDTH, HEIGHT)

        assert fake_app.sound.count(SFX_POWERUP_COLLECTED) == 1
        assert fake_app.sound.count(SPEECH_LASER) == 1
        assert len(fake_app.sound.played) == 2

    def test_an_icon_of_the_weapon_already_in_hand_should_say_no_name(
            self, game_state, fake_app, fake_drop):
        # GIVEN the laser already in hand and a second laser icon, THEN only
        # the collection cue plays. That pickup is a power boost, not a change
        # of hands - and the player already knows what they are holding:
        laser = equip(game_state, "Laser", power_level=1)
        craft = game_state._craft
        game_state._powerups = [fake_drop(craft.x, craft.y,
                                         weapon_name="Laser")]

        drops.collect_drops(game_state._field, WIDTH, HEIGHT)

        assert laser.power() == 2  # the boost happened, silently
        assert fake_app.sound.played == [SFX_POWERUP_COLLECTED]

    def test_a_cluster_should_name_only_the_weapons_that_really_arrived(
            self, game_state, fake_app, fake_drop):
        # GIVEN three icons stacked on the ship (Cannon, Laser, Shield), the
        # cannon in hand, THEN the cue plays three times but only TWO names are
        # spoken: the cannon icon merely boosted what was already held. "One
        # name per icon" would be the wrong rule; "one name per switch" is the
        # right one:
        craft = game_state._craft
        game_state._powerups = [fake_drop(craft.x, craft.y, weapon_name=name)
                                for name in ("Cannon", "Laser", "Shield")]

        drops.collect_drops(game_state._field, WIDTH, HEIGHT)

        voiced = [name for name in fake_app.sound.played
                  if name in WEAPON_VOICES.values()]
        assert voiced == [SPEECH_LASER, SPEECH_SHIELD]
        assert fake_app.sound.count(SFX_POWERUP_COLLECTED) == 3

    def test_the_icon_should_reach_the_ship_through_the_screen_wrap(
            self, game_state, fake_drop):
        # GIVEN the ship 5 px inside the left edge and an icon 5 px inside the
        # right, THEN it is collected. Collection is a wrap-aware circle test
        # (spec), and a drop that spawns on the far seam would otherwise look
        # uncollectable:
        game_state._craft.x, game_state._craft.y = 5.0, 300.0
        game_state._powerups = [fake_drop(WIDTH - 5.0 - 2.0, 300.0,
                                         in_grace=False, radius=20.0)]

        drops.collect_drops(game_state._field, WIDTH, HEIGHT)
        assert game_state._powerups == []

    def test_an_icon_out_of_reach_should_keep_drifting(self, game_state,
                                                      fake_drop):
        # GIVEN an icon 200 px away, THEN nothing is collected and no cue plays
        # (the hull circle is PLAYER_RADIUS and the icon adds its own):
        drop = fake_drop(600.0, 300.0, in_grace=False, radius=20.0)
        game_state._powerups = [drop]

        drops.collect_drops(game_state._field, WIDTH, HEIGHT)
        assert game_state._powerups == [drop]
        assert game_state.app.sound.played == []

    def test_several_icons_in_one_frame_should_all_be_taken(self, game_state,
                                                           fake_drop):
        # GIVEN three icons stacked on the ship, THEN all three are collected,
        # each plays its own cue, and ALL THREE end up equipped - with the last
        # one in hand. Icons have no cap, and since issue #2 a cluster is a
        # jackpot rather than a roulette wheel: every weapon in it is kept
        # (spec note: pygame just re-fires the channel for the sound):
        craft = game_state._craft
        game_state._powerups = [fake_drop(craft.x, craft.y, weapon_name=name)
                                for name in ("Cannon", "Laser", "Shield")]

        drops.collect_drops(game_state._field, WIDTH, HEIGHT)
        assert game_state._powerups == []
        assert game_state._arsenal.active.NAME == "Shield"
        assert [game_state._arsenal.slot(index) is not None
                for index in range(3)] == [True, True, True]
        assert game_state.app.sound.played.count(SFX_POWERUP_COLLECTED) == 3


class TestCollectingFuelPods:
    def test_a_pod_should_top_the_tank_up_by_its_fixed_bonus(self, game_state,
                                                            fake_drop):
        # GIVEN a partly drained tank and a pod on the nose, THEN the tank gains
        # the spec's +60 and the icon cue plays (one sample covers both kinds of
        # drop):
        game_state._craft.fuel = 100.0
        craft = game_state._craft
        game_state._fuel_pods = [fake_drop(craft.x, craft.y, radius=12.0)]

        drops.collect_drops(game_state._field, WIDTH, HEIGHT)
        assert game_state._fuel_pods == []
        assert game_state._craft.fuel == pytest.approx(100.0 + FUEL_POD_PICKUP)
        assert game_state.app.sound.played == [SFX_POWERUP_COLLECTED]

    def test_a_full_tank_should_waste_the_pod(self, game_state, fake_drop):
        # GIVEN a tank already at FUEL_MAX, THEN the pod is still consumed and
        # the tank simply stays capped. A pod that refused to be collected at a
        # full tank would sit on the field forever as bait for a saucer:
        game_state._craft.fuel = FUEL_MAX
        craft = game_state._craft
        game_state._fuel_pods = [fake_drop(craft.x, craft.y, radius=12.0)]

        drops.collect_drops(game_state._field, WIDTH, HEIGHT)
        assert game_state._fuel_pods == []
        assert game_state._craft.fuel == pytest.approx(FUEL_MAX)

    def test_a_pod_should_never_say_a_weapon_name(self, game_state, fake_app,
                                                 fake_drop):
        # GIVEN a fuel pod on the nose (pods share every collection rule an
        # icon has), THEN the only sound is the pickup cue. A pod touches no
        # slot, so a spoken weapon name after one would be a promise the HUD
        # cannot keep:
        craft = game_state._craft
        game_state._fuel_pods = [fake_drop(craft.x, craft.y, radius=12.0)]

        drops.collect_drops(game_state._field, WIDTH, HEIGHT)

        assert fake_app.sound.played == [SFX_POWERUP_COLLECTED]

    def test_a_pod_should_never_change_the_ships_weapon(self, game_state,
                                                       fake_drop):
        # GIVEN a level-4 cannon and a fuel pod, THEN collecting it leaves the
        # weapon completely alone. Pods and icons share every collision pass, so
        # this is the one place the two kinds must not be conflated (spec: Fuel):
        equip(game_state, "Cannon", power_level=4)
        craft = game_state._craft
        game_state._fuel_pods = [fake_drop(craft.x, craft.y, radius=12.0)]

        drops.collect_drops(game_state._field, WIDTH, HEIGHT)
        assert game_state._arsenal.active.NAME == "Cannon"
        assert game_state._arsenal.active.power() == 4

    def test_a_pod_clear_of_the_ship_should_survive_the_collection(
            self, game_state, fake_drop):
        # GIVEN one pod on the nose and one parked a hundred px clear, THEN the
        # tank refuels once and the distant pod keeps drifting: a collection
        # consumes exactly what overlaps the craft, and the survivors are what
        # the rest of the frame - and a saucer's appetite - still own:
        game_state._craft.fuel = 100.0
        craft = game_state._craft
        far = fake_drop(craft.x + 120.0, craft.y + 90.0, radius=12.0)
        game_state._fuel_pods = [fake_drop(craft.x, craft.y, radius=12.0), far]

        drops.collect_drops(game_state._field, WIDTH, HEIGHT)
        assert game_state._fuel_pods == [far]
        assert game_state._craft.fuel == pytest.approx(
            100.0 + FUEL_POD_PICKUP)
        assert game_state.app.sound.played == [SFX_POWERUP_COLLECTED]

    def test_a_pod_dropped_this_frame_should_still_be_collectable(
            self, game_state, fake_drop):
        # GIVEN a pod inside its grace window, THEN the tank still refills: the
        # grace is a shield against weapons, not against the player (spec: Fuel
        # shares the icon rules):
        game_state._craft.fuel = 0.0
        craft = game_state._craft
        game_state._fuel_pods = [fake_drop(craft.x, craft.y, in_grace=True,
                                          radius=12.0)]

        drops.collect_drops(game_state._field, WIDTH, HEIGHT)
        assert game_state._craft.fuel == pytest.approx(FUEL_POD_PICKUP)


# ------------------------------------------------------------- losing a drop

class TestRocksDestroyDrops:
    def test_a_rock_should_smash_an_out_of_grace_icon_and_split(
            self, game_state, fake_drop, fake_asteroid):
        # GIVEN an icon a rock is brushing, THEN the icon is gone, the rock takes
        # the normal impact (a split), and the player's "Hits" does NOT move:
        drop = fake_drop(200.0, 100.0, in_grace=False, radius=20.0)
        rock = fake_asteroid(230.0, 100.0, radius=40.0)
        game_state._powerups = [drop]
        game_state._asteroids = [rock]

        drops.resolve_asteroid_hits(game_state._field, WIDTH, HEIGHT)
        assert game_state._powerups == []
        assert rock.split_calls == 1
        assert game_state._score.hits == 0
        assert SFX_POWERUP_DESTROYED in game_state.app.sound.played

    def test_the_grace_period_should_be_a_full_shield_against_rocks(
            self, game_state, fake_drop, fake_asteroid):
        # GIVEN the same collision with a freshly dropped icon, THEN nothing
        # happens at all: the icon drifts on and the rock is not even split
        # (spec: during grace a drop "cannot be destroyed" - and smashing it with
        # a rock would also split the rock for free):
        drop = fake_drop(200.0, 100.0, in_grace=True, radius=20.0)
        rock = fake_asteroid(230.0, 100.0, radius=40.0)
        game_state._powerups = [drop]
        game_state._asteroids = [rock]

        drops.resolve_asteroid_hits(game_state._field, WIDTH, HEIGHT)
        assert game_state._powerups == [drop]
        assert rock.split_calls == 0

    def test_a_rock_should_smash_a_fuel_pod_too(self, game_state, fake_drop,
                                               fake_asteroid):
        # GIVEN a pod instead of an icon, THEN the same rule applies: the pod is
        # destroyed and the rock splits (spec: Fuel - pods share the collision
        # matrix):
        pod = fake_drop(200.0, 100.0, in_grace=False, radius=12.0)
        rock = fake_asteroid(230.0, 100.0, radius=40.0)
        game_state._fuel_pods = [pod]
        game_state._asteroids = [rock]

        drops.resolve_asteroid_hits(game_state._field, WIDTH, HEIGHT)
        assert game_state._fuel_pods == []
        assert rock.split_calls == 1

    def test_one_rock_should_only_eat_one_icon_per_frame(self, game_state,
                                                       fake_drop,
                                                       fake_asteroid):
        # GIVEN three icons all brushing one rock, THEN only the first is consumed
        # and the rock splits once. Without the one-drop-per-rock rule a cluster
        # of loot would turn one rock into three impacts and three debris bursts
        # in a single frame:
        icons = [fake_drop(200.0 + i, 100.0, in_grace=False, radius=20.0)
                 for i in range(3)]
        rock = fake_asteroid(230.0, 100.0, radius=40.0)
        game_state._powerups = icons
        game_state._asteroids = [rock]

        drops.resolve_asteroid_hits(game_state._field, WIDTH, HEIGHT)
        assert len(game_state._powerups) == 2
        assert rock.split_calls == 1

    def test_one_icon_should_only_bristle_one_rock_per_frame(self, game_state,
                                                            fake_drop,
                                                            fake_asteroid):
        # GIVEN one icon sitting between two rocks, THEN it is consumed once and
        # only the first rock takes the impact. The mirror of the rule above, and
        # the reason the pass breaks out of the inner loop:
        drop = fake_drop(200.0, 100.0, in_grace=False, radius=20.0)
        both = [fake_asteroid(230.0, 100.0, radius=40.0),
                fake_asteroid(170.0, 100.0, radius=40.0)]
        game_state._powerups = [drop]
        # A COPY: the impact pass rebuilds the state's asteroid list in place
        # (removing the split rock and appending its children), so `both` has to
        # stay a private snapshot of the two rocks we are scoring.
        game_state._asteroids = list(both)

        drops.resolve_asteroid_hits(game_state._field, WIDTH, HEIGHT)
        assert game_state._powerups == []
        assert sum(rock.split_calls for rock in both) == 1

    def test_the_smashed_icon_should_spawn_the_debris_it_hit(
            self, game_state_factory, fake_drop, fake_asteroid):
        # GIVEN a doomed icon and a die that always succeeds, THEN the rock's own
        # impact loot appears - i.e. the collision goes through the ordinary
        # impact path rather than a special "quiet" version of it:
        state = game_state_factory(drop_roll=0.0)
        state._powerups = [fake_drop(200.0, 100.0, in_grace=False,
                                    radius=20.0)]
        state._asteroids = [fake_asteroid(230.0, 100.0, radius=40.0)]

        drops.resolve_asteroid_hits(state._field, WIDTH, HEIGHT)
        assert state._powerups, "the impact released a fresh icon"


class TestDestroyDrop:
    def test_destroying_an_icon_should_make_noise_once(self, game_state,
                                                      fake_drop):
        # GIVEN an icon in play, THEN removing it plays the one destruction cue
        # (shared with pods) and a second attempt is silent. Several passes can
        # reach the same drop in a frame, and the ValueError guard is what keeps
        # the cue at one:
        drop = fake_drop(100.0, 100.0, radius=20.0)
        game_state._powerups = [drop]

        game_state._field.destroy_drop(drop)
        game_state._field.destroy_drop(drop)
        assert game_state._powerups == []
        assert game_state.app.sound.played == [SFX_POWERUP_DESTROYED]

    def test_destroying_a_pod_should_use_the_same_cue(self, game_state,
                                                     fake_drop):
        # GIVEN a pod rather than an icon, THEN the same single cue plays and only
        # the pod list changes (sfx/README: one sample covers both kinds):
        pod = fake_drop(100.0, 100.0, radius=12.0)
        game_state._fuel_pods = [pod]

        game_state._field.destroy_drop(pod)
        assert game_state._fuel_pods == []
        assert game_state.app.sound.played == [SFX_POWERUP_DESTROYED]

    def test_the_drops_view_should_be_a_fresh_copy_not_the_owner(
            self, game_state, fake_drop):
        # GIVEN the state's combined `_drops` view, THEN it is a new list every
        # read and mutating it cannot touch the real field. Every collision pass
        # iterates that view while `_destroy_drop` mutates the backing lists, and
        # that is only safe because the view never owns anything:
        icon = fake_drop(100.0, 100.0, radius=20.0)
        pod = fake_drop(120.0, 100.0, radius=12.0)
        game_state._powerups = [icon]
        game_state._fuel_pods = [pod]

        view = game_state._field.drops
        assert view == [icon, pod]
        view.clear()
        assert game_state._powerups == [icon]
        assert game_state._fuel_pods == [pod]
        assert game_state._field.drops == [icon, pod]

    def test_a_level_clear_should_sweep_both_kinds_of_drop(
            self, game_state, fake_drop):
        # GIVEN a clear field (the level-advance trigger), THEN icons and pods
        # both leave play with the rest of the level's debris. A pod that
        # survived would be a free tank refill carried into the next level, which
        # the spec's level-end bonus already covers:
        game_state._powerups = [fake_drop(100.0, 100.0, radius=20.0)]
        game_state._fuel_pods = [fake_drop(120.0, 100.0, radius=12.0)]

        game_state._advance_level()
        assert game_state._powerups == []
        assert game_state._fuel_pods == []
