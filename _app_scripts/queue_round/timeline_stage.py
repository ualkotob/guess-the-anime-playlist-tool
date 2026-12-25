"""Timeline board on the mpv window: the card to place at the top, the timeline underneath.

The timeline is a row of years, oldest first. Each year is a column of covers
(a stack when several anime share it) with the year on a plate, above a rail
with a lettered marker at every gap. A long timeline wraps onto more rows,
read left to right, top to bottom. Players' picks wait in the strip at the
bottom, fly to their gaps for the reveal, and then the card drops into place.
"""

import math

from PIL import ImageDraw

from _app_scripts.queue_round import party_lobby
from _app_scripts.queue_round.party_stage import (
    CARD_ASPECT, RECAP_DONE, TOKEN_PX, WHITE, PartyStage, _fit, _font, _smooth, _width,
)


HEADER = "Timeline"
INFO = "Timeline Info"
TURN = "Timeline Turn"
LAND_TIME = 0.7           # seconds for the answered card to drop into its place on the timeline
RESULT_AT = 0.8           # when the result panel appears, once it has landed
GAP_RATIO = 0.42          # room between columns, as a share of a card's width
MARKER_RATIO = 0.36       # gap markers' size, as a share of a card's width
PLATE_RATIO = 0.3         # the year plate under each column, as a share of its width
STACK_STEP = 0.07         # how far each card behind the top of a stack shows, as a share of its width
STACK_SHOWN = 3           # cards drawn behind the top one at most
BIG_SHARE = 0.42          # the card to place gets at least this share of the board's height
ROW_TO_BIG = 0.7          # ...and the timeline's cards stay smaller than it
MAX_ROWS = 4
RIGHT_GREEN = (60, 200, 90, 255)
CLOSE_AMBER = (255, 176, 40, 255)
PLATE_FILL = (255, 255, 255, 240)
RULES = (
    "Each turn, one **anime** is dealt to everyone.",
    "Place it on the **timeline**: pick the gap where it fits by the **year it aired**.",
    "Its theme plays while you choose. When the time is up, every pick is revealed.",
)
GROWS = "Anime from the same year stack up; a new year makes the gaps narrower."


def points_text(points):
    return f"{points} PT" if points == 1 else f"{points} PTS"


def scoring_lines(scoring):
    """The lobby's scoring rules for this game's points."""
    lines = [f"**Correct:** {points_text(scoring['correct'])}. A year already there counts either side of it."]
    if scoring["close"]:
        lines.append(f"**One off:** {points_text(scoring['close'])}.")
    return (*lines, GROWS)


