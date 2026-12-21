"""Rules for Vibe Check: a word that isn't a fact ("Cozy", "Overrated", "Rainy Day") and a board of anime covers.
Everyone secretly picks the anime they link to the word, up to a set number, all at the same time. Then the picked
covers are revealed one at a time, in random order, each with its theme: a pick someone else also made scores, a pick
nobody else made loses points.

The covers come from the playlist, one per franchise, taking the popularity groups in turn (well known, middling,
obscure) so a board is a mix, each the freshest on the playlist from a franchise not dealt yet this game, and none
with the word in one of its titles (the title would make the pick for everyone; see plot_points_words). The words
come round freshest first too, across games on the playlist.

Each round has a new word, but only part of the board changes, as in Stella: the anime dealt longest ago (a row: half
the board, by default, so the rows take turns) flip over to new ones where they stand. The word is never one that an
anime staying on the board has in a title.

Picks can be changed until time's up. Locking in says you're done; changing a pick after that unlocks you again.
Once everyone dealt into the round has locked in, the clock cuts to a few seconds.

A round is one board. A round where fewer than two players pick is skipped, uncounted: nobody could match anyone.
Players who join while picks are open can play the current board.
"""

from collections import Counter
from dataclasses import dataclass

from _app_scripts.queue_round import party_history
from _app_scripts.queue_round.party_game import ALL_IN_SECONDS, RECAP_SECONDS, PartyGame
from _app_scripts.queue_round.plot_points_words import Titles, load_words


TITLE = "Vibe Check"
MIN_PLAYERS = 2
MIN_PICKERS = 2         # a round needs two players picking, or there's nobody to match
TIERS = 3               # popularity groups, taken in turn as the board is dealt
DONE = "done"           # the choice that locks a player's picks in
REVEAL_INTRO = 2.0      # a pause on the full board before the first reveal
REVEAL_BETWEEN = 2.5   # return to the board between individual reveals, as in Storyteller
REVEAL_SUMMARY = 6.0    # the whole board with every result, after the last reveal


@dataclass(frozen=True)
class Settings:
    pick: int = 75          # seconds to pick (cut to a few once everyone's locked in)
    most: int = 5           # the most covers a player can pick
    size: int = 14          # covers on the board: two even rows of 7 on the screen
    swap: int = 7           # covers that make way for new ones each round, the oldest first (a row, as in Stella)
    reveal: int = 6         # seconds on each picked cover, with its theme
    rounds: int = 0         # the game ends after this many rounds (boards); 0 for no limit
    target: int = 0         # ...or once someone reaches this score; 0 for none
    tiebreak: bool = False  # a tie for the lead at the end plays on, a round at a time, until someone's ahead
    shared: int = 1         # each pick someone else also made
    lone: int = 1           # taken off for each pick nobody else made


@dataclass(frozen=True)
class Card:
    id: str                 # "mal:<id>": the playlist history's key for it too
    title: str
    cover: str
    franchises: frozenset = frozenset()     # its series, so one franchise is dealt once a game
    names: tuple = ()       # the other titles it goes by: none may hold the word
    tracks: tuple = ()
    metadata_entry: str | None = None
    tier: int = 0           # popularity group: 0 well known, 1 middling, 2 obscure


@dataclass(frozen=True)
class Reveal:
    card: str               # the cover's card id
    pickers: tuple          # who picked it, in turn order
    awards: dict            # player -> points for this pick (negative for a lone one)


