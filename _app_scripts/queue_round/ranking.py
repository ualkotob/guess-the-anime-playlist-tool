"""Ranking in the queue: its deck, settings and session (the shared parts are in party_session).

The deck is the playlist's anime, one per franchise, each in its popularity group and with its popularity rank. The
game keeps the anime dealt and the prompts used in the playlist's history, so the next game on it starts fresh.
"""

from core.game_state import state
from _app_scripts.queue_round import party_history, party_session
from _app_scripts.queue_round.party_game import RECAP_SECONDS
from _app_scripts.queue_round.party_session import PartyMode, PartySession, clip_sources, rank_of
from _app_scripts.queue_round.plot_points import _franchises
from _app_scripts.queue_round.ranking_game import TITLE, Card, Game, Settings
from _app_scripts.queue_round.ranking_stage import Stage


BANNER = "banners/ranking_round.webp"      # drawn by tools/build_ranking_banner.py
BOARD_LEAST = 5         # the smallest board: one question, with five anime still hidden


def _points(value):
    return f"{value} PT" if value == 1 else f"{value} PTS"


def _coming_up():
    settings = MODE.settings
    return (f"Everyone secretly ranks the same {settings.offered} anime for a prompt: their top {settings.ranked}.\n"
            "Then guess the room's combined ranking, one place or one anime at a time.\n"
            "The remaining places fill in after the questions.\n\n"
            f"Each right answer: +{_points(settings.right)}")


def _build_deck(source, ranges):
    """The playlist's anime, one per franchise, each in its popularity group (on the deck worker)."""
    cards = []
    for data, title, entry, themes in party_session.collect_anime(source, one_per_series=True):
        mal = str(data.get("mal") or data.get("mal_id") or "").strip()
        key = f"mal:{mal}" if mal else f"title:{title.casefold()}"
        cards.append(Card(key, title, data["cover"], _franchises(data, key), tuple(themes), entry,
                          party_session.tier_of(data, ranges), rank_of(data)))
    return cards


class Session(PartySession):
    STAGE = Stage
    LOG_PREFIX = "ranking"
    LOG_PHASES = ("recap", "finished")
    HISTORY = "ranking"     # the anime dealt and the prompts used: the next game on this playlist starts fresh

    def _info_card(self, view):
        question = view.get("question") or {}
        if view["phase"] == "reveal" or (view["phase"] == "question" and question.get("kind") == "where"):
            return view.get("playing")
        return view.get("playing") if view["phase"] == "final" else None

    def _clip_span(self, view):
        question = view.get("question") or {}
        if (view["phase"] == "reveal" and question.get("place") == 1
                and question.get("number") == question.get("of")):
            # First place's theme plays on under the final ranking and the round scores.
            fill = len(self.game.fill) or len(self.game._hidden())
            return max(super()._clip_span(view), (view["remaining"] or 0) + 2 + fill + self.game.settings.board
                       + RECAP_SECONDS)
        return super()._clip_span(view)

    def _audio(self, now, view):
        if view["phase"] == "locked":
            # A few seconds an answer: find every anime's theme before its turn comes.
            for card_id in self.game.board:
                card = self.game.cards[card_id]
                if card_id not in self.clips and card.tracks:
                    self.clips[card_id] = self.clip_worker.submit(clip_sources, card.tracks)
        super()._audio(now, view)

    def _preload_cards(self):
        return [self.game.card_view(card_id) for card_id in self.game.board]


POINTS = "Points:"
MODE = PartyMode(
    key="ranking", title=TITLE, settings=Settings, version=1, old_defaults={},
    labels={"rank": "Rank the anime (seconds)",
            "question": "Answer each question (seconds)",
            "reveal": "Show each answer, with its theme (seconds)",
            "board": "Show the completed ranking (seconds)",
            "offered": "Anime on each board",
            "ranked": "Anime each player ranks (at most the anime on the board)",
            "questions": "Questions a round (at most the anime on the board minus 4)",
            "rounds": "Rounds per game: one ranking each (0 for no limit)",
            "target": "Target score (0 for none)",
            "tiebreak": "Tie for the lead: play on until someone's ahead",
            "right": f"{POINTS} each right answer"},
    limits={"rank": (20, 600), "question": (5, 120), "reveal": (3, 30), "board": (3, 60),
            "offered": (BOARD_LEAST, 10), "ranked": (1, 10), "questions": (1, 6),
            "rounds": (0, 999), "target": (0, 999), "tiebreak": (0, 1), "right": (0, 10)},
    build_deck=_build_deck, deck_args=lambda: (party_session.difficulty_ranges(),),
    minimum=lambda settings: settings.offered, requirement="anime with cover art (one per franchise)",
    count_noun="anime",
    make_game=lambda cards, settings: Game(cards, settings,
                                           past=party_history.recent(state.metadata.playlist, Session.HISTORY)),
    session=Session, coming_up=_coming_up, banner=BANNER,
    lobby_settings=("rounds", "target", "tiebreak", "rank"),
)
SETTINGS_VERSION = MODE.version

queued, queue_pending, active, finished, playing = MODE.queued, MODE.queue_pending, MODE.active, MODE.finished, MODE.playing
clear_queue, toggle_queue, open_settings = MODE.clear_queue, MODE.toggle_queue, MODE.open_settings
settings_config, load_settings = MODE.settings_config, MODE.load_settings
start, resume_playback, dismiss = MODE.start, MODE.resume_playback, MODE.dismiss
pause, advance, finish, close_window, click = MODE.pause, MODE.advance, MODE.finish, MODE.close_window, MODE.click


def __getattr__(name):
    if name == "_session":      # the running session, for tools poking at a live game
        return MODE._session
    raise AttributeError(name)
