"""The host adds time to the players' clock from the player page (+15 sec), instead of pausing."""

import importlib
import random

import pytest

from _app_scripts.queue_round.party_game import ALL_IN_SECONDS, EXTEND_SECONDS
from _app_scripts.queue_round.storyteller_game import Card, Game, Settings


def make_game():
    cards = [Card(str(i), f"Anime {i}", "https://example.com/cover.png", i % 3, (i // 3) % 3) for i in range(21)]
    game = Game(cards, Settings(), rng=random.Random(29))
    game.synchronize_players({f"seat{i}": f"Player {i}" for i in range(3)}, 0)
    game.advance(0)
    game.advance(0)
    return game


def request(party, **changes):
    return {"game": party.id, "turn": party.turn, "phase": party.phase, **changes}


def test_more_time_moves_the_clock_and_its_length():
    game = make_game()
    clue = Settings().clue
    assert game.phase == "clue" and game.can_extend(10)
    revision = game.revision
    assert game.extend(request(game), 10)
    assert game.deadline == clue + EXTEND_SECONDS and game.timer_duration == clue + EXTEND_SECONDS
    assert game.remaining(10) == clue + EXTEND_SECONDS - 10 and game.revision > revision
    assert game.extend(request(game), 11)               # each tap adds more
    assert game.deadline == clue + 2 * EXTEND_SECONDS


def test_a_tap_for_a_phase_thats_over_doesnt_stretch_the_next():
    game = make_game()
    assert not game.extend(request(game, phase="vote"), 10)
    assert not game.extend(request(game, turn=game.turn + 1), 10)
    assert not game.extend(request(game, game="another game"), 10)
    assert game.deadline == Settings().clue


def test_no_more_time_once_everyones_in_or_the_clock_has_run_out():
    game = make_game()
    game.deadline = 15                  # everyone's in: the clock cut short (what _hurry does)
    assert not game.can_extend(10) and not game.extend(request(game), 10)
    game = make_game()
    assert not game.can_extend(Settings().clue)
    game._set_timer(10, ALL_IN_SECONDS)      # only the last moment's grace (a clock started once everyone's in)
    assert not game.can_extend(11)


def test_not_on_the_screens_between_or_in_the_lobby():
    game = make_game()
    game._set_phase("recap", 10, 8)
    assert not game.can_extend(11)
    lobby = Game([Card(str(i), f"A {i}", "c", 0, 0) for i in range(21)], Settings(), rng=random.Random(1))
    assert not lobby.can_extend(0)


def test_the_added_time_survives_a_settings_change_and_a_pause():
    game = make_game()
    assert game.extend(request(game), 10)
    assert game.change_settings(20, clue=60)
    assert game.deadline == 60 + EXTEND_SECONDS
    game.pause(30)
    assert game.extend(request(game), 31)               # while paused, too
    game.pause(40)
    assert game.deadline == 60 + 2 * EXTEND_SECONDS + 10
    assert game.can_extend(41)


@pytest.mark.parametrize("game", ["abridged", "bidding_war", "bingo", "cash_out", "casting", "crossover", "doodle_chain", "fake_title",
                                  "fan_art",
                                  "getting_warmer", "higher_lower",
                                  "hot_takes", "imposter", "key_frame", "majority", "not_this_year", "overlap", "plot_points", "ranking",
                                  "safe_bet", "storyteller",
                                  "timeline", "vibe_check", "whod_win", "witness"])
def test_every_game_names_the_phases_its_players_act_in(game):
    module = importlib.import_module(f"_app_scripts.queue_round.{game}_game")
    phases = module.Game.ACTION_PHASES
    assert phases and all(isinstance(phase, str) for phase in phases)
    assert not {"lobby", "finished", "recap", "reveal", "result"} & set(phases)


def test_the_screen_shows_the_added_time_each_time_and_not_for_a_board_opened_late(monkeypatch):
    from test_party_sounds import make_board, pump
    from _app_scripts.queue_round.party_stage import EXTEND_BADGE
    from _app_scripts.queue_round.storyteller_stage import Stage

    game = make_game()
    assert game.extend(request(game), 1)                # before the board opened: no badge for it
    stage, _played, clock = make_board(monkeypatch, Stage)
    now = pump(stage, clock, game, 1, .5)
    assert stage.extended_at is None and game.view(now)["extensions"] == 1
    assert game.extend(request(game), now)
    tapped = now
    now = pump(stage, clock, game, now, .5)
    assert stage.extended_at is not None and abs(stage.extended_at - tapped) < .1
    drawn = []
    monkeypatch.setattr(stage, "_draw_extend_badge", lambda *args: drawn.append(args[1]))
    stage.paint_key = None
    now = pump(stage, clock, game, now, EXTEND_BADGE)
    assert drawn and max(drawn) < EXTEND_BADGE                # it shows, then it's gone
