"""Game Over Mode.

Reached by flying the craft into an asteroid, colliding with an enemy UFO,
or being hit by one's own (friendly fire) or an enemy (hostile fire)
projectile. ``special_message`` renders a green line between the heading
and the rest of the block (spec: Game Over Mode).

Issue #9 turned the screen into a run report: the heading and the death
message stay, the hints stay under them, and the run's numbers go between.
This module does not COUNT anything - ``build_game_over_report`` reads the
finished ``GameField`` (its score, its saucer tally, its weapon
preferences) plus the caller's game clock, exactly as ``build_hud_data``
reads the live world for the HUD panel. What lives here is the screen's own
two decisions: WHICH lines it shows, in what order, and how the block is
laid out.

The layout is one vertically centered stack (see ``_lines``) rather than the
heading-plus-offsets pair the screen used before, because a report is eleven
lines and the window can be as small as MIN_WINDOW_WIDTH x MIN_WINDOW_HEIGHT.
The stack is measured before it is drawn and the stat lines shrink to fit,
using the same line-height metric ``draw_centered_lines`` will apply - which
is why the sizing question is asked of ``font_manager`` instead of being
re-derived here.
"""

from dataclasses import dataclass
from typing import Optional

import pygame

from superasteroids.constants import (
    BLACK,
    BODY_FONT_SIZE,
    FPS,
    GAME_OVER_STAT_FONT_SIZE,
    GAME_OVER_STAT_MIN_FONT_SIZE,
    GREEN,
    HEADING_FONT_SIZE,
    RED,
    WHITE,
)
from superasteroids.font_manager import (
    block_height,
    draw_centered_lines,
    get_font,
)
from superasteroids.hud import format_game_time
from superasteroids.states.base import GameModeState


@dataclass(frozen=True)
class GameOverReport:
    """The finished run, in the Game Over screen's vocabulary (issue #9).

    Values, not labels - the labels are this module's business, and the
    numbers are somebody else's. Field order is the ticket's list order, so
    a reviewer can read the dataclass against the issue without a mapping.

    ``game_time_seconds`` is ACTIVE game time (spec: "time spent in Pause
    Mode and time spent between levels does not count"), which is the same
    clock the HUD has always printed; ``hit_rate_text`` arrives pre-formatted
    for the same reason ``HudData`` takes it that way: one rounding rule, one
    place that owns it.
    """

    game_time_seconds: int
    shots_fired: int
    hit_rate_text: str
    favorite_weapon: str
    least_favorite_weapon: str
    asteroids_hit: int
    ufo_kills: int
    nickname: str


def build_game_over_report(field, game_time_frames: int) -> GameOverReport:
    """The run's numbers, read off the world rather than from a mode.

    The caller supplies the ONLY number the world does not hold: how long the
    run has been in play, which is a mode clock (``GameState`` owns it, and
    ``build_hud_data`` takes it the same way for the same reason). Frames are
    converted here, at ``FPS``, so no screen has to know the frame rate.

    "Asteroids hit" is ``score.hits`` verbatim: the tracker already counts
    asteroid splits AND destructions by player weapons only, which is what
    the ticket asks for under a different label.
    """
    score = field.score
    preferences = score.weapon_preferences()
    return GameOverReport(
        game_time_seconds=game_time_frames // FPS,
        shots_fired=score.shots_fired,
        hit_rate_text=score.hit_rate_text(),
        favorite_weapon=preferences.favorite,
        least_favorite_weapon=preferences.least_favorite,
        asteroids_hit=score.hits,
        ufo_kills=field.ufo_kills,
        nickname=score.nickname,
    )


def report_stat_lines(report: GameOverReport) -> tuple:
    """The report as ``(text, color)`` pairs, in ticket order, font-free.

    Split out of the draw path because this is the function the tests read to
    check WHAT the screen says - labels, values, order, and the "N/A" cases
    - without rendering a single pixel. Colours ride along so the pairing
    (the game-time line wears the HUD's green, everything else white) is
    decided once rather than at blit time.
    """
    return (
        (f"Game time: {format_game_time(report.game_time_seconds)}", GREEN),
        (f"Shots fired: {report.shots_fired}", WHITE),
        (f"Hit rate: {report.hit_rate_text}", WHITE),
        (f"Favorite weapon: {report.favorite_weapon}", WHITE),
        (f"Least favorite weapon: {report.least_favorite_weapon}", WHITE),
        (f"Asteroids hit: {report.asteroids_hit}", WHITE),
        (f"UFOs destroyed: {report.ufo_kills}", WHITE),
        (f"Nickname: {report.nickname}", WHITE),
    )


