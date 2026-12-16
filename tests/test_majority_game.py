import random

import pytest

from _app_scripts.queue_round.majority_game import BAN_MINIMUM, PROMPT_LENGTH, Game, Settings, reveal_time
from _app_scripts.queue_round.majority_prompts import Prompt, PromptPool
from _app_scripts.queue_round.majority_search import Anime
from _app_scripts.queue_round.party_game import ALL_IN_SECONDS


ANIME = {
    "naruto": Anime("mal:20", "Naruto", "https://example.com/n.png", "series:naruto", tracks=("Naruto-OP1.webm",)),
    "shippuden": Anime("mal:1735", "Naruto Shippuden", "https://example.com/s.png", "series:naruto"),
    "bleach": Anime("mal:269", "Bleach", "https://example.com/b.png", "series:bleach", tracks=("Bleach-OP1.webm",)),
    "onepiece": Anime("mal:21", "One Piece", "https://example.com/o.png", "series:one piece"),
    "frieren": Anime("mal:52991", "Frieren", "https://example.com/f.png", "mal:52991"),
    "remote": Anime("al:999", "Somewhere Only AniList Knows", "https://example.com/r.png", "al:999"),
}


class Catalog:
    def get(self, answer_id):
        return next((anime for anime in ANIME.values() if anime.id == answer_id), None)


def make_pool():
    prompts = [Prompt(f"Prompt {section} {n}", section) for section in ("A", "B", "C", "D") for n in range(6)]
    return PromptPool(prompts)


def make_game(players=4, start=True, seed=5, **settings):
    game = Game(make_pool(), Settings(**settings), Catalog(), rng=random.Random(seed))
    names = {f"seat{i}": f"Player {i}" for i in range(players)}
    game.synchronize_players(names, 0)
    if start:
        game.advance(0)         # the host starts: the countdown
        game.advance(0)         # ...skipped
    return game, names


def act(game, key, now=1, **fields):
    return game.submit(key, {"game": game.id, "turn": game.turn, "phase": game.phase, **fields}, now)


def answer(game, key, anime, now=1):
    return act(game, key, now, card=ANIME[anime].id)


def pick_first(game, now=1):
    picker = game.picker
    assert act(game, picker, now, choice="0")
    return picker


def play_round(game, answers, now=1):
    """Pick the first prompt, answer, and run the reveal through to the result."""
    if game.phase == "pick":
        if game.settings.host_picks:
            assert act(game, "nobody", now, choice="0", host=True)
        else:
            pick_first(game, now)
    for key, anime in answers.items():
        assert answer(game, key, anime, now)
    game.advance(now + 1)           # the reveal
    assert game.phase == "reveal"
    game.advance(now + 2)           # the result
    assert game.phase == "result"


def test_host_can_handoff_a_player_prompt_and_its_banner_remains_a_separate_role():
    game, _ = make_game(5, ban=True)
    assert game.picker == "seat0" and game.banner == "seat1"
    request = {"game": game.id, "turn": game.turn, "phase": "pick", "role_revision": 0, "seat": 1}
    assert game.assign_turn(request, 1)
    assert game.picker == "seat1" and game.banner == "seat0"
    assert game.view(1, "seat1")["can_pick"] and not game.view(1, "seat0")["can_pick"]
    assert act(game, "seat1", 2, choice="0", role_revision=1)
    assert game.turn_assignment(2) is None
    assert game.view(2, "seat0")["can_ban"] and game.view(2, "seat1")["can_answer"]

    host_picks, _ = make_game(host_picks=True)
    assert host_picks.turn_assignment(1) is None
    assert not host_picks.assign_turn({**request, "game": host_picks.id}, 1)


def test_the_picker_alone_sees_three_prompts_and_picks_one():
    game, _names = make_game()
    assert game.phase == "pick" and game.picker == "seat0" and game.remaining(0) == Settings().pick
    assert len(game.view(0, "seat0")["offers"]) == 3 and game.view(0, "seat1")["offers"] == []
    assert game.view(0)["offers"] == [] and game.view(0)["picker"] == "Player 0"
    sections = {prompt.section for prompt in game.offers}
    assert len(sections) == 3                   # three different sections
    assert not act(game, "seat1", choice="0")   # not their turn
    offered = game.offers[1]
    assert act(game, "seat0", choice="1")
    assert game.phase == "answer" and game.prompt == offered.text and not game.written
    assert game.played_prompts == [offered] and game.pool.played_here[-1] == offered.key
    assert game.view(1)["prompt"] == offered.text


