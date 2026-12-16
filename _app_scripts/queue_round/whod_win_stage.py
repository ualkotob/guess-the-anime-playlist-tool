"""Who'd Win? board on the mpv window.

The prompt runs along the top ("WHO'D" in gold, the rest in the panel's ink), the two fighters' character cards stand
either side under it with VS between them, high in the middle, and a tug-of-war bar under them shows the vote.

While the two pick, the TV gives nothing away: the prompt is "Who'd … ?" ("Only Aiko has seen the prompt"), and the
challenger's character is locked in face down while the champion keeps or swaps (seeing it, but not the prompt). Once
both are in, the reveal is a show: the prompt pops up full screen, then shrinks up into its place at the top; the
challenger's character pops up full screen, with who picked it, and shrinks into the left place; VS pops up and
shrinks into its place high in the middle; then the answering character pops up (kept, swapped in, or a counter-pick)
and shrinks into the right place.

While the room votes, the bar slides with every vote, in each fighter's colours; for the last few seconds it hides
("FINAL VOTES…"). At the result, a beat, then the bar slams to the final split: the winner grows, framed in gold, the
loser shrinks back, dimmed (after a clean sweep, further, tipping over as if knocked down), and who voted for each
shows under it. Meanwhile each fighter can make their character act up from their phone: flip round, lunge at the
other (who flinches), shake, spin, flex, or pull a manga mark (an anger vein, a sweat drop, sparkles, a shock, a
menacing rumble). The next matchup's champion slides across to defend on the right.
"""

from collections import OrderedDict
from functools import lru_cache
import math

from PIL import Image, ImageDraw, ImageFont, ImageOps

from _app_scripts.queue_round.hot_takes_stage import (
    EDGE, GOLD, KNOCK, LETTER_FILL, LOSER_GOLD, OUTLINE, QUOTE_GOLD, _heavy, points_text,
)
from _app_scripts.queue_round.party_stage import (
    RECAP_DONE, TILE_EDGE, TILE_FILL, WHITE, PartyStage, _fit, _font, _mid_ink, _panel_colors, _smooth, _width,
)
from _app_scripts.queue_round.whod_win_game import (
    CARD_HOLD, HIDE_SECONDS, PROMPT_HOLD, REVEAL_SECONDS, STEP_IN, STEP_MOVE, VS_HOLD, prompt_rest,
)


HEADER = "Who'd Win"
INFO = "Who'd Win Info"
TURN = "Who'd Win Turn"
STRIP_SHARE = 0.17          # of the screen's height kept under the board (with the bottom label): who's voted, then
                            # who voted for whom
PROMPT_BAND = 0.17          # of the board's height: the prompt along the top
BAR_BAND = 0.065            # ...the vote bar along the bottom
CARD_ASPECT = 0.7           # a character card's width / height
CARD_WIDTH = 0.33           # ...at most this share of the board's width
CAPTION = 0.16              # its name band, per its height
FULL_CARD = 0.7             # a character full screen: this share of the screen's height
KICKER = 1.35               # "WHO'D" on a line of its own (full screen), per the rest's size
LINE = 1.18                 # line height, per font size
DIM = 165                   # the board behind a piece shown full screen
SLIDE = 0.7                 # a champion moving across to defend on the right
EASE = 0.45                 # the bar sliding to a new split
BEAT = 0.9                  # a result: the pause before the votes show...
SLAM = 0.35                 # ...the bar slamming to the final split...
SURGE = 0.5                 # ...the winner growing, the loser shrinking back...
RESULT_DONE = BEAT + SLAM + SURGE + 0.4     # ...and the points settling
WIN_SCALE = 1.05
LOSE_SCALE = 0.86
SWEEP_SCALE = 0.78
SHADE = 0.45                # how dark a beaten card goes
SAMPLE = 3                  # manga marks are drawn this much bigger, then shrunk, for smooth edges
MARK_FONT = "C:/Windows/Fonts/YuGothB.ttc"      # Yu Gothic Bold, for the kana of a menacing rumble
ACT_TIME = {"flip": 0.4, "lunge": 0.55, "shake": 0.55, "spin": 0.7, "flex": 0.75}
MARK_TIME = 1.5             # a manga mark, from popping up to fading
MARKS = ("anger", "sweat", "sparkle", "shock", "menace")
ANGER_RED = (225, 35, 45, 255)
SWEAT_BLUE = (130, 205, 255, 255)
MENACE_PURPLE = (175, 110, 235, 255)
BACK_FILL = (14, 14, 20, 255)       # a face-down card (solid: its own background, whatever the panels' colours)
BACK_LINES = (38, 38, 50, 255)


@lru_cache(maxsize=16)
def _mark_font(px):
    try:
        return ImageFont.truetype(MARK_FONT, max(8, int(px)))
    except OSError:
        return _heavy(px)


def _clamp(t):
    return min(1.0, max(0.0, t))


def _back(t, overshoot=1.7):
    """Ease out past the end and back: a pop."""
    t = _clamp(t) - 1
    return 1 + t * t * ((overshoot + 1) * t + overshoot)


def _step(since, start, hold):
    """Where a piece of a reveal is, since the reveal began: ("before", "in", "hold", "move" or "done", progress)."""
    t = since - start
    if t < 0:
        return "before", 0.0
    for state, length in (("in", STEP_IN), ("hold", hold), ("move", STEP_MOVE)):
        if t < length:
            return state, t / length
        t -= length
    return "done", 1.0


def _pieces():
    """The reveal's pieces, one after the other: {piece: (start, hold)}."""
    pieces, start = {}, 0.0
    for piece, hold in (("prompt", PROMPT_HOLD), ("first", CARD_HOLD), ("vs", VS_HOLD), ("answer", CARD_HOLD)):
        pieces[piece] = (start, hold)
        start += STEP_IN + hold + STEP_MOVE
    return pieces


PIECES = _pieces()
CARD_PIECES = ("first", "answer")       # the left card's, then the right one's


def _landed(view, since, piece):
    """Whether a piece of the board is in place: revealed and not on its way there."""
    phase = view["phase"]
    if phase == "reveal":
        return _step(since, *PIECES[piece])[0] == "done"
    return phase in ("vote", "result")


def _plural(count, noun):
    return f"{count} {noun}{'' if count == 1 else 'S'}"


def rules_lines(view):
    return (
        "Each matchup, a challenger gets a **secret prompt**, like \"Who'd make the best "
        "babysitter?\", and picks an anime character for it.",
        "The **champion** sees that character, but not the prompt, and keeps their own or swaps it (with no "
        "champion, the next player picks a counter).",
        "Then the TV reveals it all. The two **argue it out** loud while everyone else **votes**. The winner stays "
        "on as champion.",
        "Join any time: you vote straight away and get a turn this round.",
    )


