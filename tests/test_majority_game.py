import random

import pytest

from _app_scripts.queue_round.majority_game import BAN_MINIMUM, PROMPT_LENGTH, Game, Settings, reveal_time
from _app_scripts.queue_round.majority_prompts import Prompt, PromptPool
from _app_scripts.queue_round.majority_search import Anime
from _app_scripts.queue_round.party_game import ALL_IN_SECONDS


ANIME = {
    "naruto": Anime("mal:20", "Naruto", "https://example.com/n.png", "series:naruto", tracks=("Naruto-OP1.webm",)),
    "shippuden": Anime("mal:1735", "Naruto Shippuden", "https://example.com/s.png", "series:naruto"),
    "bleach": Anime("mal:269", "Bleach", "https://example.com/b.png", "series:bleach", tracks=("Bleach-OP1.webm",)),
    "onepiece": Anime("mal:21", "One Piece", "https://example.com/o.png", "series:one piece"),
    "frieren": Anime("mal:52991", "Frieren", "https://example.com/f.png", "mal:52991"),
    "remote": Anime("al:999", "Somewhere Only AniList Knows", "https://example.com/r.png", "al:999"),
}


class Catalog:
    def get(self, answer_id):
        return next((anime for anime in ANIME.values() if anime.id == answer_id), None)


def make_pool():
    prompts = [Prompt(f"Prompt {section} {n}", section) for section in ("A", "B", "C", "D") for n in range(6)]
    return PromptPool(prompts)


def make_game(players=4, start=True, seed=5, **settings):
    game = Game(make_pool(), Settings(**settings), Catalog(), rng=random.Random(seed))
    names = {f"seat{i}": f"Player {i}" for i in range(players)}
    game.synchronize_players(names, 0)
    if start:
        game.advance(0)         # the host starts: the countdown
        game.advance(0)         # ...skipped
    return game, names


def act(game, key, now=1, **fields):
    return game.submit(key, {"game": game.id, "turn": game.turn, "phase": game.phase, **fields}, now)


def answer(game, key, anime, now=1):
    return act(game, key, now, card=ANIME[anime].id)


def pick_first(game, now=1):
    picker = game.picker
    assert act(game, picker, now, choice="0")
    return picker


def play_round(game, answers, now=1):
    """Pick the first prompt, answer, and run the reveal through to the result."""
    if game.phase == "pick":
        if game.settings.host_picks:
            assert act(game, "nobody", now, choice="0", host=True)
        else:
            pick_first(game, now)
    for key, anime in answers.items():
        assert answer(game, key, anime, now)
    game.advance(now + 1)           # the reveal
    assert game.phase == "reveal"
    game.advance(now + 2)           # the result
    assert game.phase == "result"


def test_the_picker_alone_sees_three_prompts_and_picks_one():
    game, _names = make_game()
    assert game.phase == "pick" and game.picker == "seat0" and game.remaining(0) == Settings().pick
    assert len(game.view(0, "seat0")["offers"]) == 3 and game.view(0, "seat1")["offers"] == []
    assert game.view(0)["offers"] == [] and game.view(0)["picker"] == "Player 0"
    sections = {prompt.section for prompt in game.offers}
    assert len(sections) == 3                   # three different sections
    assert not act(game, "seat1", choice="0")   # not their turn
    offered = game.offers[1]
    assert act(game, "seat0", choice="1")
    assert game.phase == "answer" and game.prompt == offered.text and not game.written
    assert game.played_prompts == [offered] and game.pool.played_here[-1] == offered.key
    assert game.view(1)["prompt"] == offered.text


def test_the_picker_can_write_a_prompt_instead():
    game, _names = make_game()
    assert not act(game, "seat0", clue="x" * (PROMPT_LENGTH + 1))
    assert not act(game, "seat0", clue="  ")
    assert act(game, "seat0", clue="  An anime   with a   beach episode ")
    assert game.prompt == "An anime with a beach episode" and game.written
    assert game.played_prompts == []            # a written prompt isn't in the list's history


