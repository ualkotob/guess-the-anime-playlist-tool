"""Rules for Overlap: Things in Rings with anime. Each ring of the board hides a rule, one about the title, one about the
year it aired and one about its tags, and the game judges every anime from its data.

A set is one board. It starts with CLUES anime already placed, then one anime comes up at a time: everyone taps the
area they think it belongs in (inside each ring whose rule it fits, or Outside), and a pick can change until time's up.
Then every pick is shown and the anime drops into its true area, with its year and tags: a right pick scores.

Each player has one solve a set: a rule picked for every ring, locked in during a turn and changeable until time's up.
Solves are judged after that anime's reveal, so everyone who solved on the same anime is treated alike. A solve with
every ring right scores for each ring and ends the set; a wrong one just uses the solve up. A set also ends once
everyone playing has used their solve, or (rarely) when its anime run out. The rules are revealed, then the standings,
then a new board.

Each ring's difficulty is a setting, or random: the random rings are drawn together so the board averages Medium, in a
different mix from the last set's (overlap_rules.balanced_levels).
"""

from collections import Counter
from dataclasses import dataclass
import random

from _app_scripts.queue_round import overlap_rules
from _app_scripts.queue_round.overlap_deck import area_of, choose_rules, deal
from _app_scripts.queue_round.overlap_rules import KIND_NAMES, KINDS, LEVELS
from _app_scripts.queue_round.party_game import ALL_IN_SECONDS, RECAP_SECONDS, PartyGame, token_flight


TITLE = "Overlap"
MIN_PLAYERS = 1             # fine solo, like Timeline
BOARD_SECONDS = 8.0         # a new board: time to read its rings and clues before the first anime
TOKEN_LINGER = 1.0          # every pick in its area for a moment before the answer
SOLVE_INTRO = 2.4           # "NAME tried to solve…" before the first verdict
SOLVE_STEP = 1.6            # each further solver's verdict
SOLVE_HOLD = 2.4            # the last verdict, before moving on
RULE_AT = 0.6               # the set's end: the first rule opens on its label...
RULE_STEP = 0.9             # ...then the next
RULES_HOLD = 7.0            # ...and time to read them all, with the solves


def tokens_seconds(count):
    """How long the picks stage lasts: the tokens fly to their areas, then a short look."""
    return token_flight(count) + TOKEN_LINGER if count else TOKEN_LINGER


def solve_seconds(count):
    return SOLVE_INTRO + SOLVE_STEP * max(0, count - 1) + SOLVE_HOLD


def rules_seconds(rings):
    return RULE_AT + RULE_STEP * rings + RULES_HOLD


def rules_shown(rings, elapsed):
    """How many rings have revealed their rule on this beat of the shared clock."""
    return sum(elapsed >= RULE_AT + index * RULE_STEP for index in range(rings))


def area_name(kinds, area):
    """"Outside", "Title only", "Title + Tag", "All three"."""
    inside = [KIND_NAMES[kind] for index, kind in enumerate(kinds) if (area >> index) & 1]
    if not inside:
        return "Outside"
    if len(inside) == 1:
        return f"{inside[0]} only"
    if len(inside) == 3:
        return "All three"
    return " + ".join(inside)


@dataclass(frozen=True)
class Settings:
    sets: int = 0           # sets per game; 0 plays on until the host ends it
    place: int = 60         # seconds to place each anime (and think about the rules)
    reveal: int = 6         # seconds on each answer
    correct: int = 1        # points for the right area
    solve: int = 1          # points per ring for a right solve
    rings: int = 3          # rings on the board: 3, or 2 of the three types at random each set
    title_level: int = 0    # 0 random (the random rings balanced to average Medium), 1 Easy, 2 Medium, 3 Hard
    year_level: int = 0
    tag_level: int = 0
    share: int = 40         # % of each set's deck in each ring; 0 deals it at random


@dataclass(frozen=True)
class Solve:
    guess: tuple            # a rule's text for each ring
    marks: tuple            # each ring right or not
    on: int                 # the anime it was judged on (its number in the set)

    @property
    def right(self):
        return all(self.marks)


