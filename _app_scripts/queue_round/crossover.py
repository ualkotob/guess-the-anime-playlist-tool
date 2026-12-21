"""Crossover in the queue: its deck, settings and session (the shared parts are in party_session)."""

from uuid import uuid4

from _app_scripts.queue_round import party_session
from _app_scripts.queue_round.crossover_game import DECK_MINIMUM, TITLE, Card, Game, Settings
from _app_scripts.queue_round.crossover_stage import Stage
from _app_scripts.queue_round.party_session import PartyMode, PartySession


BANNER = "banners/crossover_round.webp"        # drawn by tools/build_crossover_banner.py


def _coming_up():
    settings = MODE.settings

    def points(value):
        return f"{value} PT" if value == 1 else f"{value} PTS"

    return ("A grid of 12 anime. Each turn, one player secretly links two of them with a one-word clue,\n"
            "and everyone else picks the two they think it means. Found pairs make way for new anime.\n\n"
            f"Find the pair: {points(settings.found)} · Clue Giver: up to {points(settings.everyone)} "
            "when everyone finds it")


def _build_deck(playlist, ranges):
    """The best-known anime of every franchise in the playlist with a cover, each in its popularity group;
    the grid leans on the well-known ones (crossover_game.MIX)."""
    return [Card(uuid4().hex, title, data["cover"], party_session.tier_of(data, ranges), themes, entry)
            for data, title, entry, themes in party_session.collect_anime(playlist, one_per_series=True)]


class Session(PartySession):
    STAGE = Stage
    LOG_PREFIX = "crossover"
    LOG_PHASES = ("answer", "recap", "finished")

    def _info_card(self, view):
        return view.get("playing") if view["phase"] == "answer" else None      # the pair's anime whose theme plays

    def _preload_cards(self):
        game = self.game
        # The pair's replacements are drawn at the answer, so their covers are ready for the next turn.
        return [game.card_view(card) for card in game.grid + game.incoming]


POINTS = "Points:"
MODE = PartyMode(
    key="crossover", title=TITLE, settings=Settings, version=1, old_defaults={}, retired=True,
    labels={"clue": "Pick a pair and give a clue (seconds)", "guess": "Pick the two anime (seconds)",
            "reveal": "Show each anime of the pair (seconds)",
            "rounds": "Rounds per game (0 for no limit)", "target": "Target score (0 for none)",
            "tiebreak": "Tie for the lead: play on until someone's ahead",
            "found": f"{POINTS} finding the pair", "everyone": f"{POINTS} Clue Giver, when everyone finds it",
            "half": f"{POINTS} Clue Giver, when at least half find it",
            "anyone": f"{POINTS} Clue Giver, when anyone finds it"},
    limits={"clue": (10, 600), "guess": (10, 300), "reveal": (2, 60), "rounds": (0, 999), "target": (0, 999), "tiebreak": (0, 1),
            "found": (0, 10), "everyone": (0, 10), "half": (0, 10), "anyone": (0, 10)},
    build_deck=_build_deck, deck_args=lambda: (party_session.difficulty_ranges(),),
    minimum=lambda _settings: DECK_MINIMUM, requirement="anime with cover art, from different series",
    count_noun="anime", make_game=Game, session=Session, coming_up=_coming_up, banner=BANNER,
    lobby_settings=("rounds", "target", "tiebreak"),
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
