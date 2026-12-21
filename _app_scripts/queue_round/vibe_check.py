"""Vibe Check in the queue: its deck, settings and session (the shared parts are in party_session).

The deck is the playlist's anime, one per franchise, each in its popularity group, with every title it goes by, so
none is dealt onto a board whose word is in its title. The game keeps the anime dealt and the words used in the
playlist's history, so the next game on it starts with fresh ones.
"""

from core.game_state import state
from _app_scripts.queue_round import party_history, party_session
from _app_scripts.queue_round.party_game import RECAP_SECONDS
from _app_scripts.queue_round.party_session import PartyMode, PartySession, clip_sources
from _app_scripts.queue_round.plot_points import _franchises, _names
from _app_scripts.queue_round.vibe_check_game import REVEAL_SUMMARY, TITLE, Card, Game, Settings
from _app_scripts.queue_round.vibe_check_stage import Stage


BANNER = "banners/vibe_check_round.webp"      # drawn by tools/build_vibe_check_banner.py
BOARD_LEAST = 8         # the smallest board the size setting allows


def _points(value):
    return f"{value} PT" if value == 1 else f"{value} PTS"


def _coming_up():
    settings = MODE.settings
    most = settings.most
    return (f"A word and a board of {settings.size} anime. Pick the anime that fit the word ({most} at most),\n"
            "all at the same time. Then the picks are revealed one at a time. Each round has a new word,\n"
            "and the oldest row of anime makes way for a new one.\n\n"
            f"A pick someone else also made: +{_points(settings.shared)} · "
            f"a pick nobody else made: −{_points(settings.lone)}")


def _build_deck(source, ranges):
    """The playlist's anime, one per franchise, each in its popularity group (on the deck worker)."""
    cards = []
    for data, title, entry, themes in party_session.collect_anime(source, one_per_series=True):
        mal = str(data.get("mal") or data.get("mal_id") or "").strip()
        key = f"mal:{mal}" if mal else f"title:{title.casefold()}"
        cards.append(Card(key, title, data["cover"], _franchises(data, key), _names(data), tuple(themes), entry,
                          party_session.tier_of(data, ranges)))
    return cards


class Session(PartySession):
    STAGE = Stage
    LOG_PREFIX = "vibe_check"
    LOG_PHASES = ("recap", "finished")
    HISTORY = "vibe_check"      # the anime dealt and the words used: the next game on this playlist starts fresh

    def _info_card(self, view):
        return view.get("playing") if view.get("reveal_stage") in ("card", "board", "summary") else None

    def _clip_span(self, view):
        game = self.game
        if view.get("reveal_stage") == "card" and game.reveal_index + 1 == len(game.reveals):
            # The last cover's theme plays on under the whole board and the round scores.
            return max(super()._clip_span(view), (view["remaining"] or 0) + REVEAL_SUMMARY + RECAP_SECONDS)
        return super()._clip_span(view)

    def _audio(self, now, view):
        if view.get("reveal_stage") == "intro":
            # A few seconds a cover: find every picked cover's theme before its turn comes.
            for reveal in self.game.reveals:
                card = self.game.cards[reveal.card]
                if reveal.card not in self.clips and card.tracks:
                    self.clips[reveal.card] = self.clip_worker.submit(clip_sources, card.tracks)
        super()._audio(now, view)

    def _preload_cards(self):
        return [self.game.card_view(card_id) for card_id in self.game.board]


POINTS = "Points:"
MODE = PartyMode(
    key="vibe_check", title=TITLE, settings=Settings, version=2, old_defaults={"reveal": {1: 5}}, retired=True,
    labels={"pick": "Pick the anime (seconds)",
            "most": "The most anime a player can pick",
            "size": "Anime on the board",
            "swap": "Anime that make way for new ones each round, the oldest first (0 keeps the board)",
            "reveal": "Show each picked anime, with its theme (seconds)",
            "rounds": "Rounds per game: one board each (0 for no limit)",
            "target": "Target score (0 for none)",
            "tiebreak": "Tie for the lead: play on until someone's ahead",
            "shared": f"{POINTS} each pick someone else also made",
            "lone": f"{POINTS} taken off for each pick nobody else made"},
    limits={"pick": (15, 600), "most": (1, 10), "size": (BOARD_LEAST, 20), "swap": (0, 20), "reveal": (2, 30),
            "rounds": (0, 999), "target": (0, 999), "tiebreak": (0, 1),
            "shared": (0, 10), "lone": (0, 10)},
    build_deck=_build_deck, deck_args=lambda: (party_session.difficulty_ranges(),),
    minimum=lambda settings: settings.size, requirement="anime with cover art (one per franchise)",
    count_noun="anime",
    make_game=lambda cards, settings: Game(cards, settings,
                                           past=party_history.recent(state.metadata.playlist, Session.HISTORY)),
    session=Session, coming_up=_coming_up, banner=BANNER,
    lobby_settings=("rounds", "target", "tiebreak", "most"),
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
