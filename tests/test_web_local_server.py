import gzip
import json
import socket
from queue import Queue
from urllib.request import urlopen

import pytest

from _app_scripts.bonus import answers
from _app_scripts.file.web_server import web_server
from _app_scripts.ui import menu_registry
from core.game_state import state


SERVERS = {"Start Web Server", "Start Web Server (Quick Link)", "Start Local Server", "Stop Web Server",
           "Stop Web Server (Quick Link)", "Stop Local Server", "Show Player Link"}


def _server_items():
    labels = {
        item["label"]() if callable(item["label"]) else item["label"]
        for item in menu_registry.get_menu_registry()["file"]
        if isinstance(item, dict) and item.get("label") and ("condition" not in item or item["condition"]())
    }
    return labels & SERVERS


def _tunnel_setup(monkeypatch, *, programs=True, token="", url="", ngrok=""):
    monkeypatch.setattr(web_server, "FLASK_AVAILABLE", True)
    monkeypatch.setattr(web_server, "ngrok_available", lambda: programs)
    monkeypatch.setattr(web_server, "cloudflared_available", lambda: programs)
    monkeypatch.setattr(state.config, "CLOUDFLARE_TUNNEL_TOKEN", token)
    monkeypatch.setattr(state.config, "CLOUDFLARE_PUBLIC_URL", url)
    monkeypatch.setattr(state.config, "NGROK_DOMAIN", ngrok)


@pytest.mark.parametrize("setup, own", [
    ({"programs": False}, False),
    ({}, False),                                    # the program alone isn't a tunnel
    ({"token": "t"}, False),
    ({"token": "t", "url": "u"}, True),
    ({"ngrok": "me.ngrok-free.app"}, True),
    ({"programs": False, "token": "t", "url": "u", "ngrok": "me.ngrok-free.app"}, False),
])
def test_quick_and_local_servers_need_no_setup_and_the_own_tunnel_does(monkeypatch, setup, own):
    _tunnel_setup(monkeypatch, **setup)
    expected = {"Start Web Server (Quick Link)", "Start Local Server"}
    assert _server_items() == expected | ({"Start Web Server"} if own else set())


@pytest.mark.parametrize("mode, stop", [
    ("own", "Stop Web Server"), ("quick", "Stop Web Server (Quick Link)"), ("local", "Stop Local Server"),
])
def test_only_the_running_server_is_offered(monkeypatch, mode, stop):
    _tunnel_setup(monkeypatch, token="t", url="u")
    monkeypatch.setattr(web_server, "_server_listener", object())
    monkeypatch.setattr(web_server, "_server_mode", mode)
    assert _server_items() == {stop, "Show Player Link"}


@pytest.mark.skipif(not web_server.FLASK_AVAILABLE, reason="Web server dependencies are unavailable")
def test_local_server_opens_to_the_network_and_releases_its_port(monkeypatch):
    def unexpected_tunnel(*args):
        pytest.fail("The local server launched a tunnel")

    listener = web_server._WebListener
    asked, opened = [], []

    def bind_on_loopback(host, port, app):      # so the test never triggers a firewall prompt
        asked.append(host)
        return listener("127.0.0.1", port, app)

    start = web_server.start
    monkeypatch.setattr(web_server, "start", lambda **options: start(port=0, **options))
    monkeypatch.setattr(web_server, "_WebListener", bind_on_loopback)
    monkeypatch.setattr(web_server, "_app", None)
    monkeypatch.setattr(web_server, "_socketio", None)
    monkeypatch.setattr(web_server, "_host_password", "test-host")
    for name in ("start_cloudflared", "start_ngrok", "QuickTunnel"):
        monkeypatch.setattr(web_server.web_tunnels, name, unexpected_tunnel)
    _tunnel_setup(monkeypatch, token="t", url="u", ngrok="me.ngrok-free.app")
    monkeypatch.setattr(state.config, "HOST_PASSWORD", "test-host")
    monkeypatch.setattr(answers, "_schedule_web_poll", lambda: None)
    monkeypatch.setattr(answers.webbrowser, "open", lambda url: opened.append(url) or True)

    try:
        answers.toggle_web_server("local")
        port = web_server._server_listener.port
        assert asked == ["0.0.0.0"]
        assert web_server.running_mode() == "local"
        assert opened == [f"{web_server.this_pc_url()}/#host"] == [f"http://localhost:{port}/#host"]
        link = web_server.get_url()
        assert link.startswith("http://") and link.endswith(f":{port}")
        assert web_server._socketio.server.eio.ping_interval == 25
        host = web_server._socketio.test_client(web_server._app)
        host.emit("claim_host", {"password": "test-host"})
        granted = next(event for event in host.get_received() if event["name"] == "host_granted")
        assert granted["args"][0]["player_link"] == link
        with urlopen(f"http://127.0.0.1:{port}", timeout=2) as response:
            assert response.status == 200

        answers.toggle_web_server("own")        # another server doesn't stop or replace this one
        assert web_server.running_mode() == "local"
        assert not web_server.start(quick_tunnel=True)

        answers.toggle_web_server("local")
        assert not web_server.is_running()
        assert web_server.get_url() == web_server.this_pc_url() == web_server.running_mode() == ""
        with pytest.raises(OSError):
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                pass
        assert start(port=port)
    finally:
        web_server.stop()


