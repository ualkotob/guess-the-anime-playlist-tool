"""Late players enter through the real connection path and the ordinary action handlers."""

from _app_scripts.queue_round.party_game import ALL_IN_SECONDS, DROP_IN_SECONDS

import test_bidding_war_game as bidding
import test_casting_game as casting
import test_crossover_game as crossover
import test_getting_warmer_game as warmer
import test_hot_takes_game as hot_takes
import test_majority_game as majority
import test_plot_points_game as plot
import test_safe_bet_game as safe_bet
import test_storyteller_game as storyteller
import test_timeline_game as timeline
import test_witness_game as witness


def join(game, names, key, now):
    names[key] = key
    game.synchronize_players(names, now)
    return game.view(now, key)


def test_plot_points_admits_during_both_phases_and_counts_only_late_players_who_pick():
    game, names = plot.make_game(players=3)
    assert join(game, names, "early", .5)["role"] == "guesser"
    plot.give(game)
    assert join(game, names, "late", 2)["can_guess"]
    assert join(game, names, "passive", 2)["can_guess"]
    for key in [*game.guessers()[:2], "early", "late"]:
        for place in game.pair:
            assert plot.pick(game, key, game.board[place], now=3)
    game.advance(4)
    assert not join(game, names, "during_reveal", 5)["can_guess"]
    game.advance(6)
    assert game.results[game.giver] == 4
    assert game.view(6)["possible_words"] == 8


def test_safe_bet_and_majority_accept_newcomers_until_answers_close():
    game, names = safe_bet.make_game()
    join(game, names, "early", .5)
    safe_bet.pick(game)
    assert game.view(1, "early")["can_bet"]
    assert join(game, names, "late", 2)["can_bet"]
    assert safe_bet.act(game, "late", 2, choice="3")
    safe_bet.start_naming(game, 3)
    assert not join(game, names, "too_late", 4)["can_bet"]

    game, names = majority.make_game()
    join(game, names, "early", .5)
    majority.pick_first(game)
    assert game.view(1, "early")["can_answer"]
    assert join(game, names, "late", 2)["can_answer"]
    assert majority.answer(game, "late", next(iter(majority.ANIME)), 2)


def test_existing_dynamic_game_reopens_early_countdown_once_within_original_time():
    game, names = timeline.make_game()
    original_end = game.deadline
    for key in names:
        assert timeline.pick(game, key, 0, 1)
    assert game.deadline == 1 + ALL_IN_SECONDS
    assert join(game, names, "late", 2)["can_pick"]
    assert game.deadline == min(original_end, 2 + DROP_IN_SECONDS)
    extended = game.deadline
    assert join(game, names, "later", 3)["can_pick"]
    assert game.deadline == extended
    assert timeline.pick(game, "late", 0, 4)


def test_storyteller_allows_vote_only_arrivals():
    template, names = storyteller.make_game(players=5)
    names = dict(list(names.items())[:4])
    game = storyteller.Game(template.cards.values(), storyteller.Settings())
    game.synchronize_players(names, 0)
    game.advance(0)
    game.advance(0)
    giver = game.storyteller
    assert storyteller.submit(game, giver, game.seats[giver].hand[0], 1, "Rain")
    for key in names:
        if key != giver:
            assert storyteller.submit(game, key, game.seats[key].hand[0], 2)
    game.advance(3)
    assert join(game, names, "late", 4)["can_vote"]
    assert storyteller.submit(game, "late", game.answer, 4)
    assert game.votes["late"] == game.answer


def test_hot_takes_late_writer_can_claim_an_unpaired_prompt():
    game, names = hot_takes.make_game(players=5, prompts=1)
    assert join(game, names, "late", 1)["bonus_offer"]
    assert hot_takes.act(game, "late", 1, choice="take")
    assert game.view(1, "late")["can_write"]
    assert hot_takes.write(game, "late", 0, "A late answer", now=2)
    hot_takes.write_all(game, now=3)
    game.advance(game.deadline)
    assert any("late" in prompt["writers"] for prompt in game.prompts)


