import random
from types import SimpleNamespace

import pytest

from _app_scripts.queue_round.doodle_chain_game import GONE_GRACE, OFFERS, REVEAL_AUTO, Card, Game, Settings, right_guess
from _app_scripts.queue_round.majority_search import Anime


ANIME = {f"a{n}": Anime(f"mal:{n}", f"Anime {n}", f"https://example.com/{n}.png", f"series:{n}") for n in range(40)}
ANIME["sequel"] = Anime("mal:900", "Anime 1 Season 2", "https://example.com/900.png", "series:1")
ANIME["outside"] = Anime("al:77", "Not In The Deck", "https://example.com/77.png", "al:77", tracks=("Outside-OP1.webm",))
STROKE = [0, 1, 12, 100, 100, 5, 5, 5, 0]


class Catalog:
    def get(self, answer_id):
        return next((anime for anime in ANIME.values() if anime.id == answer_id), None)


def deck():
    return [Card(ANIME[f"a{n}"].id, ANIME[f"a{n}"].title, ANIME[f"a{n}"].cover, "",
                 frozenset({ANIME[f"a{n}"].franchise, ANIME[f"a{n}"].id}), tier=n % 3) for n in range(40)]


def make_game(players=4, start=True, seed=3, **settings):
    game = Game(deck(), Settings(**settings), Catalog(), rng=random.Random(seed))
    names = {f"seat{i}": f"Player {i}" for i in range(players)}
    game.synchronize_players(names, 0)
    if start:
        game.advance(0)
        game.advance(0)
    return game, names


def act(game, key, now=1, **fields):
    return game.submit(key, {"game": game.id, "turn": game.turn, "phase": game.phase, **fields}, now)


def task(game, key, now=1):
    return game.view(now, key)


def do_task(game, key, now=1, guess=None):
    """The player does whatever is up for them: picks the first free offer, draws a stroke, or guesses the anime
    drawn (or guess, an answer id). Returns the task done, or None."""
    view = task(game, key, now)
    kind = view.get("task")
    if kind == "pick":
        index = next(i for i, offer in enumerate(view["offers"]) if not offer["taken"])
        assert act(game, key, now, choice=str(index))
    elif kind == "draw":
        assert game.submit(key, {"game": game.id, "kind": "ink", "turn": view["step"], "ops": [STROKE]}, now)
        assert act(game, key, now, choice="done", turn=view["step"])
    elif kind == "guess":
        index, step = game.current(key)
        answer = guess or game._target(index, step - 1).id
        assert act(game, key, now, choice="guess", turn=view["step"], card=answer)
    else:
        return None
    return kind


def play_all(game, now=1, guesses=None):
    """Every player does their tasks until the chains are done; guesses maps a step's index to the answer id."""
    for _ in range(500):
        acted = False
        for key in list(game.order):
            if game.phase != "play":
                return now
            current = game.current(key)
            guess = (guesses or {}).get(current[1]) if current and current[1] is not None else None
            if do_task(game, key, now, guess):
                acted = True
                now += 1
        if not acted:
            break
    return now


def reveal_all(game, now):
    while game.phase == "reveal":
        starter = game.chains[game.reveal[game.reveal_at][0]].starter
        assert act(game, starter, now, choice="next", turn=game.reveal_at)
        now += 1
    return now


# ── dealing ──────────────────────────────────────────────────────────────
@pytest.mark.parametrize("players", [3, 4, 5, 6, 7, 12])
def test_every_chain_ends_on_a_guess_and_every_player_has_a_turn_in_each(players):
    game, _names = make_game(players)
    assert game.phase == "play" and len(game.chains) == players
    for index, chain in enumerate(game.chains):
        kinds = [step.kind for step in chain.steps]
        assert kinds[0] == "draw" and kinds[-1] == "guess"
        assert all(kind == ("draw" if n % 2 == 0 else "guess") for n, kind in enumerate(kinds))
        assert len(kinds) == (players if players % 2 == 0 else players - 1)
        drawers = [step.player for step in chain.steps]
        assert len(set(drawers)) == len(drawers)                # nobody twice in a chain
        if players % 2 == 0:
            assert drawers[0] == chain.starter                  # an even count: the starter draws their own pick
        else:
            assert chain.starter not in drawers                 # an odd count: the starter only picks


def test_each_starter_chooses_from_six_three_well_known_two_middling_one_obscure_none_shared():
    game, _names = make_game(4)
    seen = set()
    for chain in game.chains:
        assert len(chain.offers) == sum(OFFERS) == 6
        tiers = [game.cards[card_id].tier for card_id in chain.offers]
        assert tiers == [0, 0, 0, 1, 1, 2]
        assert not seen & set(chain.offers)
        seen |= set(chain.offers)