def test_the_picker_can_write_a_prompt_instead():
    game, _names = make_game()
    assert not act(game, "seat0", clue="x" * (PROMPT_LENGTH + 1))
    assert not act(game, "seat0", clue="  ")
    assert act(game, "seat0", clue="  An anime   with a   beach episode ")
    assert game.prompt == "An anime with a beach episode" and game.written
    assert game.played_prompts == []            # a written prompt isn't in the list's history


def test_no_pick_in_time_or_a_picker_who_sits_out_gets_a_random_prompt():
    game, _names = make_game()
    offers = list(game.offers)
    game.advance(31)
    assert game.phase == "answer" and game.prompt in [prompt.text for prompt in offers]
    assert "random" in game.status
    game, _names = make_game()
    game.sit_out("seat0", True, 2)
    assert game.phase == "answer" and game.prompt


def test_answers_are_private_changeable_and_cut_the_clock_once_all_are_in():
    game, _names = make_game(3)
    pick_first(game)
    assert answer(game, "seat0", "naruto") and answer(game, "seat0", "bleach")
    assert game.answers == {"seat0": ANIME["bleach"].id}
    assert not act(game, "seat1", card="mal:404")          # not an anime the search gave
    assert game.view(1)["groups"] == [] and game.view(1, "seat1")["own_answer"] is None
    assert game.view(1, "seat0")["own_answer"]["title"] == "Bleach"
    assert game.view(1)["players"][0]["answered"] and not game.view(1)["players"][1]["answered"]
    answer(game, "seat1", "remote", 2)
    answer(game, "seat2", "naruto", 3)
    assert game.deadline == 3 + ALL_IN_SECONDS
    assert "al:999" in game.cards


def test_answers_group_by_franchise_and_the_biggest_group_scores():
    game, _names = make_game(6, ban=False)
    play_round(game, {"seat0": "naruto", "seat1": "shippuden", "seat2": "naruto",
                      "seat3": "bleach", "seat4": "bleach", "seat5": "frieren"})
    view = game.view(10)
    assert [group["anime"]["title"] for group in view["groups"]] == ["Frieren", "Bleach", "Naruto"]  # smallest first
    assert view["groups"][-1]["players"] == ["Player 0", "Player 1", "Player 2"]
    assert view["groups"][-1]["winner"] and not view["groups"][1]["winner"]
    assert game.results == {"seat0": 2, "seat1": 2, "seat2": 2}
    assert view["playing"] == ANIME["naruto"].id        # the biggest group's theme
    assert view["own_group"] is None and game.view(10, "seat3")["own_group"] == 1


def test_reveal_music_starts_with_a_visible_group_then_the_winner_takes_over():
    from _app_scripts.queue_round.majority import Session
    from _app_scripts.queue_round.majority_game import REVEAL_LEAD

    game, _ = make_game(4, ban=False)
    session = Session.__new__(Session)
    session.game, session.failed_clips = game, {}
    pick_first(game)
    for key, show in zip(game.rotation, ("frieren", "bleach", "naruto", "naruto")):
        assert answer(game, key, show)
    assert session._clip_card(game.view(1)) is None
    game.advance(2)
    view = game.view(2)
    assert session._clip_card({**view, "scene_elapsed": 0}) is None
    assert session._clip_card({**view, "scene_elapsed": REVEAL_LEAD}) == ANIME["bleach"].id
    assert session._clip_card({**view, "scene_elapsed": REVEAL_LEAD + 2 * view["group_step"] + .01}) == ANIME["naruto"].id
    game.advance(game.deadline)
    result = game.view(10)
    assert session._clip_card(result) == ANIME["naruto"].id
    session.failed_clips[ANIME["naruto"].id] = game.turn
    assert session._clip_card(result) == ANIME["bleach"].id
    assert session._info_card(result) == ANIME["naruto"].id


def test_tied_groups_all_score_and_a_lone_answer_never_does():
    game, _names = make_game(4)
    play_round(game, {"seat0": "naruto", "seat1": "naruto", "seat2": "bleach", "seat3": "bleach"})
    assert game.results == {"seat0": 2, "seat1": 2, "seat2": 2, "seat3": 2}
    game.advance(20)
    game.advance(30)        # recap, then the next round
    assert game.phase == "pick" and game.picker == "seat1"     # the next player picks
    play_round(game, {"seat0": "naruto", "seat1": "bleach", "seat2": "onepiece", "seat3": "frieren"}, 40)
    assert game.results == {}


