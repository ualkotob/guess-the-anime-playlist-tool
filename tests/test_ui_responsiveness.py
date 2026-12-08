"""Background work must leave the Tk thread able to run."""

import threading
from types import SimpleNamespace

from _app_scripts import utils
from _app_scripts.data import metadata_io
from _app_scripts.file.metadata import metadata_display, metadata_fetch, metadata_panel
from _app_scripts.theme import anisongdb
from core.game_state import GameState, state


def test_worker_loops_let_the_tk_thread_run_between_items(monkeypatch):
    sleeps = []
    monkeypatch.setattr(utils, "time", SimpleNamespace(sleep=sleeps.append))
    source = {"a": 1, "b": 2}
    seen = []

    def worker():
        for key in utils.yield_to_ui(source):
            source["c"] = 3  # Another thread changes the dict mid-loop.
            seen.append(key)

    thread = threading.Thread(target=worker)
    thread.start()
    thread.join(2)
    assert seen == ["a", "b"]
    assert sleeps == [0, 0]
    # The Tk thread never gives the GIL away.
    assert list(utils.yield_to_ui(source)) == ["a", "b", "c"]
    assert sleeps == [0, 0]


def test_loaded_metadata_is_excluded_from_full_garbage_collections(monkeypatch, tmp_path):
    frozen = []
    monkeypatch.setattr(metadata_io, "gc", SimpleNamespace(freeze=lambda: frozen.append(True)))
    monkeypatch.setattr(metadata_io, "load_metadata_compressed", lambda path, **kwargs: (None, False))
    for name in ("MANUAL_METADATA_FILE", "ANIME_METADATA_OVERRIDES_FILE", "THEME_ARTIST_RESOLUTIONS_FILE"):
        monkeypatch.setattr(metadata_io, name, str(tmp_path / name))
    monkeypatch.setattr(metadata_io, "save_metadata", lambda: None)
    metadata_io.load_metadata()
    assert frozen == [True]


def test_startup_uses_saved_song_projection_until_raw_catalog_is_needed(monkeypatch, tmp_path):
    monkeypatch.setattr(state, "metadata", GameState().metadata)
    monkeypatch.setattr(metadata_fetch, "filename_to_mal", {})
    monkeypatch.setattr(metadata_fetch, "filename_to_mal_candidates", {})
    monkeypatch.setattr(metadata_fetch, "_metadata_cache", {})
    monkeypatch.setattr(metadata_io, "gc", SimpleNamespace(freeze=lambda: None))

    filename = "byvisp.webm"
    source_song = {"annId": 13, "amqSongId": 9595, "HQ": filename, "songName": "Tank!"}
    properties = {"source": "ANISONGDB", "anisongdb_gap": True, "anisongdb_amq_song_id": 9595}
    marker = {"anisongdb_projection_version": anisongdb.PROJECTION_VERSION}
    stores = {
        "FILE_METADATA_FILE": {"1": {**marker, "themes": {"OP1": {"1": {filename: properties}}}}},
        "ANIME_METADATA_FILE": {"1": {**marker, "title": "Cowboy Bebop"}},
        "ANISONGDB_METADATA_FILE": {"anime": {}, "artists": {}, "songs": [source_song]},
        "ANILIST_METADATA_FILE": {"10": {"title": "Cowboy Bebop"}},
    }
    paths = {}
    for name, data in stores.items():
        path = tmp_path / (name.lower() + ".json")
        path.touch()
        monkeypatch.setattr(metadata_io, name, str(path))
        paths[str(path)] = data
    for name in ("MANUAL_METADATA_FILE", "ANIME_METADATA_OVERRIDES_FILE", "THEME_ARTIST_RESOLUTIONS_FILE"):
        monkeypatch.setattr(metadata_io, name, str(tmp_path / name))

    reads, writes = [], []

    def read(path, **_kwargs):
        reads.append(path)
        return paths.get(path), False

    monkeypatch.setattr(metadata_io, "load_metadata_compressed", read)
    monkeypatch.setattr(metadata_io, "save_metadata_compressed", lambda path, *_args, **_kwargs: writes.append(path))
    catalog = state.metadata.anisongdb_metadata
    anilist = state.metadata.anilist_metadata

    metadata_io.load_metadata(defer_optional=True)
    data = metadata_fetch.get_metadata(filename, fetch=True)
    assert data["title"] == "Cowboy Bebop"
    assert data["anisongdb_amq_song_id"] == 9595
    assert metadata_io.ANISONGDB_METADATA_FILE not in reads
    assert metadata_io.ANILIST_METADATA_FILE not in reads
    metadata_io._do_save_metadata()
    assert metadata_io.ANILIST_METADATA_FILE not in reads
    assert metadata_io.ANILIST_METADATA_FILE not in writes

    assert anisongdb.find_song(filename) is source_song
    assert state.metadata.anisongdb_metadata is catalog
    assert state.metadata.anilist_metadata is anilist
    assert anilist["10"]["title"] == "Cowboy Bebop"
    assert reads.count(metadata_io.ANISONGDB_METADATA_FILE) == 1
    assert reads.count(metadata_io.ANILIST_METADATA_FILE) == 1
    metadata_io._do_save_metadata()
    assert metadata_io.ANILIST_METADATA_FILE in writes


