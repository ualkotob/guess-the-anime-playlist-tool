import json
import random
from collections import Counter
from dataclasses import replace

from _app_scripts.queue_round.party_game import RECAP_SECONDS
from _app_scripts.queue_round.whod_win_game import (
    ACT_COOLDOWN, HAND, REVEAL_SECONDS, SWAP_HAND, Card, Game, Prompt, Settings, load_prompt_ages,
    load_prompts, prompt_key, prompt_rest, save_played_prompts,
)


SERIES = {"naruto": 0, "bleach": 0, "onepiece": 0, "frieren": 0, "spy": 1, "mob": 1, "kaiba": 2, "tatami": 2}
ROLES = ("m", "m", "s", "s", "a", "a")


def deck(series=SERIES):
    return [Card(f"anidb:{name}{index}.jpg", f"{name.title()} {index}", name.title(),
                 f"https://cdn.anidb.net/images/main/{name}{index}.jpg", role, tier, name)
            for name, tier in series.items() for index, role in enumerate(ROLES)]


PROMPTS = [Prompt(f"Who'd do thing {quality}{index}?", quality, f"core{quality}" if index < 2 else "")
           for quality in "abcdefghij" for index in range(3)]


def make_game(players=4, start=True, seed=3, cards=None, prompts=PROMPTS, past=None, ages=None, **settings):
    game = Game(cards or deck(), Settings(**settings), prompts=prompts, rng=random.Random(seed), past=past,
                prompt_ages=ages)
    names = {f"seat{i}": f"Player {i}" for i in range(players)}
    game.synchronize_players(names, 0)
    if start:
        game.advance(0)         # the host starts: the countdown
        game.advance(0)         # ...skipped
    return game, names


def act(game, key, now=1, **fields):
    return game.submit(key, {"game": game.id, "turn": game.turn, "phase": game.phase, **fields}, now)


def pick(game, which=0, now=1):
    """Whoever's picking takes the card at that place in their hand ("keep" to keep)."""
    return act(game, game.picker, now, card="keep" if which == "keep" else game.hand[which])


def to_vote(game, now=1):
    """From picking to the vote: both picks, and the reveal skipped."""
    assert game.phase == "pick"
    assert pick(game, 0, now)
    assert game.phase == "counter"
    assert pick(game, 0, now)
    assert game.phase == "reveal"
    game.advance(now)               # the reveal's over
    assert game.phase == "vote"


def vote(game, key, side, now=2):
    return act(game, key, now, choice=str(side))


def decide(game, *sides, now=3):
    """The voters vote in turn (left side 0, right side 1, None to skip), then time's up."""
    for key, side in zip(game.voters(), sides):
        if side is not None:
            assert vote(game, key, side, now)
    game.advance(now)
    assert game.phase == "result"
    return game.outcome


# ── a matchup ─────────────────────────────────────────────────────────────
def test_the_first_picker_gets_a_secret_prompt_and_a_hand_of_six():
    game, names = make_game()
    assert game.phase == "pick" and game.turn == 1
    picker = game.picker
    assert len(game.hand) == HAND
    assert len({game.cards[card].franchise for card in game.hand}) == HAND      # six series
    roles = Counter(game.cards[card].role for card in game.hand)
    assert roles["m"] >= 2 and roles["s"] >= 2 and roles["a"] >= 1
    mine = game.view(1, picker)
    other = game.view(1, next(key for key in names if key != picker))
    assert mine["matchup"]["prompt"] == game.prompt.text and mine["can_pick"] and len(mine["hand"]) == HAND
    assert other["matchup"]["prompt"] is None and other["hand"] == [] and not other["can_pick"]
    assert game.view(1)["matchup"]["prompt"] is None        # the TV keeps it secret too


def test_only_the_picker_can_pick_and_only_from_their_hand():
    game, names = make_game()
    other = next(key for key in names if key != game.picker)
    assert not act(game, other, card=game.hand[0])
    outside = next(card for card in game.cards if card not in game.hand)
    assert not act(game, game.picker, card=outside)
    assert not act(game, game.picker, card="keep")       # nothing to keep in an opening
    chosen = game.hand[2]
    assert pick(game, 2)
    assert game.phase == "counter" and game.sides[0]["card"] == chosen       # straight on to the answer
    assert game.deadline == 1 + game.settings.counter


