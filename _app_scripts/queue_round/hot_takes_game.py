"""Rules for Hot Takes: everyone answers a prompt about anime on their phone ("Write a review of Bleach", "A
rejected title for Frieren"), then the answers go head to head, a prompt at a time and without names, and everyone
who didn't write them votes for the one they like best. A review comes with the star rating its writer gives it.

Each round the players are shuffled, and each prompt goes to two of them. By default everyone writes one answer, in
pairs; with an odd number, the player left over (in turn) gets a prompt of their own, and anyone who's done can take
it on as a bonus prompt, first come first served, for a matchup more. If nobody does, their answer wins by default.
Set to two prompts each, the players sit in a ring and each prompt goes to two neighbours: everyone writes two answers
and every prompt gets two, whatever the number of players. Each player gets the prompt types they've had least this
game, and not last round's, as far as the round allows: variety, rather than reviews round after round.
Writing has no clock until enough writers are done (or it's gone on a while); then the rest get a countdown. Matchups
are ordered to avoid consecutive appearances where possible. A matchup's winner scores,
more for a clean sweep (every vote), and the loser scores a little if anyone voted for them; a tie scores both, less if
nobody voted; an answer left blank loses without a vote. After the last matchup, the round scores.

Players who join mid-round can vote immediately, and can claim an unpaired prompt while writing is open. A round nobody writes an
answer in is skipped, uncounted.
"""

from collections import Counter
from dataclasses import dataclass
import math
import random

from _app_scripts.queue_round import party_history
from _app_scripts.queue_round.party_game import ALL_IN_SECONDS, DROP_IN_SECONDS, RECAP_SECONDS, PartyGame


TITLE = "Hot Takes"
MIN_PLAYERS = 3         # two writers and at least one voter
DECK_MINIMUM = 8        # anime a playlist needs
ANSWER_LENGTH = 100     # characters in an answer
STARS = 5               # the most stars a review can give
VOTE_GRACE = 1.5        # seconds once everyone has voted
FORFEIT_SECONDS = 3     # a matchup with only one answer: shown this long, without a vote
LETTERS = "AB"
TAKE, GIVE_BACK = "take", "give_back"   # a writer who's done taking on the bonus prompt, or giving it back
# Choosing the prompt types: what each thing costs (the round's types are the ones that cost least in all).
STALE = 3               # a writer: each time they've had a type more than the one they've had least this game
RECENT = 4              # ...and having had it last round
TWICE = 20              # ...and having it twice in a round
CROWDED = 5             # a type used more times in a round than an even share
UNEVEN = 1              # each time a type's been used this game more than the one used least
OPENING_QUOTES = "\"“‘'「『«"
CLOSING_QUOTES = "\"”’'」』»"


@dataclass(frozen=True)
class PromptType:
    key: str            # its setting
    label: str
    wording: str        # "{anime}" is the anime's title
    well_known: bool    # needs an anime the room knows
    style: str          # how its answers show: "plain", "title" or "quote"
    rated: bool = False     # its answers come with a star rating (1 to STARS)


PROMPTS = (
    PromptType("review", "Review", "Write a review of {anime}", True, "plain", rated=True),
    PromptType("rejected_title", "Rejected Title", "A rejected title for {anime}", False, "title"),
    PromptType("filler_arc", "Filler Arc", "Pitch a filler arc for {anime}", True, "plain"),
    PromptType("bad_description", "Bad Description", "Describe {anime} badly", True, "plain"),
    PromptType("never_said", "Never Said", "A line you'll never hear in {anime}", True, "quote"),
)
PROMPT_TYPES = {prompt.key: prompt for prompt in PROMPTS}
SAMPLE_TITLE = 24       # the longest title the lobby's sample prompt uses, if it can
SAMPLE_ANSWERS = {      # the lobby's two answers for each prompt type, made to suit any anime (stars for a review)
    "review": (("I said one episode. It's 4 a.m. and I have work.", 5),
               ("Too many feelings. I wanted a nap, not a crisis.", 2)),
    "rejected_title": (("Everyone Yells: The Anime", None), ("Episode One of Nine Hundred", None)),
    "filler_arc": (("The whole cast opens a café. Nobody can cook.", None),
                   ("A beach episode, but it rains the entire time.", None)),
    "bad_description": (("Some people have a very long week.", None), ("Hair, mostly. Also feelings.", None)),
    "never_said": (("Let's talk this out calmly over tea.", None), ("No need for a flashback, I'll just tell you.", None)),
}


