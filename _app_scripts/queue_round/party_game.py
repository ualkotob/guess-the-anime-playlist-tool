"""Rules shared by the party games played on the player page (Storyteller, Timeline, Imposter, Crossover).

Seats, who is connected or sitting out, the lobby countdown, pausing, scores and
standings live here; each game adds its own phases on top.
"""

from collections import Counter
from dataclasses import dataclass, replace
import random
import re
from uuid import uuid4


ALL_IN_SECONDS = 3      # grace period once everyone has acted
DROP_IN_SECONDS = 8     # one short chance to act if an all-in clock was already closing
START_SECONDS = 5       # the countdown once the host starts the game
RECAP_SECONDS = 8       # round scores, with time for the standings to settle
MIN_LEFT = 5            # a clock shortened by a settings change mid-phase still leaves this long
REROLL_LEFT = 10        # a re-roll leaves at least this long to choose from the new choices
EXTEND_SECONDS = 15     # the host's "+15 sec": more time on the players' running clock, without pausing
REROLL = "reroll"       # the choice a re-roll sends (Safe Bet, Fan Art, Majority)
TOKEN_WAIT = 1.0        # vote tokens wait under the board, showing who voted
TOKEN_MOVE_TIME = 0.8   # ...then fly one after another to where they voted
TOKEN_MOVE_STEP = 0.25
CLUE_LENGTH = 24        # characters in a one-word clue (Imposter, Crossover)


def token_step(count):
    """Seconds between one vote token setting off and the next (quicker with many votes)."""
    return min(TOKEN_MOVE_STEP, 2.0 / max(1, count))


def token_flight(count):
    """Seconds until the last of count vote tokens lands."""
    return TOKEN_WAIT + (count - 1) * token_step(count) + TOKEN_MOVE_TIME if count > 0 else 0.0


