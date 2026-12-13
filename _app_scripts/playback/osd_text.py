"""mpv OSD text primitives and shared ASS font/color helpers."""

from core.game_state import state

# name -> osd-overlay ID (60-79) while the label is up; clearing a label frees its ID for another name
_floating_text_osd_alloc = {}
FLOATING_OSD_IDS = range(60, 80)

# PIL font caches for accurate ASS text-width measurement.
_ass_font_cache = {}
_ass_font_cache_regular = {}
_ass_font_cache_narrow = {}
_ass_font_cache_narrow_bold = {}
_courier_font_cache = {}

floating_windows = {}  # name -> osd_id (int); tracks active floating text OSD slots
_floating_render_state = {}  # name -> inputs of the last submitted label

_MUTED_ICON = "🔇"
_countdown_value = None
_countdown_position = "top right"
_countdown_inverse = False
_countdown_muted = False


def osd_command(*args):
    """Send a raw osd-overlay command to the mpv player (no-op on failure).

    Shared by every OSD overlay module; reads the live player from
    ``state.widgets`` so callers need no injection.

    Uses command_async so the calling (Tk) thread never waits on the mpv
    core — the peek/slice overlay issues one of these per 50ms tick, and a
    synchronous command blocks for the duration of any core stall
    (seek/load/buffering). mpv still executes async commands in send order.
    """
    try:
        p = state.widgets.player._p
        try:
            p.command_async(*args)
        except AttributeError:
            p.command(*args)
    except Exception:
        pass


def get_osd_size():
    """Use observed dimensions so quiz redraws cannot block on mpv queries."""
    player = state.widgets.player
    try:
        width, height = player.get_osd_size()
    except (AttributeError, TypeError):
        width, height = player._p.osd_width, player._p.osd_height
    return int(width or 0), int(height or 0)


def invalidate_text_overlays():
    """Allow labels to be resubmitted after mpv resets its OSD surface."""
    _floating_render_state.clear()


def set_countdown(value=None, position="top right", inverse=False):
    """Create, update, or remove the countdown overlay."""
    global _countdown_value, _countdown_position, _countdown_inverse
    if state.config.inverted_positions:
        position = "top left"

    _countdown_value = value
    _countdown_position = position
    _countdown_inverse = inverse

    # Lazy imports: osd_text is a low-level OSD primitive; bonus and the web
    # server sit above (or alongside) it, so reach them at call time.
    import _app_scripts.file.web_server.web_server as web_server
    import _app_scripts.bonus.bonus as bonus
    if bonus.guessing_extra and value is not None and web_server.is_running():
        try:
            web_server.push_timer(float(value), paused=True)
        except (TypeError, ValueError):
            pass
    _render_countdown()


def set_countdown_muted(muted=False):
    """Show a mute badge in the countdown slot, preserving any timer value."""
    global _countdown_muted
    _countdown_muted = bool(muted)
    _render_countdown()


def _render_countdown():
    value = _countdown_value
    if _countdown_muted:
        value = (
            f"{value}  {_MUTED_ICON}"
            if value is not None and value != ""
            else _MUTED_ICON
        )
    set_floating_text(
        "Countdown",
        value,
        position=_countdown_position,
        inverse=_countdown_inverse,
    )


def bottom_info(value=None, size=80, width_max=0.7, inverse=False):
    set_floating_text("Bottom Info", value, position="bottom center", size=size, width_max=width_max, inverse=inverse)


def top_info(value=None, size=80, width_max=0.7, inverse=False, wrap=False):
    set_floating_text("Top Info", value, position="top center", size=size,
                      width_max=width_max, inverse=inverse, wrap=wrap)


def is_top_info_visible():
    """Return True when the shared top-center info label is currently drawn."""
    return "Top Info" in floating_windows


def _get_courier_font(px):
    """Return a PIL ImageFont for Courier New Bold at px pixels, cached."""
    if px not in _courier_font_cache:
        from PIL import ImageFont

        font = None
        for path in ["C:/Windows/Fonts/courbd.ttf", "C:/Windows/Fonts/cour.ttf", "C:/Windows/Fonts/lucon.ttf"]:
            try:
                font = ImageFont.truetype(path, px)
                break
            except Exception:
                pass
        _courier_font_cache[px] = font
    return _courier_font_cache[px]


