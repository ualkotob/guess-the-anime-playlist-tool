"""Rules for Cash Out: push your luck down a deck of anime, each round with a category ("Aired in 2016", "Made by
Bones", "MAL score 7.5 or higher").

Each round deals a fresh deck from the whole collection (cash_out_deck): most of its anime fit the category, some
don't, shuffled with nothing rigged. The covers turn up one at a time, each with its theme and some coins (the same
coins whether it fits or not, so they never give it away). While the theme plays, everyone still in secretly
chooses: STAY or CASH OUT. Choices can be changed until time's up; anyone who hasn't chosen stays.

Then the verdict. Whoever cashed out leaves first: they bank the coins they were holding, and share out the coins
lying on the path between them (rounded down; the rest stays there). Then the cover:
  - it fits: its coins are shared between everyone who stayed (rounded down), the rest left lying on the path;
  - it doesn't: a strike, and the strike that reaches the limit (the third, by default) busts everyone still in.
    They lose the coins they were holding.
The round ends when nobody is left in, at a bust, or when the deck runs out (everyone still in banks then).

Coins are only for the round. The round's places score: most coins banked first (3 points by default), then second
(2) and third (1), and every other place in the top half of the round's players as much as third (from 7 players), so
passing someone is worth it even when you can't win. Players who tie share the place; nobody scores with no coins.
Coins start from nothing again next round.

A round is one deck. Players can join until the first decision closes; after that they wait for a new deck. A player who's away when
time's up cashes out.
"""

from collections import Counter
from dataclasses import dataclass

from _app_scripts.queue_round import cash_out_deck
from _app_scripts.queue_round.cash_out_deck import GROUPS
from _app_scripts.queue_round.party_game import ALL_IN_SECONDS, RECAP_SECONDS, PartyGame


TITLE = "Cash Out"
MIN_PLAYERS = 2
STAY, LEAVE = "stay", "leave"
INTRO_SECONDS = 7.0     # the round's category and its deck, before the first cover
END_SECONDS = 7.0       # how the round ended, and its places
PLACES = 3              # places with their own points; the rest of the top half score as the third
CASH_OUT_REVEAL = 1.4   # let the room see who left before the anime's verdict
VERDICT_REVEAL = 0.4    # a beat after the clock runs out even when everyone stays


@dataclass(frozen=True)
class Settings:
    decide: int = 15        # seconds to stay or cash out on each cover (cut to a few once everyone's chosen)
    verdict: int = 6        # seconds on each verdict, with the anime's info
    fits: int = 20          # anime in a round's deck that fit its category...
    misfits: int = 8        # ...and that don't
    strikes: int = 3        # the misfit that busts everyone still in: the third, by default
    rounds: int = 0         # the game ends after this many rounds (decks); 0 for no limit
    target: int = 0         # ...or once someone reaches this score; 0 for none
    tiebreak: bool = False  # a tie for the lead at the end plays on, a round at a time, until someone's ahead
    first: int = 3          # points for the most coins in a round
    second: int = 2
    third: int = 1


@dataclass
class Tile:
    """A cover that's turned up, on the path."""
    card: str
    value: int
    fits: bool
    leavers: tuple = ()     # who cashed out on it, before its verdict...
    taken: int = 0          # ...and the coins each took from the path...
    picked: tuple = ()      # ...picked up off it as (path index, coins), oldest anime first
    stayers: tuple = ()     # who stayed for it
    each: int = 0           # coins each stayer got (a cover that fits)
    left: int = 0           # coins lying on it now, not yet taken
    strike: int = 0         # which strike it was (a cover that doesn't fit)
    bust: bool = False
    lost: tuple = ()        # (player, coins) the bust took


