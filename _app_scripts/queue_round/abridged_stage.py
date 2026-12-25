"""Abridged board on the mpv window.

The draft: the three stages as tall cards, each with its rule, beside the deck filling up as players finish. A turn:
the clue giver, the cards left and the latest guesses on the left; the cards got this turn on the right, large while
there are few, the card in play face down last. A card got pops up large for a moment with who got it; with close
calls, its answer waits on a blank card with a tick, a bar draining across its foot till the window shuts, when it
turns over in its place. In the Sketch
stage, the drawing takes the middle at the board's full height (drawn in live, sketch_stage), the cards got a narrow
column beside it. A new stage: the stage cards again, the finished one ticked off and the new one lit, while the same
clue giver waits to carry on. Before each turn, a short countdown: the stage cards with the one in play lit, and the
clue giver, ticking down the last three seconds. The turn's summary: its cards with who got each, and the points.

The bottom of the screen is kept for the players' tokens, and then for the anime's info popup at the summary.
"""

import math

from PIL import Image, ImageDraw

from _app_scripts.queue_round import party_lobby
from _app_scripts.queue_round.abridged_game import CLOSE_CALL, STAGES
from _app_scripts.queue_round.party_stage import (
    CAPTION_FILL, CAPTION_RATIO, CARD_ASPECT, IMAGE_ASPECT, PartyStage, _fit, _font, _mid_ink, _panel_colors, _smooth,
    _width,
)
from _app_scripts.queue_round.sketch_stage import Sketch, animation_key, draw_paper


HEADER = "Abridged"
INFO = "Abridged Info"
TURN = "Abridged Turn"
STRIP_SHARE = 0.17          # of the screen's height kept under the board: the tokens, then the info popup
GOLD = (240, 188, 52, 255)
RED = (232, 72, 72, 255)
GREEN = (60, 200, 90, 255)
BLACK = (0, 0, 0, 255)
WHITE = (255, 255, 255, 255)
POP_SECONDS = 1.3           # a card just got shows large this long
POP_GROW = 0.17             # ...growing to full size this long
FLIP_SECONDS = 0.4          # a card a close call could have got turns over in its place this long as its window shuts...
REVEAL_WAIT = 1.5           # ...after another card's pop, but waiting no longer than this
POP_STEPS = 15              # repaints a second while a pop grows, a card turns over, or a bar drains
STAGE_LIGHT = 0.3           # into the stage announcement, the new stage lights up...
STAGE_GROW = 0.6            # ...and grows this long
FRAMES = 15
LATEST_WIDTH = 80           # the narrowest a card got shows in the Sketch stage's column (before fs)
ICONS = ("lines", "bar", "pencil")      # Describe: a speech bubble of lines; One word: one bar; Sketch: a pencil


def points_text(points):
    return f"{points} PT" if points == 1 else f"{points} PTS"


def cooldown_text(settings):
    """The waits after a guess, as a rules sentence ("" if there are none)."""
    wrong, right = settings["cooldown"], settings["cooldown_right"]
    if wrong and right:
        return f"After a wrong guess, wait **{wrong} seconds** to guess again; after a right one, **{right} seconds**. "
    if wrong or right:
        return f"After a {'wrong' if wrong else 'right'} guess, wait **{wrong or right} seconds** to guess again. "
    return ""


def rules_lines(view):
    settings = view["settings"]
    return ("Each player **drafts** a few anime from a hand. Together they make one deck.",
            ("One player at a time **gives clues** for the deck's cards, against the clock. **Their team guesses** "
             "by searching for the anime; the other teams watch. Any season of the right show counts."
             if view.get("team_play") else
             "One player at a time **gives clues** for the deck's cards, against the clock. Everyone else guesses "
             "by searching for the anime. Any season of the right show counts."),
            "The deck is played **three times**: describe it without a word of its title, then one word, "
            "then a sketch with nothing said.",
            cooldown_text(settings) + f"**Skip** puts a card back. It opens {settings['skip_wait']} seconds into a turn, "
            f"and each skip makes the next wait {settings['skip_step']} seconds longer.",
            *(("Clue givers go **team by team**. A team of one has nobody to guess for them, so **every team** can "
               "guess their clues.",) if view.get("team_play") else ()))


def close_text(view):
    """What close calls add to the first right guess's point, or "" with them off."""
    settings = view["settings"]
    return f" (and any within {settings['close_call']} seconds of it)" if settings.get("close_calls") else ""


def scoring_lines(view):
    return (f"**Each card got:** +1 PT to the first right guess{close_text(view)}, and +1 PT to the clue giver.",)


def header_text(view):
    phase = view["phase"]
    if phase == "draft":
        return "DRAFT YOUR CARDS"
    if phase in ("ready", "turn", "stage"):
        return f"STAGE {view['stage'] + 1} · {view['stages'][view['stage']].upper()}"
    if phase == "result":
        return f"{(view['giver'] or 'THE CLUE GIVER').upper()} HELPED SOLVE {len(view['got'])}"
    return "FINAL STANDINGS" if phase == "finished" else "ABRIDGED"


def info_text(view, join_url=""):
    if view["paused"] and view["phase"] not in ("finished", "lobby"):
        return "PAUSED"
    phase = view["phase"]
    missing = view["min_players"] - view["active_players"]
    need = f"NEED {missing} MORE PLAYER{'S' if missing > 1 else ''}" if missing > 0 else None
    if phase == "lobby":
        return f"JOIN: {join_url}" if join_url else need or "JOIN ON THE PLAYER PAGE"
    if phase == "waiting":
        return need or (view["status"].rstrip(".").upper() if view.get("status") else "NEXT TURN SOON")
    if phase == "draft":
        return f"KEEP {view['keep']} OF YOUR {view['keep'] * 3} ON THE PLAYER PAGE"
    if phase in ("ready", "turn"):
        rule = "GET READY" if phase == "ready" else (
            "SAY ANYTHING BUT A WORD OF THE TITLE", "EXACTLY ONE WORD", "DRAW IT, SAY NOTHING")[view["stage"]]
        if view.get("team_play") and view.get("turn_team"):
            who = "EVERY TEAM GUESSES" if view.get("open_turn") else f"{view['turn_team']} GUESSES".upper()
            return f"{rule} · {who}"
        return f"{rule} · GUESS ON THE PLAYER PAGE"
    if phase == "stage":
        return "THE SAME DECK, SHUFFLED"
    return None     # the info popup has this space at the summary


