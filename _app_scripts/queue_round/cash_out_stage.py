"""Cash Out board on the mpv window: the category at the top, then three columns: everyone's coins, the anime up
now, and the path of anime turned up so far, as large as it allows (the tiles shrink as the path grows). The strikes,
the coins lying on the path and how far through the deck sit in a bar above the last two.

Each anime turns face up in the middle with its coins beside it, a pile in stacks of five, while everyone chooses to
stay or cash out, and the players still in wait as tokens underneath, filling in once they've chosen (never what).
Then the verdict: who cashed out first, then a green frame and the pile dealt out a coin at a time, round the players
who stayed, until there aren't enough left for another round; or a red one and a strike, the strike that reaches the
limit stamping BUST across it. Before that, anyone cashing out sweeps up their share of the coins lying on the
path: the coins fly off the oldest anime first, round the players leaving, and what won't split evenly stays where it
lies. The strip leaves its room to the info popup for the verdict. As the next anime turns up, the last one slides
onto the path, carrying the coins left over from the deal as a little pile of its own.

Coins are gold coins, never points: a pouch holds what a player could still lose, a chest what they've banked. At
the round's end the places turn into points.
"""

import math

from PIL import Image, ImageDraw

from _app_scripts.queue_round.party_stage import (
    CARD_ASPECT, RECAP_DONE, WHITE, PartyStage, _fit, _font, _grid, _mid_ink, _panel_colors, _smooth, _width,
)
from _app_scripts.queue_round.party_sounds import CASH_STEPS, COINS_STEPS


HEADER = "Cash Out"
INFO = "Cash Out Info"
TURN = "Cash Out Turn"
SETTLE = 0.45           # the last anime shrinking from the spotlight onto the path
FLIP = 0.4              # ...then the new one turning face up in the spotlight
PLAYERS_SHARE = 0.25    # of the board's width: everyone's coins...
SPOT_SHARE = 0.31       # ...and the anime up now; the path has the rest
VERDICT_EFFECT = 1.1    # impact of the strike/bust stamp
STACK = 5               # coins to a stack in a pile
DEAL_START = 0.25       # after the verdict lands, the deal begins...
DEAL_GAP = 0.09         # ...a coin this often (quicker for big deals, so it never runs past DEAL_SPAN)...
DEAL_SPAN = 1.5
DEAL_FLIGHT = 0.45      # ...each flying this long to its player's row
DEAL_HOLD = 0.6         # the +N over each row stays this long after the deal
PICK_START = 0.15       # into the cash-out reveal, the coins start coming off the path...
PICK_SPAN = 0.75        # ...a coin every DEAL_GAP, quicker for a big pickup so they've all left within this
STRIP_SHARE = 0.15      # of the screen's height kept under the board: the tokens, then the info popup
FIT_GREEN = (60, 200, 90, 255)
MISS_RED = (230, 60, 60, 255)
GOLD = (246, 196, 52, 255)
GOLD_EDGE = (92, 58, 0, 255)
GOLD_RING = (196, 140, 20, 255)
BLACK = (0, 0, 0, 255)
WOOD = (128, 74, 34, 255)
WOOD_LID = (156, 94, 44, 255)
SACK = (196, 150, 92, 255)
SACK_TIE = (120, 84, 40, 255)


def coins_text(coins):
    return f"{coins} COIN" if coins == 1 else f"{coins} COINS"


def points_text(points):
    return f"{points} PT" if points == 1 else f"{points} PTS"


def ordinal(number):
    return {1: "1ST", 2: "2ND", 3: "3RD"}.get(number, f"{number}TH")


def rules_lines(view):
    limit = view["strike_limit"]
    return (
        "Each round has a **category**, and a deck of anime: **most fit it, some don't**.",
        "The anime turn up one at a time, each with its theme and the **coins** it pays if it fits.",
        "Before each verdict, choose in secret: **STAY** or **CASH OUT**.",
        "New players can join until the first decision closes.",
        "Cashing out **banks your coins**, plus your share of the coins lying on the path.",
        "If it fits, everyone who stayed **shares its coins**. If not, it's a **strike**: "
        f"the {ordinal(limit).lower() if limit > 1 else 'first'} strike **busts** everyone still in.",
    )


def scoring_lines(scoring):
    return (
        f"**Most coins banked in a round:** +{points_text(scoring['first'])}.",
        f"**Second:** +{points_text(scoring['second'])}. **Third:** +{points_text(scoring['third'])}.",
        f"**From 7 players:** every other place in the top half +{points_text(scoring['third'])} too.",
        "Coins start from nothing **every round**.",
    )


def header_text(view):
    phase = view["phase"]
    if view.get("category") and phase in ("intro", "decide", "verdict"):
        return view["category"]["title"]
    if phase == "end":
        return "ROUND RESULTS"
    if phase == "recap":
        return "ROUND SCORES"
    return "FINAL STANDINGS" if phase == "finished" else "CASH OUT"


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
    if phase == "intro":
        return f"ROUND {view['round']} · {view['deck']} ANIME, {view['misfits']} DON'T FIT"
    if phase == "decide":
        return f"STAY OR CASH OUT ON THE PLAYER PAGE · {view['decided']}/{view['deciding']} CHOSEN"
    return None     # the info popup has this space for the verdict; the board says the rest


def coin_gap(span, count):
    """How often a coin leaves in a deal or a pickup of count coins: every DEAL_GAP, quicker for a big one, so it's
    over within span."""
    return min(DEAL_GAP, span / count)


def coin_landings(kind, count):
    """When each coin of a deal or a pickup lands on its player's row, in seconds from the moment its sound starts:
    the verdict for the deal, the cash-out reveal for the pickup. The sounds are made to land with them."""
    start, span = (DEAL_START, DEAL_SPAN) if kind == "deal" else (PICK_START, PICK_SPAN)
    return [start + index * coin_gap(span, count) + DEAL_FLIGHT for index in range(count)]


