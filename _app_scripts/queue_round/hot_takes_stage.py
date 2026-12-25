"""Hot Takes board on the mpv window.

While everyone writes, a panel says what to do, and each writer's token fills in once both their answers are in.
Each matchup shows its anime's cover beside the prompt and the two answers side by side under it, lettered and
without names, each in its prompt's style (a review under its stars, a rejected title in heavy type between two
rules like a title card, a line between big quote marks). At the result, each answer shows who wrote it, who voted
for it and what it scored: the winner grows, framed in gold, the loser shrinks back, dimmed (after a clean sweep,
further, tipping over as if knocked down), and the OR badge slides into the gap between them. The bottom of the screen
is kept for the tokens.
"""

from functools import lru_cache
import math

from PIL import Image, ImageDraw, ImageFont

from _app_scripts.queue_round import party_lobby
from _app_scripts.queue_round.hot_takes_game import STARS
from _app_scripts.queue_round.party_stage import (
    IMAGE_ASPECT, RECAP_DONE, WHITE, PartyStage, _drawable, _fit, _font, _mid_ink, _rich_lines, _draw_rich_line,
    _smooth, _width,
)


HEADER = "Hot Takes"
INFO = "Hot Takes Info"
TURN = "Hot Takes Turn"
STRIP_SHARE = 0.17          # of the screen's height kept under the board for the tokens
APPEAR = 0.5                # a matchup's result coming in
WIN_SCALE = 1.06            # the winner's panel, at the result...
LOSE_SCALE = 0.8            # ...and the loser's
SWEEP_SCALE = 0.72          # a swept loser's (every vote went the other way): it shrinks further...
KNOCK = 7                   # ...and tips over this far (degrees), away from the winner, as if knocked down
RULES_ANSWER = 360          # the lobby's answers are drawn as on a panel this wide (at 1080p)
EDGE = 3                    # clear pixels round a tipping panel, for its edges to blend into
GOLD = (255, 196, 40, 255)
QUOTE_GOLD = (255, 225, 100, 255)   # a line's big quote marks (as on the phones)
OUTLINE = (0, 0, 0, 255)    # round the stars and quote marks: gold on a dark panel, the outline on a light one, so they
OUTLINE_SHARE = 0.07        # stand out whatever the panel colours (this thick, per their size)
LOSER_GOLD = (179, 137, 28, 255)    # a loser's points: duller, so the eye goes to the winner
DIM = (0, 0, 0, 150)
LETTER_FILL = (0, 0, 0, 235)
TAG_COLORS = {              # each kind of prompt's tag
    "review": (110, 190, 255, 255),
    "rejected_title": (255, 150, 90, 255),
    "filler_arc": (140, 215, 110, 255),
    "bad_description": (225, 140, 235, 255),
    "never_said": (255, 225, 100, 255),
}
LINE = 1.18                 # line height, per font size
STAR_INNER = 0.45           # a star's inner points, per its outer ones
QUOTE_SIZE = 1.7            # a line's big quote marks, per its font size
HEAVY_FONT = "C:/Windows/Fonts/ariblk.ttf"      # Arial Black, for a rejected title
SAMPLE = 4                  # stars are drawn this much bigger, then shrunk, for smooth edges


@lru_cache(maxsize=64)
def _heavy(px):
    """Arial Black at px (bold Arial without it)."""
    try:
        return ImageFont.truetype(HEAVY_FONT, max(8, int(px)))
    except OSError:
        return _font(px)


def _wrap(text, font, width):
    """Words in lines no wider than width in this font (a word too long for one stays whole)."""
    rows, line = [], ""
    for word in text.split():
        joined = f"{line} {word}" if line else word
        if line and _width(font, joined) > width:
            rows.append(line)
            joined = word
        line = joined
    return rows + [line] if line else rows or [""]


def _shorten(text, font, width):
    """Text cut short with an ellipsis until it fits width."""
    if _width(font, text) <= width:
        return text
    while text and _width(font, text + "…") > width:
        text = text[:-1]
    return text.rstrip() + "…"


def points_text(points):
    return f"{points} PT" if points == 1 else f"{points} PTS"