def _get_ass_font(fs, bold=True, narrow=False):
    """Return a PIL ImageFont for Arial at fs pixels, cached across calls."""
    if narrow:
        cache = _ass_font_cache_narrow_bold if bold else _ass_font_cache_narrow
        if fs not in cache:
            from PIL import ImageFont

            font = None
            paths = (
                ["C:/Windows/Fonts/arialnb.ttf", "C:/Windows/Fonts/arialn.ttf", "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/arial.ttf"]
                if bold
                else ["C:/Windows/Fonts/arialn.ttf", "C:/Windows/Fonts/arialnb.ttf", "C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"]
            )
            for path in paths:
                try:
                    font = ImageFont.truetype(path, fs)
                    break
                except Exception:
                    pass
            cache[fs] = font
        return cache[fs]

    cache = _ass_font_cache if bold else _ass_font_cache_regular
    if fs not in cache:
        from PIL import ImageFont

        font = None
        paths = ["C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/arial.ttf"] if bold else ["C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"]
        for path in paths:
            try:
                font = ImageFont.truetype(path, fs)
                break
            except Exception:
                pass
        cache[fs] = font
    return cache[fs]


def _get_floating_osd_id(name):
    """The osd-overlay ID (60-79) this label is drawn with, taking the lowest free one if it has none; None if
    all 20 are taken. Labels give theirs back when cleared, so names that come and go (every party game has
    its own) don't use them up over a long session."""
    osd_id = _floating_text_osd_alloc.get(name)
    if osd_id is None:
        taken = set(_floating_text_osd_alloc.values())
        osd_id = next((candidate for candidate in FLOATING_OSD_IDS if candidate not in taken), None)
        if osd_id is not None:
            _floating_text_osd_alloc[name] = osd_id
    return osd_id


def _color_str_to_ass_bgr(color_str):
    """Convert a Tkinter color string to an ASS BBGGRR hex string."""
    try:
        r16, g16, b16 = state.widgets.root.winfo_rgb(color_str)
        r, g, b = r16 >> 8, g16 >> 8, b16 >> 8
    except Exception:
        r, g, b = 255, 255, 255
    return f"{b:02X}{g:02X}{r:02X}"


def _measured(text):
    """Text as libass lays it out, for measuring with PIL: a hard space (\\h) is a space."""
    return text.replace("\\h", " ")


def _ass_wrap_text(text, fs, max_w, bold=True):
    """Word-wrap text into lines that fit within max_w OSD pixels at font size fs."""
    words = text.split()
    if not words:
        return [""]
    fnt = _get_ass_font(fs, bold=bold)
    lines, current_words, current_w = [], [], 0
    try:
        sp_w = round(fnt.getlength(" ")) if fnt else round(fs * 0.25)
    except AttributeError:
        sp_w = fnt.getsize(" ")[0] if fnt else round(fs * 0.25)
    for word in words:
        try:
            word_w = round(fnt.getlength(_measured(word))) if fnt else round(len(_measured(word)) * fs * 0.52)
        except AttributeError:
            word_w = fnt.getsize(_measured(word))[0] if fnt else round(len(_measured(word)) * fs * 0.52)
        gap = sp_w if current_words else 0
        if current_words and current_w + gap + word_w > max_w:
            lines.append(" ".join(current_words))
            current_words = [word]
            current_w = word_w
        else:
            current_words.append(word)
            current_w += gap + word_w
    if current_words:
        lines.append(" ".join(current_words))
    return lines


def _fit_floating_text(text, osd_w, osd_h, size, width_max, wrap):
    """Shrink a label until it fits; return (font size, padding, lines, text height)."""
    source_lines = text.split("\n")
    modifier = min(osd_w / 2560, osd_h / 1440)
    fs = max(10, round(size * modifier * 1.6))
    pad = max(6, round(osd_h * 0.01))
    max_px = osd_w * width_max

    def _metrics(f):
        # Wrap each paragraph separately so authored line breaks survive.
        lines = (
            [line for paragraph in source_lines
             for line in _ass_wrap_text(paragraph, f, max(1, max_px - pad * 2))]
            if wrap else source_lines
        )
        font = _get_ass_font(f)
        if font is not None:
            try:
                widths = []
                for line in lines:
                    bbox = font.getbbox(_measured(line) or " ")
                    widths.append(bbox[2] - bbox[0])
                tw = max(widths, default=f)
            except AttributeError:
                tw = max((font.getsize(_measured(line) or " ")[0] for line in lines), default=f)
        else:
            max_line_len = max(len(_measured(line)) for line in lines)
            tw = round(max_line_len * f * 0.52)
        th = round(len(lines) * f * (1.2 if wrap else 1.0))
        return tw, th, lines

    text_w, text_h, lines = _metrics(fs)
    while fs > 10 and (
        text_w + pad * 2 > max_px
        or (wrap and text_h + pad * 2 > osd_h * 0.25)
    ):
        fs -= 1
        text_w, text_h, lines = _metrics(fs)
    return fs, pad, lines, text_h


