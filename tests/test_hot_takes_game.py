import random
from collections import Counter

from _app_scripts.queue_round.hot_takes_game import (
    ANSWER_LENGTH, FORFEIT_SECONDS, PROMPTS, STARS, VOTE_GRACE, Card, Game, Settings, clean_answer, matchup_order,
    quoted,
)
from _app_scripts.queue_round.party_game import ALL_IN_SECONDS, RECAP_SECONDS


TITLES = {
    "naruto": ("Naruto", 0), "bleach": ("Bleach", 0), "onepiece": ("One Piece", 0), "aot": ("Attack on Titan", 0),
    "frieren": ("Frieren", 0), "spy": ("Spy x Family", 1), "mob": ("Mob Psycho 100", 1),
    "dorohedoro": ("Dorohedoro", 1), "kaiba": ("Kaiba", 2), "tatami": ("The Tatami Galaxy", 2),
}


def card(name, tier=None):
    title, group = TITLES[name]
    return Card(f"mal:{name}", title, f"https://example.com/{name}.png", (f"{name}-OP1.webm",),
                tier=group if tier is None else tier)


def make_game(players=4, start=True, seed=3, deck=None, past=None, **settings):
    cards = [card(name) for name in (deck or TITLES)]
    game = Game(cards, Settings(**settings), rng=random.Random(seed), past=past)
    names = {f"seat{i}": f"Player {i}" for i in range(players)}
    game.synchronize_players(names, 0)
    if start:
        game.advance(0)         # the host starts: the countdown
        game.advance(0)         # ...skipped
    return game, names


def act(game, key, now=1, **fields):
    return game.submit(key, {"game": game.id, "turn": game.turn, "phase": game.phase, **fields}, now)


def write(game, key, which, text="An answer", now=1, stars=4):
    """An answer sent (with stars, which only a review takes)."""
    return act(game, key, now, choice=str(which), clue=text, stars=stars)


def only(*keys):
    """Settings with only these prompt types on."""
    return {kind.key: kind.key in keys for kind in PROMPTS}


def write_all(game, now=1, skip=()):
    """Everyone writes both their prompts (but the players in skip)."""
    for key in game.ring:
        if key not in skip:
            for which in range(len(game.prompts_of(key))):
                assert write(game, key, which, f"{key} answers {which}", now)


def vote(game, key, letter, now=2):
    return act(game, key, now, card=str(game.current), choice=letter)


def to_votes(game, now=1):
    """Everyone writes, and the first matchup's vote begins; returns when it began."""
    write_all(game, now)
    start = game.deadline
    game.advance(start)
    assert game.phase == "vote"
    return start


def next_round(game, now):
    """Everyone writes, and the round plays out to the next one's writing; returns when that began."""
    turn = game.turn
    write_all(game, now)
    while not (game.phase == "write" and game.turn > turn):
        now = game.deadline
        game.advance(now)
    return now


def side(game, key):
    return "AB"[game.sides.index(key)]


# ── dealing ───────────────────────────────────────────────────────────────────
def open_prompt(game):
    """The prompt dealt to the odd one out, and them."""
    index = next(index for index, prompt in enumerate(game.prompts) if prompt["open"])
    return index, game.prompts[index]["writers"][0]


def test_one_each_in_pairs_and_the_odd_one_out_gets_a_prompt_of_their_own():
    for players in (4, 5, 6, 7, 9, 10):
        game, names = make_game(players=players)
        assert game.phase == "write" and sorted(game.ring) == sorted(names)
        assert len(game.prompts) == (players + 1) // 2
        writes = Counter(key for prompt in game.prompts for key in prompt["writers"])
        assert sorted(writes) == sorted(names) and set(writes.values()) == {1}     # nobody's made to write two
        alone = [prompt for prompt in game.prompts if len(prompt["writers"]) == 1]
        assert len(alone) == players % 2 and all(prompt["open"] and not prompt["bonus"] for prompt in alone)
        assert game.view(1)["bonus_open"] == bool(players % 2)
        for key in names:
            assert [prompt["bonus"] for prompt in game.view(1, key)["prompts"]] == [False]


