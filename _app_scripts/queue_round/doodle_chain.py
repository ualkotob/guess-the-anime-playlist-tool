"""Doodle Chain in the queue: its deck, settings and session (the shared parts are in party_session).

The deck is the playlist's anime, one per franchise, each in its popularity group: each starter picks from three
well known, two middling and one obscure. Guesses (and, with the setting, picks) can be any anime the search finds.

The drawings don't ride on the player views, which go to every page whenever anything changes: a page gets the
drawing it needs once, in a message of its own (the one it's guessing, or its own after a reload). The screen has
them all; nobody else gets them, so the chains stay secret until the reveal.
"""

from core.app_logging import log_exception
from core.game_state import state
from _app_scripts.file.web_server import web_server
from _app_scripts.queue_round import majority_search, party_history, party_session
from _app_scripts.queue_round.doodle_chain_game import DECK_MINIMUM, TITLE, Card, Game, Settings
from _app_scripts.queue_round.doodle_chain_stage import Stage
from _app_scripts.queue_round.fan_art import _franchises
from _app_scripts.queue_round.party_session import PartyMode, PartySession


BANNER = "banners/doodle_chain_round.webp"     # drawn by tools/build_doodle_chain_banner.py
PENCIL_BADGE = "\u270F\uFE0F"       # scoreboard badge for the player whose chain is showing
INK_MODE = "doodle_chain"           # the player page's panel: only it takes these drawings


def _coming_up():
    settings = MODE.settings
    points = f"{settings.points} PT" if settings.points == 1 else f"{settings.points} PTS"
    return ("Everyone starts a chain by picking an anime. It goes round the table: draw what you're passed, guess "
            "the drawing you're passed.\n"
            "Then each chain is shown on the screen, step by step.\n\n"
            f"Each guess that gets what was drawn: {points} for the artist and {points} for the guesser")


def _build_deck(source, ranges):
    """The playlist's anime, one per franchise, each in its popularity group (on the deck worker). They're all
    guessable, even ones the search would otherwise hide."""
    from _app_scripts.file.metadata import metadata_display

    majority_search.CATALOG.warm()          # the guess search's index, ready before anyone types
    cards, allowed = [], set()
    for data, title, entry, themes in party_session.collect_anime(source, one_per_series=True):
        mal = str(data.get("mal") or data.get("mal_id") or "")
        if not mal:
            continue
        allowed.add(f"mal:{mal}")
        found = majority_search.CATALOG.get(f"mal:{mal}")
        japanese = str(data.get("title") or "").strip()
        alt = found.alt if found else (japanese if japanese != title else "")
        tracks = themes or (found.tracks if found else ())
        cards.append(Card(f"mal:{mal}", found.title if found else metadata_display.get_display_title(data),
                          data["cover"], alt, _franchises(data, mal, found), tuple(tracks),
                          tracks[0] if tracks else entry, party_session.tier_of(data, ranges)))
    majority_search.CATALOG.allow(allowed)
    return cards


class Session(PartySession):
    STAGE = Stage
    LOG_PREFIX = "doodle_chain"
    LOG_PHASES = ("finished",)     # once every link is scored
    HISTORY = "doodle_chain"    # the anime offered: the next game on this playlist offers fresh ones first
    BADGE = ("doodle_chain", PENCIL_BADGE)

    def __init__(self, mode, game, next_index):
        super().__init__(mode, game, next_index)
        self.connections = {}
        self.ink_sent = {}      # sid -> the step whose drawing that page has

    def _before_actions(self, connections, now):
        self.connections = connections

    def _after_tick(self, now):
        super()._after_tick(now)
        try:
            self._send_drawings()
        except Exception:
            log_exception("Doodle Chain: sending a drawing to a player page failed")

    def _send_drawings(self):
        """Each page the drawing its step needs, once: the one it's guessing, or (after a reload) the one it's
        drawing, with what was undone. From then on a drawer's page has every stroke itself."""
        game = self.game
        self.ink_sent = {sid: step for sid, step in self.ink_sent.items() if sid in self.connections}
        for sid, (key, _name) in self.connections.items():
            wanted = game.drawing_for(key)
            if wanted is None:
                self.ink_sent.pop(sid, None)
                continue
            uid, strokes, redo, own, _ink = wanted
            if self.ink_sent.get(sid) == uid:
                continue
            payload = {"mode": INK_MODE, "game": game.id, "turn": uid, "keep": 0, "strokes": strokes}
            if own:
                payload["redo"] = redo
            web_server.push_party_ink(payload, sid)
            self.ink_sent[sid] = uid

    def _clip_card(self, view):
        if view.get("playing") is None and view["phase"] == "reveal":
            return self.last_card       # a chain's intro: the last chain's theme plays on until its anime shows
        return view.get("playing")

    def _clip_cue(self, card):
        return card         # a theme plays on until a guess shown gets another anime, chain to chain

    def _info_card(self, view):
        return view.get("playing")      # the anime whose theme is playing, at the foot of the screen

    def _preload_cards(self):
        game = self.game
        if game.phase != "reveal":
            return []
        ids = {chain.pick for chain in game.chains if chain.pick}
        ids |= {step.guess for chain in game.chains for step in chain.steps if step.guess}
        return [{"cover": game.cards[card_id].cover} for card_id in ids if card_id in game.cards]


POINTS = "Points:"
MODE = PartyMode(
    key="doodle_chain", title=TITLE, settings=Settings,
    version=1, old_defaults={},
    labels={"custom": "Own picks: a starter can search for any anime instead of picking one of the six",
            "points": f"{POINTS} the artist and the guesser, for each guess that gets what was drawn"},
    limits={"custom": (0, 1), "points": (0, 10)},
    build_deck=_build_deck, deck_args=lambda: (party_session.difficulty_ranges(),),
    minimum=lambda _settings: DECK_MINIMUM, requirement="anime with cover art (one per franchise)",
    count_noun="anime",
    make_game=lambda cards, settings: Game(cards, settings, majority_search.CATALOG,
                                           past=party_history.recent(state.metadata.playlist, Session.HISTORY)),
    session=Session, coming_up=_coming_up, banner=BANNER,
    lobby_settings=("custom",), end_settings=(),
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
