"""Teams for the party games, shared by every game and kept for the whole app session.

Where teams come from: the scoreboard app's, while it's running and has any (its export, read through
scoreboard_control.read_player_teams); otherwise the ones the host sets in the game, on the web host page. Teams set in
the game go to the scoreboard too while it's running (the command the host page's own team editor sends), so the two
always match; a player the scoreboard hasn't got yet is added first, and the team is sent again until its export shows
it. Only the host sets teams: players can't choose their own.

A team exists while a player is on it, or while the host keeps it in the game's list of teams (a new team they're
about to fill). Names are the scoreboard's (its saved Teams list, then TEAM 1, TEAM 2...).
"""

import json
import os
import random
import time

from _app_scripts.file import scoreboard_control


REFRESH = 1.0           # seconds between looks at the scoreboard
RESEND = 3.0            # seconds before a team the scoreboard hasn't shown yet is sent again...
TRIES = 5               # ...this many times at most
MOST_TEAMS = 12

_local = {}             # casefolded name -> (name, team): the teams as the game knows them
_order = []             # team names in order, empty ones the host made included
_pending = {}           # casefolded name -> [name, team, sent at, tries]: sent to the scoreboard, not seen there yet
_kept_empty = set()     # teams the host added that nobody's on yet
_from_board = {}        # casefolded name -> team last seen on the scoreboard ("" for none)
_given_up = {}          # casefolded name -> team the scoreboard never showed after TRIES: not sent again by itself
_board = (-REFRESH, False, {})      # (looked at, running, {name: team})


def reset():
    """Forget every team (tests; a fresh app session starts this way)."""
    global _board
    _local.clear()
    _order.clear()
    _pending.clear()
    _kept_empty.clear()
    _given_up.clear()
    _from_board.clear()
    _board = (-REFRESH, False, {})


def _scoreboard(now):
    """(running, {name: team}) from the scoreboard, looked at no more than once a REFRESH."""
    global _board
    if now - _board[0] >= REFRESH:
        running = scoreboard_control.is_running()
        teams = scoreboard_control.read_player_teams() if running else {}
        _board = (now, running, teams)
    return _board[1], _board[2]


def scoreboard_running():
    return _board[1]


def saved_names():
    """The scoreboard's saved Teams list, if it has one."""
    path = os.path.join(scoreboard_control._DATA_FOLDER, "scoreboard_teams.json")
    try:
        with open(path, encoding="utf-8") as f:
            names = json.load(f)
    except (OSError, ValueError):
        return []
    return [str(name).strip() for name in names if str(name).strip()] if isinstance(names, list) else []


def _new_name(taken):
    """The next team name not in use: the scoreboard's saved ones first, then TEAM n."""
    folded = {name.casefold() for name in taken}
    for name in saved_names():
        if name.casefold() not in folded:
            return name
    number = 1
    while f"TEAM {number}".casefold() in folded:
        number += 1
    return f"TEAM {number}"


def _send(name, team, now, board_names):
    """Tell the scoreboard, adding the player first if it hasn't got them."""
    from _app_scripts.file.web_server import web_host_actions

    board_name = name.replace("[", "").replace("]", "").strip()
    if not board_name:
        return
    if board_name.casefold() not in board_names:
        scoreboard_control.send_command(f"[PLAYER_ADD][NAME]{board_name}")
    scoreboard_control.send_command(f"[PLAYER_SET_TEAM][NAME]{board_name}[TEAM]{team}")
    web_host_actions._save_team_assignment(board_name, team)


def _set(name, team, now, running, board_names):
    folded = name.casefold()
    team = str(team or "").strip()
    _given_up.pop(folded, None)
    if team:
        _local[folded] = (name, team)
        if team not in _order:
            _order.append(team)
    else:
        _local.pop(folded, None)
    if running:
        _pending[folded] = [name, team, now, 1]
        _send(name, team, now, board_names)


