from unittest.mock import Mock

import pytest


@pytest.fixture(scope="module")
def effects():
    """Every effect, made once for the tests that listen to them all."""
    from _app_scripts.queue_round.party_sounds import NAMES, build

    return {name: build(name) for name in NAMES}


def test_a_silenced_cue_stays_consumed_and_the_next_beat_uses_the_live_volume(monkeypatch):
    from core.game_state import state
    from _app_scripts.queue_round import party_sounds
    from _app_scripts.toggles import audio_toggles

    sound = Mock(get_num_channels=lambda: 1)
    monkeypatch.setattr(party_sounds, "_sound", lambda _name: sound)
    monkeypatch.setattr(party_sounds.pygame.mixer, "get_init", lambda: (44100, -16, 2))
    monkeypatch.setattr(state.controls, "volume_level", 100)
    monkeypatch.setattr(state.controls, "party_effects_volume", .5)
    monkeypatch.setattr(state.controls, "disable_video_audio", True)
    effects = party_sounds.PartySounds()
    scene = (1, "ready")
    effects.update(scene, ("tick_3", 3), quiet=False)
    monkeypatch.setattr(state.controls, "disable_video_audio", False)
    effects.update(scene, ("tick_3", 3), quiet=False)
    sound.play.assert_not_called()

    effects.update(scene, ("tick_2", 2), quiet=False)
    sound.set_volume.assert_called_once_with(audio_toggles.mixer_volume() * .5)
    effects.update(scene, ("tick_2", 2), quiet=True)
    sound.stop.assert_called_once()
    effects.update(scene, ("tick_2", 2), quiet=False)
    monkeypatch.setattr(state.controls, "party_effects_volume", 0)
    effects.update(scene, ("tick_1", 1), quiet=False)
    sound.play.assert_called_once()


def test_every_effect_lands_on_its_frame_and_ends_without_a_click(effects):
    import numpy as np
    from _app_scripts.queue_round.party_sounds import RATE

    for name, sound in effects.items():
        assert sound.ndim == 2 and sound.shape[1] == 2 and len(sound) > RATE * .2, name
        level = np.abs(sound).max(axis=1)
        assert level.max() < 10 ** (-.9 / 20), name                     # never clips
        assert np.argmax(level > level.max() * .3) < RATE * .005, name   # hits within 5 ms of its cue
        assert level[-1] < level.max() * .01, name                       # dies away instead of cutting off


