import random
from collections import Counter

import pytest

from _app_scripts.queue_round.abridged_game import (
    CLOSE_CALL, GIVER_GRACE, LATE_GRACE, READY_SECONDS, SKETCH, SKIP_GRACE, SKIP_STEP, SKIP_WAIT, STAGE_SECONDS, Card, Game,
    Settings, clean_synopsis, keep_count, segments, title_words,
)
from _app_scripts.queue_round.majority_search import Anime
from _app_scripts.queue_round.party_game import ALL_IN_SECONDS


# 60 anime, 20 in each popularity group, each its own franchise but for two sequels.
ANIME = {f"a{i}": Anime(f"mal:{i}", f"Show {i}", f"https://example.com/{i}.png", f"series:show {i}") for i in range(60)}
ANIME["sequel0"] = Anime("mal:1000", "Show 0 Season 2", "https://example.com/s.png", "series:show 0")
STROKE = [0, 1, 5, 100, 100, 10, 10]


class Catalog:
    def get(self, answer_id):
        return next((anime for anime in ANIME.values() if anime.id == answer_id), None)


def card(index):
    anime = ANIME[f"a{index}"]
    return Card(anime.id, anime.title, anime.cover, franchises=frozenset({anime.franchise, anime.id}), tier=index % 3,
                facts="2020 · TV · Studio", synopsis=f"{anime.title} is about shows. (Source: Somewhere)")


def make_game(players=4, seed=5, **settings):
    game = Game([card(i) for i in range(60)], Settings(**settings), Catalog(), rng=random.Random(seed))
    names = {f"seat{i}": f"Player {i}" for i in range(players)}
    game.synchronize_players(names, 0)
    game.advance(0)         # the host starts: the countdown
    game.advance(0)         # ...skipped: the draft
    return game, names


def act(game, key, now=1, **fields):
    return game.submit(key, {"game": game.id, "turn": game.turn, "phase": game.phase, **fields}, now)


def draft(game, now=1, start=True):
    """Everyone keeps the first cards of their hand; the draft ends, and (start) the first turn's countdown with it.
    Returns when the turn's clock started (or, not start, when the countdown did)."""
    for key, hand in game.hands.items():
        for card_id in hand[:game.keep]:
            assert act(game, key, now, card=card_id)
    end = game.deadline
    game.advance(end)
    assert game.phase == "ready"
    if start:
        end = game.deadline
        game.advance(end)
    return end


def anime_of(card_id):
    return next(anime for anime in ANIME.values() if anime.id == card_id)


def guess_right(game, key, now):
    return act(game, key, now, card=game.card)


def guess_wrong(game, key, now):
    wrong = next(anime for anime in ANIME.values() if anime.id not in game.deck)
    return act(game, key, now, card=wrong.id)


def test_each_player_keeps_the_deck_shared_out_between_two_and_five():
    assert [keep_count(20, players) for players in (3, 4, 5, 6, 8, 10, 12)] == [5, 5, 4, 3, 3, 2, 2]
    assert keep_count(40, 3) == 5 and keep_count(10, 12) == 2


def test_hands_are_three_times_the_keep_a_third_from_each_group_and_never_share_a_franchise():
    game, _ = make_game(players=4)
    assert game.phase == "draft" and game.keep == 5
    franchises = Counter()
    for hand in game.hands.values():
        assert len(hand) == 15
        assert Counter(game.cards[card_id].tier for card_id in hand) == {0: 5, 1: 5, 2: 5}
        franchises.update(franchise for card_id in hand for franchise in game.cards[card_id].franchises
                          if franchise.startswith("series:"))
    assert max(franchises.values()) == 1


def test_picks_change_until_times_up_and_the_clock_ends_early_once_everyone_has_kept():
    game, _ = make_game(players=3)
    first, *others = game.hands
    hand = game.hands[first]
    for card_id in hand[:5]:
        assert act(game, first, 1, card=card_id)
    assert not act(game, first, 1, card=hand[5])            # full: let one go first
    assert act(game, first, 1, card=hand[0]) and hand[0] not in game.kept[first]     # ...like this
    assert act(game, first, 1, card=hand[5])
    assert not act(game, first, 1, card=game.hands[others[0]][0])       # not their card
    full_clock = game.deadline
    for key in others:
        for card_id in game.hands[key][:5]:
            assert act(game, key, 2, card=card_id)
    assert game.deadline == 2 + ALL_IN_SECONDS              # everyone's in
    assert act(game, others[0], 3, card=game.hands[others[0]][0])       # one let go: the clock runs again
    assert game.deadline == full_clock


