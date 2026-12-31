"""Bingo cards during regular themes: the rules, with no screen or web server (bingo_cards wires them in).

Each player has their own 5×5 card of Bingo's squares, made by bingo_board from the playlist being played. While a
regular theme plays, a player puts it on one square they think it fits; they can move it until the anime's info shows
(the title-only popup doesn't count). The reveal checks every pick against the anime's own details: a right one fills,
a wrong one doesn't. Five in a row finishes the card: the bonus plus 1 for every 2 filled squares (the wildcard
counts, an odd one over doesn't), and a new card. The host can score every card at once (1 for every 2 filled
squares, no bonus), which deals everyone a new card.

Cards are saved by player name with their squares written out in full, so a card never changes: not when the
playlist does, and not when the square list is edited.
"""

import random
from dataclasses import dataclass, field

from _app_scripts.queue_round.bingo_board import CELLS, MID, Square, complete_lines, fits, make_board


IDLE, THEME, REVEAL = "idle", "theme", "reveal"     # no theme open; a theme open for picks; its picks checked
RIGHT, WRONG, FREE = "right", "wrong", "free"       # a pick's outcome (FREE: the wildcard middle)
VERSION = 1
BONUS = 5           # the default bonus for a finished card (a setting)
SQUARES_PER_POINT = 2   # filled squares a point; an odd one over scores nothing (the user, 2026-12-26: 1 a square paid
                        # too much, and whole points only)


def square_points(filled):
    """What a card's filled squares are worth, without the bonus."""
    return filled // SQUARES_PER_POINT


@dataclass
class Card:
    number: int                 # the player's how-manyth card
    squares: list               # 25 Squares in reading order, None in the wildcard middle
    filled: set = field(default_factory=set)
    themes: int = 0             # themes revealed on it while its player was there

    def lines(self):
        return complete_lines(self.filled)

    def points(self, bonus):
        return bonus + square_points(len(self.filled))


def square_json(square):
    if square is None:
        return None
    return {"key": square.key, "text": square.text, "family": square.family, "kind": square.kind,
            "rule": [[list(must) for must in alternative] for alternative in square.rule]}


def square_from(raw):
    if raw is None:
        return None
    rule = tuple(tuple((str(kind), str(value)) for kind, value in alternative) for alternative in raw["rule"])
    return Square(str(raw["key"]), str(raw["text"]), str(raw.get("family", "")), str(raw.get("kind", "trivia")), rule)


def card_json(card):
    return {"number": card.number, "squares": [square_json(square) for square in card.squares],
            "filled": sorted(card.filled), "themes": card.themes}


def card_from(raw):
    squares = [square_from(square) for square in raw["squares"]]
    if len(squares) != CELLS or squares[MID] is not None or any(s is None for i, s in enumerate(squares) if i != MID):
        raise ValueError("a saved card needs 24 squares and the wildcard middle")
    filled = {cell for cell in raw.get("filled", ()) if type(cell) is int and 0 <= cell < CELLS}
    return Card(int(raw["number"]), squares, filled, int(raw.get("themes", 0)))


@dataclass
class Result:
    """One player's pick at a reveal."""
    name: str
    cell: int | None            # None: no pick
    outcome: str | None         # RIGHT, WRONG, FREE or None (no pick)
    fits: list                  # the open cells the anime fitted on their card (before the pick), for the page
    finished: Card | None = None    # the card it finished, as it was
    points: int = 0


