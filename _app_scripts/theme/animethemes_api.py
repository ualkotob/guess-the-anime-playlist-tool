"""AnimeThemes GraphQL client.

Every AnimeThemes API request goes through this module.  Responses are
translated back to the raw row shape retained in ``animethemes_metadata``, so
saved catalogs, metadata packages, and the projection in ``animethemes.py`` do
not depend on the API's own field names.
"""

from __future__ import annotations

import base64
import json
import os
import time

import requests

from core.app_meta import APP_VERSION


GRAPHQL_URL = "https://rs.animethemes.moe/graphql"
PAGE_SIZE = 100
REQUEST_TIMEOUT = 30
RATE_LIMIT_ATTEMPTS = 4
# The API allows 90 requests a minute per address and reports the remainder
# in ``X-RateLimit-Remaining``.  Once that runs out it answers HTTP 500 with
# no ``Retry-After`` (seen 2026-12-26), not 429, so paged fetches slow down
# before running out and treat a 500 as a reason to wait and retry.
RATE_LIMIT_RESERVE = 10
RATE_LIMIT_PAUSE = 20
SERVER_ERROR_WAIT = 30

_MALFORMED_ERRORS = (AttributeError, IndexError, KeyError, TypeError)

# - The ``*Localized`` fields hold the spellings saved catalogs and the app
#   compare against, such as "MyAnimeList" and "None".  The plain enums hold
#   "MAL" and "NONE", which would silently re-key anime and misread overlaps.
_ANIME_FRAGMENT = """
fragment AnimeRow on Anime {
  id slug year synopsis
  title { romaji }
  formatLocalized seasonLocalized
  series { nodes { title { romaji } } }
  studios { nodes { name } }
  imagesV2 { id facetLocalized link }
  resourcesV2 { id externalId link siteLocalized }
  themes {
    id slug type sequence
    song { title { romaji } staff { role artist { id name { main } } } }
    entries {
      id version episodes nsfw spoiler
      videos {
        nodes { id basename path lyrics nc overlapLocalized resolution size sourceLocalized subbed uncen tags }
      }
    }
  }
}
"""

_CATALOG_QUERY = _ANIME_FRAGMENT + """
query ($after: String, $first: Int!) {
  animeConnection(pagination: {first: $first, after: $after}, sort: [ID]) {
    pageInfo { hasNextPage endCursor }
    nodes { ...AnimeRow }
  }
}
"""

_VIDEO_SEARCH_QUERY = """
query ($term: String!, $page: Int!, $first: Int!) {
  search(search: $term, first: $first, page: $page) {
    videos {
      pageInfo { hasNextPage }
      data { basename entries { nodes { theme { anime { id slug } } } } }
    }
  }
}
"""

_ANIME_SLUG_QUERY = _ANIME_FRAGMENT + """
query ($slug: String!) {
  anime(slug: $slug) { ...AnimeRow }
}
"""

_MAL_LOOKUP_QUERY = _ANIME_FRAGMENT + """
query ($ids: [Int!]) {
  filterAnimeByExternalSite(site: MAL, id: $ids) { ...AnimeRow }
}
"""

# ``tracks`` is a paginated connection: without ``pagination`` it returns
# only the first 15 tracks, and ``first`` is capped at 100.
_PLAYLIST_QUERY = """
query ($id: String!, $after: String, $first: Int!) {
  playlist(id: $id) {
    name
    tracksCount
    tracks(sort: [POSITION], pagination: {first: $first, after: $after}) {
      pageInfo { hasNextPage endCursor }
      nodes { video { path } }
    }
  }
}
"""


# The fast path asks for many pages of one playlist in a single request, as
# aliased ``tracks`` fields.  Each alias starts after a cursor built from a
# track position: the API's cursors are unpadded base64 of the last row's sort
# values, ``{"values":[{"BigInteger":position},{"UnsignedInteger":track id}]}``,
# and the largest id makes the page start right after that position.  This is
# undocumented, so the result is checked to hold positions 1..tracksCount in
# order, and the cursor walk above is the fallback.  An aliased request costs
# one request of the rate limit.
PLAYLIST_PAGES_PER_REQUEST = 50
_LAST_TRACK_ID = 2**64 - 1


def _track_cursor(position):
    values = {"values": [{"BigInteger": position}, {"UnsignedInteger": _LAST_TRACK_ID}]}
    raw = json.dumps(values, separators=(",", ":")).encode()
    return base64.b64encode(raw).decode().rstrip("=")


