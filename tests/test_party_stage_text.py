import os

import pytest

from _app_scripts.queue_round import party_stage


def test_resized_cover_cache_keeps_art_identity_after_eviction(monkeypatch):
    from collections import OrderedDict
    from types import SimpleNamespace
    from PIL import Image

    stage = SimpleNamespace(tiles=OrderedDict())
    # Simulate the same Python object address being reused after a source image is evicted.
    monkeypatch.setattr(party_stage, "id", lambda _art: 1, raising=False)
    red = party_stage.Art(Image.new("RGBA", (70, 100), "red"))
    assert party_stage.PartyStage._fitted(stage, red, 35, 50).getpixel((0, 0)) == (255, 0, 0, 255)
    del red
    blue = party_stage.Art(Image.new("RGBA", (70, 100), "blue"))
    fitted = party_stage.PartyStage._fitted(stage, blue, 35, 50)
    assert fitted.getpixel((0, 0)) == (0, 0, 255, 255)
    assert party_stage.PartyStage._fitted(stage, blue, 35, 50) is fitted


def test_casting_credit_portraits_use_the_same_unique_art_identity(monkeypatch):
    from collections import OrderedDict
    from PIL import Image
    from _app_scripts.queue_round import casting_stage

    stage = casting_stage.Stage.__new__(casting_stage.Stage)
    stage.tiles, stage.border = OrderedDict(), 2
    monkeypatch.setattr(casting_stage, "id", lambda _art: 1, raising=False)
    role = {"name": "Character", "show": "Anime", "votes": 1, "voters": 2}
    canvas = Image.new("RGBA", (300, 550))
    for color, pixel in (("red", (255, 0, 0, 255)), ("blue", (0, 0, 255, 255))):
        art = party_stage.Art(Image.new("RGBA", (70, 100), color))
        stage._art = lambda _role: art
        stage._credit_card(canvas, role, 0, 0, 250, 530, 1.0, (255, 255, 255, 255), False)
        assert canvas.getpixel((20, 20)) == pixel


ARIAL = "C:/Windows/Fonts/arialbd.ttf"
YU_GOTHIC = "C:/Windows/Fonts/YuGothB.ttc"


@pytest.mark.skipif(not (os.path.exists(ARIAL) and os.path.exists(YU_GOTHIC)), reason="needs the Windows fonts")
def test_text_arial_cant_draw_gets_a_font_that_can():
    """A player's name in Japanese drew as empty boxes: the board's Arial hasn't got kana."""
    assert party_stage._draws(ARIAL, "A") and not party_stage._draws(ARIAL, "さ")
    assert party_stage._font(40, "Aiko").path == ARIAL
    assert party_stage._font(40, "Zoë").path == ARIAL              # accents are Arial's
    name = party_stage._font(40, "ステファン・テリー")
    assert name.path == YU_GOTHIC and name.size == 40
    font, text = party_stage._fit("さくら・ミドリ", 40, 10, 2000)
    assert font.path == YU_GOTHIC and text == "さくら・ミドリ"
    assert party_stage._width(party_stage._font(40), "さくら") == name.getlength("さくら")     # measured as drawn
