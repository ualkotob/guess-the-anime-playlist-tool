"""Plot Points board on the mpv window: the anime card on the left, the 16 words in a 4 by 4 grid beside it, the
players in a strip underneath.

While the Clue Giver chooses, the card waits face down (the strip frames the giver's token in gold). Once the clue is
in, the anime turns up and everyone picks two words; the strip fills in as they finish. At the reveal each guesser's
two picks fly up from the strip onto the words. Then the answer: the header names the two words and their tiles grow,
pulse green, and settle slightly larger while the other words dim and the anime's theme plays. Replaced word tiles
flip to their new words as the next round opens.

The words sit on the settings' panel colours, so they read whatever colours are set.
"""

from math import cos, pi

from PIL import Image, ImageDraw

from _app_scripts.queue_round import party_lobby
from _app_scripts.queue_round.party_game import TOKEN_MOVE_TIME, TOKEN_WAIT, token_flight, token_step
from _app_scripts.queue_round.party_stage import (
    CARD_ASPECT, RECAP_DONE, TICK_GREEN, PartyStage, _font, _mid_ink, _panel_colors, _smooth, _width,
)
from _app_scripts.queue_round.plot_points_game import COLUMNS, PICKS


HEADER = "Plot Points"
INFO = "Plot Points Info"
TURN = "Plot Points Turn"
STRIP_SHARE = 0.17          # of the screen's height kept under the board: the players, then the info popup
CARD_MOST = 0.3             # the anime card's most of the board's width
TILE_SHAPE = 0.62           # a word's tile: its height at most this share of its width
WORD_FLIP_SECONDS = 0.65
ANSWER_GROW_SECONDS = 0.13
ANSWER_SETTLE_START = 0.17
ANSWER_PULSE_SECONDS = 0.43
ANSWER_PEAK_GROWTH = 2.0        # how many tile gaps the answer can expand into
ANSWER_SETTLED_GROWTH = 0.60
GIVER_GOLD = (255, 196, 40, 255)
FOUND_GREEN = TICK_GREEN
DIM = (0, 0, 0, 150)


def points_text(points):
    return f"{points} PT" if points == 1 else f"{points} PTS"


def rules_lines(view):
    lines = [
        "Everyone sees a board of **16 words**.",
        "Each round, the **Clue Giver** secretly chooses **one of three anime**, and the **two words** on the board "
        "it fits best.",
        "Everyone else sees the anime and guesses which **two words** it fits. The anime counts as its "
        "whole franchise.",
        "The two words then make way for **two new ones**, and the next player gives the clue.",
    ]
    if view.get("reroll"):
        lines.insert(2, "Once a round, the Clue Giver can **re-roll** for three new anime.")
    return tuple(lines)


def scoring_lines(scoring):
    return (
        f"**Each word you find:** +{points_text(scoring['word'])}.",
        f"**Find both words:** +{points_text(PICKS * scoring['word'] + scoring['both'])} total.",
        "**Clue Giver:** Points depend on the share of possible word matches (two per guesser). Late arrivals count only if they pick.",
        scoring["share_tiers"] + " points.",
    )


def header_text(view):
    phase = view["phase"]
    if phase in ("guess", "reveal"):
        return "WHICH TWO WORDS?"
    if phase == "answer" and view.get("pair"):
        return " + ".join(view["board"][place]["word"].upper() for place in view["pair"])
    if phase == "recap":
        return "ROUND SCORES"
    return "FINAL STANDINGS" if phase == "finished" else "PLOT POINTS"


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
        return f"{(view.get('giver') or 'THE CLUE GIVER').upper()} IS CHOOSING AN ANIME"
    if phase == "guess":
        return f"PICK TWO WORDS · {view['ready']}/{view['guessing']} READY"
    return None     # the picks speak for themselves, and the info popup has this space at the answer


def _answer_pulse(since):
    grow = _smooth(since / ANSWER_GROW_SECONDS)
    shrink = _smooth((since - ANSWER_SETTLE_START) / (ANSWER_PULSE_SECONDS - ANSWER_SETTLE_START))
    pulse = grow - shrink
    return ANSWER_PEAK_GROWTH * pulse + ANSWER_SETTLED_GROWTH * shrink, pulse


