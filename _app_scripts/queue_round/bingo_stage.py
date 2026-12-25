"""Bingo's board on the mpv window, as agreed in the mock frames.

At the left, the call: a strip with its cover, "CALL 8 OF 30", its title and quick facts at the reveal, over the
answer key: the shared board with every square named, and never anyone's marks. At the right, every player's own 5×5
grid, as big as the room allows: filled squares in the player's colour with a dot in their text colour, the wildcard
middle in grey.

While a call is up, a dimmed grid and Ready banner show who has picked. At the reveal the standard info popup
shows beneath the grids. The squares the anime fits light up gold on the key, then each pick shows: a white ring on
a square it filled, red with an X on a wrong one. PLACED or MISSED appears next to that square. A bingo gets a
bigger gold stamp and its line traced in gold. At the end of the round each grid gets its place and points.
"""

import math

from PIL import Image, ImageDraw

from _app_scripts.queue_round import party_lobby
from _app_scripts.queue_round.bingo_board import LINES, MID, SIZE
from _app_scripts.queue_round.bingo_game import BINGO_AT, FREE, RESULT_AT, RIGHT, WRONG, bingos_needed, ordinal
from _app_scripts.queue_round.party_stage import (
    IMAGE_ASPECT, RECAP_DONE, WHITE, PartyStage, _fit, _font, _mid_ink, _panel_colors, _smooth, _width,
)


HEADER = "Bingo"
INFO = "Bingo Info"
TURN = "Bingo Turn"
GOLD = (240, 188, 52, 255)
RED = (214, 52, 52, 255)
GREEN = (36, 160, 72, 255)
GREY = (78, 78, 88, 255)
BLACK = (0, 0, 0, 255)
EMPTY = (22, 22, 26, 255)
WILD = (62, 62, 72, 255)
GRID_LINE = (70, 70, 78, 255)
READY = (170, 228, 179, 255)
INFO_SHARE = .17            # keep the standard anime popup below the board
KEY_SHARES = (.47, .45, .43, .41, .39, .37, .35, .33)     # the key column, as wide as leaves the grids...
HYPHEN_BELOW = .8           # a square's word that would shrink below this share of the key's size breaks instead
GRID_GOOD = 150            # ...this big (before fs); past that, it narrows while that makes the grids bigger
LIGHT_AT = 0.3              # the reveal: the squares it fits light up on the key...
STAMP_AT = 1.7              # ...the stamps press on...
PRESS = 0.22                # a stamp pressing on: it shrinks onto the grid
BOARD_IN = 0.5              # a new board fading in


def points_text(points):
    return f"{points} PT" if points == 1 else f"{points} PTS"


def bingos_text(count):
    return f"{count} BINGO" if count == 1 else f"{count} BINGOS"


def rules_lines(view):
    scoring = view["scoring"]
    return (
        "Everyone has **the same 5×5 board**: 24 categories around a **wildcard middle** that takes any anime, once.",
        f"Each call is an anime, with its theme. You have **{scoring['place']} seconds** to put it on **a square it "
        "fits**. Tap another square to move it until time's up.",
        "At the reveal the squares it fits light up. A right pick fills its square; a wrong one just doesn't.",
        "**Five in a row is bingo:** a row, a column or a diagonal.",
        f"A round ends after 1 bingo at 2 or 3 players, 2 at 4 or 5, 3 from 6 players on, or after {scoring['calls']} "
        "calls. **A new board each round.**",
    )


def scoring_lines(view):
    points = view["scoring"]["points"]
    return (
        "Bingos rank first, in the order they came (on the same call, tied). Then everyone else, by squares filled.",
        f"**Each round:** first place +{points_text(points)}, last place nothing, and the places between evenly "
        "spread, to the nearest point. Ties share their places' points, rounded down.",
    )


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
        return need or "NEXT ROUND SOON"
    if phase == "board":
        return f"THE SAME BOARD FOR EVERYONE · {bingos_text(view['needed'])} END THE ROUND"
    if phase == "call":
        return "PLACE IT ON A SQUARE IT FITS"
    if phase in ("results", "recap"):
        if view.get("last_turn"):
            return "FINAL STANDINGS NEXT"
        return "STANDINGS NEXT" if phase == "results" else "A NEW BOARD NEXT"
    return None


