"""Enough of python-mpv's MPV for the boards' image overlay (_app_scripts.playback.image_overlay): it hands out
overlay ids as python-mpv does, and keeps each image overlay-add is sent, turned back from premultiplied BGRA into
RGBA, in frames."""

import ctypes

from PIL import Image


class Player:
    def __init__(self, frames=None, size=None):
        self.frames = [] if frames is None else frames
        self.overlay_ids, self.overlays, self.removed = set(), {}, []
        self.force_window = False

    def allocate_overlay_id(self):
        overlay_id = min(set(range(64)) - self.overlay_ids)
        self.overlay_ids.add(overlay_id)
        return overlay_id

    def overlay_add(self, overlay_id, x, y, source, offset, fmt, width, height, stride):
        assert source.startswith("&") and fmt == "bgra" and stride == width * 4 and not offset
        data = ctypes.string_at(int(source[1:]), height * stride)
        self.frames.append(Image.frombuffer("RGBa", (width, height), data, "raw", "BGRa", 0, 1).convert("RGBA"))

    def remove_overlay(self, overlay_id):
        self.removed.append(overlay_id)
        self.overlay_ids.discard(overlay_id)
        self.overlays.pop(overlay_id, None)

    def command(self, *_args):
        pass
