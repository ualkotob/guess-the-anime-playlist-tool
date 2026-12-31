"""Rules for Getting Warmer: one player (the Clue Giver, in turn) secretly chooses an anime, and everyone else guesses
at once, out loud: wrong guesses go up for all to see. Clues are short sentences of two sorts: a tag sentence that
says what the anime is or has ("It's set in the past.", "Its cast includes a detective."), and a comparison with an
anime someone has guessed ("Its world reminds me of K-On!"), so every wrong guess gives the Clue Giver something to
work with. There are no anime to compare with before the first guess, so the first clue is always a tag sentence.

They choose one of three of the playlist's anime, one from each popularity group, and everyone sees which group it's
from. A harder one is worth more, most of all to the Clue Giver, if it's guessed. Once a round (a setting) they can
re-roll all three. Guessing starts when the first clue is submitted, and the full guessing clock begins then.

A hand is three comparison phrases (getting_warmer_phrases), dealt again after each comparison, and four tag cards
(getting_warmer_tags), dealt again after every clue. Until half time the tags are broad ones; from then on the
answer's and the guesses' rarer tags come up too, with a push towards the ones that define the answer. If nothing
useful comes up, the Clue Giver can ask for new ones once they've gone a while without a clue, or straight away once
half time has passed. With 30 seconds left the title shows as blanks, and its first letter with 10 left (a setting).
The game never checks whether a clue is true: that's theirs to get right.

The first right guess ends the round (any anime of the franchise counts). The guessing time is cut into one band per
point: full points in the first band, one less in each after, never below 1, and only 1 once the title hints show.
The guesser and the Clue Giver both score that, plus a bonus for a
medium or hard anime (a bigger one for the Clue Giver). Whoever's guesses were used in comparisons the most (counted
once each) scores too. Nobody scores if nobody gets it. A round nobody plays is skipped, uncounted: no anime chosen,
no clue given, or no guess made.
"""

from collections import Counter
from dataclasses import dataclass
import random

from _app_scripts.queue_round import party_history
from _app_scripts.queue_round.getting_warmer_phrases import CARDS, PHRASES, REST, deal, ending, put_back
from _app_scripts.queue_round.getting_warmer_tags import LABELS, NOT, broad_tags, deal_tags, sentence_parts
from _app_scripts.queue_round.party_game import ALL_IN_SECONDS, RECAP_SECONDS, REROLL, PartyGame


TITLE = "Getting Warmer"
MIN_PLAYERS = 2         # one Clue Giver and one guesser are enough
DECK_MINIMUM = 6        # anime a playlist needs: enough to offer a few at a time
CHOICES = 3             # anime the Clue Giver chooses from: one from each popularity group, as far as the deck allows
HAND = 3                # comparison phrases to choose a clue from (beside the tag cards)
GUESS_GAP = 1.0         # seconds a player waits between guesses
GIVER_GRACE = 6.0       # seconds the Clue Giver can be gone (a dropped connection) before their turn ends
EARLY = 0.3             # new phrases asked for this much before they're ready (the page's clock is a little off) are fine
REVEAL_AT = 1.3         # seconds into the result the secret anime turns over: who got it comes first
HINT_BLANKS = 30        # seconds left when the title shows as blanks...
HINT_LETTER = 10        # ...and when its first letter fills in
NEW_PHRASES = "phrases"     # the choice that asks for new phrases
TIERS = ("Easy", "Medium", "Hard")
SAMPLE_PHRASE = 28       # the longest comparison the lobby's sample clue uses


