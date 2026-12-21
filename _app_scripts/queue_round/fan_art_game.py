"""Rules for Fan Art: one player (the artist, in turn) draws an anime on their phone while everyone else guesses
it, picking real anime from the search. The drawing shows on the TV and the phones as it's made.

The artist chooses from three of the playlist's anime, one from each popularity group (well known, middling and
obscure), seeing only the titles. Anime drawn lately on the playlist are offered last. Once a round (a setting) the
artist can re-roll, swapping all three for new ones; the old ones don't come back. A guess from the same franchise counts. Wrong guesses show in the feed; a right one only shows a check
mark. With hints on, the title's letters show as blanks at half time and a couple fill in near the end. The turn
ends when the time's up or everyone has it; then the drawing, the anime's cover and title, and its theme.

Each round, the next player round the table is the artist, and everyone draws once before anyone draws again.
Players who join can guess while the drawing is underway; one who leaves drops out of the order. A round nobody plays is skipped,
uncounted: the artist choosing nothing in time or drawing nothing, or nobody guessing.

A drawing is a list of strokes, each [colour, size, tenths of a second it took, x, y, dx, dy, dx, dy, ...] on a
square canvas 0-1000 across: the first point absolute, the rest steps from the point before.
The special fill size marks a closed polygon whose interior is filled once its outline is drawn.
A bucket fill carries the artist's filled region as a list of rectangles [colour, bucket size, 0, x, y, w, h, ...]
so every viewer paints the same region at their own display resolution.
"""

from collections import Counter
from dataclasses import dataclass

from _app_scripts.queue_round import party_history
from _app_scripts.queue_round.party_game import (
    ALL_IN_SECONDS, RECAP_SECONDS, REROLL, PartyGame, quarter_points, quarter_points_text,
)


TITLE = "Fan Art"
MIN_PLAYERS = 2         # one artist and one guesser are enough
DECK_MINIMUM = 6        # anime a playlist needs: enough to offer a few at a time
CHOICES = 3             # anime the artist chooses from: one from each popularity group, as far as the deck allows
CANVAS = 1000           # the canvas is this many units across, both ways
PALETTE = ("#000000", "#555555", "#aaaaaa", "#ffffff", "#f2c6a0", "#8b5a2b", "#e53935",
           "#fb8c00", "#fdd835", "#43a047", "#00897b", "#1e88e5", "#8e24aa", "#f06292")
ERASER = 3              # the eraser draws in the canvas colour: white
SIZES = (6, 16, 40)     # brush widths, in canvas units
FILL_SIZE = len(SIZES)    # a filled shape uses the same points as its outline
BUCKET_SIZE = FILL_SIZE + 1   # a bucket fill is a set of rectangles on the canonical canvas
MOST_POINTS = 1000      # points in one stroke
MOST_TENTHS = 600       # a stroke's recorded length, in tenths of a second
MOST_INK = 30_000       # numbers in a whole drawing (about 100 KB as JSON): past this the canvas is full
MOST_OPS = 64           # strokes and editing actions in one message from the artist
FEED_SHOWN = 10         # guesses in the feed the TV and the phones get
GUESS_GAP = 1.0         # seconds a player waits between guesses
ARTIST_GRACE = 6.0      # seconds the artist can be gone (a dropped connection) before their turn ends
HINT_BLANKS = 0.5       # share of the drawing time gone when the title shows as blanks...
HINT_LETTERS = (0.7, 0.85)  # ...and when each of its letters fills in


@dataclass(frozen=True)
class Settings:
    pick: int = 20          # seconds for the artist to choose an anime
    draw: int = 80          # seconds to draw (and guess)
    result: int = 8         # seconds on the answer, with its theme
    hints: bool = True      # the title's letters as blanks at half time, a couple filled in near the end
    reroll: bool = True     # the artist can swap all three anime for new ones, once a round
    rounds: int = 0         # the game ends after this many rounds (one artist's drawing each); 0 for no limit
    target: int = 0         # ...or once someone reaches this score; 0 for none
    tiebreak: bool = False  # a tie for the lead at the end plays on until someone's ahead
    first: int = 3          # the first right guess
    second: int = 2         # the second right guess
    later: int = 1          # every right guess after the first two
    artist: int = 1         # the artist, for each quarter of the round's guessers who get it (rounded up)