def _playlist_pages_query(first_page, page_count):
    aliases = []
    for page in range(first_page, first_page + page_count):
        after = f', after: "{_track_cursor(page * PAGE_SIZE)}"' if page else ""
        aliases.append(
            f"p{page}: tracks(sort: [POSITION], pagination: {{first: {PAGE_SIZE}{after}}}) "
            "{ nodes { position video { path } } }"
        )
    return (
        "query ($id: String!) {\n  playlist(id: $id) {\n    name\n    tracksCount\n    "
        + "\n    ".join(aliases)
        + "\n  }\n}"
    )


class AnimeThemesApiError(ValueError):
    """An AnimeThemes request failed or returned an unusable response."""


class AnimeThemesQueryError(AnimeThemesApiError):
    """AnimeThemes answered, but reported an error in the query's result."""


class _PositionPagesUnusable(Exception):
    """The fast playlist path got a result it cannot vouch for."""


def _retry_after_seconds(response) -> float:
    try:
        return max(0.0, float(response.headers.get("Retry-After", 1)))
    except (AttributeError, TypeError, ValueError):
        return 1.0


def _remaining_requests(response):
    try:
        return int(response.headers.get("X-RateLimit-Remaining"))
    except (AttributeError, TypeError, ValueError):
        return None


def execute(
    query,
    variables=None,
    *,
    timeout=REQUEST_TIMEOUT,
    attempts=1,
    request_session=requests,
    sleep_func=time.sleep,
    nullable_field=None,
    pace=False,
) -> dict:
    """Return a query's ``data``, raising on any HTTP or GraphQL failure.

    GraphQL reports failures with HTTP 200 and can pair them with partial
    data. The server reports a missing nullable resource as a field error.

    With ``attempts`` above 1, HTTP 429 and 500 are retried after a wait.
    With ``pace``, a nearly spent rate limit pauses before returning, so the
    caller's next page does not run it out.
    """
    for attempt in range(attempts):
        try:
            response = request_session.post(
                GRAPHQL_URL,
                json={"query": query, "variables": variables or {}},
                headers={
                    "User-Agent": (
                        f"GuessTheAnime/{APP_VERSION} "
                        "(https://github.com/ualkotob/guess-the-anime-playlist-tool)"
                    )
                },
                timeout=timeout,
            )
        except requests.RequestException as exc:
            raise AnimeThemesApiError(f"AnimeThemes request failed: {exc}") from exc
        if response.status_code not in (429, 500) or attempt == attempts - 1:
            break
        if response.status_code == 429:
            sleep_func(_retry_after_seconds(response))
        else:
            print(f"AnimeThemes returned HTTP 500; retrying in {SERVER_ERROR_WAIT} s.")
            sleep_func(SERVER_ERROR_WAIT)

    if response.status_code != 200:
        raise AnimeThemesApiError(f"AnimeThemes returned HTTP {response.status_code}.")
    if pace:
        remaining = _remaining_requests(response)
        if remaining is not None and remaining < RATE_LIMIT_RESERVE:
            print(
                f"AnimeThemes rate limit nearly reached ({remaining} left); "
                f"pausing {RATE_LIMIT_PAUSE} s."
            )
            sleep_func(RATE_LIMIT_PAUSE)
    try:
        payload = response.json()
    except ValueError as exc:
        raise AnimeThemesApiError("AnimeThemes returned an unreadable response.") from exc
    if not isinstance(payload, dict):
        raise AnimeThemesApiError("AnimeThemes returned an unexpected response.")
    errors = payload.get("errors")
    data = payload.get("data")
    if errors:
        first = errors[0] if isinstance(errors, list) else errors
        if (
            nullable_field and (data is None or data == {nullable_field: None})
            and isinstance(errors, list) and len(errors) == 1
            and isinstance(first, dict) and first.get("message") == "Not Found"
            and first.get("path") == [nullable_field]
        ):
            return {nullable_field: None}
        message = first.get("message") if isinstance(first, dict) else first
        raise AnimeThemesQueryError(f"AnimeThemes reported an error: {message}")
    if not isinstance(data, dict):
        raise AnimeThemesApiError("AnimeThemes returned an unexpected response.")
    return data


def _translate_song(song):
    if not song:
        return None
    artists = {}
    # The API returns one performance per group member, so a group's artist
    # repeats once for each member.
    for credit in song["staff"]:
        if credit["role"] != "Performance":
            continue
        artist = credit["artist"]
        artists.setdefault(
            artist["id"],
            {"id": artist["id"], "name": artist["name"]["main"]},
        )
    return {"title": song["title"]["romaji"], "artists": list(artists.values())}


