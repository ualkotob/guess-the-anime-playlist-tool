"""scoreboard_control.py — Scoreboard integration for Guess the Anime!

Handles:
  - Socket communication to the running scoreboard process
  - Process detection and launching
  - Score-change log reading
  - Rules file loading and formatting
  - GitHub release checking and exe downloading
"""

import json
import os
import re
import socket
import subprocess
import sys
import threading
import time

import requests

from core.game_state import state

# ── Paths (resolved relative to the project root, not the cwd) ────────────────
# When frozen by PyInstaller (--onefile), __file__ points into a temp extraction
# directory. sys.executable is always the real exe / script location.
if getattr(sys, "frozen", False):
    _ROOT_DIR = os.path.dirname(sys.executable)
else:
    _ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# ── Detection ─────────────────────────────────────────────────────────────────

AVAILABLE = (
    os.path.isfile(os.path.join(_ROOT_DIR, "scoreboard.exe")) or
    os.path.isfile(os.path.join(_ROOT_DIR, "scoreboard.py")) or
    os.path.isfile(os.path.join(_ROOT_DIR, "universal_scoreboard.exe")) or
    os.path.isfile(os.path.join(_ROOT_DIR, "universal_scoreboard.py"))
)

RULES_FOLDER   = os.path.join(_ROOT_DIR, "rules")
_DATA_FOLDER   = os.path.join(_ROOT_DIR, "scoreboard_data")
_GITHUB_REPO   = "ualkotob/universal-scoreboard"
_API_URL       = f"https://api.github.com/repos/{_GITHUB_REPO}/releases/latest"
_RELEASES_PAGE = f"https://github.com/{_GITHUB_REPO}/releases"

# ── Module state ──────────────────────────────────────────────────────────────

visible_hint      = None   # None = unknown, True = visible, False = hidden
_colors_sent      = False
_align_sent       = False

# ── Dependency callbacks (set by main app) ────────────────────────────────────

_colors_getter   = None   # callable() → (bg_color, text_color)
_inverted_getter = None   # callable() → bool


# ── Socket communication ──────────────────────────────────────────────────────

def send_command(cmd):
    """Send *cmd* to the scoreboard over localhost:5555 (non-blocking)."""
    global visible_hint
    _cmd = str(cmd).strip().lower()
    if _cmd == "show":
        visible_hint = True
    elif _cmd in ("hide", "quit"):
        visible_hint = False
    elif _cmd == "toggle":
        visible_hint = (not visible_hint) if isinstance(visible_hint, bool) else None

    def _worker():
        global _colors_sent, _align_sent
        try:
            s = socket.socket()
            s.connect(("localhost", 5555))
            s.sendall(cmd.encode())
            s.close()
            if not _colors_sent and state.config.SYNC_SCOREBOARD_COLORS:
                _colors_sent = True
                send_colors()
            if not _align_sent:
                _align_sent = True
        except ConnectionRefusedError:
            pass

    threading.Thread(target=_worker, daemon=True).start()


_is_running_cache = [0.0, False]   # [monotonic timestamp, last result]
_IS_RUNNING_TTL = 2.5              # seconds


def is_running(max_age=_IS_RUNNING_TTL):
    """Return True if the scoreboard is listening on port 5555.

    The probe opens a real TCP connection, so the result is cached for a short
    TTL — the web-toggle push calls this every second from the Tk main thread,
    and an unanswered connect blocks for up to its 0.1s timeout each time.
    Pass max_age=0 to force a fresh probe.
    """
    now = time.monotonic()
    if max_age > 0 and (now - _is_running_cache[0]) < max_age:
        return _is_running_cache[1]
    try:
        s = socket.socket()
        s.settimeout(0.1)
        s.connect(("localhost", 5555))
        s.close()
        result = True
    except (ConnectionRefusedError, OSError):
        result = False
    _is_running_cache[0] = now
    _is_running_cache[1] = result
    return result


def open_scoreboard():
    """Launch the scoreboard executable or script if not already running."""
    global visible_hint
    if is_running():
        return
    for exe in ("universal_scoreboard.exe", "scoreboard.exe"):
        if os.path.isfile(exe):
            visible_hint = True
            subprocess.Popen([exe], creationflags=subprocess.CREATE_NEW_CONSOLE)
            return
    for script in ("universal_scoreboard.py", "scoreboard.py"):
        if os.path.isfile(script):
            visible_hint = True
            subprocess.Popen([sys.executable, script], creationflags=subprocess.CREATE_NEW_CONSOLE)
            return


