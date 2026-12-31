"""Session history: tracking, persistence, stats generation, and text export."""

import json
import os
import time
from datetime import datetime
from tkinter import messagebox

from core.app_logging import log_exception
from _app_scripts.file import scoreboard_control
from _app_scripts import utils
from _app_scripts.file.web_server import web_server
import _app_scripts.file.metadata.metadata_fetch as metadata_fetch
import _app_scripts.file.metadata.metadata_display as metadata_display
import _app_scripts.information.information_popup as information_popup
import _app_scripts.queue_round.youtube.youtube_ui as youtube_ui
import _app_scripts.playback.transport as transport

# ---------------------------------------------------------------------------
# Module-owned state
# ---------------------------------------------------------------------------
session_data = []
session_start_time = None
_last_web_revealed_theme_entry = None
_last_web_session_lines = None
_FIXED_PLAYLIST_RELOAD_WINDOW_SECONDS = 5 * 60
_MOST_PLAYED_MIN_THEMES = 3
# The party games on the player page: session log prefix -> name. Each finished round is logged as
# "<prefix>_turn" (skipped Storyteller turns aren't; every Timeline card is). Add new games here.
PARTY_GAMES = {"storyteller": "Storyteller", "timeline": "Timeline", "imposter": "Imposter", "crossover": "Crossover",
               "higher_lower": "Higher or Lower", "majority": "Majority", "fake_title": "Fake Title",
               "fan_art": "Fan Art", "hot_takes": "Hot Takes",
               "whod_win": "Who'd Win?", "safe_bet": "Safe Bet", "plot_points": "Plot Points",
               "vibe_check": "Vibe Check", "bidding_war": "Bidding War", "witness": "Witness",
               "casting": "Casting", "cash_out": "Cash Out", "getting_warmer": "Getting Warmer",
               "ranking": "Ranking", "not_this_year": "Not This Year", "bingo": "Bingo",
               "abridged": "Abridged", "overlap": "Overlap", "doodle_chain": "Doodle Chain",
               "key_frame": "Key Frame"}


# ---------------------------------------------------------------------------
# Public API for external code to manipulate session_data
# ---------------------------------------------------------------------------
def add_entry(entry):
    """Append a single entry to session_data."""
    session_data.append(entry)


def _latest_theme_entry():
    """Return the most recently logged theme/YouTube entry, if any."""
    return next(
        (entry for entry in reversed(session_data)
         if entry.get("type") in ("theme", "youtube")),
        None,
    )


def _push_web_session_history():
    """Publish the complete current session to the web download endpoint."""
    global _last_web_session_lines
    lines = generate_text_from_session_data()
    web_server.push_session_history(
        lines,
        filename=f"guess_the_anime_{session_start_time}.txt",
    )
    _last_web_session_lines = tuple(lines)


def publish_revealed_session_history(entry_type=None, filename=None):
    """Publish once when the current theme's full information is revealed.

    ``entry_type`` and ``filename`` identify the player item that requested the
    reveal.  They prevent a deferred UI callback from accidentally publishing
    the previous log entry while a new theme is still being started.
    """
    global _last_web_revealed_theme_entry
    if not session_data or not session_start_time:
        return False

    latest_theme = _latest_theme_entry()
    if latest_theme is None or latest_theme is _last_web_revealed_theme_entry:
        return False
    if entry_type and latest_theme.get("type", "theme") != entry_type:
        return False
    if filename is not None and latest_theme.get("filename", "") != filename:
        return False

    _push_web_session_history()
    _last_web_revealed_theme_entry = latest_theme
    return True


def publish_final_session_history():
    """Publish final session changes that were not sent by the last reveal."""
    global _last_web_revealed_theme_entry, _last_web_session_lines
    if not session_data or not session_start_time:
        return False

    lines = generate_text_from_session_data()
    if tuple(lines) == _last_web_session_lines:
        return False

    web_server.push_session_history(
        lines,
        filename=f"guess_the_anime_{session_start_time}.txt",
    )
    _last_web_session_lines = tuple(lines)
    _last_web_revealed_theme_entry = _latest_theme_entry()
    return True


# ---------------------------------------------------------------------------
# Theme-type counting helpers
# ---------------------------------------------------------------------------
def get_theme_type_counts(themes):
    """Return opening, ending, insert and other counts in a single pass."""
    counts = [0, 0, 0, 0]

    for filename in themes:
        if filename is None:
            continue

        file_data = metadata_fetch.get_file_metadata_by_name(filename)
        if file_data and file_data.get('slug'):
            slug = file_data['slug']
        else:
            parts = filename.split("-")
            if len(parts) < 2:
                continue
            slug = parts[1].split(".")[0].split("v")[0]

        slug = str(slug).upper()
        if slug.startswith("OP"):
            counts[0] += 1
        elif slug.startswith("ED"):
            counts[1] += 1
        elif slug.startswith("IN"):
            counts[2] += 1
        else:
            counts[3] += 1

    return tuple(counts)


def get_op_ed_counts(themes):
    """Keep the opening/non-opening counts used by existing session summaries."""
    openings, endings, inserts, other = get_theme_type_counts(themes)
    return openings, endings + inserts + other


# ---------------------------------------------------------------------------
# Top-series / top-artist helpers
# ---------------------------------------------------------------------------
def get_top_series_from_session(session_entries):
    series_counts = {}
    unique_themes_per_series = {}

    for entry in session_entries:
        if entry.get("type") == "theme" and entry.get("id") and entry.get("slug"):
            theme_id = f"{entry.get('id')}_{entry.get('slug')}"

            theme_data = metadata_fetch.get_metadata(entry.get("filename", ""))
            series_name = None

            if theme_data:
                series_raw = theme_data.get("series") or theme_data.get("title")
                if isinstance(series_raw, list):
                    series_name = series_raw[0] if series_raw else None
                else:
                    series_name = series_raw

            if not series_name:
                series_name = entry.get("title")

            if series_name:
                if series_name not in unique_themes_per_series:
                    unique_themes_per_series[series_name] = set()
                    series_counts[series_name] = 0

                if theme_id not in unique_themes_per_series[series_name]:
                    unique_themes_per_series[series_name].add(theme_id)
                    series_counts[series_name] += 1

    top_series = [(series, count) for series, count in series_counts.items() if count >= _MOST_PLAYED_MIN_THEMES]
    top_series.sort(key=lambda x: x[1], reverse=True)
    if not top_series:
        return None, 0

    top_count = top_series[0][1]
    tied_series = [series for series, count in top_series if count == top_count]
    if len(tied_series) != 1:
        return None, 0

    top_series_name, count = top_series[0]
    return top_series_name, count


