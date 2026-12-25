"""Imposter board on the mpv window: the 15-anime grid (3 rows of 5) in the middle, each player's clue at either side.

Clues come up one at a time in the middle, then settle beside the grid. Votes fly
from each voter to the player they picked; the most-voted player is called out,
and after a pause, whether they're the Imposter. The answer lights up the secret
anime (and a caught Imposter's guess).
"""

from PIL import Image, ImageDraw

from _app_scripts.queue_round import party_lobby
from _app_scripts.queue_round.imposter_game import CLUE_STEP, GUESS_REVEAL_SECONDS
from _app_scripts.queue_round.party_game import TOKEN_MOVE_TIME, TOKEN_WAIT, token_flight, token_step
from _app_scripts.queue_round.party_stage import (
    CARD_ASPECT, RECAP_DONE, WHITE, GridStage, _fit, _font, _mid_ink, _smooth,
)


HEADER = "Imposter"
INFO = "Imposter Info"
TURN = "Imposter Turn"
ZOOM_IN = 0.3             # a clue growing into the spotlight
ANSWER_PANEL = 3.0        # seconds the answer's result covers the grid before stepping aside
GUESS_PANEL = 4.0         # ...and a caught Imposter's last chance, before the grid comes back for the guess
SETTLE = 0.45             # ...and moving to its player's place, at the end of its turn
SECRET_GREEN = (60, 200, 90, 255)
WRONG_RED = (230, 60, 60, 255)
IMPOSTER_RED = (230, 60, 60, 255)
RULES = (
    "Everyone sees a grid of **15 anime** that share a theme.",
    "You're shown the **secret anime**, unless you're the **Imposter**. Keep it to yourself!",
    "Everyone writes a **one-word clue** for it. The Imposter has to bluff.",
    "Then **vote** for who you think the Imposter is. A caught Imposter gets one guess at the anime.",
)


def points_text(points):
    return f"{points} PT" if points == 1 else f"{points} PTS"


def scoring_lines(scoring):
    return (
        f"**Vote for the Imposter:** +{points_text(scoring['found'])}.",
        f"**Catch them:** +{points_text(scoring['caught'])} for every innocent, unless they guess the anime.",
        f"**Imposter:** +{points_text(scoring['escaped'])} for getting away, +{points_text(scoring['unseen'])} "
        f"with no votes, +{points_text(scoring['guessed'])} for a right last guess.",
    )


def header_text(view):
    phase = view["phase"]
    if phase == "lobby":
        return "IMPOSTER"
    # The theme stays at the top all round, so the board never shifts under a longer header.
    if phase in ("clue", "reveal", "vote", "verdict", "guess", "guess_build", "guess_reveal", "answer") and view.get("theme"):
        return view["theme"].upper()
    if phase == "recap":
        return "ROUND SCORES"
    return "FINAL STANDINGS" if phase == "finished" else "IMPOSTER"


def info_text(view, join_url=""):
    if view["paused"] and view["phase"] not in ("finished", "lobby"):
        return "PAUSED"
    phase = view["phase"]
    missing = view["min_players"] - view["active_players"]
    need = f"NEED {missing} MORE PLAYER{'S' if missing > 1 else ''}" if missing > 0 else None
    total = len(view.get("players") or [])
    if phase == "lobby":
        return f"JOIN: {join_url}" if join_url else need or "JOIN ON THE PLAYER PAGE"
    if phase == "waiting":
        return need or (view["status"].rstrip(".").upper() if view.get("status") else "NEXT ROUND SOON")
    if phase == "clue":
        return f"{view['clued']}/{total} CLUES IN"
    if phase == "vote":
        return f"{view['voted']}/{total} VOTED"
    if phase == "guess":
        return f"LAST GUESS: {view.get('imposter') or 'THE IMPOSTER'}"
    if phase in ("guess_build", "guess_reveal"):
        return "THE IMPOSTER'S GUESS"
    return None     # the info popup has this space at the answer


