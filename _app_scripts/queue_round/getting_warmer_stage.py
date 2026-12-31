"""Getting Warmer board on the mpv window: the clues on the left, what's been guessed on the right.

The latest clue is the big thing on the screen: a comparison beside the cover of its reference anime, or a tag
sentence across the panel, with its highlighted part (the anime's title, or the tag's words). Earlier clues stay
underneath in the same panel, newest first. The difficulty is on the latest clue's label, and the title hint, once
it's up, takes the header, as in Fan Art. Every guess enters at the top of the right-hand list with who made
it and whether a clue has used it. New entries push the previous ones down. A new clue pops in with a sound, and
the guess it uses lights up in the list if it is visible.

At the end, who got it comes first, then the secret card turns over, with where the points came from and all the
clues beside it. The bottom of the screen is kept for the anime's info popup then.
"""

import math
import re

from PIL import Image, ImageDraw

from _app_scripts.playback import osd_text
from _app_scripts.queue_round import party_lobby
from _app_scripts.queue_round.fan_art_stage import spaced
from _app_scripts.queue_round.getting_warmer_game import HINT_BLANKS, HINT_LETTER, REVEAL_AT
from _app_scripts.queue_round.party_stage import (
    CARD_ASPECT, IMAGE_ASPECT, RECAP_DONE, PartyStage, _drawable, _fit, _font, _mid_ink, _need_more, _panel_colors,
    _smooth, _width,
)


HEADER = "Getting Warmer"
INFO = "Getting Warmer Info"
TURN = "Getting Warmer Turn"
STRIP_SHARE = 0.17          # of the screen's height kept under the answer, for the info popup
CLUES_SHARE = 0.63          # the clues' part of the board's width; the guesses have the rest
HERO_SHARE = 0.46           # the latest clue's part of the clues' height
CLUE_IN = 0.4               # seconds a new clue takes to pop in...
CLUE_LIT = 1.6              # ...and it stays framed, with the guess it uses, for this long
GUESS_IN = 0.35             # seconds a new guess takes to slide in
FLIP = 0.5                  # seconds the secret card takes to turn over, around REVEAL_AT
POINTS_AT = REVEAL_AT + .5  # when the points start coming in...
POINTS_STEP = 0.3           # ...one line after another
CARD_IN, CARD_STEP = 0.35, 0.12     # the face-down cards rising in while the Clue Giver chooses
FRAMES = 30


def points_text(points):
    return f"{points} PT" if points == 1 else f"{points} PTS"


def rules_lines(view):
    lines = [
        "Each round, one player is the **Clue Giver**: they secretly choose one of three anime, **easy, medium or "
        "hard**. Everyone sees which.",
        ("**Their team guesses** as often as they like, searching for anime by name; the other teams watch. Any season "
         "or spin-off of the right show counts." if view.get("team_play") else
         "Everyone else **guesses as often as they like**, searching for anime by name. Any season or spin-off of the "
         "right show counts."),
        "Clues say what it **is or has** (“It's set in the past.”), or **compare it with a guess** (“It reminds me "
        "of K-On!”). The first one comes before guessing opens.",
        "From **half time**, rarer and more telling clues can come up.",
    ]
    if view.get("hints"):
        lines.append(f"With **{HINT_BLANKS} seconds left** the title shows as blanks, and its first letter with "
                     f"{HINT_LETTER} left.")
    if view.get("team_play"):
        lines.append("The **first right guess** ends the round. Clue Givers go **team by team**, and every team gets "
                     "the same number of turns.")
        lines.append("A team of one has nobody to guess for them, so **every team** can guess their clues.")
    else:
        lines.append("The **first right guess** ends the round, and the next player gives the clues.")
    return tuple(lines)


def _choice_text(levels):
    """What the Clue Giver chooses from: the difficulties the playlist (or its difficulty mode) has."""
    names = [name for name in ("easy", "medium", "hard") if name in levels]
    if len(names) == 1:
        return f"one of three **{names[0]}** anime."
    return f"{'an' if names[0] == 'easy' else 'a'} **{', '.join(names[:-1])} or {names[-1]}** anime. Harder scores more."


def team_guessing(view):
    """Who guesses this turn, in team play: '' otherwise."""
    if not (view.get("team_play") and view.get("turn_team")):
        return ""
    return "EVERY TEAM GUESSES" if view.get("open_turn") else f"{view['turn_team']} GUESSES".upper()


