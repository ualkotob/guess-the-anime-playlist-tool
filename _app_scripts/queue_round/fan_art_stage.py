"""Fan Art board on the mpv window: the drawing on the left, as it's drawn, and the guesses on the right.

While the artist chooses, the canvas waits blank. While they draw, each stroke draws itself in as it arrives
(taking about as long as it took the artist, quicker when several are waiting), beside the artist and the feed of
guesses: a wrong one shows its title, a right one only a check mark and the place. The header shows the title's
letters as blanks once the hints start. At the answer, the anime's cover and title sit beside the finished drawing
with what everyone scored. The bottom of the screen is kept for the guessers' tokens (filled in once they have it),
and then for the anime's info popup.

The drawing is painted at twice the size it shows and scaled down, so its edges are smooth.
"""

import math

from PIL import Image, ImageColor, ImageDraw

from _app_scripts.queue_round.fan_art_game import BUCKET_SIZE, CANVAS, FILL_SIZE, PALETTE, SIZES, bucket_rectangles, ordinal, stroke_points
from _app_scripts.queue_round.party_sounds import GOT_IT_STEPS
from _app_scripts.queue_round.party_stage import (
    CARD_ASPECT, RECAP_DONE, PartyStage, _fit, _font, _width,
)


HEADER = "Fan Art"
INFO = "Fan Art Info"
TURN = "Fan Art Turn"
STRIP_SHARE = 0.17          # of the screen's height kept under the board: the guessers, then the info popup
CANVAS_SHARE = 0.56         # the drawing's most of the board's width
SUPERSAMPLE = 2
STROKE_MOST = 1.5           # seconds the board takes to draw one stroke in, at most
CATCH_UP = 4                # with strokes waiting, each draws in up to this many times quicker
FRAMES = 15                 # frames a second while strokes draw in
PAPER = (255, 255, 255)
WRONG = (235, 80, 80, 255)
GOLD = (255, 196, 40, 255)
COLORS = [ImageColor.getrgb(color) for color in PALETTE]


def points_text(points):
    return f"{points} PT" if points == 1 else f"{points} PTS"


def rules_lines(view):
    lines = [
        "Each round, one player is the **artist**: they choose one of three anime, from well known to obscure, "
        "and draw it.",
        "Everyone else **guesses the anime**, searching for it by name. Any season or spin-off "
        "of the right show counts.",
        "The drawing shows here as it's drawn. **No writing** the title!",
    ]
    if view.get("hints"):
        lines.append("At half time the title shows as **blanks**, and a couple of its letters fill in near the end.")
    lines.append("The artist changes every round, round the table.")
    return tuple(lines)


def scoring_lines(view):
    scoring = view["scoring"]
    return (f"**First right guess:** +{points_text(scoring['first'])}. **Second:** "
            f"+{points_text(scoring['second'])}. **Later:** +{points_text(scoring['later'])}.",
            "**Artist:** Points depend on the share of this round's guessers who get it. Late arrivals count only if they guess.",
            scoring["share_tiers"] + " points.")


HARD_SPACE = "\\h"       # libass's space that never breaks a line, nor merges with the spaces beside it


def spaced(hint):
    """The hint's blanks spread out so each letter reads on its own, words three spaces apart: "Re:Zero 2" ->
    "_ _ : _ _ _ _   _". The header wraps at plain spaces and squeezes each run of them to one, so the letters are
    joined by hard spaces and each gap between words is a plain space between two hard ones: a long title wraps only
    between words, and a gap still reads as one."""
    return f"{HARD_SPACE} {HARD_SPACE}".join(HARD_SPACE.join(word) for word in hint.split(" "))


def header_text(view):
    phase = view["phase"]
    if phase == "pick":
        return "CHOOSING AN ANIME"
    if phase == "draw":
        return spaced(view["hint"]) if view.get("hint") else "GUESS THE ANIME"
    if phase == "result":
        return "THE ANSWER"
    if phase == "recap":
        return "ROUND SCORES"
    return "FINAL STANDINGS" if phase == "finished" else "FAN ART"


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
        return f"{view['artist'] or 'THE ARTIST'} IS CHOOSING WHAT TO DRAW".upper()
    if phase == "draw":
        return f"GUESS THE ANIME · {view['right']}/{view['guessing']} GOT IT"
    return None     # the info popup has this space at the answer


