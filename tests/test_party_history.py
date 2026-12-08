import random
from types import SimpleNamespace

from core.game_state import state
from _app_scripts.queue_round import party_history
from _app_scripts.queue_round.party_session import PartySession
from _app_scripts.queue_round.higher_lower_game import Card as HLCard, Game as HLGame, Settings as HLSettings
from _app_scripts.queue_round.imposter_game import Card as ImpCard, Game as ImpGame, Settings as ImpSettings, Theme
from _app_scripts.queue_round.timeline_game import Card as TLCard, Game as TLGame, Settings as TLSettings


def test_the_history_keeps_the_latest_last_and_ages_count_from_it():
    playlist = {}
    party_history.remember(playlist, "timeline", ["a", "b", "c"])
    party_history.remember(playlist, "timeline", ["a", "", None])
    assert playlist["party_history"]["timeline"] == ["b", "c", "a"]
    assert party_history.recent(playlist, "timeline") == {"b": 3, "c": 2, "a": 1}
    assert party_history.recent(playlist, "imposter") == {} and party_history.recent({}, "timeline") == {}
    party_history.remember(playlist, "timeline", [str(n) for n in range(party_history.LIMIT + 5)])
    assert len(playlist["party_history"]["timeline"]) == party_history.LIMIT


def test_fresh_items_come_first_and_used_ones_sit_out_only_while_there_are_enough_others():
    ages = {"x": 1, "y": 5}
    assert party_history.freshest_last(["x", "z", "y", "w"], str, ages) == ["x", "y", "z", "w"]   # dealt from the end
    assert party_history.rested(["x", "y", "z", "w"], str, ages) == ["z", "w"]
    assert party_history.rested(["x", "y", "z"], str, ages) == ["x", "y", "z"]      # too few fresh: all of them


def test_timeline_deals_anime_the_last_games_didnt_and_notes_what_it_shows():
    cards = [TLCard(str(i), f"Anime {i}", "https://example.com/c.png", 1960 + i, tier=0, key=f"mal:{i}")
             for i in range(60)]
    recent = {f"mal:{i}": 60 - i for i in range(30)}        # half of them dealt lately
    game = TLGame(cards, TLSettings(), rng=random.Random(3), recent=recent)
    starting = list(game.timeline)
    game.synchronize_players({"a": "A", "b": "B"}, 0)
    game.advance(0)
    game.advance(0)
    dealt = []
    for now in range(1, 120):
        if game.current not in dealt:
            dealt.append(game.current)
        game.advance(now)
    fresh = {str(i) for i in range(30, 60)}
    assert set(starting) <= fresh                               # the starting card is a fresh one too
    assert set(dealt[:20]) <= fresh                             # the fresh ones are dealt first
    assert game.used_keys[:2] == [f"mal:{starting[0]}", f"mal:{dealt[0]}"]     # what's been on show, in order


def test_imposter_picks_themes_the_last_games_didnt_use():
    cards, themes = [], []
    for index in range(6):
        ids = []
        for number in range(16):
            card = ImpCard(f"t{index}c{number}", f"Anime {index} {number}", "https://example.com/c.png",
                           series=f"s{index}-{number}")
            cards.append(card)
            ids.append(card.id)
        themes.append(Theme("tag", f"Theme {index}", f"Theme {index}", tuple(ids)))
    past = {"tag:Theme 0": 1, "tag:Theme 1": 2, "tag:Theme 2": 3}
    for seed in range(8):
        game = ImpGame(cards, themes, ImpSettings(), rng=random.Random(seed), past=past)
        game.synchronize_players({k: k for k in "abcd"}, 0)
        game.advance(0)
        game.advance(0)
        assert game.theme.value in ("Theme 3", "Theme 4", "Theme 5")
        assert game.used_keys == [f"tag:{game.theme.value}"]


def test_higher_or_lower_leans_on_anime_the_last_games_didnt_show():
    cards = [HLCard(str(i), f"Anime {i}", "https://example.com/c.png", 6 + (i % 30) * .1, 1000 * (i + 1), i % 3,
                    f"series {i}", key=f"mal:{i}") for i in range(60)]
    past = {f"mal:{i}": i + 1 for i in range(30)}               # half of them shown lately
    game = HLGame(cards, HLSettings(members=False), rng=random.Random(4), past=past)
    game.synchronize_players({"a": "A"}, 0)
    game.advance(0)
    game.advance(0)
    assert {game.cards[game.anchor].key, game.cards[game.challenger].key}.isdisjoint(past)
    assert game.used_keys == [game.cards[game.anchor].key, game.cards[game.challenger].key]


def test_the_session_saves_what_the_game_showed_in_the_playlist(monkeypatch):
    playlist = {}
    monkeypatch.setattr(state.metadata, "playlist", playlist)
    session = SimpleNamespace(HISTORY="timeline", game=SimpleNamespace(used_keys=["a", "b"]), saved_keys=0)
    PartySession._after_tick(session, 0)
    session.game.used_keys.append("c")
    PartySession._after_tick(session, 1)
    assert playlist["party_history"]["timeline"] == ["a", "b", "c"] and session.saved_keys == 3
