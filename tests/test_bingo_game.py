import random
from collections import Counter

import pytest

from _app_scripts.queue_round.bingo_board import (
    BROAD_PER_LINE, CELLS, FAMILY_MOST, LINES, MID, OVERLAP, Card, Facts, Pool, Square, complete_lines, facts_of,
    fits, generated, load_squares, make_board, measure, next_call, one_away, parse,
)
from _app_scripts.queue_round.bingo_game import (
    BOARD_SECONDS, FREE, RIGHT, WRONG, Game, Settings, bingos_needed, ordinal,
)
from _app_scripts.queue_round.party_game import START_SECONDS


FAMILIES = [f"Family {index}" for index in range(12)]
SHARE = {"broad": .32, "medium": .14, "specific": .06}


def make_pool(count=240, seed=1, bands=(("broad", 10), ("medium", 16), ("specific", 12))):
    """count anime and a list of squares in each band (fitting about that share of them), over 12 families."""
    rng = random.Random(seed)
    squares, band_of = [], {}
    for band, many in bands:
        for index in range(many):
            number = len(squares)
            key = f"tag:{band}{index}"
            squares.append(Square(key, f"{band.title()} {index}", FAMILIES[number % len(FAMILIES)],
                                  ("seen", "known", "trivia")[number % 3], ((("tag", f"{band}{index}"),),)))
            band_of[key] = band
    cards = []
    for number in range(count):
        keys = frozenset(square.key for square in squares if rng.random() < SHARE[band_of[square.key]])
        cards.append(Card(f"mal:{number}", f"Anime {number}", f"https://example.com/{number}.png", (0, 1, 2, 2)[number % 4],
                          keys, (str(2000 + number % 20), "Manga", "TV"), "Action, Drama", (f"{number}-OP1.webm",),
                          f"{number}-OP1.webm"))
    catalog = measure(squares, [(card.id, card.tier, card.squares) for card in cards])
    return Pool(tuple(cards), catalog)


POOL = make_pool()


def make_game(players=4, start=True, seed=3, pool=None, **settings):
    game = Game(pool or POOL, Settings(**settings), rng=random.Random(seed))
    names = {f"seat{index}": f"Player {index}" for index in range(players)}
    game.synchronize_players(names, 0)
    if start:
        game.advance(0)                 # the host starts: the countdown
        game.advance(START_SECONDS)     # ...over: the board is dealt
    return game, names


def place(game, key, cell, now=None, **fields):
    now = game.clock_start if now is None else now
    event = {"game": game.id, "turn": game.turn, "phase": game.phase, "deal": game.deal, "cell": cell, **fields}
    return game.submit(key, event, now)


def to_call(game):
    """From the board, or a reveal, to the next call."""
    assert game.phase in ("board", "reveal")
    game.advance(game.deadline)
    assert game.phase == "call"


def a_wrong_cell(game):
    fit = set(game.fits(game.call))
    return next(cell for cell in range(CELLS) if cell != MID and cell not in fit)


# ── the list ─────────────────────────────────────────────────────────────
def test_the_bundled_list_reads_and_is_wide():
    squares = load_squares(2026)
    assert len(squares) >= 250
    assert len({square.family for square in squares}) >= 12
    assert len({square.key for square in squares}) == len(squares)
    texts = {square.text for square in squares}
    assert not any("{" in text for text in texts)


def test_a_line_fills_in_this_year_and_last():
    squares = parse("[When it aired]\nAired in {year} | year: this | seen\nAired in {last year} | year: last | seen", 2026)
    assert [square.text for square in squares] == ["Aired in 2026", "Aired in 2025"]
    assert fits(squares[0], Facts(year=2026)) and not fits(squares[0], Facts(year=2025))
    assert fits(squares[1], Facts(year=2025))


@pytest.mark.parametrize("line", ["Words | tag: | seen", "Words | colour: red | seen", "Words | tag: x | easy",
                                  "Words | episodes: lots | seen", "Words | year: next | seen", "Just words"])
