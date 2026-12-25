import random

from _app_scripts.queue_round.fan_art_game import (
    ARTIST_GRACE, BUCKET_SIZE, CANVAS, FILL_SIZE, GUESS_GAP, HINT_BLANKS, HINT_LETTERS, MOST_INK, Card, Game, Settings, clean_ops, hint_text, stroke_points, stroke_problem,
)
from _app_scripts.queue_round.majority_search import Anime
from _app_scripts.queue_round.party_game import ALL_IN_SECONDS, RECAP_SECONDS


ANIME = {
    "naruto": Anime("mal:20", "Naruto", "https://example.com/n.png", "series:naruto", tracks=("Naruto-OP1.webm",)),
    "shippuden": Anime("mal:1735", "Naruto Shippuden", "https://example.com/s.png", "series:naruto"),
    "bleach": Anime("mal:269", "Bleach", "https://example.com/b.png", "series:bleach"),
    "onepiece": Anime("mal:21", "One Piece", "https://example.com/o.png", "series:one piece"),
    "frieren": Anime("mal:52991", "Frieren", "https://example.com/f.png", "mal:52991", alt="Sousou no Frieren"),
    "aot": Anime("mal:16498", "Attack on Titan", "https://example.com/a.png", "series:attack on titan",
                 alt="Shingeki no Kyojin"),
    "spy": Anime("mal:50265", "Spy x Family", "https://example.com/x.png", "series:spy x family"),
    "remote": Anime("al:999", "Somewhere Only AniList Knows", "https://example.com/r.png", "al:999"),
}
DECK = ("naruto", "bleach", "onepiece", "frieren", "aot", "spy")


class Catalog:
    def get(self, answer_id):
        return next((anime for anime in ANIME.values() if anime.id == answer_id), None)


def card(name, tier=0):
    anime = ANIME[name]
    return Card(anime.id, anime.title, anime.cover, anime.alt, frozenset({anime.franchise, anime.id}), anime.tracks,
                tier=tier)


def make_game(players=4, start=True, seed=3, tiers=None, past=None, **settings):
    """A game on DECK; tiers is {name: popularity group} (0 for the rest), past the playlist's history."""
    cards = [card(name, (tiers or {}).get(name, 0)) for name in DECK]
    game = Game(cards, Settings(**settings), Catalog(), rng=random.Random(seed), past=past)
    names = {f"seat{i}": f"Player {i}" for i in range(players)}
    game.synchronize_players(names, 0)
    if start:
        game.advance(0)         # the host starts: the countdown
        game.advance(0)         # ...skipped
    return game, names


def act(game, key, now=1, **fields):
    return game.submit(key, {"game": game.id, "turn": game.turn, "phase": game.phase, **fields}, now)


def ink(game, ops, key=None):
    return act(game, key or game.artist, kind="ink", ops=ops)


def pick(game, now=1, name=None):
    """The artist picks the offer for name (or the first)."""
    offers = game.offers
    index = offers.index(ANIME[name].id) if name else 0
    assert act(game, game.artist, now, choice=str(index))
    return game.card


def guess(game, key, name, now=2):
    return act(game, key, now, card=ANIME[name].id)


def wrong_guess(game, key, now=2):
    """A guess from another franchise than the drawing's."""
    franchises = game.cards[game.card].franchises
    wrong = next(anime for anime in ANIME.values() if anime.franchise not in franchises and anime.id not in franchises)
    return act(game, key, now, card=wrong.id)


def play_turn(game, now):
    """The artist picks the first offer and draws, a guesser guesses wrong, the drawing ends, the answer and round
    scores show; returns the time after."""
    pick(game, now=now + 1)
    assert ink(game, [STROKE])
    assert wrong_guess(game, game.guessers()[0], now + 1)
    game.advance(now + 2)       # the drawing ends
    game.advance(now + 3)       # the answer
    game.advance(now + 4)       # the round scores
    return now + 4


def force_offer(game, name):
    """Make sure an anime is among the offers (the deal is random)."""
    if ANIME[name].id not in game.offers:
        game.offers[0] = ANIME[name].id


STROKE = [0, 1, 12, 100, 100, 5, 5, 5, 0]


def test_turn_starts_with_the_first_artist_choosing_from_different_franchises():
    game, _ = make_game()
    assert game.phase == "pick" and game.artist == "seat0"
    assert len(game.offers) == 3
    franchises = [next(iter(game.cards[offer].franchises - {offer})) for offer in game.offers]
    assert len(set(franchises)) == 3
    artist, guesser = game.view(1, "seat0"), game.view(1, "seat1")
    assert artist["can_pick"] and [offer["title"] for offer in artist["offers"]]
    assert all("cover" not in offer for offer in artist["offers"])     # titles only: no cover to copy
    assert not guesser["can_pick"] and guesser["offers"] == [] and guesser["artist"] == "Player 0"


def test_next_artist_sees_other_anime():
    game, _ = make_game()
    first = set(game.offers)
    play_turn(game, 0)
    assert game.phase == "pick" and game.artist == "seat1"
    assert not first & set(game.offers)


