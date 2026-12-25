"""Rules for Not This Year: No Thanks! where each card is an anime, and its number is the year it aired, hidden while
it's up.

A deck (a round) is one anime for each of the last 33 years (not_this_year_deck). Nine are set aside unseen and the
other 24 turn up one at a time. On your turn you take the anime, with every chip on it, or pass: put a chip on it, and
it moves on to the next player. With no chips you have to take it. Whoever takes it sees its
year with everyone else, and turns up the next one. Time's up passes for you if you have a chip, and takes if you
don't; an away player's turn does the same after a short beat, so nobody wins by being away.

Old anime are cheap and new ones expensive: the oldest year costs 3 and each year after it one more. A run of years
in a row costs only its oldest.

Show the years (a setting, to learn the rules): each anime's year and cost show while it's up, so it plays as No
Thanks! with anime, and a take has no year to roll in. It's fixed for a deck, so turning it off mid-game hides the
years from the next deck on. At the end of the deck, the years set aside are shown, then everyone's chips, the
secret all deck, from the highest score down to the winner: each run's oldest card added up, minus chips. Lowest
wins. The deck pays by finishing order: first place gets the points setting, last gets nothing, and the places
between are spread evenly to the nearest point. Ties share the average points for their occupied places, rounded
down. A deck
the host ends early pays nothing. Players who arrive during a deck play from the next one.
"""

from dataclasses import dataclass
import random

from _app_scripts.queue_round.not_this_year_deck import LOWEST, SET_ASIDE, YEARS, cards_total, cost, deal, runs
from _app_scripts.queue_round.party_game import PartyGame, place_points


TITLE = "Not This Year"
MIN_PLAYERS = 3
DEAL_SECONDS = 3.0      # a new deck: who starts it, the chips dealt
FIRST_TURN_EXTRA = 5    # extra time to recognize the newly dealt anime
AWAY_SECONDS = 1.2      # an away player's turn plays itself after this beat, so the screen still shows it
OUT_TIME = 2.2          # the end: the years set aside flip into the ruler...
COUNT_EACH = 1.6        # ...then each player's chips, from the highest score down...
COUNT_HOLD = 5.0        # ...then the places and points
RESULTS_SECONDS = 8.0   # the overall standings between decks
YEAR_AT = 1.8           # seconds into a take when the screen's odometer lands the year; the player page holds it back
                        # until then, so nobody reads it there first
OPEN_YEAR_AT = 0.6      # ...with the years shown there's nothing to roll in: the info comes once the pile's swept up


def year_at(open_years):
    """Seconds into a take when its year is out on the screen (the info popup and the ruler wait for it)."""
    return OPEN_YEAR_AT if open_years else YEAR_AT


def chips_for(players):
    """No Thanks!'s chips: 11 each for 3 to 5 players, 9 at 6, 7 at 7, then 6 at 8 and 5 from 9 on."""
    return 11 if players <= 5 else {6: 9, 7: 7, 8: 6}.get(players, 5)


def count_seconds(players):
    return OUT_TIME + COUNT_EACH * players + COUNT_HOLD


@dataclass(frozen=True)
class Settings:
    rounds: int = 0         # decks per game; 0 plays on until the host ends it
    turn: int = 10          # seconds for each turn, plus FIRST_TURN_EXTRA on a new anime
    reveal: int = 5         # seconds on each take: the year rolls in, then the title and the anime's info
    points: int = 8         # first place's points in a deck; the places after get evenly less, down to 0 for last
    open_years: bool = False    # each anime's year shows while it's up: a way to learn the rules (from the next deck)


