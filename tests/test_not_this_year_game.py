import random
from collections import Counter

import pytest

from _app_scripts.queue_round.not_this_year_deck import (
    LOWEST, SET_ASIDE, YEARS, Card, Pool, cards_total, clean_title, cost, deal, newest_year, quotas, runs,
)
from _app_scripts.queue_round.not_this_year_game import (
    AWAY_SECONDS, DEAL_SECONDS, FIRST_TURN_EXTRA, Game, Settings, chips_for, count_seconds,
)
from _app_scripts.queue_round.party_game import START_SECONDS, place_points


FIRST = 1994


def make_cards(per_year=4, first=FIRST, shared=()):
    """per_year anime for each year of the window: tiers 0, 1, 2, 2..., each its own franchise unless the year is
    in shared, where they all share one."""
    cards = []
    for year in range(first, first + YEARS):
        for index in range(per_year):
            card_id = f"mal:{year}{index}"
            franchise = f"series:{year}" if year in shared else f"series:{year}-{index}"
            cards.append(Card(card_id, f"Anime {year} {index}", f"https://example.com/{card_id}.png", year,
                              frozenset({card_id, franchise}), (f"{card_id}-OP1.webm",), f"{card_id}-OP1.webm",
                              tier=min(index, 2)))
    return cards


def make_game(players=4, start=True, seed=3, cards=None, past=None, **settings):
    pool = Pool(tuple(cards or make_cards()), FIRST)
    game = Game(pool, Settings(**settings), rng=random.Random(seed), past=past)
    names = {f"seat{i}": f"Player {i}" for i in range(players)}
    game.synchronize_players(names, 0)
    if start:
        game.advance(0)                 # the host starts: the countdown
        game.advance(START_SECONDS)     # ...over: the deck is dealt
    return game, names


def act(game, key, choice, now=None, **fields):
    now = game.clock_start if now is None else now
    event = {"game": game.id, "turn": game.turn, "phase": game.phase, "deal": game.deal, "choice": choice, **fields}
    return game.submit(key, event, now)


def up(game):
    """Past the deal or a take: the next anime goes up."""
    assert game.phase in ("deal", "reveal")
    game.advance(game.deadline)
    return game.phase


def play_deck(game, choose=lambda game, key: "take"):
    """Every anime of the deck played by choose(game, player) until the count."""
    if game.phase == "deal":
        up(game)
    while game.phase in ("turn", "reveal"):
        if game.phase == "reveal":
            up(game)
            continue
        key = game._player()
        assert act(game, key, choose(game, key))
    return game.phase


# ── the deck ──────────────────────────────────────────────────────────────
def test_costs_and_runs_follow_no_thanks_with_years_for_numbers():
    assert cost(FIRST, FIRST) == LOWEST and cost(FIRST + YEARS - 1, FIRST) == 35
    assert runs([2011, 2009, 2010, 2014]) == [[2009, 2010, 2011], [2014]]
    assert cards_total([2009, 2010, 2011, 2014], 2000) == cost(2009, 2000) + cost(2014, 2000) == 12 + 17


@pytest.mark.parametrize("title, clean", [("Hunter x Hunter (2011)", "Hunter x Hunter"),
                                          ("Fruits Basket [2019]", "Fruits Basket"),
                                          ("Steins;Gate", "Steins;Gate"),
                                          ("Mobile Suit Gundam 0080", "Mobile Suit Gundam 0080"),
                                          ("Space Battleship Yamato 2199", "Space Battleship Yamato 2199"),
                                          ("Ghost in the Shell 2045", None),
                                          ("(2011)", None)])
def test_a_title_loses_its_bracketed_year_and_one_still_naming_a_year_is_never_dealt(title, clean):
    assert clean_title(title) == clean


def test_the_window_ends_at_the_newest_year_with_enough_anime_and_never_in_the_future():
    assert newest_year([2024, 2024, 2025, 2027, 2027], 2026) == 2024     # one 2025 isn't enough; 2027 is ahead
    assert newest_year([2010], 2026) == 2010                             # ...unless that's all there is
    assert newest_year([], 2026) is None