TIERED = {"naruto": 0, "onepiece": 0, "aot": 1, "spy": 1, "bleach": 2, "frieren": 2}


def test_the_choices_are_one_from_each_popularity_group():
    for seed in range(8):
        game, _ = make_game(seed=seed, tiers=TIERED)
        assert sorted(game.cards[offer].tier for offer in game.offers) == [0, 1, 2]
        first = set(game.offers)
        play_turn(game, 0)
        assert sorted(game.cards[offer].tier for offer in game.offers) == [0, 1, 2]
        assert not first & set(game.offers)


def test_a_popularity_group_with_nothing_left_borrows_from_the_nearest():
    game, _ = make_game(tiers={"bleach": 2})        # nothing middling, one obscure
    assert sorted(game.cards[offer].tier for offer in game.offers) == [0, 0, 2]
    assert len(set(game.offers)) == 3


def test_anime_drawn_lately_on_the_playlist_are_offered_last():
    drawn = {ANIME[name].id: age for age, name in enumerate(("naruto", "onepiece", "bleach"), 1)}
    for seed in range(8):
        game, _ = make_game(seed=seed, past=drawn)
        assert not set(game.offers) & set(drawn)
        game, _ = make_game(seed=seed, tiers=TIERED, past={ANIME["aot"].id: 1, ANIME["frieren"].id: 1})
        assert {ANIME[name].id for name in ("spy", "bleach")} <= set(game.offers)


def test_the_anime_drawn_goes_in_the_history():
    game, _ = make_game()
    chosen = pick(game)
    assert game.used_keys == [chosen]


def test_only_the_artist_sees_the_title_while_drawing_and_nobody_sees_the_cover():
    game, _ = make_game()
    force_offer(game, "aot")
    pick(game, name="aot")
    assert game.phase == "draw"
    artist = game.view(2, "seat0")
    assert artist["can_draw"] and artist["target"] == {"id": "mal:16498", "title": "Attack on Titan",
                                                       "alt": "Shingeki no Kyojin"}
    guesser = game.view(2, "seat1")
    assert guesser["can_guess"] and guesser["target"] is None and guesser["card"] is None
    assert "strokes" not in guesser and "strokes" in game.view(2)    # the phones get the drawing on their own


def test_wrong_guesses_show_their_title_but_a_right_one_only_a_check():
    game, _ = make_game()
    force_offer(game, "naruto")
    pick(game, name="naruto")
    assert guess(game, "seat1", "bleach", now=2)
    assert guess(game, "seat2", "shippuden", now=2)        # same franchise: right
    feed = game.view(3, "seat3")["feed"]
    assert feed == [{"name": "Player 1", "title": "Bleach", "place": None},
                    {"name": "Player 2", "title": None, "place": 1}]
    view = game.view(3, "seat2")
    assert view["own_place"] == 1 and not view["can_guess"]
    assert not guess(game, "seat2", "naruto", now=5)        # locked once you have it
    assert not guess(game, "seat0", "naruto", now=5)        # the artist doesn't guess


def test_guesses_are_real_anime_and_not_too_quick():
    game, _ = make_game()
    pick(game)
    assert not act(game, "seat1", 2, card="mal:404")
    assert guess(game, "seat1", "remote", now=2)
    assert not guess(game, "seat1", "bleach", now=2 + GUESS_GAP / 2)
    assert guess(game, "seat1", "bleach", now=2 + GUESS_GAP)


def test_the_same_wrong_guess_twice_shows_once():
    game, _ = make_game()
    force_offer(game, "naruto")
    pick(game, name="naruto")
    assert guess(game, "seat1", "bleach", now=2)
    assert guess(game, "seat1", "bleach", now=4)
    assert len(game.feed) == 1


def test_everyone_right_ends_the_drawing_early_and_scores():
    game, _ = make_game(players=5)
    force_offer(game, "naruto")
    pick(game, name="naruto")
    for index, key in enumerate(("seat3", "seat1", "seat2", "seat4")):
        assert guess(game, key, "naruto", now=10 + index)
    assert game.deadline == 13 + ALL_IN_SECONDS
    game.advance(game.deadline)
    assert game.phase == "result"
    # First +3, second +2, the rest +1; the artist gets +4 for the whole room.
    assert game.results == {"seat3": 3, "seat1": 2, "seat2": 1, "seat4": 1, "seat0": 4}
    view = game.view(20, "seat1")
    assert view["card"]["cover"] and view["playing"] == "mal:20"
    assert view["scoring"]["first"] == 3 and view["scoring"]["second"] == 2
    assert view["scoring"]["later"] == 1 and view["scoring"]["artist"] == 1
    assert view["scoring"]["share_tiers"].endswith("Over 75%: +4")


def test_placement_scoring_defaults_migrate_and_custom_scores_are_preserved():
    from _app_scripts.queue_round import fan_art

    try:
        fan_art.load_settings({"first": 2, "later": 1, "artist": 1, "version": 2})
        assert fan_art.settings_config()["first"] == 3 and fan_art.settings_config()["second"] == 2
        fan_art.load_settings({"first": 2, "second": 1, "version": fan_art.SETTINGS_VERSION})
        assert fan_art.settings_config()["first"] == 2 and fan_art.settings_config()["second"] == 1
    finally:
        fan_art.load_settings({})


