import random
from collections import Counter

import pytest

from _app_scripts.queue_round import bidding_war_deal
from _app_scripts.queue_round.bidding_war_deal import MOST_DEAD, deal, lot_count
from _app_scripts.queue_round.bidding_war_game import (
    BRIEFING, NO_DEAL, UNSOLD_HOLD, UNSOLD_STEP, Card, Game, Settings, label,
)
from _app_scripts.queue_round.bidding_war_goals import NESTED, goals_of, is_easy
from _app_scripts.queue_round.party_game import ALL_IN_SECONDS, START_SECONDS


EASY = ("Mecha", "Sports", "Idol", "Space", "Food", "Swordplay")
HARD = ("Tragedy", "Revenge", "Philosophy", "Time Manipulation", "Found Family", "Politics")


def card(index, goals=None, tier=None):
    rng = random.Random(index)
    goals = goals or {*rng.sample(EASY, 2), rng.choice(HARD)}
    return Card(f"mal:{index}", f"Anime {index}", f"https://example.com/{index}.png",
                frozenset({f"series:{index}"}), frozenset(goals), (f"anime{index}-OP1.webm",), f"anime{index}-OP1.webm",
                index % 3 if tier is None else tier)


def make_game(players=4, start=True, seed=3, cards=90, deck=None, **settings):
    game = Game(deck or [card(index) for index in range(cards)], Settings(**settings), rng=random.Random(seed))
    names = {f"seat{i}": f"Player {i}" for i in range(players)}
    game.synchronize_players(names, 0)
    if start:
        game.advance(0)         # the host starts: the countdown
        game.advance(START_SECONDS)     # ...over: the deal and the briefing
    return game, names


def bid(game, key, amount, now=1):
    return game.submit(key, {"game": game.id, "turn": game.turn, "phase": game.phase, "choice": str(amount)}, now)


def open_first_lot(game, now=BRIEFING):
    assert game.phase == "briefing"
    game.advance(now)
    assert game.phase == "bidding"
    return now


def points_for(game, key, card_id):
    easy, hard = game.goals[key]
    goals = game.cards[card_id].goals
    return game.settings.easy * (easy in goals) + game.settings.hard * (hard in goals)


# ── goals ─────────────────────────────────────────────────────────────────
def test_goals_come_from_genres_and_strong_unspoilt_tags_on_the_list():
    anilist = {"genres": ["Sci-Fi", "Ecchi"],
               "tags": [{"name": "Time Manipulation", "rank": 80, "spoiler": False},
                        {"name": "Tragedy", "rank": 59, "spoiler": False},          # too weak
                        {"name": "Revenge", "rank": 90, "spoiler": True},           # a spoiler
                        {"name": "Male Protagonist", "rank": 95, "spoiler": False}]}    # not a goal
    assert goals_of(anilist) == {"Sci-Fi", "Time Manipulation"}
    assert goals_of(None) is None


# ── the deal ──────────────────────────────────────────────────────────────
@pytest.mark.parametrize("players", [2, 3, 5, 8, 12])
def test_the_deal_is_fair_for_every_room_size(players):
    deck = [card(index) for index in range(200)]
    by_id = {c.id: c for c in deck}
    found = deal(deck, players, lot_count(players), random.Random(players), budget=None)
    assert found is not None
    lots = [by_id[card_id] for card_id in found.lots]
    assert len(lots) == lot_count(players) and len(set(found.lots)) == len(lots)
    assert len(set(found.goals)) == players                         # nobody shares a whole pair
    share = 2 if players <= 6 else 3
    assert max(Counter(goal for pair in found.goals for goal in pair).values()) <= share
    for easy, hard in found.goals:
        assert is_easy(easy) and not is_easy(hard)
        assert frozenset((easy, hard)) not in NESTED
        assert any(easy in c.goals and hard in c.goals for c in lots)          # a double match for everyone
        assert sum(easy in c.goals or hard in c.goals for c in lots) >= 3
    dead = sum(not any(e in c.goals or h in c.goals for e, h in found.goals) for c in lots)
    assert dead <= MOST_DEAD


def test_the_deal_takes_the_freshest_anime():
    deck = [card(index) for index in range(300)]       # freshest last
    found = deal(deck, 4, 12, random.Random(1), budget=None)
    positions = sorted(int(card_id.split(":")[1]) for card_id in found.lots)
    assert min(positions) >= 300 - 12 * bidding_war_deal.POOL_FACTOR * 2


def test_no_fair_deal_returns_none_and_the_game_goes_back_to_the_lobby():
    deck = [card(index, goals={"Mecha", "Tragedy"}) for index in range(40)]     # one goal pair for everyone
    assert deal(deck, 4, 12, random.Random(1)) is None
    game, _ = make_game(deck=deck)
    assert game.phase == "lobby" and game.status == NO_DEAL and not game.goals


