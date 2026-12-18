"""Background music for lightning rounds.

Loads `./music/*.{mp3,wav,ogg}` into a shuffled playlist, picks the next track
with a configurable recent-track cooldown, and drives the music player
(bgm_player: its own mpv, evened out per track) for play/pause/random-start. The visual "Now Playing" floating label is rendered
via the injected ``set_floating_text`` (a main-resident overlay primitive).

State owned here (read reassigned scalars through this module, never cache):
  - music_files          — list, mutated in place via .clear()/.extend();
                           also aliased onto state.playback.music_files.
  - current_music_index  — int, reassigned.
  - music_loaded         — bool, reassigned.
  - music_changed        — bool, internal only.
  - checked_music_folder — bool, internal only (one-shot warning gate).
"""
from __future__ import annotations

import os
import random
import sys

import pygame
from tinytag import TinyTag

from core.game_state import state
from _app_scripts.queue_round.lightning_rounds import frame_round, peek_dispatch, lightning_settings
from _app_scripts.toggles import audio_toggles
from _app_scripts.playback import bgm_player, music_loudness
import _app_scripts.playback.osd_text as osd_text


# ---------------------------------------------------------------------------
# Module init — ensure the music folder exists, and the pygame mixer is up for
# the sound effects (the music itself plays through bgm_player).
# ---------------------------------------------------------------------------
# When frozen by PyInstaller (--onefile), __file__ points into a temp extraction
# dir (_MEIPASS) that gets wiped, so the music folder would resolve to the wrong
# place. sys.executable always points at the real exe / script location.
if getattr(sys, "frozen", False):
    _PROJECT_ROOT = os.path.dirname(sys.executable)
else:
    _PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_MUSIC_DIR = os.path.join(_PROJECT_ROOT, "music")
if not os.path.exists(_MUSIC_DIR):
    os.makedirs(_MUSIC_DIR)

pygame.mixer.init()


# ---------------------------------------------------------------------------
# Module-owned state
# ---------------------------------------------------------------------------
valid_music_ext = (".mp3", ".wav", ".ogg")
music_files = []                # populated by load_music_files()
current_music_index = 0
music_loaded = False
music_changed = False
checked_music_folder = False
_playback_history = []          # actual listening order (the cooldown may skip playlist entries)
_history_index = -1
_manual_round_generation = None  # a host's track choice can override a fixed round's assignment
break_music_active = False      # the host owns background playback during a break, even while music is paused
_automatic_music_requested = False


# ---------------------------------------------------------------------------
# Playlist loading + next-track selection
# ---------------------------------------------------------------------------
def load_music_files():
    """Load all music files from the ``music`` folder (shuffled)."""
    global current_music_index, _history_index
    if os.path.exists(_MUSIC_DIR):
        music_files.clear()
        music_files.extend(os.path.join(_MUSIC_DIR, f) for f in os.listdir(_MUSIC_DIR) if f.endswith(valid_music_ext))
        random.shuffle(music_files)
        current_music_index = 0
        _playback_history.clear()
        _history_index = -1
        # Each track's loudness, so they all play at one level: measured once, in the background.
        music_loudness.use_folder(_MUSIC_DIR)
        music_loudness.sweep(list(music_files))


def measure_tracks():
    """At startup: measure the loudness of any tracks not measured yet, in the background."""
    if music_files:
        music_loudness.sweep(list(music_files))
    else:
        load_music_files()


def get_repeat_protection_count(total_tracks):
    """Return how many recent distinct tracks should be ineligible.

    Fifty percent intentionally uses the same ``total_tracks // 2`` behavior
    as the original fixed rule. At 100%, one slot must remain eligible, which
    means every other track is heard before a track can repeat.
    """
    if total_tracks <= 1:
        return 0
    raw_percent = (
        state.playback.lightning_mode_settings
        .get("_misc_settings", {})
        .get("background_music", {})
        .get("repeat_after_percent", 50)
    )
    try:
        percent = min(100.0, max(0.0, float(raw_percent)))
    except (TypeError, ValueError):
        percent = 50.0
    return min(total_tracks - 1, int(total_tracks * percent / 100.0))


def _recent_protected_tracks(track_history, available_tracks, protect_count):
    """Return the most recently used distinct tracks still in the library."""
    if protect_count <= 0:
        return set()
    available = set(available_tracks)
    protected = set()
    for track in reversed(track_history):
        track_basename = os.path.basename(track)
        if track_basename not in available or track_basename in protected:
            continue
        protected.add(track_basename)
        if len(protected) >= protect_count:
            break
    return protected


