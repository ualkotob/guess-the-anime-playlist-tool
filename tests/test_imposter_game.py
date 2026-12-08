import random
from collections import Counter

import pytest

from _app_scripts.queue_round.imposter_game import (
    CLUE_STEP, CLUES_ALL_IN, GRID, VOTES_ALL_IN, Card, Game, Settings, Theme, clue_problem,
)


def make_deck(themes=3, per_theme=24):
    cards, theme_list = [], []
    for index in range(themes):
        ids = []
        for number in range(per_theme):
            card = Card(f"t{index}c{number}", f"Anime {index} {number} Story", "https://example.com/c.png",
                        tier=number % 3, series=f"series {index} {number // 2 * 2 if number < 6 else number}")
            cards.append(card)
            ids.append(card.id)
        theme_list.append(Theme("tag", f"Theme {index}", f"Theme {index}", tuple(ids)))
    return cards, theme_list


def make_game(players=4, start=True, rng=None, **settings):
    cards, themes = make_deck()
    game = Game(cards, themes, Settings(**settings), rng=rng or random.Random(7))
    names = {f"seat{i}": f"Player {i}" for i in range(players)}
    game.synchronize_players(names, 0)
    if start:
        game.advance(0)
        game.advance(0)
    return game, names


def act(game, key, now, **fields):
    return game.submit(key, {"game": game.id, "turn": game.turn, "phase": game.phase, **fields}, now)


def give_clues(game, now):
    for index, key in enumerate(game.round_players):
        assert act(game, key, now, clue=f"word{index}")


def seat(game, key):
    return game.rotation.index(key)


def to_vote(game, now):
    give_clues(game, now)
    game.advance(now)                     # the first clue in the spotlight
    while game.phase == "reveal":
        game.advance(now)
    assert game.phase == "vote"


def test_a_round_deals_a_grid_of_anime_from_different_series_and_one_imposter():
    game, names = make_game()
    assert game.phase == "clue" and game.remaining(0) == Settings().clue
    assert len(game.grid) == GRID == len(set(game.grid)) and game.secret in game.grid
    assert len({game.cards[card].series for card in game.grid}) == GRID       # sequels never share a grid
    tiers = Counter(game.cards[card].tier for card in game.grid)
    assert max(tiers.values()) - min(tiers.values()) <= 1                    # popularity groups mixed evenly
    assert game.imposter in game.round_players == list(names)
    for key in names:
        view = game.view(0, key)
        assert view["theme"] == game.theme.label and len(view["grid"]) == GRID
        if key == game.imposter:
            assert view["role"] == "imposter" and view["secret"] is None
        else:
            assert view["role"] == "innocent" and view["secret"] == game.secret
    assert game.view(0)["secret"] is None and game.view(0)["imposter"] is None      # the TV never gives it away


def test_the_imposter_is_picked_at_random_every_round():
    game, names = make_game(rng=random.Random(1))
    picked = []
    for now in range(1, 40):
        picked.append(game.imposter)
        assert not game.clues
        game.advance(now)                 # no clues: skip to a new grid
        assert game.status == "Skipped to a new grid."
    counts = Counter(picked)
    assert set(counts) == set(names)
    assert any(a == b for a, b in zip(picked, picked[1:]))      # nothing stops the same player twice in a row


def test_clues_are_one_word_and_innocents_cant_use_the_title():
    assert clue_problem("two words") == "One word only."
    assert clue_problem("x" * 30) == "Keep it under 24 letters."
    assert clue_problem("story", "Anime 3 Story") == "No words from the title."
    assert clue_problem("Story!", "Anime 3 Story") == "No words from the title."
    assert clue_problem("ok", "Anime 3 Story") is None and clue_problem("3", "Anime 3 Story") is None     # short words are fine
    game, _names = make_game()
    innocent = next(key for key in game.round_players if key != game.imposter)
    assert not act(game, innocent, 1, clue="Story")
    assert act(game, game.imposter, 1, clue="Story")              # the imposter doesn't know the title
    assert act(game, innocent, 1, clue="Sunset")
    assert act(game, innocent, 2, clue="Dusk")                     # clues can change until time's up


def test_everyone_in_cuts_the_clock_and_clues_come_up_one_at_a_time():
    game, _names = make_game()
    give_clues(game, 5)
    assert game.deadline == 5 + CLUES_ALL_IN
    game.tick(5 + CLUES_ALL_IN)
    assert game.phase == "reveal" and game.view(8)["spotlight"] == game.seats[game.round_players[0]].name
    revealed = [player["clue"] for player in game.view(8)["players"]]
    assert revealed[0] and not any(revealed[1:])
    assert game.remaining(8) == pytest.approx(CLUE_STEP)
    for _ in game.round_players:
        game.tick(game.deadline)
    assert game.phase == "vote" and all(player["clue"] for player in game.view(30)["players"])