def test_the_pool_counts_the_window_years_it_can_deal():
    cards = make_cards()
    assert len(Pool(tuple(cards), FIRST)) == YEARS
    assert len(Pool(tuple(card for card in cards if card.year != FIRST + 5), FIRST)) == YEARS - 1


def test_a_deck_has_one_anime_a_year_in_bidding_wars_popularity_mix():
    assert quotas() == [8, 7, 18]
    cards = make_cards()
    tier = {card.id: card.tier for card in cards}
    for seed in range(20):
        chosen = deal(cards, FIRST, random.Random(seed))
        assert sorted(chosen) == list(range(FIRST, FIRST + YEARS))
        assert Counter(tier[card_id] for card_id in chosen.values()) == {0: 8, 1: 7, 2: 18}


def test_thin_years_are_dealt_first_so_the_mix_still_comes_out_right():
    """Ten years have only deeper cuts: the others make up the well known and middling ones."""
    thin = set(range(FIRST, FIRST + 10))
    cards = [card for card in make_cards() if card.year not in thin or card.tier == 2]
    tier = {card.id: card.tier for card in cards}
    for seed in range(20):
        chosen = deal(cards, FIRST, random.Random(seed))
        assert Counter(tier[card_id] for card_id in chosen.values()) == {0: 8, 1: 7, 2: 18}


def test_a_deck_deals_one_anime_per_franchise_where_it_can():
    cards = make_cards()
    sequel = Card("mal:sequel", "Anime Sequel", "", FIRST + 1, frozenset({"mal:sequel", f"series:{FIRST}-0"}), tier=0)
    others = [card for card in cards if card.year != FIRST + 1 or card.tier != 0]
    for seed in range(20):
        chosen = deal(others + [sequel], FIRST, random.Random(seed))
        if chosen[FIRST] == f"mal:{FIRST}0":
            assert chosen[FIRST + 1] != "mal:sequel"
    lonely = make_cards(per_year=1, shared={FIRST, FIRST + 1})     # all one franchise: it still deals
    lonely = [Card(card.id, card.title, "", card.year, frozenset({"series:same"}) if card.year < FIRST + 2
                   else card.franchises) for card in lonely]
    assert len(deal(lonely, FIRST, random.Random(1))) == YEARS


def test_the_freshest_anime_are_dealt_first():
    cards = make_cards(per_year=4)
    ages = {card.id: 1 for card in cards if card.id.endswith(("2",))}      # shown in the last game
    for seed in range(10):
        chosen = deal(cards, FIRST, random.Random(seed), ages)
        deep = [card_id for card_id in chosen.values() if card_id[-1] in "23"]
        assert all(card_id.endswith("3") for card_id in deep)


def test_the_next_deck_of_a_game_prefers_anime_this_game_hasnt_shown():
    game, _ = make_game(cards=make_cards(per_year=6))
    first = set(game.out) | set(game.deck)
    play_deck(game)
    game.advance(game.deadline)     # the count: points
    game.advance(game.deadline)     # the standings: the next deck
    assert game.phase == "deal" and game.deck_index == 2
    second = set(game.out) | set(game.deck)
    assert len(first & second) <= 3     # only the middling years with nothing else left (6 per year: 4 deep cuts)


# ── dealing a deck ────────────────────────────────────────────────────────
def test_chips_follow_no_thanks_for_the_number_of_players():
    assert [chips_for(n) for n in range(3, 11)] == [11, 11, 11, 9, 7, 6, 5, 5]


def test_a_deck_sets_nine_aside_and_turns_up_the_other_24_one_at_a_time():
    game, names = make_game(players=5)
    assert game.phase == "deal" and game.deadline == START_SECONDS + DEAL_SECONDS
    assert len(game.out) == SET_ASIDE and len(game.deck) == YEARS - SET_ASIDE
    years = sorted(game.cards[card_id].year for card_id in game.out + game.deck)
    assert years == list(range(FIRST, FIRST + YEARS))
    assert game.chips == {key: 11 for key in names}
    assert up(game) == "turn" and game.current and len(game.deck) == 23 and game.turn == 1
    assert game.used_keys == [game.current]


