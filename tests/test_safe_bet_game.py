import datetime
import random
from types import SimpleNamespace

import pytest

from core.game_state import state
from _app_scripts.queue_round import safe_bet_categories as categories
from _app_scripts.queue_round.majority_search import Anime, Catalog as SearchCatalog
from _app_scripts.queue_round.party_game import ALL_IN_SECONDS, RECAP_SECONDS
from _app_scripts.queue_round.safe_bet_categories import Category, Index, Pool, entry_of
from _app_scripts.queue_round.safe_bet_game import NAMER_GRACE, READY_SECONDS, Game, Settings, bet_points, bet_value


ANIME = {
    "op": Anime("mal:21", "One Piece", "https://example.com/op.png", "series:one piece", 1999, "TV", 2_500_000,
                tracks=("OnePiece-OP1.webm",)),
    "opfilm": Anime("mal:12859", "One Piece Film: Z", "https://example.com/z.png", "series:one piece", 2012, "Movie",
                    300_000),
    "lagoon": Anime("mal:889", "Black Lagoon", "https://example.com/bl.png", "series:black lagoon", 2006, "TV",
                    600_000),
    "naruto": Anime("mal:20", "Naruto", "https://example.com/n.png", "series:naruto", 2002, "TV", 2_900_000),
    "shippuden": Anime("mal:1735", "Naruto Shippuden", "https://example.com/s.png", "series:naruto", 2007, "TV",
                       2_000_000),
    "aot": Anime("mal:16498", "Attack on Titan", "https://example.com/a.png", "series:attack on titan", 2013, "TV",
                 4_400_000, alt="Shingeki no Kyojin"),
    "frieren": Anime("mal:52991", "Frieren", "https://example.com/f.png", "mal:52991", 2023, "TV", 1_200_000),
    "pirates": Anime("mal:5", "Space Pirates", "https://example.com/p.png", "mal:5", 2004, "TV", 150_000),
    "remote": Anime("al:999", "Somewhere Only AniList Knows", "https://example.com/r.png", "al:999"),
    "remote_op": Anime("al:555", "One Piece Fan Letter", "https://example.com/fl.png", "series:one piece"),
}


def tag(name, rank=90, spoiler=False):
    return {"name": name, "rank": rank, "spoiler": spoiler}


MAL = {
    "op": {"type": "TV", "score": 8.7, "popularity": 20, "episodes": 1100, "studios": ["Toei Animation"],
           "season": "Fall 1999", "songs": [{"type": "OP", "artist": ["Hiroshi Kitadani"]}]},
    "opfilm": {"type": "Movie", "score": 8.0, "studios": ["Toei Animation"]},
    "lagoon": {"type": "TV", "score": 8.0, "studios": ["Madhouse"], "season": "Spring 2006"},
    "naruto": {"type": "TV", "score": 8.0, "popularity": 8, "episodes": 220, "studios": ["Pierrot"],
               "season": "Fall 2002", "songs": [{"type": "ED", "artist": ["Hiroshi Kitadani"]}]},
    "shippuden": {"type": "TV", "score": 8.3, "episodes": 500, "studios": ["Pierrot"], "season": "Winter 2007"},
    "aot": {"type": "TV", "score": 8.5, "popularity": 1, "studios": ["Wit Studio"], "genres": ["Action"],
            "season": "Spring 2013"},
    "frieren": {"type": "TV", "score": 9.3, "studios": ["Madhouse"], "season": "Fall 2023"},
    "pirates": {"type": "TV", "score": 6.1, "season": "Spring 2004"},
}
ANILIST = {
    "op": {"tags": [tag("Pirates", 95)], "genres": ["Adventure"]},
    "lagoon": {"tags": [tag("Pirates", 40)]},           # answers count it; it isn't clear enough for the examples
    "naruto": {"tags": [tag("Ninja", 95)]},
    "shippuden": {"tags": [tag("Ninja", 92)]},
    "aot": {"tags": [tag("Military", 90), tag("Pirates", 80, spoiler=True)]},
    "frieren": {"tags": [tag("Elf", 99)], "genres": ["Fantasy"]},
    "pirates": {"tags": [tag("Pirates", 99)]},
}
PIRATES = Category("Anime with pirates", "theme", ((("tag", "pirates"),),), ("pirate", "pirates", "kaizoku"))
NINJA = Category("Anime with ninja", "theme", ((("tag", "ninja"),),), ("ninja",))
ELVES = Category("Anime with elves", "theme", ((("tag", "elf"),),), ("elf",))
MOVIES = Category("Anime movies", "data", ((("type", "movie"),),), ("movie",))
LOW = Category("Anime rated under 6.5 on MAL", "data", ((("score", "6.5-"),),))
EARLY = Category("Anime first aired/released in 2000–2004", "year", ((("years", "2000-2004"),),))
LETTER_S = Category("Anime titles starting with S", "letter", ((("letter", "s"),),))
STUDIO = Category("Anime animated by Madhouse", "studio", ((("studio", "madhouse"),),))
ARTIST = Category("Anime with a theme song by Hiroshi Kitadani", "artist", ((("artist", "hiroshi kitadani"),),))
OFFERED = [PIRATES, NINJA, ELVES, MOVIES, LOW, EARLY, STUDIO, ARTIST]


def make_index():
    return Index([entry_of(anime, MAL[name], ANILIST.get(name)) for name, anime in ANIME.items() if name in MAL])


class Catalog:
    def get(self, answer_id):
        return next((anime for anime in ANIME.values() if anime.id == answer_id), None)


def make_game(players=4, start=True, seed=3, past=None, **settings):
    pool = Pool(list(OFFERED), make_index(), dict(past or {}))
    game = Game(pool, Settings(**settings), Catalog(), rng=random.Random(seed))
    names = {f"seat{i}": f"Player {i}" for i in range(players)}
    game.synchronize_players(names, 0)
    if start:
        game.advance(0)         # the host starts: the countdown
        game.advance(0)         # ...skipped
    return game, names