def measure_floating_text(value, size=80, width_max=0.7, wrap=False, osd_size=None):
    """Return how far a top or bottom label reaches into the OSD, margin included."""
    osd_w, osd_h = osd_size or get_osd_size()
    if value is None or value == "" or not osd_w or not osd_h:
        return 0
    fs, pad, lines, text_h = _fit_floating_text(str(value), osd_w, osd_h, size, width_max, wrap)
    margin = max(4, round(10 * min(osd_w / 2560, osd_h / 1440)))
    bord_bg = max(pad, round(fs * 0.17))
    return margin + (bord_bg if len(lines) > 1 else 0) + text_h + bord_bg


def set_floating_text(name, value, position="top right", size=80, width_max=0.7, inverse=False, align="center", wrap=False):
    """Show an OSD label, optionally wrapping within a quarter of the OSD height."""
    is_empty = (
        value is None
        or value == ""
        or (isinstance(value, str) and value == "0")
        or (isinstance(value, int) and value < 0)
    )

    if is_empty:
        _floating_render_state.pop(name, None)
        _floating_text_osd_alloc.pop(name, None)
        if name in floating_windows:
            osd_id = floating_windows.pop(name)
            try:
                osd_command("osd-overlay", osd_id, "none", "", 0, 0, 0, "no")
            except Exception:
                pass
        return

    try:
        osd_w, osd_h = get_osd_size()
    except Exception:
        return
    if not osd_w or not osd_h:
        return

    osd_id = _get_floating_osd_id(name)
    if osd_id is None:          # every label slot is up: skip this one rather than fail whatever is drawing
        from core.app_logging import get_logger

        get_logger().warning("No floating text slot free for %r (in use: %s)", name, sorted(_floating_text_osd_alloc))
        return
    floating_windows[name] = osd_id

    text = str(value)
    render_state = (
        id(state.widgets.player), osd_id, text, osd_w, osd_h,
        position, size, width_max, inverse, align, wrap,
        state.colors.OVERLAY_TEXT_COLOR, state.colors.OVERLAY_BACKGROUND_COLOR,
        state.colors.INVERSE_OVERLAY_TEXT_COLOR, state.colors.INVERSE_OVERLAY_BACKGROUND_COLOR,
    )
    if _floating_render_state.get(name) == render_state:
        return

    modifier = min(osd_w / 2560, osd_h / 1440)
    fs, pad, lines, _text_h = _fit_floating_text(text, osd_w, osd_h, size, width_max, wrap)
    num_lines = len(lines)
    ass_text = "\\N".join(lines)
    wrap_tag = "\\q2" if wrap else ""

    if inverse:
        text_bgr = _color_str_to_ass_bgr(state.colors.INVERSE_OVERLAY_TEXT_COLOR)
        bg_bgr = _color_str_to_ass_bgr(state.colors.INVERSE_OVERLAY_BACKGROUND_COLOR)
    else:
        text_bgr = _color_str_to_ass_bgr(state.colors.OVERLAY_TEXT_COLOR)
        bg_bgr = _color_str_to_ass_bgr(state.colors.OVERLAY_BACKGROUND_COLOR)

    margin = max(4, round(10 * modifier))
    bord_bg = max(pad, round(fs * 0.17))

    if "left" in position:
        tx, col = margin + bord_bg, 0
    elif "right" in position:
        tx, col = osd_w - margin - bord_bg, 2
    else:
        tx, col = osd_w // 2, 1
    v_inset = bord_bg if num_lines > 1 else 0
    if "top" in position:
        ty, row = margin + v_inset, 0
    elif "bottom" in position:
        ty, row = osd_h - margin - v_inset, 2
    else:
        ty, row = osd_h // 2, 1
    text_an = [[7, 8, 9], [4, 5, 6], [1, 2, 3]][row][col]

    bg_alpha = "33"
    ass_payload = (
        f"{{\\an{text_an}\\pos({tx},{ty})"
        f"\\1c&H{bg_bgr}&\\1a&H{bg_alpha}&"
        f"\\3c&H{bg_bgr}&\\3a&H{bg_alpha}&"
        f"\\bord{bord_bg}\\shad0\\fs{fs}\\b1{wrap_tag}}}{ass_text}\n"
        f"{{\\an{text_an}\\pos({tx},{ty})"
        f"\\1c&H{text_bgr}&\\1a&H00&"
        f"\\bord0\\shad0"
        f"\\fs{fs}\\b1{wrap_tag}}}{ass_text}"
    )

    try:
        osd_command("osd-overlay", osd_id, "ass-events", ass_payload, osd_w, osd_h, 3, "no")
        _floating_render_state[name] = render_state
    except Exception as e:
        print(f"Floating text OSD error ({name}): {e}")
