import random

import pytest

from _app_scripts.queue_round.fake_title_game import (HOUSE_MINIMUM, Card, Game, Settings, clean_title, normalize,
                                                      reveal_time, too_close)
from _app_scripts.queue_round.party_game import ALL_IN_SECONDS


CARDS = [Card(str(mal), title, f"https://example.com/{mal}.jpg", tracks=(f"{mal}-OP1.webm",))
         for mal, title in ((101, "The Wings of Honneamise"), (102, "Angel's Egg"), (103, "Night on the Galactic Railroad"),
                            (104, "Space Runaway Ideon"), (105, "Dallos"), (106, "Pale Cocoon"))]
DECOYS = ["Twilight of the Cockroaches", "Gauche the Cellist", "Space Adventure Cobra", "Grave of the Fireflies"]


def make_game(players=4, start=True, seed=3, decoys=DECOYS, **settings):
    game = Game(CARDS, decoys, Settings(**settings), rng=random.Random(seed))
    names = {f"seat{i}": f"Player {i}" for i in range(players)}
    game.synchronize_players(names, 0)
    if start:
        game.advance(0)         # the host starts: the countdown
        game.advance(0)         # ...skipped
    return game, names


def act(game, key, now=1, **fields):
    return game.submit(key, {"game": game.id, "turn": game.turn, "phase": game.phase, **fields}, now)


def real_title(game):
    return game.cards[game.card].title


def option_for(game, text):
    return next(option["id"] for option in game.options if option["text"] == text)


def real_option(game):
    return next(option["id"] for option in game.options if option["real"])


def write_all(game, fakes, now=1):
    for key, text in fakes.items():
        assert act(game, key, now, clue=text), (key, text)
    game.advance(now + 1)       # the vote
    assert game.phase == "vote"


def test_titles_compare_without_case_accents_or_a_leading_the():
    assert normalize("The Wings of Honnêamise!") == "wings of honneamise"
    assert normalize("The") == "the"
    assert too_close("wings of honneamise", "The Wings of Honneamise")
    assert too_close("The Wings of Honeamise", "The Wings of Honneamise")             # a typo
    assert too_close("Night on the Galactic Railroad 2", "Night on the Galactic Railroad")    # tacked on
    assert not too_close("Wings of the Morning Star", "The Wings of Honneamise")
    assert clean_title("  Moon   Over  Tokyo ") == "Moon Over Tokyo"
    assert clean_title("x") is None and clean_title("!!") is None and clean_title(None) is None
    assert clean_title("a" * 81) is None


def test_a_round_deals_a_cover_and_everyone_writes():
    game, _names = make_game()
    assert game.phase == "write" and game.remaining(0) == Settings().write
    assert game.card in game.cards and game.upcoming in game.cards and game.upcoming != game.card
    view = game.view(0, "seat0")
    assert view["can_write"] and view["card"]["title"] == "" and view["card"]["cover"] == game.cover_key(game.card)
    assert game.card not in str(view["card"])           # nothing that names the anime
    assert game.coming() == [game.card, game.upcoming, game.deck[-1]]
    assert game.used_keys == [game.card]


def test_the_first_cover_is_drawn_before_the_game_starts():
    game, _names = make_game(start=False)
    first = game.upcoming
    assert first in game.cards and game.card is None and game.coming()[0] == first
    game.advance(0)
    game.advance(0)
    assert game.card == first


def test_the_real_title_and_near_misses_are_refused():
    game, _names = make_game()
    assert act(game, "seat0", clue=real_title(game))            # handled, but not taken: their view says why
    assert game.view(1, "seat0")["fake_problem"] == "real" and "seat0" not in game.fakes
    assert act(game, "seat0", clue="x")
    assert game.view(1, "seat0")["fake_problem"] == "length"
    assert act(game, "seat0", clue="Something Else Entirely")
    view = game.view(1, "seat0")
    assert view["fake_problem"] is None and view["own_fake"] == "Something Else Entirely"
    assert game.view(1, "seat1")["fake_problem"] is None        # their own problems only
    assert act(game, "seat0", clue=real_title(game))            # a bad change keeps the one they had
    assert game.fakes["seat0"] == "Something Else Entirely" and game.view(1, "seat0")["fake_problem"] == "real"


