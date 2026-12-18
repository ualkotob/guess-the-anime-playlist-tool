import random
from types import SimpleNamespace

import pytest

from _app_scripts.queue_round.storyteller_game import (
    ALL_IN_SECONDS, RECAP_SECONDS, START_SECONDS, REVEAL_BETWEEN, REVEAL_SUMMARY, TOKEN_LINGER,
    Card, Game, Settings, token_flight, tokens_seconds,
)
from _app_scripts.queue_round.storyteller_stage import Stage


def make_game(players=3, start=True):
    cards = [Card(str(i), f"Anime {i}", "https://example.com/cover.png", i % 3, (i // 3) % 3)
             for i in range(players * 7)]
    game = Game(cards, Settings(), rng=random.Random(29))
    names = {f"seat{i}": f"Player {i}" for i in range(players)}
    game.synchronize_players(names, 0)
    if start:
        game.advance(0)     # the host starts it: a short countdown...
        game.advance(0)     # ...and starting again skips it
    return game, names


def submit(game, key, card, now, clue=""):
    return game.submit(key, {"game": game.id, "phase": game.phase, "turn": game.turn,
                             "card": card, "clue": clue}, now)


def test_replacements_wait_for_final_card_and_votes_can_change():
    game, names = make_game()
    storyteller, first, second = names
    answer = game.seats[storyteller].hand[0]
    first_hand = game.seats[first].hand.copy()
    first_card, replacement = first_hand[:2]
    other_card = game.seats[second].hand[0]
    assert submit(game, storyteller, answer, 1, "The long way home")
    assert answer not in game.seats[storyteller].hand
    assert submit(game, first, first_card, 2)
    assert game.deadline is None
    assert submit(game, first, replacement, 3)
    assert game.seats[first].hand == first_hand
    assert submit(game, second, other_card, 4)
    assert game.deadline == 4 + ALL_IN_SECONDS     # everyone has played a card
    assert game.view(5, second)["own_card"] == other_card
    assert game.view(5, second)["hand"] != game.view(5, first)["hand"]
    game.tick(7)
    assert replacement not in game.seats[first].hand
    assert first_card in game.seats[first].hand
    assert all(len(seat.hand) == 6 for seat in game.seats.values())
    assert all("owner" not in card and "answer" not in card for card in game.view(7)["board"])

    assert not submit(game, first, replacement, 8)
    assert submit(game, first, answer, 9)
    assert game.deadline is None
    assert submit(game, second, answer, 10)
    assert game.deadline == 10 + ALL_IN_SECONDS    # everyone has voted
    assert submit(game, first, other_card, 11)      # votes can still change, without extending the clock
    assert game.deadline == 10 + ALL_IN_SECONDS
    game.tick(13)
    assert game.phase == "reveal" and game.awards == []    # the votes sit on the cards first
    game.tick(13 + tokens_seconds(2))
    assert game.awards == [(names[storyteller], 3), (names[second], 3)]
    game.advance(20)
    assert game.view(20)["spotlight"] is None              # back on the full row before the next card
    game.finish(21)
    assert game.awards == [(names[storyteller], 3), (names[second], 3), (names[second], 1)]
    game.finish(19)
    assert len(game.awards) == 3


def test_reveal_shows_votes_then_each_owner_then_every_owner():
    game, names = make_game()
    storyteller, first, second = names
    assert submit(game, storyteller, game.seats[storyteller].hand[0], 1, "Snow")
    assert submit(game, first, game.seats[first].hand[0], 2)
    assert submit(game, second, game.seats[second].hand[0], 3)
    game.advance(4)
    assert submit(game, first, game.answer, 5)
    assert submit(game, second, game.decoys[first], 6)
    answer, fooled, unvoted = game.answer, game.decoys[first], game.decoys[second]

    def cards(now):
        return {card["id"]: card for card in game.view(now)["board"]}

    game.advance(7)
    view = game.view(7)
    assert view["reveal_stage"] == "tokens" and view["spotlight"] is None and game.remaining(7) == pytest.approx(tokens_seconds(2))
    assert cards(7)[answer]["voters"] == [names[first]] and cards(7)[fooled]["voters"] == [names[second]]
    assert not any("owner" in card for card in cards(7).values())
    game.advance(8)
    assert game.view(8)["spotlight"]["id"] == answer and game.remaining(8) == Settings().reveal
    game.advance(9)
    assert game.view(9)["reveal_stage"] == "board" and game.view(9)["playing"] == answer
    assert cards(9)[answer]["owner"] == names[storyteller] and "owner" not in cards(9)[fooled]
    assert game.remaining(9) == REVEAL_BETWEEN
    game.advance(10)
    assert game.view(10)["spotlight"]["id"] == fooled
    game.advance(11)
    assert game.view(11)["reveal_stage"] == "summary" and game.remaining(11) == REVEAL_SUMMARY
    assert game.view(11)["playing"] == fooled
    assert cards(11)[unvoted]["owner"] == names[second]         # every owner, even with no votes
    game.advance(12)
    assert game.phase == "recap" and game.remaining(12) == RECAP_SECONDS
    assert game.view(12)["playing"] == fooled and game.view(12)["spotlight"] is None
    game.tick(12 + RECAP_SECONDS)
    assert game.phase == "clue" and game.view(12 + RECAP_SECONDS)["playing"] is None


def test_a_player_who_does_not_vote_is_left_out_of_all_or_nothing():
    game, names = make_game(4)
    storyteller, first, second, idle = names
    assert submit(game, storyteller, game.seats[storyteller].hand[0], 1, "Snow")
    for key in (first, second, idle):
        assert submit(game, key, game.seats[key].hand[0], 2)
    game.advance(3)
    assert submit(game, first, game.answer, 4)
    assert submit(game, second, game.answer, 5)         # the idle player never votes
    game.advance(6)
    game.finish(7)
    # Everyone who voted found it: they get 2, the storyteller 0, and the idle player nothing.
    totals = {seat.name: seat.score for seat in game.seats.values()}
    assert totals == {names[storyteller]: 0, names[first]: 2, names[second]: 2, names[idle]: 0}


def test_turns_are_logged_to_the_session_without_counting_as_themes():
    from _app_scripts.file import session_end   # importing session_stats directly hits an import cycle

    session_stats = session_end.session_stats

    game, names = make_game()
    storyteller, first, second = names
    assert submit(game, storyteller, game.seats[storyteller].hand[0], 1, "Snow")
    assert submit(game, first, game.seats[first].hand[0], 2)
    assert submit(game, second, game.seats[second].hand[0], 3)
    game.advance(4)
    assert submit(game, first, game.answer, 5)
    assert submit(game, second, game.decoys[first], 6)
    now = 7
    while game.phase != "recap":
        game.advance(now)
        now += 1
    record = game.turn_record()
    answer, first_decoy = game.cards[game.answer].title, game.cards[game.decoys[first]].title
    assert "filename" not in record
    assert record["answer"] == {"title": answer, "entry": None, "voters": [names[first]]}
    assert record["points"] == {names[storyteller]: 3, names[first]: 4}

    entries = [
        {"type": "storyteller_start", "timestamp": "2026-12-06 20:00:00", "players": list(names.values())},
        {"type": "storyteller_turn", "timestamp": "2026-12-06 20:02:00", **record},
        {"type": "storyteller_end", "timestamp": "2026-12-06 20:03:00", "standings": game.standings_record()},
    ]
    assert session_stats.get_unique_themes_from_entries(entries) == []
    lines = session_stats.generate_text_from_session_data(entries)[-3:]
    assert lines[0] == "20:00:00: [STORYTELLER START] 3 players: Player 0, Player 1, Player 2"
    assert lines[1].startswith(f"20:02:00: [STORYTELLER #1] Player 0: “Snow” → {answer} | "
                               f"Found by: Player 1 | Decoys: {first_decoy} (Player 1, fooled Player 2); ")
    assert lines[1].endswith("| Points: Player 0 +3, Player 1 +4")
    assert lines[2] == "20:03:00: [STORYTELLER END] Player 1 4, Player 0 3, Player 2 0"


def test_the_host_starts_the_game_with_a_short_countdown():
    game, names = make_game(start=False)
    keys = list(names)
    assert game.phase == "lobby" and game.turn == 0 and game.deadline is None    # no countdown until the host starts
    assert all(len(seat.hand) == 6 for seat in game.seats.values())
    game.synchronize_players({key: names[key] for key in keys[:2]}, 5)
    game.advance(6)
    assert game.phase == "lobby" and game.deadline is None     # can't start with two
    game.synchronize_players(names, 8)
    game.advance(8)                                  # the host's start
    assert game.deadline == 8 + START_SECONDS and game.view(8)["starting"]
    assert game.view(8)["timer_duration"] == START_SECONDS
    game.synchronize_players({key: names[key] for key in keys[:2]}, 9)
    assert game.deadline is None                     # someone left: the countdown stops
    assert game.view(9)["timer_duration"] is None
    game.synchronize_players(names, 10)
    game.advance(10)
    game.tick(10 + START_SECONDS - 1)
    assert game.phase == "lobby"
    game.tick(10 + START_SECONDS)
    assert game.phase == "clue" and game.turn == 1


def test_starting_again_skips_the_countdown_and_a_pause_holds_it():
    game, _names = make_game(start=False)
    game.advance(0)
    game.pause(2)
    game.tick(100)
    assert game.phase == "lobby" and game.remaining(100) == START_SECONDS - 2
    game.pause(110)
    assert game.remaining(110) == START_SECONDS - 2
    game.advance(111)                                # Start again: at once
    assert game.phase == "clue" and game.turn == 1


def test_a_round_limit_ends_the_game_and_the_lobby_says_how_it_ends():
    from _app_scripts.queue_round.party_game import end_text

    game, _names = make_game(start=False)
    assert game.view(0)["ends"]["text"] == "Plays on until the host ends it."
    assert game.update_settings(rounds=1, target=12)
    assert game.view(0)["ends"]["text"] == "Ends after **1 round**, or as soon as someone reaches **12 points**."
    assert end_text(0, 10) == "First to **10 points** wins." and end_text(5, 0, "card") == "Ends after **5 cards**."
    game.advance(0)
    game.advance(0)
    assert not game.update_settings(rounds=3)        # only in the lobby
    play_to_recap(game, 1)
    assert game.view(1)["last_turn"]
    game.advance(2)
    assert game.phase == "finished"


def test_the_host_changes_the_end_conditions_in_the_lobby(monkeypatch):
    from _app_scripts.data import config_io
    from _app_scripts.queue_round import storyteller

    saved = []
    monkeypatch.setattr(config_io, "save_config", lambda: saved.append(True))
    game, _names = make_game(start=False)
    session = storyteller.Session.__new__(storyteller.Session)
    session.mode, session.game, session.web_colors = storyteller.MODE, game, {}
    try:
        session._change_settings({"target": 15, "rounds": 5000, "clue": 1, "vote": 45.0}, 0)   # out of range, not a number
        assert game.settings.target == 15 and game.settings.rounds == 0 and game.settings.clue == Settings().clue
        assert game.settings.vote == Settings().vote
        assert storyteller.settings_config()["target"] == 15 and saved   # kept for next time too
        form = session._player_view(0, "seat0", True)["settings_form"]
        assert [field["key"] for field in form] == ["rounds", "target", "tiebreak"] and form[1]["value"] == 15
        assert form[2]["type"] == "bool" and form[2]["value"] is False
    finally:
        storyteller.load_settings({})


def test_everyone_in_shortens_the_clock_even_after_a_disconnect():
    game, names = make_game(4)
    storyteller, first, second, third = names
    assert submit(game, storyteller, game.seats[storyteller].hand[0], 1, "Rain")
    assert submit(game, first, game.seats[first].hand[0], 2)
    assert submit(game, second, game.seats[second].hand[0], 3)
    # The clock starts, but someone is still choosing: everyone gets at least decoy_least from the clue.
    assert game.deadline == 1 + Settings().decoy_least
    assert game.view(3)["timer_duration"] == 1 + game.settings.decoy_least - 3
    game.synchronize_players({key: names[key] for key in (storyteller, first, second)}, 4)
    assert game.deadline == 4 + ALL_IN_SECONDS       # the last one left, so everyone remaining is in
    assert game.view(4)["timer_duration"] == 1 + game.settings.decoy_least - 3


def test_everyone_gets_a_minimum_time_however_quick_the_first_two_are():
    game, names = make_game(4)
    storyteller, first, second, third = names
    assert submit(game, storyteller, game.seats[storyteller].hand[0], 10, "Rain")
    assert submit(game, first, game.seats[first].hand[0], 11)
    assert submit(game, second, game.seats[second].hand[0], 12)
    assert game.deadline == 10 + game.settings.decoy_least         # not 12 + 30: the others still get a minute
    assert submit(game, third, game.seats[third].hand[0], 50)
    assert game.deadline == 50 + ALL_IN_SECONDS                     # everyone's in: no need to wait
    game.advance(game.deadline)
    assert game.phase == "vote"
    start = 50 + ALL_IN_SECONDS
    for key, now in ((first, start + 1), (second, start + 2)):
        assert submit(game, key, next(card for card in game.board if card != game.decoys[key]), now)
    assert game.deadline == start + game.settings.vote_least
    # Once the minimum has passed, the clock starts as it always did.
    late, names = make_game(4)
    storyteller, first, second, third = names
    assert submit(late, storyteller, late.seats[storyteller].hand[0], 0, "Rain")
    assert submit(late, first, late.seats[first].hand[0], 80)
    assert submit(late, second, late.seats[second].hand[0], 81)
    assert late.deadline == 81 + late.settings.decoy


def test_paused_turn_and_reconnect_keep_the_same_hand():
    game, names = make_game()
    storyteller, first, second = names
    hand = game.view(3, first)["hand"]
    game.synchronize_players({storyteller: names[storyteller], second: names[second]}, 4)
    assert not submit(game, first, hand[0]["id"], 5)
    game.pause(6)
    game.tick(90)
    assert game.turn == 1
    assert game.remaining(90) == Settings().clue - 6     # the clock stopped when paused at 6s
    game.synchronize_players(names, 95)
    assert game.view(95, first)["hand"] == hand
    game.pause(100)
    game.tick(100 + Settings().clue - 6)     # resumed at 100s: the rest of the clue time runs out
    assert game.storyteller == first


def test_24_players_receive_unique_cards_and_refill_at_voting():
    game, names = make_game(24)
    storyteller, *voters = names
    assert submit(game, storyteller, game.seats[storyteller].hand[0], 1, "City at night")
    for voter in voters:
        assert submit(game, voter, game.seats[voter].hand[0], 3)
    game.advance(4)
    assert len(game.board) == 24
    hands = [card for seat in game.seats.values() for card in seat.hand]
    assert len(hands) == len(set(hands)) == 144
    assert not (set(game.board) & set(hands))


def test_late_connection_can_submit_a_decoy_without_a_separate_join():
    game, names = make_game(4)
    storyteller, first, second, newcomer = names
    initially_online = {key: value for key, value in names.items() if key != newcomer}
    game = Game(game.cards.values(), Settings())
    game.synchronize_players(initially_online, 0)
    game.advance(0)
    game.advance(0)
    answer = game.seats[storyteller].hand[0]
    assert submit(game, storyteller, answer, 1, "An open door")
    game.synchronize_players(names, 2)
    assert submit(game, newcomer, game.seats[newcomer].hand[0], 3)
    assert submit(game, first, game.seats[first].hand[0], 4)
    game.advance(7)
    assert not game.view(7, second)["can_vote"]
    assert game.view(7, newcomer)["can_vote"]


def test_readiness_and_round_scores_track_the_current_phase():
    game, names = make_game()
    storyteller, first, second = names
    answer = game.seats[storyteller].hand[0]
    decoy = game.seats[second].hand[0]
    voters = {names[first], names[second]}
    assert submit(game, storyteller, answer, 1, "An open door")
    assert game.storyteller_name() == names[storyteller]
    assert game.view(1)["waiting_for"] == [names[first], names[second]]
    assert submit(game, first, game.seats[first].hand[0], 2)
    assert game.view(2)["waiting_for"] == [names[second]]
    assert game.phase_status() == (voters, {names[first]})
    assert submit(game, second, decoy, 3)
    game.advance(4)
    assert game.phase_status() == (voters, set())
    assert submit(game, first, decoy, 5)
    assert submit(game, second, answer, 6)
    assert game.phase_status() == (voters, voters)
    assert game.view(6)["waiting_for"] == []
    now = 7
    while game.phase != "recap":        # each card: Next shows the result, Next again moves on
        game.advance(now)
        now += 1
    assert game.phase_status() == (set(), set())
    assert game.storyteller_name() == names[storyteller]
    standings = {player["name"]: player for player in game.view(now)["standings"]}
    assert standings[names[second]]["round_points"] == 4
    game.advance(now + 1)
    standings = {player["name"]: player for player in game.view(now + 1)["standings"]}
    assert standings[names[second]]["round_points"] == 0
    assert standings[names[second]]["score"] == 4


def make_stage(monkeypatch, size=(960, 540)):
    from _app_scripts.playback import osd_text

    labels = {}
    monkeypatch.setattr(osd_text, "set_countdown", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(osd_text, "set_floating_text", lambda name, value, **_kwargs: labels.__setitem__(name, value))
    monkeypatch.setattr(osd_text, "osd_command", lambda *_args: None)
    frames = []
    from mpv_fake import Player as FakeMpv
    backend = FakeMpv(frames)
    return Stage(SimpleNamespace(_p=backend, get_osd_size=lambda: size)), frames, labels


def test_public_board_uses_shared_labels_without_revealing_cards(monkeypatch):
    from _app_scripts.queue_round.party_stage import EMPTY_EDGE

    stage, frames, labels = make_stage(monkeypatch)
    game, names = make_game()
    storyteller, ready, choosing = names
    stage.render(game.view(0), 0, game.revision)
    assert labels["Storyteller"] == "Player 0 IS THE STORYTELLER"     # names keep their own casing
    assert labels["Storyteller Turn"] == "#1"
    assert frames[-1].size == (960, 540)

    assert submit(game, storyteller, game.seats[storyteller].hand[0], 1, "An open door")
    stage.render(game.view(1), 1, game.revision)
    waiting_frame = frames[-1]
    assert submit(game, ready, game.seats[ready].hand[0], 2)
    public = game.view(2)
    assert public["board"] == public["hand"] == []
    assert public["seats"] == [
        {"name": names[storyteller], "storyteller": True, "submitted": True},
        {"name": names[ready], "storyteller": False, "submitted": True},
        {"name": names[choosing], "storyteller": False, "submitted": False},
    ]
    stage.render(public, 2, game.revision)
    assert labels["Storyteller"] == "Player 0’s CLUE"     # the clue itself is in the middle of the board
    assert labels["Storyteller Info"] == "2/3 CARDS IN"
    chips = [{"name": names[ready], "voted": True}, {"name": names[choosing], "voted": False}]
    ready_rect, choosing_rect = (rect for _name, _voted, rect in stage._ballot_layout(chips))
    assert waiting_frame.getpixel(ready_rect[:2]) == EMPTY_EDGE
    assert waiting_frame.getpixel(choosing_rect[:2]) == frames[-1].getpixel(choosing_rect[:2]) == EMPTY_EDGE
    x, y = ready_rect[:2]
    assert frames[-1].getpixel((x + stage.border, y + stage.border)) == stage.colors(names[ready])[0]


def test_party_timer_moves_the_bottom_progress_bar_without_repainting_the_board(monkeypatch):
    from _app_scripts.playback import osd_text, progress_bar
    from _app_scripts.queue_round import party, storyteller_stage
    from core.game_state import state

    monkeypatch.setattr(storyteller_stage, "_looking_at", lambda view, since: None)    # the fan holds still
    monkeypatch.setattr(state.controls, "progress_bar_enabled", True)
    monkeypatch.setattr(progress_bar, "_last_party_bar", None)
    monkeypatch.setattr(party, "active", lambda: True)
    stage, frames, _labels = make_stage(monkeypatch)
    commands = []
    monkeypatch.setattr(osd_text, "osd_command", lambda *args: commands.append(args))
    monkeypatch.setattr(osd_text, "get_osd_size", stage.player.get_osd_size)
    game, _names = make_game()

    def bar_commands():
        return [command for command in commands if command[1] == progress_bar._PROGRESS_ASS_OSD_ID]

    half = game.settings.clue / 2
    for now in (0, half, half * 1.5):
        stage.render(game.view(now), now, game.revision)
    assert len(frames) == 1

    empty, halfway, most = bar_commands()           # it fills from the left as the time runs out, like a song's
    assert empty[2] == "none"
    assert "m 0 536 l 480 536 480 540 0 540" in halfway[3]       # a 960-wide screen
    assert "m 0 536 l 720 536 720 540 0 540" in most[3]
    progress_bar._draw_progress_osd(0.5)
    assert commands.pop() == halfway

    game.pause(half * 1.5)
    stage.render(game.view(half * 1.5 + 10), half * 1.5 + 10, game.revision)
    progress_bar.update_progress_bar(500, 1000)
    assert bar_commands() == [empty, halfway, most]     # the game is paused and owns the overlay

    storyteller = game.storyteller
    assert submit(game, storyteller, game.seats[storyteller].hand[0], half * 1.5 + 10, "Rain")
    stage.render(game.view(half * 1.5 + 10), half * 1.5 + 10, game.revision)
    assert bar_commands()[-1][2] == "none"         # the decoy phase starts without a timer


def test_choosing_storyteller_browses_a_face_down_fan_until_paused_or_submitted(monkeypatch):
    from PIL import ImageChops
    from _app_scripts.queue_round.storyteller_stage import CLUE_APPEAR, LOOK_STEP, LOOK_TRANSITION, LOOKS

    stage, frames, _labels = make_stage(monkeypatch)
    game, _names = make_game()
    assert LOOKS[:4] == (2, 2, 4, 1)
    half_lift = LOOK_TRANSITION / 2
    for now in (0, half_lift, LOOK_TRANSITION, LOOK_STEP + .1, 2 * LOOK_STEP - half_lift, 2 * LOOK_STEP,
                2 * LOOK_STEP + half_lift, 2 * LOOK_STEP + LOOK_TRANSITION, len(LOOKS) * LOOK_STEP + LOOK_TRANSITION):
        stage.render(game.view(now), now, game.revision)
    # The fan eases up and down, holds without repainting, then loops back to the first card.
    rest, rising, raised, lowering, settled, next_rising, next_raised, looped = frames
    for first, second in ((rest, rising), (rising, raised), (next_rising, next_raised), (raised, next_raised)):
        assert ImageChops.difference(first, second).getbbox()
    for first, second in ((rising, lowering), (rest, settled), (raised, looped)):
        assert not ImageChops.difference(first, second).getbbox()

    paused = (len(LOOKS) + 2) * LOOK_STEP
    game.pause(paused)
    stage.render(game.view(paused), paused, game.revision)
    stage.render(game.view(paused + 3 * LOOK_STEP), paused + 3 * LOOK_STEP, game.revision)
    assert len(frames) == 9 and not ImageChops.difference(rest, frames[-1]).getbbox()

    storyteller = game.storyteller
    submitted = paused + 4 * LOOK_STEP
    assert submit(game, storyteller, game.seats[storyteller].hand[0], submitted, "Rain")
    stage.render(game.view(submitted), submitted, game.revision)
    settled = submitted + CLUE_APPEAR + .1
    stage.render(game.view(settled), settled, game.revision)
    stage.render(game.view(settled + 3 * LOOK_STEP), settled + 3 * LOOK_STEP, game.revision)
    assert len(frames) == 11


def start_voting(players=4):
    game, names = make_game(players)
    storyteller = game.storyteller
    others = [key for key in game.rotation if key != storyteller]
    assert submit(game, storyteller, game.seats[storyteller].hand[0], 1, "Rain")
    for key in others:
        assert submit(game, key, game.seats[key].hand[0], 2)
    game.advance(3)
    return game, names, others


def test_voting_shows_who_has_voted_but_not_what_for():
    game, names, others = start_voting()
    assert submit(game, others[0], game.answer, 4)
    assert game.view(4)["ballots"] == [{"name": names[key], "voted": key == others[0]} for key in others]
    for key in others[1:]:
        assert submit(game, key, game.answer, 4)
    game.advance(5)
    assert game.view(5)["reveal_stage"] == "tokens"
    assert [ballot["voted"] for ballot in game.view(5)["ballots"]] == [True] * len(others)
    game.advance(6)                                 # the tokens are on their cards now
    assert game.view(6)["ballots"] == []


def test_board_uses_player_colours_and_repaints_when_they_change(monkeypatch):
    from _app_scripts.file import player_colors
    from _app_scripts.queue_round import party_stage, storyteller_stage

    monkeypatch.setattr(party_stage, "_fetch_cover", lambda _url: None)
    stage, frames, _labels = make_stage(monkeypatch, (1280, 720))
    game, names, others = start_voting()
    assert submit(game, others[0], game.answer, 4)
    voter = names[others[0]]

    def drawn(frame):
        return {color for _count, color in frame.getcolors(frame.width * frame.height)}

    stage.render(game.view(4), 4, game.revision)
    assert (*player_colors.derived_background(voter), 255) in drawn(frames[-1])     # their token, face down
    stage.set_saved_colors({voter: {"bg": "#123456", "text": "#ffffff"}})
    stage.render(game.view(4.5), 4.5, game.revision)
    assert len(frames) == 2 and (0x12, 0x34, 0x56, 255) in drawn(frames[-1])
    stage.set_saved_colors({voter: {"bg": "#123456", "text": "#ffffff"}})
    stage.render(game.view(5), 5, game.revision)
    assert len(frames) == 2                         # nothing changed, so no repaint


def test_each_turn_fades_to_a_new_background_track_in_the_shared_history(monkeypatch):
    from core.game_state import state
    from _app_scripts.playback import music
    from _app_scripts.queue_round import storyteller
    from _app_scripts.toggles import audio_toggles

    mixer = SimpleNamespace(loaded=[], play=lambda path, _start=0.0: mixer.loaded.append(path), pause=lambda: None,
                            resume=lambda: None, set_fade=lambda _level: None)
    for name in ("play", "pause", "resume", "set_fade"):
        monkeypatch.setattr(music.bgm_player, name, getattr(mixer, name))
    monkeypatch.setattr(music, "now_playing_background_music", lambda *_a, **_k: None)
    monkeypatch.setattr(audio_toggles, "set_volume", lambda *_a: None)
    monkeypatch.setattr(music, "music_files", [f"music/track{i}.mp3" for i in range(4)])
    monkeypatch.setattr(music, "current_music_index", 0)
    monkeypatch.setattr(music, "music_loaded", False)
    monkeypatch.setattr(music, "music_changed", False)
    monkeypatch.setattr(state.metadata, "playlist", {"background_track_history": ["track1.mp3"]})
    monkeypatch.setattr(state.playback, "lightning_mode_settings",
                        {"_misc_settings": {"background_music": {"repeat_after_percent": 50, "random_start": False}}})
    monkeypatch.setattr(state.lightning, "fixed_current_round", None)
    monkeypatch.setattr(state.controls, "disable_video_audio", False)

    session = SimpleNamespace(bgm_active=False, bgm_level=0.0, audio_time=None, bgm_display=None,
                              track_due=False, stage=SimpleNamespace(player=SimpleNamespace(get_osd_size=lambda: (0, 0))))
    background = storyteller.Session._background
    background(session, True, 0.0)                  # the lobby plays the queued track
    assert mixer.loaded == ["music/track0.mp3"]
    for turn, start in enumerate((10.0, 20.0), 1):
        background(session, True, start - .1)       # playing along at full volume
        assert session.bgm_level == 1
        session.track_due = True                    # a new turn
        background(session, True, start)
        assert 0 < session.bgm_level < 1 and len(mixer.loaded) == turn  # still fading the old one out
        background(session, True, start + storyteller.BGM_FADE)         # faded out: switch
        background(session, True, start + storyteller.BGM_FADE + .1)    # and fade the new one in
        assert len(mixer.loaded) == turn + 1 and session.bgm_active
    # track1 was heard recently, so the picker skipped it; every new track went into the shared history.
    assert mixer.loaded == ["music/track0.mp3", "music/track2.mp3", "music/track3.mp3"]
    assert state.metadata.playlist["background_track_history"] == ["track1.mp3", "track0.mp3", "track2.mp3", "track3.mp3"]


def test_the_votes_stage_ends_soon_after_the_last_token_lands():
    assert tokens_seconds(0) == TOKEN_LINGER
    for votes in (1, 4, 9, 19):     # many votes fly faster, so even a full table doesn't drag
        assert tokens_seconds(votes) == token_flight(votes) + TOKEN_LINGER
        assert token_flight(votes) < 4.1


def test_session_summary_counts_finished_storyteller_turns():
    from _app_scripts.file import session_end

    entries = [{"timestamp": f"2026-12-06 21:0{minute}:00", **entry} for minute, entry in enumerate([
        {"type": "storyteller_start", "players": ["A", "B", "C"]},
        {"type": "storyteller_turn", "turn": 1}, {"type": "storyteller_turn", "turn": 3},   # turn 2 was skipped
        {"type": "storyteller_end", "standings": []},
    ])]
    assert session_end.session_stats.get_session_summary_counts(entries)["storyteller_count"] == 2
    assert "Storyteller Rounds: 2" in session_end.session_stats.generate_session_stats(entries)


@pytest.mark.parametrize("players", [3, 6, 12, 20])
def test_every_vote_on_one_card_stays_visible(monkeypatch, players):
    stage, _frames, _labels = make_stage(monkeypatch, (1600, 900))
    voters = [f"Player number {index}" for index in range(players - 1)]
    w, _h, band, _positions = stage._vote_layout([{"id": str(i)} for i in range(players)], (240, 120, 1360, 715))
    placed = stage._token_layout(0, 0, w, band, voters)
    assert [name for name, _label, _rect in placed] == voters      # no "+N": the band has room for every vote
    assert max(rect[3] for _name, _label, rect in placed) <= band


def test_every_phase_renders_at_native_size(monkeypatch):
    from PIL import Image
    from _app_scripts.queue_round import party_stage, storyteller_stage

    monkeypatch.setattr(party_stage, "_fetch_cover",
                        lambda _url: storyteller_stage.Art(Image.new("RGBA", (70, 100), "red")))
    stage, frames, labels = make_stage(monkeypatch, (1920, 1080))
    game, names = make_game(4)
    storyteller = game.storyteller
    others = [key for key in names if key != storyteller]
    assert submit(game, storyteller, game.seats[storyteller].hand[0], 1, "Rain on a quiet street")
    for key in others:
        assert submit(game, key, game.seats[key].hand[0], 2)
    game.advance(3)
    stage.preload(game.view(3)["board"])
    for job in stage.art.values():
        job.result()
    stage.render(game.view(3), 3, game.revision)
    assert labels["Storyteller Info"] == "0/3 VOTES IN"
    assert len(stage.hitboxes) == 4
    assert submit(game, others[0], game.answer, 4)
    for key in others[1:]:
        assert submit(game, key, next(card for card in game.board
                                      if card not in (game.decoys[key], game.answer)), 4)
    game.advance(5)
    view = game.view(5)                             # every vote on its card, no owners yet
    answer = next(card for card in view["board"] if card["id"] == game.answer)
    assert answer["voters"] == [names[others[0]]] and "owner" not in answer
    stage.render(view, 5, game.revision)
    assert labels["Storyteller Info"] == "THE VOTES ARE IN" and stage.hitboxes == []   # tokens still under the cards
    pile = frames[-1]
    stage.render(view, 5 + stage.tokens_end + .01, game.revision)
    assert len(stage.hitboxes) == 4 and frames[-1].tobytes() != pile.tobytes()        # tokens on their cards
    game.advance(5)
    view = game.view(5)
    stage.render(view, 5, game.revision)
    assert labels["Storyteller Info"] is None
    assert stage.hitboxes == []                     # the card is still rising out of the row
    rising = len(frames)
    stage.render(view, 5 + storyteller_stage.REVEAL_RISE, game.revision)
    assert len(frames) == rising + 1 and len(stage.hitboxes) == 1
    game.advance(6)
    stage.render(game.view(6), 6, game.revision)    # settling back into its slot
    assert stage.hitboxes == []
    stage.render(game.view(6), 6 + storyteller_stage.REVEAL_RISE, game.revision)
    assert len(stage.hitboxes) == 4
    while game.view(6)["reveal_stage"] != "summary":
        game.advance(6)
    stage.render(game.view(6), 6, game.revision)
    assert labels["Storyteller Info"] == "EVERY CARD REVEALED"
    game.advance(6)
    stage.render(game.view(7), 7, game.revision)
    assert labels["Storyteller"] == "ROUND SCORES"
    start = frames[-1]
    stage.render(game.view(7), 7 + storyteller_stage.RECAP_DONE, game.revision)
    assert frames[-1].tobytes() != start.tobytes()          # points popped in and the standings moved
    game.finish(8)
    stage.render(game.view(8), 8, game.revision)
    assert labels["Storyteller"] == "FINAL STANDINGS"
    assert {frame.size for frame in frames} == {(1920, 1080)}


def test_lobby_shows_players_and_how_many_are_still_needed(monkeypatch):
    stage, frames, labels = make_stage(monkeypatch, (1920, 1080))
    game, names = make_game(start=False)
    game.synchronize_players({key: names[key] for key in list(names)[:2]}, 0)
    stage.render(game.view(0), 0, game.revision)
    assert labels["Storyteller"] == "STORYTELLER"
    assert labels["Storyteller Info"] == "NEED 1 MORE PLAYER"
    assert labels["Storyteller Turn"] is None
    game.synchronize_players(names, 1)
    stage.render(game.view(1), 1, game.revision)
    assert labels["Storyteller Info"] == "JOIN ON THE PLAYER PAGE"
    assert [seat["name"] for seat in game.view(1)["seats"]] == list(names.values())
    game.pause(2)
    stage.render(game.view(2), 2, game.revision)
    assert labels["Storyteller Info"] == "JOIN ON THE PLAYER PAGE"   # joining still works while paused
    stage.join_url = "quiz-night.trycloudflare.com"
    stage.render(game.view(3), 3, game.revision)
    assert labels["Storyteller Info"] == "JOIN: quiz-night.trycloudflare.com"
    assert {frame.size for frame in frames} == {(1920, 1080)}


def test_queueing_needs_the_online_web_server(monkeypatch):
    from _app_scripts.queue_round import storyteller

    messages = []
    monkeypatch.setattr(storyteller.web_server, "is_running", lambda: True)
    monkeypatch.setattr(storyteller.web_server, "is_local_running", lambda: True)   # host-only server
    assert not storyteller.online()
    storyteller.toggle_queue(lambda message, error=False: messages.append((message, error)))
    assert messages == [("Start the online web server first so players can join.", True)]
    assert not storyteller.queued() and not storyteller.queue_pending()
    monkeypatch.setattr(storyteller.web_server, "is_local_running", lambda: False)
    assert storyteller.online()


@pytest.mark.parametrize(("reported", "restored"), [(False, "no"), (True, "yes"), ("immediate", "immediate")])
def test_stage_restores_mpv_force_window_option(monkeypatch, reported, restored):
    from _app_scripts.playback import osd_text

    monkeypatch.setattr(osd_text, "set_countdown", lambda: None)
    monkeypatch.setattr(osd_text, "set_floating_text", lambda *_args: None)
    commands = []
    backend = SimpleNamespace(force_window=reported, command=lambda *args: commands.append(args))
    stage = Stage(SimpleNamespace(_p=backend))
    stage.close()

    assert commands == [("set", "force-window", "immediate"), ("set", "force-window", restored)]


def test_the_old_default_clue_time_moves_to_the_new_one_once():
    from _app_scripts.queue_round import storyteller

    try:
        storyteller.load_settings({"clue": 45, "decoy": 30})               # saved before the default changed
        assert storyteller.settings_config()["clue"] == 120
        storyteller.load_settings({"clue": 90, "version": 2})              # the second default
        assert storyteller.settings_config()["clue"] == 120
        storyteller.load_settings({"clue": 90})                            # chosen while 45 was the default
        assert storyteller.settings_config()["clue"] == 90
        storyteller.load_settings({"clue": 45, "version": storyteller.SETTINGS_VERSION})   # chosen since
        assert storyteller.settings_config()["clue"] == 45
        storyteller.load_settings({"clue": 90, "version": storyteller.SETTINGS_VERSION})
        assert storyteller.settings_config()["clue"] == 90
        storyteller.load_settings({"vote": 20, "version": 3})               # the old vote default
        assert storyteller.settings_config()["vote"] == 30
        storyteller.load_settings({"vote": 20, "version": storyteller.SETTINGS_VERSION})   # chosen since
        assert storyteller.settings_config()["vote"] == 20
        storyteller.load_settings({"clue": 60})
        assert storyteller.settings_config()["clue"] == 60
    finally:
        storyteller.load_settings({})


def test_saved_settings_ignore_the_removed_audio_switches():
    from _app_scripts.queue_round import storyteller

    try:
        storyteller.load_settings({"clue": 60, "background": False, "clips": False})
        assert storyteller.settings_config() == {"clue": 60, "decoy": 30, "decoy_least": 60, "vote": 30, "vote_least": 45,
                                                 "reveal": 6, "target": 0, "rounds": 0, "tiebreak": False,
                                                 "version": storyteller.SETTINGS_VERSION}
    finally:
        storyteller.load_settings({})


def test_a_player_can_sit_out_and_come_back_with_their_hand_and_score():
    game, names = make_game(4)
    storyteller, first, second, resting = names
    hand = game.seats[resting].hand.copy()
    assert game.sit_out(resting, True, 1)
    assert not game.sit_out(resting, True, 1)                # already sitting out
    view = game.view(1, resting)
    assert view["sitting_out"] and view["seated"] and view["hand"] == [] and view["active_players"] == 3
    assert submit(game, storyteller, game.seats[storyteller].hand[0], 2, "Rain")
    assert not game.view(2, resting)["can_decoy"] and not submit(game, resting, hand[0], 3)
    assert names[resting] not in game.view(3)["waiting_for"]
    assert [seat["name"] for seat in game.view(3)["seats"]] == [names[key] for key in (storyteller, first, second)]
    assert submit(game, first, game.seats[first].hand[0], 4)
    assert submit(game, second, game.seats[second].hand[0], 5)
    assert game.deadline == 5 + ALL_IN_SECONDS               # nobody waits for the player sitting out
    assert game.phase_status() == ({names[first], names[second]}, {names[first], names[second]})
    assert game.sit_out(resting, False, 6)
    assert game.view(6, resting)["can_decoy"] and game.seats[resting].hand == hand


def test_a_card_already_played_stays_in_when_its_player_sits_out():
    game, names = make_game(4)
    storyteller, first, second, leaving = names
    assert submit(game, storyteller, game.seats[storyteller].hand[0], 1, "Rain")
    card = game.seats[leaving].hand[0]
    assert submit(game, leaving, card, 2)
    assert game.sit_out(leaving, True, 3)
    assert game.view(3)["cards_ready"] == 2 and len(game.view(3)["seats"]) == 4     # still counted as in
    assert submit(game, first, game.seats[first].hand[0], 4)
    assert submit(game, second, game.seats[second].hand[0], 5)
    game.advance(6)
    assert card in game.board and not game.view(6, leaving)["can_vote"]
    assert [ballot["name"] for ballot in game.view(6)["ballots"]] == [names[first], names[second]]


def test_the_storyteller_sitting_out_passes_the_turn_on_at_once():
    game, names = make_game(4)
    storyteller, first, *_ = names
    assert game.sit_out(storyteller, True, 5)
    assert game.phase == "clue" and game.turn == 2 and game.storyteller == first
    assert game.view(5)["status"] == "The storyteller sat out." and game.remaining(5) == Settings().clue


def test_sitting_out_counts_against_the_players_needed_and_the_standings():
    game, names = make_game(4, start=False)
    assert game.sit_out("seat3", True, 0) and game.sit_out("seat2", True, 0)
    assert game.view(0)["active_players"] == 2 and game.deadline is None    # no countdown with two
    game.advance(1)
    assert game.phase == "lobby"
    assert game.sit_out("seat2", False, 2) and game.deadline is None     # enough again; the host starts it
    game.advance(3)
    assert game.deadline == 3 + START_SECONDS
    game.advance(3)
    assert game.phase == "clue"
    assert game.sit_out("seat1", True, 4)       # took part, so stays listed; seat3 never played
    assert [player["name"] for player in game.view(4)["standings"]] == ["Player 0", "Player 1", "Player 2"]
    assert [player["name"] for player in game.standings_record()] == ["Player 0", "Player 1", "Player 2"]
    assert game.seat_list()[3] == {"seat": 3, "name": "Player 3", "online": True, "out": True}


def test_the_host_can_sit_anyone_out_and_players_only_themselves():
    from _app_scripts.queue_round import storyteller

    game, names = make_game(4)
    session = SimpleNamespace(game=game)
    connections = {"sid-host": ("seat0", "Player 0"), "sid-2": ("seat2", "Player 2")}

    def request(sid, out, seat=None, host=False):
        storyteller.Session._sit_out(session, connections, sid, {"out": out, "seat": seat, "host": host}, 1)

    request("sid-2", True, seat=3)                  # a player can't pick someone else
    request("sid-host", True, seat=9, host=True)    # no such seat
    assert game.sitting_out == set()
    request("sid-host", True, seat=3, host=True)
    request("sid-2", True)
    assert game.sitting_out == {"seat3", "seat2"}
    request("sid-host", False, seat=2, host=True)
    assert game.sitting_out == {"seat3"}


def test_a_pause_stops_the_clock_but_not_the_players():
    game, names = make_game()
    storyteller, first, second = names
    game.pause(10)
    clue_ends = Settings().clue
    # Long past the clue time on the wall clock, but the game's clock stopped at 10s.
    assert submit(game, storyteller, game.seats[storyteller].hand[0], clue_ends + 50, "Written during the pause")
    assert game.phase == "decoy" and game.paused
    assert submit(game, first, game.seats[first].hand[0], clue_ends + 60)
    assert submit(game, second, game.seats[second].hand[0], clue_ends + 70)
    assert game.remaining(clue_ends + 80) == Settings().decoy_least     # the clock and its minimum wait for the pause
    game.pause(clue_ends + 90)
    game.synchronize_players(names, clue_ends + 90)
    assert game.remaining(clue_ends + 90) == ALL_IN_SECONDS        # everyone is in, so it hurries on resume


def play_to_recap(game, now):
    storyteller = game.storyteller
    others = [key for key in game.rotation if key != storyteller]
    assert submit(game, storyteller, game.seats[storyteller].hand[0], now, "Rain")
    for key in others:
        assert submit(game, key, game.seats[key].hand[0], now)
    game.advance(now)
    for key in others:
        assert submit(game, key, game.answer if key != others[0] else game.decoys[others[1]], now)
    while game.phase != "recap":
        game.advance(now)


def test_host_hands_off_the_clue_with_a_fresh_timer_and_keeps_the_rotation():
    game, names = make_game(4)
    storyteller, next_player, replacement, resting = names
    game.sit_out(resting, True, 1)
    request = {"game": game.id, "turn": game.turn, "phase": "clue", "role_revision": 0, "seat": 2}
    assert game.turn_assignment(10) == {"label": "Storyteller", "seat": 0, "eligible": [1, 2]}
    assert not game.assign_turn({**request, "seat": 3}, 10)
    assert game.assign_turn(request, 10)
    assert not game.assign_turn({**request, "seat": 1}, 11)
    assert game.turn == 1 and game.remaining(10) == game.settings.clue
    assert game.view(10, replacement)["can_clue"] and not game.view(10, storyteller)["can_clue"]
    assert not submit(game, storyteller, game.seats[storyteller].hand[0], 11, "Rain")
    game.sit_out(resting, False, 11)
    play_to_recap(game, 12)
    assert game.turn_assignment(12) is None
    game.advance(13)
    assert game.storyteller == next_player


@pytest.mark.parametrize("skip_clue", [False, True])
def test_host_can_end_after_the_current_turn_even_if_it_is_skipped(skip_clue):
    game, _names = make_game(4)
    clue_deadline = game.deadline
    game.request_end_after_round(1)
    assert game.phase == "clue" and game.deadline == clue_deadline
    if skip_clue:
        game.tick(clue_deadline)
        assert game.rounds == 0
    else:
        play_to_recap(game, 2)
        assert game.view(2)["last_turn"] and game.rounds == 1
        scores = game.standings_record()
        assert scores[0]["score"] > 0
        game.tick(game.deadline)
        assert game.standings_record() == scores
    assert game.phase == "finished" and game.turn == 1


def test_end_screen_finishes_the_party_round_and_keeps_the_final_standings(monkeypatch):
    from _app_scripts.file import session_end
    from _app_scripts.queue_round import storyteller

    game, _names = make_game(4)
    session = storyteller.Session.__new__(storyteller.Session)
    session.game = game
    session.resuming = False
    monkeypatch.setattr(storyteller.MODE, "_session", session)
    monkeypatch.setattr(session_end.state.controls, "autoplay_toggle", 0)
    monkeypatch.setattr(session_end.state.controls, "video_stopped", True)  # set during ordinary party playback
    monkeypatch.setattr(session_end, "end_message_window", None)
    monkeypatch.setattr(session_end, "_end_msg_img_overlay", None)
    monkeypatch.setattr(session_end, "_end_msg_slide_in", lambda: None)
    monkeypatch.setattr(session_end, "_end_msg_slide_cancel", lambda: None)
    monkeypatch.setattr(session_end.session_stats, "save_session_history", lambda **_kwargs: None)
    monkeypatch.setattr(session_end.session_stats, "publish_final_session_history", lambda: None)
    monkeypatch.setattr(session_end.bonus_answers, "_push_web_toggles", lambda: None)
    monkeypatch.setattr(session_end.scoreboard_control, "send_command", lambda _command: None)

    assert session._auto_resume()
    deadline = game.deadline
    session_end.end_session()
    assert game.ending_after_round and game.phase == "clue" and game.deadline == deadline
    play_to_recap(game, 2)
    assert game.view(2)["last_turn"] and game.rounds == 1
    scores = game.standings_record()
    assert scores[0]["score"] > 0
    game.tick(game.deadline)
    assert game.phase == "finished" and game.turn == 1 and game.standings_record() == scores
    assert not session._auto_resume()

    stage, _frames, labels = make_stage(monkeypatch)
    monkeypatch.setattr(stage, "preload", lambda _cards: None)
    stage.render(game.view(20), 20, game.revision)
    assert labels["Storyteller"] == "FINAL STANDINGS"

    session_end.end_session()
    assert game.phase == "finished" and game.turn == 1
    assert session._auto_resume()


def test_host_can_end_immediately_after_scheduling_the_end(monkeypatch):
    from _app_scripts.queue_round.party_session import PartySession

    game, _names = make_game()
    session = PartySession.__new__(PartySession)
    session.game = game
    monkeypatch.setattr(session, "flush_scores", lambda: None)
    monkeypatch.setattr(session, "_log_session", lambda: None)

    session.request_end(1, immediate=False)
    assert game.ending_after_round and game.phase == "clue"
    session.request_end(2, immediate=True)
    assert game.phase == "finished" and game.rounds == 0


def test_skipped_turns_dont_count_as_rounds():
    game, _names = make_game(4)
    assert game.view(0)["round"] == 1
    game.advance(1)                                  # no clue posted: the turn is skipped
    assert game.turn == 2 and game.view(1)["round"] == 1
    resting = game.storyteller
    assert game.sit_out(resting, True, 2)            # the storyteller sits out: skipped too
    assert game.sit_out(resting, False, 2)
    assert game.turn == 3 and game.view(2)["round"] == 1
    play_to_recap(game, 3)
    assert game.view(3)["round"] == 1 and game.turn_record()["turn"] == 1
    game.advance(4)
    assert game.phase == "clue" and game.view(4)["round"] == 2
    game.finish(5)
    assert game.view(5)["round"] == 1                # stopped before the second round was played


def test_countdown_says_next_between_rounds_and_end_at_the_finish():
    from _app_scripts.queue_round.storyteller_stage import countdown_text

    assert countdown_text({"phase": "clue", "remaining": 4.2}) == 5
    assert countdown_text({"phase": "recap", "remaining": 7.1, "last_turn": False}) == "next in...8"
    assert countdown_text({"phase": "recap", "remaining": 7.1, "last_turn": True}) == "end in...8"
    assert countdown_text({"phase": "finished", "remaining": 3}) == "end in...3"
    assert countdown_text({"phase": "finished", "remaining": None}) is None    # autoplay off: no countdown

    cards = [Card(str(i), f"Anime {i}", "https://example.com/cover.png", i % 3, 0) for i in range(21)]
    game = Game(cards, Settings(target=1), rng=random.Random(3))
    game.synchronize_players({f"seat{i}": f"Player {i}" for i in range(3)}, 0)
    game.advance(0)
    game.advance(0)
    play_to_recap(game, 1)
    assert game.view(1)["last_turn"]                 # someone reached the target: the game ends after this


def test_reveal_clips_play_at_the_same_volume_as_themes():
    from _app_scripts.playback import media_player

    assert [media_player.mpv_volume(level) for level in (0, 100, 200, 250)] == [0, 50, 100, 100]


def test_long_names_are_shortened_before_they_collapse_to_initials(monkeypatch):
    stage, _frames, _labels = make_stage(monkeypatch, (1920, 1080))
    long_names = ["Ramun_Flame", "Kirito_Kazuto", "SakuraChan99", "Megumin_Best"]
    placed = stage._token_layout(0, 0, 256, 133, long_names)    # a tight five-player board
    labels = [label for _name, label, _rect in placed]
    assert labels == long_names                                  # whole names; the chips shorten them
    assert len({rect[1] for _name, _label, rect in placed}) == 2
    assert all(rect[2] - rect[0] <= 128 for _name, _label, rect in placed)
    crowded = stage._token_layout(0, 0, 127, 60, (long_names * 3)[:10])
    assert all(len(label) == 1 for _name, label, _rect in crowded)      # too many even for that: initials


def test_spare_height_keeps_every_name_whole(monkeypatch):
    stage, _frames, _labels = make_stage(monkeypatch, (1600, 900))
    cards = [{"id": str(i)} for i in range(8)]
    w, h, band, positions = stage._vote_layout(cards, (240, 160, 1360, 720))
    assert len({y for _x, y in positions}) == 1                  # one row, with room for a name per vote
    voters = [f"Long_Player_{i}" for i in range(7)]
    assert [label for _n, label, _r in stage._token_layout(0, 0, w, band, voters)] == voters
    assert positions[0][1] + h + band <= 720