class Cards:
    """Everyone's cards, the open theme and its picks."""

    def __init__(self, *, rng=None, bonus=BONUS):
        self.rng = rng or random.Random()
        self.bonus = bonus
        self.catalog = None             # the playlist's measured squares (bingo_board.Catalog), for new cards
        self.cards = {}                 # name -> Card
        self.numbers = {}               # name -> the number of their latest card
        self.uses = {}                  # square key -> new cards it has been on, so the least shown go on first
        self.phase = IDLE
        self.token = None               # the open theme's id, so a late pick can't land on the next one
        self.title = ""
        self.facts = None               # the open theme's anime (bingo_board.Facts)
        self.picks = {}                 # name -> cell
        self.results = {}               # name -> Result, from the last reveal
        self.dirty = False              # cards changed since the last save

    # ── cards ─────────────────────────────────────────────────────────────
    def card_for(self, name):
        """A player's card, dealing a new one if they have none and the playlist can make one (None if not)."""
        card = self.cards.get(name)
        if card is None and self.catalog is not None:
            card = self._deal(name)
        return card

    def _deal(self, name):
        layout = make_board(self.catalog, self.rng, self.uses)
        if layout is None:
            return None
        for key in layout:
            if key is not None:
                self.uses[key] = self.uses.get(key, 0) + 1
        number = self.numbers.get(name, 0) + 1
        self.numbers[name] = number
        card = Card(number, [None if key is None else self.catalog.squares[key] for key in layout])
        self.cards[name] = card
        self.dirty = True
        return card

    def forget(self, name):
        """Leave a player without a card: the next card_for deals a new one."""
        if self.cards.pop(name, None) is not None:
            self.dirty = True
        self.picks.pop(name, None)

    # ── a theme ───────────────────────────────────────────────────────────
    def open_theme(self, token, facts, title):
        """A regular theme starts. The same theme again (a restart) keeps its picks, and after its reveal stays
        revealed (the title is known); another theme discards them."""
        if self.phase in (THEME, REVEAL) and token == self.token:
            return False
        self.phase, self.token, self.facts, self.title = THEME, token, facts, title
        self.picks, self.results = {}, {}
        return True

    def close_theme(self):
        """No regular theme to play on (a lightning round, a party game, a theme with no details): picks go."""
        changed = self.phase != IDLE or self.picks
        self.phase, self.token, self.facts, self.title = IDLE, None, None, ""
        self.picks, self.results = {}, {}
        return changed

    def pick(self, name, token, cell):
        """Put the open theme on a square; True if it took. Moving it is another pick."""
        card = self.cards.get(name)
        if (self.phase != THEME or token != self.token or card is None or type(cell) is not int
                or not 0 <= cell < CELLS or cell in card.filled):
            return False
        self.picks[name] = cell
        return True

    def fits_on(self, card):
        """The cells on a card the open theme's anime fits, filled or not (the wildcard always)."""
        found = {MID}
        if self.facts is not None:
            found |= {cell for cell, square in enumerate(card.squares)
                      if square is not None and fits(square, self.facts)}
        return found

    def reveal(self, present):
        """The info shows: check every pick. present: the names on the player page now (their cards count the
        theme). Returns the Results, finishers included; a finished card is replaced by a new one."""
        if self.phase != THEME:
            return []
        self.phase = REVEAL
        results = []
        for name in sorted(set(present) | set(self.picks)):
            card = self.cards.get(name)
            if card is None:
                continue
            if name in present:
                card.themes += 1
                self.dirty = True
            fit = self.fits_on(card)
            cell = self.picks.get(name)
            outcome = None
            if cell is not None:
                outcome = FREE if cell == MID else RIGHT if cell in fit else WRONG
                if outcome != WRONG:
                    card.filled.add(cell)
                    self.dirty = True
            result = Result(name, cell, outcome, sorted(fit - card.filled - {cell} if cell is not None else
                                                        fit - card.filled))
            if outcome in (RIGHT, FREE) and card.lines():
                result.finished = card
                result.points = card.points(self.bonus)
                self.cards.pop(name)
                self.card_for(name)
            self.results[name] = result
            results.append(result)
        return results

    def score_all(self, names):
        """The host scores these players' cards: 1 for every 2 filled squares, no bonus. Each gets a new card.
        Returns [(name, card, points)] for the cards worth any points."""
        scored = []
        for name in sorted(names):
            card = self.cards.get(name)
            if card is None:
                continue
            if square_points(len(card.filled)):
                scored.append((name, card, square_points(len(card.filled))))
            self.cards.pop(name)
            self.picks.pop(name, None)
            self.results.pop(name, None)
            self.dirty = True
            self.card_for(name)
        return scored

    def clear_all(self):
        """Every card goes, with no points; the next card_for deals each player a new one. Returns how many."""
        cleared = len(self.cards)
        self.cards, self.picks, self.results = {}, {}, {}
        self.dirty = True
        return cleared

    # ── the player page ───────────────────────────────────────────────────
    def view(self, name, *, made=True):
        """What a player's page shows. made: False while the playlist's squares are still being measured."""
        card = self.card_for(name)
        scoring = {"bonus": self.bonus, "per_point": SQUARES_PER_POINT}     # for the rules box
        if card is None:
            return {"on": True, "card": None, "waiting": not made, **scoring}
        view = {"on": True, "phase": self.phase, "theme": self.token, **scoring,
                "card": {"number": card.number,
                         "squares": [None if square is None else square.text for square in card.squares],
                         "filled": sorted(card.filled), "lines": card.lines()},
                "pick": self.picks.get(name)}
        result = self.results.get(name)
        if self.phase == REVEAL and result is not None:
            shown = result.finished or card
            view["result"] = {"cell": result.cell, "outcome": result.outcome, "fits": result.fits,
                              "title": self.title,
                              "square": (shown.squares[result.cell].text if result.cell not in (None, MID)
                                         else "WILD" if result.cell == MID else None)}
            if result.finished is not None:
                finished = result.finished
                view["finished"] = {"number": finished.number, "points": result.points,
                                    "filled": sorted(finished.filled), "lines": finished.lines(),
                                    "themes": finished.themes, "bonus": self.bonus,
                                    "squares": [None if square is None else square.text
                                                for square in finished.squares]}
        return view

    # ── saving ────────────────────────────────────────────────────────────
    def to_json(self):
        return {"version": VERSION, "cards": {name: card_json(card) for name, card in self.cards.items()},
                "numbers": dict(self.numbers)}

    def load_json(self, raw):
        """Saved cards; one that can't be read is dropped (its player gets a new card)."""
        self.cards, self.numbers = {}, {}
        if not isinstance(raw, dict):
            return
        for name, number in (raw.get("numbers") or {}).items():
            if isinstance(name, str) and type(number) is int and number >= 0:
                self.numbers[name] = number
        for name, saved in (raw.get("cards") or {}).items():
            try:
                card = card_from(saved)
            except (KeyError, TypeError, ValueError):
                continue
            self.cards[str(name)] = card
            self.numbers[str(name)] = max(self.numbers.get(str(name), 0), card.number)
