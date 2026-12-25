"""Higher or Lower board on the mpv window: the anime to beat on the left with its number on the cover, the
hidden one on the right, and a slim column between them, HIGHER at the top and LOWER at the bottom.

Players' tokens wait in the column (filled in once they've called it, without showing which way). At the
reveal they fly up towards HIGHER or down towards LOWER, the hidden number counts up, and that half of the
column lights green. Then the new anime slides over to become the one to beat. The bottom of the screen is
kept for the info popup of the anime on screen, whose theme plays meanwhile.
"""

from PIL import Image, ImageDraw

from _app_scripts.queue_round import party_lobby
from _app_scripts.queue_round.higher_lower_game import COUNT_UP, value_text
from _app_scripts.queue_round.party_game import TOKEN_MOVE_TIME, TOKEN_WAIT, token_flight, token_step
from _app_scripts.queue_round.party_stage import (
    CAPTION_RATIO, CARD_ASPECT, RECAP_DONE, TICK_GREEN, WHITE, PartyStage, _fit, _font, _smooth,
)


HEADER = "Higher or Lower"
INFO = "Higher or Lower Info"
TURN = "Higher or Lower Turn"
POPUP_SHARE = 0.17        # of the screen's height kept at the bottom for the info popup
SLIDE = 0.5               # the new anime sliding over to become the one to beat
COLUMN_SHARE = 0.62       # the answer column's width, as a share of a card's
RIGHT_GREEN = TICK_GREEN
MEASURE_NAMES = {"score": "MAL SCORE", "members": "MAL MEMBERS"}
RULES = (
    "One anime shows its **MAL score** (or **member count**); the next one's is hidden.",
    "Call it: is the hidden number **higher** or **lower**? You can change your call until time's up.",
    "Then the new anime becomes the one to beat. Its theme and info play while you decide.",
)


def points_text(points):
    return f"{points} PT" if points == 1 else f"{points} PTS"


def scoring_lines(scoring):
    return (
        f"Rounds of **{scoring['group']} calls**: the most right scores **+{points_text(scoring['first'])}**, "
        f"the next **+{points_text(scoring['second'])}**, then **+{points_text(scoring['third'])}**.",
        "Tied players share a place.",
    )


def header_text(view):
    phase = view["phase"]
    if phase in ("guess", "reveal") and view.get("measure"):
        return f"{MEASURE_NAMES[view['measure']]} · {view['question']}/{view['group']}"
    if phase == "recap":
        return "ROUND SCORES"
    return "FINAL STANDINGS" if phase == "finished" else "HIGHER OR LOWER"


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
    return None     # the info popup of the anime on screen has this space


