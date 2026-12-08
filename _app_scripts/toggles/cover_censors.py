"""Censor boxes over anime covers, hiding the title and logo so a cover can be shown without giving the anime away
(the cover lightning rounds, and later Fake Title).

Stored beside the video censors, in the censors folder (the video censor loader skips these two):
  censors/cover_censors.json          your own, from the cover censor editor or an outside tool
  censors/ramuns_cover_censors.json   the shipped set, downloaded with Ramun's censors; your own entries win

  {"<MAL id>": {"cover": "<the cover URL the boxes were drawn on>",
                "checked": true,
                "boxes": [{"pos_x": 50.0, "pos_y": 92.0, "size_w": 80.0, "size_h": 12.0,
                           "color": null, "shape": null, "rotation": null}]}}

A box means what a video censor box means, without its times: size_w/size_h are percentages of the cover's
width and height; pos_x/pos_y place it in the space left over (0 = left/top edge, 100 = right/bottom edge, 50 =
centred); color is "#rrggbb", or null to match the art just around the box; shape is null (a rectangle) or
"ellipse"; rotation is degrees. "checked" means someone looked: checked with no boxes means the cover shows no
title. An entry whose "cover" isn't the anime's current cover (MAL replaced it) no longer counts.
"""

import json
import os
import re
import threading

import numpy as np
from PIL import Image, ImageDraw

from core.paths import CENSORS_FOLDER


COVER_FOLDER = CENSORS_FOLDER
FILE_SUFFIX = "cover_censors.json"      # both files end in this; the video censor loader leaves them out
OWN_FILE = os.path.join(COVER_FOLDER, FILE_SUFFIX)
SHIPPED_NAME = "ramuns_" + FILE_SUFFIX
SHIPPED_FILE = os.path.join(COVER_FOLDER, SHIPPED_NAME)
BOX_FIELDS = ("pos_x", "pos_y", "size_w", "size_h", "color", "shape", "rotation")

_lock = threading.Lock()
_own = None             # MAL id -> entry, from OWN_FILE
_shipped = None         # MAL id -> entry, from SHIPPED_FILE


# ── storage ───────────────────────────────────────────────────────────────
def _read(path):
    try:
        with open(path, encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, ValueError):
        return {}
    return {str(key): value for key, value in data.items() if isinstance(value, dict)} if isinstance(data, dict) else {}


def _load():
    global _own, _shipped
    with _lock:
        if _own is None:
            _own, _shipped = _read(OWN_FILE), _read(SHIPPED_FILE)
        return _own, _shipped


def reload():
    """Read both files again (after an import, or an outside tool edited them)."""
    global _own, _shipped
    with _lock:
        _own = _shipped = None
    _load()


def entries():
    """Every entry: the shipped ones, with your own in their place where you have one."""
    own, shipped = _load()
    return {**shipped, **own}


def own_entries():
    return dict(_load()[0])


def save(mal_id, entry):
    """Store your entry for a cover (None removes yours, so the shipped one, if any, counts again)."""
    from _app_scripts import utils

    own, _shipped_entries = _load()
    with _lock:
        if entry is None:
            own.pop(str(mal_id), None)
        else:
            own[str(mal_id)] = clean_entry(entry)
        os.makedirs(COVER_FOLDER, exist_ok=True)
        utils._atomic_json_write(OWN_FILE, own, indent=1)       # in the order added, so the newest are last


def clean_entry(entry):
    """An entry with only the fields the format has, the numbers in range."""
    boxes = []
    for box in entry.get("boxes") or ():
        clean = {field: box.get(field) for field in BOX_FIELDS}
        for field in ("pos_x", "pos_y", "size_w", "size_h"):
            clean[field] = round(min(100.0, max(0.0, float(clean[field] or 0))), 3)
        clean["color"] = clean["color"] if isinstance(clean["color"], str) and re.fullmatch(r"#[0-9a-fA-F]{6}",
                                                                                          clean["color"]) else None
        clean["shape"] = "ellipse" if clean["shape"] == "ellipse" else None
        clean["rotation"] = round(float(clean["rotation"]), 2) if clean["rotation"] else None
        if clean["size_w"] > 0 and clean["size_h"] > 0:
            boxes.append(clean)
    return {"cover": entry.get("cover") or "", "checked": bool(entry.get("checked")), "boxes": boxes}


