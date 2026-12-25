"""Rules for Timeline: one anime at a time, everyone places it on a shared timeline by the year it aired.

The timeline is a row of years; anime from the same year stack in one column, so
a repeat doesn't add a gap. The gaps between years are what players pick. A card nobody places is skipped: it
stays off the timeline and doesn't count.
"""

from collections import Counter
from dataclasses import dataclass
import random

from _app_scripts.queue_round import party_history
from _app_scripts.queue_round.party_game import ALL_IN_SECONDS, PartyGame, token_flight


TITLE = "Timeline"
MIN_PLAYERS = 1         # fine solo too
TOKEN_LINGER = 1.0      # every pick in its gap for a moment before the answer
CARDS_PER_RECAP = 5     # completed placements, including ones nobody scored on
RECAP_SECONDS = 5       # time to show the standings before the next card
SAMPLE_CARDS = 4        # the lobby's pictures: a timeline of three years and the anime placed on it


def tokens_seconds(count):
    """How long the picks stage lasts: the tokens fly to their gaps, then a short look."""
    return token_flight(count) + TOKEN_LINGER if count else TOKEN_LINGER


@dataclass(frozen=True)
class Settings:
    pick: int = 30          # seconds to place each card
    reveal: int = 6         # seconds the answer shows before the next card
    start_cards: int = 1    # cards already on the timeline when the game starts
    cards: int = 0          # cards dealt before the game ends; 0 plays on until the host stops it
    target: int = 0         # the game ends once someone reaches this score; 0 for none
    tiebreak: bool = False  # a tie for the lead at the end plays on, a card at a time, until someone's ahead
    correct: int = 1        # points for the gap the card belongs in (about a lightning round's worth per card)
    close: int = 0          # points for one gap off; it still shows, in amber, when it's worth nothing


@dataclass(frozen=True)
class Card:
    id: str
    title: str
    cover: str
    year: int
    season: str = ""        # e.g. "Fall 2009", shown once the card is on the timeline
    tracks: tuple[str, ...] = ()
    metadata_entry: str | None = None
    tier: int = 0           # popularity group (easy, medium, hard); dealing takes turns between them
    key: str = ""           # the anime's lasting name (its MAL id), for the playlist's history


