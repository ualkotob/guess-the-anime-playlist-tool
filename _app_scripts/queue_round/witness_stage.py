"""Witness board on the mpv window: the lineup of 12 portraits as large as the board allows, beside it the case file
(the witness and each question with its answer), and the guessers in a strip underneath while they cut, filled in as
they lock in (never showing what they cut).

Names stay off the portraits during the case (each is "Suspect A" and so on) unless the names setting is on. A
portrait everyone has cut rises into the spotlight with its name and anime, its theme starting; three ticks of
suspense, then the verdict: INNOCENT (it stays in the lineup, dimmed and marked) or THE TARGET, which ends the case.
At the end the target rises into the spotlight the same way, with who cut them and in which cut, and who named them.
Wrong final guesses step into the spotlight before the target; innocent portraits settle back into the lineup.
Each question and answer fills the board before shrinking into the case file. The target returns to the complete
lineup, with all characters named and marked. The strip leaves its room to the info popup during spotlights.
"""

from PIL import Image, ImageDraw

from _app_scripts.queue_round import party_lobby
from _app_scripts.queue_round.party_stage import (
    CARD_ASPECT, LABEL_INK, MUTED, RECAP_DONE, WHITE, PartyStage, _fit, _font, _grid, _mid_ink, _panel_colors,
    _smooth, _width,
)
from _app_scripts.queue_round.witness_game import CUTS, LETTERS, LINEUP, QUESTION_SECONDS


HEADER = "Witness"
INFO = "Witness Info"
TURN = "Witness Turn"
RISE = 0.5              # a portrait rising into, or settling back out of, the spotlight
QUESTION_SHRINK = 0.75  # a question shrinking into the case file
DIM = 0.62              # the lineup behind the spotlight
CLEARED_DIM = 0.55      # an innocent portrait, cleared in the spotlight
YES_GREEN = (60, 200, 90, 255)
NO_RED = (230, 60, 60, 255)
TARGET_RED = (205, 40, 40, 255)
UNANSWERED = (90, 90, 90, 255)
BLACK = (0, 0, 0, 255)
STRIP_SHARE = 0.15      # of the screen's height kept under the board: the guessers, then the info popup
FILE_SHARE = 0.32       # of the board's width for the case file
LINEUP_COLUMNS = 6     # match the desktop player page


def points_text(points):
    return f"{points} PT" if points == 1 else f"{points} PTS"


def rules_lines(view):
    cuts = view["cuts"]
    return (
        "Everyone sees a **lineup of 12** anime characters. One player, the **witness**, secretly knows which is "
        "the **target**.",
        f"The witness picks **{view['questions']} questions** about personality, one at a time, and answers **yes or "
        "no**.",
        f"After each of the first {len(cuts)} answers, **select the suspects to keep** on your own shortlist: "
        "8, then 5, then 3. Unselected suspects are ruled out. An unfinished selection keeps your previous shortlist.",
        "For example, if the witness says yes to keeping a secret, keep characters who seem trustworthy.",
        "A portrait **everyone** rules out is checked. If it's the target, the case ends early.",
        "After the final answer, **name the target** from any unconfirmed suspect. You can reconsider your own exclusions.",
    )


def scoring_lines(scoring):
    return (
        f"**Keep the target:** +{points_text(scoring['safe'])} per completed selection while the target stays in your shortlist "
        f"(up to {points_text(len(CUTS) * scoring['safe'])}).",
        f"**Naming the target:** +{points_text(scoring['named'])}.",
        "**The witness:** Points depend on the share of guessers who name the target. Late arrivals count only if they make a final guess.",
        scoring["share_tiers"] + " points.",
    )


