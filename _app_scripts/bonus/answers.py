"""Bonus-round web-answer scoring + polling.

Owns the scorer for every bonus-question type (numeric proximity, multiple
choice, tags, characters, fixed_mc, yt_bonus, studio/artist/song), the
reveal/score-hint submission path called from `bonus.reset_bonus()`, the
right-column bonus-answers list, and the 1-second poll loop that drains
`web_server.get_answers()` / `get_served()` / `get_removals()` / `get_emojis()`
and watches `scoreboard_data/*.json` mtimes for color/score/team updates.

The scoreboard senders are thin pass-throughs to `scoreboard_control`;
`selected_rules_file` lives in `state.config`.
"""

import os
import json
import sys
import threading
import webbrowser
from datetime import datetime
from tkinter import messagebox

from core.app_logging import log_exception
from core.game_state import state
import _app_scripts.bonus.bonus as bonus
import _app_scripts.file.web_server.web_server as web_server
import _app_scripts.file.web_server.web_tunnels as web_tunnels
import _app_scripts.file.session_stats as session_stats
import _app_scripts.file.scoreboard_control as scoreboard_control
import _app_scripts.file.session_end as session_end
import _app_scripts.search.search as search_ops
import _app_scripts.playback.blind_screen as blind_screen
import _app_scripts.toggles.censors as censors
import _app_scripts.ui.lists as lists
import _app_scripts.ui.windowing as windowing
import _app_scripts.queue_round.fixed_lightning_actions as fixed_lightning_actions
from _app_scripts.queue_round.lightning_rounds import (
    peek_dispatch, peek_overlay, edge_overlay, grow_overlay, filter_overlay,
)


_scoreboard_colors_mtime = 0.0
_scoreboard_scores_version = None
_scoreboard_teams_mtime = 0.0
_last_pushed_scores_snapshot: dict = {}
_last_player_names_revision = None
_web_poll_job = None


def _load_web_team_assignments():
    path = os.path.join('scoreboard_data', 'web_team_assignments.json')
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _load_scoreboard_config():
    path = os.path.join('scoreboard_data', 'scoreboard_config.json')
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


# NOTE: the game app deliberately has NO direct Google Sheets access. The
# scoreboard app owns the spreadsheet (config + credentials) and exports
# everything the game needs as files in scoreboard_data/ (scores incl. per-
# player team, colors, team names) plus port-5555 commands. A 2026-06-25
# change briefly violated that boundary by fetching team assignments from the
# sheet directly on the Tk main thread (~1s of HTTPS every 6s = session-long
# UI stalls); teams now ride along in scoreboard_scores.json instead.


def _looks_like_scoreboard_team_id(value):
    return str(value or '').strip().isdigit()


def _apply_web_team_assignments(scores_data):
    """Resolve displayable teams for the web scoreboard.

    Team names arrive in scoreboard_scores.json (the scoreboard exports its
    sheet's TEAM column directly). Some scoreboard versions instead export a
    numeric internal team ID. Only those numeric IDs are resolved through the
    assignment that the web host persisted when it sent PLAYER_SET_TEAM. A
    blank exported team is authoritative: it means the player is not currently
    on a team and must not inherit an assignment from an earlier session.
    """
    if not scores_data:
        return scores_data
    web_assignments = _load_web_team_assignments()
    copied = dict(scores_data)
    players = []
    for player in copied.get('players', []) or []:
        p = dict(player)
        name = str(p.get('name', '') or '').strip()
        exported_team = str(p.get('team', '') or '').strip()
        if _looks_like_scoreboard_team_id(exported_team):
            p['team'] = str(web_assignments.get(name, '') or '').strip()
        players.append(p)
    copied['players'] = players
    return copied


