"""Crossover board on the mpv window: 12 anime in 2 rows of 6 across the screen, the players in a strip underneath.

The clue sits at the top once it's given. The strip shows who's ready (the Clue
Giver's token framed in gold). At the reveal each guesser's two picks fly up from
it onto the cards. Then the pair lights up green one anime at a time, each with its
own theme and info popup, and a red string runs from the first to the second as
it's shown. Anime new to the grid this turn are tagged NEW.
"""

import math

from PIL import Image, ImageDraw, ImageFilter

from _app_scripts.queue_round.crossover_game import PICKS
from _app_scripts.queue_round.party_game import TOKEN_MOVE_TIME, TOKEN_WAIT, token_flight, token_step
from _app_scripts.queue_round.party_stage import CARD_ASPECT, RECAP_DONE, TICK_GREEN, PartyStage, _smooth


HEADER = "Crossover"
INFO = "Crossover Info"
TURN = "Crossover Turn"
COLUMNS, ROWS = 6, 2
STRIP_SHARE = 0.17        # of the screen's height kept under the grid: the players, then the info popup at the answer
STRING_TIME = 0.7         # the red string drawing itself from one card of the pair to the other
GIVER_GOLD = (255, 196, 40, 255)
FOUND_GREEN = TICK_GREEN
STRING_RED = (235, 40, 70, 255)
STRING_INK = (30, 0, 10, 255)
PIN_GOLD = (255, 170, 40, 255)
RULES = (
    "Everyone sees a grid of **12 anime**.",
    "Each turn, the **Clue Giver** secretly picks **two of them** and links them with a **one-word clue**: "
    "the story, the characters, the studio, the year, or just the cover art.",
    "Everyone else picks the **two anime** they think the clue means.",
    "The pair then makes way for **two new anime**, and the next player gives a clue.",
)


def points_text(points):
    return f"{points} PT" if points == 1 else f"{points} PTS"


def scoring_lines(scoring):
    return (
        f"**Find the pair:** +{points_text(scoring['found'])}, for both anime (one isn't enough).",
        f"**Clue Giver:** +{points_text(scoring['everyone'])} when everyone finds it, "
        f"+{points_text(scoring['half'])} when at least half do, +{points_text(scoring['anyone'])} when anyone does.",
    )


def header_text(view):
    phase = view["phase"]
    if phase in ("guess", "reveal", "answer") and view.get("clue"):
        return f"“{view['clue'].upper()}”"
    if phase == "recap":
        return "ROUND SCORES"
    return "FINAL STANDINGS" if phase == "finished" else "CROSSOVER"


def info_text(view, join_url=""):
    if view["paused"] and view["phase"] not in ("finished", "lobby"):
        return "PAUSED"
    phase = view["phase"]
    missing = view["min_players"] - view["active_players"]
    need = f"NEED {missing} MORE PLAYER{'S' if missing > 1 else ''}" if missing > 0 else None
    if phase == "lobby":
        return f"JOIN: {join_url}" if join_url else need or "JOIN ON THE PLAYER PAGE"
    if phase == "waiting":
        return need or (view["status"].rstrip(".").upper() if view.get("status") else "NEXT ROUND SOON")
    if phase == "clue":
        return f"{(view.get('giver') or 'THE CLUE GIVER').upper()} IS GIVING THE CLUE"
    if phase == "guess":
        return f"FIND THE PAIR · {view['ready']}/{view['guessing']} READY"
    return None     # the picks speak for themselves, and the info popup has this space at the answer