def test_the_banned_answer_knocks_out_its_group_and_the_banner_scores():
    game, _names = make_game(BAN_MINIMUM + 1, ban=True)
    assert game.picker == "seat0" and game.banner == "seat1"
    pick_first(game)
    assert game.view(1, "seat1")["can_ban"] and not game.view(1, "seat1")["can_answer"]
    assert game.view(1, "seat2")["can_answer"] and game.view(1)["banner"] == "Player 1"
    assert answer(game, "seat1", "naruto")              # the banner's answer is the ban
    assert game.ban == ANIME["naruto"].id and "seat1" not in game.answers
    assert game.view(1, "seat1")["own_ban"]["title"] == "Naruto" and game.view(1, "seat2")["own_ban"] is None
    for key, anime in {"seat0": "shippuden", "seat2": "naruto", "seat3": "naruto", "seat4": "bleach",
                       "seat5": "bleach"}.items():
        answer(game, key, anime)
    game.advance(5)
    assert game.phase == "reveal" and game.remaining(5) == pytest.approx(reveal_time(2, True))
    game.advance(10)
    assert game.caught == {"seat0", "seat2", "seat3"}           # the whole franchise is banned
    assert game.results == {"seat4": 2, "seat5": 2, "seat1": 2}     # the next biggest group wins; the banner's capped
    view = game.view(10)
    assert view["groups"][-1]["banned"] and view["ban"]["title"] == "Naruto"
    assert view["caught"] == ["Player 0", "Player 2", "Player 3"]


def test_the_banned_answer_needs_enough_players():
    game, _names = make_game(BAN_MINIMUM - 1, ban=True)
    assert game.banner is None and not game.view(0)["ban_round"]


def test_the_banner_scores_for_each_player_caught_up_to_the_limit():
    game, _names = make_game(BAN_MINIMUM, ban=True)
    pick_first(game)
    answer(game, game.banner, "bleach")
    play_round(game, {"seat0": "naruto", "seat2": "naruto", "seat3": "bleach", "seat4": "frieren"})
    assert game.results == {"seat0": 2, "seat2": 2, "seat1": 1}     # one caught: one point
    game, _names = make_game(BAN_MINIMUM + 3, ban=True, banner_most=3)
    pick_first(game)
    answer(game, game.banner, "naruto")
    play_round(game, {key: "naruto" for key in game.answerers()})
    assert game.results == {"seat1": 3}                             # everyone fell for it: the limit, 3


def test_a_ban_nobody_named_scores_nothing_for_the_banner():
    game, _names = make_game(BAN_MINIMUM, ban=True)
    pick_first(game)
    answer(game, game.banner, "onepiece")
    play_round(game, {"seat0": "naruto", "seat2": "naruto", "seat3": "bleach", "seat4": "frieren"})
    assert game.results == {"seat0": 2, "seat2": 2} and game.caught == set()


def test_a_banner_who_bans_nothing_gets_nothing():
    game, _names = make_game(BAN_MINIMUM, ban=True)
    play_round(game, {"seat0": "naruto", "seat2": "naruto", "seat3": "bleach", "seat4": "frieren"})
    assert game.ban is None and game.results == {"seat0": 2, "seat2": 2}


def test_when_the_host_picks_they_still_answer_and_are_never_the_banner():
    game, _names = make_game(BAN_MINIMUM + 1, start=False, host_picks=True, ban=True)
    game.set_hosts({"seat0"})
    game.advance(0)
    game.advance(0)
    assert game.picker is None and game.banner not in (None, "seat0")
    assert game.view(0, "seat0", host=True)["can_pick"] and not game.view(0, "seat1")["can_pick"]
    assert not act(game, "seat1", choice="0")           # only the host picks
    assert act(game, "seat0", choice="2", host=True)
    assert game.view(1, "seat0")["can_answer"]          # ...and plays like everyone else
    banners = set()
    for round_number in range(8):
        while game.phase != "pick":
            game.advance(100 + round_number * 10)
        assert act(game, "seat3", choice="0", host=True)
        banners.add(game.banner)
    assert "seat0" not in banners and len(banners) > 2


