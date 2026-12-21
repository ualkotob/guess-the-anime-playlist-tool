import random
from collections import Counter

from _app_scripts.queue_round import cash_out_deck as D
from _app_scripts.queue_round.cash_out_deck import Card, Category, Pool
from _app_scripts.queue_round.cash_out_game import END_SECONDS, INTRO_SECONDS, LEAVE, STAY, Game, Settings
from _app_scripts.queue_round.party_game import ALL_IN_SECONDS, RECAP_SECONDS, START_SECONDS


def card(index, year=2016, tier=None, title=None, genres=("Action",), kind="TV", score=7.0, episodes=12,
         source="manga", studios=("Madhouse",), franchise=None):
    return Card(f"mal:{index}", title or f"Anime {index}", f"https://example.com/{index}.png",
                franchise or f"series:{index}", index % 3 if tier is None else tier, year, score, episodes, kind,
                source, studios, frozenset(genres), (title or f"Anime {index}",), (f"anime{index}-OP1.webm",),
                f"anime{index}-OP1.webm")


def collection(count=150):
    """Years 2013-2019, sources and studios mixed, so plenty of categories have enough on both sides."""
    return [card(index, year=2013 + index % 7, score=6.0 + (index % 25) / 10, episodes=(12, 13, 24, 25)[index % 4],
                 source=("manga", "novel", "original", "game")[index % 4],
                 studios=(("Madhouse",), ("Bones",), ("Sunrise",))[index % 3]) for index in range(count)]


def make_game(players=4, start=True, seed=3, cards=None, need=5, past=None, **settings):
    pool = Pool(cards or collection(), need=need)
    game = Game(pool, Settings(**settings), rng=random.Random(seed), past=past)
    names = {f"seat{i}": f"Player {i}" for i in range(players)}
    game.synchronize_players(names, 0)
    if start:
        game.advance(0)         # the host starts: the countdown
        game.advance(START_SECONDS)
    return game, names


def rig(game, covers):
    """Replace the round's deck with known covers: (coins, fits) each, on the pool's first anime."""
    ids = [card_id for card_id in game.cards][:len(covers)]
    game.covers = [(card_id, coins, fits) for card_id, (coins, fits) in zip(ids, covers)]


def act(game, key, choice, now=1):
    return game.submit(key, {"game": game.id, "turn": game.turn, "phase": game.phase, "deal": game.deal,
                             "choice": choice}, now)


def to_decide(game, now=10):
    assert game.phase == "intro"
    game.advance(now)
    assert game.phase == "decide"


def resolve(game, choices=None, now=None):
    """Everyone's choices for the cover up now, then time's up: the verdict."""
    for key, choice in (choices or {}).items():
        assert act(game, key, choice, game.deadline - .5)
    game.advance(game.deadline)
    assert game.phase == "verdict"


# ── the deck ──────────────────────────────────────────────────────────────
def test_a_round_opens_on_its_category_and_a_deck_of_fits_and_misfits():
    game, _ = make_game(fits=12, misfits=5)
    assert game.phase == "intro" and game.timer_duration == INTRO_SECONDS
    assert len(game.covers) == 17
    verdicts = [game.category.test(game.cards[card_id]) for card_id, _coins, _fits in game.covers]
    assert verdicts.count(True) == 12 and verdicts.count(False) == 5
    assert all(game.category.test(game.cards[card_id]) is fits for card_id, _coins, fits in game.covers)
    assert len({game.cards[card_id].franchise for card_id, _coins, _fits in game.covers}) == 17


def test_every_cover_carries_coins_whether_it_fits_or_not():
    game, _ = make_game(fits=20, misfits=8)
    assert all(coins in D.VALUES for _card, coins, _fits in game.covers)
    misfit_coins = [coins for _card, coins, fits in game.covers if not fits]
    assert max(misfit_coins) > min(D.VALUES)       # not always the small ones


