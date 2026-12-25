"""Rules for Abridged: the players draft one shared deck of anime, then play it through three times, the clues getting
shorter each time: Describe (say anything but a word of the title), One word, then Sketch (draw it on the player page,
saying nothing). One player gives clues at a time; everyone else races to guess each card in the anime search.

The draft: each player is dealt a hand three times the size of what they keep, a third from each popularity group, and
keeps deck ÷ players of it (2 to 5). Picks can change until time's up; anyone short gets theirs filled in at random.

A turn: a short countdown first, so the clue giver isn't caught out, then the turn's time (longer in Sketch); cards
come up one at a time on their page. The first right guess gets the card (any anime from its franchise counts) and the
next one comes up at once. Skip puts the card back into the stage's pile; it opens a few seconds into the turn (and
into a new stage), and each skip makes the next wait longer, so it can't be used to look through the deck. A guess
naming the card skipped a moment ago still gets it (it was still in hand). A wrong guess locks the guesser out for a
while (a right one too, if the host sets a wait). With close calls on (a setting, not in team play), another right
guess within a few seconds of the first gets the card too, the answer hidden from everyone else till then, so a slow
connection or slow typing still scores; a guess sent before the turn moved on (time's up, a new stage) that lands just
after still counts as one. A guess naming a card got a moment ago (after that) just missed. When the pile runs out
mid-turn, the next stage is announced (the clock stopped) and the same clue giver carries on with the same share of a
turn they had left, topped up to a minimum. The game ends when the pile runs out in the Sketch stage.

Scoring: the clue giver +1 for each card got on their turn, the first right guesser +1 (and each close call +1).

The Sketch stage draws with the shared drawing (sketch_ink): a blank page for each card.
"""

import math
import random
import re
from collections import Counter
from dataclasses import dataclass

from _app_scripts.queue_round import party_history
from _app_scripts.queue_round.party_game import ALL_IN_SECONDS, PartyGame
from _app_scripts.queue_round.sketch_ink import Ink, clean_ops


TITLE = "Abridged"
MIN_PLAYERS = 3         # one clue giver and two guessers racing
STAGES = ("Describe", "One word", "Sketch")
SKETCH = 2              # the stage that draws
RULES = ("Say anything but a word of the title.", "Exactly one word for each card.",
         "Draw it on the player page. Say nothing.")
KEEP_LEAST, KEEP_MOST = 2, 5    # cards each player keeps from their hand
HAND_TIMES = 3          # a hand is this many times what its player keeps
TIERS = 3               # popularity groups a hand is dealt from, in equal shares
DECK_LEAST = 3          # cards a game needs to be worth playing
STAGE_SECONDS = 4.0     # the stage announcement, with the clock stopped
READY_SECONDS = 5.0     # the countdown before a turn: no card yet, and the turn's clock not started
SKIP_WAIT = 10.0        # seconds into a turn (or a new stage) before Skip works...
SKIP_STEP = 5.0         # ...and each skip this turn makes the next wait this much longer: 15, 20, 25...
SKIP_GRACE = 2.0        # a guess naming the card skipped this recently still gets it: it was still in hand
EARLY = 0.3             # a skip this much before it opens is fine (the page's clock is a little off)
CLOSE_CALL = 3.0        # seconds after the first right guess that another right one gets the card too (close calls)
LATE_GRACE = 2.0        # a guess naming a card got this recently (after any close-call window) just missed: no cooldown
GUESS_GAP = 0.5         # seconds between one player's guesses, at least
GIVER_GRACE = 6.0       # seconds the clue giver can be gone (a dropped connection) before their turn ends
FEED_SHOWN = 8          # guesses in the feed the screen and the player pages get

# Words of a title that don't give it away, so the synopsis keeps them.
STOP_WORDS = frozenset({"the", "and", "for", "with", "from", "season", "movie", "part", "final", "film", "series",
                        "special", "first", "second", "third", "1st", "2nd", "3rd", "4th", "5th", "you", "your",
                        "our", "its", "his", "her", "too", "are", "not", "but", "all", "out", "one", "two", "new"})
CREDIT = re.compile(r"\s*[\[(](?:Source|Written by)[^\])]*[\])]\s*", re.IGNORECASE)