def header_text(view):
    phase = view["phase"]
    if phase == "ask":
        return f"QUESTION {len(view['asked']) + 1} OF {view['questions']}"
    if phase == "question":
        return f"QUESTION {len(view['asked'])} OF {view['questions']}"
    if phase == "cut":
        return "SELECT SUSPECTS TO KEEP"
    if phase in ("spotlight", "verdict"):
        return "FINAL GUESS" if view.get("revealing_guesses") else "EVERYONE RULED OUT…"
    if phase == "return":
        return "INNOCENT"
    if phase == "guess":
        return "WHO DID IT?"
    if phase == "reveal":
        return "THE TARGET"
    if phase == "lineup_reveal":
        return "CASE CLOSED"
    if phase == "recap":
        return "ROUND SCORES"
    return "FINAL STANDINGS" if phase == "finished" else "WITNESS"


def info_text(view, join_url=""):
    phase = view["phase"]
    if view["paused"] and phase not in ("finished", "lobby"):
        return "PAUSED"
    missing = view["min_players"] - view["active_players"]
    need = f"NEED {missing} MORE PLAYER{'S' if missing > 1 else ''}" if missing > 0 else None
    if phase == "lobby":
        return f"JOIN: {join_url}" if join_url else need or "JOIN ON THE PLAYER PAGE"
    if phase == "waiting":
        return need or (view["status"].rstrip(".").upper() if view.get("status") else "NEXT CASE SOON")
    if phase == "ask":
        return f"{(view.get('witness') or 'THE WITNESS').upper()} IS CHOOSING A QUESTION"
    if phase == "cut":
        return f"KEEP YOUR MOST LIKELY SUSPECTS · {view['ready']}/{view['guessing']} LOCKED IN"
    if phase == "guess":
        return f"NAME THE TARGET ON THE PLAYER PAGE · {view['ready']}/{view['guessing']} LOCKED IN"
    return None     # the info popup has this space during spotlights and the reveal