def launch_on_startup():
    """Launch the scoreboard at app startup (no-op if already running).

    Differs from open_scoreboard() on purpose: (a) it prefers the plain
    scoreboard.exe/.py over the universal build, and (b) it only falls back to a
    .py script when the app is not frozen — when frozen, sys.executable is this
    app's exe, not a Python interpreter, so launching a script that way would
    re-launch this program. Callers gate this on the LAUNCH_SCOREBOARD_ON_STARTUP
    config flag and AVAILABLE.
    """
    if is_running():
        return
    if os.path.isfile("scoreboard.exe"):
        subprocess.Popen(["scoreboard.exe"], creationflags=subprocess.CREATE_NEW_CONSOLE)
    elif os.path.isfile("universal_scoreboard.exe"):
        subprocess.Popen(["universal_scoreboard.exe"], creationflags=subprocess.CREATE_NEW_CONSOLE)
    elif not getattr(sys, "frozen", False):
        if os.path.isfile("scoreboard.py"):
            subprocess.Popen([sys.executable, "scoreboard.py"], creationflags=subprocess.CREATE_NEW_CONSOLE)
        elif os.path.isfile("universal_scoreboard.py"):
            subprocess.Popen([sys.executable, "universal_scoreboard.py"], creationflags=subprocess.CREATE_NEW_CONSOLE)


def send_colors(bg=None, text=None):
    """Send colour settings to the scoreboard.

    With no arguments the stored callback values are used; explicit *bg*/*text*
    override them. The sync setting is the authoritative gate for every send.
    """
    if not state.config.SYNC_SCOREBOARD_COLORS:
        return False
    if bg is None or text is None:
        if _colors_getter:
            _bg, _txt = _colors_getter()
            bg   = bg   or _bg
            text = text or _txt
    if bg and text:
        send_command(f"[COLORS][BACK]{bg}[TEXT]{text}")
        return True
    return False


def send_score(player_name, delta):
    """Tell the scoreboard to apply *delta* to *player_name*'s score."""
    send_command(f"[SCORE_WRITE][PLAYER]{player_name}[DELTA]{delta}")


def set_player_badge(
    player_name, key, text, priority=50, crossed_out=False
):
    """Set a short keyed status badge beside a scoreboard player."""
    player_name = str(player_name or '').strip()
    key = str(key or '').strip()
    text = str(text or '').strip()
    if not player_name or not key or not text:
        return
    try:
        priority = min(100, max(0, int(priority)))
    except (TypeError, ValueError):
        priority = 50
    payload = json.dumps(
        {
            "player": player_name,
            "key": key,
            "text": text[:8],
            "priority": priority,
            "crossed_out": bool(crossed_out),
        },
        ensure_ascii=False,
        separators=(',', ':'),
    )
    send_command(f"[PLAYER_BADGE]{payload}")


def clear_player_badge(player_name=None, key=None):
    """Clear one player's keyed badge, or every badge with that key."""
    payload = {}
    if player_name:
        payload["player"] = str(player_name).strip()
    if key:
        payload["key"] = str(key).strip()
    send_command(
        "[PLAYER_BADGE_CLEAR]"
        + json.dumps(payload, ensure_ascii=False, separators=(',', ':'))
    )


# ── Score-change log ──────────────────────────────────────────────────────────

def read_score_changes():
    """Read all score-change entries from scoreboard_data/score_changes.json."""
    try:
        path = os.path.join(_DATA_FOLDER, "score_changes.json")
        if not os.path.exists(path):
            return []
        changes = []
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    changes.append(json.loads(line))
        return changes
    except Exception as e:
        print(f"[Scoreboard] Error reading score changes: {e}")
        return []


