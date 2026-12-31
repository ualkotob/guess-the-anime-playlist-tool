"""Queue, settings and the running session shared by the party games (Storyteller, Timeline).

A PartyMode is one game's entry in the queue menu: it builds the deck from the
playlist, keeps the game's settings, and starts and dismisses its session. A
PartySession is a game in progress: it seats players from the player page,
passes their actions to the rules, and drives the TV board, the scoreboard,
the session log, reveal clips and background music.
"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, fields
import hashlib
import json
import random
import re
from threading import Thread
import time
import tkinter as tk
from tkinter import messagebox

from PIL import Image

from core.app_logging import log_exception
from core.game_state import state
from _app_scripts.file import scoreboard_control
from _app_scripts.file.banners import open_banner
from _app_scripts.file.web_server import web_server
from _app_scripts.playback import media_player
from _app_scripts.queue_round import party_lobby, party_rules_book, party_teams
from _app_scripts.queue_round.party_game import EXTEND_SECONDS, RECAP_SECONDS


BGM_FADE = 0.6              # seconds for background music to fade out or back in
CLIP_FADE_IN = 0.8          # seconds for a reveal clip to fade in
CLIP_FADE_OUT = 0.35        # seconds for a reveal clip to fade out before the next card
CLIP_SPAN = 25              # minimum seconds to leave in a theme when choosing its start
CLIP_SEAM = 1.5             # seconds a theme fades out over before its file ends: then another of the card's themes
                            # takes over, from its start, or with only the one it loops, faded back in
NORMAL_MODE = 2             # the infinite playlist's difficulty mode with every popularity group
UNPLAYED = (float("inf"), float("-inf"))    # the popularity range of a group the difficulty mode leaves out
FINAL_SECONDS = 8           # the final standings, before autoplay moves on to the playlist


def board_name(name):
    """The scoreboard reads player names out of bracketed commands; keep brackets out."""
    return name.replace("[", "").replace("]", "").strip()


def log_entry(entry):
    """Add a party-game entry to the session history, like bonus questions do."""
    from datetime import datetime
    from _app_scripts.file import session_stats

    session_stats.add_entry({"timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), **entry})
    session_stats.save_session_history(create_text_file=False)


def rank_of(data):
    try:
        return int(data.get("popularity"))
    except (TypeError, ValueError, OverflowError):
        return 10**9


def year_of(data):
    match = re.search(r"\b(?:19|20)\d{2}\b", str(data.get("season") or data.get("aired") or ""))
    return int(match.group()) if match else 0


def online():
    """Players join through the web server, whichever way it was started."""
    return web_server.is_running()


def nothing_to_play():
    """What a host without anime data or a playlist has to do first, or ''."""
    if not state.metadata.anime_metadata:
        return ("The anime data hasn't been downloaded yet. Get it from File → Import → Import Data (from GitHub), "
                "then try again.")
    playlist = state.metadata.playlist
    if not playlist.get("playlist") and not playlist.get("infinite"):
        return ("No playlist is loaded. Create one from Playlist → Create Playlist → Infinite → Include Streaming Themes, "
                "then try again.")
    return ""


def join_address():
    """The address players open to join, without the scheme."""
    url = web_server.get_url()
    for scheme in ("https://", "http://"):
        url = url.removeprefix(scheme)
    return url.rstrip("/")


def refresh_up_next():
    from _app_scripts.file.metadata import metadata_display
    metadata_display.up_next_text()
    if web_server.is_running():
        from _app_scripts.bonus import answers
        answers._push_web_toggles()


def clip_sources(entries):
    from _app_scripts.playback import cache_download
    from _app_scripts.playlists import entry_paths

    candidates = list(entries)
    random.shuffle(candidates)
    for entry in candidates:
        source = entry_paths.get_file_path(entry) or cache_download.get_theme_stream_url(entry)
        if source:
            return source, entry
    return None


def playlist_source():
    """A snapshot of the current playlist for building a deck on a worker thread."""
    from _app_scripts.playlists import infinite

    playlist = state.metadata.playlist
    infinite_settings = infinite.get_infinite_settings()
    return {"playlist": list(playlist.get("playlist", [])), "infinite": playlist.get("infinite"),
            "filter": dict(playlist.get("filter") or {}), "infinite_settings": dict(infinite_settings),
            "difficulty": playlist.get("difficulty")}


def mode_groups(source):
    """The popularity groups a playlist's difficulty mode plays: all three, unless it's infinite and on another mode."""
    from _app_scripts.playlists import infinite

    mode = source.get("difficulty") if source.get("infinite") else None
    return infinite.difficulty_ranges[NORMAL_MODE if mode is None else mode]


def difficulty_ranges():
    """The popularity ranges of the infinite playlist's easy, medium and hard groups (read on the main thread). A
    group its difficulty mode leaves out is nobody's nearest, so a series the mode counts as easy is dealt as easy,
    its lesser-known seasons too."""
    from _app_scripts.playlists import infinite

    configured = infinite.get_infinite_settings()["difficulty_groups"]
    played = mode_groups(state.metadata.playlist)
    return [tuple(configured[name]["range"]) if name in played else UNPLAYED for name in ("easy", "medium", "hard")]


def tier_of(data, ranges):
    """Which of those groups an anime's popularity rank falls in (the nearest one, if none)."""
    rank = rank_of(data)
    return min(range(len(ranges)), key=lambda i: max(ranges[i][0] - rank, rank - ranges[i][1], 0))


def mode_distance(data, source):
    """How far an anime's popularity is from what the playlist's difficulty mode plays: 0 if it plays it (always, for
    a playlist that isn't infinite). Matches the infinite playlist, which can count a whole series as its best-known
    anime (its group_series setting)."""
    from _app_scripts.playlists import infinite
    from _app_scripts.queue_round.lightning_rounds import variety_round

    if not source.get("infinite"):
        return 0
    settings = {**infinite.INFINITE_SETTINGS_DEFAULT, **(source.get("infinite_settings") or {})}
    rank = variety_round.get_series_popularity(data) if settings["group_series"] else rank_of(data)
    distances = []
    for name in mode_groups(source):
        low, high = settings["difficulty_groups"][name]["range"]
        if low <= rank <= high:
            return 0
        distances.append(low - rank if rank < low else rank - high)
    return min(distances)


def _mode_note(source):
    """" on MODE: VERY EASY", when the playlist's difficulty mode leaves some of its anime out."""
    if len(mode_groups(source)) == 3:
        return ""
    return f" on {state.playlist_ui.difficulty_options[source['difficulty']]}"