def test_the_first_player_is_random_then_the_next_deck_starts_with_the_next_seat():
    starters = set()
    for seed in range(12):
        game, _ = make_game(players=4, seed=seed)
        starters.add(game.starter)
    assert len(starters) >= 3
    game, _ = make_game(players=4, seed=1)
    starter = game.starter
    play_deck(game)
    game.advance(game.deadline)
    game.advance(game.deadline)
    assert game.starter == (starter + 1) % 4 and game.seat == game.starter


def test_a_deck_needs_three_players():
    game, _ = make_game(players=2)
    assert game.phase == "lobby"


# ── turns ─────────────────────────────────────────────────────────────────
def test_a_pass_pays_a_chip_onto_the_anime_and_moves_it_on():
    game, _ = make_game(players=3)
    up(game)
    first = game._player()
    card = game.current
    assert act(game, first, "pass")
    assert game.chips[first] == 10 and game.pile == 1 and game.passes == 1
    assert game.phase == "turn" and game.current == card and game._player() != first
    assert game.last == {"kind": "pass", "player": first, "pile": 1, "auto": False}


def test_a_take_gets_the_anime_and_its_chips_and_shows_its_year():
    game, _ = make_game(players=3, reveal=5)
    up(game)
    first = game._player()
    assert act(game, first, "pass")
    second = game._player()
    card = game.current
    now = game.clock_start + 1
    assert act(game, second, "take", now)
    assert game.phase == "reveal" and game.deadline == now + 5
    assert game.chips[second] == 12 and game.taken[second] == [card]
    assert game.last["kind"] == "take" and game.last["chips"] == 1 and game.last["passes"] == 1
    assert game.view(now)["current"]["year"] == game.cards[card].year
    up(game)
    assert game._player() == second     # the taker turns up the next one and goes first on it


def test_only_the_player_whose_turn_it_is_can_act_and_only_once():
    game, _ = make_game(players=3)
    up(game)
    player = game._player()
    other = next(key for key in game.players if key != player)
    assert not act(game, other, "take")
    assert not act(game, player, "maybe")
    stale = {"game": game.id, "turn": game.turn, "phase": "turn", "deal": game.deal, "choice": "pass"}
    assert game.submit(player, stale, game.clock_start)
    assert not game.submit(game._player(), stale, game.clock_start)    # a tap meant for the move before
    assert not game.submit(game._player(), {**stale, "turn": game.turn - 1, "deal": game.deal}, game.clock_start)


def test_no_chips_means_you_have_to_take_it():
    game, _ = make_game(players=3)
    up(game)
    player = game._player()
    game.chips[player] = 0
    assert not act(game, player, "pass")
    view = game.view(game.clock_start + 1, player)
    assert view["my_turn"] and not view["can_pass"]
    assert act(game, player, "take")


def test_times_up_passes_with_a_chip_and_takes_without_one():
    game, _ = make_game(players=3, turn=10)
    up(game)
    player = game._player()
    assert game.deadline == game.clock_start + 10 + FIRST_TURN_EXTRA
    game.tick(game.deadline)
    assert game.last == {"kind": "pass", "player": player, "pile": 1, "auto": True}
    assert game.deadline == game.clock_start + 10
    broke = game._player()
    game.chips[broke] = 0
    game.tick(game.deadline)
    assert game.phase == "reveal" and game.last["kind"] == "take" and game.last["auto"]
    assert game.taken[broke] == [game.last["card"]]
    assert not act(game, broke, "take", game.deadline)


def test_each_new_card_gets_five_extra_seconds_and_keeps_them_after_a_settings_change():
    game, _ = make_game(players=3, turn=10)
    up(game)
    assert game.timer_duration == 15
    assert game.change_settings(game.clock_start + 1, turn=12)
    assert game.timer_duration == 17
    assert act(game, game._player(), "pass")
    assert game.timer_duration == 12
    assert act(game, game._player(), "take")
    up(game)
    assert game.timer_duration == 17


def test_an_away_players_turn_plays_itself_after_a_short_beat():
    game, names = make_game(players=3)
    up(game)
    player = game._player()
    now = game.clock_start + 2
    game.synchronize_players({key: name for key, name in names.items() if key != player}, now)
    assert game.deadline == pytest.approx(now + AWAY_SECONDS)
    game.tick(game.deadline)
    assert game.last["kind"] == "pass" and game.last["auto"] and game._player() != player
    # ...and the next time it comes round to them, it plays itself at once
    while game._player() != player:
        assert act(game, game._player(), "pass")
    assert game.deadline == pytest.approx(game.clock_start + AWAY_SECONDS)


