import random
from collections import Counter

from _app_scripts.queue_round.party_game import ALL_IN_SECONDS, RECAP_SECONDS
from _app_scripts.queue_round.plot_points_words import load_words
from _app_scripts.queue_round.vibe_check_game import DONE, REVEAL_BETWEEN, REVEAL_INTRO, REVEAL_SUMMARY, Card, Game, Settings


WORDS = load_words("""
[Test]
Cozy | cosy
Dark
Epic
Rainy Day
Love
""")


def card(index, tier=None, series=None, title=None):
    name = f"anime{index}"
    return Card(f"mal:{index}", title or f"Anime {index}", f"https://example.com/{index}.png",
                frozenset({f"series:{series or name}"}), (), (f"{name}-OP1.webm",), f"{name}-OP1.webm",
                index % 3 if tier is None else tier)


def make_game(players=4, start=True, seed=3, cards=30, deck=None, words=WORDS, past=None, **settings):
    game = Game(deck or [card(index) for index in range(cards)], Settings(**settings), words=words,
                rng=random.Random(seed), past=past)
    names = {f"seat{i}": f"Player {i}" for i in range(players)}
    game.synchronize_players(names, 0)
    if start:
        game.advance(0)         # the host starts: the countdown
        game.advance(0)         # ...skipped
    return game, names


def act(game, key, choice, now=1):
    return game.submit(key, {"game": game.id, "turn": game.turn, "phase": game.phase, "choice": choice}, now)


def pick(game, key, *places, now=1):
    for place in places:
        assert act(game, key, str(place), now)


def reveal_all(game, now=100):
    """Run the clock out on the picking and through every reveal, to the round scores."""
    game.advance(now)
    while game.phase == "reveal":
        game.advance(now)


# ── the board ─────────────────────────────────────────────────────────────
def test_a_round_deals_a_word_and_a_board_of_the_set_size():
    game, _ = make_game(size=12)
    assert game.phase == "pick"
    assert game.word in {word.text for word in WORDS}
    assert len(game.board) == 12 and len(set(game.board)) == 12
    assert game.timer_duration == 75


def test_the_board_takes_the_popularity_groups_in_turn():
    game, _ = make_game(size=15)
    assert Counter(game.cards[card_id].tier for card_id in game.board) == {0: 5, 1: 5, 2: 5}


def test_one_anime_per_franchise_on_a_board():
    deck = [card(index, series=f"s{index // 2}") for index in range(40)]     # two of each franchise
    game, _ = make_game(deck=deck, size=15)
    franchises = [next(iter(game.cards[card_id].franchises)) for card_id in game.board]
    assert len(set(franchises)) == 15


def test_no_anime_with_the_word_in_its_title():
    deck = [card(index) for index in range(20)] + [card(100 + index, title=f"Cozy Camp {index}") for index in range(10)]
    words = load_words("[Test]\nCozy | cosy\n")
    for seed in range(5):
        game, _ = make_game(deck=deck, words=words, size=15, seed=seed)
        assert not any(game.cards[card_id].title.startswith("Cozy") for card_id in game.board)


def next_round(game, now):
    """Play a round through (two players picking the first cover) and start the next."""
    pick(game, "seat0", 0, now=now)
    pick(game, "seat1", 0, now=now)
    reveal_all(game, now + 100)
    game.advance(now + 200)
    assert game.phase == "pick"
    return now + 201


def test_each_round_the_oldest_row_flips_to_new_anime_in_place():
    game, _ = make_game(size=14, cards=60)
    first = list(game.board)
    now = next_round(game, 1)
    second = list(game.board)
    changed = [place for place in range(14) if first[place] != second[place]]
    assert len(changed) == 7
    assert not set(second[place] for place in changed) & set(first)       # new anime, not reshuffled ones
    assert set(game.replaced) == set(changed) and all(game.replaced[place] == first[place] for place in changed)
    next_round(game, now)
    third = list(game.board)
    changed_again = [place for place in range(14) if second[place] != third[place]]
    assert sorted(changed_again) == sorted(set(range(14)) - set(changed))     # the rows take turns


def test_the_word_changes_every_round():
    game, _ = make_game(cards=60)
    first = game.word
    next_round(game, 1)
    assert game.word != first


def test_swap_setting_keeps_or_replaces_the_board():
    game, _ = make_game(size=10, cards=60, swap=0)
    first = list(game.board)
    next_round(game, 1)
    assert game.board == first and not game.replaced
    game, _ = make_game(size=10, cards=60, swap=10)
    first = list(game.board)
    next_round(game, 1)
    assert not set(game.board) & set(first)


