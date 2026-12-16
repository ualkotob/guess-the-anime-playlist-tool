"""The background music turns down with VOL exactly as the themes do, and every track plays at one loudness."""

import math
import os
import time
import wave

import pytest

from _app_scripts.playback import bgm_player, media_player, music_loudness
from core.game_state import state


@pytest.fixture
def controls(monkeypatch):
    monkeypatch.setattr(state.controls, "volume_level", 100)
    monkeypatch.setattr(state.controls, "bgm_volume", 1.0)
    monkeypatch.setattr(state.controls, "disable_video_audio", False)
    monkeypatch.setattr(bgm_player, "_fade", 1.0)
    monkeypatch.setattr(bgm_player, "_path", "track.mp3")
    monkeypatch.setattr(music_loudness, "correction", lambda _path: -4.0)
    return state.controls


@pytest.mark.parametrize("vol", [20, 60, 100, 160, 200])
def test_the_music_uses_the_themes_volume_so_their_balance_holds_at_every_vol(controls, vol):
    controls.volume_level = vol
    volume, gain, muted = bgm_player.levels()
    assert volume == media_player.mpv_volume(vol)       # exactly what a theme gets
    assert gain == -4.0 and not muted                   # the track's correction, whatever the VOL


def test_the_bgm_slider_and_a_party_fade_are_an_exact_gain_on_top(controls, monkeypatch):
    controls.bgm_volume = .5
    monkeypatch.setattr(bgm_player, "_fade", .5)
    assert bgm_player.levels()[1] == pytest.approx(-4.0 + 20 * math.log10(.25), abs=.01)


@pytest.mark.parametrize("change", [("bgm_volume", 0.0), ("volume_level", 0), ("disable_video_audio", True)])
def test_the_music_is_muted_when_anything_turns_it_all_the_way_down(controls, change):
    setattr(controls, *change)
    assert bgm_player.levels()[2] is True


def test_a_fade_to_nothing_mutes_the_music(controls, monkeypatch):
    monkeypatch.setattr(bgm_player, "_fade", 0.0)
    assert bgm_player.levels()[2] is True


def test_levels_reach_the_player_once_until_something_changes(controls, monkeypatch):
    sent = []
    player = type("Player", (), {"command_async": lambda _self, *args: sent.append(args)})()
    monkeypatch.setattr(bgm_player, "_player", player)
    monkeypatch.setattr(bgm_player, "_applied", None)
    bgm_player.apply()
    assert sent == [("set", "volume", "50.000"), ("set", "volume-gain", "-4.00"), ("set", "mute", "no")]
    bgm_player.apply()
    assert len(sent) == 3
    controls.volume_level = 60
    bgm_player.apply()
    assert sent[3] == ("set", "volume", "30.000")


def test_a_party_fade_sets_the_music_level_and_hands_it_back_at_full(controls, monkeypatch):
    sent = []
    monkeypatch.setattr(bgm_player, "set_fade", sent.append)
    from _app_scripts.playback import music
    from _app_scripts.queue_round import party_session

    monkeypatch.setattr(music, "music_loaded", True)
    monkeypatch.setattr(music, "music_files", [])
    monkeypatch.setattr(music, "play_background_music", lambda *_args, **_kwargs: None)
    session = party_session.PartySession.__new__(party_session.PartySession)
    session.track_due, session.bgm_active, session.bgm_level, session.audio_time = False, False, 0.0, 10.0
    session._background(True, now=10.0)
    session._background(True, now=10.0 + party_session.BGM_FADE / 2)
    assert sent == [0.0, pytest.approx(.5)]
    session._background(False, immediate=True)
    assert sent[-1] == 1.0          # the round no longer drives it: the music is back at its normal level


# ── loudness ──────────────────────────────────────────────────────────────
def _entry(tmp_path, name, lufs, size=None):
    path = tmp_path / name
    path.write_bytes(b"x" * (size or 10))
    stat = os.stat(path)
    music_loudness._cache[name] = [stat.st_size, stat.st_mtime_ns, lufs]
    return str(path)