def test_a_late_arrival_watches_and_is_not_seated():
    game, names = make_game(4)
    game.synchronize_players({**names, "late": "Late"}, 5)
    assert "late" not in game.order and "late" not in game.tasks
    assert task(game, "late")["task"] == "watch"


# ── playing ──────────────────────────────────────────────────────────────
def test_a_pick_already_starting_another_chain_is_refused_even_as_a_sequel():
    game, _names = make_game(4)
    first, second = game.order[0], game.order[1]
    game.chains[1].offers[0] = ANIME["sequel"].id
    game.cards[ANIME["sequel"].id] = Card(ANIME["sequel"].id, "Anime 1 Season 2", "c", "", frozenset({"series:1"}))
    game.chains[0].offers[0] = ANIME["a1"].id
    assert act(game, first, choice="0")
    view = task(game, second)
    assert view["offers"][0]["taken"] is True
    assert not act(game, second, choice="0")


def test_own_picks_only_with_the_setting():
    game, _names = make_game(4)
    key = game.order[0]
    assert not act(game, key, choice="custom", card=ANIME["outside"].id)
    game, _names = make_game(4, custom=True)
    key = game.order[0]
    assert act(game, key, choice="custom", card=ANIME["outside"].id)
    assert game.chains[0].pick == ANIME["outside"].id
    assert game.cards[ANIME["outside"].id].tracks == ("Outside-OP1.webm",)       # its theme can play


def test_the_drawer_must_draw_something_and_strokes_only_land_on_their_own_step():
    game, _names = make_game(4)
    for key in game.order:
        do_task(game, key)                                      # the picks
    key = game.order[0]
    view = task(game, key)
    assert view["task"] == "draw" and view["target"]["title"] and "cover" not in view["target"]
    assert not act(game, key, choice="done", turn=view["step"])        # nothing drawn yet
    other = game.order[1]
    assert not game.submit(other, {"game": game.id, "kind": "ink", "turn": view["step"], "ops": [STROKE]}, 1)
    assert not game.submit(key, {"game": game.id, "kind": "ink", "turn": view["step"] + 999, "ops": [STROKE]}, 1)
    assert game.submit(key, {"game": game.id, "kind": "ink", "turn": view["step"], "ops": [STROKE]}, 1)
    assert act(game, key, choice="done", turn=view["step"])


def test_a_guesser_waits_for_the_drawing_then_gets_it_and_not_its_title():
    game, _names = make_game(4)
    for key in game.order:
        do_task(game, key)
    guesser = game.chains[0].steps[1].player
    view = task(game, guesser)
    assert view["task"] in ("wait", "draw")      # their own chain's drawing may come first
    drawer = game.chains[0].steps[0].player
    do_task(game, drawer)
    while task(game, guesser)["task"] == "draw":
        do_task(game, guesser)
    view = task(game, guesser)
    assert view["task"] == "guess" and "target" not in view
    uid, strokes, _redo, own, _ink = game.drawing_for(guesser)
    assert uid == view["step"] and strokes == [STROKE] and not own


def test_a_drawer_reloading_gets_their_strokes_and_undo_history_back():
    game, _names = make_game(4)
    for key in game.order:
        do_task(game, key)
    key = game.order[0]
    uid = task(game, key)["step"]
    assert game.submit(key, {"game": game.id, "kind": "ink", "turn": uid, "ops": [STROKE, STROKE, "u"]}, 1)
    got_uid, strokes, redo, own, _ink = game.drawing_for(key)
    assert got_uid == uid and strokes == [STROKE] and redo == [STROKE] and own


def test_the_screen_shows_progress_but_nothing_drawn_or_guessed():
    game, _names = make_game(4)
    do_task(game, game.order[0])
    view = game.view(30)
    rows = view["progress"]
    assert len(rows) == 4 and all(len(row["marks"]) == len(game.tasks[game.order[0]]) for row in rows)
    assert rows[0]["marks"][0]["state"] == "done"
    assert rows[1]["doing"] == "pick" and rows[1]["since"] == 30
    text = repr(view)
    assert not any(game.cards[card_id].title in text for chain in game.chains for card_id in chain.offers)