def _translate_video(video):
    row = dict(video)
    row["overlap"] = row.pop("overlapLocalized")
    row["source"] = row.pop("sourceLocalized")
    return row


def _translate_entry(entry):
    return {
        "id": entry["id"],
        "version": entry["version"],
        "episodes": entry["episodes"],
        "nsfw": entry["nsfw"],
        "spoiler": entry["spoiler"],
        "videos": [_translate_video(video) for video in entry["videos"]["nodes"]],
    }


def _translate_theme(theme):
    return {
        "id": theme["id"],
        "slug": theme["slug"],
        "type": theme["type"],
        "sequence": theme["sequence"],
        "song": _translate_song(theme["song"]),
        "animethemeentries": [
            _translate_entry(entry) for entry in theme["entries"]
        ],
    }


def translate_anime(anime) -> dict:
    """Translate one GraphQL ``Anime`` to the retained raw row shape."""
    return {
        "id": anime["id"],
        "name": anime["title"]["romaji"],
        "slug": anime["slug"],
        "year": anime["year"],
        "season": anime["seasonLocalized"],
        "media_format": anime["formatLocalized"],
        "synopsis": anime["synopsis"],
        "series": [{"name": series["title"]["romaji"]} for series in anime["series"]["nodes"]],
        "studios": anime["studios"]["nodes"],
        "images": [
            {"facet": image["facetLocalized"], "link": image["link"]}
            for image in sorted(anime["imagesV2"], key=lambda item: item["id"])
        ],
        "resources": [
            {
                "site": resource["siteLocalized"],
                "external_id": resource["externalId"],
                "link": resource["link"],
            }
            for resource in sorted(anime["resourcesV2"], key=lambda item: item["id"])
        ],
        # Insert songs share a slug, whereas the app keys songs by slug.
        "animethemes": [_translate_theme(theme) for theme in anime["themes"] if theme["type"] in ("OP", "ED")],
    }


def _translate_rows(rows) -> list[dict]:
    try:
        return [translate_anime(anime) for anime in rows]
    except _MALFORMED_ERRORS as exc:
        raise AnimeThemesApiError("AnimeThemes returned a malformed anime record.") from exc


def fetch_playable_anime_page(
    after,
    *,
    timeout=REQUEST_TIMEOUT,
    request_session=requests,
    sleep_func=time.sleep,
) -> tuple[list[dict], str | None]:
    """Return one page's playable anime and the cursor for the next page."""
    data = execute(
        _CATALOG_QUERY,
        {"after": after, "first": PAGE_SIZE},
        timeout=timeout,
        attempts=RATE_LIMIT_ATTEMPTS,
        request_session=request_session,
        sleep_func=sleep_func,
        pace=True,
    )
    try:
        connection = data["animeConnection"]
        rows = connection["nodes"]
        info = connection["pageInfo"]
        cursor = info["endCursor"] if info["hasNextPage"] else None
        if info["hasNextPage"] and (not cursor or cursor == after):
            raise AnimeThemesApiError("AnimeThemes returned an unusable catalog cursor.")
    except _MALFORMED_ERRORS as exc:
        raise AnimeThemesApiError("AnimeThemes returned an unexpected catalog response.") from exc
    playable = [
        anime for anime in _translate_rows(rows)
        if any(entry["videos"] for theme in anime["animethemes"] for entry in theme["animethemeentries"])
    ]
    return playable, cursor


def find_anime_by_video(pattern, *, anime_id=None) -> dict | None:
    """Find the lowest-ID anime owning a video matching the basename or prefix."""
    is_prefix = pattern.endswith("-%")
    term = pattern[:-2] if is_prefix else os.path.splitext(pattern)[0]
    if not term:
        return None
    lookup = pattern[:-1].casefold() if is_prefix else pattern.casefold()
    owners = {}
    page = 1
    while True:
        data = execute(_VIDEO_SEARCH_QUERY, {"term": term, "page": page, "first": PAGE_SIZE})
        try:
            videos = data["search"]["videos"]
            for video in videos["data"]:
                basename = video["basename"].casefold()
                if not (basename.startswith(lookup) if is_prefix else basename == lookup):
                    continue
                for entry in video["entries"]["nodes"]:
                    anime = entry["theme"]["anime"]
                    owners[anime["id"]] = anime["slug"]
            if not videos["pageInfo"]["hasNextPage"]:
                break
            if not videos["data"]:
                raise AnimeThemesApiError("AnimeThemes returned an empty video search page.")
        except _MALFORMED_ERRORS as exc:
            raise AnimeThemesApiError("AnimeThemes returned malformed video search results.") from exc
        page += 1
    if anime_id is None and owners:
        anime_id = min(owners)
    slug = owners.get(anime_id)
    if not slug:
        return None
    data = execute(_ANIME_SLUG_QUERY, {"slug": slug}, nullable_field="anime")
    anime = data.get("anime")
    return _translate_rows([anime])[0] if anime is not None else None


