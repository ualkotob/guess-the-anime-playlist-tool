"""Key Frame in the queue: its deck, settings and session (the shared parts are in party_session).

The deck is the playlist's anime with their openings and endings. As soon as a theme is picked, a worker looks through
its file for a frame (key_frame_shots), a couple at a time, the next to play first.

The theme that's up plays in the app's own player, under the board, instead of as an audio clip: the song with the
backdrop over the whole picture, then the video through a hole the board leaves in it. The game's clock follows where
the player really is, so the seconds on the screen are the song's, whatever the loading or a slow stream does.
"""

from concurrent.futures import ThreadPoolExecutor
import random
import re
from threading import Event
import time

from core.app_logging import log_exception, log_warning
from core.game_state import state
from _app_scripts.queue_round import key_frame_shots, party_history, party_session
from _app_scripts.queue_round.key_frame_game import (DECK_MINIMUM, LEAD_IN, SNIPPET, THEME_PHASES, TITLE,
                                                     VIDEO_LEAD, Anime, Game, Settings)
from _app_scripts.queue_round.key_frame_stage import Stage
from _app_scripts.queue_round.party_session import PartyMode, PartySession, clip_sources
from _app_scripts.queue_round.plot_points import _franchises


BANNER = "banners/key_frame_round.webp"     # drawn by tools/build_key_frame_banner.py
AT_ONCE = 2             # themes looked through at the same time
RETRY = 3.0             # seconds before one that gave nothing is tried once more (its host can turn it away for a moment)
FADE = 0.35             # seconds for the song to come in, go out, or change how loud it is
QUIET = 0.5             # how loud it plays on under the last countdown
DOWNLOAD_LIMIT = 40.0   # seconds for a theme that isn't on the disk to download, before it's streamed instead
LOAD_LIMIT = 15.0       # seconds for a theme to start playing, or to reach the reveal, before it's given up on
ARRIVED = 0.3           # how near the place asked for counts as there
MARGINS = ("left", "top", "right", "bottom")
PLAYING_ON = ("recap", "finished")      # the last theme carries on under the round's scores and the final standings


def _points(value):
    return f"{value} PT" if value == 1 else f"{value} PTS"


def _coming_up():
    settings = MODE.settings
    return ("One frame of a theme's video is on the screen, and its song plays with the video hidden. "
            f"Set the second you think the frame appears, out of {SNIPPET}.\n"
            "Everyone picks a theme, and every pick is played.\n\n"
            f"The right second: +{_points(settings.exact)}. One off: +{_points(settings.near)}. "
            f"Two off: +{_points(settings.far)}")


def _slug(entry):
    """The theme an entry is a version of ("OP1" for OP1v2), or None if it isn't an opening or an ending."""
    from _app_scripts.file.metadata import metadata_fetch

    data = metadata_fetch.get_metadata(entry)
    found = re.match(r"(OP|ED)\d*", str(data.get("slug") or "").upper()) if isinstance(data, dict) else None
    return found.group() if found else None


def _build_deck(source, ranges):
    """The playlist's anime with their openings and endings, one version of each (on the deck worker)."""
    deck = []
    for data, title, _entry, tracks in party_session.collect_anime(source, one_per_series=False):
        film = str(data.get("type") or "").casefold() == "movie"       # its ending is mostly credits, with no shots to find
        themes = {}
        for entry in tracks:
            slug = _slug(entry)
            if slug and not (film and slug.startswith("ED")):
                themes.setdefault(slug, entry)
        if not themes:
            continue
        mal = str(data.get("mal") or data.get("mal_id") or "").strip()
        key = f"mal:{mal}" if mal else f"title:{title.casefold()}"
        deck.append(Anime(key, title, data["cover"], tuple((entry, slug) for slug, entry in themes.items()),
                          _franchises(data, key), party_session.tier_of(data, ranges)))
    return deck


def _song(entry):
    """A theme's song and artist, for the choices on the player page."""
    from _app_scripts.file.metadata import metadata_fetch
    from _app_scripts.information import information_popup

    data = metadata_fetch.get_metadata(entry)
    if not isinstance(data, dict):
        return ""
    title = information_popup.get_song_string(data, type="title")
    artist = information_popup.get_song_string(data, type="artist_string")
    return f"{title} by {artist}" if title and artist and artist != "N/A" else title or ""


