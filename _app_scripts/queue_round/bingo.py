"""Bingo in the queue: its deck, settings and session (the shared parts are in party_session).

The deck is the playlist's anime, one per franchise, each with the squares it fits (bingo_board): every square is
measured on the playlist, so the boards suit what will actually be called. The game keeps the anime it called in the
playlist's history, so the next game on it starts with fresh ones.

Each call's theme starts with the call and plays through its reveal. The next call is chosen as each call goes up, so
its theme has the call and the reveal to be found in. The round's last theme carries on under the results and the
standings.
"""

from dataclasses import replace
from datetime import date

from core.game_state import state
from _app_scripts.queue_round import party_history, party_session
from _app_scripts.queue_round.bingo_board import Card, Pool, facts_of, fits, generated, load_squares, measure
from _app_scripts.queue_round.bingo_game import RESULT_AT, TITLE, Game, Settings
from _app_scripts.queue_round.bingo_stage import Stage
from _app_scripts.queue_round.not_this_year_deck import clean_title
from _app_scripts.queue_round.party_session import CLIP_SPAN, PartyMode, PartySession, clip_sources, log_entry


BANNER = "banners/bingo_round.webp"     # drawn by tools/build_bingo_banner.py
MINIMUM = 60                # anime a game needs: enough for boards of every band and a round of calls


def _points(value):
    return f"{value} PT" if value == 1 else f"{value} PTS"


def _coming_up():
    settings = MODE.settings
    return ("Bingo, with anime: everyone has the same board of categories, like “From a manga” or “Isekai”.\n"
            "Each call is an anime: put it on a square it fits. The middle takes any anime, once.\n"
            "Five in a row is bingo. Most rounds end after a few bingos, so second and third place count too.\n\n"
            f"Each round: first place {_points(settings.points)}, last nothing, and the places between evenly spread, "
            "to the nearest point. Ties share the points for their places, rounded down.")


def _facts_line(data, year):
    """The reveal's facts: when it aired, its source, its length, its studio."""
    episodes = data.get("episodes") if isinstance(data.get("episodes"), int) else 0
    kind = str(data.get("type") or "")
    length = ("Movie" if kind == "Movie" else f"{episodes} episode{'s' if episodes != 1 else ''}" if episodes
              else kind)
    studios = ", ".join(str(studio) for studio in (data.get("studios") or ())[:2])
    source = str(data.get("source") or "")
    return tuple(part for part in (str(year) if year else "", source if source != "Unknown" else "", length, studios)
                 if part)


def _genres_line(data, anilist):
    names = list(dict.fromkeys([*(data.get("genres") or ()), *((anilist or {}).get("genres") or ())]))
    names += [theme for theme in (data.get("themes") or ())[:2] if theme not in names]
    return ", ".join(str(name) for name in names[:5])


def _build_deck(source, ranges, this_year):
    """The playlist's anime, one per franchise, each with the squares it fits, and every square measured on them (on
    the deck worker)."""
    anilist = state.metadata.anilist_metadata
    raw, spellings = [], {}
    for data, title, entry, themes in party_session.collect_anime(source, one_per_series=True):
        title = clean_title(title)
        if not title:
            continue
        mal = str(data.get("mal") or data.get("mal_id") or "").strip()
        key = f"mal:{mal}" if mal else f"title:{title.casefold()}"
        anilist_id = data.get("anilist")
        entry_anilist = anilist.get(str(anilist_id)) if anilist_id else None
        year = party_session.year_of(data)
        facts = facts_of(data, entry_anilist, year)
        for studio in data.get("studios") or ():
            spellings.setdefault(("studio", " ".join(str(studio).split()).casefold()), str(studio))
        for song in data.get("songs") or ():
            for artist in (song.get("artist") or ()) if isinstance(song, dict) else ():
                spellings.setdefault(("artist", " ".join(str(artist).split()).casefold()), str(artist))
        raw.append((key, title, data, entry, themes, facts, party_session.tier_of(data, ranges), entry_anilist, year))
    squares = load_squares(this_year) + generated([item[5] for item in raw], spellings)
    cards = []
    for key, title, data, entry, themes, facts, tier, entry_anilist, year in raw:
        keys = frozenset(square.key for square in squares if fits(square, facts))
        cards.append(Card(key, title, data["cover"], tier, keys, _facts_line(data, year),
                          _genres_line(data, entry_anilist), tuple(themes), entry))
    catalog = measure(squares, [(card.id, card.tier, card.squares) for card in cards])
    known = set(catalog.squares)
    return Pool(tuple(replace(card, squares=card.squares & known) for card in cards), catalog)


