"""Fake Title board on the mpv window: the anime's cover (its title hidden) on the left, the titles on the right.

While everyone writes, the cover sits beside a panel asking for a made-up title, and each player's token fills in
once they've written one (without showing it). At the vote the titles line up beside the cover, lettered (in
two columns once there are more than six players). The reveal goes through the ones someone picked, the least picked
first: under each, who wrote it on the left and who fell for it on the right, the fake dimming. Then the real
title lights up gold, the fakes nobody picked are labelled, and the cover shows as it really is, with its theme. The bottom of the screen is
kept for the tokens, and then for that anime's info popup.
"""

import math

from PIL import Image, ImageDraw

from _app_scripts.playback import osd_text
from _app_scripts.queue_round.fake_title_game import REVEAL_LEAD, REVEAL_STEP
from _app_scripts.queue_round.party_stage import (
    IMAGE_ASPECT, RECAP_DONE, WHITE, PartyStage, _drawable, _fit, _font, _smooth, _width,
)


HEADER = "Fake Title"
INFO = "Fake Title Info"
TURN = "Fake Title Turn"
STRIP_SHARE = 0.17        # of the screen's height kept under the board: the players, then the info popup
APPEAR = 0.35             # a title's authors and voters fading in
REST_DELAY = 0.9          # after the real title, the fakes nobody picked are labelled, all at once
GOLD = (255, 196, 40, 255)
DIM = (0, 0, 0, 150)
LETTER_FILL = (0, 0, 0, 235)
OTHER_ANIME = "ANOTHER ANIME"   # a title the game added: another anime's real title
LABEL_INK = (255, 255, 255, 190)    # "BY", "FOOLED", "FOUND BY" before the name chips
COLUMN_ROWS = 6         # titles in a column; with more, they go in two


def points_text(points):
    return f"{points} PT" if points == 1 else f"{points} PTS"


def rules_lines(_view):
    return (
        "Each round shows the cover of an anime you probably haven't seen, with its title hidden.",
        "Everyone **makes up a title** for it, one that could pass for the real thing.",
        "Then everyone **picks the real title** out of all the titles written.",
        "With fewer than three made-up titles, real titles of other anime join in.",
    )


def scoring_lines(view):
    scoring = view["scoring"]
    return (f"**Real title:** +{points_text(scoring['found'])} for picking it.",
            f"**Fooling:** +{points_text(scoring['fooled'])} for each player who picks your title.")


def header_text(view):
    phase = view["phase"]
    # Short enough for one line, so the board doesn't shift (the real title shows in gold beside the cover).
    if phase == "write":
        return "MAKE UP A TITLE"
    if phase == "vote":
        return "WHICH IS THE REAL TITLE?"
    if phase == "reveal":
        return "WHO WROTE WHAT?"
    if phase == "result":
        return "THE REAL TITLE"
    if phase == "recap":
        return "ROUND SCORES"
    return "FINAL STANDINGS" if phase == "finished" else "FAKE TITLE"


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
    if phase == "write":
        text = f"WRITE A TITLE · {view['written']}/{view['playing_count']} IN"
        return ("NEW COVER · " + text) if view.get("status") else text
    if phase == "vote":
        return f"PICK THE REAL TITLE · {view['voted']}/{view['playing_count']} IN"
    return None     # the titles speak for themselves, and the info popup has this space at the result


