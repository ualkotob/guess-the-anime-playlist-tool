"""Abridged in the queue: its deck, settings and session (the shared parts are in party_session).

The deck is the playlist's anime, one per franchise, each in its popularity group, with what its clue card shows: the
facts line and the synopsis (its source credit stripped). Guesses can be any anime the answer search finds.

A synopsis is long, and the views go to every page whenever anything changes, so it isn't in them: a page asks for the
one it needs (a card in its hand, or its clue card) and gets it alone. The Sketch stage's drawing goes to the pages on
its own too (sketch_relay, shared with Fan Art).
"""

from core.game_state import state
from _app_scripts.file.web_server import web_server
from _app_scripts.queue_round import majority_search, party_history, party_session
from _app_scripts.queue_round.abridged_game import CLOSE_CALL, HAND_TIMES, TITLE, Card, Game, Settings, clean_synopsis
from _app_scripts.queue_round.abridged_stage import Stage
from _app_scripts.queue_round.fan_art import _franchises
from _app_scripts.queue_round.party_session import PartyMode, PartySession
from _app_scripts.queue_round.sketch_relay import InkRelay


BANNER = "banners/abridged_round.webp"      # drawn by tools/build_abridged_banner.py
SPEECH_BADGE = "\U0001F4AC"     # scoreboard badge for the clue giver


def _coming_up():
    return ("Draft a deck of anime, then the room guesses it three times, one clue giver at a time:\n"
            "describe it without the title's words, then one word, then a sketch with nothing said.\n"
            "Guess by searching for the anime: any anime from the right franchise counts.\n\n"
            "Each card got: 1 PT to the first right guess"
            + (f" (and to any within {round(CLOSE_CALL)} seconds of it)" if MODE.settings.close_calls else "")
            + " and 1 PT to the clue giver")


def _facts(data):
    """year · TV/Movie · studios: quick clues a synopsis often leaves out."""
    kind = "Movie" if str(data.get("type") or "") == "Movie" else "TV"
    studios = ", ".join(str(studio) for studio in (data.get("studios") or ())[:2])
    year = party_session.year_of(data)
    return " · ".join(part for part in (str(year) if year else "", kind, studios) if part)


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
        name = found.title if found else metadata_display.get_display_title(data)
        japanese = str(data.get("title") or "").strip()
        alt = found.alt if found else (japanese if japanese != name else "")
        english = str(data.get("eng_title") or "").strip()
        tracks = themes or (found.tracks if found else ())
        genres = ", ".join(str(genre) for genre in (data.get("genres") or ())[:5])
        cards.append(Card(f"mal:{mal}", name, data["cover"], alt, _franchises(data, mal, found), tuple(tracks),
                          tracks[0] if tracks else entry, party_session.tier_of(data, ranges),
                          english if english.casefold() != name.casefold() else "", _facts(data), genres,
                          clean_synopsis(data.get("synopsis"))))
    majority_search.CATALOG.allow(allowed)
    return cards


class Session(InkRelay, PartySession):
    STAGE = Stage
    LOG_PREFIX = "abridged"
    LOG_PHASES = ("result", "finished")
    HISTORY = "abridged"        # the anime drafted: the next game on this playlist deals fresh ones first
    BADGE = ("abridged", SPEECH_BADGE)
    INK_MODE = "abridged"

    def __init__(self, mode, game, next_index):
        super().__init__(mode, game, next_index)
        self._init_relay()
        web_server.set_party_card_info(game.card_info)

    def _info_card(self, view):
        return view.get("playing") if view["phase"] == "result" else None     # the turn's last card got

    def _preload_cards(self):
        game = self.game
        return [game.card_view(card_id) for card_id in game.deck]     # the screen shows each one once it's got


MODE = PartyMode(
    key="abridged", title=TITLE, settings=Settings, version=3,
    # 2: longer turns and cooldowns after the first playtest; 3: close calls instead of a wait after a right guess
    old_defaults={"turn": {1: 45}, "cooldown": {1: 2}, "cooldown_right": {2: 6}},
    labels={"deck": "Cards in the deck: the game's length",
            "draft": "Draft: choose which cards to keep (seconds)",
            "turn": "Each clue giver's turn in Describe and One word (seconds)",
            "turn_sketch": "Each clue giver's turn in Sketch (seconds)",
            "cooldown": "Wait after a wrong guess (seconds)",
            "cooldown_right": "Wait after a right guess (seconds, 0 for none)",
            "close_calls": f"Close calls: right guesses within {round(CLOSE_CALL)} seconds of the first score too, "
                           "the answer hidden till then (not in team play)",
            "carry": "Least time a clue giver has, carrying on into a new stage (seconds)",
            "result": "Show each turn's summary, with a theme (seconds)"},
    limits={"deck": (10, 40), "draft": (30, 120), "turn": (30, 120), "turn_sketch": (30, 180), "cooldown": (0, 30),
            "cooldown_right": (0, 30), "close_calls": (0, 1), "carry": (5, 30), "result": (4, 15)},
    build_deck=_build_deck, deck_args=lambda: (party_session.difficulty_ranges(),),
    minimum=lambda settings: settings.deck * HAND_TIMES, requirement="anime with cover art (one per franchise)",
    count_noun="anime",
    make_game=lambda cards, settings: Game(cards, settings, majority_search.CATALOG,
                                           past=party_history.recent(state.metadata.playlist, Session.HISTORY)),
    session=Session, coming_up=_coming_up, banner=BANNER,
    lobby_settings=("deck", "turn", "turn_sketch", "cooldown", "cooldown_right", "close_calls"),
    end_settings=("deck",),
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
