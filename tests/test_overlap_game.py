import random

import pytest

from _app_scripts.queue_round import overlap_rules
from _app_scripts.queue_round.overlap_deck import CLUES, DECK, Card, area_of
from _app_scripts.queue_round.overlap_game import (
    ALL_IN_SECONDS, BOARD_SECONDS, RULE_AT, RULE_STEP, Game, Settings, area_name, rules_seconds,
)
from _app_scripts.queue_round.party_game import RECAP_SECONDS


WORDS = ["Sword", "Sky", "Akira", "Blue", "Moon", "Kaguya-sama:", "Love", "The", "of", "Ghost", "Zero", "Quest",
         "Yuri", "Planet", "Ocean", "Little", "Witch", "Academy", "Mobile", "Suit", "Jojo's", "Bizarre", "Hunter",
         "Nichijou", "Erased", "Your", "Lie", "April", "Tokyo", "Night", "Fire", "Force", "Garden", "Words", "Aria",
         "Oddity", "Exorcist", "Unicorn", "Haikyu!!", "Initial", "Rascal", "Dreams"]
TAGS = sorted({tag for rules in overlap_rules.TAG for _text, tags in rules for tag in tags})


def make_cards(count=400, seed=3):
    rng = random.Random(seed)
    cards = []
    for index in range(count):
        title = " ".join(rng.choice(WORDS) for _ in range(rng.choice((1, 2, 2, 3, 4, 5))))
        tags = frozenset(tag for tag in TAGS if rng.random() < .3)
        cards.append(Card(f"m{index}", title, f"https://example.com/{index}.png", rng.randint(1995, 2024), tags,
                          tier=index % 3, key=f"mal:{index}"))
    return cards


def make_game(players=3, start=True, seed=5, **settings):
    game = Game(make_cards(), Settings(**settings), rng=random.Random(seed))
    names = {f"seat{i}": f"Player {i}" for i in range(players)}
    game.synchronize_players(names, 0)
    if start:
        game.advance(0)     # the host starts it: a short countdown...
        game.advance(0)     # ...and starting again skips it
    return game, names


def to_place(game, now=0):
    """From the board (or the end of an anime) to the next anime up."""
    while game.phase != "place" and game.phase not in ("rules", "finished", "waiting"):
        game.advance(now)


def place(game, key, area, now=0):
    return game.submit(key, {"game": game.id, "turn": game.turn, "phase": game.phase, "area": area}, now)


def solve(game, key, guess, now=0):
    return game.submit(key, {"game": game.id, "turn": game.turn, "phase": game.phase, "solve": guess}, now)


def right_area(game):
    return area_of(game.rules, game.cards[game.current])


def right_guess(game):
    return [rule.text for rule in game.rules]


def wrong_guess(game):
    guess = right_guess(game)
    guess[0] = next(rule.text for rule in game.lists[0] if rule.text != guess[0])
    return guess


def finish_anime(game, now=0):
    """Time's up on the anime up now: through the picks, the answer and any solves."""
    assert game.phase == "place"
    turn = game.turn
    game.advance(now)
    while game.phase in ("reveal", "solve") and game.turn == turn:
        game.advance(now)


def test_a_set_starts_with_its_rings_and_clues_on_the_board():
    game, _names = make_game()
    assert game.phase == "board"
    assert game.remaining(0) == BOARD_SECONDS
    assert [rule.kind for rule in game.rules] == ["title", "year", "tag"]
    assert sum(rule.level for rule in game.rules) == 3              # every ring random, balanced to average Medium
    assert len(game.board) == CLUES
    assert len({area for _card, area, _clue in game.board}) == CLUES
    assert all(clue and area == area_of(game.rules, game.cards[card]) for card, area, clue in game.board)
    assert len(game.deck) == DECK - CLUES
    view = game.view(0)
    assert view["round"] == 1 and view["set"] == 1
    assert [ring["name"] for ring in view["rings"]] == ["Title", "Year", "Tag"]
    assert all(ring["rule"] is None and game.rules[index].text in ring["options"]
               for index, ring in enumerate(view["rings"]))


def test_every_area_of_the_board_has_anime_on_the_playlist():
    game, _names = make_game()
    counts = [0] * 8
    for card in game.pool:
        counts[area_of(game.rules, card)] += 1
    assert min(counts) >= 3