@pytest.mark.skipif(not web_server.FLASK_AVAILABLE, reason="Web server dependencies are unavailable")
@pytest.mark.parametrize("cloudflare, expected_interval", [(False, 50000), (True, 25000)])
def test_polling_handshake_uses_longer_heartbeat_only_for_ngrok(monkeypatch, cloudflare, expected_interval):
    listener = web_server._WebListener
    monkeypatch.setattr(web_server, "_WebListener", lambda host, port, app: listener("127.0.0.1", port, app))
    monkeypatch.setattr(web_server.web_tunnels, "start_cloudflared", lambda *args: (None, "https://cloudflare.test"))
    monkeypatch.setattr(web_server.web_tunnels, "start_ngrok", lambda *args: (None, "https://ngrok.test"))
    monkeypatch.setattr(web_server, "_app", None)
    monkeypatch.setattr(web_server, "_socketio", None)

    try:
        cloudflare_options = {"cloudflare_token": "test", "cloudflare_url": "https://cloudflare.test"} if cloudflare else {}
        assert web_server.start(port=0, ngrok_domain="example.ngrok-free.app", **cloudflare_options)
        client = web_server._app.test_client()
        response = client.get("/socket.io/?EIO=4&transport=polling")
        assert response.status_code == 200
        assert response.data.startswith(b"0")
        handshake = json.loads(response.data[1:])
        assert handshake["pingInterval"] == expected_interval
        assert handshake["pingTimeout"] == 20000
        assert "websocket" in handshake["upgrades"]
    finally:
        web_server.stop()


@pytest.fixture
def web_app(monkeypatch):
    if not web_server.FLASK_AVAILABLE:
        pytest.skip("Web server dependencies are unavailable")
    monkeypatch.setattr(web_server, "_app", None)
    monkeypatch.setattr(web_server, "_socketio", None)
    monkeypatch.setattr(web_server, "_session_history", ((), "session_history.txt"))
    monkeypatch.setattr(web_server, "_host_password", "test-host")
    monkeypatch.setattr(web_server, "_host_sids", set())
    monkeypatch.setattr(web_server, "_playback_watchers", set())
    monkeypatch.setattr(web_server, "_current_toggles", {})
    monkeypatch.setattr(web_server, "_playback_state", {})
    monkeypatch.setattr(web_server, "_current_scores", None)
    web_server._build_app(same_origin=True)
    return web_server._app


