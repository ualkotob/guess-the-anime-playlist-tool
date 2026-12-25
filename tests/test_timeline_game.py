from concurrent.futures import Future
import random
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from _app_scripts.queue_round.party_game import ALL_IN_SECONDS
from _app_scripts.queue_round.party_game import START_SECONDS
from _app_scripts.queue_round.timeline_game import Card, Game, RECAP_SECONDS, Settings, tokens_seconds


YEARS = [1998, 2004, 2006, 2009, 2011, 2013, 2016, 2019, 2021, 2023, 2001, 2015]


def make_game(players=3, years=YEARS, start=True, **settings):
    cards = [Card(str(i), f"Anime {i}", f"https://example.com/{i}.png", year, f"Fall {year}", tier=i % 3)
             for i, year in enumerate(years)]
    game = Game(cards, Settings(**settings), rng=random.Random(5))
    names = {f"seat{i}": f"Player {i}" for i in range(players)}
    game.synchronize_players(names, 0)
    if start:
        game.advance(0)     # the host starts it: a short countdown...
        game.advance(0)     # ...and starting again skips it
    return game, names


def next_card(game, now):
    """Through the reveal, the answer and any standings recap, to the next card."""
    if game.phase == "place":
        game.advance(now)
    while game.phase in ("reveal", "recap"):
        game.advance(now)


def pick(game, key, gap, now):
    return game.submit(key, {"game": game.id, "turn": game.turn, "phase": game.phase, "gap": gap}, now)


def right_gap(game):
    return game._gaps_for(game.cards[game.current].year).start


@pytest.mark.parametrize("length", (20, 90))
@pytest.mark.parametrize("card_number", (1, 5))
def test_theme_starts_early_enough_to_cover_placement_reveal_and_scores(monkeypatch, length, card_number):
    from _app_scripts.queue_round import party_session, timeline

    game, names = make_game()
    for now in range(1, card_number):
        assert pick(game, "seat0", right_gap(game), now)
        next_card(game, now)
    now = card_number - 1
    session = timeline.Session.__new__(timeline.Session)
    session.game = game
    clip = SimpleNamespace(duration=length, idle_active=False, command_async=Mock())
    make_clip = Mock(return_value=clip)
    monkeypatch.setitem(sys.modules, "mpv", SimpleNamespace(MPV=make_clip))
    session.clip = None
    session.clip_state = ""
    session.reveal_key = session._clip_cue(game.current)
    pending = Future()
    pending.set_result(("theme.webm", {}))
    session.clips = {game.current: pending}
    session.track_turn = game.turn
    monkeypatch.setattr(session, "_background", lambda *_args: None)
    monkeypatch.setattr(party_session.random, "uniform", lambda _low, high: high)

    session._audio(now, game.view(now))

    needed = game.settings.pick + tokens_seconds(len(names)) + game.settings.reveal
    if card_number == 5:
        needed += RECAP_SECONDS
    assert make_clip.call_args.kwargs["loop_file"] == "inf"
    load, seek = clip.command_async.call_args_list
    assert load.args == ("loadfile", "theme.webm", "replace")
    command, position, mode = seek.args
    assert (command, mode) == ("seek", "absolute+exact")
    assert float(position) == pytest.approx(max(0, length - needed))



def audio_session(monkeypatch, game, playing_card):
    """A Timeline session mid-game: playing_card's theme playing (or None: the background music)."""
    from _app_scripts.queue_round import timeline

    session = timeline.Session.__new__(timeline.Session)
    session.game = game
    session.clip = SimpleNamespace(duration=90, idle_active=False, command_async=Mock(), volume=0, mute=False,
                                   pause=False)
    session.clip_state = "playing" if playing_card else ""
    session.clip_play_at, session.clip_level, session.clip_entry = 0, 1.0, None
    session.last_card = playing_card
    session.reveal_key = session._clip_cue(playing_card)
    pending = Future()
    pending.set_result(("theme.webm", {}))
    session.clips = {playing_card: pending} if playing_card else {}
    session.track_turn, session.track_due = session._track_key(), False
    wanted = []
    monkeypatch.setattr(session, "_background", lambda want, _now: wanted.append(want))
    return session, wanted


