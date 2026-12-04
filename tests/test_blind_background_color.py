"""Queued blind rounds must replace sampled black with a visible color."""

from types import SimpleNamespace

from PIL import ImageColor
import pytest

from _app_scripts.playback import blind_screen, transport


@pytest.fixture
def blind_color(monkeypatch):
    drawn = []
    root = SimpleNamespace(
        winfo_rgb=lambda color: tuple(channel * 257 for channel in ImageColor.getrgb(color)),
        after=lambda *_args: None,
    )
    monkeypatch.setattr(blind_screen.state.widgets, "root", root)
    monkeypatch.setattr(blind_screen, "black_overlay", None)
    monkeypatch.setattr(blind_screen, "blind_enabled", False)
    monkeypatch.setattr(blind_screen, "_blind_osd_color_cache", None)
    monkeypatch.setattr(blind_screen, "_set_blind_osd_alpha", lambda color, alpha: drawn.append((color, alpha)))
    monkeypatch.setattr(blind_screen.information_popup, "_register_mpv_tracked_window", lambda *_args: None)
    monkeypatch.setattr(blind_screen.censors, "get_random_blind_color", lambda: "#754fc0")
    return drawn


@pytest.mark.parametrize("sample", ["#000000", "#101010", "black", "#000", None])
def test_queued_blind_round_replaces_dark_or_missing_frame_color(monkeypatch, blind_color, sample):
    loads = []
    monkeypatch.setattr(transport.state.widgets, "player", SimpleNamespace(set_media=lambda *a, **k: loads.append((a, k))))
    monkeypatch.setattr(transport.state.lightning, "light_mode", None)
    monkeypatch.setattr(blind_screen, "blind_round_toggle", True)
    monkeypatch.setattr(transport.peek_dispatch, "peek_round_toggle", False)
    monkeypatch.setattr(transport.peek_dispatch, "mute_peek_round_toggle", False)
    monkeypatch.setattr(blind_screen.censors, "get_image_color", lambda: sample)

    transport._load_incoming_media("queued.webm")

    assert blind_color == [("#754fc0", 255)]
    assert blind_screen._blind_osd_color_cache == "#754fc0"
    assert loads[0][1] == {"start_seconds": None, "cover_video": True, "defer_audio": False}


def test_blind_preserves_a_visible_sample(monkeypatch, blind_color):
    monkeypatch.setattr(blind_screen.censors, "get_image_color", lambda: "#639cac")
    blind_screen.set_black_screen(True)
    assert blind_color == [("#639cac", 255)]


def test_explicit_black_cover_is_preserved(monkeypatch, blind_color):
    monkeypatch.setattr(blind_screen.censors, "get_image_color", lambda: pytest.fail("explicit color sampled a frame"))
    blind_screen.set_black_screen(True, color="black")
    assert blind_color == [("black", 255)]
