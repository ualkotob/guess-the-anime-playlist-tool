import random
from types import SimpleNamespace

import numpy as np
from PIL import Image
import pytest

from _app_scripts.queue_round import key_frame_shots as shots
from _app_scripts.queue_round.key_frame_game import (LATE, LEAD_IN, LOADING_LIMIT, MIX, OFFERS, REROLL_LEFT, SNIPPET, VIDEO_LEAD,
                                                     VIDEO_TAIL, Anime, Game, Settings, Shot, theme_name)


def deck(count=80):
    return [Anime(f"mal:{n}", f"Anime {n}", f"https://example.com/{n}.png",
                  tuple((f"Anime{n}-{slug}.webm", slug) for slug in (("OP1", "OP2", "ED1") if n % 2 else ("OP1",))),
                  frozenset({f"series:{n // 2}"}), tier=0 if n < 50 else 1 if n < 65 else 2) for n in range(count)]


def make_game(players=3, start=True, seed=3, anime=None, **settings):
    game = Game(anime or deck(), Settings(**settings), rng=random.Random(seed))
    names = {f"seat{i}": f"Player {i}" for i in range(players)}
    game.synchronize_players(names, 0)
    if start:
        game.advance(0)
        game.advance(0)
    return game, names


def act(game, key, now=1, **fields):
    return game.submit(key, {"game": game.id, "turn": game.turn, "phase": game.phase, **fields}, now)


def pick(game, key, now=1, index=0):
    card = game.offers[key][index]
    assert act(game, key, now, card=card)
    return card


def guess(game, key, second, now):
    return act(game, key, now, question=str(game.number), choice=str(second))


def ready(game, answer=9):
    for card in game.wanted():
        game.shot_ready(card, Shot(30.0, answer))


def to_theme(game, answer=9, now=1):
    """Everyone picks, the frames are found, and the first theme's introduction is up."""
    for key in list(game.offers):
        pick(game, key, now)
    ready(game, answer)
    now = game.deadline
    game.tick(now)
    assert game.phase == "cue"
    return now


def play_theme(game, now, guesses=None):
    """From a theme's introduction to its points, the song and the video following the clock."""
    game.song_at_now(-LEAD_IN, now)
    now += LEAD_IN
    game.tick(now)
    assert game.phase == "song"
    for key, second in (guesses or {}).items():
        assert guess(game, key, second, now + 1)
    for phase in ("late", "land", "reveal"):
        now = game.deadline
        game.tick(now)
        assert game.phase == phase
    game.song_at_now(game.shot.at - VIDEO_LEAD, now)
    now = game.deadline
    game.tick(now)
    assert game.phase == "result"
    return now


# ── picking ──────────────────────────────────────────────────────────────
@pytest.mark.parametrize("players", [2, 4, 8])
def test_everyone_gets_themes_of_their_own_from_different_series(players):
    game, _names = make_game(players)
    assert game.phase == "pick"
    offered = [card for cards in game.offers.values() for card in cards]
    series = [next(iter(game.anime[game.cards[card].anime].franchises)) for card in offered]
    assert len(offered) == min(players * OFFERS, 40) and len(set(series)) == len(series)
    sizes = [len(cards) for cards in game.offers.values()]
    assert max(sizes) - min(sizes) <= 1             # a playlist too small for the room runs short for everyone alike


def varied(count=120, groups=(0, 1, 2)):
    return [Anime(f"mal:{n}", str(n), "c", ((f"{n}-OP1.webm", "OP1"),), frozenset({str(n)}), tier=groups[n % len(groups)])
            for n in range(count)]


def groups_of(game, key):
    groups = [game.anime[game.cards[card].anime].tier for card in game.offers[key]]
    return tuple(groups.count(group) for group in range(3))


def test_everyone_gets_six_easy_two_medium_and_two_hard_in_no_order():
    assert MIX == (6, 2, 2)
    orders = set()
    for seed in range(8):
        game, names = make_game(4, seed=seed, anime=varied())
        assert all(groups_of(game, key) == MIX for key in names)
        orders |= {tuple(game.anime[game.cards[card].anime].tier for card in game.offers[key]) for key in names}
    assert len(orders) > 20


