"""Rules for Ranking: everyone privately ranks the same anime for a prompt ("Best to fall asleep to"), then the room
predicts the combined ranking, one place or one anime at a time.

Each round deals a board of the playlist's anime (5 well known, 2 middling, 1 obscure by default, one per franchise,
the freshest on the playlist) and a prompt (ranking_prompts). Everyone ranks their top few at once (6 of 8 by
default); a ranking can change until time's up, and the clock cuts short once everyone has submitted. A complete
ranking still in progress when time's up counts; an unfinished one doesn't. A round needs two rankings.

Rankings are scored like a Borda count (with 6 ranked, first gets 6, sixth 1, the rest 0) and summed. Those totals
never show: players only ever see one anime in each place. Equal totals form a tied group over a run of places, and
the game settles it secretly when a question touches it: the tied anime (or place) most players picked takes it, a
coin flip if that's level too. Only the settled answer scores, so nobody learns of a tie from a point for its other
side.

Questions alternate "Which anime came Nth?" and "Where did X place?", drawing from all unfilled places and hidden anime.
First place can come up at any point. A set number of questions means none is asked once its answer is nearly
forced (at least five anime are still hidden for the last one). Each right answer scores; answers can
change until time's up. Then the rest of the ranking fills in from the bottom up, and the whole ranking holds.

Anyone playing can rank while rankings are open and answer any question, so players can join at any time.
"""

from collections import Counter
from dataclasses import dataclass, field
import random

from _app_scripts.queue_round import party_history
from _app_scripts.queue_round.party_game import ALL_IN_SECONDS, RECAP_SECONDS, PartyGame


TITLE = "Ranking"
SAMPLE_BOARD = 4        # the lobby's anime
MIN_PLAYERS = 2
MIN_BALLOTS = 2         # a combined ranking needs at least two
MIX = (5, 2, 1)         # well known : middling : obscure on a board, scaled to its size
HARD_POOL = 8           # an obscure anime is the best known of this many of the freshest obscure ones
LEFT_AT_LAST = 5        # anime still hidden when the last question is asked, at least
LOCKED_SECONDS = 3.0    # "the rankings are in", before the first question
FILL_LEAD = 1.0         # the final ranking: a beat after the last question...
FILL_STEP = 0.9         # ...then the rest go in from the bottom up, one after another...
FILL_FLY = 0.6
FIRST_GROW, FIRST_HOLD, FIRST_FLY = 0.55, 0.75, 0.8
FIRST_LAND = FIRST_GROW + FIRST_HOLD + FIRST_FLY
SUBMIT, DRAFT = "submit", "draft"
WHICH, WHERE, FIRST = "which", "where", "first"


@dataclass(frozen=True)
class Settings:
    rank: int = 90          # seconds to rank (cut short once everyone has submitted)
    question: int = 20      # seconds for each question (cut short once everyone has answered)
    reveal: int = 5         # seconds on each answer, with its theme
    board: int = 8          # seconds the completed ranking holds, once it has filled in
    offered: int = 8        # anime on each board
    ranked: int = 6         # anime each player ranks
    questions: int = 4      # questions a round, alternating between the two forms
    rounds: int = 0         # the game ends after this many rounds (one ranking each); 0 for no limit
    target: int = 0         # ...or once someone reaches this score; 0 for none
    tiebreak: bool = False  # a tie for the lead at the end plays on, a round at a time, until someone's ahead
    right: int = 1          # points for each right answer


@dataclass(frozen=True)
class Card:
    id: str                 # "mal:<id>": the playlist history's key for it too
    title: str
    cover: str
    franchises: frozenset = frozenset()     # its series, so one franchise is dealt once a game
    tracks: tuple = ()
    metadata_entry: str | None = None
    tier: int = 0           # popularity group: 0 well known, 1 middling, 2 obscure
    rank: int = 10**9       # popularity rank, to prefer a recognizable obscure anime


