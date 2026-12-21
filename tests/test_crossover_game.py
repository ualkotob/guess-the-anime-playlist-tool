import random
from collections import Counter

import pytest

from _app_scripts.queue_round.crossover_game import (
    ALL_IN_SECONDS, GRID, MIX, PAIRS, Card, Game, Settings,
)
from _app_scripts.queue_round.party_game import clue_problem


def make_deck(count=60):
    return [Card(f"c{number}", f"Show{number} Saga", "https://example.com/c.png", tier=number % 3,
                 tracks=("op.webm",) if number % 2 else ()) for number in range(count)]


def make_game(players=4, start=True, rng=None, **settings):
    game = Game(make_deck(), Settings(**settings), rng=rng or random.Random(7))
    names = {f"seat{i}": f"Player {i}" for i in range(players)}
    game.synchronize_players(names, 0)
    if start:
        game.advance(0)         # the host starts: the countdown
        game.advance(0)         # ...skipped
    return game, names


def act(game, key, now, **fields):
    return game.submit(key, {"game": game.id, "turn": game.turn, "phase": game.phase, **fields}, now)


def give_clue(game, now=1, pair_index=0, clue="Linked"):
    pair = game.pairs[pair_index]
    assert act(game, game.giver, now, clue=clue, card=pair[0])
    assert game.phase == "guess" and game.pair == pair
    return pair


def to_answer(game, picks, now=5):
    """picks: {guesser: [cards]}. Plays the guess through the reveal to the answer, both anime shown."""
    for key, cards in picks.items():
        for card in cards:
            assert act(game, key, now, card=card)
    game.advance(now)           # the picks fly
    assert game.phase == "reveal"
    game.advance(now)           # the first anime of the pair
    assert game.phase == "answer" and game.answer_stage == "first"
    game.advance(now)           # the second, and the points
    assert game.phase == "answer" and game.answer_stage == "second"


def test_host_hands_off_the_clue_and_deals_fresh_pair_offers():
    game, names = make_game()
    previous, _, replacement, _ = names
    original_pairs = game.pairs.copy()
    game.synchronize_players({**names, "late": "New Player"}, 1)
    request = {"game": game.id, "turn": game.turn, "phase": "clue", "role_revision": 0, "seat": 2}
    assert 4 in game.turn_assignment(2)["eligible"]
    assert not game.assign_turn({**request, "seat": 5}, 2)
    assert game.assign_turn(request, 2)
    assert game.pairs != original_pairs
    assert not game.view(2, previous)["pairs"]
    assert game.view(2, replacement)["pairs"] == list(map(list, game.pairs))
    card = game.pairs[0][0]
    assert not act(game, replacement, 3, card=card, clue="Linked", role_revision=0)
    assert act(game, replacement, 3, card=card, clue="Linked", role_revision=1)
    assert game.turn_assignment(3) is None and game.view(3, previous)["can_guess"]


def test_a_turn_deals_a_mostly_well_known_grid_and_offers_the_clue_giver_three_pairs():
    game, names = make_game()
    assert game.phase == "clue" and game.remaining(0) == Settings().clue == 120
    assert len(game.grid) == GRID == len(set(game.grid)) == 12
    assert Counter(game.cards[card].tier for card in game.grid) == MIX == {0: 5, 1: 4, 2: 3}
    assert game.giver == "seat0"
    assert len(game.pairs) == PAIRS
    offered = [card for pair in game.pairs for card in pair]
    assert len(offered) == len(set(offered)) == PAIRS * 2 and set(offered) <= set(game.grid)
    assert game.view(0, "seat0")["pairs"] == [list(pair) for pair in game.pairs]
    assert game.view(0, "seat1")["pairs"] == [] and game.view(0)["pairs"] == []     # only the Clue Giver sees them
    assert game.view(0, "seat0")["role"] == "giver" and game.view(0, "seat1")["role"] == "guesser"


