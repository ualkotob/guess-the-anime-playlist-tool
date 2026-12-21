"""Rules for Who'd Win?: two anime characters argued head to head over a "Who'd…?" prompt, and the winner stays on.

A matchup starts with one player, the challenger, seeing a secret prompt ("Who'd make the best babysitter?") on their
phone and picking a character for it from a hand of six: two main characters, two supporting ones, a one-off and a
wild card, each from a different series. Then the other side answers, seeing the challenger's character but not the
prompt: the champion (the winner of the last matchup) keeps their character or swaps it for one from a new hand of
five; with no champion (the first matchup, or after one steps down or leaves), the next player picks a counter from
a hand of six. Nobody else sees either until both are in: then the TV reveals the prompt, the challenger's character,
and the answer to it, and the room finds out what the fight is about along with the answering side. The two argue it
out loud while everyone else votes, changing their vote as often as they like until time's up; meanwhile the two
fighters can make their characters act up on the TV. The winner stays on as champion, and the next challenger steps
up with a new prompt.

Challengers come in turn: whoever hasn't fought this round, then whoever fought longest ago. A round ends once everyone
playing has fought; the round scores show, and the champion carries on into the next round. A champion steps down
undefeated after a few wins in a row (a setting), so nobody waits long for a turn.

The winner scores, more for a clean sweep (every vote, at least two of them) and a little more for winning with the
character they kept; the loser scores a little if anyone voted for them. A tie scores both (less if nobody voted), and
a champion holds the title. Voting scores nothing, so nobody holds back a vote.

Players who join vote straight away and challenge soon after, as they haven't fought this round. A challenger or
counter-picker who lets the clock run out has had their go: the matchup is skipped, its prompt put back (a champion
who lets it run out keeps their character).
"""

from collections import Counter
from dataclasses import dataclass
import json
import math
import os

from _app_scripts.queue_round import party_history
from _app_scripts.queue_round.party_game import RECAP_SECONDS, PartyGame


TITLE = "Who'd Win?"
MIN_PLAYERS = 3         # two fighters and someone to judge them
DECK_MINIMUM = 30       # characters a playlist needs
HAND = 6                # a picker's hand
SWAP_HAND = 5           # a champion's new hand, beside the character they have
HAND_ROLES = ("m", "m", "s", "s", "a", None)    # main, supporting, a one-off; None for a wild card (any role)
HAND_TIERS = (0, 0, 1, 2, None, None)           # popularity groups of the series: 0 well known, 1 middling, 2 obscure
QUALITY_GAP = 6         # a prompt's quality doesn't come up again for this many prompts
PROMPT_SHARE = 0.4      # prompts are drawn from the least recently played share of them...
PROMPT_LEAST = 12       # ...and at least this many
HIDE_SECONDS = 3        # the TV hides the live votes for the vote's last seconds
NO_VOTERS_SECONDS = 1   # a vote nobody can vote in ends this soon
ACT_COOLDOWN = 1.2      # seconds between one fighter's actions
ACT_SHOWN = 2.5         # the TV hears of an action for this long
ACTS = ("flip", "lunge", "shake", "spin", "flex", "anger", "sweat", "sparkle", "shock", "menace")
SIDES = ("0", "1")      # votes: the left fighter (the first pick) or the right one (the answer to it)
IMAGE_BASE = "https://cdn.anidb.net/images/main/"
PROMPT_HISTORY = os.path.join("config", "whod_win_prompt_history.json")     # {"played": [prompt keys, oldest first]}
PROMPT_HISTORY_LIMIT = 2000

# The reveal (seconds), once both picks are in: the prompt, the challenger's character, VS, then the answer, each
# popping up full screen, holding, then moving to its place on the board.
STEP_IN = 0.35          # popping in
STEP_MOVE = 0.5         # moving into place
PROMPT_HOLD = 2.4       # the prompt, full screen
CARD_HOLD = 1.5         # a character, full screen
VS_HOLD = 0.6           # VS, full screen
STEP_REST = 0.2         # settled, before the vote
REVEAL_SECONDS = 4 * (STEP_IN + STEP_MOVE) + PROMPT_HOLD + 2 * CARD_HOLD + VS_HOLD + STEP_REST