def rules_lines(view):
    one = view.get("prompts_each", 1) == 1
    return (
        ("Everyone gets **a prompt** about anime, like \"Write a review of Bleach\", and writes a "
         "funny answer." if one else
         "Everyone gets **two prompts** about anime, like \"Write a review of Bleach\", and writes "
         "a funny answer to each."),
        "Each prompt goes to two players. Their answers go **head to head** here, without names.",
        "Everyone else **votes** for the one they like best.",
        *(("With an odd number of players, one prompt has only one writer: once your answer's in, you can take it "
           "on as a **bonus prompt**. If nobody does, its answer wins by default.",) if one else ()),
        "Join any time: vote straight away, or take an open extra prompt while everyone is writing.",
    )


def write_text(view):
    """What to do while everyone writes (and, while nobody's taken it on, the bonus prompt)."""
    task = "Answer **your prompt**." if view.get("prompts_each", 1) == 1 else "Answer **two prompts** each."
    text = f"{task} Then the answers go **head to head**, without names, and the room votes."
    if view.get("bonus_open"):
        text += " Done already? Take on the **bonus prompt** for another matchup."
    return text


def scoring_lines(view):
    scoring = view["scoring"]
    win, sweep, loser, tie = (scoring[key] for key in ("win", "sweep", "loser", "tie"))
    winning = f"**Winning a matchup:** +{points_text(win)}"
    if sweep != win:
        winning += f", or +{points_text(sweep)} with every vote: a **clean sweep**"
    losing = f"**Losing:** +{points_text(loser)} if anyone voted for you. " if loser else ""
    tied = f"**A tie:** +{points_text(tie)} each"
    if tie // 2 != tie:
        tied += f", or {f'+{points_text(tie // 2)}' if tie // 2 else 'nothing'} if nobody voted"
    return f"{winning}.", f"{losing}A blank answer loses outright.", f"{tied}."


def header_text(view):
    phase = view["phase"]
    if phase == "write":
        return "WRITE YOUR ANSWERS"
    if phase in ("vote", "result") and view.get("matchup"):
        return f"MATCHUP {view['matchup']['number']} OF {view['matchup']['total']}"
    if phase == "recap":
        return "ROUND SCORES"
    return "FINAL STANDINGS" if phase == "finished" else "HOT TAKES"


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
        done = f"{view['done']}/{view['writers']} DONE"
        if view["countdown"] or not view["needed"]:
            return done
        return f"{done} · THE CLOCK STARTS AT {view['done'] + view['needed']}/{view['writers']}"
    if phase == "vote":
        return f"PICK THE BEST ANSWER · {view['voted']}/{view['voters']} IN"
    return None


