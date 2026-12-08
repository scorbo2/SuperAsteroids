"""The weapons catalogue: does every table describe the same eight weapons?

Spec: SuperAsteroids2.md -> "Powerup System", "Weapons". No single behaviour
test would notice if someone added a ninth weapon to one table and forgot the
other four: the game would still run, and the new weapon would simply be
un-soundable, un-droppable, or silently replaced by a cannon when collected.
These are the coherence tests that catch that class of mistake, plus the
factory's documented fallback and the firing-gate tables.

The names the tables share are load-bearing strings: ``make_weapon`` and the
powerup spawner look weapons up by exact name, so a renamed constant is a
runtime fall-back, not a compile error.
"""

import pytest

from superasteroids.constants import (
    CANNON_LEVEL_SPECS,
    GRAVITY_WELL_LEVEL_SPECS,
    MAX_WEAPON_POWER,
    MINE_LEVEL_SPECS,
    MISSILE_LEVEL_SPECS,
    POWERUP_DROP_CHANCES,
    POWERUP_TYPES,
    TESLA_LEVEL_SPECS,
)
from superasteroids.sound import (
    ALL_SOUNDS,
    ALL_SPEECH,
    SFX_CANNON_BY_LEVEL,
    SFX_CANNON_L1,
    SFX_CANNON_L3,
    SFX_GRAVITY_WELL_ACTIVATED,
    SFX_LASER_BY_LEVEL,
    SFX_LASER_L1,
    SFX_LASER_L3,
    SFX_MINE_DETONATE,
    SFX_MINE_PULSE,
    SFX_MISSILE_LAUNCH,
    SFX_POWERUP_COLLECTED,
    SFX_POWERUP_SPAWN,
    SFX_SHIP_DESTROYED_ASTEROID,
    SFX_SHIP_DESTROYED_FRIENDLY_FIRE,
    SFX_SHIELD_ACTIVATED,
    SoundManager,
)
from superasteroids.weapons import (
    WEAPON_VOICES,
    Cannon,
    ChargedWeapon,
    GravityWells,
    HomingMissiles,
    Laser,
    RammingShield,
    ShrapnelMines,
    TeslaArcs,
    TimeFreezeWeapon,
    Weapon,
    _WEAPONS,
    make_weapon,
)

# The badge painted on each drifting icon. Deliberately NOT initialisms:
# "Shield" is S and "Shrapnel mines" is M, because S was claimed first - the
# --debug hotkeys use the same letters, so this table doubles as the
# C/L/S/M/G/H/T map (see GameState._handle_debug_key) - except the eighth
# weapon's F, which the fuel-pod cheat claimed first (states/debug.py).
EXPECTED_BADGES = {
    "Cannon": "C",
    "Laser": "L",
    "Shield": "S",
    "Shrapnel mines": "M",
    "Gravity wells": "G",
    "Homing missiles": "H",
    "Tesla arcs": "T",
    "Time freeze": "F",
}

# The full expected catalogue, spelled out so a silent deletion fails a test:
EXPECTED_CATALOGUE = {
    "Cannon": Cannon,
    "Laser": Laser,
    "Shield": RammingShield,
    "Shrapnel mines": ShrapnelMines,
    "Gravity wells": GravityWells,
    "Homing missiles": HomingMissiles,
    "Tesla arcs": TeslaArcs,
    "Time freeze": TimeFreezeWeapon,
}