def test_anyone_done_can_take_on_the_bonus_prompt_first_come_first_served():
    game, _ = make_game(players=5)
    index, alone = open_prompt(game)
    first, second = [key for key in game.ring if key != alone][:2]
    assert game.view(1, first)["bonus_offer"] is None and not act(game, first, choice="take")     # not done yet
    write(game, alone, 0)
    assert game.view(1, alone)["bonus_offer"] is None and not act(game, alone, choice="take")     # their own
    write(game, first, 0)
    write(game, second, 0)
    assert game.view(1, first)["bonus_offer"]["text"] == game.prompt_view(index)["text"]
    assert act(game, first, choice="take")
    assert not act(game, second, choice="take") and game.view(1, second)["bonus_offer"] is None   # taken
    assert not game.view(1)["bonus_open"] and game.prompts[index]["writers"] == [alone, first]
    mine = game.view(1, first)
    assert [prompt["bonus"] for prompt in mine["prompts"]] == [False, True] and mine["can_give_back"]
    assert act(game, first, choice="give_back") and game.view(1, second)["bonus_offer"]     # open again
    assert len(game.prompts_of(first)) == 1 and game.prompts[index]["writers"] == [alone]
    assert act(game, second, choice="take") and write(game, second, 1, "A bonus answer")
    assert not act(game, second, choice="give_back")             # answered: it's theirs


def test_the_bonus_prompt_holds_the_clock_but_never_shows_who_took_it_on():
    game, _ = make_game(players=5, write_least=0, countdown=30)
    _index, alone = open_prompt(game)
    taker = next(key for key in game.ring if key != alone)
    write(game, taker, 0, now=2)
    assert act(game, taker, now=3, choice="take")
    tokens = {player["name"]: player["done"] for player in game.view(3)["players"]}
    assert tokens[game.seats[taker].name]          # their token stays filled in
    for key in game.ring:
        if key != taker:
            write(game, key, 0, now=4)
    assert game.deadline == 4 + 30                  # everyone's own are in, but the bonus answer isn't
    write(game, taker, 1, now=10)
    assert game.deadline == 10 + ALL_IN_SECONDS


def test_whoever_takes_on_the_bonus_prompt_is_never_in_two_matchups_in_a_row():
    for seed in range(20):
        for players in (5, 7):
            game, _ = make_game(players=players, seed=seed)
            _index, alone = open_prompt(game)
            taker = next(key for key in game.ring if key != alone)
            write(game, taker, 0)
            assert act(game, taker, choice="take")
            write_all(game)
            game.advance(game.deadline)
            places = [game.order.index(index) for index in game.prompts_of(taker)]
            assert sorted(game.order) == list(range(len(game.prompts))) and abs(places[0] - places[1]) > 1


def test_a_bonus_prompt_nobody_takes_on_wins_by_default():
    game, _ = make_game(players=5)
    index, alone = open_prompt(game)
    write_all(game)
    while not (game.phase in ("vote", "result") and game.order[game.current] == index):
        game.advance(game.deadline)
    assert game.phase == "result" and game.outcome["winner"] == alone and game.outcome["points"] == {alone: 3}
    matchup = game.view(game.deadline - 1)["matchup"]
    assert matchup["unopposed"] and matchup["forfeit"] and matchup["own"] is None
    empty = next(answer for answer in matchup["answers"] if not answer["text"])
    assert empty["name"] is None and empty["points"] == 0
    assert game.view(game.deadline - 1, alone)["matchup"]["own"] != empty["id"]
    assert list(game.history[-1]["answers"]) == [game.seats[alone].name]


def test_a_round_nobody_writes_in_is_skipped():
    game, _names = make_game()
    turn = game.turn
    game.advance(200)                       # the writing's over, with no answers
    assert game.phase == "write" and game.turn == turn + 1 and game.rounds == 0
    assert game.view(200)["skipped"] == "Round skipped: nobody wrote an answer."
    write_all(game, now=201)
    game.advance(202)
    assert game.phase == "vote" and game.view(202)["skipped"] == ""


def test_the_odd_one_out_goes_round():
    game, names = make_game(players=5)
    now = 1
    for round_ in range(4):
        now = next_round(game, now)
    assert set(game.left_over.values()) == {1} and sorted(game.left_over) == sorted(names)


