"""The scoreboard shows a party game's own goal and scoring in place of the rules file's while it's played."""

from types import SimpleNamespace

import pytest

from _app_scripts.file import scoreboard_control
from _app_scripts.queue_round import party_lobby, party_session
from _app_scripts.queue_round.party_game import START_SECONDS
from test_party_lobby import STEPS, any_stage, lobby_game

FILE = {"global_title": ["# RULES FOR GUESSING:"], "standard": ["2 PTs Anime"], "lightning_anime": ["1 PT Anime"],
        "global_end": ["Be nice"], "server_footer": ["# PLAY: **[URL]**"]}
MESSAGE = 1024      # bytes: all the scoreboard reads of a command
LINK = "performance-documentation-specifically-understanding.trycloudflare.com"


@pytest.fixture
def board(monkeypatch):
    """What the scoreboard and the player pages are sent, and the app's timers (run with board.wait())."""
    fake = SimpleNamespace(sent=[], pages=[], running=True, timers=[], url="https://guess.example")
    fake.server = SimpleNamespace(set_rules_text=lambda *rules: fake.pages.append(rules), is_running=lambda: True,
                                  get_url=lambda: fake.url)

    def wait():
        timers, fake.timers = fake.timers, []
        for callback in timers:
            callback()

    fake.wait = wait
    monkeypatch.setattr(scoreboard_control, "send_command", fake.sent.append)
    monkeypatch.setattr(scoreboard_control, "is_running", lambda *_args: fake.running)
    monkeypatch.setattr(scoreboard_control, "_last_rules", None)
    monkeypatch.setattr(scoreboard_control, "_party_rules", None)
    monkeypatch.setattr(scoreboard_control.state.widgets, "root",
                        SimpleNamespace(after=lambda _ms, callback: fake.timers.append(callback)), raising=False)
    return fake


def make_session(game, stage, title="Bingo"):
    session = party_session.PartySession.__new__(party_session.PartySession)
    session.game, session.stage, session.mode = game, stage, SimpleNamespace(title=title)
    return session


def test_the_files_rules_are_sent_as_before(board):
    scoreboard_control.set_rules(FILE, None, board.server)
    assert board.sent == ["[RULES]# RULES FOR GUESSING:\n2 PTs Anime\nBe nice\n# PLAY: **guess.example**"]
    assert board.pages == [("# RULES FOR GUESSING:", "2 PTs Anime\nBe nice")]
    scoreboard_control.set_rules(FILE, "anime")
    assert board.sent[-1] == "[RULES]# RULES FOR GUESSING:\n1 PT Anime\nBe nice"


def test_a_party_games_rules_replace_the_files_until_its_over(board):
    scoreboard_control.set_rules(FILE, None, board.server)
    scoreboard_control.set_party_rules("BINGO")
    party = "[RULES]BINGO\n####### \n# PLAY: **guess.example**"
    assert board.sent[-1] == party and len(board.pages) == 1       # the player page keeps the file's
    board.url = "https://new.example"
    scoreboard_control.resend_rules()
    assert board.sent[-1] == party.replace("guess", "new")
    scoreboard_control.set_rules(FILE, None, board.server)      # (the host picks a rules file)
    assert board.sent[-1] == party.replace("guess", "new")
    scoreboard_control.set_party_rules(None)
    board.wait()
    assert "2 PTs Anime" in board.sent[-1] and "BINGO" not in board.sent[-1]


def test_another_party_game_straight_after_keeps_its_own_rules(board):
    scoreboard_control.set_rules(FILE)
    scoreboard_control.set_party_rules("BINGO")
    scoreboard_control.set_party_rules(None)
    scoreboard_control.set_party_rules("TIMELINE")
    board.wait()
    assert board.sent[-1] == "[RULES]TIMELINE" and all("PTs" not in text for text in board.sent[1:])


def test_no_rules_file_means_no_rules_in_a_party_game_either(board):
    scoreboard_control.set_rules({}, None, board.server)
    scoreboard_control.set_party_rules("BINGO")
    scoreboard_control.set_party_rules(None)
    board.wait()
    assert board.sent == []


