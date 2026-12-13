"""End-of-session OSD: 'Thanks for playing!' message with session breakdown and slide-in animation."""

import re
import time
from collections import Counter
from datetime import datetime
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

from _app_scripts.file import session_stats
from _app_scripts.information import information_popup
from core.app_logging import log_exception
from core.game_state import state
import _app_scripts.file.metadata.metadata_display as metadata_display
import _app_scripts.playlists.infinite as infinite
import _app_scripts.playback.osd_text as osd_text
import _app_scripts.file.scoreboard_control as scoreboard_control
# bonus.answers imports this module back; `import ... as` binds the module
# object so call-time attribute access stays cycle-safe.
import _app_scripts.bonus.answers as bonus_answers

# ---------------------------------------------------------------------------
# Module-owned state
# ---------------------------------------------------------------------------
end_message_window = None    # True = OSD visible, None = hidden
_end_msg_img_overlay = None
_end_msg_anim_after = None

DEFAULT_END_SESSION_MESSAGE = "THANKS FOR\nPLAYING!♥"

# Re-export for backwards compatibility with code that read it on session_end
get_op_ed_counts = session_stats.get_op_ed_counts

_FIRST_TIME_PLAYS_MIN_HISTORY = 1000

_EMOJI_RUNS = re.compile(
    r"([\U0001f000-\U0001faff\u2600-\u27bf\ufe0e\ufe0f\u200d]+)"
)


@lru_cache(maxsize=32)
def _get_end_message_emoji_font(size):
    for path in ("C:/Windows/Fonts/seguiemj.ttf", "C:/Windows/Fonts/seguisym.ttf"):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            pass
    return None


def _end_message_text_runs(text, font, size, with_emoji=False):
    """Measure runs with the same fonts used to draw the centered message."""
    parts = _EMOJI_RUNS.split(text) if with_emoji else [text]
    runs = []
    for index, part in enumerate(parts):
        if not part:
            continue
        # Preserve the existing plain heart used by the default end message.
        emoji_font = (
            _get_end_message_emoji_font(size)
            if index % 2 and part != "♥" else None
        )
        run_font = emoji_font or font
        try:
            width = run_font.getlength(part)
        except AttributeError:
            width = len(part) * size / 2
        runs.append((part, run_font, width, emoji_font is not None))
    return runs

# ---------------------------------------------------------------------------
# End-session entry point
# ---------------------------------------------------------------------------
def end_session():
    if not end_message_window:
        from _app_scripts.queue_round import party

        state.controls.video_stopped = True
        party.end_after_round()
    else:
        state.controls.video_stopped = False
    toggle_end_message()
    scoreboard_control.send_command("end")


# ---------------------------------------------------------------------------
# Canvas rendering
# ---------------------------------------------------------------------------
def _get_first_time_plays():
    """Calculate the end-card count from existing history without recording state.

    A theme is new this session when all its regular playlist occurrences can
    be accounted for by existing regular session entries. Multiple occurrences
    still contribute one theme. Session logs have no playlist origin, so a
    manual replay of a historical theme can be indistinguishable from a
    playlist play; do not create tracking fields to resolve that ambiguity.
    """
    playlist = state.metadata.playlist
    if (
        not playlist.get("infinite")
        or not playlist.get("name")
        or not infinite.get_infinite_settings().get("show_first_time_plays_on_end_card", True)
    ):
        return None

    played = playlist.get("playlist", [])[:playlist.get("current_index", -1) + 1]
    regular_history = [entry for entry in played if not entry.startswith("[L]")]
    if len(regular_history) < _FIRST_TIME_PLAYS_MIN_HISTORY:
        return None

    session_counts = Counter()
    for entry in session_stats.session_data:
        if (
            entry.get("type", "theme") != "theme"
            or entry.get("lightning_mode")
            or entry.get("fixed_playlist")
            or not entry.get("filename")
        ):
            continue
        identity = {"mal": entry.get("id"), "slug": entry.get("slug")}
        session_counts[metadata_display._file_play_key(
            entry["filename"], identity if identity["mal"] and identity["slug"] else None
        )] += 1
    if not session_counts:
        return None

    # Match the play tracker's identity across sources, versions and shared-file
    # references. Resolve each distinct playlist entry only once for this render.
    keys = {}
    history_counts = Counter()
    for entry in regular_history:
        if entry not in keys:
            keys[entry] = metadata_display._file_play_key(entry)
        history_counts[keys[entry]] += 1
    if not session_counts.keys() & history_counts.keys():
        return None
    return sum(
        count <= session_counts[key]
        for key, count in history_counts.items()
    )


