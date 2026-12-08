import random
from collections import Counter

import pytest

from _app_scripts.queue_round.majority_prompts import (
    KEEP_ON_RESET, Prompt, PromptPool, facets, fits, load_global_counts, load_prompts, parse, playlist_fit,
    prompt_key, record_play, save_global_count,
)


LIST = """
# a note
[Characters]
An anime with a vampire | tag: Vampire; theme: Vampire
An  anime with a VAMPIRE | tag: Vampire
[Style]
A romantic comedy | genre: Romance & genre: Comedy
A long-running anime | episodes: 100+
[Your prompts]
An anime with a beach episode
"""


def test_the_list_reads_sections_alternatives_and_must_haves():
    prompts = parse(LIST)
    assert [prompt.text for prompt in prompts] == ["An anime with a vampire", "A romantic comedy",
                                                    "A long-running anime", "An anime with a beach episode"]
    assert [prompt.section for prompt in prompts] == ["Characters", "Style", "Style", "Your prompts"]
    assert prompts[0].rule == ((("tag", "vampire"),), (("theme", "vampire"),))
    assert prompts[1].rule == ((("genre", "romance"), ("genre", "comedy")),)
    assert prompts[3].rule == ()
    assert prompt_key(" An  Anime with a VAMPIRE ") == prompts[0].key
    with pytest.raises(ValueError, match="line 2"):
        parse("[A]\nA prompt | colour: red")
    with pytest.raises(ValueError):
        parse("A prompt | episodes: lots")


def test_an_anime_fits_by_its_mal_details_and_strong_anilist_tags():
    vampire, romcom, long_run, beach = parse(LIST)
    found, episodes = facets({"genres": ["Romance", "Comedy"], "episodes": 220},
                             {"tags": [{"name": "Vampire", "rank": 85}, {"name": "Twins", "rank": 30},
                                       {"name": "Time Skip", "rank": 90, "spoiler": True}]})
    assert ("tag", "twins") not in found and ("tag", "time skip") not in found
    assert fits(vampire, found, episodes) and fits(romcom, found, episodes) and fits(long_run, found, episodes)
    assert not fits(romcom, {("genre", "romance")}, 12) and not fits(long_run, found, 99)
    assert not fits(beach, found, episodes)
    assert playlist_fit([vampire, romcom], [(found, episodes), ({("theme", "vampire")}, 1)]) == Counter(
        {vampire.key: 2, romcom.key: 1})


def test_the_real_list_reads_cleanly():
    prompts = load_prompts()
    assert len(prompts) > 200
    assert len({prompt.key for prompt in prompts}) == len(prompts)
    assert {"Characters", "Story", "Settings", "Activities", "Style", "Studios and sources", "Your prompts"} <= {
        prompt.section for prompt in prompts}


def pool_of(sections=("A", "B", "C", "D"), per=5, **kwargs):
    prompts = [Prompt(f"{section}{n}", section) for section in sections for n in range(per)]
    return PromptPool(prompts, rng=random.Random(2), **kwargs), prompts


def test_offers_come_from_different_sections_and_never_repeat_in_a_game():
    pool, prompts = pool_of()
    seen = []
    for _ in range(6):
        offer = pool.offer(3)
        assert len(offer) == 3 and len({prompt.section for prompt in offer}) == 3
        seen += offer
        pool.played(offer[0])
    assert len({prompt.key for prompt in seen}) == 18


def test_offers_skip_what_this_playlist_played_and_prefer_the_least_played_anywhere():
    pool, prompts = pool_of(per=2, played_here=["a0", "b0", "c0", "d0"], played_anywhere=Counter({"a1": 5, "b1": 1}))
    offer = pool.offer(3)
    assert {prompt.key for prompt in offer} <= {"a1", "b1", "c1", "d1"}
    assert {"c1", "d1"} <= {prompt.key for prompt in offer}     # never played anywhere, so first


def test_once_everything_has_been_played_here_it_starts_over_but_the_latest_rest():
    played = [f"{section}{n}".casefold() for section in "ABCD" for n in range(10)]
    pool, prompts = pool_of(per=10, played_here=played)
    offer = pool.offer(3)
    assert len(offer) == 3
    assert not {prompt.key for prompt in offer} & set(played[-KEEP_ON_RESET:])
    assert len(pool.played_here) == KEEP_ON_RESET


def test_prompts_that_suit_the_playlist_come_first():
    prompts = [Prompt(f"fits {n}", "A", ((("tag", "x"),),)) for n in range(3)]
    prompts += [Prompt(f"poor {n}", "B", ((("tag", "y"),),)) for n in range(3)]
    prompts += [Prompt("written", "C")]
    fit = Counter({prompt.key: 5 for prompt in prompts[:3]} | {prompt.key: 1 for prompt in prompts[3:6]})
    pool = PromptPool(prompts, fit=fit, rng=random.Random(1))
    offer = pool.offer(3)
    assert not any(prompt.text.startswith("poor") for prompt in offer)
    assert "written" in [prompt.text for prompt in offer]       # a hand-written prompt suits any playlist


def test_history_is_kept_with_the_playlist_and_counted_across_the_program(tmp_path):
    playlist = {}
    record_play(playlist, "a")
    record_play(playlist, "b")
    record_play(playlist, "a")
    assert playlist["majority_history"] == ["b", "a"]
    path = tmp_path / "config" / "history.json"
    save_global_count("a", str(path))
    save_global_count("a", str(path))
    save_global_count("b", str(path))
    assert load_global_counts(str(path)) == Counter({"a": 2, "b": 1})
    assert load_global_counts(str(tmp_path / "missing.json")) == Counter()