def test_artist_rounds_up_and_nobody_right_scores_nothing():
    game, _ = make_game()
    force_offer(game, "bleach")
    pick(game, name="bleach")
    assert guess(game, "seat2", "bleach")
    game.advance(50)
    assert game.results == {"seat2": 3, "seat0": 2}     # one out of three guessers
    game.advance(60)
    game.advance(61)
    pick(game, now=62)
    assert ink(game, [STROKE]) and wrong_guess(game, "seat2", now=62)
    game.advance(63)
    assert game.phase == "result" and game.results == {}


def test_artist_share_counts_guessers_dealt_into_this_round():
    game, names = make_game(players=5)
    force_offer(game, "bleach")
    pick(game, name="bleach")
    assert guess(game, "seat1", "bleach", now=2)
    active = {key: name for key, name in names.items() if key != "seat4"}
    game.synchronize_players(active, 3)
    game.synchronize_players({**active, "late": "Late"}, 4)
    assert game.view(4)["guessing"] == 5
    game.advance(50)
    assert game.results == {"seat1": 3, "seat0": 1}
    assert game.turn_record()["guessers"] == 4


def test_artist_share_counts_late_arrivals_who_actually_guess():
    game, names = make_game(players=4)
    force_offer(game, "bleach")
    pick(game, name="bleach")
    game.synchronize_players({**names, "late": "Late", "passive": "Passive"}, 2)
    assert guess(game, "late", "naruto", now=3)
    for key in game.guessers()[:3]:
        assert guess(game, key, "bleach", now=3)
    game.advance(50)
    assert game.results[game.artist] == 3
    assert game.turn_record()["guessers"] == 4


def test_hints_show_blanks_at_half_time_then_letters():
    game, _ = make_game(draw=80)
    force_offer(game, "aot")
    pick(game, name="aot", now=0)
    game.tick(80 * HINT_BLANKS - 1)
    assert game.view(40, "seat1")["hint"] is None
    game.tick(80 * HINT_BLANKS)
    assert game.view(40, "seat1")["hint"] == "______ __ _____"
    game.tick(80 * HINT_LETTERS[0])
    first = game.view(60, "seat1")["hint"]
    assert sum(char not in "_ " for char in first) == 1
    game.tick(80 * HINT_LETTERS[1])
    second = game.view(70, "seat1")["hint"]
    assert sum(char not in "_ " for char in second) == 2
    assert all(a == b or a == "_" for a, b in zip(first, second))


def test_hints_can_be_turned_off():
    game, _ = make_game(hints=False)
    pick(game, now=0)
    game.tick(79)
    assert game.view(79, "seat1")["hint"] is None


def test_hint_text_keeps_spaces_and_punctuation():
    assert hint_text("Re:Zero 2", {0}) == "R_:____ _"


def test_strokes_undo_and_clear_and_what_a_phone_is_missing():
    game, _ = make_game()
    pick(game)
    assert not ink(game, [STROKE], key="seat1")         # only the artist draws
    assert ink(game, [STROKE, STROKE, STROKE])
    seen_ink, seen_count = game.ink, 3
    assert ink(game, ["u", [1, 0, 3, 500, 500]])
    assert len(game.strokes) == 3
    keep, add = game.ink_since(seen_ink, seen_count)
    assert keep == 2 and add == [[1, 0, 3, 500, 500]]
    assert ink(game, ["c"])
    assert game.strokes == [] and game.ink_since(seen_ink, seen_count) == (0, [])
    assert game.ink_since(0, 0) == (0, [])


def test_redo_restores_strokes_and_new_drawing_discards_redo_history():
    game, _ = make_game()
    pick(game)
    second = [1, 1, 2, 200, 200]
    assert ink(game, [STROKE, second])
    seen_ink, seen_count = game.ink, len(game.strokes)
    assert ink(game, ["u", "u", "r"])
    assert game.strokes == [STROKE] and game.redo_strokes == [second]
    assert ink(game, ["r"])
    assert game.strokes == [STROKE, second]
    assert game.ink_size == len(STROKE) + len(second)
    # A viewer who missed the undo and redo gets the replacement from the first changed stroke.
    assert game.ink_since(seen_ink, seen_count) == (0, [STROKE, second])
    assert ink(game, ["u", STROKE, "r"])
    assert game.strokes == [STROKE, STROKE] and not game.redo_strokes
    assert ink(game, ["u", "c", "r"])
    assert not game.strokes and not game.redo_strokes and game.ink_size == 0