def test_party_host_actions_are_scoped_to_the_host_and_current_game(web_app, monkeypatch):
    monkeypatch.setattr(web_server, "_party_game", "current")
    monkeypatch.setattr(web_server, "_party_actions", Queue())
    host = web_server._socketio.test_client(web_app)
    player = web_server._socketio.test_client(web_app)
    host.emit("claim_host", {"password": "test-host"})

    assignment = {"turn": 1, "seat": 2, "role_revision": 0, "phase": "clue", "action_id": "1"}
    for event, fields in (("party_sit_out", {"seat": 2, "out": True}), ("party_end_after_round", {}),
                          ("party_end_now", {}), ("party_assign_turn", assignment)):
        assert player.emit(event, {"game": "current", **fields}, callback=True) is False
        assert host.emit(event, {"game": "previous", **fields}, callback=True) is False
        assert host.emit(event, {"game": "current", **fields}, callback=True) is True

    assert web_server.next_party_action()[1] == {
        "kind": "sit_out", "game": "current", "seat": 2, "out": True, "host": True,
    }
    assert web_server.next_party_action()[1] == {"kind": "end_after_round", "game": "current"}
    assert web_server.next_party_action()[1] == {"kind": "end_now", "game": "current"}
    queued_assignment = web_server.next_party_action()[1]
    assert queued_assignment == {**assignment, "game": "current", "kind": "assign_turn"}
    assert host.emit("party_assign_turn", {**assignment, "game": "current", "seat": True}, callback=True) is False
    assert web_server.next_party_action() is None


def test_party_info_popup_reaches_players_and_late_connections(web_app, monkeypatch):
    from types import SimpleNamespace
    from _app_scripts.file.metadata import metadata_panel
    from _app_scripts.information import information_popup
    from _app_scripts.queue_round.party_session import PartySession

    for name, value in {
        "_party_game": None, "_party_public_metadata": {}, "_current_metadata": {},
        "_info_public": False, "_vote_skip_enabled": True, "_vote_skip_open": False,
        "_party_images": {}, "_party_ink_watchers": set(), "_party_search": None,
    }.items():
        monkeypatch.setattr(web_server, name, value)
    monkeypatch.setattr(web_server, "is_running", lambda: True)
    monkeypatch.setattr(metadata_panel, "_web_metadata_token", 0)
    monkeypatch.setattr(metadata_panel, "build_web_metadata", lambda data, filename: {**data, "filename": filename})
    popups = []
    monkeypatch.setattr(information_popup, "show_entry_popup", lambda data, entry: popups.append((data, entry)))
    monkeypatch.setattr(information_popup, "hide_entry_popup", lambda: None)

    host = web_server._socketio.test_client(web_app)
    player = web_server._socketio.test_client(web_app)
    host.emit("claim_host", {"password": "test-host"})

    def received(client, event):
        return [item["args"][0] for item in client.get_received() if item["name"] == event]

    web_server.set_party_game("current")
    web_server.push_metadata({"title": "Unrevealed playback"})
    assert not received(player, "info_public_update")
    assert received(host, "metadata_update")[-1]["title"] == "Unrevealed playback"

    session = PartySession.__new__(PartySession)
    session.mode = SimpleNamespace(title="Party game")
    session.game = SimpleNamespace(id="current", cards={"card": SimpleNamespace(metadata_entry="theme.webm")})
    session.stage = SimpleNamespace(zoom=False)
    session.last_card = session.info_key = session.clip_entry = None
    session.clip_state = ""
    session._info_card = lambda view: view.get("card")
    session._info_data = lambda card, entry: {"title": "Revealed anime"}
    session._show_info({"card": "card"})
    revealed = {"title": "Revealed anime", "filename": "theme.webm"}
    assert popups == [({"title": "Revealed anime"}, "theme.webm")]
    assert received(player, "info_public_update") == [{"show": True, "metadata": revealed}]
    assert received(host, "metadata_update") == [revealed]
    assert not web_server._vote_skip_open

    # The popup can close while players keep reading, and private playback updates cannot replace their reveal.
    session._show_info({})
    details = {**revealed, "studios": ["Studio"]}
    web_server.push_metadata(details, party_game="current")
    web_server.push_metadata({"title": "Next hidden anime"})
    assert received(player, "info_public_update") == [{"show": True, "metadata": details}]
    newcomer = web_server._socketio.test_client(web_app)
    assert received(newcomer, "info_public_update") == [{"show": True, "metadata": details}]

    # Ending the game clears its live public info; an old asynchronous worker cannot restore it.
    web_server.set_party_game(None)
    assert received(player, "info_public_update") == [{"show": False}]
    web_server.push_metadata(details, party_game="current")
    assert not received(player, "info_public_update")
    assert web_server._current_metadata == {"title": "Next hidden anime"}
    assert not received(web_server._socketio.test_client(web_app), "info_public_update")


