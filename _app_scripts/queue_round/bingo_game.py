"""Rules for Bingo: everyone has the same 5×5 board of categories ("From a manga", "Isekai", "Animated by Madhouse"),
and the calls are anime.

Each round deals a new board (bingo_board): 24 squares around a wildcard middle that takes any anime, once. Each call
is one anime, with its cover, its title and its theme, that fits at least one square. Everyone has the place time to
put it on a square they think it fits. A pick can move until time's up, and the clock ends early once everyone
has decided. Then the reveal: the squares it fits light up on the answer key, a right pick fills its square and a wrong
one just doesn't. Nothing is burned. Five in a row (a row, a column or a diagonal) is bingo, and a player with bingo
sits back until the round ends.

The round ends once enough players have bingo (1 at 2 or 3 players, 2 at 4 or 5, 3 from 6 on), or after the call limit.
Players are ranked: bingos in the order they came (on the same call, tied), then everyone else by squares filled.
First place gets the points setting, last gets nothing, and the places between are spread evenly to the nearest point;
ties share the average of their places' points, rounded down. A round the host ends early pays nothing. Players who arrive during a round play from the next.
"""

from collections import Counter
from dataclasses import dataclass
import random

from _app_scripts.queue_round.bingo_board import (
    CELLS, LINES, MID, complete_lines, make_board, next_call,
)
from _app_scripts.queue_round.party_game import ALL_IN_SECONDS, RECAP_SECONDS, PartyGame, place_points


TITLE = "Bingo"
MIN_PLAYERS = 2
SAMPLE_SQUARES = 9          # the lobby's picture of a board: 3×3 squares, the one the sample anime fits fourth
SAMPLE_PICK = 3
SAMPLE_WORD = 8             # ...each short enough to read in a small square: words this long at most,
SAMPLE_WORDS = 2            # ...and this many
BOARD_SECONDS = 8.0         # a new board: time to read it before the first call
RESULTS_SECONDS = 9.0       # the round's places and points, stamped on the grids
RESULT_AT = 1.1             # each pick is shown after the matching squares light up
BINGO_AT = 2.5              # the winning line and announcement follow the picks
RIGHT, FREE, WRONG = "right", "free", "wrong"


def bingos_needed(players):
    """Bingos that end a round: 1 at 2 or 3 players, 2 at 4 or 5, 3 from 6 on."""
    return 1 if players <= 3 else 2 if players <= 5 else 3


def ordinal(place):
    return f"{place}{'TH' if 10 <= place % 100 <= 20 else {1: 'ST', 2: 'ND', 3: 'RD'}.get(place % 10, 'TH')}"


@dataclass(frozen=True)
class Settings:
    rounds: int = 0         # rounds per game; 0 plays on until the host ends it
    place: int = 30         # seconds to place each call
    reveal: int = 8         # seconds on each reveal
    calls: int = 30         # most calls in a round
    points: int = 8         # first place's points in a round; the places after get evenly less, down to 0 for last
    cards: bool = False     # Bingo cards during regular themes (bingo_cards): each player's own card, off by default
    card_bonus: int = 5     # a finished card's bonus, on top of 1 for every 2 filled squares


