"""web_server.py — Live audience answer submission for Guess The Anime.

Players open the public URL on any device and submit answers in real time.
The host's Python app polls get_answers() to print/display submitted answers.

Quick start:
  1. Start one of the web servers from the File menu:
     - own: the host's own Cloudflare tunnel or ngrok domain (WEB_SERVER_ENABLED starts it with the app).
     - quick: a Cloudflare quick tunnel. No setup, and a new random link each time.
     - local: no tunnel, so only devices on the same network can join.
  2. Players open the link, enter their name, and submit answers.
"""

import gzip
import itertools
import json
import logging
import os
import queue
import re
import socket
import threading
import time
from collections import deque
from functools import lru_cache

from _app_scripts.utils import color_to_rgb
from core.app_logging import log_exception

logging.getLogger('werkzeug').setLevel(logging.ERROR)
logging.getLogger('flask.app').setLevel(logging.ERROR)

try:
    from flask import Flask, render_template_string
    from flask_socketio import SocketIO, emit, disconnect
    from werkzeug.serving import ThreadedWSGIServer
    # Explicit imports so PyInstaller bundles the threading backend.
    import simple_websocket  # noqa: F401
    import engineio.async_drivers.threading  # noqa: F401
    FLASK_AVAILABLE = True
except ImportError:
    FLASK_AVAILABLE = False
    print("[Web Server] Web server dependencies unavailable. Run: pip install flask flask-socketio")


if FLASK_AVAILABLE:
    class _WebListener(ThreadedWSGIServer):
        """Track accepted sockets so stopping also closes open WebSockets."""

        def __init__(self, host, port, app):
            self._connections = set()
            self._connections_lock = threading.Lock()
            super().__init__(host, port, app)

        def get_request(self):
            connection, address = super().get_request()
            with self._connections_lock:
                self._connections.add(connection)
            return connection, address

        def close_request(self, connection):
            with self._connections_lock:
                self._connections.discard(connection)
            super().close_request(connection)

        def close_connections(self):
            with self._connections_lock:
                connections = tuple(self._connections)
            for connection in connections:
                try:
                    connection.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

# ---------------------------------------------------------------------------
# Tunnel availability (found at import time in web_tunnels; cloudflared can be downloaded later)
# ---------------------------------------------------------------------------
from _app_scripts.file.web_server import web_tunnels


def ngrok_available():
    """Whether ngrok is on this PC (its setting needs it)."""
    return web_tunnels.ngrok_available()


def cloudflared_available():
    """Whether cloudflared is on this PC (quick tunnels and the Cloudflare tunnel settings need it)."""
    return web_tunnels.cloudflared_available()

# ---------------------------------------------------------------------------
# Internal state
# ---------------------------------------------------------------------------
_app = None
_socketio = None
_answer_queue = queue.Queue()
_removal_queue = queue.Queue()  # {name, answer} removed by host (answer None = all of name's)
_emoji_queue = queue.Queue()    # (name, emoji) tuples sent by players
_served_queue = queue.Queue()   # names of players who were served the current question
_current_question = None   # dict pushed to newly-connecting clients
_taken_years:  set = set()   # years already submitted in the current year-round
_taken_scores: set = set()   # scores already submitted in the current drum-round
_taken_ranks:  set = set()   # ranks already submitted in the current rank-round
_host_password: str = ''        # password that grants host-view access
_host_sids: set = set()         # connected socket SIDs granted host access
_playback_watchers: set = set()  # host sockets whose playback controls are visible
_submitted_answers: list = []   # answers collected for the current question
_host_messages: list = []       # host/player message thread entries
_current_rules: dict = {}       # rules header+body shown on the waiting screen
_connected_players: dict = {}   # sid → player name
_party_connections = {}
_party_actions = queue.Queue(maxsize=512)
_party_game = None
_party_search = None    # a game's own anime search (Safe Bet's namer): (seat key, query) -> result views
_party_card_info = None     # a game's card details for one player, on request (Abridged's synopses): (seat key, id) -> dict
_party_images = {}      # token -> JPEG or WebP bytes a party game made (Fake Title's censored covers, the rules' pictures), at /party_image/<token>
_party_ink_watchers: set = set()    # sids showing Fan Art's drawing on the player page (it's on the TV)
_book_images = {}       # token -> WebP bytes for browsing the party games (party_rules_book), kept across games
_party_games_hooks = None   # the party games to browse: {catalog(sid), rules(key, sid)} (party_rules_book.hooks())
_player_meta: dict = {}         # sid → name, IP and join information
_player_join_order = itertools.count()
_submitted_sids: set = set()    # SIDs that submitted in the current question
_shadow_kicked_ips: set = set()  # IPs whose answers are silently discarded (kick)
_shadow_kicked_players: dict = {}  # name → IP for host unban display
_banned_names: set = set()    # names whose answers are silently discarded (name ban)
_emoji_disabled_names: set = set()  # names whose emoji reactions are silently discarded
_message_blocked_names: set = set()  # names whose player->host messages are silently hidden
_message_notifications_blocked_names: set = set()  # names whose messages do not toast/chime hosts
_ip_bans: dict = {}  # banned sid → player metadata retained for the host's Unban row
_emoji_events_by_name: dict = {}   # name -> deque[timestamp]
_emoji_timeout_until: dict = {}    # name -> epoch seconds when timeout ends
_emoji_offense_level: dict = {}    # name -> escalating timeout level
_emoji_last_offense: dict = {}     # name -> epoch seconds of last offense

# Emoji anti-spam settings
_EMOJI_WINDOW_SECONDS = 10.0
_EMOJI_TIMEOUT_THRESHOLD = 50       # >50 in window triggers timeout
_EMOJI_WARN_THRESHOLD = 24          # optional warning threshold
_EMOJI_BURST_WINDOW_SECONDS = 1
_EMOJI_BURST_THRESHOLD = 10         # >=10 in 1s triggers short timeout
_EMOJI_BASE_TIMEOUT_SECONDS = 5.0
_EMOJI_REPEAT_MULTIPLIER = 1.1
_EMOJI_MAX_TIMEOUT_SECONDS = 180.0
_EMOJI_REPEAT_DECAY_SECONDS = 600.0

# Buzzer state
_buzzer_open: bool = False
_buzzer_locked: bool = False
_buzzer_opened_at_ms: int | None = None
_buzzer_disabled_names: set[str] = set()
_buzzer_multi_buzz: bool = False      # when True, players may buzz again once served
_BUZZ_REBUZZ_COOLDOWN_MS = 2000       # multi-buzz: minimum gap between one player's buzzes
_buzz_lock = threading.Lock()         # guards the buzz gate and the pending/cooldown maps
_buzz_callback_lock = threading.Lock()  # serializes host notifications without holding _buzz_lock
_buzz_callback_queue = deque()       # accepted (rank, name, buzz_id) in server order
_buzz_ids = itertools.count(1)        # unique id per accepted buzz; never reused
_buzz_pending: dict[str, int] = {}    # name → id of the buzz the host has not served yet
_buzz_last_press_ms: dict[str, int] = {}  # name → wall-clock ms of the last accepted buzz
_ngrok_process = None
_cloudflared_process = None
_quick_tunnel = None            # web_tunnels.QuickTunnel while the server uses one
_server_mode = ''               # 'own', 'quick' or 'local' while the server runs
_server_listener = None
_server_thread = None
_server_lock = threading.Lock()
_titles_provider = None         # callable() → list[str]; set by main app
_player_names_provider = None   # callable() → list[str]; set by main app
_session_player_names: list | None = None
_player_colors: dict = {}       # name → {bg: str, text: str}; in-memory color state
_color_cmd_lock = threading.Lock()  # guards scoreboard_color_commands.json writes
_SCOREBOARD_DATA = 'scoreboard_data'
_session_history = ((), 'session_history.txt')  # text lines and download filename
_timer_state: dict = {}    # {seconds, paused} while a timer is active; empty = no timer
_current_metadata: dict = {}  # latest currently-playing metadata; pushed to host clients
_info_public: bool = False    # when True, metadata button is shown to all clients
_party_public_metadata: dict = {}  # most recent anime publicly revealed in the active party game
_metadata_lock = threading.Lock()
_playback_state: dict = {}    # {current_ms, length_ms, playing} pushed to host clients
_up_next: dict = {}           # up-next track info; pushed to host clients
_current_marks: dict = {}     # {tagged, favorited, blind, peek, mute_peek} for current theme
_current_toggles: dict = {}   # {blind, peek, mute, censors, shortcuts, dock, censor_count}
_current_scores: dict | None = None  # latest live scoreboard snapshot
_host_action_callback = None  # callable(action, data) set by main app for remote control
_on_buzz_callback = None       # callable(rank: int, name: str, buzz_id: int) called when a player buzzes in
_on_buzzer_reset_callback = None  # callable() clears host-side buzzer timers/popups
_on_skip_grant_callback = None # callable(name: str) called when skip grant changes (empty = cleared)
_bingo_cards_hooks = None      # Bingo cards during themes: {joined, picked, party} (bingo_cards.hooks())
_on_skip_decline_callback = None # callable(name: str, declined: bool); empty name clears all
_on_vote_skip_changed_callback = None # callable(name: str, voted: bool); empty name clears all
_on_vote_skip_passed_callback = None # callable() when a strict majority votes to skip
_on_buzzer_lock_callback = None # callable(name: str, locked: bool) for per-player buzzer locks
_pending_selections: dict = {}  # name → answer; silently tracks current selection before submit
_skip_grant_player: str = ''  # name of the player currently granted a skip (empty = none)
_skip_declined_players: set[str] = set()  # retained for the current question
_vote_skip_enabled: bool = False
_vote_skip_open: bool = False
_vote_skip_resolved: bool = False
_vote_skip_epoch: int = 0
_vote_skip_votes: set[str] = set()
_vote_skip_lock = threading.RLock()

public_url = None          # Readable from main app after start()


def get_url():
    """The address players open to join: '' while the server is stopped or a quick tunnel is getting its
    link. Without a tunnel, or after a quick tunnel failed, it's this PC's address on the network."""
    listener = _server_listener
    if listener is None:
        return ""
    if public_url:
        return public_url
    tunnel = _quick_tunnel
    if tunnel is not None and not tunnel.failed:
        return ""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(0)
            s.connect(("8.8.8.8", 80))  # doesn't send data; just determines the outgoing interface
            ip = s.getsockname()[0]
    except OSError:
        ip = "localhost"
    return f"http://{ip}:{listener.port}"


def this_pc_url():
    """The address for a browser on this PC, or '' while the server is stopped."""
    listener = _server_listener
    return f"http://localhost:{listener.port}" if listener is not None else ""


def _real_client_ip(environ) -> str | None:
    """Return the originating client's IP, seeing through the ngrok/Cloudflare tunnel.

    Every tunnelled connection reaches Flask from 127.0.0.1 (the local end of the
    tunnel), so REMOTE_ADDR is identical for all players — banning one IP would ban
    everyone. The real client IP is carried in a forwarding header instead:
    Cloudflare sets CF-Connecting-IP; ngrok and generic proxies set X-Forwarded-For
    (the leftmost entry is the original client). Falls back to REMOTE_ADDR for the
    no-tunnel local case.
    """
    if not environ:
        return None
    cf = environ.get('HTTP_CF_CONNECTING_IP')
    if cf:
        return cf.strip()
    xff = environ.get('HTTP_X_FORWARDED_FOR')
    if xff:
        # "client, proxy1, proxy2" — leftmost is the originating client
        first = xff.split(',')[0].strip()
        if first:
            return first
    return environ.get('REMOTE_ADDR')


def _req_client_ip(req) -> str | None:
    """Real client IP for the current Flask/SocketIO request (see _real_client_ip)."""
    try:
        return _real_client_ip(req.environ)
    except Exception:
        return getattr(req, 'remote_addr', None)


def _sid_client_ip(sid) -> str | None:
    """Real client IP for a given Socket.IO sid (see _real_client_ip)."""
    try:
        return _real_client_ip(_socketio.server.get_environ(sid))
    except Exception:
        return None


def _get_emoji_status(name: str) -> dict:
  """Return emoji moderation status for a player name."""
  now = time.time()
  until = float(_emoji_timeout_until.get(name, 0.0) or 0.0)
  remaining = max(0.0, until - now)
  return {
    'name': name,
    'muted': bool(name in _emoji_disabled_names),
    'timed_out': remaining > 0.0,
    'timeout_until': until,
    'remaining_ms': int(remaining * 1000),
  }


def _emit_emoji_status_for_name(name: str):
  """Emit current emoji moderation status to all connected clients with this player name."""
  if not FLASK_AVAILABLE or _socketio is None or not name:
    return
  payload = _get_emoji_status(name)
  for sid, pname in list(_connected_players.items()):
    if pname == name:
      try:
        _socketio.emit('emoji_status', payload, to=sid)
      except Exception:
        pass


def _apply_emoji_timeout(name: str, short: bool = False) -> float:
  """Apply progressive timeout for a player and return duration seconds."""
  now = time.time()
  lvl = int(_emoji_offense_level.get(name, 0) or 0)
  last = float(_emoji_last_offense.get(name, 0.0) or 0.0)
  # Decay offense after a long quiet period.
  if lvl > 0 and last > 0 and (now - last) > _EMOJI_REPEAT_DECAY_SECONDS:
    lvl = max(0, lvl - 1)
  lvl += 1
  _emoji_offense_level[name] = lvl
  _emoji_last_offense[name] = now

  if short:
    duration = min(_EMOJI_MAX_TIMEOUT_SECONDS, 8.0)
  else:
    duration = min(_EMOJI_MAX_TIMEOUT_SECONDS, _EMOJI_BASE_TIMEOUT_SECONDS * (_EMOJI_REPEAT_MULTIPLIER ** (lvl - 1)))
  _emoji_timeout_until[name] = now + duration
  return duration


def _emit_buzzer_state(to_sid: str = None):
  """Emit current buzzer state to clients (optionally one sid)."""
  if not FLASK_AVAILABLE or _socketio is None:
    return
  order = []
  if _current_question and _current_question.get('buzzer_only'):
    order = [{'name': str(a.get('name', ''))} for a in list(_submitted_answers)]
  with _buzz_lock:
    pending_names = sorted(_buzz_pending)
  payload = {
    'open': bool(_buzzer_open),
    'locked': bool(_buzzer_locked),
    'order': order,
    'disabled_names': sorted(_buzzer_disabled_names),
    'multi_buzz': bool(_buzzer_multi_buzz),
    'pending_names': pending_names,
    'rebuzz_cooldown_ms': _BUZZ_REBUZZ_COOLDOWN_MS,
  }
  if to_sid:
    _socketio.emit('buzzer_state', payload, to=to_sid)
  else:
    _socketio.emit('buzzer_state', payload)


def _visible_messages_for(name: str) -> list:
  """Messages a given player should see: their own to-host messages plus
  host messages addressed to them (or broadcast to all)."""
  out = []
  for m in _host_messages:
    if m.get('sender') == 'host':
      to = m.get('to', '')
      if to in ('', 'all') or to == name:
        out.append(m)
    elif m.get('name', '') == name:
      out.append(m)
  return out

def _host_visible_messages() -> list:
  """Messages visible to hosts after per-player message blocks."""
  out = []
  for m in _host_messages:
    if m.get('sender') != 'host' and m.get('name', '') in _message_blocked_names:
      continue
    out.append(m)
  return out

def _emit_host_messages(to_sid: str = None):
  """Emit message-thread entries.

  Host clients get the full inbox; each player gets only the messages
  visible to them (their own + host replies addressed to them or all).
  """
  if not FLASK_AVAILABLE or _socketio is None:
    return
  if to_sid:
    if to_sid in _host_sids:
      _socketio.emit('host_messages_update', {'messages': _host_visible_messages()}, to=to_sid)
    else:
      name = _connected_players.get(to_sid, '')
      _socketio.emit('host_messages_update', {'messages': _visible_messages_for(name)}, to=to_sid)
    return
  full = {'messages': _host_visible_messages()}
  for sid in list(_host_sids):
    _socketio.emit('host_messages_update', full, to=sid)
  for sid, name in list(_connected_players.items()):
    if sid in _host_sids:
      continue
    _socketio.emit('host_messages_update', {'messages': _visible_messages_for(name)}, to=sid)


