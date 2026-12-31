"""The lobby's how to play in pictures (party_lobby): the shared layout through Not This Year's stage, then every game
that has pictures."""

import json
import random

import pytest

from _app_scripts.queue_round import party_lobby
from _app_scripts.queue_round.party_game import START_SECONDS, end_text
from test_not_this_year_game import make_game, make_stage


def test_place_tiles_group_equal_places_and_shorten_a_long_list():
    assert party_lobby.ladder(6, 8) == [("1st", 8), ("2nd", 6), ("3rd", 5), ("4th", 3), ("5th", 2)]
    assert party_lobby.ladder(3, 8) == [("1st", 8), ("2nd", 4)]
    assert party_lobby.ladder(16, 8) == [("1st", 8), ("2nd–3rd", 7), ("4th–5th", 6), ("…", None), ("14th–15th", 1)]
    assert party_lobby.ladder(4, 0) == []


def test_only_an_end_that_means_something_gets_a_box():
    def view(rounds, target):
        return {"ends": {"rounds": rounds, "target": target, "text": end_text(rounds, target, "deck")}}

    assert party_lobby.game_end(view(0, 0)) is None         # "Plays on until the host ends it" goes without saying
    assert party_lobby.game_end(view(3, 0)) == "Ends after **3 decks**."
    assert party_lobby.game_end(view(0, 30)) == "First to **30 points** wins."


def test_the_samples_are_the_screens_alone_and_picked_once():
    game, names = make_game(players=4, start=False)
    view = game.view(0)
    samples = view["rules_samples"]
    run = [card["year"] for card in samples["run"]]
    assert samples["hidden"] and run == [run[0], run[0] + 1]
    assert samples["hidden"]["year"] not in run
    assert all(game.ages[card["id"]] == 0 for card in samples["run"])    # their years show: decks prefer others
    assert game.view(5)["rules_samples"] == samples
    assert game.view(0, next(iter(names)))["rules_samples"] is None     # the player page has no use for them


def spy(monkeypatch):
    drawn = []
    original = party_lobby.draw

    def draw(stage, canvas, view, area, rules):
        drawn.append(rules)
        original(stage, canvas, view, area, rules)
    monkeypatch.setattr(party_lobby, "draw", draw)
    return drawn


@pytest.mark.parametrize("size", [(1920, 1080), (1280, 720), (2560, 1440), (1440, 1080), (640, 360)])
@pytest.mark.parametrize("players", [0, 2, 6, 16])
def test_the_lobby_draws_in_pictures_at_any_size_and_room(monkeypatch, size, players):
    stage, frames, _labels = make_stage(monkeypatch, size)
    stage.join_url = "party.example.net"
    drawn = spy(monkeypatch)
    game, _ = make_game(players=players, start=False, rounds=3 if players == 6 else 0)
    stage.render(game.view(0), 0, game.revision)
    assert frames and len(drawn) == 1
    rules = drawn[0]
    assert len(rules.steps) == 3 and rules.scoring[0][0] == "places"
    assert rules.ending == ("Ends after **3 decks**." if players == 6 else None)


def test_show_the_years_changes_the_first_step(monkeypatch):
    stage, _frames, _labels = make_stage(monkeypatch)
    drawn = spy(monkeypatch)
    for open_years in (False, True):
        game, _ = make_game(players=4, start=False, open_years=open_years)
        stage.paint_key = None      # (a new game at the same revision: paint it anyway)
        stage.render(game.view(0), 0, game.revision)
    hidden, shown = (rules.steps[0][0] for rules in drawn)
    assert "hidden" in hidden and "shows" in shown


def test_a_lobby_without_pictures_keeps_the_text_layout(monkeypatch):
    stage, frames, _labels = make_stage(monkeypatch)
    drawn = spy(monkeypatch)
    game, _ = make_game(players=4, start=False)
    view = game.view(0)
    view["rules_samples"] = None
    stage.render(view, 0, game.revision)
    assert frames and not drawn and stage.RULES