class GameOverState(GameModeState):

    HEADING = "GAME OVER"
    RESTART_HINT = "Press R to restart"
    EXIT_HINT = "Press ESC to exit"

    # How far the measured block stays from the window edge. It is a fit
    # CHECK margin, not a layout offset: the block itself is centered, so
    # this only decides when the stat lines have to start shrinking.
    BLOCK_MARGIN = 8

    def __init__(self, app, special_message: Optional[str] = None,
                 report: Optional[GameOverReport] = None):
        super().__init__(app)
        self.special_message = special_message
        # Handed over by the mode that just ended (GameModeState.run_report).
        # None means the mode that died had no run to report, and the screen
        # shows what it showed before issue #9: heading, message, hints.
        self.report = report

    def handle_events(self, events: list) -> None:
        for event in events:
            if event.type != pygame.KEYDOWN:
                continue
            if event.key == pygame.K_r:  # K_r covers both 'r' and 'R'
                self.app.to_game()
            elif event.key == pygame.K_ESCAPE:
                self.app.to_title()

    def draw(self, screen: pygame.Surface) -> None:
        screen.fill(BLACK)
        # The starfield "never stops" (spec: Game Over Mode) - it keeps
        # animating behind the frozen heading and hints.
        self.app.starfield.draw(screen)
        width, height = screen.get_size()
        draw_centered_lines(screen, width // 2, height // 2,
                            self._lines(self._stat_font_size(width, height)))

    # --------------------------------------------------------- block layout

    def _lines(self, stat_font_size: int) -> list:
        """The whole screen as ONE ``(text, size, color)`` stack.

        One stack, one centering: the pre-issue screen parked the heading at
        a fixed offset above center and the hints at a fixed offset below it,
        which worked for three lines and silently overlaps itself for eleven.
        ``draw_centered_lines`` vertically centers what it is given, so the
        block stays balanced around the middle of ANY window and the offsets
        retire with this comment.
        """
        lines = [(self.HEADING, HEADING_FONT_SIZE, RED)]
        if self.special_message:
            # Spec: the special message sits between the heading and the
            # rest, in green.
            lines.append((self.special_message, BODY_FONT_SIZE, GREEN))
        if self.report is not None:
            lines.extend(
                (text, stat_font_size, color)
                for text, color in report_stat_lines(self.report)
            )
        lines.extend([
            (self.RESTART_HINT, BODY_FONT_SIZE, WHITE),
            (self.EXIT_HINT, BODY_FONT_SIZE, WHITE),
        ])
        return lines

    def _stat_font_size(self, width: int, height: int) -> int:
        """The biggest stat font the block still fits, down to the floor.

        Only the report shrinks. The heading, the death message and the hints
        keep their sizes, so a player on a squeezed window pays in points on
        the lines issue #9 ADDED rather than on text that was already there.
        """
        size = GAME_OVER_STAT_FONT_SIZE
        while (size > GAME_OVER_STAT_MIN_FONT_SIZE
               and not self._block_fits(size, width, height)):
            size -= 1
        return size

    def _block_fits(self, stat_font_size: int, width: int,
                    height: int) -> bool:
        """Would ``_lines(stat_font_size)`` fit this window?

        Measured with ``font_manager``'s own row heights and font widths, so
        the answer cannot disagree with what the draw call then does (the
        ``hud_panel_height`` argument, applied to a screen instead of a
        panel). Both axes matter: "Least favorite weapon: Shrapnel mines" is
        the longest line here and the minimum width is a real window.
        """
        lines = self._lines(stat_font_size)
        available_height = height - 2 * self.BLOCK_MARGIN
        if block_height(size for _, size, _ in lines) > available_height:
            return False
        available_width = width - 2 * self.BLOCK_MARGIN
        return all(get_font(size).size(text)[0] <= available_width
                   for text, size, _ in lines)
