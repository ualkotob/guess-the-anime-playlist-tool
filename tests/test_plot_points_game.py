import random

import pytest

from _app_scripts.queue_round.party_game import ALL_IN_SECONDS, RECAP_SECONDS
from _app_scripts.queue_round.plot_points_game import BOARD, Card, Game, Settings, board_places
from _app_scripts.queue_round.plot_points_words import Titles, Word, load_words, words_of


WORDS = load_words("""
[Test]
Snow | yuki
Funeral | funerals
Twins | twin
Sister | sisters, little sister, imouto
God | gods, goddess, kami
Water | mizu
Family | kazoku
Cat | cats, neko
Sword | swords, katana
Train | trains, railway
School | schools, academy
Ghost | ghosts
Robot | robots, mecha
Ramen
Hot Spring | hot springs, onsen
Rain | ame
Moon | tsuki
Dragon | dragons
Pirate | pirates
Music
Space | outer space
Island | islands
""")
ANIME = {
    "clannad": ("Clannad", ("Clannad: After Story",), 0),
    "spirited": ("Spirited Away", ("Sen to Chihiro no Kamikakushi",), 0),
    "nana": ("Nana", (), 1),
    "beast": ("Beast Tamer", ("Yuusha Party wo Tsuihou sareta Beast Tamer",), 2),
    "frieren": ("Frieren: Beyond Journey's End", ("Sousou no Frieren",), 0),
    "railgun": ("A Certain Scientific Railgun", (), 1),
    "onepiece": ("One Piece", (), 0),
    "mononoke": ("Mononoke", (), 2),
}


def card(name):
    title, names, tier = ANIME[name]
    return Card(f"mal:{name}", title, f"https://example.com/{name}.png", frozenset({f"series:{name}"}), names,
                (f"{name}-OP1.webm",), f"{name}-OP1.webm", tier)


def make_game(players=4, start=True, seed=3, past=None, words=WORDS, **settings):
    game = Game([card(name) for name in ANIME], Settings(**settings), words=words, rng=random.Random(seed),
                past=past)
    names = {f"seat{i}": f"Player {i}" for i in range(players)}
    game.synchronize_players(names, 0)
    if start:
        game.advance(0)         # the host starts: the countdown
        game.advance(0)         # ...skipped
    return game, names


def act(game, key, now=1, **fields):
    return game.submit(key, {"game": game.id, "turn": game.turn, "phase": game.phase, **fields}, now)


def put(game, place, word):
    """A word onto the board at a place, as the game deals one."""
    if word in game.pile:
        game.pile.remove(word)
    game._put(place, word)


def give(game, words=("Snow", "Funeral"), now=1, anime=None):
    """The Clue Giver chooses an anime (the first offer) and two words, putting them on the board if need be."""
    for place, word in zip((0, 1), words):
        if word not in game.board:
            put(game, place, word)
    places = ",".join(str(game.board.index(word)) for word in words)
    assert act(game, game.giver, now, card=anime or game.offers[0], choice=places)


def pick(game, key, word, now=2):
    return act(game, key, now, choice=str(game.board.index(word)))


def play_round(game, picks, now=1):
    """Give Snow + Funeral, everyone picks as given ({key: words}), then on to the answer; returns the time."""
    give(game, now=now)
    for key, words in picks.items():
        for word in words:
            if word not in game.board:
                put(game, next(place for place in range(len(game.board)) if place not in game.pair), word)
            assert pick(game, key, word, now + 1)
    game.advance(now + 2)       # the guessing ends: the picks fly in
    assert game.phase == "reveal"
    game.advance(now + 3)       # the answer
    assert game.phase == "answer"
    return now + 3


# ── the words ─────────────────────────────────────────────────────────────
def test_the_word_list_reads_with_every_form_and_no_word_twice():
    words = load_words()
    assert len(words) >= 400 and len({word.text.casefold() for word in words}) == len(words)
    hot = next(word for word in words if word.text == "Hot Spring")
    assert hot.forms[0] == ("hot", "spring") and ("onsen",) in hot.forms
    assert next(word for word in words if word.text == "Café").forms[0] == ("cafe",)     # accents dropped


@pytest.mark.parametrize("width,height", [(240, 145), (160, 100), (95, 55), (25, 12), (480, 280)])
def test_every_tv_word_fits_without_truncation(width, height):
    from _app_scripts.queue_round.party_stage import _width
    from _app_scripts.queue_round.plot_points_stage import Stage

    stage = Stage.__new__(Stage)
    for word in load_words():
        font, lines = stage._word_lines(word.text, width, height)
        assert " ".join(lines) == word.text.upper()
        assert max(_width(font, line) for line in lines) <= width * .86


def test_a_bad_line_says_where():
    with pytest.raises(ValueError, match="line 3"):
        load_words("[A]\nCat\nCat | cats\n")


