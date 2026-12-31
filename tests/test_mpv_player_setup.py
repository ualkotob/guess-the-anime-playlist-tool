from types import SimpleNamespace

import pytest

from _app_scripts.playback import mpv_player_setup


class FakeMpv(dict):
    """An mpv.MPV stand-in that records options set after construction."""

    def __init__(self, unknown_option=None, **_options):
        super().__init__()
        self.unknown_option = unknown_option

    def __setitem__(self, name, value):
        if name == self.unknown_option:
            raise AttributeError("mpv property does not exist")
        super().__setitem__(name, value)


@pytest.fixture
def create(monkeypatch):
    monkeypatch.setattr(mpv_player_setup, "MediaPlayer", lambda raw: raw)
    monkeypatch.setattr(mpv_player_setup.mpv_events, "register_observers", lambda _player: None)
    return lambda **fake: mpv_player_setup.create_player(
        SimpleNamespace(MPV=lambda **options: FakeMpv(**fake, **options)))


def test_overlay_colors_are_not_adapted_to_the_monitor(create):
    assert create()["target-contrast"] == "1000"


def test_player_still_starts_on_an_mpv_without_the_option(create):
    assert "target-contrast" not in create(unknown_option="target-contrast")