def scoring_lines(view):
    scoring = view["scoring"]
    win, sweep, keep, loser, tie = (scoring[key] for key in ("win", "sweep", "keep", "loser", "tie"))
    winning = f"**Winning:** +{points_text(win)}"
    if sweep != win:
        winning += f", or +{points_text(sweep)} with every vote: a **clean sweep**"
    winning += "."
    if keep:
        winning += f" +{points_text(keep)} more with the character you **kept**."
    lines = [winning]
    if loser:
        lines.append(f"**Losing:** +{points_text(loser)} if anyone voted for you.")
    tied = f"**A tie:** +{points_text(tie)} each"
    if tie // 2 != tie:
        tied += f", or {f'+{points_text(tie // 2)}' if tie // 2 else 'nothing'} if nobody voted"
    lines.append(f"{tied}. A champion holds the title.")
    if view.get("reign"):
        lines.append(f"A champion steps down undefeated after **{view['reign']} wins** in a row.")
    return tuple(lines)


def header_text(view):
    phase = view["phase"]
    if phase == "recap":
        return "ROUND SCORES"
    if phase == "finished":
        return "FINAL STANDINGS"
    if phase in ("lobby", "waiting"):
        return "WHO'D WIN?"
    return None         # a matchup: the prompt runs along the top instead


def outcome_text(matchup):
    out = matchup["outcome"]
    champion, streak = out["champion"], out["streak"]
    if out["retired"]:
        return f"{champion} RETIRES UNDEFEATED AFTER {_plural(streak, 'WIN')}"
    if out["defended"]:
        return f"{champion} DEFENDS THE TITLE: {_plural(streak, 'WIN')} IN A ROW"
    if out["winner"] is not None:
        return f"{champion} IS THE NEW CHAMPION"
    if out["held"]:
        return f"A TIE! {matchup['slots'][1]['name']} HOLDS THE TITLE"
    return "A TIE! THE TITLE'S STILL UP FOR GRABS"


def info_text(view, join_url="", since=0.0):
    if view["paused"] and view["phase"] not in ("finished", "lobby"):
        return "PAUSED"
    phase = view["phase"]
    missing = view["min_players"] - view["active_players"]
    need = f"NEED {missing} MORE PLAYER{'S' if missing > 1 else ''}" if missing > 0 else None
    matchup = view.get("matchup")
    if phase == "lobby":
        return f"JOIN: {join_url}" if join_url else need or "JOIN ON THE PLAYER PAGE"
    if phase == "waiting":
        return need or (view["status"].rstrip(".").upper() if view.get("status") else "NEXT MATCHUP SOON")
    if phase == "pick" and view.get("picker"):
        if matchup and matchup["slots"][1]["champion"]:
            return f"NEW CHALLENGER: {view['picker']} · PICKING A CHARACTER"
        return f"{view['picker']} IS PICKING A CHARACTER"
    if phase == "counter" and view.get("picker"):
        if matchup and matchup["slots"][1]["champion"]:
            return f"{view['picker']} HAS SEEN THE CHALLENGER · KEEP OR SWAP?"
        return f"{view['picker']} HAS SEEN THE PICK · PICKING A COUNTER"
    if phase == "vote":
        if view["remaining"] is not None and view["remaining"] <= HIDE_SECONDS:
            return "FINAL VOTES…"
        return f"ARGUE IT OUT, THEN VOTE · {view['voted']}/{view['voters']} IN"
    if phase == "result" and matchup and matchup.get("outcome"):
        return "THE VOTES ARE IN…" if since < BEAT + SLAM else outcome_text(matchup)
    return None


def _paste(canvas, image, x, y):
    """Lay an image on the canvas at (x, y), the part that's off the canvas cut away."""
    x, y = round(x), round(y)
    left, top = max(0, -x), max(0, -y)
    right, bottom = min(image.width, canvas.width - x), min(image.height, canvas.height - y)
    if right <= left or bottom <= top:
        return
    if (left, top, right, bottom) != (0, 0, image.width, image.height):
        image = image.crop((left, top, right, bottom))
    canvas.alpha_composite(image, (x + left, y + top))


def _faded(image, alpha):
    """An image at this much of its opacity."""
    if alpha >= 1:
        return image
    image = image.copy()
    image.putalpha(image.getchannel("A").point(lambda a: round(a * max(0.0, alpha))))
    return image


def _shaded(image, amount):
    """An image darkened (its see-through parts left as they are)."""
    shade = Image.new("RGBA", image.size, (0, 0, 0, 0))
    shade.putalpha(image.getchannel("A").point(lambda a: round(a * amount)))
    return Image.alpha_composite(image, shade)


def _outlined_text(draw, xy, text, font, fill, anchor="mm"):
    stroke = max(1, round(font.size * .07))
    draw.text(xy, text, font=font, fill=fill, anchor=anchor, stroke_width=stroke, stroke_fill=OUTLINE)


