"""Setting the host password when a web server starts, and opening the host page."""

import tkinter as tk

import pytest

from _app_scripts.bonus import answers
from _app_scripts.data import config_io
from _app_scripts.file import modal_guard
from _app_scripts.file.web_server import web_server
from _app_scripts.ui import windowing
from core.game_state import state


def _walk(widget):
    yield widget
    for child in widget.winfo_children():
        yield from _walk(child)


@pytest.fixture
def dialog(monkeypatch):
    """Runs the dialog, passing its window to use(); returns what was saved."""
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk display unavailable: {exc}")
    root.withdraw()
    saved = []
    monkeypatch.setattr(state.widgets, "root", root)
    monkeypatch.setattr(state.config, "HOST_PASSWORD", "")
    monkeypatch.setattr(web_server, "_host_password", "")
    monkeypatch.setattr(config_io, "save_config", lambda: saved.append(state.config.HOST_PASSWORD))
    monkeypatch.setattr(windowing, "get_window_position_and_setup", lambda *args, **options: None)

    def run(use):
        def act():
            window = next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel))
            assert modal_guard.is_modal_dialog_open()       # typing doesn't set off keyboard shortcuts
            try:
                use(window, next(w for w in _walk(window) if isinstance(w, tk.Entry)),
                    {w.cget("text"): w for w in _walk(window) if isinstance(w, (tk.Button, tk.Checkbutton))})
            finally:
                if window.winfo_exists():
                    window.destroy()
        root.after(50, act)
        answers._ask_host_password()
        return saved

    yield run
    root.destroy()


def test_the_password_is_saved_and_works_straight_away(dialog):
    def use(window, entry, buttons):
        assert entry.cget("show") == "•" and buttons["Save"].cget("state") == "disabled"
        entry.insert(0, "  secret ")
        buttons["Save"].invoke()
        assert not window.winfo_exists()

    assert dialog(use) == ["secret"]
    assert web_server._host_password == "secret"


def test_it_can_be_left_for_later(dialog):
    assert dialog(lambda window, entry, buttons: (entry.insert(0, "half"), buttons["Not Now"].invoke())) == []
    assert state.config.HOST_PASSWORD == web_server._host_password == ""


@pytest.mark.parametrize("answer, opened", [("secret", ["http://localhost:8080/#host"]), ("", [])])
def test_the_host_page_asks_for_a_missing_password_first(monkeypatch, answer, opened):
    pages = []
    monkeypatch.setattr(state.config, "HOST_PASSWORD", "")
    monkeypatch.setattr(web_server, "is_running", lambda: True)
    monkeypatch.setattr(web_server, "this_pc_url", lambda: "http://localhost:8080")
    monkeypatch.setattr(answers, "_ask_host_password", lambda: setattr(state.config, "HOST_PASSWORD", answer))
    monkeypatch.setattr(answers.webbrowser, "open", lambda url: pages.append(url) or True)
    answers.open_host_page()
    assert pages == opened
