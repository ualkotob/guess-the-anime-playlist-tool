"""Rules for Higher or Lower: one anime's MAL score (or member count) is on the screen, another comes in hidden,
and everyone calls whether its number is higher or lower. The new one then becomes the one to beat. Questions
come in rounds; the top three of each round score. A round is skipped, uncounted, if a question goes by without a
call and nobody's made one yet that round."""

from collections import Counter
from dataclasses import dataclass
import math
import random

from _app_scripts.queue_round import party_history
from _app_scripts.queue_round.party_game import ALL_IN_SECONDS, RECAP_SECONDS, PartyGame, token_flight


TITLE = "Higher or Lower"
MIN_PLAYERS = 1
MEASURES = ("score", "members")
CHOICES = ("higher", "lower")
DECK_MINIMUM = 30
COUNT_UP = 1.3          # the hidden number counting up at the reveal
REVEAL_HOLD = 1.7       # ...then the answer stays up before the next one slides in
# A mix of matchups: some obvious, mostly middling, some close; never two obvious ones in a row.
DIFFICULTY = {"easy": .25, "medium": .5, "hard": .25}
BANDS = {   # how far apart the two numbers are: score in points, members as a ratio
    "score": {"easy": (0.9, math.inf), "medium": (0.35, 0.9), "hard": (0.08, 0.35)},
    "members": {"easy": (4.0, math.inf), "medium": (1.7, 4.0), "hard": (1.1, 1.7)},
}
NEXT_BAND = {"easy": ("medium", "hard"), "medium": ("hard", "easy"), "hard": ("medium", "easy")}
TIER_SHARE = {0: 1 / 3, 1: 1 / 3, 2: 1 / 3}     # challengers by popularity: an even mix keeps the game fresh
TRAP = .4               # score calls that prefer a challenger whose popularity points the wrong way
SAME_TIER = .8          # member calls that look first for a challenger about as popular as the one on screen


def value_of(card, measure):
    return card.score if measure == "score" else card.members


def gap(measure, a, b):
    """How far apart two numbers are: in points for score, as a ratio for members."""
    if measure == "score":
        return abs(a - b)
    low, high = sorted((a, b))
    return high / low if low > 0 else math.inf


def value_text(measure, value):
    """A score to two decimals; a member count short, to three figures (1.32M, 318K, 45.3K). The closest
    member matchups are still 10% apart, so two different counts never read the same."""
    if measure == "score":
        return f"{value:.2f}"
    value = max(0, int(value))
    if value < 1000:
        return str(value)
    for divisor, unit, bigger in ((1e3, "K", "M"), (1e6, "M", "B"), (1e9, "B", None)):
        scaled = value / divisor
        if scaled >= 1000 and bigger:
            continue
        digits = 2 if scaled < 9.995 else 1 if scaled < 99.95 else 0     # by what it rounds to: 100K, not 100.0K
        text = f"{scaled:.{digits}f}"
        if float(text) >= 1000 and bigger:      # 999,600 rounds up: it's 1.00M, not 1000K
            return f"{value / (divisor * 1000):.2f}{bigger}"
        return text + unit


@dataclass(frozen=True)
class Settings:
    guess: int = 15         # seconds to call each one
    group: int = 5          # questions per round; the round's top three score
    score: bool = True      # questions on MAL score...
    members: bool = True    # ...and on MAL members; with both, the rounds take turns
    rounds: int = 0         # the game ends after this many rounds; 0 for no limit
    target: int = 0         # ...or once someone reaches this score; 0 for none
    tiebreak: bool = False  # a tie for the lead at the end plays on, a round at a time, until someone's ahead
    first: int = 3          # most right answers in a round
    second: int = 2         # ...the next most
    third: int = 1          # ...and the next


@dataclass(frozen=True)
class Card:
    id: str
    title: str
    cover: str
    score: float = 0.0
    members: int = 0
    tier: int = 0           # popularity group (well known, middling, obscure)
    series: str = ""        # a challenger is never from the same series as the one it's up against
    tracks: tuple[str, ...] = ()
    metadata_entry: str | None = None
    key: str = ""           # the anime's lasting name (its MAL id), for the playlist's history