def test_players_get_the_prompt_types_they_have_had_least_and_not_last_rounds():
    repeats = rounds = seen = 0
    for seed in range(10):
        game, names = make_game(players=6, seed=seed)
        now = 1
        for round_ in range(4):
            now = next_round(game, now)
        for key in names:
            log = game.type_log[key]
            kinds = [kind for _turn, kind in log]
            repeats += sum(first == second for first, second in zip(kinds, kinds[1:]))
            rounds += len(kinds) - 1
            seen += len(set(kinds))
    assert repeats / rounds < .02 and seen / (10 * 6) > 4.2         # five rounds: four or five types each


def test_two_each_everyone_writes_two_and_every_prompt_has_two_writers():
    for players in (4, 5, 7, 10):
        game, names = make_game(players=players, prompts=2)
        assert game.phase == "write" and sorted(game.ring) == sorted(names)
        assert len(game.prompts) == players
        writers = Counter(key for prompt in game.prompts for key in prompt["writers"])
        assert set(writers.values()) == {2}
        for prompt in game.prompts:
            assert len(set(prompt["writers"])) == 2
        for key in names:
            mine = game.prompts_of(key)
            assert len(mine) == 2 and all(key in game.prompts[index]["writers"] for index in mine)


def test_a_round_uses_different_anime_and_well_known_ones_where_needed():
    game, _ = make_game(players=6, prompts=2)
    assert len({prompt["card"] for prompt in game.prompts}) == 6
    for prompt in game.prompts:
        kind = next(kind for kind in PROMPTS if kind.key == prompt["type"])
        if kind.well_known:
            assert game.cards[prompt["card"]].tier < 2       # never an obscure one while others are left


def test_one_players_two_prompts_are_different_kinds():
    for seed in range(10):
        game, names = make_game(players=5, seed=seed, prompts=2)
        for key in names:
            mine = game.prompts_of(key)
            assert len({game.prompts[index]["type"] for index in mine}) == 2


def test_the_prompt_types_setting_and_all_of_them_when_none_are_on():
    game, _ = make_game(**only("review", "never_said"))
    assert {prompt["type"] for prompt in game.prompts} == {"review", "never_said"}
    game, _ = make_game(**only())
    assert game.prompt_types() == [kind.key for kind in PROMPTS]


def test_prompt_kinds_stay_even_through_a_round():
    for seed in range(20):
        for prompts in (1, 2):
            game, _ = make_game(players=10, seed=seed, prompts=prompts)
            counts = Counter(prompt["type"] for prompt in game.prompts)
            assert set(counts.values()) == {prompts}


def test_anime_used_lately_on_the_playlist_come_last():
    past = {f"mal:{name}": age for age, name in enumerate(("naruto", "bleach", "onepiece"), 1)}
    for seed in range(5):
        game, _ = make_game(seed=seed, past=past)
        assert not {prompt["card"] for prompt in game.prompts} & set(past)
        assert set(game.used_keys) == {prompt["card"] for prompt in game.prompts}


def test_matchup_order_goes_round_the_ring_every_other_one():
    assert matchup_order(4) == [0, 2, 1, 3]
    assert matchup_order(5) == [0, 2, 4, 1, 3]
    for count in range(5, 11):
        order = matchup_order(count)
        writers = [{index, (index + 1) % count} for index in order]
        assert sorted(order) == list(range(count))
        assert all(not first & second for first, second in zip(writers, writers[1:]))


# ── answers ───────────────────────────────────────────────────────────────────
def test_answers_are_tidied_and_checked():
    assert clean_answer("  so   much  filler ") == "so much filler"
    assert clean_answer("   ") is None and clean_answer(None) is None
    assert clean_answer("x" * ANSWER_LENGTH) and clean_answer("x" * (ANSWER_LENGTH + 1)) is None


def test_never_said_lines_are_quoted_once():
    assert quoted("I'll stay home today") == "“I'll stay home today”"
    assert quoted("\"Believe it\"") == "\"Believe it\""
    assert quoted("「待って」") == "「待って」"
    assert quoted("\"half") == "“\"half”"


