"""Web host action dispatcher.

Handles remote control commands sent by the web host controller (web_server
callback). The playback hub fns (play_video / seek_to / update_playlist_name /
update_current_index / stop_all_queues) come from the transport sibling.
"""
import copy
import os
import json
import threading
import time
from collections import OrderedDict
from datetime import datetime

from _app_scripts import utils
from core.app_logging import get_logger
from core.game_state import state
import _app_scripts.file.web_server.web_server as web_server
import _app_scripts.file.web_server.web_search as web_search
import _app_scripts.queue_round.lightning_rounds.peek_dispatch as peek_dispatch
import _app_scripts.queue_round.lightning_rounds.frame_round as frame_round
import _app_scripts.playback.music as music
import _app_scripts.playback.cache_download as cache_download
import _app_scripts.playback.transport as transport
import _app_scripts.bonus.bonus as bonus
import _app_scripts.bonus.buzz as buzz
import _app_scripts.bonus.answers as bonus_answers
import _app_scripts.playlists.playlist as playlist_ops
import _app_scripts.playlists.infinite as infinite
import _app_scripts.playlists.playlist_io as playlist_io
import _app_scripts.playlists.filters as playlist_filters
import _app_scripts.theme.marks as playlist_marks
import _app_scripts.playlists.entry_paths as entry_paths
import _app_scripts.directory.stats as stats_ops
import _app_scripts.search.search as search_ops
import _app_scripts.file.scoreboard_control as scoreboard_control
import _app_scripts.file.session_stats as session_stats
from _app_scripts.file import last_played
import _app_scripts.file.metadata.metadata_fetch as metadata_fetch
import _app_scripts.file.metadata.metadata_display as metadata_display
import _app_scripts.information.information_popup as information_popup
import _app_scripts.ui.lists as lists
import _app_scripts.toggles.audio_toggles as audio_toggles
import _app_scripts.toggles.autoplay as autoplay_toggles
import _app_scripts.data.config_io as config_io
import _app_scripts.queue_round.youtube.youtube_ui as youtube_ui
import _app_scripts.queue_round.fixed_lightning_actions as fixed_lightning_actions
import _app_scripts.queue_round.lightning_rounds.lightning_settings as lightning_settings


_DIRECTORY_THEME_PAGE_SIZE = 100
_DIRECTORY_THEME_VIEW_LIMIT = 16
_directory_theme_views = OrderedDict()
_directory_theme_views_lock = threading.Lock()


def _directory_theme_view(key, files=None):
    """Keep the order stable across pages and bound memory across host sessions."""
    with _directory_theme_views_lock:
        if files is not None:
            _directory_theme_views[key] = files
        view = _directory_theme_views.get(key)
        if view is not None:
            _directory_theme_views.move_to_end(key)
        if len(_directory_theme_views) > _DIRECTORY_THEME_VIEW_LIMIT:
            _directory_theme_views.popitem(last=False)
        return view


def _send_directory_theme_results(files, stat_type, group_label, sid, request_id, offset, error=None):
    results = []
    page = None
    if request_id is not None:
        page = {'request_id': request_id, 'offset': offset, 'total': len(files), 'error': error}
        files = files[offset:offset + _DIRECTORY_THEME_PAGE_SIZE]
    try:
        if files:
            history = web_search._build_play_history()
            if stat_type.startswith('playlist'):
                files = [entry_paths.get_clean_filename(entry) for entry in files]
            results = [web_search._build_theme_web_result(fn, history) for fn in files]
    except Exception:
        get_logger().exception("Could not build directory theme results")
        if page is not None:
            page['error'] = 'retry'
    web_server.push_directory_themes(results, stat_type, group_label, to_sid=sid, page=page)


def _parse_playlist_stat(st):
    """Split a 'Themes by Playlist' stat_type into (scope, sort_mode).

    stat_type looks like 'playlist_user_alpha_asc' or 'playlist_system_played'.
    Returns (None, None) when it isn't a playlist stat. A bare 'playlist_user'
    /'playlist_system' (the header keys) defaults to playlist order.
    """
    if not st.startswith('playlist_'):
        return None, None
    rest = st[len('playlist_'):]
    for scope in ('user', 'system'):
        if rest == scope:
            return scope, 'order_asc'
        if rest.startswith(scope + '_'):
            return scope, rest[len(scope) + 1:]
    return None, None


def _playlist_names_for_scope(scope):
    if scope == 'system':
        return list(playlist_ops.get_playlists_dict(system_only=True).values())
    return list(playlist_ops.get_playlists_dict(exclude_system=True).values())


def _get_player_names():
    """Return saved leaderboard names and players on the current scoreboard."""
    def read_export(filename):
        try:
            with open(os.path.join('scoreboard_data', filename), encoding='utf-8') as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    saved = read_export('scoreboard_leaderboard.json')
    roster = read_export('scoreboard_scores.json')
    names = saved if isinstance(saved, list) else []
    players = roster.get('players') if isinstance(roster, dict) else None
    if isinstance(players, list):
        names.extend(player.get('name') for player in players if isinstance(player, dict))
    return list(dict.fromkeys(name.strip() for name in names if isinstance(name, str) and name.strip()))


def _on_skip_grant_changed(name):
    if name:
        scoreboard_control.send_command(f"[SKIP_GRANT]{name}")
    else:
        scoreboard_control.send_command("[SKIP_GRANT_CLEAR]")


def _on_skip_declined_changed(name, declined):
    if not name:
        scoreboard_control.clear_player_badge(key="skip_declined")
    elif declined:
        # The scoreboard gives the lock icon visual priority, but its label can
        # inherit the hidden custom badge's strike-through. Retain the decline
        # in web-server state and restore its badge when the player is unlocked.
        if name in web_server.get_buzzer_disabled_names():
            return
        scoreboard_control.set_player_badge(
            name, "skip_declined", "\u25b6\u25b6", crossed_out=True
        )
    else:
        scoreboard_control.clear_player_badge(
            player_name=name, key="skip_declined"
        )


def _on_vote_skip_changed(name, voted):
    if not name:
        scoreboard_control.clear_player_badge(key="vote_skip")
    elif voted:
        scoreboard_control.set_player_badge(
            name, "vote_skip", "⏭", priority=70
        )
    else:
        scoreboard_control.clear_player_badge(
            player_name=name, key="vote_skip"
        )


def _on_vote_skip_passed():
    """Finish through the active round's normal transition path."""
    def _finish():
        if state.lightning.light_round_started or frame_round.frame_light_round_started:
            transport.play_next()
        else:
            web_search._invoke_registry_by_id("skip_to_end_ff")

    state.widgets.root.after(0, _finish)