def header_text(view, since=0.0):
    phase = view["phase"]
    if phase == "call":
        return "WHERE DOES IT GO?"
    if phase == "reveal":
        names = view.get("new_bingos") or []
        if names and since >= BINGO_AT:
            return ("BINGO! " + " & ".join(name.upper() for name in names) if len(names) <= 2
                    else f"{len(names)} BINGOS!")
        fits = len(view.get("fits") or ())
        return f"IT FITS {fits} SQUARE{'S' if fits != 1 else ''}" if since >= LIGHT_AT else "THE REVEAL"
    if phase == "board":
        return "A NEW BOARD"
    if phase == "results":
        return "ROUND OVER"
    return {"lobby": "BINGO", "waiting": "NEXT ROUND", "recap": "STANDINGS",
            "finished": "FINAL STANDINGS"}.get(phase, "BINGO")


def stamp_row(filled, avoid, big=False, near=None):
    """Choose a clear row near the pick, or the least crowded row for a whole-board stamp."""
    reach = (1.35 if near is not None else 1.0) if big else .75

    def score(centre):
        covered = {row for row in range(SIZE) if abs(row + .5 - centre) < reach}
        if covered & avoid:
            return (1, 0, 0, 0)
        busy = sum(row * SIZE + column in filled for row in covered for column in range(SIZE))
        far = min((abs(row + .5 - centre) for row in avoid), default=0)
        distance = abs(centre - near) if near is not None else 0
        return (0, distance, busy, -far)
    edge = 1.0 if big else .5
    return min((edge + step * .5 for step in range(round((SIZE - 2 * edge) * 2) + 1)), key=score)