def _score_bonus_answers(answers, q_type, correct):
    """Compute scores for all answers. Returns {name: pts} (float) in submission order,
    first answer per player wins. Returns empty dict if scoring is not possible."""
    result = {}
    if correct is None or not answers:
        return result

    if q_type in ("year", "members", "popularity", "score"):
        _s = state.playback.bonus_settings.get(q_type, {})
        _def = bonus.BONUS_SETTINGS_DEFAULT[q_type]
        if state.lightning.light_round_started:
            _pt_close = float(_s.get("lightning_points_close", _s.get("points_close", _def["points_close"])))
            _pt_exact = float(_s.get("lightning_points_exact", _s.get("points_exact", _def["points_exact"])))
        else:
            _pt_close = float(_s.get("points_close", _def["points_close"]))
            _pt_exact = float(_s.get("points_exact", _def["points_exact"]))
        try:
            correct_val = float(correct)
        except (TypeError, ValueError):
            return result
        seen = {}
        for entry in answers:
            name = entry["name"].strip()
            if name and name not in seen:
                try:
                    seen[name] = float(entry["answer"].replace(",", ""))
                except ValueError:
                    pass
        if not seen:
            return result
        closest_delta = min(abs(v - correct_val) for v in seen.values())
        # Threshold for "exact" on percentage-scaled types: configurable per type.
        _members_pct = float(state.playback.bonus_settings.get("members", {}).get("exact_pct", 0.10))
        _popularity_pct = float(state.playback.bonus_settings.get("popularity", {}).get("exact_pct", 0.10))
        for name, guess in seen.items():
            if abs(guess - correct_val) <= closest_delta:
                if q_type == "members":
                    exact = correct_val == 0 or (abs(guess - correct_val) / abs(correct_val)) <= _members_pct
                elif q_type == "popularity":
                    exact = correct_val == 0 or (abs(guess - correct_val) / abs(correct_val)) <= _popularity_pct
                elif q_type == "score":
                    exact = round(guess, 1) == round(correct_val, 1)
                else:
                    exact = guess == correct_val
                result[name] = _pt_exact if exact else _pt_close
            else:
                result[name] = 0.0

    elif q_type == "multiple":
        _s = state.playback.bonus_settings.get("multiple", {})
        _def_multiple = bonus.BONUS_SETTINGS_DEFAULT["multiple"]
        _pts = float(_s.get("lightning_points" if state.lightning.light_round_started else "points",
                             _def_multiple["lightning_points"] if state.lightning.light_round_started else _def_multiple["points"]))
        seen = set()
        for entry in answers:
            name = entry["name"].strip()
            if name and name not in seen:
                seen.add(name)
                result[name] = _pts if entry["answer"].strip().lower() == str(correct).strip().lower() else 0.0

    elif q_type in ("studio", "artist", "song"):
        seen = set()
        for entry in answers:
            name = entry["name"].strip()
            if name and name not in seen:
                seen.add(name)
                _s = state.playback.bonus_settings.get(q_type, {})
                _def_choice = bonus.BONUS_SETTINGS_DEFAULT[q_type]
                _pts = float(_s.get("lightning_points" if state.lightning.light_round_started else "points", _def_choice["lightning_points"] if state.lightning.light_round_started else _def_choice["points"]))
                result[name] = _pts if entry["answer"].strip().lower() == str(correct).strip().lower() else 0.0

    elif q_type == "fixed_mc":
        _pts = float((state.lightning.fixed_current_round or {}).get("mc_points", 1))
        seen = set()
        for entry in answers:
            name = entry["name"].strip()
            if name and name not in seen:
                seen.add(name)
                result[name] = _pts if entry["answer"].strip().lower() == str(correct).strip().lower() else 0.0

    elif q_type == "yt_bonus":
        _pts = float(bonus._yt_bonus_pts)
        seen = set()
        for entry in answers:
            name = entry["name"].strip()
            if name and name not in seen:
                seen.add(name)
                result[name] = _pts if entry["answer"].strip().lower() == str(correct).strip().lower() else 0.0

    elif q_type == "tags":
        _s = state.playback.bonus_settings.get("tags", {})
        _def_tags = bonus.BONUS_SETTINGS_DEFAULT["tags"]
        if state.lightning.light_round_started:
            _pt_tag = float(_s.get("lightning_points_per_tag", _s.get("points_per_tag", _def_tags["points_per_tag"])))
        else:
            _pt_tag = float(_s.get("points_per_tag", _def_tags["points_per_tag"]))
        correct_tags = {t.strip().lower() for t in correct} if isinstance(correct, (list, set)) else set()
        seen = set()
        for entry in answers:
            name = entry["name"].strip()
            if name and name not in seen:
                seen.add(name)
                picked = [t.strip().lower() for t in entry["answer"].split(",") if t.strip()]
                if picked:
                    right = sum(1 for t in picked if t in correct_tags)
                    wrong = len(picked) - right
                    result[name] = max(0.0, _pt_tag * right - _pt_tag * wrong)

    elif q_type == "characters":
        _s = state.playback.bonus_settings.get("characters", {})
        _def_chars = bonus.BONUS_SETTINGS_DEFAULT["characters"]
        if state.lightning.light_round_started:
            _pt_char = float(_s.get("lightning_points_per_correct", _def_chars["lightning_points_per_correct"]))
        else:
            _pt_char = float(_s.get("points_per_correct", _def_chars["points_per_correct"]))
        correct_labels = {l.strip().upper() for l in correct} if isinstance(correct, (list, set)) else set()
        seen = set()
        for entry in answers:
            name = entry["name"].strip()
            if name and name not in seen:
                seen.add(name)
                picked = [l.strip().upper() for l in entry["answer"].split(",") if l.strip()]
                right = sum(1 for l in picked if l in correct_labels)
                result[name] = _pt_char * right

    return result


def _evaluate_and_submit_bonus_answers():
    """Called from reset_bonus() to score collected answers and push deltas to the sheet."""
    answers  = bonus._pending_bonus_answers[:]
    correct  = bonus._bonus_correct_answer
    q_type   = bonus.guessing_extra          # still set at this point (cleared after we return)

    scores = _score_bonus_answers(answers, q_type, correct) if (answers and correct is not None) else {}

    score_hints: dict = {}
    if q_type in ("year", "score", "members", "popularity") and scores:
        _s   = state.playback.bonus_settings.get(q_type, {})
        _def = bonus.BONUS_SETTINGS_DEFAULT[q_type]
        _is_light = state.lightning.light_round_started
        _pts_exact = float(_s.get("lightning_points_exact" if _is_light else "points_exact",
                                  _def["lightning_points_exact" if _is_light else "points_exact"]))
        for name, pts in scores.items():
            if pts == 0.0:
                score_hints[name] = "none"
            elif pts >= _pts_exact:
                score_hints[name] = "exact"
            else:
                score_hints[name] = "close"

    if correct is not None and q_type:
        if isinstance(correct, list):
            correct_display = ", ".join(str(t) for t in correct)
        else:
            correct_display = str(correct)
        web_server.reveal_answer(
            correct_display,
            q_type=q_type,
            correct_tags=list(correct) if isinstance(correct, (list, set)) else None,
            score_hints=score_hints or None,
            player_scores=scores or None,
        )
    bonus._pending_bonus_answers.clear()
    bonus._bonus_correct_answer = None

    if answers and q_type:
        seen_names = set()
        log_entries = []
        for e in answers:
            name = e["name"].strip()
            if name and name not in seen_names:
                seen_names.add(name)
                log_entries.append({"name": name, "answer": e["answer"], "pts": scores.get(name, 0)})
        session_stats.add_entry({
            "type": "bonus_question",
            "timestamp": datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            "q_type": q_type,
            "correct": correct,
            "answers": log_entries,
        })
        session_stats.save_session_history(create_text_file=False)

    if not (answers and correct is not None and web_server.is_running()):
        return

    for name, pts in scores.items():
        if pts > 0:
            scoreboard_control.send_score(name, pts)
        answer = next((e["answer"] for e in answers if e["name"].strip() == name), "?")
        print(f"[BONUS] {name}: {answer!r} → +{pts}")


