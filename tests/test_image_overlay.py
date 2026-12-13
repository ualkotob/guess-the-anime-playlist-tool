import ctypes

from PIL import Image

from _app_scripts.playback.image_overlay import Overlay, premultiplied


class Player:
    """python-mpv's overlay books, and what overlay-add was sent (read while the call runs, as mpv does)."""

    def __init__(self, taken=()):
        self.overlay_ids, self.overlays, self.sent, self.removed = set(taken), {}, [], []

    def allocate_overlay_id(self):
        overlay_id = min(set(range(64)) - self.overlay_ids)
        self.overlay_ids.add(overlay_id)
        return overlay_id

    def overlay_add(self, overlay_id, x, y, source, offset, fmt, width, height, stride):
        self.sent.append((overlay_id, (x, y), fmt, (width, height), stride, ctypes.string_at(int(source[1:]), height * stride)))

    def remove_overlay(self, overlay_id):
        self.removed.append(overlay_id)
        self.overlay_ids.discard(overlay_id)
        del self.overlays[overlay_id]


def test_pixels_go_premultiplied_so_see_through_white_stays_see_through():
    image = Image.new("RGBA", (3, 1))
    image.putdata([(255, 255, 255, 150), (10, 20, 30, 255), (200, 100, 50, 0)])
    assert premultiplied(image) == bytes([150, 150, 150, 150, 30, 20, 10, 255, 0, 0, 0, 0])    # BGRA


def test_an_overlay_takes_the_lowest_free_id_or_the_top_one_and_sends_what_it_shows():
    player = Player(taken={0, 63})
    board, top = Overlay(player), Overlay(player, top=True)
    assert (board.overlay_id, top.overlay_id) == (1, 62)
    assert player.overlays == {1: board, 62: top} and player.overlay_ids == {0, 1, 62, 63}
    image = Image.new("RGBA", (2, 2), (255, 255, 255, 150))
    board.update(image, pos=(5, 7))
    assert player.sent == [(1, (5, 7), "bgra", (2, 2), 8, bytes([150] * 16))]
    board.remove()
    assert player.removed == [1] and 1 not in player.overlay_ids