def test_filled_shapes_are_closed_and_painted_inside():
    from PIL import Image

    from _app_scripts.queue_round.fan_art_stage import Sketch, COLORS

    shape = [6, FILL_SIZE, 10, 200, 200, 600, 0, 0, 600, -600, 0, 0, -600]
    assert stroke_problem(shape) is None
    assert stroke_problem(shape[:-2]) == "range"
    game, _ = make_game()
    pick(game)
    assert ink(game, [shape])
    assert game.strokes == [shape]
    layer = Image.new("RGB", (1000, 1000), "white")
    Sketch._paint(layer, shape, .5)
    assert layer.getpixel((500, 500)) == (255, 255, 255)
    Sketch._paint(layer, shape)
    assert layer.getpixel((500, 500)) == COLORS[6]
    assert layer.getpixel((100, 100)) == (255, 255, 255)


def test_bucket_regions_are_bounded_and_use_the_ordinary_undo_history():
    from _app_scripts.queue_round.fan_art_game import bucket_rectangles

    full = [6, BUCKET_SIZE, 0, 0, 0, CANVAS, CANVAS]
    assert stroke_problem(full) is None
    assert list(bucket_rectangles(full)) == [(0, 0, CANVAS, CANVAS)]
    assert stroke_problem([6, BUCKET_SIZE, 0, 0, 0, 1001, 1000]) == "range"
    assert stroke_problem([6, BUCKET_SIZE, 0, 999, 999, 2, 1]) == "range"
    assert stroke_problem([6, BUCKET_SIZE, 0, 0, 0, 0, 1]) == "range"
    assert stroke_problem([6, BUCKET_SIZE, 0, 0, 0]) == "shape"
    assert stroke_problem([6, BUCKET_SIZE, 1, 0, 0, 1, 1]) == "shape"
    # A mask can need more numbers than an ordinary brush stroke.
    striped = [6, BUCKET_SIZE, 0] + [number for y in range(800) for number in (0, y, 5, 1)]
    assert stroke_problem(striped) is None

    game, _ = make_game()
    pick(game)
    assert ink(game, [full])
    assert game.strokes == [full]
    assert ink(game, ["u"]) and not game.strokes
    assert game.redo_strokes == [full]
    assert ink(game, ["r"]) and game.strokes == [full]
    assert game.ink_size == len(full)


def test_bucket_paints_the_same_region_at_different_display_sizes():
    from PIL import Image

    from _app_scripts.queue_round.fan_art_stage import Sketch, COLORS

    region = [6, BUCKET_SIZE, 0, 200, 200, 600, 300, 300, 500, 400, 300]
    for side in (300, 1000, 1240):
        layer = Image.new("RGB", (side, side), "white")
        Sketch._paint(layer, region)
        assert layer.getpixel((round(side * .3), round(side * .3))) == COLORS[6]
        assert layer.getpixel((round(side * .5), round(side * .7))) == COLORS[6]
        assert layer.getpixel((round(side * .1), round(side * .1))) == (255, 255, 255)
        assert layer.getpixel((round(side * .2), round(side * .7))) == (255, 255, 255)


def test_the_canvas_fills_up():
    game, _ = make_game()
    pick(game)
    big = [0, 0, 10, 0, 0] + [1, 1] * 999
    while game.ink_size + len(big) <= MOST_INK:
        assert ink(game, [big])
    count = len(game.strokes)
    assert ink(game, [big]) and len(game.strokes) == count
    assert game.view(5, "seat0")["ink_full"]


def test_strokes_are_checked():
    assert stroke_problem(STROKE) is None
    assert stroke_problem([0, 1, 12, 100, 100, 5]) == "shape"
    assert stroke_problem([0, 1, 12, 100, 100.5]) == "numbers"
    assert stroke_problem([0, 1, 12, 100, True]) == "numbers"
    assert stroke_problem([14, 1, 12, 100, 100]) == "range"
    assert stroke_problem([0, 3, 12, 100, 100]) == "range"
    assert stroke_problem([0, 1, 12, CANVAS + 1, 100]) == "range"
    assert stroke_problem([0, 1, 12, 100, 100, CANVAS + 1, 0]) == "range"
    assert clean_ops(["u", "c", STROKE]) is not None
    assert clean_ops([]) is None and clean_ops(["x"]) is None and clean_ops("u") is None
    assert stroke_points(STROKE) == [(100, 100), (105, 105), (110, 105)]


def test_late_strokes_still_land_once_time_is_up():
    game, _ = make_game()
    pick(game, now=0)
    assert ink(game, [STROKE]) and game.deadline is not None
    assert game.submit(game.artist, {"game": game.id, "turn": game.turn, "phase": "draw", "kind": "ink",
                                     "ops": [STROKE]}, game.deadline + 0.01)
    assert len(game.strokes) == 2


def test_a_round_is_one_drawing_then_round_scores():
    game, _ = make_game(players=3)
    force_offer(game, "bleach")
    assert game.round_number() == 1
    pick(game, name="bleach", now=1)
    assert guess(game, "seat1", "bleach", now=2)
    game.advance(3)
    assert game.phase == "result" and game.round_number() == 1
    game.advance(4)
    assert game.phase == "recap" and game.timer_duration == RECAP_SECONDS and game.round_number() == 1
    standings = {player["name"]: player["round_points"] for player in game.view(4, "seat0")["standings"]}
    assert standings == {"Player 1": 3, "Player 0": 2, "Player 2": 0}
    game.advance(5)
    assert game.phase == "pick" and game.round_number() == 2