def test_a_year_category_only_deals_anime_a_couple_of_years_either_side():
    year = Category("year:2016", "year", "year", 2016, "AIRED IN 2016")
    pool = Pool(collection(), need=5)
    deal = D.deal(pool, year, 10, 6, random.Random(1))
    years = [pool.by_id[card_id].year for card_id, _coins, _fits in deal.covers]
    assert all(abs(value - 2016) <= D.YEAR_SPREAD for value in years)
    assert years.count(2016) == 10


def test_a_title_that_gives_the_category_away_is_never_dealt_for_it():
    cards = collection() + [card(500 + index, year=2016, title=f"Pretty Cure 2016 Movie {index}") for index in range(20)]
    year = Category("year:2016", "year", "year", 2016, "AIRED IN 2016")
    for seed in range(5):
        deal = D.deal(Pool(cards, need=5), year, 15, 6, random.Random(seed))
        assert not any(card_id.startswith("mal:5") and int(card_id[4:]) >= 500 for card_id, _c, _f in deal.covers)


def test_a_misfit_is_matched_to_a_fitting_anime_like_it():
    fits = [card(index, year=2016, tier=0, genres=("Romance",), source="original") for index in range(4)]
    near = [card(10 + index, year=2015, tier=0, genres=("Romance",), source="manga") for index in range(4)]
    far = [card(20 + index, year=2001, tier=2, genres=("Mecha",), source="manga") for index in range(20)]
    original = Category("source:original", "source", "source", "original", "AN ORIGINAL ANIME")
    deal = D.deal(Pool(fits + near + far, need=1), original, 4, 4, random.Random(2))
    misfits = {card_id for card_id, _coins, fits_it in deal.covers if not fits_it}
    assert misfits == {near_card.id for near_card in near}


def test_categories_need_enough_anime_on_both_sides():
    cards = [card(index, year=2016) for index in range(40)] + [card(100 + index, year=2015) for index in range(3)]
    keys = {category.key for category in Pool(cards, need=10).categories}
    assert "year:2016" not in keys      # only three that don't fit


def test_hentai_stays_out_unless_the_playlist_has_it(monkeypatch):
    from _app_scripts.file.metadata import metadata_display

    monkeypatch.setattr(metadata_display, "get_display_title", lambda data: data["title"])
    monkeypatch.setattr(metadata_display, "series_list", lambda data, fallback_title=False: [data["title"]])
    metadata = {"1": {"title": "Fine", "type": "TV", "cover": "https://x/1.jpg", "genres": ["Action"]},
                "2": {"title": "Adult", "type": "TV", "cover": "https://x/2.jpg", "genres": ["Hentai"]},
                "3": {"title": "No theme", "type": "TV", "cover": "https://x/3.jpg", "genres": []}}
    themes = lambda key: () if key == "3" else (f"{key}-OP1.webm",)
    ranges = [(1, 250), (251, 1000), (1001, float("inf"))]
    assert {c.id for c in D.collection(metadata, set(), ranges, themes)} == {"mal:1"}
    assert {c.id for c in D.collection(metadata, {"mal:2"}, ranges, themes)} == {"mal:1", "mal:2"}


def test_the_category_kinds_take_turns_never_the_same_twice_running():
    game, _ = make_game(seed=5, start=False)
    seen = []
    for _ in range(12):
        seen.append(game._next_category().group)
        game.category = next(c for c in game.pool.categories if c.group == seen[-1])
    assert all(a != b for a, b in zip(seen, seen[1:]))
    kinds = {category.group for category in game.pool.categories}
    assert set(seen[:len(kinds)]) == kinds


