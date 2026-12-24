"""Finding an anime by name for Majority's answers: any anime, not only the playlist's.

Searches every anime in the metadata by English and Japanese title and MAL's alternative titles (so "aot"
finds Attack on Titan), shrugs off small typos, and asks AniList when nothing here matches. Anime rated
Hentai or Erotica on MAL only come up when the playlist (or its filter) has them, and anything AniList marks
as adult never does. Answers group by franchise (the metadata's series), so Naruto and Naruto Shippuden are
the same answer.
"""

from collections import OrderedDict
from dataclasses import dataclass, replace
import difflib
import math
import re
import threading
import time
import unicodedata

from core.app_logging import log_exception


ANIME_TYPES = {"tv", "movie", "ova", "ona", "special", "tv special"}
BLOCKED_GENRES = {"hentai", "erotica"}
RESULTS = 8             # results a search returns
PER_FRANCHISE = 3       # ...at most this many from one franchise, so a long series doesn't crowd out the rest
REMOTE_BELOW = 3        # ask AniList when fewer local results than this
REMOTE_GAP = 1.0        # seconds between AniList searches (it limits how often it's asked)
REMOTE_TIMEOUT = 4
CATEGORY_LIKE = 0.8     # a typed word this alike an ignored word counts as it (a typo: "vampyre")
ANILIST_URL = "https://graphql.anilist.co"
UNAIRED = {"NOT_YET_RELEASED", "CANCELLED"}     # AniList's announced seasons: stubs nobody has watched
RELATED = {"PREQUEL", "SEQUEL", "PARENT", "SIDE_STORY"}     # an AniList-only anime joins these ones' franchise
ANILIST_QUERY = """query ($search: String) {
  Page(perPage: 8) {
    media(search: $search, type: ANIME, isAdult: false, sort: SEARCH_MATCH, status_not_in: [NOT_YET_RELEASED, CANCELLED]) {
      id idMal status title { romaji english } coverImage { large } seasonYear format popularity
      relations { edges { relationType(version: 2) node { idMal type } } }
    }
  }
}"""


@dataclass(frozen=True)
class Anime:
    id: str                 # "mal:<id>" for an anime in the metadata, "al:<id>" for one only AniList knows
    title: str
    cover: str
    franchise: str          # answers with the same franchise are the same answer
    year: int = 0
    kind: str = ""          # TV, Movie, ...
    members: int = 0
    alt: str = ""           # its other title, to help tell it apart in the results
    tracks: tuple = ()      # its OP/ED theme entries, for playing its theme on the TV
    metadata_entry: str | None = None


def normalize(text):
    """Lowercase letters and digits only, accents dropped, words single-spaced."""
    text = unicodedata.normalize("NFKD", str(text or ""))
    text = "".join(char for char in text if not unicodedata.combining(char)).casefold()
    return " ".join(re.sub(r"[^0-9a-z]+", " ", text).split())


def _initials(name):
    return "".join(word[0] for word in name.split())


def _int(value):
    try:
        return int(str(value).replace(",", ""))
    except (TypeError, ValueError):
        return 0


def _year(data):
    match = re.search(r"\b(?:19|20)\d{2}\b", str(data.get("season") or data.get("aired") or data.get("release") or ""))
    return int(match.group()) if match else 0


def theme_entries(mal_id):
    """An anime's OP and ED entries (filenames for the metadata), openings first. Fake Title uses it too."""
    from core.game_state import state

    try:
        themes = (state.metadata.file_metadata.get(str(mal_id)) or {}).get("themes") or {}
    except Exception:
        return ()
    found = []
    for slug in sorted(themes, key=lambda slug: (not str(slug).upper().startswith("OP"), str(slug))):
        if not str(slug).upper().startswith(("OP", "ED")):
            continue
        for versions in (themes[slug] or {}).values():
            found.extend(filename for filename in (versions or {}) if isinstance(filename, str))
    return tuple(dict.fromkeys(found))


