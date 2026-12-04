"""Scoring: shots, hits, hit rate, the nickname, and the per-weapon tallies.

Spec: SuperAsteroids2.md -> "Scoring the game". The counters themselves are
trivial; the two things that are not are the nickname's re-roll rule (a new name
exactly once per tier CROSSING, then held) and the fact that the tiering reads
the ROUNDED, displayed rate - so 9.96% has to tier like the "10.0%" the player
actually sees.

Issue #9's weapon tallies get their own class below because their awkwardness
is a different kind: the favorite/least-favorite pair is four tie-break rules
wearing a dataclass (which is exactly where the bug reports will arrive), and
the invariant underneath them - the per-weapon columns always add up to the
shot total - is the reason `record_shot` takes a weapon name rather than the
state growing a second counting call next to it.
"""

import pytest

from superasteroids.score import (NO_WEAPON, NEW_RECRUIT, NICKNAME_TIERS,
                                  ScoreTracker, WeaponPreferences)

# The rate and nickname tests need SOME name on every shot and do not care
# which, so they share one key: those tests are about the arithmetic.
ANY_WEAPON = "Any old weapon"


@pytest.fixture
def score():
    return ScoreTracker()


@pytest.fixture
def fixed_nickname(monkeypatch):
    """Make the tier re-rolls deterministic (and count them).

    The tracker reaches for the module-level ``random``, so patching it here
    pins whichever name the tier holds and lets the test see how many times a
    name was actually drawn.
    """
    class Recorder:
        def __init__(self):
            self.draws = []

        def choice(self, options):
            self.draws.append(options)
            return options[0]

    recorder = Recorder()
    import superasteroids.score as score_module
    monkeypatch.setattr(score_module, "random", recorder)
    return recorder


class TestCounters:
    def test_a_new_tracker_should_be_blank_and_quote_nothing(self, score):
        # GIVEN a game that has not fired yet, THEN the rate is a hard 0.0 rather
        # than a division by zero, and the nickname is the fixed default (spec:
        # "0.0% before any shot"):
        assert (score.shots_fired, score.hits) == (0, 0)
        assert score.hit_rate_percent == 0.0
        assert score.hit_rate_text() == "0.0%"
        assert score.nickname == NEW_RECRUIT

    def test_shots_and_hits_should_count_independently(self, score):
        # GIVEN three activations and one landing, THEN both counters move on
        # their own. "Shots fired" counts SUCCESSFUL activations only - blocked
        # presses are the weapon's decision and never reach here (spec):
        for _ in range(3):
            score.record_shot(ANY_WEAPON)
        score.record_hit()
        assert (score.shots_fired, score.hits) == (3, 1)
        assert score.hit_rate_percent == pytest.approx(33.3)

    def test_a_hit_should_be_recorded_once_per_asteroid_event(self, score):
        # GIVEN a salvo that clears two rocks with three shots, THEN the rate is
        # the ratio of the two counters. The interesting part is that HITS can
        # exceed nothing and SHOTS can exceed HITS by any amount - a spread
        # weapon is allowed to be wasteful:
        score.record_shot(ANY_WEAPON)
        score.record_shot(ANY_WEAPON)
        score.record_shot(ANY_WEAPON)
        score.record_hit()
        score.record_hit()
        assert score.hit_rate_percent == pytest.approx(66.7)

    def test_the_rate_should_be_shown_to_one_decimal(self, score):
        # GIVEN a rate that cannot be printed exactly, THEN the value is rounded
        # to the single decimal the HUD prints. Rounding inside the property (not
        # at print time) is what keeps the printed number and the nickname tier
        # from disagreeing:
        score.shots_fired, score.hits = 1000, 251
        assert score.hit_rate_percent == 25.1
        assert score.hit_rate_text() == "25.1%"
        score.shots_fired, score.hits = 1000, 250
        assert score.hit_rate_text() == "25.0%"

    def test_a_perfect_game_should_read_one_hundred_percent(self, score):
        for _ in range(7):
            score.record_shot(ANY_WEAPON)
            score.record_hit()
        assert score.hit_rate_percent == 100.0
        assert score.hit_rate_text() == "100.0%"