def test_missing_picks_are_filled_in_from_the_players_own_hand():
    game, _ = make_game(players=3)
    first = next(iter(game.hands))
    assert act(game, first, 1, card=game.hands[first][3])
    game.advance(game.deadline)
    assert game.phase == "ready" and len(game.deck) == 15
    assert all(len(kept) == 5 and set(kept) <= set(game.hands[key]) for key, kept in game.kept.items())
    assert game.hands[first][3] in game.deck


def test_a_right_guess_gets_the_card_for_the_guesser_and_the_clue_giver_and_the_next_comes_up():
    game, _ = make_game()
    now = draft(game)
    giver, guesser = game.giver, game.guessers()[0]
    card_id = game.card
    assert not guess_right(game, giver, now + 1)            # the clue giver can't guess
    assert guess_right(game, guesser, now + 1)
    assert game.got == [(card_id, guesser, 0)] and game.card not in (None, card_id)
    assert game.seats[guesser].score == 1 and game.seats[giver].score == 1
    view = game.view(now + 1, giver)
    assert view["target"]["id"] == game.card and view["can_skip"] and view["feed"][-1]["kind"] == "right"
    assert game.view(now + 1, guesser)["target"] is None    # only the clue giver sees the card


def test_any_anime_from_the_cards_franchise_counts():
    game, _ = make_game()
    now = draft(game)
    game.card = "mal:0"
    game.cards["mal:0"] = card(0)
    assert act(game, game.guessers()[0], now + 1, card=ANIME["sequel0"].id)
    assert game.got[-1][0] == "mal:0"


@pytest.mark.parametrize("stage", [0, 1, SKETCH])
def test_a_wrong_guess_locks_the_guesser_out_for_ten_seconds_in_every_stage(stage):
    game, _ = make_game()
    now = draft(game) + 1
    game.stage = stage
    guesser = game.guessers()[0]
    assert guess_wrong(game, guesser, now)
    view = game.view(now + 4, guesser)
    assert view["locked"] == 6 and view["lock_reason"] == "wrong"
    assert not guess_right(game, guesser, now + 9.9)
    assert guess_right(game, guesser, now + 10)


@pytest.mark.parametrize("stage", [0, 1, SKETCH])
def test_a_right_guess_locks_only_the_winner_for_six_seconds(stage):
    game, _ = make_game(cooldown_right=6, close_calls=0)
    now = draft(game) + 1
    game.stage = stage
    winner, other = game.guessers()[:2]
    solved = game.card
    assert guess_right(game, winner, now)
    assert game.card != solved
    view = game.player_view(now, winner)
    assert view["can_guess"] and view["locked"] == 6 and view["lock_reason"] == "right"
    assert game.player_view(now, other)["locked"] == 0
    assert act(game, other, now + .1, card=solved)
    assert game.feed[-1]["kind"] == "missed" and game.player_view(now + .1, other)["locked"] == 0
    assert guess_right(game, other, now + .7)
    assert not guess_right(game, winner, now + 5.9)
    assert guess_right(game, winner, now + 6)


def test_the_waits_follow_the_settings_and_zero_means_none():
    game, _ = make_game(cooldown=3, cooldown_right=0)
    now = draft(game) + 1
    guesser = game.guessers()[0]
    assert guess_right(game, guesser, now)
    assert game.player_view(now, guesser)["lock_reason"] is None
    assert guess_wrong(game, guesser, now + 1)
    assert game.player_view(now + 1, guesser)["locked"] == 3


def test_a_guess_naming_a_card_just_got_only_missed_it():
    game, _ = make_game(close_calls=0)
    now = draft(game)
    first, second = game.guessers()[:2]
    card_id = game.card
    assert guess_right(game, first, now + 1)
    assert act(game, second, now + 1 + LATE_GRACE / 2, card=card_id)
    assert game.feed[-1]["kind"] == "missed" and second not in game.locked
    assert act(game, second, now + 2 + LATE_GRACE, card=card_id)
    assert game.feed[-1]["kind"] == "wrong" and second in game.locked