class Sketch:
    """The drawing so far, painted at twice the size it shows; new strokes draw themselves in, one at a time."""

    def __init__(self):
        self.key = None             # (game, turn): a new turn starts a blank page
        self.layer = None
        self.shown = []             # the strokes painted on the layer, as the game holds them
        self.started = None         # when the stroke drawing in now began
        self.small = None           # the layer scaled down, while nothing's drawing in

    def _kept(self, strokes):
        """How many of the strokes painted are still the game's (an undo or clear takes some away)."""
        kept = 0
        for mine, theirs in zip(self.shown, strokes):
            if mine is not theirs:
                break
            kept += 1
        return kept

    def busy(self, key, strokes):
        """Strokes are waiting to draw in, or the page needs painting again."""
        return key != self.key or len(strokes) != len(self.shown) or self._kept(strokes) != len(self.shown)

    @staticmethod
    def _paint(layer, stroke, share=1.0):
        scale = layer.width / CANVAS
        if stroke[1] == BUCKET_SIZE:
            # Paint the artist's exact region rather than re-flood-filling a differently sized raster.
            draw = ImageDraw.Draw(layer)
            for x, y, w, h in bucket_rectangles(stroke):
                left, top = math.floor(x * scale + .5), math.floor(y * scale + .5)
                right, bottom = math.floor((x + w) * scale + .5), math.floor((y + h) * scale + .5)
                if left < right and top < bottom:
                    draw.rectangle((left, top, right - 1, bottom - 1), fill=COLORS[stroke[0]])
            return
        points = stroke_points(stroke)
        points = points[:max(1, math.ceil(len(points) * share))]
        filled = stroke[1] == FILL_SIZE
        width = max(1, round(SIZES[0 if filled else stroke[1]] * scale))
        color = COLORS[stroke[0]]
        draw = ImageDraw.Draw(layer)
        xy = [(x * scale, y * scale) for x, y in points]
        if filled and share >= 1:
            draw.polygon(xy, fill=color)
            return
        radius = width / 2
        if len(xy) > 1:
            draw.line(xy, fill=color, width=width, joint="curve")
        for x, y in {xy[0], xy[-1]}:        # round ends
            draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=color)

    def frame(self, key, strokes, side, now, instant=False):
        """The drawing at side x side, the strokes caught up as far as they've drawn in by now."""
        size = side * SUPERSAMPLE
        kept = self._kept(strokes)
        if key != self.key or self.layer is None or self.layer.width != size or kept < len(self.shown):
            redraw = self.shown[:kept] if key == self.key else []
            self.key = key
            self.layer = Image.new("RGB", (size, size), PAPER)
            for stroke in redraw:       # strokes that had already drawn in come back at once
                self._paint(self.layer, stroke)
            self.shown = list(redraw)
            self.small = None
        waiting = strokes[len(self.shown):]
        if not waiting:
            self.started = None
        for index, stroke in enumerate(waiting):
            seconds = 0 if instant else min(stroke[2] / 10, STROKE_MOST) / min(len(waiting) - index, CATCH_UP)
            if self.started is None:
                self.started = now
            share = (now - self.started) / seconds if seconds > 0 else 1.0
            if share < 1:
                page = self.layer.copy()
                self._paint(page, stroke, share)
                return page.reduce(SUPERSAMPLE)
            self._paint(self.layer, stroke)
            self.shown.append(stroke)
            self.small = None
            self.started = self.started + seconds if index + 1 < len(waiting) else None
        if self.small is None:
            self.small = self.layer.reduce(SUPERSAMPLE)
        return self.small


