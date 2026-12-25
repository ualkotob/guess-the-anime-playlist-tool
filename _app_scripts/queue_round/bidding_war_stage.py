"""Bidding War board on the mpv window. The header is the lot number; the anime up for bid is a large cover with its
title on it, and beside it the top bid, as large as it goes, and who holds it. The next lot waits small at the right,
apart. The players sit in a strip underneath with their last bid on this lot (credits stay secret).

Each bid pops the price in on a flash of the bidder's colour. Once someone holds the top bid, the last three seconds
pop up GOING ONCE, GOING TWICE, LAST CHANCE. A sale pops up SOLD!, stamps the cover and hangs the price on it, then
shows the buyer, the points it earned them and the goals in play on it, never whose. The strip leaves its room to the
info popup while a sale shows. Out of credits, the lots left are stamped UNSOLD one after another. The final standings
are the reveal: a row each, with the player's two goals face down beside the covers they bought; the goals flip over
row by row, from last place up to the winner, and each cover gets what it earned. Which goal is the easy one to spot
is never said: players see each goal's points only.
"""

import math

from PIL import Image, ImageDraw

from _app_scripts.queue_round import party_lobby
from _app_scripts.queue_round.party_sounds import BID_STEPS
from _app_scripts.queue_round.party_stage import (
    CAPTION_RATIO, CARD_ASPECT, IMAGE_ASPECT, LABEL_INK, MUTED, RECAP_DONE, TICK_GREEN, WHITE, PartyStage, _fit, _font, _grid, _mid_ink, _smooth,
    _width,
)


HEADER = "Bidding War"
INFO = "Bidding War Info"
TURN = "Bidding War Turn"
POP = 0.35              # a new bid popping in
POINTS_AT = 0.7         # a sale: the stamp, then the points...
TAGS_AT = 1.3           # ...then the goals in play on it
FLIP_AT = 0.8           # the final standings: the first row's goals flip over...
FLIP_EACH = 0.5         # ...then the next row up, after this...
FLIP_TIME = 0.3         # ...each flip taking this long
WIDE_ROWS = 6           # more players than this: the standings take two columns
GOING = {3: "GOING ONCE…", 2: "GOING TWICE…", 1: "LAST CHANCE…"}
SOLD_RED = (205, 40, 40, 235)
UNSOLD_GREY = (90, 90, 90, 235)
GOLD = (240, 185, 40, 255)
GOING_FILL = {3: (255, 214, 64, 255), 2: (255, 160, 40, 255), 1: (255, 96, 48, 255)}
TAG_CREAM = (252, 244, 220, 255)
BLACK = (0, 0, 0, 255)
STRIP_SHARE = 0.21      # of the screen's height under the lot: the players, then the info popup


def points_text(points):
    return f"{points} PT" if points == 1 else f"{points} PTS"


def rules_lines(view):
    scoring = view["scoring"]
    return (
        "Anime from the playlist go up for auction **one at a time**, each with its theme.",
        "You have **two secret goals**: AniList tags or genres, like **Mecha** or **Time Manipulation**. "
        "Buy the anime that carry them.",
        f"You have **{scoring['credits']} credits** per auction. Each bid restarts the clock; "
        "the top bid when it runs out buys the anime.",
        "At the end of each auction, goals and credits are revealed. The next auction deals new goals and credits.",
    )


def goal_points_text(scoring):
    """What a goal is worth, without saying which goal is which: "+2 or +3 points", or "+2 points" for both."""
    easy, hard = sorted((scoring["easy"], scoring["hard"]))
    return f"+{points_text(easy)}" if easy == hard else f"+{easy} or +{points_text(hard)}"


def scoring_lines(scoring):
    lines = [
        f"**Each of your goals** on an anime you buy: {goal_points_text(scoring)}, as your page shows.",
        f"**Both on one anime:** +{points_text(scoring['easy'] + scoring['hard'])}.",
    ]
    if scoring["savings"]:
        lines.append(f"**Most credits left in each auction:** +{points_text(scoring['savings'])}. Ties all score. "
                     "If everyone spends all their credits, nobody gets the bonus.")
    return tuple(lines)


def header_text(view):
    phase = view["phase"]
    if phase in ("bidding", "sold") and view.get("lot"):
        return f"LOT {view['lot']['number']} OF {view['lot']['of']}"
    return {"lobby": "BIDDING WAR", "briefing": "CHECK YOUR GOALS", "unsold": "OUT OF CREDITS",
            "waiting": "NEXT AUCTION", "recap": "AUCTION RESULTS",
            "finished": "FINAL STANDINGS"}.get(phase, "BIDDING WAR")


def info_text(view, join_url=""):
    phase = view["phase"]
    if view["paused"] and phase not in ("finished", "lobby"):
        return "PAUSED"
    missing = view["min_players"] - view["active_players"]
    need = f"NEED {missing} MORE PLAYER{'S' if missing > 1 else ''}" if missing > 0 else None
    if phase == "lobby":
        if view.get("status"):
            return view["status"].rstrip(".").upper()
        return f"JOIN: {join_url}" if join_url else need or "JOIN ON THE PLAYER PAGE"
    if phase == "briefing":
        return "YOUR GOALS ARE ON THE PLAYER PAGE"
    if phase == "bidding":
        return "BID ON THE PLAYER PAGE"
    if phase == "waiting":
        return need or "NEXT AUCTION SOON"
    if phase == "recap":
        return "FINAL STANDINGS NEXT" if view.get("last_turn") else "NEW GOALS AND CREDITS NEXT AUCTION"
    return None     # a sale: the info popup has this space


