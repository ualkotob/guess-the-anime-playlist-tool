"""Rules for Getting Warmer: one player (the Clue Giver, in turn) secretly chooses an anime, and everyone else guesses
at once, out loud: wrong guesses go up for all to see. The Clue Giver's only clues compare the secret with an anime
already up there ("It has more action than K-On!"), so every wrong guess gives them something to work with.

They choose one of three of the playlist's anime, one from each popularity group; a harder one is worth more to them
if it's guessed. Choosing one nobody can get is their own risk: there are no other hints. Once a round (a setting)
they can re-roll all three. A well-known anime is available during preparation. Guessing starts when the first
comparison is submitted, and the full guessing clock begins then.

A clue is one of six phrases dealt at random (getting_warmer_phrases) and any guess so far. Every clue deals six new
phrases, including a broad comparison when available. Specific phrases are used once a round at most, while general
phrases can be used again with a different reference. If nothing useful comes up, the Clue Giver can ask for new ones
once they've gone a while without a clue. The game never checks whether a clue is true: that's theirs to get right.

The first right guess ends the round (any anime of the franchise counts). Whoever made it scores, the Clue Giver
scores by the difficulty, and so does whoever's guesses were used in clues the most (counted once each), even if
nobody gets it. A round nobody plays is skipped, uncounted: no anime chosen, no clue given, or no guess made.
"""

from collections import Counter
from dataclasses import dataclass

from _app_scripts.queue_round import party_history
from _app_scripts.queue_round.getting_warmer_phrases import PHRASES, deal, ending, put_back
from _app_scripts.queue_round.party_game import ALL_IN_SECONDS, RECAP_SECONDS, REROLL, PartyGame


TITLE = "Getting Warmer"
MIN_PLAYERS = 2         # one Clue Giver and one guesser are enough
DECK_MINIMUM = 6        # anime a playlist needs: enough to offer a few at a time
CHOICES = 3             # anime the Clue Giver chooses from: one from each popularity group, as far as the deck allows
HAND = 6                # phrases to choose a clue from
GUESS_GAP = 1.0         # seconds a player waits between guesses
GIVER_GRACE = 6.0       # seconds the Clue Giver can be gone (a dropped connection) before their turn ends
EARLY = 0.3             # new phrases asked for this much before they're ready (the page's clock is a little off) are fine
REVEAL_AT = 1.3         # seconds into the result the secret anime turns over: who got it comes first
NEW_PHRASES = "phrases"     # the choice that asks for new phrases
TIERS = ("Easy", "Medium", "Hard")


@dataclass(frozen=True)
class Settings:
    pick: int = 20          # seconds for the Clue Giver to choose an anime
    prepare: int = 20       # seconds to construct the first clue before guessing opens
    guess: int = 90         # seconds of clues and guesses
    result: int = 8         # seconds on the answer, with its theme
    fresh: int = 15         # seconds without a clue before the Clue Giver can ask for new phrases
    reroll: bool = True     # the Clue Giver can swap all three anime for new ones, once a round
    rounds: int = 0         # the game ends after this many rounds (one Clue Giver each); 0 for no limit
    target: int = 0         # ...or once someone reaches this score; 0 for none
    tiebreak: bool = False  # a tie for the lead at the end plays on until someone's ahead
    solver: int = 2         # the first right guess, whatever the difficulty
    easy: int = 2           # the Clue Giver, if it's guessed: an easy anime...
    medium: int = 3
    hard: int = 4
    helper: int = 1         # whoever had the most guesses used in clues (everyone tied)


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


@dataclass(frozen=True)
class Reference:
    """An anime that's up for comparison: a wrong guess, or the one the round starts with."""
    id: str
    title: str
    cover: str
    keys: frozenset         # its franchise, so the same show isn't put up twice
    owner: str | None       # who guessed it first; None for the starting one


