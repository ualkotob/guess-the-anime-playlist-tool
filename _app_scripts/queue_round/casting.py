"""Casting in the queue: its deck, settings and session (the shared parts are in party_session).

The deck is the playlist's anime, one per franchise, each in its popularity group, with the main and supporting
characters its AniList entry pictures, best known first: main ones, then supporting ones by AniList favourites
(metadata fetched before favourites were stored keeps AniList's order, main ones first). A show needs a picture of at
least as many characters as there are players. The game keeps the shows it offered in the playlist's history, so the
next game on it starts with fresh ones.

The usual background music plays during the vote. The chosen show's theme starts as it's picked, from the beginning,
and plays on through the casting, the reveal and the round scores. The credits cue an ending theme from the last
show when it has one; when a theme runs out another of the show's themes takes over (party_session).
"""

from core.game_state import state
from _app_scripts.queue_round import party_history, party_session
from _app_scripts.queue_round.casting_game import (
    MIN_PLAYERS, OFFERS, TITLE, Character, Game, Settings, Show,
)
from _app_scripts.queue_round.casting_stage import Stage


BANNER = "banners/casting_round.webp"      # drawn by tools/build_casting_banner.py
ROLES = ("MAIN", "SUPPORTING")


def _points(value):
    return f"{value} PT" if value == 1 else f"{value} PTS"


def _coming_up():
    settings = MODE.settings
    return ("Vote on an anime, then secretly cast everyone as its characters, yourself included. Each role goes to "
            "whoever most people cast in it.\n\n"
            f"Each role you cast like the group: {_points(settings.agree)} · landing the role you cast yourself in: "
            f"{_points(settings.yourself)}")


def _picture(url):
    """A character's own picture: AniList's placeholder doesn't count."""
    return (isinstance(url, str) and url.startswith("https://")
            and not url.rsplit("/", 1)[-1].startswith("default."))


def _favourites(value):
    return value if isinstance(value, int) and value >= 0 else None


def characters_of(details):
    """A show's pictured main and supporting characters, best known first."""
    cast, seen = [], set()
    for character in details.get("characters") or []:
        if not isinstance(character, dict) or character.get("role") not in ROLES:
            continue
        name = " ".join(str(character.get("name") or "").split())
        if not name or name.casefold() in seen or not _picture(character.get("image")):
            continue
        seen.add(name.casefold())
        cast.append(Character(name, character["image"], character.get("role") == "MAIN",
                              _favourites(character.get("favourites"))))
    # Main ones first, then by favourites; without favourites, AniList's own order stands.
    return tuple(sorted(cast, key=lambda person: (not person.main, -(person.favourites or 0))))


def ending_tracks(show):
    """The show's ending themes, using its catalog if the playlist has none."""
    from _app_scripts.file.metadata.metadata_fetch import _filename_theme_slug
    from _app_scripts.playlists.entry_paths import get_clean_filename, parse_theme_reference
    from _app_scripts.queue_round.majority_search import theme_entries

    def is_ending(entry):
        reference = parse_theme_reference(entry)
        slug = reference["slug"] if reference else _filename_theme_slug(get_clean_filename(entry))
        return bool(slug and slug.upper().startswith("ED"))

    tracks = tuple(entry for entry in show.tracks if is_ending(entry))
    if not tracks and show.group.startswith("mal:"):
        tracks = tuple(entry for entry in theme_entries(show.group.removeprefix("mal:")) if is_ending(entry))
    return tracks


def _build_deck(source, ranges):
    """The playlist's anime with enough pictured characters, one per franchise, each in its popularity group (on
    the deck worker)."""
    anilist = state.metadata.anilist_metadata
    cards = []
    for data, title, entry, themes in party_session.collect_anime(source, one_per_series=True):
        anilist_id = data.get("anilist")
        details = anilist.get(str(anilist_id)) if anilist_id else None
        if not isinstance(details, dict):
            continue
        cast = characters_of(details)
        if len(cast) < MIN_PLAYERS:
            continue
        mal = str(data.get("mal") or data.get("mal_id") or "").strip()
        group = f"mal:{mal}" if mal else f"title:{title.casefold()}"
        cards.append(Show(f"anime:{group}", title, data["cover"], group, cast, tuple(themes), entry,
                          party_session.tier_of(data, ranges)))
    return cards


class Session(party_session.PartySession):
    STAGE = Stage
    LOG_PREFIX = "casting"
    LOG_PHASES = ("photo", "recap", "finished")
    HISTORY = "casting"     # the shows offered: the next game on this playlist starts with fresh ones
    credits_tracks = None

    def _clip_cue(self, card):
        if self.game.phase == "credits" and card:
            if self.credits_tracks is None:
                self.credits_tracks = ending_tracks(self.game.cards[card])
            if self.credits_tracks:
                return self.game.turn, card, "credits"
        return super()._clip_cue(card)

    def _prepare_clip(self, card):
        if self.game.phase == "credits" and card and self.credits_tracks:
            self.clips[card] = self.clip_worker.submit(party_session.clip_sources, self.credits_tracks)
        else:
            super()._prepare_clip(card)

    def _info_card(self, view):
        return view.get("playing") if view["phase"] in ("photo", "credits") else None

    def _clip_span(self, view):
        # The theme plays from the start: the casting alone usually outlasts it (another takes over then).
        return 24 * 60 * 60

    def _preload_cards(self):
        view = self.game.view(0)
        cards = [*view["offers"], *view["roles"]]
        for offer in view["offers"]:
            cards.extend(offer["cast"])
        return cards


POINTS = "Points:"
MODE = party_session.PartyMode(
    key="casting", title=TITLE, settings=Settings, version=1, old_defaults={},
    labels={"vote": "Vote on the show (seconds)",
            "cast": "Cast the show (seconds, plus the time for each role below)",
            "per_role": "Extra casting time for each role (seconds)",
            "photo": "Show the whole cast once every role is revealed (seconds)",
            "wildcard": "Make the last role a lesser-known character",
            "rounds": "Shows per game (0 for no limit)",
            "target": "Target score (0 for none)",
            "tiebreak": "Tie for the lead: play on until someone's ahead",
            "agree": f"{POINTS} each role where you picked the player who got it",
            "yourself": f"{POINTS} landing the role you cast yourself in"},
    limits={"vote": (10, 300), "cast": (10, 600), "per_role": (0, 60), "photo": (3, 60), "wildcard": (0, 1),
            "rounds": (0, 999), "target": (0, 999), "tiebreak": (0, 1), "agree": (0, 10), "yourself": (0, 10)},
    build_deck=_build_deck, deck_args=lambda: (party_session.difficulty_ranges(),),
    minimum=lambda _settings: sum(OFFERS),
    requirement=f"anime with at least {MIN_PLAYERS} pictured AniList characters (one per franchise)",
    count=len, count_noun="anime",
    make_game=lambda cards, settings: Game(cards, settings,
                                           past=party_history.recent(state.metadata.playlist, Session.HISTORY)),
    session=Session, coming_up=_coming_up, banner=BANNER,
    lobby_settings=("rounds", "target", "tiebreak", "wildcard"),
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
