"""Banners for the coming-up popup: the user's own file when there is one, else the one bundled with the app.

A banner path is like "banners/fan_art_round.webp". A file there wins, so anyone can swap in their own art;
without one the default of the same name comes from default_banners.py, which tools/build_default_banners.py
draws from code, so a built copy shows every banner with no banners folder at all.
"""

import base64
import io
import os

from PIL import Image


def _default(name):
    from _app_scripts.file import default_banners     # about 1 MB of text: loaded the first time it's needed
    return default_banners.BANNERS.get(name)


def open_banner(path):
    """The banner at path as an RGBA image (the user's file, else the bundled default), or None if neither exists."""
    try:
        with Image.open(path) as image:
            return image.convert("RGBA")
    except OSError:
        pass
    data = _default(os.path.basename(path))
    if data is None:
        return None
    with Image.open(io.BytesIO(base64.b64decode(data))) as image:
        return image.convert("RGBA")