def test_the_clue_is_one_word_without_either_title_and_only_from_the_clue_giver():
    assert clue_problem("Show3", "Show3 Saga", "Show9 Saga") == "No words from either title."
    assert clue_problem("saga", "Show3 Saga") == "No words from the title."
    assert clue_problem("two words", "Show3 Saga") == "One word only."
    game, _names = make_game()
    first, second = game.pairs[0]
    other = next(card for card in game.grid if all(card not in pair for pair in game.pairs))
    title_word = game.cards[second].title.split()[0]
    assert not act(game, "seat1", 1, clue="Linked", card=first)             # not the Clue Giver
    assert not act(game, game.giver, 1, clue="Linked", card=other)          # not one of the offered pairs
    assert not act(game, game.giver, 1, clue=title_word, card=first)        # a word from the other anime's title
    assert not act(game, game.giver, 1, clue="Saga", card=first)
    other_title = game.cards[other].title.split()[0]
    assert act(game, game.giver, 1, clue=other_title, card=second)          # another anime's title is fair game
    assert game.pair == game.pairs[0] and game.clue == other_title
    assert game.remaining(1) == Settings().guess == 60
    assert game.view(1)["pair"] is None and game.view(1, "seat1")["pair"] is None      # the TV and guessers can't see it
    assert game.view(1, game.giver)["pair"] == list(game.pair)


def test_picks_toggle_keep_the_last_two_and_stay_private_until_the_reveal():
    game, _names = make_game()
    pair = give_clue(game)
    a, b, c = [card for card in game.grid if card not in pair][:3]
    assert not act(game, game.giver, 2, card=a)                             # the Clue Giver doesn't guess
    assert not act(game, "seat1", 2, card="not-on-the-grid")
    assert act(game, "seat1", 2, card=a) and act(game, "seat1", 2, card=b) and act(game, "seat1", 2, card=c)
    assert game.picks["seat1"] == [b, c]                                    # a third pick replaces the oldest
    assert act(game, "seat1", 3, card=b)
    assert game.picks["seat1"] == [c]                                       # tapping a pick takes it back
    assert game.view(3)["picks"] == [] and game.view(3, "seat1")["own_picks"] == [c]
    assert game.view(3)["ready"] == 0 and game.view(3)["guessing"] == 3


def test_everyone_in_cuts_the_clock():
    game, _names = make_game()
    pair = give_clue(game)
    for key in ("seat1", "seat2", "seat3"):
        for card in pair:
            act(game, key, 4, card=card)
    assert game.deadline == 4 + ALL_IN_SECONDS


@pytest.mark.parametrize("found, giver_points", [(3, 3), (2, 2), (1, 1), (0, 0)])
def test_both_anime_or_nothing_and_the_clue_giver_scores_by_how_many_found_it(found, giver_points):
    game, _names = make_game(5)
    pair = give_clue(game)
    wrong = next(card for card in game.grid if card not in pair)
    guessers = ["seat1", "seat2", "seat3"]
    picks = {key: list(pair) if index < found else [pair[0], wrong] for index, key in enumerate(guessers)}
    to_answer(game, picks)          # seat4 never picks: they don't count against the Clue Giver
    expected = {key: 2 for key in guessers[:found]}
    if giver_points:
        expected[game.giver] = giver_points
    assert game.results == expected
    view = game.view(6)
    assert set(view["pair"]) == set(pair) and view["found"] == [game.seats[key].name for key in guessers[:found]]


def test_the_pair_is_shown_one_anime_at_a_time_each_with_its_theme_and_the_points_come_with_the_second():
    game, _names = make_game()
    pair = give_clue(game)
    first, second = sorted(pair, key=game.grid.index)           # in grid order
    for key in ("seat1", "seat2"):
        for card in pair:
            act(game, key, 2, card=card)
    game.advance(3)                 # the picks fly
    game.advance(4)                 # the first anime
    assert game.remaining(4) == Settings().reveal == 6
    for key in (None, "seat1", game.giver):
        view = game.view(4, key)
        assert view["pair"] == [first] and view["playing"] == first and view["answer_stage"] == "first"
        assert view["found"] == [] and view["awards"] == []          # nothing given away yet
    assert all(seat.score == 0 for seat in game.seats.values()) and not game.awards
    game.advance(10)                # the second
    view = game.view(10)
    assert view["pair"] == [first, second] and view["playing"] == second and view["answer_stage"] == "second"
    assert view["found"] == ["Player 1", "Player 2"] and game.seats["seat1"].score == 2
    game.advance(16)
    assert game.phase == "recap" and game.view(16)["playing"] == second     # its theme plays on


