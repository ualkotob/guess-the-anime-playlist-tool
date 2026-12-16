import copy
from types import SimpleNamespace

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


def test_end_screen_holds_standings_when_party_autoplay_already_requested_the_playlist(monkeypatch):
    from _app_scripts.playlists import infinite
    from _app_scripts.queue_round import storyteller
    from _app_scripts.queue_round.party_session import PartyMode
    from _app_scripts.search import search

    mode = storyteller.MODE
    session = storyteller.Session.__new__(storyteller.Session)
    session.next_index = 0
    session.resuming = False
    monkeypatch.setattr(PartyMode, "registry", [mode])
    monkeypatch.setattr(mode, "_session", session)
    monkeypatch.setattr(mode, "_queued", None)
    monkeypatch.setattr(search, "search_queue", None)
    monkeypatch.setattr(session_end.state.playback, "youtube_queue", None)
    monkeypatch.setattr(session_end.state.lightning, "fixed_lightning_queue", None)
    monkeypatch.setattr(session_end.state.metadata, "playlist", {"playlist": [], "infinite": True})
    monkeypatch.setattr(session_end.state.controls, "autoplay_toggle", 0)
    callbacks = []
    monkeypatch.setattr(infinite, "_promote_or_generate_next", lambda *, on_ready: callbacks.append(on_ready))

    mode.resume_playback(automatic=True)
    assert session.resuming
    monkeypatch.setattr(session_end, "end_message_window", True)
    callbacks.pop()()
    assert mode.active() and not session.resuming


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
    if first_plays in (None, 0):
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


@pytest.mark.parametrize("inverted", [False, True])
def test_party_rows_reflow_as_info_popup_changes(monkeypatch, end_screen, inverted):
    popup = session_end.information_popup
    player = session_end.state.widgets.player._p
    osd_size = (player.osd_width, player.osd_height)
    callbacks = []
    frames = []
    drawn = []
    now = 0

    monkeypatch.setattr(session_end.state.widgets.root, "after", lambda delay, callback: callbacks.append(callback), raising=False)
    monkeypatch.setattr(player, "create_image_overlay", lambda: SimpleNamespace(update=frames.append), raising=False)
    monkeypatch.setattr(session_end, "time", SimpleNamespace(perf_counter=lambda: now, daylight=0, tzname=("EST",)))
    monkeypatch.setattr(session_end, "end_message_window", True)
    monkeypatch.setattr(session_end, "_end_msg_img_overlay", None)
    monkeypatch.setattr(session_end, "_end_msg_anim_after", None)
    monkeypatch.setattr(session_end.state.config, "inverted_positions", inverted)
    monkeypatch.setattr(session_end.state.config, "end_session_txt", "THANKS\nFOR\nPLAYING\nWITH\nUS!")
    monkeypatch.setattr(session_end.osd_text, "_get_ass_font", lambda *args, **kwargs: _Font())
    monkeypatch.setattr(session_end.ImageDraw.ImageDraw, "text", lambda draw, xy, text, **kwargs: drawn.append(text))
    monkeypatch.setattr(popup, "_title_popup_layout", None)
    monkeypatch.setattr(popup, "_osd_command", lambda *args: None)
    summary = session_end.session_stats.get_session_summary_counts()
    summary.update(
        lightning_count=3, fixed_playlist_count=2, youtube_count=1,
        party_counts={"Storyteller": 1, "Timeline": 3, "Higher or Lower": 2, "Fake Title": 4, "Majority": 0},
    )
    monkeypatch.setattr(session_end.session_stats, "get_session_summary_counts", lambda: summary)

    def party_rows():
        return [text for text in drawn if text.endswith((" ROUND", " ROUNDS")) and "LIGHTNING" not in text]

    detailed_rows = ["1 STORYTELLER ROUND", "3 TIMELINE ROUNDS", "2 HIGHER OR LOWER ROUNDS", "4 FAKE TITLE ROUNDS"]
    session_end._end_msg_slide_in()
    assert party_rows() == detailed_rows
    now = 16
    callbacks.pop(0)()
    full_bounds = frames[-1].getbbox()

    # The short title popup fits alongside the card, even with no vertical room to spare.
    drawn.clear()
    popup._draw_title_popup_osd("", "Anime title", "", "black", "white")
    callbacks.pop(0)()
    assert party_rows() == detailed_rows
    assert frames[-1].getbbox() == full_bounds

    # Wide, multi-line details leave less room above the popup than the full card needs.
    drawn.clear()
    details = "\n".join(["Studio | Source | Genres | " * 4] * 3)
    popup._draw_title_popup_osd("Track", "Anime title", details, "black", "white")
    callbacks.pop(0)()
    assert party_rows() == ["10 PARTY GAME ROUNDS"]
    assert "1 YOUTUBE VIDEO" in drawn
    popup_top = popup.get_title_popup_bounds(osd_size)[1]
    assert frames[-1].getbbox()[3] <= popup_top < full_bounds[3]

    drawn.clear()
    popup._hide_title_popup_osd()
    callbacks.pop(0)()
    assert party_rows() == detailed_rows
    assert frames[-1].getbbox() == full_bounds


def _theme(filename, **extra):
    return {"type": "theme", "filename": filename, **extra}


@pytest.mark.parametrize("theme_count", [2, 3])
def test_most_played_stats_require_three_distinct_themes(monkeypatch, theme_count):
    stats = session_end.session_stats
    entries = [
        _theme(f"OP{index}.webm", id=1, slug=f"OP{index}", title="Example series", timestamp="2026-12-10 20:00:00")
        for index in range(1, theme_count + 1)
    ]
    metadata = {
        "series": ["Example series"],
        "songs": [{"slug": entry["slug"], "artist": ["Example artist", "Example artist"]} for entry in entries],
    }
    monkeypatch.setattr(stats.metadata_fetch, "get_metadata", lambda filename: metadata)
    # Replaying a theme contributes no additional distinct themes.
    entries.extend([entries[0], entries[0]])
    lines = stats.generate_session_stats(entries)
    if theme_count == 3:
        assert "Most Played Series: Example series (3)" in lines
        assert "Most Played Artist:" in lines
        assert "Example artist (3)" in lines
    else:
        assert not any(line.startswith("Most Played") for line in lines)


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
