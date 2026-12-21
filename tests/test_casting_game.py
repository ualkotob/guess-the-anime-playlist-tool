import random
from collections import Counter

import pytest

from _app_scripts.queue_round.casting_game import (
    DONE, MAX_PLAYERS, OFFERS, PICK_HOLD, CastCredit, Character, Game, Settings, Show, choose_roles,
    credits_duration, settle, step_times,
)
from _app_scripts.queue_round.party_game import ALL_IN_SECONDS, RECAP_SECONDS, START_SECONDS


def show(index, characters=8, mains=3, tier=None, tracks=None):
    cast = tuple(Character(f"Char {index}-{number}", f"https://example.com/{index}-{number}.png", number < mains,
                           1000 - number) for number in range(characters))
    return Show(f"anime:mal:{index}", f"Anime {index}", f"https://example.com/{index}.png", f"mal:{index}", cast,
                tracks if tracks is not None else (f"anime{index}-OP1.webm", f"anime{index}-ED1.webm"),
                f"anime{index}-OP1.webm", index % 3 if tier is None else tier)


def deck(count=30, characters=8):
    return [show(index, characters) for index in range(count)]


def make_game(players=4, start=True, seed=5, cards=None, past=None, **settings):
    game = Game(cards or deck(), Settings(**settings), rng=random.Random(seed), past=past)
    names = {f"seat{i}": f"Player {i}" for i in range(players)}
    game.synchronize_players(names, 0)
    if start:
        game.advance(0)
        game.advance(START_SECONDS)
    return game, names


def act(game, key, now=10, **event):
    return game.submit(key, {"game": game.id, "turn": game.turn, "phase": game.phase,
                             "role_revision": game.role_revision, **event}, now)


def vote_and_pick(game, place=0, now=10):
    for key in game.round_players:
        assert act(game, key, now, choice=str(place))
    game.advance(now + 30)              # the vote closes
    assert game.phase == "pick"
    game.advance(now + 60)              # the pick has been shown
    assert game.phase == "cast"
    return now + 60


def cast(game, key, players, now=100, lock=True):
    for role, player in enumerate(players):
        assert act(game, key, now, card=f"r{role}", choice=str(player))
    if lock:
        assert act(game, key, now, choice=DONE)


def reveal_all(game, now=1000):
    while game.phase == "reveal":
        now += 30
        game.advance(now)
    return now


# ── the roles ─────────────────────────────────────────────────────────────
def test_roles_are_the_best_known_characters_with_a_wildcard_from_deeper_in_the_cast():
    rng = random.Random(1)
    best = show(1, characters=10, mains=2)
    for _ in range(20):
        roles = choose_roles(best, 4, rng)
        assert roles[:3] == [0, 1, 2]
        assert roles[3] in range(4, 10)         # deeper than the next best-known
    assert choose_roles(best, 4, rng, wildcard=False) == [0, 1, 2, 3]
    assert choose_roles(show(2, characters=4), 4, rng) == [0, 1, 2, 3]     # no characters to spare


def test_a_wildcard_never_takes_a_main_character():
    rng = random.Random(2)
    all_main = show(3, characters=8, mains=8)
    assert choose_roles(all_main, 4, rng) == [0, 1, 2, 3]
    game, _ = make_game(cards=[show(index, characters=8, mains=8) for index in range(6)])
    assert all(not role["wildcard"] for offer in game.view(5)["offers"] for role in offer["cast"])