def test_casting_guests_can_vote_and_score_without_a_role():
    game, names = casting.make_game(players=3, cards=casting.deck(characters=3))
    view = join(game, names, "guest", 6)
    assert view["can_vote"] and view["guest_caster"]
    assert casting.act(game, "guest", now=7, choice="0")
    now = casting.vote_and_pick(game)
    view = game.view(now, "guest")
    assert view["can_cast"] and view["own_index"] is None and len(view["own_cast"]) == 3
    assert join(game, names, "late_guest", now + 1)["can_cast"]
    for key in names:
        casting.cast(game, key, [0, 1, 2], now + 2)
    game.advance(now + 10)
    assert game.phase == "reveal"
    assert {entry["name"] for entry in game.view(now + 10)["casters"]} == set(names.values())
    casting.reveal_all(game, now + 10)
    assert game.results["guest"] == game.results["late_guest"] == 3
    assert "guest" not in game.landed and "late_guest" not in game.landed


def test_witness_late_guesser_starts_at_current_step_and_no_answer_does_not_dilute_score():
    game, names = witness.make_game(players=3)
    now = witness.present_question(game)
    for key in game.guessers():
        free = witness.innocents(game, key)
        witness.cut(game, key, free[:len(game.keep_options(key)) - game.needed(key)], now)
    now = witness.close(game, game.deadline)
    while game.phase in witness.SPOTLIGHT_PHASES:
        now = witness.close(game, game.deadline)
    assert join(game, names, "late", now)["role"] == "guesser"
    assert game.cuts["late"] == [[]] and not game.completed_cuts["late"]
    for _ in range(2):
        now = witness.present_question(game, now)
        for key in game.guessers():
            free = [place for place in game.keep_options(key) if place != game.target]
            count = len(game.keep_options(key)) - game.needed(key)
            witness.cut(game, key, free[:count], now)
        now = witness.close(game, game.deadline)
        while game.phase in witness.SPOTLIGHT_PHASES:
            now = witness.close(game, game.deadline)
    now = witness.present_question(game, now)
    assert join(game, names, "passive", now)["can_guess"]
    for key in game.guessers():
        if key != "passive":
            assert witness.act(game, key, now, choice=str(game.target))
    now = witness.close(game, game.deadline)
    while game.phase in witness.SPOTLIGHT_PHASES:
        now = witness.close(game, game.deadline)
    assert game.results["late"] == 2 * game.settings.safe + game.settings.named
    assert game.results[game.witness] == 4 * game.settings.witness
    assert game.view(now)["reveal"]["guessers"] == 3


def test_crossover_and_bidding_war_late_arrival_roles():
    game, names = crossover.make_game()
    join(game, names, "early", .5)
    pair = crossover.give_clue(game)
    assert join(game, names, "late", 2)["can_guess"]
    assert crossover.act(game, "late", now=2, card=pair[0])

    game, names = bidding.make_game()
    view = join(game, names, "late", 6)
    assert view["watching"] and view["seated"] and not view["can_bid"]


def test_getting_warmer_newcomers_guess_at_once_and_their_guesses_can_help():
    game, names = warmer.make_game()
    assert join(game, names, "early", .5)["role"] == "guesser"
    warmer.prepare(game, "frieren")
    assert not join(game, names, "preparing", 1.5)["can_guess"]
    assert warmer.say(game, 2)
    assert game.view(2, "preparing")["can_guess"]
    assert join(game, names, "late", 2)["can_guess"]
    assert warmer.guess(game, "late", "onepiece", 3)
    assert warmer.clue(game, "onepiece", 4)
    assert warmer.guess(game, "early", "frieren", 5)
    assert game.results["late"] == game.settings.helper         # their guess was the one used