@dataclass(frozen=True)
class Settings:
    deck: int = 20              # cards in the shared deck: the game's length
    draft: int = 60             # seconds to choose which cards to keep
    turn: int = 60              # seconds a clue giver has in Describe and One word...
    turn_sketch: int = 90       # ...and in Sketch, where drawing takes longer
    cooldown: int = 10          # seconds a wrong guess locks a guesser out...
    cooldown_right: int = 0     # ...and a right one (0 for none), so the fastest player doesn't take every card
    close_calls: int = 1        # right guesses within CLOSE_CALL of the first score too (not in team play)
    carry: int = 15             # seconds a clue giver has at least, carrying on into a new stage
    result: int = 8             # seconds on the turn's summary, with a theme


@dataclass(frozen=True)
class Card:
    id: str                 # "mal:<id>", like the answer search
    title: str
    cover: str
    alt: str = ""           # its Japanese title, if it's different
    franchises: frozenset = frozenset()     # the search's franchise keys a right guess can have
    tracks: tuple = ()
    metadata_entry: str | None = None
    tier: int = 0           # popularity group: 0 well known, 1 middling, 2 obscure
    english: str = ""       # its English title, if it's different (its words are blanked too)
    facts: str = ""         # year · TV/Movie · studios
    genres: str = ""        # for a card with no synopsis
    synopsis: str = ""      # credits stripped


# ── the clue card's synopsis ─────────────────────────────────────────────────
def clean_synopsis(text):
    """The synopsis without its source credit ("(Source: ...)", "[Written by MAL Rewrite]")."""
    text = CREDIT.sub("\n\n", str(text or "")).strip()
    return re.sub(r"\n{3,}", "\n\n", text)


def title_words(*titles):
    """The words of the titles a clue mustn't say (casefolded): 3 letters or more, but for a few common ones."""
    words = set()
    for title in titles:
        for word in re.findall(r"[^\W_]+", title or ""):
            if len(word) >= 3 and word.casefold() not in STOP_WORDS:
                words.add(word.casefold())
    return words


def segments(text, words):
    """The text as [text, blanked] pieces, each title word blanked (with a plural or possessive ending)."""
    if not words:
        return [[text, False]] if text else []
    pattern = re.compile(r"\b(" + "|".join(sorted(map(re.escape, words), key=len, reverse=True)) + r")(?:'s|’s|s|es)?\b",
                         re.IGNORECASE)
    pieces, last = [], 0
    for match in pattern.finditer(text):
        if match.start() > last:
            pieces.append([text[last:match.start()], False])
        pieces.append([match.group(0), True])
        last = match.end()
    if last < len(text):
        pieces.append([text[last:], False])
    return pieces


def keep_count(deck, players):
    """Cards each player keeps: the deck shared out, rounded, within KEEP_LEAST to KEEP_MOST."""
    return max(KEEP_LEAST, min(KEEP_MOST, math.floor(deck / max(1, players) + 0.5)))