def _preview_bonus_points(answers, q_type, correct):
    """Return {name: display_str} using the shared scorer. Empty string = submitted but not scoring."""
    scores = _score_bonus_answers(answers, q_type, correct)
    result = {}
    for name, pts in scores.items():
        if pts > 0:
            n = int(pts) if pts == int(pts) else pts
            result[name] = f"[+{n}]"
        else:
            result[name] = ""
    return result


def _remove_pending_answer(name, answer=None):
    """Drop all of a player's pending answers, or only the one matching answer.

    Returns True if anything was removed.
    """
    answers = bonus._pending_bonus_answers
    if answer is None:
        before = len(answers)
        answers[:] = [e for e in answers if e["name"].strip() != name]
        return len(answers) != before
    for i, e in enumerate(answers):
        if e["name"].strip() == name and e["answer"] == answer:
            del answers[i]
            return True
    return False


def _refresh_bonus_answer_list():
    """Show or update the bonus-answers list in the right column.
    Only acts if no other list is open, or if the bonus-answers list is already open."""
    if state.lists.list_loaded is not None and state.lists.list_loaded != "bonus_answers":
        return
    if not bonus._pending_bonus_answers:
        return  # Leave list as-is (shows last content after round ends; closed via K)

    preview = _preview_bonus_points(bonus._pending_bonus_answers, bonus.guessing_extra, bonus._bonus_correct_answer)

    # Buzzer rounds list every buzz (multi-buzz can give a player several);
    # other rounds show each player's first answer.
    is_buzzer = bonus.guessing_extra == "buzzer"
    rows = {}
    for i, entry in enumerate(bonus._pending_bonus_answers):
        name = entry["name"].strip()
        key = i if is_buzzer else name
        if name and key not in rows:
            pts_str = preview.get(name, "")
            rows[key] = (name, {"answer": entry["answer"], "pts": pts_str})

    content = {str(i): v for i, v in enumerate(rows.values())}

    def _name_func(key, value):
        name, info = value
        pts = info["pts"]
        answer = info["answer"]
        if bonus.guessing_extra == "freeform":
            pts_col = ""
        elif pts:
            pts_col = f"{pts:<5} "
        else:
            pts_col = "      "
        budget = 47 - len(pts_col) - 2
        name_min = budget // 4
        name_used = max(name_min, min(len(name), budget - len(answer)))
        answer_used = budget - name_used
        if len(name) > name_used:
            name = name[:name_used - 1] + "…"
        if len(answer) > answer_used:
            answer = answer[:answer_used - 1] + "…"
        return f"{pts_col}{name}: {answer}"

    def _do_remove_bonus_answer(idx):
        items = list(rows.values())
        if idx < 0 or idx >= len(items):
            return
        name, info = items[idx]
        if not state.lists._list_action_from_keyboard:
            if not messagebox.askyesno("Remove Submission", f"Remove {name}'s submission?"):
                return
        if is_buzzer:
            _remove_pending_answer(name, info["answer"])
            web_server.remove_answer_entry(name, info["answer"])
        else:
            _remove_pending_answer(name)
            web_server.remove_answer_by_name(name)
        if bonus._pending_bonus_answers:
            _refresh_bonus_answer_list()
        else:
            lists._close_list(state.widgets.right_column)

    lists.show_list("bonus_answers", state.widgets.right_column, content, _name_func,
              _do_remove_bonus_answer, -1, update=True, title="BONUS QUESTION ANSWERS", show_numbers=False)


def _push_web_teams():
    """Read team names from shared file and push to web clients."""
    try:
        path = os.path.join('scoreboard_data', 'scoreboard_teams.json')
        if os.path.exists(path):
            with open(path, 'r', encoding='utf-8') as f:
                names = json.load(f)
            web_server.push_teams(names)
    except Exception as e:
        print(f"Error pushing teams: {e}")


