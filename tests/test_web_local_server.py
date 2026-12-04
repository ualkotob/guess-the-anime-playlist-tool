import socket
from urllib.request import urlopen

import pytest

from _app_scripts.file.web_server import web_server
from _app_scripts.ui import menu_registry


def test_local_file_menu_available_without_tunnels(monkeypatch):
    monkeypatch.setattr(web_server, "FLASK_AVAILABLE", True)
    monkeypatch.setattr(web_server, "NGROK_AVAILABLE", False)
    monkeypatch.setattr(web_server, "CLOUDFLARED_AVAILABLE", False)
    menu = menu_registry.get_menu_registry()["file"]
    visible = {
        item["label"]()
        for item in menu
        if isinstance(item, dict) and callable(item.get("label"))
        and ("condition" not in item or item["condition"]())
    }
    assert "Start Local Server" in visible
    assert "Start Web Server" not in visible


@pytest.mark.skipif(not web_server.FLASK_AVAILABLE, reason="Web server dependencies are unavailable")
def test_local_listener_closes_and_releases_its_port(monkeypatch):
    def unexpected_tunnel(*args):
        pytest.fail("Local mode launched a tunnel")

    monkeypatch.setattr(web_server.web_tunnels, "start_cloudflared", unexpected_tunnel)
    monkeypatch.setattr(web_server.web_tunnels, "start_ngrok", unexpected_tunnel)
    monkeypatch.setattr(web_server, "_socketio", None)
    monkeypatch.setattr(web_server, "_app", None)
    try:
        assert web_server.start(
            port=0, local_only=True, ngrok_domain="test", cloudflare_token="test", cloudflare_url="test",
        )
        listener = web_server._server_listener
        port = listener.port
        assert listener.socket.getsockname() == ("127.0.0.1", port)
        assert web_server.get_url() == f"http://localhost:{port}"
        assert not web_server.start(port=port)
        with urlopen(f"http://127.0.0.1:{port}", timeout=2) as response:
            assert response.status == 200

        web_server.stop()
        assert not web_server.is_running()
        assert web_server.get_url() == ""
        with pytest.raises(OSError):
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                pass

        assert web_server.start(port=port, local_only=True)
        assert web_server.is_local_running()
    finally:
        web_server.stop()