def test_groups_the_playlist_does_not_have_come_from_the_nearest_one():
    for groups, dealt in (((0,), (10, 0, 0)), ((2,), (0, 0, 10)), ((1, 2), (0, 8, 2)), ((0, 1), (6, 4, 0))):
        game, _names = make_game(2, anime=varied(groups=groups))
        assert groups_of(game, "seat0") == dealt


def test_each_player_can_reroll_once_a_round_and_their_pick_goes_with_the_old_ones():
    game, _names = make_game(3, anime=varied(200))
    old = {key: list(cards) for key, cards in game.offers.items()}
    assert game.view(1, "seat0")["can_reroll"]
    mine = pick(game, "seat0")
    assert game.view(1, "seat0")["can_reroll"]                  # picked already: it can still be swapped
    assert act(game, "seat0", 2, choice="reroll")
    view = game.view(2, "seat0")
    assert not view["can_reroll"] and view["own_pick"] is None and len(view["offers"]) == OFFERS
    assert groups_of(game, "seat0") == MIX
    offered = {game.cards[card].anime for cards in old.values() for card in cards}
    assert not offered & {game.cards[card].anime for card in game.offers["seat0"]}      # nobody's old or current ones
    assert game.offers["seat1"] == old["seat1"] and game.view(2, "seat1")["can_reroll"]
    assert not act(game, "seat0", 3, choice="reroll") and not act(game, "seat0", 3, card=mine)
    assert game.wanted() == []                                  # its frame isn't looked for any more
    now = to_theme(game, now=4)
    assert not game.view(now, "seat1")["can_reroll"] and not act(game, "seat1", now, choice="reroll")
    for _ in range(3):
        play_theme(game, now)
        now = game.deadline
        game.tick(now)
    game.tick(game.deadline)
    assert game.phase == "pick" and game.view(now, "seat0")["can_reroll"]           # a new round, a new one


def test_a_late_reroll_leaves_time_to_read_and_it_can_be_turned_off():
    game, names = make_game(2, anime=varied())
    for key in names:
        pick(game, key, 5)
    assert game.deadline == 8                                   # everyone's in...
    assert act(game, "seat1", 7, choice="reroll")
    assert game.phase == "pick" and game.deadline == 7 + REROLL_LEFT       # ...and then they aren't
    game, _names = make_game(2, anime=varied())
    assert act(game, "seat0", 3, choice="reroll") and game.deadline == 30
    assert not act(game, "seat1", 30, choice="reroll")          # time's up
    game, _names = make_game(2, anime=varied(), reroll=False)
    assert not game.view(1, "seat0")["can_reroll"] and not act(game, "seat0", choice="reroll")


def test_no_reroll_without_enough_anime_left_for_one():
    game, names = make_game(2, anime=varied(30))
    assert game.view(1, "seat1")["can_reroll"] and act(game, "seat0", choice="reroll")
    assert not game.view(2, "seat1")["can_reroll"] and not act(game, "seat1", 2, choice="reroll")
    assert len(game.offers["seat1"]) == OFFERS                  # what they had is still theirs


def test_the_game_has_no_round_limit_and_the_old_saved_limit_was_only_the_default():
    from _app_scripts.queue_round import key_frame

    assert Settings().rounds == 0
    saved = key_frame.MODE.settings
    try:
        key_frame.load_settings({"rounds": 2, "pick": 45, "version": 1})
        assert key_frame.MODE.settings == Settings(pick=45)
        for rounds in (2, 3):
            key_frame.load_settings({"rounds": rounds, "version": 2})
            assert key_frame.MODE.settings.rounds == rounds     # chosen since
    finally:
        key_frame.MODE.settings = saved


def test_endings_are_only_offered_with_the_setting_on():
    game, _names = make_game(4, endings=False)
    assert all(game.cards[card].theme.startswith("Opening") for cards in game.offers.values() for card in cards)
    themes = []
    for seed in range(20):
        game, _names = make_game(4, seed=seed)
        themes += [game.cards[card].theme for cards in game.offers.values() for card in cards]
    assert "Ending 1" in themes and themes.count("Opening 1") > themes.count("Opening 2")
    assert theme_name("OP12") == "Opening 12" and theme_name("ED") == "Ending"


