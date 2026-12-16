"""Higher or Lower in the queue: its deck, settings and session (the shared parts are in party_session)."""

from uuid import uuid4

from core.game_state import state
from _app_scripts.queue_round import party_history, party_session
from _app_scripts.queue_round.higher_lower_game import DECK_MINIMUM, TITLE, Card, Game, Settings
from _app_scripts.queue_round.higher_lower_stage import Stage
from _app_scripts.queue_round.party_session import PartyMode, PartySession


BANNER = "banners/higher_lower_round.webp"     # drawn by tools/build_higher_lower_banner.py


def _number(value, kind):
    try:
        return kind(str(value).replace(",", "")) if value not in (None, "", "N/A") else kind(0)
    except ValueError:
        return kind(0)


def _coming_up():
    settings = MODE.settings

    def points(value):
        return f"{value} PT" if value == 1 else f"{value} PTS"

    measures = " or ".join(name for name, on in (("MAL score", settings.score), ("member count", settings.members))
                           if on) or "MAL score or member count"
    return (f"One anime shows its {measures}; the next one's is hidden.\n"
            f"Call it: higher or lower? Then the new one becomes the one to beat.\n"
            f"Rounds of {settings.group} calls.\n\n"
            f"Most right: {points(settings.first)} · Next: {points(settings.second)} · Then: {points(settings.third)}")


def _build_deck(playlist, ranges):
    """Every anime in the playlist with a cover and a MAL score or member count, sequels too, each with its
    series (so a challenger is never from the same one) and popularity group."""
    from _app_scripts.file.metadata import metadata_display

    cards = []
    for data, title, entry, themes in party_session.collect_anime(playlist, one_per_series=False):
        score, members = _number(data.get("score"), float), _number(data.get("members"), int)
        if score <= 0 and members <= 0:
            continue
        series = [str(name).casefold().strip() for name in metadata_display.series_list(data, fallback_title=False)]
        series = [name for name in series if name not in ("", "n/a", "none", "unknown")]
        cards.append(Card(uuid4().hex, title, data["cover"], score, members, party_session.tier_of(data, ranges),
                          series[0] if series else title.casefold(), themes, entry, str(data.get("mal") or title)))
    return cards


class Session(PartySession):
    STAGE = Stage
    LOG_PREFIX = "higher_lower"
    HISTORY = "higher_lower"    # the anime shown: the next game on this playlist leans on fresh ones
    LOG_PHASES = ("recap", "finished")

    def _info_card(self, view):
        # Only an anime whose number is out: the popup shows its score and members.
        return view.get("playing") if view["phase"] in ("guess", "reveal") else None

    def _clip_card(self, view):
        if view["phase"] == "guess":
            return self._first_theme((self.game.anchor, self.game.challenger))
        if view["phase"] in ("reveal", "recap"):
            return self._first_theme((self.game.challenger, self.game.anchor))
        return None

    def _preload_cards(self):
        game = self.game
        return [game.card_view(card, shown=False)
                for card in (game.anchor, game.challenger, game.upcoming) if card]

    def _clip_cue(self, card):
        # A theme carries on from its reveal into the next question, where its anime is the one to beat.
        return card

    def _clip_span(self, view):
        span = super()._clip_span(view)
        if view["phase"] == "reveal" and self.game.question < self.game.settings.group and self.game.upcoming:
            span = max(span, (view["remaining"] or 0) + self.game.settings.guess)
        return span

    def _track_key(self):
        return self.game.measure_turn       # a new background track each round, not each question


POINTS = "Points:"
MODE = PartyMode(
    key="higher_lower", title=TITLE, settings=Settings, version=1, old_defaults={},
    labels={"guess": "Make each call (seconds)", "group": "Calls per round",
            "score": "Calls on MAL score", "members": "Calls on MAL members (with both, rounds take turns)",
            "rounds": "Rounds per game (0 for no limit)", "target": "Target score (0 for none)",
            "tiebreak": "Tie for the lead: play on until someone's ahead",
            "first": f"{POINTS} most right in a round", "second": f"{POINTS} next most right",
            "third": f"{POINTS} third most right"},
    limits={"guess": (5, 120), "group": (1, 20), "score": (0, 1), "members": (0, 1), "rounds": (0, 999),
            "target": (0, 999), "tiebreak": (0, 1), "first": (0, 10), "second": (0, 10), "third": (0, 10)},
    build_deck=_build_deck, deck_args=lambda: (party_session.difficulty_ranges(),),
    minimum=lambda _settings: DECK_MINIMUM, requirement="anime with cover art and a MAL score or member count",
    count_noun="anime",
    make_game=lambda cards, settings: Game(
        cards, settings, past=party_history.recent(state.metadata.playlist, Session.HISTORY)),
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
