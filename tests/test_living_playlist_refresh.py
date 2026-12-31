"""Regression coverage for source-backed (living) playlist refreshes."""

import copy
import json
from types import SimpleNamespace

import pytest

from core.game_state import state
from _app_scripts.playlists import playlist_sources
from _app_scripts.theme import animethemes_api


class _Response:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status
        self.headers = {}

    def json(self):
        return self._payload


def _stub_playlist_pages(monkeypatch, *responses):
    """Serve GraphQL playlist responses in order through the client's transport."""
    queued = list(responses)
    monkeypatch.setattr(
        animethemes_api.requests, "post", lambda *_args, **_kwargs: queued.pop(0)
    )
    monkeypatch.setattr(animethemes_api.time, "sleep", lambda _seconds: None)


def _playlist_page(paths, total):
    return _Response(
        {
            "data": {
                "playlist": {
                    "name": "Remote Playlist",
                    "tracksCount": total,
                    **{
                        f"p{page}": {
                            "nodes": [
                                {"position": index + 1, "video": {"path": path}}
                                for index, path in enumerate(paths)
                                if index // 100 == page
                            ]
                        }
                        for page in range(animethemes_api.PLAYLIST_PAGES_PER_REQUEST)
                    },
                }
            }
        }
    )


def _track_paths(start, stop):
    return [f"2024/Spring/Show{index}-OP1.webm" for index in range(start, stop)]


@pytest.fixture(autouse=True)
def _restore_loaded_playlist():
    original = copy.deepcopy(state.metadata.playlist)
    yield
    state.metadata.playlist.clear()
    state.metadata.playlist.update(original)


def _source(source_type):
    source = {
        "type": source_type,
        "include_non_local": False,
        "auto_update": True,
    }
    if source_type == "anilist":
        source.update(user_id="viewer", only_watched=True)
    else:
        source["hashid"] = "playlist-id"
    return source


def test_loaded_refresh_preserves_current_theme_and_updates_ui(monkeypatch):
    source = _source("anilist")
    state.metadata.playlist.clear()
    state.metadata.playlist.update(
        name="Viewer's AniList",
        source=source,
        playlist=["a.webm", "current.webm", "c.webm"],
        current_index=1,
    )
    indexes = []
    notifications = []
    monkeypatch.setattr(
        playlist_sources.playlist,
        "_notify_playlist_list_updated",
        lambda: notifications.append(True),
    )
    monkeypatch.setattr(
        "_app_scripts.playback.transport.update_current_index",
        lambda index: indexes.append(index),
    )

    changed = playlist_sources._apply_loaded_playlist_refresh(
        "Viewer's AniList",
        source,
        ["new.webm", "a.webm", "current.webm", "c.webm"],
    )

    assert changed is True
    assert state.metadata.playlist["playlist"] == [
        "new.webm", "a.webm", "current.webm", "c.webm"
    ]
    assert state.metadata.playlist["current_index"] == 2
    assert indexes == [2]
    assert notifications == [True]


def test_late_refresh_does_not_change_a_different_loaded_playlist(monkeypatch):
    source = _source("anilist")
    state.metadata.playlist.clear()
    state.metadata.playlist.update(
        name="Another Playlist",
        source=source,
        playlist=["keep.webm"],
        current_index=0,
    )
    monkeypatch.setattr(
        "_app_scripts.playback.transport.update_current_index",
        lambda _index: pytest.fail("unrelated playlist was updated"),
    )

    changed = playlist_sources._apply_loaded_playlist_refresh(
        "Viewer's AniList", source, ["replacement.webm"]
    )

    assert changed is False
    assert state.metadata.playlist["playlist"] == ["keep.webm"]


