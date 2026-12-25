"""Rules for Witness, after Unusual Suspects: a lineup of 12 anime characters, and one player, the witness, who
secretly knows which of them is the target. Four times a case the witness picks one of three questions about
personality ("Would they volunteer to be the decoy?") and answers yes or no. After each of the first three answers,
everyone else privately selects the 8, then 5, then 3 remaining suspects they want to keep. After the fourth, they name
the target from the suspects still in play, including ones they personally cut.

The lineup comes from the playlist, one character per franchise, taking the popularity groups in turn, each the
freshest on the playlist (by franchise, then by character) from a franchise not dealt yet this game. The target is
drawn at random: a witness given a choice would pick the face that stands out, and guessers would learn to suspect
the standouts. Names stay hidden during the case unless the names setting is on: the portraits are judged on looks,
as in Unusual Suspects.

The witness never sees anyone's cuts, so they pick the next question while the others cut; it's shown once the cut
closes. Each question gets a presentation before the next decision clock starts. A witness slow to answer gets a
clock of their own after the cut; a question they let run out goes unanswered, and the cutting carries on.

A portrait every guesser has cut steps into the spotlight with its name, its anime and its theme. After a pause for
suspense comes the verdict: an innocent returns to the lineup, or the target ends the case with no final guess.
When final guesses are in, wrong guesses are spotlit first, followed by the target. Every case ends with the full
lineup and all identities and verdicts visible.

Scoring, at the end of the case: a guesser scores for each completed selection while the target remains on their
shortlist, and earns a separate award for naming the target. The witness scores for the share of guessers who
name it, in quarters rounded up.

A case is a round: one witness's turn, round the table. A case the witness doesn't start (no first answer in time)
is skipped, uncounted, and so is one the witness leaves.
"""

from collections import Counter
from dataclasses import dataclass
import random

from _app_scripts.queue_round import party_history
from _app_scripts.queue_round.party_game import (
    ALL_IN_SECONDS, RECAP_SECONDS, PartyGame, quarter_points, quarter_points_text,
)


TITLE = "Witness"
MIN_PLAYERS = 2
LINEUP = 12             # portraits in a case: two rows of 6 on the screen
LETTERS = "ABCDEFGHIJKL"
CUTS = (4, 3, 2)        # portraits each guesser cuts after the first three answers, leaving 3 standing
QUESTIONS = len(CUTS) + 1
OFFERS = 3              # questions the witness chooses from, each from a different theme
TIERS = 3               # popularity groups, taken in turn as the lineup is dealt
MIN_CUTTERS = 2         # more than one guesser must agree on an exclusion in a group case
DONE = "done"           # the choice that locks a player's cuts (or final guess) in
YES, NO = "yes", "no"
SUSPENSE = 3.0          # a spotlit portrait waits this long for its verdict
RETURN_SECONDS = 2.5    # an innocent settles back into the lineup before play continues
QUESTION_SECONDS = 5.0   # time to read the question and answer as it settles into the case file
LINEUP_REVEAL_SECONDS = 6.0
SAMPLE_LINEUP = 6       # the lobby's pictures: a small lineup...
SAMPLE_KEPT = 3         # ...and the suspects one guesser keeps, the target among them
SPOTLIGHT_PHASES = ("spotlight", "verdict", "return")
CASE_PHASES = ("ask", "question", "cut", *SPOTLIGHT_PHASES, "guess")
REVEAL_PHASES = ("reveal", "lineup_reveal")


