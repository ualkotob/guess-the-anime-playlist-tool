# Theme search operations.
import re
import threading
import time
from dataclasses import dataclass
from functools import lru_cache

import tkinter as tk
from tkinter import simpledialog

from _app_scripts import utils
from core.game_state import state
from core.app_logging import log_exception, log_warning
from _app_scripts.file import modal_guard
import _app_scripts.playlists.playlist as playlist_ops
import _app_scripts.ui.lists as lists
import _app_scripts.file.metadata.metadata_display as metadata_display
import _app_scripts.playback.cache_download as cache_download
import _app_scripts.playback.transport as transport
import _app_scripts.data.config_io as config_io
import _app_scripts.information.information_popup as information_popup
import _app_scripts.file.metadata.metadata_fetch as metadata_fetch
from _app_scripts.theme import animethemes, source_preferences

# Collaborators (read directly off state / sibling modules).
# play_video reached via transport sibling; root/right_column/player read from
# state.widgets; show_list/theme_context_menu/get_title from lists; up_next_text
# from metadata_display; prefetch_next_themes from cache_download; save_config
# from config_io; get_song_string from information_popup; get_metadata from
# metadata_fetch.
# playlist is read directly from state.metadata.playlist
# directory_files / deduplicate_theme_versions are read directly from playlist_ops

# ---------------------------------------------------------------------------
# Module-level state
# ---------------------------------------------------------------------------
search_term = ""
search_bar_entry = None  # set externally after UI creation
SEARCH_BAR_PLACEHOLDER = "SEARCH THEMES"
search_queue = None
search_results = []
_search_token = 0
_search_worker_lock = threading.Lock()
_search_index_lock = threading.Lock()
_search_index = None
_search_index_key = None
_catalog_snapshot = (None, {})
_index_prepare_lock = threading.Lock()
_catalog_lock = threading.Lock()
_catalog_pending_lock = threading.Lock()
_catalog_pending = {}
_catalog_worker_active = False
_catalog_ready = {}
_catalog_key = None
_catalog_checked = {}


# ===========================================================================
#  SEARCHING THEMES
# ===========================================================================

def _apply_search_results(token, results, term, update, add):
    """Called on the main thread once a background search finishes."""
    global search_results, _search_token
    if token != _search_token or term != search_term:
        return
    search_results = results
    selected = 0
    if search_queue and search_queue in search_results:
        selected = search_results.index(search_queue) + 1
    search_list = {file: file for file in (["SEARCHING: " + term] + search_results)}

    def _search_right_click(index):
        if index > 0:
            lists._theme_context_menu(search_results[index - 1], lambda: search(True, False))

    if add:
        lists.show_list("search_add", state.widgets.right_column, search_list, lists.get_title, add_search_playlist, selected, update,
                        right_click_func=_search_right_click, title="SEARCH: ADD TO PLAYLIST")
    else:
        lists.show_list("search", state.widgets.right_column, search_list, lists.get_title, set_search_queue, selected, update,
                        right_click_func=_search_right_click, title="SEARCH RESULTS")


def search(update=False, ask=True, add=False, *, on_results=None, on_display=None):
    global search_term, _search_token
    if ask and state.controls.disable_shortcuts:
        search_term_ask = simpledialog.askstring("Search Themes", "Search Term:", initialvalue=search_term, parent=state.widgets.root)
        if not search_term_ask:
            return
        search_term = search_term_ask
        update = True
    _search_token += 1
    token = _search_token
    term = search_term

    def apply_results(results):
        global search_results
        if token != _search_token or term != search_term:
            return
        if on_results is None:
            _apply_search_results(token, results, term, update, add)
            if on_display is not None:
                on_display(results)
        else:
            search_results = results
            on_results(results)

    if term == "":
        apply_results([])
        return

    def _run():
        # A slow catalog refresh must not start another full scan per keystroke.
        # Waiting workers discard superseded queries before doing any work.
        with _search_worker_lock:
            if token != _search_token or term != search_term:
                return
            results = search_playlist(term)
        if token == _search_token and term == search_term:
            state.widgets.root.after(0, lambda: apply_results(results))

    threading.Thread(target=_run, daemon=True).start()


def search_add(update=False, ask=True):
    search(update, ask, True)


def add_theme_next(filename, prevent_duplicates=True):
    """Insert a theme immediately after the current index."""
    filename = str(filename or "").strip()
    if not filename:
        return False
    playlist = state.metadata.playlist
    pl = playlist.get("playlist", [])
    cur = int(playlist.get("current_index", -1))
    insert_at = max(0, min(len(pl), cur + 1))
    if prevent_duplicates and filename in pl[insert_at:]:
        return False
    pl.insert(insert_at, filename)
    return True