def test_right_pick_scores_and_the_anime_joins_the_board():
    game, _names = make_game()
    to_place(game)
    current = game.current
    area = right_area(game)
    assert place(game, "seat0", area)
    assert place(game, "seat1", (area + 1) % 8)
    game.advance(1)
    assert game.phase == "reveal" and game.reveal_stage == "tokens"
    game.advance(2)
    assert game.reveal_stage == "answer"
    assert game.seats["seat0"].score == 1 and game.seats["seat1"].score == 0
    assert game.board[-1] == (current, area, False)
    view = game.view(2)
    assert view["card"]["area"] == area and view["card"]["year"] == game.cards[current].year
    assert [pick["right"] for pick in view["picks"]] == [True, False]
    assert view["awards"] == [{"name": "Player 0", "points": 1}]
    game.advance(3)
    assert game.phase == "place" and game.current != current      # no solves: straight to the next anime


def test_picks_change_until_times_up_and_stay_hidden_until_the_reveal():
    game, _names = make_game()
    to_place(game)
    assert place(game, "seat0", 1)
    assert place(game, "seat0", 2)
    view = game.view(0, "seat1")
    assert view["ballots"][0] == {"name": "Player 0", "voted": True}
    assert view["picks"] == [] and view["own_pick"] is None
    assert game.view(0, "seat0")["own_pick"] == 2
    assert not place(game, "seat0", 8)                  # no such area on three rings
    assert not place(game, "seat0", True)
    game.advance(1)
    assert not place(game, "seat0", 3)                  # time's up
    assert game.picks["seat0"] == 2


def test_the_clock_is_cut_short_once_everyone_has_placed():
    game, names = make_game()
    to_place(game)
    for key in names:
        assert place(game, key, 0, 5)
    assert game.remaining(5) == ALL_IN_SECONDS


def test_an_anime_nobody_placed_still_joins_the_board():
    game, _names = make_game()
    to_place(game)
    current = game.current
    finish_anime(game)
    assert game.board[-1][0] == current
    assert game.phase == "place"


def test_a_right_solve_scores_every_ring_and_ends_the_set_after_the_anime():
    game, _names = make_game()
    to_place(game)
    assert solve(game, "seat2", right_guess(game))
    view = game.view(0)
    assert view["solving"] == ["Player 2"]
    assert game.view(0, "seat2")["own_draft"] == right_guess(game)
    assert game.view(0, "seat0")["own_draft"] is None
    game.advance(1)     # time's up
    game.advance(2)     # the answer
    game.advance(3)     # the solves
    assert game.phase == "solve"
    assert game.seats["seat2"].score == 3
    assert game.view(3)["judged"] == [{"name": "Player 2", "right": True, "points": 3}]
    game.advance(4)
    assert game.phase == "rules"
    assert game.remaining(4) == pytest.approx(rules_seconds(3))
    assert game.rounds == 1
    view = game.view(4)
    assert view["set_end"] == {"reason": "solved", "solvers": ["Player 2"]}
    assert [ring["rule"] for ring in view["rings"]] == right_guess(game)
    assert view["judged"][0]["marks"] == [True, True, True]
    assert view["playing"] == game.last_card
    game.advance(5)
    assert game.phase == "recap" and game.remaining(5) == RECAP_SECONDS
    assert game.view(5)["standings"][0]["round_points"] == 3
    game.advance(6)
    assert game.phase == "board" and game.set_index == 2


@pytest.mark.parametrize("rings", (2, 3))
def test_player_rules_follow_the_reveal_beats_and_marks_wait_for_the_last_rule(rings):
    game, _names = make_game(rings=rings)
    to_place(game)
    assert solve(game, "seat0", right_guess(game))
    finish_anime(game, now=10)
    assert game.phase == "rules"
    for index in range(rings):
        beat = 10 + RULE_AT + index * RULE_STEP
        revision = game.revision
        game.tick(beat - .01)
        before = game.player_view(beat - .01, "seat0")
        assert game.revision == revision
        assert [ring["rule"] for ring in before["rings"]] == right_guess(game)[:index] + [None] * (rings - index)
        assert before["judged"] == [] and before["own_solve"]["marks"] is None

        game.tick(beat + .01)
        after = game.player_view(beat + .01, "seat0")
        assert game.revision != revision
        assert [ring["rule"] for ring in after["rings"]] == right_guess(game)[:index + 1] + [None] * (rings - index - 1)
    assert after["judged"][0]["marks"] == after["own_solve"]["marks"] == [True] * rings


