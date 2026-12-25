"""The shared drawing for party games where one player draws on the player page (Fan Art, Abridged's Sketch stage):
the stroke format, its checks, and the drawing's state with undo, redo and clear. Any change here reaches every
game that draws.

A drawing is a list of strokes, each [colour, size, tenths of a second it took, x, y, dx, dy, dx, dy, ...] on a
square canvas 0-1000 across: the first point absolute, the rest steps from the point before.
The special fill size marks a closed polygon whose interior is filled once its outline is drawn.
A bucket fill carries the artist's filled region as a list of rectangles [colour, bucket size, 0, x, y, w, h, ...]
so every viewer paints the same region at their own display resolution.
"""

CANVAS = 1000           # the canvas is this many units across, both ways
PALETTE = ("#000000", "#555555", "#aaaaaa", "#ffffff", "#f2c6a0", "#8b5a2b", "#e53935",
           "#fb8c00", "#fdd835", "#43a047", "#00897b", "#1e88e5", "#8e24aa", "#f06292")
ERASER = 3              # the eraser draws in the canvas colour: white
SIZES = (6, 16, 40)     # brush widths, in canvas units
FILL_SIZE = len(SIZES)    # a filled shape uses the same points as its outline
BUCKET_SIZE = FILL_SIZE + 1   # a bucket fill is a set of rectangles on the canonical canvas
MOST_POINTS = 1000      # points in one stroke
MOST_TENTHS = 600       # a stroke's recorded length, in tenths of a second
MOST_INK = 30_000       # numbers in a whole drawing (about 100 KB as JSON): past this the canvas is full
MOST_OPS = 64           # strokes and editing actions in one message from the artist


def stroke_problem(stroke):
    """Why a stroke from the artist can't be used, or None. Steps are only checked one at a time: a point that
    wanders off the canvas is clipped where it's drawn."""
    if not isinstance(stroke, list) or not 5 <= len(stroke) <= MOST_INK or len(stroke) % 2 == 0:
        return "shape"
    if any(type(number) is not int for number in stroke):
        return "numbers"
    color, size, tenths, x, y = stroke[:5]
    if not (0 <= color < len(PALETTE) and 0 <= size <= BUCKET_SIZE and 0 <= tenths <= MOST_TENTHS
            and 0 <= x <= CANVAS and 0 <= y <= CANVAS):
        return "range"
    if size == BUCKET_SIZE:
        if len(stroke) < 7 or (len(stroke) - 3) % 4 or tenths:
            return "shape"
        for left, top, width, height in bucket_rectangles(stroke):
            if not (0 <= left < CANVAS and 0 <= top < CANVAS and 1 <= width <= CANVAS - left
                    and 1 <= height <= CANVAS - top):
                return "range"
        return None
    if len(stroke) > 3 + 2 * MOST_POINTS:
        return "shape"
    if any(not -CANVAS <= step <= CANVAS for step in stroke[5:]):
        return "range"
    if size == FILL_SIZE:
        points = stroke_points(stroke)
        if len(set(points)) < 3 or points[0] != points[-1]:
            return "range"
    return None


def clean_ops(ops):
    """An artist's message: strokes, "u" (undo), "r" (redo) and "c" (clear), in order; None if anything's off."""
    if not isinstance(ops, list) or not 0 < len(ops) <= MOST_OPS:
        return None
    for op in ops:
        if op not in ("u", "r", "c") and stroke_problem(op) is not None:
            return None
    return ops


def bucket_rectangles(stroke):
    """A paint bucket's filled regions as (left, top, width, height) in canvas units."""
    for index in range(3, len(stroke), 4):
        yield tuple(stroke[index:index + 4])


def stroke_points(stroke):
    """A stroke's points as absolute (x, y)."""
    x, y = stroke[3], stroke[4]
    points = [(x, y)]
    for index in range(5, len(stroke) - 1, 2):
        x += stroke[index]
        y += stroke[index + 1]
        points.append((x, y))
    return points


class Ink:
    """A game's drawing, mixed into its PartyGame: the strokes, the ones undone (for redo), and a counter the session
    relays the drawing by. The game says who draws and when (ink_artist, ink_shown, ink_live)."""

    def _init_ink(self):
        self.strokes = []
        self.redo_strokes = []      # undone strokes, most recently undone last
        self.ink_size = 0           # numbers in the drawing, for the cap
        self.ink_refused = False    # a stroke didn't fit (until an undo or clear makes room)
        self.ink = 0                # changes with every stroke, undo and clear (the session relays the drawing)
        self.cuts = []              # (ink, strokes kept) for each undo and clear, so the relay knows what's gone

    def _reset_ink(self):
        """A blank page (a new turn, or a new drawing in it)."""
        self.strokes, self.ink_size, self.cuts, self.ink_refused = [], 0, [], False
        self.redo_strokes = []
        self.ink += 1

    def _apply_ink(self, ops):
        """The artist's strokes, undos, redos and clears, in order (already checked by clean_ops)."""
        for op in ops:
            if op == "u":
                if self.strokes:
                    stroke = self.strokes.pop()
                    self.redo_strokes.append(stroke)
                    self.ink_size -= len(stroke)
                    self.ink += 1
                    self.cuts.append((self.ink, len(self.strokes)))
                    self.ink_refused = False
            elif op == "r":
                if self.redo_strokes:
                    stroke = self.redo_strokes.pop()
                    self.strokes.append(stroke)
                    self.ink_size += len(stroke)
                    self.ink += 1
            elif op == "c":
                self.redo_strokes.clear()
                if self.strokes:
                    self.strokes, self.ink_size = [], 0
                    self.ink += 1
                    self.cuts.append((self.ink, 0))
                    self.ink_refused = False
            elif self.ink_size + len(op) <= MOST_INK:     # the artist's page stops at the same point
                self.redo_strokes.clear()
                self.strokes.append(op)
                self.ink_size += len(op)
                self.ink += 1
            elif not self.ink_refused:
                self.ink_refused = True
                self._touch()
        return True

    def ink_since(self, ink, count):
        """What a page that has `count` strokes as of `ink` needs: (strokes to keep, strokes to add)."""
        keep = min([count, *(kept for at, kept in self.cuts if at > ink)])
        keep = min(keep, len(self.strokes))
        return keep, self.strokes[keep:]

    # ── what the game says about its drawing (for the relay) ──
    def ink_artist(self):
        """Who draws (their page made the strokes), or None."""
        raise NotImplementedError

    def ink_page(self):
        """Which drawing this is (a new one starts a blank page on every player page): the artist's messages carry
        it as their "turn"."""
        raise NotImplementedError

    def ink_shown(self):
        """The drawing is on the player pages now (drawing, or still shown after)."""
        raise NotImplementedError

    def ink_live(self):
        """Strokes are still coming: pages get them in paced batches."""
        raise NotImplementedError