def _get_end_msg_layout():
    try:
        osd_size = osd_text.get_osd_size()
    except Exception:
        return None
    if not all(osd_size):
        return None
    return osd_size, information_popup.get_title_popup_bounds(osd_size), state.config.inverted_positions


def _end_msg_build_canvas(y_top, layout=None):
    """Build a full OSD RGBA canvas with the end-session stats box at y_top."""
    layout = layout or _get_end_msg_layout()
    if layout is None:
        return None
    (osd_w, osd_h), popup_bounds, inverted_positions = layout
    root = state.widgets.root
    modifier = min(osd_w / 2560, osd_h / 1440)
    margin = max(4, round(10 * modifier))
    pad = max(8,  round(25 * modifier))
    vertical_pad = max(6, round(18 * modifier))
    gap = max(1,  round(5  * modifier))
    sep = max(1,  round(2  * modifier))

    def _fs(pt):
        return max(8, round(pt * modifier * 1.4))

    def _party_row(name, count):
        return ("text", f"{count} {name.upper()} ROUND{'S' if count != 1 else ''}", 35, False)

    # Gather stats
    summary = session_stats.get_session_summary_counts()
    total_played = summary["themes_played"]
    opening_count = summary["opening_count"]
    ending_count = summary["ending_count"]
    lightning_count = summary["lightning_count"]
    fixed_playlist_count = summary["fixed_playlist_count"]
    youtube_count = summary["youtube_count"]
    party_counts = summary.get("party_counts") or {"Storyteller": summary.get("storyteller_count", 0),
                                                   "Timeline": summary.get("timeline_count", 0)}
    first_time_plays = _get_first_time_plays()

    end_session_txt = state.config.end_session_txt
    raw_msg  = end_session_txt.replace("\\n", "\n") if end_session_txt else DEFAULT_END_SESSION_MESSAGE
    safe_msg = raw_msg.replace("\U0001f90d", "♥").replace("❤️", "♥").replace("❤", "♥")

    dt_str   = datetime.now().strftime("%b %d, %Y")
    date_str = f"GUESS THE ANIME! {dt_str.upper()}"

    try:
        sd     = datetime.strptime(session_stats.session_start_time, '%Y-%m-%d_%H-%M')
        t0_str = sd.strftime("%#I:%M %p")
        dur    = datetime.now() - sd
    except Exception:
        t0_str = "N/A"
        dur    = None
    is_dst   = time.daylight and time.localtime().tm_isdst
    tz_name  = time.tzname[1 if is_dst else 0]
    tz_abbr  = ''.join(w[0].upper() for w in tz_name.split())
    t1_str   = datetime.now().strftime("%#I:%M %p")
    time_txt = f"{t0_str} - {t1_str} {tz_abbr}"
    if dur:
        time_txt += f" [{dur.seconds // 3600}h {(dur.seconds // 60) % 60}m]"

    top_series_name, top_series_count = session_stats.get_top_series_from_session(session_stats.session_data)
    top_artists,     top_artist_count = session_stats.get_top_artists_from_session(session_stats.session_data)

    # Row definitions: (kind, text, pt, bold)
    # kind: "msg" | "text" | "sep"
    rows = []
    for line in safe_msg.split("\n"):
        rows.append(("msg",  line,         90, True))
    rows.append(("sep",  None,              sep, False))
    rows.append(("text", date_str,          35, True))
    rows.append(("text", time_txt,          30, False))
    rows.append(("sep",  None,              sep, False))
    rows.append(("text", "SESSION BREAKDOWN:", 40, True))
    rows.append(("text", f"{total_played} THEMES PLAYED", 55, True))
    rows.append(("text", f"{opening_count} OPENINGS  •  {ending_count} ENDINGS", 35, False))
    if first_time_plays is not None:
        rows.append(("text", f"{first_time_plays} FIRST-TIME PLAY{'S' if first_time_plays != 1 else ''}", 35, False))
    if lightning_count:
        rows.append(("text", f"{lightning_count} LIGHTNING ROUND{'S' if lightning_count != 1 else ''}", 35, False))
    if fixed_playlist_count:
        rows.append(("text", f"{fixed_playlist_count} FIXED PLAYLIST{'S' if fixed_playlist_count != 1 else ''}", 35, False))
    played = {name: count for name, count in party_counts.items() if count}
    party_row_start = len(rows)
    rows.extend(_party_row(name, count) for name, count in played.items())
    party_row_end = len(rows)
    if youtube_count:
        rows.append(("text", f"{youtube_count} YOUTUBE VIDEO{'S' if youtube_count != 1 else ''}", 35, False))
    if top_series_name:
        rows.append(("sep",  None,          sep, False))
        rows.append(("text", "MOST PLAYED SERIES:", 35, True))
        rows.append(("text", f"{top_series_name} ({top_series_count})", 28, False))
    if top_artists:
        rows.append(("sep",  None,          sep, False))
        artist_header = "MOST PLAYED ARTIST:" if len(top_artists) == 1 else "MOST PLAYED ARTISTS:"
        rows.append(("text", artist_header, 35, True))
        for artist in top_artists:
            rows.append(("text", f"{artist} ({top_artist_count})", 28, False))

    def _row_advance(index, kind, size):
        # Large multi-line messages need less leading than the smaller stats rows.
        if kind == "msg" and index + 1 < len(rows) and rows[index + 1][0] == "msg":
            return round(size * 0.82) + gap
        return size + gap

    horizontal_squeeze = 0.95

    def _box_left(width):
        return margin if inverted_positions else osd_w - width - margin

    def _measure_rows():
        text_rows = {}
        max_text_w = round(osd_w * 0.28)
        total_h = 2 * vertical_pad
        for index, (kind, text, pt, bold) in enumerate(rows):
            size = _fs(pt)
            total_h += _row_advance(index, kind, size)
            if kind in ("msg", "text") and text:
                # Use the same Arial family on every machine.
                font = osd_text._get_ass_font(size, bold=bold, narrow=False)
                if font:
                    runs = _end_message_text_runs(text, font, size, with_emoji=kind == "msg")
                    width = round(sum(run[2] for run in runs))
                    text_rows[index] = (font, runs, width)
                    max_text_w = max(max_text_w, width)

        box_w = max(1, min(round(osd_w * 0.52), max_text_w + 2 * pad))
        squeezed_w = round(box_w * horizontal_squeeze)
        box_x = _box_left(squeezed_w)
        bottom = osd_h - margin
        if popup_bounds:
            popup_left, popup_top, popup_right, _ = popup_bounds
            if box_x < popup_right and popup_left < box_x + squeezed_w:
                bottom = min(bottom, popup_top - gap)
        return text_rows, box_w, total_h, bottom

    text_rows, box_w, total_h, bottom = _measure_rows()
    if len(played) > 1 and margin + total_h > bottom:
        rows[party_row_start:party_row_end] = [_party_row("Party Game", sum(played.values()))]
        text_rows, box_w, total_h, bottom = _measure_rows()

    # Colours
    try:
        r16, g16, b16 = root.winfo_rgb(state.colors.OVERLAY_BACKGROUND_COLOR)
        bg_r, bg_g, bg_b = r16 >> 8, g16 >> 8, b16 >> 8
        r16, g16, b16 = root.winfo_rgb(state.colors.OVERLAY_TEXT_COLOR)
        fg_r, fg_g, fg_b = r16 >> 8, g16 >> 8, b16 >> 8
    except Exception:
        bg_r, bg_g, bg_b = 0,   0,   0
        fg_r, fg_g, fg_b = 255, 255, 255

    # Render box sprite once (origin at 0,0) then paste onto full canvas at y_top.
    # This lets the animation loop skip re-rendering text every frame.
    sprite = Image.new("RGBA", (box_w, total_h), (0, 0, 0, 0))
    sdraw  = ImageDraw.Draw(sprite)
    sdraw.rectangle([0, 0, box_w - 1, total_h - 1], fill=(bg_r, bg_g, bg_b, 210))

    cy = vertical_pad
    for index, (kind, _, pt, _) in enumerate(rows):
        size = _fs(pt)
        if kind == "sep":
            sdraw.rectangle([pad, cy, box_w - pad - 1, cy + size - 1],
                            fill=(fg_r, fg_g, fg_b, 200))
        elif index in text_rows:
            fnt, runs, tw = text_rows[index]
            tx = (box_w - tw) // 2
            for part, run_font, width, colored in runs:
                ty = cy
                if colored:
                    # Arial and Segoe UI Emoji have different ascenders.
                    ty += fnt.getmetrics()[0] - run_font.getmetrics()[0]
                sdraw.text((tx, ty), part, font=run_font,
                           fill=(fg_r, fg_g, fg_b, 255), embedded_color=colored)
                tx += width
        cy += _row_advance(index, kind, size)

    # Preserve the full breakdown even if the combined layout is still too tall.
    fitted_h = max(1, min(total_h, bottom - margin))
    fitted_w = max(1, round(box_w * horizontal_squeeze * fitted_h / total_h))
    sprite = sprite.resize((fitted_w, fitted_h), Image.LANCZOS)
    _end_msg_build_canvas._sprite = sprite
    _end_msg_build_canvas._box_x = _box_left(fitted_w)
    _end_msg_build_canvas._bottom = bottom
    _end_msg_build_canvas._osd_size = (osd_w, osd_h)

    return _end_msg_composite_canvas(y_top)


