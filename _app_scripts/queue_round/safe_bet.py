"""Safe Bet in the queue: its categories, settings and session (the shared parts are in party_session).

The "deck" is the pool of categories, made from the whole metadata (not the playlist): the namer can name any
anime the answer search knows. The playlist keeps which categories were played on it, so the next game there
offers fresh ones first.

The namer's searches go through the session, not the usual answer search: a category's own words can't find
anything by themselves, the year and kind are hidden when they'd give answers away, and results already named
or that can't be checked are marked. The latest search also shows on the TV as it's typed; it rides on the
board's own view, never on the player views (which go to everyone whenever anything changes).
"""

from core.game_state import state
from _app_scripts.file.web_server import web_server
from _app_scripts.queue_round import majority_search, party_history
from _app_scripts.queue_round.party_session import PartyMode, PartySession
from _app_scripts.queue_round.safe_bet_categories import OFFERS, build_pool
from _app_scripts.queue_round.safe_bet_game import TITLE, Game, Settings
from _app_scripts.queue_round.safe_bet_stage import Stage


BANNER = "banners/safe_bet_round.webp"      # drawn by tools/build_safe_bet_banner.py
TARGET_BADGE = "\U0001F3AF"     # scoreboard badge for the namer


def _coming_up():
    settings = MODE.settings

    def points(value):
        return f"{value} PT" if value == 1 else f"{value} PTS"

    return ("Each round, one player picks a category and names as many anime as they can that fit it.\n"
            "Everyone else bets how many they'll name. Bets stay secret until the end, and can change until "
            "betting ends.\n\n"
            f"{'Closest bet without going over' if settings.not_over else 'Closest bet'}: "
            f"{points(settings.closest)} (+{settings.exact} if exact)"
            f"\nNamer: {points(settings.beat)} per 25% of bets beaten, rounded up. "
            f"Beat all bets: +{points(settings.perfect)} extra (max {points(4 * settings.beat + settings.perfect)})")


def _build_deck(_source):
    """Every category enough well-known anime fit (on the deck worker)."""
    majority_search.CATALOG.warm()          # the answer search's index, ready before anyone types
    return build_pool()


def _make_game(pool, settings):
    pool.past = party_history.recent(state.metadata.playlist, Session.HISTORY)
    return Game(pool, settings, majority_search.CATALOG)


class Session(PartySession):
    STAGE = Stage
    LOG_PREFIX = "safe_bet"
    LOG_PHASES = ("result", "recap", "finished")
    HISTORY = "safe_bet"        # the categories played: the next game on this playlist offers fresh ones first
    BADGE = ("safe_bet", TARGET_BADGE)

    def __init__(self, mode, game, next_index):
        super().__init__(mode, game, next_index)
        self.typing = None      # (turn, answers then, query, titles): the namer's latest search
        web_server.set_party_search(self._search)

    def _before_actions(self, connections, now):
        self.game.show_typing(self.typing)

    def _search(self, key, query):
        """The namer's search (on the web server's thread): only theirs, and only while they're naming (or
        counting down to it)."""
        game = self.game
        category = game.category
        if key is None or key != game.namer or game.phase not in ("ready", "run") or category is None:
            return []
        turn, count = game.turn, len(game.answers)
        catalog = majority_search.CATALOG
        found = catalog.search_specific(query) if category.specific_search else catalog.search(query, ignore=category.words)
        named = game.named_franchises()
        results = []
        for anime in found:
            result = majority_search.result_view(anime)
            if category.hide:
                result.update(year=0, kind="")
            result["named"] = anime.franchise in named
            result["unknown"] = not game.pool.checkable(category, anime)
            results.append(result)
        self.typing = (turn, count, query, [anime.title for anime in found])
        return results

    def _preload_cards(self):
        game = self.game
        anime = list(game.answers) + ([game.mistake] if game.mistake else []) + list(game.examples)
        return [{"cover": each.cover} for each in anime]

    def _clip_card(self, view):
        game = self.game
        if view["phase"] not in ("run", "success", "result", "recap"):
            return None
        cards = [anime.id for anime in reversed(game.answers)]
        if game.mistake:
            cards.insert(0, game.mistake.id)
        if view["phase"] in ("result", "recap"):
            cards.extend(anime.id for anime in game.examples)
        return self._first_theme(cards)


POINTS = "Points:"
MODE = PartyMode(
    key="safe_bet", title=TITLE, settings=Settings, version=1, old_defaults={},
    labels={"pick": "Choose a category (seconds)",
            "reroll": "Re-roll: the namer can swap all three categories for new ones, once a round",
            "bet": "Bet (seconds)",
            "answer": "Each answer (seconds): every right one starts the clock again",
            "result": "Show the bets and the count (seconds)",
            "rounds": "Rounds per game: one namer each (0 for no limit)",
            "target": "Target score (0 for none)",
            "tiebreak": "Tie for the lead: play on until someone's ahead",
            "closest": f"{POINTS} the closest bet, over or under (ties all score)",
            "not_over": "Closest without going over: a bet over the count scores nothing",
            "exact": f"{POINTS} more when that bet is exact",
            "beat": f"{POINTS} the namer, per 25% of submitted bets beaten (rounded up)",
            "perfect": f"{POINTS} extra for beating every submitted bet"},
    limits={"pick": (5, 120), "reroll": (0, 1), "bet": (5, 120), "answer": (5, 60), "result": (3, 60),
            "rounds": (0, 999), "not_over": (0, 1),
            "target": (0, 999), "tiebreak": (0, 1), "closest": (0, 10), "exact": (0, 10), "beat": (0, 10),
            "perfect": (0, 10)},
    build_deck=_build_deck, minimum=lambda _settings: OFFERS, requirement="categories",
    count_noun="categories", make_game=_make_game, session=Session, coming_up=_coming_up, banner=BANNER,
    lobby_settings=("rounds", "target", "tiebreak", "answer"),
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
