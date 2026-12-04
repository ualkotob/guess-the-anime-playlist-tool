import re
from types import SimpleNamespace

import pytest
from PIL import ImageFont

from core.game_state import GameState, state
from _app_scripts.playback import coming_up_ui


class _Font:
    def getlength(self, text):
        return len(text) * 10


def test_details_wrap_to_popup_width_and_box_covers_text(monkeypatch):
    player = SimpleNamespace(_p=SimpleNamespace())
    monkeypatch.setattr(state.widgets, "player", player)
    monkeypatch.setattr(state.colors, "OVERLAY_BACKGROUND_COLOR", "black")
    monkeypatch.setattr(state.colors, "OVERLAY_TEXT_COLOR", "white")
    monkeypatch.setattr(coming_up_ui.osd_text, "_get_ass_font", lambda _size: _Font())
    wrap_calls = []

    def wrap(text, _size, width):
        wrap_calls.append((text, width))
        return [text]

    monkeypatch.setattr(coming_up_ui.osd_text, "_ass_wrap_text", wrap)
    monkeypatch.setattr(coming_up_ui.osd_text, "osd_command", lambda *_args: None)

    details = "x" * 40
    coming_up_ui._render_coming_up_frame(
        "TAGS", details, None, 10, 1000, 500, 1.0
    )

    detail_width = next(width for text, width in wrap_calls if text == details)
    assert detail_width == 630  # 65% box cap minus 10px padding per side
    assert coming_up_ui._coming_up_osd_box_w == 420


SHORT_TAGS = ["Action", "Comedy", "Fantasy"]
MEDIUM_TAGS = [
    "Action", "Adventure", "Avant Garde", "Award Winning", "Comedy", "Drama",
    "Fantasy", "Historical", "Isekai", "Military", "Romance", "School",
]
LONG_TAGS = [
    "Adult Cast", "Anthropomorphic", "Award Winning", "Childcare", "Combat Sports",
    "Detective", "Educational", "Gag Humor", "Girls Love", "High Stakes Game",
    "Love Polygon", "Mahou Shoujo", "Martial Arts", "Organized Crime",
    "Performing Arts", "Psychological", "Reincarnation", "Romantic Subtext",
    "Super Power", "Time Travel",
]
INSTRUCTIONS = "Pick up to 3 tags. +1 PT per correct, -1 PT per wrong."


@pytest.fixture
def popup_osd(monkeypatch):
    game_state = GameState()
    game_state.widgets.player = SimpleNamespace(_p=SimpleNamespace())
    commands = []
    monkeypatch.setattr(coming_up_ui, "state", game_state)
    monkeypatch.setattr(coming_up_ui, "_coming_up_img_overlay", None)
    monkeypatch.setattr(coming_up_ui, "_coming_up_current_frame", None)
    monkeypatch.setattr(coming_up_ui, "_coming_up_osd_box_w", 0)
    monkeypatch.setattr(coming_up_ui, "_coming_up_osd_box_h", 0)
    monkeypatch.setattr(
        coming_up_ui.osd_text, "_get_ass_font",
        lambda size, **_kwargs: ImageFont.load_default(size=size),
    )
    monkeypatch.setattr(coming_up_ui.osd_text, "_color_str_to_ass_bgr", lambda _: "FFFFFF")
    monkeypatch.setattr(coming_up_ui.osd_text, "osd_command", lambda *args: commands.append(args))
    return commands


def _render_tags(commands, tags, osd_size):
    details = INSTRUCTIONS + "\n\n" + " ".join(f"[{tag}]" for tag in tags)
    coming_up_ui._render_coming_up_frame(
        "GUESS THE TAGS", details, None, 10, *osd_size
    )
    style, text = commands[-1][3].split("\n")[-1].split("}", 1)
    size = int(re.search(r"\\fs(\d+)", style)[1])
    lines = text.split(r"\N")
    separator = lines.index("")
    assert " ".join(lines[:separator]) == INSTRUCTIONS
    return size, lines[separator + 1:]


