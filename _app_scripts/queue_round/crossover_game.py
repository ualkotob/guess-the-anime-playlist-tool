"""Rules for Crossover: a grid of 12 anime; each turn one player links two of them with a one-word clue, and
everyone else picks the two they think it means. The pair then leaves the grid for two new anime.

A round nobody plays is skipped, uncounted: no clue in time (a new grid comes in), or no picks (the pair stays)."""

from collections import Counter
from dataclasses import dataclass

from _app_scripts.queue_round.party_game import ALL_IN_SECONDS, PartyGame, clue_problem, token_flight


TITLE = "Crossover"
MIN_PLAYERS = 2
GRID = 12               # 2 rows of 6: big covers across a widescreen TV, the players in a strip underneath
MIX = {0: 5, 1: 4, 2: 3}    # well-known, middling and obscure anime on a grid: mostly ones people know
PAIRS = 3               # pairs the Clue Giver chooses from
PICKS = 2               # cards each guesser picks
DECK_MINIMUM = 20       # anime a game needs: the grid, and some to replace each found pair
TOKENS_LINGER = 1.0     # every pick on its card for a moment before the answer
RECAP_SECONDS = 5       # round scores (shorter than Storyteller's: turns are quick)


@dataclass(frozen=True)
class Settings:
    clue: int = 120         # seconds for the Clue Giver to pick a pair and write a clue
    guess: int = 60         # seconds to pick the two anime
    reveal: int = 6         # seconds each anime of the pair is shown, with its theme, one after the other
    rounds: int = 0         # the game ends after this many rounds (one clue each); 0 for no limit
    target: int = 0         # ...or once someone reaches this score; 0 for none
    tiebreak: bool = False  # a tie for the lead at the end plays on, a round at a time, until someone's ahead
    found: int = 2          # a guesser who picks both anime
    everyone: int = 3       # the Clue Giver, when every guesser finds the pair
    half: int = 2           # ...when at least half of them do
    anyone: int = 1         # ...when at least one does


@dataclass(frozen=True)
class Card:
    id: str
    title: str
    cover: str
    tier: int = 0           # popularity group (easy, medium, hard); the grid keeps to MIX
    tracks: tuple[str, ...] = ()
    metadata_entry: str | None = None


