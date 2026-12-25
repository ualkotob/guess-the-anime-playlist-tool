"""Fake Title board on the mpv window: the anime's cover (its title hidden) on the left, the titles on the right.

While everyone writes, the cover sits beside a panel asking for a made-up title, and each player's token fills in
once they've written one (without showing it). At the vote the titles line up beside the cover, lettered (in
two columns once there are more than six players), and everyone's token waits under the board once they've picked.

The reveal goes one title at a time, like Storyteller's: each title someone picked (the least picked first, the real
title last) rises from its row to the middle of the titles, the rest dimming behind it. The tokens of whoever picked
it fly up from under the board to join it; a beat; then the verdict lands: a stamp (FAKE, OTHER ANIME or REAL) and
whose fake it was, with the points. It goes back down into its row, now showing who wrote it and who picked it, the
fakes dimmed and the real title in gold. Once the real title is out, the fakes nobody picked are labelled together.
At the result the cover shows as it really is, with its theme; the bottom of the screen is kept for the tokens, and
then for that anime's info popup.
"""

import math

from PIL import Image, ImageDraw

from _app_scripts.playback import osd_text
from _app_scripts.queue_round import party_lobby
from _app_scripts.queue_round.fake_title_game import PICK_MOVE, PICK_WAIT, RISE, SETTLE, VERDICT, pick_step, reveal_plan
from _app_scripts.queue_round.party_stage import (
    IMAGE_ASPECT, RECAP_DONE, WHITE, PartyStage, _drawable, _fit, _font, _mid_ink, _panel_colors, _smooth, _width,
)


HEADER = "Fake Title"
INFO = "Fake Title Info"
TURN = "Fake Title Turn"
STRIP_SHARE = 0.17        # of the screen's height kept under the board: the players, then the info popup
REST_APPEAR = 0.35        # the fakes nobody picked being labelled, once the real title is out
GOLD = (255, 196, 40, 255)
STAMP_RED = (230, 40, 55, 255)
STAMP_EDGE = (20, 0, 5, 255)
SPOT_DIM = 165            # how dark the titles go behind the one having its turn
SPOT_FILL = 250           # the panel in the middle is solid, so the titles behind it don't show through
SPOT_FROM = 0.85          # ...and zooms up from this size as it comes up
STAMP_SHARE = 0.22        # of the panel's text width kept at the bottom right for the verdict's stamp
LETTER_FILL = (0, 0, 0, 235)
LETTER_DIM = (255, 255, 255, 120)   # a fake's letter, once it's found out
OTHER_ANIME = "ANOTHER ANIME"   # a title the game added: another anime's real title
COLUMN_ROWS = 6         # titles in a column; with more, they go in two
TAG_SCALES = (1.0, .9, .8, .7, .6)  # a crowded line of names shrinks this far before using initials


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
        return "REAL OR FAKE?"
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


def reveal_counts(view):
    """How many picked each title, in the order they're revealed (what the game timed the reveal by)."""
    voters = {option["id"]: option.get("voters") or [] for option in view.get("options") or ()}
    return [len(voters.get(option_id, ())) for option_id in view.get("order") or ()]