def test_everyone_draws_once_before_anyone_draws_again():
    game, _ = make_game(players=3)
    artists, now = [], 0
    for _turn in range(4):
        artists.append(game.artist)
        now = play_turn(game, now)
    assert artists == ["seat0", "seat1", "seat2", "seat0"]


def test_two_players_can_take_turns_drawing_and_guessing():
    game, names = make_game(players=1)
    assert game.phase == "lobby" and game.view(0, "seat0")["min_players"] == 2
    game.synchronize_players({**names, "seat1": "Player 1"}, 1)
    game.advance(1)
    game.advance(game.deadline)

    for artist, guesser in (("seat0", "seat1"), ("seat1", "seat0")):
        assert game.phase == "pick" and game.artist == artist and game.guessers() == [guesser]
        now = game.clock_start + 1
        answer = pick(game, now=now)
        assert act(game, artist, now, kind="ink", ops=[STROKE])
        assert act(game, guesser, now + 1, card=answer)
        assert game.deadline == now + 1 + ALL_IN_SECONDS
        game.advance(game.deadline)
        assert game.phase == "result" and game.results == {guesser: 3, artist: 4}
        game.advance(game.deadline)
        game.advance(game.deadline)

    assert game.rounds == 2 and game.artist == "seat0"
    assert [game.seats[key].score for key in ("seat0", "seat1")] == [7, 7]


def test_game_ends_after_its_rounds():
    game, _ = make_game(players=3, rounds=2)
    now = play_turn(game, 0)
    assert game.phase == "pick"
    pick(game, now=now + 1)
    assert ink(game, [STROKE]) and wrong_guess(game, game.guessers()[0], now + 1)
    game.advance(now + 2)
    game.advance(now + 3)
    assert game.phase == "recap" and game.view(now + 3, "seat0")["last_turn"]
    game.advance(now + 4)
    assert game.phase == "finished"


def test_reaching_the_target_ends_the_game_after_that_answer():
    game, _ = make_game(players=3, target=2, rounds=0)
    force_offer(game, "bleach")
    pick(game, name="bleach")
    assert guess(game, "seat1", "bleach")
    game.advance(50)
    game.advance(60)
    assert game.view(60, "seat1")["last_turn"]
    game.advance(70)
    assert game.phase == "finished"


def test_new_players_guess_now_then_get_their_turn_to_draw():
    game, names = make_game(players=3)
    pick(game)
    game.synchronize_players({**names, "late": "Late"}, 2)
    assert guess(game, "late", "naruto")
    assert ink(game, [STROKE]) and wrong_guess(game, "seat1", now=2)
    game.advance(3)
    game.advance(4)
    game.advance(5)
    assert "late" in game.round_players
    order, now = [game.artist], 5
    for _turn in range(3):
        now = play_turn(game, now)
        order.append(game.artist)
    assert order[:3] == ["seat1", "seat2", "late"]


def test_artist_sitting_out_while_choosing_passes_the_turn_on():
    game, _ = make_game()
    assert game.sit_out("seat0", True, 2)
    assert game.phase == "pick" and game.artist == "seat1"


def test_artist_leaving_mid_drawing_ends_it_and_scores_who_had_it():
    game, names = make_game()
    force_offer(game, "bleach")
    pick(game, name="bleach")
    assert guess(game, "seat1", "bleach", now=3)
    game.synchronize_players({key: name for key, name in names.items() if key != "seat0"}, 4)
    game.tick(4)
    assert game.phase == "draw"         # a dropped connection gets a moment to come back
    game.tick(4 + ARTIST_GRACE)
    assert game.phase == "result" and game.results == {"seat1": 3, "seat0": 2}
    assert "artist left" in game.status


def test_artist_reconnecting_in_time_keeps_drawing():
    game, names = make_game()
    pick(game)
    game.synchronize_players({key: name for key, name in names.items() if key != "seat0"}, 4)
    game.tick(4)
    game.synchronize_players(names, 5)
    game.tick(4 + ARTIST_GRACE + 1)
    assert game.phase == "draw"


def test_the_artist_can_only_choose_one_of_the_offers():
    game, _ = make_game()
    assert not act(game, "seat0", 1, card=ANIME["shippuden"].id)       # an anime from the search
    assert not act(game, "seat0", 1, choice="3")
    assert game.phase == "pick"


def test_time_running_out_on_the_choice_skips_the_round():
    game, _ = make_game()
    game.advance(30)
    assert game.phase == "pick" and game.artist == "seat1" and game.rounds == 0 and game.card is None
    assert game.view(30)["skipped"] == "Round skipped: Player 0 didn’t choose an anime."
    assert "seat0" in game.drawn            # their go this time round the table
    pick(game, now=31)
    assert game.view(31)["skipped"] == ""


