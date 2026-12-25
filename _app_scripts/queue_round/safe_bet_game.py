"""Rules for Safe Bet: one player (the namer, in turn) names as many anime as they can that fit a category, and
everyone else bets how many they'll manage.

The namer secretly picks the category from three: one an easy one, the others of different kinds (see
safe_bet_categories); only the chosen one is shown. Once a round (a setting) the namer can re-roll, swapping all
three for new ones; the old ones don't come back. The others then bet in secret: their bets show only at the
end of the turn, and the board shows who has bet. Then a 3, 2, 1 countdown (the namer can start typing a search),
and on GO the namer names anime through the answer search, against a clock that starts over with each right
answer. Any season or spin-off of a show that fits counts, once per show; release dates, title letters, types
and low scores use the selected anime.
The first anime that doesn't fit ends the turn, as does the clock running out. So does a count past every bet:
no more answers could change the scores.

Scoring: the closest bet to the final count scores, over or under (ties all do), an exact one more. A setting
brings back the old rule, the closest bet without going over, where a bet over the count scores nothing. The
namer scores for the share of submitted bets under their count, earning points for each quarter of that total
(rounded up), with a bonus for beating them all.

A round is one namer's turn. The namer passes round the table, and everyone names once before anyone names
twice. Players who join can bet until the betting closes; one who leaves drops out of the order. A round nobody plays is
skipped, uncounted: the namer picking no category in time (their go this time round the table), or nobody betting.
"""

from collections import Counter
from dataclasses import dataclass
from itertools import islice
import random

from _app_scripts.queue_round.party_game import (
    ALL_IN_SECONDS, RECAP_SECONDS, REROLL, PartyGame, quarter_points, quarter_points_text,
)
from _app_scripts.queue_round.safe_bet_categories import OFFERS, WELL_KNOWN


TITLE = "Safe Bet"
MIN_PLAYERS = 2
MOST_BET = 99
NAMER_GRACE = 6.0       # seconds the namer can be gone (a dropped connection) before their turn ends
ANSWER_GAP = 0.5        # seconds between answers (a double tap counts once)
TYPING_LENGTH = 40      # characters of the namer's search the TV shows
TYPING_RESULTS = 5      # ...and results under it
BEAT_SECONDS = 3        # let the final correct answer and the celebration land before revealing the bets
READY_SECONDS = 3       # the countdown before the naming: 3, 2, 1, then GO and the clock starts
SAMPLE_ANSWERS = 3      # the lobby's pictures: anime named for the sample category, before one that doesn't fit...
SAMPLE_MISSES = 20      # ...picked from this many of the best-known anime that don't
SAMPLE_TRIES = 12       # categories tried for the sample (most fit enough well-known anime at once)


@dataclass(frozen=True)
class Settings:
    pick: int = 20          # seconds for the namer to choose a category
    reroll: bool = True     # the namer can swap all three categories for new ones, once a round
    bet: int = 25           # seconds to bet
    answer: int = 15        # seconds for each answer: every right one starts the clock again
    result: int = 12        # seconds on the bets and the count
    rounds: int = 0         # the game ends after this many rounds (one namer's turn each); 0 for no limit
    target: int = 0         # ...or once someone reaches this score; 0 for none
    tiebreak: bool = False  # a tie for the lead at the end plays on until someone's ahead
    closest: int = 2        # the closest bet to the count, over or under (ties all score)
    not_over: bool = False  # ...only among bets that aren't over the count: a bet over scores nothing
    exact: int = 1          # ...more when it's exactly right
    beat: int = 1           # the namer, for each quarter of submitted bets under their count (rounded up)
    perfect: int = 1        # bonus for the namer if every submitted bet is under their count


def bet_value(choice):
    """A bet from the player page ("0" to "99"), or None."""
    if not isinstance(choice, str) or not choice.isdigit() or len(choice) > 2:
        return None
    value = int(choice)
    return value if 0 <= value <= MOST_BET else None


def bet_points(bets, count, settings):
    """{player: points} for the bettors, and the namer's points, given the final count. The closest bet scores,
    over or under; with not_over, only bets that aren't over the count can."""
    def eligible(bet):
        return bet <= count or not settings.not_over

    best = min((abs(count - bet) for bet in bets.values() if eligible(bet)), default=None)
    points = Counter()
    for key, bet in bets.items():
        if eligible(bet) and abs(count - bet) == best:
            points[key] += settings.closest + (settings.exact if bet == count else 0)
    beaten = sum(bet < count for bet in bets.values())
    namer_points = quarter_points(beaten, len(bets), settings.beat)
    if bets and beaten == len(bets):
        namer_points += settings.perfect
    return points, namer_points