@dataclass(frozen=True)
class Settings:
    pick: int = 20          # seconds for the Clue Giver to choose an anime
    prepare: int = 90       # seconds to construct the first clue before guessing opens
    guess: int = 120        # seconds of clues and guesses
    result: int = 8         # seconds on the answer, with its theme
    fresh: int = 15         # seconds without a clue before the Clue Giver can ask for new phrases
    reroll: bool = True     # the Clue Giver can swap all three anime for new ones, once a round
    hints: bool = True      # the title as blanks with HINT_BLANKS seconds left, its first letter with HINT_LETTER
    rounds: int = 0         # the game ends after this many rounds (one Clue Giver each); 0 for no limit
    target: int = 0         # ...or once someone reaches this score; 0 for none
    tiebreak: bool = False  # a tie for the lead at the end plays on until someone's ahead
    solver: int = 3         # a right guess in the first band (the guessing time over this), to the guesser and the
                            # Clue Giver alike; one less in each band after, never below 1, and 1 once the hints show
    solver_medium: int = 1  # more for the guesser if it's a medium anime...
    solver_hard: int = 2    # ...or a hard one
    medium: int = 3         # more for the Clue Giver if it's a medium anime...
    hard: int = 5           # ...or a hard one
    helper: int = 1         # whoever had the most guesses used in clues (everyone tied), if it's guessed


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
    tags: tuple = ()        # ((AniList tag or genre, rank), ...) it counts for (getting_warmer_tags)
    near: frozenset = frozenset()   # every worded tag and genre it has at any rank


@dataclass(frozen=True)
class Reference:
    """An anime that's up for comparison: a wrong guess."""
    id: str
    title: str
    cover: str
    keys: frozenset         # its franchise, so the same show isn't put up twice
    owner: str | None       # who guessed it first


@dataclass(frozen=True)
class Clue:
    """A comparison (a phrase and a guessed anime), or a tag sentence, said or turned round."""
    phrase: str | None = None
    reference: Reference | None = None
    tag: str | None = None
    negative: bool = False


def band_text(seconds):
    """Seconds for the rules: whole if they are, else to a tenth."""
    return int(seconds) if float(seconds).is_integer() else round(seconds, 1)


def hint_text(title, letters):
    """The title with its letters and digits as blanks, but for the ones at the given places."""
    return "".join(char if not char.isalnum() or index in letters else "_" for index, char in enumerate(title))


