import random
from collections import Counter

import pytest

from _app_scripts.queue_round.imposter_game import (
    CLUE_STEP, CLUES_ALL_IN, GRID, VOTES_ALL_IN, Card, Game, Settings, Theme, clue_problem,
)


def make_deck(themes=3, per_theme=24):
    cards, theme_list = [], []
    for index in range(themes):
        ids = []
        for number in range(per_theme):
            card = Card(f"t{index}c{number}", f"Anime {index} {number} Story", "https://example.com/c.png",
                        tier=number % 3, series=f"series {index} {number // 2 * 2 if number < 6 else number}")
            cards.append(card)
            ids.append(card.id)
        theme_list.append(Theme("tag", f"Theme {index}", f"Theme {index}", tuple(ids)))
    return cards, theme_list


def make_game(players=4, start=True, rng=None, **settings):
    cards, themes = make_deck()
    game = Game(cards, themes, Settings(**settings), rng=rng or random.Random(7))
    names = {f"seat{i}": f"Player {i}" for i in range(players)}
    game.synchronize_players(names, 0)
    if start:
        game.advance(0)
        game.advance(0)
    return game, names


def act(game, key, now, **fields):
    return game.submit(key, {"game": game.id, "turn": game.turn, "phase": game.phase, **fields}, now)


def give_clues(game, now):
    for index, key in enumerate(game.round_players):
        assert act(game, key, now, clue=f"word{index}")


def seat(game, key):
    return game.rotation.index(key)


def to_vote(game, now):
    give_clues(game, now)
    game.advance(now)                     # the first clue in the spotlight
    while game.phase == "reveal":
        game.advance(now)
    assert game.phase == "vote"


def test_a_round_deals_a_grid_of_anime_from_different_series_and_one_imposter():
    game, names = make_game()
    assert game.phase == "clue" and game.remaining(0) == Settings().clue
    assert len(game.grid) == GRID == len(set(game.grid)) and game.secret in game.grid
    assert len({game.cards[card].series for card in game.grid}) == GRID       # sequels never share a grid
    tiers = Counter(game.cards[card].tier for card in game.grid)
    assert max(tiers.values()) - min(tiers.values()) <= 1                    # popularity groups mixed evenly
    assert game.imposter in game.round_players == list(names)
    for key in names:
        view = game.view(0, key)
        assert view["theme"] == game.theme.label and len(view["grid"]) == GRID
        if key == game.imposter:
            assert view["role"] == "imposter" and view["secret"] is None
        else:
            assert view["role"] == "innocent" and view["secret"] == game.secret
    assert game.view(0)["secret"] is None and game.view(0)["imposter"] is None      # the TV never gives it away


def test_the_imposter_is_picked_at_random_every_round():
    game, names = make_game(rng=random.Random(1))
    picked = []
    for now in range(1, 40):
        picked.append(game.imposter)
        assert not game.clues
        game.advance(now)                 # no clues: skip to a new grid
        assert game.view(now)["skipped"] == "Round skipped: nobody gave a clue."
    counts = Counter(picked)
    assert set(counts) == set(names)
    assert any(a == b for a, b in zip(picked, picked[1:]))      # nothing stops the same player twice in a row


def test_clues_are_one_word_and_innocents_cant_use_the_title():
    assert clue_problem("two words") == "One word only."
    assert clue_problem("x" * 30) == "Keep it under 24 letters."
    assert clue_problem("story", "Anime 3 Story") == "No words from the title."
    assert clue_problem("Story!", "Anime 3 Story") == "No words from the title."
    assert clue_problem("ok", "Anime 3 Story") is None and clue_problem("3", "Anime 3 Story") is None     # short words are fine
    game, _names = make_game()
    innocent = next(key for key in game.round_players if key != game.imposter)
    assert not act(game, innocent, 1, clue="Story")
    assert act(game, game.imposter, 1, clue="Story")              # the imposter doesn't know the title
    assert act(game, innocent, 1, clue="Sunset")
    assert act(game, innocent, 2, clue="Dusk")                     # clues can change until time's up


