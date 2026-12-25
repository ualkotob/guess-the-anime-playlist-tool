"""Rules for Majority: a prompt like "An anime with a vampire", everyone names an anime, and the biggest group
scores. Each round one player (or the host, every time) picks the prompt from three, or writes one. Once a round (a
setting) the picker can re-roll, swapping all three for new ones; the old ones don't come back.

With the banned answer on, another player secretly bans an anime instead of answering. Anyone who names it
scores nothing, and the banner scores for each of them (up to a limit). The ban gets a moment of its own at the
end of the reveal, once every group is out.

A round with fewer than two answers is skipped, uncounted: there's no group to win. A picker who lets the clock run
out gets a prompt picked for them at random, since everyone else can still play it.
"""

from collections import Counter
from dataclasses import dataclass
import random

from _app_scripts.queue_round.party_game import ALL_IN_SECONDS, REROLL, PartyGame


TITLE = "Majority"
MIN_PLAYERS = 2
BAN_MINIMUM = 5         # players a round needs for the banned answer: the banner sits out, so 4 still answer
OFFERS = 3              # prompts the picker chooses from
PROMPT_LENGTH = 90      # characters in a prompt someone writes
REVEAL_LEAD = 0.6       # seconds before the first group shows
REVEAL_STEP = 2.0       # ...then one group after another, smallest first: each zooms up, then goes into the grid
REVEAL_MOST = 18.0      # past this many groups, they share this long
REVEAL_SETTLE = 0.6     # the last one in place, before the ban (or the biggest group lighting up)
BAN_ASK = 1.2           # the ban: the board dims, "WHAT DID AIKO BAN?"...
BAN_RISE = 0.45         # ...the banned anime comes up in the middle (out of the grid, if someone named it)...
BAN_SLAM = 0.4          # ...its red X slams down...
BAN_CAUGHT = 0.5        # ...then whoever named it is caught, and the banner's points show...
BAN_HOLD = 1.3
BAN_BACK = 0.5          # ...and it goes back into the grid, X and all
BAN_REST = 0.4          # before the biggest group lights up
BAN_TIME = BAN_ASK + BAN_RISE + BAN_SLAM + BAN_CAUGHT + BAN_HOLD + BAN_BACK + BAN_REST
RECAP_SECONDS = 6


@dataclass(frozen=True)
class Settings:
    pick: int = 45          # seconds to choose a prompt or write one
    answer: int = 60        # seconds to name an anime
    result: int = 8         # seconds on the biggest group, with its theme
    host_picks: bool = False    # the host picks every prompt (and still answers, if they're playing)
    reroll: bool = True     # the picker can swap all three prompts for new ones, once a round
    ban: bool = True        # another player secretly bans an anime each round (with 5 or more playing)
    rounds: int = 0         # the game ends after this many rounds; 0 for no limit
    target: int = 0         # ...or once someone reaches this score; 0 for none
    tiebreak: bool = False  # a tie for the lead at the end plays on, a round at a time, until someone's ahead
    majority: int = 2       # each player in the biggest group (tied groups all count)
    banner: int = 1         # the banner, for each player who named the banned anime...
    banner_most: int = 2    # ...up to this many in a round, so a big group falling for it isn't a runaway


def reveal_time(groups, banned):
    """Seconds the groups take to show, smallest first, and the ban's own moment after them."""
    return REVEAL_LEAD + groups * group_step(groups) + REVEAL_SETTLE + (BAN_TIME if banned else 0.0)


def group_step(groups):
    """Seconds each group takes: zooming up in the middle of the board, then going into the grid."""
    return min(REVEAL_STEP, REVEAL_MOST / max(1, groups))


def clean_prompt(text):
    """A written prompt tidied up, or None if it can't be used."""
    if not isinstance(text, str):
        return None
    text = " ".join(text.split())
    return text if 3 <= len(text) <= PROMPT_LENGTH else None


