"""Fan Art in the queue: its deck, settings and session (the shared parts are in party_session).

The deck is the playlist's anime, one per franchise, each in its popularity group: the artist chooses from one of
each group. Guesses can be any anime the answer search finds.

The drawing goes to the player pages on its own, apart from the player views (sketch_relay, shared with the other
drawing games).
"""

from core.game_state import state
from _app_scripts.file.web_server import web_server  # noqa: F401 (tests reach the relay's server through here)
from _app_scripts.queue_round import majority_search, party_history, party_session
from _app_scripts.queue_round.fan_art_game import DECK_MINIMUM, TITLE, Card, Game, Settings
from _app_scripts.queue_round.fan_art_stage import Stage
from _app_scripts.queue_round.party_session import PartyMode, PartySession
from _app_scripts.queue_round.sketch_relay import LIVE_PACE, POLL_PACE, InkRelay  # noqa: F401 (paces, for tests)


BANNER = "banners/fan_art_round.webp"      # drawn by tools/build_fan_art_banner.py
PALETTE_BADGE = "\U0001F3A8"     # scoreboard badge for the artist


def _coming_up():
    settings = MODE.settings

    def points(value):
        return f"{value} PT" if value == 1 else f"{value} PTS"

    return ("Each round, one player draws an anime while everyone else guesses it.\n"
            "Guess by searching for the anime: any season of the right show counts.\n\n"
            f"First right guess: {points(settings.first)} · Second: {points(settings.second)} · Later: {points(settings.later)}\n"
            f"Artist: {points(settings.artist)} per 25% of guessers who get it, rounded up "
            f"(max {points(4 * settings.artist)})")


def _franchises(data, mal, found):
    """The search's franchise keys for a playlist anime: each of its series, its own id, and the search's own."""
    from _app_scripts.file.metadata import metadata_display

    keys = {f"mal:{mal}"}
    for name in metadata_display.series_list(data, fallback_title=False):
        name = str(name).casefold().strip()
        if name not in ("", "n/a", "none", "unknown"):
            keys.add(f"series:{name}")
    if found is not None:
        keys.add(found.franchise)
    return frozenset(keys)


def _build_deck(source, ranges):
    """The playlist's anime, one per franchise, each in its popularity group (on the deck worker). They're all
    guessable, even ones the search would otherwise hide."""
    from _app_scripts.file.metadata import metadata_display

    majority_search.CATALOG.warm()          # the guess search's index, ready before anyone types
    cards, allowed = [], set()
    for data, title, entry, themes in party_session.collect_anime(source, one_per_series=True):
        mal = str(data.get("mal") or data.get("mal_id") or "")
        if not mal:
            continue
        allowed.add(f"mal:{mal}")
        found = majority_search.CATALOG.get(f"mal:{mal}")
        japanese = str(data.get("title") or "").strip()
        alt = found.alt if found else (japanese if japanese != title else "")
        tracks = themes or (found.tracks if found else ())
        cards.append(Card(f"mal:{mal}", found.title if found else metadata_display.get_display_title(data),
                          data["cover"], alt, _franchises(data, mal, found), tuple(tracks),
                          tracks[0] if tracks else entry, party_session.tier_of(data, ranges)))
    majority_search.CATALOG.allow(allowed)
    return cards


class Session(InkRelay, PartySession):
    STAGE = Stage
    LOG_PREFIX = "fan_art"
    LOG_PHASES = ("result", "recap", "finished")
    HISTORY = "fan_art"         # the anime drawn: the next game on this playlist offers fresh ones first
    BADGE = ("fan_art", PALETTE_BADGE)
    INK_MODE = "fan_art"

    def __init__(self, mode, game, next_index):
        super().__init__(mode, game, next_index)
        self._init_relay()

    def _info_card(self, view):
        return view.get("playing") if view["phase"] == "result" else None     # the anime, once it's out

    def _preload_cards(self):
        game = self.game
        return [{"cover": game.cards[game.card].cover}] if game.card else []     # ready for the answer


POINTS = "Points:"
MODE = PartyMode(
    key="fan_art", title=TITLE, settings=Settings,
    version=3, old_defaults={"rounds": {1: 1}, "first": {1: 2, 2: 2}},     # 2: one drawing a round; 3: 3/2/1 scoring
    labels={"pick": "Choose an anime to draw (seconds)", "draw": "Draw and guess (seconds)",
            "result": "Show the answer, with its theme (seconds)",
            "hints": "Letter hints: the title as blanks at half time, a couple of letters near the end",
            "reroll": "Re-roll: the artist can swap all three anime for new ones, once a round",
            "rounds": "Rounds per game: one artist each (0 for no limit)",
            "target": "Target score (0 for none)",
            "tiebreak": "Tie for the lead: play on until someone's ahead",
            "first": f"{POINTS} the first right guess",
            "second": f"{POINTS} the second right guess",
            "later": f"{POINTS} each right guess after the first two",
            "artist": f"{POINTS} the artist, per 25% of guessers who get it (rounded up)"},
    limits={"pick": (5, 120), "draw": (20, 300), "result": (2, 60), "hints": (0, 1), "reroll": (0, 1), "rounds": (0, 999),
            "target": (0, 999), "tiebreak": (0, 1), "first": (0, 10), "second": (0, 10), "later": (0, 10), "artist": (0, 10)},
    build_deck=_build_deck, deck_args=lambda: (party_session.difficulty_ranges(),),
    minimum=lambda _settings: DECK_MINIMUM, requirement="anime with cover art (one per franchise)",
    count_noun="anime",
    make_game=lambda cards, settings: Game(cards, settings, majority_search.CATALOG,
                                           past=party_history.recent(state.metadata.playlist, Session.HISTORY)),
    session=Session, coming_up=_coming_up, banner=BANNER,
    lobby_settings=("rounds", "target", "tiebreak", "draw", "hints"),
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
