"""What someone who has just downloaded the app is told, and what's set up for them."""

import copy
from types import SimpleNamespace

import pytest

from _app_scripts.bonus import answers
from _app_scripts.data import updates_io
from _app_scripts.file.web_server import web_server
from _app_scripts.playlists import infinite, playlist
from _app_scripts.queue_round import fan_art, party_session
from _app_scripts.ui import menu_registry
from core.game_state import state


@pytest.fixture
def new_user(monkeypatch, tmp_path):
    saved = {name: copy.deepcopy(dict(getattr(state.metadata, name))) for name in ("playlist", "directory_files")}
    monkeypatch.setattr(state.metadata, "anime_metadata", {})
    state.metadata.playlist.clear()
    state.metadata.playlist.update(copy.deepcopy(playlist.BLANK_PLAYLIST))
    state.metadata.directory_files.clear()
    monkeypatch.setattr(state.controls, "starter_playlist_made", False)
    monkeypatch.setattr(state.update_timestamps, "metadata_last_updated", 0)
    monkeypatch.setattr(state.update_timestamps, "censors_last_updated", 0)
    monkeypatch.setattr(updates_io, "CENSORS_FOLDER", str(tmp_path))
    monkeypatch.setattr(updates_io.config_io, "save_config", lambda: None)
    monkeypatch.setattr(playlist, "playlist_changed", False)
    shown = []

    def box(answer):
        def show(title, message, **options):
            shown.append((title, message))
            return answer
        return show

    for module in (updates_io, playlist):
        monkeypatch.setattr(module, "messagebox", SimpleNamespace(
            askyesno=box(False), showinfo=box(None), showwarning=box(None), showerror=box(None)))
    yield SimpleNamespace(shown=shown, box=box)
    for name, value in saved.items():
        getattr(state.metadata, name).clear()
        getattr(state.metadata, name).update(value)


def test_declining_the_first_anime_data_says_how_to_get_it_and_asks_again_next_time(new_user, monkeypatch):
    monkeypatch.setattr(updates_io.requests, "head", lambda *args, **kwargs: pytest.fail("asked GitHub first"))
    updates_io.check_for_metadata_updates()
    assert [title for title, _ in new_user.shown] == ["Download Anime Data", "Anime Data Not Downloaded"]
    assert "Import Data (from GitHub)" in new_user.shown[1][1]
    assert state.update_timestamps.metadata_last_updated == 0
    monkeypatch.setattr(updates_io.messagebox, "askyesno", new_user.box(True))
    imports = []
    monkeypatch.setattr(updates_io, "import_data_from_source", lambda prompt: imports.append(prompt))
    updates_io.check_for_metadata_updates()
    assert imports == [False]


def test_declining_the_first_censors_says_how_to_get_them(new_user, monkeypatch):
    monkeypatch.setattr(updates_io, "_remote_timestamp", lambda url: 100)
    updates_io.check_for_censor_updates()
    assert [title for title, _ in new_user.shown] == ["Download Censors", "Censors Not Downloaded"]
    assert "Import Censors (Ramun's)" in new_user.shown[1][1]
    updates_io.check_for_censor_updates()
    assert len(new_user.shown) == 2         # as the message says, it doesn't ask again


def test_a_censor_update_is_still_worded_as_an_update(new_user, monkeypatch, tmp_path):
    (tmp_path / "ramuns_censors.json").write_text("{}")
    monkeypatch.setattr(updates_io, "_remote_timestamp", lambda url: 100)
    updates_io.check_for_censor_updates()
    assert [title for title, _ in new_user.shown] == ["Censor Update Available"]


@pytest.fixture
def builder(monkeypatch):
    """Runs the starter playlist's thread and root.after() calls straight away."""
    monkeypatch.setattr(playlist, "threading", SimpleNamespace(
        Thread=lambda target, **options: SimpleNamespace(start=target)))
    monkeypatch.setattr(state.widgets, "root", SimpleNamespace(after=lambda delay, call: call()))
    monkeypatch.setattr(playlist.transport, "update_playlist_name", lambda name=None: None)
    monkeypatch.setattr(playlist.cache_download, "prefetch_next_themes", lambda: None)
    monkeypatch.setattr(playlist.cache_download, "is_remote_theme_file", lambda name: False)
    monkeypatch.setattr(infinite, "get_pop_time_groups", lambda refetch=False: None)
    monkeypatch.setattr(infinite, "fill_speculative_tail", lambda: None)
    monkeypatch.setattr(infinite, "get_next_infinite_track",
                        lambda: state.metadata.playlist["playlist"].append("first.webm"))


