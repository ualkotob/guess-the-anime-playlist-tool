"""The party games' how to play, for browsing on the player page between games.

The Party games link (in the waiting box, under the host's rules) opens a list of the games, each with its banner and
the first lines of its summary; a game's page shows its lobby's how to play, the goal, the steps in pictures, the
scoring and the end, without the game being queued.

The pictures need a lobby: the game's own sample anime, from a deck. So the first time a game's page is opened with
its current settings and difficulty mode, the PC builds a deck from the playlist on a worker, makes a game that is never played and draws
its lobby's pictures off screen (a few seconds, one game at a time); the page shows the game's summary until then. A
real lobby hands its pictures in too. Each is saved under config/party_rules, so it's ready at once next time, until
the settings or the app change (or, run from source, the board's code).

Light on the tunnel: the list is a small message and every banner comes in one image; a game's pictures are one image,
loaded only when its page is opened, and the browser keeps them.
"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
import hashlib
import inspect
from io import BytesIO
import json
import os
import sys
import time
from types import SimpleNamespace

from PIL import Image, ImageOps

from core.app_logging import log_exception
from core.app_meta import APP_VERSION
from core.game_state import state
from core.paths import CONFIG_FOLDER
from _app_scripts.file.banners import open_banner
from _app_scripts.file.web_server import web_server
from _app_scripts.queue_round import party_lobby

FOLDER = os.path.join(CONFIG_FOLDER, "party_rules")
BANNER = (192, 108)         # each banner in the list's one image (shown at half that, for sharp screens)
COVER_WAIT = 20             # seconds the off-screen lobby waits for its covers before drawing without the rest
POLL_MS = 250
RETRY = 300                 # seconds before a game whose pictures couldn't be made is tried again
HEADLESS = SimpleNamespace(headless=True)     # the "player" of an off-screen board: it leaves the screen be


@dataclass(frozen=True)
class Page:
    source: str             # what it was made from (_source)
    doc: dict               # party_lobby.page_rules, its place tiles remade for the room as it's sent
    token: str              # its pictures, at /party_image/<token>


_pages = {}                 # mode key -> Page
_building = {}              # mode key -> the source being made
_failed = {}                # mode key -> (source, why, when)
_waiting = {}               # mode key -> sids whose page shows its summary until the pictures come
_banners = None             # (the games it shows, its address)
_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="party-rules")


# ── the list ─────────────────────────────────────────────────────────────

def _modes():
    """The games a host can queue, by title (as every party list is)."""
    from _app_scripts.queue_round.party_session import PartyMode
    return sorted((mode for mode in PartyMode.registry if mode.visible()), key=lambda mode: mode.title.casefold())


def _mode(key):
    return next((mode for mode in _modes() if mode.key == key), None)


def _summary_text(mode):
    details = mode.coming_up() if callable(mode.coming_up) else mode.coming_up
    return str(details or "").strip()


def _banner_sheet(modes):
    """Every game's banner, one under the other in one WebP, for the list: its address."""
    global _banners
    shown = tuple((mode.key, mode.banner) for mode in modes)
    if _banners is not None and _banners[0] == shown:
        return _banners[1]
    width, height = BANNER
    sheet = Image.new("RGB", (width, height * len(modes)), (36, 36, 36))
    for index, mode in enumerate(modes):
        try:
            image = open_banner(mode.banner)
        except Exception:
            image = None
        if image is not None:
            sheet.paste(ImageOps.fit(image.convert("RGB"), BANNER, Image.Resampling.LANCZOS), (0, index * height))
    data = BytesIO()
    sheet.save(data, "WEBP", quality=78, method=4)
    data = data.getvalue()
    token = f"book-banners-{hashlib.sha1(data).hexdigest()[:16]}"
    web_server.set_book_image(token, data)
    _banners = (shown, f"/party_image/{token}")
    return _banners[1]


