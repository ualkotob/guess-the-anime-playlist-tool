import random
from collections import Counter

import pytest

from _app_scripts.queue_round.higher_lower_game import (
    BANDS, COUNT_UP, REVEAL_HOLD, Card, Game, Settings, gap, value_of, value_text,
)
from _app_scripts.queue_round.party_game import ALL_IN_SECONDS


def make_deck(count=240, seed=3):
    rng = random.Random(seed)
    cards = []
    for number in range(count):
        tier = number % 3
        members = int(rng.uniform(200_000, 3_000_000) if tier == 0 else rng.uniform(30_000, 300_000) if tier == 1
                      else rng.uniform(1_000, 40_000))
        cards.append(Card(f"c{number}", f"Show {number}", "https://example.com/c.png", round(rng.uniform(5.5, 9.1), 2),
                          members, tier, f"series {number // 2}", ("op.webm",)))
    return cards


def make_game(players=3, start=True, seed=7, **settings):
    game = Game(make_deck(), Settings(**settings), rng=random.Random(seed))
    names = {f"seat{i}": f"Player {i}" for i in range(players)}
    game.synchronize_players(names, 0)
    if start:
        game.advance(0)         # the host starts: the countdown
        game.advance(0)         # ...skipped
    return game, names


def call(game, key, choice, now=1):
    return game.submit(key, {"game": game.id, "turn": game.turn, "phase": game.phase, "choice": choice}, now)


def truth(game):
    anchor, challenger = game.cards[game.anchor], game.cards[game.challenger]
    return "higher" if value_of(challenger, game.measure) > value_of(anchor, game.measure) else "lower"


def play_question(game, choices, now):
    """choices: {player: "right" | "wrong" | None}; plays one question through its reveal."""
    answer = truth(game)
    for key, how in choices.items():
        if how:
            assert call(game, key, answer if how == "right" else ("lower" if answer == "higher" else "higher"), now)
    game.advance(now)           # reveal
    assert game.phase == "reveal" and game.answer == answer
    game.advance(now)           # the next question, or the round's scores


