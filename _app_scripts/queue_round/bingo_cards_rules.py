"""Bingo cards' how to play in pictures, for the rules box on the player page: three steps drawn the way the party
games' rules draw theirs (party_lobby.page_pictures), in the page's colours, one under the other in one WebP so the
page loads them with one request. The pictures never change (the bonus is in the text), so they're drawn once and
served for as long as the web server runs. The captions are the page's (bingo_cards_html), in the same order:
placing a theme, the reveal checking it, and five in a row.
"""

import hashlib
import threading
from io import BytesIO

from PIL import Image, ImageDraw

from _app_scripts.queue_round import party_lobby
from _app_scripts.queue_round.bingo_stage import EMPTY, GOLD, GRID_LINE, RED, WILD, _wrap
from _app_scripts.queue_round.party_stage import _font, _width

ZOOM = party_lobby.PAGE_ZOOM
WIDTH, HEIGHT = (size * ZOOM for size in party_lobby.PAGE_BOX)
CARD = (*party_lobby.PAGE_CARD, 255)            # a step's card on the page (#242424)
INK = (255, 255, 255, 255)
DIM = (170, 170, 170, 255)
PICK_FILL = (74, 60, 16, 255)                   # the page's picked square (#4a3c10, gold edge)
GREEN_TEXT = (76, 208, 110, 255)                # the page's ✓ and ✗ colours
RED_TEXT = (255, 107, 107, 255)
CORNER = ("School", "Mecha", "Sports", "Aired in the 2010s", "Romance", "Idols", "Isekai", "Comedy", "Magic")
PICKED = 3                                      # the corner's square the theme goes on (at its edge, for the arrow)
OWN = ((42, 106, 42, 255), INK)                 # filled squares: the page's own green (a sample player's colour
                                                # could look like the gold of a pick)

_lock = threading.Lock()
_address = None


def address():
    """The pictures' /party_image address, drawing and serving them the first time."""
    global _address
    with _lock:
        if _address is None:
            from _app_scripts.file.web_server import web_server
            data = sheet()
            token = "bingo-cards-rules-" + hashlib.sha1(data).hexdigest()[:12]
            web_server.set_book_image(token, data)
            _address = "/party_image/" + token
        return _address


def sheet():
    """The three pictures one under the other: WebP bytes."""
    image = Image.new("RGB", (WIDTH, HEIGHT * 3), CARD[:3])
    for index, picture in enumerate((_place, _check, _finish)):
        canvas = Image.new("RGBA", (WIDTH, HEIGHT), CARD)
        picture(canvas)
        image.paste(canvas, (0, index * HEIGHT), canvas)
    data = BytesIO()
    image.save(data, "WEBP", quality=82, method=4)
    return data.getvalue()


# ── drawing ──────────────────────────────────────────────────────────────
def _k():
    return ZOOM                     # 1080p sizes at the page's zoom (party_lobby.scale with page_pictures)


def _own():
    return OWN


def _fits(text, px, room, height):
    font = _font(px, text)
    lines = _wrap(text, font, room)
    return len(lines) * px * 1.15 <= height and all(_width(font, line) <= room for line in lines)


def _text_px(texts, cell):
    """One size for every square in a grid, so none looks more important: the largest all fit at."""
    k = _k()
    px = round(17 * k)
    while px > 8 and not all(_fits(text, px, cell - 12 * k, cell - 10 * k) for text in texts):
        px -= 1
    return px


def _square(draw, rect, text, *, fill=EMPTY, edge=GRID_LINE, edge_w=None, ink=INK, px=None):
    k = _k()
    draw.rounded_rectangle(rect, radius=round(5 * k), fill=fill, outline=edge, width=edge_w or max(1, round(1.5 * k)))
    if not text:
        return
    x0, y0, x1, y1 = rect
    font = _font(px, text)
    lines = _wrap(text, font, x1 - x0 - 8 * k)
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2
    for number, line in enumerate(lines):
        draw.text((mx, my + (number - (len(lines) - 1) / 2) * px * 1.15), line, font=font, fill=ink, anchor="mm")


def _grid(draw, left, top, cell, texts, styles):
    """A 3×3 corner of a card. styles: index -> keyword arguments for _square."""
    gap = max(2, round(cell * .06))
    px = _text_px(texts, cell - gap)
    for index, text in enumerate(texts):
        row, column = divmod(index, 3)
        rect = (left + column * cell, top + row * cell, left + (column + 1) * cell - gap, top + (row + 1) * cell - gap)
        _square(draw, rect, text, px=px, **styles.get(index, {}))


def _label(draw, centre, text, fill, px):
    draw.text(centre, text, font=_font(px, text), fill=fill, anchor="mm")