def catalog():
    """The list for the player page: each game's key, title, summary's first lines and whether it's queued or
    being played, and the banners' one image (in the list's order)."""
    modes = _modes()
    games = []
    for mode in modes:
        about = " ".join(_summary_text(mode).split("\n\n")[0].split())
        chip = "Playing" if mode.active() else "Queued" if mode.queued() else None
        games.append({"key": mode.key, "title": mode.title, "about": about, "chip": chip})
    return {"games": games, "banners": _banner_sheet(modes) if modes else None}


# ── a game's page ────────────────────────────────────────────────────────

def _stamp(path):
    try:
        return os.path.getmtime(path)
    except (OSError, TypeError):
        return None


def _source(mode, settings):
    """What a game's pictures are made from: the app, the game's settings, the popularity groups the playlist's
    difficulty mode plays and, run from source, the code drawing them."""
    from _app_scripts.queue_round.party_session import mode_groups
    stamp = [APP_VERSION, mode.key, mode.version, asdict(settings), mode_groups(state.metadata.playlist)]
    if not getattr(sys, "frozen", False):
        try:
            board = inspect.getsourcefile(mode.session_type.STAGE)
        except TypeError:
            board = None
        stamp.append([_stamp(board), _stamp(party_lobby.__file__)])
    return hashlib.sha1(json.dumps(stamp, sort_keys=True, default=str).encode()).hexdigest()[:16]


def _players():
    return len(web_server.get_connected_player_names())


def _sendable(mode, page):
    doc = party_lobby.for_room(page.doc, _players())
    doc["image"] = f"/party_image/{page.token}"
    doc["key"] = hashlib.sha1(json.dumps(doc, sort_keys=True).encode()).hexdigest()[:12]
    return {"key": mode.key, "title": mode.title, "rules": doc}


def _summary(mode, pending, note=None):
    page = {"key": mode.key, "title": mode.title, "about": _summary_text(mode), "pending": pending}
    if note:
        page["note"] = note
    return page


def _paths(key):
    return os.path.join(FOLDER, f"{key}.json"), os.path.join(FOLDER, f"{key}.webp")


def _store(key, source, doc, data, save=True):
    token = f"book-{key}-{hashlib.sha1(data).hexdigest()[:16]}"
    page = Page(source, doc, token)
    shown = _pages.get(key)
    if shown == page:
        return page
    web_server.set_book_image(token, data)
    _pages[key] = page
    _failed.pop(key, None)
    if save:
        info, picture = _paths(key)
        try:
            os.makedirs(FOLDER, exist_ok=True)
            with open(picture, "wb") as file:
                file.write(data)
            with open(info, "w", encoding="utf-8") as file:
                json.dump({"source": source, "doc": doc}, file, ensure_ascii=False)
        except OSError:
            log_exception(f"Party rules: saving {key}'s pictures failed")
    return page


def _load(key, source):
    """A game's page saved on an earlier run, if it was made from the same source."""
    info, picture = _paths(key)
    try:
        with open(info, encoding="utf-8") as file:
            saved = json.load(file)
        if saved.get("source") != source or not isinstance(saved.get("doc"), dict):
            return None
        with open(picture, "rb") as file:
            data = file.read()
    except (OSError, ValueError):
        return None
    return _store(key, source, saved["doc"], data, save=False)


def page_for(mode):
    """A game's page with its current settings, if it's been made (now or on an earlier run)."""
    source = _source(mode, mode.settings)
    page = _pages.get(mode.key)
    if page is not None and page.source == source:
        return page
    return _load(mode.key, source)


def keep(mode, settings, doc, data):
    """A real lobby's pictures (on the app's thread), so its page is ready without making its own."""
    try:
        doc = json.loads(json.dumps({key: value for key, value in doc.items() if key not in ("image", "key")}))
        _store(mode.key, _source(mode, settings), doc, data)
    except Exception:
        log_exception(f"Party rules: keeping {mode.key}'s lobby pictures failed")


