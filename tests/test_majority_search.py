import pytest

from core.game_state import state
from _app_scripts.queue_round.majority_search import Catalog, normalize


META = {
    "20": {"title": "Naruto", "eng_title": "Naruto", "type": "TV", "cover": "https://example.com/n.jpg",
           "series": ["Naruto"], "members": 2_900_000, "season": "Fall 2002", "genres": ["Action"]},
    "1735": {"title": "Naruto: Shippuuden", "eng_title": "Naruto Shippuden", "type": "TV",
             "cover": "https://example.com/s.jpg", "series": ["Naruto"], "members": 2_000_000},
    "16498": {"title": "Shingeki no Kyojin", "eng_title": "Attack on Titan", "type": "TV",
              "cover": "https://example.com/a.jpg", "series": ["Shingeki no Kyojin"], "members": 4_300_000,
              "synonyms": ["AoT", "SnK"]},
    "40750": {"title": "Kaifuku Jutsushi no Yarinaoshi", "eng_title": "Redo of Healer", "type": "TV",
              "cover": "https://example.com/r.jpg", "genres": ["Action", "Hentai"], "members": 500_000},
    "60543": {"title": "Dandadan 2nd Season", "eng_title": "Dan Da Dan Season 2", "type": "TV",
              "cover": "https://example.com/d.jpg", "series": ["Dandadan"], "members": 300_000},
    "52991": {"title": "Sousou no Frieren", "eng_title": "Frieren: Beyond Journey's End", "type": "TV",
              "cover": "https://example.com/f.jpg", "members": 1_200_000},
    "999": {"title": "Some Game", "type": "Game", "cover": "https://example.com/g.jpg"},
}
THEMES = {"20": {"themes": {"ED1": {"v1": {"Naruto-ED1.webm": {}}}, "OP1": {"v1": {"Naruto-OP1.webm": {}}}}}}


@pytest.fixture
def catalog(monkeypatch):
    monkeypatch.setattr(state.metadata, "anime_metadata", META)
    monkeypatch.setattr(state.metadata, "file_metadata", THEMES)
    catalog = Catalog()
    monkeypatch.setattr(catalog, "_anilist", lambda query: [])     # offline
    return catalog


def titles(results):
    return [anime.title for anime in results]


def test_titles_are_found_by_either_name_alternative_titles_initials_and_small_typos(catalog):
    assert titles(catalog.search("naruto")) == ["Naruto", "Naruto Shippuden"]
    assert titles(catalog.search("shingeki")) == ["Attack on Titan"]
    assert titles(catalog.search("SnK")) == ["Attack on Titan"]
    assert titles(catalog.search("aot")) == ["Attack on Titan"]
    assert titles(catalog.search("atack on titan")) == ["Attack on Titan"]
    assert titles(catalog.search("frieren")) == ["Frieren: Beyond Journey's End"]
    assert catalog.search("some game") == []            # games aren't anime
    assert normalize("  Frieren: Beyond — Journey’s End ") == "frieren beyond journey s end"


def test_specific_search_accepts_exact_titles_aliases_and_identifying_partial_titles(catalog, monkeypatch):
    monkeypatch.setattr(catalog, "_anilist", lambda _query: pytest.fail("specific search must remain local"))
    assert catalog.search_specific("s") == []
    assert catalog.search_specific("nar") == []
    assert titles(catalog.search_specific("naruto")) == ["Naruto", "Naruto Shippuden"]
    assert titles(catalog.search_specific("NARUT")) == ["Naruto", "Naruto Shippuden"]
    assert titles(catalog.search_specific("AoT")) == ["Attack on Titan"]
    assert titles(catalog.search_specific("shingeki")) == ["Attack on Titan"]
    assert titles(catalog.search_specific("frieren")) == ["Frieren: Beyond Journey's End"]
    assert catalog.search_specific("atack on titan") == []
    assert catalog.search_specific("redo of healer") == []


def test_specific_search_checks_all_franchises_before_limiting_results(monkeypatch):
    shows = {str(key): {"title": f"School Story {key}", "type": "TV", "cover": "https://example.com/a.jpg",
                        "series": ["School Story"], "members": 1_000_000} for key in range(1, 10)}
    shows["10"] = {"title": "School Mystery", "type": "TV", "cover": "https://example.com/b.jpg", "members": 100}
    monkeypatch.setattr(state.metadata, "anime_metadata", shows)
    catalog = Catalog()
    assert catalog.search_specific("scho") == []
    assert catalog.search_specific("school") == []
    assert titles(catalog.search_specific("school mystery")) == ["School Mystery"]
    assert len(catalog.search_specific("school story")) == 3


def test_answers_group_by_franchise(catalog):
    naruto, shippuden = catalog.search("naruto")
    assert naruto.franchise == shippuden.franchise == "series:naruto"
    assert catalog.get("mal:52991").franchise == "mal:52991"    # no series: it stands alone


def test_hentai_and_erotica_are_hidden_unless_the_playlist_has_them(catalog):
    assert catalog.search("redo of healer") == [] and catalog.get("mal:40750") is None
    catalog.allow({"mal:40750"})
    assert titles(catalog.search("redo of healer")) == ["Redo of Healer"] and catalog.get("mal:40750")
    catalog.allow(set())
    assert catalog.get("mal:40750") is None


def test_an_answer_brings_its_themes_openings_first(catalog):
    naruto = catalog.get("mal:20")
    assert naruto.tracks == ("Naruto-OP1.webm", "Naruto-ED1.webm") and naruto.metadata_entry == "Naruto-OP1.webm"
    assert catalog.get("mal:1735").tracks == () and catalog.get("nonsense") is None


def test_anilist_results_skip_announcements_and_join_their_franchise(catalog):
    def item(anilist_id, title, status="FINISHED", id_mal=None, prequel=None):
        edges = [{"relationType": "PREQUEL", "node": {"idMal": prequel, "type": "ANIME"}}] if prequel else []
        return {"id": anilist_id, "idMal": id_mal, "status": status, "title": {"romaji": title, "english": None},
                "coverImage": {"large": f"https://example.com/{anilist_id}.jpg"}, "seasonYear": 2025,
                "format": "TV", "popularity": 1000, "relations": {"edges": edges}}
    media = [item(1, "Dandadan 3rd Season", "NOT_YET_RELEASED", 62516, 60543),
             item(2, "Shingeki no Kyojin", id_mal=16498),
             item(3, "Dandadan Movie", prequel=60543),
             item(4, "Something Brand New")]
    results = catalog._from_anilist(media)
    assert titles(results) == ["Attack on Titan", "Dandadan Movie", "Something Brand New"]   # no announcement
    assert results[0].id == "mal:16498"                         # one we know comes back as ours
    assert results[1].franchise == "series:dandadan"            # joins its prequel's franchise
    assert results[2].franchise == "al:4"
