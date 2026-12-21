import random

from _app_scripts.queue_round.party_game import ALL_IN_SECONDS, RECAP_SECONDS, START_SECONDS
from _app_scripts.queue_round.witness_game import (
    CUTS, DONE, LINEUP, LINEUP_REVEAL_SECONDS, QUESTIONS, QUESTION_SECONDS, RETURN_SECONDS, SPOTLIGHT_PHASES,
    SUSPENSE, Game, Settings, Suspect, letter,
)


THEMES = ("Adventure", "Decisions", "Habits", "Mischief", "Teamwork")
QUESTION_DECK = [(f"q{index}", THEMES[index % len(THEMES)], f"Would they do thing {index}?") for index in range(40)]


def deck(anime=30, per=3):
    """anime groups of characters, a third in each popularity group."""
    return [Suspect(f"char:mal:{group}:c{index}", f"Char {group}-{index}", f"https://example.com/{group}-{index}.png",
                    f"Anime {group}", f"mal:{group}", (f"anime{group}-OP1.webm",), f"anime{group}-OP1.webm", group % 3)
            for group in range(anime) for index in range(per)]


def make_game(players=4, start=True, seed=5, cards=None, past=None, **settings):
    game = Game(cards or deck(), Settings(**settings), questions=QUESTION_DECK, rng=random.Random(seed), past=past)
    names = {f"seat{i}": f"Player {i}" for i in range(players)}
    game.synchronize_players(names, 0)
    if start:
        game.advance(0)                 # the host starts: the countdown
        game.advance(START_SECONDS)     # ...over: the first case
    return game, names


def act(game, key, now=10, **event):
    return game.submit(key, {"game": game.id, "turn": game.turn, "phase": game.phase,
                             "role_revision": game.role_revision, **event}, now)


def ask(game, answer="yes", now=10, index=0):
    return act(game, game.witness, now, question=game.offers[index], choice=answer)


def innocents(game, key):
    """Places this guesser can still cut, the target last."""
    cut = game._cut_by(key)
    return [place for place in range(LINEUP) if place not in cut and place != game.target]


def cut(game, key, places, now=10, lock=True):
    kept = [place for place in game.keep_options(key) if place not in places]
    if not lock:
        kept = kept[:game.needed(key) - 1]
    for place in kept:
        assert act(game, key, now, choice=str(place))
    if lock:
        assert act(game, key, now, choice=DONE)


def close(game, now=200):
    """Run the clock out on the phase."""
    game.advance(now)
    return now


def present_question(game, now=10, answer="yes"):
    assert ask(game, answer=answer, now=now)
    assert game.phase == "question"
    return close(game, game.deadline)


# ── dealing ───────────────────────────────────────────────────────────────
def test_the_lineup_is_one_character_from_each_of_twelve_anime_mixing_the_popularity_groups():
    game, _ = make_game()
    groups = [game.cards[card_id].group for card_id in game.lineup]
    assert len(game.lineup) == LINEUP and len(set(groups)) == LINEUP
    assert sorted(game.cards[card_id].tier for card_id in game.lineup) == [0] * 4 + [1] * 4 + [2] * 4
    assert 0 <= game.target < LINEUP


def test_the_lineup_takes_the_freshest_anime_and_characters():
    past = {f"anime:mal:{group}": 1 for group in range(18)}
    game, _ = make_game(past=past)
    assert all(int(game.cards[card_id].group.split(":")[1]) >= 18 for card_id in game.lineup)


def test_the_witness_is_offered_three_questions_from_different_themes():
    game, _ = make_game()
    themes = [game.questions[qid][0] for qid in game.offers]
    assert len(game.offers) == 3 and len(set(themes)) == 3
    first = list(game.offers)
    assert ask(game)
    assert game.offers and not set(game.offers) & {game.asked[0][0]}
    assert game.offers != first


# ── the case ──────────────────────────────────────────────────────────────
def test_only_the_witness_sees_the_target_and_names_stay_hidden():
    game, names = make_game()
    witness = game.witness
    guesser = game.guessers()[0]
    secret = game.view(1, witness)["secret"]
    assert secret["place"] == game.target and secret["name"] == game.cards[game.lineup[game.target]].name
    for key in (guesser, None):
        view = game.view(1, key)
        assert view["secret"] is None and view["offers"] == []
        assert all(portrait["name"] is None and portrait["title"] == f"Suspect {portrait['letter']}"
                   and not portrait["id"].startswith("char:") for portrait in view["lineup"])
    shown, _ = make_game(names=True)
    assert all(portrait["name"] for portrait in shown.view(1)["lineup"])


