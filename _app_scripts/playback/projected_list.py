"""A list the host is browsing on the web host page, shown on the TV so the room can choose together.

The host presses "Show on screen" in the header of the party game, fixed round, YouTube or lightning round list.
The main screen (a TV, or a stream) then shows every entry of that list on a panel in the middle (clear of the
scoreboard at either side): its banner or thumbnail, its title and a line or two about it, with the date for fixed
rounds and videos. It follows the host's scrolling and marks the entry under their mouse, scrolling to keep that in
view (so a list that fits on the host page can still be shown in full), and the fixed round they've tapped. It goes
when the list closes (picking from it closes it too). Only the host page has the button: the desktop app's lists
don't show on the screen.

It sits above the other overlays. The coming-up popup steps aside while it's up and comes back after, and the panel
ends above the info popup at the bottom of the screen when that's up, as the lightning answer overlays do.

Everything is drawn from the host PC's own data. The page sends only the entries' keys, in its order, and the
scroll position as a share of the way down, so the top and bottom of both lists line up; a hovered entry then moves
the screen only as far as it takes to show it.
"""

from collections import Counter, OrderedDict, namedtuple
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import math
import re
import time

from PIL import Image, ImageChops, ImageDraw, ImageOps
import requests

from core.game_state import state
from _app_scripts.file.banners import open_banner
from _app_scripts.playback import image_overlay, osd_text

KINDS = {           # kind: (heading, what the count counts)
    "party": ("PARTY GAMES", "games"),
    "fixed": ("FIXED LIGHTNING ROUNDS", "rounds"),
    "youtube": ("YOUTUBE VIDEOS", "videos"),
    "lightning": ("LIGHTNING ROUNDS", "types"),
}
DETAIL_LINES = {"party": 3, "fixed": 2, "youtube": 1, "lightning": 2}
MOST_KEYS = 500
PANEL_WIDTH = 0.56          # of the screen: the party boards keep within 0.7 so the scoreboard fits at either side
PANEL_HEIGHT = 0.82
FRAME_MS = 33               # between frames while the list glides to where the host scrolled (at least twice
                            # as long as a frame takes, so a big screen never ties up the app)...
IDLE_MS = 250               # ...and while it's still (for thumbnails arriving and the host leaving)
EASE = 0.3                  # each frame goes this share of the way to the host's scroll position
ROW_CACHE = 48
REFRESH_TICKS = 4           # idle ticks between looking again at what's queued or playing (the chips)
INFO_GAP = 0.02             # of the screen height, between the panel and the info popup under it
FOCUS_MARGIN = 0.3          # rows kept between a hovered or tapped entry and the panel's faded edges

Row = namedtuple("Row", "key title details art chip")       # details: paragraphs; art: ("banners", paths) or ("url", url)
Layout = namedtuple("Layout", "u y width height pad header list_top list_h row_w row_h art_w art_h title_px "
                              "detail_px line_h lines")

_kind = None
_keys = []
_rows = []
_refresh = 0
_bottom = None              # where the panel has to end, above the info popup (None when that isn't up)
_sid = None
_fraction = 0.0
_top = 0.0
_pointed = None            # the entry the host tapped (a fixed round, while they choose how to play it)...
_hovered = None             # ...and the one under their mouse: the screen keeps them in view
_anchor = None              # where (in rows) keeping one in view left the list; the host scrolling resets it
_told_rows = None           # how many rows the screen fits, as the host page was last told
_size = None
_overlay = None
_after = None
_dirty = False
_row_images = OrderedDict()
_bases = {}                 # the panel's backing and its edge fades, for the current size and colours
_art_images = OrderedDict()
_thumbnails = {}            # url -> Future of an image (None if it couldn't load)
_settled = set()            # urls whose fetch had finished when the list was last drawn: a new arrival redraws it
_fetcher = ThreadPoolExecutor(max_workers=3, thread_name_prefix="projected-list")


# ── what the list holds ──────────────────────────────────────────────────────