def act(game, key, now=1, **fields):
    return game.submit(key, {"game": game.id, "turn": game.turn, "phase": game.phase, **fields}, now)


def pick(game, category=PIRATES, now=1):
    if category not in game.offers:
        game.offers[0] = category
    assert act(game, game.namer, now, choice=str(game.offers.index(category)))


def bet_all(game, bets, now=2):
    """Each bettor in turn order bets the next number in bets; then the betting ends, and the naming starts (the
    countdown skipped) a second later."""
    for key, bet in zip(game.bettors(), bets):
        assert act(game, key, now, choice=str(bet))
    start_naming(game, now + 1)


def start_naming(game, now):
    """Close the betting and skip the countdown: the naming's clock starts at now."""
    game.advance(now)
    assert game.phase == "ready"
    game.advance(now)
    assert game.phase == "run"


def name(game, anime, now):
    return act(game, game.namer, now, card=ANIME[anime].id)


# ── categories ───────────────────────────────────────────────────────────
def test_the_category_list_reads_and_every_section_has_its_kind():
    found = categories.load_categories()
    texts = {category.text for category in found}
    assert "Anime with pirates" in texts and "Anime that premiered in {season}" in texts
    assert {category.kind for category in found} == {"theme", "data", "year", "letter"}
    pirates = next(category for category in found if category.text == "Anime with pirates")
    assert pirates.rule == ((("tag", "pirates"),),) and pirates.words == ("pirate", "pirates", "kaizoku")
    assert all(category.rule for category in found)
    assert {"Isekai anime", "Sports anime", "Anime movies"} <= {category.text for category in found if category.easy}
    assert not pirates.easy


def test_a_line_that_cannot_be_read_says_where():
    with pytest.raises(ValueError, match="line 2"):
        categories.parse("[Tags]\nAnime with robots | robots")
    with pytest.raises(ValueError, match="isn't a value"):
        categories.parse("Long anime | episodes: lots")
    with pytest.raises(ValueError, match="isn't a value"):
        categories.parse("Anime starting with AB | letter: ab")
    with pytest.raises(ValueError, match="needs a rule"):
        categories.parse("Anime with robots")


def test_the_latest_season_waits_a_month_into_a_new_one():
    assert categories.latest_season(datetime.date(2026, 12, 12)) == ("fall", 2026)
    assert categories.latest_season(datetime.date(2026, 10, 10)) == ("summer", 2026)
    assert categories.latest_season(datetime.date(2027, 1, 15)) == ("fall", 2026)
    assert categories.latest_season(datetime.date(2027, 2, 1)) == ("winter", 2027)


def test_dates_fill_in():
    found = {category.text: category for category in categories.parse(
        "[Years]\nAnime from {year} | year: this\nAnime from {last year} | year: last\n"
        "Anime from {season} | season: latest")}
    dated = [categories.dated(category, datetime.date(2026, 12, 12)) for category in found.values()]
    assert [(category.text, category.rule) for category in dated] == [
        ("Anime from 2026", ((("years", "2026-2026"),),)),
        ("Anime from 2025", ((("years", "2025-2025"),),)),
        ("Anime from Fall 2026", ((("season", "fall 2026"),),))]
    assert all(category.hide and category.per_entry for category in dated)


def test_any_season_of_a_show_counts_and_tags_count_at_any_rank():
    index = make_index()
    assert index.fits(PIRATES, ANIME["op"]) and index.fits(PIRATES, ANIME["opfilm"])     # the film's show fits
    assert index.fits(PIRATES, ANIME["lagoon"])           # a low-ranked tag still counts for an answer
    assert index.fits(PIRATES, ANIME["aot"])              # ...and so does a spoiler tag
    assert index.fits(PIRATES, ANIME["naruto"]) is False
    assert index.fits(PIRATES, ANIME["remote_op"])        # only AniList knows it, but its show is One Piece
    assert index.fits(PIRATES, ANIME["remote"]) is None   # standing alone: can't be checked


def test_types_and_low_scores_check_the_very_anime_named():
    index = make_index()
    assert MOVIES.per_entry and MOVIES.hide and LOW.per_entry
    assert index.fits(MOVIES, ANIME["opfilm"]) and index.fits(MOVIES, ANIME["op"]) is False
    assert index.fits(MOVIES, ANIME["remote_op"]) is None
    assert index.fits(LOW, ANIME["pirates"]) and index.fits(LOW, ANIME["naruto"]) is False


def test_release_ranges_require_the_selected_animes_first_release():
    index = make_index()
    recent = Category("Anime first aired/released in 2010–2014", "year", ((("years", "2010-2014"),),))
    winter = Category("Anime that premiered in Winter 2007", "year", ((("season", "winter 2007"),),))
    assert EARLY.per_entry and EARLY.hide
    assert index.fits(EARLY, ANIME["naruto"]) and not index.fits(EARLY, ANIME["shippuden"])
    assert index.fits(recent, ANIME["opfilm"]) and not index.fits(recent, ANIME["op"])
    assert index.fits(winter, ANIME["shippuden"]) and not index.fits(winter, ANIME["naruto"])
    assert index.fits(recent, ANIME["remote_op"]) is None


def test_release_year_uses_the_actual_premiere_when_the_anime_season_has_a_different_year():
    anime = Anime("mal:40028", "Attack on Titan: Final Season", "cover", "series:attack on titan", 2021, "TV")
    index = Index([entry_of(anime, {"season": "Winter 2021", "aired": "Dec 7, 2020 to Mar 29, 2021"})])
    year_2020 = Category("First aired in 2020", "year", ((("years", "2020-2020"),),))
    year_2021 = Category("First aired in 2021", "year", ((("years", "2021-2021"),),))
    assert index.fits(year_2020, anime) and not index.fits(year_2021, anime)
    unknown = Anime("al:1", "Unknown date", "cover", "al:1")
    index = Index([entry_of(unknown, {})])
    assert index.fits(year_2020, unknown) is None and not index.checkable(year_2020, unknown)