def test_an_answer_opens_the_first_cut_and_the_next_answer_waits_for_the_cut():
    game, _ = make_game()
    assert game.phase == "ask"
    assert ask(game, "no", now=10)
    assert game.phase == "question" and game.deadline == 10 + QUESTION_SECONDS
    assert not act(game, game.guessers()[0], 11, choice="0")
    assert not game.view(11, game.guessers()[0])["can_cut"]
    assert game.view(11)["asked"][0]["answer"] == "no"
    now = close(game, game.deadline)
    assert game.phase == "cut" and game.needed() == 8
    assert game.deadline == now + game.settings.cut
    # The witness answers the next one while the others cut: held, and still theirs to change.
    assert ask(game, "yes", now=now + 1)
    assert ask(game, "no", now=now + 2, index=1)
    assert game.pending == (game.offers[1], "no")
    assert len(game.view(now + 3)["asked"]) == 1
    assert game.view(now + 3)["pending"] is None and game.view(now + 3, game.witness)["pending"]["answer"] == "no"
    close(game, game.deadline)
    assert game.phase == "question" and len(game.asked) == 2
    close(game, game.deadline)
    assert game.phase == "cut" and game.needed() == 5 and len(game.asked) == 2


def test_a_late_witness_gets_a_clock_of_their_own_and_one_let_run_out_goes_unanswered():
    game, _ = make_game()
    present_question(game)
    now = close(game, game.deadline)
    assert game.phase == "ask" and game.deadline == now + game.settings.ask
    close(game, now + game.settings.ask)
    assert game.phase == "question" and game.asked[-1] == (None, None)
    assert game.view(now + game.settings.ask + 1)["asked"][-1]["answer"] is None
    close(game, game.deadline)
    assert game.phase == "cut"


def test_no_first_answer_skips_the_case_to_the_next_witness():
    game, _ = make_game()
    first = game.witness
    close(game, START_SECONDS + game.settings.ask)
    assert game.phase == "ask" and game.witness != first and game.rounds == 0
    assert "didn’t answer" in game.skip_note


def test_shortlists_must_be_full_new_and_lock_in_cuts_the_clock():
    game, _ = make_game()
    now = present_question(game)
    first, second, third = game.guessers()
    assert not act(game, first, now, choice=DONE)                    # nothing picked yet
    kept = game.keep_options(first)[4:]
    excluded = game.keep_options(first)[:4]
    for place in kept[:-1]:
        assert act(game, first, now, choice=str(place))
    assert not act(game, first, now, choice=DONE)                    # 7 of 8
    assert act(game, first, now, choice=str(kept[-1]))
    assert not act(game, first, now, choice=str(excluded[0]))        # 9 of 8
    assert act(game, first, now, choice=DONE)
    for key in (second, third):
        cut(game, key, innocents(game, key)[:4], now=now)
    assert game.deadline == now + ALL_IN_SECONDS
    now = close(game, game.deadline)
    while game.phase in SPOTLIGHT_PHASES:
        now = close(game, game.deadline)
    # A portrait cut before can't be cut again.
    now = present_question(game, now)
    assert game.needed(first) == 5 and not act(game, first, now, choice=str(excluded[0]))


def test_incomplete_shortlist_keeps_the_previous_suspects_and_earns_no_point():
    game, _ = make_game()
    now = present_question(game)
    first = game.guessers()[0]
    assert act(game, first, now, choice=str(game.target))
    for key in game.guessers()[1:]:
        cut(game, key, innocents(game, key)[:4], now=now)
    now = close(game, game.deadline)
    assert game.cuts[first] == [[]] and game.safe_cut_count(first) == 0
    now = present_question(game, now)
    assert game.needed(first) == 5 and game.view(now, first)["keep_options"] == list(range(LINEUP))
    cut(game, first, innocents(game, first)[:7], now=now)
    for key in game.guessers()[1:]:
        cut(game, key, innocents(game, key)[:3], now=now)
    close(game, game.deadline)
    assert game.safe_cut_count(first) == 1


