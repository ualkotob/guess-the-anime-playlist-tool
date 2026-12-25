"""Casting board on the mpv window.

The vote: six covers in a row, numbered, the players' tokens waiting underneath and filling in as they vote. When it
closes the tokens fly to the shows they voted for; a tie spins a gold frame between the tied shows, then the chosen
show stays lit and the rest dim.

The casting: the show's roles as large as the board allows, each character's portrait and name (the wildcard tagged),
and the players underneath, filled in as they lock in.

The reveal, a role at a time: its portrait rises into a panel with the character's name and show, the players' tokens
fly to whoever they cast in it (a player already cast shows dimmed, with their role), and the result is stamped: the
player's name, after a coin flip or a spin for a tie. Revealed roles keep their player's name across the top of the
portrait. Then the cast photo: every role with its player.

The credits, at the end: a rolling list of every player's roles, most votes first.
"""

from PIL import Image, ImageChops, ImageDraw, ImageOps

from _app_scripts.queue_round import party_lobby
from _app_scripts.queue_round.casting_game import CREDITS_COLUMNS, SPIN, vote_landed
from _app_scripts.queue_round.party_game import TOKEN_MOVE_TIME, TOKEN_WAIT, token_step
from _app_scripts.queue_round.party_stage import (
    CARD_ASPECT, IMAGE_ASPECT, LABEL_INK, MUTED, RECAP_DONE, TILE_EDGE, TILE_FILL, PartyStage, _fit, _font, _grid,
    _mid_ink, _need_more, _panel_colors, _smooth, _width,
)


HEADER = "Casting"
INFO = "Casting Info"
TURN = "Casting Turn"
RISE = 0.5              # a role rising into the reveal panel
RETURN_MOVE = .65       # the assigned role returning to its original position
STAMP_POP = 0.4         # the result stamp and points popping in
PORTRAIT = 2 / 3        # AniList character pictures, width to height
DIM = 0.6               # the board behind the reveal panel; shows not chosen
TAKEN_DIM = 0.55        # a player already cast, in a role's votes
GOLD = (255, 196, 40, 255)
BLACK = (0, 0, 0, 255)
STRIP_SHARE = 0.15      # of the screen's height kept under the board: the players, then the info popup


def points_text(points):
    return f"{points} PT" if points == 1 else f"{points} PTS"


def rules_lines(view):
    lines = [
        "Everyone votes on **one of six anime**: three popular, two less so, one obscure.",
        "Then everyone secretly **casts the players** as its characters, one role each, **yourself included**.",
        "Players who join after the cast is set can cast the existing players and earn agreement points.",
        "Each role goes to whoever **most people** cast in it, clearest first; a tie is a **coin flip**.",
    ]
    if view.get("wildcard"):
        lines.append("The last role is a **wildcard**: someone from deeper in the cast.")
    return tuple(lines)


def scoring_lines(scoring):
    return (
        f"**Each role you cast like the group:** +{points_text(scoring['agree'])}.",
        f"**Landing the role you cast yourself in:** +{points_text(scoring['yourself'])}.",
    )


def header_text(view):
    phase = view["phase"]
    if phase in ("vote", "pick"):
        return "PICK THE SHOW TO CAST"
    if phase in ("cast", "reveal") and view.get("show"):
        return view["show"]["title"].upper()
    if phase == "photo":
        return "THE CAST"
    if phase == "recap":
        return "ROUND SCORES"
    if phase == "credits":
        return "THE CAST LIST"
    return "FINAL STANDINGS" if phase == "finished" else "CASTING"


def info_text(view, join_url=""):
    phase = view["phase"]
    if view["paused"] and phase not in ("finished", "lobby"):
        return "PAUSED"
    if phase == "lobby":
        return f"JOIN: {join_url}" if join_url else _need_more(view) or "JOIN ON THE PLAYER PAGE"
    if phase == "waiting":
        return _need_more(view) or (view["status"].rstrip(".").upper() if view.get("status") else "NEXT SHOW SOON")
    if phase == "vote":
        return f"VOTE ON THE PLAYER PAGE · {view['ready']}/{view['casting']} VOTED"
    if phase == "pick" and any(offer["tied"] for offer in view.get("offers") or ()):
        return "A TIED VOTE · PICKED AT RANDOM"
    if phase == "cast":
        return f"CAST EVERY ROLE ON THE PLAYER PAGE · {view['ready']}/{view['casting']} LOCKED IN"
    if phase == "reveal" and view.get("step"):
        return f"ROLE {view['step']['number']} OF {view['step']['of']}"
    return None     # the info popup has this space on the cast photo


