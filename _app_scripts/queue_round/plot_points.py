"""Plot Points in the queue: its deck, settings and session (the shared parts are in party_session).

The deck is the playlist's anime, one per franchise, each in its popularity group (the Clue Giver chooses from one of
each), with every title it goes by, so none is offered with a board word in its title. The game keeps the anime
chosen and the words dealt in the playlist's history, so the next game on it starts with fresh ones.
"""

from core.game_state import state
from _app_scripts.queue_round import party_history, party_session
from _app_scripts.queue_round.party_game import RECAP_SECONDS, token_flight
from _app_scripts.queue_round.party_session import PartyMode, PartySession
from _app_scripts.queue_round.plot_points_game import DECK_MINIMUM, PICKS, TITLE, TOKENS_LINGER, Card, Game, Settings
from _app_scripts.queue_round.plot_points_stage import Stage


BANNER = "banners/plot_points_round.webp"      # drawn by tools/build_plot_points_banner.py
BOOK_BADGE = "\U0001F4D6"       # scoreboard badge for the Clue Giver
TAG_RANK = 60           # an AniList tag counts for the lobby's sample words when it's this central (0-100)


def _coming_up():
    settings = MODE.settings

    def points(value):
        return f"{value} PT" if value == 1 else f"{value} PTS"

    return ("A board of 16 words. Each round, one player secretly chooses an anime and the two words it fits best,\n"
            "and everyone else sees the anime and picks the two words. Used words make way for new ones.\n\n"
            f"Each word found: {points(settings.word)} · Both words: {points(PICKS * settings.word + settings.both)} total\n"
            f"Clue Giver: {points(settings.giver)} per 25% of possible word matches, rounded up "
            f"(max {points(4 * settings.giver)})")


def _names(data):
    """Every title an anime goes by: its Japanese and English titles and its synonyms."""
    names = [data.get("title"), data.get("eng_title"), *(data.get("synonyms") or [])]
    return tuple(dict.fromkeys(str(name).strip() for name in names
                               if name and str(name).strip() and str(name).strip().upper() != "N/A"))


def _franchises(data, key):
    from _app_scripts.file.metadata import metadata_display

    keys = {key}
    for name in metadata_display.series_list(data, fallback_title=False):
        name = str(name).casefold().strip()
        if name not in ("", "n/a", "none", "unknown"):
            keys.add(f"series:{name}")
    return frozenset(keys)


def _tags(data):
    """Its central AniList tags (no spoilers), genres and MAL themes, for the lobby's sample words."""
    anilist_id = data.get("anilist")
    entry = state.metadata.anilist_metadata.get(str(anilist_id)) if anilist_id else None
    names = [tag["name"] for tag in (entry or {}).get("tags") or () if isinstance(tag, dict) and tag.get("name")
             and not tag.get("spoiler") and (tag.get("rank") or 0) >= TAG_RANK]
    names += [*(data.get("genres") or ()), *(data.get("themes") or ())]
    return tuple(dict.fromkeys(str(name) for name in names))


def _build_deck(source, ranges):
    """The playlist's anime, one per franchise, each in its popularity group (on the deck worker)."""
    cards = []
    for data, title, entry, themes in party_session.collect_anime(source, one_per_series=True):
        mal = str(data.get("mal") or data.get("mal_id") or "").strip()
        key = f"mal:{mal}" if mal else f"title:{title.casefold()}"
        cards.append(Card(key, title, data["cover"], _franchises(data, key), _names(data), tuple(themes), entry,
                          party_session.tier_of(data, ranges), _tags(data)))
    return cards


class Session(PartySession):
    STAGE = Stage
    LOG_PREFIX = "plot_points"
    LOG_PHASES = ("answer", "recap", "finished")
    HISTORY = "plot_points"     # the anime chosen and the words dealt: the next game on this playlist starts fresh
    BADGE = ("plot_points", BOOK_BADGE)

    def _info_card(self, view):
        return view.get("playing") if view["phase"] == "answer" else None      # the anime, with its theme

    def _clip_span(self, view):
        remaining = view["remaining"] or 0
        if view["phase"] == "guess":
            remaining += token_flight(PICKS * view["guessing"]) + TOKENS_LINGER
        if view["phase"] in ("guess", "reveal"):
            remaining += self.game.settings.answer
        return max(super()._clip_span(view), remaining + RECAP_SECONDS)

    def _preload_cards(self):
        game = self.game
        # Whichever anime the giver chooses, its cover is ready when it turns up.
        return [game.card_view(card) for card in [*game.offers, *([game.anime] if game.anime else [])]]


POINTS = "Points:"
MODE = PartyMode(
    key="plot_points", title=TITLE, settings=Settings, version=2,
    old_defaults={"guess": {1: 45}},    # 2: picking the two words went from 45 seconds to 60
    labels={"clue": "Choose an anime and two words (seconds)",
            "reroll": "Re-roll: the Clue Giver can swap all three anime for new ones, once a round",
            "guess": "Pick the two words (seconds)",
            "answer": "Show the answer, with the anime's theme (seconds)",
            "stale": "Swap out a word on the board this many rounds, one a round (0 to keep them)",
            "rounds": "Rounds per game: one Clue Giver each (0 for no limit)",
            "target": "Target score (0 for none)",
            "tiebreak": "Tie for the lead: play on until someone's ahead",
            "word": f"{POINTS} each of the two words a guesser finds",
            "both": f"{POINTS} extra for finding both words",
            "giver": f"{POINTS} the Clue Giver, per 25% of possible word matches (rounded up)"},
    limits={"clue": (10, 600), "reroll": (0, 1), "guess": (10, 300), "answer": (2, 60), "stale": (0, 99),
            "rounds": (0, 999), "target": (0, 999), "tiebreak": (0, 1),
            "word": (0, 10), "both": (0, 10), "giver": (0, 10)},
    build_deck=_build_deck, deck_args=lambda: (party_session.difficulty_ranges(),),
    minimum=lambda _settings: DECK_MINIMUM, requirement="anime with cover art (one per franchise)",
    count_noun="anime",
    make_game=lambda cards, settings: Game(cards, settings,
                                           past=party_history.recent(state.metadata.playlist, Session.HISTORY)),
    session=Session, coming_up=_coming_up, banner=BANNER,
    lobby_settings=("rounds", "target", "tiebreak", "clue"),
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