def test_a_portrait_everyone_cut_steps_into_the_spotlight_and_is_cleared():
    game, _ = make_game()
    now = present_question(game)
    shared = innocents(game, game.guessers()[0])[:4]
    for key in game.guessers():
        cut(game, key, shared, now=now)
    now = close(game, game.deadline)
    assert game.phase == "spotlight" and sorted(game.spotlights) == sorted(shared)
    spot = game.view(now)["spotlight"]
    assert spot["name"] and spot["anime"] and spot["verdict"] is None
    assert "number" not in spot and "of" not in spot
    assert game.view(now)["playing"] == game.lineup[spot["place"]]
    now = close(game, now + SUSPENSE)
    assert game.phase == "verdict" and game.view(now)["spotlight"]["verdict"] == "innocent"
    now = close(game, game.deadline)
    assert game.phase == "return" and game.deadline == now + RETURN_SECONDS
    assert game.cleared == [spot["place"]]
    while game.phase in SPOTLIGHT_PHASES:
        now = close(game, game.deadline)
    assert sorted(game.cleared) == sorted(shared)
    assert game.phase == "ask"          # no answer held: the witness's turn
    lineup = game.view(now)["lineup"]
    assert all(lineup[place]["cleared"] and lineup[place]["name"] for place in shared)
    assert game.view(now)["playing"] == game.lineup[game.cleared[-1]]       # its theme carries on


def test_a_portrait_everyone_cut_across_different_cuts_is_spotlit_too():
    game, _ = make_game(players=3)
    first, second = game.guessers()
    now = present_question(game)
    place = innocents(game, first)[0]
    others = [p for p in innocents(game, first) if p != place]
    cut(game, first, [place, *others[:3]], now=now)
    cut(game, second, others[3:7], now=now)
    now = close(game, game.deadline)
    assert game.phase == "ask"          # nothing everyone cut
    now = present_question(game, now)
    cut(game, second, [place, *others[7:9]], now=now)
    cut(game, first, [p for p in innocents(game, first) if p not in others[7:9]][:3], now=now)
    close(game, game.deadline)
    # (one cut in the first cut, the other in the second, and whatever else they've both cut by now)
    assert place in game.spotlights
    assert set(game.spotlights) == game._cut_by(first) & game._cut_by(second)


def test_everyone_cutting_the_target_ends_the_case_in_the_spotlight():
    game, _ = make_game()
    now = present_question(game)
    target = game.target
    for key in game.guessers():
        cut(game, key, [target, *innocents(game, key)[:3]], now=now)
    close(game, game.deadline)
    while game.phase in SPOTLIGHT_PHASES and game.spotlights[game.spot_index] != target:
        game.advance(game.deadline)
    assert game.view(game.deadline - .1)["spotlight"]["place"] == target
    game.advance(game.deadline)
    assert game.phase == "verdict" and game.view(game.deadline - .1)["spotlight"]["verdict"] == "culprit"
    game.advance(game.deadline)
    assert game.phase == "reveal" and game.caught and game.scored
    assert game.results == {}           # the target cut in the first cut, and no final guess
    reveal = game.view(game.deadline - 1)["reveal"]
    assert reveal["caught"] and reveal["place"] == target and len(reveal["cut_by"]) == 3
    assert game.view(game.deadline - 1)["playing"] == game.lineup[target]
    now = close(game, game.deadline)
    assert game.phase == "lineup_reveal" and game.deadline == now + LINEUP_REVEAL_SECONDS
    view = game.view(now)
    assert view["reveal"]["caught"] and view["playing"] == game.lineup[target]
    assert all(card["name"] and card["cleared"] == (card["place"] != target) for card in view["lineup"])
    assert view["lineup"][target]["target"]
    close(game, game.deadline)
    assert game.phase == "recap" and game.rounds == 1