def test_everyone_writing_cuts_the_clock_short():
    game, _names = make_game(players=3)
    for key in ("seat0", "seat1"):
        assert act(game, key, clue=f"Fake by {key}")
    assert game.deadline == Settings().write
    assert act(game, "seat2", clue="Fake by seat2", now=5)
    assert game.deadline == 5 + ALL_IN_SECONDS
    assert act(game, "seat2", clue="A better fake", now=6)      # a change of mind is fine
    assert game.fakes["seat2"] == "A better fake"


def test_the_vote_has_every_fake_and_the_real_title_shuffled():
    game, _names = make_game()
    write_all(game, {f"seat{i}": f"Fake number {i}" for i in range(4)})
    texts = [option["text"] for option in game.options]
    assert sorted(texts) == sorted([f"Fake number {i}" for i in range(4)] + [real_title(game)])
    assert [option["id"] for option in game.options] == list("ABCDE")
    assert not any(option["house"] for option in game.options)
    shown = game.view(2, "seat0")["options"]
    assert all(set(option) == {"id", "text"} for option in shown)       # nothing given away while voting
    assert game.view(2, "seat0")["own_option"] == option_for(game, "Fake number 0")


def test_the_same_fake_from_two_players_is_one_option():
    game, _names = make_game()
    write_all(game, {"seat0": "Moon Over Tokyo", "seat1": "the moon over tokyo!", "seat2": "Star Road",
                     "seat3": "Cherry Gate"})
    merged = next(option for option in game.options if normalize(option["text"]) == "moon over tokyo")
    assert merged["authors"] == ["seat0", "seat1"] and merged["text"] == "Moon Over Tokyo"
    assert len(game.options) == 4


def test_few_fakes_get_house_titles_up_to_three():
    game, _names = make_game()
    write_all(game, {"seat0": "Moon Over Tokyo"})
    fakes = [option for option in game.options if not option["real"]]
    assert len(fakes) == HOUSE_MINIMUM and sum(option["house"] for option in fakes) == HOUSE_MINIMUM - 1
    assert all(option["text"] in DECOYS for option in fakes if option["house"])


def test_house_titles_never_repeat_a_fake_or_the_real_title():
    game, _names = make_game(decoys=["Moon Over Tokyo", CARDS[0].title, *DECOYS])
    game.card = CARDS[0].id
    write_all(game, {"seat0": "moon over tokyo"})
    texts = [normalize(option["text"]) for option in game.options]
    assert len(texts) == len(set(texts)) == HOUSE_MINIMUM + 1


def test_no_voting_for_your_own_fake():
    game, _names = make_game()
    write_all(game, {"seat0": "Moon Over Tokyo", "seat1": "Star Road", "seat2": "Cherry Gate"})
    assert not act(game, "seat0", card=option_for(game, "Moon Over Tokyo"))
    assert act(game, "seat0", card=option_for(game, "Star Road"))
    assert not act(game, "seat0", card="Z")


def test_scoring_found_and_fooled():
    game, _names = make_game()
    write_all(game, {"seat0": "Moon Over Tokyo", "seat1": "Star Road", "seat2": "Cherry Gate", "seat3": "Iron Lily"})
    assert act(game, "seat0", card=real_option(game))
    assert act(game, "seat1", card=option_for(game, "Moon Over Tokyo"))
    assert act(game, "seat2", card=option_for(game, "Moon Over Tokyo"))
    assert act(game, "seat3", card=real_option(game))
    game.advance(3)
    assert game.phase == "reveal" and game.rounds == 1
    # The reveal: only the fake someone fell for, then the real title.
    assert game.order == [option_for(game, "Moon Over Tokyo"), real_option(game)]
    assert game.remaining(3) == pytest.approx(reveal_time([2, 2]))      # each picked twice
    game.advance(3 + reveal_time([2, 2]))
    assert game.phase == "result"
    assert game.results == {"seat0": 2 + 2, "seat3": 2}      # found it, and fooled two
    assert {key: seat.score for key, seat in game.seats.items()} == {"seat0": 4, "seat1": 0, "seat2": 0, "seat3": 2}
    view = game.view(4, "seat1")
    assert view["card"]["title"] == real_title(game) and not view["card"]["cover"].startswith("memory:")
    moon = next(option for option in view["options"] if option["text"] == "Moon Over Tokyo")
    assert moon["authors"] == ["Player 0"] and sorted(moon["voters"]) == ["Player 1", "Player 2"]
    record = game.turn_record()
    assert record["found"] == ["Player 0", "Player 3"] and record["points"] == {"Player 0": 4, "Player 3": 2}
    assert "filename" not in record


