import random

import pytest

from _app_scripts.queue_round.getting_warmer_game import (
    EARLY, GIVER_GRACE, GUESS_GAP, HAND, NEW_PHRASES, REVEAL_AT, Card, Game, Settings,
)
from _app_scripts.queue_round.getting_warmer_phrases import PHRASES, ending, sentence
from _app_scripts.queue_round.majority_search import Anime
from _app_scripts.queue_round.party_game import RECAP_SECONDS


ANIME = {
    "naruto": Anime("mal:20", "Naruto", "https://example.com/n.png", "series:naruto", tracks=("Naruto-OP1.webm",)),
    "shippuden": Anime("mal:1735", "Naruto Shippuden", "https://example.com/s.png", "series:naruto"),
    "bleach": Anime("mal:269", "Bleach", "https://example.com/b.png", "series:bleach"),
    "onepiece": Anime("mal:21", "One Piece", "https://example.com/o.png", "series:one piece"),
    "frieren": Anime("mal:52991", "Frieren", "https://example.com/f.png", "mal:52991", alt="Sousou no Frieren"),
    "aot": Anime("mal:16498", "Attack on Titan", "https://example.com/a.png", "series:attack on titan"),
    "spy": Anime("mal:50265", "Spy x Family", "https://example.com/x.png", "series:spy x family"),
    "kon": Anime("mal:5680", "K-On!", "https://example.com/k.png", "series:k-on"),
    "gintama": Anime("mal:918", "Gintama", "https://example.com/g.png", "series:gintama"),
    "clannad": Anime("mal:2167", "Clannad", "https://example.com/c.png", "series:clannad",
                     tracks=("Clannad-OP1.webm",), metadata_entry="Clannad-OP1.webm"),
}
DECK = ("naruto", "bleach", "onepiece", "frieren", "aot", "spy")
TIERS = {"naruto": 0, "onepiece": 0, "aot": 1, "spy": 1, "bleach": 2, "frieren": 2}
STARTER = "clannad"         # not on the playlist, so it's never the secret anime


class Catalog:
    def get(self, answer_id):
        return next((anime for anime in ANIME.values() if anime.id == answer_id), None)


def card(name):
    anime = ANIME[name]
    return Card(anime.id, anime.title, anime.cover, anime.alt, frozenset({anime.franchise, anime.id}), anime.tracks,
                tier=TIERS[name])


def make_game(players=4, start=True, seed=3, starters=(STARTER,), past=None, **settings):
    game = Game([card(name) for name in DECK], Settings(**settings), Catalog(),
                starters=[ANIME[name].id for name in starters], rng=random.Random(seed), past=past)
    names = {f"seat{i}": f"Player {i}" for i in range(players)}
    game.synchronize_players(names, 0)
    if start:
        game.advance(0)         # the host starts: the countdown
        game.advance(0)         # ...skipped
    return game, names


def act(game, key, now=1, **fields):
    return game.submit(key, {"game": game.id, "turn": game.turn, "phase": game.phase, "deal": game.deal, **fields}, now)


def prepare(game, name=None, now=1):
    """The Clue Giver chooses an anime (put among the offers if it isn't one)."""
    if name and ANIME[name].id not in game.offers:
        game.offers[0] = ANIME[name].id
    index = game.offers.index(ANIME[name].id) if name else 0
    assert act(game, game.giver, now, choice=str(index))
    return game.card


def pick(game, name=None, now=1):
    """Choose a target and submit the first comparison, opening the guessing phase."""
    chosen = prepare(game, name, now)
    assert game.phase == "prepare"
    assert act(game, game.giver, now, question=game.hand[0], card=game.references[0].id)
    assert game.phase == "guess"
    return chosen


def guess(game, key, name, now):
    return act(game, key, now, card=ANIME[name].id)


def clue(game, name, now, phrase=None):
    reference = ANIME[name].id
    phrase = phrase or next((held for held in game.hand if reference not in game._used_with(held)), None)
    return act(game, game.giver, now, question=phrase, card=reference)


def titles(game):
    return [reference.title for reference in game.references]


# ── phrases ─────────────────────────────────────────────────────────────────
def test_every_phrase_reads_as_a_sentence_with_a_title_after_it():
    assert len(PHRASES) >= 36
    assert len({phrase.text.casefold() for phrase in PHRASES.values()}) == len(PHRASES)
    for name, phrase in PHRASES.items():
        assert name == phrase.id and len(name) <= 64         # the web action's limit
        assert phrase.text.startswith(("It ", "Its ", "It's ")) and phrase.text == phrase.text.strip()
        assert phrase.text.split()[-1] in ("than", "of", "in", "to", "as", "from", "with", "after", "before"), phrase.text
    assert sentence(next(iter(PHRASES.values())), "K-On!").endswith("K-On!")
    assert ending("Naruto") == "." and ending("K-On!") == ""