class Stage(PartyStage):
    HEADER, INFO, TURN = HEADER, INFO, TURN
    CLOCKED_PHASES = ("question", "cut", "spotlight", "verdict", "return", "guess", "reveal", "lineup_reveal", "recap")
    SOUNDS = ("card_up", "tick_3", "tick_2", "tick_1", "right", "nobody", "tada")

    def header_text(self, view):
        return header_text(view)

    def info_text(self, view):
        return info_text(view, self.join_url)

    def _scene(self, view):
        spot = view.get("spotlight")
        return view["turn"], view["phase"], len(view.get("asked") or ()), spot["place"] if spot else None

    def _cover_cards(self, view):
        cards = list(view.get("lineup") or [])
        if view.get("secret"):
            cards.append(view["secret"])
        return cards + list((view.get("rules_samples") or {}).get("lineup", ()))

    # ── the lobby ─────────────────────────────────────────────────────────
    def lobby_rules(self, view):
        """How to play in three pictures: the lineup with the witness's target, a question answered, and a
        shortlist kept."""
        samples = view.get("rules_samples") or {}
        if not samples:
            return None
        scoring = view["scoring"]
        keeps, left = [], LINEUP
        for cut in view["cuts"]:
            left -= cut
            keeps.append(f"**{left}**")
        keeping = keeps[0] if len(keeps) == 1 else ", ".join(keeps[:-1]) + f" and {keeps[-1]}"
        return party_lobby.Rules(
            goal="Find the **target** in a lineup of characters, from the witness's **yes or no** answers.",
            steps=(("One player, the **witness**, secretly knows the **target**.",
                    lambda canvas, box: self._rules_lineup(canvas, box, view, samples, kept=False)),
                   (f"They answer **{view['questions']} personality questions**, **yes or no**.",
                    lambda canvas, box: self._rules_question(canvas, box, samples)),
                   (f"Shortlist {keeping}, then **name the target**.",
                    lambda canvas, box: self._rules_lineup(canvas, box, view, samples, kept=True))),
            scoring=(("pts", scoring["safe"], f"**Each shortlist** with the target on it (up to "
                                              f"{len(view['cuts'])})"),
                     ("pts", scoring["named"], "**Naming the target**"),
                     ("pts", party_lobby.quarters(scoring["witness"]), "**The witness**, by how many name the "
                                                                        "target")),
            ending=party_lobby.game_end(view))

    def _rules_lineup(self, canvas, box, view, samples, kept):
        """The small lineup: the target framed as the witness's page shows it, or one guesser's shortlist framed
        and the rest dimmed."""
        k = party_lobby.scale(self)
        lineup = samples["lineup"]
        frame = max(2, self.border) + max(3, round(self.border * 1.5))     # (as far as _frame reaches out)
        card_w, card_h, positions = _grid(len(lineup), box, CARD_ASPECT, 2 * frame + round(4 * k))
        draw = ImageDraw.Draw(canvas)
        shade = Image.new("RGBA", canvas.size)
        shade_draw = ImageDraw.Draw(shade)
        for place, (portrait, (x, y)) in enumerate(zip(lineup, positions)):
            caption = portrait["name"] if view["names"] else f"Suspect {LETTERS[place]}"
            if kept:
                self._card(canvas, x, y, card_w, card_h, card=portrait, caption=caption, wrap=2)
                if place in samples["kept"]:
                    self._frame(draw, x, y, card_w, card_h, party_lobby.PICKED)
                else:
                    shade_draw.rectangle((x, y, x + card_w - 1, y + card_h - 1), fill=(0, 0, 0, round(255 * DIM)))
            elif place == samples["target"]:
                self._frame(draw, x, y, card_w, card_h, TARGET_RED)
                self._card(canvas, x, y, card_w, card_h, card=portrait, caption=caption, plate="TARGET",
                           plate_colors=(TARGET_RED, WHITE), wrap=2)
            else:
                self._card(canvas, x, y, card_w, card_h, card=portrait, caption=caption, wrap=2)
        canvas.alpha_composite(shade)

    def _rules_question(self, canvas, box, samples):
        """The witness, then a question and its answer, as the board shows each before it goes into the case
        file."""
        x0, y0, x1, y1 = box
        k = party_lobby.scale(self)
        draw = ImageDraw.Draw(canvas)
        ink, mid = _panel_colors()[1], _mid_ink()
        width = min(x1 - x0, round(440 * k))
        for shrink in (1, .9, .8, .7, .6, .5):      # (a short box: everything shrinks together)
            label, chip = _font(round(18 * k * shrink)), _font(round(22 * k * shrink))
            px, rows = self._title_rows(samples["question"], round(30 * k * shrink), width, 3)
            line_h = round(px * 1.25)
            answer = _font(round(30 * k * shrink))
            gap = round(12 * k * shrink)
            height = round(chip.size * 1.4) + gap + len(rows) * line_h + gap + round(answer.size * 1.35)
            if height <= y1 - y0:
                break
        top = y0 + max(0, (y1 - y0 - height) // 2)
        name = party_lobby.SAMPLE_NAMES[0]
        label_w = _width(label, "THE WITNESS")
        chip_gap = round(10 * k)
        left = round((x0 + x1 - label_w - chip_gap - self._chip_width(name, chip)) / 2)
        mid_y = top + chip.size * .7
        draw.text((left, mid_y), "THE WITNESS", font=label, fill=mid, anchor="lm")
        self._name_chip(draw, round(left + label_w + chip_gap), mid_y, name, chip)
        y = top + round(chip.size * 1.4) + gap
        for line in rows:
            font = _font(px, line)
            draw.text(((x0 + x1) / 2, y + line_h / 2), line, font=font, fill=ink, anchor="mm")
            y += line_h
        self._answer_tag(draw, samples["answer"], answer, x0, y + gap, x1 - x0, center=1)

    def _chip_width(self, name, font):
        return round(_width(font, name)) + 2 * round(font.size * .45)

    def _animation(self, view, since):
        phase = view["phase"]
        rising = phase in ("spotlight", "return", "lineup_reveal") and since < RISE
        shrinking = phase == "question" and since >= QUESTION_SECONDS - QUESTION_SHRINK
        ticks = int(since) if phase == "spotlight" else -1
        recap = since if phase == "recap" else RECAP_DONE
        return (int(since * 20) if rising or shrinking else -1, ticks,
                int(recap * 15) if recap < RECAP_DONE else -1)

    def _reserved_bottom(self, view, h):
        # Kept the whole case, so the board never moves under the guessers or the info popup.
        return round(h * STRIP_SHARE) if view.get("lineup") else 0

    def _draw(self, canvas, view, area, since):
        phase = view["phase"]
        if phase == "lobby":
            self.RULES, self.SCORING = rules_lines(view), scoring_lines(view["scoring"])
            self._draw_lobby(canvas, view, area)
        elif phase in ("recap", "finished"):
            self._draw_table(canvas, view, area, since if phase == "recap" else RECAP_DONE)
        elif view.get("lineup"):
            self.frame_sound = self._sound(view, since)
            self._draw_case(canvas, view, area, since)

    @staticmethod
    def _sound(view, since):
        """Each answer turning up; three ticks of suspense in the spotlight, then the two bells for an innocent or
        the "aww" when everyone cut the target; at the end, the bright chord if anyone named the target, the "aww" if
        nobody did."""
        phase = view["phase"]
        if phase == "question":
            return "card_up", len(view["asked"])
        if phase == "spotlight":
            return f"tick_{max(1, 3 - int(since))}", int(since)
        if phase == "verdict":
            spot = view.get("spotlight") or {}
            verdict = spot.get("verdict")
            if view.get("revealing_guesses"):
                return ("tada" if verdict == "culprit" and spot.get("named_by") else "nobody"), 0
            return ("right" if verdict == "innocent" else "nobody"), 0
        return None

    # ── layout ────────────────────────────────────────────────────────────
    def _layout(self, area):
        """Two rows of six, with a full-height case file on the right."""
        x0, y0, x1, y1 = area
        gap = max(4, round((y1 - y0) * .025))
        file_w = round((x1 - x0) * FILE_SHARE)
        lx1 = x1 - file_w - 2 * gap
        width, height = lx1 - x0, y1 - y0
        columns, rows = LINEUP_COLUMNS, 2
        card_w = int(min((width - gap * (columns - 1)) / columns, (height - gap) / rows * CARD_ASPECT))
        card_h = int(card_w / CARD_ASPECT)
        grid_w, grid_h = columns * card_w + (columns - 1) * gap, rows * card_h + (rows - 1) * gap
        # The lineup and the case file stay together, centred, when the lineup is held by the board's height.
        gx = x0 + (x1 - x0 - (grid_w + 2 * gap + file_w)) // 2
        gy = y0 + (height - grid_h) // 2
        cells = [(gx + (index % columns) * (card_w + gap), gy + (index // columns) * (card_h + gap))
                 for index in range(12)]
        fx = gx + grid_w + 2 * gap
        file_box = (fx, y0, fx + file_w, y1)
        return {"cells": cells, "card_w": card_w, "card_h": card_h, "file": file_box,
                "grid": (gx, gy, gx + grid_w, gy + grid_h)}

    @staticmethod
    def _spotlight_layout(area):
        """A fixed place for a portrait to rise into: the portrait on the left of a panel, its story on the right."""
        ax0, ay0, ax1, ay1 = area
        full_h = min(ay1 - ay0, (ax1 - ax0) * .6)
        pad = round(full_h * .05)
        card_h = round(full_h - 2 * pad)
        card_w = round(card_h * CARD_ASPECT)
        text_w = round(ax1 - ax0 - card_w - 3 * pad)     # the whole board's width, so it covers the case file too
        full_w = card_w + text_w + 3 * pad
        cx, cy = (ax0 + ax1) / 2, (ay0 + ay1) / 2
        box = (round(cx - full_w / 2), round(cy - full_h / 2), round(cx + full_w / 2), round(cy + full_h / 2))
        return box, (box[0] + pad, round(cy - card_h / 2), card_w, card_h), pad

    # ── the case ──────────────────────────────────────────────────────────
    def _draw_case(self, canvas, view, area, since):
        layout = self._layout(area)
        phase = view["phase"]
        current = view.get("spotlight") if phase in ("spotlight", "verdict") else None
        returning = phase in ("return", "lineup_reveal") and since < RISE
        if returning:
            current = view.get("spotlight") or view.get("reveal")
        if phase == "reveal" and view.get("reveal"):
            current = view["reveal"]
        lift = 0.0
        if current:
            # Already up after a verdict (and a case ended in the spotlight goes straight on to the reveal).
            settled = phase in ("verdict", "reveal")
            lift = 1 - _smooth(since / RISE) if returning else 1.0 if settled else _smooth(since / RISE)
        self._draw_lineup(canvas, view, layout, current["place"] if current else None, lift)
        question_row = self._draw_case_file(canvas, view, layout["file"])
        self._draw_strip(canvas, view)
        if phase == "question" and question_row:
            self._draw_question(canvas, area, view["asked"][-1], question_row, since)
            self.hitboxes.clear()
        if not current:
            return
        box, cover, pad = self._spotlight_layout(area)
        if lift >= 1 and not returning:
            self._draw_spotlight(canvas, view, current, box, cover, pad, since)
        else:
            slot = (*layout["cells"][current["place"]], layout["card_w"], layout["card_h"])
            x, y, w, h = (round(start + (end - start) * lift) for start, end in zip(slot, cover))
            self._card(canvas, x, y, w, h, card=current, fast=True)
            self.hitboxes.insert(0, ((x, y, x + w, y + h), current))

    def _draw_lineup(self, canvas, view, layout, lifted, lift):
        draw = ImageDraw.Draw(canvas)
        w, h = layout["card_w"], layout["card_h"]
        shade = Image.new("RGBA", canvas.size)
        shade_draw = ImageDraw.Draw(shade)
        for portrait, (x, y) in zip(view["lineup"], layout["cells"]):
            if portrait["place"] == lifted:
                continue
            caption = f"{portrait['letter']} · {portrait['name']}" if portrait["name"] else portrait["title"]
            self._card(canvas, x, y, w, h, card=portrait, caption=caption, wrap=2)
            self.hitboxes.append(((x, y, x + w, y + h), portrait))
            if portrait["cleared"]:
                dim = .35 if view["phase"] == "lineup_reveal" else CLEARED_DIM
                shade_draw.rectangle((x, y, x + w - 1, y + h - 1), fill=(0, 0, 0, round(255 * dim)))
            elif lift:
                shade_draw.rectangle((x, y, x + w - 1, y + h - 1), fill=(0, 0, 0, round(255 * DIM * lift)))
        canvas.alpha_composite(shade)
        for portrait, (x, y) in zip(view["lineup"], layout["cells"]):
            target = view["phase"] == "lineup_reveal" and portrait["target"]
            if (portrait["cleared"] or target) and portrait["place"] != lifted:
                # Verdict band stays readable as the portrait settles into the lineup.
                font, text = _fit("TARGET" if target else "INNOCENT", max(10, round(w * .15)), 8, w - 2 * self.border)
                band = round(font.size * 1.5)
                mid = y + (h - round(w * .2)) // 2
                draw.rectangle((x, mid - band // 2, x + w - 1, mid + band // 2), fill=TARGET_RED if target else YES_GREEN)
                draw.text((x + w / 2, mid), text, font=font, fill=WHITE if target else BLACK, anchor="mm")
        if lift:
            veil = Image.new("RGBA", canvas.size)
            veil_draw = ImageDraw.Draw(veil)
            for portrait, (x, y) in zip(view["lineup"], layout["cells"]):
                if portrait["cleared"] and portrait["place"] != lifted:
                    veil_draw.rectangle((x, y, x + w - 1, y + h - 1), fill=(0, 0, 0, round(255 * DIM * lift * .6)))
            canvas.alpha_composite(veil)

    def _draw_case_file(self, canvas, view, box):
        """The witness, then the answered questions; reserve the current question's landing place during its reveal."""
        draw = ImageDraw.Draw(canvas)
        ink = self._panel(draw, box)
        x0, y0, x1, y1 = box
        pad = round((x1 - x0) * .06)
        left, width = x0 + pad, x1 - x0 - 2 * pad
        asked = view["asked"]
        total = view["questions"]
        for px in range(self.fs(26), 10, -1):
            label = _font(max(10, round(px * .8)))
            chip = _font(round(px * 1.1))
            number_w = round(px * 1.6)
            rows = [self._wrap(entry["text"] or "No answer in time.", px, width - number_w) for entry in asked]
            heights = [len(lines) * round(px * 1.25) + round(px * 1.9) for lines in rows]
            heights += [round(px * 1.9)] * (total - len(asked))
            needed = round(label.size * 1.5) + round(chip.size * 1.6) + round(px * .8) + sum(heights)
            if needed <= y1 - y0 - 2 * pad:
                break
        y = y0 + pad
        draw.text((left, y), "THE WITNESS", font=label, fill=LABEL_INK)
        y += round(label.size * 1.5)
        if view.get("witness"):
            self._name_chip(draw, left, y + chip.size * .62, view["witness"], chip, width=width)
        y += round(chip.size * 1.6) + round(px * .8)
        font = _font(px)
        answer_font = _font(round(px * .95))
        question_row = None
        for number in range(1, total + 1):
            draw.text((left, y), str(number), font=font, fill=_mid_ink())
            if number > len(asked):
                draw.text((left + number_w, y), "…", font=font, fill=MUTED)
                y += round(px * 1.9)
                continue
            entry = asked[number - 1]
            if view["phase"] == "question" and number == len(asked):
                height = heights[number - 1]
                question_row = ((left + number_w, y, left + width, y + height), px, answer_font.size)
                y += height
                continue
            for line in rows[number - 1]:
                draw.text((left + number_w, y), line, font=_font(px, line), fill=ink)
                y += round(px * 1.25)
            self._answer_tag(draw, entry["answer"], answer_font, left + number_w, y + round(px * .2), width - number_w)
            y += round(px * 1.9)
        return question_row

    @staticmethod
    def _answer_tag(draw, answer, font, left, top, width, center=0):
        text = {"yes": "YES", "no": "NO"}.get(answer, "NO ANSWER")
        fill = {"yes": YES_GREEN, "no": NO_RED}.get(answer, UNANSWERED)
        font, text = _fit(text, font.size, 8, width - font.size)
        tag_h = round(font.size * 1.35)
        tag_w = round(_width(font, text)) + font.size
        x = round(left + (width - tag_w) * center / 2)
        draw.rectangle((x, top, x + tag_w, top + tag_h), fill=fill)
        draw.text((x + tag_w / 2, top + tag_h / 2), text, font=font,
                  fill=BLACK if answer == "yes" else WHITE, anchor="mm")

    def _draw_question(self, canvas, area, entry, row, since):
        """Give the question the whole board, then animate its text and answer into the case file."""
        destination, file_px, file_answer_px = row
        move = _smooth((since - QUESTION_SECONDS + QUESTION_SHRINK) / QUESTION_SHRINK)
        box = tuple(round(start + (end - start) * move) for start, end in zip(area, destination))
        draw = ImageDraw.Draw(canvas)
        ink = self._panel(draw, box)
        x0, y0, x1, y1 = box
        full_w, full_h = area[2] - area[0], area[3] - area[1]
        full_pad = round(full_w * .065)
        pad = round(full_pad * (1 - move))
        left, width = x0 + pad, max(1, x1 - x0 - 2 * pad)
        text = entry["text"] or "No answer in time."
        large_px, _ = self._title_rows(text, max(12, min(self.fs(104), round(full_h * .15))), full_w - 2 * full_pad, 4)
        px = max(8, round(large_px + (file_px - large_px) * move))
        large_answer_px = min(self.fs(110), round(full_h * .16))
        answer_px = max(8, round(large_answer_px + (file_answer_px - large_answer_px) * move))
        # Leave breathing room even for a long question. As the box shrinks, keep the text and stamp inside it.
        available_h = y1 - y0 - round(full_h * .08 * (1 - move))
        for px in range(px, min(px, file_px) - 1, -1):
            rows = self._wrap(text, px, width)
            line_h = round(px * 1.25)
            gap = round(px * (.6 - .4 * move))
            height = len(rows) * line_h + gap + round(answer_px * 1.35)
            if height <= available_h:
                break
        y = y0 + round(max(0, y1 - y0 - height) * (1 - move) / 2)
        for line in rows:
            font = _font(px, line)
            x = round(left + (width - _width(font, line)) * (1 - move) / 2)
            draw.text((x, y), line, font=font, fill=ink)
            y += line_h
        self._answer_tag(draw, entry["answer"], _font(answer_px), left, y + gap, width, 1 - move)

    def _wrap(self, text, px, width, most=5):
        font = _font(px, text)
        rows, line = [], ""
        for word in str(text).split():
            trial = f"{line} {word}".strip()
            if _width(font, trial) <= width or not line:
                line = trial
            else:
                rows.append(line)
                line = word
        if line:
            rows.append(line)
        if len(rows) > most:
            rows = rows[:most - 1] + [_fit(" ".join(rows[most - 1:]), px, px, width)[1]]
        return rows

    def _draw_strip(self, canvas, view):
        """The guessers under the board while they cut or guess, each filled in once locked in."""
        if view["phase"] not in ("cut", "guess"):
            return
        draw = ImageDraw.Draw(canvas)
        ballots = [{"name": player["name"], "voted": player["done"]} for player in view["players"]]
        for name, done, rect in self._ballot_layout(ballots):
            if done:
                self._token_chip(draw, rect, name, name)
            else:
                self._draw_waiting_token(draw, rect, name)

    def _draw_spotlight(self, canvas, view, current, box, cover, pad, since):
        draw = ImageDraw.Draw(canvas)
        ink = self._panel(draw, box)
        x0, y0, x1, y1 = box
        x, y, w, h = cover
        reveal = view["phase"] == "reveal"
        self._card(canvas, x, y, w, h, card=current, thick=True)
        self.hitboxes.insert(0, ((x, y, x + w, y + h), current))
        left, right = x + w + pad, x1 - pad
        text_w = right - left
        px = min(self.fs(60), round((y1 - y0) * .1))
        small = _font(max(10, round(px * .45)))
        top = y0 + pad
        heading = "THE TARGET" if reveal else "FINAL GUESS" if view.get("revealing_guesses") else "EVERYONE RULED OUT"
        draw.text((left, top), heading, font=small, fill=_mid_ink())
        top += round(small.size * 1.7)
        size, rows = self._title_rows(current["name"], px, text_w, 2)
        for row in rows:
            draw.text((left, top), row, font=_font(size, row), fill=ink)
            top += round(size * 1.18)
        anime_px = max(10, round(px * .5))
        for row in self._wrap(current["anime"], anime_px, text_w, 2):
            draw.text((left, top), row, font=_font(anime_px, row), fill=_mid_ink())
            top += round(anime_px * 1.25)
        top += round(px * .5)
        if reveal:
            self._draw_reveal_lines(draw, view["reveal"], left, top, text_w, y1 - pad, px)
            return
        tag_font = _font(max(10, round(px * 1.1)))
        tag_h = round(tag_font.size * 1.5)
        named = current.get("named_by") or []
        if named:
            draw.text((left, top), "NAMED BY", font=small, fill=LABEL_INK)
            top += round(small.size * 1.5)
            chips = [(name, name) for name in named]
            for chip_px in range(max(10, round(px * .55)), 9, -1):
                font = _font(chip_px)
                if self._chip_rows(None, left, top, text_w, chips, font) <= y1 - pad - tag_h - round(px * .35):
                    break
            top = self._chip_rows(draw, left, top, text_w, chips, font) + round(px * .35)
        verdict = current.get("verdict")
        tag_top = round((top + y1 - pad - tag_h) / 2)    # in the middle of the room under the name
        if not verdict:
            # The suspense: dots filling in, one a second.
            dots = "•" * min(3, 1 + int(since))
            draw.text((left, tag_top + tag_h / 2), dots, font=tag_font, fill=MUTED, anchor="lm")
            return
        text = "INNOCENT" if verdict == "innocent" else "THE TARGET!"
        fill = YES_GREEN if verdict == "innocent" else TARGET_RED
        font, text = _fit(text, tag_font.size, 10, text_w - tag_font.size)
        tag_w = round(_width(font, text)) + font.size
        draw.rectangle((left, tag_top, left + tag_w, tag_top + tag_h), fill=fill)
        draw.text((left + tag_w / 2, tag_top + tag_h / 2), text, font=font,
                  fill=BLACK if verdict == "innocent" else WHITE, anchor="mm")

    def _draw_reveal_lines(self, draw, reveal, left, top, width, bottom, px):
        """Who cut the target, and in which cut; who named them."""
        small = _font(max(10, round(px * .4)))
        groups = []
        if reveal["caught"]:
            groups.append(("TARGET RULED OUT: CASE OVER", []))
        cut_by = [(entry["name"], f"{entry['name']} · Q{entry['round']}") for entry in reveal["cut_by"]]
        if cut_by and not reveal["caught"]:
            groups.append(("RULED OUT BY", cut_by))
        named = [(name, name) for name in reveal["named_by"]]
        if not reveal["caught"]:        # (a case over in the spotlight never got to the naming)
            groups.append(("NAMED BY", named) if named else ("NOBODY NAMED THEM", []))
        for chip_px in range(round(px * .55), 9, -1):
            font = _font(chip_px)
            y = top
            for heading, chips in groups:
                y += round(small.size * 1.5)
                if chips:
                    y = self._chip_rows(None, left, y, width, chips, font) + round(chip_px * .5)
            if y <= bottom:
                break
        y = top
        for heading, chips in groups:
            draw.text((left, y), heading, font=small, fill=LABEL_INK)
            y += round(small.size * 1.5)
            if chips:
                y = self._chip_rows(draw, left, y, width, chips, font) + round(chip_px * .5)

    def _chip_rows(self, draw, left, top, width, chips, font):
        """Name chips in rows, as (name, label) (only measured when draw is None); returns the y under them."""
        chip_h = round(font.size * 1.24)
        gap = round(font.size * .4)
        x, y = left, top
        for name, label in chips:
            chip_w = min(width, round(_width(font, label)) + 2 * round(font.size * .45))
            if x > left and x + chip_w > left + width:
                x, y = left, y + chip_h + gap
            if draw is not None:
                chip_w = self._name_chip(draw, x, y + chip_h / 2, name, font, label=label, width=width)
            x += chip_w + gap
        return y + chip_h

    @staticmethod
    def _title_rows(text, px, width, most=2):
        """(font size, lines) for a name: the largest size (down to half of px) where it wraps into `most` lines
        without cutting a word; past that, the smallest size, its last line cut to fit."""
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