def test_the_reveal_goes_through_picked_fakes_least_picked_first():
    game, _names = make_game(players=5)
    write_all(game, {f"seat{i}": f"Fake number {i}" for i in range(5)})
    picks = {"seat0": "Fake number 1", "seat1": "Fake number 2", "seat2": "Fake number 1", "seat3": "Fake number 1"}
    for key, text in picks.items():
        assert act(game, key, card=option_for(game, text))
    assert act(game, "seat4", card=real_option(game))
    game.advance(3)
    assert game.order == [option_for(game, "Fake number 2"), option_for(game, "Fake number 1"), real_option(game)]
    assert game.remaining(3) == pytest.approx(reveal_time([1, 3, 1]))
    view = game.view(3)
    assert len(view["options"]) == 6 and all("authors" in option for option in view["options"])  # all labelled


def test_a_vote_nobody_fell_for_reveals_just_the_real_title():
    game, _names = make_game()
    write_all(game, {"seat0": "Moon Over Tokyo", "seat1": "Star Road", "seat2": "Cherry Gate"})
    assert act(game, "seat0", card=real_option(game))
    game.advance(3)
    assert game.order == [real_option(game)] and game.remaining(3) == pytest.approx(reveal_time([1]))


def test_a_round_nobody_writes_or_votes_in_is_skipped():
    game, _names = make_game()
    first = game.turn
    game.advance(5)                                 # nobody wrote a fake
    assert game.phase == "write" and game.turn == first + 1 and game.rounds == 0
    assert game.view(5)["skipped"] == "Round skipped: nobody wrote a title."
    write_all(game, {"seat0": "Moon Over Tokyo"}, now=6)
    assert game.view(7)["skipped"] == ""            # the round got going
    game.advance(10)                                # nobody voted
    assert game.phase == "write" and game.rounds == 0 and game.results == {}
    assert game.view(10)["skipped"] == "Round skipped: nobody voted."


def test_a_merged_fake_scores_both_writers():
    game, _names = make_game()
    write_all(game, {"seat0": "Moon Over Tokyo", "seat1": "moon over tokyo", "seat2": "Cherry Gate"})
    assert act(game, "seat2", card=option_for(game, "Moon Over Tokyo"))
    game.advance(3)
    game.advance(10)
    assert game.results == {"seat0": 1, "seat1": 1}


def test_house_titles_score_nobody():
    game, _names = make_game()
    write_all(game, {"seat0": "Moon Over Tokyo"})
    house = next(option["id"] for option in game.options if option["house"])
    assert act(game, "seat1", card=house)
    game.advance(3)
    game.advance(10)
    assert game.results == {}


def test_the_host_can_swap_the_cover_before_anyone_writes_for_it():
    game, _names = make_game()
    first, upcoming = game.card, game.upcoming
    assert act(game, "seat0", clue="Moon Over Tokyo")
    assert not act(game, "seat1", choice="skip")            # not a host
    assert game.view(1, "seat0", host=True)["can_skip"] and not game.view(1, "seat0")["can_skip"]
    assert act(game, "seat1", choice="skip", host=True, now=20)
    assert game.card == upcoming and game.card != first and game.phase == "write"
    assert game.fakes == {} and game.remaining(20) == Settings().write and game.skipped == 1
    assert game.used_keys == [first, upcoming] and game.rounds == 0
    assert "swapped" in game.status
    assert act(game, "seat0", clue="Star Road", now=21)
    game.advance(30)                                         # writing's over: no more skips
    assert not act(game, "seat1", choice="skip", host=True, now=31)


def test_a_host_who_isnt_seated_can_still_skip():
    game, _names = make_game()
    first = game.card
    assert act(game, "remote-host", choice="skip", host=True)
    assert game.card != first


def test_the_deck_rounds_again_once_every_cover_is_used():
    game, _names = make_game()
    seen = [game.card]
    for now in range(2, 20):
        act(game, "nobody", now=now, choice="skip", host=True)
        seen.append(game.card)
    assert set(seen) == set(game.cards)
    assert all(a != b for a, b in zip(seen, seen[1:]))


