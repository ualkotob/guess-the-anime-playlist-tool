"""Finding your way around the Help & Tutorial window."""

import tkinter as tk

import pytest

from _app_scripts.file import tutorial


def _walk(widget):
    yield widget
    for child in widget.winfo_children():
        yield from _walk(child)


class Window:
    def __init__(self, root):
        tutorial.show_tutorial_popup(
            root, bg_color="#1e1e1e", hl_color="#3a6ea5", root_font=tutorial.ROOT_FONT,
            get_window_pos=lambda *a, **k: None, is_shown=True, on_close=lambda show: None)
        self.win = tutorial._tutorial_window
        self.buttons = [w for w in _walk(self.win) if isinstance(w, tk.Button)]
        self.text = next(w for w in _walk(self.win) if isinstance(w, tk.Text))
        self.win.update()

    def button(self, name):
        return next(b for b in self.buttons if b.cget("text").strip().endswith(name))

    def click(self, name):
        self.button(name).invoke()
        self.win.update()

    def next(self):
        next(b for b in self.buttons if "Next Page" in b.cget("text")).invoke()
        self.win.update()

    def shows(self, name):
        return bool(self.button(name).winfo_ismapped())

    def in_view(self, button):
        canvas = button
        while not isinstance(canvas, tk.Canvas):
            canvas = canvas.master
        top = button.winfo_rooty() - canvas.winfo_rooty()
        return top >= 0 and top + button.winfo_height() <= canvas.winfo_height()

    @property
    def selected(self):
        return next(b for b in self.buttons if b.cget("bg") == "#3a6ea5")

    @property
    def heading(self):
        return self.text.get("1.0", "1.end")


@pytest.fixture
def window():
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk display unavailable: {exc}")
    try:
        yield Window(root)
    finally:
        root.destroy()
        tutorial._tutorial_window = None


def test_it_opens_with_first_steps_in_sight_and_one_page_away(window):
    assert window.heading.startswith("Welcome")
    assert window.shows("First Steps")
    assert not window.shows("Fetching Metadata")
    window.next()
    assert window.heading == "First Steps"


def test_next_carries_on_from_the_page_you_clicked(window):
    window.click("Metadata & Import")
    assert window.shows("Fetching Metadata")
    window.next()
    assert window.selected is window.button("Fetching Metadata")


def test_clicking_the_open_page_folds_it_but_coming_back_to_it_does_not(window):
    window.click("First Steps")
    window.click("Welcome & Start")
    assert window.shows("First Steps")
    window.click("Welcome & Start")
    assert not window.shows("First Steps")
    window.click("Welcome & Start")
    assert window.shows("First Steps")


def test_the_page_you_are_on_is_always_visible_in_the_sidebar(window):
    seen = 0
    while True:
        assert window.selected.winfo_ismapped() and window.in_view(window.selected)
        before = window.selected
        window.next()
        if window.selected is before:
            break
        seen += 1
    assert seen > 20
