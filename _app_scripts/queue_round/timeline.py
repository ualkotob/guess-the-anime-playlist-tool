"""Timeline in the queue: its deck, settings and session (the shared parts are in party_session)."""

from uuid import uuid4

from core.game_state import state
from _app_scripts.queue_round import party_history, party_session
from _app_scripts.queue_round.party_session import PartyMode, PartySession
from _app_scripts.queue_round.timeline_game import CARDS_PER_RECAP, RECAP_SECONDS, TITLE, Card, Game, Settings, tokens_seconds
from _app_scripts.queue_round.timeline_stage import Stage


BANNER = "banners/timeline_round.webp"      # drawn by tools/build_timeline_banner.py
def _coming_up():
    settings = MODE.settings

    def points(value):
        return f"{value} PT" if value == 1 else f"{value} PTS"

    scoring = f"Correct: {points(settings.correct)}" + (f" · One off: {points(settings.close)}" if settings.close else "")
    return ("One anime at a time: place it on the timeline by the year it aired.\n"
            "Pick the gap where it fits while its theme plays.\n"
            "Every card joins the timeline, so the gaps get narrower.\n\n" + scoring)


def _deck_args():
    return (party_session.difficulty_ranges(),)


def _build_deck(playlist, ranges):
    """Every anime in the playlist with a cover and an air date, sequels too, each in its popularity group;
    the game deals from the groups in turn, so well-known and obscure ones stay evenly mixed."""
    return [Card(uuid4().hex, title, data["cover"], party_session.year_of(data), str(data.get("season") or ""),
                 themes, entry, party_session.tier_of(data, ranges), str(data.get("mal") or title))
            for data, title, entry, themes in party_session.collect_anime(playlist, one_per_series=False)
            if party_session.year_of(data)]


class Session(PartySession):
    STAGE = Stage
    LOG_PREFIX = "timeline"
    HISTORY = "timeline"        # the anime dealt: the next game on this playlist deals fresh ones first
    LOG_PHASES = ("reveal", "finished")

    def _info_card(self, view):
        # Only once it's answered: the popup shows the season, which would give it away.
        return view.get("playing") if view.get("reveal_stage") == "answer" else None

    def _preload_cards(self):
        game = self.game
        # The next card is drawn early, so its cover is ready by the time it's dealt.
        return [game.card_view(card) for card in (game.current, game.upcoming) if card]

    def _clip_span(self, view):
        # The song starts during placement and continues through the answer and any standings recap.
        phase = view["phase"]
        placing = phase == "place"
        remaining = view["remaining"] or 0
        if placing:
            remaining += tokens_seconds(view["active_players"])
        if placing or view.get("reveal_stage") == "tokens":
            remaining += self.game.settings.reveal
        if phase in ("place", "reveal") and view["round"] % CARDS_PER_RECAP == 0 and not view["last_turn"]:
            remaining += RECAP_SECONDS
        return max(party_session.CLIP_SPAN, remaining)


MODE = PartyMode(
    key="timeline", title=TITLE, settings=Settings,
    version=2, old_defaults={"cards": {1: 10}},     # 2: cards per game went from 10 to no limit
    labels={"pick": "Place each card (seconds)", "reveal": "Show each answer (seconds)",
            "start_cards": "Cards on the timeline at the start",
            "cards": "Cards per game (0 for no limit)", "target": "Target score (0 for none)", "tiebreak": "Tie for the lead: play on until someone's ahead",
            "correct": "Points for correct", "close": "Points for one off"},
    limits={"pick": (5, 300), "reveal": (2, 60), "start_cards": (1, 10), "cards": (0, 999), "target": (0, 999), "correct": (0, 10),
            "close": (0, 10), "tiebreak": (0, 1)},
    build_deck=_build_deck, deck_args=_deck_args, lobby_settings=("start_cards", "cards", "target", "tiebreak"),
    end_settings=("cards", "target", "tiebreak"),
    next_game=("start_cards",),     # dealt when the game starts
    minimum=lambda settings: settings.start_cards + (settings.cards or 9),
    requirement="anime with cover art and an air date",
    make_game=lambda cards, settings: Game(
        cards, settings, recent=party_history.recent(state.metadata.playlist, Session.HISTORY)),
    session=Session, coming_up=_coming_up, banner=BANNER,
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