def test_a_line_it_cant_read_says_which(line):
    with pytest.raises(ValueError, match="line 2"):
        parse("[Family]\n" + line, 2026)


def test_rules_check_each_kind_of_fact():
    def square(rule):
        return parse(f"[F]\nX | {rule} | seen", 2026)[0]

    facts = Facts(frozenset({("tag", "vampire"), ("source", "manga"), ("studio", "madhouse")}), 2012, 8.4, 150, 24, 3)
    assert fits(square("tag: vampire; theme: vampire"), facts)
    assert fits(square("source: manga & studio: madhouse"), facts)
    assert not fits(square("source: manga & studio: bones"), facts)
    assert fits(square("episodes: 24-"), facts) and not fits(square("episodes: 10-13"), facts)
    assert fits(square("openings: 3+"), facts) and not fits(square("openings: 4+"), facts)
    assert fits(square("score: 8.0+"), facts) and not fits(square("score: 7.0-"), facts)
    assert fits(square("popular: 200"), facts) and not fits(square("popular: 100"), facts)
    assert fits(square("years: 2010-2014"), facts) and not fits(square("years: -2009"), facts)
    assert not fits(square("score: 7.0-"), Facts())         # no score isn't a low one


def test_only_strong_tags_count_like_bidding_war():
    anilist = {"genres": ["Drama"], "tags": [{"name": "Vampire", "rank": 80}, {"name": "Time Skip", "rank": 90,
                                                                                  "spoiler": True},
                                             {"name": "Tragedy", "rank": 59}]}
    data = {"genres": ["Action"], "themes": ["Gore"], "studios": ["Madhouse"], "source": "Manga", "type": "TV",
            "score": "8.1", "popularity": "1,204", "episodes": 26,
            "songs": [{"type": "OP", "artist": ["LiSA"]}, {"type": "OP", "artist": ["LiSA"]}, {"type": "ED", "artist": ["Aimer"]}]}
    facts = facts_of(data, anilist, 2019)
    assert {("tag", "vampire"), ("genre", "drama"), ("genre", "action"), ("theme", "gore"), ("studio", "madhouse"),
            ("source", "manga"), ("type", "tv"), ("artist", "lisa"), ("artist", "aimer")} <= facts.clear
    assert ("tag", "time skip") not in facts.clear and ("tag", "tragedy") not in facts.clear
    assert (facts.openings, facts.popularity, facts.score, facts.episodes, facts.year) == (2, 1204, 8.1, 26, 2019)


def test_studios_and_artists_with_enough_anime_get_squares():
    many = [Facts(frozenset({("studio", "madhouse")})) for _ in range(8)] + [Facts(frozenset({("studio", "bones")}))]
    squares = generated(many, {("studio", "madhouse"): "Madhouse"})
    assert [(square.text, square.family) for square in squares] == [("Animated by Madhouse", "Studio")]


# ── a board ──────────────────────────────────────────────────────────────
def test_squares_too_broad_or_with_too_few_anime_are_left_out():
    squares = [Square("tag:all", "All", "F", "seen", ((("tag", "all"),),)),
               Square("tag:few", "Few", "F", "seen", ((("tag", "few"),),))]
    cards = [(f"mal:{index}", 2, {"tag:all"} | ({"tag:few"} if index < 4 else set())) for index in range(40)]
    assert measure(squares, cards).squares == {}


def test_a_board_follows_the_rules():
    catalog = POOL.catalog
    for seed in range(15):
        layout = make_board(catalog, random.Random(seed))
        assert layout is not None and len(layout) == CELLS and layout[MID] is None
        keys = [key for key in layout if key is not None]
        assert len(set(keys)) == 24
        bands = Counter(catalog.band[key] for key in keys)
        assert bands["broad"] == 6 and bands["medium"] == 10 and bands["specific"] + bands["rare"] == 8
        assert bands["rare"] <= 2
        assert max(Counter(catalog.squares[key].family for key in keys).values()) <= FAMILY_MOST
        for line in LINES:
            assert sum(layout[cell] is not None and catalog.band[layout[cell]] == "broad" for cell in line) <= BROAD_PER_LINE
        for index, one in enumerate(keys):
            for other in keys[index + 1:]:
                shared = len(catalog.fit[one] & catalog.fit[other])
                assert shared < OVERLAP * min(len(catalog.fit[one]), len(catalog.fit[other]))