def test_no_pick_in_time_or_a_picker_who_sits_out_gets_a_random_prompt():
    game, _names = make_game()
    offers = list(game.offers)
    game.advance(31)
    assert game.phase == "answer" and game.prompt in [prompt.text for prompt in offers]
    assert "random" in game.status
    game, _names = make_game()
    game.sit_out("seat0", True, 2)
    assert game.phase == "answer" and game.prompt


def test_answers_are_private_changeable_and_cut_the_clock_once_all_are_in():
    game, _names = make_game(3)
    pick_first(game)
    assert answer(game, "seat0", "naruto") and answer(game, "seat0", "bleach")
    assert game.answers == {"seat0": ANIME["bleach"].id}
    assert not act(game, "seat1", card="mal:404")          # not an anime the search gave
    assert game.view(1)["groups"] == [] and game.view(1, "seat1")["own_answer"] is None
    assert game.view(1, "seat0")["own_answer"]["title"] == "Bleach"
    assert game.view(1)["players"][0]["answered"] and not game.view(1)["players"][1]["answered"]
    answer(game, "seat1", "remote", 2)
    answer(game, "seat2", "naruto", 3)
    assert game.deadline == 3 + ALL_IN_SECONDS
    assert "al:999" in game.cards


def test_answers_group_by_franchise_and_the_biggest_group_scores():
    game, _names = make_game(6)
    play_round(game, {"seat0": "naruto", "seat1": "shippuden", "seat2": "naruto",
                      "seat3": "bleach", "seat4": "bleach", "seat5": "frieren"})
    view = game.view(10)
    assert [group["anime"]["title"] for group in view["groups"]] == ["Frieren", "Bleach", "Naruto"]  # smallest first
    assert view["groups"][-1]["players"] == ["Player 0", "Player 1", "Player 2"]
    assert view["groups"][-1]["winner"] and not view["groups"][1]["winner"]
    assert game.results == {"seat0": 2, "seat1": 2, "seat2": 2}
    assert view["playing"] == ANIME["naruto"].id        # the biggest group's theme
    assert view["own_group"] is None and game.view(10, "seat3")["own_group"] == 1


def test_tied_groups_all_score_and_a_lone_answer_never_does():
    game, _names = make_game(4)
    play_round(game, {"seat0": "naruto", "seat1": "naruto", "seat2": "bleach", "seat3": "bleach"})
    assert game.results == {"seat0": 2, "seat1": 2, "seat2": 2, "seat3": 2}
    game.advance(20)
    game.advance(30)        # recap, then the next round
    assert game.phase == "pick" and game.picker == "seat1"     # the next player picks
    play_round(game, {"seat0": "naruto", "seat1": "bleach", "seat2": "onepiece", "seat3": "frieren"}, 40)
    assert game.results == {}


def test_the_banned_answer_knocks_out_its_group_and_the_banner_scores():
    game, _names = make_game(BAN_MINIMUM + 1, ban=True)
    assert game.picker == "seat0" and game.banner == "seat1"
    pick_first(game)
    assert game.view(1, "seat1")["can_ban"] and not game.view(1, "seat1")["can_answer"]
    assert game.view(1, "seat2")["can_answer"] and game.view(1)["banner"] == "Player 1"
    assert answer(game, "seat1", "naruto")              # the banner's answer is the ban
    assert game.ban == ANIME["naruto"].id and "seat1" not in game.answers
    assert game.view(1, "seat1")["own_ban"]["title"] == "Naruto" and game.view(1, "seat2")["own_ban"] is None
    for key, anime in {"seat0": "shippuden", "seat2": "naruto", "seat3": "naruto", "seat4": "bleach",
                       "seat5": "bleach"}.items():
        answer(game, key, anime)
    game.advance(5)
    assert game.phase == "reveal" and game.remaining(5) == pytest.approx(reveal_time(2, True))
    game.advance(10)
    assert game.caught == {"seat0", "seat2", "seat3"}           # the whole franchise is banned
    assert game.results == {"seat4": 2, "seat5": 2, "seat1": 2}     # the next biggest group wins; the banner's capped
    view = game.view(10)
    assert view["groups"][-1]["banned"] and view["ban"]["title"] == "Naruto"
    assert view["caught"] == ["Player 0", "Player 2", "Player 3"]