def _end_msg_composite_canvas(y_top):
    """Paste the rendered box within its available space during the slide."""
    canvas = Image.new("RGBA", _end_msg_build_canvas._osd_size, (0, 0, 0, 0))
    sprite = _end_msg_build_canvas._sprite
    visible_h = _end_msg_build_canvas._bottom - y_top
    if visible_h > 0:
        if visible_h < sprite.height:
            sprite = sprite.crop((0, 0, sprite.width, visible_h))
        canvas.paste(sprite, (_end_msg_build_canvas._box_x, y_top))
    return canvas


def _end_msg_slide_cancel():
    global _end_msg_anim_after
    root = state.widgets.root
    if _end_msg_anim_after is not None:
        try:
            root.after_cancel(_end_msg_anim_after)
        except Exception:
            pass
        _end_msg_anim_after = None


def _end_msg_slide_in():
    global _end_msg_img_overlay
    player = state.widgets.player
    root = state.widgets.root
    _end_msg_slide_cancel()
    if _get_end_msg_layout() is None:
        return

    duration = 15.0         # seconds — slow credits-style reveal
    t0       = time.perf_counter()

    if _end_msg_img_overlay is None:
        _end_msg_img_overlay = player._p.create_image_overlay()

    last_layout = None
    last_y = None

    def _step():
        global _end_msg_anim_after
        nonlocal last_layout, last_y
        if not end_message_window:
            return
        t = min(1.0, (time.perf_counter() - t0) / duration)
        layout = _get_end_msg_layout()
        if layout is not None:
            (osd_w, osd_h), _, _ = layout
            margin = max(4, round(10 * min(osd_w / 2560, osd_h / 1440)))
            y = round(osd_h + (margin - osd_h) * t)
            if layout != last_layout or y != last_y:
                canvas = _end_msg_build_canvas(y, layout) if layout != last_layout else _end_msg_composite_canvas(y)
                try:
                    _end_msg_img_overlay.update(canvas)
                except Exception:
                    pass
                else:
                    last_layout, last_y = layout, y

        if t < 1.0:
            _end_msg_anim_after = root.after(15, _step)
        else:
            _end_msg_anim_after = root.after(250, _step)   # check for size and popup changes

    _step()


def toggle_end_message(speed=500):
    """Toggles the 'Thanks for playing!' message with detailed stats."""
    global end_message_window, _end_msg_img_overlay
    try:
        if end_message_window:
            _end_msg_slide_cancel()
            if _end_msg_img_overlay is not None:
                try:
                    _end_msg_img_overlay.remove()
                except Exception:
                    pass
                _end_msg_img_overlay = None
            end_message_window = None
            bonus_answers._push_web_toggles()
            return

        end_message_window = True
        _end_msg_slide_in()
        session_stats.save_session_history(create_text_file=True, silent=False)
        session_stats.publish_final_session_history()
        bonus_answers._push_web_toggles()
    except Exception as e:
        log_exception("Error displaying end session message")
        print("Error displaying end session message:", e)