def test_the_players_box_says_how_many_more_are_needed_and_lists_teams(monkeypatch):
    stage, frames, _labels = make_stage(monkeypatch)
    stage.join_url = "party.example.net"
    game, _ = make_game(players=2, start=False)
    view = game.view(0)
    stage.render(view, 0, game.revision)        # (sizes the stage)
    rules = stage.lobby_rules(view)
    assert party_lobby._Lobby(stage, view, rules).need == "Need 1 more to start"
    stage.join_url = ""         # (no join address in the footer: the footer says it)
    assert party_lobby._Lobby(stage, view, rules).need == ""
    game, _ = make_game(players=6, start=False)
    view = game.view(0)
    view["teams"] = [{"name": "Red", "score": 0, "round_points": 0, "players": ["Player 0", "Player 1", "Player 2"]},
                     {"name": "Blue", "score": 0, "round_points": 0, "players": ["Player 3", "Player 4"]},
                     {"name": "", "score": 0, "round_points": 0, "players": ["Player 5"]},
                     {"name": "Gold", "score": 0, "round_points": 0, "players": []}]
    lobby = party_lobby._Lobby(stage, view, stage.lobby_rules(view))
    assert [team["name"] for team in lobby.teams] == ["Red", "Blue", ""]      # empty teams left out
    stage.render(view, 0, game.revision + 1)
    assert frames


# ── every game with pictures ─────────────────────────────────────────────
def lobby_game(name, players):
    """A game of name in its lobby with players seated, and its stage class."""
    if name == "not_this_year":
        from _app_scripts.queue_round.not_this_year_stage import Stage
        return make_game(players=players, start=False)[0], Stage
    if name == "bingo":
        from _app_scripts.queue_round.bingo_stage import Stage
        from test_bingo_game import make_game as make
        return make(players=players, start=False)[0], Stage
    if name == "overlap":
        from _app_scripts.queue_round.overlap_stage import Stage
        from test_overlap_game import make_game as make
        return make(players=players, start=False)[0], Stage
    if name == "storyteller":
        from _app_scripts.queue_round.storyteller_stage import Stage
        from test_storyteller_game import make_game as make
        return make(players=max(players, 3), start=False)[0], Stage
    if name == "key_frame":
        from _app_scripts.queue_round.key_frame_stage import Stage
        from test_key_frame_game import make_game as make
        return make(players=players, start=False)[0], Stage
    if name == "doodle_chain":
        from _app_scripts.queue_round.doodle_chain_stage import Stage
        from test_doodle_chain_game import make_game as make
        return make(players=players, start=False)[0], Stage
    if name == "casting":
        from _app_scripts.queue_round.casting_stage import Stage
        from test_casting_game import make_game as make
        return make(players=players, start=False)[0], Stage
    if name == "bidding_war":
        from _app_scripts.queue_round.bidding_war_stage import Stage
        from test_bidding_war_game import make_game as make
        return make(players=players, start=False)[0], Stage
    if name == "fake_title":
        from _app_scripts.queue_round.fake_title_stage import Stage
        from test_fake_title_game import make_game as make
        return make(players=players, start=False)[0], Stage
    if name == "fan_art":
        from _app_scripts.queue_round.fan_art_stage import Stage
        from test_fan_art_game import make_game as make
        return make(players=players, start=False, tiers={"bleach": 1, "frieren": 2})[0], Stage
    if name == "getting_warmer":
        from _app_scripts.queue_round.getting_warmer_stage import Stage
        from test_getting_warmer_game import make_game as make
        return make(players=players, start=False)[0], Stage
    if name == "higher_lower":
        from _app_scripts.queue_round.higher_lower_stage import Stage
        from test_higher_lower_game import make_game as make
        return make(players=players, start=False)[0], Stage
    if name == "hot_takes":
        from _app_scripts.queue_round.hot_takes_stage import Stage
        from test_hot_takes_game import make_game as make
        return make(players=players, start=False)[0], Stage
    if name == "imposter":
        from dataclasses import replace
        from _app_scripts.queue_round.imposter_game import Game, Settings
        from _app_scripts.queue_round.imposter_stage import Stage
        from test_imposter_game import make_deck
        cards, themes = make_deck()
        words = ("Pirates", "Robots", "Magic", "Ghosts", "Baseball", "Cooking")
        cards = [replace(card, clues=(words[index % 6], words[(index + 1) % 6], words[(index + 2) % 6]))
                 for index, card in enumerate(cards)]
        game = Game(cards, themes, Settings(), rng=random.Random(7))
        game.synchronize_players({f"seat{index}": f"Player {index}" for index in range(players)}, 0)
        return game, Stage
    if name == "majority":
        from _app_scripts.queue_round.majority_game import Game, Settings
        from _app_scripts.queue_round.majority_stage import Stage
        from test_majority_game import Catalog, make_pool
        pool = make_pool()
        pool.examples = {pool.prompts[0].key: [{"id": f"mal:{index}", "title": f"Anime {index}",
                                                "cover": f"https://example.com/{index}.png"} for index in range(4)]}
        game = Game(pool, Settings(), Catalog(), rng=random.Random(5))
        game.synchronize_players({f"seat{index}": f"Player {index}" for index in range(players)}, 0)
        return game, Stage
    if name == "plot_points":
        from dataclasses import replace
        from _app_scripts.queue_round.plot_points_game import Game, Settings
        from _app_scripts.queue_round.plot_points_stage import Stage
        from test_plot_points_game import ANIME, WORDS, card
        tags = ("Funerals", "Ghost", "Magic", "Comedy")         # "Funerals" fits "Funeral"; "Magic" is no word
        game = Game([replace(card(anime), tags=tags) for anime in ANIME], Settings(), words=WORDS,
                    rng=random.Random(3))
        game.synchronize_players({f"seat{index}": f"Player {index}" for index in range(players)}, 0)
        return game, Stage
    if name == "ranking":
        from _app_scripts.queue_round.ranking_stage import Stage
        from test_ranking_game import make_game as make
        return make(players=players, start=False)[0], Stage
    if name == "witness":
        from _app_scripts.queue_round.witness_stage import Stage
        from test_witness_game import make_game as make
        return make(players=max(players, 2), start=False)[0], Stage
    if name == "timeline":
        from _app_scripts.queue_round.timeline_stage import Stage
        from test_timeline_game import make_game as make
        return make(players=players, start=False)[0], Stage
    if name == "safe_bet":
        from _app_scripts.queue_round.safe_bet_stage import Stage
        from test_safe_bet_game import make_game as make
        return make(players=players, start=False)[0], Stage
    from _app_scripts.queue_round.abridged_game import Game, Settings
    from _app_scripts.queue_round.abridged_stage import Stage
    from test_abridged_game import Catalog, card
    game = Game([card(index) for index in range(60)], Settings(), Catalog(), rng=random.Random(5))
    game.synchronize_players({f"seat{index}": f"Player {index}" for index in range(players)}, 0)
    return game, Stage