class Game(PartyGame):
    DROP_IN_PHASES = ("clue", "guess")
    DROP_IN_ACTION_PHASES = ("guess",)
    ACTION_PHASES = ("clue", "guess")     # the host can add time to these
    MIN_PLAYERS = MIN_PLAYERS
    OPENING_PHASES = ("clue",)
    ROUND_PHASES = ("waiting", "clue", "guess", "reveal")
    TURN_ROLE = ("clue", "giver", "Clue Giver")

    def __init__(self, cards, settings, *, rng=None):
        super().__init__(settings, rng=rng)
        self.cards = {card.id: card for card in cards}
        self.piles = {}             # popularity group -> cards to deal, shuffled; cards leaving the grid go under
        for card in self.cards.values():
            self.piles.setdefault(card.tier, []).append(card.id)
        for pile in self.piles.values():
            self.rng.shuffle(pile)
        self.grid = []              # GRID card ids; a found pair's replacements take its places
        self.fresh = set()          # cards new to the grid this turn
        self.incoming = []          # the pair's replacements, drawn at the answer so their covers are ready
        self.giver = None
        self.round_players = []     # who was dealt into this turn, in turn order
        self.pairs = []             # the pairs the Clue Giver chooses from
        self.pair = None            # the two cards the clue links, once it's given
        self.reveal_order = []      # ...in the order the answer shows them (grid order)
        self.answer_stage = None    # "first": one anime of the pair shown; "second": both, and the points
        self.clue = ""
        self.picks = {}             # guesser -> up to PICKS cards, oldest first
        self.found = set()          # guessers who picked both
        self.results = {}           # player -> points this turn
        self.scored = False
        self._deal_grid()           # now, so the covers load while everyone's in the lobby

    def _round_limit(self):
        return self.settings.rounds

    # ── dealing ───────────────────────────────────────────────────────────
    def _draw(self, tier=None):
        """A card off the deck: from the given popularity group while it has cards, otherwise from the group
        furthest short of its share of the grid (MIX)."""
        groups = [group for group, pile in self.piles.items() if pile]
        if not groups:
            return None
        if tier not in groups:
            on_grid = Counter(self.cards[card].tier for card in self.grid)
            short = {group: MIX.get(group, 0) - on_grid[group] for group in groups}
            most = max(short.values())
            tier = self.rng.choice(sorted(group for group in groups if short[group] == most))
        return self.piles[tier].pop()

    def _return(self, card):
        """A card leaving the grid goes under its pile, to come round again once the rest have been dealt."""
        self.piles.setdefault(self.cards[card].tier, []).insert(0, card)

    def _deal_grid(self):
        """A whole new grid, its popularity groups mixed as MIX says."""
        for card in self.grid + self.incoming:
            self._return(card)
        self.grid, self.incoming, self.fresh = [], [], set()
        while len(self.grid) < GRID and (card := self._draw()) is not None:
            self.grid.append(card)
        self.rng.shuffle(self.grid)

    def _replace_pair(self):
        """The last turn's pair makes way for the two anime drawn at its answer, in the same places."""
        self.fresh = set()
        for old, new in zip(self.pair, self.incoming):
            self.grid[self.grid.index(old)] = new
            self._return(old)
            self.fresh.add(new)
        self.incoming = []

    # ── turns ─────────────────────────────────────────────────────────────
    def _start_turn(self, now):
        eligible = self._active()
        if len(eligible) < self.MIN_PLAYERS:
            return
        if self._limits_reached():
            self.finish(now)
            return
        if self.pair and self.scored:
            self._replace_pair()
        else:
            self.fresh = set()
        if self._scheduled_turn_player in self.rotation:
            index = self.rotation.index(self._scheduled_turn_player) + 1
            order = self.rotation[index:] + self.rotation[:index]
        else:
            order = self.rotation
        self.giver = self._scheduled_turn_player = next(key for key in order if key in eligible)
        self._deal_round_players(eligible)
        self._offer_pairs()
        self.pair, self.reveal_order, self.answer_stage, self.clue = None, [], None, ""
        self.picks, self.found, self.results, self.scored = {}, set(), {}, False
        self.turn += 1
        self._mark_played(eligible)
        self._set_phase("clue", now, setting="clue")

    def _offer_pairs(self):
        offered = self.rng.sample(self.grid, min(len(self.grid), PAIRS * PICKS))
        self.pairs = [tuple(offered[index:index + PICKS]) for index in range(0, len(offered) - 1, PICKS)]

    def _turn_role_players(self):
        return self.round_players

    def _on_turn_assigned(self, previous):
        self._offer_pairs()   # the previous giver has seen their offers and will now guess

    def guessers(self):
        """Everyone dealt into the turn but the Clue Giver, in turn order."""
        return [key for key in self.round_players if key != self.giver]

    def _on_sit_out(self, key, now):
        if key == self.giver and self.phase == "clue":
            self._skip_turn(now, "Round skipped: the Clue Giver sat out.")  # nobody waits out the clue clock
            return True
        return False

    def _hurry(self, now):
        """Cut the clock short once every guesser has picked both."""
        if self.paused or self.phase != "guess":
            return
        active = self._active()
        playing = [key for key in self.guessers() if key in active]
        end = now + ALL_IN_SECONDS
        if (playing and all(len(self.picks.get(key, ())) == PICKS for key in playing)
                and (self.deadline is None or self.deadline > end)):
            self.deadline = end
            self._touch()

    def submit(self, key, event, now):
        # Pausing only stops the clock: the Clue Giver can still give the clue, and guessers can still pick.
        if (key not in self.round_players or key not in self._active() or event.get("game") != self.id
                or event.get("turn") != self.turn or event.get("phase") != self.phase):
            return False
        if self.deadline is not None and self._clock(now) >= self.deadline:
            return False
        card = event.get("card")
        if self.phase == "clue":
            pair = next((pair for pair in self.pairs if card in pair), None)
            clue = event.get("clue")
            if (key != self.giver or pair is None or event.get("role_revision", self.role_revision) != self.role_revision
                    or clue_problem(clue, *(self.cards[c].title for c in pair))):
                return False
            self.pair, self.clue = pair, clue.strip()
            self.status = ""
            self.seats[key].played = True
            self._set_phase("guess", self._clock(now), setting="guess")
            return True
        if self.phase != "guess" or key == self.giver or card not in self.grid:
            return False
        picks = self.picks.setdefault(key, [])
        if card in picks:
            picks.remove(card)
        else:
            picks.append(card)
            del picks[:-PICKS]          # a third pick replaces the oldest
        if not picks:
            del self.picks[key]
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
        elif self.phase == "clue":          # no clue: on to the next player, with a new grid
            self._deal_grid()
            giver = self.seats[self.giver].name if self.giver in self.seats else "The Clue Giver"
            self._skip_turn(now, f"Round skipped: {giver} didn’t give a clue, so a new grid.")
        elif self.phase == "guess" and not self.picks:      # nobody picked: the pair stays on the grid, a secret
            self._skip_turn(now, "Round skipped: nobody picked.")
        elif self.phase == "guess":
            count = sum(len(picks) for picks in self.picks.values())
            self._set_phase("reveal", now, token_flight(count) + TOKENS_LINGER)     # the picks fly to the cards
        elif self.phase == "reveal":
            self._answer(now)
        elif self.phase == "answer" and self.answer_stage == "first":
            self._tally()
            self.answer_stage = "second"
            self._set_phase("answer", now, setting="reveal")
        elif self.phase == "answer":
            self._set_phase("recap", now, RECAP_SECONDS)
        elif self.phase == "recap":
            if self._limits_reached():
                self.finish(now)
            else:
                self._next_turn(now)

    def _answer(self, now):
        """Show the pair one anime at a time, each with its own theme; the second one brings the points."""
        self.reveal_order = sorted(self.pair, key=self.grid.index)
        self.answer_stage = "first"
        self.rounds += 1            # counted from the first anime, so the round number stays on the TV
        self._set_phase("answer", now, setting="reveal")

    def _tally(self):
        """Score the turn (once). Guessers who picked nothing don't count against the Clue Giver."""
        if self.scored:
            return
        settings = self.settings
        self.found = {key for key, picks in self.picks.items() if set(picks) == set(self.pair)}
        results = Counter(dict.fromkeys(self.found, settings.found))
        if self.found:
            share = len(self.found) / len(self.picks)
            results[self.giver] += (settings.everyone if share == 1 else settings.half if share >= .5
                                    else settings.anyone)
        self.results = {key: points for key, points in results.items() if points}
        for key, points in self.results.items():
            if key in self.seats:
                self._give(key, points)
        self.scored = True
        self.incoming = [card for card in (self._draw(self.cards[old].tier) for old in self.pair) if card is not None]

    def finish(self, now):
        if self.phase == "finished":
            return
        if self.pair and self.phase in ("reveal", "answer"):     # the picks are in: they still score
            if self.phase == "reveal":
                self.rounds += 1
            self._tally()
        self.paused = False
        self.pause_time = None
        self._set_phase("finished", now)

    # ── what everyone sees ────────────────────────────────────────────────
    def phase_status(self):
        """Return (names asked to act, names who have) for the scoreboard's ? and check marks."""
        active = self._active()
        if self.phase == "clue":
            return {self.seats[self.giver].name}, set()
        if self.phase != "guess":
            return set(), set()
        asked = [key for key in self.guessers() if key in active]
        done = [key for key in asked if len(self.picks.get(key, ())) == PICKS]
        return {self.seats[key].name for key in asked}, {self.seats[key].name for key in done}

    def turn_record(self):
        """The turn for the session log, once it's been scored."""
        if not self.scored:
            return None
        name = {key: self.seats[key].name for key in self.round_players}
        return {
            "turn": self.rounds,
            "giver": name[self.giver],
            "clue": self.clue,
            # Nested on purpose: a top-level "filename" would count the turn as a played theme.
            "anime": [{"title": self.cards[card].title, "entry": self.cards[card].metadata_entry} for card in self.pair],
            "found": [name[key] for key in self.round_players if key in self.found],
            "picks": {name[key]: [self.cards[card].title for card in picks] for key, picks in self.picks.items()},
            "points": {name[key]: points for key, points in self.results.items()},
        }

    def card_view(self, card_id):
        card = self.cards[card_id]
        return {"id": card.id, "title": card.title, "cover": card.cover}

    def view(self, now, key=None):
        active = self._active()
        name = {player: seat.name for player, seat in self.seats.items()}
        phase = self.phase
        shown = phase in ("clue", "guess", "reveal", "answer", "recap")
        answered = phase in ("answer", "recap", "finished") and self.scored
        giver = key is not None and key == self.giver
        dealt = key in self.round_players
        players = [{"seat": self.rotation.index(player), "name": name[player], "giver": player == self.giver,
                    "picked": len(self.picks.get(player, ())), "found": player in self.found if answered else None,
                    "points": self.results.get(player, 0) if answered else None}
                   for player in self.round_players]
        guessing = [player for player in self.guessers() if player in active]
        if phase == "answer" and self.answer_stage == "first":
            revealed = self.reveal_order[:1]        # one anime of the pair so far
        else:
            revealed = self.reveal_order if phase in ("answer", "recap", "finished") else []
        return {
            **self._base_view(now, key),
            "grid": [self.card_view(card) for card in self.grid] if shown else [],
            "fresh": sorted(self.fresh) if phase in ("clue", "guess") else [],
            "giver": name[self.giver] if self.giver and shown else None,
            "clue": self.clue or None,
            "role": ("giver" if giver else "guesser") if dealt and shown else None,
            # The Clue Giver's choice is theirs alone until the answer, which shows it one anime at a time.
            "pairs": [list(pair) for pair in self.pairs] if giver and phase == "clue" else [],
            "pair": list(self.pair) if self.pair and giver and phase in ("guess", "reveal") else revealed or None,
            "answer_stage": self.answer_stage if phase == "answer" else None,
            "players": players if shown else [],
            "picks": [{"name": name[player], "cards": list(picks)} for player, picks in self.picks.items()]
            if phase in ("reveal", "answer", "recap") else [],
            "own_picks": list(self.picks.get(key, ())),
            "found": [name[player] for player in self.round_players if player in self.found] if answered else [],
            "awards": [{"name": name[player], "points": points} for player, points in self.results.items()]
            if answered else [],
            "can_clue": giver and key in active and phase == "clue",
            "can_guess": dealt and not giver and key in active and phase == "guess",
            "ready": sum(len(self.picks.get(player, ())) == PICKS for player in guessing),
            "guessing": len(guessing),
            "scoring": {field: getattr(self.settings, field) for field in ("found", "everyone", "half", "anyone")},
            "waiting_for": [name[player] for player in self.round_players if player in active
                            and ((phase == "clue" and player == self.giver)
                                 or (phase == "guess" and player != self.giver
                                     and len(self.picks.get(player, ())) < PICKS))],
            "playing": revealed[-1] if phase in ("answer", "recap") and revealed else None,     # the latest one's theme
            "last_turn": phase == "recap" and self._limits_reached(),
            "seats": [{"name": self.seats[player].name} for player in self.rotation
                      if player in active and phase == "lobby"],
            "standings": self._standings_view(key, Counter(self.results) if phase in ("answer", "recap") else None),
        }
