"""Quick tunnels: a fake cloudflared stands in for the real one, so nothing here goes online."""

import sys
import threading
import time
from types import SimpleNamespace

import pytest

from core.game_state import state
from _app_scripts.bonus import answers
from _app_scripts.file import scoreboard_control
from _app_scripts.file.web_server import web_server, web_tunnels


def fake_cloudflared(tmp_path, body):
    """A stand-in for cloudflared: runs ``body`` with ``run`` = how many times it has been started."""
    runs = tmp_path / "runs.txt"
    script = (
        "import sys, time\n"
        f"runs = {str(runs)!r}\n"
        "open(runs, 'a').write('x')\n"
        "run = len(open(runs).read())\n"
        "def log(text):\n"
        "    print('2026-12-13T19:11:33Z ' + text, file=sys.stderr, flush=True)\n"
        + body
    )
    return [sys.executable, "-c", script], runs


def wait_for(condition, timeout=10.0):
    deadline = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > deadline:
            pytest.fail("timed out")
        time.sleep(0.02)


LINK = "https://brave-tiger-lamp.trycloudflare.com"
CONNECTS = (
    "log(f'INF |  https://brave-tiger-lamp.trycloudflare.com  |')\n"
    "log('INF Registered tunnel connection connIndex=0 protocol=quic')\n"
)


@pytest.fixture
def quick(monkeypatch):
    monkeypatch.setattr(web_tunnels, "log_warning", lambda *args: None)
    monkeypatch.setattr(web_tunnels.QuickTunnel, "REPLACE_DELAYS", (0, 0))
    monkeypatch.setattr(web_tunnels.QuickTunnel, "DNS_EVERY", 0)
    monkeypatch.setattr(web_tunnels.QuickTunnel, "DNS_STEADY", 1)
    monkeypatch.setattr(web_tunnels.QuickTunnel, "RECHECK", 0)
    tunnels = []

    def make(command, answers=lambda host: True, dns_has=lambda host: True):
        changes = []
        tunnel = web_tunnels.QuickTunnel(0, lambda t: changes.append((t.address, t.failed)), command=command,
                                         answers=answers, dns_has=dns_has)
        tunnels.append(tunnel)
        tunnel.start()
        return tunnel, changes

    yield make
    for tunnel in tunnels:
        tunnel.stop()


@pytest.mark.parametrize("answers", [[True], [False, True]])
def test_the_link_is_handed_out_before_the_check_and_stopping_is_quiet(tmp_path, quick, answers):
    replies = list(answers)
    let_check = threading.Event()
    command, _ = fake_cloudflared(tmp_path, CONNECTS + "time.sleep(60)\n")
    tunnel, changes = quick(command, lambda host: let_check.wait(10) and replies.pop(0))
    wait_for(lambda: changes)
    assert changes == [(LINK, "")] and tunnel.confirmed is None
    let_check.set()
    wait_for(lambda: tunnel.confirmed)
    assert not replies
    process = tunnel._process
    tunnel.stop()
    process.wait(5)
    time.sleep(0.2)
    assert changes == [(LINK, "")]


def test_the_link_is_left_alone_until_cloudflares_dns_steadily_has_it(tmp_path, quick, monkeypatch):
    # Opening it earlier makes Cloudflare's servers answer "no such tunnel" for the next 30 seconds.
    monkeypatch.setattr(web_tunnels.QuickTunnel, "DNS_STEADY", 3)
    seen = [False, True, True, False, True, True, True]
    log = []

    def dns_has(host):
        log.append(seen[len(log)])
        return log[-1]

    command, _ = fake_cloudflared(tmp_path, CONNECTS + "time.sleep(60)\n")
    _, changes = quick(command, lambda host: log.append(host) or True, dns_has)
    wait_for(lambda: changes and len(log) > len(seen))
    assert log == seen + ["brave-tiger-lamp.trycloudflare.com"]


def test_a_set_wait_replaces_dns_that_cannot_be_asked(tmp_path, quick, monkeypatch):
    monkeypatch.setattr(web_tunnels.QuickTunnel, "SETTLE", 0.6)
    asked, checked = [], []
    command, _ = fake_cloudflared(tmp_path, CONNECTS + "time.sleep(60)\n")
    _, changes = quick(command, lambda host: checked.append(time.monotonic()) or True,
                       lambda host: asked.append(time.monotonic()))
    wait_for(lambda: changes and checked)
    assert len(asked) == 3 and checked[0] - asked[0] >= 0.5


