"""Hot Takes in the queue: its deck, settings and session (the shared parts are in party_session).

The deck is the playlist's anime, one per franchise, each in its popularity group: prompts that need an anime the
room knows take well-known ones. Each matchup plays its anime's theme, with the last one continuing through the
round scores. The phones only ever get text: their own prompts while writing, then each matchup's answers.
"""

from core.game_state import state
from _app_scripts.queue_round import party_history, party_session
from _app_scripts.queue_round.hot_takes_game import DECK_MINIMUM, PROMPTS, TITLE, Card, Game, Settings
from _app_scripts.queue_round.hot_takes_stage import Stage
from _app_scripts.queue_round.party_session import PartyMode, PartySession


BANNER = "banners/hot_takes_round.webp"     # drawn by tools/build_hot_takes_banner.py


def _coming_up():
    settings = MODE.settings

    def points(value):
        return f"{value} PT" if value == 1 else f"{value} PTS"

    prompts = "a prompt" if settings.prompts == 1 else "two prompts"
    return (f"Everyone answers {prompts} about anime, like \"Write a review of Bleach\".\n"
            "Then the answers go head to head, without names, and everyone else votes for the best one.\n\n"
            f"Win a matchup: {points(settings.win)} · Clean sweep: {points(settings.sweep)} · "
            f"Lose with votes: {points(settings.loser)} · Tie: {points(settings.tie)} each")


def _build_deck(source, ranges):
    """The playlist's anime, one per franchise, each in its popularity group (on the deck worker)."""
    cards = []
    for data, title, entry, themes in party_session.collect_anime(source, one_per_series=True):
        mal = str(data.get("mal") or data.get("mal_id") or "")
        if not mal:
            continue
        cards.append(Card(f"mal:{mal}", title, data["cover"], tuple(themes), themes[0] if themes else entry,
                          party_session.tier_of(data, ranges)))
    return cards


class Session(PartySession):
    STAGE = Stage
    LOG_PREFIX = "hot_takes"
    LOG_PHASES = ("recap", "finished")
    HISTORY = "hot_takes"       # the anime in the prompts: the next game on this playlist prefers fresh ones

    def _preload_cards(self):
        game = self.game
        return [{"cover": game.cards[prompt["card"]].cover} for prompt in game.prompts]    # every matchup's cover

    def _clip_cue(self, card):
        return self.game.turn, self.game.current, card      # each matchup starts its anime's theme afresh


POINTS = "Points:"
PROMPT = "Prompts:"
MODE = PartyMode(
    key="hot_takes", title=TITLE, settings=Settings,
    version=4,      # 2: ties 1 -> 2 points; 3: votes 12 -> 25 seconds; 4: win 2 -> 3, sweep 3 -> 4
    old_defaults={"tie": {1: 1}, "vote": {1: 12, 2: 12},
                  "win": {1: 2, 2: 2, 3: 2}, "sweep": {1: 3, 2: 3, 3: 3}},
    labels={"prompts": "Prompts each player writes a round (1 or 2)",
            "countdown": "Countdown for the last writers (seconds)",
            "done_share": "Start the countdown once this share of writers is done (%)",
            "write_most": "...or once writing has gone on this long (seconds)",
            "write_least": "...but everyone gets at least this long a prompt, however quick the others are (seconds)",
            "vote": "Vote on a matchup (seconds; ends early once everyone has)",
            "result": "Show a matchup's result (seconds)",
            "rounds": "Rounds per game (0 for no limit)", "target": "Target score (0 for none)",
            "tiebreak": "Tie for the lead: play on until someone's ahead",
            "win": f"{POINTS} winning a matchup", "sweep": f"{POINTS} winning with every vote (a clean sweep)",
            "loser": f"{POINTS} losing, with at least one vote", "tie": f"{POINTS} each writer in a tie",
            **{prompt.key: f"{PROMPT} {prompt.label}" for prompt in PROMPTS}},
    limits={"prompts": (1, 2), "countdown": (10, 120), "done_share": (10, 100), "write_most": (30, 600), "write_least": (0, 600), "vote": (5, 60),
            "result": (2, 30), "rounds": (0, 999), "target": (0, 999), "tiebreak": (0, 1), "win": (0, 10),
            "sweep": (0, 10), "loser": (0, 10), "tie": (0, 10), **{prompt.key: (0, 1) for prompt in PROMPTS}},
    build_deck=_build_deck, deck_args=lambda: (party_session.difficulty_ranges(),),
    minimum=lambda _settings: DECK_MINIMUM, requirement="anime with cover art (one per franchise)",
    count_noun="anime",
    make_game=lambda cards, settings: Game(cards, settings,
                                           past=party_history.recent(state.metadata.playlist, Session.HISTORY)),
    session=Session, coming_up=_coming_up, banner=BANNER,
    lobby_settings=("prompts", "rounds", "target", "tiebreak", *(prompt.key for prompt in PROMPTS)),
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
