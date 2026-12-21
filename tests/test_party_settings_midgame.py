"""The host changes settings during a party game, from the Settings dialog on the player page."""

import random
from types import SimpleNamespace

from _app_scripts.queue_round.party_game import MIN_LEFT
from _app_scripts.queue_round.storyteller_game import Card, Game, Settings


def make_game():
    cards = [Card(str(i), f"Anime {i}", "https://example.com/cover.png", i % 3, (i // 3) % 3) for i in range(21)]
    game = Game(cards, Settings(), rng=random.Random(29))
    game.synchronize_players({f"seat{i}": f"Player {i}" for i in range(3)}, 0)
    game.advance(0)
    game.advance(0)
    return game


def test_the_running_clock_moves_with_its_time_setting():
    game = make_game()
    assert game.phase == "clue" and game.deadline == Settings().clue
    assert game.change_settings(10, clue=60)
    assert game.deadline == 60 and game.timer_duration == 60 and game.remaining(10) == 50
    assert game.change_settings(20, clue=200)
    assert game.deadline == 200 and game.timer_duration == 200


def test_a_shorter_time_leaves_a_few_seconds_but_never_adds_any():
    game = make_game()
    assert game.change_settings(100, clue=30)
    assert game.deadline == 100 + MIN_LEFT          # 30 seconds were up already: a few seconds to finish
    assert game.change_settings(104, clue=10)
    assert game.deadline == 100 + MIN_LEFT          # already under a few seconds: left as it is


def test_other_settings_leave_the_clock_alone_and_wait_for_their_phase():
    game = make_game()
    assert game.change_settings(10, vote=50, rounds=3)
    assert game.deadline == Settings().clue and game.settings.vote == 50 and game.view(10)["ends"]["rounds"] == 3


def test_a_clock_already_cut_short_stays_cut_short():
    game = make_game()
    game.deadline = 15          # everyone's in (what _hurry does)
    assert game.change_settings(10, clue=200)
    assert game.deadline == 15 and game.settings.clue == 200


def test_pausing_keeps_the_clock_movable():
    game = make_game()
    game.pause(10)
    game.pause(40)                  # 30 seconds paused: the clue clock now ends at 150
    assert game.deadline == Settings().clue + 30
    assert game.change_settings(50, clue=60)
    assert game.deadline == 90 and game.remaining(50) == 40


def test_a_deadline_set_with_no_clock_running_still_pauses():
    game = make_game()
    game._set_timer(10, None)       # no clock...
    game.deadline = 13              # ...until everyone's in
    game.pause(11)
    game.pause(21)
    assert game.deadline == 23
    assert game.change_settings(22, clue=30) and game.deadline == 23


def test_a_handoff_keeps_the_clock_on_its_setting():
    game = make_game()
    request = {"game": game.id, "turn": game.turn, "phase": "clue", "role_revision": 0, "seat": 1}
    assert game.assign_turn(request, 30)
    assert game.deadline == 30 + Settings().clue
    assert game.change_settings(40, clue=60)
    assert game.deadline == 90


def test_settings_change_from_the_lobby_and_not_once_its_over():
    game = Game([Card(str(i), f"A {i}", "c", 0, 0) for i in range(21)], Settings(), rng=random.Random(1))
    assert game.change_settings(0, rounds=2) and game.settings.rounds == 2
    game.finish(1)
    assert not game.change_settings(2, rounds=4) and game.settings.rounds == 2
    assert not make_game().change_settings(3, rounds="4")


def session_for(mode, game):
    session = mode.session_type.__new__(mode.session_type)
    session.mode, session.game, session.web_colors = mode, game, {}
    return session


def test_the_dialog_gets_every_setting_and_changes_apply_now_and_next_game(monkeypatch):
    from _app_scripts.data import config_io
    from _app_scripts.queue_round import storyteller

    monkeypatch.setattr(config_io, "save_config", lambda: None)
    game = make_game()
    session = session_for(storyteller.MODE, game)
    try:
        form = session._settings_form()
        assert form["game"] == game.id and not form["lobby"]
        assert [field["key"] for field in form["fields"]] == list(storyteller.settings_config())[:-1]   # all but version
        session._change_settings({"clue": 60, "tiebreak": True}, 10)
        assert game.deadline == 60 and game.settings.tiebreak
        assert storyteller.settings_config()["clue"] == 60 and storyteller.settings_config()["tiebreak"]
        game.finish(20)
        session._change_settings({"target": 9}, 21)          # over: just for the next game
        assert storyteller.settings_config()["target"] == 9 and game.settings.target == 0
    finally:
        storyteller.load_settings({})


def test_deck_settings_wait_for_the_next_game(monkeypatch):
    from _app_scripts.data import config_io
    from _app_scripts.queue_round import fake_title, timeline

    monkeypatch.setattr(config_io, "save_config", lambda: None)
    game = SimpleNamespace(id="g", phase="write", settings=fake_title.MODE.settings_type())    # a game under way
    session = session_for(fake_title.MODE, game)
    try:
        fields = {field["key"]: field for field in session._settings_form()["fields"]}
        assert fields["playlist_only"].get("next_game") and fields["max_members"].get("next_game")
        assert not fields["write"].get("next_game")
        assert fields["max_members"]["max"] == 1_000_000
    finally:
        fake_title.load_settings({})
    lobby = Game([Card(str(i), f"A {i}", "c", 0, 0) for i in range(21)], Settings(), rng=random.Random(1))
    timeline_session = session_for(timeline.MODE, lobby)
    assert timeline_session._applies_now("start_cards")         # dealt again from the lobby
    assert not session_for(timeline.MODE, make_game())._applies_now("start_cards")


def test_end_conditions_are_highlighted_and_bidding_war_settings_apply_to_the_next_auction(monkeypatch):
    from _app_scripts.data import config_io
    from _app_scripts.queue_round import bidding_war, storyteller, timeline
    from test_bidding_war_game import make_game as make_bidding_war

    monkeypatch.setattr(config_io, "save_config", lambda: None)
    for mode, game, expected in (
        (storyteller.MODE, make_game(), {"rounds", "target", "tiebreak"}),
        (timeline.MODE, SimpleNamespace(id="timeline", phase="lobby", settings=timeline.MODE.settings),
         {"cards", "target", "tiebreak"}),
    ):
        fields = session_for(mode, game)._settings_form()["fields"]
        assert {field["key"] for field in fields if field.get("end_condition")} == expected

    game, _ = make_bidding_war()
    session = session_for(bidding_war.MODE, game)
    try:
        fields = {field["key"]: field for field in session._settings_form()["fields"]}
        assert fields["rounds"]["end_condition"] and fields["rounds"]["value"] == 0
        assert fields["lots"]["next_auction"] and fields["credits"]["next_auction"]
        session._change_settings({"rounds": 2, "credits": 24}, 6)
        assert game.settings.rounds == 2 and game.settings.credits == 24
        assert game.bankroll == 16 and bidding_war.settings_config()["rounds"] == 2
    finally:
        bidding_war.load_settings({})