def test_a_writer_can_change_an_answer_and_only_writes_their_own():
    game, _ = make_game()
    assert write(game, "seat0", 0, "first")
    assert write(game, "seat0", 0, "second")
    assert game.answers[(game.prompts_of("seat0")[0], "seat0")] == "second"
    assert not write(game, "seat0", 1)         # one prompt each
    assert not write(game, "seat0", 0, "")
    assert not write(game, "seat0", 0, "x" * (ANSWER_LENGTH + 1))
    view = game.view(1, "seat0")
    assert view["can_write"] and [prompt["answer"] for prompt in view["prompts"]] == ["second"]


def test_a_review_comes_with_its_stars():
    game, _ = make_game(**only("review"))
    for stars in (None, 0, STARS + 1, "4", True, 4.0):
        assert not write(game, "seat0", 0, "Peak", stars=stars)
    assert write(game, "seat0", 0, "Peak", stars=5)
    assert write(game, "seat0", 0, "Mid, actually", stars=2)       # sent again: the new stars too
    prompt = game.view(1, "seat0")["prompts"][0]
    assert prompt["rated"] and (prompt["answer"], prompt["stars"]) == ("Mid, actually", 2)
    now = to_votes(game)
    matchup = game.view(now)["matchup"]
    assert matchup["rated"] and [answer["stars"] for answer in matchup["answers"]] == [4, 4]
    game.advance(now + 20)
    assert game.turn_record()["matchups"][0]["stars"] == {game.seats[key].name: 4 for key in game.sides}


def test_other_prompts_take_no_stars():
    game, _ = make_game(**only("rejected_title"))
    assert write(game, "seat0", 0, "Attack on Titan 2: Electric Boogaloo", stars=None)
    prompt = game.view(1, "seat0")["prompts"][0]
    assert not prompt["rated"] and prompt["stars"] is None
    now = to_votes(game)
    assert [answer["stars"] for answer in game.view(now)["matchup"]["answers"]] == [None, None]
    game.advance(now + 20)
    assert "stars" not in game.turn_record()["matchups"][0]


def test_phones_only_see_their_own_prompts():
    game, _ = make_game()
    view = game.view(1, "seat1")
    assert [prompt["text"] for prompt in view["prompts"]] == \
        [game.prompt_view(index)["text"] for index in game.prompts_of("seat1")]
    assert view["matchup"] is None and "players" not in view
    board = game.view(1)
    assert "prompts" not in board
    assert sorted(player["name"] for player in board["players"]) == [f"Player {i}" for i in range(4)]
    assert not any(player["done"] for player in board["players"])


# ── the writing clock ─────────────────────────────────────────────────────────
def test_no_clock_until_half_are_done_then_the_countdown():
    game, _ = make_game(players=6, countdown=30, write_least=0)
    assert game.deadline is None and not game.countdown_on
    first, second, third = game.ring[:3]
    write(game, first, 0, now=5)
    write(game, second, 0, now=6)
    assert game.deadline is None and game.view(6)["needed"] == 1
    write(game, third, 0, now=8)
    assert game.countdown_on and game.deadline == 38
    view = game.view(9)
    assert view["countdown"] and view["needed"] == 0
    # Two prompts each: done means both in.
    game, _ = make_game(players=6, countdown=30, prompts=2, write_least=0)
    first, second, third = game.ring[:3]
    for key in (first, second, third):
        write(game, key, 0, now=5)
    assert game.deadline is None and game.view(5)["needed"] == 3
    for key in (first, second, third):
        write(game, key, 1, now=7)
    assert game.countdown_on and game.deadline == 37


def test_everyone_gets_a_minimum_time_to_write_however_quick_the_others_are():
    game, _ = make_game(players=6, countdown=30, write_least=60)
    for key in game.ring[:3]:
        assert write(game, key, 0, now=5)       # half done in five seconds
    assert game.countdown_on and game.deadline == 60        # not 35: the rest still get a minute
    late, _ = make_game(players=6, countdown=30, write_least=60)
    for key in late.ring[:3]:
        assert write(late, key, 0, now=50)
    assert late.deadline == 80                  # past the minimum, the countdown runs as it always did
    everyone, _ = make_game(players=4, countdown=30, write_least=60)
    write_all(everyone, now=5)
    assert everyone.deadline == 5 + ALL_IN_SECONDS      # everyone's done: no need to wait
    odd, _ = make_game(players=5, write_least=60)
    assert odd.floor == 60                      # a bonus prompt is a choice: it adds nothing