class Game(PartyGame):
    DROP_IN_PHASES = ("pick",)
    DROP_IN_ACTION_PHASES = ("pick",)
    ACTION_PHASES = ("pick",)     # the host can add time to these
    MIN_PLAYERS = MIN_PLAYERS
    ROUND_PHASES = ("waiting", "pick")     # the round counts from the reveal on

    def __init__(self, cards, settings, *, words=None, rng=None, past=None):
        super().__init__(settings, rng=rng)
        past = past or {}
        self.cards = {card.id: card for card in cards}      # the playlist's anime, one per franchise
        self.titles = {card.id: Titles((card.title, *card.names)) for card in cards}
        deck = list(self.cards)
        self.rng.shuffle(deck)      # dealt from the end: what the last games on this playlist used goes first in line
        self.deck = party_history.freshest_last(deck, str, past)
        if words is None:
            from _app_scripts.queue_round.vibe_check_word_list import WORDS
            words = load_words(WORDS)
        self.words = {word.text: word for word in words}
        pile = list(self.words)
        self.rng.shuffle(pile)      # dealt from the end too, so words from the last games come round last
        self.pile = party_history.freshest_last(pile, lambda text: self.words[text].key, past)
        self.dealt = set()          # franchises dealt this game, so they aren't dealt again until most have been
        self.word = None
        self.board = []             # card ids, in their places
        self.age = []               # the round each place's anime was dealt in, so the oldest make way first
        self.replaced = {}          # place -> the anime it had before this round, for the screen's flip
        self.round_players = []     # who was dealt into this round, in turn order
        self.picks = {}             # player -> places on the board they picked, in the order picked
        self.done = set()           # players who've locked their picks in
        self.reveals = []
        self.reveal_index = -1
        self.reveal_stage = None    # "intro", then "card" and "board" between picks, then "summary"
        self.results = Counter()    # player -> points this round, as the reveals give them out

    def _round_limit(self):
        return self.settings.rounds

    # ── the board ─────────────────────────────────────────────────────────
    def _next_word(self, staying=()):
        """The freshest word that none of the anime staying on the board has in a title (they'd make the pick for
        everyone); it goes under the pile, to come round much later."""
        index = next((index for index in range(len(self.pile) - 1, -1, -1)
                      if not any(self.titles[card_id].gives_away(self.words[self.pile[index]]) for card_id in staying)),
                     len(self.pile) - 1)
        word = self.pile.pop(index)
        self.pile.insert(0, word)
        self.used_keys.append(self.words[word].key)
        return word

    def _freshest(self, tier, blocked, word):
        """The card nearest the top of the pile in the popularity group nearest tier, from none of the blocked
        franchises and without the word in its titles."""
        best = None
        for card_id in reversed(self.deck):
            card = self.cards[card_id]
            if card.franchises & blocked:
                continue
            distance = abs(card.tier - tier)
            if (best is None or distance < best[0]) and not self.titles[card_id].gives_away(word):
                best = (distance, card_id)
                if not distance:
                    break
        return best[1] if best else None

    def _leaving(self):
        """The places whose anime make way this round: the `swap` dealt longest ago (a row, by default: the rows
        take turns), and any past the board's size if it's been made smaller."""
        size = self.settings.size
        kept = range(min(size, len(self.board)))
        oldest = sorted(kept, key=lambda place: (self.age[place], place))[:self.settings.swap]
        return set(oldest) | set(range(size, len(self.board)))

    def _deal_board(self, word, leaving=()):
        """The board for the word: the anime staying where they are, and new ones in the places that came free (and
        any new places, if the board's been made bigger). Each new one is the freshest from a franchise not dealt
        yet this game (all back in once too few are left), none giving the word away, from whichever popularity
        group the board has fewest of, so the mix stays even. Dealt ones go to the bottom of the pile."""
        word = self.words[word]
        size = self.settings.size
        board = [card_id if place not in leaving else None for place, card_id in enumerate(self.board[:size])]
        board += [None] * (size - len(board))
        staying = [card_id for card_id in board if card_id]
        taken = set().union(*(self.cards[card_id].franchises for card_id in staying))
        new = []
        while len(staying) + len(new) < size:
            counts = Counter(self.cards[card_id].tier for card_id in staying + new)
            tier = min(range(TIERS), key=lambda group: (counts[group], group))
            card_id = self._freshest(tier, self.dealt | taken, word)
            if card_id is None and self.dealt:
                self.dealt = set()          # nearly every franchise dealt: all back in
                continue
            if card_id is None:
                break                       # a small playlist: a smaller board
            new.append(card_id)
            taken |= self.cards[card_id].franchises
        self.dealt |= taken
        self.deck = new + [card_id for card_id in self.deck if card_id not in new]
        self.used_keys.extend(new)
        self.rng.shuffle(new)
        old, ages = self.board, self.age
        self.replaced = {}
        free = iter(new)
        for place, card_id in enumerate(board):
            if card_id is None:
                board[place] = next(free, None)
                if board[place] and place < len(old):
                    self.replaced[place] = old[place]       # flips over to its new anime on the screen
        self.age = [ages[place] if place < len(ages) and place not in leaving else self.turn
                    for place in range(len(board))]
        keep = [place for place, card_id in enumerate(board) if card_id]     # (a small playlist runs short)
        self.age = [self.age[place] for place in keep]
        return [board[place] for place in keep]

    # ── turns ─────────────────────────────────────────────────────────────
    def _start_turn(self, now):
        eligible = self._active()
        if len(eligible) < self.MIN_PLAYERS:
            return
        if self._limits_reached():
            self.finish(now)
            return
        leaving = self._leaving()
        self.word = self._next_word([card_id for place, card_id in enumerate(self.board) if place not in leaving])
        self.board = self._deal_board(self.word, leaving)
        self._deal_round_players(eligible)
        self.picks, self.done = {}, set()
        self.reveals, self.reveal_index, self.reveal_stage = [], -1, None
        self.results = Counter()
        self.turn += 1
        self._mark_played(eligible)
        self._set_phase("pick", now, setting="pick")

    def _next_turn(self, now, status=""):
        self.reveals, self.reveal_index, self.reveal_stage = [], -1, None
        super()._next_turn(now, status)

    def _pickers(self):
        """Everyone dealt into the round who's still playing, in turn order."""
        active = self._active()
        return [key for key in self.round_players if key in active]

    def _hurry(self, now):
        """Cut the clock short once everyone playing the round has locked in."""
        if self.paused or self.phase != "pick":
            return
        playing = self._pickers()
        end = self._clock(now) + ALL_IN_SECONDS
        if playing and all(key in self.done for key in playing) and (self.deadline is None or self.deadline > end):
            self.deadline = end
            self._touch()

    # ── actions ───────────────────────────────────────────────────────────
    def submit(self, key, event, now):
        """A tap on a cover picks it or unpicks it; DONE locks the picks in. Picks change until time's up, and
        changing one after locking in unlocks."""
        # Pausing only stops the clock: players can still pick.
        if (self.phase != "pick" or key not in self.round_players or key not in self._active()
                or event.get("game") != self.id or event.get("turn") != self.turn or event.get("phase") != "pick"):
            return False
        if self.deadline is not None and self._clock(now) >= self.deadline:
            return False
        choice = event.get("choice")
        picks = list(self.picks.get(key, ()))
        if choice == DONE:
            if not picks or key in self.done:
                return False
            self.done.add(key)
        elif isinstance(choice, str) and choice.isdigit() and len(choice) <= 2 and int(choice) < len(self.board):
            place = int(choice)
            if place in picks:
                picks.remove(place)
            elif len(picks) >= self.settings.most:
                return False                # at the limit: unpick one first
            else:
                picks.append(place)
            self.done.discard(key)
        else:
            return False
        if picks:
            self.picks[key] = picks
        else:
            self.picks.pop(key, None)
        self.seats[key].played = True
        self._hurry(now)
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
        elif self.phase == "pick":
            if sum(bool(self.picks.get(key)) for key in self.round_players) < MIN_PICKERS:
                self._skip_turn(now, "Round skipped: fewer than two players picked.")
                return
            self._prepare_reveals()
            self.rounds += 1
            self.reveal_stage = "intro"
            self._set_phase("reveal", now, REVEAL_INTRO)
        elif self.phase == "reveal":
            self._advance_reveal(now)
        elif self.phase == "recap":
            if self._limits_reached():
                self.finish(now)
            else:
                self._next_turn(now)

    def _prepare_reveals(self):
        """Every cover someone picked, in random order (so the lone picks aren't all first or last), with its points:
        each picker scores if two or more picked it, and loses points if they were alone."""
        settings = self.settings
        reveals = []
        for place, card_id in enumerate(self.board):
            pickers = tuple(key for key in self.round_players if place in self.picks.get(key, ()))
            if not pickers:
                continue
            points = settings.shared if len(pickers) > 1 else -settings.lone
            reveals.append(Reveal(card_id, pickers, {key: points for key in pickers} if points else {}))
        self.rng.shuffle(reveals)
        self.reveals = reveals

    def _advance_reveal(self, now):
        """intro -> card -> board -> card ... -> summary -> recap."""
        if self.reveal_stage in ("intro", "board") and self.reveal_index + 1 < len(self.reveals):
            self.reveal_index += 1
            self.reveal_stage = "card"
            self._award(self.reveals[self.reveal_index])
            self._set_phase("reveal", now, setting="reveal")
        elif self.reveal_stage in ("intro", "card"):
            last = self.reveal_index + 1 >= len(self.reveals)
            self.reveal_stage = "summary" if last else "board"
            self._set_phase("reveal", now, REVEAL_SUMMARY if last else REVEAL_BETWEEN)
        else:
            self.reveal_stage = None
            self._set_phase("recap", now, RECAP_SECONDS)

    def _award(self, reveal):
        """A cover's points, given as it's revealed, so the scoreboard never runs ahead of the screen."""
        for key, points in reveal.awards.items():
            self.results[key] += points
            if key in self.seats:
                self._give(key, points)

    def finish(self, now):
        if self.phase == "finished":
            return
        if self.phase == "reveal":
            for reveal in self.reveals[self.reveal_index + 1:]:     # covers not revealed yet still score
                self._award(reveal)
            self.reveal_index = len(self.reveals) - 1
        self.paused = False
        self.pause_time = None
        self._set_phase("finished", now)

    # ── what everyone sees ────────────────────────────────────────────────
    def phase_status(self):
        """Return (names asked to act, names who have) for the scoreboard's ? and check marks."""
        if self.phase != "pick":
            return set(), set()
        asked = self._pickers()
        return {self.seats[key].name for key in asked}, {self.seats[key].name for key in asked if key in self.done}

    def turn_record(self):
        """The round for the session log, once it's been revealed."""
        if not self.reveals or self.phase not in ("recap", "finished"):
            return None
        name = {key: self.seats[key].name for key in self.seats}
        results = Counter()
        for reveal in self.reveals:
            results.update(reveal.awards)
        return {
            "turn": self.rounds,
            "word": self.word,
            # Nested on purpose: a top-level "filename" would count the round as a played theme.
            "picked": [{"title": self.cards[reveal.card].title, "entry": self.cards[reveal.card].metadata_entry,
                        "by": [name[key] for key in reveal.pickers if key in name]} for reveal in self.reveals],
            "points": {name[key]: points for key, points in results.items() if key in name and points},
        }

    def card_view(self, card_id):
        card = self.cards[card_id]
        return {"id": card.id, "title": card.title, "cover": card.cover}

    def player_view(self, now, key, host=False):
        return self.view(now, key)

    def _shown(self):
        """The reveals the screen has shown so far."""
        if self.phase == "reveal" and self.reveal_stage != "summary":
            return self.reveals[:self.reveal_index + 1]
        return self.reveals if self.phase in ("reveal", "recap", "finished") else []

    def view(self, now, key=None):
        active = self._active()
        name = {player: seat.name for player, seat in self.seats.items()}
        phase, stage = self.phase, self.reveal_stage
        shown_round = phase in ("pick", "reveal")
        revealing = phase == "reveal"
        shown = self._shown()
        results = {reveal.card: reveal for reveal in shown}
        board = []
        if shown_round:
            for card_id in self.board:
                card = self.card_view(card_id)
                if revealing:
                    reveal = results.get(card_id)
                    if reveal:
                        card["picked"] = True
                        card["pickers"] = [name[player] for player in reveal.pickers if player in name]
                    elif stage == "summary":
                        card["picked"] = False     # only now do we know nobody picked it
                board.append(card)
        current = None
        if revealing and stage == "card" and 0 <= self.reveal_index < len(self.reveals):
            reveal = self.reveals[self.reveal_index]
            current = {**self.card_view(reveal.card), "place": self.board.index(reveal.card),
                       "pickers": [name[player] for player in reveal.pickers if player in name],
                       "points": next(iter(reveal.awards.values()), 0),
                       "number": self.reveal_index + 1, "of": len(self.reveals)}
        players = [{"seat": self.rotation.index(player), "name": name[player], "done": player in self.done,
                    "picked": len(self.picks.get(player, ()))}
                   for player in self.round_players if player in name
                   and (player in active or self.picks.get(player))] if shown_round else []
        last = self.reveals[self.reveal_index] if self.reveals and self.reveal_index >= 0 else None
        playing = last.card if last and phase in ("reveal", "recap") and stage != "intro" else None
        dealt = key in self.round_players
        own = self.picks.get(key, [])
        return {
            **self._base_view(now, key),
            "word": self.word if shown_round or phase == "recap" else None,
            "board": board,
            # The anime each new one replaced, for the screen to flip them over as the round opens.
            **({"replaced": {place: self.card_view(card_id) for place, card_id in self.replaced.items()}}
               if phase == "pick" and key is None and self.replaced else {}),
            "reveal_stage": stage if revealing else None,
            "reveal_count": len(self.reveals) if revealing else 0,
            "current": current,
            "players": players,
            "most": self.settings.most,
            "size": self.settings.size,
            "own_picks": list(own),
            "own_results": [{"place": self.board.index(reveal.card), "title": self.cards[reveal.card].title,
                             "points": reveal.awards.get(key, 0), "others": len(reveal.pickers) - 1}
                            for reveal in shown if key in reveal.pickers],
            "locked": key in self.done,
            "can_pick": dealt and key in active and phase == "pick",
            "joined_late": key in self.seats and not dealt and phase in ("pick", "reveal"),
            "ready": sum(player in self.done for player in self._pickers()) if phase == "pick" else 0,
            "picking": len(self._pickers()) if phase == "pick" else 0,
            "scoring": {field: getattr(self.settings, field) for field in ("shared", "lone")},
            "waiting_for": [name[player] for player in self._pickers() if player not in self.done]
            if phase == "pick" else [],
            "playing": playing,     # the latest revealed cover's theme carries through the round scores
            "last_turn": phase == "recap" and self._limits_reached(),
            "seats": [{"name": self.seats[player].name} for player in self.rotation
                      if player in active and phase == "lobby"],
            "standings": self._standings_view(key, self.results if phase in ("reveal", "recap") else None),
        }