def _on_buzzer_lock_changed(name, locked):
    if locked:
        scoreboard_control.send_command(f"[BUZZER_LOCK]{name}")
        scoreboard_control.clear_player_badge(
            player_name=name, key="skip_declined"
        )
    else:
        scoreboard_control.send_command(f"[BUZZER_UNLOCK]{name}")
        if web_server.has_skip_declined(name):
            scoreboard_control.set_player_badge(
                name, "skip_declined", "\u25b6\u25b6", crossed_out=True
            )


def _team_assignments_path():
    return os.path.join('scoreboard_data', 'web_team_assignments.json')


def _load_team_assignments():
    path = _team_assignments_path()
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _save_team_assignment(name, team_name):
    teams = _load_team_assignments()
    if team_name:
        teams[name] = team_name
    else:
        teams.pop(name, None)
    path = _team_assignments_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(teams, f, indent=2, ensure_ascii=False)
    except OSError as e:
        print(f"Error saving web team assignment: {e}")


def _rename_team_assignment(old_name, new_name):
    teams = _load_team_assignments()
    if old_name not in teams or new_name in teams:
        return
    teams[new_name] = teams.pop(old_name)
    path = _team_assignments_path()
    try:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(teams, f, indent=2, ensure_ascii=False)
    except OSError as e:
        print(f"Error renaming web team assignment: {e}")


def wire_web_server():
    """Register every web-server provider/callback. Called once at startup."""
    web_server.set_titles_provider(web_search.get_all_anime_titles)
    web_server.set_player_names_provider(_get_player_names)
    web_server.set_host_password(state.config.HOST_PASSWORD)
    web_server.set_host_action_callback(_handle_host_action)
    web_server.set_buzz_callback(buzz._play_buzz_sound)
    web_server.set_buzzer_reset_callback(buzz.reset_answer_queue)
    web_server.set_skip_grant_callback(_on_skip_grant_changed)
    web_server.set_skip_decline_callback(_on_skip_declined_changed)
    web_server.set_vote_skip_changed_callback(_on_vote_skip_changed)
    web_server.set_vote_skip_passed_callback(_on_vote_skip_passed)
    web_server.set_vote_skip_enabled(state.controls.vote_skip_enabled)
    web_server.set_buzzer_lock_callback(_on_buzzer_lock_changed)
    web_server.set_multi_buzz(bool(state.playback.bonus_settings.get(
        'buzzer', bonus.BONUS_SETTINGS_DEFAULT['buzzer']).get('multi_buzz', False)))
    from _app_scripts.queue_round import bingo_cards
    web_server.set_bingo_cards_hooks(bingo_cards.hooks())
    from _app_scripts.queue_round import party_rules_book
    web_server.set_party_games_hooks(party_rules_book.hooks())


