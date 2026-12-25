"""Rules for Casting, with the mechanics of Role Models: the group votes on one of six anime, then everyone secretly
casts the players as its characters, one role each, themselves included. Each role goes to whoever most people cast
in it, and you score for agreeing with the group, and for landing the role you cast yourself in.

The six shows on offer are 3 popular, 2 middling and 1 obscure, each the freshest on the playlist in its popularity
group, and each with at least as many pictured characters as there are players. A show's roles are its best-known
characters (main ones first, then supporting ones by AniList favourites), with the last slot a wildcard from deeper
in the supporting cast, chosen when the show is offered so the player page can show the cast with the vote. A tied
vote is settled at random, shown as a spin.

Each player plays one role, so the cast is settled one role at a time, the clearest majority first: for every open
role, its leaders are the uncast players with the most votes; the role whose leaders have the most votes is settled
next (on a tie, the one with fewer leaders, then the earlier role). Tied leaders are settled by a coin flip. A role
nobody left has a vote for goes to a random uncast player, or the last one, by elimination. The reveal follows that
order, and each role scores when its player is revealed.

A round is one show. At the end of the game the credits scroll through every player's roles in vote order, then the final
standings; a game the host ends at once skips the credits.
"""

from collections import Counter
from dataclasses import dataclass
import math
import random

from _app_scripts.queue_round import party_history
from _app_scripts.queue_round.party_game import (
    ALL_IN_SECONDS, RECAP_SECONDS, TOKEN_MOVE_TIME, TOKEN_WAIT, PartyGame, token_flight,
)


TITLE = "Casting"
MIN_PLAYERS = 2
MAX_PLAYERS = 25        # AniList gives us at most 25 characters a show
OFFERS = (3, 2, 1)      # shows offered from each popularity group: popular, middling, obscure
DONE = "done"           # the choice that locks a cast in
CLEAR = "none"          # the choice that empties a role
PICK_HOLD = 3.0         # the chosen show on screen before casting starts
SPIN = 2.5              # a tied vote spinning between the tied shows
FLIP = 2.5              # a tie for a role: the coin flip (a spinner for three or more)
VOTE_READ_HOLD = 1.0   # let the audience read the votes before the result or tie animation
STAMP_HOLD = 3.6       # time to read the casting result and the points
RETURN_SECONDS = 1.4   # the portrait shrinks back and the group sees the cast so far
CREDITS_COLUMNS = 5    # roles per scrolling row
CREDITS_ROW_SECONDS = 5.45
CREDITS_TRAVEL_SECONDS = 9.0  # time for a row to enter and leave the viewport
ROUND_PHASES = ("vote", "pick", "cast", "reveal")


@dataclass(frozen=True)
class Settings:
    vote: int = 30          # seconds to vote on the show (cut short once everyone has)
    cast: int = 40          # seconds to cast the show...
    per_role: int = 8       # ...plus this many for each role (cut short once everyone's locked in)
    photo: int = 8          # seconds on the cast photo once every role is revealed
    wildcard: bool = True   # the last role is a lesser-known character
    rounds: int = 0         # the game ends after this many shows; 0 for no limit
    target: int = 0         # ...or once someone reaches this score; 0 for none
    tiebreak: bool = False  # a tie for the lead at the end plays on, a show at a time, until someone's ahead
    agree: int = 1          # for each role where you picked the player who got it
    yourself: int = 1       # for landing the role you cast yourself in


@dataclass(frozen=True)
class Character:
    name: str
    image: str              # AniList's picture of them
    main: bool = False
    favourites: int | None = None


@dataclass(frozen=True)
class Show:
    id: str                 # "anime:<group>": the playlist history's key for it too
    title: str
    cover: str
    group: str
    characters: tuple = ()  # Character, best known first: main ones, then supporting ones by favourites
    tracks: tuple = ()
    metadata_entry: str | None = None
    tier: int = 0           # popularity group: 0 well known, 1 middling, 2 obscure


@dataclass(frozen=True)
class CastCredit:
    round: int
    show: str
    character: int
    votes: int
    voters: int


