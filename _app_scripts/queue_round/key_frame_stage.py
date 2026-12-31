"""Key Frame board on the mpv window: the frame as large as fits, the theme and who picked it beside it, and the
song's seconds along a bar underneath.

The backdrop covers the opening while its song plays. The guesses then land over the bar, and the opening itself shows
beside the frame, through a hole in the backdrop. The moment the frame comes up in it, its second lights on the bar
and the points spread out from there. The bottom of the screen is kept for the theme's info popup.
"""

import math

from PIL import Image, ImageDraw, ImageOps

from _app_scripts.playback import osd_text
from _app_scripts.queue_round import party_lobby
from _app_scripts.queue_round.key_frame_game import COUNT_IN, LATE, SLACK, SNIPPET, THEME_PHASES
from _app_scripts.queue_round.party_stage import (
    BACKDROP_OSD_ID, CARD_ASPECT, RECAP_DONE, TICK_GREEN, WHITE, PartyStage, _fit, _font, _grid, _mid_ink, _need_more,
    _panel_colors, _smooth, _turn_color, _width,
)


BLACK = (0, 0, 0, 255)
STRIP_SHARE = 0.17      # of the screen's height kept at the bottom for the info popup while a theme is up
ZONES = (TICK_GREEN, (255, 200, 60, 255), (255, 150, 60, 255))     # the right second, one off, two off
ZONE_STEP = 0.35        # the right second lights, then one off and two off spread out from it
POINTS_AT = len(ZONES) * ZONE_STEP + 0.1        # when the points come in
POINTS_STEP = 0.12      # ...one player after another
TOKEN_LINES = 4         # rows of names over the bar, at most, before they shrink
BAR_FPS = 10            # how often the bar moves
FRAMES = 30


def _blend(back, front, share):
    return tuple(round(a + (b - a) * share) for a, b in zip(back[:3], front[:3]))


def header_text(view):
    phase = view["phase"]
    if phase == "cue":
        position = view["position"]
        if position is not None and position >= -COUNT_IN:
            return "GET READY!"
        return f"{(view['picker'] or 'SOMEONE').upper()}'S PICK"
    if phase == "result":
        return f"IT WAS AT SECOND {view['answer']}"
    return {"lobby": "KEY FRAME", "pick": "PICK A THEME", "loading": "FINDING THE FRAMES", "song": "WHEN DOES IT APPEAR?",
            "late": "LAST CHANCE!", "land": "HERE IT COMES", "reveal": "HERE IT COMES", "recap": "ROUND SCORES",
            "finished": "FINAL STANDINGS"}.get(phase, "KEY FRAME")


def info_text(view, join_url=""):
    phase = view["phase"]
    if view["paused"] and phase not in ("finished", "lobby"):
        return "PAUSED"
    if phase == "lobby":
        return f"JOIN: {join_url}" if join_url else _need_more(view) or "JOIN ON THE PLAYER PAGE"
    if phase == "waiting":
        return _need_more(view) or (view["status"].rstrip(".").upper() if view.get("status") else "NEXT ROUND SOON")
    if phase == "pick":
        return f"{sum(player['done'] for player in view['players'])}/{len(view['players'])} PICKED"
    if phase == "recap" and view["lost"]:
        names = view["lost"]
        return (f"{names[0].upper()}'S PICK COULDN'T BE PLAYED" if len(names) == 1
                else f"{len(names)} PICKS COULDN'T BE PLAYED")
    return None         # the info popup has this space