def _dns_reply(query, *, flags=0x8400, answers=1):
    return query[:2] + flags.to_bytes(2, "big") + (1).to_bytes(2, "big") + answers.to_bytes(2, "big") + query[8:]


@pytest.mark.parametrize("replies, expected", [
    ([{}, {}], True),
    ([{}, {"flags": 0x8403, "answers": 0}], False),     # one server doesn't have the name yet
    ([{}, None], True),                                 # one doesn't answer
    ([None, None], None),
    ([{"flags": 0x8000}, {"flags": 0x8003, "answers": 0}], None),   # a router answering in their place
    ([{"flags": 0x8405, "answers": 0}, None], None),    # refused
])
def test_source_dns_needs_every_answering_server_to_have_the_name(monkeypatch, replies, expected):
    replies = iter(replies)

    class Socket:
        __enter__ = lambda self: self
        __exit__ = lambda self, *error: None
        settimeout = lambda self, seconds: None

        def __init__(self, *kind):
            self.reply = next(replies)

        def sendto(self, query, server):
            self.query = query

        def recv(self, size):
            if self.reply is None:
                raise TimeoutError
            return _dns_reply(self.query, **self.reply)

    dns = web_tunnels.SourceDns()
    dns._servers = ["192.0.2.1", "192.0.2.2"]
    monkeypatch.setattr(web_tunnels.socket, "socket", Socket)
    assert dns("brave-tiger-lamp.trycloudflare.com") is expected


@pytest.mark.parametrize("answer", [False, None])
def test_a_connected_tunnel_is_handed_out_and_kept_even_if_the_check_never_succeeds(tmp_path, quick, monkeypatch, answer):
    monkeypatch.setattr(web_tunnels.QuickTunnel, "CONNECT_WAIT", 1.5)
    command, runs = fake_cloudflared(tmp_path, CONNECTS + "time.sleep(60)\n")
    tunnel, changes = quick(command, lambda host: answer)
    wait_for(lambda: tunnel.confirmed is False)
    assert changes == [(LINK, "")]
    time.sleep(1.6)                         # past CONNECT_WAIT
    assert tunnel._process.poll() is None and tunnel.address == LINK
    assert changes == [(LINK, "")] and runs.read_text() == "x"


def test_a_closed_quick_tunnel_is_replaced_with_a_new_link_until_the_replacements_run_out(tmp_path, quick):
    command, runs = fake_cloudflared(tmp_path, (
        "log(f'INF |  https://run-{run}-lamp.trycloudflare.com  |')\n"
        "log('INF Registered tunnel connection connIndex=0 protocol=quic')\n"
        "time.sleep(0.5)\n"
        "log('ERR the tunnel was removed')\n"
    ))
    _, changes = quick(command)
    wait_for(lambda: len(changes) == 6)
    link = "https://run-{}-lamp.trycloudflare.com".format
    assert changes == [(link(1), ""), (None, ""), (link(2), ""), (None, ""), (link(3), ""),
                       (None, "ERR the tunnel was removed")]
    assert runs.read_text() == "xxx"


@pytest.mark.parametrize("error, hint", [
    ("ERR quick tunnel provisioning failed with status 429: [10000] Tunnelstore request failed",
     "Cloudflare is limiting quick tunnel requests. Wait at least 15 minutes before trying again.\n"),
    ("failed to parse quick Tunnel ID: invalid UUID length: 0",
     "Cloudflare didn't give out a tunnel. Wait at least 15 minutes before trying again.\n"),
    ("ERR dial tcp: lookup api.trycloudflare.com: no such host", ""),
])
def test_a_quick_tunnel_that_cannot_start_asks_cloudflare_only_once(tmp_path, quick, error, hint):
    command, runs = fake_cloudflared(tmp_path, f"log({error!r})\nsys.exit(1)\n")
    tunnel, changes = quick(command)
    wait_for(lambda: changes)
    time.sleep(0.3)
    assert changes == [(None, hint + error)]
    assert runs.read_text() == "x" and tunnel.address is None


