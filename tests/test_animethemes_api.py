"""Tests for the AnimeThemes GraphQL client and its translation to raw rows.

``fixtures/animethemes_graphql_page.json`` holds representative anime rows
recorded from the current endpoint, with shortened synopses.
"""

from __future__ import annotations

import base64
import json
import os

import pytest
import requests

from _app_scripts.theme import animethemes, animethemes_api

FIXTURE_PATH = os.path.join(
    os.path.dirname(__file__), "fixtures", "animethemes_graphql_page.json"
)


def _recorded_payload():
    with open(FIXTURE_PATH, encoding="utf-8") as fixture:
        return json.load(fixture)


def _recorded_rows():
    return _recorded_payload()["data"]["animeConnection"]["nodes"]


def _translated(slug):
    row = next(row for row in _recorded_rows() if row["slug"] == slug)
    return animethemes_api.translate_anime(row)


class _Response:
    def __init__(self, payload, status=200, headers=None):
        self._payload = payload
        self.status_code = status
        self.headers = headers or {}

    def json(self):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


class _Session:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.bodies = []

    def post(self, url, *, json, **_kwargs):
        assert url == "https://rs.animethemes.moe/graphql"
        self.bodies.append(json)
        return self.responses.pop(0)


def _stub_post(monkeypatch, *responses):
    """Route the client's default transport through a recording session."""
    session = _Session(*responses)
    monkeypatch.setattr(animethemes_api.requests, "post", session.post)
    return session


def _playlist_response(paths, total, name="Example Playlist", next_cursor=None):
    return _Response(
        {
            "data": {
                "playlist": {
                    "name": name,
                    "tracksCount": total,
                    "tracks": {
                        "pageInfo": {
                            "hasNextPage": next_cursor is not None,
                            "endCursor": next_cursor,
                        },
                        "nodes": [{"video": {"path": path}} for path in paths],
                    },
                }
            }
        }
    )


def _paths(start, stop):
    return [f"2024/Spring/Show{index}-OP1.webm" for index in range(start, stop)]


# ---------------------------------------------------------------------------
# Translation of recorded responses
# ---------------------------------------------------------------------------

def test_translated_row_uses_stored_field_names_and_spellings():
    anime = _translated("high_school_fleet_movie")

    assert anime["id"] == 1142
    assert anime["name"] == "High School Fleet Movie"
    assert anime["media_format"] == "Movie"
    assert anime["season"] == "Winter"
    assert anime["year"] == 2020
    assert anime["series"] == [{"name": "High School Fleet"}]
    assert anime["studios"] == [{"name": "A-1 Pictures"}]
    assert [image["facet"] for image in anime["images"]] == ["Large Cover", "Small Cover"]
    assert anime["resources"][0] == {
        "site": "MyAnimeList",
        "external_id": 37704,
        "link": anime["resources"][0]["link"],
    }


def test_translated_row_keeps_the_keys_the_app_links_anime_by():
    anime = _translated("high_school_fleet_movie")

    # The plain enum "MAL" would turn this into a placeholder ANIMETHEMES key.
    assert animethemes.anime_key(anime) == "37704"
    assert animethemes._resource_id(anime, "aniDB") == "14017"
    assert animethemes._resource_id(anime, "AniList") == "101499"


def test_translated_artists_drop_group_member_repeats():
    raw = next(
        row for row in _recorded_rows() if row["slug"] == "high_school_fleet_movie"
    )
    performances = raw["themes"][0]["song"]["staff"]
    assert [item["artist"]["name"]["main"] for item in performances] == ["TrySail"] * 3

    song = _translated("high_school_fleet_movie")["animethemes"][0]["song"]

    assert song["title"] == "Free Turn"
    assert [artist["name"] for artist in song["artists"]] == ["TrySail"]