def test_squares_shown_least_go_on_first():
    catalog = POOL.catalog
    first = make_board(catalog, random.Random(1))
    uses = Counter(key for key in first if key)
    second = make_board(catalog, random.Random(2), uses)
    medium = [key for key in catalog.band if catalog.band[key] == "medium"]
    fresh = {key for key in medium if not uses[key]}
    assert 5 <= len(fresh) < 10
    assert fresh <= set(second)         # the medium squares the first board left off all go on the next


def test_a_playlist_that_cant_fill_a_board_gets_none():
    pool = make_pool(bands=(("broad", 4), ("medium", 16), ("specific", 12)))
    assert make_board(pool.catalog, random.Random(1)) is None


def test_lines_and_one_away():
    assert complete_lines({0, 1, 2, 3, 4}) == [0]
    assert complete_lines({0, 6, 12, 18, 24}) == [len(LINES) - 2]
    assert one_away({0, 6, 12, 18}) == [len(LINES) - 2]
    assert one_away({0, 1}) == []


def test_a_call_fits_the_board_and_is_never_called_twice():
    cards = {card.id: card for card in POOL.cards}
    layout = make_board(POOL.catalog, random.Random(4))
    rng, used = random.Random(5), set()
    on_board = set(layout) - {None}
    for _ in range(60):
        card = next_call(cards, layout, used, set(range(CELLS)), rng)
        assert card not in used and cards[card].squares & on_board
        used.add(card)


# ── a round ──────────────────────────────────────────────────────────────
def test_bingos_needed_and_places():
    assert [bingos_needed(players) for players in (2, 3, 4, 5, 6, 12)] == [1, 1, 2, 2, 3, 3]
    assert [ordinal(place) for place in (1, 2, 3, 4, 11, 12, 21, 22)] == \
        ["1ST", "2ND", "3RD", "4TH", "11TH", "12TH", "21ST", "22ND"]


def test_a_round_opens_on_a_new_board_then_the_first_call():
    game, _names = make_game()
    assert game.phase == "board" and game.deadline - game.clock_start == pytest.approx(BOARD_SECONDS)
    assert game.layout[MID] is None and game.upcoming
    upcoming = game.upcoming
    to_call(game)
    assert game.call == upcoming and game.calls == 1 and game.fits(game.call)
    assert game.timer_duration == 30


def test_a_right_pick_fills_its_square_and_a_wrong_one_doesnt():
    game, _names = make_game(players=4)
    to_call(game)
    right = game.fits(game.call)[0]
    wrong = a_wrong_cell(game)
    assert place(game, "seat0", right)
    assert place(game, "seat1", wrong)
    assert place(game, "seat2", MID)
    assert not place(game, "seat3", None)
    game.advance(game.deadline)
    assert game.phase == "reveal"
    assert game.outcomes == {"seat0": (right, RIGHT), "seat1": (wrong, WRONG), "seat2": (MID, FREE),
                             "seat3": (None, None)}
    assert game.filled == {"seat0": {right}, "seat1": set(), "seat2": {MID}, "seat3": set()}


def test_a_pick_can_move_until_times_up_and_a_filled_square_cant_take_another():
    game, _names = make_game(players=2)
    to_call(game)
    right = game.fits(game.call)[0]
    assert place(game, "seat0", a_wrong_cell(game))
    assert place(game, "seat0", right)           # moved
    assert game.picks["seat0"] == right
    game.advance(game.deadline)
    to_call(game)
    assert not place(game, "seat0", right)       # already filled
    assert not game.submit("seat0", {"game": game.id, "turn": game.turn, "phase": "call", "deal": game.deal},
                           game.clock_start)
    assert not place(game, "seat0", 25) and not place(game, "seat0", "3")
    assert not place(game, "seat0", MID, deal=game.deal - 1)    # tapped on the last call
    assert not place(game, "seat0", MID, now=game.deadline)     # time's up
    assert place(game, "seat0", MID)