@pytest.mark.parametrize("source_type", ["anilist", "animethemes"])
def test_startup_refresh_updates_disk_and_loaded_copy(
    monkeypatch, tmp_path, source_type
):
    source = _source(source_type)
    saved = {
        "name": "Living Playlist",
        "source": source,
        "playlist": ["old.webm"],
        "current_index": 0,
    }
    playlist_path = tmp_path / "Living Playlist.json"
    playlist_path.write_text(json.dumps(saved), encoding="utf-8")
    state.metadata.playlist.clear()
    # Deliberately differs from disk too: this covers a stale config snapshot
    # left by the old behavior on a previous run.
    state.metadata.playlist.update(
        name="Living Playlist",
        source=source,
        playlist=["stale-config.webm"],
        current_index=0,
    )
    monkeypatch.setattr(playlist_sources, "PLAYLISTS_FOLDER", str(tmp_path))
    monkeypatch.setattr(
        state.widgets,
        "root",
        SimpleNamespace(after=lambda _delay, callback: callback()),
    )
    monkeypatch.setattr(
        playlist_sources.playlist,
        "_notify_playlist_list_updated",
        lambda: None,
    )
    monkeypatch.setattr(
        "_app_scripts.playback.transport.update_current_index",
        lambda _index: None,
    )
    matching = ["new.webm", "kept.webm"]
    if source_type == "anilist":
        monkeypatch.setattr(
            playlist_sources,
            "get_anilist_matching_files",
            lambda *_args: matching,
        )
    else:
        monkeypatch.setattr(
            playlist_sources,
            "get_animethemes_matching_files",
            lambda *_args: (matching, "Living Playlist", len(matching)),
        )

    playlist_sources._update_living_playlists_in_background()

    assert json.loads(playlist_path.read_text(encoding="utf-8"))["playlist"] == matching
    assert state.metadata.playlist["playlist"] == matching


def test_animethemes_playlist_returns_every_track_as_a_basename(monkeypatch):
    _stub_playlist_pages(
        monkeypatch,
        _playlist_page(_track_paths(0, 130), 130),
    )

    matching, name, total = playlist_sources.get_animethemes_matching_files("hash", True)

    assert name == "Remote Playlist"
    assert total == 130
    assert matching == [f"Show{index}-OP1.webm" for index in range(130)]


def test_animethemes_playlist_filters_to_local_files_but_counts_every_track(monkeypatch):
    _stub_playlist_pages(monkeypatch, _playlist_page(_track_paths(0, 3), 3))
    monkeypatch.setattr(
        playlist_sources.playlist,
        "get_directory_files",
        lambda include_non_local=False: ["Show1-OP1.webm"],
    )

    assert playlist_sources.get_animethemes_matching_files("hash", False) == (
        ["Show1-OP1.webm"],
        "Remote Playlist",
        3,
    )


@pytest.mark.parametrize(
    "response",
    [
        _Response({"data": {"playlist": None}}),
        _Response({"errors": [{"message": "Internal server error"}]}),
        _Response({}, status=503),
    ],
)
def test_animethemes_playlist_failure_is_reported_as_no_result(monkeypatch, response):
    # A query error falls back to the cursor walk, which gets the same answer.
    _stub_playlist_pages(monkeypatch, response, response)

    assert playlist_sources.get_animethemes_matching_files("hash", True) == (None, None, None)


@pytest.mark.parametrize(
    "response",
    [
        _Response({"errors": [{"message": "Internal server error"}]}),
        _Response({}, status=503),
        _playlist_page(_track_paths(0, 100), 150),
    ],
)
def test_incomplete_animethemes_fetch_leaves_saved_and_loaded_playlists_untouched(
    monkeypatch, tmp_path, response
):
    source = _source("animethemes")
    source["include_non_local"] = True
    existing = [f"Show{index}-OP1.webm" for index in range(150)]
    saved = {
        "name": "Living Playlist",
        "source": source,
        "playlist": existing,
        "current_index": 0,
    }
    playlist_path = tmp_path / "Living Playlist.json"
    playlist_path.write_text(json.dumps(saved), encoding="utf-8")
    state.metadata.playlist.clear()
    state.metadata.playlist.update(copy.deepcopy(saved))
    monkeypatch.setattr(playlist_sources, "PLAYLISTS_FOLDER", str(tmp_path))
    monkeypatch.setattr(
        state.widgets,
        "root",
        SimpleNamespace(after=lambda _delay, callback: callback()),
    )
    _stub_playlist_pages(monkeypatch, response)

    playlist_sources._update_living_playlists_in_background()

    assert json.loads(playlist_path.read_text(encoding="utf-8"))["playlist"] == existing
    assert state.metadata.playlist["playlist"] == existing


class _DeferredThread:
    """Hold a worker until the test runs it, standing in for a real thread."""

    started = []

    def __init__(self, target, daemon):
        self.target = target
        assert daemon is True

    def start(self):
        _DeferredThread.started.append(self.target)