def test_witness_question_and_answer_reach_the_party_action_queue(web_app, monkeypatch):
    monkeypatch.setattr(web_server, "_party_game", "current")
    monkeypatch.setattr(web_server, "_party_connections", {})
    monkeypatch.setattr(web_server, "_connected_players", {})
    monkeypatch.setattr(web_server, "_party_actions", Queue())
    player = web_server._socketio.test_client(web_app)
    player.emit("set_name", {"name": "Ann"})
    player.emit("party_hello", {"key": "a" * 48})
    answer = {"game": "current", "turn": 1, "phase": "ask", "question": "saved_routes", "choice": "yes"}
    assert player.emit("party_action", answer, callback=True) is True
    assert web_server.next_party_action()[1] == answer
    for invalid in (1, "x" * 65):
        assert player.emit("party_action", {**answer, "question": invalid}, callback=True) is False
    assert web_server.next_party_action() is None


def test_bingo_square_reaches_the_party_action_queue(web_app, monkeypatch):
    monkeypatch.setattr(web_server, "_party_game", "current")
    monkeypatch.setattr(web_server, "_party_connections", {})
    monkeypatch.setattr(web_server, "_connected_players", {})
    monkeypatch.setattr(web_server, "_party_actions", Queue())
    player = web_server._socketio.test_client(web_app)
    player.emit("set_name", {"name": "Ann"})
    player.emit("party_hello", {"key": "b" * 48})
    action = {"game": "current", "turn": 1, "phase": "call", "deal": 1}
    for cell in (0, 24):
        payload = {**action, "cell": cell}
        assert player.emit("party_action", payload, callback=True) is True
        assert web_server.next_party_action()[1] == payload
    for invalid in (None, False, "0", [], -1):
        assert player.emit("party_action", {**action, "cell": invalid}, callback=True) is False
    assert web_server.next_party_action() is None


def test_overlap_placements_and_solves_reach_the_party_action_queue(web_app, monkeypatch):
    monkeypatch.setattr(web_server, "_party_game", "current")
    monkeypatch.setattr(web_server, "_party_connections", {})
    monkeypatch.setattr(web_server, "_connected_players", {})
    monkeypatch.setattr(web_server, "_party_actions", Queue())
    player = web_server._socketio.test_client(web_app)
    player.emit("set_name", {"name": "Ann"})
    player.emit("party_hello", {"key": "c" * 48})
    action = {"game": "current", "turn": 1, "phase": "place"}
    rules = ["Has a double letter", "Aired in an even year", "Adventure"]
    for fields in ({"area": 0}, {"area": 7}, {"solve": rules}, {"solve": rules[:2]}, {"solve": None}):
        payload = {**action, **fields}
        assert player.emit("party_action", payload, callback=True) is True
        assert web_server.next_party_action()[1] == payload
    for fields in ({"area": -1}, {"area": 8}, {"area": True}, {"solve": "Adventure"}, {"solve": []},
                   {"solve": [None, "Adventure"]}, {"solve": ["x" * 161, "Adventure"]}):
        assert player.emit("party_action", {**action, **fields}, callback=True) is False
    assert web_server.next_party_action() is None


def test_getting_warmers_tag_sentence_reaches_the_party_action_queue(web_app, monkeypatch):
    monkeypatch.setattr(web_server, "_party_game", "current")
    monkeypatch.setattr(web_server, "_party_connections", {})
    monkeypatch.setattr(web_server, "_connected_players", {})
    monkeypatch.setattr(web_server, "_party_actions", Queue())
    player = web_server._socketio.test_client(web_app)
    player.emit("set_name", {"name": "Ann"})
    player.emit("party_hello", {"key": "d" * 48})
    clue = {"game": "current", "turn": 1, "phase": "prepare", "role_revision": 0, "deal": 1, "question": "genre",
            "tag": "Mostly female cast"}
    assert player.emit("party_action", clue, callback=True) is True
    assert web_server.next_party_action()[1] == clue        # the tag too: without it the game reads a comparison
    for invalid in (1, None, "x" * 65):
        assert player.emit("party_action", {**clue, "tag": invalid}, callback=True) is False
    assert web_server.next_party_action() is None