def next_background_track():
    """Advance to the next track outside the configured repeat cooldown."""
    global current_music_index, music_changed
    if music_files:
        playlist = state.metadata.playlist
        track_history = playlist.get("background_track_history", [])
        total_tracks = len(music_files)
        available_tracks = [os.path.basename(path) for path in music_files]
        protect_count = get_repeat_protection_count(total_tracks)
        protected_tracks = _recent_protected_tracks(
            track_history, available_tracks, protect_count
        )

        # Find next available track that hasn't been used recently
        attempts = 0
        original_index = current_music_index

        while attempts < total_tracks:
            current_music_index = (current_music_index + 1) % total_tracks
            current_track_path = music_files[current_music_index]
            current_track_basename = os.path.basename(current_track_path)

            # If this track is not in recent history, use it
            if current_track_basename not in protected_tracks:
                break

            attempts += 1

        # Defensive fallback. The protected count is capped below the library
        # size, so a valid candidate should always exist.
        if attempts >= total_tracks:
            current_music_index = (original_index + 1) % total_tracks

        music_changed = True
        music_loudness.request(music_files[current_music_index], urgent=True)   # ready before it plays


def background_track_state(*, can_toggle=False):
    """Track name and navigation availability for the web volume panel."""
    track = bgm_player.playing_track()
    active = bool(track and music_loaded and not music_changed and music_files
                  and track == music_files[current_music_index])
    selected = track
    if not selected and break_music_active and music_loaded and music_files:
        selected = music_files[current_music_index]
    title = os.path.splitext(os.path.basename(selected))[0] if selected else ""
    if not title and checked_music_folder and not music_files:
        title = "No music files found"
    return {
        "title": title,
        "playing": bool(track),
        "can_toggle": can_toggle,
        "can_previous": active and _history_index > 0,
        "can_next": active and len(music_files) > 1,
    }


def change_background_track(direction, *, show_title=False):
    """Navigate playing music, revisiting listening history before picking new tracks."""
    global current_music_index, music_changed, _history_index, _manual_round_generation
    controls = background_track_state()
    if direction == -1 and not controls["can_previous"]:
        return False
    if direction == 1 and not controls["can_next"]:
        return False
    if direction not in (-1, 1):
        return False

    previous_index = current_music_index
    previous_history_index = _history_index
    previous_manual_round = _manual_round_generation
    if direction == -1 or _history_index < len(_playback_history) - 1:
        _history_index += direction
        current_music_index = music_files.index(_playback_history[_history_index])
        music_changed = True
        music_loudness.request(music_files[current_music_index], urgent=True)
    else:
        next_background_track()
        # A playlist change can leave the current track outside its cooldown history.
        # An explicit skip should always pick a different track when one is available.
        if current_music_index == previous_index:
            current_music_index = (previous_index + 1) % len(music_files)
            music_loudness.request(music_files[current_music_index], urgent=True)

    if not break_music_active:
        _manual_round_generation = state.lightning.round_generation
    play = _play_background_music if break_music_active else play_background_music
    if play(True, show_title=show_title):
        return True

    current_music_index = previous_index
    _history_index = previous_history_index
    _manual_round_generation = previous_manual_round
    music_changed = False
    return False


def _remember_played_track(track_path):
    global _history_index
    if _history_index >= 0 and _playback_history[_history_index] == track_path:
        return
    del _playback_history[_history_index + 1:]
    _playback_history.append(track_path)
    _history_index = len(_playback_history) - 1


# ---------------------------------------------------------------------------
# Play / pause / restart of the background mixer
# ---------------------------------------------------------------------------
def toggle_break_music(*, show_title=False):
    """Let the host play or pause music until the game resumes."""
    global break_music_active
    previous_break = break_music_active
    break_music_active = True
    if bgm_player.playing_track():
        bgm_player.pause()
        now_playing_background_music()
        return True

    bgm_player.set_fade(1.0)
    if _play_background_music(True, show_title=show_title):
        return True
    break_music_active = previous_break
    return False


def stop_break_music(*, resume_automatic=False):
    """Release manual playback before continuing the game, restoring its music if requested."""
    global break_music_active, _automatic_music_requested
    if not break_music_active:
        return False
    break_music_active = False
    bgm_player.pause()
    now_playing_background_music()
    if resume_automatic and _automatic_music_requested:
        play_background_music(True)
    elif not resume_automatic:
        _automatic_music_requested = False
    return True


def play_background_music(toggle, *, show_title=False):
    """Apply the game's audio request unless the host is playing break music."""
    global _automatic_music_requested
    _automatic_music_requested = bool(toggle)
    if break_music_active:
        return
    return _play_background_music(toggle, show_title=show_title)