def test_a_pick_can_change_until_the_time_is_up_and_everyone_in_cuts_it_short():
    game, names = make_game(2)
    first, second = names
    pick(game, first)
    assert act(game, first, card=game.offers[first][3]) and game.picks[first] == game.offers[first][3]
    assert not act(game, first, card=game.offers[second][0])        # someone else's
    assert game.deadline == 30
    pick(game, second, now=5)
    assert game.deadline == 8
    game.tick(8)
    assert game.phase == "loading"          # nothing found yet


def test_a_player_who_never_picks_only_costs_their_own_theme():
    game, names = make_game(3)
    pick(game, "seat1")
    ready(game)
    game.tick(30)
    assert game.phase == "cue" and game.picker == "seat1" and game.view(30)["total"] == 1
    game, _names = make_game(3)
    game.tick(30)
    assert game.phase == "pick" and game.turn == 2 and "nobody picked" in game.skip_note


def test_a_pick_that_cannot_be_played_can_be_made_again_or_is_left_out():
    game, _names = make_game(2)
    card = pick(game, "seat0")
    title = game.cards[card].title
    game.shot_failed(card, 2)
    view = game.view(2, "seat0")
    assert view["refused"] == title and view["own_pick"] is None and card not in [offer["id"] for offer in view["offers"]]
    assert game.view(2, "seat1")["refused"] is None
    pick(game, "seat0", 3)
    assert game.view(3, "seat0")["refused"] is None
    lost = pick(game, "seat1", 3)
    game.shot_ready(game.picks["seat0"], Shot(30, 5))
    game.tick(game.deadline)
    assert game.picker == "seat0"           # the one that's ready goes first
    game.shot_failed(lost, 7)
    assert game.lost == ["seat1"] and not game.queue
    assert game.wanted() == []              # nobody goes on looking for it


def test_a_theme_that_is_not_on_the_disk_is_downloaded_first(monkeypatch):
    from threading import Event
    from _app_scripts.playback import cache_download
    from _app_scripts.playlists import entry_paths
    from _app_scripts.queue_round import key_frame

    looks = [True, True, False, False]
    asked, read = [], []
    monkeypatch.setattr(cache_download, "download_to_cache", lambda entry, silent: asked.append((entry, silent)))
    monkeypatch.setattr(cache_download, "is_downloading", lambda _name: looks.pop(0) if looks else False)
    monkeypatch.setattr(entry_paths, "get_file_path", lambda _entry: on_disk[0])
    monkeypatch.setattr(key_frame, "clip_sources", lambda _tracks: ("https://example.com/a.webm", "a.webm"))
    monkeypatch.setattr(key_frame.key_frame_shots, "find",
                        lambda source, _rng, **_kw: read.append(source) or (Shot(30, 5), None))
    for on_disk in (["C:/cache/a.webm"], [None]):          # downloaded, then not: it's streamed
        assert key_frame._find(SimpleNamespace(tracks=("a.webm",)), Event())[0] == read[-1]
    assert read == ["C:/cache/a.webm", "https://example.com/a.webm"] and asked == [("a.webm", True)] * 2


def test_a_films_ending_is_never_offered(monkeypatch):
    from _app_scripts.queue_round import key_frame

    anime = [({"mal": n, "type": kind, "cover": "c"}, title, "", [f"{title}-OP1.webm", f"{title}-ED1.webm"])
             for n, (title, kind) in enumerate((("Show", "TV"), ("Film", "Movie")), 1)]
    monkeypatch.setattr(key_frame.party_session, "collect_anime", lambda _source, one_per_series: anime)
    monkeypatch.setattr(key_frame.party_session, "tier_of", lambda _data, _ranges: 0)
    monkeypatch.setattr(key_frame, "_franchises", lambda _data, key: frozenset({key}))
    monkeypatch.setattr(key_frame, "_slug", lambda entry: entry[-8:-5])
    built = {one.title: [slug for _entry, slug in one.themes] for one in key_frame._build_deck({}, None)}
    assert built == {"Show": ["OP1", "ED1"], "Film": ["OP1"]}


