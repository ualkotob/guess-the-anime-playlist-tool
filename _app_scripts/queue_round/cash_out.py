"""Cash Out in the queue: its deck, settings and session (the shared parts are in party_session).

The deck is the whole collection (cash_out_deck): every anime with cover art, a title and a theme. MAL's Hentai and
Erotica stay out unless the playlist has them. The game keeps the categories and anime it dealt in the playlist's
history, so the next game on it starts with fresh ones.

Each cover's theme starts as it turns up, while everyone decides, and plays on through its verdict, when the info
popup shows the anime. The last cover's theme carries on under the round's end and its scores.
"""

from core.game_state import state
from _app_scripts.queue_round import cash_out_deck, party_history, party_session
from _app_scripts.queue_round.cash_out_game import END_SECONDS, TITLE, Game, Settings
from _app_scripts.queue_round.cash_out_stage import Stage
from _app_scripts.queue_round.party_game import RECAP_SECONDS
from _app_scripts.queue_round.party_session import CLIP_SPAN, PartyMode, PartySession, clip_sources


BANNER = "banners/cash_out_round.webp"      # drawn by tools/build_cash_out_banner.py


def _points(value):
    return f"{value} PT" if value == 1 else f"{value} PTS"


def _coming_up():
    settings = MODE.settings
    return ("Each round has a category, like “Aired in 2016”. Anime turn up one at a time, each with\n"
            f"coins: most fit the category, {settings.misfits} don't. Stay to share each one's coins, or cash out to keep\n"
            "yours. The strike that reaches the limit busts everyone still in.\n\n"
            f"Most coins in a round: {_points(settings.first)} · second: {_points(settings.second)} · "
            f"third: {_points(settings.third)}, and from 7 players every other place in the top half")


def _build_deck(source, ranges):
    """The collection's anime that can be dealt, and the categories with enough of them (on the deck worker). The
    playlist's own anime are allowed even if they'd otherwise be left out."""
    from _app_scripts.queue_round.majority_search import theme_entries

    allowed = set()
    for data, _title, _entry, _themes in party_session.collect_anime(source, one_per_series=False):
        mal = str(data.get("mal") or data.get("mal_id") or "").strip()
        if mal:
            allowed.add(f"mal:{mal}")
    cards = cash_out_deck.collection(state.metadata.anime_metadata, allowed, ranges, theme_entries)
    return cash_out_deck.Pool(cards)


class Session(PartySession):
    STAGE = Stage
    LOG_PREFIX = "cash_out"
    LOG_PHASES = ("end",)
    HISTORY = "cash_out"        # the categories and anime dealt: the next game on this playlist starts fresh

    def _info_card(self, view):
        current = view.get("current") or {}
        return current.get("id") if current.get("verdict") is not None else None

    def _clip_span(self, view):
        # From the cover turning up: the rest of the choosing, its verdict, and (if it's the last) the round's end.
        settings = self.game.settings
        return max(CLIP_SPAN, (view["remaining"] or 0) + settings.verdict + END_SECONDS + RECAP_SECONDS)

    def _upcoming(self):
        game = self.game
        start = game.index + 1
        return [card_id for card_id, _coins, _fits in game.covers[start:start + 2]]

    def _audio(self, now, view):
        if view["phase"] in ("intro", "decide", "verdict"):
            # Find the next cover's theme while this one is up, so it starts as soon as the cover does.
            upcoming = self._upcoming()[:1]
            for card_id in upcoming:
                card = self.game.cards[card_id]
                if card_id not in self.clips and card.tracks:
                    self.clips[card_id] = self.clip_worker.submit(clip_sources, card.tracks)
        super()._audio(now, view)

    def _preload_cards(self):
        game = self.game
        cards = [game.card_view(card_id) for card_id in self._upcoming()]
        if 0 <= game.index < len(game.covers):
            cards.insert(0, game.card_view(game.covers[game.index][0]))
        return cards


POINTS = "Points:"
MODE = PartyMode(
    key="cash_out", title=TITLE, settings=Settings, version=1, old_defaults={}, retired=True,
    labels={"decide": "Seconds to stay or cash out on each anime",
            "verdict": "Show each verdict, with the anime's info (seconds)",
            "fits": "Anime in each round's deck that fit the category",
            "misfits": "Anime in each round's deck that don't fit",
            "strikes": "The anime that doesn't fit that busts everyone still in (3: the third)",
            "rounds": "Rounds per game: one deck each (0 for no limit)",
            "target": "Target score (0 for none)",
            "tiebreak": "Tie for the lead: play on until someone's ahead",
            "first": f"{POINTS} the most coins in a round",
            "second": f"{POINTS} the second most",
            "third": f"{POINTS} the third most, and every other place in the top half (from 7 players)"},
    limits={"decide": (5, 120), "verdict": (2, 30), "fits": (5, 40), "misfits": (1, 20), "strikes": (1, 10),
            "rounds": (0, 999), "target": (0, 999), "tiebreak": (0, 1),
            "first": (0, 10), "second": (0, 10), "third": (0, 10)},
    build_deck=_build_deck, deck_args=lambda: (party_session.difficulty_ranges(),),
    minimum=lambda settings: 1, requirement="categories with enough anime (cover art and a theme) in the collection",
    count=lambda pool: len(pool) if pool.categories else 0,
    count_noun="anime",
    make_game=lambda pool, settings: Game(pool, settings,
                                          past=party_history.recent(state.metadata.playlist, Session.HISTORY)),
    session=Session, coming_up=_coming_up, banner=BANNER,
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
