import sys
import tkinter as tk
from types import SimpleNamespace

import pytest
from pynput import keyboard

from core.game_state import state
from _app_scripts.toggles import shortcut_dispatch, shortcut_editor
from _app_scripts.ui import menu_builder


@pytest.fixture
def shortcuts(monkeypatch):
    calls = []
    registry = {"toggles": [{"id": "mute", "label": "Mute", "shortcut": True,
                             "command": lambda: calls.append("mute")}]}
    monkeypatch.setattr(menu_builder.menu_registry, "get_menu_registry", lambda: registry)
    monkeypatch.setattr(state.shortcuts, "config", {})
    monkeypatch.setattr(state.shortcuts, "dispatch", {})
    monkeypatch.setattr(state.controls, "disable_shortcuts", False)
    monkeypatch.setattr(state.lists, "list_loaded", None)
    monkeypatch.setattr(state.lists, "list_index", 0)
    monkeypatch.setattr(state.metadata, "playlist", {})
    monkeypatch.setattr(state.widgets, "root", SimpleNamespace(
        after=lambda delay, fn: fn(), focus_get=lambda: None,
    ))
    monkeypatch.setattr(state.widgets, "player", SimpleNamespace(get_length=lambda: 10500))
    monkeypatch.setattr(shortcut_dispatch.popout_window, "popout_searching", False)
    monkeypatch.setattr(shortcut_dispatch.modal_guard, "modal_dialog_open", False)
    monkeypatch.setattr(shortcut_dispatch.transport, "seek_to", lambda ms: calls.append(ms))
    menu_builder.rebuild_shortcut_dispatch()
    return calls


def test_save_uses_one_dispatch_path_with_main_window_focused(shortcuts, monkeypatch):
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("Tk display is unavailable")
    try:
        root.geometry("1x1+10000+10000")
        monkeypatch.setattr(state.widgets, "root", root)
        monkeypatch.setattr(shortcut_editor.config_io, "save_config", lambda: None)
        shortcut_editor.open_shortcut_editor()
        root.update()
        editor = next(child for child in root.winfo_children() if isinstance(child, tk.Toplevel))

        def widgets(parent):
            for child in parent.winfo_children():
                yield child
                yield from widgets(child)

        save = next(widget for widget in widgets(editor)
                    if isinstance(widget, tk.Button) and widget["text"] == "Save")
        save.invoke()
        root.focus_force()
        root.update()
        root.event_generate("<KeyPress-m>")
        shortcut_dispatch.on_release(keyboard.KeyCode.from_char("m"))
        root.update()
        assert shortcuts == ["mute"]

        key_label = next(widget for widget in widgets(editor)
                         if isinstance(widget, tk.Label) and widget["text"] == "m")
        key_label.event_generate("<Button-1>")
        editor.event_generate("<KeyPress-5>")
        shortcut_dispatch.on_release(keyboard.KeyCode.from_char("5"))
        root.update()
        assert shortcuts == ["mute"]  # Capturing a digit does not seek.
        save.invoke()
        assert state.shortcuts.config == {"mute": "5"}

        root.focus_force()
        root.update()
        root.event_generate("<ButtonPress-5>")
        root.event_generate("<KeyPress-5>")
        shortcut_dispatch.on_release(keyboard.KeyCode.from_char("5"))
        root.update()
        assert shortcuts == ["mute", "mute"]
    finally:
        root.destroy()


@pytest.mark.parametrize("key", [
    keyboard.KeyCode.from_char("5"),
    pytest.param(keyboard.KeyCode.from_vk(0x65),
                 marks=pytest.mark.skipif(sys.platform != "win32", reason="Windows numpad VK")),
])
def test_digit_binding_takes_precedence_over_seek_and_list_selection(shortcuts, monkeypatch, key):
    shortcut_dispatch.on_release(key)
    assert shortcuts == [5250]

    monkeypatch.setattr(state.lists, "list_loaded", "themes")
    monkeypatch.setattr(shortcut_dispatch.lists, "list_select", lambda: shortcuts.append(state.lists.list_index))
    shortcut_dispatch.on_release(key)
    assert shortcuts == [5250, 4]

    state.shortcuts.config["mute"] = "5"
    menu_builder.rebuild_shortcut_dispatch()
    shortcut_dispatch.on_release(key)
    assert shortcuts == [5250, 4, "mute"]


def test_disabled_shortcuts_only_allow_the_enable_key(shortcuts, monkeypatch):
    monkeypatch.setattr(state.controls, "disable_shortcuts", True)
    state.shortcuts.config["enable_shortcuts"] = "5"

    shortcut_dispatch.on_release(keyboard.KeyCode.from_char("m"))
    assert not shortcuts
    assert state.controls.disable_shortcuts

    shortcut_dispatch.on_release(keyboard.KeyCode.from_char("5"))
    assert not state.controls.disable_shortcuts
    assert not shortcuts  # The enable key does not also seek.


def test_saved_return_override_takes_precedence_over_list_selection(shortcuts, monkeypatch):
    monkeypatch.setattr(shortcut_dispatch.lists, "list_select", lambda: shortcuts.append("select"))
    state.shortcuts.config["mute"] = "Return"
    menu_builder.rebuild_shortcut_dispatch()

    shortcut_dispatch.on_release(keyboard.Key.enter)

    assert shortcuts == ["mute"]
