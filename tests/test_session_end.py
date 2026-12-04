import copy

import pytest

from _app_scripts.file import session_end


class _Root:
    def winfo_rgb(self, _color):
        return (65535, 65535, 65535) if _color == "white" else (0, 0, 0)


class _Player:
    def __init__(self):
        self._p = type("Mpv", (), {"osd_width": 1920, "osd_height": 1080})()


class _Font:
    def getlength(self, text):
        return len(text) * 10

    def getmask(self, text, mode=""):
        del mode
        from PIL import ImageFont
        return ImageFont.load_default().getmask(text)


@pytest.fixture
def end_screen(monkeypatch):
    monkeypatch.setattr(session_end.state.widgets, "root", _Root())
    monkeypatch.setattr(session_end.state.widgets, "player", _Player())
    monkeypatch.setattr(session_end, "_get_first_time_plays", lambda: None)
    monkeypatch.setattr(
        session_end.session_stats,
        "get_session_summary_counts",
        lambda: {
            "themes_played": 0,
            "opening_count": 0,
            "ending_count": 0,
            "lightning_count": 0,
            "fixed_playlist_count": 0,
            "youtube_count": 0,
        },
    )
    monkeypatch.setattr(session_end.session_stats, "session_start_time", "invalid")
    monkeypatch.setattr(session_end.session_stats, "session_data", [])
    monkeypatch.setattr(
        session_end.session_stats,
        "get_top_series_from_session",
        lambda _data: (None, 0),
    )
    monkeypatch.setattr(
        session_end.session_stats,
        "get_top_artists_from_session",
        lambda _data: ([], 0),
    )
    monkeypatch.setattr(session_end.state.config, "end_session_txt", "THANKS")
    monkeypatch.setattr(session_end.state.config, "inverted_positions", False)
    monkeypatch.setattr(session_end.state.colors, "OVERLAY_BACKGROUND_COLOR", "black")
    monkeypatch.setattr(session_end.state.colors, "OVERLAY_TEXT_COLOR", "white")


@pytest.mark.parametrize("first_plays", [None, 0, 1, 23])
def test_end_screen_uses_regular_font_on_every_machine(monkeypatch, end_screen, first_plays):
    narrow_requests = []
    rendered_text = []

    original_text = session_end.ImageDraw.ImageDraw.text

    def draw_text(draw, xy, text, *args, **kwargs):
        rendered_text.append(text)
        return original_text(draw, xy, text, *args, **kwargs)

    monkeypatch.setattr(session_end.ImageDraw.ImageDraw, "text", draw_text)
    monkeypatch.setattr(session_end, "_get_first_time_plays", lambda: first_plays)

    def get_font(_size, *, bold, narrow):
        del bold
        narrow_requests.append(narrow)
        return _Font()

    monkeypatch.setattr(session_end.osd_text, "_get_ass_font", get_font)

    assert session_end._end_msg_build_canvas(0) is not None
    assert narrow_requests
    assert not any(narrow_requests)
    first_play_lines = [text for text in rendered_text if "FIRST-TIME" in text]
    if first_plays is None:
        assert first_play_lines == []
    else:
        suffix = "S" if first_plays != 1 else ""
        assert first_play_lines == [f"{first_plays} FIRST-TIME PLAY{suffix}"]


