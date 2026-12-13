from types import SimpleNamespace

import pytest
from PIL import Image

from _app_scripts.data import config_io
from _app_scripts.information import information_popup
from _app_scripts.queue_round.lightning_rounds import (
    character_parts_overlay,
    characters_overlay,
    lightning_manager,
    lightning_settings,
)


def test_characters_stay_during_answer_by_default(monkeypatch):
    monkeypatch.setattr(
        lightning_manager.state.lightning, "current_light_mode", "characters"
    )
    monkeypatch.setattr(
        lightning_manager.state.playback,
        "lightning_mode_settings",
        {"characters": {}},
    )

    assert (
        lightning_settings.lightning_mode_settings_default["characters"]
        ["show_characters_during_answer"]
        is True
    )
    assert lightning_manager._should_keep_characters() is True


def test_character_answer_overlay_can_be_disabled(monkeypatch):
    monkeypatch.setattr(
        lightning_manager.state.lightning, "current_light_mode", "characters"
    )
    monkeypatch.setattr(
        lightning_manager.state.playback,
        "lightning_mode_settings",
        {"characters": {"show_characters_during_answer": False}},
    )

    assert lightning_manager._should_keep_characters() is False


def test_prefetched_character_names_stay_aligned_with_images(monkeypatch):
    class Root:
        def winfo_screenwidth(self):
            return 1920

        def winfo_screenheight(self):
            return 1080

    monkeypatch.setattr(characters_overlay.state.widgets, "root", Root())
    monkeypatch.setattr(characters_overlay.random, "shuffle", lambda _items: None)
    monkeypatch.setattr(
        characters_overlay.image_loader,
        "load_image_from_url",
        lambda url, size=None: url,
    )
    data = {
        "characters": [
            ["a", "Appear One", "appear-1.jpg"],
            ["a", "Appear Two", "appear-2.jpg"],
            ["s", "Supporting", "support.jpg"],
            ["m", "Main", "main.jpg"],
        ]
    }

    result = characters_overlay.get_characters_round_characters(
        data=data, queue=True, include_names=True
    )

    assert result["names"] == [
        "Appear One",
        "Appear Two",
        "Supporting",
        "Main",
    ]
    assert [image.rsplit("/", 1)[-1] for image in result["images"]] == [
        "appear-1.jpg",
        "appear-2.jpg",
        "support.jpg",
        "main.jpg",
    ]


def test_character_names_are_drawn_only_for_answer_view(monkeypatch):
    captions = []

    class ImageOverlay:
        def update(self, _canvas):
            pass

    class Backend:
        osd_width = 400
        osd_height = 300

        def create_image_overlay(self):
            return ImageOverlay()

    class Player:
        _p = Backend()

    images = [Image.new("RGBA", (100, 100), "red") for _ in range(2)]
    monkeypatch.setattr(characters_overlay.state.widgets, "player", Player())
    monkeypatch.setattr(characters_overlay, "characters_round_characters", images)
    monkeypatch.setattr(
        characters_overlay, "characters_round_names", ["Alpha", "Beta"]
    )
    monkeypatch.setattr(characters_overlay, "_characters_img_overlay", None)
    monkeypatch.setattr(characters_overlay, "characters_overlay_boxes", {})
    monkeypatch.setattr(characters_overlay.ImageTk, "getimage", lambda image: image)
    monkeypatch.setattr(
        characters_overlay,
        "_draw_character_caption",
        lambda _draw, name, *_args: captions.append(name),
    )

    characters_overlay.toggle_characters_overlay(
        num_characters=2, show_names=False
    )
    assert captions == []

    characters_overlay.toggle_characters_overlay(
        num_characters=2, show_names=True
    )
    assert captions == ["Alpha", "Beta"]


@pytest.mark.parametrize("mode", ["characters", "image"])
def test_answer_overlay_reflows_when_anilist_row_is_toggled(monkeypatch, mode):
    frames = []
    image_overlay = SimpleNamespace(update=frames.append, remove=lambda: None)
    backend = SimpleNamespace(
        osd_width=640, osd_height=360, create_image_overlay=lambda: image_overlay
    )
    state = information_popup.state
    monkeypatch.setattr(state.widgets, "player", SimpleNamespace(_p=backend))
    monkeypatch.setattr(state.info_display, "_title_popup_intent", True)
    monkeypatch.setattr(state.config, "show_anilist_row", False)
    monkeypatch.setattr(state.metadata, "anilist_metadata", {"1": {"score": 90}})
    monkeypatch.setattr(state.playback, "currently_playing", {
        "data": {"title": "Example Anime", "studios": ["Example Studio"], "anilist": 1}
    })
    monkeypatch.setattr(config_io, "save_config", lambda: None)
    monkeypatch.setattr(information_popup, "_title_popup_layout", None)
    monkeypatch.setattr(information_popup, "_title_popup_info_type_cache", None)
    monkeypatch.setattr(information_popup, "_title_popup_anim_args", None)
    monkeypatch.setattr(information_popup, "_title_popup_anim_state", None)
    monkeypatch.setattr(information_popup, "_osd_command", lambda *args: None)
    monkeypatch.setattr(characters_overlay.ImageTk, "getimage", lambda image: image)
    monkeypatch.setattr(characters_overlay, "characters_overlay_boxes", {})
    monkeypatch.setattr(character_parts_overlay, "_character_image_answer_view", False)

    image = Image.new("RGBA", (100, 150), "red")
    if mode == "characters":
        monkeypatch.setattr(characters_overlay, "_characters_img_overlay", None)
        monkeypatch.setattr(characters_overlay, "characters_round_characters", [image] * 4)
        characters_overlay.toggle_characters_overlay(show_names=True)
    else:
        monkeypatch.setattr(character_parts_overlay, "character_image_overlay", None)
        monkeypatch.setattr(character_parts_overlay, "_character_image_overlay_source", None)
        character_parts_overlay.toggle_character_image_overlay(image, answer_view=True)
    centered = frames[-1].getbbox()

    information_popup._render_title_popup(None)
    off = frames[-1].getbbox()
    information_popup.toggle_anilist_row()
    on = frames[-1].getbbox()
    assert on[1] < off[1] <= centered[1]
    assert on[3] == information_popup.get_title_popup_bounds((640, 360))[1] - 4

    frame_count = len(frames)
    information_popup._draw_title_popup_osd(*information_popup._title_popup_anim_args, y_offset=40)
    assert len(frames) == frame_count

    information_popup.toggle_anilist_row()
    assert frames[-1].getbbox() == off
    information_popup._hide_title_popup_osd()
    assert frames[-1].getbbox() == centered

    # A missing AniList row does not change settled bounds or redraw the overlay.
    state.metadata.anilist_metadata.clear()
    information_popup._render_title_popup(None)
    frame_count = len(frames)
    information_popup.toggle_anilist_row()
    assert len(frames) == frame_count


def test_popup_clearance_requires_horizontal_overlap(monkeypatch):
    monkeypatch.setattr(information_popup, "get_title_popup_bounds", lambda _: (220, 300, 380, 360))

    assert information_popup.get_title_popup_upward_shift((640, 360), (50, 150, 220, 340)) == 0
    assert information_popup.get_title_popup_upward_shift((640, 360), (200, 150, 430, 290)) == 0
    assert information_popup.get_title_popup_upward_shift((640, 360), (200, 20, 430, 335)) == 20
