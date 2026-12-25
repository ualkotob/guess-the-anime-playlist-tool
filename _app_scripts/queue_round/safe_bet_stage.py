"""Safe Bet board on the mpv window: the namer's category, the bets coming in, the naming and the reveal.

While the namer picks, a panel says so (the three offers never show here). Then the chosen category sits in the
header while everyone bets: their tokens wait under the board and fill in as each bet comes in, never showing
the number. A big 3, 2, 1 counts down to the naming, and GO starts the clock. During the naming, the count and
what the namer is typing (and the search's results) are on the left, and the anime named so far fill the right,
the newest framed in gold. At the reveal, the bets turn over
one by one from the lowest, under the final count, and the winners light up; the right shows the answer that
didn't fit, if one did, and the best-known anime that fit but weren't named.
"""

from PIL import ImageDraw

from _app_scripts.queue_round import party_lobby
from _app_scripts.queue_round.party_stage import (
    CARD_ASPECT, RECAP_DONE, TILE_FILL, WHITE, PartyStage, _fit, _font, _grid, _mid_ink, _panel_colors, _smooth,
    _width,
)


HEADER = "Safe Bet"
INFO = "Safe Bet Info"
TURN = "Safe Bet Turn"
STRIP_SHARE = 0.13          # of the screen's height kept under the board for the bettors' tokens
SIDE_SHARE = 0.34           # the left column's share of the board, while naming...
REVEAL_SHARE = 0.42         # ...and at the reveal, with room for the bettors' names
NAME_SHRINK = 0.72          # the reveal's names shrink together, to this share of their size, before any is cut
POP_GROW = 0.25             # how much the count grows as an answer comes in
COUNT_POP = 0.35            # seconds each number of the countdown takes to settle in
GO_SECONDS = 0.9            # GO shows this long as the naming starts (until the first answer)
SHOWN_ANSWERS = 40          # the latest answers the board has room for
POP = 0.35                  # seconds a new answer takes to settle in
FLIP_AT = 0.7               # the reveal: when the first bet turns over...
FLIP_STEP = 0.45            # ...and the rest, one after another
GOLD = (255, 196, 40, 255)
RED = (229, 57, 53, 255)
BLACK = (0, 0, 0, 255)
ENDINGS = {"mistake": "WRONG ANSWER", "time": "TIME'S UP", "beat": "BEAT EVERY BET", "left": "THE NAMER LEFT"}
ENDING_CHIPS = {"mistake": (RED, WHITE), "beat": (GOLD, BLACK)}     # endings on a chip of their own


def points_text(points):
    return f"{points} PT" if points == 1 else f"{points} PTS"


def rules_lines(view):
    return (
        "Each round, one player is the **namer**: they secretly pick a category from three, then name as many "
        "anime as they can that fit it.",
        "Everyone else **bets** how many they'll name. Bets stay secret until the end of the turn, and you can "
        "change yours until betting ends.",
        "Search for each anime. One answer per franchise; dates, title letters, types and low scores check "
        "the selected anime.",
        "Dates use the **first release**. For title letters, English or Japanese titles count; use a specific title or alias.",
        f"After a **3, 2, 1** countdown, the namer has **{view['answer_seconds']} seconds** for each answer: every "
        "right one starts the clock again. The **first wrong answer** ends the turn, and so does the clock running "
        "out, or **naming more than every bet**.",
        "The namer changes every round, round the table.",
    )


def scoring_lines(view):
    scoring = view["scoring"]
    closest, exact = points_text(scoring["closest"]), points_text(scoring["exact"])
    return (f"**Closest bet without going over:** +{closest} (ties all score), +{exact} more if it's exact. "
            "A bet over the count scores nothing." if scoring["not_over"] else
            f"**Closest bet, over or under:** +{closest} (ties all score), +{exact} more if it's exact.",
            "**Namer:** Points depend on the share of submitted bets they exceed.",
            scoring["share_tiers"] + " points.",
            f"**Beat every bet:** +{points_text(scoring['perfect'])} extra "
            f"({points_text(4 * scoring['beat'] + scoring['perfect'])} total).")


def header_text(view):
    phase = view["phase"]
    if phase == "pick":
        return "CHOOSING A CATEGORY"
    if phase in ("bet", "ready", "run", "success", "result") and view.get("category"):
        return view["category"]["text"].upper()
    if phase == "recap":
        return "ROUND SCORES"
    return "FINAL STANDINGS" if phase == "finished" else "SAFE BET"