def add_search_playlist(index):
    if index > 0:
        filename = search_results[index - 1]
        add_theme_next(filename, prevent_duplicates=True)
        search_add(True, False)
        metadata_display.up_next_text()
        cache_download.prefetch_next_themes()
        config_io.save_config()


def set_search_queue(index):
    global search_queue
    if index > 0:
        filename = search_results[index - 1]
        if search_queue == filename:
            search_queue = None
        else:
            search_queue = filename
            if not state.widgets.player.is_playing():
                transport.play_video()
                return
        search(True, False)
        metadata_display.up_next_text()
        cache_download.prefetch_next_themes()


def _request_search_focus(entry):
    """Restore native window focus on an explicit search click or shortcut."""
    if modal_guard.is_modal_dialog_open():
        return False
    try:
        if entry is not search_bar_entry or not entry.winfo_exists():
            return False
        if entry.cget("state") == "disabled":
            log_warning("Toolbar search field is unexpectedly disabled")
            return False
        # Respect a custom modal popup as well as standard Tk dialogs.
        grab = entry.grab_current()
        if grab is not None and grab.winfo_toplevel() != entry.winfo_toplevel():
            return False
        # Tk's Entry click binding only calls focus_set(), which can leave the
        # native Windows window unfocused after returning from another window.
        # This runs only on a user click/shortcut, never a search-result update.
        entry.focus_force()

        def check_focus():
            try:
                if entry is not search_bar_entry or not entry.winfo_exists() or modal_guard.is_modal_dialog_open():
                    return
                focused = entry.focus_get()
                if focused is None:
                    log_warning("Search field could not acquire focus (entry=%s, grab=%s, state=%s)",
                                entry, entry.grab_current(), entry.cget("state"))
            except tk.TclError:
                pass  # The toolbar or root was destroyed during the idle callback.

        state.widgets.root.after_idle(check_focus)
        return True
    except tk.TclError:
        log_exception("Failed to focus the toolbar search field")
        return False


def on_search_click(event):
    """Let the normal Entry binding position the caret after focus recovery."""
    _request_search_focus(event.widget)


def _focus_search_entry():
    """Focus the toolbar search entry, clearing placeholder if present."""
    if search_bar_entry and search_bar_entry.winfo_exists():
        if not _request_search_focus(search_bar_entry):
            return
        if search_bar_entry.get() == SEARCH_BAR_PLACEHOLDER:
            search_bar_entry.delete(0, tk.END)
            search_bar_entry.configure(fg="white")
        else:
            search_bar_entry.select_range(0, tk.END)
    else:
        search(add=state.metadata.playlist.get("infinite", False))


@dataclass(frozen=True, slots=True)
class _SearchRow:
    entry: str
    filename: str
    title: str
    english_title: str
    studios: str
    season: str
    song: str
    sort_key: tuple
    theme_key: object
    file_priority: tuple
    artists: tuple
    studio_names: tuple


def _search_data_key():
    """Keep cached text tied to metadata, physical files and source policy."""
    censors = metadata_display.censors
    return (
        metadata_fetch.metadata_cache_generation,
        id(metadata_fetch.filename_to_mal), len(metadata_fetch.filename_to_mal),
        id(metadata_fetch._metadata_cache),
        id(state.metadata.file_metadata), id(state.metadata.anime_metadata),
        tuple(state.metadata.directory_files.copy().items()),
        source_preferences.online_sources(), state.config.theme_downloaded_first,
        state.config.theme_allow_excluded_downloads,
        source_preferences.download_sources_key(), cache_download.cache_availability_key(),
        # File selection depends on censor presence and explicit empty overrides.
        tuple(name for name, boxes in censors.censor_list.copy().items() if boxes == []),
        tuple(tuple(name for name, boxes in censor_list.copy().items() if boxes)
              for censor_list in (censors.censor_list, *censors.other_censor_lists,
                                  censors._youtube_censor_list)),
    )


def _catalog_aliases():
    return {f"{animethemes.ANIME_KEY_PREFIX}{anime_id}": mal_id
            for anime_id, mal_id in animethemes.saved_mal_links().items()}