class Stage(PartyStage):
    HEADER, INFO, TURN = HEADER, INFO, TURN
    SOUNDS = (*(f"got_it_{place}" for place in range(1, GOT_IT_STEPS + 1)), "hint", "tada", "nobody")

    def __init__(self, player):
        super().__init__(player)
        self.sketch = Sketch()
        self.now = 0.0
        self.heard = None       # (turn, right guesses, hint, cue): what this turn's sounds have covered so far

    def render(self, view, now, revision):
        self.now = now          # strokes draw in by the board's clock
        super().render(view, now, revision)

    def header_text(self, view):
        return header_text(view)

    def info_text(self, view):
        return info_text(view, self.join_url)

    def _cover_cards(self, view):
        return [view["card"]] if view.get("card") and view["phase"] == "result" else []

    def _reserved_bottom(self, view, h):
        # Kept the whole turn, so the board never moves under the strip or the info popup.
        return round(h * STRIP_SHARE) if view["phase"] in ("pick", "draw", "result") else 0

    @staticmethod
    def _sketch_key(view):
        return view["game"], view["turn"]

    def _animation(self, view, since):
        recap = since if view["phase"] == "recap" else RECAP_DONE
        drawing = -1
        strokes = view.get("strokes")
        if view["phase"] in ("draw", "result") and strokes is not None:
            busy = self.sketch.busy(self._sketch_key(view), strokes)
            drawing = (view.get("ink"), int(self.now * FRAMES) if busy else -1)
        return drawing, int(recap * 15) if recap < RECAP_DONE else -1

    def _draw(self, canvas, view, area, since):
        phase = view["phase"]
        if phase == "lobby":
            self.RULES, self.SCORING = rules_lines(view), scoring_lines(view)
            self._draw_lobby(canvas, view, area)
        elif phase in ("recap", "finished"):
            self._draw_table(canvas, view, area, since if phase == "recap" else RECAP_DONE)
        elif phase in ("pick", "draw", "result"):
            self.frame_sound = self._latest_sound(view)
            paper, side = self._layout(area)
            self._draw_paper(canvas, view, paper)
            if phase == "result" and view.get("card"):
                self._draw_answer(canvas, view, side)
            else:
                self._draw_feed(canvas, view, side)
            if phase in ("pick", "draw"):
                self._draw_strip(canvas, view)

    def _latest_sound(self, view):
        """The turn's latest sound: a right guess (a step higher for each one after the first), a hint showing or
        filling in a letter, then the answer. Wrong guesses are quiet. It stays the cue until the next one, so the
        board repainting doesn't play it again."""
        turn, right, hint = view["turn"], view.get("right") or 0, view.get("hint")
        if self.heard is None or self.heard[0] != turn:
            self.heard = (turn, 0, None, None)
        _turn, heard_right, heard_hint, cue = self.heard
        if view["phase"] == "result":
            cue = ("tada" if right else "nobody", 0)
        elif right > heard_right:
            cue = (f"got_it_{min(right, GOT_IT_STEPS)}", right)
        elif hint and hint != heard_hint:
            cue = ("hint", hint)
        self.heard = (turn, right, hint, cue)
        return cue

    # ── layout ────────────────────────────────────────────────────────────
    @staticmethod
    def _layout(area):
        """The drawing on the left, as large as the board allows; the rest of the width beside it."""
        x0, y0, x1, y1 = area
        width, height = x1 - x0, y1 - y0
        gap = round(width * .03)
        side = int(min(height, width * CANVAS_SHARE))
        top = y0 + (height - side) // 2
        return (x0, top, side), (x0 + side + gap, top, x1, top + side)

    # ── the drawing ───────────────────────────────────────────────────────
    def _draw_paper(self, canvas, view, paper):
        x, y, side = paper
        draw = ImageDraw.Draw(canvas)
        border = self.border
        draw.rectangle((x - border, y - border, x + side + border - 1, y + side + border - 1), fill=(0, 0, 0, 255))
        strokes = view.get("strokes")
        if view["phase"] == "pick" or strokes is None:
            draw.rectangle((x, y, x + side - 1, y + side - 1), fill=(*PAPER, 255))
            if view["phase"] == "pick":
                font, text = _fit(f"{view['artist'] or 'The artist'} is choosing…", self.fs(34), 10, side * .85)
                draw.text((x + side / 2, y + side / 2), text, font=font, fill=(0, 0, 0, 110), anchor="mm")
            return
        page = self.sketch.frame(self._sketch_key(view), strokes, side, self.now, instant=view["phase"] != "draw")
        canvas.paste(page, (x, y))

    # ── the guesses ───────────────────────────────────────────────────────
    def _draw_feed(self, canvas, view, box):
        """The artist on top, then the guesses as they come in, the latest at the bottom."""
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = box
        width = x1 - x0
        ink = self._panel(draw, box)
        px = max(12, min(self.fs(30), round(width * .065)))
        pad = round(px * .7)
        font, small = _font(px), _font(max(10, round(px * .72)))
        faint = (*ink[:3], 160)
        mid = y0 + pad + px * .7
        draw.text((x0 + pad, mid), "ARTIST", font=small, fill=faint, anchor="lm")
        label_w = round(_width(small, "ARTIST")) + pad // 2
        if view.get("artist"):
            self._name_chip(draw, x0 + pad + label_w, mid, view["artist"], font, width=width - 2 * pad - label_w)
        top = round(y0 + pad + px * 1.6)
        draw.line((x0 + pad, top, x1 - pad, top), fill=(*ink[:3], 70), width=max(1, self.border // 2))
        top += round(pad * .6)
        row_h = round(px * 1.55)
        rows = max(0, (y1 - pad - top) // row_h)
        feed = view.get("feed") or []
        if not feed:
            text = "Guesses show up here" if view["phase"] == "draw" else "Get ready to guess"
            draw.text((x0 + pad, top + row_h / 2), _fit(text, px, 10, width - 2 * pad)[1], font=font,
                      fill=(*ink[:3], 120), anchor="lm")
            return
        for index, entry in enumerate(feed[-rows:] if rows else []):
            mid = top + index * row_h + row_h / 2
            chip_w = self._name_chip(draw, x0 + pad, mid, entry["name"], font, width=round(width * .42))
            left = x0 + pad + chip_w + round(px * .45)
            mark = round(px * 1.0)
            if entry["place"]:
                self._tick(draw, left, round(mid - mark / 2), mark)
                text = f"GOT IT · {ordinal(entry['place']).upper()}"
                draw.text((left + mark + round(px * .4), mid), _fit(text, px * .8, 9, x1 - pad - left - mark)[1],
                          font=_font(round(px * .8)), fill=ink, anchor="lm")    # the tick is the green
            else:
                self._cross(draw, left, round(mid - mark / 2), mark)
                title_font, title = _fit(entry["title"] or "", px * .85, 9, x1 - pad - left - mark - round(px * .4))
                draw.text((left + mark + round(px * .4), mid), title, font=title_font, fill=faint, anchor="lm")

    def _cross(self, draw, left, top, size):
        """A red box with an X, for a wrong guess (drawn, like the check: the font has neither)."""
        draw.rectangle((left, top, left + size, top + size), fill=WRONG)
        inset, width = size * .28, max(2, round(size * .13))
        draw.line((left + inset, top + inset, left + size - inset, top + size - inset), fill=(0, 0, 0, 255), width=width)
        draw.line((left + inset, top + size - inset, left + size - inset, top + inset), fill=(0, 0, 0, 255), width=width)

    def _draw_strip(self, canvas, view):
        """Each guesser's token, filled in once they've got it."""
        draw = ImageDraw.Draw(canvas)
        ballots = [{"name": player["name"], "voted": player["right"] is not None}
                   for player in view.get("players") or () if not player["artist"]]
        for name, done, rect in self._ballot_layout(ballots):
            if done:
                self._token_chip(draw, rect, name, name)
            else:
                self._draw_waiting_token(draw, rect, name)

    # ── the answer ────────────────────────────────────────────────────────
    def _draw_answer(self, canvas, view, box):
        """The anime's cover and title beside the drawing, and what everyone scored."""
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = box
        height = y1 - y0
        gap = round((x1 - x0) * .05)
        card_w = min(round(height * CARD_ASPECT), round((x1 - x0) * .56))
        card_h = round(card_w / CARD_ASPECT)
        top = y0 + (height - card_h) // 2
        card = view["card"]
        self._frame(draw, x0, top, card_w, card_h, GOLD)
        self._card(canvas, x0, top, card_w, card_h, card=card, caption=card["title"], thick=True, wrap=2)
        self.hitboxes.append(((x0, top, x0 + card_w, top + card_h), card))
        self._draw_points(canvas, view, (x0 + card_w + gap, top, x1, top + card_h))

    def _draw_points(self, canvas, view, box):
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = box
        width = x1 - x0
        if width < 40:
            return
        ink = self._panel(draw, box)
        px = max(10, min(self.fs(28), round(width * .1)))
        pad = round(px * .6)
        font, small = _font(px), _font(max(9, round(px * .72)))
        self._title(draw, x0 + pad, y0 + pad, "POINTS", px, ink, width - 2 * pad)
        top = y0 + pad + round(px * 1.6)
        players = view.get("players") or []
        artist = next((player for player in players if player["artist"]), None)
        rows = [(player, "ARTIST") for player in [artist] if player and player["points"]]
        rows += [(player, ordinal(player["right"]).upper())
                 for player in sorted((p for p in players if p["right"]), key=lambda p: p["right"])]
        if not rows:
            draw.text((x0 + pad, top + px), _fit("Nobody got it", px, 9, width - 2 * pad)[1], font=font,
                      fill=(*ink[:3], 170), anchor="lm")
            return
        row_h = round(px * 1.55)
        room = max(1, (y1 - pad - top) // row_h)
        if len(rows) > room:
            rows = rows[:room - 1] + [(None, f"+{len(rows) - room + 1} MORE")]
        for index, (player, label) in enumerate(rows):
            mid = top + index * row_h + row_h / 2
            if player is None:
                draw.text((x0 + pad, mid), label, font=small, fill=(*ink[:3], 170), anchor="lm")
                continue
            gained = f"+{player['points']}"
            gained_w = round(_width(font, gained))
            label_w = round(_width(small, label)) + pad // 2
            draw.text((x0 + pad, mid), label, font=small, fill=(*ink[:3], 170), anchor="lm")
            self._name_chip(draw, x0 + pad + label_w, mid, player["name"], font,
                            width=max(px * 2, width - 2 * pad - label_w - gained_w - pad // 2))
            draw.text((x1 - pad, mid), gained, font=font, fill=GOLD, anchor="rm")