def pick_times(view):
    """(when the vote's tokens have landed, when the chosen show is shown) from the start of the pick."""
    voters = sum(len(offer["voters"]) for offer in view["offers"])
    landed = vote_landed(voters)
    tied = any(offer["tied"] for offer in view["offers"])
    return landed, landed + (SPIN if tied else 0.0)


def spin_index(options, chosen, progress, laps=3):
    """Which of the options a spin lights at progress (0 to 1): fast, slowing, landing on chosen."""
    if len(options) < 2:
        return chosen
    target = options.index(chosen)
    steps = laps * len(options) + target
    return options[min(steps, int(_smooth(min(1.0, max(0.0, progress))) * (steps + .999))) % len(options)]


class Stage(PartyStage):
    HEADER, INFO, TURN = HEADER, INFO, TURN
    CLOCKED_PHASES = ("pick", "cast", "reveal", "photo", "recap", "credits")
    SOUNDS = ("card_up", "accuse", "stamp", "tada", "win")

    def header_text(self, view):
        return header_text(view)

    def info_text(self, view):
        return info_text(view, self.join_url)

    def _scene(self, view):
        step = view.get("step")
        return view["turn"], view["phase"], step["number"] if step else None

    def _cover_cards(self, view):
        cards = []
        for offer in view.get("offers") or ():
            cards.append(offer)
        cards.extend(view.get("roles") or ())
        for row in view.get("credits") or ():
            cards.extend(row["roles"])
        samples = view.get("rules_samples") or {}
        return cards + list(samples.get("shows", ())) + list(samples.get("cast", ()))

    # ── the lobby ─────────────────────────────────────────────────────────
    def lobby_rules(self, view):
        """How to play in three pictures: the vote on the show, casting each player, and a role going to whoever
        most cast in it."""
        samples = view.get("rules_samples") or {}
        if not samples:
            return None
        scoring = view["scoring"]
        return party_lobby.Rules(
            goal="Cast your friends as characters, picking **who most people will**.",
            steps=(("Everyone votes for **the show** to cast.",
                    lambda canvas, box: self._rules_vote(canvas, box, samples["shows"])),
                   ("Secretly **cast each player** as one of its characters, **yourself included**.",
                    lambda canvas, box: self._rules_cast(canvas, box, samples["cast"])),
                   ("Each role goes to whoever **most people** cast in it.",
                    lambda canvas, box: self._rules_role(canvas, box, samples["cast"][1]))),
            scoring=(("pts", scoring["agree"], "**Each role** you cast like the group"),
                     ("pts", scoring["yourself"], "**Landing the role** you cast yourself in")),
            ending=party_lobby.game_end(view))

    def _rules_vote(self, canvas, box, shows):
        """Three shows on the ballot with their voters, the winner in gold."""
        x0, y0, x1, y1 = box
        k = party_lobby.scale(self)
        names = party_lobby.SAMPLE_NAMES
        votes = ((names[0], names[3], names[4]), (names[1],), (names[2], names[5]))
        chip_row, gap = round(30 * k), round(22 * k)
        w = min(round((x1 - x0 - 2 * gap) / 3), round((y1 - y0 - 3 * chip_row - 12 * k) * IMAGE_ASPECT))
        h = round(w / IMAGE_ASPECT)
        left = round((x0 + x1 - (3 * w + 2 * gap)) / 2)
        top = y0 + max(0, round((y1 - y0 - h - 12 * k - 3 * chip_row) / 2))
        for index, (show, voters) in enumerate(zip(shows, votes)):
            x = left + index * (w + gap)
            self._card(canvas, x, top, w, h, card=show)
            draw = ImageDraw.Draw(canvas)
            if index == 0:
                self._gold_frame(draw, x, top, w, h)
            for number, voter in enumerate(voters):
                party_lobby.centred_chip(self, draw, x + w / 2, top + h + 12 * k + chip_row * (number + .5), voter,
                                         round(20 * k))

    def _rules_cast(self, canvas, box, cast):
        """Three characters, each with the player you cast as them: you're one of them."""
        x0, y0, x1, y1 = box
        k = party_lobby.scale(self)
        names = party_lobby.SAMPLE_NAMES
        chosen = ((names[4], None), (names[0], None), (names[1], "YOU"))
        chip_h, gap = round(44 * k), round(22 * k)
        w = min(round((x1 - x0 - 2 * gap) / 3), round((y1 - y0 - chip_h - 10 * k) * IMAGE_ASPECT))
        h = round(w / IMAGE_ASPECT)
        left = round((x0 + x1 - (3 * w + 2 * gap)) / 2)
        top = round(y0 + (y1 - y0 - h - chip_h - 10 * k) / 2)
        for index, (person, (name, label)) in enumerate(zip(cast, chosen)):
            x = left + index * (w + gap)
            self._card(canvas, x, top, w, h, card=person)
            party_lobby.centred_chip(self, ImageDraw.Draw(canvas), x + w / 2, top + h + 10 * k + chip_h / 2, name,
                                     round(24 * k), label=label)

    def _rules_role(self, canvas, box, person):
        """A character with the player who got the role on its plate, and how many cast each player in it."""
        x0, y0, x1, y1 = box
        k = party_lobby.scale(self)
        names = party_lobby.SAMPLE_NAMES
        h = y1 - y0 - round(10 * k)
        w = min(round(h * CARD_ASPECT), round((x1 - x0) * .48))
        h = round(w / CARD_ASPECT)
        x, top = x0 + round(24 * k), round(y0 + (y1 - y0 - h) / 2)
        self._card(canvas, x, top, w, h, card=person, caption=person["name"], wrap=2, plate=names[0],
                   plate_colors=self.colors(names[0]))
        draw = ImageDraw.Draw(canvas)
        ink = _panel_colors(False)[1]
        tx, ty = x + w + round(30 * k), top + round(24 * k)
        draw.text((tx, ty), "CAST AS", font=_font(round(20 * k)), fill=(*ink[:3], 190), anchor="lm")
        for index, (name, count) in enumerate(((names[0], 4), (names[3], 1), (names[4], 1))):
            mid = ty + round(46 * k) + index * round(48 * k)
            chip_w = self._name_chip(draw, tx, mid, name, _font(round(26 * k)))
            draw.text((tx + chip_w + round(12 * k), mid), f"\u00d7{count}", font=_font(round(26 * k)), fill=ink,
                      anchor="lm")

    def _animation(self, view, since):
        phase = view["phase"]
        moving = -1
        if phase == "pick":
            landed, chosen = pick_times(view)
            moving = int(since * 20) if since < chosen + STAMP_POP else -1
        elif phase == "reveal" and view.get("step"):
            step = view["step"]
            if since < step["flipped"] + STAMP_POP or step["return_at"] <= since < step["return_at"] + RETURN_MOVE:
                moving = int(since * 20)
        recap = since if phase == "recap" else RECAP_DONE
        return (moving, int(since * 30) if phase == "credits" else -1,
                int(recap * 15) if recap < RECAP_DONE else -1)

    def _reserved_bottom(self, view, h):
        # Kept the whole round, so the board never moves under the players or the info popup.
        return round(h * STRIP_SHARE) if view["phase"] in ("vote", "pick", "cast", "reveal", "photo", "credits") else 0

    def _draw(self, canvas, view, area, since):
        phase = view["phase"]
        self.frame_sound = self._sound(view, since)
        if phase == "lobby":
            self.RULES, self.SCORING = rules_lines(view), scoring_lines(view["scoring"])
            self._draw_lobby(canvas, view, area)
        elif phase in ("recap", "finished"):
            self._draw_table(canvas, view, area, since if phase == "recap" else RECAP_DONE)
        elif phase in ("vote", "pick") and view.get("offers"):
            self._draw_ballot(canvas, view, area, since)
        elif phase in ("cast", "reveal", "photo") and view.get("roles"):
            self._draw_board(canvas, view, area, since)
        elif phase == "credits":
            self._draw_credits(canvas, view, area, since)

    @staticmethod
    def _sound(view, since):
        """The chosen show: the bright chord (after a snare roll under a tied vote's spin). A role rising with the
        pop; a tie's coin flip under a snare roll; the result stamped. The whole cast to applause."""
        phase = view["phase"]
        if phase == "pick" and view.get("offers"):
            landed, chosen = pick_times(view)
            if since >= chosen:
                return "tada", 1
            return ("accuse", 0) if chosen > landed and since >= landed else None
        step = view.get("step")
        if phase == "reveal" and step:
            if since >= step["flipped"]:
                return "stamp", 2
            if step["method"] in ("flip", "draw") and since >= step["decision_at"]:
                return "accuse", 1
            return "card_up", 0
        if phase == "photo":
            return "win", 0
        return None

    # ── the vote ──────────────────────────────────────────────────────────
    def _vote_layout(self, cards, area):
        """Card size and positions for the vote; each slot keeps a band under its card for the votes."""
        gap = max(6, round((area[2] - area[0]) * .012))
        most = max(1, len(cards))
        ratio = self._band_ratio(most)
        w, _slot_h, positions = _grid(len(cards), area, 1 / (1 / CARD_ASPECT + ratio), gap)
        h, band = round(w / CARD_ASPECT), round(w * ratio)
        return w, h, band, positions

    def _draw_ballot(self, canvas, view, area, since):
        offers = view["offers"]
        w, h, band, positions = self._vote_layout(offers, area)
        draw = ImageDraw.Draw(canvas)
        picking = view["phase"] == "pick"
        landed, chosen_at = pick_times(view) if picking else (0, 0)
        lit, decided = None, picking and since >= chosen_at
        tied = [offer["place"] for offer in offers if offer["tied"]]
        chosen = next((offer["place"] for offer in offers if offer["chosen"]), None)
        if picking and tied and landed <= since < chosen_at:
            lit = spin_index(tied, chosen, (since - landed) / SPIN)
        elif decided:
            lit = chosen
        shade = Image.new("RGBA", canvas.size)
        shade_draw = ImageDraw.Draw(shade)
        for offer, (x, y) in zip(offers, positions):
            self._card(canvas, x, y, w, h, card=offer, caption=offer["title"], number=offer["place"] + 1,
                       thick=offer["place"] == lit)
            self.hitboxes.append(((x, y, x + w, y + h), offer))
            if offer["place"] == lit:
                self._gold_frame(draw, x, y, w, h)
            if decided and offer["place"] != chosen:
                shade_draw.rectangle((x, y, x + w - 1, y + h - 1), fill=(0, 0, 0, round(255 * DIM)))
        canvas.alpha_composite(shade)
        if not picking:
            self._draw_ballots(canvas, self._strip(view))
            return
        targets = {}
        for offer, (x, y) in zip(offers, positions):
            placed = self._token_layout(x, y + h, w, band, offer["voters"])
            for slot, name in enumerate(offer["voters"]):
                targets[name] = placed[min(slot, len(placed) - 1)]
        ballots = [{"name": name, "voted": True} for name in targets]
        slots, flights = self._token_flights(ballots, targets)
        if flights and since < self.tokens_end:
            self._draw_flights(canvas, since, slots, flights, targets)
        else:
            for offer, (x, y) in zip(offers, positions):
                self._tokens(draw, x, y + h, w, band, offer["voters"])

    def _gold_frame(self, draw, x, y, w, h):
        width = max(3, round(self.border * 1.5))
        out = max(2, self.border) + width
        draw.rectangle((x - out, y - out, x + w - 1 + out, y + h - 1 + out), outline=GOLD, width=width)

    @staticmethod
    def _strip(view):
        return [{"name": player["name"], "voted": player["done"]} for player in view["players"]]

    # ── the roles ─────────────────────────────────────────────────────────
    def _board_layout(self, view, area):
        gap = max(6, round((area[3] - area[1]) * .025))
        return _grid(len(view["roles"]), area, CARD_ASPECT, gap)

    def _draw_board(self, canvas, view, area, since):
        w, h, positions = self._board_layout(view, area)
        phase = view["phase"]
        step = view.get("step") if phase == "reveal" else None
        current = step["role"] if step else None
        lift = _smooth(since / RISE) if step else 0.0
        returning = bool(step and since >= step["return_at"])
        if returning:
            lift = 1 - _smooth((since - step["return_at"]) / RETURN_MOVE)
            if lift <= 0:
                current = None
        shade = Image.new("RGBA", canvas.size)
        shade_draw = ImageDraw.Draw(shade)
        for role, (x, y) in zip(view["roles"], positions):
            if role["place"] == current:
                continue
            self._role_card(canvas, role, x, y, w, h)
            if lift:
                shade_draw.rectangle((x, y, x + w - 1, y + h - 1), fill=(0, 0, 0, round(255 * DIM * lift)))
        canvas.alpha_composite(shade)
        if phase == "cast":
            self._draw_ballots(canvas, self._strip(view))
        if current is None:
            return
        role = view["roles"][current]
        box, cover, pad = self._panel_layout(area)
        if lift < 1 or returning:
            x, y = positions[current]
            slot = (x, y, w, h)
            x, y, w, h = (round(start + (end - start) * lift) for start, end in zip(slot, cover))
            player = step["winner"] if returning else None
            self._card(canvas, x, y, w, h, card=role, fast=True, caption=role["name"] if returning else None,
                       plate=player, plate_colors=self.colors(player) if player else None)
            self.hitboxes.insert(0, ((x, y, x + w, y + h), role))
            if not returning:
                self._draw_waiting(canvas, view)
            return
        self._draw_reveal(canvas, view, step, role, box, cover, pad, since)

    def _role_card(self, canvas, role, x, y, w, h):
        player = role.get("player")
        self._card(canvas, x, y, w, h, card=role, caption=role["name"], wrap=2,
                   tag="WILDCARD" if role.get("wildcard") and not player else None,
                   plate=player, plate_colors=self.colors(player) if player else None)
        self.hitboxes.append(((x, y, x + w, y + h), role))

    def _draw_waiting(self, canvas, view):
        """While a role rises, the players' tokens wait in the strip for the votes to fly."""
        draw = ImageDraw.Draw(canvas)
        for name, _voted, rect in self._ballot_layout([{"name": player["name"], "voted": True}
                                                       for player in view.get("casters", view["cast_players"])]):
            self._draw_waiting_token(draw, rect, name)

    def _panel_layout(self, area):
        """The reveal panel over the board: the portrait on the left, the votes and the result on the right."""
        ax0, ay0, ax1, ay1 = area
        full_h = min(ay1 - ay0, (ax1 - ax0) * .6)
        pad = round(full_h * .05)
        card_h = round(full_h - 2 * pad)
        card_w = round((card_h - 2 * self.border) * PORTRAIT) + 2 * self.border    # AniList portraits are 2:3
        cy = (ay0 + ay1) / 2
        box = (ax0, round(cy - full_h / 2), ax1, round(cy + full_h / 2))
        return box, (ax0 + pad, round(cy - card_h / 2), card_w, card_h), pad

    def _draw_reveal(self, canvas, view, step, role, box, cover, pad, since):
        draw = ImageDraw.Draw(canvas)
        ink = self._panel(draw, box)
        x0, y0, x1, y1 = box
        x, y, w, h = cover
        self._card(canvas, x, y, w, h, card=role, thick=True)
        self.hitboxes.insert(0, ((x, y, x + w, y + h), role))
        left, right = x + w + pad, x1 - pad
        text_w = right - left
        px = min(self.fs(68), round((y1 - y0) * .095))
        small = _font(max(10, round(px * .42)))
        top = y0 + pad
        label = "WILDCARD · FROM DEEPER IN THE CAST" if role.get("wildcard") else \
            "MAIN CHARACTER" if role.get("main") else "SUPPORTING CHARACTER"
        draw.text((left, top), label, font=small, fill=_mid_ink())
        top += round(small.size * 1.6)
        size, rows = self._title_rows(role["name"], px, text_w, 2)
        for row in rows:
            draw.text((left, top), row, font=_font(size, row), fill=ink)
            top += round(size * 1.16)
        anime_px = max(10, round(px * .46))
        anime_font, anime_text = _fit(role["anime"], anime_px, 10, text_w)
        draw.text((left, top), anime_text, font=anime_font, fill=_mid_ink())
        top += round(anime_px * 1.6)
        stamp_h = round(px * 2.4)
        rows_bottom = y1 - pad - stamp_h - round(px * .95)
        decided = since >= step["flipped"]
        pop = 1 - _smooth((since - step["flipped"]) / STAMP_POP) if decided else 0
        targets, row_boxes = self._candidate_rows(canvas, step, left, top, text_w, rows_bottom, decided, pop,
                                                 since >= step["landed"])
        # The tokens fly in from the strip (together when everyone agreed), then sit in their rows.
        names = list(targets)
        ballots = [{"name": player["name"], "voted": True} for player in view.get("casters", view["cast_players"])]
        slots = [slot for slot in self._ballot_layout(ballots)]
        start = {name: rect for name, _voted, rect in slots}
        flights = [(name, start[name]) for name in names if name in start]
        self._fly(canvas, since, slots, flights, targets, 0.0 if step["unanimous"] else token_step(len(flights)))
        # Keep the purpose of the votes and the scoring visible through the decision.
        stamp_top = y1 - pad - stamp_h
        label_font = _font(max(10, round(px * .5)))
        scoring = view["scoring"]
        if since < step["decision_at"]:
            label = "WHO DID THE GROUP CAST?" if since < step["landed"] else "THE VOTES ARE IN"
            draw.text((left, stamp_top), label, font=label_font, fill=LABEL_INK)
            rule_font, rule = _fit(f"+{points_text(scoring['agree'])} FOR MATCHING THE CAST", label_font.size, 9, text_w)
            draw.text((left, stamp_top + round(label_font.size * 1.5)), rule, font=rule_font, fill=ink)
            return
        if decided:
            reason = {"left": "LAST ONE LEFT", "draw": "CAST BY DRAW", "flip": "CAST BY TIE BREAK"}.get(step["method"], "CAST")
            label_text = f"{reason} · {step['votes']} OF {step['voters']} VOTES"
        elif step["method"] == "draw":
            label_text = "NOBODY LEFT HAS A VOTE · A SPIN"
        else:
            label_text = "A TIE · COIN FLIP" if len(step["tied"]) == 2 else "A TIE · A SPIN"
        label_font, label_text = _fit(label_text, label_font.size, 9, text_w)
        draw.text((left, stamp_top - round(label_font.size * 1.5)), label_text, font=label_font, fill=LABEL_INK)
        if decided:
            name = step["winner"]
            scale = 1 + .18 * pop
            self._gold_frame(draw, x, y, w, h)
        else:       # the flip: the tied names in turn, slowing, landing on the winner
            name = spin_index(step["tied"], step["winner"],
                              (since - step["decision_at"]) / max(.1, step["flipped"] - step["decision_at"]))
            scale = 1.0
        font = _font(round(stamp_h * .46 * scale))
        self._name_chip(draw, left, stamp_top + stamp_h * .37, name, font, width=text_w)
        if decided:
            note = f"+{points_text(scoring['agree'])} FOR EACH MATCH"
            if step["self_bonus"]:
                note += f" · +{points_text(step['self_bonus'])} SELF-CAST BONUS"
            note_font, note = _fit(note, max(10, round(px * .46)), 9, text_w)
            draw.text((left, stamp_top + stamp_h * .85), note, font=note_font, fill=GOLD, anchor="lm")

    def _candidate_rows(self, canvas, step, left, top, width, bottom, decided, pop=0, landed=False):
        """A row for each player who got votes (and the one who got the role): their name, then a token for each
        vote. Returns (where each voter's token lands, {name: row box})."""
        draw = ImageDraw.Draw(canvas)
        candidates = step["candidates"]
        if not candidates:
            return {}, {}
        heading = _font(max(10, min(self.fs(19), round((bottom - top) * .09))))
        heading_y = top
        top += round(heading.size * 1.5)
        available = max(len(candidates), bottom - top)
        gap = max(1, min(round(available * .03), available // (len(candidates) * 5)))
        row_h = max(1, min(round(self.fs(108)), (available - gap * (len(candidates) - 1)) // len(candidates)))
        chip_font = _font(max(9, round(row_h * .52)))
        name_w = min(round(width * .3), max(round(_width(chip_font, c["name"])) + 2 * round(chip_font.size * .45)
                                            for c in candidates))
        draw.text((left, heading_y), "PLAYER", font=heading, fill=LABEL_INK)
        draw.text((left + name_w + round(row_h * .6), heading_y), "VOTED FOR BY", font=heading, fill=LABEL_INK)
        targets, boxes = {}, {}
        shade = Image.new("RGBA", canvas.size)
        shade_draw = ImageDraw.Draw(shade)
        awards = {award["name"]: award["points"] for award in step["awards"]} if decided else {}
        for index, candidate in enumerate(candidates):
            y = top + index * (row_h + gap)
            mid = y + row_h / 2
            if decided and candidate["name"] == step["winner"]:
                self._gold_frame(draw, left, y, name_w, row_h)
            self._name_chip(draw, left, mid, candidate["name"], chip_font, width=name_w)
            # A thin rule between the candidate and the smaller tokens of the players who cast them.
            rule_x = left + name_w + round(row_h * .3)
            draw.line((rule_x, y + row_h * .2, rule_x, y + row_h * .8), fill=_mid_ink(), width=max(1, self.border // 3))
            tokens_x = rule_x + round(row_h * .3)
            tokens_w = left + width - tokens_x
            note = text = None
            if candidate["taken"]:
                note = _font(max(9, round(row_h * .34)))
                text = _fit(f"ALREADY CAST AS {candidate['taken'].upper()}", note.size, 9, tokens_w * .55)[1]
                tokens_w -= round(_width(note, text)) + round(row_h * .4)
                shade_draw.rectangle((left, y, left + name_w, y + row_h), fill=(0, 0, 0, round(255 * TAKEN_DIM)))
            end = tokens_x
            winner = decided and candidate["name"] == step["winner"]
            for name, label, rect in self._row_tokens(tokens_x, y, tokens_w, row_h, candidate["voters"],
                                                      awards if winner else {}, pop if winner else 0):
                end = max(end, rect[2])
                if name:
                    targets[name] = (name, label, rect)
                elif landed:
                    self._token_chip(draw, rect, None, label)
            if text:
                draw.text((end + round(row_h * .4), mid), text, font=note, fill=MUTED, anchor="lm")
            boxes[candidate["name"]] = (left, y, left + width, y + row_h)
        canvas.alpha_composite(shade)
        return targets, boxes

    def _row_tokens(self, x, y, width, height, names, awards, pop):
        """Voters' tokens in a row, left to right: whole names while they fit, then initials, then "+N"."""
        if not names or width <= 0:
            return []
        labels = {name: f"{name} +{awards[name]}" if name in awards else name for name in names}
        best = None
        for count in (1, 2):
            fill = .68 * (1 + .22 * pop) if count == 1 else .96
            largest = max(8, round(height * fill / (1.5 * count + .3 * (count - 1))))
            for px in range(largest, 7, -1):
                rows = self._token_rows(names, px, width, count, labels=labels)
                if rows is not None:
                    if best is None or px > best[0]:
                        best = (px, rows)
                    break
        if best:
            px, rows = best
            chip_h, gap = round(px * 1.5), max(2, round(px * .3))
            top = y + (height - len(rows) * chip_h - (len(rows) - 1) * gap) // 2
            placed = []
            for row in rows:
                left = x
                for name, label, chip_w in row:
                    placed.append((name, label, (left, top, left + chip_w, top + chip_h)))
                    left += chip_w + gap
                top += chip_h + gap
            return placed
        # A very large group may need abbreviated names and an overflow count.
        chip_h, px = 12, 8
        font, gap = _font(px), 2
        labels = [f"{name[:1]} +{awards[name]}" if name in awards else name[:1] for name in names]
        widths = [max(chip_h, round(_width(font, label)) + px) for label in labels]
        placed, left, top = [], x, y + (height - chip_h) // 2
        for index, (name, label, chip_w) in enumerate(zip(names, labels, widths)):
            more = len(names) - index
            remaining = x + width - left
            overflow_w = round(_width(font, f"+{more - 1}")) + px
            all_fit = sum(widths[index:]) + gap * (more - 1) <= remaining
            if not all_fit and (remaining < chip_w or (more > 1 and remaining < chip_w + gap + overflow_w)):
                placed.append((None, f"+{more}", (left, top, x + width, top + chip_h)))
                break
            placed.append((name, label, (left, top, left + chip_w, top + chip_h)))
            left += chip_w + gap
        return placed

    def _fly(self, canvas, since, slots, flights, targets, step):
        """The tokens leave the strip one after another (all at once when step is 0) and land in their rows."""
        draw = ImageDraw.Draw(canvas)
        if since < TOKEN_WAIT:
            for name, _voted, rect in slots:
                if name not in targets:
                    self._draw_waiting_token(draw, rect, name)
        for index, (name, start) in enumerate(flights):
            landing, label, target = targets[name]
            move = _smooth((since - TOKEN_WAIT - index * step) / TOKEN_MOVE_TIME)
            rect = tuple(begin + (end - begin) * move for begin, end in zip(start, target))
            self._token_chip(draw, rect, name, name if move < .5 else label)

    # ── the credits ───────────────────────────────────────────────────────
    def _draw_credits(self, canvas, view, area, since):
        """Scroll full-size credit cards through the board's usual safe area."""
        x0, y0, x1, y1 = area
        width, height = x1 - x0, y1 - y0
        scale = min(width / 1344, height / 742)
        card_w, card_h = round(246 * scale), round(514 * scale)
        gap, pad = max(2, round(20 * scale)), max(2, round(17 * scale))
        card_top = round(94 * scale)
        panel_h = card_top + card_h + pad
        row_gap = max(2, round(28 * scale))
        stride = panel_h + row_gap
        rows = []
        for player in view["credits"]:
            roles = player["roles"]
            best = max((role["votes"] for role in roles), default=0)
            for start in range(0, len(roles), CREDITS_COLUMNS):
                rows.append((player["name"], roles[start:start + CREDITS_COLUMNS], best))
        if not rows:
            return
        progress = min(1.0, max(0.0, since / max(.1, view["credits_duration"])))
        # Begin below the screen, and finish only when every card has scrolled past the top.
        margin = round(100 * scale)
        total = len(rows) * stride - row_gap
        first_y = height + margin - round(progress * (height + total + 2 * margin))
        board = Image.new("RGBA", (width, height))
        for i, (name, roles, best) in enumerate(rows):
            y = first_y + i * stride
            if y >= height or y + panel_h <= 0:
                continue
            namesize = max(8, round(49 * scale))
            name_font, _ = _fit(name, namesize, 8, width - 2 * pad - namesize)
            chip_w = round(_width(name_font, name)) + 2 * round(name_font.size * .45)
            cards_w = len(roles) * card_w + (len(roles) - 1) * gap
            panel_w = min(width, max(cards_w + 2 * pad, chip_w + 2 * pad))
            panel_x = (width - panel_w) // 2
            panel = Image.new("RGBA", (panel_w, panel_h))
            draw = ImageDraw.Draw(panel)
            ink = self._panel(draw, (0, 0, panel_w - 1, panel_h - 1))
            self._name_chip(draw, (panel_w - chip_w) // 2, card_top * .47, name, name_font)
            for index, role in enumerate(roles):
                x = (panel_w - cards_w) // 2 + index * (card_w + gap)
                self._credit_card(panel, role, x, card_top, card_w, card_h, scale, ink,
                                  best > 0 and role["votes"] == best)
                card_y = y + card_top
                if card_y < height and card_y + card_h > 0:
                    self.hitboxes.append(((x0 + panel_x + x, y0 + max(0, card_y),
                                           x0 + panel_x + x + card_w, y0 + min(height, card_y + card_h)), role))
            board.alpha_composite(panel, (panel_x, y))
        # Fade cards into the edge of the board without obscuring the header or round counter.
        fade = max(1, round(38 * scale))
        mask = Image.new("L", (1, height))
        mask.putdata([round(255 * min(1, row / fade, (height - 1 - row) / fade)) for row in range(height)])
        board.putalpha(ImageChops.multiply(board.getchannel("A"), mask.resize(board.size)))
        canvas.alpha_composite(board, (x0, y0))

    def _credit_card(self, canvas, role, x, y, w, h, scale, ink, best):
        draw = ImageDraw.Draw(canvas)
        draw.rectangle((x, y, x + w - 1, y + h - 1), fill=TILE_FILL)
        pad = max(2, round(12 * scale))
        portrait_w = max(1, w - 2 * pad)
        portrait_h = round(portrait_w / PORTRAIT)
        art = self._art(role)
        if art is not None:
            key = ("credit", art.cache_key, portrait_w, portrait_h)
            portrait = self.tiles.get(key)
            if portrait is None:
                portrait = ImageOps.fit(art.image, (portrait_w, portrait_h), Image.Resampling.LANCZOS)
                self.tiles[key] = portrait
                if len(self.tiles) > 120:
                    self.tiles.popitem(last=False)
            canvas.alpha_composite(portrait, (x + pad, y + pad))
        else:
            self._credit_caption(canvas, role["name"], x + w / 2, y + pad, portrait_h, portrait_w,
                                 round(26 * scale), ink)
        self._credit_caption(canvas, role["name"], x + w / 2, y + round(351 * scale), round(56 * scale),
                             w - 2 * pad, round(26 * scale), ink)
        self._credit_caption(canvas, role["show"], x + w / 2, y + round(413 * scale), round(47 * scale),
                             w - 2 * pad, round(21 * scale), _mid_ink())
        votes = f"{role['votes']} of {role['voters']} votes" if role["voters"] else "No votes"
        self._credit_caption(canvas, votes, x + w / 2, y + round(469 * scale), round(31 * scale),
                             w - 2 * pad, round(23 * scale), GOLD if best else ink, most=1)
        draw.rectangle((x, y, x + w - 1, y + h - 1), outline=GOLD if best else TILE_EDGE, width=self.border)

    @staticmethod
    def _credit_caption(canvas, text, cx, y, height, width, px, ink, most=2):
        """Center complete text in its band, shrinking or wrapping rather than cutting it off."""
        draw = ImageDraw.Draw(canvas)
        size, rows = Stage._title_rows(text, max(11, px), width, most)
        if " ".join(rows) != " ".join(text.split()):
            # Very long names still get their full text, even on a narrow board.
            size, rows = max(8, px // 2), text.split()
            if most == 1:
                rows = [text]
        font = _font(size, text)
        spacing = max(1, round(size * .12))
        lines = "\n".join(rows)
        bounds = draw.multiline_textbbox((0, 0), lines, font=font, spacing=spacing, align="center")
        text_w, text_h = max(1, bounds[2] - bounds[0]), max(1, bounds[3] - bounds[1])
        if text_w <= width and text_h <= height:
            draw.multiline_text((cx - (bounds[2] + bounds[0]) / 2, y + (height - bounds[3] - bounds[1]) / 2),
                                lines, font=font, spacing=spacing, align="center", fill=ink)
            return
        label = Image.new("RGBA", (text_w, text_h))
        ImageDraw.Draw(label).multiline_text((-bounds[0], -bounds[1]), lines, font=font, spacing=spacing,
                                             align="center", fill=ink)
        label.thumbnail((max(1, width), max(1, height)), Image.Resampling.LANCZOS)
        canvas.alpha_composite(label, (round(cx - label.width / 2), round(y + (height - label.height) / 2)))

    # ── text ──────────────────────────────────────────────────────────────
    @staticmethod
    def _title_rows(text, px, width, most=2):
        """(font size, lines) for a name: the largest size (down to half of px) where it wraps into `most` lines
        without cutting a word; past that, the smallest size, its last line cut to fit."""
        words = str(text).split()
        rows = []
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