class Stage(PartyStage):
    HEADER, INFO, TURN = "Key Frame", "Key Frame Info", "Key Frame Turn"
    CLOCKED_PHASES = ("land",)
    SOUNDS = ("card_up", "tick_5", "tick_4", "tick_3", "tick_2", "tick_1", "slot_right", "slot_none")

    def __init__(self, player):
        super().__init__(player)
        self.stills = {}            # card id -> its frame (set by the session)
        self.video_ready = False    # set by the session: the player is where the reveal starts (or playing it)
        self.video_box = None       # where the video goes on the screen while the guesses and the reveal are up
        self.hole = None            # ...and once it's ready, the part of the backdrop left out for it
        self.backdrop = None
        self.theme_color = None     # each theme has a backdrop colour of its own
        self.kept = {}              # the parts of the board that stay the same from frame to frame

    def header_text(self, view):
        return header_text(view)

    def info_text(self, view):
        return info_text(view, self.join_url)

    def turn_text(self, view):
        if view["phase"] in THEME_PHASES:
            return f"{view['number']}/{view['total']}"
        return super().turn_text(view)

    def _scene(self, view):
        return view["turn"], view["number"], view["phase"]

    def _cover_cards(self, view):
        return ([view["card"]] if view.get("card") else []) + list((view.get("rules_samples") or {}).get("cards", ()))

    def _reserved_bottom(self, view, h):
        return round(h * STRIP_SHARE) if view["phase"] in THEME_PHASES else 0

    def _animation(self, view, since):
        phase, position, remaining = view["phase"], view.get("position"), view["remaining"]
        if phase in ("cue", "late") and remaining is not None:
            return self._count_pop(remaining)
        if phase == "song":
            return int(position * BAR_FPS)
        if phase == "land":
            return int(min(since, self.tokens_end + .1) * FRAMES), self.video_ready
        if phase == "reveal":
            return int((position or 0) * BAR_FPS), self.video_ready
        if phase == "result":
            shown = self._shown_for(view)
            done = POINTS_AT + POINTS_STEP * len(view["results"]) + .1
            return int(min(shown, done) * FRAMES), int(position * BAR_FPS), self.video_ready
        if phase == "recap":
            return int(since * 15) if since < RECAP_DONE else -1
        return ()

    # ── the backdrop, with the video showing through ──────────────────────
    def _paint_backdrop(self, color, w, h):
        color = self.theme_color or color
        self.backdrop = (color, w, h)
        if self.hole is None:
            super()._paint_backdrop(color, w, h)
            return
        key = (color, w, h, self.hole)
        if key == self.backdrop_key:
            return
        self.backdrop_key = key
        x0, y0, x1, y1 = self.hole
        bgr = f"{color[2]:02X}{color[1]:02X}{color[0]:02X}"
        # Four sides round the hole.
        sides = ((0, 0, w, y0), (0, y1, w, h), (0, y0, x0, y1), (x1, y0, w, y1))
        shape = " ".join(f"m {a} {b} l {c} {b} {c} {d} {a} {d}" for a, b, c, d in sides)
        osd_text.osd_command("osd-overlay", BACKDROP_OSD_ID, "ass-events",
                             f"{{\\an7\\pos(0,0)\\1c&H{bgr}&\\1a&H00&\\bord0\\shad0\\p1}}{shape}{{\\p0}}", w, h, 0, "no")

    def _render_frame(self, view, now, revision, w, h):
        showing = view["phase"] in ("land", "reveal", "result")
        self.theme_color = _turn_color(view["game"], f"{view['turn']}/{view['number']}") if view["number"] else None
        if not showing:
            self.video_box = None
        hole = self.video_box if showing and self.video_ready else None
        if hole is None:
            self.hole = None
        super()._render_frame(view, now, revision, w, h)
        if hole is not None and self.video_box is not None:     # opened once the board has room drawn for it
            self.hole = self.video_box
            self._paint_backdrop(*self.backdrop)

    # ── the seconds ───────────────────────────────────────────────────────
    def _bar(self, draw, box, now=None, answer=None, shown=0.0, points=(3, 2, 1)):
        """The song's seconds, a numbered cell each, filled up to now; once the answer is out, the points spread from
        it. Returns second -> the middle of its cell."""
        x0, y0, x1, y1 = box
        ink = _panel_colors()[1]
        back = _panel_colors()[0]
        height = y1 - y0
        large, small = _font(round(height * .34)), _font(round(height * .28))
        pad = round(height * .14)
        left, right = x0 + pad, x1 - pad
        cell = (right - left) / SNIPPET
        edge = lambda second: left + cell * (second - 1)        # noqa: E731  (where a second starts)
        line = max(2, self.border // 2)
        top, bottom = y0 + pad, y0 + pad + round(height * .4)
        draw.rectangle((left, top, right, bottom), fill=(*_blend(back, ink, .2), 255))
        at = None if now is None else left + cell * min(max(now, 0), SNIPPET)
        if now is not None and now > 0:
            draw.rectangle((left, top, at, bottom), fill=_mid_ink())
        for second in range(2, SNIPPET + 1):
            draw.line((edge(second), top, edge(second), bottom), fill=(*back[:3], 255), width=line)
        current = int(now) + 1 if now is not None and 0 <= now < SNIPPET and answer is None else None
        for second in range(1, SNIPPET + 1):
            lit = second in (current, answer)
            if lit:
                draw.rectangle((edge(second) + 2, bottom + 4, edge(second + 1) - 2, y1 - 4),
                               fill=ink if second == current else ZONES[0])
            strong = lit or second == 1 or second % 5 == 0
            number_ink = (((*back[:3], 255) if second == current else BLACK) if lit
                          else ink if strong else (*ink[:3], 200))
            draw.text((edge(second) + cell / 2, (bottom + y1) / 2 + 1), str(second), font=large if strong else small,
                      fill=number_ink, anchor="mm")
        if answer is not None:
            for off, (color, value) in enumerate(zip(ZONES, points)):
                pop = _smooth((shown - ZONE_STEP * off) / .2)
                for second in {answer - off, answer + off}:
                    if pop <= 0 or not value or not 1 <= second <= SNIPPET:
                        continue
                    grow = 0 if off else round(height * .07 * pop)
                    middle, half = edge(second) + cell / 2, max(1, cell / 2 * pop - 1)
                    draw.rectangle((middle - half, top - grow, middle + half, bottom + (0 if off else 2)), fill=color,
                                   outline=BLACK, width=line)
                    if pop > .8:
                        font, text = _fit(f"+{value}", round(height * .29), 6, cell - 4)
                        draw.text((middle, (top + bottom) / 2), text, font=font, fill=BLACK, anchor="mm")
            half = round(height * .09)          # a pointer over the bar, so the points stay readable
            draw.polygon(((at - half, y0 - half), (at + half, y0 - half), (at, top)), fill=WHITE, outline=BLACK)
        elif now is not None and 0 < now <= SNIPPET:
            draw.rectangle((at - 3, top - 6, at + 3, bottom + 3), fill=ink, outline=BLACK, width=1)
        return lambda second: edge(second) + cell / 2

    def _slots(self, at, box, guesses, row_h):
        """Name tokens over the bar at their seconds, in rows upward so none overlap: as large as keeps them to a few
        rows, long names shortened. Returns ({name: (rect, stem x)}, rows, a row's height)."""
        x0, _y0, x1, y1 = box
        for share in (1, .92, .84, .76, .7, .62):
            px = max(8, round(row_h * share / 1.75))
            chip_h, gap = round(px * 1.5), max(3, round(px * .3))
            rows, slots = [], {}
            for guess in sorted(guesses, key=lambda guess: guess["second"]):
                name, middle = guess["name"], at(guess["second"])
                width = min(round(_width(_font(px), name)) + px, round(px * 6.4))
                left = min(max(x0, round(middle - width / 2)), x1 - width)
                row = next((i for i, end in enumerate(rows) if left >= end + gap), len(rows))
                if row == len(rows):
                    rows.append(0)
                rows[row] = left + width
                bottom = y1 - gap - row * (chip_h + gap)
                slots[name] = ((left, bottom - chip_h, left + width, bottom), middle)
            if len(rows) <= TOKEN_LINES:
                break
        return slots, len(rows), chip_h + gap

    # ── phases ────────────────────────────────────────────────────────────
    def _draw(self, canvas, view, area, since):
        phase = view["phase"]
        if phase == "lobby":
            self._draw_lobby(canvas, view, area)
        elif phase in ("recap", "finished"):
            self._draw_table(canvas, view, area, since if phase == "recap" else RECAP_DONE)
        elif phase == "pick":
            self._draw_pick(canvas, view, area)
        elif phase == "loading":
            self._draw_loading(canvas, area)
        elif phase in ("cue", "song", "late") and view["card"]:
            self._draw_play(canvas, view, area)
        elif phase in ("land", "reveal", "result") and view["card"]:
            self._draw_reveal(canvas, view, area, since)

    def _draw_pick(self, canvas, view, area):
        """A place for each player, a face-down card in it once they've picked."""
        players = view["players"]
        if not players:
            return
        draw = ImageDraw.Draw(canvas)
        gap = round((area[2] - area[0]) * .02)
        aspect = 1 / (1 / CARD_ASPECT + .26)        # the card, and room for the name under it
        width, height, places = _grid(len(players), area, aspect, gap, max_height=round((area[3] - area[1]) * .8))
        card_h = round(width / CARD_ASPECT)
        font = _font(round(width * .12))
        for player, (x, y) in zip(players, places):
            self._card(canvas, x, y, width, card_h, face_down=player["done"], empty=not player["done"])
            chip = min(width, round(_width(font, player["name"])) + 2 * round(font.size * .45))
            self._name_chip(draw, x + (width - chip) // 2, y + card_h + round((height - card_h) * .55), player["name"],
                            font, width=chip)

    def _draw_loading(self, canvas, area):
        x0, y0, x1, y1 = area
        draw = ImageDraw.Draw(canvas)
        middle, half_w, half_h = (y0 + y1) // 2, round((x1 - x0) * .32), round((y1 - y0) * .1)
        ink = self._panel(draw, ((x0 + x1) // 2 - half_w, middle - half_h, (x0 + x1) // 2 + half_w, middle + half_h))
        font, text = _fit("GETTING THE THEMES READY…", self.fs(40), 12, half_w * 1.8)
        draw.text(((x0 + x1) / 2, middle), text, font=font, fill=ink, anchor="mm")

    def _still(self, view, w, h):
        """The frame at this size, black bars round one that isn't widescreen."""
        key = ("still", view["card"]["id"], w, h)
        if key not in self.kept:
            still = self.stills.get(view["card"]["id"])
            tile = Image.new("RGBA", (w, h), BLACK)
            if still is not None:
                fitted = ImageOps.contain(still, (w, h), Image.Resampling.LANCZOS)
                tile.paste(fitted, ((w - fitted.width) // 2, (h - fitted.height) // 2))
            self._keep(key, tile)
        return self.kept[key]

    def _keep(self, key, image):
        for old in [old for old in self.kept if old[0] == key[0]]:      # one of each kind
            del self.kept[old]
        self.kept[key] = image

    def _play_layout(self, area):
        """The frame's box, the panel beside it and the bar's box."""
        x0, y0, x1, y1 = area
        gap = max(6, round((y1 - y0) * .018))
        bar_h = round((y1 - y0) * .15)
        frame_w = min(round((y1 - y0 - bar_h - gap) * 16 / 9), round((x1 - x0) * .8))
        frame_h = round(frame_w * 9 / 16)
        top = y0 + max(0, (y1 - y0 - bar_h - gap - frame_h) // 2)
        bar_top = top + frame_h + gap
        return ((x1 - frame_w, top, x1, top + frame_h), (x0, top, x1 - frame_w - gap, top + frame_h),
                (x0, bar_top, x1, bar_top + bar_h))

    def _draw_play(self, canvas, view, area):
        """The frame as big as fits, its theme and who picked it down the left, and the seconds under both."""
        frame, side, bar = self._play_layout(area)
        key = ("play", view["card"]["id"], view["picker"], self._art(view["card"]) is not None, canvas.size, area,
               str(self.colors(view["picker"] or "")), _panel_colors())
        if key not in self.kept:
            base = Image.new("RGBA", canvas.size)
            self._draw_theme(base, view, side)
            base.paste(self._still(view, frame[2] - frame[0], frame[3] - frame[1]), frame[:2])
            draw = ImageDraw.Draw(base)
            draw.rectangle((frame[0], frame[1], frame[2] - 1, frame[3] - 1), outline=WHITE, width=self.border)
            self._panel(draw, bar)
            self._keep(key, base)
        canvas.paste(self.kept[key])
        draw = ImageDraw.Draw(canvas)
        phase, position = view["phase"], view["position"]
        self._bar(draw, bar, None if phase == "cue" else position)
        if phase == "late":     # only once the part is over: when players set their second gives it away
            done, count = sum(player["done"] for player in view["players"]), len(view["players"])
            font, text = _fit(f"{done}/{count} PLACED", round((side[2] - side[0]) * .12), 8, (side[2] - side[0]) * .9)
            draw.text(((side[0] + side[2]) / 2, side[3] - (side[3] - side[1]) * .06), text, font=font,
                      fill=_panel_colors()[1], anchor="mm")
        if phase == "cue":
            self.frame_sound = ("card_up", view["number"])
        if phase in ("cue", "late") and view["remaining"] is not None:
            self._draw_count(canvas, view, frame)

    def _draw_theme(self, canvas, view, box):
        """The theme's cover, over who picked it."""
        x0, y0, x1, y1 = box
        draw = ImageDraw.Draw(canvas)
        self._panel(draw, box)
        width, height = x1 - x0, y1 - y0
        pad = round(width * .08)
        card_h = min(round((width - 2 * pad) / CARD_ASPECT), round(height * .66))
        card_w = round(card_h * CARD_ASPECT)
        self._card(canvas, x0 + (width - card_w) // 2, y0 + pad, card_w, card_h, card=view["card"],
                   caption=view["card"]["theme"])
        top, middle = y0 + pad + card_h, x0 + width / 2
        room = y1 - top
        draw.text((middle, top + room * .2), "PICKED BY", font=_font(round(width * .09)), fill=_mid_ink(), anchor="mm")
        if view["picker"]:
            font = _font(round(width * .14))
            chip = min(round(_width(font, view["picker"])) + 2 * round(font.size * .45), width - 2 * pad)
            self._name_chip(draw, round(middle - chip / 2), top + room * .46, view["picker"], font, width=chip)

    @staticmethod
    def _count_pop(remaining):
        """The number up and how far in it has popped, for the last seconds before and after the song's part."""
        number = max(1, math.ceil(remaining - 1e-6))
        return number, round(min(1.0, (number - remaining) / .16) * 5)

    def _draw_count(self, canvas, view, box):
        """The last seconds counted down large over the frame, each number popping in."""
        x0, y0, x1, y1 = box
        number, steps = self._count_pop(view["remaining"])
        pop = _smooth(steps / 5)
        size = round((y1 - y0) * (.62 + .2 * (1 - pop)))
        first = number == (LATE if view["phase"] == "late" else COUNT_IN)
        inner = (x0 + self.border, y0 + self.border, x1 - self.border, y1 - self.border)
        tile = canvas.crop(inner)
        shade = Image.new("RGBA", tile.size, (0, 0, 0, round(90 * (pop if first else 1))))
        ImageDraw.Draw(shade).text((tile.width / 2, tile.height / 2), str(number), font=_font(size), fill=WHITE,
                                   stroke_width=max(4, size // 22), stroke_fill=BLACK, anchor="mm")
        tile.alpha_composite(shade)
        canvas.paste(tile, inner[:2])
        self.frame_sound = (f"tick_{number}", number)

    def _shown_for(self, view):
        """Seconds since the frame came up in the video."""
        return max(0.0, view["position"] - (view["answer"] - 1 + SLACK))

    def _draw_reveal(self, canvas, view, area, since):
        """The opening beside the frame, everyone's names over the seconds they set, and the points."""
        x0, y0, x1, y1 = area
        draw = ImageDraw.Draw(canvas)
        answer, results = view["answer"], view["results"]
        shown = self._shown_for(view) if answer is not None else 0.0
        gap = max(6, round((y1 - y0) * .018))
        bar_h, row_h = round((y1 - y0) * .13), round((y1 - y0) * .066)
        bar = (x0, y1 - bar_h, x1, y1)
        at = lambda second: x0 + (x1 - x0) * (second - .5) / SNIPPET        # noqa: E731
        _slots, rows, each_h = self._slots(at, area, view["guesses"], row_h)
        band_h = max(row_h, each_h * rows) + gap * 2
        room = y1 - y0 - bar_h - band_h - gap
        video_w = min(round(room * 16 / 9), round((x1 - x0) * .68))
        video_h = round(video_w * 9 / 16)
        top = y0 + (room - video_h) // 2
        box = (x0, top, x0 + video_w, top + video_h)
        self.video_box = box
        if not self.video_ready:
            draw.rectangle((box[0], box[1], box[2] - 1, box[3] - 1), fill=BLACK)
        up = answer is not None
        draw.rectangle((box[0], box[1], box[2] - 1, box[3] - 1), outline=TICK_GREEN if up else WHITE,
                       width=self.border * (2 if up else 1))

        # The frame and the points beside it.
        left = x0 + video_w + gap
        still_w = min(x1 - left, round(video_h * .5 * 16 / 9))
        still_h = round(still_w * 9 / 16)
        ink = self._panel(draw, (left, top, x1, top + video_h))
        still_x = left + (x1 - left - still_w) // 2
        canvas.paste(self._still(view, still_w, still_h), (still_x, top))
        draw.rectangle((still_x, top, still_x + still_w - 1, top + still_h - 1), outline=WHITE, width=self.border)
        points_up = up and shown >= POINTS_AT
        panel = (left + gap, top + still_h + gap, x1 - gap, top + video_h - gap)
        if points_up:
            self._draw_points(draw, panel, [row for row in results if row["points"]], bool(results), shown, ink)
        else:
            font, text = _fit("THERE IT IS!" if up else "WATCH FOR IT", self.fs(26), 8, panel[2] - panel[0])
            draw.text(((panel[0] + panel[2]) / 2, (panel[1] + panel[3]) / 2), text, font=font,
                      fill=ink if up else _mid_ink(), anchor="mm")

        # The seconds, with everyone's names over theirs.
        self._panel(draw, bar)
        scoring = view["scoring"]
        at = self._bar(draw, bar, view["position"] if view["phase"] != "land" else None, answer, shown,
                       (scoring["exact"], scoring["near"], scoring["far"]))
        band = (x0, bar[1] - band_h, x1, bar[1])
        slots, _rows, _each = self._slots(at, band, view["guesses"], row_h)
        saved, self.strip = self.strip, band
        waiting, flights = self._token_flights([{"name": guess["name"], "voted": True} for guess in view["guesses"]],
                                               slots)
        self.strip = saved
        if view["phase"] == "land" and since < self.tokens_end:
            self._draw_flights(canvas, since, waiting, flights,
                               {name: (name, name, rect) for name, (rect, _x) in slots.items()})
        else:
            for rect, x in slots.values():      # the stems first, so names sit over them
                draw.line((x, rect[3], x, bar[1] + round(bar_h * .12)), fill=(255, 255, 255, 230),
                          width=max(2, self.border // 2))
            off = {guess["name"]: abs(guess["second"] - answer) for guess in view["guesses"]} if points_up else {}
            scored = {row["name"] for row in results if row["points"]}
            for name, (rect, _x) in slots.items():
                self._token_chip(draw, rect, name, name, edge=ZONES[off[name]] if name in scored and name in off else None)
        if up:
            self.frame_sound = ("slot_right" if any(row["points"] for row in results) else "slot_none", view["number"])

    def _draw_points(self, draw, box, scored, guessed, shown, ink):
        """Who scored what, one after another."""
        x0, y0, x1, y1 = box
        if not scored:
            font, text = _fit("NOBODY GOT CLOSE" if guessed else "NOBODY GUESSED", self.fs(26), 8, x1 - x0)
            draw.text(((x0 + x1) / 2, (y0 + y1) / 2), text, font=font, fill=ink, anchor="mm")
            return
        columns = 1 if len(scored) <= 4 else 2
        per = math.ceil(len(scored) / columns)
        row_h = min((y1 - y0) / per, self.fs(44))
        between = round((x1 - x0) * .06)
        column_w = (x1 - x0 - between * (columns - 1)) / columns
        font = _font(round(row_h * .56))
        for index, row in enumerate(scored):
            if shown - POINTS_AT < POINTS_STEP * index:
                break
            column, line = divmod(index, per)
            x, mid = x0 + column * (column_w + between), y0 + (y1 - y0 - row_h * per) / 2 + row_h * (line + .5)
            label = f"+{row['points']}"
            room = round(column_w - _width(font, label) - font.size * .5)
            chip = min(room, round(_width(font, row["name"])) + 2 * round(font.size * .45))
            self._name_chip(draw, round(x), mid, row["name"], font, width=chip)
            draw.text((x + column_w, mid), label, font=font, fill=ink, anchor="rm")

    # ── the lobby ─────────────────────────────────────────────────────────
    def lobby_rules(self, view):
        """How to play in three pictures: picking a theme, setting the second its frame appears, and the points."""
        cards = (view.get("rules_samples") or {}).get("cards") or ()
        if not cards:
            return None
        scoring = view["scoring"]
        rows = ((scoring["exact"], "**The right second**"), (scoring["near"], "**One** second off"),
                (scoring["far"], "**Two** seconds off"))
        return party_lobby.Rules(
            goal=f"Work out **when a frame appears** in an opening{' or ending' if view['endings'] else ''}, from its song "
                 "alone.",
            steps=(("**Pick a theme** on the player page. Everyone's picks are played, in a random order.",
                    lambda canvas, box: party_lobby.choices(self, canvas, box, [card["title"] for card in cards],
                                                            [card["theme"] for card in cards], 0)),
                   (f"One frame of it is shown while **{SNIPPET} seconds** of the song play. Set **the second** you think "
                    "it appears.", lambda canvas, box: self._rules_board(canvas, box, cards[0], None)),
                   ("Then the video plays. **The closer your second**, the more points.",
                    lambda canvas, box: self._rules_board(canvas, box, cards[0], scoring))),
            scoring=tuple(("pts", points, text) for points, text in rows if points),
            ending=party_lobby.game_end(view))

    def _rules_board(self, canvas, box, card, scoring):
        """A frame over the seconds with a player's name on one; with the scoring, the answer and its points too."""
        x0, y0, x1, y1 = box
        k = party_lobby.scale(self)
        draw = ImageDraw.Draw(canvas)
        bar_h, band_h = round((y1 - y0) * .24), round((y1 - y0) * .17)
        frame_h = min(y1 - y0 - bar_h - band_h, round((x1 - x0) * 9 / 16))
        frame_w = round(frame_h * 16 / 9)
        left = (x0 + x1 - frame_w) // 2
        art = self._art(card)
        if art is not None:         # a widescreen cut of the cover stands in for a frame
            tile = ImageOps.fit(art.image.convert("RGB"), (frame_w, frame_h), Image.Resampling.LANCZOS, centering=(.5, .3))
            canvas.paste(tile, (left, y0))
        else:
            draw.rectangle((left, y0, left + frame_w, y0 + frame_h), fill=(40, 40, 40, 255))
        draw.rectangle((left, y0, left + frame_w - 1, y0 + frame_h - 1), outline=TICK_GREEN if scoring else WHITE,
                       width=max(2, self.border) * (2 if scoring else 1))
        bar = (x0, y1 - bar_h, x1, y1)
        self._panel(draw, bar)
        guesses = ((party_lobby.SAMPLE_NAMES[0], 8), (party_lobby.SAMPLE_NAMES[1], 13))
        # A few seconds of the bar: all of them would be too small to read here.
        first, count = 6, 9
        cell = (x1 - x0 - 2 * round(8 * k)) / count
        px = round(min(bar_h * .42, cell * .5))
        points = {8: scoring["exact"], 7: scoring["near"], 9: scoring["near"], 6: scoring["far"],
                  10: scoring["far"]} if scoring else {}
        ink = _panel_colors()[1]
        for index in range(count):
            second = first + index
            cx0 = x0 + round(8 * k) + cell * index
            value = points.get(second)
            fill = ZONES[abs(second - 8)] if value else (*_blend(_panel_colors()[0], ink, .2), 255)
            draw.rectangle((cx0 + 1, bar[1] + round(6 * k), cx0 + cell - 1, bar[3] - round(6 * k)), fill=fill)
            draw.text((cx0 + cell / 2, (bar[1] + bar[3]) / 2), f"+{value}" if value else str(second), font=_font(px),
                      fill=BLACK if value else ink, anchor="mm")
        font = _font(round(band_h * .5))
        for name, second in guesses:
            middle = x0 + round(8 * k) + cell * (second - first + .5)
            draw.line((middle, bar[1] - band_h // 2, middle, bar[1] + round(6 * k)), fill=WHITE, width=max(2, self.border))
            party_lobby.centred_chip(self, draw, middle, bar[1] - band_h * .52, name, round(band_h * .5))