@dataclass(frozen=True)
class Settings:
    pick: int = 30          # seconds to pick a character for the prompt (the matchup's skipped when time's up)
    counter: int = 30       # seconds to answer it: a counter-pick (skipped when time's up), or the champion's keep or
                            # swap (keeps when time's up)
    vote: int = 30          # seconds to argue and vote; it never ends early, so votes can change until time's up
    result: int = 6         # seconds on a matchup's result
    reign: int = 3          # a champion steps down undefeated after this many wins in a row; 0 for no limit
    rounds: int = 0         # the game ends after this many rounds (everyone fighting once); 0 for no limit
    target: int = 0         # ...or once someone reaches this score; 0 for none
    tiebreak: bool = False  # a tie for the lead at the end plays on, a round at a time, until someone's ahead
    win: int = 2            # winning a matchup
    sweep: int = 3          # ...with every vote (at least two of them): a clean sweep, in place of win
    keep: int = 1           # ...and this more for winning with the character kept from the last matchup
    loser: int = 1          # losing a matchup, but with at least one vote
    tie: int = 2            # each fighter in a tie (half that, rounded down, when nobody voted)


@dataclass(frozen=True)
class Card:
    id: str                 # "anidb:<picture file>"
    name: str
    series: str             # its franchise, titled as the board titles anime
    image: str              # its picture's address
    role: str = "s"         # "m" a main character, "s" supporting, "a" a one-off
    tier: int = 0           # its series' popularity group
    franchise: str = ""     # characters of one franchise never share a hand
    tracks: tuple[str, ...] = ()    # openings and endings from the anime this character was dealt from


@dataclass(frozen=True)
class Prompt:
    text: str               # "Who'd …?"
    quality: str            # what it tests: prompts of one quality are kept apart
    core: str = ""          # prompts sharing one are close cousins: one a game

    @property
    def key(self):
        return prompt_key(self.text)


def prompt_key(text):
    """A prompt's identity in the history: its words, ignoring case and spacing."""
    return " ".join(str(text).casefold().split())


def load_prompts(source=None):
    """The prompts, from whod_win_prompts unless given: {quality: [text, or (text, core)]}."""
    if source is None:
        from _app_scripts.queue_round.whod_win_prompts import PROMPTS as source
    prompts = []
    for quality, entries in source.items():
        for entry in entries:
            text, core = (entry, "") if isinstance(entry, str) else entry
            prompts.append(Prompt(text, quality, core))
    return prompts


def load_prompt_ages(path=PROMPT_HISTORY):
    """{prompt key: age} for the prompts played anywhere in the program: 1 is the latest."""
    try:
        with open(path, encoding="utf-8") as file:
            played = json.load(file).get("played")
    except (OSError, ValueError, AttributeError):
        return {}
    if not isinstance(played, list):
        return {}
    return {key: len(played) - index for index, key in enumerate(played) if isinstance(key, str)}


def save_played_prompts(keys, path=PROMPT_HISTORY):
    """Note prompts as just played anywhere in the program (each moves to the latest place)."""
    from _app_scripts import utils

    keys = [key for key in keys if isinstance(key, str) and key]
    if not keys:
        return
    try:
        with open(path, encoding="utf-8") as file:
            played = json.load(file).get("played")
    except (OSError, ValueError, AttributeError):
        played = None
    played = [key for key in played or () if isinstance(key, str) and key not in keys]
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    utils._atomic_json_write(path, {"played": (played + list(dict.fromkeys(keys)))[-PROMPT_HISTORY_LIMIT:]}, indent=0)


def prompt_rest(text):
    """A prompt without its "Who'd": "make the best babysitter?"."""
    head, _, rest = text.partition(" ")
    return rest if head.casefold().replace("’", "'") == "who'd" and rest else text