def test_waiting_for_a_frame_ends_as_soon_as_one_is_found_or_after_a_while():
    game, _names = make_game(2)
    cards = [pick(game, key) for key in ("seat0", "seat1")]
    game.tick(4)
    assert game.phase == "loading"
    game.tick(10)
    assert game.phase == "loading"
    game.shot_ready(cards[1], Shot(30, 5))
    game.tick(11)
    assert game.phase == "cue" and game.picker == "seat1"
    game, _names = make_game(2)
    pick(game, "seat0"), pick(game, "seat1")
    game.tick(4)
    game.tick(4 + LOADING_LIMIT + 1)
    assert game.phase == "pick" and game.turn == 2 and "could be played" in game.skip_note


# ── a theme ──────────────────────────────────────────────────────────────
def test_the_clock_waits_for_the_song_and_follows_it():
    game, _names = make_game(2)
    now = to_theme(game)
    game.tick(now + 60)
    assert game.phase == "cue" and game.view(now)["position"] is None       # still loading
    now += 60
    game.song_at_now(-LEAD_IN, now)
    assert game.view(now)["remaining"] is None                  # the introduction...
    assert game.view(now + 3)["remaining"] == pytest.approx(2)  # ...then the 3-2-1
    game.tick(now + LEAD_IN)
    assert game.phase == "song" and game.view(now + LEAD_IN)["remaining"] is None
    deadline = game.deadline
    game.song_at_now(4.0, now + LEAD_IN + 6)                    # the stream stalled for two seconds
    assert game.deadline == pytest.approx(deadline + 2)
    game.song_at_now(6.05, now + LEAD_IN + 8)                   # near enough: the clock isn't nudged about
    assert game.deadline == pytest.approx(deadline + 2)


def test_a_pause_holds_the_song_where_it_is():
    game, _names = make_game(2)
    now = to_theme(game)
    game.song_at_now(-LEAD_IN, now)
    game.tick(now + LEAD_IN)
    game.pause(now + LEAD_IN + 3)
    assert game.song_position(now + LEAD_IN + 90) == pytest.approx(3)
    game.pause(now + LEAD_IN + 100)
    assert game.song_position(now + LEAD_IN + 101) == pytest.approx(4)
    assert game.deadline == pytest.approx(now + LEAD_IN + 97 + SNIPPET)


@pytest.mark.parametrize("second, points", [(9, 3), (8, 2), (10, 2), (7, 1), (11, 1), (6, 0), (12, 0)])
def test_points_fall_a_second_at_a_time_either_side(second, points):
    game, _names = make_game(2)
    now = to_theme(game, answer=9)
    now = play_theme(game, now, {"seat0": second})
    assert game.seats["seat0"].score == points and game.seats["seat1"].score == 0
    view = game.view(now, "seat0")
    assert view["own_points"] == points and view["answer"] == 9 and view["own_guess"] == second


def test_the_frame_comes_up_in_the_middle_of_its_second_and_seconds_start_at_one():
    assert Shot(30, 1).at == .5 and Shot(30, 20).at == 19.5
    game, _names = make_game(2)
    now = to_theme(game)
    game.song_at_now(0, now)
    game.tick(now)
    assert not guess(game, "seat0", 0, now) and not guess(game, "seat0", SNIPPET + 1, now)
    assert guess(game, "seat0", 1, now) and guess(game, "seat0", SNIPPET, now)


def test_nothing_shows_who_has_set_a_second_until_the_song_is_over():
    game, _names = make_game(3)
    now = to_theme(game)
    game.song_at_now(0, now)
    game.tick(now)
    revision, before, page = game.revision, game.view(now), game.view(now, "seat1")
    assert guess(game, "seat0", 9, now)
    assert game.revision == revision and game.view(now) == before and game.view(now, "seat1") == page
    assert game.phase_status() == (set(), set())
    assert game.view(now, "seat0")["own_guess"] == 9
    game.tick(now + SNIPPET)
    assert game.phase == "late"
    assert [player["done"] for player in game.view(now + SNIPPET)["players"]].count(True) == 1
    assert game.phase_status()[1] == {"Player 0"}
    assert game.view(now + SNIPPET)["guesses"] == [] and "own_guess" not in game.view(now + SNIPPET)