def quarter_points(successes, total, points):
    """Award points for each quarter of the possible successes, rounding up."""
    return ((4 * successes + total - 1) // total) * points if total else 0


def place_points(beaten, others, top):
    """Points for finishing ahead of beaten of the others: top for first, none for last, and the places between spread
    evenly, to the nearest point (halves up). The user's rule (2026-12-25): places never share points unless they have
    to, so only when there are more places than point values (with 8 for first, from 10 players)."""
    if not others:
        return 0
    return (2 * top * beaten + others) // (2 * others)


def quarter_points_text(points):
    """The four scoring bands, shared by the rules on the TV and player pages."""
    return (f"None: 0 · Up to 25%: +{points} · Over 25% to 50%: +{2 * points} · "
            f"Over 50% to 75%: +{3 * points} · Over 75%: +{4 * points}")


def words_of(text):
    """The words in a title or clue, for comparing them: lowercase letters and digits."""
    return [word for word in re.split(r"[^0-9a-z]+", str(text).casefold()) if word]


def clue_problem(clue, *titles):
    """Why a one-word clue can't be used, or None: one short word, and no word (of 3+ letters) from the titles
    given (the ones the clue giver knows; None for a title they don't)."""
    if not isinstance(clue, str) or not clue.strip():
        return "Write a clue first."
    clue = clue.strip()
    if any(char.isspace() for char in clue):
        return "One word only."
    if len(clue) > CLUE_LENGTH:
        return f"Keep it under {CLUE_LENGTH} letters."
    titles = [title for title in titles if title]
    banned = {word for title in titles for word in words_of(title) if len(word) > 2}
    if set(words_of(clue)) & banned:
        return "No words from the title." if len(titles) == 1 else "No words from either title."
    return None


@dataclass
class Seat:
    name: str
    score: int = 0
    played: bool = False        # took part in a turn, so they stay in the standings if they sit out or leave


def end_text(rounds, target, noun="round", tiebreak=False):
    """How the game ends, for the lobby: **text** is bold."""
    nouns = f"{rounds} {noun}{'s' if rounds != 1 else ''}"
    if rounds and target:
        text = f"Ends after **{nouns}**, or as soon as someone reaches **{target} points**."
    elif rounds:
        text = f"Ends after **{nouns}**."
    elif target:
        text = f"First to **{target} points** wins."
    else:
        return "Plays on until the host ends it."
    return text + (f" A tie for the lead plays on, a {noun} at a time, until someone's ahead." if tiebreak else "")


class PartyGame:
    MIN_PLAYERS = 3
    ROUND_PHASES = ()           # phases of a round under way but not counted yet
    OPENING_PHASES = ()         # the phases a round opens with: a skipped round's note shows until they're over
    ROUND_NOUN = "round"        # what one round is called when the lobby says how the game ends
    TURN_ROLE = None            # (phase, player attribute, role label) for a role the host can hand off
    ACTION_PHASES = ()          # phases whose clock waits on the players: the host can add time to them
    SHUFFLE_SEATS = True        # a game with a TURN_ROLE deals the seats in a new order when it starts
    DROP_IN_PHASES = ()         # phases where a fixed round roster can admit more players
    DROP_IN_ACTION_PHASES = ()  # phases where an arrival may need time after an all-in countdown
    TEAM_RULES = False          # the game has rules of its own for teams: a Teams switch in its lobby

    def __init__(self, settings, *, rng=None):
        self.id = uuid4().hex
        self.settings = settings
        self.rng = rng or random.Random()
        self.seats = {}
        self.connected = set()
        self.sitting_out = set()    # seated players out of the turns, by choice or the host's; seat and score kept
        self.rotation = []
        self.late_round_players = set()
        self.drop_in_grace_used = False
        self._scheduled_turn_player = None   # the rotation's choice, even if the host hands off this turn
        self.turn = 0               # every turn dealt, skipped ones too: players' actions name it
        self.role_revision = 0      # distinguishes submissions before and after a handoff within the same phase
        self.rounds = 0             # turns that counted: the round number everyone sees
        self.awards = []            # (name, points) not yet sent to the scoreboard
        self.phase = "lobby"
        self.deadline = None
        self.timer_duration = None
        self.floor = None           # a clock started once some players are in won't run out before this
        self.clock_setting = None   # the time setting the running clock was started from, if any...
        self.clock_start = None     # ...when it started...
        self.clock_end = None       # ...and when it ends unless cut short: a change to that setting moves it
        self.clock_extra = 0        # ...and the time the host has added to it
        self.extensions = 0         # every time the host has added time this game: the screen shows each one
        self.paused = False
        self.pause_time = None
        self.ending_after_round = False
        self.status = ""
        self.skip_note = ""         # why the last round was skipped: shown until the next one is under way
        self.revision = 0
        self.used_keys = []         # what the game has shown (anime, themes), for the playlist's history
        self.rerolled = False       # the chooser has swapped this turn's choices for new ones (games with re-rolls)
        self.deal = 0               # changes with every re-roll, so a choice tapped on the old ones doesn't land
        # Teams (party_teams, through the session): who's on which, and for a game with team rules, whether they're on.
        self.teams = {}             # seat key -> team name
        self.team_order = []        # team names in order
        self.team_play = False      # the lobby's Teams switch (TEAM_RULES games): the team rules are on
        self.team_turns = Counter()     # team -> turns it has had (team play)
        self.team_last = {}         # team -> its last player to take a turn
        self.turns_taken = Counter()    # player -> turns they've taken (team play)
        self.last_team = None
        self.turn_team = None       # the team whose turn it is (team play)
        self.open_turn = False      # ...a team of one: every team can play this turn

    # ── hooks ─────────────────────────────────────────────────────────────
    @property
    def capacity(self):
        return 10**6

    def _new_seat(self, key, name):
        return Seat(name)

    def _start_turn(self, now):
        raise NotImplementedError

    def _next_turn(self, now, status=""):
        if self.ending_after_round and self._teams_even():
            self.finish(now)
            return
        self.status = status
        self._set_phase("waiting", now)
        if not self.paused:
            self._start_turn(now)

    def _skip_turn(self, now, note):
        """Nobody played the round (the player whose turn it was, or too few of the rest): it doesn't count, and the
        next one starts with a note saying why, on the screen and the player page."""
        self._next_turn(now)
        if self.phase != "finished":
            self.skip_note = note

    def _hurry(self, now):
        """Shorten the clock once everyone has acted."""

    def _on_sit_out(self, key, now):
        """React to a player sitting out mid-turn; True if that already moved the game on."""
        return False

    def _turn_role_players(self):
        return self.rotation

    def _on_turn_assigned(self, previous):
        """Refresh any choices that depend on the outgoing role holder."""

    def _round_limit(self):
        """How many rounds the game lasts; 0 for no limit."""
        return 0

    # ── re-rolls ──────────────────────────────────────────────────────────
    def _stale_deal(self, event):
        """A choice made on choices a re-roll has since swapped out."""
        return event.get("deal", self.deal) != self.deal

    def _can_reroll(self):
        return not self.rerolled and bool(getattr(self.settings, "reroll", False))

    def _reroll(self, now, offers):
        """The chooser swaps all their choices for new ones (once a round, see _can_reroll): the old ones don't come
        back. The clock keeps going, with at least REROLL_LEFT seconds left to read the new ones."""
        if not offers:
            return False
        self.offers = offers
        self.rerolled = True
        self.deal += 1
        now = self._clock(now)
        if self.deadline is not None and self.deadline - now < REROLL_LEFT:
            self._set_timer(now, REROLL_LEFT, self.clock_setting)
        self._touch()
        return True

    # ── time ──────────────────────────────────────────────────────────────
    def _touch(self):
        self.revision += 1

    def _set_phase(self, phase, now, duration=None, setting=None):
        self.phase = phase
        if phase != "waiting" and phase not in self.OPENING_PHASES:
            self.skip_note = ""     # the next round is under way
        self.floor = None
        self._set_timer(now, duration, setting)
        self.drop_in_grace_used = False
        self._admit_round_players(now)
        self._touch()

    def _set_timer(self, now, duration=None, setting=None):
        """Start the clock: this many seconds, or a time setting's (named, so the host changing that setting during
        the phase moves this clock too)."""
        if duration is None and setting is not None:
            duration = getattr(self.settings, setting)
        self.deadline = None if duration is None else now + duration
        self.timer_duration = duration
        self.clock_setting = None if duration is None else setting
        self.clock_start, self.clock_end = now, self.deadline
        self.clock_extra = 0

    def _set_floor(self, now, seconds):
        """Everyone gets at least this many seconds of the phase from now: a clock that only starts once some players
        are in (_start_clock) won't run out before then, however quick they were."""
        self.floor = self._clock(now) + seconds if seconds else None

    def _start_clock(self, now, seconds=None, setting=None):
        """Start the clock: this many seconds from now (or a time setting's), or longer if that would end it before
        the phase's floor."""
        if seconds is None:
            seconds = getattr(self.settings, setting)
        now = self._clock(now)
        self._set_timer(now, max(seconds, (self.floor or now) - now), setting)

    def _clock(self, now):
        """The game's own time, which stands still while paused."""
        return self.pause_time if self.paused else now

    def can_extend(self, now):
        """Whether the host can add time: while the players' clock runs, not once it's been cut short because
        everyone's in (or it's only that last moment's grace), and not on the screens in between."""
        return (self.phase in self.ACTION_PHASES and self.deadline is not None and self.deadline == self.clock_end
                and (self.timer_duration or 0) > ALL_IN_SECONDS and self.remaining(now) > 0)

    def extend(self, event, now):
        """The host adds EXTEND_SECONDS to the running clock, instead of pausing (which stops the music too). Rounds
        still end early once everyone's in. The event names the phase, so a late tap can't stretch the next one."""
        if (event.get("game") != self.id or event.get("turn") != self.turn or event.get("phase") != self.phase
                or not self.can_extend(now)):
            return False
        self.deadline += EXTEND_SECONDS
        self.clock_end = self.deadline
        self.timer_duration += EXTEND_SECONDS
        self.clock_extra += EXTEND_SECONDS
        self.extensions += 1
        self._touch()
        return True

    def remaining(self, now):
        if self.deadline is None:
            return None
        return max(0.0, self.deadline - self._clock(now))

    def pause(self, now):
        if self.phase == "finished":
            return
        if self.paused:
            if self.deadline is not None:
                self.deadline += now - self.pause_time
            if self.clock_end is not None:      # (a deadline set without a clock, everyone in, has none)
                self.clock_start += now - self.pause_time
                self.clock_end += now - self.pause_time
            if self.floor is not None:
                self.floor += now - self.pause_time
            self.pause_time = None
        else:
            self.pause_time = now
        self.paused = not self.paused
        self._touch()

    def tick(self, now):
        if self.paused or self.deadline is None:
            return
        if now >= self.deadline:
            self.advance(now)

    # ── players ───────────────────────────────────────────────────────────
    def _active(self):
        """Seated, connected players who aren't sitting out: the ones turns are dealt to and wait for."""
        return self.connected.intersection(self.seats).difference(self.sitting_out)

    def synchronize_players(self, players, now):
        """Keep seats for the game and seat newly connected players."""
        previous = self._active()
        changed = self.connected != set(players)
        self.connected = set(players)
        for key, name in players.items():
            if key in self.seats:
                seat = self.seats[key]
                if seat.name != name:
                    seat.name = name
                    changed = True
            elif len(self.seats) < self.capacity and self.phase != "finished":
                self.seats[key] = self._new_seat(key, name)
                self.rotation.append(key)
                changed = True
        if changed:
            self._touch()
        self._follow_players(now, self._active() - previous)

    def sit_out(self, key, out, now):
        """Take a seated player out of the turns, or deal them back in. Seat and score are kept,
        and anything they already played this turn stays in."""
        if key not in self.seats or self.phase == "finished" or (key in self.sitting_out) == out:
            return False
        if out:
            self.sitting_out.add(key)
        else:
            self.sitting_out.discard(key)
        self._touch()
        if not (out and self._on_sit_out(key, now)):
            self._follow_players(now, {key} if not out and key in self._active() else ())
        return True

    def _deal_round_players(self, eligible):
        self.round_players = [key for key in self.rotation if key in eligible]
        self.late_round_players.clear()

    def _scoring_players(self, players, answered):
        """Keep the original participants, but count late arrivals only if they answered."""
        return [key for key in players if key not in self.late_round_players or key in answered]

    def _admit_round_players(self, now):
        """Add active seats to an open round, keeping already-dealt roles and inputs intact."""
        if self.phase not in self.DROP_IN_PHASES or self.remaining(now) == 0:
            return []
        active = self._active()
        arrivals = [key for key in self.rotation if key in active and key not in self.round_players]
        if arrivals:
            self.round_players.extend(arrivals)
            self.late_round_players.update(arrivals)
            self._touch()
        return arrivals

    def _restore_drop_in_time(self, now):
        """Give an arrival a little time after an early close, once per phase and within its original clock."""
        if (self.drop_in_grace_used or self.deadline is None or self.clock_end is None
                or self.deadline >= self.clock_end or self.remaining(now) == 0):
            return
        end = min(self.clock_end, self._clock(now) + DROP_IN_SECONDS)
        if end > self.deadline:
            self.deadline = end
            self.drop_in_grace_used = True
            self._touch()

    def _follow_players(self, now, arrivals=()):
        """React to players arriving, leaving, or sitting out."""
        if self.phase == "lobby":
            self._arm_lobby(now)
        elif self.phase == "waiting" and not self.paused:
            self._start_turn(now)
        else:
            admitted = self._admit_round_players(now)
            if self.phase in self.DROP_IN_ACTION_PHASES:
                newcomers = set(arrivals).union(admitted)
                if self.DROP_IN_PHASES:
                    newcomers.intersection_update(self.round_players)
                if newcomers:
                    self._restore_drop_in_time(now)
            self._hurry(now)

    def _arm_lobby(self, now):
        """The host starts the game; if players leave during the countdown so there aren't enough, it stops."""
        if self.deadline is not None and len(self._active()) < self.MIN_PLAYERS:
            self._set_phase("lobby", now)

    def _lobby_start(self, now):
        """The host starts the game: a short countdown first, or at once if it's already counting down.
        Returns True when the first turn should start now."""
        if len(self._active()) < self.MIN_PLAYERS:
            return False
        if self.deadline is None:
            self._set_phase("lobby", now, START_SECONDS)
            return False
        if self.TURN_ROLE and self.SHUFFLE_SEATS:
            # A role that goes round the table starts with someone different each game, in a new order: not
            # always the first to join, and not the same last joiners missing out when a game ends mid-lap.
            self.rng.shuffle(self.rotation)
        return True

    def _mark_played(self, keys):
        for key in keys:
            self.seats[key].played = True

    # ── scores ────────────────────────────────────────────────────────────
    def _give(self, key, points):
        seat = self.seats[key]
        seat.score += points
        self.awards.append((seat.name, points))

    def _target_reached(self):
        target = getattr(self.settings, "target", 0)
        if self.team_rules():
            return bool(target) and any(total >= target for total in self._team_totals().values())
        return bool(target) and any(seat.score >= target for seat in self.seats.values())

    def _past_limits(self):
        """The round limit or the target score has been reached."""
        limit = self._round_limit()
        return bool(limit and self.rounds >= limit) or self._target_reached()

    def _tied_for_lead(self):
        if self.team_rules():
            scores = sorted(self._team_totals().values(), reverse=True)
            return len(scores) > 1 and scores[0] == scores[1]
        scores = sorted((seat.score for _key, seat in self._ranked()), reverse=True)
        return len(scores) > 1 and scores[0] == scores[1]

    def _in_tiebreak(self):
        """Playing on past the limits because the lead is tied (when the tiebreak setting is on)."""
        return (not self.ending_after_round and bool(getattr(self.settings, "tiebreak", False))
                and self._past_limits() and self._tied_for_lead())

    def _limits_reached(self):
        """Whether to finish at the end of the round (with team rules, only once every team has had as many turns)."""
        return (self.ending_after_round or (self._past_limits() and not self._in_tiebreak())) and self._teams_even()

    @property
    def can_end_after_round(self):
        return self.phase not in ("lobby", "finished")

    def request_end_after_round(self, now):
        if not self.can_end_after_round:
            return
        if self.phase == "waiting":
            self.finish(now)
        elif not self.ending_after_round:
            self.ending_after_round = True
            self._touch()

    def cancel_end_after_round(self):
        """Play on after this round after all (the game queued to follow it was taken out of the queue)."""
        if self.ending_after_round and self.phase != "finished":
            self.ending_after_round = False
            self._touch()

    def update_settings(self, **values):
        """Change settings from the lobby (end conditions and the like)."""
        if self.phase != "lobby" or any(type(value) is not type(getattr(self.settings, name, None))
                                        for name, value in values.items()):
            return False
        self.settings = replace(self.settings, **values)
        self._touch()
        return True

    def change_settings(self, now, **values):
        """The host changes settings, in the lobby or during the game. The next clocks, points and rounds use them at
        once, and a clock already running from a changed time setting moves with it: by the difference, unless it has
        been cut short (everyone's in), and never to under MIN_LEFT seconds from now."""
        if self.phase == "lobby":
            return self.update_settings(**values)
        if self.phase == "finished" or any(type(value) is not type(getattr(self.settings, name, None))
                                           for name, value in values.items()):
            return False
        self.settings = replace(self.settings, **values)
        name = self.clock_setting
        if name in values and self.deadline is not None and self.deadline == self.clock_end:
            start = self.clock_start
            end = start + max(values[name], (self.floor or start) - start) + self.clock_extra
            end = max(end, min(self.deadline, self._clock(now) + MIN_LEFT))
            self.deadline = self.clock_end = end
            self.timer_duration = end - start
        self._touch()
        return True

    def round_number(self):
        """The round shown on the TV and in the session log."""
        if not self.turn:
            return 0
        return self.rounds + (self.phase in self.ROUND_PHASES)     # one under way, not yet counted

    def _ranked(self):
        """Seats in standings order, leaving out anyone who never took part and isn't playing now."""
        active = self._active()
        return sorted(((key, seat) for key, seat in self.seats.items() if seat.played or key in active),
                      key=lambda item: (-item[1].score, item[1].name.casefold()))

    def standings_record(self):
        teams = self.show_teams()
        return [{"name": seat.name, "score": seat.score, **({"team": self.teams[key]} if teams and key in self.teams else {})}
                for key, seat in self._ranked()]

    def seat_list(self):
        """Every seat for the host's player list, in turn order."""
        return [{"seat": index, "name": self.seats[key].name, "online": key in self.connected,
                 "out": key in self.sitting_out} for index, key in enumerate(self.rotation)]

    def turn_assignment(self, now):
        """The current role and the seats the host can give it to during this phase."""
        if self.TURN_ROLE is None:
            return None
        phase, role, label = self.TURN_ROLE
        current = getattr(self, role)
        if self.phase != phase or current is None or self.remaining(now) == 0:
            return None
        eligible = self._active().intersection(self._turn_role_players())
        if self.team_rules() and not self.open_turn:      # handed to a teammate
            eligible = {key for key in eligible if self.teams.get(key) == self.turn_team}
        return {"label": label, "seat": self.rotation.index(current),
                "eligible": [index for index, key in enumerate(self.rotation) if key in eligible and key != current]}

    def assign_turn(self, event, now):
        if (event.get("game") != self.id or event.get("turn") != self.turn or event.get("phase") != self.phase
                or event.get("role_revision") != self.role_revision):
            return False
        assignment = self.turn_assignment(now)
        seat = event.get("seat")
        if assignment is None or type(seat) is not int or seat not in assignment["eligible"]:
            return False
        _, role, _ = self.TURN_ROLE
        previous = getattr(self, role)
        setattr(self, role, self.rotation[seat])
        self._on_turn_assigned(previous)
        self.role_revision += 1
        self._set_timer(self._clock(now), self.timer_duration, self.clock_setting)
        self._touch()
        return True

    def _standings_view(self, key, turn_points=None):
        turn_points = turn_points or Counter()
        seat = self.seats.get(key)
        teams = self.show_teams()
        return [{"name": player.name, "score": player.score, "you": player is seat,
                 "round_points": turn_points[player_key],
                 "team": self.teams.get(player_key, "") if teams else None} for player_key, player in self._ranked()]

    # ── teams ─────────────────────────────────────────────────────────────
    def set_teams(self, teams, order, play=None):
        """Who's on which team (seat key -> name), from the session each frame; play is the lobby's Teams switch."""
        play = self.team_play if play is None or not self.TEAM_RULES else bool(play)
        if teams != self.teams or list(order) != self.team_order or play != self.team_play:
            self.teams, self.team_order, self.team_play = dict(teams), list(order), play
            self._touch()

    def team_rules(self):
        """The game's own team rules are in play: it has them, the host left the switch on, and there are teams."""
        return self.TEAM_RULES and self.team_play and bool(self.teams)

    def show_teams(self):
        """Standings go by team: there are teams, and the game has no team rules or they're on."""
        return bool(self.teams) and (not self.TEAM_RULES or self.team_play)

    def team_of(self, key):
        return self.teams.get(key)

    def _team_totals(self):
        totals = Counter()
        for key, seat in self._ranked():
            if key in self.teams:
                totals[self.teams[key]] += seat.score
        return totals

    def _teams_present(self):
        """Teams with someone here, in order."""
        present = {self.teams[key] for key in self._active() if key in self.teams}
        return [team for team in self.team_order if team in present] + sorted(present.difference(self.team_order))

    def _teams_even(self):
        """Every team here has had as many turns (always, without team rules)."""
        if not self.team_rules():
            return True
        counts = [self.team_turns[team] for team in self._teams_present()]
        return not counts or min(counts) == max(counts)

    def _team_turn_player(self, eligible):
        """Team play: who takes the next turn. The team with the fewest turns goes next (a tie: the next after the last
        team to go, in team order); in it, whoever's had the fewest turns (a tie: the next round the table after that
        team's last one). None when nobody here has a team."""
        members = {}
        for key in self.rotation:
            if key in eligible and key in self.teams:
                members.setdefault(self.teams[key], []).append(key)
        order = [team for team in self._teams_present() if team in members]
        if not order:
            return None
        if self.last_team in order:
            start = order.index(self.last_team) + 1
            order = order[start:] + order[:start]
        elif self.last_team in self.team_order:     # the last team to go has nobody here now
            later = [team for team in order
                     if team in self.team_order and self.team_order.index(team) > self.team_order.index(self.last_team)]
            order = later + [team for team in order if team not in later]
        team = min(order, key=lambda one: self.team_turns[one])
        players = members[team]
        last = self.team_last.get(team)
        if last in self.rotation:
            after = [key for key in self.rotation[self.rotation.index(last) + 1:] + self.rotation if key in players]
            players = list(dict.fromkeys(after))
        return min(players, key=lambda one: self.turns_taken[one])

    def _begin_team_turn(self, player):
        """Team play: the turn is this player's team's. A team of one has nobody to play for them: the turn's open to
        every team."""
        if not self.team_rules() or player not in self.teams:
            self.turn_team, self.open_turn = None, False
            return
        team = self.teams[player]
        self.turn_team = team
        self.team_turns[team] += 1
        self.team_last[team] = player
        self.turns_taken[player] += 1
        self.last_team = team
        self.open_turn = not any(self.teams.get(key) == team for key in self._active() if key != player)

    def plays_this_turn(self, key):
        """Team play: whether this player can play the turn (their team's, or an open one); always, otherwise."""
        if not self.team_rules() or self.turn_team is None or self.open_turn:
            return True
        return self.teams.get(key) == self.turn_team

    def _teams_view(self, turn_points=None):
        """Each team with its total, this round's points and its players (best first), when standings go by team: in
        team order in the lobby, best first after."""
        if not self.show_teams():
            return []
        turn_points = turn_points or Counter()
        rows = {}
        for key, seat in self._ranked():
            team = self.teams.get(key, "")
            row = rows.setdefault(team, {"name": team, "score": 0, "round_points": 0, "players": []})
            row["score"] += seat.score
            row["round_points"] += turn_points[key]
            row["players"].append(seat.name)
        ordered = [rows[team] for team in self.team_order if team in rows] + [row for team, row in rows.items()
                                                                              if team not in self.team_order]
        if self.phase != "lobby":
            ordered.sort(key=lambda row: (row["name"] == "", -row["score"]))
        return ordered

    def _team_fields(self, key):
        """The view's team fields: the teams' standings, the player's own team, and the turn's team."""
        team = self.teams.get(key)
        mates = [self.seats[other].name for other in self.rotation if other != key and team and self.teams.get(other) == team
                 and other in self.seats]
        return {"team_play": self.team_rules(), "team_rules": self.TEAM_RULES,
                "teams": self._teams_view(),
                "your_team": {"name": team, "mates": mates} if team and self.show_teams() else None,
                "turn_team": self.turn_team if self.team_rules() else None,
                "open_turn": self.open_turn and self.team_rules(),
                "plays_turn": self.plays_this_turn(key) if key is not None else None}

    def player_view(self, now, key, host=False):
        """One player's view for the player page; host says whether they're a host (most games don't mind)."""
        return self.view(now, key)

    def _base_view(self, now, key):
        """The fields every party game's view has, for the TV and the player page alike."""
        return {
            "game": self.id, "turn": self.turn, "round": self.round_number(), "phase": self.phase,
            "role_revision": self.role_revision,
            "paused": self.paused, "remaining": self.remaining(now), "status": self.status,
            "skipped": self.skip_note,
            "timer_duration": self.timer_duration,
            "extensions": self.extensions,      # the screen shows "+15 SEC" each time this goes up
            "active_players": len(self._active()), "min_players": self.MIN_PLAYERS,
            "seated": key in self.seats, "sitting_out": key in self.sitting_out,
            "starting": self.phase == "lobby" and self.deadline is not None,     # the host has started it
            "ends": {"rounds": self._round_limit(), "target": getattr(self.settings, "target", 0),
                     "noun": self.ROUND_NOUN,
                     "text": end_text(self._round_limit(), getattr(self.settings, "target", 0), self.ROUND_NOUN,
                                      bool(getattr(self.settings, "tiebreak", False)))},
            "tiebreak": self.phase not in ("lobby", "finished") and self._in_tiebreak(),
            **self._team_fields(key),
        }
