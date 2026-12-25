"""Storyteller board on the mpv window; the shared drawing lives in party_stage."""

import math

from PIL import Image, ImageDraw

from _app_scripts.playback import osd_text
from _app_scripts.queue_round import party_lobby
from _app_scripts.queue_round.party_stage import (  # noqa: F401  (re-exported for tests and tools)
    CAPTION_RATIO, CARD_ASPECT, IMAGE_ASPECT, LABEL_SIZE, MUTED, RECAP_DONE, SAFE_WIDTH, TILE_EDGE, TILE_FILL, TOKEN_PX,
    WHITE, Art, PartyStage, _fetch_cover, _fit, _font, _grid, _need_more, _smooth, _width, countdown_text,
)
from _app_scripts.queue_round.storyteller_game import HAND_SIZE, SAMPLE_PICK, SAMPLES


HEADER = "Storyteller"
INFO = "Storyteller Info"
TURN = "Storyteller Turn"
REVEAL_RISE = 0.5         # seconds for a revealed card to rise out of the voting grid
RESULT_STEP = 0.4         # seconds between the lines of a revealed result
CLUE_APPEAR = 0.45        # seconds for the clue box to fade up
LOOK_STEP = 1.0          # how long the storyteller considers each card before looking at the next
LOOK_TRANSITION = 0.35   # seconds to raise or lower a card
LOOK_FRAMES = 8          # redraw only when the card moves to a new lift step
LOOKS = (2, 2, 4, 1, 1, 3, 5, 0, 0, 3, 4, 4, 1, 5, 3)     # repeat some cards to linger on them
FAN_SPREAD = 9            # degrees between neighbouring cards in the fan
STORYTELLER_GOLD = (255, 200, 40, 255)     # the frame around the storyteller's card once it's revealed

RULES = (    # **text** is drawn bold
    "Everyone gets a **secret hand** of anime cards. Don’t tell anyone what you have!",
    "The **storyteller** picks one of their anime and gives a **clue**. "
    "No need to know the anime: a clue about the cover works too.",
    "Everyone else **plays an anime** from their hand that fits the clue.",
    "Then everyone **votes** for the storyteller’s anime.",
    "New arrivals can join the vote even if they missed the decoys.",
    "You can swap the anime you played, or change your vote, until time’s up.",
)
SCORING = (
    "**Find the storyteller’s anime:** 3 PTS, and the storyteller gets 3.",
    "**Everyone finds it:** 2 PTS each, the storyteller gets 0.",
    "**No one finds it:** 2 PTS each, the storyteller gets 0.",
    "**Fool someone:** +1 PT for every vote your anime gets.",
)


def header_text(view):
    phase = view["phase"]
    if phase in ("lobby", "waiting"):
        return "STORYTELLER"
    if phase == "clue":
        return f"{view['storyteller']} IS THE STORYTELLER"     # names keep their own casing
    if phase == "decoy":
        return f"{view['storyteller']}’s CLUE"     # the clue itself fills the middle
    if phase in ("vote", "reveal"):
        return f"“{view['clue']}”"
    return "FINAL STANDINGS" if phase == "finished" else "ROUND SCORES"


def info_text(view, join_url=""):
    if view["paused"] and view["phase"] not in ("finished", "lobby"):   # players can still join a paused lobby
        return "PAUSED"
    phase = view["phase"]
    status = view["status"].rstrip(".").upper()
    if phase == "lobby":
        if join_url:
            return f"JOIN: {join_url}"    # how many more are needed shows in the players panel
        return _need_more(view) or "JOIN ON THE PLAYER PAGE"
    if phase == "waiting":
        return _need_more(view) or status or "NEXT TURN SOON"
    if phase == "clue":
        return status or "CHOOSING A CARD"
    if phase == "decoy":
        return f"{view['cards_ready']}/{len(view['seats'])} CARDS IN"
    if phase == "vote":
        voters = view["votes_ready"] + len(view["waiting_for"])
        return f"{view['votes_ready']}/{voters} VOTES IN"
    if phase == "reveal":   # the info popup uses this space while a card's clip plays
        return {"tokens": "THE VOTES ARE IN", "summary": "EVERY CARD REVEALED"}.get(view.get("reveal_stage"))
    return None


