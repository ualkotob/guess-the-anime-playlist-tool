"""Bingo cards during regular themes: the rules (bingo_cards_game) wired into playback, the player page, the
scoreboard, the session log and the screen. Off unless the Bingo settings turn it on.

- A regular theme starting (transport's session log hook) opens it for picks. A lightning round, a party game or a
  theme with no details closes it, and its picks go.
- The title popup showing checks the picks; a finished card scores, shows in the screen's corner with the room
  applauding, and its player gets a new card.
- Cards are made from the playing playlist's squares, measured on a worker as party Bingo's are, and saved by name
  in scoreboard_data/bingo_cards.json.
"""

import json
import os
import random
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from core.app_logging import log_exception
from core.game_state import state
from _app_scripts.queue_round.bingo_cards_game import REVEAL, THEME, Cards

STORE = os.path.join("scoreboard_data", "bingo_cards.json")

_cards = Cards(rng=random.Random())
_lock = threading.RLock()       # the cards are read and changed on the server's threads too (joins and picks)
_loaded = False
_catalog_for = None             # the playlist the catalog was measured on (_playlist_key), or the one being
_building = False
_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="bingo-cards")
_party = False                  # a party game is on: cards are hidden
_was_on = False                 # the last state pushed, so turning the setting off clears every page once


# ── settings ──────────────────────────────────────────────────────────────
def enabled():
    from _app_scripts.queue_round import bingo
    return bool(bingo.MODE.settings.cards)


def _bonus():
    from _app_scripts.queue_round import bingo
    return int(bingo.MODE.settings.card_bonus)


def settings_changed():
    """The Bingo settings were applied: turn cards on or off on every page."""
    global _was_on
    if enabled():
        _load()
        _measure_playlist()
        _was_on = True
        push_all()
    elif _was_on:
        _was_on = False
        with _lock:
            _cards.close_theme()
        push_all()


def set_enabled(on):
    """Turn Bingo cards on or off (the Toggles menu, the web host page or the Bingo settings). Off only hides them:
    every card stays saved for when they're back on."""
    from dataclasses import replace

    from _app_scripts.bonus import answers as bonus_answers
    from _app_scripts.data import config_io
    from _app_scripts.queue_round import bingo

    if bool(on) == enabled():
        return
    bingo.MODE.settings = replace(bingo.MODE.settings, cards=bool(on))
    config_io.save_config()
    settings_changed()
    bonus_answers._push_web_toggles()


def toggle():
    set_enabled(not enabled())


def confirm_score():
    """The menu's Score Cards, after a yes."""
    from tkinter import messagebox
    if messagebox.askyesno("Bingo Cards", "Score every Bingo card on the player page (1 point for every 2 filled squares) "
                                          "and give everyone a new card?", parent=state.widgets.root):
        score_all()


def confirm_clear():
    """The menu's Clear Cards, after a yes."""
    from tkinter import messagebox
    if messagebox.askyesno("Bingo Cards", "Clear every Bingo card with no points? Everyone gets a new card.",
                           parent=state.widgets.root):
        clear_all()


# ── saving ────────────────────────────────────────────────────────────────
def _load():
    global _loaded
    if _loaded:
        return
    _loaded = True
    try:
        with open(STORE, "r", encoding="utf-8") as file:
            raw = json.load(file)
    except FileNotFoundError:
        return
    except (OSError, ValueError):
        log_exception("Bingo cards couldn't be read; everyone gets a new card")
        return
    with _lock:
        _cards.load_json(raw)


def save():
    with _lock:
        if not _cards.dirty:
            return
        raw = _cards.to_json()
        _cards.dirty = False
    try:
        os.makedirs(os.path.dirname(STORE), exist_ok=True)
        temporary = STORE + ".tmp"
        with open(temporary, "w", encoding="utf-8") as file:
            json.dump(raw, file, ensure_ascii=False)
        os.replace(temporary, STORE)
    except OSError:
        log_exception("Bingo cards couldn't be saved")


