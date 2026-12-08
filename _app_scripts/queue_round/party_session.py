"""Queue, settings and the running session shared by the party games (Storyteller, Timeline).

A PartyMode is one game's entry in the queue menu: it builds the deck from the
playlist, keeps the game's settings, and starts and dismisses its session. A
PartySession is a game in progress: it seats players from the player page,
passes their actions to the rules, and drives the TV board, the scoreboard,
the session log, reveal clips and background music.
"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, fields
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
from _app_scripts.file.web_server import web_server
from _app_scripts.playback import media_player


BGM_FADE = 0.6              # seconds for background music to fade out or back in
CLIP_FADE_IN = 0.8          # seconds for a reveal clip to fade in
CLIP_FADE_OUT = 0.35        # seconds for a reveal clip to fade out before the next card
CLIP_SPAN = 25              # seconds of a theme a clip may need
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
    """Players can only join through the online web server, not the host-only local one."""
    return web_server.is_running() and not web_server.is_local_running()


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
            "filter": dict(playlist.get("filter") or {}), "infinite_settings": dict(infinite_settings)}


def difficulty_ranges():
    """The popularity ranges of the infinite playlist's easy, medium and hard groups (read on the main thread)."""
    from _app_scripts.playlists import infinite

    configured = infinite.get_infinite_settings()["difficulty_groups"]
    return [tuple(configured[name]["range"]) for name in ("easy", "medium", "hard")]


def tier_of(data, ranges):
    """Which of those groups an anime's popularity rank falls in (the nearest one, if none)."""
    rank = rank_of(data)
    return min(range(len(ranges)), key=lambda i: max(ranges[i][0] - rank, rank - ranges[i][1], 0))


def collect_anime(source, one_per_series=True):
    """The playlist's anime for a deck, most popular first: (data, title, entry, themes).

    Only anime with cover art and a title count; themes are its OP/ED entries, for clips.
    one_per_series keeps only the best-known anime of each franchise. Runs on the deck worker.
    """
    from _app_scripts.file.metadata import metadata_display, metadata_fetch
    from _app_scripts.playlists import filters, infinite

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
        if title == "No Title Found":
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
        anime.append((data, title, first_entry, tuple(dict.fromkeys(themes))))
    return anime