def test_title_letter_uses_either_title_of_the_selected_anime():
    index = make_index()
    assert LETTER_S.per_entry and LETTER_S.specific_search
    assert index.fits(LETTER_S, ANIME["aot"])  # Shingeki no Kyojin
    assert LETTER_S.answer_title(ANIME["aot"]) == "Shingeki no Kyojin"
    assert PIRATES.answer_title(ANIME["aot"]) == "Attack on Titan"
    assert index.fits(LETTER_S, ANIME["pirates"])
    assert not index.fits(LETTER_S, ANIME["op"])
    # A franchise's differently titled sequel cannot make the original series a valid letter answer.
    movie = Anime("mal:1", "The Last: Naruto the Movie", "cover", ANIME["naruto"].franchise, 2014, "Movie")
    index = Index([*index.entries.values(), entry_of(movie, {})])
    letter_t = Category("Anime titles starting with T", "letter", ((("letter", "t"),),))
    assert index.fits(letter_t, movie) and not index.fits(letter_t, ANIME["naruto"])


def test_offering_counts_well_known_shows_that_clearly_fit_and_the_examples_skip_named_ones():
    index = make_index()
    assert index.known(PIRATES) == 2                      # One Piece and Space Pirates; not Black Lagoon or a spoiler
    assert index.known(PIRATES, minimum=200_000) == 1
    assert [anime.title for anime in index.examples(PIRATES)] == ["One Piece", "Space Pirates"]
    assert [anime.title for anime in index.examples(PIRATES, skip={"series:one piece"})] == ["Space Pirates"]


def test_studio_and_artist_categories_come_from_the_metadata(monkeypatch):
    monkeypatch.setattr(state.metadata, "anime_metadata", {anime.id.removeprefix("mal:"): MAL[name]
                                                           for name, anime in ANIME.items() if name in MAL})
    made = {category.text: category for category in make_index().generated(minimum=2)}
    assert set(made) == {"Anime animated by Madhouse", "Anime with a theme song by Hiroshi Kitadani"}
    assert made["Anime animated by Madhouse"].kind == "studio"
    assert made["Anime with a theme song by Hiroshi Kitadani"].rule == ((("artist", "hiroshi kitadani"),),)


def test_build_pool_keeps_categories_enough_well_known_anime_fit(monkeypatch):
    monkeypatch.setattr(categories, "load_categories", lambda: [PIRATES, NINJA, ELVES])
    monkeypatch.setattr(categories, "OFFER_MINIMUM", 2)
    monkeypatch.setattr(Index, "generated", lambda self, minimum=0: [])
    pool = categories.build_pool(datetime.date(2026, 12, 12), index=make_index())
    assert [(category.text, category.known) for category in pool.categories] == [("Anime with pirates", 2)]


def test_title_letters_need_more_familiar_franchises_to_be_offered(monkeypatch):
    monkeypatch.setattr(categories, "load_categories", lambda: [PIRATES, LETTER_S])
    monkeypatch.setattr(categories, "OFFER_MINIMUM", 2)
    monkeypatch.setattr(categories, "LETTER_MINIMUM", 3)
    monkeypatch.setattr(Index, "generated", lambda self, minimum=0: [])
    index = make_index()
    assert index.known(LETTER_S) == 2
    assert [category.text for category in categories.build_pool(index=index).categories] == [PIRATES.text]
    monkeypatch.setattr(categories, "LETTER_MINIMUM", 2)
    assert [category.text for category in categories.build_pool(index=index).categories] == [PIRATES.text, LETTER_S.text]


def test_offers_are_of_different_kinds_and_one_is_always_a_tag_or_genre():
    pool = Pool(list(OFFERED), make_index(), rng=random.Random(1))       # (none marked easy)
    for _ in range(12):
        offers = pool.offer()
        kinds = [category.kind for category in offers]
        assert len(offers) == 3 and len(set(kinds)) == 3 and "theme" in kinds


EASY = [Category(text, "theme", ((("tag", text.casefold()),),), easy=True)
        for text in ("Isekai anime", "Sports anime", "Mecha anime")]
EASY_MOVIES = Category("Anime films", "data", ((("type", "movie"),),), easy=True)


def test_a_star_marks_a_category_easy_and_it_stays_easy_only_when_enough_well_known_anime_fit(monkeypatch):
    found = categories.parse("[Tags]\n* Anime with pirates | tag: Pirates | pirate\nAnime with ninja | tag: Ninja")
    assert [(category.text, category.easy) for category in found] == [("Anime with pirates", True),
                                                                       ("Anime with ninja", False)]
    assert found[0].words == ("pirate",)
    monkeypatch.setattr(categories, "load_categories", lambda: found)
    monkeypatch.setattr(categories, "OFFER_MINIMUM", 1)
    monkeypatch.setattr(Index, "generated", lambda self, minimum=0: [])
    for minimum, easy in ((2, True), (3, False)):       # two well-known anime have pirates
        monkeypatch.setattr(categories, "EASY_KNOWN", minimum)
        pool = categories.build_pool(datetime.date(2026, 12, 12), index=make_index())
        assert [(category.text, category.easy) for category in pool.categories] == [("Anime with pirates", easy),
                                                                                   ("Anime with ninja", False)]