def read_player_teams():
    """Return current team names keyed by player name (blank when unassigned).

    The scoreboard exports its current player rows to ``scoreboard_scores.json``.
    Older scoreboard builds may put a numeric internal team ID in that export;
    for those rows, use the display name persisted by the web host when it sent
    the team assignment command.
    """
    try:
        scores_path = os.path.join(_DATA_FOLDER, "scoreboard_scores.json")
        if not os.path.exists(scores_path):
            return {}
        with open(scores_path, "r", encoding="utf-8") as f:
            scores_data = json.load(f)

        web_assignments = {}
        assignments_path = os.path.join(_DATA_FOLDER, "web_team_assignments.json")
        if os.path.exists(assignments_path):
            try:
                with open(assignments_path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded, dict):
                    web_assignments = loaded
            except (OSError, json.JSONDecodeError):
                pass

        assignments_casefolded = {
            str(name).casefold(): str(team or "").strip()
            for name, team in web_assignments.items()
        }
        teams = {}
        for player in scores_data.get("players", []) or []:
            name = str(player.get("name", "") or "").strip()
            team = str(player.get("team", "") or "").strip()
            if team.isdigit():
                team = str(
                    web_assignments.get(name)
                    or assignments_casefolded.get(name.casefold(), "")
                ).strip()
            if name:
                teams[name] = team
        return teams
    except (OSError, json.JSONDecodeError, AttributeError):
        return {}


def add_score_changes_to_session(session_data):
    """Merge scoreboard score-change entries into *session_data* (in-place, no duplicates)."""
    player_teams = read_player_teams()
    teams_casefolded = {name.casefold(): team for name, team in player_teams.items()}

    # Team assignments can be made after a player's first score change. Refresh
    # entries already merged into the session so the saved JSON and text log
    # capture the final team grouping.
    for entry in session_data:
        if entry.get("type") != "scoreboard_score":
            continue
        player = str(entry.get("player", "") or "").strip()
        team = player_teams.get(player)
        if team is None:
            team = teams_casefolded.get(player.casefold())
        if team:
            entry["team"] = team
        elif team == "":
            entry.pop("team", None)

    existing_ts = {
        e.get("timestamp")
        for e in session_data
        if e.get("type") == "scoreboard_score"
    }
    for change in read_score_changes():
        if change.get("timestamp") in existing_ts:
            continue
        player = change["player"]
        team = str(change.get("team", "") or "").strip()
        if not team or team.isdigit():
            team = player_teams.get(player) or teams_casefolded.get(str(player).casefold(), "")
        session_entry = {
            "timestamp": change["timestamp"],
            "type":      "scoreboard_score",
            "player":    player,
            "old_score": change["old_score"],
            "new_score": change["new_score"],
            "delta":     change["delta"],
        }
        if team:
            session_entry["team"] = team
        session_data.append(session_entry)


# ── Rules ─────────────────────────────────────────────────────────────────────

# Default content written to "Example Rules.json" on first launch so users have
# a template to copy and edit.
_EXAMPLE_RULES = {
    "global_title": [
        "# **__RULES FOR GUESSING:__**"
    ],
    "standard": [
        "**2 PTs** Anime *(priority for full title)*",
        "> **+1 PT** OP/ED # *(e.g., Ending 2)*",
        "####### ",
        "**1 PT** Song Title / **1 PT** Artist/Band",
        "####### ",
        "*Copy and Edit this file to customize your rules.*"
    ],
    "lightning_anime": [
        "**1 PT** Anime *(full title not needed)*",
        "####### ",
        "Series accepted if title not said."
    ],
    "lightning_character": [
        "**2 PTs** Character *(full name priority)*",
        "**1 PT** Anime *(full title not needed)*",
        "####### ",
        "Series accepted if title not said."
    ],
    "lightning_trivia": [
        "**1 PT** Trivia Answer",
        "####### ",
        "Generated by AI, may be wrong."
    ],
    "global_end": [],
    "server_footer": [
        "# PLAY: **[URL]**"
    ]
}


def ensure_example_rules_file():
    """Create the rules folder and an 'Example Rules.json' template if missing."""
    os.makedirs(RULES_FOLDER, exist_ok=True)
    path = os.path.join(RULES_FOLDER, "Example Rules.json")
    if os.path.exists(path):
        return
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(_EXAMPLE_RULES, f, indent=4, ensure_ascii=False)
    except OSError as e:
        print(f"[Rules] Could not create example rules file: {e}")


def get_available_rules_files(folder=None):
    """Return a list of .json rule filenames in *folder*, always starting with ''."""
    folder = folder or RULES_FOLDER
    try:
        files = [
            f for f in os.listdir(folder)
            if f.endswith(".json") and os.path.isfile(os.path.join(folder, f))
        ]
        return [""] + sorted(files)
    except FileNotFoundError:
        return [""]


