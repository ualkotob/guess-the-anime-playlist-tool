"""Rules for Key Frame: one frame of an opening or ending is on the screen, about 20 seconds of its song play with the
video hidden, and everyone sets the second they think that frame appears.

A round opens with everyone picking a theme from ten of their own on the player page: mostly well known, a couple
less so and a couple obscure. Once a round (a setting) each of them can re-roll, swapping all ten for new ones; the
old ones don't come back. The picks are shuffled and played one after another, and that whole set is the round: the
round scores and the limits come after it.

A theme goes like this. The song starts a little before the part that counts, under a 3-2-1, so nobody starts cold.
Its seconds are counted on the screen, so a delayed stream changes nothing: a guess is a second on that counter, not
a tap in time with the song. The song then carries on under the last countdown. The guesses land on the counter, and
the opening itself plays from just before the frame, which scores the moment it comes up.

The answer is the one second the frame's shot first appears in, however long it stays up, and it comes up in the
middle of that second: half a second of slack either way. Points fall the further off a guess is.

When players set their second is nobody's business until the song is over (it would give the answer away): until then
it changes nothing anyone else can see.

The rules know nothing of files or players: the session finds each pick's frame (shot_ready, shot_failed) and says
where the song really is (song_at_now), and the clock follows that.
"""

from collections import Counter
from dataclasses import dataclass
import random

from _app_scripts.queue_round import party_history
from _app_scripts.queue_round.party_game import ALL_IN_SECONDS, RECAP_SECONDS, REROLL, PartyGame, token_flight


TITLE = "Key Frame"
SNIPPET = 20            # seconds of the song that count, 1 to 20 on the counter
INTRO = 2.0             # the song starts under the theme's introduction...
COUNT_IN = 3.0          # ...and a 3-2-1...
LEAD_IN = INTRO + COUNT_IN      # ...so this long before the first second
LATE = 5.0              # the last countdown, the song carrying on under it
VIDEO_LEAD = 4.0        # the reveal starts this long before the frame...
VIDEO_TAIL = 5.0        # ...and plays on this long after it, with the points
SLACK = 0.5             # the frame comes up this far into its second
LAND_HOLD = 0.3         # a beat after the last guess lands
NO_GUESSES = 1.2        # the pause before the reveal when nobody guessed
MIX = (6, 2, 2)         # the themes each player picks from: this many well known, middling and obscure
OFFERS = sum(MIX)
REROLL_LEFT = 15        # a re-roll leaves at least this many seconds to read the new ones
MIN_PLAYERS = 1         # fine solo too
DECK_MINIMUM = 40       # anime: four players' offers with none twice (a bigger room gets fewer each)
OPENING_SHARE = 0.8     # how often an anime with both is offered with an opening
LOADING_LIMIT = 60.0    # a pick whose frame still isn't found after this long waiting is dropped
FOLLOW = 0.12           # the clock moves to the song once they're this far apart
SAMPLES = 3             # the lobby's anime
THEME_PHASES = ("cue", "song", "late", "land", "reveal", "result")
GUESS_PHASES = ("cue", "song", "late")


@dataclass(frozen=True)
class Settings:
    pick: int = 30          # seconds to pick a theme (cut short once everyone has)
    endings: bool = True    # endings are offered too
    reroll: bool = True     # each player can swap all their themes for new ones, once a round
    rounds: int = 0         # the game ends after this many rounds (everyone's picks played); 0 for no limit
    target: int = 0         # ...or once someone has this many points; 0 for none
    tiebreak: bool = False  # a tie for the lead at the end plays on, a round at a time, until someone's ahead
    exact: int = 3          # points for the right second
    near: int = 2           # ...one second off
    far: int = 1            # ...two seconds off


@dataclass(frozen=True)
class Anime:
    id: str                 # "mal:<id>": the playlist history's key for it too
    title: str
    cover: str
    themes: tuple           # (entry, slug) each, one per theme
    franchises: frozenset = frozenset()
    tier: int = 0           # popularity group: 0 well known, 1 middling, 2 obscure