def line_rows(line):
    """The row a line keeps clear of its stamp: a row's own; a column or diagonal crosses every row, so none."""
    rows = {cell // SIZE for cell in LINES[line]}
    return rows if len(rows) == 1 else set()


ONSETS = {"bl", "br", "ch", "ck", "cl", "cr", "dr", "fl", "fr", "gl", "gr", "ng", "ph", "pl", "pr", "sc", "sh", "sk",
          "sl", "sm", "sn", "sp", "st", "sw", "th", "tr", "wh", "wr"}


def _splits(before, after):
    pair = (before + after).lower()
    return pair.isalpha() and not set(pair) & set("aeiouy") and pair not in ONSETS


def _wrap(text, font, width, hyphens=False):
    """Words on lines no wider than width (a single word too wide stays whole), or with hyphens a word too wide for a
    line of its own breaks: "Cross-" / "dressing"."""
    lines = []
    for word in text.split():
        if lines and _width(font, lines[-1] + " " + word) <= width:
            lines[-1] += " " + word
            continue
        while hyphens and _width(font, word) > width and len(word) >= 6:
            cuts = [index for index in range(3, len(word) - 2) if _width(font, word[:index] + "-") <= width]
            if not cuts:
                break
            # Between two consonants that don't start a syllable together ("Super-powers", "Cross-dressing"), past
            # the word's first third, else as late as fits.
            between = [index for index in cuts if index >= len(word) * .35 and _splits(word[index - 1], word[index])]
            cut = (between or cuts)[-1]
            lines.append(word[:cut] + "-")
            word = word[cut:]
        lines.append(word)
    return lines


class Stage(PartyStage):
    HEADER, INFO, TURN = HEADER, INFO, TURN
    CLOCKED_PHASES = ("board", "call", "reveal", "results", "recap")
    SOUNDS = ("card_up", "tick_3", "tick_2", "tick_1", "hint", "stamp", "win", "tada")

    def __init__(self, player):
        super().__init__(player)
        self.now = 0.0          # the frame's time, for the labels' timing (set as each frame renders)
        self.label_sizes = {}   # (words, cell size, usual size) -> the size the key's words fit at

    def render(self, view, now, revision):
        self.now = now
        super().render(view, now, revision)

    def _since(self):
        return self.now - self.scene_start

    def header_text(self, view):
        return header_text(view, self._since())

    def info_text(self, view):
        return info_text(view, self.join_url)

    def _reserved_bottom(self, view, h):
        return round(h * INFO_SHARE) if view["phase"] in ("board", "call", "reveal", "results") else 0

    def turn_text(self, view):
        if view.get("tiebreak"):
            return "TIEBREAK"
        return f"#{view['round_number']}" if view.get("round_number") else None

    def _scene(self, view):
        return view["turn"], view["phase"], view.get("round_number")

    def _cover_cards(self, view):
        samples = view.get("rules_samples") or {}
        return [card for card in (view.get("call"), view.get("upcoming"), samples.get("call")) if card]

    def _animation(self, view, since):
        phase = view["phase"]
        if phase == "board":
            return int(since * 20) if since < BOARD_IN + .05 else -1
        if phase == "call":
            return int(since * 20) if since < PRESS + .05 else -1, self._ticking(view)
        if phase == "reveal":
            return int(since * 20) if since < BINGO_AT + PRESS + .05 else -1
        if phase == "results":
            return int(since * 20) if since < PRESS + .3 else -1
        if phase == "recap":
            return int(since * 15) if since < RECAP_DONE else -1
        return ()

    @staticmethod
    def _ticking(view):
        """The place clock's last three seconds: 3, 2, 1, else None."""
        if view["phase"] != "call" or view["paused"] or view["remaining"] is None or (view.get("timer_duration") or 0) <= 3:
            return None
        seconds = math.ceil(view["remaining"])
        return seconds if 1 <= seconds <= 3 else None

    def _sound(self, view, since):
        """A new board: a glockenspiel run. A call: a pop, and the clock's last three seconds tick. The reveal: the run
        as the key lights up, a stamp as the grids are stamped, the room cheering for a bingo. The results: a chord."""
        phase = view["phase"]
        if phase == "board":
            return "hint", 0
        if phase == "call":
            ticking = self._ticking(view)
            return (f"tick_{ticking}", ticking) if ticking else ("card_up", 0)
        if phase == "reveal":
            if view.get("new_bingos") and since >= BINGO_AT:
                return "win", 3
            if since >= STAMP_AT and any(row.get("result") and row["result"][0] is not None
                                         and not row.get("new_bingo") for row in view["players"]):
                return "stamp", 2
            return ("hint", 1) if since >= LIGHT_AT else None
        if phase == "results":
            return "tada", 0
        return None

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
        rows = view.get("players") or []
        call, key, grids = self._layout(area, len(rows))
        self._draw_call(canvas, view, call, since)
        self._draw_key(canvas, view, key, since)
        self._draw_grids(canvas, view, grids, since)

    # ── the lobby ─────────────────────────────────────────────────────────
    def lobby_rules(self, view):
        """How to play in three pictures: a call going on a square it fits, a right and a wrong pick at the reveal,
        and the three kinds of line."""
        samples = view.get("rules_samples") or {}
        if not samples.get("call"):
            return None
        players = max(len(view["seats"]), view["min_players"])
        needed = min(bingos_needed(players), players)
        calls = view["scoring"]["calls"]
        ending = f"A round ends after **{needed} bingo{'' if needed == 1 else 's'}**, or **{calls} calls**."
        rounds = view["ends"]["rounds"]
        if rounds:
            ending += f" The game ends after **{rounds} round{'' if rounds == 1 else 's'}**."
        return party_lobby.Rules(
            goal="Get **five anime in a row**: across, down or diagonal.",
            steps=(("Each call is an anime. **Tap a square it fits** before time's up.",
                    lambda canvas, box: self._rules_call(canvas, box, samples)),
                   ("Then the squares it fits light up. A **right pick** is **placed**; a **wrong pick** is "
                    "**missed**.", self._rules_picks),
                   ("Five in a line is a **bingo**. **Faster** bingos score **more**.",
                    self._rules_lines)),
            scoring=(("places", "**Each round:** bingos first, then by squares filled.", view["scoring"]["points"]),),
            ending=ending)

    def _rules_call(self, canvas, box, samples):
        """The call's cover, an arrow, and a corner of the board with the square it fits picked."""
        x0, y0, x1, y1 = box
        k = party_lobby.scale(self)
        avail = y1 - y0
        cell_w = round((x1 - x0) * .62 / 3)        # squares a little wider than tall, so whole words read
        cell_h = min(round(avail / 3), cell_w)
        grid_w, grid_h = 3 * cell_w, 3 * cell_h
        card_w = min(round((x1 - x0 - grid_w) * .6), round(avail * .9 * IMAGE_ASPECT))
        card_h = round(card_w / IMAGE_ASPECT)
        cx, cy = x0 + round(6 * k), round(y0 + (avail - card_h) / 2)
        self._card(canvas, cx, cy, card_w, card_h, card=samples["call"])
        gx0, gy0 = x1 - grid_w, round(y0 + (avail - grid_h) / 2)
        draw = ImageDraw.Draw(canvas)
        inset, room_w, room_h = round(3 * k), cell_w - 10 * k, cell_h - 10 * k
        pick = samples["pick"]
        px = min([self.fs(24)] + [self._label_size(text, room_w, room_h) for text in samples["squares"]])
        for index, text in enumerate(samples["squares"]):
            row, column = divmod(index, 3)
            rect = (gx0 + column * cell_w + inset, gy0 + row * cell_h + inset, gx0 + (column + 1) * cell_w - inset,
                    gy0 + (row + 1) * cell_h - inset)
            picked = index == pick
            draw.rectangle(rect, fill=(64, 64, 74, 255) if picked else EMPTY,
                           outline=WHITE if picked else (80, 80, 88, 255),
                           width=round(5 * k) if picked else max(1, round(k)))
            font = _font(px, text)      # one size for all, so none looks more important
            lines = _wrap(text, font, room_w)
            mx, my = (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2
            for number, line in enumerate(lines):
                draw.text((mx, my + (number - (len(lines) - 1) / 2) * px * 1.15), line, font=font, fill=WHITE,
                          anchor="mm")
        target_y = gy0 + cell_h * (pick // 3 + .5)
        party_lobby.arrow(draw, (cx + card_w + 8 * k, target_y), (gx0 - 3 * k, target_y), width=round(5 * k),
                          head=round(16 * k))

    def _rules_picks(self, canvas, box):
        """Two grids at the reveal: Mika's right pick filling its square, Jun's wrong one."""
        x0, y0, x1, y1 = box
        k = party_lobby.scale(self)
        font = _font(round(22 * k))
        chip_h, pad, gap = round(34 * k), round(8 * k), round(26 * k)
        side = min(y1 - y0 - chip_h - pad, round((x1 - x0 - gap) / 2))
        left = round((x0 + x1 - (2 * side + gap)) / 2)
        top = round(y0 + (y1 - y0 - side - chip_h - pad) / 2)
        name_a, name_b = party_lobby.SAMPLE_NAMES[:2]
        rows = ({"name": name_a, "filled": [0, 6, 7, 12, 19, 21], "result": [7, RIGHT]},
                {"name": name_b, "filled": [2, 12, 16, 24], "result": [8, WRONG]})
        for index, row in enumerate(rows):
            self._draw_grid(canvas, {"phase": "reveal"}, row, left + index * (side + gap), top, side, font, chip_h,
                            pad, STAMP_AT + PRESS, index)

    def _rules_lines(self, canvas, box):
        """A bingo each way: across, down and diagonal, traced in gold."""
        x0, y0, x1, y1 = box
        k = party_lobby.scale(self)
        draw = ImageDraw.Draw(canvas)
        gap, label_h = round(18 * k), round(30 * k)
        side = min(y1 - y0 - label_h, round((x1 - x0 - 2 * gap) / 3))
        left = round((x0 + x1 - (3 * side + 2 * gap)) / 2)
        top = round(y0 + (y1 - y0 - side - label_h) / 2)
        cell = side / SIZE
        ink = _panel_colors(False)[1]
        names = party_lobby.SAMPLE_NAMES
        kinds = (("ACROSS", tuple(range(10, 15)), names[0], (1, 8, 22)),
                 ("DOWN", tuple(2 + 5 * step for step in range(5)), names[1], (5, 9, 20)),
                 ("DIAGONAL", tuple(6 * step for step in range(5)), names[3], (3, 10, 21)))
        for index, (label, line, name, extra) in enumerate(kinds):
            gx = left + index * (side + gap)
            background, _dot = self.colors(name)
            for spot in range(SIZE * SIZE):
                r, c = divmod(spot, SIZE)
                rect = (round(gx + c * cell + 1), round(top + r * cell + 1), round(gx + (c + 1) * cell - 2),
                        round(top + (r + 1) * cell - 2))
                draw.rectangle(rect, fill=background if spot in line or spot in extra else EMPTY, outline=GRID_LINE)
            p0 = (gx + (line[0] % SIZE + .5) * cell, top + (line[0] // SIZE + .5) * cell)
            p1 = (gx + (line[-1] % SIZE + .5) * cell, top + (line[-1] // SIZE + .5) * cell)
            draw.line((p0, p1), fill=BLACK, width=round(cell * .34))
            draw.line((p0, p1), fill=GOLD, width=round(cell * .22))
            draw.text((gx + side / 2, top + side + label_h / 2 + 4 * k), label, font=_font(round(19 * k)), fill=ink,
                      anchor="mm")

    # ── layout ────────────────────────────────────────────────────────────
    def _name_px(self, count):
        return self.fs(24) if count <= 8 else self.fs(20)

    def _layout(self, area, count):
        """The call strip over the key at the left, the grids at the right: the key column as narrow as makes the
        grids bigger."""
        x0, y0, x1, y1 = area
        gap = round(self.fs(22))
        pad = round(self.fs(16))
        chip_h = round(self._name_px(count) * 1.3)
        best = None
        for share in KEY_SHARES:        # the widest key that leaves the grids a good size, else the biggest grids
            left = round((x1 - x0) * share)
            _cols, _rows, side = self._grid_shape(max(1, count), (x1 - x0) - left - gap, y1 - y0, chip_h, pad)
            if side >= self.fs(GRID_GOOD):
                best = (left, side)
                break
            if best is None or side > best[1] + 1:
                best = (left, side)
        left = best[0]
        strip = round(min(left * .44, (y1 - y0) * .43))
        return ((x0, y0, x0 + left, y0 + strip), (x0, y0 + strip + gap, x0 + left, y1),
                (x0 + left + gap, y0, x1, y1))

    @staticmethod
    def _grid_shape(count, width, height, chip_h, pad):
        """The number of columns that makes the grids biggest: (columns, rows, grid side)."""
        best = None
        for cols in range(1, 7):
            rows = math.ceil(count / cols)
            col_w = (width - pad * (cols + 1)) / cols
            row_h = (height - pad * (rows + 1)) / rows
            side = min(col_w, row_h - chip_h - pad * .4)
            if best is None or side > best[2]:
                best = (cols, rows, side)
        return best

    # ── the call ──────────────────────────────────────────────────────────
    def _draw_call(self, canvas, view, box, since):
        """The call as a strip: cover, call number, title and quick facts at the reveal."""
        draw = ImageDraw.Draw(canvas)
        ink = self._panel(draw, box)
        x0, y0, x1, y1 = box
        pad = round(self.fs(16))
        phase = view["phase"]
        call = view.get("call")
        card_h = (y1 - y0) - 2 * pad
        card_w = round(card_h * .7)
        text_x = x0 + 2 * pad + card_w
        text_w = (x1 - x0) - 3 * pad - card_w
        small = _font(self.fs(19))
        if call:
            appear = _smooth(since / PRESS) if phase == "call" else 1.0
            drop = round((1 - appear) * card_h * .2)
            self._card(canvas, x0 + pad, y0 + pad - drop, card_w, card_h, card=call, thick=True, fast=appear < 1)
            self.hitboxes.append(((x0 + pad, y0 + pad, x0 + pad + card_w, y0 + pad + card_h), call))
        else:
            self._card(canvas, x0 + pad, y0 + pad, card_w, card_h, face_down=True, thick=True)
        draw = ImageDraw.Draw(canvas)
        y = y0 + pad
        if phase in ("board", "results"):
            draw.text((text_x, y), f"ROUND {view.get('round_number') or 1}", font=small, fill=_mid_ink(), anchor="lt")
            y += self.fs(30)
            title = "A NEW BOARD" if phase == "board" else "ROUND OVER"
            font, title = _fit(title, self.fs(34), 10, text_w)
            draw.text((text_x, y), title, font=font, fill=ink, anchor="lt")
            y += round(font.size * 1.4)
            note = (f"{bingos_text(view['needed']).lower()} end the round" if phase == "board"
                    else f"{view.get('call_number', 0)} calls · {bingos_text(view.get('bingos', 0)).lower()}")
            font, note = _fit(note, self.fs(22), 9, text_w)
            draw.text((text_x, y), note, font=font, fill=_mid_ink(), anchor="lt")
            return
        draw.text((text_x, y), f"CALL {view.get('call_number', 0)} OF {view.get('call_limit', 0)}", font=small,
                  fill=_mid_ink(), anchor="lt")
        y += self.fs(30)
        details = []
        if phase == "reveal" and since >= RESULT_AT:
            for text, px, fill in ((" · ".join(view.get("facts") or ()), self.fs(23), ink),
                                   (view.get("genres") or "", self.fs(19), _mid_ink())):
                if text:
                    font, text = _fit(text, px, 9, text_w)
                    details.append((font, text, fill))
        gap = max(3, round(pad * .4))
        details_h = gap + sum(round(font.size * 1.25) for font, _, _ in details) if details else 0
        title_room = y1 - pad - y - details_h
        title = (call or {}).get("title", "")
        title_font = _font(min(self.fs(34), max(10, int(title_room / 1.15))), title)
        lines = _wrap(title, title_font, text_w)
        if len(lines) > 1 and 2 * round(title_font.size * 1.15) > title_room:
            title_font = _font(max(10, int(title_room / 2.3)), title)
            lines = _wrap(title, title_font, text_w)
        if len(lines) > 2:
            lines = lines[:2]
            lines[1] = _fit(lines[1] + "…", title_font.size, title_font.size, text_w)[1]
        for line in lines:
            font, line = _fit(line, title_font.size, round(title_font.size * .7), text_w)
            draw.text((text_x, y), line, font=font, fill=ink, anchor="lt")
            y += round(title_font.size * 1.15)
        if details:
            y += gap
            for font, text, fill in details:
                draw.text((text_x, y), text, font=font, fill=fill, anchor="lt")
                y += round(font.size * 1.25)
        elif phase == "call":
            y += self.fs(10)
            draw.text((text_x, y), "Facts at the reveal", font=_font(self.fs(20)), fill=_mid_ink(), anchor="lt")

    # ── the answer key ────────────────────────────────────────────────────
    def _draw_key(self, canvas, view, box, since):
        """The shared board, every square named: the squares the call fits light up gold at the reveal."""
        draw = ImageDraw.Draw(canvas)
        ink = self._panel(draw, box)
        board = view.get("board") or [None] * (SIZE * SIZE)
        x0, y0, x1, y1 = box
        pad = round(self.fs(12))
        cell_w = ((x1 - x0) - 2 * pad) / SIZE
        cell_h = ((y1 - y0) - 2 * pad) / SIZE
        gap = max(3, round(cell_w * .05))
        lit = set(view.get("fits") or ()) if view["phase"] == "reveal" and since >= LIGHT_AT else set()
        appear = _smooth(since / BOARD_IN) if view["phase"] == "board" else 1.0
        room, room_h = cell_w - gap - 10, cell_h - gap - 10
        sizes = [self._label_size(square["text"], room, room_h) for square in board if square]
        common = sorted(sizes)[len(sizes) // 4] if sizes else self.fs(24)   # one size for most; a long one shrinks
        for cell in range(SIZE * SIZE):
            row, column = divmod(cell, SIZE)
            left, top = x0 + pad + column * cell_w + gap / 2, y0 + pad + row * cell_h + gap / 2
            rect = (round(left), round(top), round(left + cell_w - gap), round(top + cell_h - gap))
            middle = ((rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2)
            if cell == MID:
                draw.rectangle(rect, fill=WILD, outline=ink, width=2)
                big = _fit("WILD", self.fs(28), 9, room)[0]
                note = _fit("Any anime", self.fs(17), 8, room)[0]
                draw.text((middle[0], middle[1] - big.size * .4), "WILD", font=big, fill=WHITE, anchor="mm")
                draw.text((middle[0], middle[1] + big.size * .55), "Any anime", font=note, fill=(200, 200, 210, 255),
                          anchor="mm")
                continue
            on = cell in lit
            draw.rectangle(rect, fill=GOLD if on else EMPTY, outline=WHITE if on else (80, 80, 88, 255),
                           width=4 if on else 1)
            square = board[cell]
            if not square or appear <= 0:
                continue
            text = square["text"]
            px = self._label_size(text, room, room_h)
            hyphens = px < common * HYPHEN_BELOW     # a long word breaks rather than shrink far below the rest
            if hyphens:
                px = self._label_size(text, room, room_h, hyphens=True)
            px = min(common, px)
            font = _font(px, text)
            lines = _wrap(text, font, room, hyphens)
            fill = BLACK if on else (*WHITE[:3], round(255 * appear))
            for index, line in enumerate(lines):
                y = middle[1] + (index - (len(lines) - 1) / 2) * px * 1.15
                draw.text((middle[0], y), line, font=font, fill=fill, anchor="mm")

    def _label_size(self, text, width, height, hyphens=False):
        """The biggest size a square's words fit its cell at, wrapped (up to the key's usual size)."""
        key = (text, round(width), round(height), self.fs(24), hyphens)
        if key not in self.label_sizes:
            if len(self.label_sizes) > 400:
                self.label_sizes.clear()
            self.label_sizes[key] = 9
            for px in range(self.fs(24), 8, -1):
                font = _font(px, text)
                lines = _wrap(text, font, width, hyphens)
                if len(lines) * px * 1.15 <= height and all(_width(font, line) <= width for line in lines):
                    self.label_sizes[key] = px
                    break
        return self.label_sizes[key]

    # ── the grids ─────────────────────────────────────────────────────────
    def _draw_grids(self, canvas, view, box, since):
        rows = view.get("players") or []
        draw = ImageDraw.Draw(canvas)
        self._panel(draw, box)
        if not rows:
            return
        x0, y0, x1, y1 = box
        pad = round(self.fs(16))
        font = _font(self._name_px(len(rows)))
        chip_h = round(font.size * 1.3)
        cols, grid_rows, side = self._grid_shape(len(rows), x1 - x0, y1 - y0, chip_h, pad)
        row_h = side + chip_h + pad * .4
        col_gap = ((x1 - x0) - cols * side) / (cols + 1)       # spare room shared evenly: edges and gaps alike
        row_gap = ((y1 - y0) - grid_rows * row_h) / (grid_rows + 1)
        for index, row in enumerate(rows):
            column, line = index % cols, index // cols
            left = x0 + col_gap + column * (side + col_gap)
            top = y0 + row_gap + line * (row_h + row_gap)
            self._draw_grid(canvas, view, row, left, top, side, font, chip_h, pad, since, index)

    def _draw_name(self, draw, row, left, mid, side, font, ready):
        """The name: outlined while they think, filled otherwise. A long name shrinks before it's cut short."""
        name = row["name"]
        room = side - font.size * .9
        label = name + " · AWAY" if row.get("away") else name
        name_font, text = _fit(label, font.size, round(font.size * .68), room)
        if row.get("deciding") or row.get("away"):
            chip_w = round(_width(name_font, text)) + round(font.size * .9)
            half = round(font.size * .62)
            draw.rectangle((round(left), round(mid - half), round(left) + chip_w, round(mid + half)), outline=_mid_ink(),
                           width=2)
            draw.text((left + round(font.size * .45), mid), text, font=name_font, fill=_mid_ink(), anchor="lm")
            return
        chip_w = self._name_chip(draw, round(left), mid, name, name_font, label=text)
        if ready:
            half = round(name_font.size * .62)
            draw.rectangle((round(left), round(mid - half), round(left) + chip_w, round(mid + half)),
                           outline=READY, width=max(1, round(name_font.size * .09)))

    def _draw_grid(self, canvas, view, row, left, top, side, font, chip_h, pad, since, index):
        draw = ImageDraw.Draw(canvas)
        phase = view["phase"]
        ready = phase == "call" and row.get("placed") and not row.get("away")
        self._draw_name(draw, row, left, top + chip_h / 2, side, font, ready)
        cell = side / SIZE
        grid_top = top + chip_h + pad * .4
        bounds = (round(left), round(grid_top), round(left + side), round(grid_top + side))
        background, dot = self.colors(row["name"])
        filled = set(row.get("filled") or ())
        result = row.get("result") if phase == "reveal" else None
        showing = result is not None and since >= RESULT_AT
        pick, outcome = result if result else (None, None)
        if showing or not result:
            shown = filled
        else:       # before the picks show, a square this call filled is still empty
            shown = filled - ({pick} if outcome in (RIGHT, FREE) else set())
        line_w = max(2, round(cell * .1))
        for spot in range(SIZE * SIZE):
            r, c = divmod(spot, SIZE)
            rect = (round(left + c * cell + 1), round(grid_top + r * cell + 1), round(left + (c + 1) * cell - 2),
                    round(grid_top + (r + 1) * cell - 2))
            fill = background if spot in shown else WILD if spot == MID else EMPTY
            draw.rectangle(rect, fill=fill, outline=GRID_LINE, width=1)
            if showing and spot == pick:
                if outcome in (RIGHT, FREE):
                    draw.rectangle(rect, fill=background, outline=WHITE, width=line_w)
                elif outcome == WRONG:
                    draw.rectangle(rect, fill=RED, outline=WHITE, width=line_w)
                    inset = cell * .25
                    draw.line((rect[0] + inset, rect[1] + inset, rect[2] - inset, rect[3] - inset), fill=WHITE,
                              width=line_w)
                    draw.line((rect[0] + inset, rect[3] - inset, rect[2] - inset, rect[1] + inset), fill=WHITE,
                              width=line_w)
            if spot in shown:
                radius = cell * .14
                mx, my = (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2
                draw.ellipse((mx - radius, my - radius, mx + radius, my + radius), fill=dot)

        if ready:
            x0, y0, x1, y1 = bounds
            canvas.alpha_composite(Image.new("RGBA", (x1 - x0, y1 - y0), (0, 0, 0, 135)), (x0, y0))
            self._stamp(canvas, "READY", (left + side / 2, grid_top + side / 2), READY, BLACK,
                        max(12, round(cell * .73)), 0, bounds)

        # Bingo lines in gold: an old bingo all along, a new one once it's traced in.
        new_bingo = row.get("new_bingo") and phase == "reveal"
        lines = row.get("lines") or []
        if lines and (not new_bingo or since >= BINGO_AT):
            trace = _smooth((since - BINGO_AT) / PRESS) if new_bingo else 1.0
            for line in lines:
                first, last = LINES[line][0], LINES[line][-1]
                p0 = (left + (first % SIZE + .5) * cell, grid_top + (first // SIZE + .5) * cell)
                p1 = (left + (last % SIZE + .5) * cell, grid_top + (last // SIZE + .5) * cell)
                p1 = (p0[0] + (p1[0] - p0[0]) * trace, p0[1] + (p1[1] - p0[1]) * trace)
                draw.line((p0, p1), fill=BLACK, width=round(cell * .34))
                draw.line((p0, p1), fill=GOLD, width=round(cell * .22))

        stamp = self._stamp_for(view, row, since, pick, outcome)
        if stamp:
            text, fill, ink, big, avoid, at = stamp
            press = _smooth((since - at) / PRESS) if at is not None else 1.0
            if press <= 0:
                return
            px = max(12, round(cell * (.68 if big else .5)))
            near = pick // SIZE + .5 if pick is not None else None
            x = left + (pick % SIZE + .5) * cell if pick is not None else left + side / 2
            y = grid_top + stamp_row(shown, avoid, big, near) * cell
            if near is not None and not big:
                bounds = (bounds[0], round(y - cell * .48), bounds[2], round(y + cell * .48))
            self._stamp(canvas, text, (x, y), fill, ink, px, -6 if index % 2 else 5, bounds,
                        scale=1 + .5 * (1 - press), alpha=press)

    def _stamp_for(self, view, row, since, pick, outcome):
        """The grid's one stamp now: (text, fill, ink, big, rows to keep clear, when it presses on), or None."""
        phase = view["phase"]
        lines = row.get("lines") or []
        kept = set().union(*(line_rows(line) for line in lines)) if lines else set()
        if phase == "results" and row.get("result_row"):
            result = row["result_row"]
            text = f"{ordinal(result['place'])} · +{points_text(result['points'])}"
            gold = result["bingo"] or result["place"] == 1
            return text, GOLD if gold else GREY, BLACK if gold else WHITE, True, kept, 0.0
        if row.get("bingo") and not (phase == "reveal" and row.get("new_bingo")):
            return f"BINGO! · {ordinal(row['bingo'])}", GOLD, BLACK, False, kept, None
        if phase == "reveal" and pick is not None:
            if row.get("new_bingo"):
                if since < BINGO_AT:
                    return None
                return f"BINGO! · {ordinal(row['bingo'])}", GOLD, BLACK, True, kept | {pick // SIZE}, BINGO_AT
            if since < STAMP_AT:
                return None
            avoid = {pick // SIZE}
            if outcome in (RIGHT, FREE):
                return "PLACED", GREEN, WHITE, False, avoid, STAMP_AT
            if outcome == WRONG:
                return "MISSED", RED, WHITE, False, avoid, STAMP_AT
        return None

    def _stamp(self, canvas, text, center, fill, ink, px, angle, bounds, scale=1.0, alpha=1.0):
        """A label pressed on at an angle, on its own colour with a white edge."""
        px = max(8, round(px * scale))
        font = _font(px, text)
        pad = round(px * .35)
        layer = Image.new("RGBA", (round(_width(font, text)) + 2 * pad + 8, round(px * 1.5) + 8))
        draw = ImageDraw.Draw(layer)
        draw.rectangle((4, 4, layer.width - 5, layer.height - 5), fill=(*fill[:3], 240), outline=WHITE,
                       width=max(3, px // 12))
        draw.text((layer.width / 2, layer.height / 2), text, font=font, fill=ink, anchor="mm")
        layer = layer.rotate(angle, expand=True, resample=Image.Resampling.BICUBIC)
        x0, y0, x1, y1 = bounds
        layer.thumbnail((x1 - x0, y1 - y0), Image.Resampling.LANCZOS)
        if alpha < 1:
            layer.putalpha(layer.getchannel("A").point(lambda value: round(value * alpha)))
        x = max(x0, min(x1 - layer.width, round(center[0] - layer.width / 2)))
        y = max(y0, min(y1 - layer.height, round(center[1] - layer.height / 2)))
        canvas.alpha_composite(layer, (x, y))