def load_rules(filename=None, folder=None):
    """Load a rules JSON from *folder*/*filename*.  Returns {} on failure or empty name."""
    folder = folder or RULES_FOLDER
    if not filename:
        return {}
    path = os.path.join(folder, filename)
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}
    except json.JSONDecodeError as e:
        print(f"[Scoreboard] Error parsing rules '{path}': {e}")
        return {}


_LINK_WIDTH = 30        # characters: longer links are split, as the scoreboard widens to its longest line


def _with_link(line, url):
    """Put *url* in place of [URL] in a server footer line.

    A long link goes on lines of its own under the text, at the size of the rules. It only breaks before
    a hyphen or the domain, so each line plainly carries on from the last.
    """
    if len(url) <= _LINK_WIDTH or "[URL]" not in line:
        return line.replace("[URL]", url)
    before, after = line.split("[URL]", 1)
    indent, heading, before = re.match(r"(>* ?)((?:#+ )?)(.*)", before).groups()

    # Bold and other styles that are on at [URL] have to end and start again on every line.
    styles = []
    for mark in re.findall(r"\*\*|__|~~|\*|_", before):
        styles.remove(mark) if mark in styles else styles.append(mark)
    start, end = "".join(styles), "".join(reversed(styles))
    before = before.rstrip()
    before = before[:-len(start)].rstrip() if start and before.endswith(start) else before + end
    after = after[len(end):].strip() if after.startswith(end) else start + after.strip()

    name, dot, domain = url.partition(".")
    parts = [""]
    for word in re.findall(r"-?[^-]+", name):
        if parts[-1] and len(parts[-1] + word) > _LINK_WIDTH:
            parts.append("")
        parts[-1] += word
    parts.append(dot + domain)
    lines = [indent + heading + before] if before else []
    lines += [indent + start + part + end for part in parts]
    if after:
        lines.append(indent + heading + after.replace("[URL]", url))
    return "\n".join(lines)


_last_rules = None      # the last set_rules() arguments, for resend_rules()
_party_rules = None     # a party game's rules, up in place of the file's while it's played
_AFTER_PARTY_MS = 500   # by then, what follows a party game has set its own rules


def resend_rules():
    """Send the last rules again, as when the players' link changes (the server footer shows it)."""
    if _last_rules is not None:
        set_rules(*_last_rules)


def set_party_rules(text):
    """Put a party game's rules on the scoreboard in place of the rules file's, or None to put those back.

    Without a rules file nothing goes up, as in a normal round. The file's come back a moment later, as another
    party game may follow at once: every command is sent on its own thread, so two close together could swap.
    """
    global _party_rules
    _party_rules = text
    if text:
        _send_rules()
    else:
        state.widgets.root.after(_AFTER_PARTY_MS, _send_rules)


def _file_rules(rules_dict, type):
    """The rules file's text for a kind of round: its title, that round's lines and its end."""
    section = {"anime": "lightning_anime", "character": "lightning_character",
               "trivia": "lightning_trivia"}.get(type, "standard")
    text = "\n".join(rules_dict.get("global_title", [])) + "\n" + "\n".join(rules_dict.get(section, []))
    if rules_dict.get("global_end"):
        text += "\n" + "\n".join(rules_dict["global_end"])
    return text


def _send_rules():
    """Send the scoreboard the rules that apply now, the party game's or the file's, with the players' link under them."""
    if _last_rules is None:
        return
    rules_dict, type, web_server, _push_web_toggles = _last_rules
    rules_txt = "[RULES]" + (_party_rules or _file_rules(rules_dict, type))
    if web_server is not None and web_server.is_running():
        url = web_server.get_url().replace("http://", "").replace("https://", "")
        footer = rules_dict.get("server_footer", [])
        if url and footer:      # no link yet while a quick tunnel is getting its own
            if _party_rules:
                rules_txt += "\n####### "       # (a small gap)
            for line in footer:
                rules_txt += "\n" + _with_link(line, url)
    send_command(rules_txt)


def set_rules(rules_dict, type=None, web_server=None, push_web_toggles=None):
    """Format *rules_dict* and send it to the web clients if running, and to the scoreboard (where a party game's
    rules stay up until it's over)."""
    global _last_rules
    if not rules_dict:
        return
    _last_rules = (rules_dict, type, web_server, push_web_toggles)

    if web_server is not None:
        web_header = "\n".join(rules_dict.get("global_title", []))
        web_rules = _file_rules(rules_dict, type)
        if web_header:
            web_rules = web_rules.replace(web_header, "", 1)
        web_server.set_rules_text(web_header, web_rules.strip())
        if web_server.is_running() and push_web_toggles:
            push_web_toggles()

    _send_rules()


