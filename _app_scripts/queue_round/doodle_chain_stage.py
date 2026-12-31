"""Doodle Chain board on the mpv window.

While the chains go round, the screen shows how far everyone has got and nothing of what's in them: a row for each
player, a mark for each of their steps (filled once done, picked out while they're on it), and what they're doing
and for how long, or who they're waiting for, so a player falling behind is plain to see.

Then the reveal, a chain at a time: its trail along the top (the anime it started from, then each step small, a
check or a cross on each guess) and the step showing now, large, under it. A drawing replays in a couple of seconds;
a guess shows beside the drawing it was made from, with its check or cross. The chain ends on the anime it started
from and its last guess side by side. The foot of the screen is kept for the anime's info popup, as its theme plays
(the session changes the theme whenever a guess gets another anime), so whose chain it is and the step go in the
header. Then the final standings.
"""

import math

from PIL import Image, ImageDraw

from _app_scripts.queue_round import party_lobby
from _app_scripts.queue_round.doodle_chain_game import GUESS_SUSPENSE, REPLAY_SECONDS, TIER_NAMES
from _app_scripts.queue_round.fan_art_stage import RULES_DOODLE
from _app_scripts.queue_round.party_stage import (
    CARD_ASPECT, RECAP_DONE, TICK_GREEN, WHITE, PartyStage, _fit, _font, _panel_colors, _smooth, _width,
)
from _app_scripts.queue_round.sketch_stage import SUPERSAMPLE, Sketch, draw_paper


HEADER = "Doodle Chain"
INFO = "Doodle Chain Info"
TURN = "Doodle Chain Turn"
POPUP_SHARE = 0.17          # of the screen's height kept under the reveal for the anime's info popup
WRONG = (235, 80, 80, 255)
GOLD = (255, 196, 40, 255)
POP_GROW = 0.2              # a guess card grows to full size this long
STEPS_PER_SECOND = 15       # repaints a second while a drawing replays or a card grows
TRAIL_SHARE = 0.24          # of the reveal's height for the trail along the top (a little more at a chain's end)
END_TRAIL_SHARE = 0.28
LAG_SECONDS = 90            # a step taking longer than this is picked out on the progress board


def points_text(points):
    return f"{points} PT" if points == 1 else f"{points} PTS"


def clock_text(seconds):
    return f"{seconds // 60}:{seconds % 60:02d}"


def header_text(view):
    phase = view["phase"]
    if phase == "play":
        return "PASS IT ON"
    if phase == "reveal" and view.get("reveal"):
        reveal = view["reveal"]
        if reveal.get("intro"):
            return f"CHAIN {reveal['chain_number']} OF {reveal['chains']}"
        name = f"{reveal['starter'].upper()}'S CHAIN"
        if 1 <= reveal["position"] <= reveal["length"]:
            return f"{name} · STEP {reveal['position']}/{reveal['length']}"
        return name
    return "FINAL STANDINGS" if phase == "finished" else "DOODLE CHAIN"


def info_text(view, join_url=""):
    if view["paused"] and view["phase"] not in ("finished", "lobby"):
        return "PAUSED"
    phase = view["phase"]
    missing = view["min_players"] - view["active_players"]
    need = f"NEED {missing} MORE PLAYER{'S' if missing > 1 else ''}" if missing > 0 else None
    if phase == "lobby":
        return f"JOIN: {join_url}" if join_url else need or "JOIN ON THE PLAYER PAGE"
    if phase == "play":
        return f"DRAW AND GUESS ON THE PLAYER PAGE · {view.get('done_count', 0)}/{view.get('players_in', 0)} DONE"
    return None     # the reveal keeps the foot of the screen for the info popup


class Replay:
    """A drawing drawing itself in over REPLAY_SECONDS, however long it took: painted at twice the size it shows."""

    def __init__(self):
        self.key = None
        self.layer = None
        self.painted = 0

    def frame(self, key, strokes, side, share):
        size = side * SUPERSAMPLE
        count = len(strokes)
        due = min(count, share * count)
        whole = math.floor(due)
        if key != self.key or self.layer is None or self.layer.width != size or whole < self.painted:
            self.key, self.layer, self.painted = key, Image.new("RGB", (size, size), (255, 255, 255)), 0
        while self.painted < whole:
            Sketch._paint(self.layer, strokes[self.painted])
            self.painted += 1
        if whole < count and due > whole:
            page = self.layer.copy()
            Sketch._paint(page, strokes[whole], due - whole)
            return page.reduce(SUPERSAMPLE)
        return self.layer.reduce(SUPERSAMPLE)