def test_pausing_between_rules_holds_the_next_web_reveal_until_the_clock_resumes():
    game, _names = make_game()
    to_place(game)
    assert solve(game, "seat0", right_guess(game))
    finish_anime(game)
    game.tick(.7)
    game.pause(.8)
    game.tick(10)
    paused = game.player_view(10, "seat1")
    assert [ring["rule"] for ring in paused["rings"]] == right_guess(game)[:1] + [None, None]
    game.pause(10)
    game.tick(10.8)
    resumed = game.player_view(10.8, "seat1")
    assert [ring["rule"] for ring in resumed["rings"]] == right_guess(game)[:2] + [None]


def test_everyone_who_solves_on_the_same_anime_is_judged_alike():
    game, _names = make_game()
    to_place(game)
    assert solve(game, "seat0", right_guess(game))
    assert solve(game, "seat1", right_guess(game))
    assert solve(game, "seat2", wrong_guess(game))
    finish_anime(game)
    assert game.phase == "rules"
    assert game.seats["seat0"].score == game.seats["seat1"].score == 3
    assert game.seats["seat2"].score == 0
    assert game.set_end["solvers"] == ["Player 0", "Player 1"]


def test_a_wrong_solve_uses_it_up_and_the_set_goes_on():
    game, _names = make_game()
    to_place(game)
    assert solve(game, "seat0", wrong_guess(game))
    finish_anime(game)
    assert game.phase == "place"
    assert game.seats["seat0"].score == 0
    assert game.view(0)["used"] == ["Player 0"]
    view = game.view(0, "seat0")
    assert not view["can_solve"] and view["can_pick"]
    assert view["own_solve"] == {"guess": wrong_guess(game), "right": False, "marks": None}     # which ring: later
    assert not solve(game, "seat0", right_guess(game))


def test_the_set_ends_once_everyone_has_used_their_solve():
    game, names = make_game()
    to_place(game)
    for key in names:
        assert solve(game, key, wrong_guess(game))
    finish_anime(game)
    assert game.phase == "rules" and game.set_end["reason"] == "solves"


def test_a_solve_changes_or_comes_back_until_times_up():
    game, _names = make_game()
    to_place(game)
    assert solve(game, "seat0", wrong_guess(game))
    assert solve(game, "seat0", right_guess(game))
    assert solve(game, "seat0", None)
    assert "seat0" not in game.drafts
    assert solve(game, "seat0", right_guess(game))
    game.advance(1)
    assert not solve(game, "seat0", None)
    assert game.judging == ["seat0"]


def test_a_solve_must_pick_a_listed_rule_for_every_ring():
    game, _names = make_game()
    to_place(game)
    assert not solve(game, "seat0", right_guess(game)[:2])
    assert not solve(game, "seat0", ["Nonsense"] + right_guess(game)[1:])
    assert not solve(game, "seat0", "Starts with A–M")
    hard = [rule.text for rule in overlap_rules.LISTS["title"][2]]
    assert not solve(game, "seat0", [hard[0]] + right_guess(game)[1:])     # not on this ring's list
    assert game.drafts == {}


def test_the_deck_running_out_ends_the_set():
    game, _names = make_game()
    to_place(game)
    for _ in range(DECK - CLUES):
        finish_anime(game)
    assert game.phase == "rules" and game.set_end["reason"] == "deck"
    assert len(game.board) == DECK


def test_the_game_ends_after_its_sets_once_the_rules_are_shown():
    game, _names = make_game(sets=1)
    to_place(game)
    assert solve(game, "seat0", right_guess(game))
    finish_anime(game)
    assert game.phase == "rules"
    assert game.view(0)["last_turn"]
    game.advance(1)
    assert game.phase == "finished"


def test_the_hosts_end_after_shows_the_rules_after_this_anime():
    game, _names = make_game()
    to_place(game)
    game.request_end_after_round(0)
    finish_anime(game)
    assert game.phase == "rules" and game.set_end["reason"] == "host"
    game.advance(1)
    assert game.phase == "finished"


def test_the_hosts_end_on_a_new_board_ends_the_game():
    game, _names = make_game()
    game.request_end_after_round(0)
    game.advance(1)
    assert game.phase == "finished"


def test_two_rings_take_two_of_the_types():
    game, _names = make_game(rings=2)
    assert len(game.rules) == 2 and len(game.view(0)["rings"]) == 2
    to_place(game)
    assert not place(game, "seat0", 4)
    assert place(game, "seat0", 3)