def test_the_rules_are_the_goal_and_scoring_in_lines_the_scoreboards_width():
    doc = {"goal": "Find the storyteller's **secret pick**, and **fool the others** with yours.", "scoring": [
        {"pts": 3, "text": "**Finding** the storyteller's own anime"}, {"pts": 1, "text": "A vote"},
        {"pts": "1–4", "text": "**The artist**"}, {"text": "**Each round**, by squares:", "places": [
            ["1st", 8], ["2nd–3rd", 7], ["4th–5th", 6], ["…", None], ["14th–15th", 1]]}]}
    assert party_lobby.scoreboard_rules("Storyteller", doc).split("\n") == [
        "# **__STORYTELLER:__**",
        "Find the storyteller's **secret**", "**pick**, and **fool the others** with", "yours.",
        "####### ",
        "**3 PTs** Finding the storyteller's", "> own anime",
        "**1 PT** A vote",
        "**1–4 PTs** The artist",
        "**Each round**, by squares:",
        "> 1st\u00a0**8**, 2nd–3rd\u00a0**7**, 4th–5th\u00a0**6**, …,", "> 14th–15th\u00a0**1**"]


@pytest.mark.parametrize("name", list(STEPS))
def test_every_games_rules_fit_the_scoreboard_and_stay_up_after_the_lobby(monkeypatch, board, name):
    game, stage_type = lobby_game(name, 6)
    stage, _frames = any_stage(monkeypatch, stage_type, (1920, 1080))
    session = make_session(game, stage, name.replace("_", " "))
    board.url = f"https://{LINK}"
    scoreboard_control.set_rules(FILE, None, board.server)
    session._update_scoreboard_rules(game.view(0), True)
    text = scoreboard_control._party_rules
    lines = text.split("\n")
    assert lines[0] == f"# **__{name.replace('_', ' ').upper()}:__**" and len(lines) >= 4
    for line in lines[1:]:
        shown = line.removeprefix("> ").replace("**", "")
        assert len(shown) <= party_lobby.SCOREBOARD_LINE and line.count("**") % 2 == 0, line
    assert len(board.sent[-1].encode()) <= MESSAGE
    sent = len(board.sent)
    game.advance(1)
    game.advance(1 + START_SECONDS)
    now = 2 + START_SECONDS
    for _phase in range(4):
        session._update_scoreboard_rules(game.view(now), True)
        now += 1
        game.advance(now)
    game.finish(now)
    session._update_scoreboard_rules(game.view(now), True)
    assert game.phase == "finished" and scoreboard_control._party_rules == text and len(board.sent) == sent


def test_the_rules_follow_the_settings_the_room_and_a_scoreboard_opened_late(monkeypatch, board):
    game, stage_type = lobby_game("bingo", 3)
    stage, _frames = any_stage(monkeypatch, stage_type, (1920, 1080))
    session = make_session(game, stage)
    board.running = False
    scoreboard_control.set_rules(FILE)
    session._update_scoreboard_rules(game.view(0), True)
    game.advance(1)
    game.advance(1 + START_SECONDS)
    now = 2 + START_SECONDS
    before = scoreboard_control._party_rules
    sent = len(board.sent)
    session._update_scoreboard_rules(game.view(now), False)
    assert len(board.sent) == sent
    board.running = True
    session._update_scoreboard_rules(game.view(now), False)
    assert len(board.sent) == sent + 1 and before in board.sent[-1]
    room = {f"seat{index}": f"Player {index}" for index in range(6)}
    game.synchronize_players(room, now)
    game.players = list(room)       # the next round is dealt to more players
    session._update_scoreboard_rules(game.view(now), True)
    more = scoreboard_control._party_rules
    assert "5th" in more and "5th" not in before
    assert game.change_settings(now, points=4)
    session._update_scoreboard_rules(game.view(now), True)
    assert "1st\u00a0**8**" in more and "1st\u00a0**4**" in scoreboard_control._party_rules


def test_imposters_unseen_points_read_as_a_total(monkeypatch):
    game, stage_type = lobby_game("imposter", 4)
    stage, _frames = any_stage(monkeypatch, stage_type, (1920, 1080))
    view = game.view(0)
    text = party_lobby.scoreboard_rules("Imposter", party_lobby.page_rules(view, stage.lobby_rules(view)))
    assert "5 with no votes" in text and "+" not in text