# ── the start ─────────────────────────────────────────────────────────────
def test_the_start_deals_goals_credits_and_lots_then_a_briefing():
    game, names = make_game(players=4, credits=10)
    assert game.phase == "briefing" and game.timer_duration == BRIEFING
    assert set(game.goals) == set(names)
    assert all(game.credits[key] == 10 for key in names)
    assert len(game.lots) == 12


def test_the_lot_count_setting_and_the_default():
    game, _ = make_game(players=7, cards=200)
    assert len(game.lots) == 14
    game, _ = make_game(players=3, lots=16)
    assert len(game.lots) == 16


def test_players_arriving_after_the_deal_watch():
    game, names = make_game()
    game.synchronize_players({**names, "late": "Late"}, 1)
    assert "late" in game.seats and "late" not in game.goals
    view = game.view(1, "late")
    assert view["watching"] and view["own"] is None and not view["can_bid"]


# ── bidding ───────────────────────────────────────────────────────────────
def test_a_bid_must_beat_the_standing_one_and_be_affordable():
    game, _ = make_game(credits=5)
    now = open_first_lot(game)
    assert not bid(game, "seat0", 0, now)
    assert not bid(game, "seat0", 6, now)              # more than they have
    assert bid(game, "seat0", 2, now)
    assert not bid(game, "seat0", 3, now)              # the top bidder waits for a raise
    assert not bid(game, "seat1", 2, now)              # doesn't beat it
    assert bid(game, "seat1", 5, now)                  # a jump bid pays its full value
    assert game.price == 5 and game.leader == "seat1"


def test_each_bid_restarts_the_shorter_clock():
    game, _ = make_game(open=15, counter=10)
    now = open_first_lot(game)
    assert game.timer_duration == 15
    assert bid(game, "seat0", 1, now + 12)
    assert game.deadline == now + 12 + 10


def test_bids_name_the_lot_and_stop_when_paused_or_the_clock_runs_out():
    game, _ = make_game()
    now = open_first_lot(game)
    stale = {"game": game.id, "turn": game.turn - 1, "phase": "bidding", "choice": "1"}
    assert not game.submit("seat0", stale, now)
    game.pause(now)
    assert not bid(game, "seat0", 1, now)
    game.pause(now)
    assert not bid(game, "seat0", 1, game.deadline)


def test_once_nobody_else_can_raise_the_lot_closes_in_a_few_seconds():
    game, _ = make_game(credits=6)
    now = open_first_lot(game)
    assert bid(game, "seat0", 6, now)
    assert game.deadline == now + ALL_IN_SECONDS


def test_a_sale_charges_the_buyer_once_and_scores_their_goals():
    game, _ = make_game(credits=12)
    now = open_first_lot(game)
    lot = game.lots[0]
    assert bid(game, "seat2", 4, now)
    game.advance(now + 1)                       # the host closes it at the standing bid
    assert game.phase == "sold"
    assert game.credits["seat2"] == 8
    expected = points_for(game, "seat2", lot)
    assert game.seats["seat2"].score == expected
    assert game.awards == ([("Player 2", expected)] if expected else [])
    sale = game.view(now + 1)["sale"]
    assert sale["buyer"] == "Player 2" and sale["price"] == 4 and sale["points"] == expected
    assert "matched" not in sale                 # the screen doesn't say which goal it was
    in_play = {label(goal) for pair in game.goals.values() for goal in pair}
    assert set(sale["tags"]) <= in_play
    assert "matched" in game.view(now + 1, "seat2")["sale"]


def test_the_sale_shows_only_the_lots_goals_that_are_in_play():
    game, _ = make_game()
    now = open_first_lot(game)
    game.advance(now)          # nobody bid: unsold
    in_play = {goal for pair in game.goals.values() for goal in pair}
    sale = game.sales[-1]
    assert sale.buyer is None and set(sale.tags) == game.cards[sale.card].goals & in_play


def test_an_unbid_lot_goes_unsold_and_nobody_pays():
    game, names = make_game()
    now = open_first_lot(game)
    game.advance(now + 15)
    assert game.phase == "sold" and game.sales[-1].buyer is None
    assert all(game.credits[key] == 16 for key in names)
    game.advance(now + 20)
    assert game.phase == "bidding" and game.lot == 1