def test_titles_give_words_away_as_whole_words_only():
    titles = Titles(["Barakamon", "Frieren: Beyond Journey's End", "Ore no Imouto ga Konna ni Kawaii Wake ga Nai"])
    bar, journey, sister = (Word(text, (words_of(text),)) for text in ("Bar", "Journey", "Sister"))
    assert not titles.gives_away(bar)                       # inside a word doesn't count
    assert titles.gives_away(journey)                       # "Journey's" is the word with an s after it
    assert titles.gives_away(Word("Sister", (("sister",), ("imouto",))))     # by another form
    assert not titles.gives_away(sister)
    love = Word("Crush", (("crush",), ("first", "love")))
    assert Titles(["My First Love Story"]).gives_away(love) and not Titles(["Love Is My First"]).gives_away(love)


# ── a round ───────────────────────────────────────────────────────────────
def test_the_giver_secretly_chooses_one_of_three_anime_and_two_words():
    game, _ = make_game()
    assert game.phase == "clue" and game.giver == "seat0" and len(game.board) == BOARD
    assert len(game.offers) == 3 and len({game.cards[offer].tier for offer in game.offers}) == 3
    giver, guesser, tv = game.view(1, "seat0"), game.view(1, "seat1"), game.view(1)
    assert giver["can_clue"] and [offer["title"] for offer in giver["offers"]]
    assert not guesser["offers"] and not tv["offers"] and guesser["board"] == tv["board"]
    assert tv["playing"] is None
    assert not act(game, "seat1", card=game.offers[0], choice="0,1")         # only the giver
    assert not act(game, "seat0", card="mal:nope", choice="0,1")             # one of the offers
    assert not act(game, "seat0", card=game.offers[0], choice="3,3")         # two different words
    assert not act(game, "seat0", card=game.offers[0], choice="3,16")        # on the board
    give(game)
    assert game.phase == "guess" and game.timer_duration == 60
    assert game.view(2)["playing"] == game.anime
    assert game.view(2, "seat1")["anime"]["id"] == game.anime and game.view(2)["anime"]
    assert game.view(2, "seat0")["pair"] == list(game.pair)                  # the giver's own two words...
    assert game.view(2, "seat1")["pair"] is None and game.view(2)["pair"] is None    # ...stay secret till the answer
    assert game.anime in game.used_keys


def test_no_offer_has_a_board_word_in_its_titles():
    game, _ = make_game()
    for word in ("Sister", "Water", "Space"):
        if word not in game.board:
            put(game, game.board.index(next(w for w in game.board if w not in ("Sister", "Water", "Space"))), word)
    for _ in range(20):
        offers = game._offer()
        assert all(not game._gives_away(offer) for offer in offers)
        assert "mal:onepiece" not in offers or "Pirate" not in game.board
    put(game, 0, "Train")                           # "Spirited Away" holds no board word...
    assert not game._gives_away("mal:spirited")
    put(game, 2, "God")                             # ...nor does its Japanese title: kamikakushi isn't "kami"
    assert not game._gives_away("mal:spirited")


def test_guessers_pick_two_words_change_them_until_time_and_the_clock_cuts_once_all_are_in():
    game, _ = make_game(players=3)
    give(game)
    assert pick(game, "seat1", "Snow") and pick(game, "seat1", "Twins")
    assert pick(game, "seat1", "Funeral")           # a third replaces the oldest
    assert [game.board[place] for place in game.picks["seat1"]] == ["Twins", "Funeral"]
    assert pick(game, "seat1", "Twins")             # tapped again: dropped
    assert not pick(game, "seat0", "Snow")          # not the giver
    assert pick(game, "seat1", "Snow") and pick(game, "seat2", "Snow") and game.deadline > 10
    assert pick(game, "seat2", "Cat", now=5)
    assert game.deadline == 5 + ALL_IN_SECONDS


def test_each_word_and_both_word_bonus_score_and_the_giver_scores_by_share_found():
    game, _ = make_game(players=5)
    play_round(game, {"seat1": ("Snow", "Funeral"), "seat2": ("Snow", "Cat"), "seat3": ("Cat", "Ghost")})
    assert game.found == {"seat1": 2, "seat2": 1, "seat3": 0}
    assert game.results == {"seat1": 3, "seat2": 1, "seat0": 2}     # three of eight possible word matches
    view = game.view(5, "seat1")
    assert view["pair"] == list(game.pair) and view["own_found"] == 2 and view["found_both"] == ["Player 1"]
    assert view["words_found"] == 3 and view["possible_words"] == 8
    assert view["playing"] == game.anime                             # its theme plays at the answer
    game, _ = make_game(players=3)
    play_round(game, {"seat1": ("Snow", "Funeral"), "seat2": ("Funeral", "Snow")})
    assert game.results == {"seat1": 3, "seat2": 3, "seat0": 4}     # all four possible word matches
    game, _ = make_game(players=4)
    play_round(game, {"seat1": ("Snow", "Cat")})        # one word found in all: it still counts
    assert game.results == {"seat1": 1, "seat0": 1}
    game, _ = make_game(players=4)
    play_round(game, {"seat1": ("Cat", "Ghost")})
    assert game.results == {}                                        # nothing found, nothing for the giver


