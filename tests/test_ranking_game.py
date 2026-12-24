import random

import pytest

from _app_scripts.queue_round.party_game import ALL_IN_SECONDS, RECAP_SECONDS, START_SECONDS
from _app_scripts.queue_round.ranking_game import (
    FIRST, LOCKED_SECONDS, WHERE, WHICH, Card, Game, Settings, board_mix, borda, ordinal, tie_groups,
)
from _app_scripts.queue_round.ranking_prompts import PROMPTS


# Twelve anime in eleven franchises (the two Naruto ones share one): 6 well known, 3 middling, 3 obscure.
ANIME = [
    ("mal:20", "Naruto", "series:naruto", 0), ("mal:1735", "Naruto Shippuden", "series:naruto", 0),
    ("mal:21", "One Piece", "series:one piece", 0), ("mal:16498", "Attack on Titan", "series:aot", 0),
    ("mal:50265", "Spy x Family", "series:spy", 0), ("mal:52991", "Frieren", "series:frieren", 0),
    ("mal:5680", "K-On!", "series:k-on", 1), ("mal:918", "Gintama", "series:gintama", 1),
    ("mal:2167", "Clannad", "series:clannad", 1),
    ("mal:1", "Obscure One", "series:one", 2), ("mal:2", "Obscure Two", "series:two", 2),
    ("mal:3", "Obscure Three", "series:three", 2),
]
SMALL_PROMPTS = {"A": ("a1", "a2", "a3"), "B": ("b1", "b2"), "C": ("c1",)}


def cards():
    return [Card(card_id, title, f"https://example.com/{index}.png", frozenset({franchise, card_id}),
                 (f"{title}-OP1.webm",), metadata_entry=f"{title}-OP1.webm", tier=tier, rank=index)
            for index, (card_id, title, franchise, tier) in enumerate(ANIME)]


def make_game(players=4, start=True, seed=3, prompts=None, **settings):
    game = Game(cards(), Settings(**settings), prompts=prompts, rng=random.Random(seed))
    names = {f"seat{i}": f"Player {i}" for i in range(players)}
    game.synchronize_players(names, 0)
    if start:
        game.advance(0)         # the host starts: the countdown
        game.advance(START_SECONDS)
    return game, names


def act(game, key, now=1, **fields):
    return game.submit(key, {"game": game.id, "turn": game.turn, "phase": game.phase, **fields}, now)


def rank(game, key, order, now=1, choice="submit"):
    return act(game, key, now, choice=choice, clue=",".join(str(anime) for anime in order))


def answer(game, key, value, now=1, number=None):
    number = len(game.questions) if number is None else number
    return act(game, key, now, choice=str(value), question=str(number))


def lock(game, ballots, now=2):
    """Everyone in ballots submits; time's up on the rankings."""
    for key, order in ballots.items():
        assert rank(game, key, order, now)
    game.advance(game.deadline)
    return game.deadline


def ask(game, now):
    """The next question goes up."""
    assert game.phase in ("locked", "reveal")
    game.advance(now)
    assert game.phase == "question"
    return game.questions[-1]


# ── the scoring arithmetic ────────────────────────────────────────────────
def test_the_board_mix_scales_with_its_size_and_always_adds_up():
    assert board_mix(8) == [5, 2, 1]
    for size in range(3, 13):
        assert sum(board_mix(size)) == size
    assert board_mix(5)[2] == 1         # even a small board gets one obscure anime


def test_borda_scores_first_highest_and_unranked_nothing():
    assert borda([[0, 1], [1, 2]], 4) == [2, 3, 1, 0]
    assert tie_groups([2, 3, 1, 0]) == [({1}, 1, 1), ({0}, 2, 2), ({2}, 3, 3), ({3}, 4, 4)]
    assert tie_groups([3, 3, 1, 0, 0]) == [({0, 1}, 1, 2), ({2}, 3, 3), ({3, 4}, 4, 5)]
    assert [ordinal(n) for n in (1, 2, 3, 4, 11, 12, 13, 21, 22)] == \
        ["1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st", "22nd"]


