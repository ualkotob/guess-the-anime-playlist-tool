"""Overlap in the queue: its deck, settings and session (the shared parts are in party_session).

The deck is the playlist's anime, one per franchise, each with its title as shown, the year it started airing and its
strong tags (genres, MAL demographics and AniList tags ranked 60+ that aren't spoilers, as Bingo reads them). The game
measures its rule lists on them (overlap_rules) and deals each set's deck from them (overlap_deck). It keeps the anime
it showed in the playlist's history, so the next game on it prefers fresh ones.

Each anime's theme starts as it comes up and plays through its placing, its reveal and any solves; the set's last
carries on under the rules and the standings. The info popup waits for the reveal, since its details would give away
the year.
"""

from core.game_state import state
from _app_scripts.file.web_server import web_server
from _app_scripts.queue_round import party_history, party_session
from _app_scripts.queue_round.bingo_board import facts_of
from _app_scripts.queue_round.not_this_year_deck import clean_title
from _app_scripts.queue_round.overlap_deck import Card
from _app_scripts.queue_round.overlap_game import TITLE, Game, Settings
from _app_scripts.queue_round.overlap_rules import LEVELS
from _app_scripts.queue_round.overlap_stage import ANSWER_AT, Stage
from _app_scripts.queue_round.party_session import CLIP_SPAN, PartyMode, PartySession, clip_sources, log_entry


BANNER = "banners/overlap_round.webp"   # drawn by tools/build_overlap_banner.py
MINIMUM = 80                # anime a game needs: a deck of 60, and every area of the board on the playlist
TAG_KINDS = ("tag", "genre", "demographic")


def _points(value):
    return f"{value} PT" if value == 1 else f"{value} PTS"


def _coming_up():
    settings = MODE.settings
    rings = "three rings" if settings.rings == 3 else "two rings"
    return (f"Things in Rings, with anime: {rings} each hide a rule, about the title, the year or the tags.\n"
            "Each anime that comes up goes inside every ring whose rule it fits. Tap where you think it goes.\n"
            "Once you think you know every rule, lock in your solve: one try each set.\n\n"
            f"{_points(settings.correct)} for the right area. A solve with every rule right: "
            f"{_points(settings.solve)} for each ring, and the set ends.")


def _build_deck(source, ranges):
    """The playlist's anime, one per franchise, each with what the rules read (on the deck worker)."""
    anilist = state.metadata.anilist_metadata
    cards, seen = [], set()
    for data, title, entry, themes in party_session.collect_anime(source, one_per_series=True):
        title = clean_title(title)
        year = party_session.year_of(data)
        if not title or not year:
            continue
        mal = str(data.get("mal") or data.get("mal_id") or "").strip()
        card_id = f"m{mal}" if mal else f"t{len(cards)}"
        if card_id in seen:
            continue
        seen.add(card_id)
        anilist_id = data.get("anilist")
        facts = facts_of(data, anilist.get(str(anilist_id)) if anilist_id else None, year)
        tags = frozenset(value for kind, value in facts.clear if kind in TAG_KINDS)
        cards.append(Card(card_id, title, data["cover"], year, tags, party_session.tier_of(data, ranges),
                          tuple(themes), entry, f"mal:{mal}" if mal else f"title:{title.casefold()}",
                          str(data.get("season") or "")))
    return cards


class Session(PartySession):
    STAGE = Stage
    LOG_PREFIX = "overlap"
    LOG_PHASES = ("reveal",)
    HISTORY = "overlap"         # the anime shown: the next game on this playlist prefers fresh ones
    logged_set = 0

    def __init__(self, mode, game, next_index):
        super().__init__(mode, game, next_index)
        web_server.set_party_card_info(game.card_info)      # a player page missing some of the board asks for it

    def _info_card(self, view):
        # Only once it's on the board: the popup's season would give the year away.
        if view["phase"] == "reveal" and view.get("reveal_stage") == "answer" and view.get("scene_elapsed", 0) >= ANSWER_AT:
            return (view.get("card") or {}).get("id")
        return None

    def _clip_span(self, view):
        # The place time, the picks and the answer, any solves; the set's last plays on under the rules and scores.
        settings = self.game.settings
        return max(CLIP_SPAN, settings.place + settings.reveal + 12)

    def _audio(self, now, view):
        upcoming = (view.get("upcoming") or {}).get("id")
        if upcoming and upcoming not in self.clips and self.game.cards[upcoming].tracks:
            # Find the next anime's theme while this one is up, so it starts as soon as it comes up.
            self.clips[upcoming] = self.clip_worker.submit(clip_sources, self.game.cards[upcoming].tracks)
        super()._audio(now, view)

    def _preload_cards(self):
        view = self.game.view(0)
        return [card for card in (view["card"], view.get("upcoming")) if card] + view["board"]

    def _log_session(self):
        game = self.game
        if game.phase == "rules" and game.set_index > self.logged_set:
            self.logged_set = game.set_index
            log_entry({"type": "overlap_set", **game.set_record()})
        super()._log_session()


LEVEL_CHOICES = ("Random (balanced)", *LEVELS)     # the random rings are drawn together to average Medium
POINTS = "Points:"
MODE = PartyMode(
    key="overlap", title=TITLE, settings=Settings, version=2,
    old_defaults={"title_level": {1: 1}, "year_level": {1: 2}, "tag_level": {1: 2}},     # 2: every ring Random by default
    labels={"sets": "Sets per game (0 for no limit)",
            "place": "Seconds to place each anime",
            "reveal": "Show each answer: its area, year and tags (seconds)",
            "correct": f"{POINTS} the right area",
            "solve": f"{POINTS} each ring of a right solve",
            "rings": "Rings on the board (2 takes two of the three types at random)",
            "title_level": "Title ring difficulty",
            "year_level": "Year ring difficulty",
            "tag_level": "Tag ring difficulty",
            "share": "Share of each set's anime in each ring (%; 0 deals them at random)"},
    limits={"sets": (0, 99), "place": (15, 180), "reveal": (3, 20), "correct": (0, 10),
            "solve": (0, 10), "rings": (2, 3), "title_level": (0, 3), "year_level": (0, 3), "tag_level": (0, 3),
            "share": (0, 50)},
    choices={"title_level": LEVEL_CHOICES, "year_level": LEVEL_CHOICES, "tag_level": LEVEL_CHOICES},
    build_deck=_build_deck, deck_args=lambda: (party_session.difficulty_ranges(),),
    minimum=lambda settings: MINIMUM,
    requirement="anime with cover art and an air date",
    count_noun="anime",
    make_game=lambda cards, settings: Game(cards, settings,
                                           past=party_history.recent(state.metadata.playlist, Session.HISTORY)),
    session=Session, coming_up=_coming_up, banner=BANNER,
    lobby_settings=("sets", "place", "rings", "title_level", "year_level", "tag_level"), end_settings=("sets",),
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