def play_cuts(game, plan, now=10):
    """Every cut per plan (key -> per cut, "safe", "short" or "target"), up to the final guess."""
    for index in range(len(CUTS)):
        now = present_question(game, now)
        for key in game.guessers():
            way = plan[key][index]
            free = [place for place in game.keep_options(key) if place != game.target]
            count = len(game.keep_options(key)) - game.needed(key)
            if way == "target":
                cut(game, key, [game.target, *free[:count - 1]], now=now)
            elif way == "safe":
                cut(game, key, free[-count:], now=now)
            else:
                cut(game, key, free[-(count - 1):], now=now, lock=False)
        now = close(game, now + game.settings.cut)
        while game.phase in SPOTLIGHT_PHASES:
            now = close(game, game.deadline)
    now = present_question(game, now)
    assert game.phase == "guess"
    return now


def play_case(game, plan, guesses, now=10):
    now = play_cuts(game, plan, now)
    for key, place in guesses.items():
        assert act(game, key, now, choice=str(place))
    now = close(game, now + game.settings.guess)
    while game.phase in SPOTLIGHT_PHASES:
        now = close(game, game.deadline)
    return now


def test_two_player_case_checks_each_exclusion_and_scores_the_final_guess():
    game, _ = make_game(players=2)
    guesser, = game.guessers()
    play_case(game, {guesser: ("safe", "safe", "safe")}, {guesser: game.target})
    assert game.phase == "reveal" and game.results == {guesser: 5, game.witness: 4}
    assert len(game.cleared) == sum(CUTS) and set(game.cleared) == game._cut_by(guesser)


def test_two_player_case_ends_early_if_the_guesser_rules_out_the_target():
    game, _ = make_game(players=2)
    guesser, = game.guessers()
    now = present_question(game)
    cut(game, guesser, [game.target, *innocents(game, guesser)[:3]], now)
    close(game, game.deadline)
    assert game.phase == "spotlight" and game.target in game.spotlights
    while game.phase in SPOTLIGHT_PHASES:
        close(game, game.deadline)
    assert game.phase == "reveal" and game.caught and game.results == {}


def test_a_group_case_does_not_reveal_exclusions_from_just_one_remaining_guesser():
    game, names = make_game(players=3)
    first, second = game.guessers()
    now = present_question(game)
    game.synchronize_players({key: name for key, name in names.items() if key != second}, now)
    cut(game, first, innocents(game, first)[:4], now)
    close(game, game.deadline)
    assert game.phase == "ask" and game.cleared == []


def test_scoring_safe_cuts_until_the_target_the_final_guess_and_the_witness():
    game, _ = make_game()
    first, second, third = game.guessers()
    target = game.target
    wrong = next(place for place in range(LINEUP) if place != target)
    plan = {first: ("safe", "safe", "safe"), second: ("safe", "target", "safe"), third: ("short", "safe", "safe")}
    play_case(game, plan, {first: target, second: target, third: wrong})
    assert game.phase == "reveal"
    assert game.results == {first: 3 + 2, second: 1 + 2, third: 2, game.witness: 3}
    reveal = game.view(game.deadline - 1)["reveal"]
    assert reveal["named_by"] == [game.seats[first].name, game.seats[second].name]
    assert reveal["cut_by"] == [{"name": game.seats[second].name, "round": 2}]
    now = close(game, game.deadline)
    assert game.phase == "lineup_reveal"
    view = game.view(now)
    assert all(card["name"] and card["cleared"] == (card["place"] != target) for card in view["lineup"])
    assert view["lineup"][target]["target"] and game.rounds == 1
    close(game, game.deadline)
    assert game.phase == "recap"
    close(game, game.deadline + RECAP_SECONDS)
    assert game.phase == "ask" and game.rounds == 1


def test_the_final_guess_can_be_a_portrait_you_cut():
    game, _ = make_game()
    key = game.guessers()[0]
    plan = {other: ("target", "safe", "safe") if other == key else ("safe", "safe", "safe") for other in game.guessers()}
    play_case(game, plan, {key: game.target})
    assert game.results[key] == game.settings.named


