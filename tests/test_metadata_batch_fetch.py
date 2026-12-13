"""Bulk metadata refreshes: AniList and Tenrai asked for many anime per request, and AniList's genres kept."""

import pytest

from core.game_state import state
from _app_scripts.file.metadata import metadata_fetch


class _Response:
    def __init__(self, body=None, status_code=200, headers=None):
        self.body = body or {}
        self.status_code = status_code
        self.headers = headers or {}
        self.text = str(self.body)

    def json(self):
        return self.body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


def _media(anilist_id, **extra):
    media = {
        "id": anilist_id,
        "idMal": anilist_id + 1000,
        "title": {"romaji": f"Anime {anilist_id}", "english": None},
        "format": "TV",
        "meanScore": 80,
        "popularity": 5000,
        "genres": ["Action", "Mecha"],
        "rankings": [{"rank": 12, "type": "POPULAR", "allTime": False, "year": 2020, "season": None}],
        "tags": [{"name": "Robots", "category": "Cast-Traits", "rank": 70, "isMediaSpoiler": False},
                 {"name": "Space", "category": "Setting-Universe", "rank": 90, "isMediaSpoiler": False}],
        "externalLinks": [{"site": "AniDB", "url": "https://anidb.net/anime/4321"}],
        "characters": {"edges": [{
            "role": "MAIN",
            "node": {"name": {"full": "Hero"}, "gender": "Male", "age": "17", "description": "",
                     "image": {"large": "https://img/hero.png", "medium": None}},
            "voiceActors": [{"name": {"full": "Voice Actor"}}],
        }]},
    }
    media.update(extra)
    return media


@pytest.fixture
def no_waiting(monkeypatch):
    sleeps = []
    monkeypatch.setattr(metadata_fetch.time, "sleep", sleeps.append)
    monkeypatch.setattr(metadata_fetch, "_TENRAI_MIN_REQUEST_INTERVAL", 0)
    return sleeps


def test_the_anilist_batch_asks_for_a_page_of_ids_and_keeps_genres(monkeypatch, no_waiting):
    sent = []

    def post(url, json, timeout):
        sent.append(json)
        return _Response({"data": {"Page": {"media": [_media(1), _media(2, genres=None)]}}})

    monkeypatch.setattr(metadata_fetch.requests, "post", post)

    fetched = metadata_fetch.fetch_anilist_metadata_batch(["1", "2", "3"])

    assert sent[0]["variables"] == {"ids": [1, 2, 3], "perPage": 3}
    assert "id_in: $ids" in sent[0]["query"] and "genres" in sent[0]["query"]
    assert set(fetched) == {"1", "2"}       # AniList didn't return 3
    first = fetched["1"]
    assert first["genres"] == ["Action", "Mecha"]
    assert fetched["2"]["genres"] == []
    assert first["mal_id"] == 1001 and first["popularity_rank_year"] == 12 and first["anidb_id"] == "4321"
    assert [tag["name"] for tag in first["tags"]] == ["Space", "Robots"]
    assert first["characters"][0]["voice_actors"] == ["Voice Actor"]


def test_a_single_anilist_fetch_keeps_genres_too(monkeypatch):
    sent = []

    def post(url, json, **_kwargs):
        sent.append(json)
        return _Response({"data": {"Media": _media(7)}})

    monkeypatch.setattr(metadata_fetch.requests, "post", post)

    resolved, metadata = metadata_fetch.fetch_anilist_metadata(anilist_id="7")

    assert resolved == "7"
    assert metadata["genres"] == ["Action", "Mecha"]
    assert metadata_fetch.last_anilist_status == "success"
    assert "Media(id: $id, type: ANIME)" in sent[0]["query"]


def test_the_anilist_batch_waits_once_when_rate_limited(monkeypatch, no_waiting):
    answers = [_Response(status_code=429, headers={"Retry-After": "5"}),
               _Response({"data": {"Page": {"media": [_media(1)]}}})]
    monkeypatch.setattr(metadata_fetch.requests, "post", lambda *_a, **_k: answers.pop(0))

    assert set(metadata_fetch.fetch_anilist_metadata_batch([1])) == {"1"}
    assert no_waiting == [5]