@pytest.mark.parametrize("body, reason", [
    ("time.sleep(60)\n", "Cloudflare didn't give out a link in time."),
    ("log('INF |  https://brave-tiger-lamp.trycloudflare.com  |')\nlog('ERR failed to dial to edge')\ntime.sleep(60)\n",
     "cloudflared couldn't connect to Cloudflare. A firewall may be blocking it.\nERR failed to dial to edge"),
])
def test_a_tunnel_that_never_connects_is_closed(tmp_path, quick, monkeypatch, body, reason):
    monkeypatch.setattr(web_tunnels.QuickTunnel, "CONNECT_WAIT", 1.0)
    command, _ = fake_cloudflared(tmp_path, body)
    tunnel, changes = quick(command, lambda host: pytest.fail("checked before it connected"))
    wait_for(lambda: changes)
    assert changes == [(None, reason)] and tunnel._process is None


def test_quick_tunnel_that_cannot_launch_reports_why(tmp_path, quick):
    _, changes = quick([str(tmp_path / "missing-cloudflared.exe")])
    wait_for(lambda: changes)
    assert changes[0][0] is None and changes[0][1]


@pytest.mark.parametrize("sent, complete", [(b"program", True), (b"prog", False)])
def test_cloudflared_download_keeps_only_a_complete_file(tmp_path, monkeypatch, sent, complete):
    import requests

    class Response:
        headers = {"content-length": "7"}
        __enter__ = lambda self: self
        __exit__ = lambda self, *error: None
        raise_for_status = lambda self: None
        iter_content = lambda self, chunk_size: [sent]

    monkeypatch.setattr(requests, "get", lambda *args, **kwargs: Response())
    monkeypatch.setattr(web_tunnels, "_program_dir", lambda: str(tmp_path))
    monkeypatch.setattr(web_tunnels, "CLOUDFLARED_CMD", None)
    if complete:
        web_tunnels.download_cloudflared()
        assert [file.name for file in tmp_path.iterdir()] == ["cloudflared.exe"]
    else:
        with pytest.raises(OSError, match="stopped early"):
            web_tunnels.download_cloudflared()
        assert not list(tmp_path.iterdir())
    assert web_tunnels.cloudflared_available() is complete


class FakeQuickTunnel:
    made = []

    def __init__(self, port, on_change, command=None):
        self.port, self.on_change = port, on_change
        self.address, self.failed, self.stopped, self.confirmed = None, "", False, None
        self.status = "Requesting a public address from Cloudflare."
        FakeQuickTunnel.made.append(self)

    def start(self):
        pass

    def stop(self):
        self.stopped = True

    def change(self, address=None, failed=""):
        self.address, self.failed = address, failed
        self.on_change(self)


@pytest.fixture
def online_server(monkeypatch):
    """Start the server as if open to the network (it only listens on this PC) with a fake quick tunnel."""
    if not web_server.FLASK_AVAILABLE:
        pytest.skip("Web server dependencies are unavailable")
    real_listener = web_server._WebListener

    def listener(host, port, app):
        made = real_listener("127.0.0.1", port, app)
        made.host = host
        return made

    def unexpected_tunnel(*args):
        pytest.fail("A named tunnel started instead of the quick one")

    FakeQuickTunnel.made = []
    monkeypatch.setattr(web_server, "_WebListener", listener)
    monkeypatch.setattr(web_server.web_tunnels, "QuickTunnel", FakeQuickTunnel)
    monkeypatch.setattr(web_server.web_tunnels, "start_cloudflared", unexpected_tunnel)
    monkeypatch.setattr(web_server.web_tunnels, "start_ngrok", unexpected_tunnel)
    monkeypatch.setattr(web_server, "_app", None)
    monkeypatch.setattr(web_server, "_socketio", None)
    monkeypatch.setattr(web_server, "_host_sids", set())
    monkeypatch.setattr(web_server, "_playback_watchers", set())
    monkeypatch.setattr(web_server, "_host_password", "test-host")
    try:
        yield web_server
    finally:
        web_server.stop()


