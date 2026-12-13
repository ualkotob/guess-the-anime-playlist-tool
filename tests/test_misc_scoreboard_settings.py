import json
from types import SimpleNamespace

from core.game_state import state
from _app_scripts.bonus import answers
from _app_scripts.data import config_io
from _app_scripts.file import scoreboard_control, session_stats
from _app_scripts.file.web_server import web_host_actions, web_server
from _app_scripts.playback import transport


def test_player_names_include_current_roster_and_refresh_from_exports(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    data = tmp_path / "scoreboard_data"
    data.mkdir()
    leaderboard = data / "scoreboard_leaderboard.json"
    scores = data / "scoreboard_scores.json"
    leaderboard.write_text(json.dumps(["Returning", "New"]), encoding="utf-8")
    scores.write_text(json.dumps({"players": [{"name": "New"}, {"name": "Newest"}]}), encoding="utf-8")

    assert web_host_actions._get_player_names() == ["Returning", "New", "Newest"]

    leaderboard.write_text(json.dumps(["Returning", "New", "Archived"]), encoding="utf-8")
    scores.write_text(json.dumps({"players": []}), encoding="utf-8")
    assert web_host_actions._get_player_names() == ["Returning", "New", "Archived"]


def test_player_names_can_use_either_export_independently(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    data = tmp_path / "scoreboard_data"
    data.mkdir()
    leaderboard = data / "scoreboard_leaderboard.json"
    scores = data / "scoreboard_scores.json"
    scores.write_text(json.dumps({"players": [{"name": "Current"}]}), encoding="utf-8")

    assert web_host_actions._get_player_names() == ["Current"]

    leaderboard.write_text(json.dumps(["Saved"]), encoding="utf-8")
    scores.write_text("{", encoding="utf-8")
    assert web_host_actions._get_player_names() == ["Saved"]


def test_player_names_refresh_once_per_scoreboard_revision(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    data = tmp_path / "scoreboard_data"
    data.mkdir()
    scores = data / "scoreboard_scores.json"
    names = ["First"]
    emitted_names = []
    emitted_scores = []
    monkeypatch.setattr(web_server, "_player_names_provider", lambda: names.copy())
    monkeypatch.setattr(web_server, "_session_player_names", None)
    monkeypatch.setattr(web_server, "FLASK_AVAILABLE", True)
    monkeypatch.setattr(web_server, "_socketio", SimpleNamespace(emit=lambda event, payload: emitted_names.append((event, payload))))
    monkeypatch.setattr(web_server, "push_scores", emitted_scores.append)
    monkeypatch.setattr(answers, "_last_player_names_revision", None)
    monkeypatch.setattr(answers, "_last_pushed_scores_snapshot", {})

    scores.write_text(json.dumps({"player_names_revision": 1, "players": []}), encoding="utf-8")
    answers._push_web_scores()
    names[:] = ["Switched"]
    answers._push_web_scores()
    assert web_server._get_session_player_names() == ["First"]
    assert emitted_names == [("player_names", ["First"])]

    scores.write_text(json.dumps({"player_names_revision": 2, "players": []}), encoding="utf-8")
    answers._push_web_scores()
    assert web_server._get_session_player_names() == ["Switched"]
    assert emitted_names[-1] == ("player_names", ["Switched"])
    assert emitted_scores == [{"players": []}] * 3


def test_web_poll_refreshes_scores_when_preferences_change(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    data = tmp_path / "scoreboard_data"
    data.mkdir()
    scores = data / "scoreboard_scores.json"
    prefs = data / "scoreboard_config.json"
    emitted = []
    monkeypatch.setattr(web_server, "push_scores", emitted.append)
    monkeypatch.setattr(answers, "_scoreboard_scores_version", None)
    monkeypatch.setattr(answers, "_last_pushed_scores_snapshot", {})
    monkeypatch.setattr(answers, "_schedule_web_poll", lambda: None)
    monkeypatch.setattr(answers, "_web_poll_job", None)
    monkeypatch.setattr(state.lists, "list_loaded", "")
    for getter in ("get_answers", "get_served", "get_removals", "get_emojis"):
        monkeypatch.setattr(web_server, getter, list)

    scores.write_text('{"players": []}', encoding="utf-8")
    answers._poll_web_answers()
    prefs.write_text('{"style": {"player_sort": {"selected": "az"}}}', encoding="utf-8")
    answers._poll_web_answers()
    answers._poll_web_answers()

    assert len(emitted) == 2
    assert emitted[0] == {"players": []}
    assert emitted[1]["player_sort"] == "az"


def test_new_session_and_reset_request_scoreboard_player_names(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(session_stats, "session_data", [])
    monkeypatch.setattr(session_stats, "session_start_time", None)
    monkeypatch.setattr(session_stats, "_last_web_revealed_theme_entry", None)
    monkeypatch.setattr(session_stats, "_last_web_session_lines", None)
    monkeypatch.setattr(web_server, "push_session_history", lambda *a, **kw: None)
    monkeypatch.setattr(transport, "update_playlist_name", lambda: None)
    monkeypatch.setattr(scoreboard_control, "AVAILABLE", True)
    calls = []
    monkeypatch.setattr(scoreboard_control, "send_command", calls.append)
    monkeypatch.setattr(web_server, "refresh_player_names", lambda: calls.append("web"))

    session_stats.create_new_session()
    session_stats.reset_session_history(confirm=False)

    assert calls == ["web", "[REFRESH_PLAYER_NAMES]"] * 2


def test_sync_scoreboard_colors_setting_defaults_on():
    setting = next(
        item
        for item in config_io.SETTINGS_SCHEMA
        if item["key"] == "SYNC_SCOREBOARD_COLORS"
    )

    assert setting["default"] is True
    assert setting["requires_scoreboard"] is True
    assert setting["label"] == "Sync Scoreboard Colors:"


def test_theme_colors_are_reapplied_only_when_enabled(monkeypatch):
    sent = []
    monkeypatch.setattr(state.colors, "OVERLAY_BACKGROUND_COLOR", "navy")
    monkeypatch.setattr(state.colors, "OVERLAY_TEXT_COLOR", "gold")
    monkeypatch.setattr(
        transport.scoreboard_control,
        "send_colors",
        lambda bg, text: sent.append((bg, text)),
    )

    monkeypatch.setattr(state.config, "SYNC_SCOREBOARD_COLORS", True)
    transport._sync_scoreboard_theme_colors()
    monkeypatch.setattr(state.config, "SYNC_SCOREBOARD_COLORS", False)
    transport._sync_scoreboard_theme_colors()

    assert sent == [("navy", "gold")]


def test_scoreboard_color_sender_never_sends_when_sync_is_disabled(monkeypatch):
    sent = []
    monkeypatch.setattr(state.config, "SYNC_SCOREBOARD_COLORS", False)
    monkeypatch.setattr(scoreboard_control, "send_command", sent.append)

    result = scoreboard_control.send_colors("navy", "gold")

    assert result is False
    assert sent == []


def test_first_scoreboard_connection_does_not_sync_colors_when_disabled(monkeypatch):
    color_calls = []

    class _Socket:
        def connect(self, _address):
            pass

        def sendall(self, _payload):
            pass

        def close(self):
            pass

    class _ImmediateThread:
        def __init__(self, target, daemon):
            self._target = target

        def start(self):
            self._target()

    monkeypatch.setattr(state.config, "SYNC_SCOREBOARD_COLORS", False)
    monkeypatch.setattr(scoreboard_control, "_colors_sent", False)
    monkeypatch.setattr(scoreboard_control.socket, "socket", _Socket)
    monkeypatch.setattr(scoreboard_control.threading, "Thread", _ImmediateThread)
    monkeypatch.setattr(
        scoreboard_control,
        "send_colors",
        lambda: color_calls.append(True),
    )

    scoreboard_control.send_command("show")

    assert color_calls == []
    assert scoreboard_control._colors_sent is False


def test_scoreboard_color_sender_sends_when_sync_is_enabled(monkeypatch):
    sent = []
    monkeypatch.setattr(state.config, "SYNC_SCOREBOARD_COLORS", True)
    monkeypatch.setattr(scoreboard_control, "send_command", sent.append)

    result = scoreboard_control.send_colors("navy", "gold")

    assert result is True
    assert sent == ["[COLORS][BACK]navy[TEXT]gold"]


def test_web_host_volume_accepts_values_above_100(monkeypatch):
    applied = []
    monkeypatch.setattr(
        state.widgets,
        "root",
        SimpleNamespace(after=lambda _delay, callback: callback()),
    )
    monkeypatch.setattr(
        web_host_actions.audio_toggles,
        "set_volume",
        lambda value: applied.append(value),
    )

    web_host_actions._handle_host_action("set_volume", {"volume": 175})

    assert applied == [175]
