"""Fan Art in the queue: its deck, settings and session (the shared parts are in party_session).

The deck is the playlist's anime, one per franchise, each in its popularity group: the artist chooses from one of
each group. Guesses can be any anime the answer search finds.

The drawing doesn't ride on the player views, which go to every phone whenever anything changes: the session sends
each phone only the strokes it's missing, in a message of its own. The drawing is on the TV, so the player page hides
it unless a player opens it, and only pages that have it open get the strokes. Phones on HTTP polling (every message
a request through the tunnel) get them in batches every few seconds; the artist's own phone already has them (but
for the whole drawing after a reload).
"""

from core.app_logging import log_exception
from core.game_state import state
from _app_scripts.file.web_server import web_server
from _app_scripts.queue_round import majority_search, party_history, party_session
from _app_scripts.queue_round.fan_art_game import DECK_MINIMUM, TITLE, Card, Game, Settings
from _app_scripts.queue_round.fan_art_stage import Stage
from _app_scripts.queue_round.party_session import PartyMode, PartySession


BANNER = "banners/fan_art_round.webp"      # drawn by tools/build_fan_art_banner.py
PALETTE_BADGE = "\U0001F3A8"     # scoreboard badge for the artist
LIVE_PACE = 0.25        # seconds between drawing updates to a phone on a websocket...
POLL_PACE = 3.0         # ...and on HTTP polling
INK_PHASES = ("draw", "result")     # the drawing is on the phones' screens


def _coming_up():
    settings = MODE.settings

    def points(value):
        return f"{value} PT" if value == 1 else f"{value} PTS"

    return ("Each round, one player draws an anime while everyone else guesses it.\n"
            "Guess by searching for the anime: any season of the right show counts.\n\n"
            f"First right guess: {points(settings.first)} · Second: {points(settings.second)} · Later: {points(settings.later)}\n"
            f"Artist: {points(settings.artist)} per 25% of guessers who get it, rounded up "
            f"(max {points(4 * settings.artist)})")


def _franchises(data, mal, found):
    """The search's franchise keys for a playlist anime: each of its series, its own id, and the search's own."""
    from _app_scripts.file.metadata import metadata_display

    keys = {f"mal:{mal}"}
    for name in metadata_display.series_list(data, fallback_title=False):
        name = str(name).casefold().strip()
        if name not in ("", "n/a", "none", "unknown"):
            keys.add(f"series:{name}")
    if found is not None:
        keys.add(found.franchise)
    return frozenset(keys)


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
    LOG_PREFIX = "fan_art"
    LOG_PHASES = ("result", "recap", "finished")
    HISTORY = "fan_art"         # the anime drawn: the next game on this playlist offers fresh ones first
    BADGE = ("fan_art", PALETTE_BADGE)

    def __init__(self, mode, game, next_index):
        super().__init__(mode, game, next_index)
        self.connections = {}
        self.ink_sent = {}      # sid -> (turn, ink, strokes, when): the drawing that phone has

    def _before_actions(self, connections, now):
        self.connections = connections

    def _after_tick(self, now):
        super()._after_tick(now)
        try:
            self._relay_ink(now)
        except Exception:
            log_exception("Fan Art: sending the drawing to the phones failed")

    def _relay_ink(self, now):
        """Send each phone the strokes it's missing (and how many of its own to keep, after an undo or clear)."""
        game = self.game
        self.ink_sent = {sid: sent for sid, sent in self.ink_sent.items() if sid in self.connections}
        if game.phase not in INK_PHASES:
            return
        for sid, (key, _name) in self.connections.items():
            if key != game.artist and not web_server.party_ink_watching(sid):
                self.ink_sent.pop(sid, None)        # the drawing's closed on that page: all of it when it opens
                continue
            sent = self.ink_sent.get(sid)
            fresh = sent is None or sent[0] != game.turn
            if not fresh and sent[1] == game.ink:
                continue
            pace = POLL_PACE if web_server.party_polling(sid) else LIVE_PACE
            if not fresh and now - sent[3] < pace and game.phase == "draw":
                continue
            mark = (game.turn, game.ink, len(game.strokes), now)
            if key == game.artist and not fresh:
                self.ink_sent[sid] = mark       # their phone drew it
                continue
            keep, strokes = (0, game.strokes) if fresh else game.ink_since(sent[1], sent[2])
            # A page's first message of the turn goes even with nothing drawn: it paints what's there at once,
            # and draws in the strokes after.
            if fresh or strokes or keep < sent[2]:
                payload = {"game": game.id, "turn": game.turn, "keep": keep, "strokes": strokes}
                if key == game.artist and fresh:
                    payload["redo"] = game.redo_strokes
                web_server.push_party_ink(payload, sid)
            self.ink_sent[sid] = mark

    def _info_card(self, view):
        return view.get("playing") if view["phase"] == "result" else None     # the anime, once it's out

    def _preload_cards(self):
        game = self.game
        return [{"cover": game.cards[game.card].cover}] if game.card else []     # ready for the answer


POINTS = "Points:"
MODE = PartyMode(
    key="fan_art", title=TITLE, settings=Settings,
    version=3, old_defaults={"rounds": {1: 1}, "first": {1: 2, 2: 2}},     # 2: one drawing a round; 3: 3/2/1 scoring
    labels={"pick": "Choose an anime to draw (seconds)", "draw": "Draw and guess (seconds)",
            "result": "Show the answer, with its theme (seconds)",
            "hints": "Letter hints: the title as blanks at half time, a couple of letters near the end",
            "reroll": "Re-roll: the artist can swap all three anime for new ones, once a round",
            "rounds": "Rounds per game: one artist each (0 for no limit)",
            "target": "Target score (0 for none)",
            "tiebreak": "Tie for the lead: play on until someone's ahead",
            "first": f"{POINTS} the first right guess",
            "second": f"{POINTS} the second right guess",
            "later": f"{POINTS} each right guess after the first two",
            "artist": f"{POINTS} the artist, per 25% of guessers who get it (rounded up)"},
    limits={"pick": (5, 120), "draw": (20, 300), "result": (2, 60), "hints": (0, 1), "reroll": (0, 1), "rounds": (0, 999),
            "target": (0, 999), "tiebreak": (0, 1), "first": (0, 10), "second": (0, 10), "later": (0, 10), "artist": (0, 10)},
    build_deck=_build_deck, deck_args=lambda: (party_session.difficulty_ranges(),),
    minimum=lambda _settings: DECK_MINIMUM, requirement="anime with cover art (one per franchise)",
    count_noun="anime",
    make_game=lambda cards, settings: Game(cards, settings, majority_search.CATALOG,
                                           past=party_history.recent(state.metadata.playlist, Session.HISTORY)),
    session=Session, coming_up=_coming_up, banner=BANNER,
    lobby_settings=("rounds", "target", "tiebreak", "draw", "hints"),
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