def test_the_clock_is_cut_once_everyone_has_decided():
    game, _names = make_game(players=3)
    to_call(game)
    start = game.clock_start
    assert place(game, "seat0", MID, now=start + 1)
    assert place(game, "seat1", MID, now=start + 1)
    assert game.deadline - start == pytest.approx(game.settings.place)
    assert place(game, "seat2", MID, now=start + 2)
    assert game.deadline == pytest.approx(start + 2 + 3)


def set_up_bingo(game, key):
    """Fill all of a line but a square the call fits, for key."""
    cell = next(cell for cell in game.fits(game.call) if cell != MID)
    line = next(line for line in LINES if cell in line)
    game.filled[key] = set(line) - {cell}
    return cell


def test_bingo_ends_the_round_at_two_or_three_players():
    game, _names = make_game(players=3)
    to_call(game)
    cell = set_up_bingo(game, "seat1")
    assert place(game, "seat1", cell)
    game.advance(game.deadline)
    assert game.new_bingos == ["seat1"] and game.bingo_at == {"seat1": 1}
    assert game.upcoming is None            # the round's over: nothing more to call
    game.advance(game.deadline)
    assert game.phase == "results"
    assert game.results["seat1"] == {"place": 1, "points": 8, "bingo": True, "filled": 5}


def test_players_with_bingo_sit_out_until_enough_have_it():
    game, _names = make_game(players=4)
    to_call(game)
    cell = set_up_bingo(game, "seat0")
    assert place(game, "seat0", cell)
    game.advance(game.deadline)
    to_call(game)                           # one of two bingos: the round goes on
    assert not place(game, "seat0", MID)
    assert game.phase_status() == ({"Player 1", "Player 2", "Player 3"}, set())
    for key in ("seat1", "seat2", "seat3"):
        assert place(game, key, MID)
    assert game.phase_status()[1] == {"Player 1", "Player 2", "Player 3"}


def test_places_score_differently():
    game, _names = make_game(players=6)
    to_call(game)
    game.filled.update({f"seat{i}": set(range(6 - i)) for i in range(6)})
    game._end_round(game.clock_start)
    assert [game.results[f"seat{i}"]["place"] for i in range(6)] == [1, 2, 3, 4, 5, 6]
    assert [game.results[f"seat{i}"]["points"] for i in range(6)] == [8, 6, 5, 3, 2, 0]


def test_places_and_points_rank_bingos_then_squares_filled():
    game, _names = make_game(players=5)
    to_call(game)
    first = set_up_bingo(game, "seat0")
    assert place(game, "seat0", first)
    game.filled.update({"seat1": {0, 1}, "seat2": {0, 1}, "seat3": {0}, "seat4": set()})
    game.advance(game.deadline)
    to_call(game)
    second = set_up_bingo(game, "seat4")
    assert place(game, "seat4", second)
    game.advance(game.deadline)
    game.advance(game.deadline)
    assert game.phase == "results"
    places = {key: result["place"] for key, result in game.results.items()}
    assert places == {"seat0": 1, "seat4": 2, "seat1": 3, "seat2": 3, "seat3": 5}
    points = {key: result["points"] for key, result in game.results.items()}
    assert points == {"seat0": 8, "seat4": 6, "seat1": 3, "seat2": 3, "seat3": 0}
    game.advance(game.deadline)
    assert game.phase == "recap"
    assert {seat.name: seat.score for seat in game.seats.values()} == \
        {"Player 0": 8, "Player 4": 6, "Player 1": 3, "Player 2": 3, "Player 3": 0}


def test_the_call_limit_ends_a_round():
    game, _names = make_game(players=2, calls=10)
    to_call(game)
    while game.phase != "results":
        game.advance(game.deadline)
    assert game.calls == 10
    assert all(result["place"] == 1 for result in game.results.values())    # nothing filled: a tie


