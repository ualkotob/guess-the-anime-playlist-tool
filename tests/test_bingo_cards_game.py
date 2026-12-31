import json
import random

from _app_scripts.queue_round.bingo_board import CELLS, LINES, MID, Facts
from _app_scripts.queue_round.bingo_cards_game import (
    FREE, IDLE, REVEAL, RIGHT, THEME, WRONG, Cards, card_from, card_json, SQUARES_PER_POINT,
)
from tests.test_bingo_game import POOL


def make_cards(*names, seed=5, bonus=5):
    cards = Cards(rng=random.Random(seed), bonus=bonus)
    cards.catalog = POOL.catalog
    for name in names:
        cards.card_for(name)
    return cards


def facts_for(*squares):
    """An anime that fits exactly these squares (each square's first rule)."""
    return Facts(clear=frozenset(must for square in squares for must in square.rule[0]))


def nothing():
    return Facts(clear=frozenset({("tag", "nothing")}))


def play(cards, name, cell, token, present=None):
    """One theme: open it with an anime that fits the square in that cell, pick it, reveal."""
    card = cards.cards[name]
    facts = facts_for(card.squares[cell]) if cell != MID else nothing()
    cards.open_theme(token, facts, f"Title {token}")
    assert cards.pick(name, token, cell)
    return cards.reveal(present if present is not None else {name})


def test_each_player_gets_their_own_card_with_a_wildcard_middle():
    cards = make_cards("Ann", "Ben")
    ann, ben = cards.cards["Ann"], cards.cards["Ben"]
    for card in (ann, ben):
        assert len(card.squares) == CELLS and card.squares[MID] is None
        assert all(square is not None for cell, square in enumerate(card.squares) if cell != MID)
        assert card.number == 1 and not card.filled
    assert [s and s.key for s in ann.squares] != [s and s.key for s in ben.squares]


def test_no_card_without_a_measured_playlist():
    cards = Cards(rng=random.Random(1))
    assert cards.card_for("Ann") is None
    assert cards.view("Ann", made=False) == {"on": True, "card": None, "waiting": True, "bonus": cards.bonus,
                                             "per_point": SQUARES_PER_POINT}


def test_every_view_carries_the_scoring_for_the_rules_box():
    cards = make_cards("Ann", bonus=7)
    view = cards.view("Ann")
    assert view["bonus"] == 7 and view["per_point"] == SQUARES_PER_POINT


def test_a_right_pick_fills_and_a_wrong_one_does_not():
    cards = make_cards("Ann", "Ben")
    ann, ben = cards.cards["Ann"], cards.cards["Ben"]
    facts = facts_for(ann.squares[0])
    cards.open_theme("a.webm", facts, "A")
    assert cards.phase == THEME
    assert cards.pick("Ann", "a.webm", 0)
    wrong = next(cell for cell, square in enumerate(ben.squares)
                 if square is not None and cell not in cards.fits_on(ben))
    assert cards.pick("Ben", "a.webm", wrong)
    results = {result.name: result for result in cards.reveal({"Ann", "Ben"})}
    assert cards.phase == REVEAL
    assert results["Ann"].outcome == RIGHT and 0 in ann.filled
    assert results["Ben"].outcome == WRONG and wrong not in ben.filled
    assert ann.themes == ben.themes == 1


def test_the_wildcard_always_fills():
    cards = make_cards("Ann")
    result, = play(cards, "Ann", MID, "a.webm")
    assert result.outcome == FREE and MID in cards.cards["Ann"].filled


def test_a_pick_can_move_until_the_reveal_and_not_after():
    cards = make_cards("Ann")
    cards.open_theme("a.webm", nothing(), "A")
    assert cards.pick("Ann", "a.webm", 0)
    assert cards.pick("Ann", "a.webm", 1)
    assert cards.picks["Ann"] == 1
    assert not cards.pick("Ann", "b.webm", 2)      # a late pick for another theme
    cards.reveal({"Ann"})
    assert not cards.pick("Ann", "a.webm", 3)


def test_a_filled_square_cannot_take_a_pick():
    cards = make_cards("Ann")
    play(cards, "Ann", 0, "a.webm")
    cards.open_theme("b.webm", nothing(), "B")
    assert not cards.pick("Ann", "b.webm", 0)
    assert not cards.pick("Ann", "b.webm", 25)
    assert not cards.pick("Ann", "b.webm", "1")


def test_restarting_a_revealed_theme_keeps_it_revealed():
    cards = make_cards("Ann")
    play(cards, "Ann", 0, "a.webm")
    assert not cards.open_theme("a.webm", nothing(), "A")
    assert cards.phase == REVEAL
    assert not cards.pick("Ann", "a.webm", 1)
    assert cards.open_theme("b.webm", nothing(), "B")
    assert cards.phase == THEME


def test_restarting_an_open_theme_keeps_its_picks():
    cards = make_cards("Ann")
    cards.open_theme("a.webm", nothing(), "A")
    cards.pick("Ann", "a.webm", 4)
    assert not cards.open_theme("a.webm", nothing(), "A")
    assert cards.picks == {"Ann": 4}


def test_closing_a_theme_drops_its_picks():
    cards = make_cards("Ann")
    cards.open_theme("a.webm", nothing(), "A")
    cards.pick("Ann", "a.webm", 4)
    cards.close_theme()
    assert cards.phase == IDLE and cards.picks == {}
    assert cards.reveal({"Ann"}) == []