class Stage(PartyStage):
    HEADER, INFO, TURN = HEADER, INFO, TURN
    CLOCKED_PHASES = ("reveal", "result")
    SOUNDS = ("result",)

    def __init__(self, player):
        super().__init__(player)
        self.now = 0.0
        self.card_cache = OrderedDict()     # (character, width, height, mirrored, picture ready) -> its card
        self.full_cache = OrderedDict()     # (prompt, size, colours) -> the prompt full screen
        self.mark_cache = OrderedDict()     # (mark, size) -> the mark
        self.bar_from = self.bar_to = 0.5   # the live bar: sliding from one split to another...
        self.bar_at = 0.0                   # ...since then
        self.bar_scene = None

    def render(self, view, now, revision):
        self.now = now
        super().render(view, now, revision)

    def header_text(self, view):
        return header_text(view)

    def info_text(self, view):
        return info_text(view, self.join_url, self.now - self.scene_start)

    def turn_text(self, view):
        if matchup := view.get("matchup"):
            prefix = "TIEBREAK · " if view.get("tiebreak") else ""
            return f"{prefix}MATCHUP {matchup['number']}"
        if view["phase"] == "recap":
            return f"ROUND {view['round']}"
        return super().turn_text(view)

    def _scene(self, view):
        return view["turn"], view["phase"], view["role_revision"]

    def _reserved_bottom(self, view, h):
        return round(h * STRIP_SHARE) if view.get("matchup") else 0

    def _cover_cards(self, view):
        matchup = view.get("matchup")
        images = [slot["card"]["image"] for slot in matchup["slots"] if slot["card"]] if matchup else []
        images += view.get("hand") or []
        return [{"cover": image} for image in dict.fromkeys(images)]

    # ── the live bar ──────────────────────────────────────────────────────
    def _bar_value(self, now):
        return self.bar_from + (self.bar_to - self.bar_from) * _smooth((now - self.bar_at) / EASE)

    def _follow_tally(self, view, now):
        """Slide the bar towards the split the votes make now (a lead shows, but one vote isn't everything)."""
        scene = (view["game"], view["turn"])
        if scene != self.bar_scene:
            self.bar_scene = scene
            self.bar_from = self.bar_to = 0.5
        left, right = view.get("tally") or (0, 0)
        target = (left + 1) / (left + right + 2)
        if target != self.bar_to:
            self.bar_from, self.bar_to, self.bar_at = self._bar_value(now), target, now

    def _animation(self, view, since):
        phase, now = view["phase"], self.now
        matchup = view.get("matchup")
        if phase == "reveal":
            return phase, int(since * 30) if since < REVEAL_SECONDS else -1
        if phase == "pick" and matchup:
            sliding = matchup["slots"][1].get("from") == 0 and since < SLIDE
            return phase, int(since * 30) if sliding else -1
        if phase == "vote":
            self._follow_tally(view, now)
            hidden = view["remaining"] is not None and view["remaining"] <= HIDE_SECONDS
            moving = now - self.bar_at < EASE
            acting = any(now - act["at"] < ACT_TIME.get(act["kind"], MARK_TIME) for act in view.get("acts") or ())
            return phase, hidden, int(now * 30) if moving or acting else -1
        if phase == "result":
            return phase, int(since * 30) if since < RESULT_DONE else -1
        if phase == "recap":
            return phase, int(since * 15) if since < RECAP_DONE else -1
        return ()

    def _draw(self, canvas, view, area, since):
        phase = view["phase"]
        if phase == "lobby":
            self.RULES, self.SCORING = rules_lines(view), scoring_lines(view)
            self._draw_lobby(canvas, view, area)
        elif phase in ("recap", "finished"):
            self._draw_table(canvas, view, area, since if phase == "recap" else RECAP_DONE)
        elif view.get("matchup"):
            self._draw_matchup(canvas, view, area, since)

    # ── layout ────────────────────────────────────────────────────────────
    def _layout(self, area):
        """The prompt along the top, a card either side under it with VS high between them, the bar under them."""
        x0, y0, x1, y1 = area
        width, height = x1 - x0, y1 - y0
        gap = round(height * .035)
        prompt = (x0, y0, x1, y0 + round(height * PROMPT_BAND))
        bar_h = round(height * BAR_BAND)
        bar = (x0, y1 - bar_h, x1, y1)
        chip_room = round(height * .03)         # the names hang over the cards' top edges
        top, bottom = prompt[3] + gap + chip_room, bar[1] - gap
        card_w = round(min((bottom - top) * CARD_ASPECT, width * CARD_WIDTH))
        card_h = round(card_w / CARD_ASPECT)
        top += (bottom - top - card_h) // 2
        inset = max(4, round(self.border * 3))      # room for the winner's frame
        left = (x0 + inset, top, x0 + inset + card_w, top + card_h)
        right = (x1 - inset - card_w, top, x1 - inset, top + card_h)
        middle = right[0] - left[2]
        radius = round(min(middle * .26, card_h * .17))
        return {"prompt": prompt, "cards": (left, right), "bar": bar,
                "vs": ((x0 + x1) / 2, top + card_h * .3, radius)}

    # ── the prompt ────────────────────────────────────────────────────────
    @staticmethod
    def _prompt_rows(text, width, height, cap, most, own_line):
        """(size, rows) for a prompt in a box, each row [(word, kicker?)]: "WHO'D" first (on a line of its own
        when own_line, and bigger), then the rest, as big as fits on up to `most` lines of it."""
        rest = prompt_rest(text).split()
        smallest = max(10, round(cap * .35))
        for px in range(int(cap), smallest - 1, -1):
            body, kick = _font(px), _heavy(round(px * KICKER) if own_line else px)
            space = _width(body, " ")
            rows, line, used = ([[("WHO'D", True)]], [], 0) if own_line else ([], [("WHO'D", True)],
                                                                                 _width(kick, "WHO'D"))
            for word in rest:
                size = _width(body, word)
                if line and used + space + size > width:
                    rows.append(line)
                    line, used = [], 0
                used += (space if line else 0) + size
                line.append((word, False))
            rows.append(line)
            body_rows = len(rows) - own_line
            total = (round(px * KICKER * LINE) if own_line else 0) + body_rows * round(px * LINE)
            fits = all(Stage._row_width(row, body, kick) <= width for row in rows)
            if body_rows <= most and total <= height and fits:
                return px, rows
        return smallest, rows[:most + own_line]

    @staticmethod
    def _row_width(row, body, kick):
        space = _width(body, " ")
        return sum(_width(kick if heavy else body, word) for word, heavy in row) + space * (len(row) - 1)

    def _draw_prompt_rows(self, draw, rows, px, box, ink, own_line):
        """The rows centred in the box: "WHO'D" in gold, outlined, the rest in the ink."""
        x0, y0, x1, y1 = box
        body, kick = _font(px), _heavy(round(px * KICKER) if own_line else px)
        heights = [round((px * KICKER if own_line and index == 0 else px) * LINE) for index in range(len(rows))]
        y = (y0 + y1 - sum(heights)) / 2
        space = _width(body, " ")
        stroke = max(1, round(kick.size * .05))
        for row, row_h in zip(rows, heights):
            x = (x0 + x1 - self._row_width(row, body, kick)) / 2
            baseline = y + row_h / 2 + px * (KICKER if own_line and row is rows[0] else 1) * .36
            for word, heavy in row:
                font = kick if heavy else body
                if heavy:
                    draw.text((x, baseline), word, font=font, fill=QUOTE_GOLD, anchor="ls", stroke_width=stroke,
                              stroke_fill=OUTLINE)
                else:
                    draw.text((x, baseline), word, font=font, fill=ink, anchor="ls")
                x += _width(font, word) + space
            y += row_h

    @staticmethod
    def _prompt_inner(box):
        """The room for the words in a prompt panel."""
        x0, y0, x1, y1 = box
        pad = round((y1 - y0) * .1)
        return x0 + 2 * pad, y0 + pad, x1 - 2 * pad, y1 - pad

    def _prompt_words(self, text, width, height, cap, most, own_line):
        """A prompt's words alone, laid out for this much room (cached): "WHO'D" in gold, the rest in the ink."""
        key = (text, width, height, cap, most, own_line, _panel_colors())
        image = self.full_cache.get(key)
        if image is None:
            px, rows = self._prompt_rows(text, width, height, cap, most, own_line)
            image = Image.new("RGBA", (max(1, width), max(1, height)))
            self._draw_prompt_rows(ImageDraw.Draw(image), rows, px, (0, 0, width, height), _panel_colors()[1],
                                   own_line)
            self.full_cache[key] = image
            while len(self.full_cache) > 8:
                self.full_cache.popitem(last=False)
        return image

    def _final_words(self, text, box):
        x0, y0, x1, y1 = self._prompt_inner(box)
        return self._prompt_words(text, x1 - x0, y1 - y0, self.fs(52), 2, False)

    def _draw_prompt_panel(self, canvas, box, matchup, view):
        """The prompt in its place along the top; a secret one says whose it is."""
        draw = ImageDraw.Draw(canvas)
        self._panel(draw, box)
        inner = self._prompt_inner(box)
        if matchup.get("prompt"):
            canvas.alpha_composite(self._final_words(matchup["prompt"], box), (inner[0], inner[1]))
            return
        split = inner[1] + round((inner[3] - inner[1]) * .64)
        canvas.alpha_composite(self._prompt_words("Who'd … ?", inner[2] - inner[0], split - inner[1], self.fs(52), 1,
                                                  False), (inner[0], inner[1]))
        challenger = matchup["slots"][0]["name"]
        note = f"Only {challenger} has seen the prompt" if challenger else "A secret prompt"
        font, note = _fit(note, self.fs(26), 10, inner[2] - inner[0])
        draw.text(((box[0] + box[2]) / 2, (split + inner[3]) / 2), note, font=font, fill=_mid_ink(), anchor="mm")

    def _full_prompt(self, text, w, h):
        """The prompt full screen: (its panel's size, its words), "WHO'D" big on a line of its own."""
        width, pad = round(w * .84), round(h * .055)
        px, rows = self._prompt_rows(text, width - 2 * pad, round(h * .55), self.fs(104), 3, True)
        height = round(px * KICKER * LINE) + (len(rows) - 1) * round(px * LINE)
        words = self._prompt_words(text, width - 2 * pad, height, self.fs(104), 3, True)
        return (width, height + 2 * pad), words

    # ── cards ─────────────────────────────────────────────────────────────
    def _card_image(self, card, w, h, mirrored=False):
        """A character's card: their picture whole on white, their name and series on a band under it."""
        art = self._art({"cover": card["image"]})
        key = (card["id"], w, h, mirrored, art is not None)
        image = self.card_cache.get(key)
        if image is not None:
            self.card_cache.move_to_end(key)
            return image
        image = Image.new("RGBA", (w, h))
        draw = ImageDraw.Draw(image)
        border = max(2, round(w * .014))
        caption = round(h * CAPTION)
        draw.rectangle((0, 0, w - 1, h - 1), fill=OUTLINE)
        inner = (border, border, w - border, h - border - caption)
        draw.rectangle((inner[0], inner[1], inner[2] - 1, inner[3] - 1), fill=WHITE)
        pad = round(w * .03)
        room = (inner[2] - inner[0] - 2 * pad, inner[3] - inner[1] - 2 * pad)
        if art is not None and min(room) > 4:
            tile = ImageOps.contain(art.image, room, Image.Resampling.LANCZOS)
            if mirrored:
                tile = ImageOps.mirror(tile)
            image.alpha_composite(tile, ((w - tile.width) // 2, inner[1] + pad + (room[1] - tile.height) // 2))
        else:
            font, text = _fit(card["name"], w * .08, 10, room[0])
            draw.text((w / 2, (inner[1] + inner[3]) / 2), text, font=font, fill=(150, 150, 150, 255), anchor="mm")
        # The name over its series, each on two lines rather than in a tiny font: the band grows up over the art.
        width = w - 2 * border - 2 * pad
        name_px, names = self._caption_rows(card["name"], caption * .42, width)
        series_px, series = self._caption_rows(card["series"], caption * .25, width)
        rows = [(row, name_px, round(name_px * 1.12), WHITE) for row in names]
        rows += [(row, series_px, round(series_px * 1.15), (255, 255, 255, 175)) for row in series]
        text_h = sum(row_h for _row, _px, row_h, _ink in rows)
        band = min(max(caption, text_h + round(caption * .24)), caption + round((inner[3] - inner[1]) * .35))
        top = h - border - band
        draw.rectangle((border, top, w - border - 1, h - border - 1), fill=OUTLINE)
        y = top + (band - text_h) / 2
        for row, px, row_h, ink in rows:
            draw.text((w / 2, y + row_h / 2), row, font=_font(px, row), fill=ink, anchor="mm")
            y += row_h
        self.card_cache[key] = image
        while len(self.card_cache) > 24:
            self.card_cache.popitem(last=False)
        return image

    def _draw_placeholder(self, canvas, rect, caption):
        """A place still to be filled: a big question mark."""
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = rect
        w, h = x1 - x0, y1 - y0
        band = round(h * CAPTION)
        draw.rectangle((x0, y0, x1 - 1, y1 - 1), fill=TILE_FILL, outline=TILE_EDGE, width=max(2, round(w * .014)))
        draw.text(((x0 + x1) / 2, y0 + (h - band) / 2), "?", font=_font(h * .34), fill=(255, 255, 255, 200), anchor="mm")
        font, text = _fit(caption, band * .36, 9, w * .9)
        draw.text(((x0 + x1) / 2, y1 - band / 2), text, font=font, fill=(255, 255, 255, 170), anchor="mm")

    def _draw_card(self, canvas, card, rect, *, mirrored=False, scale=1.0, squash=1.0, angle=0.0, dx=0.0, dy=0.0,
                   shade=0.0, alpha=1.0, pivot=None):
        """A character card in its place, moved about: grown or shrunk from its middle (or a pivot), squashed
        across, turned (degrees, anticlockwise), nudged, darkened or faded."""
        x0, y0, x1, y1 = rect
        w, h = x1 - x0, y1 - y0
        image = self._card_image(card, w, h, mirrored)
        size = (max(1, round(w * scale * squash)), max(1, round(h * scale)))
        if size != image.size:
            image = image.resize(size, Image.Resampling.BILINEAR)
        if shade:
            image = _shaded(image, shade)
        cx, cy = (x0 + x1) / 2 + dx, (y0 + y1) / 2 + dy
        if pivot is not None:       # grown or shrunk towards a point (an edge it keeps to)
            cx, cy = pivot[0] + (cx - pivot[0]) * scale, pivot[1] + (cy - pivot[1]) * scale
        if angle:
            padded = Image.new("RGBA", (image.width + 2 * EDGE, image.height + 2 * EDGE))
            padded.alpha_composite(image, (EDGE, EDGE))
            image = padded.convert("RGBa").rotate(angle, Image.Resampling.BICUBIC, expand=True).convert("RGBA")
        _paste(canvas, _faded(image, alpha), cx - image.width / 2, cy - image.height / 2)

    def _labels(self, canvas, slot, rect, tag=None):
        """Who's fighting with a card (their name chip over its top edge, at the left) and, at the right, a tag:
        the one given ((text, colour), like points at the result), or a champion's."""
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = rect
        w = x1 - x0
        font = _font(max(10, round(w * .085)))
        inset = round(w * .04)
        used = 0
        if tag is None and slot.get("champion"):
            tag = (f"CHAMPION · {_plural(slot['streak'], 'WIN')}" if slot.get("streak") else "CHAMPION", GOLD)
        if tag and tag[0]:
            text, fill = tag
            half = round(font.size * .78)
            box = (x0, y0 - half, x1, y0 + half)
            used = min(self._tag(None, text, box, fill), round(w * .62))
            self._tag(draw, text, (x1 - inset - used, y0 - half, x1 - inset, y0 + half), fill)
        if slot.get("name"):
            self._name_chip(draw, x0 + inset, y0, slot["name"], font, width=max(font.size * 3, w - 3 * inset - used))

    # ── the bar ───────────────────────────────────────────────────────────
    def _draw_bar(self, canvas, box, value, names, *, hidden=False, counts=None, jolt=0.0, alpha=1.0,
                  words="FINAL VOTES…"):
        """The tug of war: the left fighter's colour from the left, the right one's from the right, meeting at the
        split; hidden, a dark bar ("FINAL VOTES…"); at the result, the votes at either end."""
        layer = Image.new("RGBA", canvas.size)
        draw = ImageDraw.Draw(layer)
        x0, y0, x1, y1 = box
        x0, x1 = x0 + jolt, x1 + jolt
        h = y1 - y0
        edge = max(2, round(h * .09))
        if hidden:
            draw.rectangle((x0, y0, x1, y1), fill=LETTER_FILL, outline=OUTLINE, width=edge)
            font = _font(h * .5)
            draw.text(((x0 + x1) / 2, (y0 + y1) / 2), words, font=font, fill=WHITE, anchor="mm")
        else:
            split = x0 + edge + (x1 - x0 - 2 * edge) * _clamp(value)
            fills = [self.colors(name)[0] if name else (200, 200, 200, 255) for name in names]
            draw.rectangle((x0, y0, x1, y1), fill=OUTLINE)
            if split > x0 + edge:
                draw.rectangle((x0 + edge, y0 + edge, split, y1 - edge), fill=fills[0])
            if split < x1 - edge:
                draw.rectangle((split, y0 + edge, x1 - edge, y1 - edge), fill=fills[1])
            knob = max(3, round(h * .16))
            draw.rectangle((split - knob, y0 - round(h * .2), split + knob, y1 + round(h * .2)), fill=WHITE,
                           outline=OUTLINE, width=max(2, edge // 2 + 1))
            if counts is not None:
                font = _font(h * .62)
                _outlined_text(draw, (x0 + edge * 4, (y0 + y1) / 2), str(counts[0]), font, WHITE, "lm")
                _outlined_text(draw, (x1 - edge * 4, (y0 + y1) / 2), str(counts[1]), font, WHITE, "rm")
        canvas.alpha_composite(_faded(layer, alpha))

    def _draw_vs(self, canvas, center, radius, tie=False, alpha=1.0):
        layer = Image.new("RGBA", canvas.size) if alpha < 1 else canvas
        draw = ImageDraw.Draw(layer)
        x, y = center
        font, text = _fit("TIE" if tie else "VS", radius * .8, 10, radius * 1.5)
        draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=GOLD if tie else LETTER_FILL,
                     outline=WHITE, width=max(2, round(radius * .06)))
        draw.text(center, text, font=font, fill=(0, 0, 0, 255) if tie else WHITE, anchor="mm")
        if alpha < 1:
            canvas.alpha_composite(_faded(layer, alpha))

    # ── a matchup ─────────────────────────────────────────────────────────
    def _draw_matchup(self, canvas, view, area, since):
        """The board. Before the reveal: the secret prompt, the challenger's place (picking, then locked in face
        down) and the answering one (the champion, with the question over them, or a counter-pick to come). During
        it, the board dims and fills in a piece at a time. Then the fight: the vote, then the result."""
        layout = self._layout(area)
        phase = view["phase"]
        matchup = view["matchup"]
        slots = matchup["slots"]
        landed = {piece: _landed(view, since, piece) for piece in PIECES}
        if phase in ("pick", "counter") or (phase == "reveal" and _step(since, *PIECES["prompt"])[0] in ("in", "hold")):
            self._draw_prompt_panel(canvas, layout["prompt"], {**matchup, "prompt": None}, view)    # until it flies up
        for index, piece in enumerate(CARD_PIECES):
            if not landed[piece]:
                self._draw_waiting(canvas, view, slots[index], layout["cards"], index, since)
        if phase == "reveal":
            self._dim(canvas, since, PIECES["answer"])
        if landed["prompt"]:        # over the dim: the board fills in as the pieces land
            self._draw_prompt_panel(canvas, layout["prompt"], matchup, view)
        result = phase == "result" and matchup.get("outcome")
        cx, cy, radius = layout["vs"]
        if landed["vs"]:            # under the cards: one lunging passes in front of it
            self._draw_vs(canvas, (cx, cy), radius, tie=bool(result) and result["winner"] is None
                          and since >= BEAT + SLAM)
        poses = self._poses(view, layout["cards"]) if phase == "vote" else ({}, {})
        order = (0, 1)
        if result and result["winner"] is not None:
            order = (1 - result["winner"], result["winner"])        # the winner on top
        for index in order:
            slot, rect = slots[index], layout["cards"][index]
            if not landed[CARD_PIECES[index]] or not slot["card"]:
                continue
            if result:
                rect, tag = self._draw_result_card(canvas, slot, rect, index, result, since)
                self._labels(canvas, slot, rect, tag)
            else:
                pose = poses[index]
                self._draw_card(canvas, slot["card"], rect, mirrored=pose.get("mirrored", slot["flipped"]),
                                scale=pose.get("scale", 1), squash=pose.get("squash", 1),
                                angle=pose.get("angle", 0), dx=pose.get("dx", 0), dy=pose.get("dy", 0))
                self._labels(canvas, slot, rect)
            self._hitbox(slot, rect)
        if phase == "vote":
            for index in (0, 1):
                self._draw_marks(canvas, poses[index].get("marks", ()), layout["cards"][index], index,
                                 poses[index])

        names = [slot["name"] for slot in slots]
        if phase == "vote":
            hidden = view["remaining"] is not None and view["remaining"] <= HIDE_SECONDS
            self._draw_bar(canvas, layout["bar"], self._bar_value(self.now), names, hidden=hidden)
            self._draw_ballots(canvas, [{"name": p["name"], "voted": p["done"]} for p in view.get("players") or ()])
        elif result:
            self._draw_result_bar(canvas, layout["bar"], names, result, since)
            if since >= BEAT + SLAM:
                if since < RESULT_DONE:
                    self.frame_sound = ("result", 0)
                self._draw_voters(canvas, result, alpha=_clamp((since - BEAT - SLAM) / .3))
        if phase == "reveal":
            self._show(canvas, view, layout, since)

    def _draw_waiting(self, canvas, view, slot, cards, index, since):
        """A place before its character's revealed: the challenger picking, then locked in face down; the champion
        waiting (sliding across after winning on the left), thinking it over, then locked in too; or, with nobody
        in the ring, a counter-pick to come."""
        phase = view["phase"]
        rect = cards[index]
        champion = slot["champion"] and slot["card"] and phase in ("pick", "counter")
        if champion:
            if phase == "pick" and slot.get("from") == 0 and since < SLIDE:
                move = _smooth(since / SLIDE)
                rect = tuple(round(a + (b - a) * move) for a, b in zip(*cards))
            self._draw_card(canvas, slot["card"], rect, mirrored=slot["flipped"])
            if phase == "counter":
                self._draw_keep_or_swap(canvas, rect)
            self._hitbox(slot, rect)
        elif slot["picking"]:
            self._draw_placeholder(canvas, rect, "PICKING…")
        elif slot["locked"] or slot["card"]:        # in: face down until its turn in the reveal
            self._draw_card_back(canvas, rect)
        else:
            self._draw_placeholder(canvas, rect, "COUNTER-PICK" if index == 1 else "")
        self._labels(canvas, slot, rect)

    def _hitbox(self, slot, rect):
        """A character card on the board can be clicked to see it bigger."""
        card = slot["card"]
        self.hitboxes.append((rect, {"id": card["id"], "cover": card["image"],
                                     "title": f"{card['name']} ({card['series']})"}))

    def _draw_card_back(self, canvas, rect):
        """A character locked in, face down: a dark card, framed in gold, with a big gold question mark."""
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = rect
        w, h = x1 - x0, y1 - y0
        border = max(2, round(w * .014))
        band = round(h * CAPTION)
        draw.rectangle((x0, y0, x1 - 1, y1 - 1), fill=OUTLINE)
        draw.rectangle((x0 + border, y0 + border, x1 - border - 1, y1 - border - band - 1), fill=BACK_FILL)
        inset = round(w * .07)
        frame = (x0 + inset, y0 + inset, x1 - inset, y1 - band - inset)
        line = max(2, round(w * .012))
        step = max(6, round(w * .07))
        for offset in range(-(frame[3] - frame[1]), frame[2] - frame[0], step):     # fine diagonal hatching
            ax, ay = frame[0] + offset, frame[1]
            bx, by = ax + (frame[3] - frame[1]), frame[3]
            if ax < frame[0]:
                ay, ax = ay + frame[0] - ax, frame[0]
            if bx > frame[2]:
                by, bx = by - (bx - frame[2]), frame[2]
            draw.line((ax, ay, bx, by), fill=BACK_LINES, width=1)
        draw.rectangle(frame, outline=GOLD, width=line)
        font = _heavy(round(h * .3))
        _outlined_text(draw, ((x0 + x1) / 2, (frame[1] + frame[3]) / 2), "?", font, QUOTE_GOLD)
        font, text = _fit("LOCKED IN", band * .36, 9, w * .9)
        draw.text(((x0 + x1) / 2, y1 - border - band / 2), text, font=font, fill=WHITE, anchor="mm")

    def _draw_keep_or_swap(self, canvas, rect):
        """The champion thinking it over: their card darkened, the question across it."""
        x0, y0, x1, y1 = rect
        layer = Image.new("RGBA", canvas.size)
        draw = ImageDraw.Draw(layer)
        draw.rectangle((x0, y0, x1 - 1, y1 - 1), fill=(0, 0, 0, 110))
        band = round((y1 - y0) * .13)
        mid = y0 + (y1 - y0) * .42
        draw.rectangle((x0, mid - band / 2, x1 - 1, mid + band / 2), fill=LETTER_FILL)
        font, text = _fit("KEEP OR SWAP?", band * .55, 9, (x1 - x0) * .9)
        draw.text(((x0 + x1) / 2, mid), text, font=font, fill=WHITE, anchor="mm")
        canvas.alpha_composite(layer)

    # ── the show ──────────────────────────────────────────────────────────
    @staticmethod
    def _dim(canvas, since, last):
        """The board darkens as the reveal begins, and lightens as its last piece moves into place."""
        state, t = _step(since, *last)
        fall = 1 - t if state == "move" else 0.0 if state == "done" else 1.0
        dim = round(DIM * min(_clamp(since / STEP_IN), fall))
        if dim > 0:
            canvas.alpha_composite(Image.new("RGBA", canvas.size, (0, 0, 0, dim)))

    def _show(self, canvas, view, layout, since):
        """The reveal's pieces, one after the other: each pops up full screen over the dimmed board, holds, then
        moves into its place."""
        for piece, step in PIECES.items():
            state, t = _step(since, *step)
            if state in ("before", "done"):
                continue
            if piece == "prompt":
                self._fly_prompt(canvas, view, layout, state, t)
            elif piece == "vs":
                self._fly_vs(canvas, layout, state, t)
            else:
                self._fly_card(canvas, view, layout, 0 if piece == "first" else 1, state, t)

    def _fly_prompt(self, canvas, view, layout, state, t):
        """The prompt full screen, on a solid panel; then the panel shrinks up into its place along the top, the
        full-screen words giving way to the ones that sit there."""
        text = view["matchup"]["prompt"]
        (full_w, full_h), words = self._full_prompt(text, canvas.width, canvas.height)
        cx, cy = canvas.width / 2, canvas.height * .45
        full = (cx - full_w / 2, cy - full_h / 2, cx + full_w / 2, cy + full_h / 2)
        final = layout["prompt"]
        background = _panel_colors()[0]
        if state == "move":
            move = _smooth(t)
            rect = [a + (b - a) * move for a, b in zip(full, final)]
            opacity = 255 + (background[3] - 255) * move
            parts = ((words, 1 - _clamp((t - .1) / .4)), (self._final_words(text, final), _clamp((t - .4) / .4)))
        else:
            grow, alpha = (.7 + .3 * _back(t), _clamp(t * 1.6)) if state == "in" else (1.0, 1.0)
            rect = [cx - full_w * grow / 2, cy - full_h * grow / 2, cx + full_w * grow / 2, cy + full_h * grow / 2]
            opacity = 255 * alpha
            parts = ((words, alpha),)
        layer = Image.new("RGBA", canvas.size)
        ImageDraw.Draw(layer).rectangle([round(value) for value in rect], fill=(*background[:3], round(opacity)))
        inner = self._prompt_inner(rect) if state == "move" else None
        for image, alpha in parts:
            if alpha <= 0:
                continue
            if inner is None:       # full screen: the words in the panel's padding
                room = (rect[2] - rect[0]) * (full_w - 2 * round(canvas.height * .055)) / full_w
            else:
                room = inner[2] - inner[0]
            height_room = (rect[3] - rect[1]) * .8
            scale = min(room / image.width, height_room / image.height)
            sized = image.resize((max(1, round(image.width * scale)), max(1, round(image.height * scale))),
                                 Image.Resampling.BILINEAR) if scale != 1 else image
            _paste(layer, _faded(sized, alpha), (rect[0] + rect[2] - sized.width) / 2,
                   (rect[1] + rect[3] - sized.height) / 2)
        canvas.alpha_composite(layer)

    def _fly_vs(self, canvas, layout, state, t):
        x, y, radius = layout["vs"]
        full = canvas.height * .24
        center = (canvas.width / 2, canvas.height / 2)
        if state == "in":
            self._draw_vs(canvas, center, full * (.3 + .7 * _back(t, 2.4)), alpha=_clamp(t * 2))
        elif state == "hold":
            self._draw_vs(canvas, center, full)
        else:
            move = _smooth(t)
            self._draw_vs(canvas, (center[0] + (x - center[0]) * move, center[1] + (y - center[1]) * move),
                          full + (radius - full) * move)

    def _full_card_rect(self, canvas, layout):
        """A character full screen: under the prompt, with room over it for who's fighting with them."""
        top = layout["prompt"][3] + round(self.fs(40) * 2.2)
        bottom = canvas.height - round(canvas.height * .025)
        height = min(round(canvas.height * FULL_CARD), bottom - top)
        width = round(height * CARD_ASPECT)
        top += (bottom - top - height) // 2
        left = (canvas.width - width) // 2
        return left, top, left + width, top + height

    def _fly_card(self, canvas, view, layout, index, state, t):
        slot = view["matchup"]["slots"][index]
        if not slot["card"]:
            return
        full = self._full_card_rect(canvas, layout)
        final = layout["cards"][index]
        if state == "move":         # the full-screen card shrunk on its way (one picture, resized, not redrawn)
            move = _smooth(t)
            rect = [a + (b - a) * move for a, b in zip(full, final)]
            self._draw_card(canvas, slot["card"], full, scale=(rect[2] - rect[0]) / (full[2] - full[0]),
                            dx=(rect[0] + rect[2] - full[0] - full[2]) / 2, dy=(rect[1] + rect[3] - full[1] - full[3]) / 2)
            if t < .4:
                self._banner(canvas, view, index, full, alpha=1 - t / .4)
            return
        scale, alpha = (.75 + .25 * _back(t), _clamp(t * 1.6)) if state == "in" else (1.0, 1.0)
        self._draw_card(canvas, slot["card"], full, scale=scale, alpha=alpha)
        self._banner(canvas, view, index, full, alpha=alpha)

    def _banner(self, canvas, view, index, rect, alpha=1.0):
        """Over a character shown full screen: who's fighting with them, and how they came to."""
        slot = view["matchup"]["slots"][index]
        challenger = index == 0 and view["matchup"]["slots"][1]["champion"]
        if index == 0:
            verb = "CHALLENGES WITH" if challenger else "PICKS"
        elif slot["champion"]:
            verb = "KEEPS" if slot["kept"] else "SWAPS IN"
        else:
            verb = "COUNTERS WITH"
        layer = Image.new("RGBA", canvas.size)
        draw = ImageDraw.Draw(layer)
        font = _font(self.fs(40))
        mid = rect[1] - round(font.size * 1.1)
        chip_w = round(_width(font, slot["name"] or "")) + 2 * round(font.size * .45) if slot["name"] else 0
        verb_w = round(_width(font, verb))
        gap = round(font.size * .45)
        x = (canvas.width - chip_w - gap - verb_w) / 2
        if slot["name"]:
            self._name_chip(draw, round(x), mid, slot["name"], font)
        _outlined_text(draw, (x + chip_w + gap, mid), verb, font, WHITE, "lm")
        canvas.alpha_composite(_faded(layer, alpha))

    # ── the result ────────────────────────────────────────────────────────
    def _draw_result_card(self, canvas, slot, rect, index, result, since):
        """A fighter at the result: after the slam, the winner grows (framed in gold), the loser shrinks back and
        darkens (a swept one tipping over, outward). Returns where its card ends up, and the tag for its corner
        (its points, once the votes are in; until then a champion's)."""
        winner = result["winner"]
        surge = _smooth((since - BEAT - SLAM) / SURGE)
        x0, y0, x1, y1 = rect
        won, lost = winner == index, winner is not None and winner != index
        final = WIN_SCALE if won else (SWEEP_SCALE if result["sweep"] else LOSE_SCALE) if lost else 1.0
        scale = 1 + (final - 1) * surge
        tilt = KNOCK * surge * (1 if index == 0 else -1) if lost and result["sweep"] else 0
        # Both keep their bottom outer corner: the winner grows up and inward, the loser shrinks down to it.
        pivot = (x0 if index == 0 else x1), y1
        self._draw_card(canvas, slot["card"], rect, mirrored=slot["flipped"], scale=scale, angle=tilt,
                        shade=SHADE * surge if lost else 0.0, pivot=pivot)
        w, h = (x1 - x0) * scale, (y1 - y0) * scale
        cx = pivot[0] + ((x0 + x1) / 2 - pivot[0]) * scale
        cy = pivot[1] + ((y0 + y1) / 2 - pivot[1]) * scale
        now = (round(cx - w / 2), round(cy - h / 2), round(cx + w / 2), round(cy + h / 2))
        if since < BEAT + SLAM:
            return now, None
        if won:
            self._frame(ImageDraw.Draw(canvas), now[0], now[1], now[2] - now[0], now[3] - now[1], GOLD)
        points = result["points"][index]
        if not points or tilt:
            return now, ("", GOLD)      # no tag (not a champion's either: the result says who holds the title)
        label = f"+{points_text(points)}"
        if won and result["sweep"]:
            label = f"CLEAN SWEEP! {label}"
        if won and result["kept_bonus"]:
            label += " · KEPT"
        return now, (label, GOLD if won or winner is None else LOSER_GOLD)

    def _draw_result_bar(self, canvas, box, names, result, since):
        """A beat with the bar hidden, then it slams to the final split, with a jolt."""
        if since < BEAT:
            self._draw_bar(canvas, box, .5, names, hidden=True, words="")
            return
        left, right = result["tally"]
        final = left / (left + right) if left + right else .5
        t = (since - BEAT) / SLAM
        value = .5 + (final - .5) * _back(t, 1.2)
        landed = since - BEAT - SLAM
        jolt = math.sin(landed * 60) * (box[3] - box[1]) * .12 * (1 - landed / .35) if 0 < landed < .35 else 0.0
        self._draw_bar(canvas, box, value, names, counts=result["tally"] if t >= 1 else None, jolt=jolt)

    def _draw_voters(self, canvas, result, alpha=1.0):
        """Who voted for whom, under each side, in the strip."""
        if not self.strip:
            return
        layer = Image.new("RGBA", canvas.size)
        draw = ImageDraw.Draw(layer)
        x0, y0, x1, y1 = self.strip
        row = min(self.fs(46), y1 - y0)
        top = round((y0 + y1 - row) / 2)
        gap = round((x1 - x0) * .03)
        middle = (x0 + x1) // 2
        for index, (box, align) in enumerate((((x0, top, middle - gap, top + row), "left"),
                                              ((middle + gap, top, x1, top + row), "right"))):
            names = result["voters"][index]
            label = "VOTES" if names else "NO VOTES"
            self._chip_group(draw, self._chip_layout(label, [(name, name) for name in names], box), box, align,
                             (255, 255, 255, 230))
        canvas.alpha_composite(_faded(layer, alpha))

    # ── acting up ─────────────────────────────────────────────────────────
    def _poses(self, view, cards):
        """How each fighter's card (in its place) moves this frame, from the actions in play: nudged, grown, turned,
        squashed across or mirrored, and the manga marks by it.

        A fighter's own move comes first: a lunge makes the other flinch (with a sweat drop) only if they're not in
        the middle of a move of their own. Two lunges at once meet nose to nose in the middle."""
        width = cards[0][2] - cards[0][0]
        gap = cards[1][0] - cards[0][2]
        poses = ({}, {})
        moving = [False, False]     # in the middle of a move of their own
        reach = [0.0, 0.0]          # how far each is into a lunge (0 to 1)
        flinches = []               # (side, how far into the flinch)
        for act in view.get("acts") or ():
            side, kind = act["side"], act["kind"]
            age = self.now - act["at"]
            pose, toward = poses[side], 1 if side == 0 else -1
            if kind in MARKS:
                if age < MARK_TIME:
                    pose.setdefault("marks", []).append((kind, age / MARK_TIME))
                continue
            length = ACT_TIME[kind]
            if not 0 <= age < length:
                continue
            t = age / length
            moving[side] = True
            if kind == "flip":
                pose["squash"] = pose.get("squash", 1) * max(.02, abs(math.cos(math.pi * t)))
                flipped = view["matchup"]["slots"][side]["flipped"]
                pose["mirrored"] = (not flipped) if t < .5 else flipped
            elif kind == "lunge":
                reach[side] = max(reach[side], math.sin(math.pi * min(1.0, t * 1.4)) if t < 1 / 1.4 else 0.0)
                pose["scale"] = pose.get("scale", 1) * (1 + .05 * reach[side])
                flinches.append((1 - side, t))
            elif kind == "shake":
                fade = 1 - t
                pose["dx"] = pose.get("dx", 0) + math.sin(age * 60) * width * .035 * fade
                pose["angle"] = pose.get("angle", 0) + math.sin(age * 47) * 3 * fade
            elif kind == "spin":
                pose["angle"] = pose.get("angle", 0) - toward * 360 * _smooth(t)
            elif kind == "flex":
                pump = math.sin(math.pi * t)
                pose["scale"] = pose.get("scale", 1) * (1 + .1 * pump)
                pose["dy"] = pose.get("dy", 0) - width * .04 * pump
                pose.setdefault("marks", []).append(("sparkle", t))
        clash = all(reach)
        for side in (0, 1):
            if reach[side]:
                distance = width * .75 * reach[side]
                if clash:           # both at once: they meet in the middle
                    distance = min(distance, gap / 2)
                poses[side]["dx"] = poses[side].get("dx", 0) + (1 if side == 0 else -1) * distance
        for side, t in flinches:
            if moving[side]:
                continue            # busy with a move of their own: no flinch
            pose, away = poses[side], 1 if side == 1 else -1
            flinch = math.sin(math.pi * _clamp((t - .25) / .6))
            pose["dx"] = pose.get("dx", 0) + away * width * .05 * flinch
            pose["angle"] = pose.get("angle", 0) - away * 5 * flinch      # leaning back, away
            if .25 < t < .85:
                pose.setdefault("marks", []).append(("sweat", (t - .25) / .6 * .6))
        return poses

    def _draw_marks(self, canvas, marks, rect, side, pose):
        """Manga marks by a card's top outer corner, each popping up, then fading."""
        x0, y0, x1, y1 = rect
        w = x1 - x0
        size = round(w * .42)
        cx = (x0 + x1) / 2 + pose.get("dx", 0)
        cy = (y0 + y1) / 2 + pose.get("dy", 0)
        outer = -1 if side == 0 else 1
        for kind, t in marks:
            pop = _back(_clamp(t * 5), 2.2)
            alpha = 1 - _clamp((t - .75) / .25)
            image = self._mark(kind, round(size * 1.4) if kind == "menace" else size)    # the rumble's bigger
            if pop != 1:
                image = image.resize((max(1, round(image.width * pop)), max(1, round(image.height * pop))),
                                     Image.Resampling.BILINEAR)
            x = cx + outer * w * .42
            y = cy - (y1 - y0) * .36
            if kind == "sweat":
                x, y = cx - outer * w * .3, y + size * .45 * t      # the other side of the head, sliding down
            elif kind == "menace":
                x = cx + outer * w * .5
                y += math.sin(self.now * 70) * size * .03
                x += math.cos(self.now * 63) * size * .03
            elif kind == "sparkle":
                x, y = cx + outer * w * .3, y + size * .2
            _paste(canvas, _faded(image, alpha), x - image.width / 2, y - image.height / 2)

    def _mark(self, kind, size):
        """A manga mark, size across (cached): drawn big, then shrunk, so its edges are smooth."""
        key = (kind, size)
        image = self.mark_cache.get(key)
        if image is not None:
            return image
        big = size * SAMPLE
        image = Image.new("RGBA", (big, big))
        draw = ImageDraw.Draw(image)
        line = max(2, round(big * .05))
        mid = big / 2
        if kind == "anger":
            # Four bulging strokes round an empty middle: the throbbing vein.
            for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                corner = (mid + dx * big * .42, mid + dy * big * .42)       # each curves round from a far corner
                radius = big * .34
                start = {(-1, -1): 0, (1, -1): 90, (1, 1): 180, (-1, 1): 270}[(dx, dy)]
                bounds = (corner[0] - radius, corner[1] - radius, corner[0] + radius, corner[1] + radius)
                draw.arc(bounds, start, start + 90, fill=OUTLINE, width=round(line * 2.6))
                draw.arc(bounds, start + 6, start + 84, fill=ANGER_RED, width=round(line * 1.4))
        elif kind == "sweat":
            top, bottom = (mid, big * .08), big * .86
            radius = big * .26
            body = (mid - radius, bottom - 2 * radius, mid + radius, bottom)
            draw.polygon([top, (mid - radius * .93, bottom - radius * 1.35), (mid + radius * .93, bottom - radius * 1.35)],
                         fill=OUTLINE)
            draw.ellipse(body, fill=OUTLINE)
            inner = line
            draw.polygon([(mid, top[1] + inner * 1.8), (mid - radius * .93 + inner, bottom - radius * 1.35),
                          (mid + radius * .93 - inner, bottom - radius * 1.35)], fill=SWEAT_BLUE)
            draw.ellipse((body[0] + inner, body[1] + inner, body[2] - inner, body[3] - inner), fill=SWEAT_BLUE)
            draw.ellipse((mid - radius * .45, bottom - radius * 1.2, mid - radius * .05, bottom - radius * .75),
                         fill=(255, 255, 255, 230))
        elif kind == "sparkle":
            for fx, fy, share in ((.36, .4, .56), (.8, .2, .3), (.74, .76, .36)):
                self._twinkle(draw, (big * fx, big * fy), big * share, line)
        elif kind == "shock":
            font = _heavy(round(big * .62))
            for angle in (-60, -30, 30, 60):        # lines bursting out above it
                rad = math.radians(angle - 90)
                start = (mid + math.cos(rad) * big * .34, mid * 1.05 + math.sin(rad) * big * .34)
                end = (mid + math.cos(rad) * big * .48, mid * 1.05 + math.sin(rad) * big * .48)
                draw.line((start, end), fill=OUTLINE, width=round(line * 2.2))
                draw.line((start, end), fill=QUOTE_GOLD, width=round(line * 1.1))
            draw.text((mid, mid * 1.12), "!", font=font, fill=QUOTE_GOLD, anchor="mm",
                      stroke_width=round(line * 1.2), stroke_fill=OUTLINE)
        elif kind == "menace":
            font = _mark_font(round(big * .4))
            for index in range(3):
                draw.text((big * (.24 + index * .26), big * (.2 + index * .3)), "ゴ", font=font, fill=MENACE_PURPLE,
                          anchor="mm", stroke_width=round(line * 1.3), stroke_fill=OUTLINE)
        image = image.resize((size, size), Image.Resampling.LANCZOS)
        self.mark_cache[key] = image
        while len(self.mark_cache) > 24:
            self.mark_cache.popitem(last=False)
        return image

    @staticmethod
    def _twinkle(draw, center, size, line):
        """A four-pointed sparkle, outlined."""
        x, y = center
        points = []
        for point in range(8):
            radius = size / 2 if point % 2 == 0 else size * .12
            angle = -math.pi / 2 + point * math.pi / 4
            points.append((x + radius * math.cos(angle), y + radius * math.sin(angle)))
        draw.polygon(points, fill=(255, 250, 215, 255), outline=OUTLINE, width=max(2, round(line * .8)))