# ── dealing ───────────────────────────────────────────────────────────────
def test_a_round_deals_distinct_franchises_in_the_mix_and_a_prompt():
    for seed in range(10):
        game, _ = make_game(seed=seed)
        assert game.phase == "rank" and game.size == 8 and game.k == 6
        franchises = [next(iter(game.cards[card_id].franchises - {card_id})) for card_id in game.board]
        assert len(set(franchises)) == 8
        tiers = sorted(game.cards[card_id].tier for card_id in game.board)
        assert tiers == [0] * 5 + [1] * 2 + [2]
        assert game.prompt in game.groups_of
        assert f"prompt:{game.prompt}" in game.used_keys and set(game.board) <= set(game.used_keys)


def test_prompts_never_come_from_the_same_group_twice_running():
    game, names = make_game(prompts=SMALL_PROMPTS, players=2, seed=1)
    seen = []
    for _ in range(12):
        seen.append(game.prompt)
        game._next_turn(game.deadline)      # the next round starts
    groups = [game.groups_of[prompt] for prompt in seen]
    assert all(a != b for a, b in zip(groups, groups[1:]))
    assert set(seen) == set(game.groups_of)     # every prompt comes round


def test_the_real_prompt_pool_is_varied_and_unique():
    texts = [text for texts in PROMPTS.values() for text in texts]
    assert len(PROMPTS) >= 5 and len(texts) == len(set(texts)) >= 90
    assert all(0 < len(text) <= 60 for text in texts)


# ── ranking ───────────────────────────────────────────────────────────────
def test_a_draft_can_be_short_but_a_submission_needs_every_place():
    game, _ = make_game()
    assert rank(game, "seat0", [3, 1], choice="draft")
    assert game.ballots["seat0"] == [3, 1] and "seat0" not in game.submitted
    assert not rank(game, "seat0", [3, 1])                      # submit: needs 6
    assert not rank(game, "seat0", [3, 1, 3, 0, 2, 4])          # an anime twice
    assert not rank(game, "seat0", [3, 1, 8, 0, 2, 4])          # off the board
    assert not rank(game, "seat0", [0, 1, 2, 3, 4, 5, 6])       # too many
    assert not act(game, "seat0", choice="submit", clue="a,b")
    assert not act(game, "seat0", choice="maybe", clue="0")
    assert rank(game, "seat0", [3, 1, 5, 0, 2, 4])
    assert "seat0" in game.submitted and game.view(1, "seat0")["own_submitted"]
    assert rank(game, "seat0", [3, 1], choice="draft")          # changed: no longer submitted
    assert "seat0" not in game.submitted


def test_a_draft_alone_does_not_push_to_everyone():
    game, _ = make_game()
    revision = game.revision
    assert rank(game, "seat0", [3, 1], choice="draft")
    assert game.revision == revision
    assert rank(game, "seat0", [3, 1, 5, 0, 2, 4])
    assert game.revision > revision


def test_the_clock_cuts_short_once_everyone_has_submitted():
    game, names = make_game(players=3)
    deadline = game.deadline
    for key in names:
        assert rank(game, key, [0, 1, 2, 3, 4, 5], now=5)
    assert game.deadline == pytest.approx(game._clock(5) + ALL_IN_SECONDS) and game.deadline < deadline
    game.advance(game.deadline)
    assert game.phase == "locked"


def test_an_unfinished_ranking_does_not_count_and_too_few_skip_the_round():
    game, _ = make_game(players=3)
    turn = game.turn
    assert rank(game, "seat0", [0, 1, 2, 3, 4, 5])
    assert rank(game, "seat1", [0, 1, 2], choice="draft")
    game.advance(game.deadline)
    assert game.skip_note == "Round skipped: fewer than two players finished a ranking."
    assert game.rounds == 0
    assert game.phase == "rank" and game.turn == turn + 1      # straight on to the next round