@pytest.mark.parametrize("osd_size", [(1280, 720), (1920, 1080), (2560, 1440)])
def test_anniversary_message_renders_centered_color_emoji(monkeypatch, end_screen, osd_size):
    if session_end._get_end_message_emoji_font(95) is None:
        pytest.skip("Windows emoji fonts unavailable")
    if session_end.osd_text._get_ass_font(95) is None:
        pytest.skip("Windows Arial fonts unavailable")

    player = session_end.state.widgets.player._p
    player.osd_width, player.osd_height = osd_size
    monkeypatch.setattr(session_end.state.config, "end_session_txt", r"THANKS FOR\n2 YEARS! 🎉")
    drawn = []
    original_text = session_end.ImageDraw.ImageDraw.text

    def draw_text(draw, xy, text, *args, **kwargs):
        drawn.append((xy, text, kwargs))
        return original_text(draw, xy, text, *args, **kwargs)

    monkeypatch.setattr(session_end.ImageDraw.ImageDraw, "text", draw_text)
    canvas = session_end._end_msg_build_canvas(0)

    assert canvas.size == osd_size
    assert [item[1] for item in drawn[:3]] == ["THANKS FOR", "2 YEARS! ", "🎉"]
    (text_xy, _, text_style), (emoji_xy, _, emoji_style) = drawn[1:3]
    text_font, emoji_font = text_style["font"], emoji_style["font"]
    assert emoji_style["embedded_color"] is True
    assert emoji_font is not text_font
    assert emoji_xy[0] == pytest.approx(text_xy[0] + text_font.getlength("2 YEARS! "))
    assert text_xy[1] + text_font.getmetrics()[0] == emoji_xy[1] + emoji_font.getmetrics()[0]

    # Both the complete mixed-font line and the plain first line stay centered.
    centers = [
        drawn[0][0][0] + drawn[0][2]["font"].getlength("THANKS FOR") / 2,
        text_xy[0] + (text_font.getlength("2 YEARS! ") + emoji_font.getlength("🎉")) / 2,
    ]
    assert centers[0] == pytest.approx(centers[1], abs=1)
    sprite = session_end._end_msg_build_canvas._sprite
    assert any(r != g or g != b for r, g, b, a in sprite.getdata() if a)


def test_end_message_falls_back_when_emoji_font_is_unavailable(monkeypatch, end_screen):
    monkeypatch.setattr(session_end, "_get_end_message_emoji_font", lambda _size: None)
    monkeypatch.setattr(session_end.osd_text, "_get_ass_font", lambda *args, **kwargs: _Font())
    monkeypatch.setattr(session_end.state.config, "end_session_txt", r"THANKS FOR\n2 YEARS! 🎉")

    assert session_end._end_msg_build_canvas(0) is not None


def _theme(filename, **extra):
    return {"type": "theme", "filename": filename, **extra}


@pytest.fixture
def first_play_history(monkeypatch):
    playlist = {
        "infinite": True,
        "name": "Saved infinite playlist",
        "infinite_settings": {},
        "playlist": [],
        "current_index": -1,
    }
    monkeypatch.setattr(session_end.state.metadata, "playlist", playlist)
    monkeypatch.setattr(session_end.session_stats, "session_data", [])
    monkeypatch.setattr(session_end, "_FIRST_TIME_PLAYS_MIN_HISTORY", 3)
    monkeypatch.setattr(
        session_end.metadata_display.metadata_fetch,
        "get_file_metadata_by_name",
        lambda _filename: {},
    )
    return playlist


@pytest.mark.parametrize(("history", "session", "expected"), [
    (["old.webm", "older.webm", "new.webm"], [_theme("new.webm")], 1),
    (["old.webm", "new.webm", "new.webm"], [_theme("new.webm"), _theme("new.webm")], 1),
    (["old.webm", "new.webm", "old.webm"], [_theme("new.webm"), _theme("old.webm")], 1),
    (["old.webm", "other.webm", "old.webm"], [_theme("old.webm")], 0),
    (["old.webm", "other.webm", "new.webm"], [_theme("outside.webm")], None),
    (["old.webm", "other.webm", "new.webm"], [_theme("new.webm", lightning_mode="blind")], None),
    (["old.webm", "other.webm", "new.webm"], [_theme("new.webm", fixed_playlist=True)], None),
    (["old.webm", "other.webm", "new.webm"], [_theme("new.webm", type="youtube")], None),
    (["old.webm", "other.webm", "new.webm"], [], None),
    (["old.webm", "other.webm", "[L]new.webm", "new.webm"], [_theme("new.webm")], 1),
    (["old.webm", "other.webm", "[L]new.webm"], [_theme("new.webm")], None),
    (["old.webm", "other.webm", "new.webm"], [
        _theme("new.webm", lightning_mode="blind"), _theme("new.webm"),
    ], 1),
    (["old.webm", "other.webm", "new.webm"], [
        _theme("new.webm"), {"type": "scoreboard_score", "player": "Alice"},
        {"type": "fixed_rounds_start"},
    ], 1),
])
def test_first_play_count_uses_only_existing_regular_history(
    monkeypatch, first_play_history, history, session, expected
):
    first_play_history.update(playlist=history, current_index=len(history) - 1)
    monkeypatch.setattr(session_end.session_stats, "session_data", session)
    before_playlist = copy.deepcopy(first_play_history)
    before_session = copy.deepcopy(session)

    assert session_end._get_first_time_plays() == expected
    assert first_play_history == before_playlist
    assert session == before_session


