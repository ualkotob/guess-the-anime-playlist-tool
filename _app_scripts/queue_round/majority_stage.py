"""Majority board on the mpv window: the prompt at the top, the players in a strip underneath.

While the prompt is picked, three face-down cards wait in the middle. While everyone answers, each player's
token fills in once they have (without showing what), the banner's framed in red. At the reveal the answers
come out as cards grouped by franchise, smallest group first, each with its players' tokens underneath;
then a red X lands on the banned anime, and the biggest group lights up gold and plays its theme. The bottom
of the screen is kept for the strip, and then for that anime's info popup.
"""

from PIL import Image, ImageDraw

from _app_scripts.playback import osd_text
from _app_scripts.queue_round.majority_game import BAN_STAMP, REVEAL_LEAD, REVEAL_STEP
from _app_scripts.queue_round.party_stage import (
    CARD_ASPECT, RECAP_DONE, WHITE, PartyStage, _drawable, _fit, _font, _grid, _smooth, _width,
)


HEADER = "Majority"
INFO = "Majority Info"
TURN = "Majority Turn"
STRIP_SHARE = 0.17        # of the screen's height kept under the board: the players, then the info popup
APPEAR = 0.35             # a group fading up into place
STAMP = 0.4               # the ban's X landing
GOLD = (255, 196, 40, 255)
BAN_RED = (230, 40, 55, 255)
DIM = (0, 0, 0, 140)


def points_text(points):
    return f"{points} PT" if points == 1 else f"{points} PTS"


def rules_lines(view):
    lines = [
        "The host picks a **prompt** each round, like “An anime with a vampire”, or writes one."
        if view.get("host_picks") else
        "Each round, one player picks a **prompt** from three, like “An anime with a vampire”, or writes one.",
        "Everyone names **an anime** that fits.",
        "Name what you think **most people** will. Answers from the same franchise count as the same answer.",
    ]
    if view.get("ban_setting"):
        lines.append(f"**Banned answer:** another player secretly bans an anime instead of answering. Anyone who "
                     f"names it scores nothing. (Needs {view.get('ban_minimum', 5)} players.)")
    return tuple(lines)


def scoring_lines(view):
    scoring = view["scoring"]
    lines = [f"**Biggest group:** +{points_text(scoring['majority'])} each. Tied groups all score; "
             f"an anime only one player named never does."]
    if view.get("ban_setting"):
        lines.append(f"**Banner:** +{points_text(scoring['banner'])} for each player who names the banned anime, "
                     f"up to +{points_text(scoring['banner_most'])}.")
    return tuple(lines)


def header_text(view):
    phase = view["phase"]
    if phase == "answer":
        return "WHAT WILL MOST PEOPLE SAY?"     # the prompt itself is large in the middle
    if phase in ("reveal", "result") and view.get("prompt"):
        return view["prompt"].upper()
    if phase == "pick":
        return "CHOOSING A PROMPT"
    if phase == "recap":
        return "ROUND SCORES"
    return "FINAL STANDINGS" if phase == "finished" else "MAJORITY"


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
        who = "THE HOST" if view.get("host_picks") else (view.get("picker") or "THE PICKER").upper()
        return f"{who} IS PICKING A PROMPT"
    if phase == "answer":
        text = f"NAME AN ANIME · {view['answered']}/{view['answering']} IN"
        return text + (f" · {view['banner'].upper()} IS BANNING ONE" if view.get("banner") else "")
    return None     # the groups speak for themselves, and the info popup has this space at the result


