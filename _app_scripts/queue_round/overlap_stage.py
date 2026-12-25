"""Overlap board on the mpv window: the rings at the left, the anime up now at the right.

The board is a panel with the set's rings drawn on it, each in its type's colour (Title gold, Year blue, Tag pink) on a
dark edge, with its type and difficulty on a chip in a corner. Every anime placed this set sits wholly inside its area:
each area packs its own covers as large as its count allows, nearest its middle first, and the starting clues have a
dashed frame.

While an anime is up, the right column shows it with the solve line under it: who has a solve locked in and who has
used theirs. The picks wait in the strip at the bottom, fly to their areas over the dimmed board, and then the anime
shrinks into its place as its area lights up green, with its area, year and tags at the right. Solves are judged one at
a time. At the end of a set the right column widens for the rules, revealed one by one, with everyone's solves.
"""

import math
from functools import lru_cache

import numpy as np
from PIL import Image, ImageChops, ImageDraw

from _app_scripts.queue_round import party_lobby
from _app_scripts.queue_round.overlap_game import SOLVE_INTRO, SOLVE_STEP, area_name, rules_shown
from _app_scripts.queue_round.party_stage import (
    CARD_ASPECT, IMAGE_ASPECT, LABEL_INK, RECAP_DONE, WHITE, PartyStage, _draw_rich_line, _fit, _font, _mid_ink,
    _panel_colors, _rich_lines, _smooth, _width,
)


HEADER = "Overlap"
INFO = "Overlap Info"
TURN = "Overlap Turn"
W, H = 1000, 720            # the board's own units: everything on it is laid out in these, then scaled to fit
GEOMETRY = {
    3: {"circles": ((385, 268, 225), (615, 268, 225), (500, 455, 225)),
        # Where each area's covers start packing from, and where its picks land: its middle.
        "middles": {0: (78, 560), 1: (262, 205), 2: (738, 205), 3: (500, 132), 4: (500, 606), 5: (362, 452),
                    6: (638, 452), 7: (500, 336)},
        "labels": ((14, 12, "left"), (986, 12, "right"), (986, 708, "right")),
        "reserved": ((0, 0, 262, 58), (738, 0, 1000, 58), (738, 662, 1000, 720), (0, 676, 178, 720))},
    2: {"circles": ((372, 382, 262), (628, 382, 262)),
        "middles": {0: (66, 380), 1: (232, 382), 2: (768, 382), 3: (500, 382)},
        "labels": ((14, 12, "left"), (986, 12, "right")),
        "reserved": ((0, 0, 262, 58), (738, 0, 1000, 58), (0, 676, 178, 720))},
}
OUTSIDE_LABEL = (16, 706)
SIZES = (124, 112, 100, 88, 80, 72, 64, 57, 51, 45, 40, 35, 31, 27)    # cover widths to try for an area, largest first
SLOT_STEP = 6               # the grid covers are placed on
SLOT_GAP = 5                # room between covers
TOKEN_BOX = (200, 150)      # an area's picks: the box they land in, in board units
RING_COLORS = {"title": (246, 190, 40, 255), "year": (70, 160, 255, 255), "tag": (246, 96, 170, 255)}
EDGE = (0, 0, 0, 235)
GREEN = (60, 200, 90, 255)
RED = (226, 64, 64, 255)
DIM = (0, 0, 0, 120)        # over the covers while the picks show
LAND_TIME = 0.7             # the answer: the anime shrinks into its place...
ANSWER_AT = 0.8             # ...then its details and who got it show (and the info popup rises)
SIDE_SHARE = .25            # the right column, as a share of the board area's width
RULES_SHARE = .42           # ...wider for the rules at the end of a set
END_TEXT = {"solves": "EVERYONE HAS USED THEIR SOLVE", "deck": "NOBODY SOLVED IT",
            "host": "THE LAST SET"}


def points_text(points):
    return f"{points} PT" if points == 1 else f"{points} PTS"


def rules_lines(view):
    rings = view["scoring"]["rings"]
    first = ("Each ring hides a **rule**: one about the **title**, one about the **year** it aired, one about its "
             "**tags**." if rings == 3 else
             "Two rings each hide a **rule**, about the **title**, the **year** it aired or its **tags**.")
    return (first,
            "Each turn an **anime** comes up. Tap the **area** it goes in: inside every ring whose rule it fits, "
            "or **Outside**. You can change it until time's up.",
            "Then it goes where it belongs, showing its **year** and **tags**, and stays on the board.",
            "Think you know every rule? **Lock in a solve** on the player page. **One try** each set.")


def scoring_lines(view):
    scoring = view["scoring"]
    rings = scoring["rings"]
    return (f"**Right area:** {points_text(scoring['correct'])}.",
            f"**Right solve:** {points_text(scoring['solve'])} for each ring ({points_text(scoring['solve'] * rings)}), "
            "and the set ends. Every rule has to be right.",
            "**Wrong solve:** no points, and no more tries this set. Which rule was wrong waits for the end of the set.")


def header_text(view):
    phase, stage = view["phase"], view.get("reveal_stage")
    if phase in ("lobby", "waiting"):
        return "OVERLAP"
    if phase == "board":
        return f"SET {view['set']} OF {view['sets_total']}" if view["sets_total"] else f"SET {view['set']}"
    if phase == "place" or (phase == "reveal" and stage == "tokens"):
        return "WHERE DOES IT GO?"
    if phase == "reveal" and view.get("card") and "area" in view["card"]:
        return area_name([ring["kind"] for ring in view["rings"]], view["card"]["area"]).upper()
    if phase == "solve":
        return "SOLVE ATTEMPT" if len(view.get("judged") or ()) == 1 else "SOLVE ATTEMPTS"
    if phase == "rules":
        return "THE RULES WERE…"
    if phase == "recap":
        return f"SCORES AFTER SET {view['set']}"
    return "FINAL STANDINGS" if phase == "finished" else "OVERLAP"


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
    if phase == "waiting":
        return need or "NEXT ANIME SOON"
    if phase == "board":
        return "3 CLUES ARE ON THE BOARD · FIRST ANIME SOON"
    if phase == "place":
        placing = view["picked"] + len(view["waiting_for"])
        return f"{view['picked']}/{placing} PLACED"
    if phase == "reveal" and view.get("reveal_stage") == "tokens":
        return "THE PICKS ARE IN"
    if phase == "rules" and view.get("set_end"):
        end = view["set_end"]
        solvers = end.get("solvers") or []
        if solvers:
            return ("SOLVED BY " + " & ".join(name.upper() for name in solvers) if len(solvers) <= 2
                    else f"SOLVED BY {len(solvers)} PLAYERS")
        return END_TEXT.get(end.get("reason"), "NOBODY SOLVED IT")
    return None     # the info popup uses this space while the answer shows