def test_closing_a_list_without_a_playing_theme_does_not_load_anilist(monkeypatch):
    metadata = GameState().metadata
    monkeypatch.setattr(state, "metadata", metadata)
    monkeypatch.setattr(state.playback, "currently_playing", {})
    monkeypatch.setattr(state.lists, "list_loaded", None)
    monkeypatch.setattr(state.lists, "current_list_title", "")
    column = SimpleNamespace(config=lambda **_kwargs: None, delete=lambda *_args: None, insert=lambda *_args: None)
    monkeypatch.setattr(state.widgets, "right_column", column)
    reads = []
    metadata.load_store("anilist_metadata", lambda: reads.append(True), deferred=True)

    metadata_panel.update_extra_metadata()

    assert not reads


def test_deferred_status_check_does_not_wait_for_catalog_load():
    metadata = GameState().metadata
    started = threading.Event()
    release = threading.Event()
    checked = threading.Event()

    def load():
        started.set()
        release.wait()
        return {}

    def check():
        assert not metadata.store_is_deferred("anisongdb_metadata")
        checked.set()

    metadata.load_store("anilist_metadata", load, deferred=True)
    reader = threading.Thread(target=lambda: metadata.anilist_metadata)
    checker = threading.Thread(target=check)
    reader.start()
    try:
        assert started.wait(2)
        checker.start()
        assert checked.wait(2)
    finally:
        release.set()
        reader.join()
        if checker.ident is not None:
            checker.join()


def test_repeat_playback_reuses_local_field_matches_without_caching_full_file_metadata(monkeypatch):
    monkeypatch.setattr(state, "metadata", GameState().metadata)
    monkeypatch.setattr(metadata_fetch, "filename_to_mal", {})
    monkeypatch.setattr(metadata_fetch, "filename_to_mal_candidates", {})
    monkeypatch.setattr(metadata_fetch, "_metadata_cache", {})
    state.metadata.file_metadata["1"] = {
        "themes": {"OP1": {"1": {"Show-OP1.webm": {}}}, "ED1": {"1": {"Show-ED1.webm": {}}}},
    }
    state.metadata.anime_metadata["1"] = {"season": "Fall 2026", "series": ["Example Series"]}
    state.metadata.directory_files.update({"Show-OP1.mp4": "local/OP", "Show-ED1.webm": "local/ED"})
    metadata_fetch.build_filename_to_mal_map()

    assert metadata_display.get_all_matching_field("season", "Fall 2026") == ["Show-ED1.webm", "Show-OP1.mp4"]
    assert not metadata_fetch._metadata_cache
    reads = []
    monkeypatch.setattr(metadata_fetch, "get_metadata", lambda *a, **k: reads.append(a) or {})
    assert metadata_display.get_all_matching_field("series", ["Example Series"]) == ["Show-ED1.webm", "Show-OP1.mp4"]
    assert not reads


