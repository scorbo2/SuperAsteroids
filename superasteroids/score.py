"""Game scoring: the run's stat sheet - shots, hits, hit rate, nickname.

Spec ("Scoring the game"):
  - shots fired = successful weapon activations (blocked presses excluded);
  - hits = asteroids split/destroyed by PLAYER weapons only;
  - hit rate = hits / shots * 100, one decimal, "0.0%" before any shot;
  - nickname is tiered by hit rate and re-rolled exactly ONCE per tier
    crossing, holding within a tier ("Ace!" stays until the rate drops
    below 80%).
Stats carry across levels and reset to zero at the start of a new game's
level 1 (a fresh GameState builds a fresh tracker).

Issue #9 added one run stat here: WHICH weapon fired each shot, which is what
makes the Game Over screen's favorite/least-favorite pair answerable. It joins
the shot total rather than standing beside it on purpose - the columns grow in
``record_shot`` alongside the total, so they can never disagree about how many
shots the run contained.

Issue #9's other new stat, the count of saucers the player destroyed, is
deliberately NOT tracked in this module: whoever performs the kill owns the
count of it, so that number is ``GameField.ufo_kills`` (``states/field.py``),
written by ``destroy_ufo``. Nothing here knows what a saucer is.
"""

import random
import unicodedata
from dataclasses import dataclass

# Hit-rate nickname (spec: "Scoring the game"). A displayed rate of EXACTLY
# 0.0% is the fixed "New recruit" slot - including "fired 60 shots, hit
# nothing", which reads 0.0% too. _tier_for() gates on rate <= 0.0, so the
# bottom row below is effectively 0.1%-9.9% and "No-hit wonder" requires at
# least one hit to earn. The rows are re-rolled membership lists, one pick per
# tier crossing.
NEW_RECRUIT = "New recruit"
NICKNAME_TIERS = (
    # (low, high, choices) - low inclusive, high exclusive, top tier inclusive
    (0.0, 10.0, ("Blind woodsman", "One-eyed Pete", "Unlucky Larry",
                 "No-hit wonder", "Terrible Tom")),
    (10.0, 50.0, ("Amateur", "Wannabe", "Poser", "Good Enough Gary")),
    (50.0, 80.0, ("Great!", "Sharpshooter", "Combat pilot", "Veteran")),
    (80.0, 100.0, ("Ace!", "Combat master", "Top gun", "Hunter")),
)

# What a weapon preference answers when it has no weapon to name (issue #9):
# nothing was ever fired, or one weapon fired everything. This is a VALUE the
# score hands back, not a screen label - the labels belong to the module that
# draws them, which is the display half of issue #9.
NO_WEAPON = "N/A"


@dataclass(frozen=True)
class WeaponPreferences:
    """The run's most-fired and least-fired weapons (issue #9).

    Deliberately ONE object rather than two accessors: the ticket's rule that a
    weapon which wins both categories loses the second one couples the two
    answers, and a pair computed together cannot answer them differently.
    """

    favorite: str
    least_favorite: str


def _alphabetization_key(name: str) -> tuple:
    """Sort key for the ticket's "ties resolved alphabetically, take the
    first" rule: the reading of "alphabetically" a person would use.

    Case-folded, because the names sorted here are player-visible prose and no
    reader files "Freeze ray" behind "Cannon" for want of a capital letter.
    Accents are then stripped (NFD, combining marks dropped), which is what
    puts issue #14's "Überraschung!" under U rather than behind every plain
    ASCII name - it sorts like the word "Ueberraschung", the way a German
    dictionary gives up and files it too.

    The case-folded and raw names follow as the second and third keys, so two
    names that reduce to the same letters still order deterministically instead
    of in whatever order the tally dict happens to yield them.
    """
    decomposed = unicodedata.normalize("NFD", name).casefold()
    letters = "".join(character for character in decomposed
                      if not unicodedata.combining(character))
    return (letters, name.casefold(), name)