class Game(PartyGame):
    DROP_IN_ACTION_PHASES = ("vote",)
    ACTION_PHASES = ("pick", "counter", "vote")     # the host can add time to these
    MIN_PLAYERS = MIN_PLAYERS
    ROUND_PHASES = ("waiting", "pick", "counter", "reveal", "vote", "result")
    OPENING_PHASES = ("pick",)
    QUIET_PHASES = ("reveal", "result")     # no clock shown: the TV is putting on a show

    def __init__(self, cards, settings, *, prompts=None, rng=None, past=None, prompt_ages=None):
        super().__init__(settings, rng=rng)
        self.cards = {card.id: card for card in cards}
        order = list(self.cards)
        self.rng.shuffle(order)
        self.past = past or {}      # {character: age} dealt lately on the playlist
        # Freshest first: never dealt on this playlist, then dealt longest ago; at random within those.
        self.rank = {card_id: place for place, card_id in
                     enumerate(reversed(party_history.freshest_last(order, str, self.past)))}
        self.dealt = set()          # characters dealt this game
        self.prompts = list(load_prompts() if prompts is None else prompts)
        self.prompt_ages = prompt_ages or {}    # {prompt key: age} played anywhere in the program
        self.used_prompts = []      # this game's prompts, in order (the session adds them to the program's history)
        self.round_open = False     # a round is under way
        self.fought = set()         # who has fought this round
        self.last_fought = {}       # player -> the matchup they last fought in
        self.queue_bias = {}        # player -> a random tiebreak for the order of challengers
        self.matchups = 0
        self.champion = None        # {"player", "card", "streak": wins in a row, "from": the side they won on}
        self.prompt = None          # this matchup's Prompt
        self.sides = []             # [{"player", "card", "kept", "defending"}]: the challenger, then the answer
        self.picker = None          # who's picking now (pick and counter)
        self.hand = []              # ...and their hand
        self.keep = None            # the character a champion can keep
        self.votes = {}             # voter -> "0" or "1"
        self.outcome = None         # the result, once it's in
        self.flipped = [False, False]   # each fighter's picture, mirrored (an action)
        self.acts = []              # [(side, action, when)], for the TV
        self.last_act = {}          # side -> when its fighter last acted
        self.results = Counter()    # this round's points, for the round scores
        self.history = []           # this round's matchups, for the session log

    def _round_limit(self):
        return self.settings.rounds

    # ── dealing ───────────────────────────────────────────────────────────
    def card_view(self, card_id):
        card = self.cards[card_id]
        return {"id": card.id, "name": card.name, "series": card.series, "image": card.image}

    def _draw_hand(self, size, taken):
        """A hand: one character a slot (a role and a popularity group, or any), each from a different series;
        of the ones that fit a slot, not dealt yet this game first, then the freshest on the playlist. A slot nothing
        fits takes the nearest fit."""
        roles = list(HAND_ROLES[:size])
        tiers = list(HAND_TIERS[:size])
        self.rng.shuffle(tiers)
        hand, franchises = [], set()
        for role, tier in zip(roles, tiers):
            best = None
            for card_id, card in self.cards.items():
                if card_id in taken or card_id in hand:
                    continue
                key = (card.franchise in franchises, card_id in self.dealt, role is not None and card.role != role,
                       0 if tier is None else abs(card.tier - tier), self.rank[card_id])
                if best is None or key < best[0]:
                    best = (key, card_id)
            if best is None:
                break
            hand.append(best[1])
            franchises.add(self.cards[best[1]].franchise)
        self.rng.shuffle(hand)
        return hand

    def _deal(self, player, size, keep=None):
        """A hand for whoever picks now (a champion's beside the character they can keep)."""
        self.picker = player
        self.keep = keep
        taken = {side["card"] for side in self.sides if side["card"]} | ({keep} if keep else set())
        self.hand = self._draw_hand(size, taken)
        self.dealt.update(self.hand)
        self.used_keys.extend(self.hand)

    def _draw_prompt(self):
        """A prompt not played this game, from the ones played least recently anywhere (never first), at random
        among those; and of those, one whose core hasn't come up this game and whose quality hasn't lately."""
        used = {prompt.key for prompt in self.used_prompts}
        candidates = [prompt for prompt in self.prompts if prompt.key not in used] or list(self.prompts)
        self.rng.shuffle(candidates)
        candidates.sort(key=lambda prompt: -self.prompt_ages.get(prompt.key, math.inf))
        pool = candidates[:max(PROMPT_LEAST, math.ceil(len(candidates) * PROMPT_SHARE))]
        cores = {prompt.core for prompt in self.used_prompts if prompt.core}
        recent = {prompt.quality for prompt in self.used_prompts[-QUALITY_GAP:]}

        def spread(prompt):
            return bool(prompt.core) and prompt.core in cores, prompt.quality in recent

        best = min(spread(prompt) for prompt in pool)
        prompt = self.rng.choice([prompt for prompt in pool if spread(prompt) == best])
        self.used_prompts.append(prompt)
        return prompt

    # ── who fights ────────────────────────────────────────────────────────
    def _next_up(self, exclude=()):
        """The next to fight: whoever hasn't this round, then whoever fought longest ago (newcomers in a random
        order). None if nobody's free."""
        active = self._active()
        free = [key for key in self.rotation if key in active and key not in exclude]
        if not free:
            return None
        for key in free:
            self.queue_bias.setdefault(key, self.rng.random())
        return min(free, key=lambda key: (key in self.fought, self.last_fought.get(key, -1), self.queue_bias[key]))

    def fighters(self):
        return [side["player"] for side in self.sides]

    def voters(self):
        """Everyone playing but the two fighters (players who joined mid-matchup too)."""
        fighters = set(self.fighters()) if self.phase in ("vote", "result") else set()
        active = self._active()
        return [key for key in self.rotation if key in active and key not in fighters]

    # ── matchups ──────────────────────────────────────────────────────────
    def _start_turn(self, now):
        if len(self._active()) < self.MIN_PLAYERS:
            return
        if self._limits_reached():
            self.finish(now)
            return
        self._start_matchup(now)

    def _start_matchup(self, now):
        """A new prompt for the next challenger (or, with nobody in the ring, the first of a new pair)."""
        if not self.round_open:
            self.round_open = True
            self.fought, self.results, self.history = set(), Counter(), []
        if self.champion and self.champion["player"] not in self._active():
            self.champion = None        # gone: the ring empties
        first = self._next_up({self.champion["player"]} if self.champion else ())
        self.turn += 1
        self.matchups += 1
        self.status = ""
        self.prompt = self._draw_prompt()
        self.sides = [{"player": first, "card": None, "kept": False, "defending": False}]
        self.votes, self.outcome, self.acts, self.last_act = {}, None, [], {}
        self.flipped = [False, False]
        self._deal(first, HAND)
        self._set_phase("pick", now, setting="pick")

    def _start_counter(self, now):
        """The answer, to the challenger's character (not the prompt): the champion keeps or swaps; with nobody in
        the ring, the next player picks a counter."""
        champion = self.champion if self.champion and self.champion["player"] in self._active() else None
        if champion:
            self._deal(champion["player"], SWAP_HAND, keep=champion["card"])
        else:
            self.champion = None
            counter = self._next_up(set(self.fighters()))
            if counter is None:
                self._stall(now)
                return
            self._deal(counter, HAND)
        self._set_phase("counter", now, setting="counter")

    def _stall(self, now):
        """Not enough players left to go on: wait for more (the prompt is put back)."""
        if self.prompt in self.used_prompts:
            self.used_prompts.remove(self.prompt)
        self.prompt, self.sides, self.picker, self.hand, self.keep = None, [], None, [], None
        self._next_turn(now)

    def _hand_off(self, now):
        """Whoever was picking has gone: the next player picks in their place, from a new hand (a champion's
        leaving empties the ring, so it's a counter-pick)."""
        self.role_revision += 1
        if self.phase == "pick":
            exclude = {self.champion["player"]} if self.champion and self.champion["player"] in self._active() else ()
            player = self._next_up(exclude)
            if player is None:
                self._stall(now)
                return
            self.sides[0]["player"] = player
            self._deal(player, HAND)
            self._set_phase("pick", now, setting="pick")
        else:
            if self.keep:
                self.champion = None
            player = self._next_up(set(self.fighters()))
            if player is None:
                self._stall(now)
                return
            self._deal(player, HAND)
            self._set_phase("counter", now, setting="counter")

    def _picked(self, card_id, now, *, kept=False):
        player = self.picker
        side = {"player": player, "card": card_id, "kept": kept, "defending": bool(self.keep)}
        self.picker, self.hand, self.keep = None, [], None
        self.seats[player].played = True
        if self.phase == "pick":
            self.sides = [side]
            self._start_counter(now)
        else:
            self.sides.append(side)
            self._set_phase("reveal", now, REVEAL_SECONDS)       # both are in: the TV shows everyone

    def _time_up(self, now):
        """Picking ran out of time: a champion keeps the character they have; anyone else misses the matchup."""
        if self.keep:
            self._picked(self.keep, now, kept=True)
        elif self.hand:
            self._skip_matchup(now)
        else:
            self._stall(now)

    def _skip_matchup(self, now):
        """Whoever was picking let the clock run out: the matchup's off (its prompt goes back), and they've had their
        go this round. If that leaves everyone having had a go, the round ends there (scored, if anyone fought)."""
        player = self.picker
        name = self.seats[player].name if player in self.seats else "The picker"
        missed = "a character" if self.phase == "pick" else "a counter"
        if player is not None:
            self.fought.add(player)
            self.last_fought[player] = self.matchups
        if self.prompt in self.used_prompts:
            self.used_prompts.remove(self.prompt)
        self.prompt, self.sides, self.picker, self.hand, self.keep = None, [], None, [], None
        if all(key in self.fought for key in self._active()):
            self.round_open = False
            if self.history:
                self.rounds += 1
                self._set_phase("recap", now, RECAP_SECONDS)
                return
        self._skip_turn(now, f"Matchup skipped: {name} didn’t pick {missed}.")

    def _hurry(self, now):
        """Someone picking has gone: hand over. A vote nobody can vote in ends at once."""
        if self.paused and self.phase not in ("pick", "counter"):
            return
        if self.phase in ("pick", "counter") and self.picker not in self._active():
            self._hand_off(now)
        elif self.phase == "vote" and not self.voters():
            end = self._clock(now) + NO_VOTERS_SECONDS
            if self.deadline is None or self.deadline > end:
                self.deadline = end
                self._touch()

    def submit(self, key, event, now):
        # Pausing only stops the clock: picks, votes and actions still go in.
        if event.get("game") != self.id or event.get("turn") != self.turn or event.get("phase") != self.phase:
            return False
        if self.deadline is not None and self._clock(now) >= self.deadline:
            return False
        if self.phase in ("pick", "counter"):
            card = event.get("card")
            if key != self.picker:
                return False
            if card == "keep" and self.keep:
                self._picked(self.keep, now, kept=True)
            elif card in self.hand:
                self._picked(card, now)
            else:
                return False
            return True
        if self.phase == "vote":
            choice = event.get("choice")
            fighters = self.fighters()
            if key in fighters:
                if choice not in ACTS:
                    return False
                self._act(fighters.index(key), choice, now)
                return True
            if choice not in SIDES or key not in self.voters():
                return False
            if self.votes.get(key) != choice:
                self.votes[key] = choice        # changeable until time's up
                self.seats[key].played = True
                self._touch()
            return True
        return False

    def _act(self, side, kind, now):
        """A fighter makes their character act up on the TV (too soon after the last, it's let go). The phones
        don't hear of it: only the TV, which reads the game every frame."""
        last = self.last_act.get(side)
        if last is not None and now - last < ACT_COOLDOWN:
            return
        self.last_act[side] = now
        if kind == "flip":
            self.flipped[side] = not self.flipped[side]
        self.acts.append((side, kind, now))
        del self.acts[:-12]

    def advance(self, now):
        if self.paused:
            self.pause(now)
        phase = self.phase
        if phase == "lobby":
            if self._lobby_start(now):      # the host's start: a countdown, or at once if it's counting
                self._start_turn(now)
        elif phase == "waiting":
            self._start_turn(now)
        elif phase in ("pick", "counter"):
            self._time_up(now)
        elif phase == "reveal":
            self._set_phase("vote", now, setting="vote")
            self._hurry(now)
        elif phase == "vote":
            self._score()
            self._set_phase("result", now, setting="result")
        elif phase == "result":
            self._after_result(now)
        elif phase == "recap":
            if self._limits_reached():
                self.finish(now)
            else:
                self._next_turn(now)

    def _after_result(self, now):
        """Once everyone playing has fought, the round scores; otherwise the next challenger steps up."""
        active = self._active()
        if self.ending_after_round:
            self.finish(now)
        elif all(key in self.fought for key in active):
            self.rounds += 1
            self.round_open = False
            self._set_phase("recap", now, RECAP_SECONDS)
        elif len(active) < self.MIN_PLAYERS:
            self._next_turn(now)
        else:
            self._start_matchup(now)

    def _score(self):
        """The winner (more votes) scores, more for a clean sweep and for winning with a kept character; the loser
        scores a little if anyone voted for them. A tie scores both, less if nobody voted. Then the ring: the winner
        is champion (one who's won enough in a row steps down undefeated); a tie leaves a champion where they are,
        and leaves an empty ring empty."""
        if self.outcome is not None or len(self.sides) < 2:
            return
        settings = self.settings
        counts = Counter(self.votes.values())
        tally = [counts[side] for side in SIDES]
        winner = None if tally[0] == tally[1] else 0 if tally[0] > tally[1] else 1
        sweep = winner is not None and len(self.votes) >= 2 and tally[winner] == len(self.votes)
        players = self.fighters()
        points = [0, 0]
        kept_bonus = winner is not None and self.sides[winner]["kept"] and settings.keep > 0
        if winner is not None:
            points[winner] = (settings.sweep if sweep else settings.win) + (settings.keep if kept_bonus else 0)
            if tally[1 - winner]:
                points[1 - winner] = settings.loser
        else:
            points = [settings.tie if self.votes else settings.tie // 2] * 2
        for player, value in zip(players, points):
            if value:
                self._give(player, value)
                self.results[player] += value
        defending = self.sides[1]["defending"]
        streak = self.champion["streak"] if self.champion and defending else 0
        if winner is not None:
            streak = streak + 1 if winner == 1 and defending else 1
            self.champion = {"player": players[winner], "card": self.sides[winner]["card"], "streak": streak,
                             "from": winner}
        elif defending and self.champion:
            self.champion = {**self.champion, "card": self.sides[1]["card"], "from": 1}     # holds the title
        else:
            self.champion = None
        retired = bool(self.champion and settings.reign and self.champion["streak"] >= settings.reign)
        champion = self.champion
        if retired:
            self.champion = None
        self.fought.update(players)
        for player in players:
            self.last_fought[player] = self.matchups
        voters = [[], []]
        for voter in self.rotation:
            if voter in self.votes:
                voters[SIDES.index(self.votes[voter])].append(voter)
        self.outcome = {"tally": tally, "winner": winner, "sweep": sweep, "points": points, "kept_bonus": kept_bonus,
                        "voters": voters, "champion": champion["player"] if champion else None,
                        "streak": champion["streak"] if champion else 0,
                        "defended": winner == 1 and defending, "held": winner is None and defending,
                        "retired": retired}
        name = {player: self.seats[player].name for player in players}
        self.history.append({
            "prompt": self.prompt.text,
            "fighters": [{"name": name[side["player"]], "character": self.cards[side["card"]].name,
                          "series": self.cards[side["card"]].series, "kept": side["kept"], "votes": count}
                         for side, count in zip(self.sides, tally)],
            "winner": name[players[winner]] if winner is not None else None,
        })

    def finish(self, now):
        if self.phase == "finished":
            return
        if self.phase == "vote" and self.votes:     # the votes are in: they still count
            self._score()
        if self.round_open and self.history:
            self.rounds += 1
            self.round_open = False
        self.picker, self.hand, self.keep = None, [], None
        self.paused = False
        self.pause_time = None
        self._set_phase("finished", now)

    # ── what everyone sees ────────────────────────────────────────────────
    def phase_status(self):
        """Return (names asked to act, names who have) for the scoreboard's ? and check marks."""
        if self.phase in ("pick", "counter") and self.picker:
            return {self.seats[self.picker].name}, set()
        if self.phase == "vote":
            asked = self.voters()
            return {self.seats[key].name for key in asked}, {self.seats[key].name for key in asked if key in self.votes}
        return set(), set()

    def turn_record(self):
        """The round for the session log, once a matchup has been decided."""
        if not self.history:
            return None
        return {"turn": self.rounds, "matchups": self.history,
                "points": {self.seats[key].name: points for key, points in self.results.items()}}

    def badge_name(self):
        """The champion, for their badge on the scoreboard."""
        champion = self.champion if self.phase not in ("finished", "lobby") else None
        return self.seats[champion["player"]].name if champion else None

    def _sees_picks(self, key):
        """Whether this phone sees the picks before the reveal: the challenger's and the answering side's do."""
        return key is not None and key in (self.picker, *self.fighters())

    def _slots(self, name, key=None):
        """The board's two places: left, the challenger's pick; right, the answer to it (a champion waits there).
        Before the reveal, the challenger's character shows only to the two fighters: to the rest, and the TV, it's
        locked in, face down."""
        phase = self.phase
        blank = {"name": None, "card": None, "picking": False, "locked": False, "kept": False,
                 "champion": False, "streak": 0, "flipped": False}
        slots = []
        for index, side in enumerate(self.sides[:2]):
            slot = {**blank, "name": name[side["player"]], "kept": side["kept"],
                    "flipped": self.flipped[index]}
            if not side["card"]:
                slot["picking"] = phase == "pick"
            elif phase in ("pick", "counter") and not self._sees_picks(key):
                slot["locked"] = True
            else:
                slot["card"] = self.card_view(side["card"])
            if side["defending"] and self.champion:
                slot.update(champion=True, streak=self.champion["streak"])
            elif side["defending"] and self.outcome:        # stepped down at this result
                slot.update(champion=True, streak=self.outcome["streak"] - (self.outcome["defended"]))
            slots.append(slot)
        if not slots:
            slots.append(dict(blank))
        if len(slots) == 1:
            if phase == "counter" and self.picker:
                slot = {**blank, "name": name[self.picker], "picking": True}
                if self.keep:
                    slot.update(card=self.card_view(self.keep), champion=True, streak=self.champion["streak"])
                slots.append(slot)
            elif self.champion:
                slots.append({**blank, "name": name[self.champion["player"]], "card": self.card_view(self.champion["card"]),
                              "champion": True, "streak": self.champion["streak"], "from": self.champion["from"]})
            else:
                slots.append(dict(blank))
        return slots

    def _matchup_view(self, key, name):
        if self.phase not in ("pick", "counter", "reveal", "vote", "result") or not self.sides:
            return None
        # The prompt is the challenger's alone until the reveal: the answering side sees only the character.
        sees_prompt = self.phase not in ("pick", "counter") or (key is not None and key == self.sides[0]["player"])
        view = {"number": self.matchups, "prompt": self.prompt.text if sees_prompt else None,
                "rest": prompt_rest(self.prompt.text) if sees_prompt else None,
                "slots": self._slots(name, key), "outcome": None}
        if self.outcome and self.phase == "result":
            out = self.outcome
            view["outcome"] = {**{field: out[field] for field in ("tally", "winner", "sweep", "points", "kept_bonus",
                                                                   "streak", "defended", "held", "retired")},
                               "voters": [[name[voter] for voter in side] for side in out["voters"]],
                               "champion": name[out["champion"]] if out["champion"] else None}
        return view

    def player_view(self, now, key, host=False):
        return self.view(now, key, host=host)

    def view(self, now, key=None, host=False):
        active = self._active()
        name = {player: seat.name for player, seat in self.seats.items()}
        phase = self.phase
        voters = self.voters() if phase == "vote" else []
        view = {
            **self._base_view(now, key),
            "matchup": self._matchup_view(key, name),
            "picker": name[self.picker] if self.picker and phase in ("pick", "counter") else None,
            "voters": len(voters),
            "voted": sum(player in self.votes for player in voters),
            "scoring": {field: getattr(self.settings, field) for field in ("win", "sweep", "keep", "loser", "tie")},
            "reign": self.settings.reign,
            "last_turn": phase == "recap" and self._limits_reached(),
            "seats": [{"name": self.seats[player].name} for player in self.rotation
                      if player in active and phase == "lobby"],
        }
        if phase in self.QUIET_PHASES:
            view["remaining"] = None        # no clock over the show
        if phase in ("recap", "finished"):
            view["standings"] = self._standings_view(key, self.results if phase == "recap" else None)
        if key is None:     # the board
            view["players"] = [{"name": name[player], "done": player in self.votes} for player in voters]
            view["tally"] = ([sum(vote == side for vote in self.votes.values()) for side in SIDES]
                             if phase == "vote" else None)
            view["acts"] = [{"side": side, "kind": kind, "at": when} for side, kind, when in self.acts
                            if now - when < ACT_SHOWN] if phase == "vote" else []
            view["hand"] = [self.cards[card].image for card in self.hand]     # fetched ahead, for the reveal
        else:               # a phone: its own hand, and nobody else's
            fighters = self.fighters() if phase in ("vote", "result") else []
            picking = phase in ("pick", "counter") and key == self.picker
            view["you"] = name.get(key)
            view["hand"] = [self.card_view(card) for card in self.hand] if picking else []
            view["keep"] = self.card_view(self.keep) if picking and self.keep else None
            view["can_pick"] = picking and key in active
            view["side"] = fighters.index(key) if key in fighters else None
            view["can_act"] = phase == "vote" and key in fighters and key in active
            view["can_vote"] = phase == "vote" and key in voters
            view["own_vote"] = self.votes.get(key) if phase in ("vote", "result") else None
            view["acts"] = list(ACTS)
            view["act_cooldown"] = ACT_COOLDOWN
        return view