def scoring_lines(view):
    scoring = view["scoring"]
    band, solver = scoring["band"], scoring["solver"]
    _easy, solver_medium, solver_hard = scoring["solver_bonus"]
    _easy, giver_medium, giver_hard = scoring["giver_bonus"]
    hinted = " Once the title hints show, it's +1." if scoring.get("hint_floor") else ""
    return (f"**Right guess:** +{points_text(solver)} in the first {band} seconds, then 1 less every {band} seconds."
            f"{hinted} The guesser and the Clue Giver both score it.",
            f"**Medium or hard anime:** the guesser +{solver_medium} / +{solver_hard}, the Clue Giver "
            f"+{giver_medium} / +{giver_hard} on top.",
            f"**Most guesses used in clues:** +{points_text(scoring['helper'])}, if someone gets it. Each guess "
            "counts once, and ties all score.")


def header_text(view):
    if view["phase"] == "guess" and view.get("hint"):
        return spaced(view["hint"])
    return {"pick": "CHOOSING AN ANIME", "prepare": "PREPARING THE FIRST CLUE", "guess": "GUESS THE ANIME",
            "result": "THE ANSWER", "recap": "ROUND SCORES", "finished": "FINAL STANDINGS"}.get(view["phase"],
                                                                                              "GETTING WARMER")


def info_text(view, join_url=""):
    if view["paused"] and view["phase"] not in ("finished", "lobby"):
        return "PAUSED"
    phase = view["phase"]
    if phase == "lobby":
        return f"JOIN: {join_url}" if join_url else _need_more(view) or "JOIN ON THE PLAYER PAGE"
    if phase == "waiting":
        return _need_more(view) or (view["status"].rstrip(".").upper() if view.get("status") else "NEXT ROUND SOON")
    team = f" · {team_guessing(view)}" if team_guessing(view) else ""
    if phase == "pick":
        return f"{view['giver'] or 'THE CLUE GIVER'} IS CHOOSING A SECRET ANIME".upper() + team
    if phase == "prepare":
        return f"{view['giver'] or 'THE CLUE GIVER'} IS PREPARING THE FIRST CLUE".upper() + team
    return None     # the reference or answer info popup has this space


def _lay_out(clue, px, width, bold):
    """Wrap a clue at this size: (lines of [(word, is it the title)], stem font, title font, space), or None if a word
    is too wide."""
    stem_font = osd_text._get_ass_font(max(8, int(px)), bold=bold)
    title = _drawable(clue["title"])
    title_font = _font(px, title)
    # "a", "an" and "the" go with the word after them, so a line never ends on a highlighted "a".
    marked = re.sub(r"\b(a|an|the) (?=\S)", "\\1\u00a0", title, flags=re.IGNORECASE)
    words = ([(word, False) for word in clue["text"].split()]
             + [(word.replace("\u00a0", " "), True) for word in marked.split(" ") if word]
             + [(word, False) for word in (clue.get("after") or "").split()])
    space = _width(stem_font, " ") * 1.15
    lines, line, used = [], [], 0
    for word, is_title in words:
        size = _width(title_font if is_title else stem_font, word)
        if size + px * .3 > width:
            return None
        if line and used + space + size + px * .3 > width:
            lines.append(line)
            line, used = [], 0
        used += (space if line else 0) + size
        line.append((word, is_title))
    return lines + [line], stem_font, title_font, space


def fit_clue(clue, box_w, box_h, most, least, bold=True, rows=99):
    """The largest size (most to least px) the clue fits the box at, as (px, its _lay_out). At the smallest, a title
    that still doesn't fit is cut short."""
    most, least = int(most), int(least)
    for px in range(most, least - 1, -1):
        laid = _lay_out(clue, px, box_w, bold)
        if laid and len(laid[0]) <= rows and len(laid[0]) * px * 1.3 <= box_h:
            return px, laid
    title = _drawable(clue["title"])
    while len(title) > 1:
        title = title[:-1]
        laid = _lay_out({**clue, "title": title.rstrip() + "…"}, least, box_w, bold)
        if laid and len(laid[0]) <= rows and len(laid[0]) * least * 1.3 <= box_h:
            break
    return least, laid or ([[("…", True)]], _font(least), _font(least), least * .3)