def test_new_anime_come_from_franchises_not_dealt_yet():
    game, _ = make_game(size=10, cards=60)
    first = set(game.board)
    next_round(game, 1)
    new = set(game.board) - first
    franchises = [next(iter(game.cards[card_id].franchises)) for card_id in game.board]
    assert len(new) == 7 and len(set(franchises)) == 10


def test_the_popularity_mix_stays_even_as_rows_change():
    game, _ = make_game(size=12, cards=90)
    now = 1
    for _ in range(4):
        counts = Counter(game.cards[card_id].tier for card_id in game.board)
        assert max(counts.values()) - min(counts.values()) <= 1, counts
        now = next_round(game, now)


def test_no_word_that_a_staying_anime_has_in_its_title():
    words = load_words("[Test]\nCozy\nDark\n")
    deck = [card(index) for index in range(30)] + [card(100, title="Dark Gathering")]
    game, _ = make_game(deck=deck, words=words, size=10, swap=5, seed=1)
    now, dark_rounds = 1, 0
    for _ in range(8):
        titles = [game.cards[card_id].title for card_id in game.board]
        if game.word == "Dark":
            dark_rounds += 1
            assert "Dark Gathering" not in titles
        now = next_round(game, now)
    assert dark_rounds


def test_the_screen_gets_the_replaced_anime_to_flip_and_players_dont():
    game, _ = make_game(size=10, cards=60)
    now = next_round(game, 1)
    assert set(game.view(now)["replaced"]) == set(game.replaced)
    assert "replaced" not in game.view(now, "seat0")


def test_a_small_playlist_deals_a_smaller_board():
    game, _ = make_game(cards=9, size=15)
    assert len(game.board) == 9


def test_words_and_anime_go_into_the_history():
    game, _ = make_game(size=10)
    assert f"word:{game.word.casefold()}" in game.used_keys
    assert set(game.board) <= set(game.used_keys)


def test_fresh_words_come_first():
    past = {f"word:{word.text.casefold()}": 1 for word in WORDS if word.text != "Love"}
    game, _ = make_game(past=past)
    assert game.word == "Love"


# ── picking ───────────────────────────────────────────────────────────────
def test_tapping_picks_and_tapping_again_drops():
    game, _ = make_game()
    pick(game, "seat0", 3, 5)
    assert game.picks["seat0"] == [3, 5]
    pick(game, "seat0", 3)
    assert game.picks["seat0"] == [5]
    pick(game, "seat0", 5)
    assert "seat0" not in game.picks


def test_no_more_than_the_most_picks():
    game, _ = make_game(most=2)
    pick(game, "seat0", 0, 1)
    assert not act(game, "seat0", "2")
    assert game.picks["seat0"] == [0, 1]


def test_a_bad_choice_is_refused_and_leaves_nothing_behind():
    game, _ = make_game(size=10)
    assert not act(game, "seat0", "10")
    assert not act(game, "seat0", "x")
    assert not act(game, "seat0", DONE)         # nothing picked to lock in
    assert "seat0" not in game.picks


def test_changing_a_pick_after_locking_in_unlocks():
    game, _ = make_game()
    pick(game, "seat0", 0)
    assert act(game, "seat0", DONE)
    assert "seat0" in game.done
    pick(game, "seat0", 1)
    assert "seat0" not in game.done


def test_everyone_locked_in_cuts_the_clock():
    game, _ = make_game(players=3)
    for key in ("seat0", "seat1", "seat2"):
        pick(game, key, 0)
        act(game, key, DONE, now=10)
    assert game.deadline == 10 + ALL_IN_SECONDS


def test_picks_close_when_time_is_up():
    game, _ = make_game()
    assert not act(game, "seat0", "0", now=game.deadline)


def test_a_late_joiner_plays_while_picks_are_open():
    game, names = make_game()
    game.synchronize_players({**names, "late": "Late"}, 5)
    assert act(game, "late", "0", now=5)
    assert not game.view(5, "late")["joined_late"]


def test_fewer_than_two_pickers_skips_the_round():
    game, _ = make_game()
    pick(game, "seat0", 0)
    game.advance(100)
    assert game.phase == "pick" and game.turn == 2 and game.rounds == 0
    assert "fewer than two" in game.skip_note


# ── the reveal and scoring ────────────────────────────────────────────────
def test_shared_picks_score_and_lone_picks_lose():
    game, _ = make_game(players=3)
    pick(game, "seat0", 0, 1)
    pick(game, "seat1", 0, 2)
    pick(game, "seat2", 3)
    reveal_all(game)
    assert game.phase == "recap"
    assert {key: game.results[key] for key in ("seat0", "seat1", "seat2")} == {"seat0": 0, "seat1": 0, "seat2": -1}
    assert {key: game.seats[key].score for key in ("seat0", "seat1", "seat2")} == {"seat0": 0, "seat1": 0, "seat2": -1}


