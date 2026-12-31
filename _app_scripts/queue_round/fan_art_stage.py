"""Fan Art board on the mpv window: the drawing on the left, as it's drawn, and the guesses on the right.

While the artist chooses, the canvas waits blank. While they draw, each stroke draws itself in as it arrives
(taking about as long as it took the artist, quicker when several are waiting), beside the artist and the feed of
guesses: a wrong one shows its title, a right one only a check mark and the place. The header shows the title's
letters as blanks once the hints start. At the answer, the anime's cover and title sit beside the finished drawing
with what everyone scored. The bottom of the screen is kept for the guessers' tokens (filled in once they have it),
and then for the anime's info popup.

The drawing is painted by sketch_stage, shared with the other drawing games.
"""

import math

from PIL import ImageDraw

from _app_scripts.queue_round import party_lobby
from _app_scripts.queue_round.fan_art_game import ordinal
from _app_scripts.queue_round.party_sounds import GOT_IT_STEPS
from _app_scripts.queue_round.party_stage import (
    CARD_ASPECT, RECAP_DONE, PartyStage, _fit, _font, _width,
)
from _app_scripts.queue_round.sketch_stage import COLORS, Sketch, animation_key, draw_paper  # noqa: F401 (COLORS: tests)


HEADER = "Fan Art"
INFO = "Fan Art Info"
TURN = "Fan Art Turn"
STRIP_SHARE = 0.17          # of the screen's height kept under the board: the guessers, then the info popup
CANVAS_SHARE = 0.56         # the drawing's most of the board's width
WRONG = (235, 80, 80, 255)
GOLD = (255, 196, 40, 255)


def points_text(points):
    return f"{points} PT" if points == 1 else f"{points} PTS"


def team_rules_lines(view):
    lines = [
        "Each round, one player is the **artist**: they choose one of three anime, from well known to obscure, "
        "and draw it.",
        "**Their team guesses**, searching for it by name; the other teams watch. Any season or spin-off of the "
        "right show counts.",
        "The **first right guess** ends the drawing. **No writing** the title!",
    ]
    if view.get("hints"):
        lines.append("At half time the title shows as **blanks**, and a couple of its letters fill in near the end.")
    lines.append("Artists go **team by team**, and every team gets the same number of turns.")
    lines.append("A team of one has nobody to guess for them, so **every team** can guess their drawings.")
    return tuple(lines)


def rules_lines(view):
    if view.get("team_play"):
        return team_rules_lines(view)
    lines = [
        "Each round, one player is the **artist**: they choose one of three anime, from well known to obscure, "
        "and draw it.",
        "Everyone else **guesses the anime**, searching for it by name. Any season or spin-off "
        "of the right show counts.",
        "The drawing shows here as it's drawn. **No writing** the title!",
    ]
    if view.get("hints"):
        lines.append("At half time the title shows as **blanks**, and a couple of its letters fill in near the end.")
    lines.append("The artist changes every round, round the table.")
    return tuple(lines)


def scoring_lines(view):
    scoring = view["scoring"]
    if view.get("team_play"):
        return (f"**Right guess:** +{points_text(scoring['first'])} for the guesser and "
                f"+{points_text(scoring['first'])} for the artist.",)
    return (f"**First right guess:** +{points_text(scoring['first'])}. **Second:** "
            f"+{points_text(scoring['second'])}. **Later:** +{points_text(scoring['later'])}.",
            "**Artist:** Points depend on the share of this round's guessers who get it. Late arrivals count only if they guess.",
            scoring["share_tiers"] + " points.")


HARD_SPACE = "\\h"       # libass's space that never breaks a line, nor merges with the spaces beside it


def spaced(hint):
    """The hint's blanks spread out so each letter reads on its own, words three spaces apart: "Re:Zero 2" ->
    "_ _ : _ _ _ _   _". The header wraps at plain spaces and squeezes each run of them to one, so the letters are
    joined by hard spaces and each gap between words is a plain space between two hard ones: a long title wraps only
    between words, and a gap still reads as one."""
    return f"{HARD_SPACE} {HARD_SPACE}".join(HARD_SPACE.join(word) for word in hint.split(" "))