def test_recently_used_covers_go_last():
    past = {CARDS[0].id: 0, CARDS[1].id: 1}
    for seed in range(5):
        game = Game(CARDS, DECOYS, Settings(), rng=random.Random(seed), past=past)
        assert set(game.deck[:2]) == {CARDS[0].id, CARDS[1].id}     # dealt from the end


def test_the_game_ends_after_its_rounds():
    game, _names = make_game(rounds=1)
    write_all(game, {"seat0": "Moon Over Tokyo"})
    assert act(game, "seat1", card=option_for(game, "Moon Over Tokyo"))
    game.advance(3)
    game.advance(10)
    game.advance(20)
    assert game.phase == "recap" and game.view(20)["last_turn"]
    game.advance(30)
    assert game.phase == "finished"


def test_finishing_mid_vote_still_counts_the_votes_in():
    game, _names = make_game()
    write_all(game, {"seat0": "Moon Over Tokyo"})
    assert act(game, "seat1", card=real_option(game))
    game.finish(5)
    assert game.phase == "finished" and game.seats["seat1"].score == 2 and game.rounds == 1


def test_a_round_needs_two_players():
    game, _names = make_game(players=1)
    assert game.phase == "lobby" and game.card is None
    game, _names = make_game(players=2)
    write_all(game, {"seat0": "Moon Over Tokyo", "seat1": "Star Road"})
    assert len(game.options) == 4 and sum(option["house"] for option in game.options) == 1
    assert act(game, "seat0", card=real_option(game), now=3)
    assert act(game, "seat1", card=option_for(game, "Moon Over Tokyo"), now=3)
    game.advance(game.deadline)
    game.advance(game.deadline)
    assert game.phase == "result" and game.results == {"seat0": 3}


def test_a_label_with_no_names_fits_a_narrow_row_instead_of_crashing_the_board():
    # A wrong answer nobody picked: "NOBODY PICKED IT" in a row too narrow for it used to divide by zero.
    from _app_scripts.queue_round.party_stage import PartyStage

    layout = PartyStage._chip_layout(None, "NOBODY PICKED IT", [], (0, 0, 60, 30))
    assert layout["shown"] == [] and layout["total"] <= 60
    assert PartyStage._chip_layout(None, "FOOLED", [("Aiko", "Aiko")], (0, 0, 400, 30))["shown"]


# ── the reveal, one title at a time ─────────────────────────────────────────
def test_each_title_in_the_reveal_rises_gets_its_pickers_then_a_beat_before_the_verdict():
    from _app_scripts.queue_round.fake_title_game import HOLD, SUSPENSE, reveal_plan

    steps, end = reveal_plan([1, 3, 0])
    for step in steps:
        assert step["start"] < step["picks"] < step["suspense"] < step["verdict"] < step["hold"] < step["settle"] \
            < step["end"]
    assert [step["count"] for step in steps] == [1, 3, 0]
    assert steps[1]["suspense"] - steps[1]["picks"] > steps[0]["suspense"] - steps[0]["picks"]    # more tokens
    assert all(a["end"] == b["start"] for a, b in zip(steps, steps[1:])) and end > steps[-1]["end"]
    assert steps[0]["verdict"] - steps[0]["suspense"] == pytest.approx(SUSPENSE)
    # A big table's reveal shortens each title's beat and hold (to half at most) rather than running on and on.
    big, _end = reveal_plan([1] * 12)
    assert big[0]["verdict"] - big[0]["suspense"] == pytest.approx(SUSPENSE * .5)
    assert big[0]["settle"] - big[0]["hold"] == pytest.approx(HOLD * .5)


def test_no_clock_over_the_reveal_since_its_length_tells_how_many_titles_are_coming():
    game, _names = make_game()
    write_all(game, {"seat0": "Moon Over Tokyo", "seat1": "Star Road", "seat2": "Cherry Gate"})
    assert act(game, "seat3", card=option_for(game, "Moon Over Tokyo"))
    game.advance(3)
    assert game.phase == "reveal" and game.remaining(4) > 0
    for view in (game.view(4), game.player_view(4, "seat1")):
        assert view["remaining"] is None and view["timer_duration"] is None