def test_a_complete_ranking_still_a_draft_at_times_up_counts():
    game, _ = make_game(players=3)
    assert rank(game, "seat0", [0, 1, 2, 3, 4, 5])
    assert rank(game, "seat1", [5, 4, 3, 2, 1, 0], choice="draft")
    assert rank(game, "seat2", [0, 1], choice="draft")
    game.advance(game.deadline)
    assert game.phase == "locked" and game.counted == 2
    assert game.view(game.deadline, "seat1")["own_counted"] and not game.view(game.deadline, "seat2")["own_counted"]


def test_late_rankings_are_refused():
    game, _ = make_game()
    assert not rank(game, "seat0", [0, 1, 2, 3, 4, 5], now=game.deadline)


# ── questions ─────────────────────────────────────────────────────────────
def test_the_plan_alternates_between_the_two_question_forms():
    for seed in range(20):
        game, _ = make_game(seed=seed)
        lock(game, {"seat0": [0, 1, 2, 3, 4, 5], "seat1": [1, 0, 2, 3, 5, 4]})
        plan = list(game.plan)
        assert len(plan) == 4 and set(plan) == {WHICH, WHERE}
        assert all(first != second for first, second in zip(plan, plan[1:]))


def test_a_small_board_asks_fewer_questions_so_the_last_is_never_forced():
    game, _ = make_game(offered=6, ranked=4)
    lock(game, {"seat0": [0, 1, 2, 3], "seat1": [1, 0, 2, 3]})
    assert len(game.plan) == 2 and set(game.plan) == {WHICH, WHERE}
    game, _ = make_game(offered=5, ranked=3)
    lock(game, {"seat0": [0, 1, 2], "seat1": [1, 0, 2]})
    assert len(game.plan) == 1 and game.plan[0] in (WHICH, WHERE)


def play_questions(game, now, pick=lambda question, options: options[0]):
    """Every player answers each question with pick; returns the time once the final ranking starts."""
    while game.phase in ("locked", "question", "reveal"):
        if game.phase == "question":
            question = game.questions[-1]
            for key in game._active():
                assert answer(game, key, pick(question, game._options(question)), now)
        now = game.deadline
        game.advance(now)
    return now


def test_first_place_can_be_asked_at_any_point_or_revealed_in_the_final_fill():
    seen = set()
    for seed in range(30):
        game, _ = make_game(seed=seed)
        rng = random.Random(seed)
        ballots = {key: rng.sample(range(8), 6) for key in ("seat0", "seat1", "seat2")}
        now = lock(game, ballots)
        play_questions(game, now, pick=lambda question, options: rng.choice(options))
        places = [question.place for question in game.questions]
        assert len(set(places)) == 4
        if 1 in places:
            seen.add(places.index(1))
        else:
            seen.add("final")
            assert any(place == 1 for place, _ in game.fill)
    assert seen == {0, 1, 2, 3, "final"}


def test_where_answers_include_first_place_and_can_reveal_it():
    game, _ = make_game(seed=5)
    now = lock(game, {"seat0": [0, 1, 2, 3, 4, 5], "seat1": [0, 2, 1, 3, 4, 5]})
    game.plan = [WHERE, FIRST]
    game.rng.choice = lambda options: options[0]
    question = ask(game, now)
    assert question.kind == WHERE and question.anime == 0 and game._options(question) == list(range(1, 9))
    assert answer(game, "seat0", 1, now)
    assert answer(game, "seat0", 2, now)
    assert answer(game, "seat0", 3, now)            # answers can change until time's up
    assert question.answers["seat0"] == 3
    assert answer(game, "seat1", 1, now)
    game.advance(game.deadline)
    assert game.placed[1] == 0 and game.results == {"seat1": 1}