class Stage(PartyStage):
    HEADER, INFO, TURN = HEADER, INFO, TURN
    CLOCKED_PHASES = ("reveal",)
    SOUNDS = ("stamp", "real_stamp")

    def header_text(self, view):
        return header_text(view)

    def info_text(self, view):
        return info_text(view, self.join_url)

    def _cover_cards(self, view):
        samples = view.get("rules_samples") or {}
        return [card for card in (view.get("card"), samples.get("card")) if card]

    def _reserved_bottom(self, view, h):
        # Kept the whole round, so the board never moves under the strip or the info popup.
        return round(h * STRIP_SHARE) if view["phase"] in ("write", "vote", "reveal", "result") else 0

    def _animation(self, view, since):
        phase = view["phase"]
        reveal = -1
        if phase == "reveal" and view.get("order"):
            moment = self._moment(view, since)
            # Frame steps only while something moves: a title held up for its beat is painted once.
            reveal = int(since * 20) if moment["moving"] else ("still", moment["index"], moment["part"])
        recap = since if phase == "recap" else RECAP_DONE
        return reveal, int(recap * 15) if recap < RECAP_DONE else -1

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

    # ── the lobby ─────────────────────────────────────────────────────────
    def lobby_rules(self, view):
        """How to play in three pictures: a censored cover, a fake title typed in, and the titles revealed."""
        samples = view.get("rules_samples") or {}
        if not samples:
            return None
        scoring = view["scoring"]
        return party_lobby.Rules(
            goal="**Spot the real title**, and **fool the others** with your fake one.",
            steps=(("An anime you've **probably never seen** comes up, its **title hidden**.",
                    lambda canvas, box: self._rules_cover(canvas, box, samples["card"])),
                   ("Everyone **makes up a title** for it, one that could pass for the real thing.",
                    lambda canvas, box: self._rules_write(canvas, box, samples["fakes"][0])),
                   ("Then everyone **votes** for the one they think is the **real title**.",
                    lambda canvas, box: self._rules_pick(canvas, box, samples, scoring))),
            scoring=(("pts", scoring["found"], "**Picking the real title**"),
                     ("pts", scoring["fooled"], "**Each player** who picks your fake")),
            ending=party_lobby.game_end(view))

    def _rules_cover(self, canvas, box, card):
        x0, y0, x1, y1 = box
        w = round((y1 - y0) * IMAGE_ASPECT)
        self._card(canvas, round((x0 + x1 - w) / 2), y0, w, y1 - y0, card=card)

    def _rules_write(self, canvas, box, fake):
        """The player page's box with a fake title typed in, and its button."""
        x0, y0, x1, y1 = box
        k = party_lobby.scale(self)
        draw = ImageDraw.Draw(canvas)
        width = min(x1 - x0 - round(20 * k), round(400 * k))
        left = round((x0 + x1 - width) / 2)
        label = _font(round(20 * k))
        field_h, button_h, gap = round(64 * k), round(56 * k), round(14 * k)
        top = y0 + (y1 - y0 - label.size * 1.6 - field_h - gap - button_h) / 2
        draw.text((left, top), "YOUR FAKE TITLE", font=label, fill=_mid_ink())
        top += round(label.size * 1.6)
        draw.rectangle((left, top, left + width, top + field_h), fill=(20, 20, 20, 255), outline=(120, 120, 120, 255),
                       width=max(2, round(2 * k)))
        font, fake = _fit(fake, 30 * k, 10, width - round(40 * k))
        draw.text((left + round(16 * k), top + field_h / 2), fake, font=font, fill=WHITE, anchor="lm")
        caret = left + round(16 * k) + round(_width(font, fake)) + round(4 * k)
        draw.line((caret, top + field_h * .22, caret, top + field_h * .78), fill=WHITE, width=max(2, round(3 * k)))
        top += field_h + gap
        party_lobby.button(self, draw, (left, top, left + width, top + button_h), "SUBMIT")

    def _rules_pick(self, canvas, box, samples, scoring):
        """Three titles revealed: a fake that fooled someone, the real one, and a fake nobody picked."""
        x0, y0, x1, y1 = box
        names = party_lobby.SAMPLE_NAMES
        gap = round(10 * party_lobby.scale(self))
        row_h = (y1 - y0 - 2 * gap) // 3
        fakes = samples["fakes"]
        options = [{"id": "A", "text": fakes[0], "authors": [names[1]], "voters": [names[0]]},
                   {"id": "B", "text": samples["title"], "real": True, "voters": [names[2], names[3]]},
                   {"id": "C", "text": fakes[1], "authors": [names[0]], "voters": []}]
        rects = [(x0, y0 + index * (row_h + gap), x1, y0 + index * (row_h + gap) + row_h) for index in range(3)]
        _letter, (left, top, right, bottom), _under = self._row_boxes(rects[0], True)
        px = self._title_size([option["text"] for option in options], right - left, bottom - top, round(row_h * .3), 2)
        for rect, option in zip(rects, options):
            self._draw_title_row(canvas, rect, option, True, px, 2, scoring)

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
        """A row's letter width, the box for its title and, once it's revealed, the line under the title for who
        wrote it and who picked it."""
        x0, y0, x1, y1 = rect
        row_h = y1 - y0
        letter = round(row_h * .72)
        pad = max(6, round(row_h * .14))
        left, right = x0 + letter + pad, x1 - pad
        if not revealing:
            return letter, (left, y0, right, y1), None
        split = y0 + round(row_h * .55)
        return letter, (left, y0 + round(pad * .35), right, split), (left, split, right, y1 - round(pad * .45))

    def _moment(self, view, since):
        """Where the reveal is: index is the title having its turn (its place in the order; -1 before the first,
        len(order) once they've all had one), rise how far it has come up, flights how far each of its pickers'
        tokens has flown, verdict how far the stamp has landed, settle how far the title has gone back down,
        rest how far the fakes nobody picked are labelled, part which still frame it is, and moving whether anything is."""
        steps, _end = reveal_plan(reveal_counts(view))
        moment = {"index": -1, "rise": 0.0, "flights": [], "verdict": 0.0, "settle": 0.0, "rest": 0.0,
                  "part": "lead", "moving": False}
        if not steps or since < steps[0]["start"]:
            return moment
        for index, step in enumerate(steps):
            if since >= step["end"]:
                continue
            count = step["count"]
            moment.update(
                index=index,
                rise=_smooth((since - step["start"]) / RISE),
                flights=[_smooth((since - step["picks"] - PICK_WAIT - order * pick_step(count)) / PICK_MOVE)
                         for order in range(count)],
                verdict=1.0 if since >= step["hold"] else max(0.0, (since - step["verdict"]) / VERDICT),
                settle=_smooth((since - step["settle"]) / SETTLE),
                part="suspense" if since < step["verdict"] else "hold",
                moving=(since < step["suspense"] or step["verdict"] <= since < step["hold"]
                        or since >= step["settle"]))
            return moment
        rest = since - steps[-1]["end"]     # the result draws everything in place: since is infinite
        moment.update(index=len(steps), rest=_smooth(rest / REST_APPEAR), part="done", moving=rest < REST_APPEAR)
        return moment

    def _draw_titles(self, canvas, view, side, columns, since):
        """The titles, lettered. At the vote, every title the same size (a smaller one would pick a title out);
        through the reveal, the ones still to come stay just as they were, while the one having its turn is drawn
        large in the middle, and the ones already out show who wrote them and who picked them."""
        options = view["options"]
        order = view.get("order") or []
        rows = self._rows(len(options), side, columns)
        _letter, (left, top, right, bottom), _tags = self._row_boxes(rows[0], False)
        row_h = rows[0][3] - rows[0][1]
        vote_px = self._title_size([option["text"] for option in options], right - left, bottom - top,
                                   round(row_h * .4), 3)
        if not order:       # the vote
            for option, rect in zip(options, rows):
                self._draw_title_row(canvas, rect, option, False, vote_px, 3)
            return
        moment = self._moment(view, since)
        turn = moment["index"]
        place = {option_id: index for index, option_id in enumerate(order)}
        scoring = view["scoring"]
        spot = None
        for option, rect in zip(options, rows):
            index = place.get(option["id"])
            if index is not None and index == turn:
                spot = (option, rect)
                if moment["settle"] > 0:        # going back down: its revealed row shows up under it
                    self._draw_revealed_row(canvas, rect, option, scoring, moment["settle"])
                else:
                    self._draw_title_row(canvas, rect, option, False, vote_px, 3)
            elif index is not None and index < turn:
                self._draw_revealed_row(canvas, rect, option, scoring)
            elif index is None and moment["rest"] > 0:
                self._draw_revealed_row(canvas, rect, option, scoring, moment["rest"])
            else:
                self._draw_title_row(canvas, rect, option, False, vote_px, 3)
        voters = {option["id"]: option.get("voters") or [] for option in options}
        gone = {name for option_id in order[:max(0, turn)] for name in voters.get(option_id, ())}
        flying = []
        if spot is not None:
            option, rect = spot
            if moment["verdict"] >= 1 and moment["settle"] == 0:
                self.frame_sound = ("real_stamp" if option["real"] else "stamp", option["id"])
            names = voters[option["id"]]
            flying = [(name, progress) for name, progress in zip(names, moment["flights"]) if progress > 0]
            gone |= {name for name, _progress in flying}
        slots = self._draw_reveal_strip(canvas, view, gone if turn < len(order) else None)
        if spot is not None:
            margin = max(3, round(self.border * 1.5)) + max(2, self.border) + 2      # the gold frame's room
            rows_box = (min(r[0] for r in rows) - margin, min(r[1] for r in rows) - margin,
                        max(r[2] for r in rows) + margin, max(r[3] for r in rows) + margin)
            self._draw_spotlight(canvas, view, side, rows_box, spot, moment, slots, flying)

    def _draw_revealed_row(self, canvas, rect, option, scoring, appear=1.0):
        """A row once its title is out: who wrote it and who picked it, the fakes dimmed, the real title in gold."""
        _letter, (left, top, right, bottom), _tags = self._row_boxes(rect, True)
        row_h = rect[3] - rect[1]
        px = self._title_size([option["text"]], right - left, bottom - top, round(row_h * .3), 2)
        margin = max(3, round(self.border * 1.5)) + max(2, self.border) + 2      # the gold frame's room
        x0, y0, x1, y1 = rect
        self._faded(canvas, (x0 - margin, y0 - margin, x1 + margin, y1 + margin), appear,
                    lambda target, dx, dy: self._draw_title_row(target, (x0 + dx, y0 + dy, x1 + dx, y1 + dy), option,
                                                                True, px, 2, scoring))

    def _faded(self, canvas, box, alpha, paint):
        """paint(target, dx, dy) at full strength, or onto a layer just the size of box laid on at alpha."""
        if alpha >= 1:
            paint(canvas, 0, 0)
            return
        if alpha <= 0:
            return
        x0, y0, x1, y1 = (round(value) for value in box)
        layer = Image.new("RGBA", (max(1, x1 - x0), max(1, y1 - y0)))
        paint(layer, -x0, -y0)
        layer.putalpha(layer.getchannel("A").point(lambda a: round(a * alpha)))
        canvas.alpha_composite(layer, (x0, y0))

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

    def _draw_title_row(self, canvas, rect, option, revealed, px, most, scoring=None):
        """A title's row: as at the vote, or revealed (the real title framed in gold, a fake dimmed, and under the
        title who wrote it and who picked it). Dimming fades to the settings' middle colour, so it reads on any
        panel."""
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = rect
        real = revealed and option.get("real")
        if real:
            self._frame(draw, x0, y0, x1 - x0, y1 - y0, GOLD)
        ink = self._panel(draw, rect)
        quiet = revealed and not real
        letter, title_box, tags_box = self._row_boxes(rect, revealed)
        draw.rectangle((x0, y0, x0 + letter, y1), fill=GOLD if real else LETTER_FILL)
        draw.text((x0 + letter / 2, (y0 + y1) / 2), option["id"], font=_font(min(letter * .62, (y1 - y0) * .5)),
                  fill=(0, 0, 0, 255) if real else LETTER_DIM if quiet else WHITE, anchor="mm")
        self._row_title(draw, option["text"], title_box, _mid_ink() if quiet else ink, px, most)
        if revealed:
            self._row_tags(draw, option, tags_box, scoring, _mid_ink() if quiet else ink)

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

    def _row_tags(self, draw, option, box, scoring, ink):
        """Under the title: who wrote it on the left ("BY" the writers, "REAL TITLE" or "ANOTHER ANIME"), who
        picked it on the right ("FOOLED" or "FOUND BY"), with what each scored for it. Labels are in the panel's
        own ink."""
        voters = option.get("voters") or []
        found, fooled = (scoring["found"], scoring["fooled"]) if scoring else (0, 0)
        if option.get("real"):
            picks = [(name, f"{name} +{found}" if found else name) for name in voters]
            right = ("FOUND BY", picks) if voters else ("NOBODY FOUND IT", [])
            # Names crowding the line take it all: the gold frame already says it's the real title.
            self._tag_line(draw, ("tag", "REAL TITLE", GOLD), right, box, ink, drop_left=bool(voters))
            return
        right = ("FOOLED", [(name, name) for name in voters]) if voters else ("NOBODY PICKED IT", [])
        if option.get("house"):
            left = ("tag", OTHER_ANIME, (255, 255, 255, 235))
        else:
            points = fooled * len(voters)
            left = ("chips", "BY", [(name, f"{name} +{points}" if points else name) for name in option["authors"]])
        self._tag_line(draw, left, right, box, ink)

    def _tag_line(self, draw, left, right, box, ink, drop_left=False):
        """Who wrote it on the left, who picked it on the right, in one line. When the names don't fit, the line
        shrinks (to TAG_SCALES[-1]) before any name is shortened, then before any turns into initials, and never
        hides a name behind "+N" while initials still fit."""
        x0, y0, x1, y1 = box
        width, height = x1 - x0, y1 - y0
        spacer = round(width * .04)

        def plan(scale, with_left=True):
            sub_h = max(8, round(height * scale))
            sy0 = y0 + (height - sub_h) // 2
            sub = (x0, sy0, x1, sy0 + sub_h)
            left_w, left_layout = 0, None
            if with_left and left[0] == "tag":
                left_w = self._tag(None, left[1], sub, left[2])
            elif with_left:
                left_layout = self._chip_layout(left[1], left[2], (x0, sy0, x0 + round(width * .55), sy0 + sub_h))
                left_w = left_layout["total"]
            right_box = (x0 + left_w + (spacer if with_left else 0), sy0, x1, sy0 + sub_h)
            return sub, left_w, left_layout, right_box, self._chip_layout(right[0], right[1], right_box)

        def full(layout, chips):        # every name whole
            if layout is None or not chips:
                return True
            if not clear(layout) or len(layout["shown"]) != len(chips):
                return False
            px = max(8, round(layout["chip_h"] / 1.5))
            return all(chip_w >= round(_width(_font(px), text)) + px
                       for (_name, text), ((_n, _t), chip_w) in zip(chips, layout["shown"]))

        def clear(layout):
            return layout is None or not layout["crowded"] and all(name for (name, _text), _w in layout["shown"])

        def whole(layout):
            return layout is None or all(name for (name, _text), _w in layout["shown"])

        tries = [plan(scale) for scale in TAG_SCALES]
        if drop_left:
            tries += [plan(scale, False) for scale in TAG_SCALES]
        left_chips = left[2] if left[0] == "chips" else []
        chosen = (next((t for t in tries if full(t[2], left_chips) and full(t[4], right[1])), None)
                  or next((t for t in tries if clear(t[2]) and clear(t[4])), None)
                  or next((t for t in tries if whole(t[2]) and whole(t[4])), None) or tries[len(TAG_SCALES) - 1])
        sub, left_w, left_layout, right_box, right_layout = chosen
        if right_box[0] > x0 or not drop_left:      # the left part, unless the names took the whole line
            if left[0] == "tag":
                self._tag(draw, left[1], sub, left[2])
            else:
                self._chip_group(draw, left_layout, (x0, sub[1], x0 + round(width * .55), sub[3]), "left",
                                 label_ink=(*ink[:3], 210))
        self._chip_group(draw, right_layout, right_box, "right" if right_box[0] > x0 else "left",
                         label_ink=(*ink[:3], 210))

    # ── the title having its turn ─────────────────────────────────────────
    def _draw_reveal_strip(self, canvas, view, gone):
        """The tokens of whoever picked a title, waiting under the board until their title has its turn (gone: the
        ones that have flown, or None once they all have). Returns where each waits."""
        voters = [player["name"] for player in view.get("players") or () if player["done"]]
        slots = {name: rect for name, _voted, rect in self._ballot_layout([{"name": name, "voted": True}
                                                                           for name in voters])}
        if gone is not None:
            draw = ImageDraw.Draw(canvas)
            for name, rect in slots.items():
                if name not in gone:
                    self._token_chip(draw, rect, name, name)
        return slots

    def _spot_layout(self, option, width, max_h):
        """The panel for the title having its turn: its letter down the left; the title, large, on up to three
        lines across the panel; under it, who picked it and a line kept for the verdict, so nothing moves when it
        lands, beside a corner kept for the verdict's stamp."""
        names = option.get("voters") or []
        letter = round(width * .1)
        pad = max(8, round(width * .035))
        inner = width - letter - 2 * pad
        stamp_w = round(inner * STAMP_SHARE)
        lower = inner - stamp_w - pad
        text = _drawable(option["text"])
        scale = 1.0
        while True:
            cap = max(14, round(self.fs(76) * scale))
            title_px = self._title_size([text], inner, cap * 1.15 * 3 / .95 + 1, cap, 3)
            lines = self._lines(text, title_px, inner, 3)
            chip_px = max(10, round(self.fs(30) * scale))
            chip_h, chip_gap = round(chip_px * 1.5), max(3, round(chip_px * .35))
            label = "PICKED BY" if names else "NOBODY PICKED IT"
            label_font = _font(round(chip_px * .8))
            first_x = round(_width(label_font, label)) + chip_gap * 2
            chips, row, x = [], 0, first_x
            for name in names:
                chip_w = min(lower, round(_width(_font(chip_px, name), name)) + chip_px)
                if x > first_x and x + chip_w > lower:
                    row, x = row + 1, first_x
                chips.append((name, x, row, chip_w))
                x += chip_w + chip_gap
            picks_rows = row + 1
            title_h = len(lines or [text]) * round(title_px * 1.15)
            gap = round(chip_px * .7)
            verdict_h = round(chip_h * 1.15)
            height = 2 * pad + title_h + gap + picks_rows * chip_h + (picks_rows - 1) * chip_gap + gap + verdict_h
            if (lines and height <= max_h and picks_rows <= 3) or scale <= .4:
                break
            scale -= .05
        lines = lines or [_fit(text, title_px, title_px, inner)[1]]
        picks_top = pad + title_h + gap
        return {"width": width, "height": height, "letter": letter, "pad": pad, "inner": inner, "lines": lines,
                "title_px": title_px, "title_h": title_h, "chip_px": chip_px, "chip_h": chip_h, "label": label,
                "label_font": label_font, "picks_top": picks_top,
                "chips": {name: (letter + pad + x, picks_top + row * (chip_h + chip_gap), chip_w)
                          for name, x, row, chip_w in chips},
                "verdict": (letter + pad, height - pad - verdict_h, letter + pad + lower, height - pad),
                "stamp": (width - pad - stamp_w, picks_top, width - pad, height - pad)}

    def _spot_rect(self, option, side):
        x0, y0, x1, y1 = side
        layout = self._spot_layout(option, x1 - x0, round((y1 - y0) * .92))
        top = y0 + (y1 - y0 - layout["height"]) // 2
        return layout, (x0, top, x1, top + layout["height"])

    def _draw_spotlight(self, canvas, view, side, rows_box, spot, moment, slots, flying):
        """The title having its turn: zooming up over its row, its pickers flying up to it, the verdict, then
        shrinking back into its row."""
        option, row = spot
        layout, rect = self._spot_rect(option, side)
        rise, settle = moment["rise"], moment["settle"]
        dim = SPOT_DIM * min(1.0, rise * 2) * (1 - settle)
        if dim > 0:
            x0, y0, x1, y1 = (round(value) for value in rows_box)
            canvas.alpha_composite(Image.new("RGBA", (x1 - x0, y1 - y0), (0, 0, 0, round(dim))), (x0, y0))
        landed = {name for name, progress in flying if progress >= 1}
        panel = self._render_spot(view, option, layout, landed, moment["verdict"])
        if rise < 1 or settle > 0:
            # Up: from a little smaller, in the middle. Down: smaller again, on its way to its row, fading out
            # over the row that now shows who wrote it.
            scale = SPOT_FROM + (1 - SPOT_FROM) * rise if settle <= 0 else 1 - .45 * settle
            alpha = min(1.0, rise * 2.5) if settle <= 0 else 1 - settle
            cx, cy = (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2
            if settle > 0:
                cx += ((row[0] + row[2]) / 2 - cx) * settle
                cy += ((row[1] + row[3]) / 2 - cy) * settle
            size = (max(1, round(panel.width * scale)), max(1, round(panel.height * scale)))
            panel = panel.resize(size, Image.Resampling.BILINEAR)
            if alpha < 1:
                panel.putalpha(panel.getchannel("A").point(lambda a: round(a * alpha)))
            left, top = round(cx - size[0] / 2), round(cy - size[1] / 2)
            canvas.alpha_composite(panel, (max(0, left), max(0, top)))
            return
        canvas.alpha_composite(panel, rect[:2])
        draw = ImageDraw.Draw(canvas)
        for name, progress in flying:       # on their way up from under the board
            if progress >= 1 or name not in slots or name not in layout["chips"]:
                continue
            x, y, chip_w = layout["chips"][name]
            target = (rect[0] + x, rect[1] + y, rect[0] + x + chip_w, rect[1] + y + layout["chip_h"])
            self._token_chip(draw, tuple(a + (b - a) * progress for a, b in zip(slots[name], target)), name, name)

    def _render_spot(self, view, option, layout, landed, verdict):
        """The spotlight panel as its own image: the letter, the title, the pickers who've landed, and once the
        verdict lands, its line and stamp."""
        width, height = layout["width"], layout["height"]
        image = Image.new("RGBA", (width + 1, height + 1))
        draw = ImageDraw.Draw(image)
        fill, ink = _panel_colors()
        draw.rectangle((0, 0, width, height), fill=(*fill[:3], SPOT_FILL))
        real = verdict > 0 and option.get("real")
        letter, pad = layout["letter"], layout["pad"]
        draw.rectangle((0, 0, letter, height), fill=GOLD if real else LETTER_FILL)
        draw.text((letter / 2, height / 2), option["id"], font=_font(min(letter * .62, height * .3)),
                  fill=(0, 0, 0, 255) if real else WHITE, anchor="mm")
        if real:
            edge = max(3, round(self.border * 1.5))
            draw.rectangle((0, 0, width, height), outline=(*GOLD[:3], round(255 * min(1.0, verdict * 2))), width=edge)
        px, line_h = layout["title_px"], round(layout["title_px"] * 1.15)
        for index, line in enumerate(layout["lines"]):
            draw.text((letter + pad, pad + index * line_h + line_h / 2), line, font=_font(px, line), fill=ink,
                      anchor="lm")
        chip_h = layout["chip_h"]
        draw.text((letter + pad, layout["picks_top"] + chip_h / 2), layout["label"], font=layout["label_font"],
                  fill=(*ink[:3], 210), anchor="lm")
        for name, (x, y, chip_w) in layout["chips"].items():
            if name in landed:
                self._token_chip(draw, (x, y, x + chip_w, y + chip_h), name, name)
        if verdict > 0:
            self._draw_verdict(image, view, option, layout, verdict, ink)
        return image

    def _draw_verdict(self, image, view, option, layout, verdict, ink):
        """Whose it was: the writers with what they scored, another anime's title, or the real title with what
        finding it scored; and the stamp."""
        appear = _smooth(verdict * 1.6)
        scoring = view["scoring"]
        voters = option.get("voters") or []
        line = Image.new("RGBA", image.size)
        draw = ImageDraw.Draw(line)
        box = layout["verdict"]
        if option.get("real"):
            used = self._tag(draw, "THE REAL TITLE", box, GOLD)
            if voters and scoring["found"]:
                draw.text((box[0] + used + layout["pad"] / 2, (box[1] + box[3]) / 2),
                          f"+{points_text(scoring['found'])} EACH", font=_font(round(layout["chip_px"] * .9)),
                          fill=ink, anchor="lm")
            stamp, color = "REAL", GOLD
        elif option.get("house"):
            self._tag(draw, "ANOTHER ANIME'S TITLE", box, (255, 255, 255, 235))
            stamp, color = "OTHER\nANIME", WHITE
        else:
            points = scoring["fooled"] * len(voters)
            writers = [(name, f"{name} +{points}" if points else name) for name in option["authors"]]
            self._chip_group(draw, self._chip_layout("MADE UP BY", writers, box), box, "left",
                             label_ink=(*ink[:3], 210))
            stamp, color = "FAKE", STAMP_RED
        line.putalpha(line.getchannel("A").point(lambda a: round(a * appear)))
        image.alpha_composite(line)
        self._stamp(image, stamp, color, layout, verdict)

    def _stamp_size(self, lines, width, height):
        """The largest stamp text size whose tilted stamp fits width x height."""
        size = max(14, round(height / (len(lines) * 1.12 + .5)))
        while size > 14:
            w = max(_width(_font(size), line) for line in lines) + size * 1.1
            h = len(lines) * size * 1.12 + size * .45
            if w * .99 + h * .16 <= width and w * .16 + h * .99 <= height:
                break
            size -= 2
        return size

    def _stamp(self, image, text, color, layout, verdict):
        """Press the stamp straight down around the centre of its reserved corner."""
        lines = text.split("\n")
        x0, y0, x1, y1 = layout["stamp"]
        size = self._stamp_size(lines, x1 - x0, y1 - y0)
        font = _font(size)
        edge = max(3, round(size * .09))
        w = round(max(_width(font, line) for line in lines) + size * 1.1)
        h = round(len(lines) * size * 1.12 + size * .45)
        stamp = Image.new("RGBA", (w + 2 * edge, h + 2 * edge))
        draw = ImageDraw.Draw(stamp)
        draw.rectangle((edge, edge, w + edge, h + edge), outline=STAMP_EDGE, width=edge * 2)
        draw.rectangle((edge, edge, w + edge, h + edge), outline=color, width=edge)
        draw.multiline_text(((w + 2 * edge) / 2, (h + 2 * edge) / 2), text, font=font, fill=color, anchor="mm",
                            align="center", spacing=round(size * .12), stroke_width=max(2, edge // 2),
                            stroke_fill=STAMP_EDGE)
        stamp = stamp.rotate(9, resample=Image.Resampling.BICUBIC, expand=True)
        fit = min(1.0, (x1 - x0) / stamp.width, (y1 - y0) / stamp.height)
        scale = fit * (1 + .2 * (1 - _smooth(verdict)))
        if scale != 1:
            stamp = stamp.resize((max(1, round(stamp.width * scale)), max(1, round(stamp.height * scale))),
                                 Image.Resampling.BILINEAR)
        alpha = min(1.0, verdict * 2.5)
        if alpha < 1:
            stamp.putalpha(stamp.getchannel("A").point(lambda a: round(a * alpha)))
        image.alpha_composite(stamp, (round((x0 + x1 - stamp.width) / 2), round((y0 + y1 - stamp.height) / 2)))
