"""Teams for the party games: where they come from (the scoreboard, or the host in the game), how they're kept in step
with the scoreboard, and the shared turn rules of games with team rules."""

import random

import pytest

from _app_scripts.file import scoreboard_control
from _app_scripts.file.web_server import web_host_actions
from _app_scripts.queue_round import party_teams
from _app_scripts.queue_round.party_teams import RESEND, TRIES


REAL_LOOKUP = party_teams._scoreboard       # conftest stands it in for every test


class Board:
    """A stand-in scoreboard: running or not, its players' teams, and the commands it was sent."""

    def __init__(self, running=False, teams=None):
        self.running = running
        self.teams = dict(teams or {})
        self.sent = []

    def command(self, text):
        self.sent.append(text)
        return True


@pytest.fixture
def board(monkeypatch):
    party_teams.reset()
    fake = Board()
    monkeypatch.setattr(scoreboard_control, "is_running", lambda *args, **kwargs: fake.running)
    monkeypatch.setattr(scoreboard_control, "read_player_teams", lambda: dict(fake.teams))
    monkeypatch.setattr(scoreboard_control, "send_command", fake.command)
    monkeypatch.setattr(web_host_actions, "_save_team_assignment", lambda name, team: None)
    monkeypatch.setattr(party_teams, "saved_names", lambda: [])
    monkeypatch.setattr(party_teams, "_scoreboard", REAL_LOOKUP)
    yield fake
    party_teams.reset()


NAMES = ["Aiko", "Ben", "Chloe", "Dev"]


def test_no_teams_anywhere_means_free_for_all(board):
    assert party_teams.sync(NAMES, 0) == ({}, [], None)
    board.running = True
    assert party_teams.sync(NAMES, 2) == ({}, [], None)
    assert board.sent == []


def test_the_scoreboards_teams_are_used_while_it_runs(board):
    board.running = True
    board.teams = {"Aiko": "RED", "Ben": "BLUE", "Chloe": "RED", "Dev": "BLUE", "Not Here": "GREEN"}
    teams, order, source = party_teams.sync(NAMES, 0)
    assert teams == {"Aiko": "RED", "Ben": "BLUE", "Chloe": "RED", "Dev": "BLUE"}
    assert order == ["RED", "BLUE"] and source == "scoreboard"
    assert board.sent == []


def test_the_scoreboards_export_is_ignored_once_it_closes(board):
    board.teams = {"Aiko": "RED", "Ben": "BLUE"}         # the file stays on disk after it closes
    assert party_teams.sync(NAMES, 0) == ({}, [], None)


def test_names_match_the_scoreboards_whatever_their_case(board):
    board.running = True
    board.teams = {"aiko": "RED", "BEN": "BLUE"}
    teams, _order, _source = party_teams.sync(["Aiko", "Ben"], 0)
    assert teams == {"Aiko": "RED", "Ben": "BLUE"}


def test_a_newcomer_joins_the_smallest_team(board):
    board.running = True
    board.teams = {"Aiko": "RED", "Ben": "BLUE", "Chloe": "RED"}
    teams, _order, _source = party_teams.sync(NAMES, 0)
    assert teams["Dev"] == "BLUE"
    assert "[PLAYER_ADD][NAME]Dev" in board.sent and "[PLAYER_SET_TEAM][NAME]Dev[TEAM]BLUE" in board.sent


def test_random_teams_set_in_the_game_without_the_scoreboard(board):
    party_teams.randomize(NAMES, None, 0, random.Random(1))
    teams, order, source = party_teams.sync(NAMES, 0)
    assert order == ["TEAM 1", "TEAM 2"] and source == "game"
    assert sorted(teams) == sorted(NAMES)
    assert sorted(list(teams.values()).count(team) for team in order) == [2, 2]
    assert board.sent == []


def test_team_names_come_from_the_scoreboards_saved_list_first(board, monkeypatch):
    monkeypatch.setattr(party_teams, "saved_names", lambda: ["Owls", "Foxes"])
    party_teams.randomize(NAMES, 3, 0, random.Random(1))
    assert party_teams.sync(NAMES, 0)[1] == ["Owls", "Foxes", "TEAM 1"]


def test_teams_set_in_the_game_go_to_the_scoreboard_and_are_resent_until_it_shows_them(board):
    board.running = True
    board.teams = {"Aiko": "", "Ben": ""}       # on the scoreboard, no teams
    party_teams.sync(NAMES, 0)
    party_teams.randomize(NAMES, 2, 0, random.Random(2))
    set_team = [text for text in board.sent if text.startswith("[PLAYER_SET_TEAM]")]
    assert len(set_team) == 4
    assert "[PLAYER_ADD][NAME]Chloe" in board.sent and "[PLAYER_ADD][NAME]Aiko" not in board.sent
    teams, _order, source = party_teams.sync(NAMES, 1.5)      # the scoreboard hasn't shown them yet
    assert source == "game" and sorted(teams) == sorted(NAMES)
    board.sent.clear()
    party_teams.sync(NAMES, 1.5 + RESEND)
    assert len([text for text in board.sent if text.startswith("[PLAYER_SET_TEAM]")]) == 4     # sent again
    board.teams = dict(teams)                   # now it has them
    board.sent.clear()
    assert party_teams.sync(NAMES, 3 + 2 * RESEND) == (teams, sorted(set(teams.values())), "scoreboard")
    assert board.sent == []


