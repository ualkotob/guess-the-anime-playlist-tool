"""mpv image overlays that look on the screen the way they were drawn.

mpv's overlay-add takes premultiplied alpha, but python-mpv's ImageOverlay sends a PIL image's straight alpha as it
is (its "pre-multiply" step, a composite onto a clear image, changes nothing). A see-through light colour then comes
out too bright: white at 60% shows as solid white on the GPU renderer, and wraps round to dark on the software one.
Overlay sends the pixels premultiplied, and skips that composite, which at 4K costs more than premultiplying does.
"""

import ctypes


def premultiplied(image):
    """An RGBA image's pixels as overlay-add takes them: BGRA, premultiplied."""
    return image.convert("RGBa").tobytes("raw", "BGRa")


class Overlay:
    """An image overlay on one of mpv's 64 overlay ids, kept in python-mpv's books: the lowest free id, or with top
    the highest (mpv draws overlays in id order, so that one is over the rest). The same calls as python-mpv's
    ImageOverlay: update(image, pos) and remove()."""

    def __init__(self, player, top=False):
        self.player = player
        if top:
            self.overlay_id = max(set(range(64)) - player.overlay_ids)
            player.overlay_ids.add(self.overlay_id)
        else:
            self.overlay_id = player.allocate_overlay_id()
        player.overlays[self.overlay_id] = self

    def update(self, image, pos=(0, 0)):
        """Show an RGBA image with its top left at pos. mpv copies the pixels while the command runs, so they only
        have to last that long."""
        width, height = image.size
        data = premultiplied(image)
        address = ctypes.cast(ctypes.c_char_p(data), ctypes.c_void_p).value
        self.player.overlay_add(self.overlay_id, pos[0], pos[1], f"&{address}", 0, "bgra", width, height, width * 4)

    def remove(self):
        self.player.remove_overlay(self.overlay_id)