def test_a_stale_question_number_is_refused():
    game, _ = make_game()
    now = lock(game, {"seat0": [0, 1, 2, 3, 4, 5], "seat1": [0, 1, 2, 3, 5, 4]})
    ask(game, now)
    game.advance(game.deadline)
    now = game.deadline
    ask(game, now)
    assert not answer(game, "seat0", game._options(game.questions[-1])[0], now, number=1)
    assert answer(game, "seat0", game._options(game.questions[-1])[0], now, number=2)


def test_everyone_answering_cuts_the_question_short():
    game, names = make_game(players=2)
    now = lock(game, {"seat0": [0, 1, 2, 3, 4, 5], "seat1": [0, 1, 2, 3, 5, 4]})
    question = ask(game, now + LOCKED_SECONDS)
    deadline = game.deadline
    for key in names:
        assert answer(game, key, game._options(question)[0], now + 4)
    assert game.deadline < deadline


def test_a_clear_answer_scores_everyone_who_picked_it():
    game, _ = make_game(players=3)
    now = lock(game, {"seat0": [4, 1, 2, 3, 0, 5], "seat1": [4, 2, 1, 3, 0, 5]})     # 4 is first, alone
    game.plan = [FIRST]
    ask(game, now)
    assert answer(game, "seat0", 4, now) and answer(game, "seat1", 1, now) and answer(game, "seat2", 4, now)
    game.advance(game.deadline)
    question = game.questions[-1]
    assert game.phase == "reveal" and question.anime == 4 and set(question.right) == {"seat0", "seat2"}
    assert game.results == {"seat0": 1, "seat2": 1}
    assert game.view(game.deadline, "seat2")["question"]["got_it"]


def test_a_tie_goes_secretly_to_the_most_picked_and_only_that_side_scores():
    game, _ = make_game(players=4)
    # 0 and 1 tie for first (11 each): a tied group over places 1-2.
    now = lock(game, {"seat0": [0, 1, 2, 3, 4, 5], "seat1": [1, 0, 2, 3, 4, 5]})
    assert game.groups[0] == ({0, 1}, 1, 2)
    game.plan = [FIRST]
    ask(game, now)
    for key, pick in (("seat0", 1), ("seat1", 1), ("seat2", 0), ("seat3", 5)):
        assert answer(game, key, pick, now)
    game.advance(game.deadline)
    assert game.placed[1] == 1
    assert game.results == {"seat0": 1, "seat1": 1}          # 0 was tied for first too, but scores nothing
    view = game.view(game.deadline, "seat2")
    assert view["question"]["right"] == ["Player 0", "Player 1"] and not view["question"]["got_it"]
    assert "groups" not in view and "totals" not in view


def test_a_level_tie_is_a_coin_flip_but_still_only_one_side_scores():
    outcomes = set()
    for seed in range(16):
        game, _ = make_game(players=2, seed=seed)
        now = lock(game, {"seat0": [0, 1, 2, 3, 4, 5], "seat1": [1, 0, 2, 3, 4, 5]})
        game.plan = [FIRST]
        ask(game, now)
        assert answer(game, "seat0", 0, now) and answer(game, "seat1", 1, now)
        game.advance(game.deadline)
        winner = game.placed[1]
        outcomes.add(winner)
        assert game.results == {f"seat{winner}": 1}
    assert outcomes == {0, 1}


def test_a_where_question_into_a_tie_takes_the_most_picked_place():
    game, _ = make_game(players=3)
    # 2 and 3 tie over places 3-4.
    now = lock(game, {"seat0": [0, 1, 2, 3, 4, 5], "seat1": [0, 1, 3, 2, 4, 5]})
    assert ({2, 3}, 3, 4) in game.groups
    game.plan = [WHERE, FIRST]
    game.rng = random.Random(0)
    game.rng.choice = lambda options: 3 if 3 in options else options[0]
    question = ask(game, now)
    assert question.anime == 3
    for key, place in (("seat0", 3), ("seat1", 4), ("seat2", 4)):
        assert answer(game, key, place, now)
    game.advance(game.deadline)
    assert question.place == 4 and game.placed[4] == 3
    assert game.results == {"seat1": 1, "seat2": 1}