def test_level_settings_pick_each_rings_list():
    game, _names = make_game(title_level=3, year_level=1, tag_level=3)
    assert [rule.level for rule in game.rules] == [2, 0, 2]
    assert all(ring["level"] == level for ring, level in zip(game.view(0)["rings"], ("Hard", "Easy", "Hard")))


def test_random_rings_are_balanced_to_average_medium_and_vary():
    game, _names = make_game()
    play, kinds = game.play, ["title", "year", "tag"]
    rng = random.Random(1)
    last, boards = None, []
    for _ in range(40):
        levels = overlap_rules.balanced_levels(play, kinds, [None, None, None], rng, last)
        assert sorted(levels) in ([0, 1, 2], [1, 1, 1])     # one each of Easy, Medium and Hard, or all Medium
        assert list(zip(kinds, levels)) != last             # never the same mix twice in a row
        last = list(zip(kinds, levels))
        boards.append(tuple(levels))
    assert len(set(boards)) == 7
    for _ in range(10):         # a fixed ring counts: the random ones make up the rest
        title, year, tag = overlap_rules.balanced_levels(play, kinds, [0, None, None], rng)
        assert title == 0 and {year, tag} == {1, 2}
        assert sorted(overlap_rules.balanced_levels(play, kinds[:2], [None, None], rng)) in ([0, 2], [1, 1])
    assert overlap_rules.balanced_levels(play, kinds, [2, 2, None], rng) == [2, 2, 0]     # as near as it can get


def test_the_next_set_draws_new_rules():
    game, _names = make_game()
    first = right_guess(game)
    first_levels = [rule.level for rule in game.rules]
    to_place(game)
    assert solve(game, "seat0", first)
    finish_anime(game)
    game.advance(1)
    game.advance(2)
    assert game.phase == "board"
    assert not set(first) & set(right_guess(game))
    assert not set(game.deck) & {card for card, _area, _clue in game.board}
    assert [rule.level for rule in game.rules] != first_levels      # the random rings take a new mix


def test_players_get_the_board_as_ids_and_ask_for_its_details():
    game, _names = make_game()
    to_place(game)
    first, _area, _clue = game.board[0]
    assert game.view(0, "seat0")["board"][0] == f"{first}:{game.board[0][1]}c"     # a clue
    assert {"title", "cover", "year", "tags"} <= set(game.view(0)["board"][0])
    info = game.card_info("seat0", "board")
    assert info["set"] == 1 and set(info["cards"]) == {card for card, _area, _clue in game.board}
    detail = info["cards"][first]
    assert detail["year"] == game.cards[first].year
    assert detail["tags"] == overlap_rules.shown_tags(game.cards[first], game.lists[2])
    assert set(game.card_info("seat0", first)["cards"]) == {first}
    assert game.card_info("seat0", game.current) is None        # not on the board yet


def test_everyone_leaving_waits_and_the_same_set_carries_on():
    game, names = make_game()
    to_place(game)
    rules = right_guess(game)
    finish_anime(game)
    game.synchronize_players({}, 1)
    finish_anime(game, 2)
    assert game.phase == "waiting"
    game.synchronize_players(names, 3)
    assert game.phase == "place" and right_guess(game) == rules and game.set_index == 1


def test_a_solo_player_can_play():
    game, _names = make_game(players=1)
    to_place(game)
    assert game.phase == "place"
    assert place(game, "seat0", right_area(game))


def test_records_for_the_session_log():
    game, _names = make_game()
    to_place(game)
    assert place(game, "seat0", right_area(game))
    assert solve(game, "seat1", right_guess(game))
    game.advance(1)
    game.advance(2)
    record = game.turn_record()
    assert record["right"] == ["Player 0"]
    assert record["area"] == area_name(game.kinds, right_area(game))
    assert record["anime"]["title"] == game.cards[game.current].title
    game.advance(3)
    game.advance(4)
    assert game.phase == "rules"
    record = game.set_record()
    assert record["reason"] == "solved"
    assert record["solves"] == [{"name": "Player 1", "guess": right_guess(game), "rings_right": 3, "right": True,
                                 "on": 1}]


def test_area_names():
    kinds = ["title", "year", "tag"]
    assert area_name(kinds, 0) == "Outside"
    assert area_name(kinds, 1) == "Title only"
    assert area_name(kinds, 5) == "Title + Tag"
    assert area_name(kinds, 7) == "All three"