def test_characters_come_best_known_first_and_placeholders_are_left_out():
    from _app_scripts.queue_round.casting import characters_of

    details = {"characters": [
        {"name": "Side A", "role": "SUPPORTING", "image": "https://s4.anilist.co/a.png", "favourites": 5},
        {"name": "Hero", "role": "MAIN", "image": "https://s4.anilist.co/h.png", "favourites": 50},
        {"name": "Side B", "role": "SUPPORTING", "image": "https://s4.anilist.co/b.png", "favourites": 90},
        {"name": "Nobody", "role": "SUPPORTING", "image": "https://s4.anilist.co/default.jpg", "favourites": 999},
        {"name": "Crowd", "role": "BACKGROUND", "image": "https://s4.anilist.co/c.png", "favourites": 999},
        {"name": "Heroine", "role": "MAIN", "image": "https://s4.anilist.co/e.png", "favourites": 80},
    ]}
    assert [person.name for person in characters_of(details)] == ["Heroine", "Hero", "Side B", "Side A"]
    old = {"characters": [{"name": n, "role": r, "image": f"https://x/{n}.png"} for n, r in
                          (("B", "SUPPORTING"), ("A", "MAIN"), ("C", "SUPPORTING"))]}
    assert [person.name for person in characters_of(old)] == ["A", "B", "C"]     # no favourites: AniList's order


# ── settling the cast ─────────────────────────────────────────────────────
def test_each_role_goes_to_its_majority_clearest_first():
    casts = {"a": [0, 1, 2], "b": [0, 1, 2], "c": [0, 2, 1]}
    steps = settle(3, casts, random.Random(1))
    assert [step["role"] for step in steps] == [0, 1, 2]
    assert [(step["winner"], step["method"]) for step in steps] == [(0, "votes"), (1, "votes"), (2, "votes")]


def test_a_player_wins_only_one_role_and_the_next_role_goes_to_its_runner_up():
    # Everyone sees player 0 in both roles 0 and 1, more strongly in role 1.
    casts = {"a": [1, 0, 2], "b": [2, 0, 1], "c": [0, 1, 2], "d": [1, 0, 2]}
    steps = settle(3, casts, random.Random(1))
    assert steps[0]["role"] == 1 and steps[0]["winner"] == 0
    assert steps[1]["role"] == 2 and steps[1]["winner"] == 2        # 3 votes: clearer than role 0's runner-up
    assert steps[2]["role"] == 0 and steps[2]["winner"] == 1        # player 0 is taken: role 0's next best


def test_tied_leaders_are_settled_by_a_flip_and_a_role_without_votes_by_a_draw_or_the_last_one_left():
    steps = settle(3, {"a": [0, None, None], "b": [1, None, None]}, random.Random(3))
    first = steps[0]
    assert first["role"] == 0 and first["method"] == "flip" and first["tied"] == [0, 1]
    assert [step["method"] for step in steps[1:]] == ["draw", "left"]
    assert sorted(step["winner"] for step in steps) == [0, 1, 2]


def test_a_tie_between_roles_settles_the_one_with_fewer_tied_leaders_first():
    casts = {"a": [0, 2, 1], "b": [1, 2, 0]}        # role 1 is unanimous; role 0 is split
    steps = settle(3, casts, random.Random(1))
    assert steps[0]["role"] == 1


def test_unanimous_roles_are_quicker_and_ties_take_longer():
    quick = {"role": 0, "winner": 0, "method": "votes", "tied": [], "votes": {0: ["a", "b", "c", "d"]}}
    split = {"role": 0, "winner": 0, "method": "votes", "tied": [], "votes": {0: ["a", "b", "c"], 1: ["d"]}}
    flip = {**split, "method": "flip", "tied": [0, 1], "votes": {0: ["a", "b"], 1: ["c", "d"]}}
    assert step_times(quick)[2] < step_times(split)[2] < step_times(flip)[2]


# ── the vote ──────────────────────────────────────────────────────────────
def test_six_shows_three_popular_two_middling_one_obscure_each_with_a_role_for_everyone():
    game, _ = make_game(players=5)
    assert game.phase == "vote" and len(game.offers) == sum(OFFERS)
    assert sorted(game.cards[card_id].tier for card_id in game.offers) == [0, 0, 0, 1, 1, 2]
    assert all(len(game.offer_roles[card_id]) == 5 for card_id in game.offers)
    view = game.view(10, "seat0")
    assert all(len(offer["cast"]) == 5 and not offer["voters"] for offer in view["offers"])