def test_everyone_in_cuts_the_clock_and_clues_come_up_one_at_a_time():
    game, _names = make_game()
    give_clues(game, 5)
    assert game.deadline == 5 + CLUES_ALL_IN
    game.tick(5 + CLUES_ALL_IN)
    assert game.phase == "reveal" and game.view(8)["spotlight"] == game.seats[game.round_players[0]].name
    revealed = [player["clue"] for player in game.view(8)["players"]]
    assert revealed[0] and not any(revealed[1:])
    assert game.remaining(8) == pytest.approx(CLUE_STEP)
    for _ in game.round_players:
        game.tick(game.deadline)
    assert game.phase == "vote" and all(player["clue"] for player in game.view(30)["players"])


def test_votes_are_private_changeable_and_never_for_yourself():
    game, names = make_game()
    to_vote(game, 1)
    first, second, third, fourth = game.round_players
    assert not act(game, first, 2, seat=seat(game, first))
    assert act(game, first, 2, seat=seat(game, second)) and act(game, first, 3, seat=seat(game, third))
    assert game.votes[first] == third
    assert game.view(3)["votes"] == [] and game.view(3, second)["own_vote"] is None    # who voted for whom waits
    assert [player["voted"] for player in game.view(3)["players"]] == [True, False, False, False]
    for key in (second, third, fourth):
        act(game, key, 4, seat=seat(game, first))
    assert game.deadline == 4 + VOTES_ALL_IN


def play_to_answer(game, votes, guess=None, now=10):
    """votes: {voter: suspect}. Plays the verdict through to the answer (with the imposter's guess if caught)."""
    for voter, suspect in votes.items():
        assert act(game, voter, now, seat=seat(game, suspect))
    game.advance(now)                     # the votes fly
    while game.phase == "verdict":
        game.advance(now)                 # every required accusation and verdict
    if game.phase == "guess":
        if guess:
            assert act(game, game.imposter, now, card=guess)
            assert game.phase == "guess_build"
            for key in [None, *game.round_players]:
                view = game.view(now, key)
                assert view["guess"] is None and view["outcome"] is None and not view["can_guess"]
            assert not game.view(now, game.imposter)["secret"]
            assert not act(game, game.imposter, now, card=game.secret)
            game.advance(game.deadline)
            assert game.phase == "guess_reveal"
            assert game.view(game.clock_start)["guess"] == guess
            assert game.view(game.clock_start)["secret"] is None
            assert game.view(game.clock_start, game.imposter)["secret"] is None
            assert game.outcome is None
            game.advance(game.deadline)
        else:
            game.advance(now)
    assert game.phase == "answer"


@pytest.fixture
def round_at_vote():
    game, names = make_game(5)
    to_vote(game, 1)
    innocents = [key for key in game.round_players if key != game.imposter]
    return game, names, innocents


def test_caught_and_guessing_wrong_rewards_every_innocent(round_at_vote):
    game, _names, innocents = round_at_vote
    imposter = game.imposter
    wrong = next(card for card in game.grid if card != game.secret)
    votes = {innocents[0]: imposter, innocents[1]: imposter, innocents[2]: imposter, innocents[3]: innocents[0],
             imposter: innocents[0]}
    play_to_answer(game, votes, guess=wrong)
    assert game.caught and game.outcome == "caught"
    assert game.results == {innocents[0]: 3, innocents[1]: 3, innocents[2]: 3, innocents[3]: 2}
    view = game.view(11)
    assert view["imposter"] == game.seats[imposter].name and view["secret"] == game.secret and view["guess"] == wrong


def test_caught_but_guessing_the_anime_still_wins(round_at_vote):
    game, _names, innocents = round_at_vote
    votes = {key: game.imposter for key in innocents}
    play_to_answer(game, votes, guess=game.secret)
    assert game.outcome == "guessed"
    assert game.results == {game.imposter: 3, **{key: 1 for key in innocents}}