class Stage(GridStage):
    HEADER, INFO, TURN = HEADER, INFO, TURN
    RULES = RULES
    SOUNDS = ("clue", "accuse", "caught", "cleared", "sneaky", "ban")
    CLOCKED_PHASES = ("guess_build", "guess_reveal")

    def header_text(self, view):
        return header_text(view)

    def info_text(self, view):
        return info_text(view, self.join_url)

    def _scene(self, view):
        return view["turn"], view["phase"], view.get("verdict_stage"), view.get("spotlight"), view.get("accused")

    def _cover_cards(self, view):
        return list(view.get("grid") or []) + list((view.get("rules_samples") or {}).get("grid", ()))

    def _animation(self, view, since):
        phase, stage = view["phase"], view.get("verdict_stage")
        # A message growing in over the grid only shows its words once it's most of the way there.
        zooming = since < ZOOM_IN and ((phase == "verdict" and stage == "accuse") or phase in ("guess", "guess_build"))
        moving = (zooming or phase == "reveal" and (since < ZOOM_IN or since > CLUE_STEP - SETTLE)
                  or (phase == "verdict" and stage == "tokens" and since < self.tokens_end)
                  or (phase == "guess_reveal" and (since < SETTLE or since > GUESS_REVEAL_SECONDS - SETTLE)))
        recap = since if phase == "recap" else RECAP_DONE
        return (int(since * 20) if moving else -1, int(recap * 15) if recap < RECAP_DONE else -1,
                phase == "answer" and since >= ANSWER_PANEL, phase == "guess" and since >= GUESS_PANEL)

    def _draw(self, canvas, view, area, since):
        phase = view["phase"]
        if phase == "lobby":
            self.RULES = RULES + (("Tied players are revealed in **random order** until the Imposter is found or all are cleared."
                                  if view.get("tie_accuses_imposter", True) else "A tie for most votes accuses nobody."),)
            self.SCORING = scoring_lines(view["scoring"])
            self._draw_lobby(canvas, view, area)
        elif phase in ("recap", "finished"):
            self._draw_table(canvas, view, area, since if phase == "recap" else RECAP_DONE)
        elif view.get("grid"):
            self._draw_round(canvas, view, area, since)

    # ── the lobby ─────────────────────────────────────────────────────────
    def lobby_rules(self, view):
        """How to play in three pictures: a corner of the grid with the secret picked out, everyone's clue (the
        Imposter's a bluff), and the vote catching them."""
        samples = view.get("rules_samples") or {}
        if not samples:
            return None
        scoring = view["scoring"]
        return party_lobby.Rules(
            goal="Find the **Imposter** from everyone's clues. If it's you, **blend in**.",
            steps=(("Everyone but the **Imposter** knows **the secret anime**, out of **15** with a theme.",
                    lambda canvas, box: self._rules_grid(canvas, box, samples)),
                   ("Everyone writes a **one-word clue** for the secret. The Imposter has to **bluff**.",
                    lambda canvas, box: self._rules_slots(canvas, box, samples["clues"], voted=False)),
                   ("Then **vote** for the Imposter. Caught, they get **one guess** at the secret anime.",
                    lambda canvas, box: self._rules_slots(canvas, box, samples["clues"], voted=True))),
            scoring=(("pts", scoring["found"], "**Voting** for the Imposter"),
                     ("pts", scoring["caught"], "**Every innocent**, if the Imposter's caught and guesses wrong"),
                     ("pts", scoring["escaped"], f"**The Imposter**, getting away: +{scoring['unseen']} with no votes"),
                     ("pts", scoring["guessed"], "**A caught Imposter** who guesses the secret anime")),
            ending=party_lobby.game_end(view))

    def _rules_grid(self, canvas, box, samples):
        """The theme over a row of its anime, the secret framed."""
        x0, y0, x1, y1 = box
        k = party_lobby.scale(self)
        draw = ImageDraw.Draw(canvas)
        font, theme = _fit(samples["theme"].upper(), 22 * k, 10, x1 - x0)
        draw.text(((x0 + x1) / 2, y0 + font.size * .6), theme, font=font, fill=_mid_ink(), anchor="mm")
        top = y0 + round(font.size * 1.5)
        count, gap = len(samples["grid"]), round(10 * k)
        w = min(round((y1 - top) * CARD_ASPECT), (x1 - x0 - (count - 1) * gap) // count)
        h = round(w / CARD_ASPECT)
        left = round((x0 + x1 - count * w - (count - 1) * gap) / 2)
        top += (y1 - top - h) // 2
        for index, card in enumerate(samples["grid"]):
            x = left + index * (w + gap)
            if card["id"] == samples["secret"]:
                self._frame(draw, x, top, w, h, SECRET_GREEN)
            self._card(canvas, x, top, w, h, card=card, caption=card["title"], wrap=2,
                       thick=card["id"] == samples["secret"])

    def _rules_slots(self, canvas, box, clues, voted):
        """Three players' places side by side with their clues, the last one the Imposter's; voted, two votes on
        them and one on another, and the Imposter caught in red."""
        x0, y0, x1, y1 = box
        k = party_lobby.scale(self)
        names = party_lobby.SAMPLE_NAMES[:3]
        gap = round(10 * k)
        width = (x1 - x0 - 2 * gap) // 3
        height = min(y1 - y0, round(100 * k))
        top = round(y0 + (y1 - y0 - height) / 2)
        rects = {name: (x0 + index * (width + gap), top, x0 + index * (width + gap) + width, top + height)
                 for index, name in enumerate(names)}
        votes = [(names[0], names[2]), (names[1], names[2]), (names[2], names[1])] if voted else []
        received = {name: sum(suspect == name for _voter, suspect in votes) for name in names}
        view = {"phase": "reveal"}
        for name, clue in zip(names, clues):
            caught = voted and name == names[2]
            self._slot(canvas, view, {"name": name, "clue": clue, "clued": True, "voted": False}, rects[name],
                       highlight=IMPOSTER_RED if caught else None, marks=received[name])
            if not caught:      # the places stand out from the step's panel they're on
                ImageDraw.Draw(canvas).rectangle(rects[name], outline=(*_mid_ink()[:3], 255),
                                                 width=max(1, self.border // 2))
        draw = ImageDraw.Draw(canvas)
        landed = {}
        for voter, suspect in votes:
            index = landed[suspect] = landed.get(suspect, -1) + 1
            self._token_chip(draw, self._token_spot(rects[suspect], index), voter, voter[:1])

    # ── pieces ────────────────────────────────────────────────────────────
    def _draw_grid(self, canvas, view, layout, dim=0.0):
        draw = ImageDraw.Draw(canvas)
        w, h = layout["card_w"], layout["card_h"]
        secret, guess = view.get("secret"), view.get("guess")
        answer = view["phase"] in ("answer",)
        for card, (x, y) in zip(view["grid"], layout["cells"]):
            if answer and card["id"] == secret:
                self._frame(draw, x, y, w, h, SECRET_GREEN)
            elif answer and card["id"] == guess:
                self._frame(draw, x, y, w, h, WRONG_RED)
            self._card(canvas, x, y, w, h, card=card, caption=card["title"], wrap=2,
                       thick=answer and card["id"] == secret)
            self.hitboxes.append(((x, y, x + w, y + h), card))
        shade = dim or (.55 if answer else 0)
        if shade:       # the rest steps back: for the spotlight, or around the answer
            layer = Image.new("RGBA", canvas.size)
            layer_draw = ImageDraw.Draw(layer)
            for card, (x, y) in zip(view["grid"], layout["cells"]):
                if answer and card["id"] in (secret, guess):
                    continue
                layer_draw.rectangle((x, y, x + w - 1, y + h - 1), fill=(0, 0, 0, round(255 * shade)))
            canvas.alpha_composite(layer)

    def _slot(self, canvas, view, player, rect, show_word=True, highlight=None, marks=0):
        """A player's place: their name on their colours, and their clue once it's out. marks: how many
        tokens (votes, or the voted tick) sit at its top right, so the name leaves them room."""
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = rect
        ink = self._panel(draw, rect)
        if highlight:
            draw.rectangle(rect, outline=highlight, width=max(3, self.border * 2))
        height = y1 - y0
        pad = max(4, round(height * .1))
        chip_font = _font(max(10, min(height * .2, self.fs(22))))
        size = max(10, round(height * .2))
        room = min(marks, max(1, round((x1 - x0) * .45) // (size + 3))) * (size + 3)
        self._name_chip(draw, x0 + pad, y0 + pad + chip_font.size * .62, player["name"], chip_font,
                        width=max(size * 2, x1 - x0 - 2 * pad - room))
        phase = view["phase"]
        word_top = y0 + pad + chip_font.size * 1.4
        mid = (word_top + y1 - pad) / 2
        if player.get("clue") and show_word:
            font, text = _fit(player["clue"], min(height * .42, self.fs(52)), 10, x1 - x0 - 2 * pad)
            draw.text((x0 + pad, mid), text, font=font, fill=ink, anchor="lm")
        elif phase == "clue":
            text, fill = ("READY", ink) if player["clued"] else ("writing…", _mid_ink())
            draw.text((x0 + pad, mid), text, font=_font(min(height * .26, self.fs(30))), fill=fill, anchor="lm")
        elif phase in ("reveal", "vote", "verdict", "guess", "guess_build", "guess_reveal", "answer") and not player["clued"]:
            draw.text((x0 + pad, mid), "no clue", font=_font(min(height * .26, self.fs(30))), fill=_mid_ink(),
                      anchor="lm")
        if phase == "vote" and player["voted"]:      # who's voted, not who for
            self._tick(draw, x1 - pad - size, y0 + pad, size)

    def _token_spot(self, rect, index):
        """Where the index-th vote for a player sits: small squares along the top of their slot, right of the
        name, so they don't cover the clue."""
        x0, y0, x1, y1 = rect
        size = max(10, round((y1 - y0) * .2))
        pad = max(4, round((y1 - y0) * .1))
        per_row = max(1, round((x1 - x0) * .45) // (size + 3))
        row, column = divmod(index, per_row)
        right = x1 - pad - column * (size + 3)
        top = y0 + pad + row * (size + 3)
        return right - size, top, right, top + size

    def _voter_spot(self, rect):
        x0, y0, x1, y1 = rect
        size = max(10, round((y1 - y0) * .24))
        pad = max(4, round((y1 - y0) * .1))
        return x1 - pad - size, y0 + pad, x1 - pad, y0 + pad + size

    # ── the round ─────────────────────────────────────────────────────────
    def _draw_round(self, canvas, view, area, since):
        layout = self._layout(view, area)
        phase, stage = view["phase"], view.get("verdict_stage")
        players, slots = view["players"], layout["slots"]
        spotlight = view.get("spotlight")
        last_chance = phase == "guess" and since < GUESS_PANEL
        dim = .6 if phase in ("reveal", "guess_build", "guess_reveal") or (phase == "verdict" and stage in ("accuse", "verdict", "escape")) or last_chance else 0
        self._draw_grid(canvas, view, layout, dim)
        imposter = view.get("imposter")
        settle_at = CLUE_STEP - SETTLE
        received = {}
        for vote in view.get("votes") or []:
            received[vote["suspect"]] = received.get(vote["suspect"], 0) + 1
        for player, rect in zip(players, slots):
            show = not (phase == "reveal" and player["name"] == spotlight)
            highlight = IMPOSTER_RED if imposter and player["name"] == imposter else None
            if player["name"] in view.get("cleared", ()):
                highlight = SECRET_GREEN
            marks = received.get(player["name"], 0) or (1 if phase == "vote" and player["voted"] else 0)
            self._slot(canvas, view, player, rect, show_word=show, highlight=highlight, marks=marks)
        if phase == "reveal" and spotlight:
            player = next((p for p in players if p["name"] == spotlight), None)
            if player is not None:
                self.frame_sound = ("clue", 0)      # each clue is its own scene
                if since < settle_at:
                    self._center_panel(canvas, view, layout, [("chip", spotlight), (player["clue"] or "", None, 1.6)],
                                       appear=since / ZOOM_IN)
                else:       # into its slot
                    move = _smooth((since - settle_at) / SETTLE)
                    rect = slots[players.index(player)]
                    gx0, gy0, gx1, gy1 = layout["grid"]
                    cx, cy = (gx0 + gx1) / 2, (gy0 + gy1) / 2
                    tx, ty = (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2
                    font, text = _fit(player["clue"] or "", self.fs(64) * (1.6 - .9 * move), 10, gx1 - gx0)
                    draw = ImageDraw.Draw(canvas)
                    draw.text((cx + (tx - cx) * move, cy + (ty - cy) * move), text, font=font, fill=WHITE, anchor="mm",
                              stroke_width=max(1, self.border // 2), stroke_fill=(0, 0, 0, 255))
        if phase in ("verdict", "guess", "guess_build", "guess_reveal", "answer"):
            self._draw_votes(canvas, view, layout, since if phase == "verdict" and stage == "tokens" else None)
        quiet = _mid_ink()      # the smaller lines under a message
        if phase == "verdict" and stage in ("accuse", "verdict", "escape"):
            accused, imposter_name = view.get("accused"), view.get("imposter")
            # A drum roll under "NAME is…", then the verdict: caught, the wrong player, or nobody accused at all.
            self.frame_sound = ("accuse" if stage == "accuse" else "caught" if view.get("caught")
                                else "cleared" if accused else "sneaky", 0)
            if stage == "accuse":
                lines = ([("chip", accused), ("is…", None, 1)] if accused
                         else [("THE VOTE IS TIED" if view.get("votes") else "NO VOTES", None, 1),
                               ("Nobody is accused", quiet, .6)])
            elif accused:
                if view.get("caught"):
                    lines = [("chip", accused), ("…the Imposter!", IMPOSTER_RED, 1.1)]
                else:
                    lines = [("chip", accused), ("…is innocent!", SECRET_GREEN, 1)]
                    if imposter_name:
                        lines.append((f"The Imposter was {imposter_name}", quiet, .6))
            else:
                lines = [("chip", imposter_name or "?"), ("was the Imposter", IMPOSTER_RED, 1),
                         ("…and got away with it", quiet, .6)]
                if stage == "escape":
                    lines.append(("Every tied suspect was innocent", quiet, .55))
            if view.get("accused_tied") and accused:
                lines.append(("Tied for the most votes", quiet, .55))
            self._center_panel(canvas, view, layout, lines, appear=since / ZOOM_IN if stage == "accuse" else 1)
        if last_chance:     # what's happening, then the grid back for everyone to guess along
            points = (view.get("scoring") or {}).get("guessed")
            self._center_panel(canvas, view, layout, [
                ("chip", view.get("imposter") or "?"), ("gets one last guess!", None, 1),
                ("Pick the anime on the player page" + (f" · +{points_text(points)} if right" if points else ""),
                 quiet, .55)], appear=since / ZOOM_IN)
        if phase == "guess_build":
            self.frame_sound = ("accuse", 0)
            self._center_panel(canvas, view, layout, [("chip", imposter or "?"), ("picked…", None, 1)],
                               appear=since / ZOOM_IN)
        elif phase == "guess_reveal":
            self.frame_sound = ("clue", 0)
            self._draw_guess(canvas, view, layout, since)
        if phase == "answer" and since < ANSWER_PANEL:      # how it went, then the grid with the answer lit up
            secret = next((card for card in view["grid"] if card["id"] == view.get("secret")), None)
            outcome = {"guessed": ("guessed it!", None), "caught": ("guessed wrong" if view.get("guess") else "didn't guess", None),
                       "escaped": ("got away", IMPOSTER_RED), "unseen": ("got away without a vote", IMPOSTER_RED)}
            text, color = outcome.get(view.get("outcome"), ("", None))
            # Resolve the last guess from the Imposter's perspective: the sly escape or a missed answer.
            # Getting away before the guess already had its sound at the verdict.
            self.frame_sound = {"guessed": ("sneaky", 0), "caught": ("ban", 0)}.get(view.get("outcome"))
            self._center_panel(canvas, view, layout, [("chip", view.get("imposter") or "?"), (text, color, 1),
                                                       (f"It was {secret['title']}" if secret else "", quiet, .55)])

    def _draw_guess(self, canvas, view, layout, since):
        """Grow the chosen card into the spotlight, hold it, and return it to the grid before the answer."""
        index = next((index for index, card in enumerate(view["grid"]) if card["id"] == view.get("guess")), None)
        if index is None:
            return
        card = view["grid"][index]
        x, y = layout["cells"][index]
        w, h = layout["card_w"], layout["card_h"]
        gx0, gy0, gx1, gy1 = layout["grid"]
        grow = _smooth(min(since, GUESS_REVEAL_SECONDS - since) / SETTLE)
        scale = min((gx1 - gx0) * .75 / w, (gy1 - gy0) * .92 / h)
        target_w, target_h = w * scale, h * scale
        width, height = round(w + (target_w - w) * grow), round(h + (target_h - h) * grow)
        left = round(x + ((gx0 + gx1 - target_w) / 2 - x) * grow)
        top = round(y + ((gy0 + gy1 - target_h) / 2 - y) * grow)
        self._frame(ImageDraw.Draw(canvas), left, top, width, height, WHITE)
        self._card(canvas, left, top, width, height, card=card, caption=card["title"], fast=0 < grow < 1, wrap=3)
        self.hitboxes.insert(0, ((left, top, left + width, top + height), card))

    def _draw_votes(self, canvas, view, layout, since):
        """Each vote as a token in the voter's colours on the player they voted for; flying there first."""
        players, slots = view["players"], layout["slots"]
        rect_of = {player["name"]: rect for player, rect in zip(players, slots)}
        votes = [vote for vote in view.get("votes") or [] if vote["voter"] in rect_of and vote["suspect"] in rect_of]
        landed = {}
        targets = []
        for vote in votes:
            index = landed.get(vote["suspect"], 0)
            landed[vote["suspect"]] = index + 1
            targets.append((vote["voter"], self._voter_spot(rect_of[vote["voter"]]),
                            self._token_spot(rect_of[vote["suspect"]], index)))
        draw = ImageDraw.Draw(canvas)
        if since is None:
            self.tokens_end = 0.0
            for voter, _start, end in targets:
                self._token_chip(draw, end, voter, voter[:1])
            return
        self.tokens_end = token_flight(len(targets))
        step = token_step(len(targets))
        for index, (voter, start, end) in enumerate(targets):
            move = _smooth((since - TOKEN_WAIT - index * step) / TOKEN_MOVE_TIME)
            rect = tuple(a + (b - a) * move for a, b in zip(start, end))
            self._token_chip(draw, rect, voter, voter[:1])