def test_the_host_can_add_time_to_a_turn_but_not_with_a_stale_tap():
    game, _ = make_game(players=3)
    up(game)
    event = {"game": game.id, "turn": game.turn, "phase": "turn", "deal": game.deal}
    deadline = game.deadline
    assert game.extend(event, game.clock_start + 1) and game.deadline > deadline
    assert act(game, game._player(), "pass")
    assert not game.extend(event, game.clock_start + 1)


def test_newcomers_watch_the_deck_and_play_from_the_next():
    game, names = make_game(players=3)
    up(game)
    game.synchronize_players({**names, "late": "Late"}, game.clock_start + 1)
    assert "late" not in game.players
    view = game.view(game.clock_start + 1, "late")
    assert view["watching"] and view["own"] is None and not view["my_turn"]
    assert "late" not in [key for key, _seat in game._ranked()]
    play_deck(game)
    game.advance(game.deadline)
    game.advance(game.deadline)
    assert "late" in game.players and game.chips["late"] == 11


# ── the count ─────────────────────────────────────────────────────────────
def test_the_count_scores_runs_by_their_oldest_minus_chips_and_lowest_wins():
    game, _ = make_game(players=4, points=8)
    keys = list(game.players)
    plan = [(0, FIRST), (0, FIRST + 1), (0, FIRST + 2),         # one run: 3
            (1, FIRST + 10), (1, FIRST + 12),                    # two cards: 13 + 15
            (2, FIRST + 30),                                     # 33
            (3, FIRST + 5)]                                      # 8
    game.deck = [f"mal:{year}2" for _player, year in reversed(plan)]    # the deck in a known order
    game.out = []
    up(game)
    for index, _year in plan:
        game.seat = index           # (the test's shortcut: the planned player's turn)
        assert act(game, keys[index], "take")
        up(game)
    assert game.phase == "count" and game.deadline == game.clock_start + count_seconds(4)
    scores = {key: game.results[key]["score"] for key in keys}
    assert scores == {keys[0]: 3 - 11, keys[1]: 28 - 11, keys[2]: 33 - 11, keys[3]: 8 - 11}
    assert [game.results[key]["place"] for key in keys] == [1, 3, 4, 2]
    assert [game.results[key]["points"] for key in keys] == [8, 3, 0, 5]     # 8, 5, 3, 0 by place
    assert game.order == [keys[2], keys[1], keys[3], keys[0]]                  # highest first, the winner last
    assert sum(game.chips.values()) == 44


@pytest.mark.parametrize("points, chips, places, awards", [
    (8, [10, 9, 9, 8, 7], [1, 2, 2, 4, 5], [8, 5, 5, 2, 0]),
    (4, [10, 9, 9, 8, 7], [1, 2, 2, 4, 5], [4, 2, 2, 1, 0]),
    (8, [10, 9, 8, 7, 7], [1, 2, 3, 4, 4], [8, 6, 4, 1, 1]),
    (8, [8, 8, 8, 8, 8], [1, 1, 1, 1, 1], [4, 4, 4, 4, 4]),
])
def test_ties_average_occupied_places_points_rounding_down(points, chips, places, awards):
    game, _ = make_game(players=5, points=points)
    game.chips = dict(zip(game.players, chips))
    game._count(game.clock_start)
    assert [game.results[key]["place"] for key in game.players] == places
    assert [game.results[key]["points"] for key in game.players] == awards
    game.advance(game.deadline)
    assert [game.seats[key].score for key in game.players] == awards


@pytest.mark.parametrize("top", [8, 4, 12])
@pytest.mark.parametrize("players", range(2, 21))
def test_place_points_repeat_only_when_there_are_more_places_than_points(players, top):
    others = players - 1
    paid = [place_points(players - place, others, top) for place in range(1, players + 1)]
    assert paid[0] == top and paid[-1] == 0
    assert paid == sorted(paid, reverse=True)
    assert len(set(paid)) == min(players, top + 1)                  # as few repeats as the points allow
    assert all(abs(points - top * (players - place) / others) <= .5 for place, points in enumerate(paid, 1))