def test_every_offer_has_an_easy_one_and_the_harder_tags_still_come_up():
    pool = Pool(list(OFFERED) + EASY + [EASY_MOVIES], make_index(), rng=random.Random(4))
    seen = set()
    for _ in range(60):
        offers = pool.offer()
        easy = [category for category in offers if category.easy]
        others = [category for category in offers if not category.easy]
        assert len(offers) == 3 and len(easy) == 1
        kinds = [category.kind for category in others]
        assert len(set(kinds)) == 2 and easy[0].kind not in set(kinds) - {"theme"}      # different kinds...
        assert "theme" in [category.kind for category in offers]        # ...and always a tag or genre
        seen.update(category.text for category in offers)
    assert {"Anime with pirates", "Anime with ninja", "Anime with elves", "Anime films"} <= seen
    assert {category.text for category in OFFERED} <= seen          # every kind still comes up


def test_categories_played_lately_on_the_playlist_are_offered_last():
    themes = [PIRATES, NINJA, ELVES]
    pool = Pool(themes, make_index(), past={PIRATES.key: 1, NINJA.key: 5}, rng=random.Random(2))
    assert [pool.offer(1)[0] for _ in range(3)] == [ELVES, NINJA, PIRATES]     # never, then the longest ago
    assert pool.offer(1)[0] == ELVES        # all offered: round again


# ── the namer's search ───────────────────────────────────────────────────
SEARCH_META = {
    "889": {"title": "Black Lagoon", "type": "TV", "cover": "https://example.com/bl.jpg", "members": 600_000},
    "21": {"title": "One Piece", "type": "TV", "cover": "https://example.com/op.jpg", "members": 2_500_000,
           "series": ["One Piece"]},
    "5": {"title": "Mouretsu Pirates", "eng_title": "Bodacious Space Pirates", "type": "TV",
          "cover": "https://example.com/p.jpg", "members": 150_000},
    "6": {"title": "Pirate Pirate", "type": "OVA", "cover": "https://example.com/pp.jpg", "members": 100},
}


@pytest.fixture
def search(monkeypatch):
    monkeypatch.setattr(state.metadata, "anime_metadata", SEARCH_META)
    monkeypatch.setattr(state.metadata, "file_metadata", {})
    catalog = SearchCatalog()
    monkeypatch.setattr(catalog, "_anilist", lambda query: [])     # offline
    return lambda text: [anime.title for anime in catalog.search(text, ignore=PIRATES.words)]


def test_category_words_find_nothing_alone_but_still_count_with_another_word(search):
    assert search("pirates") == [] and search("pir") == [] and search("kaizoku") == []
    assert search("space pirates") == ["Bodacious Space Pirates"]
    assert search("bodacious") == ["Bodacious Space Pirates"]
    assert search("pirate pirate") == []                  # every word is the category's
    assert search("piratse space") == ["Bodacious Space Pirates"]      # a slip of a category word is one too
    assert search("one piece") == ["One Piece"] and search("on") == []     # the rest needs 3+ letters


# ── the game ─────────────────────────────────────────────────────────────
def test_the_namer_picks_one_of_three_secret_categories_then_everyone_bets():
    game, _ = make_game()
    assert game.phase == "pick" and game.namer == "seat0" and len(game.offers) == 3
    assert game.view(1, "seat0")["offers"] and not game.view(1, "seat1")["offers"] and not game.view(1)["offers"]
    assert not act(game, "seat1", choice="0")             # only the namer picks
    pick(game, PIRATES)
    assert game.phase == "bet" and game.timer_duration == 25
    assert game.view(2)["category"]["text"] == "Anime with pirates"
    assert PIRATES.key in game.used_keys


def test_bets_are_secret_until_the_reveal_and_can_change_until_betting_ends():
    game, _ = make_game()
    pick(game)
    assert act(game, "seat1", 2, choice="5") and act(game, "seat1", 2, choice="4")      # changed their mind
    assert game.view(2, "seat1")["can_bet"]                 # still theirs to change
    assert not act(game, "seat0", 2, choice="3")          # the namer doesn't bet
    assert not act(game, "seat2", 2, choice="100") and not act(game, "seat2", 2, choice="-1")
    mine = {bettor["name"]: bettor for bettor in game.view(2, "seat1")["bettors"]}
    assert mine["Player 1"]["bet"] == 4 and mine["Player 1"]["in"] and not mine["Player 2"]["in"]
    for key in (None, "seat0", "seat2"):
        assert all(bettor["bet"] is None for bettor in game.view(2, key)["bettors"])
    assert game.view(2, "seat1")["own_bet"] == 4 and game.view(2)["bets_in"] == 1


def test_everyone_betting_ends_the_betting_early():
    game, _ = make_game()
    pick(game, now=1)
    for key in game.bettors():
        act(game, key, 2, choice="2")
    assert game.deadline == 2 + ALL_IN_SECONDS
    assert act(game, game.bettors()[0], 3, choice="6")       # the last seconds: still time to change
    game.tick(2 + ALL_IN_SECONDS)
    assert game.phase == "ready" and game.timer_duration == READY_SECONDS      # 3, 2, 1...
    assert game.bets[game.bettors()[0]] == 6
    assert not act(game, game.bettors()[0], 6, choice="1")   # betting's over
    game.tick(2 + ALL_IN_SECONDS + READY_SECONDS)
    assert game.phase == "run" and game.timer_duration == 15  # ...GO: the clock starts