def test_a_player_can_join_while_writing_or_voting():
    game, names = make_game()
    game.synchronize_players({**names, "late": "Late"}, 1)
    assert game.view(1, "late")["dealt"] and game.view(1, "late")["can_write"]
    assert act(game, "late", clue="A strange adventure")
    game.advance(2)
    game.synchronize_players({**names, "late": "Late", "voter": "Voter"}, 3)
    assert game.view(3, "voter")["can_vote"]
    assert act(game, "voter", card=game.options[0]["id"], now=3)


def make_stage(monkeypatch):
    from types import SimpleNamespace

    from PIL import Image
    from _app_scripts.playback import osd_text, progress_bar
    from _app_scripts.queue_round import party_stage
    from _app_scripts.queue_round.fake_title_stage import Stage

    monkeypatch.setattr(osd_text, "set_countdown", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(osd_text, "set_floating_text", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(osd_text, "osd_command", lambda *_args: None)
    monkeypatch.setattr(progress_bar, "update_party_progress_bar", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(party_stage, "_fetch_cover",
                        lambda url: party_stage.Art(Image.new("RGBA", (70, 100), (len(url) * 9 % 255, 90, 160))))
    frames = []
    from mpv_fake import Player as FakeMpv
    backend = FakeMpv(frames)
    stage = Stage(SimpleNamespace(_p=backend, get_osd_size=lambda: (1920, 1080)))
    return stage, frames


def reveal_game(players=5):
    game, _names = make_game(players=players)
    write_all(game, {f"seat{i}": f"Fake number {i}" for i in range(players)})
    for key, text in {"seat0": "Fake number 1", "seat1": "Fake number 2", "seat2": "Fake number 1"}.items():
        assert act(game, key, card=option_for(game, text))
    assert act(game, "seat3", card=real_option(game))
    game.advance(3)
    assert game.phase == "reveal"
    return game


def provide_covers(stage, game):
    from PIL import Image

    for card_id in game.coming():
        stage.provide(game.cover_key(card_id), Image.new("RGBA", (70, 100), (40, 40, 40, 255)))


def test_theme_runs_from_the_first_reveal_through_scores_without_giving_the_card_away(monkeypatch):
    from concurrent.futures import Future
    from types import SimpleNamespace
    from unittest.mock import Mock
    import sys

    from _app_scripts.queue_round import fake_title, party_session
    from _app_scripts.queue_round.party_game import RECAP_SECONDS

    game = reveal_game()
    session = fake_title.Session.__new__(fake_title.Session)
    session.game, session.track_turn = game, game.turn
    session.clip_state, session.clip, session.reveal_key = "", None, None
    pending = Future()
    pending.set_result(("opening.webm", "opening.webm"))
    session.clips = {game.card: pending}
    clip = SimpleNamespace(duration=120, idle_active=False, command_async=Mock())
    monkeypatch.setitem(sys.modules, "mpv", SimpleNamespace(MPV=lambda **_args: clip))
    monkeypatch.setattr(session, "_background", lambda *_args: None)
    monkeypatch.setattr(party_session.random, "uniform", lambda _low, high: high)

    view = game.view(3)
    session._audio(3, view)
    assert view["playing"] is view["remaining"] is session._info_card(view) is None
    assert game.player_view(3, "seat0")["card"]["id"] != game.card
    span = max(party_session.CLIP_SPAN, game.remaining(3) + game.settings.result + RECAP_SECONDS)
    load, seek = clip.command_async.call_args_list
    assert load.args == ("loadfile", "opening.webm", "replace")
    assert float(seek.args[1]) == pytest.approx(clip.duration - span)
    for phase in ("result", "recap"):
        now = game.deadline
        game.advance(now)
        assert game.phase == phase
        session._audio(now, game.view(now))
    assert clip.command_async.call_count == 2 and session.clip_state == "playing"


def test_the_board_plays_the_reveal_out_title_by_title_and_rests_while_a_title_is_held(monkeypatch):
    from unittest.mock import Mock

    from _app_scripts.queue_round import party_sounds
    from _app_scripts.queue_round.fake_title_game import reveal_plan
    from _app_scripts.queue_round.fake_title_stage import reveal_counts
    from _app_scripts.toggles import audio_toggles

    game = reveal_game()
    stage, frames = make_stage(monkeypatch)
    provide_covers(stage, game)
    impacts = []

    def record_sound(name):
        return Mock(play=lambda: impacts.append((name, t)), get_num_channels=lambda: 0)

    monkeypatch.setattr(party_sounds, "_sound", record_sound)
    monkeypatch.setattr(party_sounds.pygame.mixer, "get_init", lambda: (44100, -16, 2))
    monkeypatch.setattr(audio_toggles, "mixer_volume", lambda: 1.0)
    view = game.view(3)
    steps, end = reveal_plan(reveal_counts(view))
    assert end == pytest.approx(game.remaining(3))         # the board and the game time the reveal alike
    stage.render(view, 0, game.revision)
    for job in list(stage.art.values()):
        job.result()
    stage.scene_start = 0
    painted, t = len(frames), 0.0
    while t < end:
        stage.render(view, t, game.revision)
        t += .065
    assert [name for name, _at in impacts] == ["stamp", "stamp", "real_stamp"]
    for (_name, at), step in zip(impacts, steps):
        assert step["hold"] <= at < step["hold"] + .1   # the frame where the stamp reaches the board
    repaints = len(frames) - painted
    assert 20 < repaints < end / .065 * .8         # painted while things move, not while a title is held up
    # Held up for its beat, a title paints once.
    still = steps[0]["suspense"] + .1
    before = len(frames)
    stage.render(view, still, game.revision)
    stage.render(view, still + .2, game.revision)
    assert len(frames) - before <= 1
    moment = stage._moment(view, steps[-1]["verdict"] + .5)
    assert moment["index"] == len(steps) - 1 and moment["verdict"] == 1 and moment["flights"] == [1.0]


@pytest.mark.parametrize("label", ["FAKE", "REAL", "OTHER\nANIME"])
def test_verdict_stamp_keeps_its_centre_as_it_lands(monkeypatch, label):
    from PIL import Image
    from _app_scripts.queue_round.fake_title_stage import WHITE

    stage, _ = make_stage(monkeypatch)
    box = (386, 86, 482, 162)
    for progress in (.1, .5, 1.0):
        frame = Image.new("RGBA", (500, 180))
        stage._stamp(frame, label, WHITE, {"stamp": box}, progress)
        left, top, right, bottom = frame.getbbox()
        assert (left + right) / 2 == pytest.approx((box[0] + box[2]) / 2, abs=1)
        assert (top + bottom) / 2 == pytest.approx((box[1] + box[3]) / 2, abs=1)


def test_titles_still_to_come_look_just_as_they_did_at_the_vote(monkeypatch):
    game = reveal_game()
    stage, frames = make_stage(monkeypatch)
    provide_covers(stage, game)
    vote = game.view(3)
    vote.update(phase="vote", order=[], options=[{"id": o["id"], "text": o["text"]} for o in vote["options"]])
    stage.render(vote, 0, 1)
    for job in list(stage.art.values()):
        job.result()
    stage.paint_key = None
    stage.render(vote, 0, 1)
    at_vote = frames[-1]
    stage.paint_key = None
    stage.render(game.view(3), 0.1, 2)        # the reveal's lead-in: nothing has come up yet
    lead = frames[-1]
    width, height = at_vote.size
    titles = (round(width * .55), round(height * .2), round(width * .84), round(height * .75))
    assert at_vote.crop(titles).tobytes() == lead.crop(titles).tobytes()


def test_a_crowd_of_names_shrinks_before_turning_into_initials_and_never_hides_one(monkeypatch):
    from PIL import Image, ImageDraw

    stage, _frames = make_stage(monkeypatch)
    stage.modifier, stage.border = .75, 4
    drawn = []
    monkeypatch.setattr(stage, "_chip_group", lambda draw, layout, box, align, label_ink=None:
                        drawn.append(layout) or layout["total"])
    fooled = [(name, name) for name in ("Aiko", "Ben", "Chloe", "Dev")]
    stage._tag_line(ImageDraw.Draw(Image.new("RGBA", (400, 60))), ("chips", "BY", [("Gus", "Gus +4")]),
                    ("FOOLED", fooled), (0, 0, 340, 44), (255, 255, 255, 255))
    right = drawn[-1]
    assert [name for (name, _text), _w in right["shown"]] == ["Aiko", "Ben", "Chloe", "Dev"]