def test_the_points_settings_count():
    game, _ = make_game(players=3, shared=2, lone=3)
    pick(game, "seat0", 0, 1)
    pick(game, "seat1", 0)
    reveal_all(game)
    assert game.seats["seat0"].score == 2 - 3
    assert game.seats["seat1"].score == 2


def test_only_picked_covers_are_revealed_one_at_a_time_each_scoring_as_it_shows():
    from _app_scripts.queue_round.vibe_check import Session

    game, _ = make_game(players=3, reveal=5)
    session = Session.__new__(Session)
    pick(game, "seat0", 0, 1)
    pick(game, "seat1", 0)
    game.advance(100)
    assert game.phase == "reveal" and game.reveal_stage == "intro" and game.timer_duration == REVEAL_INTRO
    assert {reveal.card for reveal in game.reveals} == {game.board[0], game.board[1]}
    assert game.awards == []        # nothing given out before a cover is shown
    assert session._info_card(game.view(100)) is None
    for key in (None, "seat0", "seat2"):
        intro = game.view(100, key)
        assert intro["reveal_count"] == 2
        assert all("picked" not in card and "pickers" not in card for card in intro["board"])
    game.advance(101)
    assert game.reveal_stage == "card" and game.timer_duration == 5
    first = game.reveals[0]
    assert game.view(101)["playing"] == first.card
    assert session._info_card(game.view(101)) == first.card
    assert len(game.awards) == len(first.awards)
    game.advance(106)
    assert game.reveal_stage == "board" and game.timer_duration == REVEAL_BETWEEN
    assert game.reveal_index == 0 and len(game.awards) == len(first.awards)
    view = game.view(106)
    assert view["playing"] == first.card and view["current"] is None
    assert session._info_card(view) == first.card
    assert [card["id"] for card in view["board"] if card.get("pickers")] == [first.card]
    assert [card["id"] for card in view["board"] if "picked" in card] == [first.card]
    assert [card["id"] for card in game.view(106, "seat2")["board"] if "picked" in card] == [first.card]
    game.tick(108)
    assert game.reveal_stage == "board"
    game.tick(108.5)
    assert game.reveal_stage == "card" and game.reveal_index == 1
    game.advance(113.5)
    assert game.reveal_stage == "summary" and game.timer_duration == REVEAL_SUMMARY
    assert [card["picked"] for card in game.view(113.5)["board"]] == [True, True] + [False] * 12
    assert session._info_card(game.view(119)) == game.reveals[-1].card
    game.advance(119.5)
    assert game.phase == "recap" and game.timer_duration == RECAP_SECONDS
    assert session._info_card(game.view(119.5)) is None


def test_the_reveal_order_is_shuffled():
    orders = set()
    for seed in range(8):
        game, _ = make_game(players=3, seed=seed)
        pick(game, "seat0", 0, 1, 2)
        pick(game, "seat1", 0, 1, 2)
        game.advance(100)
        orders.add(tuple(game.board.index(reveal.card) for reveal in game.reveals))
    assert len(orders) > 1


def test_ending_mid_reveal_still_scores_every_pick():
    game, _ = make_game(players=3)
    pick(game, "seat0", 0, 1)
    pick(game, "seat1", 0)
    game.advance(100)
    game.advance(101)       # the first cover
    game.finish(102)
    assert game.phase == "finished"
    assert game.seats["seat0"].score == 0 and game.seats["seat1"].score == 1


def test_the_spotlight_shows_who_picked_it():
    game, _ = make_game(players=3)
    pick(game, "seat0", 4)
    pick(game, "seat1", 4)
    game.advance(100)
    game.advance(101)
    current = game.view(101)["current"]
    assert current["place"] == 4 and current["pickers"] == ["Player 0", "Player 1"] and current["points"] == 1


def test_picks_stay_secret_until_the_reveal():
    game, _ = make_game(players=3)
    pick(game, "seat0", 4)
    view = game.view(2, "seat1")
    assert view["own_picks"] == [] and not any("pickers" in card for card in view["board"])
    assert game.view(2, "seat0")["own_picks"] == [4]


def test_a_round_limit_ends_the_game():
    game, _ = make_game(players=3, rounds=1)
    pick(game, "seat0", 0)
    pick(game, "seat1", 0)
    reveal_all(game)
    game.advance(200)
    assert game.phase == "finished"


def test_the_round_is_logged():
    game, _ = make_game(players=3)
    pick(game, "seat0", 0, 1)
    pick(game, "seat1", 0)
    reveal_all(game)
    record = game.turn_record()
    assert record["word"] == game.word and record["turn"] == 1
    assert record["points"] == {"Player 1": 1}         # Player 0's +1 and −1 make 0
    assert sorted(len(row["by"]) for row in record["picked"]) == [1, 2]
