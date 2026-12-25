"""Deck, turn, and scoring rules for Anime Storyteller."""

from collections import Counter
from dataclasses import dataclass, field
import random

from _app_scripts.queue_round.party_game import (  # noqa: F401  (re-exported for the board and tests)
    ALL_IN_SECONDS, RECAP_SECONDS, START_SECONDS, TOKEN_MOVE_STEP, TOKEN_MOVE_TIME, TOKEN_WAIT, PartyGame,
    Seat as PartySeat, token_flight, token_step,
)


TITLE = "Storyteller"
HAND_SIZE = 6
SAMPLES = 6             # anime in the lobby's pictures: a hand of four, and two more on the board
SAMPLE_PICK = 1         # ...the storyteller's pick among them, whose tag is the pictures' clue
SAMPLE_CLUE = "Found family"    # the clue when no anime has a tag that makes one
CLUE_LONGEST = 22       # characters: a longer tag doesn't fit the picture's clue
DULL_WORDS = {"cast", "cgi", "primarily", "protagonist", "protagonists"}    # tags about the cast make dull clues
MIN_PLAYERS = 3
TOKEN_LINGER = 3        # the board with every vote on it, before the first owner is revealed
REVEAL_BETWEEN = 2.5    # back on the full row between revealed cards
REVEAL_SUMMARY = 6      # the full row with every owner, after the last card


def tokens_seconds(count):
    """How long the votes stage lasts: the tokens' flight, then a short look at the board."""
    return token_flight(count) + TOKEN_LINGER


@dataclass(frozen=True)
class Settings:
    clue: int = 120
    decoy: int = 30         # starts once two decoys are in...
    decoy_least: int = 60   # ...but everyone gets at least this long to play one, however quick those two were
    vote: int = 30          # starts once two votes are in...
    vote_least: int = 45    # ...but everyone gets at least this long to vote
    reveal: int = 6
    target: int = 0         # the game ends once someone reaches this score; 0 for none
    rounds: int = 0         # ...or after this many rounds; 0 for no limit
    tiebreak: bool = False  # a tie for the lead at the end plays on, a round at a time, until someone's ahead


@dataclass(frozen=True)
class Card:
    id: str
    title: str
    cover: str
    popularity: int
    era: int
    tracks: tuple[str, ...] = ()
    metadata_entry: str | None = None
    tags: tuple[str, ...] = ()      # its strong AniList tags, best first: the lobby's sample clue comes from them


def sample_clue(card):
    """A clue the card's tags make for the lobby's pictures, or None: a tag of more than one word, since people
    often think a clue must be one word, in sentence case ("Time travel")."""
    for tag in card.tags:
        words = tag.split()
        if len(words) > 1 and len(tag) <= CLUE_LONGEST and not DULL_WORDS & {word.casefold() for word in words}:
            return " ".join([words[0], *(word if word.isupper() else word.lower() for word in words[1:])])
    return None


@dataclass
class Seat(PartySeat):
    hand: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Reveal:
    card: str
    awards: dict[str, int]