def get_top_artists_from_session(session_entries, max_tied=6):
    artist_counts = {}
    unique_themes = set()

    for entry in session_entries:
        if entry.get("type") == "theme" and entry.get("id") and entry.get("slug"):
            theme_id = f"{entry.get('id')}_{entry.get('slug')}"

            if theme_id not in unique_themes:
                unique_themes.add(theme_id)

                theme_data = metadata_fetch.get_metadata(entry.get("filename", ""))
                if theme_data:
                    credited_artists = set()
                    for theme in theme_data.get("songs", []):
                        if theme.get("slug") == entry.get("slug"):
                            for artist in theme.get("artist", []):
                                if artist and artist not in credited_artists:
                                    credited_artists.add(artist)
                                    artist_counts[artist] = artist_counts.get(artist, 0) + 1

    top_artists = [(artist, count) for artist, count in artist_counts.items() if count >= _MOST_PLAYED_MIN_THEMES]
    top_artists.sort(key=lambda x: (-x[1], x[0].casefold()))
    if not top_artists:
        return [], 0

    top_count = top_artists[0][1]
    tied_artists = [artist for artist, count in top_artists if count == top_count]
    if len(tied_artists) > max_tied:
        return [], 0

    return tied_artists, top_count


def get_top_artist_from_session(session_entries):
    top_artists, count = get_top_artists_from_session(session_entries)
    if len(top_artists) != 1:
        return None, 0

    return top_artists[0], count


# ---------------------------------------------------------------------------
# Stats generation
# ---------------------------------------------------------------------------
def get_unique_themes_from_entries(data=None):
    """Get unique non-lightning filenames from the supplied session entries."""
    if data is None:
        data = session_data

    unique_themes = []
    seen = set()
    for entry in data:
        if entry.get("lightning_mode"):
            continue
        filename = entry.get("filename")
        if filename and filename not in seen:
            unique_themes.append(filename)
            seen.add(filename)
    return unique_themes


def _count_fixed_playlists(data):
    """Count fixed playlists, collapsing quick reloads of the same playlist."""
    last_start_by_playlist = {}
    count = 0
    for entry in data:
        if entry.get("type") != "fixed_rounds_start":
            continue

        name = str(entry.get("playlist_name", "") or "").strip().casefold()
        creator = str(entry.get("creator", "") or "").strip().casefold()
        key = (name, creator)
        timestamp = entry.get("timestamp")
        parsed = None
        try:
            if isinstance(timestamp, (int, float)):
                parsed = float(timestamp)
            elif isinstance(timestamp, str):
                fmt = "%Y-%m-%d %H:%M:%S" if len(timestamp) > 8 else "%H:%M:%S"
                parsed = datetime.strptime(timestamp, fmt).timestamp()
        except (TypeError, ValueError, OverflowError):
            parsed = None

        previous = last_start_by_playlist.get(key)
        is_quick_reload = (
            parsed is not None
            and previous is not None
            and 0 <= parsed - previous <= _FIXED_PLAYLIST_RELOAD_WINDOW_SECONDS
        )
        if not is_quick_reload:
            count += 1
        if parsed is not None:
            last_start_by_playlist[key] = parsed
    return count


def get_session_summary_counts(data=None):
    """Return shared session summary counts for text export and end-session OSD."""
    if data is None:
        data = session_data

    unique_themes = get_unique_themes_from_entries(data)
    opening_count, ending_count = get_op_ed_counts(unique_themes)
    party_counts = {name: sum(1 for entry in data if entry.get("type") == f"{prefix}_turn")
                    for prefix, name in PARTY_GAMES.items()}

    return {
        "themes_played": len(unique_themes),
        "opening_count": opening_count,
        "ending_count": ending_count,
        "lightning_count": sum(
            1 for entry in data
            if entry.get("lightning_mode") and not entry.get("fixed_playlist")
        ),
        "fixed_playlist_count": _count_fixed_playlists(data),
        "youtube_count": sum(
            1 for entry in data
            if entry.get("type") == "youtube"
        ),
        # Only rounds that were played out are logged, so skipped Storyteller turns don't count.
        "storyteller_count": party_counts["Storyteller"],
        "timeline_count": party_counts["Timeline"],
        "party_counts": party_counts,
    }


def generate_session_stats(data=None):
    """Generate session statistics header lines for text file output."""
    if data is None:
        data = session_data
    if not data:
        return []

    stats_lines = []

    first_entry = data[0]
    last_entry = data[-1]
    start_time = utils.parse_timestamp_flexible(first_entry.get("timestamp", ""))
    end_time = utils.parse_timestamp_flexible(last_entry.get("timestamp", ""))
    duration = end_time - start_time
    duration_hours = duration.total_seconds() / 3600
    local_timezone = time.tzname[time.daylight] if time.daylight else time.tzname[0]

    stats_lines.append("=" * 60)
    stats_lines.append("GUESS THE ANIME! SESSION LOG")
    stats_lines.append(start_time.strftime('%B %d, %Y').upper())
    stats_lines.append(
        f"{start_time.strftime('%I:%M%p').lower()} - {end_time.strftime('%I:%M%p').lower()} "
        f"({duration_hours:.1f} HOURS) {local_timezone}"
    )
    stats_lines.append("=" * 60)

    summary = get_session_summary_counts(data)
    op_count = summary["opening_count"]
    ed_count = summary["ending_count"]
    stats_lines.append(f"Themes Played: {summary['themes_played']}")

    if op_count + ed_count > 0:
        op_percent = (op_count / (op_count + ed_count)) * 100
        ed_percent = (ed_count / (op_count + ed_count)) * 100
        stats_lines.append(f"Openings: {op_count} ({op_percent:.1f}%)")
        stats_lines.append(f"Endings: {ed_count} ({ed_percent:.1f}%)")

    lightning_tracks = summary["lightning_count"]
    if lightning_tracks > 0:
        stats_lines.append(f"Lightning Rounds: {lightning_tracks}")
    for name, count in summary["party_counts"].items():     # one line per party game in the text file
        if count > 0:
            stats_lines.append(f"{name} Rounds: {count}")

    fixed_playlist_count = summary["fixed_playlist_count"]
    if fixed_playlist_count > 0:
        stats_lines.append(f"Fixed Playlists: {fixed_playlist_count}")

    youtube_count = summary["youtube_count"]
    if youtube_count > 0:
        stats_lines.append(f"YouTube Videos: {youtube_count}")

    top_series_name, top_series_count = get_top_series_from_session(data)
    if top_series_name:
        stats_lines.append(f"Most Played Series: {top_series_name} ({top_series_count})")

    top_artists, top_artist_count = get_top_artists_from_session(data)
    if top_artists:
        header = "Most Played Artist" if len(top_artists) == 1 else "Most Played Artists"
        stats_lines.append(f"{header}:")
        stats_lines.extend(f"{artist} ({top_artist_count})" for artist in top_artists)

    scoreboard_entries = [entry for entry in data if entry.get("type") == "scoreboard_score"]
    if scoreboard_entries:
        player_scores = {}
        for entry in scoreboard_entries:
            player = entry.get("player", "")
            new_score = entry.get("new_score", 0)
            previous = player_scores.get(player, {})
            player_scores[player] = {
                "score": new_score,
                "team": entry.get("team") or previous.get("team", ""),
            }

        sorted_players = sorted(
            player_scores.items(),
            key=lambda item: (-item[1]["score"], item[0].casefold()),
        )

        stats_lines.append("=" * 60)
        stats_lines.append("-SCOREBOARD-")
        stats_lines.append("PTs   PLAYER")
        stats_lines.append("\u203e" * 12)

        if any(details["team"] for details in player_scores.values()):
            team_groups = {}
            for player, details in sorted_players:
                team = details["team"] or "NO TEAM"
                group = team_groups.setdefault(
                    team.casefold(),
                    {"team": team, "players": []},
                )
                group["players"].append((player, details["score"]))

            sorted_groups = sorted(
                team_groups.values(),
                key=lambda item: (
                    -sum(score for _player, score in item["players"]),
                    item["team"].casefold(),
                ),
            )
            for group in sorted_groups:
                team = group["team"]
                players = group["players"]
                team_total = sum(score for _player, score in players)
                stats_lines.append(f"{team} [{team_total:g} PTs]")
                for player, score in players:
                    score_str = f"{score:g}"
                    score_str += " " * (4 - len(score_str))
                    stats_lines.append(f"{score_str}  {player}")
        else:
            for player, details in sorted_players:
                score_str = f"{details['score']:g}"
                score_str += " " * (4 - len(score_str))
                stats_lines.append(f"{score_str}  {player}")

    stats_lines.append("=" * 60)
    stats_lines.append("")
    return stats_lines