def test_translated_artists_keep_every_credited_artist_in_order():
    song = _translated("heya_camp")["animethemes"][0]["song"]

    assert [artist["name"] for artist in song["artists"]] == ["Asaka", "Eri Sasaki"]


def test_translated_song_handles_missing_song_and_missing_artists():
    assert _translated("bikini_warriors")["animethemes"][0]["song"] is None
    uncredited = _translated("mobile_suit_gundam_wing_endless_waltz")["animethemes"][0]
    assert uncredited["song"] == {"title": "White Reflection", "artists": []}


def test_translated_videos_use_stored_overlap_and_source_spellings():
    theme = _translated("mobile_suit_gundam_wing_endless_waltz")["animethemes"][0]
    entries = theme["animethemeentries"]

    assert [entry["version"] for entry in entries] == [1, 2, 3]
    assert [entry["videos"][0]["overlap"] for entry in entries] == ["None", "Over", "Transition"]
    assert {entry["videos"][0]["source"] for entry in entries} == {"BD"}
    assert "overlapLocalized" not in entries[0]["videos"][0]
    assert "sourceLocalized" not in entries[0]["videos"][0]
    assert entries[1]["spoiler"] is True


# ---------------------------------------------------------------------------
# Catalog pages
# ---------------------------------------------------------------------------

def test_catalog_page_requests_stable_pages_of_playable_opening_and_ending_themes():
    session = _Session(_Response(_recorded_payload()))

    rows, cursor = animethemes_api.fetch_playable_anime_page("current", request_session=session)

    assert cursor == "recorded-next-cursor"
    assert [row["slug"] for row in rows] == [
        "high_school_fleet_movie",
        "mobile_suit_gundam_wing_endless_waltz",
        "bikini_warriors",
        "heya_camp",
    ]
    assert session.bodies[0]["variables"] == {"after": "current", "first": 100}
    query = session.bodies[0]["query"]
    assert "animeConnection(pagination: {first: $first, after: $after}, sort: [ID])" in query
    assert "resourcesV2 { id externalId link siteLocalized }" in query


def test_catalog_page_rejects_a_malformed_row():
    payload = _recorded_payload()
    del payload["data"]["animeConnection"]["nodes"][1]["title"]

    with pytest.raises(animethemes_api.AnimeThemesApiError, match="malformed"):
        animethemes_api.fetch_playable_anime_page(1, request_session=_Session(_Response(payload)))


def test_real_catalog_fetch_stops_after_the_last_recorded_page():
    last_page = _recorded_payload()
    last_page["data"]["animeConnection"]["pageInfo"]["hasNextPage"] = False
    session = _Session(_Response(_recorded_payload()), _Response(last_page))
    progress = []

    catalog = animethemes.fetch_catalog(
        request_session=session,
        progress_callback=lambda page, count: progress.append((page, count)),
    )

    assert len(catalog["anime"]) == 8
    assert progress == [(1, 4), (2, 8)]
    assert [body["variables"]["after"] for body in session.bodies] == [None, "recorded-next-cursor"]


# ---------------------------------------------------------------------------
# Failure handling
# ---------------------------------------------------------------------------

def test_errors_alongside_partial_data_are_never_usable():
    payload = _recorded_payload()
    payload["errors"] = [{"message": "Internal server error"}]

    with pytest.raises(animethemes_api.AnimeThemesApiError, match="Internal server error"):
        animethemes_api.fetch_playable_anime_page(1, request_session=_Session(_Response(payload)))


@pytest.mark.parametrize(
    "response",
    [
        _Response({}, status=503),
        _Response(ValueError("not json")),
        _Response(["not", "a", "dict"]),
        _Response({"unexpected": []}),
        _Response({"data": None}),
        _Response({"data": {"animeConnection": None}}),
    ],
)
def test_unusable_responses_raise_api_errors(response):
    with pytest.raises(animethemes_api.AnimeThemesApiError):
        animethemes_api.fetch_playable_anime_page(1, request_session=_Session(response))