def test_places_score_differently():
    game, _ = make_game(players=6)
    game.chips = dict(zip(game.players, [11, 10, 9, 8, 7, 6]))
    game._count(game.clock_start)
    assert [game.results[key]["place"] for key in game.players] == [1, 2, 3, 4, 5, 6]
    assert [game.results[key]["points"] for key in game.players] == [8, 6, 5, 3, 2, 0]


def test_points_arrive_after_the_count_and_a_deck_ended_early_pays_nothing():
    game, _ = make_game(players=3)
    play_deck(game)
    assert game.phase == "count" and not any(seat.score for seat in game.seats.values())
    game.advance(game.deadline)
    assert game.phase == "recap" and game.rounds == 1
    assert sum(seat.score for seat in game.seats.values()) == sum(r["points"] for r in game.results.values())

    early, _ = make_game(players=3)
    up(early)
    assert act(early, early._player(), "take")
    early.finish(early.clock_start + 1)
    assert early.phase == "finished" and early.rounds == 0
    assert not any(seat.score for seat in early.seats.values())

    counted, _ = make_game(players=3)
    play_deck(counted)
    counted.finish(counted.clock_start + 1)       # ended during the count: it keeps its points
    assert counted.rounds == 1 and sum(seat.score for seat in counted.seats.values()) > 0


def test_a_deck_limit_ends_the_game_after_the_count():
    game, _ = make_game(players=3, rounds=1)
    play_deck(game)
    assert game.view(game.clock_start, None)["last_turn"]
    game.advance(game.deadline)
    assert game.phase == "finished"


def test_chips_all_come_back_at_the_count():
    game, _ = make_game(players=5)
    rng = random.Random(2)
    play_deck(game, lambda game, key: "pass" if game.chips[key] and rng.random() < .7 else "take")
    assert sum(game.chips.values()) == 55
    assert sum(len(cards) for cards in game.taken.values()) == YEARS - SET_ASIDE


# ── what everyone sees ────────────────────────────────────────────────────
def test_the_year_stays_hidden_until_its_taken_but_the_title_shows_all_along():
    game, _ = make_game(players=3)
    up(game)
    now = game.clock_start + 1
    for key in (None, "seat0"):
        current = game.view(now, key)["current"]
        assert "year" not in current and current["title"] == game.cards[game.current].title
    assert act(game, game._player(), "take")
    assert game.view(game.clock_start)["current"]["year"] == game.cards[game.current].year


def test_the_last_theme_plays_on_through_the_count_and_the_standings():
    game, _ = make_game(players=3)
    play_deck(game)
    last = game.taken[game.last["player"]][-1]
    assert game.view(game.clock_start)["playing"] == last
    game.advance(game.deadline)
    assert game.phase == "recap" and game.view(game.clock_start)["playing"] == last
    game.advance(game.deadline)
    assert game.phase == "deal" and game.view(game.clock_start)["playing"] is None


def test_each_deck_opens_on_who_starts_it():
    game, names = make_game(players=3)
    starter = game._player()
    view = game.view(game.clock_start)
    assert game.phase == "deal" and view["starter"] == names[starter] and view["turn_player"] is None
    assert game.player_view(game.clock_start, starter)["i_start"]
    others = [key for key in names if key != starter]
    assert not any(game.player_view(game.clock_start, key)["i_start"] for key in others)
    up(game)
    assert game._player() == starter and game.view(game.clock_start)["starter"] is None
    play_deck(game)
    game.advance(game.deadline)
    game.advance(game.deadline)
    assert game.phase == "deal" and game.view(game.clock_start)["starter"] == names[others[0]]


def test_a_players_view_carries_years_only_and_the_screen_the_covers():
    game, _ = make_game(players=6)
    rng = random.Random(4)
    if game.phase == "deal":
        up(game)
    for _ in range(12):
        while game.phase == "reveal":
            up(game)
        key = game._player()
        assert act(game, key, "pass" if rng.random() < .5 and game.chips[key] else "take")
    while game.phase == "reveal":
        up(game)
    now = game.clock_start + 1
    screen, player = game.view(now), game.view(now, "seat0")
    assert screen["upcoming"] and player["upcoming"] is None
    assert all("cards" in row for row in screen["players"])
    assert all("cards" not in row for row in player["players"])
    assert player["own"]["chips"] == game.chips["seat0"]
    other = game.view(now, "seat1")
    assert "chips" not in str(other["players"])        # other players' chips are secret until the count
    import json
    assert len(json.dumps(player)) < 4000