@pytest.mark.parametrize("tie_accuses", [True, False])
def test_a_tie_involving_the_imposter_follows_the_setting(tie_accuses):
    game, _names = make_game(5, tie_accuses_imposter=tie_accuses)
    to_vote(game, 1)
    innocents = [key for key in game.round_players if key != game.imposter]
    votes = {innocents[0]: game.imposter, innocents[1]: game.imposter,
             innocents[2]: innocents[3], innocents[3]: innocents[2], game.imposter: innocents[2]}
    play_to_answer(game, votes)
    if tie_accuses:
        assert game.accused == game.imposter and game.caught and game.outcome == "caught"
        assert game.view(game.clock_start)["accused_tied"]
        assert game.results == {innocents[0]: 3, innocents[1]: 3, innocents[2]: 2, innocents[3]: 2}
    else:
        assert game.accused is None and not game.caught and game.outcome == "escaped"
        assert not game.view(game.clock_start)["accused_tied"]
        assert game.turn_record()["accusations"] == []
        assert game.results == {innocents[0]: 1, innocents[1]: 1, game.imposter: 4}


def test_a_tie_between_innocents_catches_nobody_and_an_unvoted_imposter_scores_most():
    game, _names = make_game(5)
    to_vote(game, 1)
    a, b, c, d = [key for key in game.round_players if key != game.imposter]
    play_to_answer(game, {game.imposter: a, b: a, a: b, c: b, d: game.imposter})
    assert game.accused is None and game.outcome == "escaped"
    game2, _names2 = make_game(4)
    to_vote(game2, 1)
    others = [key for key in game2.round_players if key != game2.imposter]
    play_to_answer(game2, {others[0]: others[1], others[1]: others[2], others[2]: others[1]})
    assert game2.accused == others[1] and not game2.caught and game2.outcome == "unseen"
    assert game2.results == {game2.imposter: 5}


@pytest.mark.parametrize("imposter_position", [0, 1, 2])
def test_tied_suspects_are_revealed_in_shuffled_order_and_stop_at_the_imposter(monkeypatch, imposter_position):
    game, names = make_game(6)
    to_vote(game, 1)
    imposter = game.imposter
    a, b, c, d, e = [key for key in game.round_players if key != imposter]
    votes = {a: imposter, b: imposter, imposter: a, c: a, d: b, e: b}
    order = [a, b]
    order.insert(imposter_position, imposter)

    def shuffle(suspects):
        assert set(suspects) == set(order)
        suspects[:] = order

    monkeypatch.setattr(game.rng, "shuffle", shuffle)
    for voter, suspect in votes.items():
        assert act(game, voter, 2, seat=seat(game, suspect))
    game.advance(game.deadline)
    assert game.verdict_stage == "tokens"
    assert game.view(game.clock_start)["accused"] is None
    cleared = []
    for key in order[:imposter_position + 1]:
        game.advance(game.deadline)
        view = game.view(game.clock_start)
        assert view["verdict_stage"] == "accuse" and view["accused"] == names[key]
        assert view["imposter"] is None and view["caught"] is None
        assert view["cleared"] == cleared
        game.advance(game.deadline)
        if key != imposter:
            cleared.append(names[key])
        for viewer in (None, *game.round_players):
            view = game.view(game.clock_start, viewer)
            assert view["verdict_stage"] == "verdict"
            assert view["cleared"] == cleared
            assert view["imposter"] == (names[imposter] if key == imposter else None)
            assert view["caught"] == (key == imposter)

    game.advance(game.deadline)
    assert game.phase == "guess" and game.accused == imposter
    game.advance(game.deadline)
    assert game.outcome == "caught"
    assert game.turn_record()["accusations"] == cleared + [names[imposter]]


