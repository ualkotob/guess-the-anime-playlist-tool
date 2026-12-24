"""Who'd Win? in the queue: its deck, settings and session (the shared parts are in party_session).

The deck is the playlist's anime characters that have a picture on AniDB: each franchise's characters together, one
per name (a character in several seasons is one card, in their biggest role), in the popularity group of the
franchise's best-known anime. The phones only ever get text; the pictures come from AniDB, as on the TV.

Characters dealt go in the playlist's history, so the next game there deals fresh ones first. Prompts go in a history
of their own that spans every playlist (config/whod_win_prompt_history.json): a group meets new prompts for as long as
there are any.
"""

from core.app_logging import log_exception
from core.game_state import state
from _app_scripts.queue_round import party_history, party_session
from _app_scripts.queue_round.party_session import PartyMode, PartySession
from _app_scripts.queue_round.whod_win_game import (
    DECK_MINIMUM, IMAGE_BASE, TITLE, Card, Game, Settings, load_prompt_ages, save_played_prompts,
)
from _app_scripts.queue_round.whod_win_stage import BEAT, CARD_PIECES, PIECES, SLAM, Stage


BANNER = "banners/whod_win_round.webp"      # drawn by tools/build_whod_win_banner.py
TROPHY = "\U0001F3C6"       # scoreboard badge for the champion
IGNORED_SERIES = {"", "n/a", "none", "unknown"}


def _coming_up():
    settings = MODE.settings

    def points(value):
        return f"{value} PT" if value == 1 else f"{value} PTS"

    kept = f" · Win with the character you kept: +{points(settings.keep)}" if settings.keep else ""
    return ("One player picks an anime character for a secret prompt, like \"Who'd make the best babysitter?\".\n"
            "The champion keeps their character or swaps it, the two argue it out, and everyone else votes. "
            "The winner stays on.\n\n"
            f"Win: {points(settings.win)} · Clean sweep: {points(settings.sweep)}{kept} · "
            f"Lose with votes: {points(settings.loser)} · Tie: {points(settings.tie)} each")


def _build_deck(source, ranges):
    """The playlist's characters with pictures, a franchise's together and one per name (on the deck worker)."""
    from _app_scripts.file.metadata import metadata_display
    from _app_scripts.queue_round.lightning_rounds import character_roster

    franchises = []         # the best-known anime of each gives the franchise its title and tier
    found = {}              # series name -> its franchise
    for data, title, _entry, themes in party_session.collect_anime(source, one_per_series=False):
        names = {str(name).casefold().strip() for name in metadata_display.series_list(data)} - IGNORED_SERIES
        names = names or {title.casefold()}
        index = next((found[name] for name in names if name in found), None)
        if index is None:
            index = len(franchises)
            franchises.append({"title": title, "tier": party_session.tier_of(data, ranges),
                               "characters": [], "tracks": []})
        for name in names:
            found.setdefault(name, index)
        characters = data.get("characters")
        franchise = franchises[index]
        franchise["tracks"].extend(themes)
        if isinstance(characters, list):
            franchise["characters"].extend((*item[:3], themes) for item in characters
                                           if isinstance(item, (list, tuple)) and len(item) >= 3 and item[2])
    cards, seen = [], set()
    for index, franchise in enumerate(franchises):
        franchise_tracks = tuple(dict.fromkeys(franchise["tracks"]))
        characters = character_roster.dedupe_characters_by_name(franchise["characters"])
        for role, name, picture, tracks in characters:
            if role not in ("m", "s", "a"):
                continue
            name = " ".join(str(name).split())
            card_id = f"anidb:{picture}"
            if not name or card_id in seen:
                continue
            seen.add(card_id)
            cards.append(Card(card_id, name, franchise["title"], IMAGE_BASE + str(picture), role,
                              franchise["tier"], str(index), tracks or franchise_tracks))
    return cards