class Stage(PartyStage):
    HEADER, INFO, TURN = HEADER, INFO, TURN
    SOUNDS = ("card_up", "tada", "right", "nobody")

    def header_text(self, view):
        return header_text(view)

    def info_text(self, view):
        return info_text(view, self.join_url)

    def _cover_cards(self, view):
        samples = view.get("rules_samples") or {}
        return [card for card in (view.get("anime"), samples.get("anime")) if card]

    def _reserved_bottom(self, view, h):
        # Kept the whole round, so the board never moves under the players or the info popup.
        return round(h * STRIP_SHARE) if view["phase"] in ("clue", "guess", "reveal", "answer") else 0

    def _animation(self, view, since):
        phase = view["phase"]
        moving = phase == "reveal" and since < self.tokens_end
        flipping = view.get("replaced_words") and since < WORD_FLIP_SECONDS
        pulsing = phase == "answer" and since < ANSWER_PULSE_SECONDS
        recap = since if phase == "recap" else RECAP_DONE
        return int(since * 20) if moving or flipping or pulsing else -1, int(recap * 15) if recap < RECAP_DONE else -1

    def _draw(self, canvas, view, area, since):
        phase = view["phase"]
        if phase == "lobby":
            self.RULES, self.SCORING = rules_lines(view), scoring_lines(view["scoring"])
            self._draw_lobby(canvas, view, area)
        elif phase in ("recap", "finished"):
            self._draw_table(canvas, view, area, since if phase == "recap" else RECAP_DONE)
        elif view.get("board"):
            self.frame_sound = self._sound(view)
            self._draw_round(canvas, view, area, since)

    @staticmethod
    def _sound(view):
        """The anime turning up as the guessing starts; then the answer: a bright chord if anyone found both words,
        the two bells if someone found one, the "aww" if nobody found either."""
        phase = view["phase"]
        if phase == "guess":
            return "card_up", 0
        if phase != "answer" or not view.get("pair"):
            return None
        found = [player["found"] for player in view["players"] if player["found"] is not None]
        if any(count == PICKS for count in found):
            return "tada", 0
        return ("right", 0) if any(found) else ("nobody", 0)

    # ── the lobby ─────────────────────────────────────────────────────────
    def lobby_rules(self, view):
        """How to play in three pictures: the Clue Giver's choice of anime, their two words, and the guesses."""
        samples = view.get("rules_samples") or {}
        if not samples:
            return None
        scoring = view["scoring"]
        return party_lobby.Rules(
            goal="Find the **two words** the Clue Giver matched to their anime.",
            steps=(("Each round, the **Clue Giver** secretly picks **one of three anime**...",
                    lambda canvas, box: party_lobby.choices(self, canvas, box, samples["offers"],
                                                            ("",) * len(samples["offers"]), 0)),
                   ("...and the **two words** it fits best, from a board of **16**.",
                    lambda canvas, box: self._rules_board(canvas, box, samples, found=False)),
                   ("Everyone else **picks the two words** they think the Clue Giver chose.",
                    lambda canvas, box: self._rules_board(canvas, box, samples, found=True))),
            scoring=(("pts", scoring["word"], "**Each word** you find"),
                     ("pts", scoring["both"], "**Finding both**, on top"),
                     ("pts", party_lobby.quarters(scoring["giver"]), "**The Clue Giver**, by how many words are "
                                                                      "found")),
            ending=party_lobby.game_end(view))

    def _rules_board(self, canvas, box, samples, found):
        """The anime beside a small board: its two words picked out in gold, or found, in green, with the
        guessers' picks on them (and one stray)."""
        x0, y0, x1, y1 = box
        k = party_lobby.scale(self)
        gap, side = round(8 * k), round(14 * k)
        card_w = min(round((y1 - y0) * CARD_ASPECT), round((x1 - x0) * CARD_MOST))
        card_h = round(card_w / CARD_ASPECT)
        tile_w = (x1 - x0 - card_w - side - 2 * gap) // 3
        tile_h = min((y1 - y0 - 2 * gap) // 3, round(tile_w * TILE_SHAPE))
        grid_h = 3 * tile_h + 2 * gap
        left = x0 + (x1 - x0 - card_w - side - 3 * tile_w - 2 * gap) // 2
        top = y0 + (y1 - y0 - max(grid_h, card_h)) // 2
        card_y = top + (max(grid_h, card_h) - card_h) // 2
        draw = ImageDraw.Draw(canvas)
        self._frame(draw, left, card_y, card_w, card_h, GIVER_GOLD)
        self._card(canvas, left, card_y, card_w, card_h, card=samples["anime"], caption=samples["anime"]["title"],
                   thick=True, wrap=2)
        gx, gy = left + card_w + side, top + (max(grid_h, card_h) - grid_h) // 2
        boxes = [(gx + place % 3 * (tile_w + gap), gy + place // 3 * (tile_h + gap), tile_w, tile_h)
                 for place in range(len(samples["board"]))]
        pair = samples["pair"]
        draw = ImageDraw.Draw(canvas)
        fill, ink = _panel_colors()
        for place, (word, tile) in enumerate(zip(samples["board"], boxes)):
            if place not in pair:
                self._draw_word_tile(draw, tile, word, fill, ink, _mid_ink(), self.border)
            elif not found:     # the Clue Giver's two, on their page
                self._draw_word_tile(draw, tile, word, fill, ink, GIVER_GOLD, self.border * 2)
        if not found:
            return
        layer = Image.new("RGBA", canvas.size)
        for place, (x, y, w, h) in enumerate(boxes):
            if place not in pair:
                ImageDraw.Draw(layer).rectangle((x, y, x + w - 1, y + h - 1), fill=DIM)
        canvas.alpha_composite(layer)
        self._draw_answer_tiles(canvas, [{"word": word} for word in samples["board"]], boxes, pair, 1.0)
        names = party_lobby.SAMPLE_NAMES[1:4]
        stray = next(place for place in range(len(boxes)) if place not in pair)
        picks = {pair[0]: [names[0], names[1]], pair[1]: [names[0], names[2]], stray: [names[1]]}
        draw = ImageDraw.Draw(canvas)
        for place, pickers in picks.items():
            for index, name in enumerate(pickers):
                self._token_chip(draw, self._pick_spot(boxes[place], index, len(pickers)), name, name[:1])

    # ── layout ────────────────────────────────────────────────────────────
    def _layout(self, area):
        """The card on the left, as tall as the grid; the words in a 4 by 4 grid filling the rest of the width."""
        x0, y0, x1, y1 = area
        width, height = x1 - x0, y1 - y0
        gap = max(4, round(min(width, height) * .036))
        side_gap = round(width * .03)
        grid_h = height
        for _attempt in range(2):       # the card as tall as the grid, the tiles no taller than TILE_SHAPE
            card_h = grid_h
            card_w = min(round(card_h * CARD_ASPECT), round(width * CARD_MOST))
            card_h = round(card_w / CARD_ASPECT)
            grid_w = width - card_w - side_gap
            tile_w = (grid_w - (COLUMNS - 1) * gap) // COLUMNS
            tile_h = min((height - (COLUMNS - 1) * gap) // COLUMNS, round(tile_w * TILE_SHAPE))
            grid_h = COLUMNS * tile_h + (COLUMNS - 1) * gap
        total = card_w + side_gap + COLUMNS * tile_w + (COLUMNS - 1) * gap
        left = x0 + (width - total) // 2
        top = y0 + (height - max(grid_h, card_h)) // 2
        gx = left + card_w + side_gap
        gy = top + (max(grid_h, card_h) - grid_h) // 2
        cells = [(gx + (index % COLUMNS) * (tile_w + gap), gy + (index // COLUMNS) * (tile_h + gap))
                 for index in range(COLUMNS * COLUMNS)]
        return {"card": (left, top + (max(grid_h, card_h) - card_h) // 2, card_w, card_h), "cells": cells,
                "tile_w": tile_w, "tile_h": tile_h, "gap": gap}

    def _tile_boxes(self, layout, area, pair, growth):
        w, h = layout["tile_w"], layout["tile_h"]
        boxes = [(x, y, w, h) for x, y in layout["cells"]]
        if not pair:
            return boxes

        # The answer tiles can pass over other words. Split the space on their roomier axis so the answers stay apart.
        first, last = boxes[min(pair)], boxes[max(pair)]
        axis = 0 if abs(first[0] - last[0]) - w > abs(first[1] - last[1]) - h else 1
        divider = (first[axis] + last[axis] + (w, h)[axis]) // 2
        card_frame = max(2, self.border) + max(3, round(self.border * 1.5))
        card_right = layout["card"][0] + layout["card"][2] + card_frame
        _, top, right, bottom = area
        extension = round(layout["gap"] * growth)
        for place in pair:
            x, y, _, _ = boxes[place]
            start = [max(min(x, card_right), x - extension), max(top, y - extension)]
            end = [min(right, x + w + extension), min(bottom, y + h + extension)]
            if (x, y)[axis] < divider:
                end[axis] = min(end[axis], divider)
            else:
                start[axis] = max(start[axis], divider)
            boxes[place] = (start[0], start[1], end[0] - start[0], end[1] - start[1])
        return boxes

    # ── pieces ────────────────────────────────────────────────────────────
    def _draw_card(self, canvas, view, layout):
        x, y, w, h = layout["card"]
        anime = view.get("anime")
        if anime:
            draw = ImageDraw.Draw(canvas)
            self._frame(draw, x, y, w, h, GIVER_GOLD)
            self._card(canvas, x, y, w, h, card=anime, caption=anime["title"], thick=True, wrap=2)
            self.hitboxes.append(((x, y, x + w, y + h), anime))
        else:       # the giver is still choosing
            self._card(canvas, x, y, w, h, face_down=True, caption="CHOOSING…")

    def _word_lines(self, word, w, h):
        """Fit the complete word on its tile, or use two lines for a phrase that would be small on one."""
        text = word.upper()
        room = w * .86

        def fit(lines, size):
            size = max(1, size)
            while True:
                font = _font(size, text)
                if size < font.size:  # the board may be in a very small window
                    font = font.font_variant(size=size)
                if max(_width(font, line) for line in lines) <= room or size == 1:
                    return font
                size -= 1

        font = fit([text], round(h * .34))
        if " " in text and font.size < h * .26:
            first, _, second = text.partition(" ")
            lines = [first, second]
            return fit(lines, round(h * .28)), lines
        return font, [text]

    def _draw_word_tile(self, draw, box, word, fill, ink, edge, border):
        x, y, w, h = box
        draw.rectangle((x, y, x + w - 1, y + h - 1), fill=fill, outline=edge, width=border)
        font, lines = self._word_lines(word, w, h)
        line_h = round(font.size * 1.1)
        first = y + h / 2 - (len(lines) - 1) * line_h / 2
        for index, line in enumerate(lines):
            draw.text((x + w / 2, first + index * line_h), line, font=font, fill=ink, anchor="mm")

    def _draw_tiles(self, canvas, view, boxes, pair, since):
        draw = ImageDraw.Draw(canvas)
        fill, ink = _panel_colors()
        edge = _mid_ink()
        replacements = view.get("replaced_words", {}) if since < WORD_FLIP_SECONDS else {}
        for place, (entry, box) in enumerate(zip(view["board"], boxes)):
            if place in pair:
                continue
            word = entry["word"]
            if word in replacements:
                # Both faces use the regular tile artwork. The tile stays centred as it turns edge-on.
                x, y, w, h = box
                face = cos(pi * since / WORD_FLIP_SECONDS)
                text = replacements[word] if face > 0 else word
                tile = Image.new("RGBA", (w, h))
                self._draw_word_tile(ImageDraw.Draw(tile), (0, 0, w, h), text, fill, ink, edge, self.border)
                height = max(1, round(h * abs(face)))
                canvas.alpha_composite(tile.resize((w, height), Image.Resampling.BICUBIC), (x, y + (h - height) // 2))
                continue
            self._draw_word_tile(draw, box, word, fill, ink, edge, self.border)
        if pair:        # the rest steps back around the two words
            layer = Image.new("RGBA", canvas.size)
            layer_draw = ImageDraw.Draw(layer)
            for place, (x, y, w, h) in enumerate(boxes[:len(view["board"])]):
                if place not in pair:
                    layer_draw.rectangle((x, y, x + w - 1, y + h - 1), fill=DIM)
            canvas.alpha_composite(layer)

    def _draw_answer_tiles(self, canvas, board, boxes, pair, pulse):
        draw = ImageDraw.Draw(canvas)
        fill, ink = _panel_colors()
        tint = .18 + .30 * pulse
        rgb = tuple(round(bg + (accent - bg) * tint) for bg, accent in zip(fill[:3], FOUND_GREEN[:3]))
        found_fill = (*rgb, round(fill[3] + (255 - fill[3]) * pulse))
        edge = tuple(round(channel + (255 - channel) * .60 * pulse) for channel in FOUND_GREEN[:3])
        for place in pair:
            self._draw_word_tile(draw, boxes[place], board[place]["word"], found_fill, ink, (*edge, 255), self.border * 2)

    def _strip_slots(self, view):
        """Each player's token in the strip under the board: [(name, done, rect)]."""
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

    def _pick_spot(self, box, index, crowd):
        """Where the index-th pick on a word sits: small squares in rows along the bottom of its tile, smaller when
        a word draws a crowd."""
        x, y, w, h = box
        inset = max(3, self.border * 2)
        gap = max(2, round(h * .03))
        size = max(10, min(round(h * .27), (w - 2 * inset + gap) // max(1, crowd) - gap))
        per_row = max(1, (w - 2 * inset + gap) // (size + gap))
        row, column = divmod(index, per_row)
        in_row = min(per_row, crowd - row * per_row)
        left = x + (w - in_row * size - (in_row - 1) * gap) // 2 + column * (size + gap)
        top = y + h - inset - size - row * (size + gap)
        return left, top, left + size, top + size

    # ── the round ─────────────────────────────────────────────────────────
    def _draw_round(self, canvas, view, area, since):
        phase = view["phase"]
        pair = set(view.get("pair") or ()) if phase == "answer" else set()
        growth, pulse = _answer_pulse(since) if pair else (0, 0)
        layout = self._layout(area)
        boxes = self._tile_boxes(layout, area, pair, growth)
        self._draw_card(canvas, view, layout)
        self._draw_tiles(canvas, view, boxes, pair, since)
        if pair:
            # Draw the answer faces and their tokens in front of the dimmed words and other picks.
            self._draw_picks(canvas, view, boxes, [], None, places=set(range(len(boxes))) - pair)
            self._draw_answer_tiles(canvas, view["board"], boxes, pair, pulse)
            self._draw_picks(canvas, view, boxes, [], None, places=pair)
            return
        slots = self._strip_slots(view) if phase in ("clue", "guess", "reveal") else []
        if phase in ("clue", "guess"):
            self._draw_strip(canvas, view, slots)
            return
        self._draw_picks(canvas, view, boxes, slots, since if phase == "reveal" else None)

    def _draw_picks(self, canvas, view, boxes, slots, since, *, places=None):
        """Each pick as a token in the guesser's colours on the word they picked: flying up from their place in the
        strip at the reveal, then staying on the word."""
        start_of = {name: rect for name, _done, rect in slots}
        crowd = {}
        for entry in view.get("picks") or []:
            for place in entry["places"]:
                crowd[place] = crowd.get(place, 0) + 1
        landed, flights = {}, []
        for entry in view.get("picks") or []:
            for place in entry["places"]:
                if place < len(boxes) and (places is None or place in places):
                    index = landed.get(place, 0)
                    landed[place] = index + 1
                    flights.append((entry["name"], start_of.get(entry["name"]),
                                    self._pick_spot(boxes[place], index, crowd[place])))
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