@dataclass
class Question:
    kind: str               # WHICH, WHERE or FIRST
    place: int | None = None    # the place asked about (WHICH, FIRST); the answer's place once settled (WHERE)
    anime: int | None = None    # the anime asked about (WHERE); the answer once settled (WHICH, FIRST)
    answers: dict = field(default_factory=dict)     # player -> board index (WHICH, FIRST) or place (WHERE)
    right: tuple = ()       # who got it, once revealed
    settled: bool = False


def ordinal(number):
    suffix = "th" if 10 <= number % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def board_mix(size):
    """How many anime of each popularity group a board of this size gets: MIX scaled, largest remainders first."""
    total = sum(MIX)
    shares = [size * weight / total for weight in MIX]
    counts = [int(share) for share in shares]
    for index in sorted(range(len(MIX)), key=lambda index: (counts[index] - shares[index], index))[:size - sum(counts)]:
        counts[index] += 1
    return counts


def borda(ballots, size):
    """Each anime's total from the rankings: first of k gets k, the last ranked 1, the rest 0."""
    totals = [0] * size
    for ballot in ballots:
        for position, anime in enumerate(ballot):
            totals[anime] += len(ballot) - position
    return totals


def tie_groups(totals):
    """[(members, first place, last place)] from the highest total down: equal totals share a run of places."""
    groups, place = [], 1
    for total in sorted(set(totals), reverse=True):
        members = frozenset(anime for anime, value in enumerate(totals) if value == total)
        groups.append((members, place, place + len(members) - 1))
        place += len(members)
    return groups