def request(key, sid):
    """A player opened a game's page (on the app's thread): its pictures if they're made, else its summary now and
    the pictures when they are."""
    mode = _mode(key)
    if mode is None:
        return
    page = page_for(mode)
    if page is not None:
        web_server.push_party_game_rules(_sendable(mode, page), sid)
        return
    source = _source(mode, mode.settings)
    failed = _failed.get(key)
    if failed and failed[0] == source and time.monotonic() - failed[2] < RETRY:
        web_server.push_party_game_rules(_summary(mode, False, failed[1]), sid)
        return
    web_server.push_party_game_rules(_summary(mode, True), sid)
    _waiting.setdefault(key, set()).add(sid)
    if _building.get(key) != source:
        _build(mode, source)


def _finish(mode, source, page=None, note=None):
    if _building.get(mode.key) == source:
        del _building[mode.key]
    if page is None:
        _failed[mode.key] = (source, note, time.monotonic())
    for sid in _waiting.pop(mode.key, ()):     # (one that has left gets nothing)
        web_server.push_party_game_rules(_sendable(mode, page) if page else _summary(mode, False, note), sid)


def _draft(mode, settings, snapshot, args):
    """A lobby nobody will play, and an off-screen board fetching its covers (on the worker); or why there's none."""
    cards = mode.build_deck(snapshot, *args)
    minimum, size = mode.minimum(settings), mode.count(cards)
    if size < minimum:
        return f"This playlist is too small for it: it needs at least {minimum} {mode.requirement}."
    game = mode.make_game(cards, settings)
    view = game.view(time.monotonic())
    stage = mode.session_type.STAGE(HEADLESS)
    mode.session_type.prepare_rules_pictures(stage, game)
    stage.preload(stage._cover_cards(view))
    return view, stage


def _build(mode, source):
    """Make a game's pictures: the deck and covers on the worker, the drawing on the app's thread (the boards share
    its colours)."""
    _building[mode.key] = source
    settings = mode.settings
    try:
        from _app_scripts.queue_round.party_session import playlist_source
        job = _worker.submit(_draft, mode, settings, playlist_source(), mode.deck_args())
    except Exception:
        log_exception(f"Party rules: starting {mode.key}'s pictures failed")
        _finish(mode, source)
        return
    root = state.widgets.root

    def drafted():
        if not job.done():
            root.after(POLL_MS, drafted)
            return
        try:
            made = job.result()
        except Exception:
            log_exception(f"Party rules: {mode.key}'s lobby couldn't be made")
            _finish(mode, source)
            return
        if isinstance(made, str):
            _finish(mode, source, note=made)
            return
        view, stage = made
        deadline = time.monotonic() + COVER_WAIT

        def covered():
            if stage.covers_loaded(view) is None and time.monotonic() < deadline:
                root.after(POLL_MS, covered)
                return
            try:
                rules = stage.lobby_rules(view)
                page = None
                if rules is not None:
                    page = _store(mode.key, source, party_lobby.page_rules(view, rules),
                                  party_lobby.page_pictures(stage, rules))
            except Exception:
                log_exception(f"Party rules: drawing {mode.key}'s pictures failed")
                page = None
            finally:
                stage.workers.shutdown(wait=False, cancel_futures=True)
            _finish(mode, source, page)

        covered()

    drafted()


def _on_app_thread(function, *args):
    def run():
        try:
            function(*args)
        except Exception:
            log_exception("Party rules: a request failed")
    state.widgets.root.after(0, run)


def _send_catalog(sid):
    web_server.push_party_games(catalog(), sid)


def hooks():
    """For web_server.set_party_games_hooks: the requests come on the server's thread and run on the app's."""
    return {"catalog": lambda sid: _on_app_thread(_send_catalog, sid),
            "rules": lambda key, sid: _on_app_thread(request, key, sid)}
