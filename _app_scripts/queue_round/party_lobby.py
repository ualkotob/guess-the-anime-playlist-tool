"""The lobby's how to play, in pictures. People skip a page of rules, but a goal, a few pictures and a line under each
get read: so the goal runs across the top, then two to four numbered steps (a picture made from the game's own board
over a caption each), and along the bottom the scoring, the game's end when it means something, and the players (by
team in a team game). The fuller rules stay on the player page and in the tutorial.

A game's stage opts in by returning a Rules from its lobby_rules(view); the others keep the text layout. The steps
are static: their pictures show sample anime (from the game's own pool) and sample names, not the room's players.

The player page shows the same: page_rules gives the text, and page_pictures the steps' pictures in the page's colours.
The scoreboard's rules, up for the whole game, are its goal and scoring (scoreboard_rules).

Sizes are written at 1080p and scale with the screen.
"""

from dataclasses import dataclass
from io import BytesIO
import math

from PIL import Image, ImageDraw

from _app_scripts.queue_round.party_game import place_points
from _app_scripts.queue_round.party_stage import (_draw_rich_line, _fit, _font, _panel_colors, _rich_lines, _width,
                                                  page_colors)

BLACK = (0, 0, 0, 255)
WHITE = (255, 255, 255, 255)
SAMPLE_NAMES = ("Mika", "Jun", "Sora", "Rei", "Kai", "Nao")      # the players in the pictures
PICKED = (255, 196, 40, 255)       # the frame round a choice picked in a picture
MOST_TILES = 5          # place tiles in the scoring box: past this, the first three, "…" and the last paid place
PLAYERS_TALLEST = 200   # the bottom row grows to fit the players up to this; past it the names shrink
BOTTOM_LEAST = 124
PAGE_BOX = (404, 236)   # a step's picture on the player page, in 1080p sizes (about a screen step's)...
PAGE_ZOOM = 2           # ...drawn twice that size, for sharp screens
PAGE_CARD = (36, 36, 36)        # the player page's colours: a step's card (#242424), its text...
PAGE_INK = (255, 255, 255)
PAGE_INVERSE = ((221, 221, 221), (17, 17, 17))     # ...and its light chips (#ddd, #111)
SCOREBOARD_LINE = 34    # characters: the scoreboard widens to its longest line, and the example rules are about this wide


@dataclass(frozen=True)
class Rules:
    """A game's lobby. steps: (caption, picture) each, picture(canvas, box) drawing the step's picture in box.
    scoring rows: ("pts", points, text) for a +N PTS chip (points a number, or (least, most) for a range) and what
    earns it; ("places", text, first place's points)
    for a line and a tile for each paid place (from the room's player count); ("text", text). ending: how the game
    ends, or None when it plays on until the host ends it (which goes without saying). **text** is bold."""
    goal: str
    steps: tuple
    scoring: tuple = ()
    ending: str = None


def quarters(points):
    """The range a quarter_points role can score, for its chip: (points, 4 × points); 0 when it's off."""
    return (points, 4 * points) if points else 0


def pts_text(points):
    """A scoring chip's text: +1 PT, +3 PTS, or a range, +1–4 PTS."""
    if isinstance(points, tuple):
        return f"+{points[0]}–{points[1]} PTS"
    return f"+{points} PT{'' if points == 1 else 'S'}"


def game_end(view):
    """The view's end condition worth a box, or None when the game plays on until the host ends it."""
    ends = view.get("ends") or {}
    return ends["text"] if ends.get("rounds") or ends.get("target") else None


def ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def ladder(count, top):
    """The paid places for count players, equal ones grouped: [("2nd–3rd", 6), ...]; a long list keeps its first
    three, an ("…", None) and its last paid group."""
    points = [place_points(count - place, count - 1, top) for place in range(1, count + 1)]
    groups = []
    for place, value in enumerate(points, 1):
        if not value:
            break
        if groups and groups[-1][2] == value:
            groups[-1][1] = place
        else:
            groups.append([place, place, value])
    tiles = [(ordinal(a) if a == b else f"{ordinal(a)}–{ordinal(b)}", value) for a, b, value in groups]
    return tiles if len(tiles) <= MOST_TILES else tiles[:3] + [("…", None)] + tiles[-1:]


def scale(stage):
    """Sizes written at 1080p times this give the screen's."""
    return stage.modifier / .75


