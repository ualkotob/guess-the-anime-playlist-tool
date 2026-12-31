"""The TV board shared by the party games (Storyteller, Timeline), drawn in the lightning-round style.

Text uses the shared osd_text label slots: the header at top centre, the
countdown at top right, status at bottom centre and the round number at
bottom right. Cards are one image overlay at the native OSD size, styled like
the Characters round (black tiles, white borders, caption strips, Arial Bold).
The backdrop is a solid ASS fill like the blind screen, one colour per turn.
"""

from collections import OrderedDict
from concurrent.futures import Future, ThreadPoolExecutor
import colorsys
from contextlib import contextmanager
from io import BytesIO
import math
import random
import re
import time

from PIL import Image, ImageColor, ImageDraw, ImageFont, ImageOps
import requests

from core.game_state import state
from _app_scripts.file import player_colors
from _app_scripts.playback import image_overlay, osd_text, progress_bar
from _app_scripts.queue_round.party_game import EXTEND_SECONDS, TOKEN_MOVE_TIME, TOKEN_WAIT, token_flight, token_step
from _app_scripts.queue_round.party_sounds import PartySounds


BACKDROP_OSD_ID = 49      # free slot below the lightning layers (50-59)
LABEL_SIZE = 80           # same size as top_info / bottom_info / round number
HEADER_WIDTH = 0.7
INFO_WIDTH = 0.6
SAFE_WIDTH = 0.7          # keep the board inside the header width so the scoreboard fits at either side
TOKEN_ROWS = 2            # rows of named vote tokens the band under each card always has room for
TOKEN_PX = 0.12           # token text size as a share of the card width
SQUARE_SIDE = 0.16        # a crowded card's tokens: coloured squares with initials, as a share of the card width
SQUARE_GAP = 0.03
SQUARE_COLUMNS = 5        # how many squares fit across a card at those sizes
RECAP_CHIP_AT = 0.5       # round scores: when the +PTS chips start popping in
RECAP_CHIP_STEP = 0.12    # ...one row after another
RECAP_SLIDE_AT = 1.7      # when totals count up and rows slide to their new places
RECAP_SLIDE_TIME = 1.0
RECAP_DONE = RECAP_SLIDE_AT + RECAP_SLIDE_TIME

COVER_RETRY = 4.0         # seconds before a cover that failed to load is tried again
TILE_FILL = (0, 0, 0, 230)
TILE_EDGE = (255, 255, 255, 230)
EMPTY_FILL = (0, 0, 0, 90)
EMPTY_EDGE = (255, 255, 255, 110)
CAPTION_FILL = (0, 0, 0, 205)
WHITE = (255, 255, 255, 255)
MUTED = (255, 255, 255, 150)
TICK_GREEN = (60, 200, 90, 255)
EXTEND_BADGE = 1.8        # seconds the "+15 SEC" badge stays up under the countdown when the host adds time
LABEL_INK = (255, 255, 255, 190)    # "BY", "VOTES" and the like before name chips
PANEL_ALPHA = 204         # 80% opaque, like the coming-up and info popups
IMAGE_ASPECT = 0.7        # cover width / height
CAPTION_RATIO = 0.2       # caption band height / card width
# Fonts for text Arial can't draw, like a player's name in Japanese: the first that has every character Arial
# lacks draws the whole text, at the same size.
FALLBACK_FONTS = ("C:/Windows/Fonts/YuGothB.ttc", "C:/Windows/Fonts/malgunbd.ttf", "C:/Windows/Fonts/msyhbd.ttc",
                  "C:/Windows/Fonts/Nirmala.ttc", "C:/Windows/Fonts/seguisym.ttf")
CARD_ASPECT = 1 / (1 / IMAGE_ASPECT + CAPTION_RATIO)


class Art:
    __slots__ = ("image", "cache_key")

    def __init__(self, image):
        self.image = image
        # Tiles can outlive the source art. Keep a unique token without retaining the full image.
        self.cache_key = object()


def _fetch_cover(url):
    try:
        with requests.get(url, timeout=(3, 5), stream=True) as response:
            response.raise_for_status()
            data = BytesIO()
            for chunk in response.iter_content(65536):
                data.write(chunk)
                if data.tell() > 6 * 1024 * 1024:
                    return None
        data.seek(0)
        with Image.open(data) as image:
            image = ImageOps.exif_transpose(image)
            image.thumbnail((900, 1300))
            return Art(image.convert("RGBA"))
    except (requests.RequestException, OSError, ValueError):
        return None


_font_files = {}          # (path, px) -> font, or None if the file won't load
_missing_glyph = {}       # path -> how a character the font hasn't got draws
_has_glyph = {}           # (path, character) -> whether the font draws it


def _font_file(path, px):
    key = (path, px)
    if key not in _font_files:
        try:
            _font_files[key] = ImageFont.truetype(path, px)
        except OSError:
            _font_files[key] = None
    return _font_files[key]


def _glyph(font, char):
    image = Image.new("L", (font.size * 2, font.size * 2))
    ImageDraw.Draw(image).text((0, 0), char, font=font, fill=255)
    return image.tobytes()


def _draws(path, char):
    """Whether the font file has char: a character it hasn't got draws as its missing-glyph box."""
    key = (path, char)
    if key not in _has_glyph:
        font = _font_file(path, 32)
        if font is not None and path not in _missing_glyph:
            _missing_glyph[path] = _glyph(font, "\uffff")
        _has_glyph[key] = font is not None and (char.isspace() or _glyph(font, char) != _missing_glyph[path])
    return _has_glyph[key]


def _for_text(font, text):
    """font, or the same size of a fallback font when it can't draw all of text."""
    text = str(text)
    if font is None or text.isascii() or not getattr(font, "path", None):
        return font
    missing = {char for char in text if not _draws(font.path, char)}
    if not missing:
        return font
    for path in FALLBACK_FONTS:
        if all(_draws(path, char) for char in missing):
            return _font_file(path, font.size) or font
    return font


def _font(px, text=""):
    return _for_text(osd_text._get_ass_font(max(8, int(px)), bold=True), text)


def _width(font, text):
    font = _for_text(font, text)
    return font.getlength(text) if font else len(text) * 8


# Symbols the board's font doesn't have (they'd draw as empty boxes): stars read as gaps, the rest are decoration.
_SYMBOLS = str.maketrans({"☆": " ", "★": " ", "♪": "", "♫": "", "♥": "", "♡": "", "❤": "", "✿": ""})


def _drawable(text):
    """Text the board's font can draw: "Yu☆Gi☆Oh!" becomes "Yu Gi Oh!"."""
    text = str(text)
    if not any(char in text for char in "☆★♪♫♥♡❤✿"):
        return text
    return " ".join(text.translate(_SYMBOLS).split())