def choose_roles(show, count, rng, wildcard=True):
    """The characters (indices) a show is cast with: its best-known ones, the last a wildcard from deeper in the
    supporting cast (below the next best-known one, when there's a choice)."""
    ranked = list(range(len(show.characters)))
    if not wildcard or count >= len(ranked) or count < 2:
        return ranked[:count]
    deeper = [index for index in ranked[count - 1:] if not show.characters[index].main]
    if len(deeper) > 1:
        deeper = deeper[1:]
    return ranked[:count - 1] + [rng.choice(deeper) if deeper else ranked[count - 1]]


def settle(roles, casts, rng):
    """Who plays each role, clearest first: [{role, winner, method, tied, votes}], players as indices.

    casts is {voter: [player index or None for each role]}. method is "votes" (a clear leader), "flip" (tied
    leaders), "draw" (nobody uncast had a vote: one of them at random) or "left" (the last uncast player)."""
    votes = [{} for _ in range(roles)]
    for voter, cast in casts.items():
        for role, player in enumerate(cast[:roles]):
            if player is not None:
                votes[role].setdefault(player, []).append(voter)
    open_roles, uncast, steps = list(range(roles)), set(range(roles)), []
    while open_roles:
        best = None
        for role in open_roles:
            counts = {player: len(votes[role].get(player, ())) for player in uncast}
            top = max(counts.values())
            leaders = sorted(player for player in uncast if counts[player] == top) if top else sorted(uncast)
            rank = (top, -len(leaders), -role)
            if best is None or rank > best[0]:
                best = (rank, role, top, leaders)
        _rank, role, top, leaders = best
        winner = leaders[0] if len(leaders) == 1 else rng.choice(leaders)
        method = ("votes" if len(leaders) == 1 else "flip") if top else ("left" if len(leaders) == 1 else "draw")
        steps.append({"role": role, "winner": winner, "method": method, "tied": leaders if len(leaders) > 1 else [],
                      "votes": {player: list(voters) for player, voters in votes[role].items()}})
        open_roles.remove(role)
        uncast.discard(winner)
    return steps


def unanimous(step):
    """Every vote for the role went to the one who got it: the tokens fly together, and it's quick."""
    return bool(step["votes"]) and set(step["votes"]) == {step["winner"]}


def step_times(step):
    """(when the tokens have landed, when the coin flip is over, how long the step lasts) from its start."""
    count = sum(len(voters) for voters in step["votes"].values())
    landed = (TOKEN_WAIT + TOKEN_MOVE_TIME if unanimous(step) else token_flight(count)) if count else 0.6
    flipped = landed + VOTE_READ_HOLD + (FLIP if step["method"] in ("flip", "draw") else 0.0)
    return landed, flipped, flipped + STAMP_HOLD + RETURN_SECONDS


def vote_landed(count):
    return token_flight(count) if count else 0.4


def credit_rows(role_counts):
    return sum(math.ceil(count / CREDITS_COLUMNS) for count in role_counts)


def credits_duration(role_counts):
    return CREDITS_TRAVEL_SECONDS + CREDITS_ROW_SECONDS * credit_rows(role_counts)


