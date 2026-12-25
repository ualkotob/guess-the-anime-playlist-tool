"""Rules for Fake Title: an obscure anime's cover (its title censored), everyone writes a fake title for it, then
everyone votes for the real one among the fakes. Finding the real title scores, and so does every player your
fake fools. With few players, real titles of other obscure anime join the fakes; the host can swap a cover they
recognise for another while everyone's writing (their page asks first once someone has written for it).

The reveal goes one title at a time, like Storyteller's: each title someone picked rises to the middle of the board,
who picked it joins it, a beat, then the verdict: whose fake it was, or the real title, last.

A round nobody plays is skipped, uncounted: no fakes written, or no votes."""

from collections import Counter
from dataclasses import dataclass
import difflib
import random
import re
import unicodedata

from _app_scripts.queue_round import party_history
from _app_scripts.queue_round.party_game import ALL_IN_SECONDS, RECAP_SECONDS, PartyGame


TITLE = "Fake Title"
MIN_PLAYERS = 2
DECK_MINIMUM = 5        # covers a game needs
SAMPLE_FAKES = ("Iron Lily", "Moon Over Tokyo", "Star Road", "Cherry Gate", "The Last Lighthouse",
                "Paper Moon Girls", "Rain City Rhapsody", "Blue Hour Academy")     # the lobby's made-up titles
HOUSE_MINIMUM = 3       # fewer fakes than this, and real titles of other obscure anime fill in
SAMPLE_RECENT = 30      # the lobby's sample cover: one of the covers the last games on the playlist showed latest
TITLE_LENGTH = 80       # characters in a fake title
# The reveal, in seconds: the titles someone picked, the least picked first, then the real title, each in turn:
REVEAL_LEAD = 0.6       # the titles as they were voted on, before the first comes up
RISE = 0.5              # a title rising from its row to the middle of the board
PICK_WAIT = 0.3         # ...then whoever picked it: their tokens fly up from under the board, one after another
PICK_STEP = 0.3         # (closer together with many)
PICK_MOVE = 0.6
PICK_NONE = 0.6         # (the real title nobody picked: "NOBODY PICKED IT")
SUSPENSE = 1.0          # a beat: real, or a fake?
VERDICT = 0.4           # the verdict landing
HOLD = 1.7              # ...and staying up, with the points
SETTLE = 0.5            # the title going back down into its row
REST_HOLD = 1.6         # after the real title, the fakes nobody picked are labelled, all at once
REVEAL_MOST = 32.0      # a longer reveal shortens the beat and the hold of each title (to half at most)
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


@dataclass(frozen=True)
class Settings:
    write: int = 75         # seconds to write a fake title
    vote: int = 60          # seconds to pick the real one
    result: int = 8         # seconds on the real title and cover, with its theme
    rounds: int = 0         # the game ends after this many rounds; 0 for no limit
    target: int = 0         # ...or once someone reaches this score; 0 for none
    tiebreak: bool = False  # a tie for the lead at the end plays on, a round at a time, until someone's ahead
    found: int = 2          # picking the real title
    fooled: int = 1         # for each player who picks your fake
    recent_years: int = 3   # the pool: nothing in the franchise from the last this many years...
    max_members: int = 20_000   # ...and its most-watched anime under this many MAL members...
    playlist_only: bool = False     # ...from the current playlist (or its filter) only, instead of every anime


@dataclass(frozen=True)
class Card:
    id: str                 # the MAL id
    title: str              # its official English title: the real one
    cover: str
    tracks: tuple[str, ...] = ()
    metadata_entry: str | None = None


def normalize(text):
    """A title for comparing: lowercase letters and digits, accents and a leading "the" dropped."""
    text = unicodedata.normalize("NFKD", str(text or ""))
    words = re.findall(r"[0-9a-z]+", "".join(char for char in text if not unicodedata.combining(char)).casefold())
    return " ".join(words[1:] if words[:1] == ["the"] and len(words) > 1 else words)