@pytest.mark.parametrize("osd_size", [(800, 450), (1280, 720), (1920, 1080), (2560, 1440)])
@pytest.mark.parametrize("tags, row_count", [(SHORT_TAGS, 1), (MEDIUM_TAGS, 2), (LONG_TAGS, 3)])
def test_tag_choices_use_one_to_three_rows_without_splitting_tags(popup_osd, tags, row_count, osd_size):
    size, rows = _render_tags(popup_osd, tags, osd_size)

    assert len(rows) == row_count
    assert " ".join(rows) == " ".join(f"[{tag}]" for tag in tags)
    assert all(re.fullmatch(r"\[[^\[\]]+\](?: \[[^\[\]]+\])*", row) for row in rows)
    padding = max(8, round(osd_size[0] * 0.01))
    font = coming_up_ui.osd_text._get_ass_font(size)
    assert max(font.getlength(row) for row in rows) <= coming_up_ui._coming_up_osd_box_w - 2 * padding


def test_tags_that_overflowed_both_manual_halves_form_three_balanced_rows(monkeypatch, popup_osd):
    monkeypatch.setattr(coming_up_ui.osd_text, "_get_ass_font", lambda _size, **_kwargs: _Font())
    tags = [f"Tag {i:02}" for i in range(12)]
    # Six tags per authored half previously wrapped into five + one, twice.
    _size, rows = _render_tags(popup_osd, tags, (800, 450))

    assert [len(re.findall(r"\[[^\[\]]+\]", row)) for row in rows] == [4, 4, 4]


def test_long_tag_list_reduces_size_only_as_needed_for_three_rows(popup_osd):
    tags = [f"{tag} {tag}" for tag in LONG_TAGS]
    size, rows = _render_tags(popup_osd, tags, (1920, 1080))

    assert len(rows) == 3
    assert 10 <= size < 24


def test_tag_layout_works_without_font_metrics(monkeypatch, popup_osd):
    monkeypatch.setattr(coming_up_ui.osd_text, "_get_ass_font", lambda _size, **_kwargs: None)
    size, rows = _render_tags(popup_osd, LONG_TAGS, (1280, 720))

    assert len(rows) == 3
    assert " ".join(rows) == " ".join(f"[{tag}]" for tag in LONG_TAGS)
    assert max(len(row) * size * 0.52 for row in rows) <= coming_up_ui._coming_up_osd_box_w - 26


def test_other_bonus_details_preserve_authored_lines(popup_osd):
    details = "Pick one.\n\n[A] Award Winning\n[B] Romantic Subtext"
    coming_up_ui._render_coming_up_frame(
        "GUESS THE ANIME", details, None, 10, 1920, 1080
    )
    rendered = popup_osd[-1][3].split("\n")[-1].split("}", 1)[1]

    assert rendered.split(r"\N") == details.split("\n")


def test_tags_bonus_sends_popup_one_unsplit_list_and_keeps_web_choices(monkeypatch):
    from _app_scripts.bonus import bonus

    game_state = GameState()
    game_state.playback.currently_playing = {"data": {"genres": ["Action"]}}
    monkeypatch.setattr(bonus, "state", game_state)
    monkeypatch.setattr(bonus, "guessing_extra", None)
    monkeypatch.setattr(bonus, "_pending_bonus_answers", [])
    monkeypatch.setattr(bonus, "_bonus_correct_answer", None)
    monkeypatch.setattr(bonus, "get_random_tags", lambda: MEDIUM_TAGS)
    popups, questions = [], []
    monkeypatch.setattr(bonus, "_toggle_bonus_popup", lambda *args, **kwargs: popups.append(args))
    monkeypatch.setattr(bonus.web_server, "push_question", lambda *args, **kwargs: questions.append(kwargs))

    bonus.guess_extra("tags")

    assert popups[0][2].split("\n\n")[1] == " ".join(f"[{tag}]" for tag in MEDIUM_TAGS)
    assert questions[0]["tags"] == MEDIUM_TAGS
    assert questions[0]["tags_max"] == 1
    assert bonus._bonus_correct_answer == ["Action"]