def test_hands_are_six_varied_phrases_and_none_is_used_twice_with_one_reference():
    for seed in range(20):
        game, _ = make_game(seed=seed)
        prepare(game, "frieren")
        used, now = set(), 2
        while len(game.clues) < 6:
            assert len(game.hand) == HAND == len(set(game.hand)) and not used & set(game.hand)
            hand = [PHRASES[name] for name in game.hand]
            assert len({phrase.topic for phrase in hand}) == HAND       # no two on the same subject
            for kind in ("general", "factual"):
                assert sum(phrase.category == kind for phrase in hand) <= 1
            used.add(game.hand[0])
            assert clue(game, STARTER, now)
            now += 1


def test_general_phrases_can_be_used_again_with_a_different_reference():
    game, _ = make_game()
    prepare(game, "frieren")
    first = game.hand[0]
    assert clue(game, STARTER, 2, first)
    assert guess(game, "seat1", "kon", 3)
    second = game.hand[0]
    assert second != first and PHRASES[second].category == "general"
    assert clue(game, STARTER, 4, second)
    reused = game.hand[0]
    assert reused in (first, second)
    assert not clue(game, STARTER, 5, reused)
    assert clue(game, "kon", 5, reused)


# ── choosing ────────────────────────────────────────────────────────────────
def test_the_giver_alone_sees_three_anime_easy_medium_and_hard_with_what_theyre_worth():
    game, _ = make_game()
    assert game.phase == "pick" and game.giver == "seat0"
    mine, theirs, screen = game.view(1, "seat0"), game.view(1, "seat1"), game.view(1)
    assert [(offer["difficulty"], offer["points"]) for offer in mine["offers"]] == [("Easy", 2), ("Medium", 3), ("Hard", 4)]
    assert mine["can_pick"] and mine["can_reroll"] and not mine["can_clue"] and mine["hand"] == []
    for other in (theirs, screen):
        assert other["offers"] == [] and not other["can_pick"] and other["giver"] == "Player 0"
    assert not act(game, "seat1", choice="0") and not act(game, "seat0", choice="3")


def test_the_giver_can_reroll_once_and_a_late_tap_on_the_old_three_doesnt_land():
    game, _ = make_game()
    first, deal = set(game.offers), game.deal
    assert act(game, "seat0", choice="reroll")
    assert not first & set(game.offers)
    assert not game.submit("seat0", {"game": game.id, "turn": game.turn, "phase": "pick", "deal": deal, "choice": "0"}, 1)
    assert not act(game, "seat0", choice="reroll")


def test_no_choice_in_time_skips_the_round_and_the_next_player_gives():
    game, _ = make_game()
    game.advance(20)
    assert game.phase == "pick" and game.giver == "seat1" and game.rounds == 0
    assert game.view(20)["skipped"] == "Round skipped: Player 0 didn’t choose an anime."


def test_the_round_starts_with_a_well_known_anime_from_another_franchise():
    game, _ = make_game(starters=("shippuden", "kon"))
    prepare(game, "naruto")
    assert titles(game) == ["K-On!"] and game.references[0].owner is None


def test_first_clue_is_prepared_privately_before_guessing_opens():
    from _app_scripts.queue_round.getting_warmer import Session

    game, _ = make_game()
    prepare(game, "frieren", now=1)
    assert game.phase == "prepare" and game.remaining(1) == game.settings.prepare
    assert len(game.hand) == HAND and any(PHRASES[name].category == "general" for name in game.hand)
    giver, guesser = game.view(2, "seat0"), game.view(2, "seat1")
    assert giver["can_clue"] and giver["target"]["title"] == "Frieren"
    assert not guesser["can_guess"] and guesser["target"] is None and not guesser["references"]
    assert not guess(game, "seat1", "frieren", 2) and not game.view(2)["playing"]
    assert clue(game, STARTER, 7)
    assert game.phase == "guess" and game.remaining(7) == game.settings.guess
    assert game.view(7, "seat1")["can_guess"] and len(game.clues) == 1
    starter = ANIME[STARTER].id
    assert game.view(7)["playing"] == starter and game.cards[starter].tracks == ANIME[STARTER].tracks
    session = Session.__new__(Session)
    assert session._info_card(game.view(7)) == starter
    assert guess(game, "seat1", "kon", 8)
    assert game.view(8)["playing"] == starter      # a guess alone does not change the music
    assert clue(game, "kon", 9)
    assert session._info_card(game.view(9)) == ANIME["kon"].id