class Game(PartyGame):
    DROP_IN_PHASES = ("pick", "answer")
    DROP_IN_ACTION_PHASES = ("answer",)
    ACTION_PHASES = ("pick", "answer")     # the host can add time to these
    MIN_PLAYERS = MIN_PLAYERS
    ROUND_PHASES = ("waiting", "pick", "answer")
    OPENING_PHASES = ("pick",)
    TURN_ROLE = ("pick", "picker", "Prompt Picker")

    def __init__(self, pool, settings, catalog, *, rng=None):
        super().__init__(settings, rng=rng)
        pool.rng = self.rng
        self.pool = pool            # the prompts, and which to offer
        self.catalog = catalog      # answer id -> Anime, or None
        self.cards = {}             # every anime named this game, by id (themes and covers come from here)
        self.hosts = set()          # seats of hosts, so host-picks never makes the host the banner
        self.picker = None          # whose turn it is to pick; None when the host picks
        self.banner = None
        self.round_players = []
        self.offers = []
        self.prompt = ""
        self.written = False        # the prompt was written by the picker, not chosen from the offers
        self.answers = {}           # player -> anime id
        self.ban = None             # the banned anime id
        self.groups = []            # at the reveal: [{"franchise", "players", "anime"}], smallest first
        self.caught = set()         # players who named the banned anime
        self.winners = set()        # franchises of the biggest groups
        self.results = {}
        self.scored = False
        self.played_prompts = []    # prompts picked from the list, for the session to save in the history
        self.samples = None         # the lobby's sample prompts and answers (see rules_samples)

    def rules_samples(self):
        """For the lobby's pictures, picked once: three prompts to choose from, the one picked fitting three of the
        playlist's best-known anime, for the answers."""
        if self.samples is None:
            rng = random.Random()
            examples = getattr(self.pool, "examples", None) or {}
            prompts = {prompt.key: prompt for prompt in self.pool.prompts}
            fitting = sorted(key for key in examples if key in prompts)
            self.samples = {}
            if fitting:
                picked = prompts[rng.choice(fitting)]
                others = [prompt for prompt in self.pool.prompts if prompt.section != picked.section]
                offers = [picked, *rng.sample(others, min(2, len(others)))]
                rng.shuffle(offers)
                answers = rng.sample(examples[picked.key][:3], 3)
                self.samples = {"offers": [prompt.text for prompt in offers], "picked": offers.index(picked),
                                "prompt": picked.text, "answers": answers}
        return self.samples

    def _round_limit(self):
        return self.settings.rounds

    def set_hosts(self, keys):
        self.hosts = set(keys)

    # ── turns ─────────────────────────────────────────────────────────────
    def _next_after(self, previous, eligible, skip=()):
        """The next eligible player round the table after previous (or the first)."""
        if previous in self.rotation:
            index = self.rotation.index(previous) + 1
            order = self.rotation[index:] + self.rotation[:index]
        else:
            order = self.rotation
        return next((key for key in order if key in eligible and key not in skip), None)

    def ban_round(self, eligible=None):
        """The banned answer is on and enough are playing for it."""
        eligible = self._active() if eligible is None else eligible
        return self.settings.ban and len(eligible) >= BAN_MINIMUM

    def _start_turn(self, now):
        eligible = self._active()
        if len(eligible) < self.MIN_PLAYERS:
            return
        if self._limits_reached():
            self.finish(now)
            return
        self._deal_round_players(eligible)
        if self.settings.host_picks:
            self.picker = None
            self.banner = (self._next_after(self.banner, eligible, skip=self.hosts)
                           if self.ban_round(eligible) else None)
        else:
            self.picker = self._scheduled_turn_player = self._next_after(self._scheduled_turn_player, eligible)
            self.banner = self._next_after(self.picker, eligible) if self.ban_round(eligible) else None
        self.offers = self.pool.offer(OFFERS)
        self.rerolled = False
        self.prompt, self.written = "", False
        self.answers, self.ban, self.groups = {}, None, []
        self.caught, self.winners, self.results, self.scored = set(), set(), {}, False
        self.turn += 1
        self._mark_played(eligible)
        self._set_phase("pick", now, setting="pick")

    def _turn_role_players(self):
        return self.round_players

    def _on_turn_assigned(self, previous):
        self.rerolled = False       # the new picker gets a re-roll of their own
        if self.picker == self.banner:
            eligible = self._active().intersection(self.round_players)
            self.banner = previous if previous in eligible else self._next_after(self.picker, eligible, skip=(self.picker,))

    def answerers(self):
        """Everyone dealt into the round but the banner, in turn order."""
        return [key for key in self.round_players if key != self.banner]

    def _choose(self, prompt, written, now, status=""):
        """The round's prompt is set: everyone answers."""
        if written:
            self.prompt, self.written = prompt, True
        else:
            self.prompt, self.written = prompt.text, False
            self.pool.played(prompt)
            self.played_prompts.append(prompt)
        self.status = status
        self._set_phase("answer", now, setting="answer")

    def _choose_for_them(self, now, status):
        if self.offers:
            self._choose(self.rng.choice(self.offers), False, now, status)
        else:
            self._next_turn(now, "No prompts left to offer.")

    def _on_sit_out(self, key, now):
        if self.phase == "pick" and key == self.picker:
            self._choose_for_them(now, "The picker sat out, so a prompt was picked at random.")
            return True
        return False

    def _hurry(self, now):
        """Cut the clock short once every answer (and the ban) is in."""
        if self.paused or self.phase != "answer":
            return
        active = self._active()
        waiting = [key for key in self.answerers() if key in active and key not in self.answers]
        if self.banner in active and self.ban is None:
            waiting.append(self.banner)
        end = now + ALL_IN_SECONDS
        answered = any(key in self.answers for key in self.answerers())
        if not waiting and answered and (self.deadline is None or self.deadline > end):
            self.deadline = end
            self._touch()

    def submit(self, key, event, now):
        # Pausing only stops the clock: the picker can still pick, and everyone can still answer.
        if event.get("game") != self.id or event.get("turn") != self.turn or event.get("phase") != self.phase:
            return False
        if self.deadline is not None and self._clock(now) >= self.deadline:
            return False
        if self.phase == "pick":
            picking = event.get("host") if self.settings.host_picks else key == self.picker and key in self._active()
            if not picking or event.get("role_revision", self.role_revision) != self.role_revision:
                return False
            choice = event.get("choice")
            if choice == REROLL:
                return self._can_reroll() and self._reroll(
                    now, self.pool.offer(OFFERS, avoid=[prompt.key for prompt in self.offers]))
            if choice is not None:      # one of the offers, as they were dealt (a written prompt doesn't mind)
                if choice not in [str(index) for index in range(len(self.offers))] or self._stale_deal(event):
                    return False
                self._choose(self.offers[int(choice)], False, self._clock(now))
            else:
                prompt = clean_prompt(event.get("clue"))
                if prompt is None:
                    return False
                self._choose(prompt, True, self._clock(now))
            if key in self.seats:
                self.seats[key].played = True
            return True
        if self.phase != "answer" or key not in self.round_players or key not in self._active():
            return False
        anime = self.catalog.get(event.get("card"))
        if anime is None:
            return False
        self.cards[anime.id] = anime
        if key == self.banner:
            self.ban = anime.id
        else:
            self.answers[key] = anime.id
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
        elif self.phase == "pick":          # no prompt picked in time: one of the three, at random
            self._choose_for_them(now, "Time's up, so a prompt was picked at random.")
        elif self.phase == "answer":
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

    def _reveal(self, now):
        """Show the answers grouped by franchise, from the smallest group up."""
        if len(self.answers) < 2:      # no group can form (a ban alone isn't a round)
            self._skip_turn(now, "Round skipped: nobody answered." if not self.answers
                            else "Round skipped: only one answer.")
            return
        self._group()
        self.rounds += 1
        self._set_phase("reveal", now, reveal_time(len(self.groups), self.ban is not None))

    def _group(self):
        groups = {}
        for key in self.round_players:
            if key in self.answers:
                anime = self.cards[self.answers[key]]
                group = groups.setdefault(anime.franchise, {"franchise": anime.franchise, "players": [],
                                                            "anime": Counter()})
                group["players"].append(key)
                group["anime"][anime.id] += 1
        for group in groups.values():   # the anime most of the group named stands for it (the first, if tied)
            group["shown"] = group["anime"].most_common(1)[0][0]
        self.groups = sorted(groups.values(), key=lambda group: (len(group["players"]),
                                                                self.cards[group["shown"]].title.casefold()))

    def banned_franchise(self):
        return self.cards[self.ban].franchise if self.ban else None

    def _score(self):
        """The biggest group left after the ban scores (tied groups all do); a lone answer never does."""
        if self.scored:
            return
        banned = self.banned_franchise()
        alive = [group for group in self.groups if group["franchise"] != banned]
        top = max((len(group["players"]) for group in alive), default=0)
        winning = [group for group in alive if len(group["players"]) == top] if top >= 2 else []
        self.winners = {group["franchise"] for group in winning}
        self.caught = {key for group in self.groups if group["franchise"] == banned for key in group["players"]}
        results = Counter()
        for group in winning:
            for key in group["players"]:
                results[key] += self.settings.majority
        if self.caught and self.banner:
            results[self.banner] += min(len(self.caught) * self.settings.banner, self.settings.banner_most)
        self.results = {key: points for key, points in results.items() if points}
        for key, points in self.results.items():
            if key in self.seats:
                self._give(key, points)
        self.scored = True

    def finish(self, now):
        if self.phase == "finished":
            return
        if self.phase == "answer" and self.answers:     # the answers are in: they still count
            self._group()
            self.rounds += 1
        if self.phase in ("answer", "reveal", "result") and self.groups:
            self._score()
        self.paused = False
        self.pause_time = None
        self._set_phase("finished", now)

    # ── what everyone sees ────────────────────────────────────────────────
    def phase_status(self):
        """Return (names asked to act, names who have) for the scoreboard's ? and check marks."""
        active = self._active()
        if self.phase == "pick":
            return ({self.seats[self.picker].name} if self.picker in self.seats else set()), set()
        if self.phase != "answer":
            return set(), set()
        asked = [key for key in self.round_players if key in active]
        done = [key for key in asked if (self.ban is not None if key == self.banner else key in self.answers)]
        return {self.seats[key].name for key in asked}, {self.seats[key].name for key in done}

    def turn_record(self):
        """The round for the session log, once it's been scored."""
        if not self.scored:
            return None
        name = {key: self.seats[key].name for key in self.round_players}
        return {
            "turn": self.rounds,
            "prompt": self.prompt,
            "written": self.written,
            "picker": name[self.picker] if self.picker in name else "Host",
            "banner": name.get(self.banner),
            "ban": self.cards[self.ban].title if self.ban else None,
            # Nested on purpose: a top-level "filename" would count the round as a played theme.
            "answers": {name[key]: self.cards[anime].title for key, anime in self.answers.items()},
            "groups": [{"anime": self.cards[group["shown"]].title, "players": [name[key] for key in group["players"]]}
                       for group in reversed(self.groups)],
            "points": {name[key]: points for key, points in self.results.items()},
        }

    def card_view(self, anime_id):
        anime = self.cards[anime_id]
        return {"id": anime.id, "title": anime.title, "cover": anime.cover}

    def round_cards(self):
        """The anime named this round (and the ban), for loading their covers before the reveal."""
        named = list(dict.fromkeys(self.answers.values()))
        if self.ban and self.ban not in named:
            named.append(self.ban)
        return [self.card_view(anime) for anime in named]

    def _playing(self):
        """The anime whose theme plays on the result: the biggest group's (one with themes, if tied)."""
        winners = [group for group in reversed(self.groups) if group["franchise"] in self.winners]
        for group in winners:
            if self.cards[group["shown"]].tracks:
                return group["shown"]
        return winners[0]["shown"] if winners else None

    def player_view(self, now, key, host=False):
        return self.view(now, key, host=host)

    def view(self, now, key=None, host=False):
        active = self._active()
        name = {player: seat.name for player, seat in self.seats.items()}
        phase = self.phase
        playing = phase in ("pick", "answer", "reveal", "result", "recap")
        shown = phase in ("reveal", "result", "recap", "finished") and bool(self.groups)
        scored = self.scored and phase in ("result", "recap", "finished")
        picking = phase == "pick" and ((host and self.settings.host_picks)
                                       or (key is not None and key == self.picker and key in active))
        role = None
        if key in self.round_players and playing:
            role = "banner" if key == self.banner else "picker" if key == self.picker else "answerer"
        banned = self.banned_franchise()
        groups = [{"anime": self.card_view(group["shown"]), "players": [name[player] for player in group["players"]],
                   "banned": group["franchise"] == banned,
                   "winner": scored and group["franchise"] in self.winners} for group in self.groups] if shown else []
        players = [{"seat": self.rotation.index(player), "name": name[player],
                    "role": "banner" if player == self.banner else "picker" if player == self.picker else None,
                    "answered": (self.ban is not None) if player == self.banner else player in self.answers,
                    "points": self.results.get(player, 0) if scored else None}
                   for player in self.round_players] if playing else []
        answering = [player for player in self.round_players if player in active]
        own = self.answers.get(key)
        view = {
            **self._base_view(now, key),
            "prompt": self.prompt or None,
            "written": self.written,
            "offers": [prompt.text for prompt in self.offers] if picking else [],
            "host_picks": self.settings.host_picks,
            "picker": name.get(self.picker) if playing else None,
            "banner": name.get(self.banner) if playing else None,
            "ban_round": self.banner is not None,
            "ban_minimum": BAN_MINIMUM,
            "ban_setting": self.settings.ban,
            "role": role,
            "can_pick": picking,
            "can_reroll": picking and self._can_reroll(),
            "deal": self.deal,
            "reroll": self.settings.reroll,
            "can_answer": role in ("answerer", "picker") and key in active and phase == "answer",
            "can_ban": role == "banner" and key in active and phase == "answer",
            "own_answer": self.card_view(own) if own else None,
            "own_ban": self.card_view(self.ban) if self.ban and key == self.banner else None,
            "players": players,
            "answered": sum((self.ban is not None) if player == self.banner else player in self.answers
                            for player in answering),
            "answering": len(answering),
            "groups": groups,
            "group_step": group_step(len(self.groups)),
            "ban": self.card_view(self.ban) if self.ban and shown else None,
            "caught": [name[player] for player in self.round_players if player in self.caught] if scored else [],
            "own_group": next((index for index, group in enumerate(self.groups) if key in group["players"]), None)
            if shown else None,
            "awards": [{"name": name[player], "points": points} for player, points in self.results.items()]
            if scored else [],
            "playing": self._playing() if phase in ("result", "recap") and scored else None,
            "scoring": {"majority": self.settings.majority, "banner": self.settings.banner,
                        "banner_most": self.settings.banner_most},
            "waiting_for": [name[player] for player in self.round_players if player in active and phase == "answer"
                            and not ((self.ban is not None) if player == self.banner else player in self.answers)],
            "last_turn": phase == "recap" and self._limits_reached(),
            "rules_samples": self.rules_samples() if key is None and phase == "lobby" else None,
            "seats": [{"name": self.seats[player].name} for player in self.rotation
                      if player in active and phase == "lobby"],
            "standings": self._standings_view(key, Counter(self.results) if phase in ("result", "recap") else None),
        }
        if phase == "reveal":       # no clock over the reveal: how long it runs would tell how many groups there are
            view["remaining"] = view["timer_duration"] = None
        return view
