"""Not This Year's board on the mpv window. Three stories at once: the anime up now and the chips piling on it (the
spotlight, at the left), everyone's collection (a row each, at the right), and the year ruler along the bottom, the
deduction board: every year in the deck's window with its cost, filled in as anime are taken.

The spotlight is the cover in a card frame with its title under it, over a sealed year plate, "? ? ? ?", with the chips on it beside it, piled in stacks. From five chips the card starts to glow, hotter as the
pile grows. A collection shows each run as a stack: its oldest card in front with its year on a white strip down its
right edge, each later year a card tucked behind showing only its own grey strip, so the years cascade. Every stack
carries its cost on a gold badge: the only numbers there are until the count.

A pass flies a chip from the passer's row to the pile with a clink a step higher each time, and stamps PASS across
their row (the pass was once called "not this year", which players read as a claim about the year). A take sweeps the pile to the taker, rolls the year in digit by digit, drops the title in under the
cover and lights the year on the ruler; then the card flies to its place in their collection, with a RUN! burst
when it joins a run, or a thud, heavier the dearer the year, when it lands alone. The info popup rises into the room
kept for it at the bottom once the year has landed. At the end, the years set aside flip into the ruler, then
everyone's chips come out, from the highest score down to the winner, each row adding up: cards − chips = score.

With Show the years on (to learn the rules), the plate and the value badge show the year and cost while the anime is
up, its slot on the ruler is outlined, and a take has nothing to roll in: the card flies straight after the grab.
"""

import math

from PIL import Image, ImageDraw, ImageFilter

from _app_scripts.queue_round import party_lobby
from _app_scripts.queue_round.not_this_year_deck import YEARS, cost
from _app_scripts.queue_round.not_this_year_game import COUNT_EACH, OPEN_YEAR_AT, OUT_TIME, YEAR_AT, year_at
from _app_scripts.queue_round.party_stage import (
    CAPTION_RATIO, IMAGE_ASPECT, MUTED, RECAP_DONE, WHITE, PartyStage, _fit, _font, _for_text, _mid_ink,
    _panel_colors, _smooth, _width,
)


HEADER = "Not This Year"
INFO = "Not This Year Info"
TURN = "Not This Year Turn"
STRIP_SHARE = 0.17      # of the screen's height kept free at the bottom: the label, and the info popup on a take
DEAL_IN = 0.4           # a new anime sliding into the spotlight
STARTER_IN = 0.3        # a new deck's "NAME STARTS" popping in
FLIGHT = 0.45           # a passed chip flying to the pile
STAMP_TIME = 1.2        # PASS on the passer's row, fading at the end
GRAB_END = 0.6          # a take: the pile sweeps to the taker...
ROLL_AT = 0.6           # ...the year rolls in...
DIGIT_AT = tuple(round(YEAR_AT - .3 * step, 2) for step in (3, 2, 1, 0))     # ...each digit landing in turn, the last at
                        # YEAR_AT: the year is out, the title drops in, the ruler lights, the popup rises
FLY_AT = 2.1            # the card flies to its place in the taker's collection...
LANDED = 2.6            # ...and lands: RUN! or a thud
OPEN_FLY_AT = 0.7       # with the years shown, nothing rolls in: the card flies as the pile's swept up...
OPEN_LANDED = 1.2       # ...and lands
BURST_TIME = 0.35       # RUN! pops in...
BURST_WIDE = 1.6        # the burst's width to its height
BURST_HOLD = 1.6        # ...stays this long after it lands, then fades over BURST_FADE
BURST_FADE = 0.3
OUT_EACH = 0.18         # the count: the years set aside flip in one after another
HEAT_FROM = 5           # chips before the spotlight starts to glow
CLINK_STEPS = 12        # clink_1 to clink_12: each pass a step higher, the top one for the rest
GRAB_STEPS = 12         # grab_1 to grab_12: the pile swept up (and each player's chips counted out)
THUD_STEPS = 3          # thud_1 to thud_3: a lone card landing, heavier the dearer its year
GOLD = (240, 188, 52, 255)
GOLD_DARK = (150, 100, 18, 255)
GOLD_LIGHT = (255, 226, 130, 255)
BADGE_GOLD = (255, 214, 60, 255)
BLACK = (0, 0, 0, 255)
STRIP_GREY = (52, 52, 58, 255)
TUCKED = (20, 20, 24, 255)
WIDE_ROWS = 8           # more players than this: the collections take two columns


def points_text(points):
    return f"{points} PT" if points == 1 else f"{points} PTS"


def chips_text(chips):
    return f"{chips} CHIP" if chips == 1 else f"{chips} CHIPS"


def badge_border(height):
    """A value badge's gold border, in proportion to its height, so every badge (the spotlight's, the collections',
    the ruler's) looks the same at any size."""
    return max(2, round(height * .11))