# ── clues and guesses ───────────────────────────────────────────────────────
def test_what_each_side_sees_while_guessing():
    game, _ = make_game()
    pick(game, "frieren")
    assert guess(game, "seat1", "kon", 2)
    assert clue(game, "kon", 3)
    giver, guesser, screen = game.view(3, "seat0"), game.view(3, "seat1"), game.view(3)
    assert giver["target"]["title"] == "Frieren" and giver["can_clue"] and len(giver["hand"]) == HAND
    assert [entry["id"] for entry in giver["references"]] == [ANIME["clannad"].id, ANIME["kon"].id]
    assert giver["fresh_in"] == 15
    assert guesser["can_guess"] and not guesser["can_clue"] and guesser["target"] is None and guesser["hand"] == []
    assert guesser["references"][1] == {"title": "K-On!", "by": "Player 1", "used": 1}      # no covers: light views
    assert screen["references"][1]["cover"] == ANIME["kon"].cover
    assert guesser["clues"][-1]["title"] == "K-On!" and guesser["clues"][-1]["end"] == ""
    # Nothing anyone else gets names the secret anime or how hard it is.
    for other in (guesser, screen):
        assert "Frieren" not in str(other) and "difficulty" not in str(other)
        assert other["card"] is None and other["playing"] == ANIME["kon"].id


def test_a_wrong_guess_goes_up_once_per_franchise_and_tells_the_guesser():
    game, _ = make_game()
    pick(game, "frieren")
    assert guess(game, "seat1", "naruto", 2)
    assert game.view(2, "seat1")["own_wrong"] == {"title": "Naruto", "repeat": False}
    assert guess(game, "seat2", "shippuden", 2)
    assert game.view(2, "seat2")["own_wrong"] == {"title": "Naruto", "repeat": True}
    assert titles(game) == ["Clannad", "Naruto"] and game.references[1].owner == "seat1"
    assert game.view(2, "seat3")["own_wrong"] is None


def test_guesses_are_real_anime_not_too_quick_and_never_the_givers():
    game, _ = make_game()
    pick(game, "frieren")
    assert not act(game, "seat1", 2, card="mal:0") and not guess(game, "seat0", "naruto", 2)
    assert guess(game, "seat1", "naruto", 2)
    assert not guess(game, "seat1", "bleach", 2 + GUESS_GAP / 2)
    assert guess(game, "seat1", "bleach", 2 + GUESS_GAP)


def test_a_clue_needs_a_phrase_in_hand_and_an_anime_thats_up():
    game, _ = make_game()
    prepare(game, "frieren")
    missing = next(name for name in PHRASES if name not in game.hand)
    assert not clue(game, STARTER, 2, phrase=missing)
    assert not clue(game, "kon", 2)
    assert not act(game, "seat1", 2, question=game.hand[0], card=ANIME[STARTER].id)
    assert game.clues == []
    deal, held = game.deal, game.hand[1]
    assert clue(game, STARTER, 2)
    assert not game.submit("seat0", {"game": game.id, "turn": game.turn, "phase": "guess", "deal": deal,
                                     "question": held, "card": ANIME[STARTER].id}, 2)       # from the hand before
    assert len(game.clues) == 1


def test_new_phrases_only_after_a_wait_without_a_clue():
    game, _ = make_game()
    pick(game, "frieren", now=1)
    assert not act(game, "seat0", 10, choice=NEW_PHRASES)
    assert clue(game, STARTER, 11)                      # a clue starts the wait again
    assert not act(game, "seat0", 20, choice=NEW_PHRASES)
    before = list(game.hand)
    assert not act(game, "seat1", 26, choice=NEW_PHRASES)
    assert act(game, "seat0", 26 - EARLY / 2, choice=NEW_PHRASES)
    assert game.hand != before and game.fresh_hands == 1
    assert game.view(27, "seat0")["fresh_in"] > 10


def test_pausing_stops_the_wait_for_new_phrases():
    game, _ = make_game()
    pick(game, "frieren", now=1)
    game.pause(6)
    assert game.view(60, "seat0")["fresh_in"] == 10
    game.pause(66)
    assert game.view(66, "seat0")["fresh_in"] == 10
    assert not act(game, "seat0", 70, choice=NEW_PHRASES) and act(game, "seat0", 76, choice=NEW_PHRASES)