def test_regular_metadata_prefetch_skips_registered_themes(monkeypatch, tmp_path):
    monkeypatch.setattr(state, "metadata", GameState().metadata)
    monkeypatch.setattr(state.controls, "auto_refresh_toggle", False)
    monkeypatch.setattr(metadata_fetch, "_needs_anidb_for_round", lambda: False)
    registered = "Show-OP1.webm"
    missing = "New-ED1.webm"
    state.metadata.playlist.update({"current_index": 0, "playlist": [registered, registered, missing]})
    for filename in (registered, missing):
        path = tmp_path / filename
        path.touch()
        state.metadata.directory_files[filename] = str(path)
    monkeypatch.setattr(metadata_fetch, "get_file_metadata_by_name", lambda name: {"mal": "1"} if name == registered else None)
    fetched = []
    monkeypatch.setattr(metadata_fetch, "get_metadata", lambda name, **_kwargs: fetched.append(name))

    metadata_fetch.pre_fetch_metadata()

    assert fetched == [missing]


def test_progress_ticks_use_live_censors_without_reading_disk(monkeypatch):
    from _app_scripts.playback import progress_bar
    from _app_scripts.toggles import censors
    monkeypatch.setattr(censors, "censor_list", {"a": [{"skip": True, "start": 2, "end": 5}]})
    def unexpected_open(*args, **kwargs):
        raise AssertionError("Progress tick opened a file")
    monkeypatch.setattr("builtins.open", unexpected_open)
    assert progress_bar._apply_skip_censor_to_progress(4000, 10000, "a") == (2000, 7000)
    censors.censor_list["a"][0]["end"] = 3
    assert progress_bar._apply_skip_censor_to_progress(4000, 10000, "a") == (3000, 9000)


def test_empty_censor_ticks_clear_only_slots_previously_drawn(monkeypatch):
    from _app_scripts.toggles import censors
    commands = []
    monkeypatch.setattr(censors, "_drawn_censor_slots", 2)
    monkeypatch.setattr(censors, "censor_boxes", {})
    monkeypatch.setattr(censors, "_osd_command", lambda *args: commands.append(args))
    for _ in range(20):
        censors.remove_all_censor_boxes()
    assert [cmd[1] for cmd in commands] == censors._CENSOR_ASS_OSD_IDS[:2]


def test_seek_drag_commits_once_on_release_for_the_same_theme(monkeypatch):
    from _app_scripts.playback import transport
    seeks = []
    monkeypatch.setattr(transport, "seek_to", seeks.append)
    monkeypatch.setattr(state.seek, "drag_generation", None)
    monkeypatch.setattr(state.lightning, "round_generation", 10)
    event = SimpleNamespace(widget=SimpleNamespace(get=lambda: 12.7))
    transport.begin_seek_drag(event)
    transport.finish_seek_drag(event)
    transport.finish_seek_drag(event)
    transport.begin_seek_drag(event)
    state.lightning.round_generation += 1
    transport.finish_seek_drag(event)
    assert seeks == [12700]


def test_rapid_playlist_navigation_saves_the_final_index_once(monkeypatch):
    from _app_scripts.playback import transport
    callbacks, saved = {}, []
    def schedule(delay, callback):
        callbacks[callback] = delay
        return callback
    monkeypatch.setattr(state.widgets, "root", SimpleNamespace(after=schedule, after_cancel=callbacks.pop))
    monkeypatch.setattr(state.metadata, "playlist", {})
    monkeypatch.setattr(transport, "_playback_save_after", None)
    monkeypatch.setattr(transport.config_io, "save_config", lambda: saved.append(state.metadata.playlist["current_index"]))
    for i in range(10):
        state.metadata.playlist["current_index"] = i
        transport._save_playback_changes()
    assert len(callbacks) == 1 and not saved
    next(iter(callbacks))()
    assert saved == [9] and transport._playback_save_after is None