def _push_web_scores(*, to_sid=None):
    """Send the current scoreboard export, returning whether it was read."""
    global _last_pushed_scores_snapshot, _last_player_names_revision
    try:
        path = os.path.join('scoreboard_data', 'scoreboard_scores.json')
        if os.path.exists(path):
            with open(path, 'r', encoding='utf-8') as f:
                scores_data = json.load(f)
            # The companion marks completed name refreshes on the existing score export.
            revision = scores_data.pop('player_names_revision', None)
            if revision is not None and revision != _last_player_names_revision:
                web_server.refresh_player_names()
                _last_player_names_revision = revision
            try:
                prev = dict(_last_pushed_scores_snapshot or {})
                cur_players = [(str(p.get('name', '') or ''), float(p.get('score', 0.0) or 0.0), str(p.get('team','') or '')) for p in scores_data.get('players', [])]
                cur = {n: (s, t) for (n, s, t) in cur_players}
                prev_names = set(prev.keys())
                cur_names = set(cur.keys())
                removed = prev_names - cur_names
                added = cur_names - prev_names
                if removed and added:
                    pairs = []
                    for old in list(removed):
                        old_score, old_team = prev.get(old, (None, None))
                        candidates = [n for n in added if cur.get(n) == (old_score, old_team)]
                        if len(candidates) == 1:
                            new = candidates[0]
                            pairs.append((old, new))
                            added.remove(new)
                    if pairs:
                        for old_name, new_name in pairs:
                            changed = False
                            renamed_sids = []
                            for sid, pname in list(web_server._connected_players.items()):
                                if sid in web_server._host_sids:
                                    continue
                                if pname == old_name:
                                    web_server._connected_players[sid] = new_name
                                    changed = True
                                    renamed_sids.append(sid)
                            if old_name in web_server._shadow_kicked_players and new_name not in web_server._shadow_kicked_players:
                                web_server._shadow_kicked_players[new_name] = web_server._shadow_kicked_players.pop(old_name)
                            if old_name in web_server._pending_selections:
                                old_pending = web_server._pending_selections.pop(old_name)
                                if new_name not in web_server._pending_selections:
                                    web_server._pending_selections[new_name] = old_pending
                            for a in web_server._submitted_answers:
                                if a.get('name') == old_name:
                                    a['name'] = new_name
                            if old_name in web_server._player_colors and new_name not in web_server._player_colors:
                                web_server._player_colors[new_name] = web_server._player_colors.pop(old_name)
                                try:
                                    clr = web_server._player_colors.get(new_name) or {}
                                    web_server._write_color_command(new_name, str(clr.get('bg', '') or ''), str(clr.get('text', '') or ''))
                                except Exception:
                                    pass
                            if changed:
                                web_server._broadcast_players_update()
                                web_server._emit_peer_answers_update()
                                for sid in renamed_sids:
                                    try:
                                        web_server._socketio.emit('name_forced', {'name': new_name}, to=sid)
                                    except Exception:
                                        pass
                                for sid in list(web_server._host_sids):
                                    try:
                                        web_server._socketio.emit('answer_update', {'answers': list(web_server._submitted_answers)}, to=sid)
                                    except Exception:
                                        pass
            except Exception:
                pass
            try:
                _last_pushed_scores_snapshot = { str(p.get('name','') or ''): (float(p.get('score',0.0) or 0.0), str(p.get('team','') or '')) for p in scores_data.get('players', []) }
            except Exception:
                pass
            cfg_path = os.path.join('scoreboard_data', 'scoreboard_config.json')
            if os.path.exists(cfg_path):
                try:
                    with open(cfg_path, 'r', encoding='utf-8') as cf:
                        sb_cfg = json.load(cf)
                    style = sb_cfg.get('style', {})
                    scores_data['auto_send']      = bool(style.get('delta_auto_send',     {}).get('selected', True))
                    scores_data['delay_together'] = bool(style.get('delta_delay_together', {}).get('selected', False))
                    scores_data['commit_delay']   = int(style.get('delta_commit_delay',   {}).get('selected', 1500))
                    scores_data['score_font']     = str(style.get('score_font', {}).get('selected', 'Consolas'))
                    scores_data['name_font']      = str(style.get('score_font', {}).get('selected', 'Consolas'))
                    scores_data['player_sort']    = str(style.get('player_sort',        {}).get('selected', 'points'))
                except Exception:
                    pass
            scores_data = _apply_web_team_assignments(scores_data)
            if to_sid is None:
                web_server.push_scores(scores_data)
            else:
                web_server.push_scores(scores_data, to_sid=to_sid)
            return True
    except Exception as e:
        print(f"Error pushing scores: {e}")
    return False