class TestNicknameTiers:
    @pytest.mark.parametrize("rate,expected_tier", [
        (0.0, -1),    # the fixed "New recruit" slot, not the bottom band
        (0.1, 0),     # anything above zero is a real band
        (9.9, 0),
        (10.0, 1),    # the low end belongs to the band above
        (49.9, 1),
        (50.0, 2),
        (79.9, 2),
        (80.0, 3),
        (100.0, 3),   # the top band is inclusive
    ])
    def test_the_bands_should_be_low_inclusive_and_top_inclusive(
            self, score, rate, expected_tier):
        # GIVEN any displayed rate, THEN it falls in the spec's band with the low
        # end inside it (10.0% is an "Amateur"-band rate, not a "No-hit wonder")
        # and a perfect game still inside the top band:
        assert ScoreTracker._tier_for(rate) == expected_tier

    def test_a_player_who_has_never_landed_should_keep_the_default_name(
            self, score, fixed_nickname):
        # GIVEN twenty wild shots and no hits, THEN the rate is 0.0%, which is
        # the -1 slot rather than the bottom band: "New recruit" stays. Pinned
        # because the spec's "0% to 10%" band arguably includes 0%, and the
        # shipped behaviour reserves 0% for the default name:
        for _ in range(20):
            score.record_shot(ANY_WEAPON)
        assert score.hit_rate_percent == 0.0
        assert ScoreTracker._tier_for(0.0) == -1
        assert score.nickname == NEW_RECRUIT
        assert fixed_nickname.draws == []

    def test_a_new_recruit_should_not_be_re_rolled(self, score,
                                                  fixed_nickname):
        # GIVEN a player who has not fired, THEN the nickname stays on the fixed
        # default. The spec gives "New recruit" as a constant, not as a lottery
        # entry, so it must never be drawn from a list:
        score.record_shot(ANY_WEAPON)
        assert score.hit_rate_percent == 0.0
        assert score.nickname == NEW_RECRUIT
        assert fixed_nickname.draws == []

    def test_crossing_into_a_tier_should_draw_exactly_once(self, score,
                                                           fixed_nickname):
        # GIVEN a shot that pushes the rate across a band boundary, THEN exactly
        # one name is drawn for that crossing:
        score.record_shot(ANY_WEAPON)
        score.record_hit()  # 100%, straight into the top band
        assert len(fixed_nickname.draws) == 1
        assert fixed_nickname.draws[0] == NICKNAME_TIERS[3][2]

    def test_staying_in_a_tier_should_hold_the_name(self, score,
                                                   fixed_nickname):
        # GIVEN a player already nicknamed for the top band, THEN more shots and
        # hits that keep the rate inside that band keep the name too (one draw
        # for the crossing and none after it). The spec's "stays until the rate
        # drops out of the tier" is the whole point - a name that changed every
        # shot would be unreadable:
        score.shots_fired, score.hits = 20, 18  # 90%
        score.record_shot(ANY_WEAPON)   # 85.7%
        score.record_shot(ANY_WEAPON)   # 81.8%
        score.record_hit()    # 86.4%
        score.record_hit()    # 90.9%
        assert score.hit_rate_percent >= 80.0
        assert len(fixed_nickname.draws) == 1
        assert score.nickname in NICKNAME_TIERS[3][2]

    def test_sliding_down_through_the_bands_should_draw_once_per_crossing(
            self, score, fixed_nickname):
        # GIVEN a 90% player who then sprays shot after shot into the dark, THEN
        # the name is re-rolled once for EACH band the rate slides through, in
        # order, and settles on the bottom band's list. Pinned as a sequence
        # because "draws exactly once per crossing" is the rule that a naive
        # "draw on every record" implementation breaks:
        score.shots_fired, score.hits = 10, 9  # 90%, top band
        for _ in range(160):
            score.record_shot(ANY_WEAPON)
        assert score.hit_rate_percent < 10.0
        assert fixed_nickname.draws == [NICKNAME_TIERS[3][2],
                                        NICKNAME_TIERS[2][2],
                                        NICKNAME_TIERS[1][2],
                                        NICKNAME_TIERS[0][2]]
        assert score.nickname in NICKNAME_TIERS[0][2]

    def test_a_leap_across_two_bands_should_draw_from_the_band_landed_in(
            self, score, fixed_nickname):
        # GIVEN a rate that jumps from the bottom band to the top in a single
        # event, THEN exactly one name is drawn and it comes from where the
        # player landed, not from the band they skipped over:
        # Two wild shots put the rate at 0.0% (the -1 slot); the one hit that
        # finally lands takes it to 50% in a single step, over the 0-10 and
        # 10-50 bands without ever sitting in either.
        score.shots_fired, score.hits = 2, 0
        score.record_hit()
        assert score.hit_rate_percent == 50.0
        assert fixed_nickname.draws == [NICKNAME_TIERS[2][2]]

    def test_every_tier_should_offer_a_name_list(self):
        # GIVEN the tier table, THEN every band has several names and the bands
        # are contiguous from 0 to 100. A gap would silently strand a rate in the
        # "New recruit" slot:
        assert [tier[0] for tier in NICKNAME_TIERS] == [0.0, 10.0, 50.0, 80.0]
        assert [tier[1] for tier in NICKNAME_TIERS] == [10.0, 50.0, 80.0,
                                                               100.0]
        assert all(len(tier[2]) >= 2 for tier in NICKNAME_TIERS)

    def test_the_tier_table_should_match_the_spec_bands(self):
        # GIVEN the spec's four bands (0-10, 10-50, 50-80, 80-100), THEN the
        # shipped names still belong to them. Pinning a couple of the lists by
        # hand because the names are user-visible text that a "tidy up" of this
        # table would silently change:
        assert "Blind woodsman" in NICKNAME_TIERS[0][2]
        assert "Amateur" in NICKNAME_TIERS[1][2]
        assert "Sharpshooter" in NICKNAME_TIERS[2][2]
        assert "Ace!" in NICKNAME_TIERS[3][2]