@dataclass(frozen=True)
class Card:
    """One anime's theme, dealt to a player."""
    id: str
    anime: str
    title: str
    cover: str
    theme: str              # "Opening 1"
    song: str
    metadata_entry: str
    tracks: tuple


@dataclass(frozen=True)
class Shot:
    """Where a theme's part starts in its file, and the second (1 to SNIPPET) its frame appears."""
    start: float
    answer: int

    @property
    def at(self):
        """When the frame comes up, in seconds from the start of the part."""
        return self.answer - 1 + SLACK


def theme_name(slug):
    """OP1 -> Opening 1."""
    kind = {"OP": "Opening", "ED": "Ending"}.get(slug[:2].upper())
    return f"{kind} {slug[2:]}".strip() if kind else slug


class Game(PartyGame):
    MIN_PLAYERS = MIN_PLAYERS
    ACTION_PHASES = ("pick",)               # the host can add time to the pick; the song sets the other clocks
    DROP_IN_ACTION_PHASES = ("pick",)
    ROUND_PHASES = ("pick", "loading", *THEME_PHASES)

    def __init__(self, anime, settings, *, rng=None, past=None, song_of=lambda entry: ""):
        super().__init__(settings, rng=rng)
        self.anime = {one.id: one for one in anime}
        self.song_of = song_of      # entry -> its song and artist, looked up as it's dealt
        deck = list(self.anime)
        self.rng.shuffle(deck)      # dealt from the end: what the last games on this playlist offered comes last
        self.deck = party_history.freshest_last(deck, str, past or {})
        self.cards = {}             # every theme dealt this game
        self.jump = 0               # goes up when the host skips ahead in the song: the player has to follow
        self.samples = None
        self._clear_round()

    def _clear_round(self):
        self.offers = {}            # player -> card ids
        self.taken = set()          # every anime offered this round, and its franchises: nobody is offered it again
        self.swapped = set()        # players who have re-rolled
        self.picks = {}             # player -> card id
        self.refused = {}           # player -> the title of a pick of theirs that couldn't be played
        self.queue = []             # (player, card id) still to play
        self.total = 0              # themes this round
        self.number = 0             # the one that's up, from 1
        self.shots = {}             # card id -> Shot, once found
        self.lost = []              # players whose pick couldn't be played
        self.waited_since = None
        self.played = []            # each finished theme, for the session log
        self.results = Counter()    # player -> points this round
        self._clear_theme()

    def _clear_theme(self):
        self.picker = None
        self.card = None
        self.guesses = {}           # player -> second
        self.zero = None            # when the part's first second starts, on the game's clock (None: not started)
        self.scored = {}            # player -> points for this theme, once the frame is up

    def _round_limit(self):
        return self.settings.rounds

    @property
    def shot(self):
        return self.shots.get(self.card)

    # ── dealing ───────────────────────────────────────────────────────────
    def _themes(self, anime):
        return [theme for theme in anime.themes if self.settings.endings or theme[1].upper().startswith("OP")]

    def _free(self, taken):
        """The anime that can still be offered, the freshest first: none of the taken ones or their franchises."""
        for anime_id in reversed(self.deck):
            anime = self.anime[anime_id]
            if anime_id not in taken and not anime.franchises & taken and self._themes(anime):
                yield anime

    def _deal(self, keys):
        """Themes for these players to pick from: MIX of each popularity group (the nearest one, where the playlist
        has none left), all from different franchises. Dealt round the table, so a small playlist in a big room runs
        short for everyone alike. Dealt anime go under the deck."""
        offers = {key: [] for key in keys}
        groups = [group for group, count in enumerate(MIX) for _ in range(count)]
        self.rng.shuffle(groups)
        for group in groups:
            for key in keys:
                best = None
                for anime in self._free(self.taken):
                    if best is None or abs(anime.tier - group) < abs(best.tier - group):
                        best = anime
                        if anime.tier == group:
                            break
                if best is None:
                    break
                self.taken |= best.franchises | {best.id}
                self.deck.remove(best.id)
                self.deck.insert(0, best.id)
                self.used_keys.append(best.id)
                offers[key].append(self._deal_theme(best))
        for offer in offers.values():
            self.rng.shuffle(offer)     # the groups aren't pointed out
        self.offers.update(offers)

    def _can_swap(self, key):
        """Whether a player can still re-roll: once a round, while there are ten more anime nobody's been offered."""
        if not self.settings.reroll or self.phase != "pick" or key not in self.offers or key in self.swapped:
            return False
        taken, left = set(self.taken), 0
        for anime in self._free(taken):     # each one counted rules out its franchises for the rest
            taken |= anime.franchises | {anime.id}
            left += 1
            if left == OFFERS:
                return True
        return False

    def _swap(self, key, now):
        """A player's re-roll: new themes for all of theirs, and any pick among them is off."""
        if not self._can_swap(key):
            return False
        self.swapped.add(key)
        self._deal([key])
        self.picks.pop(key, None)
        self.refused.pop(key, None)
        clock = self._clock(now)
        if self.deadline - clock < REROLL_LEFT:
            self._set_timer(clock, REROLL_LEFT, self.clock_setting)
        self._touch()
        return True

    def _deal_theme(self, anime):
        """One of the anime's themes: more often an opening, and the lower its number the likelier."""
        themes = self._themes(anime)
        openings = [theme for theme in themes if theme[1].upper().startswith("OP")]
        endings = [theme for theme in themes if theme not in openings]
        if openings and endings:
            themes = openings if self.rng.random() < OPENING_SHARE else endings
        weights = [1 / max(1, int("".join(filter(str.isdigit, slug)) or 1)) for _entry, slug in themes]
        entry, slug = self.rng.choices(themes, weights)[0]
        card_id = f"{anime.id}/{slug}/{len(self.cards)}"
        self.cards[card_id] = Card(card_id, anime.id, anime.title, anime.cover, theme_name(slug),
                                   self.song_of(entry) or "", entry, (entry,))
        return card_id

    # ── turns ─────────────────────────────────────────────────────────────
    def _start_turn(self, now):
        eligible = [key for key in self.rotation if key in self._active()]
        if len(eligible) < self.MIN_PLAYERS:
            return
        if self._limits_reached():
            self.finish(now)
            return
        self._clear_round()
        self._deal(eligible)
        self.turn += 1
        self._set_phase("pick", now, setting="pick")

    def _follow_players(self, now, arrivals=()):
        if self.phase == "pick":        # someone new gets themes to pick from too
            new = [key for key in self.rotation if key in self._active() and key not in self.offers]
            if new:
                self._deal(new)
                self._touch()
        super()._follow_players(now, arrivals)

    def _hurry(self, now):
        """Cut the pick short once everyone playing has one."""
        if self.paused or self.phase != "pick":
            return
        playing = self._active()
        end = self._clock(now) + ALL_IN_SECONDS
        if playing and playing <= set(self.picks) and (self.deadline is None or self.deadline > end):
            self.deadline = end
            self._touch()

    # ── actions ───────────────────────────────────────────────────────────
    def submit(self, key, event, now):
        """A theme picked (or all of them re-rolled), or a second set; picks and seconds can change until time's up."""
        if (key not in self.seats or key not in self._active() or event.get("game") != self.id
                or event.get("turn") != self.turn):
            return False
        if self.phase == "pick" and event.get("phase") == "pick":
            if self._clock(now) >= self.deadline:
                return False
            if event.get("choice") == REROLL:
                return self._swap(key, now)
            choice = event.get("card")
            if choice not in self.offers.get(key, ()):
                return False
            self.picks[key] = choice
            self.refused.pop(key, None)
            self.seats[key].played = True
            self._touch()
            self._hurry(now)
            return True
        # The page may be a phase behind (the song's phases run into each other): the theme's number is what counts.
        if self.phase in GUESS_PHASES and event.get("phase") in GUESS_PHASES:
            choice = event.get("choice")
            if event.get("question") != str(self.number) or not isinstance(choice, str) or not choice.isdigit():
                return False
            second = int(choice)
            if not 1 <= second <= SNIPPET:
                return False
            if self.phase == "late" and self.deadline is not None and self._clock(now) >= self.deadline:
                return False
            new = key not in self.guesses
            self.guesses[key] = second
            self.seats[key].played = True
            if new and self.phase == "late":
                self._touch()       # the count of who's in shows only now
            return True
        return False

    # ── the picks' frames ─────────────────────────────────────────────────
    def wanted(self):
        """The picks whose frames are still to be found, the next to play first."""
        ids = list(self.picks.values()) if self.phase == "pick" else [card_id for _key, card_id in self.queue]
        return [card_id for card_id in ids if card_id not in self.shots]

    def shot_ready(self, card_id, shot):
        self.shots[card_id] = shot

    def shot_failed(self, card_id, now):
        """No frame can be had from this pick. While picking, its player is asked for another; after, it's left out."""
        for key, picked in list(self.picks.items()):
            if picked != card_id:
                continue
            if self.phase == "pick":
                del self.picks[key]
                self.refused[key] = self.cards[card_id].title
                self.offers[key] = [other for other in self.offers[key] if other != card_id]
            elif (key, card_id) in self.queue:
                self.queue.remove((key, card_id))
                self.lost.append(key)
            self._touch()

    # ── the song's clock ──────────────────────────────────────────────────
    def song_position(self, now):
        """Seconds into the part (negative before it), by the game's clock; None before the song has started."""
        return None if self.zero is None else self._clock(now) - self.zero

    def song_at_now(self, position, now):
        """Where the song (or the video) really is: it has started, or the clock follows it if they've drifted."""
        current = self.song_position(now)
        if current is not None and abs(current - position) < FOLLOW:
            return
        started = self.zero is None
        self.zero = self._clock(now) - position
        self._time_phase(now)
        if started or abs(current - position) > .5:
            self._touch()

    def _phase_end(self):
        """When the running phase of a theme ends, in seconds into the part."""
        return {"cue": 0.0, "song": float(SNIPPET), "late": SNIPPET + LATE, "reveal": self.shot.at,
                "result": self.shot.at + VIDEO_TAIL}[self.phase]

    def _time_phase(self, now):
        """Time the phase by the song."""
        self._set_timer(self._clock(now), max(0.0, self.zero + self._phase_end() - self._clock(now)))

    def pause(self, now):
        if self.paused and self.zero is not None and self.phase != "finished":
            self.zero += now - self.pause_time
        super().pause(now)

    # ── the clock ─────────────────────────────────────────────────────────
    def tick(self, now):
        if self.phase == "loading" and not self.paused:
            self._next_theme(now)
            return
        super().tick(now)

    def advance(self, now):
        if self.paused:
            self.pause(now)
        if self.phase == "lobby":
            if self._lobby_start(now):
                self._start_turn(now)
        elif self.phase == "waiting":
            self._start_turn(now)
        elif self.phase == "pick":
            self._lock(now)
        elif self.phase == "loading":       # the host won't wait for the rest
            self._give_up(now)
        elif self.phase in ("cue", "song"):
            self._song_phase({"cue": "song", "song": "late"}[self.phase], now)
        elif self.phase == "late":
            self._land(now)
        elif self.phase == "land":
            self.zero = None                # the video says when it starts
            self._set_phase("reveal", now)
        elif self.phase == "reveal":
            self._score(now)
        elif self.phase == "result":
            self._next_theme(now)
        elif self.phase == "recap":
            if self._limits_reached():
                self.finish(now)
            else:
                self._next_turn(now)

    def _lock(self, now):
        """Time's up: the picks, in a random order."""
        if not self.picks:
            self._skip_turn(now, "Round skipped: nobody picked a theme.")
            return
        self.queue = [(key, self.picks[key]) for key in self.rotation if key in self.picks]
        self.rng.shuffle(self.queue)
        self.total = len(self.queue)
        self._next_theme(now)

    def _next_theme(self, now):
        """The next pick whose frame has been found, so one that's slow to load goes later; with none found yet,
        wait."""
        ready = next((item for item in self.queue if item[1] in self.shots), None)
        if ready is None and self.queue:
            clock = self._clock(now)
            if self.phase != "loading":
                self.waited_since = clock
                self._set_phase("loading", now)
            elif clock - self.waited_since > LOADING_LIMIT:
                self._give_up(now)
            return
        if ready is None:
            self._end_round(now)
            return
        self.queue.remove(ready)
        self._clear_theme()
        self.picker, self.card = ready
        self.number += 1
        self.total = self.number + len(self.queue)
        self._set_phase("cue", now)         # its clock starts with the song (song_at_now)

    def _give_up(self, now):
        self.lost.extend(key for key, _card in self.queue)
        self.queue = []
        self._end_round(now)

    def theme_lost(self, now):
        """The theme that's up won't play."""
        if self.phase not in THEME_PHASES:
            return
        if self.phase in ("reveal", "land"):    # only its video is missing: straight to the answer
            self.zero = self._clock(now) - self.shot.at
            self._score(now)
            return
        self.lost.append(self.picker)
        self.number -= 1
        self._next_theme(now)

    def _song_phase(self, phase, now):
        """The song runs on into the next phase. The host can get here early: the song then jumps to where it starts."""
        start = {"song": 0.0, "late": float(SNIPPET)}[phase]
        clock = self._clock(now)
        if self.zero is None or clock < self.zero + start - FOLLOW:
            self.zero = clock - start
            self.jump += 1
        self._set_phase(phase, now)
        self._time_phase(now)

    def _land(self, now):
        """The guesses fly to their seconds."""
        self._set_phase("land", now, token_flight(len(self.guesses)) + LAND_HOLD if self.guesses else NO_GUESSES)

    def points_for(self, second):
        settings = self.settings
        return {0: settings.exact, 1: settings.near, 2: settings.far}.get(abs(second - self.shot.answer), 0)

    def _score(self, now):
        """The frame is up: the points."""
        clock = self._clock(now)
        if self.zero is None or clock < self.zero + self.shot.at - FOLLOW:     # the host skipped to it
            self.zero = clock - self.shot.at
            self.jump += 1
        self.scored = {key: self.points_for(second) for key, second in self.guesses.items()}
        for key, points in self.scored.items():
            if points and key in self.seats:
                self.results[key] += points
                self._give(key, points)
        card, names = self.cards[self.card], {key: seat.name for key, seat in self.seats.items()}
        # Nested on purpose: a top-level "filename" would count the round as a played theme.
        self.played.append({"anime": card.title, "theme": card.theme, "entry": card.metadata_entry,
                            "picked_by": names.get(self.picker), "answer": self.shot.answer,
                            "guesses": {names[key]: second for key, second in self.guesses.items() if key in names}})
        self._set_phase("result", now)
        self._time_phase(now)

    def _end_round(self, now):
        if not self.played:
            self._skip_turn(now, "Round skipped: none of the themes picked could be played.")
            return
        self.rounds += 1
        self._set_phase("recap", now, RECAP_SECONDS)

    def finish(self, now):
        if self.phase == "finished":
            return
        self.paused = False
        self.pause_time = None
        self._set_phase("finished", now)

    # ── what everyone sees ────────────────────────────────────────────────
    def phase_status(self):
        """(names asked to act, names who have) for the scoreboard's ? and check marks. Nothing while the song's
        part plays: a check mark then would say when that player thinks the frame is."""
        if self.phase not in ("pick", "late"):
            return set(), set()
        asked = self._active()
        done = self.picks if self.phase == "pick" else self.guesses
        return {self.seats[key].name for key in asked}, {self.seats[key].name for key in asked if key in done}

    def turn_record(self):
        if not self.played or self.phase not in ("recap", "finished"):
            return None
        names = {key: seat.name for key, seat in self.seats.items()}
        return {"turn": self.rounds, "themes": list(self.played),
                "points": {names[key]: points for key, points in self.results.items() if key in names and points}}

    def card_view(self, card_id):
        card = self.cards[card_id]
        return {"id": card.id, "title": card.title, "cover": card.cover, "theme": card.theme, "song": card.song}

    def rules_samples(self):
        """For the lobby's pictures, picked once: a few of the best-known anime."""
        if self.samples is None:
            rng = random.Random()
            pool = [one for one in self.anime.values() if one.themes]
            least = min((one.tier for one in pool), default=0)
            known = [one for one in pool if one.tier == least]
            known = known if len(known) >= SAMPLES else pool
            self.samples = {"cards": [{"id": one.id, "title": one.title, "cover": one.cover,
                                       "theme": theme_name(one.themes[0][1])}
                                      for one in rng.sample(known, min(SAMPLES, len(known)))]}
        return self.samples

    def _clocks(self, now, key):
        """(seconds left, out of) for the clock shown. The screen counts only the 3-2-1 and the last seconds of a
        theme: its counter tells the rest. A player's page counts only the last seconds, as a clock running beside the
        song could be taken for the second to set."""
        remaining, duration = self.remaining(now), self.timer_duration
        if self.phase not in THEME_PHASES:
            return remaining, duration
        position = self.song_position(now)
        if position is None or self.phase not in GUESS_PHASES:
            return None, None
        if self.phase == "cue" and key is None:
            return (max(0.0, -position), COUNT_IN) if position >= -COUNT_IN else (None, None)
        return (remaining, LATE) if self.phase == "late" else (None, None)

    def view(self, now, key=None):
        phase = self.phase
        names = {player: seat.name for player, seat in self.seats.items()}
        active = self._active()
        up = phase in THEME_PHASES
        landed = phase in ("land", "reveal", "result")
        remaining, duration = self._clocks(now, key)
        waited_for = self.picks if phase == "pick" else self.guesses
        view = {
            **self._base_view(now, key),
            "remaining": remaining, "timer_duration": duration,
            "seconds": SNIPPET,
            "number": self.number if up else 0,
            "total": self.total if up else 0,
            "picker": names.get(self.picker) if up else None,
            "card": self.card_view(self.card) if up else None,
            # The answer goes out only once the frame is up, and the guesses only once they're final.
            "answer": self.shot.answer if phase == "result" else None,
            "guesses": [{"name": names[player], "second": second} for player, second in self.guesses.items()
                        if player in names] if landed else [],
            "results": [{"name": names[player], "points": points} for player, points in
                        sorted(self.scored.items(), key=lambda item: (-item[1], names.get(item[0], "").casefold()))
                        if player in names] if phase == "result" else [],
            "players": [{"name": names[player], "done": player in waited_for} for player in self.rotation
                        if player in active] if phase in ("pick", "late") else [],
            "lost": [names[player] for player in self.lost if player in names] if phase == "recap" else [],
            "scoring": {"exact": self.settings.exact, "near": self.settings.near, "far": self.settings.far},
            "endings": self.settings.endings,
            "offer_count": OFFERS,
            "reroll": self.settings.reroll,
            "last_turn": phase == "recap" and self._limits_reached(),
            "rules_samples": self.rules_samples() if key is None and phase == "lobby" else None,
            "seats": [{"name": names[player]} for player in self.rotation if player in active and phase == "lobby"],
            "standings": self._standings_view(key, self.results if phase == "recap" else None),
        }
        if key is None:
            view["position"] = self.song_position(now) if up else None
        else:
            view["offers"] = [self.card_view(card_id) for card_id in self.offers.get(key, ())] if phase == "pick" else []
            view["refused"] = self.refused.get(key) if phase == "pick" else None
            view["own_pick"] = self.picks.get(key) if phase == "pick" else None
            view["can_pick"] = phase == "pick" and key in active and bool(self.offers.get(key))
            view["can_reroll"] = key in active and self._can_swap(key)
            view["can_guess"] = phase in GUESS_PHASES and key in active
            view["own_guess"] = self.guesses.get(key) if up else None
            view["own_points"] = self.scored.get(key) if phase == "result" else None
        return view