@lru_cache(maxsize=None)
def _area_grid(rings):
    """Which area each point of the board is in, on a 1-unit grid (numpy, [y, x])."""
    ys, xs = np.mgrid[0:H + 1, 0:W + 1]
    areas = np.zeros(xs.shape, dtype=np.int16)
    for index, (cx, cy, radius) in enumerate(GEOMETRY[rings]["circles"]):
        areas |= (((xs - cx) ** 2 + (ys - cy) ** 2) <= radius * radius).astype(np.int16) << index
    return areas


@lru_cache(maxsize=None)
def slots(rings, size):
    """Places for a cover this wide (board units), each wholly inside one area and clear of the labels: (width,
    height, {area: [(x, y)]}), each area's nearest its middle first and packed so none overlap."""
    geometry = GEOMETRY[rings]
    grid = _area_grid(rings)
    w, h = size, round(size / IMAGE_ASPECT)
    xs = np.arange(4, W - 4 - w + 1, SLOT_STEP)
    ys = np.arange(4, H - 4 - h + 1, SLOT_STEP)
    if not len(xs) or not len(ys):
        return w, h, {area: [] for area in range(1 << rings)}
    left, top = np.meshgrid(xs, ys)
    inset = 2
    points = [(w // 2, h // 2), (inset, inset), (w - inset, inset), (inset, h - inset), (w - inset, h - inset),
              (w // 2, inset), (w // 2, h - inset), (inset, h // 2), (w - inset, h // 2)]
    areas = grid[top + points[0][1], left + points[0][0]]
    whole = np.ones(left.shape, dtype=bool)
    for dx, dy in points[1:]:
        whole &= grid[top + dy, left + dx] == areas
    for x0, y0, x1, y1 in geometry["reserved"]:
        whole &= ~((left < x1) & (left + w > x0) & (top < y1) & (top + h > y0))
    reach_x, reach_y = math.ceil((w + SLOT_GAP) / SLOT_STEP), math.ceil((h + SLOT_GAP) / SLOT_STEP)
    found = {}
    for area in range(1 << rings):
        rows, columns = np.nonzero(whole & (areas == area))
        mx, my = geometry["middles"][area]
        distance = (xs[columns] + w / 2 - mx) ** 2 + (ys[rows] + h / 2 - my) ** 2
        blocked = np.zeros(left.shape, dtype=bool)
        kept = []
        for index in np.argsort(distance, kind="stable"):
            row, column = rows[index], columns[index]
            if blocked[row, column]:
                continue
            kept.append((int(xs[column]), int(ys[row])))
            blocked[max(0, row - reach_y + 1):row + reach_y, max(0, column - reach_x + 1):column + reach_x] = True
        found[area] = kept
    return w, h, found


def placements(board, rings):
    """Where each anime on the board sits: {id: (x, y, w, h)} in board units. Each area takes the largest cover size
    that fits all of its anime; past the smallest, extras overlap a little."""
    by_area = {}
    for entry in board:
        by_area.setdefault(entry["area"], []).append(entry["id"])
    placed = {}
    for area, ids in by_area.items():
        size = next((size for size in SIZES if len(slots(rings, size)[2].get(area, ())) >= len(ids)), SIZES[-1])
        w, h, found = slots(rings, size)
        spots = found.get(area) or [(GEOMETRY[rings]["middles"][area][0] - w // 2,
                                     GEOMETRY[rings]["middles"][area][1] - h // 2)]
        for index, card in enumerate(ids):
            x, y = spots[index % len(spots)]
            shift = 7 * (index // len(spots))
            placed[card] = (x + shift, y + shift, w, h)
    return placed


class Stage(PartyStage):
    HEADER, INFO, TURN = HEADER, INFO, TURN
    CLOCKED_PHASES = ("board", "reveal", "solve", "rules", "recap")
    SOUNDS = ("card_up", "tick_3", "tick_2", "tick_1", "slot_right", "slot_none", "accuse", "tada", "ban", "hint")

    def __init__(self, player):
        super().__init__(player)
        self.masks = {}         # (rings, scale, area) -> the area's shape at that size, for lighting it up
        self.now = 0.0
        for rings in GEOMETRY:      # work out where covers go ahead of the first board
            self.workers.submit(lambda rings=rings: [slots(rings, size) for size in SIZES[:8]])

    def render(self, view, now, revision):
        self.now = now
        super().render(view, now, revision)

    # ── frame hooks ───────────────────────────────────────────────────────
    def header_text(self, view):
        return header_text(view)

    def info_text(self, view):
        return info_text(view, self.join_url)

    def turn_text(self, view):
        if view.get("tiebreak"):
            return "TIEBREAK"
        if not view["round"]:
            return None
        return f"{view['round']}/{view['sets_total']}" if view["sets_total"] else f"#{view['round']}"

    def _scene(self, view):
        return view["turn"], view["phase"], view.get("reveal_stage"), view.get("set")

    def _cover_cards(self, view):
        cards = [entry for entry in view.get("board") or () if "cover" in entry]
        samples = view.get("rules_samples") or {}
        cards += [samples["up"], *samples["placed"]] if samples else []
        return cards + [card for card in (view.get("card"), view.get("upcoming")) if card]

    def _reserved_bottom(self, view, h):
        return round(h * .17) if view["phase"] in ("place", "reveal") else 0

    @staticmethod
    def _ticking(view):
        """The place clock's last three seconds: 3, 2, 1, else None."""
        if view["phase"] != "place" or view["paused"] or view["remaining"] is None or (view.get("timer_duration") or 0) <= 3:
            return None
        seconds = math.ceil(view["remaining"])
        return seconds if 1 <= seconds <= 3 else None

    @staticmethod
    def _verdicts(view, since):
        """How many solves have their verdict showing."""
        if view["phase"] != "solve" or since < SOLVE_INTRO:
            return 0
        return min(len(view.get("judged") or ()), 1 + int((since - SOLVE_INTRO) / SOLVE_STEP))

    @staticmethod
    def _rules_shown(view, since):
        return rules_shown(len(view["rings"]), since) if view["phase"] == "rules" else 0

    def _animation(self, view, since):
        phase, stage = view["phase"], view.get("reveal_stage")
        flying = stage == "tokens" and since < self.tokens_end
        landing = stage == "answer" and since < LAND_TIME
        recap = since if phase == "recap" else RECAP_DONE
        return (int(since * 20) if flying or landing else -1, stage == "answer" and since >= ANSWER_AT,
                self._ticking(view), self._verdicts(view, since), self._rules_shown(view, since),
                int(recap * 15) if recap < RECAP_DONE else -1)

    def _sound(self, view, since):
        """A new board: a glockenspiel run. An anime: a pop as it comes up, and the clock's last three seconds tick.
        The answer: bells as it lands if anyone placed it right, an "aww" if nobody did. A solve: a drum roll, then a
        fanfare or a buzzer. The rules: the run again as each one shows."""
        phase, stage = view["phase"], view.get("reveal_stage")
        if phase == "board":
            return "hint", 0
        if phase == "place":
            ticking = self._ticking(view)
            return (f"tick_{ticking}", ticking) if ticking else ("card_up", 0)
        if phase == "reveal" and stage == "answer" and since >= LAND_TIME:
            return ("slot_right" if view.get("awards") else "slot_none"), 0
        if phase == "solve":
            shown = self._verdicts(view, since)
            if not shown:
                return "accuse", 0
            return ("tada" if view["judged"][shown - 1]["right"] else "ban"), shown
        if phase == "rules":
            shown = self._rules_shown(view, since)
            return ("hint", shown) if shown else None
        return None

    def _draw(self, canvas, view, area, since):
        phase = view["phase"]
        self.frame_sound = self._sound(view, since)
        if phase == "lobby" or (phase == "waiting" and not view["rings"]):
            self.RULES, self.SCORING = rules_lines(view), scoring_lines(view)
            self._draw_lobby(canvas, view, area)
        elif phase in ("recap", "finished"):
            self._draw_table(canvas, view, area, since if phase == "recap" else 99.0)
        else:
            self._draw_round(canvas, view, area, since)

    # ── the lobby ─────────────────────────────────────────────────────────
    def lobby_rules(self, view):
        """How to play in four pictures: the rings' hidden rules, an anime going in an area, its true area, and a
        solve."""
        samples = view.get("rules_samples") or {}
        if not samples:
            return None
        scoring = view["scoring"]
        correct, solve, rings = scoring["correct"], scoring["solve"], len(samples["rings"])
        ending = "A **set** ends once someone solves it, or all have tried."
        sets = view["ends"]["rounds"]
        if sets:
            ending += f" The game ends after **{sets} set{'' if sets == 1 else 's'}**."
        return party_lobby.Rules(
            goal="Put each anime in the **right area**, and work out the **hidden rule** in each ring.",
            steps=(("Each ring hides a rule about the **title**, the **year** or the **tags**.",
                    lambda canvas, box: self._rules_rings(canvas, box, samples)),
                   ("An anime comes up. **Tap the area** you think it goes in, or **Outside**.",
                    lambda canvas, box: self._rules_pick(canvas, box, samples)),
                   (f"Then it moves to where it **really belongs**. **Right area: +{correct}.**",
                    lambda canvas, box: self._rules_answer(canvas, box, samples, correct)),
                   ("Think you know every rule? **Lock in a solve.** One try each set.",
                    lambda canvas, box: self._rules_solve(canvas, box, samples))),
            scoring=(("pts", correct, "**Right area**, for each anime"),
                     ("pts", solve * rings, f"**Right solve**: {solve} for each ring")),
            ending=ending)

    @staticmethod
    def _board_in(box, rings):
        """A board as large as fits in box, centred."""
        x0, y0, x1, y1 = box
        scale = min((x1 - x0) / W, (y1 - y0) / H)
        bw, bh = round(W * scale), round(H * scale)
        board = (round((x0 + x1 - bw) / 2), round((y0 + y1 - bh) / 2), bw, bh)
        return {"board": board, "scale": scale, "side": board, "rings": rings}

    def _plain_board(self, canvas, layout, rings, entries=(), light=None):
        """The board's panel and rings, with any anime in their areas and an area lit up."""
        bx, by, bw, bh = layout["board"]
        self._panel(ImageDraw.Draw(canvas), (bx, by, bx + bw, by + bh))
        if entries:
            self._covers(canvas, layout, {"board": list(entries)})
        if light is not None:
            self._light_area(canvas, layout, light[0], WHITE, light[1])
        self._rings(ImageDraw.Draw(canvas), layout, {"rings": rings})

    def _rules_rings(self, canvas, box, samples):
        """The board with a question mark in each ring, and what each one's rule is about."""
        rings = samples["rings"]
        layout = self._board_in(box, len(rings))
        self._plain_board(canvas, layout, rings)
        draw = ImageDraw.Draw(canvas)
        scale = layout["scale"]
        words = {"title": "TITLE", "year": "YEAR", "tag": "TAGS"}
        for index, ring in enumerate(rings):
            x, y = self._to_screen(layout, *GEOMETRY[len(rings)]["middles"][1 << index])
            draw.text((x, y - 8 * scale), "?", font=_font(round(170 * scale)), fill=RING_COLORS[ring["kind"]],
                      anchor="mm", stroke_width=max(2, round(5 * scale)), stroke_fill=EDGE)
            draw.text((x, y + 93 * scale), words[ring["kind"]], font=_font(max(10, round(50 * scale))), fill=WHITE,
                      anchor="mm", stroke_width=max(1, round(3 * scale)), stroke_fill=EDGE)

    def _rules_pick(self, canvas, box, samples):
        """The anime up, and an arrow to the area it's tapped in."""
        x0, y0, x1, y1 = box
        k = party_lobby.scale(self)
        rings, up = samples["rings"], samples["up"]
        card_w = round((x1 - x0) * .3)
        card_h = round(card_w / IMAGE_ASPECT)
        cy = round((y0 + y1 - card_h) / 2)
        self._card(canvas, x0, cy, card_w, card_h, card=up)
        layout = self._board_in((x0 + card_w + round(30 * k), y0, x1, y1), len(rings))
        self._plain_board(canvas, layout, rings, light=(up["area"], 120))
        tx, ty = self._to_screen(layout, *GEOMETRY[len(rings)]["middles"][up["area"]])
        party_lobby.arrow(ImageDraw.Draw(canvas), (x0 + card_w + 4 * k, cy + card_h / 2), (tx - 6 * k, ty + 6 * k),
                          width=round(5 * k), head=round(16 * k))

    def _rules_answer(self, canvas, box, samples, correct):
        """The anime in its true area with others placed before it, its year and tags, and two players' picks."""
        x0, y0, x1, y1 = box
        k = party_lobby.scale(self)
        rings, up = samples["rings"], samples["up"]
        row_h = round(32 * k)
        layout = self._board_in((x0, y0, x1, y1 - 2 * row_h - round(8 * k)), len(rings))
        self._plain_board(canvas, layout, rings, [up, *samples["placed"]], light=(up["area"], 70))
        draw = ImageDraw.Draw(canvas)
        _bx, by, _bw, bh = layout["board"]
        ink = _panel_colors(False)[1]
        px = round(18 * k)
        y = by + bh + round(6 * k) + row_h / 2
        left = x0 + round(4 * k)
        year_ring = next((ring for ring in rings if ring["kind"] == "year"), None)
        if year_ring:
            left = self._ring_chip(draw, left, y, year_ring, px, text=str(up["year"]))[2] + round(8 * k)
        if up["tags"] and any(ring["kind"] == "tag" for ring in rings):
            tags, room, font, pad = [], x1 - left, _font(px), round(px * .45)
            for tag in up["tags"][:2]:      # only what fits on the line: a wrapped one would run into the picks
                need = round(_width(font, tag)) + 2 * pad + (round(px * .35) if tags else 0)
                if tags and need > room:
                    break
                tags.append(tag)
                room -= need
            self._tag_chips(draw, left, round(y - px * .75), x1 - left, tags, px, ink)
        y += row_h + round(2 * k)
        x = x0 + round(4 * k)
        mark = round(24 * k)
        for name, right in zip(party_lobby.SAMPLE_NAMES, (True, False)):
            x += self._name_chip(draw, x, y, name, _font(round(22 * k))) + round(6 * k)
            self._mark(draw, x, round(y - mark / 2), mark, right)
            x += mark + round(8 * k)
            if right:
                x += party_lobby.pts_chip(self, draw, x, y, correct, round(20 * k)) + round(20 * k)

    def _rules_solve(self, canvas, box, samples):
        """A solve: a rule picked for each ring, then the button."""
        x0, y0, x1, y1 = box
        k = party_lobby.scale(self)
        draw = ImageDraw.Draw(canvas)
        rows = len(samples["rings"])
        row_h, button_h = round(48 * k), round(62 * k)
        top = y0 + max(0, round((y1 - y0 - rows * row_h - round(12 * k) - button_h) / 2))
        for index, (ring, rule) in enumerate(zip(samples["rings"], samples["rules"])):
            text = _fit(f"{ring['name'].upper()}: {rule}", round(20 * k), round(14 * k), x1 - x0 - round(30 * k))[1]
            self._ring_chip(draw, x0 + round(4 * k), top + index * row_h + row_h / 2, ring, round(20 * k), text=text)
        button = top + rows * row_h + round(12 * k)
        party_lobby.button(self, draw, (x0 + round(4 * k), button, x1 - round(4 * k), min(y1, button + button_h)),
                           "LOCK IN SOLVE")

    # ── layout ────────────────────────────────────────────────────────────
    def _layout(self, view, area):
        """The board at the left, as large as fits beside the right column; the pair centred."""
        x0, y0, x1, y1 = area
        width, height = x1 - x0, y1 - y0
        gap = round(width * .025)
        side_w = round(width * (RULES_SHARE if view["phase"] == "rules" else SIDE_SHARE))
        scale = min((width - side_w - gap) / W, height / H)
        board_w, board_h = round(W * scale), round(H * scale)
        left = x0 + (width - board_w - gap - side_w) // 2
        board = (left, y0 + (height - board_h) // 2, board_w, board_h)
        side = (left + board_w + gap, y0, left + board_w + gap + side_w, y1)
        return {"board": board, "scale": scale, "side": side, "rings": len(view["rings"]) or 3}

    @staticmethod
    def _to_screen(layout, x, y):
        bx, by, _bw, _bh = layout["board"]
        return bx + x * layout["scale"], by + y * layout["scale"]

    def _rect(self, layout, x, y, w, h):
        sx, sy = self._to_screen(layout, x, y)
        return round(sx), round(sy), max(4, round(w * layout["scale"])), max(4, round(h * layout["scale"]))

    def _card_box(self, layout, with_status=True):
        """The anime up now, at the top of the right column: (x, y, w, h)."""
        sx0, sy0, sx1, sy1 = layout["side"]
        _bx, by, _bw, bh = layout["board"]
        room = bh * (.7 if with_status else 1)
        w = min(sx1 - sx0, round(room * CARD_ASPECT))
        h = round(w / CARD_ASPECT)
        return round((sx0 + sx1 - w) / 2), by, w, h

    # ── the board ─────────────────────────────────────────────────────────
    def _area_mask(self, layout, area):
        rings, scale = layout["rings"], layout["scale"]
        key = (rings, round(scale, 4), area)
        mask = self.masks.get(key)
        if mask is None:
            size = (math.ceil(W * scale), math.ceil(H * scale))
            mask = Image.new("L", size, 255)
            for index, (cx, cy, radius) in enumerate(GEOMETRY[rings]["circles"]):
                circle = Image.new("L", size, 0)
                ImageDraw.Draw(circle).ellipse(((cx - radius) * scale, (cy - radius) * scale,
                                                (cx + radius) * scale, (cy + radius) * scale), fill=255)
                mask = ImageChops.multiply(mask, circle) if (area >> index) & 1 else ImageChops.subtract(mask, circle)
            if len(self.masks) > 24:
                self.masks.clear()
            self.masks[key] = mask
        return mask

    def _light_area(self, canvas, layout, area, color, alpha):
        mask = self._area_mask(layout, area)
        layer = Image.new("RGBA", mask.size, color[:3] + (0,))
        layer.putalpha(mask.point(lambda value: value * alpha // 255))
        bx, by, _bw, _bh = layout["board"]
        canvas.alpha_composite(layer, (bx, by))

    def _rings(self, draw, layout, view):
        scale = layout["scale"]
        stroke = max(3, round(7 * scale))
        edge = max(2, round(2.5 * scale))
        for ring, (cx, cy, radius) in zip(view["rings"], GEOMETRY[layout["rings"]]["circles"]):
            sx, sy = self._to_screen(layout, cx, cy)
            r = radius * scale
            draw.ellipse((sx - r - edge, sy - r - edge, sx + r + edge, sy + r + edge), outline=EDGE,
                         width=stroke + 2 * edge)
            draw.ellipse((sx - r, sy - r, sx + r, sy + r), outline=RING_COLORS[ring["kind"]], width=stroke)

    def _ring_chip(self, draw, x, mid, ring, px, align="left", text=None):
        """A ring's type and difficulty on its colour, with a dark edge: returns its box."""
        text = text or f"{ring['name'].upper()} · {ring['level'].upper()}"
        font = _font(px)
        pad = round(px * .5)
        w, h = round(_width(font, text)) + 2 * pad, round(px * 1.55)
        left = x if align == "left" else x - w
        box = (left, round(mid - h / 2), left + w, round(mid + h / 2))
        edge = max(1, round(px * .08))
        draw.rectangle((box[0] - edge, box[1] - edge, box[2] + edge, box[3] + edge), fill=EDGE)
        draw.rectangle(box, fill=RING_COLORS[ring["kind"]])
        draw.text(((box[0] + box[2]) / 2, mid), text, font=font, fill=(0, 0, 0, 255), anchor="mm")
        return box

    def _labels(self, draw, layout, view):
        scale = layout["scale"]
        px = max(10, round(25 * scale))
        for ring, (x, y, align) in zip(view["rings"], GEOMETRY[layout["rings"]]["labels"]):
            sx, sy = self._to_screen(layout, x, y)
            mid = sy + px * .78 if y < H / 2 else sy - px * .78
            self._ring_chip(draw, round(sx), mid, ring, px, align)
        sx, sy = self._to_screen(layout, *OUTSIDE_LABEL)
        draw.text((sx, sy), "OUTSIDE", font=_font(max(10, round(24 * scale))), fill=_mid_ink(), anchor="ls")

    def _dashed(self, draw, box, color, width, dash):
        x0, y0, x1, y1 = box
        for start, end, fixed, across in ((x0, x1, y0, True), (x0, x1, y1, True), (y0, y1, x0, False),
                                          (y0, y1, x1, False)):
            at = start
            while at < end:
                stop = min(end, at + dash)
                draw.line((at, fixed, stop, fixed) if across else (fixed, at, fixed, stop), fill=color, width=width)
                at += dash * 2

    def _covers(self, canvas, layout, view, skip=None, dim=False):
        """Every anime on the board in its place; returns {id: screen box} for each."""
        draw = ImageDraw.Draw(canvas)
        boxes = {}
        placed = placements(view["board"], layout["rings"])
        mid = _mid_ink()
        for entry in view["board"]:
            x, y, w, h = self._rect(layout, *placed[entry["id"]])
            boxes[entry["id"]] = (x, y, w, h)
            if entry["id"] == skip:
                continue
            self._card(canvas, x, y, w, h, card=entry)
            if entry.get("clue"):
                pad = max(2, self.border)
                self._dashed(draw, (x - pad - 1, y - pad - 1, x + w + pad, y + h + pad), mid, max(2, self.border // 2 + 1),
                             max(4, round(w * .12)))
            self.hitboxes.append(((x, y, x + w, y + h), entry))
        if dim and view["board"]:
            bx, by, bw, bh = layout["board"]
            canvas.alpha_composite(Image.new("RGBA", (bw, bh), DIM), (bx, by))
        return boxes

    def _board(self, canvas, layout, view, *, dim=False, light=None, skip=None):
        """The board's panel, covers, rings and labels; light is (area, colour) to light up."""
        draw = ImageDraw.Draw(canvas)
        bx, by, bw, bh = layout["board"]
        self._panel(draw, (bx, by, bx + bw, by + bh))
        boxes = self._covers(canvas, layout, view, skip=skip, dim=dim)
        if light is not None:
            self._light_area(canvas, layout, light[0], light[1], light[2] if len(light) > 2 else 90)
        draw = ImageDraw.Draw(canvas)
        self._rings(draw, layout, view)
        self._labels(draw, layout, view)
        return boxes

    def _area_tokens(self, layout, by_area, labels=None):
        """Each area's picks in a box at its middle: {area: [(name, label, rect)]}."""
        placed = {}
        tw, th = TOKEN_BOX
        bx, by, bw, bh = layout["board"]
        for area, names in by_area.items():
            mx, my = GEOMETRY[layout["rings"]]["middles"][area]
            x, y, w, h = self._rect(layout, mx - tw / 2, my - th / 2, tw, th)
            x = max(bx + 2, min(x, bx + bw - w - 2))
            tokens = self._token_layout(x, y, w, h, names, labels)
            if tokens:      # centred on the area's middle, however many rows it took
                used = tokens[-1][2][3] - tokens[0][2][1]
                shift = (h - used) // 2 - (tokens[0][2][1] - y)
                tokens = [(name, label, (r[0], r[1] + shift, r[2], r[3] + shift)) for name, label, r in tokens]
            placed[area] = tokens
        return placed

    # ── the right column ──────────────────────────────────────────────────
    def _side_panel(self, draw, layout, top, bottom=None):
        sx0, _sy0, sx1, _sy1 = layout["side"]
        _bx, by, _bw, bh = layout["board"]
        bottom = by + bh if bottom is None else bottom
        return self._panel(draw, (sx0, round(top), sx1, round(bottom)))

    def _status(self, canvas, layout, view, top):
        """Under the anime: how far into the set, who has a solve locked in, who has used theirs."""
        draw = ImageDraw.Draw(canvas)
        sx0, _sy0, sx1, _sy1 = layout["side"]
        _bx, by, _bw, bh = layout["board"]
        bottom = by + bh
        if bottom - top < 40:
            return
        ink = self._side_panel(draw, layout, top)
        pad = max(6, round((sx1 - sx0) * .05))
        line_h = min(round((bottom - top - 2 * pad) / 3), self.fs(40))
        px = max(10, round(line_h * .56))
        y = top + pad + line_h / 2
        font, text = _fit(f"ANIME {view['cards_this_set']}", px, 9, sx1 - sx0 - 2 * pad)
        draw.text((sx0 + pad, y), text, font=font, fill=ink, anchor="lm")
        rows = [(label, names) for label, names in (("SOLVING", view.get("solving") or []),
                                                   ("SOLVE USED", view.get("used") or [])) if names]
        if not rows:
            font, text = _fit("SOLVE ON THE PLAYER PAGE", px * .9, 9, sx1 - sx0 - 2 * pad)
            draw.text((sx0 + pad, y + line_h), text, font=font, fill=_mid_ink(), anchor="lm")
            return
        for label, names in rows:
            y += line_h
            box = (sx0 + pad, round(y - line_h * .42), sx1 - pad, round(y + line_h * .42))
            chips = self._chip_layout(label, [(name, name) for name in names], box)
            self._chip_group(draw, chips, box, "left", label_ink=ink)

    def _big_card(self, canvas, layout, view):
        x, y, w, h = self._card_box(layout)
        card = view["card"]
        self._card(canvas, x, y, w, h, card=card, caption=card["title"], thick=True, wrap=3)
        self.hitboxes.append(((x, y, x + w, y + h), card))
        return x, y, w, h

    def _text_block(self, draw, x, y, width, text, px, ink, most=3):
        """Wrapped plain text; returns the y under it."""
        lines, fonts, space = _rich_lines(text, px, width)
        line_h = round(px * 1.25)
        for line in lines[:most]:
            _draw_rich_line(draw, x, y, line, fonts, space, ink)
            y += line_h
        return y

    def _tag_chips(self, draw, x, y, width, tags, px, ink):
        """The anime's tags on the tag ring's list, each whole on an outlined chip, wrapping; returns the y under."""
        if not tags:
            return y
        font = _font(px)
        pad, gap, chip_h = round(px * .45), round(px * .35), round(px * 1.5)
        left = x
        edge = _mid_ink()
        for tag in tags:
            text = _fit(tag, px, px, width - 2 * pad)[1]
            chip_w = round(_width(font, text)) + 2 * pad
            if left > x and left + chip_w > x + width:
                left, y = x, y + chip_h + gap
            draw.rectangle((left, y, left + chip_w, y + chip_h), outline=edge, width=max(1, round(px * .1)))
            draw.text((left + chip_w / 2, y + chip_h / 2), text, font=font, fill=ink, anchor="mm")
            left += chip_w + gap
        return y + chip_h

    def _result(self, canvas, layout, view):
        """The answer: the anime, its area, its year and tags, and who placed it right."""
        draw = ImageDraw.Draw(canvas)
        sx0, _sy0, sx1, _sy1 = layout["side"]
        _bx, by, _bw, bh = layout["board"]
        ink = self._side_panel(draw, layout, by)
        card = view["card"]
        width = sx1 - sx0
        pad = max(8, round(width * .06))
        inner = width - 2 * pad
        y = by + pad
        px = max(11, min(self.fs(26), round(width * .075)))
        size, rows = self._caption_rows(card["title"], px, inner, most=2)
        for row in rows:
            draw.text((sx0 + pad, y), row, font=_font(size, row), fill=_mid_ink())
            y += round(size * 1.2)
        y += round(px * .3)
        name = area_name([ring["kind"] for ring in view["rings"]], card["area"]).upper()
        font, text = _fit(name, min(self.fs(46), round(width * .13)), 10, inner)
        chip_h = round(font.size * 1.5)
        draw.rectangle((sx0 + pad, y, sx0 + pad + round(_width(font, text)) + font.size, y + chip_h), fill=GREEN)
        draw.text((sx0 + pad + font.size / 2, y + chip_h / 2), text, font=font, fill=(0, 0, 0, 255), anchor="lm")
        y += chip_h + round(px * .6)
        font, text = _fit(str(card.get("year") or ""), min(self.fs(44), round(width * .12)), 10, inner)
        draw.text((sx0 + pad, y), text, font=font, fill=ink, anchor="lt")
        y += round(font.size * 1.25)
        y = self._tag_chips(draw, sx0 + pad, y, inner, card.get("tags") or [], round(px * .85), ink)
        y += round(px * .6)
        awards = view.get("awards") or []
        line_h = round(px * 1.9)
        if not awards:
            text = "NOBODY GOT IT" if view.get("picks") else "NO PICKS"
            draw.text((sx0 + pad, y + line_h / 2), _fit(text, px, 9, inner)[1], font=_font(px), fill=ink, anchor="lm")
            return
        points = view["scoring"]["correct"]
        label = f"RIGHT +{points}" if points else "RIGHT"
        names = [award["name"] for award in awards]
        bottom = by + bh - pad
        while names and y + line_h <= bottom:
            box = (sx0 + pad, round(y), sx1 - pad, round(y + line_h))
            chips = self._chip_layout(label, [(name, name) for name in names], box)
            shown = [chip for chip, _w in chips["shown"] if chip[0] is not None]
            if chips["crowded"] or len(shown) < len(names) and y + 2 * line_h <= bottom:
                # Too many for one line: as many whole names as fit, the rest on the next line.
                fitted = []
                for name in names:
                    trial = self._chip_layout(label, [(n, n) for n in fitted + [name]], box)
                    if trial["crowded"] or any(chip[0] is None for chip, _w in trial["shown"]):
                        break
                    fitted.append(name)
                fitted = fitted or names[:1]
                chips = self._chip_layout(label, [(n, n) for n in fitted], box)
                names = names[len(fitted):]
            else:
                names = []
            self._chip_group(draw, chips, box, "left", label_ink=GREEN if label else ink)
            label = ""
            y += line_h

    def _new_board(self, canvas, layout, view):
        """A new set: its rings and what to do."""
        draw = ImageDraw.Draw(canvas)
        sx0, _sy0, sx1, _sy1 = layout["side"]
        _bx, by, _bw, bh = layout["board"]
        ink = self._side_panel(draw, layout, by)
        width = sx1 - sx0
        pad = max(8, round(width * .06))
        px = max(11, min(self.fs(28), round(width * .08)))
        y = by + pad
        self._title(draw, sx0 + pad, y, "A NEW BOARD", round(px * 1.3), ink, width - 2 * pad)
        y += round(px * 2.4)
        for ring in view["rings"]:
            self._ring_chip(draw, sx0 + pad, y + px * .78, ring, px)
            y += round(px * 2.1)
        y += round(px * .4)
        for text in ("**3 clues** are already in place.",
                     "Each anime goes **inside every ring** whose rule it fits.",
                     "**One solve** each this set."):
            y = self._text_block(draw, sx0 + pad, y, width - 2 * pad, text, round(px * .85), ink, most=3)
            y += round(px * .35)

    def _solves(self, canvas, layout, view, since):
        """The solves locked in on this anime, judged one at a time."""
        draw = ImageDraw.Draw(canvas)
        sx0, _sy0, sx1, _sy1 = layout["side"]
        _bx, by, _bw, bh = layout["board"]
        ink = self._side_panel(draw, layout, by)
        width = sx1 - sx0
        pad = max(8, round(width * .06))
        judged = view.get("judged") or []
        shown = self._verdicts(view, since)
        px = max(11, min(self.fs(30), round(width * .085)))
        y = by + pad
        draw.text((sx0 + pad, y), _fit("TRIED TO SOLVE IT…", px, 9, width - 2 * pad)[1], font=_font(px),
                  fill=_mid_ink(), anchor="lt")
        y += round(px * 2)
        room = by + bh - pad - y
        while px > 11 and len(judged) * round(px * 3.4) > room:
            px -= 1
        font = _font(px)
        for index, entry in enumerate(judged):
            mid = y + round(px * .8)
            self._name_chip(draw, sx0 + pad, mid, entry["name"], font, width=width - 2 * pad)
            verdict_mid = mid + round(px * 1.6)
            if index < shown:
                verdict = (f"RIGHT +{entry['points']}" if entry["points"] else "RIGHT") if entry["right"] else "WRONG"
                self._tag(draw, verdict, (sx0 + pad, round(verdict_mid - px * .8), sx1 - pad, round(verdict_mid + px * .8)),
                          GREEN if entry["right"] else RED)
            else:
                draw.text((sx0 + pad, verdict_mid), "…", font=font, fill=ink, anchor="lm")
            y += round(px * 3.4)

    def _mark(self, draw, left, top, size, right):
        if right:
            self._tick(draw, left, top, size)
            return
        draw.rectangle((left, top, left + size, top + size), fill=RED)
        inset, width = size * .26, max(2, round(size * .14))
        draw.line((left + inset, top + inset, left + size - inset, top + size - inset), fill=(0, 0, 0, 255), width=width)
        draw.line((left + inset, top + size - inset, left + size - inset, top + inset), fill=(0, 0, 0, 255), width=width)

    def _rules(self, canvas, layout, view, since):
        """The set's end: each rule in turn, then everyone's solves with which rules they had right."""
        draw = ImageDraw.Draw(canvas)
        sx0, _sy0, sx1, _sy1 = layout["side"]
        _bx, by, _bw, bh = layout["board"]
        ink = self._side_panel(draw, layout, by)
        width = sx1 - sx0
        pad = max(8, round(width * .05))
        inner = width - 2 * pad
        shown = self._rules_shown(view, since)
        judged = view.get("judged") or []
        bottom = by + bh - pad
        px = max(11, min(self.fs(34), round(width * .062)))
        while True:         # as large as fits the panel
            chip_px = round(px * .72)
            rule_h = []
            for ring in view["rings"]:
                lines, _fonts, _space = _rich_lines(ring.get("rule") or "", px, inner)
                rule_h.append(round(chip_px * 1.9) + max(1, min(2, len(lines))) * round(px * 1.25) + round(px * .5))
            solve_h = (round(px * 1.6) + len(judged) * round(px * 1.7)) if judged else round(px * 1.6)
            if sum(rule_h) + solve_h + 2 * pad <= bh or px <= 12:
                break
            px -= 1
        y = by + pad
        mid = _mid_ink()
        for index, (ring, height) in enumerate(zip(view["rings"], rule_h)):
            self._ring_chip(draw, sx0 + pad, y + chip_px * .8, ring, chip_px)
            text_y = y + round(chip_px * 1.9)
            if index < shown:
                self._text_block(draw, sx0 + pad, text_y, inner, ring.get("rule") or "", px, ink, most=2)
            else:
                draw.text((sx0 + pad, text_y), "…", font=_font(px), fill=mid)
            y += height
        if shown < len(view["rings"]) or y >= bottom:
            return
        y += round(px * .2)
        small = _font(round(px * .7))
        if not judged:
            draw.text((sx0 + pad, y), "NOBODY TRIED A SOLVE", font=small, fill=mid)
            return
        draw.text((sx0 + pad, y), "SOLVES", font=small, fill=LABEL_INK if ink[:3] == (255, 255, 255) else mid)
        y += round(px * 1.2)
        size = round(px * .95)
        font = _font(round(px * .8))
        marks_w = len(view["rings"]) * (size + round(size * .3))
        for entry in judged:
            if y + px * 1.5 > bottom:
                break
            middle = y + round(px * .75)
            points = f"+{entry['points']}" if entry["points"] else ""
            points_w = round(_width(font, "+00")) if any(item["points"] for item in judged) else 0
            self._name_chip(draw, sx0 + pad, middle, entry["name"], font, width=inner - marks_w - points_w - pad)
            x = sx1 - pad - points_w - marks_w
            for right in entry.get("marks") or ():
                self._mark(draw, x, round(middle - size / 2), size, right)
                x += size + round(size * .3)
            if points:
                draw.text((sx1 - pad, middle), points, font=font, fill=ink, anchor="rm")
            y += round(px * 1.7)

    def _waiting(self, canvas, layout, view):
        draw = ImageDraw.Draw(canvas)
        sx0, _sy0, sx1, _sy1 = layout["side"]
        _bx, by, _bw, bh = layout["board"]
        ink = self._side_panel(draw, layout, by, by + round(bh * .3))
        px = max(11, min(self.fs(30), round((sx1 - sx0) * .08)))
        draw.text(((sx0 + sx1) / 2, by + bh * .15), _fit("WAITING FOR PLAYERS", px, 9, sx1 - sx0 - 16)[1],
                  font=_font(px), fill=ink, anchor="mm")

    # ── phases ────────────────────────────────────────────────────────────
    def _draw_round(self, canvas, view, area, since):
        phase, stage = view["phase"], view.get("reveal_stage")
        layout = self._layout(view, area)
        if phase == "reveal" and stage == "answer" and view.get("card"):
            self._draw_answer(canvas, view, layout, since)
            return
        tokens = phase == "reveal" and stage == "tokens"
        self._board(canvas, layout, view, dim=tokens)
        if phase == "board":
            self._new_board(canvas, layout, view)
        elif phase in ("place", "reveal") and view.get("card"):
            x, y, w, h = self._big_card(canvas, layout, view)
            self._status(canvas, layout, view, y + h + max(6, round(h * .03)))
        elif phase == "solve":
            self._solves(canvas, layout, view, since)
        elif phase == "rules":
            self._rules(canvas, layout, view, since)
        elif phase == "waiting":
            self._waiting(canvas, layout, view)
        if phase == "place":
            self._draw_ballots(canvas, view.get("ballots") or [])
        elif tokens:
            self._draw_picks(canvas, view, layout, since)

    def _picks_by_area(self, view):
        by_area = {}
        for pick in view.get("picks") or []:
            by_area.setdefault(pick["area"], []).append(pick["name"])
        return by_area

    def _draw_picks(self, canvas, view, layout, since):
        """The picks fly from the strip to their areas, then sit there."""
        draw = ImageDraw.Draw(canvas)
        placed = self._area_tokens(layout, self._picks_by_area(view))
        targets = {}
        for tokens in placed.values():
            for name, label, rect in tokens:
                targets[name] = (name, label, rect)
        slots_, flights = self._token_flights(view.get("ballots") or [], targets)
        if flights and since < self.tokens_end:
            self._draw_flights(canvas, since, slots_, flights, targets)
            return
        for tokens in placed.values():
            for name, label, rect in tokens:
                self._token_chip(draw, rect, name, label)

    def _draw_answer(self, canvas, view, layout, since):
        """The anime shrinks into its place as its area lights up, from among the picks."""
        card = view["card"]
        land = _smooth(since / LAND_TIME)
        boxes = self._board(canvas, layout, view, dim=True, light=(card["area"], GREEN, round(110 * land)),
                            skip=card["id"])
        draw = ImageDraw.Draw(canvas)
        tx, ty, tw, th = boxes[card["id"]]
        if land < 1:
            bx, by, bw, bh = self._card_box(layout)
            self._card(canvas, round(bx + (tx - bx) * land), round(by + (ty - by) * land), round(bw + (tw - bw) * land),
                       round(bh + (th - bh) * land), card=card, thick=True, fast=True)
        else:
            self._card(canvas, tx, ty, tw, th, card=card)
            self._frame(draw, tx, ty, tw, th, GREEN)
            self.hitboxes.append(((tx, ty, tx + tw, ty + th), card))
        if land < 1:        # the picks stay while it lands, then step aside for it (the right ones are listed)
            for tokens in self._area_tokens(layout, self._picks_by_area(view)).values():
                for name, label, rect in tokens:
                    self._token_chip(draw, rect, name, label)
        if since >= ANSWER_AT:
            self._result(canvas, layout, view)
