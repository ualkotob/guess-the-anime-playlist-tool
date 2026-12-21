"""Party games whose role goes round the table deal the seats in a new order as each game starts."""
import random

import pytest

from _app_scripts.queue_round.party_game import START_SECONDS, PartyGame

import test_fan_art_game
import test_getting_warmer_game
import test_majority_game
import test_plot_points_game
import test_safe_bet_game
import test_storyteller_game
import test_witness_game

TURN_GAMES = {
    "storyteller": (test_storyteller_game, "storyteller"),
    "fan_art": (test_fan_art_game, "artist"),
    "getting_warmer": (test_getting_warmer_game, "giver"),
    "safe_bet": (test_safe_bet_game, "namer"),
    "plot_points": (test_plot_points_game, "giver"),
    "witness": (test_witness_game, "witness"),
    "majority": (test_majority_game, "picker"),
}


@pytest.fixture
def shuffled(monkeypatch):
    monkeypatch.setattr(PartyGame, "SHUFFLE_SEATS", True)


def start(module, players, seed):
    """A game seated in join order, started on its own random stream."""
    game, names = module.make_game(players=players, start=False)
    game.rng = random.Random(seed)
    game.advance(0)                 # the host starts: the countdown
    game.advance(START_SECONDS)     # ...over: the first turn
    return game, names


@pytest.mark.parametrize("name", list(TURN_GAMES))
def test_the_first_turn_goes_to_a_different_player_from_game_to_game(shuffled, name):
    module, role = TURN_GAMES[name]
    firsts, orders = set(), set()
    for seed in range(12):
        game, names = start(module, 6, seed)
        assert sorted(game.rotation) == sorted(names)     # everyone keeps a seat
        firsts.add(getattr(game, role))
        orders.add(tuple(game.rotation))
    assert len(firsts) >= 3 and len(orders) >= 10


def test_the_order_is_dealt_once_and_kept_for_the_game(shuffled):
    game, _ = start(test_majority_game, 5, 4)
    order = list(game.rotation)
    game.synchronize_players({**{key: game.seats[key].name for key in order}, "late": "Late"}, 50)
    assert game.rotation == order + ["late"]          # a late joiner goes at the end


def test_games_without_a_turn_role_keep_the_join_order(shuffled):
    import test_imposter_game

    game, names = start(test_imposter_game, 6, 1)
    assert game.rotation == list(names)