def test_the_count_shows_the_set_aside_years_and_everyones_result():
    game, _ = make_game(players=3)
    assert game.view(0)["out"] == []
    play_deck(game)
    now = game.clock_start
    screen, player = game.view(now), game.view(now, "seat0")
    assert len(screen["out"]) == SET_ASIDE and screen["out"][0]["cover"]
    assert player["out"] == sorted(game.cards[card_id].year for card_id in game.out)
    assert all("result" in row for row in player["players"])
    assert player["standings"]
    assert screen["playing"] == game.taken[game.last["player"]][-1]    # the last theme carries on under the count


def test_a_take_names_the_run_it_joined():
    game, _ = make_game(players=3)
    up(game)
    a, b = game.players[game.seat], game.players[(game.seat + 1) % 3]
    year = game.cards[game.current].year
    game.taken[b] = [card.id for card in game.pool.cards if card.year == year + 1][:1]
    game.taken[a] = [card.id for card in game.pool.cards if card.year == year - 1][:1]
    assert act(game, a, "take")
    last = game.view(game.clock_start)["last"]
    assert last["run"] == [year - 1, year] and last["joined"] and last["cost"] == cost(year - 1, FIRST)
    assert last["card"]["year"] == year and "needed" not in last
    assert last["cost_change"] == 0


@pytest.mark.parametrize("neighbours, change", [([], 13), ([-1], 0), ([1], -1), ([-1, 1], -14)])
def test_a_take_reports_the_change_in_collection_cost(neighbours, change):
    game, _ = make_game(players=3)
    year = FIRST + 10
    game.deck = [f"mal:{year}2"]
    up(game)
    player = game._player()
    game.taken[player] = [f"mal:{year + offset}2" for offset in neighbours]
    assert act(game, player, "take")
    assert game.view(game.clock_start)["last"]["cost_change"] == change


def test_the_session_log_records_each_take_and_each_deck():
    game, _ = make_game(players=3)
    up(game)
    assert game.turn_record() is None
    player = game._player()
    assert act(game, player, "take")
    record = game.turn_record()
    assert record["taker"] == game.seats[player].name and record["year"] == game.cards[game.last["card"]].year
    assert record["deck"] == 1 and not record["timed_out"]
    up(game)
    play_deck(game)
    deck = game.deck_record()
    assert len(deck["set_aside"]) == SET_ASIDE and len(deck["players"]) == 3
    assert deck["players"][-1]["place"] == 1


def test_a_take_tells_the_player_page_when_the_screen_lands_its_year():
    """The page holds the year back until the screen's odometer lands it, and knows whether the take was yours."""
    from _app_scripts.queue_round.not_this_year_game import YEAR_AT

    game, _ = make_game(players=3)
    up(game)
    taker = game._player()
    other = next(key for key in game.players if key != taker)
    assert game.view(game.clock_start, taker)["year_in"] == 0     # (only on a take)
    assert act(game, taker, "take")
    start = game.clock_start
    assert game.view(start, taker)["year_in"] == YEAR_AT
    assert game.view(start + 1, taker)["year_in"] == pytest.approx(YEAR_AT - 1)
    assert game.view(start + 3, taker)["year_in"] == 0
    assert game.view(start, taker)["last"]["yours"] and not game.view(start, other)["last"]["yours"]
    assert not game.view(start)["last"]["yours"]                  # (the screen's view)


# ── Show the years: a way to learn the rules ──────────────────────────────
def to_next_deal(game):
    """From the count through the standings to the next deck's deal."""
    for _ in range(6):
        if game.phase == "deal":
            return
        game.advance(game.deadline if game.deadline is not None else game.clock_start)
    assert game.phase == "deal"