def _fit(text, px, min_px, width):
    """Shrink, then ellipsize, so text fits in width; return (font, text)."""
    text = _drawable(text)
    px = int(px)
    font = _font(px, text)
    while px > min_px and _width(font, text) > width:
        px -= max(1, px // 12)
        font = _font(px, text)
    if _width(font, text) <= width:
        return font, text
    while text and _width(font, text + "…") > width:
        text = text[:-1]
    return font, (text.rstrip() + "…") if text else ""


def _rich_words(text):
    """Split text with **bold** spans into words, each a list of (text, bold) runs (so "**clue**." stays one word)."""
    words, runs, buffer, bold = [], [], "", False
    for token in re.split(r"(\*\*| )", text):
        if token in ("**", " "):
            if buffer:
                runs.append((buffer, bold))
                buffer = ""
            if token == "**":
                bold = not bold
            elif runs:
                words.append(runs)
                runs = []
        else:
            buffer += token
    if buffer:
        runs.append((buffer, bold))
    return words + [runs] if runs else words


def _rich_lines(text, px, width):
    """Wrap **bold**-marked text to width: lines of words, each word a list of (text, bold) runs."""
    fonts = {False: osd_text._get_ass_font(max(8, int(px)), bold=False), True: _font(px)}
    space = _width(fonts[False], " ")
    lines, line, used = [], [], 0
    for word in _rich_words(text):
        size = sum(_width(fonts[bold], part) for part, bold in word)
        if line and used + space + size > width:
            lines.append(line)
            line, used = [], 0
        used += (space if line else 0) + size
        line.append(word)
    return (lines + [line] if line else lines), fonts, space


def _draw_rich_line(draw, x, y, line, fonts, space, fill):
    for word in line:
        for part, bold in word:
            draw.text((x, y), part, font=fonts[bold], fill=fill)
            x += _width(fonts[bold], part)
        x += space


def _rgb(color, fallback):
    try:
        r, g, b = state.widgets.root.winfo_rgb(color)
        return r >> 8, g >> 8, b >> 8
    except Exception:
        try:
            return ImageColor.getrgb(color)[:3]
        except (ValueError, TypeError, AttributeError):
            return fallback


_page_colors = None     # the player page's panel colours while pictures for it are drawn: (plain, inverse) pairs


@contextmanager
def page_colors(panel, ink, inverse_panel, inverse_ink):
    """Draw panels in these colours, opaque, instead of the settings' overlay colours: for pictures shown on the
    player page, which has colours of its own."""
    global _page_colors
    previous = _page_colors
    _page_colors = (((*panel, 255), (*ink, 255)), ((*inverse_panel, 255), (*inverse_ink, 255)))
    try:
        yield
    finally:
        _page_colors = previous


def _panel_colors(inverse=False):
    if _page_colors is not None:
        return _page_colors[bool(inverse)]
    colors = state.colors
    if inverse:
        bg = _rgb(colors.INVERSE_OVERLAY_BACKGROUND_COLOR, (255, 255, 255))
        fg = _rgb(colors.INVERSE_OVERLAY_TEXT_COLOR, (0, 0, 0))
    else:
        bg = _rgb(colors.OVERLAY_BACKGROUND_COLOR, (0, 0, 0))
        fg = _rgb(colors.OVERLAY_TEXT_COLOR, (255, 255, 255))
    return (*bg, PANEL_ALPHA), (*fg, 255)


def _mid_ink():
    """The settings' middle colour, between the panels' background and their text: for quieter things on a panel
    (an empty star, a rule, a line still to come), so they show up whatever colours are set."""
    background, ink = _panel_colors()
    blend = tuple(round(back + (front - back) * .6) for back, front in zip(background[:3], ink[:3]))
    color = None if _page_colors is not None else getattr(state.colors, "MIDDLE_OVERLAY_BACKGROUND_COLOR", None)
    return (*(_rgb(color, blend) if color else blend), 255)


def _smooth(t):
    """Ease in and out over 0..1, clamped."""
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def _turn_color(game_id, turn):
    """A steady mid-tone backdrop per turn, like the blind screen's random fill."""
    rng = random.Random(f"{game_id}:{turn}")
    r, g, b = colorsys.hsv_to_rgb(rng.random(), rng.uniform(.45, .7), rng.uniform(.42, .6))
    return round(r * 255), round(g * 255), round(b * 255)


def _grid(count, area, aspect, gap, max_height=None):
    """Lay out count tiles of width/height aspect in centred rows; return (w, h, positions)."""
    x0, y0, x1, y1 = area
    width, height = x1 - x0, y1 - y0
    best = (0, 1, 1)
    for columns in range(1, count + 1):
        rows = math.ceil(count / columns)
        tile_w = min((width - gap * (columns - 1)) / columns, (height - gap * (rows - 1)) / rows * aspect)
        if max_height:
            tile_w = min(tile_w, max_height * aspect)
        if tile_w > best[0]:
            best = (tile_w, columns, rows)
    tile_w, columns, rows = best
    tile_w = max(1, int(tile_w))
    tile_h = max(1, int(tile_w / aspect))
    top = y0 + (height - (rows * tile_h + (rows - 1) * gap)) // 2
    positions = []
    for index in range(count):
        row, column = divmod(index, columns)
        in_row = min(columns, count - row * columns)
        left = x0 + (width - (in_row * tile_w + (in_row - 1) * gap)) // 2
        positions.append((left + column * (tile_w + gap), top + row * (tile_h + gap)))
    return tile_w, tile_h, positions


def _need_more(view):
    missing = view["min_players"] - view["active_players"]
    return f"NEED {missing} MORE PLAYER{'S' if missing > 1 else ''}" if missing > 0 else None


def countdown_text(view):
    """Seconds left, worded like the lightning rounds' answer screen between rounds and at the end."""
    remaining = view["remaining"]
    if remaining is None:
        return None
    seconds = math.ceil(remaining)
    if view["phase"] == "finished" or view.get("last_turn"):
        return f"end in...{seconds}"
    if view["phase"] == "recap" or view.get("between"):      # between rounds
        return f"next in...{seconds}"
    if view["phase"] == "lobby":                             # the host has started the game
        return f"start in...{seconds}"
    return seconds


class PartyStage:
    HEADER = "Party"            # osd_text label slots, one set per game
    INFO = "Party Info"
    TURN = "Party Turn"
    RULES = ()                  # the lobby's "how to play" lines; **text** is drawn bold
    SCORING = ()
    CLOCKED_PHASES = ()         # animations running from the game's pause-aware phase timer
    SOUNDS = ()                 # the effects this board plays (party_sounds names), made in the background as it opens

    def __init__(self, player):
        self.player = player
        self.overlay = None
        self.workers = ThreadPoolExecutor(max_workers=4, thread_name_prefix="party-art")
        self.art = OrderedDict()
        self.fetched_at = {}        # cover url -> when it was last fetched, to retry ones that failed
        self.tiles = OrderedDict()
        self.hitboxes = []
        self.zoom = None
        self.scene = None
        self.scene_start = 0.0
        headless = getattr(player, "headless", False)   # drawing the rules' pictures off screen (party_rules_book)
        self.sounds = PartySounds(() if headless else self.SOUNDS)
        self.frame_sound = None     # (effect, beat) for the frame on the TV
        self.tokens_end = float("inf")  # when the vote tokens finish flying to where they voted
        self.join_url = ""          # set by the session: the address players open to join
        self.saved_colors = {}      # set by the session: name -> {"bg", "text"} chosen on the scoreboard or web
        self.color_cache = {}
        self.strip = None           # where the vote tokens wait, between the board and the bottom label
        self.extensions_seen = None     # the game's count of the host adding time, as last seen...
        self.extended_at = None         # ...and when it last went up: the "+15 SEC" badge's start
        self.paint_key = None
        self.backdrop_key = None
        if headless:        # the screen is left as it is
            self.force_window = "no"
            return
        option = player._p.force_window
        self.force_window = "yes" if option is True else option or "no"
        player._p.command("set", "force-window", "immediate")
        progress_bar.clear_progress_bar()

    def provide(self, key, image):
        """Hand the board an image made in memory (a censored cover, say) under a "memory:" key, as cards'
        "cover"; it's never fetched."""
        job = Future()
        job.set_result(Art(image.convert("RGBA")))
        self.art[key] = job
        self.art.move_to_end(key)

    def preload(self, cards):
        urls = dict.fromkeys(card["cover"] for card in cards)
        now = time.monotonic()
        for url in urls:
            job = self.art.get(url)
            if url.startswith("memory:"):       # provided, not fetched: just keep it
                if job is not None:
                    self.art.move_to_end(url)
                continue
            failed = job is not None and job.done() and (job.cancelled() or job.result() is None)
            if job is not None and not (failed and now - self.fetched_at.get(url, 0) > COVER_RETRY):
                self.art.move_to_end(url)
            else:       # not fetched yet, or a fetch that failed (a slow connection, say) gets another try
                self.art[url] = self.workers.submit(_fetch_cover, url)
                self.art.move_to_end(url)
                self.fetched_at[url] = now
        while len(self.art) > max(72, len(urls) * 2):
            _, future = self.art.popitem(last=False)
            future.cancel()

    def covers_loaded(self, view):
        """How many of the covers this frame needs have loaded, or None while some are still loading (a failed one
        counts as done until it's tried again)."""
        jobs = [self.art.get(card["cover"]) for card in self._cover_cards(view) if card.get("cover")]
        if not all(job is not None and job.done() for job in jobs):
            return None
        return sum(not job.cancelled() and job.result() is not None for job in jobs)

    def _art(self, card):
        job = self.art.get(card["cover"])
        return job.result() if job is not None and job.done() and not job.cancelled() else None

    def _fitted(self, art, width, height, fast=False):
        if fast:    # animation frames: a new size every frame, so skip LANCZOS and the cache
            scale = min(width / art.image.width, height / art.image.height)
            size = (max(1, round(art.image.width * scale)), max(1, round(art.image.height * scale)))
            return art.image.resize(size, Image.Resampling.BILINEAR)
        key = (art.cache_key, width, height)
        tile = self.tiles.get(key)
        if tile is None:
            tile = ImageOps.contain(art.image, (max(1, width), max(1, height)), Image.Resampling.LANCZOS)
            self.tiles[key] = tile
            if len(self.tiles) > 120:
                self.tiles.popitem(last=False)
        return tile

    def close(self):
        self.sounds.stop()
        osd_text.set_countdown()
        progress_bar.clear_progress_bar()
        for name in (self.HEADER, self.INFO, self.TURN):
            osd_text.set_floating_text(name, None)
        osd_text.osd_command("osd-overlay", BACKDROP_OSD_ID, "none", "", 0, 0, 0, "no")
        try:
            if self.overlay is not None:
                self.overlay.remove()
        finally:
            self.workers.shutdown(wait=False, cancel_futures=True)
            self.player._p.command("set", "force-window", self.force_window)

    def click(self, x, y):
        if self.zoom is not None:
            self.zoom = None
            self.paint_key = None
            return True
        for (left, top, right, bottom), card in self.hitboxes:
            if left <= x <= right and top <= y <= bottom:
                self.zoom = card
                self.paint_key = None
                return True
        return False

    def _card(self, canvas, x, y, w, h, *, card=None, caption=None, caption_inverse=False, caption_colors=None,
              number=None, tag=None, plate=None, plate_colors=None,
              face_down=False, empty=False, thick=False, fast=False, wrap=2):
        """A card tile; wrap lets a title too long for one readable line take up to that many lines."""
        draw = ImageDraw.Draw(canvas)
        border = self.border * (2 if thick else 1)
        caption_h = round(w * CAPTION_RATIO) if caption is not None else 0
        draw.rectangle((x, y, x + w - 1, y + h - 1), fill=EMPTY_FILL if empty else TILE_FILL)
        ix, iy = x + border, y + border
        iw, ih = w - 2 * border, h - 2 * border - caption_h
        if card is not None:
            art = self._art(card)
            if art is not None:
                tile = self._fitted(art, iw, ih, fast)
                canvas.alpha_composite(tile, (ix + (iw - tile.width) // 2, iy + (ih - tile.height) // 2))
            else:
                lines = osd_text._ass_wrap_text(card["title"], max(10, iw // 9), iw * .85)[:4]
                font = _font(max(10, iw // 9))
                draw.multiline_text((ix + iw / 2, iy + ih / 2), "\n".join(lines), font=font,
                                    fill=MUTED, anchor="mm", align="center")
        elif face_down and ih > 10 and iw > 10:     # (a card mid-flip can be a sliver)
            inset = max(3, iw // 12)
            draw.rectangle((ix + inset, iy + inset, ix + iw - inset - 1, iy + ih - inset - 1),
                           outline=(255, 255, 255, 90), width=max(1, border // 2))
            draw.text((ix + iw / 2, iy + ih / 2), "?", font=_font(ih * .42), fill=(255, 255, 255, 235), anchor="mm")
        if number is not None:
            font = _font(max(12, iw * .16))
            size = round(font.size * 1.45)
            draw.rectangle((ix, iy, ix + size, iy + size), fill=(0, 0, 0, 255))
            draw.text((ix + size / 2, iy + size / 2), str(number), font=font, fill=WHITE, anchor="mm")
        if plate:       # the owner's name, large across the top of the art
            plate_h = max(14, round(iw * .22))
            fill, ink = plate_colors or ((0, 0, 0, 235), WHITE)
            draw.rectangle((ix, iy, ix + iw - 1, iy + plate_h), fill=fill)
            font, text = _fit(plate, plate_h * .62, 8, iw - 2 * max(4, border))
            draw.text((ix + iw / 2, iy + plate_h / 2), text, font=font, fill=ink, anchor="mm")
        if tag:
            font, text = _fit(tag, max(10, iw * .1), 8, iw - 2 * max(4, border))
            tag_h = round(font.size * 1.5)
            draw.rectangle((ix, iy, ix + round(_width(font, text)) + font.size, iy + tag_h), fill=(255, 255, 255, 240))
            draw.text((ix + font.size / 2, iy + tag_h / 2), text, font=font, fill=(0, 0, 0, 255), anchor="lm")
        if caption is not None and caption_h > 4:
            top = y + h - border - caption_h
            fill, ink = caption_colors or (((255, 255, 255, 235), (0, 0, 0, 255)) if caption_inverse else (CAPTION_FILL, WHITE))
            width = iw - 2 * max(4, border)
            lines = self._caption_lines(caption, caption_h, width, wrap) if wrap > 1 else None
            if lines:       # a long title on more lines: the band grows up over the bottom of the cover
                px, rows = lines
                line_h = round(px * 1.12)
                band = min(max(caption_h, len(rows) * line_h + round(caption_h * .25)), round(ih * .4) + caption_h)
                top = y + h - border - band
                draw.rectangle((x + border, top, x + w - border - 1, y + h - border - 1), fill=fill)
                first = top + (band - len(rows) * line_h) / 2 + line_h / 2
                for index, row in enumerate(rows):
                    draw.text((x + w / 2, first + index * line_h), row, font=_font(px, row), fill=ink, anchor="mm")
                draw.rectangle((x, y, x + w - 1, y + h - 1), outline=EMPTY_EDGE if empty else TILE_EDGE, width=border)
                return
            draw.rectangle((x + border, top, x + w - border - 1, y + h - border - 1), fill=fill)
            font, text = _fit(caption, caption_h * .5, max(9, caption_h * .28), width)
            draw.text((x + w / 2, top + caption_h / 2), text, font=font, fill=ink, anchor="mm")
        draw.rectangle((x, y, x + w - 1, y + h - 1), outline=EMPTY_EDGE if empty else TILE_EDGE, width=border)

    @staticmethod
    def _caption_rows(text, px, width, most=2):
        """(font size, lines) for a line of a caption meant to be px tall: one line if it only has to shrink a little,
        otherwise up to `most` larger lines (shortened if even that can't fit it)."""
        lines = PartyStage._caption_lines(text, px * 2, width, most)
        if lines is not None:
            return lines
        font, fitted = _fit(text, px, max(9, px * .56), width)
        return font.size, [fitted]

    @staticmethod
    def _caption_lines(caption, caption_h, width, most=2):
        """(font size, lines) for a title that only fits one line in a small font, on up to `most` larger
        lines; None when one line is fine."""
        caption = _drawable(caption)
        font, text = _fit(caption, caption_h * .5, max(9, caption_h * .28), width)
        if text == caption and font.size >= caption_h * .38:
            return None
        for px in range(round(caption_h * .46), max(8, round(caption_h * .26)) - 1, -1):
            rows = osd_text._ass_wrap_text(caption, px, width)
            if len(rows) <= most and all(_width(_font(px), row) <= width for row in rows):
                return px, rows
        px = max(8, round(caption_h * .26))     # still too long: cut the lines to fit
        rows = osd_text._ass_wrap_text(caption, px, width)
        head, rest = rows[:most - 1], " ".join(rows[most - 1:])
        return px, [_fit(row, px, px, width)[1] for row in head] + ([_fit(rest, px, px, width)[1]] if rest else [])

    def _token_rows(self, names, px, width, max_rows, cap=None, labels=None):
        """Wrap name tokens into centred rows: [[(voter, label, chip width)]], or None past max_rows.

        cap limits each token's width; a longer name is shortened with an ellipsis when drawn.
        labels gives a token other text than the name (like "Aiko +3").
        """
        font, gap = _font(px), max(2, round(px * .3))
        labels = labels or {}
        rows, line, used = [], [], 0
        for name in names:
            label = labels.get(name, name)
            chip_w = min(cap or width, width, round(_width(font, label)) + px)
            if line and used + gap + chip_w > width:
                rows.append(line)
                line, used = [], 0
                if len(rows) == max_rows:
                    return None
            line.append((name, label, chip_w))
            used += (gap if used else 0) + chip_w
        rows.append(line)
        return rows

    @staticmethod
    def _names_ratio(rows):
        """Height of rows of name tokens, per card width."""
        return TOKEN_PX * (1.5 * rows + .3 * (rows + 1))

    @staticmethod
    def _band_ratio(max_voters):
        """Height of the token band under a card, per card width: two rows of names, or every vote as squares."""
        squares = SQUARE_GAP + math.ceil(max(1, max_voters) / SQUARE_COLUMNS) * (SQUARE_SIDE + SQUARE_GAP)
        return max(PartyStage._names_ratio(TOKEN_ROWS), squares)

    def _token_layout(self, x, top, w, band, names, labels=None):
        """Where a card's vote tokens sit, in the band under the card: [(voter or None, label, rect)].

        Names as large as the band allows, then long names shortened to share rows; only a card
        too crowded for that gets coloured squares with initials instead.
        """
        if not names:
            return []
        rows = None
        for px in range(max(9, round(w * TOKEN_PX)), max(8, round(w * TOKEN_PX * .7)) - 1, -1):
            chip_h, gap = round(px * 1.5), max(2, round(px * .3))
            rows = self._token_rows(names, px, w, max(1, band // (chip_h + gap)), labels=labels)     # a gap above each row
            if rows is not None:
                break
        if rows is None:
            # Split the rows evenly and shorten the longest names, while a few letters of each still fit.
            max_rows = max(1, band // (chip_h + gap))
            per_row = math.ceil(len(names) / max_rows)
            cap = (w - gap * (per_row - 1)) // per_row
            if cap >= px * 4:
                rows = self._token_rows(names, px, w, max_rows, cap, labels)
        if rows is None:
            chip_h, gap = max(8, round(w * SQUARE_SIDE)), max(2, round(w * SQUARE_GAP))
            columns = max(1, (w + gap) // (chip_h + gap))
            room = columns * max(1, band // (chip_h + gap))
            labels = [(name, name[:1]) for name in names]
            if len(labels) > room:      # only when the board is too small to keep room for every vote
                labels = labels[:room - 1] + [(None, f"+{len(names) - room + 1}")]
            rows = [[(name, label, chip_h) for name, label in labels[i:i + columns]]
                    for i in range(0, len(labels), columns)]
        placed = []
        for row_index, row in enumerate(rows):
            left = x + (w - sum(c[2] for c in row) - gap * (len(row) - 1)) // 2
            y = top + gap + row_index * (chip_h + gap)
            for name, label, chip_w in row:
                placed.append((name, label, (left, y, left + chip_w, y + chip_h)))
                left += chip_w + gap
        return placed

    def _tokens(self, draw, x, top, w, band, names):
        """A card's votes: one token per voter in their colours, in the band under the card."""
        for name, label, rect in self._token_layout(x, top, w, band, names):
            self._token_chip(draw, rect, name, label)

    def _token_chip(self, draw, rect, name, label, edge=None):
        """One vote token in its voter's colours (white for a "+N" overflow), edged so it reads on any backdrop."""
        x0, y0, x1, y1 = (round(value) for value in rect)
        fill, ink = self.colors(name) if name else ((255, 255, 255, 245), (0, 0, 0, 255))
        if edge:        # a coloured frame just outside the token, like a highlight
            width = max(2, self.border)
            draw.rectangle((x0 - width, y0 - width, x1 + width, y1 + width), outline=edge, width=width)
        draw.rectangle((x0, y0, x1, y1), fill=fill, outline=(0, 0, 0, 170), width=max(1, self.border // 2))
        px = max(8, round((y1 - y0) / 1.5))
        font, text = _fit(label, px, max(8, round(px * .85)), x1 - x0 - px // 2)    # shorten rather than shrink
        draw.text(((x0 + x1) / 2, (y0 + y1) / 2), text, font=font, fill=ink, anchor="mm")

    def _ballot_layout(self, ballots):
        """Where each voter's token waits in the strip: [(name, voted, rect)] in seat order, on one row."""
        if not ballots or not self.strip:
            return []
        x0, y0, x1, y1 = self.strip
        names = [ballot["name"] for ballot in ballots]
        best = None
        for count, fill in ((1, .62), (2, .9)):     # one row or two, whichever keeps the names largest
            largest = max(9, min(self.fs(28), round((y1 - y0) * fill / (1.5 * count + .3 * (count - 1)))))
            for px in range(largest, 8, -1):
                rows = self._token_rows(names, px, x1 - x0, count)
                if rows is not None:
                    if best is None or px > best[0]:
                        best = (px, rows)
                    break
        px, rows = best or (9, None)
        if rows is None:            # still too many: two even rows with every name capped, so they ellipsize
            font, per_row = _font(px), math.ceil(len(names) / 2)
            each = max(2 * px, (x1 - x0 - max(2, round(px * .3)) * (per_row - 1)) // per_row)
            rows = [[(name, name, min(each, round(_width(font, name)) + px)) for name in names[i:i + per_row]]
                    for i in range(0, len(names), per_row)]
        chip_h, gap = round(px * 1.5), max(2, round(px * .3))
        voted = {ballot["name"]: ballot["voted"] for ballot in ballots}
        top = (y0 + y1 - len(rows) * chip_h - (len(rows) - 1) * gap) // 2
        slots = []
        for row_index, row in enumerate(rows):
            left = (x0 + x1 - sum(c[2] for c in row) - gap * (len(row) - 1)) // 2
            y = top + row_index * (chip_h + gap)
            for name, _label, width in row:
                slots.append((name, voted[name], (left, y, left + width, y + chip_h)))
                left += width + gap
        return slots

    def _draw_waiting_token(self, draw, rect, name):
        x0, y0, x1, y1 = rect
        draw.rectangle(rect, outline=EMPTY_EDGE, width=max(1, self.border // 2))
        px = max(8, round((y1 - y0) / 1.5))
        font, text = _fit(name, px, 8, x1 - x0 - px // 2)
        draw.text(((x0 + x1) / 2, (y0 + y1) / 2), text, font=font, fill=MUTED, anchor="mm")

    def _draw_ballots(self, canvas, ballots):
        """Draw one token per player, filled with their colour once they've submitted."""
        draw = ImageDraw.Draw(canvas)
        for name, voted, rect in self._ballot_layout(ballots):
            if voted:
                self._token_chip(draw, rect, name, name)
            else:
                self._draw_waiting_token(draw, rect, name)

    def _token_flights(self, ballots, targets):
        """Pair each waiting token in the strip with where it lands; also sets when the last one lands."""
        slots = self._ballot_layout(ballots)
        flights = [(name, rect) for name, _voted, rect in slots if name in targets]
        self.tokens_end = token_flight(len(flights)) if flights else 0.0
        return slots, flights

    def _draw_flights(self, canvas, since, slots, flights, targets):
        """The tokens fly one by one from the strip to their targets ({name: (landing name, label, rect)})."""
        draw = ImageDraw.Draw(canvas)
        if since < TOKEN_WAIT:
            for name, _voted, rect in slots:
                if name not in targets:
                    self._draw_waiting_token(draw, rect, name)
        step = token_step(len(flights))
        for index, (name, start) in enumerate(flights):
            landing, landing_label, target = targets[name]
            move = _smooth((since - TOKEN_WAIT - index * step) / TOKEN_MOVE_TIME)
            rect = tuple(begin + (end - begin) * move for begin, end in zip(start, target))
            self._token_chip(draw, rect, *((name, name) if move < .5 else (landing, landing_label)))

    def _panel(self, draw, box, inverse=False):
        fill, ink = _panel_colors(inverse)
        draw.rectangle(box, fill=fill)
        return ink

    def _title(self, draw, x, y, text, px, ink, width):
        """An underlined panel heading, like the coming-up popup's title."""
        font, text = _fit(text, px, 10, width)
        draw.text((x, y), text, font=font, fill=ink)
        underline = y + round(px * 1.08)
        draw.line((x, underline, x + _width(font, text), underline), fill=ink, width=max(2, px // 14))

    def _name_chip(self, draw, x, mid, name, font, label=None, width=None):
        """A player's name (or label) on their colours; returns the chip's width."""
        background, text_color = self.colors(name)
        pad = round(font.size * .45)
        text = label or name
        if width is not None:
            text = _fit(text, font.size, font.size, width - 2 * pad)[1]
        font = _for_text(font, text)
        chip_w = round(_width(font, text)) + 2 * pad
        half = round(font.size * .62)
        draw.rectangle((x, round(mid - half), x + chip_w, round(mid + half)), fill=background)
        draw.text((x + pad, mid), text, font=font, fill=text_color, anchor="lm")
        return chip_w

    def _tag(self, draw, text, box, fill):
        """A label on a colour of its own at the left of the box (drawn unless draw is None); returns its width."""
        x0, y0, x1, y1 = box
        chip_h = round((y1 - y0) * .8)
        font, text = _fit(text, max(8, round(chip_h / 1.5)), 8, x1 - x0)
        width = round(_width(font, text)) + font.size
        if draw is not None:
            mid = (y0 + y1) / 2
            draw.rectangle((x0, round(mid - chip_h / 2), x0 + width, round(mid + chip_h / 2)), fill=fill)
            draw.text((x0 + width / 2, mid), text, font=font, fill=(0, 0, 0, 255), anchor="mm")
        return width

    def _chip_layout(self, label, chips, box):
        """How a small label and name chips fit on one line in the box. Names squeeze (shortened) to fit; a crowd
        gets coloured squares with initials, like a crowded card's votes; and past that, "+N" for the rest."""
        x0, y0, x1, y1 = box
        chip_h = round((y1 - y0) * .8)
        px = max(8, round(chip_h / 1.5))
        gap = max(2, round(px * .35))
        label_font = _font(max(8, round(px * .8)))
        if not chips:           # just the label ("NOBODY PICKED IT"), shrunk to fit a narrow box
            label_font, label = _fit(label, label_font.size, 8, max(1, x1 - x0))
            label_w = min(x1 - x0, round(_width(label_font, label)))
            return {"label": label, "label_font": label_font, "label_w": label_w, "shown": [], "gap": gap,
                    "chip_h": chip_h, "crowded": False, "total": label_w}
        label_w = round(_width(label_font, label)) + gap * 2
        font = _font(px)
        room = x1 - x0 - label_w

        def span(chip_widths):
            return sum(chip_widths) + gap * max(0, len(chip_widths) - 1)

        widths = [round(_width(font, text)) + px for _name, text in chips]
        crowded = False
        if span(widths) > room:
            each = max(round(px * 2.6), (room - gap * (len(chips) - 1)) // len(chips))
            widths = [min(chip_w, each) for chip_w in widths]
        if span(widths) > room:
            crowded = True
            chips = [(name, name[:1]) for name, _text in chips]
            widths = [round(chip_h * .8)] * len(chips)
            gap = max(2, round(gap * .6))
        shown = list(zip(chips, widths))
        if span(widths) > room:
            for keep in range(len(chips) - 1, -1, -1):
                extra = f"+{len(chips) - keep}"
                extra_w = round(_width(font, extra)) + px
                if span(widths[:keep] + [extra_w]) <= room:
                    break
            shown = list(zip(chips[:keep], widths[:keep])) + [((None, extra), extra_w)]
        return {"label": label, "label_font": label_font, "label_w": label_w, "shown": shown, "gap": gap,
                "chip_h": chip_h, "crowded": crowded,
                "total": min(x1 - x0, label_w + span([chip_w for _chip, chip_w in shown]))}

    def _chip_group(self, draw, layout, box, align, label_ink=LABEL_INK):
        """Draw a _chip_layout in the box, left- or right-aligned; returns the width used."""
        x0, y0, x1, y1 = box
        mid = (y0 + y1) / 2
        chip_h, gap = layout["chip_h"], layout["gap"]
        x = x0 if align == "left" else max(x0, x1 - layout["total"])
        draw.text((x, mid), layout["label"], font=layout["label_font"], fill=label_ink, anchor="lm")
        x += layout["label_w"]
        for (name, text), chip_w in layout["shown"]:
            self._token_chip(draw, (x, round(mid - chip_h / 2), x + chip_w, round(mid + chip_h / 2)), name, text)
            x += chip_w + gap
        return layout["total"]

    def _frame(self, draw, x, y, w, h, color):
        """A coloured frame just outside a card, to pick it out."""
        width = max(3, round(self.border * 1.5))
        out = max(2, self.border) + width
        draw.rectangle((x - out, y - out, x + w - 1 + out, y + h - 1 + out), outline=color, width=width)

    def _tick(self, draw, left, top, size):
        """A green box with a check mark (drawn: the font has none), for someone who's done."""
        draw.rectangle((left, top, left + size, top + size), fill=TICK_GREEN)
        tick = [(left + size * .22, top + size * .52), (left + size * .42, top + size * .72),
                (left + size * .78, top + size * .3)]
        draw.line(tick, fill=(0, 0, 0, 255), width=max(2, round(size * .14)), joint="curve")

    def set_saved_colors(self, saved):
        """Take the latest chosen colours from the session; repaint if any changed."""
        if saved != self.saved_colors:
            self.saved_colors = saved
            self.color_cache.clear()
            self.paint_key = None

    def color_hex(self, name):
        """A player's colours as CSS hex, for the player page."""
        background, text_color = self.colors(name)
        return {"bg": "#%02x%02x%02x" % background[:3], "text": "#%02x%02x%02x" % text_color[:3]}

    def colors(self, name):
        """(background, text) RGBA for a player: their saved colours, or the scoreboard's derived ones."""
        key = (name, str(self.saved_colors.get(name)))
        cached = self.color_cache.get(key)
        if cached is None:
            background, text_color = player_colors.resolve(name, self.saved_colors, lambda value: _rgb(value, None))
            cached = self.color_cache[key] = ((*background, 255), (*text_color, 255))
        return cached

    def lobby_rules(self, view):
        """The lobby's how to play in pictures (a party_lobby.Rules), or None for the text layout (RULES and
        SCORING)."""
        return None

    def _draw_lobby(self, canvas, view, area):
        rules = self.lobby_rules(view)
        if rules is not None:
            from _app_scripts.queue_round import party_lobby     # (it builds on this module)
            party_lobby.draw(self, canvas, view, area, rules)
            return
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = area
        gap = round((x1 - x0) * .04)
        rules_w = round((x1 - x0 - gap) * .6)
        players_x = x0 + rules_w + gap
        players_w = x1 - players_x
        names = [seat["name"] for seat in view["seats"]]
        title_px, body_px = self.fs(40), self.fs(28)
        while True:
            pad, title_h, line_h = round(title_px * .6), round(title_px * 1.45), round(body_px * 1.3)
            space = round(body_px * .35)
            font = _font(body_px)
            number_w = round(_width(font, "4.  "))
            wrap = rules_w - 2 * pad - number_w
            rules = [_rich_lines(text, body_px, wrap) for text in self.RULES]
            scoring = [_rich_lines(text, body_px, wrap) for text in self.SCORING]
            ending = [_rich_lines(view["ends"]["text"], body_px, wrap)] if view.get("ends") else []
            blocks = rules + scoring + ending
            sections = 2 + bool(ending)
            panel_h = (2 * pad + sections * title_h + (sections - 1) * round(body_px * .7)
                       + sum(len(lines) for lines, _fonts, _space in blocks) * line_h + space * len(blocks))
            if panel_h <= y1 - y0 or body_px <= 12:
                break
            title_px, body_px = max(12, title_px - 2), max(10, body_px - 2)
        panel_h = min(panel_h, y1 - y0)
        top = y0 + (y1 - y0 - panel_h) // 2

        ink = self._panel(draw, (x0, top, x0 + rules_w, top + panel_h))
        cy = top + pad
        self._title(draw, x0 + pad, cy, "HOW TO PLAY", title_px, ink, rules_w - 2 * pad)
        cy += title_h
        for heading, group, marks in ((None, rules, None), ("SCORING", scoring, "•"), ("GAME END", ending, "•")):
            if not group:
                continue
            if heading:
                cy += round(body_px * .7)
                self._title(draw, x0 + pad, cy, heading, title_px, ink, rules_w - 2 * pad)
                cy += title_h
            for number, (lines, fonts, word_space) in enumerate(group, 1):
                draw.text((x0 + pad, cy), marks or f"{number}.", font=font, fill=ink)
                for line in lines:
                    _draw_rich_line(draw, x0 + pad + number_w, cy, line, fonts, word_space, ink)
                    cy += line_h
                cy += space

        ink = self._panel(draw, (players_x, top, x1, top + panel_h))
        if view.get("teams") and names:
            self._draw_lobby_teams(draw, view, (players_x, top, x1, top + panel_h), title_px, body_px, ink)
            return
        heading = f"PLAYERS ({len(names)})" if names else "PLAYERS"
        self._title(draw, players_x + pad, top + pad, heading, title_px, ink, players_w - 2 * pad)
        missing = view["min_players"] - view["active_players"]
        need = f"Need {missing} more to start" if missing > 0 and self.join_url else ""
        name_h = round(body_px * 1.5)    # room between the name chips
        rows = max(1, (panel_h - 2 * pad - title_h - (line_h if need else 0)) // name_h)
        if need:    # the footer shows the join address instead, so the count lives here
            draw.text((players_x + pad, top + panel_h - pad - line_h), _fit(need, body_px, 10, players_w - 2 * pad)[1],
                      font=font, fill=(*ink[:3], 170))
        if not names:
            draw.text((players_x + pad, top + pad + title_h), "Waiting for players…", font=font, fill=(*ink[:3], 150))
            return
        columns = 1 if len(names) <= rows else 2
        shown = names if len(names) <= rows * columns else names[:rows * columns - 1] + [f"+{len(names) - rows * columns + 1} MORE"]
        column_w = (players_w - 2 * pad) // columns
        for index, name in enumerate(shown):
            column, row = divmod(index, rows)
            x, mid = players_x + pad + column * column_w, top + pad + title_h + row * name_h + name_h / 2
            if index == len(shown) - 1 and len(shown) < len(names):
                draw.text((x, mid), name, font=font, fill=ink, anchor="lm")    # the "+N MORE" line
            else:
                self._name_chip(draw, x, mid, name, font, width=column_w - pad // 2)

    def _team_ballot_layout(self, draw, view, ballots):
        """The strip's token places; in a team turn, after a tag saying who guesses (drawn here)."""
        layout = self._ballot_layout(ballots)
        if view.get("team_play") and view.get("turn_team") and layout and self.strip:
            layout = self._tagged_strip(draw, ballots, "EVERY TEAM GUESSES" if view.get("open_turn")
                                        else f"{view['turn_team']} GUESSES".upper())
        return layout

    def _tagged_strip(self, draw, ballots, tag):
        """The strip's tokens after a tag, centred together: the tag drawn, the tokens' places returned."""
        x0, y0, x1, y1 = self.strip
        px = max(10, min(self.fs(24), round((y1 - y0) * .3)))
        gap = round(px * .8)
        tag_w = self._team_tag(None, 0, 0, tag, px)
        self.strip = (x0 + tag_w + gap, y0, x1, y1)
        try:
            layout = self._ballot_layout(ballots)
        finally:
            self.strip = (x0, y0, x1, y1)
        left = min(rect[0] for _name, _done, rect in layout) - tag_w - gap
        right = max(rect[2] for _name, _done, rect in layout)
        shift = round((x0 + x1) / 2 - (left + right) / 2)
        shift = max(x0 - left, min(shift, x1 - right))
        layout = [(name, done, (rect[0] + shift, rect[1], rect[2] + shift, rect[3])) for name, done, rect in layout]
        first = min(rect for _name, _done, rect in layout)
        self._team_tag(draw, first[0] - gap - tag_w, (first[1] + first[3]) / 2, tag, px)
        return layout

    def _team_tag(self, draw, x, mid, text, px):
        """A team's name on the panels' inverse colours, so it reads on any backdrop and any panel; returns its
        width (nothing drawn when draw is None)."""
        font = _font(px)
        pad = round(px * .5)
        width = round(_width(font, text)) + 2 * pad
        if draw is not None:
            half = round(px * .72)
            ink = self._panel(draw, (x, round(mid - half), x + width, round(mid + half)), inverse=True)
            draw.text((x + pad, mid), text, font=font, fill=ink, anchor="lm")
        return width

    def _draw_lobby_teams(self, draw, view, box, title_px, body_px, ink):
        """The lobby's players panel by team: each team's name, then its players."""
        x0, top, x1, bottom = box
        teams = [team for team in view["teams"] if team["players"]]
        count = sum(len(team["players"]) for team in teams)
        pad, title_h = round(title_px * .6), round(title_px * 1.45)
        self._title(draw, x0 + pad, top + pad, f"TEAMS ({count} PLAYERS)", title_px, ink, x1 - x0 - 2 * pad)
        rows = sum(1 + len(team["players"]) for team in teams)
        gaps = max(0, len(teams) - 1)
        room = bottom - top - 2 * pad - title_h
        px = body_px
        while px > 10 and (rows * round(px * 1.5) + gaps * round(px * .5)) > room * (1 if rows <= 14 else 2):
            px -= 1
        name_h, gap = round(px * 1.5), round(px * .5)
        columns = 1 if rows * name_h + gaps * gap <= room else 2
        column_w = (x1 - x0 - 2 * pad) // columns
        font, indent = _font(px), round(px * .9)
        column, y = 0, top + pad + title_h
        for team in teams:
            height = (1 + len(team["players"])) * name_h
            if columns == 2 and column == 0 and y + height > bottom - pad:
                column, y = 1, top + pad + title_h
            x = x0 + pad + column * column_w
            self._team_tag(draw, x, y + name_h / 2, team["name"] or "NO TEAM", round(px * .8))
            y += name_h
            for name in team["players"]:
                if y + name_h > bottom - pad // 2:
                    break
                self._name_chip(draw, x + indent, y + name_h / 2, name, font, width=column_w - indent - pad // 2)
                y += name_h
            y += gap

    def _draw_team_table(self, canvas, view, area):
        """Standings by team: each team's total on its own row (the winning team's on the inverse colours at the
        end), its players under it with their own points, and this round's points on chips."""
        final = view["phase"] == "finished"
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = area
        players = {player["name"]: player for player in view["standings"]}
        teams = [team for team in view["teams"] if team["players"]]
        gained = {team["name"]: sum(players[name]["round_points"] for name in team["players"] if name in players)
                  for team in teams}
        rows = sum(1 + len(team["players"]) for team in teams)
        columns = 1 if rows <= 12 else 2
        if columns == 2:        # teams into two columns, as even as they'll go
            groups, sizes = [[], []], [0, 0]
            for team in teams:
                side = sizes.index(min(sizes))
                groups[side].append(team)
                sizes[side] += 1 + len(team["players"])
        else:
            groups = [teams]
        per_column = max(len(group) + sum(len(team["players"]) for team in group) for group in groups)
        for px in range(self.fs(50), 11, -1):
            row_h, pad, gap = round(px * 1.5), round(px * .8), round(px * .45)
            sub_font, chip_font = _font(round(px * .8)), _font(max(10, round(px * .66)))
            table_h = 2 * pad + round(px * 1.1) + per_column * row_h + gap * max(len(group) for group in groups)
            column_w = min(round((x1 - x0) * (.62 if columns == 1 else .48)), round(px * 16))
            table_w = columns * column_w + (columns - 1) * pad * 2 + 2 * pad
            if table_h <= y1 - y0 and table_w <= x1 - x0:
                break
        font, small = _font(px), _font(max(10, round(px * .62)))
        tx, ty = (x0 + x1 - table_w) // 2, y0 + max(0, (y1 - y0 - table_h) // 2)
        ink = self._panel(draw, (tx, ty, tx + table_w, ty + table_h))
        mid_ink = _mid_ink()
        totals_w = round(_width(font, "0000"))
        ranks = {}
        for team in teams:
            ranks[team["name"]] = 1 + sum(other["score"] > team["score"] for other in teams)

        def chip(right, mid, text, height):
            left = right - round(_width(chip_font, text) + px * .5)
            chip_ink = self._panel(draw, (left, round(mid - height), right, round(mid + height)), inverse=True)
            draw.text(((left + right) / 2, mid), text, font=chip_font, fill=chip_ink, anchor="mm")

        for column, group in enumerate(groups):
            cx = tx + pad + column * (column_w + pad * 2)
            right = cx + column_w
            draw.text((cx, ty + pad), "TEAM", font=small, fill=ink)
            draw.text((right, ty + pad), "SCORE" if final else "TOTAL", font=small, fill=ink, anchor="ra")
            y = ty + pad + round(px * 1.1)
            for team in group:
                mid = y + row_h / 2
                if final and ranks[team["name"]] == 1:
                    row_ink = self._panel(draw, (cx - pad // 2, y + 3, right + pad // 2, y + row_h - 3), inverse=True)
                else:
                    row_ink = ink
                    draw.line((cx, y + row_h - 2, right, y + row_h - 2), fill=mid_ink, width=max(1, self.border // 2))
                label = (f"{ranks[team['name']]}   " if final else "") + (team["name"] or "NO TEAM")
                label_font, label = _fit(label, px, 10, column_w - totals_w - px * 4)
                draw.text((cx, mid), label, font=label_font, fill=row_ink, anchor="lm")
                draw.text((right, mid), str(team["score"]).replace("-", "−"), font=font, fill=row_ink, anchor="rm")
                if not final and gained[team["name"]]:
                    chip(right - totals_w - pad // 2, mid, f"{gained[team['name']]:+d} PTS".replace("-", "−"), px * .55)
                y += row_h
                for name in team["players"]:
                    player = players.get(name)
                    mid = y + row_h / 2
                    self._name_chip(draw, cx + round(px * 1.2), mid, name, sub_font, width=round(column_w * .55))
                    score = player["score"] if player else 0
                    draw.text((right, mid), str(score).replace("-", "−"), font=sub_font, fill=mid_ink, anchor="rm")
                    if not final and player and player["round_points"]:
                        chip(right - totals_w - pad // 2, mid, f"{player['round_points']:+d} PTS".replace("-", "−"), px * .48)
                    y += row_h
                y += gap

    def _draw_table(self, canvas, view, area, since):
        """Round scores animate from the old standings; final standings are static. By team when there are teams."""
        if view.get("teams") and view.get("standings"):
            self._draw_team_table(canvas, view, area)
            return
        final = view["phase"] == "finished"
        players = view["standings"]
        draw = ImageDraw.Draw(canvas)
        x0, y0, x1, y1 = area
        if not players:
            ink = self._panel(draw, (x0 + (x1 - x0) // 4, y0 + (y1 - y0) // 3, x1 - (x1 - x0) // 4, y1 - (y1 - y0) // 3))
            draw.text(((x0 + x1) / 2, (y0 + y1) / 2), "NO PLAYERS JOINED", font=_font(self.fs(32)), fill=ink, anchor="mm")
            return
        columns = 1 if len(players) <= 10 else 2
        per_column = math.ceil(len(players) / columns)
        # Full names first: shrink the whole table until it fits, and only cut names at the smallest size.
        for px in range(self.fs(58), 11, -1):
            font, small = _font(px), _font(max(10, round(px * .62)))
            chip_font = _font(max(10, round(px * .72)))
            row_h, pad, col_gap = round(px * 1.55), round(px * .8), round(px * 1.2)
            chip_pad = 2 * round(px * .45)      # names sit on chips in the players' colours
            name_w = max(max(_width(font, p["name"]) for p in players) + chip_pad, _width(small, "PLAYER"))
            rank_w = round(_width(font, "00")) if final else 0
            chip_w = 0 if final else round(_width(chip_font, "+00 PTS") + px * .6)
            total_w = round(max(_width(font, "000"), _width(small, "TOTAL")))
            others = round((rank_w + col_gap if final else 0) + col_gap + (chip_w + col_gap // 2 if chip_w else 0) + total_w)
            table_w = columns * (others + round(name_w)) + (columns - 1) * col_gap * 2 + 2 * pad
            table_h = 2 * pad + round(px * 1.1) + per_column * row_h
            if table_w <= x1 - x0 and table_h <= y1 - y0:
                break
        if table_w > x1 - x0:
            name_w -= math.ceil((table_w - (x1 - x0)) / columns)
            table_w = x1 - x0
        column_w = others + round(name_w)
        tx = (x0 + x1 - table_w) // 2
        ty = y0 + max(0, (y1 - y0 - table_h) // 2)
        ink = self._panel(draw, (tx, ty, tx + table_w, ty + table_h))
        rows_top = ty + pad + round(px * 1.1)

        def cell(index):
            column, row = divmod(index, per_column)
            return tx + pad + column * (column_w + col_gap * 2), rows_top + row * row_h

        for column in range(columns):
            cx = tx + pad + column * (column_w + col_gap * 2)
            if final:
                draw.text((cx, ty + pad), "#", font=small, fill=ink)
            draw.text((cx + (rank_w + col_gap if final else 0), ty + pad), "PLAYER", font=small, fill=ink)
            draw.text((cx + column_w, ty + pad), "SCORE" if final else "TOTAL", font=small, fill=ink, anchor="ra")

        if final:
            ranks = [1 + sum(other["score"] > player["score"] for other in players) for player in players]
            for index, (player, rank) in enumerate(zip(players, ranks)):
                x, y = cell(index)
                row_ink = ink
                if rank == 1:
                    row_ink = self._panel(draw, (x - pad // 2, y, x + column_w + pad // 2, y + row_h - 4), inverse=True)
                mid = y + row_h / 2
                draw.text((x, mid), str(rank), font=font, fill=row_ink, anchor="lm")
                self._name_chip(draw, x + rank_w + col_gap, mid, player["name"], font, width=name_w)
                draw.text((x + column_w, mid), str(player["score"]).replace("-", "−"), font=font, fill=row_ink, anchor="rm")
            return

        # Start from the standings before this round, pop in the points, then count up and re-sort.
        before = sorted(range(len(players)), key=lambda i: (-(players[i]["score"] - players[i]["round_points"]),
                                                            players[i]["name"].casefold()))
        old_place = {index: place for place, index in enumerate(before)}
        chip_step = min(RECAP_CHIP_STEP, .9 / len(players))
        slide = _smooth((since - RECAP_SLIDE_AT) / RECAP_SLIDE_TIME)
        order = sorted(range(len(players)), key=lambda i: old_place[i] - i)   # climbers drawn last, on top
        for index in order:
            player = players[index]
            (ax, ay), (bx, by) = cell(old_place[index]), cell(index)
            x, y = round(ax + (bx - ax) * slide), round(ay + (by - ay) * slide)
            mid, right = y + row_h / 2, x + column_w
            if old_place[index] > index and 0 < slide < 1:
                # A climbing row gets a solid band so it passes cleanly over the rows it overtakes.
                band = (*_panel_colors()[0][:3], 255)
                draw.rectangle((x - pad // 2, y + 2, right + pad // 2, y + row_h - 2), fill=band,
                               outline=(255, 255, 255, 110), width=max(1, self.border // 2))
            gained = player["round_points"]
            total = round(player["score"] - gained + gained * slide)
            self._name_chip(draw, x, mid, player["name"], font, width=name_w)
            draw.text((right, mid), str(total).replace("-", "−"), font=font, fill=ink, anchor="rm")
            if gained and since >= RECAP_CHIP_AT + old_place[index] * chip_step:
                chip_right = right - total_w - col_gap // 2
                chip_text = (f"{gained:+d} PT" if abs(gained) == 1 else f"{gained:+d} PTS").replace("-", "−")    # Vibe Check can lose
                chip_left = chip_right - round(_width(chip_font, chip_text) + px * .5)
                chip_ink = self._panel(draw, (chip_left, mid - px * .55, chip_right, mid + px * .55), inverse=True)
                draw.text(((chip_left + chip_right) / 2, mid), chip_text, font=chip_font, fill=chip_ink, anchor="mm")

    def _draw_zoom(self, canvas, w, h):
        canvas.alpha_composite(Image.new("RGBA", (w, h), (0, 0, 0, 215)))
        card_h = round(h * .78)
        card_w = round(card_h * CARD_ASPECT)
        self._card(canvas, (w - card_w) // 2, round(h * .06), card_w, card_h, card=self.zoom, caption=self.zoom["title"])
        draw = ImageDraw.Draw(canvas)
        draw.text((w / 2, round(h * .06) + card_h + round(h * .03)), "CLICK TO CLOSE",
                  font=_font(self.fs(18)), fill=MUTED, anchor="mt")

    def fs(self, size):
        return max(10, round(size * self.modifier * 1.6))

    def _paint_backdrop(self, color, w, h):
        key = (color, w, h)
        if key == self.backdrop_key:
            return
        self.backdrop_key = key
        bgr = f"{color[2]:02X}{color[1]:02X}{color[0]:02X}"
        payload = (f"{{\\an7\\pos(0,0)\\1c&H{bgr}&\\1a&H00&\\bord0\\shad0\\p1}}"
                   f"m 0 0 l {w} 0 {w} {h} 0 {h}{{\\p0}}")
        osd_text.osd_command("osd-overlay", BACKDROP_OSD_ID, "ass-events", payload, w, h, 0, "no")

    # ── frame ─────────────────────────────────────────────────────────────
    def header_text(self, view):
        return None

    def info_text(self, view):
        return None

    def turn_text(self, view):
        if view.get("tiebreak"):        # playing on past the limits because the lead is tied
            return "TIEBREAK"
        return f"#{view['round']}" if view["round"] else None

    def _scene(self, view):
        """Animations restart whenever this changes."""
        return view["turn"], view["phase"]

    def _cover_cards(self, view):
        """Cards whose covers this frame needs."""
        return []

    def _animation(self, view, since):
        """Animation steps for this frame; the board repaints only when they change."""
        return ()

    def _reserved_bottom(self, view, h):
        """Room to keep free above the bottom label (for the token strip)."""
        return 0

    def _draw(self, canvas, view, area, since):
        raise NotImplementedError

    def render(self, view, now, revision):
        w, h = self.player.get_osd_size()
        progress_bar.update_party_progress_bar(view["remaining"], view.get("timer_duration"), (w, h))
        if w < 200 or h < 150:
            self.sounds.stop()
            return
        self._render_frame(view, now, revision, w, h)
        self.sounds.update(self.scene, self.frame_sound, view["paused"] or self.zoom is not None)

    def _render_frame(self, view, now, revision, w, h):
        self.modifier = min(w / 2560, h / 1440)
        self.border = max(2, round(4 * min(w / 1920, h / 1080)))
        scene = self._scene(view)
        if scene != self.scene:
            self.scene = scene
            self.scene_start = now
            self.zoom = None
            self.tokens_end = float("inf")
        if "scene_elapsed" in view:
            self.scene_start = now - view["scene_elapsed"]
        since = now - self.scene_start
        cards = self._cover_cards(view)
        self.preload(cards)

        osd_text.set_countdown(countdown_text(view))
        header, info = self.header_text(view), self.info_text(view)
        if view["phase"] == "finished" and view.get("up_next"):     # a party game queued after this one
            info = f"UP NEXT: {view['up_next'].upper()}"
        elif view.get("skipped") and not view["paused"]:     # why the last round was skipped, as the next one opens
            note = view["skipped"].rstrip(".").upper()
            info = f"{note} · {info}" if info else note
        osd_text.set_floating_text(self.HEADER, header, position="top center", size=LABEL_SIZE,
                                   width_max=HEADER_WIDTH, wrap=True)
        osd_text.set_floating_text(self.INFO, info, position="bottom center", size=LABEL_SIZE, width_max=INFO_WIDTH)
        turn = self.turn_text(view)
        osd_text.set_floating_text(self.TURN, turn, position="bottom right", size=LABEL_SIZE)
        self._paint_backdrop(_turn_color(view["game"], view["turn"]), w, h)

        extensions = view.get("extensions", 0)
        if self.extensions_seen is not None and extensions > self.extensions_seen:
            self.extended_at = now          # the host added time: the badge pops up (not for a board opened late)
        self.extensions_seen = extensions
        badge = round((now - self.extended_at) * 20) if self.extended_at and now - self.extended_at < EXTEND_BADGE \
            else -1

        art_ready = sum(job.done() for job in (self.art.get(card["cover"]) for card in cards) if job)
        animation = self._animation(view, since)
        key = (w, h, revision, art_ready, self.zoom["id"] if self.zoom else None, header, info, animation, badge)
        if key == self.paint_key:
            return
        self.paint_key = key
        self.hitboxes = []
        self.frame_sound = None

        top = osd_text.measure_floating_text(header, LABEL_SIZE, HEADER_WIDTH, True, osd_size=(w, h))
        label = osd_text.measure_floating_text(info or turn, LABEL_SIZE, INFO_WIDTH, osd_size=(w, h))
        if info or turn:    # a long label shrinks to fit: keep a full line's room, so the board doesn't jump with it
            label = max(label, osd_text.measure_floating_text("#1", LABEL_SIZE, INFO_WIDTH, osd_size=(w, h)))
        bottom = max(label, self._reserved_bottom(view, h))
        gap = round(h * .035)
        side = round(w * (1 - SAFE_WIDTH) / 2)
        area = (side, top + gap, w - side, h - bottom - gap)
        # The vote tokens wait in the room kept for the info popup, which only shows once they've flown.
        self.strip = (side, area[3] + gap // 3, w - side, h - label - gap // 3)

        canvas = Image.new("RGBA", (w, h))
        if area[3] - area[1] > 40:
            self._draw(canvas, view, area, since)
        if self.zoom:
            self._draw_zoom(canvas, w, h)
        if badge >= 0:
            self._draw_extend_badge(canvas, now - self.extended_at, w, h)
        if self.overlay is None:
            self.overlay = image_overlay.Overlay(self.player._p)     # premultiplied, so see-through stays see-through
        self.overlay.update(canvas)

    def _draw_extend_badge(self, canvas, age, w, h):
        """"+15 SEC" under the countdown when the host adds time: it pops in, holds, then fades."""
        size = round(LABEL_SIZE * self.modifier * 1.6 * .5)         # smaller than the countdown's digits
        font = _font(size)
        text = f"+{EXTEND_SECONDS} SEC"
        pad_x, pad_y = round(size * .35), round(size * .15)
        edge = max(2, self.border)
        text_w = round(_width(font, text))
        badge_w, badge_h = text_w + 2 * pad_x + 2 * edge, round(size * 1.15) + 2 * pad_y + 2 * edge
        badge = Image.new("RGBA", (badge_w, badge_h))
        draw = ImageDraw.Draw(badge)
        draw.rounded_rectangle((0, 0, badge_w - 1, badge_h - 1), badge_h // 4, fill=(0, 0, 0, 255))
        draw.rounded_rectangle((edge, edge, badge_w - 1 - edge, badge_h - 1 - edge), badge_h // 5, fill=TICK_GREEN)
        draw.text((badge_w / 2, badge_h / 2), text, font=font, fill=(0, 0, 0, 255), anchor="mm")
        pop = _smooth(age / .25)
        scale = 1 + .4 * (1 - pop)
        fade = 1 - _smooth((age - (EXTEND_BADGE - .4)) / .4)
        if scale != 1:
            badge = badge.resize((max(1, round(badge_w * scale)), max(1, round(badge_h * scale))), Image.LANCZOS)
        if fade < 1:
            badge.putalpha(badge.getchannel("A").point(lambda a: round(a * fade)))
        # Under the countdown, on its side of the screen, growing from that edge so it never runs off it.
        margin = max(4, round(10 * min(w / 2560, h / 1440)))
        top = osd_text.measure_floating_text("88", LABEL_SIZE, osd_size=(w, h)) + margin
        x = margin if state.config.inverted_positions else w - margin - badge.width
        canvas.alpha_composite(badge, (max(0, x), max(0, round(top + badge_h / 2 - badge.height / 2))))


class GridStage(PartyStage):
    """A board with a grid of anime in the middle and the players' places down either side (Imposter)."""
    COLUMNS, ROWS = 5, 3        # the grid: wide, for a widescreen TV
    GRID_SHARE = 0.58           # of the board's width; the player columns share the rest

    # ── layout ────────────────────────────────────────────────────────────
    def _layout(self, view, area):
        """The grid in the middle, a column of player slots either side."""
        x0, y0, x1, y1 = area
        width, height = x1 - x0, y1 - y0
        count = max(1, len(view["players"]))
        per_side = math.ceil(count / 2)
        gap = max(4, round(height * .02))
        card_h = (height - (self.ROWS - 1) * gap) / self.ROWS
        card_w = card_h * CARD_ASPECT
        if self.COLUMNS * card_w + (self.COLUMNS - 1) * gap > width * self.GRID_SHARE:
            card_w = (width * self.GRID_SHARE - (self.COLUMNS - 1) * gap) / self.COLUMNS
            card_h = card_w / CARD_ASPECT
        card_w, card_h = int(card_w), int(card_h)
        grid_w, grid_h = self.COLUMNS * card_w + (self.COLUMNS - 1) * gap, self.ROWS * card_h + (self.ROWS - 1) * gap
        gx, gy = round((x0 + x1 - grid_w) / 2), round(y0 + (height - grid_h) / 2)
        side_gap = round(width * .025)
        side_w = gx - x0 - side_gap
        slot_h = min((height - (per_side - 1) * gap) / per_side, height * .2)
        slots = []
        for index in range(count):
            side, row = divmod(index, per_side)
            in_side = per_side if side == 0 else count - per_side
            top = y0 + (height - (in_side * slot_h + (in_side - 1) * gap)) / 2 + row * (slot_h + gap)
            left = x0 if side == 0 else gx + grid_w + side_gap
            slots.append((round(left), round(top), round(left + side_w), round(top + slot_h)))
        cells = [(gx + (index % self.COLUMNS) * (card_w + gap), gy + (index // self.COLUMNS) * (card_h + gap))
                 for index in range(self.COLUMNS * self.ROWS)]
        return {"cells": cells, "card_w": card_w, "card_h": card_h, "grid": (gx, gy, gx + grid_w, gy + grid_h),
                "slots": slots, "slot_h": slot_h}

    # ── pieces ────────────────────────────────────────────────────────────
    def _center_panel(self, canvas, view, layout, lines, appear=1.0):
        """A message over the grid: [(text, colour or None for the panel ink, size share)]; a name chip for
        ("chip", name)."""
        gx0, gy0, gx1, gy1 = layout["grid"]
        width = gx1 - gx0
        px = min(self.fs(64), round(width * .11))
        rows = []
        for item in lines:
            if item[0] == "chip":
                rows.append(("chip", item[1], _font(px)))
            else:
                text, color, share = item
                font, fitted = _fit(text, px * share, 10, width * .9)
                rows.append(("text", fitted, font, color))
        heights = [round(row[2].size * 1.5) for row in rows]
        box_h = sum(heights) + round(px * .8)
        box_w = round(width * .96)
        ease = 1 - (1 - min(1.0, appear)) ** 3
        cx, cy = (gx0 + gx1) / 2, (gy0 + gy1) / 2
        scaled_w, scaled_h = box_w * (.7 + .3 * ease), box_h * (.7 + .3 * ease)
        draw = ImageDraw.Draw(canvas)
        ink = self._panel(draw, (round(cx - scaled_w / 2), round(cy - scaled_h / 2),
                                 round(cx + scaled_w / 2), round(cy + scaled_h / 2)))
        if ease < .6:
            return
        y = cy - sum(heights) / 2
        for row, row_h in zip(rows, heights):
            mid = y + row_h / 2
            if row[0] == "chip":
                font = row[2]
                chip_w = round(_width(font, row[1])) + 2 * round(font.size * .45)
                self._name_chip(draw, round(cx - chip_w / 2), mid, row[1], font)
            else:
                draw.text((cx, mid), row[1], font=row[2], fill=row[3] or ink, anchor="mm")
            y += row_h