def test_the_countdown_climbs_to_go():
    import numpy as np
    from _app_scripts.queue_round.party_sounds import RATE, build

    def pitch(name):
        mono = build(name).mean(axis=1)[:RATE // 10]
        spectrum = np.abs(np.fft.rfft(mono * np.hanning(len(mono)), 1 << 16))
        return np.fft.rfftfreq(1 << 16, 1 / RATE)[np.argmax(spectrum)]

    numbers = [pitch(f"tick_{n}") for n in (5, 4, 3, 2, 1)]
    assert numbers == sorted(numbers) and len(set(numbers)) == 5


def test_each_effect_keeps_its_weight_on_a_small_speaker(effects):
    """TV and laptop speakers drop what's under about 200 Hz: an effect has to be heard without it."""
    import numpy as np
    from _app_scripts.queue_round.party_sounds import _biquad, _loudest

    for name, sound in effects.items():
        small = np.stack([_biquad(_biquad(sound[:, side], "hp", 200), "hp", 200) for side in range(2)], axis=1)
        assert _loudest(sound) - _loudest(small) < 7, name


def test_right_guesses_climb_a_step_at_a_time():
    """Fan Art's right guesses: the first on E6, each after it a step higher; past the sixth they stay on top."""
    import numpy as np
    from _app_scripts.queue_round.party_sounds import GOT_IT_STEPS, RATE, build

    def pitch(name):
        mono = build(name).mean(axis=1)[:RATE // 12]          # the first bell, before the second comes in
        spectrum = np.abs(np.fft.rfft(mono * np.hanning(len(mono)), 1 << 16))
        return np.fft.rfftfreq(1 << 16, 1 / RATE)[np.argmax(spectrum)]

    pitches = [pitch(f"got_it_{place}") for place in range(1, GOT_IT_STEPS + 1)]
    assert pitches == sorted(pitches) and len(set(pitches)) == GOT_IT_STEPS
    assert abs(pitches[0] - 1318.5) < 5


def test_each_raise_on_a_lot_hits_a_step_higher():
    """Bidding War's bids: the first on A4, each raise a step up; past the eighth they stay on top. Measured on the
    bell two octaves over the stab, which rings on once the stab's filter has closed."""
    import numpy as np
    from _app_scripts.queue_round.party_sounds import BID_STEPS, RATE, build

    def pitch(name):
        mono = build(name).mean(axis=1)[int(RATE * .35):int(RATE * .6)]
        spectrum = np.abs(np.fft.rfft(mono * np.hanning(len(mono)), 1 << 16))
        freqs = np.fft.rfftfreq(1 << 16, 1 / RATE)
        band = (freqs > 1500) & (freqs < 4000)
        return freqs[band][np.argmax(spectrum[band])]

    pitches = [pitch(f"bid_{step}") for step in range(1, BID_STEPS + 1)]
    assert pitches == sorted(pitches) and len(set(pitches)) == BID_STEPS
    assert abs(pitches[0] - 4 * 440) < 10


@pytest.mark.parametrize("game", ["safe_bet", "majority", "whod_win", "fake_title", "timeline", "higher_lower",
                                  "imposter", "storyteller", "hot_takes", "fan_art", "plot_points", "vibe_check",
                                  "bidding_war", "witness", "casting", "cash_out", "getting_warmer", "ranking",
                                  "not_this_year", "bingo", "abridged", "overlap", "doodle_chain", "key_frame"])
def test_each_board_makes_its_own_effects_ahead(game):
    import importlib
    from _app_scripts.queue_round.party_sounds import NAMES

    sounds = importlib.import_module(f"_app_scripts.queue_round.{game}_stage").Stage.SOUNDS
    assert sounds and set(sounds) <= set(NAMES)


def test_an_effect_that_cant_be_made_is_logged_and_the_board_carries_on(monkeypatch):
    from core import app_logging
    from core.game_state import state
    from _app_scripts.queue_round import party_sounds

    logged = []
    monkeypatch.setattr(party_sounds.pygame.mixer, "get_init", lambda: (44100, -16, 2))
    monkeypatch.setattr(state.controls, "volume_level", 100)
    monkeypatch.setattr(state.controls, "party_effects_volume", 1.0)
    monkeypatch.setattr(state.controls, "disable_video_audio", False)
    monkeypatch.setattr(app_logging, "log_exception", logged.append)
    effects = party_sounds.PartySounds()
    effects.update((1, "result"), ("no_such_effect", 0), quiet=False)
    assert effects.playing is None and logged == ["Party sound no_such_effect couldn't be played"]


# ── each game's moments, played out on its board ────────────────────────────
FRAME = 1 / 30


def make_board(monkeypatch, stage_cls):
    """A game's board on a fake mpv, its effects noted instead of played: (stage, [(effect, when)], clock)."""
    from types import SimpleNamespace
    from PIL import Image
    from mpv_fake import Player as FakeMpv
    from _app_scripts.playback import osd_text
    from _app_scripts.queue_round import party_sounds, party_stage
    from _app_scripts.toggles import audio_toggles

    monkeypatch.setattr(osd_text, "set_countdown", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(osd_text, "set_floating_text", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(osd_text, "osd_command", lambda *_args: None)
    monkeypatch.setattr(party_stage, "_fetch_cover", lambda _url: party_stage.Art(Image.new("RGBA", (70, 100), "red")))
    monkeypatch.setattr(party_sounds, "warm_up", lambda _names: None)
    played, clock = [], [0.0]
    monkeypatch.setattr(party_sounds, "_sound", lambda name: Mock(play=lambda: played.append((name, clock[0])),
                                                                  get_num_channels=lambda: 0))
    monkeypatch.setattr(party_sounds.pygame.mixer, "get_init", lambda: (44100, -16, 2))
    monkeypatch.setattr(audio_toggles, "mixer_volume", lambda: 1.0)
    stage = stage_cls(SimpleNamespace(_p=FakeMpv([]), get_osd_size=lambda: (1920, 1080)))
    return stage, played, clock


def pump(stage, clock, game, start, seconds, until=None):
    """The board as the session runs it: a frame every 1/30 s, the game on its own clock. Stops early once
    until(game) holds; returns the time it got to."""
    now = start
    while now < start + seconds - 1e-9 and not (until and until(game)):
        clock[0] = now
        game.tick(now)
        stage.render(game.view(now), now, game.revision)
        now += FRAME
    return now


def names(played):
    return [name for name, _at in played]


@pytest.mark.parametrize("plan, sound", [(("right", "far", "close"), "slot_right"),
                                         (("close", "far", "far"), "slot_close"),
                                         (("far", "far", "far"), "slot_none")])
def test_timeline_card_lands_with_how_the_picks_did(monkeypatch, plan, sound):
    import test_timeline_game as T
    from _app_scripts.queue_round.timeline_stage import LAND_TIME, Stage

    game, _names = T.make_game(players=3, start_cards=4)
    stage, played, clock = make_board(monkeypatch, Stage)
    correct = game._gaps_for(game.cards[game.current].year)
    gaps = len(game.columns()) + 1
    close = [gap for gap in (correct.start - 1, correct.stop) if 0 <= gap < gaps]
    far = [gap for gap in range(gaps) if gap not in correct and gap not in close]
    for key, how in zip(sorted(game.seats), plan):
        assert T.pick(game, key, {"right": correct.start, "close": close[0], "far": far[0]}[how], 1)
    game.advance(1)
    answer_at = game.deadline                 # the picks fly to their gaps, then the card drops
    pump(stage, clock, game, 1, answer_at - 1 + LAND_TIME + 2)
    assert names(played) == [sound]
    assert answer_at + LAND_TIME <= played[0][1] < answer_at + LAND_TIME + 2 * FRAME     # as it lands


def test_higher_or_lower_counts_up_then_says_which_way(monkeypatch):
    import test_higher_lower_game as T
    from _app_scripts.queue_round.higher_lower_game import COUNT_UP
    from _app_scripts.queue_round.higher_lower_stage import Stage
    from _app_scripts.queue_round.party_game import token_flight

    game, _names = T.make_game(players=3)
    stage, played, clock = make_board(monkeypatch, Stage)
    answer = T.truth(game)
    for key in sorted(game.seats):
        assert T.call(game, key, answer, 1)
    game.advance(1)
    pump(stage, clock, game, 1, token_flight(3) + COUNT_UP + 1)
    assert names(played) == ["count", answer]
    counting = 1 + token_flight(3)
    assert counting <= played[0][1] < counting + 2 * FRAME
    assert counting + COUNT_UP <= played[1][1] < counting + COUNT_UP + 2 * FRAME


def imposter_at_vote(seed=7):
    import random
    import test_imposter_game as T

    game, _names = T.make_game(5, rng=random.Random(seed))
    T.to_vote(game, 1)
    return game


def test_imposter_clues_each_pop_up(monkeypatch):
    import test_imposter_game as T
    from _app_scripts.queue_round.imposter_game import CLUE_STEP
    from _app_scripts.queue_round.imposter_stage import Stage

    game, _names = T.make_game(4)
    stage, played, clock = make_board(monkeypatch, Stage)
    T.give_clues(game, 1)
    game.advance(1)
    pump(stage, clock, game, 1, 2 * CLUE_STEP + .5)
    assert names(played) == ["clue", "clue", "clue"]
    assert [at - 1 for _name, at in played] == pytest.approx([0, CLUE_STEP, 2 * CLUE_STEP], abs=2 * FRAME)


@pytest.mark.parametrize("vote, guess, sounds", [("imposter", "wrong", ["accuse", "caught", "accuse", "clue", "ban"]),
                                                 ("imposter", "right", ["accuse", "caught", "accuse", "clue", "sneaky"]),
                                                 ("innocent", None, ["accuse", "cleared"]),
                                                 ("tied", None, ["accuse", "cleared", "accuse", "cleared", "sneaky"])])
def test_imposter_verdict_and_last_guess_have_their_say(monkeypatch, vote, guess, sounds):
    """A drum roll under "NAME is…", then: caught or cleared. Tied suspects get their own rolls. A caught
    Imposter's last guess: the wrong-answer sound if it's wrong, the sly plucks if it's right; getting away isn't heard
    twice."""
    import test_imposter_game as T
    from _app_scripts.queue_round.imposter_game import ACCUSE_SECONDS
    from _app_scripts.queue_round.imposter_stage import Stage

    game = imposter_at_vote()
    stage, played, clock = make_board(monkeypatch, Stage)
    imposter = game.imposter
    innocents = [key for key in game.round_players if key != imposter]
    if vote == "tied":
        votes = {imposter: innocents[0], innocents[1]: innocents[0], innocents[0]: innocents[1],
                 innocents[2]: innocents[1]}
    else:
        target = imposter if vote == "imposter" else innocents[0]
        votes = {key: target if key != target else innocents[1] for key in game.round_players}
    for voter, suspect in votes.items():
        assert T.act(game, voter, 2, seat=T.seat(game, suspect))
    now = game.deadline
    game.advance(now)
    while game.verdict_stage == "tokens":
        now = game.deadline
        game.advance(now)
    now = pump(stage, clock, game, now, 20, until=lambda g: g.phase != "verdict")
    if game.phase == "guess":
        now = pump(stage, clock, game, now, 1)
        card = game.secret if guess == "right" else next(card for card in game.grid if card != game.secret)
        assert T.act(game, imposter, now, card=card)
    pump(stage, clock, game, now, 8 if guess else 2)
    assert names(played) == sounds
    assert played[1][1] - played[0][1] == pytest.approx(ACCUSE_SECONDS, abs=2 * FRAME)


def test_storyteller_card_rises_with_its_gold_and_each_decoy_pops_up(monkeypatch):
    import test_storyteller_game as T

    game, _names, others = T.start_voting(players=4)
    stage, played, clock = make_board(monkeypatch, T.Stage)
    decoys = [card["id"] for card in game.view(3)["board"] if card["id"] != game.answer]
    assert T.submit(game, others[0], game.answer, 4)
    for key in others[1:]:
        assert any(T.submit(game, key, card, 4) for card in decoys)
    voted = len({choice for choice in game.votes.values() if choice != game.answer})
    game.advance(5)
    pump(stage, clock, game, 5, 60, until=lambda g: g.reveal_stage == "summary")
    assert names(played) == ["storyteller_card"] + ["card_up"] * voted      # the storyteller's own goes first


@pytest.mark.parametrize("plan, sound", [("AAAB", "win"), ("AAAA", "sweep"), ("AABB", "tie")])
def test_hot_takes_result_cheers_the_winner(monkeypatch, plan, sound):
    import test_hot_takes_game as T
    from _app_scripts.queue_round.hot_takes_stage import Stage

    game, _names = T.make_game(players=6)
    stage, played, clock = make_board(monkeypatch, Stage)
    now = T.to_votes(game)
    for key, letter in zip([key for key in game.ring if key not in game.sides], plan):
        assert T.vote(game, key, letter, now)
    game.advance(now)
    assert game.phase == "result"
    pump(stage, clock, game, now, 1.5)
    assert played == [(sound, now)]


def test_hot_takes_win_by_default_is_quiet(monkeypatch):
    import test_hot_takes_game as T
    from _app_scripts.queue_round.hot_takes_stage import Stage

    game, _names = T.make_game(players=5)         # five players: the last prompt goes to one writer alone
    stage, played, clock = make_board(monkeypatch, Stage)
    now = T.to_votes(game)
    while not (game.phase == "result" and game.view(now)["matchup"]["forfeit"]):
        game.advance(now)
    pump(stage, clock, game, now, 1.5)
    assert played == []


def test_fan_art_rings_right_guesses_chimes_hints_and_answers(monkeypatch):
    """Right guesses a step higher each, wrong ones quiet, each hint as it shows, then the answer; the board
    repainting never plays one again."""
    import test_fan_art_game as T
    from _app_scripts.queue_round.fan_art_stage import Stage

    game, _names = T.make_game(players=4, draw=12)
    stage, played, clock = make_board(monkeypatch, Stage)
    T.pick(game, now=1)
    assert T.ink(game, [T.STROKE])
    name = next(name for name, anime in T.ANIME.items() if anime.id == game.card)
    first, second, third = game.guessers()
    now = pump(stage, clock, game, 1, 1)
    assert T.wrong_guess(game, third, now)
    now = pump(stage, clock, game, now, 1)
    assert T.guess(game, first, name, now)
    now = pump(stage, clock, game, now, 4.5)       # the title as blanks at half time
    assert T.guess(game, second, name, now)
    now = pump(stage, clock, game, now, 2)
    stage.paint_key = None                         # a repaint of the same moment
    pump(stage, clock, game, now, 6, until=lambda g: g.phase == "result")
    pump(stage, clock, game, game.deadline - game.settings.result, 1)
    assert names(played) == ["got_it_1", "hint", "got_it_2", "hint", "hint", "tada"]


def test_fan_art_answer_nobody_got_sighs(monkeypatch):
    import test_fan_art_game as T
    from _app_scripts.queue_round.fan_art_stage import Stage

    game, _names = T.make_game(players=3, draw=6, hints=False)
    stage, played, clock = make_board(monkeypatch, Stage)
    T.pick(game, now=1)
    assert T.ink(game, [T.STROKE])     # a drawing nobody drew on is skipped
    now = pump(stage, clock, game, 1, 1)
    assert T.wrong_guess(game, game.guessers()[0], now)
    pump(stage, clock, game, now, 8)
    assert names(played) == ["nobody"]

@pytest.mark.parametrize("plan, sound", [("both", "tada"), ("one", "right"), ("none", "nobody")])
def test_plot_points_anime_turns_up_then_the_answer_says_how_the_picks_did(monkeypatch, plan, sound):
    """The anime turning up as the guessing starts; at the answer, the bright chord if anyone found both words, the
    bells for one, the "aww" for none; the board repainting never plays one again."""
    import test_plot_points_game as T
    from _app_scripts.queue_round.plot_points_stage import Stage

    game, _names = T.make_game(players=3)
    stage, played, clock = make_board(monkeypatch, Stage)
    now = pump(stage, clock, game, .5, .5)         # the giver choosing: quiet
    T.give(game, now=now)
    now = pump(stage, clock, game, now, 1)
    pair = list(game.pair)
    others = [place for place in range(len(game.board)) if place not in pair]
    places = {"both": pair, "one": [pair[0], others[0]], "none": others[:2]}[plan]
    for key in game.guessers():
        for place in places:
            assert T.act(game, key, now, choice=str(place))
    now = pump(stage, clock, game, now, 20, until=lambda g: g.phase == "answer")
    stage.paint_key = None                         # a repaint of the same moment
    pump(stage, clock, game, now, game.settings.answer + 1)
    assert names(played) == ["card_up", sound]


@pytest.mark.parametrize("solved", [True, False])
def test_getting_warmer_marks_each_clue_then_who_got_it_and_the_answer(monkeypatch, solved):
    """Each clue as it goes up, guesses quiet; a right guess rings, then the chord as the secret card turns over, or
    the "aww" there if nobody got it. The board repainting never plays one again."""
    import test_getting_warmer_game as T
    from _app_scripts.queue_round.getting_warmer_stage import Stage

    game, _names = T.make_game(players=3)
    stage, played, clock = make_board(monkeypatch, Stage)
    now = pump(stage, clock, game, .5, .5)
    T.pick(game, "frieren", now=now)
    now = pump(stage, clock, game, now, 1)
    assert T.guess(game, "seat1", "kon", now)
    now = pump(stage, clock, game, now, 1)
    assert names(played) == ["clue"]
    for name in ("kon", None):                    # a comparison, then a tag sentence
        assert T.clue(game, name, now) if name else T.say(game, now)
        now = pump(stage, clock, game, now, 1.5)
    now = pump(stage, clock, game, game.deadline - T.HINT_BLANKS, 1)        # the title as blanks
    if solved:
        assert T.guess(game, "seat2", "frieren", now)
    else:
        game.advance(now)
    now = pump(stage, clock, game, now, 2)
    stage.paint_key = None                         # a repaint of the same moment
    pump(stage, clock, game, now, 2)
    assert names(played) == ["clue", "clue", "clue", "hint"] + (["got_it_1", "tada"] if solved else ["nobody"])


def test_vibe_check_board_turns_up_then_each_cover_says_how_its_picks_did(monkeypatch):
    """The board turning up as the picking starts; then each picked cover in turn: the bells for a match, the bright
    chord when everyone picked it, the "aww" for a lone pick. The board repainting never plays one again."""
    import test_vibe_check_game as T

    from _app_scripts.queue_round.vibe_check_stage import Stage

    game, _names = T.make_game(players=3)
    stage, played, clock = make_board(monkeypatch, Stage)
    now = pump(stage, clock, game, .5, .5)
    T.pick(game, "seat0", 0, 1, 2, now=now)       # 0: everyone · 1: two of them · 2 and 3: alone
    T.pick(game, "seat1", 0, 1, now=now)
    T.pick(game, "seat2", 0, 3, now=now)
    for key in ("seat0", "seat1", "seat2"):
        assert T.act(game, key, T.DONE, now)
    now = pump(stage, clock, game, now, 10, until=lambda g: g.phase == "reveal")
    expected = {game.board[0]: "tada", game.board[1]: "right", game.board[2]: "nobody", game.board[3]: "nobody"}
    order = [expected[reveal.card] for reveal in game.reveals]
    stage.paint_key = None
    pump(stage, clock, game, now, 60, until=lambda g: g.phase == "recap")
    assert names(played) == ["card_up", *order]


@pytest.mark.parametrize("plan, sound", [("both", "tada"), ("one", "right"), ("none", "nobody")])
def test_bidding_war_lot_knocks_each_bid_counts_down_then_the_gavel_and_what_it_earned(monkeypatch, plan, sound):
    """A lot coming up; a hit for each bid, a step higher for the raise; going once, twice, last chance; the gavel; then the bright chord if the
    buyer hit both goals, the bells for one, the "aww" for none. The board repainting never plays one again."""
    import test_bidding_war_game as T
    from _app_scripts.queue_round.bidding_war_stage import Stage

    game, _names = T.make_game(players=3)
    stage, played, clock = make_board(monkeypatch, Stage)
    now = pump(stage, clock, game, T.START_SECONDS, 20, until=lambda g: g.phase == "bidding")
    lot = game.cards[game.lots[0]].goals
    easy_on = next(goal for goal in T.EASY if goal in lot)
    hard_on = next(goal for goal in T.HARD if goal in lot)
    easy_off = next(goal for goal in T.EASY if goal not in lot)
    hard_off = next(goal for goal in T.HARD if goal not in lot)
    game.goals["seat0"] = {"both": (easy_on, hard_on), "one": (easy_on, hard_off), "none": (easy_off, hard_off)}[plan]
    now = pump(stage, clock, game, now, 1)
    assert T.bid(game, "seat1", 2, now)
    now = pump(stage, clock, game, now, 1)
    assert T.bid(game, "seat0", 3, now)
    now = pump(stage, clock, game, now, 20, until=lambda g: g.phase == "sold")
    stage.paint_key = None                         # a repaint of the same moment
    pump(stage, clock, game, now, game.settings.sold - .2)
    assert game.sales[-1].buyer == "seat0"
    assert names(played) == ["card_up", "bid_1", "bid_2", "tick_3", "tick_2", "tick_1", "gavel", sound]


def test_bidding_war_final_standings_pop_as_each_row_of_goals_flips_over(monkeypatch):
    """The final standings: a pop as each player's goals flip over, last place first, half a second apart. The board
    repainting never plays one again."""
    import test_bidding_war_game as T
    from _app_scripts.queue_round.bidding_war_stage import FLIP_AT, FLIP_EACH, Stage

    game, _names = T.make_game(players=4)
    stage, played, clock = make_board(monkeypatch, Stage)
    now = pump(stage, clock, game, T.START_SECONDS, 20, until=lambda g: g.phase == "bidding")
    game.finish(now)
    now = pump(stage, clock, game, now, FLIP_AT - .1)
    assert names(played) == ["card_up"]             # the lot coming up; the standings land quietly
    stage.paint_key = None
    pump(stage, clock, game, now, 3 * FLIP_EACH + 1)
    flips = played[1:]
    assert names(flips) == ["card_up"] * 4
    gaps = [later - earlier for (_, earlier), (_, later) in zip(flips, flips[1:])]
    assert all(abs(gap - FLIP_EACH) < .05 for gap in gaps)


@pytest.mark.parametrize("who, sound", [("innocent", "right"), ("target", "nobody")])
def test_witness_answer_turns_up_then_a_spotlight_ticks_before_its_verdict(monkeypatch, who, sound):
    """Each answer turning up; three ticks of suspense on a portrait everyone cut, then the two bells for an innocent
    or the "aww" when it was the target. The board repainting never plays one again."""
    import test_witness_game as T
    from _app_scripts.queue_round.witness_stage import Stage

    game, _names = T.make_game(players=3)
    stage, played, clock = make_board(monkeypatch, Stage)
    now = pump(stage, clock, game, T.START_SECONDS, .5)       # the witness choosing: quiet
    assert T.ask(game, now=now)
    now = pump(stage, clock, game, now, T.QUESTION_SECONDS + .5)
    assert game.phase == "cut"
    first, second = game.guessers()
    spot = game.target if who == "target" else T.innocents(game, first)[0]
    for key in (first, second):
        rest = [place for place in T.innocents(game, key) if place != spot]
        T.cut(game, key, [spot, *(rest[:3] if key == first else rest[-3:])], now=now)
    now = pump(stage, clock, game, now, 10, until=lambda g: g.phase == "verdict")
    stage.paint_key = None                         # a repaint of the same moment
    pump(stage, clock, game, now, game.settings.verdict - .2)
    assert names(played) == ["card_up", "tick_3", "tick_2", "tick_1", sound]


@pytest.mark.parametrize("tied", [False, True])
def test_casting_show_chord_then_each_role_rises_and_is_stamped_then_applause(monkeypatch, tied):
    """The chosen show gets the bright chord (after a snare roll when the vote tied); each role rises with the pop
    and is stamped, a tied role flipping under a roll first; the whole cast to applause. A repaint plays none again."""
    import test_casting_game as T
    from _app_scripts.queue_round.casting_stage import Stage

    game, _names = T.make_game(players=4)
    stage, played, clock = make_board(monkeypatch, Stage)
    now = pump(stage, clock, game, T.START_SECONDS, .5)
    for place, key in enumerate(game.round_players):
        assert T.act(game, key, now, choice=str(place % 2 if tied else 0))
    now = pump(stage, clock, game, now, 40, until=lambda g: g.phase == "cast")
    for index, key in enumerate(game.round_players):
        T.cast(game, key, [0, 2, 1, 3] if tied and index % 2 else [0, 1, 2, 3], now=now)
    now = pump(stage, clock, game, now, 120, until=lambda g: g.phase == "photo")
    stage.paint_key = None                         # a repaint of the same moment
    pump(stage, clock, game, now, 1)
    steps = game.steps
    rolls = [["card_up", "accuse", "stamp"] if step["method"] in ("flip", "draw") else ["card_up", "stamp"]
             for step in steps]
    assert any(step["method"] in ("flip", "draw") for step in steps) == tied
    assert names(played) == (["accuse"] if tied else []) + ["tada"] + sum(rolls, []) + ["win"]


def test_cash_out_each_anime_turns_up_counts_down_then_pays_strikes_cashes_out_or_busts(monkeypatch):
    """Each anime pops up, the last three seconds to choose tick down, then the verdict: the bells and a clink for each
    coin dealt for one that fits, the dark stab for a strike, the till and a clink for each coin picked up first when
    someone cashed out, and the cave-in for the bust. A repaint plays none again."""
    import test_cash_out_game as T
    from _app_scripts.queue_round.cash_out_game import LEAVE, STAY
    from _app_scripts.queue_round.cash_out_stage import Stage

    game, _names = T.make_game(players=4, strikes=2)
    T.rig(game, [(9, True), (5, False), (7, True), (4, False), (3, True)])
    stage, played, clock = make_board(monkeypatch, Stage)
    now = pump(stage, clock, game, T.START_SECONDS, 20, until=lambda g: g.phase == "decide")
    for cover in range(4):
        for key in game.round_players:
            if key in game.in_play:
                assert T.act(game, key, LEAVE if cover == 2 and key == "seat0" else STAY, now)
        now = pump(stage, clock, game, now, 40,
                   until=lambda g, after=cover + 1: g.phase == "end" or (g.phase == "decide" and g.index == after))
    assert game.phase == "end"
    stage.paint_key = None                         # a repaint of the same moment
    pump(stage, clock, game, now, 1)
    ticks = ["tick_3", "tick_2", "tick_1"]
    # 9 coins dealt 2 each to 4 (8 dealt, 1 left on the path); the 1 picked up by the one cashing out; 7 dealt 2 each to 3.
    assert names(played) == ["card_up", *ticks, "coins_8", "card_up", *ticks, "ban",
                             "card_up", *ticks, "cash_1", "coins_6", "card_up", *ticks, "bust"]


def test_ranking_each_answer_lands_with_how_it_went_then_the_rest_turn_up_one_by_one(monkeypatch):
    """Each answer landing in its place: the bells if anyone got it, the low "slot" if not; first place gets the bright
    chord or the "aww". Then a card sound for each anime filling in the rest. The board repainting never plays one
    again."""
    import test_ranking_game as T
    from _app_scripts.queue_round.ranking_stage import Stage

    game, _names = T.make_game(players=3)
    stage, played, clock = make_board(monkeypatch, Stage)
    now = pump(stage, clock, game, T.START_SECONDS, .5)
    for key, order in {"seat0": [4, 1, 2, 3, 0, 5], "seat1": [4, 2, 1, 3, 0, 5]}.items():
        assert T.rank(game, key, order, now)
    now = pump(stage, clock, game, now, 200, until=lambda g: g.phase == "question")
    for number in range(1, 5):
        question = game.questions[-1]
        options = game._options(question)
        if number % 2:                          # the odd questions: everyone picks the first option, maybe right
            for key in game._active():
                assert T.answer(game, key, options[0], now)
        now = pump(stage, clock, game, now, 200,
                   until=lambda g, n=number: g.phase in ("final", "recap") or (g.phase == "question" and len(g.questions) > n))
    now = pump(stage, clock, game, now, 60, until=lambda g: g.phase == "recap")
    stage.paint_key = None                         # a repaint of the same moment
    pump(stage, clock, game, now, 1)
    expected = [("tada" if q.right else "nobody") if q.place == 1 else ("slot_right" if q.right else "slot_none")
                for q in game.questions]
    assert names(played) == expected + ["card_up"] * len(game.fill)
    assert game.questions[1].right == () and "slot_none" in expected


def test_not_this_year_passes_clink_higher_and_a_take_sweeps_rolls_and_lands(monkeypatch):
    """A new anime pops up; each pass a chip's clink, a step higher for each on the pile; a take sweeps the chips up,
    rolls the year in, then lands: a thud for a lone card, the latch and bells when it joins a run. The count ends on
    the bright chord. A repaint never plays one again."""
    import test_not_this_year_game as T
    from _app_scripts.queue_round.not_this_year_stage import Stage, thud_weight

    game, _names = T.make_game(players=3, turn=10, reveal=5)
    stage, played, clock = make_board(monkeypatch, Stage)
    now = pump(stage, clock, game, T.START_SECONDS, 7, until=lambda g: g.phase == "turn")
    now = pump(stage, clock, game, now, .5)
    for _ in range(2):
        assert T.act(game, game._player(), "pass", now)
        now = pump(stage, clock, game, now, .5)
    taker = game._player()
    year = game.cards[game.current].year
    assert T.act(game, taker, "take", now)
    now = pump(stage, clock, game, now, 5.5, until=lambda g: g.phase == "turn")
    weight = thud_weight(year - game.first + 3, 3, 33)
    assert names(played) == ["card_up", "card_up", "clink_1", "clink_2", "grab_2", "year_roll", f"thud_{weight}",
                             "card_up"]

    # A card next to one the taker holds joins a run.
    played.clear()
    year = game.cards[game.current].year
    neighbour = next(card.id for card in game.pool.cards if card.year == year + 1)
    game.taken[game._player()].append(neighbour)
    assert T.act(game, game._player(), "take", now)
    now = pump(stage, clock, game, now, 5.5, until=lambda g: g.phase == "turn")
    assert names(played) == ["year_roll", "run", "card_up"]

    # The count: chips counted out per player, then the chord. A repaint plays nothing again.
    for key in game.players:
        game.taken[key] = []
    game.deck = game.deck[-1:]
    while game.phase != "count":
        if game.phase == "turn":
            assert T.act(game, game._player(), "take", now)
        now = pump(stage, clock, game, now, 6, until=lambda g: g.phase in ("turn", "count"))
    played.clear()
    now = pump(stage, clock, game, now, 30, until=lambda g: g.phase == "recap")
    counted = [name for name in names(played) if name.startswith("grab_")]
    assert names(played)[-1] == "tada" and len(counted) == sum(1 for key in game.players if game.chips[key])
    stage.paint_key = None
    played.clear()
    pump(stage, clock, game, now, 1)
    assert "tada" not in names(played)