def test_network_failure_raises_an_api_error():
    class BrokenSession:
        def post(self, *_args, **_kwargs):
            raise requests.ConnectionError("no route")

    with pytest.raises(animethemes_api.AnimeThemesApiError, match="no route"):
        animethemes_api.execute("query { x }", request_session=BrokenSession())


def test_rate_limit_waits_for_retry_after_then_continues():
    session = _Session(
        _Response({}, status=429, headers={"Retry-After": "9"}),
        _Response(_recorded_payload()),
    )
    sleeps = []

    rows, _has_more = animethemes_api.fetch_playable_anime_page(
        1, request_session=session, sleep_func=sleeps.append
    )

    assert len(rows) == 4
    assert sleeps == [9.0]


def test_rate_limit_gives_up_after_the_allowed_attempts():
    session = _Session(*[_Response({}, status=429) for _ in range(4)])
    sleeps = []

    with pytest.raises(animethemes_api.AnimeThemesApiError, match="429"):
        animethemes_api.fetch_playable_anime_page(
            1, request_session=session, sleep_func=sleeps.append
        )

    assert len(sleeps) == 3
    assert session.responses == []


# ---------------------------------------------------------------------------
# Single-anime lookups
# ---------------------------------------------------------------------------

def _search_response(*matches):
    videos = [
        {"basename": name, "entries": {"nodes": [{"theme": {"anime": owner}} for owner in owners]}}
        for name, owners in matches
    ]
    return _Response({"data": {"search": {"videos": {"data": videos, "pageInfo": {"hasNextPage": False}}}}})


def test_video_lookup_filters_fuzzy_results_and_looks_up_the_owner(monkeypatch):
    row = _recorded_rows()[0]
    owner = {"id": row["id"], "slug": row["slug"]}
    session = _stub_post(
        monkeypatch,
        _search_response(
            ("HighSchoolFleetMovieExtra-ED1.webm", [{"id": 1, "slug": "unrelated"}]),
            ("HighSchoolFleetMovie-ED1.webm", [owner]),
        ),
        _Response({"data": {"anime": row}}),
    )

    anime = animethemes_api.find_anime_by_video("HighSchoolFleetMovie-%")

    assert anime["slug"] == "high_school_fleet_movie"
    assert session.bodies[0]["variables"] == {"term": "HighSchoolFleetMovie", "first": 100, "page": 1}
    assert session.bodies[1]["variables"] == {"slug": "high_school_fleet_movie"}


def test_video_lookup_without_a_match_returns_none(monkeypatch):
    _stub_post(monkeypatch, _search_response())

    assert animethemes_api.find_anime_by_video("Missing-%") is None


def test_lookups_do_not_wait_out_a_rate_limit(monkeypatch):
    session = _stub_post(monkeypatch, _Response({}, status=429))

    with pytest.raises(animethemes_api.AnimeThemesApiError, match="429"):
        animethemes_api.find_anime_by_video("Example-%")

    assert len(session.bodies) == 1


def test_mal_lookup_sends_an_integer_id_and_returns_the_first_row(monkeypatch):
    rows = _recorded_rows()
    session = _stub_post(
        monkeypatch, _Response({"data": {"filterAnimeByExternalSite": rows}})
    )

    anime = animethemes_api.find_anime_by_mal_id(" 37704 ")

    assert anime["slug"] == "high_school_fleet_movie"
    assert session.bodies[0]["variables"] == {"ids": [37704]}


def test_mal_lookup_without_a_match_returns_none(monkeypatch):
    _stub_post(monkeypatch, _Response({"data": {"filterAnimeByExternalSite": []}}))

    assert animethemes_api.find_anime_by_mal_id("999999999") is None


@pytest.mark.parametrize("mal_id", ["ANIMETHEMES:5", "abc", "", None, "-1", "12.5", "²"])
def test_mal_lookup_skips_ids_the_api_would_reject(monkeypatch, mal_id):
    session = _stub_post(monkeypatch)

    assert animethemes_api.find_anime_by_mal_id(mal_id) is None
    assert session.bodies == []