def collect_anime(source, one_per_series=True):
    """The playlist's anime for a deck, most popular first: (data, title, entry, themes).

    Only anime with cover art and a title count, and on an infinite playlist only the ones its filter and difficulty
    mode play. Prefer the playlist's OP/ED entries for clips, using the anime's catalogued themes if the playlist only
    contains other material.
    one_per_series keeps only the best-known anime of each franchise. Runs on the deck worker.
    """
    from _app_scripts.file.metadata import metadata_display, metadata_fetch
    from _app_scripts.playlists import filters, infinite
    from _app_scripts.queue_round.majority_search import theme_entries

    # The info popup reads AniList data. Load the deferred store on this
    # worker so the first popup doesn't stall the main thread.
    getattr(state.metadata, "anilist_metadata", None)
    entries = source["playlist"]
    if source.get("infinite"):
        entries = infinite.get_infinite_directory_files(settings=source.get("infinite_settings"))
        if source.get("filter"):
            entries = filters.evaluate_filter(source["filter"], entries)
    entries_by_anime = {}
    for entry in entries:
        data = metadata_fetch.get_metadata(entry)
        if not isinstance(data, dict):
            continue
        cover = data.get("cover")
        if not isinstance(cover, str) or not cover.startswith(("https://", "http://")):
            continue
        title = metadata_display.get_display_title(data)
        if title == "No Title Found" or mode_distance(data, source):
            continue
        identity = str(data.get("mal") or data.get("mal_id") or title.casefold())
        if identity not in entries_by_anime:
            entries_by_anime[identity] = (data, title, entry, [])
        if str(data.get("slug") or "").upper().startswith(("OP", "ED")):
            entries_by_anime[identity][3].append(entry)

    anime = []
    used_series = set()
    for data, title, first_entry, themes in sorted(entries_by_anime.values(), key=lambda item: rank_of(item[0])):
        if one_per_series:
            series = {str(name).casefold().strip() for name in metadata_display.series_list(data, fallback_title=False)}
            series.difference_update({"", "n/a", "none", "unknown"})
            if series & used_series:
                continue
            used_series.update(series)
        tracks = tuple(dict.fromkeys(themes))
        mal = data.get("mal") or data.get("mal_id")
        if not tracks and mal:     # e.g. a playlist that contains only an insert song from this anime
            tracks = theme_entries(mal)
        anime.append((data, title, first_entry, tracks))
    return anime