# ── the end ───────────────────────────────────────────────────────────────
def test_out_of_credits_the_rest_go_unsold_then_the_final_standings_reveal_the_goals():
    game, names = make_game(players=3, credits=1, rounds=1)
    now = open_first_lot(game)
    for key in names:           # each buys a lot for their only credit
        assert bid(game, key, 1, now)
        game.advance(now)
        assert game.phase == "sold"
        game.advance(now)
    assert game.phase == "unsold"
    assert len(game.unsold_rest) == len(game.lots) - 3
    assert game.timer_duration == UNSOLD_STEP * len(game.unsold_rest) + UNSOLD_HOLD
    game.advance(now)
    assert game.phase == "finished"
    everyone = game.view(now)["everyone"]
    assert len(everyone) == 3 and all(len(player["goals"]) == 2 and len(player["bought"]) == 1 for player in everyone)
    assert all(player["credits_left"] == 0 and player["savings_bonus"] == 0 for player in everyone)
    scores = [player["score"] for player in everyone]
    assert scores == sorted(scores, reverse=True)       # in the order of the standings


def test_ending_after_the_current_lot_sells_it_then_ends():
    game, _ = make_game()
    now = open_first_lot(game)
    assert bid(game, "seat0", 3, now)
    game.request_end_after_round(now)
    game.advance(now)
    assert game.phase == "sold" and game.credits["seat0"] == 13
    game.advance(now)
    assert game.phase == "finished" and game.view(now)["everyone"]


def test_ending_now_calls_off_the_open_lot():
    game, _ = make_game()
    now = open_first_lot(game)
    assert bid(game, "seat0", 3, now)
    game.finish(now)
    assert game.phase == "finished" and game.credits["seat0"] == 16 and not game.sales
    assert not game.savings_awards and not game.awards


def test_most_remaining_credits_earns_a_bonus_once_even_without_a_purchase():
    game, _ = make_game()
    now = open_first_lot(game)
    assert bid(game, "seat0", 3, now)
    game.advance(now)
    game.advance(now)
    assert bid(game, "seat1", 2, now)
    game.advance(now)
    assert not game.savings_awards and not game.view(now)["everyone"]
    game.finish(now)
    assert game.savings_awards == {"seat2": 1, "seat3": 1}
    assert game.seats["seat2"].score == game.seats["seat3"].score == 1
    everyone = {player["name"]: player for player in game.view(now)["everyone"]}
    assert everyone["Player 2"]["credits_left"] == 16 and not everyone["Player 2"]["bought"]
    assert everyone["Player 2"]["total"] == everyone["Player 2"]["savings_bonus"] == 1
    assert everyone["Player 0"]["credits_left"] == 13 and everyone["Player 0"]["savings_bonus"] == 0
    assert any(row["savings_bonus"] == 1 and row["points"] == 1 for row in game.goals_record())
    awards = list(game.awards)
    game.finish(now)
    assert game.awards == awards and game.seats["seat2"].score == 1


def test_default_bankroll_migrates_to_sixteen_and_custom_values_are_preserved():
    from _app_scripts.queue_round import bidding_war

    try:
        bidding_war.load_settings({"credits": 12, "version": 1})
        assert bidding_war.settings_config()["credits"] == 16
        bidding_war.load_settings({"credits": 20, "version": 1})
        assert bidding_war.settings_config()["credits"] == 20
        bidding_war.load_settings({"credits": 12, "version": bidding_war.SETTINGS_VERSION})
        assert bidding_war.settings_config()["credits"] == 12
    finally:
        bidding_war.load_settings({})


def test_the_last_lot_leads_to_the_final_standings():
    game, _ = make_game(lots=12, rounds=1)
    now = open_first_lot(game)
    for _ in range(12):
        game.advance(now)       # unsold
        game.advance(now)
    assert game.phase == "finished" and len(game.sales) == 12
    assert all(player["savings_bonus"] == 1 and player["total"] == 1 for player in game.view(now)["everyone"])


def close_auction(game, now):
    while game.phase in ("bidding", "sold", "unsold"):
        now += 1
        game.advance(now)
    return now


def test_auctions_repeat_by_default_and_deal_fresh_goals_and_credits_to_new_players():
    game, names = make_game(players=3, cards=180)
    assert game.settings.rounds == 0 and game.view(5)["ends"]["rounds"] == 0
    first_lots = set(game.lots)
    now = open_first_lot(game)
    assert bid(game, "seat0", 3, now)
    game.advance(now + 1)
    assert game.rounds == 0 and game.credits["seat0"] == 13
    previous_turn = game.turn
    names["late"] = "Late"
    game.synchronize_players(names, now + 2)
    assert game.view(now + 2, "late")["watching"]
    now = close_auction(game, now + 2)
    assert game.phase == "recap" and game.rounds == 1 and game.view(now)["everyone"]
    first_scores = {key: seat.score for key, seat in game.seats.items()}
    assert game.change_settings(now, credits=20)
    game.advance(now + 1)
    assert game.phase == "briefing" and game.round_number() == 2
    assert not first_lots.intersection(game.lots)
    assert game.lot == -1 and not game.sales and not game.savings_awards
    assert set(game.goals) == set(names) and all(value == 20 for value in game.credits.values())
    assert {key: seat.score for key, seat in game.seats.items()} == first_scores
    assert game.view(now + 1, "late")["own"] and not game.view(now + 1)["everyone"]
    now = open_first_lot(game, now + 2)
    assert game.turn > previous_turn and game.view(now, "late")["can_bid"]
    game.request_end_after_round(now)
    now = close_auction(game, now)
    assert game.rounds == 2 and game.phase == "recap"
    game.advance(now + 1)
    assert game.phase == "finished" and not game.view(now + 1)["everyone"]