def header_text(view):
    phase = view["phase"]
    if phase == "pick":
        return "CHOOSING AN ANIME"
    if phase == "draw":
        return spaced(view["hint"]) if view.get("hint") else "GUESS THE ANIME"
    if phase == "result":
        return "THE ANSWER"
    if phase == "recap":
        return "ROUND SCORES"
    return "FINAL STANDINGS" if phase == "finished" else "FAN ART"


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
        team = f" FOR {view['turn_team']}" if view.get("team_play") and view.get("turn_team") else ""
        return f"{view['artist'] or 'THE ARTIST'} IS CHOOSING WHAT TO DRAW{team}".upper()
    if phase == "draw":
        if view.get("team_play") and view.get("turn_team"):
            if view.get("open_turn"):
                return f"{view['artist'] or 'THE ARTIST'} IS A TEAM OF ONE · EVERY TEAM GUESSES".upper()
            return f"{view['turn_team']} GUESSES · THE FIRST RIGHT GUESS ENDS IT".upper()
        return f"GUESS THE ANIME · {view['right']}/{view['guessing']} GOT IT"
    return None     # the info popup has this space at the answer


RULES_TIERS = ("WELL KNOWN", "MIDDLING", "OBSCURE")


def _choice_text(tiers):
    """What the artist chooses from: the popularity groups the playlist (or its difficulty mode) has."""
    names = [f"**{RULES_TIERS[tier].lower()}**" for tier in sorted(set(tiers))]
    if len(names) == 1:
        return f"one of three {names[0]} anime"
    return f"one of three anime: {', '.join(names[:-1])} or {names[-1]}"


def _rules_stroke(color, size, points):
    """A stroke as the artist's page sends it: colour, size, smoothing, the first point, then each step."""
    out = [color, size, 6, *points[0]]
    for (x, y), (px, py) in zip(points[1:], points):
        out += [x - px, y - py]
    return out


def _ellipse(cx, cy, rx, ry, steps=36):
    points = [(round(cx + rx * math.cos(2 * math.pi * i / steps)), round(cy + ry * math.sin(2 * math.pi * i / steps)))
              for i in range(steps)]
    return points + points[:1]


RULES_DOODLE = (    # the lobby's sample drawing: a spiky-haired hero, nothing written
    _rules_stroke(4, 3, _ellipse(500, 590, 205, 235)),
    _rules_stroke(7, 3, [(285, 560), (250, 420), (300, 330), (235, 225), (370, 285), (385, 150), (475, 255),
                         (565, 115), (600, 260), (725, 185), (690, 325), (795, 335), (722, 425), (715, 560),
                         (650, 470), (600, 525), (540, 450), (480, 525), (420, 450), (360, 525), (285, 560)]),
    _rules_stroke(0, 1, _ellipse(500, 590, 205, 235)),
    _rules_stroke(0, 3, _ellipse(420, 625, 40, 58)), _rules_stroke(0, 3, _ellipse(580, 625, 40, 58)),
    _rules_stroke(3, 3, _ellipse(406, 600, 14, 14, 12)), _rules_stroke(3, 3, _ellipse(566, 600, 14, 14, 12)),
    _rules_stroke(0, 1, [(462, 735), (500, 752), (538, 735)]),
    _rules_stroke(0, 1, [(440, 815), (440, 880), (300, 965)]), _rules_stroke(0, 1, [(560, 815), (560, 880), (700, 965)]),
)