def test_a_ready_link_starts_timing_only_when_it_becomes_the_players_current_task():
    game, names = make_game(4)
    for key in game.order:
        assert do_task(game, key) == "pick"

    chain = game.chains[0]
    guess = chain.steps[1]
    assert do_task(game, chain.starter, 2) == "draw"
    assert task(game, guess.player, 29)["task"] == "draw"
    assert guess.opened is None

    assert do_task(game, guess.player, 30) == "draw"
    assert task(game, guess.player, 30)["step"] == guess.uid
    row = next(row for row in game.progress(33) if row["name"] == names[guess.player])
    assert row["doing"] == "guess" and row["since"] == 3
    assert do_task(game, guess.player, 34) == "guess"
    assert guess.seconds == 4


def test_players_who_sit_out_are_skipped_and_their_chain_ends_there():
    game, names = make_game(4)
    for key in game.order:
        do_task(game, key)
    drawer = game.chains[0].steps[0].player
    game.sit_out(drawer, True, 2)
    assert game.chains[0].ended == 0 and game.chains[0].steps[0].state == "skipped"
    play_all(game, 3)
    assert game.phase == "reveal"
    assert all(index != 0 for index, _position in game.reveal)       # nothing to show: its first drawing never came


def test_a_player_gone_too_long_is_skipped_but_not_at_once():
    game, names = make_game(4)
    gone = game.order[1]
    present = {key: name for key, name in names.items() if key != gone}
    game.synchronize_players(present, 1)
    game.tick(2)
    assert game.chains[1].pick is None and not game.chains[1].dropped
    game.tick(GONE_GRACE + 2)
    assert game.chains[1].dropped


def test_the_host_moving_play_on_passes_on_drawings_and_skips_the_rest():
    game, _names = make_game(4)
    for key in game.order:
        do_task(game, key)
    key = game.order[0]
    uid = task(game, key)["step"]
    assert game.submit(key, {"game": game.id, "kind": "ink", "turn": uid, "ops": [STROKE]}, 1)
    game.advance(2)
    assert game.chains[0].steps[0].state == "done"
    assert all(chain.steps[0].state == "skipped" for chain in game.chains[1:])


# ── the reveal ───────────────────────────────────────────────────────────
def test_the_starter_moves_their_chain_on_and_the_host_can_too():
    game, _names = make_game(4)
    now = play_all(game)
    assert game.phase == "reveal" and game.reveal_at == 0
    index = game.reveal[0][0]
    starter = game.chains[index].starter
    other = next(key for key in game.order if key != starter)
    view = game.view(now, other)
    assert view["can_next"] is False and game.view(now, starter)["can_next"] is True
    assert game.view(now, other, host=True)["can_next"] is True
    assert not act(game, other, now, choice="next", turn=0)
    assert not act(game, starter, now, choice="next", turn=5)          # a stale tap
    assert act(game, starter, now, choice="next", turn=0)
    assert game.reveal_at == 1
    assert game.submit(other, {"game": game.id, "phase": "reveal", "choice": "next", "turn": 1, "host": True}, now)


def test_the_starter_can_go_back_a_step_within_their_chain_without_scoring_twice():
    game, _names = make_game(4)
    now = play_all(game)
    starter = game.chains[game.reveal[0][0]].starter
    other = next(key for key in game.order if key != starter)
    assert not game.view(now, starter)["can_back"]                     # the intro: nothing before it
    assert not act(game, starter, now, choice="back", turn=0)
    assert act(game, starter, now, choice="next", turn=0)
    assert not game.view(now, starter)["can_back"]                     # the opening card: not back to the intro
    for at in range(1, 4):
        assert act(game, starter, now, choice="next", turn=at)
    points = dict(game.results)
    assert game.view(now, starter)["can_back"] and not game.view(now, other)["can_back"]
    assert not act(game, other, now, choice="back", turn=4)
    assert act(game, starter, now, choice="back", turn=4)
    view = game.view(now)
    assert game.reveal_at == 3 and view["reveal_back"] and view["reveal"]["position"] == 2
    assert act(game, starter, now, choice="next", turn=3)
    assert not game.view(now)["reveal_back"]
    assert dict(game.results) == points                     # the guess shown again didn't score again
    for at in range(4, 7):
        assert act(game, starter, now, choice="next", turn=at)
    assert game.reveal_at == 7 and game.view(now)["reveal"]["intro"]      # the next chain's intro
    assert game.submit(other, {"game": game.id, "phase": "reveal", "choice": "back", "turn": 7, "host": True},
                       now) is False                        # not back into the chain before, even for the host


