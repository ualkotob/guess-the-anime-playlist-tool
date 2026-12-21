"""A published package is used as it is; its catalogs are matched again only when something changes the matches."""

import copy
from types import SimpleNamespace

import pytest

from _app_scripts.data import updates_io
from _app_scripts.file.metadata import metadata_import
from _app_scripts.theme import animethemes, anisongdb
from _app_scripts.toggles import shortcut_dispatch
from core.game_state import state

STORES = ("file_metadata", "file_metadata_overrides", "anime_metadata", "anime_metadata_overrides",
          "animethemes_metadata", "anisongdb_metadata")
DECISIONS = {"recordings": [{"slug": "OP1"}]}


def _files(filename):
    return {"mal": "1", "animethemes_projection_version": animethemes.PROJECTION_VERSION,
            "anisongdb_projection_version": anisongdb.PROJECTION_VERSION,
            "themes": {"OP1": {"1": {filename: {"source": "ANISONGDB"}}}}}


@pytest.fixture
def package(monkeypatch):
    saved = {name: copy.deepcopy(dict(getattr(state.metadata, name))) for name in STORES}
    for name in STORES:
        getattr(state.metadata, name).clear()
    runs = []
    for provider in (animethemes, anisongdb):
        monkeypatch.setattr(provider, "build_indexes", lambda *, force=False: {})
        monkeypatch.setattr(provider, "sync_catalog_to_metadata", lambda name=provider.__name__: runs.append(name))
    yield SimpleNamespace(runs=runs, stores={
        "file_metadata": {"1": _files("byvisp.webm")},
        "anime_metadata": {"1": {"anisongdb_projection_version": anisongdb.PROJECTION_VERSION,
                                 "songs": [{"slug": "OP1", "artist": ["Published Name."]}]}},
        "anime_metadata_overrides": {"1": {"anisongdb_matching": copy.deepcopy(DECISIONS)}},
        "animethemes_metadata": {"anime": [{"id": 1}]},
        "anisongdb_metadata": {"anime": {}, "artists": {}, "songs": [{"annId": 1}]},
    })
    for name in STORES:
        store = getattr(state.metadata, name)
        store.clear()
        store.update(saved[name])


@pytest.mark.parametrize("own", [None, DECISIONS])
def test_a_published_package_is_not_matched_again(package, own):
    if own:         # the publisher's own copy of the same decisions
        state.metadata.anime_metadata_overrides["1"] = {"anisongdb_matching": copy.deepcopy(own)}
    state.metadata.file_metadata["2"] = _files("kept00.webm")
    state.metadata.anime_metadata["2"] = {"anisongdb_projection_version": anisongdb.PROJECTION_VERSION}
    metadata_import._apply_package_stores(package.stores)
    assert package.runs == []
    assert state.metadata.anime_metadata["1"]["songs"][0]["artist"] == ["Published Name."]
    assert "2" in state.metadata.file_metadata


def test_the_users_own_reviewed_match_is_applied(package):
    state.metadata.anime_metadata_overrides["1"] = {"anisongdb_matching": {"recordings": []}}
    metadata_import._apply_package_stores(package.stores)
    assert package.runs == [anisongdb.__name__]


def test_a_file_the_package_moved_to_another_anime_is_cleaned_up(package):
    state.metadata.file_metadata["2"] = _files("BYVISP.webm")
    state.metadata.anime_metadata["2"] = {"anisongdb_projection_version": anisongdb.PROJECTION_VERSION}
    metadata_import._apply_package_stores(package.stores)
    assert package.runs == [anisongdb.__name__]


@pytest.mark.parametrize("change", [
    lambda stores: stores.pop("file_metadata"),
    lambda stores: stores["file_metadata"]["1"].update(anisongdb_projection_version=1),
    lambda stores: stores["file_metadata"]["1"].update(animethemes_projection_version=0),
])
def test_a_partial_or_older_package_is_matched(package, change):
    change(package.stores)
    metadata_import._apply_package_stores(package.stores)
    assert {animethemes.__name__, anisongdb.__name__} == set(package.runs)


def test_exporting_matches_the_catalog_so_importing_does_not_have_to(package, monkeypatch):
    from _app_scripts.data import metadata_io

    for name, store in package.stores.items():
        getattr(state.metadata, name).update(copy.deepcopy(store))
    for save in ("save_metadata_overrides", "save_animethemes_metadata", "save_anisongdb_metadata", "save_metadata"):
        monkeypatch.setattr(metadata_io, save, lambda *args, **kwargs: None)
    updates_io._persist_metadata_for_export()
    assert package.runs == [anisongdb.__name__]


def test_input_hooks_are_out_during_an_import_and_come_back(monkeypatch):
    log = []

    class Listener:
        def __init__(self, **handlers):
            pass

        def start(self):
            log.append("start")

        def stop(self):
            log.append("stop")

    monkeypatch.setattr(shortcut_dispatch.keyboard, "Listener", Listener)
    monkeypatch.setattr(shortcut_dispatch.mouse, "Listener", Listener)
    monkeypatch.setattr(shortcut_dispatch, "keyboard_listener", None)
    monkeypatch.setattr(shortcut_dispatch, "mouse_listener", None)
    shortcut_dispatch.stop_hooks()          # not started yet
    shortcut_dispatch.start_hooks()
    shortcut_dispatch.stop_hooks()
    assert log == ["start"] * 2 + ["stop"] * 2 and shortcut_dispatch.mouse_listener is None
    shortcut_dispatch.start_hooks()
    assert log[-2:] == ["start"] * 2 and shortcut_dispatch.keyboard_listener is not None