def wrap_text(text, font, width):
    lines = []
    for word in text.split():
        if lines and _width(font, lines[-1] + " " + word) <= width:
            lines[-1] += " " + word
        else:
            lines.append(word)
    return lines


def _wrap_words(text, font, width):
    """Words on lines no wider than width (a word too wide for a line keeps one to itself)."""
    lines = []
    for word in text.split():
        if lines and _width(font, lines[-1] + " " + word) <= width:
            lines[-1] += " " + word
        else:
            lines.append(word)
    return lines


class Stage(PartyStage):
    HEADER, INFO, TURN = HEADER, INFO, TURN
    CLOCKED_PHASES = ("stage",)
    SOUNDS = ("right", "card_up", "hint", "tada", "nobody", "tick_3", "tick_2", "tick_1")

    def __init__(self, player):
        super().__init__(player)
        self.sketch = Sketch()
        self.now = 0.0
        self.seen = None        # (turn, cards got, stage, hidden indexes) as last drawn: a new card got pops up
        self.popped = None      # (turn, index of the card got, when)
        self.reveals = []       # (index, when) of cards whose answer just showed, waiting for another card's pop
        self.flips = {}         # index -> when it started turning over, this turn

    def render(self, view, now, revision):
        self.now = now          # strokes draw in, and a card got pops up, by the board's clock
        super().render(view, now, revision)

    def header_text(self, view):
        return header_text(view)

    def info_text(self, view):
        return info_text(view, self.join_url)

    def _cover_cards(self, view):
        return [card for card in list(view.get("got") or ()) + list(view.get("rules_samples") or ()) if card.get("cover")]

    # ── the lobby ─────────────────────────────────────────────────────────
    def lobby_rules(self, view):
        """How to play in three pictures: the draft into one deck, a clue giver's turn, and the deck's three stages.
        In team play, only the clue giver's team guesses."""
        samples = view.get("rules_samples") or []
        if len(samples) < 4:
            return None
        clues = "Take turns giving clues against the clock, **without saying the title**. "
        return party_lobby.Rules(
            goal="Get the anime **guessed** from your clues, and **guess first** from everyone else's.",
            steps=(("Everyone **drafts** a few anime. Together they make **one deck**.",
                    lambda canvas, box: self._rules_draft(canvas, box, samples)),
                   (clues + ("**Your team guesses**; the other teams watch." if view.get("team_play")
                             else "Everyone else **guesses** on the player page."),
                    lambda canvas, box: self._rules_turn(canvas, box, samples)),
                   ("Once every card is guessed, **the same cards come back**: clues are then **one word**, and last "
                    "a **sketch**.", self._rules_stages)),
            scoring=(("pts", 1, "**The first right guess** on each card" + (
                         f", and any within {view['settings']['close_call']} seconds"
                         if view["settings"].get("close_calls") else "")),
                     ("pts", 1, "**The clue giver**, for each card guessed")),
            ending=f"Ends once all **{view['deck_size']} cards** are guessed from their **sketches**.")

    def _rules_draft(self, canvas, box, hand):
        """A hand of four with two kept, and an arrow to the deck."""
        x0, y0, x1, y1 = box
        k = party_lobby.scale(self)
        gap = round(12 * k)
        h = round((y1 - y0 - gap) / 2)
        w = round(h * IMAGE_ASPECT)
        block = 2 * w + gap
        dw = round((x1 - x0) * .3)
        dh = round(dw * .7)
        left = round((x0 + x1 - (block + 70 * k + dw)) / 2)
        for index, card in enumerate(hand):
            row, column = divmod(index, 2)
            x, top = left + column * (w + gap), y0 + row * (h + gap)
            self._card(canvas, x, top, w, h, card=card)
            draw = ImageDraw.Draw(canvas)
            if index in (0, 3):
                r = round(w * .2)
                cx, cy = x + w - r + 4 * k, top + r - 4 * k
                draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(0, 0, 0, 255), outline=(255, 255, 255, 255),
                             width=max(1, round(2 * k)))
                self._mark(draw, cx, cy + 2 * k, r * 1.3, True)
            else:
                canvas.alpha_composite(Image.new("RGBA", (w, h), (0, 0, 0, 140)), (x, top))
        draw = ImageDraw.Draw(canvas)
        mid = (y0 + y1) / 2
        dx = left + block + round(70 * k)
        party_lobby.arrow(draw, (left + block + 10 * k, mid), (dx - 10 * k, mid), width=round(5 * k),
                          head=round(16 * k))
        dy = round(mid - dh / 2)
        step = round(7 * k)
        for layer in (2, 1, 0):
            offset = layer * step
            draw.rectangle((dx + offset, dy + offset, dx + dw + offset - 2 * step, dy + dh + offset - 2 * step),
                           fill=(20, 20, 24, 255), outline=(255, 255, 255, 255), width=max(1, round(2 * k)))
        draw.text((dx + (dw - 2 * step) / 2, dy + (dh - 2 * step) / 2), "DECK", font=_font(round(26 * k)),
                  fill=(255, 255, 255, 255), anchor="mm")

    def _rules_turn(self, canvas, box, hand):
        """The clue giver talking, and the guesses coming in: a wrong one, then the first right one."""
        x0, y0, x1, y1 = box
        k = party_lobby.scale(self)
        draw = ImageDraw.Draw(canvas)
        ink = _panel_colors(False)[1]
        names = party_lobby.SAMPLE_NAMES
        col = round((x1 - x0) * .34)
        mid = (y0 + y1) / 2 + 10 * k
        size = min(round(col * .62), round(y1 - y0 - 60 * k))
        chip_px, pts_px = round(26 * k), round(19 * k)
        giver_w = round(_width(_font(chip_px), names[0])) + 2 * round(chip_px * .45)
        plus_w = round(_width(_font(pts_px), "+1")) + round(pts_px * .7)
        gx = x0 + col / 2 - (giver_w + 6 * k + plus_w) / 2
        self._name_chip(draw, round(gx), mid - size / 2 - 22 * k, names[0], _font(chip_px))
        party_lobby.pts_chip(self, draw, gx + giver_w + 6 * k, mid - size / 2 - 22 * k, 1, pts_px)
        self._speech(canvas, (x0 + col / 2 - size / 2, mid - size / 2 + 8 * k, x0 + col / 2 + size / 2,
                              mid + size / 2 + 8 * k), ink, "lines")
        draw = ImageDraw.Draw(canvas)
        fx = x0 + col + round(20 * k)
        width = x1 - fx
        entries = ((names[1], hand[2]["title"], False), (names[3], hand[0]["title"], True))
        step = min(75 * k, (y1 - y0) / 2)                      # a row a guess, tighter in a short box
        y = round(max(y0, (y0 + y1 - 2 * step) / 2))
        for name, title, right in entries:
            chip_w = self._fit_chip(draw, fx, y + 15 * k, name, round(23 * k), width - 50 * k)
            if right:
                party_lobby.pts_chip(self, draw, fx + chip_w + 6 * k, y + 15 * k, 1, pts_px)
            self._mark(draw, x1 - 18 * k, y + 15 * k, round(26 * k), right)
            font, line = _fit(title, round(21 * k), round(14 * k), width - 4 * k)
            draw.text((fx, y + round(step * .44)), line, font=font, fill=ink if right else (*ink[:3], 150))
            y += step

    def _rules_stages(self, canvas, box):
        """The three stages side by side, each with its icon and its rule."""
        x0, y0, x1, y1 = box
        k = party_lobby.scale(self)
        gap = round(34 * k)
        w = round((x1 - x0 - 2 * gap) / 3)
        h = min(y1 - y0, round(w * 1.75))
        top = round(y0 + (y1 - y0 - h) / 2)
        rules = ("No title words", "Just one word", "Draw, say nothing")
        for index in range(3):
            x = round(x0 + index * (w + gap))
            draw = ImageDraw.Draw(canvas)
            ink = self._panel(draw, (x, top, x + w, top + h))
            cx = x + w / 2
            name = STAGES[index].upper()
            draw.text((cx, top + 20 * k), name, font=_fit(name, round(22 * k), round(12 * k), w - 12 * k)[0], fill=ink,
                      anchor="mm")
            icon = min(w * .5, h * .34)
            icon_box = (cx - icon / 2, top + 42 * k, cx + icon / 2, top + 42 * k + icon)
            if index == 2:
                self._pencil(draw, icon_box, ink)
            else:
                self._speech(canvas, icon_box, ink, "lines" if index == 0 else "bar")
            draw = ImageDraw.Draw(canvas)
            font = _font(round(18 * k))
            for number, line in enumerate(_wrap_words(rules[index], font, w - 12 * k)):
                draw.text((cx, icon_box[3] + 14 * k + number * 22 * k), line, font=font, fill=ink, anchor="mt")
            if index < 2:
                party_lobby.arrow(draw, (x + w + 6 * k, top + h / 2), (x + w + gap - 6 * k, top + h / 2),
                                  width=round(4 * k), head=round(12 * k))

    def _reserved_bottom(self, view, h):
        # Kept the whole game, so the board never moves under the strip or the info popup.
        return round(h * STRIP_SHARE) if view["phase"] in ("draft", "ready", "turn", "stage", "result") else 0

    def _sketch_key(self, view):
        return view["game"], view["page"]

    def _pop(self, view):
        """The card got just now, and how far into its pop: (index, seconds in) or None. Also starts the cards whose
        close-call window has shut turning over, once no other card's popped up (or they've waited long enough)."""
        got = view.get("got") or []
        hidden = frozenset(index for index, card in enumerate(got) if card.get("hidden"))
        turn = view["turn"]
        if self.seen is None or self.seen[0] != turn:
            self.reveals, self.flips = [], {}
        elif view["phase"] in ("turn", "stage"):
            if len(got) > self.seen[1]:
                self.popped = (turn, len(got) - 1, self.now)
            self.reveals += [(index, self.now) for index in sorted(self.seen[3] - hidden) if index < len(got)]
        self.seen = (turn, len(got), view["stage"], hidden)
        pop = None
        if self.popped is not None and self.popped[0] == turn and self.popped[1] < len(got):
            elapsed = self.now - self.popped[2]
            pop = (self.popped[1], elapsed) if 0 <= elapsed < POP_SECONDS else None
        if view["phase"] != "turn":
            self.reveals = []       # a new stage, or the summary, shows them all at once
        elif self.reveals and (pop is None or self.now - self.reveals[0][1] >= REVEAL_WAIT):
            self.flips.update((index, self.now) for index, _when in self.reveals)
            self.reveals = []
        return pop

    def _turned(self, view):
        """The cards turning over in their place (index -> 0 to 1), and any still waiting to (0)."""
        self._pop(view)
        turning = {index: (self.now - start) / FLIP_SECONDS for index, start in self.flips.items()
                   if 0 <= self.now - start < FLIP_SECONDS}
        turning.update((index, 0.0) for index, _when in self.reveals)
        return turning

    @staticmethod
    def _countdown(view):
        """The seconds left before the turn starts, while the countdown runs; else None."""
        if view["phase"] != "ready" or view["remaining"] is None:
            return None
        return max(1, math.ceil(view["remaining"]))

    def _animation(self, view, since):
        pop = self._pop(view)       # repainted while it grows, then held
        steps = [(pop[0], int(min(pop[1], POP_GROW) * POP_STEPS)) if pop else -1, self._countdown(view)]
        if view["phase"] == "turn":     # cards turning over, and close-call windows draining
            steps.append(tuple(sorted((index, int(share * POP_STEPS)) for index, share in self._turned(view).items())))
            steps.append(tuple(int(card.get("closes", 0) * POP_STEPS) for card in view["got"] if card.get("hidden")))
        if view["phase"] == "stage":
            steps.append(int(min(since, STAGE_LIGHT + STAGE_GROW) * FRAMES))
        if view["phase"] == "turn" and view["stage"] == 2:
            steps.append(animation_key(self.sketch, self._sketch_key(view), view.get("strokes"), view.get("ink"),
                                       self.now))
        return tuple(steps)

    def _draw(self, canvas, view, area, since):
        phase = view["phase"]
        if phase == "lobby":
            self.RULES, self.SCORING = rules_lines(view), scoring_lines(view)
            self._draw_lobby(canvas, view, area)
        elif phase == "finished":
            self._draw_table(canvas, view, area, since)
        elif phase == "draft":
            self._draw_draft(canvas, view, area)
        elif phase == "ready":
            seconds = self._countdown(view)
            self.frame_sound = (f"tick_{seconds}", seconds) if seconds and seconds <= 3 and not view["paused"] else None
            self._draw_ready(canvas, view, area)
        elif phase == "stage":
            self.frame_sound = ("hint", view["stage"])
            self._draw_stage_change(canvas, view, area, since)
        elif phase == "turn":
            self.frame_sound = self._latest_sound(view)
            if view["stage"] == 2:
                self._draw_sketch_turn(canvas, view, area)
            else:
                self._draw_turn(canvas, view, area)
            self._draw_strip(canvas, view)
        elif phase == "result":
            self.frame_sound = ("tada" if view["got"] else "nobody", view["turn"])
            self._draw_summary(canvas, view, area)

    def _latest_sound(self, view):
        """A card got rings as it pops up (a new cue for each, so a repaint doesn't ring it again; the turn
        coming back from a stage change doesn't either); a card turning over as its close-call window shuts flicks."""
        pop = self._pop(view)
        if pop:
            return "right", pop[0]
        turning = [index for index, start in self.flips.items() if 0 <= self.now - start < FLIP_SECONDS]
        return ("card_up", max(turning)) if turning else None

    # ── pieces ────────────────────────────────────────────────────────────
    def _fit_chip(self, draw, x, mid, name, px, width, centre=False, label=None):
        """A name chip (in name's colours, showing label if given) that shrinks (rather than cuts) to fit the width;
        returns its width."""
        text = label or name
        size = self._chip_px(text, px, width)
        font = _font(size, text)
        chip_w = round(_width(font, text)) + 2 * round(size * .45)
        left = round(x + (width - chip_w) / 2) if centre else round(x)
        return self._name_chip(draw, left, mid, name, font, label=label, width=width)

    def _hidden_card(self, canvas, x, y, w, h, thick=False, closes=None):
        """A card got whose answer waits for any close calls: a blank tile with a tick (not the "?" of the card in
        play beside it), and across its foot the window draining, given the seconds till it shuts."""
        self._card(canvas, x, y, w, h, thick=thick)
        self._mark(ImageDraw.Draw(canvas), x + w / 2, y + h / 2, w * .5, True)
        if closes is None:
            return
        border = self.border * (2 if thick else 1)
        band_w, band_h = w - 2 * border, round(w * CAPTION_RATIO)
        if band_w < 4 or band_h < 4:
            return
        # A green bar shrinking right to left, labelled (black on the green, white on the dark as it drains away).
        band = Image.new("RGBA", (band_w, band_h), CAPTION_FILL)
        lit = Image.new("RGBA", (band_w, band_h), GREEN)
        font, text = _fit("CLOSE CALLS", band_h * .5, 8, band_w - 2 * max(4, border))
        if band_h >= 14 and text == "CLOSE CALLS":
            for layer, ink in ((band, WHITE), (lit, BLACK)):
                ImageDraw.Draw(layer).text((band_w / 2, band_h / 2), text, font=font, fill=ink, anchor="mm")
        shown = round(band_w * max(0.0, min(1.0, closes / CLOSE_CALL)))
        if shown:
            band.paste(lit.crop((0, 0, shown, band_h)), (0, 0))
        canvas.alpha_composite(band, (x + border, y + h - border - band_h))

    def _turning(self, canvas, card, x, y, w, h, flip):
        """A hidden card turning over in its place to show its answer: flip runs 0 to 1, the blank side (its bar run
        out) narrowing away, then the cover widening in."""
        if flip <= 0:
            self._hidden_card(canvas, x, y, w, h, closes=0)
            return
        if flip >= 1:
            self._card(canvas, x, y, w, h, card=card, caption=card["title"])
            return
        tile = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        if flip < .5:
            self._hidden_card(tile, 0, 0, w, h, closes=0)
        else:
            self._card(tile, 0, 0, w, h, card=card, caption=card["title"], fast=True)
        tile = tile.resize((max(1, round(w * abs(1 - 2 * flip))), h))
        canvas.alpha_composite(tile, (round(x + (w - tile.width) / 2), y))

    @staticmethod
    def _who(card):
        """Who got a card: its first guesser, and any close calls ("Mika & Jun", "Mika & 2 more"; not "+2", which
        would read as points)."""
        also = card.get("also") or ()
        if not also:
            return card["name"]
        return f"{card['name']} & {also[0]}" if len(also) == 1 else f"{card['name']} & {len(also)} more"

    @staticmethod
    def _chip_px(name, px, width):
        for size in range(round(px), 11, -1):
            if round(_width(_font(size, name), name)) + 2 * round(size * .45) <= width:
                return size
        return 12

    def _mark(self, draw, cx, cy, size, right):
        """A drawn tick or cross (the font has neither)."""
        width = max(3, round(size * .2))
        if right:
            draw.line((cx - size * .45, cy, cx - size * .1, cy + size * .35, cx + size * .5, cy - size * .4),
                      fill=GREEN, width=width, joint="curve")
        else:
            r = size * .36
            draw.line((cx - r, cy - r, cx + r, cy + r), fill=RED, width=width)
            draw.line((cx - r, cy + r, cx + r, cy - r), fill=RED, width=width)

    @staticmethod
    def _speech(layer, box, ink, lines):
        """A speech bubble drawn as one outline, its tail joined on, with lines (Describe) or one bar (One word)."""
        x0, y0, x1, y1 = box
        bw = x1 - x0
        w = max(3, round(bw * .07))
        bottom = y0 + (y1 - y0) * .76
        radius = bw * .18
        mask = Image.new("L", layer.size, 0)
        m = ImageDraw.Draw(mask)
        m.rounded_rectangle((x0, y0, x1, bottom), radius=radius, fill=255)
        m.polygon([(x0 + bw * .2, bottom - radius), (x0 + bw * .16, y1), (x0 + bw * .48, bottom - 1)], fill=255)
        m.rounded_rectangle((x0 + w, y0 + w, x1 - w, bottom - w), radius=max(1, radius - w), fill=0)
        m.polygon([(x0 + bw * .2 + w, bottom - radius), (x0 + bw * .16 + w * .9, y1 - w * 2.2),
                   (x0 + bw * .48 - w * 2.4, bottom - w)], fill=0)
        layer.paste(Image.new("RGBA", layer.size, ink), (0, 0), mask)
        draw = ImageDraw.Draw(layer)
        my = (y0 + bottom) / 2
        if lines == "bar":
            draw.rounded_rectangle((x0 + bw * .3, my - w, x0 + bw * .7, my + w), radius=w, fill=ink)
        else:
            for k in (-1, 0, 1):
                ly = my + k * (bottom - y0) * .2
                draw.line((x0 + bw * .24, ly, x1 - bw * (.24 if k < 1 else .4), ly), fill=ink, width=w)

    @staticmethod
    def _pencil(draw, box, ink):
        x0, y0, x1, y1 = box
        s = x1 - x0
        angle = math.radians(-45)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2

        def turn(px, py):
            return (cx + px * math.cos(angle) - py * math.sin(angle), cy + px * math.sin(angle) + py * math.cos(angle))

        width = max(3, round(s * .06))
        draw.polygon([turn(-s * .42, -s * .12), turn(s * .22, -s * .12), turn(s * .22, s * .12), turn(-s * .42, s * .12)],
                     outline=ink, width=width)
        draw.polygon([turn(s * .22, -s * .12), turn(s * .45, 0), turn(s * .22, s * .12)], fill=ink)
        draw.line([turn(-s * .26, -s * .12), turn(-s * .26, s * .12)], fill=ink, width=width)

    def _stage_card(self, canvas, box, view, index, state, grow=1.0):
        """One stage as a tall card: its number, name, icon and rule. state: done (dimmed, ticked), now (lit) or
        next."""
        x0, y0, x1, y1 = box
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        w, h = (x1 - x0) * grow, (y1 - y0) * grow
        x0, y0, x1, y1 = cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2
        layer = Image.new("RGBA", canvas.size)
        draw = ImageDraw.Draw(layer)
        ink = self._panel(draw, (round(x0), round(y0), round(x1), round(y1)))
        band = h * .2
        head_ink = ink
        if state == "now":
            draw.rectangle((x0, y0, x1, y0 + band), fill=GOLD)
            draw.rectangle((x0, y0, x1, y1), outline=GOLD, width=max(4, self.border * 2))
            head_ink = BLACK
        name = view["stages"][index].upper()
        draw.text((cx, y0 + band * .3), f"STAGE {index + 1}", font=_font(self.fs(22) * grow), fill=head_ink, anchor="mm")
        draw.text((cx, y0 + band * .68), name, font=_fit(name, self.fs(44) * grow, 12, w * .9)[0], fill=head_ink,
                  anchor="mm")
        font = _font(self.fs(26) * grow)
        lines = wrap_text(view["rules"][index], font, w * .82)
        icon = min(w * .42, (h - band) * .4)
        space = h * .1
        top = y0 + band + ((y1 - y0 - band) - (icon + space + font.size * 1.3 * len(lines))) / 2
        icon_box = (cx - icon / 2, top, cx + icon / 2, top + icon)
        if ICONS[index] == "pencil":
            self._pencil(draw, icon_box, ink)
        else:
            self._speech(layer, icon_box, ink, ICONS[index])
        draw = ImageDraw.Draw(layer)
        ty = icon_box[3] + space
        for line in lines:
            draw.text((cx, ty), line, font=font, fill=ink if state != "done" else _mid_ink(), anchor="mt")
            ty += font.size * 1.3
        if state == "done":
            fade = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
            ImageDraw.Draw(fade).rectangle((x0, y0, x1, y1), fill=(0, 0, 0, 120))
            layer.alpha_composite(fade)
            self._mark(ImageDraw.Draw(layer), cx, icon_box[1] + icon / 2, icon * .9, True)
        canvas.alpha_composite(layer)

    # ── the draft ─────────────────────────────────────────────────────────
    def _draw_draft(self, canvas, view, area):
        x0, y0, x1, y1 = area
        gap = round(self.fs(20))
        deck_w = round((x1 - x0) * .22)
        card_w = (x1 - x0 - deck_w - 3 * gap) / 3
        for index in range(3):
            left = round(x0 + index * (card_w + gap))
            self._stage_card(canvas, (left, y0, round(left + card_w), y1), view, index, "next")
        side = (x1 - deck_w, y0, x1, y1)
        draw = ImageDraw.Draw(canvas)
        ink = self._panel(draw, side)
        cx = (side[0] + side[2]) / 2
        draw.text((cx, y0 + self.fs(34)), "THE DECK", font=_font(self.fs(28)), fill=ink, anchor="mt")
        stack_w = round(deck_w * .46)
        stack_h = round(stack_w / CARD_ASPECT * .86)
        sy = y0 + self.fs(90)
        for k in range(4):
            offset = (3 - k) * round(self.fs(8))
            self._card(canvas, round(cx - stack_w / 2 + offset - self.fs(12)), sy + offset, stack_w, stack_h,
                       face_down=True)
        draw = ImageDraw.Draw(canvas)
        drafters = view.get("drafters") or []
        keep = view["keep"]
        y = sy + stack_h + self.fs(60)
        done = sum(entry["done"] for entry in drafters)
        draw.text((cx, y), str(done * keep), font=_font(self.fs(84)), fill=ink, anchor="mt")
        draw.text((cx, y + self.fs(96)), f"OF {len(drafters) * keep} CARDS", font=_font(self.fs(24)), fill=_mid_ink(),
                  anchor="mt")
        body = _font(self.fs(21))
        ty = y + self.fs(150)
        for line in wrap_text(f"{keep} from each player. Every stage plays the whole deck.", body, deck_w * .84):
            if ty + body.size > y1 - self.fs(10):
                break
            draw.text((cx, ty), line, font=body, fill=_mid_ink(), anchor="mt")
            ty += body.size * 1.3
        for name, filled, rect in self._ballot_layout([{"name": entry["name"], "voted": entry["done"]}
                                                       for entry in drafters]):
            if filled:
                self._token_chip(draw, rect, name, name)
            else:
                self._draw_waiting_token(draw, rect, name)

    # ── a turn ────────────────────────────────────────────────────────────
    def _split(self, area, share=.31):
        x0, y0, x1, y1 = area
        gap = round(self.fs(20))
        cut = x0 + round((x1 - x0) * share)
        return (x0, y0, cut, y1), (cut + gap, y0, x1, y1)

    def _draw_turn(self, canvas, view, area):
        left, right = self._split(area)
        self._clue_panel(canvas, view, left)
        self._got_cards(canvas, view, right, in_play=True, pop=self._pop(view), turning=self._turned(view))

    def _draw_sketch_turn(self, canvas, view, area):
        """The clue panel, the drawing as tall as the board, and a narrow column of the cards got."""
        x0, y0, x1, y1 = area
        gap = round(self.fs(20))
        side = min(y1 - y0, round((x1 - x0) * .52))
        rest = x1 - x0 - side - 2 * gap
        left = (x0, y0, x0 + round(rest * .56), y1)
        self._clue_panel(canvas, view, left)
        paper_x = left[2] + gap
        draw_paper(self, canvas, self.sketch, self._sketch_key(view), view.get("strokes"),
                   (paper_x, y0 + (y1 - y0 - side) // 2, side), self.now, live=True)
        column = (paper_x + side + gap, y0, x1, y1)
        self._got_cards(canvas, view, column, in_play=True, heading=f"GOT: {len(view['got'])}", head_px=22,
                        pop=self._pop(view), turning=self._turned(view), latest=True)

    def _clue_panel(self, canvas, view, box):
        """The clue giver, the cards left in this stage, then the latest guesses (newest at the bottom)."""
        draw = ImageDraw.Draw(canvas)
        ink = self._panel(draw, box)
        x0, y0, x1, y1 = box
        pad = round(self.fs(22))
        inner = x1 - x0 - 2 * pad
        verb = ("is describing", "gives one word", "is sketching")[view["stage"]]
        if view.get("giver"):
            self._fit_chip(draw, x0 + pad, y0 + pad + self.fs(30), view["giver"], self.fs(46), inner, centre=True)
        draw.text(((x0 + x1) / 2, y0 + pad + self.fs(76)), verb, font=_font(self.fs(26)), fill=ink, anchor="mt")
        y = y0 + pad + self.fs(126)
        draw.line((x0 + pad, y, x1 - pad, y), fill=(*ink[:3], 60), width=2)
        y += self.fs(18)
        card_w = round(self.fs(48))
        card_h = round(card_w * 1.4)
        for k in range(3):
            offset = (2 - k) * round(self.fs(5))
            draw.rectangle((x0 + pad + offset, y + offset, x0 + pad + offset + card_w, y + offset + card_h),
                           fill=(30, 30, 34, 255), outline=WHITE, width=max(2, self.border))
        left = str(view["left"])
        cx = x0 + pad + card_w + self.fs(34)
        scale = 1.0
        while scale > .5:
            count_font, note_font = _font(self.fs(52) * scale), _font(self.fs(20) * scale)
            end = cx + _width(count_font, left) + self.fs(14) * scale + _width(note_font, "THIS STAGE")
            if end <= x1 - pad:
                break
            scale -= .05
        draw.text((cx, y + card_h / 2 - self.fs(4)), left, font=count_font, fill=ink, anchor="lm")
        nx = cx + _width(count_font, left) + self.fs(14) * scale
        draw.text((nx, y + card_h / 2 - self.fs(4)), "LEFT IN\nTHIS STAGE", font=note_font, fill=_mid_ink(),
                  anchor="lm")
        y += card_h + self.fs(30)
        draw.line((x0 + pad, y, x1 - pad, y), fill=(*ink[:3], 60), width=2)
        y += self.fs(16)
        draw.text((x0 + pad, y), "GUESSES", font=_font(self.fs(20)), fill=_mid_ink(), anchor="lt")
        y += self.fs(40)
        self._feed(draw, view, (x0 + pad, y, x1 - pad, y1 - pad), ink)

    def _feed(self, draw, view, box, ink):
        """Each guess as the name and its mark on one line, the title under it in full (two lines at most): no
        guess is cut off; older ones drop off the top."""
        x0, y0, x1, y1 = box
        width = x1 - x0
        font = _font(self.fs(26))
        chip_row, line_h, gap = self.fs(36), self.fs(32), self.fs(16)
        entries = []
        for entry in view.get("feed") or ():
            kind = entry["kind"]
            text = {"skip": "Skipped", "missed": f"Just missed: {entry['title']}"}.get(
                kind, "Got it" if entry.get("hidden") else entry["title"] or "")
            lines = wrap_text(text, font, width)
            if len(lines) > 2:
                lines = lines[:1] + [_fit(" ".join(lines[1:]), font.size, font.size, width)[1]]
            entries.append((entry, lines, chip_row + line_h * len(lines) + gap))
        shown, room = [], y1 - y0
        for item in reversed(entries):
            if item[2] > room:
                break
            shown.insert(0, item)
            room -= item[2]
        if not entries:
            draw.text((x0, y0 + chip_row / 2), _fit("Guesses show up here", font.size, 10, width)[1], font=font,
                      fill=(*ink[:3], 120), anchor="lm")
            return
        y = y0
        for entry, lines, height in shown:
            mid = y + chip_row / 2
            kind = entry["kind"]
            self._fit_chip(draw, x0, mid, entry["name"], self.fs(24), width - self.fs(40))
            if kind in ("right", "wrong"):
                self._mark(draw, x1 - self.fs(13), mid, self.fs(26), kind == "right")
            fill = ink if kind == "right" else _mid_ink()
            for k, line in enumerate(lines):
                draw.text((x0, y + chip_row + self.fs(4) + k * line_h), line, font=font, fill=fill, anchor="lt")
            y += height

    def _got_cards(self, canvas, view, box, *, in_play=False, heading=None, head_px=24, pop=None, turning=None,
                   points=False, centre=False, latest=False):
        """The cards got this turn, sized to the room, each with its guesser's chip under it (one size for all);
        the card in play face down last. pop: a card just got, large over the others with who got it. turning: cards
        turning over in their place as their close-call window shuts (index -> 0 to 1). latest: in a narrow column,
        rather than shrink past reading, show only the latest cards got."""
        draw = ImageDraw.Draw(canvas)
        self._panel(draw, box)
        x0, y0, x1, y1 = box
        pad = round(self.fs(22))
        got = view.get("got") or []
        draw.text((x0 + pad, y0 + pad), heading or f"GOT THIS TURN: {len(got)}", font=_font(self.fs(head_px)),
                  fill=_mid_ink(), anchor="lt")
        top = y0 + pad + self.fs(48)
        slots = len(got) + (1 if in_play else 0)
        gap = round(self.fs(18))
        chip_h = self.fs(50)
        show_stage = points and len({entry["stage"] for entry in got}) > 1
        stage_h = self.fs(25) if show_stage else 0
        for _ in range(2):      # small cards get smaller name chips, which leaves the cards more room
            best = None
            for cols in range(1, 11):
                rows = max(1, math.ceil(max(slots, 3) / cols))
                by_width = (x1 - x0 - 2 * pad - (cols - 1) * gap) / cols
                by_height = ((y1 - pad - top - (rows - 1) * gap) / rows - chip_h - stage_h) * CARD_ASPECT
                size = min(by_width, by_height)
                if best is None or size > best[0]:
                    best = (size, cols)
            chip_h = max(self.fs(30), min(self.fs(50), round(best[0] * .4)))
        card_w, cols = max(8, round(best[0])), best[1]
        least = self.fs(LATEST_WIDTH)
        if latest and card_w < least:
            cols = max(1, int((x1 - x0 - 2 * pad + gap) // (least + gap)))
            card_w = min(least, round((x1 - x0 - 2 * pad - (cols - 1) * gap) / cols))
            rows = max(1, int((y1 - pad - top + gap) // (card_w / CARD_ASPECT + chip_h + gap)))
            shown = max(0, rows * cols - (1 if in_play else 0))
            got = got[len(got) - shown:] if shown else []
            slots = len(got) + (1 if in_play else 0)
        card_h = round(card_w / CARD_ASPECT)
        row_h = card_h + chip_h + stage_h
        total_w = cols * card_w + (cols - 1) * gap
        left = round(x0 + (x1 - x0 - total_w) / 2)
        if centre:
            used = math.ceil(slots / cols) if slots else 1
            top += max(0, (y1 - pad - top) - (used * row_h + (used - 1) * gap)) / 2
        name_px = min([self._chip_px(self._who(entry), self.fs(24), card_w + gap * .4) for entry in got]
                      or [self.fs(24)])
        first = len(view.get("got") or []) - len(got)       # (the column may show only the latest)
        for index in range(slots):
            row, col = divmod(index, cols)
            x = left + col * (card_w + gap)
            y = round(top + row * (row_h + gap))
            if y + card_h > y1:
                break
            if index < len(got):
                card = got[index]
                flip = (turning or {}).get(first + index)
                if card.get("hidden"):      # a close call could still get it: no answer till then
                    self._hidden_card(canvas, x, y, card_w, card_h, closes=card.get("closes"))
                elif flip is not None:      # its window's just shut: turning over (or about to)
                    self._turning(canvas, card, x, y, card_w, card_h, _smooth(flip))
                else:
                    self._card(canvas, x, y, card_w, card_h, card=card, caption=card["title"])
                    self.hitboxes.append(((x, y, x + card_w, y + card_h), card))
                d = ImageDraw.Draw(canvas)
                self._fit_chip(d, x - gap * .2, y + card_h + chip_h / 2, card["name"], name_px, card_w + gap * .4,
                               centre=True, label=self._who(card))
                if show_stage:
                    font, label = _fit(view["stages"][card["stage"]], self.fs(20), 8, card_w)
                    d.text((x + card_w / 2, y + row_h - stage_h / 2), label, font=font, fill=GOLD, anchor="mm")
                if points:
                    d.text((x + card_w - self.fs(6), y + self.fs(8)), "+1", font=_font(self.fs(30)), fill=WHITE,
                           anchor="rt", stroke_width=4, stroke_fill=BLACK)
            else:
                self._card(canvas, x, y, card_w, card_h, face_down=True, thick=True)
                d = ImageDraw.Draw(canvas)
                d.rectangle((x - 4, y - 4, x + card_w + 4, y + card_h + 4), outline=GOLD, width=4)
                d.text((x + card_w / 2, y + card_h + chip_h / 2), "IN PLAY", font=_font(self.fs(22)), fill=GOLD,
                       anchor="mm")
        everything = view.get("got") or []
        if pop is not None and pop[0] < len(everything):
            self._draw_pop(canvas, everything[pop[0]], box, pad, pop[1])

    def _draw_pop(self, canvas, card, box, pad, elapsed):
        """The card just got, as large as the panel allows over the dimmed others: "GOT IT!" above, who got it
        under."""
        x0, y0, x1, y1 = box
        shade = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        ImageDraw.Draw(shade).rectangle(box, fill=(0, 0, 0, 200))
        canvas.alpha_composite(shade)
        grow = min(1.0, .8 + .2 * elapsed / POP_GROW)
        word_h, chip_h = self.fs(64), self.fs(70)
        room_h = y1 - y0 - 2 * pad - word_h - chip_h
        bw = min(round(room_h * grow * CARD_ASPECT), x1 - x0 - 2 * pad)
        bh = round(bw / CARD_ASPECT)
        cx = (x0 + x1) / 2
        by = round(y0 + pad + word_h + (room_h - bh) / 2)
        bx = round(cx - bw / 2)
        if card.get("hidden"):
            self._hidden_card(canvas, bx, by, bw, bh, thick=True, closes=card.get("closes"))
        else:
            self._card(canvas, bx, by, bw, bh, card=card, caption=card["title"], thick=True)
        draw = ImageDraw.Draw(canvas)
        width = x1 - x0 - 2 * pad
        self._fit_chip(draw, x0 + pad, by + bh + chip_h / 2 + self.fs(4), card["name"], self.fs(42), width, centre=True,
                       label=self._who(card))
        font, text = _fit("GOT IT!", self.fs(52), 10, width)
        draw.text((cx, by - self.fs(10)), text, font=font, fill=GOLD, anchor="mb", stroke_width=6, stroke_fill=BLACK)

    def _draw_strip(self, canvas, view):
        """The guessers' tokens, filled once they've got a card this turn."""
        draw = ImageDraw.Draw(canvas)
        ballots = [{"name": player["name"], "voted": player["got"] > 0} for player in view.get("players") or ()]
        for name, done, rect in self._team_ballot_layout(draw, view, ballots):
            if done:
                self._token_chip(draw, rect, name, name)
            else:
                self._draw_waiting_token(draw, rect, name)

    # ── a new stage ───────────────────────────────────────────────────────
    def _draw_stage_change(self, canvas, view, area, since):
        """The stage cards: the one just finished ticked off, the new one lit and growing; the clue giver carries on."""
        now = view["stage"]
        lit = since >= STAGE_LIGHT
        grow = 1 + .04 * min(1.0, max(0.0, since - STAGE_LIGHT) / STAGE_GROW)
        states = []
        for index in range(3):
            if index < now - 1 or (index == now - 1 and lit):
                states.append("done")
            elif index == now - 1 or (index == now and lit):
                states.append("now")
            else:
                states.append("next")
        self._stage_cards(canvas, view, area, states, (now, grow) if lit else None)
        self._giver_line(canvas, view, f"CARRIES ON · {view.get('carry') or 0} SECONDS", "CARRIES ON")

    def _stage_cards(self, canvas, view, area, states, grow=None):
        """The three stage cards side by side; states[i] is each one's state, grow (index, size) one's size."""
        x0, y0, x1, y1 = area
        gap = round(self.fs(30))
        card_w = (x1 - x0 - 2 * gap) / 3
        inset = round(self.fs(14))
        for index in range(3):
            box = (round(x0 + index * (card_w + gap)), y0 + inset, round(x0 + index * (card_w + gap) + card_w),
                   y1 - inset)
            self._stage_card(canvas, box, view, index, states[index], grow[1] if grow and grow[0] == index else 1.0)

    def _giver_line(self, canvas, view, text, short):
        """Under the board: the clue giver's chip and what's next for them (short, when the line doesn't fit)."""
        if not self.strip or not view.get("giver"):
            return
        draw = ImageDraw.Draw(canvas)
        sx0, sy0, sx1, sy1 = self.strip
        px = max(10, min(self.fs(44), round((sy1 - sy0) * .62)))
        chip_font, font = _font(px), _font(round(px * .9))
        chip_w = round(_width(chip_font, view["giver"])) + 2 * round(px * .45)
        total = chip_w + self.fs(18) + _width(font, text)
        if total > sx1 - sx0:
            text = short
            total = chip_w + self.fs(18) + _width(font, text)
        start = (sx0 + sx1) / 2 - total / 2
        mid = (sy0 + sy1) / 2
        self._name_chip(draw, round(start), mid, view["giver"], chip_font, width=sx1 - sx0)
        draw.text((start + chip_w + self.fs(18), mid), text, font=font, fill=WHITE, anchor="lm",
                  stroke_width=max(2, px // 11), stroke_fill=BLACK)

    # ── the countdown before a turn ───────────────────────────────────────
    def _draw_ready(self, canvas, view, area):
        """The stage cards, the one in play lit (those before it ticked off), and the clue giver counting down."""
        now = view["stage"]
        self._stage_cards(canvas, view, area, ["done" if index < now else "now" if index == now else "next"
                                               for index in range(3)])
        seconds = self._countdown(view) or 0
        verb = ("DESCRIBES", "GIVES ONE WORD", "SKETCHES")[now]
        self._giver_line(canvas, view, f"{verb} · STARTS IN {seconds}", f"STARTS IN {seconds}")

    # ── the turn's summary ────────────────────────────────────────────────
    def _draw_summary(self, canvas, view, area):
        left, right = self._split(area, .7)
        if view["got"]:
            self._got_cards(canvas, view, left, heading="THIS TURN", points=True, centre=True)
        else:
            draw = ImageDraw.Draw(canvas)
            ink = self._panel(draw, left)
            draw.text(((left[0] + left[2]) / 2, (left[1] + left[3]) / 2), "NO CARDS GOT THIS TURN",
                      font=_fit("NO CARDS GOT THIS TURN", self.fs(34), 10, (left[2] - left[0]) * .9)[0],
                      fill=(*ink[:3], 170), anchor="mm")
        draw = ImageDraw.Draw(canvas)
        ink = self._panel(draw, right)
        x0, y0, x1, y1 = right
        pad = round(self.fs(22))
        draw.text((x0 + pad, y0 + pad), "POINTS", font=_font(self.fs(24)), fill=_mid_ink(), anchor="lt")
        entries = view.get("points") or []
        note_h = self.fs(50)
        y = y0 + pad + self.fs(70)
        room = y1 - pad - note_h - y + self.fs(38)
        row_h = min(self.fs(76), room / max(1, len(entries) + .35))
        for entry in entries:
            extra = row_h * .35 if entry["giver"] else 0
            if y + row_h / 2 > y1 - pad - note_h:
                break
            gained = f"+{entry['points']}"
            gained_w = _width(_font(self.fs(38)), gained)
            px = min(self.fs(30), row_h * .5)
            self._fit_chip(draw, x0 + pad, y, entry["name"], px, x1 - x0 - 3 * pad - gained_w)
            draw.text((x1 - pad, y), gained, font=_font(min(self.fs(38), row_h * .62)), fill=ink, anchor="rm")
            if entry["giver"]:
                draw.text((x0 + pad, y + px * .7), "CLUE GIVER", font=_font(min(self.fs(18), row_h * .3)),
                          fill=_mid_ink(), anchor="lt")
            y += row_h + extra
        if not view.get("points"):
            draw.text((x0 + pad, y), "No points this turn", font=_font(self.fs(24)), fill=_mid_ink(), anchor="lm")
        note = "THE DECK IS DONE" if view.get("done") else (
            f"NEXT: {view['next_giver'].upper()}" if view.get("next_giver") else "")
        if note:
            font, text = _fit(note, self.fs(24), 10, x1 - x0 - 2 * pad)
            draw.text((x0 + pad, y1 - pad), text, font=font, fill=ink, anchor="lb")