def test_a_drawing_nobody_plays_is_skipped():
    game, _ = make_game()
    pick(game)
    game.advance(10)                        # nothing drawn
    assert game.phase == "pick" and game.artist == "seat1" and game.rounds == 0
    assert game.view(10)["skipped"] == "Round skipped: Player 0 didn’t draw anything."
    pick(game, now=11)
    assert ink(game, [STROKE])
    game.advance(20)                        # drawn, but nobody guessed
    assert game.phase == "pick" and game.artist == "seat2" and game.rounds == 0 and game.results == {}
    assert game.view(20)["skipped"] == "Round skipped: nobody guessed."
    pick(game, now=21)                      # nothing drawn, but a right guess (from the hint) counts
    assert guess(game, "seat0", next(name for name, anime in ANIME.items() if anime.id == game.card), now=22)
    game.advance(30)
    assert game.phase == "result" and game.rounds == 1


def test_host_can_hand_the_artist_role_on_while_choosing():
    game, _ = make_game()
    before = list(game.offers)
    request = {"game": game.id, "turn": game.turn, "phase": "pick", "role_revision": 0, "seat": 2}
    assert game.assign_turn(request, 1)
    assert game.artist == "seat2" and game.offers != before
    assert game.view(1, "seat2")["can_pick"] and not game.view(1, "seat0")["can_pick"]


def test_scoreboard_marks_and_badge():
    game, _ = make_game()
    assert game.phase_status() == ({"Player 0"}, set())
    assert game.badge_name() == "Player 0"
    force_offer(game, "bleach")
    pick(game, name="bleach")
    guess(game, "seat2", "bleach")
    assert game.phase_status() == ({"Player 1", "Player 2", "Player 3"}, {"Player 2"})


def test_turn_record_for_the_session_log():
    game, _ = make_game()
    force_offer(game, "bleach")
    pick(game, name="bleach")
    guess(game, "seat1", "naruto", now=2)
    guess(game, "seat2", "bleach", now=2)
    ink(game, [STROKE])
    assert game.turn_record() is None
    game.advance(50)
    record = game.turn_record()
    assert record["anime"]["title"] == "Bleach" and record["artist"] == "Player 0"
    assert record["right"] == ["Player 2"] and record["wrong"] == 1 and record["strokes"] == 1
    assert record["points"] == {"Player 2": 3, "Player 0": 2} and "filename" not in record
    assert record["guessers"] == 3


def test_finishing_mid_drawing_keeps_the_right_guesses():
    game, _ = make_game()
    force_offer(game, "bleach")
    pick(game, name="bleach")
    guess(game, "seat1", "bleach")
    game.finish(5)
    assert game.phase == "finished" and game.seats["seat1"].score == 3