def test_a_countdown_starts_the_naming_and_the_namer_can_type_but_not_answer_until_go(monkeypatch):
    from _app_scripts.queue_round import majority_search, safe_bet

    monkeypatch.setattr(majority_search.CATALOG, "search", lambda query, ignore=(): [ANIME["op"]])
    session = object.__new__(safe_bet.Session)
    game, _ = make_game()
    session.game, session.typing = game, None
    pick(game)
    for key, bet in zip(game.bettors(), (1, 2, 3)):
        act(game, key, 2, choice=str(bet))
    game.advance(5)
    assert game.phase == "ready" and game.deadline == 5 + READY_SECONDS
    namer, bettor = game.view(5, "seat0"), game.view(5, "seat1")
    assert namer["can_search"] and not namer["can_name"] and not bettor["can_search"]
    assert namer["category"]["text"] == "Anime with pirates" and game.phase_status()[0] == {"Player 0"}
    assert [result["title"] for result in session._search("seat0", "one")] == ["One Piece"]     # typing...
    game.show_typing(session.typing)
    assert game.view(6)["typing"]["query"] == "one"           # ...shows on the TV
    assert not name(game, "op", 6)                            # ...but answers wait for GO
    game.tick(5 + READY_SECONDS)
    assert game.phase == "run" and game.deadline == 5 + READY_SECONDS + 15
    assert game.view(8, "seat0")["can_name"] and name(game, "op", 8.5)
    game, _ = make_game()
    pick(game)
    assert act(game, "seat1", 2, choice="4")
    game.advance(3)
    assert game.phase == "ready"
    game.sit_out("seat0", True, 4)            # the namer leaving in the countdown: the next player's turn
    assert game.phase == "pick" and game.namer == "seat1"


def test_right_answers_start_the_clock_again_and_a_show_counts_once():
    game, _ = make_game()
    pick(game)
    bet_all(game, [1, 2, 3], now=2)
    assert name(game, "op", 5) and game.deadline == 5 + 15
    assert not name(game, "opfilm", 7)        # the same show again: turned away, not a mistake
    assert not name(game, "remote", 8)        # can't be checked: turned away
    assert game.phase == "run" and len(game.answers) == 1
    assert name(game, "lagoon", 9) and game.deadline == 9 + 15
    assert not name(game, "pirates", 9.2)     # too quick after the last (a double tap)
    assert name(game, "pirates", 10) and game.view(10)["count"] == 3
    assert not act(game, "seat1", 11, card=ANIME["aot"].id)     # only the namer names


def test_an_answer_that_does_not_fit_ends_the_turn_and_the_bets_are_scored():
    game, _ = make_game()
    pick(game)
    bet_all(game, [1, 2, 4], now=2)           # Player 1 bets 1, Player 2 bets 2, Player 3 bets 4
    name(game, "op", 5)
    name(game, "lagoon", 6)
    assert name(game, "naruto", 7)            # no pirates there
    assert game.phase == "result" and game.ending == "mistake" and game.mistake.title == "Naruto"
    # Two named: Player 2's 2 is exact; Player 1's 1 and Player 3's 4 are further off.
    assert game.results == {"seat2": 3, "seat0": 2}
    view = game.view(8)
    assert {bettor["name"]: bettor["bet"] for bettor in view["bettors"]} == {"Player 1": 1, "Player 2": 2, "Player 3": 4}
    assert view["mistake"]["title"] == "Naruto" and view["namer_points"] == 2
    assert [example["title"] for example in view["examples"]] == ["Space Pirates"]     # One Piece was named
    assert view["playing"] == ANIME["op"].id          # the best-known answer's theme


def test_the_closest_bet_scores_over_or_under():
    settings = Settings()
    assert bet_points({"a": 3, "b": 3, "c": 1, "d": 9}, 5, settings) == ({"a": 2, "b": 2}, 3)
    assert bet_points({"a": 5, "b": 2}, 5, settings) == ({"a": 3}, 2)
    assert bet_points({"a": 6, "b": 7}, 5, settings) == ({"a": 2}, 0)        # over is fine: 6 is closest
    assert bet_points({"a": 4, "b": 6}, 5, settings) == ({"a": 2, "b": 2}, 2)    # one under, one over: a tie
    assert bet_points({"a": 2, "b": 7}, 5, settings) == ({"b": 2}, 2)
    assert bet_points({"a": 0}, 0, settings) == ({"a": 3}, 0)


def test_the_namer_scores_by_share_of_submitted_bets_and_gets_a_perfect_bonus():
    for total, expected in [(2, [0, 2, 5]), (8, [0, 1, 1, 2, 2, 3, 3, 4, 5])]:
        for beaten, namer_points in enumerate(expected):
            bets = {str(index): 0 if index < beaten else 1 for index in range(total)}
            assert bet_points(bets, 1, Settings())[1] == namer_points
    assert bet_points({}, 5, Settings()) == ({}, 0)
    assert bet_points({"a": 1, "b": 2}, 3, Settings(beat=2, perfect=0))[1] == 8


def test_only_accepted_answers_supply_music_until_examples_are_revealed(monkeypatch):
    from dataclasses import replace
    from _app_scripts.queue_round.safe_bet import Session

    game, _ = make_game()
    session = Session.__new__(Session)
    session.game, session.failed_clips = game, {}
    pick(game)
    bet_all(game, [2, 3, 4])
    game.show_typing((game.turn, 0, "one", ["One Piece"]))
    assert session._clip_card(game.view(3)) is None
    assert name(game, "lagoon", 5) and session._clip_card(game.view(5)) is None
    assert name(game, "op", 6) and session._clip_card(game.view(6)) == ANIME["op"].id
    for key in ("pirates", "naruto"):
        monkeypatch.setitem(ANIME, key, replace(ANIME[key], tracks=(key + "-OP1.webm",)))
    assert name(game, "pirates", 7) and session._clip_card(game.view(7)) == ANIME["pirates"].id
    assert name(game, "naruto", 8) and game.phase == "result"
    assert session._clip_card(game.view(8)) == ANIME["naruto"].id

    game, _ = make_game()
    session.game = game
    pick(game)
    bet_all(game, [2, 3, 4])
    game.advance(20)      # no accepted answers, but One Piece is now a public example
    assert session._clip_card(game.view(20)) == ANIME["op"].id


