"""Rules for Plot Points: a board of 16 words. Each round one player, the Clue Giver, secretly chooses one of three
anime and the two words on the board it fits best; everyone else sees the anime and picks the two words they think.
The pair then leaves the board for two new words.

The anime come from the playlist, one per franchise: one well known, one middling and one obscure (the nearest group,
when one runs out), each the freshest on the playlist from a franchise not chosen yet this game, and none with a word
on the board in any of its titles (the title would hand the word out; see plot_points_words). Once a round (a
setting) the giver can re-roll, swapping all three for new ones; the old ones don't come back. The anime counts as
its whole franchise: every season, film and spin-off.

Scoring: a guesser scores for each of the two words they find, with a bonus for finding both. The Clue Giver scores
for the share of possible correct word guesses found, earning points for each quarter of that total (rounded up).

The board keeps fresh: the pair a giver used makes way for two new words, and so does the word that's sat longest on
the board, once it's been there a set number of rounds (one a round). The words come round freshest first, across
games on the playlist too.

A round is one giver's turn, round the table. A round nobody plays is skipped, uncounted: no clue in time (the board
stays as it is), or nobody picking.
"""

from collections import Counter
from dataclasses import dataclass
import random

from _app_scripts.queue_round import party_history
from _app_scripts.queue_round.party_game import (
    ALL_IN_SECONDS, RECAP_SECONDS, REROLL, PartyGame, quarter_points, quarter_points_text, token_flight,
)
from _app_scripts.queue_round.plot_points_words import Titles, load_words, words_of


TITLE = "Plot Points"
SAMPLE_BOARD = 9        # the lobby's board: 3 by 3
MIN_PLAYERS = 2
BOARD = 16              # 4 rows of 4
COLUMNS = 4
OFFERS = 3              # anime the Clue Giver chooses from: one from each popularity group, as far as the deck allows
PICKS = 2               # words the giver links, and each guesser picks
DECK_MINIMUM = 6        # anime a playlist needs: enough to offer a few at a time
TOKENS_LINGER = 1.0     # every pick on its word for a moment before the answer


@dataclass(frozen=True)
class Settings:
    clue: int = 90          # seconds for the Clue Giver to choose an anime and two words
    reroll: bool = True     # the giver can swap all three anime for new ones, once a round
    guess: int = 60         # seconds to pick the two words
    answer: int = 8         # seconds on the answer, with the anime's theme
    stale: int = 6          # a word on the board this many rounds makes way (the longest-standing, one a round); 0 never
    rounds: int = 0         # the game ends after this many rounds (one Clue Giver each); 0 for no limit
    target: int = 0         # ...or once someone reaches this score; 0 for none
    tiebreak: bool = False  # a tie for the lead at the end plays on, a round at a time, until someone's ahead
    word: int = 1           # a guesser, for each of the two words they find
    giver: int = 1          # the Clue Giver, for each quarter of all possible word matches (rounded up)
    both: int = 1           # extra points for a guesser who finds both words


@dataclass(frozen=True)
class Card:
    id: str                 # "mal:<id>": the playlist history's key for it too
    title: str
    cover: str
    franchises: frozenset = frozenset()     # its series, so one franchise is chosen once a game
    names: tuple = ()       # the other titles it goes by (Japanese, synonyms): none may hold a board word
    tracks: tuple = ()
    metadata_entry: str | None = None
    tier: int = 0           # popularity group: 0 well known, 1 middling, 2 obscure
    tags: tuple = ()        # its central AniList tags, genres and MAL themes, for the lobby's sample words


def fits_tag(word, tags):
    """Whether a board word is one of these tags or genres, in any of its forms ("Demon" and "Demons")."""
    names = {words_of(tag) for tag in tags}
    names |= {(*name[:-1], name[-1][:-1]) for name in names if name and name[-1].endswith("s")}
    return any(form in names for form in word.forms)


def board_places(choice, size):
    """The giver's two words, sent as "3,11" (places on the board), or None."""
    if not isinstance(choice, str):
        return None
    parts = choice.split(",")
    if len(parts) != PICKS or not all(part.isdigit() and len(part) <= 2 for part in parts):
        return None
    places = tuple(sorted({int(part) for part in parts}))
    return places if len(places) == PICKS and places[-1] < size else None