def test_the_picks_stay_secret_until_both_are_in():
    game, names = make_game(players=4)
    challenger = game.picker
    pick(game, 2)
    chosen = game.sides[0]["card"]
    answerer = game.picker
    voter = next(key for key in names if key not in (challenger, answerer))
    tv, mine, theirs, other = (game.view(2, key) for key in (None, challenger, answerer, voter))
    assert mine["matchup"]["prompt"] == game.prompt.text and mine["matchup"]["slots"][0]["card"]["id"] == chosen
    # The answering side sees the character, not the prompt; everyone else (the TV too) sees neither.
    assert theirs["matchup"]["prompt"] is None and theirs["matchup"]["slots"][0]["card"]["id"] == chosen
    for view in (tv, other):
        assert view["matchup"]["prompt"] is None
        assert view["matchup"]["slots"][0]["card"] is None and view["matchup"]["slots"][0]["locked"]
    pick(game, 1)
    assert game.phase == "reveal" and game.deadline == 1 + REVEAL_SECONDS
    for key in (None, voter, answerer):
        view = game.view(3, key)
        assert view["matchup"]["prompt"] == game.prompt.text
        assert [slot["card"]["id"] for slot in view["matchup"]["slots"]] == [side["card"] for side in game.sides]
    assert game.view(3)["remaining"] is None        # no clock over the reveal


def test_an_opening_counter_goes_to_the_next_player_with_a_fresh_hand():
    game, _ = make_game()
    first = game.picker
    pick(game, 0)
    left = game.sides[0]["card"]
    assert game.phase == "counter" and game.picker != first
    assert len(game.hand) == HAND and left not in game.hand and game.keep is None
    view = game.view(2, game.picker)
    assert view["matchup"]["slots"][0]["card"]["id"] == left and view["keep"] is None
    pick(game, 1)
    assert game.phase == "reveal"
    game.advance(3)
    assert game.phase == "vote"
    assert set(game.voters()) == set(game.rotation) - set(game.fighters())


def test_votes_change_until_time_is_up_and_only_voters_vote():
    game, _ = make_game()
    to_vote(game)
    voter = game.voters()[0]
    assert vote(game, voter, 0)
    revision = game.revision
    assert vote(game, voter, 0) and game.revision == revision       # the same vote again changes nothing
    assert vote(game, voter, 1) and game.votes[voter] == "1"
    assert not act(game, game.fighters()[0], choice="0")           # fighters don't vote
    assert not vote(game, voter, 2)
    assert not game.submit(voter, {"game": game.id, "turn": game.turn, "phase": "vote", "choice": "0"},
                           game.deadline)                           # too late


def test_the_tv_sees_the_live_tally_and_the_phones_do_not():
    game, _ = make_game(players=5)
    to_vote(game)
    first, second = game.voters()[:2]
    vote(game, first, 0)
    vote(game, second, 1)
    vote(game, second, 0)
    assert game.view(3)["tally"] == [2, 0]
    assert "tally" not in game.view(3, first)
    assert game.view(3)["players"] == [{"name": game.seats[key].name, "done": key in game.votes}
                                       for key in game.voters()]


def test_fighters_act_up_on_the_tv_without_waking_the_phones():
    game, _ = make_game()
    to_vote(game)
    left, right = game.fighters()
    revision = game.revision
    assert act(game, left, now=2, choice="lunge")
    assert act(game, right, now=2.1, choice="flip")
    assert act(game, left, now=2 + ACT_COOLDOWN / 2, choice="spin")   # too soon: let go, not refused
    assert act(game, left, now=2 + ACT_COOLDOWN, choice="sparkle")
    assert not act(game, left, now=4, choice="dance")
    assert game.revision == revision
    assert game.flipped == [False, True]
    view = game.view(3)
    assert [(item["side"], item["kind"]) for item in view["acts"]] == [(0, "lunge"), (1, "flip"), (0, "sparkle")]
    assert view["matchup"]["slots"][1]["flipped"]
    assert game.view(10)["acts"] == []          # shown for a while only
    assert game.view(3, left)["can_act"] and not game.view(3, game.voters()[0])["can_act"]


