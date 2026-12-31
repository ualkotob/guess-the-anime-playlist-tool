"""Rules for Doodle Chain: a drawing telephone. Every player starts a chain by picking an anime; it goes round the
table, each player drawing what they're passed or guessing the drawing they're passed, then each chain's starter
shows it on the screen, step by step.

The players are dealt into the chains when the host starts, in a new order. With an even number of players, each
starter draws their own pick first; with an odd number, the starter only picks and the next player draws it. Either
way every chain has an even number of steps, ends on a guess, and nobody guesses their own pick. The steps alternate,
draw then guess, round the table, and each player has one step in every chain but (with an odd count) their own.

A starter picks from six of the playlist's anime: three well known, two middling and one obscure, each the freshest
on the playlist in its group, and nobody else's. With the setting on they can search for any anime instead. A drawer
sees only the title they're drawing; a guesser sees only the drawing, and searches for any anime. There are no
clocks: a finished step passes straight on, and the screen shows how far everyone has got. A player sitting out,
or gone longer than GONE_GRACE when their step comes up, has it skipped, and that ends the chain there (a drawing
nobody guesses ends it on its last guess). Players who arrive after the start watch, and join the next game.

Once every chain is done, they're shown one at a time: the starter steps through theirs on the player page (the
host can too, and it moves on by itself if the starter has gone). Each guess is checked against what its artist
drew (any anime of the same franchise counts), and a right one scores the artist and the guesser. Then the final
standings.

The drawings themselves (the stroke format, its checks, undo, redo and clear) are shared with the other drawing
games: see sketch_ink.
"""

from collections import Counter
from dataclasses import dataclass, field
import random

from _app_scripts.queue_round import party_history
from _app_scripts.queue_round.party_game import PartyGame
from _app_scripts.queue_round.sketch_ink import Ink, clean_ops


TITLE = "Doodle Chain"
MIN_PLAYERS = 3
MAX_PLAYERS = 12        # a chain is a step per player: more than this and the reveal runs long
DECK_MINIMUM = 12       # anime a playlist needs: six to offer each starter, a few at a time
OFFERS = (3, 2, 1)      # anime each starter chooses from, per popularity group: well known, middling, obscure
TIER_NAMES = ("Well known", "Middling", "Obscure")
GONE_GRACE = 45.0       # seconds a player can be gone (a phone gone to sleep, say) once their step is up
REVEAL_AUTO = 6.0       # seconds a reveal step waits before moving on by itself, when the chain's starter has gone
REPLAY_SECONDS = 2.0    # a drawing replays on the screen in this long, however long it took
GUESS_SUSPENSE = 1.6    # a guess shown waits this long ("Ben guessed…") before it turns over, scores and changes the theme


@dataclass(frozen=True)
class Settings:
    custom: bool = False    # a starter can search for any anime instead of picking one of the six
    points: int = 1         # the artist and the guesser, for each guess that gets what was drawn


@dataclass(frozen=True)
class Card:
    id: str                 # "mal:<id>" (or "al:<id>" for an anime only AniList knows), like the answer search
    title: str
    cover: str
    alt: str = ""           # its Japanese title, if it's different
    franchises: frozenset = frozenset()     # the search's franchise keys a right guess can have
    tracks: tuple = ()
    metadata_entry: str | None = None
    tier: int = 0           # popularity group: 0 well known, 1 middling, 2 obscure


class Drawing(Ink):
    """One step's drawing: the shared strokes, undo, redo and clear (sketch_ink), for one artist."""

    def __init__(self):
        self._init_ink()

    def _touch(self):
        """A stroke that didn't fit: the artist's page says so itself."""


@dataclass
class Step:
    uid: int                # the step's number in the game: the drawer's strokes and the player's actions name it
    kind: str               # "draw" or "guess"
    player: str             # seat key
    state: str = "waiting"  # waiting (not its turn yet), done, or skipped (its player was gone: the chain ends)
    drawing: Drawing | None = None
    guess: str | None = None    # the card id guessed
    opened: float | None = None     # when it came up (the screen shows how long it's taken)
    seconds: float = 0.0    # how long it took, once done