class Stage(PartyStage):
    HEADER, INFO, TURN = HEADER, INFO, TURN
    SOUNDS = ("clue", "card_up", "right", "tada")

    def __init__(self, player):
        super().__init__(player)
        self.now = 0.0
        self.sketches = {}          # (step uid, side) -> Sketch, for drawings shown whole
        self.replay = Replay()
        self.seen = None            # (game, where the reveal is): what the board last showed...
        self.moved_at = 0.0         # ...and when it moved there
        self.rules_sketch = Sketch()

    def render(self, view, now, revision):
        self.now = now
        super().render(view, now, revision)

    def header_text(self, view):
        return header_text(view)

    def info_text(self, view):
        return info_text(view, self.join_url)

    def turn_text(self, view):
        return None

    def _reserved_bottom(self, view, h):
        return round(h * POPUP_SHARE) if view["phase"] == "reveal" else 0

    def _cover_cards(self, view):
        if view["phase"] == "lobby":
            samples = view.get("rules_samples") or {}
            return [card for card in (samples.get("start"), samples.get("wrong")) if card]
        reveal = view.get("reveal") if view["phase"] == "reveal" else None
        if not reveal:
            return []
        cards = [reveal["start"]] + [step["card"] for step in reveal["steps"] if step["kind"] == "guess"]
        return cards + ([reveal["last"]] if reveal.get("last") else [])

    def _moved(self, view):
        """Seconds since the reveal last moved (a drawing replays, a card grows, from then)."""
        key = (view["game"], view.get("reveal_at"))
        if key != self.seen:
            self.seen = key
            self.moved_at = self.now
        return self.now - self.moved_at

    def _animation(self, view, since):
        phase = view["phase"]
        if phase == "play":
            return tuple((row["since"], row["doing"], row["waiting"], row["away"], row["done"])
                         for row in view.get("progress") or ())
        if phase == "reveal" and view.get("reveal"):
            elapsed = self._moved(view)
            reveal = view["reveal"]
            step = reveal["steps"][-1] if reveal["steps"] and 1 <= reveal["position"] <= reveal["length"] else None
            moving = REPLAY_SECONDS if step and step["kind"] == "draw" else POP_GROW
            if step and step["kind"] == "guess" and not view.get("reveal_back"):
                moving = GUESS_SUSPENSE + POP_GROW      # face down ("Ben guessed…"), then it turns over
            return view.get("reveal_at"), int(min(elapsed, moving + .1) * STEPS_PER_SECOND)
        if phase == "finished":
            return int(min(since, RECAP_DONE) * 15)
        return ()

    def _draw(self, canvas, view, area, since):
        phase = view["phase"]
        if phase == "lobby":
            self._draw_lobby(canvas, view, area)
        elif phase == "play":
            self._draw_progress(canvas, view, area)
        elif phase == "reveal" and view.get("reveal"):
            self.frame_sound = self._latest_sound(view)
            self._draw_reveal(canvas, view, area)
        elif phase == "finished":
            self._draw_table(canvas, view, area, min(since, RECAP_DONE))

    def _latest_sound(self, view):
        """A card turning up for the anime a chain starts from and for a wrong guess, bells for a right one, and a
        flourish at a chain's end. A drawing replays quietly, and so does a step gone back to."""
        if view.get("reveal_back"):
            return None
        reveal = view["reveal"]
        at = view.get("reveal_at")
        if reveal.get("intro"):
            return "clue", at       # a soft flick as the chain's banner comes in
        if reveal["position"] == 0:
            return "card_up", at
        if reveal["end"]:
            return "tada", at
        step = reveal["steps"][-1]
        if step["kind"] == "guess":
            if self._held(view):
                return None         # face down still: the sound is for when it turns over
            return ("right" if step["right"] else "card_up"), at
        return None

    # ── the lobby ─────────────────────────────────────────────────────────
    def lobby_rules(self, view):
        """How to play in three pictures: the six to pick from, a chain going round, and a chain shown."""
        samples = view.get("rules_samples") or {}
        if not samples:
            return None
        points = view["scoring"]["points"]
        pick = "Everyone **starts a chain** by picking an anime."
        if view.get("custom"):
            pick += " Or **search** for any anime."
        return party_lobby.Rules(
            goal="**Draw** what you're passed and **guess** what you're passed, so the chains get where they started.",
            steps=((pick, lambda canvas, box: self._rules_offers(canvas, box, samples)),
                   ("Each chain goes **round the table**: **draw** the anime you're passed, or **guess** the drawing "
                    "you're passed. **No writing** the title!",
                    lambda canvas, box: self._rules_chain(canvas, box, samples)),
                   ("Each player takes turns **revealing their chain**.",
                    lambda canvas, box: self._rules_reveal(canvas, box, samples))),
            scoring=(("pts", points, "**Each guess that gets what was drawn**, for the artist and the guesser"),),
            ending="Ends once **every chain** has been shown.")

    def _rules_offers(self, canvas, box, samples):
        """The six choices as the player page shows them, two columns of three, the picked one in gold."""
        x0, y0, x1, y1 = box
        k = party_lobby.scale(self)
        draw = ImageDraw.Draw(canvas)
        gap = round(10 * k)
        width = min(x1 - x0 - round(12 * k), round(560 * k))
        column = (width - gap) // 2
        row_h = min(round(70 * k), (y1 - y0 - 2 * gap - round(8 * k)) // 3)
        left = round((x0 + x1 - width) / 2)
        top = round(y0 + (y1 - y0 - 3 * row_h - 2 * gap) / 2)
        labels = [TIER_NAMES[0]] * 3 + [TIER_NAMES[1]] * 2 + [TIER_NAMES[2]]
        for index, (title, label) in enumerate(zip(samples["offers"], labels)):
            col, row = divmod(index, 3)
            x, y = left + col * (column + gap), top + row * (row_h + gap)
            party_lobby.button(self, draw, (x, y, x + column, y + row_h), title, label)
            if index == samples["picked"]:
                self._frame(draw, x, y, column, row_h, party_lobby.PICKED)

    def _rules_chain(self, canvas, box, samples):
        """The pick's title, its drawing, a guess: each passed on to the next player."""
        x0, y0, x1, y1 = box
        k = party_lobby.scale(self)
        draw = ImageDraw.Draw(canvas)
        names = party_lobby.SAMPLE_NAMES
        px = round(22 * k)
        band = round(px * 1.6)
        side = min(y1 - y0 - band, round((x1 - x0 - 2 * round(10 * k)) / (1.05 + 1 + CARD_ASPECT + 2 * .28)))
        card_h = side
        card_w = round(card_h * CARD_ASPECT)
        gap = round(side * .28)
        title_w = round(side * 1.05)
        total = title_w + side + card_w + 2 * gap
        left = round((x0 + x1 - total) / 2)
        top = round(y0 + (y1 - y0 - side - band) / 2)
        party_lobby.button(self, draw, (left, top + side // 3, left + title_w, top + side * 2 // 3), samples["start"]["title"])
        party_lobby.centred_chip(self, draw, left + title_w / 2, top + side + band / 2, names[0], px)
        x = left + title_w + gap
        draw_paper(self, canvas, self.rules_sketch, ("rules", side), RULES_DOODLE, (x, top, side), 0, live=False)
        party_lobby.centred_chip(self, draw, x + side / 2, top + side + band / 2, names[1], px)
        party_lobby.arrow(draw, (left + title_w + gap * .15, top + side / 2), (x - gap * .15, top + side / 2),
                          width=max(3, round(4 * k)), head=round(14 * k))
        cx = x + side + gap
        party_lobby.arrow(draw, (x + side + gap * .15, top + side / 2), (cx - gap * .15, top + side / 2),
                          width=max(3, round(4 * k)), head=round(14 * k))
        self._card(canvas, cx, top, card_w, card_h, card=samples["start"], caption=samples["start"]["title"], wrap=2)
        party_lobby.centred_chip(self, draw, cx + card_w / 2, top + side + band / 2, names[2], px)

    def _rules_reveal(self, canvas, box, samples):
        """A chain shown: where it started and where it ended, a check on a right guess, a cross on a wrong one."""
        x0, y0, x1, y1 = box
        k = party_lobby.scale(self)
        draw = ImageDraw.Draw(canvas)
        card_h = y1 - y0 - round(8 * k)
        card_w = round(card_h * CARD_ASPECT)
        gap = round(card_w * .7)
        left = round((x0 + x1 - 2 * card_w - gap) / 2)
        top = round(y0 + (y1 - y0 - card_h) / 2)
        for index, (card, right) in enumerate(((samples["start"], True), (samples["wrong"], False))):
            x = left + index * (card_w + gap)
            self._card(canvas, x, top, card_w, card_h, card=card, caption=card["title"], wrap=2)
            size = round(card_w * .26)
            self._mark(draw, right, x + card_w - size - self.border * 2, top + self.border * 2, size)
        party_lobby.arrow(draw, (left + card_w + gap * .2, top + card_h / 2), (left + card_w + gap * .8, top + card_h / 2),
                          width=max(3, round(4 * k)), head=round(14 * k))

    # ── pieces ────────────────────────────────────────────────────────────
    def _mark(self, draw, right, left, top, size):
        """A check or a cross box with a black edge, so it reads on any backdrop."""
        edge = max(2, self.border)
        draw.rectangle((left - edge, top - edge, left + size + edge, top + size + edge), fill=(0, 0, 0, 255))
        if right:
            self._tick(draw, left, top, size)
            return
        draw.rectangle((left, top, left + size, top + size), fill=WRONG)
        inset, width = size * .28, max(2, round(size * .13))
        draw.line((left + inset, top + inset, left + size - inset, top + size - inset), fill=(0, 0, 0, 255), width=width)
        draw.line((left + inset, top + size - inset, left + size - inset, top + inset), fill=(0, 0, 0, 255), width=width)

    def _paper(self, canvas, strokes, x, y, side, uid):
        sketch = self.sketches.get((uid, side))
        if sketch is None:
            if len(self.sketches) > 60:
                self.sketches.clear()
            sketch = self.sketches[(uid, side)] = Sketch()
        draw_paper(self, canvas, sketch, (uid, side), strokes, (x, y, side), 0, live=False)

    def _byline(self, draw, cx, top, label, name, px, after=False, *, points=0, width=None):
        """A label ("DRAWN BY") and a name chip, centred under a tile; after puts the label after the name ("BEN
        GUESSED…")."""
        label_font, name_font = _font(round(px * .7)), _font(px)
        gap = round(px * .4)
        pad = 2 * round(px * .45)
        score = f"+{points}" if points else ""
        score_w = round(_width(name_font, score)) + pad if score else 0
        badge_w = score_w + gap if score else 0
        label_w = round(_width(label_font, label)) + gap
        shown = name
        if width is not None:
            shown = _fit(name, px, px, width - label_w - badge_w - pad)[1] or "…"
        chip_w = round(_width(name_font, shown)) + pad
        total_w = label_w + chip_w + badge_w
        x = round(cx - total_w / 2)
        mid = top + px * .7
        label_x = x + chip_w + gap if after else x
        draw.text((label_x, mid), label, font=label_font, fill=(255, 255, 255, 235), anchor="lm",
                  stroke_width=max(1, px // 12), stroke_fill=(0, 0, 0, 210))
        self._name_chip(draw, x if after else x + label_w, mid, name, name_font, label=shown)
        if score:
            score_x = x + total_w - score_w
            half = px * .62
            draw.rectangle((score_x, round(mid - half), score_x + score_w, round(mid + half)), fill=TICK_GREEN)
            draw.text((score_x + score_w / 2, mid), score, font=name_font, fill=(0, 0, 0, 255), anchor="mm")

    # ── the chains going round ────────────────────────────────────────────
    def _draw_progress(self, canvas, view, area):
        """A row per player: their name, a mark for each step (a diamond for the pick, a square for a drawing, a
        circle for a guess), and what they're doing or waiting for."""
        rows = view.get("progress") or []
        if not rows:
            return
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = area
        fill, ink = _panel_colors()
        faint = (*ink[:3], 120)
        width = x1 - x0
        legend_h = self.fs(30)
        row_h = min(self.fs(64), (y1 - y0 - legend_h * 2) // max(1, len(rows)))
        pad = round(row_h * .3)
        panel_h = row_h * len(rows) + 2 * pad + legend_h
        top = y0 + (y1 - y0 - panel_h) // 2
        draw.rectangle((x0, top, x1, top + panel_h), fill=fill)
        px = max(10, round(row_h * .42))
        font = _font(px)
        name_w = min(round(width * .24), max(round(_width(font, row["name"])) for row in rows) + 2 * round(px * .45))
        status_w = round(width * .26)
        marks = max(len(row["marks"]) for row in rows)
        mark_x0 = x0 + pad + name_w + pad
        mark_x1 = x1 - pad - status_w - pad
        size = min(round(row_h * .52), (mark_x1 - mark_x0) * 2 // max(1, 3 * marks - 1))
        step = round(size * 1.5)
        mark_x0 = round((mark_x0 + mark_x1 - (step * (marks - 1) + size)) / 2)
        link = max(2, round(size * .14))
        for number, row in enumerate(rows):
            mid = top + pad + number * row_h + row_h / 2
            self._name_chip(draw, x0 + pad, mid, row["name"], font, width=name_w)
            for index, (mark, after) in enumerate(zip(row["marks"], row["marks"][1:])):   # the links between them
                done = mark["state"] == "done" and after["state"] in ("done", "now")
                x = mark_x0 + index * step + size / 2
                draw.line((x, mid, x + step, mid), fill=ink if done else (*ink[:3], 70), width=link)
            for index, mark in enumerate(row["marks"]):
                self._progress_mark(draw, mark_x0 + index * step, mid - size / 2, size, mark, ink, faint)
            status, color = self._status(row)
            if color:       # on a colour of its own, so it reads whatever the panel's colours
                box_h = round(px * 1.25)
                box = (x1 - pad - status_w, round(mid - box_h / 2), x1 - pad, round(mid + box_h / 2))
                tag_w = self._tag(None, status, box, color)
                self._tag(draw, status, (box[2] - tag_w, box[1], box[2], box[3]), color)
            else:
                status_font, status = _fit(status, px, 9, status_w)
                draw.text((x1 - pad, mid), status, font=status_font, fill=ink, anchor="rm")
        legend_y = top + panel_h - pad - legend_h / 2
        legend_font = _font(round(legend_h * .62))
        x = x0 + pad
        size = round(legend_h * .55)
        for kind, label in (("pick", "PICK"), ("draw", "DRAW"), ("guess", "GUESS")):
            self._progress_mark(draw, x, legend_y - size / 2, size, {"kind": kind, "state": "done"}, ink, faint)
            x += size + round(size * .5)
            draw.text((x, legend_y), label, font=legend_font, fill=faint, anchor="lm")
            x += round(_width(legend_font, label)) + size * 2

    def _status(self, row):
        """What a player's doing, for the right of their row: (text, colour or None for the panel's ink)."""
        if row["done"]:
            return "ALL DONE", TICK_GREEN
        if row["doing"]:
            verb = {"pick": "PICKING", "draw": "DRAWING", "guess": "GUESSING"}[row["doing"]]
            if row["away"]:
                return f"{verb} · AWAY", WRONG
            late = (row["since"] or 0) >= LAG_SECONDS
            return f"{verb} · {clock_text(row['since'] or 0)}", (GOLD if late else None)
        if row["waiting"]:
            return f"WAITING FOR {row['waiting'].upper()}", None
        return "WAITING", None

    def _progress_mark(self, draw, x, y, size, mark, ink, faint):
        state, kind = mark["state"], mark["kind"]
        box = (round(x), round(y), round(x + size), round(y + size))
        width = max(2, round(size * .12))
        if state in ("done", "now"):
            color, outline = ink, None
        elif state in ("skipped", "gone"):
            color, outline = _panel_colors()[0], (*ink[:3], 60)
        else:       # filled with the panel, so the links behind don't show through
            color, outline = _panel_colors()[0], faint
        if state == "now":      # the step they're on: picked out in gold, with a dark edge
            edge = max(2, round(size * .16))
            grown = (box[0] - edge, box[1] - edge, box[2] + edge, box[3] + edge)
            self._shape(draw, kind, grown, (0, 0, 0, 255), None, 0)
            color = GOLD
        self._shape(draw, kind, box, color, outline, width)
        if state in ("skipped", "gone"):
            draw.line((box[0], box[3], box[2], box[1]), fill=(*ink[:3], 90), width=width)

    @staticmethod
    def _shape(draw, kind, box, fill, outline, width):
        x0, y0, x1, y1 = box
        if kind == "pick":
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            points = [(cx, y0), (x1, cy), (cx, y1), (x0, cy)]
            draw.polygon(points, fill=fill, outline=outline, width=width if outline else 0)
        elif kind == "draw":
            draw.rectangle(box, fill=fill, outline=outline, width=width if outline else 0)
        else:
            draw.ellipse(box, fill=fill, outline=outline, width=width if outline else 0)

    # ── the reveal ────────────────────────────────────────────────────────
    def _draw_reveal(self, canvas, view, area):
        x0, y0, x1, y1 = area
        reveal = view["reveal"]
        height = y1 - y0
        trail_h = round(height * (END_TRAIL_SHARE if reveal["end"] else TRAIL_SHARE))
        gap = round(height * .05)
        if reveal.get("intro"):         # the chain's banner, before anything of it shows
            self._intro(canvas, reveal, area)
            return
        if reveal["position"] == 0:     # the opening card, on its own: no trail yet
            self._starting(canvas, reveal, (x0, y0 + gap, x1, y1 - gap))
            return
        self._trail(canvas, reveal, (x0, y0, x1, y0 + trail_h))
        main = (x0, y0 + trail_h + gap, x1, y1)
        if reveal["end"]:
            self._ending(canvas, reveal, main)
        else:
            self._step(canvas, view, reveal, main)

    def _intro(self, canvas, reveal, box):
        """A chain's banner: whose chain it is, who it went round, how long it is, and who starts it."""
        x0, y0, x1, y1 = box
        draw = ImageDraw.Draw(canvas)
        fill, ink = _panel_colors()
        faint = (*ink[:3], 170)
        width, height = x1 - x0, y1 - y0
        grow = self._grow()
        panel_w, panel_h = round(width * .86), round(height * .72)
        left = round((x0 + x1 - panel_w) / 2)
        top = round(y0 + (height - panel_h) / 2 + (1 - grow) * height * .06)    # it slides up into place
        draw.rectangle((left, top, left + panel_w, top + panel_h), fill=fill)
        edge = max(3, self.border * 2)
        draw.rectangle((left, top, left + panel_w, top + edge), fill=GOLD)
        cx = left + panel_w / 2
        kicker = _font(round(panel_h * .065))
        draw.text((cx, top + panel_h * .14), "UP NEXT", font=kicker, fill=faint, anchor="mm")
        # the starter's name on their colours, then 'S CHAIN
        px = round(panel_h * .15)
        name_font = _font(px)
        name = reveal["starter"]
        name_font, name = _fit(name, px, round(px * .5), panel_w * .55)
        tail_font = _font(name_font.size)
        chip_w = round(_width(name_font, name)) + 2 * round(name_font.size * .45)
        tail = "'S CHAIN"
        tail_w = round(_width(tail_font, tail)) + round(name_font.size * .12)
        x = round(cx - (chip_w + tail_w) / 2)
        mid = top + panel_h * .36
        self._name_chip(draw, x, mid, name, name_font)
        draw.text((x + chip_w + round(name_font.size * .12), mid), tail, font=tail_font, fill=ink, anchor="lm")
        # who it went round, in order
        players = reveal.get("players") or [reveal["starter"]]
        chip_px = round(panel_h * .07)
        gap = round(chip_px * 1.6)
        while True:
            font = _font(chip_px)
            widths = [min(round(_width(font, player)) + 2 * round(chip_px * .45), round(panel_w * .3)) for player in players]
            total = sum(widths) + gap * (len(players) - 1)
            if total <= panel_w * .92 or chip_px <= 10:
                break
            chip_px -= 1
            gap = round(chip_px * 1.6)
        x = round(cx - total / 2)
        row = top + panel_h * .6
        for number, (player, chip_w) in enumerate(zip(players, widths)):
            self._name_chip(draw, x, row, player, font, width=chip_w)
            if number + 1 < len(players):
                party_lobby.arrow(draw, (x + chip_w + gap * .2, row), (x + chip_w + gap * .8, row),
                                  width=max(2, chip_px // 6), head=max(6, round(chip_px * .5)))
            x += chip_w + gap
        steps, drawings = reveal["length"], reveal["drawings"]
        facts = f"{steps} STEP{'S' if steps != 1 else ''} · {drawings} DRAWING{'S' if drawings != 1 else ''}"
        draw.text((cx, top + panel_h * .76), facts, font=_font(round(panel_h * .06)), fill=faint, anchor="mm")
        prompt = f"{reveal['starter'].upper()} STARTS IT"
        font, prompt = _fit(prompt, round(panel_h * .065), 10, panel_w * .9)
        draw.text((cx, top + panel_h * .89), prompt, font=font, fill=ink, anchor="mm")

    def _trail(self, canvas, reveal, box):
        """The chain so far, small along the top: the anime it started from, then each step shown, with names."""
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = box
        steps = reveal["steps"] if reveal["end"] or reveal["position"] == 0 else reveal["steps"][:-1]
        if not reveal["end"] and reveal["position"] > 1 and reveal["steps"][-1]["kind"] == "guess":
            steps = reveal["steps"][:-2]        # the drawing a guess was made from shows large, beside it
        items = [("start", reveal["start"])] + [(step["kind"], step) for step in steps]
        gap = max(6, round((y1 - y0) * .06))
        band = round((y1 - y0) * .2)
        tile_h = y1 - y0 - band
        def widths(h):
            return [h if kind == "draw" else round(h * CARD_ASPECT) for kind, _item in items]
        while tile_h > 20 and sum(widths(tile_h)) + gap * (len(items) - 1) > x1 - x0:
            tile_h -= 2
        sizes = widths(tile_h)
        total = sum(sizes) + gap * (len(items) - 1)
        x = round((x0 + x1 - total) / 2)
        px = max(10, round(band * .5))
        for (kind, item), w in zip(items, sizes):
            if kind == "draw":
                self._paper(canvas, item["strokes"], x + self.border, y0 + self.border, w - 2 * self.border, item["uid"])
                name = item["name"]
            else:
                card = item if kind == "start" else item["card"]
                self._card(canvas, x, y0, w, tile_h, card=card, caption=card["title"], wrap=2)
                self.hitboxes.append(((x, y0, x + w, y0 + tile_h), card))
                if kind == "guess":
                    size = round(w * .26)
                    self._mark(draw, item["right"], x + w - size - self.border * 2, y0 + self.border * 2, size)
                    name = item["name"]
                else:
                    self._tag(draw, "START", (x + self.border, y0 + self.border, x + w, y0 + self.border + round(w * .18)),
                              (255, 255, 255, 240))
                    name = reveal["starter"]
            font = _font(px)
            name_w = min(w, round(_width(font, name)) + 2 * round(px * .45))
            self._name_chip(draw, round(x + (w - name_w) / 2), y0 + tile_h + band * .55, name, font, width=w)
            x += w + gap

    def _starting(self, canvas, reveal, box):
        """The anime the chain starts from, large, with who picked it."""
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = box
        px = max(12, round((y1 - y0) * .05))
        card_h = y1 - y0 - round(px * 2.2)
        card_w = round(card_h * CARD_ASPECT)
        x = round((x0 + x1 - card_w) / 2)
        grow = self._grow()
        self._grown_card(canvas, reveal["start"], x, y0, card_w, card_h, grow, GOLD)
        self._byline(draw, x + card_w / 2, y0 + card_h + round(px * .4), "PICKED BY", reveal["starter"], px)

    def _grow(self, delay=0.0):
        return _smooth((self.now - self.moved_at - delay) / POP_GROW)

    def _held(self, view):
        """The guess showing is still face down (not when the reveal went back to it)."""
        return not view.get("reveal_back") and self.now - self.moved_at < GUESS_SUSPENSE

    def _grown_card(self, canvas, card, x, y, w, h, grow, frame=None):
        """A card growing in from a little smaller, centred where it ends up."""
        scale = .85 + .15 * grow
        gw, gh = max(8, round(w * scale)), max(8, round(h * scale))
        gx, gy = x + (w - gw) // 2, y + (h - gh) // 2
        draw = ImageDraw.Draw(canvas)
        if frame and grow >= 1:
            self._frame(draw, gx, gy, gw, gh, frame)
        self._card(canvas, gx, gy, gw, gh, card=card, caption=card["title"], thick=True, wrap=2, fast=grow < 1)
        if grow >= 1:
            self.hitboxes.append(((gx, gy, gx + gw, gy + gh), card))
        return gx, gy, gw, gh

    def _step(self, canvas, view, reveal, box):
        """The step showing now: a drawing replaying, or a guess beside the drawing it was made from."""
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = box
        step = reveal["steps"][-1]
        guess = step if step["kind"] == "guess" else None
        drawing = reveal["steps"][-2] if guess else step
        px = max(12, round((y1 - y0) * .05))
        side = y1 - y0 - round(px * 2.2)
        card_w = round(side * CARD_ASPECT)
        gap = round(side * .12)
        total = side + (gap + card_w if guess else 0)
        left = round((x0 + x1 - total) / 2)
        held = guess is not None and self._held(view)
        grow = self._grow(0.0 if view.get("reveal_back") else GUESS_SUSPENSE) if guess and not held else 0
        points = guess.get("points", 0) if guess and grow >= 1 else 0
        byline_w = round((side + card_w) / 2 + gap * .8) if guess else None
        byline_y = y0 + side + round(px * .4)
        if guess:
            self._paper(canvas, drawing["strokes"], left, y0, side, drawing["uid"])
        else:
            self._replay(canvas, drawing, left, y0, side)
        self._byline(draw, left + side / 2, byline_y, "DRAWN BY", drawing["name"], px, points=points, width=byline_w)
        if not guess:
            return
        cx = left + side + gap
        mid = y0 + side / 2
        draw.polygon([(cx - gap * .75, mid - gap * .22), (cx - gap * .25, mid), (cx - gap * .75, mid + gap * .22)],
                     fill=(255, 255, 255, 235), outline=(0, 0, 0, 200))
        if held:                    # face down: "Ben guessed…", the dots ticking on
            self._card(canvas, cx, y0, card_w, side, face_down=True, thick=True)
            dots = "." * (1 + int((self.now - self.moved_at) / .35) % 3)
            self._byline(draw, cx + card_w / 2, byline_y, "GUESSED" + dots.ljust(3), guess["name"], px,
                         after=True, width=byline_w)
            return
        gx, gy, gw, _gh = self._grown_card(canvas, guess["card"], cx, y0, card_w, side, grow)
        if grow >= 1:
            size = round(gw * .2)
            self._mark(draw, guess["right"], gx + gw - size - self.border * 3, gy + self.border * 3, size)
        self._byline(draw, cx + card_w / 2, byline_y, "GUESSED BY", guess["name"], px, points=points, width=byline_w)

    def _replay(self, canvas, drawing, x, y, side):
        """A drawing drawing itself in, REPLAY_SECONDS from when it came up."""
        border = self.border
        draw = ImageDraw.Draw(canvas)
        draw.rectangle((x - border, y - border, x + side + border - 1, y + side + border - 1), fill=(0, 0, 0, 255))
        share = (self.now - self.moved_at) / REPLAY_SECONDS
        canvas.paste(self.replay.frame(drawing["uid"], drawing["strokes"], side, max(0.0, min(1.0, share))), (x, y))

    def _ending(self, canvas, reveal, box):
        """Where the chain started and where it ended, side by side."""
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = box
        px = max(12, round((y1 - y0) * .05))
        card_h = y1 - y0 - round(px * 2.2)
        card_w = round(card_h * CARD_ASPECT)
        last = reveal.get("last")
        if last is None:        # nobody guessed its first drawing: just where it started
            x = round((x0 + x1 - card_w) / 2)
            self._grown_card(canvas, reveal["start"], x, y0, card_w, card_h, self._grow(), GOLD)
            self._byline(draw, x + card_w / 2, y0 + card_h + round(px * .4), "PICKED BY", reveal["starter"], px)
            return
        gap = round(card_w * .75)
        left = round((x0 + x1 - (2 * card_w + gap)) / 2)
        same = reveal["home"]
        grow = self._grow()
        for index, (card, label, name) in enumerate(((reveal["start"], "PICKED BY", reveal["starter"]),
                                                     (last, "LAST GUESS", reveal["last_name"]))):
            x = left + index * (card_w + gap)
            self._grown_card(canvas, card, x, y0, card_w, card_h, grow if index else 1.0,
                             GOLD if index == 0 or same else WRONG)
            self._byline(draw, x + card_w / 2, y0 + card_h + round(px * .4), label, name, px)
        mid = left + card_w + gap / 2
        font = _font(round(px * .9))
        drawings = reveal["drawings"]
        lines = (f"{drawings} DRAWING{'S' if drawings != 1 else ''}", "LATER")
        for number, line in enumerate(lines):
            draw.text((mid, y0 + card_h * (.42 + .08 * number)), line, font=font, fill=WHITE, anchor="mm",
                      stroke_width=max(1, px // 10), stroke_fill=(0, 0, 0, 220))
        arrow_y = y0 + card_h * .6
        party_lobby.arrow(draw, (mid - gap * .3, arrow_y), (mid + gap * .32, arrow_y), width=max(3, px // 4),
                          head=round(px * .8))