def test_a_close_call_gets_the_card_too_and_the_answer_waits_for_it():
    game, names = make_game()
    now = draft(game)
    first, second, third = game.guessers()
    card_id, giver = game.card, game.giver
    assert guess_right(game, first, now + 1)
    assert game.card != card_id                             # the clue giver moves on at once
    for key in (None, second, third):                       # the answer's hidden from all who haven't got it...
        view = game.view(now + 2, key)
        assert view["got"][0]["hidden"] and view["got"][0]["cover"] == "" and card_id not in str(view["got"])
        assert view["feed"][-1] == {"name": names[first], "kind": "right", "title": None, "hidden": True}
    for key in (giver, first):                              # ...but not from the clue giver, nor whoever got it
        assert not game.view(now + 2, key)["got"][0].get("hidden")
    assert act(game, second, now + 2, card=card_id)                     # within the window: theirs too
    assert game.seats[second].score == 1 and game.seats[first].score == 1 and game.seats[giver].score == 1
    assert game.also == {0: [second]} and not game.view(now + 2, second)["got"][0].get("hidden")
    assert game.view(now + 2, None)["got"][0]["also"] == [names[second]]
    assert act(game, second, now + 2.6, card=card_id) and game.seats[second].score == 1    # once each
    assert act(game, first, now + 2.6, card=card_id) and game.seats[first].score == 1
    revision = game.revision
    game.tick(now + 1 + CLOSE_CALL)
    assert game.revision > revision                         # the window's shut: the pages get the answer
    view = game.view(now + 1 + CLOSE_CALL, third)
    assert view["got"][0]["id"] == card_id and view["feed"][-1]["title"] == game.cards[card_id].title
    assert act(game, third, now + 1 + CLOSE_CALL, card=card_id)         # as it shows: just missed, no lockout
    assert game.feed[-1]["kind"] == "missed" and third not in game.locked and game.seats[third].score == 0
    assert act(game, third, now + 1.1 + CLOSE_CALL + LATE_GRACE, card=card_id)       # past that: wrong
    assert game.feed[-1]["kind"] == "wrong" and third in game.locked
    game.advance(game.deadline)
    got = game.turn_record()["got"][0]
    assert got["by"] == names[first] and got["also"] == [names[second]]
    points = game.view(game.deadline, None)["points"]
    assert sorted((row["name"], row["points"], row["giver"]) for row in points) == sorted(
        [(names[giver], 1, True), (names[first], 1, False), (names[second], 1, False)])


def test_a_close_call_sent_before_times_up_still_counts_after():
    game, _ = make_game()
    now = draft(game)
    first, second = game.guessers()[:2]
    end = game.deadline
    card_id = game.card
    assert guess_right(game, first, end - 1)
    stale = {"game": game.id, "turn": game.turn, "phase": "turn"}
    assert not game.submit(second, {**stale, "card": game.card}, end + .5)      # a new card after time's up: no
    game.advance(end)
    assert game.phase == "result" and game.view(end + .5, second)["got"][0]["id"] == card_id   # the summary shows all
    assert game.submit(second, {**stale, "card": card_id}, end + .5)
    assert game.seats[second].score == 1
    assert not game.submit(second, {**stale, "card": card_id}, end - 1 + CLOSE_CALL + .1)


def test_without_close_calls_a_right_guess_shows_at_once():
    game, _ = make_game(close_calls=0)
    now = draft(game)
    first, second = game.guessers()[:2]
    card_id = game.card
    assert guess_right(game, first, now + 1)
    assert game.view(now + 1, second)["got"][0]["id"] == card_id
    assert act(game, second, now + 1.5, card=card_id) and game.feed[-1]["kind"] == "missed"
    assert game.seats[second].score == 0 and not game.view(now + 1, None)["settings"]["close_calls"]


def test_a_right_guess_has_no_wait_by_default():
    game, _ = make_game()
    now = draft(game)
    guesser = game.guessers()[0]
    assert Settings().cooldown_right == 0 and Settings().close_calls == 1
    assert guess_right(game, guesser, now + 1)
    assert game.view(now + 1, guesser)["locked"] == 0 and guess_right(game, guesser, now + 1 + 0.5)


def test_the_old_right_guess_wait_moves_to_none_and_a_custom_one_stays():
    from _app_scripts.queue_round import abridged

    try:
        abridged.load_settings({"cooldown_right": 6, "version": 2})
        config = abridged.settings_config()
        assert config["cooldown_right"] == 0 and config["close_calls"] == 1
        abridged.load_settings({"cooldown_right": 4, "close_calls": 0, "version": 2})
        config = abridged.settings_config()
        assert config["cooldown_right"] == 4 and config["close_calls"] == 0
        abridged.load_settings({"cooldown_right": 6, "version": abridged.SETTINGS_VERSION})
        assert abridged.settings_config()["cooldown_right"] == 6
    finally:
        abridged.load_settings({})


def test_skip_puts_the_card_back_and_another_comes_up_unless_its_the_last():
    game, _ = make_game()
    now = draft(game) + SKIP_WAIT
    skipped, left = game.card, len(game.pile) + 1
    assert not act(game, game.guessers()[0], now, choice="skip")
    assert act(game, game.giver, now, choice="skip")
    assert game.card != skipped and skipped in game.pile and len(game.pile) + 1 == left
    game.pile = []
    last = game.card
    assert act(game, game.giver, now + SKIP_WAIT + SKIP_STEP, choice="skip")
    assert game.card == last                                # the only one left comes up again