def gap_letter(index):
    if index < 26:
        return chr(ord("A") + index)
    return chr(ord("A") + index // 26 - 1) + chr(ord("A") + index % 26)     # AA, AB, … for a long game


def season_text(card):
    """'Fall 2009', or just the year."""
    season = str(card.get("season") or "")
    return season if str(card.get("year")) in season else str(card.get("year") or "")


def header_text(view):
    phase = view["phase"]
    if phase in ("lobby", "waiting"):
        return "TIMELINE"
    if phase == "place" or (phase == "reveal" and view.get("reveal_stage") == "tokens"):
        return "WHEN DID IT AIR?"
    if phase == "reveal" and view.get("card"):
        return f"AIRED {season_text(view['card']).upper()}"
    if phase == "recap":
        return f"SCORES AFTER {view['round']} CARDS"
    return "FINAL STANDINGS" if phase == "finished" else "TIMELINE"


def info_text(view, join_url=""):
    if view["paused"] and view["phase"] not in ("finished", "lobby"):
        return "PAUSED"
    phase = view["phase"]
    missing = view["min_players"] - view["active_players"]
    need = f"NEED {missing} MORE PLAYER{'S' if missing > 1 else ''}" if missing > 0 else None
    if phase == "lobby":
        return f"JOIN: {join_url}" if join_url else need or "JOIN ON THE PLAYER PAGE"
    if phase == "waiting":
        return need or "NEXT CARD SOON"
    if phase == "place":
        placing = view["picked"] + len(view["waiting_for"])
        return f"{view['picked']}/{placing} PLACED"
    if phase == "reveal" and view.get("reveal_stage") == "tokens":
        return "THE PICKS ARE IN"
    return None     # the info popup uses this space while the answer shows


class Stage(PartyStage):
    HEADER, INFO, TURN = HEADER, INFO, TURN
    RULES = RULES
    SOUNDS = ("slot_right", "slot_close", "slot_none")

    # ── frame hooks ───────────────────────────────────────────────────────
    def header_text(self, view):
        return header_text(view)

    def info_text(self, view):
        return info_text(view, self.join_url)

    def turn_text(self, view):
        if view.get("tiebreak"):        # playing on past the limits because the lead is tied
            return "TIEBREAK"
        if not view["round"]:
            return None
        return f"{view['round']}/{view['cards_total']}" if view["cards_total"] else f"#{view['round']}"

    def _scene(self, view):
        return view["turn"], view["phase"], view.get("reveal_stage")

    def _cover_cards(self, view):
        tops = [column["cards"][-1] for column in view["timeline"]]
        behind = [card for column in view["timeline"] for card in column["cards"][-1 - STACK_SHOWN:-1]]
        samples = view.get("rules_samples") or {}
        return (tops + behind + ([view["card"]] if view.get("card") else [])
                + (samples["timeline"] + [samples["card"]] if samples else []))

    # ── the lobby ─────────────────────────────────────────────────────────
    def lobby_rules(self, view):
        """How to play in two pictures: the anime to place over the timeline with everyone's picks, and the anime
        in its place with the picks scored."""
        samples = view.get("rules_samples") or {}
        if not samples:
            return None
        scoring = view["scoring"]
        rows = [("pts", scoring["correct"], "**The right gap**")]
        if scoring["close"]:
            rows.append(("pts", scoring["close"], "**One gap off**"))
        return party_lobby.Rules(
            goal="Place each anime on the **timeline** by the **year it aired**.",
            steps=(("Each turn, **one anime** is dealt to everyone, its theme playing. Pick the **gap** where it "
                    "fits.", lambda canvas, box: self._rules_timeline(canvas, box, view, samples, answered=False)),
                   ("When time's up, its **year** shows and it drops into place. Anime from the same year **stack "
                    "up**.", lambda canvas, box: self._rules_timeline(canvas, box, view, samples, answered=True))),
            scoring=tuple(rows), ending=party_lobby.game_end(view))

    def _rules_timeline(self, canvas, box, view, samples, answered):
        """The board itself in the box, for a sample turn: the picks in their gaps, then the answer."""
        correct = samples["correct"]
        names = party_lobby.SAMPLE_NAMES[:3]
        far = 0 if correct > 1 else len(samples["timeline"])
        gaps = (correct, correct + 1 if view["scoring"]["close"] else far, far)
        outcomes = ["correct", "close" if view["scoring"]["close"] else None, None]
        timeline = [{"year": card["year"], "cards": [card]} for card in samples["timeline"]]
        board = {"phase": "reveal", "reveal_stage": "tokens", "timeline": timeline,
                 "card": {key: value for key, value in samples["card"].items() if key not in ("year", "season")},
                 "ballots": [], "picks": [{"name": name, "gap": gap} for name, gap in zip(names, gaps)],
                 "active_players": len(names), "scoring": view["scoring"]}
        if answered:
            points = {"correct": view["scoring"]["correct"], "close": view["scoring"]["close"]}
            board.update(reveal_stage="answer", inserted=correct, stacked=False, card=samples["card"],
                         timeline=timeline[:correct] + [{"year": samples["card"]["year"], "cards": [samples["card"]]}]
                         + timeline[correct:],
                         picks=[{"name": name, "gap": gap, "points": points.get(outcome, 0), "outcome": outcome}
                                for name, gap, outcome in zip(names, gaps, outcomes)],
                         correct=[correct], close=[gap for gap in (correct - 1, correct + 1) if 0 <= gap <= len(timeline)],
                         awards=[{"name": name, "points": points[outcome], "outcome": outcome}
                                 for name, outcome in zip(names, outcomes) if outcome])
        layout = self._rules_layout(box, len(timeline) + 1, big=not answered)
        saved = self.tokens_end, self.frame_sound           # (a picture plays no sound and times nothing)
        try:
            if answered:            # landed, before the result panel (the picks say who scored)
                self._draw_answer(canvas, board, box, (LAND_TIME + RESULT_AT) / 2, layout)
            else:
                self._draw_placing(canvas, board, box, 99.0, layout)
        finally:
            self.tokens_end, self.frame_sound = saved

    def _rules_layout(self, box, slots, big):
        """A lobby picture's board, as _layout gives it but on one row with the anime to place beside the years
        rather than over them (the boxes are wide and short), as big as fits: the same size with or without it."""
        x0, y0, x1, y1 = box
        width, height = x1 - x0, y1 - y0
        big_ratio, side_ratio, band_ratio = 1.3, .3, .6         # in card widths: the anime, its gap, the picks
        row_ratio = 1 / CARD_ASPECT + PLATE_RATIO + MARKER_RATIO + band_ratio + .05
        timeline_ratio = slots * (1 + GAP_RATIO) + GAP_RATIO
        card_w = max(20, int(min(height * .96 / row_ratio, width / (big_ratio + side_ratio + timeline_ratio))))
        card_h, gap_w = round(card_w / CARD_ASPECT), round(card_w * GAP_RATIO)
        plate_h, marker = max(10, round(card_w * PLATE_RATIO)), max(12, round(card_w * MARKER_RATIO))
        row_h = round(card_w * row_ratio)
        top = y0 + (height - row_h) // 2
        rail_y = top + card_h + plate_h + round(card_w * .05) + marker // 2
        band_top = rail_y + marker // 2 + max(2, marker // 6)
        big_w = round(card_w * big_ratio)
        big_h = round(big_w / CARD_ASPECT + max(14, round(big_w * PLATE_RATIO * .8)))
        lead = (big_w + round(card_w * side_ratio)) if big else 0
        left = x0 + (width - lead - round(card_w * timeline_ratio)) // 2
        big_box = (left, top + (card_h + plate_h - big_h) // 2, big_w, big_h)
        return {
            "card_w": card_w, "card_h": card_h, "gap_w": gap_w, "pitch": card_w + gap_w, "marker": marker,
            "plate_h": plate_h, "per_row": slots, "center": left + lead + card_w * timeline_ratio / 2,
            "rows": [{"card_y": top, "rail_y": rail_y, "band_top": band_top, "band_h": top + row_h - band_top}],
            "big": big_box, "top": (big_box[0], big_box[1], big_box[0] + big_w, big_box[1] + big_h), "area": box,
        }

    def _reserved_bottom(self, view, h):
        return round(h * .17) if view["phase"] in ("place", "reveal") else 0

    def _animation(self, view, since):
        stage = view.get("reveal_stage")
        flying = stage == "tokens" and since < self.tokens_end
        landing = stage == "answer" and since < LAND_TIME
        recap = since if view["phase"] == "recap" else RECAP_DONE
        return (int(since * 20) if flying or landing else -1,
                stage == "answer" and since >= RESULT_AT, int(recap * 15) if recap < RECAP_DONE else -1)

    def _draw(self, canvas, view, area, since):
        phase, stage = view["phase"], view.get("reveal_stage")
        if phase == "lobby":
            self.SCORING = scoring_lines(view["scoring"])
            self._draw_lobby(canvas, view, area)
        elif phase in ("place", "waiting") or (phase == "reveal" and stage == "tokens"):
            self._draw_placing(canvas, view, area, since)
        elif phase == "reveal":
            self._draw_answer(canvas, view, area, since)
        elif phase == "recap":      # the round scores, shared with Storyteller
            self._draw_table(canvas, view, area, since)
        elif phase == "finished":
            self._draw_table(canvas, view, area, 99.0)

    # ── layout ────────────────────────────────────────────────────────────
    def _layout(self, view, area):
        """Sizes for this turn: the card on top, then the timeline's rows, each with its columns, year
        plates, rail, and a band under the rail where picks land.

        It's sized for one more year than the timeline had before this card, so nothing resizes when
        it lands. A long timeline gets more rows when that keeps its cards clearly bigger.
        """
        x0, y0, x1, y1 = area
        width, height = x1 - x0, y1 - y0
        columns = len(view["timeline"])
        answered = view.get("inserted") is not None
        before = columns - (1 if answered and not view.get("stacked") else 0)
        slots = before + 1
        players = max(1, len(view.get("ballots") or []) or view["active_players"])
        token_rows = 1 if players <= 2 else 2     # token rows each gap keeps room for; more shrink to fit
        gap_y = round(height * .03)
        band_ratio = TOKEN_PX * (1 + GAP_RATIO) * (1.5 * token_rows + .3 * (token_rows + 1))
        stack_ratio = STACK_STEP * STACK_SHOWN
        row_ratio = stack_ratio + 1 / CARD_ASPECT + PLATE_RATIO + MARKER_RATIO + band_ratio
        smaller = height * BIG_SHARE * CARD_ASPECT * ROW_TO_BIG
        best = None
        for rows in range(1, MAX_ROWS + 1):
            per_row = math.ceil(slots / rows)
            per_width = width / (per_row + (per_row + 1) * GAP_RATIO)
            per_height = (height * (1 - BIG_SHARE) - rows * gap_y) / (rows * row_ratio)
            card_w = min(per_width, per_height, smaller)
            if best is None or card_w > best[2] * 1.1:      # another row only for clearly bigger cards
                best = (rows, per_row, card_w)
        rows, per_row, card_w = best
        card_w = max(20, int(card_w))
        gap_w = round(card_w * GAP_RATIO)
        card_h = round(card_w / CARD_ASPECT)
        plate_h = max(10, round(card_w * PLATE_RATIO))
        marker = max(12, round(card_w * MARKER_RATIO))
        stack_room = round(card_w * stack_ratio)
        row_min = stack_room + card_h + plate_h + gap_y // 3 + marker + round(card_w * band_ratio)
        top_h = big_h = max(40, min(height - rows * row_min - rows * gap_y, round(height * .55)))
        big_w = round(big_h * CARD_ASPECT)
        # Whatever height is left goes to the rows' token bands.
        row_h = (height - top_h - rows * gap_y) / rows
        row_list = []
        for row in range(rows):
            top = y0 + top_h + gap_y + row * (row_h + gap_y)
            card_y = round(top + stack_room)
            rail_y = card_y + card_h + plate_h + gap_y // 3 + marker // 2
            band_top = rail_y + marker // 2 + max(2, marker // 6)
            row_list.append({"card_y": card_y, "rail_y": rail_y, "band_top": band_top,
                             "band_h": round(top + row_h) - band_top})
        return {
            "card_w": card_w, "card_h": card_h, "gap_w": gap_w, "pitch": card_w + gap_w, "marker": marker,
            "plate_h": plate_h, "per_row": per_row, "rows": row_list, "center": (x0 + x1) / 2,
            "big": (round((x0 + x1 - big_w) / 2), y0 + (top_h - big_h) // 2, big_w, big_h),
            "top": (x0, y0, x1, y0 + top_h), "area": area,
        }

    def _places(self, layout, count):
        """Where count columns sit, [(x, row)], and each gap's centre, [(x, row)]. One row is centred;
        several share a left edge so the years read on from one row to the next. Each row starts
        with its gap marker, and the last row ends with one."""
        per_row, pitch, gap_w = layout["per_row"], layout["pitch"], layout["gap_w"]
        used = max(1, math.ceil(count / per_row))
        across = count if used == 1 else per_row
        left = layout["center"] - (across * pitch + gap_w) / 2
        columns = []
        for index in range(count):
            row, along = divmod(index, per_row)
            columns.append((round(left + gap_w + along * pitch), row))
        gaps = []
        for index in range(count + 1):
            if index < count:
                row, along = divmod(index, per_row)
            else:
                row, along = divmod(count - 1, per_row)
                along += 1
            gaps.append((left + gap_w / 2 + along * pitch, row))
        return columns, gaps

    def _column_band(self, layout, x, row, gap=None, by_gap=(), gap_rows=None):
        """The token column under a gap: (x, top, width, height). A gap whose neighbours on the same row
        have no picks spreads into their room, so a crowded gap keeps its names readable."""
        pitch, area = layout["pitch"], layout["area"]
        width = pitch - max(4, layout["gap_w"] // 4)
        left_x = x - width / 2
        if gap is not None:
            def free(other):
                return other not in by_gap and (gap_rows is None or gap_rows.get(other, row) == row)
            spare_left, spare_right = free(gap - 1), free(gap + 1)
            left_x -= pitch * .45 if spare_left else 0
            width += pitch * .45 * (spare_left + spare_right)
        right_x = min(left_x + width, area[2])
        left_x = max(left_x, area[0])
        band = layout["rows"][row]
        return round(left_x), band["band_top"], round(right_x - left_x), band["band_h"]

    def _picks_by_gap(self, view):
        by_gap = {}
        for pick in view.get("picks") or []:
            by_gap.setdefault(pick["gap"], []).append(pick["name"])
        return by_gap

    def _gap_tokens(self, x, top, w, band, names, labels=None, largest=None):
        """A gap's picks, as large as they'll go: one name per row, or packed side by side like the
        Storyteller board when that's bigger; long names are shortened only past a point."""
        if not names:
            return []
        labels = labels or {}
        packed = self._token_layout(x, top, w, band, names, labels)
        packed_px = min(round((rect[3] - rect[1]) / 1.5) for _n, _l, rect in packed)
        largest = min(largest or 99, self.fs(22), max(11, round(w * .2)))
        for px in range(largest, max(10, packed_px), -1):
            chip_h, gap = round(px * 1.5), max(2, round(px * .3))
            if len(names) * (chip_h + gap) > band:
                continue
            font = _font(px)
            if px > largest * .7 and any(_width(font, labels.get(name, name)) + px > w for name in names):
                continue        # whole names if a smaller size allows
            placed = []
            for row, name in enumerate(names):
                label = labels.get(name, name)
                chip_w = min(w, round(_width(font, label)) + px)
                left = x + (w - chip_w) // 2
                y = top + gap + row * (chip_h + gap)
                placed.append((name, label, (left, y, left + chip_w, y + chip_h)))
            return placed
        return packed

    def _all_gap_tokens(self, layout, by_gap, places, labels=None):
        """Every gap's tokens, {gap: [(name, label, rect)]}, all at one size so a busy gap matches the rest.
        places maps each picked gap to (x, row)."""
        gap_rows = {gap: row for gap, (_x, row) in places.items()}
        bands = {gap: self._column_band(layout, places[gap][0], places[gap][1], gap, by_gap, gap_rows)
                 for gap in by_gap}

        def place(largest=None):
            return {gap: self._gap_tokens(*bands[gap], names, labels, largest) for gap, names in by_gap.items()}

        placed = place()
        sizes = [round((rect[3] - rect[1]) / 1.5) for tokens in placed.values() for _n, _l, rect in tokens]
        return place(min(sizes)) if sizes and min(sizes) < max(sizes) else placed

    # ── pieces ────────────────────────────────────────────────────────────
    def _plate(self, draw, x, y, w, h, text, fill=PLATE_FILL, ink=(0, 0, 0, 255)):
        """The year under a column, large: it's what everyone places by."""
        draw.rectangle((x, y, x + w - 1, y + h - 1), fill=fill, outline=(0, 0, 0, 200), width=max(1, self.border // 2))
        font, text = _fit(text, h * .8, 8, w - max(4, h // 4))
        draw.text((x + w / 2, y + h / 2), text, font=font, fill=ink, anchor="mm")

    def _year_column(self, canvas, column, x, y, layout, highlight=None, fast=False, cards=None):
        """A year: its newest anime on top of a stack of the others, the year on a plate underneath."""
        cards = column["cards"] if cards is None else cards
        w, h, plate_h = layout["card_w"], layout["card_h"], layout["plate_h"]
        step = max(2, round(w * STACK_STEP))
        draw = ImageDraw.Draw(canvas)
        behind = min(len(cards) - 1, STACK_SHOWN)
        for depth in range(behind, 0, -1):          # the back of the stack first, peeking out up and right
            self._card(canvas, x + depth * step, y - depth * step, w, h, card=cards[-1 - depth], fast=fast)
        if highlight:
            width = max(3, round(self.border * 1.5))
            out = max(2, self.border) + width
            draw.rectangle((x - out, y - out, x + w - 1 + out, y + h + plate_h - 1 + out), outline=highlight, width=width)
        top = cards[-1]
        self._card(canvas, x, y, w, h, card=top, caption=top["title"], fast=fast, wrap=2)
        self._plate(draw, x, y + h, w, plate_h, str(column["year"]), fill=highlight or PLATE_FILL)
        if len(cards) > 1:      # how many anime share the year
            size = max(12, round(w * .28))
            box = (x + w - size, y, x + w, y + round(size * .8))
            draw.rectangle(box, fill=(0, 0, 0, 230))
            draw.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), f"×{len(cards)}", font=_font(size * .5),
                      fill=WHITE, anchor="mm")
        self.hitboxes.append(((x, y, x + w, y + h), top))

    def _marker(self, draw, x, rail_y, layout, letter, fill=None):
        radius = layout["marker"] / 2
        box = (x - radius, rail_y - radius, x + radius, rail_y + radius)
        if fill:
            draw.ellipse(box, fill=fill, outline=(0, 0, 0, 200), width=max(1, self.border // 2))
            ink = (0, 0, 0, 255)
        else:
            draw.ellipse(box, fill=(0, 0, 0, 225), outline=WHITE, width=max(2, self.border // 2 + 1))
            ink = WHITE
        draw.text((x, rail_y), letter, font=_font(radius * (1.1 if len(letter) == 1 else .8)), fill=ink, anchor="mm")

    def _rails(self, draw, layout, gaps):
        """One rail per row, from its first marker to its last."""
        ends = {}
        for x, row in gaps:
            low, high = ends.get(row, (x, x))
            ends[row] = (min(low, x), max(high, x))
        for row, (low, high) in ends.items():
            y = layout["rows"][row]["rail_y"]
            draw.line((low - layout["marker"], y, high + layout["marker"], y), fill=(255, 255, 255, 200),
                      width=max(2, self.border))

    def _big_card(self, canvas, view, layout, year_text="?"):
        """The card being placed, large, with its year hidden on its plate."""
        card = view["card"]
        x, y, w, h = layout["big"]
        plate_h = max(14, round(w * PLATE_RATIO * .8))
        self._card(canvas, x, y, w, h - plate_h, card=card, caption=card["title"], thick=True, wrap=3)
        self._plate(ImageDraw.Draw(canvas), x, y + h - plate_h, w, plate_h, year_text, fill=(0, 0, 0, 235), ink=WHITE)
        self.hitboxes.append(((x, y, x + w, y + h), card))

    # ── phases ────────────────────────────────────────────────────────────
    def _draw_placing(self, canvas, view, area, since, layout=None):
        """The card to place on top, the timeline below; picks wait in the strip, then fly to their gaps."""
        layout = layout or self._layout(view, area)
        timeline = view["timeline"]
        columns, gaps = self._places(layout, len(timeline))
        draw = ImageDraw.Draw(canvas)
        if view.get("card"):
            self._big_card(canvas, view, layout)
        self._rails(draw, layout, gaps)
        for column, (x, row) in zip(timeline, columns):
            self._year_column(canvas, column, x, layout["rows"][row]["card_y"], layout)
        for index, (x, row) in enumerate(gaps):
            self._marker(draw, x, layout["rows"][row]["rail_y"], layout, gap_letter(index))
        ballots = view.get("ballots") or []
        if view["phase"] == "place":
            self._draw_ballots(canvas, ballots)
            return
        if view["phase"] != "reveal":
            return
        # The picks stage: tokens fly from the strip to their gaps, then sit there.
        by_gap = self._picks_by_gap(view)
        placed = self._all_gap_tokens(layout, by_gap, {gap: gaps[gap] for gap in by_gap})
        targets = {}
        for gap, names in by_gap.items():
            for slot, name in enumerate(names):
                targets[name] = placed[gap][min(slot, len(placed[gap]) - 1)]
        slots, flights = self._token_flights(ballots, targets)
        if flights and since < self.tokens_end:
            self._draw_flights(canvas, since, slots, flights, targets)
            return
        for tokens in placed.values():
            for name, label, rect in tokens:
                self._token_chip(draw, rect, name, label)

    def _draw_answer(self, canvas, view, area, since, layout=None):
        """The card drops into its place, a new year opening up or onto its year's stack; the gaps
        around it light up and the points appear."""
        layout = layout or self._layout(view, area)
        timeline, inserted, stacked = view["timeline"], view["inserted"], view.get("stacked")
        before = [column for index, column in enumerate(timeline) if stacked or index != inserted]
        old_columns, old_gaps = self._places(layout, len(before))
        new_columns, new_gaps = self._places(layout, len(timeline))
        land = _smooth(since / LAND_TIME)
        draw = ImageDraw.Draw(canvas)
        rows = layout["rows"]

        def between(a, b, field):
            """A position moving from a to b ((x, row) each): its x, and its y on that row's field."""
            return a[0] + (b[0] - a[0]) * land, rows[a[1]][field] + (rows[b[1]][field] - rows[a[1]][field]) * land

        def destination(gap):
            """Where an old gap sits once the card is in (the new column itself for the gap it opened)."""
            if stacked or gap < inserted:
                return new_gaps[gap]
            if gap > inserted:
                return new_gaps[gap + 1]
            x, row = new_columns[inserted]
            return x + layout["card_w"] / 2, row

        self._rails(draw, layout, new_gaps)
        # The other years slide along to make room for a new one.
        new_order = new_columns if stacked else new_columns[:inserted] + new_columns[inserted + 1:]
        for index, (column, start, end) in enumerate(zip(before, old_columns, new_order)):
            if stacked and index == inserted:
                continue        # drawn below, with the card landing on it
            x, y = between(start, end, "card_y")
            self._year_column(canvas, column, round(x), round(y), layout, fast=land < 1)
        correct, close = set(view.get("correct") or []), set(view.get("close") or [])
        for gap in range(len(old_gaps)):
            if gap in correct and not stacked:
                continue        # the new year's column sits there now
            x, y = between(old_gaps[gap], destination(gap), "rail_y")
            fill = RIGHT_GREEN if gap in correct else CLOSE_AMBER if gap in close and land >= 1 else None
            self._marker(draw, x, y, layout, gap_letter(gap), fill)
        # The answered card drops from the top onto its column, framed in green once it's there.
        column = timeline[inserted]
        tx, row = new_columns[inserted]
        ty = rows[row]["card_y"]
        if land < 1:
            if stacked:
                self._year_column(canvas, column, tx, ty, layout, fast=True, cards=column["cards"][:-1])
            bx, by, bw, bh = layout["big"]
            full_h = layout["card_h"] + layout["plate_h"]
            w, h = round(bw + (layout["card_w"] - bw) * land), round(bh + (full_h - bh) * land)
            card = view["card"]
            self._card(canvas, round(bx + (tx - bx) * land), round(by + (ty - by) * land), w, h,
                       card=card, caption=card["title"], thick=True, fast=True, wrap=3)
        else:
            self._year_column(canvas, column, tx, ty, layout, highlight=RIGHT_GREEN)
            outcomes = {award["outcome"] for award in view.get("awards") or ()}
            # It lands with two bells if anyone placed it right, one if only one off, an "aww" if nobody did.
            self.frame_sound = ("slot_right" if "correct" in outcomes else "slot_close" if "close" in outcomes
                                else "slot_none", 0)
        # Picks stay with their gaps, showing what each scored: green for correct, amber for one off.
        picks = {pick["name"]: pick for pick in view.get("picks") or []}
        labels = {name: f"{name} +{pick['points']}" for name, pick in picks.items() if pick.get("points")}
        edges = {"correct": RIGHT_GREEN, "close": CLOSE_AMBER}
        by_gap = self._picks_by_gap(view)
        places = {}
        for gap in by_gap:
            end = destination(gap)
            places[gap] = (between(old_gaps[gap], end, "rail_y")[0], end[1] if land >= .5 else old_gaps[gap][1])
        for tokens in self._all_gap_tokens(layout, by_gap, places, labels).values():
            for name, label, rect in tokens:
                outcome = picks[name].get("outcome") if name in picks else None
                self._token_chip(draw, rect, name, label, edge=edges.get(outcome) if land >= 1 else None)
        if since >= RESULT_AT:
            self._draw_result(canvas, view, layout)

    def _draw_result(self, canvas, view, layout):
        """Who was correct or one off, in the space the card came from; a long list wraps onto more lines."""
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = layout["top"]
        awards = view.get("awards") or []
        px = max(12, min(self.fs(40), round((y1 - y0) * .14)))
        while True:
            font, pad = _font(px), round(px * .7)
            gap, line_h, chip_pad = round(px * .4), round(px * 1.7), 2 * round(px * .45)
            if not awards:
                break
            scoring = view["scoring"]
            groups = [(f"CORRECT  +{scoring['correct']}" if scoring["correct"] else "CORRECT", "correct", RIGHT_GREEN),
                      (f"ONE OFF  +{scoring['close']}" if scoring["close"] else "ONE OFF", "close", CLOSE_AMBER)]
            label_w = max(_width(font, title) for title, _outcome, _color in groups) + gap
            room = x1 - x0 - 2 * pad - label_w
            lines = []          # (label or None, colour, [names]) - continuation lines have no label
            for title, outcome, color in groups:
                names = [award["name"] for award in awards if award["outcome"] == outcome]
                row, used, label = [], 0, title
                for name in names:
                    size = min(room, _width(font, name) + chip_pad) + gap
                    if row and used + size > room:
                        lines.append((label, color, row))
                        row, used, label = [], 0, None
                    row.append(name)
                    used += size
                if row:
                    lines.append((label, color, row))
            box_h = 2 * pad + round(px * 1.3) + (len(lines) - 1) * line_h
            if box_h <= y1 - y0 or px <= 12:
                break
            px -= 2
        if not awards:
            text = "NO ONE GOT IT" if view.get("picks") else "NO PICKS"
            box_w = round(_width(font, text)) + 2 * pad
            mid = (y0 + y1) / 2
            ink = self._panel(draw, (round((x0 + x1 - box_w) / 2), round(mid - px), round((x0 + x1 + box_w) / 2),
                                     round(mid + px)))
            draw.text(((x0 + x1) / 2, mid), text, font=font, fill=ink, anchor="mm")
            return
        widths = [label_w + sum(min(room, _width(font, name) + chip_pad) + gap for name in names)
                  for _label, _color, names in lines]
        box_w = min(x1 - x0, round(max(widths)) + 2 * pad)
        bx, by = round((x0 + x1 - box_w) / 2), round((y0 + y1 - box_h) / 2)
        self._panel(draw, (bx, by, bx + box_w, by + box_h))
        cy = by + pad + round(px * .65)
        for label, color, names in lines:
            if label:
                draw.text((bx + pad, cy), label, font=font, fill=color, anchor="lm")
            x = bx + pad + round(label_w)
            for name in names:
                x += self._name_chip(draw, x, cy, name, font, width=min(round(room), round(_width(font, name)) + chip_pad)) + gap
            cy += line_h