def _downloaded(entry, stop):
    """Download a theme as the playlist does ahead of playing one, and return its file, or None. Reading a stream jumps
    about in it, which takes several requests at once, and the theme's host refuses those."""
    from _app_scripts.playback import cache_download
    from _app_scripts.playlists import entry_paths

    cache_download.download_to_cache(entry, silent=True)
    name = entry_paths.get_clean_filename(entry)
    ends = time.monotonic() + DOWNLOAD_LIMIT
    while cache_download.is_downloading(name) and time.monotonic() < ends:
        if stop.wait(.2):
            return None
    return None if cache_download.is_downloading(name) else entry_paths.get_file_path(entry)


def _find(card, stop):
    """A picked theme's file and its frame, (source, shot, still), or None (on a worker)."""
    from _app_scripts.toggles import censors

    if stop.is_set():
        return None
    resolved = clip_sources(card.tracks)
    if not resolved:
        return None
    source, entry = resolved
    if "://" in source:
        source = _downloaded(entry, stop) or source
    blocked = [(float(censor.get("start") or 0), float(censor.get("end") or 0))
               for censor in censors.get_file_censors(entry) or () if isinstance(censor, dict)]
    found = key_frame_shots.find(source, random.Random(), blocked=blocked, stop=stop)
    return (source, *found) if found else None


