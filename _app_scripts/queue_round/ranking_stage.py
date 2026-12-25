"""Ranking board on the mpv window: the prompt across the top, then the room's ranking as a row of numbered places,
the question, and the anime still to place underneath.

While players rank, the board's anime are shown large under the prompt, with who has submitted. Once the rankings
are in, the empty places rise in. Each question lights up the place it asks about (or the anime it names); its
answer lifts out of the row underneath and flies into its place, with who got it. First place receives a spotlight
whenever it is revealed. Then the rest fly in from the bottom up, and the completed ranking spreads out over two rows.
The bottom of the screen is kept for the anime's info popup from the first question on.
"""

from PIL import Image, ImageDraw

from _app_scripts.queue_round import party_lobby
from _app_scripts.queue_round.party_stage import (
    CARD_ASPECT, RECAP_DONE, WHITE, PartyStage, _fit, _font, _mid_ink, _need_more, _panel_colors, _smooth, _width,
)
from _app_scripts.queue_round.ranking_game import (
    FILL_FLY, FILL_LEAD, FILL_STEP, FIRST_GROW, FIRST_HOLD, FIRST_FLY, FIRST_LAND, WHERE, WHICH, ordinal,
)


HEADER = "Ranking"
INFO = "Ranking Info"
TURN = "Ranking Turn"
STRIP_SHARE = 0.17          # of the screen's height kept at the bottom for the info popup, from the first question on
PROMPT_SHARE = 0.12         # the prompt banner's part of the board's height (more while ranking)
BAND_SHARE = 0.2            # the question band's
RISE, RISE_STEP = 0.4, 0.06     # the empty places rising in, one after another, as the rankings come in
LIFT = 0.5                  # an answer lifts out of the row underneath...
FLY = 0.8                   # ...flies to its place...
LAND = LIFT + FLY           # ...and lands: who got it shows from then
SPREAD = 0.7                # the completed ranking spreading out over two rows
DIM = (0, 0, 0, 150)        # over the anime a "Where did it place?" question doesn't name
SLOT_INK = (255, 255, 255, 215)     # an empty place's number, on its dark tile
LABEL_SHARE = 0.24        # a place label under a card in the completed ranking, as a share of the card's width
FRAMES = 30


def points_text(points):
    return f"{points} PT" if points == 1 else f"{points} PTS"


def rules_lines(view):
    size, k = view["size"], view["k"]
    return (
        f"Everyone sees a **prompt** and the same **{size} anime**. Rank your **top {k}** for the prompt, in secret, "
        "on the player page.",
        "All the rankings add up to **the room's ranking**: first in a ranking is worth the most.",
        "Then guess the room's ranking: **which anime came 4th**, or **where did an anime place**, one question at "
        "a time.",
        "**Any unfilled place can come up.** After the questions, the rest of the ranking fills in.",
    )


def scoring_lines(view):
    return (f"**Each right answer:** +{points_text(view['scoring']['right'])}.",
            "Your own ranking scores nothing by itself: rank honestly.")


def header_text(view):
    phase = view["phase"]
    if phase == "rank":
        return f"RANK YOUR TOP {view['k']}"
    if phase in ("question", "reveal") and view.get("question"):
        question = view["question"]
        return "FIRST PLACE" if phase == "reveal" and question["place"] == 1 else f"QUESTION {question['number']} OF {question['of']}"
    return {"locked": "THE RANKINGS ARE IN", "final": "THE ROOM'S RANKING", "recap": "ROUND SCORES",
            "finished": "FINAL STANDINGS"}.get(phase, "RANKING")


def info_text(view, join_url=""):
    if view["paused"] and view["phase"] not in ("finished", "lobby"):
        return "PAUSED"
    phase = view["phase"]
    if phase == "lobby":
        return f"JOIN: {join_url}" if join_url else _need_more(view) or "JOIN ON THE PLAYER PAGE"
    if phase == "waiting":
        return _need_more(view) or (view["status"].rstrip(".").upper() if view.get("status") else "NEXT ROUND SOON")
    if phase == "rank":
        return "RANK THEM ON THE PLAYER PAGE"
    return None     # the info popup has this space


