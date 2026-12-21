"""Bidding War in the queue: its deck, settings and session (the shared parts are in party_session).

The deck is the playlist's anime, one per franchise, each in its popularity group, with the goals its AniList entry
carries (bidding_war_goals); anime without AniList data can't be judged, so they're left out. The game keeps the
anime it auctioned in the playlist's history, so the next game on it starts with fresh ones.

Each lot's theme plays while it's up for bid and through its sale, when the info popup shows the anime.
"""

from core.game_state import state
from _app_scripts.queue_round import party_history, party_session
from _app_scripts.queue_round.bidding_war_game import TITLE, Card, Game, Settings
from _app_scripts.queue_round.bidding_war_goals import goals_of
from _app_scripts.queue_round.bidding_war_stage import Stage
from _app_scripts.queue_round.party_game import end_text
from _app_scripts.queue_round.party_session import CLIP_SPAN, PartyMode, PartySession, clip_sources, log_entry
from _app_scripts.queue_round.plot_points import _franchises


BANNER = "banners/bidding_war_round.webp"      # drawn by tools/build_bidding_war_banner.py


def _points(value):
    return f"{value} PT" if value == 1 else f"{value} PTS"


def _coming_up():
    settings = MODE.settings
    return ("Anime from the playlist go up for auction, one at a time. Everyone has two secret goals, AniList\n"
            f"tags or genres, and {settings.credits} credits per auction. Buy the anime that carry your goals.\n\n"
            f"Each goal: {_goal_points(settings)} · both on one anime: {_points(settings.easy + settings.hard)}"
            + (f"\nMost credits left: +{_points(settings.savings)} (ties all score)" if settings.savings else "")
            + "\n\n" + end_text(settings.rounds, 0, "auction").replace("**", ""))


def _goal_points(settings):
    """The two goals' points without saying which goal is the easy one: that stays behind the scenes."""
    low, high = sorted((settings.easy, settings.hard))
    return _points(low) if low == high else f"{low} or {_points(high)}"


def _build_deck(source, ranges):
    """The playlist's anime with AniList data, one per franchise, each in its popularity group (on the deck
    worker)."""
    anilist = state.metadata.anilist_metadata
    cards = []
    for data, title, entry, themes in party_session.collect_anime(source, one_per_series=True):
        anilist_id = data.get("anilist")
        goals = goals_of(anilist.get(str(anilist_id)) if anilist_id else None)
        if not goals or len(goals) < 2:
            continue
        mal = str(data.get("mal") or data.get("mal_id") or "").strip()
        key = f"mal:{mal}" if mal else f"title:{title.casefold()}"
        cards.append(Card(key, title, data["cover"], _franchises(data, key), goals, tuple(themes), entry,
                          party_session.tier_of(data, ranges)))
    return cards


class Session(PartySession):
    STAGE = Stage
    LOG_PREFIX = "bidding_war"
    LOG_PHASES = ("sold",)
    HISTORY = "bidding_war"     # the anime auctioned: the next game on this playlist starts fresh
    FINAL_SECONDS = 15          # the final standings reveal everyone's goals: time to take them in
    logged_auction = 0
    AUCTION_SETTINGS = ("credits", "lots", "easy", "hard", "savings")

    def _info_card(self, view):
        return view.get("playing") if view["phase"] == "sold" else None

    def _clip_span(self, view):
        # A lot's bidding runs as long as the raises keep coming: leave room for a lively one, then the sale.
        settings = self.game.settings
        return max(CLIP_SPAN, settings.open + 4 * settings.counter + settings.sold)

    def _audio(self, now, view):
        upcoming = (view.get("next") or {}).get("id")
        if upcoming and upcoming not in self.clips and self.game.cards[upcoming].tracks:
            # Find the next lot's theme while this one is up, so it starts as soon as the lot opens.
            self.clips[upcoming] = self.clip_worker.submit(clip_sources, self.game.cards[upcoming].tracks)
        super()._audio(now, view)

    def _preload_cards(self):
        game = self.game
        view = game.view(0)
        cards = [card for card in (view["lot"], view["next"], view["after"]) if card]
        cards += view["unsold"]
        for player in view["everyone"]:
            cards += player["bought"]
        return cards

    def _log_session(self):
        game = self.game
        if game.phase in ("recap", "finished") and game.auction_settled and game.auction_index > self.logged_auction:
            self.logged_auction = game.auction_index
            log_entry({"type": "bidding_war_goals", "auction": game.auction_index, "players": game.goals_record()})
        super()._log_session()

    def _setting_field(self, name):
        field = super()._setting_field(name)
        if name in self.AUCTION_SETTINGS and self.game.phase in (*self.game.ROUND_PHASES, "recap"):
            field["next_auction"] = True
        return field


POINTS = "Points:"
MODE = PartyMode(
    key="bidding_war", title=TITLE, settings=Settings, version=2, old_defaults={"credits": {1: 12}},
    labels={"rounds": "Auctions per game (0 for no limit)",
            "credits": "Credits each player has per auction",
            "lots": "Anime per auction (0: twice the players, at least 12)",
            "open": "Seconds for a lot's first bid",
            "counter": "Seconds after each bid for someone to raise it",
            "sold": "Show each sale, with its theme (seconds)",
            "easy": f"{POINTS} a lot with your easy-to-spot goal",
            "hard": f"{POINTS} a lot with your hard-to-spot goal",
            "savings": f"{POINTS} for the most credits left at the end (ties all score, 0 credits earns nothing)"},
    limits={"rounds": (0, 999), "credits": (3, 30), "lots": (0, 40), "open": (5, 120), "counter": (3, 60), "sold": (2, 20),
            "easy": (0, 10), "hard": (0, 10), "savings": (0, 10)},
    build_deck=_build_deck, deck_args=lambda: (party_session.difficulty_ranges(),),
    minimum=lambda settings: 2 * max(12, settings.lots),
    requirement="anime with cover art and AniList tags (one per franchise)",
    count_noun="anime",
    make_game=lambda cards, settings: Game(cards, settings,
                                           past=party_history.recent(state.metadata.playlist, Session.HISTORY)),
    session=Session, coming_up=_coming_up, banner=BANNER,
    lobby_settings=("rounds", "lots", "credits"),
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