class Game(PartyGame):
    DROP_IN_ACTION_PHASES = ("vote", "cast")
    ACTION_PHASES = ("vote", "cast")     # the host can add time to these
    MIN_PLAYERS = MIN_PLAYERS
    ROUND_PHASES = ("waiting", *ROUND_PHASES)
    OPENING_PHASES = ("vote",)
    ROUND_NOUN = "show"

    def __init__(self, cards, settings, *, rng=None, past=None):
        super().__init__(settings, rng=rng)
        self.cards = {card.id: card for card in cards}
        ids = list(self.cards)
        self.rng.shuffle(ids)
        # Dealt from the end: what the last games on this playlist offered comes round last.
        self.deck = party_history.freshest_last(ids, str, past or {})
        self.picked = set()         # shows cast this game: not offered again until most have been
        self.round_players = []     # who's in this round, in turn order: the players to cast, and the casters
        self.offers = []            # show ids on the ballot, in their places
        self.offer_roles = {}       # show id -> its roles (character indices), chosen as it's offered
        self.votes = {}             # player -> the offer they voted for
        self.vote_tie = []          # offers tied at the top of the vote, spun between
        self.show = None            # the chosen show's id
        self.roles = []             # its characters (indices), in their places
        self.casts = {}             # player -> [player index or None, for each role]
        self.done = set()           # players who've locked their cast in
        self.steps = []             # the settled cast, in reveal order
        self.step_index = -1
        self.scored_steps = 0       # steps whose points are in
        self.results = Counter()    # player -> points this round
        self.playing = None         # the show whose theme plays
        self.landed = {}            # player -> [CastCredit]
        self.samples = None         # the lobby's sample shows and characters (see rules_samples)

    @property
    def capacity(self):
        return MAX_PLAYERS

    def _round_limit(self):
        return self.settings.rounds

    # ── the ballot ────────────────────────────────────────────────────────
    def _offer(self, count):
        """Six shows with at least count characters: per popularity group the freshest, nearest group when one is
        short, none cast this game while others are left. Offered ones go to the bottom of the pile."""
        fits = [card_id for card_id in self.deck if len(self.cards[card_id].characters) >= count]
        fresh = [card_id for card_id in fits if card_id not in self.picked]
        if len(fresh) < sum(OFFERS):
            self.picked = set()             # nearly every show cast: all back in
            fresh = fits
        chosen = []
        for tier, wanted in enumerate(OFFERS):
            for _ in range(wanted):
                best = None
                for card_id in reversed(fresh):
                    if card_id in chosen:
                        continue
                    distance = abs(self.cards[card_id].tier - tier)
                    if best is None or distance < best[0]:
                        best = (distance, card_id)
                        if not distance:
                            break
                if best:
                    chosen.append(best[1])
        self.deck = chosen + [card_id for card_id in self.deck if card_id not in chosen]
        self.used_keys.extend(chosen)
        self.rng.shuffle(chosen)
        self.offer_roles = {card_id: choose_roles(self.cards[card_id], count, self.rng, self.settings.wildcard)
                            for card_id in chosen}
        return chosen

    # ── turns ─────────────────────────────────────────────────────────────
    def _start_turn(self, now):
        eligible = self._active()
        if len(eligible) < self.MIN_PLAYERS:
            return
        if self._limits_reached():
            self._end(now)
            return
        players = [key for key in self.rotation if key in eligible]
        offers = self._offer(len(players))
        if not offers:      # waits for the players to change (a few fewer, and a show may fit)
            note = f"No show on the playlist has {len(players)} pictured characters."
            if self.status != note:
                self.status = note
                self._touch()
            return
        self.round_players = players
        self.offers = offers
        self.votes, self.vote_tie = {}, []
        self.show, self.roles = None, []
        self.casts, self.done = {}, set()
        self.steps, self.step_index, self.scored_steps = [], -1, 0
        self.results = Counter()
        self.playing = None
        self.turn += 1
        self._mark_played(players)
        self._set_phase("vote", now, setting="vote")

    def _next_turn(self, now, status=""):
        if self.ending_after_round:
            self._end(now)
            return
        super()._next_turn(now, status)

    def request_end_after_round(self, now):
        if self.phase == "waiting":     # between rounds: the credits, then the end
            self._end(now)
        else:
            super().request_end_after_round(now)

    def _playing(self):
        """All active players may vote and cast, including guest casters with no role of their own."""
        active = self._active()
        return [key for key in self.rotation if key in active]

    def _admit_round_players(self, now):
        """Before casting begins, add a role for an arrival if the offered or selected shows have room."""
        if self.phase not in ("vote", "pick") or self.remaining(now) == 0:
            return []
        shows = self.offers if self.phase == "vote" else [self.show]
        arrivals = []
        for key in self._playing():
            if key in self.round_players:
                continue
            if any(len(self.cards[show].characters) <= len(self.round_players) for show in shows):
                break
            for show in shows:
                roles = self.offer_roles[show]
                extra = next(index for index in range(len(self.cards[show].characters)) if index not in roles)
                if self.settings.wildcard and len(roles) < len(self.cards[show].characters) - 1:
                    roles.insert(len(roles) - 1, extra)  # keep the existing wildcard in its last slot
                else:
                    roles.append(extra)
                if show == self.show:
                    self.roles = list(roles)
            self.round_players.append(key)
            arrivals.append(key)
        if arrivals:
            self._mark_played(arrivals)
            self._touch()
        return arrivals

    def _hurry(self, now):
        """Cut the clock short once everyone playing has voted, or locked their cast in."""
        if self.paused or self.phase not in ("vote", "cast"):
            return
        playing = self._playing()
        finished = self.votes if self.phase == "vote" else self.done
        end = self._clock(now) + ALL_IN_SECONDS
        if playing and all(key in finished for key in playing) and (self.deadline is None or self.deadline > end):
            self.deadline = end
            self._touch()

    # ── actions ───────────────────────────────────────────────────────────
    def submit(self, key, event, now):
        if (key not in self._active() or event.get("game") != self.id
                or event.get("turn") != self.turn or event.get("phase") != self.phase):
            return False
        if self.deadline is not None and self._clock(now) >= self.deadline:
            return False
        choice = event.get("choice")
        if self.phase == "vote":
            if not (isinstance(choice, str) and choice.isdigit() and int(choice) < len(self.offers)):
                return False
            self.votes[key] = int(choice)
        elif self.phase == "cast":
            if not self._cast(key, event.get("card"), choice):
                return False
        else:
            return False
        self.seats[key].played = True
        self._hurry(now)
        self._touch()
        return True

    def _cast(self, key, card, choice):
        """Put a player in a role (one already in another role swaps with whoever had this one), empty a role, or
        lock the cast in once every role is filled. A change unlocks it."""
        count = len(self.roles)
        cast = self.casts.setdefault(key, [None] * count)
        if choice == DONE:
            if None in cast or key in self.done:
                return False
            self.done.add(key)
            return True
        if not (isinstance(card, str) and card.startswith("r") and card[1:].isdigit() and int(card[1:]) < count):
            return False
        role = int(card[1:])
        if choice == CLEAR:
            cast[role] = None
        elif isinstance(choice, str) and choice.isdigit() and int(choice) < count:
            player = int(choice)
            if player in cast:
                cast[cast.index(player)] = cast[role]
            cast[role] = player
        else:
            return False
        self.done.discard(key)
        return True

    # ── the clock ─────────────────────────────────────────────────────────
    def tick(self, now):
        if not self.paused:
            if self.phase == "pick" and self.playing is None and self.remaining(now) <= PICK_HOLD:
                self.playing = self.show
                self._touch()
            elif self.phase == "reveal" and self.scored_steps == self.step_index:
                _, flipped, _ = step_times(self.steps[self.step_index])
                if now >= self.clock_start + flipped:
                    self._score_step()
                    self._touch()
        super().tick(now)

    def advance(self, now):
        if self.paused:
            self.pause(now)
        if self.phase == "lobby":
            if self._lobby_start(now):
                self._start_turn(now)
        elif self.phase == "waiting":
            self._start_turn(now)
        elif self.phase == "vote":
            self._close_vote(now)
        elif self.phase == "pick":
            self._start_casting(now)
        elif self.phase == "cast":
            self._close_cast(now)
        elif self.phase == "reveal":
            self._score_step()
            self._next_step(now)
        elif self.phase == "photo":
            self._set_phase("recap", now, RECAP_SECONDS)
        elif self.phase == "recap":
            if self._limits_reached():
                self._end(now)
            else:
                self._next_turn(now)
        elif self.phase == "credits":
            self.finish(now)

    def _close_vote(self, now):
        """The most votes wins; a tie (or no votes at all) is settled at random, spinning between the tied shows."""
        counts = Counter(self.votes.values())
        top = max(counts.values(), default=0)
        tied = sorted(place for place in range(len(self.offers)) if counts[place] == top)
        place = tied[0] if len(tied) == 1 else self.rng.choice(tied)
        self.vote_tie = tied if len(tied) > 1 else []
        self.show = self.offers[place]
        self.roles = list(self.offer_roles[self.show])
        self.picked.add(self.show)
        self.used_keys.append(self.show)
        hold = vote_landed(len(self.votes)) + (SPIN if self.vote_tie else 0.0) + PICK_HOLD
        self._set_phase("pick", now, hold)

    def _start_casting(self, now):
        self.playing = self.show
        self.casts, self.done = {}, set()
        self._set_phase("cast", now, self.settings.cast + self.settings.per_role * len(self.roles))

    def _close_cast(self, now):
        """The casts go in as they stand, locked in or not, and the cast is settled."""
        self.steps = settle(len(self.roles), self.casts, self.rng)
        self.step_index = -1
        self.scored_steps = 0
        self._next_step(now)

    def _next_step(self, now):
        if self.step_index + 1 < len(self.steps):
            self.step_index += 1
            self._set_phase("reveal", now, step_times(self.steps[self.step_index])[2])
        else:
            self.rounds += 1
            self._set_phase("photo", now, setting="photo")

    def _step_points(self, step):
        """The points for agreeing with the result, plus the self-casting bonus."""
        role, winner = step["role"], step["winner"]
        points = Counter()
        for voter in step["votes"].get(winner, ()):
            points[voter] += self.settings.agree
        player = self.round_players[winner]
        if self.casts.get(player, [None] * len(self.roles))[role] == winner:
            points[player] += self.settings.yourself
        return points

    def _score_step(self):
        """Score each role exactly once when its result is shown, or when the host advances past it."""
        if self.step_index < self.scored_steps or self.step_index >= len(self.steps):
            return
        step = self.steps[self.step_index]
        player = self.round_players[step["winner"]]
        points = self._step_points(step)
        step["points"] = dict(points)
        step["self_bonus"] = (self.settings.yourself if self.casts.get(player, [None] * len(self.roles))[step["role"]]
                              == step["winner"] else 0)
        for key, value in points.items():
            if value and key in self.seats:
                self._give(key, value)
                self.results[key] += value
        votes = len(step["votes"].get(step["winner"], ()))
        voters = sum(len(voters) for voters in step["votes"].values())
        self.landed.setdefault(player, []).append(
            CastCredit(self.rounds + 1, self.show, self.roles[step["role"]], votes, voters))
        self.scored_steps = self.step_index + 1

    def _end(self, now):
        """The credits, if anyone has landed a role; then the final standings."""
        if self.landed and self.phase not in ("credits", "finished"):
            self.paused, self.pause_time = False, None
            self._set_phase("credits", now, self._credits_duration())
        else:
            self.finish(now)

    def finish(self, now):
        if self.phase == "finished":
            return
        if self.phase == "reveal":      # ended mid-reveal: the rest of the cast still scores
            while self.step_index < len(self.steps):
                self._score_step()
                self.step_index += 1
            self.rounds += 1
        self.paused = False
        self.pause_time = None
        self._set_phase("finished", now)

    # ── what everyone sees ────────────────────────────────────────────────
    def phase_status(self):
        """(names asked to act, names who have) for the scoreboard's ? and check marks."""
        if self.phase not in ("vote", "cast"):
            return set(), set()
        finished = self.votes if self.phase == "vote" else self.done
        playing = self._playing()
        return {self.seats[key].name for key in playing}, {self.seats[key].name for key in playing if key in finished}

    def _character(self, show_id, index):
        return self.cards[show_id].characters[index]

    def role_view(self, place, show_id=None, character=None):
        """A role on the board: the character's portrait and name."""
        show_id = show_id or self.show
        if character is None:
            character = self.roles[place]
        person = self._character(show_id, character)
        roles = self.roles if show_id == self.show else self.offer_roles.get(show_id, ())
        count = len(roles)
        return {"place": place, "id": f"role:{show_id}:{character}", "cover": person.image, "title": person.name,
                "name": person.name, "anime": self.cards[show_id].title, "main": person.main,
                # (as choose_roles deals one: the last of two or more, from a show with characters to spare)
                "wildcard": (self.settings.wildcard and 2 <= count < len(self.cards[show_id].characters)
                             and place == count - 1 and not person.main)}

    def _credit_players(self):
        return [key for key in self.rotation if key in self.landed and key in self.seats]

    def _credits_duration(self):
        return credits_duration(len(self.landed[player]) for player in self._credit_players())

    def turn_record(self):
        """The round for the session log, once it's been revealed."""
        if not (self.show and self.steps and self.scored_steps == len(self.steps)):
            return None
        name = {key: seat.name for key, seat in self.seats.items()}
        show = self.cards[self.show]
        cast, cast_votes = {}, {}
        for step in self.steps:
            player = self.round_players[step["winner"]]
            character = show.characters[self.roles[step["role"]]].name
            cast[character] = name.get(player)
            cast_votes[character] = {"votes": len(step["votes"].get(step["winner"], ())),
                                     "voters": sum(len(voters) for voters in step["votes"].values())}
        return {
            "turn": self.rounds,
            # Nested on purpose: a top-level "filename" would count the round as a played theme.
            "show": {"title": show.title, "entry": show.metadata_entry},
            "cast": cast,
            "cast_votes": cast_votes,
            "points": {name[key]: points for key, points in self.results.items() if key in name},
        }

    def card_view(self, card_id):
        card = self.cards[card_id]
        return {"id": card.id, "title": card.title, "cover": card.cover}

    def player_view(self, now, key, host=False):
        return self.view(now, key)

    def rules_samples(self):
        """For the lobby's pictures, picked once: three well-known shows, and three characters of the first with
        pictures."""
        if self.samples is None:
            shows = [show for show in self.cards.values() if sum(1 for person in show.characters if person.image) >= 3]
            least = min((show.tier for show in shows), default=0)
            known = [show for show in shows if show.tier == least]
            picked = random.Random().sample(known if len(known) >= 3 else shows, min(3, len(shows)))
            self.samples = {}
            if len(picked) == 3:
                cast = [person for person in picked[0].characters if person.image][:3]
                self.samples = {"shows": [self.card_view(show.id) for show in picked],
                                "cast": [{"cover": person.image, "title": person.name, "name": person.name}
                                         for person in cast]}
        return self.samples

    def view(self, now, key=None):
        active = self._active()
        name = {player: seat.name for player, seat in self.seats.items()}
        phase = self.phase
        dealt = key in self.round_players
        playing = self._playing()
        offers = []
        if phase in ("vote", "pick"):
            counts = Counter(self.votes.values())
            for place, card_id in enumerate(self.offers):
                show = self.cards[card_id]
                offers.append({
                    **self.card_view(card_id), "place": place,
                    "cast": [self.role_view(index, card_id, character)
                             for index, character in enumerate(self.offer_roles.get(card_id, ()))],
                    # Who voted for what stays hidden until the vote closes.
                    "voters": [name[voter] for voter in self.rotation
                               if self.votes.get(voter) == place and voter in name] if phase == "pick" else [],
                    "votes": counts[place] if phase == "pick" else 0,
                    "chosen": phase == "pick" and card_id == self.show,
                    "tied": phase == "pick" and place in self.vote_tie, "tier": show.tier})
        in_show = self.show is not None and phase in ("cast", "reveal", "photo", "recap")
        cast_names = [name.get(player, "?") for player in self.round_players] if in_show or phase == "pick" else []
        settled = {}        # role -> player index, for the roles already revealed (all of them from the photo on)
        shown = self.scored_steps if in_show else 0
        for step in self.steps[:shown]:
            settled[step["role"]] = step["winner"]
        roles = []
        if in_show:
            for place in range(len(self.roles)):
                player = settled.get(place)
                roles.append({**self.role_view(place), "player": cast_names[player] if player is not None else None})
        step_view = None
        if phase == "reveal" and 0 <= self.step_index < len(self.steps):
            step = self.steps[self.step_index]
            taken = {}
            for earlier in self.steps[:self.step_index]:
                taken[earlier["winner"]] = self.role_view(earlier["role"])["name"]
            candidates = sorted(step["votes"], key=lambda player: (-len(step["votes"][player]), player))
            if step["method"] == "draw":
                candidates.extend(player for player in step["tied"] if player not in candidates)
            elif step["winner"] not in candidates:
                candidates.append(step["winner"])
            landed, flipped, total = step_times(step)
            winner_key = self.round_players[step["winner"]]
            own_role = self.casts.get(winner_key, [None] * len(self.roles))[step["role"]] == step["winner"]
            points = step["points"] if "points" in step else self._step_points(step)
            step_view = {
                "number": self.step_index + 1, "of": len(self.steps), "role": step["role"],
                "winner": cast_names[step["winner"]], "method": step["method"],
                "tied": [cast_names[player] for player in step["tied"]],
                "candidates": [{"name": cast_names[player], "voters": [name[voter] for voter in step["votes"].get(player, ())
                                                                       if voter in name],
                                "taken": taken.get(player)} for player in candidates],
                "unanimous": unanimous(step), "landed": landed, "decision_at": landed + VOTE_READ_HOLD,
                "flipped": flipped, "duration": total,
                "votes": len(step["votes"].get(step["winner"], ())),
                "voters": sum(len(voters) for voters in step["votes"].values()),
                "return_at": total - RETURN_SECONDS, "decided": self.scored_steps > self.step_index,
                "awards": [{"name": name[voter], "points": value} for voter, value in points.items()
                           if voter in name and value],
                "agreed": [name[voter] for voter in step["votes"].get(step["winner"], ()) if voter in name],
                "yourself": own_role, "self_bonus": step.get("self_bonus", self.settings.yourself if own_role else 0),
            }
        own_cast = self.casts.get(key) if in_show else None
        index = self.round_players.index(key) if dealt else None
        credits = []
        if phase in ("credits", "finished"):
            for player in self._credit_players():
                ranked = sorted(self.landed[player],
                                key=lambda credit: (-credit.votes, -credit.votes / max(1, credit.voters), credit.round))
                credits.append({"name": name[player], "roles": [
                    {**self.role_view(0, credit.show, credit.character), "round": credit.round,
                     "show": self.cards[credit.show].title, "votes": credit.votes, "voters": credit.voters}
                    for credit in ranked]})
        return {
            **self._base_view(now, key),
            "offers": offers,
            "own_vote": self.votes.get(key) if phase in ("vote", "pick") else None,
            "pick_hold": PICK_HOLD,     # the pick's last seconds: the chosen show is up on the screen
            "show": {**self.card_view(self.show)} if self.show and (in_show or phase == "pick") else None,
            "roles": roles,
            "cast_players": [{"index": place, "name": player} for place, player in enumerate(cast_names)],
            "casters": [{"name": name[player]} for player in self.rotation
                        if in_show and (player in self.round_players or player in self.casts)],
            "own_cast": list(own_cast) if own_cast is not None else ([None] * len(self.roles)
                         if in_show and (dealt or (phase == "cast" and key in active)) else None),
            "own_index": index,
            "step": step_view,
            "players": [{"name": name[player], "done": (player in self.votes) if phase == "vote" else player in self.done}
                        for player in playing if player in name] if phase in ("vote", "cast") else [],
            "ready": sum(player in (self.votes if phase == "vote" else self.done) for player in playing)
            if phase in ("vote", "cast") else 0,
            "casting": len(playing) if phase in ("vote", "cast") else 0,
            "locked": key in self.done,
            "can_vote": key in active and phase == "vote",
            "can_cast": key in active and phase == "cast",
            "guest_caster": key in active and not dealt and phase in ("vote", "pick", "cast"),
            "joined_late": key in self.seats and not dealt and key not in self.casts and phase == "reveal",
            "credits": credits,
            "credits_duration": self._credits_duration() if credits else 0,
            "awards": [{"name": name[player], "points": points} for player, points in self.results.items()
                       if player in name and points] if phase in ("photo", "recap") else [],
            "own_points": self.results.get(key, 0) if phase in ("reveal", "photo", "recap") else None,
            "scoring": {field: getattr(self.settings, field) for field in ("agree", "yourself")},
            "wildcard": self.settings.wildcard,
            "waiting_for": [name[player] for player in playing
                            if player not in (self.votes if phase == "vote" else self.done)] if phase in ("vote", "cast") else [],
            "playing": self.playing if phase != "finished" else None,
            "last_turn": phase == "recap" and self._limits_reached(),
            "seats": [{"name": self.seats[player].name} for player in self.rotation
                      if player in active and phase == "lobby"],
            # The lobby's pictures (the screen's alone: the player page has no use for them).
            "rules_samples": self.rules_samples() if key is None and phase == "lobby" else None,
            "standings": self._standings_view(key, self.results if phase in ("reveal", "photo", "recap") else None),
        }