def test_which_answers_are_the_hidden_anime_only():
    game, _ = make_game(players=2)
    now = lock(game, {"seat0": [0, 1, 2, 3, 4, 5], "seat1": [0, 1, 2, 3, 5, 4]})
    game.plan = [WHICH, WHICH, FIRST]
    ask(game, now)
    game.advance(game.deadline)
    shown = game.questions[-1].anime
    ask(game, game.deadline)
    assert shown not in game._options(game.questions[-1])
    assert not answer(game, "seat0", shown, game.deadline)


# ── the final ranking ─────────────────────────────────────────────────────
def test_the_rest_fills_in_bottom_up_in_borda_order():
    for seed in range(15):
        game, _ = make_game(seed=seed, players=3)
        rng = random.Random(seed)
        ballots = {key: rng.sample(range(8), 6) for key in ("seat0", "seat1", "seat2")}
        now = lock(game, ballots)
        now = play_questions(game, now, pick=lambda question, options: rng.choice(options))
        assert game.phase == "final"
        places = [place for place, _anime in game.fill]
        assert places == sorted(places, reverse=True)
        totals = borda(list(ballots.values()), 8)
        order = [game.placed[place] for place in range(1, 9)]
        assert sorted(order) == list(range(8))
        assert all(totals[a] >= totals[b] for a, b in zip(order, order[1:]))
        tv = game.view(now)
        assert tv["fill"] == [list(step) for step in game.fill]
        assert all(entry["anime"] is None for entry in tv["ranking"] if entry["place"] in places)
        assert all(entry["anime"] is not None for entry in game.view(now, "seat0")["ranking"])


def test_first_places_theme_plays_under_the_final_ranking_and_the_scores():
    from _app_scripts.queue_round.ranking_game import FILL_LEAD, FILL_STEP, FIRST_GROW

    game, _ = make_game(players=2)
    now = lock(game, {"seat0": [0, 1, 2, 3, 4, 5], "seat1": [0, 1, 2, 3, 5, 4]})
    assert game.view(now)["playing"] is None
    now = play_questions(game, now)
    if any(place == 1 for place, _ in game.fill):
        assert game.view(now)["playing"] == game.board[game.questions[-1].anime]
        now += FILL_LEAD + FILL_STEP * (len(game.fill) - 1) + FIRST_GROW + .1
    assert game.view(now)["playing"] == game.board[game.placed[1]]
    game.advance(game.deadline)
    assert game.phase == "recap" and game.view(game.deadline)["playing"] == game.board[game.placed[1]]


def test_unasked_first_place_stays_musically_hidden_until_its_final_spotlight():
    from _app_scripts.queue_round.ranking_game import FILL_LEAD, FILL_STEP, FIRST_GROW

    game, _ = make_game(players=2)
    now = lock(game, {"seat0": [0, 1, 2, 3, 4, 5], "seat1": [0, 1, 2, 3, 5, 4]})
    game.plan = [WHICH]
    game.rng.choice = lambda options: options[-1]
    ask(game, now)
    assert game.questions[-1].place == 8
    game.advance(game.deadline)
    game.advance(game.deadline)
    now = game.clock_start
    spotlight = FILL_LEAD + FILL_STEP * (len(game.fill) - 1) + FIRST_GROW
    assert game.fill[-1][0] == 1 and game.view(now + spotlight - .01)["playing"] == game.board[game.placed[8]]
    assert game.view(now + spotlight + .01)["playing"] == game.board[game.placed[1]]