def any_stage(monkeypatch, cls, size):
    from types import SimpleNamespace
    from PIL import Image
    from _app_scripts.playback import osd_text
    from _app_scripts.queue_round import party_stage
    from mpv_fake import Player as FakeMpv

    monkeypatch.setattr(osd_text, "set_countdown", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(osd_text, "set_floating_text", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(osd_text, "osd_command", lambda *_args: None)
    monkeypatch.setattr(party_stage, "_fetch_cover", lambda _url: party_stage.Art(Image.new("RGBA", (70, 100), "red")))
    frames = []
    stage = cls(SimpleNamespace(_p=FakeMpv(frames), get_osd_size=lambda: size))
    stage.join_url = "party.example.net"
    return stage, frames


STEPS = {"not_this_year": 3, "bingo": 3, "overlap": 4, "storyteller": 4, "casting": 3, "abridged": 3,
         "bidding_war": 3, "doodle_chain": 3, "fake_title": 3, "fan_art": 3, "getting_warmer": 3,
         "higher_lower": 3, "hot_takes": 3, "imposter": 3, "key_frame": 3, "majority": 3, "plot_points": 3, "ranking": 3,
         "safe_bet": 3, "timeline": 2, "witness": 3}


@pytest.mark.parametrize("name", list(STEPS))
@pytest.mark.parametrize("size", [(1920, 1080), (1280, 720)])
def test_each_games_lobby_draws_in_pictures(monkeypatch, name, size):
    stage, frames = any_stage(monkeypatch, lobby_game(name, 0)[1], size)
    drawn = spy(monkeypatch)
    for players in (0, 4, 12):
        game, _cls = lobby_game(name, players)
        view = game.view(0)
        assert view["rules_samples"]
        assert all(card["cover"] for card in stage._cover_cards(view))      # the pictures' covers load ahead
        stage.paint_key = None
        stage.render(view, 0, game.revision)
    assert len(frames) == 3 and len(drawn) == 3
    assert all(len(rules.steps) == STEPS[name] and rules.goal and rules.scoring for rules in drawn)


@pytest.mark.parametrize("name", list(STEPS))
def test_each_games_samples_are_the_screens_alone_and_stay_put(name):
    game, _cls = lobby_game(name, 4)
    samples = game.view(0)["rules_samples"]
    assert samples and game.view(3)["rules_samples"] == samples
    key = next(iter(game.seats))
    assert game.view(0, key)["rules_samples"] is None


def test_a_team_game_says_only_the_clue_givers_team_guesses(monkeypatch):
    stage, _frames = any_stage(monkeypatch, lobby_game("abridged", 0)[1], (1920, 1080))
    game, _cls = lobby_game("abridged", 6)
    stage.render(game.view(0), 0, game.revision)
    assert "Everyone else **guesses**" in stage.lobby_rules(game.view(0)).steps[1][0]
    keys = list(game.seats)
    game.set_teams({key: ("Red" if index < 3 else "Blue") for index, key in enumerate(keys)}, ["Red", "Blue"], True)
    view = game.view(0)
    assert "**Your team guesses**" in stage.lobby_rules(view).steps[1][0]
    lobby = party_lobby._Lobby(stage, view, stage.lobby_rules(view))
    assert [team["name"] for team in lobby.teams] == ["Red", "Blue"]


def test_overlaps_sample_rules_are_avoided_and_follow_the_rings_setting():
    game, _cls = lobby_game("overlap", 3)
    samples = game.view(0)["rules_samples"]
    assert len(samples["rings"]) == 3 and set(samples["rules"]) <= game.last_rules
    up = samples["up"]
    assert bin(up["area"]).count("1") == 2      # inside two rings
    game.change_settings(0, rings=2)
    assert len(game.view(0)["rules_samples"]["rings"]) == 2


def test_bingos_sample_fits_its_square_and_no_other():
    game, _cls = lobby_game("bingo", 3)
    samples = game.view(0)["rules_samples"]
    card = game.cards[samples["call"]["id"]]
    texts = {game.catalog.squares[key].text: key for key in game.catalog.squares}
    fits = [index for index, text in enumerate(samples["squares"]) if texts[text] in card.squares]
    assert fits == [samples["pick"]] and len(samples["squares"]) == 9


# ── the player page ──────────────────────────────────────────────────────
def test_bidding_wars_sample_lot_has_the_easy_goal_and_lacks_the_hard_one():
    from _app_scripts.queue_round.bidding_war_goals import LABELS, is_easy
    game, _cls = lobby_game("bidding_war", 3)
    samples = game.view(0)["rules_samples"]
    lot = game.cards[samples["lot"]["id"]]
    easy, hard = ({LABELS[goal]: goal for goal in LABELS}[label] for label in samples["goals"])
    assert is_easy(easy) and easy in lot.goals
    assert not is_easy(hard) and hard not in lot.goals
    assert 3 <= samples["price"] <= 7


def test_fake_titles_sample_cover_is_censored_and_never_comes_up():
    game, _cls = lobby_game("fake_title", 3)
    assert game.sample_card is None
    samples = game.view(0)["rules_samples"]
    card = game.sample_card
    assert samples["card"]["cover"] == game.cover_key(card) and samples["card"]["title"] == ""
    assert samples["title"] == game.cards[card].title and card not in samples["fakes"]
    assert card not in game.deck and card != game.upcoming
    assert card in game.coming()        # the session censors it while the lobby's up
    dealt = []
    game.advance(0)
    game.advance(0)
    while game.deck:
        dealt.append(game.card)
        game.skip(1)
    assert card not in dealt + [game.card, game.upcoming] and card not in game.coming()


def test_fake_titles_sample_cover_is_one_the_last_games_already_showed():
    import random
    from _app_scripts.queue_round.fake_title_game import Game, Settings
    from test_fake_title_game import CARDS, DECOYS
    seen = [card.id for card in CARDS[:2]]
    for _ in range(10):
        game = Game(CARDS, DECOYS, Settings(), rng=random.Random(), past={key: age for age, key in enumerate(seen, 1)})
        game.synchronize_players({"a": "Ann", "b": "Ben", "c": "Cy"}, 0)
        game.view(0)
        assert game.sample_card in seen and game.sample_card not in game.deck


def test_fan_arts_sample_offers_one_anime_of_each_group():
    game, _cls = lobby_game("fan_art", 3)
    samples = game.view(0)["rules_samples"]
    by_title = {card.title: card for card in game.cards.values()}
    assert [by_title[title].tier for title in samples["offers"]] == [0, 1, 2]
    assert samples["wrong"] not in samples["offers"] and 0 <= samples["picked"] < 3


def test_getting_warmers_sample_clues_are_the_answers_strongest_tag_and_a_comparison_with_the_guess():
    from _app_scripts.queue_round.getting_warmer_tags import sentence_parts
    game, _cls = lobby_game("getting_warmer", 3)
    samples = game.view(0)["rules_samples"]
    assert [offer["difficulty"] for offer in samples["offers"]] == ["Easy", "Medium", "Hard"]
    answer = game.cards[samples["answer"]["id"]]
    assert samples["answer"]["id"] == samples["offers"][0]["id"]
    tag = max(answer.tags, key=lambda pair: pair[1])[0]
    assert (samples["tag"]["text"], samples["tag"]["title"], samples["tag"]["after"]) == sentence_parts(tag)
    assert samples["compare"]["title"] == samples["guess"]["title"]
    assert samples["guess"]["id"] not in {offer["id"] for offer in samples["offers"]}


def test_higher_or_lowers_sample_follows_the_measures_in_play():
    game, _cls = lobby_game("higher_lower", 3)
    samples = game.view(0)["rules_samples"]
    anchor, challenger = samples["anchor"], samples["challenger"]
    assert samples["measure"] == "score" and anchor["id"] != challenger["id"]
    assert samples["answer"] == ("higher" if challenger["value"] > anchor["value"] else "lower")
    game.change_settings(0, score=False)
    samples = game.view(0)["rules_samples"]
    assert samples["measure"] == "members" and samples["anchor"]["id"] == anchor["id"]
    assert samples["anchor"]["value"] == game.cards[anchor["id"]].members


def test_hot_takes_sample_prompt_is_of_a_type_in_play():
    from _app_scripts.queue_round.hot_takes_game import PROMPTS
    game, _cls = lobby_game("hot_takes", 3)
    samples = game.view(0)["rules_samples"]
    assert samples["anime"] in samples["text"] and len(samples["answers"]) == 2
    keep = next(prompt.key for prompt in PROMPTS if prompt.key != samples["type"])
    game.change_settings(0, **{prompt.key: prompt.key == keep for prompt in PROMPTS})
    samples = game.view(0)["rules_samples"]
    assert samples["type"] == keep
    assert all(answer["stars"] for answer in samples["answers"]) == samples["rated"]


def test_imposters_sample_clues_are_the_secrets_own_and_the_bluff_anothers():
    game, _cls = lobby_game("imposter", 3)
    samples = game.view(0)["rules_samples"]
    grid = [game.cards[card["id"]] for card in samples["grid"]]
    secret = game.cards[samples["secret"]]
    assert len(grid) == 5 and secret in grid and len({card.series for card in grid}) == 5
    assert set(samples["clues"][:2]) <= set(secret.clues) and samples["clues"][2] not in secret.clues


def test_majoritys_sample_answers_fit_the_prompt_picked():
    game, _cls = lobby_game("majority", 3)
    samples = game.view(0)["rules_samples"]
    assert samples["offers"][samples["picked"]] == samples["prompt"] == game.pool.prompts[0].text
    assert len({text for text in samples["offers"]}) == 3
    fitting = game.pool.examples[game.pool.prompts[0].key][:3]
    assert sorted(card["id"] for card in samples["answers"]) == sorted(card["id"] for card in fitting)


def test_majoritys_examples_are_the_first_anime_that_fit_each_prompt():
    from _app_scripts.queue_round.majority_prompts import EXAMPLES, Prompt, fit_examples
    vampire, robot, mine = (Prompt("An anime with a vampire", "A", ((("tag", "vampire"),),)),
                            Prompt("An anime with a robot", "A", ((("tag", "robot"),),)), Prompt("Your own", "B"))
    anime = [(({("tag", "vampire")}, 12), {"id": f"mal:{index}"}) for index in range(EXAMPLES + 2)]
    anime.insert(1, (({("tag", "robot")}, 12), {"id": "mal:robot"}))
    found = fit_examples([vampire, robot, mine], anime)
    assert [card["id"] for card in found[vampire.key]] == [f"mal:{index}" for index in range(EXAMPLES)]
    assert robot.key not in found and mine.key not in found     # too few fit; a hand-written prompt fits nothing


def test_imposters_clue_words_are_its_one_word_tags_and_genres():
    from _app_scripts.queue_round.imposter import _clue_words
    words = _clue_words({"vampire": "Vampire", "found family": "Found Family", "isekai": "Isekai"},
                        {"genres": ["Action", "Sci-Fi", "Action"]})
    assert words == ("Vampire", "Isekai", "Action")


def test_majority_without_examples_keeps_the_text_layout(monkeypatch):
    from _app_scripts.queue_round.majority_stage import Stage
    from test_majority_game import make_game as make
    game = make(players=3, start=False)[0]
    stage, _frames = any_stage(monkeypatch, Stage, (1920, 1080))
    assert game.view(0)["rules_samples"] == {} and stage.lobby_rules(game.view(0)) is None


def test_plot_points_sample_pair_is_the_anime_tags_and_no_word_in_its_titles():
    game, _cls = lobby_game("plot_points", 3)
    samples = game.view(0)["rules_samples"]
    board, pair = samples["board"], samples["pair"]
    assert len(board) == 9 == len(set(board)) and sorted({board[place] for place in pair}) == ["Funeral", "Ghost"]
    assert samples["offers"][0] == samples["anime"]["title"] and len(samples["offers"]) == 3
    titles = game.titles[samples["anime"]["id"]]
    assert not any(titles.gives_away(game.words[word]) for word in board)


def test_plot_points_with_no_anime_tagged_keeps_the_text_layout(monkeypatch):
    from _app_scripts.queue_round.plot_points_stage import Stage
    from test_plot_points_game import make_game as make
    game = make(players=3, start=False)[0]
    stage, _frames = any_stage(monkeypatch, Stage, (1920, 1080))
    assert game.view(0)["rules_samples"] == {} and stage.lobby_rules(game.view(0)) is None


def test_rankings_sample_board_is_four_well_known_anime():
    game, _cls = lobby_game("ranking", 3)
    samples = game.view(0)["rules_samples"]
    assert len({card["id"] for card in samples["board"]}) == 4 and 0 <= samples["second"] < 4
    assert all(game.cards[card["id"]].tier == 0 for card in samples["board"]) and samples["prompt"] in game.groups_of


def test_safe_bets_sample_answers_fit_the_category_picked_and_the_wrong_one_doesnt():
    from test_safe_bet_game import ANIME
    game, _cls = lobby_game("safe_bet", 3)
    samples = game.view(0)["rules_samples"]
    offers = {category.text: category for category in game.pool.categories}
    category = offers[samples["offers"][samples["picked"]]]
    assert len(samples["offers"]) == 3 == len({offers[text].kind for text in samples["offers"]})
    anime = {item.id: item for item in ANIME.values()}
    assert len(samples["answers"]) >= 2 and all(game.pool.fits(category, anime[card["id"]])
                                                for card in samples["answers"])
    assert game.pool.fits(category, anime[samples["mistake"]["id"]]) is False
    assert game.pool.offered == set()           # (picking them offered nothing)


def test_timelines_sample_anime_fits_between_two_years_and_none_is_dealt():
    game, _cls = lobby_game("timeline", 3)
    dealt = game.upcoming
    samples = game.view(0)["rules_samples"]
    years = [card["year"] for card in samples["timeline"]]
    correct = samples["correct"]
    assert len(years) == 3 and years == sorted(set(years)) and correct in (1, 2)
    assert years[correct - 1] < samples["card"]["year"] < years[correct]
    shown = {card["id"] for card in samples["timeline"]} | {samples["card"]["id"]}
    assert not shown & {card for pile in game.tiers.values() for card in pile}
    assert dealt not in shown and not shown & set(game.timeline)


def test_witnesss_sample_lineup_is_one_character_an_anime_with_the_target_kept():
    game, _cls = lobby_game("witness", 3)
    samples = game.view(0)["rules_samples"]
    groups = [game.cards[portrait["id"]].group for portrait in samples["lineup"]]
    assert len(groups) == 6 == len(set(groups))
    assert samples["target"] in samples["kept"] and len(set(samples["kept"])) == 3
    assert samples["question"] in {text for _theme, text in game.questions.values()}
    assert samples["answer"] in ("yes", "no")


def wait_for_covers(stage, view):
    import time

    for _ in range(200):
        if stage.covers_loaded(view) is not None:
            return
        time.sleep(.01)
    raise AssertionError("the covers never loaded")


def test_the_page_gets_the_screens_goal_captions_scoring_and_end(monkeypatch):
    stage, _frames, _labels = make_stage(monkeypatch)
    game, _ = make_game(players=6, start=False, rounds=3)
    view = game.view(0)
    rules = stage.lobby_rules(view)
    doc = party_lobby.page_rules(view, rules)
    assert doc["goal"] == rules.goal and doc["steps"] == [caption for caption, _picture in rules.steps]
    text, top = rules.scoring[0][1:]
    assert doc["scoring"] == [{"text": text, "places": [list(tile) for tile in party_lobby.ladder(6, top)], "top": top}]
    assert doc["min_players"] == view["min_players"]       # (browsing the games remakes the tiles for the room)
    assert doc["ending"] == "Ends after **3 decks**."
    assert json.loads(json.dumps(doc)) == doc       # (it goes to the page as it is)
    rules = party_lobby.Rules("Goal", (("Step", None),), scoring=(("pts", 3, "**Find it**"), ("text", "Ties share")))
    room = {"seats": [], "min_players": 3}
    assert party_lobby.page_rules(room, rules)["scoring"] == [{"pts": 3, "text": "**Find it**"}, {"text": "Ties share"}]
    rules = party_lobby.Rules("Goal", (("Step", None),), scoring=(("pts", party_lobby.quarters(2), "**The artist**"),))
    assert party_lobby.page_rules(room, rules)["scoring"] == [{"pts": "2–8", "text": "**The artist**"}]
    assert [party_lobby.pts_text(points) for points in (1, 3, party_lobby.quarters(1))] == ["+1 PT", "+3 PTS", "+1–4 PTS"]
    assert party_lobby.quarters(0) == 0


def test_the_page_pictures_come_in_one_image_in_the_pages_colours(monkeypatch):
    from io import BytesIO
    from PIL import Image
    from _app_scripts.queue_round import party_stage

    stage, _frames, _labels = make_stage(monkeypatch)
    game, _ = make_game(players=4, start=False)
    view = game.view(0)
    stage.render(view, 0, game.revision)
    wait_for_covers(stage, view)
    screen = stage.modifier, stage.border, stage.hitboxes, party_stage._panel_colors(), party_stage._mid_ink()
    data = party_lobby.page_pictures(stage, stage.lobby_rules(view))
    image = Image.open(BytesIO(data))
    width, height = (size * party_lobby.PAGE_ZOOM for size in party_lobby.PAGE_BOX)
    assert image.format == "WEBP" and image.size == (width, height * 3)       # the three steps, one under the other
    assert (stage.modifier, stage.border, stage.hitboxes, party_stage._panel_colors(), party_stage._mid_ink()) == screen

    def near(color, target):
        return all(abs(a - b) <= 8 for a, b in zip(color, target))
    image = image.convert("RGB")
    assert near(image.getpixel((3, 3)), party_lobby.PAGE_CARD)      # the page's step card
    light = sum(count for count, color in image.crop((0, height, width, 2 * height)).getcolors(1 << 20)
                if near(color, party_lobby.PAGE_INVERSE[0]))
    assert light > width * height // 20         # the second step's buttons: the page's light chips


def test_page_colours_are_opaque_and_leave_out_the_settings_middle_colour(monkeypatch):
    from types import SimpleNamespace
    from _app_scripts.queue_round import party_stage

    monkeypatch.setattr(party_stage.state, "colors", SimpleNamespace(
        OVERLAY_BACKGROUND_COLOR="#000000", OVERLAY_TEXT_COLOR="#ffffff", INVERSE_OVERLAY_BACKGROUND_COLOR="#ffffff",
        INVERSE_OVERLAY_TEXT_COLOR="#000000", MIDDLE_OVERLAY_BACKGROUND_COLOR="#ff0000"))
    assert party_stage._mid_ink() == (255, 0, 0, 255)
    with party_stage.page_colors((36, 36, 36), (255, 255, 255), (221, 221, 221), (17, 17, 17)):
        assert party_stage._panel_colors() == ((36, 36, 36, 255), (255, 255, 255, 255))
        assert party_stage._panel_colors(inverse=True) == ((221, 221, 221, 255), (17, 17, 17, 255))
        assert party_stage._mid_ink() == (167, 167, 167, 255)       # between the page's card and text
    assert party_stage._panel_colors()[0] == (0, 0, 0, party_stage.PANEL_ALPHA)


def rules_session(game, stage):
    from types import SimpleNamespace
    from _app_scripts.queue_round.party_session import PartySession

    session = SimpleNamespace(game=game, stage=stage, mode=SimpleNamespace(key="not_this_year"), web_colors={},
                              rules_doc=None, rules_pictures=None, rules_sent={}, sent_to={})
    session._player_view = lambda now, key, host=False: PartySession._player_view(session, now, key, host)
    session.update = lambda view: PartySession._update_rules(session, view)
    session.send = lambda now, connections, changed: PartySession._send_views(session, now, connections, changed)
    return session


def test_the_session_makes_the_page_rules_and_draws_their_pictures_once_the_covers_are_in(monkeypatch):
    from _app_scripts.file.web_server import web_server

    stage, _frames, _labels = make_stage(monkeypatch)
    images = {}
    monkeypatch.setattr(web_server, "set_party_image", images.__setitem__)
    game, names = make_game(players=4, start=False)
    session = rules_session(game, stage)
    view = game.view(0)
    session.update(view)        # the screen hasn't asked for the covers yet: the words alone
    words = session.rules_doc
    assert words["image"] is None and words["steps"] and not images
    stage.render(view, 0, game.revision)
    wait_for_covers(stage, view)
    session.update(view)
    doc = session.rules_doc
    (token,) = images
    assert doc["image"] == f"/party_image/{token}" and token.startswith("rules-") and doc["key"] != words["key"]
    session.update(view)
    assert len(images) == 1 and session.rules_doc is doc        # drawn once
    game.synchronize_players({**names, "seat8": "Late", "seat9": "Later"}, 1)
    view = game.view(1)
    session.update(view)        # more players: other place tiles, the same pictures
    assert len(images) == 1 and session.rules_doc["image"] == doc["image"]
    assert session.rules_doc["key"] != doc["key"] and session.rules_doc["scoring"] != doc["scoring"]
    doc = session.rules_doc
    game.advance(1)             # the host starts: the doc stays for the Rules button
    game.advance(1 + START_SECONDS)
    session.update(game.view(2 + START_SECONDS))
    assert game.phase != "lobby" and session.rules_doc is doc


def test_each_page_gets_the_rules_once_and_every_view_after_names_them(monkeypatch):
    from _app_scripts.file.web_server import web_server

    stage, _frames, _labels = make_stage(monkeypatch)
    sent = []
    monkeypatch.setattr(web_server, "push_party", lambda view, sid=None: sent.append((sid, view)))
    monkeypatch.setattr(web_server, "is_host", lambda _sid: False)
    game, _ = make_game(players=3, start=False)
    session = rules_session(game, stage)
    connections = {"a": ("seat0", "Player 0"), "b": ("seat1", "Player 1")}

    def send(changed=False):
        sent.clear()
        session.send(0, connections, changed)
        return {sid: (view.get("rules_key"), view.get("rules", {}).get("key")) for sid, view in sent}

    assert send() == {"a": (None, None), "b": (None, None)}     # new pages; no rules yet
    session.rules_doc = {"key": "k1", "goal": "Goal", "steps": ["Step"], "scoring": [], "ending": None, "image": None}
    assert send() == {"a": ("k1", "k1"), "b": ("k1", "k1")}
    assert send() == {}
    assert send(changed=True) == {"a": ("k1", None), "b": ("k1", None)}
    connections["c"] = ("seat2", "Player 2")
    assert send() == {"c": ("k1", "k1")}
    del connections["b"]
    assert send() == {} and set(session.rules_sent) == {"a", "c"}
    session.rules_doc = {**session.rules_doc, "key": "k2"}
    assert send() == {"a": ("k2", "k2"), "c": ("k2", "k2")}


# ── Storyteller's sample clue ────────────────────────────────────────────
def test_storytellers_sample_clue_is_a_tag_of_more_than_one_word():
    from _app_scripts.queue_round.storyteller_game import Card, sample_clue

    def card(*tags):
        return Card("1", "Anime", "https://example.com/cover.png", 0, 0, tags=tags)
    assert sample_clue(card("Time Travel")) == "Time travel"
    assert sample_clue(card("Isekai", "Coming of Age")) == "Coming of age"       # one word won't do: a clue can be more
    assert sample_clue(card("Female Protagonist", "Primarily Adult Cast", "Found Family")) == "Found family"
    assert sample_clue(card("Love Triangle", "Super Power")) == "Love triangle"      # the best-ranked first
    assert sample_clue(card("Full CGI")) is None and sample_clue(card("Isekai")) is None
    assert sample_clue(card("Gender Bending Across Universes")) is None              # too long for the picture
    assert sample_clue(card("Real Robot", "AI Uprising")) == "Real robot"
    assert sample_clue(card("Rural AI")) == "Rural AI"                                # an acronym keeps its capitals


def test_storytellers_pick_is_the_anime_its_clue_comes_from():
    from _app_scripts.queue_round.storyteller_game import SAMPLE_CLUE, SAMPLE_PICK, SAMPLES, Card, Game, Settings

    cards = [Card(str(i), f"Anime {i}", "https://example.com/cover.png", 0, 0) for i in range(20)]
    cards[13] = Card("13", "Anime 13", "https://example.com/cover.png", 0, 0, tags=("Isekai", "Time Travel"))
    for _ in range(5):
        game = Game(cards, Settings(), rng=random.Random(3))
        samples = game.rules_samples()
        assert len(samples["cards"]) == SAMPLES and samples["cards"][SAMPLE_PICK]["id"] == "13"
        assert samples["clue"] == "Time travel"
    game = Game(cards[:13], Settings(), rng=random.Random(3))       # no anime with a tag that makes a clue
    assert game.rules_samples()["clue"] == SAMPLE_CLUE and len(game.rules_samples()["cards"]) == SAMPLES


def test_storytellers_deck_keeps_each_anime_s_strong_tags_best_first():
    from _app_scripts.queue_round.storyteller import _strong_tags

    entry = {"tags": [{"name": "Found Family", "rank": 70}, {"name": "Time Travel", "rank": 91},
                      {"name": "Twist", "rank": 95, "spoiler": True}, {"name": "Rain", "rank": 40}, "junk", {"rank": 80}]}
    assert _strong_tags(entry) == ("Time Travel", "Found Family")
    assert _strong_tags(None) == ()
