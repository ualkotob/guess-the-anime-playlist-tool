import json
from types import SimpleNamespace

import pytest

from core.game_state import GameState
from _app_scripts.data import config_io
from _app_scripts.playback import transport
from _app_scripts.playlists import playlist


@pytest.mark.parametrize("retired", [None, True, False])
def test_startup_fills_missing_playlist_fields_without_saving(tmp_path, monkeypatch, retired):
    path = tmp_path / "config.json"
    saved = {"playlist": {"playlist": ["theme.webm"], "current_index": 0}}
    if retired is not None:
        saved["show_retired_party_games"] = retired
    path.write_text(json.dumps(saved), encoding="utf-8")
    app = GameState()
    app.widgets.root = SimpleNamespace(title=lambda title: titles.append(title))
    titles = []
    index_refresh = []
    live_playlist = app.metadata.playlist
    monkeypatch.setattr(config_io, "CONFIG_FILE", str(path))
    monkeypatch.setattr(config_io, "state", app)
    monkeypatch.setattr(transport, "state", app)
    monkeypatch.setattr(transport, "set_rules", lambda: None)
    monkeypatch.setattr(transport, "update_current_index", lambda *, save: index_refresh.append(save))
    monkeypatch.setattr(transport.web_server, "is_running", lambda: False)
    monkeypatch.setattr(transport.session_stats, "get_themes_played_count", lambda: 0)
    monkeypatch.setattr(config_io.audio_toggles, "set_volume", lambda _volume: None)
    monkeypatch.setattr(config_io.metadata_fetch, "set_credentials", lambda *_args: None)
    monkeypatch.setattr(config_io.scoreboard_control, "load_rules", lambda _file: {})
    monkeypatch.setattr(config_io.scoreboard_control, "send_colors", lambda *_args: None)
    monkeypatch.setattr(config_io.utils, "_load_settings_presets", lambda _folder: {})
    monkeypatch.setattr(config_io.web_server, "set_host_password", lambda _password: None)

    config_io.load_config()

    assert app.metadata.playlist is live_playlist
    assert live_playlist == {**playlist.BLANK_PLAYLIST, **saved["playlist"]}
    assert titles
    assert index_refresh == [False]
    assert app.config.show_retired_party_games == bool(retired)
    assert json.loads(path.read_text(encoding="utf-8")) == saved