class Game(PartyGame):
    DROP_IN_ACTION_PHASES = ("guess",)
    ACTION_PHASES = ("guess",)     # the host can add time to these
    MIN_PLAYERS = MIN_PLAYERS
    ROUND_PHASES = ("waiting", "guess", "reveal")
    OPENING_PHASES = ("guess",)

    def __init__(self, cards, settings, *, rng=None, past=None):
        super().__init__(settings, rng=rng)
        self.cards = {card.id: card for card in cards}
        self.used = set()           # cards already in the game; they come round again only once the deck runs out
        self.past = past or {}      # {key: age} of anime the last games on this playlist showed
        self.measure_turn = -1
        self.measure = None
        self.anchor = None          # on screen with its number
        self.challenger = None      # hidden until the reveal
        self.previous = None        # the one before, sliding away as the next question comes in
        self.upcoming = None        # the next challenger, chosen at the reveal so its cover is ready
        self.question = 0           # in this round, from 1
        self.difficulty = None
        self.picks = {}             # player -> "higher" or "lower"
        self.answer = None          # the right call, once revealed
        self.correct = Counter()    # player -> right calls this round
        self.asked = []             # this round's questions, for the log
        self.results = {}           # player -> points for the round
        self.scored = False
        self.samples = None         # the lobby's sample pair (see rules_samples)

    def _round_limit(self):
        return self.settings.rounds

    def _measures(self):
        return [measure for measure in MEASURES if getattr(self.settings, measure)] or list(MEASURES)

    def rules_samples(self):
        """For the lobby's pictures: two well-known anime from different series, picked once, a middling call
        apart on both measures if it can, shown on the first measure in play."""
        if self.samples is None:
            rng = random.Random()
            cards = [card for card in self.cards.values() if card.score > 0 and card.members > 0]
            least = min((card.tier for card in cards), default=0)
            known = [card for card in cards if card.tier == least]
            known = known if len(known) >= 2 else cards
            pair = None
            for _attempt in range(200 if len(known) >= 2 else 0):
                a, b = rng.sample(known, 2)
                if a.series and a.series == b.series:
                    continue
                pair = pair or (a, b)
                if all(BANDS[measure]["medium"][0] <= gap(measure, value_of(a, measure), value_of(b, measure))
                       < BANDS[measure]["medium"][1] for measure in MEASURES):
                    pair = (a, b)
                    break
            self.samples = [{"id": card.id, "title": card.title, "cover": card.cover, "score": card.score,
                             "members": card.members} for card in pair] if pair else []
        if not self.samples:
            return {}
        measure = self._measures()[0]
        anchor, challenger = ({"id": card["id"], "title": card["title"], "cover": card["cover"],
                               "value": card[measure], "text": value_text(measure, card[measure])}
                              for card in self.samples)
        return {"measure": measure, "anchor": anchor, "challenger": challenger,
                "answer": "higher" if challenger["value"] > anchor["value"] else "lower"}

    # ── matchups ──────────────────────────────────────────────────────────
    def key_of(self, card):
        return card.key or card.title

    def _pool(self, measure, exclude=()):
        """The anime a call on this measure can use, not yet seen this game; once they've all been seen, they come
        round again. Ones the last games on this playlist showed sit out while there are plenty of others."""
        pool = [card for card in self.cards.values() if value_of(card, measure) > 0 and card.id not in exclude]
        fresh = [card for card in pool if card.id not in self.used]
        if len(fresh) < 2:
            self.used -= {card.id for card in pool}
            fresh = pool
        return party_history.rested(fresh, self.key_of, self.past)

    def _use(self, *card_ids):
        """Cards brought into play: not again this game, and noted for the playlist's history."""
        for card_id in card_ids:
            if card_id and card_id not in self.used:
                self.used.add(card_id)
                self.used_keys.append(self.key_of(self.cards[card_id]))

    def _opening(self, measure):
        """A round's first anime: from a popularity group drawn at random (member rounds then mostly stay at
        that level), with a number in the middle of its group's, so either call is possible."""
        pool = self._pool(measure, (self.anchor, self.challenger))
        if not pool:
            return None
        tier = self.rng.choice(sorted({card.tier for card in pool}))
        group = [card for card in pool if card.tier == tier]
        values = sorted(value_of(card, measure) for card in group)
        low, high = values[len(values) * 3 // 10], values[len(values) * 7 // 10]
        middling = [card for card in group if low <= value_of(card, measure) <= high]
        return self.rng.choice(middling or group).id

    def _pick_difficulty(self):
        names = list(DIFFICULTY)
        if self.difficulty == "easy":
            names.remove("easy")
        return self.rng.choices(names, weights=[DIFFICULTY[name] for name in names])[0]

    def _challenger_for(self, anchor_id, exclude=()):
        """The next anime to call against the one on screen: an even mix of well-known, middling and obscure
        anime, and of obvious, middling and close matchups, either way up; never the same series and never a
        near tie."""
        measure = self.measure
        anchor = self.cards[anchor_id]
        value = value_of(anchor, measure)
        pool = [card for card in self._pool(measure, (anchor_id, *exclude))
                if card.id != anchor_id and card.id not in exclude
                and not (anchor.series and card.series == anchor.series)]
        difficulty = self._pick_difficulty()
        direction = self.rng.choice(CHOICES)
        ways = (direction, "lower" if direction == "higher" else "higher")
        for tier in self._tier_order(pool, anchor):     # the popularity group first, so the mix stays even
            group = [card for card in pool if card.tier == tier]
            for band in (difficulty, *NEXT_BAND[difficulty]):
                low, high = BANDS[measure][band]
                for way in ways:
                    candidates = [card for card in group if low <= gap(measure, value, value_of(card, measure)) < high
                                  and (value_of(card, measure) > value) == (way == "higher")]
                    if candidates:
                        self.difficulty = band
                        return self._choose(candidates, anchor).id
        return None

    def _tier_order(self, pool, anchor):
        """Popularity groups to try, drawn for an even mix. A member call mostly looks first for one about as
        popular as the anime on screen: member counts follow popularity, so between a well-known anime and an
        obscure one the well-known one nearly always has more."""
        weights = {tier: TIER_SHARE.get(tier, .1) for tier in sorted({card.tier for card in pool})}
        order = []
        if self.measure == "members" and anchor.tier in weights and self.rng.random() < SAME_TIER:
            order.append(anchor.tier)
            del weights[anchor.tier]
        while weights:
            tier = self.rng.choices(list(weights), weights=list(weights.values()))[0]
            order.append(tier)
            del weights[tier]
        return order

    def _choose(self, candidates, anchor):
        if self.measure == "score" and self.difficulty != "easy" and self.rng.random() < TRAP:
            # Popular isn't the same as well rated: the bigger anime is the lower-rated one, or the other way.
            traps = [card for card in candidates
                     if (card.members > anchor.members) != (card.score > anchor.score)]
            candidates = traps or candidates
        return self.rng.choice(candidates)

    # ── rounds and questions ──────────────────────────────────────────────
    def _start_round(self, now):
        if len(self._active()) < self.MIN_PLAYERS:
            return
        if self._limits_reached():
            self.finish(now)
            return
        measures = self._measures()
        self.measure_turn += 1
        self.measure = measures[self.measure_turn % len(measures)]
        self.correct, self.asked, self.results, self.scored = Counter(), [], {}, False
        self.question, self.previous, self.upcoming, self.difficulty = 0, None, None, None
        self.anchor = self._opening(self.measure)
        self.challenger = self._challenger_for(self.anchor) if self.anchor else None
        if self.challenger is None:
            self.finish(now)
            return
        self._use(self.anchor, self.challenger)
        self._ask(now)

    def _start_turn(self, now):
        self._start_round(now)

    def _ask(self, now):
        self.question += 1
        self.picks, self.answer = {}, None
        self.turn += 1
        self._mark_played(self._active())
        self._set_phase("guess", now, setting="guess")

    def _hurry(self, now):
        """Cut the clock short once everyone has called it (calls can still change)."""
        if self.paused or self.phase != "guess":
            return
        active = self._active()
        end = now + ALL_IN_SECONDS
        if active and all(key in self.picks for key in active) and (self.deadline is None or self.deadline > end):
            self.deadline = end
            self._touch()

    def submit(self, key, event, now):
        # Pausing only stops the clock: players can still make their call.
        if (key not in self._active() or event.get("game") != self.id or event.get("turn") != self.turn
                or event.get("phase") != self.phase or self.phase != "guess"):
            return False
        if self.deadline is not None and self._clock(now) >= self.deadline:
            return False
        choice = event.get("choice")
        if choice not in CHOICES:
            return False
        self.picks[key] = choice
        self.seats[key].played = True
        self._hurry(now)
        self._touch()
        return True

    def advance(self, now):
        if self.paused:
            self.pause(now)
        if self.phase == "lobby":
            if self._lobby_start(now):      # the host's start: a countdown, or at once if it's counting
                self._start_round(now)
        elif self.phase == "waiting":
            self._start_round(now)
        elif self.phase == "guess" and not self.picks and not any(question[3] for question in self.asked):
            self._skip_turn(now, "Round skipped: nobody made a call.")      # nobody's playing this round
        elif self.phase == "guess":
            self._reveal(now)
        elif self.phase == "reveal":
            if self.question < self.settings.group and self.upcoming:
                self.previous, self.anchor, self.challenger = self.anchor, self.challenger, self.upcoming
                self.upcoming = None
                self._ask(now)
            else:
                self._end_round(now)
        elif self.phase == "recap":
            if self._limits_reached():
                self.finish(now)
            else:
                self._set_phase("waiting", now)
                if not self.paused:
                    self._start_round(now)

    def _reveal(self, now):
        anchor, challenger = self.cards[self.anchor], self.cards[self.challenger]
        self.answer = "higher" if value_of(challenger, self.measure) > value_of(anchor, self.measure) else "lower"
        right = [key for key, choice in self.picks.items() if choice == self.answer]
        self.correct.update(right)
        self.asked.append((self.anchor, self.challenger, self.answer, dict(self.picks), self.difficulty))
        if self.question < self.settings.group:
            self.upcoming = self._challenger_for(self.challenger, (self.anchor,))
            self._use(self.upcoming)
        self._set_phase("reveal", now, (token_flight(len(self.picks)) if self.picks else 0) + COUNT_UP + REVEAL_HOLD)

    def _score_round(self):
        """The round's top three by right calls (tied players share a place); nobody scores with none right."""
        if self.scored:
            return
        places = (self.settings.first, self.settings.second, self.settings.third)
        counts = {key: count for key, count in self.correct.items() if count and key in self.seats}
        levels = sorted(set(counts.values()), reverse=True)[:len(places)]
        self.results = {key: places[levels.index(count)] for key, count in counts.items()
                        if count in levels and places[levels.index(count)]}
        for key, points in self.results.items():
            self._give(key, points)
        self.scored = True
        self.rounds += 1

    def _end_round(self, now):
        self._score_round()
        self._set_phase("recap", now, RECAP_SECONDS)

    def finish(self, now):
        if self.phase == "finished":
            return
        if self.asked and self.phase in ("guess", "reveal"):    # a round cut short still scores what was called
            self._score_round()
        self.paused = False
        self.pause_time = None
        self._set_phase("finished", now)

    # ── what everyone sees ────────────────────────────────────────────────
    def phase_status(self):
        """Return (names asked to act, names who have) for the scoreboard's ? and check marks."""
        if self.phase != "guess":
            return set(), set()
        active = self._active()
        return {self.seats[key].name for key in active}, {self.seats[key].name for key in self.picks if key in active}

    def turn_record(self):
        """The round for the session log, once it's been scored."""
        if not self.scored:
            return None
        name = {key: seat.name for key, seat in self.seats.items()}

        def anime(card_id):
            card = self.cards[card_id]
            return {"title": card.title, "value": value_of(card, self.measure)}

        return {
            "turn": self.rounds,
            "measure": self.measure,
            # Nested on purpose: a top-level "filename" would count the round as a played theme.
            "questions": [{"against": anime(anchor), "anime": anime(challenger), "answer": answer,
                           "difficulty": difficulty,
                           "right": [name[key] for key, choice in picks.items() if choice == answer and key in name]}
                          for anchor, challenger, answer, picks, difficulty in self.asked],
            "correct": {name[key]: count for key, count in self.correct.items() if key in name},
            "points": {name[key]: points for key, points in self.results.items()},
        }

    def card_view(self, card_id, shown=True):
        card = self.cards[card_id]
        view = {"id": card.id, "title": card.title, "cover": card.cover}
        if shown:
            number = value_of(card, self.measure)
            view.update(value=number, text=value_text(self.measure, number))
        return view

    def view(self, now, key=None):
        active = self._active()
        name = {player: seat.name for player, seat in self.seats.items()}
        phase = self.phase
        playing = phase in ("guess", "reveal")
        revealed = phase == "reveal"
        players = [{"name": name[player], "picked": player in self.picks,
                    "right": self.picks.get(player) == self.answer if revealed and player in self.picks else None,
                    "correct": self.correct[player]}
                   for player in self.rotation if player in active or player in self.picks]
        return {
            **self._base_view(now, key),
            "measure": self.measure if playing else None, "measures": self._measures(),
            "question": self.question, "group": self.settings.group,
            "anchor": self.card_view(self.anchor) if playing and self.anchor else None,
            "challenger": self.card_view(self.challenger, shown=revealed) if playing and self.challenger else None,
            "previous": self.card_view(self.previous) if phase == "guess" and self.previous else None,
            "answer": self.answer if revealed else None,
            "picks": [{"name": name[player], "choice": choice} for player, choice in self.picks.items()]
            if revealed else [],
            "players": players if playing else [],
            "own_pick": self.picks.get(key),
            "own_correct": self.correct[key] if key else 0,
            "can_pick": key in active and phase == "guess",
            "picked": sum(player in self.picks for player in active), "deciding": len(active),
            "scoring": {"first": self.settings.first, "second": self.settings.second,
                        "third": self.settings.third, "group": self.settings.group},
            # The one on screen plays and shows its info while everyone decides; at the reveal, the new one does.
            "playing": (self.challenger if revealed else self.anchor) if playing else
            (self.challenger if phase == "recap" else None),
            "last_turn": phase == "recap" and self._limits_reached(),
            "rules_samples": self.rules_samples() if key is None and phase == "lobby" else None,
            "seats": [{"name": self.seats[player].name} for player in self.rotation
                      if player in active and phase == "lobby"],
            "standings": self._standings_view(key, Counter(self.results) if phase == "recap" else None),
        }