class Game(PartyGame):
    DROP_IN_PHASES = ("intro", "decide")
    DROP_IN_ACTION_PHASES = ("decide",)
    ACTION_PHASES = ("decide",)     # the host can add time to these
    MIN_PLAYERS = MIN_PLAYERS
    ROUND_PHASES = ("waiting", "intro", "decide", "verdict")    # the round counts once it's over

    def __init__(self, pool, settings, *, rng=None, past=None):
        super().__init__(settings, rng=rng)
        self.pool = pool
        self.cards = pool.by_id             # card id -> Card, for the theme and the info popup
        self.past = past or {}              # history key -> age, from the playlist: fresh ones first
        self.groups = []                    # category kinds still to come round, dealt from the end
        self.dealt = set()                  # franchises dealt this game
        self.category = None
        self.covers = []                    # (card id, coins, fits) in the order they turn up
        self.index = -1                     # the cover up now
        self.path = []                      # Tiles, oldest first
        self.strikes = 0
        self.round_players = []             # who was dealt into this round, in seat order
        self.in_play = set()                # ...and who's still in
        self.pouch = Counter()              # coins held, lost at a bust
        self.chest = Counter()              # coins banked this round
        self.out_at = {}                    # player -> the cover number they cashed out on
        self.busted = set()
        self.choices = {}                   # player -> STAY or LEAVE, for the cover up now
        self.outcome = None                 # "bust", "out" (nobody left in) or "deck" (it ran out)
        self.places = []                    # (player, coins, place, points) once the round's over
        self.verdict_published = False
        self.verdict_delay = 0.0
        self.results = Counter()            # player -> points this round

    def _round_limit(self):
        return self.settings.rounds

    # ── the deck ──────────────────────────────────────────────────────────
    def _next_category(self):
        """A kind in turn (shuffled, every kind before any comes again), and the freshest category of that kind."""
        kinds = {category.group for category in self.pool.categories}
        if not self.groups:
            self.groups = [group for group in GROUPS if group in kinds]
            self.rng.shuffle(self.groups)
            if self.category and len(self.groups) > 1 and self.groups[-1] == self.category.group:
                self.groups.insert(0, self.groups.pop())    # never the same kind twice running
        group = self.groups.pop()
        choices = [category for category in self.pool.categories if category.group == group]
        used = set(self.used_keys)
        fresh = [category for category in choices if category.key not in used] or choices
        oldest = max(self.past.get(category.key, float("inf")) for category in fresh)
        return self.rng.choice([category for category in fresh
                                if self.past.get(category.key, float("inf")) == oldest])

    # ── turns ─────────────────────────────────────────────────────────────
    def _start_turn(self, now):
        eligible = self._active()
        if len(eligible) < self.MIN_PLAYERS:
            return
        if self._limits_reached():
            self.finish(now)
            return
        self.category = self._next_category()
        deal = cash_out_deck.deal(self.pool, self.category, self.settings.fits, self.settings.misfits, self.rng,
                                  self.dealt, self.past)
        self.covers = deal.covers
        self.dealt |= {self.cards[card_id].franchise for card_id, _coins, _fits in self.covers}
        self.used_keys.append(self.category.key)
        self.used_keys.extend(card_id for card_id, _coins, _fits in self.covers)
        self.index, self.path, self.strikes = -1, [], 0
        self._deal_round_players(eligible)
        self.in_play = set(self.round_players)
        self.pouch, self.chest, self.out_at, self.busted = Counter(), Counter(), {}, set()
        self.choices, self.outcome, self.places, self.results = {}, None, [], Counter()
        self.turn += 1
        self._mark_played(eligible)
        self._set_phase("intro", now, INTRO_SECONDS)

    def _next_cover(self, now):
        self.index += 1
        self.deal += 1          # a choice tapped on the last anime doesn't land on this one
        self.choices = {}
        self._set_phase("decide", now, setting="decide")

    def _admit_round_players(self, now):
        # The first decision still has the same starting coins and risks for everyone.
        if self.path:
            return []
        arrivals = super()._admit_round_players(now)
        self.in_play.update(arrivals)
        self._mark_played(arrivals)  # Staying is automatic if they don't choose.
        return arrivals

    def _still_in(self):
        """Everyone still in the round, in seat order."""
        return [key for key in self.round_players if key in self.in_play]

    def _hurry(self, now):
        """Cut the clock short once everyone still in (and here) has chosen."""
        if self.paused or self.phase != "decide":
            return
        active = self._active()
        deciding = [key for key in self._still_in() if key in active]
        end = self._clock(now) + ALL_IN_SECONDS
        if all(key in self.choices for key in deciding) and (self.deadline is None or self.deadline > end):
            self.deadline = end
            self._touch()

    # ── actions ───────────────────────────────────────────────────────────
    def submit(self, key, event, now):
        """STAY or LEAVE (cash out) on the cover up now; the latest choice before time's up counts."""
        if (self.phase != "decide" or key not in self.in_play or key not in self._active()
                or event.get("game") != self.id or event.get("turn") != self.turn or event.get("phase") != "decide"
                or self._stale_deal(event)):
            return False
        if self.deadline is not None and self._clock(now) >= self.deadline:
            return False
        choice = event.get("choice")
        if choice not in (STAY, LEAVE):
            return False
        if self.choices.get(key) != choice:
            self.choices[key] = choice
            self._touch()
        self.seats[key].played = True
        self._hurry(now)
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
        elif self.phase == "intro":
            if self.covers:
                self._next_cover(now)
            else:
                self._skip_turn(now, "Round skipped: no anime to deal.")
        elif self.phase == "decide":
            self._resolve(now)
        elif self.phase == "verdict":
            if self.outcome:
                self._end_round(now)
            else:
                self._next_cover(now)
        elif self.phase == "end":
            self._set_phase("recap", now, RECAP_SECONDS)
        elif self.phase == "recap":
            if self._limits_reached():
                self.finish(now)
            else:
                self._next_turn(now)

    def tick(self, now):
        super().tick(now)
        if self.phase == "verdict" and not self.verdict_published and self._verdict_ready(now):
            self.verdict_published = True
            self._touch()      # send the newly revealed result to the player pages too

    def _verdict_ready(self, now):
        return self._clock(now) - self.clock_start >= self.verdict_delay

    def _resolve(self, now):
        """Time's up on a cover: whoever cashed out leaves with their coins and their share of the path, then the
        cover pays out to everyone who stayed, or strikes."""
        card_id, value, fits = self.covers[self.index]
        active = self._active()
        still_in = self._still_in()
        leavers = tuple(key for key in still_in if self.choices.get(key) == LEAVE or key not in active)
        stayers = tuple(key for key in still_in if key not in leavers)
        tile = Tile(card_id, value, fits, leavers=leavers, stayers=stayers)
        if leavers:
            lying = sum(old.left for old in self.path)
            tile.taken = lying // len(leavers)
            tile.picked = self._take_from_path(tile.taken * len(leavers))
            for key in leavers:
                self.chest[key] += self.pouch.pop(key, 0) + tile.taken
                self.in_play.discard(key)
                self.out_at[key] = self.index + 1
        if fits:
            tile.each = value // len(stayers) if stayers else 0
            tile.left = value - tile.each * len(stayers)
            for key in stayers:
                self.pouch[key] += tile.each
        else:
            self.strikes += 1
            tile.strike = self.strikes
            tile.bust = self.strikes >= self.settings.strikes
            if tile.bust:
                tile.lost = tuple((key, self.pouch.get(key, 0)) for key in stayers)
                for key in stayers:
                    self.pouch.pop(key, None)
                    self.busted.add(key)
                    self.in_play.discard(key)
        self.path.append(tile)
        if tile.bust:
            self.outcome = "bust"
        elif not stayers:
            self.outcome = "out"
        elif self.index + 1 >= len(self.covers):
            self.outcome = "deck"
        self.verdict_published = False
        delay = CASH_OUT_REVEAL if leavers else VERDICT_REVEAL
        self.verdict_delay = min(delay, self.settings.verdict * .4)
        self._set_phase("verdict", now, setting="verdict")

    def _take_from_path(self, coins):
        """Pick coins up off the path, oldest covers first; returns (path index, coins) for each it took from."""
        picked = []
        for index, tile in enumerate(self.path):
            if coins <= 0:
                break
            took = min(tile.left, coins)
            if took:
                tile.left -= took
                coins -= took
                picked.append((index, took))
        return tuple(picked)

    @staticmethod
    def paid_places(players):
        """How many places score in a round of this many players: the top three, or the top half if that's more."""
        return max(PLACES, (players + 1) // 2)

    def _end_round(self, now):
        """Everyone still in banks what they hold (the deck ran out); then the places score."""
        for key in self._still_in():
            self.chest[key] += self.pouch.pop(key, 0)
        self.in_play = set()
        self.rounds += 1
        settings = self.settings
        points = (settings.first, settings.second, settings.third)
        paid = self.paid_places(len(self.round_players))
        ranked = sorted(self.round_players, key=lambda key: -self.chest[key])
        self.places = []
        for key in ranked:
            coins = self.chest[key]
            place = 1 + sum(self.chest[other] > coins for other in self.round_players)
            earned = (points[min(place, PLACES) - 1] if coins > 0 and place <= paid else 0)
            self.places.append((key, coins, place, earned))
            if earned and key in self.seats:
                self.results[key] += earned
                self._give(key, earned)
        self._set_phase("end", now, END_SECONDS)

    def finish(self, now):
        """The game ends; a round cut off part-way scores nothing."""
        if self.phase == "finished":
            return
        self.paused = False
        self.pause_time = None
        self._set_phase("finished", now)

    # ── what everyone sees ────────────────────────────────────────────────
    def phase_status(self):
        """Return (names asked to act, names who have) for the scoreboard's ? and check marks."""
        if self.phase != "decide":
            return set(), set()
        asked = [key for key in self._still_in() if key in self._active()]
        return ({self.seats[key].name for key in asked},
                {self.seats[key].name for key in asked if key in self.choices})

    def turn_record(self):
        """The round for the session log, once it's over."""
        if not self.places or self.phase not in ("end", "finished"):
            return None
        name = {key: self.seats[key].name for key in self.seats}
        return {
            "turn": self.rounds,
            "category": self.category.title.title() if self.category else "",
            "outcome": self.outcome,
            # Nested on purpose: a top-level "filename" would count the round as a played theme.
            "covers": [{"title": self.cards[tile.card].title, "entry": self.cards[tile.card].metadata_entry,
                        "fits": tile.fits, "coins": tile.value} for tile in self.path],
            "coins": {name[key]: coins for key, coins, _place, _points in self.places if key in name},
            "points": {name[key]: earned for key, _coins, _place, earned in self.places if key in name and earned},
        }

    def card_view(self, card_id):
        card = self.cards[card_id]
        return {"id": card.id, "title": card.title, "cover": card.cover}

    def _tile_view(self, tile, name):
        card = self.cards[tile.card]
        return {**self.card_view(tile.card), "coins": tile.value, "fits": tile.fits, "left": tile.left,
                "fact": self.category.fact(card) if self.category else "", "strike": tile.strike, "bust": tile.bust,
                "each": tile.each, "stayers": [name[key] for key in tile.stayers if key in name],
                "leavers": [name[key] for key in tile.leavers if key in name], "taken": tile.taken,
                "lost": [[name[key], coins] for key, coins in tile.lost if key in name]}

    def _player_state(self, key, pending):
        status = "in" if key in self.in_play else "bust" if key in self.busted else "out"
        pouch = self.pouch.get(key, 0)
        if pending and key in pending.stayers:
            # Cash-outs have been revealed, but the stayers' payout/strike has not landed yet.
            status = "in"
            pouch = dict(pending.lost).get(key, pouch - pending.each)
        return {"status": status, "pouch": pouch, "chest": self.chest.get(key, 0)}

    def _player_rows(self, name, pending):
        return [{"name": name[key], **self._player_state(key, pending), "out_at": self.out_at.get(key, 0),
                 "chosen": self.phase == "decide" and key in self.choices}
                for key in self.round_players if key in name]

    def view(self, now, key=None):
        active = self._active()
        name = {player: seat.name for player, seat in self.seats.items()}
        phase = self.phase
        in_round = phase in ("intro", "decide", "verdict", "end")
        current = None
        pending = None
        if phase in ("decide", "verdict") and 0 <= self.index < len(self.covers):
            card_id, value, _fits = self.covers[self.index]
            current = {**self.card_view(card_id), "coins": value, "number": self.index + 1, "of": len(self.covers)}
            if phase == "verdict":
                tile = self.path[-1]
                current["cash_out"] = {"leavers": [name[player] for player in tile.leavers if player in name],
                                       "taken": tile.taken, "picked": [list(pick) for pick in tile.picked]}
                current["reveal_after"] = self.verdict_delay
                if self._verdict_ready(now):
                    current["verdict"] = self._tile_view(tile, name)
                else:
                    pending = tile
        # The screen draws the path; the player page only needs the counts, to stay light on the tunnel.
        settled = self.path[:-1] if phase == "verdict" else self.path
        path = [self._tile_view(tile, name) for tile in settled] if key is None and in_round else []
        last = self.path[-1].card if self.path else None
        playing = (current["id"] if current else last if phase in ("end", "recap") else None)
        dealt = key in self.round_players
        category = self.category if in_round or phase == "recap" else None
        return {
            **self._base_view(now, key),
            "category": {"title": category.title, "rule": category.rule} if category else None,
            "current": current,
            "path": path,
            "covers_seen": len(self.path) - bool(pending) if in_round else 0,
            "deck": len(self.covers) if in_round else 0,
            "misfits": sum(not fits for _card, _coins, fits in self.covers) if in_round else 0,
            "strikes": self.strikes - bool(pending and not pending.fits) if in_round else 0,
            "strike_limit": self.settings.strikes,
            "on_path": sum(tile.left for tile in (settled if pending else self.path)) if in_round else 0,
            "players": self._player_rows(name, pending) if in_round else [],
            "outcome": self.outcome if phase in ("verdict", "end") and not pending else None,
            "places": [{"name": name[player], "coins": coins, "place": place, "points": earned}
                       for player, coins, place, earned in self.places if player in name] if phase == "end" else [],
            "choice": self.choices.get(key) if phase == "decide" else None,
            "deal": self.deal,      # the anime up now: the player page sends it back with a choice
            "can_choose": dealt and key in self.in_play and key in active and phase == "decide",
            "own": self._player_state(key, pending) if dealt and in_round else None,
            "joined_late": key in self.seats and not dealt and in_round,
            "deciding": len([player for player in self._still_in() if player in active]) if phase == "decide" else 0,
            "decided": sum(player in self.choices for player in self._still_in() if player in active)
            if phase == "decide" else 0,
            "scoring": {field: getattr(self.settings, field) for field in ("first", "second", "third")},
            "waiting_for": [name[player] for player in self._still_in() if player in active
                            and player not in self.choices] if phase == "decide" else [],
            "playing": playing,     # the cover's theme, carrying on through the round's end and scores
            "last_turn": phase in ("end", "recap") and self._limits_reached(),
            "seats": [{"name": self.seats[player].name} for player in self.rotation
                      if player in active and phase == "lobby"],
            "standings": self._standings_view(key, self.results if phase in ("end", "recap") else None),
        }