class Game(PartyGame):
    DROP_IN_PHASES = ("clue", "guess")
    DROP_IN_ACTION_PHASES = ("guess",)
    ACTION_PHASES = ("clue", "guess")     # the host can add time to these
    MIN_PLAYERS = MIN_PLAYERS
    OPENING_PHASES = ("clue",)
    ROUND_PHASES = ("waiting", "clue", "guess", "reveal")
    TURN_ROLE = ("clue", "giver", "Clue Giver")

    def __init__(self, cards, settings, *, words=None, rng=None, past=None):
        super().__init__(settings, rng=rng)
        past = past or {}
        self.cards = {card.id: card for card in cards}      # the playlist's anime, one per franchise
        self.titles = {card.id: Titles((card.title, *card.names)) for card in cards}
        deck = list(self.cards)
        self.rng.shuffle(deck)      # offered from the end: what the last games on this playlist used goes first in line
        self.deck = party_history.freshest_last(deck, str, past)
        words = list(load_words() if words is None else words)
        self.words = {word.text: word for word in words}
        pile = list(self.words)
        self.rng.shuffle(pile)      # dealt from the end too, so words from the last games come round last
        self.pile = party_history.freshest_last(pile, lambda text: self.words[text].key, past)
        self.dealt = set()          # franchises chosen this game, so they aren't offered again
        self.board = []             # the words, in their places
        self.placed = {}            # word -> the round it came onto the board, for the stale rule
        self.fresh = {}             # each incoming word and the word it replaced
        self.giver = None
        self.round_players = []     # who was dealt into this round, in turn order
        self.offers = []            # anime ids the giver chooses from
        self.anime = None           # the anime the giver chose
        self.pair = ()              # the two words it links, as places on the board
        self.picks = {}             # guesser -> up to PICKS places, oldest first
        self.found = {}             # guesser -> how many of the two words they found
        self.results = {}           # player -> points this round
        self.scored = False
        self.samples = None         # the lobby's sample anime and words (see rules_samples)
        self._fill_board()

    def _round_limit(self):
        return self.settings.rounds

    def badge_name(self):
        """The Clue Giver, for the scoreboard's badge."""
        if self.phase in ("clue", "guess", "reveal", "answer") and self.giver in self.seats:
            return self.seats[self.giver].name
        return None

    # ── the board ─────────────────────────────────────────────────────────
    def _put(self, place, word):
        """A word onto the board, at a place (the end, to add one)."""
        if place == len(self.board):
            self.board.append(word)
        else:
            self.pile.insert(0, self.board[place])      # the old one goes under the pile, to come round much later
            self.placed.pop(self.board[place], None)
            self.board[place] = word
        self.placed[word] = self.rounds
        self.used_keys.append(self.words[word].key)

    def _fill_board(self):
        while len(self.board) < BOARD and self.pile:
            self._put(len(self.board), self.pile.pop())

    def _refresh_board(self):
        """After a round that counted: the pair makes way for two new words, and so does the word that's sat longest
        on the board, once it's been there `stale` rounds."""
        self.fresh = {}
        leaving = list(self.pair) if self.pair and self.scored else []
        stale = self.settings.stale
        if stale:
            staying = [place for place in range(len(self.board)) if place not in leaving]
            if staying:
                oldest = min(self.placed[self.board[place]] for place in staying)
                if self.rounds - oldest >= stale:
                    leaving.append(self.rng.choice([place for place in staying
                                                    if self.placed[self.board[place]] == oldest]))
        for place in leaving:
            if self.pile:
                word = self.pile.pop()
                self.fresh[word] = self.board[place]
                self._put(place, word)

    # ── the anime ─────────────────────────────────────────────────────────
    def _gives_away(self, card_id):
        """The anime has a word on the board in one of its titles."""
        titles = self.titles[card_id]
        return any(titles.gives_away(self.words[word]) for word in self.board)

    def _offer(self, avoid=()):
        """Anime for the Clue Giver: one from each popularity group (the nearest group, when one runs out), each the
        freshest on the pile from a franchise nobody's chosen yet this game, and none giving a board word away.
        Offered ones go to the bottom of the pile, so the next giver sees others. None from the franchises of avoid
        (card ids): a re-roll's old ones."""
        offers, taken = [], set()
        for card_id in avoid:
            taken |= self.cards[card_id].franchises
        for tier in range(OFFERS):
            card_id = self._freshest(tier, self.dealt | taken)
            if card_id is None:
                break
            offers.append(card_id)
            taken |= self.cards[card_id].franchises
        if len(offers) < OFFERS and self.dealt:       # nearly every franchise chosen: all back in
            self.dealt = set()
            return self._offer(avoid)
        self.deck = offers + [card_id for card_id in self.deck if card_id not in offers]
        self.rng.shuffle(offers)
        return offers

    def _freshest(self, tier, blocked):
        """The card nearest the top of the pile in the popularity group nearest tier, from none of the blocked
        franchises and giving no board word away."""
        best = None
        for card_id in reversed(self.deck):
            card = self.cards[card_id]
            if card.franchises & blocked:
                continue
            distance = abs(card.tier - tier)
            if (best is None or distance < best[0]) and not self._gives_away(card_id):
                best = (distance, card_id)
                if not distance:
                    break
        return best[1] if best else None

    # ── turns ─────────────────────────────────────────────────────────────
    def _start_turn(self, now):
        eligible = self._active()
        if len(eligible) < self.MIN_PLAYERS:
            return
        if self._limits_reached():
            self.finish(now)
            return
        self._refresh_board()
        if self._scheduled_turn_player in self.rotation:
            index = self.rotation.index(self._scheduled_turn_player) + 1
            order = self.rotation[index:] + self.rotation[:index]
        else:
            order = self.rotation
        self.giver = self._scheduled_turn_player = next(key for key in order if key in eligible)
        self._deal_round_players(eligible)
        self.offers = self._offer()
        self.rerolled = False
        self.anime, self.pair = None, ()
        self.picks, self.found, self.results, self.scored = {}, {}, {}, False
        self.turn += 1
        self._mark_played(eligible)
        self._set_phase("clue", now, setting="clue")

    def _turn_role_players(self):
        return self.round_players

    def _on_turn_assigned(self, previous):
        """A new giver: fresh anime to choose from (the old giver saw these, and will now guess), and a re-roll of
        their own."""
        self.offers = self._offer()
        self.rerolled = False

    def guessers(self):
        """Everyone dealt into the round but the Clue Giver, in turn order."""
        return [key for key in self.round_players if key != self.giver]

    def _possible_words(self):
        return PICKS * len(self._scoring_players(self.guessers(), self.picks))

    def _giver_name(self):
        return self.seats[self.giver].name if self.giver in self.seats else "The Clue Giver"

    def _on_sit_out(self, key, now):
        if key == self.giver and self.phase == "clue":
            self._skip_turn(now, "Round skipped: the Clue Giver sat out.")     # nobody waits out the clue clock
            return True
        return False

    def _hurry(self, now):
        """Cut the clock short once every guesser has picked both words."""
        if self.paused or self.phase != "guess":
            return
        active = self._active()
        playing = [key for key in self.guessers() if key in active]
        end = now + ALL_IN_SECONDS
        if (playing and all(len(self.picks.get(key, ())) == PICKS for key in playing)
                and (self.deadline is None or self.deadline > end)):
            self.deadline = end
            self._touch()

    # ── actions ───────────────────────────────────────────────────────────
    def submit(self, key, event, now):
        # Pausing only stops the clock: the Clue Giver can still give the clue, and guessers can still pick.
        if (key not in self.round_players or key not in self._active() or event.get("game") != self.id
                or event.get("turn") != self.turn or event.get("phase") != self.phase):
            return False
        if self.deadline is not None and self._clock(now) >= self.deadline:
            return False
        choice = event.get("choice")
        if self.phase == "clue":
            if (key != self.giver or event.get("role_revision", self.role_revision) != self.role_revision
                    or self._stale_deal(event)):
                return False
            if choice == REROLL:
                return self._can_reroll() and self._reroll(now, self._offer(self.offers))
            places = board_places(choice, len(self.board))
            if event.get("card") not in self.offers or places is None:
                return False
            self._choose(event["card"], places, self._clock(now))
            return True
        if self.phase != "guess" or key == self.giver or not isinstance(choice, str) or not choice.isdigit():
            return False
        place = int(choice)
        if place >= len(self.board):
            return False
        picks = self.picks.setdefault(key, [])
        if place in picks:
            picks.remove(place)
        else:
            picks.append(place)
            del picks[:-PICKS]          # a third pick replaces the oldest
        if not picks:
            del self.picks[key]
        self.seats[key].played = True
        self._hurry(now)
        self._touch()
        return True

    def _choose(self, card_id, places, now):
        """The clue is in: everyone else sees the anime and guesses."""
        self.anime, self.pair = card_id, places
        self.dealt |= self.cards[card_id].franchises
        self.used_keys.append(card_id)
        self.status = ""
        self.seats[self.giver].played = True
        self._set_phase("guess", now, setting="guess")

    # ── the clock ─────────────────────────────────────────────────────────
    def advance(self, now):
        if self.paused:
            self.pause(now)
        if self.phase == "lobby":
            if self._lobby_start(now):      # the host's start: a countdown, or at once if it's counting
                self._start_turn(now)
        elif self.phase == "waiting":
            self._start_turn(now)
        elif self.phase == "clue":          # no clue in time: on to the next player
            self._skip_turn(now, f"Round skipped: {self._giver_name()} didn’t give a clue.")
        elif self.phase == "guess" and not self.picks:      # nobody picked: the pair stays on the board, a secret
            self._skip_turn(now, "Round skipped: nobody picked.")
        elif self.phase == "guess":
            count = sum(len(picks) for picks in self.picks.values())
            self._set_phase("reveal", now, token_flight(count) + TOKENS_LINGER)     # the picks fly to the words
        elif self.phase == "reveal":
            self._score()
            self._set_phase("answer", now, setting="answer")
        elif self.phase == "answer":
            self._set_phase("recap", now, RECAP_SECONDS)
        elif self.phase == "recap":
            if self._limits_reached():
                self.finish(now)
            else:
                self._next_turn(now)

    def _score(self):
        """Score the round (once)."""
        if self.scored:
            return
        settings = self.settings
        pair = set(self.pair)
        self.found = {key: len(pair & set(picks)) for key, picks in self.picks.items()}
        results = Counter({key: count * settings.word for key, count in self.found.items() if count})
        for key, count in self.found.items():
            if count == PICKS:
                results[key] += settings.both
        found = sum(self.found.values())
        if found:
            results[self.giver] += quarter_points(found, self._possible_words(), settings.giver)
        self.results = {key: points for key, points in results.items() if points}
        for key, points in self.results.items():
            if key in self.seats:
                self._give(key, points)
        self.scored = True
        self.rounds += 1

    def finish(self, now):
        if self.phase == "finished":
            return
        if self.pair and self.phase in ("reveal", "answer"):     # the picks are in: they still score
            self._score()
        self.paused = False
        self.pause_time = None
        self._set_phase("finished", now)

    # ── what everyone sees ────────────────────────────────────────────────
    def phase_status(self):
        """Return (names asked to act, names who have) for the scoreboard's ? and check marks."""
        active = self._active()
        if self.phase == "clue":
            return ({self.seats[self.giver].name} if self.giver in self.seats else set()), set()
        if self.phase != "guess":
            return set(), set()
        asked = [key for key in self.guessers() if key in active]
        done = [key for key in asked if len(self.picks.get(key, ())) == PICKS]
        return {self.seats[key].name for key in asked}, {self.seats[key].name for key in done}

    def turn_record(self):
        """The round for the session log, once it's been scored."""
        if not self.scored:
            return None
        name = {key: self.seats[key].name for key in self.seats}
        card = self.cards[self.anime]
        return {
            "turn": self.rounds,
            "giver": name.get(self.giver),
            "guessers": self._possible_words() // PICKS,
            # Nested on purpose: a top-level "filename" would count the round as a played theme.
            "anime": {"title": card.title, "entry": card.metadata_entry},
            "words": [self.board[place] for place in self.pair],
            "picks": {name[key]: [self.board[place] for place in picks] for key, picks in self.picks.items()
                      if key in name},
            "points": {name[key]: points for key, points in self.results.items() if key in name},
        }

    def card_view(self, card_id):
        card = self.cards[card_id]
        return {"id": card.id, "title": card.title, "cover": card.cover}

    def rules_samples(self):
        """For the lobby's pictures, picked once: three anime to choose from (well known, middling, obscure), the
        first with two words it has as tags or genres, on a small board of words it doesn't (none in its titles)."""
        if self.samples is None:
            rng = random.Random()
            cards = list(self.cards.values())
            rng.shuffle(cards)
            cards.sort(key=lambda card: card.tier)
            self.samples = {}
            for card in cards:
                titles = self.titles[card.id]
                fitting = [word for word in self.words.values() if fits_tag(word, card.tags)]
                pair = [word for word in fitting if not titles.gives_away(word)]
                others = [word for word in self.words.values() if word not in fitting and not titles.gives_away(word)]
                if len(pair) < 2 or len(others) < SAMPLE_BOARD - 2:
                    continue
                board = rng.sample(pair, 2) + rng.sample(others, SAMPLE_BOARD - 2)
                found = {board[0].text, board[1].text}
                rng.shuffle(board)
                offers = [card] + [rng.choice(group) for tier in (1, 2)
                                   if (group := [other for other in cards if other.tier == tier and other is not card])]
                self.samples = {"anime": self.card_view(card.id), "offers": [offer.title for offer in offers],
                                "board": [word.text for word in board],
                                "pair": [place for place, word in enumerate(board) if word.text in found]}
                break
        return self.samples

    def player_view(self, now, key, host=False):
        return self.view(now, key)

    def view(self, now, key=None):
        active = self._active()
        name = {player: seat.name for player, seat in self.seats.items()}
        phase = self.phase
        shown = phase in ("clue", "guess", "reveal", "answer")
        answered = phase in ("answer", "recap", "finished") and self.scored
        giver = key is not None and key == self.giver
        dealt = key in self.round_players
        guessing = [player for player in self.guessers() if player in active]
        players = [{"seat": self.rotation.index(player), "name": name[player], "giver": player == self.giver,
                    "picked": len(self.picks.get(player, ())),
                    "found": self.found.get(player, 0) if answered and player != self.giver else None,
                    "points": self.results.get(player, 0) if answered else None}
                   for player in self.round_players if player in name] if shown else []
        out = self.anime is not None and (phase in ("guess", "reveal", "answer", "recap")
                                          or (phase == "finished" and self.scored))
        return {
            **self._base_view(now, key),
            "board": [{"word": word, "new": word in self.fresh} for word in self.board] if shown else [],
            **({"replaced_words": self.fresh.copy()} if phase == "clue" and key is None and self.fresh else {}),
            "giver": name.get(self.giver) if shown or phase == "recap" else None,
            "role": ("giver" if giver else "guesser") if dealt and shown else None,
            "anime": self.card_view(self.anime) if out else None,
            # The three anime are the giver's alone, and so are their two words until the answer.
            "offers": [self.card_view(card_id) for card_id in self.offers] if giver and phase == "clue" else [],
            "pair": list(self.pair) if self.pair and (answered or (giver and phase in ("guess", "reveal"))) else None,
            "players": players,
            "picks": [{"name": name[player], "places": list(picks)} for player, picks in self.picks.items()
                      if player in name] if phase in ("reveal", "answer") else [],
            "own_picks": list(self.picks.get(key, ())),
            "own_found": self.found.get(key) if answered else None,
            "words_found": sum(self.found.values()) if answered else None,
            "possible_words": self._possible_words() if answered else None,
            "found_both": [name[player] for player in self.round_players
                           if self.found.get(player) == PICKS and player in name] if answered else [],
            "awards": [{"name": name[player], "points": points} for player, points in self.results.items()
                       if player in name] if answered else [],
            "can_clue": giver and key in active and phase == "clue",
            "can_reroll": giver and key in active and phase == "clue" and self._can_reroll(),
            "deal": self.deal,
            "reroll": self.settings.reroll,
            "can_guess": dealt and not giver and key in active and phase == "guess",
            "ready": sum(len(self.picks.get(player, ())) == PICKS for player in guessing),
            "guessing": len(guessing),
            "scoring": {"word": self.settings.word, "both": self.settings.both, "giver": self.settings.giver,
                        "share_tiers": quarter_points_text(self.settings.giver)},
            "waiting_for": [name[player] for player in self.round_players if player in active and player in name
                            and ((phase == "clue" and player == self.giver)
                                 or (phase == "guess" and player != self.giver
                                     and len(self.picks.get(player, ())) < PICKS))],
            "playing": self.anime if out and phase != "finished" else None,
            "last_turn": phase == "recap" and self._limits_reached(),
            "rules_samples": self.rules_samples() if key is None and phase == "lobby" else None,
            "seats": [{"name": self.seats[player].name} for player in self.rotation
                      if player in active and phase == "lobby"],
            "standings": self._standings_view(key, Counter(self.results) if phase in ("answer", "recap") else None),
        }