def going(view):
    """The countdown once someone holds the top bid: 3, 2, 1 in the last seconds, else None."""
    if view["phase"] != "bidding" or not view.get("leader") or view["paused"] or view["remaining"] is None:
        return None
    seconds = math.ceil(view["remaining"])
    return seconds if 1 <= seconds <= 3 else None


class Stage(PartyStage):
    HEADER, INFO, TURN = HEADER, INFO, TURN
    CLOCKED_PHASES = ("briefing", "bidding", "sold", "unsold", "recap")
    SOUNDS = ("card_up", *(f"bid_{step}" for step in range(1, BID_STEPS + 1)), "gavel", "tick_3", "tick_2", "tick_1", "right", "nobody", "tada")

    def header_text(self, view):
        return header_text(view)

    def info_text(self, view):
        return info_text(view, self.join_url)

    def turn_text(self, view):
        if not view["round"]:
            return None
        limit = view["ends"]["rounds"]
        return f"AUCTION {view['round']}/{limit}" if limit else f"AUCTION {view['round']}"

    def _scene(self, view):
        return view["turn"], view["phase"], view.get("bids")

    def _cover_cards(self, view):
        cards = [card for card in (view.get("lot"), view.get("next"), view.get("after")) if card]
        cards += view.get("unsold") or []
        for player in view.get("everyone") or []:
            cards += player["bought"]
        samples = view.get("rules_samples") or {}
        return cards + ([samples["lot"]] if samples else [])

    def _animation(self, view, since):
        phase = view["phase"]
        if phase == "bidding":
            count = going(view)
            popping = count and count - view["remaining"] < POP
            return int(since * 20) if since < POP else -1, count, int(view["remaining"] * 20) if popping else -1
        if phase == "sold":
            popping = since < POP or POINTS_AT <= since < POINTS_AT + POP
            return (since >= POINTS_AT) + (since >= TAGS_AT), int(since * 20) if popping else -1
        if phase == "unsold":
            return self._stamped(view, since)
        if self._show_details(view):
            flips = self._flips(view)
            flipping = any(0 <= since - at < FLIP_TIME for at in flips)
            return sum(since >= at for at in flips), int(since * 20) if flipping else -1
        recap = since if phase == "recap" else RECAP_DONE
        return int(recap * 15) if recap < RECAP_DONE else -1

    @staticmethod
    def _flips(view):
        """When each row's goals flip over (in standings order): last place first, the winner last."""
        count = len(view["everyone"])
        return [FLIP_AT + (count - 1 - index) * FLIP_EACH for index in range(count)]

    @staticmethod
    def _show_details(view):
        return bool(view.get("everyone")) and (view["phase"] == "recap" or
                                              (view["phase"] == "finished" and view["auction_index"] <= 1))

    @staticmethod
    def _stamped(view, since):
        from _app_scripts.queue_round.bidding_war_game import UNSOLD_STEP

        return min(len(view.get("unsold") or []), int(since / UNSOLD_STEP) + 1)

    def _reserved_bottom(self, view, h):
        # Kept through the whole auction, so the lot never moves under the players or the info popup.
        return round(h * STRIP_SHARE) if view["phase"] in ("bidding", "sold") else 0

    def _draw(self, canvas, view, area, since):
        phase = view["phase"]
        self.frame_sound = self._sound(view, since)
        if phase in ("lobby", "waiting"):
            self.RULES, self.SCORING = rules_lines(view), scoring_lines(view["scoring"])
            self._draw_lobby(canvas, view, area)
        elif phase in ("recap", "finished"):
            if self._show_details(view):
                self._draw_final(canvas, view, area, since)
            else:
                self._draw_table(canvas, view, area, RECAP_DONE)
        elif phase == "briefing":
            self._draw_briefing(canvas, view, area)
        elif phase in ("bidding", "sold") and view.get("lot"):
            self._draw_lot(canvas, view, area, since)
            if phase == "bidding":
                self._draw_strip(canvas, view)
        elif phase == "unsold":
            self._draw_unsold(canvas, view, area, since)

    def _sound(self, view, since):
        """A lot coming up; a punchy hit for each bid, climbing with the raises; the going-once ticks; the gavel; then what the sale earned: the
        two bells for a goal, the bright chord for both, the "aww" for none. In the final standings, a pop for each row's
        goals flipping over."""
        phase = view["phase"]
        if phase == "bidding":
            count = going(view)
            if count:
                return f"tick_{count}", view["bids"] * 10 + count
            # Each bid a hit, a step higher for each raise on this lot.
            return (f"bid_{min(view['bids'], BID_STEPS)}", view["bids"]) if view["bids"] else ("card_up", 0)
        if phase == "sold":
            sale = view.get("sale") or {}
            if since < POINTS_AT or not sale.get("buyer"):
                return "gavel", 0
            scoring = view["scoring"]
            if not sale["points"]:
                return "nobody", 1
            return ("tada", 1) if sale["points"] >= scoring["easy"] + scoring["hard"] else ("right", 1)
        if phase == "unsold":
            return "gavel", self._stamped(view, since)
        if self._show_details(view):
            flipped = sum(since >= at for at in self._flips(view))
            return ("card_up", flipped) if flipped else None
        return None

    # ── the lobby ─────────────────────────────────────────────────────────
    def lobby_rules(self, view):
        """How to play in three pictures: a player's secret goals, a bid on an anime, and the goals revealed on what
        they bought."""
        samples = view.get("rules_samples") or {}
        if not samples:
            return None
        scoring = view["scoring"]
        goals = list(zip(samples["goals"], (scoring["easy"], scoring["hard"]), (True, False)))
        price = min(samples["price"], scoring["credits"])
        rows = [("pts", scoring["easy"], "**Your easier goal**, on an anime you buy"),
                ("pts", scoring["hard"], "**Your harder goal**, on an anime you buy")]
        if scoring["savings"]:
            rows.append(("pts", scoring["savings"], "**Most credits left** at the end"))
        return party_lobby.Rules(
            goal="Buy the anime that have your **secret goals**, without running out of **credits**.",
            steps=(("You get **two secret goals**, each a **genre or tag**. Look out for anime that have them.",
                    lambda canvas, box: self._rules_goals(canvas, box, goals)),
                   (f"Anime go up **one at a time**. You have **{scoring['credits']} credits** across all auctions. "
                    "**Highest bid** wins.", lambda canvas, box: self._rules_bid(canvas, box, samples["lot"], price)),
                   ("Once they're all sold, **goals are revealed**. Score for yours on the anime you bought.",
                    lambda canvas, box: self._rules_reveal(canvas, box, samples["lot"], price, goals))),
            scoring=tuple(rows), ending=party_lobby.game_end(view))

    def _rules_goals(self, canvas, box, goals):
        """The first sample player's two goals, as their page shows them."""
        x0, y0, x1, y1 = box
        k = party_lobby.scale(self)
        draw = ImageDraw.Draw(canvas)
        owner = party_lobby.SAMPLE_NAMES[0]
        chip_h, tag = round(40 * k), _font(round(40 * k))
        row_h, gap = round(tag.size * 1.4), round(18 * k)
        top = y0 + (y1 - y0 - chip_h - 2 * row_h - gap) / 2
        party_lobby.centred_chip(self, draw, (x0 + x1) / 2, top + chip_h / 2, owner, round(22 * k),
                                 label=f"{owner.upper()}'S SECRET GOALS")
        y = top + chip_h + round(10 * k)
        for name, points, _found in goals:
            text = f"{name}  +{points}"
            font = tag
            while _width(font, text) + font.size > x1 - x0 - 20 * k and font.size > 10:
                font = _font(font.size - 1)
            width = round(_width(font, text)) + 2 * round(font.size * .45)
            self._label_tag(draw, text, round((x0 + x1 - width) / 2), y + row_h / 2, font, WHITE)
            y += row_h + gap

    def _rules_bid(self, canvas, box, lot, price):
        """The anime up for auction beside its top bid."""
        x0, y0, x1, y1 = box
        k = party_lobby.scale(self)
        w = min(round((y1 - y0) * CARD_ASPECT), round((x1 - x0) * .42))
        h = round(w / CARD_ASPECT)
        top, gap = y0 + (y1 - y0 - h) // 2, round(14 * k)
        left = round(x0 + (x1 - x0 - w - gap - w * 1.25) / 2)
        self._card(canvas, left, top, w, h, card=lot, caption=lot["title"], wrap=2, thick=True)
        panel = (left + w + gap, top, round(left + w + gap + w * 1.25), top + h)
        ink = self._panel(ImageDraw.Draw(canvas), panel)
        self._draw_bid(canvas, {"leader": party_lobby.SAMPLE_NAMES[0], "price": price}, panel, ink, 99)

    def _rules_reveal(self, canvas, box, lot, price, goals):
        """What the first sample player bought, its price, and their goals beside it: one met, one not."""
        x0, y0, x1, y1 = box
        k = party_lobby.scale(self)
        h = y1 - y0
        w = round(h * CARD_ASPECT)
        gap = round(20 * k)
        texts = [f"{name}  +{points}" for name, points, _found in goals]

        def side_of(font):     # the goals' width, and a tick's
            return max(round(_width(font, text)) + font.size for text in texts) + round(font.size * 1.4)
        tag = _font(round(30 * k))
        while w + gap + side_of(tag) > x1 - x0 - round(12 * k) and tag.size > 10:
            tag = _font(tag.size - 1)
        left = round(x0 + (x1 - x0 - w - gap - side_of(tag)) / 2)
        self._card(canvas, left, y0, w, h, card=lot, caption=lot["title"], wrap=2)
        self._price_tag(canvas, left + w, y0, w, price)
        draw = ImageDraw.Draw(canvas)
        tx, row = left + w + gap, round(tag.size * 1.9)
        top = y0 + (h - 4 * row) / 2 + row / 2
        self._name_chip(draw, tx, top, party_lobby.SAMPLE_NAMES[0], _font(round(tag.size * 1.05)))
        for index, (text, (_name, _points, found)) in enumerate(zip(texts, goals)):
            mid = top + (index + 1) * row
            width = self._label_tag(draw, text, tx, mid, tag, WHITE if found else (*_mid_ink()[:3], 255))
            if found:
                self._tick(draw, tx + width + round(8 * k), round(mid - tag.size * .55), round(tag.size * 1.1))
        points = sum(points for _name, points, found in goals if found)
        self._label_tag(draw, f"+{points} PTS", tx, top + 3 * row, _font(round(tag.size * 1.1)), TICK_GREEN)

    # ── pieces ────────────────────────────────────────────────────────────
    def _stamp(self, canvas, x, y, w, h, text, fill, appear=1.0):
        """A band across the cover, slightly tilted, like a rubber stamp: it lands from a little larger. Drawn on a
        cover-sized tile, so it stays on the cover (and a screenful of them stays quick)."""
        step = round(min(1.0, appear) * 8)
        key = (text, fill, w, h, step)
        tile = self.stamps.get(key) if hasattr(self, "stamps") else None
        if tile is None:
            band_h = max(12, round(h * .16))
            scale = 1 + .35 * (1 - _smooth(step / 8))
            font, fitted = _fit(text, band_h * .7 * scale, 10, w * 1.05)
            band = Image.new("RGBA", (round(w * 1.4), round(band_h * scale * 1.2)), fill)
            ImageDraw.Draw(band).text((band.width / 2, band.height / 2), fitted, font=font, fill=WHITE, anchor="mm")
            band = band.rotate(12, resample=Image.Resampling.BICUBIC, expand=True)
            tile = Image.new("RGBA", (w, h))
            tile.paste(band, ((w - band.width) // 2, (h - band.height) // 2), band)
            if not hasattr(self, "stamps") or len(self.stamps) > 200:
                self.stamps = {}
            self.stamps[key] = tile
        canvas.alpha_composite(tile, (x, y))

    def _label_tag(self, draw, text, x, mid, font, fill, ink=BLACK):
        """A label on a colour of its own; returns its width."""
        pad = round(font.size * .45)
        width = round(_width(font, text)) + 2 * pad
        half = round(font.size * .7)
        draw.rectangle((x, round(mid - half), x + width, round(mid + half)), fill=fill)
        draw.text((x + pad, mid), text, font=font, fill=ink, anchor="lm")
        return width

    def _tag_rows(self, draw, left, top, width, tags, font, fill, measure=False):
        """Tags in rows, wrapping; returns the y under them (only measured with measure)."""
        row_h = round(font.size * 1.6)
        gap = round(font.size * .4)
        x, y = left, top
        for text in tags:
            tag_font = font         # a tag too long for the row shrinks to fit it (never cut short)
            while tag_font.size > 9 and _width(tag_font, text) + 2 * round(tag_font.size * .45) > width:
                tag_font = _font(tag_font.size - 1)
            tag_w = round(_width(tag_font, text)) + 2 * round(tag_font.size * .45)
            if x > left and x + tag_w > left + width:
                x, y = left, y + row_h + gap
            if not measure:
                self._label_tag(draw, text, x, y + row_h / 2, tag_font, fill)
            x += tag_w + gap
        return y + row_h

    def _lot_layout(self, area):
        """The lot's cover (its title as the caption), the bid panel beside it, and a column with the next two lots,
        all centred together. The same size for every lot."""
        x0, y0, x1, y1 = area
        height = y1 - y0
        card_w = round(height * CARD_ASPECT)
        gap = round((x1 - x0) * .03)
        label = self.fs(30)                     # the UP NEXT label over the column
        stack_gap = round(height * .04)
        next_h = (height - label - stack_gap) // 2
        next_w = round(next_h * CARD_ASPECT)
        room = x1 - x0 - card_w - next_w - 2 * gap
        panel_w = min(round(card_w * 1.8), room)
        left = x0 + (room - panel_w) // 2
        cover = (left, y0, card_w, height)
        panel = (left + card_w + gap, y0, left + card_w + gap + panel_w, y1)
        nx = panel[2] + gap
        column = [(nx, y0 + label, next_w, next_h), (nx, y1 - next_h, next_w, next_h)]
        return cover, panel, column

    # ── the lot ───────────────────────────────────────────────────────────
    def _draw_lot(self, canvas, view, area, since):
        (x, y, w, h), panel, column = self._lot_layout(area)
        lot = view["lot"]
        self._card(canvas, x, y, w, h, card=lot, caption=lot["title"], wrap=2, thick=True)
        self.hitboxes.append(((x, y, x + w, y + h), lot))
        sale = view.get("sale") if view["phase"] == "sold" else None
        if sale:
            sold = bool(sale["buyer"])
            if since >= POINTS_AT:      # the popup has gone: its stamp stays on the cover
                self._stamp(canvas, x, y, w, h - round(w * CAPTION_RATIO), "SOLD" if sold else "UNSOLD",
                            SOLD_RED if sold else UNSOLD_GREY, min(1.0, (since - POINTS_AT) / POP))
            if sold:
                self._price_tag(canvas, x + w, y, w, sale["price"], min(1.0, since / POP))
        draw = ImageDraw.Draw(canvas)
        ahead = [card for card in (view.get("next"), view.get("after")) if card]
        if ahead:           # the next two lots, in order, in a column of their own
            nx, ny = column[0][:2]
            self._label_tag(draw, "UP NEXT", nx, ny - self.fs(26), _font(self.fs(22)), BLACK, WHITE)
        for (cx, cy, cw, ch), card in zip(column, ahead):
            self._card(canvas, cx, cy, cw, ch, card=card, caption=card["title"], wrap=2)
            self.hitboxes.append(((cx, cy, cx + cw, cy + ch), card))
        ink = self._panel(ImageDraw.Draw(canvas), panel)
        if sale:
            self._draw_sale(canvas, view, sale, panel, ink, since)
        else:
            self._draw_bid(canvas, view, panel, ink, since)
        # The popups land in the middle of the screen, over everything.
        cx, cy = canvas.width / 2, canvas.height / 2
        size = (area[2] - area[0]) * .62
        if sale and since < POINTS_AT:
            self._popup(canvas, cx, cy, size, "SOLD!" if sale["buyer"] else "UNSOLD",
                        SOLD_RED if sale["buyer"] else UNSOLD_GREY, WHITE, min(1.0, since / POP))
        count = 0 if sale else going(view)
        if count:
            self._popup(canvas, cx, cy, size, GOING[count], GOING_FILL[count], BLACK,
                        min(1.0, (count - view["remaining"]) / POP))

    def _draw_bid(self, canvas, view, panel, ink, since):
        """The top bid as large as the panel takes, its bidder along the foot; each new bid pops in on a flash of
        the bidder's colour. Before the first bid: a faded 0, and NO BIDS YET where the bidder goes."""
        draw = ImageDraw.Draw(canvas)
        px0, py0, px1, py1 = panel
        pw, ph = px1 - px0, py1 - py0
        pad = round(pw * .06)
        cx = (px0 + px1) / 2
        draw.text((px0 + pad, py0 + pad), "TOP BID", font=_font(self.fs(26)), fill=LABEL_INK)
        leader = view.get("leader")
        foot = py1 - ph * .15           # the middle of the bidder's row
        pop = _smooth(since / POP) if leader else 1.0
        if pop < 1:         # the bidder's colour flashes across the panel
            fill = self.colors(leader)[0]
            flash = Image.new("RGBA", canvas.size)
            ImageDraw.Draw(flash).rectangle(panel, fill=(*fill[:3], round(150 * (1 - pop))))
            canvas.alpha_composite(flash)
            draw = ImageDraw.Draw(canvas)
        price_px = round(min(ph * .55, pw * .6) * (1 + .3 * (1 - pop)))
        price = _font(price_px)
        number_y = py0 + (foot - ph * .1 - py0) * .55
        if leader:
            draw.text((cx, number_y), str(view["price"]), font=price, fill=ink, anchor="mm",
                      stroke_width=max(2, price_px // 30), stroke_fill=BLACK)
        else:
            draw.text((cx, number_y), "0", font=price, fill=MUTED, anchor="mm")
        chip = _font(round(min(ph * .11, self.fs(72))))
        if leader:
            chip_w = self._name_chip(ImageDraw.Draw(Image.new("RGBA", (1, 1))), 0, 0, leader, chip, width=pw - 2 * pad)
            self._name_chip(draw, round(cx - chip_w / 2), foot, leader, chip, width=pw - 2 * pad)
        else:
            font, text = _fit("NO BIDS YET", chip.size, 12, pw - 2 * pad)
            draw.text((cx, foot), text, font=font, fill=MUTED, anchor="mm")

    def _draw_sale(self, canvas, view, sale, panel, ink, since):
        """Once the SOLD popup has gone: the buyer, the points it earned them, and the goals in play on it."""
        draw = ImageDraw.Draw(canvas)
        px0, py0, px1, py1 = panel
        pw, ph = px1 - px0, py1 - py0
        pad = round(pw * .06)
        left, top, width, bottom = px0 + pad, py0 + pad, pw - 2 * pad, py1 - pad
        small = _font(self.fs(26))
        if since < POINTS_AT:       # the SOLD popup is up (drawn last, over everything)
            return
        if sale["buyer"]:
            draw.text((left, top), "SOLD TO", font=small, fill=LABEL_INK)
            top += round(small.size * 1.5)
            big = _font(round(min(ph * .09, self.fs(64))))
            self._name_chip(draw, left, top + big.size * .7, sale["buyer"], big, width=width)
            top += round(big.size * 1.9)
            points = sale["points"]
            result = _font(round(min(ph * .11, self.fs(80))))
            self._label_tag(draw, f"+{points_text(points)}", left, top + result.size * .7, result,
                            TICK_GREEN if points else UNSOLD_GREY, BLACK if points else WHITE)
            top += round(result.size * 1.9)
        else:
            font, text = _fit("NOBODY BID", self.fs(64), 12, width)
            draw.text((left, top), text, font=font, fill=MUTED)
            top += round(font.size * 1.7)
        if since < TAGS_AT or top >= bottom:
            return
        draw.text((left, top), "GOALS IN PLAY ON IT", font=small, fill=LABEL_INK)
        top += round(small.size * 1.5)
        if not sale["tags"]:
            draw.text((left, top), "NONE", font=_font(self.fs(44)), fill=MUTED)
            return
        for px in range(self.fs(44), 11, -2):       # as large as fits in the panel
            if self._tag_rows(None, left, top, width, sale["tags"], _font(px), WHITE, measure=True) <= bottom:
                break
        self._tag_rows(draw, left, top, width, sale["tags"], _font(px), WHITE)

    def _popup(self, canvas, cx, cy, width, text, fill, ink, appear=1.0, angle=-4):
        """A banner that lands over the board from a little larger, tilted, edged dark."""
        scale = 1 + .4 * (1 - _smooth(appear))
        height = round(width * .2 * scale)
        width = round(width * scale)
        edge = max(3, self.border * 2)
        banner = Image.new("RGBA", (width + 2 * edge, height + 2 * edge))
        bdraw = ImageDraw.Draw(banner)
        bdraw.rounded_rectangle((0, 0, banner.width - 1, banner.height - 1), height // 5, fill=BLACK)
        bdraw.rounded_rectangle((edge, edge, edge + width - 1, edge + height - 1), height // 6, fill=fill)
        font, fitted = _fit(text, height * .66, 10, width * .9)
        bdraw.text((banner.width / 2, banner.height / 2), fitted, font=font, fill=ink, anchor="mm")
        banner = banner.rotate(-angle, resample=Image.Resampling.BICUBIC, expand=True)
        canvas.alpha_composite(banner, (round(cx - banner.width / 2), round(cy - banner.height / 2)))

    def _price_tag(self, canvas, right, top, card_w, price, appear=1.0):
        """The sale price on a swing tag hung over the cover's top right corner."""
        scale = 1 + .3 * (1 - _smooth(appear))
        tw = round(card_w * .46 * scale)
        th = round(tw * .62)
        edge = max(2, self.border)
        tag = Image.new("RGBA", (tw, th))
        tdraw = ImageDraw.Draw(tag)
        point = round(th * .4)
        shape = [(0, th / 2), (point, 0), (tw - 1, 0), (tw - 1, th - 1), (point, th - 1)]
        tdraw.polygon(shape, fill=TAG_CREAM, outline=BLACK, width=edge)
        hole = th * .09
        tdraw.ellipse((point * .55 - hole, th / 2 - hole, point * .55 + hole, th / 2 + hole), fill=BLACK)
        body = (point + tw) / 2
        tdraw.text((body, th * .42), str(price), font=_font(round(th * .55)), fill=BLACK, anchor="mm")
        tdraw.text((body, th * .82), "CREDIT" if price == 1 else "CREDITS", font=_font(round(th * .15)), fill=BLACK,
                   anchor="mm")
        tag = tag.rotate(-14, resample=Image.Resampling.BICUBIC, expand=True)
        canvas.alpha_composite(tag, (round(right - tag.width * .8), round(top - tag.height * .25)))

    def _draw_strip(self, canvas, view):
        """The players, each with their last bid on this lot (credits stay secret); the top bidder framed, and the
        players who haven't bid on it faded."""
        if not self.strip or not view.get("players"):
            return
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = self.strip
        players = view["players"]
        labels = [f"{player['name']} · {player['bid']}" if player.get("bid") else player["name"] for player in players]
        rows, px = 1, 9
        for rows in (1, 2, 3):
            per_row = math.ceil(len(players) / rows)
            fitted = None
            for px in range(min(self.fs(40), round((y1 - y0) * .8 / (rows * 1.5 + (rows - 1) * .4))), 8, -1):
                font, gap = _font(px), max(3, round(px * .5))
                widths = [round(_width(font, text)) + px for text in labels]
                if all(sum(widths[i:i + per_row]) + gap * (per_row - 1) <= x1 - x0
                       for i in range(0, len(widths), per_row)):
                    fitted = widths
                    break
            if fitted and px >= min(self.fs(24), round((y1 - y0) * .8 / (rows * 1.5))):
                break
        font, gap = _font(px), max(3, round(px * .5))
        per_row = math.ceil(len(players) / rows)
        widths = [min(round(_width(font, text)) + px, (x1 - x0) // per_row - gap) for text in labels]
        chip_h = round(px * 1.5)
        row_gap = round(px * .4)
        top = (y0 + y1 - rows * chip_h - (rows - 1) * row_gap) // 2
        faded = Image.new("RGBA", canvas.size)          # no bid yet: drawn here, then laid on at part strength
        faded_draw = None
        for row in range(rows):
            items = list(range(row * per_row, min(len(players), (row + 1) * per_row)))
            total = sum(widths[i] for i in items) + gap * (len(items) - 1)
            x = (x0 + x1 - total) // 2
            y = top + row * (chip_h + row_gap)
            for i in items:
                player, rect = players[i], (x, y, x + widths[i], y + chip_h)
                if player["away"]:
                    self._draw_waiting_token(draw, rect, labels[i])
                elif player.get("bid") or view["phase"] != "bidding":
                    self._token_chip(draw, rect, player["name"], labels[i], edge=WHITE if player["leader"] else None)
                else:
                    faded_draw = faded_draw or ImageDraw.Draw(faded)
                    self._token_chip(faded_draw, rect, player["name"], labels[i])
                x += widths[i] + gap
        if faded_draw:
            faded.putalpha(faded.getchannel("A").point(lambda a: a * 2 // 5))
            canvas.alpha_composite(faded)

    # ── before, after ─────────────────────────────────────────────────────
    def _draw_briefing(self, canvas, view, area):
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = area
        width = x1 - x0
        panel_h = min(y1 - y0, round(width * .42))
        top = y0 + (y1 - y0 - panel_h) // 2
        ink = self._panel(draw, (x0, top, x1, top + panel_h))
        pad = round(panel_h * .08)
        card = view.get("next")
        card_h = panel_h - 2 * pad
        card_w = round(card_h * CARD_ASPECT) if card else 0
        text_w = width - 2 * pad - (card_w + pad if card else 0)
        scoring = view["scoring"]
        lines = [("Your two goals are on the player page.", self.fs(46), ink),
                 (f"{view['lot_count']} anime · {scoring['credits']} credits each", self.fs(36), _mid_ink()),
                 (f"Each goal {goal_points_text(scoring)} · both on one anime "
                  f"+{points_text(scoring['easy'] + scoring['hard'])}", self.fs(36), _mid_ink())]
        if scoring["savings"]:
            lines.append((f"Most credits left: +{points_text(scoring['savings'])} · ties all score",
                          self.fs(36), _mid_ink()))
        y = top + pad
        for text, px, fill in lines:
            for line in self._wrap(text, px, text_w, 2):
                draw.text((x0 + pad, y), line, font=_font(px), fill=fill)
                y += round(px * 1.25)
            y += round(px * .5)
        if card:
            cx = x1 - pad - card_w
            draw.text((cx, top + pad // 2), "UP FIRST", font=_font(self.fs(24)), fill=_mid_ink(), anchor="lb")
            self._card(canvas, cx, top + pad, card_w, card_h, card=card)

    def _draw_unsold(self, canvas, view, area, since):
        cards = view.get("unsold") or []
        if not cards:
            return
        gap = max(4, round((area[3] - area[1]) * .02))
        w, h, cells = _grid(len(cards), area, CARD_ASPECT, gap)
        from _app_scripts.queue_round.bidding_war_game import UNSOLD_STEP

        for index, (card, (x, y)) in enumerate(zip(cards, cells)):
            self._card(canvas, x, y, w, h, card=card, caption=card["title"], wrap=2)
            self.hitboxes.append(((x, y, x + w, y + h), card))
            landed = since - index * UNSOLD_STEP
            if landed >= 0:
                self._stamp(canvas, x, y, w, h, "UNSOLD", UNSOLD_GREY, min(1.0, landed / POP))

    # ── the final standings ───────────────────────────────────────────────
    def _draw_final(self, canvas, view, area, since):
        """A row each, in standings order: place, name, the two goals (face down until they flip), the covers bought
        and the score, on a panel as wide as they need. More than WIDE_ROWS players take two columns."""
        players = view["everyone"]
        columns = 1 if len(players) <= WIDE_ROWS else 2
        per_column = math.ceil(len(players) / columns)
        x0, y0, x1, y1 = area
        width, height = x1 - x0, y1 - y0
        pad = round(min(width, height) * .03)
        col_gap = 2 * pad
        small = _font(self.fs(26))
        head_h = round(small.size * 1.7)
        row_gap = round(height * .012)
        row_h = min((height - 2 * pad - head_h - row_gap * (per_column - 1)) // per_column, round(height * .24))
        room = (width - 2 * pad - col_gap * (columns - 1)) // columns
        layout = self._final_layout(players, room, row_h)
        column_w = layout["width"]
        panel_w = 2 * pad + columns * column_w + (columns - 1) * col_gap
        panel_h = 2 * pad + head_h + per_column * row_h + (per_column - 1) * row_gap
        left, top = x0 + (width - panel_w) // 2, y0 + (height - panel_h) // 2
        draw = ImageDraw.Draw(canvas)
        ink = self._panel(draw, (left, top, left + panel_w, top + panel_h))
        ranks = [1 + sum(other["score"] > player["score"] for other in players) for player in players]
        flips = self._flips(view)
        goals_header, goals_label = _fit("GOALS", small.size, 9, layout["goal_w"])
        bought_header, bought_label = _fit("BOUGHT", small.size, 9, layout["covers_w"])
        score_header, score_label = _fit("SCORE", small.size, 9, layout["score_w"] + layout["gap"])
        for column in range(columns):
            x = left + pad + column * (column_w + col_gap)
            draw.text((x + layout["goals"], top + pad), goals_label, font=goals_header, fill=_mid_ink(), anchor="lt")
            draw.text((x + layout["covers"], top + pad), bought_label, font=bought_header, fill=_mid_ink(), anchor="lt")
            draw.text((x + column_w - layout["inset"], top + pad), score_label, font=score_header,
                      fill=_mid_ink(), anchor="rt")
        for index, (player, rank) in enumerate(zip(players, ranks)):
            column, row = divmod(index, per_column)
            x = left + pad + column * (column_w + col_gap)
            y = top + pad + head_h + row * (row_h + row_gap)
            self._final_row(canvas, player, rank, (x, y, x + column_w, y + row_h), layout, ink,
                            (since - flips[index]) / FLIP_TIME)

    def _final_layout(self, players, room, row_h):
        """Where a row's columns start (from its left), its width (room at most) and its fonts: the same for every
        row. The covers are as tall as the row, narrower when the most anyone bought won't fit."""
        inset = round(row_h * .1)
        name = _font(max(10, min(round(row_h * .34), self.fs(60), round(room * .05))))
        gap = round(name.size * .55)
        rank_w = round(_width(name, "10"))
        chip_pad = 2 * round(name.size * .45)
        balance_font = _font(max(9, min(round(row_h * .15), self.fs(28))))
        name_w = round(max(_width(name, player["name"]) for player in players)) + chip_pad
        for player in players:
            name_w = max(name_w, round(_width(balance_font, f"{player['credits_left']} credits")))
            if player["savings_bonus"]:
                name_w = max(name_w, round(_width(balance_font, f"+{player['savings_bonus']} SAVINGS")))
        name_w = min(name_w, round(room * .2))
        score_w = round(max(_width(name, "00"), max(_width(name, str(player["score"])) for player in players)))
        goal_font = _font(min(round(row_h * .2), self.fs(40)))
        texts = [f"{goal['goal']}  +{goal['points']}" for player in players for goal in player["goals"]]
        goal_w = min(round(max(_width(goal_font, text) for text in texts)) + 2 * round(goal_font.size * .45),
                     round(room * .3), self.fs(460))
        goals = inset + rank_w + gap + name_w + gap
        covers = goals + goal_w + gap
        cover_gap = max(3, round(row_h * .05))
        most = max(1, max(len(player["bought"]) for player in players))
        cover_w = round((row_h - 2 * inset) * IMAGE_ASPECT)
        covers_w = max(most * cover_w + (most - 1) * cover_gap, round(_width(_font(self.fs(36)), "BOUGHT NOTHING")))
        covers_w = max(1, min(covers_w, room - covers - 2 * gap - score_w - inset))
        return {"inset": inset, "name": name, "rank_w": rank_w, "name_w": name_w, "goal_w": goal_w, "gap": gap,
                "goals": goals, "covers": covers, "covers_w": covers_w, "cover_gap": cover_gap,
                "width": covers + covers_w + 2 * gap + score_w + inset, "goal_font": goal_font,
                "balance_font": balance_font, "score_w": score_w}

    def _final_row(self, canvas, player, rank, box, layout, ink, flip):
        """One player's row; flip runs 0 to 1 as their goals turn over (under 0: still face down)."""
        x0, y0, x1, y1 = box
        draw = ImageDraw.Draw(canvas)
        if rank == 1:       # the winner's row stands out
            ink = self._panel(draw, box, inverse=True)
        mid = (y0 + y1) / 2
        inset, font = layout["inset"], layout["name"]
        row_h = y1 - y0
        shown = flip >= .5
        draw.text((x0 + inset, mid), str(rank), font=font, fill=ink, anchor="lm")
        name_x = x0 + inset + layout["rank_w"] + layout["gap"]
        chip_font = font
        while chip_font.size > 9 and _width(chip_font, player["name"]) + 2 * round(chip_font.size * .45) > layout["name_w"]:
            chip_font = _font(chip_font.size - 1)
        self._name_chip(draw, name_x, y0 + row_h * .3, player["name"], chip_font,
                        width=layout["name_w"])
        draw.text((x1 - inset, mid), str(player["score"]).replace("-", "−"), font=font, fill=ink, anchor="rm")
        if shown:
            balance_font = layout["balance_font"]
            small, text = _fit(f"{player['credits_left']} credits", balance_font.size, 9, layout["name_w"])
            draw.text((name_x, y0 + row_h * .64), text, font=small, fill=ink, anchor="lm")
            if player["savings_bonus"]:
                small, text = _fit(f"+{player['savings_bonus']} SAVINGS", balance_font.size, 9, layout["name_w"])
                draw.text((name_x, y0 + row_h * .84), text, font=small, fill=ink if rank == 1 else GOLD, anchor="lm")
        # The goals: face down, then turning over like cards (the face down side narrows away, the goal widens in).
        squeeze = 1.0 if flip < 0 or flip >= 1 else abs(1 - 2 * flip)
        goal_font = layout["goal_font"]
        for slot, goal in enumerate(player["goals"]):
            text, fill, text_ink = (f"{goal['goal']}  +{goal['points']}", WHITE, BLACK) if shown \
                else ("SECRET GOAL", UNSOLD_GREY, WHITE)
            tag_font = goal_font        # a long goal shrinks to fit its column (never cut short)
            while tag_font.size > 9 and _width(tag_font, text) + 2 * round(tag_font.size * .45) > layout["goal_w"]:
                tag_font = _font(tag_font.size - 1)
            tag_w = round(_width(tag_font, text)) + 2 * round(tag_font.size * .45)
            tag_h = 2 * round(tag_font.size * .7)
            tile = Image.new("RGBA", (tag_w + 1, tag_h + 1))
            self._label_tag(ImageDraw.Draw(tile), text, 0, tag_h / 2, tag_font, fill, text_ink)
            if squeeze < 1:
                tile = tile.resize((max(1, round(tile.width * squeeze)), tile.height))
            gx = x0 + layout["goals"] + (tag_w - tile.width) // 2
            gy = round(y0 + row_h * (.3 if slot == 0 else .7) - tile.height / 2)
            canvas.alpha_composite(tile, (gx, gy))
        # The covers bought: as large as the row takes, smaller to fit them all; each earns its badge on the flip.
        draw = ImageDraw.Draw(canvas)
        bought = player["bought"]
        left = x0 + layout["covers"]
        if not bought:
            empty_font, text = _fit("BOUGHT NOTHING", min(self.fs(36), round(row_h * .2)), 9, layout["covers_w"])
            draw.text((left, mid), text, font=empty_font,
                      fill=_mid_ink() if rank != 1 else ink, anchor="lm")
            return
        cover_gap = min(layout["cover_gap"], max(0, (layout["covers_w"] - len(bought)) // max(1, len(bought) - 1)))
        cover_h = row_h - 2 * inset
        cover_w = max(1, min(round(cover_h * IMAGE_ASPECT), (layout["covers_w"] - cover_gap * (len(bought) - 1)) // len(bought)))
        cover_h = max(1, min(cover_h, round(cover_w / IMAGE_ASPECT)))
        cy = round(mid - cover_h / 2)
        for index, card in enumerate(bought):
            cx = left + index * (cover_w + cover_gap)
            self._card(canvas, cx, cy, cover_w, cover_h, card=card, fast=0 <= flip < 1)
            self.hitboxes.append(((cx, cy, cx + cover_w, cy + cover_h), card))
            if not shown:
                continue
            points = card["points"]
            fill = (GOLD if len(card["matched"]) > 1 else TICK_GREEN) if points else UNSOLD_GREY
            badge = _font(max(10, round(cover_w * .3)))
            text = f"+{points}"
            tag_w = round(_width(badge, text)) + 2 * round(badge.size * .45)
            self._label_tag(draw, text, cx + (cover_w - tag_w) // 2, cy + cover_h - round(badge.size * .9), badge,
                            fill, BLACK if points else WHITE)

    # ── text ──────────────────────────────────────────────────────────────
    @staticmethod
    def _wrap(text, px, width, most):
        """Up to `most` lines of text at px, the last cut to fit."""
        font = _font(px, text)
        lines, line = [], ""
        for word in str(text).split():
            trial = f"{line} {word}".strip()
            if _width(font, trial) <= width or not line:
                line = trial
            else:
                lines.append(line)
                line = word
        if line:
            lines.append(line)
        if len(lines) > most:
            lines = lines[:most - 1] + [" ".join(lines[most - 1:])]
        return [_fit(line, px, px, width)[1] for line in lines]