# ── the playlist's squares ────────────────────────────────────────────────
def _playlist_key():
    playlist = state.metadata.playlist or {}
    return (playlist.get("name"), len(playlist.get("playlist") or ()), bool(playlist.get("infinite")),
            playlist.get("difficulty"))


def _measure_playlist():
    """Measure the playing playlist's squares for new cards, on the worker (read on the main thread)."""
    global _catalog_for, _building
    key = _playlist_key()
    if key == _catalog_for:
        return
    from _app_scripts.queue_round import bingo, party_session

    _catalog_for, _building = key, True
    source, ranges, year = party_session.playlist_source(), party_session.difficulty_ranges(), date.today().year

    def work():
        try:
            pool = bingo._build_deck(source, ranges, year)
        except Exception:
            log_exception("Bingo cards couldn't measure the playlist")
            pool = None
        _after(lambda: _measured(key, pool))

    _worker.submit(work)


def _measured(key, pool):
    global _building
    if key != _catalog_for:
        return              # the playlist changed again while this one was measured
    _building = False
    with _lock:
        _cards.catalog = pool.catalog if pool is not None and pool.catalog.squares else None
    if enabled():
        push_all()          # players waiting for a card get one


def _after(fn, ms=0):
    root = getattr(state.widgets, "root", None)
    if root is None:
        fn()
    else:
        root.after(ms, fn)


# ── playback ──────────────────────────────────────────────────────────────
def theme_started(currently_playing, light_mode, fixed_lightning=False):
    """A theme started playing (transport's session log hook, on the main thread)."""
    if not enabled():
        return
    _load()
    _measure_playlist()
    data = currently_playing.get("data")
    regular = (currently_playing.get("type", "theme") == "theme" and not light_mode and not fixed_lightning
               and isinstance(data, dict) and (data.get("mal") or data.get("mal_id")))
    with _lock:
        if not regular:
            changed = _cards.close_theme()
        else:
            changed = _cards.open_theme(currently_playing.get("filename") or str(data.get("mal")),
                                        _facts(data), _title(data))
    if changed:
        push_all()


def _facts(data):
    from _app_scripts.queue_round import party_session
    from _app_scripts.queue_round.bingo_board import facts_of

    anilist_id = data.get("anilist")
    anilist = state.metadata.anilist_metadata.get(str(anilist_id)) if anilist_id else None
    return facts_of(data, anilist, party_session.year_of(data))


def _title(data):
    from _app_scripts.file.metadata import metadata_display
    return metadata_display.get_display_title(data)


def title_revealed():
    """The title popup went up (on the main thread): check the open theme's picks."""
    if not enabled():
        return
    with _lock:
        if _cards.phase != THEME:
            return
        _cards.bonus = _bonus()
        results = _cards.reveal(set(_present()))
        title = _cards.title
    finished = [result for result in results if result.finished is not None]
    _score(finished)
    _log_theme(title, results)
    push_all()
    if finished:
        _show(finished)
    save()


def party_changed(active):
    """A party game started or ended (web_server.set_party_game): cards hide while it plays."""
    global _party
    if active == _party:
        return
    _party = active
    if active:
        with _lock:
            _cards.close_theme()
    if enabled():
        _after(push_all)


def score_all():
    """The host's Score cards: every player on the page scores 1 for every 2 filled squares, and gets a new card. Returns
    how many cards scored."""
    if not enabled():
        return 0
    _load()
    with _lock:
        scored = _cards.score_all(set(_present()))
    from _app_scripts.file import scoreboard_control
    from _app_scripts.queue_round.party_session import board_name, log_entry

    for name, _card, points in scored:
        scoreboard_control.send_score(board_name(name), points)
    log_entry({"type": "bingo_cards_scored",
               "cards": [{"name": name, "number": card.number, "filled": len(card.filled), "points": points}
                         for name, card, points in scored]})
    push_all()
    save()
    return len(scored)