def _looking_at(view, since):
    """Which card is lifting and how far, or None when the fan is at rest."""
    if view["phase"] != "clue" or view["paused"]:
        return None
    beat, elapsed = divmod(max(0, since), LOOK_STEP)
    step = int(beat) % len(LOOKS)
    card = LOOKS[step] % HAND_SIZE
    height = 1.0
    if beat == 0 or LOOKS[step - 1] % HAND_SIZE != card:
        height = min(height, elapsed / LOOK_TRANSITION)
    if LOOKS[(step + 1) % len(LOOKS)] % HAND_SIZE != card:
        height = min(height, (LOOK_STEP - elapsed) / LOOK_TRANSITION)
    frame = round(_smooth(height) * LOOK_FRAMES)
    return (card, frame) if frame else None


class Stage(PartyStage):
    HEADER, INFO, TURN = HEADER, INFO, TURN
    RULES, SCORING = RULES, SCORING
    SOUNDS = ("card_up", "storyteller_card")

    def __init__(self, player):
        super().__init__(player)
        self.last_cover = None      # (card id, rect) of the last card shown in the spotlight
        self.card_backs = {}        # (width, height, lifted, degrees) -> a face-down card, turned

    def _draw_token_flight(self, canvas, cards, area, since, ballots):
        """The votes stage: the tokens waiting under the board fly one by one to the cards they voted for.

        Returns False once the animation is over, so the caller draws the settled row instead.
        """
        w, h, band, positions = self._vote_layout(cards, area)
        targets = {}
        for card, (x, y) in zip(cards, positions):
            names = card.get("voters") or []
            placed = self._token_layout(x, y + h, w, band, names)
            for slot, name in enumerate(names):
                targets[name] = placed[min(slot, len(placed) - 1)]     # a crowded card's extras land on "+N"
        slots, flights = self._token_flights(ballots, targets)
        if not flights or since >= self.tokens_end:
            return False
        for index, (card, (x, y)) in enumerate(zip(cards, positions)):
            self._card(canvas, x, y, w, h, card=card, caption=card["title"], number=index + 1)
        self._draw_flights(canvas, since, slots, flights, targets)
        return True

    def _storyteller_frame(self, canvas, x, y, w, h):
        """A gold frame just outside the storyteller's card, so it stands out from the decoys."""
        width = max(3, round(self.border * 1.5))
        out = max(2, self.border) + width
        ImageDraw.Draw(canvas).rectangle((x - out, y - out, x + w - 1 + out, y + h - 1 + out),
                                         outline=STORYTELLER_GOLD, width=width)

    def _board_card(self, canvas, card, x, y, w, h, band, index):
        """A card on the board: its votes as tokens underneath, and its owner once revealed."""
        owner = card.get("owner")
        answer = bool(owner and card.get("answer"))
        if answer:
            self._storyteller_frame(canvas, x, y, w, h)
        self._card(canvas, x, y, w, h, card=card, caption=card["title"], number=None if owner else index + 1,
                   plate=owner, plate_colors=self.colors(owner) if owner else None,
                   caption_inverse=answer, thick=answer)     # the storyteller's card: a white title, heavier border
        if card.get("voters"):
            self._tokens(ImageDraw.Draw(canvas), x, y + h, w, band, card["voters"])

    def _draw_seats(self, canvas, view, area, since):
        seats = view["seats"]
        order = [seat for seat in seats if seat["storyteller"]] + [seat for seat in seats if not seat["storyteller"]]
        choosing_clue = view["phase"] == "clue"
        if choosing_clue:
            order = [seat for seat in order if seat["storyteller"]]   # only the storyteller acts now
        if not order:
            return
        gap = max(6, round((area[2] - area[0]) * .015))
        w, h, positions = _grid(len(order), area, CARD_ASPECT, gap, max_height=(area[3] - area[1]) * .72)
        for seat, (x, y) in zip(order, positions):
            if choosing_clue and not seat["submitted"]:
                room = (area[3] - area[1]) * .1         # a little more of the board than the one card had
                self._draw_choosing(canvas, seat["name"], (area[0], max(area[1], y - room), area[2],
                                                           min(area[3], y + h + room)), w, _looking_at(view, since))
                continue
            self._card(canvas, x, y, w, h, caption=seat["name"], caption_colors=self.colors(seat["name"]),
                       face_down=seat["submitted"], empty=not seat["submitted"], thick=seat["storyteller"])

    def _draw_choosing(self, canvas, name, box, seat_w, look):
        """The storyteller choosing: their hand face down in a fan, the card they're looking at lifted out of it
        with a gold edge, and their name underneath."""
        x0, y0, x1, y1 = box
        band_h = max(12, round(seat_w * CAPTION_RATIO))
        gap = max(4, band_h // 3)
        # The fan in units of a card's width, round a point below the hand. How far it reaches comes from every
        # card's corners, lifted or not, so the fan doesn't move as cards lift.
        card_h = 1 / IMAGE_ASPECT
        radius, lift = card_h * 2.4, card_h * .15
        angles = [math.radians((index - (HAND_SIZE - 1) / 2) * FAN_SPREAD) for index in range(HAND_SIZE)]
        xs, ys = [], []
        for angle in angles:
            sin, cos = math.sin(angle), math.cos(angle)
            for distance in (radius, radius + lift):
                for dx, dy in ((-.5, -card_h / 2), (.5, -card_h / 2), (.5, card_h / 2), (-.5, card_h / 2)):
                    xs.append(distance * sin + dx * cos - dy * sin)
                    ys.append(-distance * cos + dx * sin + dy * cos)
        unit = min((x1 - x0) * .9 / (max(xs) - min(xs)), (y1 - y0 - band_h - gap) / (max(ys) - min(ys)))
        if unit < 6:
            return
        fan_h = (max(ys) - min(ys)) * unit
        first = y0 + (y1 - y0 - fan_h - gap - band_h) / 2        # the fan and the name, centred together
        pivot_x, pivot_y = (x0 + x1) / 2 - (max(xs) + min(xs)) / 2 * unit, first - min(ys) * unit
        width, height = max(4, round(unit)), max(6, round(unit * card_h))
        lifted, frame = look if look is not None else (None, 0)
        order = [index for index in range(HAND_SIZE) if index != lifted] + ([lifted] if lifted is not None else [])
        for index in order:     # the lifted card over its neighbours
            angle = angles[index]
            distance = (radius + (lift * frame / LOOK_FRAMES if index == lifted else 0)) * unit
            back = self._card_back(width, height, index == lifted, round(math.degrees(angle), 3))
            canvas.alpha_composite(back, (round(pivot_x + distance * math.sin(angle) - back.width / 2),
                                          round(pivot_y - distance * math.cos(angle) - back.height / 2)))
        top, band_w = round(first + fan_h + gap), round(seat_w)
        left = round((x0 + x1 - band_w) / 2)
        fill, ink = self.colors(name)
        draw = ImageDraw.Draw(canvas)
        draw.rectangle((left, top, left + band_w - 1, top + band_h - 1), fill=fill)
        font, text = _fit(name, band_h * .5, max(9, band_h * .28), band_w - 2 * max(4, self.border))
        draw.text((left + band_w / 2, top + band_h / 2), text, font=font, fill=ink, anchor="mm")

    def _card_back(self, width, height, lifted, degrees):
        """A face-down card turned by degrees (clockwise), gold-edged when lifted; kept, as the fan only has a few."""
        key = (width, height, lifted, degrees)
        back = self.card_backs.get(key)
        if back is None:
            if len(self.card_backs) > 64:
                self.card_backs.clear()
            border = max(2, round(width * .035))
            # A dark rim round the edge, so where cards overlap the one in front ends cleanly.
            rim = max(1, border // 2)
            card = Image.new("RGBA", (width + 2 * rim, height + 2 * rim), (*TILE_FILL[:3], 255))
            draw = ImageDraw.Draw(card)
            draw.rectangle((rim, rim, rim + width - 1, rim + height - 1), fill=(*TILE_FILL[:3], 255),  # solid: they overlap
                           outline=STORYTELLER_GOLD if lifted else (*TILE_EDGE[:3], 255),
                           width=border * (2 if lifted else 1))
            inset = rim + max(3, width // 9)
            draw.rectangle((inset, inset, card.width - inset - 1, card.height - inset - 1),
                           outline=(90, 90, 90, 255), width=max(1, border // 2))     # solid, as is the diamond
            size = width * .16
            mid_x, mid_y = card.width / 2, card.height / 2
            draw.polygon([(mid_x, mid_y - size), (mid_x + size * .7, mid_y), (mid_x, mid_y + size),
                          (mid_x - size * .7, mid_y)], fill=STORYTELLER_GOLD if lifted else (120, 120, 120, 255))
            back = card.convert("RGBa").rotate(-degrees, Image.Resampling.BICUBIC, expand=True).convert("RGBA")
            self.card_backs[key] = back
        return back

    def _vote_layout(self, cards, area):
        """Card size and positions for voting and the reveal; each slot keeps a band under its card for votes."""
        gap = max(6, round((area[2] - area[0]) * .012))
        # Sized for the most votes one card can get, so nothing moves once they land.
        most = len(cards) - 1
        ratio = self._band_ratio(most)
        w, _slot_h, positions = _grid(len(cards), area, 1 / (1 / CARD_ASPECT + ratio), gap)
        whole = self._names_ratio(most)
        if whole > ratio:
            # A row for every vote keeps even long names whole; worth it while the cards stay nearly as big.
            whole_w, _slot_h, whole_positions = _grid(len(cards), area, 1 / (1 / CARD_ASPECT + whole), gap)
            if whole_w >= w * .95:
                return whole_w, round(whole_w / CARD_ASPECT), round(whole_w * whole), whole_positions
        h, band = round(w / CARD_ASPECT), round(w * ratio)
        # Height the cards can't use goes to the band, up to a row per vote, so long names stay whole.
        tops = sorted({y for _, y in positions})
        spare = (area[3] - area[1] - (len(tops) - 1) * gap) // len(tops) - h - band
        grow = max(0, min(spare, round(w * self._names_ratio(most)) - band))
        if grow:
            band += grow
            top = area[1] + (area[3] - area[1] - len(tops) * (h + band) - (len(tops) - 1) * gap) // 2
            positions = [(x, top + tops.index(y) * (h + band + gap)) for x, y in positions]
        return w, h, band, positions

    def _reveal_rows(self, card, spotlight):
        """The result panel under its owner header, as flows of segments: ("text", str) or ("chip", player, label)."""
        votes = card.get("votes", 0)
        kind = [("text", "THE STORYTELLER’S CARD" if card.get("answer") else "A DECOY")]
        tally = [("text", f"{votes} VOTE{'' if votes == 1 else 'S'}" if votes else "NO VOTES")]
        tally += [("chip", name, name) for name in card.get("voters", [])]
        awards = [("chip", award["name"], f"{award['name']}  +{award['points']}") for award in spotlight["awards"]]
        return card["owner"], [kind, tally], awards

    def _wrap_segments(self, segments, font, width, gap):
        """Flow text and chips into rows no wider than width (a chip wider than that gets a row to itself)."""
        rows, line, used = [], [], 0
        for segment in segments:
            size = self._segment_width(segment, font)
            if line and used + gap + size > width:
                rows.append(line)
                line, used = [], 0
            line.append(segment)
            used += (gap if used else 0) + size
        return rows + [line] if line else rows

    def _segment_width(self, segment, font):
        if segment[0] == "text":
            return round(_width(font, segment[1]))
        return round(_width(font, segment[2])) + 2 * round(font.size * .45)

    def _reveal_layout(self, card, spotlight, area):
        """The revealed card on the left; on the right a panel headed by whoever played it."""
        x0, y0, x1, y1 = area
        owner, flows, award_chips = self._reveal_rows(card, spotlight)
        gap = round((x1 - x0) * .03)
        cover_h = y1 - y0
        cover_w = round(cover_h * IMAGE_ASPECT)
        if x1 - x0 - cover_w - gap < (x1 - x0) * .38:         # keep the panel at least this wide
            cover_w = round((x1 - x0) * .62) - gap
            cover_h = round(cover_w / IMAGE_ASPECT)
        limit = min(x1 - x0 - cover_w - gap, round((x1 - x0) * .58))
        title_px, body_px = self.fs(60), self.fs(40)
        while True:
            pad = round(body_px * .7)
            wrap = limit - 2 * pad
            body_font, chip_gap = _font(body_px), round(body_px * .3)
            rows = [row for flow in flows for row in self._wrap_segments(flow, body_font, wrap, chip_gap)]
            awards = self._wrap_segments(award_chips, body_font, wrap, chip_gap)
            line_h, band_h = round(body_px * 1.6), round(title_px * 1.55)
            widths = [sum(self._segment_width(seg, body_font) for seg in row) + chip_gap * (len(row) - 1)
                      for row in rows + awards]
            header_w = _width(_font(title_px), f"{owner}’s CARD")
            box_h = band_h + 2 * pad + len(rows) * line_h + (round(body_px * .6) + len(awards) * line_h if awards else 0)
            fits = box_h <= y1 - y0 and max(widths) <= wrap and header_w <= wrap
            if fits or body_px <= 12:
                break
            title_px, body_px = max(14, title_px - 2), max(12, body_px - 1)
        box_w = max(round((x1 - x0) * .3), min(limit, round(max(widths + [header_w])) + 2 * pad))
        left = x0 + (x1 - x0 - cover_w - gap - box_w) // 2
        return {
            "owner": owner, "rows": rows, "awards": awards, "title_px": title_px, "body_font": body_font,
            "pad": pad, "line_h": line_h, "band_h": band_h, "chip_gap": chip_gap, "award_gap": round(body_px * .6),
            "cover": (left, y0 + (y1 - y0 - cover_h) // 2, cover_w, cover_h),
            "box": (left + cover_w + gap, y0 + (y1 - y0 - box_h) // 2, box_w, box_h),
        }

    def _draw_transition(self, canvas, card, cards, area, spot, t, rising):
        """Move a card between its slot in the row and the spotlight, fading the rest of the row."""
        ease = 1 - (1 - t) ** 3
        along = ease if rising else 1 - ease          # 0 = in its slot, 1 = in the spotlight
        w, h, band, positions = self._vote_layout(cards, area)
        index = next((i for i, other in enumerate(cards) if other["id"] == card["id"]), 0)
        fade = 1 - along
        if fade > .02:
            layer = Image.new("RGBA", canvas.size)
            for i, (other, (x, y)) in enumerate(zip(cards, positions)):
                if i != index:
                    self._board_card(layer, other, x, y, w, h, band, i)
            layer.putalpha(layer.getchannel("A").point(lambda alpha: round(alpha * fade)))
            canvas.alpha_composite(layer)
        gx, gy = positions[index]
        tx, ty, tw, th = spot
        self._card(canvas, round(gx + (tx - gx) * along), round(gy + (ty - gy) * along),
                   round(w + (tw - w) * along), round(h + (th - h) * along), card=card, fast=True)

    def _draw_board(self, canvas, cards, area, playing=None, settle=1.0):
        """The full row during the reveal; a card just shown in the spotlight settles back into its slot."""
        if playing and settle < 1 and self.last_cover and self.last_cover[0] == playing:
            card = next((card for card in cards if card["id"] == playing), None)
            if card is not None:
                self._draw_transition(canvas, card, cards, area, self.last_cover[1], settle, rising=False)
                return
        w, h, band, positions = self._vote_layout(cards, area)
        for index, (card, (x, y)) in enumerate(zip(cards, positions)):
            self._board_card(canvas, card, x, y, w, h, band, index)
            self.hitboxes.append(((x, y, x + w, y + h), card))

    def _draw_reveal(self, canvas, card, spotlight, area, cards, rise, shown):
        """Draw the revealed card; once settled, the result fills in one line at a time (`shown` lines)."""
        layout = self._reveal_layout(card, spotlight, area)
        self.last_cover = (card["id"], layout["cover"])     # where it settles back from afterwards
        if rise < 1:
            self._draw_transition(canvas, card, cards, area, layout["cover"], rise, rising=True)
            return
        draw = ImageDraw.Draw(canvas)
        left, top, cover_w, cover_h = layout["cover"]
        if card.get("answer"):
            self._storyteller_frame(canvas, left, top, cover_w, cover_h)
        self._card(canvas, left, top, cover_w, cover_h, card=card, thick=bool(card.get("answer")))
        self.hitboxes.append(((left, top, left + cover_w, top + cover_h), card))

        bx, by, box_w, box_h = layout["box"]
        pad, line_h, font, chip_gap = layout["pad"], layout["line_h"], layout["body_font"], layout["chip_gap"]
        ink = self._panel(draw, (bx, by, bx + box_w, by + box_h))
        # The header: whoever played the card, on their colours.
        band_h, owner = layout["band_h"], layout["owner"]
        fill, owner_ink = self.colors(owner)
        draw.rectangle((bx, by, bx + box_w, by + band_h), fill=fill)
        suffix, room = "’s CARD", box_w - 2 * pad
        for px in range(layout["title_px"], max(10, round(layout["title_px"] * .6)) - 1, -1):
            title_font = _font(px)
            if _width(title_font, owner + suffix) <= room:
                title = owner + suffix
                break
        else:       # only a very long name gets cut, and never the "’s CARD"
            title = _fit(owner, px, px, room - _width(title_font, suffix))[1] + suffix
        draw.text((bx + pad, by + band_h / 2), title, font=title_font, fill=owner_ink, anchor="lm")
        cy = by + band_h + pad
        shown -= 1
        for index, row in enumerate(layout["rows"] + layout["awards"]):
            if index == len(layout["rows"]):
                cy += layout["award_gap"]
            if index < shown:
                self._draw_segments(draw, bx + pad, cy + line_h / 2, row, font, ink, chip_gap, bx + box_w - pad)
            cy += line_h

    def _draw_segments(self, draw, x, mid, row, font, ink, gap, right):
        for segment in row:
            if segment[0] == "text":
                draw.text((x, mid), _fit(segment[1], font.size, font.size, right - x)[1], font=font, fill=ink, anchor="lm")
            else:
                size = self._segment_width(segment, font)
                self._name_chip(draw, x, mid, segment[1], font, label=segment[2],
                                width=right - x if size > right - x else None)     # never past the panel
            x += self._segment_width(segment, font) + gap

    def _draw_clue(self, canvas, view, area, appear):
        """The storyteller's clue, large in the middle while everyone picks an anime."""
        x0, y0, x1, y1 = area
        clue = f"“{view['clue']}”"
        px = self.fs(96)
        while True:
            pad, line_h = round(px * .55), round(px * 1.22)
            lines = osd_text._ass_wrap_text(clue, px, (x1 - x0) - 2 * pad)
            box_h = len(lines) * line_h + 2 * pad
            if box_h <= (y1 - y0) * .85 or px <= 18:
                break
            px -= 4
        font = _font(px)
        box_w = min(x1 - x0, round(max(_width(font, line) for line in lines)) + 2 * pad)
        ease = 1 - (1 - appear) ** 3
        layer = canvas if appear >= 1 else Image.new("RGBA", canvas.size)
        draw = ImageDraw.Draw(layer)
        bx = x0 + (x1 - x0 - box_w) // 2
        by = y0 + (y1 - y0 - box_h) // 2 + round((1 - ease) * (y1 - y0) * .05)
        ink = self._panel(draw, (bx, by, bx + box_w, by + box_h))
        for index, line in enumerate(lines):
            draw.text(((x0 + x1) / 2, by + pad + index * line_h + line_h / 2), line, font=font, fill=ink, anchor="mm")
        if layer is not canvas:
            layer.putalpha(layer.getchannel("A").point(lambda alpha: round(alpha * ease)))
            canvas.alpha_composite(layer)

    # ── frame ─────────────────────────────────────────────────────────────
    def header_text(self, view):
        return header_text(view)

    def info_text(self, view):
        return info_text(view, self.join_url)

    def _scene(self, view):
        return view["turn"], view["phase"], view.get("reveal_stage"), view.get("playing")

    def _cover_cards(self, view):
        return view["board"] + ((view.get("rules_samples") or {}).get("cards") or [])

    # ── the lobby ─────────────────────────────────────────────────────────
    def lobby_rules(self, view):
        """How to play in four pictures: the storyteller's secret pick and clue, the others' cards played face down,
        the vote, and whose was whose."""
        samples = (view.get("rules_samples") or {}).get("cards") or []
        if len(samples) < SAMPLES:
            return None
        clue = view["rules_samples"]["clue"]
        return party_lobby.Rules(
            goal="Find the storyteller's **secret pick**, and **fool the others** with yours.",
            steps=(("The **storyteller** secretly picks an anime from their **hand**, and gives a **clue**.",
                    lambda canvas, box: self._rules_clue(canvas, box, samples[:4], SAMPLE_PICK, clue)),
                   ("Everyone else secretly plays an anime from their hand that **fits the clue**.",
                    self._rules_backs),
                   ("All of them show. **Vote** for the one you think is the **storyteller's**.",
                    lambda canvas, box: self._rules_vote(canvas, box, samples)),
                   ("Score for finding **the storyteller's anime**, and for **votes on yours**.",
                    lambda canvas, box: self._rules_owners(canvas, box, samples))),
            scoring=(("pts", 3, "**Finding the storyteller's anime**"),
                     ("pts", 3, "**The storyteller**, if only some find it"),
                     ("pts", 2, "**Everyone else**, if all or none find it"),
                     ("pts", 1, "**Each vote** your anime gets")),
            ending=party_lobby.game_end(view))

    def _rules_clue(self, canvas, box, hand, chosen, clue):
        """The storyteller's hand fanned out with their pick raised in gold, and the clue under it."""
        x0, y0, x1, y1 = box
        k = party_lobby.scale(self)
        chip_h, clue_h, lift = round(34 * k), round(46 * k), round(14 * k)
        w = min(round((y1 - y0 - chip_h - clue_h - 26 * k - lift) * IMAGE_ASPECT),
                round((x1 - x0) / (1 + .7 * (len(hand) - 1))))
        h = round(w / IMAGE_ASPECT)
        step = round(w * .7)
        left = round((x0 + x1 - (w + step * (len(hand) - 1))) / 2)
        draw = ImageDraw.Draw(canvas)
        teller = party_lobby.SAMPLE_NAMES[0]
        party_lobby.centred_chip(self, draw, (x0 + x1) / 2, y0 + chip_h / 2 - 4 * k, teller, round(19 * k),
                                 label=f"{teller.upper()}'S HAND")
        top = y0 + chip_h + lift
        for index, card in enumerate(hand):
            if index != chosen:
                self._card(canvas, left + index * step, top, w, h, card=card)
        x = left + chosen * step
        self._card(canvas, x, top - lift, w, h, card=hand[chosen], thick=True)
        self._storyteller_frame(canvas, x, top - lift, w, h)
        draw = ImageDraw.Draw(canvas)
        cy0 = top + h + round(14 * k)
        ink = self._panel(draw, (x0 + round(8 * k), cy0, x1 - round(8 * k), cy0 + clue_h), inverse=True)
        font, text = _fit(f"\u201c{clue}\u201d", round(28 * k), round(18 * k), x1 - x0 - round(36 * k))
        draw.text(((x0 + x1) / 2, cy0 + clue_h / 2), text, font=font, fill=ink, anchor="mm")

    def _rules_backs(self, canvas, box):
        """Three cards played face down, each under its player's name."""
        x0, y0, x1, y1 = box
        k = party_lobby.scale(self)
        names = party_lobby.SAMPLE_NAMES[1:4]
        chip_h = round(40 * k)
        w = min(round((y1 - y0 - chip_h - 30 * k) * IMAGE_ASPECT), round((x1 - x0 - 40 * k) / 3))
        h = round(w / IMAGE_ASPECT)
        gap = round(w * .2)
        left = round((x0 + x1 - (3 * w + 2 * gap)) / 2)
        top = round(y0 + (y1 - y0 - h - chip_h) / 2) + chip_h
        draw = ImageDraw.Draw(canvas)
        for index, (name, degrees) in enumerate(zip(names, (-6, 2, 7))):
            back = self._card_back(w, h, False, degrees)
            cx = left + index * (w + gap) + w / 2
            canvas.alpha_composite(back, (round(cx - back.width / 2), round(top + h / 2 - back.height / 2)))
            size = round(23 * k)
            while size > 12 and _width(_font(size), name) + 2 * round(size * .45) > w + gap - 6 * k:
                size -= 1
            party_lobby.centred_chip(self, draw, cx, top - chip_h / 2 - 6 * k, name, size)

    def _rules_cards(self, box, above, below):
        """Three board cards in a row in box, with room above and below them: [(x, y, w, h)]."""
        x0, y0, x1, y1 = box
        k = party_lobby.scale(self)
        gap = round(14 * k)
        w = min(round((x1 - x0 - 2 * gap) / 3), round((y1 - y0 - above - below - 8 * k) * IMAGE_ASPECT))
        h = round(w / IMAGE_ASPECT)
        left = round((x0 + x1 - (3 * w + 2 * gap)) / 2)
        top = round(y0 + above + (y1 - y0 - above - h - below - 8 * k) / 2)
        return [(left + index * (w + gap), top, w, h) for index in range(3)]

    def _rules_board(self, samples):
        """The sample board: (card, owner, the storyteller's or not, voters), the storyteller's in the middle."""
        names = party_lobby.SAMPLE_NAMES
        return ((samples[4], names[2], False, [names[4]]), (samples[1], names[0], True, [names[1], names[3]]),
                (samples[5], names[1], False, [names[5]]))

    def _rules_vote(self, canvas, box, samples):
        """The three cards, numbered, with your vote on the middle one."""
        k = party_lobby.scale(self)
        places = self._rules_cards(box, 0, round(40 * k))
        for index, ((card, _owner, _answer, _voters), (x, top, w, h)) in enumerate(zip(self._rules_board(samples),
                                                                                        places)):
            self._card(canvas, x, top, w, h, card=card, number=index + 1)
        x, top, w, h = places[1]
        draw = ImageDraw.Draw(canvas)
        label = "YOUR VOTE"
        font = _font(round(19 * k))
        half = round((_width(font, label) + 16 * k) / 2)
        ink = self._panel(draw, (round(x + w / 2 - half), top + h + round(10 * k), round(x + w / 2 + half),
                                 top + h + round(38 * k)), inverse=True)
        draw.text((x + w / 2, top + h + round(24 * k)), label, font=font, fill=ink, anchor="mm")

    def _rules_owners(self, canvas, box, samples):
        """Each card's owner on its plate, its points over it, and who voted for it under it."""
        k = party_lobby.scale(self)
        chip_row = round(28 * k)
        places = self._rules_cards(box, round(28 * k), 2 * chip_row + round(6 * k))
        board = self._rules_board(samples)
        points = {board[0][1]: 1, board[1][1]: 3, board[2][1]: 1}
        px = round(19 * k)
        for (card, owner, answer, voters), (x, top, w, h) in zip(board, places):
            if answer:
                self._storyteller_frame(canvas, x, top, w, h)
            self._card(canvas, x, top, w, h, card=card, plate=owner, plate_colors=self.colors(owner), thick=answer)
            draw = ImageDraw.Draw(canvas)
            chip_w = round(_width(_font(px), f"+{points[owner]}")) + round(px * .7)
            party_lobby.pts_chip(self, draw, x + w / 2 - chip_w / 2, top - round(22 * k), points[owner], px)
            for index, voter in enumerate(voters):
                mid = top + h + round(12 * k) + chip_row * (index + .5)
                font = _font(round(18 * k))
                name_w = round(_width(font, voter)) + 2 * round(font.size * .45)
                extra = chip_w + round(4 * k) if answer else 0
                left = x + w / 2 - (name_w + extra) / 2
                self._name_chip(draw, round(left), mid, voter, font)
                if answer:
                    party_lobby.pts_chip(self, draw, left + name_w + 4 * k, mid, 3, px)

    def _reserved_bottom(self, view, h):
        # Voting and the reveal share one layout so a revealed card rises from its grid slot.
        return round(h * .17) if view["phase"] in ("decoy", "vote", "reveal") else 0

    def _timing(self, view, since):
        phase, stage = view["phase"], view.get("reveal_stage")
        moving = phase == "reveal" and stage in ("card", "board")    # rising into, or settling out of, the spotlight
        rise = min(1.0, since / REVEAL_RISE) if moving else 1.0
        appear = min(1.0, since / CLUE_APPEAR) if phase == "decoy" else 1.0
        recap = since if phase == "recap" else RECAP_DONE
        # Lines of the revealed result on screen: the title once the card lands, then one more per step.
        shown = 1 + int(max(0.0, since - REVEAL_RISE) / RESULT_STEP) if stage == "card" else 1
        return rise, appear, recap, shown

    def _animation(self, view, since):
        rise, appear, recap, shown = self._timing(view, since)
        # Frame steps while animating; -1 once done, so the finished frame always gets its own repaint.
        flying = view.get("reveal_stage") == "tokens" and since < self.tokens_end
        return (int(rise * 10) if rise < 1 else -1, int(appear * 10) if appear < 1 else -1,
                int(recap * 15) if recap < RECAP_DONE else -1, min(shown, 12),
                int(since * 20) if flying else -1, _looking_at(view, since))

    def _draw(self, canvas, view, area, since):
        rise, appear, recap, shown = self._timing(view, since)
        phase, stage, spotlight, cards = view["phase"], view.get("reveal_stage"), view["spotlight"], view["board"]
        spot_card = next((card for card in cards if spotlight and card["id"] == spotlight["id"]), None)
        if phase == "lobby":
            self._draw_lobby(canvas, view, area)
        elif phase in ("waiting", "clue"):
            self._draw_seats(canvas, view, area, since)
        elif phase == "decoy":
            self._draw_clue(canvas, view, area, appear)
            self._draw_ballots(canvas, [{"name": seat["name"], "voted": seat["submitted"]}
                                        for seat in view["seats"] if not seat["storyteller"]])
        elif phase == "vote":
            self._draw_board(canvas, cards, area)
            self._draw_ballots(canvas, view.get("ballots") or [])
        elif phase == "reveal" and stage == "card" and spot_card is not None:
            self.frame_sound = ("storyteller_card" if spot_card.get("answer") else "card_up", spot_card["id"])
            self._draw_reveal(canvas, spot_card, spotlight, area, cards, rise, shown)
        elif phase == "reveal" and not (stage == "tokens" and self._draw_token_flight(
                canvas, cards, area, since, view.get("ballots") or [])):
            self._draw_board(canvas, cards, area, view.get("playing") if stage == "board" else None, rise)
        elif phase in ("recap", "finished"):
            self._draw_table(canvas, view, area, recap)