@dataclass(frozen=True)
class Settings:
    ask: int = 45           # seconds for the witness to pick a question and answer it, once everyone's waiting
    cut: int = 60           # seconds for each cut (cut to a few once everyone's locked in)
    guess: int = 45         # seconds to name the target
    verdict: int = 4        # seconds on a spotlit portrait's verdict, after the pause for suspense
    reveal: int = 10        # seconds on the target at the end of the case, with its theme
    names: bool = False     # show the characters' names and anime during the case
    rounds: int = 0         # the game ends after this many cases (one witness each); 0 for no limit
    target: int = 0         # ...or once someone reaches this score; 0 for none
    tiebreak: bool = False  # a tie for the lead at the end plays on, a case at a time, until someone's ahead
    safe: int = 1           # a guesser, for each completed selection with the target still on their shortlist
    named: int = 2          # a guesser who names the target
    witness: int = 1        # the witness, for each quarter of guessers who name the target (rounded up)


@dataclass(frozen=True)
class Suspect:
    id: str                 # "char:<anime key>:<name>": the playlist history's key for it too
    name: str
    cover: str              # the character's picture (AniList)
    anime: str              # the anime's title
    group: str              # the anime's key: one character per franchise in a lineup
    tracks: tuple = ()
    metadata_entry: str | None = None
    tier: int = 0           # popularity group: 0 well known, 1 middling, 2 obscure


def letter(place):
    return LETTERS[place] if 0 <= place < len(LETTERS) else str(place + 1)