def _search_rows(aliases, candidates=None):
    with source_preferences.availability_snapshot():
        filenames = playlist_ops.get_directory_files(include_non_local=True, candidates=candidates)
        for filename in utils.yield_to_ui(filenames):
            filename_trim = filename.lower().replace(".webm", "").replace(".mp4", "")
            for theme_entry in metadata_fetch.get_theme_references(filename):
                file_data = metadata_fetch.get_file_metadata_by_name(theme_entry) or {}
                priority = metadata_display.theme_file_priority(theme_entry, file_data)
                if priority is None:
                    continue
                # The index retains searchable fields. Keep full playback
                # metadata out of the per-file cache during this scan.
                metadata = metadata_fetch.get_search_metadata(file_data)
                song = next((song for song in metadata.get("songs") or []
                             if song.get("slug") == metadata.get("slug")), {})
                title = (metadata.get("title") or "").lower()
                english_title = (metadata.get("eng_title") or "").lower()
                owner = file_data.get("mal")
                canonical_owner = aliases.get(owner, owner)
                yield _SearchRow(
                    theme_entry, filename_trim, title, english_title,
                    ", ".join(metadata.get("studios") or []).lower(),
                    re.sub(r"\s+", " ", str(metadata.get("season") or "").lower()).strip(),
                    information_popup.get_song_string(metadata, artist_limit=None).lower(),
                    (utils.alphabetical_sort_key(english_title or title or theme_entry),
                     metadata_fetch.song_slug_sort_key(metadata.get("slug") or "")),
                    (canonical_owner, file_data["slug"])
                    if canonical_owner and file_data.get("slug") else theme_entry,
                    (*priority, owner != canonical_owner),
                    tuple(dict.fromkeys(song.get("artist") or [])),
                    tuple(dict.fromkeys(metadata.get("studios") or [])),
                )


def _group_catalog_rows(rows):
    best_rows = {}
    for row in rows:
        previous = best_rows.get(row.theme_key)
        if previous is None or row.file_priority < previous.file_priority:
            best_rows[row.theme_key] = row
    matches = {"artist": {}, "studio": {}}
    for row in best_rows.values():
        for field, names in (("artist", row.artists), ("studio", row.studio_names)):
            for name in names:
                matches[field].setdefault(name, []).append(row.entry)
    return {field: {name: tuple(sorted(entries)) for name, entries in groups.items()}
            for field, groups in matches.items()}


def _get_search_index():
    global _search_index, _search_index_key, _catalog_snapshot
    # Desktop and web searches share one index, including while it is rebuilt.
    with _search_index_lock:
        key = _search_data_key()
        if _search_index is not None and key == _search_index_key:
            return _search_index
        rows = list(_search_rows(_catalog_aliases()))
        # Artist/studio counts use the same selected file and shared-theme
        # identities as search. Build once, rather than scan for every label.
        _catalog_snapshot = (key, _group_catalog_rows(rows))
        _search_index = rows
        # Lazy catalog initialization can change the key while constructing it.
        # Keep the original key so a concurrent metadata edit causes a rebuild.
        _search_index_key = key
        return rows


def prepare_search_index():
    """Build searchable text after a directory scan, before the first query."""
    if not _index_prepare_lock.acquire(blocking=False):
        return
    def prepare():
        try:
            _get_search_index()
        except Exception:
            log_exception("Failed to prepare the theme search index")
        finally:
            _index_prepare_lock.release()
    try:
        threading.Thread(target=prepare, daemon=True).start()
    except Exception:
        _index_prepare_lock.release()
        raise


@lru_cache(maxsize=1)
def _catalog_membership(metadata_key):
    """Index names by logical theme once, independently of download availability."""
    aliases = _catalog_aliases()
    themes_by_label = {}
    files_by_theme = {}
    for owner, files in state.metadata.file_metadata.copy().items():
        data = metadata_fetch.get_search_metadata(dict(files, mal=owner))
        canonical = aliases.get(owner, owner)
        themes = files.get("themes", {})
        for slug, versions in themes.items():
            group = (canonical, slug)
            filenames = files_by_theme.setdefault(group, [])
            for encodes in versions.values():
                filenames.extend(encodes)
            for studio in data.get("studios") or ():
                themes_by_label.setdefault(("studio", studio), set()).add(group)
        for song in data.get("songs") or ():
            slug = song.get("slug")
            if slug in themes:
                for artist in song.get("artist") or ():
                    themes_by_label.setdefault(("artist", artist), set()).add((canonical, slug))
    return aliases, themes_by_label, files_by_theme


def _matching_catalog_files(names):
    aliases, themes, files = _catalog_membership((
        metadata_fetch.metadata_cache_generation, id(metadata_fetch.filename_to_mal),
        id(state.metadata.file_metadata), id(state.metadata.anime_metadata),
    ))
    candidates = {filename for label in names for group in themes.get(label, ())
                  for filename in files[group]}
    # A shared video's default owner can have a preferred provider alternative.
    # Include the competing encodes so subset ranking agrees with full search.
    for filename in tuple(candidates):
        if len(metadata_fetch.filename_to_mal_candidates.get(filename, ())) > 1:
            owner = metadata_fetch._get_filename_lookup(filename)
            if owner:
                key = aliases.get(owner["mal_id"], owner["mal_id"]), owner["slug"]
                candidates.update(files.get(key, ()))
    return aliases, candidates