class TestCatalogue:
    def test_the_factory_should_know_exactly_the_catalogue(self):
        # GIVEN the factory's registry, THEN it holds these eight names and no
        # others. Adding a weapon means adding it here, to POWERUP_TYPES, to the
        # activation cues, and to the debug hotkeys - this assertion is the
        # reminder, written as a test:
        assert _WEAPONS == EXPECTED_CATALOGUE

    @pytest.mark.parametrize("name,weapon_class", sorted(
        EXPECTED_CATALOGUE.items()))
    def test_every_registered_name_should_match_its_own_class_name(
            self, name, weapon_class):
        # GIVEN a catalogue entry, THEN the dict key equals the class's NAME,
        # because the HUD prints ``weapon.NAME`` while the spawner picks by dict
        # key: a mismatch shows the player one thing and hands them another:
        assert weapon_class.NAME == name

    @pytest.mark.parametrize("name,color,letter", POWERUP_TYPES)
    def test_every_droppable_type_should_be_a_real_weapon(self, name, color,
                                                          letter):
        # GIVEN the drop table (the icons that can fall out of rocks), THEN each
        # entry names a weapon the factory can build, and the table's colour and
        # one-letter badge agree with the catalogue. The spec's "the powerup icon
        # matches the weapon" rule lives entirely in these three columns:
        weapon_class = _WEAPONS.get(name)
        assert weapon_class is not None, f"{name} can drop but cannot exist"
        assert weapon_class.LABEL_COLOR == color
        assert EXPECTED_BADGES[name] == letter

    def test_the_drop_table_should_have_no_duplicates_or_orphans(self):
        # GIVEN both tables, THEN they are the same set in the same order. Order
        # matters: the HUD's power-pip row and the debug hotkey list follow the
        # drop table's order, so a re-sort would silently re-map the number
        # keys and the C/L/S/M/G/H/T/Z debug letters:
        assert [name for name, _c, _l in POWERUP_TYPES] == list(
            EXPECTED_CATALOGUE)

    def test_no_weapon_should_inherit_the_placeholder_label_colour(self):
        # GIVEN each weapon class, THEN it defines its own HUD colour. The base
        # class ships None, and the HUD would print a None-coloured line (or
        # crash) for a weapon that forgot to override it:
        for name, weapon_class in EXPECTED_CATALOGUE.items():
            assert weapon_class.LABEL_COLOR is not None, name
        assert Weapon.LABEL_COLOR is None

    def test_the_charge_holders_should_be_the_laser_the_shield_and_the_freeze(
            self):
        # GIVEN the "charged weapon" family, THEN it is exactly the three
        # weapons that own a charge bar: the two the spec gives one to, plus
        # issue #13's Time freeze, whose bar IS its cooldown. Anything else
        # inheriting ChargedWeapon would gain a HUD bar and a 20%-minimum press
        # gate nobody asked for (the seventh weapon deliberately does NOT: its
        # gate is a reload):
        charged = {name for name, cls in EXPECTED_CATALOGUE.items()
                   if issubclass(cls, ChargedWeapon)}
        assert charged == {"Laser", "Shield", "Time freeze"}

    def test_the_drop_chance_table_should_be_a_decay_with_a_floor(self):
        # GIVEN the per-level drop chances, THEN they fall 8/6/4/2% over the first
        # four levels and the last value is the permanent floor (1%, spec:
        # Powerups). Five entries for six weapons is correct: this table is keyed
        # by LEVEL, not by weapon:
        assert POWERUP_DROP_CHANCES == (0.08, 0.06, 0.04, 0.02, 0.01)
        assert all(POWERUP_DROP_CHANCES[i] > POWERUP_DROP_CHANCES[i + 1]
                   for i in range(len(POWERUP_DROP_CHANCES) - 1))

    def test_the_per_level_weapon_cues_should_have_one_entry_per_power(self):
        # GIVEN the cannon and laser activation-cue tables (keyed by power level
        # like every other weapon table), THEN they are five long and every name
        # is one the sound bank actually registers. A sixth power level would
        # otherwise IndexError mid-firing-spree, and a typo would be a silent
        # weapon:
        assert len(SFX_CANNON_BY_LEVEL) == MAX_WEAPON_POWER
        assert len(SFX_LASER_BY_LEVEL) == MAX_WEAPON_POWER
        registered = set(ALL_SOUNDS)
        assert set(SFX_CANNON_BY_LEVEL) <= registered
        assert set(SFX_LASER_BY_LEVEL) <= registered
        # Levels 3-5 reuse the level-3 sample: three cue names for five levels is
        # intentional (sfx/README.md ships three cannon and three laser fires).
        assert len(set(SFX_CANNON_BY_LEVEL)) == 3
        assert len(set(SFX_LASER_BY_LEVEL)) == 3

    def test_every_weapon_should_have_a_spoken_name_of_its_own(self):
        # GIVEN the voice table (the clip a weapon says when it COMES TO HAND,
        # pinned behaviourally in tests/test_game_state_weapons.py), THEN it
        # covers exactly the catalogued weapons, one distinct clip each, and
        # every clip is registered in the sound bank. A weapon that forgot its
        # row is not broken - it switches in silence, which is the kind of
        # nothing-nobody-can-see bug this file exists to catch:
        assert set(WEAPON_VOICES) == set(EXPECTED_CATALOGUE)
        assert len(set(WEAPON_VOICES.values())) == len(EXPECTED_CATALOGUE)
        voices = set(WEAPON_VOICES.values())
        assert voices <= set(ALL_SPEECH) <= set(ALL_SOUNDS)

    def test_the_sound_bank_should_register_every_cue_the_weapons_ask_for(
            self):
        # GIVEN the names the game code asks the manager to play, THEN each is in
        # ALL_SOUNDS (the list SoundManager builds its loader from). A cue added at
        # a call site without a sample and without a registration degrades to
        # silence, which is exactly the bug nobody notices until QA plays:
        asked_for = {
            SFX_CANNON_L1, SFX_CANNON_L3, SFX_LASER_L1, SFX_LASER_L3,
            SFX_SHIELD_ACTIVATED, SFX_GRAVITY_WELL_ACTIVATED,
            SFX_MISSILE_LAUNCH, SFX_MINE_PULSE, SFX_MINE_DETONATE,
            SFX_POWERUP_COLLECTED, SFX_POWERUP_SPAWN,
            SFX_SHIP_DESTROYED_ASTEROID, SFX_SHIP_DESTROYED_FRIENDLY_FIRE,
        }
        assert asked_for <= set(ALL_SOUNDS)
        # The mines have no activation cue of their own: their sounds come from the
        # mine objects (pulse, arm, detonate), which is why the mine weapon is
        # absent from the press-cue chain in GameState._play_weapon_cue.
        assert SFX_MINE_PULSE in ALL_SOUNDS and SFX_MINE_DETONATE in ALL_SOUNDS
        # GOTCHA, pinned: ``has_sound`` answers "did the sample load?", NOT "will
        # I hear it?" - the mute gate lives inside play(). A call site that gated
        # on has_sound would happily play through --nosound:
        muted = SoundManager(sound_on=False)
        assert muted.sound_on is False
        assert muted.has_sound(SFX_MISSILE_LAUNCH) is True