@pytest.fixture
def loudness(monkeypatch, tmp_path):
    monkeypatch.setattr(music_loudness, "_cache", {})
    monkeypatch.setattr(music_loudness, "_cache_path", str(tmp_path / music_loudness.CACHE_NAME))
    monkeypatch.setattr(music_loudness, "_queue", __import__("collections").deque())
    monkeypatch.setattr(music_loudness, "_waiting", set())
    monkeypatch.setattr(music_loudness, "_listeners", [])
    monkeypatch.setattr(music_loudness, "SWEEP_PAUSE", 0)
    assert music_loudness.idle(5)
    return tmp_path


def test_each_track_is_brought_to_six_db_under_a_theme_within_limits(loudness):
    assert music_loudness.TARGET_LUFS == music_loudness.THEME_LUFS - 6
    assert music_loudness.correction(_entry(loudness, "loud.mp3", -12.8)) == pytest.approx(-9.2)
    assert music_loudness.correction(_entry(loudness, "quiet.mp3", -20.0)) == pytest.approx(-2.0)
    assert music_loudness.correction(_entry(loudness, "whisper.mp3", -40.0)) == music_loudness.MAX_BOOST
    assert music_loudness.correction(_entry(loudness, "broken.mp3", None)) == 0.0


def test_an_unmeasured_or_changed_track_plays_as_is_while_it_is_measured_first(loudness, monkeypatch):
    path = _entry(loudness, "changed.mp3", -10.0)
    (loudness / "changed.mp3").write_bytes(b"y" * 50)        # replaced since it was measured
    monkeypatch.setattr(music_loudness, "measure", lambda _path: -18.0)
    heard = []
    music_loudness.on_measured(heard.append)
    assert music_loudness.correction(path) == 0.0
    assert music_loudness.idle(5)
    assert heard == [path]
    assert music_loudness.correction(path) == pytest.approx(-4.0)


def test_measurements_are_saved_beside_the_music_and_read_back(loudness, monkeypatch):
    monkeypatch.setattr(music_loudness, "measure", lambda _path: -19.5)
    path = loudness / "track.mp3"
    path.write_bytes(b"z" * 20)
    music_loudness.sweep([str(path), str(loudness / "missing.mp3")])
    assert music_loudness.idle(5)
    music_loudness._cache_path = None
    music_loudness.use_folder(str(loudness))
    assert music_loudness._known(str(path)) == -19.5
    assert set(music_loudness._cache) == {"track.mp3"}


def test_mpv_measures_loudness_the_way_ebu_r128_defines_it(tmp_path):
    from _app_scripts.playback import mpv_bootstrap

    try:
        mpv_bootstrap.load_mpv_module()
        import mpv  # noqa: F401
    except Exception:
        pytest.skip("libmpv isn't available here")
    # A 1 kHz sine peaking at -20 dBFS in both channels is -20 LUFS (in one channel alone, -23.01).
    rate, amplitude = 48000, 10 ** (-20 / 20) * 32767
    frames = bytearray()
    for i in range(rate * 5):
        sample = int(amplitude * math.sin(2 * math.pi * 1000 * i / rate)).to_bytes(2, "little", signed=True)
        frames += sample + sample
    path = tmp_path / "tone.wav"
    with wave.open(str(path), "wb") as file:
        file.setnchannels(2)
        file.setsampwidth(2)
        file.setframerate(rate)
        file.writeframes(bytes(frames))
    started = time.monotonic()
    assert music_loudness.measure(str(path)) == pytest.approx(-20.0, abs=.3)
    assert time.monotonic() - started < 10


def test_the_host_page_bgm_slider_stops_where_the_app_does():
    from _app_scripts.file.web_server import web_client_html

    html = web_client_html.HTML
    assert 'id="ctrl-bgm-slider" class="vol-slider" type="range" min="0" max="150"' in html
