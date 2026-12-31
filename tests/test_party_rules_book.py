"""Browsing the party games between them (party_rules_book): the list, each game's page, and its lobby's pictures drawn
off screen with no session."""

from io import BytesIO
import json
import time

import pytest
from PIL import Image

from _app_scripts.queue_round import party_lobby, party_rules_book, party_stage
from test_party_lobby import STEPS, lobby_game


@pytest.fixture
def fake_covers(monkeypatch):
    monkeypatch.setattr(party_stage, "_fetch_cover", lambda _url: party_stage.Art(Image.new("RGBA", (70, 100), "red")))


def wait_for(stage, view):
    for _ in range(300):
        if stage.covers_loaded(view) is not None:
            return
        time.sleep(.01)
    raise AssertionError("the covers never loaded")


@pytest.mark.parametrize("name", list(STEPS))
def test_each_games_pictures_draw_off_screen_without_touching_the_player(fake_covers, name):
    game, cls = lobby_game(name, 0)
    view = game.view(time.monotonic())
    stage = cls(party_rules_book.HEADLESS)      # (a player with no mpv: anything it touched would raise)
    session_types = {"fake_title": "_app_scripts.queue_round.fake_title"}
    if name in session_types:
        import importlib
        from _app_scripts.toggles import cover_censors
        session = importlib.import_module(session_types[name]).Session
        cover_censors.entry = lambda *_args: None
        session.prepare_rules_pictures(stage, game)
    stage.preload(stage._cover_cards(view))
    wait_for(stage, view)
    rules = stage.lobby_rules(view)
    assert rules is not None and len(rules.steps) == STEPS[name]
    image = Image.open(BytesIO(party_lobby.page_pictures(stage, rules)))
    width, height = (size * party_lobby.PAGE_ZOOM for size in party_lobby.PAGE_BOX)
    assert image.size == (width, height * STEPS[name])
    assert stage.force_window == "no" and stage.overlay is None


def test_place_tiles_follow_the_room_as_the_page_is_sent():
    doc = {"goal": "", "steps": [], "ending": None, "min_players": 3,
           "scoring": [{"pts": 1, "text": "a"}, {"text": "b", "places": [], "top": 8}]}
    assert party_lobby.for_room(doc, 0)["scoring"][1]["places"] == [list(tile) for tile in party_lobby.ladder(3, 8)]
    assert party_lobby.for_room(doc, 6)["scoring"][1]["places"] == [list(tile) for tile in party_lobby.ladder(6, 8)]
    assert party_lobby.for_room(doc, 6)["scoring"][0] == {"pts": 1, "text": "a"}


class FakeMode:
    key, title, version, banner = "sample", "Sample", 1, "banners/none.webp"
    retired = False

    def __init__(self):
        from dataclasses import make_dataclass
        self.settings = make_dataclass("Settings", [("points", int, 3)])()
        self.coming_up = "First line\nsecond line.\n\nScoring line"

    def visible(self):
        return True

    def active(self):
        return False

    def queued(self):
        return False


@pytest.fixture
def book(monkeypatch, tmp_path):
    from _app_scripts.file.web_server import web_server
    sent, images = [], {}
    monkeypatch.setattr(party_rules_book, "FOLDER", str(tmp_path))
    monkeypatch.setattr(party_rules_book, "_pages", {})
    monkeypatch.setattr(party_rules_book, "_failed", {})
    monkeypatch.setattr(party_rules_book, "_waiting", {})
    monkeypatch.setattr(party_rules_book, "_building", {})
    monkeypatch.setattr(party_rules_book, "_banners", None)
    monkeypatch.setattr(web_server, "push_party_game_rules", lambda page, sid: sent.append((sid, page)))
    monkeypatch.setattr(web_server, "set_book_image", images.__setitem__)
    monkeypatch.setattr(web_server, "get_connected_player_names", lambda: ["A", "B", "C", "D"])
    mode = FakeMode()
    monkeypatch.setattr(party_rules_book, "_modes", lambda: [mode])
    monkeypatch.setattr(party_rules_book, "_source", lambda mode, settings: f"source-{settings.points}")
    return mode, sent, images


def test_the_list_has_each_games_first_paragraph_and_one_banner_image(book):
    _mode, _sent, images = book
    listed = party_rules_book.catalog()
    assert listed["games"] == [{"key": "sample", "title": "Sample", "about": "First line second line.", "chip": None}]
    token = listed["banners"].rsplit("/", 1)[1]
    assert Image.open(BytesIO(images[token])).size == party_rules_book.BANNER


def test_a_kept_lobby_is_sent_at_once_and_saved_for_the_next_run(book, monkeypatch):
    mode, sent, images = book
    data = BytesIO()
    Image.new("RGB", (8, 8)).save(data, "WEBP")
    doc = {"goal": "Win", "steps": ["one"], "scoring": [{"text": "places", "places": [], "top": 8}],
           "ending": None, "min_players": 2, "image": "/party_image/old", "key": "old"}
    party_rules_book.keep(mode, mode.settings, doc, data.getvalue())
    party_rules_book.request("sample", "sid1")
    (sid, page), = sent
    assert sid == "sid1" and page["rules"]["goal"] == "Win" and page["rules"]["image"].startswith("/party_image/book-")
    assert page["rules"]["scoring"][0]["places"] == [list(tile) for tile in party_lobby.ladder(4, 8)]
    monkeypatch.setattr(party_rules_book, "_pages", {})     # (the next run: read from the folder)
    assert party_rules_book.page_for(mode).doc["goal"] == "Win"
    with open(party_rules_book._paths("sample")[0], encoding="utf-8") as file:
        saved = json.load(file)
    assert "image" not in saved["doc"] and saved["source"] == "source-3"


def test_a_page_not_made_yet_shows_the_summary_then_the_pictures(book, monkeypatch):
    mode, sent, _images = book
    built = []

    def build(mode, source):
        party_rules_book._building[mode.key] = source
        built.append(source)
    monkeypatch.setattr(party_rules_book, "_build", build)
    party_rules_book.request("sample", "sid1")
    party_rules_book.request("sample", "sid2")
    assert [page["pending"] for _sid, page in sent] == [True, True] and sent[0][1]["about"] == mode.coming_up
    assert built == ["source-3"]        # (one build for both)
    sent.clear()
    party_rules_book._finish(mode, "source-3", note="This playlist is too small for it.")
    assert sorted(sid for sid, _page in sent) == ["sid1", "sid2"]
    assert all(page["pending"] is False and page["note"] for _sid, page in sent)
    sent.clear()
    party_rules_book.request("sample", "sid3")     # (tried lately: not again yet)
    assert sent[0][1]["pending"] is False and len(built) == 1


def test_unknown_games_get_nothing(book):
    _mode, sent, _images = book
    party_rules_book.request("nope", "sid1")
    assert sent == []