def test_ending_the_game_during_the_reveal_still_scores_the_picks():
    game, _names = make_game()
    pair = give_clue(game)
    for card in pair:
        act(game, "seat1", 2, card=card)
    game.advance(3)
    game.advance(4)                 # the first anime is out
    game.finish(5)
    assert game.phase == "finished" and game.seats["seat1"].score == 2 and game.rounds == 1


def test_only_the_pair_is_replaced_in_place_and_the_next_player_gives_the_clue():
    game, _names = make_game()
    pair = give_clue(game)
    to_answer(game, {"seat1": list(pair)})
    before = list(game.grid)
    places = [before.index(card) for card in pair]
    game.advance(10)                # the round scores
    game.advance(11)                # the next turn
    assert game.phase == "clue" and game.giver == "seat1"
    assert all(game.grid[i] == before[i] for i in range(GRID) if i not in places)
    assert all(game.grid[i] not in pair for i in places) and set(game.fresh) == {game.grid[i] for i in places}
    assert game.view(11)["fresh"] == sorted(game.fresh)
    assert Counter(game.cards[card].tier for card in game.grid) == MIX       # replacements keep the mix


def test_no_clue_moves_on_with_a_new_grid():
    game, _names = make_game()
    before = list(game.grid)
    game.advance(5)                 # time's up (or the host's Next) with no clue
    assert game.phase == "clue" and game.giver == "seat1"
    assert game.view(5)["skipped"] == "Round skipped: Player 0 didn’t give a clue, so a new grid."
    assert game.grid != before and game.rounds == 0 and game.fresh == set()


def test_a_clue_nobody_picks_for_is_skipped_and_the_pair_stays_a_secret():
    game, _names = make_game()
    pair = give_clue(game)
    grid = list(game.grid)
    game.advance(5)
    assert game.phase == "clue" and game.giver == "seat1" and game.rounds == 0 and game.results == {}
    assert game.grid == grid and set(pair) <= set(game.grid)
    assert game.view(5)["skipped"] == "Round skipped: nobody picked."
    give_clue(game, now=6)
    assert game.view(6)["skipped"] == ""


def test_a_clue_giver_sitting_out_passes_the_clue_on():
    game, _names = make_game()
    grid = list(game.grid)
    game.sit_out("seat0", True, 2)
    assert game.phase == "clue" and game.giver == "seat1" and game.grid == grid
    assert game.skip_note == "Round skipped: the Clue Giver sat out."


def test_two_players_can_play_and_a_paused_clue_keeps_the_full_guess_clock():
    game, _names = make_game(2)
    game.pause(3)
    pair = give_clue(game, now=10)          # given while paused: the clock waits
    game.pause(20)
    assert game.remaining(20) == pytest.approx(Settings().guess)
    to_answer(game, {"seat1": list(pair)}, now=21)
    assert game.results == {"seat0": 3, "seat1": 2}


def test_points_follow_the_settings_and_rounds_end_the_game():
    game, _names = make_game(3, found=1, everyone=5, rounds=1)
    pair = give_clue(game)
    to_answer(game, {"seat1": list(pair), "seat2": list(pair)})
    assert game.results == {"seat0": 5, "seat1": 1, "seat2": 1}
    game.advance(10)
    assert game.phase == "recap" and game.view(10)["last_turn"]
    game.advance(11)
    assert game.phase == "finished"
    record = game.turn_record()
    assert record["clue"] == "Linked" and record["found"] == ["Player 1", "Player 2"] and "filename" not in record
    assert [anime["title"] for anime in record["anime"]] == [game.cards[card].title for card in pair]
