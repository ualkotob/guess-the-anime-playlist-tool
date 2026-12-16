"""How loud each background track is, so every track plays at the same level.

Theme videos come evened out (AnimeThemes masters them to about -16 LUFS), but the music folder's tracks vary by
7 dB or more. Each track is measured once (its integrated loudness, as EBU R128 defines it) with a throwaway mpv
that decodes it as fast as it can, and the results are kept in the music folder, keyed by file name, size and date,
so only new or changed tracks are measured again.

At BGM 100% a track plays BELOW_THEMES dB under a theme, which is about where the music sat at VOL 100 before
tracks were evened out, so a saved BGM setting keeps roughly its meaning.
"""
from __future__ import annotations

import json
import os
import threading
import time
from collections import deque

from core.app_logging import log_exception

THEME_LUFS = -16.0          # the loudness theme videos are evened out to
BELOW_THEMES = 6.0          # how far under a theme a track plays at BGM 100%
TARGET_LUFS = THEME_LUFS - BELOW_THEMES
MAX_CUT = 18.0              # dB a loud track may be turned down
MAX_BOOST = 6.0             # dB a quiet one may be turned up (headroom: a boost could clip at high VOL)
MEASURE_TIMEOUT = 60.0      # seconds one track may take before it's given up on
SWEEP_PAUSE = 0.1           # seconds between tracks in the background sweep, so it never hogs a core
CACHE_NAME = "loudness.json"

_lock = threading.Lock()
_cache = {}                 # file name -> [size, mtime_ns, lufs or None]
_cache_path = None
_queue = deque()            # paths waiting to be measured; urgent ones go to the front
_waiting = set()
_worker = None              # the measuring thread while it has work; it clears this itself, under the lock, as it ends
_dirty = 0
_listeners = []             # called with a path once it has been measured


def correction(path):
    """dB to add to this track so it plays at the target level; 0 until it has been measured."""
    lufs = _known(path)
    if lufs is None:
        if path:
            request(path, urgent=True)
        return 0.0
    return max(-MAX_CUT, min(MAX_BOOST, TARGET_LUFS - lufs))


def on_measured(callback):
    _listeners.append(callback)


def request(path, urgent=False):
    """Measure a track on the background worker, unless it's already known (or isn't there)."""
    if not path or _stamp(path) is None or _entry(path) is not None:
        return
    with _lock:
        if path in _waiting:
            if urgent:
                _queue.remove(path)
                _queue.appendleft(path)
            return
        _waiting.add(path)
        if urgent:
            _queue.appendleft(path)
        else:
            _queue.append(path)
    _start_worker()


def sweep(paths):
    """Measure every track not measured yet, quietly in the background."""
    for path in paths:
        request(path)


def use_folder(folder):
    """Load the saved measurements for this music folder (once)."""
    global _cache_path
    path = os.path.join(folder, CACHE_NAME)
    if path == _cache_path:
        return
    try:
        with open(path, encoding="utf-8") as file:
            saved = json.load(file).get("tracks", {})
    except FileNotFoundError:
        saved = {}
    except Exception:
        log_exception("Background music loudness: the saved measurements couldn't be read")
        saved = {}
    with _lock:
        _cache_path = path
        _cache.clear()
        _cache.update({name: list(entry) for name, entry in saved.items()
                       if isinstance(entry, list) and len(entry) == 3})


# ── internals ─────────────────────────────────────────────────────────────
def _stamp(path):
    try:
        stat = os.stat(path)
    except OSError:
        return None
    return stat.st_size, stat.st_mtime_ns


def _entry(path):
    stamp = _stamp(path) if path else None
    if stamp is None:
        return None
    with _lock:
        entry = _cache.get(os.path.basename(path))
    if entry is None or (entry[0], entry[1]) != stamp:
        return None
    return entry


def _known(path):
    entry = _entry(path)
    return None if entry is None else entry[2]


def _start_worker():
    global _worker
    with _lock:
        if _worker is not None:
            return
        _worker = threading.Thread(target=_work, name="music-loudness", daemon=True)
        _worker.start()


def idle(timeout=None):
    """Wait until every requested track has been measured (for tests); whether it got there in time."""
    deadline = None if timeout is None else time.monotonic() + timeout
    while _worker is not None:
        if deadline is not None and time.monotonic() > deadline:
            return False
        time.sleep(0.01)
    return True


def _work():
    global _dirty, _worker
    while True:
        with _lock:
            if not _queue:
                _worker = None      # a request from now on starts a new worker
                break
            path = _queue.popleft()
        stamp = _stamp(path)
        lufs = measure(path) if stamp else None
        with _lock:
            _waiting.discard(path)
            if stamp:
                _cache[os.path.basename(path)] = [stamp[0], stamp[1], lufs]
                _dirty += 1
            save_now = _dirty >= 25 or not _queue
        if save_now:
            _save()
        for listener in list(_listeners):
            try:
                listener(path)
            except Exception:
                log_exception("Background music loudness: applying a measurement failed")
        time.sleep(SWEEP_PAUSE)
    _save()


def _save():
    global _dirty
    with _lock:
        if not _dirty or not _cache_path:
            return
        data = {"about": "Loudness of the background music tracks (LUFS), measured by Guess the Anime. "
                         "Safe to delete: it's measured again.",
                "tracks": {name: entry for name, entry in sorted(_cache.items())}}
        path, _dirty = _cache_path, 0
    try:
        with open(path + ".tmp", "w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, indent=0)
        os.replace(path + ".tmp", path)
    except Exception:
        log_exception("Background music loudness: saving the measurements failed")


def measure(path):
    """A track's integrated loudness in LUFS, or None if it can't be decoded."""
    import mpv

    player = None
    try:
        player = mpv.MPV(vo="null", vid="no", config=False, ao="null", ao_null_untimed="yes", audio_display="no",
                         keep_open="yes", input_default_bindings=False, af="@r128:lavfi=[ebur128=metadata=1]")
        player.play(path)
        started = time.monotonic()
        loudness = None
        while time.monotonic() - started < MEASURE_TIMEOUT:
            time.sleep(0.02)
            try:
                metadata = player._get_property("af-metadata/r128")
            except RuntimeError:
                metadata = None     # the filter hasn't produced a reading yet
            if metadata and "lavfi.r128.I" in metadata:
                loudness = metadata["lavfi.r128.I"]
            if player.eof_reached:
                break
            if player.idle_active and time.monotonic() - started > 2:
                return None         # mpv couldn't open it
        else:
            return None
        if loudness is None:
            return None
        value = float(loudness)
        return value if value > -70 else None       # silence: leave the track as it is
    except Exception:
        log_exception(f"Background music loudness: measuring {os.path.basename(path)} failed")
        return None
    finally:
        if player is not None:
            try:
                player.terminate()
            except Exception:
                pass