def test_every_field_a_party_page_sends_gets_through_to_the_game():
    """The server passes on only the fields it lists: one a page sends that isn't there never reaches the game (the
    unit tests call the games directly, so they can't see that)."""
    import glob
    import os
    import re

    folder = os.path.dirname(web_server.__file__)
    with open(os.path.join(folder, "web_server.py"), encoding="utf-8") as file:
        source = file.read()
    listed = re.search(r"data = \{field: data\[field\] for field in \(([^)]*)\)", source)
    passed = set(re.findall(r"'(\w+)'", listed.group(1)))
    sent = {}
    for path in glob.glob(os.path.join(folder, "*_html.py")):
        with open(path, encoding="utf-8") as file:
            page = file.read()
        for body in re.findall(r"(?:Party\.send|\bsend)\(\s*(?:\w+\s*\?\s*)?\{([^{}]*)\}", page):
            for field in re.findall(r"(?:^|,)\s*([A-Za-z_]\w*)\s*(?::|(?=,|$))", body):
                sent.setdefault(field, set()).add(os.path.basename(path))
    assert {"tag", "area", "solve", "cell", "card"} <= set(sent)       # the scan finds them
    assert {field: pages for field, pages in sent.items() if field not in passed} == {}


def test_a_player_in_the_game_opens_and_closes_the_drawing_and_a_new_game_or_leaving_closes_it(web_app, monkeypatch):
    monkeypatch.setattr(web_server, "_party_game", "current")
    monkeypatch.setattr(web_server, "_party_connections", {})
    monkeypatch.setattr(web_server, "_connected_players", {})
    monkeypatch.setattr(web_server, "_party_ink_watchers", set())
    monkeypatch.setattr(web_server, "_party_images", {})
    player = web_server._socketio.test_client(web_app)
    stranger = web_server._socketio.test_client(web_app)
    player.emit("set_name", {"name": "Ann"})
    player.emit("party_hello", {"key": "a" * 48})
    assert stranger.emit("party_ink_watch", {"game": "current", "on": True}, callback=True) is False
    assert player.emit("party_ink_watch", {"game": "previous", "on": True}, callback=True) is False
    assert player.emit("party_ink_watch", {"game": "current", "on": "yes"}, callback=True) is False
    assert not web_server._party_ink_watchers
    assert player.emit("party_ink_watch", {"game": "current", "on": True}, callback=True) is True
    (sid,) = web_server._party_ink_watchers
    assert web_server.party_ink_watching(sid)
    assert player.emit("party_ink_watch", {"game": "current", "on": False}, callback=True) is True
    assert not web_server.party_ink_watching(sid)
    player.emit("party_ink_watch", {"game": "current", "on": True})
    web_server.set_party_game("next")           # a new game: closed until the page says again
    assert not web_server._party_ink_watchers
    player.emit("party_ink_watch", {"game": "next", "on": True})
    assert web_server.party_ink_watching(sid)
    player.disconnect()
    assert not web_server._party_ink_watchers


def test_a_party_image_is_served_as_the_kind_it_is(web_app, monkeypatch):
    from io import BytesIO
    from PIL import Image

    monkeypatch.setattr(web_server, "_party_images", {})
    for token, kind in (("cover", "JPEG"), ("rules-1", "WEBP")):
        data = BytesIO()
        Image.new("RGB", (4, 4)).save(data, kind)
        web_server.set_party_image(token, data.getvalue())
    client = web_app.test_client()
    assert client.get("/party_image/cover").mimetype == "image/jpeg"        # Fake Title's censored covers
    assert client.get("/party_image/rules-1").mimetype == "image/webp"      # the rules' pictures
    assert client.get("/party_image/gone").status_code == 404