class Game(PartyGame):
    ACTION_PHASES = ("call",)       # the host can add time to these
    MIN_PLAYERS = MIN_PLAYERS
    ROUND_PHASES = ("board", "call", "reveal", "results")
    ROUND_NOUN = "round"
    END_AFTER_NOUN = "round"

    def __init__(self, pool, settings, *, rng=None, past=None):
        super().__init__(settings, rng=rng)
        self.pool = pool
        self.catalog = pool.catalog
        self.cards = {card.id: card for card in pool.cards}
        self.ages = dict(past or {})    # card id -> age of when it was last shown (1 the latest): fresh ones first
        self.uses = Counter()       # square key -> boards it has been on this game: the least shown go on first
        self.called = set()         # every anime called this game
        self.layout = None          # the round's board: square keys in reading order, None in the middle
        self.players = []           # the round's players, in seat order
        self.filled = {}            # player -> cells filled
        self.picks = {}             # player -> cell (missing: no pick yet)
        self.outcomes = {}          # player -> (cell or None, RIGHT / FREE / WRONG / None) at the reveal
        self.bingo_at = {}          # player -> the call they got bingo on
        self.new_bingos = []        # players who got bingo on this reveal
        self.call = None            # the anime called now
        self.upcoming = None        # the next call, chosen ahead so its theme can be found in time
        self.last_call = None       # the round's last call: its theme plays on through the results
        self.calls = 0              # calls this round
        self.round_index = 0
        self.results = {}           # at the round's end: player -> {"place", "points", "bingo", "filled"}
        self.awarded = True         # the results' points have gone to the scoreboard
        self.samples = None         # the lobby's sample anime and squares (see rules_samples)

    def _round_limit(self):
        return self.settings.rounds

    def _start_turn(self, now):
        if self._limits_reached():
            self.finish(now)
        else:
            self._begin_round(now)

    def _ranked(self):
        if self.phase in ("lobby", "waiting"):
            return super()._ranked()
        return [(key, seat) for key, seat in super()._ranked() if seat.played]

    # ── the round ─────────────────────────────────────────────────────────
    def _begin_round(self, now):
        players = [key for key in self.rotation if key in self._active()]
        if len(players) < self.MIN_PLAYERS:
            return
        layout = make_board(self.catalog, self.rng, self.uses)
        if layout is None:
            self.status = "This playlist can't fill a board."
            self.finish(now)
            return
        self.layout = layout
        self.uses.update(key for key in layout if key is not None)
        self.players = players
        self.filled = {key: set() for key in players}
        self.picks, self.outcomes, self.bingo_at, self.new_bingos = {}, {}, {}, []
        self.call = self.last_call = None
        self.calls = 0
        self.results, self.awarded = {}, True
        self.round_index += 1
        self._mark_played(players)
        self._choose_next()
        self._set_phase("board", now, BOARD_SECONDS)

    def _placing(self):
        """The round's players still placing: here, and without bingo."""
        active = self._active()
        return [key for key in self.players if key in active and key not in self.bingo_at]

    def _open_cells(self):
        """Squares nobody has filled yet (not the middle): the calls lean toward them."""
        taken = set().union(*self.filled.values()) if self.filled else set()
        return {cell for cell in range(CELLS) if cell != MID and cell not in taken}

    def _round_over(self):
        needed = min(bingos_needed(len(self.players)), len(self.players))
        return (len(self.bingo_at) >= needed or self.calls >= self.settings.calls
                or all(key in self.bingo_at for key in self.players))

    def _next_call(self, now):
        if self.ending_after_round and self.phase == "board":
            self.finish(now)
            return
        if self.phase == "reveal" and self._round_over():
            self._end_round(now)
            return
        card = self.upcoming if self.upcoming not in self.called else None
        card = card or next_call(self.cards, self.layout, self.called, self._open_cells(), self.rng, self.ages)
        self.upcoming = None
        if card is None:
            self._end_round(now)
            return
        self.call = self.last_call = card
        self.called.add(card)
        self.ages[card] = 0         # called in this game: the playlist's next game prefers others
        self.used_keys.append(card)
        self.calls += 1
        self.turn += 1
        self.deal += 1          # a pick tapped on the last call doesn't land on this one
        self.picks, self.outcomes, self.new_bingos = {}, {}, []
        self._choose_next()
        self._set_phase("call", now, setting="place")

    def _hurry(self, now):
        """Cut the clock short once everyone still placing has picked (picks can still move until then)."""
        if self.paused or self.phase != "call":
            return
        placing = self._placing()
        end = self._clock(now) + ALL_IN_SECONDS
        if (not placing or all(key in self.picks for key in placing)) and (self.deadline is None or self.deadline > end):
            self.deadline = end
            self._touch()

    def fits(self, card_id):
        """The cells the anime fits on this round's board."""
        squares = self.cards[card_id].squares
        return [cell for cell, key in enumerate(self.layout or ()) if key is not None and key in squares]

    def _reveal(self, now):
        fit = set(self.fits(self.call))
        self.outcomes, self.new_bingos = {}, []
        for key in self.players:
            if key in self.bingo_at:
                continue
            cell = self.picks.get(key)
            if cell is None:
                outcome = None
            elif cell == MID:
                outcome = FREE
            else:
                outcome = RIGHT if cell in fit else WRONG
            self.outcomes[key] = (cell, outcome)
            if outcome in (RIGHT, FREE):
                self.filled[key].add(cell)
                if complete_lines(self.filled[key]):
                    self.bingo_at[key] = self.calls
                    self.new_bingos.append(key)
        if self._round_over():
            self.upcoming = None
        self._set_phase("reveal", now, setting="reveal")

    def _choose_next(self):
        """Choose the next call as this one goes up, so its theme has the call and the reveal to be found in."""
        self.upcoming = next_call(self.cards, self.layout, self.called, self._open_cells(), self.rng, self.ages)

    def _end_round(self, now):
        """The round is over: rank everyone and show the places and points on the grids."""
        others = len(self.players) - 1

        def rank(key):
            return (0, self.bingo_at[key]) if key in self.bingo_at else (1, -len(self.filled[key]))

        ranks = {key: rank(key) for key in self.players}
        self.results = {}
        for key in self.players:
            place = 1 + sum(ranks[other] < ranks[key] for other in self.players)
            tied = sum(ranks[other] == ranks[key] for other in self.players)
            points = (sum(place_points(len(self.players) - spot, others, self.settings.points)
                          for spot in range(place, place + tied)) // tied) if others else 0
            self.results[key] = {"place": place, "points": points, "bingo": key in self.bingo_at,
                                 "filled": len(self.filled[key])}
        self.call, self.awarded = None, False
        self._set_phase("results", now, RESULTS_SECONDS)

    def _award(self):
        if self.awarded:
            return
        self.awarded = True
        for key in self.players:
            if self.results[key]["points"]:
                self._give(key, self.results[key]["points"])
        self.rounds += 1

    def _last_round(self):
        """Whether the round just played is the game's last: during the results, before its points are in, it counts."""
        if self.awarded:
            return self._limits_reached()
        limit = self._round_limit()
        return self.ending_after_round or bool(limit and self.rounds + 1 >= limit)

    # ── actions ───────────────────────────────────────────────────────────
    def submit(self, key, event, now):
        """Put the call on a square (cell 0-24, the middle for the wildcard). The latest pick at time's up counts."""
        if (self.phase != "call" or key not in self.players or key in self.bingo_at or key not in self._active()
                or event.get("game") != self.id or event.get("turn") != self.turn or event.get("phase") != "call"
                or self._stale_deal(event)):
            return False
        if self.deadline is not None and self._clock(now) >= self.deadline:
            return False
        cell = event.get("cell")
        if type(cell) is not int or not 0 <= cell < CELLS or cell in self.filled[key]:
            return False
        if self.picks.get(key) != cell:
            self.picks[key] = cell
            self._touch()
        self._hurry(now)
        return True

    def extend(self, event, now):
        return not self._stale_deal(event) and super().extend(event, now)

    # ── the clock ─────────────────────────────────────────────────────────
    def advance(self, now):
        if self.paused:
            self.pause(now)
        phase = self.phase
        if phase == "lobby":
            if self._lobby_start(now):
                self._start_turn(now)
        elif phase == "waiting":
            self._start_turn(now)
        elif phase in ("board", "reveal"):
            self._next_call(now)
        elif phase == "call":
            self._reveal(now)
        elif phase == "results":
            self._award()
            if self._limits_reached():
                self.finish(now)
            else:
                self._set_phase("recap", now, RECAP_SECONDS)
        elif phase == "recap":
            if self._limits_reached():
                self.finish(now)
            else:
                self._next_turn(now)

    def finish(self, now):
        """End the game. A round that reached its results keeps its points; one ended before then pays nothing."""
        if self.phase == "finished":
            return
        if self.phase == "results":
            self._award()
        self.paused = False
        self.pause_time = None
        self._set_phase("finished", now)

    # ── what everyone sees ────────────────────────────────────────────────
    def phase_status(self):
        """The scoreboard's marks while a call is up: asked, and done once they've picked a square."""
        if self.phase != "call":
            return set(), set()
        placing = self._placing()
        return ({self.seats[key].name for key in placing},
                {self.seats[key].name for key in placing if key in self.picks})

    def square_text(self, cell):
        key = self.layout[cell] if self.layout else None
        return "Wildcard" if cell == MID else self.catalog.squares[key].text if key else ""

    def turn_record(self):
        """The call just revealed, for the session log: what it fit, and what each player did (the data for judging
        how easy each square really is)."""
        if self.phase != "reveal" or not self.call:
            return None
        card = self.cards[self.call]
        fit = set(self.fits(self.call))
        players = []
        for key, (cell, outcome) in self.outcomes.items():
            before = self.filled[key] - ({cell} if outcome in (RIGHT, FREE) else set())
            players.append({"name": self.seats[key].name, "square": None if cell is None else self.square_text(cell),
                            "outcome": outcome or "skipped",
                            "open_fits": [self.square_text(spot) for spot in sorted(fit - before)]})
        return {"turn": self.turn, "round": self.round_index, "call": self.calls, "anime": card.title,
                "entry": card.metadata_entry, "tier": card.tier,
                "fits": [self.square_text(cell) for cell in sorted(fit)], "players": players,
                "bingos": [self.seats[key].name for key in self.new_bingos]}

    def round_record(self):
        """The round's board and results, for the session log."""
        order = sorted(self.players, key=lambda key: (self.results[key]["place"], self.seats[key].name.casefold()))
        return {"round": self.round_index, "calls": self.calls,
                "board": [self.square_text(cell) for cell in range(CELLS)],
                "players": [{"name": self.seats[key].name, "bingo_call": self.bingo_at.get(key), **self.results[key]}
                            for key in order]}

    def rules_samples(self):
        """For the lobby's pictures, picked once from this playlist: a well-known anime, a square it fits (one you can
        see on it, where there is one) and eight it doesn't, from different families where possible."""
        if self.samples is None:
            rng = random.Random()
            squares = self.catalog.squares
            short = [key for key in squares if len(squares[key].text.split()) <= SAMPLE_WORDS
                     and all(len(word) <= SAMPLE_WORD for word in squares[key].text.split())]
            cards = [card for card in self.pool.cards if card.squares & set(short)]
            least = min((card.tier for card in cards), default=0)
            known = [card for card in cards if card.tier == least]
            seen = [card for card in known if any(squares[key].kind == "seen" for key in card.squares & set(short))]
            card = rng.choice(seen or known) if known else None
            others = [key for key in short if card and key not in card.squares]
            if card is None or len(others) < SAMPLE_SQUARES - 1:
                self.samples = {}
                return self.samples
            fits = [key for key in short if key in card.squares]
            right = rng.choice([key for key in fits if squares[key].kind == "seen"] or fits)
            rng.shuffle(others)
            families = {squares[right].family}
            chosen = []
            for key in others:      # different families first, then whatever's left
                if squares[key].family not in families and len(chosen) < SAMPLE_SQUARES - 1:
                    chosen.append(key)
                    families.add(squares[key].family)
            chosen += [key for key in others if key not in chosen][:SAMPLE_SQUARES - 1 - len(chosen)]
            chosen.insert(SAMPLE_PICK, right)
            self.samples = {"call": self.card_view(card.id), "squares": [squares[key].text for key in chosen],
                            "pick": SAMPLE_PICK}
        return self.samples

    def card_view(self, card_id):
        card = self.cards[card_id]
        return {"id": card.id, "cover": card.cover, "title": card.title}

    def bingo_place(self, key):
        """Where a player's bingo came: 1 for the first (bingos on the same call share it)."""
        return 1 + sum(at < self.bingo_at[key] for at in self.bingo_at.values()) if key in self.bingo_at else None

    def _row(self, key, full, viewer):
        phase = self.phase
        row = {"name": self.seats[key].name, "away": key not in self._active(), "you": key == viewer,
               "filled": sorted(self.filled.get(key, ())), "bingo": self.bingo_place(key),
               "lines": complete_lines(self.filled.get(key, ())),
               "placed": phase == "call" and key in self.picks, "new_bingo": key in self.new_bingos}
        if phase == "reveal" and key in self.outcomes:
            cell, outcome = self.outcomes[key]
            row["result"] = [cell, outcome]
        if phase in ("results", "recap", "finished") and key in self.results:
            row["result_row"] = self.results[key]
        if full and phase == "call" and key not in self.bingo_at:
            row["deciding"] = key in self._active() and key not in self.picks
        return row

    def view(self, now, key=None):
        """The screen's view (key None), or a player's: the board's words come with it, everyone's grids as lists of
        filled squares, so each update stays small on the tunnel."""
        phase = self.phase
        full = key is None
        in_round = phase in self.ROUND_PHASES or (phase in ("recap", "finished") and bool(self.results))
        dealt = key in self.players
        active = self._active()
        call = self.call if phase in ("call", "reveal") else None
        revealed = phase == "reveal"
        board = None
        if self.layout and in_round:
            board = [None if cell_key is None else {"text": self.catalog.squares[cell_key].text}
                     for cell_key in self.layout]
        own = None
        if dealt and phase in self.ROUND_PHASES:
            filled = self.filled.get(key, set())
            own = {"filled": sorted(filled), "pick": self.picks.get(key, -1) if phase == "call" else -1,
                   "decided": key in self.picks, "bingo": self.bingo_place(key),
                   "can_place": (phase == "call" and key not in self.bingo_at and key in active and not self.paused
                                 and (self.remaining(now) or 0) > 0),
                   "wild": MID not in filled}
        card = self.cards[call] if call else None
        playing = call or (self.last_call if phase in ("results", "recap") else None)
        reveal_timing = None
        if revealed and key is not None:
            elapsed = self._clock(now) - self.clock_start
            reveal_timing = {"result_in": max(0.0, RESULT_AT - elapsed),
                             "bingo_in": max(0.0, BINGO_AT - elapsed) if self.new_bingos else 0.0}
        return {
            **self._base_view(now, key),
            "board": board,
            "deal": self.deal,      # the call up now: the player page sends it back with a pick
            "call": self.card_view(call) if call else None,
            "upcoming": ({"id": self.upcoming, "cover": self.cards[self.upcoming].cover}
                         if full and self.upcoming and phase in ("board", "call", "reveal") else None),
            "facts": list(card.facts) if card and revealed else [],
            "genres": card.genres if card and revealed else "",
            "fits": self.fits(call) if call and revealed else [],
            "call_number": self.calls if in_round else 0,
            "call_limit": self.settings.calls,
            "needed": min(bingos_needed(len(self.players)), len(self.players)) if self.players else 0,
            "bingos": len(self.bingo_at) if in_round else 0,
            "new_bingos": [self.seats[player].name for player in self.new_bingos] if revealed else [],
            "reveal_timing": reveal_timing,
            "players": [self._row(player, full, key) for player in self.players] if in_round else [],
            "own": own,
            "watching": key is not None and not dealt and key in self.seats and phase in self.ROUND_PHASES,
            "round_number": self.round_index,
            "lines": [list(line) for line in LINES] if full else None,
            "scoring": {"points": self.settings.points, "place": self.settings.place, "calls": self.settings.calls},
            # The lobby's pictures (the screen's alone: the player page has no use for them).
            "rules_samples": self.rules_samples() if full and phase in ("lobby", "waiting") else None,
            # The call's theme: from the call through its reveal; the last one carries on under the results and the
            # standings (and the session keeps it on under the final scoreboard).
            "playing": playing,
            "seats": [{"name": self.seats[player].name} for player in self.rotation
                      if player in active and phase in ("lobby", "waiting")],
            "last_turn": phase in ("results", "recap") and self._last_round(),
            "standings": self._standings_view(
                key, {player: result["points"] for player, result in self.results.items()}
                if phase in ("results", "recap") else None),
        }