# ── choosing ──────────────────────────────────────────────────────────────
def test_choices_change_until_times_up_and_everyone_in_cuts_the_clock():
    game, names = make_game(decide=15)
    to_decide(game)
    assert game.timer_duration == 15
    assert act(game, "seat0", LEAVE) and act(game, "seat0", STAY)
    assert game.choices["seat0"] == STAY
    for key in ("seat1", "seat2"):
        act(game, key, STAY)
    assert game.deadline > game._clock(11) + ALL_IN_SECONDS
    act(game, "seat3", LEAVE, now=12)
    assert game.deadline == 12 + ALL_IN_SECONDS
    assert act(game, "seat3", STAY, now=13)       # still changeable in the last seconds


def test_a_tap_on_the_last_cover_doesnt_land_on_the_next():
    game, _ = make_game()
    rig(game, [(5, True), (7, True), (3, True)])
    to_decide(game)
    resolve(game)
    game.advance(60)
    assert game.phase == "decide" and game.index == 1
    stale = {"game": game.id, "turn": game.turn, "phase": "decide", "deal": game.deal - 1, "choice": LEAVE}
    assert not game.submit("seat0", stale, 61)


def test_no_choice_stays_in_and_an_away_player_cashes_out():
    game, names = make_game()
    rig(game, [(9, True), (4, True)])
    to_decide(game)
    game.synchronize_players({key: name for key, name in names.items() if key != "seat3"}, 20)
    resolve(game)
    tile = game.path[-1]
    assert set(tile.stayers) == {"seat0", "seat1", "seat2"} and tile.leavers == ("seat3",)
    assert game.pouch["seat0"] == 3


# ── coins ─────────────────────────────────────────────────────────────────
def test_a_fit_shares_its_coins_and_leaves_the_rest_on_the_path():
    game, _ = make_game()
    rig(game, [(11, True), (2, True), (5, True)])
    to_decide(game)
    resolve(game)
    tile = game.path[-1]
    assert tile.each == 2 and tile.left == 3
    assert all(game.pouch[key] == 2 for key in ("seat0", "seat1", "seat2", "seat3"))


def test_cashing_out_banks_your_coins_and_shares_the_path():
    game, _ = make_game()
    rig(game, [(11, True), (3, True), (5, True), (7, True)])
    to_decide(game)
    resolve(game)                       # 2 each, 3 left on the path
    game.advance(60)
    resolve(game, {"seat0": LEAVE, "seat1": LEAVE}, now=80)     # they split the 3: one each, one stays
    tile = game.path[-1]
    assert tile.leavers == ("seat0", "seat1") and tile.taken == 1
    assert game.chest["seat0"] == 3 and game.pouch["seat0"] == 0
    assert tile.each == 1 and tile.left == 1                    # the 3 coins shared by the two still in
    assert sum(old.left for old in game.path) == 2              # 1 left over from the split, 1 from this one
    assert game.in_play == {"seat2", "seat3"}


def test_strikes_build_up_and_the_last_one_busts_everyone_still_in():
    game, _ = make_game(strikes=2)
    rig(game, [(10, True), (5, False), (7, True), (4, False), (9, True)])
    to_decide(game)
    resolve(game)                           # 10: 2 each, 2 left
    game.advance(60)
    resolve(game, now=80)
    assert game.strikes == 1 and game.path[-1].strike == 1 and game.outcome is None
    game.advance(90)
    resolve(game, {"seat0": LEAVE}, now=110)        # seat0 banks 2 and takes the 2 on the path
    assert game.chest["seat0"] == 4
    game.advance(120)
    resolve(game, now=140)
    tile = game.path[-1]
    assert tile.bust and game.outcome == "bust"
    assert dict(tile.lost) == {"seat1": 4, "seat2": 4, "seat3": 4}
    assert game.busted == {"seat1", "seat2", "seat3"} and not game.pouch["seat1"]


