"""Scoring: shots, hits, hit rate, and the hit-rate nickname.

Spec: SuperAsteroids2.md -> "Scoring the game". The counters themselves are
trivial; the two things that are not are the nickname's re-roll rule (a new name
exactly once per tier CROSSING, then held) and the fact that the tiering reads
the ROUNDED, displayed rate - so 9.96% has to tier like the "10.0%" the player
actually sees.
"""

import pytest

from superasteroids.score import NEW_RECRUIT, NICKNAME_TIERS, ScoreTracker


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
            score.record_shot()
        score.record_hit()
        assert (score.shots_fired, score.hits) == (3, 1)
        assert score.hit_rate_percent == pytest.approx(33.3)

    def test_a_hit_should_be_recorded_once_per_asteroid_event(self, score):
        # GIVEN a salvo that clears two rocks with three shots, THEN the rate is
        # the ratio of the two counters. The interesting part is that HITS can
        # exceed nothing and SHOTS can exceed HITS by any amount - a spread
        # weapon is allowed to be wasteful:
        score.record_shot()
        score.record_shot()
        score.record_shot()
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
            score.record_shot()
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
            score.record_shot()
        assert score.hit_rate_percent == 0.0
        assert ScoreTracker._tier_for(0.0) == -1
        assert score.nickname == NEW_RECRUIT
        assert fixed_nickname.draws == []

    def test_a_new_recruit_should_not_be_re_rolled(self, score,
                                                  fixed_nickname):
        # GIVEN a player who has not fired, THEN the nickname stays on the fixed
        # default. The spec gives "New recruit" as a constant, not as a lottery
        # entry, so it must never be drawn from a list:
        score.record_shot()
        assert score.hit_rate_percent == 0.0
        assert score.nickname == NEW_RECRUIT
        assert fixed_nickname.draws == []

    def test_crossing_into_a_tier_should_draw_exactly_once(self, score,
                                                           fixed_nickname):
        # GIVEN a shot that pushes the rate across a band boundary, THEN exactly
        # one name is drawn for that crossing:
        score.record_shot()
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
        score.record_shot()   # 85.7%
        score.record_shot()   # 81.8%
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
            score.record_shot()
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