# ── GitHub release helpers ────────────────────────────────────────────────────

def _fetch_latest_release():
    """Return (tag, download_url, body) for the latest scoreboard release, or raise."""
    resp = requests.get(_API_URL, timeout=10)
    resp.raise_for_status()
    data = resp.json()
    tag  = data.get("tag_name", "")
    body = data.get("body", "")
    url  = next(
        (a["browser_download_url"] for a in data.get("assets", [])
         if a["name"] == "universal_scoreboard.exe"),
        None,
    )
    return tag, url, body


def download_scoreboard(root, highlight_color, window_pos_fn, save_config_fn, on_complete_fn=None):
    """Show a confirmation dialog then download *universal_scoreboard.exe* from GitHub."""
    import tkinter as tk
    from tkinter import messagebox

    confirmed = messagebox.askyesno(
        "Download Universal Scoreboard",
        "Universal Scoreboard is a separate overlay program that works alongside "
        "the Guess the Anime! Playlist Tool.\n\n"
        "It shows a live scoreboard for your players during sessions, lets you "
        "adjust scores, archive past sessions, and more.\n\n"
        "Download universal_scoreboard.exe from GitHub?\n"
        "(~45 MB, saved next to this program)",
    )
    if not confirmed:
        return

    def _do_download():
        try:
            tag, url, _ = _fetch_latest_release()
            if not url:
                root.after(0, lambda: messagebox.showerror(
                    "Download Failed",
                    "Could not find universal_scoreboard.exe in the latest release.\n"
                    f"Please download manually:\n{_RELEASES_PAGE}",
                ))
                return

            dest = "universal_scoreboard.exe"
            with requests.get(url, stream=True, timeout=60) as r:
                r.raise_for_status()
                total      = int(r.headers.get("content-length", 0))
                downloaded = 0
                with open(dest + ".tmp", "wb") as f:
                    for chunk in r.iter_content(chunk_size=65536):
                        if chunk:
                            f.write(chunk)
                            downloaded += len(chunk)
                            if total:
                                pct = int(downloaded * 100 / total)
                                root.after(0, lambda p=pct: _sb_dl_progress(p))
            os.replace(dest + ".tmp", dest)

            global AVAILABLE
            AVAILABLE         = True
            save_config_fn()

            root.after(0, lambda: messagebox.showinfo(
                "Download Complete",
                f"universal_scoreboard.exe downloaded (version {tag}).\n\n"
                "You can now launch it from the FILE menu → Open Scoreboard.",
            ))
            if on_complete_fn:
                root.after(0, on_complete_fn)
        except Exception as e:
            try:
                os.remove("universal_scoreboard.exe.tmp")
            except OSError:
                pass
            err_msg = str(e)
            root.after(0, lambda: messagebox.showerror(
                "Download Failed",
                f"Could not download the scoreboard:\n{err_msg}\n\n"
                f"Download manually from:\n{_RELEASES_PAGE}",
            ))
        finally:
            root.after(0, _sb_dl_close)

    # Progress window
    _sb_dl_win = tk.Toplevel(root)
    _sb_dl_win.title("Downloading Scoreboard…")
    _sb_dl_win.configure(bg="black")
    _sb_dl_win.resizable(False, False)
    _sb_dl_win.transient(root)
    _sb_dl_win.grab_set()
    window_pos_fn(_sb_dl_win, offset_x=100, offset_y=100)
    tk.Label(_sb_dl_win, text="Downloading universal_scoreboard.exe…",
             bg="black", fg="white", font=("Arial", 11)).pack(padx=20, pady=(16, 6))
    _sb_pct_var = tk.StringVar(value="0%")
    tk.Label(_sb_dl_win, textvariable=_sb_pct_var,
             bg="black", fg=highlight_color, font=("Arial", 13, "bold")).pack(pady=(0, 16))

    def _sb_dl_progress(pct):
        try:
            _sb_pct_var.set(f"{pct}%")
            _sb_dl_win.update_idletasks()
        except Exception:
            pass

    def _sb_dl_close():
        try:
            _sb_dl_win.grab_release()
            _sb_dl_win.destroy()
        except Exception:
            pass

    threading.Thread(target=_do_download, daemon=True).start()