class Game(PartyGame):
    DROP_IN_PHASES = ("pick", "bet")
    DROP_IN_ACTION_PHASES = ("bet",)
    ACTION_PHASES = ("pick", "bet", "run")     # the host can add time to these
    MIN_PLAYERS = MIN_PLAYERS
    ROUND_PHASES = ("waiting", "pick", "bet", "ready", "run")
    OPENING_PHASES = ("pick",)
    TURN_ROLE = ("pick", "namer", "Namer")

    def __init__(self, pool, settings, catalog, *, rng=None):
        super().__init__(settings, rng=rng)
        self.pool = pool                # the categories: offers, and whether an answer fits
        self.pool.rng = self.rng
        self.catalog = catalog          # answer id -> Anime, or None
        self.cards = {}                 # answers named this game, by id (themes and covers)
        self.namer = None
        self.round_players = []         # everyone dealt into this turn: the namer and the bettors
        self.named_lap = set()          # who has named this time round the table (everyone names once first)
        self.offers = []                # categories the namer chooses from
        self.category = None
        self.bets = {}                  # player -> how many they bet the namer names
        self.answers = []               # the right answers, in order (the search's Anime)
        self.mistake = None             # the answer that didn't fit, ending the turn
        self.ending = None              # why the turn ended: "mistake", "time", "beat" (past every bet) or "left"
        self.examples = []              # best-known anime that fit and weren't named, for the reveal
        self.last_answer = None         # when the namer last answered
        self.namer_gone = None          # when the namer went missing during their turn
        self.typing = None              # {"query", "titles"}: the namer's search, shown on the TV (no revision)
        self.results = {}
        self.scored = False
        self.cut_short = False          # the host ended the game mid-naming: the final page shows how it stood
        self.samples = None             # the lobby's sample categories and anime (see rules_samples)

    def _round_limit(self):
        return self.settings.rounds

    def badge_name(self):
        """The namer, for the scoreboard's badge."""
        if self.phase in ("pick", "bet", "ready", "run", "success", "result") and self.namer in self.seats:
            return self.seats[self.namer].name
        return None

    # ── turns ─────────────────────────────────────────────────────────────
    def _next_namer(self, eligible):
        """The next player round the table after the last namer who hasn't named since everyone last did."""
        if self.namer in self.rotation:
            index = self.rotation.index(self.namer) + 1
            order = self.rotation[index:] + self.rotation[:index]
        else:
            order = self.rotation
        return next((key for key in order if key in eligible and key not in self.named_lap), None)

    def _start_turn(self, now):
        eligible = self._active()
        if len(eligible) < self.MIN_PLAYERS:
            return
        if self._limits_reached():
            self.finish(now)
            return
        namer = self._next_namer(eligible)
        if namer is None:       # everyone still here has named: round the table again
            self.named_lap = set()
            namer = self._next_namer(eligible)
        self.namer = self._scheduled_turn_player = namer
        self._deal_round_players(eligible)
        self.offers = self.pool.offer()
        self.rerolled = False
        self.category = None
        self.bets, self.answers, self.mistake, self.ending, self.examples = {}, [], None, None, []
        self.last_answer, self.namer_gone, self.typing = None, None, None
        self.results, self.scored = {}, False
        self.turn += 1
        self._mark_played(eligible)
        self._set_phase("pick", now, setting="pick")

    def _turn_role_players(self):
        return self.round_players

    def _on_turn_assigned(self, previous):
        """A new namer: fresh categories to choose from (the old namer saw these), and a re-roll of their own."""
        self.offers = self.pool.offer()
        self.rerolled = False
        self.namer_gone = None

    def bettors(self):
        """Everyone dealt into the turn but the namer, in turn order."""
        return [key for key in self.round_players if key != self.namer]

    def _choose(self, category, now):
        """The category's chosen: the betting starts."""
        self.category = category
        self.used_keys.append(category.key)
        self.status = ""
        self._set_phase("bet", now, setting="bet")
        self._hurry(now)

    def _namer_left(self, now):
        """The namer sat out or dropped: before the naming, the next player's turn; during it, the count stands."""
        if self.phase in ("pick", "bet", "ready"):
            self._skip_turn(now, "Round skipped: the namer left.")
        elif self.phase == "run":
            self.status = "The namer left, so the turn ended early."
            self._end_run(now, "left")

    def _on_sit_out(self, key, now):
        if key == self.namer and self.phase in ("pick", "bet", "ready", "run"):
            self._namer_left(now)
            return True
        return False

    def _hurry(self, now):
        """Cut the betting short once everyone still here has bet."""
        if self.paused or self.phase != "bet":
            return
        active = self._active()
        waiting = [key for key in self.bettors() if key in active and key not in self.bets]
        end = now + ALL_IN_SECONDS
        if not waiting and (self.deadline is None or self.deadline > end):
            self.deadline = end
            self._touch()

    def tick(self, now):
        if self.phase in ("pick", "bet", "ready", "run") and not self.paused:
            if self.namer in self._active():
                self.namer_gone = None
            elif self.namer_gone is None:
                self.namer_gone = now
            elif now - self.namer_gone >= NAMER_GRACE:
                self._namer_left(now)
                return
        super().tick(now)

    # ── actions ───────────────────────────────────────────────────────────
    def submit(self, key, event, now):
        # Pausing only stops the clock: the namer can still choose and name, and everyone can still bet.
        if event.get("game") != self.id or event.get("turn") != self.turn or event.get("phase") != self.phase:
            return False
        if self.deadline is not None and self._clock(now) >= self.deadline:
            return False
        if self.phase == "pick":
            if key != self.namer or key not in self._active():
                return False
            if event.get("role_revision", self.role_revision) != self.role_revision or self._stale_deal(event):
                return False
            choice = event.get("choice")
            if choice == REROLL:
                return self._can_reroll() and self._reroll(
                    now, self.pool.offer(avoid=[category.key for category in self.offers]))
            if choice not in [str(index) for index in range(len(self.offers))]:
                return False
            self._choose(self.offers[int(choice)], self._clock(now))
            return True
        if self.phase == "bet":
            bet = bet_value(event.get("choice"))
            if key not in self.bettors() or key not in self._active() or bet is None:
                return False
            self.bets[key] = bet            # sent again, it replaces the one they had, until betting ends
            self.seats[key].played = True
            self._touch()
            self._hurry(now)
            return True
        if self.phase == "run":
            return key == self.namer and self._answer(event.get("card"), now)
        return False

    def named_franchises(self):
        return {anime.franchise for anime in self.answers}

    def _answer(self, answer_id, now):
        """A right answer starts the clock again, or ends the turn once the count is past every bet; one that
        doesn't fit ends the turn. A show already named, or an anime that can't be checked, is turned away without
        counting against them."""
        if self.last_answer is not None and now - self.last_answer < ANSWER_GAP:
            return False
        anime = self.catalog.get(answer_id)
        if anime is None or anime.franchise in self.named_franchises():
            return False
        fits = self.pool.fits(self.category, anime)
        if fits is None:
            return False
        self.last_answer = now
        self.cards[anime.id] = anime
        self.typing = None
        if not fits:
            self.mistake = anime
            self._end_run(self._clock(now), "mistake")
            return True
        self.answers.append(anime)
        if self.bets and len(self.answers) > max(self.bets.values()):
            # Past every bet: the closest is the highest, and every bet is under, however many more they name.
            self._end_run(self._clock(now), "beat")
            return True
        self._set_timer(self._clock(now), setting="answer")
        self._touch()
        return True

    def show_typing(self, typing):
        """The namer's latest search for the TV: (turn, answers so far, query, titles), or None. A search from
        before the latest answer is stale (the namer's box empties with each answer). It changes no revision:
        the TV repaints for it, and the player views don't carry it."""
        if (typing is None or self.phase not in ("ready", "run") or typing[0] != self.turn
                or typing[1] != len(self.answers)
                or not typing[2].strip()):
            self.typing = None
        else:
            self.typing = {"query": typing[2][:TYPING_LENGTH], "titles": list(typing[3][:TYPING_RESULTS])}

    # ── the clock ─────────────────────────────────────────────────────────
    def advance(self, now):
        if self.paused:
            self.pause(now)
        if self.phase == "lobby":
            if self._lobby_start(now):      # the host's start: a countdown, or at once if it's counting
                self._start_turn(now)
        elif self.phase == "waiting":
            self._start_turn(now)
        elif self.phase == "pick":          # nothing chosen in time: the namer's turn is skipped
            self.named_lap.add(self.namer)  # ...till everyone else has named
            self._skip_turn(now, f"Round skipped: {self._name(self.namer)} didn’t pick a category." if self.offers
                            else "Round skipped: no categories left to offer.")
        elif self.phase == "bet" and not self.bets:     # nobody to beat or score: skipped (the namer named nothing)
            self._skip_turn(now, "Round skipped: nobody bet.")
        elif self.phase == "bet":           # the countdown: the namer can type, and answers count from GO
            self.status = ""
            self._set_phase("ready", now, READY_SECONDS)
        elif self.phase == "ready":
            self._set_phase("run", now, setting="answer")
        elif self.phase == "run":
            self._end_run(now, "time")
        elif self.phase == "success":
            self._set_phase("result", now, setting="result")
        elif self.phase == "result":
            self._set_phase("recap", now, RECAP_SECONDS)
        elif self.phase == "recap":
            if self._limits_reached():
                self.finish(now)
            else:
                self._next_turn(now)

    def _name(self, key):
        return self.seats[key].name if key in self.seats else "The namer"

    def _end_run(self, now, ending):
        self.ending = ending
        self.typing = None
        self._score()
        self.examples = self.pool.examples(self.category, self.named_franchises() | (
            {self.mistake.franchise} if self.mistake else set()))
        for example in self.examples:
            self.cards[example.id] = self.catalog.get(example.id) or example
        if ending == "beat":
            self._set_phase("success", now, BEAT_SECONDS)
        else:
            self._set_phase("result", now, setting="result")

    def _score(self):
        if self.scored or self.category is None:
            return
        bettors, namer = bet_points(self.bets, len(self.answers), self.settings)
        if namer and self.namer is not None:
            bettors[self.namer] += namer
        self.results = {key: points for key, points in bettors.items() if points}
        for key, points in self.results.items():
            if key in self.seats:
                self._give(key, points)
        self.scored = True
        self.rounds += 1
        self.named_lap.add(self.namer)

    def finish(self, now):
        if self.phase == "finished":
            return
        if self.phase == "run":         # the count so far stands
            self.ending = "time"
            self._score()
            self.cut_short = True
        self.paused = False
        self.pause_time = None
        self._set_phase("finished", now)

    # ── what everyone sees ────────────────────────────────────────────────
    def phase_status(self):
        """Return (names asked to act, names who have) for the scoreboard's ? and check marks."""
        if self.phase in ("pick", "ready", "run"):
            return ({self.seats[self.namer].name} if self.namer in self.seats else set()), set()
        if self.phase != "bet":
            return set(), set()
        active = self._active()
        asked = [key for key in self.bettors() if key in active]
        return {self.seats[key].name for key in asked}, {self.seats[key].name for key in asked if key in self.bets}

    def turn_record(self):
        """The turn for the session log, once it's been scored."""
        if not self.scored:
            return None
        name = {key: self.seats[key].name for key in self.seats}
        return {
            "turn": self.rounds,
            "category": self.category.text,
            "namer": name.get(self.namer),
            # Titles only: a "filename" would count the turn as a played theme.
            "named": [self.category.answer_title(anime) for anime in self.answers],
            "mistake": self.category.answer_title(self.mistake) if self.mistake else None,
            "bets": {name[key]: bet for key, bet in self.bets.items() if key in name},
            "points": {name[key]: points for key, points in self.results.items() if key in name},
        }

    def anime_view(self, anime, category=None):
        category = category or self.category
        return {"id": anime.id, "title": category.answer_title(anime), "cover": anime.cover}

    def rules_samples(self):
        """For the lobby's pictures, picked once: three categories as a namer is offered them, the one picked (an
        easy one if it can be) with a few of the best-known anime that fit it, and a well-known one that doesn't."""
        if self.samples is None:
            rng = random.Random()
            categories = list(self.pool.categories)
            rng.shuffle(categories)
            categories.sort(key=lambda category: not category.easy)
            entries = sorted(self.pool.index.entries.values(), key=lambda entry: -entry.members)
            self.samples = {}
            for category in categories[:SAMPLE_TRIES]:
                fitting = self.pool.examples(category)
                if len(fitting) < 2:
                    continue
                named = rng.sample(fitting, min(SAMPLE_ANSWERS, len(fitting)))
                franchises = {anime.franchise for anime in named}
                misses = list(islice((entry.anime for entry in entries
                                      if entry.members >= WELL_KNOWN and entry.anime.franchise not in franchises
                                      and self.pool.fits(category, entry.anime) is False), SAMPLE_MISSES))
                if not misses:
                    continue
                offers = [category]
                for other in sorted(categories, key=lambda other: other.easy):      # the rest aren't easy ones
                    if len(offers) < OFFERS and other.kind not in {offer.kind for offer in offers}:
                        offers.append(other)
                offers += [other for other in categories if other not in offers][:OFFERS - len(offers)]
                rng.shuffle(offers)
                self.samples = {"offers": [offer.text for offer in offers], "picked": offers.index(category),
                                "answers": [self.anime_view(anime, category) for anime in named],
                                "mistake": self.anime_view(rng.choice(misses), category)}
                break
        return self.samples

    def player_view(self, now, key, host=False):
        return self.view(now, key, host=host)

    def view(self, now, key=None, host=False):
        active = self._active()
        name = {player: seat.name for player, seat in self.seats.items()}
        phase = self.phase
        playing = phase in ("pick", "bet", "ready", "run", "success", "result", "recap")
        revealed = phase in ("result", "recap") or (phase == "finished" and self.cut_short)
        namer = key is not None and key == self.namer
        bettors = [{"name": name[player], "in": player in self.bets,
                    "bet": self.bets.get(player) if revealed or player == key else None,
                    "points": self.results.get(player, 0) if revealed else None}
                   for player in self.bettors()] if playing or revealed else []
        best = playing_card = None
        if self.answers and revealed:       # the best-known answer's theme plays at the reveal
            best = max(self.answers, key=lambda anime: anime.members)
            playing_card = best.id if phase in ("result", "recap") else None
        view = {
            **self._base_view(now, key),
            "namer": name.get(self.namer) if playing or revealed else None,
            "role": ("namer" if namer else "bettor" if key in self.bettors() else None) if playing else None,
            "offers": [{"text": category.text, "kind": category.kind} for category in self.offers]
            if namer and phase == "pick" else [],
            "can_pick": namer and phase == "pick" and key in active,
            "can_reroll": namer and phase == "pick" and key in active and self._can_reroll(),
            "deal": self.deal,
            "reroll": self.settings.reroll,
            "can_bet": key in self.bettors() and key in active and phase == "bet",
            "can_search": namer and phase in ("ready", "run"),       # typing from the countdown...
            "can_name": namer and phase == "run",                       # ...answering from GO
            "category": {"text": self.category.text, "kind": self.category.kind, "hide": self.category.hide,
                         "specific_search": self.category.specific_search}
            if self.category and phase in ("bet", "ready", "run", "success", "result", "recap", "finished") else None,
            "bettors": bettors,
            "betting": sum(player in active for player in self.bettors()) if phase == "bet" else 0,
            "bets_in": sum(player in self.bets for player in self.bettors()),
            "own_bet": self.bets.get(key),
            "count": len(self.answers),
            "answers": [self.anime_view(anime) for anime in self.answers] if playing or revealed else [],
            "mistake": self.anime_view(self.mistake) if self.mistake and revealed else None,
            "ending": self.ending if revealed or phase == "success" else None,
            "examples": [self.anime_view(anime) for anime in self.examples] if revealed else [],
            "known": self.category.known if self.category and revealed else None,
            "namer_points": self.results.get(self.namer, 0) if revealed else None,
            "awards": [{"name": name[player], "points": points} for player, points in self.results.items()
                       if player in name] if revealed else [],
            "playing": playing_card,
            "best": best.id if best else None,
            "scoring": {"closest": self.settings.closest, "exact": self.settings.exact, "beat": self.settings.beat,
                        "perfect": self.settings.perfect, "share_tiers": quarter_points_text(self.settings.beat),
                        "not_over": self.settings.not_over},
            "answer_seconds": self.settings.answer,
            "last_turn": phase == "recap" and self._limits_reached(),
            "seats": [{"name": self.seats[player].name} for player in self.rotation
                      if player in active and phase == "lobby"],
            "standings": self._standings_view(key, Counter(self.results) if phase in ("result", "recap") else None),
            "rules_samples": self.rules_samples() if key is None and phase == "lobby" else None,
        }
        if key is None:         # the board shows what the namer types; the player pages don't need it
            view["typing"] = self.typing if phase in ("ready", "run") else None
        return view