# ── scoring and the ring ──────────────────────────────────────────────────
def test_a_win_scores_two_and_the_winner_takes_the_ring():
    game, _ = make_game(players=5)
    to_vote(game)
    left, right = game.fighters()
    out = decide(game, 0, 0, 1)
    assert out["winner"] == 0 and out["points"] == [2, 1] and not out["sweep"]
    assert game.seats[left].score == 2 and game.seats[right].score == 1     # the loser had a vote
    assert game.champion == {"player": left, "card": game.sides[0]["card"], "streak": 1, "from": 0}
    assert game.view(4)["matchup"]["outcome"]["champion"] == game.seats[left].name


def test_a_clean_sweep_scores_three_and_a_lone_vote_is_no_sweep():
    game, _ = make_game(players=5)
    to_vote(game)
    out = decide(game, 1, 1, 1)
    assert out["sweep"] and out["points"] == [0, 3]
    game, _ = make_game(players=3)
    to_vote(game)
    out = decide(game, 0)
    assert not out["sweep"] and out["points"] == [2, 0]


def test_a_tie_scores_both_and_an_opening_tie_leaves_the_ring_empty():
    game, _ = make_game(players=4)
    to_vote(game)
    out = decide(game, 0, 1)
    assert out["winner"] is None and out["points"] == [2, 2]
    assert game.champion is None and game.outcome["champion"] is None
    game, _ = make_game(players=4)
    to_vote(game)
    out = decide(game, None, None)
    assert out["points"] == [1, 1]          # nobody voted: half


def test_the_champion_defends_against_the_next_challenger():
    game, _ = make_game(players=4)
    to_vote(game)
    decide(game, 0, 0)
    champion = game.champion["player"]
    kept = game.champion["card"]
    game.advance(5)                         # the result's over: the next matchup
    assert game.phase == "pick" and game.turn == 2
    challenger = game.picker
    assert challenger not in game.fought and challenger != champion
    assert kept not in game.hand
    tv = game.view(5)["matchup"]["slots"]
    assert tv[1]["champion"] and tv[1]["card"]["id"] == kept and tv[1]["from"] == 0 and tv[0]["picking"]
    pick(game, 0)
    assert game.phase == "counter" and game.picker == champion
    assert len(game.hand) == SWAP_HAND and game.keep == kept
    phone = game.view(6, champion)
    assert phone["keep"]["id"] == kept and len(phone["hand"]) == SWAP_HAND
    assert phone["matchup"]["prompt"] is None and phone["matchup"]["slots"][0]["card"]["id"] == game.sides[0]["card"]
    tv = game.view(6)["matchup"]["slots"]
    assert tv[0]["locked"] and tv[1]["card"]["id"] == kept and tv[1]["picking"]     # the champion thinks it over
    assert pick(game, "keep")
    assert game.sides[1] == {"player": champion, "card": kept, "kept": True, "defending": True}
    game.advance(7)
    out = decide(game, 1, 1)
    assert out["points"] == [0, 3 + 1]      # a clean sweep, with the kept character
    assert out["kept_bonus"] and out["defended"]
    assert game.champion["streak"] == 2 and game.champion["from"] == 1


def test_a_swapped_character_wins_without_the_keep_bonus():
    game, _ = make_game(players=4)
    to_vote(game)
    decide(game, 0, 0)
    game.advance(5)
    pick(game, 0)
    swapped = game.hand[0]
    pick(game, 0)
    assert game.sides[1]["card"] == swapped and not game.sides[1]["kept"]
    game.advance(7)
    out = decide(game, 1, 0, now=8)
    assert out["winner"] is None                    # one vote each
    assert out["held"] and game.champion["card"] == swapped and game.champion["streak"] == 1


def test_a_champion_steps_down_undefeated_after_enough_wins():
    game, _ = make_game(players=4, reign=2)
    to_vote(game)
    decide(game, 1, 1)
    champion = game.champion["player"]
    game.advance(5)
    to_vote(game)
    out = decide(game, 1, 1)
    assert out["retired"] and out["champion"] == champion and out["streak"] == 2
    assert game.champion is None
    assert game.view(9)["matchup"]["outcome"]["retired"]