def _place(canvas):
    """The theme playing with its title hidden, an arrow, and a corner of the card with a square picked."""
    k = _k()
    draw = ImageDraw.Draw(canvas)
    cell = round(HEIGHT * .86 / 3)
    grid_left = WIDTH - 3 * cell - round(10 * k)
    grid_top = round((HEIGHT - 3 * cell) / 2)
    # the theme: a dark card with a big ? (the title isn't up yet)
    card_w, card_h = round(118 * k), round(160 * k)
    cx, cy = round(16 * k), round((HEIGHT - card_h) / 2)
    draw.rounded_rectangle((cx, cy, cx + card_w, cy + card_h), radius=round(8 * k), fill=(16, 16, 20, 255),
                           outline=(90, 90, 100, 255), width=round(2 * k))
    _label(draw, (cx + card_w / 2, cy + card_h * .44), "?", INK, round(78 * k))
    _label(draw, (cx + card_w / 2, cy + card_h * .86), "NOW PLAYING", DIM, round(13 * k))
    _grid(draw, grid_left, grid_top, cell, CORNER,
          {PICKED: {"fill": PICK_FILL, "edge": GOLD, "edge_w": round(4 * k)}})
    target = grid_top + cell * (PICKED // 3 + .5) - 2 * k
    party_lobby.arrow(draw, (cx + card_w + 8 * k, target), (grid_left - 6 * k, target),
                      width=round(5 * k), head=round(16 * k))


def _check(canvas):
    """The reveal on two corners: the pick right (filled, in the player's colour) and wrong (red, empty)."""
    k = _k()
    draw = ImageDraw.Draw(canvas)
    label_h = round(30 * k)
    gap = round(30 * k)
    cell = min(round((HEIGHT - label_h - 10 * k) / 3), round((WIDTH - gap - 20 * k) / 6))
    left = round((WIDTH - 6 * cell - gap) / 2)
    top = round((HEIGHT - 3 * cell - label_h) / 2)
    fill, ink = _own()
    for index, right in enumerate((True, False)):
        gx = left + index * (3 * cell + gap)
        style = ({"fill": fill, "ink": ink, "edge": INK, "edge_w": round(4 * k)} if right
                 else {"fill": RED, "edge": INK, "edge_w": round(4 * k)})
        others = {0: {"fill": fill, "ink": ink}} if right else {8: {"fill": fill, "ink": ink}}
        _grid(draw, gx, top, cell, CORNER, {**others, PICKED: style})
        _label(draw, (gx + 1.5 * cell, top + 3 * cell + label_h / 2 + 2 * k), "✓ RIGHT" if right else "✗ WRONG",
               GREEN_TEXT if right else RED_TEXT, round(20 * k))


def _finish(canvas):
    """A whole card with a row filled and traced in gold, the BINGO! stamp, an arrow and a new card."""
    k = _k()
    draw = ImageDraw.Draw(canvas)
    fill, _ink = _own()
    side = round(HEIGHT * .88)
    cell = side / 5
    left, top = round(14 * k), round((HEIGHT - side) / 2)
    line = (10, 11, 12, 13, 14)
    filled = set(line) | {1, 8, 17, 23}

    def card(gx, gy, size, cells_filled):
        step = size / 5
        for spot in range(25):
            r, c = divmod(spot, 5)
            rect = (round(gx + c * step + 1), round(gy + r * step + 1), round(gx + (c + 1) * step - 2),
                    round(gy + (r + 1) * step - 2))
            colour = fill if spot in cells_filled else WILD if spot == 12 else EMPTY
            draw.rectangle(rect, fill=colour, outline=GRID_LINE)

    card(left, top, side, filled)
    y = top + 2.5 * cell
    draw.line(((left + cell * .5, y), (left + cell * 4.5, y)), fill=(0, 0, 0, 255), width=round(cell * .34))
    draw.line(((left + cell * .5, y), (left + cell * 4.5, y)), fill=GOLD, width=round(cell * .22))
    _stamp(canvas, "BINGO!", (left + side / 2, top + side * .72), round(30 * k))
    # a new card, empty
    small = round(side * .52)
    nx = WIDTH - small - round(18 * k)
    ny = round((HEIGHT - small) / 2 - 10 * k)
    card(nx, ny, small, set())
    _label(draw, (nx + small / 2, ny + small + round(18 * k)), "NEW CARD", DIM, round(15 * k))
    party_lobby.arrow(draw, (left + side + 10 * k, HEIGHT / 2 - 10 * k), (nx - 8 * k, HEIGHT / 2 - 10 * k),
                      width=round(5 * k), head=round(16 * k))


def _stamp(canvas, text, centre, px):
    """A gold stamp with a white edge, tilted as on the page."""
    font = _font(px, text)
    w, h = round(_width(font, text) + px * 1.2), round(px * 1.7)
    stamp = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    edge = max(2, round(px * .12))
    ImageDraw.Draw(stamp).rectangle((0, 0, w - 1, h - 1), fill=GOLD, outline=INK, width=edge)
    ImageDraw.Draw(stamp).text((w / 2, h / 2), text, font=font, fill=(0, 0, 0, 255), anchor="mm")
    stamp = stamp.rotate(6, expand=True, resample=Image.BICUBIC)
    canvas.alpha_composite(stamp, (round(centre[0] - stamp.width / 2), round(centre[1] - stamp.height / 2)))
