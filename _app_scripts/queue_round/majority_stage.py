"""Majority board on the mpv window: the prompt at the top, the players in a strip underneath.

While the prompt is picked, three face-down cards wait in the middle. While everyone answers, each player's
token fills in once they have (without showing what), the banner's framed in red. At the reveal the answers
come out as cards grouped by franchise, smallest group first, each with its players' tokens underneath: each
zooms up in the middle of the board, then goes into a grid that only makes room for the cards out so far, so
its size never tells how many answers there are. Then the ban: the board dims for "WHAT DID AIKO BAN?", the
banned anime comes up in the middle (out of the grid, or from nowhere if nobody named it), a red X slams onto
it, whoever named it is caught and the banner's points show, and it goes back into the grid. Then the biggest
group lights up gold and plays its theme. The bottom of the screen is kept for the strip, and then for that
anime's info popup.
"""

from PIL import Image, ImageDraw

from _app_scripts.playback import osd_text
from _app_scripts.queue_round import party_lobby
from _app_scripts.queue_round.majority_game import (
    BAN_ASK, BAN_BACK, BAN_CAUGHT, BAN_HOLD, BAN_RISE, BAN_SLAM, REVEAL_LEAD, REVEAL_SETTLE, REVEAL_STEP,
)
from _app_scripts.queue_round.party_stage import (
    CARD_ASPECT, IMAGE_ASPECT, RECAP_DONE, WHITE, PartyStage, _drawable, _fit, _font, _grid, _mid_ink, _panel_colors,
    _smooth, _width,
)


HEADER = "Majority"
INFO = "Majority Info"
TURN = "Majority Turn"
STRIP_SHARE = 0.17        # of the screen's height kept under the board: the players, then the info popup
ZOOM = 0.35               # a group's card zooming up in the middle of the board...
FLY = 0.5                 # ...and, at the end of its turn, flying into the grid as the grid makes room for it;
                          # once they're all in, the grid grows to fill the board, then the ban