def _emit_host_message_toast(entry: dict):
  """Emit a live toast event for a new message.

  Player→host messages toast to host clients; host→player replies toast to
  the targeted player(s) (or all players when broadcast)."""
  if not FLASK_AVAILABLE or _socketio is None:
    return
  payload = dict(entry or {})
  if payload.get('sender') == 'host':
    to = payload.get('to', '')
    for sid, name in list(_connected_players.items()):
      if sid in _host_sids:
        continue
      if to in ('', 'all') or to == name:
        _socketio.emit('host_message_toast', payload, to=sid)
  else:
    if payload.get('name', '') in _message_notifications_blocked_names:
      return
    for sid in list(_host_sids):
      _socketio.emit('host_message_toast', payload, to=sid)


def _emit_peer_answers_update():
  """Emit peer answer list.

  Normal rounds: only to players who already submitted.
  Buzzer rounds: to everyone (host excluded; host has answer_update panel).
  """
  if not FLASK_AVAILABLE or _socketio is None:
    return
  payload = {'answers': list(_submitted_answers)}
  if _current_question and _current_question.get('buzzer_only'):
    for sid in list(_connected_players.keys()):
      if sid not in _host_sids:
        _socketio.emit('peer_answers_update', payload, to=sid)
  else:
    for sid in list(_submitted_sids):
      _socketio.emit('peer_answers_update', payload, to=sid)


def _clear_buzz_pending():
  """Forget outstanding buzzes and cooldowns so every player may buzz again."""
  with _buzz_lock:
    _buzz_pending.clear()
    _buzz_last_press_ms.clear()
    _buzz_callback_queue.clear()


def _reset_buzzer(open_after_reset: bool = False):
  """Reset buzzer order and state; optionally open immediately."""
  global _buzzer_open, _buzzer_locked, _buzzer_opened_at_ms
  _buzzer_open = bool(open_after_reset)
  _buzzer_locked = False
  _buzzer_opened_at_ms = int(time.time() * 1000) if _buzzer_open else None
  _clear_buzz_pending()
  if _on_buzzer_reset_callback is not None:
    try:
      _on_buzzer_reset_callback()
    except Exception:
      pass


def control_buzzer(cmd: str) -> bool:
  """Apply a buzzer command and broadcast updated state.

  Supported commands: lock (toggle), reset.
  Returns True if a command was applied.
  """
  global _buzzer_open, _buzzer_locked, _buzzer_opened_at_ms
  global _submitted_answers, _submitted_sids, _pending_selections
  c = str(cmd or '').strip().lower()
  is_buzzer_round = bool(_current_question and _current_question.get('buzzer_only'))

  if c in ('lock', 'toggle_lock'):
    if not is_buzzer_round:
      return False
    _buzzer_open = True
    _buzzer_locked = not _buzzer_locked
    _buzzer_opened_at_ms = None if _buzzer_locked else int(time.time() * 1000)
  elif c == 'reset':
    if not is_buzzer_round:
      return False
    _submitted_answers = []
    _submitted_sids = set()
    _pending_selections = {}
    _clear_buzz_pending()
    if _buzzer_open and not _buzzer_locked:
      _buzzer_opened_at_ms = int(time.time() * 1000)
    _broadcast_players_update()
    _emit_peer_answers_update()
    if _host_sids:
      for sid in list(_host_sids):
        _socketio.emit('answer_update', {'answers': list(_submitted_answers)}, to=sid)
    if _on_buzzer_reset_callback is not None:
      try:
        _on_buzzer_reset_callback()
      except Exception:
        pass
  elif c == 'open':
    if not is_buzzer_round:
      return False
    _reset_buzzer(open_after_reset=True)
    _submitted_answers = []
    _submitted_sids = set()
    _pending_selections = {}
    _broadcast_players_update()
    _emit_peer_answers_update()
    if _host_sids:
      for sid in list(_host_sids):
        _socketio.emit('answer_update', {'answers': list(_submitted_answers)}, to=sid)
  else:
    return False
  _emit_buzzer_state()
  return True


def buzzer_is_locked() -> bool:
  return bool(_buzzer_locked)


def set_multi_buzz(enabled: bool):
  """Allow players to buzz again once their previous buzz has been served."""
  global _buzzer_multi_buzz
  enabled = bool(enabled)
  if enabled == _buzzer_multi_buzz:
    return
  _buzzer_multi_buzz = enabled
  _emit_buzzer_state()


def _accept_buzz(name: str, now_ms: int):
  """Apply the per-player buzz gate and record an accepted buzz.

  Returns (rank, answer, buzz_id), or None when the player may not buzz now.
  Open/lock/per-player-lock checks are the caller's job.
  """
  with _buzz_lock:
    if _buzzer_multi_buzz:
      # Multi-buzz: one unserved buzz per player, plus a cooldown against double-taps.
      if name in _buzz_pending:
        return None
      last_ms = _buzz_last_press_ms.get(name)
      if last_ms is not None and now_ms - last_ms < _BUZZ_REBUZZ_COOLDOWN_MS:
        return None
    elif any(item.get('name') == name for item in _submitted_answers):
      # One buzz per player per open/reset cycle.
      return None
    buzz_id = next(_buzz_ids)
    _buzz_pending[name] = buzz_id
    _buzz_last_press_ms[name] = now_ms
    rank = len(_submitted_answers) + 1
    base_ms = _buzzer_opened_at_ms if isinstance(_buzzer_opened_at_ms, int) else now_ms
    elapsed_ms = max(0, now_ms - base_ms)
    answer = f"[#{rank}] {elapsed_ms} ms"
    _submitted_answers.append({'name': name, 'answer': answer})
    if _on_buzz_callback is not None:
      _buzz_callback_queue.append((rank, name, buzz_id))
  return rank, answer, buzz_id


def _dispatch_buzz_callbacks():
  """Notify the host in acceptance order, even when handlers finish out of order."""
  with _buzz_callback_lock:
    while True:
      with _buzz_lock:
        if not _buzz_callback_queue:
          return
        rank, name, buzz_id = _buzz_callback_queue.popleft()
        if _buzz_pending.get(name) != buzz_id:
          continue
      # The callback may release a buzz or wait for Tk, so it must run outside
      # the state lock. The separate dispatch lock preserves notification order.
      if _on_buzz_callback is not None:
        try:
          _on_buzz_callback(rank, name, buzz_id)
        except Exception:
          pass


def release_buzz(name: str, buzz_id: int):
  """Mark a player's buzz as served so multi-buzz lets them buzz again.

  The id must match the player's current pending buzz, so a late release for a
  buzz that a reset already cleared can't free a newer one.
  """
  with _buzz_lock:
    if _buzz_pending.get(name) != buzz_id:
      return
    del _buzz_pending[name]
  _emit_buzzer_state()


def set_player_buzzer_disabled(name: str, disabled: bool) -> bool:
  name = str(name or '').strip()
  if not name:
    return False
  before = name in _buzzer_disabled_names
  if disabled:
    _buzzer_disabled_names.add(name)
  else:
    _buzzer_disabled_names.discard(name)
  after = name in _buzzer_disabled_names
  if before == after:
    return after
  _broadcast_players_update()
  _emit_buzzer_state()
  if _on_buzzer_lock_callback is not None:
    try:
      _on_buzzer_lock_callback(name, after)
    except Exception:
      pass
  return after


def toggle_player_buzzer_disabled(name: str) -> bool:
  name = str(name or '').strip()
  return set_player_buzzer_disabled(name, name not in _buzzer_disabled_names)


def get_buzzer_disabled_names() -> list[str]:
  return sorted(_buzzer_disabled_names)


_PLAYER_COLOR_MATCH_THRESHOLD = 32


def _normalize_hex_color(color: str) -> str:
    color = str(color or '').strip().lower()
    if len(color) == 4 and color.startswith('#'):
        return '#' + ''.join(ch * 2 for ch in color[1:])
    return color


def _color_rgb(color: str) -> tuple[int, int, int] | None:
    color = _normalize_hex_color(color)
    if not color:
        return None
    if len(color) == 7 and color.startswith('#'):
        try:
            return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)
        except ValueError:
            return None
    return color_to_rgb(color)


def _player_colors_too_close(bg: str, text: str) -> bool:
    bg_rgb = _color_rgb(bg)
    text_rgb = _color_rgb(text)
    if not bg_rgb or not text_rgb:
        return _normalize_hex_color(bg) == _normalize_hex_color(text)
    return max(abs(a - b) for a, b in zip(bg_rgb, text_rgb)) <= _PLAYER_COLOR_MATCH_THRESHOLD


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return '#{:02x}{:02x}{:02x}'.format(*rgb)


def _nudge_player_text_color(bg: str, text: str) -> str:
    bg_rgb = _color_rgb(bg)
    text_rgb = _color_rgb(text)
    if not bg_rgb or not text_rgb:
        return text

    target_delta = _PLAYER_COLOR_MATCH_THRESHOLD + 1
    diffs = [text_rgb[i] - bg_rgb[i] for i in range(3)]
    ranked_channels = sorted(range(3), key=lambda i: abs(diffs[i]), reverse=True)

    for idx in ranked_channels:
        direction = 1 if diffs[idx] >= 0 else -1
        target = bg_rgb[idx] + direction * target_delta
        if 0 <= target <= 255:
            nudged = list(text_rgb)
            nudged[idx] = target
            return _rgb_to_hex(tuple(nudged))

    for idx in ranked_channels:
        direction = -1 if diffs[idx] >= 0 else 1
        target = bg_rgb[idx] + direction * target_delta
        if 0 <= target <= 255:
            nudged = list(text_rgb)
            nudged[idx] = target
            return _rgb_to_hex(tuple(nudged))

    return text


def _sanitize_player_colors(bg: str, text: str) -> tuple[str, str]:
    if bg and text and _player_colors_too_close(bg, text):
        text = _nudge_player_text_color(bg, text)
    return bg, text


def _write_color_command(name: str, bg: str, text: str):
    """Append/replace a color command in the shared file so the scoreboard can pick it up."""
    f_path = os.path.join(_SCOREBOARD_DATA, 'scoreboard_color_commands.json')
    with _color_cmd_lock:
        try:
            existing = []
            if os.path.exists(f_path):
                with open(f_path, 'r', encoding='utf-8') as f:
                    existing = json.load(f)
        except Exception:
            existing = []
        existing = [c for c in existing if c.get('name') != name]
        existing.append({'name': name, 'bg': bg, 'text': text})
        try:
            with open(f_path, 'w', encoding='utf-8') as f:
                json.dump(existing, f, ensure_ascii=False)
        except Exception as e:
            print(f"[color cmd] write error: {e}")

# ---------------------------------------------------------------------------
# Mobile-friendly HTML page
# ---------------------------------------------------------------------------
# The full HTML/CSS/JS web client lives in web_client_html.py as a module-level
# string so PyInstaller still bundles it into the single exe (no data files or
# _MEIPASS handling), keeping this file focused on server logic.
from _app_scripts.file.web_server.web_client_html import HTML as _HTML


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def set_titles_provider(fn):
    """Register a callable that returns a list of anime title strings for autocomplete."""
    global _titles_provider
    _titles_provider = fn


def set_player_names_provider(fn):
    """Register a callable that returns the current scoreboard player name list."""
    global _player_names_provider, _session_player_names
    _player_names_provider = fn
    _session_player_names = None


def _get_session_player_names():
    if _session_player_names is not None:
        return _session_player_names
    return _player_names_provider() if _player_names_provider else []


def refresh_player_names():
    """Publish a new autocomplete snapshot at a session or scoreboard boundary."""
    global _session_player_names
    if not _player_names_provider:
        return
    names = _player_names_provider()
    if names == _session_player_names:
        return
    _session_player_names = names
    if FLASK_AVAILABLE and _socketio:
        _socketio.emit('player_names', names)


def set_host_password(password: str):
    """Set the password that grants host-view access on the web client."""
    global _host_password
    _host_password = (password or '').strip()


def flush_pending_selections():
    """Drain _pending_selections into _answer_queue and _submitted_answers without clearing other state.
    Call this before scoring so silent selections are included in the results.
    """
    global _pending_selections, _submitted_answers, _submitted_sids
    if not _pending_selections:
        return
    # Build reverse lookup: name → sid
    name_to_sid = {pname: sid for sid, pname in _connected_players.items()}
    already_submitted = {a['name'] for a in _submitted_answers}
    # Build sets of values already locked in by formal submissions so we can
    # skip auto-submitting duplicate answers on no-repeat question types.
    is_year  = _current_question and 'year'        in _current_question
    is_drum  = _current_question and 'drum'        in _current_question
    is_rank  = _current_question and 'rank_slider' in _current_question
    flush_taken_years  = set(_taken_years)   # claimed so far; grows within this flush
    flush_taken_scores = set(_taken_scores)
    flush_taken_ranks  = set(_taken_ranks)
    new_entries = []
    for name, answer in list(_pending_selections.items()):
        if name not in already_submitted:
            # For no-repeat question types, reject if the value is already taken.
            rejected = False
            if is_year:
                try:
                    yr = int(answer)
                    if yr in flush_taken_years:
                        rejected = True
                    else:
                        flush_taken_years.add(yr)
                except (ValueError, TypeError):
                    pass
            elif is_drum:
                try:
                    sc = float(answer)
                    if sc in flush_taken_scores:
                        rejected = True
                    else:
                        flush_taken_scores.add(sc)
                except (ValueError, TypeError):
                    pass
            elif is_rank:
                try:
                    rk = int(answer)
                    if rk in flush_taken_ranks:
                        rejected = True
                    else:
                        flush_taken_ranks.add(rk)
                except (ValueError, TypeError):
                    pass
            if rejected:
                continue  # don't queue or notify — UI stays unlocked
            entry = {'name': name, 'answer': answer}
            _answer_queue.put(entry)
            _submitted_answers.append(entry)
            new_entries.append(entry)
            # Mark their SID as submitted and tell their client
            player_sid = name_to_sid.get(name)
            if player_sid and _socketio:
                _submitted_sids.add(player_sid)
                _socketio.emit('auto_submitted', {'answer': answer}, to=player_sid)
    _pending_selections = {}
    if new_entries and _socketio:
        _broadcast_players_update()
        _emit_peer_answers_update()
        if _host_sids:
            for sid in list(_host_sids):
                _socketio.emit('answer_update', {'answers': list(_submitted_answers)}, to=sid)


def player_colors():
    """name → {bg, text}: the scoreboard's saved colours, overridden by recent web changes."""
    merged = {}
    try:
        _sc_path = os.path.join(_SCOREBOARD_DATA, 'scoreboard_colors.json')
        if os.path.exists(_sc_path):
            with open(_sc_path, 'r', encoding='utf-8') as _f:
                merged.update(json.load(_f))
    except Exception:
        pass
    merged.update(_player_colors)
    return merged


def push_player_colors():
    """Read scoreboard_colors.json and broadcast player_colors_update to all clients."""
    if not FLASK_AVAILABLE or not _socketio:
        return
    _socketio.emit('player_colors_update', {'colors': player_colors()})


def set_rules_text(header: str, body: str):
    """Set the rules header and body shown on the waiting screen between questions."""
    global _current_rules
    _current_rules = {'header': (header or '').strip(), 'body': (body or '').strip()}
    if FLASK_AVAILABLE and _socketio:
        _socketio.emit('rules_update', _current_rules)