def test_a_game_of_rounds_ends_after_the_last_ones_standings():
    game, _names = make_game(players=2, rounds=2, calls=10)
    boards = []
    while game.phase != "finished":
        if game.phase == "board":
            boards.append(tuple(game.layout))
        game.advance(game.deadline)
    assert len(boards) == 2 and boards[0] != boards[1]


def test_a_round_ended_by_the_host_before_its_results_pays_nothing():
    game, _names = make_game(players=3)
    to_call(game)
    cell = set_up_bingo(game, "seat1")
    assert place(game, "seat1", cell)
    game.advance(game.deadline)
    game.finish(game.clock_start)
    assert all(seat.score == 0 for seat in game.seats.values())


def test_results_count_when_the_host_ends_the_game_then():
    game, _names = make_game(players=3)
    to_call(game)
    assert place(game, "seat1", set_up_bingo(game, "seat1"))
    game.advance(game.deadline)
    game.advance(game.deadline)
    assert game.phase == "results"
    game.finish(game.clock_start)
    assert game.seats["seat1"].score == 8


def test_a_player_who_arrives_mid_round_plays_from_the_next():
    game, names = make_game(players=2)
    to_call(game)
    game.synchronize_players({**names, "late": "Late"}, game.clock_start)
    assert "late" not in game.players
    assert not place(game, "late", MID)
    view = game.view(game.clock_start, "late")
    assert view["watching"] and view["own"] is None


# ── what everyone sees ────────────────────────────────────────────────────
def test_the_screen_sees_whos_deciding_and_the_next_cover_players_dont():
    game, _names = make_game(players=3)
    to_call(game)
    assert place(game, "seat0", MID)
    screen = game.view(game.clock_start)
    assert screen["upcoming"] and screen["lines"]
    assert [row.get("deciding") for row in screen["players"]] == [False, True, True]
    assert [row["placed"] for row in screen["players"]] == [True, False, False]
    player = game.view(game.clock_start, "seat0")
    assert player["upcoming"] is None and "deciding" not in player["players"][1]
    assert player["own"]["pick"] == MID and player["own"]["can_place"] and player["own"]["wild"]
    assert player["facts"] == [] and player["fits"] == []       # nothing about the call until the reveal
    assert len(player["board"]) == CELLS and player["board"][MID] is None


def test_the_reveal_shows_the_facts_what_fit_and_each_pick():
    game, _names = make_game(players=2)
    to_call(game)
    right = game.fits(game.call)[0]
    assert place(game, "seat0", right)
    game.advance(game.deadline)
    view = game.view(game.clock_start, "seat1")
    assert view["fits"] == game.fits(game.call) and view["facts"]
    assert view["players"][0]["result"] == [right, RIGHT] and view["players"][1]["result"] == [None, None]
    assert view["playing"] == game.call


def test_each_reveal_is_logged_for_judging_the_squares():
    game, _names = make_game(players=2)
    to_call(game)
    right = game.fits(game.call)[0]
    assert place(game, "seat0", right)
    game.advance(game.deadline)
    record = game.turn_record()
    assert record["anime"] == POOL.cards[int(game.call[4:])].title
    assert record["players"][0]["square"] == game.square_text(right) and record["players"][0]["outcome"] == RIGHT
    assert record["players"][1]["outcome"] == "skipped"
    assert set(record["players"][1]["open_fits"]) == {game.square_text(cell) for cell in game.fits(game.call)}


# ── the screen ────────────────────────────────────────────────────────────
def test_stamps_keep_off_the_rows_they_are_about():
    from _app_scripts.queue_round.bingo_stage import stamp_row

    for row in range(5):
        centre = stamp_row(set(), {row})
        assert all(abs(other + .5 - centre) >= .75 for other in {row})
        near = row + .5
        assert abs(stamp_row(set(range(20)), {row}, near=near) - near) == 1
    assert stamp_row(set(range(5, 25)), {4}) == pytest.approx(.5)       # the empty top row