def test_the_old_rule_closest_without_going_over_is_a_setting():
    settings = Settings(not_over=True)
    assert bet_points({"a": 3, "b": 3, "c": 1, "d": 9}, 5, settings) == ({"a": 2, "b": 2}, 3)
    assert bet_points({"a": 5, "b": 2}, 5, settings) == ({"a": 3}, 2)
    assert bet_points({"a": 6, "b": 7}, 5, settings) == ({}, 0)      # everyone over: nobody scores
    assert bet_points({"a": 2, "b": 7}, 5, settings) == ({"a": 2}, 2)
    assert bet_points({"a": 4, "b": 6}, 5, settings) == ({"a": 2}, 2)
    assert bet_value("07") == 7 and bet_value("x") is None and bet_value("100") is None and bet_value(3) is None


def test_a_count_past_every_bet_ends_the_turn_as_nothing_more_could_change(monkeypatch):
    game, _ = make_game()
    pick(game)
    bet_all(game, [1, 2, 1], now=2)
    name(game, "op", 5)
    assert name(game, "lagoon", 6) and game.phase == "run"     # level with the highest bet: an exact one still counts
    assert name(game, "pirates", 7)
    assert game.phase == "success" and game.ending == "beat" and len(game.answers) == 3 and game.mistake is None
    assert game.results == {"seat2": 2, "seat0": 5}           # the highest bet is closest; the namer beat all of them
    view = game.view(8)
    assert view["ending"] == "beat" and view["count"] == 3 and not view["can_name"]
    assert all(bettor["bet"] is None for bettor in view["bettors"])
    stage, _frames, labels = make_stage(monkeypatch)
    stage.render(view, 8, game.revision)
    assert labels[stage.INFO] == "PLAYER 0 BEAT EVERY BET!"
    assert stage.frame_sound == ("tada", 0)
    game.advance(game.deadline)
    assert game.phase == "result" and game.view(game.clock_start)["ending"] == "beat"
    assert game.rounds == 1 and game.results == {"seat2": 2, "seat0": 5}


def test_a_round_nobody_bets_in_is_skipped():
    game, _ = make_game()
    pick(game)
    game.advance(3)                           # nobody bet: nothing to name against
    assert game.phase == "pick" and game.namer == "seat1" and game.rounds == 0 and game.results == {}
    assert game.view(3)["skipped"] == "Round skipped: nobody bet."
    assert "seat0" not in game.named_lap      # not their fault: they name again before the lap's out
    pick(game, now=4)
    assert game.view(4)["skipped"] == ""


def test_a_namer_who_picks_no_category_misses_their_turn():
    game, _ = make_game(players=3)
    namers, now = [], 0
    game.advance(1)                           # seat0 lets the clock run out
    assert game.phase == "pick" and game.namer == "seat1" and game.rounds == 0 and game.category is None
    assert game.view(1)["skipped"] == "Round skipped: Player 0 didn’t pick a category."
    assert game.view(1, "seat2")["skipped"] == game.skip_note     # on the player page too
    for _turn in range(3):
        namers.append(game.namer)
        pick(game, now=now + 1)
        assert act(game, game.bettors()[0], now + 1, choice="2")
        for _step in range(5):                # the bets, the countdown, time's up, the reveal, the round scores
            game.advance(now + 2)
        now += 5
    assert namers == ["seat1", "seat2", "seat0"]      # their go this time round the table was the skipped one


def test_the_clock_running_out_ends_the_turn_and_the_count_stands():
    game, _ = make_game()
    pick(game)
    bet_all(game, [0, 1, 5], now=2)
    name(game, "op", 5)
    game.tick(5 + 15)
    assert game.phase == "result" and game.ending == "time" and len(game.answers) == 1
    assert game.results == {"seat2": 3, "seat0": 2}   # Player 2's 1 is exact; the namer beat the 0
    game.advance(30)
    assert game.phase == "recap" and game.timer_duration == RECAP_SECONDS
    game.advance(40)
    assert game.phase == "pick" and game.namer == "seat1"


def test_everyone_names_once_before_anyone_names_again():
    game, _ = make_game(players=3)
    namers, now = [], 0
    for _turn in range(4):
        namers.append(game.namer)
        pick(game, now=now + 1)
        assert act(game, game.bettors()[0], now + 1, choice="2")
        game.advance(now + 2)                 # the bets
        game.advance(now + 2)                 # the countdown
        game.advance(now + 3)                 # time's up
        game.advance(now + 4)                 # the reveal
        game.advance(now + 5)                 # the round scores
        now += 5
    assert namers == ["seat0", "seat1", "seat2", "seat0"]


def test_the_namer_leaving_passes_the_turn_or_ends_the_naming():
    game, names = make_game()
    pick(game)
    game.sit_out("seat0", True, 2)            # while betting: the next player's turn
    assert game.phase == "pick" and game.namer == "seat1" and game.skip_note == "Round skipped: the namer left."
    game, names = make_game()
    pick(game)
    bet_all(game, [1, 1, 1], now=2)
    name(game, "op", 4)
    game.synchronize_players({key: value for key, value in names.items() if key != "seat0"}, 5)
    game.tick(5)
    game.tick(5 + NAMER_GRACE - 1)
    assert game.phase == "run"                # a dropped connection gets a moment to come back
    game.tick(5 + NAMER_GRACE)
    assert game.phase == "result" and game.ending == "left" and game.results["seat1"] == 3


def test_the_tv_shows_what_the_namer_types_until_their_next_answer():
    game, _ = make_game()
    pick(game)
    bet_all(game, [1, 1, 1], now=2)
    game.show_typing((game.turn, 0, "one pie", ["One Piece", "One Piece Film: Z"]))
    assert game.view(4)["typing"] == {"query": "one pie", "titles": ["One Piece", "One Piece Film: Z"]}
    assert "typing" not in game.view(4, "seat1")
    revision = game.revision
    game.show_typing((game.turn, 0, "one piec", ["One Piece"]))
    assert game.revision == revision          # the player views don't change for it
    name(game, "op", 5)
    game.show_typing((game.turn, 0, "one piec", ["One Piece"]))     # from before the answer: stale
    assert game.view(6)["typing"] is None
    game.show_typing((game.turn, 1, "", []))
    assert game.view(6)["typing"] is None