def test_the_final_standings_keep_the_theme_playing(monkeypatch):
    game, _names = make_game()
    session, wanted = audio_session(monkeypatch, game, game.current)
    game.finish(10)
    session._audio(10, game.view(10))       # the final board asks for no card...
    session._audio(20, game.view(20))
    assert session.clip_state == "playing" and not session.clip.command_async.called     # ...and the theme plays on
    assert wanted == [False, False]                                                      # the music stays out of it


def test_the_final_standings_keep_the_background_music_playing(monkeypatch):
    game, _names = make_game()
    session, wanted = audio_session(monkeypatch, game, None)
    game.finish(10)
    session._audio(10, game.view(10))
    assert wanted == [True] and not session.track_due        # the same track carries on


def test_one_card_starts_on_the_timeline_and_each_turn_deals_one():
    game, _names = make_game(start=False)
    assert len(game.timeline) == 1 and game.cards[game.timeline[0]].tier == 0     # a well-known one
    left = sum(len(pile) for pile in game.tiers.values()) + (game.upcoming is not None)
    assert left == len(YEARS) - 1
    game.advance(0)
    game.advance(0)
    assert game.phase == "place" and game.turn == 1 and game.current not in game.timeline
    assert game.remaining(0) == Settings().pick
    assert game.view(0)["cards_total"] == 0      # no limit: the game goes on until the host stops it


def test_correct_and_one_off_score_their_points_and_the_card_joins_the_timeline():
    game, names = make_game(4, cards=3, correct=3, close=1)
    right_player, close_player, wrong_player, idle = names
    right = right_gap(game)
    gaps = len(game.columns()) + 1
    close = right + 1 if right + 1 < gaps else right - 1
    assert pick(game, right_player, right, 1)
    assert pick(game, close_player, close, 2)
    assert pick(game, wrong_player, close, 3) and pick(game, wrong_player, right, 4)   # picks can change
    assert game.deadline == Settings().pick         # someone is still choosing
    view = game.view(4)
    assert [ballot["voted"] for ballot in view["ballots"]] == [True, True, True, False]
    assert view["picks"] == [] and "year" not in view["card"]        # nothing given away while placing
    game.tick(Settings().pick)
    assert game.phase == "reveal" and game.reveal_stage == "tokens"
    assert game.remaining(Settings().pick) == pytest.approx(tokens_seconds(3))
    assert {p["name"]: p["gap"] for p in game.view(31)["picks"]} == {
        names[right_player]: right, names[close_player]: close, names[wrong_player]: right}
    game.advance(40)
    view = game.view(40)
    assert view["reveal_stage"] == "answer" and view["card"]["year"] == game.cards[game.current].year
    assert {award["name"]: (award["outcome"], award["points"]) for award in view["awards"]} == {
        names[right_player]: ("correct", 3), names[close_player]: ("close", 1), names[wrong_player]: ("correct", 3)}
    assert view["timeline"][view["inserted"]]["cards"][-1]["id"] == game.current and len(view["timeline"]) == 2
    years = [column["year"] for column in view["timeline"]]
    assert years == sorted(years) and not view["stacked"]
    assert view["correct"] == [right] and view["close"] == [close]
    assert game.awards[:1] == [(names[right_player], 3)]
    assert {player["name"]: player["round_points"] for player in view["standings"]}[names[right_player]] == 3
    game.advance(41)
    assert game.phase == "place" and game.turn == 2


def test_everyone_placed_cuts_the_clock_short_and_solo_play_works():
    game, names = make_game(1, start=False)
    assert game.deadline is None                     # the host starts it, even solo
    game.advance(0)
    assert game.deadline == START_SECONDS
    game.advance(1)
    (solo,) = names
    assert pick(game, solo, 0, 2)
    assert game.deadline == 2 + ALL_IN_SECONDS