def test_only_shows_with_a_character_for_every_player_are_offered():
    cards = [show(index, characters=4 if index % 2 else 9) for index in range(30)]
    game, _ = make_game(players=6, cards=cards)
    assert all(len(game.cards[card_id].characters) >= 6 for card_id in game.offers)


def test_offered_shows_go_to_the_bottom_and_the_freshest_come_first():
    past = {f"anime:mal:{index}": 1 for index in range(18)}
    game, _ = make_game(past=past)
    assert all(int(card_id.split(":")[-1]) >= 18 for card_id in game.offers)
    assert set(game.deck[:len(game.offers)]) == set(game.offers)


def test_votes_can_change_and_the_vote_ends_early_once_everyone_is_in():
    game, _ = make_game()
    for key in game.round_players:
        assert act(game, key, choice="1")
    assert act(game, "seat0", choice="2")
    assert game.votes["seat0"] == 2
    assert game.deadline == 10 + ALL_IN_SECONDS
    game.advance(game.deadline)
    assert game.phase == "pick" and game.show == game.offers[1]
    assert game.playing is None                         # the theme cannot give away the result
    game.tick(game.deadline - PICK_HOLD - .1)
    assert game.playing is None
    game.tick(game.deadline - PICK_HOLD)
    assert game.playing == game.show


def test_a_tied_vote_spins_and_no_votes_picks_at_random():
    game, _ = make_game(seed=9)
    act(game, "seat0", choice="0")
    act(game, "seat1", choice="3")
    game.advance(40)
    assert sorted(game.vote_tie) == [0, 3] and game.offers.index(game.show) in (0, 3)
    view = game.view(40, "seat0")
    assert [offer["tied"] for offer in view["offers"]] == [True, False, False, True, False, False]
    assert view["offers"][0]["voters"] == ["Player 0"]
    game.tick(game.deadline - PICK_HOLD - .1)
    assert game.playing is None
    game.tick(game.deadline - PICK_HOLD)
    assert game.playing == game.show
    quiet, _ = make_game(seed=4)
    quiet.advance(40)
    assert quiet.phase == "pick" and quiet.show in quiet.offers


def test_the_pick_holds_until_the_tokens_have_landed_and_the_winner_is_shown():
    game, _ = make_game()
    for key in game.round_players:
        act(game, key, choice="0")
    game.advance(40)
    assert game.deadline - 40 >= PICK_HOLD


# ── casting ───────────────────────────────────────────────────────────────
def test_casting_swaps_a_player_already_used_clears_and_locks_once_full():
    game, _ = make_game()
    now = vote_and_pick(game)
    assert game.deadline == now + 40 + 8 * 4         # 40 s and 8 more a role
    assert act(game, "seat0", now, card="r0", choice="2")
    assert act(game, "seat0", now, card="r1", choice="3")
    assert act(game, "seat0", now, card="r1", choice="2")    # 2 moves to role 1; role 0 gets 3
    assert game.casts["seat0"][:2] == [3, 2]
    assert not act(game, "seat0", now, choice=DONE)          # roles still empty
    assert act(game, "seat0", now, card="r2", choice="0")
    assert act(game, "seat0", now, card="r3", choice="1")
    assert act(game, "seat0", now, choice=DONE) and "seat0" in game.done
    assert act(game, "seat0", now, card="r3", choice="none")
    assert game.casts["seat0"][3] is None and "seat0" not in game.done
    assert not act(game, "seat0", now, card="r9", choice="0")
    assert not act(game, "seat0", now, card="r0", choice="9")


def test_the_clock_is_cut_short_once_everyone_has_locked_in():
    game, _ = make_game()
    now = vote_and_pick(game)
    for key in game.round_players:
        cast(game, key, [0, 1, 2, 3], now)
    assert game.deadline == now + ALL_IN_SECONDS