def test_a_team_is_resent_only_so_many_times(board):
    board.running = True
    party_teams.randomize(["Aiko", "Ben"], 2, 0, random.Random(2))
    for step in range(1, TRIES + 3):
        party_teams.sync(["Aiko", "Ben"], step * (RESEND + 1))
    aiko = [text for text in board.sent if text.startswith("[PLAYER_SET_TEAM][NAME]Aiko")]
    assert len(aiko) == TRIES


def test_teams_cleared_on_the_scoreboard_are_cleared_in_the_game(board):
    board.running = True
    board.teams = {"Aiko": "RED", "Ben": "BLUE"}
    party_teams.sync(["Aiko", "Ben"], 0)
    board.teams = {"Aiko": "", "Ben": "BLUE"}
    # Everyone's on a team while there are teams: she joins the smallest (RED, empty now).
    assert party_teams.sync(["Aiko", "Ben"], 2)[0] == {"Aiko": "RED", "Ben": "BLUE"}
    board.teams = {"Aiko": "RED", "Ben": "BLUE"}
    party_teams.sync(["Aiko", "Ben"], 3)
    board.teams = {"Aiko": "", "Ben": ""}
    board.sent.clear()
    assert party_teams.sync(["Aiko", "Ben"], 5) == ({}, [], None)
    assert board.sent == []


def test_a_move_on_the_scoreboard_wins_over_the_games_once_the_games_was_seen(board):
    board.running = True
    board.teams = {"Aiko": "RED", "Ben": "BLUE"}
    party_teams.sync(["Aiko", "Ben"], 0)
    party_teams.move("Aiko", "BLUE", 0.5)
    assert party_teams.sync(["Aiko", "Ben"], 0.6)[0]["Aiko"] == "BLUE"     # sent; the scoreboard's old team waits
    board.teams["Aiko"] = "BLUE"
    party_teams.sync(["Aiko", "Ben"], 2)
    board.teams["Aiko"] = "RED"                 # moved back on the scoreboard
    assert party_teams.sync(["Aiko", "Ben"], 4)[0]["Aiko"] == "RED"


def test_the_number_of_teams_changes_and_a_removed_teams_players_move(board):
    party_teams.randomize(NAMES, 2, 0, random.Random(1))
    party_teams.set_count(NAMES, 3, 0)
    teams, order, _source = party_teams.sync(NAMES, 0)
    assert order == ["TEAM 1", "TEAM 2", "TEAM 3"]             # the new one's empty, ready to fill
    assert "TEAM 3" not in teams.values()
    party_teams.move("Aiko", "TEAM 3", 0)
    party_teams.set_count(NAMES, 2, 0)
    teams, order, _source = party_teams.sync(NAMES, 0)
    assert order == ["TEAM 1", "TEAM 2"] and teams["Aiko"] in order and len(teams) == 4
    party_teams.set_count(NAMES, 0, 0)
    assert party_teams.sync(NAMES, 0) == ({}, [], None)


def test_teams_start_from_the_count_when_there_are_none(board):
    party_teams.set_count(NAMES, 4, 0)
    teams, order, _source = party_teams.sync(NAMES, 0)
    assert len(order) == 4 and sorted(teams.values()) == sorted(order)     # one each


def test_any_number_of_teams_up_to_one_each(board):
    party_teams.set_count(NAMES, 9, 0)
    assert len(party_teams.sync(NAMES, 0)[1]) == 4
    party_teams.set_count(NAMES, 1, 0)
    teams, order, _source = party_teams.sync(NAMES, 0)
    assert len(order) == 1 and set(teams.values()) == set(order)


# ── the session: the Teams switch and the host's box ──────────────────────────────────────────────────────────────
class Session:
    """Just enough of PartySession for its team methods."""
    from _app_scripts.queue_round.party_session import PartySession
    _seat_names = PartySession._seat_names
    _sync_teams = PartySession._sync_teams
    _teams_action = PartySession._teams_action
    _team_editor = PartySession._team_editor

    def __init__(self, game):
        self.game = game
        self.team_source, self.had_teams, self.team_switch = None, False, False


def fan_art(players=4):
    from tests.test_fan_art_game import make_game
    return make_game(players, start=False)


