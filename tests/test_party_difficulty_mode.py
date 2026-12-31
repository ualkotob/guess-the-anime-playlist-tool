"""Party games deal only what the infinite playlist's difficulty mode plays."""

import random

import pytest

from core.game_state import state

VERY_EASY, EASY, NORMAL, HARD, VERY_HARD, RANDOM = range(6)
SHOWS = {       # mal id -> (popularity, series, year)
    "1": (10, "Hit", 2010), "2": (3000, "Hit", 2012),       # a well-known show and its little-known sequel
    "3": (600, "Middling", 2011), "4": (5000, "Obscure", 2013), "5": ("N/A", "Unranked", 2014),
}


@pytest.fixture
def playlist(monkeypatch):
    """An infinite playlist of SHOWS, one theme each; call it with a difficulty mode (and settings to change)."""
    import _app_scripts.file.session_end  # noqa: F401  (settles the import cycle)
    from _app_scripts.file.metadata import metadata_fetch
    from _app_scripts.playlists import infinite
    from _app_scripts.queue_round.lightning_rounds import variety_round

    anime = {mal: {"mal": mal, "title": f"Anime {mal}", "eng_title": f"Anime {mal}", "popularity": rank,
                   "series": series, "season": f"Fall {year}", "type": "TV", "slug": "OP1",
                   "cover": f"https://example.com/{mal}.jpg"} for mal, (rank, series, year) in SHOWS.items()}
    monkeypatch.setattr(state.metadata, "anime_metadata", anime)
    monkeypatch.setattr(variety_round, "_series_popularity_cache", None)
    monkeypatch.setattr(metadata_fetch, "get_metadata", lambda entry, *_args, **_kwargs: anime.get(entry))
    monkeypatch.setattr(infinite, "get_infinite_directory_files", lambda **_kwargs: list(anime))

    def load(mode, infinite_playlist=True, **settings):
        monkeypatch.setattr(state.metadata, "playlist", {
            "name": "Test", "playlist": list(anime), "infinite": infinite_playlist, "difficulty": mode,
            "infinite_settings": settings})
    return load


def dealt(one_per_series=False):
    """{mal id: popularity group} of what a deck would get."""
    from _app_scripts.queue_round import party_session

    ranges = party_session.difficulty_ranges()
    found = party_session.collect_anime(party_session.playlist_source(), one_per_series)
    return {data["mal"]: party_session.tier_of(data, ranges) for data, *_rest in found}


@pytest.mark.parametrize("mode, expected", [
    (VERY_EASY, {"1", "2"}), (EASY, {"1", "2", "3"}), (NORMAL, set(SHOWS)), (HARD, {"3", "4", "5"}),
    (VERY_HARD, {"4", "5"}), (RANDOM, set(SHOWS)), (None, set(SHOWS))])
def test_a_deck_gets_only_the_modes_groups(playlist, mode, expected):
    playlist(mode)
    assert set(dealt()) == expected


def test_a_playlist_that_isnt_infinite_ignores_the_mode(playlist):
    playlist(VERY_EASY, infinite_playlist=False)
    assert dealt() == {"1": 0, "2": 2, "3": 1, "4": 2, "5": 2}


def test_a_sequel_counts_as_its_series_only_while_series_are_grouped(playlist):
    playlist(VERY_EASY)
    assert dealt() == {"1": 0, "2": 0}      # dealt as easy too: nothing is from a group the mode leaves out
    playlist(VERY_EASY, group_series=False)
    assert dealt() == {"1": 0}
    playlist(VERY_HARD, group_series=False)
    assert dealt() == {"2": 2, "4": 2, "5": 2}


def test_getting_warmer_offers_only_easy_anime_on_very_easy():
    from _app_scripts.queue_round.getting_warmer_game import Card, Game, Settings
    from _app_scripts.queue_round.getting_warmer_stage import _choice_text

    cards = [Card(f"mal:{i}", f"Anime {i}", "https://example.com/c.jpg", tier=0, franchises=frozenset({f"mal:{i}"}))
             for i in range(8)]
    game = Game(cards, Settings(), None, rng=random.Random(1))
    assert [game.cards[card].tier for card in game._offer()] == [0, 0, 0]
    assert {card["difficulty"] for card in game.rules_samples()["offers"]} == {"Easy"}
    assert _choice_text(["easy"] * 3) == "one of three **easy** anime."
    assert _choice_text(["medium", "medium", "hard"]) == "a **medium or hard** anime. Harder scores more."
    assert _choice_text(["easy", "medium", "hard"]) == "an **easy, medium or hard** anime. Harder scores more."


def test_fan_arts_rules_name_the_groups_on_offer():
    from _app_scripts.queue_round.fan_art_stage import _choice_text

    assert _choice_text([0, 1, 2]) == "one of three anime: **well known**, **middling** or **obscure**"
    assert _choice_text([0, 1, 1]) == "one of three anime: **well known** or **middling**"
    assert _choice_text([2, 2, 2]) == "one of three **obscure** anime"


def test_not_this_year_fills_a_missing_year_as_near_the_mode_as_it_can(playlist, monkeypatch):
    from _app_scripts.queue_round import majority_search, not_this_year, party_session

    monkeypatch.setattr(majority_search, "theme_entries", lambda mal: (mal,))
    monkeypatch.setattr(not_this_year, "NEAREST", 1)
    for mal, rank in (("6", 400), ("7", 9000), ("8", 100), ("9", 8000)):     # two years with only these
        state.metadata.anime_metadata[mal] = {
            **state.metadata.anime_metadata["1"], "mal": mal, "title": f"Anime {mal}", "eng_title": f"Anime {mal}",
            "series": f"Series {mal}", "popularity": rank, "season": f"Fall {2000 if mal in '67' else 2001}"}
    playlist(VERY_EASY)
    source, ranges = party_session.playlist_source(), party_session.difficulty_ranges()
    found = not_this_year._from_collection({2000, 2001}, ranges, set(), source)
    assert {card.id for card in found} == {"mal:6", "mal:8"}    # 2000 has nothing easy: the nearest. 2001 has
    playlist(NORMAL)
    found = not_this_year._from_collection({2000, 2001}, ranges, set(), party_session.playlist_source())
    assert len(found) == 4


def test_the_host_hears_which_mode_left_a_deck_short(playlist):
    from _app_scripts.queue_round import party_session

    playlist(VERY_EASY)
    assert party_session._mode_note(party_session.playlist_source()) == " on MODE: VERY EASY"
    playlist(NORMAL)
    assert party_session._mode_note(party_session.playlist_source()) == ""
    playlist(VERY_EASY, infinite_playlist=False)
    assert party_session._mode_note(party_session.playlist_source()) == ""


def test_a_change_of_mode_makes_new_rules_pictures_and_bingo_squares(playlist):
    from _app_scripts.queue_round import bingo_cards, fan_art, party_rules_book

    def made_from():
        return party_rules_book._source(fan_art.MODE, fan_art.MODE.settings), bingo_cards._playlist_key()

    playlist(NORMAL)
    normal = made_from()
    playlist(VERY_EASY)
    easy = made_from()
    assert normal[0] != easy[0] and normal[1] != easy[1]
    playlist(RANDOM)
    assert made_from()[0] == normal[0]      # the same groups, so the same pictures