@dataclass(frozen=True)
class Card:
    id: str                 # "mal:<id>" (or "al:<id>" for an anime only AniList knows), like the answer search
    title: str              # its English title (the one the hints spell out)
    cover: str
    alt: str = ""           # its Japanese title, if it's different
    franchises: frozenset = frozenset()     # the search's franchise keys a right guess can have
    tracks: tuple = ()
    metadata_entry: str | None = None
    tier: int = 0           # popularity group: 0 well known, 1 middling, 2 obscure


def stroke_problem(stroke):
    """Why a stroke from the artist can't be used, or None. Steps are only checked one at a time: a point that
    wanders off the canvas is clipped where it's drawn."""
    if not isinstance(stroke, list) or not 5 <= len(stroke) <= MOST_INK or len(stroke) % 2 == 0:
        return "shape"
    if any(type(number) is not int for number in stroke):
        return "numbers"
    color, size, tenths, x, y = stroke[:5]
    if not (0 <= color < len(PALETTE) and 0 <= size <= BUCKET_SIZE and 0 <= tenths <= MOST_TENTHS
            and 0 <= x <= CANVAS and 0 <= y <= CANVAS):
        return "range"
    if size == BUCKET_SIZE:
        if len(stroke) < 7 or (len(stroke) - 3) % 4 or tenths:
            return "shape"
        for left, top, width, height in bucket_rectangles(stroke):
            if not (0 <= left < CANVAS and 0 <= top < CANVAS and 1 <= width <= CANVAS - left
                    and 1 <= height <= CANVAS - top):
                return "range"
        return None
    if len(stroke) > 3 + 2 * MOST_POINTS:
        return "shape"
    if any(not -CANVAS <= step <= CANVAS for step in stroke[5:]):
        return "range"
    if size == FILL_SIZE:
        points = stroke_points(stroke)
        if len(set(points)) < 3 or points[0] != points[-1]:
            return "range"
    return None


def clean_ops(ops):
    """An artist's message: strokes, "u" (undo), "r" (redo) and "c" (clear), in order; None if anything's off."""
    if not isinstance(ops, list) or not 0 < len(ops) <= MOST_OPS:
        return None
    for op in ops:
        if op not in ("u", "r", "c") and stroke_problem(op) is not None:
            return None
    return ops


def bucket_rectangles(stroke):
    """A paint bucket's filled regions as (left, top, width, height) in canvas units."""
    for index in range(3, len(stroke), 4):
        yield tuple(stroke[index:index + 4])


def stroke_points(stroke):
    """A stroke's points as absolute (x, y)."""
    x, y = stroke[3], stroke[4]
    points = [(x, y)]
    for index in range(5, len(stroke) - 1, 2):
        x += stroke[index]
        y += stroke[index + 1]
        points.append((x, y))
    return points


def hint_text(title, letters):
    """The title with its letters and digits as blanks, but for the ones at the given places."""
    return "".join(char if not char.isalnum() or index in letters else "_" for index, char in enumerate(title))


def ordinal(place):
    return f"{place}{'st' if place == 1 else 'nd' if place == 2 else 'rd' if place == 3 else 'th'}"