def test_a_round_ends_once_everyone_has_fought():
    from _app_scripts.queue_round.whod_win_stage import Stage

    game, _ = make_game(players=3)
    stage = Stage.__new__(Stage)
    assert stage.turn_text(game.view(0)) == "MATCHUP 1"
    to_vote(game)
    decide(game, 0)
    assert len(game.fought) == 2
    game.advance(5)
    assert game.phase == "pick" and game.picker not in game.fought
    assert stage.turn_text(game.view(5)) == "MATCHUP 2"
    assert game.player_view(5, game.picker)["matchup"]["number"] == 2
    to_vote(game)
    decide(game, 1)
    game.advance(6)
    assert game.phase == "recap" and game.rounds == 1 and game.deadline == 6 + RECAP_SECONDS
    assert stage.turn_text(game.view(6)) == "ROUND 1"
    assert game.turn_record()["turn"] == 1 and len(game.turn_record()["matchups"]) == 2
    game.advance(7)
    assert game.phase == "pick" and game.round_number() == 2 and game.fought == set()
    assert stage.turn_text(game.view(7)) == "MATCHUP 3"
    assert game.champion and game.picker != game.champion["player"]


def test_character_theme_follows_the_season_of_the_selected_role(monkeypatch):
    from _app_scripts.file.metadata import metadata_fetch
    from _app_scripts.queue_round import majority_search, whod_win

    base = {"series": ["Show"], "cover": "https://example.com/cover.png"}
    entries = {
        "first-op": {**base, "title": "Show", "mal": 1, "slug": "OP1",
                     "characters": [["s", "Hero", "old.jpg"], ["m", "Friend", "friend.jpg"]]},
        "sequel-insert": {**base, "title": "Show 2", "mal": 2, "slug": "IN1", "characters": [["m", "Hero", "new.jpg"]]},
        "special": {**base, "title": "Special", "mal": 3, "characters": [["m", "Guest", "guest.jpg"]]},
    }
    monkeypatch.setattr(metadata_fetch, "get_metadata", entries.get)
    monkeypatch.setattr(majority_search, "theme_entries", {2: ("second-ed",), 3: ()}.__getitem__)
    cards = {card.name: card for card in whod_win._build_deck({"playlist": list(entries)}, [(0, 100)])}
    assert cards["Hero"].id == "anidb:new.jpg" and cards["Hero"].tracks == ("second-ed",)
    assert cards["Friend"].tracks == ("first-op",)
    assert cards["Guest"].tracks == ("first-op", "second-ed")


def test_theme_waits_for_a_public_fighter_then_follows_the_winner_and_champion():
    from _app_scripts.queue_round import whod_win
    from _app_scripts.queue_round.whod_win_stage import BEAT, PIECES, SLAM

    game, _ = make_game(cards=[replace(card, tracks=(card.series + "-OP",)) for card in deck()])
    session = whod_win.Session.__new__(whod_win.Session)
    session.game, session.failed_clips = game, {}
    assert session._clip_card(game.view(0)) is None
    assert pick(game)
    assert session._clip_card(game.view(1)) is None     # the fighter's phone already knows the pick
    assert pick(game)
    left, right = (side["card"] for side in game.sides)
    reveal = game.view(1)
    assert session._clip_card({**reveal, "scene_elapsed": 0}) is None
    assert session._clip_card({**reveal, "scene_elapsed": PIECES["first"][0]}) == left
    session.failed_clips[left] = game.turn
    assert session._clip_card({**reveal, "scene_elapsed": PIECES["first"][0]}) is None
    assert session._clip_card({**reveal, "scene_elapsed": PIECES["answer"][0]}) == right
    game.advance(2)
    assert session._clip_card(game.view(2)) == right
    session.failed_clips.clear()
    decide(game, 1, 1)
    assert session._clip_card({**game.view(3), "scene_elapsed": 0}) == left
    assert session._clip_card({**game.view(3), "scene_elapsed": BEAT + SLAM}) == right
    cue = session._clip_cue(right)
    game.advance(10)
    assert session._clip_card(game.view(10)) == right and session._clip_cue(right) == cue


def test_battle_audio_tries_the_other_fighter_then_returns_to_background_music():
    from concurrent.futures import Future
    from unittest.mock import Mock
    from _app_scripts.queue_round.whod_win import Session

    game, _ = make_game(cards=[replace(card, tracks=("missing",)) for card in deck()])
    to_vote(game)
    session = Session.__new__(Session)
    session.game, session.failed_clips, session.clips = game, {}, {}
    session.clip, session.reveal_key, session.clip_state = None, None, ""
    session.track_turn = session._track_key()
    session._background = Mock()
    for side in game.sides:
        missing = Future()
        missing.set_result(None)
        session.clips[side["card"]] = missing
    view = game.view(2)
    session._audio(2, view)
    assert session.last_card == game.sides[0]["card"]
    session._audio(2.1, view)
    assert session.last_card == game.sides[1]["card"]
    session._audio(2.2, view)
    assert session.last_card is None
    session._background.assert_called_with(True, 2.2)


