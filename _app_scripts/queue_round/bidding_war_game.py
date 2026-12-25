"""Rules for Bidding War: a live auction for anime from the playlist. Every player holds two secret goals, AniList
genres or tags (bidding_war_goals): one easy to see, worth less, and one hard to see, worth more. The game is working
out which anime carry them from the title, the cover and the theme, and bidding for them with a bankroll that has to
last the whole auction.

The goals and the lots are dealt together at the start of each auction (bidding_war_deal), for the players seated then.
Players who join later watch until the next auction.

Each lot opens at 0 with a clock for the first bid. Every bid restarts the clock (shorter than the opening one), and
the highest bid when it runs out buys the lot. A bid has to beat the standing one and be affordable; the top bidder
waits for someone else to raise (waiting is how a player passes). Once nobody else can afford to raise, the clock cuts
to a few seconds. When a lot sells, everyone sees the buyer, the price and the points it earned them, and which of
the lot's goals are in play this game (not whose). At the end, each player tied for the most credits remaining
earns a savings bonus, provided some credits remain.

An auction is a round. When nobody can bid any more, the lots left go by stamped UNSOLD. After the last lot, the
auction standings reveal every player's goals beside what they bought. Points carry across auctions.
"""

from dataclasses import dataclass
import random

from _app_scripts.queue_round.bidding_war_deal import deal, lot_count
from _app_scripts.queue_round.bidding_war_goals import HARD, LABELS, NESTED, is_easy
from _app_scripts.queue_round.party_game import ALL_IN_SECONDS, PartyGame


TITLE = "Bidding War"
MIN_PLAYERS = 2
BRIEFING = 12.0         # the goals on the player page, the rules on the screen, before the first lot
UNSOLD_STEP = 0.5       # out of credits: each lot left stamped UNSOLD in turn...
UNSOLD_HOLD = 2.0       # ...then the whole lot of them, before the final standings
AUCTION_RESULTS_SECONDS = 15.0
NO_DEAL = "No fair deal on this playlist for this many players. Try a bigger playlist."


@dataclass(frozen=True)
class Settings:
    rounds: int = 0         # complete auctions to play; 0 continues until the host ends the game
    credits: int = 16       # each player's bankroll, for one auction
    lots: int = 0           # anime auctioned; 0: twice the players, at least 12
    open: int = 15          # seconds for a lot's first bid
    counter: int = 10       # seconds after each bid for someone to raise it
    sold: int = 5           # seconds on each sale: buyer, price, points and the goals in play on the lot
    easy: int = 2           # points for a lot with your easy-to-see goal...
    hard: int = 3           # ...and your hard-to-see one (both: the two added up)
    savings: int = 1        # points for the highest positive balance at the end (ties all score)


@dataclass(frozen=True)
class Card:
    id: str                 # "mal:<id>": the playlist history's key for it too
    title: str
    cover: str
    franchises: frozenset = frozenset()
    goals: frozenset = frozenset()      # the goals it carries (AniList names)
    tracks: tuple = ()
    metadata_entry: str | None = None
    tier: int = 0           # popularity group: 0 well known, 1 middling, 2 obscure


@dataclass(frozen=True)
class Sale:
    card: str
    buyer: str | None       # None: unsold
    price: int
    points: int
    matched: tuple          # the buyer's goals it carried
    tags: tuple             # the goals in play this game that it carried (anyone's), AniList names
    bids: int = 0
    first_bid: float | None = None      # seconds after the lot opened (for the playtest log)
    last_bid: float | None = None


def label(goal):
    return LABELS.get(goal, goal)