def test_a_quick_tunnel_replaces_the_configured_one_and_hosts_get_its_link(online_server):
    assert online_server.start(port=0, quick_tunnel=True, cloudflare_token="token",
                               cloudflare_url="https://guess.example", ngrok_domain="me.ngrok-free.app")
    (tunnel,) = FakeQuickTunnel.made
    assert tunnel.port == online_server._server_listener.port
    assert online_server.running_mode() == "quick"
    assert online_server.quick_tunnel_status() == tunnel.status and online_server.quick_tunnel_confirmed() is None
    assert online_server.get_url() == ""   # no address yet

    host = online_server._socketio.test_client(online_server._app)
    host.emit("claim_host", {"password": "test-host"})
    granted = next(event for event in host.get_received() if event["name"] == "host_granted")
    assert granted["args"][0]["player_link"] == ""
    player = online_server._socketio.test_client(online_server._app)
    player.get_received()

    tunnel.change("https://brave-tiger-lamp.trycloudflare.com")
    assert online_server.get_url() == "https://brave-tiger-lamp.trycloudflare.com"
    assert [event["args"][0] for event in host.get_received() if event["name"] == "player_link"] == [
        {"url": "https://brave-tiger-lamp.trycloudflare.com"}]
    assert not [event for event in player.get_received() if event["name"] == "player_link"]

    tunnel.change()                         # it closed; a new one is on the way
    assert online_server.get_url() == ""
    tunnel.change(failed="ERR no such host")
    port = online_server._server_listener.port
    assert online_server.quick_tunnel_failure() == "ERR no such host"
    assert online_server.get_url().startswith("http://") and online_server.get_url().endswith(f":{port}")

    online_server.stop()
    assert tunnel.stopped
    tunnel.change("https://late-tiger-lamp.trycloudflare.com")     # the stopped server's tunnel
    assert online_server.public_url is None
    assert online_server.running_mode() == "" and online_server.quick_tunnel_failure() == ""


def test_without_a_tunnel_players_on_this_network_get_its_address(online_server):
    assert online_server.start(port=0)
    assert not FakeQuickTunnel.made
    assert online_server.get_url().endswith(f":{online_server._server_listener.port}")


@pytest.mark.parametrize("programs, token, ngrok, expected", [
    (True, "token", "me.ngrok-free.app", {"cloudflare_token": "token", "cloudflare_url": "https://guess.example"}),
    (True, "", "me.ngrok-free.app", {"ngrok_domain": "me.ngrok-free.app"}),
    (True, "", "", {}),
    (False, "token", "me.ngrok-free.app", {}),
])
def test_autostart_only_uses_the_hosts_own_tunnel(monkeypatch, programs, token, ngrok, expected):
    started = []
    monkeypatch.setattr(web_server, "ngrok_available", lambda: programs)
    monkeypatch.setattr(web_server, "cloudflared_available", lambda: programs)
    monkeypatch.setattr(web_server, "start", lambda **options: started.append(options))
    monkeypatch.setattr(state.config, "WEB_SERVER_ENABLED", True)
    monkeypatch.setattr(state.config, "CLOUDFLARE_TUNNEL_TOKEN", token)
    monkeypatch.setattr(state.config, "CLOUDFLARE_PUBLIC_URL", "https://guess.example")
    monkeypatch.setattr(state.config, "NGROK_DOMAIN", ngrok)
    answers._start_web_server()
    assert started == ([expected] if expected else [])


def test_quick_link_offers_the_download_first_and_then_starts(monkeypatch):
    offers, started = [], []
    monkeypatch.setattr(web_server, "is_running", lambda: False)
    monkeypatch.setattr(web_server, "cloudflared_available", lambda: False)
    monkeypatch.setattr(web_server, "start", lambda **options: started.append(options) or True)
    monkeypatch.setattr(answers, "_offer_cloudflared_download", offers.append)
    monkeypatch.setattr(answers, "_schedule_web_poll", lambda: None)
    monkeypatch.setattr(answers, "show_player_link", lambda: started.append("window"))
    monkeypatch.setattr(answers, "_ask_host_password", lambda: started.append("password"))
    monkeypatch.setattr(state.config, "HOST_PASSWORD", "")
    answers.toggle_web_server("quick")
    assert len(offers) == 1 and started == []
    monkeypatch.setattr(web_server, "cloudflared_available", lambda: True)
    offers[0]()                             # the download finished
    assert started == ["password", {"quick_tunnel": True}, "window"]