class TestFactory:
    @pytest.mark.parametrize("name", sorted(EXPECTED_CATALOGUE))
    @pytest.mark.parametrize("power", [1, 3, MAX_WEAPON_POWER])
    def test_a_named_weapon_should_arrive_at_the_requested_power(self, name,
                                                                power):
        # GIVEN a legal name and power level, THEN the object is that weapon at
        # that power. Both matter: every weapon sizes its shot off the constructor
        # argument, so a lost power level only shows up as "the player's fifth
        # pickup did nothing":
        weapon = make_weapon(name, power_level=power)
        assert isinstance(weapon, EXPECTED_CATALOGUE[name])
        assert weapon.power_level == power
        assert weapon.power() == power
        assert weapon.index() == power - 1

    @pytest.mark.parametrize("name", ["", "cannon", "CANNON", "Vulcan",
                                      "Gravity Well", None])
    def test_an_unknown_name_should_fall_back_to_the_cannon(self, name):
        # GIVEN a name the catalogue does not hold (including None and the
        # lower-case spellings a caller might guess), THEN the player still gets a
        # working weapon instead of a crash mid-game. The power level survives the
        # fallback too, so a stray name cannot also demote them:
        weapon = make_weapon(name, power_level=4)
        assert isinstance(weapon, Cannon)
        assert weapon.power_level == 4

    def test_each_call_should_hand_out_a_brand_new_weapon(self):
        # GIVEN two requests for the same type, THEN they are distinct objects. A
        # shared instance would tie two levels' charge bars and shot counters
        # together across a level advance:
        first = make_weapon("Laser")
        second = make_weapon("Laser")
        assert first is not second
        first.charge = 0.0
        assert second.charge == second.CHARGE_MAX

    def test_the_default_power_level_should_be_the_first_row(self):
        # GIVEN a weapon built with no power argument (a fresh pickup, spec:
        # "switches to the icon's type at power 1"), THEN the tables' first row
        # applies:
        for name in EXPECTED_CATALOGUE:
            assert make_weapon(name).power_level == 1
            assert make_weapon(name).power() == 1