def test_a_second_can_change_until_the_last_countdown_ends():
    game, _names = make_game(2)
    now = to_theme(game)
    game.song_at_now(0, now)
    game.tick(now)
    assert guess(game, "seat0", 5, now + 1)
    game.tick(now + SNIPPET)
    late = {"game": game.id, "turn": game.turn, "phase": "song", "question": str(game.number), "choice": "7"}
    assert game.submit("seat0", late, now + SNIPPET + 1)        # sent just before the page heard of the countdown
    assert game.guesses["seat0"] == 7
    assert not game.submit("seat0", {**late, "question": "9"}, now + SNIPPET + 1)
    assert not guess(game, "seat0", 8, now + SNIPPET + LATE)
    game.tick(now + SNIPPET + LATE)
    assert game.phase == "land" and not guess(game, "seat0", 8, now + SNIPPET + LATE)


def test_the_answer_stays_secret_until_the_frame_is_up():
    game, _names = make_game(2)
    now = to_theme(game, answer=13)
    game.song_at_now(-LEAD_IN, now)
    seen = set()
    for _ in range(4):
        for key in (None, "seat0"):
            assert game.view(now, key)["answer"] is None
        seen.add(game.phase)
        now = game.deadline
        game.tick(now)
    assert seen == {"cue", "song", "late", "land"} and game.phase == "reveal"
    assert game.view(now)["answer"] is None and game.view(now, "seat0")["answer"] is None


def test_the_host_can_skip_ahead_and_the_song_is_told_to_follow():
    game, _names = make_game(2)
    now = to_theme(game)
    game.song_at_now(-LEAD_IN, now)
    game.advance(now + 1)
    assert game.phase == "song" and game.song_position(now + 1) == pytest.approx(0) and game.jump == 1
    game.advance(now + 2)
    assert game.phase == "late" and game.song_position(now + 2) == pytest.approx(SNIPPET) and game.jump == 2
    game.advance(now + 3)
    game.advance(now + 4)
    assert game.phase == "reveal" and game.zero is None
    game.advance(now + 5)
    assert game.phase == "result" and game.song_position(now + 5) == pytest.approx(game.shot.at) and game.jump == 3
    assert game.deadline == pytest.approx(now + 5 + VIDEO_TAIL)


def test_a_theme_that_will_not_play_is_left_out():
    game, _names = make_game(2)
    now = to_theme(game)
    first = game.picker
    game.theme_lost(now + 1)
    assert game.phase == "cue" and game.picker != first and game.number == 1 and game.view(now)["total"] == 1
    game.song_at_now(0, now + 1)
    now = play_theme(game, now + 1)
    game.tick(game.deadline)
    assert game.phase == "recap" and game.view(now)["lost"] == [game.seats[first].name]


# ── rounds ───────────────────────────────────────────────────────────────
def test_a_round_is_everyones_picks_then_the_scores():
    game, _names = make_game(3, rounds=2)
    now = to_theme(game, answer=9)
    pickers = []
    for number in range(1, 4):
        view = game.view(now)
        assert view["number"] == number and view["total"] == 3 and view["round"] == 1
        pickers.append(view["picker"])
        play_theme(game, now, {"seat0": 9, "seat1": 10})
        now = game.deadline
        game.tick(now)
    assert game.phase == "recap" and sorted(pickers) == ["Player 0", "Player 1", "Player 2"]
    assert {row["name"]: row["round_points"] for row in game.view(now)["standings"]} == {"Player 0": 9, "Player 1": 6, "Player 2": 0}
    record = game.turn_record()
    assert len(record["themes"]) == 3 and record["points"] == {"Player 0": 9, "Player 1": 6}
    assert "filename" not in record["themes"][0]
    offered = {game.cards[card].anime for cards in game.offers.values() for card in cards}
    now = game.deadline
    game.tick(now)
    assert game.phase == "pick" and game.turn == 2
    again = {game.cards[card].anime for cards in game.offers.values() for card in cards}
    assert len(offered & again) < len(again)            # what's been offered goes under the deck
    now = to_theme(game, now=now)
    for _ in range(3):
        play_theme(game, now)
        now = game.deadline
        game.tick(now)
    assert game.view(now)["last_turn"]
    game.tick(game.deadline)
    assert game.phase == "finished"