class Stage(PartyStage):
    HEADER, INFO, TURN = HEADER, INFO, TURN
    RULES = RULES
    SOUNDS = ("count", "higher", "lower")

    def header_text(self, view):
        return header_text(view)

    def info_text(self, view):
        return info_text(view, self.join_url)

    def _cover_cards(self, view):
        samples = view.get("rules_samples") or {}
        return [card for card in (view.get("previous"), view.get("anchor"), view.get("challenger"),
                                  samples.get("anchor"), samples.get("challenger")) if card]

    def _reserved_bottom(self, view, h):
        return round(h * POPUP_SHARE) if view["phase"] in ("guess", "reveal") else 0

    def _animation(self, view, since):
        phase = view["phase"]
        sliding = phase == "guess" and view.get("previous") and since < SLIDE
        revealing = phase == "reveal" and since < self.tokens_end + COUNT_UP
        recap = since if phase == "recap" else RECAP_DONE
        return int(since * 20) if sliding or revealing else -1, int(recap * 15) if recap < RECAP_DONE else -1

    def _draw(self, canvas, view, area, since):
        phase = view["phase"]
        if phase == "lobby":
            self.SCORING = scoring_lines(view["scoring"])
            self._draw_lobby(canvas, view, area)
        elif phase in ("recap", "finished"):
            self._draw_table(canvas, view, area, since if phase == "recap" else RECAP_DONE)
        elif view.get("anchor") and view.get("challenger"):
            self._draw_round(canvas, view, area, since)

    # ── the lobby ─────────────────────────────────────────────────────────
    def lobby_rules(self, view):
        """How to play in three pictures: the number to beat beside a hidden one, the call, and the reveal."""
        samples = view.get("rules_samples") or {}
        if not samples:
            return None
        scoring = view["scoring"]
        names = {"score": "**MAL score**", "members": "**MAL members**"}
        measures = view.get("measures") or [samples["measure"]]
        shows = (f"One anime shows its {names[measures[0]]}." if len(measures) == 1 else
                 "One anime shows its **MAL score** or **members**.")
        return party_lobby.Rules(
            goal="Call whether each anime's number is **higher or lower** than the last one's.",
            steps=((f"{shows} The **next anime's** is **hidden**.",
                    lambda canvas, box: self._rules_round(canvas, box, samples, revealed=False)),
                   ("**Call it** on the player page: is the **next anime's** number **higher** or **lower**?",
                    lambda canvas, box: party_lobby.choices(self, canvas, box, ("HIGHER", "LOWER"), ("", ""),
                                                            ("higher", "lower").index(samples["answer"]))),
                   ("It's **revealed**, and **replaces** the first one. Then a **new anime** comes up.",
                    lambda canvas, box: self._rules_round(canvas, box, samples, revealed=True))),
            scoring=(("pts", scoring["first"], f"**Most right calls** in a round of {scoring['group']}"),
                     ("pts", scoring["second"], "**Second most**"),
                     ("pts", scoring["third"], "**Third most**")),
            ending=party_lobby.game_end(view))

    def _rules_round(self, canvas, box, samples, revealed):
        """A question as the screen shows it: the calls coming in, or landed with the number out."""
        layout = self._layout(box)
        draw = ImageDraw.Draw(canvas)
        names = party_lobby.SAMPLE_NAMES[:3]
        answer = samples["answer"]
        other = "lower" if answer == "higher" else "higher"
        if revealed:
            draw.rounded_rectangle(layout[answer], radius=max(6, round(layout["label"] * .35)),
                                   fill=(30, 110, 50, 225), outline=RIGHT_GREEN, width=max(3, self.border * 2))
        for word, up in (("HIGHER", True), ("LOWER", False)):
            self._label(draw, layout, word, up, (255, 255, 255, 110) if revealed and word.lower() != answer else WHITE)
        if revealed:
            x0, y0, x1, y1 = layout["column"]
            label_h, middle = layout["label_h"], (y0 + y1) // 2
            halves = {"higher": (x0 + 6, y0 + label_h, x1 - 6, middle - 9),
                      "lower": (x0 + 6, middle + 9, x1 - 6, y1 - label_h)}
            calls = {answer: [names[0], names[2]], other: [names[1]]}
            for choice, rect in halves.items():
                for name, spot in self._stack(rect, calls[choice]):
                    self._token_chip(draw, spot, name, name, edge=RIGHT_GREEN if choice == answer else None)
        else:
            for name, spot in self._stack(layout["waiting"], list(names)):
                if name == names[1]:
                    self._draw_waiting_token(draw, spot, name)
                else:
                    self._token_chip(draw, spot, name, name)
        (ax, ay), (bx, by) = layout["anchor"], layout["challenger"]
        challenger = samples["challenger"]
        self._anime(canvas, layout, samples["anchor"], ax, ay, samples["anchor"]["text"])
        self._anime(canvas, layout, challenger, bx, by, challenger["text"] if revealed else "?",
                    RIGHT_GREEN if revealed else None)

    # ── layout ────────────────────────────────────────────────────────────
    def _layout(self, area):
        """Two cards as tall as the board, the numbers on them, and a slim answer column between, centred."""
        x0, y0, x1, y1 = area
        width, height = x1 - x0, y1 - y0
        card_h = height
        card_w = card_h * CARD_ASPECT
        column_w = card_w * COLUMN_SHARE
        gap = width * .022
        total = 2 * card_w + column_w + 2 * gap
        if total > width:
            scale = width / total
            card_w, card_h, column_w, gap = card_w * scale, card_h * scale, column_w * scale, gap * scale
            total = width
        card_w, card_h = int(card_w), int(card_h)
        left = x0 + (width - total) / 2
        top = round(y0 + (height - card_h) / 2)
        anchor = (round(left), top)
        challenger = (round(left + card_w + 2 * gap + column_w), top)
        column = (round(left + card_w + gap), top, round(left + card_w + gap + column_w), top + card_h)
        size = (column[2] - column[0]) * .14            # the HIGHER and LOWER labels
        label_h = round(size * 2.3)
        cx0, cy0, cx1, cy1 = column
        middle = (cy0 + cy1) // 2
        return {"card_w": card_w, "card_h": card_h, "anchor": anchor, "challenger": challenger, "column": column,
                "label": size, "label_h": label_h,
                "waiting": (cx0, cy0 + label_h, cx1, cy1 - label_h),
                "higher": (cx0, cy0, cx1, middle - 5), "lower": (cx0, middle + 5, cx1, cy1)}

    # ── pieces ────────────────────────────────────────────────────────────
    def _faded(self, canvas, opacity, draw_into):
        """Draw onto a layer and lay it over the canvas at this opacity (for cards sliding in and out)."""
        if opacity >= 1:
            draw_into(canvas)
            return
        if opacity <= 0:
            return
        layer = Image.new("RGBA", canvas.size)
        draw_into(layer)
        layer.putalpha(layer.getchannel("A").point(lambda a: round(a * opacity)))
        canvas.alpha_composite(layer)

    def _anime(self, canvas, layout, card, x, y, number, highlight=None):
        """A card with its number (or a question mark) in outlined figures over the bottom of the cover, so the
        art stays in view."""
        w, h = layout["card_w"], layout["card_h"]
        draw = ImageDraw.Draw(canvas)
        if highlight:
            self._frame(draw, x, y, w, h, highlight)
        self._card(canvas, x, y, w, h, card=card, caption=card["title"], wrap=2, thick=bool(highlight))
        self.hitboxes.append(((x, y, x + w, y + h), card))
        bottom = y + h - self.border - round(w * CAPTION_RATIO)     # the top of the title band
        font, text = _fit(number, w * .25, 12, w * .9)
        stroke = max(3, round(font.size * .09))
        draw.text((x + w / 2, bottom - w * .05 - font.size * .5), text, font=font, fill=WHITE, anchor="mm",
                  stroke_width=stroke, stroke_fill=(0, 0, 0, 255))

    def _label(self, draw, layout, word, up, fill):
        """HIGHER (at the top of the column) or LOWER (at the bottom), with its arrow."""
        x0, y0, x1, y1 = layout["column"]
        size, label_h = layout["label"], layout["label_h"]
        cy = y0 + label_h / 2 if up else y1 - label_h / 2
        font, text = _fit(word, size, 10, (x1 - x0) - size * 1.4)
        left = (x0 + x1 - (size * 1.1 + font.getlength(text))) / 2
        tip, base = (cy - size * .5, cy + size * .4) if up else (cy + size * .5, cy - size * .4)
        ax = left + size * .45
        draw.polygon([(ax, tip), (ax - size * .5, base), (ax + size * .5, base)], fill=fill)
        draw.text((left + size * 1.1, cy), text, font=font, fill=fill, anchor="lm")

    def _stack(self, rect, names):
        """Name tokens one per line, centred in rect and as large as fit; in two columns when there are too
        many for one: [(name, rect)]."""
        x0, y0, x1, y1 = rect
        if not names:
            return []
        most, least = self.fs(26), self.fs(15)
        columns = 1 if (y1 - y0) / (len(names) * 1.85) >= least or len(names) < 4 else 2
        rows = -(-len(names) // columns)
        px = max(9, min(most, int((y1 - y0) / (rows * 1.85))))
        while px > 9 and max(_font(px).getlength(name) for name in names) + px * 1.2 > (
                (x1 - x0) - round(px * .35) * (columns - 1)) / columns:
            px -= 1         # a name too wide for the column shrinks them all, rather than being cut down to nothing
        font, gap = _font(px), round(px * .35)
        chip_h = round(px * 1.5)
        column_w = ((x1 - x0) - gap * (columns - 1)) / columns
        top = y0 + ((y1 - y0) - (rows * chip_h + (rows - 1) * gap)) / 2
        placed = []
        for index, name in enumerate(names):
            column, row = (index % columns, index // columns) if columns > 1 else (0, index)
            chip_w = min(column_w, round(font.getlength(name) + px * 1.2))
            centre = x0 + column_w * (column + .5) + gap * column
            y = round(top + row * (chip_h + gap))
            placed.append((name, (round(centre - chip_w / 2), y, round(centre + chip_w / 2), y + chip_h)))
        return placed

    # ── the round ─────────────────────────────────────────────────────────
    def _draw_round(self, canvas, view, area, since):
        layout = self._layout(area)
        phase, measure = view["phase"], view["measure"]
        anchor, challenger = view["anchor"], view["challenger"]
        (ax, ay), (bx, by) = layout["anchor"], layout["challenger"]
        answer = view.get("answer")
        tokens_end = token_flight(len(view.get("picks") or [])) if phase == "reveal" and view.get("picks") else 0.0
        self.tokens_end = tokens_end
        counted = phase == "reveal" and since >= tokens_end + COUNT_UP

        # While calls come in, the column first: labels, and a token per player waiting between them (drawn
        # under the cards, so a cover sliding over to become the one to beat passes over it).
        draw = ImageDraw.Draw(canvas)
        if phase == "guess":
            for word, up in (("HIGHER", True), ("LOWER", False)):
                self._label(draw, layout, word, up, WHITE)
            done = {player["name"]: player["picked"] for player in view.get("players") or ()}
            for name, rect in self._stack(layout["waiting"], list(done)):
                if done[name]:
                    self._token_chip(draw, rect, name, name)
                else:
                    self._draw_waiting_token(draw, rect, name)

        # The cards: in a new question, the last one slides over from the right and the next fades in.
        slide = _smooth(since / SLIDE) if phase == "guess" and view.get("previous") else 1.0
        if slide < 1:       # the old one makes way quickly; the next one only fades in once the slide is under way
            previous = view["previous"]
            self._faded(canvas, 1 - min(1.0, slide * 1.8), lambda layer: self._anime(
                layer, layout, previous, round(ax - (bx - ax) * slide), ay, previous["text"]))
        self._anime(canvas, layout, anchor, round(bx + (ax - bx) * slide), ay, anchor["text"])
        number = "?"
        if phase == "reveal" and since >= tokens_end:
            self.frame_sound = (answer, 0) if counted else ("count", 0)      # rolling up, then which way it went
            progress = _smooth((since - tokens_end) / COUNT_UP)
            target = challenger["value"]
            number = value_text(measure, target * progress if measure == "score" else round(target * progress))
        self._faded(canvas, max(0.0, (slide - .45) / .55), lambda layer: self._anime(
            layer, layout, challenger, bx, by, number, RIGHT_GREEN if counted else None))

        if phase == "guess":
            return
        # The reveal: the right half of the column lights up once the number's counted.
        draw = ImageDraw.Draw(canvas)
        if counted:
            draw.rounded_rectangle(layout[answer], radius=max(6, round(layout["label"] * .35)),
                                   fill=(30, 110, 50, 225), outline=RIGHT_GREEN, width=max(3, self.border * 2))
        for word, up in (("HIGHER", True), ("LOWER", False)):
            dim = counted and answer != word.lower()
            self._label(draw, layout, word, up, (255, 255, 255, 110) if dim else WHITE)
        # The reveal: everyone's call flies up into HIGHER or down into LOWER.
        picks = view.get("picks") or []
        starts = dict(self._stack(layout["waiting"], [pick["name"] for pick in picks]))
        landings = {}
        x0, y0, x1, y1 = layout["column"]
        label_h, middle = layout["label_h"], (y0 + y1) // 2
        halves = {"higher": (x0 + 6, y0 + label_h, x1 - 6, middle - 9), "lower": (x0 + 6, middle + 9, x1 - 6, y1 - label_h)}
        for choice, rect in halves.items():
            landings.update(self._stack(rect, [pick["name"] for pick in picks if pick["choice"] == choice]))
        step = token_step(len(picks))
        for index, pick in enumerate(picks):
            name = pick["name"]
            start, end = starts.get(name), landings.get(name)
            if not (start and end):
                continue
            move = _smooth((since - TOKEN_WAIT - index * step) / TOKEN_MOVE_TIME)
            rect = tuple(a + (b - a) * move for a, b in zip(start, end))
            self._token_chip(draw, rect, name, name, edge=RIGHT_GREEN if counted and pick["choice"] == answer else None)
