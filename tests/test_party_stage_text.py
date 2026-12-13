import os

import pytest

from _app_scripts.queue_round import party_stage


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