def test_final_fill_draws_flying_cards_after_the_question_band(monkeypatch):
    from PIL import Image

    from _app_scripts.queue_round.ranking_game import FILL_LEAD, FILL_FLY
    from _app_scripts.queue_round.ranking_stage import Stage

    stage = Stage.__new__(Stage)
    view = {"size": 3, "board": [{"title": name} for name in ("First", "Second", "Third")], "fill": [(2, 1)]}
    area = (10, 20, 600, 450)
    order = []
    monkeypatch.setattr(stage, "_anime_card", lambda _canvas, _rect, card, **_kwargs: order.append(card["title"]))
    monkeypatch.setattr(stage, "_empty_place", lambda *_args: None)

    def panel(*_args):
        order.append("band")
        return (255, 255, 255, 255)

    monkeypatch.setattr(stage, "_panel", panel)
    stage._draw_final(Image.new("RGBA", (640, 480)), view, area, stage._layout(view, area),
                      {1: 0, 3: 2}, FILL_LEAD + FILL_FLY / 2)
    assert order[-2:] == ["band", "Second"]


def test_a_where_question_plays_the_named_anime_and_a_which_plays_the_last_answer():
    game, _ = make_game(players=2)
    now = lock(game, {"seat0": [0, 1, 2, 3, 4, 5], "seat1": [0, 1, 2, 3, 5, 4]})
    game.plan = [WHERE, WHICH, FIRST]
    question = ask(game, now)
    assert game.view(now)["playing"] == game.board[question.anime]
    game.advance(game.deadline)
    assert game.view(game.deadline)["playing"] == game.board[question.anime]
    ask(game, game.deadline)
    assert game.view(game.deadline)["playing"] == game.board[question.anime]    # carries on under the next


def test_the_round_is_logged_once_revealed():
    game, _ = make_game(players=3)
    now = lock(game, {"seat0": [4, 1, 2, 3, 0, 5], "seat1": [4, 2, 1, 3, 0, 5]})
    assert game.turn_record() is None
    now = play_questions(game, now, pick=lambda question, options: options[0])
    assert game.turn_record() is None               # not until the round's over
    game.advance(game.deadline)
    record = game.turn_record()
    assert record["turn"] == 1 and record["prompt"] == game.prompt and record["rankings"] == 2
    assert len(record["ranking"]) == 8 and record["ranking"][0]["title"] == game.cards[game.board[4]].title
    assert "filename" not in record and record["ranking"][0]["entry"].endswith("-OP1.webm")
    assert len(record["questions"]) == 4
    assert [entry["question"] for entry in record["questions"]] == [game.question_text(question) for question in game.questions]
    assert record["points"] == {game.seats[key].name: points for key, points in game.results.items() if points}


def test_the_game_ends_after_the_set_rounds():
    game, _ = make_game(players=2, rounds=1)
    now = lock(game, {"seat0": [0, 1, 2, 3, 4, 5], "seat1": [0, 1, 2, 3, 5, 4]})
    play_questions(game, now)
    game.advance(game.deadline)
    assert game.phase == "recap" and game.view(game.deadline)["last_turn"]
    game.advance(game.deadline + RECAP_SECONDS)
    assert game.phase == "finished"


# ── joining late ──────────────────────────────────────────────────────────
def test_late_players_rank_and_answer_at_once():
    game, names = make_game(players=2)
    names["late"] = "Late"
    game.synchronize_players(names, 3)
    assert game.view(3, "late")["can_rank"]
    assert rank(game, "late", [0, 1, 2, 3, 4, 5], now=3)
    now = lock(game, {"seat0": [0, 1, 2, 3, 4, 5], "seat1": [0, 1, 2, 3, 5, 4]}, now=4)
    assert game.counted == 3
    question = ask(game, now)
    names["later"] = "Later"
    game.synchronize_players(names, now + 1)
    assert game.view(now + 1, "later")["can_answer"]
    assert answer(game, "later", game._options(question)[0], now + 1)