def test_anime_from_the_same_year_stack_without_adding_gaps():
    game, names = make_game(2, years=[2010, 2010, 2000, 2020, 2015, 2005, 2010])
    game.timeline = ["2", "0", "1", "3"]          # 2000, 2010, 2010, 2020
    assert [(year, len(cards)) for year, cards in game.columns()] == [(2000, 1), (2010, 2), (2020, 1)]
    assert game._gaps_for(2010) == range(1, 3)    # either side of the 2010 stack
    assert game._gaps_for(2005) == range(1, 2) and game._gaps_for(2015) == range(2, 3)
    game.current = "6"                            # another 2010
    first, second = names
    game.phase, game.turn = "place", 1
    assert pick(game, first, 2, 1) and pick(game, second, 0, 1)
    assert not pick(game, first, 4, 1)            # only the four gaps around three years
    game.advance(2)
    game.advance(3)
    view = game.view(3)
    assert view["stacked"] and view["inserted"] == 1 and len(view["timeline"]) == 3
    assert [card["id"] for card in view["timeline"][1]["cards"]] == ["0", "1", "6"]    # on top of its year
    assert view["correct"] == [1, 2] and view["close"] == [0, 3]
    assert {award["name"]: award["outcome"] for award in view["awards"]} == {names[first]: "correct", names[second]: "close"}


@pytest.mark.parametrize("limit", (2, 5))
def test_the_game_ends_after_its_cards_and_logs_each_one(limit):
    game, names = make_game(2, cards=limit)
    first = next(iter(names))
    for turn in range(1, limit + 1):
        assert pick(game, first, right_gap(game), turn * 10)
        game.advance(turn * 10 + 1)
        game.advance(turn * 10 + 2)
        record = game.turn_record()
        assert record["turn"] == turn and record["correct"] == [names[first]] and record["points"] == {names[first]: 1}
        assert "filename" not in record      # a nested anime, so it doesn't count as a played theme
        assert game.view(turn * 10 + 2)["last_turn"] == (turn == limit)
        game.advance(turn * 10 + 3)
    assert game.phase == "finished" and game.round_number() == limit
    assert game.standings_record()[0] == {"name": names[first], "score": limit}


def test_a_pause_stops_the_clock_but_not_the_picks():
    game, names = make_game(2)
    first, second = names
    game.pause(5)
    assert pick(game, first, 0, 500) and pick(game, second, 1, 501)     # long past the clock, which stopped at 5
    assert game.phase == "place" and game.remaining(600) == Settings().pick - 5
    game.pause(600)
    game.synchronize_players(names, 600)
    assert game.remaining(600) == ALL_IN_SECONDS


def test_players_sitting_out_aren_t_dealt_in_or_waited_for():
    game, names = make_game(3)
    first, second, resting = names
    assert game.sit_out(resting, True, 1)
    assert not pick(game, resting, 0, 2) and not game.view(2, resting)["can_pick"]
    assert pick(game, first, 0, 3) and pick(game, second, 0, 4)
    assert game.deadline == 4 + ALL_IN_SECONDS
    assert game.phase_status() == ({names[first], names[second]}, {names[first], names[second]})


def test_session_log_text_reads_like_the_rest():
    from _app_scripts.file import session_end

    session_stats = session_end.session_stats
    entries = [{"timestamp": f"2026-12-07 21:0{minute}:00", **entry} for minute, entry in enumerate([
        {"type": "timeline_start", "players": ["Aiko", "Ben"]},
        {"type": "timeline_turn", "turn": 1, "anime": {"title": "Made in Abyss", "year": 2017, "season": "Summer 2017"},
         "correct": ["Aiko"], "close": ["Ben"], "points": {"Aiko": 1}},
        {"type": "timeline_end", "standings": [{"name": "Aiko", "score": 3}, {"name": "Ben", "score": 0}]},
    ])]
    assert session_stats.get_session_summary_counts(entries)["timeline_count"] == 1
    text = session_stats.generate_session_stats(entries)
    assert "Timeline Rounds: 1" in text
    lines = session_stats.generate_text_from_session_data(entries)
    assert "[TIMELINE #1] Made in Abyss (Summer 2017) | Correct: Aiko | One off: Ben | Points: Aiko +1" in str(lines)