def test_skip_opens_a_while_into_the_turn_and_each_skip_makes_the_next_wait_longer():
    game, _ = make_game(turn=120)
    start = draft(game)
    giver = game.giver
    assert game.view(start, giver)["skip_in"] == SKIP_WAIT and game.view(start, game.guessers()[0])["skip_in"] is None
    assert not act(game, giver, start + SKIP_WAIT - 1, choice="skip")
    assert act(game, giver, start + SKIP_WAIT - .2, choice="skip")      # the page's clock can be a little ahead
    now, waits = start + SKIP_WAIT - .2, []
    for _ in range(3):
        wait = game.view(now, giver)["skip_in"]
        waits.append(wait)
        assert not act(game, giver, now + wait - 1, choice="skip")
        now += wait
        assert act(game, giver, now, choice="skip")
    assert waits == [SKIP_WAIT + SKIP_STEP, SKIP_WAIT + 2 * SKIP_STEP, SKIP_WAIT + 3 * SKIP_STEP] == [15, 20, 25]


def test_a_guess_naming_the_card_just_skipped_still_gets_it_and_the_skip_is_undone():
    game, _ = make_game(turn=120)
    now = draft(game) + SKIP_WAIT
    giver, first, second = game.giver, *game.guessers()[:2]
    skipped = game.card
    assert act(game, giver, now, choice="skip")
    up = game.card
    assert act(game, first, now + SKIP_GRACE - .1, card=skipped)
    assert game.got == [(skipped, first, 0)] and game.card == up and skipped not in game.pile
    assert game.seats[first].score == 1 and game.seats[giver].score == 1
    assert [entry["kind"] for entry in game.feed] == ["right"]          # no skip in the log
    assert game.skips == 0 and game.view(now + SKIP_GRACE, giver)["skip_in"] == 0      # the wait as before the skip
    later = game.card
    assert act(game, giver, now + 3, choice="skip")
    assert act(game, second, now + 3 + SKIP_GRACE + .1, card=later)     # too late: it's back in the pile
    assert game.feed[-1]["kind"] == "wrong" and later in game.pile


def test_a_turn_starts_with_a_countdown_with_no_card_and_the_clock_stopped():
    game, _ = make_game()
    end = draft(game, start=False)
    giver, guesser = game.giver, game.guessers()[0]
    assert game.card is None and game.deadline == end + READY_SECONDS
    view = game.view(end + 1, giver)
    assert view["role"] == "giver" and view["target"] is None and not view["can_skip"]
    assert view["left"] == len(game.deck)
    assert not game.view(end + 1, guesser)["can_guess"] and not guess_wrong(game, guesser, end + 1)
    assert game.badge_name() == game.seats[giver].name
    game.advance(end + READY_SECONDS)
    assert game.phase == "turn" and game.card is not None and game.giver == giver


@pytest.mark.parametrize(("stage", "seconds"), [(0, 60), (1, 60), (SKETCH, 90)])
def test_a_turn_is_a_minute_and_a_half_in_sketch(stage, seconds):
    game, _ = make_game()
    end = draft(game, start=False)
    game.stage = stage
    game.advance(end + READY_SECONDS)
    assert game.remaining(end + READY_SECONDS) == seconds


def test_the_clue_giver_leaving_in_the_countdown_ends_the_turn():
    game, _ = make_game()
    end = draft(game, start=False)
    assert game.sit_out(game.giver, True, end + 1)
    assert game.phase == "result" and "left" in game.status and game.got == []


def test_a_clue_givers_connection_dropping_at_the_end_of_the_countdown_gets_the_usual_grace():
    game, names = make_game()
    end = draft(game, start=False)
    giver = game.giver
    game.synchronize_players({key: name for key, name in names.items() if key != giver}, end + 4)
    game.tick(end + 4)
    game.tick(end + READY_SECONDS)
    assert game.phase == "turn"                             # it starts: they may be back in a moment...
    game.synchronize_players(names, end + 6)
    game.tick(end + 4 + GIVER_GRACE)
    assert game.phase == "turn" and game.giver == giver     # ...and they were
    game.synchronize_players({key: name for key, name in names.items() if key != giver}, end + 20)
    game.tick(end + 20)
    game.tick(end + 20 + GIVER_GRACE)
    assert game.phase == "result" and "left" in game.status


def test_running_out_mid_turn_announces_the_next_stage_and_the_clue_giver_carries_on():
    game, _ = make_game(turn=45, carry=15)
    now = draft(game)
    giver, guesser = game.giver, game.guessers()[0]
    game.pile = []
    assert guess_right(game, guesser, now + 40)             # 5 seconds left
    assert game.phase == "stage" and game.stage == 1 and game.carry == 15
    assert len(game.pile) == len(game.deck) and game.card is None
    assert not guess_right(game, guesser, now + 41)          # nothing to guess during the announcement
    game.advance(now + 40 + STAGE_SECONDS)                  # no countdown: the clue giver's already going
    assert game.phase == "turn" and game.giver == giver and game.remaining(now + 40 + STAGE_SECONDS) == 15
    assert game.card is not None and len(game.pile) == len(game.deck) - 1
    assert game.view(now + 40 + STAGE_SECONDS, giver)["skip_in"] == SKIP_WAIT     # Skip waits again