def too_close(fake, real):
    """A fake that's the real title, or nearly (a typo, an extra word): it can't be used."""
    fake, real = normalize(fake), normalize(real)
    if not fake or not real:
        return False
    if fake == real or difflib.SequenceMatcher(None, fake, real).ratio() >= .85:
        return True
    return len(real) >= 6 and real in fake      # the real title with a bit tacked on


def clean_title(text):
    """A written title tidied up, or None if it can't be used."""
    if not isinstance(text, str):
        return None
    text = " ".join(text.split())
    return text if 2 <= len(text) <= TITLE_LENGTH and normalize(text) else None


def pick_step(count):
    """Seconds between one picker's token setting off and the next."""
    return min(PICK_STEP, 1.5 / max(1, count))


def picks_time(count):
    """Seconds for a title's pickers to join it."""
    return PICK_WAIT + (count - 1) * pick_step(count) + PICK_MOVE if count else PICK_NONE


def reveal_plan(counts):
    """When each part of the reveal happens. counts: how many picked each title, in the order they're revealed.
    Returns ([{"count", "start", "picks", "suspense", "verdict", "hold", "settle", "end"}], when the reveal ends);
    the fakes nobody picked are labelled at the last title's "end". The TV board draws from the same plan."""
    fixed = sum(RISE + picks_time(count) + VERDICT + SETTLE for count in counts)
    flexible = (SUSPENSE + HOLD) * len(counts)
    room = REVEAL_MOST - REVEAL_LEAD - REST_HOLD - fixed
    scale = 1.0 if flexible <= room else max(.5, room / flexible)
    steps, at = [], REVEAL_LEAD
    for count in counts:
        step = {"count": count, "start": at, "picks": at + RISE}
        step["suspense"] = step["picks"] + picks_time(count)
        step["verdict"] = step["suspense"] + SUSPENSE * scale
        step["hold"] = step["verdict"] + VERDICT
        step["settle"] = step["hold"] + HOLD * scale
        step["end"] = at = step["settle"] + SETTLE
        steps.append(step)
    return steps, at + REST_HOLD


def reveal_time(counts):
    """Seconds the reveal takes, for titles picked this many times each (see reveal_plan)."""
    return reveal_plan(counts)[1]