def test_writing_starts_the_clock_anyway_after_a_while():
    game, _ = make_game(players=4, write_most=120, countdown=30)
    game.tick(119)
    assert game.deadline is None
    game.tick(120)
    assert game.countdown_on and game.deadline == 150


def test_pausing_holds_the_point_the_clock_starts_anyway():
    game, _ = make_game(players=4, write_most=120, countdown=30)
    game.pause(50)
    game.tick(200)
    assert game.deadline is None
    game.pause(100)         # 50 seconds paused
    game.tick(169)
    assert game.deadline is None
    game.tick(170)
    assert game.countdown_on


def test_everyone_done_cuts_the_clock_short():
    game, _ = make_game()
    write_all(game, now=10)
    assert game.deadline == 10 + ALL_IN_SECONDS
    game.advance(game.deadline)
    assert game.phase == "vote" and game.current == 0


def test_a_late_answer_is_refused_once_time_is_up():
    game, _ = make_game(countdown=30, write_most=30)
    game.tick(30)
    assert not write(game, "seat0", 0, now=60)


# ── matchups ──────────────────────────────────────────────────────────────────
def test_writers_of_a_matchup_cannot_vote_on_it_and_answers_are_anonymous():
    game, _ = make_game()
    to_votes(game)
    writer, other = game.sides
    voters = [key for key in game.rotation if key not in game.sides]
    assert not vote(game, writer, "A")
    assert vote(game, voters[0], "B")
    assert not vote(game, voters[0], "C")
    assert not act(game, voters[1], 2, card=str(game.current + 1), choice="A")
    view = game.view(2, voters[0])
    matchup = view["matchup"]
    assert view["can_vote"] and matchup["own_vote"] == "B" and matchup["own"] is None
    assert all(set(answer) == {"id", "text", "stars"} for answer in matchup["answers"])
    own = game.view(2, writer)
    assert not own["can_vote"] and own["matchup"]["own"] == side(game, writer)
    assert view["playing"] == game.prompts[game.order[0]]["card"]


def test_everyone_voting_ends_the_vote_and_a_clean_sweep_scores_more():
    game, _ = make_game()
    to_votes(game)
    a, b = game.sides
    voters = [key for key in game.rotation if key not in game.sides]
    vote(game, voters[0], "A", now=10)
    assert game.deadline > 10 + VOTE_GRACE
    vote(game, voters[1], "A", now=11)
    assert game.deadline == 11 + VOTE_GRACE
    game.advance(game.deadline)
    assert game.phase == "result"
    matchup = game.view(13)["matchup"]
    assert matchup["answers"][0]["winner"] and matchup["answers"][0]["points"] == 4
    assert matchup["answers"][0]["name"] == game.seats[a].name
    assert sorted(matchup["answers"][0]["votes"]) == sorted(game.seats[key].name for key in voters)
    assert matchup["sweep"] and not matchup["tie"]
    assert game.seats[a].score == 4 and game.seats[b].score == 0


def test_a_tie_scores_both_and_one_vote_is_no_sweep():
    game, _ = make_game()
    to_votes(game)
    a, b = game.sides
    voters = [key for key in game.rotation if key not in game.sides]
    vote(game, voters[0], "A")
    vote(game, voters[1], "B")
    game.advance(20)
    view = game.view(20)["matchup"]
    assert view["tie"] and game.seats[a].score == 2 and game.seats[b].score == 2
    assert [answer["points"] for answer in view["answers"]] == [2, 2]
    game.advance(30)
    a, b = game.sides
    voters = [key for key in game.rotation if key not in game.sides]
    vote(game, voters[0], "B")
    game.advance(40)
    view = game.view(40)["matchup"]
    assert not view["sweep"]       # one vote isn't a sweep
    assert game.results[b] == 3 and game.results[a] == 0


