"""Every banner the app announces with is bundled, and a file in the banners folder still wins."""

import base64
import importlib
import io
import os

from PIL import Image

from _app_scripts.file import banners, default_banners
from _app_scripts.queue_round.lightning_rounds import lightning_settings

PARTY_GAMES = ("crossover", "fake_title", "fan_art", "higher_lower", "hot_takes", "imposter", "majority",
               "plot_points", "safe_bet", "storyteller", "timeline", "vibe_check", "whod_win", "bidding_war",
               "witness", "casting", "cash_out", "getting_warmer", "ranking", "not_this_year", "bingo", "abridged",
               "overlap", "doodle_chain", "key_frame")


def test_every_lightning_mode_and_party_game_has_a_bundled_banner():
    wanted = {f"{mode}_lightning_round.webp" for mode in lightning_settings.light_modes}
    for game in PARTY_GAMES:
        wanted.add(os.path.basename(importlib.import_module(f"_app_scripts.queue_round.{game}").BANNER))
    assert set(default_banners.BANNERS) == wanted


def test_the_bundled_banners_are_twice_the_size_the_popup_shows():
    for name, data in default_banners.BANNERS.items():
        with Image.open(io.BytesIO(base64.b64decode(data))) as image:
            assert image.size == (800, 450), name


def test_a_file_in_the_banners_folder_wins_over_the_bundled_one(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "banners").mkdir()
    Image.new("RGB", (16, 9), (255, 0, 0)).save(tmp_path / "banners" / "fan_art_round.webp")
    image = banners.open_banner("banners/fan_art_round.webp")
    assert image.size == (16, 9) and image.mode == "RGBA"


def test_without_a_file_the_bundled_one_shows_and_an_unknown_banner_is_none(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    image = banners.open_banner("banners/c. name_lightning_round.webp")
    assert image.size == (800, 450) and image.mode == "RGBA"
    assert banners.open_banner("banners/nothing_round.webp") is None


def test_a_broken_file_falls_back_to_the_bundled_one(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "banners").mkdir()
    (tmp_path / "banners" / "regular_lightning_round.webp").write_bytes(b"not an image")
    assert banners.open_banner("banners/regular_lightning_round.webp").size == (800, 450)