def generate_text_from_session_data(data=None):
    """Generate text format from session_data for text file output."""
    if data is None:
        data = session_data
    text_lines = generate_session_stats(data)

    lightning_round_num = 0
    for i, entry in enumerate(data):
        timestamp = entry.get("timestamp", "")
        entry_type = entry.get("type", "theme")
        filename = entry.get("filename", "")
        lightning_mode = entry.get("lightning_mode")

        title = ""
        time_str = timestamp.split(" ")[-1] if " " in timestamp else timestamp
        session_string = f"{time_str}:"

        if entry_type == "youtube":
            url = entry.get("url", "")
            youtube_title = entry.get("title", "")
            name = entry.get("name", "")
            session_string = f"{session_string} [YOUTUBE VIDEO({url})] - {youtube_title} by {name}"
        elif entry_type == "fixed_rounds_start":
            playlist_name = entry.get("playlist_name", "Unknown")
            creator = entry.get("creator", "N/A")
            round_count = entry.get("round_count", 0)
            session_string = (
                f"{session_string} [FIXED LIGHTNING ROUNDS START] "
                f"{playlist_name} by {creator} ({round_count} rounds)"
            )
        elif entry_type == "scoreboard_score":
            player = entry.get("player", "")
            team = str(entry.get("team", "") or "").strip()
            delta = entry.get("delta", 0)
            old_score = entry.get("old_score", 0)
            new_score = entry.get("new_score", 0)
            delta_str = "PT" if delta == 1 else "PTs"
            session_string = (
                f"{session_string} [SCOREBOARD] "
                f"{'[' + team + '] ' if team else ''}{player} {delta:+g} "
                f"{delta_str} ({old_score} \u2192 {new_score})"
            )
        elif entry_type == "storyteller_start":
            players = entry.get("players", [])
            session_string = f"{session_string} [STORYTELLER START] {len(players)} players: {', '.join(players)}"
        elif entry_type == "storyteller_turn":
            answer = entry.get("answer", {})
            found = ", ".join(answer.get("voters", [])) or "nobody"
            decoys = "; ".join(
                f"{decoy.get('title')} ({decoy.get('owner')}"
                + (f", fooled {', '.join(decoy['voters'])}" if decoy.get("voters") else "") + ")"
                for decoy in entry.get("decoys", [])
            ) or "none"
            points = ", ".join(f"{name} +{pts}" for name, pts in entry.get("points", {}).items() if pts) or "none"
            session_string = (
                f"{session_string} [STORYTELLER #{entry.get('turn')}] {entry.get('storyteller')}: "
                f"“{entry.get('clue')}” → {answer.get('title')} | Found by: {found} | "
                f"Decoys: {decoys} | Points: {points}"
            )
        elif entry_type == "storyteller_end":
            standings = ", ".join(f"{row.get('name')} {row.get('score')}" for row in entry.get("standings", []))
            session_string = f"{session_string} [STORYTELLER END] {standings or 'no players'}"
        elif entry_type == "timeline_start":
            players = entry.get("players", [])
            session_string = f"{session_string} [TIMELINE START] {len(players)} players: {', '.join(players)}"
        elif entry_type == "timeline_turn":
            anime = entry.get("anime", {})
            aired = anime.get("season") or anime.get("year")
            points = ", ".join(f"{name} +{pts}" for name, pts in entry.get("points", {}).items() if pts) or "none"
            session_string = (
                f"{session_string} [TIMELINE #{entry.get('turn')}] {anime.get('title')} ({aired}) | "
                f"Correct: {', '.join(entry.get('correct', [])) or 'nobody'} | "
                f"One off: {', '.join(entry.get('close', [])) or 'nobody'} | Points: {points}"
            )
        elif entry_type == "imposter_start":
            players = entry.get("players", [])
            session_string = f"{session_string} [IMPOSTER START] {len(players)} players: {', '.join(players)}"
        elif entry_type == "imposter_turn":
            clues = ", ".join(f"{name}: {word}" for name, word in entry.get("clues", {}).items()) or "none"
            outcome = {"caught": "caught, guessed wrong", "guessed": "caught, guessed right",
                       "escaped": "got away", "unseen": "got away without a vote"}.get(entry.get("outcome"), "")
            points = ", ".join(f"{name} +{pts}" for name, pts in entry.get("points", {}).items() if pts) or "none"
            session_string = (
                f"{session_string} [IMPOSTER #{entry.get('turn')}] {entry.get('theme')}: "
                f"{entry.get('anime', {}).get('title')} | Imposter: {entry.get('imposter')} ({outcome}) | "
                f"Clues: {clues} | Points: {points}"
            )
        elif entry_type == "imposter_end":
            standings = ", ".join(f"{row.get('name')} {row.get('score')}" for row in entry.get("standings", []))
            session_string = f"{session_string} [IMPOSTER END] {standings or 'no players'}"
        elif entry_type == "crossover_start":
            players = entry.get("players", [])
            session_string = f"{session_string} [CROSSOVER START] {len(players)} players: {', '.join(players)}"
        elif entry_type == "crossover_turn":
            pair = " + ".join(str(anime.get("title")) for anime in entry.get("anime", []))
            points = ", ".join(f"{name} +{pts}" for name, pts in entry.get("points", {}).items() if pts) or "none"
            session_string = (
                f"{session_string} [CROSSOVER #{entry.get('turn')}] {entry.get('giver')}: "
                f"“{entry.get('clue')}” → {pair} | Found by: {', '.join(entry.get('found', [])) or 'nobody'} | "
                f"Points: {points}"
            )
        elif entry_type == "crossover_end":
            standings = ", ".join(f"{row.get('name')} {row.get('score')}" for row in entry.get("standings", []))
            session_string = f"{session_string} [CROSSOVER END] {standings or 'no players'}"
        elif entry_type == "higher_lower_start":
            players = entry.get("players", [])
            session_string = f"{session_string} [HIGHER OR LOWER START] {len(players)} players: {', '.join(players)}"
        elif entry_type == "higher_lower_turn":
            measure = "MAL score" if entry.get("measure") == "score" else "MAL members"
            calls = "; ".join(
                f"{q.get('anime', {}).get('title')} {q.get('answer')} than {q.get('against', {}).get('title')}"
                for q in entry.get("questions", [])) or "none"
            correct = ", ".join(f"{name} {count}" for name, count in entry.get("correct", {}).items()) or "nobody"
            points = ", ".join(f"{name} +{pts}" for name, pts in entry.get("points", {}).items() if pts) or "none"
            session_string = (
                f"{session_string} [HIGHER OR LOWER #{entry.get('turn')}] {measure}: {calls} | "
                f"Right: {correct} | Points: {points}"
            )
        elif entry_type == "higher_lower_end":
            standings = ", ".join(f"{row.get('name')} {row.get('score')}" for row in entry.get("standings", []))
            session_string = f"{session_string} [HIGHER OR LOWER END] {standings or 'no players'}"
        elif entry_type == "majority_start":
            players = entry.get("players", [])
            session_string = f"{session_string} [MAJORITY START] {len(players)} players: {', '.join(players)}"
        elif entry_type == "majority_turn":
            groups = "; ".join(f"{group.get('anime')} ({', '.join(group.get('players', []))})"
                               for group in entry.get("groups", [])) or "no answers"
            ban = f" | Banned by {entry.get('banner')}: {entry.get('ban') or 'nothing'}" if entry.get("banner") else ""
            points = ", ".join(f"{name} +{pts}" for name, pts in entry.get("points", {}).items() if pts) or "none"
            session_string = (
                f"{session_string} [MAJORITY #{entry.get('turn')}] \u201c{entry.get('prompt')}\u201d "
                f"({'written' if entry.get('written') else 'picked'} by {entry.get('picker')}): {groups}{ban} | "
                f"Points: {points}"
            )
        elif entry_type == "majority_end":
            standings = ", ".join(f"{row.get('name')} {row.get('score')}" for row in entry.get("standings", []))
            session_string = f"{session_string} [MAJORITY END] {standings or 'no players'}"
        elif entry_type == "fake_title_start":
            players = entry.get("players", [])
            session_string = f"{session_string} [FAKE TITLE START] {len(players)} players: {', '.join(players)}"
        elif entry_type == "fake_title_turn":
            fakes = "; ".join(f"{name}: \u201c{text}\u201d" for name, text in entry.get("fakes", {}).items()) or "none"
            house = f" | Other anime: {'; '.join(entry.get('house', []))}" if entry.get("house") else ""
            found = ", ".join(entry.get("found", [])) or "nobody"
            points = ", ".join(f"{name} +{pts}" for name, pts in entry.get("points", {}).items() if pts) or "none"
            swapped = entry.get("skipped") or 0
            skipped = f" ({swapped} cover{'s' if swapped != 1 else ''} swapped)" if swapped else ""
            session_string = (
                f"{session_string} [FAKE TITLE #{entry.get('turn')}] {entry.get('anime', {}).get('title')}{skipped} | "
                f"Fakes: {fakes}{house} | Found it: {found} | Points: {points}"
            )
        elif entry_type == "fake_title_end":
            standings = ", ".join(f"{row.get('name')} {row.get('score')}" for row in entry.get("standings", []))
            session_string = f"{session_string} [FAKE TITLE END] {standings or 'no players'}"
        elif entry_type == "fan_art_start":
            players = entry.get("players", [])
            session_string = f"{session_string} [FAN ART START] {len(players)} players: {', '.join(players)}"
        elif entry_type == "fan_art_turn":
            right = ", ".join(entry.get("right", [])) or "nobody"
            points = ", ".join(f"{name} +{pts}" for name, pts in entry.get("points", {}).items() if pts) or "none"
            guessers = f" | Guessers: {entry['guessers']}" if "guessers" in entry else ""
            session_string = (
                f"{session_string} [FAN ART #{entry.get('turn')}] {entry.get('artist')} drew "
                f"{entry.get('anime', {}).get('title')} | Got it: {right} | Wrong guesses: {entry.get('wrong', 0)}{guessers} | "
                f"Points: {points}"
            )
        elif entry_type == "fan_art_end":
            standings = ", ".join(f"{row.get('name')} {row.get('score')}" for row in entry.get("standings", []))
            session_string = f"{session_string} [FAN ART END] {standings or 'no players'}"
        elif entry_type == "getting_warmer_start":
            players = entry.get("players", [])
            session_string = f"{session_string} [GETTING WARMER START] {len(players)} players: {', '.join(players)}"
        elif entry_type == "getting_warmer_turn":
            solved = (f"{entry['winner']} got it in {entry.get('seconds')}s" if entry.get("winner") else "nobody got it")
            points = ", ".join(f"{name} +{pts}" for name, pts in entry.get("points", {}).items() if pts) or "none"
            session_string = (
                f"{session_string} [GETTING WARMER #{entry.get('turn')}] {entry.get('giver')}: "
                f"{entry.get('anime', {}).get('title')} ({entry.get('difficulty')}), {solved} | "
                f"Clues: {len(entry.get('clues', []))} | Wrong guesses: {entry.get('guesses')} | "
                f"Guessers: {entry.get('guessers')} | Points: {points}"
            )
        elif entry_type == "getting_warmer_end":
            standings = ", ".join(f"{row.get('name')} {row.get('score')}" for row in entry.get("standings", []))
            session_string = f"{session_string} [GETTING WARMER END] {standings or 'no players'}"
        elif entry_type == "not_this_year_start":
            players = entry.get("players", [])
            session_string = f"{session_string} [NOT THIS YEAR START] {len(players)} players: {', '.join(players)}"
        elif entry_type == "not_this_year_turn":
            passes = entry.get("passes", 0)
            how = " (time's up)" if entry.get("timed_out") else ""
            session_string = (
                f"{session_string} [NOT THIS YEAR DECK {entry.get('deck')} #{entry.get('turn')}] {entry.get('anime')} "
                f"({entry.get('year')}) | taken by {entry.get('taker')}{how} with {entry.get('chips', 0)} chips | "
                f"{passes} pass{'es' if passes != 1 else ''}"
            )
        elif entry_type == "not_this_year_deck":
            rows = "; ".join(
                f"{row.get('name')}: {row.get('cards')} − {row.get('chips')} chips = {row.get('score')} "
                f"(#{row.get('place')}, +{row.get('points')})" for row in entry.get("players", []))
            aside = ", ".join(str(year) for year in entry.get("set_aside", []))
            session_string = (f"{session_string} [NOT THIS YEAR DECK {entry.get('deck')} COUNT] {rows or 'no players'} | "
                              f"Set aside: {aside or 'none'}")
        elif entry_type == "not_this_year_end":
            standings = ", ".join(f"{row.get('name')} {row.get('score')}" for row in entry.get("standings", []))
            session_string = f"{session_string} [NOT THIS YEAR END] {standings or 'no players'}"
        elif entry_type == "bingo_start":
            players = entry.get("players", [])
            session_string = f"{session_string} [BINGO START] {len(players)} players: {', '.join(players)}"
        elif entry_type == "bingo_turn":
            picks = "; ".join(
                f"{row.get('name')} {row.get('outcome')}" + (f" on {row.get('square')}" if row.get("square") else "")
                + (f" (open fits: {', '.join(row.get('open_fits', []))})" if row.get("outcome") in ("skipped", "wrong")
                   and row.get("open_fits") else "")
                for row in entry.get("players", []))
            bingos = f" | Bingo: {', '.join(entry['bingos'])}" if entry.get("bingos") else ""
            session_string = (
                f"{session_string} [BINGO ROUND {entry.get('round')} CALL {entry.get('call')}] {entry.get('anime')} | "
                f"Fits: {', '.join(entry.get('fits', [])) or 'none'} | {picks or 'no picks'}{bingos}"
            )
        elif entry_type == "bingo_round":
            rows = "; ".join(
                f"#{row.get('place')} {row.get('name')}: "
                + (f"bingo on call {row.get('bingo_call')}" if row.get("bingo") else f"{row.get('filled')} squares")
                + f" (+{row.get('points')})" for row in entry.get("players", []))
            session_string = (f"{session_string} [BINGO ROUND {entry.get('round')} RESULTS] {entry.get('calls')} calls | "
                              f"{rows or 'no players'} | Board: {', '.join(entry.get('board', []))}")
        elif entry_type == "bingo_end":
            standings = ", ".join(f"{row.get('name')} {row.get('score')}" for row in entry.get("standings", []))
            session_string = f"{session_string} [BINGO END] {standings or 'no players'}"
        elif entry_type == "bingo_cards_theme":
            picks = "; ".join(f"{row.get('name')} {row.get('outcome')} on {row.get('square')}"
                              for row in entry.get("picks", []))
            session_string = f"{session_string} [BINGO CARDS] {entry.get('anime')} | {picks or 'no picks'}"
        elif entry_type == "bingo_cards_finish":
            session_string = (
                f"{session_string} [BINGO CARD] {entry.get('name')} finished card {entry.get('number')} in "
                f"{entry.get('themes')} themes: {entry.get('filled')} squares, +{entry.get('points')} | "
                f"Line: {', '.join(entry.get('line', []))}"
            )
        elif entry_type == "bingo_cards_scored":
            cards = ", ".join(f"{row.get('name')} +{row.get('points')} (card {row.get('number')})"
                              for row in entry.get("cards", []))
            session_string = f"{session_string} [BINGO CARDS SCORED] {cards or 'no squares filled'}"
        elif entry_type == "bingo_cards_cleared":
            session_string = f"{session_string} [BINGO CARDS CLEARED] {entry.get('cards', 0)} cards, no points"
        elif entry_type == "abridged_start":
            players = entry.get("players", [])
            session_string = f"{session_string} [ABRIDGED START] {len(players)} players: {', '.join(players)}"
        elif entry_type == "abridged_turn":
            got = "; ".join(f"{row.get('anime')} ({', '.join([str(row.get('by'))] + list(row.get('also') or []))})"
                            for row in entry.get("got", []))
            points = ", ".join(f"{name} +{value}" for name, value in entry.get("points", {}).items())
            session_string = (
                f"{session_string} [ABRIDGED #{entry.get('turn')} {str(entry.get('stage', '')).upper()}] "
                f"{entry.get('giver')} | Got: {got or 'none'} | Wrong guesses: {entry.get('wrong')} | "
                f"Skips: {entry.get('skips')} | Points: {points or 'none'}"
            )
        elif entry_type == "abridged_end":
            standings = ", ".join(f"{row.get('name')} {row.get('score')}" for row in entry.get("standings", []))
            session_string = f"{session_string} [ABRIDGED END] {standings or 'no players'}"
        elif entry_type == "overlap_start":
            players = entry.get("players", [])
            session_string = f"{session_string} [OVERLAP START] {len(players)} players: {', '.join(players)}"
        elif entry_type == "overlap_turn":
            anime = entry.get("anime") or {}
            picks = "; ".join(f"{name} {area}" for name, area in entry.get("picks", {}).items())
            session_string = (
                f"{session_string} [OVERLAP SET {entry.get('set')} ANIME {entry.get('number')}] {anime.get('title')} "
                f"({anime.get('year')}) | {entry.get('area')} | {picks or 'no picks'} | "
                f"Right: {', '.join(entry.get('right', [])) or 'nobody'}"
            )
        elif entry_type == "overlap_set":
            solves = "; ".join(f"{row.get('name')} {'solved it' if row.get('right') else str(row.get('rings_right')) + ' right'}"
                               f" on anime {row.get('on')}" for row in entry.get("solves", []))
            session_string = (f"{session_string} [OVERLAP SET {entry.get('set')} RULES] {' | '.join(entry.get('rules', []))} | "
                              f"{entry.get('anime')} anime, ended: {entry.get('reason')} | Solves: {solves or 'none'}")
        elif entry_type == "overlap_end":
            standings = ", ".join(f"{row.get('name')} {row.get('score')}" for row in entry.get("standings", []))
            session_string = f"{session_string} [OVERLAP END] {standings or 'no players'}"
        elif entry_type == "ranking_start":
            players = entry.get("players", [])
            session_string = f"{session_string} [RANKING START] {len(players)} players: {', '.join(players)}"
        elif entry_type == "ranking_turn":
            ranking = ", ".join(f"{place}. {row.get('title')}" for place, row in enumerate(entry.get("ranking", []), 1))
            questions = "; ".join(f"{row.get('question')} {row.get('answer')} ({', '.join(row.get('right', [])) or 'nobody'})"
                                  for row in entry.get("questions", []))
            points = ", ".join(f"{name} +{pts}" for name, pts in entry.get("points", {}).items() if pts) or "none"
            session_string = (
                f"{session_string} [RANKING #{entry.get('turn')}] {entry.get('prompt')} | {entry.get('rankings')} rankings | "
                f"{ranking} | Questions: {questions} | Points: {points}"
            )
        elif entry_type == "ranking_end":
            standings = ", ".join(f"{row.get('name')} {row.get('score')}" for row in entry.get("standings", []))
            session_string = f"{session_string} [RANKING END] {standings or 'no players'}"
        elif entry_type == "hot_takes_start":
            players = entry.get("players", [])
            session_string = f"{session_string} [HOT TAKES START] {len(players)} players: {', '.join(players)}"
        elif entry_type == "hot_takes_turn":
            matchups = []
            for matchup in entry.get("matchups", []):
                votes = matchup.get("votes", {})
                score = " vs ".join(f"{name} {count}" for name, count in votes.items())
                winner = matchup.get("winner")
                matchups.append(f"{matchup.get('type')} ({matchup.get('anime', {}).get('title')}): {score}"
                                + (f", {winner} wins" if winner else ", tie"))
            points = ", ".join(f"{name} +{pts}" for name, pts in entry.get("points", {}).items() if pts) or "none"
            session_string = (
                f"{session_string} [HOT TAKES #{entry.get('turn')}] {'; '.join(matchups) or 'no matchups'} | "
                f"Points: {points}"
            )
        elif entry_type == "hot_takes_end":
            standings = ", ".join(f"{row.get('name')} {row.get('score')}" for row in entry.get("standings", []))
            session_string = f"{session_string} [HOT TAKES END] {standings or 'no players'}"
        elif entry_type == "whod_win_start":
            players = entry.get("players", [])
            session_string = f"{session_string} [WHO'D WIN START] {len(players)} players: {', '.join(players)}"
        elif entry_type == "whod_win_turn":
            matchups = []
            for matchup in entry.get("matchups", []):
                fighters = " vs ".join(
                    f"{fighter.get('name')} ({fighter.get('character')}, {fighter.get('series')}"
                    f"{', kept' if fighter.get('kept') else ''}) {fighter.get('votes', 0)}"
                    for fighter in matchup.get("fighters", []))
                winner = matchup.get("winner")
                matchups.append(f"{matchup.get('prompt')} {fighters}" + (f", {winner} wins" if winner else ", tie"))
            points = ", ".join(f"{name} +{pts}" for name, pts in entry.get("points", {}).items() if pts) or "none"
            session_string = (
                f"{session_string} [WHO'D WIN #{entry.get('turn')}] {'; '.join(matchups) or 'no matchups'} | "
                f"Points: {points}"
            )
        elif entry_type == "whod_win_end":
            standings = ", ".join(f"{row.get('name')} {row.get('score')}" for row in entry.get("standings", []))
            session_string = f"{session_string} [WHO'D WIN END] {standings or 'no players'}"
        elif entry_type == "safe_bet_start":
            players = entry.get("players", [])
            session_string = f"{session_string} [SAFE BET START] {len(players)} players: {', '.join(players)}"
        elif entry_type == "safe_bet_turn":
            named = "; ".join(entry.get("named", [])) or "none"
            mistake = f" | Didn't fit: {entry.get('mistake')}" if entry.get("mistake") else ""
            bets = ", ".join(f"{name} {bet}" for name, bet in entry.get("bets", {}).items()) or "none"
            points = ", ".join(f"{name} +{pts}" for name, pts in entry.get("points", {}).items() if pts) or "none"
            session_string = (
                f"{session_string} [SAFE BET #{entry.get('turn')}] \u201c{entry.get('category')}\u201d: "
                f"{entry.get('namer')} named {len(entry.get('named', []))} ({named}){mistake} | Bets: {bets} | "
                f"Points: {points}"
            )
        elif entry_type == "safe_bet_end":
            standings = ", ".join(f"{row.get('name')} {row.get('score')}" for row in entry.get("standings", []))
            session_string = f"{session_string} [SAFE BET END] {standings or 'no players'}"
        elif entry_type == "plot_points_start":
            players = entry.get("players", [])
            session_string = f"{session_string} [PLOT POINTS START] {len(players)} players: {', '.join(players)}"
        elif entry_type == "plot_points_turn":
            picks = "; ".join(f"{name}: {' + '.join(words)}" for name, words in entry.get("picks", {}).items()) or "none"
            points = ", ".join(f"{name} +{pts}" for name, pts in entry.get("points", {}).items() if pts) or "none"
            guessers = f" | Guessers: {entry['guessers']}" if "guessers" in entry else ""
            session_string = (
                f"{session_string} [PLOT POINTS #{entry.get('turn')}] {entry.get('giver')}: "
                f"{entry.get('anime', {}).get('title')} → {' + '.join(entry.get('words', []))} | Picks: {picks}{guessers} | "
                f"Points: {points}"
            )
        elif entry_type == "plot_points_end":
            standings = ", ".join(f"{row.get('name')} {row.get('score')}" for row in entry.get("standings", []))
            session_string = f"{session_string} [PLOT POINTS END] {standings or 'no players'}"
        elif entry_type == "vibe_check_start":
            players = entry.get("players", [])
            session_string = f"{session_string} [VIBE CHECK START] {len(players)} players: {', '.join(players)}"
        elif entry_type == "vibe_check_turn":
            picked = "; ".join(f"{row.get('title')}: {', '.join(row.get('by', []))}" for row in entry.get("picked", []))
            points = ", ".join(f"{name} {pts:+d}" for name, pts in entry.get("points", {}).items() if pts) or "none"
            session_string = (
                f"{session_string} [VIBE CHECK #{entry.get('turn')}] \u201c{entry.get('word')}\u201d | "
                f"Picked: {picked or 'none'} | Points: {points}"
            )
        elif entry_type == "vibe_check_end":
            standings = ", ".join(f"{row.get('name')} {row.get('score')}" for row in entry.get("standings", []))
            session_string = f"{session_string} [VIBE CHECK END] {standings or 'no players'}"
        elif entry_type == "bidding_war_start":
            players = entry.get("players", [])
            session_string = f"{session_string} [BIDDING WAR START] {len(players)} players: {', '.join(players)}"
        elif entry_type == "bidding_war_turn":
            if entry.get("buyer"):
                matched = ", ".join(entry.get("matched", [])) or "no goal"
                sale = f"{entry.get('buyer')} for {entry.get('price')} (+{entry.get('points')}, {matched})"
            else:
                sale = "unsold"
            auction = f"AUCTION {entry['auction']} " if entry.get("auction") else ""
            session_string = (
                f"{session_string} [BIDDING WAR {auction}LOT {entry.get('lot_number', entry.get('turn'))}] {entry.get('lot')} | {sale} | "
                f"Bids: {entry.get('bids')} | Goals in play on it: {', '.join(entry.get('tags', [])) or 'none'}"
            )
        elif entry_type == "bidding_war_goals":
            rows = "; ".join(
                f"{row.get('name')}: {row.get('easy')} + {row.get('hard')} → {len(row.get('bought', []))} bought, "
                f"+{row.get('points')}, {row.get('credits_left')} left"
                + (f" (+{row['savings_bonus']} savings)" if row.get("savings_bonus") else "")
                for row in entry.get("players", []))
            auction = f" AUCTION {entry['auction']}" if entry.get("auction") else ""
            session_string = f"{session_string} [BIDDING WAR{auction} GOALS] {rows or 'no players'}"
        elif entry_type == "witness_start":
            players = entry.get("players", [])
            session_string = f"{session_string} [WITNESS START] {len(players)} players: {', '.join(players)}"
        elif entry_type == "witness_turn":
            target = entry.get("target") or {}
            questions = "; ".join(f"{text or 'no answer'} {(answer or '-').upper()}"
                                  for text, answer in entry.get("questions", []))
            guesses = ", ".join(f"{name}: {guess}" for name, guess in (entry.get("guesses") or {}).items())
            points = ", ".join(f"{name} +{value}" for name, value in (entry.get("points") or {}).items()) or "none"
            ending = "everyone cut the target" if entry.get("caught") else f"Guesses: {guesses or 'none'}"
            guesser_count = f" | Guessers: {entry['guessers']}" if "guessers" in entry else ""
            safe_cuts = ", ".join(f"{name}: {count}" for name, count in entry.get("safe_cuts", {}).items())
            kept = f" | Safe selections: {safe_cuts}" if safe_cuts else ""
            session_string = (
                f"{session_string} [WITNESS #{entry.get('turn')}] {entry.get('witness')} | Target: "
                f"{target.get('name')} ({target.get('anime')}) | {questions} | "
                f"Cleared: {', '.join(entry.get('cleared', [])) or 'none'} | {ending}{guesser_count}{kept} | Points: {points}"
            )
        elif entry_type == "casting_start":
            players = entry.get("players", [])
            session_string = f"{session_string} [CASTING START] {len(players)} players: {', '.join(players)}"
        elif entry_type == "casting_turn":
            show = entry.get("show") or {}
            cast = ", ".join(f"{character}: {name}" for character, name in (entry.get("cast") or {}).items())
            points = ", ".join(f"{name} +{value}" for name, value in (entry.get("points") or {}).items()) or "none"
            session_string = (f"{session_string} [CASTING #{entry.get('turn')}] {show.get('title')} | "
                              f"{cast or 'no cast'} | Points: {points}")
        elif entry_type == "casting_end":
            standings = ", ".join(f"{row.get('name')} {row.get('score')}" for row in entry.get("standings", []))
            session_string = f"{session_string} [CASTING END] {standings or 'no players'}"
        elif entry_type == "doodle_chain_start":
            players = entry.get("players", [])
            session_string = f"{session_string} [DOODLE CHAIN START] {len(players)} players: {', '.join(players)}"
        elif entry_type == "doodle_chain_turn":
            chains = []
            for chain in entry.get("chains") or []:
                guesses = [step.get("anime") for step in chain.get("steps") or [] if step.get("kind") == "guess"]
                trail = " → ".join([(chain.get("anime") or {}).get("title") or "?"] + guesses)
                chains.append(f"{chain.get('starter')}: {trail}")
            points = ", ".join(f"{name} +{value}" for name, value in (entry.get("points") or {}).items()) or "none"
            session_string = (f"{session_string} [DOODLE CHAIN] {' | '.join(chains) or 'no chains'} | "
                              f"Points: {points}")
        elif entry_type == "doodle_chain_end":
            standings = ", ".join(f"{row.get('name')} {row.get('score')}" for row in entry.get("standings", []))
            session_string = f"{session_string} [DOODLE CHAIN END] {standings or 'no players'}"
        elif entry_type == "key_frame_start":
            players = entry.get("players", [])
            session_string = f"{session_string} [KEY FRAME START] {len(players)} players: {', '.join(players)}"
        elif entry_type == "key_frame_turn":
            themes = []
            for theme in entry.get("themes") or []:
                guesses = ", ".join(f"{name} {second}" for name, second in (theme.get("guesses") or {}).items())
                themes.append(f"{theme.get('anime')} {theme.get('theme')} at {theme.get('answer')} ({guesses or 'no guesses'})")
            points = ", ".join(f"{name} +{value}" for name, value in (entry.get("points") or {}).items()) or "none"
            session_string = (f"{session_string} [KEY FRAME ROUND {entry.get('turn')}] {' | '.join(themes) or 'no themes'} | "
                              f"Points: {points}")
        elif entry_type == "key_frame_end":
            standings = ", ".join(f"{row.get('name')} {row.get('score')}" for row in entry.get("standings", []))
            session_string = f"{session_string} [KEY FRAME END] {standings or 'no players'}"
        elif entry_type == "cash_out_start":
            players = entry.get("players", [])
            session_string = f"{session_string} [CASH OUT START] {len(players)} players: {', '.join(players)}"
        elif entry_type == "cash_out_turn":
            covers = entry.get("covers") or []
            misfits = sum(not cover.get("fits") for cover in covers)
            ending = {"bust": "bust", "out": "everyone cashed out", "deck": "the deck ran out"}.get(entry.get("outcome"),
                                                                                                  "over")
            coins = ", ".join(f"{name} {value}" for name, value in (entry.get("coins") or {}).items()) or "none"
            points = ", ".join(f"{name} +{value}" for name, value in (entry.get("points") or {}).items()) or "none"
            session_string = (f"{session_string} [CASH OUT #{entry.get('turn')}] {entry.get('category')} | "
                              f"{len(covers)} anime, {misfits} didn't fit, {ending} | Coins: {coins} | Points: {points}")
        elif entry_type == "cash_out_end":
            standings = ", ".join(f"{row.get('name')} {row.get('score')}" for row in entry.get("standings", []))
            session_string = f"{session_string} [CASH OUT END] {standings or 'no players'}"
        elif entry_type == "witness_end":
            standings = ", ".join(f"{row.get('name')} {row.get('score')}" for row in entry.get("standings", []))
            session_string = f"{session_string} [WITNESS END] {standings or 'no players'}"
        elif entry_type == "bidding_war_end":
            standings = ", ".join(f"{row.get('name')} {row.get('score')}" for row in entry.get("standings", []))
            session_string = f"{session_string} [BIDDING WAR END] {standings or 'no players'}"
        elif entry_type == "timeline_end":
            standings = ", ".join(f"{row.get('name')} {row.get('score')}" for row in entry.get("standings", []))
            session_string = f"{session_string} [TIMELINE END] {standings or 'no players'}"
        elif entry_type == "bonus_question":
            q_type = entry.get("q_type", "").upper().replace("_", " ")
            correct = entry.get("correct")
            bonus_answers = entry.get("answers", [])
            if correct is not None:
                if isinstance(correct, list):
                    correct_str = f" | Correct: {', '.join(str(c) for c in correct)}"
                else:
                    correct_str = f" | Correct: {correct}"
            else:
                correct_str = ""
            parts = []
            for a in bonus_answers:
                a_name = a.get("name", "?")
                a_ans = a.get("answer", "?")
                a_pts = a.get("pts", 0)
                if a_pts:
                    n = int(a_pts) if a_pts == int(a_pts) else a_pts
                    parts.append(f"{a_name}: {a_ans!r} (+{n})")
                else:
                    parts.append(f"{a_name}: {a_ans!r}")
            answers_str = ", ".join(parts) if parts else "(no answers)"
            session_string = f"{session_string} [BONUS? {q_type}]{correct_str} | {answers_str}"
        else:
            if lightning_mode:
                lightning_round_num += 1
                session_string = (
                    f"{session_string} [LIGHTNING ROUND #{lightning_round_num}"
                    f"({lightning_mode.upper()})] -"
                )
            else:
                lightning_round_num = 0

            title = entry.get("title", "")
            slug = entry.get("slug", "")

            theme_data = metadata_fetch.get_metadata(filename)
            song_and_artist = ""

            if theme_data and slug:
                theme_data["slug"] = slug
                song_and_artist = information_popup.get_song_string(theme_data)

            session_string = f"{session_string} {title} - {utils.format_slug(slug)}"
            if song_and_artist:
                session_string = f"{session_string} ({song_and_artist})"

        if not title and filename:
            session_string = f"{session_string} {filename}"

        text_lines.append(session_string)

    return text_lines