class Game(PartyGame):
    DROP_IN_PHASES = ("ask", "question", "cut", "guess")
    DROP_IN_ACTION_PHASES = ("cut", "guess")
    ACTION_PHASES = ("ask", "cut", "guess")     # the host can add time to these
    MIN_PLAYERS = MIN_PLAYERS
    OPENING_PHASES = ("ask",)
    ROUND_PHASES = ("waiting", *CASE_PHASES)        # the case counts from the reveal on
    ROUND_NOUN = "case"
    TURN_ROLE = ("ask", "witness", "Witness")

    def __init__(self, cards, settings, *, questions=None, rng=None, past=None):
        super().__init__(settings, rng=rng)
        past = past or {}
        self.cards = {card.id: card for card in cards}
        groups = {}
        for card in cards:
            groups.setdefault(card.group, []).append(card.id)
        self.tier = {group: self.cards[ids[0]].tier for group, ids in groups.items()}
        # Dealt from the end: what the last games on this playlist used comes round last, anime and characters both.
        self.groups = {}
        for group, ids in groups.items():
            self.rng.shuffle(ids)
            self.groups[group] = party_history.freshest_last(ids, str, past)
        order = list(groups)
        self.rng.shuffle(order)
        self.deck = party_history.freshest_last(order, lambda group: f"anime:{group}", past)
        if questions is None:
            from _app_scripts.queue_round.witness_questions import QUESTIONS as questions
        self.questions = {qid: (theme, text) for qid, theme, text in questions}
        pile = list(self.questions)
        self.rng.shuffle(pile)
        self.pile = party_history.freshest_last(pile, lambda qid: f"q:{qid}", past)
        self.dealt = set()          # anime dealt this game, so they aren't dealt again until most have been
        self.witness = None
        self.round_players = []     # who was dealt into this case, in turn order
        self.lineup = []            # card ids, in their places
        self.target = None          # the target's place: the witness's secret
        self.offers = []            # question ids the witness chooses the next question from
        self.asked = []             # (question id or None for one let run out, "yes"/"no" or None), as shown
        self.pending = None         # (question id, answer): the next answer, given early, held until the cut closes
        self.cuts = {}              # guesser -> [places cut in each cut round]
        self.completed_cuts = {}    # guesser -> completed selection rounds (for partial-credit scoring)
        self.picks = {}             # guesser -> suspects selected to keep (or their final guess), in the order picked
        self.done = set()           # guessers who've locked their picks in
        self.guesses = {}           # guesser -> the place they named
        self.spotlights = []        # places stepping into the spotlight after this cut, in order
        self.spot_index = -1
        self.cleared = []           # places spotlit and found innocent, in order
        self.caught = False         # everyone cut the target: the case ended in the spotlight
        self.revealing_guesses = False
        self.playing = None         # the card whose theme plays: the latest spotlit, then the target
        self.results = {}           # player -> points this case
        self.scored = False
        self.samples = None         # the lobby's sample lineup and question (see rules_samples)

    def _round_limit(self):
        return self.settings.rounds

    def badge_name(self):
        """The witness, for the scoreboard's badge."""
        if self.phase in (*CASE_PHASES, *REVEAL_PHASES) and self.witness in self.seats:
            return self.seats[self.witness].name
        return None

    # ── the lineup and the questions ──────────────────────────────────────
    def _deal_lineup(self):
        """One character from each of LINEUP anime: the popularity groups in turn, each the freshest anime from a
        franchise not dealt yet this game (all back in once too few are left), then that anime's freshest character.
        Dealt ones go to the bottom of their piles."""
        chosen, counts = [], Counter()
        while len(chosen) < LINEUP:
            tier = min(range(TIERS), key=lambda group: (counts[group], group))
            group = self._freshest(tier, self.dealt | set(chosen))
            if group is None and self.dealt:
                self.dealt = set()          # nearly every anime dealt: all back in
                continue
            if group is None:
                break                       # too few anime (the deck has at least LINEUP)
            chosen.append(group)
            counts[self.tier[group]] += 1
        self.dealt |= set(chosen)
        self.deck = chosen + [group for group in self.deck if group not in chosen]
        lineup = []
        for group in chosen:
            pile = self.groups[group]
            card_id = pile.pop()
            pile.insert(0, card_id)
            lineup.append(card_id)
            self.used_keys.extend((f"anime:{group}", card_id))
        self.rng.shuffle(lineup)
        return lineup

    def _freshest(self, tier, blocked):
        """The anime nearest the top of the pile in the popularity group nearest tier, not blocked."""
        best = None
        for group in reversed(self.deck):
            if group in blocked:
                continue
            distance = abs(self.tier[group] - tier)
            if best is None or distance < best[0]:
                best = (distance, group)
                if not distance:
                    break
        return best[1] if best else None

    def _offer(self):
        """The witness's next three questions: the freshest ones, each from a different theme, none asked this case.
        Offered ones go to the bottom of the pile, so the next offers are others."""
        asked = {qid for qid, _answer in self.asked}
        offers, themes = [], set()
        for qid in reversed(self.pile):
            theme = self.questions[qid][0]
            if qid in asked or theme in themes:
                continue
            offers.append(qid)
            themes.add(theme)
            if len(offers) == OFFERS:
                break
        self.pile = offers + [qid for qid in self.pile if qid not in offers]
        return offers

    # ── turns ─────────────────────────────────────────────────────────────
    def _start_turn(self, now):
        eligible = self._active()
        if len(eligible) < self.MIN_PLAYERS:
            return
        if self._limits_reached():
            self.finish(now)
            return
        if self._scheduled_turn_player in self.rotation:
            index = self.rotation.index(self._scheduled_turn_player) + 1
            order = self.rotation[index:] + self.rotation[:index]
        else:
            order = self.rotation
        self.witness = self._scheduled_turn_player = next(key for key in order if key in eligible)
        self._deal_round_players(eligible)
        self.lineup = self._deal_lineup()
        self.target = self.rng.randrange(len(self.lineup))
        self.asked, self.pending = [], None
        self.offers = self._offer()
        self.cuts = {key: [] for key in self.guessers()}
        self.completed_cuts = {key: set() for key in self.guessers()}
        self.picks, self.done, self.guesses = {}, set(), {}
        self.spotlights, self.spot_index, self.cleared, self.caught = [], -1, [], False
        self.revealing_guesses = False
        self.playing = None
        self.results, self.scored = {}, False
        self.turn += 1
        self._mark_played(eligible)
        self._set_phase("ask", now, setting="ask")

    def _turn_role_players(self):
        return self.round_players

    def turn_assignment(self, now):
        # The witness can only be handed on before the first answer: the old one knows the target.
        return super().turn_assignment(now) if not self.asked else None

    def _on_turn_assigned(self, previous):
        """A new witness: a new target (the old witness knows this one, and will now guess), and their own
        questions."""
        self.target = self.rng.choice([place for place in range(len(self.lineup)) if place != self.target])
        self.pending = None
        self.offers = self._offer()
        self.cuts = {key: [] for key in self.guessers()}
        self.completed_cuts = {key: set() for key in self.guessers()}

    def guessers(self):
        """Everyone dealt into the case but the witness, in turn order."""
        return [key for key in self.round_players if key != self.witness]

    def _admit_round_players(self, now):
        arrivals = super()._admit_round_players(now)
        previous_cuts = max((len(cuts) for cuts in self.cuts.values()), default=0)
        for key in arrivals:
            # Earlier selections were missed, and cannot earn points retrospectively.
            self.cuts[key] = [[] for _ in range(previous_cuts)]
            self.completed_cuts[key] = set()
        return arrivals

    def _scoring_guessers(self):
        return self._scoring_players(self.guessers(), self.guesses)

    def _playing_guessers(self):
        active = self._active()
        return [key for key in self.guessers() if key in active]

    def _witness_name(self):
        return self.seats[self.witness].name if self.witness in self.seats else "The witness"

    def _on_sit_out(self, key, now):
        if key == self.witness and self.phase in CASE_PHASES and not self.revealing_guesses:
            self._skip_turn(now, "Case called off: the witness sat out.")
            return True
        return False

    def _hurry(self, now):
        """Call the case off if the witness has gone; cut the clock short once every guesser has locked in."""
        if self.phase in CASE_PHASES and not self.revealing_guesses and self.witness not in self._active():
            self._skip_turn(now, "Case called off: the witness left.")
            return
        if self.paused or self.phase not in ("cut", "guess"):
            return
        playing = self._playing_guessers()
        end = self._clock(now) + ALL_IN_SECONDS
        if playing and all(key in self.done for key in playing) and (self.deadline is None or self.deadline > end):
            self.deadline = end
            self._touch()

    def keep_options(self, key):
        """The portraits this guesser can still keep on their shortlist."""
        excluded = self._cut_by(key) | set(self.cleared)
        return [place for place in range(len(self.lineup)) if place not in excluded]

    def needed(self, key=None):
        """The size of the shortlist to select now, or one for the final guess."""
        if self.phase == "cut":
            size = len(self.lineup) - sum(CUTS[:len(self.asked)])
            return min(size, len(self.keep_options(key))) if key is not None else size
        return 1 if self.phase == "guess" else 0

    def _cut_by(self, key):
        return {place for places in self.cuts.get(key, ()) for place in places}

    def safe_cut_count(self, key):
        """Completed selections before ruling out the target, worth a point each by default."""
        safe = 0
        for index, places in enumerate(self.cuts.get(key, ())):
            if self.target in places:
                break
            if index in self.completed_cuts.get(key, ()):
                safe += 1
        return safe

    # ── actions ───────────────────────────────────────────────────────────
    def submit(self, key, event, now):
        # Pausing only stops the clock: the witness can still answer, and guessers can still pick.
        if (key not in self.round_players or key not in self._active() or event.get("game") != self.id
                or event.get("turn") != self.turn or event.get("phase") != self.phase):
            return False
        if self.deadline is not None and self._clock(now) >= self.deadline:
            return False
        if key == self.witness:
            return self._answer(event, now)
        if self.phase not in ("cut", "guess"):
            return False
        choice = event.get("choice")
        picks = list(self.picks.get(key, ()))
        need = self.needed(key)
        if choice == DONE:
            if len(picks) != need or key in self.done:
                return False
            self.done.add(key)
        elif isinstance(choice, str) and choice.isdigit() and len(choice) <= 2 and int(choice) < len(self.lineup):
            place = int(choice)
            if self.phase == "cut" and place not in self.keep_options(key):
                return False                # already ruled out or confirmed innocent
            if self.phase == "guess" and place in self.cleared:
                return False                # confirmed innocent by a spotlight
            if place in picks:
                picks.remove(place)
            elif need == 1:
                picks = [place]             # the final guess: a new one replaces the old
            elif len(picks) >= need:
                return False                # at the limit: drop one first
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

    def _answer(self, event, now):
        """The witness's question and answer: shown at once if everyone's waiting for it, otherwise held (and still
        theirs to change) until the cut and any spotlights are over."""
        qid, answer = event.get("question"), event.get("choice")
        if (event.get("role_revision", self.role_revision) != self.role_revision or qid not in self.offers
                or answer not in (YES, NO)):
            return False
        if self.phase == "ask":
            self._show(qid, answer, self._clock(now))
            return True
        if self.phase not in ("cut", *SPOTLIGHT_PHASES) or len(self.asked) >= QUESTIONS:
            return False
        self.pending = (qid, answer)
        self._touch()
        return True

    def _show(self, qid, answer, now):
        """A question and its answer go up: the next cut, or after the last, the final guess."""
        self.asked.append((qid, answer))
        self.pending = None
        if qid:
            self.used_keys.append(f"q:{qid}")
        self.seats[self.witness].played = True
        self.offers = self._offer() if len(self.asked) < QUESTIONS else []
        self.picks, self.done = {}, set()
        self.status = ""
        self._set_phase("question", now, QUESTION_SECONDS)

    # ── the clock ─────────────────────────────────────────────────────────
    def advance(self, now):
        if self.paused:
            self.pause(now)
        if self.phase == "lobby":
            if self._lobby_start(now):      # the host's start: a countdown, or at once if it's counting
                self._start_turn(now)
        elif self.phase == "waiting":
            self._start_turn(now)
        elif self.phase == "ask":
            if not self.asked:          # the case never started: on to the next witness
                self._skip_turn(now, f"Case skipped: {self._witness_name()} didn’t answer.")
            else:                       # a question let run out: the cutting carries on without it
                self._show(None, None, now)
        elif self.phase == "question":
            phase = "cut" if len(self.asked) < QUESTIONS else "guess"
            self._set_phase(phase, now, setting=phase)
        elif self.phase == "cut":
            self._close_cut(now)
        elif self.phase == "spotlight":
            self._set_phase("verdict", now, setting="verdict")
        elif self.phase == "verdict":
            self._after_verdict(now)
        elif self.phase == "return":
            self._next_spotlight(now)
        elif self.phase == "guess":
            self._close_guess(now)
        elif self.phase == "reveal":
            self._set_phase("lineup_reveal", now, LINEUP_REVEAL_SECONDS)
        elif self.phase == "lineup_reveal":
            self._set_phase("recap", now, RECAP_SECONDS)
        elif self.phase == "recap":
            if self._limits_reached():
                self.finish(now)
            else:
                self._next_turn(now)

    def _close_cut(self, now):
        """A completed shortlist rules out the unselected suspects. An incomplete shortlist keeps the previous one.
        Then each newly unanimous exclusion steps into the spotlight."""
        index = len(self.asked) - 1
        for key in self.guessers():
            picks = self.picks.get(key, ())
            available = self.keep_options(key)
            if available and len(picks) == self.needed(key):
                ruled_out = [place for place in available if place not in picks]
                self.completed_cuts[key].add(index)
            else:
                ruled_out = []
            self.cuts.setdefault(key, []).append(ruled_out)
        self.picks, self.done = {}, set()
        cutters = self._scoring_players(self.guessers(), {key for key, cuts in self.completed_cuts.items() if cuts})
        playing = [key for key in self._playing_guessers() if key in cutters]
        spotlit = set(self.cleared)
        # In a two-player case each of the sole guesser's exclusions is unanimous.
        if len(playing) >= MIN_CUTTERS or len(playing) == len(cutters) == 1:
            everyone = set.intersection(*(self._cut_by(key) for key in playing))
            self.spotlights = [place for place in sorted(everyone - spotlit)]
            self.rng.shuffle(self.spotlights)
        else:
            self.spotlights = []
        self.spot_index = -1
        self._next_spotlight(now)

    def _next_spotlight(self, now):
        if self.spot_index + 1 < len(self.spotlights):
            self.spot_index += 1
            self.playing = self.lineup[self.spotlights[self.spot_index]]
            self._set_phase("spotlight", now, SUSPENSE)
        else:
            self.spotlights, self.spot_index = [], -1
            self._next_question(now)

    def _after_verdict(self, now):
        place = self.spotlights[self.spot_index]
        if place == self.target:
            self.caught = not self.revealing_guesses
            self._reveal(now)
            return
        self.cleared.append(place)
        self._set_phase("return", now, RETURN_SECONDS)

    def _close_guess(self, now):
        """Reveal each distinct wrong guess, then the target, before awarding any points."""
        self.guesses = {key: picks[-1] for key, picks in self.picks.items() if picks}
        self.picks, self.done = {}, set()
        wrong = sorted(set(self.guesses.values()) - {self.target})
        self.rng.shuffle(wrong)
        self.spotlights = [*wrong, self.target]
        self.spot_index = -1
        self.revealing_guesses = True
        self._next_spotlight(now)

    def _next_question(self, now):
        """The witness's answer if it's in; otherwise everyone waits for it, on the witness's own clock."""
        if self.pending:
            self._show(*self.pending, now)
        else:
            self._set_phase("ask", now, setting="ask")

    def _reveal(self, now):
        self._score()
        self.playing = self.lineup[self.target]
        self.spotlights, self.spot_index = [], -1
        self.picks, self.done = {}, set()
        self._set_phase("reveal", now, setting="reveal")

    def _score(self):
        """Score the case once: safe selections, a correct final guess, and the witness's share."""
        if self.scored:
            return
        settings = self.settings
        results = Counter()
        guessers = self.guessers()
        named = 0
        for key in guessers:
            results[key] += self.safe_cut_count(key) * settings.safe
            if self.guesses.get(key) == self.target:
                results[key] += settings.named
                named += 1
        results[self.witness] += quarter_points(named, len(self._scoring_guessers()), settings.witness)
        self.results = {key: points for key, points in results.items() if points}
        for key, points in self.results.items():
            if key in self.seats:
                self._give(key, points)
        self.scored = True
        self.rounds += 1

    def finish(self, now):
        if self.phase == "finished":
            return
        if self.phase == "guess" or (self.phase == "question" and len(self.asked) == QUESTIONS):
            # The final guesses are in as they stand: they still score.
            self.guesses = {key: picks[-1] for key, picks in self.picks.items() if picks}
            self._score()
        elif self.revealing_guesses:
            self._score()
        self.paused = False
        self.pause_time = None
        self._set_phase("finished", now)

    # ── what everyone sees ────────────────────────────────────────────────
    def phase_status(self):
        """Return (names asked to act, names who have) for the scoreboard's ? and check marks."""
        if self.phase == "ask":
            return ({self.seats[self.witness].name} if self.witness in self.seats else set()), set()
        if self.phase not in ("cut", "guess"):
            return set(), set()
        asked = self._playing_guessers()
        return {self.seats[key].name for key in asked}, {self.seats[key].name for key in asked if key in self.done}

    def _question_text(self, qid):
        return self.questions[qid][1] if qid else None

    def turn_record(self):
        """The case for the session log, once it's been scored."""
        if not self.scored:
            return None
        name = {key: self.seats[key].name for key in self.seats}
        target = self.cards[self.lineup[self.target]]
        return {
            "turn": self.rounds,
            "witness": name.get(self.witness),
            "guessers": len(self._scoring_guessers()),
            "safe_cuts": {name[key]: self.safe_cut_count(key) for key in self.guessers() if key in name},
            # Nested on purpose: a top-level "filename" would count the case as a played theme.
            "target": {"name": target.name, "anime": target.anime, "entry": target.metadata_entry},
            "questions": [[self._question_text(qid), answer] for qid, answer in self.asked],
            "cleared": [self.cards[self.lineup[place]].name for place in self.cleared],
            "caught": self.caught,
            "guesses": {name[key]: self.cards[self.lineup[place]].name for key, place in self.guesses.items()
                        if key in name},
            "points": {name[key]: points for key, points in self.results.items() if key in name},
        }

    def rules_samples(self):
        """For the lobby's pictures, picked once: a small lineup of well-known anime's characters (one each), its
        target, a question with its answer, and the suspects one guesser keeps."""
        if self.samples is None:
            rng = random.Random()
            groups = list(self.groups)
            rng.shuffle(groups)
            groups.sort(key=lambda group: self.tier[group])
            self.samples = {}
            if len(groups) >= SAMPLE_LINEUP and self.questions:
                lineup = [self.card_view(rng.choice(self.groups[group])) for group in groups[:SAMPLE_LINEUP]]
                rng.shuffle(lineup)
                target = rng.randrange(SAMPLE_LINEUP)
                others = rng.sample([place for place in range(SAMPLE_LINEUP) if place != target], SAMPLE_KEPT - 1)
                self.samples = {"lineup": lineup, "target": target, "kept": sorted([target, *others]),
                                "question": self.questions[rng.choice(sorted(self.questions))][1],
                                "answer": rng.choice((YES, NO))}
        return self.samples

    def card_view(self, card_id):
        card = self.cards[card_id]
        return {"id": card.id, "title": card.name, "cover": card.cover, "name": card.name, "anime": card.anime}

    def portrait(self, place, known=False):
        """A portrait in the lineup. Its name and anime (and its card id, which holds the name) only once known: the
        names setting, a spotlight, or the reveal."""
        card = self.cards[self.lineup[place]]
        known = known or self.settings.names
        view = {"place": place, "letter": letter(place), "cover": card.cover,
                "id": card.id if known else f"suspect:{self.id}:{self.turn}:{place}",
                "title": card.name if known else f"Suspect {letter(place)}",
                "name": card.name if known else None, "anime": card.anime if known else None}
        return view

    def player_view(self, now, key, host=False):
        return self.view(now, key)

    def view(self, now, key=None):
        active = self._active()
        name = {player: seat.name for player, seat in self.seats.items()}
        phase = self.phase
        in_case = phase in (*CASE_PHASES, *REVEAL_PHASES)
        revealed = phase in (*REVEAL_PHASES, "recap") or (phase == "finished" and self.scored)
        full_lineup = phase == "lineup_reveal"
        witness = key is not None and key == self.witness
        dealt = key in self.round_players
        guessing = dealt and not witness
        spot = self.spotlights[self.spot_index] if phase in SPOTLIGHT_PHASES else None
        lineup = []
        if in_case:
            for place in range(len(self.lineup)):
                known = full_lineup or place in self.cleared or place == spot or (revealed and place == self.target)
                lineup.append({**self.portrait(place, known),
                               "cleared": place in self.cleared or (full_lineup and place != self.target),
                               "target": revealed and place == self.target})
        asked = [{"number": number, "text": self._question_text(qid), "answer": answer}
                 for number, (qid, answer) in enumerate(self.asked, 1)] if in_case else []
        spotlight = None
        if spot is not None:
            spotlight = {**self.portrait(spot, True),
                         "verdict": ("culprit" if spot == self.target else "innocent") if phase != "spotlight" else None}
            if self.revealing_guesses:
                spotlight["named_by"] = [name[player] for player in self.guessers()
                                         if self.guesses.get(player) == spot and player in name]
        reveal = None
        if revealed and self.lineup:
            cut_by = []
            for player in self.guessers():
                for number, places in enumerate(self.cuts.get(player, ()), 1):
                    if self.target in places and player in name:
                        cut_by.append({"name": name[player], "round": number})
            reveal = {**self.portrait(self.target, True), "caught": self.caught, "cut_by": cut_by,
                      "guessers": len(self._scoring_guessers()),
                      "named_by": [name[player] for player in self.guessers()
                                   if self.guesses.get(player) == self.target and player in name]}
        players = [{"name": name[player], "done": player in self.done}
                   for player in self.guessers() if player in name and player in active] if phase in ("cut", "guess") else []
        own_cuts = [list(places) for places in self.cuts.get(key, ())] if guessing and in_case else []
        waiting = []
        if phase == "ask" and self.witness in name:
            waiting = [name[self.witness]]
        elif phase in ("cut", "guess"):
            waiting = [name[player] for player in self._playing_guessers() if player not in self.done]
        return {
            **self._base_view(now, key),
            "witness": name.get(self.witness) if in_case or phase == "recap" else None,
            "role": ("witness" if witness else "guesser") if dealt and in_case else None,
            "lineup": lineup,
            "asked": asked,
            "questions": QUESTIONS,
            "cuts": list(CUTS),
            "need": self.needed(key) if guessing else self.needed(),
            "keep_options": self.keep_options(key) if guessing and phase == "cut" else [],
            "cut_number": len(self.asked) if phase == "cut" else None,
            "spotlight": spotlight,
            "revealing_guesses": self.revealing_guesses,
            "reveal": reveal,
            "players": players,
            # The witness's alone: the target, the questions to choose from, and an answer given early.
            "secret": self.portrait(self.target, True) if witness and in_case and not revealed else None,
            "offers": [{"id": qid, "theme": self.questions[qid][0], "text": self.questions[qid][1]}
                       for qid in self.offers] if witness and phase in ("ask", "cut", *SPOTLIGHT_PHASES) else [],
            "pending": ({"id": self.pending[0], "answer": self.pending[1],
                         "text": self._question_text(self.pending[0])} if witness and self.pending else None),
            "can_ask": witness and key in active and (phase == "ask" or (phase in ("cut", *SPOTLIGHT_PHASES)
                                                                         and len(self.asked) < QUESTIONS)),
            "own_cuts": own_cuts,
            "own_picks": list(self.picks.get(key, ())),
            "own_guess": self.guesses.get(key) if revealed else None,
            "own_safe_cuts": self.safe_cut_count(key) if revealed and guessing else None,
            "locked": key in self.done,
            "can_cut": guessing and key in active and phase == "cut",
            "can_guess": guessing and key in active and phase == "guess",
            "joined_late": key in self.seats and not dealt and in_case,
            "ready": sum(player in self.done for player in self._playing_guessers()) if phase in ("cut", "guess") else 0,
            "guessing": len(self._playing_guessers()) if phase in ("cut", "guess") else 0,
            "awards": [{"name": name[player], "points": points} for player, points in self.results.items()
                       if player in name] if revealed else [],
            "own_points": self.results.get(key, 0) if revealed else None,
            "names": self.settings.names,
            "scoring": {"safe": self.settings.safe, "named": self.settings.named, "witness": self.settings.witness,
                        "share_tiers": quarter_points_text(self.settings.witness)},
            "waiting_for": waiting,
            "playing": self.playing if phase != "finished" else None,
            "last_turn": phase == "recap" and self._limits_reached(),
            "seats": [{"name": self.seats[player].name} for player in self.rotation
                      if player in active and phase == "lobby"],
            "standings": self._standings_view(key, Counter(self.results) if phase in (*REVEAL_PHASES, "recap") else None),
            "rules_samples": self.rules_samples() if key is None and phase == "lobby" else None,
        }