def test_the_reveal_shows_matching_squares_and_the_anime_info():
    from _app_scripts.queue_round.bingo import Session
    from _app_scripts.queue_round.bingo_game import RESULT_AT
    from _app_scripts.queue_round.bingo_stage import header_text, info_text

    game, _names = make_game(players=4)
    to_call(game)
    session = Session.__new__(Session)
    assert session._info_card({**game.view(game.clock_start), "scene_elapsed": RESULT_AT}) is None
    right = game.fits(game.call)[0]
    place(game, "seat0", right)
    place(game, "seat1", a_wrong_cell(game))
    game.advance(game.deadline)
    view = game.view(game.clock_start)
    assert game.timer_duration == 8
    fits = len(view["fits"])
    assert header_text(view, 1) == f"IT FITS {fits} SQUARE{'S' if fits > 1 else ''}"
    assert info_text(view) is None
    assert session._info_card({**view, "scene_elapsed": RESULT_AT - .1}) is None
    assert session._info_card({**view, "scene_elapsed": RESULT_AT}) == game.call


def test_the_player_page_waits_for_separate_pick_and_bingo_reveals():
    from _app_scripts.queue_round.bingo_game import BINGO_AT, RESULT_AT

    game, _names = make_game(players=4)
    to_call(game)
    assert place(game, "seat0", set_up_bingo(game, "seat0"))
    game.advance(game.deadline)
    start = game.clock_start
    assert game.view(start, "seat0")["reveal_timing"] == {"result_in": RESULT_AT, "bingo_in": BINGO_AT}
    between = game.view(start + 1.5, "seat0")["reveal_timing"]
    assert between == {"result_in": 0.0, "bingo_in": BINGO_AT - 1.5}
    game.pause(start + 1.5)
    assert game.view(start + 4, "seat0")["reveal_timing"] == between
    game.pause(start + 5)
    assert game.view(start + 6.1, "seat0")["reveal_timing"] == {"result_in": 0.0, "bingo_in": 0.0}


def test_v1_defaults_migrate_and_custom_bingo_timers_survive(monkeypatch):
    from _app_scripts.queue_round import bingo

    monkeypatch.setattr(bingo.MODE, "settings", Settings())
    bingo.load_settings({"version": 1, "place": 15, "reveal": 6})
    assert (bingo.MODE.settings.place, bingo.MODE.settings.reveal) == (30, 8)
    bingo.load_settings({"version": 1, "place": 45, "reveal": 12})
    assert (bingo.MODE.settings.place, bingo.MODE.settings.reveal) == (45, 12)
    bingo.load_settings({"version": 2, "place": 15, "reveal": 6})
    assert (bingo.MODE.settings.place, bingo.MODE.settings.reveal) == (15, 6)


def test_a_round_plays_out_on_the_screen_with_its_sounds(monkeypatch):
    from test_party_sounds import make_board, names, pump
    from _app_scripts.queue_round.bingo_stage import Stage

    game, _names = make_game(players=3)
    stage, played, clock = make_board(monkeypatch, Stage)
    now = pump(stage, clock, game, game.clock_start, 1)
    assert names(played) == ["hint"]
    now = pump(stage, clock, game, now, BOARD_SECONDS, until=lambda game: game.phase == "call")
    assert game.phase == "call"
    now = pump(stage, clock, game, now, .2)
    cell = set_up_bingo(game, "seat0")
    assert place(game, "seat0", cell, now=now)
    assert place(game, "seat1", a_wrong_cell(game), now=now)
    now = pump(stage, clock, game, now, 30, until=lambda game: game.phase == "reveal")
    now = pump(stage, clock, game, now, 4)
    assert names(played)[1:] == ["card_up", "tick_3", "tick_2", "tick_1", "hint", "stamp", "win"]
    now = pump(stage, clock, game, now, 30, until=lambda game: game.phase == "results")
    pump(stage, clock, game, now, 1)
    assert names(played)[-1] == "tada"