# ---------------------------------------------------------------------------
# Unique themes / counts
# ---------------------------------------------------------------------------
def get_unique_themes_played():
    """Get list of unique filenames played this session (non-lightning)."""
    return get_unique_themes_from_entries(session_data)


def get_themes_played_count():
    """Get count of unique themes played this session."""
    return len(get_unique_themes_played())


def get_current_session_lightning_tracks():
    """Get set of filenames played in lightning mode during the current session."""
    lightning_tracks = set()
    for entry in session_data:
        if entry.get("lightning_mode") and entry.get("filename"):
            lightning_tracks.add(entry.get("filename"))
    return lightning_tracks


# ---------------------------------------------------------------------------
# Session lifecycle
# ---------------------------------------------------------------------------
def _refresh_session_player_names():
    web_server.refresh_player_names()
    if scoreboard_control.AVAILABLE:
        scoreboard_control.send_command("[REFRESH_PLAYER_NAMES]")


def create_new_session():
    """Initialize a new session log (called once at startup)."""
    global session_start_time
    if not load_recent_session():
        session_start_time = datetime.now().strftime('%Y-%m-%d_%H-%M')
        try:
            _sc_path = os.path.join('scoreboard_data', 'score_changes.json')
            if os.path.exists(_sc_path):
                open(_sc_path, "w").close()
        except Exception:
            log_exception("create_new_session: failed to clear score_changes.json")
    _refresh_session_player_names()