def test_a_step_gone_back_to_replays_quietly():
    from _app_scripts.queue_round.doodle_chain_stage import Stage
    game, _names = make_game(4)
    now = play_all(game)
    starter = game.chains[game.reveal[0][0]].starter
    for at in range(3):
        act(game, starter, now, choice="next", turn=at)
    stage = Stage.__new__(Stage)
    stage.now, stage.moved_at = now + 5, now                # well after the guess turned over
    assert stage._latest_sound(game.view(now + 5)) == ("right", 3)
    act(game, starter, now + 5, choice="next", turn=3)
    act(game, starter, now + 5, choice="back", turn=4)      # back to the first guess
    assert stage._latest_sound(game.view(now + 5)) is None


def test_each_chain_opens_on_an_intro_with_no_theme_or_anime_yet():
    game, _names = make_game(4)
    now = play_all(game)
    view = game.view(now)
    reveal = view["reveal"]
    assert reveal["intro"] and reveal["steps"] == [] and view["playing"] is None
    assert len(reveal["players"]) == 4                     # who drew and guessed, in order
    assert reveal["length"] == 4 and reveal["chain_number"] == 1


def test_a_guess_waits_face_down_before_it_scores_or_changes_the_theme():
    game, _names = make_game(4)
    now = play_all(game, guesses={1: ANIME["outside"].id})
    starter = game.chains[game.reveal[0][0]].starter
    pick = game.chains[game.reveal[0][0]].pick
    for at in range(3):
        act(game, starter, now, choice="next", turn=at)     # to the first guess
    assert game.held(now) and game.view(now)["playing"] == pick
    game.tick(now + 1)
    assert not game.results                                 # still face down: no points yet
    game.tick(now + 2)
    assert game.view(now + 2)["playing"] == ANIME["outside"].id
    assert game.view(now + 2)["reveal"]["steps"][-1]["points"] == 0
    drawing = game.chains[game.reveal[0][0]].steps[0]
    assert drawing.uid not in game.scored                   # a wrong guess: nothing to score...
    act(game, starter, now + 2, choice="next", turn=3)
    assert game.view(now + 2)["playing"] == ANIME["outside"].id


def test_revealed_points_keep_the_awarded_amount_when_the_step_is_replayed():
    game, _names = make_game(4, points=3)
    now = play_all(game)
    starter = game.chains[0].starter
    for at in range(3):
        assert act(game, starter, now, choice="next", turn=at)
    assert game.view(now)["reveal"]["steps"][-1]["points"] == 0
    game.tick(now + 2)
    assert game.view(now + 2)["reveal"]["steps"][-1]["points"] == 3
    scores = dict(game.results)
    assert sorted(scores.values()) == [3, 3]

    assert game.change_settings(now + 2, points=5)
    assert act(game, starter, now + 2, choice="next", turn=3)
    assert act(game, starter, now + 2, choice="back", turn=4)
    assert game.view(now + 2)["reveal"]["steps"][-1]["points"] == 3
    assert dict(game.results) == scores


def test_moving_on_before_a_guess_turns_over_still_scores_it():
    game, _names = make_game(4)
    now = play_all(game)
    starter = game.chains[game.reveal[0][0]].starter
    for at in range(4):
        act(game, starter, now, choice="next", turn=at)     # past the first guess at once
    assert sum(game.results.values()) == 2


def test_a_chain_whose_starter_has_gone_moves_on_by_itself():
    game, names = make_game(4)
    now = play_all(game)
    starter = game.chains[game.reveal[0][0]].starter
    game.synchronize_players({key: name for key, name in names.items() if key != starter}, now)
    game.tick(now + 1)
    assert game.reveal_at == 0
    game.tick(now + REVEAL_AUTO + 1)
    assert game.reveal_at == 1


def test_each_right_link_scores_the_artist_and_the_guesser_once_shown():
    game, _names = make_game(4, points=2)
    now = play_all(game, guesses={3: ANIME["outside"].id})       # every last guess drifts off
    assert not game.results
    reveal_all(game, now)
    assert game.phase == "finished"
    expected = {}
    for chain in game.chains:
        drawer, guesser = chain.steps[0].player, chain.steps[1].player
        expected[drawer] = expected.get(drawer, 0) + 2
        expected[guesser] = expected.get(guesser, 0) + 2
    assert dict(game.results) == expected


def test_the_screen_gets_the_drawings_and_the_players_do_not():
    game, _names = make_game(4)
    now = play_all(game)
    game.reveal_at = 2                  # the first drawing
    screen = game.view(now)["reveal"]
    player = game.view(now, game.order[0])["reveal"]
    assert screen["steps"][0]["strokes"] == [STROKE]
    assert "strokes" not in player["steps"][0]