def sync(names, now=None):
    """The teams of the players named: ({name: team}, team names in order, source), source "scoreboard" while the
    scoreboard has teams, "game" when they're set here, None when there are none. Follows the scoreboard, sends it the
    game's teams it hasn't shown yet, and puts anyone without a team on the smallest one while there are teams."""
    now = time.monotonic() if now is None else now
    running, board = _scoreboard(now)
    board_folded = {name.casefold(): team for name, team in board.items()}
    board_has_teams = running and any(board.values())
    if running:
        for folded, team in board_folded.items():
            pending = _pending.get(folded)
            if pending and pending[1] != team:
                continue                # sent from here, not there yet
            _pending.pop(folded, None)
            last = _from_board.get(folded)
            _from_board[folded] = team
            # While the scoreboard has teams it leads; without, only a change made there counts (a team cleared).
            if not board_has_teams and (last is None or last == team):
                continue
            if team:
                previous = _local.get(folded)
                _local[folded] = (previous[0] if previous else folded, team)
                if team not in _order:
                    _order.append(team)
            else:
                _local.pop(folded, None)
    if running and not board_has_teams:
        # The scoreboard has none: it gets the game's (unless they've only just been sent).
        for folded, (name, team) in list(_local.items()):
            if folded not in _pending and _given_up.get(folded) != team:
                _pending[folded] = [name, team, now, 1]
                _send(name, team, now, board_folded)
    for folded, pending in list(_pending.items()):
        name, team, sent, tries = pending
        if not running or board_folded.get(folded, "") == team:
            _pending.pop(folded, None)
        elif now - sent >= RESEND:
            if tries >= TRIES:
                _pending.pop(folded, None)
                _given_up[folded] = team
            else:
                pending[2], pending[3] = now, tries + 1
                _send(name, team, now, board_folded)
    for name in names:          # names as the game spells them
        folded = name.casefold()
        if folded in _local and _local[folded][0] != name:
            _local[folded] = (name, _local[folded][1])
    teams = {name: _local[name.casefold()][1] for name in names if name.casefold() in _local}
    if teams:
        sizes = {team: 0 for team in _order}
        for team in teams.values():
            sizes[team] = sizes.get(team, 0) + 1
        for name in names:
            if name not in teams:       # a newcomer: the smallest team, the host can move them
                team = min(sizes, key=lambda one: (sizes[one], _order.index(one) if one in _order else 0))
                _set(name, team, now, running, board_folded)
                teams[name] = team
                sizes[team] += 1
    in_use = set(teams.values())
    order = [team for team in _order if team in in_use or team in _kept_empty]
    order += sorted(team for team in in_use if team not in order)
    source = ("scoreboard" if board_has_teams else "game") if teams or order else None
    return teams, order, source



def move(name, team, now=None):
    """The host puts a player on a team ("" takes them off every team)."""
    now = time.monotonic() if now is None else now
    running, board = _scoreboard(now)
    _set(name, team, now, running, {key.casefold() for key in board})
    _kept_empty.discard(team)


def set_count(names, count, now=None):
    """The host wants this many teams: a new one starts empty, ready to fill; a removed one's players go to the
    smallest of the rest. None takes everyone off their teams."""
    now = time.monotonic() if now is None else now
    teams, order, _source = sync(names, now)
    count = max(0, min(MOST_TEAMS, count, max(1, len(names))))
    if count and not teams:
        randomize(names, count, now)        # no teams yet: everyone's dealt into them
        return
    running, board = _scoreboard(now)
    board_names = {key.casefold() for key in board}
    if count == 0:
        for name in teams:
            _set(name, "", now, running, board_names)
        _order.clear()
        _kept_empty.clear()
        return
    while len(order) < count:
        team = _new_name(order)
        order.append(team)
        _order.append(team)
        _kept_empty.add(team)
    keep, gone = order[:count], order[count:]
    sizes = {team: sum(1 for one in teams.values() if one == team) for team in keep}
    for name, team in teams.items():
        if team in gone:
            target = min(keep, key=lambda one: (sizes[one], keep.index(one)))
            sizes[target] += 1
            _set(name, target, now, running, board_names)
    for team in gone:
        _kept_empty.discard(team)
        if team in _order:
            _order.remove(team)


def randomize(names, count=None, now=None, rng=None):
    """The host deals the players into teams at random: as many teams as now (2 if there are none), the current
    names kept."""
    now = time.monotonic() if now is None else now
    teams, order, _source = sync(names, now)
    count = max(1, min(MOST_TEAMS, count or len(order) or 2, max(1, len(names))))
    order = list(order[:count])
    while len(order) < count:
        order.append(_new_name(order))
    players = list(names)
    (rng or random).shuffle(players)
    running, board = _scoreboard(now)
    board_names = {key.casefold() for key in board}
    _order[:] = order
    _kept_empty.clear()
    for index, name in enumerate(players):
        _set(name, order[index % count], now, running, board_names)