def test_text_responses_negotiate_gzip_and_revalidate(web_app, monkeypatch):
    titles = ["Moon over Tokyo"] * 500
    monkeypatch.setattr(web_server, "_titles_provider", lambda: titles)
    client = web_app.test_client()
    for path in ("/", "/titles"):
        plain = client.get(path, headers={"Accept-Encoding": "gzip;q=0, identity"})
        compressed = client.get(path, headers={"Accept-Encoding": "gzip"})
        assert "Content-Encoding" not in plain.headers
        assert compressed.headers["Content-Encoding"] == "gzip"
        assert gzip.decompress(compressed.data) == plain.data
        assert len(compressed.data) < len(plain.data) / 2
        assert compressed.headers["Vary"] == "Accept-Encoding"
        assert compressed.headers["ETag"] != plain.headers["ETag"]
        cached = client.get(path, headers={
            "Accept-Encoding": "gzip",
            "If-None-Match": compressed.headers["ETag"],
        })
        assert (cached.status_code, cached.data) == (304, b"")
    assert json.loads(gzip.decompress(compressed.data)) == titles
    titles.append("A new title")
    assert client.get("/titles", headers={
        "Accept-Encoding": "gzip",
        "If-None-Match": compressed.headers["ETag"],
    }).status_code == 200


def test_history_is_only_sent_on_request_and_retains_its_filename(web_app):
    existing = web_server._socketio.test_client(web_app)
    existing.get_received()
    web_server.push_session_history(["One", "<Two>"], "show.txt")
    joined = web_server._socketio.test_client(web_app)
    assert not existing.get_received()
    assert "session_history" not in [event["name"] for event in joined.get_received()]
    client = web_app.test_client()
    assert b"&lt;Two&gt;" in client.get("/history").data
    download = client.get("/history/download", headers={"Accept-Encoding": "gzip"})
    assert gzip.decompress(download.data) == b"One\n<Two>"
    assert download.headers["Content-Disposition"] == 'attachment; filename="show.txt"'
    web_server.push_session_history(["One", "<Two>"], "another-show.txt")
    renamed = client.get("/history/download", headers={
        "Accept-Encoding": "gzip",
        "If-None-Match": download.headers["ETag"],
    })
    assert renamed.status_code == 200
    assert 'filename="another-show.txt"' in renamed.headers["Content-Disposition"]
    web_server.push_session_history([], "next-show.txt")
    assert client.get("/history/download").data == b"No session history yet."


def test_host_updates_deduplicate_and_explicit_refresh_targets_a_host(web_app):
    socketio = web_server._socketio
    player = socketio.test_client(web_app)
    first = socketio.test_client(web_app)
    second = socketio.test_client(web_app)
    for client in (first, second):
        client.emit("claim_host", {"password": "test-host"})
    for client in (player, first, second):
        client.get_received()

    web_server.push_toggles({"mute": False})
    web_server.push_playback_state(0, 60000, False)
    web_server.push_scores({"players": []})
    for client in (first, second):
        assert [event["name"] for event in client.get_received()] == [
            "toggles_update", "playback_state", "scores_update",
        ]
    assert not player.get_received()

    web_server.push_toggles({"mute": False})
    web_server.push_playback_state(0, 60000, False)
    web_server.push_scores({"players": []})
    assert not first.get_received()
    assert not second.get_received()

    sid = socketio.server.manager.sid_from_eio_sid(first.eio_sid, "/")
    web_server.push_scores({"players": []}, to_sid=sid)
    web_server.push_playback_state(0, 60000, False, to_sid=sid)
    assert [event["name"] for event in first.get_received()] == ["scores_update", "playback_state"]
    assert not second.get_received()

    web_server.push_playback_state(1500, 60000, True)
    web_server.push_scores({"players": [{"name": "Player", "score": 1}]})
    for client in (first, second):
        assert [event["name"] for event in client.get_received()] == ["playback_state", "scores_update"]

    reconnect = socketio.test_client(web_app)
    reconnect.emit("claim_host", {"password": "test-host"})
    received = {event["name"]: event["args"][0] for event in reconnect.get_received()}
    assert received["toggles_update"] == {"mute": False}
    assert received["playback_state"]["current_ms"] == 1500


