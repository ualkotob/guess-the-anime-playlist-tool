"""Multiple Choice bonus: how the wrong answers are picked."""

import random

import pytest

from core.game_state import state


def _anime(title, genres=(), year=2015, popularity=1000, **extra):
    return {"title": title, "eng_title": title, "series": [title], "genres": list(genres), "studios": [],
            "season": f"Spring {year}", "popularity": popularity, **extra}


@pytest.fixture
def library(monkeypatch):
    import _app_scripts.file.session_end  # noqa: F401  (settles the import cycle)
    from _app_scripts.bonus import bonus
    from _app_scripts.queue_round.lightning_rounds import variety_round

    monkeypatch.setattr(state.metadata, "anime_metadata", {})
    monkeypatch.setattr(state.metadata, "file_metadata", {})
    monkeypatch.setattr(state.metadata, "anilist_metadata", {})
    monkeypatch.setattr(state.playback, "currently_playing", {})
    monkeypatch.setattr(variety_round, "_series_popularity_cache", None)
    monkeypatch.setattr(bonus, "used_multiple_titles", {})

    def add(key, anime, tags=None):
        state.metadata.anime_metadata[key] = anime
        state.metadata.file_metadata[key] = {"anilist": key if tags else None}
        if tags:
            state.metadata.anilist_metadata[key] = {"tags": [{"name": n, "rank": r} for n, r in tags.items()]}

    def ask(key):
        bonus.used_multiple_titles.clear()     # each ask is a session's first question
        state.playback.currently_playing["data"] = {**state.metadata.anime_metadata[key], "mal": key}
        return bonus.get_random_titles()

    return add, ask


GENRES = ["Action", "Fantasy", "Comedy"]
TAGS = {"Magic": 90, "Isekai": 90, "Demons": 80}


def test_untagged_anime_do_not_crowd_out_tag_matches(library):
    add, ask = library
    add("c", _anime("Correct", GENRES), TAGS)
    for n in range(30):
        add(f"t{n}", _anime(f"Tagged {n}"), TAGS)
        add(f"u{n}", _anime(f"Untagged {n}", GENRES))
    for seed in range(20):
        random.seed(seed)
        options = ask("c")
        assert "Correct" in options and len(set(options)) == 4
        assert not [o for o in options if o.startswith("Untagged")]


def test_untagged_anime_still_fill_in_when_nothing_else_matches(library):
    add, ask = library
    add("c", _anime("Correct", GENRES), TAGS)
    for n in range(30):
        add(f"u{n}", _anime(f"Untagged {n}", GENRES))
        add(f"x{n}", _anime(f"Unrelated {n}"), {"Cooking": 90})
    assert sum(o.startswith("Untagged") for o in ask("c")) == 3


def test_closer_years_win_between_equal_matches(library):
    add, ask = library
    add("c", _anime("Correct", year=2015), TAGS)
    for n in range(30):
        add(f"n{n}", _anime(f"Near {n}", year=2014), TAGS)
        add(f"o{n}", _anime(f"Old {n}", year=1985), TAGS)
    assert sum(o.startswith("Near") for o in ask("c")) == 3


def test_tags_outweigh_the_year(library):
    add, ask = library
    add("c", _anime("Correct", year=2015), TAGS)
    for n in range(30):
        add(f"o{n}", _anime(f"Old match {n}", year=1985), TAGS)
        add(f"n{n}", _anime(f"Near mismatch {n}", year=2015), {"Cooking": 90})
    assert sum(o.startswith("Old match") for o in ask("c")) == 3


def test_missing_years_and_tags_still_give_four_options(library):
    add, ask = library
    add("c", _anime("Correct", GENRES, season="N/A", aired=None))
    for n in range(12):
        add(f"u{n}", _anime(f"Other {n}", GENRES, season=None, aired="Not available"))
    options = ask("c")
    assert "Correct" in options and len(set(options)) == 4


def test_same_series_is_never_an_option(library):
    add, ask = library
    add("c", _anime("Correct", GENRES), TAGS)
    add("s", _anime("Correct Season 2", GENRES, series=["Correct"]), TAGS)
    for n in range(12):
        add(f"t{n}", _anime(f"Tagged {n}"), {"Magic": 50})
    for seed in range(20):
        random.seed(seed)
        assert "Correct Season 2" not in ask("c")