def _push_web_toggles():
    """Push current toggle states to all web host clients."""
    from _app_scripts.queue_round import (abridged, bidding_war, bingo, cash_out, casting, crossover, doodle_chain, fake_title,
                                          fan_art,
                                          getting_warmer, higher_lower, hot_takes, imposter, key_frame, majority, not_this_year, overlap, party,
                                          plot_points, ranking, safe_bet, storyteller, timeline, vibe_check, whod_win, witness)
    from _app_scripts.queue_round import bingo_cards

    # Kept in sync even while stopped so preset changes reach the buzz gate.
    web_server.set_multi_buzz(bool(state.playback.bonus_settings.get(
        "buzzer", bonus.BONUS_SETTINGS_DEFAULT["buzzer"]).get("multi_buzz", False)))
    if not web_server.is_running():
        return
    web_server.set_vote_skip_enabled(state.controls.vote_skip_enabled)
    if not state.playback.fl_rounds_list:
        fixed_lightning_actions.load_fixed_lightning_rounds(filter_missing_themes=True)
    fn = state.playback.currently_playing.get("filename", "")
    _all_censors = censors.get_file_censors(fn) or [] if fn else []
    censor_count      = sum(1 for c in _all_censors if not c.get('nsfw'))
    censor_nsfw_count = sum(1 for c in _all_censors if c.get('nsfw'))
    mute_state = state.controls.light_muted if (state.lightning.light_mode or state.lightning.light_round_started) else state.controls.disable_video_audio
    scoreboard_open = bool(scoreboard_control.is_running())
    scoreboard_visible = bool(scoreboard_open and (scoreboard_control.visible_hint is not False))
    web_server.push_toggles({
        "blind":        blind_screen.black_overlay is not None,
        "reveal":         bool(peek_dispatch.is_peek_active()),
        "mute":         bool(mute_state),
        "censors":      censors.censors_enabled,
        "censors_nsfw": censors.censors_nsfw_enabled,
        "shortcuts":    not state.controls.disable_shortcuts,
        "dock":         bool(windowing.is_docked()),
        "info_start":   bool(state.controls.auto_info_start),
        "info_end":     bool(state.controls.auto_info_end),
        "vote_skip":    bool(state.controls.vote_skip_enabled),
        "queue_on_screen": bool(state.controls.show_queue_on_screen),
        "info_popup":   bool(state.info_display._title_popup_intent and not state.info_display.title_info_only),
        "title_popup":  bool(state.info_display._title_popup_intent and state.info_display.title_info_only),
        "artist_popup": bool(state.info_display._title_popup_intent and state.info_display.artist_info_display),
        "studio_popup": bool(state.info_display._title_popup_intent and state.info_display.studio_info_display),
        "season_popup": bool(state.info_display._title_popup_intent and state.info_display.season_info_display),
        "year_popup":   bool(state.info_display._title_popup_intent and state.info_display.year_info_display),
        "censor_count": censor_count,
        "censor_nsfw_count": censor_nsfw_count,
        "queue_blind":   bool(blind_screen.blind_round_toggle),
        "queue_reveal":    bool(peek_dispatch.peek_round_toggle),
        "queue_mute_reveal": bool(peek_dispatch.mute_peek_round_toggle),
        "queued_peek_variant": peek_dispatch._queued_peek_variant[0] or "",
        "live_peek_variant": (
            "slice" if peek_overlay.peek_overlay1
            else "edge" if edge_overlay.edge_overlay_box
            else "grow" if grow_overlay.grow_overlay_boxes
            else (filter_overlay._filter_vf_variant or "") if filter_overlay.filter_vf_active
            else ""
        ),
        "light_mode":    state.lightning.light_mode or "",
        "has_fixed_lightning": bool(state.playback.fl_rounds_list),
        "has_youtube":   bool(state.metadata.youtube_metadata.get("videos")),
        "yt_queued":     bool(state.playback.youtube_queue),
        "fl_queued":     bool(state.lightning.fixed_lightning_queue),
        "fl_active":     bool(state.lightning.fixed_lightning_round_playlist_data),
        "search_queued": bool(search_ops.search_queue),
        "party_game_options": party.game_options(),
        "show_retired_party_games": state.config.show_retired_party_games,
        "storyteller_queued": storyteller.queued(),
        "storyteller_active": storyteller.active(),
        "timeline_queued": timeline.queued(),
        "timeline_active": timeline.active(),
        "imposter_queued": imposter.queued(),
        "imposter_active": imposter.active(),
        "crossover_queued": crossover.queued(),
        "crossover_active": crossover.active(),
        "higher_lower_queued": higher_lower.queued(),
        "higher_lower_active": higher_lower.active(),
        "majority_queued": majority.queued(),
        "majority_active": majority.active(),
        "fake_title_queued": fake_title.queued(),
        "fake_title_active": fake_title.active(),
        "fan_art_queued": fan_art.queued(),
        "fan_art_active": fan_art.active(),
        "hot_takes_queued": hot_takes.queued(),
        "hot_takes_active": hot_takes.active(),
        "whod_win_queued": whod_win.queued(),
        "whod_win_active": whod_win.active(),
        "safe_bet_queued": safe_bet.queued(),
        "safe_bet_active": safe_bet.active(),
        "plot_points_queued": plot_points.queued(),
        "plot_points_active": plot_points.active(),
        "vibe_check_queued": vibe_check.queued(),
        "vibe_check_active": vibe_check.active(),
        "bidding_war_queued": bidding_war.queued(),
        "bidding_war_active": bidding_war.active(),
        "abridged_queued": abridged.queued(),
        "abridged_active": abridged.active(),
        "bingo_queued": bingo.queued(),
        "bingo_active": bingo.active(),
        "bingo_cards_on": bingo_cards.enabled(),
        "witness_queued": witness.queued(),
        "witness_active": witness.active(),
        "casting_queued": casting.queued(),
        "casting_active": casting.active(),
        "doodle_chain_queued": doodle_chain.queued(),
        "doodle_chain_active": doodle_chain.active(),
        "key_frame_queued": key_frame.queued(),
        "key_frame_active": key_frame.active(),
        "cash_out_queued": cash_out.queued(),
        "cash_out_active": cash_out.active(),
        "getting_warmer_queued": getting_warmer.queued(),
        "getting_warmer_active": getting_warmer.active(),
        "ranking_queued": ranking.queued(),
        "ranking_active": ranking.active(),
        "not_this_year_queued": not_this_year.queued(),
        "not_this_year_active": not_this_year.active(),
        "overlap_queued": overlap.queued(),
        "overlap_active": overlap.active(),
        "difficulty":    state.metadata.playlist.get("difficulty", 2),
        "auto_bonus_start": state.controls.auto_bonus_start,
        "auto_reveal_start": state.controls.auto_reveal_start or "",
        "auto_reveal_variant": state.controls.auto_reveal_variant or "",
        "auto_reveal_seconds": state.controls.auto_reveal_seconds,
        "active_bonus": bonus.guessing_extra,
        "buzzer_pause": bool(state.playback.bonus_settings.get(
            "buzzer", bonus.BONUS_SETTINGS_DEFAULT["buzzer"]).get("pause_on_buzz", False)),
        "buzzer_timer_seconds": int(state.playback.bonus_settings.get(
            "buzzer", bonus.BONUS_SETTINGS_DEFAULT["buzzer"]).get("answer_timer_seconds", 0) or 0),
        "buzzer_multi": bool(state.playback.bonus_settings.get(
            "buzzer", bonus.BONUS_SETTINGS_DEFAULT["buzzer"]).get("multi_buzz", False)),
        "end_session_popup": bool(session_end.end_message_window),
        "scoreboard_open": scoreboard_open,
        "scoreboard_visible": scoreboard_visible,
        "session_history_count": session_stats.get_themes_played_count(),
        "selected_rules_file": state.config.selected_rules_file,
        "selected_light_mode_settings": state.settings_presets.selected_light_mode_settings,
        "autoplay_fullscreen": bool(state.controls.autoplay_fullscreen),
        "always_on_top": bool(state.controls.mpv_always_on_top),
        "bonus_menu_visibility": {
            t: state.playback.bonus_settings.get(t, {}).get("show_in_menu", True)
            for t in ("freeform", "buzzer", "multiple", "year", "score", "members",
                      "popularity", "tags", "studio", "artist", "song", "characters")
        },
        "reveal_variant_menu_visibility": dict(
            state.playback.lightning_mode_settings.get("reveal", {}).get("show_in_menu", {})
        ),
    })


def toggle_vote_skip():
    """Enable or disable post-reveal majority vote-skipping for web players."""
    state.controls.vote_skip_enabled = not state.controls.vote_skip_enabled
    web_server.set_vote_skip_enabled(state.controls.vote_skip_enabled)
    _push_web_toggles()
    print("Web Vote Skip Enabled: " + str(state.controls.vote_skip_enabled))