def info_text(view, join_url=""):
    if view["paused"] and view["phase"] not in ("finished", "lobby"):
        return "PAUSED"
    phase = view["phase"]
    missing = view["min_players"] - view["active_players"]
    need = f"NEED {missing} MORE PLAYER{'S' if missing > 1 else ''}" if missing > 0 else None
    namer = (view.get("namer") or "THE NAMER").upper()
    if phase == "lobby":
        return f"JOIN: {join_url}" if join_url else need or "JOIN ON THE PLAYER PAGE"
    if phase == "waiting":
        return need or (view["status"].rstrip(".").upper() if view.get("status") else "NEXT ROUND SOON")
    if phase == "pick":
        return f"{namer} IS PICKING A CATEGORY"
    if phase == "bet":
        return f"PLACE YOUR BETS · {view['bets_in']}/{view['betting']} IN"
    if phase == "ready":
        return f"BETS ARE IN · {namer} STARTS NAMING ON GO"
    if phase == "run":
        return f"{namer} IS NAMING · ONE WRONG ANSWER ENDS IT"
    if phase == "success":
        return f"{namer} BEAT EVERY BET!"
    if phase == "result":
        count = view["count"]
        return f"{ENDINGS.get(view.get('ending'), 'DONE')} · {count} NAMED"
    return None


def reveal_order(view):
    """The bettors at the reveal: bets lowest first (the order they turn over in), then anyone who didn't bet."""
    bettors = view.get("bettors") or []
    placed = sorted((bettor for bettor in bettors if bettor["bet"] is not None), key=lambda bettor: bettor["bet"])
    return placed + [bettor for bettor in bettors if bettor["bet"] is None]