def push_question(title, info='', choices=None, drum=None, stepper=None, tags=None, year=None, tags_max=None, autocomplete=None, rank_slider=None, buzzer_only=False, character_choices=None, character_picks=None):
    """Push a question to all connected browser clients.

    Args:
        title:       Short question text shown prominently.
        info:        Optional extra context shown below title (supports newlines).
        choices:     List of answer strings for multiple-choice. Pass None for other input types.
        drum:        Dict for drum-picker (score): {min, max, step, initial, decimals}.
        stepper:     Dict for stepper: {initial, min, max, steps: [{label, delta}, ...]}.
        tags:        List of tag strings for multi-select chip grid.
        tags_max:    Max number of tags a player may select (= number of correct tags).
        year:        Dict for year picker (decade+ones drums): {min, max, initial}.
        autocomplete: 'anime' to enable anime-title suggestions on the free-text answer.
        buzzer_only: If True, hides answer inputs and shows buzzer-only UI for this question.
    """
    global _current_question
    if not FLASK_AVAILABLE or _socketio is None:
        return
    import time as _time
    global _submitted_answers, _submitted_sids, _pending_selections
    _submitted_answers = []
    _submitted_sids = set()
    _pending_selections = {}
    _broadcast_players_update()
    # Notify scoreboard of all currently-connected players being served this question
    for _name in list(_connected_players.values()):
        if _name not in _shadow_kicked_players and _name not in _banned_names:
            _served_queue.put(_name)
    _current_question = {'title': title, 'info': info, 'choices': choices or [],
                         'qid': str(int(_time.time() * 1000))}
    if drum:
        global _taken_scores
        _taken_scores = set()
        _current_question['drum']         = drum
        _current_question['taken_scores'] = []
    if stepper:           _current_question['stepper']      = stepper
    if rank_slider:
        global _taken_ranks
        _taken_ranks = set()
        _current_question['rank_slider']   = rank_slider
        _current_question['taken_ranks']   = []
    if tags:              _current_question['tags']        = tags
    if tags_max:          _current_question['tags_max']    = tags_max
    if year:
        global _taken_years
        _taken_years = set()
        _current_question['year']        = year
        _current_question['taken_years'] = []
    if autocomplete:        _current_question['autocomplete']       = autocomplete
    if buzzer_only:         _current_question['buzzer_only']        = True
    if character_choices:   _current_question['character_choices']  = character_choices
    if character_picks:     _current_question['character_picks']    = character_picks

    # Reset buzzer each round.
    # Buzzer bonus starts unlocked; other questions keep buzzer closed.
    _reset_buzzer(open_after_reset=bool(buzzer_only))
    _socketio.emit('question', _current_question)
    # Clear any pending skip grant when a new question starts
    push_skip_grant('')
    _clear_skip_declines()
    _emit_buzzer_state()


def _sync_skip_grant_for_player(sid: str, name: str):
    """Send the current grant state after a connection identifies itself."""
    if not _socketio or not sid:
        return
    active = bool(name and name == _skip_grant_player)
    _socketio.emit('skip_grant_update', {'active': active}, to=sid)


def push_skip_grant(name: str):
    """Grant or revoke a one-time skip for a specific player.
    Pass empty string to clear the current grant."""
    global _skip_grant_player
    prev = _skip_grant_player
    _skip_grant_player = name
    if not _socketio:
        return
    # Revoke previous holder
    if prev and prev != name:
        for sid, pname in list(_connected_players.items()):
            if pname == prev:
                _socketio.emit('skip_grant_update', {'active': False}, to=sid)
    # Grant new holder
    if name:
        for sid, pname in list(_connected_players.items()):
            if pname == name:
                _socketio.emit('skip_grant_update', {'active': True}, to=sid)
    # Always push to all hosts so their row buttons refresh
    _socketio.emit('skip_grant_host_update', {'name': name})
    if _on_skip_grant_callback is not None:
        try:
            _on_skip_grant_callback(name)
        except Exception:
            pass


def _set_skip_declined(name: str, declined: bool):
    """Update one player's durable skip-decline status for this question."""
    name = str(name or '').strip()
    if not name:
        return
    if declined:
        _skip_declined_players.add(name)
    else:
        _skip_declined_players.discard(name)
    if _on_skip_decline_callback is not None:
        try:
            _on_skip_decline_callback(name, declined)
        except Exception:
            pass


def _clear_skip_declines():
    """Clear all durable decline badges at a question boundary."""
    _skip_declined_players.clear()
    if _on_skip_decline_callback is not None:
        try:
            _on_skip_decline_callback('', False)
        except Exception:
            pass


def _eligible_vote_skip_names():
    """Return unique connected player names allowed to participate."""
    names = set()
    for sid, raw_name in list(_connected_players.items()):
        name = str(raw_name or '').strip()
        meta = _player_meta.get(sid) or {}
        if (not name or sid in _host_sids or name in _banned_names
                or name in _shadow_kicked_players
                or meta.get('ip') in _shadow_kicked_ips):
            continue
        names.add(name)
    return names


def get_vote_skip_state(sid=None):
    """Return the current vote-skip state, personalized for one connection."""
    with _vote_skip_lock:
        eligible_names = _eligible_vote_skip_names()
        active_votes = _vote_skip_votes & eligible_names
        required = len(eligible_names) // 2 + 1 if eligible_names else 0
        name = str(_connected_players.get(sid, '') or '').strip() if sid else ''
        eligible = bool(name and name in eligible_names and sid not in _host_sids)
        return {
            'enabled': _vote_skip_enabled,
            'open': _vote_skip_open,
            'resolved': _vote_skip_resolved,
            'epoch': _vote_skip_epoch,
            'votes': len(active_votes),
            'required': required,
            'eligible_count': len(eligible_names),
            'eligible': eligible,
            'voted': bool(eligible and name in active_votes),
        }


def _emit_vote_skip_state(to_sid=None):
    if not FLASK_AVAILABLE or _socketio is None:
        return
    sids = [to_sid] if to_sid else list(_connected_players)
    for sid in sids:
        _socketio.emit('vote_skip_state', get_vote_skip_state(sid), to=sid)


def _evaluate_vote_skip():
    """Reconcile voters and fire the majority callback at most once."""
    global _vote_skip_open, _vote_skip_resolved
    removed = set()
    passed = False
    with _vote_skip_lock:
        if _vote_skip_open and _vote_skip_enabled and not _vote_skip_resolved:
            eligible_names = _eligible_vote_skip_names()
            removed = _vote_skip_votes - eligible_names
            _vote_skip_votes.intersection_update(eligible_names)
            required = len(eligible_names) // 2 + 1 if eligible_names else 0
            if required and len(_vote_skip_votes) >= required:
                _vote_skip_open = False
                _vote_skip_resolved = True
                passed = True
    if _on_vote_skip_changed_callback is not None:
        for name in removed:
            try:
                _on_vote_skip_changed_callback(name, False)
            except Exception:
                pass
    _emit_vote_skip_state()
    if passed and _on_vote_skip_passed_callback is not None:
        try:
            _on_vote_skip_passed_callback()
        except Exception:
            pass


def set_vote_skip_enabled(enabled):
    """Set the persistent feature switch and clear stale votes when disabled."""
    global _vote_skip_enabled, _vote_skip_open, _vote_skip_resolved, _vote_skip_epoch
    enabled = bool(enabled)
    with _vote_skip_lock:
        if enabled == _vote_skip_enabled:
            return
        _vote_skip_enabled = enabled
        _vote_skip_epoch += 1
        _vote_skip_open = bool(enabled and _info_public)
        _vote_skip_resolved = False
        _vote_skip_votes.clear()
    if _on_vote_skip_changed_callback is not None:
        try:
            _on_vote_skip_changed_callback('', False)
        except Exception:
            pass
    _broadcast_players_update()


def reset_vote_skip():
    """Clear skip-related state at a theme/session boundary."""
    global _vote_skip_open, _vote_skip_resolved, _vote_skip_epoch
    with _vote_skip_lock:
        _vote_skip_epoch += 1
        _vote_skip_open = False
        _vote_skip_resolved = False
        _vote_skip_votes.clear()
    if _on_vote_skip_changed_callback is not None:
        try:
            _on_vote_skip_changed_callback('', False)
        except Exception:
            pass
    _clear_skip_declines()
    _broadcast_players_update()


def open_vote_skip():
    """Open voting after full information has been publicly revealed."""
    global _vote_skip_open
    with _vote_skip_lock:
        if not _vote_skip_enabled or _vote_skip_resolved:
            return
        _vote_skip_open = True
    _evaluate_vote_skip()


def submit_vote_skip(sid, voted, epoch):
    """Apply one player's vote. Returns True only when their vote changed."""
    name = str(_connected_players.get(sid, '') or '').strip()
    with _vote_skip_lock:
        if (not _vote_skip_enabled or not _vote_skip_open or _vote_skip_resolved
                or sid in _host_sids or name not in _eligible_vote_skip_names()):
            return False
        try:
            if int(epoch) != _vote_skip_epoch:
                return False
        except (TypeError, ValueError):
            return False
        voted = bool(voted)
        was_voted = name in _vote_skip_votes
        if voted == was_voted:
            return False
        if voted:
            _vote_skip_votes.add(name)
        else:
            _vote_skip_votes.discard(name)
    if _on_vote_skip_changed_callback is not None:
        try:
            _on_vote_skip_changed_callback(name, voted)
        except Exception:
            pass
    _broadcast_players_update()
    return True


def remove_answer_by_name(name: str):
    """Remove all submitted answers for the given player name and broadcast the update."""
    global _submitted_answers
    if not FLASK_AVAILABLE or _socketio is None:
        return
    _submitted_answers[:] = [a for a in _submitted_answers if a['name'] != name]
    _removal_queue.put({'name': name, 'answer': None})
    _broadcast_players_update()
    _emit_peer_answers_update()
    for sid in list(_host_sids):
        _socketio.emit('answer_update', {'answers': list(_submitted_answers)}, to=sid)


def remove_answer_entry(name: str, answer: str):
    """Remove one submitted answer (first exact match) and broadcast the update.

    Used for buzzer rounds, where multi-buzz can give a player several entries.
    The desktop caller has already dropped its own copy, so nothing is queued.
    """
    if not FLASK_AVAILABLE or _socketio is None:
        return
    for i, a in enumerate(_submitted_answers):
        if a['name'] == name and a['answer'] == answer:
            _submitted_answers.pop(i)
            break
    else:
        return
    _broadcast_players_update()
    _emit_peer_answers_update()
    for sid in list(_host_sids):
        _socketio.emit('answer_update', {'answers': list(_submitted_answers)}, to=sid)
    _emit_buzzer_state()


def reveal_answer(correct_display: str, q_type: str = '', correct_tags: list = None,
                  score_hints: dict = None, player_scores: dict = None):
    """Broadcast the correct answer for the just-completed question to all clients.

    score_hints:   optional {player_name: 'exact'|'close'|'none'} for colour-coding.
    player_scores: optional {player_name: float} — points each player earned.
    """
    if not FLASK_AVAILABLE or _socketio is None:
        return
    q = _current_question or {}
    title = q.get('title', '')
    # Build a display-only question_data subset (no initial/interactive fields)
    question_data = {}
    if q.get('choices'):
        question_data['choices'] = q['choices']
    if q.get('tags'):
        question_data['tags'] = q['tags']
        question_data['tags_max'] = q.get('tags_max', len(q['tags']))
    if q.get('rank_slider'):
        rs = q['rank_slider']
        question_data['rank_slider'] = {'min': rs.get('min', 1), 'max': rs.get('max', 9999)}
    if q.get('character_choices'):
        question_data['character_choices'] = q['character_choices']
        question_data['character_picks']   = q.get('character_picks', 1)
    _socketio.emit('answer_reveal', {
        'question': title,
        'correct': correct_display,
        'q_type': q_type,
        'correct_tags': correct_tags or [],
        'question_data': question_data,
        'all_answers': list(_submitted_answers),
        'score_hints': score_hints or {},
        'player_scores': player_scores or {},
    })


def push_session_history(lines: list, filename: str = None):
    """Keep the latest history ready for the history page and download."""
    global _session_history
    _session_history = (tuple(lines), filename or _session_history[1])


def clear_question():
    """Tell all clients to show the 'waiting' screen."""
    global _current_question, _submitted_answers, _submitted_sids, _pending_selections
    if not FLASK_AVAILABLE or _socketio is None:
        return
    # Inject unsubmitted selections as answers before clearing
    already_submitted = {a['name'] for a in _submitted_answers}
    for name, answer in list(_pending_selections.items()):
        if name not in already_submitted:
            _answer_queue.put({'name': name, 'answer': answer})
    _pending_selections = {}
    _current_question = None
    _reset_buzzer(open_after_reset=False)
    _submitted_answers = []
    _submitted_sids = set()
    _socketio.emit('clear', {'rules_header': _current_rules.get('header',''), 'rules_body': _current_rules.get('body','')})
    _emit_buzzer_state()
    _broadcast_players_update()
    set_info_public(False)
    push_skip_grant('')
    _clear_skip_declines()


def get_answers():
    """Drain and return all pending answers as a list of {name, answer} dicts."""
    answers = []
    while True:
        try:
            answers.append(_answer_queue.get_nowait())
        except queue.Empty:
            break
    return answers


def get_served():
    """Drain and return player names who were just served the current question."""
    names = []
    while True:
        try:
            names.append(_served_queue.get_nowait())
        except queue.Empty:
            break
    return names


def get_connected_player_names():
    """Return a list of currently connected player names (including hosts)."""
    return list(_connected_players.values())


def set_party_games_hooks(hooks):
    """Browsing the party games between them: catalog(sid) and rules(key, sid), on the server's thread (they hand
    the work to the app's)."""
    global _party_games_hooks
    _party_games_hooks = hooks


def set_book_image(token, data):
    """Serve an image for browsing the party games at /party_image/<token>, for as long as the server runs."""
    _book_images[token] = data


def push_party_games(catalog, sid):
    if _socketio is not None:
        _socketio.emit('party_games', catalog, to=sid)


def push_party_game_rules(page, sid):
    if _socketio is not None:
        _socketio.emit('party_game_rules', page, to=sid)


def set_bingo_cards_hooks(hooks):
    """Bingo cards during themes: joined(name) -> view or None, picked(name, theme, cell) -> view or None (both on
    the server's thread), party(active) when a party game starts or ends."""
    global _bingo_cards_hooks
    _bingo_cards_hooks = hooks


def bingo_card_names():
    """The players on the page who play Bingo cards: named, and not kicked or banned."""
    return sorted({name for name in list(_connected_players.values())
                   if name and name not in _shadow_kicked_players and name not in _banned_names})


def push_bingo_card(name, view):
    """A player's Bingo card, to each page open under their name."""
    if _socketio is None:
        return
    for sid, connected in list(_connected_players.items()):
        if connected == name:
            _socketio.emit('bingo_card', view, to=sid)


def get_removals():
    """Drain and return answers removed by the host as {name, answer} dicts.

    answer is None when every answer from that player was removed; otherwise
    it is the exact text of the single answer that was removed.
    """
    removals = []
    while True:
        try:
            removals.append(_removal_queue.get_nowait())
        except queue.Empty:
            break
    return removals


def get_emojis():
    """Drain and return all pending emoji reactions as (name, emoji) tuples."""
    items = []
    while True:
        try:
            items.append(_emoji_queue.get_nowait())
        except queue.Empty:
            break
    return items


def push_timer(seconds: float, paused: bool = False, *, player: str = '', rank: int | None = None):
    """Show/update a visual countdown timer on all connected client screens.

    The client counts down locally from `seconds`.  Call this again with the
    current remaining time to re-sync (e.g. on resume after a pause).
    Passing paused=True freezes the display at `seconds` without counting.
    Does not lock answers or reveal anything — purely visual.
    """
    global _timer_state
    _timer_state = {'seconds': max(0.0, float(seconds)), 'paused': bool(paused)}
    if player:
        _timer_state['player'] = str(player)
    if rank is not None:
        _timer_state['rank'] = int(rank)
    if FLASK_AVAILABLE and _socketio:
        _socketio.emit('timer_update', _timer_state)


def clear_timer():
    """Hide the countdown timer on all connected client screens."""
    global _timer_state
    _timer_state = {}
    if FLASK_AVAILABLE and _socketio:
        _socketio.emit('timer_clear', {})


