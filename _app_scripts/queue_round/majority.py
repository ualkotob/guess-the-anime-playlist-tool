"""Majority in the queue: its prompts, settings and session (the shared parts are in party_session).

Answers can be any anime, so there's no deck of cards: the playlist only decides which prompts suit it best.
"""

from collections import Counter
from dataclasses import dataclass, field
from threading import Thread

from core.app_logging import log_exception
from core.game_state import state
from _app_scripts.file.web_server import web_server
from _app_scripts.queue_round import majority_prompts, majority_search, party_session
from _app_scripts.queue_round.majority_game import OFFERS, REVEAL_LEAD, TITLE, Game, Settings
from _app_scripts.queue_round.majority_stage import Stage
from _app_scripts.queue_round.party_session import PartyMode, PartySession


BANNER = "banners/majority_round.webp"         # drawn by tools/build_majority_banner.py


@dataclass
class Deck:
    """The prompts a game offers, how well each suits the playlist, and what's been played already."""
    prompts: list
    fit: Counter = field(default_factory=Counter)
    played_here: list = field(default_factory=list)
    played_anywhere: Counter = field(default_factory=Counter)
    examples: dict = field(default_factory=dict)    # prompt key -> the best-known anime that fit it

    def pool(self):
        return majority_prompts.PromptPool(self.prompts, self.fit, self.played_here, self.played_anywhere,
                                           examples=self.examples)


def _coming_up():
    settings = MODE.settings

    def points(value):
        return f"{value} PT" if value == 1 else f"{value} PTS"

    who = "The host picks" if settings.host_picks else "Each round, one player picks"
    text = (f"{who} a prompt like “An anime with a vampire”. Everyone names any anime that fits:\n"
            "the biggest group scores. Same franchise, same answer.\n\n"
            f"Biggest group: {points(settings.majority)} each")
    if settings.ban:
        text += (f" · Banned answer on: the banner gets {points(settings.banner)} for each player who names it, "
                 f"up to {points(settings.banner_most)}")
    return text


def _build_deck(playlist, played_here):
    """The prompts, and how many of the playlist's franchises fit each one (on the deck worker). The playlist's
    anime are all answerable, even ones the search would otherwise hide."""
    from _app_scripts.file.metadata import metadata_display

    majority_search.CATALOG.warm()          # the answer search's index, ready before anyone types
    prompts = majority_prompts.load_prompts()
    anilist = {str(entry.get("mal_id")): entry for entry in list(state.metadata.anilist_metadata.values())
               if isinstance(entry, dict) and entry.get("mal_id")}
    facets, allowed, franchises, examples = [], set(), set(), []
    for data, title, _entry, _themes in party_session.collect_anime(playlist, one_per_series=False):
        mal = str(data.get("mal") or data.get("mal_id") or "")
        if mal:
            allowed.add(f"mal:{mal}")
        series = [str(name).casefold().strip() for name in metadata_display.series_list(data, fallback_title=False)]
        franchise = next((name for name in series if name not in ("", "n/a", "none", "unknown")), mal or title)
        if franchise not in franchises:     # fit counts franchises, not every season
            franchises.add(franchise)
            facets.append(majority_prompts.facets(state.metadata.anime_metadata.get(mal) or data, anilist.get(mal)))
            examples.append((facets[-1], {"id": f"mal:{mal}" if mal else title, "title": title, "cover": data["cover"]}))
    majority_search.CATALOG.allow(allowed)
    return Deck(prompts, majority_prompts.playlist_fit(prompts, facets), played_here,
                majority_prompts.load_global_counts(), majority_prompts.fit_examples(prompts, examples))


def _played_here():
    history = state.metadata.playlist.get(majority_prompts.HISTORY_KEY)
    return [key for key in history if isinstance(key, str)] if isinstance(history, list) else []


def _save_global(key):
    try:
        majority_prompts.save_global_count(key)
    except Exception:
        log_exception("Majority: saving the prompt history failed")


class Session(PartySession):
    STAGE = Stage
    LOG_PREFIX = "majority"
    LOG_PHASES = ("result", "recap", "finished")

    def __init__(self, mode, game, next_index):
        super().__init__(mode, game, next_index)
        self.saved_prompts = 0

    def _before_actions(self, connections, now):
        self.game.set_hosts({key for sid, (key, _name) in connections.items() if web_server.is_host(sid)})

    def _after_tick(self, now):
        """A prompt picked from the list rests on this playlist, and counts as played across the program."""
        played = self.game.played_prompts
        for prompt in played[self.saved_prompts:]:
            majority_prompts.record_play(state.metadata.playlist, prompt.key)
            Thread(target=_save_global, args=(prompt.key,), daemon=True).start()
        self.saved_prompts = len(played)

    def _info_card(self, view):
        return view.get("playing") if view["phase"] == "result" else None     # the biggest group's anime

    def _clip_card(self, view):
        groups = view["groups"]
        if view["phase"] == "reveal":
            elapsed = view.get("scene_elapsed", 0) - REVEAL_LEAD
            if elapsed < 0:
                return None
            # Each group becomes eligible as its cover appears.
            groups = groups[:int(elapsed / view["group_step"]) + 1]
        elif view["phase"] not in ("result", "recap"):
            return None
        cards = [group["anime"]["id"] for group in reversed(groups)]
        if view["phase"] in ("result", "recap") and view["ban"]:
            cards.append(view["ban"]["id"])
        return self._first_theme([view.get("playing"), *cards])

    def _preload_cards(self):
        return self.game.round_cards()      # covers load as answers come in, ready for the reveal


POINTS = "Points:"
MODE = PartyMode(
    key="majority", title=TITLE, settings=Settings,
    version=3,      # 2: the banned answer went on by default; 3: choosing the prompt went from 30 seconds to 45
    old_defaults={"ban": {1: False}, "pick": {1: 30, 2: 30}},   # by the version they were saved with
    labels={"pick": "Pick or write a prompt (seconds)", "answer": "Name an anime (seconds)",
            "result": "Show the biggest group, with its theme (seconds)",
            "host_picks": "The host picks every prompt",
            "reroll": "Re-roll: the picker can swap all three prompts for new ones, once a round",
            "ban": "Banned answer: another player secretly bans an anime (5+ players)",
            "rounds": "Rounds per game (0 for no limit)", "target": "Target score (0 for none)",
            "tiebreak": "Tie for the lead: play on until someone's ahead",
            "majority": f"{POINTS} each player in the biggest group",
            "banner": f"{POINTS} the banner, for each player who names the banned anime",
            "banner_most": f"{POINTS} the most the banner can get in a round"},
    limits={"pick": (10, 300), "answer": (10, 300), "result": (2, 60), "host_picks": (0, 1), "reroll": (0, 1), "ban": (0, 1),
            "rounds": (0, 999), "target": (0, 999), "tiebreak": (0, 1), "majority": (0, 10), "banner": (0, 10),
            "banner_most": (0, 20)},
    build_deck=_build_deck, deck_args=lambda: (_played_here(),),
    minimum=lambda _settings: OFFERS, requirement="prompts", count=lambda deck: len(deck.prompts),
    count_noun="prompts",
    make_game=lambda deck, settings: Game(deck.pool(), settings, majority_search.CATALOG),
    session=Session, coming_up=_coming_up, banner=BANNER,
    lobby_settings=("rounds", "target", "tiebreak", "host_picks", "ban"),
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
