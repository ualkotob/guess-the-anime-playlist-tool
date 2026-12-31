"""Fake Title in the queue: its pool of anime, settings and session (the shared parts are in party_session).

The pool is every anime Fake Title can use (fake_title_pool), whose cover someone has checked for a title and
censored (cover_censors). The session paints the censor boxes on each cover itself, whether or not censors are on
for the rest of the program, and hands the result to the TV board and, under a random name, to the phones.
"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from io import BytesIO
import time

from core.app_logging import log_exception
from core.game_state import state
from _app_scripts.file.web_server import web_server
from _app_scripts.queue_round import fake_title_pool, majority_search, party_history, party_session
from _app_scripts.queue_round.fake_title_game import DECK_MINIMUM, TITLE, Card, Game, Settings
from _app_scripts.queue_round.fake_title_stage import Stage
from _app_scripts.queue_round.party_session import PartyMode, PartySession


BANNER = "banners/fake_title_round.webp"       # drawn by tools/build_fake_title_banner.py
DECOY_MINIMUM = 20      # house titles come from anime that aren't dealt; fewer than this, and dealt ones join them
COVER_RETRY = 4.0       # seconds before a cover that failed to load is tried again


@dataclass
class Deck:
    cards: list         # [Card]: anime with a checked cover
    decoys: list        # other obscure anime's English titles, for when there are too few fakes


def _coming_up():
    settings = MODE.settings

    def points(value):
        return f"{value} PT" if value == 1 else f"{value} PTS"

    return ("Each round shows the cover of an anime you probably haven't seen, with its title hidden.\n"
            "Everyone makes up a title for it, then picks the real one.\n\n"
            f"Real title: {points(settings.found)} · Each player your title fools: {points(settings.fooled)}")


def _build_deck(source, settings):
    """The anime a game can deal (on the deck worker): the pool, limited to the ones with a checked cover."""
    from _app_scripts.toggles import cover_censors

    metadata = {str(key): data for key, data in list(state.metadata.anime_metadata.items()) if isinstance(data, dict)}
    everywhere = fake_title_pool.pool(metadata, settings.recent_years, settings.max_members)
    chosen = everywhere
    if settings.playlist_only:
        source = {**source, "difficulty": None}     # the pool wants little-known series, whatever the difficulty mode
        only = {str(data.get("mal") or data.get("mal_id") or "")
                for data, _title, _entry, _themes in party_session.collect_anime(source, one_per_series=False)}
        only.discard("")
        chosen = fake_title_pool.pool(metadata, settings.recent_years, settings.max_members, only=only)
    cards = []
    for mal in chosen:
        data = metadata[mal]
        if cover_censors.is_checked(mal, data["cover"]):
            tracks = majority_search.theme_entries(mal)
            cards.append(Card(mal, fake_title_pool.english_title(data), data["cover"], tracks,
                              tracks[0] if tracks else None))
    dealt = {card.id for card in cards}
    decoys = [fake_title_pool.english_title(metadata[mal]) for mal in everywhere if mal not in dealt]
    if len(decoys) < DECOY_MINIMUM:
        decoys += [card.title for card in cards]
    return Deck(cards, decoys)


def anime_info(mal_id):
    """An anime's details for the info popup when it has no theme: what a theme of it would show, minus the
    theme (its MAL entry with the anime's, AniDB's and the AI-written metadata, like metadata_fetch.get_metadata)."""
    mal_id = str(mal_id)
    file_data = state.metadata.file_metadata.get(mal_id) or {"mal": mal_id}
    anidb = str(file_data.get("anidb") or "").strip()
    anidb_data = (state.metadata.anidb_metadata.get(anidb) or {}) if anidb.isdigit() and int(anidb) > 0 else {}
    return (file_data | (state.metadata.anime_metadata.get(mal_id) or {}) | anidb_data
            | (state.metadata.ai_metadata.get(mal_id) or {}))


def censor_cover(mal_id, url):
    """(the cover with its censor boxes painted on, as RGBA, and as JPEG bytes for the phones), or None if it
    couldn't be fetched. On a worker thread."""
    from _app_scripts.queue_round.party_stage import _fetch_cover
    from _app_scripts.toggles import cover_censors

    art = _fetch_cover(url)
    if art is None:
        return None
    image = cover_censors.draw_boxes(art.image, (cover_censors.entry(mal_id, url) or {}).get("boxes"))
    data = BytesIO()
    image.convert("RGB").save(data, "JPEG", quality=90)
    return image, data.getvalue()