class Game(PartyGame):
    DROP_IN_ACTION_PHASES = ("place",)
    ACTION_PHASES = ("place",)     # the host can add time to these
    MIN_PLAYERS = MIN_PLAYERS
    ROUND_NOUN = "card"
    OPENING_PHASES = ("place",)

    def __init__(self, cards, settings, *, rng=None, recent=None):
        super().__init__(settings, rng=rng)
        self.cards = {card.id: card for card in cards}
        self.tiers = {}             # popularity group -> its cards still to deal, shuffled, the freshest dealt first
        for card in self.cards.values():
            self.tiers.setdefault(card.tier, []).append(card.id)
        for tier, pile in self.tiers.items():
            self.rng.shuffle(pile)      # recent: {key: age} of anime the last games on this playlist dealt
            self.tiers[tier] = party_history.freshest_last(pile, self.key_of, recent or {})
        self.dealt = Counter()      # cards dealt from each group, to keep them even
        self.timeline = []          # placed cards, oldest year first; same-year cards stack in one column
        self.current = None         # the card being placed
        self.upcoming = None        # the next card, drawn early so its cover is ready
        self.picks = {}             # player -> gap between year columns (0 is before the first)
        self.reveal_stage = None    # "tokens", then "answer"
        self.correct = range(0)     # gaps the current card belongs in (both sides of its year, if it's there)
        self.inserted = None        # the year column the current card went into, once answered
        self.stacked = False        # ...and whether it joined a year already on the timeline
        self.results = {}           # player -> points for the current card
        self.recap_points = Counter()   # player -> points since the last standings recap
        self.outcomes = {}          # player -> "correct", "close" (one off) or None, for the current card
        self._place_starting_cards(max(1, settings.start_cards))
        self.upcoming = self._draw()
        self.samples = None         # the lobby's sample timeline and anime (see rules_samples)

    def _place_starting_cards(self, count):
        """The cards on the timeline at the start: well-known ones spread evenly across the deck's years
        (one from near the middle year when it's just one), in different years where possible."""
        if not self.cards:
            return
        years = sorted(card.year for card in self.cards.values())
        for index in range(count):
            wanted = years[round((index + 1) * (len(years) - 1) / (count + 1))]
            tier = next((tier for tier in sorted(self.tiers) if self.tiers[tier]), None)
            if tier is None:
                break
            taken = {self.cards[card].year for card in self.timeline}
            pick = min(self.tiers[tier][-24:], key=lambda card: (self.cards[card].year in taken,
                                                                 abs(self.cards[card].year - wanted)))
            self.tiers[tier].remove(pick)
            self.timeline.append(pick)
        self.timeline.sort(key=lambda card: self.cards[card].year)

    def update_settings(self, **values):
        """Lobby settings; a new number of starting cards re-deals them (the old ones go back in the deck)."""
        before = self.settings.start_cards
        if not super().update_settings(**values):
            return False
        if self.settings.start_cards != before:
            for card in self.timeline:
                pile = self.tiers.setdefault(self.cards[card].tier, [])
                pile.insert(self.rng.randrange(len(pile) + 1), card)
            self.timeline = []
            self._place_starting_cards(max(1, self.settings.start_cards))
        return True

    # ── dealing ───────────────────────────────────────────────────────────
    def key_of(self, card_id):
        card = self.cards[card_id]
        return card.key or card.title

    def _draw(self):
        """The next card, from whichever popularity group has had the fewest so far."""
        groups = [tier for tier, pile in self.tiers.items() if pile]
        if not groups:
            return None
        fewest = min(self.dealt[tier] for tier in groups)
        tier = self.rng.choice(sorted(tier for tier in groups if self.dealt[tier] == fewest))
        self.dealt[tier] += 1
        return self.tiers[tier].pop()

    def columns(self):
        """The timeline as year columns: [(year, [card ids])], oldest first."""
        out = []
        for card in self.timeline:
            year = self.cards[card].year
            if out and out[-1][0] == year:
                out[-1][1].append(card)
            else:
                out.append((year, [card]))
        return out

    def _gaps_for(self, year):
        """The gaps a card of this year fits: between the years either side of it, or either side of its
        own year's column when that's already there."""
        years = [column_year for column_year, _cards in self.columns()]
        low = sum(other < year for other in years)
        return range(low, low + 2) if year in years else range(low, low + 1)

    # ── turns ─────────────────────────────────────────────────────────────
    def round_number(self):
        """The card on show: every card dealt counts, but for skipped ones."""
        if not self.turn:
            return 0
        return self.rounds + (self.phase in ("waiting", "place") or (self.phase == "reveal" and self.reveal_stage == "tokens"))

    def _round_limit(self):
        return self.settings.cards

    def _game_over(self):
        return self._limits_reached() or self.upcoming is None

    def _start_turn(self, now):
        eligible = self._active()
        if len(eligible) < self.MIN_PLAYERS:
            return
        if self._game_over():
            self.finish(now)
            return
        if self.turn == 0:          # the starting cards are on show from now
            self.used_keys.extend(self.key_of(card) for card in self.timeline)
        self.current, self.upcoming = self.upcoming, self._draw()
        self.used_keys.append(self.key_of(self.current))
        self.turn += 1
        self.picks = {}
        self.results = {}
        self.outcomes = {}
        self.inserted = None
        self.stacked = False
        self.reveal_stage = None
        self.correct = range(0)
        self._mark_played(eligible)
        self._set_phase("place", now, setting="pick")

    def _hurry(self, now):
        """Cut the clock short once everyone playing has placed the card."""
        if self.paused or self.phase != "place" or not self.picks:
            return
        end = now + ALL_IN_SECONDS
        if not (self._active() - self.picks.keys()) and (self.deadline is None or self.deadline > end):
            self.deadline = end
            self._touch()

    def submit(self, key, event, now):
        # Pausing only stops the clock: players can still place the card.
        if (key not in self._active() or self.phase != "place" or event.get("game") != self.id
                or event.get("turn") != self.turn or event.get("phase") != self.phase):
            return False
        if self.deadline is not None and self._clock(now) >= self.deadline:
            return False
        gap = event.get("gap")
        if type(gap) is not int or not 0 <= gap <= len(self.columns()):
            return False
        self.picks[key] = gap
        self.seats[key].played = True
        self._hurry(now)
        self._touch()
        return True

    def advance(self, now):
        if self.paused:
            self.pause(now)
        if self.phase == "lobby":
            if self._lobby_start(now):      # the host's start: a countdown, or at once if it's counting
                self._start_turn(now)
        elif self.phase == "waiting":
            self._start_turn(now)
        elif self.phase == "place" and not self.picks:
            self._skip_turn(now, "Card skipped: nobody placed it.")
        elif self.phase == "place":
            self._reveal(now)
        elif self.phase == "reveal" and self.reveal_stage == "tokens":
            self._answer(now)
        elif self.phase in ("reveal", "recap") and self._game_over():
            self.finish(now)
        elif self.phase == "reveal" and self.rounds % CARDS_PER_RECAP == 0:
            self._set_phase("recap", now, RECAP_SECONDS)
        else:
            if self.phase == "recap":
                self.recap_points.clear()
            self._next_turn(now)

    def _reveal(self, now):
        """Every pick flies to its gap first; the answer follows."""
        self.correct = self._gaps_for(self.cards[self.current].year)
        self.reveal_stage = "tokens"
        self._set_phase("reveal", now, tokens_seconds(len(self.picks)))

    def _answer(self, now):
        correct = self.correct
        close = {correct.start - 1, correct.stop}
        self.results, self.outcomes = {}, {}
        for key, gap in self.picks.items():
            outcome = "correct" if gap in correct else "close" if gap in close else None
            points = {"correct": self.settings.correct, "close": self.settings.close}.get(outcome, 0)
            self.outcomes[key] = outcome
            self.results[key] = points
            if points:
                self._give(key, points)
                self.recap_points[key] += points
        year = self.cards[self.current].year
        self.stacked = len(correct) == 2            # its year was already there: it joins that column
        self.inserted = correct.start
        # Into the timeline after the cards from the same year or earlier, so it tops its year's stack.
        at = sum(self.cards[card].year <= year for card in self.timeline)
        self.timeline.insert(at, self.current)
        self.rounds += 1
        self.reveal_stage = "answer"
        self._set_phase("reveal", now, setting="reveal")

    def finish(self, now):
        if self.phase == "finished":
            return
        self.paused = False
        self.pause_time = None
        self._set_phase("finished", now)

    # ── what everyone sees ────────────────────────────────────────────────
    def phase_status(self):
        """Return (names asked to act, names who have) for the scoreboard's ? and check marks."""
        if self.phase != "place":
            return set(), set()
        active = self._active()
        return ({self.seats[key].name for key in self.rotation if key in active},
                {self.seats[key].name for key in self.picks})

    def turn_record(self):
        """Summarise the card for the session log once it's been answered."""
        if self.reveal_stage != "answer" and not (self.phase == "finished" and self.inserted is not None):
            return None
        card = self.cards[self.current]
        names = {key: self.seats[key].name for key in self.picks}
        return {
            "turn": self.turn,
            # Nested on purpose: a top-level "filename" would count the turn as a played theme.
            "anime": {"title": card.title, "entry": card.metadata_entry, "year": card.year, "season": card.season},
            "correct": [names[key] for key, outcome in self.outcomes.items() if outcome == "correct"],
            "close": [names[key] for key, outcome in self.outcomes.items() if outcome == "close"],
            "points": {names[key]: points for key, points in self.results.items() if points},
        }

    def rules_samples(self):
        """For the lobby's pictures, picked once: three well-known anime from different years on a timeline and one
        to place between two of them. They leave the deck, years and all, so none is dealt knowing its year."""
        if self.samples is None:
            rng = random.Random()
            self.samples = {}
            for tier in sorted(self.tiers):
                pile = self.tiers[tier]
                by_year = {}
                for card in pile[:max(SAMPLE_CARDS, len(pile) // 2)]:      # the next to be dealt are kept
                    by_year.setdefault(self.cards[card].year, []).append(card)
                if len(by_year) < SAMPLE_CARDS:
                    continue
                picked = sorted((rng.choice(by_year[year]) for year in rng.sample(sorted(by_year), SAMPLE_CARDS)),
                                key=lambda card: self.cards[card].year)
                for card in picked:
                    pile.remove(card)
                place = rng.randrange(1, SAMPLE_CARDS - 1)
                timeline = picked[:place] + picked[place + 1:]
                self.samples = {"timeline": [self.card_view(card, dated=True) for card in timeline],
                                "card": self.card_view(picked[place], dated=True), "correct": place}
                break
        return self.samples

    def card_view(self, card_id, dated=False):
        card = self.cards[card_id]
        view = {"id": card.id, "title": card.title, "cover": card.cover}
        if dated:
            view.update(year=card.year, season=card.season)
        return view

    def view(self, now, key=None):
        answered = self.phase == "reveal" and self.reveal_stage == "answer"
        revealing = self.phase == "reveal"
        recap = self.phase == "recap"
        shown_points = self.recap_points if recap else Counter(self.results) if answered else None
        active = self._active()
        playing_now = key in active
        columns = [{"year": year, "cards": [self.card_view(card, dated=True) for card in cards]}
                   for year, cards in self.columns()]
        picks, ballots = [], []
        if self.phase == "place":
            # Who has placed the card, not where: that waits for the reveal.
            ballots = [{"name": self.seats[player].name, "voted": player in self.picks}
                       for player in self.rotation if player in active or player in self.picks]
        elif revealing:
            ballots = [{"name": self.seats[player].name, "voted": True} for player in self.rotation if player in self.picks]
            picks = [{"name": self.seats[player].name, "gap": self.picks[player],
                      "points": self.results.get(player) if answered else None,
                      "outcome": self.outcomes.get(player) if answered else None}
                     for player in self.rotation if player in self.picks]
        # Gaps as they were when the picks were made: one fewer column if the card started a new year.
        gaps = len(columns) + (0 if not answered or self.stacked else -1)
        correct = list(self.correct) if answered else []
        close = [gap for gap in (self.correct.start - 1, self.correct.stop) if answered and 0 <= gap <= gaps]
        waiting_for = [self.seats[player].name for player in self.rotation
                       if self.phase == "place" and player in active and player not in self.picks]
        return {
            **self._base_view(now, key),
            "cards_total": self.settings.cards,
            "timeline": columns,
            "card": self.card_view(self.current, dated=answered) if self.current and self.phase in ("place", "reveal")
            else None,
            "inserted": self.inserted if answered else None,     # the year column the card went into, once answered
            "stacked": self.stacked if answered else False,      # ...onto a year that was already there
            "reveal_stage": self.reveal_stage if revealing else None,
            "playing": self.current if self.phase in ("place", "reveal", "recap") else None,   # its theme plays on
            "between": answered,                                 # the countdown reads "next in…"
            # ...or "end in…" when the final standings come next.
            "last_turn": (recap or answered) and self._game_over(),
            "ballots": ballots, "picks": picks, "correct": correct, "close": close,
            "scoring": {"correct": self.settings.correct, "close": self.settings.close},
            "picked": len(self.picks), "waiting_for": waiting_for,
            # Who was correct or one off, even when one off scores nothing.
            "awards": [{"name": self.seats[player].name, "points": self.results[player], "outcome": self.outcomes[player]}
                       for player in self.rotation if answered and self.outcomes.get(player)],
            "own_pick": self.picks.get(key), "own_points": self.results.get(key) if answered else None,
            "own_outcome": self.outcomes.get(key) if answered else None,
            "can_pick": playing_now and self.phase == "place",
            "seats": [{"name": self.seats[player].name} for player in self.rotation
                      if player in active and self.phase == "lobby"],
            "standings": self._standings_view(key, shown_points),
            "rules_samples": self.rules_samples() if key is None and self.phase == "lobby" else None,
        }