class Stage(PartyStage):
    HEADER, INFO, TURN = HEADER, INFO, TURN
    CLOCKED_PHASES = ("locked", "reveal", "final")
    SOUNDS = ("card_up", "slot_right", "slot_none", "tada", "nobody")

    def header_text(self, view):
        return header_text(view)

    def info_text(self, view):
        return info_text(view, self.join_url)

    def _cover_cards(self, view):
        return list(view.get("board") or ()) + list((view.get("rules_samples") or {}).get("board", ()))

    # ── the lobby ─────────────────────────────────────────────────────────
    def lobby_rules(self, view):
        """How to play in three pictures: a ranking on the player page, a question about the room's ranking, and
        its answer."""
        samples = view.get("rules_samples") or {}
        if not samples:
            return None
        return party_lobby.Rules(
            goal="Predict **the room's ranking**, made from everyone's own.",
            steps=((f"Everyone sees a **prompt** and the same **{view['size']} anime**, and ranks their **top "
                    f"{view['k']}** in secret.", lambda canvas, box: self._rules_rank(canvas, box, samples)),
                   ("The rankings add up to **the room's ranking**. Then guess it, **one question** at a time.",
                    lambda canvas, box: self._rules_question(canvas, box, samples, view, answered=False)),
                   ("Each **right answer** scores.",
                    lambda canvas, box: self._rules_question(canvas, box, samples, view, answered=True))),
            scoring=(("pts", view["scoring"]["right"], "**Each right answer**"),),
            ending=party_lobby.game_end(view))

    def _rules_rank(self, canvas, box, samples):
        """The prompt over the anime, three of them numbered as someone ranks them."""
        x0, y0, x1, y1 = box
        prompt_h = round((y1 - y0) * .3)
        self._draw_prompt(canvas, (x0, y0, x1, y0 + prompt_h), samples["prompt"])
        top = y0 + prompt_h + round((y1 - y0) * .06)
        card_w, card_h, xs = self._row(len(samples["board"]), (x0, top, x1, y1), y1 - top)
        for card, x, number in zip(samples["board"], xs, (2, None, 1, 3)):
            self._anime_card(canvas, (x, top + (y1 - top - card_h) // 2, card_w, card_h), card, number=number)

    def _rules_question(self, canvas, box, samples, view, answered):
        """"Which anime came 2nd?" over the room's ranking, its places empty; answered, the second filled in and
        who got it."""
        x0, y0, x1, y1 = box
        names = party_lobby.SAMPLE_NAMES
        band_h = round((y1 - y0) * .38)
        players = [{"name": name, "done": True} for name in names[:2]] + [{"name": names[2], "done": False}]
        question = {"kind": WHICH, "text": "Which anime came 2nd?", "place": 2, "anime": samples["second"],
                    "right": [names[0], names[2]]}
        self._draw_band(canvas, {"phase": "reveal" if answered else "question", "question": question,
                                 "players": players, "board": samples["board"], "scoring": view["scoring"]},
                        (x0, y0, x1, y0 + band_h), 99.0)
        top = y0 + band_h + round((y1 - y0) * .06)
        card_w, card_h, xs = self._row(len(samples["board"]), (x0, top, x1, y1), y1 - top)
        top += (y1 - top - card_h) // 2
        draw = ImageDraw.Draw(canvas)
        for place, x in enumerate(xs, 1):
            if place == 2:
                self._frame(draw, x, top, card_w, card_h)
            if place == 2 and answered:
                self._anime_card(canvas, (x, top, card_w, card_h), samples["board"][samples["second"]], thick=True)
            else:
                self._empty_place(canvas, (x, top, card_w, card_h), place)

    def _reserved_bottom(self, view, h):
        return round(h * STRIP_SHARE) if view["phase"] in ("locked", "question", "reveal", "final") else 0

    def _animation(self, view, since):
        phase = view["phase"]
        if phase == "recap":
            return int(since * 15) if since < RECAP_DONE else -1
        if phase == "locked":
            return int(min(since, RISE + RISE_STEP * view["size"]) * FRAMES)
        if phase == "reveal":
            landing = FIRST_LAND if view["question"]["place"] == 1 else LAND
            return int(min(since, landing + .4) * FRAMES)
        if phase == "final":
            return int(min(since, self._spread_at(view) + SPREAD) * FRAMES)
        return ()

    @staticmethod
    def _spread_at(view):
        fill = view["fill"]
        landing = FIRST_LAND if fill and fill[-1][0] == 1 else FILL_FLY
        return FILL_LEAD + FILL_STEP * max(0, len(fill) - 1) + landing + .3

    def _draw(self, canvas, view, area, since):
        phase = view["phase"]
        if phase == "lobby":
            self.RULES, self.SCORING = rules_lines(view), scoring_lines(view)
            self._draw_lobby(canvas, view, area)
        elif phase in ("recap", "finished"):
            self._draw_table(canvas, view, area, since if phase == "recap" else RECAP_DONE)
        elif phase == "rank" and view["board"]:
            self._draw_ranking_open(canvas, view, area)
        elif phase in ("locked", "question", "reveal", "final") and view["board"]:
            self._draw_round(canvas, view, area, since)

    # ── pieces ────────────────────────────────────────────────────────────
    @staticmethod
    def _highlight():
        """The settings' inverse panel colours, solid: what a question picks out."""
        fill, ink = _panel_colors(inverse=True)
        return (*fill[:3], 255), ink

    def _draw_prompt(self, canvas, box, prompt):
        """The prompt on its own banner, in quotes: it says what first place means all round."""
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = box
        ink = self._panel(draw, box, inverse=True)
        height = y1 - y0
        label = _font(max(9, round(height * .2)))
        draw.text((x0 + height * .3, y0 + height * .2), "THE PROMPT", font=label, fill=(*ink[:3], 170), anchor="lm")
        font, text = _fit(f"“{prompt}”", height * .5, 10, (x1 - x0) - height * .6)
        draw.text(((x0 + x1) / 2, y0 + height * .58), text, font=font, fill=ink, anchor="mm")

    def _row(self, count, box, most_h):
        """(card width, height, [x]) for count cards in one centred row inside box."""
        x0, y0, x1, y1 = box
        gap = max(4, round((x1 - x0) * .012))
        card_h = min(y1 - y0, most_h)
        card_w = card_h * CARD_ASPECT
        if count * card_w + (count - 1) * gap > x1 - x0:
            card_w = ((x1 - x0) - (count - 1) * gap) / count
            card_h = card_w / CARD_ASPECT
        card_w, card_h = int(card_w), int(card_h)
        left = (x0 + x1 - count * card_w - (count - 1) * gap) // 2
        return card_w, card_h, [left + index * (card_w + gap) for index in range(count)]

    def _anime_card(self, canvas, rect, card, *, number=None, thick=False, fast=False):
        x, y, w, h = (round(value) for value in rect)
        self._card(canvas, x, y, w, h, card=card, caption=card["title"], number=number, thick=thick, fast=fast)
        if not fast:
            self.hitboxes.append(((x, y, x + w, y + h), card))

    def _empty_place(self, canvas, rect, place):
        """An empty place: its number large on a dark tile."""
        x, y, w, h = (round(value) for value in rect)
        self._card(canvas, x, y, w, h, empty=True)
        draw = ImageDraw.Draw(canvas)
        font, text = _fit(ordinal(place).upper(), w * .34, 9, w * .86)
        draw.text((x + w / 2, y + h * .5), text, font=font, fill=SLOT_INK, anchor="mm")

    def _frame(self, draw, x, y, w, h, color=None):
        super()._frame(draw, round(x), round(y), round(w), round(h), color or self._highlight()[0])

    # ── ranking ───────────────────────────────────────────────────────────
    def _draw_ranking_open(self, canvas, view, area):
        """The prompt, the board's anime large, and who has submitted."""
        x0, y0, x1, y1 = area
        height = y1 - y0
        gap = round(height * .02)
        prompt_h = round(height * .12)
        status_h = round(height * .09)
        self._draw_prompt(canvas, (x0, y0, x1, y0 + prompt_h), view["prompt"])
        cards = view["board"]
        top = y0 + prompt_h + gap
        bottom = y1 - status_h - gap
        rows = 2 if len(cards) > 5 else 1
        columns = (len(cards) + rows - 1) // rows
        row_gap = round(height * .02)
        room = (bottom - top - (rows - 1) * row_gap) // rows
        card_w, card_h, xs = self._row(columns, (x0, 0, x1, room), room)
        spacing = xs[1] - xs[0] if columns > 1 else card_w
        grid_top = top + (bottom - top - rows * card_h - (rows - 1) * row_gap) // 2
        for index in range(rows):
            row_cards = cards[index * columns:(index + 1) * columns]
            shift = (columns - len(row_cards)) * spacing / 2
            for card, x in zip(row_cards, xs):
                self._anime_card(canvas, (x + shift, grid_top + index * (card_h + row_gap), card_w, card_h), card)
        draw = ImageDraw.Draw(canvas)
        box = (x0, y1 - status_h, x1, y1)
        self._panel(draw, box)
        players = view["players"]
        done = [player["name"] for player in players if player["done"]]
        pad = round(status_h * .2)
        label = f"SUBMITTED {len(done)}/{len(players)}" if done else f"WAITING FOR {len(players)} RANKINGS"
        row = (x0 + pad, y1 - status_h + pad, x1 - pad, y1 - pad)
        self._chip_group(draw, self._chip_layout(label, [(name, name) for name in done], row), row, "left",
                         label_ink=_mid_ink())

    # ── the round ─────────────────────────────────────────────────────────
    def _layout(self, view, area):
        """Where everything goes once the rankings are in: the prompt, the places, the question band, and the
        anime still to place, each row of cards the same size."""
        x0, y0, x1, y1 = area
        height = y1 - y0
        gap = round(height * .025)
        prompt_h = round(height * PROMPT_SHARE)
        band_h = round(height * BAND_SHARE)
        row_h = (height - prompt_h - band_h - 3 * gap) / 2
        count = view["size"]
        card_w, card_h, xs = self._row(count, (x0, 0, x1, row_h), row_h)
        places_top = y0 + prompt_h + gap + (row_h - card_h) / 2
        band_top = y0 + prompt_h + gap + row_h + gap
        pool_top = band_top + band_h + gap + (row_h - card_h) / 2
        return {"prompt": (x0, y0, x1, y0 + prompt_h), "band": (x0, band_top, x1, band_top + band_h),
                "places": [(x, places_top, card_w, card_h) for x in xs],
                "pool": [(x, pool_top, card_w, card_h) for x in xs]}

    def _spread(self, view, area):
        """The completed ranking: first place large on the left, the rest in two rows beside it, each with room for its
        place's label underneath."""
        x0, y0, x1, y1 = area
        height = y1 - y0
        gap = round(height * .03)
        prompt_h = round(height * PROMPT_SHARE)
        rest = view["size"] - 1
        top_count = (rest + 1) // 2
        room = height - prompt_h - 2 * gap
        # Two rows of cards and labels, and first place as tall as both: fit the width too.
        card_h = (room - gap) / 2 / (1 + LABEL_SHARE * CARD_ASPECT)
        for _ in range(40):
            card_w = card_h * CARD_ASPECT
            big_h = 2 * card_h + card_w * LABEL_SHARE + gap
            big_w = big_h * CARD_ASPECT
            if big_w + 2 * gap + top_count * card_w + (top_count - 1) * gap <= x1 - x0:
                break
            card_h *= .96
        card_w, big_h = card_h * CARD_ASPECT, 2 * card_h + card_h * CARD_ASPECT * LABEL_SHARE + gap
        big_w = big_h * CARD_ASPECT
        label_h = card_w * LABEL_SHARE
        total_w = big_w + 2 * gap + top_count * card_w + (top_count - 1) * gap
        left = (x0 + x1 - total_w) / 2
        top = y0 + prompt_h + 1.5 * gap + (room - gap / 2 - big_h - label_h) / 2
        rects = [(left, top, big_w, big_h)]
        rows_left = left + big_w + 2 * gap
        for index in range(rest):
            row, column = divmod(index, top_count)
            rects.append((rows_left + column * (card_w + gap), top + row * (card_h + label_h + gap), card_w, card_h))
        return rects

    def _draw_round(self, canvas, view, area, since):
        phase = view["phase"]
        layout = self._layout(view, area)
        self._draw_prompt(canvas, layout["prompt"], view["prompt"])
        board, ranking = view["board"], view["ranking"]
        question = view.get("question") or {}
        placed = {entry["place"]: entry["anime"] for entry in ranking if entry["anime"] is not None}
        flying = None       # (board index, place) of the answer on its way
        if phase == "reveal" and question.get("place") and question.get("anime") is not None:
            flying = (question["anime"], question["place"])
            landing = FIRST_LAND if question["place"] == 1 else LAND
            if since < landing:
                placed.pop(question["place"], None)
        if phase == "final":
            self._draw_final(canvas, view, area, layout, placed, since)
            return
        draw = ImageDraw.Draw(canvas)
        shown = set(placed.values()) | ({flying[0]} if flying else set())
        target_place = question.get("place") if phase == "question" and question.get("kind") != WHERE else None
        named = question.get("anime") if question.get("kind") == WHERE else None

        # The places.
        for place, rect in enumerate(layout["places"], 1):
            rise = _smooth((since - (place - 1) * RISE_STEP) / RISE) if phase == "locked" else 1.0
            if rise <= 0:
                continue
            x, y, w, h = rect
            y += (1 - rise) * h * .3
            if place in placed:
                self._anime_card(canvas, (x, y, w, h), board[placed[place]], number=place)
            else:
                self._empty_place(canvas, (x, y, w, h), place)
            if place == target_place:
                self._frame(draw, x, y, w, h)

        # The anime still to place, each where it started, with a gap where one has gone.
        for anime, rect in enumerate(layout["pool"]):
            if anime in shown:
                continue
            x, y, w, h = rect
            self._anime_card(canvas, rect, board[anime])
            if named is not None and phase == "question" and anime != named:
                canvas.alpha_composite(Image.new("RGBA", (round(w), round(h)), DIM), (round(x), round(y)))
            elif anime == named:
                self._frame(draw, x, y, w, h)

        self._draw_band(canvas, view, layout["band"], since)
        if flying:
            self._draw_flight(canvas, view, layout, flying, since)

    def _draw_flight(self, canvas, view, layout, flying, since):
        """The answer lifts out of its row, flies to its place and lands there."""
        anime, place = flying
        card = view["board"][anime]
        start, end = layout["pool"][anime], layout["places"][place - 1]
        draw = ImageDraw.Draw(canvas)
        question = view["question"]
        if place == 1 and since < FIRST_LAND:
            rect = self._first_flight(layout, start, end, since)
            self._anime_card(canvas, rect, card, thick=True, fast=True)
            self._frame(draw, *rect)
            return
        if place != 1 and since < LIFT:
            lift = _smooth(since / LIFT)
            x, y, w, h = start
            grow = .08 * lift
            rect = (x - w * grow / 2, y - h * grow / 2 - h * .06 * lift, w * (1 + grow), h * (1 + grow))
            self._anime_card(canvas, rect, card, fast=lift < 1)
            self._frame(draw, *rect)
            return
        if place != 1 and since < LAND:
            move = _smooth((since - LIFT) / FLY)
            x0, y0, w0, h0 = start
            x0, y0, w0, h0 = x0 - w0 * .04, y0 - h0 * .1, w0 * 1.08, h0 * 1.08
            rect = tuple(a + (b - a) * move for a, b in zip((x0, y0, w0, h0), end))
            self._anime_card(canvas, rect, card, fast=True)
            self._frame(draw, *rect)
            return
        x, y, w, h = end
        self._anime_card(canvas, end, card, number=place, thick=True)
        self._frame(draw, x, y, w, h)
        if place == 1:
            self.frame_sound = ("tada" if question.get("right") else "nobody", 1)
        else:
            self.frame_sound = ("slot_right" if question.get("right") else "slot_none", 1)

    @staticmethod
    def _first_flight(layout, start, end, since):
        """Grow first place into a large central cover, hold it, then fly above the board into its slot."""
        left, _top, right, prompt_bottom = layout["prompt"]
        pool_bottom = max(y + h for _x, y, _w, h in layout["pool"])
        height = min((pool_bottom - prompt_bottom) * .85, (right - left) * .5 / CARD_ASPECT)
        width = height * CARD_ASPECT
        focus = ((left + right - width) / 2, (prompt_bottom + pool_bottom - height) / 2, width, height)
        if since < FIRST_GROW:
            a, b, move = start, focus, _smooth(since / FIRST_GROW)
        else:
            a, b, move = focus, end, _smooth((since - FIRST_GROW - FIRST_HOLD) / FIRST_FLY)
        return tuple(one + (two - one) * move for one, two in zip(a, b))

    def _draw_band(self, canvas, view, box, since):
        """The question (or, once it's landed, the answer), and underneath who has answered (or who got it)."""
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = box
        ink = self._panel(draw, box)
        height = y1 - y0
        pad = round(height * .14)
        phase = view["phase"]
        question = view.get("question") or {}
        label, chips, note = None, [], None
        if phase == "locked":
            text = "Now guess the room's ranking"
            note = f"{view['rankings']} RANKINGS ARE IN · {view['questions']} QUESTIONS"
        elif phase == "question":
            text = question["text"]
            done = [player["name"] for player in view["players"] if player["done"]]
            label = f"ANSWERED {len(done)}/{len(view['players'])}" if done else "ANSWER ON THE PLAYER PAGE"
            chips = done
        elif since < (FIRST_LAND if question.get("place") == 1 else LAND):
            text, label = question["text"], "AND THE ANSWER IS…"
        else:
            title = view["board"][question["anime"]]["title"]
            place = ordinal(question["place"])
            text = f"{title} came {place}" if question["kind"] == WHERE else f"{place.upper()}: {title}"
            right = question.get("right") or []
            label = f"GOT IT +{points_text(view['scoring']['right'])}" if right else "NOBODY GOT IT"
            chips = right
        text_box = (x0 + pad, y0 + round(pad * .7), x1 - pad, y0 + round(height * .64))
        foot = (x0 + pad, y0 + round(height * .66), x1 - pad, y1 - round(pad * .55))
        tx0, ty0, tx1, ty1 = text_box
        font, rows = self._band_text(text, tx1 - tx0, ty1 - ty0, 2)
        line_h = font.size * 1.18
        y = (ty0 + ty1) / 2 - len(rows) * line_h / 2 + line_h / 2
        for row in rows:
            draw.text((tx0, y), row, font=font, fill=ink, anchor="lm")
            y += line_h
        if note:
            small, note = _fit(note, (foot[3] - foot[1]) * .62, 8, foot[2] - foot[0])
            draw.text((foot[0], (foot[1] + foot[3]) / 2), note, font=small, fill=_mid_ink(), anchor="lm")
        elif label:
            self._chip_group(draw, self._chip_layout(label, [(name, name) for name in chips], foot), foot, "left",
                             label_ink=_mid_ink())

    @staticmethod
    def _band_text(text, width, height, lines):
        """The largest font the text fits at in the band, on up to `lines` lines."""
        most = int(min(height / (1.18 * 1), height * .8))
        for px in range(most, 9, -1):
            font = _font(px, text)
            words, rows, line = text.split(), [], ""
            for word in words:
                trial = f"{line} {word}".strip()
                if _width(font, trial) <= width or not line:
                    line = trial
                else:
                    rows.append(line)
                    line = word
            rows.append(line)
            if len(rows) <= lines and len(rows) * px * 1.18 <= height and all(_width(font, row) <= width for row in rows):
                return font, rows
        font, fitted = _fit(text, 10, 8, width)
        return font, [fitted]

    # ── the final ranking ─────────────────────────────────────────────────
    def _draw_final(self, canvas, view, area, layout, placed, since):
        """The rest fly in from the bottom up, then the whole ranking spreads out over two rows."""
        board, fill = view["board"], view["fill"]
        spread_at = self._spread_at(view)
        draw = ImageDraw.Draw(canvas)
        if since >= spread_at:
            # Everything is in: from the row of places to two rows, first place picked out.
            move = _smooth((since - spread_at) / SPREAD)
            spread = self._spread(view, area)
            everything = {**placed, **{place: anime for place, anime in fill}}
            for place in sorted(everything, reverse=True):
                start, end = layout["places"][place - 1], spread[place - 1]
                rect = tuple(a + (b - a) * move for a, b in zip(start, end))
                self._anime_card(canvas, rect, board[everything[place]], number=None if move >= 1 else place,
                                 thick=place == 1, fast=move < 1)
                if place == 1:
                    self._frame(draw, *rect)
            if move >= 1:
                self._draw_place_labels(canvas, spread)
            return
        for place, rect in enumerate(layout["places"], 1):
            if place in placed:
                self._anime_card(canvas, rect, board[placed[place]], number=place, thick=place == 1)
            else:
                self._empty_place(canvas, rect, place)
        landed = -1
        for step, (place, anime) in enumerate(fill):
            start_at = FILL_LEAD + step * FILL_STEP
            duration = FIRST_LAND if place == 1 else FILL_FLY
            if since >= start_at + duration:
                self._anime_card(canvas, layout["places"][place - 1], board[anime], number=place)
                landed = step
        band = layout["band"]
        ink = self._panel(draw, band)
        height = band[3] - band[1]
        font, text = _fit("And the rest of the ranking…", height * .4, 10, (band[2] - band[0]) * .9)
        draw.text(((band[0] + band[2]) / 2, (band[1] + band[3]) / 2), text, font=font, fill=ink, anchor="mm")
        # Flying cards are the foreground of this scene, above the message and any previously placed cards.
        for step, (place, anime) in enumerate(fill):      # still in the row underneath, or on the way
            start_at = FILL_LEAD + step * FILL_STEP
            duration = FIRST_LAND if place == 1 else FILL_FLY
            if since >= start_at + duration:
                continue
            start, end = layout["pool"][anime], layout["places"][place - 1]
            if place == 1 and since >= start_at:
                rect = self._first_flight(layout, start, end, since - start_at)
                self._anime_card(canvas, rect, board[anime], thick=True, fast=True)
                self._frame(draw, *rect)
            else:
                move = _smooth((since - start_at) / FILL_FLY)
                rect = tuple(a + (b - a) * move for a, b in zip(start, end))
                self._anime_card(canvas, rect, board[anime], fast=move > 0)
        if landed >= 0:
            self.frame_sound = ("card_up", landed)

    def _draw_place_labels(self, canvas, rects):
        """Each card's place under it, first place on the highlight."""
        draw = ImageDraw.Draw(canvas)
        fill, ink = self._highlight()
        small = min(w for _x, _y, w, _h in rects)       # one label size for all, the small cards' own
        font = _font(max(10, round(small * LABEL_SHARE * .6)))
        for place, (x, y, w, h) in enumerate(rects, 1):
            text = ordinal(place).upper()
            text_w = _width(font, text) + font.size
            top = y + h + small * LABEL_SHARE * .12
            box = (round(x + w / 2 - text_w / 2), round(top), round(x + w / 2 + text_w / 2), round(top + font.size * 1.35))
            if place == 1:
                draw.rectangle(box, fill=fill)
            else:
                draw.rectangle(box, fill=(0, 0, 0, 220))
            draw.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), text, font=font,
                      fill=ink if place == 1 else WHITE, anchor="mm")