def _lookup_catalog_batch(names):
    global _catalog_ready, _catalog_key
    with _catalog_lock:
        key = _search_data_key()
        search_key, matches = _catalog_snapshot
        if _search_index is not None and key == search_key:
            return {label: matches.get(label[0], {}).get(label[1], ()) for label in names}
        if _catalog_key != key:
            _catalog_ready = {}
            _catalog_key = key
        missing = names - _catalog_ready.keys()
        if missing:
            aliases, files = _matching_catalog_files(missing)
            groups = _group_catalog_rows(_search_rows(aliases, files))
            _catalog_ready.update({label: groups[label[0]].get(label[1], ()) for label in missing})
        return {label: _catalog_ready[label] for label in names}


def _fill_catalog_labels():
    global _catalog_worker_active
    while True:
        with _catalog_pending_lock:
            if not _catalog_pending:
                _catalog_worker_active = False
                return
            pending = _catalog_pending.copy()
            _catalog_pending.clear()
        try:
            matches = _lookup_catalog_batch(set(pending))
            with _catalog_pending_lock:
                for label, entries in matches.items():
                    _catalog_checked[label] = (pending[label], entries)
        except Exception:
            log_exception("Failed to look up artist/studio themes")


def _catalog_render_stamp():
    return (state.lightning.round_generation, metadata_fetch.metadata_cache_generation,
            id(metadata_fetch.filename_to_mal), len(state.metadata.directory_files),
            state.config.theme_online_source, state.config.theme_downloaded_first,
            state.config.theme_allow_excluded_downloads, int(time.monotonic() // 10))


def get_catalog_matches(field, name, *, wait=True):
    """Resolve only the artists/studios on screen, sharing search's file ranking."""
    global _catalog_worker_active
    label = (field, name)
    stamp = _catalog_render_stamp()
    if wait:
        entries = _lookup_catalog_batch({label})[label]
        with _catalog_pending_lock:
            _catalog_checked[label] = (stamp, entries)
        return list(entries)

    # A new round or an edit prompts background validation. Rendering a label
    # never probes the filesystem, waits on a scan, or starts a full text index.
    with _catalog_pending_lock:
        checked, entries = _catalog_checked.get(label, (None, None))
        if checked == stamp:
            return list(entries)
        _catalog_pending[label] = stamp
        start_worker = not _catalog_worker_active
        _catalog_worker_active = True
    if start_worker:
        try:
            threading.Thread(target=_fill_catalog_labels, name="theme-catalog-labels", daemon=True).start()
        except RuntimeError:
            with _catalog_pending_lock:
                _catalog_worker_active = False
            raise
    if entries is None and _search_index is not None:
        entries = _catalog_snapshot[1].get(field, {}).get(name, ())
    return list(entries) if entries is not None else None


def search_playlist(search_term):
    """Returns filenames matching the search term (deduplicated)."""
    search_term = search_term.lower()
    search_term_norm = re.sub(r"\s+", " ", search_term).strip()
    _has_season_word = bool(re.search(r"\b(winter|spring|summer|fall)\b", search_term_norm))
    _has_year = bool(re.search(r"\b(?:19|20)\d{2}\b", search_term_norm))
    _season_query_enabled = _has_season_word and _has_year
    priority_results = []
    results = []
    artist_results = []
    for row in _get_search_index():
        if (row.english_title or row.title).startswith(search_term):
            priority_results.append(row)
        elif (search_term in row.filename or search_term in row.title
              or search_term in row.english_title or search_term in row.studios
              or (_season_query_enabled and search_term_norm in row.season)):
            results.append(row)
        elif search_term in row.song:
            artist_results.append(row)

    priority_results.sort(key=lambda row: row.sort_key)
    results.sort(key=lambda row: row.sort_key)
    artist_results.sort(key=lambda row: row.sort_key)
    matching_rows = priority_results + results + artist_results
    # Apply the same ranking as playlist deduplication to the matching subset.
    # Keeping it in the index avoids disk/metadata lookups even for one letter.
    best_rows = {}
    for row in matching_rows:
        previous = best_rows.get(row.theme_key)
        if previous is None or row.file_priority < previous.file_priority:
            best_rows[row.theme_key] = row
    seen = set()
    deduplicated = []
    for row in matching_rows:
        if best_rows[row.theme_key] is row and row.entry not in seen:
            seen.add(row.entry)
            deduplicated.append(row.entry)
    return deduplicated