# ── the answer and points ───────────────────────────────────────────────────
def test_the_first_right_guess_ends_the_round_and_scores():
    game, _ = make_game()
    pick(game, "frieren")
    assert guess(game, "seat1", "kon", 2) and guess(game, "seat2", "bleach", 2)
    assert clue(game, "kon", 3) and clue(game, "kon", 4)
    assert guess(game, "seat3", "frieren", 10)
    assert game.phase == "result" and game.winner == "seat3" and game.solved_in == 9
    assert game.results == {"seat3": 2, "seat0": 4, "seat1": 1}      # hard for the giver; K-On! was used, twice
    view = game.view(10, "seat2")
    assert view["winner"] == "Player 3" and view["card"] is None
    assert view["helpers"] == [{"name": "Player 1", "used": 1}]      # an anime counts once however many clues use it
    assert view["playing"] == ANIME["kon"].id                         # the reference theme carries on until the flip
    assert game.player_view(10, None)["card"] is None
    revision = game.revision
    game.tick(10 + REVEAL_AT + .01)
    assert game.revision > revision
    assert game.player_view(10 + REVEAL_AT + .01, "seat2")["card"]["title"] == "Frieren"
    assert game.view(10 + REVEAL_AT, "seat2")["playing"] == ANIME["frieren"].id
    assert not guess(game, "seat2", "frieren", 11)


def test_any_anime_of_the_franchise_is_right():
    game, _ = make_game()
    pick(game, "naruto")
    assert guess(game, "seat1", "shippuden", 2)
    assert game.winner == "seat1" and game.results["seat0"] == 2


@pytest.mark.parametrize("name, points", [("naruto", 2), ("spy", 3), ("bleach", 4)])
def test_a_harder_anime_is_worth_more_to_the_giver_only(name, points):
    game, _ = make_game()
    pick(game, name)
    assert guess(game, "seat1", name, 2)
    assert game.results == {"seat1": 2, "seat0": points}


def test_everyone_tied_for_the_most_used_scores_even_if_nobody_gets_it():
    game, _ = make_game()
    pick(game, "frieren")
    for now, (key, name) in enumerate([("seat1", "kon"), ("seat1", "bleach"), ("seat2", "spy"), ("seat3", "gintama")], 2):
        assert guess(game, key, name, now)
    for name in ("kon", "spy", STARTER):
        assert clue(game, name, 6)
    game.advance(game.deadline)
    assert game.phase == "result" and game.winner is None
    assert game.results == {"seat1": 1, "seat2": 1}         # the starting anime is nobody's
    assert game.view(100, "seat0")["winner"] is None


def test_a_round_without_a_clue_or_a_guess_is_skipped():
    game, _ = make_game()
    prepare(game, "frieren")
    assert not guess(game, "seat1", "kon", 2)
    game.advance(game.deadline)
    assert game.phase == "pick" and game.giver == "seat1" and game.rounds == 0
    assert game.view(100)["skipped"] == "Round skipped: Player 0 didn’t give a clue."

    game, _ = make_game()
    pick(game, "frieren")
    assert clue(game, STARTER, 2)
    game.advance(game.deadline)
    assert game.phase == "pick" and game.giver == "seat1" and game.rounds == 0
    assert game.view(100)["skipped"] == "Round skipped: nobody guessed."


def test_rounds_go_round_the_table_and_the_game_ends_after_its_rounds():
    game, _ = make_game(players=2, rounds=2)
    givers, now = [], 1
    while game.phase != "finished":
        givers.append(game.giver)
        chosen = pick(game, now=now)
        name = next(name for name in DECK if ANIME[name].id == chosen)
        other = game.guessers()[0]
        assert guess(game, other, name, now + 1)
        game.advance(now + 2)
        assert game.phase == "recap"
        game.advance(now + 2 + RECAP_SECONDS)
        now += 20
    assert givers == ["seat0", "seat1"] and game.rounds == 2


def test_the_giver_leaving_ends_a_round_thats_going_and_skips_one_that_isnt():
    game, names = make_game()
    pick(game, "frieren")
    game.sit_out("seat0", True, 2)
    assert game.phase == "pick" and game.giver == "seat1" and game.rounds == 0

    game, names = make_game()
    pick(game, "frieren")
    assert guess(game, "seat1", "kon", 2) and clue(game, "kon", 3)
    here = {key: name for key, name in names.items() if key != "seat0"}
    game.synchronize_players(here, 4)
    game.tick(4)
    game.tick(4 + GIVER_GRACE / 2)
    assert game.phase == "guess"            # a dropped connection has a moment to come back
    game.tick(4 + GIVER_GRACE)
    assert game.phase == "result" and game.results == {"seat1": 1}