def test_two_auction_limit_counts_completed_auctions_and_accumulates_points():
    game, names = make_game(players=3, rounds=2, cards=180)
    now = open_first_lot(game)
    now = close_auction(game, now)
    assert game.phase == "recap" and not game.view(now)["last_turn"]
    assert all(seat.score == 1 for seat in game.seats.values())
    game.advance(now + 1)
    now = open_first_lot(game, now + 2)
    now = close_auction(game, now)
    view = game.view(now)
    assert game.phase == "recap" and view["last_turn"] and game.rounds == 2
    assert all(player["total"] == 1 for player in view["everyone"])
    assert all(player["score"] == 2 and player["round_points"] == 1 for player in view["standings"])
    assert game.goals_record()[0]["points"] == 1
    awards = list(game.awards)
    game.advance(now + 1)
    assert game.phase == "finished" and game.awards == awards
    assert all(player["score"] == 2 for player in game.view(now + 1)["standings"])


# ── what each player sees ─────────────────────────────────────────────────
def test_goals_stay_secret_until_the_game_is_over():
    game, names = make_game()
    now = open_first_lot(game)
    screen = game.view(now)
    assert screen["own"] is None and not screen["everyone"]
    mine = game.view(now, "seat0")
    assert [goal["points"] for goal in mine["own"]["goals"]] == [game.settings.easy, game.settings.hard]
    assert "kind" not in str(mine["own"]["goals"])          # easy or hard is never said
    assert str(game.goals["seat1"]) not in str({k: v for k, v in mine.items() if k != "own"})
    game.finish(now)
    assert len(game.view(now)["everyone"]) == len(names)


def test_credits_stay_secret_and_the_players_show_their_last_bid_on_the_lot():
    game, _ = make_game()
    now = open_first_lot(game)
    assert bid(game, "seat0", 2, now)
    assert bid(game, "seat1", 3, now)
    assert bid(game, "seat0", 5, now)
    for key in (None, "seat2"):
        view = game.view(now, key)
        assert {player["name"]: player["bid"] for player in view["players"]} == {
            "Player 0": 5, "Player 1": 3, "Player 2": None, "Player 3": None}
        assert all("credits" not in player for player in view["players"])
    assert game.view(now, "seat2")["own"]["credits"] == 16          # your own, on your page
    game.advance(now + 20)          # sold: the next lot starts with nobody's bid
    game.advance(now + 30)
    assert game.phase == "bidding" and all(player["bid"] is None for player in game.view(now + 30)["players"])


def test_the_next_two_lots_show_and_the_rest_stay_on_the_server():
    game, _ = make_game()
    briefing = game.view(1)
    assert [briefing["next"]["id"], briefing["after"]["id"]] == game.lots[:2]
    now = open_first_lot(game)
    view = game.view(now)
    assert [view["next"]["id"], view["after"]["id"]] == game.lots[1:3]
    assert all(lot not in repr(view) for lot in game.lots[3:])
    game.lot = len(game.lots) - 2           # the second to last lot: only the last one is ahead
    view = game.view(now)
    assert view["next"]["id"] == game.lots[-1] and view["after"] is None


def test_the_player_page_knows_when_you_can_bid():
    game, _ = make_game(credits=3)
    now = open_first_lot(game)
    assert game.view(now, "seat0")["can_bid"]
    assert bid(game, "seat0", 2, now)
    assert not game.view(now, "seat0")["can_bid"] and game.view(now, "seat0")["leading"]
    assert game.view(now, "seat1")["can_bid"]
    assert game.view(now, "seat1")["start_credits"] == 3


def test_the_lot_is_logged_with_its_bidding():
    game, _ = make_game()
    now = open_first_lot(game)
    assert bid(game, "seat0", 1, now + 2)
    assert bid(game, "seat1", 3, now + 5)
    game.advance(now + 6)
    record = game.turn_record()
    assert record["bids"] == 2 and record["first_bid"] == 2 and record["last_bid"] == 5
    assert record["buyer"] == "Player 1" and record["price"] == 3
    assert [entry["name"] for entry in game.goals_record()] == [f"Player {i}" for i in range(4)]