def load_recent_session():
    """Load current_session.json if it was modified within the last 3 hours."""
    global session_data, session_start_time

    sessions_folder = "sessions"
    if not os.path.exists(sessions_folder):
        return False

    json_path = os.path.join(sessions_folder, "current_session.json")
    if not os.path.exists(json_path):
        return False

    try:
        file_mod_time = datetime.fromtimestamp(os.path.getmtime(json_path))
        time_diff = (datetime.now() - file_mod_time).total_seconds() / 60  # minutes

        if time_diff <= 180:
            with open(json_path, 'r', encoding='utf-8') as f:
                session_data = json.load(f)

            if session_data:
                first_timestamp = session_data[0].get("timestamp", "")
                if first_timestamp:
                    session_start_time = utils.parse_timestamp_flexible(first_timestamp).strftime('%Y-%m-%d_%H-%M')
                else:
                    session_start_time = datetime.now().strftime('%Y-%m-%d_%H-%M')
            else:
                session_start_time = datetime.now().strftime('%Y-%m-%d_%H-%M')

            transport.update_playlist_name()
            return True

    except (ValueError, json.JSONDecodeError, KeyError):
        return False

    return False


def add_session_history(currently_playing, light_mode, playlist, system_playlists, is_fixed_lightning=False):
    """Add currently-playing entry to session log and auto-save."""
    global session_start_time

    data = currently_playing.get("data")
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    if len(session_data) == 0:
        session_start_time = datetime.now().strftime('%Y-%m-%d_%H-%M')

    session_entry = {
        "timestamp": timestamp,
        "type": currently_playing.get("type", "theme"),
        "filename": currently_playing.get("filename", ""),
        "lightning_mode": light_mode if light_mode else None,
    }
    if is_fixed_lightning:
        session_entry["fixed_playlist"] = True

    if data:
        session_entry.update({
            "id": data.get("mal"),
            "title": metadata_display.get_display_title(data),
            "slug": data.get("slug"),
        })

        if currently_playing.get("type") == "youtube":
            session_entry["url"] = data.get("url")
            session_entry["title"] = youtube_ui.get_youtube_display_title(data)
            session_entry["name"] = data.get("name")

    session_data.append(session_entry)

    if len(session_data) % 100 == 0 and playlist.get("name") not in system_playlists:
        save_session_history(create_text_file=True)
    else:
        save_session_history(create_text_file=False)