def _date(text):
    """"2026-11-15" from "2026-11-15 00:56:39", "20241009" or an ISO time; "" from anything else."""
    match = re.match(r"(\d{4})-?(\d{2})-?(\d{2})", str(text or ""))
    return "-".join(match.groups()) if match else ""


def _duration(seconds):
    try:
        minutes, secs = divmod(int(float(seconds)), 60)
    except (TypeError, ValueError):
        return ""
    return f"{minutes}:{secs:02}"


def _party_rows(keys):
    from _app_scripts.queue_round.party_session import PartyMode
    modes = {mode.key: mode for mode in PartyMode.registry}
    rows = []
    for key in keys:
        mode = modes.get(key)
        if mode is None or not mode.visible():
            continue
        details = mode.coming_up() if callable(mode.coming_up) else mode.coming_up
        about = " ".join(str(details or "").split("\n\n")[0].split())     # the rules, without the scoring line
        chip = "PLAYING" if mode.active() else "QUEUED" if mode.queued() else None
        title = mode.title + (" (retired)" if mode.retired else "")
        rows.append(Row(key, title, (about,), ("banners", (mode.banner,)), chip))
    return rows


def _fixed_rows(keys):
    rounds = state.playback.fl_rounds_list
    queued = (state.lightning.fixed_lightning_queue or {}).get("name")
    rows = []
    for key in keys:
        try:
            entry = rounds[int(key)]
        except (TypeError, ValueError, IndexError):
            continue
        data = entry.get("data") or {}
        items = data.get("rounds") or []
        modes = Counter(item.get("type") or "regular" for item in items)
        banners = tuple(f"banners/{mode}_lightning_round.webp" for mode, _ in modes.most_common(4))
        facts = [f"{len(items)} round{'' if len(items) == 1 else 's'}", _duration(entry.get("total_duration", 0))]
        if data.get("creator"):
            facts.append(f"by {data['creator']}")
        facts.append(_date(data.get("date_modified") or data.get("date_created")))     # the list's own order
        name = entry.get("name", "")
        rows.append(Row(key, name, (" · ".join(fact for fact in facts if fact), data.get("description") or ""),
                        ("banners", banners or ("banners/regular_lightning_round.webp",)),
                        "QUEUED" if name and name == queued else None))
    return rows


def _youtube_rows(keys):
    from _app_scripts.queue_round.youtube import youtube_control
    metadata = state.metadata.youtube_metadata or {}
    videos, channels = metadata.get("videos", {}), metadata.get("channels", {})
    queued = (state.playback.youtube_queue or {}).get("url")
    rows = []
    for key in keys:
        video = videos.get(key)
        if not video:
            continue
        full = video.get("custom_title") or video.get("title") or ""
        try:
            start, end = float(video.get("start") or 0), float(video.get("end") or video.get("duration") or 0)
        except (TypeError, ValueError):
            start, end = 0, 0
        channel = (channels.get(video.get("channel_id")) or {}).get("name")
        uploaded = _date(video.get("upload_date") or video.get("date_added"))
        facts = " · ".join(fact for fact in (_duration(end - start) if end else "", channel, uploaded) if fact)
        video_id = str(video.get("url") or key)
        thumbnail = (f"https://i.ytimg.com/vi/{video_id}/mqdefault.jpg"      # 320x180: small, and never letterboxed
                     if re.fullmatch(r"[\w-]{11}", video_id) else video.get("thumbnail"))
        rows.append(Row(key, youtube_control.shorten_youtube_title(full).strip() or full, (facts,),
                        ("url", thumbnail) if thumbnail else ("banners", ()), "QUEUED" if key == queued else None))
    return rows


def _lightning_rows(keys):
    from _app_scripts.queue_round.lightning_rounds import lightning_settings
    rows = []
    for key in keys:
        mode = lightning_settings.light_modes.get(key)
        if mode is None:
            continue
        title = "OST" if key == "ost" else key.replace("c. ", "character ").title()
        rows.append(Row(key, title, (mode.get("desc") or "",), ("banners", (f"banners/{key}_lightning_round.webp",)),
                        None))
    return rows