def test_a_stage_keeps_the_time_left_when_its_more_than_the_carry():
    game, _ = make_game(turn=45, carry=15)
    now = draft(game)
    game.pile = []
    assert guess_right(game, game.guessers()[0], now + 5)
    assert game.carry == pytest.approx(40)


def test_carrying_on_into_sketch_keeps_the_same_share_of_its_longer_turn():
    game, _ = make_game(turn=60, turn_sketch=90)
    now = draft(game)
    game.stage = 1
    game.pile = []
    assert guess_right(game, game.guessers()[0], now + 30)  # half a turn left
    assert game.stage == SKETCH and game.carry == pytest.approx(45)


def test_the_game_ends_when_the_sketch_stage_runs_out():
    game, _ = make_game()
    now = draft(game)
    game.stage = SKETCH
    game.pile = []
    guesser = game.guessers()[0]
    assert guess_right(game, guesser, now + 1)
    assert game.phase == "result" and game.done
    assert game.view(now + 1)["next_giver"] is None
    game.advance(game.deadline)
    assert game.phase == "finished"


def test_times_up_puts_the_card_back_and_the_next_player_gives_clues():
    game, _ = make_game()
    now = draft(game)
    first, card_id = game.giver, game.card
    order = game.rotation
    game.advance(game.deadline)
    assert game.phase == "result" and card_id in game.pile and game.card is None
    assert game.view(game.deadline)["next_giver"] == game.seats[order[(order.index(first) + 1) % len(order)]].name
    game.advance(game.deadline)
    assert game.phase == "ready" and game.giver == order[(order.index(first) + 1) % len(order)]
    assert game.feed == [] and game.got == [] and game.card is None


def test_the_turn_summary_shows_the_cards_got_and_the_points():
    game, _ = make_game()
    now = draft(game)
    giver, guesser = game.giver, game.guessers()[0]
    got = []
    for step in range(3):
        got.append(game.card)
        assert guess_right(game, guesser, now + 1 + step * 7)     # each after the last one's wait
    game.advance(game.deadline)
    view = game.view(game.deadline)
    assert [entry["id"] for entry in view["got"]] == got
    assert {entry["name"]: entry["points"] for entry in view["points"]} == {
        game.seats[giver].name: 3, game.seats[guesser].name: 3}
    assert view["playing"] == got[-1]       # the last card's theme plays
    assert game.turn_record()["got"][0]["by"] == game.seats[guesser].name


def test_the_turn_summary_distinguishes_a_card_solved_in_two_stages(monkeypatch):
    game, _ = make_game(players=3, deck=6)
    now = draft(game)
    guesser = game.guessers()[0]
    while game.phase == "turn":
        now += 7                                            # past the wait after a right guess
        assert guess_right(game, guesser, now)
    now = game.deadline
    game.advance(now)
    repeated = game.card
    assert guess_right(game, guesser, now + 1)
    game.advance(game.deadline)

    view = game.view(game.deadline)
    assert [entry["stage"] for entry in view["got"] if entry["id"] == repeated] == [0, 1]
    assert [entry["stage"] for entry in game.turn_record()["got"] if entry["anime"] == game.cards[repeated].title] == [
        "Describe", "One word"]
    stage, _frames, _labels = make_stage(monkeypatch)
    stage.render(view, game.deadline, game.revision)
    assert [entry["stage"] for _box, entry in stage.hitboxes if entry["id"] == repeated] == [0, 1]


def test_the_turn_ends_if_the_clue_giver_leaves():
    game, names = make_game()
    now = draft(game)
    giver, card_id = game.giver, game.card
    assert game.sit_out(giver, True, now + 1)
    assert game.phase == "result" and card_id in game.pile and "left" in game.status
    game.sit_out(giver, False, now + 2)
    game.advance(game.deadline)             # the next turn's countdown...
    start = game.deadline
    game.advance(start)                     # ...and the turn
    assert game.phase == "turn"
    game.synchronize_players({key: name for key, name in names.items() if key != game.giver}, start + 1)
    game.tick(start + 1)
    game.tick(start + GIVER_GRACE)          # a dropped connection gets a moment to come back first
    assert game.phase == "turn"
    game.tick(start + 1 + GIVER_GRACE)
    assert game.phase == "result"


def test_a_late_joiner_guesses_straight_away_and_joins_the_end_of_the_order():
    game, names = make_game()
    now = draft(game)
    game.synchronize_players({**names, "late": "Late"}, now + 1)
    assert game.rotation[-1] == "late" and "late" not in game.hands
    assert guess_right(game, "late", now + 2)


