"""Vibe Check board on the mpv window: the word at the top, the anime in a grid as large as the board allows, and the
players in a strip underneath.

While everyone picks, the strip fills in as players lock in (never showing what they picked). Each picked cover
rises into the spotlight in turn, with its theme: who picked it, and whether they matched (+points each) or were
alone (−points). A revealed cover keeps a green or red frame and its pickers' tokens across its top. Covers nobody
picked dim only after the last reveal. The strip leaves its room to the info popup during the reveal.
"""

from math import cos, pi

from PIL import Image, ImageDraw

from _app_scripts.queue_round.party_stage import (
    CARD_ASPECT, RECAP_DONE, WHITE, PartyStage, _fit, _font, _grid, _mid_ink, _smooth, _width,
)


HEADER = "Vibe Check"
INFO = "Vibe Check Info"
TURN = "Vibe Check Turn"
REVEAL_RISE = 0.5       # the cover rising from, or settling back into, its place
PICKERS_AT = REVEAL_RISE + 0.4
RESULT_AT = PICKERS_AT + 0.4
SUMMARY_FADE = 0.8      # the untouched covers dimming after the final one settles
FLIP_SECONDS = 0.65     # the oldest row turning over to new anime as a round opens (as Plot Points' words do)
FLIP_WAIT = 1.5         # ...once the new covers have arrived, or after this long, so a slow one can't hold it up
DIM = 0.62              # how dark the grid gets behind the spotlight, or untouched covers in the final summary
MATCH_GREEN = (60, 200, 90, 255)
ALONE_RED = (230, 60, 60, 255)
BLACK = (0, 0, 0, 255)
STRIP_SHARE = 0.15      # of the screen's height kept under the board: the players, then the info popup


def points_text(points):
    return f"{points} PT" if abs(points) == 1 else f"{points} PTS"


def signed(points):
    return f"+{points}" if points > 0 else f"−{-points}" if points < 0 else "0"


def rules_lines(view):
    return (
        f"Everyone sees a **word** and a board of **{view['size']} anime**.",
        f"Pick the anime that fit the word, **up to {view['most']}**. Everyone picks at once, in secret.",
        "Then the picked anime are revealed **one at a time**, each with its theme.",
        "Each round has a **new word**, and the oldest row of anime makes way for **a new row**.",
    )


def scoring_lines(scoring):
    return (
        f"**A pick someone else also made:** +{points_text(scoring['shared'])}.",
        f"**A pick nobody else made:** −{points_text(scoring['lone'])}.",
    )


def header_text(view):
    phase = view["phase"]
    if phase in ("pick", "reveal") and view.get("word"):
        return view["word"].upper()
    if phase == "recap":
        return "ROUND SCORES"
    return "FINAL STANDINGS" if phase == "finished" else "VIBE CHECK"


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
    if phase == "pick":
        return f"PICK UP TO {view['most']} · {view['ready']}/{view['picking']} LOCKED IN"
    stage = view.get("reveal_stage")
    if stage == "intro":
        return f"{view['reveal_count']} ANIME PICKED"
    return None     # the info popup has this space while a cover is in the spotlight; the board says the rest