def test_host_renames_only_the_selected_duplicate(web_app, monkeypatch):
    monkeypatch.setattr(web_server, "_connected_players", {})
    monkeypatch.setattr(web_server, "_player_meta", {})
    monkeypatch.setattr(web_server, "_submitted_answers", [])
    monkeypatch.setattr(web_server, "_submitted_sids", set())
    monkeypatch.setattr(web_server, "_pending_selections", {})
    monkeypatch.setattr(web_server, "_answer_queue", Queue())
    monkeypatch.setattr(web_server, "_host_messages", [])
    monkeypatch.setattr(web_server, "_current_question", None)

    def events(client, name):
        return [event["args"][0] for event in client.get_received() if event["name"] == name]

    socketio = web_server._socketio
    host = socketio.test_client(web_app)
    host.emit("claim_host", {"password": "test-host"})
    original = socketio.test_client(web_app)
    duplicate = socketio.test_client(web_app)
    original.emit("set_name", {"name": "Alex"})
    original.emit("submit_answer", {"answer": "One"})
    original.emit("host_message_send", {"text": "Hello"})
    duplicate.emit("set_name", {"name": "Alex"})
    players = events(host, "players_update")[-1]["players"]
    assert [(p["name"], p["dup_index"]) for p in players] == [("Alex", 1), ("Alex", 2)]
    selected_sid = players[1]["sid"]

    rename = {"old_name": "Alex", "new_name": "AlexTwo"}
    host.emit("rename_player", rename)
    host.emit("rename_player", {**rename, "sid": "disconnected"})
    assert not events(original, "name_forced")
    assert not events(duplicate, "name_forced")

    host.emit("rename_player", {**rename, "sid": selected_sid})
    players = events(host, "players_update")[-1]["players"]
    assert [(p["name"], p["submitted"]) for p in players] == [("Alex", True), ("AlexTwo", False)]
    assert not events(original, "name_forced")
    assert events(duplicate, "name_forced") == [{"name": "AlexTwo"}]
    assert web_server._host_messages[0]["name"] == "Alex"

    host.emit("rename_player", {**rename, "sid": selected_sid, "new_name": "Stale"})
    assert not events(duplicate, "name_forced")
    host.emit("rename_player", {"old_name": "Alex", "new_name": "AlexOne"})
    assert events(original, "name_forced") == [{"name": "AlexOne"}]
    assert web_server._submitted_answers == [{"name": "AlexOne", "answer": "One"}]
    assert web_server._host_messages[0]["name"] == "AlexOne"


@pytest.mark.parametrize("third_ip", ["192.0.2.4", "192.0.2.3"])
def test_host_can_unban_a_same_name_device(web_app, monkeypatch, third_ip):
    monkeypatch.setattr(web_server, "_connected_players", {})
    monkeypatch.setattr(web_server, "_player_meta", {})
    monkeypatch.setattr(web_server, "_ip_bans", {})
    monkeypatch.setattr(web_server, "_banned_names", set())
    monkeypatch.setattr(web_server, "_shadow_kicked_players", {})
    monkeypatch.setattr(web_server, "_submitted_answers", [{"name": "Alex", "answer": "One"}])
    monkeypatch.setattr(web_server, "_submitted_sids", set())

    def connect(ip, name=None):
        client = web_server._socketio.test_client(web_app, headers={"X-Forwarded-For": ip})
        if name:
            client.emit("set_name", {"name": name})
        return client

    def roster(client):
        return next(event["args"][0]["players"] for event in reversed(client.get_received())
                    if event["name"] == "players_update")

    host = connect("192.0.2.1")
    host.emit("claim_host", {"password": "test-host"})
    original = connect("192.0.2.2", "Alex")
    second_ip = "192.0.2.3"
    duplicate = connect(second_ip, "Alex")
    third = connect(third_ip, "Alex")
    _, second, last = roster(host)

    host.emit("ip_ban_device", {"sid": second["sid"]})
    active, banned, _ = roster(host)
    assert (banned["name"], banned["dup_index"], banned["kicked"]) == ("Alex", 2, True)
    assert not active["kicked"] and active["submitted"]
    assert original.is_connected() and not duplicate.is_connected()
    assert not connect(second_ip).is_connected()
    assert [(player["name"], player["kicked"]) for player in roster(original)] == [("Alex", False)]

    unban = {"ban_id": banned["ban_id"]}
    original.emit("unban_player", unban)
    assert not connect(second_ip).is_connected()
    host.emit("ip_ban_device", {"sid": last["sid"]})
    assert not third.is_connected()
    assert [player["dup_index"] for player in roster(host) if player["kicked"]] == [2, 3]

    host.emit("name_ban", {"name": "Alex"})
    host.emit("unban_player", {"name": "Alex"})
    assert not connect(second_ip).is_connected()
    assert not connect(third_ip).is_connected()
    host.emit("unban_player", unban)
    assert len(roster(host)) == 1
    assert connect(second_ip).is_connected() == (second_ip != third_ip)
    assert not connect(third_ip).is_connected()

    host.emit("unban_player", {"ban_id": last["sid"]})
    assert not roster(host)
    assert connect(third_ip, "Alex").is_connected()