def test_the_teams_switch_follows_the_teams_in_the_lobby_and_the_host_can_turn_it_off(board):
    game, names = fan_art()
    session = Session(game)
    session._sync_teams(0)
    assert not game.team_play and not game.team_rules()
    board.running = True
    board.teams = {name: ("RED" if index % 2 else "BLUE") for index, name in enumerate(names.values())}
    session._sync_teams(2)
    assert game.team_play and game.team_rules() and game.show_teams()
    session._teams_action({"op": "switch", "on": False}, 2)
    assert not game.team_play and not game.team_rules() and not game.show_teams()     # teams but free-for-all
    session._sync_teams(4)
    assert not game.team_play                   # holds while the teams do
    board.teams = {name: "" for name in names.values()}    # cleared on the scoreboard
    session._sync_teams(6)
    assert not game.teams and board.sent == []  # the game follows: nothing pushed back
    board.teams = {name: "RED" for name in names.values()}
    session._sync_teams(8)
    assert game.team_play                       # teams came back: on again


def test_turning_the_switch_on_without_teams_deals_two(board):
    game, _names = fan_art()
    session = Session(game)
    session._teams_action({"op": "switch", "on": True}, 0)
    assert game.team_play and len(set(game.teams.values())) == 2
    editor = session._team_editor()
    assert editor["source"] == "game" and editor["switch"] and editor["on"]
    assert sorted(len(team["players"]) for team in editor["teams"]) == [2, 2]


def test_the_host_moves_a_player_by_seat(board):
    game, _names = fan_art()
    session = Session(game)
    session._teams_action({"op": "count", "count": 2}, 0)
    seat = game.rotation.index("seat0")
    other = next(team for team in game.team_order if team != game.teams["seat0"])
    session._teams_action({"op": "move", "seat": seat, "team": other}, 0)
    assert game.teams["seat0"] == other
    session._teams_action({"op": "move", "seat": seat, "team": "NO SUCH TEAM"}, 0)
    assert game.teams["seat0"] == other
    session._teams_action({"op": "move", "seat": 99, "team": other}, 0)     # no such seat: nothing


def test_a_game_without_team_rules_has_no_switch_but_counts_by_team(board):
    from tests.test_fake_title_game import make_game as fake_title
    game, _names = fake_title(start=False)
    session = Session(game)
    session._teams_action({"op": "count", "count": 2}, 0)
    assert not game.TEAM_RULES and not game.team_rules()
    assert game.show_teams() and len(game.view(0, "seat0")["teams"]) == 2     # free-for-all, totals by team
    editor = session._team_editor()
    assert not editor["switch"]
    session._teams_action({"op": "switch", "on": False}, 0)                  # no switch to flip
    assert game.show_teams()


# ── shared turn rules ─────────────────────────────────────────────────────────────────────────────────────────────
def test_turns_go_team_by_team_and_round_each_team(board):
    game, _names = fan_art(5)
    game.set_teams({"seat0": "A", "seat1": "A", "seat2": "A", "seat3": "B", "seat4": "B"}, ["A", "B"], True)
    order = []
    eligible = game._active()
    for _ in range(6):
        player = game._team_turn_player(eligible)
        game._begin_team_turn(player)
        order.append(player)
    teams = [game.teams[player] for player in order]
    assert teams == ["A", "B", "A", "B", "A", "B"]
    assert sorted(order[0::2]) == ["seat0", "seat1", "seat2"] and sorted(order[1::2][:2]) == ["seat3", "seat4"]
    assert game._teams_even()


def test_a_team_of_one_opens_the_turn_to_every_team(board):
    game, _names = fan_art(4)
    game.set_teams({"seat0": "A", "seat1": "B", "seat2": "B", "seat3": "B"}, ["A", "B"], True)
    game._begin_team_turn("seat0")
    assert game.open_turn and all(game.plays_this_turn(key) for key in game.rotation)
    game._begin_team_turn("seat1")
    assert not game.open_turn
    assert game.plays_this_turn("seat2") and not game.plays_this_turn("seat0")


def test_standings_go_by_team_and_the_target_counts_team_totals(board):
    game, _names = fan_art(4)
    game.set_teams({"seat0": "A", "seat1": "A", "seat2": "B", "seat3": "B"}, ["A", "B"], True)
    game.seats["seat0"].score, game.seats["seat1"].score = 3, 4
    game.seats["seat2"].score, game.seats["seat3"].score = 6, 0
    view = game.view(0, "seat0")
    assert view["your_team"]["name"] == "A" and [mate for mate in view["your_team"]["mates"]] == ["Player 1"]
    totals = {team["name"]: team["score"] for team in view["teams"]}
    assert totals == {"A": 7, "B": 6}
    assert {player["name"]: player["team"] for player in view["standings"]}["Player 2"] == "B"