class Stage(PartyStage):
    HEADER, INFO, TURN = HEADER, INFO, TURN
    CLOCKED_PHASES = ("pick", "reveal", "recap")
    SOUNDS = ("card_up", "right", "nobody", "tada")

    def header_text(self, view):
        return header_text(view)

    def info_text(self, view):
        return info_text(view, self.join_url)

    def _scene(self, view):
        current = view.get("current")
        return view["turn"], view["phase"], view.get("reveal_stage"), current["number"] if current else None

    flip_key = flip_from = None

    def _flip_time(self, view, since):
        """Seconds into the row's flip, or None with no row flipping. It waits for the new covers' art (up to
        FLIP_WAIT), so they don't turn face-up blank and pop in after."""
        replaced = view.get("replaced")
        if not replaced:
            return None
        key = (view["game"], view["turn"])
        if self.flip_key != key:
            self.flip_key, self.flip_from = key, None
        if self.flip_from is None:
            if since < FLIP_WAIT and any(self._art(view["board"][place]) is None for place in replaced):
                return 0.0
            self.flip_from = since
        return since - self.flip_from

    def _cover_cards(self, view):
        return [*(view.get("board") or []), *(view.get("replaced") or {}).values()]

    def _animation(self, view, since):
        stage = view.get("reveal_stage")
        flip = self._flip_time(view, since)
        flipping = flip is not None and flip < FLIP_SECONDS
        lifting = stage in ("card", "board", "summary") and since < REVEAL_RISE
        fading = stage == "summary" and since < REVEAL_RISE + SUMMARY_FADE
        moving = flipping or lifting or fading
        recap = since if view["phase"] == "recap" else RECAP_DONE
        shown = (since >= PICKERS_AT, since >= RESULT_AT) if stage == "card" else None
        return int(since * 20) if moving else -1, int(recap * 15) if recap < RECAP_DONE else -1, shown

    def _draw(self, canvas, view, area, since):
        phase = view["phase"]
        if phase == "lobby":
            self.RULES, self.SCORING = rules_lines(view), scoring_lines(view["scoring"])
            self._draw_lobby(canvas, view, area)
        elif phase in ("recap", "finished"):
            self._draw_table(canvas, view, area, since if phase == "recap" else RECAP_DONE)
        elif view.get("board"):
            if view.get("reveal_stage") != "card" or since >= RESULT_AT:
                self.frame_sound = self._sound(view)
            self._draw_round(canvas, view, area, since)

    @staticmethod
    def _sound(view):
        """The board turning up as the picking starts; then each cover's result: the two bells for a match, the
        bright chord when everyone in the round picked it, the "aww" for a pick nobody else made."""
        if view["phase"] == "pick":
            return "card_up", 0
        current = view.get("current")
        if not current:
            return None
        pickers = len(current["pickers"])
        if pickers < 2:
            return "nobody", 0
        return ("tada", 0) if pickers >= 3 and pickers >= len(view["players"]) else ("right", 0)

    # ── layout ────────────────────────────────────────────────────────────
    def _reserved_bottom(self, view, h):
        # Kept the whole round, so the board never moves under the players or the info popup.
        return round(h * STRIP_SHARE) if view["phase"] in ("pick", "reveal") else 0

    def _layout(self, view, area):
        """The covers as large as the board allows (14 make two even rows of 7), as even a grid as the columns, a
        short last row centred."""
        count = max(1, len(view["board"]))
        gap = max(4, round((area[3] - area[1]) * .02))
        card_w, card_h, cells = _grid(count, area, CARD_ASPECT, gap)
        grid = (min(x for x, _y in cells), min(y for _x, y in cells),
                max(x for x, _y in cells) + card_w, max(y for _x, y in cells) + card_h)
        return {"cells": cells, "card_w": card_w, "card_h": card_h, "grid": grid}

    # ── pieces ────────────────────────────────────────────────────────────
    def _draw_grid(self, canvas, view, layout, since, lifted=None, lift=0.0):
        draw = ImageDraw.Draw(canvas)
        w, h = layout["card_w"], layout["card_h"]
        stage = view.get("reveal_stage")
        flip = self._flip_time(view, since)
        replaced = view["replaced"] if flip is not None and flip < FLIP_SECONDS else {}
        for place, (card, (x, y)) in enumerate(zip(view["board"], layout["cells"])):
            if place == lifted:
                continue
            pickers = card.get("pickers")
            if place in replaced:
                # The old cover turns edge-on, then the new one turns face-up, staying centred in its place.
                face = cos(pi * flip / FLIP_SECONDS)
                shown = replaced[place] if face > 0 else card
                tile = Image.new("RGBA", (w, h))
                self._card(tile, 0, 0, w, h, card=shown, caption=shown["title"], wrap=2, fast=True)
                width = max(1, round(w * abs(face)))
                canvas.alpha_composite(tile.resize((width, h), Image.Resampling.BILINEAR), (x + (w - width) // 2, y))
                continue
            self._card(canvas, x, y, w, h, card=card, caption=card["title"], wrap=2)
            if pickers:
                # Revealed: its edge green for a match, red for a lone pick (inside the cover, so neighbours' edges
                # keep the grid's gap), and who picked it across the top of the art, clear of the title.
                edge = max(4, self.border * 2)
                draw.rectangle((x, y, x + w - 1, y + h - 1), outline=MATCH_GREEN if len(pickers) > 1 else ALONE_RED,
                               width=edge)
                inset = edge + self.border
                self._tokens(draw, x + inset, y + inset, w - 2 * inset, round(w * self._names_ratio(2)), pickers)
            self.hitboxes.append(((x, y, x + w, y + h), card))
        fade = _smooth((since - REVEAL_RISE) / SUMMARY_FADE) if stage == "summary" else 0.0
        if not (lift or fade):
            return
        # Every cover steps back equally behind the spotlight. Only the final summary distinguishes untouched ones.
        layer = Image.new("RGBA", canvas.size)
        layer_draw = ImageDraw.Draw(layer)
        for place, (card, (x, y)) in enumerate(zip(view["board"], layout["cells"])):
            if place == lifted:
                continue
            shade = DIM * (lift if card.get("picked") else max(lift, fade))
            if shade:
                layer_draw.rectangle((x, y, x + w - 1, y + h - 1), fill=(0, 0, 0, round(255 * shade)))
        canvas.alpha_composite(layer)

    def _draw_strip(self, canvas, view):
        """The players under the board while picking, each filled in once they've locked in (never what they
        picked). The reveal leaves the strip to the info popup."""
        if view["phase"] != "pick":
            return
        draw = ImageDraw.Draw(canvas)
        ballots = [{"name": player["name"], "voted": player["done"]} for player in view["players"]]
        for name, done, rect in self._ballot_layout(ballots):
            if done:
                self._token_chip(draw, rect, name, name)
            else:
                self._draw_waiting_token(draw, rect, name)

    @staticmethod
    def _spotlight_layout(area):
        """A fixed destination for the cover to rise into and return from."""
        ax0, ay0, ax1, ay1 = area
        full_h = min((ay1 - ay0) * .96, (ax1 - ax0) * .72)
        pad = round(full_h * .045)
        card_h = round(full_h - 2 * pad)
        card_w = round(card_h * .7)
        text_w = min(round(card_w * 1.45), round(ax1 - ax0 - card_w - 3 * pad))
        full_w = card_w + text_w + 3 * pad
        cx, cy = (ax0 + ax1) / 2, (ay0 + ay1) / 2
        box = (round(cx - full_w / 2), round(cy - full_h / 2), round(cx + full_w / 2), round(cy + full_h / 2))
        cover = (box[0] + pad, round(cy - card_h / 2), card_w, card_h)
        return box, cover, pad

    def _spotlight(self, canvas, current, box, cover, pad, since):
        """Once the cover has settled, reveal its title, pickers and result in turn."""
        draw = ImageDraw.Draw(canvas)
        ink = self._panel(draw, box)
        x0, y0, x1, y1 = box
        x, y, w, h = cover
        self._card(canvas, x, y, w, h, card=current, thick=True)
        self.hitboxes.insert(0, ((x, y, x + w, y + h), current))
        left, right = x + w + pad, x1 - pad
        text_w = right - left
        px = min(self.fs(56), round((y1 - y0) * .1))
        small = _font(max(10, round(px * .48)))
        y = y0 + pad
        draw.text((left, y), f"{current['number']} OF {current['of']}", font=small, fill=_mid_ink())
        y += round(small.size * 1.7)
        size, rows = self._title_rows(current["title"], px, text_w)
        for row in rows:
            draw.text((left, y), row, font=_font(size, row), fill=ink)
            y += round(size * 1.18)
        if since < PICKERS_AT:
            return
        y += round(px * .45)
        pickers = current["pickers"]
        draw.text((left, y), "PICKED BY", font=small, fill=_mid_ink())
        y += round(small.size * 1.5)
        result_font = _font(max(10, round(px * .62)))
        tag_h = round(result_font.size * 1.6)
        bottom = y1 - pad - tag_h - round(px * .35)
        # The names as large as fits above the result, down to a size still readable across the room.
        for chip_px in range(round(px * .62), 11, -1):
            if self._chip_rows(None, left, y, text_w, pickers, _font(chip_px)) <= bottom:
                break
        self._chip_rows(draw, left, y, text_w, pickers, _font(chip_px))
        if since < RESULT_AT:
            return
        # The result on a colour of its own, at the bottom.
        points = current["points"]
        matched = len(pickers) > 1
        if matched:
            text = f"MATCH!  {signed(points)} EACH" if points else "MATCH!"
        else:
            text = f"ALONE  {signed(points)}" if points else "ALONE"
        font, text = _fit(text, result_font.size, 10, text_w - result_font.size)
        top = y1 - pad - tag_h
        tag_w = round(_width(font, text)) + font.size
        draw.rectangle((left, top, left + tag_w, top + tag_h), fill=MATCH_GREEN if matched else ALONE_RED)
        draw.text((left + tag_w / 2, top + tag_h / 2), text, font=font, fill=BLACK if matched else WHITE, anchor="mm")

    @staticmethod
    def _title_rows(text, px, width, most=3):
        """(font size, lines) for a title: the largest size (down to half of px) where it wraps into `most` lines
        without cutting a word; past that, the smallest size, its last line cut to fit."""
        words = str(text).split()
        for size in range(px, max(11, px // 2) - 1, -1):
            font = _font(size, text)
            rows, line = [], ""
            for word in words:
                trial = f"{line} {word}".strip()
                if _width(font, trial) <= width or not line:
                    line = trial
                else:
                    rows.append(line)
                    line = word
            if line:
                rows.append(line)
            if len(rows) <= most and all(_width(font, row) <= width for row in rows):
                return size, rows
        rows = rows[:most - 1] + [" ".join(rows[most - 1:])] if len(rows) > most else rows
        return size, [_fit(row, size, size, width)[1] for row in rows]

    def _chip_rows(self, draw, left, top, width, names, font):
        """Name chips in rows (only measured when draw is None); returns the y under them."""
        chip_h = round(font.size * 1.24)
        gap = round(font.size * .4)
        x, y = left, top
        for name in names:
            chip_w = min(width, round(_width(font, name)) + 2 * round(font.size * .45))
            if x > left and x + chip_w > left + width:
                x, y = left, y + chip_h + gap
            if draw is not None:
                chip_w = self._name_chip(draw, x, y + chip_h / 2, name, font, width=width)
            x += chip_w + gap
        return y + chip_h

    # ── the round ─────────────────────────────────────────────────────────
    def _draw_round(self, canvas, view, area, since):
        layout = self._layout(view, area)
        current = view.get("current")
        place, lift = None, 0.0
        if current:
            place = current["place"]
            lift = _smooth(since / REVEAL_RISE)
        elif view.get("reveal_stage") in ("board", "summary") and since < REVEAL_RISE:
            place = next((i for i, card in enumerate(view["board"]) if card["id"] == view.get("playing")), None)
            lift = 1 - _smooth(since / REVEAL_RISE)
        self._draw_grid(canvas, view, layout, since, place, lift)
        self._draw_strip(canvas, view)
        if place is None:
            return
        box, cover, pad = self._spotlight_layout(area)
        if current and lift >= 1:
            self._spotlight(canvas, current, box, cover, pad, since)
        else:
            slot = (*layout["cells"][place], layout["card_w"], layout["card_h"])
            x, y, w, h = (round(start + (end - start) * lift) for start, end in zip(slot, cover))
            card = view["board"][place]
            self._card(canvas, x, y, w, h, card=card, fast=True)
            self.hitboxes.insert(0, ((x, y, x + w, y + h), card))
