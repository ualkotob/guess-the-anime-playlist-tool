"""Imposter in the queue: its deck of anime and themes, settings and session (shared parts in party_session)."""

from collections import defaultdict
from dataclasses import dataclass
from uuid import uuid4

from core.game_state import state
from _app_scripts.queue_round import party_history, party_session
from _app_scripts.queue_round.imposter_game import CLUE_LENGTH, GRID, TITLE, Card, Game, Settings, Theme
from _app_scripts.queue_round.imposter_stage import Stage
from _app_scripts.queue_round.party_session import PartyMode, PartySession


BANNER = "banners/imposter_round.webp"        # drawn by tools/build_imposter_banner.py
TAG_RANK = 60           # an AniList tag counts when it's this central to the anime (0-100)
SKIP_TAG_CATEGORIES = {"sexual content", "demographic"}
BLAND_TAGS = {name.casefold() for name in (       # true of too many anime to say anything
    "Male Protagonist", "Female Protagonist", "Heterosexual", "Episodic", "Ensemble Cast", "Adult Cast",
    "Primarily Adult Cast", "Primarily Female Cast", "Primarily Male Cast", "Primarily Teen Cast",
    "Primarily Child Cast", "Full CGI", "Anthology", "Ecchi", "Nudity", "Erotica", "Hentai", "Gore",
)}
SKIP_GENRES = {"Hentai", "Erotica"}
SOURCES = {     # adaptation sources that make a theme ("Manga" and "Original" are true of too much)
    "Light novel": "a light novel", "Visual novel": "a visual novel", "Video game": "a video game",
    "Web manga": "a web manga", "Web novel": "a web novel", "Novel": "a novel", "4-koma manga": "a 4-koma manga",
    "Card game": "a card game", "Game": "a game", "Picture book": "a picture book", "Music": "music",
}


@dataclass(frozen=True)
class Deck:
    cards: list
    themes: list

    def __len__(self):
        return len(self.cards)


def _tags(data):
    """An anime's descriptive tags: AniList's (when central to it) and MAL's themes, by lowercase name."""
    tags = {}
    for name in data.get("themes") or []:
        if isinstance(name, str) and name.casefold() not in BLAND_TAGS:
            tags.setdefault(name.casefold(), name)
    anilist_id = data.get("anilist") or (state.metadata.file_metadata.get(str(data.get("mal"))) or {}).get("anilist")
    entry = state.metadata.anilist_metadata.get(str(anilist_id)) if anilist_id else None
    for tag in (entry or {}).get("tags") or []:
        name = tag.get("name")
        if (not name or tag.get("spoiler") or (tag.get("rank") or 0) < TAG_RANK
                or str(tag.get("category") or "").casefold() in SKIP_TAG_CATEGORIES
                or name.casefold() in BLAND_TAGS):
            continue
        tags.setdefault(name.casefold(), name)
    return tags


def _clue_words(tags, data):
    """Its tags and genres that are one word, for the lobby's sample clues: "Vampire", "Comedy"."""
    names = [*tags.values(), *(str(genre) for genre in data.get("genres") or ())]
    return tuple(dict.fromkeys(name for name in names if name.isalpha() and len(name) <= CLUE_LENGTH))


def _label(kind, value, names):
    if kind == "studio":        # "Studio Pierrot" already says so
        return value if value.casefold().startswith("studio") else f"Studio: {value}"
    if kind == "year":
        return f"Aired in {value}"
    if kind == "artist":
        return f"Songs by {value}"
    if kind == "source":
        return f"Based on {SOURCES[value]}"
    return names.get(value, value)