def test_the_sketch_stage_draws_a_blank_page_for_each_card():
    game, _ = make_game()
    now = draft(game)
    giver = game.giver
    ink = {"kind": "ink", "ops": [STROKE]}
    assert not game.submit(giver, {"game": game.id, "turn": game.page, **ink}, now + 1)     # not in Describe
    game.stage = SKETCH
    assert not game.submit(game.guessers()[0], {"game": game.id, "turn": game.page, **ink}, now + 1)
    assert not game.submit(giver, {"game": game.id, "turn": game.page - 1, **ink}, now + 1)     # an old page
    assert game.submit(giver, {"game": game.id, "turn": game.page, **ink}, now + 1)
    assert game.strokes == [STROKE] and game.view(now + 1)["strokes"] == [STROKE]
    page = game.page
    assert guess_right(game, game.guessers()[0], now + 2)
    assert game.strokes == [] and game.page > page          # the next card: a blank page
    view = game.view(now + 2, giver)
    assert "cover" not in view["target"] and view["can_draw"]      # no copying the cover


def test_card_details_go_only_to_the_drafter_and_to_the_clue_giver_with_the_title_blanked():
    game, _ = make_game()
    drafter, other = list(game.hands)[:2]
    card_id = game.hands[drafter][0]
    info = game.card_info(drafter, card_id)
    assert info["synopsis"] == [[game.cards[card_id].synopsis, False]] and not info["blanked"]
    assert game.card_info(other, card_id) is None
    now = draft(game)
    clue = game.card_info(game.giver, game.card)
    assert clue["blanked"] and [text for text, blank in clue["synopsis"] if blank] == ["Show", "shows"]
    assert game.card_info(game.guessers()[0], game.card) is None


def test_the_synopsis_loses_its_credit_and_blanks_the_title_words():
    assert clean_synopsis("A story.\n\n[Written by MAL Rewrite]") == "A story."
    assert clean_synopsis("Text (Source: Crunchyroll) more") == "Text\n\nmore"
    assert title_words("The Promised Neverland Season 2", "Yakusoku no Neverland") == {
        "promised", "neverland", "yakusoku"}
    pieces = segments("Claymores fight. A Claymore's sword.", {"claymore"})
    assert [text for text, blank in pieces if blank] == ["Claymores", "Claymore's"]
    assert "".join(text for text, _blank in pieces) == "Claymores fight. A Claymore's sword."


