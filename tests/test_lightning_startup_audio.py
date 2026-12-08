"""Lightning audio must wait for its random seek, including across loads."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from _app_scripts.playback import mpv_events, transport
from _app_scripts.playback.media_player import MediaPlayer
from _app_scripts.queue_round.lightning_rounds import lightning_manager


class _Mpv:
    def __init__(self):
        self.mute = False
        self.time_pos = None
        self.seeking = False
        self.pause = False
        self.vid = 1
        self.track_list = []
        self.observers = {}
        self.commands = []
        self.loads = []

    def observe_property(self, name, callback):
        self.observers[name] = callback

    def set_position(self, position, *, seeking=False, notify=True):
        self.time_pos = position
        self.seeking = seeking
        if notify:
            self.observers["time-pos"]("time-pos", position)

    def command(self, *_args):
        pass

    def command_async(self, *args):
        self.commands.append(args)
        if args[:2] == ("set", "mute"):
            self.mute = args[2] == "yes"
        elif args[:2] == ("set", "pause"):
            self.pause = args[2] == "yes"
        elif args[0] == "seek":
            self.seeking = True
        elif args[0] == "loadfile":
            self.loads.append((args[1], self.mute))


@pytest.fixture
def player(monkeypatch):
    player = MediaPlayer(_Mpv())
    monkeypatch.setattr(transport.state.widgets, "player", player)
    monkeypatch.setattr(transport.state.widgets, "root", None)
    monkeypatch.setattr(transport.state.controls, "light_muted", False)
    monkeypatch.setattr(transport.state.controls, "disable_video_audio", False)
    monkeypatch.setattr(transport.blind_screen, "set_black_screen", lambda *_a, **_k: None)
    return player


@pytest.mark.parametrize("mode", ["blind", "regular", "reveal", "title", "song"])
@pytest.mark.parametrize("muted", [False, True])
def test_lightning_opening_is_held_until_the_seek_restarts(monkeypatch, player, mode, muted):
    monkeypatch.setattr(transport.state.lightning, "light_mode", mode)
    monkeypatch.setattr(transport.state.playback, "lightning_mode_settings", {mode: {"muted": muted}})

    transport._load_incoming_media("theme.webm")
    backend = player._p
    assert backend.loads == [("theme.webm", True)]

    player._p.set_position(0.05)
    mpv_events._on_playback_restart(None)
    assert backend.mute is True

    assert player.seek_startup_audio(32_000)
    # A delayed restart from the initial load cannot uncover the opening.
    mpv_events._on_playback_restart(None)
    assert backend.mute is True
    assert player.seek_startup_audio(32_000)
    assert backend.commands.count(("seek", 32.0, "absolute+exact")) == 1

    player._p.set_position(32.0)
    mpv_events._on_playback_restart(None)
    assert backend.mute is muted


def test_unmute_requests_wait_for_startup_but_user_mute_is_preserved(player):
    player.set_media("theme.webm", defer_audio=True)
    player.audio_set_mute(False)
    assert player._p.mute is True
    player.seek_startup_audio(12_000)
    player.audio_set_mute(True)
    player._p.set_position(12.0)
    mpv_events._on_playback_restart(None)
    assert player._p.mute is True
    assert player.seek_startup_audio(12_000) is False


@pytest.fixture
def blind_round(monkeypatch, player):
    lightning = lightning_manager.state.lightning
    for name, value in {
        "light_mode": "blind", "current_light_mode": None,
        "light_round_started": False, "light_round_armed": True,
        "light_round_start_time": None, "light_answer_wall_start": None,
        "light_round_length": 12, "light_speed_modifier": 1,
        "light_blind_one_second_count": None,
        "fixed_current_round": {},
    }.items():
        monkeypatch.setattr(lightning, name, value)
    monkeypatch.setattr(lightning, "_showed_lightning_answer", False, raising=False)
    monkeypatch.setattr(lightning_manager.state.seek, "projected_player_time", 50)
    monkeypatch.setattr(lightning_manager.state.playback, "lightning_mode_settings", {"blind": {"muted": False}})
    monkeypatch.setattr(lightning_manager.streaming, "currently_streaming", None)
    monkeypatch.setattr(lightning_manager.frame_round, "frame_light_round_started", False)
    monkeypatch.setattr(lightning_manager, "get_light_round_time", lambda: 32)
    monkeypatch.setattr(lightning_manager, "update_light_round_number", lambda **_k: None)
    monkeypatch.setattr(lightning_manager.coming_up_ui, "toggle_coming_up_popup", lambda *_a: None)
    monkeypatch.setattr(lightning_manager.progress_overlay_ops, "set_progress_overlay", lambda *_a: None)
    monkeypatch.setattr(lightning_manager.variety_round, "append_lightning_history", lambda: None)
    for name in ("set_countdown", "top_info", "bottom_info"):
        monkeypatch.setattr(lightning_manager.osd_text, name, lambda *_a, **_k: None)
    return lightning.fixed_current_round


@pytest.mark.parametrize("variant", ["standard", "double_speed", "one_second"])
def test_blind_initialization_seeks_before_releasing_audio(player, blind_round, variant):
    blind_round["blind_variant"] = variant
    transport._load_incoming_media("blind.webm")
    player._p.set_position(0.05)
    lightning_manager.update_light_round(0.05)

    assert player._p.mute is True
    assert player._p.commands.count(("seek", 32.0, "absolute+exact")) == 1
    player._p.set_position(32.0)
    mpv_events._on_playback_restart(None)
    assert player._p.mute is False


@pytest.mark.parametrize(
    ("decoy", "user_muted", "inherited_progress"),
    [
        ("available", False, False), ("available", True, False),
        ("available", False, True), ("missing", False, False), ("broken", False, False),
    ],
)
def test_mismatch_holds_audio_through_the_decoy_setup_and_exact_seek(
    monkeypatch, player, blind_round, decoy, user_muted, inherited_progress,
):
    blind_round["blind_variant"] = "mismatch"
    backend = player._p
    callbacks = []
    root = SimpleNamespace(after=lambda _delay, callback: callbacks.append(callback))
    monkeypatch.setattr(lightning_manager.state.widgets, "root", root)
    monkeypatch.setattr(lightning_manager.state.playback, "currently_playing", {"filename": "blind.webm"})
    monkeypatch.setattr(lightning_manager.state.metadata, "directory_files", {"decoy": "decoy.webm"})
    monkeypatch.setattr(lightning_manager.mismatch_round, "get_mismatched_theme", lambda: decoy if decoy == "missing" else "decoy")
    monkeypatch.setattr(lightning_manager, "threading", SimpleNamespace(
        Thread=lambda *, target, daemon: SimpleNamespace(start=target),
    ))
    for name, value in {
        "_mismatch_orig_vid": None, "_mismatch_vid_track_id": None,
        "_mismatch_active": False, "_mismatch_reveal_pending": False,
        "mismatch_visuals": None,
    }.items():
        monkeypatch.setattr(lightning_manager.mismatch_round, name, value)
    progress = Mock()
    note = Mock()
    monkeypatch.setattr(lightning_manager.progress_overlay_ops, "light_progress_bar", inherited_progress)
    monkeypatch.setattr(lightning_manager.progress_overlay_ops, "set_progress_overlay", progress)
    monkeypatch.setattr(lightning_manager.overlay_primitives, "spawn_pulsating_music_note", note)
    monkeypatch.setattr(lightning_manager.audio_toggles, "set_volume", lambda _volume: None)
    monkeypatch.setattr(lightning_manager.music, "play_background_music", lambda _play: None)

    video_add = ("video-add", "decoy.webm", "select")

    def command(*args):
        backend.commands.append(args)
        if args == video_add:
            assert backend.pause is True
            if decoy == "broken":
                raise RuntimeError("decoy could not be opened")
            backend.vid = 2
            backend.track_list = [{"id": 2, "type": "video", "external": True}]

    monkeypatch.setattr(backend, "command", command)
    transport._load_incoming_media("blind.webm")
    backend.set_position(0.05)
    lightning_manager.update_light_round(0.05)
    lightning_manager.update_light_round(0.05)

    assert backend.pause is True
    assert backend.mute is True
    assert not any(args[0] == "seek" for args in backend.commands)
    progress.assert_not_called()
    if user_muted:
        lightning_manager.audio_toggles.toggle_mute(True)
    assert len(callbacks) == 1
    callbacks.pop()()

    seek = ("seek", 32.0, "absolute+exact")
    assert [args for args in backend.commands if args[0] == "seek"] == [seek]
    if decoy != "missing":
        assert backend.commands.index(video_add) < backend.commands.index(seek)
    assert backend.vid == (2 if decoy == "available" else 1)
    assert backend.commands.index(seek) < backend.commands.index(("set", "pause", "no"))
    assert backend.mute is True
    if decoy == "available":
        note.assert_called_once_with()
        if inherited_progress:
            progress.assert_called_once_with(destroy=True)
        else:
            progress.assert_not_called()
    else:
        note.assert_not_called()
        progress.assert_called_once_with(0, 1200)

    monkeypatch.setattr(lightning_manager.state.widgets, "root", None)
    mpv_events._on_playback_restart(None)
    assert backend.mute is True
    backend.set_position(32.0)
    mpv_events._on_playback_restart(None)
    assert backend.mute is user_muted

    lightning_manager.audio_toggles.toggle_mute(True)
    assert backend.mute is True
    lightning_manager.audio_toggles.toggle_mute(False)
    assert backend.mute is False


def test_late_restart_from_previous_round_cannot_release_the_next_load(player):
    player.set_media("first.webm", defer_audio=True)
    player.seek_startup_audio(12_000)
    player.set_media("second.webm", start_seconds=40, defer_audio=True)
    player._p.set_position(12.0)
    mpv_events._on_playback_restart(None)
    assert player._p.mute is True

    player.seek_startup_audio(10_000)
    player._p.set_position(40.0, seeking=True)
    mpv_events._on_playback_restart(None)
    assert player._p.mute is True
    player._p.set_position(10.0)
    mpv_events._on_playback_restart(None)
    assert player._p.mute is False


@pytest.mark.parametrize("next_media", [None, "normal.webm"])
@pytest.mark.parametrize("muted", [False, True])
def test_replacing_a_pending_round_restores_the_requested_mute(player, next_media, muted):
    player.audio_set_mute(muted)
    player.set_media("abandoned.webm", defer_audio=True)
    player.seek_startup_audio(12_000)
    player.set_media(next_media)
    assert player._p.mute is muted
    assert player.seek_startup_audio(12_000) is False


@pytest.mark.parametrize("mode", ["blind", "regular", "reveal"])
@pytest.mark.parametrize("global_mute", [False, True])
def test_audible_round_resets_a_previous_mute_after_its_seek(monkeypatch, player, mode, global_mute):
    monkeypatch.setattr(transport.state.lightning, "light_mode", mode)
    monkeypatch.setattr(transport.state.playback, "lightning_mode_settings", {mode: {"muted": False}})
    monkeypatch.setattr(transport.state.controls, "disable_video_audio", global_mute)
    monkeypatch.setattr(transport.state.controls, "light_muted", True)
    player.audio_set_mute(True)

    transport._load_incoming_media("next-round.webm")
    assert player._p.loads == [("next-round.webm", True)]
    assert transport.state.controls.light_muted is False
    player.seek_startup_audio(24_000)
    assert player._p.mute is True
    player._p.set_position(24.0)
    mpv_events._on_playback_restart(None)
    assert player._p.mute is global_mute


@pytest.mark.parametrize("position", [24.0, 26.0])
def test_restart_releases_audio_even_if_the_position_observer_is_delayed(player, position):
    player.set_media("round.webm", defer_audio=True)
    player._p.set_position(0.05)
    player.seek_startup_audio(24_000)
    # mpv has completed its seek, but time-pos's cached notification is late.
    player._p.set_position(position, notify=False)
    mpv_events._on_playback_restart(None)
    assert player._p.mute is False


def test_restart_cannot_release_audio_while_the_seek_is_still_running(player):
    player.set_media("round.webm", defer_audio=True)
    player.seek_startup_audio(24_000)
    player._p.set_position(24.0, seeking=True)
    mpv_events._on_playback_restart(None)
    assert player._p.mute is True
    player._p.set_position(24.0)
    mpv_events._on_playback_restart(None)
    assert player._p.mute is False