class Game(PartyGame):
    DROP_IN_PHASES = ("pick", "draw")
    DROP_IN_ACTION_PHASES = ("draw",)
    ACTION_PHASES = ("pick", "draw")     # the host can add time to these
    MIN_PLAYERS = MIN_PLAYERS
    ROUND_PHASES = ("waiting", "pick", "draw")
    OPENING_PHASES = ("pick",)
    TURN_ROLE = ("pick", "artist", "Artist")

    def __init__(self, cards, settings, catalog, *, rng=None, past=None):
        super().__init__(settings, rng=rng)
        self.catalog = catalog          # answer id -> Anime, or None (for guesses)
        self.cards = {card.id: card for card in cards}      # every anime in play, by id (themes and covers)
        deck = list(self.cards)
        self.rng.shuffle(deck)      # offered from the end: what the last games on this playlist drew goes first in line
        self.deck = party_history.freshest_last(deck, str, past or {})
        self.dealt = set()          # franchises drawn this game, so they aren't offered again
        self.artist = None
        self.round_players = []     # everyone dealt into this turn: the artist and the guessers
        self.drawn = set()          # who has drawn since everyone last had a go
        self.offers = []            # card ids the artist chooses from
        self.card = None            # what's being drawn
        self.strokes = []
        self.redo_strokes = []      # undone strokes, most recently undone last
        self.ink_size = 0           # numbers in the drawing, for the cap
        self.ink_refused = False    # a stroke didn't fit (until an undo or clear makes room)
        self.ink = 0                # changes with every stroke, undo and clear (the session relays the drawing)
        self.cuts = []              # (ink, strokes kept) for each undo and clear, so the relay knows what's gone
        self.feed = []              # [{"key", "card" or None, "place" or None}] in the order they came in
        self.right = []             # guessers who got it, in order
        self.guessed = {}           # player -> anime ids they've guessed this turn (wrong ones)
        self.last_guess = {}        # player -> when they last guessed
        self.hint_letters = []      # places in the title that fill in, in order
        self.hint_stage = 0         # 0 nothing, 1 blanks, 2+ that many letters filled in
        self.artist_gone = None     # when the artist went missing during their turn
        self.results = {}
        self.scored = False

    def _round_limit(self):
        return self.settings.rounds

    def badge_name(self):
        """The artist, for the scoreboard's badge."""
        if self.phase in ("pick", "draw", "result") and self.artist in self.seats:
            return self.seats[self.artist].name
        return None

    # ── turns ─────────────────────────────────────────────────────────────
    def _next_artist(self, eligible):
        """The next player round the table after the last artist who hasn't drawn since everyone last did."""
        if self.artist in self.rotation:
            index = self.rotation.index(self.artist) + 1
            order = self.rotation[index:] + self.rotation[:index]
        else:
            order = self.rotation
        return next((key for key in order if key in eligible and key not in self.drawn), None)

    def _offer(self, avoid=()):
        """Anime for the artist: one from each popularity group (the nearest group, when one runs out), each the
        freshest on the pile from a franchise nobody's drawn yet this game. Offered ones go to the bottom of the
        pile, so the next artist sees others. None from the franchises of avoid (card ids): a re-roll's old ones."""
        offers, taken = [], set()
        for card_id in avoid:
            taken |= self.cards[card_id].franchises
        for tier in range(CHOICES):
            card_id = self._freshest(tier, self.dealt | taken)
            if card_id is None:
                break
            offers.append(card_id)
            taken |= self.cards[card_id].franchises
        if len(offers) < CHOICES and self.dealt:       # nearly every franchise drawn: all back in
            self.dealt = set()
            return self._offer(avoid)
        self.deck = offers + [card_id for card_id in self.deck if card_id not in offers]
        self.rng.shuffle(offers)
        return offers

    def _freshest(self, tier, blocked):
        """The card nearest the top of the pile in the popularity group nearest tier, from none of the blocked
        franchises."""
        best = None
        for card_id in reversed(self.deck):
            card = self.cards[card_id]
            if card.franchises & blocked:
                continue
            distance = abs(card.tier - tier)
            if best is None or distance < best[0]:
                best = (distance, card_id)
                if not distance:
                    break
        return best[1] if best else None

    def _start_turn(self, now):
        eligible = self._active()
        if len(eligible) < self.MIN_PLAYERS:
            return
        if self._limits_reached():
            self.finish(now)
            return
        artist = self._next_artist(eligible)
        if artist is None:      # everyone still here has drawn: round the table again
            self.drawn = set()
            artist = self._next_artist(eligible)
        self.artist = self._scheduled_turn_player = artist
        self._deal_round_players(eligible)
        self.offers = self._offer()
        self.rerolled = False
        self.card = None
        self._clear_turn()
        self.turn += 1
        self._mark_played(eligible)
        self._set_phase("pick", now, setting="pick")

    def _clear_turn(self):
        self.strokes, self.ink_size, self.cuts, self.ink_refused = [], 0, [], False
        self.redo_strokes = []
        self.ink += 1
        self.feed, self.right, self.guessed, self.last_guess = [], [], {}, {}
        self.hint_letters, self.hint_stage = [], 0
        self.artist_gone = None
        self.results, self.scored = {}, False

    def _turn_role_players(self):
        return self.round_players

    def _on_turn_assigned(self, previous):
        """A new artist: fresh anime to choose from (the old artist saw these), and a re-roll of their own."""
        self.offers = self._offer()
        self.rerolled = False
        self.artist_gone = None

    def guessers(self):
        """Everyone dealt into the turn but the artist, in turn order."""
        return [key for key in self.round_players if key != self.artist]

    def _scoring_guessers(self):
        return self._scoring_players(self.guessers(), self.last_guess)

    def _choose(self, card, now):
        """The anime's chosen: the drawing starts."""
        self.card = card.id
        self.dealt |= card.franchises
        self.used_keys.append(card.id)
        letters = [index for index, char in enumerate(card.title) if char.isalnum()]
        count = 0 if len(letters) <= 3 else 1 if len(letters) <= 6 else len(HINT_LETTERS)
        self.hint_letters = self.rng.sample(letters, count)
        self.status = ""
        self._set_phase("draw", now, setting="draw")

    def _name(self, key):
        return self.seats[key].name if key in self.seats else "The artist"

    def _artist_left(self, now):
        """The artist sat out or dropped: someone else picks, or the drawing ends where it is."""
        if self.phase == "pick":
            self._skip_turn(now, "Round skipped: the artist left.")
        elif self.phase == "draw":
            self.status = "The artist left, so the drawing ended early."
            self._show_answer(now)

    def _on_sit_out(self, key, now):
        if key == self.artist and self.phase in ("pick", "draw"):
            self._artist_left(now)
            return True
        return False

    def _hurry(self, now):
        """Cut the clock short once every guesser still here has it."""
        if self.paused or self.phase != "draw":
            return
        active = self._active()
        waiting = [key for key in self.guessers() if key in active and key not in self.right]
        end = now + ALL_IN_SECONDS
        if not waiting and (self.deadline is None or self.deadline > end):
            self.deadline = end
            self._touch()

    def tick(self, now):
        if self.phase in ("pick", "draw") and not self.paused:
            if self.artist in self._active():
                self.artist_gone = None
            elif self.artist_gone is None:
                self.artist_gone = now
            elif now - self.artist_gone >= ARTIST_GRACE:
                self._artist_left(now)
                return
        super().tick(now)
        self._update_hint(now)

    def _update_hint(self, now):
        if self.phase != "draw" or not self.settings.hints or not self.timer_duration:
            return
        gone = 1 - (self.remaining(now) or 0) / self.timer_duration
        stage = 0
        if gone >= HINT_BLANKS:
            stage = 1 + sum(gone >= at for at in HINT_LETTERS[:len(self.hint_letters)])
        if stage > self.hint_stage:
            self.hint_stage = stage
            self._touch()

    # ── actions ───────────────────────────────────────────────────────────
    def submit(self, key, event, now):
        # Pausing only stops the clock: the artist can still choose and draw, and everyone can still guess.
        if event.get("game") != self.id or event.get("turn") != self.turn or event.get("phase") != self.phase:
            return False
        if event.get("kind") == "ink":      # the last strokes can land just as time runs out
            return self._draw(key, event.get("ops"))
        if self.deadline is not None and self._clock(now) >= self.deadline:
            return False
        if self.phase == "pick":
            if key != self.artist or key not in self._active():
                return False
            if event.get("role_revision", self.role_revision) != self.role_revision or self._stale_deal(event):
                return False
            choice = event.get("choice")
            if choice == REROLL:
                return self._can_reroll() and self._reroll(now, self._offer(self.offers))
            if choice not in [str(index) for index in range(len(self.offers))]:
                return False
            self._choose(self.cards[self.offers[int(choice)]], self._clock(now))
            return True
        if self.phase == "draw":
            return self._guess(key, event.get("card"), now)
        return False

    def _draw(self, key, ops):
        """The artist's strokes, undos, redos and clears, in order."""
        if self.phase != "draw" or key != self.artist or clean_ops(ops) is None:
            return False
        for op in ops:
            if op == "u":
                if self.strokes:
                    stroke = self.strokes.pop()
                    self.redo_strokes.append(stroke)
                    self.ink_size -= len(stroke)
                    self.ink += 1
                    self.cuts.append((self.ink, len(self.strokes)))
                    self.ink_refused = False
            elif op == "r":
                if self.redo_strokes:
                    stroke = self.redo_strokes.pop()
                    self.strokes.append(stroke)
                    self.ink_size += len(stroke)
                    self.ink += 1
            elif op == "c":
                self.redo_strokes.clear()
                if self.strokes:
                    self.strokes, self.ink_size = [], 0
                    self.ink += 1
                    self.cuts.append((self.ink, 0))
                    self.ink_refused = False
            elif self.ink_size + len(op) <= MOST_INK:     # the artist's phone stops at the same point
                self.redo_strokes.clear()
                self.strokes.append(op)
                self.ink_size += len(op)
                self.ink += 1
            elif not self.ink_refused:
                self.ink_refused = True
                self._touch()
        return True

    def _guess(self, key, answer_id, now):
        if key not in self.guessers() or key not in self._active() or key in self.right:
            return False
        if now - self.last_guess.get(key, -GUESS_GAP) < GUESS_GAP:
            return False
        anime = self.catalog.get(answer_id)
        if anime is None:
            return False
        self.last_guess[key] = now
        card = self.cards[self.card]
        self.seats[key].played = True
        if anime.id == card.id or anime.franchise in card.franchises:
            self.right.append(key)
            self.feed.append({"key": key, "card": None, "place": len(self.right)})
            self._hurry(now)
        else:
            if anime.id in self.guessed.setdefault(key, set()):
                return True     # the same wrong guess again: nothing new to show
            self.guessed[key].add(anime.id)
            self.feed.append({"key": key, "card": (anime.id, anime.title), "place": None})
        self._touch()
        return True

    # ── the clock ─────────────────────────────────────────────────────────
    def advance(self, now):
        if self.paused:
            self.pause(now)
        if self.phase == "lobby":
            if self._lobby_start(now):      # the host's start: a countdown, or at once if it's counting
                self._start_turn(now)
        elif self.phase == "waiting":
            self._start_turn(now)
        elif self.phase == "pick":          # nothing chosen in time: the artist's turn is skipped
            self.drawn.add(self.artist)     # ...till everyone else has drawn
            self._skip_turn(now, f"Round skipped: {self._name(self.artist)} didn’t choose an anime." if self.offers
                            else "Round skipped: no anime left to offer.")
        elif self.phase == "draw" and not self.right and not (self.strokes or self.cuts):
            self.drawn.add(self.artist)
            self._skip_turn(now, f"Round skipped: {self._name(self.artist)} didn’t draw anything.")
        elif self.phase == "draw" and not self.feed:
            self.drawn.add(self.artist)
            self._skip_turn(now, "Round skipped: nobody guessed.")
        elif self.phase == "draw":
            self._show_answer(now)
        elif self.phase == "result":
            self._set_phase("recap", now, RECAP_SECONDS)
        elif self.phase == "recap":
            if self._limits_reached():
                self.finish(now)
            else:
                self._next_turn(now)

    def _show_answer(self, now):
        self._score()
        self._set_phase("result", now, setting="result")

    def _score(self):
        """Award correct guesses by placement, and the artist for the share of guessers who got it."""
        if self.scored or self.card is None:
            return
        settings = self.settings
        results = Counter()
        placement_points = (settings.first, settings.second)
        for place, key in enumerate(self.right):
            results[key] += placement_points[place] if place < len(placement_points) else settings.later
        if self.right and self.artist is not None:
            results[self.artist] += quarter_points(len(self.right), len(self._scoring_guessers()), settings.artist)
        self.results = {key: points for key, points in results.items() if points}
        for key, points in self.results.items():
            if key in self.seats:
                self._give(key, points)
        self.scored = True
        self.rounds += 1
        self.drawn.add(self.artist)

    def finish(self, now):
        if self.phase == "finished":
            return
        if self.phase == "draw" and self.right:     # those who got it still score
            self._score()
        self.paused = False
        self.pause_time = None
        self._set_phase("finished", now)

    # ── what everyone sees ────────────────────────────────────────────────
    def phase_status(self):
        """Return (names asked to act, names who have) for the scoreboard's ? and check marks."""
        if self.phase == "pick":
            return ({self.seats[self.artist].name} if self.artist in self.seats else set()), set()
        if self.phase != "draw":
            return set(), set()
        active = self._active()
        asked = [key for key in self.guessers() if key in active]
        return {self.seats[key].name for key in asked}, {self.seats[key].name for key in asked if key in self.right}

    def turn_record(self):
        """The turn for the session log, once it's been scored."""
        if not self.scored:
            return None
        name = {key: self.seats[key].name for key in self.seats}
        card = self.cards[self.card]
        return {
            "turn": self.rounds,
            # Nested on purpose: a top-level "filename" would count the turn as a played theme.
            "anime": {"title": card.title, "entry": card.metadata_entry},
            "artist": name.get(self.artist),
            "guessers": len(self._scoring_guessers()),
            "right": [name[key] for key in self.right],
            "wrong": sum(entry["card"] is not None for entry in self.feed),
            "strokes": len(self.strokes),
            "points": {name[key]: points for key, points in self.results.items()},
        }

    def card_view(self, card_id, cover=True):
        card = self.cards[card_id]
        shown = {"id": card.id, "title": card.title, "alt": card.alt}
        if cover:
            shown["cover"] = card.cover
        return shown

    def hint(self):
        """The title as blanks (some letters in), once the drawing's gone on long enough; None before."""
        if self.phase != "draw" or not self.hint_stage or self.card is None:
            return None
        return hint_text(self.cards[self.card].title, set(self.hint_letters[:self.hint_stage - 1]))

    def ink_since(self, ink, count):
        """What a phone that has `count` strokes as of `ink` needs: (strokes to keep, strokes to add)."""
        keep = min([count, *(kept for at, kept in self.cuts if at > ink)])
        keep = min(keep, len(self.strokes))
        return keep, self.strokes[keep:]

    def player_view(self, now, key, host=False):
        return self.view(now, key, host=host)

    def view(self, now, key=None, host=False):
        active = self._active()
        name = {player: seat.name for player, seat in self.seats.items()}
        phase = self.phase
        playing = phase in ("pick", "draw", "result", "recap")
        answered = phase in ("result", "recap") or (phase == "finished" and self.scored)
        artist = key is not None and key == self.artist
        guessing = key in self.guessers() and key in active and phase == "draw" and key not in self.right
        feed = [{"name": name[entry["key"]],
                 "title": entry["card"][1] if entry["card"] else None,
                 "place": entry["place"]} for entry in self.feed[-FEED_SHOWN:]] if phase in ("draw", "result") else []
        players = [{"seat": self.rotation.index(player), "name": name[player], "artist": player == self.artist,
                    "right": (self.right.index(player) + 1) if player in self.right else None,
                    "points": self.results.get(player, 0) if answered else None}
                   for player in self.round_players] if playing else []
        view = {
            **self._base_view(now, key),
            "artist": name.get(self.artist) if playing else None,
            "role": ("artist" if artist else "guesser" if key in self.guessers() else None) if playing else None,
            "offers": [self.card_view(card_id, cover=False) for card_id in self.offers]
            if artist and phase == "pick" else [],
            "can_pick": artist and phase == "pick" and key in active,
            "can_reroll": artist and phase == "pick" and key in active and self._can_reroll(),
            "deal": self.deal,
            "reroll": self.settings.reroll,
            "can_draw": artist and phase == "draw",
            "can_guess": guessing,
            # The artist sees the titles they're drawing, never the cover; everyone sees it all at the answer.
            "target": self.card_view(self.card, cover=False) if self.card and artist and phase == "draw" else None,
            "card": self.card_view(self.card) if self.card and answered else None,
            "hint": self.hint(),
            "hints": self.settings.hints,
            "feed": feed,
            "players": players,
            "right": len(self.right),
            "guessing": len(self._scoring_guessers() if answered else self.guessers()) if playing or answered else 0,
            "own_place": (self.right.index(key) + 1) if key in self.right else None,
            "ink_full": self.ink_refused,
            "awards": [{"name": name[player], "points": points} for player, points in self.results.items()]
            if answered else [],
            "playing": self.card if phase in ("result", "recap") and self.scored else None,
            "scoring": {"first": self.settings.first, "second": self.settings.second,
                        "later": self.settings.later, "artist": self.settings.artist,
                        "share_tiers": quarter_points_text(self.settings.artist)},
            "draw_seconds": self.settings.draw,
            "last_turn": phase == "recap" and self._limits_reached(),
            "seats": [{"name": self.seats[player].name} for player in self.rotation
                      if player in active and phase == "lobby"],
            "standings": self._standings_view(key, Counter(self.results) if phase in ("result", "recap") else None),
        }
        if key is None:         # the board draws the strokes; the phones get them on their own (the session)
            view["strokes"] = self.strokes
            view["ink"] = self.ink
        return view