def test_final_guesses_exclude_confirmed_innocents_and_reveal_wrong_guesses_before_the_target():
    game, _ = make_game()
    first, second, third = game.guessers()
    plan = {key: ("safe", "safe", "safe") for key in game.guessers()}
    now = play_cuts(game, plan)
    assert game.cleared and not act(game, first, now, choice=str(game.cleared[0]))
    wrong = next(place for place in range(LINEUP) if place not in game.cleared and place != game.target)
    for key, place in ((first, wrong), (second, wrong), (third, game.target)):
        assert act(game, key, now, choice=str(place))
    now = close(game, game.deadline)
    view = game.view(now, third)
    assert game.phase == "spotlight" and view["revealing_guesses"]
    assert view["spotlight"]["place"] == wrong and view["spotlight"]["verdict"] is None
    assert view["spotlight"]["named_by"] == [game.seats[first].name, game.seats[second].name]
    assert view["reveal"] is None and view["awards"] == [] and not game.scored
    assert not view["lineup"][game.target]["target"]
    now = close(game, game.deadline)
    assert game.view(now)["spotlight"]["verdict"] == "innocent"
    now = close(game, game.deadline)
    assert game.phase == "return" and wrong in game.cleared
    now = close(game, game.deadline)
    view = game.view(now)
    assert game.phase == "spotlight" and view["spotlight"]["place"] == game.target
    assert view["spotlight"]["verdict"] is None and view["spotlight"]["named_by"] == [game.seats[third].name]
    assert not game.scored
    now = close(game, game.deadline)
    assert game.view(now)["spotlight"]["verdict"] == "culprit" and not game.scored
    now = close(game, game.deadline)
    assert game.phase == "reveal" and game.scored and game.rounds == 1
    assert game.results[third] == 3 * game.settings.safe + game.settings.named
    game.finish(now)
    assert game.rounds == 1


def test_final_reveal_continues_if_the_witness_leaves_and_still_scores_when_finished():
    game, names = make_game()
    plan = {key: ("safe", "safe", "safe") for key in game.guessers()}
    now = play_cuts(game, plan)
    first, second, third = game.guessers()
    wrong = [place for place in range(LINEUP) if place not in game.cleared and place != game.target]
    assert act(game, first, now, choice=str(wrong[0]))
    assert act(game, second, now, choice=str(wrong[1]))
    now = close(game, game.deadline)
    assert set(game.spotlights[:-1]) == set(wrong) and game.spotlights[-1] == game.target
    names.pop(game.witness)
    game.synchronize_players(names, now + 1)
    assert game.phase == "spotlight" and not game.scored
    game.finish(now + 2)
    assert game.phase == "finished" and game.rounds == 1
    assert game.results == {key: 3 * game.settings.safe for key in (first, second, third)}


def test_the_witness_leaving_calls_the_case_off():
    game, names = make_game()
    witness = game.witness
    assert ask(game)
    game.synchronize_players({key: name for key, name in names.items() if key != witness}, 12)
    assert game.phase == "ask" and game.witness != witness and game.rounds == 0
    assert "called off" in game.skip_note


def test_the_witness_can_be_handed_on_before_the_first_answer_with_a_new_target():
    game, _ = make_game()
    old_target = game.target
    assignment = game.turn_assignment(10)
    assert assignment and assignment["eligible"]
    assert game.assign_turn({"game": game.id, "turn": game.turn, "phase": "ask", "role_revision": game.role_revision,
                             "seat": assignment["eligible"][0]}, 10)
    assert game.target != old_target
    assert ask(game, now=11)
    assert game.turn_assignment(12) is None


def test_only_the_guessers_cut_and_only_the_witness_answers():
    game, _ = make_game()
    guesser = game.guessers()[0]
    assert not act(game, guesser, question=game.offers[0], choice="yes")
    now = present_question(game)
    assert not act(game, game.witness, now, choice="0")
    view = game.view(now, guesser)
    assert view["can_cut"] and not view["can_ask"] and view["role"] == "guesser"
    assert game.view(now, game.witness)["can_ask"]


def test_music_plays_until_a_spotlight_and_the_case_is_logged():
    game, _ = make_game()
    assert game.view(1)["playing"] is None
    plan = {key: ("safe", "safe", "safe") for key in game.guessers()}
    play_case(game, plan, {key: game.target for key in game.guessers()})
    record = game.turn_record()
    assert record["witness"] == game.seats[game.witness].name
    assert record["target"]["name"] == game.cards[game.lineup[game.target]].name
    assert len(record["questions"]) == QUESTIONS and record["caught"] is False
    assert record["points"][game.seats[game.witness].name] == 4
    assert record["guessers"] == len(game.guessers())
    assert all(count == 3 for count in record["safe_cuts"].values())
    assert "filename" not in record


def test_letters_name_the_places():
    assert letter(0) == "A" and letter(11) == "L"