def test_the_challenger_line_prefers_who_fought_longest_ago():
    game, _ = make_game(players=5)
    first_pair = None
    to_vote(game)
    first_pair = set(game.fighters())
    decide(game, 0, 0, 0)
    game.advance(5)
    assert game.picker not in first_pair


def test_round_limit_ends_the_game_at_the_round_scores():
    game, _ = make_game(players=3, rounds=1)
    for _ in range(2):
        to_vote(game)
        decide(game, 0)
        game.advance(9)
    assert game.phase == "recap"
    assert game.view(9)["last_turn"]
    game.advance(10)
    assert game.phase == "finished"


# ── time running out, and players coming and going ───────────────────────
def test_a_picker_who_runs_out_of_time_misses_the_matchup_but_a_champion_keeps():
    game, _ = make_game(players=4)
    first = game.picker
    game.advance(26)                        # the challenger lets the clock run out
    assert game.phase == "pick" and game.picker != first and first in game.fought and game.rounds == 0
    assert game.used_prompts == [game.prompt]       # the missed one is put back
    assert game.view(26)["skipped"] == f"Matchup skipped: {game.seats[first].name} didn’t pick a character."
    challenger = game.picker
    assert pick(game, 0, now=27)
    counter = game.picker
    assert game.phase == "counter" and game.view(27)["skipped"] == ""
    game.advance(50)                        # the counter-picker runs out of time too
    assert game.phase == "pick" and counter in game.fought and challenger not in game.fought
    assert game.view(50)["skipped"] == f"Matchup skipped: {game.seats[counter].name} didn’t pick a counter."
    to_vote(game, 51)                       # the other two fight
    decide(game, 1, 1, now=52)
    game.advance(53)                        # everyone's had a go: the round scores
    assert game.phase == "recap" and game.rounds == 1
    game.advance(54)
    assert pick(game, 0, now=55)
    assert game.phase == "counter" and game.keep    # the champion...
    game.advance(80)
    assert game.phase == "reveal" and game.sides[1]["kept"]     # ...keeps their character


def test_a_skip_that_leaves_everyone_having_had_a_go_ends_the_round():
    game, _ = make_game(players=3)
    to_vote(game)
    decide(game, 1, now=3)
    game.advance(4)                         # the third player challenges the champion...
    assert game.phase == "pick" and game.round_open
    game.advance(40)                        # ...and lets the clock run out
    assert game.phase == "recap" and game.rounds == 1 and game.view(40)["skipped"] == ""
    game, _ = make_game(players=3)
    for now in (30, 60, 90):                # nobody picks: nothing to score, so no round
        game.advance(now)
    assert game.phase == "pick" and game.rounds == 0 and game.fought == set() and game.history == []


def test_a_picker_who_leaves_is_replaced_with_a_new_hand():
    game, names = make_game(players=4)
    leaver = game.picker
    prompt = game.prompt
    game.synchronize_players({key: name for key, name in names.items() if key != leaver}, 2)
    assert game.phase == "pick" and game.picker not in (None, leaver)
    assert game.prompt == prompt and len(game.hand) == HAND and game.sides[0]["player"] == game.picker
    assert game.role_revision == 1


def test_a_champion_who_leaves_while_answering_empties_the_ring():
    game, names = make_game(players=4)
    to_vote(game)
    decide(game, 0, 0)
    champion = game.champion["player"]
    game.advance(5)
    pick(game, 0)
    assert game.picker == champion
    game.synchronize_players({key: name for key, name in names.items() if key != champion}, 7)
    assert game.phase == "counter" and game.champion is None
    assert game.picker != champion and game.keep is None and len(game.hand) == HAND


def test_too_few_players_wait_and_the_prompt_goes_back():
    game, names = make_game(players=3)
    challenger = game.picker
    pick(game, 0)
    game.synchronize_players({challenger: names[challenger]}, 2)    # the rest go: nobody's free to answer
    assert game.phase == "waiting" and game.used_prompts == []
    game.synchronize_players(names, 3)
    assert game.phase == "pick"