def make_stage(monkeypatch, size=(1920, 1080)):
    from types import SimpleNamespace
    from PIL import Image
    from _app_scripts.playback import osd_text
    from _app_scripts.queue_round import party_stage
    from _app_scripts.queue_round.fan_art_stage import Stage

    labels = {}
    monkeypatch.setattr(osd_text, "set_countdown", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(osd_text, "set_floating_text", lambda name, value, **_kwargs: labels.__setitem__(name, value))
    monkeypatch.setattr(osd_text, "osd_command", lambda *_args: None)
    monkeypatch.setattr(party_stage, "_fetch_cover", lambda _url: party_stage.Art(Image.new("RGBA", (70, 100), "red")))
    frames = []
    from mpv_fake import Player as FakeMpv
    backend = FakeMpv(frames)
    return Stage(SimpleNamespace(_p=backend, get_osd_size=lambda: size)), frames, labels


def test_every_phase_renders_and_the_header_spells_out_the_hint(monkeypatch):
    stage, frames, labels = make_stage(monkeypatch)
    game, _ = make_game(players=4, start=False)
    stage.render(game.view(0), 0, game.revision)
    game.advance(0)
    game.advance(0)
    stage.render(game.view(1), 1, game.revision)
    assert labels[stage.INFO] == "PLAYER 0 IS CHOOSING WHAT TO DRAW"
    force_offer(game, "aot")
    pick(game, name="aot", now=1)
    ink(game, [STROKE, [6, 2, 5, 500, 500, 100, 100]])
    guess(game, "seat1", "bleach", now=2)
    game.tick(45)
    stage.render(game.view(45), 45, game.revision)
    assert labels[stage.HEADER].replace("\\h", " ") == "_ _ _ _ _ _   _ _   _ _ _ _ _"
    assert labels[stage.INFO] == "GUESS THE ANIME · 0/3 GOT IT"
    game.advance(90)
    stage.render(game.view(90), 90, game.revision)
    assert labels[stage.HEADER] == "THE ANSWER" and stage.hitboxes
    game.finish(100)
    stage.render(game.view(100), 100, game.revision)
    assert len(frames) == 5 and all(frame.size == (1920, 1080) for frame in frames)


def test_strokes_draw_in_by_the_board_clock_and_an_undo_repaints(monkeypatch):
    stage, frames, _labels = make_stage(monkeypatch)
    game, _ = make_game()
    pick(game, now=0)
    red = [6, 2, 10, 100, 500, 800, 0]      # a thick red line across the middle, taking a second
    ink(game, [red])
    stage.render(game.view(0), 0, game.revision)
    stage.render(game.view(0.5), 0.5, game.revision)
    half = frames[-1]
    stage.render(game.view(2), 2, game.revision)
    whole = frames[-1]

    def red_pixels(frame):
        return sum(1 for pixel in frame.getdata() if pixel[0] > 200 and pixel[1] < 90 and pixel[2] < 90)

    assert 0 < red_pixels(half) < red_pixels(whole)
    stage.render(game.view(3), 3, game.revision)
    count = len(frames)
    stage.render(game.view(3.5), 3.5, game.revision)
    assert len(frames) == count         # nothing drawing in: no repaint
    ink(game, ["u"])
    stage.render(game.view(4), 4, game.revision)
    assert red_pixels(frames[-1]) == 0


def relay(monkeypatch, connections, polling=(), watching=None):
    """A session with only its relay (no board or player): the messages it sends land in the list returned."""
    from _app_scripts.queue_round import fan_art

    sent = []
    monkeypatch.setattr(fan_art.web_server, "push_party_ink", lambda payload, sid: sent.append((sid, payload)))
    monkeypatch.setattr(fan_art.web_server, "party_polling", lambda sid: sid in polling)
    watching = set(connections) if watching is None else watching
    monkeypatch.setattr(fan_art.web_server, "party_ink_watching", lambda sid: sid in watching)
    session = object.__new__(fan_art.Session)
    game, _ = make_game()
    session.game, session.ink_sent, session.connections = game, {}, connections
    return session, game, sent


def sends(sent):
    return sorted((sid, payload["keep"], len(payload["strokes"])) for sid, payload in sent)


def test_relay_sends_each_phone_only_the_strokes_it_is_missing(monkeypatch):
    from _app_scripts.queue_round import fan_art

    session, game, sent = relay(monkeypatch, {"artist": ("seat0", "Player 0"), "quick": ("seat1", "Player 1"),
                                              "slow": ("seat2", "Player 2")}, polling={"slow"},
                                  watching={"quick", "slow", "new"})
    pick(game, now=0)
    session._relay_ink(0)
    # Nothing's drawn yet, but each page hears the turn's drawing has begun: it paints what it's sent first at once.
    assert sends(sent) == [("artist", 0, 0), ("quick", 0, 0), ("slow", 0, 0)]
    sent.clear()
    ink(game, [STROKE])
    session._relay_ink(1)
    assert [sid for sid, _payload in sent] == ["quick"]    # the artist's phone drew it; the slow one waits
    sent.clear()
    ink(game, [STROKE])
    session._relay_ink(1 + fan_art.LIVE_PACE / 2)
    assert sent == []                   # batched a moment
    session._relay_ink(1 + fan_art.LIVE_PACE)
    assert [(sid, payload["keep"], len(payload["strokes"])) for sid, payload in sent] == [("quick", 1, 1)]
    sent.clear()
    ink(game, ["u"])
    session._relay_ink(fan_art.POLL_PACE)
    # The quick phone drops the stroke that was undone; the slow one gets its first batch, without it.
    assert sorted((sid, payload["keep"], len(payload["strokes"])) for sid, payload in sent) == [
        ("quick", 1, 0), ("slow", 0, 1)]
    sent.clear()
    session.connections["new"] = ("seat3", "Player 3")      # a phone that just connected gets the lot
    session._relay_ink(5)
    assert [(sid, payload["keep"], len(payload["strokes"])) for sid, payload in sent] == [("new", 0, 1)]


def test_reconnecting_artist_gets_redo_history_privately(monkeypatch):
    session, game, sent = relay(monkeypatch, {"artist": ("seat0", "Player 0"),
                                              "viewer": ("seat1", "Player 1")})
    pick(game)
    assert ink(game, [STROKE, "u"])
    session._relay_ink(1)
    payloads = dict(sent)
    assert payloads["artist"]["redo"] == [STROKE]
    assert "redo" not in payloads["viewer"]
    assert ink(game, ["r"])
    sent.clear()
    session._relay_ink(5)
    assert dict(sent)["viewer"]["strokes"] == [STROKE]


def test_only_the_artist_and_pages_showing_the_drawing_get_it(monkeypatch):
    watching = set()
    session, game, sent = relay(monkeypatch, {"artist": ("seat0", "Player 0"), "closed": ("seat1", "Player 1"),
                                              "opens": ("seat2", "Player 2")}, watching=watching)
    pick(game, now=0)
    ink(game, [STROKE, STROKE])
    session._relay_ink(1)
    assert sends(sent) == [("artist", 0, 2)]    # the artist's page (after a reload, say); it's on the TV for the rest
    sent.clear()
    watching.add("opens")
    session._relay_ink(1.1)
    assert sends(sent) == [("opens", 0, 2)]     # opening it brings the whole drawing at once
    sent.clear()
    watching.discard("opens")
    ink(game, ["u"])
    ink(game, [STROKE, STROKE])
    session._relay_ink(5)
    assert sent == []                           # closed again: nothing
    watching.add("opens")
    session._relay_ink(5.1)
    assert sends(sent) == [("opens", 0, 3)]     # all of it, from the start: it missed an undo while closed
    sent.clear()
    assert wrong_guess(game, "seat1", now=5.2)
    game.advance(game.deadline)                 # the answer: the drawing's still there for a page that opens it
    watching.add("closed")
    session._relay_ink(game.deadline)
    assert sends(sent) == [("closed", 0, 3)]


def test_the_hint_keeps_its_gaps_between_words_on_the_tv():
    from _app_scripts.playback import osd_text
    from _app_scripts.queue_round.fan_art_stage import spaced

    hint = spaced(hint_text("Attack on Titan", {7}))
    assert hint.replace("\\h", " ") == "_ _ _ _ _ _   o _   _ _ _ _ _"
    # The header wraps at plain spaces and squeezes each run of them to one: the gaps between words survive it...
    assert osd_text._ass_wrap_text(hint, 40, 10_000) == [hint]
    # ...and a line only breaks between words.
    lines = osd_text._ass_wrap_text(spaced(hint_text("That Time I Got Reincarnated as a Slime", set())), 40, 900)
    assert len(lines) > 1
    assert [word for line in lines for word in line.replace("\\h", "").split()] == [
        "____", "____", "_", "___", "____________", "__", "_", "_____"]
    # A hard space measures as a space, so the label is sized for what shows.
    title = spaced(hint_text("That Time I Got Reincarnated as a Slime", set()))
    assert (osd_text._fit_floating_text(title, 1920, 1080, 80, .7, False)[0]
            == osd_text._fit_floating_text(title.replace("\\h", " "), 1920, 1080, 80, .7, False)[0])


def test_the_artist_can_reroll_once_a_round_for_anime_from_other_franchises():
    game, _ = make_game(players=3)
    old = list(game.offers)
    old_franchises = set().union(*(game.cards[offer].franchises for offer in old))
    assert game.view(1, "seat0")["can_reroll"] and not game.view(1, "seat1")["can_reroll"]
    assert act(game, "seat0", 2, choice="reroll", deal=0)
    assert game.offers and not set(game.offers) & set(old)
    assert not set().union(*(game.cards[offer].franchises for offer in game.offers)) & old_franchises
    assert not game.view(2, "seat0")["can_reroll"] and not act(game, "seat0", 2, choice="reroll")
    assert not act(game, "seat0", 2, choice="0", deal=0)            # tapped on the old ones: doesn't land
    assert act(game, "seat0", 2, choice="0", deal=1) and game.card == game.offers[0]


def test_a_late_reroll_leaves_time_to_choose_and_it_can_be_turned_off():
    game, _ = make_game()
    assert act(game, "seat0", 18, choice="reroll")
    assert game.remaining(18) == 10
    game, _ = make_game(reroll=False)
    assert not game.view(1, "seat0")["can_reroll"] and not act(game, "seat0", choice="reroll")


def team_game(teams, players=4, **settings):
    game, names = make_game(players, start=False, **settings)
    game.set_teams(teams, sorted(set(teams.values())), True)
    game.advance(0)
    game.advance(0)
    return game, names


def test_teams_only_the_artists_team_guesses_and_the_first_right_guess_ends_it():
    game, _names = team_game({"seat0": "A", "seat1": "A", "seat2": "B", "seat3": "B"})
    artist = game.artist
    mate = next(key for key in game.rotation if key != artist and game.teams[key] == game.teams[artist])
    rival = next(key for key in game.rotation if game.teams[key] != game.teams[artist])
    assert game.guessers() == [mate]
    view = game.view(1, rival)
    assert view["role"] is None and view["team_play"] and view["turn_team"] == game.teams[artist]
    assert not view["plays_turn"]
    card_id = pick(game, now=1)
    name = next(key for key, anime in ANIME.items() if anime.id == card_id)
    assert not guess(game, rival, name, now=3)          # not their team's turn
    assert guess(game, mate, name, now=10)
    assert game.phase == "result" and game.solved_in is not None
    first = game.settings.first
    assert game.results == {mate: first, artist: first}
    assert game.view(11, mate)["solved_in"] == round(game.solved_in)


def test_teams_artists_go_team_by_team_and_the_game_ends_with_turns_even():
    game, _names = team_game({"seat0": "A", "seat1": "A", "seat2": "A", "seat3": "B", "seat4": "B"}, players=5,
                             rounds=3)
    teams, now = [], 0
    while game.phase != "finished":
        teams.append(game.teams[game.artist])
        now = play_turn(game, now) + 1      # ...on to the next turn
    assert teams == ["A", "B", "A", "B"]       # three rounds, then one more so both teams had as many


def test_teams_a_team_of_one_draws_for_every_team():
    game, _names = team_game({"seat0": "A", "seat1": "B", "seat2": "B", "seat3": "B"})
    if game.teams[game.artist] != "A":
        play_turn(game, 0)
    assert game.artist == "seat0" and game.open_turn
    assert sorted(game.guessers()) == ["seat1", "seat2", "seat3"]