def _poll_web_answers():
    """Accumulate web answers while a bonus question is active; print all submissions."""
    global _scoreboard_colors_mtime, _scoreboard_scores_version, _scoreboard_teams_mtime, _web_poll_job
    _web_poll_job = None
    try:
        _check_player_link()
    except Exception as error:
        log_exception("Web server player link check failed")
        print(f"[Web Server] Player link check failed: {error}")
    new_answers = False
    for entry in web_server.get_answers():
        print(f"[WEB ANSWER] {entry['name']}: {entry['answer']}")
        if bonus.guessing_extra:
            bonus._pending_bonus_answers.append(entry)
            new_answers = True
            scoreboard_control.send_command(f"[SUBMITTED]{entry['name']}")
    for served_name in web_server.get_served():
        scoreboard_control.send_command(f"[SERVED]{served_name}")
    for removal in web_server.get_removals():
        if _remove_pending_answer(removal["name"], removal.get("answer")):
            new_answers = True
    for i, (emoji_name, emoji_char) in enumerate(web_server.get_emojis()):
        delay = i * 600
        state.widgets.root.after(delay, lambda n=emoji_name, e=emoji_char: scoreboard_control.send_command(f"[EMOJI]{n}:{e}"))
    if new_answers or state.lists.list_loaded == "bonus_answers":
        _refresh_bonus_answer_list()
    try:
        _sc_colors_path = os.path.join('scoreboard_data', 'scoreboard_colors.json')
        if os.path.exists(_sc_colors_path):
            mtime = os.path.getmtime(_sc_colors_path)
            if mtime != _scoreboard_colors_mtime:
                _scoreboard_colors_mtime = mtime
                web_server.push_player_colors()
    except Exception:
        pass
    try:
        scores_path = os.path.join('scoreboard_data', 'scoreboard_scores.json')
        if os.path.exists(scores_path):
            version = [os.stat(scores_path).st_mtime_ns]
            for name in ('scoreboard_config.json', 'web_team_assignments.json'):
                path = os.path.join('scoreboard_data', name)
                version.append(os.stat(path).st_mtime_ns if os.path.exists(path) else None)
            if version != _scoreboard_scores_version and _push_web_scores():
                _scoreboard_scores_version = version
    except Exception:
        pass
    try:
        _sc_teams_path = os.path.join('scoreboard_data', 'scoreboard_teams.json')
        if os.path.exists(_sc_teams_path):
            mtime = os.path.getmtime(_sc_teams_path)
            if mtime != _scoreboard_teams_mtime:
                _scoreboard_teams_mtime = mtime
                _push_web_teams()
    except Exception:
        pass
    _schedule_web_poll()


def _schedule_web_poll():
    global _web_poll_job
    if _web_poll_job is None:
        _web_poll_job = state.widgets.root.after(1000, _poll_web_answers)


def _own_tunnel_options():
    """web_server.start() arguments for the host's own tunnel, or {} unless one is set up in the settings and
    its program is on this PC. Cloudflare comes before ngrok."""
    config = state.config
    if config.CLOUDFLARE_TUNNEL_TOKEN and config.CLOUDFLARE_PUBLIC_URL and web_server.cloudflared_available():
        return {"cloudflare_token": config.CLOUDFLARE_TUNNEL_TOKEN, "cloudflare_url": config.CLOUDFLARE_PUBLIC_URL}
    if config.NGROK_DOMAIN and web_server.ngrok_available():
        return {"ngrok_domain": config.NGROK_DOMAIN}
    return {}


def _start_web_server():
    """Start the web server at startup if that's enabled and the host's own tunnel is set up."""
    if not state.config.WEB_SERVER_ENABLED:
        return
    options = _own_tunnel_options()
    if not options:
        print("[Web Server] Auto-start skipped: it needs your own Cloudflare tunnel or ngrok domain in "
              "Configuration Settings. You can start a Quick Link or Local server from the File menu.")
        return
    if web_server.start(**options):
        _schedule_web_poll()


def web_server_offered(mode):
    """Whether the File menu shows this server ("own", "quick" or "local"): the one that's running, or while
    none is, each one that can start."""
    if not web_server.FLASK_AVAILABLE:
        return False
    if web_server.is_running():
        return web_server.running_mode() == mode
    return mode != "own" or bool(_own_tunnel_options())


def toggle_web_server(mode, then=None):
    """Start or stop a web server from the File menu: "own", "quick" or "local". Calls then() once it has started."""
    if web_server.is_running():
        if web_server.running_mode() == mode:
            web_server.stop()
            _close_player_link()
            print("[Web Server] Stopped.")
        return

    options = {}
    if mode == "own":
        options = _own_tunnel_options()
        if not options:
            return
    elif mode == "quick":
        if not web_server.cloudflared_available():
            _offer_cloudflared_download(lambda: toggle_web_server("quick", then))
            return
        options = {"quick_tunnel": True}
    if not state.config.HOST_PASSWORD.strip():
        _ask_host_password()
    if not web_server.start(**options):
        messagebox.showerror("Web Server", "Could not start the web server on port 8080. Check the console for details.")
        return
    _schedule_web_poll()
    if mode == "quick":
        show_player_link()
    elif mode == "local":
        _open_on_this_pc()
    if then is not None:
        then()


def _open_on_this_pc():
    url = web_server.this_pc_url()
    if state.config.HOST_PASSWORD.strip():
        url += "/#host"                     # the page opens at its host sign-in
    if not webbrowser.open(url):
        messagebox.showinfo("Web Server", f"Open {url} in your browser.")


def open_host_page():
    """File menu: the web page on this PC, at its host sign-in."""
    if not web_server.is_running():
        return
    if not state.config.HOST_PASSWORD.strip():
        _ask_host_password()
    if state.config.HOST_PASSWORD.strip():
        _open_on_this_pc()