class Stage(PartyStage):
    HEADER, INFO, TURN = HEADER, INFO, TURN
    CLOCKED_PHASES = ("intro", "decide", "verdict", "end", "recap")
    SOUNDS = ("card_up", "tick_3", "tick_2", "tick_1", *(f"coins_{count}" for count in range(1, COINS_STEPS + 1)),
              "cash", *(f"cash_{count}" for count in range(1, CASH_STEPS + 1)), "right", "ban", "bust")
    _pile_r = 6             # the coin size of the pile drawn last (the deal's coins fly at its size)
    _tag_boxes = {}         # each player's IN/OUT/BUST tag this frame, for the deal's +N
    _tile_slots = {}        # where each coin sits in each path tile's pile this frame, by path index

    def header_text(self, view):
        return header_text(view)

    def info_text(self, view):
        return info_text(view, self.join_url)

    def _scene(self, view):
        current = view.get("current")
        return view["turn"], view["phase"], current["number"] if current else None

    def _cover_cards(self, view):
        cards = list(view.get("path") or [])
        if view.get("current"):
            cards.append(view["current"])
        return cards

    @staticmethod
    def _settling(view):
        """Whether the last anime is still moving from the spotlight onto the path as this phase opens."""
        return bool(view.get("path")) and (view["phase"] == "end" or view["phase"] == "decide")

    def _up(self, view, since):
        """Whether the anime up now has finished settling into the spotlight (the countdown ticks wait for it)."""
        return since >= (SETTLE if self._settling(view) else 0.0) + FLIP

    def _animation(self, view, since):
        phase = view["phase"]
        moving = False
        if phase == "decide":
            moving = not self._up(view, since)
        elif phase == "end":
            moving = since < SETTLE + FLIP
        tick = math.ceil(view["remaining"]) if phase == "decide" and view["remaining"] is not None \
            and view["remaining"] <= 3 and self._up(view, since) else None
        verdict = (view.get("current") or {}).get("verdict")
        stage = None
        if phase == "verdict" and verdict is not None:
            age = self._verdict_age(view, since)
            deal = self._deal(view, since)
            stage = int(min(age, max(VERDICT_EFFECT, deal["end"] + DEAL_HOLD if deal else 0)) * 20)
        pickup = self._pickup(view, since) if phase == "verdict" else None
        if pickup:      # the coins coming off the path, and the +N over the rows of those who left after
            stage = (stage, int(min(since, pickup["end"] + DEAL_HOLD) * 20))
        recap = since if phase == "recap" else RECAP_DONE
        return (int(since * 20) if moving else -1, tick, stage, view.get("decided"),
                int(recap * 15) if recap < RECAP_DONE else -1)

    @staticmethod
    def _verdict_age(view, since):
        return max(0, since - (view.get("current") or {}).get("reveal_after", 0))

    def _reserved_bottom(self, view, h):
        return round(h * STRIP_SHARE) if view["phase"] in ("decide", "verdict") else 0

    def _draw(self, canvas, view, area, since):
        phase = view["phase"]
        if phase == "lobby":
            self.RULES, self.SCORING = rules_lines(view), scoring_lines(view["scoring"])
            self._draw_lobby(canvas, view, area)
        elif phase in ("recap", "finished"):
            self._draw_table(canvas, view, area, since if phase == "recap" else RECAP_DONE)
        elif phase in ("intro", "decide", "verdict", "end") and view.get("players"):
            self.frame_sound = self._sound(view, since)
            self._draw_round(canvas, view, area, since)

    def _sound(self, view, since):
        """The anime turning up; the last three seconds to choose; then who cashed out (the till, and a clink for each
        coin they pick up off the path as it lands), and the verdict: a fit's two bells and a clink for each coin
        dealt, the dark stab of a strike, or the cave-in of a bust. The clinks climb as the shares fill up."""
        phase = view["phase"]
        if phase == "decide":
            remaining = view["remaining"]
            if remaining is not None and remaining <= 3 and self._up(view, since):
                return f"tick_{max(1, math.ceil(remaining))}", math.ceil(remaining)
            arrive = SETTLE if self._settling(view) else 0.0
            return ("card_up", 0) if since >= arrive else None
        if phase != "verdict":
            return None
        current = view["current"]
        verdict = current.get("verdict")
        if verdict is None:
            cash_out = current["cash_out"]
            picked = (cash_out.get("taken") or 0) * len(cash_out["leavers"])
            if not cash_out["leavers"]:
                return None
            return (f"cash_{min(picked, CASH_STEPS)}" if picked else "cash"), 0
        if verdict["bust"]:
            return "bust", 1
        if not verdict["fits"]:
            return "ban", 1
        dealt = verdict["each"] * len(verdict["stayers"])
        return (f"coins_{min(dealt, COINS_STEPS)}", 1) if dealt else ("right", 1)

    # ── icons ─────────────────────────────────────────────────────────────
    @staticmethod
    def _coin(draw, cx, cy, r):
        """A gold coin, dark-edged so it reads on any backdrop."""
        r = max(3, r)
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=GOLD, outline=GOLD_EDGE, width=max(1, round(r / 5)))
        inner = r * .62
        draw.ellipse((cx - inner, cy - inner, cx + inner, cy + inner), outline=GOLD_RING, width=max(1, round(r / 7)))

    @staticmethod
    def _pile_slots(count, cx, bottom, r):
        """Where each of `count` coins sits in a pile standing on `bottom`, centred on cx: stacks of five side by
        side, each coin a little above the one under it. The last slot is the top of the last stack."""
        stacks = max(1, math.ceil(count / STACK))
        step = r * 2.15
        left = cx - (stacks - 1) * step / 2
        return [(left + (index // STACK) * step, bottom - r - (index % STACK) * r * .42) for index in range(count)]

    @staticmethod
    def _pile_size(count, r):
        """(width, height) of a pile of `count` coins of radius r."""
        stacks = max(1, math.ceil(count / STACK))
        return (stacks - 1) * r * 2.15 + 2 * r, 2 * r + (min(count, STACK) - 1) * r * .42

    def _pile(self, draw, slots, shown):
        for cx, cy in slots[:shown]:
            self._coin(draw, cx, cy, self._pile_r)

    def _pickup(self, view, since):
        """Coins coming off the path to the players cashing out, at this moment: one at a time, the oldest anime's
        first, round the players leaving until each has their share; None when nothing's picked up."""
        current = view.get("current") or {}
        cash_out = current.get("cash_out") or {}
        leavers, picked = cash_out.get("leavers") or [], cash_out.get("picked") or []
        if not leavers or not cash_out.get("taken") or not picked:
            return None
        coins = [(index, taken) for index, count in picked for taken in range(count)]
        gap = coin_gap(PICK_SPAN, len(coins))
        flights, landed = [], {name: 0 for name in leavers}
        still = {index: count for index, count in picked}       # coins still lying on each anime
        for order, (index, taken) in enumerate(coins):
            progress = (since - PICK_START - order * gap) / DEAL_FLIGHT
            name = leavers[order % len(leavers)]
            if progress >= 0:
                still[index] -= 1
            if progress >= 1:
                landed[name] += 1
            elif progress >= 0:
                flights.append((index, taken, name, progress))
        end = PICK_START + (len(coins) - 1) * gap + DEAL_FLIGHT
        # Live while coins are still moving (a short verdict can land before they're all home), and until the verdict.
        return {"flights": flights, "landed": landed, "still": still, "picked": dict(picked), "each": cash_out["taken"],
                "age": since, "live": current.get("verdict") is None or since < end, "end": end}

    def _deal(self, view, since):
        """The deal of a fitting anime's coins, at this moment: one coin at a time round the players who stayed,
        until each has their share; None when there's nothing to deal (a misfit, or too few to share)."""
        current = view.get("current") or {}
        verdict = current.get("verdict")
        if not verdict or not verdict["fits"] or not verdict["each"] or not verdict["stayers"]:
            return None
        age = self._verdict_age(view, since)
        stayers = verdict["stayers"]
        dealt = verdict["each"] * len(stayers)
        gap = coin_gap(DEAL_SPAN, dealt)
        flights, landed, launched = [], {name: 0 for name in stayers}, 0
        for index in range(dealt):
            progress = (age - DEAL_START - index * gap) / DEAL_FLIGHT
            name = stayers[index % len(stayers)]
            if progress >= 0:
                launched += 1
            if progress >= 1:
                landed[name] += 1
            elif progress >= 0:
                flights.append((verdict["coins"] - 1 - index, name, progress))
        return {"pile": verdict["coins"] - launched, "flights": flights, "landed": landed, "age": age,
                "each": verdict["each"], "end": DEAL_START + (dealt - 1) * gap + DEAL_FLIGHT}

    @staticmethod
    def _chest(draw, x, y, size):
        """A treasure chest: banked coins, safe."""
        w, h = size, size * .8
        top = y + (size - h) / 2
        edge = max(1, round(size / 14))
        lid = top + h * .38
        draw.rounded_rectangle((x, top, x + w, lid), radius=max(1, round(h * .22)), fill=WOOD_LID, outline=BLACK,
                               width=edge)
        draw.rectangle((x, lid, x + w, top + h), fill=WOOD, outline=BLACK, width=edge)
        band = w * .16
        draw.rectangle((x + w / 2 - band / 2, top, x + w / 2 + band / 2, top + h), fill=GOLD, outline=BLACK,
                       width=max(1, edge // 2))
        lock = w * .14
        draw.rectangle((x + w / 2 - lock, lid - lock * .6, x + w / 2 + lock, lid + lock * .9), fill=GOLD,
                       outline=BLACK, width=max(1, edge // 2))

    @staticmethod
    def _pouch(draw, x, y, size):
        """A coin pouch: coins held, that a bust would take."""
        edge = max(1, round(size / 14))
        body = (x + size * .08, y + size * .32, x + size * .92, y + size)
        draw.ellipse(body, fill=SACK, outline=BLACK, width=edge)
        neck = [(x + size * .36, y + size * .36), (x + size * .22, y + size * .06), (x + size * .78, y + size * .06),
                (x + size * .64, y + size * .36)]
        draw.polygon(neck, fill=SACK, outline=BLACK)
        draw.rectangle((x + size * .3, y + size * .28, x + size * .7, y + size * .38), fill=SACK_TIE, outline=BLACK,
                       width=max(1, edge // 2))
        r = size * .14
        draw.ellipse((x + size / 2 - r, y + size * .66 - r, x + size / 2 + r, y + size * .66 + r), fill=GOLD,
                     outline=GOLD_EDGE, width=max(1, edge // 2))

    @staticmethod
    def _strike_mark(draw, cx, cy, r, struck, empty_ink):
        """A strike: a red disc with a white X; one still to come is an empty ring."""
        if not struck:
            draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=empty_ink, width=max(2, round(r / 6)))
            return
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=MISS_RED, outline=BLACK, width=max(1, round(r / 7)))
        arm = r * .45
        width = max(2, round(r / 4))
        draw.line((cx - arm, cy - arm, cx + arm, cy + arm), fill=WHITE, width=width)
        draw.line((cx - arm, cy + arm, cx + arm, cy - arm), fill=WHITE, width=width)

    def _amount(self, draw, x, mid, coins, font, ink, icon="coin"):
        """An icon and a number, left to right from x; returns the width."""
        size = round(font.size * 1.05)
        top = round(mid - size / 2)
        if icon == "chest":
            self._chest(draw, x, top, size)
        elif icon == "pouch":
            self._pouch(draw, x, top, size)
        else:
            self._coin(draw, x + size / 2, mid, size / 2)
        text = str(coins)
        draw.text((x + size + round(font.size * .3), mid), text, font=font, fill=ink, anchor="lm")
        return size + round(font.size * .3) + round(_width(font, text))

    # ── layout ────────────────────────────────────────────────────────────
    def _regions(self, area, count=0):
        x0, y0, x1, y1 = area
        width = x1 - x0
        gap = round(width * .025)
        split = x0 + round(width * PLAYERS_SHARE)
        spot_x = split + gap
        spot_end = x1 if count == 0 else spot_x + round(width * max(SPOT_SHARE, .63 - count * .055))
        path_x = min(x1, spot_end + gap)
        bar_h = max(24, round((y1 - y0) * .085))
        below = y0 + bar_h + gap // 2
        return {"players": (x0, y0, split, y1), "bar": (spot_x, y0, x1, y0 + bar_h),
                "spot": (spot_x, below, spot_end, y1), "path": (path_x, below, x1, y1),
                "wide": (spot_x, below, x1, y1)}

    @staticmethod
    def _path_layout(count, region):
        gap = max(4, round((region[3] - region[1]) * .02))
        if not count:
            return 0, 0, []
        return _grid(count, region, CARD_ASPECT, gap, max_height=(region[3] - region[1]) * .44)

    @staticmethod
    def _spotlight_layout(region):
        """The anime up now: its cover at the top left of the column, its coins beside it."""
        x0, y0, x1, y1 = region
        pad = max(6, round((x1 - x0) * .045))
        width, height = x1 - x0, y1 - y0
        wide = width >= height * 1.05
        card_h = round(min(height * (.78 if wide else .44), (width - 2 * pad) * (.49 if wide else .58) / .7))
        card_w = round(card_h * .7)
        return region, (x0 + pad, y0 + pad + round(card_h * .09), card_w, card_h), pad

    # ── the round ─────────────────────────────────────────────────────────
    def _draw_round(self, canvas, view, area, since):
        phase = view["phase"]
        path = view.get("path") or []
        regions = self._regions(area, len(path))
        settling = self._settling(view) and since < SETTLE
        deal = self._deal(view, since) if phase == "verdict" else None
        pickup = self._pickup(view, since) if phase == "verdict" else None
        held = {}
        for moving in (deal, pickup):
            for name, landed in (moving["landed"].items() if moving else ()):
                held[name] = held.get(name, 0) + moving["each"] - landed
        player_coins = (self._draw_players(canvas, view, regions["players"], held) if phase != "end" or settling
                        else {})
        lifting = pickup if pickup and pickup["live"] else None     # coins still on their way off the path
        self._draw_bar(canvas, view, regions["bar"], sum(lifting["still"].values()) if lifting else 0)
        box, cover, pad = self._spotlight_layout(regions["spot"])
        arrive = SETTLE if self._settling(view) else 0.0
        move = _smooth(since / SETTLE) if settling else 1.0
        if phase == "intro":
            self._draw_intro(canvas, view, regions["wide"])
            return
        # The spotlight gives its room back to the path as more covers turn up.
        if phase != "end":
            self._panel(ImageDraw.Draw(canvas), box)
        # The path, reflowing to make room for the anime sliding onto it.
        w, h, cells = self._path_layout(len(path), regions["path"])
        if settling:
            old_regions = self._regions(area, len(path) - 1)
            old_w, old_h, old_cells = self._path_layout(len(path) - 1, old_regions["path"])
            _, old_cover, _ = self._spotlight_layout(old_regions["spot"])
        flying = None
        self._tile_slots = {}
        for index, tile in enumerate(path):
            x, y = cells[index]
            tw, th = w, h
            if settling:
                if index < len(path) - 1:
                    ox, oy = old_cells[index]
                    x, y = round(ox + (x - ox) * move), round(oy + (y - oy) * move)
                    tw, th = round(old_w + (w - old_w) * move), round(old_h + (h - old_h) * move)
                else:
                    sx, sy, sw, sh = old_cover
                    flying = (tile, round(sx + (x - sx) * move), round(sy + (y - sy) * move),
                              round(sw + (w - sw) * move), round(sh + (h - sh) * move))
                    continue
            if lifting and index in lifting["picked"]:
                self._tile_slots[index] = self._tile(canvas, tile, x, y, tw, th, fast=settling,
                                                     full=tile["left"] + lifting["picked"][index],
                                                     shown=tile["left"] + lifting["still"][index])
            else:
                self._tile(canvas, tile, x, y, tw, th, fast=settling)
        if phase in ("decide", "verdict") and view.get("current"):
            if since >= arrive or phase == "verdict":
                flip = _smooth((since - arrive) / FLIP) if phase == "decide" else 1.0
                slots = self._spotlight(canvas, view, box, cover, pad, since, flip,
                                        pile=deal["pile"] if deal else None)
                self._deal_flights(canvas, deal, slots, player_coins)
                self._pickup_flights(canvas, pickup, player_coins)
            if phase == "decide":
                self._draw_ballots(canvas, [{"name": player["name"], "voted": player["chosen"]}
                                            for player in view["players"] if player["status"] == "in"])
        elif phase == "end" and since >= SETTLE:
            results = (area[0], box[1], box[2], box[3])
            self._draw_end(canvas, view, results, _smooth((since - SETTLE) / FLIP))
        if flying:
            self._tile(canvas, *flying, fast=True)      # over everything, on its way

    def _tile(self, canvas, tile, x, y, w, h, fast=False, full=None, shown=None):
        """An anime on the path: green-framed with the coins it paid in the corner if it fit, and any left lying on it
        at the bottom; red with its strike and no coins if not, since a misfit pays nothing. While players cash out,
        `full` is how many coins lay on it and `shown` how many haven't left yet. Returns where its coins sit."""
        draw = ImageDraw.Draw(canvas)
        self._card(canvas, x, y, w, h, card=tile, caption=tile["title"] if w >= 70 else None, wrap=1, fast=fast)
        edge = max(3, self.border * 2)
        draw.rectangle((x, y, x + w - 1, y + h - 1), outline=FIT_GREEN if tile["fits"] else MISS_RED, width=edge)
        self.hitboxes.append(((x, y, x + w, y + h), tile))
        px = max(9, round(w * .15))
        font = _font(px)
        inset = edge + max(2, self.border)
        if tile["fits"]:
            # The coins it paid, top left, on black.
            text = str(tile["coins"])
            badge_w = round(px * 1.25 + _width(font, text) + px * .55)
            badge_h = round(px * 1.45)
            draw.rectangle((x + inset, y + inset, x + inset + badge_w, y + inset + badge_h), fill=(0, 0, 0, 225))
            self._coin(draw, x + inset + px * .7, y + inset + badge_h / 2, px * .5)
            draw.text((x + inset + px * 1.3, y + inset + badge_h / 2), text, font=font, fill=WHITE, anchor="lm")
        if not tile["fits"]:
            r = max(6, round(w * .17))
            self._strike_mark(draw, x + w / 2, y + (h - (round(w * .2) if w >= 70 else 0)) / 2, r, True, None)
        left = tile["left"] if full is None else full
        shown = left if shown is None else shown
        slots = []
        if tile["fits"] and left:
            # Coins left lying on it, waiting for whoever cashes out next: a little pile, and how many.
            r = max(3, round(w * .07))
            caption = round(w * .2) if w >= 70 else 0
            bottom = y + h - edge - caption - max(2, round(r * .5))
            label = f"+{shown}"
            label_w = round(_width(font, label))
            pile_w, pile_h = self._pile_size(left, r)
            right = x + w - inset - max(2, r // 2)
            pile_cx = right - pile_w / 2
            box_left = right - pile_w - label_w - px * .45
            slots = self._pile_slots(left, pile_cx, bottom, r)
            if shown:       # once the last coin's been picked up, the anime is bare again
                draw.rectangle((box_left - px * .25, bottom - max(pile_h, px * 1.1) - r * .5, x + w - inset,
                                bottom + r * .3), fill=(0, 0, 0, 200))
                self._pile_r = r
                self._pile(draw, slots, shown)
                draw.text((box_left, bottom - pile_h / 2), label, font=font, fill=GOLD, anchor="lm")
        return slots

    def _draw_bar(self, canvas, view, box, lifting=0):
        """Strikes so far on the left; the coins lying on the path and how far through the deck on the right."""
        draw = ImageDraw.Draw(canvas)
        ink = self._panel(draw, box)
        x0, y0, x1, y1 = box
        mid = (y0 + y1) / 2
        px = round((y1 - y0) * .46)
        font, small = _font(px), _font(max(9, round(px * .7)))
        pad = round(px * .5)
        x = x0 + pad
        draw.text((x, mid), "STRIKES", font=small, fill=_mid_ink(), anchor="lm")
        x += round(_width(small, "STRIKES")) + pad
        r = round(px * .58)
        limit, strikes = view["strike_limit"], view["strikes"]
        for index in range(limit):
            self._strike_mark(draw, x + r, mid, r, index < strikes, _mid_ink())
            x += 2 * r + round(r * .5)
        if limit > 1 and strikes == limit - 1 and view["phase"] in ("decide", "verdict"):
            # One more busts everyone: say so, on red of its own.
            tag_w = round(_width(small, "ONE MORE BUSTS")) + small.size
            tx = x + pad // 2
            draw.rectangle((tx, mid - small.size * .8, tx + tag_w, mid + small.size * .8), fill=MISS_RED)
            draw.text((tx + tag_w / 2, mid), "ONE MORE BUSTS", font=small, fill=WHITE, anchor="mm")
        right = x1 - pad
        seen = f"{view['covers_seen']}/{view['deck']}"
        right -= round(_width(font, seen))
        draw.text((right, mid), seen, font=font, fill=ink, anchor="lm")
        right -= pad // 2 + round(_width(small, "ANIME"))
        draw.text((right, mid), "ANIME", font=small, fill=_mid_ink(), anchor="lm")
        right -= pad * 2
        coins = str(view["on_path"] + lifting)
        right -= round(_width(font, coins)) + round(px * 1.35)
        self._coin(draw, right + px * .5, mid, px * .5)
        draw.text((right + round(px * 1.2), mid), coins, font=font, fill=ink, anchor="lm")
        right -= pad // 2 + round(_width(small, "ON THE PATH"))
        draw.text((right, mid), "ON THE PATH", font=small, fill=_mid_ink(), anchor="lm")

    def _draw_players(self, canvas, view, box, held=None):
        """Everyone in the round, marked IN, OUT or BUST, with their coins. A player only ever has coins in one place:
        held while they're in (a bust takes them), banked once they cash out, so one number says it. Players who've
        cashed out or gone bust step back, so who's still in stands out."""
        draw = ImageDraw.Draw(canvas)
        players = view["players"]
        x0, y0, x1, y1 = box
        count = max(1, len(players))
        pad = max(6, round((x1 - x0) * .05))
        head_h = round(self.fs(30))
        row_h = min(self.fs(58), (y1 - y0 - 2 * pad - head_h) / count)
        px = max(10, round(row_h * .48))
        font = _font(px)
        tag = _font(max(9, round(px * .5)))
        panel_h = round(2 * pad + head_h + row_h * count)
        ink = self._panel(draw, (x0, y0, x1, y0 + panel_h))
        icon = round(head_h * .72)
        column = max(round(_width(font, "00")), icon) + round(px * .3)
        coins_x = x1 - pad - column
        tag_w = round(max(_width(tag, word) for word in ("IN", "OUT", "BUST"))) + tag.size // 2
        tag_x = coins_x - round(px * .3) - tag_w
        # The coins column's heading is a coin, the numbers right under it.
        icon_y = y0 + pad + (head_h - icon) // 2 - pad // 3
        self._coin(draw, coins_x + column / 2, icon_y + icon / 2, icon / 2)
        small = _font(max(9, round(head_h * .5)))
        draw.text((x0 + pad, y0 + pad + head_h / 2 - pad / 3), "PLAYERS", font=small, fill=_mid_ink(), anchor="lm")
        y = y0 + pad + head_h
        stepped_back = []
        coin_positions = {}
        self._tag_boxes = {}
        for player in players:
            mid = y + row_h / 2
            status = player["status"]
            self._name_chip(draw, x0 + pad, mid, player["name"], font, width=max(px * 2, tag_x - x0 - pad - px // 3))
            centre = tag_x + tag_w / 2
            if status == "out":
                draw.text((centre, mid), "OUT", font=tag, fill=_mid_ink(), anchor="mm")
            else:
                # Still in, or bust: each on its own tag, so the colour never sits straight on the panel.
                draw.rectangle((tag_x, mid - tag.size * .75, tag_x + tag_w, mid + tag.size * .75),
                               fill=FIT_GREEN if status == "in" else MISS_RED)
                draw.text((centre, mid), "IN" if status == "in" else "BUST", font=tag,
                          fill=BLACK if status == "in" else WHITE, anchor="mm")
            coins = player["pouch"] + player["chest"] - (held or {}).get(player["name"], 0)
            draw.text((coins_x + column / 2, mid), str(coins), font=font,
                      fill=ink if coins or status == "in" else _mid_ink(), anchor="mm")
            coin_positions[player["name"]] = (coins_x + column / 2, mid)
            self._tag_boxes[player["name"]] = (tag_x, mid - tag.size * .75, tag_x + tag_w, mid + tag.size * .75)
            if status != "in":
                stepped_back.append((x0 + pad - 2, round(mid - px * .72), tag_x - round(px * .3),
                                     round(mid + px * .72)))
            y += row_h
        if stepped_back:
            layer = Image.new("RGBA", canvas.size)
            shade = ImageDraw.Draw(layer)
            for rect in stepped_back:
                shade.rectangle(rect, fill=(*_panel_colors()[0][:3], 140))
            canvas.alpha_composite(layer)
        return coin_positions

    def _draw_intro(self, canvas, view, region):
        """The round's category, what fits it, and its deck."""
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = region
        width = x1 - x0
        px = min(self.fs(64), round((y1 - y0) * .1))
        pad = round(px * .7)
        box_w = round(width * .94)
        left = x0 + (width - box_w) // 2
        inner = box_w - 2 * pad
        small, body = _font(max(10, round(px * .45))), _font(max(10, round(px * .52)))
        title_font, title = _fit(view["category"]["title"], px, max(12, px // 2), inner)
        rule_rows = self._wrap(view["category"]["rule"], body, inner)
        limit = view["strike_limit"]
        lines = [f"{view['deck']} ANIME · {view['misfits']} DON'T FIT",
                 f"THE {ordinal(limit) + ' ' if limit > 1 else ''}STRIKE BUSTS EVERYONE STILL IN",
                 "CASH OUT ANY TIME TO BANK YOUR COINS"]
        r = round(body.size * .48)
        lead = [round(body.size * 1.4), limit * (2 * r + round(r * .4)) + round(r * .6), round(body.size * 1.4)]
        line_px = min(_fit(line, body.size, 9, inner - indent)[0].size for line, indent in zip(lines, lead))
        line_fonts = [_font(line_px)] * len(lines)
        box_h = round(2 * pad + small.size * 1.6 + title_font.size * 1.3 + len(rule_rows) * body.size * 1.3
                      + px * .6 + len(lines) * body.size * 1.55)
        top = y0 + max(0, (y1 - y0 - box_h) // 2)
        ink = self._panel(draw, (left, top, left + box_w, top + box_h))
        y = top + pad
        draw.text((left + pad, y), f"ROUND {view['round']} · THE CATEGORY", font=small, fill=_mid_ink())
        y += round(small.size * 1.6)
        draw.text((left + pad, y), title, font=title_font, fill=ink)
        y += round(title_font.size * 1.3)
        for row in rule_rows:
            draw.text((left + pad, y), row, font=body, fill=ink)
            y += round(body.size * 1.3)
        y += round(px * .3)
        draw.line((left + pad, y, left + box_w - pad, y), fill=_mid_ink(), width=max(1, self.border // 2))
        y += round(px * .3)
        for index, (line, font) in enumerate(zip(lines, line_fonts)):
            mid = y + body.size * .75
            x = left + pad
            if index == 0:
                self._coin(draw, x + font.size * .5, mid, font.size * .5)
                x += round(font.size * 1.4)
            elif index == 1:
                r = round(font.size * .48)
                for strike in range(limit):
                    self._strike_mark(draw, x + r, mid, r, strike == limit - 1, _mid_ink())
                    x += 2 * r + round(r * .4)
                x += round(r * .6)
            else:
                self._chest(draw, x, round(mid - font.size * .52), round(font.size * 1.05))
                x += round(font.size * 1.4)
            draw.text((x, mid), line, font=font, fill=ink, anchor="lm")
            y += round(body.size * 1.55)

    @staticmethod
    def _wrap(text, font, width):
        rows, line = [], ""
        for word in str(text).split():
            trial = f"{line} {word}".strip()
            if _width(font, trial) <= width or not line:
                line = trial
            else:
                rows.append(line)
                line = word
        return rows + [line] if line else rows

    def _spotlight(self, canvas, view, box, cover, pad, since, flip, pile=None):
        """The anime up now, large, with its coins; then its verdict. `pile` is how many of its coins are still in
        the pile (the deal takes them); returns where each coin sits in it, for the deal's flights."""
        draw = ImageDraw.Draw(canvas)
        current = view["current"]
        verdict = current.get("verdict")
        cash_out = current.get("cash_out")
        ink = _panel_colors()[1]
        x0, y0, x1, y1 = box
        x, y, w, h = cover
        if flip < 1:
            # Turning face up: the cover widens from its middle.
            tile = Image.new("RGBA", (w, h))
            self._card(tile, 0, 0, w, h, card=current, thick=True, fast=True)
            shown = max(1, round(w * flip))
            canvas.alpha_composite(tile.resize((shown, h), Image.Resampling.BILINEAR), (x + (w - shown) // 2, y))
        else:
            self._card(canvas, x, y, w, h, card=current, thick=True)
            self.hitboxes.insert(0, ((x, y, x + w, y + h), current))
        if verdict is not None:
            draw.rectangle((x, y, x + w - 1, y + h - 1), outline=FIT_GREEN if verdict["fits"] else MISS_RED,
                           width=max(4, round(self.border * 2.5)))
            if not verdict["fits"]:
                age = self._verdict_age(view, since)
                impact = (0.48 if verdict["bust"] else 0.25) * (1 - _smooth(age / .42))
                self._stamp(canvas, cover, "BUST!" if verdict["bust"] else f"STRIKE {verdict['strike']}",
                            scale=1 + impact)
        wide = x1 - x0 >= (y1 - y0) * 1.05
        left = x + w + pad if wide else x0 + pad
        text_w = x1 - pad - left
        px = max(12, min(self.fs(44), round(text_w * (.115 if wide else .09))))
        small = _font(max(10, round(px * .55)))
        draw.text((x0 + pad, y0 + pad), f"ANIME {current['number']} OF {current['of']}", font=small, fill=_mid_ink())
        if wide:
            ty = y
        else:
            slots = self._stakes(canvas, current, (x + w + pad, y, x1 - pad, y + h), ink,
                                 verdict["fits"] if verdict else None, pile)
            ty = y + h + round(pad * .8)
        title_px, rows = self._title_rows(current["title"], px, text_w, most=2)
        for row in rows:
            draw.text((left, ty), row, font=_font(title_px, row), fill=ink)
            ty += round(title_px * 1.16)
        if wide:
            stakes_top = ty + round(px * .25)
            stakes_bottom = stakes_top + round((y1 - y0) * .24)
            slots = self._wide_stakes(canvas, current, (left, stakes_top, x1 - pad, stakes_bottom), ink,
                                      verdict["fits"] if verdict else None, pile)
            ty = stakes_bottom
        ty += round(px * .3)
        if cash_out is None:
            ask = _fit("STAY OR CASH OUT?", round(px * .9), 10, text_w)
            draw.text((left, ty), ask[1], font=ask[0], fill=ink)
            ty += round(ask[0].size * 1.45)
            hint = _fit("No choice by time's up stays in.", small.size, 9, text_w)
            draw.text((left, ty), hint[1], font=hint[0], fill=_mid_ink())
            return slots
        chip_font = _font(max(10, round(px * .52)))
        if cash_out["leavers"]:
            taken = f" · +{cash_out['taken']} EACH OFF THE PATH" if cash_out["taken"] else ""
            label = "CASHED OUT" + taken
            if cash_out["taken"] and _width(_font(9), label) > text_w:
                label = f"CASHED OUT · +{cash_out['taken']} EACH"
            line = _fit(label, small.size, 9, text_w)
            draw.text((left, ty), line[1], font=line[0], fill=_mid_ink())
            ty += round(small.size * 1.45)
            bottom = min(y1 - pad - round(px * 2.5), ty + round(chip_font.size * 3.2))
            ty = self._chip_rows(draw, left, ty, text_w, cash_out["leavers"], chip_font,
                                 bottom=bottom) + round(px * .35)
        if verdict is None:
            if not cash_out["leavers"]:
                draw.text((left, ty), "EVERYONE STAYED", font=small, fill=_mid_ink())
            return slots
        tag_font = _font(round(px * .72))
        label = "FITS" if verdict["fits"] else "DOESN'T FIT"
        tag_w = round(_width(tag_font, label)) + tag_font.size
        tag_h = round(tag_font.size * 1.5)
        draw.rectangle((left, ty, left + tag_w, ty + tag_h), fill=FIT_GREEN if verdict["fits"] else MISS_RED)
        draw.text((left + tag_w / 2, ty + tag_h / 2), label, font=tag_font,
                  fill=BLACK if verdict["fits"] else WHITE, anchor="mm")
        fact = verdict["fact"].upper()
        fact_space = text_w - tag_w - tag_font.size // 2
        if _width(_font(9, fact), fact) <= fact_space:
            fact_font, fact = _fit(fact, tag_font.size, 9, fact_space)
            draw.text((left + tag_w + tag_font.size // 2, ty + tag_h / 2), fact, font=fact_font, fill=ink, anchor="lm")
            ty += tag_h + round(px * .35)
        else:
            ty += tag_h + round(px * .15)
            fact_font, fact = _fit(fact, tag_font.size, 9, text_w)
            draw.text((left, ty), fact, font=fact_font, fill=ink)
            ty += round(fact_font.size * 1.35)
        result_font = _font(max(10, round(px * .6)))
        if verdict["fits"]:
            if not verdict["stayers"]:
                line = "NOBODY STAYED FOR IT"
            elif not verdict["each"]:
                line = f"TOO FEW TO SHARE · {verdict['left']} LEFT ON THE PATH"
            else:
                line = f"+{coins_text(verdict['each'])} EACH"
                if verdict["left"]:
                    line += f" · {verdict['left']} LEFT ON THE PATH"
        elif verdict["bust"]:
            line = "BUST! EVERYONE STILL IN LOSES WHAT THEY HOLD" if verdict["stayers"] else "BUST! NOBODY WAS LEFT IN"
        else:
            line = f"STRIKE {verdict['strike']} OF {view['strike_limit']}"
        fitted = _fit(line, result_font.size, round(result_font.size * .75), text_w)[0]
        if _width(fitted, line) <= text_w:
            result_font = fitted
        for row in self._wrap(line, result_font, text_w)[:2]:
            draw.text((left, ty), row, font=result_font, fill=ink)
            ty += round(result_font.size * 1.25)
        if verdict["bust"] and verdict["lost"]:
            ty += round(px * .2)
            names = [name for name, _coins in verdict["lost"]]
            self._chip_rows(draw, left, ty, text_w, names, chip_font, bottom=y1 - pad // 2,
                            labels=[f"{name} −{coins}" for name, coins in verdict["lost"]])
        return slots

    def _wide_stakes(self, canvas, current, box, ink, fits, pile=None):
        """The two possible outcomes alongside the large cover early in the round: the coins' pile over their number
        if it fits, OR a strike. Returns where each coin sits in the pile."""
        x0, y0, x1, y1 = box
        w, h = x1 - x0, y1 - y0
        center = (x0 + x1) / 2
        value = current["coins"]
        half = w * .42
        label_font = _font(max(9, round(min(w * .045, h * .12))))
        number_font = _font(max(12, round(min(w * .11, h * .24))))
        fit_x, miss_x = x0 + w * .23, x0 + w * .77
        top_band = h * .52
        stacks = max(1, math.ceil(value / STACK))
        self._pile_r = pr = max(4, round(min(top_band / 3.7, half / (stacks * 2.15 - .15))))
        slots = self._pile_slots(value, fit_x, y0 + top_band, pr)
        draw = ImageDraw.Draw(canvas)
        draw.text((center, y0 + top_band * .55), "OR", font=label_font, fill=_mid_ink(), anchor="mm")
        for is_fit, cx in ((True, fit_x), (False, miss_x)):
            layer = Image.new("RGBA", canvas.size)
            part = ImageDraw.Draw(layer)
            if is_fit:
                self._pile(part, slots, value if pile is None else pile)
                part.text((cx, y0 + h * .7), str(value), font=number_font, fill=ink, anchor="mm")
                text = "COIN IF IT FITS" if value == 1 else "COINS IF IT FITS"
            else:
                mark = round(min(top_band * .42, half * .3))
                self._strike_mark(part, cx, y0 + top_band * .55, mark, True, None)
                text = "STRIKE IF NOT"
            font, text = _fit(text, label_font.size, 9, half)
            part.text((cx, y0 + h * .92), text, font=font, fill=ink, anchor="mm")
            if fits is not None and fits != is_fit:
                layer.putalpha(layer.getchannel("A").point(lambda a: a * 30 // 100))
                canvas.alpha_composite(layer)
                draw.line((cx - w * .17, y1 - h * .05, cx + w * .17, y0 + h * .05), fill=BLACK,
                          width=max(3, self.border) + 4)
                draw.line((cx - w * .17, y1 - h * .05, cx + w * .17, y0 + h * .05),
                          fill=_mid_ink() if fits else MISS_RED, width=max(3, self.border))
            else:
                canvas.alpha_composite(layer)
        return slots

    def _pickup_flights(self, canvas, pickup, player_coins):
        """Coins on their way off the path to the players cashing out; then +N over each of their rows."""
        if not pickup:
            return
        draw = ImageDraw.Draw(canvas)
        r = max(5, self.fs(13))
        for index, taken, name, progress in pickup["flights"]:
            slots = self._tile_slots.get(index) or []
            if name not in player_coins or not slots:
                continue
            (sx, sy), (tx, ty) = slots[max(0, len(slots) - 1 - taken)], player_coins[name]
            p = _smooth(progress)
            lift = abs(tx - sx) * .1
            self._coin(draw, sx + (tx - sx) * p, sy + (ty - sy) * p - lift * math.sin(math.pi * p), r)
        if pickup["age"] < pickup["end"] + DEAL_HOLD:
            self._gain_badges(draw, pickup)

    def _gain_badges(self, draw, moving):
        """+N on a dark badge over each row's tag, once all of that player's share is in."""
        for name, landed in moving["landed"].items():
            box = self._tag_boxes.get(name)
            if landed >= moving["each"] and box:
                x0, y0, x1, y1 = box
                font = _font(max(9, round((y1 - y0) * .8)))
                text = f"+{moving['each']}"
                w = max(x1 - x0, _width(font, text) + font.size * .5)
                draw.rectangle((x1 - w, y0, x1, y1), fill=BLACK, outline=GOLD, width=max(1, self.border // 2))
                draw.text((x1 - w / 2, (y0 + y1) / 2), text, font=font, fill=GOLD, anchor="mm")

    def _deal_flights(self, canvas, deal, slots, player_coins):
        """The coins on their way from the pile to the players who stayed, one round of the table after another;
        then +N over each row for a moment once its share is in."""
        if not deal or not slots:
            return
        draw = ImageDraw.Draw(canvas)
        r = self._pile_r
        for slot, name, progress in deal["flights"]:
            if name not in player_coins or slot >= len(slots):
                continue
            (sx, sy), (tx, ty) = slots[slot], player_coins[name]
            p = _smooth(progress)
            lift = abs(tx - sx) * .12
            self._coin(draw, sx + (tx - sx) * p, sy + (ty - sy) * p - lift * math.sin(math.pi * p), r)
        if deal["age"] < deal["end"] + DEAL_HOLD:
            self._gain_badges(draw, deal)

    def _stakes(self, canvas, current, box, ink, fits, pile=None):
        """Beside the cover, what it can come to: its coins if it fits (a pile, and how many), OR a strike if it
        doesn't. Once the verdict is in (`fits` True or False), the outcome that didn't happen fades and is crossed
        out. Returns where each coin sits in the pile."""
        x0, y0, x1, y1 = box
        cx, side_w, h = (x0 + x1) / 2, x1 - x0, y1 - y0
        value = current["coins"]
        number = str(value)
        size = round(min(h * .24, side_w / max(1, len(number)) * 1.4))
        label_font = _font(max(10, round(min(h * .065, side_w * .13))))
        r = round(min(side_w * .24, h * .1))
        self._pile_r = pr = max(4, round(min(r * .62, side_w * .9 / 8.6)))
        pile_h = self._pile_size(value, pr)[1]
        pile_bottom = y0 + h * .02 + max(pile_h, 2 * r)
        slots = self._pile_slots(value, cx, pile_bottom, pr)
        number_y = pile_bottom + size * .55
        fits_y = number_y + size * .62
        or_y = fits_y + label_font.size * 1.6
        mark_r = round(r * .9)
        mark_y = or_y + label_font.size * 1.1 + mark_r
        miss_y = mark_y + mark_r + label_font.size * .9
        coin_word = "COIN" if current["coins"] == 1 else "COINS"

        def pay(draw):      # the pile, the number, COINS IF IT FITS
            self._pile(draw, slots, value if pile is None else pile)
            draw.text((cx, number_y), number, font=_font(size), fill=ink, anchor="mm")
            font, text = _fit(f"{coin_word} IF IT FITS", label_font.size, 9, side_w)
            draw.text((cx, fits_y), text, font=font, fill=ink, anchor="mm")

        def miss(draw):     # the red X, STRIKE IF NOT
            self._strike_mark(draw, cx, mark_y, mark_r, True, None)
            font, text = _fit("STRIKE IF NOT", label_font.size, 9, side_w)
            draw.text((cx, miss_y), text, font=font, fill=ink, anchor="mm")

        lost = None if fits is None else (miss if fits else pay)
        draw = ImageDraw.Draw(canvas)
        for part in (pay, miss):
            if part is not lost:
                part(draw)
        # OR, between two rules.
        or_w = _width(label_font, "OR") / 2 + label_font.size * .4
        rule = max(1, self.border // 2)
        draw.line((x0 + side_w * .08, or_y, cx - or_w, or_y), fill=_mid_ink(), width=rule)
        draw.line((cx + or_w, or_y, x1 - side_w * .08, or_y), fill=_mid_ink(), width=rule)
        draw.text((cx, or_y), "OR", font=label_font, fill=_mid_ink(), anchor="mm")
        if lost is None:
            return slots
        # The outcome that didn't happen: drawn faint, then crossed out with a dark-edged line.
        layer = Image.new("RGBA", canvas.size)
        lost(ImageDraw.Draw(layer))
        layer.putalpha(layer.getchannel("A").point(lambda a: a * 30 // 100))
        canvas.alpha_composite(layer)
        top, bottom = (y0, fits_y + label_font.size * .7) if lost is pay else (mark_y - mark_r, miss_y + label_font.size * .7)
        inset = side_w * .12
        line = (x0 + inset, bottom - inset * .4, x1 - inset, top + inset * .4)
        width = max(3, round(side_w * .045))
        draw = ImageDraw.Draw(canvas)
        draw.line(line, fill=BLACK, width=width + 4)
        draw.line(line, fill=MISS_RED if lost is pay else _mid_ink(), width=width)
        return slots

    def _stamp(self, canvas, cover, text, scale=1):
        """A red stamp across the anime, tilted."""
        x, y, w, h = cover
        font, text = _fit(text, round(w * .2), 10, round(w * .78))
        pad = round(font.size * .35)
        text_w = round(_width(font, text))
        stamp = Image.new("RGBA", (text_w + 4 * pad, round(font.size * 1.5) + 2 * pad))
        draw = ImageDraw.Draw(stamp)
        edge = max(3, round(font.size * .1))
        draw.rectangle((0, 0, stamp.width - 1, stamp.height - 1), fill=(150, 20, 20, 235), outline=WHITE, width=edge)
        draw.text((stamp.width / 2, stamp.height / 2), text, font=font, fill=WHITE, anchor="mm")
        stamp = stamp.rotate(14, expand=True, resample=Image.Resampling.BICUBIC)
        if scale != 1:
            stamp = stamp.resize((round(stamp.width * scale), round(stamp.height * scale)), Image.Resampling.BICUBIC)
        canvas.alpha_composite(stamp, (round(x + (w - stamp.width) / 2), round(y + (h - stamp.height) / 2)))

    def _chip_rows(self, draw, left, top, width, names, font, labels=None, bottom=None):
        """Name chips in rows, none past `bottom` (the players' panel names them anyway); returns the y under them."""
        chip_h = round(font.size * 1.24)
        gap = round(font.size * .4)
        x, y = left, top
        for index, name in enumerate(names):
            label = labels[index] if labels else name
            chip_w = min(width, round(_width(font, label)) + 2 * round(font.size * .45))
            if x > left and x + chip_w > left + width:
                x, y = left, y + chip_h + gap
            if bottom is not None and y + chip_h > bottom:
                return y - gap
            chip_w = self._name_chip(draw, x, y + chip_h / 2, name, font, label=label, width=width)
            x += chip_w + gap
        return y + chip_h

    @staticmethod
    def _title_rows(text, px, width, most=3):
        """(font size, lines) for a title: the largest size (down to half of px) where it wraps into `most` lines."""
        words = str(text).split()
        for size in range(px, max(11, px // 2) - 1, -1):
            font = _font(size, text)
            rows, line = [], ""
            for word in words:
                trial = f"{line} {word}".strip()
                if _width(font, trial) <= width or not line:
                    line = trial
                else:
                    rows.append(line)
                    line = word
            if line:
                rows.append(line)
            if len(rows) <= most and all(_width(font, row) <= width for row in rows):
                return size, rows
        rows = rows[:most - 1] + [" ".join(rows[most - 1:])] if len(rows) > most else rows
        return size, [_fit(row, size, size, width)[1] for row in rows]

    def _draw_end(self, canvas, view, region, appear):
        """How the round ended, and its places: the coins each banked, and the points they earn."""
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = region
        places = view["places"]
        count = max(1, len(places))
        pad = max(6, round((x1 - x0) * .045))
        width = x1 - x0
        px = max(10, min(self.fs(48), round((y1 - y0 - 2 * pad) / (count + 3.5) / 1.45)))
        font, small = _font(px), _font(max(10, round(px * .62)))
        head = _font(round(px * 1.6))
        ink = self._panel(draw, region)
        row_h = round(px * 1.45)
        outcome = view.get("outcome")
        headline = {"bust": "BUST!", "out": "EVERYONE CASHED OUT", "deck": "THE DECK RAN OUT"}.get(outcome, "ROUND OVER")
        head_font, headline = _fit(headline, head.size, 12, width - 2 * pad)
        top = y0 + pad
        if outcome == "bust":
            tag_w = round(_width(head_font, headline)) + head_font.size
            draw.rectangle((x0 + pad, top, x0 + pad + tag_w, top + round(head_font.size * 1.4)), fill=MISS_RED)
            draw.text((x0 + pad + tag_w / 2, top + head_font.size * .7), headline, font=head_font, fill=WHITE,
                      anchor="mm")
        else:
            draw.text((x0 + pad, top), headline, font=head_font, fill=ink)
        y = top + round(head_font.size * 1.9)
        category_font, category = _fit(view["category"]["title"], small.size, 9, width - 2 * pad)
        draw.text((x0 + pad, y), category, font=category_font, fill=_mid_ink())
        y += round(small.size * 1.65)
        points_w = round(_width(small, "+0 PTS")) + small.size
        coins_w = round(px * .9) + round(_width(font, "00"))
        rank_w = round(_width(small, "3RD")) + px // 2
        for index, place in enumerate(places):
            if index / count > appear * 1.2:
                break
            mid = y + row_h / 2
            draw.text((x0 + pad, mid), ordinal(place["place"]) if place["coins"] else "—", font=small,
                      fill=_mid_ink(), anchor="lm")
            name_x = x0 + pad + rank_w
            name_w = x1 - pad - points_w - coins_w - name_x - px // 2
            self._name_chip(draw, name_x, mid, place["name"], font, width=max(px * 2, name_w))
            # The coins banked: a small coin, then the number.
            coin_x = x1 - pad - points_w - coins_w
            self._coin(draw, coin_x + px * .3, mid, px * .3)
            draw.text((coin_x + px * .75, mid), str(place["coins"]), font=font, fill=ink, anchor="lm")
            if place["points"]:
                text = f"+{points_text(place['points'])}"
                chip_w = round(_width(small, text)) + small.size
                chip_x = x1 - pad - chip_w
                chip_ink = self._panel(draw, (chip_x, mid - small.size * .8, chip_x + chip_w, mid + small.size * .8),
                                       inverse=True)
                draw.text((chip_x + chip_w / 2, mid), text, font=small, fill=chip_ink, anchor="mm")
            y += row_h