def test_batches_refuse_more_ids_than_a_request_takes():
    with pytest.raises(ValueError):
        metadata_fetch.fetch_anilist_metadata_batch(range(1, metadata_fetch.ANILIST_BATCH_SIZE + 2))
    with pytest.raises(ValueError):
        metadata_fetch.fetch_tenrai_metadata_batch(range(1, metadata_fetch.TENRAI_BATCH_SIZE + 2))


def test_the_tenrai_batch_filters_the_anime_search_by_mal_ids(monkeypatch, no_waiting):
    sent = []

    def get(url, params, timeout):
        sent.append((url, params))
        return _Response({"data": [{"mal_id": 1, "title": "Cowboy Bebop"}, {"mal_id": 6, "title": "Trigun"}]})

    monkeypatch.setattr(metadata_fetch.requests, "get", get)

    fetched = metadata_fetch.fetch_tenrai_metadata_batch(["1", "6", "999"])

    assert sent == [("https://api.tenrai.org/v1/anime",
                     {"ids": "1,6,999", "limit": 100, "order_by": "mal_id", "sort": "asc"})]
    assert {mal_id: record["title"] for mal_id, record in fetched.items()} == {"1": "Cowboy Bebop", "6": "Trigun"}


def _tenrai_record(mal_id):
    return {"mal_id": int(mal_id), "title": f"Title {mal_id}", "title_english": None, "title_synonyms": [],
            "aired": {"string": "Apr 1, 2020"}, "score": 7.0, "rank": 1, "members": 100, "popularity": 1,
            "type": "TV", "source": "Manga", "episodes": 12, "studios": [{"name": "Studio"}],
            "genres": [{"name": "Action"}], "themes": [], "demographics": [], "synopsis": "",
            "images": {"jpg": {"large_image_url": "https://img/cover.jpg"}}, "trailer": {}}


def test_a_tenrai_refresh_goes_in_batches_and_fetches_left_out_anime_alone(monkeypatch, no_waiting):
    entries = [(str(mal_id), {"title": "old"}) for mal_id in range(1, 151)]
    batches, saves = [], []

    def batch(mal_ids):
        batches.append(list(mal_ids))
        return {mal_id: _tenrai_record(mal_id) for mal_id in mal_ids if mal_id != "42"}

    def single(mal_id):
        metadata_fetch.last_tenrai_status = "success"
        return _tenrai_record(mal_id)

    monkeypatch.setattr(metadata_fetch, "fetch_tenrai_metadata_batch", batch)
    monkeypatch.setattr(metadata_fetch, "fetch_tenrai_metadata", single)
    monkeypatch.setattr(metadata_fetch, "invalidate_metadata_cache", lambda: None)
    monkeypatch.setattr(metadata_fetch.metadata_io, "save_metadata", lambda: saves.append(1))

    assert metadata_fetch.refresh_tenrai_entries(entries) == (150, 0)

    assert [len(ids) for ids in batches] == [100, 50]
    assert all(data["title"] == f"Title {mal_id}" for mal_id, data in entries)
    assert len(saves) == 2      # once after the batches, once for the anime fetched alone


def test_an_anilist_refresh_goes_in_batches_and_counts_what_failed(monkeypatch, no_waiting):
    monkeypatch.setattr(state.metadata, "anilist_metadata", {})
    calls, saves = [], []

    def batch(anilist_ids):
        calls.append(list(anilist_ids))
        if len(calls) == 2:
            raise RuntimeError("AniList is down")
        return {anilist_id: {"title": anilist_id} for anilist_id in anilist_ids if anilist_id != "120"}

    monkeypatch.setattr(metadata_fetch, "fetch_anilist_metadata_batch", batch)
    monkeypatch.setattr(metadata_fetch.metadata_io, "save_metadata", lambda: saves.append(1))

    refreshed, failed = metadata_fetch.refresh_anilist_entries([str(i) for i in range(1, 121)], delay=2)

    assert [len(ids) for ids in calls] == [50, 50, 20]
    assert (refreshed, failed) == (69, 51)     # the failed batch's 50, and 120, which AniList didn't return
    assert len(state.metadata.anilist_metadata) == 69
    assert no_waiting == [2, 2]     # between requests, not after the last
    assert saves == [1]