def test_cash_outs_are_public_before_the_payout():
    game, _ = make_game()
    rig(game, [(11, True), (9, True)])
    to_decide(game)
    resolve(game)
    game.advance(60)
    resolve(game, {"seat0": LEAVE}, now=80)

    started = game.clock_start
    before = game.view(started, "seat1")
    assert before["current"]["cash_out"] == {"leavers": ["Player 0"], "taken": 3, "picked": [[0, 3]]}
    assert "verdict" not in before["current"]
    assert before["own"]["pouch"] == 2 and before["on_path"] == 0
    assert game.view(started, "seat0")["own"]["chest"] == 5

    revision = game.revision
    game.tick(started + game.verdict_delay + .01)
    assert game.revision > revision
    after = game.view(started + 2, "seat1")
    assert after["current"]["verdict"]["fits"] and after["own"]["pouch"] == 5


def test_bust_and_info_stay_hidden_until_the_pause_aware_verdict():
    from _app_scripts.queue_round.cash_out import Session

    game, _ = make_game(strikes=1)
    rig(game, [(11, True), (9, False)])
    to_decide(game)
    resolve(game)
    game.advance(60)
    resolve(game, {"seat0": LEAVE}, now=80)
    session = Session.__new__(Session)

    game.pause(game.clock_start + .2)
    game.tick(90)
    hidden = game.view(90, "seat1")
    assert hidden["strikes"] == 0 and hidden["outcome"] is None and hidden["covers_seen"] == 1
    assert hidden["own"] == {"status": "in", "pouch": 2, "chest": 0}
    assert "verdict" not in hidden["current"] and session._info_card(hidden) is None

    game.pause(90)
    game.tick(92)
    revealed = game.view(92, "seat1")
    assert revealed["strikes"] == 1 and revealed["outcome"] == "bust"
    assert revealed["own"] == {"status": "bust", "pouch": 0, "chest": 0}
    assert session._info_card(revealed) == revealed["current"]["id"]


def test_the_round_ends_when_everyone_has_cashed_out():
    game, _ = make_game()
    rig(game, [(8, True), (5, True), (3, True)])
    to_decide(game)
    resolve(game, {key: LEAVE for key in ("seat0", "seat1", "seat2", "seat3")})
    assert game.outcome == "out"
    game.advance(60)
    assert game.phase == "end" and game.timer_duration == END_SECONDS


def test_the_deck_running_out_banks_everyone_still_in():
    game, _ = make_game()
    rig(game, [(8, True), (12, True)])
    to_decide(game)
    resolve(game, {"seat0": LEAVE})     # nothing to bank yet
    game.advance(60)
    resolve(game, now=80)
    assert game.outcome == "deck"
    game.advance(90)
    assert game.phase == "end"
    assert [game.chest[key] for key in ("seat0", "seat1", "seat2", "seat3")] == [0, 6, 6, 6]


# ── places ────────────────────────────────────────────────────────────────
def test_the_places_score_ties_share_and_no_coins_scores_nothing():
    game, names = make_game(players=5)
    rig(game, [(1, True)])
    to_decide(game)
    resolve(game)
    game.chest.update({"seat0": 9, "seat1": 9, "seat2": 4, "seat3": 1})
    game.in_play = set()
    game.advance(60)
    assert game.phase == "end"
    points = {key: earned for key, _coins, _place, earned in game.places}
    assert points == {"seat0": 3, "seat1": 3, "seat2": 1, "seat3": 0, "seat4": 0}
    assert {seat.name: seat.score for seat in game.seats.values()}["Player 0"] == 3
    assert ("Player 2", 1) in game.awards
    game.advance(70)
    assert game.phase == "recap" and game.timer_duration == RECAP_SECONDS


def test_a_round_counts_once_its_over_and_the_limit_ends_the_game():
    game, _ = make_game(rounds=1)
    rig(game, [(5, True)])
    assert game.round_number() == 1 and game.rounds == 0
    to_decide(game)
    resolve(game)
    game.advance(60)
    assert game.rounds == 1 and game.round_number() == 1
    game.advance(70)
    game.advance(80)
    assert game.phase == "finished"


