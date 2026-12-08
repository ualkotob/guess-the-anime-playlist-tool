"""Pure utility helpers.

Contains:
  - JSON infinity serialization helpers
  - Theme-flag migration helper
  - Atomic file I/O (JSON)
  - Compressed metadata I/O
  - Color conversion helpers
  - Deep-merge helpers
  - Season / slug helpers
  - Alphabetical name comparisons
  - Background loops that leave the Tk thread responsive
"""

import copy
import gzip
import json
import os
import tempfile
import threading
import time
import tkinter as tk
from datetime import datetime

from core.app_logging import log_exception, log_warning
from core.game_state import state


def yield_to_ui(items):
    """Iterate *items*, letting the Tk thread run between them on a worker.

    Every Tk call releases the GIL and must take it back. While a worker runs
    a pure-Python loop, taking it back costs ~5ms per call on Windows, so a
    window built from hundreds of calls stalls for seconds. Yielding after
    each item keeps those calls fast without slowing the worker. Iterate a
    copy, since other threads can now run mid-loop. On the Tk thread itself,
    iterate as usual: giving the GIL away there would only slow the UI.
    """
    if threading.current_thread() is threading.main_thread():
        yield from items
        return
    for item in list(items):
        time.sleep(0)
        yield item


def alphabetical_sort_key(value):
    """Compare names case-insensitively, ignoring a leading 'The' word."""
    if not isinstance(value, str):
        return ""
    key = value.strip().lower()
    words = key.split(maxsplit=1)
    return words[1] if len(words) == 2 and words[0] == "the" else key


# ---------------------------------------------------------------------------
# JSON infinity serialization helpers
# ---------------------------------------------------------------------------