def find_anime_by_mal_id(mal_id) -> dict | None:
    """Return the first anime linked to a MyAnimeList ID."""
    # ``[ID]`` filenames supply free text, which the API rejects with an error
    # rather than matching nothing.
    text = str(mal_id).strip()
    if not (text.isascii() and text.isdigit()):
        return None
    data = execute(_MAL_LOOKUP_QUERY, {"ids": [int(text)]})
    rows = data.get("filterAnimeByExternalSite")
    if rows is not None and not isinstance(rows, list):
        raise AnimeThemesApiError("AnimeThemes returned an unexpected lookup response.")
    return _translate_rows(rows[:1])[0] if rows else None


def fetch_playlist(
    hashid,
    *,
    request_session=requests,
    sleep_func=time.sleep,
) -> dict | None:
    """Return a playlist's name and every track's video path, or None if unknown.

    Auto-update replaces a saved playlist with this result, so anything short
    of the complete track list raises instead of being returned.
    """
    try:
        return _fetch_playlist_by_position(hashid, request_session, sleep_func)
    except (_PositionPagesUnusable, AnimeThemesQueryError) as exc:
        print(f"AnimeThemes quick playlist load failed ({exc}); loading page by page.")
    return _fetch_playlist_by_cursor(hashid, request_session, sleep_func)


def _fetch_playlist_by_position(hashid, request_session, sleep_func):
    name = expected = None
    tracks = []
    first_page = 0
    while True:
        data = execute(
            _playlist_pages_query(first_page, PLAYLIST_PAGES_PER_REQUEST),
            {"id": hashid},
            attempts=RATE_LIMIT_ATTEMPTS,
            request_session=request_session,
            sleep_func=sleep_func,
            nullable_field="playlist",
            pace=True,
        )
        try:
            playlist = data["playlist"]
            if playlist is None:
                if not first_page:
                    return None
                raise _PositionPagesUnusable("the playlist disappeared while loading")
            if not first_page:
                name, expected = playlist["name"], playlist["tracksCount"]
            elif playlist["tracksCount"] != expected:
                raise _PositionPagesUnusable("the playlist changed while loading")
            for page in range(first_page, first_page + PLAYLIST_PAGES_PER_REQUEST):
                tracks.extend(
                    (track["position"], track["video"]["path"])
                    for track in playlist[f"p{page}"]["nodes"]
                )
            first_page += PLAYLIST_PAGES_PER_REQUEST
            done = first_page * PAGE_SIZE >= expected
            complete = [position for position, _path in tracks] == list(range(1, expected + 1))
        except _MALFORMED_ERRORS as exc:
            raise AnimeThemesApiError("AnimeThemes returned a malformed playlist.") from exc
        if done:
            break
    if not complete:
        raise _PositionPagesUnusable("track positions do not run 1 to the track count")
    return {"name": name, "paths": [path for _position, path in tracks]}


def _fetch_playlist_by_cursor(hashid, request_session, sleep_func):
    name = expected = None
    paths = []
    after = None
    while True:
        data = execute(
            _PLAYLIST_QUERY,
            {"id": hashid, "after": after, "first": PAGE_SIZE},
            attempts=RATE_LIMIT_ATTEMPTS,
            request_session=request_session,
            sleep_func=sleep_func,
            nullable_field="playlist",
            pace=True,
        )
        try:
            playlist = data["playlist"]
            if playlist is None:
                if after is None:
                    return None
                raise AnimeThemesApiError("AnimeThemes playlist disappeared while loading.")
            if after is None:
                name, expected = playlist["name"], playlist["tracksCount"]
            tracks = playlist["tracks"]
            paths.extend(track["video"]["path"] for track in tracks["nodes"])
            info = tracks["pageInfo"]
            if not info["hasNextPage"]:
                break
            cursor = info["endCursor"]
        except _MALFORMED_ERRORS as exc:
            raise AnimeThemesApiError("AnimeThemes returned a malformed playlist.") from exc
        if not cursor or cursor == after:
            raise AnimeThemesApiError("AnimeThemes returned an unusable playlist cursor.")
        after = cursor
    if len(paths) != expected:
        raise AnimeThemesApiError(
            f"AnimeThemes returned {len(paths)} of {expected} playlist tracks."
        )
    return {"name": name, "paths": paths}