def test_settings_keep_to_their_limits():
    from _app_scripts.queue_round import timeline

    try:
        timeline.load_settings({"pick": 45, "reveal": 999, "cards": 12, "correct": 3, "close": 11, "version": 1})
        assert timeline.settings_config() == {"pick": 45, "reveal": 6, "start_cards": 1, "cards": 12, "target": 0,
                                              "tiebreak": False,
                                              "correct": 3, "close": 0, "version": 2}
        timeline.load_settings({"cards": 10, "version": 1})     # the old default: now no limit
        assert timeline.settings_config()["cards"] == 0
    finally:
        timeline.load_settings({})


def test_queueing_one_party_game_takes_the_other_out_of_the_queue(monkeypatch):
    import threading
    from _app_scripts.queue_round import party, party_session, storyteller, timeline

    building = threading.Event()

    monkeypatch.setattr(party_session, "online", lambda: True)
    monkeypatch.setattr(party_session, "refresh_up_next", lambda: None)
    monkeypatch.setattr(party_session, "playlist_source", lambda: {})
    monkeypatch.setattr(storyteller.MODE, "_announce", lambda _show: None)
    monkeypatch.setattr(storyteller.MODE, "_queued", ("cards", None))
    root = SimpleNamespace(after=lambda *_args: None)
    monkeypatch.setattr(party_session.state.widgets, "root", root, raising=False)
    monkeypatch.setattr(timeline.MODE, "build_deck", lambda *_args: building.wait(5) and [])
    assert party.queued_title() == "Storyteller"
    timeline.toggle_queue(lambda *_args, **_kwargs: None)
    try:
        assert not storyteller.queued() and timeline.queue_pending() and party.queued_title() == "Timeline"
    finally:
        building.set()
        timeline.MODE.clear_queue()