def test_all_tied_innocents_are_cleared_before_the_imposter_is_revealed():
    game, names = make_game(5)
    to_vote(game, 1)
    imposter = game.imposter
    a, b, c, d = [key for key in game.round_players if key != imposter]
    votes = {imposter: a, b: a, a: b, c: b, d: imposter}
    for voter, suspect in votes.items():
        assert act(game, voter, 2, seat=seat(game, suspect))
    game.advance(game.deadline)
    assert set(game.suspects) == {a, b}
    for key in game.suspects:
        game.advance(game.deadline)
        assert game.view(game.clock_start)["accused"] == names[key]
        game.advance(game.deadline)
        view = game.view(game.clock_start)
        assert view["imposter"] is None and view["caught"] is False
        assert view["cleared"][-1] == names[key]
    game.advance(game.deadline)
    view = game.view(game.clock_start)
    assert game.verdict_stage == "escape" and view["imposter"] == names[imposter]
    assert view["cleared"] == [names[key] for key in game.suspects]
    assert not view["can_guess"] and game.rounds == 0
    game.advance(game.deadline)
    assert game.outcome == "escaped" and game.results == {d: 1, imposter: 4}
    assert game.turn_record()["accusations"] == [names[key] for key in game.suspects]


def test_points_follow_the_settings_and_rounds_end_the_game():
    game, _names = make_game(4, found=2, caught=0, rounds=1)
    to_vote(game, 1)
    innocents = [key for key in game.round_players if key != game.imposter]
    play_to_answer(game, {key: game.imposter for key in innocents})
    assert game.results == {key: 2 for key in innocents}      # found 2, caught 0
    game.advance(20)
    assert game.phase == "recap" and game.view(20)["last_turn"]
    game.advance(21)
    assert game.phase == "finished"
    record = game.turn_record()
    assert record["outcome"] == "caught" and "filename" not in record and record["theme"] == game.theme.label


def test_next_with_clues_in_moves_on_rather_than_skipping():
    game, _names = make_game()
    turn = game.turn
    assert act(game, game.round_players[0], 1, clue="Sunset")
    assert act(game, game.round_players[1], 1, clue="Ocean")
    game.advance(2)
    assert game.phase == "reveal" and game.turn == turn


def test_a_round_with_one_clue_or_one_vote_is_skipped():
    game, _names = make_game()
    turn = game.turn
    assert act(game, game.round_players[0], 1, clue="Sunset")
    game.advance(2)                       # nothing to compare one clue with
    assert game.phase == "clue" and game.turn == turn + 1 and game.rounds == 0
    assert game.view(2)["skipped"] == "Round skipped: only one clue."
    to_vote(game, 3)
    assert game.view(3)["skipped"] == ""
    voter, suspect = game.round_players[:2]
    assert act(game, voter, 4, seat=seat(game, suspect))
    game.advance(5)                       # one vote can't accuse anyone, or let the imposter slip by unseen
    assert game.phase == "clue" and game.rounds == 0 and game.results == {}
    assert game.view(5)["skipped"] == "Round skipped: only one vote."
    to_vote(game, 6)
    game.advance(7)
    assert game.view(7)["skipped"] == "Round skipped: nobody voted."