class Session(PartySession):
    STAGE = Stage
    LOG_PREFIX = "key_frame"
    LOG_PHASES = ("recap", "finished")
    HISTORY = "key_frame"       # the anime offered: the next game on this playlist offers fresh ones first

    def __init__(self, mode, game, next_index):
        super().__init__(mode, game, next_index)
        self.finders = ThreadPoolExecutor(max_workers=AT_ONCE, thread_name_prefix="key-frame")
        self.jobs = {}              # card id -> (its search, the event that stops it)
        self.sources = {}           # card id -> its file
        self.retry = {}             # card id -> when to search it again: its first search found nothing
        self.song = None            # (turn, number, card id) in the player
        self.song_state = ""        # "loading", "playing", "seeking" (paused until it gets there) or "leaving"
        self.song_since = 0.0       # when that began
        self.song_target = None     # where a seek is going, in the file
        self.song_level = 0.0
        self.song_time = None
        self.song_paused = False
        self.seek_since = None      # a jump while it plays: its position doesn't count until it's there
        self.jump = game.jump
        self.margins = (0, 0, 0, 0)
        player = state.widgets.player
        self.saved = {}             # the player's own settings, put back as the game closes
        for name in ("loop_file", "pause"):
            try:
                self.saved[name] = getattr(player._p, name)
            except Exception:
                self.saved[name] = False

    # ── the picks' frames ─────────────────────────────────────────────────
    def _after_tick(self, now):
        super()._after_tick(now)
        game = self.game
        wanted = game.wanted() if game.phase != "finished" else []
        for card_id, (job, stop) in list(self.jobs.items()):
            if card_id not in wanted:       # its player picked something else
                stop.set()
                job.cancel()
                del self.jobs[card_id]
            elif job.done():
                del self.jobs[card_id]
                try:
                    found = job.result()
                except Exception:
                    log_exception(f"Key Frame: finding a frame in {game.cards[card_id].metadata_entry} failed")
                    found = None
                if found is None:
                    if card_id not in self.retry:
                        self.retry[card_id] = now + RETRY
                        continue
                    log_warning(f"Key Frame: no frame could be had from {game.cards[card_id].metadata_entry}")
                    game.shot_failed(card_id, now)
                    continue
                source, shot, still = found
                self.sources[card_id] = source
                self.stage.stills[card_id] = still
                game.shot_ready(card_id, shot)
        for card_id in game.wanted() if game.phase != "finished" else ():
            if len(self.jobs) >= AT_ONCE:
                break
            if card_id not in self.jobs and now >= self.retry.get(card_id, now):
                stop = Event()
                self.jobs[card_id] = (self.finders.submit(_find, game.cards[card_id], stop), stop)
        for card_id in list(self.stage.stills):     # the frames of rounds gone by
            if card_id not in game.shots:
                del self.stage.stills[card_id]
                self.sources.pop(card_id, None)

    # ── the theme, in the app's player ────────────────────────────────────
    def _set(self, name, value):
        state.widgets.player._p.command_async("set", name, value)

    def _position(self):
        """Where the player is in the file, in seconds, or None if it isn't there yet."""
        return state.widgets.player._c_time_pos

    def _load_song(self, now):
        game, player = self.game, state.widgets.player
        self.song = (game.turn, game.number, game.card)
        self.song_state, self.song_since, self.song_level = "loading", now, 0.0
        self.seek_since, self.jump = None, game.jump
        player.set_volume(0)
        player.audio_set_mute(bool(state.controls.disable_video_audio))
        self._set("loop-file", "inf")       # it plays on under the scores
        player.set_media(self.sources[game.card], start_seconds=max(0.0, game.shot.start - LEAD_IN))
        player.play()
        self.song_paused = False

    def _unload_song(self):
        self.song, self.song_state, self.song_level = None, "", 0.0
        state.widgets.player.set_media(None)
        self._place_video(None)

    def _seek(self, position, now, wait):
        """Go somewhere in the file: with wait it stays paused there, else it plays on."""
        self.song_target = position
        state.widgets.player.set_time(round(position * 1000))
        if wait:
            self.song_state, self.song_since = "seeking", now
            self._pause_song(True)
        else:
            self.seek_since = now

    def _pause_song(self, paused):
        if paused != self.song_paused:
            self.song_paused = paused
            player = state.widgets.player
            player.pause() if paused else player.play()

    def _arrived(self):
        position = self._position()
        return position is not None and abs(position - self.song_target) < ARRIVED

    def _place_video(self, box):
        """Fit the video in a box on the screen (x0, y0, x1, y1), or the whole of it."""
        w, h = self.stage.player.get_osd_size()
        margins = (0, 0, 0, 0)
        if box and w and h:
            margins = tuple(round(share, 5) for share in (box[0] / w, box[1] / h, 1 - box[2] / w, 1 - box[3] / h))
        if margins != self.margins:
            self.margins = margins
            for side, share in zip(MARGINS, margins):
                self._set(f"video-margin-ratio-{side}", str(share))

    def _play_song(self, now):
        """Keep the player with the game: the theme that's up loaded, where it should be, as loud as it should be."""
        game = self.game
        phase = game.phase
        step = 0.0 if self.song_time is None else (now - self.song_time) / FADE
        self.song_time = now
        up = (game.turn, game.number, game.card) if phase in THEME_PHASES and game.card else None
        if self.song and self.song != up and phase not in PLAYING_ON:
            if self.song_state != "playing" or self.song_level <= 0:
                self._unload_song()
            else:
                self.song_state = "leaving"
        elif up and not self.song and phase in ("cue", "song", "late") and not game.paused:
            self._load_song(now)
        if self.song_state == "leaving":
            self.song_level = max(0.0, self.song_level - step)
            if self.song_level <= 0:
                self._unload_song()
        if not self.song:
            self.stage.video_ready = False
            return
        start = game.shot.start if self.song == up else 0.0
        if self.song_state == "loading" and not game.paused:
            position = self._position()
            if position is not None and state.widgets.player.is_playing():
                self.song_state = "playing"
            elif now - self.song_since > LOAD_LIMIT:
                self._unload_song()
                game.theme_lost(now)
                return
        reveal_from = start + game.shot.at - VIDEO_LEAD if self.song == up else 0.0
        if phase == "land" and self.song_state == "playing":
            self.song_level = max(0.0, self.song_level - step)      # out before the video is found
            if self.song_level <= 0:
                self._seek(reveal_from, now, wait=True)
        elif phase == "reveal" and self.song_state == "playing" and game.zero is None and self.seek_since is None:
            self._seek(reveal_from, now, wait=True)     # the host skipped the landing
        self.stage.video_ready = ((self.song_state == "seeking" and self._arrived())
                                  or (self.song_state == "playing" and phase in ("reveal", "result")))
        if self.song_state == "seeking" and phase in ("reveal", "result", *PLAYING_ON) and not game.paused:
            if self._arrived() or phase != "reveal":
                self.song_state = "playing"
                self._pause_song(False)
                self.seek_since = now       # it counts once it has moved on from here
            elif now - self.song_since > LOAD_LIMIT:
                game.theme_lost(now)
        if self.song_state != "seeking":
            self._pause_song(game.paused and phase != "finished")
        if self.song_state == "playing":
            target = 0.0 if phase == "land" else QUIET if phase == "late" else 1.0
            level = self.song_level
            self.song_level = min(target, level + step) if level < target else max(target, level - step)
            if self.song == up and phase != "land" and not game.paused:
                self._follow(now, start)
        state.widgets.player.set_volume(round(state.controls.volume_level * self.song_level))

    def _follow(self, now, start):
        """The game's clock takes the song's place, or after the host skips ahead, the song takes the clock's."""
        game = self.game
        if self.jump != game.jump:
            self.jump = game.jump
            self._seek(start + game.song_position(now), now, wait=False)
            return
        position = self._position()
        if position is None:
            return
        if self.seek_since is not None:
            if not (self._arrived() or position > self.song_target) and now - self.seek_since < 2:
                return
            self.seek_since = None
        game.song_at_now(position - start, now)

    def _audio(self, now, view):
        game = self.game
        finished = game.phase == "finished"
        if not game.paused or finished:
            self._release_break_music()
        self._play_song(now)
        self._place_video(self.stage.video_box if self.song else None)
        if game.turn != self.track_turn and not finished:
            self.track_turn = game.turn
            self.track_due = game.turn > 0
        # The music is for picking: a theme that's up, or playing on under the scores, has the sound to itself.
        self._background(not game.paused and not state.controls.disable_video_audio and self.song is None
                         and game.phase not in THEME_PHASES, now)

    def _info_card(self, view):
        """The theme's info, from its first second to its last."""
        if view["phase"] not in THEME_PHASES or (view["phase"] == "cue" and view["position"] is None):
            return None
        return self.game.card

    def _preload_cards(self):
        return [self.game.card_view(card_id) for card_id in self.game.picks.values()]

    def close(self):
        for job, stop in self.jobs.values():
            stop.set()
            job.cancel()
        self.finders.shutdown(wait=False, cancel_futures=True)
        self._unload_song()         # before the board comes down, or the video would show for a moment
        super().close()
        player = state.widgets.player
        loop = self.saved["loop_file"]
        self._set("loop-file", "no" if loop is False else "inf" if loop is True else str(loop))
        player.pause() if self.saved["pause"] else player.play()
        player.set_volume(state.controls.volume_level)