def test_the_session_searches_for_the_namer_only_and_marks_what_cannot_count(monkeypatch):
    from _app_scripts.queue_round import majority_search, safe_bet

    found = [ANIME["op"], ANIME["remote"], ANIME["opfilm"]]
    monkeypatch.setattr(majority_search.CATALOG, "search", lambda query, ignore=(): found)
    session = object.__new__(safe_bet.Session)          # the search only, without a board or a player
    game, _ = make_game()
    session.game, session.typing = game, None
    pick(game, MOVIES)
    assert session._search("seat0", "one") == []          # not naming yet
    bet_all(game, [1, 1, 1], now=2)
    assert session._search("seat1", "one") == []          # not the namer
    results = session._search("seat0", "one")
    assert [(r["title"], r["year"], r["kind"], r["named"], r["unknown"]) for r in results] == [
        ("One Piece", 0, "", False, False), ("Somewhere Only AniList Knows", 0, "", False, True),
        ("One Piece Film: Z", 0, "", False, False)]       # a movies category hides the year and kind
    assert session.typing == (game.turn, 0, "one", ["One Piece", "Somewhere Only AniList Knows", "One Piece Film: Z"])
    name(game, "opfilm", 4)
    assert [r["named"] for r in session._search("seat0", "one")] == [True, False, True]


def test_letter_prompts_use_restricted_search_without_filtering_answers_by_letter(monkeypatch):
    from _app_scripts.queue_round import majority_search, safe_bet

    found = [ANIME["op"], ANIME["aot"]]
    monkeypatch.setattr(majority_search.CATALOG, "search_specific", lambda query: found if query == "specific" else [])
    monkeypatch.setattr(majority_search.CATALOG, "search", lambda *_args, **_kwargs: pytest.fail("broad search in a letter prompt"))
    session = object.__new__(safe_bet.Session)
    game, _ = make_game()
    session.game, session.typing = game, None
    pick(game, LETTER_S)
    bet_all(game, [1, 1, 1], now=2)
    assert game.view(4, game.namer)["category"]["specific_search"]
    assert session._search(game.namer, "s") == []
    results = session._search(game.namer, "specific")
    assert [result["id"] for result in results] == [anime.id for anime in found]
    assert all(not result["unknown"] for result in results)
    assert name(game, "aot", 5) and game.phase == "run"
    assert game.view(5)["answers"][0]["title"] == "Shingeki no Kyojin"
    assert name(game, "op", 6) and game.ending == "mistake"
    assert game.turn_record()["named"] == ["Shingeki no Kyojin"]


def test_scoreboard_marks_badge_and_turn_record():
    game, _ = make_game()
    assert game.phase_status() == ({"Player 0"}, set()) and game.badge_name() == "Player 0"
    pick(game)
    act(game, "seat1", 2, choice="1")
    assert game.phase_status() == ({"Player 1", "Player 2", "Player 3"}, {"Player 1"})
    start_naming(game, 3)
    name(game, "op", 4)
    name(game, "frieren", 5)
    assert game.turn_record() == {
        "turn": 1, "category": "Anime with pirates", "namer": "Player 0", "named": ["One Piece"],
        "mistake": "Frieren", "bets": {"Player 1": 1}, "points": {"Player 1": 3}}


def test_finishing_mid_naming_keeps_the_count():
    game, _ = make_game()
    pick(game)
    bet_all(game, [1, 3, 3], now=2)
    name(game, "op", 4)
    game.finish(5)
    assert game.phase == "finished" and game.seats["seat1"].score == 3
    view = game.view(5, "seat1")        # the final page shows how the cut-short turn stood
    assert view["ending"] == "time" and view["count"] == 1 and view["namer"] == "Player 0"
    assert [bettor["bet"] for bettor in view["bettors"]] == [1, 3, 3]


def test_a_game_that_ends_between_turns_shows_only_the_standings():
    game, _ = make_game()
    pick(game)
    bet_all(game, [1, 3, 3], now=2)
    name(game, "op", 4)
    game.advance(4 + game.settings.answer)      # the clock runs out: the reveal
    assert game.phase == "result"
    game.finish(30)
    view = game.view(30, "seat1")
    assert view["ending"] is None and view["bettors"] == [] and view["namer"] is None
    assert view["standings"][0]["name"] == "Player 1"


