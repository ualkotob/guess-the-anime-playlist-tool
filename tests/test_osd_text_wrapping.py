import re
from types import SimpleNamespace

import pytest
from PIL import ImageFont

from core.game_state import GameState
from _app_scripts.playback import osd_text


ANSWER_NOTE = (
    "diamondhoe led with 1,353 YouTube points, followed by alone_ "
    "with 1,202 and Leo1234n with 1,146."
)


@pytest.fixture
def floating_osd(monkeypatch):
    state = GameState()
    state.widgets.player = SimpleNamespace(
        _p=SimpleNamespace(osd_width=1920, osd_height=1080)
    )
    commands = []
    monkeypatch.setattr(osd_text, "state", state)
    monkeypatch.setattr(osd_text, "floating_windows", {})
    monkeypatch.setattr(osd_text, "_floating_text_osd_alloc", {})
    monkeypatch.setattr(osd_text, "_floating_render_state", {})
    monkeypatch.setattr(osd_text, "osd_command", lambda *args: commands.append(args))
    monkeypatch.setattr(osd_text, "_color_str_to_ass_bgr", lambda _color: "FFFFFF")
    monkeypatch.setattr(
        osd_text, "_get_ass_font",
        lambda size, **_kwargs: ImageFont.load_default(size=size),
    )
    return state, commands


def _read_label(command):
    # Read the foreground event, which must have the same wrapping as its background.
    background, foreground = command[3].split("\n")
    style, text = foreground.split("}", 1)
    assert background.split("}", 1)[1] == text
    size = int(re.search(r"\\fs(\d+)", style)[1])
    return size, text.split(r"\N")


@pytest.mark.parametrize("osd_size", [(1280, 720), (1920, 1080), (2560, 1440)])
def test_long_trivia_note_wraps_at_a_larger_readable_size(floating_osd, osd_size):
    state, commands = floating_osd
    state.widgets.player._p.osd_width, state.widgets.player._p.osd_height = osd_size
    osd_text.top_info(ANSWER_NOTE, width_max=0.5)
    single_line_size, _ = _read_label(commands[-1])

    osd_text.top_info(ANSWER_NOTE, width_max=0.5, wrap=True)
    size, lines = _read_label(commands[-1])

    assert len(lines) > 1
    assert " ".join(lines) == ANSWER_NOTE
    assert size >= single_line_size * 2
    font = osd_text._get_ass_font(size)
    assert max(font.getlength(line) for line in lines) < osd_size[0] * 0.5
    assert sum(font.getmetrics()) * len(lines) < osd_size[1] * 0.25


def test_short_trivia_answer_keeps_its_original_size(floating_osd):
    _state, commands = floating_osd
    osd_text.top_info("diamondhoe", width_max=0.5)
    original = _read_label(commands[-1])

    osd_text.top_info("diamondhoe", width_max=0.5, wrap=True)

    assert _read_label(commands[-1]) == original


def test_wrapping_preserves_authored_line_and_paragraph_breaks(floating_osd):
    _state, commands = floating_osd
    osd_text.top_info(f"RESULT:\n{ANSWER_NOTE}\n\nMore detail.", width_max=0.5, wrap=True)
    _size, lines = _read_label(commands[-1])

    assert lines[0] == "RESULT:"
    assert " ".join(lines[1:-2]) == ANSWER_NOTE
    assert lines[-2:] == ["", "More detail."]


def test_wrapping_works_without_font_metrics(monkeypatch, floating_osd):
    _state, commands = floating_osd
    monkeypatch.setattr(osd_text, "_get_ass_font", lambda *_args, **_kwargs: None)

    osd_text.top_info(ANSWER_NOTE, width_max=0.5, wrap=True)
    _size, lines = _read_label(commands[-1])

    assert len(lines) > 1
    assert " ".join(lines) == ANSWER_NOTE


def test_wrapped_top_info_can_be_cleared(floating_osd):
    _state, commands = floating_osd
    osd_text.top_info(ANSWER_NOTE, wrap=True)

    osd_text.top_info()

    assert commands[-1][2] == "none"
    assert not osd_text.is_top_info_visible()


def test_unchanged_countdown_is_submitted_once_per_value(floating_osd):
    _state, commands = floating_osd
    for _ in range(20):
        osd_text.set_floating_text("Countdown", "next in...12")
    assert len(commands) == 1

    osd_text.set_floating_text("Countdown", "next in...11")
    assert len(commands) == 2


@pytest.mark.parametrize("change", ["resize", "color", "invalidate", "clear"])
def test_floating_text_refreshes_after_layout_changes_or_osd_reset(floating_osd, change):
    state, commands = floating_osd
    osd_text.top_info(ANSWER_NOTE, wrap=True)
    if change == "resize":
        state.widgets.player._p.osd_width = 1280
    elif change == "color":
        state.colors.OVERLAY_TEXT_COLOR = "red"
    elif change == "invalidate":
        osd_text.invalidate_text_overlays()
    else:
        osd_text.top_info()
    osd_text.top_info(ANSWER_NOTE, wrap=True)

    assert len(commands) == (3 if change == "clear" else 2)


def test_labels_give_their_slot_back_so_a_long_session_never_runs_out(floating_osd):
    # Every party game has its own header, info and turn labels. Over a long night of different games they
    # used to take a slot each for good, until the 20 ran out and the next new game's board couldn't draw.
    _state, commands = floating_osd
    for game in range(40):
        names = [f"Game {game} {label}" for label in ("header", "info", "turn")]
        for name in names:
            osd_text.set_floating_text(name, "SOMETHING TO SHOW")
        for name in names:
            osd_text.set_floating_text(name, None)
    assert osd_text._floating_text_osd_alloc == {}
    osd_text.set_floating_text("Last header", "STILL DRAWS")
    assert commands[-1][1] == 60        # the lowest slot again


def test_with_every_slot_up_a_new_label_is_skipped_rather_than_failing(floating_osd):
    _state, commands = floating_osd
    for index in range(20):
        osd_text.set_floating_text(f"Label {index}", "UP")
    drawn = len(commands)
    osd_text.set_floating_text("One too many", "SKIPPED")      # no exception for whatever was drawing
    assert len(commands) == drawn and "One too many" not in osd_text.floating_windows
    osd_text.set_floating_text("Label 3", None)
    osd_text.set_floating_text("One too many", "NOW IT FITS")
    assert osd_text.floating_windows["One too many"] == 63