class TestLaunchGates:
    """Every firing weapon's "may I shoot right now?" table, in one place.

    The four firing weapons each gate a press with their own rule, and the game
    state treats a False from ``on_press`` as "no shot fired, no sound, no
    counter moved". That contract makes these tables load-bearing, so the caps are
    pinned here - including the deliberate ``None`` (unlimited) rows, which are a
    reward rather than a missing value.
    """

    def test_the_cannon_should_cap_its_in_flight_salvo_only_early_on(self):
        # GIVEN the cannon's per-level rows, THEN level 1 allows 3 slugs in flight
        # and level 2 allows 9, while levels 3-5 are unlimited. One shot per press
        # at level 1, three from level 2 (the fan):
        assert [row[5] for row in CANNON_LEVEL_SPECS] == [3, 9, None, None,
                                                          None]
        assert [row[0] for row in CANNON_LEVEL_SPECS] == [1, 3, 3, 3, 3]

    def test_the_placeable_weapons_should_cap_live_objects_then_stop_caring(
            self):
        # GIVEN the mine and gravity-well tables, THEN both cap the number of LIVE
        # objects (mines 1/3/5, wells 1/2/3) and both go unlimited from level 4.
        # Same rule shape, different numbers - asserted apart so a copy-paste of
        # one table into the other fails:
        assert [row[0] for row in MINE_LEVEL_SPECS] == [1, 3, 5, None, None]
        assert [row[0] for row in GRAVITY_WELL_LEVEL_SPECS] == [1, 2, 3, None,
                                                                None]

    def test_the_tesla_arcs_should_be_gated_by_reload_and_grow_by_budget(
            self):
        # GIVEN the tesla rows, THEN (like the missiles) the only press gate is
        # a reload countdown - and the weapon's growth is the bolt's TARGET
        # BUDGET, not a cap or a salvo: no row may quietly reintroduce a live-
        # arc limit the game does not have:
        assert [row[0] for row in TESLA_LEVEL_SPECS] == [1, 2, 2, 3, 4]
        assert [row[1] for row in TESLA_LEVEL_SPECS] == [90, 60, 45, 30, 20]

    def test_the_missiles_should_be_gated_by_reload_not_by_a_cap(self):
        # GIVEN the missile rows, THEN there is no in-flight limit at all: the only
        # gate is a reload countdown (90, 30, 30, 15, 15 frames), and level 3+
        # buys a second rocket for the same press. A test that went looking for a
        # "max active missiles" constant would be inventing a rule the game does
        # not have:
        assert [row[0] for row in MISSILE_LEVEL_SPECS] == [1, 1, 2, 2, 2]
        assert [row[1] for row in MISSILE_LEVEL_SPECS] == [90, 30, 30, 15, 15]

    @pytest.mark.parametrize("name", ["Laser", "Shield"])
    def test_the_charged_weapons_should_own_no_in_flight_object(self, name):
        # GIVEN the laser and the shield, THEN neither declares an in-flight cap:
        # their limit is the charge bar, so a cap check would be counting a list
        # that is always empty:
        assert not hasattr(make_weapon(name, power_level=5), "MAX_SHOTS")