def _build_deck(playlist, ranges):
    """Every anime in the playlist with a cover, and every theme a grid's worth of them (from different
    series) share: tags, studios, air years, song artists and adaptation sources."""
    from _app_scripts.file.metadata import metadata_display

    cards, members, names = {}, defaultdict(set), {}
    for data, title, entry, themes in party_session.collect_anime(playlist, one_per_series=False):
        if SKIP_GENRES & set(data.get("genres") or []):
            continue
        series = [str(name).casefold().strip() for name in metadata_display.series_list(data, fallback_title=False)]
        series = [name for name in series if name not in ("", "n/a", "none", "unknown")]
        tags = _tags(data)
        card = Card(uuid4().hex, title, data["cover"], party_session.tier_of(data, ranges),
                    series[0] if series else title.casefold(), themes, entry, _clue_words(tags, data))
        cards[card.id] = card
        for key, name in tags.items():
            members[("tag", key)].add(card.id)
            names.setdefault(key, name)
        for studio in data.get("studios") or []:
            members[("studio", studio)].add(card.id)
        if year := party_session.year_of(data):
            members[("year", str(year))].add(card.id)
        for song in data.get("songs") or []:
            for artist in song.get("artist") or []:
                members[("artist", artist)].add(card.id)
        if data.get("source") in SOURCES:
            members[("source", data["source"])].add(card.id)
    themes = [Theme(kind, value, _label(kind, value, names), tuple(ids)) for (kind, value), ids in members.items()
              if len({cards[card].series for card in ids}) >= GRID]
    return Deck(list(cards.values()), themes)


def _coming_up():
    settings = MODE.settings
    tie_rule = ("Tied players are revealed in random order until the Imposter is found or all are cleared.\n"
                if settings.tie_accuses_imposter else "A tie for most votes accuses nobody.\n")
    return ("A grid of 15 anime that share a theme. Everyone is told the secret anime, except the Imposter.\n"
            "Give a one-word clue, then vote for who's bluffing.\n"
            f"{tie_rule}"
            "A caught Imposter gets one last guess at the anime.\n\n"
            f"{settings.found} PT for voting for the Imposter · {settings.escaped} PTS for an Imposter who escapes")


class Session(PartySession):
    STAGE = Stage
    LOG_PREFIX = "imposter"
    HISTORY = "imposter"        # the themes used: the next game on this playlist picks fresh ones first
    LOG_PHASES = ("answer", "recap", "finished")

    def _info_card(self, view):
        return view.get("playing") if view["phase"] == "answer" else None      # the secret, once it's out

    def _preload_cards(self):
        return [self.game.card_view(card) for card in self.game.grid]


POINTS = "Points:"
MODE = PartyMode(
    key="imposter", title=TITLE, settings=Settings, version=3,
    old_defaults={"guess": {1: 20}, "guessed": {1: 2, 2: 2}},  # 2: 30 seconds for the last guess; 3: +3 for getting it right
    labels={"clue": "Write a clue (seconds)", "vote": "Discuss and vote (seconds)",
            "guess": "A caught Imposter's last guess (seconds)", "rounds": "Rounds per game (0 for no limit)",
            "target": "Target score (0 for none)", "tiebreak": "Tie for the lead: play on until someone's ahead",
            "found": f"{POINTS} voting for the Imposter", "caught": f"{POINTS} catching the Imposter (each innocent)",
            "guessed": f"{POINTS} a caught Imposter guesses the anime", "escaped": f"{POINTS} the Imposter escapes",
            "unseen": f"{POINTS} the Imposter escapes without a vote",
            "tie_accuses_imposter": "Reveal tied suspects one at a time"},
    limits={"clue": (10, 300), "vote": (10, 300), "guess": (5, 120), "rounds": (0, 999), "target": (0, 999),
            "tiebreak": (0, 1), "found": (0, 10), "caught": (0, 10), "guessed": (0, 10), "escaped": (0, 10),
            "unseen": (0, 10), "tie_accuses_imposter": (0, 1)},
    build_deck=_build_deck, deck_args=lambda: (party_session.difficulty_ranges(),),
    minimum=lambda _settings: 3, requirement=f"themes shared by {GRID} anime from different series",
    count=lambda deck: len(deck.themes), count_noun="themes",
    make_game=lambda deck, settings: Game(
        deck.cards, deck.themes, settings, past=party_history.recent(state.metadata.playlist, Session.HISTORY)),
    session=Session, coming_up=_coming_up, banner=BANNER,
    lobby_settings=("rounds", "target", "tiebreak", "tie_accuses_imposter"),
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