@pytest.mark.parametrize("own_files", [False, True])
def test_the_first_anime_data_comes_with_an_infinite_playlist(new_user, builder, own_files):
    if own_files:
        state.metadata.directory_files["mine.webm"] = "mine.webm"
    playlist.ensure_starter_playlist()
    assert not state.metadata.playlist["infinite"]      # nothing to put in one yet
    state.metadata.anime_metadata["1"] = {"title": "Example"}
    playlist.ensure_starter_playlist()
    made = state.metadata.playlist
    assert made["infinite"] and made["playlist"] == ["first.webm"] and playlist.playlist_changed
    assert made["infinite_settings"]["include_non_local_files"] is not own_files
    made.clear()
    made.update(copy.deepcopy(playlist.BLANK_PLAYLIST))
    playlist.ensure_starter_playlist()
    assert not made["infinite"]             # the user emptied it on purpose


def test_an_existing_playlist_is_left_alone(new_user, builder):
    state.metadata.anime_metadata["1"] = {"title": "Example"}
    state.metadata.playlist["playlist"] = ["kept.webm"]
    playlist.ensure_starter_playlist()
    assert state.metadata.playlist["playlist"] == ["kept.webm"] and not state.metadata.playlist["infinite"]
    assert state.controls.starter_playlist_made


def test_an_infinite_playlist_without_themes_says_why(new_user, builder, monkeypatch):
    monkeypatch.setattr(playlist.messagebox, "askyesno", new_user.box(True))
    monkeypatch.setattr(playlist, "new_playlist", lambda entries: None)
    monkeypatch.setattr(infinite, "get_next_infinite_track", lambda: None)
    playlist.create_infinite_playlist(include_non_local=True)
    assert "Import Data (from GitHub)" in new_user.shown[-1][1]
    state.metadata.anime_metadata["1"] = {"title": "Example"}
    playlist.create_infinite_playlist(include_non_local=False)
    assert "Include Streaming Themes" in new_user.shown[-1][1]


def test_party_games_are_listed_without_a_server_and_offer_to_start_one(new_user, monkeypatch):
    items = [item for menu in menu_registry.get_menu_registry().values() for item in menu if isinstance(item, dict)]
    assert "condition" not in next(item for item in items if item.get("id") == "party_games")
    monkeypatch.setattr(web_server, "is_running", lambda: False)
    offers = []
    monkeypatch.setattr(answers, "offer_web_server", lambda title, then: offers.append((title, then)))
    fan_art.toggle_queue()
    assert offers == [("Fan Art", fan_art.MODE.toggle_queue)]


@pytest.mark.parametrize("starts", [True, False])
def test_the_game_is_queued_only_after_the_server_starts(monkeypatch, starts):
    calls = []
    monkeypatch.setattr(web_server, "is_running", lambda: False)
    monkeypatch.setattr(web_server, "cloudflared_available", lambda: False)
    monkeypatch.setattr(web_server, "start", lambda **options: starts)
    monkeypatch.setattr(answers, "_offer_cloudflared_download", lambda then: calls.append(then))
    monkeypatch.setattr(answers, "_schedule_web_poll", lambda: None)
    monkeypatch.setattr(answers, "show_player_link", lambda: None)
    monkeypatch.setattr(state.config, "HOST_PASSWORD", "test-host")     # so it isn't asked for
    monkeypatch.setattr(answers, "messagebox", SimpleNamespace(showerror=lambda *args: None))
    answers.toggle_web_server("quick", lambda: calls.append("queued"))
    assert len(calls) == 1                  # still downloading
    monkeypatch.setattr(web_server, "cloudflared_available", lambda: True)
    calls[0]()
    assert calls[1:] == (["queued"] if starts else [])


def test_a_game_with_nothing_to_play_says_what_to_do(new_user):
    assert "Import Data (from GitHub)" in party_session.nothing_to_play()
    state.metadata.anime_metadata["1"] = {"title": "Example"}
    assert "Create Playlist" in party_session.nothing_to_play()
    state.metadata.playlist["infinite"] = True
    assert party_session.nothing_to_play() == ""