def test_votes_are_private_changeable_and_never_for_yourself():
    game, names = make_game()
    to_vote(game, 1)
    first, second, third, fourth = game.round_players
    assert not act(game, first, 2, seat=seat(game, first))
    assert act(game, first, 2, seat=seat(game, second)) and act(game, first, 3, seat=seat(game, third))
    assert game.votes[first] == third
    assert game.view(3)["votes"] == [] and game.view(3, second)["own_vote"] is None    # who voted for whom waits
    assert [player["voted"] for player in game.view(3)["players"]] == [True, False, False, False]
    for key in (second, third, fourth):
        act(game, key, 4, seat=seat(game, first))
    assert game.deadline == 4 + VOTES_ALL_IN


def play_to_answer(game, votes, guess=None, now=10):
    """votes: {voter: suspect}. Plays the verdict through to the answer (with the imposter's guess if caught)."""
    for voter, suspect in votes.items():
        assert act(game, voter, now, seat=seat(game, suspect))
    game.advance(now)                     # the votes fly
    game.advance(now)                     # "… is"
    game.advance(now)                     # "… the Imposter!" (or not)
    game.advance(now)                     # a caught imposter's last chance, or the answer
    if game.phase == "guess":
        if guess:
            assert act(game, game.imposter, now, card=guess)
        else:
            game.advance(now)
    assert game.phase == "answer"


@pytest.fixture
def round_at_vote():
    game, names = make_game(5)
    to_vote(game, 1)
    innocents = [key for key in game.round_players if key != game.imposter]
    return game, names, innocents


def test_caught_and_guessing_wrong_rewards_every_innocent(round_at_vote):
    game, _names, innocents = round_at_vote
    imposter = game.imposter
    wrong = next(card for card in game.grid if card != game.secret)
    votes = {innocents[0]: imposter, innocents[1]: imposter, innocents[2]: imposter, innocents[3]: innocents[0],
             imposter: innocents[0]}
    play_to_answer(game, votes, guess=wrong)
    assert game.caught and game.outcome == "caught"
    assert game.results == {innocents[0]: 3, innocents[1]: 3, innocents[2]: 3, innocents[3]: 2}
    view = game.view(11)
    assert view["imposter"] == game.seats[imposter].name and view["secret"] == game.secret and view["guess"] == wrong


def test_caught_but_guessing_the_anime_still_wins(round_at_vote):
    game, _names, innocents = round_at_vote
    votes = {key: game.imposter for key in innocents}
    play_to_answer(game, votes, guess=game.secret)
    assert game.outcome == "guessed"
    assert game.results == {game.imposter: 2, **{key: 1 for key in innocents}}


def test_a_tie_catches_nobody_and_an_unvoted_imposter_scores_most(round_at_vote):
    game, _names, innocents = round_at_vote
    votes = {innocents[0]: game.imposter, innocents[1]: game.imposter,
             innocents[2]: innocents[3], innocents[3]: innocents[2], game.imposter: innocents[2]}
    play_to_answer(game, votes)
    assert game.accused is None and not game.caught and game.outcome == "escaped"     # 2-2-1: tied at the top
    assert game.results == {innocents[0]: 1, innocents[1]: 1, game.imposter: 4}
    game2, _names2 = make_game(4)
    to_vote(game2, 1)
    others = [key for key in game2.round_players if key != game2.imposter]
    play_to_answer(game2, {others[0]: others[1], others[1]: others[2], others[2]: others[1]})
    assert game2.accused == others[1] and not game2.caught and game2.outcome == "unseen"
    assert game2.results == {game2.imposter: 5}


def test_points_follow_the_settings_and_rounds_end_the_game():
    game, _names = make_game(4, found=2, caught=0, rounds=1)
    to_vote(game, 1)
    innocents = [key for key in game.round_players if key != game.imposter]
    play_to_answer(game, {key: game.imposter for key in innocents})
    assert game.results == {key: 2 for key in innocents}      # found 2, caught 0
    game.advance(20)
    assert game.phase == "recap" and game.view(20)["last_turn"]
    game.advance(21)
    assert game.phase == "finished"
    record = game.turn_record()
    assert record["outcome"] == "caught" and "filename" not in record and record["theme"] == game.theme.label


def test_next_with_clues_in_moves_on_rather_than_skipping():
    game, _names = make_game()
    turn = game.turn
    assert act(game, game.round_players[0], 1, clue="Sunset")
    game.advance(2)
    assert game.phase == "reveal" and game.turn == turn
