from unittest.mock import Mock

import pytest

from _app_scripts.playback.media_player import MediaPlayer
from _app_scripts.playback import streaming
from _app_scripts.queue_round.youtube import youtube_control


class _FakeMpv:
    def __init__(self):
        self.commands = []
        self.brightness = 12
        self.contrast = 34

    def command(self, *args):
        self.commands.append(args)

    def command_async(self, *args):
        self.commands.append(args)

    def observe_property(self, *_args):
        pass


def test_ydl_options_detect_node_on_path(monkeypatch, tmp_path):
    monkeypatch.setattr(youtube_control, "_ROOT_DIR", str(tmp_path))
    monkeypatch.setattr(
        youtube_control.shutil,
        "which",
        lambda name: "C:/runtime/node.exe" if name in {"node", "node.exe"} else None,
    )

    options = youtube_control.get_youtube_ydl_options(quiet=True)

    assert options["js_runtimes"] == {"node": {"path": "C:/runtime/node.exe"}}
    assert options["no_cache_dir"] is True
    assert options["quiet"] is True


def test_ydl_options_detect_portable_deno(monkeypatch, tmp_path):
    deno_path = tmp_path / "deno.exe"
    deno_path.touch()
    monkeypatch.setattr(youtube_control, "_ROOT_DIR", str(tmp_path))
    monkeypatch.setattr(youtube_control.shutil, "which", lambda _name: None)

    options = youtube_control.get_youtube_ydl_options()

    assert options["js_runtimes"] == {"deno": {"path": str(deno_path)}}


def test_stream_resolver_returns_separate_video_and_audio_urls(monkeypatch):
    class _FakeYoutubeDL:
        def __init__(self, options):
            assert options["format"].startswith("bestvideo")

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            pass

        def extract_info(self, _url, download):
            assert download is False
            return {
                "requested_formats": [
                    {
                        "url": "https://video.example/track",
                        "vcodec": "avc1",
                        "acodec": "none",
                    },
                    {
                        "url": "https://audio.example/track",
                        "vcodec": "none",
                        "acodec": "mp4a",
                    },
                ],
                "duration": 123,
                "title": "Example",
                "channel": "Channel",
            }

    monkeypatch.setattr(youtube_control, "YoutubeDL", _FakeYoutubeDL)
    youtube_control._cached_streams.clear()

    result = youtube_control.get_youtube_stream_url(
        "https://www.youtube.com/watch?v=abcdefghijk",
        include_other_info=True,
    )

    assert result == (
        ("https://video.example/track", "https://audio.example/track"),
        123,
        "Example",
        "Channel",
    )


def test_media_player_loads_separate_youtube_video_and_audio_tracks():
    mpv = _FakeMpv()
    player = MediaPlayer(mpv)
    mpv.commands.clear()

    player.set_media(("https://video.example/track", "https://audio.example/track"))

    assert mpv.commands == [
        (
            "loadfile",
            "https://video.example/track",
            "replace",
            "-1",
            "audio-file=https://audio.example/track",
        )
    ]


def test_media_player_native_cover_is_applied_before_the_incoming_load():
    mpv = _FakeMpv()
    player = MediaPlayer(mpv)
    mpv.commands.clear()

    player.set_media("round.webm", start_seconds=2.5, cover_video=True)

    assert mpv.commands == [
        ("vf", "add", "@gta-startup-cover:lavfi=[drawbox=color=black:t=fill]"),
        (
            "loadfile",
            "round.webm",
            "replace",
            "-1",
            "start=2.5,brightness=-100,contrast=-100",
        )
    ]
    assert player._startup_video_cover_active is True
    player.release_startup_video_cover()
    assert mpv.commands[-3:] == [
        ("vf", "remove", "@gta-startup-cover"),
        ("set", "brightness", "12.0"),
        ("set", "contrast", "34.0"),
    ]
    assert player._startup_video_cover_active is False


def test_media_controls_do_not_use_blocking_mpv_commands():
    mpv = _FakeMpv()
    player = MediaPlayer(mpv)
    mpv.commands.clear()

    def blocking_command(*_args):
        raise AssertionError("synchronous mpv command reached the UI thread")

    mpv.command = blocking_command
    player.set_media("broken.webm")
    player.play()
    player.set_volume(80)
    player.set_volume(80)  # unchanged volume should not fill mpv's command queue
    player.set_time(1000)
    player.pause()
    player.stop()

    assert mpv.commands == [
        ("loadfile", "broken.webm", "replace", "-1", ""),
        ("set", "pause", "no"),
        ("set", "volume", "40.0"),
        ("seek", 1.0, "absolute+exact"),
        ("set", "pause", "yes"),
        ("stop",),
    ]