def test_the_pair_leaves_the_board_for_two_new_words_next_round():
    game, _ = make_game()
    now = play_round(game, {"seat1": ("Snow", "Cat")})
    places = game.pair
    pair = [game.board[place] for place in places]
    game.advance(now + 1)           # round scores
    game.advance(now + 2)           # the next round
    assert game.phase == "clue" and game.giver == "seat1"
    assert not set(pair) & set(game.board) and len(game.board) == BOARD
    assert {game.board.index(word) for word in game.fresh} == set(places)      # in the same places
    tv = game.view(now + 2)
    assert sum(entry["new"] for entry in tv["board"]) == 2
    assert tv["replaced_words"] == {game.board[place]: old for place, old in zip(places, pair)}
    assert "replaced_words" not in game.player_view(now + 2, game.giver)


def test_a_word_left_on_the_board_long_enough_makes_way():
    game, _ = make_game(stale=2, rounds=0)
    now = 0
    for _round in range(2):
        now = play_round(game, {game.guessers()[0]: ("Snow", "Cat")}, now + 1)
        game.advance(now + 1)
        game.advance(now + 2)
        now += 2
    # Two rounds counted: besides the pair, one of the words there from the start made way.
    assert len(game.fresh) == 3
    game, _ = make_game(stale=0)
    now = play_round(game, {game.guessers()[0]: ("Snow", "Cat")})
    for _round in range(8):
        game.advance(now + 1)
        game.advance(now + 2)
        now = play_round(game, {game.guessers()[0]: ("Snow", "Cat")}, now + 2)
        assert len(game.fresh) == 2


def test_the_giver_can_reroll_once_for_anime_from_other_franchises():
    game, _ = make_game()
    old = list(game.offers)
    assert game.view(1, "seat0")["can_reroll"] and not game.view(1, "seat1")["can_reroll"]
    assert act(game, "seat0", 2, choice="reroll", deal=0)
    assert game.offers and not set(game.offers) & set(old)
    assert not game.view(2, "seat0")["can_reroll"] and not act(game, "seat0", 2, choice="reroll", deal=1)
    assert not act(game, "seat0", 2, card=game.offers[0], choice="0,1", deal=0)     # made on the old ones
    assert act(game, "seat0", 2, card=game.offers[0], choice="0,1", deal=1)


def test_no_clue_in_time_or_nobody_picking_skips_the_round_uncounted():
    game, _ = make_game()
    board = list(game.board)
    game.advance(90)                                # the giver gave no clue
    assert game.phase == "clue" and game.giver == "seat1" and game.rounds == 0 and game.board == board
    assert game.view(91)["skipped"] == "Round skipped: Player 0 didn’t give a clue."
    give(game, now=91)
    game.advance(136)                               # nobody picked
    assert game.phase == "clue" and game.giver == "seat2" and game.rounds == 0
    assert game.view(137)["skipped"] == "Round skipped: nobody picked." and game.board == board


def test_anime_chosen_lately_on_the_playlist_are_offered_last_and_words_used_lately_dealt_last():
    past = {"mal:clannad": 1, "mal:spirited": 2, "word:snow": 1}
    for seed in range(8):
        game, _ = make_game(seed=seed, past=past)
        assert "mal:clannad" not in game.offers and "mal:spirited" not in game.offers
        assert "Snow" not in game.board


def test_a_franchise_is_offered_again_only_once_nearly_every_one_is_chosen():
    game, _ = make_game()
    chosen = set()
    now = 0
    for _round in range(3):
        anime = game.offers[0]
        assert anime not in chosen
        chosen.add(anime)
        now = play_round(game, {game.guessers()[0]: ("Snow", "Cat")}, now + 1)
        game.advance(now + 1)
        game.advance(now + 2)
        now += 2


def test_the_host_handing_off_the_clue_deals_new_anime():
    game, _ = make_game()
    old = set(game.offers)
    request = {"game": game.id, "turn": game.turn, "phase": "clue", "role_revision": 0, "seat": 1}
    assert game.assign_turn(request, 5)
    assert game.giver == "seat1" and set(game.offers) != old and game.view(5, "seat1")["can_reroll"]


def test_finishing_mid_reveal_still_scores_and_the_log_has_the_round():
    game, _ = make_game()
    give(game)
    assert pick(game, "seat1", "Snow")
    game.advance(3)
    assert game.phase == "reveal"
    game.finish(4)
    assert game.phase == "finished" and game.rounds == 1 and game.results == {"seat1": 1, "seat0": 1}
    record = game.turn_record()
    assert record["words"] == ["Snow", "Funeral"] and record["picks"] == {"Player 1": ["Snow"]}
    assert record["guessers"] == 3
    assert record["anime"]["title"] == game.cards[game.anime].title and "filename" not in record


def test_board_places_reads_the_givers_two_words():
    assert board_places("11,3", 16) == (3, 11)
    assert board_places("3", 16) is None and board_places("3,3", 16) is None and board_places("1,16", 16) is None
    assert board_places("a,b", 16) is None and board_places(None, 16) is None
