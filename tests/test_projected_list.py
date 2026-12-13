"""The host page shows the list it's browsing on the main screen: rows from the PC's data, scrolling and hovering,
and the other popups."""

from types import SimpleNamespace

import pytest
from PIL import ImageFont

from core.game_state import state
from _app_scripts.playback import coming_up_ui, osd_text, projected_list as pl
from _app_scripts.queue_round import fixed_lightning_actions  # noqa: F401  (the fixed-round state it reads)


class Root:
    """Tk's after/after_cancel, run by hand."""

    def __init__(self):
        self.jobs, self.next = {}, 0

    def after(self, _ms, fn, *args):
        self.next += 1
        self.jobs[self.next] = (fn, args)
        return self.next

    def after_cancel(self, job):
        self.jobs.pop(job, None)

    def run(self, rounds=1):
        for _ in range(rounds):
            jobs, self.jobs = self.jobs, {}
            for fn, args in jobs.values():
                fn(*args)


class Player:
    """python-mpv's overlay bookkeeping and commands, recorded."""

    def __init__(self):
        self.overlay_ids, self.overlays, self.added, self.removed = {0, 1}, {}, [], []

    def overlay_add(self, overlay_id, x, y, source, offset, fmt, width, height, stride):
        assert source.startswith("&") and fmt == "bgra" and stride == width * 4
        self.added.append((overlay_id, (x, y), (width, height)))

    def remove_overlay(self, overlay_id):
        self.removed.append(overlay_id)
        self.overlay_ids.discard(overlay_id)
        del self.overlays[overlay_id]


@pytest.fixture
def tv(monkeypatch):
    root, player = Root(), Player()
    monkeypatch.setattr(state.widgets, "root", root)
    monkeypatch.setattr(state.widgets, "player", SimpleNamespace(_p=player))
    monkeypatch.setattr(state.colors, "OVERLAY_BACKGROUND_COLOR", "black")
    monkeypatch.setattr(state.colors, "OVERLAY_TEXT_COLOR", "white")
    monkeypatch.setattr(osd_text, "get_osd_size", lambda: (1920, 1080))
    hosts = {"host"}
    from _app_scripts.file.web_server import web_server
    monkeypatch.setattr(web_server, "host_connected", lambda sid: sid in hosts)
    told = []
    monkeypatch.setattr(web_server, "push_projected_rows", lambda sid, rows: told.append((sid, rows)))
    calls = []
    monkeypatch.setattr(coming_up_ui, "step_aside", lambda: calls.append("aside"))
    monkeypatch.setattr(coming_up_ui, "come_back", lambda: calls.append("back"))
    monkeypatch.setattr(pl, "_above_info_popup", lambda _size: None)
    yield SimpleNamespace(root=root, player=player, hosts=hosts, calls=calls, told=told)
    pl.hide()


def lightning_keys():
    from _app_scripts.queue_round.lightning_rounds import lightning_settings
    return list(lightning_settings.light_modes)


def test_every_kind_of_list_becomes_rows_from_the_pcs_own_data(monkeypatch):
    from _app_scripts.queue_round import party  # noqa: F401  (registers the party games)
    party_rows = pl.rows_for("party", ["fan_art", "nope", "safe_bet"])
    assert [row.title for row in party_rows] == ["Fan Art", "Safe Bet"]
    assert party_rows[0].art == ("banners", ("banners/fan_art_round.webp",))
    assert "draws an anime" in party_rows[0].details[0] and "PT" not in party_rows[0].details[0]

    monkeypatch.setattr(state.playback, "fl_rounds_list", [
        {"name": "Frames", "total_duration": 400, "data": {
            "creator": "Sam", "description": "Four frames each.", "date_created": "2026-11-13 16:21:24",
            "date_modified": "2026-11-15 00:56:39",
            "rounds": [{"type": "frame"}, {"type": "frame"}, {"type": "title"}]}}])
    monkeypatch.setattr(state.lightning, "fixed_lightning_queue", {"name": "Frames"})
    (fixed,) = pl.rows_for("fixed", [0, 7, "x"])
    assert fixed.details == ("3 rounds · 6:40 · by Sam · 2026-11-15", "Four frames each.")
    assert fixed.art == ("banners", ("banners/frame_lightning_round.webp", "banners/title_lightning_round.webp"))
    assert fixed.chip == "QUEUED"

    monkeypatch.setattr(state.metadata, "youtube_metadata", {
        "videos": {"abcdefghijk": {"custom_title": "Sakuga Showdown", "start": "7", "end": "127", "upload_date": "20241009",
                                   "channel_id": "c", "url": "abcdefghijk"}},
        "channels": {"c": {"name": "Quiz Channel"}}})
    monkeypatch.setattr(state.playback, "youtube_queue", None)
    (video,) = pl.rows_for("youtube", ["abcdefghijk", "missing"])
    assert (video.title, video.details) == ("Sakuga Showdown", ("2:00 · Quiz Channel · 2024-10-09",))
    assert video.art == ("url", "https://i.ytimg.com/vi/abcdefghijk/mqdefault.jpg") and video.chip is None

    rows = pl.rows_for("lightning", ["regular", "c. name", "ost"])
    assert [row.title for row in rows] == ["Regular", "Character Name", "OST"]
    assert rows[1].art == ("banners", ("banners/c. name_lightning_round.webp",))


