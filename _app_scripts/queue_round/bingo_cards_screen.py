"""Bingo cards on the screen: a finished card in the bottom-right corner at the reveal.

The card slides in once the title popup is up, its gold stamp presses on with the room applauding (party Bingo's
bingo sound), and after a few seconds it goes. It keeps clear of the title popup: when a long title stretches the
popup under it, the card sits above the popup instead. Several cards finishing together stack up the right edge,
shrinking to fit.
"""

import time

from PIL import Image, ImageDraw

from core.app_logging import log_exception
from core.game_state import state
from _app_scripts.queue_round.bingo_board import LINES, MID, SIZE
from _app_scripts.queue_round.bingo_stage import BLACK, EMPTY, GOLD, GRID_LINE, WHITE, WILD
from _app_scripts.queue_round.party_stage import _fit, _font, _mid_ink, _panel_colors, _rgb, _smooth, _width

SLIDE_AT, SLIDE = 0.8, 0.25         # seconds after the reveal: the card slides in (the popup is up by then)...
PRESS_AT, PRESS = 1.3, 0.22         # ...its stamp presses on, with the sound...
GONE_AT, FADE = 6.3, 0.4            # ...and it fades away
FRAME_MS = 33
SIDES = (260, 230, 200, 180, 160, 140)     # a card's grid at 1080p, the biggest that lets the stack fit
MARGIN, BOTTOM, GAP, POPUP_GAP = 24, 8, 14, 16      # at 1080p
SOUND = "win"

_show = None            # the cards showing: {"entries", "started", "overlay", "after", "sounded"}


def show(entries):
    """entries: [(name, finished Card, points)]. Replaces any cards still showing."""
    global _show
    hide()
    player = getattr(state.widgets, "player", None)
    if player is None or not entries:
        return
    from _app_scripts.queue_round import party_sounds
    party_sounds.warm_up((SOUND,))
    _show = {"entries": list(entries), "started": time.monotonic(), "overlay": None, "after": None,
             "sounded": False, "colors": _colors([name for name, _card, _points in entries])}
    _schedule(round(SLIDE_AT * 1000))


def hide():
    global _show
    showing, _show = _show, None
    if showing is None:
        return
    if showing["after"] is not None:
        try:
            state.widgets.root.after_cancel(showing["after"])
        except Exception:
            pass
    if showing["overlay"] is not None:
        try:
            showing["overlay"].remove()
        except Exception:
            pass


def _schedule(ms):
    if _show is not None:
        _show["after"] = state.widgets.root.after(ms, _tick)


def _colors(names):
    from _app_scripts.file import player_colors
    from _app_scripts.file.web_server import web_server

    saved = web_server.player_colors()
    found = {}
    for name in names:
        background, text = player_colors.resolve(name, saved, lambda value: _rgb(value, None))
        found[name] = ((*background, 255), (*text, 255))
    return found


def _tick():
    showing = _show
    if showing is None:
        return
    showing["after"] = None
    t = time.monotonic() - showing["started"]
    if t >= GONE_AT + FADE:
        hide()
        return
    if t >= PRESS_AT and not showing["sounded"]:
        showing["sounded"] = True
        try:
            from _app_scripts.queue_round import party_sounds
            party_sounds.play_once(SOUND)
        except Exception:
            log_exception("Bingo cards: the finished card's sound couldn't play")
    try:
        _draw(showing, t)
    except Exception:
        log_exception("Bingo cards: the finished card couldn't be drawn")
        hide()
        return
    moving = SLIDE_AT <= t < PRESS_AT + PRESS or t >= GONE_AT
    _schedule(FRAME_MS if moving else max(FRAME_MS, round((GONE_AT - t) * 1000)))


def _draw(showing, t):
    from _app_scripts.information import information_popup
    from _app_scripts.playback import image_overlay

    player = state.widgets.player
    try:
        osd_w, osd_h = int(player._p.osd_width or 0), int(player._p.osd_height or 0)
    except Exception:
        return
    if not osd_w or not osd_h:
        return
    scale = osd_h / 1080
    entries = showing["entries"]
    margin, gap = round(MARGIN * scale), round(GAP * scale)
    side = SIDES[-1]
    for side in SIDES:
        if _card_size(side, scale)[1] * len(entries) + gap * (len(entries) - 1) <= osd_h * .82:
            break
    width, height = _card_size(side, scale)
    left = osd_w - margin - width
    bottom = osd_h - round(BOTTOM * scale)
    popup = information_popup.get_title_popup_bounds((osd_w, osd_h))
    if popup is not None and popup[2] + round(POPUP_GAP * scale) > left:
        bottom = popup[1] - round(POPUP_GAP * scale)          # a wide popup: sit above it
    stack_h = height * len(entries) + gap * (len(entries) - 1)
    top = max(margin, bottom - stack_h)

    shown = _smooth((t - SLIDE_AT) / SLIDE) * (1 - _smooth((t - GONE_AT) / FADE))
    press = _smooth((t - PRESS_AT) / PRESS)
    slide = round(60 * scale * (1 - _smooth((t - SLIDE_AT) / SLIDE)))
    image = Image.new("RGBA", (width + slide, stack_h))
    y = stack_h - height
    for name, card, points in entries:
        piece = _card_image(name, card, points, side, scale, press, showing["colors"][name])
        image.alpha_composite(piece, (slide, y))
        y -= height + gap
    if shown < 1:
        image.putalpha(image.getchannel("A").point(lambda value: round(value * shown)))
    if showing["overlay"] is None:
        showing["overlay"] = image_overlay.Overlay(player._p, top=True)
    showing["overlay"].update(image, (left, top))