def convert_infinities_to_markers(obj):
    """Recursively convert infinity values to special markers before JSON serialization"""
    if isinstance(obj, float):
        if obj == float('inf'):
            return "__INFINITY__"
        elif obj == float('-inf'):
            return "__NEG_INFINITY__"
        return obj
    elif isinstance(obj, dict):
        return {k: convert_infinities_to_markers(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [convert_infinities_to_markers(item) for item in obj]
    return obj


def convert_infinity_markers(obj):
    """Recursively convert special infinity markers back to float('inf')"""
    if isinstance(obj, str):
        if obj == "__INFINITY__":
            return float('inf')
        elif obj == "__NEG_INFINITY__":
            return float('-inf')
        elif obj == "inf":
            return float('inf')
        elif obj == "-inf":
            return float('-inf')
        return obj
    elif isinstance(obj, dict):
        return {k: convert_infinity_markers(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [convert_infinity_markers(item) for item in obj]
    return obj


# ---------------------------------------------------------------------------
# Theme-flag migration helper
# ---------------------------------------------------------------------------

_THEME_FLAG_MIGRATIONS = {
    "OVERLAP": "OVERLAP (Without Censors)",
    "SPOILER": "SPOILER (Without Censors)",
    "ANISONGDB ECCHI/NUDITY (Without Censors)": "ASDB NSFW (Without Censors)",
    "ANISONGDB ECCHI/NUDITY (With Censors)": "ASDB NSFW (With Censors)",
}


def _migrate_theme_flags(filter_dict):
    """Rename legacy theme flag strings to their censor-split equivalents in-place."""
    if not isinstance(filter_dict, dict):
        return
    for key in ("themes_exclude", "themes_include"):
        val = filter_dict.get(key)
        if isinstance(val, list):
            filter_dict[key] = [_THEME_FLAG_MIGRATIONS.get(v, v) for v in val]


# ---------------------------------------------------------------------------
# Atomic file I/O (JSON)
# ---------------------------------------------------------------------------

def _atomic_json_write(path, data, **dump_kwargs):
    """Write *data* as JSON to *path* atomically.

    Writes to a sibling .tmp file first, then uses os.replace() to swap it in.
    os.replace() is atomic on both Windows (same-volume) and POSIX, so a crash
    mid-write will leave the original file intact rather than corrupting it.
    """
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, **dump_kwargs)
        os.replace(tmp, path)
    except Exception:
        # Clean up the temp file if anything went wrong, then re-raise
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def save_metadata_atomic(filepath, data, encoding=None, ensure_ascii=True):
    """Atomically save JSON data to prevent corruption on crash."""

    metadata_folder = os.path.dirname(filepath)
    if not os.path.exists(metadata_folder):
        os.makedirs(metadata_folder)

    # Write to temp file first
    fd, temp_path = tempfile.mkstemp(dir=metadata_folder, suffix='.json', text=True)
    try:
        with os.fdopen(fd, 'w', encoding=encoding) as f:
            json.dump(data, f, indent=4, ensure_ascii=ensure_ascii)
        # Atomic rename (overwrites existing file safely)
        os.replace(temp_path, filepath)
    except Exception as e:
        # Clean up temp file on error
        try:
            os.unlink(temp_path)
        except Exception:
            pass
        raise e


# gzip level 9 (the GzipFile default) spends multiple seconds compressing the
# big stores (anilist/anidb) for a marginal size win over level 3 — and that
# time is paid on the app-close flush and on the debounced background save. The
# .gz is machine-read only (json.load ignores formatting), so we also drop the
# indent=4 pretty-printing here: compact separators shrink the payload and the
# serialize time. The human-readable plain .json (written above when it already
# exists) keeps indent=4. Measured: full 5-store save ~4.0s -> ~1.3s.
_METADATA_GZIP_LEVEL = 3


def save_metadata_compressed(filepath, data, encoding='utf-8', ensure_ascii=True):
    """Save metadata with compressed version, and readable version only if it already exists."""

    if os.path.exists(filepath):
        save_metadata_atomic(filepath, data, encoding=encoding, ensure_ascii=ensure_ascii)

    try:
        metadata_folder = os.path.dirname(filepath)
        if not os.path.exists(metadata_folder):
            os.makedirs(metadata_folder)

        # Create temp file with .gz extension
        fd, temp_path = tempfile.mkstemp(dir=metadata_folder, suffix='.json.gz')

        try:
            # Use GzipFile to set the correct filename in gzip header
            with gzip.GzipFile(filename=os.path.basename(filepath), fileobj=os.fdopen(fd, 'wb'), mode='wb', compresslevel=_METADATA_GZIP_LEVEL) as gz_file:
                json_str = json.dumps(data, ensure_ascii=ensure_ascii, separators=(',', ':'))
                gz_file.write(json_str.encode(encoding))
            # Atomic rename
            os.replace(temp_path, filepath + '.gz')
        except Exception as e:
            try:
                os.unlink(temp_path)
            except Exception:
                pass
            raise e
    except Exception:
        log_exception("Failed to save compressed metadata for %s", filepath)


def load_json_records(stream):
    """Decode a JSON object of records without holding the GIL for the entire catalog."""
    decoder = json.JSONDecoder()
    chunk = 64 * 1024
    buffer = ""
    pos = 0

    def refill(size=chunk):
        nonlocal buffer, pos
        more = stream.read(size)
        buffer = buffer[pos:] + more
        pos = 0
        return bool(more)

    def peek():
        nonlocal pos
        while True:
            pos = json.decoder.WHITESPACE.match(buffer, pos).end()
            if pos < len(buffer):
                return buffer[pos]
            if not refill():
                return ""

    def value():
        nonlocal pos
        size = chunk
        while True:
            try:
                result, pos = decoder.raw_decode(buffer, pos)
                return result
            except json.JSONDecodeError:
                if not refill(size):
                    raise
                size *= 2  # A single unusually large record may span several chunks.

    def read_records():
        nonlocal pos
        if peek() != "{":
            return None
        pos += 1
        records = {}
        if peek() != "}":
            while True:
                if peek() != '"':
                    return None
                key = value()
                if peek() != ":":
                    return None
                pos += 1
                if peek() != "{":
                    return None
                records[key] = value()
                separator = peek()
                if separator == "}":
                    break
                if separator != ",":
                    return None
                pos += 1
        pos += 1
        return records if not peek() else None

    # Preserve the ordinary JSON loader's behavior for other stored shapes
    # and its error reporting for malformed documents.
    records = read_records()
    if records is not None:
        return records
    stream.seek(0)
    return json.load(stream)


def load_metadata_compressed(filepath, encoding='utf-8', name="metadata", *, loader=json.load):
    """Load metadata from compressed version first, fallback to regular file."""

    if os.path.exists(filepath + '.gz'):
        try:
            with gzip.open(filepath + '.gz', 'rt', encoding=encoding) as f:
                return loader(f), True
        except Exception as e:
            print(f"Warning: Failed to load compressed {name}: {e}")
            log_warning("Failed to load compressed %s from %s.gz: %s", name, filepath, e)

    if os.path.exists(filepath):
        with open(filepath, "r", encoding=encoding) as f:
            return loader(f), False

    return None, False


# ---------------------------------------------------------------------------
# Video geometry helpers
# ---------------------------------------------------------------------------

def letterbox_rect(container_w, container_h, video_ar):
    """Return (x, y, w, h) of a `video_ar` (width / height) video centred inside
    a container, matching how mpv letterboxes/pillarboxes the frame it renders.

    `video_ar` must come from the *display* aspect ratio
    (``player.get_display_aspect()``), not from the stored pixel dimensions:
    anamorphic sources store 720x480 whether they display as 4:3 or 16:9.
    A falsy/invalid `video_ar` yields the full container.
    """
    try:
        container_w = int(container_w)
        container_h = int(container_h)
        video_ar = float(video_ar)
    except (TypeError, ValueError):
        return 0, 0, 0, 0
    if container_w <= 0 or container_h <= 0:
        return 0, 0, 0, 0
    if video_ar <= 0:
        return 0, 0, container_w, container_h
    if video_ar >= container_w / container_h:
        # Wider than the container: full width, letterboxed top and bottom.
        vid_w = container_w
        vid_h = int(container_w / video_ar)
        return 0, (container_h - vid_h) // 2, vid_w, vid_h
    # Narrower than the container: full height, pillarboxed left and right.
    vid_h = container_h
    vid_w = int(container_h * video_ar)
    return (container_w - vid_w) // 2, 0, vid_w, vid_h


# ---------------------------------------------------------------------------
# Color conversion helpers
# ---------------------------------------------------------------------------

def interpolate_color(color1, color2, factor=0.3):
    """
    Interpolate between two colors.
    Args:
        color1: Starting color (hex string or color name)
        color2: Ending color (hex string or color name)
        factor: Float between 0.0 and 1.0 (0.0 = color1, 1.0 = color2, 0.5 = halfway)
    Returns:
        Hex color string
    """
    # Convert both colors to RGB using tkinter's color resolution
    rgb1 = color_to_rgb(color1)
    rgb2 = color_to_rgb(color2)

    # Clamp factor between 0 and 1
    factor = max(0.0, min(1.0, factor))

    # Interpolate each RGB component
    r = rgb1[0] + (rgb2[0] - rgb1[0]) * factor
    g = rgb1[1] + (rgb2[1] - rgb1[1]) * factor
    b = rgb1[2] + (rgb2[2] - rgb1[2]) * factor

    return rgb_to_hex((int(r), int(g), int(b)))


def color_to_rgb(color):
    """Convert any color (hex, name, etc.) to RGB tuple using tkinter"""
    try:
        temp_root = None
        tk_root = state.widgets.root
        if tk_root is None:
            temp_root = tk.Tk()
            temp_root.withdraw()  # Hide the temporary window
            widget_parent = temp_root
        else:
            widget_parent = tk_root

        # Create a temporary tkinter widget to resolve color names
        temp_widget = tk.Label(widget_parent)
        # Use winfo_rgb to convert any color format to RGB values (0-65535 range)
        rgb_16bit = temp_widget.winfo_rgb(color)
        temp_widget.destroy()

        if temp_root:
            temp_root.destroy()

        # Convert from 16-bit (0-65535) to 8-bit (0-255) RGB
        return tuple(int(val / 257) for val in rgb_16bit)
    except (tk.TclError, NameError):
        # If color is invalid, try parsing as hex manually
        if isinstance(color, str) and color.startswith('#'):
            hex_color = color.lstrip('#')
            if len(hex_color) == 3:  # Handle short hex like #FFF
                hex_color = ''.join([c * 2 for c in hex_color])
            try:
                return tuple(int(hex_color[i:i + 2], 16) for i in (0, 2, 4))
            except (ValueError, IndexError):
                pass
        return (128, 128, 128)


def rgb_to_hex(rgb):
    """Convert RGB tuple to hex color"""
    return "#{:02x}{:02x}{:02x}".format(int(rgb[0]), int(rgb[1]), int(rgb[2]))


# ---------------------------------------------------------------------------
# Deep-merge helpers
# ---------------------------------------------------------------------------

def deep_merge(base, override):
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            deep_merge(base[key], value)
        elif isinstance(value, list) and isinstance(base.get(key), list) and key == "songs":
            merge_songs_by_slug(base[key], value)
        else:
            base[key] = value


def merge_songs_by_slug(base_songs, override_songs):
    slug_index = {song.get("slug"): song for song in base_songs if isinstance(song, dict)}
    for override_song in override_songs:
        slug = override_song.get("slug")
        if not slug:
            continue
        base_song = slug_index.get(slug)
        if base_song:
            deep_merge(base_song, override_song)
        else:
            base_songs.append(override_song)  # New song, not found in base


# ---------------------------------------------------------------------------
# Season / slug helpers
# ---------------------------------------------------------------------------

def _season_to_tuple(season_str):
    """Convert a season string like 'Fall 2020' to a sortable tuple."""
    try:
        part, year = season_str.split()
        _season_order = {"Winter": 0, "Spring": 1, "Summer": 2, "Fall": 3}
        return (int(year), _season_order.get(part, -1))
    except Exception:
        return (0, -1)  # Very early season so it passes min filters but fails max


def get_song_by_slug(data, slug):
    """Returns the list of artists for the song matching the given slug."""
    for theme in data.get("songs", []):  # Iterate through themes
        if theme["slug"] == slug:  # Find the matching slug
            return theme
    return {}  # Return empty list if no match


def theme_artist_needs_resolution(theme, resolution_status=None):
    """Return whether a blank artist should remain in Missing Artists."""
    intentional_blank = {
        "instrumental_or_score",
        "no_credited_performer",
    }
    return (
        theme.get("artist") == []
        and (
            resolution_status or theme.get("artist_resolution_status")
        ) not in intentional_blank
    )


# ---------------------------------------------------------------------------
# Settings sync / diff helpers
# ---------------------------------------------------------------------------

def sync_with_default(saved, default):
    # First, remove any keys not in the default
    keys_to_remove = [key for key in saved if key not in default]
    for key in keys_to_remove:
        del saved[key]

    # Then, add missing keys and recurse into nested dicts
    for key, default_value in default.items():
        if key not in saved:
            # Deep copy so the caller's dict never aliases the default's
            # nested containers (in-place edits would corrupt the defaults).
            saved[key] = copy.deepcopy(default_value)
        elif isinstance(default_value, dict) and isinstance(saved[key], dict):
            sync_with_default(saved[key], default_value)
        else:
            # Optional: If types mismatch, replace with default
            if not isinstance(saved[key], type(default_value)):
                saved[key] = default_value
    return saved


def fill_missing_defaults(target, default):
    """Recursively add keys from `default` that are missing in `target`,
    mutating `target` in place (deep-copied so nothing aliases the default).
    Unlike sync_with_default it never removes extra keys or replaces values
    whose type differs from the default's. Returns `target`.
    """
    for key, default_value in default.items():
        if key not in target:
            target[key] = copy.deepcopy(default_value)
        elif isinstance(default_value, dict) and isinstance(target[key], dict):
            fill_missing_defaults(target[key], default_value)
    return target


def compute_settings_diff(default, saved):
    """Return a dict containing only the keys in `saved` that differ from `default`.
    Works recursively for nested dicts. If a nested dict has no differing keys, it's omitted.
    """
    if not isinstance(saved, dict) or not isinstance(default, dict):
        return copy.deepcopy(saved) if saved != default else None

    diff = {}
    for key, val in saved.items():
        if key not in default:
            # Key not in default - store it
            diff[key] = copy.deepcopy(val)
            continue
        default_val = default[key]
        if isinstance(val, dict) and isinstance(default_val, dict):
            sub = compute_settings_diff(default_val, val)
            if sub:
                diff[key] = sub
        else:
            if val != default_val:
                diff[key] = copy.deepcopy(val)
    return diff if diff else None


def _load_settings_presets(folder):
    """Load all preset JSON files from a folder, returning {name: diff_dict}."""
    presets = {}
    if not os.path.exists(folder):
        return presets
    for fname in sorted(os.listdir(folder)):
        if fname.endswith(".json"):
            name = fname[:-5]
            try:
                with open(os.path.join(folder, fname), "r", encoding="utf-8") as f:
                    presets[name] = json.load(f)
            except Exception as e:
                print(f"Failed to load preset '{fname}': {e}")
    return presets


def _save_settings_presets(folder, saved_dict, default_dict, update_fn=None, convert_inf=False):
    """Sync all presets in saved_dict to individual JSON files in folder.
    Writes current presets as diffs against default_dict, removes orphan files."""
    os.makedirs(folder, exist_ok=True)
    for name, settings in saved_dict.items():
        if update_fn:
            full = update_fn(settings)
        else:
            full = sync_with_default(copy.deepcopy(settings), default_dict)
        diff = compute_settings_diff(default_dict, full)
        data = diff if diff is not None else {}
        if convert_inf:
            data = convert_infinities_to_markers(data)
        try:
            _atomic_json_write(os.path.join(folder, f"{name}.json"), data, indent=4)
        except Exception as e:
            print(f"Failed to save preset '{name}': {e}")
    # Remove orphan files
    current_names = set(saved_dict.keys())
    for fname in os.listdir(folder):
        if fname.endswith(".json") and fname[:-5] not in current_names:
            try:
                os.remove(os.path.join(folder, fname))
            except Exception:
                pass


# ---------------------------------------------------------------------------
# Misc pure helpers
# ---------------------------------------------------------------------------

def format_seconds(seconds):
    minutes = seconds // 60
    remaining_seconds = seconds % 60
    return f"{minutes:02}:{remaining_seconds:02}"


def parse_timestamp_flexible(timestamp_str):
    """Parse timestamp that can be either 'HH:MM:SS' or 'YYYY-MM-DD HH:MM:SS' format"""
    try:
        # Try full datetime format first
        if len(timestamp_str) > 8:  # Full datetime format
            return datetime.strptime(timestamp_str, '%Y-%m-%d %H:%M:%S')
        else:  # Time-only format - use today's date
            time_part = datetime.strptime(timestamp_str, '%H:%M:%S').time()
            return datetime.combine(datetime.now().date(), time_part)
    except ValueError:
        return datetime.now()


def split_array(arr, parts=2):
    if parts <= 0:
        raise ValueError("Number of parts must be positive")

    avg_len = len(arr) / float(parts)
    output = []
    last = 0.0

    while last < len(arr):
        output.append(arr[int(last):int(last + avg_len)])
        last += avg_len

    return output


def format_slug(slug):
    """Converts OP/ED notation to full text format."""
    if slug.startswith("OP"):
        return f"Opening {slug[2:]}"
    elif slug.startswith("ED"):
        return f"Ending {slug[2:]}"
    return slug  # Return unchanged if it doesn't match


def is_slug_op(slug):
    return slug.startswith("OP")