class Game(PartyGame):
    ACTION_PHASES = ("turn",)       # the host can add time to these
    MIN_PLAYERS = MIN_PLAYERS
    ROUND_PHASES = ("deal", "turn", "reveal", "count")
    ROUND_NOUN = "deck"
    END_AFTER_NOUN = "deck"

    def __init__(self, pool, settings, *, rng=None, past=None):
        super().__init__(settings, rng=rng)
        self.pool = pool
        self.first = pool.first
        self.cards = {card.id: card for card in pool.cards}
        self.ages = dict(past or {})    # card id -> age of when it was last shown (1 the latest): fresh ones first
        self.players = []           # the deck's players, in turn order
        self.chips = {}             # player -> chips (secret until the count)
        self.taken = {}             # player -> card ids, in the order they took them
        self.deck = []              # card ids still to turn up: the last is next
        self.out = []               # the cards set aside, unseen until the end
        self.current = None         # the anime up now
        self.pile = 0               # chips on it
        self.seat = 0               # whose turn: an index into players
        self.starter = None         # who started the last deck
        self.passes = 0             # passes on the anime up now
        self.last = None            # the last move, for the screen: {"kind": "pass" or "take", ...}
        self.deck_index = 0
        self.results = {}           # at the count: player -> {"cards", "chips", "score", "place", "points"}
        self.order = []             # the count's order: the highest score first, the winner last
        self.awarded = True         # the count's points have gone to the scoreboard
        self.open_years = False     # this deck shows each anime's year while it's up (the setting, as the deck began)
        self.was_open = False       # ...and the deck before it did
        self.samples = None         # the lobby's sample anime (see rules_samples)

    def _round_limit(self):
        return self.settings.rounds

    def _start_turn(self, now):
        if self._limits_reached():
            self.finish(now)
        else:
            self._begin_deck(now)

    def _ranked(self):
        if self.phase in ("lobby", "waiting"):
            return super()._ranked()
        return [(key, seat) for key, seat in super()._ranked() if seat.played]

    # ── the deck ──────────────────────────────────────────────────────────
    def _begin_deck(self, now):
        players = [key for key in self.rotation if key in self._active()]
        if len(players) < self.MIN_PLAYERS:
            return
        chosen = deal(self.pool.cards, self.first, self.rng, self.ages)
        cards = [chosen[year] for year in sorted(chosen)]
        self.rng.shuffle(cards)
        for card_id in cards:
            self.ages[card_id] = 0      # dealt in this game: the next deck prefers others
        self.out, self.deck = cards[:SET_ASIDE], cards[SET_ASIDE:]
        self.players = players
        self.chips = {key: chips_for(len(players)) for key in players}
        self.taken = {key: [] for key in players}
        self.starter = self.rng.randrange(len(players)) if self.starter is None else (self.starter + 1) % len(players)
        self.seat = self.starter
        self.current, self.pile, self.passes, self.last = None, 0, 0, None
        self.results, self.order, self.awarded = {}, [], True
        self.deck_index += 1
        self.was_open, self.open_years = self.open_years, self.settings.open_years
        self._mark_played(players)
        self._set_phase("deal", now, DEAL_SECONDS)

    def _player(self):
        return self.players[self.seat] if self.players else None

    def _next_card(self, now):
        if self.ending_after_round and self.phase == "deal":
            self.finish(now)
            return
        if not self.deck:
            self._count(now)
            return
        self.current = self.deck.pop()
        self.pile, self.passes = 0, 0
        self.turn += 1
        self.used_keys.append(self.current)
        self._start_move(now)

    def _start_move(self, now):
        """A player's turn on the anime up now: their clock, or a short beat if they're away."""
        self.deal += 1          # a tap meant for the turn before doesn't land on this one
        if self._player() in self._active():
            extra = FIRST_TURN_EXTRA if not self.passes else 0
            self._set_phase("turn", now, self.settings.turn + extra, setting="turn")
            self.clock_extra = extra  # keep the new-card bonus when the host changes the turn time
        else:
            self._set_phase("turn", now, AWAY_SECONDS)

    def _hurry(self, now):
        """The player whose turn it is has left or sat out: their turn plays itself after the short beat."""
        if self.phase != "turn" or self.paused or self._player() in self._active():
            return
        end = self._clock(now) + AWAY_SECONDS
        if self.deadline is None or self.deadline > end:
            self.deadline = end
            self._touch()

    def _move(self, choice, now, auto=False):
        key = self._player()
        if choice == "pass":
            self.chips[key] -= 1
            self.pile += 1
            self.passes += 1
            self.last = {"kind": "pass", "player": key, "pile": self.pile, "auto": auto}
            self.seat = (self.seat + 1) % len(self.players)
            self._start_move(now)
            return
        self.chips[key] += self.pile
        self.taken[key].append(self.current)
        self.last = {"kind": "take", "player": key, "card": self.current, "chips": self.pile,
                     "passes": self.passes, "auto": auto}
        self._set_phase("reveal", now, setting="reveal")

    def _count(self, now):
        """The deck is over: score it, then the count shows the years set aside and everyone's chips."""
        scores = {key: cards_total(self._years(key), self.first) - self.chips[key] for key in self.players}
        others = len(self.players) - 1
        self.results = {}
        for key in self.players:
            place = 1 + sum(scores[other] < scores[key] for other in self.players)
            tied = sum(score == scores[key] for score in scores.values())
            points = sum(place_points(len(self.players) - rank, others, self.settings.points)
                         for rank in range(place, place + tied)) // tied
            self.results[key] = {"cards": scores[key] + self.chips[key], "chips": self.chips[key],
                                 "score": scores[key], "place": place,
                                 "points": points}
        self.order = sorted(self.players, key=lambda key: (-scores[key], self.seats[key].name.casefold()))
        self.current, self.awarded = None, False
        self._set_phase("count", now, count_seconds(len(self.players)))

    def _award(self):
        """The count's points go to the scoreboard once the count has shown them (or the game ends during it)."""
        if self.awarded:
            return
        self.awarded = True
        for key in self.players:
            if self.results[key]["points"]:
                self._give(key, self.results[key]["points"])
        self.rounds += 1

    def _last_deck(self):
        """Whether the deck just played is the game's last: during the count, before its points are in, it counts."""
        if self.awarded:
            return self._limits_reached()
        limit = self._round_limit()
        return self.ending_after_round or bool(limit and self.rounds + 1 >= limit)

    def _years(self, key):
        return [self.cards[card_id].year for card_id in self.taken.get(key, ())]

    # ── actions ───────────────────────────────────────────────────────────
    def submit(self, key, event, now):
        """Take it, or pass: only the player whose turn it is, on this turn, before time's up. A pass
        needs a chip. Final once it lands."""
        if (self.phase != "turn" or self.paused or key != self._player() or key not in self._active()
                or event.get("game") != self.id or event.get("turn") != self.turn or event.get("phase") != "turn"
                or self._stale_deal(event)):
            return False
        if self.deadline is not None and now >= self.deadline:
            return False
        choice = event.get("choice")
        if choice not in ("take", "pass") or (choice == "pass" and self.chips[key] <= 0):
            return False
        self._move(choice, now)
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
        elif phase in ("deal", "reveal"):
            self._next_card(now)
        elif phase == "turn":       # time's up: pass with a chip, take without one
            self._move("pass" if self.chips[self._player()] > 0 else "take", now, auto=True)
        elif phase == "count":
            self._award()
            if self._limits_reached():
                self.finish(now)
            else:
                self._set_phase("recap", now, RESULTS_SECONDS)
        elif phase == "recap":
            if self._limits_reached():
                self.finish(now)
            else:
                self._next_turn(now)

    def finish(self, now):
        """End the game. A deck that reached its count keeps its points; one ended before then pays nothing."""
        if self.phase == "finished":
            return
        if self.phase == "count":
            self._award()
        self.paused = False
        self.pause_time = None
        self._set_phase("finished", now)

    # ── what everyone sees ────────────────────────────────────────────────
    def phase_status(self):
        return set(), set()

    def turn_record(self):
        """The anime just taken, for the session log."""
        if self.phase != "reveal" or not self.last or self.last["kind"] != "take":
            return None
        card = self.cards[self.last["card"]]
        return {"turn": self.turn, "deck": self.deck_index, "anime": card.title, "entry": card.metadata_entry,
                "year": card.year, "taker": self.seats[self.last["player"]].name, "chips": self.last["chips"],
                "passes": self.last["passes"], "timed_out": self.last["auto"], "tier": card.tier}

    def deck_record(self):
        """The deck's count, for the session log."""
        return {"deck": self.deck_index, "open_years": self.open_years,
                "players": [{"name": self.seats[key].name, "years": sorted(self._years(key)), **self.results[key]}
                            for key in self.order],
                "set_aside": sorted(self.cards[card_id].year for card_id in self.out)}

    def card_view(self, card_id, *, title=True, year=True):
        card = self.cards[card_id]
        view = {"id": card.id, "cover": card.cover, "title": card.title if title else ""}
        if year:
            view["year"] = card.year
        return view

    def rules_samples(self):
        """Anime for the lobby's pictures, picked once from the pool: one for an anime up (its year hidden, unless the
        years are shown) and a run of two years in a row, well-known ones where the pool has them. The run's years
        show, so the decks prefer other anime for those two years."""
        if self.samples is None:
            rng = random.Random()
            by_year = {}
            for card in self.pool.cards:
                if self.first <= card.year < self.first + YEARS:
                    by_year.setdefault(card.year, []).append(card)
            known = {year: min(card.tier for card in cards) for year, cards in by_year.items()}
            middle = self.first + YEARS / 2

            def pick(year):
                return rng.choice([card for card in by_year[year] if card.tier == known[year]])

            pairs = sorted((year for year in by_year if year + 1 in by_year),
                           key=lambda year: (known[year] + known[year + 1], abs(year - middle)))
            if pairs:
                best = [year for year in pairs if known[year] + known[year + 1] == known[pairs[0]] + known[pairs[0] + 1]]
                year = rng.choice(best[:8])
                run = [pick(year), pick(year + 1)]
            else:
                run = [pick(next(iter(by_year)))] if by_year else []
            others = [card for year, cards in by_year.items() if year not in {card.year for card in run}
                      for card in cards]
            least = min((card.tier for card in others), default=0)
            hidden = rng.choice([card for card in others if card.tier == least]) if others else None
            for card in run:
                self.ages[card.id] = 0
            self.samples = {"hidden": self.card_view(hidden.id) if hidden else None,
                            "run": [self.card_view(card.id) for card in run]}
        return self.samples

    def _run_view(self, key):
        """A collection as runs, oldest first, each with its cost."""
        return [{"years": run, "cost": cost(run[0], self.first)} for run in runs(self._years(key))]

    def _last_view(self, full, key=None):
        last = self.last
        if not last or self.phase not in ("turn", "reveal"):
            return None
        view = {"kind": last["kind"], "name": self.seats[last["player"]].name, "auto": last["auto"],
                "yours": key is not None and key == last["player"]}
        if last["kind"] == "pass":
            view["pile"] = last["pile"]
            return view
        year = self.cards[last["card"]].year
        mine = self._years(last["player"])
        run = next(group for group in runs(mine) if year in group)
        view.update(chips=last["chips"], passes=last["passes"], year=year, run=run, joined=len(run) > 1,
                    cost=cost(run[0], self.first),
                    cost_change=cards_total(mine, self.first) - cards_total([y for y in mine if y != year], self.first))
        if full:
            view["card"] = self.card_view(last["card"])
        return view

    def view(self, now, key=None):
        """The screen's view (key None: every cover), or a player's: years only, light on the tunnel."""
        phase = self.phase
        full = key is None
        dealt = key in self.players
        in_deck = phase in self.ROUND_PHASES
        active = self._active()
        current = self.current if phase in ("turn", "reveal") else None
        revealed = phase == "reveal"
        counting = phase == "count" or (phase in ("recap", "finished") and bool(self.results) and self.awarded)
        open_years = self.open_years if in_deck else self.settings.open_years      # (between decks: the next one's)
        players = []
        if self.players and phase not in ("lobby", "waiting"):
            for index, player in enumerate(self.players):
                row = {"name": self.seats[player].name, "away": player not in active,
                       "turn": phase == "turn" and index == self.seat,
                       "years": sorted(self._years(player)), "runs": self._run_view(player)}
                if full:
                    row["cards"] = sorted((self.card_view(card_id) for card_id in self.taken[player]),
                                          key=lambda card: card["year"])
                if counting and player in self.results:
                    row["result"] = self.results[player]
                players.append(row)
        own = None
        if dealt and in_deck:
            own = {"chips": self.chips[key], "years": sorted(self._years(key)), "runs": self._run_view(key)}
        my_turn = (dealt and phase == "turn" and key == self._player() and key in active and not self.paused
                   and (self.remaining(now) or 0) > 0)
        upcoming = self.deck[-1] if full and self.deck and phase in ("deal", "turn", "reveal") else None
        chips_each = chips_for(len(self.players) if in_deck and self.players else max(len(active), self.MIN_PLAYERS))
        last_card = self.taken[self.last["player"]][-1] if self.last and self.last["kind"] == "take" else None
        return {
            **self._base_view(now, key),
            "deck_number": self.deck_index,
            "first_year": self.first, "years": YEARS, "lowest": LOWEST, "set_aside": SET_ASIDE,
            "current": (self.card_view(current, year=revealed or open_years)
                        if current else None),
            "open_years": open_years,
            # A new deck that hides the years after one that showed them: the screen says so as it's dealt.
            "years_hidden_now": phase == "deal" and not open_years and self.was_open,
            "pile": self.pile if current else 0,
            "passes": self.passes if current else 0,
            "left": len(self.deck) if in_deck else 0,
            "turn_player": self.seats[self._player()].name if phase == "turn" and self.players else None,
            "starter": self.seats[self._player()].name if phase == "deal" and self.players else None,
            "i_start": phase == "deal" and bool(self.players) and key == self._player(),
            "deal": self.deal,
            "last": self._last_view(full, key),
            # A take: how long until the screen lands its year (the player page waits for it).
            "year_in": (round(max(0.0, self.clock_start + YEAR_AT - self._clock(now)), 2)
                        if phase == "reveal" and self.clock_start is not None and not open_years else 0),
            "upcoming": self.card_view(upcoming, title=False, year=False) if upcoming else None,
            "players": players,
            "order": [self.seats[player].name for player in self.order] if counting else [],
            "out": ([self.card_view(card_id) for card_id in self.out] if full
                    else sorted(self.cards[card_id].year for card_id in self.out)) if counting else [],
            "own": own,
            "my_turn": my_turn,
            "can_pass": my_turn and self.chips[key] > 0,
            "watching": key is not None and not dealt and key in self.seats and in_deck,
            "chips_each": chips_each,
            # The lobby's pictures (the screen's alone: the player page has no use for them).
            "rules_samples": self.rules_samples() if full and phase in ("lobby", "waiting") else None,
            "scoring": {"points": self.settings.points, "turn": self.settings.turn,
                        "first_turn_extra": FIRST_TURN_EXTRA},
            # The anime's theme: while it's up and through its take; the last one taken carries on under the count
            # and the standings (and the session keeps it on under the final scoreboard).
            "playing": current or (last_card if phase in ("count", "recap") else None),
            "seats": [{"name": self.seats[player].name} for player in self.rotation
                      if player in active and phase in ("lobby", "waiting")],
            "last_turn": phase in ("count", "recap") and self._last_deck(),
            "standings": self._standings_view(
                key, {player: result["points"] for player, result in self.results.items()} if counting else None),
        }