SPOTLIGHT = 0.92          # of the board's height: the card in the middle, with its players
GRID_TALLEST = 0.6        # of the board's height: the grid's cards (with their players), until they're all in
SPOT_DIM = 170            # how dark the board goes behind the card in the middle
ASK_FADE = 0.3            # the board dimming for the ban's question
SLAM_FROM = 1.9           # how large the ban's X starts, slamming down onto the card
CHIP_PX = 0.12            # per card width: the banner's chip above the banned anime (and 0.6 of it for its gap)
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
    CLOCKED_PHASES = ("reveal",)
    SOUNDS = ("ban",)

    def header_text(self, view):
        return header_text(view)

    def info_text(self, view):
        return info_text(view, self.join_url)

    def _cover_cards(self, view):
        cards = [group["anime"] for group in view.get("groups") or ()]
        samples = view.get("rules_samples") or {}
        return cards + ([view["ban"]] if view.get("ban") else []) + list(samples.get("answers", ()))

    # ── the lobby ─────────────────────────────────────────────────────────
    def lobby_rules(self, view):
        """How to play in three pictures: the prompt picked from three, an answer to it, and the groups."""
        samples = view.get("rules_samples") or {}
        if not samples:
            return None
        scoring, ban = view["scoring"], view.get("ban_setting")
        rows = [("pts", scoring["majority"], "**Naming the anime most people picked** (ties all score)")]
        groups = "The anime **most people picked** scores."
        if ban:
            rows.append(("pts", scoring["banner"], f"**The banner**, for each player who names their ban: up to "
                                                   f"+{scoring['banner_most']}"))
            groups += (f" With **{view.get('ban_minimum', 5)}+ players**, one is secretly **banned**: name it, "
                       "score nothing.")
        picking = ("The host picks a **prompt** each round, or writes one." if view.get("host_picks") else
                   "Each round, a player picks a **prompt** from three, or writes one.")
        return party_lobby.Rules(
            goal="Name the anime **most people** will, for each prompt.",
            steps=((picking, lambda canvas, box: party_lobby.choices(self, canvas, box, samples["offers"], ("",) * 3,
                                                                     samples["picked"])),
                   ("Everyone names **an anime** that fits: the one you think **most people** will.",
                    lambda canvas, box: self._rules_answer(canvas, box, samples)),
                   (groups, lambda canvas, box: self._rules_groups(canvas, box, samples, view))),
            scoring=tuple(rows), ending=party_lobby.game_end(view))

    def _rules_answer(self, canvas, box, samples):
        """The prompt, and under it an anime named for it."""
        x0, y0, x1, y1 = box
        k = party_lobby.scale(self)
        draw = ImageDraw.Draw(canvas)
        ink = _panel_colors()[1]
        split = y0 + round((y1 - y0) * .45)
        px = round(32 * k)
        lines = osd_text._ass_wrap_text(_drawable(samples["prompt"]), px, x1 - x0)
        while px > 12 and (len(lines) * px * 1.25 > split - y0 or any(_width(_font(px), line) > x1 - x0
                                                                      for line in lines)):
            px -= 1
            lines = osd_text._ass_wrap_text(_drawable(samples["prompt"]), px, x1 - x0)
        line_h = round(px * 1.25)
        top = y0 + (split - y0 - len(lines) * line_h) / 2
        for index, line in enumerate(lines):
            draw.text(((x0 + x1) / 2, top + (index + .5) * line_h), line, font=_font(px), fill=ink, anchor="mm")
        answer = samples["answers"][0]
        h = y1 - split - round(14 * k)
        w = round(h * IMAGE_ASPECT)
        label = _font(round(18 * k))
        font, title = _fit(answer["title"], 30 * k, 12, x1 - x0 - w - round(20 * k))
        width = w + round(16 * k) + max(_width(font, title), _width(label, "YOUR ANSWER"))
        left = round((x0 + x1 - width) / 2)
        top = y1 - h
        self._card(canvas, left, top, w, h, card=answer)
        draw = ImageDraw.Draw(canvas)
        tx = left + w + round(16 * k)
        draw.text((tx, top + h / 2 - font.size * .2), "YOUR ANSWER", font=label, fill=_mid_ink(), anchor="ls")
        draw.text((tx, top + h / 2 + font.size * .15), title, font=font, fill=ink, anchor="lt")

    def _rules_groups(self, canvas, box, samples, view):
        """The answers in groups, each card with who named it: three players, the biggest group, framed in gold;
        two more; and one more, or with bans on, one who named the banned anime."""
        x0, y0, x1, y1 = box
        names = party_lobby.SAMPLE_NAMES
        ban = view.get("ban_setting")
        # The banner (Jun) sits the answers out.
        players = [[names[0], names[2], names[3]], [names[4]], [names[5]]] if ban else \
            [list(names[:3]), [names[3], names[4]], [names[5]]]
        groups = [{"anime": anime, "players": group, "winner": index == 0, "banned": bool(ban) and index == 2}
                  for index, (anime, group) in enumerate(zip(samples["answers"], players))]
        scoring = view["scoring"]
        shown = {"phase": "result", "scoring": scoring, "banner": names[1] if ban else None,
                 "awards": [{"name": name, "points": scoring["majority"]} for name in players[0]]}
        room = round((y1 - y0) * .16) if ban else 0     # the banner's chip goes over the banned anime
        slots = self._grid_layout((x0, y0 + room, x1, y1), groups, 3, tallest=1.0)
        for group, slot in zip(groups, slots):
            self._draw_group(canvas, shown, group, slot, stamp=1.0 if group["banned"] else 0.0, caught=True)

    def _reserved_bottom(self, view, h):
        # Kept the whole round, so the board never moves under the strip or the info popup.
        return round(h * STRIP_SHARE) if view["phase"] in ("pick", "answer", "reveal", "result") else 0

    def _animation(self, view, since):
        phase = view["phase"]
        recap = since if phase == "recap" else RECAP_DONE
        reveal = -1
        if phase == "reveal" and view.get("groups"):
            moment = self._moment(view, since)
            reveal = int(since * 20) if moment["moving"] else ("still", moment["index"], moment["part"])
        return reveal, int(recap * 15) if recap < RECAP_DONE else -1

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
    def _moment(self, view, since):
        """Where the reveal is: index is the group having its turn (len(groups) once they're all in the grid),
        zoom and fly how far its card has come up and gone down, and settle how far the full grid has grown to
        fill the board. With a ban, the grid only grows once the ban's had its moment, so the banned anime can come
        up larger than the grid's cards: ask how far the board has dimmed for its question, rise how far the banned
        anime has come up into the middle, stamp how far its X has landed, caught whether whoever named it has
        been caught, and back how far it has gone back into the grid (making room for itself if nobody named it).
        part is what a still frame shows, and moving whether anything is."""
        groups = view["groups"]
        count = len(groups)
        step = view.get("group_step", REVEAL_STEP)
        lonely = bool(view.get("ban")) and not any(group["banned"] for group in groups)
        moment = {"index": -1, "zoom": 0.0, "fly": 0.0, "settle": 0.0, "ask": 0.0, "rise": 0.0, "stamp": 0.0,
                  "caught": False, "back": 0.0, "lonely": lonely, "part": None, "moving": False}
        if since < REVEAL_LEAD:
            return moment
        turns = (since - REVEAL_LEAD) / step        # the result draws everything in place: since is infinite
        index = count if turns >= count else int(turns)
        moment["index"] = index
        if index < count:
            local = since - REVEAL_LEAD - index * step
            moment["zoom"] = _smooth(local / ZOOM)
            moment["fly"] = _smooth((local - (step - FLY)) / FLY)
            moment["moving"] = local < ZOOM or local > step - FLY
            return moment
        done = since - REVEAL_LEAD - count * step       # every card in: the grid fills the board
        if not view.get("ban"):
            moment["settle"] = _smooth(done / FLY)
            moment["moving"] = done < FLY
            return moment
        ban = done - REVEAL_SETTLE                      # ...or first, the ban
        moving = False
        if ban >= 0:
            landed = BAN_ASK + BAN_RISE + BAN_SLAM
            leave = landed + BAN_CAUGHT + BAN_HOLD
            moment["ask"] = min(1.0, ban / ASK_FADE)
            moment["rise"] = _smooth((ban - BAN_ASK) / BAN_RISE)
            moment["stamp"] = min(1.0, max(0.0, (ban - BAN_ASK - BAN_RISE) / BAN_SLAM))
            moment["caught"] = ban >= landed + BAN_CAUGHT
            moment["back"] = moment["settle"] = _smooth((ban - leave) / BAN_BACK)
            moving = ban < ASK_FADE or BAN_ASK <= ban < landed or leave <= ban < leave + BAN_BACK
            moment["part"] = ("ban", moment["stamp"] >= 1, moment["caught"], moment["back"] >= 1)
        moment["moving"] = moving
        return moment

    def _grid_layout(self, area, groups, slots, tallest=GRID_TALLEST):
        """Slots for this many cards, as large as they fit (up to tallest of the board's height), each with its
        players' tokens underneath (the band as tall as the biggest of these groups needs): a grid only as big as
        the cards out so far."""
        x0, y0, x1, y1 = area
        band_ratio = self._band_ratio(max((len(group["players"]) for group in groups), default=1))
        aspect = CARD_ASPECT / (1 + band_ratio * CARD_ASPECT)       # card plus band, width / height
        gap = max(6, round((x1 - x0) * .02))
        card_w, _total_h, positions = _grid(max(1, slots), area, aspect, gap, max_height=(y1 - y0) * tallest)
        return [(x, y, card_w, round(card_w / CARD_ASPECT), round(card_w * band_ratio)) for x, y in positions]

    def _spotlight(self, area, group):
        """The card having its turn, large in the middle of the board with its players underneath."""
        x0, y0, x1, y1 = area
        band_ratio = self._band_ratio(len(group["players"]))
        total_h = (y1 - y0) * SPOTLIGHT
        w = min(total_h * CARD_ASPECT / (1 + band_ratio * CARD_ASPECT), (x1 - x0) * .5)
        h, band = w / CARD_ASPECT, w * band_ratio
        return (x0 + (x1 - x0 - w) / 2, y0 + (y1 - y0 - h - band) / 2, w, h, band)

    def _ban_spot(self, area, players):
        """The banned anime up in the middle: like a group's turn, with room above it for who banned it, and
        larger, down into the strip's room (empty while the reveal plays)."""
        x0, y0, x1, y1 = area
        y1 = max(y1, self.strip[3]) if self.strip else y1
        band_ratio = self._band_ratio(max(1, players))
        above = CHIP_PX * 2.1                   # the chip, 1.5 of its text size tall, and its gap
        w = min((y1 - y0) * SPOTLIGHT / (above + 1 / CARD_ASPECT + band_ratio), (x1 - x0) * .5)
        h, band = w / CARD_ASPECT, w * band_ratio
        top = y0 + (y1 - y0 - above * w - h - band) / 2 + above * w
        return (x0 + (x1 - x0 - w) / 2, top, w, h, band)

    @staticmethod
    def _lonely_home(slot):
        """Where the ban nobody named sits in its grid slot: smaller than the answers' cards, in the middle."""
        x, y, w, h, band = slot
        return (x + w * .1, y + h * .1, w * .8, h * .8, band)

    @staticmethod
    def _between(start, end, t):
        """A card's slot (x, y, w, h, band) part way from one place to another."""
        return tuple(a + (b - a) * t for a, b in zip(start, end))

    @staticmethod
    def _scaled(slot, scale):
        """A card's slot shrunk about its middle, for zooming up from smaller."""
        x, y, w, h, band = slot
        return (x + w * (1 - scale) / 2, y + (h + band) * (1 - scale) / 2, w * scale, h * scale, band * scale)

    def _dim(self, canvas, x, y, w, h, amount=1.0):
        fill = (*DIM[:3], round(DIM[3] * amount))
        canvas.alpha_composite(Image.new("RGBA", (max(1, round(w)), max(1, round(h))), fill),
                               (max(0, round(x)), max(0, round(y))))

    def _draw_x(self, canvas, x, y, w, h, progress):
        """The ban's red X across a card, slamming down from larger, with BANNED across its top."""
        if progress <= 0:
            return
        layer = Image.new("RGBA", canvas.size)
        draw = ImageDraw.Draw(layer)
        landing = min(1.0, progress)
        scale = 1 + (SLAM_FROM - 1) * (1 - landing * landing)       # gathering speed until it hits
        cx, cy = x + w / 2, y + h / 2
        half_w, half_h = w * .42 * scale, h * .3 * scale
        width = max(6, round(w * .11 * scale))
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
        alpha = min(1.0, progress * 3)
        if alpha < 1:
            layer.putalpha(layer.getchannel("A").point(lambda a: round(a * alpha)))
        canvas.alpha_composite(layer)

    @staticmethod
    def _ban_points(view, group):
        """The banner's points for the players who named the banned anime: so many each, up to a limit."""
        scoring = view.get("scoring") or {}
        return min(len(group["players"]) * scoring.get("banner", 1), scoring.get("banner_most", 2))

    def _banner_chip(self, canvas, view, x, y, w, points):
        """Who banned it, above the banned anime: "Banned by Aiko", then "Aiko +2" once their points show."""
        name = view.get("banner")
        if not name:
            return
        label = f"{name} +{points}" if points else f"Banned by {name}"
        px = max(9, round(w * CHIP_PX))
        font, label = _fit(label, px, 8, w * 1.6)
        chip_w, chip_h = round(_width(font, label) + px), round(px * 1.5)
        left, top = round(x + (w - chip_w) / 2), round(y - chip_h - max(6, px * .6))
        self._token_chip(ImageDraw.Draw(canvas), (left, top, left + chip_w, top + chip_h), name, label, edge=BAN_RED)

    def _draw_group(self, canvas, view, group, slot, *, stamp=0.0, caught=False, fast=False, appear=1.0):
        """A group's card with its players' tokens underneath: once caught, the banned one's edged red; at the
        result the biggest group's framed gold and the rest dimmed, with the points on the tokens."""
        x, y, w, h, band = (round(value) for value in slot)
        if w < 8 or h < 8:
            return
        layer = Image.new("RGBA", canvas.size) if appear < 1 else canvas
        result = view["phase"] == "result"
        winner = result and group["winner"]
        if winner:
            self._frame(ImageDraw.Draw(layer), x, y, w, h, GOLD)
        self._card(layer, x, y, w, h, card=group["anime"], caption=group["anime"]["title"], wrap=2,
                   number=len(group["players"]), thick=winner, fast=fast)
        self.hitboxes.append(((x, y, x + w, y + h), group["anime"]))
        if result and not winner:
            self._dim(layer, x, y, w, h)
        awards = {award["name"]: award["points"] for award in view.get("awards") or ()} if result else {}
        labels = {name: f"{name} +{awards[name]}" for name in group["players"] if awards.get(name)}
        edge = GOLD if winner else BAN_RED if group["banned"] and caught else None
        draw = ImageDraw.Draw(layer)
        for name, label, rect in self._token_layout(x, y + h, w, band, group["players"], labels):
            self._token_chip(draw, rect, name, label, edge=edge)
        if group["banned"] and stamp > 0:
            self._draw_x(layer, x, y, w, h, stamp)
            self._banner_chip(layer, view, x, y, w, self._ban_points(view, group) if caught else 0)
        if layer is not canvas:
            layer.putalpha(layer.getchannel("A").point(lambda a: round(a * appear)))
            canvas.alpha_composite(layer)

    def _draw_lonely_ban(self, canvas, view, slot, *, stamp, caught, dim, fast=False, appear=1.0):
        """The ban nobody named: its card alone, with the X, and "NOBODY NAMED IT" once that's shown; dimmed once
        it's back in the grid."""
        x, y, w, h, band = (round(value) for value in slot)
        if w < 8 or h < 8:
            return
        layer = Image.new("RGBA", canvas.size) if appear < 1 else canvas
        self._card(layer, x, y, w, h, card=view["ban"], caption=view["ban"]["title"], wrap=2, fast=fast)
        self.hitboxes.append(((x, y, x + w, y + h), view["ban"]))
        if dim > 0:
            self._dim(layer, x, y, w, h, dim)
        self._draw_x(layer, x, y, w, h, stamp)
        if stamp > 0:
            self._banner_chip(layer, view, x, y, w, 0)
        if caught:
            draw = ImageDraw.Draw(layer)
            font, text = _fit("NOBODY NAMED IT", max(10, round(w * .11)), 9, w * 1.2)
            draw.text((x + w / 2, y + h + round(band * .25)), text, font=font, fill=WHITE, anchor="mm",
                      stroke_width=max(1, self.border // 2), stroke_fill=(0, 0, 0, 255))
        if layer is not canvas:
            layer.putalpha(layer.getchannel("A").point(lambda a: round(a * appear)))
            canvas.alpha_composite(layer)

    def _draw_question(self, canvas, view, area, alpha):
        """"WHAT DID AIKO BAN?" across the dimmed board, before the banned anime comes up."""
        if alpha <= 0:
            return
        name = view.get("banner")
        question = f"WHAT DID {name.upper()} BAN?" if name else "WHAT WAS BANNED?"
        x0, y0, x1, y1 = area
        font, question = _fit(question, self.fs(64), self.fs(28), (x1 - x0) * .9)
        layer = canvas if alpha >= 1 else Image.new("RGBA", canvas.size)
        ImageDraw.Draw(layer).text(((x0 + x1) / 2, (y0 + y1) / 2), question, font=font, fill=WHITE, anchor="mm",
                                   stroke_width=max(3, self.border * 2), stroke_fill=(0, 0, 0, 255))
        if layer is not canvas:
            layer.putalpha(layer.getchannel("A").point(lambda a: round(a * alpha)))
            canvas.alpha_composite(layer)

    def _draw_ban(self, canvas, view, area, moment, slots, after):
        """The ban, once every card's in the grid (in slots now, and after once it's grown): the board dims for
        the question, the banned anime comes up in the middle (out of the grid, or from smaller if nobody named
        it), its X slams down, whoever named it is caught, and it goes back into the grid as the grid grows."""
        groups = view["groups"]
        ask, rise, back = moment["ask"], moment["rise"], moment["back"]
        shade = ask * (1 - back)
        if shade > 0:
            canvas.alpha_composite(Image.new("RGBA", canvas.size, (0, 0, 0, round(SPOT_DIM * shade))))
        self._draw_question(canvas, view, area, ask * (1 - min(1.0, rise * 2)))
        banned = next((index for index, group in enumerate(groups) if group["banned"]), None)
        if banned is None and back >= 1:    # nobody named it: it stays in a slot of its own, small and dimmed
            self._draw_lonely_ban(canvas, view, self._lonely_home(after[len(groups)]), stamp=1.0, caught=True, dim=1.0)
        if rise <= 0 or back >= 1:
            return
        if moment["stamp"] >= 1 and not moment["caught"]:
            self.frame_sound = ("ban", 0)
        group = groups[banned] if banned is not None else None
        spot = self._ban_spot(area, len(group["players"]) if group else 0)
        if back > 0:        # back to its slot, wherever the growing grid has it now
            home = slots[banned] if group else self._lonely_home(after[len(groups)])
            slot = self._between(spot, home, back)
        elif group:
            slot = self._between(slots[banned], spot, rise)     # lifted out of the grid
        else:
            slot = self._scaled(spot, .7 + .3 * rise)           # zooming up from smaller
        if group:
            self._draw_group(canvas, view, group, slot, stamp=moment["stamp"], caught=moment["caught"],
                             fast=moment["moving"])
        else:
            self._draw_lonely_ban(canvas, view, slot, stamp=moment["stamp"], caught=moment["caught"], dim=back,
                                  fast=moment["moving"], appear=min(1.0, rise * 1.6))

    def _draw_groups(self, canvas, view, area, since):
        """The groups so far in their grid, the one having its turn large in the middle (or on its way down), and
        then the ban."""
        groups = view["groups"]
        moment = self._moment(view, since)
        index, count = moment["index"], len(groups)
        if index < 0:
            return
        placed = min(index, count)
        moving = moment["moving"]
        if index < count:       # a card having its turn: the grid makes room for it as it goes down
            before = self._grid_layout(area, groups[:placed], placed)
            after = self._grid_layout(area, groups[:placed + 1], placed + 1)
            slots = [self._between(start, end, moment["fly"]) for start, end in zip(before, after)]
        else:   # every card in: the grid grows to fill the board (as the ban goes back, if there is one)...
            room = count + 1 if moment["lonely"] and moment["back"] > 0 else count  # ...making room for one nobody named
            after = self._grid_layout(area, groups, room, tallest=1.0)
            if moment["settle"] < 1:
                before = self._grid_layout(area, groups, count)
                slots = [self._between(start, end, moment["settle"]) for start, end in zip(before, after)]
            else:
                slots = after
        lifted = moment["rise"] > 0 and moment["back"] < 1     # the banned anime, up in the middle
        for group, slot in zip(groups[:placed], slots):
            if not (group["banned"] and lifted):
                self._draw_group(canvas, view, group, slot, stamp=moment["stamp"], caught=moment["caught"],
                                 fast=moving)
        if index < count:
            group = groups[index]
            spot = self._spotlight(area, group)
            shown = moment["zoom"] * (1 - moment["fly"])
            if shown > 0:       # the board darkens behind the card in the middle
                canvas.alpha_composite(Image.new("RGBA", canvas.size, (0, 0, 0, round(SPOT_DIM * shown))))
            if moment["fly"] > 0:
                slot = self._between(spot, after[placed], moment["fly"])
            else:               # zooming up from smaller
                slot = self._scaled(spot, .7 + .3 * moment["zoom"])
            self._draw_group(canvas, view, group, slot, fast=moving, appear=min(1.0, moment["zoom"] * 1.6))
        elif view.get("ban"):
            self._draw_ban(canvas, view, area, moment, slots, after)
        if view["phase"] == "result" and not any(group["winner"] for group in groups):
            draw = ImageDraw.Draw(canvas)
            x0, y0, x1, y1 = area
            lowest = max(round(y + h + band) for _x, y, _w, h, band in after)
            draw.text(((x0 + x1) / 2, min(y1 - self.fs(16), lowest + self.fs(24))),
                      "NO GROUP OF TWO OR MORE: NO MAJORITY THIS ROUND",
                      font=_font(self.fs(28)), fill=WHITE, anchor="mm", stroke_width=max(2, self.border),
                      stroke_fill=(0, 0, 0, 255))