def test_nobody_answering_moves_on_and_finishing_mid_round_still_scores():
    game, _names = make_game(3)
    pick_first(game)
    game.advance(70)
    assert game.phase == "pick" and game.view(70)["skipped"] == "Round skipped: nobody answered." and game.rounds == 0
    pick_first(game, 70.5)
    answer(game, "seat1", "naruto", 70.5)
    game.advance(70.6)                  # one answer can't make a group
    assert game.phase == "pick" and game.view(70.6)["skipped"] == "Round skipped: only one answer." and game.rounds == 0
    assert game.results == {}
    pick_first(game, 71)
    assert game.view(71)["skipped"] == ""
    answer(game, "seat0", "naruto", 72)
    answer(game, "seat2", "shippuden", 72)
    game.finish(73)
    assert game.phase == "finished" and game.rounds == 1
    assert game.seats["seat0"].score == 2 and game.seats["seat2"].score == 2


def test_rounds_end_the_game_and_the_log_has_the_round():
    game, _names = make_game(3, rounds=1, majority=3)
    play_round(game, {"seat0": "naruto", "seat1": "naruto", "seat2": "remote"})
    assert game.results == {"seat0": 3, "seat1": 3}
    record = game.turn_record()
    assert record["prompt"] == game.prompt and record["picker"] == "Player 0" and record["banner"] is None
    assert record["answers"] == {"Player 0": "Naruto", "Player 1": "Naruto", "Player 2": "Somewhere Only AniList Knows"}
    assert record["groups"][0] == {"anime": "Naruto", "players": ["Player 0", "Player 1"]}
    assert "filename" not in record
    game.advance(20)
    assert game.view(20)["last_turn"]
    game.advance(30)
    assert game.phase == "finished"


def test_the_round_number_counts_from_the_reveal():
    game, _names = make_game(3)
    assert game.round_number() == 1             # picking round 1
    play_round(game, {"seat0": "naruto", "seat1": "naruto"})
    assert game.round_number() == 1 and game.rounds == 1


def test_the_banned_answer_is_on_unless_chosen_off():
    from _app_scripts.queue_round import majority

    try:
        assert Settings().ban
        majority.load_settings({"ban": False})                     # saved while off was the default
        assert majority.settings_config()["ban"]
        majority.load_settings({"ban": False, "version": majority.SETTINGS_VERSION})   # turned off since
        assert not majority.settings_config()["ban"]
    finally:
        majority.load_settings({})


def test_no_clock_over_the_reveal_since_its_length_tells_how_many_groups():
    game, _names = make_game(4, ban=False)
    pick_first(game)
    for key, anime in {"seat0": "naruto", "seat1": "bleach", "seat2": "frieren", "seat3": "onepiece"}.items():
        answer(game, key, anime)
    game.advance(5)
    view = game.view(6)
    assert game.phase == "reveal" and game.remaining(6) == pytest.approx(reveal_time(4, False) - 1)
    assert view["remaining"] is None and view["timer_duration"] is None
    game.advance(game.deadline)
    assert game.phase == "result" and game.view(game.deadline - 1)["remaining"] == pytest.approx(1)