# ── the board ────────────────────────────────────────────────────────────
def make_stage(monkeypatch, size=(1920, 1080)):
    from types import SimpleNamespace
    from PIL import Image
    from _app_scripts.playback import osd_text
    from _app_scripts.queue_round import party_stage
    from _app_scripts.queue_round.imposter_stage import Stage

    labels = {}
    monkeypatch.setattr(osd_text, "set_countdown", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(osd_text, "set_floating_text", lambda name, value, **_kwargs: labels.__setitem__(name, value))
    monkeypatch.setattr(osd_text, "osd_command", lambda *_args: None)
    monkeypatch.setattr(party_stage, "_fetch_cover", lambda _url: party_stage.Art(Image.new("RGBA", (70, 100), "red")))
    frames = []
    from mpv_fake import Player as FakeMpv
    backend = FakeMpv(frames)
    return Stage(SimpleNamespace(_p=backend, get_osd_size=lambda: size)), frames, labels


def to_verdict(game):
    """Everyone but the Imposter votes for them; the Imposter votes for someone else. Returns at the verdict."""
    to_vote(game, 1)
    other = next(key for key in game.round_players if key != game.imposter)
    for key in game.round_players:
        assert act(game, key, 2, seat=seat(game, other if key == game.imposter else game.imposter))
    game.advance(game.deadline)
    assert game.phase == "verdict"


def panels_while_pumped(monkeypatch, stage, game, start, seconds):
    """Pump the board like the session (every 65 ms) once its covers are in; every centre message painted, as
    (how far it had grown in, its lines)."""
    stage.render(game.view(start), start, 1)
    for job in list(stage.art.values()):
        job.result()
    painted = []
    monkeypatch.setattr(stage, "_center_panel",
                        lambda _canvas, _view, _layout, lines, appear=1.0: painted.append((appear, lines)))
    for step in range(round(seconds / .065) + 1):
        stage.render(game.view(start + step * .065), start + step * .065, 1)
    return painted


def test_the_accusation_paints_again_once_its_words_are_in(monkeypatch):
    """"Aiko is…" grows in, and its words only show most of the way there: painted once at the start and never
    again, the TV held an empty dark panel over the grid."""
    from _app_scripts.queue_round.imposter_game import ACCUSE_SECONDS
    game, _names = make_game(4)
    to_verdict(game)
    game.advance(game.deadline)
    assert game.verdict_stage == "accuse"
    stage, _frames, _labels = make_stage(monkeypatch)
    painted = panels_while_pumped(monkeypatch, stage, game, game.deadline - ACCUSE_SECONDS, 1.0)
    assert painted and painted[-1][0] >= 1 and painted[0][0] < 1


def test_a_caught_imposter_is_told_on_the_tv_they_get_a_last_guess(monkeypatch):
    from _app_scripts.queue_round.imposter_stage import GUESS_PANEL
    game, names = make_game(4)
    to_verdict(game)
    while game.phase == "verdict":
        game.advance(game.deadline)
    assert game.phase == "guess" and game.remaining(game.deadline - Settings().guess) == 30
    stage, _frames, labels = make_stage(monkeypatch)
    start = game.deadline - game.settings.guess
    painted = panels_while_pumped(monkeypatch, stage, game, start, GUESS_PANEL + 1)
    shown = [lines for appear, lines in painted if appear >= 1]
    assert shown and shown[0][0] == ("chip", names[game.imposter]) and shown[0][1][0] == "gets one last guess!"
    assert "player page" in shown[0][2][0] and "+3 PTS" in shown[0][2][0]
    assert labels[stage.INFO] == f"LAST GUESS: {names[game.imposter]}"
    painted.clear()
    stage.render(game.view(start + GUESS_PANEL + 2), start + GUESS_PANEL + 2, 1)
    assert not painted          # then the grid, for everyone to guess along


def test_the_last_guess_gets_30_seconds_and_the_old_default_moves_up():
    from _app_scripts.queue_round import imposter
    try:
        imposter.load_settings({"guess": 20, "version": 1})     # the old default
        assert imposter.settings_config()["guess"] == 30
        imposter.load_settings({"guess": 20, "version": 2})     # picked since
        assert imposter.settings_config()["guess"] == 20
        assert imposter.settings_config()["tie_accuses_imposter"] is True
        imposter.load_settings({"guessed": 2, "version": 2})  # the old scoring default
        assert imposter.settings_config()["guessed"] == 3
        imposter.load_settings({"guessed": 4, "version": 2})  # customized scoring
        assert imposter.settings_config()["guessed"] == 4
        imposter.load_settings({"guessed": 2, "version": 3})  # deliberately set after the change
        assert imposter.settings_config()["guessed"] == 2
        imposter.load_settings({"tie_accuses_imposter": False})
        assert imposter.settings_config()["tie_accuses_imposter"] is False
    finally:
        imposter.load_settings({})