POINTS = "Points:"
MODE = PartyMode(
    key="key_frame", title=TITLE, settings=Settings, version=2, old_defaults={"rounds": {1: 2}},     # 2: no limit
    labels={"pick": "Pick a theme (seconds)",
            "endings": "Offer endings as well as openings",
            "reroll": "Re-roll: each player can swap all ten themes for new ones, once a round",
            "rounds": "Rounds per game: everyone's picks played (0 for no limit)",
            "target": "Target score (0 for none)",
            "tiebreak": "Tie for the lead: play on until someone's ahead",
            "exact": f"{POINTS} the right second",
            "near": f"{POINTS} one second off",
            "far": f"{POINTS} two seconds off"},
    limits={"pick": (10, 300), "endings": (0, 1), "reroll": (0, 1), "rounds": (0, 999), "target": (0, 999), "tiebreak": (0, 1),
            "exact": (0, 20), "near": (0, 20), "far": (0, 20)},
    build_deck=_build_deck, deck_args=lambda: (party_session.difficulty_ranges(),),
    minimum=lambda _settings: DECK_MINIMUM, requirement="anime with cover art and an opening or an ending",
    count_noun="anime",
    make_game=lambda anime, settings: Game(anime, settings, song_of=_song,
                                           past=party_history.recent(state.metadata.playlist, Session.HISTORY)),
    session=Session, coming_up=_coming_up, banner=BANNER,
    lobby_settings=("rounds", "target", "tiebreak", "endings"),
)
SETTINGS_VERSION = MODE.version

queued, queue_pending, active, finished, playing = MODE.queued, MODE.queue_pending, MODE.active, MODE.finished, MODE.playing
clear_queue, toggle_queue, open_settings = MODE.clear_queue, MODE.toggle_queue, MODE.open_settings
settings_config, load_settings = MODE.settings_config, MODE.load_settings
start, resume_playback, dismiss = MODE.start, MODE.resume_playback, MODE.dismiss
pause, advance, finish, close_window, click = MODE.pause, MODE.advance, MODE.finish, MODE.close_window, MODE.click


def __getattr__(name):
    if name == "_session":      # the running session, for tools poking at a live game
        return MODE._session
    raise AttributeError(name)
