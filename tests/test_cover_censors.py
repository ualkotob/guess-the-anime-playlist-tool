import json

import pytest
from PIL import Image

from _app_scripts.toggles import censors, cover_censors


@pytest.fixture
def files(tmp_path, monkeypatch):
    folder = tmp_path / "covers"
    folder.mkdir()
    monkeypatch.setattr(cover_censors, "COVER_FOLDER", str(folder))
    monkeypatch.setattr(cover_censors, "OWN_FILE", str(folder / "cover_censors.json"))
    monkeypatch.setattr(cover_censors, "SHIPPED_FILE", str(folder / "ramuns_cover_censors.json"))
    monkeypatch.setattr(censors, "censors_enabled", True)
    cover_censors.reload()
    yield folder
    cover_censors.reload()


BOX = {"pos_x": 50.0, "pos_y": 100.0, "size_w": 80.0, "size_h": 20.0, "color": "#ff0000", "shape": None, "rotation": None}
URL = "https://cdn.myanimelist.net/images/anime/1773/155779l.jpg"


def test_the_same_cover_in_any_size_or_host_is_the_same_cover():
    assert cover_censors.cover_id(URL) == cover_censors.cover_id("https://myanimelist.net/images/anime/1773/155779.jpg")
    assert cover_censors.cover_id(URL) == cover_censors.cover_id("https://cdn.myanimelist.net/images/anime/1773/155779t.webp")
    assert cover_censors.cover_id(URL) != cover_censors.cover_id("https://cdn.myanimelist.net/images/anime/1773/155780l.jpg")
    assert cover_censors.cover_id("https://s4.anilist.co/file/x.jpg") == "https://s4.anilist.co/file/x.jpg"


def test_your_entries_win_over_shipped_ones_and_a_replaced_cover_doesnt_count(files):
    (files / "ramuns_cover_censors.json").write_text(json.dumps({
        "1": {"cover": URL, "checked": True, "boxes": [BOX]},
        "2": {"cover": URL, "checked": True, "boxes": []}}))
    (files / "cover_censors.json").write_text(json.dumps({"2": {"cover": URL, "checked": False, "boxes": [BOX]}}))
    cover_censors.reload()
    assert cover_censors.entry("1", URL)["boxes"] == [BOX]
    assert cover_censors.entry(2, URL)["checked"] is False                  # yours
    assert cover_censors.is_checked("1", "https://myanimelist.net/images/anime/1773/155779.jpg")
    assert cover_censors.entry("1", "https://cdn.myanimelist.net/images/anime/9/999l.jpg") is None   # MAL replaced it
    assert cover_censors.entry("3", URL) is None


def test_boxes_sit_where_video_censor_boxes_would():
    assert cover_censors.box_rect(BOX, 200, 300) == (20, 240, 180, 300)     # centred, at the bottom
    assert cover_censors.box_rect({"pos_x": 0, "pos_y": 0, "size_w": 50, "size_h": 10}, 200, 300) == (0, 0, 100, 30)
    assert cover_censors.box_rect({"pos_x": 100, "pos_y": 50, "size_w": 50, "size_h": 10}, 200, 300) == (100, 135, 200, 165)


def test_an_automatic_box_takes_the_colour_of_the_art_around_it():
    image = Image.new("RGB", (100, 100), (20, 120, 200))
    image.paste((255, 255, 255), (30, 40, 70, 60))         # a white "title" in the middle
    box = {"pos_x": 50, "pos_y": 50, "size_w": 40, "size_h": 20, "color": None}
    out = cover_censors.draw_boxes(image, [box])
    assert out.getpixel((50, 50))[:3] == (20, 120, 200)     # the title is gone, in the background's colour
    assert out.getpixel((5, 5))[:3] == (20, 120, 200)