def test_a_close_loss_still_scores_and_a_sweep_needs_every_vote():
    game, _ = make_game(players=6)      # four voters a matchup
    now = to_votes(game)
    a, b = game.sides
    voters = [key for key in game.rotation if key not in game.sides]
    for voter, letter in zip(voters, "AABA"):
        vote(game, voter, letter, now)
    game.advance(game.deadline)
    matchup = game.view(game.deadline)["matchup"]
    assert not matchup["sweep"] and [answer["points"] for answer in matchup["answers"]] == [3, 1]
    assert game.results[a] == 3 and game.results[b] == 1
    now = game.deadline
    game.advance(now)
    a, b = game.sides
    voters = [key for key in game.rotation if key not in game.sides]
    for voter in voters[:3]:            # three for A, one abstains: still every vote cast
        vote(game, voter, "A", now)
    game.advance(now + 30)
    matchup = game.view(now + 30)["matchup"]
    assert matchup["sweep"] and [answer["points"] for answer in matchup["answers"]] == [4, 0]
    assert game.results[a] == 4 and game.results[b] == 0


def test_nobody_voting_is_a_tie_worth_less():
    game, _ = make_game()
    to_votes(game)
    a, b = game.sides
    game.advance(30)
    assert game.view(30)["matchup"]["tie"]
    assert game.seats[a].score == 1 and game.seats[b].score == 1     # half a tie's 2


def test_scoring_follows_the_settings():
    game, _ = make_game(players=6, win=4, sweep=4, loser=0, tie=3)
    now = to_votes(game)
    a, b = game.sides
    voters = [key for key in game.rotation if key not in game.sides]
    for voter, letter in zip(voters, "AABA"):
        vote(game, voter, letter, now)
    game.advance(game.deadline)
    assert game.results[a] == 4 and game.results[b] == 0       # a loser's share off: nothing
    assert game.view(game.deadline)["scoring"] == {"win": 4, "sweep": 4, "loser": 0, "tie": 3}
    now = game.deadline
    game.advance(now)
    a, b = game.sides
    game.advance(now + 30)                                      # nobody votes: 3 // 2
    assert game.results[a] == 1 and game.results[b] == 1


def test_a_blank_answer_loses_without_a_vote_and_two_blanks_skip_the_matchup():
    game, _ = make_game()
    lazy = game.ring[1]     # writes prompt 0, whose matchup is first
    write_all(game, skip=(lazy,))
    game.advance(game.deadline)
    assert game.order[game.current] == 0
    assert game.phase == "result" and game.timer_duration == FORFEIT_SECONDS
    matchup = game.view(5)["matchup"]
    assert matchup["forfeit"] and not matchup["sweep"]
    blank = next(answer for answer in matchup["answers"] if answer["text"] is None)
    assert not blank["winner"] and blank["name"] == game.seats[lazy].name
    winner = next(key for key in game.prompts[0]["writers"] if key != lazy)
    assert game.seats[winner].score == 3
    game, _ = make_game()
    first, second = game.prompts[0]["writers"]
    write_all(game, skip=(first, second))
    game.advance(game.deadline)
    assert game.phase == "vote" and game.order[game.current] == 1    # prompt 0 had nothing: skipped


def test_two_each_nobody_is_in_two_matchups_in_a_row_with_five_players():
    game, _ = make_game(players=5, prompts=2)
    now = to_votes(game)
    seen = []
    while game.phase in ("vote", "result"):
        if game.phase == "vote":
            seen.append(set(game.sides))
        now += 20
        game.advance(now)
    assert len(seen) == 5 and all(not first & second for first, second in zip(seen, seen[1:]))
    assert game.phase == "recap"


def test_round_scores_after_the_last_matchup_then_a_new_round():
    game, _ = make_game()
    now = to_votes(game)
    while game.phase != "recap":
        last_theme = game.view(now)["playing"]
        if game.phase == "vote":
            voters = [key for key in game.rotation if key not in game.sides]
            for voter in voters:
                vote(game, voter, "A", now)
        now += 20
        game.advance(now)
    assert game.rounds == 1 and game.deadline == now + RECAP_SECONDS
    assert last_theme and game.view(now)["playing"] == last_theme
    standings = game.view(now)["standings"]
    assert sum(row["round_points"] for row in standings) == 4 * len(game.prompts)    # every one a sweep
    ring = list(game.ring)
    game.advance(now + RECAP_SECONDS)
    assert game.phase == "write" and game.turn == 2 and game.answers == {}
    assert game.view(now + RECAP_SECONDS)["playing"] is None
    assert sorted(game.ring) == sorted(ring)