class Game(PartyGame):
    DROP_IN_PHASES = ("pick", "prepare", "guess")
    DROP_IN_ACTION_PHASES = ("guess",)
    ACTION_PHASES = ("pick", "prepare", "guess")     # the host can add time to these
    MIN_PLAYERS = MIN_PLAYERS
    ROUND_PHASES = ("waiting", "pick", "prepare", "guess")
    OPENING_PHASES = ("pick",)
    TURN_ROLE = ("pick", "giver", "Clue Giver")
    TEAM_RULES = True       # teams: only the Clue Giver's team guesses

    def __init__(self, cards, settings, catalog, *, tags=None, rng=None, past=None):
        """tags: an anime's id -> ({tag: rank} it counts for, every tag it has at any rank), for guessed anime that
        aren't in the deck (getting_warmer_tags.anilist_tags)."""
        super().__init__(settings, rng=rng)
        self.catalog = catalog          # answer id -> Anime, or None (for guesses)
        self.cards = {card.id: card for card in cards}      # every anime in play, by id (themes and covers)
        deck = list(self.cards)
        self.rng.shuffle(deck)      # offered from the end: what the last games on this playlist used goes first in line
        self.deck = party_history.freshest_last(deck, str, past or {})
        self.dealt = set()          # franchises used this game, so they aren't offered again
        self.tags_of = tags or (lambda _anime_id: ({}, frozenset()))
        self.tag_cache = {card.id: (dict(card.tags), card.near) for card in cards}
        self.tag_counts = Counter(name for card in cards for name, _rank in card.tags)
        self.broad = broad_tags(self.tag_counts, len(cards))
        self.pile = list(CARDS)
        self.rng.shuffle(self.pile)     # phrase cards are dealt from the end
        self.giver = None
        self.round_players = []     # everyone dealt into this turn: the Clue Giver and the guessers
        self.given = set()          # who has given clues since everyone last had a go
        self.offers = []            # card ids the Clue Giver chooses from
        self.card = None            # the secret anime
        self._clear_turn()

    def _clear_turn(self):
        self.references = []        # the guesses that are up for comparison, in order
        self.hand = []              # comparison phrase ids the Clue Giver has...
        self.tag_cards = []         # ...and tag cards: [(card id, [tag names])]
        self.hand_at = 0.0          # when they were dealt (the game's clock)...
        self.hand_late = False      # ...and whether it was after half time
        self.clues = []             # [Clue] in order
        self.said = set()           # tags used in clues: they aren't offered again
        self.fresh_hands = 0        # times the Clue Giver asked for new phrases
        self.guesses = 0            # wrong guesses, repeats included
        self.last_guess = {}        # player -> when they last guessed
        self.last_wrong = {}        # player -> (title, whether it was up already): what their last guess came to
        self.hint_stage = 0         # 1: the title shows as blanks; 2: with its first letter
        self.winner = None          # who got it
        self.solved_in = None       # seconds it took
        self.solved_hinted = False  # whether the title hints were showing when it was got
        self.giver_gone = None      # when the Clue Giver went missing during their turn
        self.points = {}            # "solver" / "giver" -> what the right guess was worth to each
        self.results, self.scored, self.reveal_sent = {}, False, False
        self.samples = None         # the lobby's sample anime and clues (see rules_samples)

    def _round_limit(self):
        return self.settings.rounds

    def badge_name(self):
        """The Clue Giver, for the scoreboard's badge."""
        if self.phase in ("pick", "prepare", "guess", "result") and self.giver in self.seats:
            return self.seats[self.giver].name
        return None

    # ── turns ─────────────────────────────────────────────────────────────
    def _next_giver(self, eligible):
        """The next player round the table after the last Clue Giver who hasn't had a go since everyone last did."""
        if self.giver in self.rotation:
            index = self.rotation.index(self.giver) + 1
            order = self.rotation[index:] + self.rotation[:index]
        else:
            order = self.rotation
        return next((key for key in order if key in eligible and key not in self.given), None)

    def _offer(self, avoid=()):
        """Anime for the Clue Giver, easiest first: one from each popularity group (the nearest group, when one runs
        out), each the freshest on the pile from a franchise nobody's had yet this game. Offered ones go to the bottom
        of the pile. None from the franchises of avoid (card ids): a re-roll's old ones."""
        offers, taken = [], set()
        for card_id in avoid:
            taken |= self.cards[card_id].franchises
        for tier in range(CHOICES):
            card_id = self._freshest(tier, self.dealt | taken)
            if card_id is None:
                break
            offers.append(card_id)
            taken |= self.cards[card_id].franchises
        if len(offers) < CHOICES and self.dealt:       # nearly every franchise used: all back in
            self.dealt = set()
            return self._offer(avoid)
        self.deck = offers + [card_id for card_id in self.deck if card_id not in offers]
        return sorted(offers, key=lambda card_id: self.cards[card_id].tier)

    def _freshest(self, tier, blocked):
        """The card nearest the top of the pile in the popularity group nearest tier, from none of the blocked
        franchises."""
        best = None
        for card_id in reversed(self.deck):
            card = self.cards[card_id]
            if card.franchises & blocked:
                continue
            distance = abs(card.tier - tier)
            if best is None or distance < best[0]:
                best = (distance, card_id)
                if not distance:
                    break
        return best[1] if best else None

    def _start_turn(self, now):
        eligible = self._active()
        if len(eligible) < self.MIN_PLAYERS:
            return
        if self._limits_reached():
            self.finish(now)
            return
        giver = self._team_turn_player(eligible) if self.team_rules() else None
        if giver is None:
            giver = self._next_giver(eligible)
        if giver is None:       # everyone still here has had a go: round the table again
            self.given = set()
            giver = self._next_giver(eligible)
        self.giver = self._scheduled_turn_player = giver
        self._begin_team_turn(giver)
        self._deal_round_players(eligible)
        self.offers = self._offer()
        self.rerolled = False
        self.card = None
        self._clear_turn()
        self.turn += 1
        self._mark_played(eligible)
        self._set_phase("pick", now, setting="pick")

    def _turn_role_players(self):
        return self.round_players

    def _on_turn_assigned(self, previous):
        """A new Clue Giver: fresh anime to choose from (the old one saw these), and a re-roll of their own."""
        self.offers = self._offer()
        self.rerolled = False
        self.giver_gone = None

    def guessers(self):
        """Everyone dealt into the turn but the Clue Giver, in turn order (teams: the Clue Giver's team, unless the
        turn's open)."""
        return [key for key in self.round_players if key != self.giver and self.plays_this_turn(key)]

    def _choose(self, card, now):
        """The anime's chosen: the Clue Giver prepares the first clue in private."""
        self.card = card.id
        self.dealt |= card.franchises
        self.used_keys.append(card.id)
        self.status = ""
        self._set_phase("prepare", now, setting="prepare")
        self._deal_hand(now)

    def _keys_of(self, anime):
        """The franchise keys of an anime from the search: the deck knows of more for its own."""
        card = self.cards.get(anime.id)
        return frozenset({anime.id, anime.franchise}) | (card.franchises if card else frozenset())

    def _reference(self, anime, owner):
        """A public reference, with its theme and metadata available to the shared party session."""
        keys = self._keys_of(anime)
        if anime.id not in self.cards:
            self.cards[anime.id] = Card(anime.id, anime.title, anime.cover, anime.alt, keys, anime.tracks,
                                        anime.metadata_entry)
        return Reference(anime.id, anime.title, anime.cover, keys, owner)

    def _tags(self, anime_id):
        """({tag: rank} an anime counts for, every tag it has at any rank)."""
        if anime_id not in self.tag_cache:
            self.tag_cache[anime_id] = self.tags_of(anime_id) or ({}, frozenset())
        return self.tag_cache[anime_id]

    def _late(self, clock):
        """Whether half the guessing time has gone: the rarer tags come up from then on."""
        return self.phase == "guess" and clock - self.clock_start >= self.settings.guess / 2

    def _deal_hand(self, clock, phrases=True):
        """New tag cards, and new comparison phrases too unless phrases is False."""
        if phrases:
            resting = {PHRASES[clue.phrase].card for clue in self.clues[-REST:] if clue.phrase}
            up = {reference.id for reference in self.references}
            self.hand = deal(self.pile, HAND, resting, lambda name: not up or not up <= self._used_with(name),
                             self.rng)
            put_back(self.pile, [PHRASES[name].card for name in self.hand], self.rng)
        answer, near = self._tags(self.card)
        guessed = [self._tags(reference.id)[0] for reference in self.references]
        late = self._late(clock)
        self.tag_cards = deal_tags(answer, near, guessed, self.said, late, self.tag_counts, self.broad, self.rng)
        self.hand_at, self.hand_late = clock, late
        self.deal += 1          # a phrase from the hand before doesn't land

    def _used_with(self, name):
        return {clue.reference.id for clue in self.clues if clue.phrase == name}

    def _name(self, key):
        return self.seats[key].name if key in self.seats else "The Clue Giver"

    def _played(self):
        """Whether the round under way got going: a clue given, and a guess made."""
        return bool(self.clues) and self.guesses > 0

    def _giver_left(self, now):
        """The Clue Giver sat out or dropped: someone else picks, or the round ends where it is."""
        if self.phase == "guess" and self._played():
            self.status = "The Clue Giver left, so the round ended early."
            self._show_answer(now)
        else:
            self._skip_turn(now, "Round skipped: the Clue Giver left.")

    def _on_sit_out(self, key, now):
        if key == self.giver and self.phase in ("pick", "prepare", "guess"):
            self._giver_left(now)
            return True
        return False

    def _hurry(self, now):
        """Cut the clock short if nobody's left to guess."""
        if self.paused or self.phase != "guess" or self._active().intersection(self.guessers()):
            return
        end = now + ALL_IN_SECONDS
        if self.deadline is None or self.deadline > end:
            self.deadline = end
            self._touch()

    def pause(self, now):
        if self.paused and self.phase != "finished":
            self.hand_at += now - self.pause_time       # the wait for new phrases stood still too
        super().pause(now)

    def tick(self, now):
        if self.phase in ("pick", "prepare", "guess") and not self.paused:
            if self.giver in self._active():
                self.giver_gone = None
            elif self.giver_gone is None:
                self.giver_gone = now
            elif now - self.giver_gone >= GIVER_GRACE:
                self._giver_left(now)
                return
        self._update_hint(now)
        super().tick(now)
        if self.phase == "result" and not self.reveal_sent and self._answer_shown(now):
            self.reveal_sent = True
            self._touch()         # publish the card to the web exactly when it turns over on screen

    def _update_hint(self, now):
        """The title as blanks once HINT_BLANKS seconds are left, its first letter at HINT_LETTER. A hint never goes
        away again, even if the host adds time."""
        if self.phase != "guess" or not self.settings.hints or self.deadline is None or self.card is None:
            return
        left = self.deadline - self._clock(now)
        stage = 2 if left <= HINT_LETTER else 1 if left <= HINT_BLANKS else 0
        if stage > self.hint_stage:
            self.hint_stage = stage
            self._touch()

    def hint(self):
        """The title as blanks (its first letter in, near the end), once the hints are on; None before."""
        if self.phase != "guess" or not self.hint_stage or self.card is None:
            return None
        title = self.cards[self.card].title
        first = next((index for index, char in enumerate(title) if char.isalnum()), None)
        return hint_text(title, {first} if self.hint_stage >= 2 else set())

    # ── actions ───────────────────────────────────────────────────────────
    def submit(self, key, event, now):
        # Pausing only stops the clock: clues and guesses still land.
        if event.get("game") != self.id or event.get("turn") != self.turn or event.get("phase") != self.phase:
            return False
        if self.deadline is not None and self._clock(now) >= self.deadline:
            return False
        if self.phase == "pick":
            return self._submit_pick(key, event, now)
        if self.phase in ("prepare", "guess"):
            if key != self.giver:
                return self.phase == "guess" and self._guess(key, event.get("card"), now)
            if key not in self._active() or self._stale_deal(event):
                return False
            if event.get("choice") == NEW_PHRASES:
                return self._new_phrases(now)
            if "tag" in event:
                return self._tag_clue(event.get("question"), event.get("tag"), now)
            return self._clue(event.get("question"), event.get("card"), now)
        return False

    def _submit_pick(self, key, event, now):
        if key != self.giver or key not in self._active():
            return False
        if event.get("role_revision", self.role_revision) != self.role_revision or self._stale_deal(event):
            return False
        choice = event.get("choice")
        if choice == REROLL:
            return self._can_reroll() and self._reroll(now, self._offer(self.offers))
        if choice not in [str(index) for index in range(len(self.offers))]:
            return False
        self._choose(self.cards[self.offers[int(choice)]], self._clock(now))
        return True

    def _clue(self, name, reference_id, now):
        """The Clue Giver compares the secret with a guess that's up, using a phrase they hold."""
        reference = next((one for one in self.references if one.id == reference_id), None)
        if name not in self.hand or reference is None or reference_id in self._used_with(name):
            return False
        self.clues.append(Clue(phrase=name, reference=reference))
        self._given(now, phrases=True)
        return True

    def _tag_clue(self, card_id, name, now):
        """The Clue Giver says a tag sentence from one of their tag cards (turned round, from the NOT card)."""
        options = dict(self.tag_cards).get(card_id)
        if not options or name not in options:
            return False
        self.clues.append(Clue(tag=name, negative=card_id == NOT))
        self.said.add(name)
        self._given(now, phrases=False)
        return True

    def _given(self, now, phrases):
        """A clue's in: a new hand (tag cards always, phrases after a comparison); the first one opens guessing."""
        clock = self._clock(now)
        if self.phase == "prepare":
            self._set_phase("guess", clock, setting="guess")
        else:
            self._touch()
        self._deal_hand(clock, phrases)

    def fresh_in(self, now):
        """Seconds until the Clue Giver can ask for new phrases: none once half time has passed since they were
        dealt, so the rarer tags are a tap away."""
        clock = self._clock(now)
        if self._late(clock) and not self.hand_late:
            return 0.0
        return max(0.0, self.hand_at + self.settings.fresh - clock)

    def _new_phrases(self, now):
        if self.fresh_in(now) > EARLY:
            return False
        self.fresh_hands += 1
        self._deal_hand(self._clock(now))
        self._touch()
        return True

    def _guess(self, key, answer_id, now):
        if key not in self.guessers() or key not in self._active():
            return False
        if now - self.last_guess.get(key, -GUESS_GAP) < GUESS_GAP:
            return False
        anime = self.catalog.get(answer_id)
        if anime is None:
            return False
        self.last_guess[key] = now
        self.seats[key].played = True
        secret = self.cards[self.card]
        if anime.id == secret.id or anime.franchise in secret.franchises:
            self.winner = key
            self.solved_in = round(self._clock(now) - self.clock_start, 1)
            self._update_hint(now)
            self.solved_hinted = self.hint_stage > 0
            self._show_answer(self._clock(now))
            return True
        self.guesses += 1
        keys = self._keys_of(anime)
        there = next((one for one in self.references if one.keys & keys), None)
        if there is None:
            self.references.append(self._reference(anime, key))
            self.last_wrong[key] = (anime.title, False)
        else:
            self.last_wrong[key] = (there.title, True)
        self._touch()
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
        elif self.phase == "pick":          # nothing chosen in time: the turn is skipped
            self.given.add(self.giver)      # ...till everyone else has had theirs
            self._skip_turn(now, f"Round skipped: {self._name(self.giver)} didn’t choose an anime." if self.offers
                            else "Round skipped: no anime left to offer.")
        elif self.phase == "prepare" or (self.phase == "guess" and not self.clues):
            self.given.add(self.giver)
            self._skip_turn(now, f"Round skipped: {self._name(self.giver)} didn’t give a clue.")
        elif self.phase == "guess" and not self.guesses:
            self.given.add(self.giver)
            self._skip_turn(now, "Round skipped: nobody guessed.")
        elif self.phase == "guess":
            self._show_answer(now)
        elif self.phase == "result":
            self._set_phase("recap", now, RECAP_SECONDS)
        elif self.phase == "recap":
            if self._limits_reached():
                self.finish(now)
            else:
                self._next_turn(now)

    def _show_answer(self, now):
        self._score()
        self._set_phase("result", now, setting="result")

    def _answer_shown(self, now):
        return self.scored and (self.phase in ("recap", "finished") or (
            self.phase == "result" and self._clock(now) - self.clock_start >= REVEAL_AT))

    # ── scoring ───────────────────────────────────────────────────────────
    def solver_bonus(self, tier):
        """The guesser's extra for an anime of that popularity group."""
        return (0, self.settings.solver_medium, self.settings.solver_hard)[tier]

    def giver_bonus(self, tier):
        """The Clue Giver's extra for an anime of that popularity group."""
        return (0, self.settings.medium, self.settings.hard)[tier]

    def band(self):
        """Seconds a right guess holds its points for, one less after each: the guessing time cut into one band
        per point, so the last band ends with the clock (time the host adds stays at the lowest)."""
        return self.settings.guess / max(1, self.settings.solver)

    def time_points(self, seconds, hinted=False):
        """What a right guess this many seconds in is worth before the difficulty: full in the first band, one less
        in each band after, never below 1 (unless the setting is 0), and only 1 once the title hints show."""
        top = self.settings.solver
        lowest = min(1, top)
        if hinted:
            return lowest
        return max(lowest, top - int(seconds // self.band()))

    def used(self):
        """How many of each player's guesses have been in a clue, each counted once."""
        return Counter(reference.owner for reference in
                       {clue.reference.id: clue.reference for clue in self.clues if clue.reference}.values()
                       if reference.owner is not None)

    def helpers(self):
        """Whoever had the most guesses used, everyone tied, in turn order, once someone has got it."""
        if self.winner is None:
            return []
        used = self.used()
        most = max(used.values(), default=0)
        return [key for key in self.rotation if most and used[key] == most]

    def _score(self):
        if self.scored or self.card is None:
            return
        results = Counter()
        if self.winner is not None:
            tier, base = self.cards[self.card].tier, self.time_points(self.solved_in, self.solved_hinted)
            self.points = {"solver": base + self.solver_bonus(tier), "giver": base + self.giver_bonus(tier)}
            results[self.winner] += self.points["solver"]
            results[self.giver] += self.points["giver"]
        for key in self.helpers():
            results[key] += self.settings.helper
        self.results = {key: points for key, points in results.items() if points}
        for key, points in self.results.items():
            if key in self.seats:
                self._give(key, points)
        self.scored = True
        self.rounds += 1
        self.given.add(self.giver)

    def finish(self, now):
        if self.phase == "finished":
            return
        self.paused = False
        self.pause_time = None
        self._set_phase("finished", now)

    # ── what everyone sees ────────────────────────────────────────────────
    def phase_status(self):
        """Return (names asked to act, names who have) for the scoreboard's ? and check marks."""
        if self.phase in ("pick", "prepare"):
            return ({self.seats[self.giver].name} if self.giver in self.seats else set()), set()
        if self.phase != "guess":
            return set(), set()
        active = self._active()
        return {self.seats[key].name for key in self.guessers() if key in active}, set()

    def turn_record(self):
        """The turn for the session log, once it's been scored."""
        if not self.scored:
            return None
        name = {key: self.seats[key].name for key in self.seats}
        card = self.cards[self.card]
        return {
            "turn": self.rounds,
            # Nested on purpose: a top-level "filename" would count the turn as a played theme.
            "anime": {"title": card.title, "entry": card.metadata_entry},
            "difficulty": TIERS[card.tier],
            "giver": name.get(self.giver),
            "guessers": len(self._scoring_players(self.guessers(), self.last_guess)),
            "winner": name.get(self.winner),
            "seconds": self.solved_in,
            "guesses": self.guesses,
            "references": [{"title": one.title, "by": name.get(one.owner)} for one in self.references],
            "clues": [{"phrase": clue.phrase, "anime": clue.reference.title} if clue.phrase
                      else {"tag": clue.tag, "not": clue.negative} for clue in self.clues],
            "hints": self.hint_stage,
            "new_phrases": self.fresh_hands,
            "used": {name[key]: count for key, count in self.used().items()},
            "points": {name[key]: points for key, points in self.results.items()},
        }

    def rules_samples(self):
        """For the lobby's pictures, picked once: three anime to choose from (easy, medium, hard), the easy one as
        the answer with a clue from its strongest tag, and a well-known guess with a comparison clue about it."""
        if self.samples is None:
            rng = random.Random()
            cards = list(self.cards.values())
            self.samples = {}
            if len(cards) >= 4:
                offers = []
                for tier in range(len(TIERS)):
                    group = [card for card in cards if card.tier == tier and card not in offers]
                    tagged = [card for card in group if card.tags]
                    offers.append(rng.choice(tagged or group or [card for card in cards if card not in offers]))
                answer = offers[0]
                guess = rng.choice([card for card in cards if card not in offers and card.tier == 0]
                                   or [card for card in cards if card not in offers])
                phrase = rng.choice(sorted(name for name, phrase in PHRASES.items()
                                           if phrase.kind in ("like", "general") and len(phrase.text) <= SAMPLE_PHRASE))
                tag = max(answer.tags, key=lambda pair: pair[1])[0] if answer.tags else None
                stem, words, after = sentence_parts(tag) if tag else ("It's", "a fan favourite", "")
                self.samples = {
                    "offers": [self.card_view(card.id) for card in offers],
                    "answer": {"id": answer.id, "title": answer.title, "cover": answer.cover},
                    "guess": {"id": guess.id, "title": guess.title, "cover": guess.cover},
                    "tag": {"text": stem, "title": words, "after": after, "end": "."},
                    "compare": {"text": PHRASES[phrase].text, "title": guess.title, "after": "",
                                "end": ending(guess.title)}}
        return self.samples

    def card_view(self, card_id):
        card = self.cards[card_id]
        return {"id": card.id, "title": card.title, "alt": card.alt, "cover": card.cover,
                "difficulty": TIERS[card.tier], "bonus": self.giver_bonus(card.tier)}

    @staticmethod
    def clue_view(clue):
        """A clue to show: the words before the highlighted part, the highlighted part (an anime's title, or a tag's
        words), the words after it, and its full stop; a comparison has its anime's cover too."""
        if clue.phrase:
            title = clue.reference.title
            return {"text": PHRASES[clue.phrase].text, "title": title, "after": "", "end": ending(title),
                    "cover": clue.reference.cover}
        stem, words, after = sentence_parts(clue.tag, clue.negative)
        return {"text": stem, "title": words, "after": after, "end": ".", "cover": None}

    def _references_view(self, name, full):
        """The guesses, in order. Guessers' pages get it with every guess and clue, so theirs leaves out the covers
        and ids (party games go light on the tunnel); the Clue Giver's and the screen's have everything. It only ever
        grows at its end."""
        used = Counter(clue.reference.id for clue in self.clues if clue.reference)
        rows = []
        for reference in self.references:
            row = {"title": reference.title, "by": name.get(reference.owner), "used": used[reference.id]}
            rows.append({**row, "id": reference.id, "cover": reference.cover} if full else row)
        return rows

    def _hand_view(self):
        return {"hand": [{"id": phrase, "text": PHRASES[phrase].text, "used_with": sorted(self._used_with(phrase))}
                         for phrase in self.hand],
                "tags": [{"id": card_id, "label": LABELS[card_id],
                          "options": [dict(zip(("stem", "words", "after"), sentence_parts(tag, card_id == NOT)),
                                           id=tag) for tag in tags]}
                         for card_id, tags in self.tag_cards if tags]}

    def view(self, now, key=None, host=False):
        active = self._active()
        name = {player: seat.name for player, seat in self.seats.items()}
        phase = self.phase
        playing = phase in ("pick", "prepare", "guess", "result", "recap")
        answered = phase in ("result", "recap") or (phase == "finished" and self.scored)
        giver = key is not None and key == self.giver
        giving = giver and phase in ("prepare", "guess") and key in active
        up = phase in ("guess", "result") or (phase == "prepare" and giver)
        used = self.used() if answered else Counter()
        helpers = self.helpers() if answered else []
        # On the screen (and for the theme and the info popup) the answer turns over after who got it.
        shown = self._answer_shown(now)
        compared = next((clue.reference for clue in reversed(self.clues) if clue.reference), None)
        reference = compared if phase in ("guess", "result") and not shown else None
        wrong = self.last_wrong.get(key) if phase == "guess" else None
        chosen = self.card is not None and phase in ("prepare", "guess", "result", "recap")
        return {
            **self._base_view(now, key),
            "giver": name.get(self.giver) if playing else None,
            "role": ("giver" if giver else "guesser" if key in self.guessers()
                     else "watcher" if key in self.round_players else None) if playing else None,
            "offers": [self.card_view(card_id) for card_id in self.offers] if giver and phase == "pick" else [],
            "can_pick": giver and phase == "pick" and key in active,
            "can_reroll": giver and phase == "pick" and key in active and self._can_reroll(),
            "deal": self.deal,
            "reroll": self.settings.reroll,
            "can_clue": giving,
            "target": self.card_view(self.card) if self.card and giving else None,
            **(self._hand_view() if giving else {"hand": [], "tags": []}),
            "fresh_in": round(self.fresh_in(now), 1) if giving else None,
            "fresh_seconds": self.settings.fresh,
            "difficulty": TIERS[self.cards[self.card].tier] if chosen else None,
            "hint": self.hint(),
            "hints": self.settings.hints,
            "card": self.card_view(self.card) if self.card and answered and (shown or key is None) else None,
            "references": self._references_view(name, full=key is None or giver) if up else [],
            "clues": [self.clue_view(clue) for clue in self.clues] if up else [],
            "own_wrong": {"title": wrong[0], "repeat": wrong[1]} if wrong else None,
            "winner": name.get(self.winner) if answered else None,
            "seconds": self.solved_in if answered else None,
            "points": dict(self.points) if answered else {},
            "helpers": [{"name": name[player], "used": used[player]} for player in helpers],
            "awards": [{"name": name[player], "points": points} for player, points in self.results.items()]
            if answered else [],
            "answer_revealed": shown,
            "playing": self.card if shown else reference.id if reference else None,
            "scoring": {"solver": self.settings.solver, "band": band_text(self.band()),
                        "hint_floor": self.settings.hints and self.settings.solver > 1,
                        "solver_bonus": [self.solver_bonus(tier) for tier in range(len(TIERS))],
                        "giver_bonus": [self.giver_bonus(tier) for tier in range(len(TIERS))],
                        "helper": self.settings.helper},
            "guess_seconds": self.settings.guess,
            "can_guess": phase == "guess" and key in self.guessers() and key in active,
            "last_turn": phase == "recap" and self._limits_reached(),
            "rules_samples": self.rules_samples() if key is None and phase == "lobby" else None,
            "seats": [{"name": self.seats[player].name} for player in self.rotation
                      if player in active and phase == "lobby"],
            "standings": self._standings_view(key, Counter(self.results) if phase in ("result", "recap") else None),
        }

    def player_view(self, now, key, host=False):
        view = self.view(now, key, host=host)
        if self.phase == "result" and not view["answer_revealed"]:
            view.update(card=None, helpers=[], awards=[], points={})
        return view

