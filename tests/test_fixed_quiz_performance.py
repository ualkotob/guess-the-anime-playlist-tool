from types import SimpleNamespace

import pytest

from core.game_state import GameState
from _app_scripts.information import information_popup
from _app_scripts.playback import osd_text, streaming
from _app_scripts.playback.media_player import MediaPlayer
from _app_scripts.queue_round.lightning_rounds import lightning_manager as lm
from _app_scripts.queue_round.lightning_rounds import synopsis_overlay as synopsis


@pytest.fixture
def answer_audio(monkeypatch):
    state = GameState()
    events = []
    state.widgets.player = SimpleNamespace(
        get_time=lambda: 32_050,
        is_playing=lambda: True,
        set_time=lambda value: events.append(("seek", value)),
        play=lambda: events.append(("play",)),
    )
    monkeypatch.setattr(lm, "state", state)
    monkeypatch.setattr(streaming, "state", state)
    monkeypatch.setattr(streaming, "currently_streaming", None)
    monkeypatch.setattr(
        lm.audio_toggles, "toggle_mute",
        lambda muted, lightning: events.append(("mute", muted)),
    )
    return state, events


@pytest.mark.parametrize("position", [31_750, 32_000, 32_050, 32_400])
def test_fixed_answer_does_not_seek_when_already_at_its_cue(monkeypatch, answer_audio, position):
    state, events = answer_audio
    state.widgets.player.get_time = lambda: position

    lm._restore_lightning_answer_audio(False, {"type": "trivia", "start_time": 32}, False)

    assert events == [("mute", False)]


def test_fixed_answer_seeks_before_unmuting_when_a_cue_change_is_needed(answer_audio):
    state, events = answer_audio
    state.widgets.player.get_time = lambda: 12_000

    lm._restore_lightning_answer_audio(False, {"type": "trivia", "start_time": 32}, False)

    assert events == [("seek", 32_000), ("mute", False)]


def test_answer_clip_replay_seeks_before_unmuting(monkeypatch, answer_audio):
    state, events = answer_audio
    state.lightning.stream_start_time = 8
    monkeypatch.setattr(streaming, "currently_streaming", ["Clip", "url", "Channel"])
    fixed_round = {"clip_for_answer": True, "clip_replay_for_answer": True, "clip_start_time": 8}

    lm._restore_lightning_answer_audio(False, fixed_round, False)

    assert events == [("seek", 8_000), ("mute", False)]
    assert streaming.currently_streaming is not None


@pytest.mark.parametrize("fixed_start, expected", [(32, 32), (None, 30)])
def test_restored_theme_loads_directly_at_the_answer_cue(monkeypatch, answer_audio, fixed_start, expected):
    state, events = answer_audio
    state.lightning.light_round_start_time = 10
    state.lightning.light_round_length = 20
    state.lightning.fixed_current_round = {"type": "clip", "start_time": fixed_start}
    state.widgets.player.set_media = lambda path, **kwargs: events.append(("load", path, kwargs))
    callbacks = []
    monkeypatch.setattr(streaming, "currently_streaming", ["Clip", "url", "Channel"])
    monkeypatch.setattr(streaming, "_stream_theme_path", "theme.webm")
    monkeypatch.setattr(streaming.round_start_guard, "after", lambda _ms, callback: callbacks.append(callback))
    monkeypatch.setattr(streaming.ost_overlay, "_hide_ost_cover", lambda: None)

    streaming.stop_stream()
    callbacks[0]()

    assert events == [("load", "theme.webm", {"start_seconds": expected})]
    assert streaming.currently_streaming is None