def draw_clue(draw, x, y, px, laid, ink, end, band=None, center_width=None):
    """Draw a laid-out clue, optionally centering each line in the given width."""
    lines, stem_font, title_font, space = laid
    for index, line in enumerate(lines):
        left, mid = x, y + (index + .5) * px * 1.3
        suffix = end if index == len(lines) - 1 else ""
        suffix_gap = px * .16 if band and line and line[-1][1] else 0      # (clear of a highlighted title's band)
        if center_width is not None:
            line_width = sum(_width(title_font if is_title else stem_font, word) for word, is_title in line)
            line_width += space * (len(line) - 1)
            if suffix:
                line_width += suffix_gap + _width(stem_font, suffix)
            left += (center_width - line_width) / 2
        marked = [place for place, (_word, is_title) in enumerate(line) if is_title]
        if band and marked:
            first, last = marked[0], marked[-1]
            before = sum(_width(stem_font, word) + space for word, _ in line[:first])
            size = sum(_width(title_font, word) for word, _ in line[first:last + 1]) + space * (last - first)
            draw.rectangle((round(left + before - px * .12), round(mid - px * .6), round(left + before + size + px * .12),
                            round(mid + px * .6)), fill=band[0])
        for word, is_title in line:
            font = title_font if is_title else stem_font
            draw.text((left, mid), word, font=font, fill=band[1] if band and is_title else ink, anchor="lm")
            left += _width(font, word) + space
        if suffix:
            draw.text((left - space + suffix_gap, mid), suffix, font=stem_font, fill=ink, anchor="lm")