@dataclass
class Chain:
    starter: str            # seat key
    offers: list = field(default_factory=list)      # card ids the starter chooses from
    pick: str | None = None     # the card id picked
    picked_at: float | None = None
    dropped: bool = False   # the starter was gone: nobody plays it
    steps: list = field(default_factory=list)
    ended: int | None = None    # the index of the step it ended on early, if a player was skipped
    opened: float | None = None     # when the pick came up


def right_guess(guess, target):
    """Whether a guess (a card) gets what was drawn (a card): the same anime, or any of its franchise."""
    return guess.id == target.id or bool(guess.franchises & (target.franchises | {target.id}))


class Game(PartyGame):
    MIN_PLAYERS = MIN_PLAYERS
    SHUFFLE_SEATS = False       # dealt into the chains in a new order at the start (no role goes round)
    ROUND_PHASES = ("play", "reveal")
    ACTION_PHASES = ("play",)      # players act here, but there's no clock to add time to
    END_AFTER_NOUN = "game"

    def __init__(self, cards, settings, catalog, *, rng=None, past=None):
        super().__init__(settings, rng=rng)
        self.catalog = catalog          # answer id -> Anime, or None (for guesses and own picks)
        self.cards = {card.id: card for card in cards}      # every anime in play, by id (themes and covers)
        self.deck_ids = list(self.cards)
        deck = list(self.deck_ids)
        self.rng.shuffle(deck)      # offered from the end: what the last games on this playlist offered comes last
        self.deck = party_history.freshest_last(deck, str, past or {})
        self.order = []             # seat keys in chain order, dealt at the start
        self.chains = []            # Chain, one per player in order
        self.tasks = {}             # player -> [(chain index, step index or None for the pick)] in the order they come
        self.away = {}              # player -> when they were last seen gone, while a step of theirs is up
        self.finished_play = None   # when the last chain was done
        self.reveal = []            # (chain index, position) for every reveal step, in order
        self.reveal_at = -1         # where the reveal is
        self.reveal_moved = None    # when it last moved
        self.reveal_back = False    # it last moved back a step (the screen replays it quietly)
        self.scored = {}            # guess uid -> points each player earned when this link scored
        self.results = Counter()    # player -> points this game
        self.samples = None         # the lobby's samples (see rules_samples)

    @property
    def capacity(self):
        """Seats for everyone in the lobby; once the chains are dealt, newcomers watch till the next game."""
        return MAX_PLAYERS if self.phase == "lobby" else len(self.seats)

    # ── dealing ───────────────────────────────────────────────────────────
    def _deal(self, now):
        """The chains: one per player, its steps round the table from its starter (or the next player)."""
        active = self._active()
        self.order = [key for key in self.rotation if key in active]
        self.rng.shuffle(self.order)
        count = len(self.order)
        length = count if count % 2 == 0 else count - 1
        first = 0 if count % 2 == 0 else 1
        uid = 0
        self.tasks = {key: [] for key in self.order}
        self.chains = []
        for index, starter in enumerate(self.order):
            chain = Chain(starter, opened=now)
            for step in range(length):
                uid += 1
                player = self.order[(index + first + step) % count]
                kind = "draw" if step % 2 == 0 else "guess"
                chain.steps.append(Step(uid, kind, player, drawing=Drawing() if kind == "draw" else None))
            self.chains.append(chain)
        for index, chain in enumerate(self.chains):
            self.tasks[chain.starter].append((index, None))
        for step in range(length):      # everyone's steps in the order they come round: step 1 of every chain first
            for index, chain in enumerate(self.chains):
                self.tasks[chain.steps[step].player].append((index, step))
        self._offer_all()
        self._mark_played(self.order)

    def _offer_all(self):
        """Six anime for each starter, per popularity group the freshest (the nearest group when one runs short),
        nobody else's and from franchises nobody else is offered, while the deck lasts."""
        taken = set()
        for chain in self.chains:
            chain.offers = self._offer(taken)
            for card_id in chain.offers:
                taken |= self.cards[card_id].franchises | {card_id}

    def _offer(self, taken):
        """One starter's six: from franchises nobody else is offered while there are any, never two of one franchise.
        Offered ones go to the bottom of the pile."""
        chosen, own = [], set()
        for tier, wanted in enumerate(OFFERS):
            for _ in range(wanted):
                card_id = self._freshest(tier, taken | own, chosen) or self._freshest(tier, own, chosen)
                if card_id is None:
                    continue
                chosen.append(card_id)
                own |= self.cards[card_id].franchises | {card_id}
        self.deck = chosen + [card_id for card_id in self.deck if card_id not in chosen]
        self.used_keys.extend(chosen)
        return sorted(chosen, key=lambda card_id: self.cards[card_id].tier)     # easy to hard, as the page lists them

    def _freshest(self, tier, blocked, chosen):
        best = None
        for card_id in reversed(self.deck):
            card = self.cards[card_id]
            if card_id in chosen or card_id in blocked or card.franchises & blocked:
                continue
            distance = abs(card.tier - tier)
            if best is None or distance < best[0]:
                best = (distance, card_id)
                if not distance:
                    break
        return best[1] if best else None

    # ── where everyone is ─────────────────────────────────────────────────
    def _ready(self, index, step):
        """Whether a task can be done now: a pick not made yet, or a step whose chain has got to it."""
        chain = self.chains[index]
        if chain.dropped:
            return False
        if step is None:
            return chain.pick is None
        if chain.pick is None or chain.ended is not None or chain.steps[step].state != "waiting":
            return False
        return all(earlier.state == "done" for earlier in chain.steps[:step])

    def _gone(self, index, step):
        """Whether a task will never come: its chain was dropped or ended before it, or it's done."""
        chain = self.chains[index]
        if step is None:
            return chain.pick is not None or chain.dropped
        return chain.dropped or (chain.ended is not None and step >= chain.ended) or chain.steps[step].state != "waiting"

    def current(self, key):
        """The player's next task, (chain index, step index or None for the pick), or None once they've all gone."""
        return next(((index, step) for index, step in self.tasks.get(key, ()) if not self._gone(index, step)), None)

    def _task_step(self, key):
        task = self.current(key)
        if task is None or task[1] is None:
            return None
        return self.chains[task[0]].steps[task[1]]

    def _waiting_on(self, index, step):
        """Who a task is waiting for: the starter's pick, or whoever has the step before it."""
        chain = self.chains[index]
        if chain.pick is None:
            return chain.starter
        for earlier in chain.steps[:step]:
            if earlier.state == "waiting":
                return earlier.player
        return None

    def _target(self, index, step):
        """The card a step works from: the pick, or the guess before it."""
        chain = self.chains[index]
        if step == 0:
            return self.cards[chain.pick]
        before = chain.steps[step - 1]
        return self.cards[before.guess] if before.kind == "guess" else None

    def _open(self, now):
        """Start each step's clock once it is both ready and the player's current task."""
        for key in self.order:
            task = self.current(key)
            if task is None or task[1] is None or not self._ready(*task):
                continue
            index, position = task
            step = self.chains[index].steps[position]
            if step.opened is None:
                step.opened = now

    def _complete(self):
        """Every chain is done: picked and played to its end, or dropped."""
        return all(chain.dropped or (chain.pick is not None and (chain.ended is not None
                                                                 or all(step.state == "done" for step in chain.steps)))
                   for chain in self.chains)

    # ── the play ──────────────────────────────────────────────────────────
    def _start(self, now):
        self._deal(now)
        self.turn = 1
        self._set_phase("play", now)
        self._open(now)

    def _skip(self, index, step, now):
        """A player was gone when their task came up: the chain ends there (dropped, if it was the pick)."""
        chain = self.chains[index]
        if step is None:
            chain.dropped = True
        else:
            chain.steps[step].state = "skipped"
            chain.ended = step
        self._touch()

    def _follow_up(self, now):
        """After any change: stamp what's come up, skip players who are out, and once every chain's done, reveal."""
        if self.phase != "play":
            return
        for _ in range(len(self.order) * (len(self.order) + 1) + 1):
            self._open(now)
            skipped = False
            active = self._active()
            for key in self.order:
                task = self.current(key)
                if task is None or not self._ready(*task):
                    self.away.pop(key, None)
                    continue
                if key in self.sitting_out:
                    self._skip(*task, now)
                    skipped = True
                    continue
                if key in active:
                    self.away.pop(key, None)
                    continue
                opened = self.chains[task[0]].opened if task[1] is None else self.chains[task[0]].steps[task[1]].opened
                since = max(self.away.setdefault(key, now), now if opened is None else opened)
                if now - since >= GONE_GRACE:
                    self.away.pop(key, None)
                    self._skip(*task, now)
                    skipped = True
            if not skipped:
                break
        if self._complete():
            self._begin_reveal(now)

    def _choose(self, index, card, now):
        chain = self.chains[index]
        chain.pick = card.id
        chain.picked_at = now
        self.cards.setdefault(card.id, card)
        self._touch()
        self._follow_up(now)

    def _card_for(self, answer_id):
        """A card for any anime the search finds (a guess, or a starter's own pick)."""
        if answer_id in self.cards:
            return self.cards[answer_id]
        anime = self.catalog.get(answer_id)
        if anime is None:
            return None
        card = self.cards.get(anime.id)
        if card is None:
            card = Card(anime.id, anime.title, anime.cover, anime.alt, frozenset({anime.franchise, anime.id}),
                        tuple(anime.tracks), anime.metadata_entry or (anime.tracks[0] if anime.tracks else None))
            self.cards[anime.id] = card
        return card

    def _taken(self, card, index):
        """Another chain already starts on this anime (or one of its franchise)."""
        return any(other.pick and i != index and right_guess(card, self.cards[other.pick])
                   for i, other in enumerate(self.chains))

    def _finish_step(self, step, now):
        step.state = "done"
        step.seconds = max(0.0, now - (now if step.opened is None else step.opened))
        self._touch()
        self._follow_up(now)

    def submit(self, key, event, now):
        if event.get("game") != self.id:
            return False
        if event.get("kind") == "ink":      # strokes and edits: the step is the "turn" they name
            return self._ink(key, event.get("turn"), event.get("ops"))
        if event.get("phase") != self.phase:
            return False
        if self.phase == "reveal":
            choice = event.get("choice")
            if choice not in ("next", "back") or event.get("turn") != self.reveal_at:
                return False
            index = self.reveal[self.reveal_at][0] if 0 <= self.reveal_at < len(self.reveal) else None
            if not (event.get("host") or (index is not None and self.chains[index].starter == key)):
                return False
            if choice == "back":
                return self._back_reveal(now)
            self._next_reveal(now)
            return True
        if self.phase != "play" or key not in self.tasks or key not in self._active():
            return False
        task = self.current(key)
        if task is None or not self._ready(*task):
            return False
        index, step = task
        choice = event.get("choice")
        if step is None:            # the pick
            if choice == "custom":
                if not self.settings.custom:
                    return False
                card = self._card_for(event.get("card"))
            elif choice in [str(number) for number in range(len(self.chains[index].offers))]:
                card = self.cards[self.chains[index].offers[int(choice)]]
            else:
                return False
            if card is None or self._taken(card, index):
                return False
            self._choose(index, card, self._clock(now))
            return True
        current = self.chains[index].steps[step]
        if event.get("turn") != current.uid:
            return False
        if current.kind == "draw":
            if choice != "done" or not current.drawing.strokes:
                return False
            self._finish_step(current, self._clock(now))
            return True
        if choice != "guess":
            return False
        card = self._card_for(event.get("card"))
        if card is None:
            return False
        current.guess = card.id
        self._finish_step(current, self._clock(now))
        return True

    def _ink(self, key, uid, ops):
        """A drawer's strokes, undos, redos and clears, for the step they're drawing."""
        step = self._task_step(key) if self.phase == "play" else None
        if step is None or step.kind != "draw" or step.uid != uid or clean_ops(ops) is None:
            return False
        task = self.current(key)
        if not self._ready(*task):
            return False
        return step.drawing._apply_ink(ops)

    def _on_sit_out(self, key, now):
        self._follow_up(self._clock(now))
        return self.phase != "play"

    def tick(self, now):
        if self.paused:
            return
        if self.phase == "play":
            self._follow_up(now)
        elif self.phase == "reveal":
            self._auto_reveal(now)
            if self.phase == "reveal" and 0 <= self.reveal_at < len(self.reveal) and not self.held(now):
                self._score_shown()
        super().tick(now)

    def _hurry(self, now):
        self._follow_up(self._clock(now))

    # ── the host ──────────────────────────────────────────────────────────
    def advance(self, now):
        if self.paused:
            self.pause(now)
        if self.phase == "lobby":
            if self._lobby_start(now):      # the host's start: a countdown, or at once if it's counting
                self._start(now)
        elif self.phase == "play":          # move things along: every step that's up is done as it stands
            self._push_on(now)
        elif self.phase == "reveal":
            self._next_reveal(now)

    def _push_on(self, now):
        """The host moves everyone on: a drawing with something on it counts as done, and every other task that's up
        is skipped (a pick nobody made drops its chain)."""
        for key in self.order:
            task = self.current(key)
            if task is None or not self._ready(*task):
                continue
            index, step = task
            if step is not None and self.chains[index].steps[step].kind == "draw" \
                    and self.chains[index].steps[step].drawing.strokes:
                self._finish_step(self.chains[index].steps[step], now)
            else:
                self._skip(index, step, now)
        self._touch()
        self._follow_up(now)

    # ── the reveal ────────────────────────────────────────────────────────
    def shown_steps(self, index):
        """The steps a chain shows: the ones done, up to where it ended."""
        chain = self.chains[index]
        steps = chain.steps if chain.ended is None else chain.steps[:chain.ended]
        return [step for step in steps if step.state == "done"]

    def _begin_reveal(self, now):
        self.finished_play = now
        self.reveal = []
        for index, chain in enumerate(self.chains):
            shown = self.shown_steps(index)
            if chain.dropped or chain.pick is None or not shown:
                continue
            # its intro (-1), the anime it starts from (0), each step, and the end
            self.reveal.extend((index, position) for position in range(-1, len(shown) + 2))
        if not self.reveal:
            self.finish(now)
            return
        self.reveal_at = 0
        self.reveal_moved = now
        self._set_phase("reveal", now)

    def _next_reveal(self, now):
        if self.phase != "reveal":
            return
        if 0 <= self.reveal_at < len(self.reveal):
            self._score_shown()         # moved on before the guess turned over: its points still count
        self.reveal_at += 1
        self.reveal_moved = self._clock(now)
        self.reveal_back = False
        if self.reveal_at >= len(self.reveal):
            self.finish(now)
            return
        self._touch()

    def held(self, now):
        """Whether the guess just shown is still face down: its title, points and theme wait (not going back)."""
        return (not self.reveal_back and self.reveal_moved is not None
                and self._clock(now) - self.reveal_moved < GUESS_SUSPENSE)

    def can_back(self):
        """Whether the reveal can go back a step: only within the chain showing, not into the one before."""
        return (self.phase == "reveal" and 0 < self.reveal_at < len(self.reveal)
                and self.reveal[self.reveal_at - 1][0] == self.reveal[self.reveal_at][0]
                and self.reveal[self.reveal_at - 1][1] >= 0)       # not back to its intro

    def _back_reveal(self, now):
        """Back a step in the chain showing, to see it again. Points stay as they are: each guess scores once."""
        if not self.can_back():
            return False
        self.reveal_at -= 1
        self.reveal_moved = self._clock(now)
        self.reveal_back = True
        self._touch()
        return True

    def _auto_reveal(self, now):
        """A chain whose starter has gone moves on by itself."""
        if not (0 <= self.reveal_at < len(self.reveal)) or self.reveal_moved is None:
            return
        starter = self.chains[self.reveal[self.reveal_at][0]].starter
        if starter not in self._active() and now - self.reveal_moved >= REVEAL_AUTO:
            self._next_reveal(now)

    def _score_link(self, index, position):
        """Points for the guess at this position of a chain's shown steps, if it got what was drawn."""
        shown = self.shown_steps(index)
        step = shown[position]
        if step.kind != "guess" or step.uid in self.scored or position == 0:
            return
        drawing = shown[position - 1]
        target = self._target(index, self.chains[index].steps.index(drawing))
        points = self.settings.points if target is not None and right_guess(self.cards[step.guess], target) else 0
        self.scored[step.uid] = points
        if not points:
            return
        for key in (drawing.player, step.player):
            if key in self.seats:
                self._give(key, points)
                self.results[key] += points

    def _score_shown(self):
        """The guess just shown scores (the reveal's positions count 0 for the start, then each step)."""
        index, position = self.reveal[self.reveal_at]
        if 1 <= position <= len(self.shown_steps(index)):
            self._score_link(index, position - 1)

    def finish(self, now):
        if self.phase == "finished":
            return
        for index, chain in enumerate(self.chains):        # ended early: every right guess still scores
            if not chain.dropped and chain.pick is not None:
                for position in range(len(self.shown_steps(index))):
                    self._score_link(index, position)
        self.paused = False
        self.pause_time = None
        self._set_phase("finished", now)

    # ── what everyone sees ────────────────────────────────────────────────
    def badge_name(self):
        if self.phase == "reveal" and 0 <= self.reveal_at < len(self.reveal):
            starter = self.chains[self.reveal[self.reveal_at][0]].starter
            return self.seats[starter].name if starter in self.seats else None
        return None

    def phase_status(self):
        """(names asked to act, names who have) for the scoreboard: everyone with a step still to do, and those done."""
        if self.phase != "play":
            return set(), set()
        asked = {self.seats[key].name for key in self.order if key in self.seats}
        done = {self.seats[key].name for key in self.order if key in self.seats and self.current(key) is None}
        return asked, done

    def turn_record(self):
        """The game for the session log, once its chains are done."""
        if self.phase not in ("reveal", "finished") or not self.chains:
            return None
        name = {key: seat.name for key, seat in self.seats.items()}
        chains = []
        for index, chain in enumerate(self.chains):
            if chain.dropped or chain.pick is None:
                continue
            steps = []
            for step in self.shown_steps(index):
                entry = {"kind": step.kind, "player": name.get(step.player), "seconds": round(step.seconds)}
                if step.kind == "guess":
                    entry["anime"] = self.cards[step.guess].title
                else:
                    entry["strokes"] = len(step.drawing.strokes)
                steps.append(entry)
            chains.append({"starter": name.get(chain.starter), "anime": {"title": self.cards[chain.pick].title,
                                                                         "entry": self.cards[chain.pick].metadata_entry},
                           "steps": steps, "ended_early": chain.ended is not None})
        return {"turn": 1, "chains": chains, "points": {name[key]: points for key, points in self.results.items()
                                                        if key in name}}

    def rules_samples(self):
        """For the lobby's pictures, picked once: six titles to choose from (three well known, two middling, one
        obscure), the one picked, and the cards of a sample chain: the pick, a right guess and a wrong one."""
        if self.samples is None:
            rng = random.Random()
            cards = list(self.cards.values())
            self.samples = {}
            if len(cards) >= 8:
                offers = []
                for tier, wanted in enumerate(OFFERS):
                    for _ in range(wanted):
                        group = [card for card in cards if card.tier == tier and card not in offers]
                        offers.append(rng.choice(group or [card for card in cards if card not in offers]))
                picked = rng.randrange(OFFERS[0])
                wrong = rng.choice([card for card in cards if card not in offers and card.tier == 0]
                                   or [card for card in cards if card not in offers])
                self.samples = {"offers": [card.title for card in offers], "picked": picked,
                                "start": self.card_view(offers[picked].id), "wrong": self.card_view(wrong.id)}
        return self.samples

    def card_view(self, card_id, cover=True):
        card = self.cards[card_id]
        shown = {"id": card.id, "title": card.title, "alt": card.alt}
        if cover:
            shown["cover"] = card.cover
        return shown

    def _name(self, key):
        return self.seats[key].name if key in self.seats else "Someone"

    def progress(self, now):
        """Each player's place in the chains, for the screen: their tasks done of all, what they're on and for how
        long, or who they're waiting for. Nothing about what's drawn or guessed."""
        active = self._active()
        rows = []
        for key in self.order:
            tasks = self.tasks.get(key, [])
            marks = []
            for index, step in tasks:
                chain = self.chains[index]
                kind = "pick" if step is None else chain.steps[step].kind
                if step is None:
                    state = "done" if chain.pick is not None else "skipped" if chain.dropped else "waiting"
                elif chain.dropped or (chain.ended is not None and step > chain.ended):
                    state = "gone"
                else:
                    state = chain.steps[step].state
                marks.append({"kind": kind, "state": state})
            task = self.current(key)
            doing, since, waiting = None, None, None
            if task is not None:
                index, step = task
                if self._ready(index, step):
                    doing = "pick" if step is None else self.chains[index].steps[step].kind
                    opened = self.chains[index].opened if step is None else self.chains[index].steps[step].opened
                    since = max(0.0, self._clock(now) - (now if opened is None else opened))
                    position = tasks.index(task)
                    marks[position]["state"] = "now"
                else:
                    waiting = self._name(self._waiting_on(index, step)) if self._waiting_on(index, step) else None
            rows.append({"name": self._name(key), "marks": marks, "doing": doing,
                         "since": round(since) if since is not None else None, "waiting": waiting,
                         "away": key not in active, "done": task is None})
        return rows

    def _reveal_view(self, key):
        """The chain being shown: its start, its steps up to where the reveal is, and where that is. The screen gets
        the drawings too."""
        index, position = self.reveal[self.reveal_at]
        chain = self.chains[index]
        shown = self.shown_steps(index)
        upto = max(0, min(position, len(shown)))
        steps = []
        for number, step in enumerate(shown[:upto]):
            entry = {"uid": step.uid, "kind": step.kind, "name": self._name(step.player)}
            if step.kind == "guess":
                drawing = shown[number - 1] if number else None
                target = self._target(index, chain.steps.index(drawing)) if drawing else None
                entry["card"] = self.card_view(step.guess)
                entry["right"] = bool(target and right_guess(self.cards[step.guess], target))
                if key is None:
                    entry["points"] = self.scored.get(step.uid, 0)
            elif key is None:
                entry["strokes"] = step.drawing.strokes
            steps.append(entry)
        last_guess = next((step for step in reversed(shown) if step.kind == "guess"), None)
        chains = [i for i, _position in self.reveal if _position == 0]
        return {
            "starter": self._name(chain.starter), "start": self.card_view(chain.pick),
            "position": position, "length": len(shown), "steps": steps, "end": position > len(shown),
            "last": self.card_view(last_guess.guess) if last_guess and position > len(shown) else None,
            "last_name": self._name(last_guess.player) if last_guess else None,
            "home": bool(last_guess and right_guess(self.cards[last_guess.guess], self.cards[chain.pick])),
            "drawings": sum(step.kind == "draw" for step in shown),
            "chain_number": chains.index(index) + 1, "chains": len(chains),
            "ended_early": chain.ended is not None,
            "intro": position < 0,
            "players": [self._name(step.player) for step in shown],      # who drew and guessed, in order
        }

    def playing(self, now=None):
        """The anime whose theme plays in the reveal: the pick, until a guess shown gets something else (once it's
        turned over). None at a chain's intro."""
        if self.phase != "reveal" or not (0 <= self.reveal_at < len(self.reveal)):
            return None
        index, position = self.reveal[self.reveal_at]
        if position < 0:
            return None
        shown = self.shown_steps(index)
        steps = shown[:position]
        if steps and position <= len(shown) and steps[-1].kind == "guess" and now is not None and self.held(now):
            steps = steps[:-1]
        playing = self.cards[self.chains[index].pick]
        for step in steps:
            if step.kind == "guess" and not right_guess(self.cards[step.guess], playing):
                playing = self.cards[step.guess]
        return playing.id

    def player_view(self, now, key, host=False):
        return self.view(now, key, host=host)

    def view(self, now, key=None, host=False):
        active = self._active()
        phase = self.phase
        view = {
            **self._base_view(now, key),
            "scoring": {"points": self.settings.points},
            "custom": self.settings.custom,
            "players_in": len(self.order),
            "chain_length": len(self.chains[0].steps) if self.chains else 0,
            "rules_samples": self.rules_samples() if key is None and phase == "lobby" else None,
            "seats": [{"name": self.seats[player].name} for player in self.rotation
                      if player in active and phase == "lobby"],
            "standings": self._standings_view(key, self.results if phase == "finished" else None),
            "awards": [{"name": self._name(player), "points": points} for player, points in self.results.items()]
            if phase == "finished" else [],
        }
        if phase == "play":
            if key is None:
                view["progress"] = self.progress(now)
                view["strokes_drawn"] = sum(len(step.drawing.strokes) for chain in self.chains for step in chain.steps
                                            if step.drawing is not None)
            view["done_count"] = sum(self.current(player) is None for player in self.order)
            view.update(self._task_view(now, key) if key is not None else {})
        if phase == "reveal" and 0 <= self.reveal_at < len(self.reveal):
            view["reveal"] = self._reveal_view(key)
            view["reveal_at"] = self.reveal_at
            starter = self.chains[self.reveal[self.reveal_at][0]].starter
            view["can_next"] = key is not None and (key == starter or host)
            view["can_back"] = view["can_next"] and self.can_back()
            view["reveal_back"] = self.reveal_back
            view["playing"] = self.playing(now)
        return view

    def _task_view(self, now, key):
        """What one player does now: pick, draw, guess, wait, or nothing more."""
        if key not in self.tasks:
            return {"task": "watch"}
        tasks = self.tasks[key]
        task = self.current(key)
        done = sum(self._gone(index, step) for index, step in tasks)
        base = {"tasks_done": done, "tasks_total": len(tasks)}
        if task is None:
            return {**base, "task": "done"}
        index, step = task
        if not self._ready(index, step):
            waiting = self._waiting_on(index, step)
            return {**base, "task": "wait", "waiting_on": self._name(waiting) if waiting else None,
                    "next_kind": "pick" if step is None else self.chains[index].steps[step].kind}
        chain = self.chains[index]
        if step is None:
            taken = [card_id for card_id in chain.offers if self._taken(self.cards[card_id], index)]
            return {**base, "task": "pick", "offers": [{**self.card_view(card_id, cover=False),
                                                        "tier": TIER_NAMES[min(self.cards[card_id].tier, 2)],
                                                        "taken": card_id in taken} for card_id in chain.offers]}
        current = chain.steps[step]
        if current.kind == "draw":
            target = self._target(index, step)
            return {**base, "task": "draw", "step": current.uid, "target": self.card_view(target.id, cover=False),
                    "ink_full": current.drawing.ink_refused, "first": step == 0,
                    "from": self._name(chain.starter if step == 0 else chain.steps[step - 1].player)}
        return {**base, "task": "guess", "step": current.uid, "from": self._name(chain.steps[step - 1].player)}

    def drawing_for(self, key):
        """The drawing a player's page needs: (step uid, strokes, redo strokes, whether it's theirs to draw), for the
        step they're drawing (after a reload) or the one they're guessing; None otherwise."""
        if self.phase != "play":
            return None
        task = self.current(key)
        if task is None or task[1] is None or not self._ready(*task):
            return None
        index, step = task
        current = self.chains[index].steps[step]
        if current.kind == "draw":
            return current.uid, current.drawing.strokes, current.drawing.redo_strokes, True, current.drawing.ink
        before = self.chains[index].steps[step - 1]
        return current.uid, before.drawing.strokes, [], False, before.drawing.ink