def test_the_banned_answer_needs_enough_players():
    game, _names = make_game(BAN_MINIMUM - 1, ban=True)
    assert game.banner is None and not game.view(0)["ban_round"]


def test_the_banner_scores_for_each_player_caught_up_to_the_limit():
    game, _names = make_game(BAN_MINIMUM, ban=True)
    pick_first(game)
    answer(game, game.banner, "bleach")
    play_round(game, {"seat0": "naruto", "seat2": "naruto", "seat3": "bleach", "seat4": "frieren"})
    assert game.results == {"seat0": 2, "seat2": 2, "seat1": 1}     # one caught: one point
    game, _names = make_game(BAN_MINIMUM + 3, ban=True, banner_most=3)
    pick_first(game)
    answer(game, game.banner, "naruto")
    play_round(game, {key: "naruto" for key in game.answerers()})
    assert game.results == {"seat1": 3}                             # everyone fell for it: the limit, 3


def test_a_ban_nobody_named_scores_nothing_for_the_banner():
    game, _names = make_game(BAN_MINIMUM, ban=True)
    pick_first(game)
    answer(game, game.banner, "onepiece")
    play_round(game, {"seat0": "naruto", "seat2": "naruto", "seat3": "bleach", "seat4": "frieren"})
    assert game.results == {"seat0": 2, "seat2": 2} and game.caught == set()


def test_a_banner_who_bans_nothing_gets_nothing():
    game, _names = make_game(BAN_MINIMUM, ban=True)
    play_round(game, {"seat0": "naruto", "seat2": "naruto", "seat3": "bleach", "seat4": "frieren"})
    assert game.ban is None and game.results == {"seat0": 2, "seat2": 2}


def test_when_the_host_picks_they_still_answer_and_are_never_the_banner():
    game, _names = make_game(BAN_MINIMUM + 1, start=False, host_picks=True, ban=True)
    game.set_hosts({"seat0"})
    game.advance(0)
    game.advance(0)
    assert game.picker is None and game.banner not in (None, "seat0")
    assert game.view(0, "seat0", host=True)["can_pick"] and not game.view(0, "seat1")["can_pick"]
    assert not act(game, "seat1", choice="0")           # only the host picks
    assert act(game, "seat0", choice="2", host=True)
    assert game.view(1, "seat0")["can_answer"]          # ...and plays like everyone else
    banners = set()
    for round_number in range(8):
        while game.phase != "pick":
            game.advance(100 + round_number * 10)
        assert act(game, "seat3", choice="0", host=True)
        banners.add(game.banner)
    assert "seat0" not in banners and len(banners) > 2


def test_nobody_answering_moves_on_and_finishing_mid_round_still_scores():
    game, _names = make_game(3)
    pick_first(game)
    game.advance(70)
    assert game.phase == "pick" and "Nobody answered" in game.status and game.rounds == 0
    pick_first(game, 71)
    answer(game, "seat0", "naruto", 72)
    answer(game, "seat2", "shippuden", 72)
    game.finish(73)
    assert game.phase == "finished" and game.rounds == 1
    assert game.seats["seat0"].score == 2 and game.seats["seat2"].score == 2


def test_rounds_end_the_game_and_the_log_has_the_round():
    game, _names = make_game(3, rounds=1, majority=3)
    play_round(game, {"seat0": "naruto", "seat1": "naruto", "seat2": "remote"})
    assert game.results == {"seat0": 3, "seat1": 3}
    record = game.turn_record()
    assert record["prompt"] == game.prompt and record["picker"] == "Player 0" and record["banner"] is None
    assert record["answers"] == {"Player 0": "Naruto", "Player 1": "Naruto", "Player 2": "Somewhere Only AniList Knows"}
    assert record["groups"][0] == {"anime": "Naruto", "players": ["Player 0", "Player 1"]}
    assert "filename" not in record
    game.advance(20)
    assert game.view(20)["last_turn"]
    game.advance(30)
    assert game.phase == "finished"


def test_the_round_number_counts_from_the_reveal():
    game, _names = make_game(3)
    assert game.round_number() == 1             # picking round 1
    play_round(game, {"seat0": "naruto", "seat1": "naruto"})
    assert game.round_number() == 1 and game.rounds == 1