def countdown(view):
    """The countdown's number (3, 2, 1) and how far into it (0 to 1) we are, from the game's clock (which stands
    still while paused)."""
    remaining = view.get("remaining") or 0.0
    number = max(1, int(-(-remaining // 1)))
    return number, min(1.0, max(0.0, number - remaining))


def flips_done(view):
    """Seconds into the reveal when the last bet has turned over."""
    placed = sum(bettor["bet"] is not None for bettor in view.get("bettors") or ())
    return FLIP_AT + max(0, placed - 1) * FLIP_STEP


class Stage(PartyStage):
    HEADER, INFO, TURN = HEADER, INFO, TURN
    CLOCKED_PHASES = ("run", "success")   # the answer timer starts again with each new answer
    SOUNDS = ("tick_3", "tick_2", "tick_1", "go", "tada")

    def header_text(self, view):
        return header_text(view)

    def info_text(self, view):
        return info_text(view, self.join_url)

    def _scene(self, view):
        # Each answer starts a scene of its own while naming, so the newest one pops in.
        return view["turn"], view["phase"], view["count"] if view["phase"] in ("run", "success") else 0

    def _cover_cards(self, view):
        if view["phase"] in ("run", "success"):
            return view["answers"][-SHOWN_ANSWERS:]
        if view["phase"] == "result":
            return ([view["mistake"]] if view.get("mistake") else []) + view["examples"]
        samples = view.get("rules_samples") or {}
        return samples["answers"] + [samples["mistake"]] if samples else []

    # ── the lobby ─────────────────────────────────────────────────────────
    def lobby_rules(self, view):
        """How to play in three pictures: the namer's choice of category, the secret bets, and the naming up to
        the answer that doesn't fit."""
        samples = view.get("rules_samples") or {}
        if not samples:
            return None
        scoring = view["scoring"]
        closest = ("**Closest bet** without going over (ties all score)" if scoring["not_over"] else
                   "**Closest bet**, over or under (ties all score)")
        return party_lobby.Rules(
            goal="Bet **how many anime** the namer can name in a category, and **name more** than every bet on "
                 "your turn.",
            steps=(("Each round, the **namer** secretly picks **a category** from three.",
                    lambda canvas, box: party_lobby.choices(self, canvas, box, samples["offers"],
                                                            ("",) * len(samples["offers"]), samples["picked"])),
                   ("Everyone else **bets** how many anime they'll name, in **secret**.",
                    lambda canvas, box: self._rules_bets(canvas, box, samples)),
                   (f"The namer names anime that fit, **{view['answer_seconds']} seconds** for each, until the "
                    "**first wrong one**.",
                    lambda canvas, box: self._rules_naming(canvas, box, samples))),
            scoring=(("pts", scoring["closest"], closest),
                     ("pts", scoring["exact"], "**Exactly right**, on top"),
                     ("pts", (scoring["beat"], 4 * scoring["beat"] + scoring["perfect"]) if scoring["beat"] else
                      scoring["perfect"], "**The namer**, by how many bets they beat")),
            ending=party_lobby.game_end(view))

    def _rules_bets(self, canvas, box, samples):
        """The category and the question, over the bettors' bets, each still face down."""
        x0, y0, x1, y1 = box
        k = party_lobby.scale(self)
        draw = ImageDraw.Draw(canvas)
        ink, mid = _panel_colors()[1], _mid_ink()
        namer, *bettors = party_lobby.SAMPLE_NAMES[:4]
        px, tile_h, gap = round(24 * k), round(90 * k), round(14 * k)
        height = round(px * 1.4 + px * 1.4 + gap + tile_h + gap * .6 + px * 1.2)
        if height > y1 - y0:            # (a short box: everything shrinks together)
            px, tile_h, gap = (round(value * (y1 - y0) / height) for value in (px, tile_h, gap))
            height = y1 - y0
        top = round((y0 + y1 - height) / 2)
        font, text = _fit(samples["offers"][samples["picked"]], px, 8, x1 - x0)
        draw.text(((x0 + x1) / 2, top + px * .7), text, font=font, fill=ink, anchor="mm")
        top += round(px * 1.4)
        small = _font(px * .8)
        question = [("HOW MANY WILL", None), (namer, "chip"), ("NAME?", None)]
        space = round(px * .35)
        widths = [self._chip_width(part, small) if kind else _width(small, part) for part, kind in question]
        x = (x0 + x1 - sum(widths) - space * (len(widths) - 1)) / 2
        for (part, kind), part_w in zip(question, widths):
            if kind:
                self._name_chip(draw, round(x), top + px * .7, part, small)
            else:
                draw.text((x, top + px * .7), part, font=small, fill=mid, anchor="lm")
            x += part_w + space
        top += round(px * 1.4) + gap
        tile_w = round(tile_h * .8)
        step = tile_w + round(gap * 2.5)
        left = round((x0 + x1 - step * (len(bettors) - 1) - tile_w) / 2)
        name_font = _font(px * .85)
        for index, name in enumerate(bettors):
            x = left + index * step
            self._value_box(draw, (x, top, x + tile_w, top + tile_h), "?", TILE_FILL, WHITE)
            chip_w = self._chip_width(name, name_font)
            self._name_chip(draw, round(x + (tile_w - chip_w) / 2), top + tile_h + gap * .6 + px * .6, name,
                            name_font)

    def _rules_naming(self, canvas, box, samples):
        """The count, with how the turn ended, over the anime named: the right ones, then the one that doesn't
        fit."""
        x0, y0, x1, y1 = box
        k = party_lobby.scale(self)
        draw = ImageDraw.Draw(canvas)
        ink, mid = _panel_colors()[1], _mid_ink()
        answers = samples["answers"]
        px = round(20 * k)
        top = self._count_header(draw, {"count": len(answers), "ending": "mistake"}, (x0, y0, x1), px, ink, mid)
        cards = [(anime, False) for anime in answers] + [(samples["mistake"], True)]
        frame = max(2, self.border) + max(3, round(self.border * 1.5))     # (as far as _frame reaches out)
        card_w, card_h, positions = _grid(len(cards), (x0, top, x1, y1), CARD_ASPECT, max(round(10 * k), 2 * frame))
        for (anime, mistake), (x, y) in zip(cards, positions):
            if mistake:
                self._frame(draw, x, y, card_w, card_h, RED)
                self._card(canvas, x, y, card_w, card_h, card=anime, caption=anime["title"], plate="WRONG",
                           plate_colors=(RED, WHITE), wrap=2)
            else:
                self._card(canvas, x, y, card_w, card_h, card=anime, caption=anime["title"], wrap=2)

    def _reserved_bottom(self, view, h):
        return round(h * STRIP_SHARE) if view["phase"] in ("pick", "bet", "ready", "run", "success") else 0

    def _animation(self, view, since):
        phase = view["phase"]
        recap = since if phase == "recap" else RECAP_DONE
        parts = [int(recap * 15) if recap < RECAP_DONE else -1]
        if phase in ("ready", "run"):
            typing = view.get("typing")
            parts.append((typing["query"], tuple(typing["titles"])) if typing else None)
        if phase == "ready":
            number, into = countdown(view)
            parts.append((number, int(into / COUNT_POP * 12) if into < COUNT_POP else -1))
        elif phase in ("run", "success"):
            parts.append(int(since / POP * 12) if since < POP else -1)
            parts.append(since < GO_SECONDS and not view["count"])
        elif phase == "result":
            parts.append(int(since * 12) if since < flips_done(view) + .6 else -1)
        return tuple(parts)

    def _draw(self, canvas, view, area, since):
        phase = view["phase"]
        if phase == "lobby":
            self.RULES, self.SCORING = rules_lines(view), scoring_lines(view)
            self._draw_lobby(canvas, view, area)
        elif phase in ("recap", "finished"):
            self._draw_table(canvas, view, area, since if phase == "recap" else RECAP_DONE)
        elif phase == "pick":
            self._draw_pick(canvas, view, area)
        elif phase == "bet":
            self._draw_bet(canvas, view, area)
            self._draw_strip(canvas, view)
        elif phase == "ready":
            left, right = self._columns(area)
            self._draw_count(canvas, view, left, since)
            number, into = countdown(view)
            self.frame_sound = (f"tick_{number}", number)      # each number its own pitch, rising to GO
            self._draw_countdown(canvas, right, str(number), 1 + POP_GROW * (1 - _smooth(into / COUNT_POP)))
            self._draw_strip(canvas, view)
        elif phase in ("run", "success"):
            left, right = self._columns(area)
            self._draw_count(canvas, view, left, since)
            if phase == "success":
                self.frame_sound = ("tada", 0)
                self._draw_answers(canvas, view, right, since)
            elif since < GO_SECONDS and not view["count"]:
                self.frame_sound = ("go", 0)
                self._draw_countdown(canvas, right, "GO!", 1 + POP_GROW * (1 - _smooth(since / COUNT_POP)))
            else:
                self._draw_answers(canvas, view, right, since)
            self._draw_strip(canvas, view)
        elif phase == "result":
            left, right = self._columns(area, REVEAL_SHARE)
            self._draw_bets(canvas, view, left, since)
            self._draw_reveal(canvas, view, right)

    # ── layout ────────────────────────────────────────────────────────────
    @staticmethod
    def _columns(area, share=SIDE_SHARE):
        x0, y0, x1, y1 = area
        side = round((x1 - x0) * share)
        gap = round((x1 - x0) * .03)
        return (x0, y0, x0 + side, y1), (x0 + side + gap, y0, x1, y1)

    def _chip_width(self, name, font):
        return round(_width(font, name)) + 2 * round(font.size * .45)

    def _message(self, canvas, area, rows):
        """A panel in the middle of the board: rows of [(text, "ink" or "mid") or ("chip", name)], each with a
        size share, laid out on lines and shrunk to fit."""
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = area
        width = round((x1 - x0) * .72)
        px = self.fs(52)
        while True:
            pad = round(px * .9)
            heights = [round(px * share * 1.6) for share, _parts in rows]
            widths = [sum(self._chip_width(value, _font(px * share)) if kind == "chip"
                          else _width(_font(px * share), value) for kind, value in parts)
                      + round(px * share * .4) * (len(parts) - 1) for share, parts in rows]
            if (max(widths) <= width - 2 * pad and sum(heights) + 2 * pad <= y1 - y0) or px <= 14:
                break
            px -= 2
        box_h = sum(heights) + 2 * pad
        top = y0 + (y1 - y0 - box_h) // 2
        left = x0 + (x1 - x0 - width) // 2
        ink = self._panel(draw, (left, top, left + width, top + box_h))
        mid = _mid_ink()
        y = top + pad
        for (share, parts), row_h, row_w in zip(rows, heights, widths):
            font = _font(px * share)
            space = round(px * share * .4)
            x = left + (width - min(row_w, width - 2 * pad)) / 2
            for kind, value in parts:
                if kind == "chip":
                    x += self._name_chip(draw, round(x), y + row_h / 2, value, font, width=width - 2 * pad) + space
                else:
                    font_fit, text = _fit(value, font.size, 10, width - 2 * pad)
                    draw.text((x, y + row_h / 2), text, font=font_fit, fill=ink if kind == "ink" else mid, anchor="lm")
                    x += _width(font_fit, text) + space
            y += row_h

    # ── picking and betting ───────────────────────────────────────────────
    def _draw_pick(self, canvas, view, area):
        self._message(canvas, area, [
            (1.0, [("chip", view["namer"] or "The namer")]),
            (.8, [("ink", "is picking a category")]),
            (.55, [("mid", "from three only they can see")]),
        ])

    def _draw_bet(self, canvas, view, area):
        self._message(canvas, area, [
            (1.0, [("ink", "HOW MANY WILL"), ("chip", view["namer"] or "The namer"), ("ink", "NAME?")]),
            (.55, [("mid", "Bets stay secret until the end of the turn")]),
        ])

    def _draw_strip(self, canvas, view):
        """Each bettor's token, filled in once they've bet (never showing the bet)."""
        self._draw_ballots(canvas, [{"name": bettor["name"], "voted": bettor["in"]}
                                    for bettor in view.get("bettors") or ()])

    # ── naming ────────────────────────────────────────────────────────────
    def _draw_count(self, canvas, view, box, since):
        """The namer and their count, then what they're typing and what the search shows them."""
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = box
        width, height = x1 - x0, y1 - y0
        ink = self._panel(draw, box)
        mid = _mid_ink()
        px = max(12, min(self.fs(30), round(width * .075)))
        pad = round(px * .8)
        font = _font(px)
        chip_mid = y0 + pad + px * .7
        self._name_chip(draw, x0 + pad, chip_mid, view["namer"] or "The namer", font, width=width - 2 * pad)
        split = y0 + round(height * .52)
        label_font = _font(px * .8)
        label_base = split - round(pad * .9)
        draw.text(((x0 + x1) / 2, label_base), "NAMED", font=label_font, fill=mid, anchor="ms")
        # The count fills the room between the chip and its label, even as it grows with a new answer.
        room = (x0 + pad, chip_mid + px * .62 + pad * .6, x1 - pad, label_base - label_font.size * .75 - pad * .6)
        pop = 1 + POP_GROW * (1 - _smooth(since / POP)) if view["count"] else 1
        success = view["phase"] == "success"
        self._number(draw, room, str(view["count"]), GOLD if success else ink,
                     min(round(height * .3), round(width * .42)), pop)
        draw.line((x0 + pad, split, x1 - pad, split), fill=mid, width=max(1, self.border // 2))

        if success:
            cx = (x0 + x1) / 2
            cy = (split + y1) / 2
            for text, offset, scale, color in (("BEAT EVERY BET!", -.65, 1.45, GOLD),
                                                 ("Last answer correct", .85, .8, ink)):
                font, text = _fit(text, px * scale, 10, width - 2 * pad)
                draw.text((cx, cy + offset * px), text, font=font, fill=color, anchor="mm")
            return

        # The search box, as the namer sees it, and the results under it.
        top = split + pad
        draw.text((x0 + pad, top), "SEARCHING", font=_font(px * .7), fill=mid)
        top += round(px * 1.1)
        box_h = round(px * 1.8)
        draw.rectangle((x0 + pad, top, x1 - pad, top + box_h), fill=WHITE, outline=BLACK, width=max(1, self.border // 2))
        typing = view.get("typing")
        query = typing["query"] if typing else ""
        inner = width - 2 * pad - round(px * .9)
        shown = query
        while shown and _width(font, "…" + shown + "|") > inner:      # a long search shows its end, being typed
            shown = shown[1:]
        text = ("…" if shown != query else "") + shown + "|"
        draw.text((x0 + pad + round(px * .45), top + box_h / 2), text, font=font, fill=BLACK, anchor="lm")
        top += box_h + round(px * .5)
        row_h = round(px * 1.25)
        small = round(px * .82)
        for title in (typing["titles"] if typing else [])[:max(0, (y1 - pad - top) // row_h)]:
            row_font, row = _fit(title, small, 10, width - 2 * pad)
            draw.text((x0 + pad, top + row_h / 2), row, font=row_font, fill=ink, anchor="lm")
            top += row_h

    def _draw_countdown(self, canvas, box, text, grow):
        """The countdown to the naming, big, in a panel: 3, 2, 1, then GO in gold as the clock starts."""
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = box
        inset = round((y1 - y0) * .08)
        top, bottom = y0 + inset, y1 - inset
        ink = self._panel(draw, (x0, top, x1, bottom))
        px = self.fs(34)
        go = not text.isdigit()
        if not go:
            draw.text(((x0 + x1) / 2, top + px * 1.4), "THE CLOCK STARTS IN", font=_font(px), fill=_mid_ink(),
                      anchor="mm")
        room = (x0 + px, top + px * (1.2 if go else 2.6), x1 - px, bottom - px * 1.2)
        self._number(draw, room, text, GOLD if go else ink, bottom - top, grow,
                     stroke=max(2, round(px * .12)) if go else 0)

    def _draw_answers(self, canvas, view, box, since):
        """The anime named so far, the newest framed in gold (popping in as it arrives)."""
        answers = view["answers"][-SHOWN_ANSWERS:]
        x0, y0, x1, y1 = box
        if not answers:
            draw = ImageDraw.Draw(canvas)
            mid_y = (y0 + y1) // 2
            px = self.fs(34)
            panel = (x0, mid_y - px * 2, x1, mid_y + px * 2)
            self._panel(draw, panel)
            draw.text(((x0 + x1) / 2, mid_y), _fit("The anime they name show up here", px, 10, (x1 - x0) * .9)[1],
                      font=_font(px), fill=_mid_ink(), anchor="mm")
            return
        gap = max(4, round((y1 - y0) * .025))
        card_w, card_h, positions = _grid(len(answers), box, CARD_ASPECT, gap, max_height=(y1 - y0) * .62)
        newest = len(answers) - 1
        for index, (anime, (x, y)) in enumerate(zip(answers, positions)):
            if index == newest:
                continue
            self._card(canvas, x, y, card_w, card_h, card=anime, caption=anime["title"])
            self.hitboxes.append(((x, y, x + card_w, y + card_h), anime))
        x, y = positions[newest]
        grow = 1 + .3 * (1 - _smooth(since / POP))
        w, h = round(card_w * grow), round(card_h * grow)
        x, y = x - (w - card_w) // 2, y - (h - card_h) // 2
        self._frame(ImageDraw.Draw(canvas), x, y, w, h, GOLD)
        self._card(canvas, x, y, w, h, card=answers[newest], caption=answers[newest]["title"], fast=grow > 1)
        self.hitboxes.append(((x, y, x + w, y + h), answers[newest]))

    @staticmethod
    def _number(draw, room, text, ink, most_px, grow=1.0, stroke=0):
        """A big number (or word) centred in room by its ink (digits sit high in their line), as big as most_px or
        as fits with room to grow by POP_GROW; stroke outlines it in black."""
        x0, y0, x1, y1 = room
        probe = _font(100)
        left, top, right, bottom = probe.getbbox(text, anchor="ls")
        scale = 1 + POP_GROW
        px = max(10, min(most_px, (y1 - y0) / scale / max(1, bottom - top) * 100,
                         (x1 - x0) / scale / max(1, right - left) * 100))
        font = _font(px * grow)
        left, top, right, bottom = font.getbbox(text, anchor="ls", stroke_width=stroke)
        draw.text(((x0 + x1) / 2 - (left + right) / 2, (y0 + y1) / 2 - (top + bottom) / 2), text, font=font, fill=ink,
                  anchor="ls", stroke_width=stroke, stroke_fill=BLACK)

    # ── the reveal ────────────────────────────────────────────────────────
    def _value_box(self, draw, rect, text, fill, ink):
        draw.rectangle(rect, fill=fill, outline=BLACK, width=max(1, self.border // 2))
        x0, y0, x1, y1 = rect
        font, text = _fit(text, (y1 - y0) * .62, 8, x1 - x0 - 4)
        draw.text(((x0 + x1) / 2, (y0 + y1) / 2), text, font=font, fill=ink, anchor="mm")

    def _points_chip(self, draw, right, mid, height, text):
        """Points on a gold chip of their own, ending at right; returns its left edge."""
        font = _font(height * .62)
        width = round(_width(font, text) + height * .6)
        draw.rectangle((right - width, round(mid - height / 2), right, round(mid + height / 2)), fill=GOLD)
        draw.text((right - width / 2, mid), text, font=font, fill=BLACK, anchor="mm")
        return right - width

    def _draw_bets(self, canvas, view, box, since):
        """The final count and how the turn ended, then every bet turning over, lowest first; the winners'
        points once they're all over."""
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = box
        width, height = x1 - x0, y1 - y0
        ink = self._panel(draw, box)
        mid = _mid_ink()
        px = max(12, min(self.fs(30), round(width * .062)))
        pad = round(px * .9)
        top = self._count_header(draw, view, (x0 + pad, y0 + round(pad * 1.2), x1 - pad), px, ink, mid)
        draw.line((x0 + pad, top, x1 - pad, top), fill=mid, width=max(1, self.border // 2))
        top += round(pad * .7)

        count = view["count"]
        bettors = reveal_order(view)
        rows = 1 + len(bettors)
        row_h = max(14, min(round(px * 1.75), (y1 - pad - top) // max(1, rows)))
        size = min(px, row_h / 1.7)
        small = _font(size * .78)
        settled = since >= flips_done(view) + .2
        not_over = view["scoring"]["not_over"]
        box_w = round(row_h * 1.5)
        chip_h = row_h * .7
        gap = round(px * .4)
        right = x1 - pad

        def points_width(text):
            return round(_width(_font(chip_h * .62), text) + chip_h * .6)

        # What each row ends up showing on the right, worked out now so the names don't move as the bets turn.
        namer_points = view.get("namer_points")
        namer_label = "NAMER"
        rows_right = [right - (points_width(f"+{namer_points}") + gap if namer_points else 0)
                      - round(_width(small, namer_label)) - gap]
        finals = []
        for bettor in bettors:
            bet = bettor["bet"]
            if bet is None:
                final = ("text", "NO BET")
            elif bettor["points"]:
                final = ("points", f"+{bettor['points']}{' EXACT' if bet == count else ''}")
            elif not_over and bet > count:
                final = ("text", "OVER")
            elif not not_over:
                final = ("text", f"{abs(bet - count)} OFF")
            else:
                final = None
            finals.append(final)
            edge = right if bet is None else right - box_w - gap
            if final and bet is not None:
                edge -= (points_width(final[1]) if final[0] == "points" else round(_width(small, final[1]))) + gap
            elif final:
                edge -= round(_width(small, final[1])) + gap
            rows_right.append(edge)

        # The names shrink together, as far as NAME_SHRINK, so the longest fits its row; past that it's cut.
        names = [view["namer"] or "The namer"] + [bettor["name"] for bettor in bettors]
        room = [edge - (x0 + pad) for edge in rows_right]

        def all_fit(name_px):
            font = _font(name_px)
            return all(_width(font, name) + 2 * round(font.size * .45) <= space for name, space in zip(names, room))

        name_px = int(size)
        while name_px > max(10, size * NAME_SHRINK) and not all_fit(name_px):
            name_px -= 1
        font = _font(name_px)

        def row(index, name):
            mid_y = top + index * row_h + row_h / 2
            chip_w = self._name_chip(draw, x0 + pad, mid_y, name, font, width=max(font.size * 2, room[index]))
            return mid_y, chip_w

        mid_y, chip_w = row(0, names[0])
        draw.text((x0 + pad + chip_w + gap, mid_y), namer_label, font=small, fill=mid, anchor="lm")
        if settled and namer_points:
            self._points_chip(draw, right, mid_y, chip_h, f"+{namer_points}")
        placed = 0
        for index, (bettor, final) in enumerate(zip(bettors, finals), 1):
            mid_y, _chip_w = row(index, bettor["name"])
            value = (right - box_w, round(mid_y - row_h * .36), right, round(mid_y + row_h * .36))
            if bettor["bet"] is None:
                draw.text((right, mid_y), final[1], font=small, fill=mid, anchor="rm")
                continue
            flipped = since >= FLIP_AT + placed * FLIP_STEP
            placed += 1
            if not flipped:
                self._value_box(draw, value, "?", TILE_FILL, WHITE)
                continue
            won = settled and bettor["points"]
            bust = not_over and bettor["bet"] > count       # over the count, under the old rule: out of it
            self._value_box(draw, value, str(bettor["bet"]), GOLD if won else TILE_FILL,
                            BLACK if won else (*WHITE[:3], 120 if bust else 255))
            if settled and final:                           # the points, or why it lost: over, or how far off
                if final[0] == "points":
                    self._points_chip(draw, value[0] - gap, mid_y, chip_h, final[1])
                else:
                    draw.text((value[0] - gap, mid_y), final[1], font=small, fill=mid, anchor="rm")

    def _count_header(self, draw, view, span, px, ink, mid):
        """The final count, big, with NAMED and how the turn ended beside it, centred in span (x0, top, x1);
        returns the y under it."""
        x0, top, x1 = span
        count = str(view["count"])
        number_font = _font(min(px * 3.6, (x1 - x0) * .3))
        left, ink_top, ink_right, ink_bottom = number_font.getbbox(count, anchor="ls")
        number_w, number_h = ink_right - left, ink_bottom - ink_top
        gap = round(px * .6)
        label_font = _font(px)
        ending = view.get("ending")
        text = ENDINGS.get(ending, "")
        chip = ENDING_CHIPS.get(ending)
        stack_room = x1 - x0 - number_w - gap
        end_font, text = _fit(text, px * .8, 9, stack_room - (px * .8 if chip else 0)) if text else (None, "")
        end_w = round(_width(end_font, text) + (end_font.size if chip else 0)) if text else 0
        end_h = round(end_font.size * 1.5) if text else 0
        stack_w = max(round(_width(label_font, "NAMED")), end_w)
        left_x = x0 + max(0, (x1 - x0 - number_w - gap - stack_w) // 2)
        draw.text((left_x - left, top - ink_top), count, font=number_font, fill=ink, anchor="ls")
        stack_x = left_x + number_w + gap
        middle = top + number_h / 2
        label_y = middle - (end_h / 2 + px * .15 if text else 0)
        draw.text((stack_x, label_y), "NAMED", font=label_font, fill=ink, anchor="lm")
        if text:
            chip_top = round(label_y + px * .55 + px * .2)
            if chip:
                fill, color = chip
                draw.rectangle((stack_x, chip_top, stack_x + end_w, chip_top + end_h), fill=fill)
                draw.text((stack_x + end_w / 2, chip_top + end_h / 2), text, font=end_font, fill=color, anchor="mm")
            else:
                draw.text((stack_x, chip_top + end_h / 2), text, font=end_font, fill=mid, anchor="lm")
        return round(top + number_h + px * .9)

    def _draw_reveal(self, canvas, view, box):
        """The answer that didn't fit, if one did, and the best-known anime that fit but weren't named."""
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = box
        px = self.fs(30)
        known = view.get("known")
        heading = f"{known} WELL-KNOWN ANIME FIT" if known is not None else "ANIME THAT FIT"
        examples = view.get("examples") or []
        if examples:
            heading += " · SOME NOT NAMED"
        bar_h = round(px * 2)
        ink = self._panel(draw, (x0, y0, x1, y0 + bar_h))
        font, text = _fit(heading, px, 10, x1 - x0 - px)
        draw.text(((x0 + x1) / 2, y0 + bar_h / 2), text, font=font, fill=ink, anchor="mm")
        cards = ([("mistake", view["mistake"])] if view.get("mistake") else []) + [("example", a) for a in examples]
        if not cards:
            return
        area = (x0, y0 + bar_h + round(px * .8), x1, y1)
        gap = max(6, round((x1 - x0) * .025))
        card_w, card_h, positions = _grid(len(cards), area, CARD_ASPECT, gap, max_height=(y1 - y0) * .6)
        for (kind, anime), (x, y) in zip(cards, positions):
            if kind == "mistake":
                self._frame(draw, x, y, card_w, card_h, RED)
                self._card(canvas, x, y, card_w, card_h, card=anime, caption=anime["title"], plate="DOESN'T FIT",
                           plate_colors=(RED, WHITE), wrap=2)
            else:
                self._card(canvas, x, y, card_w, card_h, card=anime, caption=anime["title"], wrap=2)
            self.hitboxes.append(((x, y, x + card_w, y + card_h), anime))