def test_the_theme_follows_the_chain_when_a_guess_gets_another_anime():
    game, _names = make_game(4)
    now = play_all(game, guesses={1: ANIME["outside"].id})
    index = game.reveal[0][0]
    pick = game.chains[index].pick
    game.reveal_at = 1
    assert game.playing() == pick                       # the start
    game.reveal_at = 3                                  # the first guess shown
    assert game.playing() == ANIME["outside"].id
    end = game.view(now + 5)
    assert end["playing"] == ANIME["outside"].id


def test_the_ending_shows_where_it_started_beside_its_last_guess():
    game, _names = make_game(4)
    now = play_all(game)
    game.reveal_at = 6                                  # chain one's end: intro, start, four steps, end
    reveal = game.view(now)["reveal"]
    assert reveal["end"] and reveal["home"] and reveal["drawings"] == 2
    assert reveal["last"]["id"] == reveal["start"]["id"]


def test_right_guess_takes_any_season_of_the_anime():
    first = Card("mal:1", "One", "c", "", frozenset({"series:1", "mal:1"}))
    sequel = Card("mal:900", "One S2", "c", "", frozenset({"series:1", "mal:900"}))
    other = Card("mal:2", "Two", "c", "", frozenset({"series:2", "mal:2"}))
    assert right_guess(sequel, first) and not right_guess(other, first)


def test_the_session_log_has_every_chain_and_the_points():
    game, _names = make_game(4)
    now = play_all(game)
    reveal_all(game, now)
    record = game.turn_record()
    assert len(record["chains"]) == 4
    assert all(len(chain["steps"]) == 4 for chain in record["chains"])
    assert sum(record["points"].values()) == sum(game.results.values())


# ── the screen ───────────────────────────────────────────────────────────
def test_header_says_whose_chain_and_the_step():
    from _app_scripts.queue_round.doodle_chain_stage import header_text, info_text
    game, _names = make_game(4)
    assert header_text(game.view(1)) == "PASS IT ON"
    now = play_all(game)
    view = game.view(now)
    starter = view["reveal"]["starter"].upper()
    assert header_text(view) == "CHAIN 1 OF 4"           # its intro
    game.reveal_at = 1
    assert header_text(game.view(now)) == f"{starter}'S CHAIN"
    game.reveal_at = 2
    assert header_text(game.view(now)) == f"{starter}'S CHAIN · STEP 1/4"
    assert info_text(game.view(now)) is None            # the foot of the screen is the info popup's


def test_the_board_draws_every_phase(monkeypatch):
    from PIL import Image
    from mpv_fake import Player as FakeMpv
    from _app_scripts.playback import osd_text, progress_bar
    from _app_scripts.queue_round import party_stage
    from _app_scripts.queue_round.doodle_chain_stage import Stage

    monkeypatch.setattr(progress_bar, "update_party_progress_bar", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(osd_text, "set_countdown", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(osd_text, "set_floating_text", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(osd_text, "osd_command", lambda *_args: None)
    monkeypatch.setattr(party_stage, "_fetch_cover", lambda _url: party_stage.Art(Image.new("RGBA", (70, 100), "red")))
    frames = []
    stage = Stage(SimpleNamespace(_p=FakeMpv(frames), get_osd_size=lambda: (1280, 720)))
    game, _names = make_game(4, start=False)
    stage.render(game.view(0), 0, 1)
    game.advance(0)
    game.advance(0)
    stage.render(game.view(1), 1, 2)
    now = play_all(game)
    sounds = []
    for revision in range(3, 40):
        if game.phase != "reveal":
            break
        stage.render(game.view(now), now, revision)
        stage.render(game.view(now + 3), now + 3, revision)     # a drawing replayed in full
        sounds.append(stage.frame_sound)
        starter = game.chains[game.reveal[game.reveal_at][0]].starter
        act(game, starter, now, choice="next", turn=game.reveal_at)
        now += 4
    stage.render(game.view(now), now, 99)
    assert frames
    assert sounds[:7] == [("clue", 0), ("card_up", 1), None, ("right", 3), None, ("right", 5), ("tada", 6)]


def test_a_chain_intro_keeps_the_last_theme_playing():
    from _app_scripts.queue_round.doodle_chain import Session
    session = Session.__new__(Session)
    session.last_card = "mal:3"
    assert session._clip_card({"phase": "reveal", "playing": None}) == "mal:3"
    assert session._clip_card({"phase": "reveal", "playing": "mal:4"}) == "mal:4"
    assert session._clip_card({"phase": "play", "playing": None}) is None
