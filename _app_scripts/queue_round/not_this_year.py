"""Not This Year in the queue: its deck, settings and session (the shared parts are in party_session).

The deck is the playlist's anime with an air year in the window (not_this_year_deck), each in its popularity group;
a year the playlist hasn't got comes from the whole collection. The game keeps the anime it showed in the playlist's
history, so the next game on it starts with fresh ones.

Each anime's theme starts as it turns up and plays on while it goes round the table, then through its take. The info
popup waits until its year is out, because it would give the year away, then rises into the room kept for it at the
bottom of the screen. The last anime's theme carries on under the count.
"""

from datetime import date

from core.game_state import state
from _app_scripts.queue_round import party_history, party_session
from _app_scripts.queue_round.not_this_year_deck import YEARS, Card, Pool, clean_title, newest_year
from _app_scripts.queue_round.not_this_year_game import FIRST_TURN_EXTRA, TITLE, Game, Settings
from _app_scripts.queue_round.not_this_year_stage import Stage, year_at
from _app_scripts.queue_round.party_session import CLIP_SPAN, PartyMode, PartySession, clip_sources, log_entry


BANNER = "banners/not_this_year_round.webp"     # drawn by tools/build_not_this_year_banner.py
NEAREST = 5             # anime a year gets when the difficulty mode plays none from it: the nearest in popularity


def _points(value):
    return f"{value} PT" if value == 1 else f"{value} PTS"


def _coming_up():
    settings = MODE.settings
    year = ("Each one's year and points show while it's up." if settings.open_years
            else "Each one's year stays hidden until someone takes it.")
    return (f"Anime come up one at a time, and newer ones are worth more points. {year}\n"
            "On your turn, take the anime and the chips on it, or pay a chip to pass. Years in a row count only\n"
            "the oldest. Lowest score wins each deck: your anime's points, minus your chips.\n\n"
            f"Each deck: first place {_points(settings.points)}, last nothing, and the places between evenly spread, "
            "to the nearest point. Ties share the points for their places, rounded down.")


def _franchises(data, key):
    from _app_scripts.file.metadata import metadata_display

    keys = {key}
    for name in metadata_display.series_list(data, fallback_title=False):
        name = str(name).casefold().strip()
        if name not in ("", "n/a", "none", "unknown"):
            keys.add(f"series:{name}")
    return frozenset(keys)


def _card(data, title, key, tracks, entry, ranges):
    title = clean_title(title)
    year = party_session.year_of(data)
    if not title or not year:
        return None
    return Card(key, title, data["cover"], year, _franchises(data, key), tuple(tracks), entry,
                party_session.tier_of(data, ranges), str(data.get("season") or ""))


def _build_deck(source, ranges, this_year):
    """The playlist's anime in the window of years, sequels too, each in its popularity group; a year the playlist
    hasn't got comes from the whole collection, as near its difficulty mode as there is (on the deck worker)."""
    cards = []
    for data, title, entry, themes in party_session.collect_anime(source, one_per_series=False):
        mal = str(data.get("mal") or data.get("mal_id") or "").strip()
        card = _card(data, title, f"mal:{mal}" if mal else f"title:{title.casefold()}", themes, entry, ranges)
        if card is not None:
            cards.append(card)
    newest = newest_year([card.year for card in cards], this_year)
    if newest is None:
        return Pool((), this_year - YEARS + 1)
    first = newest - YEARS + 1
    cards = [card for card in cards if first <= card.year <= newest]
    missing = set(range(first, newest + 1)) - {card.year for card in cards}
    if missing:
        cards += _from_collection(missing, ranges, {card.id for card in cards}, source)
    return Pool(tuple(cards), first)