def _handle_host_action(action: str, data: dict):
    """Dispatch remote control commands from the web host controller."""
    _received = time.monotonic()

    def _dispatch():
        # Measure how long this command sat in Tk's queue waiting for the main
        # loop — that wait IS the host-side portion of perceived control lag
        # (network transit excluded). Logged so laggy sessions are diagnosable.
        _waited = time.monotonic() - _received
        if _waited >= 0.15:
            get_logger().warning(
                "web control '%s' waited %.2fs for the main loop", action, _waited)

        def _get_web_playlist_source():
            if state.lightning.fixed_lightning_round_playlist_data and state.lightning.fixed_lightning_round_playlist_data.get("rounds"):
                rounds = state.lightning.fixed_lightning_round_playlist_data.get("rounds", [])
                current_index = state.lightning.fixed_lightning_round_playlist_data.get("current_index", 0)
                return {
                    "is_fixed": True,
                    "items": rounds,
                    "current_index": current_index,
                    "counter": f'{current_index + 1}/{len(rounds)}' if rounds else '0/0',
                    "label": state.lightning.fixed_lightning_round_playlist_data.get('name') or 'Fixed Playlist',
                }
            items = state.metadata.playlist.get("playlist", [])
            current_index = state.metadata.playlist.get("current_index", -1)
            if state.metadata.playlist.get("infinite", False):
                out_of = infinite.total_infinite_files - len(infinite.cached_skipped_themes)
                counter = f'∞/{out_of}'
            else:
                out_of = len(items)
                counter = f'{current_index+1}/{out_of}'
            return {
                "is_fixed": False,
                "items": items,
                "current_index": current_index,
                "counter": counter,
                "label": state.metadata.playlist.get('name') or 'Playlist',
            }

        if action == 'invoke':
            item_id = str(data.get('id', '')).strip()
            if item_id:
                web_search._invoke_registry_by_id(item_id)
                bonus_answers._push_web_toggles()
                playlist_marks._push_web_marks()
        elif action == 'queue_peek_variant':
            variant = str(data.get('variant', '')).strip()
            mute = bool(data.get('mute', False))
            if variant and variant in peek_dispatch._PEEK_VARIANT_LABELS:
                peek_dispatch._queue_peek_variant(variant, mute=mute)
            else:
                peek_dispatch._queue_peek_random(mute=mute)
            bonus_answers._push_web_toggles()
        elif action == 'set_peek_variant':
            # Set queued variant without touching the round toggle (used by live tgl_peek dropdown)
            variant = str(data.get('variant', '')).strip()
            if variant and variant in peek_dispatch._PEEK_VARIANT_LABELS:
                peek_dispatch._queued_peek_variant[0] = variant
            else:
                peek_dispatch._queued_peek_variant[0] = None
            bonus_answers._push_web_toggles()
        elif action == 'set_auto_reveal':
            # Full "Auto Queue at Start" selection from the web host modal (direct set, no toggle).
            mode = str(data.get('mode', '')).strip() or None
            if mode not in ('auto', 'blind', 'reveal', 'mute'):
                mode = None
            variant = str(data.get('variant', '')).strip() or None
            if variant not in peek_dispatch._PEEK_VARIANT_LABELS:
                variant = None
            peek_dispatch.set_auto_reveal(mode, variant, toggle=False)
            bonus_answers._push_web_toggles()
        elif action == 'set_auto_reveal_seconds':
            seconds = max(0, int(data.get('seconds', 0) or 0))
            peek_dispatch.set_auto_reveal_seconds(seconds, toggle=False)
            bonus_answers._push_web_toggles()
        elif action == 'set_show_retired_party_games':
            from _app_scripts.queue_round import party
            show = data.get('show')
            if isinstance(show, bool):
                party.set_show_retired_games(show)
        elif action in ('toggle_storyteller', 'toggle_timeline', 'toggle_imposter', 'toggle_crossover',
                        'toggle_higher_lower', 'toggle_majority', 'toggle_fake_title', 'toggle_fan_art',
                        'toggle_hot_takes', 'toggle_whod_win', 'toggle_safe_bet', 'toggle_plot_points',
                        'toggle_vibe_check', 'toggle_bidding_war', 'toggle_witness', 'toggle_casting',
                        'toggle_cash_out', 'toggle_getting_warmer', 'toggle_ranking', 'toggle_not_this_year',
                        'toggle_bingo', 'toggle_abridged', 'toggle_overlap', 'toggle_doodle_chain',
                        'toggle_key_frame'):
            from _app_scripts.queue_round import (abridged, bidding_war, bingo, cash_out, casting, crossover, doodle_chain, fake_title, fan_art,
                                                  getting_warmer,
                                                  higher_lower, hot_takes, imposter, key_frame, majority, not_this_year, overlap, plot_points,
                                                  ranking, safe_bet, storyteller, timeline, vibe_check, whod_win, witness)
            game = {'toggle_storyteller': storyteller, 'toggle_timeline': timeline, 'toggle_imposter': imposter,
                    'toggle_crossover': crossover,
                    'toggle_higher_lower': higher_lower,
                    'toggle_majority': majority, 'toggle_fake_title': fake_title, 'toggle_fan_art': fan_art,
                    'toggle_hot_takes': hot_takes, 'toggle_whod_win': whod_win, 'toggle_safe_bet': safe_bet,
                    'toggle_plot_points': plot_points, 'toggle_vibe_check': vibe_check,
                    'toggle_bidding_war': bidding_war, 'toggle_witness': witness, 'toggle_casting': casting,
                    'toggle_cash_out': cash_out, 'toggle_getting_warmer': getting_warmer,
                    'toggle_ranking': ranking, 'toggle_not_this_year': not_this_year,
                    'toggle_bingo': bingo, 'toggle_abridged': abridged, 'toggle_overlap': overlap,
                    'toggle_doodle_chain': doodle_chain, 'toggle_key_frame': key_frame}[action]
            game.toggle_queue(lambda message, error=False: web_server.push_party_queue_message(
                data.get('_sid'), message, error=error))
        elif action == 'bingo_cards_toggle':
            from _app_scripts.queue_round import bingo_cards
            bingo_cards.toggle()
        elif action == 'bingo_cards_clear':
            from _app_scripts.queue_round import bingo_cards
            cleared = bingo_cards.clear_all()
            web_server.push_party_queue_message(
                data.get('_sid'), f"Cleared {cleared} Bingo card{'s' if cleared != 1 else ''}; everyone has a new card.")
        elif action == 'bingo_cards_score':
            from _app_scripts.queue_round import bingo_cards
            if bingo_cards.enabled():
                scored = bingo_cards.score_all()
                web_server.push_party_queue_message(
                    data.get('_sid'), f"Scored {scored} Bingo card{'s' if scored != 1 else ''}; everyone has a new card.")
            else:
                web_server.push_party_queue_message(
                    data.get('_sid'), "Bingo cards are off: turn on Bingo Cards first.", error=True)
        elif action in ('stop_queues', 'stop_lightning'):
            transport.stop_all_queues()
            bonus_answers._push_web_toggles()
        elif action == 'seek':
            ms = int(data.get('position_ms', 0))
            transport.seek_to(ms)
        elif action == 'seek_near_end':
            state.widgets.root.after(0, lambda: web_search._invoke_registry_by_id("skip_to_end_ff"))
        elif action == 'set_volume':
            vol = max(0, min(200, int(data.get('volume', 100))))
            audio_toggles.set_volume(vol)
        elif action == 'set_bgm_modifier':
            state.controls.bgm_volume = max(0.0, min(1.5, float(data.get('modifier', 1.0))))
            if music.music_loaded:
                audio_toggles.set_volume(state.controls.volume_level)
            config_io.save_config()
        elif action in ('bgm_previous', 'bgm_next'):
            transport.change_background_track(-1 if action == 'bgm_previous' else 1)
            transport.push_web_playback_state(to_sid=data.get('_sid'))
        elif action == 'bgm_play_pause':
            transport.toggle_break_music()
            transport.push_web_playback_state(to_sid=data.get('_sid'))
        elif action == 'set_bzz_modifier':
            state.playback.bonus_settings.setdefault('buzzer', dict(bonus.BONUS_SETTINGS_DEFAULT['buzzer']))['sound_volume'] = max(0.0, min(1.5, float(data.get('modifier', 1.0))))
            config_io.save_config()
        elif action == 'set_buzzer_pause':
            buzz.set_pause_on_buzz(bool(data.get('enabled', False)))
        elif action == 'set_buzzer_timer':
            buzz.set_answer_timer_seconds(data.get('seconds', 0))
        elif action == 'set_buzzer_multi':
            buzz.set_multi_buzz(bool(data.get('enabled', False)))
        elif action == 'set_strm_boost':
            state.controls.stream_volume_boost = max(-100, min(100, int(data.get('boost', 0))))
            audio_toggles.set_volume(state.controls.volume_level)
            config_io.save_config()
        elif action == 'set_autoplay':
            autoplay_toggles.set_autoplay_mode(max(0, min(3, int(data.get('mode', 0)))))
        elif action == 'request_state':
            transport.push_web_playback_state(to_sid=data.get('_sid'))
        elif action == 'toggle_scoreboard':
            # Follow the menu registry's open/close items so behavior matches UI menu
            try:
                if scoreboard_control.is_running():
                    web_search._invoke_registry_by_id('close_scoreboard')
                else:
                    web_search._invoke_registry_by_id('open_scoreboard')
            except Exception:
                # Fall back to visibility toggle if registry items unavailable
                web_search._invoke_registry_by_id('scoreboard_toggle')
            bonus_answers._push_web_toggles()
            playlist_marks._push_web_marks()
        elif action == 'reset_session_history':
            session_stats.reset_session_history(confirm=False)
            bonus_answers._push_web_toggles()
        elif action == 'get_youtube_list':
            def _vid_date(vid):
                da = vid.get("date_added")
                if da:
                    try: return datetime.fromisoformat(da)
                    except (ValueError, TypeError): pass
                ud = vid.get("upload_date", "")
                if ud:
                    try: return datetime.strptime(ud, "%Y%m%d")
                    except (ValueError, TypeError): pass
                return datetime(1900, 1, 1)
            videos = []
            for vid_id, vid in state.metadata.youtube_metadata.get("videos", {}).items():
                if vid.get("archived", False):
                    continue
                full_title = (vid.get("custom_title") or vid.get("title") or "")
                start = vid.get("start") or 0
                end = vid.get("end") or vid.get("duration") or 0
                dur = web_search._fmt_seconds(round(end - start)) if end else web_search._fmt_seconds(vid.get("duration") or 0)
                short_title = youtube_ui.shorten_youtube_title(full_title).strip()
                videos.append({"id": vid_id, "title": short_title or full_title, "full_title": full_title, "duration": dur, "_date": _vid_date(vid),
                               "play_history": last_played.youtube_history(vid_id)})
            videos.sort(key=lambda v: v.pop("_date"), reverse=True)
            queued_id = (state.playback.youtube_queue or {}).get("url")
            web_server.push_youtube_list(videos, queued_id)
        elif action == 'get_archived_youtube_list':
            def _arc_date(vid):
                ad = vid.get("archived_date")
                if ad:
                    try: return datetime.fromisoformat(ad)
                    except (ValueError, TypeError): pass
                return datetime(1900, 1, 1)
            videos = []
            for vid_id, vid in state.metadata.youtube_metadata.get("videos", {}).items():
                if not vid.get("archived", False):
                    continue
                full_title = (vid.get("custom_title") or vid.get("title") or "")
                start = vid.get("start") or 0
                end = vid.get("end") or vid.get("duration") or 0
                dur = web_search._fmt_seconds(round(end - start)) if end else web_search._fmt_seconds(vid.get("duration") or 0)
                short_title = youtube_ui.shorten_youtube_title(full_title).strip()
                videos.append({"id": vid_id, "title": short_title or full_title, "full_title": full_title, "duration": dur, "_date": _arc_date(vid),
                               "play_history": last_played.youtube_history(vid_id)})
            videos.sort(key=lambda v: v.pop("_date"), reverse=True)
            queued_id = (state.playback.youtube_queue or {}).get("url")
            web_server.push_archived_youtube_list(videos, queued_id)
        elif action in ('queue_youtube', 'queue_archived_youtube'):
            video_id = str(data.get('video_id', '')).strip()
            if video_id:
                video = youtube_ui.get_youtube_metadata_from_index(key_id=video_id)
                youtube_ui._set_youtube_queue(video)
                metadata_display.up_next_text()
        elif action == 'project_list':
            # The host page shows the list it's browsing on screen, or stops (closing the list stops it too).
            from _app_scripts.playback import projected_list
            if data.get('on') is True:
                projected_list.show(str(data.get('kind', '')), data.get('keys'), data.get('_sid'),
                                    data.get('fraction', 0))
            else:
                projected_list.hide(data.get('_sid'))
        elif action == 'project_list_scroll':
            from _app_scripts.playback import projected_list
            projected_list.scroll(data.get('fraction'), data.get('_sid'))
        elif action == 'project_list_point':
            from _app_scripts.playback import projected_list
            projected_list.point(data.get('key'), data.get('_sid'))
        elif action == 'project_list_hover':
            from _app_scripts.playback import projected_list
            projected_list.hover(data.get('key'), data.get('_sid'))
        elif action == 'get_fixed_lightning_list':
            fixed_lightning_actions.load_fixed_lightning_rounds(filter_missing_themes=True)
            rounds = []
            for i, r in enumerate(state.playback.fl_rounds_list):
                rounds.append({
                    "index": i,
                    "name": r.get("name", ""),
                    "duration": web_search._fmt_seconds(r.get("total_duration", 0)),
                    "description": r.get("description", ""),
                    "play_history": last_played.fixed_history(r.get("name"), r.get("creator")),
                })
            queued_name = (state.lightning.fixed_lightning_queue or {}).get("name")
            web_server.push_fixed_lightning_list(rounds, queued_name)
        elif action == 'queue_fixed_lightning':
            idx = data.get('index')
            if idx is not None:
                fixed_lightning_actions.queue_fixed_lightning_round(int(idx))
                metadata_display.up_next_text()
        elif action == 'queue_fixed_lightning_randomized':
            idx = data.get('index')
            if idx is not None:
                fixed_lightning_actions._queue_fixed_lightning_round_by_index(int(idx), randomize=True)
        elif action in ('play_fixed_lightning_now', 'play_fixed_lightning_now_randomized'):
            idx = data.get('index')
            if idx is not None:
                fixed_lightning_actions._play_fixed_lightning_round_now(int(idx), randomize=(action == 'play_fixed_lightning_now_randomized'))
        elif action == 'get_rules_list':
            files = scoreboard_control.get_available_rules_files()
            web_server.push_rules_list(files, state.config.selected_rules_file)
        elif action == 'select_rules_file':
            new_file = str(data.get('file', '')).strip()
            if new_file in scoreboard_control.get_available_rules_files():
                state.config.selected_rules_file = new_file
                state.config.scoreboard_rules = scoreboard_control.load_rules(state.config.selected_rules_file)
                config_io.save_config()
                scoreboard_control.set_rules(state.config.scoreboard_rules, None, web_server, bonus_answers._push_web_toggles)
                bonus_answers._push_web_toggles()
        elif action == 'get_playlist_list':
            names = list(playlist_ops.get_playlists_dict(exclude_system=True).values())
            system_names = list(playlist_ops.get_playlists_dict(system_only=True).values())
            web_server.push_playlist_list(names, system_names, state.metadata.playlist.get('name'), changed=playlist_ops._playlist_has_unsaved_changes())
        elif action == 'select_playlist':
            target = str(data.get('name', '')).strip()
            all_pl = playlist_ops.get_playlists_dict()
            if target and target in all_pl.values():
                playlist_io._load_playlist_by_name(target, save_first=bool(data.get('save_first')))
        elif action == 'get_filter_list':
            saved_filters = playlist_filters.get_all_filters()
            names = sorted(
                [f.get('name') for f in saved_filters.values() if f.get('name')],
                key=str.lower,
            )
            web_server.push_filter_list(names, to_sid=data.get('_sid'))
        elif action == 'select_filter':
            target = str(data.get('name', '')).strip()
            result = playlist_filters.apply_saved_filter_from_web(target) if target else {"ok": False}
            if result.get('ok'):
                source = _get_web_playlist_source()
                web_server.push_playlist_info(
                    len(source['items']),
                    source['current_index'],
                    counter=source['counter'],
                    label=source['label'],
                )
        elif action == 'get_filter_editor':
            try:
                context = playlist_filters.get_filter_editor_context(data.get('name'))
                web_server.push_filter_editor_context(context, to_sid=data.get('_sid'))
            except playlist_filters.FilterValidationError as exc:
                web_server.push_filter_editor_result(
                    'context', {"ok": False, "errors": exc.errors}, to_sid=data.get('_sid')
                )
            except Exception as exc:
                get_logger().exception("unable to build web filter editor context: %s", exc)
                web_server.push_filter_editor_result(
                    'context', {"ok": False, "errors": ["Unable to load filter options"]},
                    to_sid=data.get('_sid'),
                )
        elif action == 'preview_filter_draft':
            result = playlist_filters.preview_filter_definition(
                data.get('filter'), source_revision=data.get('source_revision')
            )
            result['request_id'] = data.get('request_id')
            web_server.push_filter_editor_result('preview', result, to_sid=data.get('_sid'))
        elif action == 'apply_filter_draft':
            result = playlist_filters.apply_filter_definition(
                data.get('filter'),
                source_revision=data.get('source_revision'),
                live_revision=data.get('live_revision'),
            )
            web_server.push_filter_editor_result('apply', result, to_sid=data.get('_sid'))
            if result.get('ok'):
                source = _get_web_playlist_source()
                web_server.push_playlist_info(
                    len(source['items']),
                    source['current_index'],
                    counter=source['counter'],
                    label=source['label'],
                )
        elif action == 'save_filter_draft':
            name = str(data.get('name', '')).strip()
            try:
                normalized = playlist_filters.save_filter_definition(
                    name, data.get('filter'), overwrite=bool(data.get('overwrite'))
                )
                web_server.push_filter_editor_result(
                    'save', {"ok": True, "name": name, "filter": normalized},
                    to_sid=data.get('_sid'),
                )
            except FileExistsError:
                web_server.push_filter_editor_result(
                    'save', {"ok": False, "exists": True, "name": name},
                    to_sid=data.get('_sid'),
                )
            except playlist_filters.FilterValidationError as exc:
                web_server.push_filter_editor_result(
                    'save', {"ok": False, "errors": exc.errors}, to_sid=data.get('_sid')
                )
            except OSError as exc:
                get_logger().exception("unable to save web playlist filter: %s", exc)
                web_server.push_filter_editor_result(
                    'save', {"ok": False, "errors": ["Unable to write the saved filter"]},
                    to_sid=data.get('_sid'),
                )
        elif action == 'get_lightning_presets_list':
            presets_state = state.settings_presets
            presets = sorted(presets_state.saved_lightning_mode_settings.keys())
            web_server.push_lightning_presets_list(presets, presets_state.selected_light_mode_settings)
        elif action == 'select_lightning_preset':
            preset_name = str(data.get('name', '')).strip()
            presets_state = state.settings_presets
            if preset_name == '' or preset_name in presets_state.saved_lightning_mode_settings:
                presets_state.selected_light_mode_settings = preset_name
                if preset_name and preset_name in presets_state.saved_lightning_mode_settings:
                    state.playback.lightning_mode_settings.clear()
                    state.playback.lightning_mode_settings.update(lightning_settings.update_lightning_mode_settings(
                        copy.deepcopy(presets_state.saved_lightning_mode_settings[preset_name])
                    ))
                else:
                    state.playback.lightning_mode_settings.clear()
                    state.playback.lightning_mode_settings.update(lightning_settings.update_lightning_mode_settings(
                        copy.deepcopy(lightning_settings.lightning_mode_settings_default)
                    ))
                config_io.save_config()
                bonus_answers._push_web_toggles()
        elif action == 'search_themes':
            query = str(data.get('query', '')).strip()
            if query:
                def _run_search(q=query):
                    play_history = web_search._build_play_history()
                    raw = search_ops.search_playlist(q)
                    results = [web_search._build_theme_web_result(fn, play_history, query_lower=q.lower()) for fn in raw]
                    web_server.push_theme_search_results(results, state.metadata.playlist.get('infinite', False), q)
                threading.Thread(target=_run_search, daemon=True).start()

        elif action == 'get_directory_groups':
            stat_type = str(data.get('stat_type', '')).strip()
            sid = data.get('_sid')
            def _run_dir_groups(st=stat_type, _sid=sid):
                # Parse base type and optional sort suffix
                _sort = 'count'
                _base = st
                for _suffix in ('_alpha', '_popularity'):
                    if st.endswith(_suffix):
                        _sort = _suffix[1:]  # strip leading '_'
                        _base = st[:-len(_suffix)]
                        break

                groups_raw = []
                try:
                    if _base == 'artist':
                        d = {}
                        for fn in playlist_ops.get_cached_deduplicated_files():
                            fd = metadata_fetch.get_file_metadata_by_name(fn)
                            if not fd: continue
                            slug = fd.get('slug')
                            meta = metadata_fetch.get_metadata(fn)
                            for song in meta.get('songs', []):
                                if song.get('slug') == slug:
                                    for artist in song.get('artist', []):
                                        d.setdefault(artist, []).append(fn)
                                    break
                        if _sort == 'alpha':
                            groups_raw = sorted(d.items(), key=lambda x: utils.alphabetical_sort_key(x[0]))
                        else:
                            groups_raw = sorted(d.items(), key=lambda x: (-len(x[1]), utils.alphabetical_sort_key(x[0])))
                    elif st.startswith('playlist'):
                        # Groups are the playlists themselves (listing order
                        # preserved); the sort mode applies to the themes inside.
                        _scope, _ = _parse_playlist_stat(st)
                        for name in _playlist_names_for_scope(_scope):
                            pdata = playlist_marks.get_playlist(name) or {}
                            groups_raw.append((name, pdata.get('playlist', [])))
                    elif _base == 'series':
                        d = {}
                        for fn in playlist_ops.get_cached_deduplicated_files():
                            meta = metadata_fetch.get_metadata(fn)
                            series = meta.get('series') or meta.get('title', 'Unknown')
                            if isinstance(series, list):
                                for s in series: d.setdefault(s, []).append(fn)
                            else:
                                d.setdefault(series, []).append(fn)
                        if _sort == 'alpha':
                            groups_raw = sorted(d.items(), key=lambda x: utils.alphabetical_sort_key(x[0]))
                        elif _sort == 'popularity':
                            def _spop(item):
                                ranks = [metadata_fetch.get_metadata(fn).get('popularity') for fn in item[1]]
                                ranks = [r for r in ranks if r is not None]
                                return min(ranks) if ranks else float('inf')
                            groups_raw = sorted(d.items(), key=_spop)
                        else:
                            groups_raw = sorted(d.items(), key=lambda x: (-len(x[1]), utils.alphabetical_sort_key(x[0])))
                    elif _base == 'title':
                        d = {}
                        for fn in playlist_ops.get_cached_deduplicated_files():
                            meta = metadata_fetch.get_metadata(fn)
                            title = meta.get('title') or 'Unknown'
                            d.setdefault(title, []).append(fn)
                        if _sort == 'popularity':
                            def _tpop(item):
                                ranks = [metadata_fetch.get_metadata(fn).get('popularity') for fn in item[1]]
                                ranks = [r for r in ranks if r is not None]
                                return min(ranks) if ranks else float('inf')
                            groups_raw = sorted(d.items(), key=_tpop)
                        else:
                            groups_raw = sorted(d.items(), key=lambda x: utils.alphabetical_sort_key(x[0]))
                    elif _base == 'season':
                        d = {}
                        for fn in playlist_ops.get_cached_deduplicated_files():
                            meta = metadata_fetch.get_metadata(fn)
                            s = meta.get('season') or 'Unknown'
                            if s == 'N/A': s = 'Unknown'
                            d.setdefault(s, []).append(fn)
                        def _sk(s):
                            if s == 'Unknown': return (9999, 4)
                            try:
                                sn, yr = s.split()
                                return (int(yr), {'Winter':0,'Spring':1,'Summer':2,'Fall':3}.get(sn, 4))
                            except Exception: return (9999, 4)
                        groups_raw = [(s, d[s]) for s in sorted(d, key=_sk, reverse=True)]
                    elif _base == 'year':
                        d = {}
                        for fn in playlist_ops.get_cached_deduplicated_files():
                            meta = metadata_fetch.get_metadata(fn)
                            season = meta.get('season', '')
                            yr = season[-4:] if season and season[-4:].isdigit() else 'Unknown'
                            if yr.isdigit():
                                y = int(yr)
                                if y >= 2000: g = str(y)
                                elif y >= 1990: g = '1990s'
                                elif y >= 1980: g = '1980s'
                                elif y >= 1970: g = '1970s'
                                elif y >= 1960: g = '1960s'
                                else: g = 'Pre-60s'
                            else:
                                g = 'Unknown'
                            d.setdefault(g, []).append(fn)
                        def _yk(g):
                            if g.isdigit(): return -int(g)
                            elif g.endswith('s'): return -int(g[:4])
                            elif g == 'Pre-60s': return -1950
                            else: return 9999
                        groups_raw = [(g, d[g]) for g in sorted(d, key=_yk)]
                    elif _base == 'studio':
                        d = {}
                        for fn in playlist_ops.get_cached_deduplicated_files():
                            meta = metadata_fetch.get_metadata(fn)
                            for studio in meta.get('studios', []):
                                d.setdefault(studio, []).append(fn)
                        if _sort == 'alpha':
                            groups_raw = sorted(d.items(), key=lambda x: utils.alphabetical_sort_key(x[0]))
                        else:
                            groups_raw = sorted(d.items(), key=lambda x: (-len(x[1]), utils.alphabetical_sort_key(x[0])))
                    elif _base == 'tag':
                        d = {}
                        for fn in playlist_ops.get_cached_deduplicated_files():
                            meta = metadata_fetch.get_metadata(fn)
                            for tag in information_popup.get_tags(meta):
                                d.setdefault(tag, []).append(fn)
                        if _sort == 'alpha':
                            groups_raw = sorted(d.items(), key=lambda x: utils.alphabetical_sort_key(x[0]))
                        else:
                            groups_raw = sorted(d.items(), key=lambda x: (-len(x[1]), utils.alphabetical_sort_key(x[0])))
                    elif _base == 'anilist_tag':
                        d = {}
                        for fn in playlist_ops.get_cached_deduplicated_files():
                            meta = metadata_fetch.get_metadata(fn)
                            al_id = meta.get('anilist')
                            if not al_id:
                                continue
                            al_data = state.metadata.anilist_metadata.get(str(al_id), {})
                            for tag in al_data.get('tags', []):
                                name = tag.get('name')
                                if name:
                                    d.setdefault(name, []).append(fn)
                        if _sort == 'alpha':
                            groups_raw = sorted(d.items(), key=lambda x: utils.alphabetical_sort_key(x[0]))
                        else:
                            groups_raw = sorted(d.items(), key=lambda x: (-len(x[1]), utils.alphabetical_sort_key(x[0])))
                    elif _base == 'type':
                        d = {}
                        for fn in playlist_ops.get_cached_deduplicated_files():
                            meta = metadata_fetch.get_metadata(fn)
                            t = information_popup.get_format(meta) or 'Unknown'
                            d.setdefault(t, []).append(fn)
                        groups_raw = sorted(d.items(), key=lambda x: (-len(x[1]), utils.alphabetical_sort_key(x[0])))
                    elif _base == 'slug':
                        d = {}
                        for fn in playlist_ops.get_cached_deduplicated_files():
                            meta = metadata_fetch.get_metadata(fn)
                            slug = meta.get('slug', 'Unknown')
                            d.setdefault(slug, []).append(fn)
                        if _sort == 'alpha':
                            groups_raw = sorted(d.items(), key=lambda x: utils.alphabetical_sort_key(x[0]))
                        else:
                            groups_raw = sorted(d.items(), key=lambda x: (-len(x[1]), utils.alphabetical_sort_key(x[0])))
                except Exception as e:
                    print(f"[directory_groups error] {e}")
                total = sum(len(files) for _, files in groups_raw)
                groups_out = [{'label': label, 'count': len(files)} for label, files in groups_raw]
                web_server.push_directory_groups(groups_out, st, total, to_sid=_sid)
            threading.Thread(target=_run_dir_groups, daemon=True).start()

        elif action == 'get_directory_themes':
            stat_type = str(data.get('stat_type', '')).strip()
            group_label = str(data.get('group_label', ''))
            sid = data.get('_sid')
            request_id = data.get('request_id')
            offset = data.get('offset', 0)
            if type(offset) is not int or offset < 0 or (offset and request_id is None):
                return
            if request_id is not None and type(request_id) is not int:
                return

            def _run_dir_themes(st=stat_type, gl=group_label, _sid=sid):
                view_key = (_sid, request_id, st, gl)
                if offset:
                    view = _directory_theme_view(view_key)
                    _send_directory_theme_results(
                        view or (), st, gl, _sid, request_id, offset,
                        error='reload' if view is None else None,
                    )
                    return

                # Rebuild the group's file list (same logic as above but for one group)
                try:
                    files = []
                    # Strip sort suffix — 'series_alpha' → 'series', 'artist_alpha' → 'artist', etc.
                    _base = st.removesuffix('_alpha').removesuffix('_popularity')
                    _preserve_order = st.startswith('playlist')
                    if _preserve_order:
                        # gl is the playlist name; order/dedupe per the chosen mode.
                        _scope, _mode = _parse_playlist_stat(st)
                        pdata = playlist_marks.get_playlist(gl) or {}
                        files, _nf = stats_ops._build_playlist_theme_list(pdata.get('playlist', []), _mode)
                    elif _base == 'artist':
                        for fn in playlist_ops.get_cached_deduplicated_files():
                            fd = metadata_fetch.get_file_metadata_by_name(fn)
                            if not fd: continue
                            slug = fd.get('slug')
                            meta = metadata_fetch.get_metadata(fn)
                            for song in meta.get('songs', []):
                                if song.get('slug') == slug:
                                    if gl in song.get('artist', []):
                                        files.append(fn)
                                    break
                    elif _base == 'series':
                        for fn in playlist_ops.get_cached_deduplicated_files():
                            meta = metadata_fetch.get_metadata(fn)
                            series = meta.get('series') or meta.get('title', 'Unknown')
                            if isinstance(series, list):
                                if gl in series: files.append(fn)
                            else:
                                if series == gl: files.append(fn)
                    elif _base == 'title':
                        for fn in playlist_ops.get_cached_deduplicated_files():
                            meta = metadata_fetch.get_metadata(fn)
                            if (meta.get('title') or 'Unknown') == gl: files.append(fn)
                    elif _base == 'season':
                        for fn in playlist_ops.get_cached_deduplicated_files():
                            meta = metadata_fetch.get_metadata(fn)
                            s = meta.get('season') or 'Unknown'
                            if s == 'N/A': s = 'Unknown'
                            if s == gl: files.append(fn)
                    elif _base == 'year':
                        for fn in playlist_ops.get_cached_deduplicated_files():
                            meta = metadata_fetch.get_metadata(fn)
                            season = meta.get('season', '')
                            yr = season[-4:] if season and season[-4:].isdigit() else 'Unknown'
                            if yr.isdigit():
                                y = int(yr)
                                if y >= 2000: g = str(y)
                                elif y >= 1990: g = '1990s'
                                elif y >= 1980: g = '1980s'
                                elif y >= 1970: g = '1970s'
                                elif y >= 1960: g = '1960s'
                                else: g = 'Pre-60s'
                            else:
                                g = 'Unknown'
                            if g == gl: files.append(fn)
                    elif _base == 'studio':
                        for fn in playlist_ops.get_cached_deduplicated_files():
                            meta = metadata_fetch.get_metadata(fn)
                            if gl in meta.get('studios', []): files.append(fn)
                    elif _base == 'tag':
                        for fn in playlist_ops.get_cached_deduplicated_files():
                            meta = metadata_fetch.get_metadata(fn)
                            if gl in information_popup.get_tags(meta): files.append(fn)
                    elif _base == 'type':
                        for fn in playlist_ops.get_cached_deduplicated_files():
                            meta = metadata_fetch.get_metadata(fn)
                            if (information_popup.get_format(meta) or 'Unknown') == gl: files.append(fn)
                    elif _base == 'slug':
                        for fn in playlist_ops.get_cached_deduplicated_files():
                            meta = metadata_fetch.get_metadata(fn)
                            if meta.get('slug', 'Unknown') == gl: files.append(fn)
                    if not _preserve_order:
                        files.sort(key=lists.theme_sort_key)
                except Exception:
                    get_logger().exception("Could not list directory themes")
                    _send_directory_theme_results((), st, gl, _sid, request_id, offset, error='retry')
                    return
                if request_id is not None and len(files) > _DIRECTORY_THEME_PAGE_SIZE:
                    _directory_theme_view(view_key, files)
                _send_directory_theme_results(files, st, gl, _sid, request_id, offset)
            threading.Thread(target=_run_dir_themes, daemon=True).start()

        elif action == 'get_buzz_presets':
            presets_list = [{'index': i, 'name': p[0]} for i, p in enumerate(buzz.BUZZ_PRESETS)]
            web_server.push_buzz_presets(presets_list, buzz._buzz_preset_index, to_sid=data.get('_sid'))

        elif action == 'set_buzz_preset':
            idx = int(data.get('index', 0))
            if 0 <= idx < len(buzz.BUZZ_PRESETS):
                buzz._buzz_preset_index = idx
            presets_list = [{'index': i, 'name': p[0]} for i, p in enumerate(buzz.BUZZ_PRESETS)]
            web_server.push_buzz_presets(presets_list, buzz._buzz_preset_index)
            if not data.get('silent'):
                buzz._play_buzz_sound(1, 'Test')

        elif action == 'queue_theme':
            fn = str(data.get('filename', '')).strip()
            if fn:
                theme_entry = entry_paths.make_theme_reference(
                    fn, data.get('mal_id'), data.get('slug'), data.get('version')
                )
                if state.metadata.playlist.get('infinite', False):
                    search_ops.add_theme_next(theme_entry, prevent_duplicates=True)
                    config_io.save_config()
                    metadata_display.up_next_text()
                else:
                    web_search._queue_theme_standard(theme_entry)
                bonus_answers._push_web_toggles()

        elif action == 'queue_theme_only':
            fn = str(data.get('filename', '')).strip()
            if fn:
                theme_entry = entry_paths.make_theme_reference(
                    fn, data.get('mal_id'), data.get('slug'), data.get('version')
                )
                web_search._queue_theme_standard(theme_entry)
                bonus_answers._push_web_toggles()

        elif action == 'play_theme_now':
            fn = str(data.get('filename', '')).strip()
            if fn:
                theme_entry = entry_paths.make_theme_reference(
                    fn, data.get('mal_id'), data.get('slug'), data.get('version')
                )
                metadata_display.play_video_from_filename(theme_entry)
                metadata_display.up_next_text()
                bonus_answers._push_web_toggles()

        elif action == 'add_theme':
            fn = str(data.get('filename', '')).strip()
            if fn:
                theme_entry = entry_paths.make_theme_reference(
                    fn, data.get('mal_id'), data.get('slug'), data.get('version')
                )
                search_ops.add_theme_next(theme_entry, prevent_duplicates=True)
                config_io.save_config()
                metadata_display.up_next_text()
                cache_download.prefetch_next_themes()
        elif action == 'get_playlist_info':
            source = _get_web_playlist_source()
            web_server.push_playlist_info(len(source['items']), source['current_index'], to_sid=data.get('_sid'), counter=source['counter'], label=source['label'])
        elif action == 'playlist_goto':
            idx = int(data.get('index', -1))
            source = _get_web_playlist_source()
            if 0 <= idx < len(source['items']):
                if source['is_fixed']:
                    state.widgets.root.after(0, lists.play_fixed_round_by_index, idx)
                else:
                    state.widgets.root.after(0, transport.play_video, idx)
        elif action == 'playlist_delete':
            idx = int(data.get('index', -1))
            source = _get_web_playlist_source()
            if not source['is_fixed'] and 0 <= idx < len(source['items']):
                def _do_delete(i=idx):
                    pl = state.metadata.playlist.get("playlist", [])
                    if not (0 <= i < len(pl)):
                        return
                    del pl[i]
                    # Adjust current_index pointer so current track doesn't shift
                    cur = state.metadata.playlist.get("current_index", 0)
                    if i < cur:
                        state.metadata.playlist["current_index"] = max(0, cur - 1)
                    # Clamp scroll offset so it can't be past the end (causes black screen)
                    entries_count = lists.get_list_entries_count()
                    max_offset = max(0, len(pl) - entries_count)
                    state.lists.current_list_offset = min(state.lists.current_list_offset, max_offset)
                    transport.update_playlist_name()
                    transport.update_current_index()
                    # update_playlist_display rebuilds current_list_content and current_list_selected
                    # correctly, then calls refresh_current_list()
                    if state.lists.list_loaded == "playlist":
                        lists.update_playlist_display()
                    # Build correct args for push_playlist_info(total, current_index, counter, label)
                    new_source = _get_web_playlist_source()
                    web_server.push_playlist_info(len(new_source['items']), new_source['current_index'], counter=new_source['counter'], label=new_source['label'])
                state.widgets.root.after(0, _do_delete)
        elif action == 'get_playlist_chunk':
            offset = int(data.get('offset', 0))
            count  = min(int(data.get('count', 100)), 200)
            source = _get_web_playlist_source()
            items  = source['items']
            cur    = source['current_index']
            chunk  = items[offset: offset + count]
            results = []
            for rel_i, item in enumerate(chunk):
                abs_i = offset + rel_i
                if source['is_fixed']:
                    title = lists.get_fixed_round_title(f'round_{abs_i}', item)
                    slug = ''
                    song_title = ''
                    song_artist = ''
                else:
                    fn = item
                    is_lightning = fn.startswith('[L]')
                    clean_fn = fn[3:] if is_lightning else fn
                    file_data = metadata_fetch.get_file_metadata_by_name(clean_fn)
                    if file_data:
                        mal_key = file_data.get('mal')
                        anime_d = state.metadata.anime_metadata.get(mal_key, {}) if mal_key else {}
                        title = metadata_display.get_display_title({**file_data, **anime_d}) if anime_d else (file_data.get('name') or clean_fn)
                        slug  = ('[L] ' if is_lightning else '') + file_data.get('slug', '')
                        song_title  = ''
                        song_artist = ''
                        for s in (file_data.get('songs') or []):
                            if s.get('slug') == file_data.get('slug', ''):
                                song_title = s.get('title') or ''
                                if abs_i == cur:
                                    song_artist = metadata_fetch.get_artists_string(s.get('artist') or [], total=True)
                                break
                    else:
                        title       = clean_fn
                        slug        = '[L]' if is_lightning else ''
                        song_title  = ''
                        song_artist = ''
                results.append({
                    'i':       abs_i,
                    'title':   title,
                    'slug':    slug,
                    'song':    song_title,
                    'artist':  song_artist,
                    'current': abs_i == cur,
                })
            web_server.push_playlist_chunk(offset, results, to_sid=data.get('_sid'))
        elif action == 'set_difficulty':
            val = data.get('value')
            if val is not None:
                infinite._set_difficulty_from_menu(max(0, min(5, int(val))))
                bonus_answers._push_web_toggles()
        elif action == 'set_auto_bonus':
            val = str(data.get('value', '')).strip() or None
            bonus.set_auto_bonus_start(val)
            bonus_answers._push_web_toggles()
        elif action == 'buzzer_control':
            cmd = str(data.get('cmd', '')).strip().lower()
            print(f"[BUZZER][HOST_ACTION] cmd='{cmd}' running={web_server.is_running()} guessing_extra='{bonus.guessing_extra}'")
            web_server.control_buzzer(cmd)
        elif action == 'score_adjust':
            name = str(data.get('name', '')).strip()
            try:
                delta = float(data.get('delta', 0))
            except (ValueError, TypeError):
                delta = 0.0
            if name and delta != 0:
                scoreboard_control.send_score(name, delta)
        elif action == 'score_set':
            name = str(data.get('name', '')).strip()
            try:
                score = float(data.get('score', 0))
            except (ValueError, TypeError):
                score = 0.0
            if name:
                scoreboard_control.send_command(f"[SCORE_SET][PLAYER]{name}[SCORE]{score}")
        elif action == 'player_add':
            name = str(data.get('name', '')).strip()
            if name:
                scoreboard_control.send_command(f"[PLAYER_ADD][NAME]{name}")
        elif action == 'player_remove':
            name = str(data.get('name', '')).strip()
            if name:
                scoreboard_control.send_command(f"[PLAYER_REMOVE][NAME]{name}")
        elif action == 'player_rename':
            old_name = str(data.get('old_name', '')).strip()
            new_name = str(data.get('new_name', '')).strip()
            if old_name and new_name:
                scoreboard_control.send_command(f"[PLAYER_RENAME][OLD]{old_name}[NEW]{new_name}")
                _rename_team_assignment(old_name, new_name)
        elif action == 'sc_set_prefs':
            cfg_path = os.path.join('scoreboard_data', 'scoreboard_config.json')
            if os.path.exists(cfg_path):
                try:
                    with open(cfg_path, 'r', encoding='utf-8') as cf:
                        sb_cfg = json.load(cf)
                    sb_cfg.setdefault('style', {})
                    sb_cfg['style'].setdefault('delta_auto_send',     {'selected': True})
                    sb_cfg['style'].setdefault('delta_delay_together', {'selected': False})
                    sb_cfg['style']['delta_auto_send']['selected']     = bool(data.get('auto_send', True))
                    sb_cfg['style']['delta_delay_together']['selected'] = bool(data.get('delay_together', False))
                    with open(cfg_path, 'w', encoding='utf-8') as cf:
                        json.dump(sb_cfg, cf, indent=2, ensure_ascii=False)
                except Exception as e:
                    print(f"Error saving sc_set_prefs: {e}")
        elif action == 'sc_set_sort':
            cfg_path = os.path.join('scoreboard_data', 'scoreboard_config.json')
            mode = str(data.get('player_sort', 'added'))
            if mode not in ('added', 'points', 'az'):
                mode = 'added'
            if os.path.exists(cfg_path):
                try:
                    with open(cfg_path, 'r', encoding='utf-8') as cf:
                        sb_cfg = json.load(cf)
                    sb_cfg.setdefault('style', {})
                    sb_cfg['style'].setdefault('player_sort', {'selected': 'points'})
                    sb_cfg['style']['player_sort']['selected'] = mode
                    with open(cfg_path, 'w', encoding='utf-8') as cf:
                        json.dump(sb_cfg, cf, indent=2, ensure_ascii=False)
                except Exception as e:
                    print(f"Error saving sc_set_sort: {e}")
        elif action == 'scores_clear_all':
            scoreboard_control.send_command("[CLEAR_ALL]")
            try:
                _sc_path = os.path.join('scoreboard_data', 'score_changes.json')
                open(_sc_path, 'w', encoding='utf-8').close()
            except Exception as e:
                print(f"Error clearing score history on clear_all: {e}")
            web_server.push_score_history([], to_sid=data.get('_sid'))
        elif action == 'scores_archive':
            scoreboard_control.send_command("[ARCHIVE]")
        elif action == 'get_scores':
            bonus_answers._push_web_scores(to_sid=data.get('_sid'))
        elif action == 'get_score_history':
            entries = scoreboard_control.read_score_changes()
            web_server.push_score_history(entries, to_sid=data.get('_sid'))
        elif action == 'clear_score_history':
            try:
                _sc_path = os.path.join('scoreboard_data', 'score_changes.json')
                open(_sc_path, 'w', encoding='utf-8').close()
            except Exception as e:
                print(f"Error clearing score history: {e}")
            web_server.push_score_history([], to_sid=data.get('_sid'))
        elif action == 'player_set_team':
            name      = str(data.get('name', '')).strip()
            team_name = str(data.get('team', '')).strip()
            if name:
                _save_team_assignment(name, team_name)
                scoreboard_control.send_command(f"[PLAYER_SET_TEAM][NAME]{name}[TEAM]{team_name}")
        elif action == 'get_teams':
            scoreboard_control.send_command("[GET_TEAM_NAMES]")
    state.widgets.root.after(0, _dispatch)