def _ask_host_password():
    """Ask for the password that unlocks the host controls on the web page. It can be left for later."""
    import tkinter as tk
    import _app_scripts.data.config_io as config_io
    import _app_scripts.file.modal_guard as modal_guard

    window = tk.Toplevel(state.widgets.root)
    window.title("Host Password")
    window.configure(bg="black")
    window.resizable(False, False)
    window.transient(state.widgets.root)
    password = tk.StringVar(window)
    hidden = tk.BooleanVar(window, value=True)

    def text(message, **options):
        tk.Label(window, text=message, bg="black", fg="white", justify="left", wraplength=460,
                 **options).pack(padx=20, pady=(0, 8), anchor="w")

    def save(_event=None):
        value = password.get().strip()
        if not value:
            return
        state.config.HOST_PASSWORD = value
        web_server.set_host_password(value)
        config_io.save_config()
        window.destroy()

    tk.Frame(window, bg="black", height=16).pack()
    text("Set a host password", font=("Arial", 13, "bold"))
    text("The easiest way to run the game is from the web page, on this PC or any other device. "
         "This password unlocks the host controls there.", font=("Arial", 11))
    row = tk.Frame(window, bg="black")
    row.pack(fill="x", padx=20, pady=(4, 10))
    entry = tk.Entry(row, textvariable=password, show="•", font=("Arial", 12), width=30)
    entry.pack(side="left")
    tk.Checkbutton(row, text="Hide", variable=hidden, bg="black", fg="white", selectcolor="black",
                   activebackground="black", activeforeground="white",
                   command=lambda: entry.configure(show="•" if hidden.get() else "")).pack(side="left", padx=(10, 0))
    text("Anyone who knows it can control the game, so keep it to yourself, and don't use an easy one or "
         "one you use elsewhere.", font=("Arial", 11))
    text("You can change it in File → Configuration Settings.", font=("Arial", 11))
    buttons = tk.Frame(window, bg="black")
    buttons.pack(pady=(4, 16))
    save_button = tk.Button(buttons, text="Save", bg="black", fg="white", width=10, command=save, state="disabled")
    save_button.pack(side="left", padx=4)
    tk.Button(buttons, text="Not Now", bg="black", fg="white", width=10,
              command=window.destroy).pack(side="left", padx=4)
    password.trace_add("write", lambda *_: save_button.configure(
        state="normal" if password.get().strip() else "disabled"))
    entry.bind("<Return>", save)
    entry.bind("<KP_Enter>", save)
    window.bind("<Escape>", lambda _event: window.destroy())
    with modal_guard.blocking_shortcuts():
        windowing.get_window_position_and_setup(window, offset_x=100, offset_y=100)
        window.grab_set()
        entry.focus_force()
        window.wait_window()


_web_server_offer = None


def offer_web_server(title, then):
    """Explain that a party game needs a web server, with the File menu's ways to start one; then() queues the game."""
    global _web_server_offer
    import tkinter as tk

    if _web_server_offer is not None and _web_server_offer.winfo_exists():
        _web_server_offer.destroy()
    window = _web_server_offer = tk.Toplevel(state.widgets.root)
    window.title(title)
    window.configure(bg="black")
    window.resizable(False, False)
    window.transient(state.widgets.root)
    window.bind("<Escape>", lambda _event: window.destroy())
    windowing.get_window_position_and_setup(window, offset_x=100, offset_y=100)

    def text(message, **options):
        tk.Label(window, text=message, bg="black", fg="white", justify="left", wraplength=460,
                 **options).pack(padx=20, pady=(0, 8), anchor="w")

    def start(mode):
        window.destroy()
        toggle_web_server(mode, then)

    tk.Frame(window, bg="black", height=16).pack()
    text(f"{title} needs a web server", font=("Arial", 13, "bold"))
    text("Everyone plays party games on a web page, from their own device. The web server is what lets them join. "
         "How are your players joining?", font=("Arial", 11))
    for mode, label, about in (
        ("own", "Start Web Server", "Online, through the tunnel in your Configuration Settings."),
        ("quick", "Start Web Server (Quick Link)", "Online. No setup: you get a link to share."),
        ("local", "Start Local Server", "Only from devices on the same network as this PC."),
    ):
        if web_server_offered(mode):
            row = tk.Frame(window, bg="black")
            row.pack(fill="x", padx=20, pady=3)
            tk.Button(row, text=label, bg="black", fg="white", width=28,
                      command=lambda mode=mode: start(mode)).pack(side="left")
            tk.Label(row, text=about, bg="black", fg="white", font=("Arial", 10), justify="left",
                     wraplength=250).pack(side="left", padx=(10, 0))
    tk.Frame(window, bg="black", height=8).pack()
    text(f"{title} is queued once the server starts. Press Next to open it on the screen, then share the link "
         "(File → Show Player Link) so players can join.", font=("Arial", 11))
    tk.Button(window, text="Cancel", bg="black", fg="white", width=10, command=window.destroy).pack(pady=(4, 16))