def save_session_history(create_text_file=True, silent=True):
    """Persist session_data to JSON (always) and optionally to .txt."""
    if not session_data or not session_start_time:
        return

    scoreboard_control.add_score_changes_to_session(session_data)

    def get_sort_key(entry):
        timestamp_val = entry.get("timestamp", "00:00:00")
        try:
            if isinstance(timestamp_val, (int, float)):
                return float(timestamp_val)
            if isinstance(timestamp_val, str):
                if len(timestamp_val) > 8:
                    dt = datetime.strptime(timestamp_val, "%Y-%m-%d %H:%M:%S")
                    return dt.timestamp()
                else:
                    time_part = datetime.strptime(timestamp_val, "%H:%M:%S").time()
                    dt = datetime.combine(datetime.now().date(), time_part)
                    return dt.timestamp()
            return 0
        except (ValueError, OverflowError, TypeError):
            return 0

    session_data.sort(key=get_sort_key)

    os.makedirs("sessions", exist_ok=True)

    json_filename = "sessions/current_session.json"
    with open(json_filename, "w", encoding="utf-8") as f:
        json.dump(session_data, f, indent=2, ensure_ascii=False)

    if create_text_file:
        txt_filename = f"sessions/guess_the_anime_{session_start_time}.txt"
        text_lines = generate_text_from_session_data()
        with open(txt_filename, "w", encoding="utf-8") as f:
            for line in text_lines:
                f.write(line + "\n")
        if not silent:
            print(f"Session log saved to: {txt_filename}")


def reset_session_history(confirm=True):
    """Clear the current session, optionally asking for confirmation."""
    global session_data, session_start_time
    global _last_web_revealed_theme_entry, _last_web_session_lines

    if confirm and session_data:
        count = get_themes_played_count()
        confirmed = messagebox.askyesno(
            "Reset Session History",
            f"Reset the session history for {count} theme{'s' if count != 1 else ''}?\n\nThis cannot be undone.",
        )
        if not confirmed:
            return

    session_data = []
    session_start_time = datetime.now().strftime('%Y-%m-%d_%H-%M')
    _last_web_revealed_theme_entry = None
    _last_web_session_lines = ()
    web_server.push_session_history(
        [],
        filename=f"guess_the_anime_{session_start_time}.txt",
    )
    _refresh_session_player_names()

    json_path = os.path.join("sessions", "current_session.json")
    try:
        if os.path.exists(json_path):
            os.remove(json_path)
    except Exception:
        log_exception("reset_session_history: failed to delete current_session.json")

    _sc_path = os.path.join('scoreboard_data', 'score_changes.json')
    if os.path.exists(_sc_path):
        open(_sc_path, "w").close()

    transport.update_playlist_name()
