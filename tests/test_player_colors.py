import ast
import colorsys
import os
import random

from _app_scripts.file import player_colors

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAMES = ["Host", "Aiko", "Ben", "Chiyo", "Dev", "Emi", "ゆうき", "Player 12", "x", "A very long player name"]


def _scoreboard_functions():
    """The scoreboard's own colour functions, compiled without importing Qt."""
    with open(os.path.join(ROOT, "universal_scoreboard.py"), encoding="utf-8") as source:
        tree = ast.parse(source.read())
    wanted = {"generate_player_color", "get_contrasting_text_color"}
    module = ast.Module(body=[node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in wanted],
                        type_ignores=[])
    namespace = {"random": random, "colorsys": colorsys}
    exec(compile(module, "universal_scoreboard.py", "exec"), namespace)
    return namespace["generate_player_color"], namespace["get_contrasting_text_color"]


def test_derived_colours_match_the_scoreboard():
    background_of, text_of = _scoreboard_functions()
    for name in NAMES:
        background = player_colors.derived_background(name)
        assert background == background_of(name)
        assert player_colors.derived_text(background, name) == text_of(background, name)


def test_derivation_leaves_the_shared_random_state_alone():
    random.seed(5)
    expected = random.random()
    random.seed(5)
    player_colors.resolve("Aiko", {}, lambda _value: None)
    assert random.random() == expected


def test_saved_colours_win_and_missing_parts_are_derived():
    parse = {"#ff0000": (255, 0, 0), "#000000": (0, 0, 0)}.get
    assert player_colors.resolve("Aiko", {"Aiko": {"bg": "#ff0000", "text": "#000000"}}, parse) == ((255, 0, 0), (0, 0, 0))
    background, text = player_colors.resolve("Aiko", {"Aiko": {"bg": "#ff0000"}}, parse)
    assert background == (255, 0, 0) and text == player_colors.derived_text((255, 0, 0), "Aiko")
    derived = player_colors.derived_background("Ben")
    assert player_colors.resolve("Ben", {"Ben": {"bg": "not a colour"}}, parse) == (
        derived, player_colors.derived_text(derived, "Ben"))