# ── the reveal ────────────────────────────────────────────────────────────
def test_points_come_in_as_each_role_is_revealed_for_agreeing_and_for_knowing_yourself():
    game, _ = make_game(players=3)
    now = vote_and_pick(game)
    cast(game, "seat0", [0, 1, 2], now)     # seat0 casts themselves in role 0
    cast(game, "seat1", [0, 1, 2], now)
    cast(game, "seat2", [1, 0, 2], now)
    game.advance(now + 200)
    assert game.phase == "reveal"
    first = game.steps[0]
    assert first["role"] in (0, 1, 2)
    assert not game.results                     # nothing until the role's result is shown
    _, flipped, duration = step_times(first)
    game.tick(game.clock_start + flipped - .1)
    assert not game.results
    game.tick(game.clock_start + flipped + .01)
    assert game.scored_steps == 1 and game.results
    awarded = dict(game.results)
    assert game.view(game.clock_start + flipped + .01)["step"]["decided"]
    game.tick(game.clock_start + duration - .1)
    assert game.results == awarded              # the shrinking portrait cannot award points twice
    now = reveal_all(game, now + 200)
    assert game.phase == "photo" and game.rounds == 1
    # Roles 0 and 1 go 2-1 to players 0 and 1; role 2 is unanimous for player 2.
    assert {step["role"]: step["winner"] for step in game.steps} == {0: 0, 1: 1, 2: 2}
    assert game.results == Counter({"seat0": 3 + 1, "seat1": 3 + 1, "seat2": 1 + 1})
    assert [seat.score for seat in game.seats.values()] == [4, 4, 2]


def test_the_view_spoils_no_role_before_its_reveal():
    game, _ = make_game(players=3)
    now = vote_and_pick(game)
    for key in game.round_players:
        cast(game, key, [0, 1, 2], now)
    game.advance(now + 200)
    view = game.view(now + 200, "seat0")
    assert all(role["player"] is None for role in view["roles"])
    step = view["step"]
    assert step["number"] == 1 and step["candidates"][0]["voters"]
    game.advance(now + 300)
    view = game.view(now + 300, "seat0")
    revealed = [role for role in view["roles"] if role["player"]]
    assert len(revealed) == 1 and revealed[0]["place"] == game.steps[0]["role"]
    taken = [c for c in view["step"]["candidates"] if c["taken"]]
    assert all(c["taken"] == revealed[0]["name"] for c in taken)


def test_the_round_ends_with_the_cast_photo_then_the_scores():
    game, _ = make_game(players=3)
    now = vote_and_pick(game)
    game.advance(now + 200)                 # nobody cast: every role a draw
    now = reveal_all(game, now + 200)
    assert game.phase == "photo"
    assert all(role["player"] for role in game.view(now, "seat0")["roles"])
    game.advance(now + 10)
    assert game.phase == "recap" and game.deadline == now + 10 + RECAP_SECONDS
    record = game.turn_record()
    assert record["show"]["title"] == game.cards[game.show].title and len(record["cast"]) == 3


# ── the end ───────────────────────────────────────────────────────────────
def test_the_last_round_ends_with_the_credits_then_the_final_standings():
    game, _ = make_game(players=3, rounds=1)
    now = vote_and_pick(game)
    game.advance(now + 200)
    now = reveal_all(game, now + 200)
    game.advance(now + 10)
    game.advance(now + 30)                  # the round scores are over: the last round
    assert game.phase == "credits" and game.deadline == now + 30 + credits_duration([1, 1, 1])
    view = game.view(now + 30, "seat0")
    assert sorted(row["name"] for row in view["credits"]) == ["Player 0", "Player 1", "Player 2"]
    assert all(len(row["roles"]) == 1 and row["roles"][0]["show"] for row in view["credits"])
    assert all(row["roles"][0]["votes"] == row["roles"][0]["voters"] == 0 for row in view["credits"])
    game.advance(now + 60)
    assert game.phase == "finished"