def _play_background_music(toggle, *, show_title=False):
    """Play or pause background music."""
    global music_loaded, current_music_index, music_changed, checked_music_folder

    if not music_files:  # Ensure music is loaded
        load_music_files()

    if not music_files:  # If still empty, return
        if not checked_music_folder:
            print("No music files found in 'music' folder. Add music files to this folder to play background music during lightning rounds.")
            checked_music_folder = True
        return

    fixed_current_round       = state.lightning.fixed_current_round
    disable_video_audio       = state.controls.disable_video_audio
    lightning_mode_settings   = state.playback.lightning_mode_settings
    volume_level              = state.controls.volume_level

    # If the current fixed round specifies a background track, pin to that track
    if toggle and not break_music_active and fixed_current_round and _manual_round_generation != state.lightning.round_generation:
        pinned = (fixed_current_round.get("background_track") or "").strip()
        if pinned:
            matched = next(
                (i for i, f in enumerate(music_files) if os.path.basename(f) == pinned),
                None
            )
            if matched is not None and matched != current_music_index:
                current_music_index = matched
                music_changed = True  # Force reload with the pinned track
            # If not found, fall through to whatever track was already queued

    if music_loaded and not music_changed:
        if toggle and (break_music_active or not disable_video_audio):
            bgm_player.resume()
            now_playing_background_music(music_files[current_music_index], show_title=show_title)
            return True
        else:
            bgm_player.pause()
            now_playing_background_music()
    else:
        if toggle:
            track_path = music_files[current_music_index]
            start = 0.0
            if lightning_mode_settings.get("_misc_settings", {}).get("background_music", {}).get("random_start", False):
                try:
                    # Get track duration using tinytag
                    tag = TinyTag.get(track_path)
                    duration = tag.duration if tag.duration else 0

                    # Start at random position (leave 10 seconds at end to avoid abrupt restart)
                    play_length = lightning_settings.LIGHT_ROUND_LENGTH_DEFAULT * 2 * lightning_mode_settings["_misc_settings"]["background_music"]["rounds_per_track"]
                    if duration > play_length:
                        start = random.uniform(0, duration - play_length)
                except Exception:
                    start = 0.0
            if bgm_player.play(track_path, start) is False:  # loops indefinitely
                return False

            music_loaded = True
            audio_toggles.set_volume(volume_level)
            music_changed = False
            # Record track usage only when actually played
            record_background_track_usage(track_path)
            _remember_played_track(track_path)
            now_playing_background_music(track_path, show_title=show_title)
            return True


def record_background_track_usage(track_path):
    """Record the usage of a background track in the current playlist's history."""
    if not track_path:
        return

    playlist = state.metadata.playlist

    # Ensure background_track_history exists in playlist
    if "background_track_history" not in playlist:
        playlist["background_track_history"] = []

    # Add track to history (avoid duplicates) - store only basename
    track_basename = os.path.basename(track_path)
    if not playlist["background_track_history"] or playlist["background_track_history"][-1] != track_basename:
        playlist["background_track_history"].append(track_basename)

    # Keep enough chronological usage to support any percentage, including a
    # setting increased later in the same session, without unbounded growth.
    max_history = len(music_files) if music_files else 50
    if len(playlist["background_track_history"]) > max_history:
        playlist["background_track_history"] = playlist["background_track_history"][-max_history:]


def now_playing_background_music(track=None, *, show_title=False):
    """Update the 'Now Playing' floating label (or hide it during reveal phases)."""
    lightning_mode_settings = state.playback.lightning_mode_settings
    light_mode              = state.lightning.light_mode
    light_round_started     = state.lightning.light_round_started
    light_muted             = state.controls.light_muted
    character_round_answer  = state.lightning.character_round_answer

    hide_during_reveal = lightning_mode_settings.get("_misc_settings", {}).get("background_music", {}).get("hide_display_during_reveal", False)
    is_reveal_mode = ((light_mode == 'reveal' and light_round_started) or not light_muted or peek_dispatch.is_peek_active())
    if not show_title and not frame_round.frame_light_round_started and (hide_during_reveal and is_reveal_mode):
        track = None
    if track:
        # Try to extract metadata using tinytag
        display_text = None
        try:
            tag = TinyTag.get(track)
            if tag.album and " [OST]" in tag.album:
                # Build display text from available metadata
                parts = []
                if tag.title:
                    parts.append(tag.title)
                if tag.artist:
                    parts.append(f"by {tag.artist}")
                if tag.album:
                    parts.append(tag.album)

                if parts:
                    display_text = "\n".join(parts)
        except Exception:
            pass

        if not display_text:
            basename = os.path.basename(track)
            for ext in valid_music_ext:
                basename = basename.replace(ext, "")
            if " [OST] - " in basename:
                _ost_name, _track_name = basename.split(" [OST] - ", 1)
                display_text = f"{_track_name}\n{_ost_name.strip()} [OST]"
            else:
                display_text = basename

        track = "NOW PLAYING:\n" + display_text
    osd_text.set_floating_text("Now Playing Background Music", track, position="bottom left", size=14, inverse=character_round_answer, align="left")