def _stub_playlist_prompt(monkeypatch):
    _DeferredThread.started = []
    scheduled = []
    monkeypatch.setattr(playlist_sources.simpledialog, "askstring", lambda *_args: "hash")
    monkeypatch.setattr(
        playlist_sources, "threading", SimpleNamespace(Thread=_DeferredThread)
    )
    monkeypatch.setattr(
        state.widgets,
        "root",
        SimpleNamespace(after=lambda _delay, callback: scheduled.append(callback)),
    )
    return scheduled


def test_animethemes_import_fetches_off_the_main_thread_and_returns_to_it(monkeypatch):
    scheduled = _stub_playlist_prompt(monkeypatch)
    fetched = []
    created = []

    def fetch(hashid, include_non_local):
        fetched.append((hashid, include_non_local))
        return ["a.webm"], "Remote Playlist", 2

    monkeypatch.setattr(playlist_sources, "get_animethemes_matching_files", fetch)
    monkeypatch.setattr(
        playlist_sources,
        "create_living_playlist_with_confirmation",
        lambda *args: created.append(args),
    )

    playlist_sources.generate_animethemes_playlist(include_non_local=True)

    # Nothing network-bound or dialog-bound happens before the worker runs.
    assert fetched == []
    assert len(_DeferredThread.started) == 1

    _DeferredThread.started[0]()

    assert fetched == [("hash", True)]
    assert created == []
    assert len(scheduled) == 1

    scheduled[0]()

    assert created == [
        (
            ["a.webm"],
            "Remote Playlist",
            {"type": "animethemes", "hashid": "hash", "include_non_local": True},
            2,
        )
    ]


@pytest.mark.parametrize(
    ("fetch_result", "dialog", "expected"),
    [
        ((None, None, None), "showerror", "Could not fetch playlist."),
        (([], "Remote Playlist", 3), "showwarning", "No matching video files"),
    ],
)
def test_animethemes_import_reports_unusable_results_on_the_main_thread(
    monkeypatch, fetch_result, dialog, expected
):
    scheduled = _stub_playlist_prompt(monkeypatch)
    shown = []
    monkeypatch.setattr(
        playlist_sources, "get_animethemes_matching_files", lambda *_args: fetch_result
    )
    monkeypatch.setattr(
        playlist_sources.messagebox, dialog, lambda _title, message: shown.append(message)
    )

    playlist_sources.generate_animethemes_playlist(include_non_local=True)
    _DeferredThread.started[0]()
    assert shown == []
    scheduled[0]()

    assert len(shown) == 1
    assert expected in shown[0]


def test_animethemes_import_reports_unexpected_failure_on_the_main_thread(monkeypatch):
    scheduled = _stub_playlist_prompt(monkeypatch)
    shown = []

    def fail(*_args):
        raise RuntimeError("boom")

    monkeypatch.setattr(playlist_sources, "get_animethemes_matching_files", fail)
    monkeypatch.setattr(
        playlist_sources.messagebox, "showerror", lambda _title, message: shown.append(message)
    )

    playlist_sources.generate_animethemes_playlist(include_non_local=True)
    _DeferredThread.started[0]()
    assert shown == []
    scheduled[0]()

    assert shown == ["Failed to fetch AnimeThemes playlist: boom"]


def test_loaded_copy_reconciles_when_saved_playlist_was_already_current(
    monkeypatch, tmp_path
):
    source = _source("anilist")
    matching = ["already-current.webm"]
    saved = {
        "name": "Living Playlist",
        "source": source,
        "playlist": matching,
        "current_index": 0,
    }
    (tmp_path / "Living Playlist.json").write_text(
        json.dumps(saved), encoding="utf-8"
    )
    state.metadata.playlist.clear()
    state.metadata.playlist.update(
        name="Living Playlist",
        source=source,
        playlist=["stale-config.webm"],
        current_index=0,
    )
    monkeypatch.setattr(playlist_sources, "PLAYLISTS_FOLDER", str(tmp_path))
    monkeypatch.setattr(
        state.widgets,
        "root",
        SimpleNamespace(after=lambda _delay, callback: callback()),
    )
    monkeypatch.setattr(
        playlist_sources,
        "get_anilist_matching_files",
        lambda *_args: matching,
    )
    monkeypatch.setattr(
        playlist_sources.playlist,
        "_notify_playlist_list_updated",
        lambda: None,
    )
    monkeypatch.setattr(
        "_app_scripts.playback.transport.update_current_index",
        lambda _index: None,
    )

    playlist_sources._update_living_playlists_in_background()

    assert state.metadata.playlist["playlist"] == matching