def make_stage(monkeypatch, size=(1920, 1080)):
    from types import SimpleNamespace
    from PIL import Image
    from _app_scripts.playback import osd_text
    from _app_scripts.queue_round import party_stage
    from _app_scripts.queue_round.abridged_stage import Stage
    from mpv_fake import Player as FakeMpv

    labels = {}
    monkeypatch.setattr(osd_text, "set_countdown", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(osd_text, "set_floating_text", lambda name, value, **_kwargs: labels.__setitem__(name, value))
    monkeypatch.setattr(osd_text, "osd_command", lambda *_args: None)
    monkeypatch.setattr(party_stage, "_fetch_cover", lambda _url: party_stage.Art(Image.new("RGBA", (70, 100), "red")))
    frames = []
    return Stage(SimpleNamespace(_p=FakeMpv(frames), get_osd_size=lambda: size)), frames, labels


def test_every_phase_renders_with_its_header_and_info(monkeypatch):
    stage, frames, labels = make_stage(monkeypatch)
    game = Game([card(i) for i in range(60)], Settings(deck=12, cooldown_right=0), Catalog(), rng=random.Random(5))
    game.synchronize_players({f"seat{i}": f"Player {i}" for i in range(4)}, 0)
    stage.render(game.view(0), 0, game.revision)
    assert labels[stage.HEADER] == "ABRIDGED"
    game.advance(0)
    game.advance(0)
    stage.render(game.view(1), 1, game.revision)
    assert labels[stage.HEADER] == "DRAFT YOUR CARDS" and labels[stage.INFO] == "KEEP 3 OF YOUR 9 ON THE PLAYER PAGE"
    end = draft(game, start=False)
    stage.render(game.view(end), end, game.revision)
    assert labels[stage.HEADER] == "STAGE 1 · DESCRIBE" and labels[stage.INFO] == "GET READY · GUESS ON THE PLAYER PAGE"
    end = game.deadline
    game.advance(end)
    guess_right(game, next(key for key in game.guessers()), end + 1)
    guess_wrong(game, game.guessers()[1], end + 2)
    stage.render(game.view(end + 2), end + 2, game.revision)
    assert not stage.hitboxes       # the card got is face down while a close call could still get it
    stage.render(game.view(end + 1 + CLOSE_CALL), end + 1 + CLOSE_CALL, game.revision)
    assert not stage.hitboxes       # turning over...
    stage.render(game.view(end + 1.5 + CLOSE_CALL), end + 1.5 + CLOSE_CALL, game.revision)
    assert labels[stage.HEADER] == "STAGE 1 · DESCRIBE" and stage.hitboxes      # ...turned over
    while game.phase == "turn":
        end += 1
        guess_right(game, game.guessers()[0], end)
    stage.render(game.view(end), end, game.revision)
    assert game.phase == "stage" and labels[stage.HEADER] == "STAGE 2 · ONE WORD"
    assert labels[stage.INFO] == "THE SAME DECK, SHUFFLED"
    game.advance(game.deadline)
    game.advance(game.deadline)
    stage.render(game.view(game.deadline + 1), game.deadline + 1, game.revision)
    assert game.phase == "result" and labels[stage.HEADER] == f"PLAYER {game.giver[-1]} HELPED SOLVE 12"
    game.finish(200)
    stage.render(game.view(200), 200, game.revision)
    assert labels[stage.HEADER] == "FINAL STANDINGS"
    assert len(frames) == 9 and all(frame.size == (1920, 1080) for frame in frames)


def test_a_card_got_pops_up_on_the_screen_and_rings_once(monkeypatch):
    stage, frames, _labels = make_stage(monkeypatch)
    game, _ = make_game()
    end = draft(game)
    stage.render(game.view(end), end, game.revision)
    assert stage.frame_sound is None
    guess_right(game, game.guessers()[0], end + 1)
    stage.render(game.view(end + 1), end + 1, game.revision)
    assert stage.frame_sound == ("right", 0)
    painted = len(frames)
    stage.render(game.view(end + 1.5), end + 1.5, game.revision)
    assert len(frames) > painted and stage.frame_sound == ("right", 0)      # the pop grows: same cue, no second ring
    stage.render(game.view(end + 3), end + 3, game.revision)
    assert stage.frame_sound is None


def test_only_the_screen_gets_how_long_a_close_call_window_has_left():
    game, _ = make_game()
    now = draft(game)
    first, second, _third = game.guessers()
    assert guess_right(game, first, now + 1)
    assert game.view(now + 2, None)["got"][0]["closes"] == round(CLOSE_CALL - 1, 2)
    assert "closes" not in game.view(now + 2, second)["got"][0]         # the pages get nothing new each moment
    assert "closes" not in game.view(now + 1 + CLOSE_CALL, None)["got"][0]


def test_a_close_call_window_drains_then_the_card_turns_over_in_its_place_with_a_flick(monkeypatch):
    stage, frames, _labels = make_stage(monkeypatch)
    game, _ = make_game()
    end = draft(game)
    stage.render(game.view(end), end, game.revision)
    guess_right(game, game.guessers()[0], end + 1)
    stage.render(game.view(end + 1), end + 1, game.revision)
    assert stage.frame_sound == ("right", 0) and stage.popped[1:] == (0, end + 1)
    painted = len(frames)
    for moment in (end + 3, end + 3.5):         # the pop's over; the bar's still draining
        stage.render(game.view(moment), moment, game.revision)
    assert len(frames) == painted + 2 and frames[-1].tobytes() != frames[-2].tobytes()
    assert stage.frame_sound is None
    shut = end + 1 + CLOSE_CALL
    game.tick(shut)
    stage.render(game.view(shut), shut, game.revision)
    assert stage.flips == {0: shut} and stage.frame_sound == ("card_up", 0)     # no second pop: it turns in its place
    assert not stage.hitboxes
    stage.render(game.view(shut + .2), shut + .2, game.revision)         # turning over: the same cue, no second flick
    assert stage.frame_sound == ("card_up", 0) and frames[-1].tobytes() != frames[-2].tobytes()
    stage.render(game.view(shut + .5), shut + .5, game.revision)         # turned over
    assert stage.frame_sound is None and stage.hitboxes
    painted = len(frames)
    stage.render(game.view(shut + .7), shut + .7, game.revision)         # then held still
    assert len(frames) == painted


def test_a_card_turns_over_after_another_card_s_pop(monkeypatch):
    from _app_scripts.queue_round.abridged_stage import POP_SECONDS
    stage, _frames, _labels = make_stage(monkeypatch)
    game, _ = make_game()
    end = draft(game)
    first, second, _third = game.guessers()
    stage.render(game.view(end), end, game.revision)
    guess_right(game, first, end + 1)
    stage.render(game.view(end + 1), end + 1, game.revision)
    late = end + CLOSE_CALL + .5                # the next card's got just before the first's window shuts
    guess_right(game, second, late)
    stage.render(game.view(late), late, game.revision)
    assert stage.popped[1:] == (1, late) and stage.frame_sound == ("right", 1)
    shut = end + 1 + CLOSE_CALL
    game.tick(shut)
    stage.render(game.view(shut), shut, game.revision)
    assert stage.reveals == [(0, shut)] and not stage.flips              # the got card keeps its moment (and ring)...
    assert stage.frame_sound == ("right", 1)
    after = late + POP_SECONDS
    stage.render(game.view(after), after, game.revision)
    assert stage.flips == {0: after} and stage.frame_sound == ("card_up", 0)    # ...then the first turns over


def test_the_countdown_shows_the_stage_cards_and_ticks_the_last_three_seconds(monkeypatch):
    stage, frames, labels = make_stage(monkeypatch)
    game, _ = make_game()
    end = draft(game, start=False)
    stage.render(game.view(end), end, game.revision)
    assert stage.frame_sound is None and stage.strip
    painted, sounds = len(frames), []
    for step in (1.5, 2.5, 3.5, 4.5):      # 4, 3, 2 and 1 seconds left
        stage.render(game.view(end + step), end + step, game.revision)
        sounds.append(stage.frame_sound)
    assert sounds == [None, ("tick_3", 3), ("tick_2", 2), ("tick_1", 1)]
    assert len(frames) == painted + 4       # the count repaints each second


def test_the_sketch_stage_shows_the_drawing_and_only_the_latest_cards_got(monkeypatch):
    stage, frames, labels = make_stage(monkeypatch)
    game, _ = make_game(players=3, deck=12, cooldown_right=0)
    end = draft(game)
    now = end
    while not (game.stage == SKETCH and game.phase == "turn"):
        if game.phase == "turn" and guess_right(game, game.guessers()[0], now):
            pass
        else:
            game.advance(now)
        now += 1
    giver = game.giver
    assert game.submit(giver, {"game": game.id, "turn": game.page, "phase": "draw", "kind": "ink",
                               "ops": [[0, 2, 0, 100, 100, 600, 600]]}, now)
    stage.render(game.view(now), now, game.revision)
    assert labels[stage.HEADER] == "STAGE 3 · SKETCH"
    frame = frames[-1]
    assert sum(1 for pixel in frame.getdata() if pixel[:3] == (255, 255, 255) and pixel[3] == 255) > 100000
    assert len(stage.hitboxes) < len(game.got)       # a narrow column: the latest cards got, not all of them


def team_game(teams, players=4):
    game = Game([card(i) for i in range(60)], Settings(), Catalog(), rng=random.Random(5))
    game.synchronize_players({f"seat{i}": f"Player {i}" for i in range(players)}, 0)
    game.set_teams(teams, sorted(set(teams.values())), True)
    game.advance(0)
    game.advance(0)
    return game


def test_teams_only_the_clue_givers_team_guesses():
    game = team_game({"seat0": "A", "seat1": "A", "seat2": "B", "seat3": "B"})
    now = draft(game)
    giver = game.giver
    mate = next(key for key in game.rotation if key != giver and game.teams[key] == game.teams[giver])
    rival = next(key for key in game.rotation if game.teams[key] != game.teams[giver])
    assert game.guessers() == [mate] and game.turn_team == game.teams[giver]
    view = game.view(now + 1, rival)
    assert not view["can_guess"] and view["role"] == "watcher" and not view["plays_turn"]
    assert game.view(now + 1, mate)["can_guess"]
    assert not guess_right(game, rival, now + 1)
    assert guess_right(game, mate, now + 1)
    assert game.seats[mate].score == 1 and game.seats[giver].score == 1 and game.seats[rival].score == 0


def test_teams_have_no_close_calls():
    game = team_game({"seat0": "A", "seat1": "A", "seat2": "A", "seat3": "B", "seat4": "B", "seat5": "B"}, players=6)
    now = draft(game)
    first, second = game.guessers()[:2]
    card_id = game.card
    assert guess_right(game, first, now + 1)
    assert not game.view(now + 1, None)["got"][0].get("hidden")         # the answer shows at once
    assert act(game, second, now + 1.5, card=card_id) and game.feed[-1]["kind"] == "missed"
    assert game.seats[second].score == 0 and not game.view(now + 1, None)["settings"]["close_calls"]


def test_teams_clue_givers_go_team_by_team():
    game = team_game({"seat0": "A", "seat1": "A", "seat2": "B", "seat3": "B", "seat4": "B"}, players=5)
    now = draft(game)
    teams = []
    for _ in range(4):
        teams.append(game.teams[game.giver])
        if game.phase != "turn":
            break
        game.advance(game.deadline)         # time's up
        assert game.view(game.deadline)["next_giver"] is not None
        game.advance(game.deadline)         # the next turn's countdown...
        game.advance(game.deadline)         # ...and the turn
    assert teams[:4] == [teams[0], teams[1], teams[0], teams[1]] and teams[0] != teams[1]