class Game(PartyGame):
    DROP_IN_PHASES = ("write", "vote")
    DROP_IN_ACTION_PHASES = ("write", "vote")
    ACTION_PHASES = ("write", "vote")     # the host can add time to these
    MIN_PLAYERS = MIN_PLAYERS
    ROUND_PHASES = ("waiting", "write", "vote")
    OPENING_PHASES = ("write",)

    def __init__(self, cards, decoys, settings, *, rng=None, past=None):
        super().__init__(settings, rng=rng)
        self.cards = {card.id: card for card in cards}
        self.decoys = [title for title in dict.fromkeys(decoys) if clean_title(title)]   # other obscure titles
        deck = list(self.cards)
        self.rng.shuffle(deck)      # dealt from the end: covers the last games on this playlist used go first in line
        self.past = past or {}      # {card: age} of the covers the last games on this playlist showed
        self.deck = party_history.freshest_last(deck, str, self.past)
        self.tokens = {}            # card -> a random name for its censored cover, so it doesn't give the anime away
        self.card = self.upcoming = None
        self.upcoming = self._draw()    # the next cover, drawn early so its censored image is ready in time
        self.round_players = []
        self.fakes = {}             # player -> their fake title
        self.problems = {}          # player -> why their last fake was refused ("real" or "length")
        self.options = []           # at the vote: [{"id", "text", "authors", "real", "house"}], shuffled
        self.votes = {}             # player -> option id
        self.order = []             # the reveal: fakes someone picked, the least picked first, then the real title
        self.results = {}
        self.scored = False
        self.skipped = 0            # covers the host skipped this round
        self.samples = None         # the lobby's sample cover and fakes (see rules_samples)
        self.sample_card = None     # its card, out of the deck

    def _round_limit(self):
        return self.settings.rounds

    # ── dealing ───────────────────────────────────────────────────────────
    def _draw(self):
        if not self.deck:           # every cover's been used: round again, the current ones last
            self.deck = [card for card in self.cards if card not in (self.card, self.upcoming)]
            self.rng.shuffle(self.deck)
        return self.deck.pop() if self.deck else None

    def _deal(self, now):
        self.card = self.upcoming or self._draw()
        self.upcoming = self._draw()
        self.fakes, self.problems, self.options, self.votes, self.order = {}, {}, [], {}, []
        self.results, self.scored = {}, False
        self.turn += 1
        self.used_keys.append(self.card)
        self._set_phase("write", now, setting="write")

    def _start_turn(self, now):
        eligible = self._active()
        if len(eligible) < self.MIN_PLAYERS:
            return
        if self._limits_reached():
            self.finish(now)
            return
        self._deal_round_players(eligible)
        self.skipped, self.status = 0, ""
        self._mark_played(eligible)
        self._deal(now)

    def skip(self, now):
        """The host recognised the cover: another one, and everyone writes afresh."""
        if self.phase != "write":
            return False
        self.skipped += 1
        self.status = "The host swapped the cover for another."
        self._deal(now)
        return True

    def voters(self):
        return [key for key in self.round_players if key in self._active()]

    def _hurry(self, now):
        """Cut the clock short once everyone's written (or voted)."""
        if self.paused or self.phase not in ("write", "vote"):
            return
        done = self.fakes if self.phase == "write" else self.votes
        playing = self.voters()
        end = now + ALL_IN_SECONDS
        if playing and all(key in done for key in playing) and (self.deadline is None or self.deadline > end):
            self.deadline = end
            self._touch()

    def submit(self, key, event, now):
        # Pausing only stops the clock: everyone can still write and vote.
        if event.get("game") != self.id or event.get("turn") != self.turn or event.get("phase") != self.phase:
            return False
        if self.deadline is not None and self._clock(now) >= self.deadline:
            return False
        if self.phase == "write" and event.get("choice") == "skip":
            return bool(event.get("host")) and self.skip(self._clock(now))
        if key not in self.round_players or key not in self._active():
            return False
        if self.phase == "write":
            # A title that can't be used still counts as handled: their view says why, and the one they had
            # (if any) stays in.
            title = clean_title(event.get("clue"))
            if title is None:
                self.problems[key] = "length"
            elif too_close(title, self.cards[self.card].title):
                self.problems[key] = "real"
            else:
                self.fakes[key] = title
                self.problems.pop(key, None)
                self.seats[key].played = True
                self._hurry(now)
            self._touch()
            return True
        if self.phase == "vote":
            option = next((option for option in self.options if option["id"] == event.get("card")), None)
            if option is None or key in option["authors"]:
                return False
            self.votes[key] = option["id"]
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
        elif self.phase == "write" and not self.fakes:
            self._skip_turn(now, "Round skipped: nobody wrote a title.")
        elif self.phase == "write":
            self._open_vote(now)
        elif self.phase == "vote" and not self.votes:
            self._skip_turn(now, "Round skipped: nobody voted.")
        elif self.phase == "vote":
            self._reveal(now)
        elif self.phase == "reveal":
            self._score()
            self._set_phase("result", now, setting="result")
        elif self.phase == "result":
            self._set_phase("recap", now, RECAP_SECONDS)
        elif self.phase == "recap":
            if self._limits_reached():
                self.finish(now)
            else:
                self._next_turn(now)

    def _open_vote(self, now):
        """The fakes (the same fake from two players is one option, theirs together), extra real titles of other
        obscure anime if there are too few, and the real title, shuffled."""
        real = self.cards[self.card].title
        grouped = {}
        for key in self.round_players:
            if key in self.fakes:
                group = grouped.setdefault(normalize(self.fakes[key]), {"text": self.fakes[key], "authors": []})
                group["authors"].append(key)
        options = [{"text": group["text"], "authors": group["authors"], "real": False, "house": False}
                   for group in grouped.values()]
        taken = set(grouped) | {normalize(real)}
        decoys = [title for title in self.decoys if normalize(title) not in taken and not too_close(title, real)]
        for title in self.rng.sample(decoys, min(len(decoys), max(0, HOUSE_MINIMUM - len(options)))):
            options.append({"text": title, "authors": [], "real": False, "house": True})
        options.append({"text": real, "authors": [], "real": True, "house": False})
        self.rng.shuffle(options)
        for letter, option in zip(LETTERS, options):
            option["id"] = letter
        self.options = options
        self._set_phase("vote", now, setting="vote")

    def _reveal(self, now):
        """Only the fakes someone fell for get a moment of their own, then the real title."""
        picks = Counter(self.votes.values())
        fakes = sorted((option for option in self.options if not option["real"] and picks[option["id"]]),
                       key=lambda option: (picks[option["id"]], option["id"]))
        self.order = [option["id"] for option in fakes] + [option["id"] for option in self.options if option["real"]]
        self.rounds += 1
        self._set_phase("reveal", now, reveal_time([picks[option_id] for option_id in self.order]))

    def _score(self):
        """Finding the real title scores; every player who fell for a fake scores for whoever wrote it."""
        if self.scored:
            return
        by_id = {option["id"]: option for option in self.options}
        results = Counter()
        for voter, option_id in self.votes.items():
            option = by_id[option_id]
            if option["real"]:
                results[voter] += self.settings.found
            for author in option["authors"]:
                results[author] += self.settings.fooled
        self.results = {key: points for key, points in results.items() if points}
        for key, points in self.results.items():
            if key in self.seats:
                self._give(key, points)
        self.scored = True

    def finish(self, now):
        if self.phase == "finished":
            return
        if self.phase == "vote" and self.votes:     # the votes are in: they still count
            self.rounds += 1
            self._score()
        elif self.phase in ("reveal", "result"):
            self._score()
        self.paused = False
        self.pause_time = None
        self._set_phase("finished", now)

    # ── what everyone sees ────────────────────────────────────────────────
    def phase_status(self):
        """Return (names asked to act, names who have) for the scoreboard's ? and check marks."""
        if self.phase not in ("write", "vote"):
            return set(), set()
        done = self.fakes if self.phase == "write" else self.votes
        asked = self.voters()
        return {self.seats[key].name for key in asked}, {self.seats[key].name for key in asked if key in done}

    def turn_record(self):
        """The round for the session log, once it's been scored."""
        if not self.scored:
            return None
        name = {key: self.seats[key].name for key in self.round_players}
        by_id = {option["id"]: option for option in self.options}
        card = self.cards[self.card]
        return {
            "turn": self.rounds,
            # Nested on purpose: a top-level "filename" would count the round as a played theme.
            "anime": {"title": card.title, "entry": card.metadata_entry},
            "fakes": {name[key]: text for key, text in self.fakes.items()},
            "house": [option["text"] for option in self.options if option["house"]],
            "votes": {name[key]: by_id[option]["text"] for key, option in self.votes.items()},
            "found": [name[key] for key, option in self.votes.items() if by_id[option]["real"]],
            "skipped": self.skipped,
            "points": {name[key]: points for key, points in self.results.items()},
        }

    def token(self, card_id):
        if card_id not in self.tokens:
            self.tokens[card_id] = f"{self.rng.getrandbits(64):016x}"
        return self.tokens[card_id]

    def cover_key(self, card_id):
        """Where a card's censored cover is, for the board ("memory:", made by the session) and the phones."""
        return f"memory:censored:{self.token(card_id)}"

    def coming(self):
        """The cards whose censored covers should be ready: this one, the next, and the one after (a skip); in the
        lobby, the sample too."""
        sample = self.sample_card if self.phase == "lobby" else None
        return [card for card in (self.card, self.upcoming, *self.deck[-1:], sample) if card is not None]

    def rules_samples(self):
        """For the lobby's pictures, picked once: a cover the last games on this playlist showed lately, so its title
        is no new spoiler (with none, one from the far end of the deck), taken out of the deck so it doesn't come up
        this game (unless every other cover's used); and two made-up titles."""
        if self.samples is None:
            self.samples = {}
            seen = sorted((card for card in self.deck if card in self.past), key=self.past.get)[:SAMPLE_RECENT]
            spare = seen or self.deck[:max(1, len(self.deck) // 3)]
            if spare:
                rng = random.Random()
                self.sample_card = rng.choice(spare)
                self.deck.remove(self.sample_card)
                card = self.cards[self.sample_card]
                fakes = [title for title in SAMPLE_FAKES if title.casefold() != card.title.casefold()]
                self.samples = {"card": self.card_view(card.id), "title": card.title, "fakes": rng.sample(fakes, 2)}
        return self.samples

    def card_view(self, card_id, censored=True):
        """A card for the board and the phones: its censored cover under a random name while the round's on,
        the real one and its title once the title's out."""
        card = self.cards[card_id]
        if censored:
            return {"id": self.token(card_id), "title": "", "cover": self.cover_key(card_id)}
        return {"id": card.id, "title": card.title, "cover": card.cover}

    def player_view(self, now, key, host=False):
        return self.view(now, key, host=host)

    def view(self, now, key=None, host=False):
        active = self._active()
        name = {player: seat.name for player, seat in self.seats.items()}
        phase = self.phase
        playing = phase in ("write", "vote", "reveal", "result", "recap")
        revealed = phase in ("result", "recap", "finished") and self.scored
        reveal_on = phase in ("reveal", "result", "recap") or (phase == "finished" and self.scored)
        by_voter = {}
        for voter, option_id in self.votes.items():
            by_voter.setdefault(option_id, []).append(name[voter])
        options = []
        for option in self.options if phase in ("vote", "reveal", "result", "recap", "finished") else ():
            shown = {"id": option["id"], "text": option["text"]}
            if reveal_on:
                shown.update(authors=[name[author] for author in option["authors"]], real=option["real"],
                             house=option["house"], voters=by_voter.get(option["id"], []))
            options.append(shown)
        own_option = next((option["id"] for option in self.options if key in option["authors"]), None)
        done = self.fakes if phase == "write" else self.votes
        players = [{"seat": self.rotation.index(player), "name": name[player], "done": player in done,
                    "points": self.results.get(player, 0) if revealed else None}
                   for player in self.round_players] if playing else []
        dealt = key in self.round_players and key in active
        view = {
            **self._base_view(now, key),
            "card": self.card_view(self.card, censored=not revealed) if self.card and (playing or revealed) else None,
            "options": options,
            "order": self.order if reveal_on else [],
            "players": players,
            "written": sum(player in self.fakes for player in self.voters()),
            "voted": sum(player in self.votes for player in self.voters()),
            "playing_count": len(self.voters()),
            "own_fake": self.fakes.get(key),
            "fake_problem": self.problems.get(key) if phase == "write" else None,
            "own_option": own_option,
            "own_vote": self.votes.get(key),
            "dealt": dealt,     # in this round (not someone who joined after it was dealt)
            "rules_samples": self.rules_samples() if key is None and phase == "lobby" else None,
            "can_write": dealt and phase == "write",
            "can_vote": dealt and phase == "vote",
            "can_skip": bool(host) and phase == "write",
            "awards": [{"name": name[player], "points": points} for player, points in self.results.items()]
            if revealed else [],
            "playing": self.card if phase in ("result", "recap") and revealed else None,
            "scoring": {"found": self.settings.found, "fooled": self.settings.fooled},
            "last_turn": phase == "recap" and self._limits_reached(),
            "seats": [{"name": self.seats[player].name} for player in self.rotation
                      if player in active and phase == "lobby"],
            "standings": self._standings_view(key, Counter(self.results) if phase in ("result", "recap") else None),
        }
        if phase == "reveal":       # no clock over the reveal: how long it runs would tell how many titles are coming
            view["remaining"] = view["timer_duration"] = None
        return view