def test_only_players_present_count_the_theme():
    cards = make_cards("Ann", "Ben")
    cards.open_theme("a.webm", nothing(), "A")
    cards.reveal({"Ann"})
    assert cards.cards["Ann"].themes == 1 and cards.cards["Ben"].themes == 0


def test_five_in_a_row_finishes_the_card_for_the_bonus_plus_a_point_every_two_squares():
    cards = make_cards("Ann", bonus=5)
    row = LINES[0]
    extra = next(cell for cell in range(CELLS) if cell not in row and cell != MID)
    play(cards, "Ann", extra, "extra.webm")
    for cell in row[:-1]:
        result, = play(cards, "Ann", cell, f"{cell}.webm")
        assert result.finished is None
    result, = play(cards, "Ann", row[-1], "last.webm")
    assert result.finished is not None
    assert result.points == 5 + 3                      # the row and the extra square: 6 squares
    new = cards.cards["Ann"]
    assert new is not result.finished and new.number == 2 and not new.filled
    view = cards.view("Ann")
    assert view["finished"]["points"] == result.points and view["finished"]["number"] == 1
    assert view["card"]["number"] == 2


def test_the_bonus_follows_the_setting():
    cards = make_cards("Ann", bonus=0)
    for index, cell in enumerate(LINES[0]):
        result, = play(cards, "Ann", cell, f"{index}.webm")
    assert result.points == 2                          # 5 squares: the odd one scores nothing


def test_score_all_scores_present_cards_without_a_bonus_and_deals_new_ones():
    cards = make_cards("Ann", "Ben", "Cat")
    play(cards, "Ann", 0, "a.webm")
    play(cards, "Ann", 1, "b.webm")
    scored = cards.score_all({"Ann", "Ben"})
    assert [(name, points) for name, _card, points in scored] == [("Ann", 1)]
    assert cards.cards["Ann"].number == 2 and cards.cards["Ben"].number == 2
    assert cards.cards["Cat"].number == 1                 # not on the page: kept


def test_score_all_skips_a_card_worth_nothing_but_still_deals_a_new_one():
    cards = make_cards("Ann")
    play(cards, "Ann", 0, "a.webm")
    assert cards.score_all({"Ann"}) == []                 # one square: half a point rounds down to none
    assert cards.cards["Ann"].number == 2 and not cards.cards["Ann"].filled


def test_clear_all_drops_every_card_with_no_points():
    cards = make_cards("Ann", "Ben")
    play(cards, "Ann", 0, "a.webm")
    assert cards.clear_all() == 2
    assert cards.cards == {} and cards.picks == {}
    assert cards.card_for("Ann").number == 2               # numbers carry on


def test_saving_round_trips_every_card():
    cards = make_cards("Ann", "Ben")
    play(cards, "Ann", 0, "a.webm")
    raw = json.loads(json.dumps(cards.to_json()))
    again = Cards(rng=random.Random(9))
    again.load_json(raw)
    for name in ("Ann", "Ben"):
        before, after = cards.cards[name], again.cards[name]
        assert [s and s.key for s in before.squares] == [s and s.key for s in after.squares]
        assert [s and s.rule for s in before.squares] == [s and s.rule for s in after.squares]
        assert before.filled == after.filled and before.themes == after.themes
    assert again.numbers == cards.numbers
    assert again.card_for("Ann") is again.cards["Ann"]     # no playlist needed for a saved card


def test_a_card_that_cannot_be_read_is_dropped():
    cards = make_cards("Ann", "Ben")
    raw = cards.to_json()
    raw["cards"]["Ben"]["squares"] = raw["cards"]["Ben"]["squares"][:10]
    raw["cards"]["Cat"] = "junk"
    again = Cards()
    again.load_json(raw)
    assert set(again.cards) == {"Ann"}
    assert again.numbers["Ben"] == 1                       # the next card is number 2
    again.load_json(None)
    assert again.cards == {}


def test_card_json_keeps_only_sensible_filled_cells():
    cards = make_cards("Ann")
    raw = card_json(cards.cards["Ann"])
    raw["filled"] = [0, 99, -1, "3", 12]
    assert card_from(raw).filled == {0, 12}


def test_the_page_gets_the_players_colours_saved_or_derived():
    from unittest.mock import patch

    from _app_scripts.file import player_colors
    from _app_scripts.file.web_server import web_server
    from _app_scripts.queue_round import bingo_cards

    with patch.object(web_server, "player_colors", return_value={"Saved": {"bg": "#123456", "text": "white"}}):
        assert bingo_cards._color("Saved") == {"bg": "#123456", "text": "#ffffff"}
        derived = bingo_cards._color("Tester")
    background = player_colors.derived_background("Tester")
    assert derived["bg"] == "#%02x%02x%02x" % background
    assert derived["text"] == "#%02x%02x%02x" % player_colors.derived_text(background, "Tester")


def test_the_rules_pictures_are_three_steps_in_one_webp():
    from io import BytesIO

    from PIL import Image

    from _app_scripts.queue_round import bingo_cards_rules, party_lobby

    data = bingo_cards_rules.sheet()
    assert data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    width, height = (size * party_lobby.PAGE_ZOOM for size in party_lobby.PAGE_BOX)
    assert Image.open(BytesIO(data)).size == (width, 3 * height)