def test_painted_boxes_cover_the_title_and_censors_off_leaves_covers_alone(files, monkeypatch):
    cover_censors.save("7", {"cover": URL, "checked": True, "boxes": [BOX]})
    image = Image.new("RGB", (200, 300), (0, 0, 0))
    out = cover_censors.apply(image, "7", URL)
    assert out.mode == "RGB" and out.getpixel((100, 280)) == (255, 0, 0) and out.getpixel((100, 100)) == (0, 0, 0)
    ellipse = cover_censors.draw_boxes(image, [{**BOX, "shape": "ellipse"}])
    assert ellipse.getpixel((21, 241))[:3] == (0, 0, 0) and ellipse.getpixel((100, 270))[:3] == (255, 0, 0)
    monkeypatch.setattr(censors, "censors_enabled", False)
    assert cover_censors.apply(image, "7", URL) is image


def test_saving_keeps_only_the_formats_fields_and_none_removes_yours(files):
    cover_censors.save("10", {"cover": URL, "checked": 1, "extra": "x",
                              "boxes": [{**BOX, "pos_x": 140, "color": "red", "shape": "star", "size_w": 0},
                                        {**BOX, "color": "#00ff00", "rotation": 12.345, "note": "y"}]})
    saved = json.loads((files / "cover_censors.json").read_text())
    assert saved == {"10": {"cover": URL, "checked": True, "boxes": [
        {"pos_x": 50.0, "pos_y": 100.0, "size_w": 80.0, "size_h": 20.0, "color": "#00ff00", "shape": None,
         "rotation": 12.35}]}}
    cover_censors.save("10", None)
    assert json.loads((files / "cover_censors.json").read_text()) == {}


def test_cover_rounds_know_where_the_censor_boxes_are_and_zoom_doesnt_open_on_one(files, monkeypatch):
    from core.game_state import state
    from _app_scripts.queue_round.lightning_rounds import image_reveal_overlays as overlays

    cover_censors.save("5", {"cover": URL, "checked": True, "boxes": [BOX]})
    monkeypatch.setattr(state.lightning, "light_mode", "cover")
    monkeypatch.setattr(state.lightning, "fixed_current_round", {})
    monkeypatch.setattr(state.playback, "currently_playing", {"data": {"mal": "5", "cover": URL}})
    assert overlays._censor_rects((200, 300)) == [(20, 240, 180, 300)]
    assert overlays._overlaps((0, 250, 30, 260), [(20, 240, 180, 300)])
    assert not overlays._overlaps((0, 0, 20, 240), [(20, 240, 180, 300)])
    # Busy stripes under the box would draw the zoom there; it opens somewhere else instead.
    image = Image.new("L", (200, 300), 128)
    for x in range(0, 200, 2):
        image.paste(255, (x, 240, x + 1, 300))
    image.paste(0, (0, 0, 10, 10))
    for _ in range(20):
        x, y, crop_w, crop_h = overlays.pick_interesting_zoom_crop(image.convert("RGB"))
        view = (x + crop_w // 2 - 200 // 32, y + crop_h // 2 - 300 // 32, x + crop_w // 2 + 200 // 32, y + crop_h // 2 + 300 // 32)
        assert not overlays._overlaps(view, [(20, 240, 180, 300)])
    monkeypatch.setattr(state.lightning, "light_mode", "image")
    assert overlays._censor_rects((200, 300)) == []                 # the image round's picture isn't the cover


def test_the_video_censor_loader_leaves_the_cover_files_alone(tmp_path, monkeypatch):
    (tmp_path / "censors.json").write_text(json.dumps({"Show-OP1.webm": []}))
    (tmp_path / "ramuns_censors.json").write_text(json.dumps({"Show-ED1.webm": []}))
    (tmp_path / "cover_censors.json").write_text(json.dumps({"1": {"cover": URL, "checked": True, "boxes": []}}))
    (tmp_path / "ramuns_cover_censors.json").write_text(json.dumps({"2": {"cover": URL, "checked": True, "boxes": []}}))
    monkeypatch.setattr(censors, "CENSORS_FOLDER", str(tmp_path))
    monkeypatch.setattr(censors, "CENSOR_JSON_FILE", str(tmp_path / "censors.json"))
    monkeypatch.setattr(censors, "censor_list", {})
    monkeypatch.setattr(censors, "other_censor_lists", [])
    censors.load_censors()
    assert censors.censor_list == {"Show-OP1.webm": []}
    assert censors.other_censor_lists == [{"Show-ED1.webm": []}]