def _from_collection(years, ranges, have, source):
    """Anime from the whole collection for years the playlist hasn't got: a cover, a title and a theme to play. All of
    a year's that the playlist's difficulty mode plays, or the few nearest to it in popularity."""
    from _app_scripts.file.metadata import metadata_display
    from _app_scripts.queue_round.cash_out_deck import ANIME_TYPES, BLOCKED_GENRES
    from _app_scripts.queue_round.majority_search import theme_entries

    found = {}          # year -> [(how far from the mode, rank, card)]
    for mal, data in list(state.metadata.anime_metadata.items()):
        key = f"mal:{mal}"
        if (not isinstance(data, dict) or key in have or party_session.year_of(data) not in years
                or str(data.get("type") or "").casefold() not in ANIME_TYPES
                or {str(genre).casefold() for genre in data.get("genres") or ()} & BLOCKED_GENRES):
            continue
        cover = data.get("cover")
        title = metadata_display.get_display_title(data)
        if not isinstance(cover, str) or not cover.startswith(("https://", "http://")) or title == "No Title Found":
            continue
        tracks = theme_entries(mal)
        if not tracks:
            continue
        card = _card(data, title, key, tracks, tracks[0], ranges)
        if card is not None:
            found.setdefault(card.year, []).append(
                (party_session.mode_distance(data, source), party_session.rank_of(data), card))
    cards = []
    for options in found.values():
        played = [card for distance, _rank, card in options if not distance]
        cards += played or [card for _distance, _rank, card in sorted(options, key=lambda option: option[:2])[:NEAREST]]
    return cards


class Session(PartySession):
    STAGE = Stage
    LOG_PREFIX = "not_this_year"
    LOG_PHASES = ("reveal",)
    HISTORY = "not_this_year"   # the anime shown: the next game on this playlist starts fresh
    logged_deck = 0

    def _info_card(self, view):
        # Only once the year is out: the popup's season would give it away.
        if view["phase"] == "reveal" and view.get("scene_elapsed", 0) >= year_at(view.get("open_years")):
            return (view.get("current") or {}).get("id")
        return None

    def _clip_span(self, view):
        # A card goes round the table, a few seconds a turn, then its take: leave room for a long one.
        settings = self.game.settings
        return max(CLIP_SPAN, FIRST_TURN_EXTRA + 4 * settings.turn + settings.reveal)

    def _audio(self, now, view):
        upcoming = (view.get("upcoming") or {}).get("id")
        if upcoming and upcoming not in self.clips and self.game.cards[upcoming].tracks:
            # Find the next anime's theme while this one is up, so it starts as soon as it turns up.
            self.clips[upcoming] = self.clip_worker.submit(clip_sources, self.game.cards[upcoming].tracks)
        super()._audio(now, view)

    def _preload_cards(self):
        view = self.game.view(0)
        cards = [card for card in (view["current"], view["upcoming"]) if card]
        for row in view["players"]:
            cards += row.get("cards") or []
        return cards

    def _log_session(self):
        game = self.game
        if game.phase == "count" and game.deck_index > self.logged_deck:
            self.logged_deck = game.deck_index
            log_entry({"type": "not_this_year_deck", **game.deck_record()})
        super()._log_session()


POINTS = "Points:"
MODE = PartyMode(
    key="not_this_year", title=TITLE, settings=Settings, version=2,   # 2: points for first place, not per quarter
    old_defaults={"points": {1: 2}},
    labels={"rounds": "Decks per game (0 for no limit)",
            "turn": f"Seconds for each turn (first turn on each anime gets +{FIRST_TURN_EXTRA} seconds)",
            "reveal": "Show each take: the year, the title and the info (seconds)",
            "points": f"{POINTS} first place in a deck (the places after get evenly less, down to 0)",
            "open_years": "Show the years: each anime's year and cost while it's up, to learn the rules (a change "
                          "during a deck starts with the next deck)"},
    limits={"rounds": (0, 999), "turn": (5, 60), "reveal": (3, 20), "points": (0, 40), "open_years": (0, 1)},
    build_deck=_build_deck, deck_args=lambda: (party_session.difficulty_ranges(), date.today().year),
    minimum=lambda settings: YEARS,
    requirement="years of anime with cover art and an air date (one anime for each of the last 33 years)",
    count_noun="years of anime",
    make_game=lambda pool, settings: Game(pool, settings,
                                          past=party_history.recent(state.metadata.playlist, Session.HISTORY)),
    session=Session, coming_up=_coming_up, banner=BANNER,
    lobby_settings=("rounds", "open_years"), end_settings=("rounds",),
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
