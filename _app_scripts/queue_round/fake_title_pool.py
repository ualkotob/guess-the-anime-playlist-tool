"""Which anime Fake Title can use: ones nobody at the table is likely to know, with an official English title.

The first anime of each franchise (by the metadata's series) whose most-watched anime has fewer than
max_members MAL members and which has nothing from the last recent_years years (a new show's cover is familiar
long before its member count catches up). Its English title has to differ from the Japanese one, and it can't
read like a sequel ("Season 2", "the Movie", "Conan 2: ...") or start like a popular show's title (a spin-off
whose metadata lacks its series). Shared by the game and tools/cover_censor_queue.py.
"""

from collections import defaultdict
import datetime
import re


ANIME_TYPES = {"TV", "Movie", "OVA", "ONA"}
BLOCKED_GENRES = {"Hentai", "Erotica"}
SEQUEL = re.compile(r"\b(season|2nd|3rd|\d+th|part \d+|movie|film|ova|specials?|recap|the final|ii|iii|iv)\b"
                    r"|\b[2-9]\s*(?::|$)", re.I)
RECENT_YEARS = 3
MAX_MEMBERS = 20_000


def members(data):
    try:
        return int(str(data.get("members") or 0).replace(",", ""))
    except ValueError:
        return 0


def year(data):
    match = re.search(r"\b(?:19|20)\d{2}\b", str(data.get("season") or data.get("aired") or ""))
    return int(match.group()) if match else 0


def title_stem(text):
    """A title's lead words, before any subtitle (":", " - ", "(", "!"), lowercase: "Future Boy Conan 2: River
    Adventure" -> "future boy conan 2"."""
    lead = re.split(r"[:\-–(!?~]", str(text or "").casefold())[0]
    return " ".join(re.findall(r"[a-z0-9]+", lead))


def english_title(data):
    """The anime's official English title, or None when it has none (or it's just the Japanese title)."""
    english, japanese = (data.get("eng_title") or "").strip(), (data.get("title") or "").strip()
    return english if english and english != japanese else None


def pool(metadata, recent_years=RECENT_YEARS, max_members=MAX_MEMBERS, only=None, today=None):
    """MAL ids of the anime Fake Title can use, out of the metadata ({MAL id: data}). only, if given, limits it
    to franchises with an anime among those ids (a playlist's); it's still the franchise's first anime."""
    anime = {key: data for key, data in metadata.items() if data.get("type") in ANIME_TYPES and data.get("cover")
             and not BLOCKED_GENRES & set(data.get("genres") or ())}
    latest = (today or datetime.date.today()).year - recent_years
    franchises = defaultdict(list)
    for key, data in anime.items():
        franchises[(data.get("series") or [f"mal:{key}"])[0]].append(key)
    popular = {stem for data in anime.values() if members(data) >= max_members
               for stem in (title_stem(data.get("eng_title")), title_stem(data.get("title")))
               if len(stem) >= 8 and " " in stem}
    chosen = []
    for keys in franchises.values():
        if max(year(anime[key]) for key in keys) > latest or max(members(anime[key]) for key in keys) >= max_members:
            continue
        if only is not None and not only.intersection(keys):
            continue
        first = min(keys, key=lambda key: (year(anime[key]) or 9999, -members(anime[key])))
        english = english_title(anime[first])
        if not english or SEQUEL.search(english):
            continue
        stems = {title_stem(name) for name in (english, anime[first].get("title"), *(anime[first].get("synonyms") or ()))}
        if any(stem == known or stem.startswith(known + " ") for stem in stems for known in popular):
            continue
        chosen.append(first)
    return chosen
