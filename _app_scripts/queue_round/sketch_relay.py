"""Sending a shared drawing (sketch_ink) to the player pages, for a party session whose game draws.

The drawing doesn't ride on the player views, which go to every page whenever anything changes: the session sends
each page only the strokes it's missing, in a message of its own. The drawing is on the screen, so the player page
hides it unless a player opens it, and only pages that have it open get the strokes. Pages on HTTP polling (every
message a request through the tunnel) get them in batches every few seconds; the artist's own page already has them
(but for the whole drawing after a reload).
"""

from core.app_logging import log_exception
from _app_scripts.file.web_server import web_server


LIVE_PACE = 0.25        # seconds between drawing updates to a page on a websocket...
POLL_PACE = 3.0         # ...and on HTTP polling


class InkRelay:
    """Mixed into a PartySession: call _relay_ink after each tick. INK_MODE names the game's page panel, so only it
    takes the strokes."""
    INK_MODE = ""

    def _init_relay(self):
        self.connections = {}
        self.ink_sent = {}      # sid -> (page, ink, strokes, when): the drawing that page has

    def _before_actions(self, connections, now):
        self.connections = connections

    def _after_tick(self, now):
        super()._after_tick(now)
        try:
            self._relay_ink(now)
        except Exception:
            log_exception(f"{self.INK_MODE}: sending the drawing to the player pages failed")

    def _relay_ink(self, now):
        """Send each page the strokes it's missing (and how many of its own to keep, after an undo or clear)."""
        game = self.game
        self.ink_sent = {sid: sent for sid, sent in self.ink_sent.items() if sid in self.connections}
        if not game.ink_shown():
            return
        artist, page = game.ink_artist(), game.ink_page()
        for sid, (key, _name) in self.connections.items():
            if key != artist and not web_server.party_ink_watching(sid):
                self.ink_sent.pop(sid, None)        # the drawing's closed on that page: all of it when it opens
                continue
            sent = self.ink_sent.get(sid)
            fresh = sent is None or sent[0] != page
            if not fresh and sent[1] == game.ink:
                continue
            pace = POLL_PACE if web_server.party_polling(sid) else LIVE_PACE
            if not fresh and now - sent[3] < pace and game.ink_live():
                continue
            mark = (page, game.ink, len(game.strokes), now)
            if key == artist and not fresh:
                self.ink_sent[sid] = mark       # their page drew it
                continue
            keep, strokes = (0, game.strokes) if fresh else game.ink_since(sent[1], sent[2])
            # A page's first message of a drawing goes even with nothing drawn: it paints what's there at once,
            # and draws in the strokes after.
            if fresh or strokes or keep < sent[2]:
                payload = {"mode": self.INK_MODE, "game": game.id, "turn": page, "keep": keep, "strokes": strokes}
                if key == artist and fresh:
                    payload["redo"] = game.redo_strokes
                web_server.push_party_ink(payload, sid)
            self.ink_sent[sid] = mark
