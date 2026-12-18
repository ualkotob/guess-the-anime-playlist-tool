"""The background music player: an mpv of its own, so the music turns down with VOL exactly as the themes do.

A theme plays at mpv volume VOL / 2, which mpv turns into a gain of (VOL / 200)³. The music uses the same volume, so
its balance with the themes holds at every VOL. (It used to go through pygame's mixer on a different curve, which
let the music overtake the themes below about VOL 60, and whose 128 volume steps were coarse at low levels.) The BGM
slider, a party game's fade and the track's own loudness correction go on top as an exact gain in dB.
"""
from __future__ import annotations

import math
import threading

from core.app_logging import log_exception
from core.game_state import state
from _app_scripts.playback import music_loudness
from _app_scripts.playback.media_player import mpv_volume

GAIN_MIN, GAIN_MAX = -96.0, 12.0    # mpv's volume-gain range

_lock = threading.RLock()
_player = None
_path = None            # the track loaded, if any
_paused = True
_fade = 1.0             # a party game's fade in and out, on top of the BGM slider
_applied = None         # the levels last sent, so repeated calls cost nothing


def levels(path=None):
    """(mpv volume, gain in dB, muted) for a track at the current VOL, BGM slider and fade."""
    factor = state.controls.bgm_volume * _fade
    level = state.controls.volume_level
    if state.controls.disable_video_audio or level <= 0 or factor <= 0:
        return 0.0, 0.0, True
    gain = 20 * math.log10(factor) + music_loudness.correction(_path if path is None else path)
    return mpv_volume(level), round(max(GAIN_MIN, min(GAIN_MAX, gain)), 2), False


def play(path, start=0.0):
    """Load a track and play it on a loop, from `start` seconds the first time through."""
    global _path, _paused, _applied
    with _lock:
        player = _mpv()
        if player is None:
            return False
        previous_path = _path
        _path, _applied = path, None
        apply()                                     # the level is set before the first sample plays
        try:
            if start and start > 0:
                player.loadfile(path, "replace", start=f"{start:.3f}")
            else:
                player.loadfile(path, "replace")
            player.command_async("set", "pause", "no")
            _paused = False
            return True
        except Exception:
            log_exception(f"Background music: couldn't play {path}")
            _path, _applied = previous_path, None
            apply()
            return False


def playing_track():
    """Return the loaded track while background playback is running."""
    with _lock:
        return _path if _player is not None and not _paused else None


def pause():
    global _paused
    with _lock:
        if _player is not None and _path and not _paused:
            _player.command_async("set", "pause", "yes")
            _paused = True


def resume():
    global _paused
    with _lock:
        if _player is not None and _path and _paused:
            apply()
            _player.command_async("set", "pause", "no")
            _paused = False


def set_fade(level):
    """A party game fading the music in or out (1 when it isn't)."""
    global _fade
    level = max(0.0, min(1.0, float(level)))
    if level != _fade:
        _fade = level
        apply()


def apply():
    """Send the current levels to the player (after VOL, the BGM slider or the mute toggle changes)."""
    global _applied
    with _lock:
        if _player is None:
            return
        wanted = levels()
        if wanted == _applied:
            return
        volume, gain, muted = wanted
        try:
            _player.command_async("set", "volume", f"{volume:.3f}")
            _player.command_async("set", "volume-gain", f"{gain:.2f}")
            _player.command_async("set", "mute", "yes" if muted else "no")
            _applied = wanted
        except Exception:
            log_exception("Background music: setting the volume failed")


def _measured(path):
    if path == _path:
        apply()


def _mpv():
    global _player
    if _player is None:
        try:
            import mpv

            _player = mpv.MPV(vo="null", vid="no", idle="yes", config=False, input_default_bindings=False,
                              audio_display="no", loop_file="inf", pause=True, volume=0, mute=True)
        except Exception:
            log_exception("Background music: the music player couldn't start")
            return None
        music_loudness.on_measured(_measured)
    return _player
