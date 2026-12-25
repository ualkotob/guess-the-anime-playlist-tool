"""Rules for Imposter: a grid of 15 anime that share a theme; everyone but the imposter knows which one is
the secret, everyone gives a one-word clue, then the room votes on who the imposter is.

A round with fewer than two clues, or fewer than two votes, is skipped, uncounted (the imposter stays a secret)."""

from collections import Counter, deque
from dataclasses import dataclass
import random

from _app_scripts.queue_round import party_history
from _app_scripts.queue_round.party_game import (  # noqa: F401  (the clue rules, re-exported)
    CLUE_LENGTH, RECAP_SECONDS, PartyGame, clue_problem, token_flight, words_of,
)


TITLE = "Imposter"
MIN_PLAYERS = 3
GRID = 15               # 3 rows of 5: suits a widescreen TV with clues at either side
SAMPLE_GRID = 5         # the lobby's grid: a row of 5
CLUES_ALL_IN = 3        # grace once every clue is in
VOTES_ALL_IN = 5        # ...and once every vote is in (votes can still change)
CLUE_STEP = 2.4         # each clue's moment in the spotlight, before it moves to its player's place
VOTES_LINGER = 1.5      # every vote on its player, before the accusation
ACCUSE_SECONDS = 2.8    # "Ramun_Flame is…"
VERDICT_SECONDS = 3.5   # "…the Imposter!"
GUESS_BUILD_SECONDS = 2.8  # suspense before the selected anime is shown
GUESS_REVEAL_SECONDS = 3.2  # spotlight the guess before judging it
ANSWER_SECONDS = 7      # the secret anime, and how the round went
RECENT_THEMES = 25      # themes not used again for this many rounds
KIND_WEIGHTS = {"tag": 5, "studio": 3, "year": 1, "artist": 1, "source": 0.6}     # how often each kind of theme comes up


def tokens_seconds(count):
    return token_flight(count) + VOTES_LINGER if count else VOTES_LINGER


@dataclass(frozen=True)
class Settings:
    clue: int = 45          # seconds to write a clue
    vote: int = 60          # seconds to discuss and vote
    guess: int = 30         # seconds for a caught imposter's last chance
    rounds: int = 0         # the game ends after this many rounds; 0 for no limit
    target: int = 0         # ...or once someone reaches this score; 0 for none
    tiebreak: bool = False  # a tie for the lead at the end plays on, a round at a time, until someone's ahead
    found: int = 1          # an innocent who voted for the imposter
    caught: int = 2         # every innocent, when the imposter is caught and guesses wrong
    guessed: int = 3        # a caught imposter who guesses the anime
    escaped: int = 4        # an imposter who isn't caught
    unseen: int = 5         # ...without a single vote
    tie_accuses_imposter: bool = True  # a tied highest vote catches the Imposter if they are among the leaders


@dataclass(frozen=True)
class Card:
    id: str
    title: str
    cover: str
    tier: int = 0           # popularity group (easy, medium, hard)
    series: str = ""        # one card per series on a grid
    tracks: tuple[str, ...] = ()
    metadata_entry: str | None = None
    clues: tuple[str, ...] = ()     # one-word tags and genres it has, for the lobby's sample clues


@dataclass(frozen=True)
class Theme:
    kind: str               # tag, studio, year, artist or source
    value: str
    label: str              # what the TV says, e.g. "Studio: MAPPA"
    cards: tuple[str, ...]  # every card that fits (from GRID or more series)