class Game(PartyGame):
    DROP_IN_PHASES = ("clue", "decoy", "vote")
    DROP_IN_ACTION_PHASES = ("decoy", "vote")
    ACTION_PHASES = ("clue", "decoy", "vote")     # the host can add time to these
    MIN_PLAYERS = MIN_PLAYERS
    ROUND_PHASES = ("waiting", "clue", "decoy", "vote")
    TURN_ROLE = ("clue", "storyteller", "Storyteller")

    def __init__(self, cards, settings, *, rng=None):
        super().__init__(settings, rng=rng)
        self.cards = {card.id: card for card in cards}
        self.available = list(self.cards)
        self.discard = []
        self.rng.shuffle(self.available)
        self.passed = set()
        self.round_players = []
        self.storyteller = None
        self.answer = None
        self.clue = ""
        self.decoys = {}
        self.votes = {}
        self.board = []
        self.reveals = []
        self.reveal_index = -1
        self.reveal_stage = None
        self.samples = None         # the lobby's sample anime (see rules_samples)

    @property
    def capacity(self):
        return len(self.cards) // (HAND_SIZE + 1)

    def _new_seat(self, key, name):
        seat = Seat(name)
        self._fill(seat.hand)
        return seat

    def _round_limit(self):
        return self.settings.rounds

    def _on_sit_out(self, key, now):
        if key == self.storyteller and self.phase == "clue":
            self._next_turn(now, "The storyteller sat out.")    # nobody waits out the clue clock
            return True
        return False

    def _hurry(self, now):
        """Shorten the clock once every connected player has played a card or voted."""
        if self.paused:
            return
        if self.phase == "decoy":
            pending = [key for key in self._active() if key != self.storyteller and key not in self.decoys]
            ready = len(self.decoys) >= 2
        elif self.phase == "vote":
            pending = [key for key in self._active() if self._can_vote(key) and key not in self.votes]
            ready = len(self.votes) >= 2
        else:
            return
        end = now + ALL_IN_SECONDS
        if ready and not pending and (self.deadline is None or self.deadline > end):
            self.deadline = end
            self._touch()

    def _take_card(self, hand, played=None):
        if not self.available and self.discard:
            self.available, self.discard = self.discard, []
            self.rng.shuffle(self.available)
        if not self.available:
            return None
        tiers = Counter(self.cards[card].popularity for card in hand)
        eras = Counter(self.cards[card].era for card in hand)
        if played is not None:
            previous = self.cards[played]

            def priority(card):
                return (card.popularity != previous.popularity,
                        abs(card.era - previous.era), tiers[card.popularity], eras[card.era])
        else:
            def priority(card):
                return tiers[card.popularity], eras[card.era]

        chosen = min(self.available, key=lambda card_id: priority(self.cards[card_id]))
        self.available.remove(chosen)
        return chosen

    def _fill(self, hand, played=None):
        while len(hand) < HAND_SIZE:
            drawn = self._take_card(hand, played)
            if drawn is None:
                break
            hand.append(drawn)

    def _play_card(self, key, card):
        hand = self.seats[key].hand
        position = hand.index(card)
        hand.pop(position)
        if replacement := self._take_card(hand, card):
            hand.insert(position, replacement)

    def _start_turn(self, now):
        eligible = self._active()
        if len(eligible) < MIN_PLAYERS:
            return
        if self._scheduled_turn_player in self.rotation:
            index = self.rotation.index(self._scheduled_turn_player) + 1
            available = self.rotation[index:] + self.rotation[:index]
        else:
            available = self.rotation
        storyteller = next((key for key in available if key in eligible and key not in self.passed), None)
        if storyteller is None:
            return
        self.storyteller = self._scheduled_turn_player = storyteller
        self._deal_round_players(eligible)
        self.turn += 1
        self._mark_played(eligible)
        self._set_phase("clue", now, setting="clue")

    def submit(self, key, event, now):
        # Pausing only stops the clock: players can still write the clue, play a card, or vote.
        if (key not in self._active() or event.get("game") != self.id or event.get("turn") != self.turn
                or event.get("phase") != self.phase):
            return False
        if self.deadline is not None and self._clock(now) >= self.deadline:
            return False
        card = event.get("card")
        if not isinstance(card, str):
            return False
        if self.phase == "clue":
            clue = event.get("clue")
            if (key != self.storyteller or card not in self.seats[key].hand
                    or event.get("role_revision", self.role_revision) != self.role_revision
                    or not isinstance(clue, str) or not 0 < len(clue.strip()) <= 160):
                return False
            self.clue = clue.strip()
            self.answer = card
            self.passed.clear()
            self.status = ""
            self._play_card(key, card)
            self._set_phase("decoy", now)
            self._set_floor(now, self.settings.decoy_least)
        elif self.phase == "decoy":
            if key == self.storyteller or card not in self.seats[key].hand:
                return False
            self.decoys[key] = card
            if len(self.decoys) >= 2 and self.deadline is None:
                self._start_clock(now, setting="decoy")
        elif self.phase == "vote":
            if not self._can_vote(key) or card not in self.board or card == self.decoys.get(key):
                return False
            self.votes[key] = card
            if len(self.votes) >= 2 and self.deadline is None:
                self._start_clock(now, setting="vote")
        else:
            return False
        self.seats[key].played = True
        self._hurry(now)
        self._touch()
        return True

    def _can_vote(self, key):
        return key != self.storyteller and (key in self.decoys or key in self.late_round_players)

    def advance(self, now):
        if self.paused:
            self.pause(now)
        if self.phase == "lobby":
            if self._lobby_start(now):      # the host's start: a countdown, or at once if it's counting
                self._start_turn(now)
        elif self.phase == "waiting":
            self.passed.clear()
            self._start_turn(now)
        elif self.phase == "clue":
            self.passed.add(self.storyteller)
            self._next_turn(now, "No clue was posted.")
        elif self.phase == "decoy":
            if len(self.decoys) < 2:
                self._next_turn(now, "At least two decoys are needed.")
                return
            self.board = [self.answer, *self.decoys.values()]
            self.rng.shuffle(self.board)
            for owner, card in self.decoys.items():
                self._play_card(owner, card)
            self._set_phase("vote", now)
            self._set_floor(now, self.settings.vote_least)
        elif self.phase == "vote":
            if len(self.votes) < 2:
                self._next_turn(now, "At least two votes are needed.")
                return
            self._prepare_reveals()
            self.rounds += 1
            self.reveal_index = -1
            self.reveal_stage = "tokens"           # every vote on its card before any owner is shown
            self._set_phase("reveal", now, tokens_seconds(len(self.votes)))
        elif self.phase == "reveal":
            self._advance_reveal(now)
        elif self.phase == "recap":
            if self._limits_reached():
                self.finish(now)
            else:
                self._next_turn(now)

    def _prepare_reveals(self):
        counts = Counter(self.votes.values())
        correct = [key for key, card in self.votes.items() if card == self.answer]
        if 0 < len(correct) < len(self.votes):
            base = dict.fromkeys([self.storyteller, *correct], 3)
        else:
            base = dict.fromkeys(self.votes, 2)
        self.reveals = [Reveal(self.answer, base)]
        owners = {card: key for key, card in self.decoys.items()}
        voted_decoys = sorted((card for card in self.board if card in owners and counts[card]), key=counts.get)
        self.reveals.extend(Reveal(card, {owners[card]: counts[card]}) for card in voted_decoys)

    def _advance_reveal(self, now):
        """tokens -> card -> board -> card ... -> card -> summary -> recap; Next steps through the same way."""
        if self.reveal_stage in ("tokens", "board"):
            self.reveal_index += 1
            self.reveal_stage = "card"
            self._award(self.reveals[self.reveal_index])
            self._set_phase("reveal", now, setting="reveal")
        elif self.reveal_stage == "card":
            last = self.reveal_index + 1 >= len(self.reveals)
            self.reveal_stage = "summary" if last else "board"
            self._set_phase("reveal", now, REVEAL_SUMMARY if last else REVEAL_BETWEEN)
        else:
            self.reveal_stage = None
            self._set_phase("recap", now, RECAP_SECONDS)

    def _award(self, reveal):
        for key, points in reveal.awards.items():
            self._give(key, points)

    def _next_turn(self, now, status=""):
        self.discard.extend(self.board or ([self.answer] if self.answer else []))
        self.answer = None
        self.clue = ""
        self.decoys = {}
        self.votes = {}
        self.board = []
        self.reveals = []
        self.reveal_index = -1
        self.reveal_stage = None
        super()._next_turn(now, status)

    def finish(self, now):
        if self.phase == "finished":
            return
        for reveal in self.reveals[self.reveal_index + 1:]:   # cards not revealed yet still score
            self._award(reveal)
        self.paused = False
        self.pause_time = None
        self._set_phase("finished", now)

    def phase_status(self):
        """Return (names asked to act, names who have) for the scoreboard's ? and check marks."""
        active = self._active()
        if self.phase == "decoy":
            asked = [key for key in self.rotation if key in active and key != self.storyteller]
            done = self.decoys
        elif self.phase == "vote":
            asked = [key for key in self.rotation if key in active and self._can_vote(key)]
            done = self.votes
        else:
            return set(), set()
        return {self.seats[key].name for key in asked}, {self.seats[key].name for key in done}

    def turn_record(self):
        """Summarise the turn for the session log once its points are known (recap or finished)."""
        if not self.reveals or not self.answer:
            return None
        points = Counter()
        for reveal in self.reveals:
            points.update(reveal.awards)

        def anime(card_id):
            card = self.cards[card_id]
            voters = [self.seats[key].name for key, choice in self.votes.items() if choice == card_id]
            # Nested on purpose: a top-level "filename" would count the turn as a played theme.
            return {"title": card.title, "entry": card.metadata_entry, "voters": voters}

        return {
            "turn": self.rounds,
            "storyteller": self.seats[self.storyteller].name,
            "clue": self.clue,
            "answer": anime(self.answer),
            "decoys": [{**anime(card), "owner": self.seats[owner].name} for owner, card in self.decoys.items()],
            "points": {self.seats[key].name: value for key, value in points.items()},
        }

    def storyteller_name(self):
        """The storyteller while a turn is under way, for the scoreboard crown."""
        if self.storyteller and self.phase in ("clue", "decoy", "vote", "reveal", "recap"):
            return self.seats[self.storyteller].name
        return None

    badge_name = storyteller_name

    def card_view(self, card_id):
        card = self.cards[card_id]
        return {"id": card.id, "title": card.title, "cover": card.cover}

    def rules_samples(self):
        """Anime for the lobby's pictures, picked once: well-known ones where the deck has enough, the storyteller's
        pick (at SAMPLE_PICK) one with a tag that makes a clue, and that clue."""
        if self.samples is None:
            rng = random.Random()
            cards = sorted(self.cards.values(), key=lambda card: card.popularity)
            known = [card for card in cards if card.popularity == cards[0].popularity] if cards else []
            pool = known if len(known) >= SAMPLES else cards
            tagged = [card for card in pool if sample_clue(card)] or [card for card in cards if sample_clue(card)]
            pick = rng.choice(tagged) if tagged else None
            picked = rng.sample([card for card in pool if card is not pick], min(SAMPLES, len(pool)) - bool(pick))
            if pick is not None:
                picked.insert(min(SAMPLE_PICK, len(picked)), pick)
            self.samples = {"cards": [self.card_view(card.id) for card in picked],
                            "clue": sample_clue(pick) if pick else SAMPLE_CLUE}
        return self.samples

    def view(self, now, key=None):
        seat = self.seats.get(key)
        board = [self.card_view(card) for card in self.board]
        spotlight = None
        playing = None
        turn_points = Counter()
        active = self._active()
        playing_now = key in active
        waiting_for = []
        if self.phase == "decoy":
            waiting_for = [self.seats[player].name for player in self.rotation if player in active
                           and player != self.storyteller and player not in self.decoys]
        elif self.phase == "vote":
            waiting_for = [self.seats[player].name for player in self.rotation if player in active
                           and self._can_vote(player) and player not in self.votes]
        ballots = []
        if self.phase == "vote" or (self.phase == "reveal" and self.reveal_stage == "tokens"):
            # Like Dixit's coloured tokens: everyone sees who has voted, not what for.
            ballots = [{"name": self.seats[player].name, "voted": player in self.votes} for player in self.rotation
                       if self._can_vote(player) and (player in active or player in self.votes)]
        seats = []
        if self.phase in ("lobby", "waiting", "clue", "decoy"):
            for player in self.rotation:
                telling = player == self.storyteller and self.phase not in ("lobby", "waiting")
                submitted = (telling and bool(self.answer)) or player in self.decoys
                if player not in active and not submitted:     # a card already in stays counted
                    continue
                seats.append({"name": self.seats[player].name, "storyteller": telling, "submitted": submitted})
        if self.phase in ("reveal", "recap", "finished") and self.reveals:
            if self.phase in ("recap", "finished"):
                for reveal in self.reveals:
                    turn_points.update(reveal.awards)
            owners = {card: key for key, card in self.decoys.items()}
            owners[self.answer] = self.storyteller
            if self.phase != "reveal" or self.reveal_stage == "summary":
                visible = set(self.board)
            else:
                visible = {reveal.card for reveal in self.reveals[:self.reveal_index + 1]}
            counts = Counter(self.votes.values())
            for card in board:
                card_id = card["id"]
                # Votes sit on every card from the start of the reveal, like Dixit tokens.
                card.update(votes=counts[card_id],
                            voters=[self.seats[voter].name for voter, choice in self.votes.items() if choice == card_id])
                if card_id in visible:
                    card.update(owner=self.seats[owners[card_id]].name, answer=card_id == self.answer)
            if self.phase in ("reveal", "recap") and self.reveal_index >= 0:
                reveal = self.reveals[self.reveal_index]
                playing = reveal.card
                if self.reveal_stage == "card":
                    spotlight = {"id": reveal.card, "visible": True,
                                 "awards": [{"name": self.seats[owner].name, "points": points}
                                            for owner, points in reveal.awards.items()]}
        return {
            **self._base_view(now, key),      # the shared fields: starting, how the game ends, and the rest
            "game": self.id, "turn": self.turn, "round": self.round_number(), "phase": self.phase, "paused": self.paused,
            "last_turn": self.phase == "recap" and self._limits_reached(),   # the game ends after these scores
            "remaining": self.remaining(now), "clue": self.clue, "status": self.status,
            "storyteller": self.seats[self.storyteller].name if self.storyteller else "",
            "waiting_for": waiting_for, "active_players": len(active),
            "min_players": MIN_PLAYERS,
            "reveal_stage": self.reveal_stage if self.phase == "reveal" else None,
            "playing": playing,     # the latest revealed card's theme carries through the score recap
            "seats": seats, "ballots": ballots,
            "cards_ready": len(self.decoys) + bool(self.answer), "votes_ready": len(self.votes),
            "board": board, "spotlight": spotlight, "seated": seat is not None,
            # The lobby's pictures (the screen's alone: the player page has no use for them).
            "rules_samples": self.rules_samples() if key is None and self.phase == "lobby" else None,
            "sitting_out": key in self.sitting_out,
            "hand": [self.card_view(card) for card in seat.hand] if seat and playing_now else [],
            "own_card": self.decoys.get(key), "own_vote": self.votes.get(key),
            "can_clue": playing_now and key == self.storyteller and self.phase == "clue",
            "can_decoy": playing_now and key != self.storyteller and self.phase == "decoy",
            "can_vote": playing_now and self._can_vote(key) and self.phase == "vote",
            "standings": [{"name": player.name, "score": player.score, "you": player is seat,
                           "round_points": turn_points[player_key]} for player_key, player in self._ranked()],
        }