class Session(PartySession):
    STAGE = Stage
    LOG_PREFIX = "whod_win"
    LOG_PHASES = ("recap", "finished")
    BADGE = ("whod_win", TROPHY)
    HISTORY = "whod_win"        # the characters dealt: the next game on this playlist deals fresh ones first

    def __init__(self, mode, game, next_index):
        super().__init__(mode, game, next_index)
        self.saved_prompts = 0      # how many of the game's prompts are in the program-wide history

    def _preload_cards(self):
        """The pictures the board may show next: the fighters, the champion and the hand being picked from."""
        game = self.game
        cards = [side["card"] for side in game.sides if side["card"]]
        cards += [game.champion["card"]] if game.champion else []
        cards += game.hand
        return [{"cover": game.cards[card].image} for card in dict.fromkeys(cards)]

    def _track_key(self):
        return self.game.rounds         # a new background track each round, not each matchup

    def _clip_card(self, view):
        phase = view["phase"]
        if phase == "recap":
            return self.last_card
        matchup = view.get("matchup")
        if not matchup:
            return None
        elapsed = view.get("scene_elapsed", 0)
        cards = [slot["card"]["id"] if slot["card"] else None for slot in matchup["slots"]]
        if phase == "reveal":
            # Keep the defending champion's music until a new fighter is actually on screen.
            shown = [card for card, piece in zip(cards, CARD_PIECES) if elapsed >= PIECES[piece][0]]
            if self.game.champion and len(shown) < len(cards):
                shown.append(self.game.champion["card"])
            return self._first_theme(shown)
        if phase == "result" and elapsed >= BEAT + SLAM and matchup["outcome"]["winner"] == 1:
            cards.reverse()
        return self._first_theme(cards)

    def _clip_cue(self, card):
        return card     # a champion's theme can carry straight into their next defense

    def _clip_span(self, view):
        span = super()._clip_span(view)
        if view["phase"] == "reveal":
            span += self.game.settings.vote + self.game.settings.result
        elif view["phase"] == "vote":
            span += self.game.settings.result
        return span

    def _after_tick(self, now):
        super()._after_tick(now)
        used = self.game.used_prompts
        self.saved_prompts = min(self.saved_prompts, len(used))     # one put back, for want of players
        if len(used) > self.saved_prompts:
            try:
                save_played_prompts([prompt.key for prompt in used[self.saved_prompts:]])
            except OSError:
                log_exception("Saving the Who'd Win? prompt history failed")
            self.saved_prompts = len(used)


POINTS = "Points:"
MODE = PartyMode(
    key="whod_win", title=TITLE, settings=Settings,
    version=2,      # 2: picking went from 25 seconds to 30, answering a pick and voting from 20 to 30
    old_defaults={"pick": {1: 25}, "counter": {1: 20}, "vote": {1: 20}},   # by the version they were saved with
    retired=True,   # 2026-12-23: fell flat in its one playtest (picking mostly unknown characters from a list)
    labels={"pick": "Pick a character (seconds; the matchup's skipped when time's up)",
            "counter": "Answer the pick: counter, or keep or swap (seconds)",
            "vote": "Argue and vote (seconds; never ends early)",
            "result": "Show a matchup's result (seconds)",
            "reign": "A champion steps down after this many wins in a row (0 for never)",
            "rounds": "Rounds per game (everyone fights once a round; 0 for no limit)",
            "target": "Target score (0 for none)",
            "tiebreak": "Tie for the lead: play on until someone's ahead",
            "win": f"{POINTS} winning a matchup", "sweep": f"{POINTS} winning with every vote (a clean sweep)",
            "keep": f"{POINTS} more for winning with a kept character",
            "loser": f"{POINTS} losing, with at least one vote", "tie": f"{POINTS} each fighter in a tie"},
    limits={"pick": (10, 120), "counter": (10, 120), "vote": (10, 90), "result": (3, 30), "reign": (0, 20),
            "rounds": (0, 999), "target": (0, 999), "tiebreak": (0, 1), "win": (0, 10), "sweep": (0, 10),
            "keep": (0, 10), "loser": (0, 10), "tie": (0, 10)},
    build_deck=_build_deck, deck_args=lambda: (party_session.difficulty_ranges(),),
    minimum=lambda _settings: DECK_MINIMUM, requirement="anime characters with pictures (from AniDB)",
    count_noun="characters",
    make_game=lambda cards, settings: Game(cards, settings,
                                           past=party_history.recent(state.metadata.playlist, Session.HISTORY),
                                           prompt_ages=load_prompt_ages()),
    session=Session, coming_up=_coming_up, banner=BANNER,
    lobby_settings=("vote", "reign", "rounds", "target", "tiebreak"),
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