class ScoreTracker:

    def __init__(self):
        self.shots_fired = 0
        self.hits = 0
        # Weapon TYPE name -> shots that weapon fired (issue #9). Keyed by the
        # name string the icons and the HUD already carry, NOT by an entry in
        # some new per-weapon table: the weapons still coming in issues #13 and
        # #14 must need no row here to get tallied.
        self._shots_by_weapon: dict = {}
        self._nickname = NEW_RECRUIT
        self._tier = self._tier_for(0.0)

    @property
    def shots_by_weapon(self) -> dict:
        """Shots per weapon type, as a copy (issue #9).

        Copied and read-only on purpose: the tally grows in ``record_shot`` and
        nowhere else, which is the only reason it can be trusted to still agree
        with ``shots_fired``.
        """
        return dict(self._shots_by_weapon)

    @property
    def hit_rate_percent(self) -> float:
        """Hit rate rounded to ONE decimal (the display precision).

        Rounded here rather than at display time so the nickname tiering
        always agrees with the number the HUD shows (9.96 -> "10.0%" must
        tier like 10%, whatever the raw fraction says).
        """
        if self.shots_fired == 0:
            return 0.0
        return round(self.hits / self.shots_fired * 100.0, 1)

    def hit_rate_text(self) -> str:
        return f"{self.hit_rate_percent:.1f}%"

    @property
    def nickname(self) -> str:
        return self._nickname

    def record_shot(self, weapon_name: str) -> None:
        """One successful activation of the weapon called ``weapon_name``.

        The name is a REQUIRED argument (issue #9): a shot that arrived without
        one would land in the total and in nobody's column, and the two would
        then disagree quietly for the rest of the run. The one caller is the
        kernel's press routing, which always knows what is in hand - hence the
        raise instead of a default, because a blank column printed on the Game
        Over screen is a worse failure than a loud one at the caller that
        stopped knowing what it was holding.
        """
        if not weapon_name:
            raise ValueError(
                "a shot must name the weapon that fired it, or the per-weapon "
                "tally stops adding up to the shot total")
        self.shots_fired += 1
        self._shots_by_weapon[weapon_name] = (
            self._shots_by_weapon.get(weapon_name, 0) + 1)
        self._sync_nickname()

    def record_hit(self) -> None:
        self.hits += 1
        self._sync_nickname()

    def weapon_preferences(self) -> WeaponPreferences:
        """The most- and least-fired weapons of the run (issue #9).

        The ticket's rules, in the order the code applies them:
          - only a weapon that fired at all can be the least favorite (the
            weapon you never picked up is not a preference);
          - ties in either category go to the alphabetically FIRST name;
          - no shots at all -> both "N/A";
          - both categories resolving to the SAME weapon -> the least favorite
            becomes "N/A", because naming it twice would report a dislike the
            player never showed.
        """
        fired = [name for name, shots in self._shots_by_weapon.items()
                 if shots > 0]
        if not fired:
            return WeaponPreferences(NO_WEAPON, NO_WEAPON)
        favorite = min(fired, key=lambda name: (-self._shots_by_weapon[name],
                                                _alphabetization_key(name)))
        fewest_shots = min(self._shots_by_weapon[name] for name in fired)
        least_favorite = min((name for name in fired
                              if self._shots_by_weapon[name] == fewest_shots),
                             key=_alphabetization_key)
        if least_favorite == favorite:
            least_favorite = NO_WEAPON
        return WeaponPreferences(favorite, least_favorite)

    def _sync_nickname(self) -> None:
        tier = self._tier_for(self.hit_rate_percent)
        if tier != self._tier:
            self._tier = tier
            self._nickname = (
                NEW_RECRUIT if tier < 0
                else random.choice(NICKNAME_TIERS[tier][2])
            )

    @staticmethod
    def _tier_for(rate: float) -> int:
        """Tier index for a displayed hit rate: -1 = "New recruit" (0%),
        0..3 = the NICKNAME_TIERS entries. Boundaries follow the spec's
        "between X% and Y%" bands with the low end inclusive (10.0% is
        an "Amateur"-band rate, 80.0% is "Ace!"-band, 100.0% tops out).

        The <= 0.0 gate ahead of the loop is the one deviation from the band
        table: a flat 0.0% is a New recruit at any number of shots, so tier 0's
        0.0 low end is never reached from above."""
        if rate <= 0.0:
            return -1
        for index, (_low, high, _choices) in enumerate(NICKNAME_TIERS):
            if rate < high or index == len(NICKNAME_TIERS) - 1:
                return index
        return len(NICKNAME_TIERS) - 1  # unreachable; defensive