# ---------------------------------------------------------------------------
# Playlists
# ---------------------------------------------------------------------------

def _pages_response(paths, total, first_page=0, positions=None, name="Example Playlist"):
    """One aliased-pages response; track i of ``paths`` lands on page i // 100."""
    pages = animethemes_api.PLAYLIST_PAGES_PER_REQUEST
    if positions is None:
        positions = range(first_page * 100 + 1, first_page * 100 + 1 + len(paths))
    playlist = {"name": name, "tracksCount": total}
    for page in range(first_page, first_page + pages):
        playlist[f"p{page}"] = {"nodes": []}
    for index, (position, path) in enumerate(zip(positions, paths)):
        playlist[f"p{first_page + index // 100}"]["nodes"].append(
            {"position": position, "video": {"path": path}}
        )
    return _Response({"data": {"playlist": playlist}})


def _decoded_cursor(cursor):
    return json.loads(base64.b64decode(cursor + "=" * (-len(cursor) % 4)))


def test_playlist_loads_every_page_in_one_request():
    session = _Session(_pages_response(_paths(0, 150), 150))

    playlist = animethemes_api.fetch_playlist("hash", request_session=session)

    assert playlist == {"name": "Example Playlist", "paths": _paths(0, 150)}
    assert len(session.bodies) == 1
    assert session.bodies[0]["variables"] == {"id": "hash"}
    query = session.bodies[0]["query"]
    assert "sort: [POSITION]" in query
    assert f"p0: tracks(sort: [POSITION], pagination: {{first: 100}})" in query
    assert f'p1: tracks(sort: [POSITION], pagination: {{first: 100, after: "{animethemes_api._track_cursor(100)}"}})' in query


def test_track_cursor_matches_the_api_format():
    cursor = animethemes_api._track_cursor(1600)

    assert "=" not in cursor
    assert _decoded_cursor(cursor) == {
        "values": [{"BigInteger": 1600}, {"UnsignedInteger": 2**64 - 1}]
    }


def test_large_playlist_spreads_its_pages_over_several_requests(monkeypatch):
    monkeypatch.setattr(animethemes_api, "PLAYLIST_PAGES_PER_REQUEST", 2)
    session = _Session(
        _pages_response(_paths(0, 200), 450, first_page=0),
        _pages_response(_paths(200, 400), 450, first_page=2),
        _pages_response(_paths(400, 450), 450, first_page=4),
    )

    playlist = animethemes_api.fetch_playlist("hash", request_session=session)

    assert playlist["paths"] == _paths(0, 450)
    assert len(session.bodies) == 3
    assert "p2: " in session.bodies[1]["query"] and "p1: " not in session.bodies[1]["query"]


def test_playlist_with_gaps_in_its_positions_falls_back_to_the_cursor_walk():
    gapped = list(range(1, 100)) + list(range(101, 152))
    session = _Session(
        _pages_response(_paths(0, 150), 150, positions=gapped),
        _playlist_response(_paths(0, 100), 150, next_cursor="c1"),
        _playlist_response(_paths(100, 150), 150),
    )

    playlist = animethemes_api.fetch_playlist("hash", request_session=session)

    assert playlist["paths"] == _paths(0, 150)
    assert [body["variables"] for body in session.bodies[1:]] == [
        {"id": "hash", "after": None, "first": 100},
        {"id": "hash", "after": "c1", "first": 100},
    ]


def test_playlist_that_changes_between_requests_falls_back_to_the_cursor_walk(monkeypatch):
    monkeypatch.setattr(animethemes_api, "PLAYLIST_PAGES_PER_REQUEST", 1)
    session = _Session(
        _pages_response(_paths(0, 100), 150, first_page=0),
        _pages_response(_paths(100, 151), 151, first_page=1),
        _playlist_response(_paths(0, 151), 151),
    )

    assert animethemes_api.fetch_playlist("hash", request_session=session)["paths"] == _paths(0, 151)