# ── the board ────────────────────────────────────────────────────────────
def make_stage(monkeypatch, size=(1920, 1080)):
    from PIL import Image
    from _app_scripts.playback import osd_text
    from _app_scripts.queue_round import party_stage
    from _app_scripts.queue_round.safe_bet_stage import Stage

    labels = {}
    monkeypatch.setattr(osd_text, "set_countdown", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(osd_text, "set_floating_text", lambda name, value, **_kwargs: labels.__setitem__(name, value))
    monkeypatch.setattr(osd_text, "osd_command", lambda *_args: None)
    monkeypatch.setattr(party_stage, "_fetch_cover", lambda _url: party_stage.Art(Image.new("RGBA", (70, 100), "red")))
    frames = []
    from mpv_fake import Player as FakeMpv
    backend = FakeMpv(frames)
    return Stage(SimpleNamespace(_p=backend, get_osd_size=lambda: size)), frames, labels


@pytest.mark.parametrize("not_over, losers", [(False, {"1 OFF", "2 OFF"}), (True, {"OVER"})])
def test_the_reveal_says_why_each_bet_lost(monkeypatch, not_over, losers):
    from PIL import ImageDraw

    stage, _frames, _labels = make_stage(monkeypatch)
    written = []
    draw_text = ImageDraw.ImageDraw.text

    def text(self, xy, words, *args, **kwargs):
        written.append(words)
        return draw_text(self, xy, words, *args, **kwargs)

    monkeypatch.setattr(ImageDraw.ImageDraw, "text", text)
    game, _ = make_game(not_over=not_over)
    pick(game)
    bet_all(game, [0, 1, 3], now=2)          # one named: 1 is exact, 0 is one under, 3 is two over
    name(game, "op", 3)
    game.advance(3 + game.settings.answer)
    assert game.phase == "result"
    stage.render(game.view(18), 18, game.revision)
    written.clear()
    stage.render(game.view(23), 23, game.revision)      # every bet has turned over
    assert {words for words in written if words == "OVER" or words.endswith(" OFF")} == losers
    assert "+3 EXACT" in written


def test_a_skipped_round_says_why_on_the_screen_until_the_next_gets_going(monkeypatch):
    stage, _frames, labels = make_stage(monkeypatch)
    game, _ = make_game()
    game.advance(30)
    stage.render(game.view(30), 30, game.revision)
    assert labels[stage.INFO] == "ROUND SKIPPED: PLAYER 0 DIDN’T PICK A CATEGORY · PLAYER 1 IS PICKING A CATEGORY"
    game.pause(31)
    stage.render(game.view(31), 31, game.revision)
    assert labels[stage.INFO] == "PAUSED"
    game.pause(32)
    pick(game, now=33)
    stage.render(game.view(33), 33, game.revision)
    assert labels[stage.INFO] == "PLACE YOUR BETS · 0/3 IN"


def test_every_phase_renders(monkeypatch):
    stage, frames, labels = make_stage(monkeypatch)
    game, _ = make_game(start=False)
    stage.render(game.view(0), 0, game.revision)
    game.advance(0)
    game.advance(0)
    stage.render(game.view(1), 1, game.revision)
    assert labels[stage.HEADER] == "CHOOSING A CATEGORY" and labels[stage.INFO] == "PLAYER 0 IS PICKING A CATEGORY"
    pick(game)
    act(game, "seat1", 2, choice="1")
    stage.render(game.view(2), 2, game.revision)
    assert labels[stage.HEADER] == "ANIME WITH PIRATES"
    assert labels[stage.INFO] == "PLACE YOUR BETS · 1/3 IN"
    game.advance(2.5)
    for moment in (2.5, 2.6, 3.5, 3.9):         # 3, then 2 (from 3.5)...
        stage.render(game.view(moment), moment, game.revision)
    assert labels[stage.INFO] == "BETS ARE IN · PLAYER 0 STARTS NAMING ON GO"
    count = len(frames)
    stage.render(game.view(4.2), 4.2, game.revision)
    assert len(frames) == count                 # the 2 has settled: no repaint until the 1
    stage.render(game.view(4.5), 4.5, game.revision)
    assert len(frames) == count + 1
    game.advance(3)
    stage.render(game.view(3), 3, game.revision)        # GO
    name(game, "op", 4)
    game.show_typing((game.turn, 1, "black lag", ["Black Lagoon"]))
    stage.render(game.view(4), 4, game.revision)
    for job in list(stage.art.values()):      # the covers are in, so only the board's own changes repaint
        job.result()
    count = len(frames)
    stage.render(game.view(4.1), 4.1, game.revision)
    assert len(frames) == count + 1           # the newest answer pops in
    stage.render(game.view(5), 5, game.revision)
    stage.render(game.view(6), 6, game.revision)
    assert len(frames) == count + 2           # settled: no repaint until something changes
    game.show_typing((game.turn, 1, "black lago", ["Black Lagoon"]))
    stage.render(game.view(6.5), 6.5, game.revision)
    assert len(frames) == count + 3           # what the namer types shows as it's typed
    name(game, "naruto", 7)
    for moment in (7, 7.5, 9, 12):
        stage.render(game.view(moment), moment, game.revision)
    assert labels[stage.INFO] == "WRONG ANSWER · 1 NAMED" and stage.hitboxes
    game.advance(20)
    stage.render(game.view(20), 20, game.revision)
    game.finish(30)
    stage.render(game.view(30), 30, game.revision)
    assert all(frame.size == (1920, 1080) for frame in frames)


def test_the_namer_can_reroll_once_a_round_for_three_new_categories():
    game, _ = make_game()
    old = [category.key for category in game.offers]
    deal = game.view(1, "seat0")["deal"]
    assert game.view(1, "seat0")["can_reroll"] and not game.view(1, "seat1")["can_reroll"]
    assert not act(game, "seat1", choice="reroll")                  # only the namer
    assert act(game, "seat0", 2, choice="reroll", deal=deal)
    new = [category.key for category in game.offers]
    assert len(new) == 3 and not set(new) & set(old)                # all three swapped: the old ones are gone
    assert game.deadline == 20                                      # the clock keeps going
    assert not game.view(2, "seat0")["can_reroll"]
    assert not act(game, "seat0", 2, choice="reroll", deal=game.deal)          # once a round
    assert not act(game, "seat0", 2, choice="0", deal=deal)        # tapped on the old ones: doesn't land
    assert act(game, "seat0", 2, choice="0", deal=game.deal)
    assert game.category.key == new[0]
    game.advance(3)                                                 # nobody bet: the next namer...
    assert game.phase == "pick" and game.view(3, game.namer)["can_reroll"]     # ...gets a re-roll of their own


def test_a_late_reroll_leaves_time_to_choose_and_a_handoff_brings_a_new_one():
    game, _ = make_game()
    assert act(game, "seat0", 15, choice="reroll")                  # 5 seconds left: at least 10 to choose
    assert game.remaining(15) == 10
    request = {"game": game.id, "turn": game.turn, "phase": "pick", "role_revision": 0, "seat": 1}
    assert game.assign_turn(request, 16)
    assert game.view(16, "seat1")["can_reroll"]


def test_rerolls_can_be_turned_off():
    game, _ = make_game(reroll=False)
    view = game.view(1, "seat0")
    assert not view["can_reroll"] and not view["reroll"]
    assert not act(game, "seat0", choice="reroll")