class Game(PartyGame):
    ACTION_PHASES = ("bidding",)     # the host can add time to these
    MIN_PLAYERS = MIN_PLAYERS
    ROUND_PHASES = ("briefing", "bidding", "sold", "unsold")
    ROUND_NOUN = "auction"
    END_AFTER_NOUN = "lot"

    def __init__(self, cards, settings, *, rng=None, past=None):
        super().__init__(settings, rng=rng)
        from _app_scripts.queue_round import party_history

        self.cards = {card.id: card for card in cards}
        deck = list(self.cards)
        self.rng.shuffle(deck)
        self.deck = [self.cards[card_id] for card_id in party_history.freshest_last(deck, str, past or {})]
        self.previous_deck = None  # a known viable ordering, in case a fresh pool cannot support a fair deal
        self.goals = {}             # player -> (easy, hard), from the start
        self.credits = {}           # player -> credits left
        self.bought = {}            # player -> indexes in sales of what they bought
        self.points = (settings.easy, settings.hard)     # snapshots taken at the deal: the points and bankroll
        self.bankroll = settings.credits
        self.savings_points = settings.savings
        self.savings_awards = {}
        self.lots = []              # card ids, in auction order
        self.lot = -1               # the lot up now (or last)
        self.price = 0
        self.leader = None
        self.bids = 0               # accepted bids on this lot
        self.lot_bids = {}          # player -> their last bid on this lot (shown; credits stay secret)
        self.opened_at = None       # the game clock when this lot opened, and its first and last bids
        self.first_bid_at = self.last_bid_at = None
        self.sales = []             # one per lot that has closed, sold or not
        self.unsold_rest = []       # card ids nobody could bid on any more
        self.auction_index = 0      # every successful deal, even if stopped before its first lot
        self.auction_settled = False
        self.show_final_details = False
        self.samples = None         # the lobby's sample lot and goals (see rules_samples)

    def _round_limit(self):
        return self.settings.rounds

    def _lot_count(self):
        if self.lots and self.phase not in ("lobby", "waiting"):
            return len(self.lots)
        return lot_count(len(self._active()), self.settings.lots)

    def round_number(self):
        return self.rounds + (self.phase in self.ROUND_PHASES)

    def _start_turn(self, now):
        if self._limits_reached():
            self.finish(now)
        else:
            self._begin(now)

    def _ranked(self):
        if self.phase in ("lobby", "waiting"):
            return super()._ranked()
        return [(key, seat) for key, seat in super()._ranked() if seat.played]

    # ── the deal ──────────────────────────────────────────────────────────
    def _begin(self, now):
        players = [key for key in self.rotation if key in self._active()]
        if len(players) < self.MIN_PLAYERS:
            return
        points = (self.settings.easy, self.settings.hard)
        count = lot_count(len(players), self.settings.lots)
        deck = self.deck
        found = deal(deck, len(players), count, random.Random(self.rng.random()), points)
        if found is None and self.previous_deck is not None:
            deck = self.previous_deck
            found = deal(deck, len(players), count, random.Random(self.rng.random()), points)
        if found is None:
            self.status = NO_DEAL
            self._set_phase("lobby", now)       # back to the lobby, the host told why
            return
        self.status = ""
        self.previous_deck = deck
        self.auction_index += 1
        self.auction_settled = False
        self.points = points
        self.bankroll = self.settings.credits
        self.savings_points = self.settings.savings
        self.goals, self.credits, self.bought, self.savings_awards = {}, {}, {}, {}
        self.sales, self.unsold_rest = [], []
        self.lot = -1
        self.price, self.leader, self.bids = 0, None, 0
        self.lot_bids = {}
        self.opened_at = self.first_bid_at = self.last_bid_at = None
        self.lots = list(found.lots)
        # Prefer anime that haven't been auctioned recently, cycling through the playlist as needed.
        chosen = set(self.lots)
        self.deck = [self.cards[card_id] for card_id in self.lots] + [card for card in self.deck if card.id not in chosen]
        for key, goals in zip(players, found.goals):
            self.goals[key] = goals
            self.credits[key] = self.bankroll
            self.bought[key] = []
        self._mark_played(players)
        self._set_phase("briefing", now, BRIEFING)

    def _bidders(self):
        """Players dealt in who can bid now: connected and not sitting out."""
        active = self._active()
        return [key for key in self.rotation if key in self.goals and key in active]

    def _can_bid(self, key):
        return key != self.leader and self.credits.get(key, 0) > self.price

    def _anyone_can_bid(self):
        return any(self.credits[key] > 0 for key in self._bidders())

    # ── lots ──────────────────────────────────────────────────────────────
    def _open_lot(self, now):
        if self.ending_after_round or self.lot + 1 >= len(self.lots):
            self._end_auction(now)
            return
        if not self._anyone_can_bid():
            self._run_out(now)
            return
        self.lot += 1
        self.turn += 1
        self.price, self.leader, self.bids = 0, None, 0
        self.lot_bids = {}
        self.opened_at = self._clock(now)
        self.first_bid_at = self.last_bid_at = None
        self.used_keys.append(self.lots[self.lot])
        self._set_phase("bidding", now, setting="open")
        self._hurry(now)

    def _close_lot(self, now):
        card = self.cards[self.lots[self.lot]]
        in_play = {goal for pair in self.goals.values() for goal in pair}
        tags = tuple(sorted(card.goals & in_play, key=lambda goal: (not is_easy(goal), label(goal))))
        buyer, matched, points = self.leader, (), 0
        if buyer is not None:
            self.credits[buyer] -= self.price
            matched = tuple(goal for goal in self.goals[buyer] if goal in card.goals)
            easy, hard = self.goals[buyer]
            points = self.points[0] * (easy in card.goals) + self.points[1] * (hard in card.goals)
            self.bought[buyer].append(len(self.sales))
            if points:
                self._give(buyer, points)
        since = (lambda at: None if at is None else round(at - self.opened_at, 1))
        self.sales.append(Sale(card.id, buyer, self.price if buyer else 0, points, matched, tags, self.bids,
                               since(self.first_bid_at), since(self.last_bid_at)))
        self._set_phase("sold", now, setting="sold")

    def _run_out(self, now):
        """Nobody can bid any more: the lots left go by stamped UNSOLD, then the final standings."""
        self.unsold_rest = self.lots[self.lot + 1:]
        if not self.unsold_rest:
            self._end_auction(now)
            return
        self.used_keys.extend(self.unsold_rest)
        self.lot = len(self.lots) - 1
        self._set_phase("unsold", now, UNSOLD_STEP * len(self.unsold_rest) + UNSOLD_HOLD)

    def _hurry(self, now):
        """Once nobody else can raise, the lot closes in a few seconds; with nobody able to bid at all, at once."""
        if self.paused or self.phase != "bidding":
            return
        bidders = self._bidders()
        now = self._clock(now)
        if self.leader is None:
            end = now if not any(self.credits[key] > 0 for key in bidders) else None
        else:
            end = now + ALL_IN_SECONDS if not any(self._can_bid(key) for key in bidders) else None
        if end is not None and (self.deadline is None or self.deadline > end):
            self.deadline = end
            self._touch()

    # ── actions ───────────────────────────────────────────────────────────
    def submit(self, key, event, now):
        """A bid: the amount, which has to beat the standing bid and be affordable. Not while paused, not from the top
        bidder, and not once the clock has run out."""
        if (self.phase != "bidding" or self.paused or key not in self.goals or key not in self._active()
                or event.get("game") != self.id or event.get("turn") != self.turn or event.get("phase") != "bidding"):
            return False
        if self.deadline is not None and now >= self.deadline:
            return False
        choice = event.get("choice")
        if not (isinstance(choice, str) and choice.isdigit() and len(choice) <= 3):
            return False
        amount = int(choice)
        if key == self.leader or amount <= self.price or amount > self.credits[key]:
            return False
        self.price, self.leader = amount, key
        self.lot_bids[key] = amount
        self.bids += 1
        self.last_bid_at = now
        if self.first_bid_at is None:
            self.first_bid_at = now
        self._set_timer(now, setting="counter")
        self._hurry(now)
        self._touch()
        return True

    # ── the clock ─────────────────────────────────────────────────────────
    def advance(self, now):
        if self.paused:
            self.pause(now)
        if self.phase == "lobby":
            if self._lobby_start(now):
                self._start_turn(now)
        elif self.phase == "waiting":
            self._start_turn(now)
        elif self.phase == "briefing":
            if self.ending_after_round:
                self.finish(now)
            else:
                self._open_lot(now)
        elif self.phase == "bidding":
            self._close_lot(now)
        elif self.phase == "sold":
            self._open_lot(now)
        elif self.phase == "unsold":
            self._end_auction(now)
        elif self.phase == "recap":
            if self._limits_reached():
                self.finish(now)
            else:
                self._next_turn(now)

    def request_end_after_round(self, now):
        """End after this lot: it sells as normal, then the final standings reveal the goals."""
        super().request_end_after_round(now)

    def _settle_auction(self):
        """Score a completed or shortened auction exactly once."""
        if self.auction_settled or not self.goals:
            return
        self.auction_settled = True
        # A cancelled game with no closed lots has no auction result to reward.
        if not self.sales:
            return
        most_left = max(self.credits.values(), default=0)
        if most_left > 0 and self.savings_points:
            for key, credits in self.credits.items():
                if credits == most_left:
                    self.savings_awards[key] = self.savings_points
                    self._give(key, self.savings_points)
        self.rounds += 1

    def _end_auction(self, now):
        self._settle_auction()
        if self._limits_reached() and self.rounds <= 1:
            self.finish(now)  # a single-auction game can use the detailed final standings directly
        else:
            self._set_phase("recap", now, AUCTION_RESULTS_SECONDS)

    def finish(self, now):
        """Finish the game, keeping points from closed lots and revealing an unfinished auction's goals."""
        if self.phase == "finished":
            return
        self.show_final_details = bool(self.goals) and self.phase in self.ROUND_PHASES
        self._settle_auction()
        self.paused = False
        self.pause_time = None
        self.leader = None
        self._set_phase("finished", now)

    # ── what everyone sees ────────────────────────────────────────────────
    def phase_status(self):
        return set(), set()

    def turn_record(self):
        """The lot just closed, for the session log."""
        if self.phase != "sold" or not self.sales:
            return None
        sale = self.sales[-1]
        card = self.cards[sale.card]
        record = {"turn": self.turn, "auction": self.auction_index, "lot_number": self.lot + 1,
                  "lot": card.title, "entry": card.metadata_entry, "bids": sale.bids,
                  "first_bid": sale.first_bid, "last_bid": sale.last_bid,
                  "tags": [label(goal) for goal in sale.tags]}
        if sale.buyer is not None:
            record.update(buyer=self.seats[sale.buyer].name, price=sale.price, points=sale.points,
                          matched=[label(goal) for goal in sale.matched])
        return record

    def goals_record(self):
        """Every player's goals, what they bought and their points, for the session log."""
        return [{"name": self.seats[key].name, "easy": label(self.goals[key][0]), "hard": label(self.goals[key][1]),
                 "bought": [{"title": self.cards[self.sales[index].card].title, "price": self.sales[index].price,
                             "points": self.sales[index].points} for index in self.bought[key]],
                 "credits_left": self.credits[key], "savings_bonus": self.savings_awards.get(key, 0),
                 "points": self._auction_points(key)}
                for key in self.rotation if key in self.goals]

    def card_view(self, card_id):
        card = self.cards[card_id]
        return {"id": card.id, "title": card.title, "cover": card.cover}

    def rules_samples(self):
        """For the lobby's pictures, picked once: a well-known anime with an easy goal, that goal and a hard one it
        lacks (a secret pair like a real deal's), and a price for it."""
        if self.samples is None:
            rng = random.Random()
            lots = [card for card in self.cards.values() if any(is_easy(goal) for goal in card.goals)]
            least = min((card.tier for card in lots), default=0)
            known = [card for card in lots if card.tier == least]
            self.samples = {}
            if known:
                lot = rng.choice(known)
                easy = rng.choice(sorted(goal for goal in lot.goals if is_easy(goal)))
                hard = rng.choice(sorted(goal for goal in HARD if goal not in lot.goals
                                         and frozenset((easy, goal)) not in NESTED) or sorted(HARD))
                self.samples = {"lot": self.card_view(lot.id), "goals": [LABELS[easy], LABELS[hard]],
                                "price": rng.randint(3, 7)}
        return self.samples

    def _goal_view(self, key):
        easy, hard = self.goals[key]
        # Which goal is the easy one stays behind the scenes: players see each goal's points only.
        return [{"goal": label(easy), "points": self.points[0]}, {"goal": label(hard), "points": self.points[1]}]

    def _sale_view(self, index, own=False):
        sale = self.sales[index]
        view = {**self.card_view(sale.card), "buyer": self.seats[sale.buyer].name if sale.buyer else None,
                "price": sale.price, "points": sale.points, "tags": [label(goal) for goal in sale.tags],
                "number": index + 1}
        if own:
            view["matched"] = [label(goal) for goal in sale.matched]
        return view

    def _auction_points(self, key):
        return sum(self.sales[index].points for index in self.bought.get(key, ())) + self.savings_awards.get(key, 0)

    def _reveal_view(self, key):
        points = self._auction_points(key)
        return {"name": self.seats[key].name, "goals": self._goal_view(key),
                "bought": [self._sale_view(index, own=True) for index in self.bought[key]],
                "credits_left": self.credits[key], "savings_bonus": self.savings_awards.get(key, 0),
                "total": points, "score": points}

    def view(self, now, key=None):
        phase = self.phase
        active = self._active()
        dealt = key in self.goals
        lot = self.lots[self.lot] if 0 <= self.lot < len(self.lots) and phase in ("bidding", "sold") else None
        # The next two lots show (their covers and titles); the rest stay on the server.
        ahead = self.lots[self.lot + 1:self.lot + 3] if phase in ("briefing", "bidding", "sold") else []
        upcoming, after = (ahead + [None, None])[:2]
        sale = self._sale_view(len(self.sales) - 1, own=key is not None and self.sales[-1].buyer == key) \
            if phase == "sold" and self.sales else None
        # Credits are secret: the players show only their last bid on this lot.
        players = [{"name": self.seats[player].name, "leader": player == self.leader,
                    "bid": self.lot_bids.get(player) if phase == "bidding" else None,
                    "bought": len(self.bought[player]), "away": player not in active}
                   for player in self.rotation if player in self.goals]
        own = None
        if dealt and phase not in ("lobby", "waiting"):
            own = {"goals": self._goal_view(key), "credits": self.credits[key],
                   "bought": [self._sale_view(index, own=True) for index in self.bought[key]]}
        current_deal = bool(self.goals) and phase not in ("lobby", "waiting")
        revealed = phase == "recap" or (phase == "finished" and self.show_final_details)
        return {
            **self._base_view(now, key),
            "auction_index": self.auction_index,
            "lot": {**self.card_view(lot), "number": self.lot + 1, "of": len(self.lots)} if lot else None,
            "next": self.card_view(upcoming) if upcoming else None,
            "after": self.card_view(after) if after else None,
            "price": self.price if phase == "bidding" else 0,
            "leader": self.seats[self.leader].name if phase == "bidding" and self.leader else None,
            "bids": self.bids if phase == "bidding" else 0,
            "sale": sale,
            "players": players,
            "unsold": [self.card_view(card_id) for card_id in self.unsold_rest] if phase == "unsold" else [],
            # Reveal this auction's goals and results, ranked by the points earned in this auction.
            "everyone": [self._reveal_view(player) for player in sorted(self.goals,
                         key=lambda player: (-self._auction_points(player), self.seats[player].name.casefold()))]
            if revealed else [],
            "own": own,
            "can_bid": dealt and key in active and phase == "bidding" and not self.paused
            and (self.remaining(now) or 0) > 0 and self._can_bid(key),
            "leading": dealt and key == self.leader and phase == "bidding",
            "watching": key is not None and not dealt and phase in self.ROUND_PHASES,
            "start_credits": self.bankroll if current_deal else self.settings.credits,     # one key per amount
            "lot_count": self._lot_count(),
            "scoring": {"easy": self.points[0] if current_deal else self.settings.easy,
                        "hard": self.points[1] if current_deal else self.settings.hard,
                        "savings": self.savings_points if current_deal else self.settings.savings,
                        "credits": self.bankroll if current_deal else self.settings.credits},
            "playing": lot,     # the lot's theme, through bidding and its sale
            "seats": [{"name": self.seats[player].name} for player in self.rotation
                      if player in active and phase in ("lobby", "waiting")],
            "last_turn": phase == "recap" and self._limits_reached(),
            "standings": self._standings_view(key, {player: self._auction_points(player) for player in self.seats}),
            "rules_samples": self.rules_samples() if key is None and phase == "lobby" else None,
        }
