"""The shared drawing on the screen, for party games where one player draws (Fan Art, Abridged's Sketch stage): the
strokes paint themselves in as they arrive (taking about as long as they took the artist, quicker when several are
waiting), on white paper with a black edge. Any change here reaches every game that draws.

The drawing is painted at twice the size it shows and scaled down, so its edges are smooth.
"""

import math

from PIL import Image, ImageColor, ImageDraw

from _app_scripts.queue_round.party_stage import _fit
from _app_scripts.queue_round.sketch_ink import BUCKET_SIZE, CANVAS, FILL_SIZE, PALETTE, SIZES, bucket_rectangles, stroke_points


SUPERSAMPLE = 2
STROKE_MOST = 1.5           # seconds the board takes to draw one stroke in, at most
CATCH_UP = 4                # with strokes waiting, each draws in up to this many times quicker
FRAMES = 15                 # frames a second while strokes draw in
PAPER = (255, 255, 255)
COLORS = [ImageColor.getrgb(color) for color in PALETTE]


class Sketch:
    """The drawing so far, painted at twice the size it shows; new strokes draw themselves in, one at a time."""

    def __init__(self):
        self.key = None             # (game, turn): a new turn starts a blank page
        self.layer = None
        self.shown = []             # the strokes painted on the layer, as the game holds them
        self.started = None         # when the stroke drawing in now began
        self.small = None           # the layer scaled down, while nothing's drawing in

    def _kept(self, strokes):
        """How many of the strokes painted are still the game's (an undo or clear takes some away)."""
        kept = 0
        for mine, theirs in zip(self.shown, strokes):
            if mine is not theirs:
                break
            kept += 1
        return kept

    def busy(self, key, strokes):
        """Strokes are waiting to draw in, or the page needs painting again."""
        return key != self.key or len(strokes) != len(self.shown) or self._kept(strokes) != len(self.shown)

    @staticmethod
    def _paint(layer, stroke, share=1.0):
        scale = layer.width / CANVAS
        if stroke[1] == BUCKET_SIZE:
            # Paint the artist's exact region rather than re-flood-filling a differently sized raster.
            draw = ImageDraw.Draw(layer)
            for x, y, w, h in bucket_rectangles(stroke):
                left, top = math.floor(x * scale + .5), math.floor(y * scale + .5)
                right, bottom = math.floor((x + w) * scale + .5), math.floor((y + h) * scale + .5)
                if left < right and top < bottom:
                    draw.rectangle((left, top, right - 1, bottom - 1), fill=COLORS[stroke[0]])
            return
        points = stroke_points(stroke)
        points = points[:max(1, math.ceil(len(points) * share))]
        filled = stroke[1] == FILL_SIZE
        width = max(1, round(SIZES[0 if filled else stroke[1]] * scale))
        color = COLORS[stroke[0]]
        draw = ImageDraw.Draw(layer)
        xy = [(x * scale, y * scale) for x, y in points]
        if filled and share >= 1:
            draw.polygon(xy, fill=color)
            return
        radius = width / 2
        if len(xy) > 1:
            draw.line(xy, fill=color, width=width, joint="curve")
        for x, y in {xy[0], xy[-1]}:        # round ends
            draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=color)

    def frame(self, key, strokes, side, now, instant=False):
        """The drawing at side x side, the strokes caught up as far as they've drawn in by now."""
        size = side * SUPERSAMPLE
        kept = self._kept(strokes)
        if key != self.key or self.layer is None or self.layer.width != size or kept < len(self.shown):
            redraw = self.shown[:kept] if key == self.key else []
            self.key = key
            self.layer = Image.new("RGB", (size, size), PAPER)
            for stroke in redraw:       # strokes that had already drawn in come back at once
                self._paint(self.layer, stroke)
            self.shown = list(redraw)
            self.small = None
        waiting = strokes[len(self.shown):]
        if not waiting:
            self.started = None
        for index, stroke in enumerate(waiting):
            seconds = 0 if instant else min(stroke[2] / 10, STROKE_MOST) / min(len(waiting) - index, CATCH_UP)
            if self.started is None:
                self.started = now
            share = (now - self.started) / seconds if seconds > 0 else 1.0
            if share < 1:
                page = self.layer.copy()
                self._paint(page, stroke, share)
                return page.reduce(SUPERSAMPLE)
            self._paint(self.layer, stroke)
            self.shown.append(stroke)
            self.small = None
            self.started = self.started + seconds if index + 1 < len(waiting) else None
        if self.small is None:
            self.small = self.layer.reduce(SUPERSAMPLE)
        return self.small


def draw_paper(stage, canvas, sketch, key, strokes, paper, now, *, live, waiting_text=None):
    """The paper at (x, y, side) on the board, with a black edge: the drawing so far, or blank (with waiting_text
    faint in the middle) while there's none. live: strokes draw themselves in; otherwise they're there at once."""
    x, y, side = paper
    draw = ImageDraw.Draw(canvas)
    border = stage.border
    draw.rectangle((x - border, y - border, x + side + border - 1, y + side + border - 1), fill=(0, 0, 0, 255))
    if strokes is None:
        draw.rectangle((x, y, x + side - 1, y + side - 1), fill=(*PAPER, 255))
        if waiting_text:
            font, text = _fit(waiting_text, stage.fs(34), 10, side * .85)
            draw.text((x + side / 2, y + side / 2), text, font=font, fill=(0, 0, 0, 110), anchor="mm")
        return
    canvas.paste(sketch.frame(key, strokes, side, now, instant=not live), (x, y))


def animation_key(sketch, key, strokes, ink, now):
    """What changes the paper's frame: the ink, and the moment while strokes are drawing in (FRAMES a second)."""
    if strokes is None:
        return -1
    return ink, int(now * FRAMES) if sketch.busy(key, strokes) else -1