def _offer_cloudflared_download(then):
    """Offer to download cloudflared (Cloudflare's tunnel program); call then() once it's here."""
    if sys.platform != "win32":
        messagebox.showinfo(
            "Web Server (Quick Link)",
            "The quick link needs Cloudflare's program, cloudflared. Install it from\n"
            f"{web_tunnels.CLOUDFLARED_DOWNLOAD_PAGE}\nthen restart this program.")
        return
    if not messagebox.askyesno(
            "Web Server (Quick Link)",
            "The quick link needs cloudflared, Cloudflare's free program that connects players to this PC.\n\n"
            "Download it now? (about 55 MB from Cloudflare's GitHub page, saved next to this program)"):
        return
    import tkinter as tk

    root = state.widgets.root
    window = tk.Toplevel(root)
    window.title("Downloading cloudflared…")
    window.configure(bg="black")
    window.resizable(False, False)
    window.transient(root)
    window.grab_set()
    window.protocol("WM_DELETE_WINDOW", lambda: None)     # it closes itself when the download ends
    windowing.get_window_position_and_setup(window, offset_x=100, offset_y=100)
    tk.Label(window, text="Downloading cloudflared.exe…", bg="black", fg="white",
             font=("Arial", 11)).pack(padx=20, pady=(16, 6))
    percent = tk.StringVar(value="0%")
    tk.Label(window, textvariable=percent, bg="black", fg="white",
             font=("Arial", 13, "bold")).pack(pady=(0, 16))
    shown = [0]

    def progress(fraction):         # on the download thread: only hand whole new percents to Tk
        whole = int(fraction * 100)
        if whole != shown[0]:
            shown[0] = whole
            root.after(0, percent.set, f"{whole}%")

    def finish(error):
        try:
            window.grab_release()
            window.destroy()
        except tk.TclError:
            pass
        if error:
            messagebox.showerror(
                "Download Failed",
                f"Couldn't download cloudflared:\n{error}\n\nYou can download it yourself from\n"
                f"{web_tunnels.CLOUDFLARED_DOWNLOAD_PAGE}\n"
                "(cloudflared-windows-amd64.exe). Rename it to cloudflared.exe, put it next to this program, "
                "then restart this program.")
        else:
            then()

    def download():
        try:
            web_tunnels.download_cloudflared(progress)
        except Exception as error:
            root.after(0, finish, str(error) or type(error).__name__)
        else:
            root.after(0, finish, "")

    threading.Thread(target=download, name="cloudflared-download", daemon=True).start()


# ── Player link ──────────────────────────────────────────────────────────────
_player_link_window = None
_player_link_label = None
_player_link_seen = ("", "")      # (link, quick tunnel failure) the web poll last saw


def show_player_link():
    """File menu: the link players open to join, with a Copy button, or how the quick tunnel is getting on."""
    if web_server.is_running():
        _show_player_link(_player_link_message(), web_server.get_url())


def _player_link_message():
    link, failure = web_server.get_url(), web_server.quick_tunnel_failure()
    mode = web_server.running_mode()
    if failure:
        return (f"The quick link couldn't start.\n{failure}\n\n"
                "Devices on the same network can still join at the link below. "
                "To try again, stop the web server in the File menu and start it again.")
    elif not link:
        return web_server.quick_tunnel_status() or "Starting the quick tunnel."
    elif mode == "quick":
        confirmed = web_server.quick_tunnel_confirmed()
        check = ("The app checked the link, and it works." if confirmed
                 else "You can share it now. The app is still checking that it works, which can take a minute." if confirmed is None
                 else "The app couldn't check that it works.")
        if not confirmed:
            check += " If it doesn't open, wait a minute and try again."
        return f"Players join the web server at this link. It changes every time you start the web server.\n\n{check}"
    elif mode == "local":
        return ("Players on the same network join the web server at this link. "
                "If it doesn't open for them, allow this program through Windows Firewall.")
    return "Players join the web server at this link."


def _show_player_link(message, link):
    """A small window with the players' link and a Copy button. It doesn't block, so a game carries on
    behind it."""
    global _player_link_window, _player_link_label
    import tkinter as tk

    _close_player_link()
    root = state.widgets.root
    window = _player_link_window = tk.Toplevel(root)
    window.title("Player Link")
    window.configure(bg="black")
    window.resizable(False, False)
    window.transient(root)
    window.protocol("WM_DELETE_WINDOW", _close_player_link)
    windowing.get_window_position_and_setup(window, offset_x=100, offset_y=100)
    _player_link_label = tk.Label(window, text=message, bg="black", fg="white", font=("Arial", 11),
                                  justify="left", wraplength=460)
    _player_link_label.pack(padx=20, pady=(16, 8), anchor="w")
    if link:
        entry = tk.Entry(window, font=("Arial", 12, "bold"), width=len(link) + 2, justify="center",
                         relief="flat", readonlybackground="black", fg="white")
        entry.insert(0, link)
        entry.configure(state="readonly")
        entry.pack(padx=20, pady=(0, 10))
    tk.Label(window, text="To run the game yourself, open the host page on this PC. It has all the controls you need.",
             bg="black", fg="white", font=("Arial", 11), justify="left", wraplength=460).pack(
                 padx=20, pady=(0, 10), anchor="w")
    buttons = tk.Frame(window, bg="black")
    buttons.pack(pady=(0, 16))
    if link:
        copy = tk.Button(buttons, text="Copy", bg="black", fg="white", width=10)
        copy.configure(command=lambda: (root.clipboard_clear(), root.clipboard_append(link),
                                        copy.configure(text="Copied")))
        copy.pack(side="left", padx=4)
    tk.Button(buttons, text="Open Host Page", bg="black", fg="white", width=16,
              command=open_host_page).pack(side="left", padx=4)
    tk.Button(buttons, text="Close", bg="black", fg="white", width=10,
              command=_close_player_link).pack(side="left", padx=4)


def _close_player_link():
    global _player_link_window, _player_link_label
    window, _player_link_window = _player_link_window, None
    _player_link_label = None
    if window is not None:
        try:
            window.destroy()
        except Exception:
            pass


def _check_player_link():
    """Show the quick tunnel's progress, its link and how checking it went, and put the link in the rules."""
    global _player_link_seen
    link, failure = seen = (web_server.get_url(), web_server.quick_tunnel_failure())
    if web_server.running_mode() == "quick":
        if seen != _player_link_seen and (link or failure or _player_link_label is not None):
            show_player_link()
        elif _player_link_label is not None:
            _player_link_label.configure(text=_player_link_message())
    if seen != _player_link_seen:
        _player_link_seen = seen
        scoreboard_control.resend_rules()