def _card_size(side, scale):
    pad, chip_h, foot = 16 * scale, 46 * scale, 34 * scale
    grid = side * scale
    return round(grid + 2 * pad), round(chip_h + grid + foot + 2 * pad)


def _card_image(name, card, points, side, scale, press, colors):
    """One finished card: the name on their colours, the grid with its line in gold, the stamp, the card's count."""
    width, height = _card_size(side, scale)
    pad, chip_h, foot = 16 * scale, 46 * scale, 34 * scale
    grid = side * scale
    panel, ink = _panel_colors()
    image = Image.new("RGBA", (width, height), panel)
    draw = ImageDraw.Draw(image)
    background, text_color = colors

    px = max(10, round(28 * scale * side / 260))
    font, label = _fit(name, px, round(px * .68), grid - px)
    chip_w = round(_width(font, label)) + round(px * .9)
    mid, half = pad + chip_h / 2 - 4 * scale, round(px * .62)
    draw.rectangle((round(pad), round(mid - half), round(pad) + chip_w, round(mid + half)), fill=background)
    draw.text((pad + chip_w / 2, mid), label, font=font, fill=text_color, anchor="mm")

    top = pad + chip_h
    cell = grid / SIZE
    for spot in range(SIZE * SIZE):
        r, c = divmod(spot, SIZE)
        rect = (round(pad + c * cell + 1), round(top + r * cell + 1), round(pad + (c + 1) * cell - 2),
                round(top + (r + 1) * cell - 2))
        filled = spot in card.filled
        draw.rectangle(rect, fill=background if filled else WILD if spot == MID else EMPTY, outline=GRID_LINE)
        if filled:
            radius = cell * .14
            mx, my = (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2
            draw.ellipse((mx - radius, my - radius, mx + radius, my + radius), fill=text_color)
    for line in card.lines()[:1]:
        first, last = LINES[line][0], LINES[line][-1]
        p0 = (pad + (first % SIZE + .5) * cell, top + (first // SIZE + .5) * cell)
        p1 = (pad + (last % SIZE + .5) * cell, top + (last // SIZE + .5) * cell)
        draw.line((p0, p1), fill=BLACK, width=round(cell * .34))
        draw.line((p0, p1), fill=GOLD, width=round(cell * .22))

    note = f"CARD {card.number} · {card.themes} THEME{'S' if card.themes != 1 else ''}"
    draw.text((pad + grid / 2, top + grid + foot / 2 + 4 * scale), note,
              font=_font(max(8, round(20 * scale * side / 260)), note), fill=_mid_ink(), anchor="mm")
    if press > 0:
        _stamp(image, f"BINGO! · +{points}", (pad + grid / 2, top + grid * .72), max(8, round(grid * .13)),
               scale=1 + .5 * (1 - press), alpha=press)
    return image


def _stamp(canvas, text, center, px, scale=1.0, alpha=1.0, angle=-6):
    """Party Bingo's stamp: a label pressed on at an angle, gold with a white edge."""
    px = max(8, round(px * scale))
    font = _font(px, text)
    pad = round(px * .35)
    layer = Image.new("RGBA", (round(_width(font, text)) + 2 * pad + 8, round(px * 1.5) + 8))
    draw = ImageDraw.Draw(layer)
    draw.rectangle((4, 4, layer.width - 5, layer.height - 5), fill=(*GOLD[:3], 240), outline=WHITE,
                   width=max(3, px // 12))
    draw.text((layer.width / 2, layer.height / 2), text, font=font, fill=BLACK, anchor="mm")
    layer = layer.rotate(angle, expand=True, resample=Image.Resampling.BICUBIC)
    if alpha < 1:
        layer.putalpha(layer.getchannel("A").point(lambda value: round(value * alpha)))
    x = max(0, min(canvas.width - layer.width, round(center[0] - layer.width / 2)))
    y = max(0, min(canvas.height - layer.height, round(center[1] - layer.height / 2)))
    canvas.alpha_composite(layer, (x, y))