def test_it_can_be_played_alone():
    game, names = make_game(1)
    view = game.view(1, "seat0")
    assert game.phase == "pick" and view["min_players"] == 1 and len(view["offers"]) == OFFERS and view["can_reroll"]
    now = to_theme(game, answer=9)
    now = play_theme(game, now, {"seat0": 10})
    assert game.view(now)["results"] == [{"name": "Player 0", "points": 2}]
    game.tick(game.deadline)
    assert game.phase == "recap" and game.rounds == 1
    now = game.deadline
    game.tick(now)
    assert game.phase == "pick" and game.turn == 2
    game.synchronize_players({}, now)                   # nobody left: it waits, and carries on when they're back
    now = game.deadline
    game.tick(now)
    assert game.phase == "waiting"
    game.synchronize_players(names, now + 1)
    game.tick(now + 1)
    assert game.phase == "pick" and len(game.offers["seat0"]) == OFFERS


def test_someone_new_during_the_song_can_guess_and_picks_next_round():
    game, names = make_game(2)
    now = to_theme(game)
    game.song_at_now(0, now)
    game.tick(now)
    game.synchronize_players({**names, "new": "New"}, now + 1)
    assert game.view(now + 1, "new")["can_guess"] and guess(game, "new", 9, now + 2)
    game, names = make_game(2)
    game.synchronize_players({**names, "new": "New"}, 3)
    assert len(game.offers["new"]) == OFFERS and game.view(3, "new")["can_pick"]


def test_everyone_leaving_mid_theme_does_not_stop_it():
    game, _names = make_game(2)
    now = to_theme(game)
    game.synchronize_players({}, now)
    play_theme(game, now)
    assert game.phase == "result"


# ── finding a frame ──────────────────────────────────────────────────────
def pictures(shot_list, seed=1):
    """Tiny pictures for shots given as (seconds, look): looks with the same number are the same picture."""
    looks = {}
    out = []
    for seconds, look in shot_list:
        if look not in looks:
            rng = np.random.default_rng(seed + look)
            looks[look] = np.kron(rng.integers(0, 255, (4, 4, 3)), np.ones((9, 16, 1))).astype(np.float32)
        out += [looks[look]] * round(seconds * shots.FPS)
    return np.stack(out)


def test_cuts_are_found_where_the_picture_changes():
    assert shots.find_cuts(pictures([(2, 1), (1, 2), (3, 3)])) == [0, 24, 36]


def test_a_chosen_frame_fits_its_part_and_appears_in_its_second():
    movie = pictures([(1.5, look) for look in range(60)])
    answers = set()
    for seed in range(60):
        shot, still = shots.choose_shot(movie, random.Random(seed))
        appears = shot.start + shot.at
        assert abs(appears / 1.5 - round(appears / 1.5)) < .01          # it's a cut
        assert appears < still < appears + .5                           # still in its second
        assert shot.start >= LEAD_IN and shot.start + SNIPPET + LATE <= 90
        assert 1 <= shot.answer <= SNIPPET
        answers.add(shot.answer)
    assert len(answers) > 10


def test_a_frame_seen_twice_in_its_part_is_never_the_one():
    movie = pictures([(1.5, look % 5) for look in range(60)])           # everything comes back within 8 seconds
    for seed in range(4):
        found = shots.choose_shot(movie, random.Random(seed))
        if found:
            shot, still = found
            look = int(still / 1.5) % 5
            inside = [index for index in range(60) if index % 5 == look
                      and shot.start < index * 1.5 + 1.5 and index * 1.5 < shot.start + SNIPPET]
            assert len(inside) == 1


def test_censored_and_dark_stretches_are_never_used():
    movie = pictures([(1.5, look) for look in range(60)])
    for seed in range(30):
        shot, _still = shots.choose_shot(movie, random.Random(seed), blocked=[(30, 60)])
        appears = shot.start + shot.at
        assert appears + VIDEO_TAIL <= 30.01 or appears - VIDEO_LEAD >= 59.99
    assert shots.choose_shot(movie * .1, random.Random(1)) is None
    assert shots.choose_shot(movie[:100], random.Random(1)) is None     # too short
    assert shots.choose_shot(movie[:0], random.Random(1)) is None