class Game(PartyGame):
    ACTION_PHASES = ("place",)          # the host can add time to these
    DROP_IN_ACTION_PHASES = ("place",)
    MIN_PLAYERS = MIN_PLAYERS
    ROUND_NOUN = "set"
    END_AFTER_NOUN = "anime"            # the host's "end after this…": the set's rules are still revealed
    OPENING_PHASES = ("board", "place")

    def __init__(self, cards, settings, *, rng=None, past=None):
        super().__init__(settings, rng=rng)
        self.cards = {card.id: card for card in cards}
        self.pool = list(cards)
        self.play = overlap_rules.in_play(self.pool)
        self.ages = dict(past or {})    # key -> age of when the last games on the playlist showed it (1 the latest)
        self.shown = set()          # card ids this game has dealt
        self.set_index = 0
        self.in_set = False         # a board is being played (it carries on if everyone leaves and comes back)
        self.kinds = []             # the set's ring types, in ring order
        self.rules = []             # the set's hidden rule for each ring
        self.lists = []             # each ring's list: the rules a solve picks from
        self.deck = []              # card ids still to come this set
        self.board = []             # [(card id, area, clue)] placed this set, in order
        self.current = None         # the anime up now
        self.upcoming = None        # the next one, so its cover and theme are ready
        self.last_card = None       # the set's last anime: its theme plays on under the rules and the standings
        self.cards_this_set = 0
        self.picks = {}             # player -> area
        self.drafts = {}            # player -> solve locked in this turn (judged after its reveal)
        self.judging = []           # players whose solves are judged on this anime, in seat order
        self.solves = {}            # player -> Solve this set: they have no solve left
        self.reveal_stage = None    # "tokens", then "answer"
        self.outcomes = {}          # player -> right pick or not, for the anime up now
        self.results = {}           # player -> points for the anime up now
        self.solve_points = {}      # player -> points for their solve on this anime
        self.set_points = Counter() # player -> points this set, for the standings after it
        self.set_end = None         # why the set ended, once it has
        self._shown_rules = 0       # the last rule reveal included in a player update
        self.last_rules = set()     # the last set's rules: the next set avoids them
        self.last_levels = None     # ...and its [(kind, difficulty)]: random rings take a different mix
        self.samples = None         # the lobby's sample board: (rings setting, board) (see rules_samples)

    # ── sets ──────────────────────────────────────────────────────────────
    def _round_limit(self):
        return self.settings.sets

    def _start_turn(self, now):
        if self.in_set:
            self._next_card(now)
        elif self._limits_reached():
            self.finish(now)
        else:
            self._begin_set(now)

    def _ring_kinds(self):
        """The set's ring types: all three, or two of them at random; only types this playlist has rules for."""
        kinds = [kind for kind in KINDS if self.play.get(kind)]
        if self.settings.rings < len(kinds):
            chosen = set(self.rng.sample(kinds, self.settings.rings))
            kinds = [kind for kind in kinds if kind in chosen]
        return kinds

    def _wanted_level(self, kind):
        value = {"title": self.settings.title_level, "year": self.settings.year_level,
                 "tag": self.settings.tag_level}[kind]
        return None if value <= 0 else min(value, len(LEVELS)) - 1

    def _begin_set(self, now):
        active = self._active()
        if len(active) < self.MIN_PLAYERS:
            return
        kinds = self._ring_kinds()
        levels = overlap_rules.balanced_levels(self.play, kinds, [self._wanted_level(kind) for kind in kinds], self.rng,
                                               self.last_levels)
        rings = list(zip(kinds, levels))
        rules = choose_rules(self.play, rings, self.pool, self.rng, self.last_rules) if len(rings) >= 2 else None
        if rules is None:
            self.status = "This playlist can't fill a board."
            self.finish(now)
            return
        clues, deck = deal(self.pool, rules, self.settings.share / 100, self.rng, self.ages, self.shown)
        self.kinds, self.rules = kinds, rules
        self.lists = [self.play[kind][level] for kind, level in rings]
        self.last_rules = {rule.text for rule in rules}
        self.last_levels = rings
        self.board = [(card, area_of(rules, self.cards[card]), True) for card in clues]
        self.deck = deck
        self.shown.update(clues)
        self.used_keys.extend(self.key_of(card) for card in clues)
        self.set_index += 1
        self.in_set = True
        self.cards_this_set = 0
        self.current = self.upcoming = None
        self.upcoming = self.deck[0] if self.deck else None
        self.picks, self.drafts, self.judging, self.solves = {}, {}, [], {}
        self.outcomes, self.results, self.solve_points = {}, {}, {}
        self.set_points = Counter()
        self.set_end = None
        self.reveal_stage = None
        self._mark_played(active)
        self._set_phase("board", now, BOARD_SECONDS)

    def key_of(self, card_id):
        card = self.cards[card_id]
        return card.key or card.title

    def _next_card(self, now):
        if self.ending_after_round:
            self._end_set(now, "host") if self.cards_this_set else self.finish(now)
            return
        if len(self._active()) < self.MIN_PLAYERS:
            self._set_phase("waiting", now)
            return
        if not self.deck:       # the set's anime ran out: a new board (rare, and nothing counts them down)
            self._end_set(now, "deck")
            return
        self.current = self.deck.pop(0)
        self.upcoming = self.deck[0] if self.deck else None
        self.shown.add(self.current)
        self.used_keys.append(self.key_of(self.current))
        self.cards_this_set += 1
        self.turn += 1
        self.picks, self.drafts, self.judging = {}, {}, []
        self.outcomes, self.results, self.solve_points = {}, {}, {}
        self.reveal_stage = None
        self._mark_played(self._active())
        self._set_phase("place", now, setting="place")

    def _hurry(self, now):
        """Cut the clock short once everyone playing has placed the anime (picks and solves can change until then)."""
        if self.paused or self.phase != "place" or not self.picks:
            return
        end = self._clock(now) + ALL_IN_SECONDS
        if not (self._active() - self.picks.keys()) and (self.deadline is None or self.deadline > end):
            self.deadline = end
            self._touch()

    def _reveal(self, now):
        """Time's up: the picks fly to their areas, and the solves locked in are final."""
        self.judging = [key for key in self.rotation if key in self.drafts and key not in self.solves]
        self.reveal_stage = "tokens"
        self._set_phase("reveal", now, tokens_seconds(len(self.picks)))

    def _answer(self, now):
        area = area_of(self.rules, self.cards[self.current])
        self.outcomes, self.results = {}, {}
        for key, pick in self.picks.items():
            right = pick == area
            self.outcomes[key] = right
            self.results[key] = self.settings.correct if right else 0
            if right and self.settings.correct:
                self._give(key, self.settings.correct)
                self.set_points[key] += self.settings.correct
        self.board.append((self.current, area, False))
        self.last_card = self.current
        self.reveal_stage = "answer"
        self._set_phase("reveal", now, setting="reveal")

    def _judge(self, now):
        """The solves locked in on this anime, one after another on the screen."""
        self.solve_points = {}
        for key in self.judging:
            guess = self.drafts[key]
            solve = Solve(guess, tuple(text == rule.text for text, rule in zip(guess, self.rules)), self.cards_this_set)
            self.solves[key] = solve
            if solve.right:
                points = self.settings.solve * len(self.rules)
                self.solve_points[key] = points
                if points:
                    self._give(key, points)
                    self.set_points[key] += points
        self._set_phase("solve", now, solve_seconds(len(self.judging)))

    def _after_anime(self, now):
        active = self._active()
        if any(self.solves[key].right for key in self.judging):
            self._end_set(now, "solved")
        elif self.ending_after_round:
            self._end_set(now, "host")
        elif active and all(key in self.solves for key in active):
            self._end_set(now, "solves")
        else:
            self._next_card(now)

    def _end_set(self, now, reason):
        """The set is over: its rules are revealed, with everyone's solves."""
        self.in_set = False
        self.rounds += 1
        solvers = [self.seats[key].name for key in self.rotation if key in self.solves and self.solves[key].right]
        self.set_end = {"reason": reason, "solvers": solvers}
        self.current = None
        self.upcoming = None
        self.picks, self.drafts = {}, {}
        self.reveal_stage = None
        self._shown_rules = 0
        self._set_phase("rules", now, rules_seconds(len(self.rules)))

    def _last_set(self):
        return self._limits_reached()

    # ── actions ───────────────────────────────────────────────────────────
    def _open(self, key, event, now):
        return (key in self._active() and self.phase == "place" and event.get("game") == self.id
                and event.get("turn") == self.turn and event.get("phase") == "place"
                and (self.deadline is None or self._clock(now) < self.deadline))

    def submit(self, key, event, now):
        """Place the anime ({"area": 0-7}), or lock in a solve ({"solve": [a rule for each ring]}, None to take it
        back). Both can change until time's up; pausing only stops the clock."""
        if not self._open(key, event, now):
            return False
        if "solve" in event:
            return self._draft(key, event["solve"])
        area = event.get("area")
        if type(area) is not int or not 0 <= area < (1 << len(self.rules)):
            return False
        if self.picks.get(key) != area:
            self.picks[key] = area
            self._touch()
        self.seats[key].played = True
        self._hurry(now)
        return True

    def _draft(self, key, guess):
        if key in self.solves:
            return False        # used this set
        if guess is None:
            if self.drafts.pop(key, None) is not None:
                self._touch()
            return True
        if (not isinstance(guess, list) or len(guess) != len(self.rules)
                or any(not isinstance(text, str) or text not in [rule.text for rule in rules]
                       for text, rules in zip(guess, self.lists))):
            return False
        guess = tuple(guess)
        if self.drafts.get(key) != guess:
            self.drafts[key] = guess
            self._touch()
        self.seats[key].played = True
        return True

    # ── the clock ─────────────────────────────────────────────────────────
    def _rules_visible(self, now):
        return rules_shown(len(self.rules), self._clock(now) - self.clock_start)

    def tick(self, now):
        super().tick(now)
        if self.phase == "rules":
            shown = self._rules_visible(now)
            if shown != self._shown_rules:
                self._shown_rules = shown
                self._touch()

    def advance(self, now):
        if self.paused:
            self.pause(now)
        phase = self.phase
        if phase == "lobby":
            if self._lobby_start(now):
                self._start_turn(now)
        elif phase == "waiting":
            self._start_turn(now)
        elif phase == "board":
            self._next_card(now)
        elif phase == "place":
            self._reveal(now)
        elif phase == "reveal" and self.reveal_stage == "tokens":
            self._answer(now)
        elif phase == "reveal":
            if self.judging:
                self._judge(now)
            else:
                self._after_anime(now)
        elif phase == "solve":
            self._after_anime(now)
        elif phase == "rules":
            if self._limits_reached():
                self.finish(now)
            else:
                self._set_phase("recap", now, RECAP_SECONDS)
        elif phase == "recap":
            self._next_turn(now)

    def finish(self, now):
        if self.phase == "finished":
            return
        self.paused = False
        self.pause_time = None
        self._set_phase("finished", now)

    # ── what everyone sees ────────────────────────────────────────────────
    def phase_status(self):
        """The scoreboard's marks while an anime is up: asked, and done once they've placed it."""
        if self.phase != "place":
            return set(), set()
        active = self._active()
        return ({self.seats[key].name for key in self.rotation if key in active},
                {self.seats[key].name for key in self.picks})

    def round_number(self):
        return self.set_index if self.turn or self.in_set else 0

    def _names(self):
        return [KIND_NAMES[kind] for kind in self.kinds]

    def turn_record(self):
        """The anime just answered, for the session log."""
        if self.phase != "reveal" or self.reveal_stage != "answer" or not self.current:
            return None
        card = self.cards[self.current]
        area = area_of(self.rules, card)
        names = {key: self.seats[key].name for key in self.picks}
        return {"turn": self.turn, "set": self.set_index, "number": self.cards_this_set,
                # Nested on purpose: a top-level "filename" would count the turn as a played theme.
                "anime": {"title": card.title, "entry": card.metadata_entry, "year": card.year},
                "area": area_name(self.kinds, area),
                "picks": {names[key]: area_name(self.kinds, pick) for key, pick in self.picks.items()},
                "right": [names[key] for key in self.rotation if self.outcomes.get(key)]}

    def set_record(self):
        """The set just ended, for the session log: its rules, how it ended and everyone's solves."""
        return {"set": self.set_index, "anime": self.cards_this_set, "reason": (self.set_end or {}).get("reason"),
                "rules": [f"{KIND_NAMES[rule.kind]} ({LEVELS[rule.level]}): {rule.text}" for rule in self.rules],
                "solves": [{"name": self.seats[key].name, "guess": list(solve.guess), "rings_right": sum(solve.marks),
                            "right": solve.right, "on": solve.on}
                           for key, solve in sorted(self.solves.items(), key=lambda item: item[1].on)]}

    def card_details(self, card_id):
        """An anime's details on the board: its year, and its tags on the tag ring's list."""
        card = self.cards[card_id]
        tag_rings = [rules for kind, rules in zip(self.kinds, self.lists) if kind == "tag"]
        return {"id": card.id, "title": card.title, "cover": card.cover, "year": card.year,
                "tags": overlap_rules.shown_tags(card, tag_rings[0]) if tag_rings else []}

    def card_info(self, key, card_id):
        """The board's anime, for a player page that's missing some ("board" for all of them, or one by its id): the
        views only carry their ids, so a board of 60 doesn't go to every page every time someone places. Each answer's
        details come in the view, so a page only asks when a set starts or it has missed some."""
        board = [card for card, _area, _clue in list(self.board)]
        wanted = board if card_id == "board" else [card_id] if card_id in board else []
        if not wanted:
            return None
        return {"set": self.set_index, "cards": {card: self.card_details(card) for card in wanted}}

    def _end_text(self, game_end):
        """How a set ends, then how the game does (**text** is bold)."""
        sets = "A **set** ends when someone solves it or everyone has used their solve. Then a new board."
        return f"{sets} The game {game_end[:1].lower()}{game_end[1:]}"     # "...plays on until the host ends it"

    def rules_samples(self):
        """For the lobby's pictures, picked from this playlist (again if the rings setting changes): a board of real
        rules (the easiest it has), a well-known anime inside two rings, and two placed elsewhere. The sets that follow
        avoid these rules, since the pictures show them."""
        if self.samples is None or self.samples[0] != self.settings.rings:
            self.samples = (self.settings.rings, self._sample_board(random.Random()))
        return self.samples[1]

    def _sample_board(self, rng):
        kinds = [kind for kind in KINDS if self.play.get(kind)][:max(2, self.settings.rings)]
        if len(kinds) < 2:
            return {}
        rings = [(kind, overlap_rules.level_for(self.play, kind, 0, rng)) for kind in kinds]
        rules = choose_rules(self.play, rings, self.pool, rng)
        if rules is None:
            return {}
        by_area = {}
        for card in self.pool:
            by_area.setdefault(area_of(rules, card), []).append(card)

        def known(areas):
            """A well-known anime in the first of areas that has one."""
            for area in areas:
                cards = by_area.get(area)
                if cards:
                    least = min(card.tier for card in cards)
                    return area, rng.choice([card for card in cards if card.tier == least])
            return None, None

        last = (1 << len(rules)) - 1
        up_area, up = known([area for area in (3, 5, 6) if area <= last])          # inside two rings
        if up is None:
            return {}
        one_area, one = known([area for area in (1, 2, 4) if area <= last and area != up_area])     # inside one
        out_area, out = known([0])
        tag_lists = [self.play[kind][level] for kind, level in rings if kind == "tag"]

        def card_view(card, area):
            return {"id": card.id, "title": card.title, "cover": card.cover, "area": area}

        self.last_rules = self.last_rules | {rule.text for rule in rules}
        return {"rings": [{"kind": kind, "name": KIND_NAMES[kind], "level": LEVELS[level]} for kind, level in rings],
                "rules": [rule.text for rule in rules],
                "up": {**card_view(up, up_area), "year": up.year,
                       "tags": overlap_rules.shown_tags(up, tag_lists[0]) if tag_lists else []},
                "placed": [card_view(card, area) for card, area in ((one, one_area), (out, out_area)) if card]}

    def _ring_views(self, shown):
        return [{"kind": kind, "name": KIND_NAMES[kind], "level": LEVELS[rule.level],
                 "options": [option.text for option in options], "rule": rule.text if index < shown else None}
                for index, (kind, rule, options) in enumerate(zip(self.kinds, self.rules, self.lists))]

    def view(self, now, key=None):
        phase = self.phase
        full = key is None
        answered = phase == "reveal" and self.reveal_stage == "answer"
        revealing = phase == "reveal"
        in_board = phase in ("board", "place", "reveal", "solve", "rules") or (
            phase in ("recap", "finished", "waiting") and bool(self.rules))
        revealed = phase in ("rules", "recap") or (phase == "finished" and not self.in_set and bool(self.rules))
        shown_rules = len(self.rules) if revealed else 0
        if phase == "rules" and not full:
            shown_rules = self._rules_visible(now)
        show_marks = revealed and shown_rules == len(self.rules)
        active = self._active()
        playing_now = key in active
        board = []
        if in_board and full:       # the screen: every anime's details
            board = [{"id": card_id, "area": area, "clue": clue, **self.card_details(card_id)}
                     for card_id, area, clue in self.board]
        elif in_board:              # a player page: "m123:5" ("m123:5c" for a clue), and it asks for details it lacks
            board = [f"{card_id}:{area}{'c' if clue else ''}" for card_id, area, clue in self.board]
        card = None
        if self.current and phase in ("place", "reveal", "solve"):
            card = {"id": self.current, "title": self.cards[self.current].title, "cover": self.cards[self.current].cover}
            if answered or phase == "solve":
                card.update(self.card_details(self.current), area=area_of(self.rules, self.cards[self.current]))
        ballots, picks = [], []
        if phase == "place":
            # Who has placed it, not where: that waits for the reveal.
            ballots = [{"name": self.seats[player].name, "voted": player in self.picks}
                       for player in self.rotation if player in active or player in self.picks]
        elif revealing:
            ballots = [{"name": self.seats[player].name, "voted": True} for player in self.rotation if player in self.picks]
            picks = [{"name": self.seats[player].name, "area": self.picks[player],
                      "points": self.results.get(player) if answered else None,
                      "right": self.outcomes.get(player) if answered else None}
                     for player in self.rotation if player in self.picks]
        judged = []
        if phase == "solve":
            judged = [{"name": self.seats[player].name, "right": self.solves[player].right,
                       "points": self.solve_points.get(player, 0)} for player in self.judging]
        elif show_marks:
            judged = [{"name": self.seats[player].name, "right": solve.right, "guess": list(solve.guess),
                       "marks": list(solve.marks), "points": self.settings.solve * len(self.rules) if solve.right else 0}
                      for player, solve in sorted(self.solves.items(), key=lambda item: (item[1].on,
                                                                                         self.rotation.index(item[0])))]
        shown_points = None
        if answered:
            shown_points = Counter(self.results)
        elif phase == "solve":
            shown_points = Counter(self.solve_points)
        elif phase == "recap":
            shown_points = self.set_points
        own_solve = self.solves.get(key)
        waiting_for = [self.seats[player].name for player in self.rotation
                       if phase == "place" and player in active and player not in self.picks]
        base = self._base_view(now, key)
        base["ends"] = {**base["ends"], "text": self._end_text(base["ends"]["text"])}
        return {
            **base,
            "set": self.set_index, "sets_total": self.settings.sets,
            "rings": self._ring_views(shown_rules) if in_board else [],
            "board": board,
            "card": card,
            "upcoming": ({"id": self.upcoming, "title": self.cards[self.upcoming].title,
                          "cover": self.cards[self.upcoming].cover}
                         if full and self.upcoming and phase in ("board", "place", "reveal", "solve") else None),
            "reveal_stage": self.reveal_stage if revealing else None,
            "ballots": ballots, "picks": picks,
            "awards": [{"name": self.seats[player].name, "points": self.results[player]}
                       for player in self.rotation if answered and self.outcomes.get(player)],
            "picked": len(self.picks), "waiting_for": waiting_for,
            # Who has a solve locked in on this anime (not what it says), and who has used theirs this set.
            "solving": [self.seats[player].name for player in self.rotation
                        if phase == "place" and player in self.drafts and player not in self.solves],
            "used": [self.seats[player].name for player in self.rotation if player in self.solves and in_board],
            "judged": judged,
            "set_end": self.set_end if revealed else None,
            "cards_this_set": self.cards_this_set if in_board else 0,
            "scoring": {"correct": self.settings.correct, "solve": self.settings.solve, "rings": len(self.rules) or self.settings.rings,
                        "place": self.settings.place},
            # The lobby's pictures (the screen's alone: the player page has no use for them).
            "rules_samples": (self.rules_samples() if full and (phase == "lobby" or (phase == "waiting" and not in_board))
                              else None),
            # The anime's theme: from when it comes up through its reveal and any solves; the set's last carries on
            # under the rules and the standings (and the session keeps it on under the final scoreboard).
            "playing": (self.current if phase in ("place", "reveal", "solve")
                        else self.last_card if phase in ("rules", "recap") else None),
            "between": answered or phase in ("board", "solve", "rules", "recap"),
            "last_turn": phase == "rules" and self._last_set(),
            "own_pick": self.picks.get(key) if phase in ("place", "reveal") else None,
            "own_points": self.results.get(key) if answered else None,
            "own_right": self.outcomes.get(key) if answered else None,
            # A solve locked in: changeable while the anime is up, then final until it's judged after the reveal.
            "own_draft": (list(self.drafts[key]) if key in self.drafts and (
                phase == "place" or (phase == "reveal" and key in self.judging)) else None),
            "own_solve": ({"guess": list(own_solve.guess), "right": own_solve.right, "marks": list(own_solve.marks)
                           if show_marks else None} if own_solve and in_board else None),
            "can_pick": playing_now and phase == "place",
            "can_solve": playing_now and phase == "place" and key not in self.solves,
            "seats": [{"name": self.seats[player].name} for player in self.rotation
                      if player in active and phase in ("lobby", "waiting")],
            "standings": self._standings_view(key, shown_points),
        }