class PartyMode:
    """One party game in the queue menu: its deck, settings, and the session while it's played."""

    registry = []

    def __init__(self, *, key, title, settings, version, old_defaults, labels, limits, build_deck, minimum,
                 requirement, make_game, session, coming_up, banner, deck_args=lambda: (), lobby_settings=(),
                 next_game=(), count=len, count_noun="cards", retired=False,
                 end_settings=("rounds", "target", "tiebreak"), choices=None):
        self.key = key                  # the player page shows the panel for this mode
        self.title = title
        self.retired = retired
        self.settings_type = settings
        self.version = version
        self.old_defaults = old_defaults    # {setting: {saved version: old default}}
        self.labels = labels            # {setting: label in the settings window}
        self.limits = limits            # {setting: (lowest, highest)}
        self.choices = choices or {}    # {setting: a name for each value from 0}: a dropdown instead of a number
        self.lobby_settings = lobby_settings    # settings the host can change in the lobby, on the player page
        self.end_settings = end_settings       # highlight the game's end conditions for hosts
        self.next_game = next_game      # settings a game under way can't take up (its deck was built from them)
        self.count = count              # deck -> how many of what a game needs (cards, or themes)
        self.count_noun = count_noun
        self.build_deck = build_deck    # (playlist snapshot, *deck_args()) -> cards, on a worker thread
        self.deck_args = deck_args
        self.minimum = minimum          # settings -> how many cards a game needs
        self.requirement = requirement  # what a card needs, for the "needs at least" message
        self.make_game = make_game      # (cards, settings) -> rules
        self.session_type = session
        self.coming_up = coming_up
        self.banner = banner
        self.settings = settings()
        self._queued = None
        self._session = None
        self._queue_job = None
        self._worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix=f"{key}-deck")
        PartyMode.registry.append(self)

    # ── state ─────────────────────────────────────────────────────────────
    def queued(self):
        return self._queued is not None

    def queue_pending(self):
        return self._queue_job is not None

    def active(self):
        return self._session is not None

    def finished(self):
        return self.active() and self._session.game.phase == "finished"

    def playing(self):
        return self.active() and not (self.finished() or self._session.game.paused)

    def visible(self):
        return (not self.retired or state.config.show_retired_party_games
                or self.queued() or self.queue_pending() or self.active())

    # ── queue ─────────────────────────────────────────────────────────────
    def _banner(self):
        """The announcement thumbnail (the user's file, else the bundled one), at the size the lightning-round banners use."""
        image = open_banner(self.banner)
        return image.resize((400, 225), Image.Resampling.LANCZOS) if image else None

    def _announce(self, show):
        from _app_scripts.playback import coming_up_ui
        if show and any(mode.active() for mode in PartyMode.registry):
            return      # it would sit over the board: the final standings say what's next instead
        if show:
            details = self.coming_up() if callable(self.coming_up) else self.coming_up    # text, or a function for it
            coming_up_ui.toggle_coming_up_popup(True, self.title, details, self._banner(), queue=True)
        else:
            coming_up_ui.toggle_coming_up_popup(False, self.title)

    def clear_queue(self):
        cleared = self._queued is not None or self._queue_job is not None
        if self._queue_job is not None:
            self._queue_job.cancel()
            self._queue_job = None
        if self._queued is not None:
            self._announce(False)
        self._queued = None
        if cleared:
            PartyMode.follow_queue()

    @staticmethod
    def follow_queue():
        """A party game queued while a different one is being played ends that one after its round, and starts after
        the final standings (with autoplay or not). Once nothing is queued, the game being played goes on as before.
        Returns what happens to the game being played, for the host."""
        waiting = next((mode for mode in PartyMode.registry if mode.queued()), None)
        pending = any(mode.queue_pending() for mode in PartyMode.registry)
        for mode in PartyMode.registry:
            if not mode.active():
                continue
            if waiting is not None and waiting is not mode:
                return mode._session.hand_off(time.monotonic(), waiting.title)
            if not pending:
                mode._session.keep_playing()
        return ""

    def toggle_queue(self, notify=None):
        """Queue or unqueue this game for the current playlist, through either host interface."""
        title, on_desktop = self.title, notify is None
        if on_desktop:
            def notify(message, error=False):
                if error:
                    messagebox.showerror(title, message, parent=state.widgets.root)

        if self.queued() or self.queue_pending():
            self.clear_queue()
            refresh_up_next()
            notify(f"{title} removed from the queue.")
            return
        if self.retired and not state.config.show_retired_party_games:
            notify("Enable Show retired games in Party Games to queue this game.", error=True)
            return
        if not online() and on_desktop:
            from _app_scripts.bonus import answers
            answers.offer_web_server(title, self.toggle_queue)
            return
        if not online():
            notify("Start a web server from the File menu first so players can join.", error=True)
            return

        root = state.widgets.root
        options = self.settings
        source = playlist_source()
        job = self._worker.submit(self.build_deck, source, *self.deck_args())
        self._queue_job = job       # pending before the other is taken out, so a game it was ending stays ending
        for other in PartyMode.registry:     # one party game in the queue at a time
            if other is not self:
                other.clear_queue()
        refresh_up_next()
        notify(f"Preparing {title} deck…")

        def queue_when_ready():
            if self._queue_job is not job:
                return
            if not job.done():
                root.after(100, queue_when_ready)
                return
            self._queue_job = None
            try:
                cards = job.result()
            except Exception:
                log_exception(f"Failed to build the {title} deck")
                PartyMode.follow_queue()
                refresh_up_next()
                notify(f"{title} could not read the current playlist.", error=True)
                return
            minimum, size = self.minimum(options), self.count(cards)
            if size < minimum:
                PartyMode.follow_queue()
                refresh_up_next()
                has = nothing_to_play() or f"This playlist has {size}{_mode_note(source)}."
                notify(f"{title} needs at least {minimum} {self.requirement}. {has}", error=True)
                return
            self._queued = (cards, options)
            refresh_up_next()
            self._announce(True)
            ending = PartyMode.follow_queue()
            notify(f"{title} queued with {size} {self.count_noun}.{ending and ' ' + ending}")

        queue_when_ready()

    # ── settings ──────────────────────────────────────────────────────────
    def settings_config(self):
        return {**asdict(self.settings), "version": self.version}

    def load_settings(self, values):
        defaults = asdict(self.settings_type())
        if not isinstance(values, dict):
            values = {}
        version = values.get("version", 1)
        for key, old in self.old_defaults.items():
            if values.get(key) == old.get(version):
                values = {**values, key: defaults[key]}    # every setting is saved, so that was just the old default
        for key, value in defaults.items():
            candidate = values.get(key)
            if type(candidate) is not type(value):
                continue
            low, high = self.limits[key]
            if low <= candidate <= high:
                defaults[key] = candidate
        self.settings = self.settings_type(**defaults)

    def open_settings(self):
        from _app_scripts.data import config_io
        from _app_scripts.ui import windowing

        background = state.colors.BACKGROUND_COLOR
        window = tk.Toplevel(state.widgets.root, bg=background)
        window.title(f"{self.title} Settings")
        window.transient(state.widgets.root)
        window.resizable(False, False)
        frame = tk.Frame(window, bg=background)
        frame.grid(sticky="nsew", padx=18, pady=18)
        inputs, switches, picks = {}, {}, {}
        for row, field in enumerate(fields(self.settings_type)):
            key = field.name
            label = self.labels[key]
            tk.Label(frame, text=label, bg=background, fg="white").grid(row=row, column=0, sticky="w", pady=3)
            if isinstance(getattr(self.settings, key), bool):       # a yes/no setting: a tick box
                variable = tk.BooleanVar(value=getattr(self.settings, key))
                tk.Checkbutton(frame, variable=variable, bg=background, activebackground=background,
                               selectcolor="#252525", fg="white").grid(row=row, column=1, sticky="e", padx=(12, 0))
                switches[key] = variable
                continue
            if key in self.choices:     # a list of named values: a dropdown
                names = self.choices[key]
                variable = tk.StringVar(value=names[getattr(self.settings, key)])
                menu = tk.OptionMenu(frame, variable, *names)
                menu.configure(bg="#252525", fg="white", activebackground="#444", activeforeground="white",
                               highlightthickness=0, width=8)
                menu["menu"].configure(bg="#252525", fg="white", activebackground="#444", activeforeground="white")
                menu.grid(row=row, column=1, sticky="e", padx=(12, 0))
                picks[key] = variable
                continue
            variable = tk.StringVar(value=getattr(self.settings, key))
            low, high = self.limits[key]
            tk.Spinbox(frame, from_=low, to=high, textvariable=variable, width=7, bg="#252525", fg="white",
                       buttonbackground="#444", insertbackground="white").grid(row=row, column=1, sticky="e",
                                                                               padx=(12, 0))
            inputs[key] = variable

        def save_settings():
            try:
                values = {key: int(variable.get()) for key, variable in inputs.items()}
                bad = next((key for key, value in values.items()
                            if not self.limits[key][0] <= value <= self.limits[key][1]), None)
                values.update({key: bool(variable.get()) for key, variable in switches.items()})
                values.update({key: self.choices[key].index(variable.get()) for key, variable in picks.items()})
            except (ValueError, tk.TclError):
                bad = next(iter(inputs))
            if bad is not None:
                low, high = self.limits[bad]
                messagebox.showerror(self.title, f"{self.labels[bad]}: use {low}–{high}.", parent=window)
                return
            self.load_settings({**values, "version": self.version})
            config_io.save_config()
            window.destroy()

        buttons = tk.Frame(frame, bg=background)
        buttons.grid(row=len(inputs) + len(switches) + len(picks), columnspan=2, sticky="e", pady=(12, 0))
        tk.Button(buttons, text="Cancel", command=window.destroy, bg="#444", fg="white").pack(side="left", padx=(0, 8))
        tk.Button(buttons, text="Apply", command=save_settings, bg="#444", fg="white").pack(side="left")
        windowing.bind_form_submit(frame, save_settings)
        windowing.get_window_position_and_setup(window)
        window.bind("<Escape>", lambda _event: window.destroy())

    # ── session ───────────────────────────────────────────────────────────
    def start(self, next_index):
        cards, settings = self._queued
        self._queued = None
        self._session = self.session_type(self, self.make_game(cards, settings), next_index)
        state.widgets.player.set_media(None)
        refresh_up_next()
        self._session.pump()

    def resume_playback(self, *, automatic=False):
        from _app_scripts.playback import transport
        from _app_scripts.playlists import infinite
        from _app_scripts.search import search

        if not self.active() or self._session.resuming:
            return
        session = self._session
        index = session.next_index
        playlist = state.metadata.playlist
        other_queue = (state.playback.youtube_queue or search.search_queue or state.lightning.fixed_lightning_queue
                       or any(mode.queued() for mode in PartyMode.registry))

        def handoff():
            if self._session is not session:
                return
            session.resuming = False
            if automatic and not session._auto_resume():
                return
            self.dismiss()
            if index < len(playlist["playlist"]) or other_queue:
                transport.play_video(index)
            else:
                refresh_up_next()

        if index >= len(playlist["playlist"]) and playlist.get("infinite") and not other_queue:
            session.resuming = True
            infinite._promote_or_generate_next(on_ready=handoff)
        else:
            handoff()

    def dismiss(self):
        session = self._session
        if session is None:
            return
        session.complete()
        self._session = None
        session.close()

    def pause(self):
        from _app_scripts.playback import playpause_icon

        if self.finished():
            self.resume_playback()
        elif self.active():
            if self._session.game.paused:
                self._session._release_break_music()
            self._session.game.pause(time.monotonic())
            playpause_icon._show_playpause_icon(self._session.game.paused)

    def advance(self):
        if self.finished():
            self.resume_playback()
        elif self.active():
            self._session._release_break_music()
            self._session.game.advance(time.monotonic())

    def finish(self):
        if self.active():
            self._session._release_break_music()
            self._session.complete()

    def end_after_round(self):
        if self.active():
            self._session.request_end(time.monotonic(), immediate=False)

    def can_end_game(self):
        return self.active() and self._session.game.can_end_after_round

    def open_end_game(self):
        if not self.can_end_game():
            return
        from _app_scripts.file import modal_guard
        from _app_scripts.ui import windowing

        session = self._session
        choice = None
        background = state.colors.BACKGROUND_COLOR
        root = state.widgets.root
        window = tk.Toplevel(root, bg=background)
        window.title("End Game")
        window.transient(root)
        window.resizable(False, False)
        frame = tk.Frame(window, bg=background)
        frame.pack(padx=16, pady=12)

        def choose(immediate):
            nonlocal choice
            choice = immediate
            window.destroy()

        noun = getattr(session.game, "END_AFTER_NOUN", "round")
        if session.game.ending_after_round:
            tk.Label(frame, text=f"Ending after this {noun}", bg=background, fg="white").pack(pady=(0, 6))
        after = tk.Button(frame, text=f"End Game After This {noun.title()}", bg="#444", fg="white",
                          command=lambda: choose(False))
        after.pack(fill="x", pady=3)
        if session.game.ending_after_round:
            after.configure(state="disabled")
        tk.Button(frame, text="End Game Immediately", bg="#633331", fg="white",
                  command=lambda: choose(True)).pack(fill="x", pady=3)
        cancel = tk.Button(frame, text="Cancel", bg="#444", fg="white", command=window.destroy)
        cancel.pack(fill="x", pady=3)
        window.bind("<Escape>", lambda _event: window.destroy())
        with modal_guard.blocking_shortcuts():
            windowing.get_window_position_and_setup(window)
            window.grab_set()
            cancel.focus_set()
            window.wait_window()
        if choice is not None and self._session is session:
            session.request_end(time.monotonic(), immediate=choice)

    def close_window(self):
        if self.active():
            self.dismiss()
            state.widgets.player.stop()

    def click(self, x, y):
        return self.active() and self._session.stage.click(x, y)