class Session(PartySession):
    STAGE = Stage
    LOG_PREFIX = "fake_title"
    LOG_PHASES = ("result", "recap", "finished")
    HISTORY = "fake_title"      # the covers shown: the next game on this playlist leans on fresh ones

    def __init__(self, mode, game, next_index):
        super().__init__(mode, game, next_index)
        self.censor_worker = ThreadPoolExecutor(max_workers=2, thread_name_prefix="fake-title-covers")
        self.censored = {}      # card -> (job, when it was started)
        self.ready = set()      # cards whose censored cover the board and the phones have
        self._prepare(time.monotonic())

    @staticmethod
    def prepare_rules_pictures(stage, game):
        """The sample's censored cover, which the board never fetches itself (a session censors it in a lobby)."""
        card_id = game.sample_card
        if card_id is None:
            return
        card = game.cards[card_id]
        made = censor_cover(card.id, card.cover)
        if made is not None:
            stage.provide(game.cover_key(card_id), made[0])

    def _prepare(self, now):
        """Censor the covers coming up, and hand over the ones that are done."""
        game = self.game
        for card_id in game.coming():
            job = self.censored.get(card_id)
            failed = job is not None and job[0].done() and job[0].result() is None
            if job is None or (failed and now - job[1] > COVER_RETRY):
                card = game.cards[card_id]
                self.censored[card_id] = (self.censor_worker.submit(censor_cover, card.id, card.cover), now)
        for card_id, (job, _started) in self.censored.items():
            if card_id in self.ready or not job.done() or job.result() is None:
                continue
            image, data = job.result()
            self.stage.provide(game.cover_key(card_id), image)
            web_server.set_party_image(game.token(card_id), data)
            self.ready.add(card_id)
            if card_id == game.card:
                game._touch()       # the phones get its picture now

    def _after_tick(self, now):
        super()._after_tick(now)
        try:
            self._prepare(now)
        except Exception:
            log_exception("Fake Title: preparing a censored cover failed")

    def _player_view(self, now, key, host=False):
        view = super()._player_view(now, key, host)
        card = view.get("card")
        if card and card["cover"].startswith("memory:"):        # the phones load it from the web server
            ready = self.game.card in self.ready
            view["card"] = {**card, "cover": f"/party_image/{card['id']}" if ready else ""}
        return view

    def _info_card(self, view):
        return view.get("playing") if view["phase"] == "result" else None     # the real anime, once it's out

    def _audio(self, now, view):
        if view["phase"] == "reveal":
            # Only the host's player needs the anime ID. Leave enough of the song for the result and recap.
            view = {**view, "playing": self.game.card, "remaining": self.game.remaining(now) + self.game.settings.result}
        super()._audio(now, view)

    def _info_data(self, card_id, entry):
        # An anime with no theme to play still gets its details.
        return super()._info_data(card_id, entry) if entry else anime_info(card_id)

    def _preload_cards(self):
        game = self.game
        return [{"cover": game.cards[game.card].cover}] if game.card else []     # ready for the result

    def close(self):
        super().close()
        self.censor_worker.shutdown(wait=False, cancel_futures=True)


POINTS = "Points:"
POOL = "Anime:"
MODE = PartyMode(
    key="fake_title", title=TITLE, settings=Settings, version=3,
    old_defaults={"vote": {1: 30, 2: 45}},      # by the version they were saved with: 2 took it to 45, 3 to 60
    labels={"write": "Write a title (seconds)", "vote": "Pick the real title (seconds)",
            "result": "Show the real title, with its theme (seconds)",
            "rounds": "Rounds per game (0 for no limit)", "target": "Target score (0 for none)",
            "tiebreak": "Tie for the lead: play on until someone's ahead",
            "found": f"{POINTS} picking the real title",
            "fooled": f"{POINTS} each player your title fools",
            "recent_years": f"{POOL} leave out series with anything from the last this many years",
            "max_members": f"{POOL} leave out series with an anime this popular (MAL members)",
            "playlist_only": f"{POOL} only series in the playlist (or its filter)"},
    limits={"write": (15, 300), "vote": (10, 300), "result": (2, 60), "rounds": (0, 999), "target": (0, 999),
            "tiebreak": (0, 1), "found": (0, 10), "fooled": (0, 10), "recent_years": (0, 50),
            "max_members": (1000, 1_000_000), "playlist_only": (0, 1)},
    build_deck=_build_deck, deck_args=lambda: (MODE.settings,), next_game=("recent_years", "max_members", "playlist_only"),
    minimum=lambda _settings: DECK_MINIMUM, requirement="anime with a censored cover", count=lambda deck: len(deck.cards),
    count_noun="covers",
    make_game=lambda deck, settings: Game(deck.cards, deck.decoys, settings,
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