def test_credits_keep_every_role_sorted_by_votes_and_count_only_submitted_votes():
    game, names = make_game(players=3)
    now = vote_and_pick(game)
    cast(game, "seat0", [0, 1, 2], now)
    cast(game, "seat1", [0, 1, 2], now)
    # The third player only voted on role 0. A late guest also voted on role 0.
    game.synchronize_players({**names, "guest": "Guest"}, now)
    assert act(game, "seat2", now, card="r0", choice="0")
    assert act(game, "guest", now, card="r0", choice="0")
    game.advance(now + 200)
    now = reveal_all(game, now + 200)
    credit = game.landed["seat0"][0]
    assert (credit.votes, credit.voters) == (4, 4)
    record = game.turn_record()["cast_votes"]
    assert sorted((v["votes"], v["voters"]) for v in record.values()) == [(2, 2), (2, 2), (4, 4)]
    game.landed["seat0"].extend(CastCredit(2 + i, credit.show, credit.character, votes, voters)
                               for i, (votes, voters) in enumerate([(1, 3), (3, 3), (4, 5), (0, 0), (2, 2)]))
    game._end(now)
    roles = game.view(now)["credits"][0]["roles"]
    assert [(r["votes"], r["voters"]) for r in roles] == [(4, 4), (4, 5), (3, 3), (2, 2), (1, 3), (0, 0)]
    assert game.timer_duration == credits_duration([6, 1, 1])


def test_ending_between_rounds_shows_the_credits_but_ending_at_once_does_not():
    game, _ = make_game(players=3)
    now = vote_and_pick(game)
    game.advance(now + 200)
    now = reveal_all(game, now + 200)
    game.request_end_after_round(now)
    game.advance(now + 10)
    game.advance(now + 30)
    assert game.phase == "credits"
    quick, _ = make_game(players=3)
    quick.finish(50)
    assert quick.phase == "finished"


def test_a_game_ended_mid_reveal_still_scores_the_rest_of_the_cast():
    game, _ = make_game(players=3)
    now = vote_and_pick(game)
    for key in game.round_players:
        cast(game, key, [0, 1, 2], now)
    game.advance(now + 200)
    game.finish(now + 201)
    assert game.phase == "finished" and game.rounds == 1
    assert sum(seat.score for seat in game.seats.values()) == 3 * 3 + 3


def test_up_to_25_players_get_seats():
    game, _ = make_game(players=30, start=False, cards=deck(characters=25))
    assert len(game.seats) == MAX_PLAYERS


def test_a_late_joiner_can_vote_and_get_a_role_when_there_is_room():
    game, names = make_game(players=3)
    game.synchronize_players({**names, "late": "Late"}, 5)
    assert "late" in game.round_players
    assert all(len(roles) == 4 and len(set(roles)) == 4 for roles in game.offer_roles.values())
    assert game.view(5, "late")["can_vote"]
    assert act(game, "late", choice="0", now=6)


# ── the theme ─────────────────────────────────────────────────────────────
class FakeClip:
    def __init__(self, duration=90.0):
        self.duration, self.time_pos, self.idle_active = duration, 0.0, False
        self.volume = self.pause = self.mute = None
        self.loaded = []

    def command_async(self, *args):
        if args[0] == "loadfile":
            self.loaded.append(args[1])
            self.time_pos = 0.0


def session_for(card):
    from concurrent.futures import Future
    from unittest.mock import Mock

    from _app_scripts.queue_round.casting import Session

    game, _ = make_game(cards=[card] + deck()[1:])
    session = Session.__new__(Session)
    session.game, session.failed_clips, session.clips = game, {}, {}
    session.clip, session.reveal_key, session.clip_state = FakeClip(), None, ""
    session.track_turn = session._track_key()
    session._background = Mock()
    session.clip_worker = Mock()

    def resolved(_fn, tracks):
        future = Future()
        future.set_result((f"src:{tracks[0]}", tracks[0]))
        return future
    session.clip_worker.submit.side_effect = resolved
    game.playing = card.id
    return session, game


@pytest.fixture
def quiet_audio(monkeypatch):
    from core.game_state import state
    from _app_scripts.playback import media_player

    monkeypatch.setattr(media_player, "mpv_volume", lambda level: 100)
    monkeypatch.setattr(state.controls, "volume_level", 100, raising=False)
    monkeypatch.setattr(state.controls, "disable_video_audio", False, raising=False)