class Stage(PartyStage):
    HEADER, INFO, TURN = HEADER, INFO, TURN
    RULES = RULES

    def header_text(self, view):
        return header_text(view)

    def info_text(self, view):
        return info_text(view, self.join_url)

    def _cover_cards(self, view):
        return view.get("grid") or []

    def _reserved_bottom(self, view, h):
        # Kept the whole round, so the grid never moves under the players or the info popup.
        return round(h * STRIP_SHARE) if view["phase"] in ("clue", "guess", "reveal", "answer") else 0

    def _scene(self, view):
        return view["turn"], view["phase"], view.get("answer_stage")     # the second anime restarts the string

    def _animation(self, view, since):
        phase = view["phase"]
        stringing = phase == "answer" and view.get("answer_stage") == "second" and since < STRING_TIME
        moving = (phase == "reveal" and since < self.tokens_end) or stringing
        recap = since if phase == "recap" else RECAP_DONE
        return int(since * 20) if moving else -1, int(recap * 15) if recap < RECAP_DONE else -1

    def _draw(self, canvas, view, area, since):
        phase = view["phase"]
        if phase == "lobby":
            self.SCORING = scoring_lines(view["scoring"])
            self._draw_lobby(canvas, view, area)
        elif phase in ("recap", "finished"):
            self._draw_table(canvas, view, area, since if phase == "recap" else RECAP_DONE)
        elif view.get("grid"):
            self._draw_round(canvas, view, area, since)

    # ── layout ────────────────────────────────────────────────────────────
    def _layout(self, area):
        """The grid as large as the board allows, centred."""
        x0, y0, x1, y1 = area
        width, height = x1 - x0, y1 - y0
        gap = max(4, round(height * .02))
        card_h = (height - (ROWS - 1) * gap) / ROWS
        card_w = card_h * CARD_ASPECT
        if COLUMNS * card_w + (COLUMNS - 1) * gap > width:
            card_w = (width - (COLUMNS - 1) * gap) / COLUMNS
            card_h = card_w / CARD_ASPECT
        card_w, card_h = int(card_w), int(card_h)
        grid_w, grid_h = COLUMNS * card_w + (COLUMNS - 1) * gap, ROWS * card_h + (ROWS - 1) * gap
        gx, gy = round((x0 + x1 - grid_w) / 2), round(y0 + (height - grid_h) / 2)
        cells = [(gx + (index % COLUMNS) * (card_w + gap), gy + (index // COLUMNS) * (card_h + gap))
                 for index in range(COLUMNS * ROWS)]
        return {"cells": cells, "card_w": card_w, "card_h": card_h}

    # ── pieces ────────────────────────────────────────────────────────────
    def _draw_grid(self, canvas, view, layout):
        draw = ImageDraw.Draw(canvas)
        w, h = layout["card_w"], layout["card_h"]
        answer = view["phase"] == "answer"
        pair = set(view.get("pair") or ()) if answer else set()
        fresh = set(view.get("fresh") or ())
        for card, (x, y) in zip(view["grid"], layout["cells"]):
            if card["id"] in pair:
                self._frame(draw, x, y, w, h, FOUND_GREEN)
            self._card(canvas, x, y, w, h, card=card, caption=card["title"], wrap=2, thick=card["id"] in pair,
                       tag="NEW" if card["id"] in fresh else None)
            self.hitboxes.append(((x, y, x + w, y + h), card))
        if answer:      # the rest steps back around the pair
            layer = Image.new("RGBA", canvas.size)
            layer_draw = ImageDraw.Draw(layer)
            for card, (x, y) in zip(view["grid"], layout["cells"]):
                if card["id"] not in pair:
                    layer_draw.rectangle((x, y, x + w - 1, y + h - 1), fill=(0, 0, 0, 140))
            canvas.alpha_composite(layer)

    def _strip_slots(self, view):
        """Each player's token in the strip under the grid: [(name, done, rect)]."""
        ballots = [{"name": player["name"], "voted": player["giver"] or player["picked"] == PICKS}
                   for player in view["players"]]
        return self._ballot_layout(ballots)

    def _draw_strip(self, canvas, view, slots, flying=()):
        """The players: the Clue Giver's token framed in gold, the rest filled in once they've picked both
        (the ones whose picks are flying are drawn by the flight)."""
        draw = ImageDraw.Draw(canvas)
        giver = view.get("giver")
        for name, done, rect in slots:
            if name in flying:
                continue
            if name == giver:
                self._token_chip(draw, rect, name, name, edge=GIVER_GOLD)
            elif done and view["phase"] == "guess":
                self._token_chip(draw, rect, name, name)
            else:
                self._draw_waiting_token(draw, rect, name)

    def _pick_spot(self, layout, cell, index):
        """Where the index-th pick on a card sits: small squares in rows across the top of its cover."""
        x, y = cell
        w = layout["card_w"]
        size = max(12, round(w * .17))
        gap = max(2, round(size * .12))
        inset = max(3, self.border * 2)
        per_row = max(1, (w - 2 * inset + gap) // (size + gap))
        row, column = divmod(index, per_row)
        left = x + inset + column * (size + gap)
        top = y + inset + row * (size + gap)
        return left, top, left + size, top + size

    def _draw_string(self, canvas, layout, cells, progress):
        """The red string of fate: just its pin on the first anime of the pair, then, as the second is shown,
        drawing itself across to it."""
        w, h = layout["card_w"], layout["card_h"]
        anchors = [(x + w / 2, y + h * .42) for x, y in cells]
        if len(anchors) == 2:
            start, end = anchors
            dx, dy = end[0] - start[0], end[1] - start[1]
            length = math.hypot(dx, dy) or 1
            nx, ny = -dy / length, dx / length          # sag below the line (or to the right of an upright one)
            if ny < 0 or (ny == 0 and nx < 0):
                nx, ny = -nx, -ny
            sag = min(h * .35, length * .22)
            control = ((start[0] + end[0]) / 2 + nx * sag, (start[1] + end[1]) / 2 + ny * sag)
            steps = 60
            points = [tuple((1 - t) ** 2 * a + 2 * (1 - t) * t * c + t ** 2 * b for a, c, b in zip(start, control, end))
                      for t in (i / steps for i in range(steps + 1))]
            shown = points[:max(2, round(steps * progress) + 1)]
            layer = Image.new("RGBA", canvas.size)
            draw = ImageDraw.Draw(layer)
            draw.line(shown, fill=STRING_INK, width=max(5, round(w * .07)), joint="curve")
            draw.line(shown, fill=STRING_RED, width=max(3, round(w * .042)), joint="curve")
            glow = Image.new("RGBA", canvas.size, (255, 90, 110, 0))
            glow.putalpha(layer.getchannel("A").filter(ImageFilter.GaussianBlur(max(3, w * .05))).point(lambda a: a * .8))
            canvas.alpha_composite(glow)
            canvas.alpha_composite(layer)
        draw = ImageDraw.Draw(canvas)
        radius = max(5, round(w * .055))
        for x, y in anchors[:1] + (anchors[1:] if progress >= 1 else []):
            draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=PIN_GOLD, outline=STRING_INK,
                         width=max(2, radius // 3))

    # ── the round ─────────────────────────────────────────────────────────
    def _draw_round(self, canvas, view, area, since):
        layout = self._layout(area)
        self._draw_grid(canvas, view, layout)
        phase = view["phase"]
        slots = self._strip_slots(view) if phase in ("clue", "guess", "reveal") else []
        if phase in ("clue", "guess"):
            self._draw_strip(canvas, view, slots)
            return
        if phase == "answer" and view.get("pair"):      # the pair so far, in the order it's shown
            cell_of = {card["id"]: cell for card, cell in zip(view["grid"], layout["cells"])}
            cells = [cell_of[card] for card in view["pair"] if card in cell_of]
            self._draw_string(canvas, layout, cells, min(1.0, since / STRING_TIME))
        self._draw_picks(canvas, view, layout, slots, since if phase == "reveal" else None)

    def _draw_picks(self, canvas, view, layout, slots, since):
        """Each pick as a token in the guesser's colours on the card they picked: flying up from their place in
        the strip at the reveal, then staying on the card."""
        cell_of = {card["id"]: cell for card, cell in zip(view["grid"], layout["cells"])}
        start_of = {name: rect for name, _done, rect in slots}
        landed, flights = {}, []
        for entry in view.get("picks") or []:
            for card in entry["cards"]:
                if card in cell_of:
                    index = landed.get(card, 0)
                    landed[card] = index + 1
                    flights.append((entry["name"], start_of.get(entry["name"]), self._pick_spot(layout, cell_of[card],
                                                                                                index)))
        if since is None:
            draw = ImageDraw.Draw(canvas)
            for name, _start, end in flights:
                self._token_chip(draw, end, name, name[:1])
            return
        self._draw_strip(canvas, view, slots, flying={name for name, _start, _end in flights})
        draw = ImageDraw.Draw(canvas)
        self.tokens_end = token_flight(len(flights))
        step = token_step(len(flights))
        for index, (name, start, end) in enumerate(flights):
            move = _smooth((since - TOKEN_WAIT - index * step) / TOKEN_MOVE_TIME) if start else 1.0
            rect = tuple(a + (b - a) * move for a, b in zip(start, end)) if start else end
            self._token_chip(draw, rect, name, name if move < .5 else name[:1])