def push_marks(marks: dict):
    """Push current theme mark states to all host clients.

    marks should contain boolean fields: tagged, favorited, blind, peek, mute_peek.
    """
    global _current_marks
    _current_marks = marks or {}
    if FLASK_AVAILABLE and _socketio and _host_sids:
        for sid in list(_host_sids):
            _socketio.emit('marks_update', _current_marks, to=sid)


def push_toggles(toggles: dict):
    """Send updated toggle states to connected hosts when they change."""
    global _current_toggles
    toggles = toggles or {}
    if toggles == _current_toggles:
        return
    _current_toggles = toggles
    if FLASK_AVAILABLE and _socketio and _host_sids:
        for sid in list(_host_sids):
            _socketio.emit('toggles_update', _current_toggles, to=sid)


def _sanitize_for_json(obj):
    """Recursively replace float inf/nan with None so the payload is JSON-safe."""
    import math
    if isinstance(obj, float) and (math.isinf(obj) or math.isnan(obj)):
        return None
    if isinstance(obj, dict):
        return {k: _sanitize_for_json(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize_for_json(v) for v in obj]
    return obj


def push_metadata(data_dict: dict, *, party_game=None):
    """Push metadata to hosts, and to players when the anime has been revealed.

    data_dict should contain fields mirroring what update_metadata() renders in
    the left column (title, eng_title, aired, score, members, tags, studios, etc.).
    A party_game ID identifies an explicit public party reveal, including its later catalog details.
    Pass an empty dict to clear the host metadata panel.
    """
    global _current_metadata, _party_public_metadata
    with _metadata_lock:
        if party_game is not None and party_game != _party_game:
            return  # a catalog details worker from a game that has since ended
        _current_metadata = _sanitize_for_json(data_dict or {})
        if party_game is not None:
            _party_public_metadata = _current_metadata
        if FLASK_AVAILABLE and _socketio:
            for sid in list(_host_sids):
                _socketio.emit('metadata_update', _current_metadata, to=sid)
            if party_game is not None or (_party_game is None and _info_public):
                _socketio.emit('info_public_update', {'show': True, 'metadata': _current_metadata})


def set_info_public(show: bool):
    """Show or hide normal playback information for all non-host clients."""
    global _info_public
    with _metadata_lock:
        if _party_game is not None:
            return  # party-game reveals publish their own public information
        _info_public = show
        if FLASK_AVAILABLE and _socketio is not None:
            if show:
                _socketio.emit('info_public_update', {'show': True, 'metadata': _current_metadata})
            else:
                _socketio.emit('info_public_update', {'show': False})
    if show:
        open_vote_skip()


def host_connected(sid) -> bool:
    """Whether a host page (by its socket id) is still connected and signed in as host."""
    return sid in _host_sids


def push_projected_rows(sid: str, rows: float):
    """Tell the host page showing a list on the screen how many of its entries the screen fits at once."""
    if FLASK_AVAILABLE and _socketio and sid:
        _socketio.emit('projected_list_rows', {'rows': rows}, to=sid)


def push_youtube_list(videos: list, queued_id: str = None):
    """Push YouTube video list to all host clients."""
    if FLASK_AVAILABLE and _socketio and _host_sids:
        payload = {'videos': videos, 'queued_id': queued_id}
        for sid in list(_host_sids):
            _socketio.emit('youtube_list', payload, to=sid)


def push_archived_youtube_list(videos: list, queued_id: str = None):
    """Push archived YouTube video list to all host clients."""
    if FLASK_AVAILABLE and _socketio and _host_sids:
        payload = {'videos': videos, 'queued_id': queued_id}
        for sid in list(_host_sids):
            _socketio.emit('archived_youtube_list', payload, to=sid)


def push_lightning_presets_list(presets: list, selected: str = None):
    """Push lightning settings preset list to all host clients."""
    if FLASK_AVAILABLE and _socketio and _host_sids:
        payload = {'presets': presets, 'selected': selected}
        for sid in list(_host_sids):
            _socketio.emit('lightning_presets_list', payload, to=sid)


def push_fixed_lightning_list(rounds: list, queued_name: str = None):
    """Push fixed lightning round list to all host clients."""
    if FLASK_AVAILABLE and _socketio and _host_sids:
        payload = {'rounds': rounds, 'queued_name': queued_name}
        for sid in list(_host_sids):
            _socketio.emit('fixed_lightning_list', payload, to=sid)


def push_queue_play_history_changed():
    if FLASK_AVAILABLE and _socketio and _host_sids:
        for sid in list(_host_sids):
            _socketio.emit('queue_play_history_changed', to=sid)


def push_rules_list(files: list, selected_file: str = None):
    """Push available rules files list to all host clients."""
    if FLASK_AVAILABLE and _socketio and _host_sids:
        payload = {'files': files, 'selected': selected_file}
        for sid in list(_host_sids):
            _socketio.emit('rules_list', payload, to=sid)


def push_playlist_list(names: list, system_names: list = None, current: str = None, changed: bool = False):
    """Push available saved playlist names to all host clients."""
    if FLASK_AVAILABLE and _socketio and _host_sids:
        payload = {'names': names, 'system_names': system_names or [], 'current': current, 'changed': changed}
        for sid in list(_host_sids):
            _socketio.emit('playlist_list', payload, to=sid)


def push_filter_list(filters: list, to_sid: str = None):
    """Push available saved playlist-filter names to host clients."""
    if FLASK_AVAILABLE and _socketio:
        payload = {'filters': filters}
        sids = [to_sid] if to_sid else list(_host_sids)
        for sid in sids:
            _socketio.emit('filter_list', payload, to=sid)


def push_filter_editor_context(context: dict, to_sid: str = None):
    """Send a complete playlist-filter editor context to host clients."""
    if FLASK_AVAILABLE and _socketio:
        sids = [to_sid] if to_sid else list(_host_sids)
        for sid in sids:
            _socketio.emit('filter_editor_context', context, to=sid)


def push_filter_editor_result(kind: str, result: dict, to_sid: str = None):
    """Send a preview/apply/save result to the requesting host client."""
    if FLASK_AVAILABLE and _socketio:
        payload = dict(result or {})
        payload['kind'] = kind
        sids = [to_sid] if to_sid else list(_host_sids)
        for sid in sids:
            _socketio.emit('filter_editor_result', payload, to=sid)


def push_directory_groups(groups: list, stat_type: str, total: int, to_sid: str = None):
    """Push directory group list (e.g. all artists + counts) to host clients."""
    if FLASK_AVAILABLE and _socketio:
        payload = {'groups': groups, 'stat_type': stat_type, 'total': total}
        sids = [to_sid] if to_sid else list(_host_sids)
        for sid in sids:
            _socketio.emit('directory_groups', payload, to=sid)


def push_directory_themes(results: list, stat_type: str, group_label: str, to_sid: str = None, *, page=None):
    """Push directory theme rows and optional pagination info to host clients."""
    if FLASK_AVAILABLE and _socketio:
        payload = {'results': results, 'stat_type': stat_type, 'group_label': group_label}
        if page is not None:
            payload['page'] = page
        sids = [to_sid] if to_sid else list(_host_sids)
        for sid in sids:
            _socketio.emit('directory_themes', payload, to=sid)


def push_buzz_presets(presets: list, current_index: int, to_sid: str = None):
    """Push the list of buzzer sound presets (with current selection) to host clients."""
    if FLASK_AVAILABLE and _socketio:
        payload = {'presets': presets, 'current': current_index}
        sids = [to_sid] if to_sid else list(_host_sids)
        for sid in sids:
            _socketio.emit('buzz_presets', payload, to=sid)


def push_theme_search_results(results: list, playlist_infinite: bool = False, query: str = ""):
    """Push theme search results to all host clients."""
    if FLASK_AVAILABLE and _socketio and _host_sids:
        payload = {'results': results, 'playlist_infinite': bool(playlist_infinite), 'query': str(query or '')}
        for sid in list(_host_sids):
            _socketio.emit('theme_search_results', payload, to=sid)


def push_playlist_info(total: int, current_index: int, to_sid: str = None, counter: str = None, label: str = None):
    """Push playlist length + current position to requesting host client."""
    if FLASK_AVAILABLE and _socketio:
        payload = {'total': total, 'current_index': current_index}
        if counter is not None:
            payload['counter'] = counter
        if label is not None:
            payload['label'] = label
        sids = [to_sid] if to_sid else list(_host_sids)
        for sid in sids:
            _socketio.emit('playlist_info', payload, to=sid)


def push_playlist_chunk(offset: int, items: list, to_sid: str = None):
    """Push a chunk of playlist items to requesting host client."""
    if FLASK_AVAILABLE and _socketio:
        payload = {'offset': offset, 'items': items}
        sids = [to_sid] if to_sid else list(_host_sids)
        for sid in sids:
            _socketio.emit('playlist_chunk', payload, to=sid)


def push_up_next(data_dict: dict):
    """Push up-next track info to all host clients."""
    global _up_next
    _up_next = data_dict or {}
    if FLASK_AVAILABLE and _socketio and _host_sids:
        for sid in list(_host_sids):
            _socketio.emit('up_next_update', _up_next, to=sid)


def push_playback_state(current_ms: int, length_ms: int, playing: bool, volume: int = None,
                        autoplay: int = None, bgm_modifier: float = None, bzz_modifier: float = None,
                        strm_boost: int = None, *, bgm_track: dict = None, to_sid: str = None):
    """Push changing playback state and answer explicit host refreshes."""
    global _playback_state
    playback = {'current_ms': int(current_ms), 'length_ms': int(length_ms), 'playing': bool(playing)}
    if volume is not None:
        playback['volume'] = int(volume)
    if autoplay is not None:
        playback['autoplay'] = int(autoplay)
    if bgm_modifier is not None:
        playback['bgm_modifier'] = float(bgm_modifier)
    if bzz_modifier is not None:
        playback['bzz_modifier'] = float(bzz_modifier)
    if strm_boost is not None:
        playback['strm_boost'] = int(strm_boost)
    if bgm_track is not None:
        playback['bgm_track'] = bgm_track
    previous = _playback_state
    _playback_state = playback
    if not FLASK_AVAILABLE or not _socketio:
        return
    if playback == previous:
        if to_sid in _host_sids:
            _socketio.emit('playback_state', playback, to=to_sid)
        return
    playhead_only = playback['playing'] and playback == dict(previous, current_ms=playback['current_ms'])
    for sid in list(_host_sids):
        if not playhead_only or sid in _playback_watchers or sid == to_sid:
            _socketio.emit('playback_state', playback, to=sid)


def push_scores(data: dict, *, to_sid: str = None):
    """Send changed scoreboard data to hosts, or refresh a single host on request."""
    global _current_scores
    changed = data != _current_scores
    _current_scores = data
    if FLASK_AVAILABLE and _socketio:
        if changed:
            for sid in list(_host_sids):
                _socketio.emit('scores_update', data, to=sid)
        elif to_sid in _host_sids:
            _socketio.emit('scores_update', data, to=to_sid)


def push_score_history(entries: list, to_sid: str = None):
    """Push score change history entries to host client(s)."""
    if not FLASK_AVAILABLE or not _socketio:
        return
    payload = {'entries': entries}
    if to_sid:
        _socketio.emit('score_history', payload, to=to_sid)
    else:
        for sid in list(_host_sids):
            _socketio.emit('score_history', payload, to=sid)


def push_teams(names: list):
    """Push team name list to all connected clients (for autocomplete)."""
    if FLASK_AVAILABLE and _socketio:
        _socketio.emit('teams_update', {'teams': names})


def set_host_action_callback(fn):
    """Register a callable(action: str, data: dict) invoked when the host sends a remote control command."""
    global _host_action_callback
    _host_action_callback = fn


def set_buzz_callback(fn):
    """Register a callable(rank: int, name: str, buzz_id: int) invoked each time a player buzzes in.

    Callbacks are serialized in the server's accepted buzz order.
    The host must call release_buzz(name, buzz_id) once that buzz has been served.
    """
    global _on_buzz_callback
    _on_buzz_callback = fn


def set_buzzer_reset_callback(fn):
    """Register a callable used to clear host-side buzzer answer state."""
    global _on_buzzer_reset_callback
    _on_buzzer_reset_callback = fn


def set_skip_grant_callback(fn):
    """Register a callable(name: str) invoked when the skip grant changes. Empty string = cleared."""
    global _on_skip_grant_callback
    _on_skip_grant_callback = fn


def set_skip_decline_callback(fn):
    """Register callable(name, declined); an empty name clears all badges."""
    global _on_skip_decline_callback
    _on_skip_decline_callback = fn


def set_vote_skip_changed_callback(fn):
    """Register callable(name, voted); an empty name clears all vote badges."""
    global _on_vote_skip_changed_callback
    _on_vote_skip_changed_callback = fn


def set_vote_skip_passed_callback(fn):
    """Register a callback fired once when vote-skip reaches a majority."""
    global _on_vote_skip_passed_callback
    _on_vote_skip_passed_callback = fn


def set_buzzer_lock_callback(fn):
    """Register a callable(name: str, locked: bool) for per-player buzzer locks."""
    global _on_buzzer_lock_callback
    _on_buzzer_lock_callback = fn


def get_skip_grant_player() -> str:
    """Return the name of the player currently holding the skip grant, or empty string."""
    return _skip_grant_player


def has_skip_declined(name: str) -> bool:
    """Return whether a player retains a declined-skip mark this question."""
    return str(name or '').strip() in _skip_declined_players


def start(port=8080, ngrok_domain=None, cloudflare_token=None, cloudflare_url=None, *, quick_tunnel=False):
    """Start the server. A quick tunnel takes the place of any configured tunnel; with no tunnel at all, only
    devices on this network can reach it."""
    global _server_listener, _server_thread, _server_mode
    global _ngrok_process, _cloudflared_process, _quick_tunnel, public_url
    if not FLASK_AVAILABLE:
        return False
    with _server_lock:
        using_cloudflare = not quick_tunnel and bool(cloudflare_token and cloudflare_url)
        using_ngrok = not quick_tunnel and not using_cloudflare and bool(ngrok_domain)
        mode = 'quick' if quick_tunnel else 'own' if using_cloudflare or using_ngrok else 'local'
        if _server_listener is not None:
            return mode == _server_mode

        _build_app(same_origin=mode == 'local', using_ngrok=using_ngrok)
        host = '0.0.0.0'
        try:
            listener = _WebListener(host, port, _app)
        except (OSError, SystemExit):
            # Werkzeug can raise SystemExit when the port cannot be bound.
            print(f"[Web Server] Could not listen on {host}:{port}.")
            return False
        thread = threading.Thread(
            target=listener.serve_forever, kwargs={'poll_interval': 0.05}, daemon=True,
        )
        thread.start()
        _server_listener = listener
        _server_thread = thread
        _server_mode = mode
        if quick_tunnel:
            print("[Web Server] Starting a quick tunnel...")
            _quick_tunnel = web_tunnels.QuickTunnel(listener.port, _quick_tunnel_changed)
            _quick_tunnel.start()
        elif using_cloudflare:
            _cloudflared_process, public_url = web_tunnels.start_cloudflared(cloudflare_token, cloudflare_url)
        elif using_ngrok:
            _ngrok_process, public_url = web_tunnels.start_ngrok(ngrok_domain, listener.port)
        else:
            print(f"[Web Server] Live on this network at: {get_url()}")
        return True


def stop():
    """Close the listener, active connections and any tunnel process."""
    global _ngrok_process, _cloudflared_process, _quick_tunnel, public_url
    global _server_listener, _server_thread, _server_mode
    with _server_lock:
        if _server_listener is None:
            return
        tunnel, _quick_tunnel = _quick_tunnel, None
        if tunnel is not None:
            tunnel.stop()
        for process in (_ngrok_process, _cloudflared_process):
            if process is not None:
                try:
                    process.terminate()
                except OSError:
                    pass
        _ngrok_process = _cloudflared_process = public_url = None

        _server_listener.shutdown()
        _server_thread.join()
        _server_listener.close_connections()
        shutdown = getattr(_socketio.server, 'shutdown', None)
        if shutdown is not None:
            shutdown()
        _server_listener = _server_thread = None
        _server_mode = ''

        _connected_players.clear()
        _party_connections.clear()
        _player_meta.clear()
        _host_sids.clear()
        _playback_watchers.clear()
        _submitted_sids.clear()
        _pending_selections.clear()
        _submitted_answers.clear()
        _taken_years.clear()
        _taken_scores.clear()
        _taken_ranks.clear()
        reset_vote_skip()


def is_running():
    return _server_listener is not None


def running_mode():
    """'own', 'quick' or 'local' (see the top of this file), or '' while the server is stopped."""
    return _server_mode


def quick_tunnel_status():
    """The quick tunnel's progress while it has no link yet, else ''."""
    tunnel = _quick_tunnel
    return tunnel.status if tunnel is not None and not tunnel.address and not tunnel.failed else ""


def quick_tunnel_failure():
    """Why the quick tunnel gave up, or ''."""
    tunnel = _quick_tunnel
    return tunnel.failed if tunnel is not None else ""


def quick_tunnel_confirmed():
    """Whether the quick tunnel's link was checked and works, or None while that isn't known yet."""
    tunnel = _quick_tunnel
    return tunnel.confirmed if tunnel is not None else None


def _quick_tunnel_changed(tunnel):
    """The quick tunnel got, lost or gave up on its link (called on the tunnel's thread)."""
    global public_url
    if tunnel is not _quick_tunnel:     # the tunnel of a server that has stopped
        return
    public_url = tunnel.address
    if tunnel.address:
        print(f"[Web Server] Live at: {tunnel.address}")
    elif tunnel.failed:
        print(f"[Web Server] The quick tunnel couldn't run: {tunnel.failed}")
    else:
        print("[Web Server] The quick tunnel closed; starting a new one.")
    if _socketio is not None:
        for sid in list(_host_sids):
            _socketio.emit('player_link', {'url': get_url()}, to=sid)


def party_connections():
    return {sid: (key, name) for sid, key in _party_connections.copy().items()
            if (name := _connected_players.get(sid))
            and name not in _banned_names and name not in _shadow_kicked_players}


def is_host(sid):
    return sid in _host_sids


def next_party_action():
    try:
        return _party_actions.get_nowait()
    except queue.Empty:
        return None


def set_party_game(game_id):
    global _party_game, _party_search, _party_card_info, _party_public_metadata, _info_public
    with _metadata_lock:
        had_public_info = bool(_party_public_metadata) or _info_public
        _party_game = game_id
        _party_public_metadata = {}
        _info_public = False
        if had_public_info and FLASK_AVAILABLE and _socketio:
            _socketio.emit('info_public_update', {'show': False})
    _party_search = None
    _party_card_info = None
    _party_images.clear()
    _party_ink_watchers.clear()
    if _bingo_cards_hooks:
        try:
            _bingo_cards_hooks['party'](game_id is not None)
        except Exception:
            log_exception('Bingo cards: a party game change failed')


def set_party_search(search):
    """Answer this game's anime searches with search(seat key, query) -> result views, called on the server's
    thread, instead of the usual search; None for the usual one. A new game clears it."""
    global _party_search
    _party_search = search


def set_party_card_info(lookup):
    """Answer this game's requests for a card's details with lookup(seat key, card id) -> dict or None, called on the
    server's thread: long text (a synopsis) one player needs, kept out of the views that go to every page. A new game
    clears it."""
    global _party_card_info
    _party_card_info = lookup


def set_party_image(token, data):
    """Serve an image the game made at /party_image/<token> until the game ends."""
    _party_images[token] = data


def push_party(view, sid=None):
    if _socketio is not None:
        _socketio.emit('party_state', view, to=sid)


def push_party_settings(form, sid):
    """Every setting of the party game, for the host's Settings dialog (only when it's opened or a setting changes)."""
    if _socketio is not None and sid in _host_sids:
        _socketio.emit('party_settings_form', form, to=sid)


def push_party_ink(payload, sid):
    """Strokes of a drawing (Fan Art) to one phone: how many of its own to keep, and the ones it's missing."""
    if _socketio is not None:
        _socketio.emit('party_ink', payload, to=sid)


def party_polling(sid):
    """Whether a player is on HTTP long-polling, where every message is a request through the tunnel, rather
    than a websocket (one request for the whole connection)."""
    server = getattr(_socketio, 'server', None)
    if server is None:
        return False
    try:
        eio_sid = server.manager.eio_sid_from_sid(sid, '/')
        socket = server.eio.sockets.get(eio_sid) if eio_sid else None
    except Exception:
        return False
    return socket is not None and not socket.upgraded


def party_ink_watching(sid):
    """Whether a player shows Fan Art's drawing on their page: it's hidden there unless they open it, so only
    those pages get the strokes."""
    return sid in _party_ink_watchers


def push_party_action_result(sid, action_id, accepted):
    if _socketio is not None and action_id:
        _socketio.emit('party_action_result', {'id': action_id, 'accepted': accepted}, to=sid)


def push_party_queue_message(sid, message, *, error=False):
    if _socketio is not None and sid in _host_sids:
        _socketio.emit('party_queue_message', {'message': message, 'error': error}, to=sid)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

@lru_cache(maxsize=4)
def _gzip_body(body: bytes) -> bytes:
    return gzip.compress(body, compresslevel=5, mtime=0)


def _build_app(*, same_origin=False, using_ngrok=False):
    from flask import Response, jsonify, request
    from werkzeug.http import generate_etag

    global _app, _socketio
    _app = Flask(__name__)
    _app.config['SECRET_KEY'] = 'gta-web-server'
    _socketio = SocketIO(
        _app, cors_allowed_origins=None if same_origin else '*', async_mode='threading',
        # Each polling heartbeat uses a GET and a POST. Keep the interval below a minute.
        ping_interval=50 if using_ngrok else 25,
        logger=False, engineio_logger=False
    )
    # Silence engineio's "post request handler error" traceback that fires when
    # stale browser tabs (old Socket.IO clients) send malformed payloads on reconnect.
    logging.getLogger('engineio.server').setLevel(logging.CRITICAL)

    def cacheable_text(response):
        """Compress text at the source and revalidate the browser's cached copy."""
        encodings = request.accept_encodings
        gzip_quality = encodings.quality('gzip')
        if gzip_quality and gzip_quality >= dict(encodings).get('identity', 0):
            response.set_data(_gzip_body(response.get_data()))
            response.content_encoding = 'gzip'
        response.vary.add('Accept-Encoding')
        response.cache_control.private = True
        response.cache_control.no_cache = True
        filename_header = response.headers.get('Content-Disposition', '').encode('utf-8')
        response.set_etag(generate_etag(response.get_data() + filename_header))
        return response.make_conditional(request)

    @lru_cache(maxsize=1)
    def index_html():
        from _app_scripts.file.web_server.party_html import HTML as party_html
        from _app_scripts.file.web_server.sketch_html import SCRIPT as sketch_script
        from _app_scripts.file.web_server.storyteller_html import HTML as storyteller_html
        from _app_scripts.file.web_server.timeline_html import HTML as timeline_html
        from _app_scripts.file.web_server.imposter_html import HTML as imposter_html
        from _app_scripts.file.web_server.crossover_html import HTML as crossover_html
        from _app_scripts.file.web_server.higher_lower_html import HTML as higher_lower_html
        from _app_scripts.file.web_server.majority_html import HTML as majority_html
        from _app_scripts.file.web_server.fake_title_html import HTML as fake_title_html
        from _app_scripts.file.web_server.fan_art_html import HTML as fan_art_html
        from _app_scripts.file.web_server.hot_takes_html import HTML as hot_takes_html
        from _app_scripts.file.web_server.whod_win_html import HTML as whod_win_html
        from _app_scripts.file.web_server.safe_bet_html import HTML as safe_bet_html
        from _app_scripts.file.web_server.plot_points_html import HTML as plot_points_html
        from _app_scripts.file.web_server.vibe_check_html import HTML as vibe_check_html
        from _app_scripts.file.web_server.bidding_war_html import HTML as bidding_war_html
        from _app_scripts.file.web_server.witness_html import HTML as witness_html
        from _app_scripts.file.web_server.casting_html import HTML as casting_html
        from _app_scripts.file.web_server.cash_out_html import HTML as cash_out_html
        from _app_scripts.file.web_server.getting_warmer_html import HTML as getting_warmer_html
        from _app_scripts.file.web_server.ranking_html import HTML as ranking_html
        from _app_scripts.file.web_server.not_this_year_html import HTML as not_this_year_html
        from _app_scripts.file.web_server.bingo_html import HTML as bingo_html
        from _app_scripts.file.web_server.abridged_html import HTML as abridged_html
        from _app_scripts.file.web_server.overlap_html import HTML as overlap_html
        from _app_scripts.file.web_server.doodle_chain_html import HTML as doodle_chain_html
        from _app_scripts.file.web_server.key_frame_html import HTML as key_frame_html
        from _app_scripts.file.web_server.bingo_cards_html import HTML as bingo_cards_html
        # The shared party-game code first: each game's panel registers with it (and the drawing games make pads).
        panels = (party_html + sketch_script + storyteller_html + timeline_html + imposter_html + crossover_html + higher_lower_html
                  + majority_html + fake_title_html + fan_art_html + hot_takes_html + whod_win_html + safe_bet_html
                  + plot_points_html + vibe_check_html + bidding_war_html + witness_html + casting_html
                  + cash_out_html + getting_warmer_html + ranking_html + not_this_year_html + bingo_html
                  + abridged_html + overlap_html + doodle_chain_html + key_frame_html + bingo_cards_html)
        return render_template_string(_HTML.replace('</body>', panels + '</body>', 1))

    @_app.route('/')
    def index():
        return cacheable_text(Response(index_html(), mimetype='text/html'))

    @_app.route('/history')
    def history():
        lines, _ = _session_history
        if not lines:
            body = '<p style="color:#666;text-align:center;padding:40px">No session history yet.</p>'
        else:
            escaped = '\n'.join(
                '<span>' + line.replace('&','&amp;').replace('<','&lt;').replace('>','&gt;') + '</span>'
                for line in lines
            )
            body = f'<pre id="history-text">{escaped}</pre>'
        html = f"""<!DOCTYPE html>
<html lang="en"><head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>Session History</title>
<link rel="icon" type="image/png" href="data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAACAAAAAgCAYAAABzenr0AAAIa0lEQVR42q1Xa3CU1Rl+zjnf7n67m91kNxdYQyDhpgFBmYQgYAhNFS1VBohB8QJ0YKpVpKVoodo2UxQVtVZmOt5ai0ORFkZrrWNlxEu9lijVVAiNFUokIIFwSYCQsN855+mPb0kR5TqemTPfzJ5z3ud9n/d9n3NW4PRDKcAYAEj2GgWTnnyhNuP7Wd0/ASQBYD+wb4dytn0i5TsIBV5EW9t7CoABMp9zH0oCQH7+pQOy4n+70w177zoO26UkHUUKQQKkUmx3HP7DcXi36+rzY/HXkJs7Xvo25LmCOxIAEok7bgtHuEdKH0wKTcAQsBqgBkjAZn7TBLhPSP4oHCZykj8XmUDOOnIFANmJBUtDLo8Z96SkAaj79KFevJh63Tqa99+nXrmS3pQp9AB6vkOagH4iFCKyE/fLs3TCpz03d/y8cJgEvDRgTYYB74oraNraeOKwJPXq1bSuSysl00JYAul7XJdI5E07YycIyLKyssBFWbGNXX6OtZWSFIK6qIimo6MH1LS10WzZQkuS6TRJ0lu2jARolaLOpKo6mvUFcs+PERDw52moz8ub+GQwRALaA0jHIQHqpUt9ZM+jfv116lSKJhCgd+uttNaSWtN0dtLk5/tsCUkCek0wSCTypmdYcE6KXpVZzI3Hf7dTSkvAMwApJS1Ab8MGGpKapFdR4RelELQATUODzwpJr7y8hwUC3n4hbHEs/jwA1J4iDYKAQF2dnBDJ2kS/mEzm60c0YgS7q6uZrqykdRxSSlIpGoBm0ybSWlpjqEtLMx0je2xMjUS3oawskEH/2jQIBQADB8bnuOE99FvMHu/AV6ZSPjN1dX4dkNRNTTSBgK8RQlAD1gK8JRRuQ//+2Sc68JV8xLuDToAnEQ8pAfF/52kMzAMPQC1cCEGCQoALFkB53vH6CeGrkU0ggf1fsnCCeQICa6BuCLutp2TAzy29+fMz7WBoDh+mV1NzPPUkQJOxMTnq7kItguok6ijqUCcVBFLx/k+PyyowHmDs14FnjOtUiubgQfLoUZoDB6jHjPHXMx1DgMfOHwHM2GihLY4NekEIoA518vg0CF98BBDF45Xhck53r7QfKtBC0Jwkej15ck/evcce89dCoS/t1fBtvK3AGaFJ5tvhUUQcyzN6oAAIVQU4LRDGhp0H/zj60R822xZvfft2dZ7yMNp0w5zIlxCZ/jAgAG74J8SqVZA7d2bKjT1bbQZldSiB56wnSouLvHuH3lE2tHVdrvDMy+NQ5UAJCQATf1F+O3lzR3rXtPdsSa/B7BeNsUNmWuwkXaCjUWpfrr8yj53bLxWLIlkcnBrCvdfWk3Pa0/dX3EkAkzPYSI7rN6bFzNhivRs2Gs5q5idXv0CZk8PZrksCTB+Xz54CvPFG6q4u6s5OetOmfWnNZs4Q4CzXpZNIsnHSS+TMbfSu/8Rw5lb7rX5jWwAkVCpR+NiKkfeOOy+cIqmltd1IxQeiNJSPu1rXoUAEcInRsBAgAKkUaC3s3LlwRo2CDARgYzGIZ5+FUArWWlgIBAA8HXSxOGCxpmwJqgqrodMdEEIKKYMcktUv+69t7+aoiwuG/mXh+bMhHddY0yWVcGD0EQzLLwN0N36yrx5JFcJorSEzd4kBwO3bYaurYdNp2MWLgaZPASEgKSBBPO66uFl5WDR4Dm6/4Bbo9H440oGlgXTCJhVKyBd3v1kuEMTEsb1GPvrIiLsGVeSNMki3C0MjKSQcFcGU92/G2pYG3CQVatK7MEEf1z/BEBAMAocP9RRevQKWhwrwByqM6T0Qr1b+HsZ6EDRQEEQoaRv2faTmf3xf8zut9fOF8K/gnHAs+tDdpT+Y89MLvg8pg8ZLtyulIjigD+KyN2aidO8giKCHbrEB5WYvSmlQ4gGKQEsQ+AwCHzjZ6OJFcL1cNORswrrq5UiFCuCZTgSD2QbWqF99thz3NP5mZcfBjvkC2OtrgJDG0gJAzYSSqmUPX7SwcFjuCKO79kgnEBcftn+MqW/OxZKDNyEtg2hQLTgsD+HDQCONNKLi6FC4zMJQXYh862BRdDlWjH8Q4/Mq4XkHGHALbFN7o7rjX0t3v7z1tR8DWCWFhKVVCgAJilrUqk/R1LilvXnV6l2v9HGlGj4mv0LAalMY6StzImHctesp1Ohy9LfZGG0G4HPRJuKI4Lbuy1BoosijizuDy7GgYjau7TMVsF1GOVH5xNYVcmb9wj837No4VUG+dw2uUY1oBADbczdvxmYSVErIQ0e6jzy/tuWtbQ2d/64szx2elXSTZkT2xeK/bBZ/2vM6qjAcR5DGR4GtSAuNUq8vlHDwsHoBIy8cgSWliwgB09zZ4szZcPeBhz5+cl5nd+ciJeRBA+tsxuZTPtVFLWqV8vWvXyrZ+8WnKu8jZ20jv7dDX1IyklPFeL6NX3OSW8XLo6P5dzzCGeJKjiwuI2dt15z1OZ+peohFuUWvABigII/p/1k90Z1jSgWJW2oHf7e9+dr17LqxyUsVFNklmM3r3Am8OlLFZZjL3nl9bMf1G70d123g9MGTDkFiHoBjSuuc638D6d+SEgAGFyZ7r33u8t9y/VVrGI8lWZxVzL6xvsyL9WL9VWv40hXPsDiv6A0AQ8416tOzEcDscf3H7uwTLzJTRCWniEtZEi823xl0WSsc3PpNRH3SF3NdXZ3MSiZLnXBk8xRZaYe5g44OjJQcrRHjrApH/hMoSAwjKc4GXJzpPgIQKYTzD/XaO+HI8HDQKv1p4AuphcWQ9Hk0gurV6EZvd7Q1IXajM3Pn87RRnamnvwQkDsMT4WC3hpkQs65MmRyRb+KiU6ZlU6gVrU77z9L7u9/CGYKfy/AZSwZr8rN61w+MlHQNihR358d6fYBEYNpZsgoA+B96i9z9MuacjQAAAABJRU5ErkJggg=="/>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ background: #111; color: #ccc; font-family: 'Segoe UI', monospace;
          padding: 20px; min-height: 100vh; }}
  h1 {{ color: #aaa; font-size: 1.1em; margin-bottom: 16px; letter-spacing: .05em; }}
  #history-text {{ white-space: pre-wrap; font-size: 0.82em; line-height: 1.7;
                   background: #1a1a1a; border: 1px solid #2a2a2a; border-radius: 8px;
                   padding: 16px; max-width: 900px; margin: 0 auto; }}
  #dl-btn {{ display: block; margin: 16px auto 0; max-width: 220px; padding: 10px 0;
             background: #1a2a1a; border: 1px solid #3a5a3a; border-radius: 8px;
             color: #8c8; font-size: 0.9em; text-align: center;
             cursor: pointer; text-decoration: none; }}
  #dl-btn:hover {{ background: #1f3a1f; }}
</style>
</head><body>
<h1 style="text-align:center">&#8635; SESSION HISTORY</h1>
{body}
<a id="dl-btn" href="/history/download">&#11015; Download .txt</a>
</body></html>"""
        return cacheable_text(Response(html, mimetype='text/html'))

    @_app.route('/history/download')
    def history_download():
        lines, filename = _session_history
        text = '\n'.join(lines) if lines else 'No session history yet.'
        return cacheable_text(Response(
            text,
            mimetype='text/plain',
            headers={'Content-Disposition': f'attachment; filename="{filename}"'}
        ))

    @_app.route('/titles')
    def get_titles():
        titles = _titles_provider() if _titles_provider else []
        return cacheable_text(jsonify(titles))

    @_app.route('/player_names')
    def get_player_names():
        response = jsonify(_get_session_player_names())
        response.cache_control.no_store = True
        return response

    @_app.route('/proxy_image')
    def proxy_image():
        import urllib.request as _ur
        import urllib.parse as _up
        url = request.args.get('url', '')
        # Only proxy images from AniDB CDN to prevent SSRF
        parsed = _up.urlparse(url)
        if parsed.scheme not in ('http', 'https') or not parsed.netloc.endswith('anidb.net'):
            return Response('Forbidden', status=403)
        try:
            with _ur.urlopen(_ur.Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=10) as resp:
                data = resp.read()
                ct = resp.headers.get_content_type() or 'image/jpeg'
            response = Response(data, content_type=ct)
            response.cache_control.private = True
            response.cache_control.max_age = 86400
            return response
        except Exception:
            return Response('Not Found', status=404)

    @_app.route('/party_image/<token>')
    def party_image(token):
        data = _party_images.get(token) or _book_images.get(token)
        if data is None:
            return Response('Not Found', status=404)
        webp = data[:4] == b'RIFF' and data[8:12] == b'WEBP'
        response = Response(data, content_type='image/webp' if webp else 'image/jpeg')
        response.cache_control.max_age = 3600       # a token names one image for good
        return response

    @_app.route('/player_colors')
    def get_player_colors_route():
        return jsonify(player_colors())

    @_socketio.on('set_player_color')
    def handle_set_player_color(data):
        name = str(data.get('name', '')).strip()
        bg   = str(data.get('bg',   '')).strip()
        text = str(data.get('text', '')).strip()
        if not name:
            return
        bg, text = _sanitize_player_colors(bg, text)
        _player_colors[name] = {'bg': bg, 'text': text}
        _write_color_command(name, bg, text)
        _socketio.emit('player_colors_update', {'colors': player_colors()})

    @_socketio.on('connect')
    def on_connect():
        from flask import request as _req
        ip = _req_client_ip(_req)
        if ip and any(ban['ip'] == ip for ban in _ip_bans.copy().values()):
            emit('banned', {})
            disconnect()
            return
        # Send the active question immediately to newly-connected clients
        if _current_question:
            emit('question', _current_question)
        else:
            emit('rules_update', _current_rules)
        emit('player_names', _get_session_player_names())
        if _timer_state:
            emit('timer_update', _timer_state)
        with _metadata_lock:
            public_metadata = _party_public_metadata if _party_game is not None else (
                _current_metadata if _info_public else None)
            if public_metadata:
                emit('info_public_update', {'show': True, 'metadata': public_metadata})
        emit('vote_skip_state', get_vote_skip_state(_req.sid))
        emit('emoji_status', {'muted': False, 'timed_out': False, 'timeout_until': 0, 'remaining_ms': 0})
        _emit_buzzer_state(to_sid=_req.sid)
        # Send playback state to newly-connected hosts after they authenticate via claim_host

    @_socketio.on('disconnect')
    def on_disconnect():
        from flask import request as _req
        _host_sids.discard(_req.sid)
        _playback_watchers.discard(_req.sid)
        _connected_players.pop(_req.sid, None)
        _party_connections.pop(_req.sid, None)
        _party_ink_watchers.discard(_req.sid)
        _player_meta.pop(_req.sid, None)
        _submitted_sids.discard(_req.sid)
        _broadcast_players_update()

    @_socketio.on('set_name')
    def handle_set_name(data):
        from flask import request as _req
        name = str(data.get('name', '')).strip()
        if not name:
            return
        if _connected_players.get(_req.sid) != name:
            _party_connections.pop(_req.sid, None)
            _party_ink_watchers.discard(_req.sid)
        _connected_players[_req.sid] = name
        emit('party_hello', {'name': name})
        if _bingo_cards_hooks and name not in _shadow_kicked_players and name not in _banned_names:
            try:
                card = _bingo_cards_hooks['joined'](name)
            except Exception:
                log_exception('Bingo cards: a player joining failed')
                card = None
            if card is not None:
                emit('bingo_card', card)
        # Record per-device metadata (join time + IP) for the host duplicate view.
        # Keep the original join time if this sid is just re-asserting its name.
        existing = _player_meta.get(_req.sid)
        if existing:
            existing['name'] = name
        else:
            _ip = _sid_client_ip(_req.sid)
            _player_meta[_req.sid] = {
                'join_ms': int(time.time() * 1000), 'join_order': next(_player_join_order), 'ip': _ip, 'name': name,
            }
        emit('emoji_status', _get_emoji_status(name))
        # The raw connect event happens before set_name, so this is the first
        # point where an offline player's retained skip grant can be restored.
        _sync_skip_grant_for_player(_req.sid, name)
        _emit_host_messages(to_sid=_req.sid)
        _broadcast_players_update()
        if (_current_question and _current_question.get('buzzer_only') and _submitted_answers):
            emit('peer_answers_update', {'answers': list(_submitted_answers)})
        elif any(a['name'] == name for a in _submitted_answers):
            _submitted_sids.add(_req.sid)
            emit('peer_answers_update', {'answers': list(_submitted_answers)})
        # If a question is active, this player is now served
        if _current_question and name not in _shadow_kicked_players and name not in _banned_names:
            _served_queue.put(name)
        # Password-based host grant is handled by the claim_host event

    @_socketio.on('party_hello')
    def handle_party_hello(data):
        from flask import request
        if not isinstance(data, dict) or request.sid not in _connected_players:
            return
        if data.get('name', _connected_players[request.sid]) != _connected_players[request.sid]:
            return
        key = data.get('key')
        if isinstance(key, str) and re.fullmatch(r'[a-f0-9]{48}', key):
            _party_connections[request.sid] = key

    @_socketio.on('party_action')
    def handle_party_action(data):
        from flask import request
        if (not isinstance(data, dict) or not _party_game
                or data.get('game') != _party_game
                or request.sid not in _party_connections):
            return False
        # Only these fields go through, so a player can't pass for one of the host's sit-out requests.
        # phase is required; the remaining fields depend on the game, including Witness's question, Bingo's cell,
        # Getting Warmer's tag sentence, and the deal a choice was made on (a re-roll swaps the choices).
        # tests/test_web_local_server.py checks every field a game's page sends is let through here.
        texts = (('phase', 12), ('card', 64), ('clue', 160), ('choice', 12), ('question', 64), ('tag', 64),
                 ('action_id', 32))
        if not isinstance(data.get('phase'), str) or any(
                field in data and (not isinstance(data[field], str) or len(data[field]) > limit)
                for field, limit in texts):
            return False
        if any(field in data and (type(data[field]) is not int or not 0 <= data[field] <= 100000)
               for field in ('turn', 'gap', 'stars', 'seat', 'role_revision', 'deal', 'cell')):
            return False
        if 'area' in data and (type(data['area']) is not int or not 0 <= data['area'] <= 7):
            return False
        solve = data.get('solve')
        if solve is not None and (not isinstance(solve, list) or not 2 <= len(solve) <= 3
                                  or any(not isinstance(rule, str) or not 0 < len(rule) <= 160 for rule in solve)):
            return False
        data = {field: data[field] for field in ('game', 'turn', 'phase', 'card', 'clue', 'choice', 'question', 'tag', 'gap',
                                                 'stars', 'seat', 'action_id', 'role_revision', 'deal', 'cell', 'area',
                                                 'solve')
                if field in data}
        try:
            _party_actions.put_nowait((request.sid, data, time.monotonic()))
        except queue.Full:
            return False
        return True

    @_socketio.on('party_games')
    def handle_party_games(_data=None):
        """The party games to browse between them (the waiting box's Party games link)."""
        from flask import request
        if not _party_games_hooks or request.sid not in _connected_players:
            return False
        _party_games_hooks['catalog'](request.sid)
        return True

    @_socketio.on('party_game_rules')
    def handle_party_game_rules(data):
        """One game's how to play, for browsing: its summary at once, its lobby's pictures once they're made."""
        from flask import request
        key = data.get('key') if isinstance(data, dict) else None
        if (not _party_games_hooks or request.sid not in _connected_players or not isinstance(key, str)
                or not re.fullmatch(r'[a-z_]{1,40}', key)):
            return False
        _party_games_hooks['rules'](key, request.sid)
        return True

    @_socketio.on('bingo_card_pick')
    def handle_bingo_card_pick(data):
        """A player put the playing theme on a square of their Bingo card (or moved it)."""
        from flask import request
        name = _connected_players.get(request.sid)
        if (not _bingo_cards_hooks or not name or name in _shadow_kicked_players or name in _banned_names
                or not isinstance(data, dict)):
            return False
        theme, cell = data.get('theme'), data.get('cell')
        if not isinstance(theme, str) or len(theme) > 400 or type(cell) is not int or not 0 <= cell < 25:
            return False
        try:
            view = _bingo_cards_hooks['picked'](name, theme, cell)
        except Exception:
            log_exception('Bingo cards: a pick failed')
            return False
        if view is None:
            return False
        push_bingo_card(name, view)
        return True

    @_socketio.on('party_ink')
    def handle_party_ink(data):
        """The artist's strokes, undos and clears (Fan Art); the game checks it's their turn to draw."""
        from flask import request
        if (not isinstance(data, dict) or not _party_game or data.get('game') != _party_game
                or request.sid not in _party_connections):
            return False
        turn = data.get('turn')
        if type(turn) is not int or not 0 <= turn <= 100000:
            return False
        from _app_scripts.queue_round.fan_art_game import clean_ops
        ops = clean_ops(data.get('ops'))
        if ops is None:
            return False
        action = {'kind': 'ink', 'game': data['game'], 'turn': turn, 'phase': 'draw', 'ops': ops}
        try:
            _party_actions.put_nowait((request.sid, action, time.monotonic()))
        except queue.Full:
            return False
        return True

    @_socketio.on('party_ink_watch')
    def handle_party_ink_watch(data):
        """A player opens or closes Fan Art's drawing on their page: only open ones get the strokes."""
        from flask import request
        if (not isinstance(data, dict) or not _party_game or data.get('game') != _party_game
                or request.sid not in _party_connections or type(data.get('on')) is not bool):
            return False
        if data['on']:
            _party_ink_watchers.add(request.sid)
        else:
            _party_ink_watchers.discard(request.sid)
        return True

    @_socketio.on('party_search')
    def handle_party_search(data):
        """A player searches for an anime (Majority's answers, Fan Art's and Getting Warmer's guesses, Safe Bet's namer): answered to
        them alone."""
        from flask import request
        if (not isinstance(data, dict) or not _party_game or data.get('game') != _party_game
                or request.sid not in _party_connections):
            return
        query, search_id = data.get('q'), data.get('id')
        if not isinstance(query, str) or len(query) > 80 or type(search_id) is not int:
            return
        from _app_scripts.queue_round import majority_search
        search = _party_search
        try:
            if search is not None:
                results = search(_party_connections.get(request.sid), query)
            else:
                results = [majority_search.result_view(anime) for anime in majority_search.CATALOG.search(query)]
        except Exception:
            from core.app_logging import log_exception
            log_exception('Party anime search failed')
            results = []
        emit('party_search_results', {'id': search_id, 'q': query, 'results': results})

    @_socketio.on('party_card_info')
    def handle_party_card_info(data):
        """A player asks for a card's details (Abridged: a synopsis in their hand, or their clue card): answered to
        them alone, if the game lets them see it."""
        from flask import request
        if (not isinstance(data, dict) or not _party_game or data.get('game') != _party_game
                or request.sid not in _party_connections):
            return
        card_id = data.get('id')
        lookup = _party_card_info
        if not isinstance(card_id, str) or len(card_id) > 64 or lookup is None:
            return
        try:
            card = lookup(_party_connections.get(request.sid), card_id)
        except Exception:
            from core.app_logging import log_exception
            log_exception('Party card details failed')
            card = None
        emit('party_card_info', {'game': _party_game, 'id': card_id, 'card': card})

    @_socketio.on('party_sit_out')
    def handle_party_sit_out(data):
        """A player sits out or comes back in; with a seat number, the host does it for that player."""
        from flask import request
        if (not isinstance(data, dict) or not _party_game or data.get('game') != _party_game
                or not isinstance(data.get('out'), bool)):
            return False
        seat = data.get('seat')
        if seat is None:
            if request.sid not in _party_connections:
                return False
        elif type(seat) is not int or request.sid not in _host_sids:
            return False
        action = {'kind': 'sit_out', 'game': data['game'], 'out': data['out'], 'seat': seat,
                  'host': request.sid in _host_sids}
        try:
            _party_actions.put_nowait((request.sid, action, time.monotonic()))
        except queue.Full:
            return False
        return True

    def _host_party_request(data):
        from flask import request
        return (isinstance(data, dict) and _party_game and data.get('game') == _party_game
                and request.sid in _host_sids)

    @_socketio.on('party_assign_turn')
    def handle_party_assign_turn(data):
        from flask import request
        if not _host_party_request(data):
            return False
        numbers = ('turn', 'seat', 'role_revision')
        texts = (('phase', 12), ('action_id', 32))
        if any(type(data.get(field)) is not int or not 0 <= data[field] <= 100000 for field in numbers):
            return False
        if any(not isinstance(data.get(field), str) or len(data[field]) > limit for field, limit in texts):
            return False
        action = {field: data[field] for field in (*numbers, 'game', 'phase', 'action_id')}
        action['kind'] = 'assign_turn'
        try:
            _party_actions.put_nowait((request.sid, action, time.monotonic()))
        except queue.Full:
            return False
        return True

    @_socketio.on('party_extend')
    def handle_party_extend(data):
        """The host adds time to the players' clock (the game checks the phase is still the one it was for)."""
        from flask import request
        if not _host_party_request(data):
            return False
        if type(data.get('turn')) is not int or not 0 <= data['turn'] <= 100000:
            return False
        if any(not isinstance(data.get(field), str) or len(data[field]) > 32 for field in ('phase', 'action_id')):
            return False
        action = {'kind': 'extend', 'game': data['game'], 'turn': data['turn'], 'phase': data['phase'],
                  'action_id': data['action_id']}
        try:
            _party_actions.put_nowait((request.sid, action, time.monotonic()))
        except queue.Full:
            return False
        return True

    def _queue_party_end(data, kind):
        from flask import request
        if not _host_party_request(data):
            return False
        action = {'kind': kind, 'game': data['game']}
        try:
            _party_actions.put_nowait((request.sid, action, time.monotonic()))
        except queue.Full:
            return False
        return True

    @_socketio.on('party_end_after_round')
    def handle_party_end_after_round(data):
        return _queue_party_end(data, 'end_after_round')

    @_socketio.on('party_end_now')
    def handle_party_end_now(data):
        return _queue_party_end(data, 'end_now')

    @_socketio.on('party_start')
    def handle_party_start(data):
        """The host starts the game from the lobby: a short countdown, or at once if it's counting down."""
        from flask import request
        if not _host_party_request(data):
            return False
        try:
            _party_actions.put_nowait((request.sid, {'kind': 'start'}, time.monotonic()))
        except queue.Full:
            return False
        return True

    @_socketio.on('party_settings')
    def handle_party_settings(data):
        """The host changes the game's settings, in the lobby or during the game (the session checks which, and their
        limits)."""
        from flask import request
        if not _host_party_request(data) or not isinstance(data.get('values'), dict) or len(data['values']) > 16:
            return False
        values = {key: value for key, value in data['values'].items()      # numbers, or yes/no settings
                  if isinstance(key, str) and len(key) <= 32
                  and (type(value) is bool or (type(value) is int and 0 <= value <= 1_000_000))}
        if not values:
            return False
        try:
            _party_actions.put_nowait((request.sid, {'kind': 'settings', 'values': values}, time.monotonic()))
        except queue.Full:
            return False
        return True

    @_socketio.on('party_teams')
    def handle_party_teams(data):
        """The host's Teams box: the Teams switch, how many teams, random teams, or a player moved to a team (the
        session checks the rest)."""
        from flask import request
        if not _host_party_request(data) or data.get('op') not in ('switch', 'count', 'random', 'move'):
            return False
        action = {'kind': 'teams', 'game': data['game'], 'op': data['op']}
        if data['op'] == 'switch':
            if type(data.get('on')) is not bool:
                return False
            action['on'] = data['on']
        elif data['op'] == 'count':
            if type(data.get('count')) is not int or not 0 <= data['count'] <= 99:
                return False
            action['count'] = data['count']
        elif data['op'] == 'move':
            team = data.get('team')
            if type(data.get('seat')) is not int or not 0 <= data['seat'] <= 100000 or not isinstance(team, str) \
                    or len(team) > 64:
                return False
            action['seat'], action['team'] = data['seat'], team
        try:
            _party_actions.put_nowait((request.sid, action, time.monotonic()))
        except queue.Full:
            return False
        return True

    @_socketio.on('party_settings_form')
    def handle_party_settings_form(data):
        """The host opens the Settings dialog: the session sends every setting back (party_settings_form)."""
        from flask import request
        if not _host_party_request(data):
            return False
        try:
            _party_actions.put_nowait((request.sid, {'kind': 'settings_form', 'game': data['game']}, time.monotonic()))
        except queue.Full:
            return False
        return True

    @_socketio.on('claim_host')
    def handle_claim_host(data):
        from flask import request as _req
        password = str(data.get('password', '')).strip()
        if _host_password and password == _host_password:
            _host_sids.add(_req.sid)
            if data.get('watch_playback') is False:
                _playback_watchers.discard(_req.sid)
            else:
                _playback_watchers.add(_req.sid)
            emit('host_granted', {'answers': list(_submitted_answers), 'player_link': get_url()})
            if _current_metadata:
                emit('metadata_update', _current_metadata)
            if _playback_state:
                emit('playback_state', _playback_state)
            if _up_next:
                emit('up_next_update', _up_next)
            if _current_marks:
                emit('marks_update', _current_marks)
            if _current_toggles:
                emit('toggles_update', _current_toggles)
            emit('host_messages_update', {'messages': _host_visible_messages()})
            emit('skip_grant_host_update', {'name': _skip_grant_player})
            _broadcast_players_update()
        else:
            emit('host_denied', {})

    @_socketio.on('watch_playback')
    def handle_watch_playback(watching):
        sid = request.sid
        if sid not in _host_sids or not isinstance(watching, bool):
            return
        if watching:
            _playback_watchers.add(sid)
            if _playback_state:
                emit('playback_state', _playback_state)
        else:
            _playback_watchers.discard(sid)

    @_socketio.on('host_message_send')
    def handle_host_message_send(data):
        from flask import request as _req
        if _req_client_ip(_req) in _shadow_kicked_ips:
            return
        name = _connected_players.get(_req.sid, '').strip()
        if not name or name in _banned_names:
            return
        if name in _message_blocked_names:
            return
        text = str((data or {}).get('text', '')).strip()
        if not text:
            return
        text = text[:280]
        entry = {'name': name, 'text': text, 'ts': int(time.time() * 1000),
                 'sender': 'player', 'to': ''}
        _host_messages.append(entry)
        if len(_host_messages) > 500:
            del _host_messages[:-500]
        _emit_host_messages()
        _emit_host_message_toast(entry)

    @_socketio.on('host_message_reply')
    def handle_host_message_reply(data):
        from flask import request as _req
        if _req.sid not in _host_sids:
            return
        text = str((data or {}).get('text', '')).strip()
        if not text:
            return
        text = text[:280]
        to = str((data or {}).get('to', '')).strip()[:50]
        if to.lower() == 'all':
            to = 'all'
        host_name = _connected_players.get(_req.sid, '').strip() or 'Host'
        entry = {'name': host_name, 'text': text, 'ts': int(time.time() * 1000),
                 'sender': 'host', 'to': to}
        _host_messages.append(entry)
        if len(_host_messages) > 500:
            del _host_messages[:-500]
        _emit_host_messages()
        _emit_host_message_toast(entry)

    @_socketio.on('host_messages_clear')
    def handle_host_messages_clear(data):
        from flask import request as _req
        if _req.sid not in _host_sids:
            return
        _host_messages.clear()
        _emit_host_messages()

    @_socketio.on('host_message_block')
    def handle_host_message_block(data):
        from flask import request as _req
        if _req.sid not in _host_sids:
            return
        name = str((data or {}).get('name', '')).strip()[:50]
        if not name:
            return
        blocked = (data or {}).get('blocked')
        if blocked is None:
            blocked = name not in _message_blocked_names
        if bool(blocked):
            _message_blocked_names.add(name)
        else:
            _message_blocked_names.discard(name)
        _emit_host_messages()
        _broadcast_players_update()

    @_socketio.on('host_message_notifications_block')
    def handle_host_message_notifications_block(data):
        from flask import request as _req
        if _req.sid not in _host_sids:
            return
        name = str((data or {}).get('name', '')).strip()[:50]
        if not name:
            return
        blocked = (data or {}).get('blocked')
        if blocked is None:
            blocked = name not in _message_notifications_blocked_names
        if bool(blocked):
            _message_notifications_blocked_names.add(name)
        else:
            _message_notifications_blocked_names.discard(name)
        _broadcast_players_update()

    @_socketio.on('select_answer')
    def handle_select(data):
      from flask import request as _req
      if _req_client_ip(_req) in _shadow_kicked_ips:
        return
      sid_name = _connected_players.get(_req.sid, '')
      raw_name = sid_name if sid_name else str((data or {}).get('name', 'Anonymous'))
      name = str(raw_name).strip()[:50] or 'Anonymous'
      if name in _banned_names:
        return
      if not _current_question:
        return
      if not bool((data or {}).get('explicit', False)):
        return
      answer = str(data.get('answer', '')).strip()[:200]
      _pending_selections[name] = answer

    @_socketio.on('submit_answer')
    def handle_answer(data):
      from flask import request as _req
      if _req_client_ip(_req) in _shadow_kicked_ips:
        return  # silently discard (shadow kick)
      sid_name = _connected_players.get(_req.sid, '')
      raw_name = sid_name if sid_name else str((data or {}).get('name', 'Anonymous'))
      name = str(raw_name).strip()[:50] or 'Anonymous'
      if name in _banned_names:
        return  # silently discard (name ban)
      answer = str(data.get('answer', '')).strip()[:200]
      _pending_selections.pop(name, None)  # no longer pending once submitted
      _answer_queue.put({'name': name, 'answer': answer})
      _submitted_answers.append({'name': name, 'answer': answer})
      _submitted_sids.add(_req.sid)
      _broadcast_players_update()
      _emit_peer_answers_update()
      if _host_sids:
        for sid in list(_host_sids):
          _socketio.emit('answer_update', {'answers': list(_submitted_answers)}, to=sid)
      if _current_question and 'rank_slider' in _current_question:
        try:
          rk = int(answer)
          _taken_ranks.add(rk)
          _current_question['taken_ranks'] = list(_taken_ranks)
          _socketio.emit('rank_taken', {'rank': rk})
        except (ValueError, TypeError):
          pass
        _socketio.emit('rank_marks_update', {'answers': list(_submitted_answers)})
      if _current_question and 'year' in _current_question:
        try:
          yr = int(answer)
          _taken_years.add(yr)
          _current_question['taken_years'] = list(_taken_years)
          _socketio.emit('year_taken', {'year': yr})
        except (ValueError, TypeError):
          pass
      if _current_question and 'drum' in _current_question:
        try:
          sc = float(answer)
          _taken_scores.add(sc)
          _current_question['taken_scores'] = list(_taken_scores)
          _socketio.emit('score_taken', {'score': sc})
        except (ValueError, TypeError):
          pass

    @_socketio.on('remove_answer')
    def handle_remove_answer(data):
        from flask import request as _req
        if _req.sid not in _host_sids:
            return
        idx = data.get('index')
        if idx is None or not isinstance(idx, int) or idx < 0 or idx >= len(_submitted_answers):
            return
        removed = _submitted_answers.pop(idx)
        _removal_queue.put({'name': removed['name'], 'answer': removed['answer']})
        _broadcast_players_update()
        _emit_peer_answers_update()
        for sid in list(_host_sids):
            _socketio.emit('answer_update', {'answers': list(_submitted_answers)}, to=sid)

    @_socketio.on('remove_player')
    def handle_remove_player(data):
        from flask import request as _req
        if _req.sid not in _host_sids:
            return
        name = str(data.get('name', '')).strip()
        if not name:
            return
        # Remove the player from the session — they can freely rejoin
        for sid, pname in list(_connected_players.items()):
            if pname == name:
                del _connected_players[sid]
                _submitted_sids.discard(sid)
        # Remove all submitted answers for this player
        _submitted_answers[:] = [a for a in _submitted_answers if a['name'] != name]
        _broadcast_players_update()
        _emit_peer_answers_update()
        for sid in list(_host_sids):
            _socketio.emit('answer_update', {'answers': list(_submitted_answers)}, to=sid)

    @_socketio.on('rename_player')
    def handle_rename_player(data):
        from flask import request as _req
        if _req.sid not in _host_sids or not isinstance(data, dict):
            return
        old_name = str(data.get('old_name', '')).strip()
        new_name = str(data.get('new_name', '')).strip()[:50]
        if not old_name or not new_name or old_name == new_name:
            return
        if ' ' in new_name:
            return
        if new_name in _banned_names:
            return
        # Avoid duplicate connected names
        if any(pname == new_name for pname in _connected_players.values()):
            return

        target = data.get('sid')
        if target is None:
            matches = [sid for sid, name in _connected_players.copy().items() if name == old_name]
            if len(matches) != 1:
                return
            target = matches[0]
        if not isinstance(target, str) or target in _host_sids or _connected_players.get(target) != old_name:
            return

        _connected_players[target] = new_name
        if target in _player_meta:
            _player_meta[target]['name'] = new_name

        # Shared answers, messages and settings still belong to the old name.
        if old_name in _connected_players.values():
            _broadcast_players_update()
            _socketio.emit('name_forced', {'name': new_name}, to=target)
            return

        # Migrate pending selection
        if old_name in _pending_selections:
            old_pending = _pending_selections.pop(old_name)
            if new_name not in _pending_selections:
                _pending_selections[new_name] = old_pending

        # Migrate submitted answers
        for a in _submitted_answers:
            if a.get('name') == old_name:
                a['name'] = new_name

        # Migrate message-thread entries (player sends keyed by name, host
        # replies targeted by name) so the renamed player keeps their thread.
        msgs_changed = False
        for m in _host_messages:
            if m.get('sender') == 'host':
                if m.get('to') == old_name:
                    m['to'] = new_name
                    msgs_changed = True
            elif m.get('name') == old_name:
                m['name'] = new_name
                msgs_changed = True

        if old_name in _message_blocked_names:
            _message_blocked_names.discard(old_name)
            _message_blocked_names.add(new_name)
        if old_name in _message_notifications_blocked_names:
            _message_notifications_blocked_names.discard(old_name)
            _message_notifications_blocked_names.add(new_name)
        buzzer_lock_migrated = False
        if old_name in _buzzer_disabled_names and new_name not in _buzzer_disabled_names:
            _buzzer_disabled_names.discard(old_name)
            _buzzer_disabled_names.add(new_name)
            buzzer_lock_migrated = True

        # Migrate shadow-kick display entry
        if old_name in _shadow_kicked_players and new_name not in _shadow_kicked_players:
            _shadow_kicked_players[new_name] = _shadow_kicked_players.pop(old_name)

        # Migrate in-memory color and notify scoreboard command channel
        if old_name in _player_colors and new_name not in _player_colors:
            _player_colors[new_name] = _player_colors.pop(old_name)
            try:
                clr = _player_colors.get(new_name) or {}
                _write_color_command(new_name, str(clr.get('bg', '') or ''), str(clr.get('text', '') or ''))
            except Exception:
                pass

        _broadcast_players_update()
        if buzzer_lock_migrated:
            _emit_buzzer_state()
            if _on_buzzer_lock_callback is not None:
                try:
                    _on_buzzer_lock_callback(old_name, False)
                    _on_buzzer_lock_callback(new_name, True)
                except Exception:
                    pass
        _emit_peer_answers_update()
        if msgs_changed:
            _emit_host_messages()
        _socketio.emit('name_forced', {'name': new_name}, to=target)
        for sid in list(_host_sids):
            _socketio.emit('answer_update', {'answers': list(_submitted_answers)}, to=sid)

    @_socketio.on('name_ban')
    def handle_name_ban(data):
        from flask import request as _req
        if _req.sid not in _host_sids:
            return
        name = str(data.get('name', '')).strip()
        if not name:
            return
        _banned_names.add(name)
        ip = None
        for sid, pname in list(_connected_players.items()):
            if pname == name:
                ip = _sid_client_ip(sid) or ip
                del _connected_players[sid]
                _submitted_sids.discard(sid)
        _shadow_kicked_players[name] = ip
        _submitted_answers[:] = [a for a in _submitted_answers if a['name'] != name]
        _broadcast_players_update()
        _emit_peer_answers_update()
        for sid in list(_host_sids):
            _socketio.emit('answer_update', {'answers': list(_submitted_answers)}, to=sid)

    def _ip_ban_connection(sid, name):
        meta = _player_meta.get(sid) or {}
        ip = meta.get('ip') or _sid_client_ip(sid)
        if ip:
            _ip_bans[sid] = dict(meta, name=name, ip=ip)
        try:
            _socketio.server.disconnect(sid)
        except Exception:
            pass
        _connected_players.pop(sid, None)
        _party_connections.pop(sid, None)
        _party_ink_watchers.discard(sid)
        _player_meta.pop(sid, None)
        _submitted_sids.discard(sid)
        _host_sids.discard(sid)
        _playback_watchers.discard(sid)

    @_socketio.on('ip_ban')
    def handle_ip_ban(data):
        from flask import request as _req
        if _req.sid not in _host_sids:
            return
        name = str(data.get('name', '')).strip()
        if not name:
            return
        for sid, pname in list(_connected_players.items()):
            if pname == name:
                _ip_ban_connection(sid, name)
        _submitted_answers[:] = [a for a in _submitted_answers if a['name'] != name]
        _broadcast_players_update()
        _emit_peer_answers_update()
        for sid in list(_host_sids):
            _socketio.emit('answer_update', {'answers': list(_submitted_answers)}, to=sid)

    @_socketio.on('unban_player')
    def handle_unban_player(data):
        from flask import request as _req
        if _req.sid not in _host_sids or not isinstance(data, dict):
            return
        if 'ban_id' in data:
            ban_id = data['ban_id']
            if not isinstance(ban_id, str) or _ip_bans.pop(ban_id, None) is None:
                return
        else:
            name = str(data.get('name', '')).strip()
            if not name:
                return
            ip = _shadow_kicked_players.pop(name, None)
            if ip:
                _shadow_kicked_ips.discard(ip)
            _banned_names.discard(name)
        _broadcast_players_update()

    @_socketio.on('remove_device')
    def handle_remove_device(data):
        """Drop a single device's connection by sid (host duplicate-device view).

        Unlike remove_player (which targets every socket sharing a name), this
        severs only the one connection so a legitimate same-name device stays.
        Shared answer/scoreboard identity is left intact; the person can rejoin.
        """
        from flask import request as _req
        if _req.sid not in _host_sids:
            return
        target = str((data or {}).get('sid', '')).strip()
        if not target or target not in _connected_players:
            return
        try:
            _socketio.server.disconnect(target)
        except Exception:
            pass
        _connected_players.pop(target, None)
        _player_meta.pop(target, None)
        _submitted_sids.discard(target)
        _host_sids.discard(target)
        _playback_watchers.discard(target)
        _broadcast_players_update()

    @_socketio.on('ip_ban_device')
    def handle_ip_ban_device(data):
        """IP-ban + disconnect a single device by sid (host duplicate-device view).

        Bans only that socket's IP. If the banned IP is shared with a legit
        same-name device the host was warned via the same_ip flag in the UI.
        """
        from flask import request as _req
        if _req.sid not in _host_sids:
            return
        target = str((data or {}).get('sid', '')).strip()
        name = _connected_players.get(target)
        if not name:
            return
        _ip_ban_connection(target, name)
        # Answers are keyed by name and can still belong to a connected player.
        if name not in _connected_players.values():
            _submitted_answers[:] = [a for a in _submitted_answers if a['name'] != name]
        _broadcast_players_update()
        _emit_peer_answers_update()
        for sid in list(_host_sids):
            _socketio.emit('answer_update', {'answers': list(_submitted_answers)}, to=sid)

    @_socketio.on('emoji_disable')
    def handle_emoji_disable(data):
        from flask import request as _req
        if _req.sid not in _host_sids:
            return
        name = str(data.get('name', '')).strip()
        if not name:
            return
        _emoji_disabled_names.add(name)
        _broadcast_players_update()
        _emit_emoji_status_for_name(name)

    @_socketio.on('emoji_enable')
    def handle_emoji_enable(data):
        from flask import request as _req
        if _req.sid not in _host_sids:
            return
        name = str(data.get('name', '')).strip()
        if not name:
            return
        _emoji_disabled_names.discard(name)
        _broadcast_players_update()
        _emit_emoji_status_for_name(name)

    @_socketio.on('send_emoji')
    def handle_send_emoji(data):
        from flask import request as _req
        if _req_client_ip(_req) in _shadow_kicked_ips:
            return
        name = _connected_players.get(_req.sid, '').strip()
        if not name or name in _banned_names:
            return
        if name in _emoji_disabled_names:
            emit('emoji_status', _get_emoji_status(name))
            return

        now = time.time()
        timeout_until = float(_emoji_timeout_until.get(name, 0.0) or 0.0)
        if timeout_until > now:
            emit('emoji_status', _get_emoji_status(name))
            return

        emoji = str(data.get('emoji', '')).strip()
        # Accept emoji-like strings: non-empty, ≤10 chars.
        # Reject plain ASCII words (letters) but allow keycap digits
        # (they include combining/non-ASCII codepoints). Require at least
        # one non-ASCII codepoint to ensure it's an emoji-like string.
        if not emoji or len(emoji) > 10:
            return
        # reject if contains ASCII letters (prevents words)
        if any(c.isalpha() and ord(c) < 128 for c in emoji):
            return
        # require at least one non-ASCII codepoint (emoji or combining marks)
        if not any(ord(c) >= 128 for c in emoji):
            return

        # Rolling-window anti-spam tracking
        dq = _emoji_events_by_name.get(name)
        if dq is None:
            dq = deque()
            _emoji_events_by_name[name] = dq

        # Count emoji units: ZWJ sequences/flags count as 1, everything else per codepoint.
        import re as _re
        _egc = _re.compile(
            r'[\U0001F1E0-\U0001F1FF]{2}'   # regional indicator flag pairs
            r'|(?:[^\u200D\uFE0F\u20E3][\uFE0F\u20E3]?(?:\u200D[^\u200D\uFE0F\u20E3][\uFE0F]?)+)'  # ZWJ sequences
            r'|[^\u200D\uFE0F\u20E3][\uFE0F\u20E3]?',  # single emoji (with optional variation/keycap)
        )
        emoji_unit_count = max(1, len(_egc.findall(emoji)))

        # Keep only recent events within longest relevant window.
        # burst_dq tracks socket events (1 per send, regardless of set size) for click-rate detection.
        # dq tracks emoji units (set size counts) for the rolling-window volume threshold.
        max_window = max(_EMOJI_WINDOW_SECONDS, _EMOJI_BURST_WINDOW_SECONDS)
        while dq and (now - dq[0]) > max_window:
            dq.popleft()
        for _ in range(max(1, round(emoji_unit_count / 2))):
            dq.append(now)

        # Burst guard: counts socket events, not emoji units, to detect rapid clicking/autoclicking.
        burst_dq = _emoji_events_by_name.get(name + '__burst')
        if burst_dq is None:
            burst_dq = deque()
            _emoji_events_by_name[name + '__burst'] = burst_dq
        while burst_dq and (now - burst_dq[0]) > _EMOJI_BURST_WINDOW_SECONDS:
            burst_dq.popleft()
        burst_dq.append(now)
        burst_count = len(burst_dq)
        if burst_count >= _EMOJI_BURST_THRESHOLD:
            _apply_emoji_timeout(name, short=True)
            emit('emoji_status', _get_emoji_status(name))
            return

        # Standard threshold in rolling window.
        window_count = 0
        for ts in reversed(dq):
            if (now - ts) <= _EMOJI_WINDOW_SECONDS:
                window_count += 1
            else:
                break
        if window_count > _EMOJI_TIMEOUT_THRESHOLD:
            _apply_emoji_timeout(name, short=False)
            emit('emoji_status', _get_emoji_status(name))
            return

        # Optional warning pulse to help client show near-limit state.
        if window_count >= _EMOJI_WARN_THRESHOLD:
            emit('emoji_status', _get_emoji_status(name))

        _emoji_queue.put((name, emoji))

    @_socketio.on('buzzer_control')
    def handle_buzzer_control(data):
      from flask import request as _req
      if _req.sid not in _host_sids:
        return
      cmd = str((data or {}).get('cmd', '')).strip().lower()
      control_buzzer(cmd)

    @_socketio.on('buzz_press')
    def handle_buzz_press(data):
      from flask import request as _req
      if _req_client_ip(_req) in _shadow_kicked_ips:
        return
      name = _connected_players.get(_req.sid, '').strip()
      if not name or name in _banned_names:
        return
      if (not _current_question) or (not _current_question.get('buzzer_only')):
        return
      if (not _buzzer_open) or _buzzer_locked or name in _buzzer_disabled_names:
        if name in _buzzer_disabled_names:
          _emit_buzzer_state(to_sid=_req.sid)
        return
      accepted = _accept_buzz(name, int(time.time() * 1000))
      if accepted is None:
        return
      rank, answer, buzz_id = accepted
      _pending_selections.pop(name, None)
      _answer_queue.put({'name': name, 'answer': answer})
      _submitted_sids.add(_req.sid)
      _broadcast_players_update()
      _emit_peer_answers_update()
      if _host_sids:
        for sid in list(_host_sids):
          _socketio.emit('answer_update', {'answers': list(_submitted_answers)}, to=sid)
      _emit_buzzer_state()
      _dispatch_buzz_callbacks()

    @_socketio.on('toggle_skip_grant')
    def handle_toggle_skip_grant(data):
        from flask import request as _req
        if _req.sid not in _host_sids:
            return
        name = str((data or {}).get('name', '')).strip()
        # Toggle: if already granted to this player, revoke; otherwise grant
        new_name = '' if (_skip_grant_player == name) else name
        if new_name:
            _set_skip_declined(new_name, False)
        push_skip_grant(new_name)

    @_socketio.on('toggle_buzzer_lock')
    def handle_toggle_buzzer_lock(data):
        from flask import request as _req
        if _req.sid not in _host_sids:
            return
        name = str((data or {}).get('name', '')).strip()
        if name:
            toggle_player_buzzer_disabled(name)

    @_socketio.on('player_skip_request')
    def handle_player_skip_request(data):
        from flask import request as _req
        name = _connected_players.get(_req.sid, '').strip()
        if not name or name != _skip_grant_player:
            return
        if name in _banned_names or _req_client_ip(_req) in _shadow_kicked_ips:
            return
        # Consume the grant (one-time use)
        push_skip_grant('')
        # Seek to last 3 seconds instead of skipping to next track
        if _host_action_callback is not None:
            try:
                _host_action_callback('seek_near_end', {'_sid': None})
            except Exception:
                pass

    @_socketio.on('player_skip_decline')
    def handle_player_skip_decline(data):
        from flask import request as _req
        name = _connected_players.get(_req.sid, '').strip()
        if not name or name != _skip_grant_player:
            return
        if name in _banned_names or _req_client_ip(_req) in _shadow_kicked_ips:
            return
        push_skip_grant('')
        _set_skip_declined(name, True)

    @_socketio.on('vote_skip_submit')
    def handle_vote_skip_submit(data):
        from flask import request as _req
        payload = data or {}
        changed = submit_vote_skip(
            _req.sid, payload.get('voted', True), payload.get('epoch')
        )
        if not changed:
            emit('vote_skip_state', get_vote_skip_state(_req.sid))

    @_socketio.on('host_action')
    def handle_host_action(data):
        from flask import request as _req
        if _req.sid not in _host_sids:
            return
        action = str(data.get('action', '')).strip()
        if not action or _host_action_callback is None:
            return
        data['_sid'] = _req.sid
        try:
            _host_action_callback(action, data)
        except Exception:
            pass

    @_socketio.on('request_youtube_list')
    def handle_request_youtube_list():
        from flask import request as _req
        if _req.sid not in _host_sids:
            return
        if _host_action_callback is not None:
            try:
                _host_action_callback('get_youtube_list', {'_sid': _req.sid})
            except Exception:
                pass

    @_socketio.on('request_archived_youtube_list')
    def handle_request_archived_youtube_list():
        from flask import request as _req
        if _req.sid not in _host_sids:
            return
        if _host_action_callback is not None:
            try:
                _host_action_callback('get_archived_youtube_list', {'_sid': _req.sid})
            except Exception:
                pass


def _broadcast_players_update():
    """Emit current player list (with submitted state) to all connected clients."""
    _evaluate_vote_skip()
    if not _socketio:
        return
    submitted_names = {a['name'] for a in _submitted_answers}
    with _vote_skip_lock:
        vote_skip_names = set(_vote_skip_votes)
    connected = _connected_players.copy()
    host_names = {name for sid, name in connected.items() if sid in _host_sids}
    seen = set()
    players = []
    for name in connected.values():
        if name not in seen:
            seen.add(name)
        else:
            continue
        players.append({
          'name': name,
          'submitted': name in submitted_names,
          'kicked': False,
          'host': name in host_names,
          'emoji_muted': name in _emoji_disabled_names,
          'messages_blocked': name in _message_blocked_names,
          'message_notifications_blocked': name in _message_notifications_blocked_names,
          'buzzer_locked': name in _buzzer_disabled_names,
          'vote_skip': name in vote_skip_names,
        })
    for name in _shadow_kicked_players:
        if name not in seen:
            seen.add(name)
        players.append({
          'name': name,
          'submitted': name in submitted_names,
          'kicked': True,
          'host': False,
          'emoji_muted': name in _emoji_disabled_names,
          'messages_blocked': name in _message_blocked_names,
          'message_notifications_blocked': name in _message_notifications_blocked_names,
          'buzzer_locked': name in _buzzer_disabled_names,
          'vote_skip': False,
        })
    # Deduped list goes to everyone (player-facing UI is unchanged).
    _socketio.emit('players_update', {'players': players})
    # Hosts additionally get a per-device list so duplicate-name connections
    # (e.g. an impostor joining under another player's name) are individually
    # visible and kickable. This overrides the deduped list above for hosts only.
    if _host_sids:
        # Keep banned devices in join order alongside their same-name connections.
        by_name = {}
        bans = _ip_bans.copy()
        for sid, name in connected.items():
            if sid not in bans:
                by_name.setdefault(name, []).append((sid, _player_meta.get(sid) or {}, False))
        for sid, ban in bans.items():
            by_name.setdefault(ban['name'], []).append((sid, ban, True))
        host_players = []
        for name, devices in by_name.items():
            devices.sort(key=lambda d: (d[1].get('join_ms', 0), d[1].get('join_order', 0)))
            ips = [meta['ip'] for _, meta, _ in devices if meta.get('ip')]
            for idx, (sid, meta, kicked) in enumerate(devices, start=1):
                ip = meta.get('ip')
                same_ip = bool(ip and ips.count(ip) > 1)
                host_players.append({
                  'name': name,
                  'sid': '' if kicked else sid,
                  'ban_id': sid if kicked else '',
                  'dup_index': idx,
                  'dup_total': len(devices),
                  'join_ms': meta.get('join_ms', 0),
                  'ip': ip or '',
                  'same_ip': same_ip,
                  'submitted': not kicked and name in submitted_names,
                  'kicked': kicked,
                  'host': not kicked and sid in _host_sids,
                  'emoji_muted': name in _emoji_disabled_names,
                  'messages_blocked': name in _message_blocked_names,
                  'message_notifications_blocked': name in _message_notifications_blocked_names,
                  'buzzer_locked': name in _buzzer_disabled_names,
                  'vote_skip': not kicked and name in vote_skip_names,
                })
        for name in _shadow_kicked_players:
            host_players.append({
              'name': name,
              'sid': '',
              'dup_index': 1,
              'dup_total': 1,
              'join_ms': 0,
              'ip': '',
              'same_ip': False,
              'submitted': name in submitted_names,
              'kicked': True,
              'host': False,
              'emoji_muted': name in _emoji_disabled_names,
              'messages_blocked': name in _message_blocked_names,
              'message_notifications_blocked': name in _message_notifications_blocked_names,
              'buzzer_locked': name in _buzzer_disabled_names,
              'vote_skip': False,
            })
        for _hsid in list(_host_sids):
            _socketio.emit('players_update', {'players': host_players}, to=_hsid)