class Stage(PartyStage):
    HEADER, INFO, TURN = HEADER, INFO, TURN
    SOUNDS = ("win", "sweep", "tie")

    def header_text(self, view):
        return header_text(view)

    def info_text(self, view):
        return info_text(view, self.join_url)

    @staticmethod
    def _cover(view):
        matchup = view.get("matchup")
        if not matchup or view["phase"] not in ("vote", "result"):
            return None
        return {"id": matchup["cover"], "title": matchup["anime"], "cover": matchup["cover"]}

    def _cover_cards(self, view):
        card = self._cover(view)
        samples = view.get("rules_samples") or {}
        sample = {"id": samples["cover"], "title": samples["anime"], "cover": samples["cover"]} if samples else None
        return [card for card in (card, sample) if card]

    def _reserved_bottom(self, view, h):
        # Kept the whole round, so the board never moves under the strip.
        return round(h * STRIP_SHARE) if view["phase"] in ("write", "vote", "result") else 0

    def _scene(self, view):
        matchup = view.get("matchup")
        return view["turn"], view["phase"], matchup["place"] if matchup else None

    def _animation(self, view, since):
        appearing = view["phase"] == "result" and since < APPEAR
        recap = since if view["phase"] == "recap" else RECAP_DONE
        return int(since * 20) if appearing else -1, int(recap * 15) if recap < RECAP_DONE else -1

    def _draw(self, canvas, view, area, since):
        phase = view["phase"]
        if phase == "lobby":
            self.RULES, self.SCORING = rules_lines(view), scoring_lines(view)
            self._draw_lobby(canvas, view, area)
        elif phase in ("recap", "finished"):
            self._draw_table(canvas, view, area, since if phase == "recap" else RECAP_DONE)
        elif phase == "write":
            self._draw_write(canvas, view, area)
            self._draw_ballots(canvas, [{"name": p["name"], "voted": p["done"]} for p in view.get("players") or ()])
        elif phase in ("vote", "result") and view.get("matchup"):
            layout = self._layout(area)
            self._draw_prompt(canvas, view, layout)
            appear = _smooth(since / APPEAR) if phase == "result" else 0.0
            matchup = view["matchup"]
            if phase == "result" and not matchup["forfeit"]:    # a win by default had no vote to cheer
                self.frame_sound = ("tie" if matchup["tie"] else "sweep" if matchup["sweep"] else "win", 0)
            self._draw_answers(canvas, view, layout, appear)
            if phase == "vote":
                self._draw_ballots(canvas, [{"name": p["name"], "voted": p["done"]}
                                            for p in view.get("players") or ()])

    # ── text ──────────────────────────────────────────────────────────────
    @staticmethod
    def _wrapped(text, width, height, cap, most, face=_font):
        """(size, lines) for text in a box: the largest size up to cap at which it fits on up to most lines; at the
        smallest, the last line shortened if it still doesn't."""
        text = _drawable(text)
        smallest = max(10, round(cap * .4))
        for px in range(int(cap), smallest - 1, -1):
            font = face(px)
            rows = _wrap(text, font, width)
            if (len(rows) <= most and len(rows) * round(px * LINE) <= height
                    and all(_width(font, row) <= width for row in rows)):
                return px, rows
        px = smallest
        font = face(px)
        rows = _wrap(text, font, width)
        fits = max(1, min(most, height // round(px * LINE)))
        if len(rows) > fits:
            rows = rows[:fits - 1] + [" ".join(rows[fits - 1:])]
        return px, [_shorten(row, font, width) for row in rows]

    @staticmethod
    def _draw_lines(draw, rows, px, box, fill, align="center", face=_font):
        left, top, right, bottom = box
        line_h = round(px * LINE)
        first = (top + bottom) / 2 - len(rows) * line_h / 2 + line_h / 2
        x, anchor = ((left + right) / 2, "mm") if align == "center" else (left, "lm")
        for index, row in enumerate(rows):
            draw.text((x, first + index * line_h), row, font=face(px), fill=fill, anchor=anchor)

    # ── writing ───────────────────────────────────────────────────────────
    def _draw_write(self, canvas, view, area):
        """What to do (the prompts themselves are on the player page)."""
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = area
        width = round((x1 - x0) * .7)
        left = x0 + (x1 - x0 - width) // 2
        title_px, body_px = self.fs(52), self.fs(36)
        while True:
            pad = round(title_px * .7)
            inner = width - 2 * pad
            lines, fonts, space = _rich_lines(write_text(view), body_px, inner)
            height = 2 * pad + round(title_px * 1.5) + len(lines) * round(body_px * 1.3)
            if height <= y1 - y0 or body_px <= 12:
                break
            title_px, body_px = max(12, title_px - 2), max(10, body_px - 2)
        top = y0 + max(0, (y1 - y0 - height) // 2)
        ink = self._panel(draw, (left, top, left + width, top + height))
        y = top + pad
        self._title(draw, left + pad, y, "ANSWER ON THE PLAYER PAGE", title_px, ink, inner)
        y += round(title_px * 1.5)
        for line in lines:
            _draw_rich_line(draw, left + pad, y, line, fonts, space, ink)
            y += round(body_px * 1.3)

    # ── the lobby ─────────────────────────────────────────────────────────
    def lobby_rules(self, view):
        """How to play in three pictures: a prompt, two answers head to head, and the vote's result."""
        samples = view.get("rules_samples") or {}
        if not samples:
            return None
        scoring = view["scoring"]
        one = view.get("prompts_each", 1) == 1
        rows = [("pts", scoring["win"], "**Winning** a matchup")]
        if scoring["sweep"] != scoring["win"]:
            rows.append(("pts", scoring["sweep"], "**A clean sweep**: winning every vote"))
        if scoring["loser"]:
            rows.append(("pts", scoring["loser"], "**Losing**, with at least one vote"))
        rows.append(("pts", scoring["tie"], "**A tie**, to each writer"))
        return party_lobby.Rules(
            goal="Write the **funniest answers** to anime prompts, and win the **votes**.",
            steps=(("Everyone gets **a prompt** about anime, like this one, and writes a **funny answer**." if one else
                    "Everyone gets **two prompts** about anime, like this one, and writes a **funny answer** to each.",
                    lambda canvas, box: self._rules_prompt(canvas, box, samples)),
                   ("Answers go **head to head** here, without names. Everyone else **votes** for the one they "
                    "like best.", lambda canvas, box: self._rules_answers(canvas, box, samples, None)),
                   ("The answer with **more votes** wins. Take **every vote** for a **clean sweep**."
                    if scoring["sweep"] != scoring["win"] else "The answer with **more votes** wins.",
                    lambda canvas, box: self._rules_answers(canvas, box, samples, scoring))),
            scoring=tuple(rows), ending=party_lobby.game_end(view))

    def _rules_prompt(self, canvas, box, matchup):
        x0, y0, x1, y1 = box
        height = min(y1 - y0, round((x1 - x0) * .6))
        top = y0 + (y1 - y0 - height) // 2
        cover_w = round(height * IMAGE_ASPECT)
        gap = round(height * .06)
        self._draw_prompt(canvas, {"matchup": matchup, "phase": "vote"},
                          {"cover": (x0, top, cover_w, height), "prompt": (x0 + cover_w + gap, top, x1, top + height)},
                          most=4, cap=self.fs(40))     # smaller than a round's: a long prompt reads whole

    def _rules_answers(self, canvas, box, matchup, scoring):
        """The two answers side by side with OR between them, drawn as the screen's would be, scaled down; with
        scoring, the result: the first won two votes to one, the winner framed in gold and the loser shrunk back,
        who voted for each under it."""
        x0, y0, x1, y1 = box
        k = party_lobby.scale(self)
        middle = round((x1 - x0) * .1)
        width = (x1 - x0 - middle) // 2
        size = min(1, width / (RULES_ANSWER * k))       # the answers' text as on a panel this much bigger
        names = party_lobby.SAMPLE_NAMES
        boxes = [(x0, y0, x0 + width, y1), (x1 - width, y0, x1, y1)]
        if scoring is None:
            for answer, panel in zip(matchup["answers"], boxes):
                self._draw_answer(canvas, answer, panel, matchup, False, 0, None, scale=size)
            self._draw_badge(canvas, ((x0 + x1) / 2, (y0 + y1) / 2), middle * .46, False)
            return
        row, gap = round(26 * k), max(2, self.border) * 2
        bottom = y1 - row - gap
        result = {**matchup, "tie": False, "sweep": False, "forfeit": False}
        outcomes = ({"name": names[0], "votes": [names[2], names[3]], "points": scoring["win"], "winner": True},
                    {"name": names[1], "votes": [names[4]], "points": scoring["loser"], "winner": False})
        for side, (answer, outcome, (left, top, right, _bottom)) in enumerate(zip(matchup["answers"], outcomes, boxes)):
            factor = WIN_SCALE if outcome["winner"] else LOSE_SCALE
            panel = self._resized((left, top, right, bottom), factor, side, outcome["winner"])
            panel = (panel[0], max(y0, panel[1]), panel[2], min(bottom, panel[3]))
            self._draw_answer(canvas, {**answer, **outcome}, panel, result, True, 1,
                              (panel[0], panel[3] + gap, panel[2], panel[3] + gap + 2 * row), scale=size * factor)

    # ── a matchup ─────────────────────────────────────────────────────────
    @staticmethod
    def _layout(area):
        """The cover and the prompt along the top; the two answers under them, side by side."""
        x0, y0, x1, y1 = area
        width, height = x1 - x0, y1 - y0
        gap = round(height * .045)
        band = round(height * .34)
        cover_w = round(band * IMAGE_ASPECT)
        middle = round(width * .07)
        answer_w = (width - middle) // 2
        top = y0 + band + gap
        return {"cover": (x0, y0, cover_w, band), "prompt": (x0 + cover_w + gap, y0, x1, y0 + band),
                "answers": [(x0, top, x0 + answer_w, y1), (x1 - answer_w, top, x1, y1)],
                "middle": (x0 + answer_w, top, x1 - answer_w, y1)}

    def _draw_prompt(self, canvas, view, layout, most=3, cap=None):
        draw = ImageDraw.Draw(canvas)
        matchup = view["matchup"]
        x, y, w, h = layout["cover"]
        card = self._cover(view)
        self._card(canvas, x, y, w, h, card=card, thick=True)
        self.hitboxes.append(((x, y, x + w, y + h), card))
        x0, y0, x1, y1 = box = layout["prompt"]
        ink = self._panel(draw, box)
        pad = round((y1 - y0) * .1)
        tag_h = round((y1 - y0) * .24)
        self._tag(draw, matchup["label"].upper(), (x0 + pad, y0 + pad, x1 - pad, y0 + pad + tag_h),
                  TAG_COLORS.get(matchup["type"], WHITE))
        text_box = (x0 + pad, y0 + pad + tag_h, x1 - pad, y1 - pad)
        px, rows = self._wrapped(matchup["text"], text_box[2] - text_box[0], text_box[3] - text_box[1],
                                 cap or self.fs(54), most)
        self._draw_lines(draw, rows, px, text_box, ink, align="left")

    @staticmethod
    def _resized(box, scale, side, winner):
        """An answer's panel at this scale: the winner grows into the middle (its outer edge stays put), and more
        down than up, where there's more room; the loser shrinks where it is."""
        x0, y0, x1, y1 = box
        w, h = (x1 - x0) * scale, (y1 - y0) * scale
        if winner:
            left = x0 if side == 0 else x1 - w
            top = y0 - (h - (y1 - y0)) / 3
        else:
            left, top = (x0 + x1 - w) / 2, (y0 + y1 - h) / 2
        return round(left), round(top), round(left + w), round(top + h)

    def _draw_answers(self, canvas, view, layout, appear):
        """The two answers with the badge between them. At the result, the winner grows and the loser shrinks
        back (a swept one further, tipping over), the badge sliding along into the gap between them; who voted for
        each hangs under it, moving with it."""
        matchup = view["matchup"]
        result = view["phase"] == "result"
        decided = result and not matchup["tie"] and appear > 0
        swept = decided and matchup["sweep"]
        frame = max(2, self.border) + max(3, round(self.border * 1.5))     # the gold frame round the winner
        panels = []
        for side, (answer, box) in enumerate(zip(matchup["answers"], layout["answers"])):
            winner = bool(answer.get("winner"))
            final = (WIN_SCALE if winner else SWEEP_SCALE if swept else LOSE_SCALE) if decided else 1
            panels.append((winner, side, answer, box, 1 + (final - 1) * appear,
                           self._resized(box, final, side, winner)))
        gap = frame + self.border       # under the gold frame round the winner (and as far under the loser)
        bottom = canvas.height - round(canvas.height * .015)     # no info label at the result: room down to here
        for winner, side, answer, box, scale, final in sorted(panels, key=lambda panel: panel[0]):
            now = self._resized(box, scale, side, winner)
            # Who voted for it hangs just under it, in room the size it'll have at the end (so the tokens don't
            # reshuffle on the way).
            top = now[3] + gap
            votes_box = (now[0], top, now[0] + final[2] - final[0], top + bottom - final[3] - gap)
            # A swept loser tips outward: the left one to the left (anticlockwise), the right one to the right.
            tilt = KNOCK * appear * (1 if side == 0 else -1) if swept and not winner else 0
            self._draw_answer(canvas, answer, now, matchup, result, appear, votes_box, scale, tilt)
        x0, y0, x1, y1 = layout["middle"]
        x = (x0 + x1) / 2
        if decided:         # to the middle of the gap the winner and loser end up with
            (left_won, left), (right_won, right) = [(panel[0], panel[5]) for panel in panels]
            left_edge = left[2] + (frame if left_won else 0)
            right_edge = right[0] - (frame if right_won else 0)
            x += ((left_edge + right_edge) / 2 - x) * appear
        self._draw_badge(canvas, (x, (y0 + y1) / 2), (x1 - x0) * .46, result and matchup["tie"] and appear > 0)

    def _draw_badge(self, canvas, mid, radius, tie):
        """OR between the answers (TIE, in gold, at a tied result)."""
        draw = ImageDraw.Draw(canvas)
        font, text = _fit("TIE" if tie else "OR", radius * .8, 10, radius * 1.5)
        draw.ellipse((mid[0] - radius, mid[1] - radius, mid[0] + radius, mid[1] + radius),
                     fill=GOLD if tie else LETTER_FILL, outline=WHITE, width=max(2, self.border))
        draw.text(mid, text, font=font, fill=(0, 0, 0, 255) if tie else WHITE, anchor="mm")

    def _draw_answer(self, canvas, answer, box, matchup, result, appear, votes_box, scale=1, tilt=0):
        """An answer on its panel, under its letter (everything sized by scale, as its panel grows or shrinks);
        at the result, its writer and points fade in, and who voted for it in votes_box. A tilted one is turned
        that far (degrees, anticlockwise)."""
        if tilt:
            self._draw_knocked(canvas, answer, box, matchup, appear, votes_box, scale, tilt)
            return
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = box
        won = result and answer.get("winner") and appear > 0
        ink = self._panel(draw, box)
        strip = round(min((y1 - y0) * .16, self.fs(52) * scale))
        label_ink = (*ink[:3], 190)
        pad = round(strip * .35)
        draw.rectangle((x0, y0, x0 + strip, y0 + strip), fill=GOLD if won else LETTER_FILL)
        draw.text((x0 + strip / 2, y0 + strip / 2), answer["id"], font=_font(strip * .62),
                  fill=(0, 0, 0, 255) if won else WHITE, anchor="mm")
        text_box = (x0 + 2 * pad, y0 + strip + pad, x1 - 2 * pad, y1 - 2 * pad)
        if answer["text"]:
            self._draw_text(canvas, draw, answer, matchup["style"], text_box, strip, ink, scale)
        else:
            empty = "NOBODY TOOK IT ON" if matchup.get("unopposed") else "NO ANSWER"
            font, text = _fit(empty, self.fs(52) * scale, 10, text_box[2] - text_box[0])
            draw.text(((x0 + x1) / 2, (y0 + y1) / 2), text, font=font, fill=(*ink[:3], 110), anchor="mm")
        if not result or appear <= 0:
            return
        layer = Image.new("RGBA", canvas.size)
        top = ImageDraw.Draw(layer)
        if answer.get("winner"):
            self._frame(top, x0, y0, x1 - x0, y1 - y0, GOLD)
        elif not matchup["tie"]:        # the loser dims (all of its panel: a rectangle takes in its far edges)
            layer.alpha_composite(Image.new("RGBA", (x1 - x0 + 1, y1 - y0 + 1), DIM), (x0, y0))
        head = (x0 + strip + pad, y0 + round(strip * .1), x1 - pad, y0 + strip - round(strip * .1))
        points = answer.get("points") or 0
        used = 0
        if points:
            label = f"+{points_text(points)}"
            if answer.get("winner") and matchup["sweep"]:
                label = f"CLEAN SWEEP! {label}"
            used = self._tag(None, label, head, GOLD)
            self._tag(top, label, (head[2] - used, head[1], head[2], head[3]),
                      GOLD if answer.get("winner") or matchup["tie"] else LOSER_GOLD)
        if answer.get("name"):
            by_box = (head[0], head[1], head[2] - used - pad, head[3])
            self._chip_group(top, self._chip_layout("BY", [(answer["name"], answer["name"])], by_box), by_box, "left",
                             label_ink)
        if votes_box:
            self._draw_votes(top, answer, matchup, votes_box)
        if appear < 1:
            layer.putalpha(layer.getchannel("A").point(lambda a: round(a * appear)))
        canvas.alpha_composite(layer)

    def _draw_knocked(self, canvas, answer, box, matchup, appear, votes_box, scale, tilt):
        """A swept loser: its panel and the NO VOTES under it drawn on their own, then tipped over together on
        their outer bottom corner (the left one's bottom left, turning anticlockwise; the right one's bottom right)."""
        layer = Image.new("RGBA", canvas.size)
        self._draw_answer(layer, answer, box, matchup, True, appear, votes_box, scale)
        # A little clear room round them, for their edges to blend into as they turn (smooth, not stepped);
        # premultiplied, so they don't darken.
        bottom = votes_box[1] + self._vote_row(votes_box) if votes_box else box[3]
        x0, y0, x1, y1 = (box[0] - EDGE, box[1] - EDGE, box[2] + EDGE, bottom + EDGE)
        panel = layer.crop((x0, y0, x1, y1)).convert("RGBa")
        w, h = panel.size
        turned = panel.rotate(tilt, Image.BICUBIC, expand=True).convert("RGBA")
        # Where the corner it turns on ends up in the turned image, which is centred where the panel was.
        corner = (EDGE if tilt > 0 else w - EDGE, h - EDGE)
        dx, dy = corner[0] - w / 2, corner[1] - h / 2
        angle = math.radians(tilt)
        cx = turned.width / 2 + dx * math.cos(angle) + dy * math.sin(angle)
        cy = turned.height / 2 - dx * math.sin(angle) + dy * math.cos(angle)
        left, top = round(x0 + corner[0] - cx), round(y0 + corner[1] - cy)
        turned = turned.crop((max(0, -left), max(0, -top), turned.width, turned.height))   # kept on the canvas
        canvas.alpha_composite(turned, (max(0, left), max(0, top)))

    def _draw_text(self, canvas, draw, answer, style, box, strip, ink, scale=1):
        """An answer's text, as big as fits its box and centred in it, in its prompt's style: a review under its
        stars, a rejected title in heavy type between two rules, a line between big quote marks hung off its first
        and last lines. Its lines are broken as they would be at full size, so they stay put as its panel grows or
        shrinks."""
        left, top, right, bottom = box
        text = answer["text"]
        title, quote = style == "title", style == "quote"
        face = _heavy if title else _font
        cap = self.fs(58 if title else 52)
        if quote:       # it comes in quotes: the big marks take their place
            text = text[1:-1].strip() or text
        stars = answer.get("stars")
        star_h = round(strip * .85) if stars else 0
        gap = round(star_h * .4)
        # Room for the marks either side (they may hang into the panel's margin), or the rules above and below, at
        # full size.
        margin = strip / scale * .5
        side = max(0, round(_heavy(round(cap * QUOTE_SIZE)).getlength("“") + cap * .15 - margin)) if quote else 0
        ruled = round(cap * .9) if title else 0
        px, rows = self._wrapped(text, round((right - left) / scale - 2 * side),
                                 round((bottom - top - star_h - gap) / scale - ruled), cap, 6, face)
        px = max(8, round(px * scale))
        line_h = round(px * LINE)
        rule_gap, thick = round(px * .3), max(2, round(self.border * scale))
        lines_h = len(rows) * line_h
        block = star_h + gap + lines_h + (2 * (rule_gap + thick) if title else 0)
        y = round((top + bottom - block) / 2)
        mid = (left + right) / 2
        if stars:
            self._draw_stars(canvas, stars, mid, y, star_h)
            y += star_h + gap
        if title:
            font = face(px)
            half = min((right - left) / 2, max(_width(font, row) for row in rows) / 2 + px * .4)
            color = _mid_ink()
            draw.rectangle((mid - half, y, mid + half, y + thick - 1), fill=color)
            bottom_rule = y + thick + 2 * rule_gap + lines_h
            draw.rectangle((mid - half, bottom_rule, mid + half, bottom_rule + thick - 1), fill=color)
            y += thick + rule_gap
        self._draw_lines(draw, rows, px, (left, y, right, y + lines_h), ink, face=face)
        if quote:
            self._draw_quote_marks(draw, rows, px, mid, y, line_h)

    @staticmethod
    def _draw_quote_marks(draw, rows, px, mid, top, line_h):
        """Big quote marks: the opening one just before its first line, the closing one just after its last, both
        level with the tops of the capitals."""
        font, mark = _font(px), _heavy(round(px * QUOTE_SIZE))
        stroke = max(1, round(px * OUTLINE_SHARE * .6))
        space = px * .12
        for row, glyph, index in ((rows[0], "“", 0), (rows[-1], "”", len(rows) - 1)):
            half = _width(font, row) / 2
            cap_top = top + index * line_h + line_h / 2 - px * .37
            left, glyph_top, right, _ = mark.getbbox(glyph, stroke_width=stroke)
            x = mid - half - space - right if glyph == "“" else mid + half + space - left
            draw.text((x, cap_top - glyph_top), glyph, font=mark, fill=QUOTE_GOLD, stroke_width=stroke,
                      stroke_fill=OUTLINE)

    def _draw_stars(self, canvas, count, center, top, size):
        """A review's rating: STARS stars in a row, size high, outlined, the ones it gave in gold and the rest in
        the middle colour. Drawn (the font has no stars), and big, then shrunk, for smooth edges."""
        outer = size / (1 + math.cos(math.pi / 5))         # from a star's top point to its bottom ones: size
        star_w = 2 * outer * math.sin(2 * math.pi / 5)
        gap = size * .22
        width = math.ceil(STARS * star_w + (STARS - 1) * gap)
        image = Image.new("RGBA", (width * SAMPLE, size * SAMPLE))
        draw = ImageDraw.Draw(image)
        empty = _mid_ink()
        for index in range(STARS):
            x, y = (index * (star_w + gap) + star_w / 2) * SAMPLE, outer * SAMPLE
            points = []
            for point in range(10):     # round from the top point, outer and inner by turns
                radius = outer * SAMPLE * (1 if point % 2 == 0 else STAR_INNER)
                angle = -math.pi / 2 + point * math.pi / 5
                points.append((x + radius * math.cos(angle), y + radius * math.sin(angle)))
            draw.polygon(points, fill=GOLD if index < count else empty, outline=OUTLINE,
                         width=max(1, round(size * SAMPLE * OUTLINE_SHARE)))
        canvas.alpha_composite(image.resize((width, size), Image.LANCZOS), (round(center - width / 2), round(top)))

    def _vote_row(self, box):
        """How tall a row of vote tokens is in this room."""
        return min(self.fs(46), max(10, (box[3] - box[1]) // 2))

    def _draw_votes(self, draw, answer, matchup, box):
        """Who voted for an answer, under it: their tokens on as many rows as the room takes."""
        x0, y0, x1, y1 = box
        votes = [(name, name) for name in answer.get("votes") or ()]
        if matchup["forfeit"]:
            label = "WINS BY DEFAULT" if answer.get("winner") else ""
        else:
            label = "VOTES" if votes else "NO VOTES"
        if not label:
            return
        row_h = self._vote_row(box)
        step = round(row_h * 1.15)
        most = max(1, (y1 - y0 + step - row_h) // step)
        first_box = (x0, y0, x1, y0 + row_h)
        first = self._chip_layout(label, votes, first_box)
        if not votes:
            self._chip_group(draw, first, first_box, "left")
            return
        px = max(8, round(round(row_h * .8) / 1.5))
        font, gap = _font(px), max(2, round(px * .35))
        indent = first["label_w"]
        rows, line, used = [], [], 0
        for chip in votes:      # each row as full as it goes, the last row squeezing what's left
            width = round(_width(font, chip[1])) + px
            if line and used + gap + width > x1 - x0 - indent and len(rows) + 1 < most:
                rows.append(line)
                line, used = [], 0
            line.append(chip)
            used += (gap if line[:-1] else 0) + width
        rows.append(line)
        for index, row in enumerate(rows):
            top = y0 + index * step
            if index == 0:
                row_box = (x0, top, x1, top + row_h)
                self._chip_group(draw, self._chip_layout(label, row, row_box), row_box, "left")
            else:       # under the first row's tokens
                row_box = (x0 + indent - 2 * gap, top, x1, top + row_h)
                self._chip_group(draw, self._chip_layout("", row, row_box), row_box, "left")