def test_query_error_on_the_quick_path_falls_back_to_the_cursor_walk():
    session = _Session(
        _Response({"errors": [{"message": "Invalid cursor"}]}),
        _playlist_response(_paths(0, 30), 30),
    )

    assert animethemes_api.fetch_playlist("hash", request_session=session)["paths"] == _paths(0, 30)


def test_playlist_pauses_when_the_rate_limit_is_nearly_spent(monkeypatch):
    monkeypatch.setattr(animethemes_api, "PLAYLIST_PAGES_PER_REQUEST", 1)
    low = _pages_response(_paths(0, 100), 150, first_page=0)
    low.headers = {"X-RateLimit-Remaining": "3"}
    plenty = _pages_response(_paths(100, 150), 150, first_page=1)
    plenty.headers = {"X-RateLimit-Remaining": "50"}
    session = _Session(low, plenty)
    slept = []

    playlist = animethemes_api.fetch_playlist(
        "hash", request_session=session, sleep_func=slept.append
    )

    assert playlist["paths"] == _paths(0, 150)
    assert slept == [animethemes_api.RATE_LIMIT_PAUSE]


def test_playlist_retries_the_server_error_sent_for_a_spent_rate_limit():
    session = _Session(
        _Response({}, status=500),
        _pages_response(_paths(0, 150), 150),
    )
    slept = []

    playlist = animethemes_api.fetch_playlist(
        "hash", request_session=session, sleep_func=slept.append
    )

    assert playlist["paths"] == _paths(0, 150)
    assert slept == [animethemes_api.SERVER_ERROR_WAIT]
    assert session.bodies[0] == session.bodies[1]


def test_playlist_cursor_that_does_not_advance_raises():
    session = _Session(
        _Response({"errors": [{"message": "Invalid cursor"}]}),
        _playlist_response(_paths(0, 100), 300, next_cursor="c1"),
        _playlist_response(_paths(100, 200), 300, next_cursor="c1"),
    )

    with pytest.raises(animethemes_api.AnimeThemesApiError, match="cursor"):
        animethemes_api.fetch_playlist("hash", request_session=session)


def test_empty_playlist_is_returned_as_empty():
    session = _Session(_pages_response([], 0))

    assert animethemes_api.fetch_playlist("hash", request_session=session) == {
        "name": "Example Playlist",
        "paths": [],
    }
    assert len(session.bodies) == 1


def test_unknown_playlist_returns_none():
    session = _Session(_Response({"data": None, "errors": [{"message": "Not Found", "path": ["playlist"]}]}))

    assert animethemes_api.fetch_playlist("missing", request_session=session) is None


def test_playlist_short_of_its_track_count_raises():
    session = _Session(
        _pages_response(_paths(0, 100), 150),
        _playlist_response(_paths(0, 100), 150),
    )

    with pytest.raises(animethemes_api.AnimeThemesApiError, match="100 of 150"):
        animethemes_api.fetch_playlist("hash", request_session=session)


@pytest.mark.parametrize(
    "response",
    [
        _Response({}, status=503),
        _Response({"errors": [{"message": "Internal server error"}]}),
        _Response({"data": {"playlist": {"name": "x", "tracksCount": 150, "p0": [{}]}}}),
        _Response({"data": {"playlist": {"name": "x", "tracksCount": 150, "p0": {"nodes": [{}]}}}}),
    ],
)
def test_playlist_failure_raises_instead_of_returning_a_partial_list(response):
    # A query error falls back to the cursor walk, which gets the same answer.
    session = _Session(response, response)

    with pytest.raises(animethemes_api.AnimeThemesApiError):
        animethemes_api.fetch_playlist("hash", request_session=session)