class PartySession:
    STAGE = None                # the game's board class
    LOG_PREFIX = "party"        # session log entry types: <prefix>_start, <prefix>_turn, <prefix>_end
    LOG_PHASES = ("finished",)  # phases in which the turn just played gets logged
    BADGE = None                # (badge id, icon) on the scoreboard for game.badge_name()
    HISTORY = None              # the game's name in the playlist's history (party_history), if it keeps one
    FINAL_SECONDS = FINAL_SECONDS   # the final standings' time on screen under autoplay
    handoff = False             # a different party game is queued: it starts once this one is over, autoplay or not
    team_source, had_teams, team_switch = None, None, False     # the teams (set in __init__ too)
    clip_seam = False           # the theme is fading out over the end of its file...
    clip_next = None            # ...while the next of the card's themes is found (a future)
    clip_from_start = False     # the theme loading follows on from another: it plays from its start
    clip_fallback = None        # (source, entry) of the theme before it, if the next one won't load
    clip_source = None
    clip_played = ()            # the card's themes played since its cue, in order
    ended_for_queue = False     # this game ends after its round only because of that
    rules_doc = None            # the lobby's how to play for the player page (party_lobby.page_rules, keyed)...
    rules_pictures = None       # ...its pictures: (what they were drawn from, their address)
    rules_sent = {}             # sid -> the rules key its page has (set in __init__ too)
    rules_view = None           # the lobby's last view, for the scoreboard's rules once the game's under way...
    scoreboard_shown = None     # ...and what those were when last sent: (text, whether the scoreboard was running)

    def __init__(self, mode, game, next_index):
        self.mode = mode
        self.game = game
        self.next_index = next_index
        self.stage = self.STAGE(state.widgets.player)
        self.published = -1
        self.sent_to = {}
        self.rules_sent = {}
        self.finish_time = None
        self.resuming = False
        self.bgm_active = False
        self.bgm_level = 0.0
        self.audio_time = None
        self.bgm_display = None
        self.track_turn = 0         # each turn gets its own background track
        self.track_due = False
        self.status_phase = None
        self.status_asked = set()
        self.status_done = set()
        self.badge = None
        self.logged_start = False
        self.logged_turns = set()
        self.logged_end = False
        self.join_checked = -10.0
        self.colors_checked = -10.0
        self.web_colors = {}    # name -> {"bg", "text"} as hex, sent with every player view
        self.info_key = None
        self.reveal_key = None
        self.last_card = None       # the card whose theme was last asked for: it plays on under the final standings
        self.clips = {}
        self.failed_clips = {}      # card -> turn it failed on, so another public card can supply the theme
        self.clip_worker = ThreadPoolExecutor(max_workers=2, thread_name_prefix=f"{mode.key}-clips")
        self.clip = None
        self.clip_state = ""
        self.clip_entry = None
        self.clip_started_at = 0
        self.clip_play_at = 0
        self.clip_level = 0.0
        self.clip_fade_at = 0
        self.clip_fade_from = 0.0
        self.saved_keys = 0         # how much of the game's used_keys is in the playlist's history
        self.team_source = None     # where the teams come from: "scoreboard", "game" (set by the host here) or None
        self.had_teams = None       # whether there were teams when last looked, in the lobby...
        self.team_switch = False    # ...the Teams switch follows that, unless the host flips it
        web_server.set_party_game(game.id)
        if state.controls.autoplay_fullscreen:
            state.widgets.player.set_fullscreen(True)

    # ── hooks ─────────────────────────────────────────────────────────────
    @staticmethod
    def prepare_rules_pictures(stage, game):
        """Anything the lobby's pictures need that the board doesn't fetch itself, for drawing them off screen with
        no session (party_rules_book): on a worker thread, before the covers are waited for."""

    def _info_card(self, view):
        """The card whose info popup shows now, if any."""
        return None

    def _preload_cards(self):
        """Cards to start fetching covers for as soon as they're in play."""
        return []

    def _info_data(self, card_id, entry):
        """The metadata a card's info popup shows: its theme's (entry), if it has one."""
        from _app_scripts.file.metadata import metadata_fetch

        return metadata_fetch.get_metadata(entry) if entry else None

    def _clip_cue(self, card):
        """What starts a theme over when it changes: by default a new turn or a new card."""
        return self.game.turn, card

    def _prepare_clip(self, card):
        """Resolve the track for a fresh cue unless it was already prepared."""
        if card and card not in self.clips and self.game.cards[card].tracks:
            self.clips[card] = self.clip_worker.submit(clip_sources, self.game.cards[card].tracks)

    def _clip_card(self, view):
        """The public card to play on the TV."""
        return view.get("playing")

    def _first_theme(self, cards):
        """The first eligible card with tracks that haven't failed this turn."""
        return next((card for card in cards if card and self.game.cards[card].tracks
                     and self.failed_clips.get(card) != self.game.turn), None)

    def _clip_span(self, view):
        """How much of the theme to leave for the current phase and round scores."""
        return max(CLIP_SPAN, (view["remaining"] or 0) + RECAP_SECONDS)

    def _track_key(self):
        """A new background track each time this changes: by default every turn."""
        return self.game.turn

    def _before_actions(self, connections, now):
        """Each frame, before the players' actions: connections is {sid: (seat key, name)}."""

    def _after_tick(self, now):
        """Each frame, once the actions are in and the clock has ticked: what the game has just shown goes in the
        playlist's history, so the next game on it prefers something fresh."""
        if self.HISTORY:
            from _app_scripts.queue_round import party_history

            used = self.game.used_keys
            party_history.remember(state.metadata.playlist, self.HISTORY, used[self.saved_keys:])
            self.saved_keys = len(used)

    # ── lifecycle ─────────────────────────────────────────────────────────
    def request_end(self, now, *, immediate):
        """The host ends the game: it stays ended whatever happens to the queue."""
        if not self.game.can_end_after_round:
            return
        self.ended_for_queue = False
        if immediate:
            self.complete()
        else:
            self.game.request_end_after_round(now)

    def hand_off(self, now, title):
        """A different party game is queued: end this one after its round, and start that one after the final
        standings. A lobby nobody has played in closes at once. Returns what happens, for the host."""
        game = self.game
        if game.phase == "lobby":
            self.handoff = True
            self.mode.resume_playback()
            return f"{self.mode.title} closed so {title} can start."
        if not self.handoff and game.phase != "finished":
            self.ended_for_queue = not game.ending_after_round
            game.request_end_after_round(now)       # between rounds, that ends it now
        self.handoff = True
        if game.phase == "finished":
            return f"{title} starts after the final standings."
        noun = getattr(game, "END_AFTER_NOUN", "round")
        return f"{self.mode.title} ends after this {noun}, then {title} starts."

    def keep_playing(self):
        """The game that was queued is out of the queue: this one goes on, unless the host had ended it too."""
        if not self.handoff:
            return
        self.handoff = False
        if self.ended_for_queue:
            self.ended_for_queue = False
            self.game.cancel_end_after_round()

    def complete(self):
        self.game.finish(time.monotonic())
        self.flush_scores()
        try:
            self._log_session()
        except Exception:
            log_exception(f"{self.mode.title} session log failed")

    def close(self):
        from _app_scripts.information import information_popup

        self._release_break_music()
        self._stop_clip()
        self._background(False, immediate=True)
        self._update_scoreboard(closing=True)
        scoreboard_control.set_party_rules(None)
        information_popup.hide_entry_popup()
        self.clip_worker.shutdown(wait=False, cancel_futures=True)
        if self.clip:
            Thread(target=self.clip.terminate, daemon=True).start()
        try:
            self.stage.close()
        except Exception:
            log_exception(f"Failed to remove the {self.mode.title} board")
        web_server.set_party_game(None)
        web_server.push_party(None)

    def flush_scores(self):
        for name, points in self.game.awards:
            name = board_name(name)
            if name:
                scoreboard_control.send_score(name, points)
        self.game.awards.clear()

    def _log_session(self):
        """Record the game in the session history: a start, each finished turn, and the final standings."""
        game, prefix = self.game, self.LOG_PREFIX
        if not self.logged_start and game.turn >= 1:
            self.logged_start = True
            active = game._active()
            log_entry({"type": f"{prefix}_start",
                       "players": [game.seats[key].name for key in game.rotation if key in active]})
        if game.phase in self.LOG_PHASES and game.turn not in self.logged_turns:
            record = game.turn_record()
            if record:
                self.logged_turns.add(game.turn)
                log_entry({"type": f"{prefix}_turn", **record})
        if game.phase == "finished" and self.logged_start and not self.logged_end:
            self.logged_end = True
            log_entry({"type": f"{prefix}_end", "standings": game.standings_record()})

    def _update_scoreboard(self, closing=False):
        """Mark players like a normal question: ? when asked, a check once done, and the game's badge."""
        if not scoreboard_control.is_running():
            self.status_phase, self.status_asked, self.status_done, self.badge = None, set(), set(), None
            return
        game = self.game
        phase = None if closing else (game.turn, game.phase, game.role_revision)
        asked, done = (set(), set()) if closing else game.phase_status()
        if phase != self.status_phase:
            scoreboard_control.send_command("[CLEAR_SUBMITTED]")
            self.status_phase, self.status_asked, self.status_done = phase, set(), set()
        for name in sorted(asked - self.status_asked):
            scoreboard_control.send_command(f"[SERVED]{board_name(name)}")
        for name in sorted(done - self.status_done):
            scoreboard_control.send_command(f"[SUBMITTED]{board_name(name)}")
        self.status_asked |= asked
        self.status_done |= done
        if self.BADGE is None:
            return
        badge_id, icon = self.BADGE
        badge = None if closing else game.badge_name()
        if badge != self.badge:
            if self.badge:
                scoreboard_control.clear_player_badge(board_name(self.badge), badge_id)
            if badge:
                scoreboard_control.set_player_badge(board_name(badge), badge_id, icon, priority=55)
            self.badge = badge

    def _show_info(self, view):
        from _app_scripts.information import information_popup

        card_id = None if self.stage.zoom else self._info_card(view)
        if card_id and card_id == self.last_card:
            pending = self.clips.get(card_id)
            if self.clip_state in ("loading", "fading") or (pending is not None and not pending.done()):
                return      # wait until the playing theme is known so the popup names the right song
        entry = None
        if card_id:
            entry = self.clip_entry if self.clip_state == "playing" and self.last_card == card_id else None
            entry = entry or self.game.cards[card_id].metadata_entry
        key = (card_id, entry) if card_id else None
        if key == self.info_key:
            return
        self.info_key = key
        data = self._info_data(card_id, entry) if card_id else None
        if isinstance(data, dict) and data:
            information_popup.show_entry_popup(data, entry)     # the standard popup, for this card
            try:        # ...and the same anime in everyone's Info panel, where it stays to read
                from _app_scripts.file.metadata import metadata_panel
                metadata_panel.show_web_info(data, entry, self.game.id)
            except Exception:
                log_exception(f"{self.mode.title}: showing the anime in the web Info panel failed")
        else:
            information_popup.hide_entry_popup()

    # ── audio ─────────────────────────────────────────────────────────────
    def _release_break_music(self):
        from _app_scripts.playback import music

        if music.stop_break_music():
            self.bgm_active = False
            self.bgm_level = 0.0
            self.bgm_display = None

    def _background(self, wanted, now=None, immediate=False):
        """Fade the background music in or out instead of cutting it."""
        from _app_scripts.playback import bgm_player, music

        now = time.monotonic() if now is None else now
        step = 1.0 if immediate or self.audio_time is None else (now - self.audio_time) / BGM_FADE
        self.audio_time = now
        if music.break_music_active:
            # The host owns the music while paused. Start the game's usual fade
            # from silence again when play resumes.
            self.bgm_active = False
            self.bgm_level = 0.0
            self.bgm_display = None
            return
        try:
            if self.track_due:
                if self.bgm_active:
                    wanted = False      # a new turn: fade the old track out first
                else:
                    # The lightning rounds' picker: skips recent tracks, and the new one goes in their history.
                    music.next_background_track()
                    self.track_due = False
            if wanted:
                if not self.bgm_active:
                    self.bgm_level = 0.0
                    music.play_background_music(True, show_title=True)
                    self.bgm_active = True
                    self.bgm_display = None
                self.bgm_level = min(1.0, self.bgm_level + step)
            else:
                self.bgm_level = max(0.0, self.bgm_level - step)
                if self.bgm_active and self.bgm_level <= 0:
                    music.play_background_music(False)
                    self.bgm_active = False
            if music.music_loaded:
                # Leave the music at its normal volume whenever this round is not driving it.
                bgm_player.set_fade(self.bgm_level if self.bgm_active else 1.0)
        except Exception:
            log_exception("Party game background audio failed")
        if self.bgm_active and music.music_loaded and music.music_files:
            size = self.stage.player.get_osd_size()
            display = (size, music.current_music_index)
            if all(size) and display != self.bgm_display:
                self.bgm_display = display
                music.now_playing_background_music(music.music_files[music.current_music_index], show_title=True)

    def _stop_clip(self):
        if self.clip is not None and self.clip_state in ("playing", "loading", "fading"):
            self.clip.command_async("stop")
        self.clip_state = ""
        self.clip_entry = None

    def _clip_unavailable(self):
        self._stop_clip()
        self.clip_state = "unavailable"
        if self.last_card:
            self.failed_clips[self.last_card] = self.game.turn
            self.clips.pop(self.last_card, None)     # resolve a fresh source when a later turn retries

    def _fade_out_clip(self, now):
        if self.clip_state == "playing":
            self.clip_state = "fading"
            self.clip_fade_at = now
            self.clip_fade_from = self.clip_level
        elif self.clip_state == "loading":
            self.clip.command_async("stop")
            self.clip_state = ""
        elif self.clip_state != "fading":
            self.clip_state = ""
        self.clip_entry = None

    def _load_clip(self, source, entry, now, from_start=False):
        if self.clip is None:
            import mpv
            self.clip = mpv.MPV(vo="null", vid="no", idle="yes", config=False,
                                input_default_bindings=False, loop_file="inf")
        self.clip.pause = True
        self.clip.volume = 0
        self.clip.command_async("loadfile", source, "replace")
        self.clip_state = "loading"
        self.clip_started_at = now
        self.clip_source, self.clip_entry = source, entry
        self.clip_from_start = from_start
        self.clip_seam = False
        self.clip_played = (*self.clip_played, entry)

    def _seam(self, now, card):
        """How loud the theme plays for its file's end: it fades out over the last CLIP_SEAM seconds while another of
        the card's themes is found (one not played since the cue, or once all have been, any other), which then
        takes over from its start. With no other in time, the file loops and fades back in from its start."""
        try:
            position, length = self.clip.time_pos, self.clip.duration
        except Exception:
            return 1.0
        if position is None or not length or length <= 3 * CLIP_SEAM:
            return 1.0
        left = length - position
        if not self.clip_seam:
            if left > CLIP_SEAM:
                return 1.0
            self.clip_seam = True
            tracks = self.game.cards[card].tracks if card in self.game.cards else ()
            others = ([track for track in tracks if track not in self.clip_played]
                      or [track for track in tracks if track != self.clip_entry])
            self.clip_next = self.clip_worker.submit(clip_sources, others) if others else None
        if position < CLIP_SEAM:        # it looped back to its start: fade back in
            self.clip_seam, self.clip_next = False, None
            self.clip_play_at, self.clip_level = now, 0.0
            return 0.0
        if self.clip_next is not None and self.clip_next.done() and left < CLIP_SEAM * .2:
            resolved, self.clip_next = self.clip_next.result(), None
            if resolved:
                self.clip_fallback = (self.clip_source, self.clip_entry)
                self._load_clip(*resolved, now, from_start=True)
                return 0.0
        return max(0.0, min(1.0, left / CLIP_SEAM))

    def _audio(self, now, view):
        game = self.game
        finished = game.phase == "finished"
        if not game.paused or finished:
            self._release_break_music()
        if finished:        # the final standings: whatever was playing carries on, a theme or the music
            card, cue = self.last_card, self.reveal_key
        else:
            card = self.last_card = self._clip_card(view)
            cue = self._clip_cue(card)
        if cue != self.reveal_key:
            self.reveal_key = cue
            self._fade_out_clip(now)
            self.clip_seam, self.clip_next, self.clip_fallback, self.clip_played = False, None, None, ()
            self._prepare_clip(card)

        volume = media_player.mpv_volume(state.controls.volume_level)     # the same level a theme plays at
        if self.clip_state == "fading":
            level = self.clip_fade_from * (1 - (now - self.clip_fade_at) / CLIP_FADE_OUT)
            if level <= 0:
                self.clip.command_async("stop")
                self.clip_state = ""
            else:
                self.clip.volume = volume * level
        pending = self.clips.get(card)
        if pending and pending.done() and not self.clip_state and not game.paused:
            if resolved := pending.result():
                self._load_clip(*resolved, now)
            else:
                self._clip_unavailable()
        if self.clip_state == "loading":
            length = self.clip.duration
            if length and not self.clip.idle_active:
                # Start early enough to run through everything the clip plays under (a theme following on from
                # another plays from its start).
                start = 0.0 if self.clip_from_start else random.uniform(0, max(0, length - self._clip_span(view)))
                self.clip.command_async("seek", str(start), "absolute+exact")
                self.clip_state = "playing"
                self.clip_play_at = now
                self.clip_level = 0.0
            elif now - self.clip_started_at > 2.5:
                if self.clip_fallback:      # the next theme won't load: back to the one before, from its start
                    source, entry = self.clip_fallback
                    self.clip_fallback = None
                    self._load_clip(source, entry, now, from_start=True)
                else:
                    self._clip_unavailable()
        if self.clip_state == "playing":
            if self.clip.idle_active:
                self._clip_unavailable()
            else:
                self.clip_level = min(1.0, (now - self.clip_play_at) / CLIP_FADE_IN)
                seam = self._seam(now, card)
                if self.clip_state == "playing":
                    self.clip.volume = volume * self.clip_level * seam
        if self.clip_state in ("playing", "fading"):
            self.clip.mute = bool(state.controls.disable_video_audio)
            self.clip.pause = game.paused
        track_key = self._track_key()
        if track_key != self.track_turn and not finished:     # no new track for the final standings
            self.track_turn = track_key
            self.track_due = game.turn > 0
        # Music steps aside while a card's theme plays, unless that card has no clip to play.
        expecting_clip = card in self.clips and self.clip_state != "unavailable"
        self._background(not game.paused and not state.controls.disable_video_audio
                         and not expecting_clip and self.clip_state != "fading", now)

    # ── players ───────────────────────────────────────────────────────────
    def _auto_resume(self):
        """Autoplay hands the finished game back to the playlist on its own, and so does a different party game queued
        to start after it."""
        from _app_scripts.file import session_end

        return ((state.controls.autoplay_toggle == 0 or self.handoff) and not self.resuming
                and not session_end.end_message_window)

    def _player_view(self, now, key, host=False):
        # Colours resolve here, so players without a saved one get the same derived colours as on the TV.
        game, mode = self.game, self.mode
        view = {**game.player_view(now, key, host), "mode": mode.key, "colors": self.web_colors}
        if self.rules_doc is not None:      # the page asks for nothing: the doc comes with its next view
            view["rules_key"] = self.rules_doc["key"]
        if host:
            view["host"] = True
            view["seat_list"] = game.seat_list()      # the host can sit players out or deal them back in
            view["turn_assignment"] = game.turn_assignment(now)
            view["can_end_after_round"] = game.can_end_after_round
            view["can_extend"] = game.can_extend(now)       # add time to the players' clock, instead of pausing
            view["extend_seconds"] = EXTEND_SECONDS
            view["ending_after_round"] = game.ending_after_round
            view["end_after_noun"] = getattr(game, "END_AFTER_NOUN", "round")
            if game.phase == "lobby":               # ...and set how the game ends before starting it
                view["settings_form"] = [self._setting_field(name) for name in mode.lobby_settings]
                view["team_editor"] = self._team_editor()
        return view

    def _send_views(self, now, connections, changed):
        """Each page's view when the game (or a colour) changed, when it's new or has become the host's, or when the
        lobby's how to play has changed: that comes once with a view, as every later view names it."""
        rules = self.rules_doc
        sent_to = {sid: (key, web_server.is_host(sid)) for sid, (key, _) in connections.items()}
        for sid, (key, host) in sent_to.items():
            new_rules = rules is not None and self.rules_sent.get(sid) != rules["key"]
            if changed or new_rules or self.sent_to.get(sid) != (key, host):
                view = self._player_view(now, key, host)
                if new_rules:
                    view["rules"] = rules
                    self.rules_sent[sid] = rules["key"]
                web_server.push_party(view, sid=sid)
        self.sent_to = sent_to
        self.rules_sent = {sid: key for sid, key in self.rules_sent.items() if sid in sent_to}

    def _update_rules(self, public):
        """The lobby's how to play for the player page, from the screen's (the stage's lobby_rules): its goal,
        captions and scoring as text, and the steps' pictures in the page's colours once their covers are in. A
        picture shows only the game's samples, and any setting in it is in its caption too, so new samples or
        captions draw them again. Made in the lobby, and kept for the Rules button after."""
        if self.game.phase != "lobby":
            return
        rules = self.stage.lobby_rules(public)
        if rules is None:
            return
        doc = party_lobby.page_rules(public, rules)
        source = (tuple(doc["steps"]), json.dumps(public.get("rules_samples"), sort_keys=True, default=str))
        loaded = self.stage.covers_loaded(public)
        drawn, address = self.rules_pictures or ((None, None, -1), None)
        current = drawn[:2] == source
        if loaded is not None and (not current or loaded > drawn[2]):     # (a cover that failed, in at last)
            data = party_lobby.page_pictures(self.stage, rules)
            address = f"/party_image/rules-{hashlib.sha1(data).hexdigest()[:16]}"
            web_server.set_party_image(address.rsplit("/", 1)[1], data)
            self.rules_pictures = ((*source, loaded), address)
            party_rules_book.keep(self.mode, self.game.settings, doc, data)     # for browsing the games later
            current = True
        doc["image"] = address if current else None
        doc["key"] = hashlib.sha1(json.dumps(doc, sort_keys=True).encode()).hexdigest()[:12]
        if self.rules_doc is None or self.rules_doc["key"] != doc["key"]:
            self.rules_doc = doc

    def _update_scoreboard_rules(self, public, changed):
        """The game's goal and scoring in the scoreboard's rules from the lobby to the end, following the settings and
        the players (more of them, more paid places). Sent again if the scoreboard is opened during the game, as it
        starts without rules."""
        text, _running = self.scoreboard_shown or (None, None)
        if changed or text is None:
            if self.game.phase == "lobby":
                self.rules_view = public
            if self.rules_view is None:
                return
            seats = public["seats"] or getattr(self.game, "players", None) or self.rules_view["seats"]
            view = {**self.rules_view, **public, "rules_samples": self.rules_view.get("rules_samples"),
                    "seats": seats}     # (after the lobby: the round's players, who its places are for)
            rules = self.stage.lobby_rules(view)
            if rules is None:
                return
            text = party_lobby.scoreboard_rules(self.mode.title, party_lobby.page_rules(view, rules))
        shown = (text, scoreboard_control.is_running())
        if shown != self.scoreboard_shown:
            self.scoreboard_shown = shown
            scoreboard_control.set_party_rules(text)

    # ── the host's settings ───────────────────────────────────────────────
    def _applies_now(self, name):
        """Whether this game takes up a change to the setting (otherwise it's for the next game)."""
        return name not in self.mode.next_game or (self.game.phase == "lobby" and name in self.mode.lobby_settings)

    def _setting_field(self, name):
        mode = self.mode
        now = self._applies_now(name)
        value = getattr(self.game.settings if now else mode.settings, name)
        field = {"key": name, "label": mode.labels[name], "value": value, "min": mode.limits[name][0],
                 "max": mode.limits[name][1], "type": "bool" if isinstance(value, bool) else "int"}
        if name in mode.choices:        # a dropdown of named values
            field.update(type="choice", choices=list(mode.choices[name]))
        if not now:
            field["next_game"] = True
        if name in mode.end_settings:
            field["end_condition"] = True
        return field

    def _settings_form(self):
        """Every setting, for the host's Settings dialog: sent only when it's opened or changed, not with every view."""
        return {"game": self.game.id, "lobby": self.game.phase == "lobby",
                "fields": [self._setting_field(field.name) for field in fields(self.mode.settings_type)]}

    def _change_settings(self, values, now):
        """The host's settings, from the lobby box or the Settings dialog: this game's where it can still take them up,
        and saved for the next one like the settings window."""
        from _app_scripts.data import config_io

        mode, game = self.mode, self.game
        allowed = {name: value for name, value in values.items()
                   if name in mode.labels and type(value) is type(getattr(mode.settings, name))
                   and mode.limits[name][0] <= value <= mode.limits[name][1]}
        if not allowed:
            return
        current = {name: value for name, value in allowed.items() if self._applies_now(name)}
        if current and not game.change_settings(now, **current) and game.phase != "finished":
            return      # refused; once the game is over, they're still kept for the next one
        mode.load_settings({**mode.settings_config(), **allowed})
        try:
            config_io.save_config()
        except Exception:
            log_exception(f"Saving {mode.title} settings failed")

    def _sit_out(self, connections, sid, data, now):
        """A player sits themselves out or back in; the host can do it for anyone."""
        game = self.game
        seat = data.get("seat")
        if seat is None:
            key = connections[sid][0] if sid in connections else None
        elif data.get("host") and 0 <= seat < len(game.rotation):
            key = game.rotation[seat]
        else:
            key = None
        if key is not None:
            game.sit_out(key, data["out"], now)

    # ── teams ─────────────────────────────────────────────────────────────
    def _seat_names(self):
        game = self.game
        return [game.seats[key].name for key in game.rotation if key in game.seats]

    def _sync_teams(self, now):
        """The game follows the teams (party_teams): the scoreboard's, or the host's here. In the lobby, the Teams switch
        of a game with team rules turns on when teams appear and off when they go; the host can turn it off."""
        game = self.game
        teams, order, source = party_teams.sync(list(dict.fromkeys(self._seat_names())), now)
        by_key = {key: teams[seat.name] for key, seat in game.seats.items() if seat.name in teams}
        has = bool(by_key)
        lobby = game.phase == "lobby"
        if lobby and has != self.had_teams:
            self.had_teams = has
            self.team_switch = has
        if source != self.team_source:
            self.team_source = source
            game._touch()           # the host's Teams box says where they come from
        game.set_teams(by_key, order, self.team_switch if lobby else None)

    def _teams_action(self, data, now):
        """The host's Teams box: the switch, how many teams, random teams, or a player moved to a team."""
        game, names = self.game, self._seat_names()
        op = data.get("op")
        if op == "switch":
            if not game.TEAM_RULES or game.phase != "lobby":
                return
            self.team_switch = bool(data.get("on"))
            if self.team_switch and not game.teams:
                party_teams.randomize(list(dict.fromkeys(names)), 2, now)     # teams to start from
                self.had_teams = True
        elif op == "count":
            party_teams.set_count(list(dict.fromkeys(names)), data.get("count", 0), now)
        elif op == "random":
            party_teams.randomize(list(dict.fromkeys(names)), None, now)
        elif op == "move":
            seat, team = data.get("seat"), data.get("team", "")
            if not (type(seat) is int and 0 <= seat < len(game.rotation)) or (team and team not in game.team_order):
                return
            party_teams.move(game.seats[game.rotation[seat]].name, team, now)
        self._sync_teams(now)

    def _team_editor(self):
        """The host's Teams box in the lobby."""
        game = self.game
        seats = [(index, key) for index, key in enumerate(game.rotation) if key in game.seats]
        teams = [{"name": team, "players": [{"seat": index, "name": game.seats[key].name}
                                            for index, key in seats if game.teams.get(key) == team]}
                 for team in game.team_order]
        return {"source": self.team_source, "scoreboard": party_teams.scoreboard_running(), "teams": teams,
                "unassigned": [{"seat": index, "name": game.seats[key].name} for index, key in seats
                               if key not in game.teams],
                "switch": game.TEAM_RULES, "on": game.team_play, "most": party_teams.MOST_TEAMS}

    def pump(self):
        if self.mode._session is not self:
            return
        now = time.monotonic()
        game = self.game
        connections = web_server.party_connections()
        game.synchronize_players(dict(connections.values()), now)
        self._sync_teams(now)
        self._before_actions(connections, now)
        for _ in range(100):
            action = web_server.next_party_action()
            if action is None:
                break
            sid, data, arrived = action
            if data.get("kind") == "sit_out":
                if data["game"] == game.id:
                    self._sit_out(connections, sid, data, arrived)
            elif data.get("kind") == "start":
                if game.phase == "lobby":
                    game.advance(arrived)
            elif data.get("kind") == "settings":
                self._change_settings(data["values"], arrived)
                web_server.push_party_settings(self._settings_form(), sid)     # what took, for the open dialog
            elif data.get("kind") == "teams":
                if data["game"] == game.id and web_server.is_host(sid):
                    self._teams_action(data, arrived)
            elif data.get("kind") == "settings_form":
                if data["game"] == game.id:
                    web_server.push_party_settings(self._settings_form(), sid)
            elif data.get("kind") in ("end_after_round", "end_now"):
                if data["game"] == game.id and web_server.is_host(sid):
                    self.request_end(arrived, immediate=data["kind"] == "end_now")
            elif data.get("kind") == "extend":          # the host's +15 sec
                accepted = web_server.is_host(sid) and game.extend(data, arrived)
                web_server.push_party_action_result(sid, data.get("action_id"), accepted)
            elif data.get("kind") == "assign_turn" or sid in connections:
                host = web_server.is_host(sid)
                # Whether a host sent it comes from the server (the page can't claim it): some games let the
                # host act for the table.
                if data.get("kind") == "assign_turn":
                    accepted = host and game.assign_turn(data, arrived)
                else:
                    accepted = game.submit(connections[sid][0], {**data, "host": host}, arrived)
                web_server.push_party_action_result(sid, data.get("action_id"), accepted)
                if not accepted and sid in connections:
                    web_server.push_party(self._player_view(now, connections[sid][0], host), sid=sid)
        game.tick(now)
        self._after_tick(now)
        self.flush_scores()
        self._update_scoreboard()
        if game.phase == "lobby" and now - self.join_checked > 5:
            self.join_checked = now
            self.stage.join_url = join_address()
        if now - self.colors_checked > 3:    # colours picked on the scoreboard or the player page
            self.colors_checked = now
            self.stage.set_saved_colors(web_server.player_colors())
        colors = {seat.name: self.stage.color_hex(seat.name) for seat in game.seats.values()}
        colors_changed = colors != self.web_colors
        self.web_colors = colors
        try:
            self._log_session()
        except Exception:
            log_exception(f"{self.mode.title} session log failed")

        changed = self.published != game.revision
        if changed:
            self.stage.preload(self._preload_cards())
        public = game.view(now)
        if game.phase in self.stage.CLOCKED_PHASES and game.clock_start is not None:
            public["scene_elapsed"] = max(0, game._clock(now) - game.clock_start)
        if game.phase == "finished":
            if self.finish_time is None:
                self.finish_time = now
            if self._auto_resume():     # "end in…" counts down to the playlist taking over
                public["remaining"] = max(0.0, self.FINAL_SECONDS - (now - self.finish_time))
                public["timer_duration"] = self.FINAL_SECONDS
            public["up_next"] = next((mode.title for mode in PartyMode.registry if mode.queued()), None)
        try:
            self._update_rules(public)
        except Exception:
            log_exception(f"{self.mode.title} page rules failed")
        try:
            self._update_scoreboard_rules(public, changed)
        except Exception:
            log_exception(f"{self.mode.title} scoreboard rules failed")
        self._send_views(now, connections, changed or colors_changed)
        self.published = game.revision
        try:
            self._audio(now, public)
        except Exception:
            self._clip_unavailable()
            log_exception(f"{self.mode.title} audio failed")
        try:
            self.stage.render(public, now, game.revision)
            self._show_info(public)
        except Exception:
            log_exception(f"{self.mode.title} board render failed")

        if game.phase == "finished":
            if self._auto_resume() and now - self.finish_time >= self.FINAL_SECONDS:
                self.mode.resume_playback(automatic=True)
                if self.mode._session is not self:
                    return
        state.widgets.root.after(65, self.pump)