ROWS = {"party": _party_rows, "fixed": _fixed_rows, "youtube": _youtube_rows, "lightning": _lightning_rows}


def rows_for(kind, keys):
    """The rows for a list's keys, in the page's order; keys the PC doesn't know are left out."""
    return ROWS[kind]([key for key in keys[:MOST_KEYS] if isinstance(key, (str, int))])


# ── drawing ──────────────────────────────────────────────────────────────────

def layout(kind, osd_w, osd_h, bottom=None):
    """The panel's measurements; bottom is where it has to end (above the info popup), if anywhere."""
    u = osd_h / 1080
    width = round(min(osd_w * PANEL_WIDTH, osd_h * 1.15))
    y = round(osd_h * (1 - PANEL_HEIGHT) / 2)
    height = round(osd_h * PANEL_HEIGHT)
    pad, header = round(28 * u), round(84 * u)
    art_h = round(100 * u)
    art_w = round(art_h * 16 / 9)
    title_px, detail_px, line_h = round(34 * u), round(25 * u), round(31 * u)
    lines = DETAIL_LINES[kind]
    row_h = max(art_h, round(44 * u) + lines * line_h) + round(18 * u)
    list_top = header + round(10 * u)
    pad = round(16 * u)     # the rows bring their own margin
    if bottom is not None:      # never shorter than a row and a half
        height = max(list_top + pad + round(row_h * 1.5), min(height, round(bottom) - y))
    return Layout(u, y, width, height, pad, header, list_top, height - list_top - pad, width - pad * 2, row_h, art_w,
                  art_h, title_px, detail_px, line_h, lines)


def most_top(count, shape):
    """How far down (in rows) the list can scroll: the last row then sits at the bottom."""
    return max(0.0, count - shape.list_h / shape.row_h)


def _cover(image, width, height):
    return ImageOps.fit(image, (max(1, width), max(1, height)), Image.Resampling.LANCZOS)