# ── the screen ───────────────────────────────────────────────────────────
def make_stage(monkeypatch, size=(1280, 720)):
    from _app_scripts.playback import osd_text
    from _app_scripts.queue_round import key_frame_stage, party_stage
    from mpv_fake import Player as FakeMpv

    labels, commands, frames = {}, [], []
    monkeypatch.setattr(osd_text, "set_countdown", lambda text=None, *_a, **_k: labels.__setitem__("countdown", text))
    monkeypatch.setattr(osd_text, "set_floating_text", lambda name, text, **_k: labels.__setitem__(name, text))
    for module in (osd_text,):
        monkeypatch.setattr(module, "osd_command", lambda *args: commands.append(args))
    monkeypatch.setattr(party_stage, "_fetch_cover", lambda _url: party_stage.Art(Image.new("RGBA", (70, 100), "red")))
    stage = key_frame_stage.Stage(SimpleNamespace(_p=FakeMpv(frames), get_osd_size=lambda: size))
    return stage, frames, labels, commands


@pytest.mark.parametrize("players", [2, 5, 12])
@pytest.mark.parametrize("size", [(1920, 1080), (640, 360)])
def test_every_phase_draws(monkeypatch, players, size):
    stage, frames, labels, commands = make_stage(monkeypatch, size)
    game, names = make_game(players, anime=deck(240))

    def draw(now):
        count = len(frames)
        view = game.view(now)
        if game.phase in stage.CLOCKED_PHASES:
            view["scene_elapsed"] = now - game.clock_start
        stage.render(view, now, game.revision)
        return len(frames) - count

    assert draw(0)
    now = to_theme(game, answer=20)
    stage.stills[game.card] = Image.new("RGB", (960, 720), "blue")
    assert draw(now) and labels["Key Frame"].endswith("'S PICK")
    game.song_at_now(-LEAD_IN, now)
    assert draw(now + 3) and labels["Key Frame"] == "GET READY!"
    now += LEAD_IN
    game.tick(now)
    for index, key in enumerate(names):
        guess(game, key, 20 - index % 4, now)
    assert draw(now + .1) and draw(now + 10) and not draw(now + 10.01)
    assert stage.video_box is None and labels["countdown"] is None
    now = game.deadline
    game.tick(now)
    assert draw(now + .5) and labels["Key Frame"] == "LAST CHANCE!"
    now = game.deadline
    game.tick(now)
    assert draw(now) and draw(now + 1)
    assert stage.video_box and stage.hole is None
    stage.video_ready = True
    now = game.deadline
    game.tick(now)
    assert draw(now) and stage.hole == stage.video_box
    backdrop = [args for args in commands if args[0] == "osd-overlay"][-1][3]
    assert backdrop.count("m ") == 4            # four sides round the video
    x0, y0, x1, y1 = stage.hole
    assert frames[-1].getpixel(((x0 + x1) // 2, (y0 + y1) // 2))[3] == 0        # nothing over it
    game.song_at_now(game.shot.at - VIDEO_LEAD, now)
    now = game.deadline
    game.tick(now)
    assert draw(now + .1) and draw(now + 3) and labels["Key Frame"] == "IT WAS AT SECOND 20"
    game._end_round(now + 4)
    assert draw(now + 4) and stage.hole is None and stage.video_box is None


def test_the_answer_on_the_bar_is_the_first_second_not_the_zeroth(monkeypatch):
    stage, _frames, _labels, _commands = make_stage(monkeypatch)
    stage.modifier, stage.border = .5, 3
    from PIL import ImageDraw
    canvas = Image.new("RGBA", (1000, 100))
    at = stage._bar(ImageDraw.Draw(canvas), (0, 0, 1000, 100), now=.5)
    cell = (1000 - 2 * 14) / SNIPPET
    assert at(1) == pytest.approx(14 + cell / 2) and at(SNIPPET) == pytest.approx(1000 - 14 - cell / 2)