def test_player_link_window_follows_the_quick_tunnel_even_if_the_scoreboard_errors(monkeypatch):
    popup, labels = [], []
    tunnel = SimpleNamespace(link="", failure="", status="Connected to Cloudflare.", confirmed=None)
    monkeypatch.setattr(answers, "web_server", SimpleNamespace(
        is_running=lambda: True, running_mode=lambda: "quick", get_url=lambda: tunnel.link,
        quick_tunnel_failure=lambda: tunnel.failure, quick_tunnel_status=lambda: tunnel.status,
        quick_tunnel_confirmed=lambda: tunnel.confirmed,
    ))
    monkeypatch.setattr(answers, "_player_link_seen", ("", ""))
    monkeypatch.setattr(answers, "_player_link_label", SimpleNamespace(configure=lambda *, text: labels.append(text)))
    monkeypatch.setattr(answers, "_show_player_link", lambda message, url: popup.append((message, url)))
    resent = []
    monkeypatch.setattr(scoreboard_control, "resend_rules", lambda: resent.append(tunnel.link))
    answers._check_player_link()
    assert labels == [tunnel.status] and popup == [] and resent == []

    tunnel.link = LINK
    answers._check_player_link()
    assert "share it now" in popup[0][0]
    for confirmed, text in ((True, "and it works"), (False, "couldn't check")):
        tunnel.confirmed = confirmed
        answers._check_player_link()
        assert text in labels[-1]
    monkeypatch.setattr(answers, "_player_link_label", None)    # a closed window stays closed
    answers._check_player_link()
    assert [link for _, link in popup] == resent == [LINK]

    def scoreboard_error():
        raise OSError("scoreboard unavailable")

    monkeypatch.setattr(scoreboard_control, "resend_rules", scoreboard_error)
    tunnel.link, tunnel.failure = "http://192.0.2.1:8080", "Cloudflare didn't give out a tunnel."
    with pytest.raises(OSError, match="scoreboard unavailable"):
        answers._check_player_link()
    assert tunnel.failure in popup[1][0] and popup[1][1] == tunnel.link


def test_rules_are_resent_with_the_same_round_and_the_link_once_it_is_known(monkeypatch):
    sent = []
    server = SimpleNamespace(url="", set_rules_text=lambda header, rules: None, is_running=lambda: True)
    server.get_url = lambda: server.url
    monkeypatch.setattr(scoreboard_control, "send_command", sent.append)
    monkeypatch.setattr(scoreboard_control, "_last_rules", None)
    rules = {"global_title": ["Title"], "standard": ["Standard rules"], "lightning_anime": ["Anime round rules"],
             "server_footer": ["Join at [URL]"]}

    scoreboard_control.resend_rules()
    assert sent == []
    scoreboard_control.set_rules(rules, "anime", server)
    assert "Anime round rules" in sent[-1] and "Join at" not in sent[-1]
    server.url = "https://brave-tiger-lamp.trycloudflare.com"
    scoreboard_control.resend_rules()
    assert "Anime round rules" in sent[-1]
    assert sent[-1].endswith("Join at\nbrave-tiger-lamp\n.trycloudflare.com")


QUICK = "performance-documentation-specifically-understanding.trycloudflare.com"


@pytest.mark.parametrize("line, url, expected", [
    ("# PLAY: **[URL]**", "guess.example", "# PLAY: **guess.example**"),
    ("# PLAY: **[URL]**", "192.168.1.20:8080", "# PLAY: **192.168.1.20:8080**"),
    ("# PLAY: **[URL]**", QUICK,
     "# PLAY:\n**performance-documentation**\n**-specifically-understanding**\n**.trycloudflare.com**"),
    ("Join at [URL]", "brave-tiger-lamp-window.trycloudflare.com", "Join at\nbrave-tiger-lamp-window\n.trycloudflare.com"),
    ("> **Join: [URL] now**", "brave-tiger-lamp-window.trycloudflare.com",
     "> **Join:**\n> **brave-tiger-lamp-window**\n> **.trycloudflare.com**\n> **now**"),
    ("## __[URL]__", "brave-tiger-lamp-window.trycloudflare.com", "__brave-tiger-lamp-window__\n__.trycloudflare.com__"),
    ("Buzz in online", QUICK, "Buzz in online"),
])
def test_a_long_link_is_split_so_it_does_not_widen_the_scoreboard(line, url, expected):
    assert scoreboard_control._with_link(line, url) == expected