class Game(PartyGame):
    ACTION_PHASES = ("clue", "vote", "guess")     # the host can add time to these
    MIN_PLAYERS = MIN_PLAYERS
    ROUND_PHASES = ("waiting", "clue", "reveal", "vote", "verdict", "guess", "guess_build", "guess_reveal")
    OPENING_PHASES = ("clue",)

    def __init__(self, cards, themes, settings, *, rng=None, past=None):
        super().__init__(settings, rng=rng)
        self.cards = {card.id: card for card in cards}
        self.themes = list(themes)
        self.recent = deque(maxlen=RECENT_THEMES)
        self.past = past or {}      # {theme key: age} of themes the last games on this playlist used
        self.theme = None
        self.grid = []              # GRID card ids, in grid order
        self.secret = None          # the card everyone but the imposter knows
        self.round_players = []     # who was dealt into this round, in turn order
        self.imposter = None
        self.clues = {}             # player -> their word
        self.votes = {}             # player -> who they voted for
        self.reveal_index = -1      # the clue in the spotlight
        self.verdict_stage = None   # "tokens", "accuse", "verdict", possibly "escape"
        self.suspects = []           # tied leaders in their shuffled reveal order
        self.cleared = []            # suspects already revealed to be innocent
        self.accused = None         # the suspect currently being revealed
        self.accused_tied = False
        self.caught = False
        self.guess = None           # the card a caught imposter picked
        self.results = {}           # player -> points this round
        self.outcome = None         # "caught", "guessed", "escaped" or "unseen"
        self.samples = None         # the lobby's sample grid and clues (see rules_samples)

    def rules_samples(self):
        """For the lobby's pictures, picked once: a theme, five of its anime from different series (the best known
        it has) with the secret among them, two clues for the secret from its own tags, and the Imposter's bluff from
        another one's."""
        if self.samples is None:
            rng = random.Random()
            self.samples = {}
            themes = list(self.themes)
            rng.shuffle(themes)
            for theme in themes:
                said = {word.casefold() for word in words_of(f"{theme.value} {theme.label}")}

                def usable(card):
                    return [word for word in card.clues if word.casefold() not in said
                            and clue_problem(word, card.title) is None]
                cards = [self.cards[card_id] for card_id in theme.cards if card_id in self.cards]
                rng.shuffle(cards)
                cards.sort(key=lambda card: card.tier)
                grid, series = [], set()
                for card in cards:
                    if card.series not in series and len(grid) < SAMPLE_GRID:
                        grid.append(card)
                        series.add(card.series)
                secrets = [card for card in grid if len(usable(card)) >= 2]
                if len(grid) < SAMPLE_GRID or not secrets:
                    continue
                secret = secrets[0]
                clues = rng.sample(usable(secret)[:4], 2)
                bluffs = [word for card in grid if card is not secret for word in usable(card)
                          if word.casefold() not in {clue.casefold() for clue in usable(secret)}]
                if not bluffs:
                    continue
                rng.shuffle(grid)
                self.samples = {"theme": theme.label, "grid": [self.card_view(card.id) for card in grid],
                                "secret": secret.id, "clues": clues + [rng.choice(bluffs)]}
                break
        return self.samples

    def _round_limit(self):
        return self.settings.rounds

    # ── dealing ───────────────────────────────────────────────────────────
    @staticmethod
    def theme_key(theme):
        return f"{theme.kind}:{theme.value}"

    def _pick_theme(self):
        """A theme not used lately, its kind chosen by weight (descriptive tags most often). Themes no recent game
        on this playlist used come first, while there are enough of them to choose from."""
        fresh = [theme for theme in self.themes if (theme.kind, theme.value) not in self.recent] or self.themes
        if not fresh:
            return None
        fresh = party_history.rested(fresh, self.theme_key, self.past)
        kinds = sorted({theme.kind for theme in fresh})
        kind = self.rng.choices(kinds, weights=[KIND_WEIGHTS.get(kind, 1) for kind in kinds])[0]
        return self.rng.choice([theme for theme in fresh if theme.kind == kind])

    def _deal_grid(self, theme):
        """GRID cards from as many different series, taking popularity groups in turn so the grid is a mix."""
        by_series = {}
        for card_id in theme.cards:
            by_series.setdefault(self.cards[card_id].series or card_id, []).append(card_id)
        series = list(by_series)
        self.rng.shuffle(series)
        groups = {}
        for name in series:
            card_id = self.rng.choice(by_series[name])
            groups.setdefault(self.cards[card_id].tier, []).append(card_id)
        grid, order = [], sorted(groups)
        while len(grid) < GRID and any(groups.values()):
            for tier in order:
                if groups[tier] and len(grid) < GRID:
                    grid.append(groups[tier].pop())
        self.rng.shuffle(grid)
        return grid

    # ── turns ─────────────────────────────────────────────────────────────
    def _start_turn(self, now):
        eligible = self._active()
        if len(eligible) < self.MIN_PLAYERS:
            return
        if self._limits_reached():
            self.finish(now)
            return
        theme = self._pick_theme()
        if theme is None:
            self.finish(now)
            return
        self.recent.append((theme.kind, theme.value))
        self.used_keys.append(self.theme_key(theme))
        self.theme = theme
        self.grid = self._deal_grid(theme)
        self.secret = self.rng.choice(self.grid)
        self.round_players = [key for key in self.rotation if key in eligible]
        self.imposter = self.rng.choice(self.round_players)        # truly random: anyone, any round
        self.clues, self.votes, self.results = {}, {}, {}
        self.reveal_index, self.verdict_stage = -1, None
        self.suspects, self.cleared = [], []
        self.accused, self.caught, self.guess, self.outcome = None, False, None, None
        self.accused_tied = False
        self.turn += 1
        self._mark_played(eligible)
        self._set_phase("clue", now, setting="clue")

    def _in_round(self, key):
        return key in self.round_players and key in self._active()

    def _hurry(self, now):
        """Cut the clock short once every clue, or every vote, is in."""
        if self.paused or self.phase not in ("clue", "vote"):
            return
        playing = [key for key in self.round_players if key in self._active()]
        done, grace = (self.clues, CLUES_ALL_IN) if self.phase == "clue" else (self.votes, VOTES_ALL_IN)
        end = now + grace
        if playing and all(key in done for key in playing) and (self.deadline is None or self.deadline > end):
            self.deadline = end
            self._touch()

    def submit(self, key, event, now):
        # Pausing only stops the clock: players can still write, vote, or guess.
        if (not self._in_round(key) or event.get("game") != self.id or event.get("turn") != self.turn
                or event.get("phase") != self.phase):
            return False
        if self.deadline is not None and self._clock(now) >= self.deadline:
            return False
        if self.phase == "clue":
            secret_title = None if key == self.imposter else self.cards[self.secret].title
            if clue_problem(event.get("clue"), secret_title):
                return False
            self.clues[key] = event["clue"].strip()
        elif self.phase == "vote":
            seat = event.get("seat")
            if type(seat) is not int or not 0 <= seat < len(self.rotation):
                return False
            suspect = self.rotation[seat]
            if suspect == key or suspect not in self.round_players:
                return False
            self.votes[key] = suspect
        elif self.phase == "guess":
            if key != self.imposter or event.get("card") not in self.grid:
                return False
            self.guess = event["card"]
            self.seats[key].played = True
            self._set_phase("guess_build", self._clock(now), GUESS_BUILD_SECONDS)
            return True
        else:
            return False
        self.seats[key].played = True
        self._hurry(now)
        self._touch()
        return True

    def advance(self, now):
        if self.paused:
            self.pause(now)
        if self.phase == "lobby":
            if self._lobby_start(now):      # the host's start: a countdown, or at once if it's counting
                self._start_turn(now)
        elif self.phase == "waiting":
            self._start_turn(now)
        elif self.phase == "clue":
            if len(self.clues) < 2:         # nothing to compare: skip to a new grid
                self._skip_turn(now, "Round skipped: nobody gave a clue." if not self.clues
                                else "Round skipped: only one clue.")
            else:
                self._reveal_clue(now)
        elif self.phase == "reveal":
            self._reveal_clue(now)
        elif self.phase == "vote" and len(self.votes) < 2:     # too few to accuse anyone (or to slip past)
            self._skip_turn(now, "Round skipped: nobody voted." if not self.votes else "Round skipped: only one vote.")
        elif self.phase == "vote":
            self._verdict(now)
        elif self.phase == "verdict":
            self._next_verdict_stage(now)
        elif self.phase == "guess":
            self._answer(now)               # out of time: no guess
        elif self.phase == "guess_build":
            self._set_phase("guess_reveal", now, GUESS_REVEAL_SECONDS)
        elif self.phase == "guess_reveal":
            self._answer(now)
        elif self.phase == "answer":
            self._set_phase("recap", now, RECAP_SECONDS)
        elif self.phase == "recap":
            if self._limits_reached():
                self.finish(now)
            else:
                self._next_turn(now)

    def clue_order(self):
        """Players whose clues are shown, in turn order."""
        return [key for key in self.round_players if key in self.clues]

    def _reveal_clue(self, now):
        """The clues come up one at a time, each in the spotlight before it moves to its player."""
        self.reveal_index += 1
        if self.reveal_index < len(self.clue_order()):
            self._set_phase("reveal", now, CLUE_STEP)
        else:
            self._set_phase("vote", now, setting="vote")
            self._hurry(now)

    def _verdict(self, now):
        counts = Counter(self.votes.values())
        top = max(counts.values(), default=0)
        leaders = [key for key, count in counts.items() if count == top]
        self.suspects = leaders if len(leaders) == 1 or self.settings.tie_accuses_imposter else []
        self.accused_tied = len(self.suspects) > 1
        if self.accused_tied:
            self.rng.shuffle(self.suspects)
        self.cleared = []
        self.accused, self.caught = None, False
        self.verdict_stage = "tokens"
        self._set_phase("verdict", now, tokens_seconds(len(self.votes)))

    def _accuse_next(self, now):
        self.accused = self.suspects[len(self.cleared)] if len(self.cleared) < len(self.suspects) else None
        self.verdict_stage = "accuse"
        self._set_phase("verdict", now, ACCUSE_SECONDS)

    def _next_verdict_stage(self, now):
        if self.verdict_stage == "tokens":
            self._accuse_next(now)
        elif self.verdict_stage == "accuse":
            self.caught = self.accused is not None and self.accused == self.imposter
            if self.accused is not None and not self.caught:
                self.cleared.append(self.accused)
            self.verdict_stage = "verdict"
            self._set_phase("verdict", now, VERDICT_SECONDS)
        elif self.verdict_stage == "verdict" and self.accused_tied and not self.caught:
            if len(self.cleared) < len(self.suspects):
                self._accuse_next(now)
            else:
                self.accused = None
                self.verdict_stage = "escape"
                self._set_phase("verdict", now, VERDICT_SECONDS)
        elif self.caught and self.imposter in self._active():
            self._set_phase("guess", now, setting="guess")      # a last chance at the anime
        else:
            self._answer(now)

    def _answer(self, now):
        """Score the round and show the secret anime."""
        settings = self.settings
        innocents = [key for key in self.round_players if key != self.imposter]
        results = Counter()
        for voter, suspect in self.votes.items():
            if voter != self.imposter and suspect == self.imposter:
                results[voter] += settings.found
        if self.caught and self.guess == self.secret:
            self.outcome = "guessed"
            results[self.imposter] += settings.guessed
        elif self.caught:
            self.outcome = "caught"
            for key in innocents:
                results[key] += settings.caught
        elif self.imposter in self.votes.values():
            self.outcome = "escaped"
            results[self.imposter] += settings.escaped
        else:
            self.outcome = "unseen"
            results[self.imposter] += settings.unseen
        self.results = dict(results)
        for key, points in self.results.items():
            if points and key in self.seats:
                self._give(key, points)
        self.rounds += 1
        self._set_phase("answer", now, ANSWER_SECONDS)

    def finish(self, now):
        if self.phase == "finished":
            return
        if self.phase in ("guess_build", "guess_reveal"):
            self._answer(now)  # the last guess is already locked in
        self.paused = False
        self.pause_time = None
        self._set_phase("finished", now)

    # ── what everyone sees ────────────────────────────────────────────────
    def phase_status(self):
        """Return (names asked to act, names who have) for the scoreboard's ? and check marks."""
        if self.phase not in ("clue", "vote"):
            return set(), set()
        done = self.clues if self.phase == "clue" else self.votes
        asked = [key for key in self.round_players if key in self._active()]
        return {self.seats[key].name for key in asked}, {self.seats[key].name for key in done if key in self.seats}

    def turn_record(self):
        """The round for the session log, once it's been scored."""
        if self.outcome is None:
            return None
        name = {key: self.seats[key].name for key in self.round_players}
        card = self.cards[self.secret]
        return {
            "turn": self.rounds,
            "theme": self.theme.label,
            # Nested on purpose: a top-level "filename" would count the round as a played theme.
            "anime": {"title": card.title, "entry": card.metadata_entry},
            "imposter": name[self.imposter],
            "clues": {name[key]: word for key, word in self.clues.items()},
            "votes": {name[key]: name[suspect] for key, suspect in self.votes.items()},
            "accused": name.get(self.accused) if self.accused else None,
            "accusations": [name[key] for key in self.cleared] + ([name[self.accused]] if self.caught else []),
            "outcome": self.outcome,
            "guess": self.cards[self.guess].title if self.guess else None,
            "points": {name[key]: points for key, points in self.results.items() if points},
        }

    def card_view(self, card_id):
        card = self.cards[card_id]
        return {"id": card.id, "title": card.title, "cover": card.cover}

    def view(self, now, key=None):
        active = self._active()
        dealt = key in self.round_players
        name = {player: self.seats[player].name for player in self.seats}
        after_verdict = ("guess", "guess_build", "guess_reveal", "answer", "recap")
        shown_phase = self.phase in ("clue", "reveal", "vote", "verdict") or self.phase in after_verdict
        answered = self.phase in ("answer", "recap", "finished") and self.outcome is not None
        accusation_shown = (self.phase == "verdict" and self.verdict_stage != "tokens") or self.phase in after_verdict
        suspect_judged = self.phase == "verdict" and self.verdict_stage == "verdict"
        verdict_done = (self.phase in after_verdict or self.phase == "verdict" and self.verdict_stage == "escape"
                        or suspect_judged and (self.caught or not self.accused_tied))
        order = self.clue_order()
        revealed = len(order) if self.phase not in ("clue", "reveal") else max(0, self.reveal_index + (self.phase == "reveal"))
        players = [{"seat": self.rotation.index(player), "name": name[player],
                    "clued": player in self.clues, "voted": player in self.votes,
                    "clue": self.clues[player] if player in order[:revealed] else None}
                   for player in self.round_players]
        role = None
        if dealt and shown_phase:
            role = "imposter" if key == self.imposter else "innocent"
        votes = ([{"voter": name[voter], "suspect": name[suspect]} for voter, suspect in self.votes.items()]
                 if self.phase == "verdict" or self.phase in after_verdict else [])
        return {
            **self._base_view(now, key),
            "theme": self.theme.label if self.theme and shown_phase else None,
            "grid": [self.card_view(card) for card in self.grid] if shown_phase else [],
            # The secret: to the innocents from the start, to everyone once the round is answered.
            "secret": self.secret if shown_phase and ((dealt and key != self.imposter) or answered) else None,
            "role": role,
            "players": players if shown_phase else [],
            "spotlight": name[order[self.reveal_index]]      # whose clue is in the spotlight
            if self.phase == "reveal" and 0 <= self.reveal_index < len(order) else None,
            "votes": votes,
            "own_clue": self.clues.get(key), "own_vote": name.get(self.votes.get(key)) if key in self.votes else None,
            "verdict_stage": self.verdict_stage if self.phase == "verdict" else None,
            "accused": name.get(self.accused) if accusation_shown and self.accused else None,
            "accused_tied": accusation_shown and self.accused_tied,
            "cleared": [name[player] for player in self.cleared] if accusation_shown else [],
            "imposter": name[self.imposter] if self.imposter and (verdict_done or self.phase == "finished") else None,
            "caught": self.caught if verdict_done or suspect_judged else None,
            "guess": self.guess if answered or self.phase == "guess_reveal" else None,
            "outcome": self.outcome if answered else None,
            "awards": [{"name": name[player], "points": points} for player, points in self.results.items()
                       if points and answered],
            "can_clue": dealt and key in active and self.phase == "clue",
            "can_vote": dealt and key in active and self.phase == "vote",
            "can_guess": key == self.imposter and self.phase == "guess",
            "clued": len(self.clues), "voted": len(self.votes),
            "tie_accuses_imposter": self.settings.tie_accuses_imposter,
            "scoring": {name: getattr(self.settings, name) for name in ("found", "caught", "guessed", "escaped", "unseen")},
            "waiting_for": [name[player] for player in self.round_players if player in active
                            and ((self.phase == "clue" and player not in self.clues)
                                 or (self.phase == "vote" and player not in self.votes))],
            "playing": self.secret if self.phase in ("answer", "recap") else None,     # its theme plays at the answer
            "last_turn": self.phase == "recap" and self._limits_reached(),
            "rules_samples": self.rules_samples() if key is None and self.phase == "lobby" else None,
            "seats": [{"name": self.seats[player].name} for player in self.rotation
                      if player in active and self.phase == "lobby"],
            "standings": self._standings_view(key, Counter(self.results) if self.phase in ("answer", "recap") else None),
        }