def test_a_round_opens_on_a_middling_number_for_its_group_with_the_next_one_hidden():
    game, _names = make_game()
    assert game.phase == "guess" and game.remaining(0) == Settings().guess == 15
    assert game.measure == "score" and game.question == 1
    opener = game.cards[game.anchor]
    group = sorted(card.score for card in game.cards.values() if card.tier == opener.tier)
    assert group[len(group) * 3 // 10] <= opener.score <= group[len(group) * 7 // 10]     # either call is possible
    view = game.view(0)
    anchor = game.cards[game.anchor]
    assert view["anchor"]["value"] == anchor.score and view["anchor"]["text"] == value_text("score", anchor.score)
    assert "value" not in view["challenger"] and view["answer"] is None      # the hidden number stays hidden
    assert view["playing"] == game.anchor           # the one on screen plays its theme and shows its info


def test_member_counts_read_short_to_three_figures():
    shown = {count: value_text("members", count) for count in
             (999, 1000, 4530, 9996, 45312, 99960, 318400, 999600, 1318620, 4323371, 12345678)}
    assert shown == {999: "999", 1000: "1.00K", 4530: "4.53K", 9996: "10.0K", 45312: "45.3K", 99960: "100K",
                     318400: "318K", 999600: "1.00M", 1318620: "1.32M", 4323371: "4.32M", 12345678: "12.3M"}
    assert value_text("score", 7.271) == "7.27"


def test_both_anime_can_supply_music_while_only_the_revealed_value_gets_a_popup():
    from _app_scripts.queue_round.higher_lower import Session

    game, _ = make_game()
    session = Session.__new__(Session)
    session.game, session.failed_clips = game, {game.anchor: game.turn}
    assert session._clip_card(game.view(0)) == game.challenger
    assert session._info_card(game.view(0)) == game.anchor
    assert call(game, "seat0", "higher")
    game.advance(2)
    session.failed_clips = {game.challenger: game.turn}
    assert session._clip_card(game.view(2)) == game.anchor
    assert session._info_card(game.view(2)) == game.challenger


def test_calls_are_private_changeable_and_cut_the_clock_once_everyone_is_in():
    game, names = make_game()
    assert call(game, "seat0", "higher") and call(game, "seat0", "lower")
    assert game.picks == {"seat0": "lower"} and not call(game, "seat0", "sideways")
    assert game.view(1)["picks"] == [] and game.view(1, "seat0")["own_pick"] == "lower"
    call(game, "seat1", "higher", 2)
    call(game, "seat2", "higher", 3)
    assert game.deadline == 3 + ALL_IN_SECONDS


def test_the_reveal_shows_the_number_then_the_new_one_becomes_the_one_to_beat():
    game, _names = make_game()
    challenger = game.challenger
    call(game, "seat0", truth(game))
    game.advance(5)
    view = game.view(5)
    assert view["challenger"]["value"] == game.cards[challenger].score and view["playing"] == challenger
    assert view["picks"] == [{"name": "Player 0", "choice": game.answer}]
    assert game.remaining(5) > COUNT_UP + REVEAL_HOLD
    upcoming = game.upcoming
    game.advance(10)
    assert game.phase == "guess" and game.question == 2
    assert game.anchor == challenger and game.challenger == upcoming and game.view(10)["previous"]["id"]
    assert game.view(10)["playing"] == challenger       # its theme carries on


def test_matchups_never_repeat_never_pair_a_series_never_tie_and_mix_their_difficulty():
    game, _names = make_game(1, seed=11)
    seen, mix, ways, tiers = [], Counter(), Counter(), Counter()
    for now in range(1, 600):
        if game.phase == "guess":
            anchor, challenger = game.cards[game.anchor], game.cards[game.challenger]
            assert anchor.series != challenger.series
            low = BANDS[game.measure]["hard"][0]
            assert gap(game.measure, value_of(anchor, game.measure), value_of(challenger, game.measure)) >= low
            seen.append(game.challenger)
            mix[game.difficulty] += 1
            ways[truth(game)] += 1
            tiers[challenger.tier] += 1
        game.advance(now)
    assert len(seen) > 200                          # long enough to run through the deck...
    assert len(set(seen[:90])) == 90                # ...but nothing comes round twice while it lasts
    assert all(mix[name] > len(seen) * .1 for name in ("easy", "medium", "hard"))
    assert min(ways.values()) > len(seen) * .3       # not always the same way up
    assert all(tiers[tier] > len(seen) * .2 for tier in (0, 1, 2))      # well-known, middling and obscure alike


def test_rounds_take_turns_between_score_and_members_or_stick_to_one():
    game, _names = make_game(1)
    measures = []
    for now in range(1, 200):
        if game.phase == "guess" and game.question == 1 and (not measures or measures[-1][1] != game.rounds):
            measures.append((game.measure, game.rounds))
        if game.phase == "guess":
            call(game, "seat0", "higher", now)
        game.advance(now)
    assert [m for m, _ in measures[:4]] == ["score", "members", "score", "members"]
    game, _names = make_game(1, score=False)
    for now in range(1, 100):
        assert game.measure == "members"
        game.advance(now)


def test_the_top_three_of_a_round_score_and_tied_players_share_a_place():
    game, _names = make_game(5)
    # Right calls over 5 questions: seat0 5, seat1 4, seat2 4, seat3 3, seat4 0.
    plan = {"seat0": [1, 1, 1, 1, 1], "seat1": [1, 1, 1, 1, 0], "seat2": [0, 1, 1, 1, 1],
            "seat3": [1, 1, 1, 0, 0], "seat4": [0, 0, 0, 0, 0]}
    for index in range(5):
        play_question(game, {key: "right" if marks[index] else "wrong" for key, marks in plan.items()}, index + 1)
    assert game.phase == "recap" and game.rounds == 1
    assert game.results == {"seat0": 3, "seat1": 2, "seat2": 2, "seat3": 1}      # nobody scores with none right
    assert game.view(9)["standings"][0]["round_points"] == 3


def test_points_follow_the_settings_and_rounds_end_the_game():
    game, _names = make_game(2, group=2, first=5, second=0, rounds=1)
    play_question(game, {"seat0": "right", "seat1": "wrong"}, 1)
    play_question(game, {"seat0": "right", "seat1": "right"}, 2)
    assert game.results == {"seat0": 5}             # second place is worth nothing here
    assert game.view(3)["last_turn"]
    game.advance(4)
    assert game.phase == "finished"
    record = game.turn_record()
    assert record["measure"] == "score" and len(record["questions"]) == 2 and "filename" not in record
    assert record["correct"] == {"Player 0": 2, "Player 1": 1}


def test_host_ends_after_the_whole_round_of_questions():
    game, _names = make_game(group=2)
    game.request_end_after_round(1)
    play_question(game, {"seat0": "right"}, 2)
    assert game.phase == "guess" and game.question == 2
    play_question(game, {"seat0": "right"}, 3)
    assert game.phase == "recap" and game.view(3)["last_turn"]
    game.tick(game.deadline)
    assert game.phase == "finished" and len(game.turn_record()["questions"]) == 2


def test_ending_mid_round_still_scores_the_calls_made():
    game, _names = make_game(2)
    play_question(game, {"seat0": "right", "seat1": "wrong"}, 1)
    game.finish(2)
    assert game.phase == "finished" and game.seats["seat0"].score == 3 and game.seats["seat1"].score == 0


@pytest.mark.parametrize("players", [1, 4])
def test_solo_and_group_games_run(players):
    game, _names = make_game(players)
    for now in range(1, 60):
        if game.phase == "guess":
            call(game, "seat0", "lower", now)
        game.advance(now)
    assert game.rounds >= 2 and game.phase in ("guess", "reveal", "recap")


def test_a_round_nobody_calls_is_skipped_but_one_question_missed_is_not():
    game, _names = make_game(3)
    first = game.measure
    game.advance(1)                         # the round's first question goes by without a call
    assert game.phase == "guess" and game.question == 1 and game.rounds == 0 and game.measure != first
    assert game.view(1)["skipped"] == "Round skipped: nobody made a call."
    play_question(game, {"seat0": "right"}, 2)
    assert game.view(2)["skipped"] == ""
    play_question(game, {}, 3)              # missed, but the round's under way: it still shows
    assert game.phase == "guess" and game.question == 3