class Session(PartySession):
    STAGE = Stage
    LOG_PREFIX = "bingo"
    LOG_PHASES = ("reveal",)
    HISTORY = "bingo"           # the anime called: the next game on this playlist starts fresh
    logged_round = 0

    def _info_card(self, view):
        if view["phase"] == "reveal" and view.get("scene_elapsed", 0) >= RESULT_AT:
            return (view.get("call") or {}).get("id")
        return None

    def _clip_span(self, view):
        # A call: the place time, then its reveal (and, for the last, the results under it).
        settings = self.game.settings
        return max(CLIP_SPAN, settings.place + settings.reveal + 10)

    def _audio(self, now, view):
        upcoming = (view.get("upcoming") or {}).get("id")
        if upcoming and upcoming not in self.clips and self.game.cards[upcoming].tracks:
            # Find the next call's theme during this one, so it starts as soon as it's called.
            self.clips[upcoming] = self.clip_worker.submit(clip_sources, self.game.cards[upcoming].tracks)
        super()._audio(now, view)

    def _preload_cards(self):
        view = self.game.view(0)
        return [card for card in (view["call"], view.get("upcoming")) if card]

    def _log_session(self):
        game = self.game
        if game.phase == "results" and game.round_index > self.logged_round:
            self.logged_round = game.round_index
            log_entry({"type": "bingo_round", **game.round_record()})
        super()._log_session()


POINTS = "Points:"
MODE = PartyMode(
    key="bingo", title=TITLE, settings=Settings, version=3,     # 3: points for first place, no longer per quarter
    old_defaults={"place": {1: 15}, "reveal": {1: 6}, "points": {1: 2, 2: 2}},
    labels={"rounds": "Rounds per game (0 for no limit)",
            "place": "Seconds to place each call",
            "reveal": "Show each reveal: the squares it fits and everyone's result (seconds)",
            "calls": "Most calls in a round",
            "points": f"{POINTS} first place in a round (the places after get evenly less, down to 0)",
            "cards": "Bingo cards during regular themes (everyone's own card on the player page)",
            "card_bonus": f"{POINTS} a finished Bingo card's bonus (plus 1 for every 2 filled squares)"},
    limits={"rounds": (0, 999), "place": (10, 60), "reveal": (4, 20), "calls": (10, 60), "points": (0, 40),
            "cards": (0, 1), "card_bonus": (0, 40)},
    build_deck=_build_deck, deck_args=lambda: (party_session.difficulty_ranges(), date.today().year),
    minimum=lambda settings: MINIMUM,
    requirement="anime with cover art and details",
    count_noun="anime",
    make_game=lambda pool, settings: Game(pool, settings,
                                          past=party_history.recent(state.metadata.playlist, Session.HISTORY)),
    session=Session, coming_up=_coming_up, banner=BANNER,
    lobby_settings=("rounds",), end_settings=("rounds",),
)
SETTINGS_VERSION = MODE.version

queued, queue_pending, active, finished, playing = MODE.queued, MODE.queue_pending, MODE.active, MODE.finished, MODE.playing
clear_queue, toggle_queue, open_settings = MODE.clear_queue, MODE.toggle_queue, MODE.open_settings
settings_config, load_settings = MODE.settings_config, MODE.load_settings


def _apply_settings(values, _load=MODE.load_settings):
    """The settings window's Apply: Bingo cards turn on or off on every page straight away."""
    _load(values)
    from _app_scripts.queue_round import bingo_cards
    bingo_cards.settings_changed()


MODE.load_settings = _apply_settings        # the window's Apply (startup loads go through load_settings above)
start, resume_playback, dismiss = MODE.start, MODE.resume_playback, MODE.dismiss
pause, advance, finish, close_window, click = MODE.pause, MODE.advance, MODE.finish, MODE.close_window, MODE.click


def __getattr__(name):
    if name == "_session":      # the running session, for tools poking at a live game
        return MODE._session
    raise AttributeError(name)