def stacked_rows(count, room, min_height, max_height, added=0, progress=1.0):
    """Positions for a newest-first list as rows enter at its top and the older ones slide down."""
    capacity = max(1, int(room // min_height))
    visible = min(count, capacity)
    if not visible or room <= 0:
        return 0, []
    previous = max(1, min(count - added, capacity))
    settled_height = min(max_height, room / visible)
    previous_height = min(max_height, room / previous)
    height = previous_height + (settled_height - previous_height) * progress
    offset = added * height * (1 - progress)
    limit = min(count, visible + added) if progress < 1 else visible
    positions = [(index, index * height - offset) for index in range(limit)]
    return height, [(index, y) for index, y in positions if y + height > 0 and y < room]


class Stage(PartyStage):
    HEADER, INFO, TURN = HEADER, INFO, TURN
    CLOCKED_PHASES = ("result",)
    SOUNDS = ("clue", "hint", "got_it_1", "tada", "nobody")

    def __init__(self, player):
        super().__init__(player)
        self.now = 0.0
        self.seen = None        # (turn, clues, guesses) as last drawn...
        self.clue_at = self.guess_at = -99.0    # ...and when the latest of each came in
        self.clues_added = self.guesses_added = 0
        self.heard = None       # (turn, clues, hint, cue): what this turn's sounds have covered so far

    def render(self, view, now, revision):
        self.now = now
        turn, clues, up = view["turn"], len(view.get("clues") or ()), len(view.get("references") or ())
        if view["phase"] == "guess":
            if self.seen is None or self.seen[0] != turn:       # the round opens with its first clue
                self.seen = (turn, 0, 0)
                self.clue_at = self.guess_at = -99.0
                self.clues_added = self.guesses_added = 0
            if clues > self.seen[1]:
                self.clues_added = clues - self.seen[1]
                self.clue_at = now
            if up > self.seen[2]:
                self.guesses_added = up - self.seen[2]
                self.guess_at = now
            self.seen = (turn, clues, up)
        super().render(view, now, revision)

    def _latest_sound(self, view):
        """The turn's latest sound while guessing: each clue, or the title hint showing or gaining its letter. It
        stays the cue until the next one, so the board repainting doesn't play it again."""
        turn, clues, hint = view["turn"], len(view["clues"]), view.get("hint")
        if self.heard is None or self.heard[0] != turn:
            self.heard = (turn, 0, None, None)
        _turn, heard_clues, heard_hint, cue = self.heard
        if clues > heard_clues:
            cue = ("clue", clues)
        elif hint and hint != heard_hint:
            cue = ("hint", hint)
        self.heard = (turn, clues, hint, cue)
        return cue

    def header_text(self, view):
        return header_text(view)

    def info_text(self, view):
        return info_text(view, self.join_url)

    def _cover_cards(self, view):
        cards = list(view.get("references") or ()) if view["phase"] in ("guess", "result") else []
        samples = view.get("rules_samples") or {}
        cards += [samples["answer"], samples["guess"]] if samples else []
        return cards + ([view["card"]] if view.get("card") and view["phase"] == "result" else [])

    def _reserved_bottom(self, view, h):
        return round(h * STRIP_SHARE) if view["phase"] in ("guess", "result") else 0

    def _animation(self, view, since):
        phase = view["phase"]
        if phase == "recap":
            return int(since * 15) if since < RECAP_DONE else -1
        if phase in ("pick", "prepare"):
            return int(min(since, CARD_IN + 3 * CARD_STEP) * FRAMES)
        if phase == "guess":
            clue, guess = self.now - self.clue_at, self.now - self.guess_at
            return (int(min(clue, CLUE_IN) * FRAMES), clue < CLUE_LIT, int(min(guess, GUESS_IN) * FRAMES))
        if phase == "result":
            return int(min(since, POINTS_AT + 4 * POINTS_STEP) * FRAMES)
        return ()

    def _draw(self, canvas, view, area, since):
        phase = view["phase"]
        if phase == "lobby":
            self.RULES, self.SCORING = rules_lines(view), scoring_lines(view)
            self._draw_lobby(canvas, view, area)
        elif phase in ("recap", "finished"):
            self._draw_table(canvas, view, area, since if phase == "recap" else RECAP_DONE)
        elif phase in ("pick", "prepare"):
            self._draw_choosing(canvas, view, area, since)
        elif phase == "guess":
            self.frame_sound = self._latest_sound(view)
            self._draw_round(canvas, view, area)
        elif phase == "result" and view.get("card"):
            self._draw_result(canvas, view, area, since)

    # ── the lobby ─────────────────────────────────────────────────────────
    def lobby_rules(self, view):
        """How to play in three pictures: the Clue Giver's choice, two kinds of clue, and the guesses."""
        samples = view.get("rules_samples") or {}
        if not samples:
            return None
        scoring, team = view["scoring"], view.get("team_play")
        levels = [card["difficulty"].lower() for card in samples["offers"]]
        if team:
            goal = "Guess your **Clue Giver's** anime from their clues, as **fast** as you can."
            guess = ("**Their team guesses** on the player page; the others watch. The **first right guess** wins "
                     "it, and **sooner** scores more.")
        else:
            goal = "**Guess the anime** from the Clue Giver's clues, before anyone else does."
            guess = ("Everyone **guesses** on the player page. The **first right guess** wins it, and **sooner** "
                     "scores more.")
        return party_lobby.Rules(
            goal=goal,
            steps=((f"Each round, the **Clue Giver** secretly picks {_choice_text(levels)}",
                    lambda canvas, box: party_lobby.choices(
                        self, canvas, box, [card["title"] for card in samples["offers"]],
                        [level.upper() for level in levels], 0)),
                   ("Clues say what it **is or has**, or **compare it** with a guess, from cards they're dealt.",
                    lambda canvas, box: self._rules_clues(canvas, box, samples)),
                   (guess, lambda canvas, box: self._rules_guesses(canvas, box, samples, scoring["solver"]))),
            scoring=(("pts", scoring["solver"], f"**Right guess**, to the guesser and the Clue Giver: 1 less every "
                                                f"{scoring['band']} seconds"),
                     ("pts", scoring["helper"], "**Most guesses used** in clues")),
            ending=party_lobby.game_end(view))

    def _rules_clues(self, canvas, box, samples):
        """The latest clue, a comparison, beside its guess's cover; under it, the first clue, a tag."""
        x0, y0, x1, y1 = box
        k = party_lobby.scale(self)
        ink = _panel_colors()[1]
        split = y0 + round((y1 - y0) * .66)
        card_h = split - y0 - round(26 * k)
        card_w = round(card_h * IMAGE_ASPECT)
        self._card(canvas, x1 - card_w, y0 + round(22 * k), card_w, card_h, card=samples["guess"])
        draw = ImageDraw.Draw(canvas)
        left, right = x0, x1 - card_w - round(12 * k)
        small = _font(round(18 * k))
        draw.text(((left + right) / 2, y0 + small.size * .6), f"CLUE 2 · {party_lobby.SAMPLE_NAMES[0].upper()}",
                  font=small, fill=_mid_ink(), anchor="mm")
        top = y0 + round(small.size * 1.6)
        clue = samples["compare"]
        px, laid = fit_clue(clue, right - left, split - top, round(44 * k), round(14 * k))
        draw_clue(draw, left, top + (split - top - len(laid[0]) * px * 1.3) / 2, px, laid, ink, clue["end"],
                  band=self._highlight(), center_width=right - left)
        line = split + round(8 * k)
        draw.line((x0, line, x1, line), fill=(*_mid_ink()[:3], 120), width=max(1, round(2 * k)))
        number = round(30 * k)
        px, laid = fit_clue(samples["tag"], x1 - x0 - number, y1 - line - round(8 * k), round(26 * k), round(12 * k),
                            bold=False, rows=1)
        mid = (line + round(4 * k) + y1) / 2
        draw.text((x0, mid), "1", font=_font(round(20 * k)), fill=_mid_ink(), anchor="lm")
        draw_clue(draw, x0 + number, mid - px * 1.3 / 2, px, laid, ink, samples["tag"]["end"], band=self._highlight())

    def _rules_guesses(self, canvas, box, samples, points):
        """The guesses: the one clue 2 used, then the right one; the guesser and the Clue Giver score."""
        x0, y0, x1, y1 = box
        k = party_lobby.scale(self)
        names = party_lobby.SAMPLE_NAMES
        ink = _panel_colors()[1]
        gap = round(8 * k)
        width = min(x1 - x0, round(400 * k))
        left = round((x0 + x1 - width) / 2)
        row_h = (y1 - y0 - 2 * gap) // 3
        mark, chip = round(row_h * .42), round(24 * k)
        right = left + width - round(110 * k)      # room for the right guess's tick and points
        chip_x = right + round(18 * k) + mark
        rows = [{**samples["guess"], "by": names[1], "used": 1}, {**samples["answer"], "by": names[2], "used": 0}]
        for index, row in enumerate(rows):
            top = y0 + index * (row_h + gap)
            self._draw_guess(canvas, row, (left, top, right if index else left + width, top + row_h), ink)
            if index:
                draw = ImageDraw.Draw(canvas)
                self._tick(draw, right + round(10 * k), round(top + row_h / 2 - mark / 2), mark)
                party_lobby.pts_chip(self, draw, chip_x, top + row_h / 2, points, chip)
        draw = ImageDraw.Draw(canvas)
        mid = y0 + 2 * (row_h + gap) + row_h / 2
        x = left + self._name_chip(draw, left, mid, names[0], _font(round(24 * k))) + round(10 * k)
        draw.text((x, mid), "CLUE GIVER", font=_font(round(18 * k)), fill=_mid_ink(), anchor="lm")
        party_lobby.pts_chip(self, draw, chip_x, mid, points, chip)

    # ── choosing ──────────────────────────────────────────────────────────
    def _draw_choosing(self, canvas, view, area, since):
        """Three face-down cards, and what's about to happen."""
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = area
        height = y1 - y0
        gap = round(height * .05)
        line_h = round(height * .12)
        card_h = min(round(height * .62), round((x1 - x0) * .25 / IMAGE_ASPECT))
        card_w = round(card_h * IMAGE_ASPECT)
        top = y0 + (height - card_h - gap - line_h) // 2
        count = 1 if view["phase"] == "prepare" else 3
        left = (x0 + x1 - count * card_w - (count - 1) * gap) // 2
        for index in range(count):
            rise = _smooth((since - index * CARD_STEP) / CARD_IN)
            if rise <= 0:
                continue
            y = top + round((1 - rise) * height * .12)
            self._card(canvas, left + index * (card_w + gap), y, card_w, card_h, face_down=True)
        text = "Get ready to guess"
        if count == 1 and view.get("difficulty"):
            level = view["difficulty"].lower()
            text = f"You will be guessing {'an' if level[0] in 'aeiou' else 'a'} {level} difficulty anime"
        font, text = _fit(text, self.fs(34), 10, (x1 - x0) * .8)
        box_w = round(_width(font, text)) + round(font.size * 1.6)
        box = ((x0 + x1 - box_w) // 2, top + card_h + gap, (x0 + x1 + box_w) // 2, top + card_h + gap + line_h)
        ink = self._panel(draw, box)
        draw.text(((x0 + x1) / 2, (box[1] + box[3]) / 2), text, font=font, fill=ink, anchor="mm")

    # ── clues and guesses ─────────────────────────────────────────────────
    def _draw_round(self, canvas, view, area):
        x0, y0, x1, y1 = area
        gap = round((x1 - x0) * .016)
        split = x0 + round((x1 - x0) * CLUES_SHARE)
        hero_h = round((y1 - y0) * HERO_SHARE)
        clue_box = (x0, y0, split, y1)
        draw = ImageDraw.Draw(canvas)
        ink = self._panel(draw, clue_box)
        divider = y0 + hero_h
        self._draw_latest(canvas, view, (x0, y0, split, divider), ink)
        pad = round(self.fs(20) * .7)
        draw.line((x0 + pad, divider, split - pad, divider), fill=(*ink[:3], 90), width=max(1, self.border // 2))
        self._draw_history(canvas, view["clues"][:-1], (x0, divider, split, y1), "EARLIER CLUES", ink=ink,
                           added=self.clues_added, progress=_smooth((self.now - self.clue_at) / CLUE_IN))
        if view["clues"] and self.now - self.clue_at < CLUE_LIT:
            self._light(draw, clue_box)
        self._draw_guesses(canvas, view, (split + gap, y0, x1, y1))

    def _draw_latest(self, canvas, view, box, ink):
        """The latest comparison fills the panel beside its labelled reference cover."""
        x0, y0, x1, y1 = box
        width, height = x1 - x0, y1 - y0
        age = self.now - self.clue_at
        rise = _smooth(age / CLUE_IN)
        # A new clue rises in within its panel, which stays put.
        layer = Image.new("RGBA", (width, height)) if rise < 1 else canvas
        ox, oy = (0, round((1 - rise) * height * .15)) if rise < 1 else (x0, y0)
        draw = ImageDraw.Draw(layer)
        pad = round(self.fs(20) * .7)
        clue = view["clues"][-1] if view["clues"] else None
        if clue is None:
            return
        small = _font(self.fs(20))
        label_h = round(small.size * 1.5)
        card_h = height - 2 * pad - label_h
        card_w = round(card_h * IMAGE_ASPECT)
        cover_x = ox + width - pad - card_w
        if clue.get("cover"):       # a comparison: its anime's cover beside it
            cover = {"id": clue["title"], "title": clue["title"], "cover": clue["cover"]}
            self._card(layer, cover_x, oy + pad + label_h, card_w, card_h, card=cover)
            self.hitboxes.append(((x1 - pad - card_w, y0 + pad + label_h, x1 - pad, y1 - pad), cover))
            label_font, label = _fit("REFERENCE ANIME", small.size, 8, card_w)
            draw.text((cover_x + card_w / 2, oy + pad + label_h / 2), label, font=label_font, fill=_mid_ink(),
                      anchor="mm")
        else:                       # a tag sentence: the whole panel
            cover_x = ox + width
        left, right = ox + pad, cover_x - pad
        difficulty = f"{view['difficulty'].upper()} ANIME · " if view.get("difficulty") else ""
        team = f" · {team_guessing(view)}" if team_guessing(view) else ""
        label = f"{difficulty}CLUE {len(view['clues'])} · {view['giver'] or 'CLUE GIVER'}{team}"
        label_font, label = _fit(label, small.size, 8, right - left)
        draw.text((left, oy + pad + label_h / 2), label, font=label_font,
                  fill=_mid_ink(), anchor="lm")
        room = card_h
        px, laid = fit_clue(clue, right - left, room, self.fs(54), self.fs(16))
        text_h = len(laid[0]) * px * 1.3
        draw_clue(draw, left, oy + pad + label_h + (room - text_h) / 2, px, laid, ink, clue["end"],
                  band=self._highlight(), center_width=right - left)
        if rise < 1:
            layer.putalpha(layer.getchannel("A").point(lambda alpha: round(alpha * rise)))
            canvas.alpha_composite(layer, (x0, y0))

    @staticmethod
    def _highlight():
        """The settings' inverse panel colours, solid: an anime's title within a clue."""
        fill, ink = _panel_colors(inverse=True)
        return (*fill[:3], 255), ink

    def _light(self, draw, box):
        """A bright frame round what's just come in."""
        width = max(3, round(self.border * 1.5))
        draw.rectangle(box, outline=self._highlight()[0], width=width)

    def _draw_history(self, canvas, clues, box, heading, *, ink=None, added=0, progress=1.0):
        """Earlier clues, most recent first, with older rows sliding out at the bottom. Text only: the titles are
        highlighted, and a cover on some rows and not others would leave the clues starting in two places."""
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = box
        if ink is None:
            ink = self._panel(draw, box)
        small = _font(self.fs(20))
        pad = round(self.fs(20) * .7)
        draw.text((x0 + pad, y0 + pad + small.size / 2), heading, font=small, fill=_mid_ink(), anchor="lm")
        top = y0 + pad + round(small.size * 1.6)
        room = y1 - pad - top
        if not clues or room <= 0:
            return
        row_h, positions = stacked_rows(len(clues), room, self.fs(33), self.fs(56), added, progress)
        if not positions:
            return
        # The rows can enter above the viewport and leave below it without covering the header or the info popup.
        layer = Image.new("RGBA", (x1 - x0, room))
        first_hitbox = len(self.hitboxes)
        row_draw = ImageDraw.Draw(layer)
        number_w = round(_width(small, "00")) + round(pad * .6)
        left = pad + number_w + round(pad * .4)
        width = layer.width - pad - left
        # Close to one size for every row, so it reads as a list, without one long clue making them all tiny.
        most, least = min(self.fs(27), row_h * .62), self.fs(12)
        px = min(fit_clue(clues[-index - 1], width, row_h, most, least, bold=False, rows=2)[0]
                 for index, _y in positions)
        px = min(most, px * 1.35)
        count_font = _font(min(small.size, round(px * 1.1)))
        for index, y in positions:
            clue = clues[-index - 1]
            mid = y + row_h / 2
            row_draw.text((pad, mid), str(len(clues) - index), font=count_font, fill=_mid_ink(), anchor="lm")
            size, laid = fit_clue(clue, width, row_h, px, min(px, least), bold=False, rows=2)
            draw_clue(row_draw, left, mid - len(laid[0]) * size * 1.3 / 2, size, laid, ink, clue["end"])
        self._paste_rows(canvas, layer, x0, top, first_hitbox)

    def _paste_rows(self, canvas, layer, x, y, first_hitbox):
        """Composite a clipped scrolling list and keep its cover zoom targets in the visible region."""
        visible = []
        for (left, top, right, bottom), card in self.hitboxes[first_hitbox:]:
            left, top = max(0, left), max(0, top)
            right, bottom = min(layer.width, right), min(layer.height, bottom)
            if left < right and top < bottom:
                visible.append(((x + left, y + top, x + right, y + bottom), card))
        self.hitboxes[first_hitbox:] = visible
        canvas.alpha_composite(layer, (x, y))

    def _thumb(self, canvas, card, x, y, w, h):
        """A small cover with a thin edge."""
        draw = ImageDraw.Draw(canvas)
        draw.rectangle((x, y, x + w - 1, y + h - 1), fill=(0, 0, 0, 255))
        art = self._art(card)
        if art is not None:
            tile = self._fitted(art, w - 2, h - 2)
            canvas.alpha_composite(tile, (x + (w - tile.width) // 2, y + (h - tile.height) // 2))
        draw.rectangle((x, y, x + w - 1, y + h - 1), outline=(255, 255, 255, 150), width=1)
        self.hitboxes.append(((x, y, x + w, y + h), {"id": card["title"], "title": card["title"], "cover": card["cover"]}))

    def _draw_guesses(self, canvas, view, box):
        """New guesses enter at the top, pushing the oldest ones out of the bottom when the panel fills."""
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = box
        ink = self._panel(draw, box)
        rows = view["references"]
        small = _font(self.fs(20))
        pad = round(self.fs(20) * .7)
        made = sum(row["by"] is not None for row in rows)
        draw.text((x0 + pad, y0 + pad + small.size / 2), f"GUESSES ({made})" if made else "GUESSES", font=small,
                  fill=_mid_ink(), anchor="lm")
        top = y0 + pad + round(small.size * 1.6)
        room = y1 - round(pad * .6) - top
        latest = view["clues"][-1] if view["clues"] else None
        lit = latest["title"] if latest and latest.get("cover") and self.now - self.clue_at < CLUE_LIT else None
        if not rows or room <= 0:
            return
        progress = _smooth((self.now - self.guess_at) / GUESS_IN)
        row_h, positions = stacked_rows(len(rows), room, self.fs(40), self.fs(60), self.guesses_added, progress)
        layer = Image.new("RGBA", (x1 - x0, room))
        row_draw = ImageDraw.Draw(layer)
        first_hitbox = len(self.hitboxes)
        for index, y in positions:
            row = rows[-index - 1]
            self._draw_guess(layer, row, (pad, round(y), layer.width - pad, round(y + row_h)), ink)
            if row["title"] == lit:
                self._light(row_draw, (pad // 3, round(y), layer.width - pad // 3, round(y + row_h)))
        self._paste_rows(canvas, layer, x0, top, first_hitbox)

    def _draw_guess(self, canvas, row, box, ink):
        """One row: the cover, the title, then who guessed it and whether a clue used it."""
        x0, y0, x1, y1 = box
        draw = ImageDraw.Draw(canvas)
        height = y1 - y0
        thumb_h = round(height * .86)
        thumb_w = round(thumb_h * IMAGE_ASPECT)
        self._thumb(canvas, row, x0, y0 + (height - thumb_h) // 2, thumb_w, thumb_h)
        left = x0 + thumb_w + round(height * .16)
        font, title = _fit(row["title"], height * .36, max(9, height * .26), x1 - left)
        draw.text((left, y0 + height * .29), title, font=font, fill=ink, anchor="lm")
        mid = y0 + height * .71
        chip_font = _font(max(9, round(height * .27)))
        uses = "USED" if row["used"] else ""
        uses_w = round(_width(chip_font, uses)) + chip_font.size if uses else 0
        if row["by"] is None:
            draw.text((left, mid), "FROM THE CLUE GIVER", font=chip_font, fill=_mid_ink(), anchor="lm")
        else:
            self._name_chip(draw, left, mid, row["by"], chip_font, width=max(chip_font.size * 3, x1 - left - uses_w))
        if uses:
            draw.text((x1, mid), uses, font=chip_font, fill=_mid_ink(), anchor="rm")

    # ── the answer ────────────────────────────────────────────────────────
    def _draw_result(self, canvas, view, area, since):
        solved = view.get("winner") is not None
        if since < REVEAL_AT:
            self.frame_sound = ("got_it_1", 0) if solved else None
        else:
            self.frame_sound = ("tada" if solved else "nobody", 1)
        x0, y0, x1, y1 = area
        height = y1 - y0
        gap = round((x1 - x0) * .02)
        card_w = min(round(height * CARD_ASPECT), round((x1 - x0) * .36))
        card_h = round(card_w / CARD_ASPECT)
        self._draw_flip(canvas, view["card"], x0, y0 + (height - card_h) // 2, card_w, card_h, since)
        left = x0 + card_w + gap
        points_h = self._draw_outcome(canvas, view, (left, y0, x1, y1), since)
        top = y0 + points_h + gap
        if y1 - top > self.fs(70) and view["clues"]:
            self._draw_history(canvas, view["clues"], (left, top, x1, y1), "THE CLUES")

    def _draw_flip(self, canvas, card, x, y, w, h, since):
        """The secret card turns over: face down, edge on at REVEAL_AT, then the anime."""
        turn = min(1.0, max(0.0, (since - REVEAL_AT) / FLIP + .5))
        face = since >= REVEAL_AT
        if turn in (0.0, 1.0):
            target, tx, ty = canvas, x, y
        else:
            target, tx, ty = Image.new("RGBA", (w, h)), 0, 0
        if face:
            self._card(target, tx, ty, w, h, card=card, caption=card["title"], thick=True)
            self.hitboxes.append(((x, y, x + w, y + h), card))
        else:
            self._card(target, tx, ty, w, h, face_down=True, thick=True)
        if target is not canvas:
            narrow = max(2, round(w * abs(math.cos(math.pi * turn))))
            canvas.alpha_composite(target.resize((narrow, h), Image.Resampling.BILINEAR), (x + (w - narrow) // 2, y))

    def _draw_outcome(self, canvas, view, box, since):
        """Who got it, then where the points came from, a line at a time. Returns the panel's height."""
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, _y1 = box
        width = x1 - x0
        scoring, winner, card = view["scoring"], view.get("winner"), view["card"]
        points = view.get("points") or {}
        helpers = view.get("helpers") or []
        lines = []
        if winner is not None:
            seconds = view.get("seconds")
            lines.append((f"GUESSED IT IN {round(seconds)} SEC" if seconds is not None else "GUESSED IT", [winner],
                          points.get("solver", 0)))
            if view.get("giver"):
                lines.append((f"CLUE GIVER, {card['difficulty'].upper()}", [view["giver"]], points.get("giver", 0)))
        if helpers:
            used = helpers[0]["used"]
            lines.append((f"MOST GUESSES USED ({used})", [helper["name"] for helper in helpers], scoring["helper"]))
        lines = [line for line in lines if line[2]]
        big = self.fs(50)
        pad, head_h, row_h = round(big * .5), round(big * 1.4), self.fs(44)
        panel_h = 2 * pad + head_h + max(1, len(lines)) * row_h
        ink = self._panel(draw, (x0, y0, x1, y0 + panel_h))
        mid = y0 + pad + head_h / 2 - pad * .2
        if winner is not None:
            text = "GOT IT!"
            font = _font(big)
            text_w = round(_width(font, text))
            chip_w = self._name_chip(draw, x0 + pad, mid, winner, font, width=width - 2 * pad - text_w - big // 2)
            draw.text((x0 + pad + chip_w + round(big * .4), mid), text, font=font, fill=ink, anchor="lm")
        else:
            font, text = _fit("NOBODY GOT IT", big, 10, width - 2 * pad)
            draw.text((x0 + pad, mid), text, font=font, fill=ink, anchor="lm")
        top = y0 + pad + head_h
        chip_font = _font(self.fs(24))
        if not lines:
            if since >= POINTS_AT:
                draw.text((x0 + pad, top + row_h / 2), "No points this round", font=chip_font, fill=_mid_ink(), anchor="lm")
            return panel_h
        for index, (label, names, points) in enumerate(lines):
            if since < POINTS_AT + index * POINTS_STEP:
                break
            mid = top + index * row_h + row_h / 2
            gained = f"+{points_text(points)}" + (" EACH" if len(names) > 1 else "")
            gained_w = round(_width(chip_font, gained)) + chip_font.size
            fill, inverse_ink = self._highlight()
            draw.rectangle((x1 - pad - gained_w, round(mid - row_h * .39), x1 - pad, round(mid + row_h * .39)), fill=fill)
            draw.text((x1 - pad - gained_w / 2, mid), gained, font=chip_font, fill=inverse_ink, anchor="mm")
            row = (x0 + pad, round(mid - row_h * .45), x1 - 2 * pad - gained_w, round(mid + row_h * .45))
            self._chip_group(draw, self._chip_layout(label, [(name, name) for name in names], row), row, "left",
                             label_ink=_mid_ink())
        return panel_h