def thud_weight(cost, lowest, years):
    """How heavy a lone card lands: 1 for the cheap third of the years, 3 for the dearest."""
    return min(THUD_STEPS, 1 + (cost - lowest) * THUD_STEPS // years)


def beats(view):
    """A take's beats: (when the year starts rolling in, when it's out, when the card flies, when it lands). With the
    years shown there's nothing to roll in (None)."""
    if view.get("open_years"):
        return None, OPEN_YEAR_AT, OPEN_FLY_AT, OPEN_LANDED
    return ROLL_AT, YEAR_AT, FLY_AT, LANDED


def rules_lines(view):
    first = view["first_year"]
    last = first + view["years"] - 1
    shown = view.get("open_years")
    return (
        f"Each card is an anime, and its number is **the year it aired**: {first} costs **{view['lowest']}**, "
        f"{last} costs **{view['lowest'] + view['years'] - 1}**. "
        + ("**The years are shown** while each anime is up, to learn the rules. The full game hides them until "
           "someone takes it." if shown else "The year stays hidden until someone takes it."),
        "On your turn, **take it** (the anime and every chip on it) or **pay a chip to pass** it on. "
        "With no chips, you have to take it.",
        f"The first turn on each anime gets **{view['scoring']['first_turn_extra']} extra seconds**.",
        "Whoever takes it turns up the next one." if shown
        else "Whoever takes it sees its year with everyone, and turns up the next one.",
        "**A run of years in a row costs only its oldest.** "
        f"{view['set_aside']} years are set aside unseen, so a run can have a gap nobody can fill.",
    )


def scoring_lines(view):
    points = view["scoring"]["points"]
    return (
        "**Your score:** each run's oldest card added up, minus your chips. **Lowest wins.**",
        "Chips are secret until the count. "
        + ("While the years are shown, each player's page keeps their score so far." if view.get("open_years")
           else "No running totals: keep track yourself, as at the table."),
        f"**Each deck:** first place +{points_text(points)}, last place nothing, and the places between evenly "
        "spread, to the nearest point. Ties share their places' points, rounded down.",
    )


def info_text(view, join_url="", since=0.0):
    phase = view["phase"]
    if view["paused"] and phase not in ("finished", "lobby"):
        return "PAUSED"
    missing = view["min_players"] - view["active_players"]
    need = f"NEED {missing} MORE PLAYER{'S' if missing > 1 else ''}" if missing > 0 else None
    if phase == "lobby":
        if view.get("status"):
            return view["status"].rstrip(".").upper()
        return f"JOIN: {join_url}" if join_url else need or "JOIN ON THE PLAYER PAGE"
    if phase == "waiting":
        return need or "NEXT DECK SOON"
    if phase == "deal":
        chips = chips_text(view["chips_each"])
        if view.get("years_hidden_now"):
            return f"{chips} EACH · A YEAR NOW SHOWS ONLY WHEN IT'S TAKEN"
        return f"{chips} EACH · " + ("EACH YEAR SHOWS WHILE IT'S UP" if view.get("open_years") else "CHIPS ARE SECRET")
    if phase == "turn":
        away = next((row for row in view["players"] if row["turn"] and row["away"]), None)
        if away:
            return f"{away['name'].upper()} IS AWAY: PASSES WHILE THEY HAVE CHIPS"
        return "TAKE IT, OR PAY A CHIP TO PASS"
    if phase == "reveal":
        if since >= year_at(view.get("open_years")):
            return None         # the info popup has this space
        last = view.get("last") or {}
        chips = last.get("chips", 0)
        return f"+{chips_text(chips)} FOR {last.get('name', '').upper()}" if chips else "NO CHIPS ON IT"
    if phase in ("count", "recap"):
        if view.get("last_turn"):
            return "FINAL STANDINGS NEXT"
        return "LOWEST SCORE WINS" if phase == "count" else "NEXT DECK SOON"
    return None


def header_text(view, since=0.0):
    phase = view["phase"]
    if phase == "turn" and view.get("turn_player"):
        return f"{view['turn_player'].upper()}'S TURN"
    if phase == "reveal":
        last = view.get("last") or {}
        taker = last.get("name", "").upper()
        took = f"{taker} TAKES {last['year']}" if view.get("open_years") and last.get("year") else f"{taker} TAKES IT"
        if since >= YEAR_AT and last.get("year") and not view.get("open_years"):
            return f"{last['year']}!"
        return f"TIME'S UP: {took}" if last.get("auto") else took
    if phase == "deal":
        if view.get("years_hidden_now"):
            return "YEARS HIDDEN NOW"
        return "YEARS SHOWN" if view.get("open_years") else "GET READY"
    return {"lobby": "NOT THIS YEAR", "waiting": "NEXT DECK", "count": "THE COUNT", "recap": "STANDINGS",
            "finished": "FINAL STANDINGS"}.get(phase, "NOT THIS YEAR")


class Stage(PartyStage):
    HEADER, INFO, TURN = HEADER, INFO, TURN
    CLOCKED_PHASES = ("deal", "turn", "reveal", "count", "recap")
    SOUNDS = ("card_up", "tick_3", "tick_2", "tick_1", "year_roll", "run", "tada",
              *(f"clink_{step}" for step in range(1, CLINK_STEPS + 1)),
              *(f"grab_{step}" for step in range(1, GRAB_STEPS + 1)),
              *(f"thud_{step}" for step in range(1, THUD_STEPS + 1)))

    def __init__(self, player):
        super().__init__(player)
        self.now = 0.0          # the frame's time, for the labels' timing (set as each frame renders)

    def render(self, view, now, revision):
        self.now = now
        super().render(view, now, revision)

    def _since(self):
        return self.now - self.scene_start

    def header_text(self, view):
        return header_text(view, self._since())

    def info_text(self, view):
        return info_text(view, self.join_url, self._since())

    def _scene(self, view):
        return view["turn"], view["phase"], view.get("deal")

    def _reserved_bottom(self, view, h):
        # Kept through the whole deck, so the board never jumps when the label gives way to the info popup.
        return round(h * STRIP_SHARE) if view["phase"] in ("deal", "turn", "reveal", "count") else 0

    def _cover_cards(self, view):
        cards = [card for card in (view.get("current"), view.get("upcoming")) if card]
        last = view.get("last") or {}
        if last.get("card"):
            cards.append(last["card"])
        for row in view.get("players") or ():
            cards += row.get("cards") or []
        cards += [card for card in view.get("out") or () if isinstance(card, dict)]
        samples = view.get("rules_samples") or {}
        cards += [card for card in (samples.get("hidden"), *samples.get("run", ())) if card]
        return cards

    def _animation(self, view, since):
        phase = view["phase"]
        if phase == "deal":
            return int(since * 20) if since < STARTER_IN + .05 else -1
        if phase == "turn":
            ticking = self._ticking(view)
            return (int(since * 20) if since < STAMP_TIME else -1), ticking
        if phase == "reveal":
            landed = beats(view)[3]
            fading = 0 <= since - landed - BURST_HOLD < BURST_FADE + .05    # (RUN! fading out)
            return int(since * 20) if since < landed + BURST_TIME or fading else -1
        if phase == "count":
            count = len(view.get("order") or ())
            # Each player's chips, then the places and points (count + 1): each animates for a moment.
            moving = since < OUT_TIME or any(0 <= since - self._chips_at(index) < .4 for index in range(count + 1))
            return int(since * 20) if moving else -1, self._counted(view, since)
        if phase == "recap":
            return int(since * 15) if since < RECAP_DONE else -1
        return ()

    @staticmethod
    def _ticking(view):
        """The turn's last three seconds: 3, 2, 1, else None."""
        if view["phase"] != "turn" or view["paused"] or view["remaining"] is None or (view.get("timer_duration") or 0) <= 3:
            return None
        seconds = math.ceil(view["remaining"])
        return seconds if 1 <= seconds <= 3 else None

    @staticmethod
    def _chips_at(index):
        """When the count's index-th player (the highest score first) shows their chips."""
        return OUT_TIME + index * COUNT_EACH

    def _counted(self, view, since):
        return sum(since >= self._chips_at(index) for index in range(len(view.get("order") or ())))

    # ── frame ─────────────────────────────────────────────────────────────
    def _draw(self, canvas, view, area, since):
        phase = view["phase"]
        self.frame_sound = self._sound(view, since)
        if phase in ("lobby", "waiting"):
            self.RULES, self.SCORING = rules_lines(view), scoring_lines(view)
            self._draw_lobby(canvas, view, area)
            return
        if phase in ("recap", "finished"):
            self._draw_table(canvas, view, area, since if phase == "recap" else RECAP_DONE)
            return
        spot, rows, ruler = self._layout(area)
        held = self._held(view, since)
        if phase == "count":
            if len(view.get("players") or ()) > WIDE_ROWS:
                # Two columns of rows need the whole width for names, cards and sums: the years set aside show
                # only on the ruler, flipping to OUT.
                rows = (spot[0], rows[1], rows[2], rows[3])
            else:
                self._draw_set_aside(canvas, view, spot, since)
            self._draw_rows(canvas, view, rows, held, since, finale=True)
            self._draw_ruler(canvas, view, ruler, held, out=self._out_years(view, since))
            return
        positions = self._draw_rows(canvas, view, rows, held, since)
        self._draw_ruler(canvas, view, ruler, held, lit=self._lit(view, since))
        spots = self._draw_spotlight(canvas, view, spot, since)
        if phase == "turn":
            self._draw_pass(canvas, view, positions, spots, since)
        elif phase == "reveal":
            self._draw_take(canvas, view, positions, spots, since)
        elif phase == "deal" and view.get("starter"):
            self._draw_starter(canvas, view["starter"], area, since)

    def _draw_starter(self, canvas, name, area, since):
        """A new deck: who starts it, popping in over the board."""
        appear = _smooth(min(1.0, since / STARTER_IN))
        if appear <= 0:
            return
        x0, y0, x1, y1 = area
        scale = .8 + .2 * appear
        px = round(self.fs(64) * scale)
        font = _font(px)
        pad = round(px * .5)
        chip_pad = round(px * .45)
        name = _fit(name, px, px, (x1 - x0) * .62)[1]
        chip_w = round(_width(_for_text(font, name), name)) + 2 * chip_pad
        word = "STARTS"
        gap = round(px * .4)
        width = chip_w + gap + round(_width(font, word)) + 2 * pad
        height = round(px * 1.24) + 2 * pad
        cx, cy = (x0 + x1) / 2, y0 + (y1 - y0) * .42
        box = (round(cx - width / 2), round(cy - height / 2), round(cx + width / 2), round(cy + height / 2))
        layer = Image.new("RGBA", canvas.size)
        draw = ImageDraw.Draw(layer)
        draw.rectangle((box[0] - 3, box[1] - 3, box[2] + 3, box[3] + 3), fill=(0, 0, 0, 255))
        panel = Image.new("RGBA", canvas.size)
        ink = self._panel(ImageDraw.Draw(panel), box)      # (the panel colour is see-through: solid black under it)
        layer.alpha_composite(panel)
        draw = ImageDraw.Draw(layer)
        self._name_chip(draw, box[0] + pad, cy, name, font)
        draw.text((box[0] + pad + chip_w + gap, cy), word, font=font, fill=ink, anchor="lm")
        if appear < 1:
            layer.putalpha(layer.getchannel("A").point(lambda a: round(a * appear)))
        canvas.alpha_composite(layer)

    def _sound(self, view, since):
        """A new anime: a pop. A pass: a chip's clink, a step higher for each on the pile. The turn's last three
        seconds tick. A take: the pile swept up, the year rolling in, then a run's link and bells, or a thud for a lone
        card. The count: each player's chips counted out, then a bright chord for the winner."""
        phase = view["phase"]
        if phase == "deal":
            return "card_up", 0
        if phase == "turn":
            ticking = self._ticking(view)
            if ticking:
                return f"tick_{ticking}", ticking
            last = view.get("last") or {}
            if last.get("kind") == "pass" and view.get("passes"):
                return f"clink_{min(view['pile'], CLINK_STEPS)}", 0
            return "card_up", 0
        if phase == "reveal":
            last = view.get("last") or {}
            roll_at, _year_at, _fly_at, landed = beats(view)
            if since < (roll_at if roll_at is not None else landed):
                return (f"grab_{min(last.get('chips', 0), GRAB_STEPS)}", 0) if last.get("chips") else None
            if since < landed:
                return "year_roll", 1
            if last.get("joined"):
                return "run", 2
            return f"thud_{thud_weight(last.get('cost', 0), view['lowest'], view['years'])}", 2
        if phase == "count":
            order = view.get("order") or []
            counted = self._counted(view, since)
            if counted >= len(order) and since >= self._chips_at(len(order)):
                return "tada", 99
            if counted:
                row = self._row(view, order[counted - 1])
                chips = (row or {}).get("result", {}).get("chips", 0)
                return (f"grab_{min(chips, GRAB_STEPS)}", counted) if chips else None
            return "card_up", 0
        return None

    # ── layout ────────────────────────────────────────────────────────────
    def _layout(self, area):
        """The spotlight at the left, the collections at the right, the year ruler along the bottom."""
        x0, y0, x1, y1 = area
        gap = round(self.fs(16))
        ruler_h = min(self._ruler_metrics(x1 - x0, YEARS)["height"], round((y1 - y0) * .28))
        ruler = (x0, y1 - ruler_h, x1, y1)
        spot_w = round((x1 - x0) * .34)
        spot = (x0, y0, x0 + spot_w, ruler[1] - gap)
        rows = (spot[2] + gap, y0, x1, ruler[1] - gap)
        return spot, rows, ruler

    @staticmethod
    def _row(view, name):
        return next((row for row in view.get("players") or () if row["name"] == name), None)

    def _held(self, view, since):
        """Each player's cards as the screen shows them now: on a take, the new card joins its row once it lands."""
        last = view.get("last") or {}
        held = {}
        for row in view.get("players") or ():
            cards = row.get("cards") or []
            if (view["phase"] == "reveal" and last.get("kind") == "take" and row["name"] == last.get("name")
                    and since < beats(view)[3]):
                cards = [card for card in cards if card["year"] != last.get("year")]
            held[row["name"]] = cards
        return held

    def _lit(self, view, since):
        """The ruler's outlined year: on a take, once its year is out, in the taker's colour; with the years shown,
        the anime up now's (white), so everyone sees where it would go."""
        last = view.get("last") or {}
        if view["phase"] == "reveal" and since >= beats(view)[1]:
            return last.get("year"), last.get("name")
        current = view.get("current") or {}
        if view["phase"] == "turn" and view.get("open_years") and current.get("year"):
            return current["year"], None
        return None

    def _out_years(self, view, since):
        """The years set aside shown so far in the count, each flipping in after the one before."""
        cards = [card for card in view.get("out") or () if isinstance(card, dict)]
        cards.sort(key=lambda card: card["year"])
        return {card["year"]: card for index, card in enumerate(cards) if since >= index * OUT_EACH}

    # ── pieces ────────────────────────────────────────────────────────────
    def _shade(self, canvas, box, fill, outline=None, width=0):
        """A see-through rectangle, blended over what's there (drawing alone replaces the pixels)."""
        x0, y0, x1, y1 = (round(value) for value in box)
        layer = Image.new("RGBA", (max(1, x1 - x0), max(1, y1 - y0)))
        ImageDraw.Draw(layer).rectangle((0, 0, layer.width - 1, layer.height - 1), fill=fill, outline=outline,
                                        width=width)
        canvas.alpha_composite(layer, (x0, y0))

    @staticmethod
    def _coin(draw, cx, cy, r, alpha=255):
        """A chip seen from a low angle: a gold disc with a dark rim, so it reads on any panel colour."""
        ry = r * .42
        fade = alpha / 255
        rim = (*GOLD_DARK[:3], round(255 * fade))
        draw.ellipse((cx - r, cy - ry + r * .18, cx + r, cy + ry + r * .18), fill=rim)
        draw.ellipse((cx - r, cy - ry, cx + r, cy + ry), fill=(*GOLD[:3], round(255 * fade)), outline=rim,
                     width=max(1, round(r * .08)))
        draw.ellipse((cx - r * .62, cy - ry * .62, cx + r * .62, cy + ry * .62),
                     outline=(*GOLD_LIGHT[:3], round(220 * fade)), width=max(1, round(r * .07)))

    def _pile(self, canvas, cx, bottom, count, r):
        """The chips on the anime, in stacks of five, the stacks in rows of three."""
        draw = ImageDraw.Draw(canvas)
        step = r * .3
        stacks = max(1, math.ceil(count / 5))
        across = min(stacks, 3)
        for stack in range(stacks):
            row, column = divmod(stack, across)
            x = cx + (column - (across - 1) / 2) * r * 2.15 + (r * 1.05 if row % 2 else 0)
            base = bottom - row * r * 1.25
            for index in range(min(5, count - stack * 5)):
                self._coin(draw, x, base - index * step, r)

    @staticmethod
    def _glow(canvas, box, heat, clip):
        """The spotlight warming up as the pile grows, kept inside its panel."""
        if heat <= 0:
            return
        x0, y0, x1, y1 = (round(value) for value in clip)
        layer = Image.new("RGBA", (x1 - x0, y1 - y0))
        draw = ImageDraw.Draw(layer)
        bx0, by0, bx1, by1 = (value - offset for value, offset in zip(box, (x0, y0, x0, y0)))
        for index in range(6):
            grow = 14 + index * 12
            alpha = round(heat * (170 - index * 22))
            draw.rounded_rectangle((bx0 - grow, by0 - grow, bx1 + grow, by1 + grow), radius=grow,
                                   fill=(255, 140 + index * 12, 40, max(0, alpha)))
        canvas.alpha_composite(layer.filter(ImageFilter.GaussianBlur(22)), (x0, y0))

    def _plate(self, canvas, box, year, landed, rolling=None, roll_at=0.0, done=False):
        """The year under the card: four windows. landed digits show; the next one rolls; the rest are ?."""
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = box
        edge = BADGE_GOLD if done else (255, 255, 255, 230)
        draw.rectangle(box, fill=BLACK, outline=edge, width=self.border * (2 if done else 1))
        pad = round((y1 - y0) * .14)
        cell = ((x1 - x0) - 5 * pad) / 4
        font = _font(round((y1 - y0) * .62))
        digits = str(year) if year else ""
        for index in range(4):
            cx0 = x0 + pad + index * (cell + pad)
            cell_box = (round(cx0), y0 + pad, round(cx0 + cell), y1 - pad)
            draw.rectangle(cell_box, fill=(28, 28, 32, 255))
            mid = ((cell_box[0] + cell_box[2]) / 2, (cell_box[1] + cell_box[3]) / 2)
            if index < landed and digits:
                draw.text(mid, digits[index], font=font, fill=WHITE, anchor="mm")
            elif index == rolling and digits:
                self._rolling_digit(canvas, cell_box, font, roll_at)
            else:
                draw.text(mid, "?", font=font, fill=(255, 255, 255, 110), anchor="mm")

    @staticmethod
    def _rolling_digit(canvas, box, font, at):
        """Digits streaking down through a window, like an odometer between numbers."""
        width, height = box[2] - box[0], box[3] - box[1]
        strip = Image.new("RGBA", (max(1, width), max(1, height)))
        draw = ImageDraw.Draw(strip)
        shift = (at * 9) % 1
        digit = int(at * 9) % 10
        for offset, value in ((-1, digit + 1), (0, digit)):
            y = height / 2 + (offset + shift) * height
            draw.text((width / 2, y), str(value % 10), font=font, fill=(255, 255, 255, 200), anchor="mm")
        canvas.alpha_composite(strip, (box[0], box[1]))

    def _stamp(self, canvas, text, center, fill, ink, px, angle=-7, alpha=1.0):
        """A label pressed on at an angle, on its own colour with a white edge."""
        font = _font(px, text)
        pad = round(px * .35)
        layer = Image.new("RGBA", (round(_width(font, text)) + 2 * pad + 8, round(px * 1.5) + 8))
        draw = ImageDraw.Draw(layer)
        draw.rectangle((4, 4, layer.width - 5, layer.height - 5), fill=(*fill[:3], 235), outline=WHITE,
                       width=max(3, px // 12))
        draw.text((layer.width / 2, layer.height / 2), text, font=font, fill=ink, anchor="mm")
        layer = layer.rotate(angle, expand=True, resample=Image.Resampling.BICUBIC)
        if alpha < 1:
            layer.putalpha(layer.getchannel("A").point(lambda a: round(a * alpha)))
        canvas.alpha_composite(layer, (round(center[0] - layer.width / 2), round(center[1] - layer.height / 2)))

    def _burst(self, canvas, center, radius, text, sub, appear=1.0, alpha=1.0):
        """A starburst for a run, with its years."""
        if alpha <= 0:
            return
        radius *= .6 + .4 * _smooth(appear)
        cx, cy = center
        size = round(radius * 3.2)
        layer = Image.new("RGBA", (size, size))
        draw = ImageDraw.Draw(layer)
        mid = size / 2
        points = []
        for index in range(32):
            r = radius * (1 if index % 2 == 0 else .72)
            angle = math.pi * index / 16
            points.append((mid + r * math.cos(angle) * BURST_WIDE, mid + r * math.sin(angle)))
        draw.polygon(points, fill=(255, 214, 60, 245), outline=BLACK, width=max(3, self.border))
        draw.text((mid, mid - radius * .2), text, font=_font(round(radius * .56)), fill=BLACK, anchor="mm")
        draw.text((mid, mid + radius * .34), sub, font=_font(round(radius * .3)), fill=BLACK, anchor="mm")
        if alpha < 1:
            layer.putalpha(layer.getchannel("A").point(lambda value: round(value * alpha)))
        canvas.alpha_composite(layer, (round(cx - mid), round(cy - mid)))

    def _flight(self, canvas, start, end, at, r, trail=3, lift=None):
        """A chip arcing from start to end (at runs 0 to 1), with a fading trail."""
        draw = ImageDraw.Draw(canvas)
        lift = self.fs(70) if lift is None else lift
        for index in range(trail, -1, -1):
            t = max(0.0, min(1.0, at - index * .09))
            x = start[0] + (end[0] - start[0]) * t
            y = start[1] + (end[1] - start[1]) * t - math.sin(t * math.pi) * lift
            self._coin(draw, x, y, r, alpha=255 if index == 0 else max(0, 70 - index * 15))

    def _run_stack(self, canvas, x, y, h, cards, first, lowest):
        """A run as a stack: the oldest card in front with its cost, each later year a card tucked behind it showing
        only a strip on the right with its year sideways, so the years cascade. Returns its width."""
        x, y, h = round(x), round(y), round(h)
        draw = ImageDraw.Draw(canvas)
        art_w = round(h * IMAGE_ASPECT)
        strip = round(h * .3)
        year_font = _font(max(8, round(strip * .74)))
        for index in range(len(cards) - 1, -1, -1):     # the deepest first, the front card last
            card = cards[index]
            left = x + index * strip
            front = index == 0
            if front:
                self._card(canvas, left, y, art_w, h, card=card)
                self.hitboxes.append(((left, y, left + art_w, y + h), card))
            else:
                draw.rectangle((left, y, left + art_w, y + h - 1), fill=TUCKED)
            sx0 = left + art_w - self.border
            fill, ink = ((255, 255, 255, 255), BLACK) if front else (STRIP_GREY, (255, 255, 255, 235))
            draw.rectangle((sx0, y, sx0 + strip, y + h - 1), fill=fill, outline=(255, 255, 255, 230), width=self.border)
            label = Image.new("RGBA", (h, strip))
            ImageDraw.Draw(label).text((h / 2, strip / 2), str(card["year"]), font=year_font, fill=ink, anchor="mm")
            label = label.rotate(90, expand=True)
            canvas.alpha_composite(label, (round(sx0 + (strip - label.width) / 2), y))
        self._cost_badge(canvas, x, y, h, cards[0]["year"] - first + lowest)
        return art_w + len(cards) * strip

    @staticmethod
    def _spot_height(width, border):
        """The spotlight card's height for its width: the cover's own shape, plus the title's caption band."""
        return round((width - 2 * border) / IMAGE_ASPECT) + 2 * border + round(width * CAPTION_RATIO)

    @staticmethod
    def _spot_width(height, border):
        """The widest spotlight card that fits this height (see _spot_height)."""
        return max(8, round((height - 2 * border + 2 * border / IMAGE_ASPECT) / (1 / IMAGE_ASPECT + CAPTION_RATIO)))

    def _cost_badge(self, canvas, x, y, h, value):
        """Gold card value at the upper-left corner, with room for a question mark or a two-digit value."""
        draw = ImageDraw.Draw(canvas)
        text = str(value)
        badge_font = _font(max(9, round(h * .34)))
        bw = max(round(h * .44), round(_width(badge_font, "35") + h * .12))
        bh = round(h * .44)
        bx, by = x - round(h * .06), y - round(h * .06)
        draw.rectangle((bx, by, bx + bw, by + bh), fill=BLACK, outline=BADGE_GOLD, width=badge_border(bh))
        draw.text((bx + bw / 2, by + bh / 2), text, font=badge_font, fill=BADGE_GOLD, anchor="mm")

    @staticmethod
    def _stack_width(h, count):
        return round(h * IMAGE_ASPECT) + count * round(h * .3)

    @staticmethod
    def _card_runs(cards):
        groups = []
        for card in sorted(cards, key=lambda card: card["year"]):
            if groups and card["year"] == groups[-1][-1]["year"] + 1:
                groups[-1].append(card)
            else:
                groups.append([card])
        return groups

    # ── the lobby ─────────────────────────────────────────────────────────
    def lobby_rules(self, view):
        """How to play in three pictures: an anime up with its year hidden (or shown, with Show the years), the
        choice on your turn, and a run of years adding only its oldest."""
        samples = view.get("rules_samples") or {}
        hidden, run = samples.get("hidden"), samples.get("run") or []
        if not hidden or not run:
            return None
        shown = view.get("open_years")
        first = view["first_year"]
        return party_lobby.Rules(
            goal="Have the **lowest score**: your anime's **points**, minus your **chips**.",
            steps=(("An anime comes up. **Its year shows**, and so do its **points**." if shown else
                    "An anime comes up. Its **year is hidden**, so nobody knows its **points**.",
                    lambda canvas, box: self._rules_up(canvas, box, hidden, first, shown)),
                   (f"Everyone starts with **{view['chips_each']} chips**. **Pass:** pay one. "
                    "**Take it:** get the anime and its chips.",
                    lambda canvas, box: self._rules_turn(canvas, box, hidden, first, shown)),
                   ("**Newer anime** are worth **more points**. **Years in a row** count only the oldest."
                    if len(run) > 1 else "**Newer anime** are worth **more points**.",
                    lambda canvas, box: self._rules_run(canvas, box, run, first, view["lowest"]))),
            scoring=(("places", "**After each deck**, lowest score first:", view["scoring"]["points"]),),
            ending=party_lobby.game_end(view))

    def _rules_up(self, canvas, box, card, first, shown):
        """An anime up: its cover over the year plate, its value badge a question mark (or its cost)."""
        x0, y0, x1, y1 = box
        k = party_lobby.scale(self)
        avail = y1 - y0
        w = min(round((x1 - x0) * .5), round((avail - 14 * k) / (1 / IMAGE_ASPECT + .3)))
        h = round(w / IMAGE_ASPECT)
        plate_h, gap = round(w * .3), round(10 * k)
        x, y = round((x0 + x1 - w) / 2), round(y0 + (avail - h - gap - plate_h) / 2)
        self._card(canvas, x, y, w, h, card=card)
        self._plate(canvas, (x, y + h + gap, x + w, y + h + gap + plate_h), card["year"] if shown else None,
                    4 if shown else 0)
        self._cost_badge(canvas, x, y, round(w * .62), cost(card["year"], first) if shown else "?")

    def _rules_turn(self, canvas, box, card, first, shown):
        """The turn's choice: the anime with two chips on it, and the player page's two buttons."""
        x0, y0, x1, y1 = box
        k = party_lobby.scale(self)
        mid_y = (y0 + y1) / 2
        card_w = min(round((x1 - x0) * .34), round((y1 - y0 - 62 * k) * IMAGE_ASPECT))
        card_h = round(card_w / IMAGE_ASPECT)
        cx, cy = x0 + round(20 * k), y0 + max(0, round((y1 - y0 - card_h - 58 * k) / 2))    # the card over its chips
        self._card(canvas, cx, cy, card_w, card_h, card=card)
        self._cost_badge(canvas, cx, cy, round(card_w * .62), cost(card["year"], first) if shown else "?")
        self._pile(canvas, cx + card_w / 2, cy + card_h + 44 * k, 2, 24 * k)
        bx0, bx1 = cx + card_w + round(34 * k), x1 - round(6 * k)
        bh, gap = min(round(92 * k), round((y1 - y0 - 20 * k) / 2)), round(10 * k)
        draw = ImageDraw.Draw(canvas)
        party_lobby.button(self, draw, (bx0, round(mid_y - bh - gap), bx1, round(mid_y - gap)), "TAKE IT",
                           "+ the 2 chips")
        party_lobby.button(self, draw, (bx0, round(mid_y + gap), bx1, round(mid_y + gap + bh)), "PASS",
                           "−1 chip onto it")

    def _rules_run(self, canvas, box, run, first, lowest):
        """A run of two years as a stack, and its points."""
        x0, y0, x1, y1 = box
        k = party_lobby.scale(self)
        h = min(round((y1 - y0) * .55), round(175 * k))
        width = self._stack_width(h, len(run))
        px, gap = round(32 * k), round(22 * k)
        x = round((x0 + x1 - width) / 2)
        y = y0 + max(round((y1 - y0) * .08), round((y1 - y0 - h - gap - px * 1.25) / 2))     # the stack over its sum
        self._run_stack(canvas, x, y, h, run, first, lowest)
        years = " + ".join(str(card["year"]) for card in run)
        ink = _panel_colors(False)[1]
        party_lobby.rich(ImageDraw.Draw(canvas), (x0, y + h + gap, x1, y1),
                         f"{years}  →  **{cost(run[0]['year'], first)} points**", px, ink, align="center")

    # ── the spotlight ─────────────────────────────────────────────────────
    def _draw_spotlight(self, canvas, view, box, since):
        """The anime up now over its year plate, the chips on it beside it. Returns where things are, for the
        animations: the pile, the card and the plate."""
        draw = ImageDraw.Draw(canvas)
        ink = self._panel(draw, box)
        x0, y0, x1, y1 = box
        pad = round(self.fs(18))
        small = _font(self.fs(20))
        draw.text((x0 + pad, y0 + pad), "UP NOW", font=small, fill=_mid_ink(), anchor="lt")
        left = view.get("left", 0)
        draw.text((x1 - pad, y0 + pad), f"{left} LEFT IN THE DECK" if left else "THE LAST ONE",
                  font=small, fill=_mid_ink(), anchor="rt")
        top = y0 + pad + small.size + pad
        plate_h = round(self.fs(62))
        # The card is a full cover with its title under it (the caption adds height, never takes from the cover).
        border = self.border * 2        # (thick)
        card_w = self._spot_width(y1 - pad - plate_h - pad - top, border)
        if (x1 - x0) - 2 * pad - card_w < card_w * .45:
            card_w = round(((x1 - x0) - 2 * pad) / 1.45)
        card_h = self._spot_height(card_w, border)
        pile_w = (x1 - x0) - 2 * pad - card_w
        cx = x0 + pad
        phase = view["phase"]
        current = view.get("current")
        last = view.get("last") or {}
        pile = view.get("pile", 0)
        taking = phase == "reveal"
        _roll_at, year_out, fly_at, landed = beats(view)
        shown = view.get("open_years") and (current or {}).get("year")     # the year's on show while it's up
        if taking:          # the pile sweeps away to the taker
            pile = 0 if since >= GRAB_END * .5 else last.get("chips", 0)
        card_box = (cx, top, cx + card_w, top + card_h)
        heat = 0.0 if taking else min(1.0, max(0, pile - HEAT_FROM + 1) / 8)
        self._glow(canvas, card_box, heat, box)
        draw = ImageDraw.Draw(canvas)
        badge_h = min(card_h, round(self.fs(120)))
        if current and taking and since >= fly_at:
            # It has flown to the taker's row: its place stays empty until the next one deals in.
            self._card(canvas, cx, top, card_w, card_h, empty=True, thick=True)
        elif current:
            appear = _smooth(since / DEAL_IN) if phase == "turn" and not view.get("passes") else 1.0
            drop = round((1 - appear) * card_h * .25)
            self._card(canvas, cx, top - drop, card_w, card_h, card=current, thick=True,
                       caption=current.get("title") or "", caption_inverse=True, fast=appear < 1)
            self.hitboxes.append(((cx, top, cx + card_w, top + card_h), current))
            value = (cost(current["year"], view["first_year"]) if shown
                     else cost(last["year"], view["first_year"]) if taking and since >= year_out else "?")
            self._cost_badge(canvas, cx, top - drop, badge_h, value)
        else:
            self._card(canvas, cx, top, card_w, card_h, face_down=True, thick=True)
            self._cost_badge(canvas, cx, top, badge_h, "?")
        plate = (cx, top + card_h + pad, cx + card_w, top + card_h + pad + plate_h)
        if shown:
            self._plate(canvas, plate, current["year"], 4, done=True)
        elif taking:
            digits = sum(since >= at for at in DIGIT_AT)
            rolling = digits if since >= ROLL_AT and digits < 4 else None
            self._plate(canvas, plate, last.get("year"), digits, rolling, since, done=digits == 4)
        else:
            self._plate(canvas, plate, None, 0)
        draw = ImageDraw.Draw(canvas)
        middle = cx + card_w + pile_w / 2
        count_font = _font(round(self.fs(72)))
        label_y = top + card_h - self.fs(4)
        if taking and since >= landed:
            change = last["cost_change"]
            value = f"{change:+d}".replace("-", "−") if change else "0"
            label_font, label = _fit("COST CHANGE", self.fs(22), 8, pile_w - pad)
            draw.text((middle, label_y), label, font=label_font, fill=_mid_ink(), anchor="md")
            value_font, value = _fit(value, count_font.size, 10, pile_w - pad)
            draw.text((middle, label_y - label_font.size * 1.2), value, font=value_font,
                      fill=(100, 228, 130, 255) if change <= 0 else ink, anchor="md")
        else:
            draw.text((middle, label_y), "CHIP" if pile == 1 else "CHIPS", font=_font(self.fs(22)), fill=_mid_ink(),
                      anchor="md")
            draw.text((middle, label_y - self.fs(26)), str(pile), font=count_font, fill=ink, anchor="md")
        pile_top = label_y - self.fs(26) - count_font.size * 1.25
        radius = min(pile_w * .17, self.fs(28))
        if pile:
            self._pile(canvas, middle, pile_top, pile, radius)
        return {"pile": (middle, pile_top - radius), "card": card_box, "plate": plate, "radius": radius}

    # ── the collections ───────────────────────────────────────────────────
    def _stack_layout(self, groups, stacks_x, limit, row_h, ry0):
        """Where a row's stacks go: [(group, x)], their height and top. Covers shrink to fit the row."""
        gap = round(self.fs(18))
        cover_h = round(row_h * .86)
        while cover_h > row_h * .4:
            needed = sum(self._stack_width(cover_h, len(group)) for group in groups) + gap * max(0, len(groups) - 1)
            if stacks_x + needed <= limit:
                break
            cover_h -= max(1, cover_h // 20)
            gap = max(4, round(cover_h * .12))
        placed, x = [], stacks_x
        for group in groups:
            width = self._stack_width(cover_h, len(group))
            if x + width > limit and x > stacks_x:
                break
            placed.append((group, x))
            x += width + gap
        return placed, cover_h, round(ry0 + (row_h - cover_h) / 2), x
    def _draw_rows(self, canvas, view, box, held, since, finale=False):
        """A row per player: their name and their runs as stacks. In the count, their chips and score at the right.
        Returns {name: (row box, where their stacks start, {year: front card box})}."""
        draw = ImageDraw.Draw(canvas)
        ink = self._panel(draw, box)
        x0, y0, x1, y1 = box
        pad = round(self.fs(18))
        small = _font(self.fs(20))
        draw.text((x0 + pad, y0 + pad), "COLLECTIONS", font=small, fill=_mid_ink(), anchor="lt")
        rows = view.get("players") or []
        if not rows:
            return {}
        columns = 1 if len(rows) <= WIDE_ROWS else 2
        per_column = math.ceil(len(rows) / columns)
        top = y0 + pad + small.size + round(pad * .6)
        col_gap = pad
        column_w = (x1 - x0 - 2 * pad - col_gap * (columns - 1)) / columns
        row_h = (y1 - pad - top) / per_column
        name_font = _font(max(10, round(min(row_h * .3, self.fs(30)))))
        name_w = min(round(self.fs(150)), round(column_w * (.24 if columns == 1 else .3)))
        if finale and columns == 1:
            draw.text((x1 - pad, y0 + pad), "SCORE", font=small, fill=_mid_ink(), anchor="rt")
        order = view.get("order") or []
        counted = self._counted(view, since) if finale else 0
        all_in = finale and counted >= len(order) and since >= self._chips_at(len(order))
        positions = {}
        for index, row in enumerate(rows):
            column, line = divmod(index, per_column)
            rx0 = x0 + pad + column * (column_w + col_gap)
            rx1 = rx0 + column_w
            ry0 = top + line * row_h
            mid = ry0 + row_h / 2
            name = row["name"]
            background, _text = self.colors(name)
            result = row.get("result")
            winner = all_in and result and result["place"] == 1
            if row["turn"] or winner:
                self._shade(canvas, (rx0 - pad // 2, ry0 + 2, rx1 + pad // 2, ry0 + row_h - 2),
                            (*background[:3], 90), background, self.border * 2)
                if row["turn"]:
                    tri = min(self.fs(16), row_h * .2)
                    draw = ImageDraw.Draw(canvas)
                    draw.polygon([(rx0 - pad // 2 + 4, mid - tri), (rx0 - pad // 2 + 4 + tri * 1.2, mid),
                                  (rx0 - pad // 2 + 4, mid + tri)], fill=WHITE)
            draw = ImageDraw.Draw(canvas)
            chip_x = rx0 + round(self.fs(14))
            # A long name gets smaller before it's cut short (two columns leave it little room).
            fitted = _fit(name, name_font.size, max(10, round(name_font.size * .6)),
                          name_w - 2 * round(name_font.size * .45))[0]
            self._name_chip(draw, chip_x, mid, name, fitted, width=name_w)
            if row["away"]:
                draw.text((chip_x, mid + name_font.size * .95), "AWAY", font=_font(max(9, round(name_font.size * .5))),
                          fill=MUTED, anchor="lt")
            stacks_x = chip_x + name_w + round(self.fs(16))
            # In the count the score takes only the room its text needs: a short collection keeps its full size.
            need = self._result_width(result, row_h) if finale and result else 0
            limit = rx1 - need - round(self.fs(10))
            placed, cover_h, cy, end_x = self._stack_layout(self._card_runs(held.get(name) or []), stacks_x, limit,
                                                            row_h, ry0)
            for group, x in placed:
                self._run_stack(canvas, x, cy, cover_h, group, view["first_year"], view["lowest"])
            # Where each card of the whole collection goes (on a take, the new one before it has landed): the stack
            # it's in, for the card flying there.
            full, full_h, full_y, _end = self._stack_layout(self._card_runs(row.get("cards") or []), stacks_x, limit,
                                                            row_h, ry0)
            targets = {card["year"]: (x, full_y, full_h) for group, x in full for card in group}
            positions[name] = ((rx0, ry0, rx1, ry0 + row_h), stacks_x, targets, end_x, cy, cover_h)
            if finale and result:
                self._draw_result(canvas, result, (end_x, ry0, rx1, ry0 + row_h), ink,
                                  shown=name in order[:counted], points=all_in, winner=winner)
        return positions

    def _result_fonts(self, height):
        big = _font(max(12, round(min(height * .42, self.fs(46)))))
        small = _font(max(10, round(min(height * .24, self.fs(26)))))
        tag_font = _font(max(10, round(min(height * .24, self.fs(24)))))
        return big, small, tag_font, round(_width(tag_font, "+00 PTS") + tag_font.size)

    def _result_width(self, result, height):
        """The widest the row's count gets (the sum, the score and the points tag), so the collection beside it
        doesn't move as the count goes on. The chips take whatever room is left between."""
        big, small, _tag_font, tag_w = self._result_fonts(height)
        score = str(result["score"]).replace("-", "−")
        score_w = max(_width(big, score), _width(big, "00"))
        text = max(_width(small, "cards − chips ="), _width(small, f"{result['cards']} − {result['chips']} ="))
        return round(text + self.fs(14) + score_w + tag_w + self.fs(16))

    def _draw_result(self, canvas, result, box, ink, shown, points, winner):
        """The count's columns: the chips out at last, cards − chips = score, then the deck's points."""
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = box
        mid = (y0 + y1) / 2
        height = y1 - y0
        big, small, tag_font, tag_w = self._result_fonts(height)
        score_right = x1 - (tag_w + round(self.fs(16)) if points else 0)
        if not shown:
            draw.text((score_right - round(_width(big, "00")) - self.fs(14), mid), "cards − chips =", font=small,
                      fill=_mid_ink(), anchor="rm")
            draw.text((score_right, mid), "?", font=big, fill=_mid_ink(), anchor="rm")
            return
        score = str(result["score"]).replace("-", "−")
        score_w = round(max(_width(big, score), _width(big, "00")))
        sum_text = f"{result['cards']} − {result['chips']} ="
        sum_right = score_right - score_w - self.fs(14)
        draw.text((sum_right, mid), sum_text, font=small, fill=ink, anchor="rm")
        draw.text((score_right, mid), score, font=big, fill=ink, anchor="rm")
        chips_right = sum_right - round(_width(small, sum_text)) - self.fs(16)
        radius = max(4, round(min(height * .12, self.fs(13))))
        for index in range(result["chips"]):        # the chips, out at last, in stacks of five
            column, level = divmod(index, 5)
            cx = chips_right - radius - column * round(radius * 2.3)
            if cx - radius < x0:
                break
            self._coin(draw, cx, mid + radius * 1.4 - level * radius * .55, radius)
        if points:
            text = f"+{points_text(result['points'])}"
            fill, tag_ink = ((60, 200, 90, 255), BLACK) if result["points"] else ((90, 90, 90, 255), WHITE)
            if winner:
                fill = BADGE_GOLD
            half = round(tag_font.size * .8)
            draw.rectangle((x1 - tag_w, round(mid - half), x1, round(mid + half)), fill=fill)
            draw.text((x1 - tag_w / 2, mid), text, font=tag_font, fill=tag_ink, anchor="mm")

    # ── the ruler ─────────────────────────────────────────────────────────
    def _ruler_metrics(self, width, count):
        """The ruler's parts for its width: each year's cell is exactly a cover's shape (no bars above and below
        it), with the year over it, the owner's strip and the cost under it."""
        slot = width / count
        cell_w = slot - 6
        border = self.border
        cell_h = round((cell_w - 2 * border) / IMAGE_ASPECT) + 2 * border
        label = _fit("2000", slot * .34, 8, slot - 6)[0]
        cost = _font(max(9, round(slot * .4)))
        pad, strip = round(self.fs(6)), max(4, round(self.fs(9)))
        top = pad + round(label.size * 1.3)
        badge_h = round(cost.size * 1.35)     # each cost on a value badge, as on the cards
        height = top + cell_h + 2 + strip + 3 + badge_h + pad
        return {"slot": slot, "cell_h": cell_h, "label": label, "cost": cost, "pad": pad, "strip": strip,
                "top": top, "badge_h": badge_h, "height": height}

    def _draw_ruler(self, canvas, view, box, held, lit=None, out=None):
        """Every year in the window with its cost: a taken year in its owner's colour with a tiny cover; the
        years set aside, at the end, greyed with OUT."""
        draw = ImageDraw.Draw(canvas)
        ink = self._panel(draw, box)
        x0, y0, x1, y1 = box
        first, count, lowest = view["first_year"], view["years"], view["lowest"]
        owner = {}
        for name, cards in held.items():
            for card in cards:
                owner[card["year"]] = (name, card)
        size = self._ruler_metrics(x1 - x0, count)
        slot, label, cost_font, top_pad = size["slot"], size["label"], size["cost"], size["pad"]
        # (squeezed only when the screen is too short for the whole ruler)
        cell_h = min(size["cell_h"], round(y1 - y0 - size["height"] + size["cell_h"]))
        for index in range(count):
            year = first + index
            sx0 = x0 + index * slot
            draw.text((sx0 + slot / 2, y0 + top_pad), str(year), font=label, fill=ink, anchor="mt")
            cell = (round(sx0 + 3), round(y0 + size["top"]), round(sx0 + slot - 3), round(y0 + size["top"] + cell_h))
            width, height = cell[2] - cell[0], cell[3] - cell[1]
            if year in owner:
                name, card = owner[year]
                self._card(canvas, cell[0], cell[1], width, height, card=card)
                draw = ImageDraw.Draw(canvas)
                draw.rectangle((cell[0], cell[3] + 2, cell[2], cell[3] + 2 + size["strip"]),
                               fill=self.colors(name)[0])
            elif out and year in out:
                self._card(canvas, cell[0], cell[1], width, height, card=out[year])
                self._shade(canvas, cell, (60, 60, 60, 160))
                draw = ImageDraw.Draw(canvas)
                draw.text(((cell[0] + cell[2]) / 2, (cell[1] + cell[3]) / 2), "OUT", font=_font(max(8, width * .3)),
                          fill=WHITE, anchor="mm")
            else:
                draw.rectangle(cell, outline=(*_mid_ink()[:3], 150), width=2)
            bh = size["badge_h"]
            badge = (cell[0], round(y1 - top_pad - bh), cell[2], round(y1 - top_pad))
            draw.rectangle(badge, fill=BLACK, outline=BADGE_GOLD, width=badge_border(bh))
            draw.text(((badge[0] + badge[2]) / 2, (badge[1] + badge[3]) / 2), str(year - first + lowest),
                      font=cost_font, fill=BADGE_GOLD, anchor="mm")
            if lit and year == lit[0]:
                color = self.colors(lit[1])[0] if lit[1] else WHITE
                draw.rectangle((cell[0] - 3, cell[1] - 3, cell[2] + 3, cell[3] + 3), outline=WHITE, width=3)
                draw.rectangle((cell[0] - 6, cell[1] - 6, cell[2] + 6, cell[3] + 6), outline=(*color[:3], 230), width=3)

    # ── the moments ───────────────────────────────────────────────────────
    def _draw_pass(self, canvas, view, positions, spots, since):
        """A pass: a chip flies from the passer's row to the pile, and PASS stamps across their row."""
        last = view.get("last") or {}
        if last.get("kind") != "pass" or not view.get("passes") or since >= STAMP_TIME:
            return
        place = positions.get(last["name"])
        if not place:
            return
        (rx0, ry0, rx1, ry1), stacks_x = place[0], place[1]
        mid = (ry0 + ry1) / 2
        fill, ink = self.colors(last["name"])
        px = round(min((ry1 - ry0) * .42, self.fs(40)))
        fade = 1 - _smooth((since - (STAMP_TIME - .4)) / .4)
        pop = 1 + .3 * (1 - _smooth(since / .2))
        text = "TIME'S UP" if last.get("auto") else "PASS"     # (a pass the clock made for them)
        self._stamp(canvas, text, ((rx0 + rx1) / 2 + self.fs(40), mid), fill, ink, round(px * pop),
                    alpha=fade)
        if since < FLIGHT + .27:
            self._flight(canvas, (stacks_x, mid), spots["pile"], since / FLIGHT, spots["radius"] * .8)

    def _draw_take(self, canvas, view, positions, spots, since):
        """A take: the pile sweeps to the taker, the card flies to its place, then RUN! if it joins a run."""
        last = view.get("last") or {}
        place = positions.get(last.get("name"))
        if not place:
            return
        (rx0, ry0, rx1, ry1), stacks_x, targets, end_x, cy, cover_h = place
        mid = (ry0 + ry1) / 2
        chips = last.get("chips", 0)
        if chips and since < GRAB_END + .3:     # the chips fly off one after another
            for index in range(min(chips, 6)):
                at = (since - index * .06) / GRAB_END
                if 0 < at <= 1:
                    self._flight(canvas, spots["pile"], (stacks_x, mid), at, spots["radius"] * .75, trail=1)
        _roll_at, _year_at, fly_at, landed = beats(view)
        if chips and since < landed:
            self._stamp(canvas, f"+{chips_text(chips)}", ((rx0 + rx1) / 2 + self.fs(120), mid), BADGE_GOLD, BLACK,
                        round(min((ry1 - ry0) * .38, self.fs(34))), angle=-4)
        card = last.get("card")
        year = last.get("year")
        if card and fly_at <= since < landed:       # the card flies from the spotlight to its place in the row
            t = _smooth((since - fly_at) / (landed - fly_at))
            sx0, sy0, sx1, sy1 = spots["card"]
            tx, ty, th = targets.get(year) or (end_x, cy, cover_h)
            w = round((sx1 - sx0) + (th * IMAGE_ASPECT - (sx1 - sx0)) * t)
            h = round(w / IMAGE_ASPECT)
            x = round(sx0 + (tx - sx0) * t)
            y = round(sy0 + (ty - sy0) * t - math.sin(t * math.pi) * self.fs(60))
            self._card(canvas, x, y, max(8, w), max(8, h), card=card, fast=True)
            self._cost_badge(canvas, x, y, min(h, self.fs(180)), cost(year, view["first_year"]))
        if since < landed:
            return
        appear = min(1.0, (since - landed) / BURST_TIME)
        if last.get("joined"):
            # Beside the row's last stack, clear of the run it names, then it fades so the row can be read.
            run = last.get("run") or []
            radius = round(min((ry1 - ry0) * .62, self.fs(80)))
            half = radius * BURST_WIDE
            bx = max(stacks_x + half, min(end_x + self.fs(16) + half, rx1 - half - self.fs(8)))
            fade = 1 - (since - landed - BURST_HOLD) / BURST_FADE
            self._burst(canvas, (bx, mid), radius, "RUN!", f"{run[0]}–{run[-1]}", appear, alpha=min(1.0, fade))

    def _draw_set_aside(self, canvas, view, box, since):
        """The count: the years set aside, flipping in one after another."""
        draw = ImageDraw.Draw(canvas)
        ink = self._panel(draw, box)
        x0, y0, x1, y1 = box
        pad = round(self.fs(18))
        small = _font(self.fs(20))
        draw.text((x0 + pad, y0 + pad), "SET ASIDE: THE YEARS THAT NEVER CAME", font=_fit(
            "SET ASIDE: THE YEARS THAT NEVER CAME", small.size, 9, x1 - x0 - 2 * pad)[0], fill=_mid_ink(), anchor="lt")
        cards = sorted((card for card in view.get("out") or () if isinstance(card, dict)), key=lambda card: card["year"])
        if not cards:
            return
        top = y0 + pad + small.size + pad
        columns = 3
        rows = math.ceil(len(cards) / columns)
        gap = round(self.fs(12))
        cell_w = (x1 - x0 - 2 * pad - gap * (columns - 1)) / columns
        cell_h = (y1 - pad - top - gap * (rows - 1)) / rows
        card_h = min(cell_h - small.size * 1.4, cell_w / IMAGE_ASPECT)
        card_w = card_h * IMAGE_ASPECT
        for index, card in enumerate(cards):
            row, column = divmod(index, columns)
            cx = x0 + pad + column * (cell_w + gap) + (cell_w - card_w) / 2
            cy = top + row * (cell_h + gap)
            flip = (since - index * OUT_EACH) / .25
            squeeze = 1.0 if flip >= 1 else abs(1 - 2 * max(0.0, flip))
            w = max(2 * self.border + 2, round(card_w * squeeze))     # (never thinner than its border)
            x = round(cx + (card_w - w) / 2)
            if flip >= .5:
                self._card(canvas, x, round(cy), w, round(card_h), card=card, fast=flip < 1)
                self.hitboxes.append(((x, round(cy), x + w, round(cy + card_h)), card))
                draw = ImageDraw.Draw(canvas)
                draw.text((cx + card_w / 2, cy + card_h + small.size * .2), str(card["year"]), font=small, fill=ink,
                          anchor="mt")
            else:
                self._card(canvas, x, round(cy), w, round(card_h), face_down=True)

    # ── text ──────────────────────────────────────────────────────────────
    @staticmethod
    def _wrap(text, px, width):
        font = _font(px, text)
        lines, line = [], ""
        for word in str(text).split():
            trial = f"{line} {word}".strip()
            if _width(font, trial) <= width or not line:
                line = trial
            else:
                lines.append(line)
                line = word
        return lines + [line] if line else lines