def test_rounds_and_target_end_the_game():
    game, _ = make_game(rounds=1)
    now = to_votes(game)
    while game.phase not in ("recap", "finished"):
        now += 20
        game.advance(now)
    assert game.view(now)["last_turn"]
    game.advance(now + RECAP_SECONDS)
    assert game.phase == "finished"
    game, _ = make_game(target=2)
    now = to_votes(game)
    voter = next(key for key in game.rotation if key not in game.sides)
    vote(game, voter, "A", now)
    while game.phase not in ("recap", "finished"):     # the round plays out, then the game ends
        now += 20
        game.advance(now)
    assert game.phase == "recap" and game.view(now)["last_turn"]


def test_a_player_joining_mid_round_votes_now_and_writes_next_round():
    game, names = make_game()
    to_votes(game)
    game.synchronize_players({**names, "late": "Late"}, 2)
    assert "late" not in game.ring and "late" in game.voters()
    view = game.view(2, "late")
    assert view["can_vote"] and not view["dealt"]
    assert vote(game, "late", "A")


def test_joining_while_writing_does_not_hold_up_the_clock():
    game, names = make_game()
    game.synchronize_players({**names, "late": "Late"}, 2)
    view = game.view(2, "late")
    assert not view["can_write"] and view["prompts"] == []
    write_all(game, now=3)
    assert game.deadline == 3 + ALL_IN_SECONDS


def test_a_writer_leaving_does_not_hold_up_the_others():
    game, names = make_game()
    gone = game.ring[0]
    write_all(game, now=3, skip=(gone,))
    assert game.deadline is not None and game.deadline > 3 + ALL_IN_SECONDS
    game.synchronize_players({key: name for key, name in names.items() if key != gone}, 4)
    assert game.deadline == 4 + ALL_IN_SECONDS


def test_finishing_mid_vote_counts_the_votes_in():
    game, _ = make_game()
    to_votes(game)
    a = game.sides[0]
    voter = next(key for key in game.rotation if key not in game.sides)
    vote(game, voter, "A")
    game.finish(5)
    assert game.phase == "finished" and game.seats[a].score == 3 and game.rounds == 1


def test_scoreboard_marks():
    game, _ = make_game()
    key = game.ring[0]
    write(game, key, 0)
    write(game, key, 1)
    asked, done = game.phase_status()
    assert len(asked) == 4 and done == {game.seats[key].name}
    to_votes(game)
    voter = next(key for key in game.rotation if key not in game.sides)
    vote(game, voter, "A")
    asked, done = game.phase_status()
    assert len(asked) == 2 and done == {game.seats[voter].name}


def test_turn_record_for_the_session_log():
    game, _ = make_game()
    assert game.turn_record() is None
    to_votes(game)
    a, b = game.sides
    voter = next(key for key in game.rotation if key not in game.sides)
    vote(game, voter, "B")
    game.advance(20)
    record = game.turn_record()
    matchup = record["matchups"][0]
    assert matchup["winner"] == game.seats[b].name and matchup["votes"][game.seats[b].name] == 1
    assert set(matchup["answers"]) == {game.seats[a].name, game.seats[b].name}
    assert record["points"] == {game.seats[b].name: 3} and "filename" not in matchup


def test_minimum_players():
    game, _ = make_game(players=2, start=False)
    game.advance(0)
    assert game.phase == "lobby" and game.deadline is None

    game, _ = make_game(players=3, prompts=2)
    now = to_votes(game)
    for _ in range(3):
        voter, = game.voters()
        assert vote(game, voter, "A", now)
        game.advance(game.deadline)
        assert game.phase == "result" and not game.outcome["sweep"]
        now = game.deadline
        game.advance(now)
    assert game.phase == "recap" and sum(game.results.values()) == 9