def clear_all():
    """The host's Clear cards: every saved card goes, with no points (players who aren't here too); everyone gets a
    new card. Returns how many cards were cleared."""
    _load()
    with _lock:
        cleared = _cards.clear_all()
    from _app_scripts.queue_round.party_session import log_entry
    log_entry({"type": "bingo_cards_cleared", "cards": cleared})
    push_all()
    save()
    return cleared


def _score(finished):
    from _app_scripts.file import scoreboard_control
    from _app_scripts.queue_round.party_session import board_name, log_entry

    for result in finished:
        card = result.finished
        scoreboard_control.send_score(board_name(result.name), result.points)
        log_entry({"type": "bingo_cards_finish", "name": result.name, "number": card.number,
                   "themes": card.themes, "filled": len(card.filled), "points": result.points,
                   "line": [card.squares[cell].text if card.squares[cell] else "WILD"
                            for cell in _line_cells(card)]})


def _line_cells(card):
    from _app_scripts.queue_round.bingo_board import LINES
    lines = card.lines()
    return LINES[lines[0]] if lines else ()


def _log_theme(title, results):
    from _app_scripts.queue_round.bingo_cards_game import MID
    from _app_scripts.queue_round.party_session import log_entry

    picks = []
    for result in results:
        if result.cell is None:
            continue
        card = result.finished or _cards.cards.get(result.name)
        square = "WILD" if result.cell == MID else card.squares[result.cell].text if card else "?"
        picks.append({"name": result.name, "square": square, "outcome": result.outcome})
    if picks:
        log_entry({"type": "bingo_cards_theme", "anime": title, "picks": picks})


# ── the player page ───────────────────────────────────────────────────────
def _present():
    from _app_scripts.file.web_server import web_server
    return web_server.bingo_card_names()


def view_for(name):
    """A player's card view, or None when cards are off."""
    if not enabled():
        return None
    if _party:
        return {"on": True, "hidden": True}
    with _lock:
        _cards.bonus = _bonus()
        view = _cards.view(name, made=_catalog_for is not None and not _building)
    view["color"] = _color(name)
    try:
        from _app_scripts.queue_round import bingo_cards_rules
        view["rules_image"] = bingo_cards_rules.address()       # drawn once; the page loads it when Rules opens
    except Exception:
        log_exception("Bingo cards: the rules pictures failed")
    return view


def _color(name):
    """The player's colours as hex, saved or derived from their name, as the scoreboard and the screen show them
    (the page can't derive them itself)."""
    from PIL import ImageColor

    from _app_scripts.file import player_colors
    from _app_scripts.file.web_server import web_server

    def parse(value):           # no Tk: this runs on the web server's threads too
        try:
            return ImageColor.getrgb(value)[:3]
        except (ValueError, TypeError, AttributeError):
            return None

    background, text = player_colors.resolve(name, web_server.player_colors(), parse)
    return {"bg": "#%02x%02x%02x" % tuple(background), "text": "#%02x%02x%02x" % tuple(text)}


def push_all():
    from _app_scripts.file.web_server import web_server

    if not web_server.is_running():
        return
    names = set(web_server.bingo_card_names())
    for name in names:
        web_server.push_bingo_card(name, view_for(name) or {"on": False})
    save()


def player_joined(name):
    """A player named themselves on the page (the server's thread): their card, or None when cards are off."""
    if not enabled():
        return None
    _load()
    if _catalog_for is None:
        _after(_measure_playlist)       # the first player before the first theme: measure the playlist now
    return view_for(name)


def player_picked(name, token, cell):
    """A player tapped a square (the server's thread): their new view if the pick took, else None."""
    if not enabled() or _party:
        return None
    with _lock:
        if not _cards.pick(name, token, cell):
            return None
    return view_for(name)


# ── the screen ────────────────────────────────────────────────────────────
def _show(finished):
    try:
        from _app_scripts.queue_round import bingo_cards_screen
        bingo_cards_screen.show([(result.name, result.finished, result.points) for result in finished])
    except Exception:
        log_exception("Bingo cards: the finished card couldn't be shown")


def hooks():
    """What the web server calls: joins, picks and party games."""
    return {"joined": player_joined, "picked": player_picked, "party": party_changed}