class PartyMode:
    """One party game in the queue menu: its deck, settings, and the session while it's played."""

    registry = []

    def __init__(self, *, key, title, settings, version, old_defaults, labels, limits, build_deck, minimum,
                 requirement, make_game, session, coming_up, banner, deck_args=lambda: (), lobby_settings=(),
                 count=len, count_noun="cards"):
        self.key = key                  # the player page shows the panel for this mode
        self.title = title
        self.settings_type = settings
        self.version = version
        self.old_defaults = old_defaults    # {setting: {saved version: old default}}
        self.labels = labels            # {setting: label in the settings window}
        self.limits = limits            # {setting: (lowest, highest)}
        self.lobby_settings = lobby_settings    # settings the host can change in the lobby, on the player page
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

    # ── queue ─────────────────────────────────────────────────────────────
    def _banner(self):
        """The announcement thumbnail, at the size the lightning-round banners use."""
        try:
            with Image.open(self.banner) as image:
                return image.convert("RGBA").resize((400, 225), Image.Resampling.LANCZOS)
        except OSError:
            return None

    def _announce(self, show):
        from _app_scripts.playback import coming_up_ui
        if show:
            details = self.coming_up() if callable(self.coming_up) else self.coming_up    # text, or a function for it
            coming_up_ui.toggle_coming_up_popup(True, self.title, details, self._banner(), queue=True)
        else:
            coming_up_ui.toggle_coming_up_popup(False, self.title)

    def clear_queue(self):
        if self._queue_job is not None:
            self._queue_job.cancel()
            self._queue_job = None
        if self._queued is not None:
            self._announce(False)
        self._queued = None

    def toggle_queue(self, notify=None):
        """Queue or unqueue this game for the current playlist, through either host interface."""
        title = self.title
        if notify is None:
            def notify(message, error=False):
                if error:
                    messagebox.showerror(title, message, parent=state.widgets.root)

        if self.queued() or self.queue_pending():
            self.clear_queue()
            refresh_up_next()
            notify(f"{title} removed from the queue.")
            return
        if not online():
            notify("Start the online web server first so players can join.", error=True)
            return
        for other in PartyMode.registry:     # one party game in the queue at a time
            if other is not self:
                other.clear_queue()

        root = state.widgets.root
        options = self.settings
        job = self._worker.submit(self.build_deck, playlist_source(), *self.deck_args())
        self._queue_job = job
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
                refresh_up_next()
                notify(f"{title} could not read the current playlist.", error=True)
                return
            minimum, size = self.minimum(options), self.count(cards)
            if size < minimum:
                refresh_up_next()
                notify(f"{title} needs at least {minimum} {self.requirement}. This playlist has {size}.", error=True)
                return
            self._queued = (cards, options)
            refresh_up_next()
            self._announce(True)
            notify(f"{title} queued with {size} {self.count_noun}.")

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
        inputs, switches = {}, {}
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
            except (ValueError, tk.TclError):
                bad = next(iter(inputs))
            if bad is not None:
                low, high = self.limits[bad]
                messagebox.showerror(self.title, f"{self.labels[bad]}: use {low}–{high}.", parent=window)
                return
            self.load_settings(values)
            config_io.save_config()
            window.destroy()

        buttons = tk.Frame(frame, bg=background)
        buttons.grid(row=len(inputs) + len(switches), columnspan=2, sticky="e", pady=(12, 0))
        tk.Button(buttons, text="Cancel", command=window.destroy, bg="#444", fg="white").pack(side="left", padx=(0, 8))
        tk.Button(buttons, text="Apply", command=save_settings, bg="#444", fg="white").pack(side="left")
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

    def resume_playback(self):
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
            self._session.game.pause(time.monotonic())
            playpause_icon._show_playpause_icon(self._session.game.paused)

    def advance(self):
        if self.finished():
            self.resume_playback()
        elif self.active():
            self._session.game.advance(time.monotonic())

    def finish(self):
        if self.active():
            self._session.complete()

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

    def __init__(self, mode, game, next_index):
        self.mode = mode
        self.game = game
        self.next_index = next_index
        self.stage = self.STAGE(state.widgets.player)
        self.published = -1
        self.sent_to = {}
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
        self.clips = {}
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
        web_server.set_party_game(game.id)
        if state.controls.autoplay_fullscreen:
            state.widgets.player.set_fullscreen(True)

    # ── hooks ─────────────────────────────────────────────────────────────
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
    def complete(self):
        self.game.finish(time.monotonic())
        self.flush_scores()
        try:
            self._log_session()
        except Exception:
            log_exception(f"{self.mode.title} session log failed")

    def close(self):
        from _app_scripts.information import information_popup

        self._stop_clip()
        self._background(False, immediate=True)
        self._update_scoreboard(closing=True)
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
        phase = None if closing else (game.turn, game.phase)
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
        if card_id:
            pending = self.clips.get(card_id)
            if self.clip_state in ("loading", "fading") or (pending is not None and not pending.done()):
                return      # wait until the playing theme is known so the popup names the right song
        entry = None
        if card_id:
            entry = (self.clip_entry if self.clip_state == "playing" else None) or self.game.cards[card_id].metadata_entry
        key = (card_id, entry) if card_id else None
        if key == self.info_key:
            return
        self.info_key = key
        data = self._info_data(card_id, entry) if card_id else None
        if isinstance(data, dict) and data:
            information_popup.show_entry_popup(data, entry)     # the standard popup, for this card
            try:        # ...and the same anime in the host page's Info panel, where it stays to read
                from _app_scripts.file.metadata import metadata_panel
                metadata_panel.show_web_info(data, entry)
            except Exception:
                log_exception(f"{self.mode.title}: showing the anime in the web Info panel failed")
        else:
            information_popup.hide_entry_popup()

    # ── audio ─────────────────────────────────────────────────────────────
    def _background(self, wanted, now=None, immediate=False):
        """Fade the background music in or out instead of cutting it."""
        import pygame
        from _app_scripts.playback import music
        from _app_scripts.toggles import audio_toggles

        now = time.monotonic() if now is None else now
        step = 1.0 if immediate or self.audio_time is None else (now - self.audio_time) / BGM_FADE
        self.audio_time = now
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
                # Leave the mixer at its normal volume whenever this round is not driving it.
                level = self.bgm_level if self.bgm_active else 1.0
                pygame.mixer.music.set_volume(audio_toggles.bgm_volume() * level)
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

    def _audio(self, now, view):
        game = self.game
        card = view.get("playing")      # the card whose theme plays now
        cue = self._clip_cue(card)
        if cue != self.reveal_key:
            self.reveal_key = cue
            self._fade_out_clip(now)
            if card and card not in self.clips and game.cards[card].tracks:
                self.clips[card] = self.clip_worker.submit(clip_sources, game.cards[card].tracks)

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
            self.clip_state = "unavailable"
            if resolved := pending.result():
                source, self.clip_entry = resolved
                import mpv
                if self.clip is None:
                    self.clip = mpv.MPV(vo="null", vid="no", idle="yes", config=False, input_default_bindings=False)
                self.clip.pause = True
                self.clip.volume = 0
                self.clip.command_async("loadfile", source, "replace")
                self.clip_state = "loading"
                self.clip_started_at = now
        if self.clip_state == "loading":
            length = self.clip.duration
            if length and not self.clip.idle_active:
                # Start early enough to run through everything the clip plays under.
                start = random.uniform(0, max(0, length - CLIP_SPAN))
                self.clip.command_async("seek", str(start), "absolute+exact")
                self.clip_state = "playing"
                self.clip_play_at = now
                self.clip_level = 0.0
            elif now - self.clip_started_at > 2.5:
                self._stop_clip()
                self.clip_state = "unavailable"
        if self.clip_state == "playing":
            if self.clip.eof_reached:
                self._stop_clip()
                self.clip_state = "unavailable"
            else:
                self.clip_level = min(1.0, (now - self.clip_play_at) / CLIP_FADE_IN)
                self.clip.volume = volume * self.clip_level
                self.clip.mute = bool(state.controls.disable_video_audio)
                self.clip.pause = game.paused
        track_key = self._track_key()
        if track_key != self.track_turn:
            self.track_turn = track_key
            self.track_due = game.turn > 0
        # Music steps aside while a card's theme plays, unless that card has no clip to play.
        expecting_clip = card in self.clips and self.clip_state != "unavailable"
        self._background(not game.paused and game.phase != "finished" and not state.controls.disable_video_audio
                         and not expecting_clip and self.clip_state != "fading", now)

    # ── players ───────────────────────────────────────────────────────────
    def _auto_resume(self):
        """Autoplay hands the finished game back to the playlist on its own."""
        return state.controls.autoplay_toggle == 0 and not self.resuming

    def _player_view(self, now, key, host=False):
        # Colours resolve here, so players without a saved one get the same derived colours as on the TV.
        game, mode = self.game, self.mode
        view = {**game.player_view(now, key, host), "mode": mode.key, "colors": self.web_colors}
        if host:
            view["seat_list"] = game.seat_list()      # the host can sit players out or deal them back in
            if game.phase == "lobby":               # ...and set how the game ends before starting it
                view["settings_form"] = [{"key": name, "label": mode.labels[name], "value": getattr(game.settings, name),
                                          "min": mode.limits[name][0], "max": mode.limits[name][1],
                                          "type": "bool" if isinstance(getattr(game.settings, name), bool) else "int"}
                                         for name in mode.lobby_settings]
        return view

    def _change_settings(self, values):
        """The host's lobby settings: this game's, and saved for the next one like the settings window."""
        from _app_scripts.data import config_io

        mode, game = self.mode, self.game
        allowed = {name: value for name, value in values.items()
                   if name in mode.lobby_settings and mode.limits[name][0] <= value <= mode.limits[name][1]}
        if not allowed or not game.update_settings(**allowed):
            return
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

    def pump(self):
        if self.mode._session is not self:
            return
        now = time.monotonic()
        game = self.game
        connections = web_server.party_connections()
        game.synchronize_players(dict(connections.values()), now)
        self._before_actions(connections, now)
        for _ in range(100):
            action = web_server.next_party_action()
            if action is None:
                break
            sid, data, arrived = action
            if data.get("kind") == "sit_out":
                self._sit_out(connections, sid, data, arrived)
            elif data.get("kind") == "start":
                if game.phase == "lobby":
                    game.advance(arrived)
            elif data.get("kind") == "settings":
                self._change_settings(data["values"])
            elif sid in connections:
                # Whether a host sent it comes from the server (the page can't claim it): some games let the
                # host act for the table.
                accepted = game.submit(connections[sid][0], {**data, "host": web_server.is_host(sid)}, arrived)
                web_server.push_party_action_result(sid, data.get("action_id"), accepted)
                if not accepted:
                    web_server.push_party(self._player_view(now, connections[sid][0], web_server.is_host(sid)), sid=sid)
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
        if game.phase == "finished":
            if self.finish_time is None:
                self.finish_time = now
            if self._auto_resume():     # "end in…" counts down to the playlist taking over
                public["remaining"] = max(0.0, FINAL_SECONDS - (now - self.finish_time))
        sent_to = {sid: (key, web_server.is_host(sid)) for sid, (key, _) in connections.items()}
        for sid, (key, host) in sent_to.items():
            if changed or colors_changed or self.sent_to.get(sid) != (key, host):
                web_server.push_party(self._player_view(now, key, host), sid=sid)
        self.sent_to = sent_to
        self.published = game.revision
        try:
            self._audio(now, public)
        except Exception:
            self._stop_clip()
            self.clip_state = "unavailable"
            log_exception(f"{self.mode.title} audio failed")
        try:
            self.stage.render(public, now, game.revision)
            self._show_info(public)
        except Exception:
            log_exception(f"{self.mode.title} board render failed")

        if game.phase == "finished":
            if self._auto_resume() and now - self.finish_time >= FINAL_SECONDS:
                self.mode.resume_playback()
                if self.mode._session is not self:
                    return
        state.widgets.root.after(65, self.pump)