def test_a_vote_nobody_can_vote_in_ends_at_once():
    game, names = make_game(players=3)
    to_vote(game)
    voter = game.voters()[0]
    game.synchronize_players({key: name for key, name in names.items() if key != voter}, 2)
    assert game.deadline == 3
    game.tick(3)
    assert game.phase == "result" and game.outcome["points"] == [1, 1]


def test_a_joiner_votes_at_once_and_fights_this_round():
    game, names = make_game(players=3)
    to_vote(game)
    game.synchronize_players({**names, "new": "New"}, 2)
    assert "new" in game.voters() and vote(game, "new", 0)
    decide(game, 0)
    fought = []
    for step in range(3):           # the round goes on until the joiner has fought too
        game.advance(5 + step)
        assert game.phase == "pick"
        to_vote(game, now=6 + step)
        fought += game.fighters()
        decide(game, 0, now=7 + step)
        if "new" in fought:
            break
    assert "new" in fought
    game.advance(20)
    assert game.phase == "recap"


def test_ending_after_the_round_ends_after_this_matchup():
    game, _ = make_game(players=4)
    to_vote(game)
    game.request_end_after_round(2)
    decide(game, 0, 0)
    game.advance(5)
    assert game.phase == "finished" and game.rounds == 1


def test_finishing_mid_vote_counts_the_votes_in():
    game, _ = make_game(players=4)
    to_vote(game)
    vote(game, game.voters()[0], 1)
    game.finish(3)
    assert game.outcome["winner"] == 1 and game.phase == "finished"


# ── dealing ───────────────────────────────────────────────────────────────
def test_hands_spread_series_and_avoid_what_was_dealt():
    game, _ = make_game(players=4)
    seen = set(game.hand)
    pick(game, 0)
    assert not seen & set(game.hand)
    assert set(game.used_keys) == seen | set(game.hand)         # the playlist's history hears of both hands


def test_characters_dealt_lately_on_the_playlist_come_last():
    cards = deck()
    past = {card.id: 1 for card in cards if card.franchise in ("naruto", "bleach")}
    game, _ = make_game(players=4, cards=cards, past=past)
    assert all(game.cards[card].franchise not in ("naruto", "bleach") for card in game.hand)


def test_a_small_deck_still_deals_full_hands():
    game, _ = make_game(players=4, cards=deck({"naruto": 0, "bleach": 1}))
    assert len(game.hand) == HAND and len(set(game.hand)) == HAND


# ── prompts ───────────────────────────────────────────────────────────────
def test_prompts_spread_qualities_and_cores_and_never_repeat_in_a_game():
    game, _ = make_game(players=4)
    for _ in range(14):
        game._draw_prompt()
    used = game.used_prompts
    assert len({prompt.key for prompt in used}) == len(used)
    cores = [prompt.core for prompt in used if prompt.core]
    assert len(cores) == len(set(cores))
    for index in range(1, len(used)):
        window = used[max(0, index - 6):index]
        if len(PROMPTS) // 3 > 6:
            assert used[index].quality not in {prompt.quality for prompt in window}


def test_prompts_played_least_recently_anywhere_come_first():
    played = [prompt.key for prompt in PROMPTS[:24]]
    ages = {key: len(played) - index for index, key in enumerate(played)}
    for seed in range(8):
        game, _ = make_game(players=4, seed=seed, ages=ages)
        assert game.prompt not in PROMPTS[12:24]            # the latest played rest


def test_the_prompt_list_reads():
    prompts = load_prompts()
    assert len(prompts) > 200
    assert all(prompt.text.startswith("Who'd ") and prompt.text.endswith("?") for prompt in prompts)
    assert len({prompt.key for prompt in prompts}) == len(prompts)
    assert prompt_rest("Who'd make the best babysitter?") == "make the best babysitter?"
    assert prompt_key("  Who'd  WIN? ") == "who'd win?"


def test_the_program_wide_prompt_history_round_trips(tmp_path):
    path = str(tmp_path / "history.json")
    assert load_prompt_ages(path) == {}
    save_played_prompts(["a", "b"], path)
    save_played_prompts(["c", "a"], path)
    assert json.load(open(path, encoding="utf-8"))["played"] == ["b", "c", "a"]
    assert load_prompt_ages(path) == {"b": 3, "c": 2, "a": 1}