class Catalog:
    """The search index over the metadata, and the AniList results seen, by answer id."""

    def __init__(self):
        self._lock = threading.Lock()
        self._rows = None           # [(anime, ((name, words, initials), ...))]
        self._by_id = {}
        self._names = {}            # answer id -> its names, as the index has them
        self._vocabulary = []
        self._remote = {}           # AniList-only anime seen in results, by id
        self._remote_cache = OrderedDict()
        self._remote_at = 0.0
        self._tracks = {}
        self._blocked = set()       # rated Hentai or Erotica on MAL: hidden...
        self._allowed = frozenset()     # ...unless the playlist (or its filter) has them

    # ── the index ─────────────────────────────────────────────────────────
    def warm(self):
        """Build the index now (on a worker thread) so the first search is quick."""
        self._index()

    def allow(self, answer_ids):
        """Anime the playlist has: answerable even if they'd otherwise be hidden (a playlist of uncensored
        versions, say)."""
        self._allowed = frozenset(answer_ids)

    def _visible(self, anime):
        return anime.id not in self._blocked or anime.id in self._allowed

    def _index(self):
        with self._lock:
            if self._rows is None:
                self._rows, self._by_id, self._vocabulary, self._blocked = self._build()
                self._names = {anime.id: names for anime, names in self._rows}
            return self._rows

    @staticmethod
    def _build():
        from core.game_state import state
        from _app_scripts.file.metadata import metadata_display

        rows, by_id, vocabulary, blocked = [], {}, set(), set()
        for key, data in list(state.metadata.anime_metadata.items()):
            if not isinstance(data, dict) or str(data.get("type") or "").casefold() not in ANIME_TYPES:
                continue
            if {str(genre).casefold() for genre in data.get("genres") or ()} & BLOCKED_GENRES:
                blocked.add(f"mal:{key}")
            cover = data.get("cover")
            title = metadata_display.get_display_title(data)
            if not isinstance(cover, str) or not cover.startswith(("https://", "http://")) or title == "No Title Found":
                continue
            series = [str(name).casefold().strip() for name in metadata_display.series_list(data, fallback_title=False)]
            series = [name for name in series if name not in ("", "n/a", "none", "unknown")]
            japanese = str(data.get("title") or "").strip()
            anime = Anime(f"mal:{key}", title, cover, f"series:{series[0]}" if series else f"mal:{key}",
                          _year(data), str(data.get("type") or ""), _int(data.get("members")),
                          japanese if japanese and japanese != title else "")
            names = []
            for name in dict.fromkeys(normalize(text) for text in (title, japanese, data.get("eng_title"),
                                                                   *(data.get("synonyms") or ()))):
                if name:
                    names.append((name, tuple(name.split()), _initials(name)))
                    vocabulary.update(name.split())
            if names:
                rows.append((anime, tuple(names)))
                by_id[anime.id] = anime
        return rows, by_id, sorted(vocabulary), blocked

    # ── answers ───────────────────────────────────────────────────────────
    def get(self, answer_id):
        """The anime an answer names, with its themes, or None if it isn't one the search could give."""
        if not isinstance(answer_id, str):
            return None
        self._index()
        anime = self._by_id.get(answer_id)
        if anime is None:
            with self._lock:
                return self._remote.get(answer_id)
        if not self._visible(anime):
            return None
        if anime.id not in self._tracks:
            self._tracks[anime.id] = self._themes(anime.id.removeprefix("mal:"))
        tracks = self._tracks[anime.id]
        return replace(anime, tracks=tracks, metadata_entry=tracks[0] if tracks else None)

    def best_known(self, count):
        """The ids of the count best-known anime, one per franchise: ones anybody playing is likely to know."""
        found = {}
        for anime, _names in sorted(self._index(), key=lambda row: -row[0].members):
            if self._visible(anime):
                found.setdefault(anime.franchise, anime.id)
                if len(found) == count:
                    break
        return list(found.values())

    @staticmethod
    def _themes(mal_id):
        return theme_entries(mal_id)

    # ── searching ─────────────────────────────────────────────────────────
    @staticmethod
    def _score(query, words, compact, names):
        best = 0
        for name, name_words, initials in names:
            if name == query:
                score = 100
            elif name.startswith(query):
                score = 88
            elif all(any(word.startswith(part) for word in name_words) for part in words):
                score = 72 if name_words[0].startswith(words[0]) else 66
            elif len(compact) >= 2 and initials == compact:
                score = 70
            elif len(query) >= 3 and query in name:
                score = 55
            else:
                continue
            best = max(best, score)
        return best

    def _local(self, query):
        words = query.split()
        compact = query.replace(" ", "")
        ranked = []
        for anime, names in self._index():
            if not self._visible(anime):
                continue
            score = self._score(query, words, compact, names)
            if score:
                ranked.append((score + min(15.0, math.log10(anime.members + 1) * 2.4), anime))
        ranked.sort(key=lambda item: -item[0])
        return [anime for _score, anime in ranked]

    def _corrected(self, query):
        """The query with words that start no title word swapped for the closest one (small typos)."""
        vocabulary = self._vocabulary
        fixed = []
        for word in query.split():
            index = _lower_bound(vocabulary, word)
            if len(word) >= 4 and not (index < len(vocabulary) and vocabulary[index].startswith(word)):
                close = difflib.get_close_matches(word, vocabulary, n=1, cutoff=0.75)
                fixed.append(close[0] if close else word)
            else:
                fixed.append(word)
        return " ".join(fixed)

    def _names_of(self, anime):
        names = self._names.get(anime.id)
        if names is None:       # one only AniList knows: its titles
            texts = dict.fromkeys(normalize(text) for text in (anime.title, anime.alt))
            names = tuple((name, tuple(name.split()), _initials(name)) for name in texts if name)
        return names

    def _matches(self, anime, query):
        """Whether the anime's names match the query (or its typo-fixed version) on their own."""
        for text in dict.fromkeys((query, self._corrected(query))):
            if self._score(text, text.split(), text.replace(" ", ""), self._names_of(anime)):
                return True
        return False

    def search(self, text, ignore=()):
        """Up to RESULTS anime matching the text, best first.

        ignore: words that can't find an anime on their own (Safe Bet's category words). They still count
        towards the order, but every result must also match the rest of the text, which needs 3+ letters.
        """
        query = normalize(text)
        if not query:
            return []
        if ignore:
            rest = " ".join(word for word in query.split() if not category_word(word, ignore))
            if len(rest.replace(" ", "")) < 3:
                return []
            self._index()
            return [anime for anime in self._search(query) if self._matches(anime, rest)]
        return self._search(query)

    def _search(self, query):
        found = self._local(query)
        if len(found) < REMOTE_BELOW:
            corrected = self._corrected(query)
            if corrected != query:
                found += [anime for anime in self._local(corrected) if anime not in found]
        if len(found) < REMOTE_BELOW and len(query) >= 3:
            found += [anime for anime in self._anilist(query) if anime not in found]
        return self._limit_results(found)

    def search_specific(self, text):
        """Exact titles and aliases, or a specific partial title identifying a single franchise.

        Used for Safe Bet's letter prompts, where broad browsing would give answers away. Check ambiguity
        against the complete local catalogue before applying the normal result limit.
        """
        query = normalize(text)
        if not query:
            return []
        exact, partial = [], []
        long_enough = len(query.replace(" ", "")) >= 4
        for anime, names in self._index():
            if not self._visible(anime):
                continue
            if any(name == query for name, _words, _initials in names):
                exact.append(anime)
            elif long_enough and any(name.startswith(query) or f" {query}" in name for name, _words, _initials in names):
                partial.append(anime)
        if exact:
            exact.sort(key=lambda anime: -anime.members)
            franchises = {anime.franchise for anime in exact}
            related = [anime for anime in partial if anime.franchise in franchises] if len(franchises) == 1 else []
            found = exact + sorted(related, key=lambda anime: -anime.members)
        elif len({anime.franchise for anime in partial}) == 1:
            found = sorted(partial, key=lambda anime: -anime.members)
        else:
            return []
        return self._limit_results(found)

    def _limit_results(self, found):
        results, per = [], {}
        for anime in found:
            if not self._visible(anime):
                continue
            if per.get(anime.franchise, 0) < PER_FRANCHISE:
                per[anime.franchise] = per.get(anime.franchise, 0) + 1
                results.append(anime)
            if len(results) == RESULTS:
                break
        return results

    def _anilist(self, query):
        """AniList's matches (never adult ones): an anime in the metadata comes back as that one."""
        import requests

        with self._lock:
            if query in self._remote_cache:
                self._remote_cache.move_to_end(query)
                return self._remote_cache[query]
            now = time.monotonic()
            if now - self._remote_at < REMOTE_GAP:
                return []           # asked a moment ago; the next keystroke will ask again
            self._remote_at = now
        try:
            response = requests.post(ANILIST_URL, json={"query": ANILIST_QUERY, "variables": {"search": query}},
                                     timeout=REMOTE_TIMEOUT)
            media = response.json()["data"]["Page"]["media"] if response.status_code == 200 else None
        except Exception:
            log_exception("Majority: AniList search failed")
            return []
        if media is None:
            return []
        results = self._from_anilist(media)
        with self._lock:
            for anime in results:
                if anime.id.startswith("al:"):
                    self._remote[anime.id] = anime
            self._remote_cache[query] = results
            while len(self._remote_cache) > 200:
                self._remote_cache.popitem(last=False)
        return results

    def _from_anilist(self, media):
        """AniList's results as answers. One in the metadata comes back as that one; one only AniList knows joins
        the franchise of a prequel, sequel or parent that's in the metadata (or stands alone). Seasons that haven't
        aired are left out: they're announcements, with no episodes or themes yet."""
        self._index()
        results = []
        for item in media:
            if item.get("status") in UNAIRED:
                continue
            local = self._by_id.get(f"mal:{item.get('idMal')}") if item.get("idMal") else None
            if local is not None:
                results.append(local)
                continue
            titles = item.get("title") or {}
            title = titles.get("english") or titles.get("romaji")
            cover = (item.get("coverImage") or {}).get("large")
            if not title or not cover or not item.get("id"):
                continue
            franchise = f"al:{item['id']}"
            for edge in ((item.get("relations") or {}).get("edges") or ()):
                node = edge.get("node") or {}
                related = self._by_id.get(f"mal:{node.get('idMal')}") if node.get("idMal") else None
                if edge.get("relationType") in RELATED and node.get("type") == "ANIME" and related is not None:
                    franchise = related.franchise
                    break
            romaji = titles.get("romaji") or ""
            results.append(Anime(f"al:{item['id']}", title, cover, franchise, _int(item.get("seasonYear")),
                                 str(item.get("format") or "").replace("_", " ").title(), _int(item.get("popularity")),
                                 romaji if romaji != title else ""))
        return results


def category_word(word, ignore):
    """Whether a typed word is (or is on its way to, or a slip of) one of the ignored words: a start of one, one
    of 4+ letters with an ending ("swords", "working"), 3+ letters from inside one, or 4+ letters very like one."""
    for banned in ignore:
        if banned.startswith(word) or (len(banned) >= 4 and word.startswith(banned)):
            return True
        if len(word) >= 3 and word in banned:
            return True
        if len(word) >= 4 and difflib.SequenceMatcher(None, word, banned).ratio() >= CATEGORY_LIKE:
            return True
    return False


def _lower_bound(words, prefix):
    """Index of the first word >= prefix in a sorted list."""
    low, high = 0, len(words)
    while low < high:
        middle = (low + high) // 2
        if words[middle] < prefix:
            low = middle + 1
        else:
            high = middle
    return low


def result_view(anime):
    """A search result for the player page."""
    return {"id": anime.id, "title": anime.title, "cover": anime.cover, "year": anime.year, "kind": anime.kind,
            "alt": anime.alt}


CATALOG = Catalog()
