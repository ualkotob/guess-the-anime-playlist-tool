"""The host can navigate the background music independently of the quiz."""

from types import SimpleNamespace

import pytest

from core.game_state import state
from _app_scripts.file.web_server import web_host_actions, web_server
from _app_scripts.playback import bgm_player, music, transport


@pytest.fixture
def music_controls(monkeypatch):
    loaded = []
    mixer = SimpleNamespace(
        loadfile=lambda path, *_args, **_kwargs: loaded.append(path),
        command_async=lambda *_args: None,
    )
    monkeypatch.setattr(bgm_player, "_player", mixer)
    monkeypatch.setattr(bgm_player, "_path", None)
    monkeypatch.setattr(bgm_player, "_paused", True)
    monkeypatch.setattr(bgm_player, "_applied", None)
    monkeypatch.setattr(music.music_loudness, "request", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(music.music_loudness, "correction", lambda _path: 0.0)
    monkeypatch.setattr(music.audio_toggles, "set_volume", lambda _level: None)
    monkeypatch.setattr(music, "now_playing_background_music", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(music, "music_files", [f"music/{name}.mp3" for name in "abcd"])
    monkeypatch.setattr(music, "current_music_index", 0)
    monkeypatch.setattr(music, "music_loaded", False)
    monkeypatch.setattr(music, "music_changed", False)
    monkeypatch.setattr(music, "checked_music_folder", False)
    monkeypatch.setattr(music, "_playback_history", [])
    monkeypatch.setattr(music, "_history_index", -1)
    monkeypatch.setattr(music, "_manual_round_generation", None)
    monkeypatch.setattr(music, "break_music_active", False)
    monkeypatch.setattr(music, "_automatic_music_requested", False)
    monkeypatch.setattr(bgm_player, "_fade", 1.0)
    monkeypatch.setattr(state.metadata, "playlist", {"background_track_history": ["b.mp3"]})
    monkeypatch.setattr(state.playback, "lightning_mode_settings", {
        "_misc_settings": {"background_music": {"repeat_after_percent": 50}}
    })
    monkeypatch.setattr(state.lightning, "fixed_current_round", None)
    monkeypatch.setattr(state.lightning, "round_generation", 10)
    monkeypatch.setattr(state.lightning, "light_mode", None)
    monkeypatch.setattr(state.lightning, "light_round_started", False)
    monkeypatch.setattr(state.lightning, "light_answer_wall_start", None)
    monkeypatch.setattr(state.lightning, "light_blind_one_second_count", None)
    monkeypatch.setattr(state.playback, "currently_playing", {})
    monkeypatch.setattr(state.controls, "disable_video_audio", False)
    monkeypatch.setattr(state.controls, "light_muted", False)
    monkeypatch.setattr(state.controls, "video_stopped", False)
    monkeypatch.setattr(state.controls, "autoplay_toggle", 0)
    monkeypatch.setattr(transport, "background_music_rounds", 3)
    monkeypatch.setattr(transport.frame_round, "frame_light_round_started", False)
    monkeypatch.setattr(transport.frame_round, "frame_light_round_pause", False)
    monkeypatch.setattr(transport.party, "active", lambda: False)
    monkeypatch.setattr(state.widgets, "root", SimpleNamespace(after=lambda _ms, fn: fn()))
    player = SimpleNamespace(playing=True, get_length=lambda: 10000, get_time=lambda: 500,
                             get_media=lambda: "theme.mp4")
    player.is_playing = lambda: player.playing
    player.is_paused = lambda: not player.playing
    player.play = lambda: setattr(player, "playing", True)
    player.pause = lambda: setattr(player, "playing", False)
    monkeypatch.setattr(state.widgets, "player", player)
    monkeypatch.setattr(transport.playpause_icon, "_show_playpause_icon", lambda _paused: None)
    monkeypatch.setattr(web_server, "FLASK_AVAILABLE", False)
    monkeypatch.setattr(web_server, "_playback_state", {})
    return loaded


def test_host_navigation_follows_listening_history_and_refreshes_controls(music_controls):
    music.play_background_music(True)
    web_host_actions._handle_host_action("bgm_next", {})
    assert music_controls == ["music/a.mp3", "music/c.mp3"]  # b is protected by the cooldown
    assert transport.background_music_rounds == 1
    assert web_server._playback_state["bgm_track"] == {
        "title": "c", "playing": True, "can_toggle": False, "can_previous": True, "can_next": True,
    }

    web_host_actions._handle_host_action("bgm_next", {})
    web_host_actions._handle_host_action("bgm_previous", {})
    web_host_actions._handle_host_action("bgm_previous", {})
    assert music_controls[-3:] == ["music/d.mp3", "music/c.mp3", "music/a.mp3"]
    assert web_server._playback_state["bgm_track"]["can_previous"] is False

    web_host_actions._handle_host_action("bgm_next", {})
    web_host_actions._handle_host_action("bgm_next", {})
    assert music_controls[-2:] == ["music/c.mp3", "music/d.mp3"]


def test_paused_music_stays_paused_when_a_stale_host_button_is_clicked(music_controls):
    music.play_background_music(True)
    music.change_background_track(1)
    bgm_player.pause()

    web_host_actions._handle_host_action("bgm_previous", {})
    web_host_actions._handle_host_action("bgm_next", {})

    assert music_controls == ["music/a.mp3", "music/c.mp3"]
    assert bgm_player.playing_track() is None
    assert web_server._playback_state["bgm_track"] == {
        "title": "", "playing": False, "can_toggle": False, "can_previous": False, "can_next": False,
    }


def test_manual_skip_overrides_a_fixed_assignment_until_the_next_round(music_controls, monkeypatch):
    monkeypatch.setattr(state.lightning, "fixed_current_round", {"background_track": "a.mp3"})
    music.play_background_music(True)
    music.change_background_track(1)
    music.play_background_music(True)  # frame and song rounds repeatedly request music
    assert music_controls == ["music/a.mp3", "music/c.mp3"]

    state.lightning.round_generation += 1
    music.play_background_music(True)
    assert music_controls[-1] == "music/a.mp3"


def test_one_track_does_not_offer_navigation(music_controls, monkeypatch):
    monkeypatch.setattr(music, "music_files", ["music/a.mp3"])
    music.play_background_music(True)
    assert music.background_track_state() == {
        "title": "a", "playing": True, "can_toggle": False, "can_previous": False, "can_next": False,
    }
    assert music.change_background_track(1) is False
    assert music_controls == ["music/a.mp3"]


def test_failed_track_load_keeps_the_previous_selection(music_controls, monkeypatch):
    music.play_background_music(True)

    def fail_to_load(*_args, **_kwargs):
        raise OSError("track unavailable")

    monkeypatch.setattr(bgm_player._player, "loadfile", fail_to_load)
    web_host_actions._handle_host_action("bgm_next", {})

    assert music.current_music_index == 0
    assert music_controls == ["music/a.mp3"]
    assert music.background_track_state()["title"] == "a"
    assert transport.background_music_rounds == 3


def test_idle_host_can_play_navigate_pause_and_resume_break_music(music_controls):
    state.widgets.player.playing = False
    web_host_actions._handle_host_action("request_state", {})
    assert web_server._playback_state["bgm_track"]["can_toggle"] is True

    web_host_actions._handle_host_action("bgm_play_pause", {})
    web_host_actions._handle_host_action("bgm_next", {})
    web_host_actions._handle_host_action("bgm_play_pause", {})
    assert music_controls == ["music/a.mp3", "music/c.mp3"]
    assert web_server._playback_state["bgm_track"] == {
        "title": "c", "playing": False, "can_toggle": True, "can_previous": False, "can_next": False,
    }
    web_host_actions._handle_host_action("bgm_play_pause", {})
    assert bgm_player.playing_track() == "music/c.mp3"
    assert music_controls == ["music/a.mp3", "music/c.mp3"]
    assert state.widgets.player.playing is False


def test_active_theme_rejects_manual_music_and_resume_releases_break(music_controls):
    state.playback.currently_playing["filename"] = "theme.mp4"
    web_host_actions._handle_host_action("bgm_play_pause", {})
    assert music_controls == []
    assert web_server._playback_state["bgm_track"]["can_toggle"] is False

    transport.play_pause()
    web_host_actions._handle_host_action("bgm_play_pause", {})
    assert bgm_player.playing_track() == "music/a.mp3"
    transport.play_pause()
    assert not music.break_music_active
    assert bgm_player.playing_track() is None
    assert state.widgets.player.playing is True


def test_resume_muted_round_restores_its_automatic_music(music_controls, monkeypatch):
    state.playback.currently_playing["filename"] = "theme.mp4"
    state.controls.light_muted = True
    monkeypatch.setattr(state.lightning, "light_mode", "synopsis")
    monkeypatch.setattr(state.lightning, "fixed_current_round", {"background_track": "a.mp3"})
    state.playback.lightning_mode_settings["synopsis"] = {"muted": True}
    music.play_background_music(True)
    transport.play_pause()
    web_host_actions._handle_host_action("bgm_play_pause", {})
    web_host_actions._handle_host_action("bgm_next", {})
    assert bgm_player.playing_track() == "music/c.mp3"

    transport.play_pause()
    assert music_controls == ["music/a.mp3", "music/c.mp3", "music/a.mp3"]
    assert not music.break_music_active
    assert bgm_player.playing_track() == "music/a.mp3"


def test_frame_player_pause_is_only_available_when_the_round_is_paused(music_controls, monkeypatch):
    state.widgets.player.playing = False
    monkeypatch.setattr(transport.frame_round, "frame_light_round_started", True)
    assert not transport.break_music_available()
    transport.play_pause()
    assert transport.break_music_available()
    transport.toggle_break_music()
    music.play_background_music(False)  # frame ticker asks for silence during the game pause
    assert bgm_player.playing_track() == "music/a.mp3"
    transport.play_pause()
    assert not music.break_music_active
    assert bgm_player.playing_track() is None
    music.play_background_music(True)
    assert bgm_player.playing_track() == "music/a.mp3"


def test_party_fade_waits_for_break_music_then_returns_to_automatic(music_controls, monkeypatch):
    from _app_scripts.queue_round import party_session

    monkeypatch.setattr(transport.party, "active", lambda: True)
    monkeypatch.setattr(transport.party, "playing", lambda: False)
    monkeypatch.setattr(transport.party, "finished", lambda: False)
    session = party_session.PartySession.__new__(party_session.PartySession)
    session.track_due = False
    session.bgm_active = False
    session.bgm_level = 0.0
    session.bgm_display = None
    session.audio_time = None
    session.stage = SimpleNamespace(player=SimpleNamespace(get_osd_size=lambda: (0, 0)))
    transport.toggle_break_music()
    session._background(False, now=1.0)
    assert bgm_player.playing_track() == "music/a.mp3"
    assert bgm_player._fade == 1.0
    session._release_break_music()
    session._background(True, now=1.0 + party_session.BGM_FADE)
    assert not music.break_music_active
    assert session.bgm_active
    assert bgm_player.playing_track() == "music/a.mp3"


def test_break_music_respects_master_mute_and_delayed_theme_start(music_controls, monkeypatch):
    state.widgets.player.playing = False
    monkeypatch.setattr(state.controls, "disable_video_audio", True)
    transport.toggle_break_music()
    assert bgm_player.playing_track() == "music/a.mp3"
    assert bgm_player.levels()[2] is True
    transport.toggle_break_music()
    transport.toggle_break_music()
    assert music_controls == ["music/a.mp3"]
    assert bgm_player.levels()[2] is True
    transport.player_play(override_autoplay=True)
    assert not music.break_music_active
    assert bgm_player.playing_track() is None
    assert state.widgets.player.playing is True


def test_manual_autoplay_mode_allows_music_before_the_selected_theme_starts(music_controls, monkeypatch):
    state.playback.currently_playing["filename"] = "theme.mp4"
    state.widgets.player.playing = False
    monkeypatch.setattr(state.widgets.player, "get_length", lambda: 0)
    state.controls.autoplay_toggle = 3
    state.controls.video_stopped = True
    transport.toggle_break_music()
    assert bgm_player.playing_track() == "music/a.mp3"
    transport.play_pause()
    assert not music.break_music_active
    assert bgm_player.playing_track() is None


def test_empty_music_folder_can_be_retried_without_starting_break_mode(music_controls, monkeypatch):
    state.widgets.player.playing = False
    monkeypatch.setattr(music, "music_files", [])
    monkeypatch.setattr(music, "load_music_files", lambda: None)
    web_host_actions._handle_host_action("bgm_play_pause", {})
    assert not music.break_music_active
    assert web_server._playback_state["bgm_track"] == {
        "title": "No music files found", "playing": False, "can_toggle": True,
        "can_previous": False, "can_next": False,
    }
    music.music_files.append("music/new.mp3")
    web_host_actions._handle_host_action("bgm_play_pause", {})
    assert bgm_player.playing_track() == "music/new.mp3"