def make_stage(monkeypatch):
    from types import SimpleNamespace

    from PIL import Image
    from _app_scripts.playback import osd_text
    from _app_scripts.queue_round import party_stage
    from _app_scripts.queue_round.majority_stage import Stage

    monkeypatch.setattr(osd_text, "set_countdown", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(osd_text, "set_floating_text", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(osd_text, "osd_command", lambda *_args: None)
    monkeypatch.setattr(party_stage, "_fetch_cover",
                        lambda url: party_stage.Art(Image.new("RGBA", (70, 100), (len(url) * 9 % 255, 90, 160))))
    frames = []
    from mpv_fake import Player as FakeMpv
    backend = FakeMpv(frames)
    return Stage(SimpleNamespace(_p=backend, get_osd_size=lambda: (1920, 1080))), frames


def reveal_view(groups):
    """A reveal's view, as the board gets it: groups of (title, players), smallest first."""
    return {"game": "g", "turn": 1, "round": 1, "phase": "reveal", "paused": False, "remaining": None,
            "timer_duration": None, "status": "", "prompt": "An anime with a vampire", "players": [],
            "groups": [{"anime": {"id": title, "title": title, "cover": f"https://example.com/{title}.png"},
                        "players": players, "banned": False, "winner": False} for title, players in groups],
            "group_step": 2.0, "ban": None, "banner": None, "awards": [], "min_players": 3, "active_players": 6,
            "tiebreak": False}


def test_the_reveal_never_shows_how_many_groups_are_still_to_come(monkeypatch):
    from _app_scripts.queue_round.majority_stage import FLY, ZOOM

    first = [("Frieren", ["Aiko"]), ("Bleach", ["Ben", "Chloe"])]
    more = first + [("Naruto", ["Dev", "Emiko", "Farid"]), ("One Piece", ["Gus", "Hana", "Ivy", "Jun"])]

    def frame(groups, at):
        stage, frames = make_stage(monkeypatch)
        view = reveal_view(groups)
        stage.render(view, 0, 1)
        for job in list(stage.art.values()):
            job.result()
        stage.paint_key = None
        stage.render(view, at, 1)
        return frames[-1].tobytes()

    lead = 0.6
    for at in (lead + ZOOM / 2, lead + 1.0, lead + 2.0 - FLY / 2, lead + 2.0 + 1.0, lead + 4.0 - FLY / 2):
        assert frame(first, at) == frame(more, at), at        # the same, card for card, until the fewer run out
    assert frame(first, lead + 4.0 + FLY + .1) != frame(more, lead + 4.0 + FLY + .1)


def test_each_card_comes_up_alone_then_joins_a_grid_with_room_for_the_cards_out_so_far(monkeypatch):
    stage, frames = make_stage(monkeypatch)
    view = reveal_view([("Frieren", ["Aiko"]), ("Bleach", ["Ben", "Chloe"]), ("Naruto", ["Dev", "Emiko", "Farid"])])
    stage.render(view, 0, 1)
    for job in list(stage.art.values()):
        job.result()
    seen = []
    for at in (0.3, 0.6 + 1.0, 2.6 + 1.0, 4.6 + 1.0, 6.6 + .55, 6.6 + 1.2):
        stage.paint_key = None
        stage.render(view, at, 1)
        seen.append([card["title"] for _box, card in stage.hitboxes])
    assert seen[0] == []                                # before the first one
    assert seen[1] == ["Frieren"]                       # in the middle, alone
    assert seen[2] == ["Frieren", "Bleach"]             # one in the grid, the next in the middle
    assert seen[3] == ["Frieren", "Bleach", "Naruto"]
    def widths():
        return [round(right - left) for (left, _top, right, _bottom), _card in stage.hitboxes]

    assert seen[4] == seen[5] == seen[3] and len(set(widths())) == 1     # all in and grown, the same size...
    grown = widths()
    stage.paint_key = None
    stage.render({**view, "phase": "result"}, 20, 1)
    assert widths() == grown                                            # ...as at the result
    assert stage._animation(view, 0.6 + 1.0) == stage._animation(view, 0.6 + 1.3)     # held still: no repaints
    assert stage._animation(view, 0.6 + .1) != stage._animation(view, 0.6 + .2)       # zooming up


def ban_view(groups, ban=None):
    """A reveal's view with a ban: on the last group's anime, or (given its title) on one nobody named."""
    view = reveal_view(groups)
    if ban is None:
        view["groups"][-1]["banned"] = True
        view["ban"] = view["groups"][-1]["anime"]
    else:
        view["ban"] = {"id": ban, "title": ban, "cover": f"https://example.com/{ban}.png"}
    view.update(banner="Kai", scoring={"majority": 2, "banner": 1, "banner_most": 2})
    return view


def ban_times(groups):
    """When the ban starts, when its X has landed, and when it starts going back into the grid."""
    from _app_scripts.queue_round.majority_game import (
        BAN_ASK, BAN_CAUGHT, BAN_HOLD, BAN_RISE, BAN_SLAM, REVEAL_LEAD, REVEAL_SETTLE, REVEAL_STEP,
    )
    start = REVEAL_LEAD + REVEAL_STEP * len(groups) + REVEAL_SETTLE
    landed = start + BAN_ASK + BAN_RISE + BAN_SLAM
    return start, landed, landed + BAN_CAUGHT + BAN_HOLD


def ready_stage(monkeypatch, view):
    stage, frames = make_stage(monkeypatch)
    stage.render(view, 0, 1)
    for job in list(stage.art.values()):
        job.result()
    return stage, frames


def boxes_at(stage, view, at):
    stage.paint_key = None
    stage.render(view, at, 1)
    return {card["title"]: box for box, card in stage.hitboxes}


def width(box):
    return box[2] - box[0]


THREE = [("Frieren", ["Aiko"]), ("Bleach", ["Ben", "Chloe"]), ("Naruto", ["Dev", "Emiko", "Farid"])]


def test_the_ban_comes_up_alone_after_a_question_then_goes_back_into_the_grid_as_it_grows(monkeypatch):
    from _app_scripts.queue_round.majority_game import BAN_BACK, BAN_CAUGHT, BAN_REST

    view = ban_view(THREE)
    stage, frames = ready_stage(monkeypatch, view)
    start, landed, leave = ban_times(THREE)
    assert leave + BAN_BACK + BAN_REST == pytest.approx(reveal_time(len(THREE), True))   # the game's clock fits it
    before = boxes_at(stage, view, start - .05)
    quiet = frames[-1].tobytes()
    assert set(before) == {"Frieren", "Bleach", "Naruto"} and len({width(box) for box in before.values()}) == 1
    assert boxes_at(stage, view, start + .5) == before and frames[-1].tobytes() != quiet   # the question, over it
    up = boxes_at(stage, view, landed + .1)
    assert width(up["Naruto"]) > 1.3 * width(up["Bleach"])         # up in the middle, larger than the grid's cards
    assert abs((up["Naruto"][0] + up["Naruto"][2]) / 2 - 960) <= 2
    down = boxes_at(stage, view, leave + BAN_BACK + .05)
    assert width(down["Naruto"]) == width(down["Bleach"]) > width(before["Bleach"])   # back, as the grid grew
    assert boxes_at(stage, {**view, "phase": "result"}, 30) == down
    held = stage._animation(view, landed + .05)
    assert held == stage._animation(view, landed + BAN_CAUGHT - .05)               # still while the X sits there...
    caught = stage._animation(view, landed + BAN_CAUGHT + .05)
    assert caught != held and caught == stage._animation(view, leave - .05)        # ...one repaint to catch them


def test_a_ban_nobody_named_comes_up_from_nowhere_then_gets_a_smaller_slot_of_its_own(monkeypatch):
    from _app_scripts.queue_round.majority_game import BAN_BACK

    view = ban_view(THREE, "One Piece")
    stage, _frames = ready_stage(monkeypatch, view)
    start, landed, leave = ban_times(THREE)
    assert "One Piece" not in boxes_at(stage, view, start + .5)
    up = boxes_at(stage, view, landed + .1)
    assert width(up["One Piece"]) > 1.3 * width(up["Bleach"])
    assert abs((up["One Piece"][0] + up["One Piece"][2]) / 2 - 960) <= 2
    down = boxes_at(stage, view, leave + BAN_BACK + .05)
    assert len(down) == 4 and width(down["One Piece"]) == pytest.approx(width(down["Bleach"]) * .8, abs=2)
    assert down["One Piece"][0] > down["Naruto"][2]                 # after the answers
    assert boxes_at(stage, {**view, "phase": "result"}, 30) == down


def test_the_ban_repaints_only_while_something_moves(monkeypatch):
    from _app_scripts.queue_round.majority_game import BAN_BACK, BAN_REST

    view = ban_view(THREE)
    stage, frames = ready_stage(monkeypatch, view)
    start, _landed, leave = ban_times(THREE)
    painted, asked, at = len(frames), 0, start
    while at < leave + BAN_BACK + BAN_REST:
        stage.render(view, at, 1)
        at += .065
        asked += 1
    assert len(frames) - painted < asked * .55


def test_the_picker_can_reroll_once_a_round_for_three_new_prompts():
    game, _ = make_game()
    old = list(game.offers)
    assert game.view(1, "seat0")["can_reroll"] and not game.view(1, "seat1")["can_reroll"]
    assert act(game, "seat0", 2, choice="reroll", deal=0)
    assert len(game.offers) == 3 and not {prompt.key for prompt in game.offers} & {prompt.key for prompt in old}
    assert not act(game, "seat0", 2, choice="reroll")               # once a round
    assert not act(game, "seat0", 2, choice="0", deal=0)            # tapped on the old ones: doesn't land
    assert act(game, "seat0", 2, clue="An anime with a dragon", deal=0)     # a written prompt doesn't mind
    assert game.prompt == "An anime with a dragon"


def test_the_host_rerolls_when_the_host_picks_and_a_late_one_leaves_time():
    game, _ = make_game(host_picks=True, pick=30)
    assert game.view(1, None, host=True)["can_reroll"]
    assert act(game, "nobody", 25, choice="reroll", host=True)      # 5 seconds left: at least 10 to choose
    assert game.remaining(25) == 10
    game, _ = make_game(reroll=False)
    assert not game.view(1, "seat0")["can_reroll"] and not act(game, "seat0", choice="reroll")