def test_hidden_host_keeps_control_changes_and_catches_up_when_reopened(web_app):
    socketio = web_server._socketio
    hidden = socketio.test_client(web_app)
    visible = socketio.test_client(web_app)
    hidden.emit("claim_host", {"password": "test-host", "watch_playback": False})
    visible.emit("claim_host", {"password": "test-host", "watch_playback": True})
    hidden.get_received()
    visible.get_received()

    def positions(client):
        return [event["args"][0]["current_ms"] for event in client.get_received()
                if event["name"] == "playback_state"]

    web_server.push_playback_state(0, 60000, True, volume=50)
    web_server.push_playback_state(1000, 60000, True, volume=50)
    web_server.push_playback_state(2000, 60000, True, volume=50)
    assert positions(hidden) == [0]
    assert positions(visible) == [0, 1000, 2000]

    hidden.emit("watch_playback", True)
    assert positions(hidden) == [2000]
    web_server.push_playback_state(3000, 60000, True, volume=50)
    assert positions(hidden) == [3000]
    hidden.emit("watch_playback", False)
    web_server.push_playback_state(4000, 60000, True, volume=55)
    web_server.push_playback_state(5000, 60000, False, volume=55)
    assert positions(hidden) == [4000, 5000]


def test_card_details_go_only_to_the_player_who_asks_and_only_what_the_game_allows(web_app, monkeypatch):
    monkeypatch.setattr(web_server, "_party_game", "current")
    monkeypatch.setattr(web_server, "_party_connections", {})
    monkeypatch.setattr(web_server, "_connected_players", {})
    asked = []

    def lookup(key, card_id):
        asked.append((key, card_id))
        return {"title": "Bleach"} if card_id == "mal:1" else None
    monkeypatch.setattr(web_server, "_party_card_info", lookup)
    player = web_server._socketio.test_client(web_app)
    other = web_server._socketio.test_client(web_app)
    stranger = web_server._socketio.test_client(web_app)
    for client, name, key in ((player, "Ann", "a"), (other, "Bob", "b")):
        client.emit("set_name", {"name": name})
        client.emit("party_hello", {"key": key * 48})
    for client in (player, other, stranger):
        client.get_received()

    def answers(client):
        return [message["args"][0] for message in client.get_received() if message["name"] == "party_card_info"]

    player.emit("party_card_info", {"game": "current", "id": "mal:1"})
    player.emit("party_card_info", {"game": "current", "id": "mal:2"})
    assert answers(player) == [{"game": "current", "id": "mal:1", "card": {"title": "Bleach"}},
                               {"game": "current", "id": "mal:2", "card": None}]
    assert answers(other) == []
    for bad in ({"game": "previous", "id": "mal:1"}, {"game": "current", "id": 1}, {"game": "current", "id": "x" * 65}):
        player.emit("party_card_info", bad)
    stranger.emit("party_card_info", {"game": "current", "id": "mal:1"})
    assert answers(player) == [] and answers(stranger) == []
    assert [card_id for _key, card_id in asked] == ["mal:1", "mal:2"] and asked[0][0] == asked[1][0]