# ── the board ─────────────────────────────────────────────────────────────────
def make_stage(monkeypatch, size=(1920, 1080)):
    from types import SimpleNamespace
    from PIL import Image
    from _app_scripts.playback import osd_text
    from _app_scripts.queue_round import party_stage
    from _app_scripts.queue_round.hot_takes_stage import Stage

    labels = {}
    monkeypatch.setattr(osd_text, "set_countdown", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(osd_text, "set_floating_text", lambda name, value, **_kwargs: labels.__setitem__(name, value))
    monkeypatch.setattr(osd_text, "osd_command", lambda *_args: None)
    monkeypatch.setattr(party_stage, "_fetch_cover", lambda _url: party_stage.Art(Image.new("RGBA", (70, 100), "red")))
    frames = []
    from mpv_fake import Player as FakeMpv
    backend = FakeMpv(frames)
    return Stage(SimpleNamespace(_p=backend, get_osd_size=lambda: size)), frames, labels


def test_every_phase_renders(monkeypatch):
    stage, frames, labels = make_stage(monkeypatch)
    game, _ = make_game(start=False)
    stage.render(game.view(0), 0, game.revision)
    assert labels[stage.HEADER] == "HOT TAKES"
    game.advance(0)
    game.advance(0)
    write(game, game.ring[0], 0)
    stage.render(game.view(1), 1, game.revision)
    assert labels[stage.HEADER] == "WRITE YOUR ANSWERS"
    assert labels[stage.INFO] == "1/4 DONE · THE CLOCK STARTS AT 2/4"
    now = to_votes(game)
    stage.render(game.view(now), now, game.revision)
    assert labels[stage.HEADER] == "MATCHUP 1 OF 2" and labels[stage.INFO] == "PICK THE BEST ANSWER · 0/2 IN"
    assert stage.hitboxes
    voter = next(key for key in game.rotation if key not in game.sides)
    vote(game, voter, "A", now)
    game.advance(now + 20)
    for since in (0, .2, 1):
        stage.render(game.view(now + 20 + since), now + 20 + since, game.revision)
    while game.phase != "recap":
        now += 20
        game.advance(now)
    stage.render(game.view(now), now, game.revision)
    assert labels[stage.HEADER] == "ROUND SCORES"
    game.finish(now + 1)
    stage.render(game.view(now + 1), now + 1, game.revision)
    assert labels[stage.HEADER] == "FINAL STANDINGS"
    assert all(frame.size == (1920, 1080) for frame in frames) and len(frames) >= 7


def test_a_review_matchup_and_its_result_render(monkeypatch):
    stage, frames, labels = make_stage(monkeypatch)
    game, _ = make_game(**only("review"))
    now = to_votes(game)
    stage.render(game.view(now), now, game.revision)
    voter = next(key for key in game.rotation if key not in game.sides)
    vote(game, voter, "B", now)
    game.advance(now + 20)
    for since in (0, .25, 1):
        stage.render(game.view(now + 20 + since), now + 20 + since, game.revision)
    assert len(frames) == 4 and labels[stage.HEADER] == "MATCHUP 1 OF 2"


def test_at_the_result_the_winner_grows_and_the_loser_shrinks():
    from _app_scripts.queue_round.hot_takes_stage import Stage

    box = (100, 400, 700, 800)
    assert Stage._resized(box, 1, 0, True) == box
    left, top, right, bottom = Stage._resized(box, 1.1, 0, True)       # on the left: grows to the right
    assert (left, right - left, bottom - top) == (100, 660, 440) and top < 400 < 800 < bottom
    assert 400 - top < bottom - 800                                     # more down than up
    assert Stage._resized(box, 1.1, 1, True)[2] == 700                  # on the right: grows to the left
    assert Stage._resized(box, .8, 0, False) == (160, 440, 640, 760)    # the loser shrinks where it is


def test_votes_went_up_to_25_seconds_unless_changed():
    from _app_scripts.queue_round import hot_takes

    try:
        assert Settings().vote == 25
        hot_takes.load_settings({"vote": 12, "version": 2})                 # saved while 12 was the default
        assert hot_takes.settings_config()["vote"] == 25
        hot_takes.load_settings({"vote": 12, "version": hot_takes.SETTINGS_VERSION})     # chosen since
        assert hot_takes.settings_config()["vote"] == 12
        hot_takes.load_settings({"win": 2, "sweep": 3, "version": 3})
        assert hot_takes.settings_config()["win"] == 3 and hot_takes.settings_config()["sweep"] == 4
        hot_takes.load_settings({"win": 2, "sweep": 3, "version": hot_takes.SETTINGS_VERSION})
        assert hot_takes.settings_config()["win"] == 2 and hot_takes.settings_config()["sweep"] == 3
    finally:
        hot_takes.load_settings({})