class Game(PartyGame):
    DROP_IN_PHASES = ("pick", "prepare", "guess")
    DROP_IN_ACTION_PHASES = ("guess",)
    ACTION_PHASES = ("pick", "prepare", "guess")     # the host can add time to these
    MIN_PLAYERS = MIN_PLAYERS
    ROUND_PHASES = ("waiting", "pick", "prepare", "guess")
    OPENING_PHASES = ("pick",)
    TURN_ROLE = ("pick", "giver", "Clue Giver")

    def __init__(self, cards, settings, catalog, *, starters=(), rng=None, past=None):
        """starters: the ids of well-known anime (any the search knows) a round can start with."""
        super().__init__(settings, rng=rng)
        self.catalog = catalog          # answer id -> Anime, or None (for guesses)
        self.cards = {card.id: card for card in cards}      # every anime in play, by id (themes and covers)
        deck = list(self.cards)
        self.rng.shuffle(deck)      # offered from the end: what the last games on this playlist used goes first in line
        self.deck = party_history.freshest_last(deck, str, past or {})
        self.dealt = set()          # franchises used this game, so they aren't offered again
        self.starters = list(starters) or list(self.cards)
        self.rng.shuffle(self.starters)
        self.pile = list(PHRASES)
        self.rng.shuffle(self.pile)     # phrases are dealt from the end
        self.giver = None
        self.round_players = []     # everyone dealt into this turn: the Clue Giver and the guessers
        self.given = set()          # who has given clues since everyone last had a go
        self.offers = []            # card ids the Clue Giver chooses from
        self.card = None            # the secret anime
        self._clear_turn()

    def _clear_turn(self):
        self.references = []        # what's up for comparison, in order
        self.hand = []              # phrase ids the Clue Giver has
        self.hand_at = 0.0          # when they were dealt (the game's clock)
        self.clues = []             # [(phrase id, reference)] in order
        self.fresh_hands = 0        # times the Clue Giver asked for new phrases
        self.guesses = 0            # wrong guesses, repeats included
        self.last_guess = {}        # player -> when they last guessed
        self.last_wrong = {}        # player -> (title, whether it was up already): what their last guess came to
        self.winner = None          # who got it
        self.solved_in = None       # seconds it took
        self.giver_gone = None      # when the Clue Giver went missing during their turn
        self.results, self.scored, self.reveal_sent = {}, False, False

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
        giver = self._next_giver(eligible)
        if giver is None:       # everyone still here has had a go: round the table again
            self.given = set()
            giver = self._next_giver(eligible)
        self.giver = self._scheduled_turn_player = giver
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
        """Everyone dealt into the turn but the Clue Giver, in turn order."""
        return [key for key in self.round_players if key != self.giver]

    def _choose(self, card, now):
        """The anime's chosen: the Clue Giver prepares the first comparison in private."""
        self.card = card.id
        self.dealt |= card.franchises
        self.used_keys.append(card.id)
        self.references = [reference for reference in [self._starter(card)] if reference]
        self._deal_hand(now)
        self.status = ""
        if not self.references:
            self.given.add(self.giver)
            self._skip_turn(now, "Round skipped: no reference anime available.")
            return
        self._set_phase("prepare", now, setting="prepare")

    def _starter(self, secret):
        """A well-known anime from another franchise than the secret, one the game hasn't started with lately."""
        for pool in (self.starters, self.deck):
            for card_id in reversed(pool):
                anime = self.catalog.get(card_id)
                if anime is None or self._keys_of(anime) & (secret.franchises | {secret.id}):
                    continue
                if pool is self.starters:
                    self.starters.remove(card_id)
                    self.starters.insert(0, card_id)
                return self._reference(anime, None)
        return None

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

    def _deal_hand(self, now):
        used = {name for name, _reference in self.clues if PHRASES[name].category != "general"}
        references = {reference.id for reference in self.references}
        for name in PHRASES:
            if PHRASES[name].category == "general" and references <= self._used_with(name):
                used.add(name)
        self.hand = deal(self.pile, HAND, used)
        put_back(self.pile, self.hand, self.rng)
        self.hand_at = now
        self.deal += 1          # a phrase from the hand before doesn't land

    def _used_with(self, name):
        return {reference.id for phrase, reference in self.clues if phrase == name}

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
        super().tick(now)
        if self.phase == "result" and not self.reveal_sent and self._answer_shown(now):
            self.reveal_sent = True
            self._touch()         # publish the card to the web exactly when it turns over on screen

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
        """The Clue Giver compares the secret with something that's up, using a phrase they hold."""
        reference = next((one for one in self.references if one.id == reference_id), None)
        if name not in self.hand or reference is None or reference_id in self._used_with(name):
            return False
        self.clues.append((name, reference))
        self._deal_hand(self._clock(now))
        if self.phase == "prepare":
            self._set_phase("guess", self._clock(now), setting="guess")
        else:
            self._touch()
        return True

    def fresh_in(self, now):
        """Seconds until the Clue Giver can ask for new phrases."""
        return max(0.0, self.hand_at + self.settings.fresh - self._clock(now))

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
            self._show_answer(self._clock(now))
            return True
        self.guesses += 1
        keys = self._keys_of(anime)
        there = next((one for one in self.references if one.keys & keys), None)
        self.last_wrong[key] = (there.title if there else anime.title, there is not None)
        if there is None:
            self.references.append(self._reference(anime, key))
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
    def reward(self, tier):
        """What an anime of that popularity group is worth to the Clue Giver, if it's guessed."""
        return (self.settings.easy, self.settings.medium, self.settings.hard)[tier]

    def used(self):
        """How many of each player's guesses have been in a clue, each counted once."""
        return Counter(reference.owner for reference in {one.id: one for _name, one in self.clues}.values()
                       if reference.owner is not None)

    def helpers(self):
        """Whoever had the most guesses used, everyone tied, in turn order."""
        used = self.used()
        most = max(used.values(), default=0)
        return [key for key in self.rotation if most and used[key] == most]

    def _score(self):
        if self.scored or self.card is None:
            return
        results = Counter()
        if self.winner is not None:
            results[self.winner] += self.settings.solver
            results[self.giver] += self.reward(self.cards[self.card].tier)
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
        if self.phase == "guess" and self.helpers():    # points already earned still count
            self._score()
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
            "clues": [{"phrase": phrase, "anime": one.title} for phrase, one in self.clues],
            "new_phrases": self.fresh_hands,
            "used": {name[key]: count for key, count in self.used().items()},
            "points": {name[key]: points for key, points in self.results.items()},
        }

    def card_view(self, card_id):
        card = self.cards[card_id]
        return {"id": card.id, "title": card.title, "alt": card.alt, "cover": card.cover,
                "difficulty": TIERS[card.tier], "points": self.reward(card.tier)}

    def _references_view(self, name, full):
        """What's up, in order. Guessers' pages get it with every guess and clue, so theirs leaves out the covers and
        ids (party games go light on the tunnel); the Clue Giver's and the screen's have everything."""
        used = Counter(reference.id for _phrase, reference in self.clues)
        rows = []
        for reference in self.references:
            row = {"title": reference.title, "by": name.get(reference.owner), "used": used[reference.id]}
            rows.append({**row, "id": reference.id, "cover": reference.cover} if full else row)
        return rows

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
        reference = self.clues[-1][1] if self.clues and phase in ("guess", "result") and not shown else None
        wrong = self.last_wrong.get(key) if phase == "guess" else None
        return {
            **self._base_view(now, key),
            "giver": name.get(self.giver) if playing else None,
            "role": ("giver" if giver else "guesser" if key in self.guessers() else None) if playing else None,
            "offers": [self.card_view(card_id) for card_id in self.offers] if giver and phase == "pick" else [],
            "can_pick": giver and phase == "pick" and key in active,
            "can_reroll": giver and phase == "pick" and key in active and self._can_reroll(),
            "deal": self.deal,
            "reroll": self.settings.reroll,
            "can_clue": giving,
            "can_guess": phase == "guess" and key in self.guessers() and key in active,
            "target": self.card_view(self.card) if self.card and giving else None,
            "hand": [{"id": phrase, "text": PHRASES[phrase].text, "used_with": sorted(self._used_with(phrase))}
                     for phrase in self.hand] if giving else [],
            "fresh_in": round(self.fresh_in(now), 1) if giving else None,
            "fresh_seconds": self.settings.fresh,
            "card": self.card_view(self.card) if self.card and answered and (shown or key is None) else None,
            "references": self._references_view(name, full=key is None or giver) if up else [],
            "clues": [{"text": PHRASES[phrase].text, "title": one.title, "cover": one.cover, "end": ending(one.title)}
                      for phrase, one in self.clues] if up else [],
            "own_wrong": {"title": wrong[0], "repeat": wrong[1]} if wrong else None,
            "winner": name.get(self.winner) if answered else None,
            "helpers": [{"name": name[player], "used": used[player]} for player in helpers],
            "awards": [{"name": name[player], "points": points} for player, points in self.results.items()]
            if answered else [],
            "answer_revealed": shown,
            "playing": self.card if shown else reference.id if reference else None,
            "scoring": {"solver": self.settings.solver, "giver": [self.reward(tier) for tier in range(len(TIERS))],
                        "helper": self.settings.helper},
            "guess_seconds": self.settings.guess,
            "last_turn": phase == "recap" and self._limits_reached(),
            "seats": [{"name": self.seats[player].name} for player in self.rotation
                      if player in active and phase == "lobby"],
            "standings": self._standings_view(key, Counter(self.results) if phase in ("result", "recap") else None),
        }

    def player_view(self, now, key, host=False):
        view = self.view(now, key, host=host)
        if self.phase == "result" and not view["answer_revealed"]:
            view.update(card=None, helpers=[], awards=[])
        return view