@dataclass(frozen=True)
class Settings:
    prompts: int = 1        # each player's prompts a round: 1, in pairs (with an odd number, one prompt has a single
                            # writer, and anyone who's done can take it on), or 2, round a ring (every prompt gets two
                            # answers, whatever the number)
    countdown: int = 30     # seconds the last writers get, once enough are done...
    done_share: int = 50    # ...that is, this share of the writers (percent)...
    write_most: int = 120   # ...or once writing has gone on this long, however many are done...
    write_least: int = 60   # ...but everyone gets at least this long a prompt, however quick the others are
    vote: int = 25          # seconds to vote on a matchup (it ends early once everyone has)
    result: int = 3         # seconds on a matchup's result
    rounds: int = 0         # the game ends after this many rounds; 0 for no limit
    target: int = 0         # ...or once someone reaches this score; 0 for none
    tiebreak: bool = False  # a tie for the lead at the end plays on, a round at a time, until someone's ahead
    win: int = 3            # winning a matchup
    sweep: int = 4          # ...with every vote (at least two of them): a clean sweep, in place of win
    loser: int = 1          # losing a matchup, but with at least one vote
    tie: int = 2            # each writer in a tied matchup (half that, rounded down, when nobody voted)
    review: bool = True     # the prompt types (PROMPTS) in play; with none on, all of them are
    rejected_title: bool = True
    filler_arc: bool = True
    bad_description: bool = True
    never_said: bool = True


@dataclass(frozen=True)
class Card:
    id: str                 # "mal:<id>"
    title: str
    cover: str
    tracks: tuple = ()
    metadata_entry: str | None = None
    tier: int = 0           # popularity group: 0 well known, 1 middling, 2 obscure


def clean_answer(text):
    """An answer tidied up (spaces collapsed), or None if it's empty or too long."""
    if not isinstance(text, str):
        return None
    text = " ".join(text.split())
    return text if 0 < len(text) <= ANSWER_LENGTH else None


def quoted(text):
    """A line in quotes: as written if it's quoted already ("...", “...”, 「...」 and the like)."""
    if len(text) >= 2 and text[0] in OPENING_QUOTES and text[-1] in CLOSING_QUOTES:
        return text
    return f"“{text}”"


def shown_answer(text, style):
    return quoted(text) if style == "quote" else text


def matchup_order(count):
    """Two prompts each: the prompts round the ring every other one, so the writers of one matchup aren't in the
    next (prompt i is written by the players at i and i + 1)."""
    return list(range(0, count, 2)) + list(range(1, count, 2))