def test_a_player_can_join_before_first_decision_but_not_after():
    game, names = make_game()
    rig(game, [(5, True), (6, True)])
    to_decide(game)
    game.synchronize_players({**names, "late": "Late"}, 11)
    assert "late" in game.round_players and "late" in game.in_play
    view = game.view(12, "late")
    assert not view["joined_late"] and view["can_choose"]
    resolve(game)
    game.advance(60)
    game.synchronize_players({**names, "late": "Late", "later": "Later"}, 61)
    assert game.view(61, "later")["joined_late"] and not game.view(61, "later")["can_choose"]


def test_the_player_page_view_leaves_the_path_to_the_screen():
    game, _ = make_game()
    rig(game, [(5, True), (6, True)])
    to_decide(game)
    resolve(game)
    game.advance(60)
    assert len(game.view(61)["path"]) == 1
    page = game.view(61, "seat0")
    assert page["path"] == [] and page["covers_seen"] == 1
    assert page["current"]["coins"] == 6 and page["can_choose"] and page["own"]["pouch"] == 1


def test_the_session_log_records_each_round():
    game, _ = make_game()
    rig(game, [(5, True), (7, False)])
    to_decide(game)
    resolve(game, {"seat0": LEAVE, "seat1": LEAVE, "seat2": LEAVE, "seat3": LEAVE})
    game.advance(60)
    record = game.turn_record()
    assert record["outcome"] == "out" and record["covers"][0]["coins"] == 5
    assert "filename" not in record


def test_from_seven_players_the_rest_of_the_top_half_scores_as_much_as_third():
    assert [Game.paid_places(players) for players in (3, 4, 6, 7, 8, 9, 10)] == [3, 3, 3, 4, 4, 5, 5]
    game, names = make_game(players=8)
    rig(game, [(1, True)])
    to_decide(game)
    resolve(game)
    game.chest.update({"seat0": 12, "seat1": 9, "seat2": 7, "seat3": 5, "seat4": 4, "seat5": 4, "seat6": 2})
    game.in_play = set()
    game.advance(60)
    assert game.phase == "end"
    points = {key: earned for key, _coins, _place, earned in game.places}
    assert points == {"seat0": 3, "seat1": 2, "seat2": 1, "seat3": 1, "seat4": 0, "seat5": 0, "seat6": 0, "seat7": 0}


def test_a_tie_on_the_top_halfs_last_place_all_score():
    game, names = make_game(players=8)
    rig(game, [(1, True)])
    to_decide(game)
    resolve(game)
    game.chest.update({"seat0": 12, "seat1": 9, "seat2": 7, "seat3": 5, "seat4": 5, "seat5": 4})
    game.in_play = set()
    game.advance(60)
    points = {key: earned for key, _coins, _place, earned in game.places}
    assert points["seat3"] == points["seat4"] == 1 and points["seat5"] == 0


def test_cashing_out_records_which_anime_on_the_path_the_coins_came_off():
    game, names = make_game(players=4)
    rig(game, [(7, True), (6, True), (5, True)])
    to_decide(game)
    resolve(game, {key: STAY for key in names})         # 7 among 4: 1 each, 3 left on the first
    game.advance(game.deadline)
    resolve(game, {key: STAY for key in names})         # 6 among 4: 1 each, 2 left on the second
    assert [tile.left for tile in game.path] == [3, 2]
    game.advance(game.deadline)
    resolve(game, {"seat0": LEAVE, "seat1": LEAVE, "seat2": STAY, "seat3": STAY})
    tile = game.path[-1]
    assert tile.taken == 2 and tile.picked == ((0, 3), (1, 1))      # 4 picked up, oldest first; 1 stays
    assert [old.left for old in game.path[:2]] == [0, 1]
    cash_out = game.view(game.clock_start + .1)["current"]["cash_out"]
    assert cash_out["picked"] == [[0, 3], [1, 1]] and cash_out["taken"] == 2