def test_a_theme_that_runs_out_fades_into_another_of_the_shows_themes(quiet_audio):
    from _app_scripts.queue_round.party_session import CLIP_SEAM

    session, game = session_for(show(0, tracks=("OP1", "ED1")))
    view = {"phase": "cast", "playing": game.playing, "remaining": 60}
    session._audio(1, view)             # the first theme loads...
    session._audio(1.1, view)           # ...and plays
    clip = session.clip
    assert session.clip_state == "playing" and len(clip.loaded) == 1
    first = session.clip_entry
    session._audio(3, view)
    assert clip.volume == 100           # faded in
    clip.time_pos = clip.duration - CLIP_SEAM / 2
    session._audio(4, view)
    assert 0 < clip.volume < 100        # fading out over the end
    clip.time_pos = clip.duration - .1
    session._audio(4.1, view)
    assert session.clip_state == "loading" and len(clip.loaded) == 2
    assert session.clip_entry != first and session.clip_from_start
    session._audio(4.2, view)
    assert session.clip_state == "playing"


def test_a_show_with_one_theme_loops_it_faded_down_and_back_up(quiet_audio):
    from _app_scripts.queue_round.party_session import CLIP_SEAM

    session, game = session_for(show(0, tracks=("OP1",)))
    view = {"phase": "cast", "playing": game.playing, "remaining": 60}
    session._audio(1, view)
    session._audio(1.1, view)
    clip = session.clip
    session._audio(3, view)
    clip.time_pos = clip.duration - CLIP_SEAM / 2
    session._audio(4, view)
    assert 0 < clip.volume < 100
    clip.time_pos = .2                  # mpv looped the file
    session._audio(4.5, view)
    assert clip.volume == 0 and len(clip.loaded) == 1
    session._audio(6, view)
    assert clip.volume == 100           # back up


def test_credits_cue_an_ending_from_the_final_show_once(quiet_audio):
    from _app_scripts.queue_round.party_session import CLIP_FADE_OUT

    session, game = session_for(show(0, tracks=("OP1", "ED1", "ED2")))
    game.phase = "cast"
    view = {"phase": "cast", "playing": game.playing, "remaining": 60}
    session._audio(1, view)
    session._audio(1.1, view)
    session._audio(3, view)
    assert session.clip_entry == "OP1"
    game.phase = "credits"
    view["phase"] = "credits"
    session._audio(4, view)
    session._audio(4 + CLIP_FADE_OUT + .1, view)
    session._audio(4 + CLIP_FADE_OUT + .2, view)
    assert session.clip_entry in ("ED1", "ED2")
    assert len(session.clip.loaded) == 2
    game.phase = "finished"
    session._audio(6, {"phase": "finished", "playing": None, "remaining": None})
    assert len(session.clip.loaded) == 2


def test_credits_show_the_current_song_in_the_tv_and_web_info_panels(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock

    from _app_scripts.file.metadata import metadata_panel
    from _app_scripts.information import information_popup
    from _app_scripts.queue_round.casting import Session
    from _app_scripts.queue_round.casting_stage import Stage, STRIP_SHARE

    session = Session.__new__(Session)
    card = show(0)
    session.game = SimpleNamespace(id="casting", cards={card.id: card})
    session.stage = SimpleNamespace(zoom=None)
    session.last_card, session.clip_state, session.clips = card.id, "playing", {}
    session.info_key = None
    session._info_data = lambda _card, entry: {"song": entry}
    popup, web = Mock(), Mock()
    monkeypatch.setattr(information_popup, "show_entry_popup", popup)
    monkeypatch.setattr(metadata_panel, "show_web_info", web)
    view = {"phase": "credits", "playing": card.id}
    for entry in ("anime0-ED1.webm", "anime0-ED2.webm"):
        session.clip_entry = entry
        session._show_info(view)
        popup.assert_called_with({"song": entry}, entry)
        web.assert_called_with({"song": entry}, entry, "casting")
    assert popup.call_count == 2 and web.call_count == 2
    assert Stage.__new__(Stage)._reserved_bottom(view, 1080) == round(1080 * STRIP_SHARE)