def _banner_art(paths, width, height):
    """One banner, two side by side, or up to four in a grid (a fixed round with several lightning types)."""
    images = [image for image in (open_banner(path) for path in paths) if image is not None]
    if not images:
        return None
    if len(images) == 1:
        return _cover(images[0], width, height)
    art = Image.new("RGBA", (width, height))
    if len(images) == 2:
        half = width // 2
        art.paste(_cover(images[0], half, height), (0, 0))
        art.paste(_cover(images[1], width - half, height), (half, 0))
        return art
    images = (images + images[:1])[:4]
    half_w, half_h = width // 2, height // 2
    for i, image in enumerate(images):
        x, y = (i % 2) * half_w, (i // 2) * half_h
        art.paste(_cover(image, width - half_w if i % 2 else half_w, height - half_h if i // 2 else half_h), (x, y))
    return art


def _fetch(url):
    try:
        with requests.get(url, timeout=(3, 6)) as response:
            response.raise_for_status()
            with Image.open(BytesIO(response.content)) as image:
                return image.convert("RGBA")
    except (requests.RequestException, OSError, ValueError):
        return None


def _thumbnail(url):
    """The thumbnail's fetch, started the first time it's wanted (once, on the host PC, not through the tunnel)."""
    future = _thumbnails.get(url)
    if future is None:
        _thumbnails[url] = future = _fetcher.submit(_fetch, url)
    return future


def _ready(spec):
    """Whether a row's art is as loaded as it'll get: banners always are, a thumbnail once its fetch is over."""
    return spec[0] != "url" or (spec[1] in _thumbnails and _thumbnails[spec[1]].done())


def _art(spec, width, height):
    """The art for a row at this size, or None while it loads or if there is none."""
    kind, source = spec
    if kind == "url":
        future = _thumbnail(source)
        image = future.result() if future.done() else None
        if image is None:
            return None
        key = (source, width, height)
        if key not in _art_images:
            _art_images[key] = _cover(image, width, height)
    else:
        key = (tuple(source), width, height)
        if key not in _art_images:
            _art_images[key] = _banner_art(source, width, height)
    _art_images.move_to_end(key)
    while len(_art_images) > 96:
        _art_images.popitem(last=False)
    return _art_images[key]


def _clip(text, font, width, more=False):
    """text cut to fit width, ending in … when cut (or when more is true)."""
    if not more and font.getlength(text) <= width:
        return text
    while text and font.getlength(text + "…") > width:
        text = text[:-1]
    return text.rstrip() + "…"


def _wrap(paragraphs, font, width, most):
    """Up to most lines: each paragraph starts a new line, and the last line ends in … if there's more."""
    lines, more = [], False
    for paragraph in paragraphs:
        words = str(paragraph).split()
        if not words:
            continue
        if len(lines) == most:
            more = True
            break
        line = words[0]
        for word in words[1:]:
            if font.getlength(f"{line} {word}") <= width:
                line = f"{line} {word}"
                continue
            lines.append(line)
            if len(lines) == most:
                more, line = True, None
                break
            line = word
        if line is not None:
            lines.append(line)
        if more:
            break
    lines = [_clip(line, font, width) for line in lines]
    if more and lines:
        lines[-1] = _clip(lines[-1], font, width, more=True)
    return lines


def _row_image(row, shape, background, ink, mid, marked=False):
    """One row: the art at the left, the title (with a QUEUED or PLAYING chip) and the details beside it, in a frame
    when it's the one the host tapped."""
    from _app_scripts.queue_round.party_stage import _fit, _width
    u = shape.u
    margin = round(12 * u)      # room inside the frame that marks a tapped row
    image = Image.new("RGBA", (shape.row_w, shape.row_h))
    draw = ImageDraw.Draw(image)
    if marked:
        gap = round(3 * u)
        draw.rounded_rectangle((0, gap, shape.row_w - 1, shape.row_h - gap), round(14 * u), fill=(*ink[:3], 36),
                               outline=ink, width=max(2, round(3 * u)))
    art_y = (image.height - shape.art_h) // 2
    art = _art(row.art, shape.art_w, shape.art_h)
    radius = round(10 * u)
    if art is None:         # loading, or a video YouTube no longer has: a play mark in an empty frame
        draw.rounded_rectangle((margin, art_y, margin + shape.art_w - 1, art_y + shape.art_h - 1), radius,
                               fill=(*mid[:3], 70))
        cx, cy, r = margin + shape.art_w / 2, art_y + shape.art_h / 2, shape.art_h * .2
        draw.polygon([(cx - r * .7, cy - r), (cx + r, cy), (cx - r * .7, cy + r)], fill=mid)
    else:
        mask = Image.new("L", (shape.art_w, shape.art_h), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, shape.art_w - 1, shape.art_h - 1), radius, fill=255)
        image.paste(art, (margin, art_y), ImageChops.multiply(mask, art.getchannel("A")))
    x = margin + shape.art_w + round(24 * u)
    width = shape.row_w - x - margin
    top = (image.height - round(44 * u) - shape.lines * shape.line_h) // 2
    chip_font = osd_text._get_ass_font(max(8, round(20 * u)), bold=True)
    chip_w = (chip_font.getlength(row.chip) + round(24 * u)) if row.chip and chip_font else 0
    font, title = _fit(row.title, shape.title_px, round(shape.title_px * .72), width - chip_w - (round(12 * u) if chip_w else 0))
    draw.text((x, top), title, font=font, fill=ink)
    if chip_w:
        cx = x + _width(font, title) + round(12 * u)
        chip_h = round(30 * u)
        cy = top + round((shape.title_px * 1.15 - chip_h) / 2)
        draw.rounded_rectangle((cx, cy, cx + chip_w, cy + chip_h), chip_h // 2, fill=ink)
        draw.text((cx + chip_w / 2, cy + chip_h / 2), row.chip, font=chip_font, fill=(*background[:3], 255),
                  anchor="mm")
    detail_font = osd_text._get_ass_font(max(8, shape.detail_px), bold=False)
    y = top + round(44 * u)
    for line in _wrap(row.details, detail_font, width, shape.lines):
        draw.text((x, y), line, font=detail_font, fill=mid)
        y += shape.line_h
    return image


def _base(kind, count, shape, background, ink, mid):
    """The panel without its rows: the backing, the heading, the count and the rule under them (kept between frames)."""
    from _app_scripts.queue_round.party_stage import _fit
    key = ("base", kind, count, shape, background, ink, mid)
    if key not in _bases:
        u = shape.u
        panel = Image.new("RGBA", (shape.width, shape.height))
        draw = ImageDraw.Draw(panel)
        draw.rounded_rectangle((0, 0, shape.width - 1, shape.height - 1), round(26 * u), fill=background)
        heading, counted = KINDS[kind]
        side = shape.pad + round(12 * u)       # in line with the rows' art
        font, heading = _fit(heading, round(40 * u), round(28 * u), shape.width * .68)
        draw.text((side, shape.header / 2 + round(6 * u)), heading, font=font, fill=ink, anchor="lm")
        count_font = osd_text._get_ass_font(max(8, round(28 * u)), bold=False)
        draw.text((shape.width - side, shape.header / 2 + round(6 * u)), f"{count} {counted}",
                  font=count_font, fill=mid, anchor="rm")
        draw.line((side, shape.header, shape.width - side, shape.header), fill=mid, width=max(1, round(2 * u)))
        if not count:
            draw.text((shape.width / 2, shape.list_top + round(60 * u)), "Nothing to show", font=count_font,
                      fill=mid, anchor="mm")
        _bases.clear()
        _bases[key] = panel
    return _bases[key]


def _fades(shape, background):
    """Bands of the panel colour that rows fade into at the top and bottom of the list, while there's more there."""
    key = ("fades", shape, background)
    if key not in _bases:
        height = max(1, round(30 * shape.u))
        ramp = Image.linear_gradient("L").resize((shape.row_w, height)).point(lambda a: round(a * background[3] / 255))
        bottom = Image.new("RGBA", (shape.row_w, height), (*background[:3], 0))
        bottom.putalpha(ramp)
        _bases[key] = (bottom.transpose(Image.Transpose.FLIP_TOP_BOTTOM), bottom)
    return _bases[key]


def render(kind, rows, osd_size, top, focus=None, bottom=None):
    """The panel image and where it goes: top is how far down the list is, in rows; focus is the marked entry's key."""
    from _app_scripts.queue_round.party_stage import _mid_ink, _panel_colors
    shape = layout(kind, *osd_size, bottom)
    u = shape.u
    background, ink = _panel_colors()
    mid = _mid_ink()
    panel = _base(kind, len(rows), shape, background, ink, mid).copy()

    first = max(0, math.floor(top))
    last = min(len(rows), math.ceil(top + shape.list_h / shape.row_h) + 1)
    end = shape.list_top + shape.list_h
    for index in range(first, last):
        row = rows[index]
        marked = focus is not None and row.key == focus
        key = (kind, row, index, shape, background, ink, mid, _ready(row.art), marked)
        image = _row_images.get(key)
        if image is None:
            image = _row_images[key] = _row_image(row, shape, background, ink, mid, marked)
        _row_images.move_to_end(key)
        y = shape.list_top + round((index - top) * shape.row_h)
        clip_top, clip_bottom = max(0, shape.list_top - y), min(image.height, end - y)      # inside the list area
        if clip_bottom > clip_top:
            panel.alpha_composite(image, (shape.pad, y + clip_top), (0, clip_top, image.width, clip_bottom))
    while len(_row_images) > ROW_CACHE:
        _row_images.popitem(last=False)
    _settled.update(row.art[1] for row in rows if row.art[0] == "url" and _ready(row.art))

    ceiling = most_top(len(rows), shape)
    fade_top, fade_bottom = _fades(shape, background)
    if top > .01:
        panel.alpha_composite(fade_top, (shape.pad, shape.list_top))
    if top < ceiling - .01:
        panel.alpha_composite(fade_bottom, (shape.pad, end - fade_bottom.height))
    if ceiling > 0:
        draw = ImageDraw.Draw(panel)
        track_x = shape.width - round(12 * u)
        visible = shape.list_h / shape.row_h
        y0 = shape.list_top + shape.list_h * (top / len(rows))
        y1 = shape.list_top + shape.list_h * min(1, (top + visible) / len(rows))
        draw.line((track_x, shape.list_top, track_x, end), fill=(*mid[:3], 90), width=max(2, round(4 * u)))
        draw.line((track_x, y0, track_x, y1), fill=ink, width=max(2, round(6 * u)))
    return panel, ((osd_size[0] - shape.width) // 2, shape.y)


# ── showing it ───────────────────────────────────────────────────────────────

def visible():
    return _kind is not None


def toggle_show_queue_on_screen():
    """Show Queue On Screen: the web host page's queue lists (lightning rounds, YouTube, fixed rounds and party
    games) go up on the screen as they open. The page does that; the list's own button still shows or hides it."""
    state.controls.show_queue_on_screen = not state.controls.show_queue_on_screen
    print("Show Queue On Screen: " + str(state.controls.show_queue_on_screen))
    from _app_scripts.bonus import answers
    answers._push_web_toggles()


def show(kind, keys, sid=None, fraction=0.0):
    """Show a list from the host page; keys are its entries' keys in the page's order."""
    global _kind, _keys, _rows, _sid, _pointed, _hovered, _top, _dirty, _told_rows
    if kind not in KINDS or not isinstance(keys, list):
        return False
    if _kind is None:
        _coming_up().step_aside()
    _kind, _keys, _sid, _pointed, _hovered, _top = kind, keys[:MOST_KEYS], sid, None, None, None
    _told_rows = None       # a page showing a list again (or another) is told afresh
    _rows = rows_for(kind, _keys)
    _row_images.clear()
    scroll(fraction, sid)
    _dirty = True
    _schedule(0)
    return True


def scroll(fraction, sid=None):
    """The host scrolled their list: fraction is how far down it is, from 0 (top) to 1 (bottom)."""
    global _fraction, _anchor
    if _kind is None or (sid is not None and _sid is not None and sid != _sid):
        return
    try:
        value = float(fraction)
    except (TypeError, ValueError):
        return
    if math.isfinite(value):
        _fraction, _anchor = min(1.0, max(0.0, value)), None
        _schedule(0)


def point(key, sid=None):
    """Mark the entry the host tapped (a fixed round, while they choose how to play it); None clears it."""
    global _pointed, _dirty
    if _kind is None or (sid is not None and _sid is not None and sid != _sid):
        return
    _pointed = key if isinstance(key, (str, int)) else None
    _dirty = True
    _schedule(0)


def hover(key, sid=None):
    """Mark the entry under the host's mouse, and scroll to it if it's out of view; None clears the mark."""
    global _hovered, _dirty
    if _kind is None or (sid is not None and _sid is not None and sid != _sid):
        return
    _hovered = key if isinstance(key, (str, int)) else None
    _dirty = True
    _schedule(0)


def _focus():
    """The marked entry: the tapped one, else the hovered one."""
    return _pointed if _pointed is not None else _hovered


def keep_in_view(top, index, shape, count):
    """The nearest scroll position (in rows) to top that shows the row at index whole, clear of the faded edges."""
    visible = shape.list_h / shape.row_h
    margin = min(FOCUS_MARGIN, max(0.0, (visible - 1) / 2))
    top = min(max(top, index + 1 + margin - visible), index - margin)
    return min(max(top, 0.0), most_top(count, shape))


def hide(sid=None):
    global _kind, _keys, _rows, _sid, _overlay, _after, _pointed, _hovered, _anchor, _size, _bottom, _told_rows
    if sid is not None and _sid is not None and sid != _sid:
        return
    was_up = _kind is not None
    if _after is not None:
        try:
            state.widgets.root.after_cancel(_after)
        except Exception:
            pass
        _after = None
    if _overlay is not None:
        try:
            _overlay.remove()
        except Exception:
            pass
        _overlay = None
    _kind, _keys, _rows, _sid, _pointed, _hovered, _anchor, _size, _bottom = None, [], [], None, None, None, None, None, None
    _told_rows = None
    _row_images.clear()
    _bases.clear()
    _settled.clear()
    if was_up:
        _coming_up().come_back()


def _coming_up():
    from _app_scripts.playback import coming_up_ui
    return coming_up_ui


def _above_info_popup(size):
    """Where the panel has to end to stay clear of the info popup at the bottom, or None when that isn't up."""
    try:
        from _app_scripts.information import information_popup
        bounds = information_popup.get_title_popup_bounds(size)
    except Exception:
        return None
    return bounds[1] - round(size[1] * INFO_GAP) if bounds else None


def _top_overlay():
    """The list's image overlay, on the highest free id: mpv draws them in id order, so it sits over any board."""
    return image_overlay.Overlay(state.widgets.player._p, top=True)


def _schedule(delay):
    global _after
    if _kind is None:
        return
    root = state.widgets.root
    if _after is not None:
        if delay:
            return
        try:
            root.after_cancel(_after)
        except Exception:
            pass
    _after = root.after(delay, _tick)


def _host_left():
    from _app_scripts.file.web_server import web_server
    return _sid is not None and not web_server.host_connected(_sid)


def _tell_rows(shape):
    """Tell the host page how many entries the screen fits at once, when that changes: on a touch screen, where
    there's no hovering to bring entries into view, the page cuts its list to about as many so it scrolls."""
    global _told_rows
    rows = round(shape.list_h / shape.row_h, 2)
    if _sid is None or rows == _told_rows:
        return
    _told_rows = rows
    from _app_scripts.file.web_server import web_server
    web_server.push_projected_rows(_sid, rows)


def _tick():
    global _after, _top, _size, _dirty, _overlay, _rows, _refresh, _bottom, _anchor
    _after = None
    if _kind is None:
        return
    if _host_left():
        hide()
        return
    size = osd_text.get_osd_size()
    if not all(size):
        _schedule(IDLE_MS)
        return
    if size != _size:
        _size, _dirty = size, True
        _row_images.clear()
    bottom = _above_info_popup(size)
    if bottom != _bottom:
        _bottom, _dirty = bottom, True
    _refresh = (_refresh + 1) % REFRESH_TICKS
    if not _refresh:        # something queued or started since: the chips change
        rows = rows_for(_kind, _keys)
        if rows != _rows:
            _rows, _dirty = rows, True
    shape = layout(_kind, *size, _bottom)
    _tell_rows(shape)
    target = min(_anchor, most_top(len(_rows), shape)) if _anchor is not None else _fraction * most_top(len(_rows), shape)
    focus = _focus()
    index = next((i for i, row in enumerate(_rows) if row.key == focus), None) if focus is not None else None
    if index is not None:   # move only as far as it takes to show it, and stay there when the mouse moves off
        target = _anchor = keep_in_view(target, index, shape, len(_rows))
    if _top is None:        # just shown: start where the host's list is
        _top = target
    moving = abs(target - _top) > .002
    _top = _top + (target - _top) * EASE if moving else target
    arrived = any(row.art[0] == "url" and row.art[1] not in _settled and _ready(row.art) for row in _rows)
    took = 0.0
    if moving or arrived or _dirty:
        _dirty = False
        started = time.perf_counter()
        try:
            image, position = render(_kind, _rows, size, _top, _focus(), _bottom)
            if _overlay is None:
                _overlay = _top_overlay()
            _overlay.update(image, pos=position)
        except Exception as error:
            print(f"Projected list error: {error}")
        took = time.perf_counter() - started
    _schedule(max(FRAME_MS, round(took * 2000)) if moving else IDLE_MS)
