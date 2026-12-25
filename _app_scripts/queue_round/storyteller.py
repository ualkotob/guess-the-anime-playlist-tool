"""Anime Storyteller in the queue: its deck, settings and session (the shared parts are in party_session)."""

from dataclasses import replace
from uuid import uuid4

from core.game_state import state
from _app_scripts.file.web_server import web_server  # noqa: F401  (tests reach the web server through here)
from _app_scripts.queue_round import party_session
from _app_scripts.queue_round.bidding_war_goals import RANK
from _app_scripts.queue_round.party_session import (  # noqa: F401  (re-exported for callers and tests)
    BGM_FADE, CLIP_FADE_IN, CLIP_FADE_OUT, CLIP_SPAN, FINAL_SECONDS, PartyMode, PartySession, join_address, online,
)
from _app_scripts.queue_round.storyteller_game import (
    Card, Game, HAND_SIZE, MIN_PLAYERS, RECAP_SECONDS, REVEAL_SUMMARY, Settings, TITLE,
)
from _app_scripts.queue_round.storyteller_stage import Stage


BANNER = "banners/storyteller_round.webp"   # drawn by tools/build_storyteller_banner.py
CROWN = "\U0001F451"        # scoreboard badge for the current storyteller
COMING_UP = (
    "Everyone gets a secret hand of anime cards. Keep it to yourself!\n"
    "The storyteller picks one and gives a clue.\n"
    "Everyone else adds an anime that fits the clue.\n"
    "Then vote for the storyteller's anime!\n\n"
    "3 PTS for finding it · +1 PT for each vote your anime gets"
)


def _deck_args():
    return (party_session.difficulty_ranges(),)


def _strong_tags(entry):
    """An AniList entry's tags its voters rank RANK or more and that aren't spoilers, best first."""
    tags = [tag for tag in (entry or {}).get("tags") or () if isinstance(tag, dict) and tag.get("name")
            and not tag.get("spoiler") and (tag.get("rank") or 0) >= RANK]
    return tuple(str(tag["name"]) for tag in sorted(tags, key=lambda tag: -(tag.get("rank") or 0)))


def _build_deck(playlist, ranges):
    anilist = state.metadata.anilist_metadata
    groups = [[] for _ in ranges]
    for data, title, first_entry, themes in party_session.collect_anime(playlist):
        tier = party_session.tier_of(data, ranges)
        anilist_id = data.get("anilist")
        tags = _strong_tags(anilist.get(str(anilist_id)) if anilist_id else None)
        groups[tier].append((party_session.year_of(data),
                             Card(uuid4().hex, title, data["cover"], tier, 0, themes, first_entry, tags)))

    cards = []
    for group in groups:
        for index, (_, card) in enumerate(sorted(group, key=lambda item: item[0])):
            era = min(2, index * 3 // len(group))
            cards.append(replace(card, era=era))
    return cards


class Session(PartySession):
    STAGE = Stage
    LOG_PREFIX = "storyteller"
    LOG_PHASES = ("recap", "finished")
    BADGE = ("storyteller", CROWN)

    def _info_card(self, view):
        # The popup describes the card just revealed, in the spotlight and back on the row after it.
        return view.get("playing") if view.get("reveal_stage") in ("card", "board") else None

    def _clip_card(self, view):
        if view.get("playing"):
            shown = self.game.reveals[:self.game.reveal_index + 1]
            return self._first_theme(reveal.card for reveal in reversed(shown))
        return None

    def _preload_cards(self):
        game = self.game
        played = [game.answer, *game.decoys.values()] if game.answer else []
        return [game.card_view(card) for card in played]

    def _clip_span(self, view):
        if view.get("reveal_stage") == "card" and self.game.reveal_index + 1 == len(self.game.reveals):
            return max(super()._clip_span(view), (view["remaining"] or 0) + REVEAL_SUMMARY + RECAP_SECONDS)
        return super()._clip_span(view)


MODE = PartyMode(
    key="storyteller", title=TITLE, settings=Settings,
    version=4,      # clue default 45 -> 90 seconds (2) -> 120 (3); vote 20 -> 30 (4)
    old_defaults={"clue": {1: 45, 2: 90}, "vote": {1: 20, 2: 20, 3: 20}},     # by the version they were saved with
    labels={"clue": "Clue (seconds)", "decoy": "Pick a decoy, once 2 are in (seconds)",
            "decoy_least": "...but everyone gets at least this long to pick one (seconds)",
            "vote": "Vote, once 2 are in (seconds)",
            "vote_least": "...but everyone gets at least this long to vote (seconds)",
            "reveal": "Each revealed card (seconds)",
            "target": "Target score (0 for none)", "rounds": "Rounds per game (0 for no limit)",
            "tiebreak": "Tie for the lead: play on until someone's ahead"},
    limits={"clue": (2, 300), "decoy": (2, 300), "decoy_least": (0, 300), "vote": (2, 300), "vote_least": (0, 300),
            "reveal": (2, 300), "target": (0, 999),
            "rounds": (0, 999), "tiebreak": (0, 1)},
    lobby_settings=("rounds", "target", "tiebreak"),
    build_deck=_build_deck, deck_args=_deck_args,
    minimum=lambda _settings: (HAND_SIZE + 1) * MIN_PLAYERS, requirement="anime with cover art",
    make_game=Game, session=Session, coming_up=COMING_UP, banner=BANNER,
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