class Game(Ink, PartyGame):
    ACTION_PHASES = ("draft", "turn")       # the host can add time to these
    MIN_PLAYERS = MIN_PLAYERS
    ROUND_PHASES = ("waiting", "ready", "turn", "stage")
    ROUND_NOUN = "turn"
    END_AFTER_NOUN = "turn"
    TEAM_RULES = True                       # teams: only the clue giver's team guesses

    def __init__(self, cards, settings, catalog, *, rng=None, past=None):
        super().__init__(settings, rng=rng)
        self.catalog = catalog          # answer id -> Anime, or None (for guesses)
        self.cards = {card.id: card for card in cards}
        pool = list(self.cards)
        self.rng.shuffle(pool)      # dealt from the end: what the last games on this playlist used goes first in line
        self.pool = party_history.freshest_last(pool, str, past or {})
        self.keep = 0
        self.hands = {}             # player -> card ids dealt to them
        self.kept = {}              # player -> card ids they're keeping, in the order kept
        self.deck = []              # the drafted cards
        self.stage = 0
        self.pile = []              # the stage's cards still to come up (the next one last)
        self.card = None            # the card in play
        self.page = 0               # a new one for each card: the Sketch stage starts a blank page
        self.giver = None
        self.got = []               # (card id, guesser, stage) this turn, in order
        self.turn_points = Counter()
        self.feed = []              # {"key", "kind": right/wrong/missed/skip, "card": (id, title) or None}
        self.recent = []            # (card id, when, index in got) got this turn: a close call, or just missed
        self.also = {}              # index in got -> the players whose close calls got that card too
        self.reveal_at = []         # when each open close-call window shuts, showing its answer (the game's clock)
        self.locked = {}            # player -> (when their cooldown ends, right/wrong)
        self.last_guess = {}        # player -> when they last guessed
        self.carry = 0              # the clue giver's time when a new stage starts mid-turn
        self.skips = 0              # skips this turn: each one makes the next wait longer
        self.skip_at = 0.0          # when Skip opens (the game's clock)
        self.skipped = None         # (card id, when, skip_at before it) the last skip: a guess just after still counts
        self.giver_gone = None      # when the clue giver went missing during their turn
        self.done = False           # the deck ran out in the last stage
        self.samples = None         # the lobby's sample anime (see rules_samples)
        self._init_ink()

    def badge_name(self):
        """The clue giver, for the scoreboard's badge."""
        if self.phase in ("ready", "turn", "stage") and self.giver in self.seats:
            return self.seats[self.giver].name
        return None

    def _name(self, key):
        return self.seats[key].name if key in self.seats else "The clue giver"

    # ── the draft ─────────────────────────────────────────────────────────
    def _deal(self, players):
        """Each player's hand: HAND_TIMES what they keep, in equal shares from each popularity group (the nearest
        group, when one runs out), one anime per franchise across all hands, freshest first. Cards with a synopsis
        go first."""
        taken = set()
        hand_size = HAND_TIMES * self.keep
        hands = {key: [] for key in players}
        for tier in range(TIERS):
            share = hand_size // TIERS + (1 if tier < hand_size % TIERS else 0)
            for key in players:
                for _ in range(share):
                    card_id = self._freshest(tier, taken)
                    if card_id is None:
                        break
                    hands[key].append(card_id)
                    taken |= self.cards[card_id].franchises | {card_id}
        for key, hand in hands.items():
            self.rng.shuffle(hand)
            self.hands[key] = hand
            self.kept[key] = []
        self.pool = [card_id for card_id in self.pool if card_id not in taken]

    def _freshest(self, tier, taken):
        """The card nearest the top of the pool in the popularity group nearest tier, from a franchise not yet dealt;
        one with a synopsis if there is one."""
        best = None
        for card_id in reversed(self.pool):
            card = self.cards[card_id]
            if card_id in taken or card.franchises & taken:
                continue
            rank = (abs(card.tier - tier), not card.synopsis)
            if best is None or rank < best[0]:
                best = (rank, card_id)
                if rank == (0, False):
                    break
        return best[1] if best else None

    def _start_draft(self, now):
        players = [key for key in self.rotation if key in self._active()]
        self.rng.shuffle(self.rotation)         # the turn order, fixed for the game
        self.keep = keep_count(self.settings.deck, len(players))
        self._deal(players)
        self._mark_played(players)
        self._set_phase("draft", now, setting="draft")

    def _drafting(self, key):
        return key in self.hands and key in self._active()

    def _keep(self, key, card_id, now):
        """Keep a card from the hand, or let one go: changeable until time's up."""
        if card_id not in self.hands.get(key, ()):
            return False
        kept = self.kept[key]
        if card_id in kept:
            kept.remove(card_id)
        elif len(kept) < self.keep:
            kept.append(card_id)
        else:
            return False
        self._hurry(now)
        self._touch()
        return True

    def _hurry(self, now):
        """The draft's clock ends early once everyone here has kept their cards; it runs again if someone lets one
        go."""
        if self.paused or self.phase != "draft" or self.deadline is None:
            return
        drafting = [key for key in self.hands if key in self._active()]
        ready = drafting and all(len(self.kept[key]) == self.keep for key in drafting)
        end = self._clock(now) + ALL_IN_SECONDS
        if ready and self.deadline > end:
            self.deadline = end
            self._touch()
        elif not ready and self.clock_end is not None and self.deadline < self.clock_end:
            self.deadline = self.clock_end     # undecided again: the draft's own clock
            self._touch()

    def _finish_draft(self, now):
        """Fill in anyone's missing picks at random from their own hand, and shuffle the deck for the first stage."""
        for key, hand in self.hands.items():
            kept = self.kept[key]
            spare = [card_id for card_id in hand if card_id not in kept]
            self.rng.shuffle(spare)
            kept.extend(spare[:max(0, self.keep - len(kept))])
        self.deck = [card_id for key in self.rotation if key in self.kept for card_id in self.kept[key]]
        self.used_keys.extend(self.deck)
        if len(self.deck) < DECK_LEAST:
            self.status = "Not enough cards were drafted."
            self.finish(now)
            return
        self.stage = 0
        self._shuffle_pile()
        self._next_turn(now)

    def _shuffle_pile(self):
        self.pile = list(self.deck)
        self.rng.shuffle(self.pile)

    # ── turns ─────────────────────────────────────────────────────────────
    def _next_giver(self, eligible):
        """The next player round the table after the last clue giver."""
        if self.giver in self.rotation:
            index = self.rotation.index(self.giver) + 1
            order = self.rotation[index:] + self.rotation[:index]
        else:
            order = self.rotation
        return next((key for key in order if key in eligible), None)

    def _upcoming_giver(self, eligible):
        return (self._team_turn_player(eligible) if self.team_rules() else None) or self._next_giver(eligible)

    def _start_turn(self, now):
        eligible = self._active()
        if len(eligible) < self.MIN_PLAYERS:
            return
        self.giver = self._upcoming_giver(eligible)
        self._begin_team_turn(self.giver)
        self.turn += 1
        self.got, self.turn_points, self.feed, self.recent = [], Counter(), [], []
        self.also, self.reveal_at = {}, []
        self.locked, self.last_guess = {}, {}
        self.skips, self.skipped = 0, None
        self.giver_gone = None
        self.status = ""
        self._mark_played(eligible)
        self._set_phase("ready", now, READY_SECONDS)       # a countdown: the turn starts after it

    def _turn_setting(self):
        """The setting a turn's clock takes in this stage."""
        return "turn_sketch" if self.stage == SKETCH else "turn"

    def _play(self, now, duration=None):
        """The clock runs and the first card comes up: the turn's own time, or (carrying on into a new stage) the time
        given. Skip opens a little later."""
        if duration is None:
            self._set_phase("turn", now, setting=self._turn_setting())
        else:
            self._set_phase("turn", now, duration)
        self.skip_at = self._clock(now) + SKIP_WAIT
        self.skipped = None
        self._next_card(now)

    def guessers(self):
        """Everyone here but the clue giver, in turn order (teams: the clue giver's team, unless the turn's open)."""
        active = self._active()
        return [key for key in self.rotation if key in active and key != self.giver and self.plays_this_turn(key)]

    def _next_card(self, now):
        """The next card up, or the end of the stage once the pile's run out."""
        self.card = None
        self._reset_ink()
        self.page += 1
        if not self.pile:
            self._end_stage(now)
            return
        self.card = self.pile.pop()
        self._touch()

    def _put_back(self):
        """The card in play goes back into the pile, somewhere other than next up when there are others."""
        if self.card is None:
            return
        place = self.rng.randrange(len(self.pile)) if self.pile else 0
        self.pile.insert(place, self.card)
        self.card = None

    def _end_stage(self, now):
        """The pile's run out: the next stage is announced, and the clue giver carries on after it; after the last
        stage, the game's over once the turn's summary has shown."""
        if self.stage >= len(STAGES) - 1:
            self.done = True
            self._end_turn(now)
            return
        full = getattr(self.settings, self._turn_setting())
        share = min(1.0, (self.remaining(now) or 0) / full) if full else 0.0
        self.stage += 1
        # The same share of a turn as they had left (a longer one in Sketch), and at least the carry setting.
        self.carry = max(share * getattr(self.settings, self._turn_setting()), self.settings.carry)
        self._shuffle_pile()
        self.locked = {}
        self._set_phase("stage", now, STAGE_SECONDS)

    def _end_turn(self, now, status=""):
        self._put_back()
        self._reset_ink()
        self.page += 1
        self.rounds += 1
        self.status = status
        self._set_phase("result", now, setting="result")

    def _giver_left(self, now):
        self._end_turn(now, f"{self._name(self.giver)} left, so the turn ended.")

    def _on_sit_out(self, key, now):
        if key == self.giver and self.phase in ("ready", "turn", "stage"):
            self._giver_left(now)
            return True
        return False

    def tick(self, now):
        clock = self._clock(now)
        if self.reveal_at and clock >= self.reveal_at[0]:
            self.reveal_at = [when for when in self.reveal_at if when > clock]
            self._touch()           # a close-call window's shut: its answer shows
        if self.phase in ("ready", "turn", "stage") and not self.paused:
            if self.giver in self._active():
                self.giver_gone = None
            elif self.giver_gone is None:
                self.giver_gone = now
            elif now - self.giver_gone >= GIVER_GRACE:
                self._giver_left(now)
                return
        super().tick(now)

    # ── actions ───────────────────────────────────────────────────────────
    def submit(self, key, event, now):
        # Pausing only stops the clock: picks, skips, guesses and the drawing still go in.
        if event.get("game") != self.id:
            return False
        if event.get("kind") == "ink":      # the drawing's own messages name its page (the last strokes can land late)
            return self._draw(key, event.get("turn"), event.get("ops"))
        if event.get("turn") != self.turn:
            return False
        if event.get("phase") == "turn" and "choice" not in event and self._moved_on(now):
            return self._late_guess(key, event.get("card"), now)
        if event.get("phase") != self.phase:
            return False
        if self.deadline is not None and self._clock(now) >= self.deadline:
            return False
        if self.phase == "draft":
            return self._drafting(key) and self._keep(key, event.get("card"), now)
        if self.phase == "turn":
            if event.get("choice") == "skip":
                return self._skip(key, now)
            return self._guess(key, event.get("card"), now)
        return False

    def _moved_on(self, now):
        """The turn's moved on from its cards (time's up, or a new stage's announced), still this turn."""
        return self.phase in ("stage", "result") or (
            self.phase == "turn" and self.deadline is not None and self._clock(now) >= self.deadline)

    def _late_guess(self, key, answer_id, now):
        """A guess sent before the turn moved on, landing after: only a close call at a card just got still counts."""
        if key == self.giver or key not in self.seats or not self.plays_this_turn(key):
            return False
        anime = self.catalog.get(answer_id)
        if anime is None or not self._close_call(key, anime, self._clock(now)):
            return False
        self._touch()
        return True

    def _draw(self, key, page, ops):
        if (self.phase != "turn" or self.stage != SKETCH or key != self.giver or page != self.page
                or self.card is None or clean_ops(ops) is None):
            return False
        return self._apply_ink(ops)

    def _skip(self, key, now):
        if key != self.giver or self.card is None:
            return False
        clock = self._clock(now)
        if clock < self.skip_at - EARLY:
            return False
        self.skipped = (self.card, clock, self.skip_at)
        self.skips += 1
        self.skip_at = clock + SKIP_WAIT + SKIP_STEP * self.skips
        self.feed.append({"key": key, "kind": "skip", "card": None})
        self._put_back()            # ...so it comes up again only if it's the last one left
        self._next_card(now)
        return True

    def _unskip(self):
        """The card just skipped was got after all: out of the pile, and the skip doesn't count."""
        card_id, _when, skip_at = self.skipped
        self.pile.remove(card_id)
        self.skips -= 1
        self.skip_at = skip_at
        self.skipped = None
        for index in range(len(self.feed) - 1, -1, -1):
            if self.feed[index]["kind"] == "skip":
                del self.feed[index]
                break
        return card_id

    def _matches(self, anime, card_id):
        card = self.cards[card_id]
        return anime.id == card.id or anime.franchise in card.franchises

    def _guess(self, key, answer_id, now):
        if (key == self.giver or key not in self._active() or key not in self.seats or self.card is None
                or not self.plays_this_turn(key)):
            return False
        clock = self._clock(now)
        lock_end, _ = self.locked.get(key, (0, None))
        if clock < lock_end or now - self.last_guess.get(key, -GUESS_GAP) < GUESS_GAP:
            return False
        anime = self.catalog.get(answer_id)
        if anime is None:
            return False
        self.last_guess[key] = now
        self.seats[key].played = True
        if self._matches(anime, self.card):
            self._got(key, self.card, clock)
            self._next_card(now)
            return True
        skipped = self.skipped
        if (skipped and clock - skipped[1] <= SKIP_GRACE and skipped[0] in self.pile
                and self._matches(anime, skipped[0])):
            self._got(key, self._unskip(), clock)       # the card up now stays up
            self._touch()
            return True
        if self._close_call(key, anime, clock):
            self._touch()
            return True
        late = LATE_GRACE + (CLOSE_CALL if self._closing() else 0)
        if any(clock - when <= late and self._matches(anime, card_id) for card_id, when, _index in self.recent):
            self.feed.append({"key": key, "kind": "missed", "card": (anime.id, anime.title)})
        else:
            if self.settings.cooldown:
                self.locked[key] = (clock + self.settings.cooldown, "wrong")
            self.feed.append({"key": key, "kind": "wrong", "card": (anime.id, anime.title)})
        self._touch()
        return True

    def _got(self, key, card_id, clock):
        """A card got: a point each to the guesser and the clue giver, and the guesser's cooldown. With close calls,
        its answer stays hidden till the window shuts."""
        self.got.append((card_id, key, self.stage))
        self.recent.append((card_id, clock, len(self.got) - 1))
        if self._closing():
            self.reveal_at.append(clock + CLOSE_CALL)
        self._right(key, len(self.got) - 1, clock)
        self.turn_points[self.giver] += 1
        if self.giver in self.seats:
            self._give(self.giver, 1)

    def _right(self, key, index, clock):
        """A right guess at the index-th card got: the guesser's point, their cooldown, and its line in the feed."""
        card_id = self.got[index][0]
        if self.settings.cooldown_right:
            self.locked[key] = (clock + self.settings.cooldown_right, "right")
        self.turn_points[key] += 1
        self._give(key, 1)
        self.feed.append({"key": key, "kind": "right", "card": (card_id, self.cards[card_id].title), "got": index})

    def _closing(self):
        """Whether close calls score: the setting, and not in team play (a team's players aren't racing each other,
        and a team would get a card's point twice)."""
        return bool(self.settings.close_calls) and not self.team_rules()

    def _close_call(self, key, anime, clock):
        """A right guess at a card got less than CLOSE_CALL ago, with close calls on: the card for this guesser too
        (once). Returns whether it was one (a second guess at a card they've already got does nothing more)."""
        if not self._closing():
            return False
        for card_id, when, index in reversed(self.recent):
            if clock - when < CLOSE_CALL and self._matches(anime, card_id):      # (shut once its answer shows)
                if key != self.got[index][1] and key not in self.also.get(index, ()):
                    self.also.setdefault(index, []).append(key)
                    self._right(key, index, clock)
                return True
        return False

    def _hidden(self, key, clock):
        """The cards got (indexes in got) whose answer this player can't see yet: close-call windows still open, but
        not to the clue giver, nor to whoever got the card. The summary shows them all."""
        if not self._closing() or self.phase not in ("turn", "stage"):
            return set()
        return {index for _card, when, index in self.recent
                if clock - when < CLOSE_CALL and key != self.giver and key != self.got[index][1]
                and key not in self.also.get(index, ())}

    def _closes(self, index, clock):
        """Seconds till the index-th card got's close-call window shuts (the screen drains a bar on it)."""
        when = next((when for _card, when, got in self.recent if got == index), clock - CLOSE_CALL)
        return round(max(0.0, CLOSE_CALL - (clock - when)), 2)

    # ── the clock ─────────────────────────────────────────────────────────
    def advance(self, now):
        if self.paused:
            self.pause(now)
        if self.phase == "lobby":
            if self._lobby_start(now):
                self._start_draft(now)
        elif self.phase == "draft":
            self._finish_draft(now)
        elif self.phase == "waiting":
            self._start_turn(now)
        elif self.phase in ("ready", "stage"):
            # The countdown's over and the turn starts, or the same clue giver carries on into the new stage. A clue
            # giver whose connection dropped has the rest of GIVER_GRACE to come back (tick).
            if self.giver not in self.seats or self.giver in self.sitting_out:
                self._giver_left(now)
            elif self.phase == "ready":
                self._play(now)
            else:
                self._play(now, self.carry)
        elif self.phase == "turn":          # time's up: the card in play goes back
            self._end_turn(now)
        elif self.phase == "result":
            if self.done or self._limits_reached():
                self.finish(now)
            else:
                self._next_turn(now)

    def finish(self, now):
        if self.phase == "finished":
            return
        self._put_back()
        self.paused = False
        self.pause_time = None
        self._set_phase("finished", now)

    # ── the shared drawing ────────────────────────────────────────────────
    def ink_artist(self):
        return self.giver

    def ink_page(self):
        return self.page

    def ink_shown(self):
        return self.phase == "turn" and self.stage == SKETCH

    def ink_live(self):
        return self.ink_shown()

    # ── what everyone sees ────────────────────────────────────────────────
    def phase_status(self):
        """(names asked to act, names who have) for the scoreboard's ? and check marks."""
        active = self._active()
        if self.phase == "draft":
            asked = [key for key in self.hands if key in active]
            return ({self.seats[key].name for key in asked},
                    {self.seats[key].name for key in asked if len(self.kept[key]) == self.keep})
        if self.phase in ("ready", "turn", "stage"):
            return ({self.seats[self.giver].name} if self.giver in self.seats else set()), set()
        return set(), set()

    def turn_record(self):
        """The turn for the session log, once it's over (a turn the host ends early, if it got any cards)."""
        if self.phase != "result" and not (self.phase == "finished" and self.got):
            return None
        name = {key: self.seats[key].name for key in self.seats}
        return {"turn": self.rounds, "stage": STAGES[self.stage], "giver": name.get(self.giver),
                "got": [{"anime": self.cards[card_id].title, "by": name.get(key), "stage": STAGES[stage],
                         **({"also": [name.get(other) for other in self.also[index]]} if self.also.get(index) else {})}
                        for index, (card_id, key, stage) in enumerate(self.got)],
                "wrong": sum(entry["kind"] == "wrong" for entry in self.feed),
                "skips": sum(entry["kind"] == "skip" for entry in self.feed),
                "points": {name[key]: points for key, points in self.turn_points.items() if key in name}}

    def rules_samples(self):
        """Four anime for the lobby's picture of a hand, picked once: well-known ones where there are enough."""
        if self.samples is None:
            cards = list(self.cards.values())
            known = [card for card in cards if card.tier == 0]
            pool = known if len(known) >= 4 else cards
            self.samples = [self.card_view(card.id) for card in random.Random().sample(pool, min(4, len(pool)))]
        return self.samples

    def card_view(self, card_id, cover=True):
        card = self.cards[card_id]
        shown = {"id": card.id, "title": card.title}
        if cover:
            shown["cover"] = card.cover
        return shown

    def card_info(self, key, card_id):
        """A card's details for one player on request (apart from the views, which go to every page on every
        change): a card in their hand while drafting, or the clue giver's card in play, its title words blanked."""
        card = self.cards.get(card_id)
        if card is None:
            return None
        clue = key == self.giver and card_id == self.card and self.phase in ("turn", "stage")
        if not clue and card_id not in self.hands.get(key, ()):
            return None
        text = card.synopsis
        pieces = segments(text, title_words(card.title, card.english)) if clue else ([[text, False]] if text else [])
        return {"id": card.id, "title": card.title, "alt": card.alt, "facts": card.facts, "cover": card.cover,
                "synopsis": pieces, "genres": card.genres, "blanked": clue}

    def player_view(self, now, key, host=False):
        return self.view(now, key, host=host)

    def view(self, now, key=None, host=False):
        phase = self.phase
        name = {player: seat.name for player, seat in self.seats.items()}
        active = self._active()
        playing = phase in ("ready", "turn", "stage", "result")
        giving = key is not None and key == self.giver and playing
        sketch = self.stage == SKETCH
        drafting = phase == "draft" and key in self.hands
        clock = self._clock(now)
        lock_end, lock_reason = self.locked.get(key, (0, None))
        locked = round(max(0.0, lock_end - clock), 2) if phase == "turn" else 0.0
        hidden = self._hidden(key, clock)
        feed = [{"name": name.get(entry["key"], "?"), "kind": entry["kind"],
                 "title": entry["card"][1] if entry["card"] and entry.get("got") not in hidden else None,
                 **({"hidden": True} if entry.get("got") in hidden else {})} for entry in self.feed[-FEED_SHOWN:]]
        got_by = Counter(guesser for _card, guesser, _stage in self.got)
        got_by.update(key for keys in self.also.values() for key in keys)
        view = {
            **self._base_view(now, key),
            "stage": self.stage, "stages": list(STAGES), "rules": list(RULES),
            "deck_size": len(self.deck) or self.settings.deck,
            "left": len(self.pile) + (1 if self.card is not None else 0) if playing else len(self.deck),
            "keep": self.keep,
            "hand": [self.card_view(card_id) for card_id in self.hands.get(key, ())] if drafting else [],
            "kept": list(self.kept.get(key, ())) if drafting else [],
            "drafters": [{"name": name[player], "done": len(self.kept[player]) == self.keep}
                         for player in self.rotation if player in self.hands and player in active]
            if phase == "draft" else [],
            "giver": name.get(self.giver) if playing or phase == "finished" else None,
            "role": ("giver" if giving else None if key not in self.seats
                     else "guesser" if self.plays_this_turn(key) else "watcher") if playing else None,
            # The clue giver's card: no cover in Sketch (no copying it). The synopsis comes on request (card_info).
            "target": {**self.card_view(self.card, cover=not sketch), "facts": self.cards[self.card].facts,
                       "alt": self.cards[self.card].alt, "page": self.page}
            if giving and phase == "turn" and self.card is not None else None,
            "can_skip": giving and phase == "turn" and self.card is not None,
            # Seconds till Skip opens (the page counts down on its own).
            "skip_in": round(max(0.0, self.skip_at - clock), 2) if giving and phase == "turn" else None,
            "can_draw": giving and phase == "turn" and sketch and self.card is not None,
            "ink_full": giving and self.ink_refused,
            "can_guess": (phase == "turn" and key in self.seats and key in active and key != self.giver
                          and self.plays_this_turn(key)),
            "locked": locked, "lock_reason": lock_reason if locked else None,
            "cooldown": self.settings.cooldown, "cooldown_right": self.settings.cooldown_right,
            # A card whose close-call window's still open shows face down, its answer kept from the page (the
            # screen's alone gets the seconds left, to drain a bar: the pages get nothing new each moment).
            "got": [{**({"id": f"hidden:{index}", "title": "", "cover": "", "hidden": True,
                         **({"closes": self._closes(index, clock)} if key is None else {})} if index in hidden
                        else self.card_view(card_id)),
                     "name": name.get(guesser, "?"), "also": [name.get(other, "?") for other in self.also.get(index, ())],
                     "stage": stage}
                    for index, (card_id, guesser, stage) in enumerate(self.got)]
            if playing else [],
            "own_got": got_by[key] if key is not None else 0,
            "feed": feed if phase in ("turn", "stage", "result") else [],
            "players": [{"name": name[player], "got": got_by[player]} for player in self.guessers()] if playing else [],
            "points": [{"name": name[player], "points": points, "giver": player == self.giver}
                       for player, points in self.turn_points.most_common() if player in name and points]
            if phase == "result" else [],
            "next_giver": (name.get(self._upcoming_giver(active)) if phase == "result" and not self.done else None),
            "done": self.done,
            "carry": round(self.carry) if phase == "stage" else None,
            "playing": self.got[-1][0] if phase == "result" and self.got else None,
            "page": self.page,
            "seats": [{"name": self.seats[player].name} for player in self.rotation
                      if player in active and phase == "lobby"],
            # The lobby's pictures (the screen's alone: the player page has no use for them).
            "rules_samples": self.rules_samples() if key is None and phase == "lobby" else None,
            "settings": {"turn": self.settings.turn, "turn_sketch": self.settings.turn_sketch,
                         "cooldown": self.settings.cooldown, "cooldown_right": self.settings.cooldown_right,
                         "close_calls": self._closing(), "close_call": round(CLOSE_CALL), "deck": self.settings.deck, "carry": self.settings.carry, "ready": round(READY_SECONDS),
                         "skip_wait": round(SKIP_WAIT), "skip_step": round(SKIP_STEP)},
            "standings": self._standings_view(key, self.turn_points if phase == "result" else None),
        }
        view["ends"] = {**view["ends"], "text": f"Ends once the **{view['deck_size']}-card deck** has been through "
                                                "all three stages."}
        if key is None and self.ink_shown():    # the board draws the strokes; the pages get them on their own
            view["strokes"] = self.strokes
            view["ink"] = self.ink
        return view
