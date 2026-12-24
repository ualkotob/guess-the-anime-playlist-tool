"""Queuing a different party game while one is played ends that one after its round, then starts the queued one."""

import random
import time
from types import SimpleNamespace

import pytest

from _app_scripts.queue_round.storyteller_game import Card, Game, Settings


def make_game(start=True):
    cards = [Card(str(i), f"Anime {i}", "https://example.com/cover.png", i % 3, (i // 3) % 3) for i in range(21)]
    game = Game(cards, Settings(), rng=random.Random(29))
    game.synchronize_players({f"seat{i}": f"Player {i}" for i in range(3)}, 0)
    if start:
        game.advance(0)
        game.advance(0)
    return game


@pytest.fixture
def party(monkeypatch):
    """Storyteller being played, and Timeline ready to queue (its deck is built at once)."""
    from _app_scripts.file import session_end
    from _app_scripts.queue_round import party_session, storyteller, timeline

    def queue_at_once(_ms, callback):     # the deck is built on a worker: check again shortly, as root.after would
        time.sleep(.005)
        callback()

    monkeypatch.setattr(party_session, "online", lambda: True)
    monkeypatch.setattr(party_session, "refresh_up_next", lambda: None)
    monkeypatch.setattr(party_session, "playlist_source", lambda: {})
    monkeypatch.setattr(party_session.state.widgets, "root", SimpleNamespace(after=queue_at_once), raising=False)
    monkeypatch.setattr(party_session.state.controls, "autoplay_toggle", 1)     # autoplay off
    monkeypatch.setattr(session_end, "end_message_window", None)
    for mode in (storyteller.MODE, timeline.MODE):
        monkeypatch.setattr(mode, "_announce", lambda _show: None)
    monkeypatch.setattr(timeline.MODE, "build_deck", lambda *_args: ["card"] * 40)
    monkeypatch.setattr(timeline.MODE, "minimum", lambda _settings: 1)
    monkeypatch.setattr(timeline.MODE, "count", len)

    game = make_game()
    session = party_session.PartySession.__new__(party_session.PartySession)
    session.game, session.mode, session.resuming = game, storyteller.MODE, False
    resumed = []
    monkeypatch.setattr(storyteller.MODE, "_session", session)
    monkeypatch.setattr(storyteller.MODE, "resume_playback", lambda **kwargs: resumed.append(kwargs))
    messages = []
    yield SimpleNamespace(game=game, session=session, timeline=timeline, resumed=resumed, messages=messages,
                          queue=lambda: timeline.toggle_queue(lambda message, error=False: messages.append(message)))
    timeline.MODE.clear_queue()


def test_queuing_another_game_ends_this_one_after_its_round_and_starts_that_one(party):
    game, session = party.game, party.session
    assert game.phase == "clue" and not session._auto_resume()      # autoplay is off
    party.queue()
    assert party.timeline.queued() and game.ending_after_round and game.phase == "clue"
    assert party.messages[-1] == "Timeline queued with 40 cards. Storyteller ends after this round, then Timeline starts."
    game.finish(5)
    assert session._auto_resume()       # the final standings count down to Timeline, autoplay or not


def test_taking_it_out_of_the_queue_lets_the_game_play_on(party):
    game, session = party.game, party.session
    party.queue()
    party.queue()       # out of the queue again
    assert not party.timeline.queued() and not game.ending_after_round and not session._auto_resume()


def test_retired_party_games_can_be_shown_and_queued_from_the_web(monkeypatch, party):
    from _app_scripts.bonus import answers
    from _app_scripts.data import config_io
    from _app_scripts.file.web_server import web_host_actions, web_server
    from _app_scripts.playback import projected_list
    from _app_scripts.queue_round import crossover, party as catalog, party_session
    from _app_scripts.ui import menu_builder

    mode = crossover.MODE
    monkeypatch.setattr(party_session.state.config, "show_retired_party_games", False)
    monkeypatch.setattr(mode, "_queued", None)
    monkeypatch.setattr(mode, "_queue_job", None)
    monkeypatch.setattr(mode, "build_deck", lambda *_args: ["card"] * 40)
    monkeypatch.setattr(mode, "minimum", lambda _settings: 1)
    monkeypatch.setattr(mode, "deck_args", lambda: ())
    monkeypatch.setattr(mode, "_announce", lambda _show: None)
    saved, pushed = [], []
    monkeypatch.setattr(config_io, "save_config", lambda: saved.append(party_session.state.config.show_retired_party_games))
    monkeypatch.setattr(answers, "_push_web_toggles", lambda: pushed.append(catalog.game_options()))
    messages = []
    monkeypatch.setattr(web_server, "push_party_queue_message", lambda _sid, message, error=False: messages.append((message, error)))

    def choices():
        return {row["key"]: row for row in catalog.game_options()}

    menu = menu_builder.get_flat_registry()
    retired_keys = ("cash_out", "crossover", "vibe_check", "whod_win")
    assert all(key not in choices() for key in retired_keys)
    assert "storyteller" in choices()
    for key in retired_keys:
        assert not menu[key]["condition"]() and not menu[key + "_settings"]["condition"]()
    assert not projected_list.rows_for("party", list(retired_keys))
    web_host_actions._handle_host_action("toggle_crossover", {"_sid": "host"})
    assert messages[-1][1] and not mode.queued()
    web_host_actions._handle_host_action("set_show_retired_party_games", {"show": True})
    assert all(choices()[key]["retired"] for key in retired_keys)
    for key in retired_keys:
        assert menu[key]["condition"]() and menu[key + "_settings"]["condition"]()
    assert [row.title for row in projected_list.rows_for("party", list(retired_keys))] == [
        "Cash Out (retired)", "Crossover (retired)", "Vibe Check (retired)", "Who'd Win? (retired)"]
    web_host_actions._handle_host_action("toggle_crossover", {"_sid": "host"})
    assert mode.queued() and choices()["crossover"]["status"] == "queued"
    web_host_actions._handle_host_action("set_show_retired_party_games", {"show": False})
    assert "crossover" in choices() and all(key not in choices() for key in ("cash_out", "vibe_check", "whod_win"))
    web_host_actions._handle_host_action("toggle_crossover", {"_sid": "host"})
    assert not mode.queued() and "crossover" not in choices()
    assert saved == [True, False] and len(pushed) == 2


def test_taking_it_out_while_its_deck_is_built_lets_the_game_play_on(monkeypatch, party):
    game = party.game
    mode = party.timeline.MODE
    party.queue()
    assert game.ending_after_round
    monkeypatch.setattr(mode, "_queued", None)          # its deck being built again (another playlist, say)...
    monkeypatch.setattr(mode, "_queue_job", mode._worker.submit(lambda: None))
    mode.clear_queue()                                  # ...and taken out of the queue before it's ready
    assert not game.ending_after_round


def test_an_end_the_host_chose_stays_when_the_queue_changes(party):
    game, session = party.game, party.session
    party.queue()
    session.request_end(3, immediate=False)     # the host ends it too
    party.queue()
    assert game.ending_after_round and game.phase == "clue"
    session.keep_playing()
    assert game.ending_after_round


def test_a_game_already_ending_still_hands_over(party):
    game, session = party.game, party.session
    session.request_end(3, immediate=False)
    party.queue()
    assert game.ending_after_round
    party.queue()
    assert game.ending_after_round      # the host's end stands


def test_between_rounds_it_ends_at_once(party):
    game = party.game
    game.pause(4)
    game._next_turn(4)          # between rounds, paused: "waiting" for the next turn
    assert game.phase == "waiting"
    party.queue()
    assert game.phase == "finished"
    assert party.messages[-1].endswith("Timeline starts after the final standings.")


def test_a_lobby_closes_at_once_for_the_queued_game(monkeypatch, party):
    lobby = make_game(start=False)
    monkeypatch.setattr(party.session, "game", lobby)
    party.queue()
    assert party.resumed == [{}]        # straight to the queued game: no standings for a game nobody played
    assert party.messages[-1] == "Timeline queued with 40 cards. Storyteller closed so Timeline can start."


def test_the_final_standings_say_whats_next(monkeypatch):
    from PIL import Image
    from _app_scripts.playback import osd_text
    from _app_scripts.queue_round import party_stage
    from _app_scripts.queue_round.storyteller_stage import Stage

    labels = {}
    monkeypatch.setattr(osd_text, "set_countdown", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(osd_text, "set_floating_text", lambda name, value, **_kwargs: labels.__setitem__(name, value))
    monkeypatch.setattr(osd_text, "osd_command", lambda *_args: None)
    monkeypatch.setattr(party_stage, "_fetch_cover", lambda _url: party_stage.Art(Image.new("RGBA", (70, 100), "red")))
    from mpv_fake import Player as FakeMpv
    backend = FakeMpv()
    stage = Stage(SimpleNamespace(_p=backend, get_osd_size=lambda: (1920, 1080)))
    game = make_game()
    game.finish(5)
    stage.render(game.view(5), 5, game.revision)
    assert labels["Storyteller"] == "FINAL STANDINGS" and labels["Storyteller Info"] != "UP NEXT: TIMELINE"
    stage.render({**game.view(6), "up_next": "Timeline"}, 6, game.revision)
    assert labels["Storyteller Info"] == "UP NEXT: TIMELINE"