class Stage(PartyStage):
    HEADER, INFO, TURN = HEADER, INFO, TURN
    SOUNDS = (*(f"got_it_{place}" for place in range(1, GOT_IT_STEPS + 1)), "hint", "tada", "nobody")

    def __init__(self, player):
        super().__init__(player)
        self.sketch = Sketch()
        self.now = 0.0
        self.heard = None       # (turn, right guesses, hint, cue): what this turn's sounds have covered so far

    def render(self, view, now, revision):
        self.now = now          # strokes draw in by the board's clock
        super().render(view, now, revision)

    def header_text(self, view):
        return header_text(view)

    def info_text(self, view):
        return info_text(view, self.join_url)

    def _cover_cards(self, view):
        return [view["card"]] if view.get("card") and view["phase"] == "result" else []

    def _reserved_bottom(self, view, h):
        # Kept the whole turn, so the board never moves under the strip or the info popup.
        return round(h * STRIP_SHARE) if view["phase"] in ("pick", "draw", "result") else 0

    @staticmethod
    def _sketch_key(view):
        return view["game"], view["turn"]

    def _animation(self, view, since):
        recap = since if view["phase"] == "recap" else RECAP_DONE
        drawing = -1
        if view["phase"] in ("draw", "result"):
            drawing = animation_key(self.sketch, self._sketch_key(view), view.get("strokes"), view.get("ink"), self.now)
        return drawing, int(recap * 15) if recap < RECAP_DONE else -1

    def _draw(self, canvas, view, area, since):
        phase = view["phase"]
        if phase == "lobby":
            self.RULES, self.SCORING = rules_lines(view), scoring_lines(view)
            self._draw_lobby(canvas, view, area)
        elif phase in ("recap", "finished"):
            self._draw_table(canvas, view, area, since if phase == "recap" else RECAP_DONE)
        elif phase in ("pick", "draw", "result"):
            self.frame_sound = self._latest_sound(view)
            paper, side = self._layout(area)
            self._draw_paper(canvas, view, paper)
            if phase == "result" and view.get("card"):
                self._draw_answer(canvas, view, side)
            else:
                self._draw_feed(canvas, view, side)
            if phase in ("pick", "draw"):
                self._draw_strip(canvas, view)

    def _latest_sound(self, view):
        """The turn's latest sound: a right guess (a step higher for each one after the first), a hint showing or
        filling in a letter, then the answer. Wrong guesses are quiet. It stays the cue until the next one, so the
        board repainting doesn't play it again."""
        turn, right, hint = view["turn"], view.get("right") or 0, view.get("hint")
        if self.heard is None or self.heard[0] != turn:
            self.heard = (turn, 0, None, None)
        _turn, heard_right, heard_hint, cue = self.heard
        if view["phase"] == "result":
            cue = ("tada" if right else "nobody", 0)
        elif right > heard_right:
            cue = (f"got_it_{min(right, GOT_IT_STEPS)}", right)
        elif hint and hint != heard_hint:
            cue = ("hint", hint)
        self.heard = (turn, right, hint, cue)
        return cue

    # ── the lobby ─────────────────────────────────────────────────────────
    def lobby_rules(self, view):
        """How to play in three pictures: the artist's choice, a drawing, and the guesses coming in."""
        samples = view.get("rules_samples") or {}
        if not samples:
            return None
        scoring, team = view["scoring"], view.get("team_play")
        if team:
            goal = "**Draw** an anime for your team to guess, and **guess** your teammates' drawings."
            guess = "**Their team guesses** on the player page; the other teams watch. The **first right guess** ends it."
            rows = (("pts", scoring["first"], "**Right guess**, for the guesser and the artist"),)
        else:
            goal = "**Draw** an anime for the others to guess, and **guess theirs** before anyone else."
            guess = "Everyone else **guesses** on the player page. The **sooner** you guess, the **more points**."
            rows = (("pts", scoring["first"], "**First right guess**"),
                    ("pts", scoring["second"], "**Second right guess**"),
                    ("pts", scoring["later"], "**Each right guess after**"),
                    ("pts", party_lobby.quarters(scoring["artist"]), "**The artist**, by how many guess it"))
        return party_lobby.Rules(
            goal=goal,
            steps=((f"Each round, the **artist** picks {_choice_text(samples['tiers'])}.",
                    lambda canvas, box: party_lobby.choices(self, canvas, box, samples["offers"],
                                                            [RULES_TIERS[tier] for tier in samples["tiers"]],
                                                            samples["picked"])),
                   ("They **draw it** on the player page, and it shows here as it's drawn. **No writing** the title!",
                    self._rules_drawing),
                   (guess, lambda canvas, box: self._rules_guesses(canvas, box, samples["wrong"], team))),
            scoring=rows, ending=party_lobby.game_end(view))

    def _rules_drawing(self, canvas, box):
        x0, y0, x1, y1 = box
        side = min(y1 - y0, x1 - x0) - 2 * self.border
        draw_paper(self, canvas, self.sketch, ("rules", side), RULES_DOODLE,
                   (round((x0 + x1 - side) / 2), y0 + self.border, side), 0, live=False)

    def _rules_guesses(self, canvas, box, wrong, team):
        """The guess list: a wrong guess, then the right ones (one, with teams), narrow enough for every row."""
        x0, y0, x1, y1 = box
        names = party_lobby.SAMPLE_NAMES
        feed = [{"name": names[1], "place": None, "title": wrong}, {"name": names[2], "place": 1, "title": None}]
        if not team:
            feed.append({"name": names[3], "place": 2, "title": None})
        # _draw_feed's text is 6.5% of its width; its rows and margins take (3.42 + 1.55 a row) times that.
        width = min(x1 - x0, round(420 * party_lobby.scale(self)), round((y1 - y0) / (3.42 + 1.55 * len(feed)) / .065))
        self._draw_feed(canvas, {"artist": names[0], "feed": feed, "phase": "draw", "team_play": team},
                        (round((x0 + x1 - width) / 2), y0, round((x0 + x1 + width) / 2), y1))

    # ── layout ────────────────────────────────────────────────────────────
    @staticmethod
    def _layout(area):
        """The drawing on the left, as large as the board allows; the rest of the width beside it."""
        x0, y0, x1, y1 = area
        width, height = x1 - x0, y1 - y0
        gap = round(width * .03)
        side = int(min(height, width * CANVAS_SHARE))
        top = y0 + (height - side) // 2
        return (x0, top, side), (x0 + side + gap, top, x1, top + side)

    # ── the drawing ───────────────────────────────────────────────────────
    def _draw_paper(self, canvas, view, paper):
        picking = view["phase"] == "pick"
        draw_paper(self, canvas, self.sketch, self._sketch_key(view), None if picking else view.get("strokes"), paper,
                   self.now, live=view["phase"] == "draw",
                   waiting_text=f"{view['artist'] or 'The artist'} is choosing…" if picking else None)

    # ── the guesses ───────────────────────────────────────────────────────
    def _draw_feed(self, canvas, view, box):
        """The artist on top, then the guesses as they come in, the latest at the bottom."""
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = box
        width = x1 - x0
        ink = self._panel(draw, box)
        px = max(12, min(self.fs(30), round(width * .065)))
        pad = round(px * .7)
        font, small = _font(px), _font(max(10, round(px * .72)))
        faint = (*ink[:3], 160)
        mid = y0 + pad + px * .7
        draw.text((x0 + pad, mid), "ARTIST", font=small, fill=faint, anchor="lm")
        label_w = round(_width(small, "ARTIST")) + pad // 2
        if view.get("artist"):
            self._name_chip(draw, x0 + pad + label_w, mid, view["artist"], font, width=width - 2 * pad - label_w)
        top = round(y0 + pad + px * 1.6)
        draw.line((x0 + pad, top, x1 - pad, top), fill=(*ink[:3], 70), width=max(1, self.border // 2))
        top += round(pad * .6)
        row_h = round(px * 1.55)
        rows = max(0, (y1 - pad - top) // row_h)
        feed = view.get("feed") or []
        if not feed:
            text = "Guesses show up here" if view["phase"] == "draw" else "Get ready to guess"
            draw.text((x0 + pad, top + row_h / 2), _fit(text, px, 10, width - 2 * pad)[1], font=font,
                      fill=(*ink[:3], 120), anchor="lm")
            return
        for index, entry in enumerate(feed[-rows:] if rows else []):
            mid = top + index * row_h + row_h / 2
            chip_w = self._name_chip(draw, x0 + pad, mid, entry["name"], font, width=round(width * .42))
            left = x0 + pad + chip_w + round(px * .45)
            mark = round(px * 1.0)
            if entry["place"]:
                self._tick(draw, left, round(mid - mark / 2), mark)
                text = "GOT IT" if view.get("team_play") else f"GOT IT · {ordinal(entry['place']).upper()}"
                draw.text((left + mark + round(px * .4), mid), _fit(text, px * .8, 9, x1 - pad - left - mark)[1],
                          font=_font(round(px * .8)), fill=ink, anchor="lm")    # the tick is the green
            else:
                self._cross(draw, left, round(mid - mark / 2), mark)
                title_font, title = _fit(entry["title"] or "", px * .85, 9, x1 - pad - left - mark - round(px * .4))
                draw.text((left + mark + round(px * .4), mid), title, font=title_font, fill=faint, anchor="lm")

    def _cross(self, draw, left, top, size):
        """A red box with an X, for a wrong guess (drawn, like the check: the font has neither)."""
        draw.rectangle((left, top, left + size, top + size), fill=WRONG)
        inset, width = size * .28, max(2, round(size * .13))
        draw.line((left + inset, top + inset, left + size - inset, top + size - inset), fill=(0, 0, 0, 255), width=width)
        draw.line((left + inset, top + size - inset, left + size - inset, top + inset), fill=(0, 0, 0, 255), width=width)

    def _draw_strip(self, canvas, view):
        """Each guesser's token, filled in once they've got it; with teams, after a tag saying who guesses."""
        draw = ImageDraw.Draw(canvas)
        ballots = [{"name": player["name"], "voted": player["right"] is not None}
                   for player in view.get("players") or () if not player["artist"] and player.get("guessing", True)]
        for name, done, rect in self._team_ballot_layout(draw, view, ballots):
            if done:
                self._token_chip(draw, rect, name, name)
            else:
                self._draw_waiting_token(draw, rect, name)

    # ── the answer ────────────────────────────────────────────────────────
    def _draw_answer(self, canvas, view, box):
        """The anime's cover and title beside the drawing, and what everyone scored."""
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = box
        height = y1 - y0
        gap = round((x1 - x0) * .05)
        card_w = min(round(height * CARD_ASPECT), round((x1 - x0) * (.44 if view.get("team_play") else .56)))
        card_h = round(card_w / CARD_ASPECT)
        top = y0 + (height - card_h) // 2
        card = view["card"]
        self._frame(draw, x0, top, card_w, card_h, GOLD)
        self._card(canvas, x0, top, card_w, card_h, card=card, caption=card["title"], thick=True, wrap=2)
        self.hitboxes.append(((x0, top, x0 + card_w, top + card_h), card))
        self._draw_points(canvas, view, (x0 + card_w + gap, top, x1, top + card_h))

    def _draw_team_points(self, draw, view, box, px, pad, ink):
        """Teams: who got it for which team, the guesser's and the artist's points, and how long it took."""
        x0, y0, x1, y1 = box
        width = x1 - x0
        font, small = _font(px), _font(max(9, round(px * .72)))
        players = view.get("players") or []
        guesser = next((player for player in players if player["right"] == 1), None)
        artist = next((player for player in players if player["artist"]), None)
        y = y0 + pad + round(px * 2.3)
        if guesser is None:
            draw.text((x0 + pad, y), _fit("Nobody got it", px, 9, width - 2 * pad)[1], font=font,
                      fill=(*ink[:3], 170), anchor="lm")
            return
        team = view.get("turn_team") if not view.get("open_turn") else None
        self._team_tag(draw, x0 + pad, y, _fit(f"{team} GOT IT" if team else "GOT IT", round(px * .8), 8,
                                               width - 3 * pad)[1], round(px * .8))
        y += round(px * 1.9)
        for player, why in ((guesser, "GUESSED IT"), (artist, "ARTIST")):
            if not player or not player["points"]:
                continue
            draw.text((x0 + pad, y), why, font=small, fill=(*ink[:3], 170), anchor="lm")
            y += round(px * 1.1)
            gained = f"+{player['points']}"
            gained_w = round(_width(font, gained))
            self._name_chip(draw, x0 + pad, y, player["name"], font, width=max(px * 2, width - 2 * pad - gained_w - pad))
            draw.text((x1 - pad, y), gained, font=font, fill=GOLD, anchor="rm")
            y += round(px * 1.7)
        if view.get("solved_in") is not None:
            minutes, seconds = divmod(view["solved_in"], 60)
            draw.text((x0 + pad, y1 - pad - px * .5), _fit(f"Got it in {minutes}:{seconds:02d}", px * .8, 9, width - 2 * pad)[1],
                      font=_font(round(px * .8)), fill=(*ink[:3], 170), anchor="lm")

    def _draw_points(self, canvas, view, box):
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = box
        width = x1 - x0
        if width < 40:
            return
        ink = self._panel(draw, box)
        px = max(10, min(self.fs(28), round(width * .1)))
        pad = round(px * .6)
        font, small = _font(px), _font(max(9, round(px * .72)))
        self._title(draw, x0 + pad, y0 + pad, "POINTS", px, ink, width - 2 * pad)
        if view.get("team_play"):
            self._draw_team_points(draw, view, box, px, pad, ink)
            return
        top = y0 + pad + round(px * 1.6)
        players = view.get("players") or []
        artist = next((player for player in players if player["artist"]), None)
        rows = [(player, "ARTIST") for player in [artist] if player and player["points"]]
        rows += [(player, ordinal(player["right"]).upper())
                 for player in sorted((p for p in players if p["right"]), key=lambda p: p["right"])]
        if not rows:
            draw.text((x0 + pad, top + px), _fit("Nobody got it", px, 9, width - 2 * pad)[1], font=font,
                      fill=(*ink[:3], 170), anchor="lm")
            return
        row_h = round(px * 1.55)
        room = max(1, (y1 - pad - top) // row_h)
        if len(rows) > room:
            rows = rows[:room - 1] + [(None, f"+{len(rows) - room + 1} MORE")]
        for index, (player, label) in enumerate(rows):
            mid = top + index * row_h + row_h / 2
            if player is None:
                draw.text((x0 + pad, mid), label, font=small, fill=(*ink[:3], 170), anchor="lm")
                continue
            gained = f"+{player['points']}"
            gained_w = round(_width(font, gained))
            label_w = round(_width(small, label)) + pad // 2
            draw.text((x0 + pad, mid), label, font=small, fill=(*ink[:3], 170), anchor="lm")
            self._name_chip(draw, x0 + pad + label_w, mid, player["name"], font,
                            width=max(px * 2, width - 2 * pad - label_w - gained_w - pad // 2))
            draw.text((x1 - pad, mid), gained, font=font, fill=GOLD, anchor="rm")