class Stage(PartyStage):
    HEADER, INFO, TURN = HEADER, INFO, TURN

    def header_text(self, view):
        return header_text(view)

    def info_text(self, view):
        return info_text(view, self.join_url)

    def _cover_cards(self, view):
        cards = [group["anime"] for group in view.get("groups") or ()]
        return cards + ([view["ban"]] if view.get("ban") else [])

    def _reserved_bottom(self, view, h):
        # Kept the whole round, so the board never moves under the strip or the info popup.
        return round(h * STRIP_SHARE) if view["phase"] in ("pick", "answer", "reveal", "result") else 0

    def _reveal_end(self, view):
        groups = len(view.get("groups") or ())
        end = REVEAL_LEAD + max(0, groups - 1) * view.get("group_step", REVEAL_STEP) + REVEAL_STEP
        return end + (BAN_STAMP if view.get("ban") else 0)

    def _animation(self, view, since):
        phase = view["phase"]
        moving = phase == "reveal" and since < self._reveal_end(view) + STAMP
        recap = since if phase == "recap" else RECAP_DONE
        return int(since * 20) if moving else -1, int(recap * 15) if recap < RECAP_DONE else -1

    def _draw(self, canvas, view, area, since):
        phase = view["phase"]
        if phase == "lobby":
            self.RULES, self.SCORING = rules_lines(view), scoring_lines(view)
            self._draw_lobby(canvas, view, area)
        elif phase in ("recap", "finished"):
            self._draw_table(canvas, view, area, since if phase == "recap" else RECAP_DONE)
        elif phase == "pick":
            self._draw_pick(canvas, view, area)
            self._draw_strip(canvas, view)
        elif phase == "answer":
            self._draw_answer(canvas, view, area)
            self._draw_strip(canvas, view)
        elif phase in ("reveal", "result") and view.get("groups"):
            self._draw_groups(canvas, view, area, since if phase == "reveal" else float("inf"))

    # ── picking and answering ─────────────────────────────────────────────
    def _draw_strip(self, canvas, view):
        """Everyone's token: filled in once they've answered (or banned), the picker's edged gold and the
        banner's red."""
        draw = ImageDraw.Draw(canvas)
        players = view.get("players") or []
        ballots = [{"name": player["name"], "voted": player["answered"]} for player in players]
        roles = {player["name"]: player["role"] for player in players}
        for name, done, rect in self._ballot_layout(ballots):
            edge = BAN_RED if roles.get(name) == "banner" else GOLD if roles.get(name) == "picker" else None
            if done:
                self._token_chip(draw, rect, name, name, edge=edge)
            else:
                if edge:
                    width = max(2, self.border)
                    x0, y0, x1, y1 = rect
                    draw.rectangle((x0 - width, y0 - width, x1 + width, y1 + width), outline=edge, width=width)
                self._draw_waiting_token(draw, rect, name)

    def _draw_pick(self, canvas, view, area):
        """Three face-down cards: the prompts on offer, which only the picker sees."""
        x0, y0, x1, y1 = area
        height = y1 - y0
        card_h = round(height * .78)
        card_w = round(card_h * CARD_ASPECT)
        gap = round(card_w * .14)
        total = 3 * card_w + 2 * gap
        if total > x1 - x0:
            scale = (x1 - x0) / total
            card_w, card_h, gap = round(card_w * scale), round(card_h * scale), round(gap * scale)
            total = 3 * card_w + 2 * gap
        left, top = x0 + (x1 - x0 - total) // 2, y0 + (height - card_h) // 2
        for index in range(3):
            self._card(canvas, left + index * (card_w + gap), top, card_w, card_h, face_down=True)

    def _draw_answer(self, canvas, view, area):
        """The prompt again, large, with how to answer."""
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = area
        width = round((x1 - x0) * .86)
        prompt = _drawable(view["prompt"])
        px = self.fs(54)
        while True:
            pad = round(px * .8)
            lines = osd_text._ass_wrap_text(prompt, px, width - 2 * pad)
            if px <= 16 or (len(lines) * px * 1.25 + px * 3.4 <= (y1 - y0) * .8
                            and all(_width(_font(px), line) <= width - 2 * pad for line in lines)):
                break
            px -= 2
        line_h = round(px * 1.25)
        hint_px = max(12, round(px * .48))
        box_h = 2 * pad + len(lines) * line_h + round(hint_px * 2.4)
        box_w = width
        bx, by = x0 + (x1 - x0 - box_w) // 2, y0 + (y1 - y0 - box_h) // 2
        ink = self._panel(draw, (bx, by, bx + box_w, by + box_h))
        cy = by + pad
        for line in lines:
            draw.text((bx + box_w / 2, cy + line_h / 2), line, font=_font(px), fill=ink, anchor="mm")
            cy += line_h
        hint = "NAME AN ANIME THAT FITS"
        if view.get("banner"):
            hint = f"NAME AN ANIME, BUT NOT THE ONE {view['banner'].upper()} BANNED"
        font, text = _fit(hint, hint_px, 10, box_w - 2 * pad)
        draw.text((bx + box_w / 2, cy + hint_px * 1.1), text, font=font, fill=(*ink[:3], 170), anchor="mm")

    # ── the reveal ────────────────────────────────────────────────────────
    def _group_layout(self, view, area):
        """Each group's card with its players' tokens underneath, smallest group first; the ban nobody named
        gets a column of its own at the end."""
        groups = view["groups"]
        lonely_ban = view.get("ban") and not any(group["banned"] for group in groups)
        count = len(groups) + bool(lonely_ban)
        most = max(len(group["players"]) for group in groups)
        band_ratio = self._band_ratio(most)
        aspect = CARD_ASPECT / (1 + band_ratio * CARD_ASPECT)       # card plus band, width / height
        gap = max(6, round((area[2] - area[0]) * .02))
        x0, y0, x1, y1 = area
        card_w, total_h, positions = _grid(count, area, aspect, gap, max_height=(y1 - y0))
        card_w = min(card_w, round((y1 - y0) * aspect))
        card_h = round(card_w / CARD_ASPECT)
        band = round(card_w * band_ratio)
        return {"positions": positions, "card_w": card_w, "card_h": card_h, "band": band,
                "lonely_ban": positions[-1] if lonely_ban else None}

    def _dim(self, canvas, x, y, w, h):
        canvas.alpha_composite(Image.new("RGBA", (max(1, w), max(1, h)), DIM), (round(x), round(y)))

    def _draw_x(self, canvas, x, y, w, h, progress):
        """The ban's red X across a card, landing from larger, with BANNED across its top."""
        if progress <= 0:
            return
        layer = Image.new("RGBA", canvas.size)
        draw = ImageDraw.Draw(layer)
        scale = 1 + .6 * (1 - _smooth(progress))
        cx, cy = x + w / 2, y + h / 2
        half_w, half_h = w * .42 * scale, h * .3 * scale
        width = max(6, round(w * .11))
        for a, b in (((cx - half_w, cy - half_h), (cx + half_w, cy + half_h)),
                     ((cx - half_w, cy + half_h), (cx + half_w, cy - half_h))):
            draw.line((a, b), fill=(20, 0, 5, 255), width=width + max(4, width // 3))
            draw.line((a, b), fill=BAN_RED, width=width)
        font, text = _fit("BANNED", max(10, round(w * .15)), 9, w * .9)
        tag_h = round(font.size * 1.5)
        top = y + round(h * .1)
        draw.rectangle((x + w * .05, top, x + w * .95, top + tag_h), fill=BAN_RED, outline=(20, 0, 5, 255),
                       width=max(1, self.border // 2))
        draw.text((x + w / 2, top + tag_h / 2), text, font=font, fill=WHITE, anchor="mm")
        alpha = min(1.0, progress * 2)
        if alpha < 1:
            layer.putalpha(layer.getchannel("A").point(lambda a: round(a * alpha)))
        canvas.alpha_composite(layer)

    def _banner_chip(self, canvas, view, x, y, w, result):
        """Who banned it, above the banned anime: "Banned by Aiko", then their point at the result."""
        name = view.get("banner")
        if not name:
            return
        points = next((award["points"] for award in view.get("awards") or () if award["name"] == name), 0)
        label = f"{name} +{points}" if result and points else f"Banned by {name}"
        px = max(9, round(w * .12))
        font, label = _fit(label, px, 8, w * 1.6)
        chip_w, chip_h = round(_width(font, label) + px), round(px * 1.5)
        left, top = round(x + (w - chip_w) / 2), round(y - chip_h - max(6, px * .6))
        self._token_chip(ImageDraw.Draw(canvas), (left, top, left + chip_w, top + chip_h), name, label, edge=BAN_RED)

    def _draw_groups(self, canvas, view, area, since):
        layout = self._group_layout(view, area)
        groups = view["groups"]
        w, h, band = layout["card_w"], layout["card_h"], layout["band"]
        step = view.get("group_step", REVEAL_STEP)
        stamp_at = REVEAL_LEAD + max(0, len(groups) - 1) * step + REVEAL_STEP
        stamp = min(1.0, (since - stamp_at) / STAMP) if view.get("ban") else 0.0
        result = view["phase"] == "result"
        awards = {award["name"]: award["points"] for award in view.get("awards") or ()}
        for index, (group, (x, y)) in enumerate(zip(groups, layout["positions"])):
            appear = _smooth((since - REVEAL_LEAD - index * step) / APPEAR)
            if appear <= 0:
                continue
            layer = Image.new("RGBA", canvas.size) if appear < 1 else canvas
            lift = round(h * .06 * (1 - appear))
            top = y + lift
            winner = result and group["winner"]
            if winner:
                self._frame(ImageDraw.Draw(layer), x, top, w, h, GOLD)
            self._card(layer, x, top, w, h, card=group["anime"], caption=group["anime"]["title"], wrap=2,
                       number=len(group["players"]), thick=winner)
            self.hitboxes.append(((x, top, x + w, top + h), group["anime"]))
            if result and not winner:
                self._dim(layer, x, top, w, h)
            labels = {name: f"{name} +{awards[name]}" for name in group["players"] if awards.get(name)} if result else {}
            draw = ImageDraw.Draw(layer)
            for name, label, rect in self._token_layout(x, top + h, w, band, group["players"], labels):
                self._token_chip(draw, rect, name, label, edge=GOLD if winner else None)
            if group["banned"] and stamp > 0:
                self._draw_x(layer, x, top, w, h, stamp)
                self._banner_chip(layer, view, x, top, w, result)
            if layer is not canvas:
                layer.putalpha(layer.getchannel("A").point(lambda a: round(a * appear)))
                canvas.alpha_composite(layer)
        if layout["lonely_ban"] and stamp > 0:      # nobody named the banned anime: it shows on its own
            x, y = layout["lonely_ban"]
            small_w, small_h = round(w * .8), round(h * .8)
            x, y = x + (w - small_w) // 2, y + (h - small_h) // 2
            self._card(canvas, x, y, small_w, small_h, card=view["ban"], caption=view["ban"]["title"], wrap=2)
            self.hitboxes.append(((x, y, x + small_w, y + small_h), view["ban"]))
            self._dim(canvas, x, y, small_w, small_h)
            self._draw_x(canvas, x, y, small_w, small_h, stamp)
            self._banner_chip(canvas, view, x, y, small_w, result)
            draw = ImageDraw.Draw(canvas)
            font, text = _fit("NOBODY NAMED IT", max(10, round(small_w * .11)), 9, small_w * 1.2)
            draw.text((x + small_w / 2, y + small_h + round(band * .25)), text, font=font, fill=WHITE, anchor="mm",
                      stroke_width=max(1, self.border // 2), stroke_fill=(0, 0, 0, 255))
        if result and not any(group["winner"] for group in groups):
            draw = ImageDraw.Draw(canvas)
            x0, y0, x1, y1 = area
            lowest = max(y for _x, y in layout["positions"]) + h + band
            draw.text(((x0 + x1) / 2, min(y1 - self.fs(16), lowest + self.fs(24))),
                      "NO GROUP OF TWO OR MORE: NO MAJORITY THIS ROUND",
                      font=_font(self.fs(28)), fill=WHITE, anchor="mm", stroke_width=max(2, self.border),
                      stroke_fill=(0, 0, 0, 255))