class Game(PartyGame):
    DROP_IN_ACTION_PHASES = ("vote",)
    ACTION_PHASES = ("write", "vote")     # the host can add time to these
    MIN_PLAYERS = MIN_PLAYERS
    ROUND_PHASES = ("waiting", "write", "vote", "result")
    OPENING_PHASES = ("write",)

    def __init__(self, cards, settings, *, rng=None, past=None):
        super().__init__(settings, rng=rng)
        self.cards = {card.id: card for card in cards}
        deck = list(self.cards)
        self.rng.shuffle(deck)      # dealt from the end: what the last games on this playlist used goes first in line
        self.past = past or {}      # {anime: age} used lately on the playlist
        self.deck = party_history.freshest_last(deck, str, self.past)
        self.dealt = set()          # anime used this game
        self.type_counts = Counter()    # prompt types used this game, to keep them even
        self.type_log = {}          # player -> [(turn, type)]: the prompt types they've written this game, for variety
        self.left_over = Counter()  # times each player has been left over this game (one prompt each, an odd number)
        self.ring = []              # this round's writers, shuffled
        # [{"type", "card", "writers": [a, b], "open": dealt to one writer, "bonus": whoever took it on}]
        self.prompts = []
        self.assigned = {}          # player -> their prompts this round, in the order their phone shows them
        self.answers = {}           # (prompt, player) -> their answer
        self.ratings = {}           # (prompt, player) -> the stars they gave, for a review
        self.order = []             # the prompts in the order their matchups show
        self.current = None         # the place in order of the matchup on screen
        self.sides = []             # its writers, in the order their answers show (A, then B)
        self.votes = {}             # player -> "A" or "B", for the matchup on screen
        self.outcome = None         # its result, once it's in: {"points", "tally", "winner", "sweep", "forfeit"}
        self.countdown_on = False   # writing: the clock has started
        self.write_cap = None       # ...and when it starts anyway
        self.results = Counter()    # this round's points, for the round scores
        self.history = []           # this round's matchups, for the session log
        self.samples = None         # the lobby's sample anime and prompt types (see rules_samples)

    def _round_limit(self):
        return self.settings.rounds

    def rules_samples(self):
        """For the lobby's pictures: a well-known anime, picked once, with a prompt of a type in play about it and two
        made-up answers."""
        if self.samples is None:
            rng = random.Random()
            cards = list(self.cards.values())
            least = min((card.tier for card in cards), default=0)
            known = [card for card in cards if card.tier == least]
            known = [card for card in known if len(card.title) <= SAMPLE_TITLE] or known     # the prompt fits whole
            types = [prompt.key for prompt in PROMPTS]
            rng.shuffle(types)
            self.samples = {"card": rng.choice(known), "types": types} if known else {}
        if not self.samples:
            return {}
        card, in_play = self.samples["card"], self.prompt_types()
        kind = PROMPT_TYPES[next(key for key in self.samples["types"] if key in in_play)]
        answers = [{"id": letter, "text": shown_answer(text, kind.style), "stars": stars if kind.rated else None}
                   for letter, (text, stars) in zip(LETTERS, SAMPLE_ANSWERS[kind.key])]
        return {"type": kind.key, "label": kind.label, "text": kind.wording.replace("{anime}", card.title),
                "anime": card.title, "cover": card.cover, "style": kind.style, "rated": kind.rated, "answers": answers}

    # ── dealing ───────────────────────────────────────────────────────────
    def prompt_types(self):
        """The prompt types in play: the ones turned on, or all of them if none are."""
        chosen = [prompt.key for prompt in PROMPTS if getattr(self.settings, prompt.key)]
        return chosen or [prompt.key for prompt in PROMPTS]

    def _pick_types(self, groups):
        """A type for each prompt (groups: each one's writers): the types shared out as evenly as the round allows
        (any left over go to the ones used least this game), never the same type for neighbours round the list (one
        player's two prompts, round the ring) unless it can't be helped; then changed or swapped round while that
        gives the writers more variety (_types_cost)."""
        count = len(groups)
        types = self.prompt_types()
        self.rng.shuffle(types)
        types.sort(key=lambda kind: self.type_counts[kind])
        share, extra = divmod(count, len(types))
        pool = [kind for index, kind in enumerate(types) for _ in range(share + (index < extra))]
        # The pool runs type by type, the bigger shares first: laid on every other place round the ring, then on
        # the places between, no type meets itself.
        chosen = [None] * count
        for place, kind in zip([*range(0, count, 2), *range(1, count, 2)], pool):
            chosen[place] = kind
        turn = self.rng.randrange(count)
        chosen = self._vary(chosen[turn:] + chosen[:turn], groups, types)
        self.type_counts.update(chosen)
        return chosen

    def _staleness(self, key, types):
        """How tired a writer is of each type: more the more often they've had it this game (against the type
        they've had least), and more again if they had it last round they wrote."""
        log = self.type_log.get(key, [])
        counts = Counter(kind for _turn, kind in log)
        least = min(counts[kind] for kind in types)
        last = max((turn for turn, _kind in log), default=None)
        recent = {kind for turn, kind in log if turn == last}
        return {kind: STALE * (counts[kind] - least) + RECENT * (kind in recent) for kind in types}

    def _types_cost(self, kinds, groups, stale, types):
        """What a choice of types costs: how tired its writers are of theirs (and anyone with one twice), the
        round crowding onto a type, and the game's types drifting apart."""
        least = min(self.type_counts[kind] for kind in types)
        share = math.ceil(len(kinds) / len(types))
        cost = UNEVEN * sum(self.type_counts[kind] - least for kind in kinds)
        cost += CROWDED * sum(max(0, used - share) for used in Counter(kinds).values())
        seen = set()
        for writers, kind in zip(groups, kinds):
            for key in writers:
                cost += stale[key][kind] + TWICE * ((key, kind) in seen)
                seen.add((key, kind))
        return cost

    def _vary(self, chosen, groups, types):
        """The types changed one at a time, or two swapped, while that costs less (_types_cost)."""
        stale = {key: self._staleness(key, types) for writers in groups for key in writers}
        best = self._types_cost(chosen, groups, stale, types)
        moves = ([(place, kind) for place in range(len(chosen)) for kind in types]
                 + [(first, second) for first in range(len(chosen)) for second in range(first + 1, len(chosen))])
        while best > 0:
            self.rng.shuffle(moves)
            for first, second in moves:
                trial = list(chosen)
                if isinstance(second, str):
                    trial[first] = second
                else:
                    trial[first], trial[second] = trial[second], trial[first]
                cost = self._types_cost(trial, groups, stale, types)
                if cost < best:
                    chosen, best = trial, cost
                    break
            else:
                break       # nothing helps
        return chosen

    def _draw(self, well_known, taken):
        """An anime for a prompt, not used yet this round if there's one, then not this game, then not lately on
        the playlist; of those, the freshest on the pile. A prompt that needs a well-known one takes a middling one
        when that's fresher (and over an obscure one, always). It goes to the bottom of the pile."""
        best = None
        for place, card_id in enumerate(reversed(self.deck)):
            tier = min(self.cards[card_id].tier, 2) if well_known else 0
            key = (card_id in taken, tier == 2, card_id in self.dealt, card_id in self.past, tier, place)
            if best is None or key < best[0]:
                best = (key, card_id)
        card_id = best[1]
        self.deck.remove(card_id)
        self.deck.insert(0, card_id)
        self.dealt.add(card_id)
        self.used_keys.append(card_id)
        return card_id

    def _pairs(self):
        """One prompt each: each prompt's writers, in pairs from the shuffled ring. With an odd number, the player
        left over (whoever has been least this game, ties at random) gets a prompt of their own, last: open to
        anyone who's done to take on."""
        ring = list(self.ring)
        alone = []
        if len(ring) % 2:
            left = min(ring, key=lambda key: self.left_over[key])      # the ring is shuffled: ties go at random
            self.left_over[left] += 1
            ring.remove(left)
            alone = [(left,)]
        return [(ring[i], ring[i + 1]) for i in range(0, len(ring), 2)] + alone

    def _ring(self):
        """Two prompts each: prompt i for the players at i and i + 1 round the ring."""
        ring = self.ring
        return [(ring[i], ring[(i + 1) % len(ring)]) for i in range(len(ring))]

    def _deal_prompts(self):
        """Who writes each prompt, then a type and an anime for each, and the order their matchups show in (for one
        each, set again once the writing's done, when it's known who took on the bonus prompt)."""
        if self.settings.prompts == 1:
            groups = self._pairs()
            self.order = list(range(len(groups)))
        else:
            groups = self._ring()
            self.order = matchup_order(len(groups))
        kinds = self._pick_types(groups)
        taken = set()
        self.prompts, self.assigned = [], {}
        for index, (kind, writers) in enumerate(zip(kinds, groups)):
            card = self._draw(PROMPT_TYPES[kind].well_known, taken)
            taken.add(card)
            self.prompts.append({"type": kind, "card": card, "writers": list(writers), "open": len(writers) == 1,
                                 "bonus": None})
            for writer in writers:
                self.assigned.setdefault(writer, []).append(index)
                self.type_log.setdefault(writer, []).append((self.turn, kind))

    def _order_matchups(self):
        """One prompt each, once the writing's done: with an odd number, the matchups in a random order (the open
        prompt, dealt last, can come anywhere), with whoever took it on never in two back to back. (The pairs come
        from the shuffled ring, so their order is random already.)"""
        order = list(range(len(self.prompts)))
        if not any(prompt["open"] for prompt in self.prompts):
            self.order = order
            return
        self.rng.shuffle(order)
        bonus = next((index for index, prompt in enumerate(self.prompts) if prompt["bonus"]), None)
        if bonus is not None and len(order) > 2:
            own = next((index for index in self.prompts_of(self.prompts[bonus]["bonus"]) if index != bonus), None)
        else:
            own = None
        if own is not None:
            rest = iter([index for index in order if index not in (own, bonus)])
            first, second = self.rng.choice([(a, b) for a in range(len(order)) for b in range(len(order))
                                             if abs(a - b) > 1])
            order = [own if place == first else bonus if place == second else next(rest)
                     for place in range(len(order))]
        self.order = order

    def _open_prompt(self):
        """The prompt dealt to one writer (one each, an odd number), while nobody's taken it on; or None."""
        return next((index for index, prompt in enumerate(self.prompts) if prompt["open"] and not prompt["bonus"]),
                    None)

    def can_take(self, key):
        """A writer can take on the open prompt once their own answers are in (but not their own prompt)."""
        index = self._open_prompt()
        return (index is not None and self.phase == "write" and key in self._active()
                and key not in self.prompts[index]["writers"] and self._done(key))

    def _take(self, key, now):
        """A finished writer or newcomer takes on the open prompt as its second writer."""
        if not self.can_take(key):
            return False
        index = self._open_prompt()
        prompt = self.prompts[index]
        prompt["bonus"] = key
        prompt["writers"].append(key)
        self.assigned.setdefault(key, []).append(index)
        self.type_log.setdefault(key, []).append((self.turn, prompt["type"]))
        if key not in self.ring:
            self._restore_drop_in_time(now)
            if (not self.drop_in_grace_used and self.deadline is not None
                    and self.clock_setting is None and self.timer_duration <= ALL_IN_SECONDS):
                self.deadline = self.clock_end = self._clock(now) + DROP_IN_SECONDS
                self.timer_duration = self.clock_end - self.clock_start
                self.drop_in_grace_used = True
        self._touch()
        return True

    def _give_back(self, key, now):
        """...and can give it back while they haven't answered it, for someone else to take."""
        index = next((index for index, prompt in enumerate(self.prompts) if prompt["bonus"] == key), None)
        if index is None or (index, key) in self.answers:
            return False
        prompt = self.prompts[index]
        prompt["bonus"] = None
        prompt["writers"].remove(key)
        self.assigned[key].remove(index)
        self.type_log[key].remove((self.turn, prompt["type"]))
        self._hurry(now)
        self._touch()
        return True

    def _bonus_pending(self):
        """Someone still playing has taken on the bonus prompt, but not answered it yet."""
        active = self._active()
        return any(prompt["bonus"] in active and (index, prompt["bonus"]) not in self.answers
                   for index, prompt in enumerate(self.prompts))

    def prompts_of(self, key):
        """A writer's prompts this round (one or two), in the order their phone shows them."""
        return list(self.assigned.get(key, ()))

    # ── turns ─────────────────────────────────────────────────────────────
    def _start_turn(self, now):
        eligible = self._active()
        if len(eligible) < self.MIN_PLAYERS:
            return
        if self._limits_reached():
            self.finish(now)
            return
        ring = [key for key in self.rotation if key in eligible]
        self.rng.shuffle(ring)      # new neighbours, so new opponents, every round
        self.ring = ring
        self.turn += 1
        self._deal_prompts()
        self.answers, self.ratings, self.votes, self.results, self.history = {}, {}, {}, Counter(), []
        self.current, self.sides, self.outcome = None, [], None
        self.status = ""
        self._mark_played(eligible)
        self.countdown_on = False
        self.write_cap = now + self.settings.write_most
        self._set_phase("write", now)       # no clock until enough writers are done
        most = max((len(self.prompts_of(key)) for key in self.ring), default=1)     # (a bonus prompt is a choice)
        self._set_floor(now, self.settings.write_least * most)

    def writers(self):
        """This round's writers who are still playing."""
        active = self._active()
        return [key for key in self.ring if key in active]

    def _done(self, key):
        """A writer's own answers are in (a bonus prompt they took on doesn't count, so their token on the board
        never gives away who took it)."""
        return all((index, key) in self.answers for index in self.prompts_of(key) if self.prompts[index]["bonus"] != key)

    def _needed(self, count):
        """How many writers must be done before the countdown starts."""
        return max(1, math.ceil(count * self.settings.done_share / 100))

    def voters(self):
        """Everyone playing but the writers of the matchup on screen (players who joined mid-round too)."""
        writers = set(self.sides) if self.current is not None else set()
        active = self._active()
        return [key for key in self.rotation if key in active and key not in writers]

    def _start_countdown(self, now):
        self.countdown_on = True
        self._start_clock(now, setting="countdown")
        self._touch()

    def _end_soon(self, now, seconds):
        """Bring the clock in to this many seconds from now (start it, if it hasn't)."""
        end = now + seconds
        if self.deadline is None:
            self._set_timer(now, seconds)
        elif self.deadline > end:
            self.deadline = end
        else:
            return
        self.countdown_on = True
        self._touch()

    def _hurry(self, now):
        """Writing: start the countdown once enough writers are done, and cut it short once they all are (and the
        bonus prompt too, if someone's taken it on). Voting: cut it short once everyone has voted (at once if
        nobody can)."""
        if self.paused:
            return
        if self.phase == "write":
            writers = self.writers()
            done = sum(self._done(key) for key in writers)
            if writers and done == len(writers) and not self._bonus_pending():
                self._end_soon(now, ALL_IN_SECONDS)
            elif writers and not self.countdown_on and done >= self._needed(len(writers)):
                self._start_countdown(now)
        elif self.phase == "vote":
            voters = self.voters()
            if all(key in self.votes for key in voters):
                self._end_soon(now, VOTE_GRACE if voters else 0)

    def tick(self, now):
        if (not self.paused and self.phase == "write" and not self.countdown_on and self.write_cap is not None
                and now >= self.write_cap):
            self._start_countdown(now)      # writing has gone on long enough: the clock starts for everyone left
        super().tick(now)

    def pause(self, now):
        if self.paused and self.write_cap is not None and self.phase != "finished":
            self.write_cap += now - self.pause_time
        super().pause(now)

    def submit(self, key, event, now):
        # Pausing only stops the clock: everyone can still write and vote.
        if event.get("game") != self.id or event.get("turn") != self.turn or event.get("phase") != self.phase:
            return False
        if self.deadline is not None and self._clock(now) >= self.deadline:
            return False
        if self.phase == "write":
            prompts = self.prompts_of(key)
            choice = event.get("choice")
            if choice == TAKE:
                return self._take(key, now)
            if choice == GIVE_BACK:
                return self._give_back(key, now)
            text = clean_answer(event.get("clue"))
            if key not in self._active() or choice not in [str(index) for index in range(len(prompts))] or not text:
                return False
            index = prompts[int(choice)]
            stars = event.get("stars")
            rated = PROMPT_TYPES[self.prompts[index]["type"]].rated
            if rated and not (type(stars) is int and 1 <= stars <= STARS):
                return False
            self.answers[(index, key)] = text       # sent again, it replaces the one they had
            if rated:
                self.ratings[(index, key)] = stars
            self.seats[key].played = True
            self._hurry(now)
            self._touch()
            return True
        if self.phase == "vote":
            choice = event.get("choice")
            if event.get("card") != str(self.current) or choice not in LETTERS or key not in self.voters():
                return False
            self.votes[key] = choice
            self.seats[key].played = True
            self._hurry(now)
            self._touch()
            return True
        return False

    def advance(self, now):
        if self.paused:
            self.pause(now)
        if self.phase == "lobby":
            if self._lobby_start(now):      # the host's start: a countdown, or at once if it's counting
                self._start_turn(now)
        elif self.phase == "waiting":
            self._start_turn(now)
        elif self.phase in ("write", "result"):
            self._next_matchup(now)
        elif self.phase == "vote":
            self._score()
            self._set_phase("result", now, setting="result")
        elif self.phase == "recap":
            if self._limits_reached():
                self.finish(now)
            else:
                self._next_turn(now)

    def _next_matchup(self, now):
        """The next matchup with an answer in it: to the vote with two, decided at once with one (the blank side
        loses, as does the empty one of a bonus prompt nobody took on), skipped with none. After the last, the round
        scores."""
        if self.phase == "write" and not self.answers:
            self._skip_turn(now, "Round skipped: nobody wrote an answer.")
            return
        if self.phase == "write" and self.settings.prompts == 1:
            self._order_matchups()
        start = -1 if self.current is None else self.current
        for place in range(start + 1, len(self.order)):
            index = self.order[place]
            writers = list(self.prompts[index]["writers"])
            written = [key for key in writers if (index, key) in self.answers]
            if not written:
                continue
            writers += [None] * (len(LETTERS) - len(writers))      # nobody took it on
            self.rng.shuffle(writers)       # which answer is A says nothing about who wrote it
            self.current, self.sides, self.votes, self.outcome = place, writers, {}, None
            if len(written) == 1:
                self._score()
                self._set_phase("result", now, FORFEIT_SECONDS)
            else:
                self._set_phase("vote", now, setting="vote")
                self._hurry(now)
            return
        # Keep the last matchup's index so its theme carries through the round scores.
        self.sides, self.votes, self.outcome = [], {}, None
        self.rounds += 1
        self._set_phase("recap", now, RECAP_SECONDS)

    def _score(self):
        """The matchup on screen: the winner (more votes) scores, more for a clean sweep, and the loser scores
        a little if anyone voted for them. A tie scores both, less if nobody voted. A blank side loses."""
        if self.outcome is not None or self.current is None:
            return
        index = self.order[self.current]
        counts = Counter(self.votes.values())
        tally = {key: counts[letter] for letter, key in zip(LETTERS, self.sides) if key}
        written = [key for key in self.sides if key and (index, key) in self.answers]
        forfeit = len(written) == 1
        if forfeit:
            winner = written[0]
        else:
            ranked = sorted(self.sides, key=lambda key: -tally[key])
            winner = ranked[0] if tally[ranked[0]] > tally[ranked[1]] else None
        sweep = bool(winner and not forfeit and len(self.votes) >= 2 and tally[winner] == len(self.votes))
        if winner:
            points = {winner: self.settings.sweep if sweep else self.settings.win}
            loser = next(key for key in self.sides if key != winner)
            if not forfeit and tally[loser]:
                points[loser] = self.settings.loser
        else:
            each = self.settings.tie if self.votes else self.settings.tie // 2
            points = {key: each for key in self.sides}
        points = {key: value for key, value in points.items() if value}
        for key, value in points.items():
            self._give(key, value)
            self.results[key] += value
        self.outcome = {"points": points, "tally": tally, "winner": winner, "sweep": sweep, "forfeit": forfeit}
        prompt = self.prompts[index]
        name = {key: self.seats[key].name for key in self.sides if key}
        record = {
            "type": PROMPT_TYPES[prompt["type"]].label,
            # Nested on purpose: a top-level "filename" would count the round as a played theme.
            "anime": {"title": self.cards[prompt["card"]].title, "entry": self.cards[prompt["card"]].metadata_entry},
            "answers": {name[key]: self.answers.get((index, key)) for key in name},
            "votes": {name[key]: tally[key] for key in name},
            "winner": name[winner] if winner else None,
        }
        if PROMPT_TYPES[prompt["type"]].rated:
            record["stars"] = {name[key]: self.ratings.get((index, key)) for key in name}
        self.history.append(record)

    def finish(self, now):
        if self.phase == "finished":
            return
        if self.phase == "vote" and self.votes:     # the votes are in: they still count
            self._score()
        if self.phase in ("write", "vote", "result") and self.history:
            self.rounds += 1
        self.paused = False
        self.pause_time = None
        self._set_phase("finished", now)

    # ── what everyone sees ────────────────────────────────────────────────
    def phase_status(self):
        """Return (names asked to act, names who have) for the scoreboard's ? and check marks."""
        if self.phase == "write":
            asked = self.writers()
            return {self.seats[key].name for key in asked}, {self.seats[key].name for key in asked if self._done(key)}
        if self.phase == "vote":
            asked = self.voters()
            return {self.seats[key].name for key in asked}, {self.seats[key].name for key in asked if key in self.votes}
        return set(), set()

    def turn_record(self):
        """The round for the session log, once a matchup has been decided."""
        if not self.history:
            return None
        return {"turn": self.rounds, "matchups": self.history,
                "points": {self.seats[key].name: points for key, points in self.results.items()}}

    def prompt_view(self, index):
        prompt = self.prompts[index]
        kind = PROMPT_TYPES[prompt["type"]]
        card = self.cards[prompt["card"]]
        return {"type": kind.key, "label": kind.label, "text": kind.wording.replace("{anime}", card.title),
                "anime": card.title, "cover": card.cover, "style": kind.style, "rated": kind.rated}

    def _matchup_view(self, key, name):
        if self.current is None or self.phase not in ("vote", "result"):
            return None
        index = self.order[self.current]
        shown = self.prompt_view(index)
        out = self.outcome if self.phase == "result" else None
        voters = {}
        for voter, letter in self.votes.items():
            voters.setdefault(letter, []).append(name[voter])
        answers = []
        for letter, writer in zip(LETTERS, self.sides):
            text = self.answers.get((index, writer)) if writer else None
            answer = {"id": letter, "text": shown_answer(text, shown["style"]) if text else None,
                      "stars": self.ratings.get((index, writer)) if text else None}
            if out:
                answer.update(name=name.get(writer), votes=voters.get(letter, []),
                              points=out["points"].get(writer, 0), winner=writer == out["winner"])
            answers.append(answer)
        return {**shown, "place": self.current, "number": self.current + 1, "total": len(self.order),
                "answers": answers,
                "own": next((letter for letter, writer in zip(LETTERS, self.sides) if writer and writer == key), None),
                "own_vote": self.votes.get(key),
                "tie": bool(out) and out["winner"] is None, "sweep": bool(out) and out["sweep"],
                "forfeit": bool(out) and out["forfeit"],
                "unopposed": None in self.sides}       # a bonus prompt nobody took on

    def player_view(self, now, key, host=False):
        return self.view(now, key, host=host)

    def view(self, now, key=None, host=False):
        active = self._active()
        name = {player: seat.name for player, seat in self.seats.items()}
        phase = self.phase
        writers = self.writers() if phase == "write" else []
        done = [player for player in writers if self._done(player)]
        voters = self.voters() if phase == "vote" else []
        view = {
            **self._base_view(now, key),
            "matchup": self._matchup_view(key, name),
            # The matchup's anime, whose theme plays under it.
            "playing": (self.prompts[self.order[self.current]]["card"]
                        if phase in ("vote", "result", "recap") and self.current is not None else None),
            "writers": len(writers),
            "done": len(done),
            "countdown": self.countdown_on,
            "needed": max(0, self._needed(len(writers)) - len(done)) if writers else 0,
            "bonus_open": phase == "write" and self._open_prompt() is not None,     # nobody's taken it on yet
            "voters": len(voters),
            "voted": sum(player in self.votes for player in voters),
            "scoring": {"win": self.settings.win, "sweep": self.settings.sweep, "loser": self.settings.loser,
                        "tie": self.settings.tie},
            "prompts_each": self.settings.prompts,
            "rules_samples": self.rules_samples() if key is None and phase == "lobby" else None,
            "last_turn": phase == "recap" and self._limits_reached(),
            "seats": [{"name": self.seats[player].name} for player in self.rotation
                      if player in active and phase == "lobby"],
        }
        if phase in ("recap", "finished"):
            view["standings"] = self._standings_view(key, self.results if phase == "recap" else None)
        if key is None:     # the board: who's done, for the tokens under it
            asked = writers if phase == "write" else voters
            finished = done if phase == "write" else [player for player in voters if player in self.votes]
            view["players"] = [{"name": name[player], "done": player in finished} for player in asked]
        else:               # a phone: its own prompts while writing, and nothing of anyone else's
            view["dealt"] = (key in self.ring or bool(self.prompts_of(key))) and phase in ("write", "vote", "result")
            view["prompts"] = ([{**self.prompt_view(index), "answer": self.answers.get((index, key)),
                                 "stars": self.ratings.get((index, key)),
                                 "bonus": self.prompts[index]["bonus"] == key}
                                for index in self.prompts_of(key)] if phase == "write" else [])
            view["can_write"] = phase == "write" and key in active and bool(view["prompts"])
            # The bonus prompt, once their own answers are in, while nobody's taken it on; and theirs to give back
            # if they took it on and haven't answered it.
            view["bonus_offer"] = self.prompt_view(self._open_prompt()) if self.can_take(key) else None
            view["can_give_back"] = phase == "write" and key in active and any(
                prompt["bonus"] == key and (index, key) not in self.answers for index, prompt in enumerate(self.prompts))
            view["can_vote"] = phase == "vote" and key in voters
        return view