# ------------------------------------------------------------ weapon tallies

class TestWeaponTally:
    """Issue #9: who fired what, and the two names the Game Over screen wants.

    Every preference test below asserts the WEAPON it expects, by name, because
    the ticket's tie-break rules are only pinned if the names are the ones a
    tie actually needs resolving ("Cannon" before "Homing missiles", "Gravity
    wells" before everything else that fired once).
    """

    def test_a_run_that_never_fired_should_name_no_weapons_at_all(self, score):
        # GIVEN a craft that died with its cannon unfired, WHEN its run is
        # asked for a favorite, THEN neither category claims one: "N/A" twice
        # (issue #9, "if the game ended with no weapons being fired"):
        assert score.weapon_preferences() \
            == WeaponPreferences(NO_WEAPON, NO_WEAPON)

    def test_the_favorite_should_be_the_most_fired_weapon(self, score):
        # GIVEN a cannon-heavy run and a laser that fired twice, THEN the
        # cannon is the favorite and the laser - the only other weapon that
        # fired at all - is the least favorite:
        for _ in range(9):
            score.record_shot("Cannon")
        score.record_shot("Laser")
        score.record_shot("Laser")

        preferences = score.weapon_preferences()
        assert preferences.favorite == "Cannon"
        assert preferences.least_favorite == "Laser"

    def test_a_favorite_tie_should_go_to_the_alphabetically_first_name(
            self, score):
        # GIVEN the ticket's own example - the Cannon and the Homing missiles
        # both at exactly 100 shots - THEN the favorite is the Cannon, whose
        # "C" comes first; the least favorite comes from the one weapon that
        # fired something else:
        for _ in range(100):
            score.record_shot("Cannon")
            score.record_shot("Homing missiles")
        score.record_shot("Laser")

        preferences = score.weapon_preferences()
        assert preferences.favorite == "Cannon"
        assert preferences.least_favorite == "Laser"

    def test_the_least_favorite_tie_should_also_go_alphabetically(self, score):
        # GIVEN the ticket's second example - the Cannon well out in front and
        # every other saucer-fond weapon on exactly one shot - THEN the least
        # favorite is the alphabetically FIRST name in the tied group ("Gravity
        # wells"), not whichever key the dict happened to yield first. Note the
        # tied group excludes the favorite: the Cannon's 100 shots put it out
        # of the running for least-fired, so "C" does not win this one:
        for _ in range(100):
            score.record_shot("Cannon")
        for name in ("Tesla arcs", "Shield", "Gravity wells",
                     "Homing missiles", "Shrapnel mines"):
            score.record_shot(name)

        preferences = score.weapon_preferences()
        assert preferences.favorite == "Cannon"
        assert preferences.least_favorite == "Gravity wells"

    def test_a_weapon_that_never_fired_should_never_be_least_favorite(
            self, score):
        # GIVEN a run that only ever used the cannon, THEN the six weapon types
        # the craft never picked up are not "least favorite" - never carrying a
        # weapon is not a preference (issue #9: "least times fired where times
        # fired is not zero") - and the lone favorite does not get named twice:
        score.record_shot("Cannon")

        preferences = score.weapon_preferences()
        assert preferences.favorite == "Cannon"
        assert preferences.least_favorite == NO_WEAPON

    def test_every_weapon_fired_once_should_leave_least_favorite_blank(
            self, score):
        # GIVEN every weapon in the arsenal firing exactly once, THEN both
        # categories resolve to the same alphabetically-first name, and the
        # ticket answers that with "N/A" rather than with the same weapon
        # printed on two lines:
        for name in ("Tesla arcs", "Shield", "Gravity wells", "Cannon",
                     "Homing missiles", "Laser", "Shrapnel mines"):
            score.record_shot(name)

        preferences = score.weapon_preferences()
        assert preferences.favorite == "Cannon"
        assert preferences.least_favorite == NO_WEAPON

    def test_the_tie_break_should_ignore_letter_case(self, score):
        # GIVEN two weapons tied at one shot whose names sort one way by letter
        # and the other way by code point ("Zephyr" outranks "alpha" in a
        # case-SENSITIVE sort, because a capital Z is 90 and a lowercase a is
        # 97), THEN the least favorite is the one a reader would call first:
        # "alpha". Weapon names are prose, and the ones still arriving (issue
        # #13, #14) start with a lowercase letter and an accent mark - neither
        # of which may decide a tie on its own:
        for _ in range(5):
            score.record_shot("Cannon")
        score.record_shot("Zephyr")
        score.record_shot("alpha")

        preferences = score.weapon_preferences()
        assert preferences.favorite == "Cannon"
        assert preferences.least_favorite == "alpha"

    def test_an_accented_name_should_sort_under_its_plain_letter(self, score):
        # GIVEN a one-shot tie between "Vacuum cannon" and issue #14's weapon
        # name verbatim, THEN the accented name is the alphabetically first of
        # the two: its U with an umlaut reads as a plain U. Stripping the
        # accent is the whole test - a case-folded-but-not-normalised key
        # sorts "ü"
        # (code point 252) behind "v", and would hand this tie to the Vacuum
        # cannon:
        for _ in range(5):
            score.record_shot("Cannon")
        score.record_shot("Vacuum cannon")
        score.record_shot("Überraschung!")

        assert score.weapon_preferences().least_favorite == "Überraschung!"

    def test_record_shot_with_no_weapon_name_should_refuse_the_shot(
            self, score):
        # GIVEN a caller that cannot say which weapon fired, WHEN it records a
        # shot, THEN the shot is refused outright rather than filed under a
        # blank column the Game Over screen would have to print (and nothing
        # was counted, so the caller can fix itself and retry):
        with pytest.raises(ValueError):
            score.record_shot("")

        assert (score.shots_fired, score.shots_by_weapon) == (0, {})

    def test_a_column_at_zero_should_not_be_eligible_for_least_fired(
            self, score):
        # GIVEN a tally that carries an explicit zero for a weapon that never
        # fired - the shape a report that initialises every arsenal slot would
        # build - THEN the zero is passed over rather than named. The public
        # tally can only ever GROW columns, so this states the ticket's
        # "where times fired is not zero" rule where it is enforced, rather
        # than as a state a game can reach:
        score.record_shot("Cannon")
        score.record_shot("Cannon")
        score._shots_by_weapon["Tesla arcs"] = 0

        preferences = score.weapon_preferences()
        assert preferences.favorite == "Cannon"
        assert preferences.least_favorite == NO_WEAPON

    def test_the_tally_should_always_add_up_to_the_shot_total(self, score):
        # GIVEN any mixture of weapons, THEN the per-weapon columns sum to
        # shots_fired. That invariant is what a second counting call would
        # break, and why record_shot() insists on a name:
        for name in ("Cannon", "Laser", "Cannon", "Tesla arcs", "Cannon"):
            score.record_shot(name)
        assert sum(score.shots_by_weapon.values()) == score.shots_fired == 5
        assert score.shots_by_weapon == {"Cannon": 3, "Laser": 1,
                                         "Tesla arcs": 1}

    def test_the_tally_should_be_handed_out_as_a_copy(self, score):
        # GIVEN the tally a caller read out of the tracker, THEN writing to it
        # cannot rewrite the run: the columns are the verb's own bookkeeping,
        # and the Game Over screen reads them without getting the pen:
        score.record_shot("Cannon")

        read_by_a_caller = score.shots_by_weapon
        read_by_a_caller["Cannon"] = 99
        read_by_a_caller["Never fired"] = 7

        assert score.shots_by_weapon == {"Cannon": 1}
        assert score.weapon_preferences().favorite == "Cannon"