def test_with_the_years_shown_each_anime_shows_its_year_and_cost_and_a_take_needs_no_hold():
    game, _ = make_game(players=3, open_years=True)
    assert game.view(game.clock_start)["open_years"]
    up(game)
    now = game.clock_start + 1
    for key in (None, "seat0"):
        view = game.view(now, key)
        assert view["open_years"] and view["current"]["year"] == game.cards[game.current].year
    taker = game._player()
    assert act(game, taker, "take")
    assert game.view(game.clock_start, taker)["year_in"] == 0       # nothing rolls in on the screen: no wait
    assert play_deck(game) == "count" and game.deck_record()["open_years"]


def test_show_the_years_holds_for_the_deck_and_a_change_starts_with_the_next():
    game, _ = make_game(players=3, open_years=True)
    assert game.change_settings(game.clock_start, open_years=False)    # the host turns it off mid-deck...
    up(game)
    assert "year" in game.view(game.clock_start)["current"]           # ...this deck still shows them
    play_deck(game)
    assert game.view(game.clock_start)["open_years"]                  # (the count is still this deck's)
    game.advance(game.deadline)
    assert not game.view(game.clock_start)["open_years"]              # between decks: the next one's
    to_next_deal(game)
    view = game.view(game.clock_start)
    assert not view["open_years"] and view["years_hidden_now"]        # the deal says the years are hidden now
    up(game)
    assert "year" not in game.view(game.clock_start)["current"]
    assert not game.view(game.clock_start)["years_hidden_now"]


def test_a_deck_with_the_years_hidden_from_the_start_says_nothing_about_it():
    game, _ = make_game(players=3)
    view = game.view(game.clock_start)
    assert game.phase == "deal" and not view["open_years"] and not view["years_hidden_now"]


def make_stage(monkeypatch, size=(1920, 1080)):
    from types import SimpleNamespace
    from PIL import Image
    from _app_scripts.playback import osd_text
    from _app_scripts.queue_round import party_stage
    from _app_scripts.queue_round.not_this_year_stage import Stage
    from mpv_fake import Player as FakeMpv

    labels = {}
    monkeypatch.setattr(osd_text, "set_countdown", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(osd_text, "set_floating_text", lambda name, value, **_kwargs: labels.__setitem__(name, value))
    monkeypatch.setattr(osd_text, "osd_command", lambda *_args: None)
    monkeypatch.setattr(party_stage, "_fetch_cover", lambda _url: party_stage.Art(Image.new("RGBA", (70, 100), "red")))
    frames = []
    return Stage(SimpleNamespace(_p=FakeMpv(frames), get_osd_size=lambda: size)), frames, labels


def test_the_screen_shows_the_year_up_now_and_a_take_skips_the_roll(monkeypatch):
    stage, frames, labels = make_stage(monkeypatch)
    game, _ = make_game(players=3, open_years=True)
    stage.render(game.view(game.clock_start), game.clock_start, game.revision)
    assert labels[stage.HEADER] == "YEARS SHOWN"
    up(game)
    now = game.clock_start + 1
    year = game.cards[game.current].year
    view = game.view(now)
    stage.render(view, now, game.revision)
    assert stage._lit(view, 1) == (year, None)                        # its slot on the ruler is outlined
    taker = game.seats[game._player()].name.upper()
    assert act(game, game._player(), "take")
    start = game.clock_start
    sounds = []
    for at in (.1, .9, 1.3):
        stage.render(game.view(start + at), start + at, game.revision)
        sounds.append(stage.frame_sound and stage.frame_sound[0])
        assert labels[stage.HEADER] == f"{taker} TAKES {year}"
    assert "year_roll" not in sounds and sounds[-1] in ("run", "thud_1", "thud_2", "thud_3")
    assert len(frames) >= 4


def test_the_screen_says_when_the_years_are_hidden_from_now_on(monkeypatch):
    stage, _frames, labels = make_stage(monkeypatch)
    game, _ = make_game(players=3, open_years=True)
    game.change_settings(game.clock_start, open_years=False)
    play_deck(game)
    game.advance(game.deadline)
    to_next_deal(game)
    stage.render(game.view(game.clock_start), game.clock_start, game.revision)
    assert labels[stage.HEADER] == "YEARS HIDDEN NOW"
    assert labels[stage.INFO].endswith("A YEAR NOW SHOWS ONLY WHEN IT'S TAKEN")