@pytest.fixture
def quiz_overlay(monkeypatch):
    state = GameState()
    dimensions = [1920, 1080]
    state.widgets.player = SimpleNamespace(get_osd_size=lambda: tuple(dimensions))
    state.widgets.root = SimpleNamespace(winfo_fpixels=lambda _unit: 96)
    state.lightning.fixed_current_round = {"type": "trivia", "trivia_header": "Trivia"}
    commands, measurements = [], []

    class Font:
        def __init__(self, *, size, **_kwargs):
            self.size = size

        def measure(self, text):
            measurements.append(text)
            return len(text) * self.size * 0.6

    monkeypatch.setattr(synopsis, "state", state)
    monkeypatch.setattr(osd_text, "state", state)
    monkeypatch.setattr(synopsis, "_synopsis_render_key", None)
    monkeypatch.setattr(synopsis, "_synopsis_height_cache", {})
    monkeypatch.setattr(synopsis, "synopsis_label", None)
    monkeypatch.setattr(synopsis, "synopsis_start_index", 0)
    monkeypatch.setattr(synopsis, "synopsis_end_index", 5)
    monkeypatch.setattr(synopsis, "synopsis_split", ["Who", "scored", "the", "most", "points?"])
    monkeypatch.setattr(synopsis, "_mc_last_choices", ["Alice", "Bob", "Carol", "Dave"])
    monkeypatch.setattr(synopsis, "_mc_last_correct_answer", "Carol")
    monkeypatch.setattr(synopsis, "_mc_answer_phase", False)
    monkeypatch.setattr(synopsis._tkfont, "Font", Font)
    monkeypatch.setattr(lm.trivia_round, "light_trivia_answer", "Carol")
    monkeypatch.setattr(information_popup, "_get_mpv_window_rect", lambda: (0, 0, *dimensions))
    monkeypatch.setattr(osd_text, "_color_str_to_ass_bgr", lambda color: color)
    monkeypatch.setattr(osd_text, "osd_command", lambda *args: commands.append(args))
    return state, dimensions, commands, measurements


def test_unchanged_quiz_ticks_do_not_remeasure_or_resubmit_text(quiz_overlay):
    _state, _dimensions, commands, measurements = quiz_overlay
    synopsis.toggle_synopsis_overlay("Who scored the most points?")
    initial_measurements = len(measurements)

    for _ in range(20):
        synopsis.toggle_synopsis_overlay("Who scored the most points?")

    assert len(commands) == 1
    assert len(measurements) == initial_measurements


@pytest.mark.parametrize("change", ["words", "highlight", "resize", "header", "color", "new_round", "force"])
def test_quiz_cache_refreshes_when_visible_content_or_layout_changes(quiz_overlay, change):
    state, dimensions, commands, _measurements = quiz_overlay
    text = "Who scored"
    synopsis.toggle_synopsis_overlay(text)

    if change == "words":
        text += " the most points?"
    elif change == "highlight":
        synopsis.toggle_mc_choices_overlay(highlight=True)
    elif change == "resize":
        dimensions[:] = [1280, 720]
    elif change == "header":
        state.lightning.fixed_current_round["trivia_header"] = "Next question"
    elif change == "color":
        state.colors.MIDDLE_OVERLAY_BACKGROUND_COLOR = "new-color"
    elif change == "new_round":
        state.lightning.round_generation += 1
    elif change == "force":
        synopsis._synopsis_osd_redraw(text, force=True)
    synopsis.toggle_synopsis_overlay(text)

    assert len(commands) == 2


def test_quiz_can_be_destroyed_and_shown_again_with_the_same_text(quiz_overlay):
    _state, _dimensions, commands, _measurements = quiz_overlay
    synopsis.toggle_synopsis_overlay("Who scored?")
    synopsis.toggle_synopsis_overlay(destroy=True)
    synopsis.toggle_synopsis_overlay("Who scored?")

    assert [command[2] for command in commands] == ["ass-events", "none", "ass-events"]


def test_quiz_geometry_uses_observed_properties_without_querying_mpv(monkeypatch):
    backend = SimpleNamespace(command=lambda *_args: None, observe_property=lambda *_args: None)
    player = MediaPlayer(backend)
    player._on_osd_width(None, 1920)
    player._on_osd_height(None, 1080)
    player._on_window_id(None, 12345)

    class BusyBackend:
        def __getattr__(self, name):
            raise AssertionError(f"Synchronous mpv query: {name}")

    player._p = BusyBackend()
    monkeypatch.setattr(osd_text.state.widgets, "player", player)

    assert osd_text.get_osd_size() == (1920, 1080)
    assert information_popup._get_mpv_window_id() == 12345