def make_stage(monkeypatch, size=(1920, 1080)):
    from PIL import Image
    from _app_scripts.playback import osd_text
    from _app_scripts.queue_round import party_stage
    from _app_scripts.queue_round.timeline_stage import Stage

    labels = {}
    monkeypatch.setattr(osd_text, "set_countdown", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(osd_text, "set_floating_text", lambda name, value, **_kwargs: labels.__setitem__(name, value))
    monkeypatch.setattr(osd_text, "osd_command", lambda *_args: None)
    monkeypatch.setattr(party_stage, "_fetch_cover", lambda _url: party_stage.Art(Image.new("RGBA", (70, 100), "red")))
    frames = []
    from mpv_fake import Player as FakeMpv
    backend = FakeMpv(frames)
    return Stage(SimpleNamespace(_p=backend, get_osd_size=lambda: size)), frames, labels


def test_every_phase_renders_at_native_size(monkeypatch):
    stage, frames, labels = make_stage(monkeypatch)
    game, names = make_game(3, start=False)
    stage.render(game.view(0), 0, game.revision)
    assert labels["Timeline"] == "TIMELINE" and frames[-1].size == (1920, 1080)
    game.advance(1)
    game.advance(1)
    stage.render(game.view(1), 1, game.revision)
    assert labels["Timeline"] == "WHEN DID IT AIR?" and labels["Timeline Turn"] == "#1"
    assert labels["Timeline Info"] == "0/3 PLACED"
    for index, key in enumerate(names):
        assert pick(game, key, index % 2, 2)
    game.advance(3)
    for at in (3.2, 4.5, 9):
        stage.render(game.view(at), at, game.revision)
    assert labels["Timeline Info"] == "THE PICKS ARE IN"
    game.advance(10)
    for at in (10.3, 12):
        stage.render(game.view(at), at, game.revision)
    year = game.cards[game.current].year
    assert labels["Timeline"] == f"AIRED FALL {year}"
    game.finish(20)
    stage.render(game.view(20), 20, game.revision)
    assert labels["Timeline"] == "FINAL STANDINGS"
    assert all(frame.size == (1920, 1080) for frame in frames)


def test_one_off_still_shows_when_it_scores_nothing():
    game, names = make_game(2)              # the defaults: 1 for correct, nothing for one off
    first, second = names
    right = right_gap(game)
    gaps = len(game.columns()) + 1
    assert pick(game, first, right, 1) and pick(game, second, right + 1 if right + 1 < gaps else right - 1, 2)
    game.advance(3)
    game.advance(4)
    view = game.view(4, second)
    assert view["own_outcome"] == "close" and view["own_points"] == 0
    assert [(award["name"], award["outcome"], award["points"]) for award in view["awards"]] == [
        (names[first], "correct", 1), (names[second], "close", 0)]
    assert game.awards == [(names[first], 1)]       # nothing sent to the scoreboard for one off
    assert view["scoring"] == {"correct": 1, "close": 0}


def test_dealing_takes_turns_between_popularity_groups():
    years = [1990 + i for i in range(30)]
    game, names = make_game(1, years=years)
    (solo,) = names
    dealt = []
    now = 1
    while game.phase == "place" and len(dealt) < 12:
        dealt.append(game.cards[game.current].tier)
        assert pick(game, solo, 0, now)
        next_card(game, now)
        now += 1
    assert [dealt[i:i + 3].count(tier) for i in range(0, 12, 3) for tier in range(3)] == [1] * 12   # one of each, every 3


def test_a_target_score_ends_the_game_and_no_limit_plays_until_the_deck_runs_out():
    game, names = make_game(1, target=2)
    (solo,) = names
    for now in (1, 2):
        assert pick(game, solo, right_gap(game), now)
        game.advance(now)
        game.advance(now)
        assert game.view(now)["last_turn"] == (now == 2)       # "end in…" once the target is reached
        game.advance(now)
    assert game.phase == "finished" and game.standings_record()[0]["score"] == 2
    game, names = make_game(1, years=YEARS[:4])
    (solo,) = names
    for now in range(1, 10):
        if game.phase != "place":
            break
        pick(game, solo, 0, now)
        next_card(game, now)
    assert game.phase == "finished" and game.turn == 3          # the anchor plus three cards: all of them


def play_card(game, now, chosen):
    """Each player picks a gap (chosen: {key: "correct" or "wrong"}) and the card plays out to its answer."""
    correct = game._gaps_for(game.cards[game.current].year)
    gaps = len(game.columns()) + 1
    for key, how in chosen.items():     # one off scores nothing by default, so any other gap is wrong
        gap = correct.start if how == "correct" else next(gap for gap in range(gaps) if gap not in correct)
        assert pick(game, key, gap, now)
    game.advance(now)
    game.advance(now)


def test_only_every_fifth_placed_card_shows_the_points_earned_since_the_last_recap():
    game, names = make_game(2, years=range(1990, 2004))
    first, second = names
    game.advance(1)  # Skip a card before any placements.
    for card_number in range(1, 11):
        player = first if card_number < 5 else second
        play_card(game, card_number * 15, {player: "wrong" if card_number == 5 else "correct"})
        answer_ends = game.deadline
        game.tick(answer_ends)
        if card_number not in (5, 10):
            assert game.phase == "place"
            continue
        view = game.view(answer_ends)
        assert view["phase"] == "recap" and view["round"] == card_number
        assert view["remaining"] == RECAP_SECONDS
        scores = {player["name"]: (player["round_points"], player["score"]) for player in view["standings"]}
        assert scores[names[first]] == (4 if card_number == 5 else 0, 4)
        assert scores[names[second]] == ((0, 0) if card_number == 5 else (5, 5))
        game.tick(game.deadline)
        assert game.phase == "place"


def test_host_ends_after_the_answer_when_no_points_were_scored():
    game, _names = make_game()
    game.request_end_after_round(1)
    assert pick(game, "seat0", 0 if right_gap(game) else len(game.columns()), 1)      # wrong
    game.advance(2)
    assert game.phase == "reveal" and game.reveal_stage == "tokens"
    game.tick(game.deadline)
    assert game.reveal_stage == "answer" and game.view(3)["last_turn"]
    game.tick(game.deadline)
    assert game.phase == "finished" and game.rounds == game.turn == 1


@pytest.mark.parametrize("tiebreak", [False, True])
def test_a_tie_for_the_lead_plays_on_only_with_the_tiebreak_setting(tiebreak):
    from _app_scripts.queue_round.timeline_stage import Stage

    years = [1990 + 3 * i for i in range(12)]
    game, names = make_game(2, years=years, target=1, tiebreak=tiebreak)
    first, second = names
    play_card(game, 1, {first: "correct", second: "correct"})       # both reach the target, level
    assert game.view(1)["last_turn"] is not tiebreak
    game.advance(2)
    if not tiebreak:
        assert game.phase == "finished"                             # a shared win
        return
    assert game.phase == "place" and game.view(3)["tiebreak"]
    assert Stage.turn_text(None, game.view(3)) == "TIEBREAK"
    play_card(game, 4, {first: "correct", second: "wrong"})
    assert game.view(4)["last_turn"] and not game.view(4)["tiebreak"]
    game.advance(5)
    assert game.phase == "finished" and game.standings_record()[0]["name"] == names[first]


def test_the_tiebreak_setting_is_a_yes_or_no():
    from _app_scripts.queue_round import timeline
    from _app_scripts.queue_round.party_game import end_text

    try:
        timeline.load_settings({"tiebreak": True})
        assert timeline.settings_config()["tiebreak"] is True
        timeline.load_settings({"tiebreak": 1})                     # a number isn't a yes/no
        assert timeline.settings_config()["tiebreak"] is False
    finally:
        timeline.load_settings({})
    game, _names = make_game(start=False, target=5)
    assert not game.update_settings(tiebreak=1) and game.update_settings(tiebreak=True)
    assert game.view(0)["ends"]["text"] == end_text(0, 5, "card", True)
    assert "plays on, a card at a time" in end_text(0, 5, "card", True)
    assert end_text(0, 0, "card", True) == "Plays on until the host ends it."


def test_several_starting_cards_spread_across_the_years():
    years = [1990 + i for i in range(36)]
    game, _names = make_game(1, years=years, start=False, start_cards=3)
    placed = [game.cards[card].year for card in game.timeline]
    assert len(placed) == 3 and placed == sorted(placed) and len(set(placed)) == 3
    assert all(game.cards[card].tier == 0 for card in game.timeline)       # well-known ones
    assert placed[0] < 2004 < placed[1] < 2016 < placed[2]                  # about a quarter, half, three quarters
    view = game.view(0)
    assert len(view["timeline"]) == 3
    shown = len(view["rules_samples"]["timeline"]) + 1      # the lobby's pictures took theirs out of the deck too
    left = sum(len(pile) for pile in game.tiers.values()) + (game.upcoming is not None)
    assert left == len(years) - 3 - shown


def test_the_host_can_change_the_starting_cards_in_the_lobby():
    from _app_scripts.queue_round import timeline

    years = [1990 + i for i in range(36)]
    game, _names = make_game(2, years=years, start=False)
    total = len(game.cards)

    def counted():
        return len(game.timeline) + sum(len(pile) for pile in game.tiers.values()) + (game.upcoming is not None)

    assert len(game.timeline) == 1
    assert game.update_settings(start_cards=4)
    assert len(game.timeline) == 4 and len({game.cards[card].year for card in game.timeline}) == 4
    assert counted() == total                           # the old starting card went back in the deck
    assert game.update_settings(start_cards=1) and len(game.timeline) == 1 and counted() == total
    session = timeline.Session.__new__(timeline.Session)
    session.mode, session.game, session.web_colors = timeline.MODE, game, {}
    form = session._player_view(0, "seat0", True)["settings_form"]
    assert [field["key"] for field in form] == ["start_cards", "cards", "target", "tiebreak"]
    game.advance(0)
    game.advance(0)
    assert not game.update_settings(start_cards=3) and len(game.timeline) == 1     # not once it's started


def test_a_card_nobody_places_is_skipped_and_stays_off_the_timeline():
    game, _names = make_game(cards=3)
    skipped, timeline = game.current, list(game.timeline)
    assert game.round_number() == 1
    game.advance(2)
    assert game.phase == "place" and game.current != skipped and game.timeline == timeline
    assert game.rounds == 0 and game.round_number() == 1        # still the first card that counts
    assert game.view(2)["skipped"] == "Card skipped: nobody placed it."
    assert pick(game, "seat0", right_gap(game), 3)
    next_card(game, 4)
    assert game.rounds == 1 and game.round_number() == 2 and game.view(4)["skipped"] == ""