def test_dates_read_the_same_whichever_way_they_were_saved():
    assert pl._date("2026-11-15 00:56:39") == pl._date("20261115") == pl._date("2026-11-15T00:00:00") == "2026-11-15"
    assert pl._date(None) == pl._date("soon") == ""


def test_details_wrap_to_their_lines_and_end_in_an_ellipsis_when_cut():
    font = ImageFont.load_default()
    width = font.getlength("one two three")
    assert pl._wrap(("one two three four five",), font, width, 3) == ["one two three", "four five"]
    assert pl._wrap(("one two three four five six seven",), font, width, 2)[-1].endswith("…")
    assert pl._wrap(("first", "second"), font, width, 2) == ["first", "second"]
    assert pl._wrap(("first", "second"), font, width, 1) == ["first…"]


def test_the_panel_is_in_the_middle_and_ends_above_the_info_popup():
    rows = pl.rows_for("lightning", lightning_keys())
    image, position = pl.render("lightning", rows, (1920, 1080), 0)
    assert image.size[0] <= 1920 * .56 and position == ((1920 - image.size[0]) // 2, round(1080 * .09))
    short, short_position = pl.render("lightning", rows, (1920, 1080), 0, bottom=800)
    assert short_position[1] + short.size[1] == 800 and short.size[0] == image.size[0]


def test_it_follows_the_hosts_scrolling_from_top_to_bottom(tv):
    keys = lightning_keys()
    assert pl.show("lightning", keys, "host", 0)
    tv.root.run()
    shape = pl.layout("lightning", 1920, 1080)
    assert pl._top == 0 and tv.player.added
    pl.scroll(1, "host")
    tv.root.run(60)
    assert pl._top == pytest.approx(pl.most_top(len(keys), shape))
    pl.scroll(.5, "someone else")         # another page can't move it
    tv.root.run(60)
    assert pl._top == pytest.approx(pl.most_top(len(keys), shape))


def test_the_host_page_hears_how_many_entries_the_screen_fits_when_that_changes(tv, monkeypatch):
    def fits(bottom=None):
        shape = pl.layout("lightning", 1920, 1080, bottom)
        return round(shape.list_h / shape.row_h, 2)

    pl.show("lightning", lightning_keys(), "host")
    tv.root.run(3)
    assert tv.told == [("host", fits())]
    monkeypatch.setattr(pl, "_above_info_popup", lambda _size: 800)     # the info popup comes up: fewer fit
    tv.root.run(3)
    assert tv.told == [("host", fits()), ("host", fits(800))] and fits(800) < fits()
    pl.show("lightning", lightning_keys()[:4], "host")      # shown again (another list): told again
    tv.root.run()
    assert tv.told[-1] == ("host", fits(800)) and len(tv.told) == 3


def test_it_sits_over_other_overlays_and_steps_the_coming_up_popup_aside_until_it_goes(tv):
    pl.show("lightning", lightning_keys(), "host")
    tv.root.run()
    overlay_id, position, size = tv.player.added[-1]
    assert overlay_id == 63 and 63 in tv.player.overlay_ids
    assert position == ((1920 - size[0]) // 2, round(1080 * .09))
    assert tv.calls == ["aside"]
    pl.show("lightning", lightning_keys()[:3], "host")      # the same list again: nothing to step aside from
    pl.hide("someone else")
    assert pl.visible() and tv.calls == ["aside"]
    pl.hide("host")
    assert not pl.visible() and tv.player.removed == [63] and tv.calls == ["aside", "back"]


def test_it_goes_when_the_host_page_does(tv):
    pl.show("lightning", lightning_keys(), "host")
    tv.root.run()
    tv.hosts.clear()
    tv.root.run()
    assert not pl.visible() and tv.calls == ["aside", "back"]


def test_a_tapped_fixed_round_is_marked_and_the_marks_follow_the_queue(tv, monkeypatch):
    rounds = [{"name": f"Round {i}", "total_duration": 60, "data": {"rounds": [{"type": "regular"}]}}
              for i in range(3)]
    monkeypatch.setattr(state.playback, "fl_rounds_list", rounds)
    monkeypatch.setattr(state.lightning, "fixed_lightning_queue", None)
    pl.show("fixed", [0, 1, 2], "host")
    tv.root.run()
    pl.point(1, "host")
    assert pl._pointed == 1
    monkeypatch.setattr(state.lightning, "fixed_lightning_queue", {"name": "Round 2"})
    tv.root.run(pl.REFRESH_TICKS)
    assert [row.chip for row in pl._rows] == [None, None, "QUEUED"]


def test_the_coming_up_popup_measures_itself_but_waits_while_a_list_is_on_the_tv(monkeypatch):
    commands = []
    monkeypatch.setattr(state.widgets, "player", SimpleNamespace(_p=SimpleNamespace()))
    monkeypatch.setattr(coming_up_ui.osd_text, "osd_command", lambda *args: commands.append(args))
    monkeypatch.setattr(pl, "visible", lambda: True)
    coming_up_ui._render_coming_up_frame("Fan Art", "Draw an anime.", None, 10, 1920, 1080, 1.0)
    assert coming_up_ui._coming_up_osd_box_h > 0
    assert all(command[2] == "none" for command in commands)

    monkeypatch.setattr(pl, "visible", lambda: False)
    monkeypatch.setattr(coming_up_ui, "_coming_up_osd_visible", True)
    monkeypatch.setattr(coming_up_ui, "_coming_up_get_osd_dims", lambda: (1920, 1080))
    commands.clear()
    coming_up_ui.come_back()
    assert any(command[2] == "ass-events" for command in commands)


def test_hovering_marks_an_entry_and_scrolls_only_as_far_as_it_takes_to_show_it(tv):
    keys = lightning_keys()
    pl.show("lightning", keys, "host", 0)        # the host's list fits on their page, so it never scrolls there
    tv.root.run()
    shape = pl.layout("lightning", 1920, 1080)
    visible = shape.list_h / shape.row_h
    pl.hover(keys[2], "host")                    # already in view: nothing moves
    tv.root.run(60)
    assert pl._top == 0 and pl._focus() == keys[2]
    last = len(keys) - 1
    pl.hover(keys[last], "host")                 # the bottom one: the screen scrolls down to it
    tv.root.run(60)
    assert pl._top == pytest.approx(pl.most_top(len(keys), shape))
    middle = last - int(visible) + 2             # well in view from there: it stays put
    pl.hover(keys[middle], "host")
    tv.root.run(60)
    assert pl._top == pytest.approx(pl.most_top(len(keys), shape))
    pl.hover(keys[0], "host")                    # back to the top, just far enough
    tv.root.run(60)
    assert pl._top == 0
    pl.hover(keys[last], "host")
    tv.root.run(60)
    pl.hover(None, "host")                       # the mouse leaves the list: the screen stays where it is
    tv.root.run(60)
    assert pl._focus() is None and pl._top == pytest.approx(pl.most_top(len(keys), shape))
    pl.scroll(0, "host")                         # scrolling the host's list takes over again
    tv.root.run(60)
    assert pl._top == 0


def test_keeping_a_row_in_view_leaves_room_for_the_faded_edges():
    shape = pl.layout("lightning", 1920, 1080)
    visible = shape.list_h / shape.row_h
    assert pl.keep_in_view(0, 10, shape, 22) == pytest.approx(11 + pl.FOCUS_MARGIN - visible)
    assert pl.keep_in_view(15, 10, shape, 22) == pytest.approx(10 - pl.FOCUS_MARGIN)
    assert pl.keep_in_view(5, 0, shape, 22) == 0 and pl.keep_in_view(0, 21, shape, 22) == pl.most_top(22, shape)


def test_show_queue_on_screen_is_a_toggle_in_the_queue_menu(monkeypatch):
    from _app_scripts.bonus import answers
    from _app_scripts.ui import menu_registry
    pushes = []
    monkeypatch.setattr(answers, "_push_web_toggles", lambda: pushes.append(state.controls.show_queue_on_screen))
    monkeypatch.setattr(state.controls, "show_queue_on_screen", False)
    (item,) = [entry for entry in menu_registry.get_menu_registry()["queue"]
               if isinstance(entry, dict) and entry.get("id") == "show_queue_on_screen"]
    assert item["label"] == "Show Queue On Screen" and item["toggle"]() is False
    item["command"]()
    assert item["toggle"]() is True and pushes == [True]       # the host page hears at once
    item["command"]()
    assert item["toggle"]() is False and pushes == [True, False]