# ── which covers have censors ─────────────────────────────────────────────
def cover_id(url):
    """The part of a cover URL that names the image, ignoring the host and size: MAL serves the same cover as
    .../1773/155779.jpg, ...l.jpg and ...t.webp."""
    url = str(url or "").strip()
    match = re.search(r"/images/anime/(\d+/\d+)[a-z]?\.(?:jpe?g|png|webp)", url, re.I)
    return match.group(1) if match else url


def entry(mal_id, cover_url=None):
    """The entry for an anime's cover, or None (none at all, or drawn on a cover MAL has since replaced)."""
    found = entries().get(str(mal_id))
    if not found:
        return None
    if cover_url and found.get("cover") and cover_id(found["cover"]) != cover_id(cover_url):
        return None
    return found


def is_checked(mal_id, cover_url=None):
    """Someone has looked at this cover (and censored its title, if it shows one)."""
    found = entry(mal_id, cover_url)
    return bool(found and found.get("checked"))


def enabled():
    """Cover censors follow the censor switch the video censors use."""
    from _app_scripts.toggles import censors
    return bool(censors.censors_enabled)


# ── drawing ───────────────────────────────────────────────────────────────
def box_rect(box, width, height):
    """(left, top, right, bottom) of a box on an image of this size, before any rotation."""
    box_w = width * float(box.get("size_w") or 0) / 100
    box_h = height * float(box.get("size_h") or 0) / 100
    left = (width - box_w) * float(box.get("pos_x") or 0) / 100
    top = (height - box_h) * float(box.get("pos_y") or 0) / 100
    return round(left), round(top), round(left + box_w), round(top + box_h)


def auto_color(image, rect):
    """The colour of the art just around a box (the median, so a stray bright edge doesn't tint it)."""
    pixels = np.asarray(image.convert("RGB"))
    height, width = pixels.shape[:2]
    left, top, right, bottom = rect
    pad = max(3, round(min(width, height) * .04))
    outer = pixels[max(0, top - pad):min(height, bottom + pad), max(0, left - pad):min(width, right + pad)]
    mask = np.ones(outer.shape[:2], dtype=bool)
    inner_top, inner_left = top - max(0, top - pad), left - max(0, left - pad)
    mask[max(0, inner_top):max(0, inner_top + bottom - top), max(0, inner_left):max(0, inner_left + right - left)] = False
    ring = outer[mask]
    if not len(ring):
        ring = pixels.reshape(-1, 3)
    return tuple(int(value) for value in np.median(ring, axis=0))


def _hex_rgb(color):
    return tuple(int(color[index:index + 2], 16) for index in (1, 3, 5))


def draw_boxes(image, boxes):
    """A copy of the image with the boxes painted over it."""
    out = image.convert("RGBA").copy()
    width, height = out.size
    for box in boxes or ():
        left, top, right, bottom = box_rect(box, width, height)
        if right - left < 1 or bottom - top < 1:
            continue
        color = _hex_rgb(box["color"]) if box.get("color") else auto_color(image, (left, top, right, bottom))
        shape = Image.new("RGBA", (right - left, bottom - top))
        draw = ImageDraw.Draw(shape)
        if box.get("shape") == "ellipse":
            draw.ellipse((0, 0, right - left - 1, bottom - top - 1), fill=(*color, 255))
        else:
            draw.rectangle((0, 0, right - left - 1, bottom - top - 1), fill=(*color, 255))
        rotation = float(box.get("rotation") or 0)
        if rotation:        # turned about its centre, like a video censor
            shape = shape.rotate(-rotation, resample=Image.Resampling.BICUBIC, expand=True)
        centre_x, centre_y = (left + right) / 2, (top + bottom) / 2
        out.alpha_composite(shape, (round(centre_x - shape.width / 2), round(centre_y - shape.height / 2)))
    return out


def apply(image, mal_id, cover_url=None):
    """The cover with its censor boxes painted on (or as it was: no entry, an outdated one, or censors off)."""
    found = entry(mal_id, cover_url) if enabled() else None
    if not found or not found.get("boxes"):
        return image
    censored = draw_boxes(image, found["boxes"])
    return censored if image.mode == "RGBA" else censored.convert(image.mode)
