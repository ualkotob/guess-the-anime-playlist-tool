"""Player colours as the scoreboard shows them: a saved colour, or one derived from the name.

The derivation mirrors universal_scoreboard.generate_player_color and
get_contrasting_text_color, so a player without a saved colour gets the same
colours here as on the scoreboard, whether or not the scoreboard is running.
Each call uses its own seeded generator, so the app's shared random state is
left alone.
"""

import colorsys
import random


def derived_background(name):
    """The scoreboard's generated background colour for a player name."""
    rng = random.Random(name)
    hue = rng.randint(0, 360)
    saturation = rng.randint(70, 100)
    value = rng.randint(50, 80)
    r, g, b = colorsys.hsv_to_rgb(hue / 360.0, saturation / 100.0, value / 100.0)
    return int(r * 255), int(g * 255), int(b * 255)


def _luminance(rgb):
    r, g, b = (channel / 255.0 for channel in rgb)
    return 0.299 * r + 0.587 * g + 0.114 * b


def _contrast(first, second):
    lighter, darker = sorted((_luminance(first) + 0.05, _luminance(second) + 0.05), reverse=True)
    return lighter / darker


def derived_text(background, name, min_contrast=1.3):
    """The scoreboard's generated text colour for a player, readable on their background."""
    dark = _luminance(background) < 0.5
    rng = random.Random(name + "_text")
    hue = rng.randint(0, 360)
    saturation = rng.randint(85, 100)
    value = rng.randint(90, 100) if dark else rng.randint(10, 25)
    r, g, b = colorsys.hsv_to_rgb(hue / 360.0, saturation / 100.0, value / 100.0)
    text = (int(r * 255), int(g * 255), int(b * 255))
    if _contrast(text, background) >= min_contrast:
        return text
    h, s, v = colorsys.rgb_to_hsv(*(channel / 255.0 for channel in text))
    while (v < 1.0 if dark else v > 0.0) and _contrast(text, background) < min_contrast:
        v = min(1.0, v + 0.05) if dark else max(0.0, v - 0.05)
        r, g, b = colorsys.hsv_to_rgb(h, s, v)
        text = (int(r * 255), int(g * 255), int(b * 255))
    if _contrast(text, background) < min_contrast:
        white, black = (255, 255, 255), (0, 0, 0)
        return white if _contrast(white, background) > _contrast(black, background) else black
    return text


def resolve(name, saved, parse):
    """Return (background, text) RGB for a player.

    saved: name → {"bg", "text"} (web_server.player_colors()); parse turns a
    colour string into an RGB tuple, or None when it can't.
    """
    entry = saved.get(name) or {}
    background = parse(entry["bg"]) if entry.get("bg") else None
    text = parse(entry["text"]) if entry.get("text") else None
    background = background or derived_background(name)
    return background, text or derived_text(background, name)