def test_the_host_handing_the_role_on_deals_new_anime():
    game, _ = make_game()
    first = set(game.offers)
    request = {"game": game.id, "turn": game.turn, "phase": "pick", "role_revision": 0, "seat": 2}
    assert game.assign_turn(request, 2)
    assert game.giver == "seat2" and not first & set(game.offers) and game.view(2, "seat2")["can_pick"]


def test_anime_chosen_lately_on_the_playlist_are_offered_last():
    lately = {ANIME[name].id: age for age, name in enumerate(("naruto", "aot", "bleach"), 1)}
    for seed in range(8):
        game, _ = make_game(seed=seed, past=lately)
        assert not set(game.offers) & set(lately)


def test_turn_record_for_the_session_log():
    from _app_scripts.playlists.infinite import session_stats

    game, _ = make_game()
    pick(game, "frieren")
    assert game.turn_record() is None
    assert guess(game, "seat1", "kon", 2) and clue(game, "kon", 3) and guess(game, "seat2", "frieren", 5)
    record = game.turn_record()
    assert record["anime"]["title"] == "Frieren" and record["difficulty"] == "Hard" and record["winner"] == "Player 2"
    assert record["clues"] == [{"phrase": game.clues[0][0], "anime": "Clannad"},
                               {"phrase": game.clues[1][0], "anime": "K-On!"}] and record["used"] == {"Player 1": 1}
    assert record["points"] == {"Player 2": 2, "Player 0": 4, "Player 1": 1} and record["guessers"] == 3
    assert "getting_warmer" in session_stats.PARTY_GAMES


def test_finishing_mid_round_keeps_points_already_earned():
    game, _ = make_game()
    pick(game, "frieren")
    assert guess(game, "seat1", "kon", 2) and clue(game, "kon", 3)
    game.finish(4)
    assert game.phase == "finished" and game.results == {"seat1": 1}


# ── the board ───────────────────────────────────────────────────────────────
@pytest.mark.parametrize("width, height", [(1280, 720), (1920, 1080), (1024, 768)])
def test_long_titles_and_long_rounds_fit_the_board(width, height):
    from _app_scripts.queue_round.getting_warmer_stage import fit_clue

    longest = max((phrase.text for phrase in PHRASES.values()), key=len)
    title = "I've Been Killing Slimes for 300 Years and Maxed Out My Level"
    for box_w, box_h in ((width * .17, height * .22), (width * .38, height * .045)):
        px, (lines, *_rest) = fit_clue({"text": longest, "title": title, "end": "."}, box_w, box_h, 40, 9)
        assert 9 <= px <= 40 and len(lines) * px * 1.3 <= box_h + px * 1.3


def test_recent_rows_slide_down_and_oldest_rows_leave_the_viewport():
    from _app_scripts.queue_round.getting_warmer_stage import stacked_rows

    height, begin = stacked_rows(4, 120, 40, 60, added=1, progress=0)
    assert height == 40 and begin == [(1, 0), (2, 40), (3, 80)]
    _, halfway = stacked_rows(4, 120, 40, 60, added=1, progress=.5)
    assert halfway == [(0, -20), (1, 20), (2, 60), (3, 100)]
    _, end = stacked_rows(4, 120, 40, 60, added=1, progress=1)
    assert end == [(0, 0), (1, 40), (2, 80)]


def test_the_board_draws_every_phase(monkeypatch):
    from test_party_sounds import make_board, pump
    from _app_scripts.queue_round.getting_warmer_stage import Stage

    game, _ = make_game()
    stage, _played, clock = make_board(monkeypatch, Stage)
    now = pump(stage, clock, game, .5, 1)
    prepare(game, "frieren", now=now)
    now = pump(stage, clock, game, now, .3)
    assert clue(game, STARTER, now)
    for index, name in enumerate(("naruto", "kon", "bleach", "gintama", "spy", "onepiece", "aot")):
        assert guess(game, f"seat{index % 3 + 1}", name, now)
        assert clue(game, name, now)
        now = pump(stage, clock, game, now, 1.1)
    for _ in range(4):
        assert clue(game, "kon", now)
        now = pump(stage, clock, game, now, .5)
    assert guess(game, "seat1", "frieren", now)
    now = pump(stage, clock, game, now, 3)
    game.advance(now)
    pump(stage, clock, game, now, .5)
    assert game.phase == "recap"