@pytest.mark.parametrize("change", [
    {"infinite": False},
    {"name": ""},
    {"infinite_settings": {"show_first_time_plays_on_end_card": False}},
    {"current_index": -1},
    {"current_index": 1},
])
def test_first_play_count_respects_toggle_and_playlist_eligibility(
    monkeypatch, first_play_history, change
):
    first_play_history.update(playlist=["old.webm", "older.webm", "new.webm"], current_index=2)
    first_play_history.update(change)
    monkeypatch.setattr(session_end.session_stats, "session_data", [_theme("new.webm")])

    assert session_end._get_first_time_plays() is None


def test_unplayed_queue_and_speculative_tail_do_not_count(monkeypatch, first_play_history):
    first_play_history.update(
        playlist=["old.webm", "older.webm", "new.webm", "new.webm", "outside.webm"],
        current_index=2,
        speculative_tail=["new.webm", "another.webm"],
    )
    monkeypatch.setattr(session_end.session_stats, "session_data", [
        _theme("new.webm"), _theme("outside.webm"),
    ])

    assert session_end._get_first_time_plays() == 1


@pytest.mark.parametrize("prior_regular", [998, 999])
def test_default_history_threshold_ignores_lightning_entries(
    monkeypatch, first_play_history, prior_regular
):
    monkeypatch.setattr(session_end, "_FIRST_TIME_PLAYS_MIN_HISTORY", 1000)
    history = ["old.webm"] * prior_regular + ["[L]lightning.webm"] * 50 + ["new.webm"]
    first_play_history.update(playlist=history, current_index=len(history) - 1)
    monkeypatch.setattr(session_end.session_stats, "session_data", [_theme("new.webm")])

    assert session_end._get_first_time_plays() == (1 if prior_regular == 999 else None)


@pytest.mark.parametrize("previous_normal", [False, True])
def test_first_play_matching_agrees_with_tracker_across_sources_and_versions(
    monkeypatch, first_play_history, previous_normal
):
    metadata = {
        "source-a.webm": {"mal": 123, "slug": "OP1"},
        "source-b.mp4": {"mal": "123", "slug": "OP1"},
    }
    monkeypatch.setattr(
        session_end.metadata_display.metadata_fetch,
        "get_file_metadata_by_name",
        lambda filename: metadata.get(filename, {}),
    )
    history = ["old.webm", "older.webm"]
    if previous_normal:
        history.append("[THEME_REF]123|OP1|1::source-a.webm")
    history.append("[THEME_REF]123|OP1|2::source-b.mp4")
    first_play_history.update(playlist=history, current_index=len(history) - 1)
    monkeypatch.setattr(session_end.session_stats, "session_data", [
        _theme("source-b.mp4", id="123", slug="OP1"),
    ])

    assert session_end._get_first_time_plays() == (0 if previous_normal else 1)


def test_older_session_entry_can_use_current_file_metadata(monkeypatch, first_play_history):
    monkeypatch.setattr(
        session_end.metadata_display.metadata_fetch,
        "get_file_metadata_by_name",
        lambda filename: {"mal": 123, "slug": "OP1"} if filename == "new.webm" else {},
    )
    first_play_history.update(playlist=["old.webm", "older.webm", "new.webm"], current_index=2)
    monkeypatch.setattr(session_end.session_stats, "session_data", [_theme("new.webm")])

    assert session_end._get_first_time_plays() == 1
