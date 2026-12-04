"""The host display must follow acceptance order across concurrent buzz handlers."""

from collections import deque
from concurrent.futures import ThreadPoolExecutor
import queue
import threading

import pytest

from _app_scripts.file.web_server import web_server as ws


class _FakeSocketIO:
    def __init__(self, *_args, **_kwargs):
        self.handlers = {}

    def on(self, event):
        def register(callback):
            self.handlers[event] = callback
            return callback
        return register

    def emit(self, *_args, **_kwargs):
        pass


@pytest.fixture
def buzzer(monkeypatch):
    monkeypatch.setattr(ws, "_current_question", {"buzzer_only": True})
    monkeypatch.setattr(ws, "_buzzer_open", True)
    monkeypatch.setattr(ws, "_buzzer_locked", False)
    monkeypatch.setattr(ws, "_buzzer_opened_at_ms", 0)
    monkeypatch.setattr(ws, "_buzzer_multi_buzz", False)
    monkeypatch.setattr(ws, "_buzzer_disabled_names", set())
    monkeypatch.setattr(ws, "_submitted_answers", [])
    monkeypatch.setattr(ws, "_submitted_sids", set())
    monkeypatch.setattr(ws, "_pending_selections", {})
    monkeypatch.setattr(ws, "_buzz_pending", {})
    monkeypatch.setattr(ws, "_buzz_last_press_ms", {})
    monkeypatch.setattr(ws, "_buzz_callback_queue", deque(), raising=False)
    monkeypatch.setattr(ws, "_on_buzz_callback", None)
    monkeypatch.setattr(ws, "_on_buzzer_reset_callback", None)
    monkeypatch.setattr(ws, "_answer_queue", queue.Queue())
    monkeypatch.setattr(ws, "_socketio", None)
    monkeypatch.setattr(ws, "_host_sids", set())
    monkeypatch.setattr(ws, "_broadcast_players_update", lambda: None)
    monkeypatch.setattr(ws, "_emit_peer_answers_update", lambda: None)
    return ws


@pytest.mark.skipif(not ws.FLASK_AVAILABLE, reason="Flask is unavailable")
def test_later_handler_finishing_first_keeps_display_in_server_order(monkeypatch, buzzer):
    from flask import request

    monkeypatch.setattr(buzzer, "_app", None)
    monkeypatch.setattr(buzzer, "SocketIO", _FakeSocketIO)
    monkeypatch.setattr(buzzer, "_connected_players", {"one": "Alice", "two": "Bob", "three": "Carol"})
    monkeypatch.setattr(buzzer, "_banned_names", set())
    monkeypatch.setattr(buzzer, "_shadow_kicked_ips", set())
    buzzer._build_app()
    delivered = []
    buzzer.set_buzz_callback(lambda rank, name, buzz_id: delivered.append((rank, name)))
    second_accepted = threading.Event()
    finish_second = threading.Event()

    def broadcast():
        if request.sid == "two":
            second_accepted.set()
            assert finish_second.wait(5), "Second handler was never released"

    monkeypatch.setattr(buzzer, "_broadcast_players_update", broadcast)

    def press(sid):
        with buzzer._app.test_request_context():
            request.sid = sid
            buzzer._socketio.handlers["buzz_press"]({})

    press("one")
    with ThreadPoolExecutor(max_workers=1) as workers:
        second = workers.submit(press, "two")
        try:
            assert second_accepted.wait(5), "Second buzz was never accepted"
            press("three")
        finally:
            finish_second.set()
        second.result(timeout=5)

    assert [item["name"] for item in buzzer._submitted_answers] == ["Alice", "Bob", "Carol"]
    assert delivered == [(1, "Alice"), (2, "Bob"), (3, "Carol")]


def test_concurrent_dispatch_waits_for_previous_display_notification(buzzer):
    first_started = threading.Event()
    finish_first = threading.Event()
    second_dispatch_started = threading.Event()
    delivered = []

    def notify(rank, name, buzz_id):
        if rank == 1:
            first_started.set()
            assert finish_first.wait(5), "First notification was never released"
        delivered.append((rank, name))
        # Untimed display callbacks release their buzz immediately.
        buzzer.release_buzz(name, buzz_id)

    def dispatch_second():
        second_dispatch_started.set()
        buzzer._dispatch_buzz_callbacks()

    buzzer.set_buzz_callback(notify)
    buzzer._accept_buzz("Alice", 1000)
    with ThreadPoolExecutor(max_workers=2) as workers:
        first = workers.submit(buzzer._dispatch_buzz_callbacks)
        try:
            assert first_started.wait(5), "First notification never started"
            buzzer._accept_buzz("Bob", 1100)
            second = workers.submit(dispatch_second)
            assert second_dispatch_started.wait(5), "Second dispatcher never started"
            assert delivered == []
        finally:
            finish_first.set()
        first.result(timeout=5)
        second.result(timeout=5)

    assert delivered == [(1, "Alice"), (2, "Bob")]
    assert buzzer._buzz_pending == {}


def test_reset_discards_undelivered_buzzes_before_rank_restarts(buzzer):
    delivered = []
    buzzer.set_buzz_callback(lambda *item: delivered.append(item))
    old_id = buzzer._accept_buzz("Alice", 1000)[2]
    buzzer._accept_buzz("Bob", 1100)

    buzzer.control_buzzer("reset")
    new_id = buzzer._accept_buzz("Alice", 1200)[2]
    buzzer._dispatch_buzz_callbacks()

    assert new_id != old_id
    assert delivered == [(1, "Alice", new_id)]


def test_failed_notification_does_not_block_later_buzzes(buzzer):
    delivered = []

    def notify(rank, name, buzz_id):
        if rank == 1:
            raise RuntimeError("Display unavailable")
        delivered.append((rank, name))

    buzzer.set_buzz_callback(notify)
    buzzer._accept_buzz("Alice", 1000)
    buzzer._accept_buzz("Bob", 1100)
    buzzer._dispatch_buzz_callbacks()

    assert delivered == [(2, "Bob")]