def text_height(text, px, width):
    return len(_rich_lines(text, px, width)[0]) * round(px * 1.25)


def rich(draw, box, text, px, ink, align="left", valign="top", min_px=10):
    """Bold-marked text wrapped in box, shrinking (down to min_px) until it fits; returns the y under it."""
    x0, y0, x1, y1 = box
    while True:
        lines, fonts, space = _rich_lines(text, px, max(1, x1 - x0))
        line_h = round(px * 1.25)
        if len(lines) * line_h <= y1 - y0 or px <= min_px:
            break
        px -= 1
    y = y0 + ((y1 - y0 - len(lines) * line_h) // 2 if valign == "middle" else 0)
    for line in lines:
        width = sum(sum(_width(fonts[bold], part) for part, bold in word) for word in line) + space * (len(line) - 1)
        x = x0 + ((x1 - x0 - width) / 2 if align == "center" else 0)
        _draw_rich_line(draw, x, y, line, fonts, space, ink)
        y += line_h
    return y


def arrow(draw, p0, p1, width=6, head=20):
    """A white arrow with a dark edge, so it reads on any panel."""
    angle = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
    cos, sin = math.cos(angle), math.sin(angle)
    edge = max(2, round(width / 2))
    for fill, grow in ((BLACK, edge), (WHITE, 0)):
        size = head + grow * 2
        tip = (p1[0] + cos * grow, p1[1] + sin * grow)
        base = (tip[0] - size * cos, tip[1] - size * sin)
        draw.line((p0[0] - cos * grow, p0[1] - sin * grow, base[0], base[1]), fill=fill, width=width + 2 * grow)
        draw.polygon([tip, (base[0] + size * .62 * sin, base[1] - size * .62 * cos),
                      (base[0] - size * .62 * sin, base[1] + size * .62 * cos)], fill=fill)


def centred_chip(stage, draw, cx, mid, name, px, label=None):
    """A name chip centred on cx; returns its width."""
    font = _font(px)
    width = round(_width(font, label or name)) + 2 * round(px * .45)
    stage._name_chip(draw, round(cx - width / 2), mid, name, font, label=label)
    return width


def pts_chip(stage, draw, x, mid, points, px):
    """A small +N chip on the inverse colours, as the round's scores show; returns its width."""
    font = _font(px)
    text = f"+{points}"
    width = round(_width(font, text)) + round(px * .7)
    half = round(px * .62)
    ink = stage._panel(draw, (round(x), round(mid - half), round(x + width), round(mid + half)), inverse=True)
    draw.text((x + width / 2, mid), text, font=font, fill=ink, anchor="mm")
    return width


def button(stage, draw, box, text, sub=None):
    """A choice as the player page shows it, with a smaller line under it. A long text shrinks, then is cut short."""
    ink = stage._panel(draw, box, inverse=True)
    x0, y0, x1, y1 = box
    height = y1 - y0
    room = x1 - x0 - 2 * max(4, round(height * .2))
    most = height * (.34 if sub else .42)
    font, text = _fit(text, max(8, most), max(8, round(most * .7)), room)
    if sub:
        draw.text(((x0 + x1) / 2, y0 + height * .38), text, font=font, fill=ink, anchor="mm")
        draw.text(((x0 + x1) / 2, y0 + height * .75), sub, font=_font(max(8, round(height * .2))),
                  fill=(*ink[:3], 200), anchor="mm")
    else:
        draw.text(((x0 + x1) / 2, (y0 + y1) / 2), text, font=font, fill=ink, anchor="mm")


def choices(stage, canvas, box, titles, labels, picked):
    """Three choices as the player page shows them, one under the other with a label under each title, the picked
    one framed in gold."""
    x0, y0, x1, y1 = box
    k = scale(stage)
    draw = ImageDraw.Draw(canvas)
    gap = round(12 * k)
    width = min(x1 - x0 - round(16 * k), round(440 * k))
    left = round((x0 + x1 - width) / 2)
    row_h = min(round(78 * k), (y1 - y0 - (len(titles) - 1) * gap - round(8 * k)) // len(titles))
    top = round(y0 + (y1 - y0 - len(titles) * row_h - (len(titles) - 1) * gap) / 2)
    for index, (title, label) in enumerate(zip(titles, labels)):
        y = top + index * (row_h + gap)
        button(stage, draw, (left, y, left + width, y + row_h), title, label)
        if index == picked:
            stage._frame(draw, left, y, width, row_h, PICKED)


def draw(stage, canvas, view, area, rules):
    _Lobby(stage, view, rules).draw(canvas, area)


def places_count(view):
    """The places the scoring tiles show: one for each player, and at least as many as the game needs."""
    return max(len(view["seats"]), view["min_players"])


def page_rules(view, rules):
    """The screen's how to play for the player page, as JSON: the goal, the steps' captions, the scoring rows
    ({"pts", "text"}, {"text", "places": [[place, points]]} for the room, or {"text"}) and the game's end."""
    rows = []
    for row in rules.scoring:
        if row[0] == "pts":
            points = row[1]
            rows.append({"pts": f"{points[0]}–{points[1]}" if isinstance(points, tuple) else points, "text": row[2]})
        elif row[0] == "places":
            rows.append({"text": row[1], "places": [list(tile) for tile in ladder(places_count(view), row[2])],
                         "top": row[2]})
        else:
            rows.append({"text": row[1]})
    return {"goal": rules.goal, "steps": [caption for caption, _picture in rules.steps], "scoring": rows,
            "ending": rules.ending, "min_players": view["min_players"]}


def for_room(doc, players):
    """A page_rules doc with its place tiles for a room of this many players (browsing the games between them)."""
    count = max(players, doc.get("min_players") or 0)
    return {**doc, "scoring": [{**row, "places": [list(tile) for tile in ladder(count, row["top"])]}
                               if "top" in row else row for row in doc["scoring"]]}


def _scoreboard_lines(text, rest=""):
    """Bold-marked text in lines the scoreboard's width, those after the first starting with rest. Bold that carries
    on over a line ends and starts again, as the scoreboard styles each line alone."""
    lines, line, size, bold = [], "", 0, False
    for word in text.split(" "):
        length = len(word.replace("**", ""))
        if line and size + 1 + length > SCOREBOARD_LINE:
            lines.append(line + ("**" if bold else ""))
            line, size = ("**" if bold else "") + word, length
        elif line:
            line, size = f"{line} {word}", size + 1 + length
        else:
            line, size = word, length
        if word.count("**") % 2:
            bold = not bold
    return [rest * bool(index) + one for index, one in enumerate([*lines, line])]


def scoreboard_rules(title, doc):
    """A page_rules doc as rules for the scoreboard, in its markdown: the game's name, its goal and its scoring."""
    lines = [f"# **__{title.upper()}:__**", *_scoreboard_lines(doc["goal"]), "####### "]     # (a small gap)
    for row in doc["scoring"]:
        if row.get("pts") is None:
            lines += _scoreboard_lines(row["text"])
        else:
            unit = "PT" if row["pts"] == 1 else "PTs"
            lines += _scoreboard_lines(f"**{row['pts']} {unit}** " + row["text"].replace("**", ""), rest="> ")
        if row.get("places"):       # a place and its points stay on one line
            places = [f"{place}\u00a0**{points}**" if points else place for place, points in row["places"]]
            lines += ["> " + line for line in _scoreboard_lines(", ".join(places))]
    return "\n".join(lines)


def page_pictures(stage, rules):
    """The steps' pictures in the player page's colours, one under the other in one image, so a page loads them all
    with one request: WebP bytes. Draws with the stage (on its thread), putting back its screen sizes after."""
    width, height = (size * PAGE_ZOOM for size in PAGE_BOX)
    sheet = Image.new("RGB", (width, height * len(rules.steps)), PAGE_CARD)
    saved = getattr(stage, "modifier", None), getattr(stage, "border", None), stage.hitboxes
    stage.modifier, stage.border, stage.hitboxes = .75 * PAGE_ZOOM, 4 * PAGE_ZOOM, []
    inset = max(2, stage.border) + max(3, round(stage.border * 1.5))     # a frame round a card at the edge shows whole
    try:
        with page_colors(PAGE_CARD, PAGE_INK, *PAGE_INVERSE):
            for index, (_caption, picture) in enumerate(rules.steps):
                canvas = Image.new("RGBA", (width, height))
                picture(canvas, (inset, inset, width - inset, height - inset))
                sheet.paste(canvas, (0, index * height), canvas)
    finally:
        stage.modifier, stage.border, stage.hitboxes = saved
    data = BytesIO()
    sheet.save(data, "WEBP", quality=80, method=4)
    return data.getvalue()


class _Lobby:
    def __init__(self, stage, view, rules):
        self.stage, self.view, self.rules = stage, view, rules
        self.k = scale(stage)
        self.names = [seat["name"] for seat in view["seats"]]
        teams = [team for team in view.get("teams") or () if team["players"]]
        self.teams = teams if teams and self.names else None
        self.count = places_count(view)
        missing = view["min_players"] - view["active_players"]
        # The footer shows the join address, so the count still needed lives in the players box.
        self.need = f"Need {missing} more to start" if missing > 0 and stage.join_url else ""

    def s(self, value):
        return round(value * self.k)

    def draw(self, canvas, area):
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = area
        gap, pad = self.s(18), self.s(22)
        boxes, bottom_h = self.bottom_row(x0, x1, gap)

        goal = self.rules.goal
        goal_w = self.tag(None, 0, 0, "GOAL")
        goal_x, goal_right = x0 + 2 * pad + goal_w, x1 - pad
        goal_px = self.s(38)
        while goal_px > self.s(30) and text_height(goal, goal_px, goal_right - goal_x) > round(goal_px * 1.25):
            goal_px -= 1
        goal_h = max(self.s(92), text_height(goal, goal_px, goal_right - goal_x) + self.s(30))
        ink = self.stage._panel(draw, (x0, y0, x1, y0 + goal_h))
        self.tag(draw, x0 + pad, y0 + (goal_h - self.tag_h()) // 2, "GOAL")
        rich(draw, (goal_x, y0 + self.s(8), goal_right, y0 + goal_h - self.s(8)), goal, goal_px, ink, valign="middle")

        steps = self.rules.steps
        count = len(steps)
        top, bottom = y0 + goal_h + gap, y1 - bottom_h - gap
        panel_w = (x1 - x0 - (count - 1) * gap) / count
        cap_px = self.s(28 if count <= 3 else 25)
        line_h = round(cap_px * 1.25)
        inset = self.s(18)
        cap_lines = max(len(_rich_lines(caption, cap_px, max(1, round(panel_w) - 2 * inset))[0])
                        for caption, _picture in steps)
        cap_h = max(2, cap_lines) * line_h + self.s(10)
        for index, (caption, picture) in enumerate(steps):
            px0 = round(x0 + index * (panel_w + gap))
            px1 = round(px0 + panel_w)
            draw = ImageDraw.Draw(canvas)
            ink = self.stage._panel(draw, (px0, top, px1, bottom))
            cap_top = bottom - self.s(10) - cap_h
            rich(draw, (px0 + inset, cap_top, px1 - inset, bottom - self.s(10)), caption, cap_px, ink, align="center",
                 valign="middle")
            box = (px0 + self.s(16), top + self.s(54), px1 - self.s(16), cap_top - self.s(6))
            if box[3] - box[1] >= self.s(40) and box[2] - box[0] >= self.s(60):     # (a tiny screen: words only)
                picture(canvas, box)
            self.number(ImageDraw.Draw(canvas), px0, top, index + 1)

        draw = ImageDraw.Draw(canvas)
        for kind, bx0, bx1 in boxes:
            box = (bx0, y1 - bottom_h, bx1, y1)
            if kind == "scoring":
                self.scoring_box(draw, box)
            elif kind == "end":
                self.end_box(draw, box)
            elif self.teams:
                self.teams_box(draw, box)
            else:
                self.players_box(draw, box)

    # ── the bottom row ────────────────────────────────────────────────────
    def bottom_row(self, x0, x1, gap):
        """The scoring box as narrow as its rows allow, the game's end (in its own box) as narrow as fits, and the
        players with the rest: [(kind, left, right)] and the row's height."""
        area_w = x1 - x0
        ending = self.rules.ending
        score_cap = area_w - self.s(340) - gap - (self.s(300) + gap if ending else 0)
        measure = lambda width: self.scoring_box(None, (0, 0, width, 0))     # noqa: E731
        height = measure(score_cap)
        step = max(1, self.s(10))
        score_w = next((width for width in range(self.s(300), score_cap, step) if measure(width) <= height),
                       score_cap)
        boxes = [("scoring", x0, x0 + score_w)]
        left = x0 + score_w + gap
        if ending:
            fewest = self.end_box(None, (0, 0, self.s(420), 0))     # as few lines as 420 px allows
            end_w = next((width for width in range(self.s(260), self.s(560), step)
                          if self.end_box(None, (0, 0, width, 0)) <= fewest), self.s(560))
            height = max(height, self.end_box(None, (0, 0, end_w, 0)))
            boxes.append(("end", left, left + end_w))
            left += end_w + gap
        boxes.append(("players", left, x1))
        players = self.teams_height() if self.teams else self.players_height(x1 - left)
        return boxes, max(height, min(players, self.s(PLAYERS_TALLEST)), self.s(BOTTOM_LEAST))

    def scoring_box(self, draw, box):
        """The SCORING tag, then its rows across the box. Draws it in box (with no draw, only measures it): returns
        the height it needs."""
        x0, y0, x1, y1 = box
        stage, s = self.stage, self.s
        pad, px = s(22), s(26)
        line_h = round(px * 1.25)
        ink = stage._panel(draw, box) if draw else None
        tag_y = y0 + s(18)
        self.tag(draw, x0 + pad, tag_y, "SCORING")
        y = tag_y + self.tag_h() + s(14)
        rx, right = x0 + pad, x1 - pad
        chip_font = _font(s(23))
        chip_w = round(max(_width(chip_font, text) for text in
                           ["+3 PTS"] + [pts_text(row[1]) for row in self.rules.scoring if row[0] == "pts"])) + s(22)
        for row in self.rules.scoring:
            if row[0] == "text":
                text_h = text_height(row[1], px, right - rx)
                if draw:
                    rich(draw, (rx, y, right, y + text_h + 4), row[1], px, (*ink[:3], 215))
                y += text_h + s(10)
            elif row[0] == "pts":
                _kind, points, text = row
                tx = rx + chip_w + s(14)
                text_h = text_height(text, px, right - tx)
                if draw:
                    chip_ink = stage._panel(draw, (rx, y, rx + chip_w, y + line_h), inverse=True)
                    draw.text((rx + chip_w / 2, y + line_h / 2), pts_text(points), font=chip_font, fill=chip_ink,
                              anchor="mm")
                    rich(draw, (tx, y, right, y + text_h + 4), text, px, ink)
                y += max(line_h, text_h) + s(10)
            else:
                y = self.places_row(draw, row[1], ladder(self.count, row[2]), rx, right, y, ink)
        return y + s(8) - y0

    def places_row(self, draw, text, places, rx, right, y, ink):
        """A line, and a tile for each paid place: beside it if they fit, else under it. Returns the y under them."""
        s = self.s
        px = s(26)
        line_h = round(px * 1.25)
        tile_h, tile_gap = s(62), s(10)
        label_font = _font(s(18))
        tiles = [(place, points, s(40) if points is None else max(s(82), round(_width(label_font, place.upper())) + s(20)))
                 for place, points in places]
        tiles_w = sum(width for *_, width in tiles) + tile_gap * (len(tiles) - 1)
        lines, fonts, space = _rich_lines(text, px, 10 ** 6)
        text_w = round(sum(sum(_width(fonts[bold], part) for part, bold in word) for word in lines[0])
                       + space * (len(lines[0]) - 1)) if lines else 0
        beside = bool(tiles) and rx + text_w + s(22) + tiles_w <= right
        text_h = text_height(text, px, right - rx)
        if draw:
            ty = y + (tile_h - line_h) // 2 if beside else y
            rich(draw, (rx, ty, right, ty + text_h + 4), text, px, ink)
        if not tiles:
            return y + text_h + s(10)
        x = rx + text_w + s(22) if beside else rx
        if not beside:
            y += text_h + s(8)
        for place, points, tile_w in tiles:
            if x + tile_w > right and x > rx:
                x, y = rx, y + tile_h + tile_gap
            if draw and points is None:      # the places left out
                draw.text((x + tile_w / 2, y + tile_h / 2), "…", font=_font(s(34)), fill=ink, anchor="mm")
            elif draw:
                tile_ink = self.stage._panel(draw, (x, y, x + tile_w, y + tile_h), inverse=True)
                draw.text((x + tile_w / 2, y + s(16)), place.upper(), font=label_font, fill=(*tile_ink[:3], 210),
                          anchor="mm")
                draw.text((x + tile_w / 2, y + s(42)), f"+{points}", font=_font(s(30)), fill=tile_ink, anchor="mm")
            x += tile_w + tile_gap
        return y + tile_h + s(10)

    def end_box(self, draw, box):
        """GAME END, a finish flag, and how the game ends under them: returns the height it needs."""
        x0, y0, x1, y1 = box
        s = self.s
        pad, px = s(22), s(26)
        ink = self.stage._panel(draw, box) if draw else None
        tag_y = y0 + s(18)
        tag_w = self.tag(draw, x0 + pad, tag_y, "GAME END")
        if draw:
            self.flag(draw, x0 + pad + tag_w + s(16), tag_y + s(2), s(34), ink)
        y = tag_y + self.tag_h() + s(14)
        text_h = text_height(self.rules.ending, px, x1 - x0 - 2 * pad)
        if draw:
            rich(draw, (x0 + pad, y, x1 - pad, y + text_h + 4), self.rules.ending, px, ink)
        return y + text_h + s(16) - y0

    def flag(self, draw, x, y, size, ink):
        """A chequered finish flag on a pole."""
        draw.line((x + 2, y, x + 2, y + size), fill=ink, width=max(2, self.s(3)))
        fx0, fy0 = x + self.s(5), y + 1
        cols, rows = 4, 3
        cell = max(2, round(size * .2))
        draw.rectangle((fx0 - 1, fy0 - 1, fx0 + cols * cell + 1, fy0 + rows * cell + 1), fill=BLACK)
        for row in range(rows):
            for column in range(cols):
                if (row + column) % 2 == 0:
                    draw.rectangle((fx0 + column * cell, fy0 + row * cell, fx0 + (column + 1) * cell - 1,
                                    fy0 + (row + 1) * cell - 1), fill=WHITE)

    # ── labels ────────────────────────────────────────────────────────────
    def tag_h(self):
        return round(self.s(26) * 1.5)

    def tag(self, draw, x, y, text):
        """A box's heading on the inverse colours (drawn unless draw is None); returns its width."""
        px = self.s(26)
        font = _font(px)
        width = round(_width(font, text)) + px
        if draw:
            ink = self.stage._panel(draw, (x, y, x + width, y + self.tag_h()), inverse=True)
            draw.text((x + width / 2, y + self.tag_h() / 2), text, font=font, fill=ink, anchor="mm")
        return width

    def number(self, draw, px0, top, n):
        """A step's number on a tab in its panel's corner."""
        fill, ink = _panel_colors(True)
        size, cut = self.s(46), self.s(14)
        draw.polygon([(px0, top), (px0 + size, top), (px0 + size, top + size - cut), (px0 + size - cut, top + size),
                      (px0, top + size)], fill=fill)
        draw.text((px0 + size / 2 - 1, top + size / 2 - 1), str(n), font=_font(self.s(28)), fill=ink, anchor="mm")

    # ── the players ───────────────────────────────────────────────────────
    def players_tag(self):
        return f"PLAYERS ({len(self.names)})" if self.names else "PLAYERS"

    def players_height(self, width):
        """The height that fits every name at full size (with the line still needed to start)."""
        pad = self.s(22)
        first_x = pad + self.tag(None, 0, 0, self.players_tag()) + self.s(14)
        need_h = round(self.s(24) * 1.4) if self.need else 0
        for height in range(self.s(100), self.s(240), max(1, self.s(4))):
            if not self.names or self.cloud_layout(self.s(26), self.names,
                                                   (pad, self.s(18), width - pad, height - self.s(12) - need_h),
                                                   first_x):
                return height
        return self.s(240)

    def players_box(self, draw, box):
        x0, y0, x1, y1 = box
        ink = self.stage._panel(draw, box)
        pad = self.s(22)
        tag_y = y0 + self.s(18)
        tag_w = self.tag(draw, x0 + pad, tag_y, self.players_tag())
        first_x = x0 + pad + tag_w + self.s(14)
        bottom = y1 - self.s(12)
        if self.need:
            px = self.s(24)
            draw.text((x0 + pad, y1 - self.s(14)), self.need, font=_font(px), fill=(*ink[:3], 170), anchor="ls")
            bottom -= round(px * 1.4)
        if not self.names:
            draw.text((first_x, tag_y + self.tag_h() / 2), "Waiting for players…", font=_font(self.s(24)),
                      fill=(*ink[:3], 150), anchor="lm")
            return
        self.chip_cloud(draw, (x0 + pad, tag_y, x1 - pad, bottom), self.names, self.s(26), first_x, ink)

    def cloud_layout(self, size, names, box, first_x):
        """Name chips in rows, the first starting after the heading: [(name, x, mid, width)], or None if they don't
        all fit."""
        x0, y0, x1, y1 = box
        font = _font(size)
        row_h, gap = max(self.tag_h(), round(size * 1.5)), round(size * .4)
        limit = (x1 - x0) // 2
        places, x, y = [], first_x, y0
        for name in names:
            width = min(limit, round(_width(font, name)) + 2 * round(size * .45) + 2)
            if x + width > x1 and (x > x0 or y == y0):
                x, y = x0, y + row_h
            if y + row_h > y1 + 4:
                return None
            places.append((name, x, y + row_h / 2, width))
            x += width + gap
        return places

    def chip_cloud(self, draw, box, names, px, first_x, ink):
        """The biggest size (down to 60% of px) that fits every name; past that, the last place says +N MORE."""
        places, size = None, px
        while size >= round(px * .6) and not places:
            places = self.cloud_layout(size, names, box, first_x)
            size -= 2
        size += 2
        if not places:
            size = round(px * .6)
            for shown in range(len(names) - 1, 0, -1):
                places = self.cloud_layout(size, names[:shown] + [f"+{len(names) - shown} MORE"], box, first_x)
                if places:
                    break
        font = _font(size)
        for name, x, mid, width in places or ():
            if name.startswith("+") and name.endswith(" MORE") and name not in names:
                draw.text((x, mid), name, font=font, fill=ink, anchor="lm")
            else:
                self.stage._name_chip(draw, x, mid, name, font, width=width)

    def team_row_h(self):
        """Each team's row: as tall as fits the tallest the players box grows to."""
        room = self.s(PLAYERS_TALLEST) - self.s(18) - self.tag_h() - self.s(20)
        return max(self.s(26), min(self.s(44), room // len(self.teams)))

    def teams_height(self):
        return self.s(18) + self.tag_h() + self.s(10) + self.team_row_h() * len(self.teams) + self.s(10)

    def teams_box(self, draw, box):
        """TEAMS, then a row a team: its tag, then its players, shrinking to fit the row."""
        x0, y0, x1, y1 = box
        self.stage._panel(draw, box)
        s = self.s
        pad = s(22)
        count = sum(len(team["players"]) for team in self.teams)
        self.tag(draw, x0 + pad, y0 + s(18), f"TEAMS ({count} PLAYER{'' if count == 1 else 'S'})")
        row_h = self.team_row_h()
        tag_px = max(10, min(s(22), round(row_h * .5)))
        labels = [(team["name"] or "No team").upper() for team in self.teams]
        left = x0 + pad + max(self.stage._team_tag(None, 0, 0, label, tag_px) for label in labels) + s(12)
        y = y0 + s(18) + self.tag_h() + s(10)
        ink = _panel_colors(False)[1]
        for team, label in zip(self.teams, labels):
            mid = y + row_h / 2
            self.stage._team_tag(draw, x0 + pad, mid, label, tag_px)
            names, widths, more, font = self.team_row(team["players"], x1 - pad - left, row_h)
            x = left
            for name, width in zip(names, widths):
                x += self.stage._name_chip(draw, x, mid, name, font, width=width) + s(8)
            if more:
                draw.text((x, mid), more, font=font, fill=ink, anchor="lm")
            y += row_h

    def team_row(self, players, room, row_h):
        """A team's players on one row: the biggest size (down to 14) they all fit at, each name at most 45% of the
        row (shortened past that); else as many as fit, then "+N MORE". Returns (names, their widths, the "+N MORE"
        or None, font)."""
        s = self.s
        gap = s(8)
        size = max(10, min(s(24), round(row_h * .55)))
        least = max(10, s(14))
        while True:
            font = _font(size)
            widths = [min(round(room * .45), round(_width(font, name)) + 2 * round(size * .45) + 2) for name in players]
            if sum(widths) + gap * (len(widths) - 1) <= room or size <= least:
                break
            size -= 1
        if sum(widths) + gap * (len(widths) - 1) <= room:
            return players, widths, None, font
        for shown in range(len(players) - 1, 0, -1):
            more = f"+{len(players) - shown} MORE"
            if sum(widths[:shown]) + gap * shown + round(_width(font, more)) <= room:
                return players[:shown], widths[:shown], more, font
        return [], [], f"{len(players)} PLAYERS", font