class Stage(PartyStage):
    HEADER, INFO, TURN = HEADER, INFO, TURN

    def header_text(self, view):
        return header_text(view)

    def info_text(self, view):
        return info_text(view, self.join_url)

    def _cover_cards(self, view):
        return [view["card"]] if view.get("card") else []

    def _reserved_bottom(self, view, h):
        # Kept the whole round, so the board never moves under the strip or the info popup.
        return round(h * STRIP_SHARE) if view["phase"] in ("write", "vote", "reveal", "result") else 0

    def _reveal_end(self, view):
        return REVEAL_LEAD + len(view.get("order") or ()) * view.get("reveal_step", REVEAL_STEP)

    def _animation(self, view, since):
        phase = view["phase"]
        moving = phase == "reveal" and since < self._reveal_end(view) + APPEAR
        recap = since if phase == "recap" else RECAP_DONE
        return int(since * 20) if moving else -1, int(recap * 15) if recap < RECAP_DONE else -1

    def _draw(self, canvas, view, area, since):
        phase = view["phase"]
        if phase == "lobby":
            self.RULES, self.SCORING = rules_lines(view), scoring_lines(view)
            self._draw_lobby(canvas, view, area)
        elif phase in ("recap", "finished"):
            self._draw_table(canvas, view, area, since if phase == "recap" else RECAP_DONE)
        elif phase in ("write", "vote", "reveal", "result") and view.get("card"):
            columns = self._columns(view)
            cover, side = self._split(area, columns)
            self._draw_cover(canvas, view, cover)
            if phase == "write":
                self._draw_prompt(canvas, view, side)
            elif view.get("options"):
                self._draw_titles(canvas, view, side, columns, since if phase == "reveal" else float("inf"))
            if phase in ("write", "vote"):
                self._draw_strip(canvas, view)

    # ── layout ────────────────────────────────────────────────────────────
    @staticmethod
    def _columns(view):
        """Two columns of titles once there could be more than fit one (everyone writes one, plus the real one):
        set by the players, not the titles, so the cover keeps its size all round."""
        return 2 if max(len(view.get("options") or ()), view.get("playing_count", 0) + 1) > COLUMN_ROWS else 1

    def _split(self, area, columns):
        """The cover on the left, as tall as the board allows (narrower beside two columns of titles); the rest of
        the width for the titles."""
        x0, y0, x1, y1 = area
        height = y1 - y0
        cover_w = min(round(height * IMAGE_ASPECT), round((x1 - x0) * (.38 if columns == 1 else .26)))
        cover_h = round(cover_w / IMAGE_ASPECT)
        gap = round((x1 - x0) * .03)
        cover = (x0, y0 + (height - cover_h) // 2, cover_w, cover_h)
        return cover, (x0 + cover_w + gap, y0, x1, y1)

    def _draw_cover(self, canvas, view, cover):
        x, y, w, h = cover
        result = view["phase"] == "result"
        if result:
            self._frame(ImageDraw.Draw(canvas), x, y, w, h, GOLD)
        self._card(canvas, x, y, w, h, card=view["card"], thick=result)
        self.hitboxes.append(((x, y, x + w, y + h), view["card"]))

    def _draw_strip(self, canvas, view):
        """Everyone's token, filled in once they've written (or voted)."""
        draw = ImageDraw.Draw(canvas)
        ballots = [{"name": player["name"], "voted": player["done"]} for player in view.get("players") or ()]
        for name, done, rect in self._ballot_layout(ballots):
            if done:
                self._token_chip(draw, rect, name, name)
            else:
                self._draw_waiting_token(draw, rect, name)

    # ── writing ───────────────────────────────────────────────────────────
    def _draw_prompt(self, canvas, view, side):
        """A panel beside the cover: what to do, and what it scores."""
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = side
        width = x1 - x0
        px = min(self.fs(58), round(width * .085))
        hint_px = max(12, round(px * .46))
        pad = round(px * .7)
        lines = [("WHAT COULD IT BE CALLED?", _font(px), None),
                 ("Write a title that could pass for the real one.", _font(hint_px), 200),
                 (f"+{points_text(view['scoring']['fooled'])} for each player it fools.", _font(hint_px), 200)]
        heights = [round(px * 1.5), round(hint_px * 1.6), round(hint_px * 1.6)]
        box_h = sum(heights) + 2 * pad
        top = y0 + ((y1 - y0) - box_h) // 2
        ink = self._panel(draw, (x0, top, x1, top + box_h))
        y = top + pad
        for (text, font, alpha), height in zip(lines, heights):
            font, text = _fit(text, font.size, 10, width - 2 * pad)
            draw.text(((x0 + x1) / 2, y + height / 2), text, font=font,
                      fill=ink if alpha is None else (*ink[:3], alpha), anchor="mm")
            y += height

    # ── voting and the reveal ─────────────────────────────────────────────
    @staticmethod
    def _rows(count, side, columns):
        """Each title's row: down the first column, then the second."""
        x0, y0, x1, y1 = side
        height = y1 - y0
        per_column = math.ceil(count / columns)
        gap = max(4, round(height * .018))
        column_gap = round((x1 - x0) * .025)
        column_w = (x1 - x0 - (columns - 1) * column_gap) / columns
        row_h = min((height - (per_column - 1) * gap) / per_column, height * .17)
        top = y0 + (height - (per_column * row_h + (per_column - 1) * gap)) / 2
        rects = []
        for index in range(count):
            column, row = divmod(index, per_column)
            left, y = x0 + column * (column_w + column_gap), top + row * (row_h + gap)
            rects.append((round(left), round(y), round(left + column_w), round(y + row_h)))
        return rects

    @staticmethod
    def _row_boxes(rect, revealing):
        """A row's letter width, the box for its title and, at the reveal, the line under the title for who wrote
        it and who picked it."""
        x0, y0, x1, y1 = rect
        row_h = y1 - y0
        letter = round(row_h * .72)
        pad = max(6, round(row_h * .14))
        left, right = x0 + letter + pad, x1 - pad
        if not revealing:
            return letter, (left, y0, right, y1), None
        split = y0 + round(row_h * .55)
        return letter, (left, y0 + round(pad * .35), right, split), (left, split, right, y1 - round(pad * .45))

    def _draw_titles(self, canvas, view, side, columns, since):
        """The titles, lettered. At the reveal each one shows who wrote it and who picked it, in order, the
        fakes dimming; the real title, last, lights up gold."""
        options = view["options"]
        order = view.get("order") or []
        step = view.get("reveal_step", REVEAL_STEP)
        lead = view.get("reveal_lead", REVEAL_LEAD)
        revealing = bool(order)
        scoring = view["scoring"] if view["phase"] == "result" else None
        rows = self._rows(len(options), side, columns)
        _letter, (left, top, right, bottom), _tags = self._row_boxes(rows[0], revealing)
        row_h = rows[0][3] - rows[0][1]
        # While voting, every title the same size (a smaller one would pick a title out), on up to three lines.
        # Once the votes are in, each as large as it fits on two lines above who wrote and picked it.
        most = 2 if revealing else 3
        cap = round(row_h * (.3 if revealing else .4))
        shared = None if revealing else self._title_size([option["text"] for option in options], right - left,
                                                         bottom - top, cap, most)
        rest_at = lead + (len(order) - 1) * step + REST_DELAY
        for option, rect in zip(options, rows):
            shown = 0.0
            if revealing:
                at = lead + order.index(option["id"]) * step if option["id"] in order else rest_at
                shown = _smooth((since - at) / APPEAR)
            px = shared or self._title_size([option["text"]], right - left, bottom - top, cap, most)
            self._draw_title_row(canvas, rect, option, shown, revealing, scoring, px, most)

    @staticmethod
    def _lines(text, px, width, most):
        """A title's lines at this size: one if it fits, or up to most; None if it needs more."""
        if _width(_font(px), text) <= width:
            return [text]
        rows = osd_text._ass_wrap_text(text, px, width)
        return rows if len(rows) <= most and all(_width(_font(px), row) <= width for row in rows) else None

    def _title_size(self, texts, width, height, cap, most):
        """The largest size (up to cap) at which each of these titles fits the box, on up to most lines."""
        texts = [_drawable(text) for text in texts]
        smallest = max(8, round(cap * .45))
        for px in range(cap, smallest - 1, -1):
            line_h = round(px * 1.15)
            if all((lines := self._lines(text, px, width, most)) and len(lines) * line_h <= height * .95
                   for text in texts):
                return px
        return smallest

    def _draw_title_row(self, canvas, rect, option, shown, revealing, scoring, px, most):
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = rect
        row_h = y1 - y0
        real = shown > 0 and option.get("real")
        if real:
            self._frame(draw, x0, y0, x1 - x0, row_h, GOLD)
        ink = self._panel(draw, rect)
        letter, title_box, tags_box = self._row_boxes(rect, revealing)
        draw.rectangle((x0, y0, x0 + letter, y1), fill=GOLD if real else LETTER_FILL)
        draw.text((x0 + letter / 2, (y0 + y1) / 2), option["id"], font=_font(min(letter * .62, row_h * .5)),
                  fill=(0, 0, 0, 255) if real else WHITE, anchor="mm")
        self._row_title(draw, option["text"], title_box, ink, px, most)
        if shown <= 0:
            return
        layer = Image.new("RGBA", canvas.size)
        if not option.get("real"):      # a fake, found out: it dims
            layer.alpha_composite(Image.new("RGBA", (max(1, x1 - x0), max(1, row_h)), DIM), (x0, y0))
        self._row_tags(ImageDraw.Draw(layer), option, tags_box, scoring)
        if shown < 1:
            layer.putalpha(layer.getchannel("A").point(lambda a: round(a * shown)))
        canvas.alpha_composite(layer)

    def _row_title(self, draw, text, box, ink, px, most):
        """A title at the size given, on up to most lines (shortened, if even that can't fit it)."""
        left, top, right, bottom = box
        text = _drawable(text)
        line_h = round(px * 1.15)
        rows = self._lines(text, px, right - left, most)
        if rows is None or len(rows) * line_h > bottom - top:
            rows = [_fit(text, px, px, right - left)[1]]
        first = top + (bottom - top - len(rows) * line_h) / 2 + line_h / 2
        for index, row in enumerate(rows):
            draw.text((left, first + index * line_h), row, font=_font(px), fill=ink, anchor="lm")

    def _row_tags(self, draw, option, box, scoring):
        """Under the title: who wrote it on the left ("BY" the writers, "REAL TITLE" or "ANOTHER ANIME"), who
        picked it on the right ("FOOLED" or "FOUND BY"). At the result (scoring given), what each scored for it."""
        x0, y0, x1, y1 = box
        width = x1 - x0
        spacer = round(width * .05)
        voters = option.get("voters") or []
        if option.get("real"):
            found = scoring["found"] if scoring else 0
            picks = [(name, f"{name} +{found}" if found else name) for name in voters]
            tag_w = self._tag(None, "REAL TITLE", box, GOLD)
            beside = self._chip_layout("FOUND BY", picks, (x0 + tag_w + spacer, y0, x1, y1))
            if voters and beside["crowded"]:    # the names need the whole line: the gold frame says it's the one
                self._chip_group(draw, self._chip_layout("FOUND BY", picks, box), box, "left")
                return
            self._tag(draw, "REAL TITLE", box, GOLD)
            if voters:
                self._chip_group(draw, beside, (x0 + tag_w + spacer, y0, x1, y1), "right")
            else:
                self._chip_group(draw, self._chip_layout("NOBODY FOUND IT", [], box), box, "right")
            return
        if option.get("house"):
            used = self._tag(draw, OTHER_ANIME, box, (255, 255, 255, 235))
        else:
            fooled = scoring["fooled"] * len(voters) if scoring else 0
            writers = [(name, f"{name} +{fooled}" if fooled else name) for name in option["authors"]]
            writers_box = (x0, y0, x0 + round(width * .5), y1)
            used = self._chip_group(draw, self._chip_layout("BY", writers, writers_box), writers_box, "left")
        picks_box = (x0 + used + spacer, y0, x1, y1)
        picks = [(name, name) for name in voters]
        self._chip_group(draw, self._chip_layout("FOOLED" if voters else "NOBODY PICKED IT", picks, picks_box),
                         picks_box, "right")

    def _tag(self, draw, text, box, fill):
        """A label on a colour of its own at the left of the box (drawn unless draw is None); returns its width."""
        x0, y0, x1, y1 = box
        chip_h = round((y1 - y0) * .8)
        font, text = _fit(text, max(8, round(chip_h / 1.5)), 8, x1 - x0)
        width = round(_width(font, text)) + font.size
        if draw is not None:
            mid = (y0 + y1) / 2
            draw.rectangle((x0, round(mid - chip_h / 2), x0 + width, round(mid + chip_h / 2)), fill=fill)
            draw.text((x0 + width / 2, mid), text, font=font, fill=(0, 0, 0, 255), anchor="mm")
        return width

    def _chip_layout(self, label, chips, box):
        """How a small label and name chips fit on one line in the box. Names squeeze (shortened) to fit; a crowd
        gets coloured squares with initials, like a crowded card's votes; and past that, "+N" for the rest."""
        x0, y0, x1, y1 = box
        chip_h = round((y1 - y0) * .8)
        px = max(8, round(chip_h / 1.5))
        gap = max(2, round(px * .35))
        label_font = _font(max(8, round(px * .8)))
        label_w = round(_width(label_font, label)) + (gap * 2 if chips else 0)
        font = _font(px)
        room = x1 - x0 - label_w

        def span(chip_widths):
            return sum(chip_widths) + gap * max(0, len(chip_widths) - 1)

        widths = [round(_width(font, text)) + px for _name, text in chips]
        crowded = False
        if span(widths) > room:
            each = max(round(px * 2.6), (room - gap * (len(chips) - 1)) // len(chips))
            widths = [min(chip_w, each) for chip_w in widths]
        if span(widths) > room:
            crowded = True
            chips = [(name, name[:1]) for name, _text in chips]
            widths = [round(chip_h * .8)] * len(chips)
            gap = max(2, round(gap * .6))
        shown = list(zip(chips, widths))
        if span(widths) > room:
            for keep in range(len(chips) - 1, -1, -1):
                extra = f"+{len(chips) - keep}"
                extra_w = round(_width(font, extra)) + px
                if span(widths[:keep] + [extra_w]) <= room:
                    break
            shown = list(zip(chips[:keep], widths[:keep])) + [((None, extra), extra_w)]
        return {"label": label, "label_font": label_font, "label_w": label_w, "shown": shown, "gap": gap,
                "chip_h": chip_h, "crowded": crowded,
                "total": min(x1 - x0, label_w + span([chip_w for _chip, chip_w in shown]))}

    def _chip_group(self, draw, layout, box, align):
        """Draw a _chip_layout in the box, left- or right-aligned; returns the width used."""
        x0, y0, x1, y1 = box
        mid = (y0 + y1) / 2
        chip_h, gap = layout["chip_h"], layout["gap"]
        x = x0 if align == "left" else max(x0, x1 - layout["total"])
        draw.text((x, mid), layout["label"], font=layout["label_font"], fill=LABEL_INK, anchor="lm")
        x += layout["label_w"]
        for (name, text), chip_w in layout["shown"]:
            self._token_chip(draw, (x, round(mid - chip_h / 2), x + chip_w, round(mid + chip_h / 2)), name, text)
            x += chip_w + gap
        return layout["total"]