def test_failed_stream_fallback_restores_theme_and_evicts_direct_url(monkeypatch):
    class _Player:
        def __init__(self):
            self.media_calls = []

        def set_media(self, path, start_seconds=None):
            self.media_calls.append((path, start_seconds))

    player = _Player()
    source_url = "https://www.youtube.com/watch?v=abcdefghijk"
    monkeypatch.setattr(streaming.state.widgets, "player", player)
    monkeypatch.setattr(streaming.state.playback, "previous_media", "theme.webm")
    monkeypatch.setattr(
        streaming.state.playback, "currently_playing", {"filename": "round.webm"}
    )
    monkeypatch.setattr(streaming.state.controls, "video_stopped", True)
    monkeypatch.setattr(streaming, "currently_streaming", ["Clip", source_url, "Channel"])
    monkeypatch.setattr(
        streaming, "last_streamed", ["round.webm", "Clip", source_url, "Channel"]
    )
    monkeypatch.setattr(streaming, "_stream_theme_path", "theme.webm")
    monkeypatch.setattr(streaming, "_stream_wall_start", True)
    youtube_control._cached_streams[source_url] = (
        "https://expired.example/video",
        120,
        "Clip",
        "Channel",
    )

    assert streaming.fallback_to_theme(12.5) is True

    assert player.media_calls == [("theme.webm", 12.5)]
    assert streaming.currently_streaming is None
    assert streaming.last_streamed == ["", "", "", ""]
    assert streaming.get_stream_wall_start() is None
    assert streaming.state.controls.video_stopped is False
    assert source_url not in youtube_control._cached_streams


@pytest.fixture
def cached_ost(monkeypatch, tmp_path):
    clip_url = "https://www.youtube.com/watch?v=abcdefghijk"
    clue = tmp_path / "abcdefghijk.mp4"
    theme = tmp_path / "テーマ, opening.webm"
    clue.touch()
    theme.touch()
    round_data = {"type": "ost", "clip_start_time": 10, "start_time": 47.5}
    monkeypatch.setattr(youtube_control, "YOUTUBE_CACHE_FOLDER", str(tmp_path))
    monkeypatch.setattr(youtube_control, "_cached_streams", {
        clip_url: (str(clue), 120, "Clue", "Artist"),
    })
    player = Mock()
    monkeypatch.setattr(streaming.state.widgets, "player", player)
    monkeypatch.setattr(streaming.state.playback, "previous_media", str(theme))
    monkeypatch.setattr(streaming.state.playback, "currently_playing", {"filename": theme.name})
    monkeypatch.setattr(streaming.state.lightning, "fixed_current_round", round_data)
    monkeypatch.setattr(streaming.state.lightning, "light_round_length", 15)
    monkeypatch.setattr(streaming, "currently_streaming", None)
    monkeypatch.setattr(streaming, "last_streamed", None)
    monkeypatch.setattr(streaming, "_stream_theme_path", None)
    monkeypatch.setattr(streaming, "_stream_wall_start", None)
    monkeypatch.setattr(streaming, "_ost_timeline", None)
    return player, clip_url, clue, theme


@pytest.mark.parametrize(("position", "seek_expected"), [(15005, False), (7500, True)])
def test_cached_ost_reveals_theme_without_loading_another_file(cached_ost, position, seek_expected):
    player, url, clue, theme = cached_ost
    player.get_time.return_value = position
    player.is_playing.return_value = True

    length = streaming.stream_url(url, fixed_ost=True)
    assert streaming.get_stream_start_time(length) == 0
    theme_path = theme.resolve().as_posix()
    assert player.set_media.call_args.args[0] == (
        f"edl://!no_chapters;%{len(clue.resolve().as_posix().encode('utf-8'))}%"
        f"{clue.resolve().as_posix()},10.000000000,15.000000000;"
        f"%{len(theme_path.encode('utf-8'))}%{theme_path},47.500000000"
    )

    streaming.stop_stream()

    player.set_media.assert_called_once()
    if seek_expected:
        player.set_time.assert_called_once_with(15000)
    else:
        player.set_time.assert_not_called()
    assert streaming.currently_streaming is None
    assert streaming.theme_playback_time(16.25) == 48.75

    streaming.stop_stream(restore=False)
    assert streaming.theme_playback_time(16.25) == 16.25


def test_failed_ost_timeline_retries_at_the_original_clue_cue(cached_ost):
    player, url, clue, _theme = cached_ost
    length = streaming.stream_url(url, fixed_ost=True)

    assert streaming.retry_ost_without_timeline() is True
    player.set_media.assert_called_with(str(clue))
    assert streaming.get_stream_start_time(length) == 10
    assert streaming.retry_ost_without_timeline() is False
