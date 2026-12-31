"""Finding your way around the Help & Tutorial window."""

import importlib
import re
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
        self.entry = next(w for w in _walk(self.win) if isinstance(w, tk.Entry))
        self.win.update()

    def button(self, name):
        return next(b for b in self.buttons if b.cget("text").strip().endswith(name))

    def click(self, name):
        self.button(name).invoke()
        self.win.update()

    def next(self):
        next(b for b in self.buttons if "Next Page" in b.cget("text")).invoke()
        self.win.update()

    def search(self, query):
        self.entry.delete(0, tk.END)
        self.entry.insert(0, query)
        self.win.update()

    def press(self, key):
        self.entry.focus_force()
        self.entry.event_generate(key)
        self.win.update()

    @property
    def results(self):
        """The titles a search shows, in order."""
        rows = [w for w in _walk(self.win) if isinstance(w, tk.Frame) and w.cget("cursor") == "hand2"]
        return [row.winfo_children()[0].cget("text") for row in rows if row.winfo_ismapped()]

    def highlighted(self):
        ranges = self.text.tag_ranges("found")
        return [self.text.get(a, b) for a, b in zip(ranges[::2], ranges[1::2])]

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


def test_a_search_lists_pages_instead_of_the_menus_and_clearing_it_brings_them_back(window):
    window.search("fan art")
    assert window.results[0] == "Fan Art"
    assert not window.shows("First Steps")
    window.press("<Return>")
    assert window.heading.startswith("Fan Art")
    assert {word.lower() for word in window.highlighted()} == {"fan", "art"}
    window.press("<Escape>")
    assert window.results == [] and window.highlighted() == []
    assert window.heading.startswith("Fan Art")
    assert window.selected.winfo_ismapped() and window.in_view(window.selected)


def test_the_arrow_keys_go_through_the_results(window):
    window.search("scoreboard")
    first, second = window.results[:2]
    window.press("<Down>")
    assert window.heading.startswith(first)
    window.press("<Down>")
    opened = window.heading
    assert not opened.startswith(first)
    window.press("<Up>")
    assert window.heading.startswith(first)


def test_a_search_with_nothing_to_find_leaves_the_page_alone(window):
    before = window.heading
    window.search("zzzz")
    window.press("<Return>")
    assert window.results == [] and window.heading == before


def test_a_broad_search_shows_the_best_pages_and_says_there_are_more(window):
    window.search("the")
    assert len(window.results) == tutorial._MOST_RESULTS
    labels = [w.cget("text") for w in _walk(window.win) if isinstance(w, tk.Label)]
    assert any(re.fullmatch(rf"Best {tutorial._MOST_RESULTS} of \d+ pages", text) for text in labels)


def _pages(nodes, path=()):
    for node in nodes:
        yield node["title"], path, node["content"]
        yield from _pages(node.get("subs", []), (*path, node["title"]))


PAGES = list(_pages(tutorial.TUTORIAL_CONTENT))


def _found(query):
    return [PAGES[index][0].replace(" [🛠]", "") for index in tutorial.search_pages(PAGES, query)]


def test_titles_come_before_mentions_and_every_word_has_to_be_there():
    assert _found("BINGO")[0] == "Bingo"
    assert _found("host password")          # only ever in a page's text
    assert set(_found("host password")) <= set(_found("password"))
    assert _found("a") == [] and _found("   ") == []


def test_the_unfinished_mark_is_not_something_to_find():
    assert not any("[WORK IN PROGRESS]" in str(PAGES[index][2]) and "progress" not in tutorial._page_text(PAGES[index][2])
                   for index in tutorial.search_pages(PAGES, "progress"))


GAME_FILES = {"Higher or Lower": "higher_lower", "Who'd Win?": "whod_win"}


def _party_games():
    for title, path, content in PAGES:
        if path and path[-1].startswith("Party Games"):
            players = re.search(r"Players: (\d+)(?: to (\d+))?", str(content))
            if players:
                yield title.replace(" [🛠]", "").replace(" (retired)", ""), players


@pytest.mark.parametrize("title, players", [pytest.param(*game, id=game[0]) for game in _party_games()])
def test_the_player_counts_are_the_games_own(title, players):
    name = GAME_FILES.get(title, title.lower().replace(" ", "_"))
    game = importlib.import_module(f"_app_scripts.queue_round.{name}_game")
    assert int(players[1]) == game.MIN_PLAYERS
    most = getattr(game, "MAX_PLAYERS", None)
    assert (int(players[2]) if players[2] else None) == most