class Game(PartyGame):
    ACTION_PHASES = ("rank", "question")     # the host can add time to these
    DROP_IN_ACTION_PHASES = ("rank", "question")
    MIN_PLAYERS = MIN_PLAYERS
    ROUND_PHASES = ("waiting", "rank")       # the round counts once the rankings are in

    def __init__(self, cards, settings, *, prompts=None, rng=None, past=None):
        super().__init__(settings, rng=rng)
        past = past or {}
        self.cards = {card.id: card for card in cards}      # the playlist's anime, one per franchise
        deck = list(self.cards)
        self.rng.shuffle(deck)      # dealt from the end: what the last games on this playlist used goes first in line
        self.deck = party_history.freshest_last(deck, str, past)
        self.dealt = set()          # franchises dealt this game, so they aren't dealt again until most have been
        if prompts is None:
            from _app_scripts.queue_round.ranking_prompts import PROMPTS
            prompts = PROMPTS
        self.groups_of = {text: group for group, texts in prompts.items() for text in texts}
        pile = list(self.groups_of)
        self.rng.shuffle(pile)      # dealt from the end too, so prompts from the last games come round last
        self.pile = party_history.freshest_last(pile, self._prompt_key, past)
        self.prompt = None
        self.board = []             # card ids, in the order they're shown
        self.size = 0               # anime on this round's board
        self.k = 0                  # anime each player ranks this round
        self.samples = None         # the lobby's sample prompt and anime (see rules_samples)
        self._clear_round()

    @staticmethod
    def _prompt_key(text):
        return f"prompt:{text}"

    def _clear_round(self):
        self.ballots = {}           # player -> board indices, best first (a draft until submitted)
        self.submitted = set()
        self.counted = 0            # rankings that went into the combined one
        self.groups = []            # tie_groups of the combined ranking
        self.placed = {}            # place -> board index, as places are settled and shown
        self.plan = []              # the kinds of question still to come
        self.questions = []         # asked so far, the last the current one
        self.fill = []              # (place, board index) the final ranking fills in, in order
        self.results = Counter()    # player -> points this round

    def _round_limit(self):
        return self.settings.rounds

    # ── dealing ───────────────────────────────────────────────────────────
    def _next_prompt(self):
        """The freshest prompt not from the same group as the last one; it goes under the pile."""
        last = self.groups_of.get(self.prompt)
        index = next((index for index in range(len(self.pile) - 1, -1, -1)
                      if self.groups_of[self.pile[index]] != last), len(self.pile) - 1)
        prompt = self.pile.pop(index)
        self.pile.insert(0, prompt)
        self.used_keys.append(self._prompt_key(prompt))
        return prompt

    def _pick(self, tier, blocked):
        """The freshest card from the popularity group nearest tier, from none of the blocked franchises. An obscure
        one is the best known of the few freshest, so it's more likely someone has an opinion on it."""
        candidates = [card_id for card_id in reversed(self.deck) if not self.cards[card_id].franchises & blocked]
        if not candidates:
            return None
        nearest = min(abs(self.cards[card_id].tier - tier) for card_id in candidates)
        candidates = [card_id for card_id in candidates if abs(self.cards[card_id].tier - tier) == nearest]
        if tier == len(MIX) - 1:
            return min(candidates[:HARD_POOL], key=lambda card_id: self.cards[card_id].rank)
        return candidates[0]

    def _deal_board(self):
        """A board of distinct franchises in the MIX, shuffled. Dealt ones go under the deck."""
        chosen, taken = [], set()
        for tier, count in enumerate(board_mix(self.settings.offered)):
            for _ in range(count):
                card_id = self._pick(tier, self.dealt | taken)
                if card_id is None and self.dealt:
                    self.dealt = set()          # nearly every franchise dealt: all back in
                    card_id = self._pick(tier, taken)
                if card_id is None:
                    continue                    # a small playlist: a smaller board
                chosen.append(card_id)
                taken |= self.cards[card_id].franchises | {card_id}
        self.dealt |= taken
        self.deck = chosen + [card_id for card_id in self.deck if card_id not in chosen]
        self.used_keys.extend(chosen)
        self.rng.shuffle(chosen)
        return chosen

    # ── turns ─────────────────────────────────────────────────────────────
    def _start_turn(self, now):
        eligible = self._active()
        if len(eligible) < self.MIN_PLAYERS:
            return
        if self._limits_reached():
            self.finish(now)
            return
        self._clear_round()
        self.board = self._deal_board()
        self.size = len(self.board)
        self.k = max(1, min(self.settings.ranked, self.size))
        self.prompt = self._next_prompt()
        self.turn += 1
        self._mark_played(eligible)
        self._set_phase("rank", now, setting="rank")

    def _hurry(self, now):
        """Cut the clock short once everyone playing has submitted (or answered)."""
        if self.paused or self.phase not in ("rank", "question"):
            return
        playing = self._active()
        done = self.submitted if self.phase == "rank" else self.questions[-1].answers
        end = self._clock(now) + ALL_IN_SECONDS
        if playing and all(key in done for key in playing) and (self.deadline is None or self.deadline > end):
            self.deadline = end
            self._touch()

    # ── actions ───────────────────────────────────────────────────────────
    def submit(self, key, event, now):
        """A ranking (draft or submitted) while rankings are open; an answer while a question is."""
        # Pausing only stops the clock: players can still rank and answer.
        if (key not in self.seats or key not in self._active() or event.get("game") != self.id
                or event.get("turn") != self.turn or event.get("phase") != self.phase):
            return False
        if self.deadline is not None and self._clock(now) >= self.deadline:
            return False
        if self.phase == "rank":
            return self._rank(key, event, now)
        if self.phase == "question":
            return self._answer(key, event, now)
        return False

    def _rank(self, key, event, now):
        """A ranking as board indices, best first ("3,0,5"). Submitting needs all k; a draft can be shorter. A draft
        after submitting means it changed, so it's no longer submitted."""
        choice, text = event.get("choice"), event.get("clue")
        if choice not in (SUBMIT, DRAFT) or not isinstance(text, str):
            return False
        parts = [part for part in text.split(",") if part]
        if not all(part.isdigit() and len(part) <= 2 for part in parts):
            return False
        ballot = [int(part) for part in parts]
        if len(set(ballot)) != len(ballot) or any(anime >= self.size for anime in ballot) or len(ballot) > self.k:
            return False
        if choice == SUBMIT and len(ballot) != self.k:
            return False
        was = key in self.submitted
        self.ballots[key] = ballot
        if choice == SUBMIT:
            self.submitted.add(key)
        else:
            self.submitted.discard(key)
        self.seats[key].played = True
        if choice == SUBMIT or was:
            self._touch()       # the "submitted" count changed (a draft alone is only the player's own business)
        self._hurry(now)
        return True

    def _answer(self, key, event, now):
        """A board index (which anime) or a place (where an anime placed); it can change until time's up."""
        question = self.questions[-1]
        choice = event.get("choice")
        if event.get("question") != str(len(self.questions)) or not isinstance(choice, str) or not choice.isdigit():
            return False
        value = int(choice)
        if value not in self._options(question):
            return False
        question.answers[key] = value
        self.seats[key].played = True
        self._touch()
        self._hurry(now)
        return True

    def _options(self, question):
        """What a question can be answered with: the hidden anime, or any unfilled place."""
        if question.kind == WHERE:
            return [place for place in range(1, self.size + 1) if place not in self.placed]
        return self._hidden()

    def _hidden(self):
        shown = set(self.placed.values())
        return [anime for anime in range(self.size) if anime not in shown]

    # ── the clock ─────────────────────────────────────────────────────────
    def advance(self, now):
        if self.paused:
            self.pause(now)
        if self.phase == "lobby":
            if self._lobby_start(now):      # the host's start: a countdown, or at once if it's counting
                self._start_turn(now)
        elif self.phase == "waiting":
            self._start_turn(now)
        elif self.phase == "rank":
            self._lock(now)
        elif self.phase == "locked":
            self._ask(now)
        elif self.phase == "question":
            self._reveal(now)
        elif self.phase == "reveal":
            if self.plan:
                self._ask(now)
            else:
                self._final(now)
        elif self.phase == "final":
            self._set_phase("recap", now, RECAP_SECONDS)
        elif self.phase == "recap":
            if self._limits_reached():
                self.finish(now)
            else:
                self._next_turn(now)

    def _lock(self, now):
        """Time's up on the rankings: the complete ones make the combined ranking."""
        ballots = [ballot for ballot in self.ballots.values() if len(ballot) == self.k]
        if len(ballots) < MIN_BALLOTS:
            self._skip_turn(now, "Round skipped: fewer than two players finished a ranking.")
            return
        self.counted = len(ballots)
        self.groups = tie_groups(borda(ballots, self.size))
        count = max(1, min(self.settings.questions, self.size - LEFT_AT_LAST + 1))
        first = self.rng.choice((WHICH, WHERE))
        other = WHERE if first == WHICH else WHICH
        self.plan = [(first, other)[index % 2] for index in range(count)]
        self.rounds += 1
        self._set_phase("locked", now, LOCKED_SECONDS)

    def _group(self, place=None, anime=None):
        return next(group for group in self.groups
                    if (place is not None and group[1] <= place <= group[2]) or anime in group[0])

    def _free_places(self, group):
        return [place for place in range(group[1], group[2] + 1) if place not in self.placed]

    def _ask(self, now):
        kind = self.plan.pop(0)
        if kind == WHERE:
            question = Question(WHERE, anime=self.rng.choice(self._hidden()))
        else:
            places = [place for place in range(1, self.size + 1) if place not in self.placed]
            place = 1 if kind == FIRST and 1 in places else self.rng.choice(places)
            question = Question(FIRST if place == 1 else WHICH, place=place)
        self.questions.append(question)
        self._set_phase("question", now, setting="question")

    def _reveal(self, now):
        """Settle the question's answer (a tie goes the way most players picked) and score it."""
        question = self.questions[-1]
        picks = Counter(question.answers.values())
        if question.kind == WHERE:
            free = self._free_places(self._group(anime=question.anime))
            question.place = self._most_picked(free, picks)
            right = question.place
        else:
            group = self._group(place=question.place)
            shown = set(self.placed.values())
            question.anime = self._most_picked([anime for anime in sorted(group[0]) if anime not in shown], picks)
            right = question.anime
        self.placed[question.place] = question.anime
        question.settled = True
        question.right = tuple(key for key, value in question.answers.items() if value == right)
        for key in question.right:
            self.results[key] += self.settings.right
            if key in self.seats and self.settings.right:
                self._give(key, self.settings.right)
        self._set_phase("reveal", now, setting="reveal")

    def _most_picked(self, options, picks):
        best = max(picks[option] for option in options)
        return self.rng.choice([option for option in options if picks[option] == best])

    def _final(self, now):
        """Every place still empty fills in, from the bottom up; each tied group's order is a coin flip."""
        self.fill = []
        for place in range(self.size, 0, -1):
            if place in self.placed:
                continue
            group = self._group(place=place)
            shown = set(self.placed.values())
            anime = self.rng.choice([anime for anime in sorted(group[0]) if anime not in shown])
            self.placed[place] = anime
            self.fill.append((place, anime))
        extra = FIRST_LAND - FILL_FLY if any(place == 1 for place, _ in self.fill) else 0
        self._set_phase("final", now, FILL_LEAD + FILL_STEP * len(self.fill) + extra + self.settings.board)

    def finish(self, now):
        if self.phase == "finished":
            return
        self.paused = False
        self.pause_time = None
        self._set_phase("finished", now)

    # ── what everyone sees ────────────────────────────────────────────────
    def phase_status(self):
        """Return (names asked to act, names who have) for the scoreboard's ? and check marks."""
        if self.phase not in ("rank", "question"):
            return set(), set()
        asked = self._active()
        done = self.submitted if self.phase == "rank" else self.questions[-1].answers
        return {self.seats[key].name for key in asked}, {self.seats[key].name for key in asked if key in done}

    def question_text(self, question):
        if question.kind == WHERE:
            return f"Where did {self.cards[self.board[question.anime]].title} place?"
        if question.kind == FIRST:
            return "Which anime came first?"
        return f"Which anime came {ordinal(question.place)}?"

    def turn_record(self):
        """The round for the session log, once it's been revealed."""
        if not self.groups or self.phase not in ("recap", "finished") or len(self.placed) < self.size:
            return None
        name = {key: seat.name for key, seat in self.seats.items()}
        title = lambda anime: self.cards[self.board[anime]].title
        return {
            "turn": self.rounds,
            "prompt": self.prompt,
            "rankings": self.counted,
            # Nested on purpose: a top-level "filename" would count the round as a played theme.
            "ranking": [{"title": title(self.placed[place]), "entry": self.cards[self.board[self.placed[place]]].metadata_entry}
                        for place in range(1, self.size + 1)],
            "questions": [{"question": self.question_text(question),
                           "answer": ordinal(question.place) if question.kind == WHERE else title(question.anime),
                           "right": [name[key] for key in question.right if key in name]}
                          for question in self.questions if question.settled],
            "points": {name[key]: points for key, points in self.results.items() if key in name and points},
        }

    def card_view(self, card_id):
        card = self.cards[card_id]
        return {"id": card.id, "title": card.title, "cover": card.cover}

    def rules_samples(self):
        """For the lobby's pictures, picked once: a prompt and four well-known anime, the room's second place among
        them."""
        if self.samples is None:
            rng = random.Random()
            cards = list(self.cards.values())
            least = min((card.tier for card in cards), default=0)
            known = [card for card in cards if card.tier == least]
            known = known if len(known) >= SAMPLE_BOARD else cards
            self.samples = {}
            if len(known) >= SAMPLE_BOARD and self.groups_of:
                self.samples = {"prompt": rng.choice(sorted(self.groups_of)),
                                "board": [self.card_view(card.id) for card in rng.sample(known, SAMPLE_BOARD)],
                                "second": rng.randrange(SAMPLE_BOARD)}
        return self.samples

    def player_view(self, now, key, host=False):
        return self.view(now, key)

    def _playing(self, now):
        """The anime whose theme plays: the latest answer's, carrying on under the next question; the anime a "Where
        did it place?" question names; first place's under the whole final ranking and the round scores."""
        if self.phase in ("final", "recap") and self.placed.get(1) is not None:
            if self.phase == "final":
                first_fill = next((index for index, (place, _) in enumerate(self.fill) if place == 1), None)
                if first_fill is not None and self._clock(now) - self.clock_start < FILL_LEAD + FILL_STEP * first_fill + FIRST_GROW:
                    return self.board[self.questions[-1].anime] if self.questions else None
            return self.board[self.placed[1]]
        if self.phase in ("question", "reveal"):
            question = self.questions[-1]
            if question.kind == WHERE:
                return self.board[question.anime]
            if self.phase == "reveal":
                return self.board[question.anime]
            settled = [earlier for earlier in self.questions[:-1] if earlier.settled]
            return self.board[settled[-1].anime] if settled else None
        return None

    def _question_view(self, question, key):
        number = self.questions.index(question) + 1
        view = {"number": number, "of": number + len(self.plan), "kind": question.kind, "text": self.question_text(question),
                "place": question.place if question.kind != WHERE or question.settled else None,
                "anime": question.anime if question.kind == WHERE or question.settled else None,
                "answered": sum(player in question.answers for player in self._active()),
                "options": self._options(question) if not question.settled else []}
        if key is not None:
            view["yours"] = question.answers.get(key)
        if question.settled:
            name = {player: seat.name for player, seat in self.seats.items()}
            view["right"] = [name[player] for player in question.right if player in name]
            if key is not None:
                view["got_it"] = key in question.right
        return view

    def view(self, now, key=None):
        phase = self.phase
        active = self._active()
        name = {player: seat.name for player, seat in self.seats.items()}
        in_round = phase in ("rank", "locked", "question", "reveal", "final", "recap")
        board = [self.card_view(card_id) for card_id in self.board] if in_round else []
        question = self.questions[-1] if self.questions and phase in ("question", "reveal") else None
        if phase == "final" and key is None:
            placed = {place: anime for place, anime in self.placed.items() if (place, anime) not in self.fill}
        else:
            placed = dict(self.placed) if in_round else {}
        ballot = self.ballots.get(key, [])
        return {
            **self._base_view(now, key),
            "prompt": self.prompt if in_round else None,
            "board": board,
            "size": self.size if in_round else self.settings.offered,
            "k": self.k if in_round else min(self.settings.ranked, self.settings.offered),
            "ranking": [{"place": place, "anime": placed.get(place)} for place in range(1, self.size + 1)]
            if in_round and phase != "rank" else [],
            "fill": [list(step) for step in self.fill] if phase == "final" and key is None else [],
            "question": self._question_view(question, key) if question else None,
            "questions": len(self.questions) + len(self.plan) if phase in ("locked", "question", "reveal") else 0,
            "rankings": self.counted if phase not in ("rank", "lobby", "waiting", "finished") else 0,
            "submitted": len(self.submitted & active) if phase == "rank" else 0,
            "players": [{"name": name[player], "done": player in (self.submitted if phase == "rank" else question.answers)}
                        for player in self.rotation if player in active]
            if phase == "rank" or (phase == "question" and question) else [],
            "own_ballot": list(ballot) if in_round else [],
            "own_submitted": key in self.submitted,
            "own_counted": len(ballot) == self.k and phase != "rank" and bool(self.groups),
            "own_results": [{"text": self.question_text(asked), "got_it": key in asked.right}
                            for asked in self.questions if asked.settled] if key is not None and in_round else [],
            "can_rank": phase == "rank" and key in active,
            "can_answer": phase == "question" and key in active,
            "scoring": {"right": self.settings.right},
            "playing": self._playing(now),
            "last_turn": phase == "recap" and self._limits_reached(),
            "rules_samples": self.rules_samples() if key is None and phase == "lobby" else None,
            "seats": [{"name": name[player]} for player in self.rotation if player in active and phase == "lobby"],
            "standings": self._standings_view(key, self.results if phase in ("reveal", "final", "recap") else None),
        }

