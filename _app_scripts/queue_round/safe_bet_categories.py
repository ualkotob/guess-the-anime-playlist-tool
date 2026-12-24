"""Safe Bet's categories: reading the list, which anime fit each one, and which three to offer the namer.

The hand-written categories are plain text in safe_bet_category_list.py; studio and theme-artist categories are
made from the metadata (any studio or artist with enough well-known anime). An answer counts when any season or
spin-off of the show fits (its franchise, as the answer search groups them). Release dates, title initials, types
and low scores check the very anime named. Tags count at any rank for answers, but a category is only offered when enough
well-known anime have it clearly (ranked 60%+, no spoiler), so the reveal's examples are good ones.

Every offer has an easy one: a category the list marks easy (one most players can name plenty for, such as
isekai or sports anime) that enough well-known anime fit. The other two are of different kinds: tags and genres,
data, years, title letters, studios and theme artists.
"""

from collections import defaultdict
from dataclasses import dataclass, field, replace
import datetime
import random
import re

from _app_scripts.queue_round import majority_search


TAG_RANK = 60               # a tag counts towards offering a category when AniList ranks it this much (no spoiler)
WELL_KNOWN = 100_000        # MAL members that make an anime well known
RECENT_KNOWN = 20_000       # ...for the latest season, which hasn't had long to gather them
OFFER_MINIMUM = 8           # well-known franchises a category needs before it's offered
LETTER_MINIMUM = 30         # a title letter needs enough familiar answers for the restricted search
GENERATED_MINIMUM = 8       # ...and a studio or artist needs, to get a category of its own
EASY_KNOWN = 30            # well-known franchises a category marked easy needs, to be offered as the easy one
OFFERS = 3
THEME = "theme"             # the tags-and-genres kind: every offer has one
KINDS = (THEME, "data", "year", "letter", "studio", "artist")
SECTION_KINDS = {"data": "data", "years": "year", "letters": "letter"}      # other sections are tags and genres
RULE_KINDS = ("tag", "genre", "theme", "demographic", "studio", "artist", "source", "type", "episodes", "score",
              "popular", "years", "year", "season", "letter")
ENTRY_KINDS = ("type", "years", "year", "season", "letter")     # these check the anime named (so does a score under)
HIDDEN_KINDS = ("years", "year", "season", "type")     # the search hides the year and kind for these
SEASONS = ("winter", "spring", "summer", "fall")
SEASON_SETTLED = 30         # days into a season before it's "the latest season" (until then, the one before)
EXAMPLES = 6                # best-known fitting anime the reveal can show


def title_initial(title):
    return majority_search.normalize(title)[:1]


@dataclass(frozen=True)
class Category:
    text: str
    kind: str               # offers are of different kinds
    rule: tuple = ()        # alternatives, each a tuple of must-haves (kind, value)
    words: tuple = ()       # normalized words the namer's search won't find anime by on their own
    known: int = 0          # well-known franchises that fit (set when the pool is built)
    easy: bool = False      # most players can name plenty: every offer has one (kept when the pool is built
                            # only if enough well-known anime fit)

    @property
    def key(self):
        """Its identity in the playlist's history: its words, ignoring case and spacing."""
        return " ".join(self.text.casefold().split())

    @property
    def hide(self):
        """Whether the search hides the year and kind (they'd give the answers away)."""
        return any(kind in HIDDEN_KINDS for alternative in self.rule for kind, _value in alternative)

    @property
    def per_entry(self):
        """Whether it checks the anime named rather than its franchise."""
        return any(kind in ENTRY_KINDS or (kind == "score" and value.endswith("-"))
                   for alternative in self.rule for kind, value in alternative)

    @property
    def specific_search(self):
        """Title initials require a search identifying a particular anime or franchise."""
        return any(kind == "letter" for alternative in self.rule for kind, _value in alternative)

    def answer_title(self, anime):
        """Show the title that satisfies a letter prompt on accepted answers and examples."""
        letters = {value for alternative in self.rule for kind, value in alternative if kind == "letter"}
        if letters and title_initial(anime.title) not in letters and title_initial(anime.alt) in letters:
            return anime.alt
        return anime.title


# ── the list ─────────────────────────────────────────────────────────────
def _parse_rule(text, line_number):
    alternatives = []
    for alternative in text.split(";"):
        musts = []
        for must in alternative.split("&"):
            kind, sep, value = must.partition(":")
            kind, value = kind.strip().casefold(), value.strip().casefold()
            if not sep or kind not in RULE_KINDS or not value:
                raise ValueError(f"Safe Bet category line {line_number}: can't read “{must.strip()}”")
            if ((kind == "episodes" and not re.fullmatch(r"\d+\+", value))
                    or (kind == "score" and not re.fullmatch(r"\d+(\.\d+)?[+-]", value))
                    or (kind == "popular" and not value.isdigit())
                    or (kind == "years" and not re.fullmatch(r"(\d{4})?-(\d{4})?", value))
                    or (kind == "year" and value not in ("last", "this"))
                    or (kind == "season" and value != "latest")
                    or (kind == "letter" and not re.fullmatch(r"[a-z]", value))):
                raise ValueError(f"Safe Bet category line {line_number}: “{must.strip()}” isn't a value it takes")
            musts.append((kind, value))
        alternatives.append(tuple(musts))
    return tuple(alternatives)


def parse(text):
    """The categories in the list's text, in order; a line that can't be read raises ValueError."""
    categories, section, seen = [], "", set()
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip().casefold()
            continue
        words, sep, rest = line.partition("|")
        easy = words.startswith("*")
        words = " ".join(words.removeprefix("*").split())
        rule, _sep, giveaways = rest.partition("|")
        if not words or not sep:
            raise ValueError(f"Safe Bet category line {number}: a category needs a rule after a |")
        category = Category(words, SECTION_KINDS.get(section, THEME), _parse_rule(rule, number),
                            tuple(dict.fromkeys(word for word in majority_search.normalize(giveaways).split())),
                            easy=easy)
        if category.key not in seen:
            seen.add(category.key)
            categories.append(category)
    return categories


def load_categories():
    from _app_scripts.queue_round.safe_bet_category_list import CATEGORIES
    return parse(CATEGORIES)


def latest_season(today):
    """(season, year) of the latest season: the current one once it's about a month old, else the one before."""
    quarter = (today.month - 1) // 3
    start = datetime.date(today.year, quarter * 3 + 1, 1)
    if (today - start).days < SEASON_SETTLED:
        quarter -= 1
        if quarter < 0:
            return SEASONS[3], today.year - 1
    return SEASONS[quarter], today.year


def dated(category, today):
    """A category with its dates filled in: {year}, {last year}, {season}, and the rule's year: and season:."""
    season, season_year = latest_season(today)
    text = (category.text.replace("{year}", str(today.year)).replace("{last year}", str(today.year - 1))
            .replace("{season}", f"{season.title()} {season_year}"))
    rule = tuple(tuple(("years", f"{today.year - (value == 'last')}-{today.year - (value == 'last')}")
                       if kind == "year" else ("season", f"{season} {season_year}") if kind == "season"
                       else (kind, value) for kind, value in alternative) for alternative in category.rule)
    return replace(category, text=text, rule=rule)


# ── which anime fit ──────────────────────────────────────────────────────
@dataclass
class Entry:
    anime: object           # the answer search's Anime
    members: int = 0
    year: int = 0
    score: float = 0.0
    popularity: int = 0
    episodes: int = 0
    facets: set = field(default_factory=set)       # (kind, value): what answers can match (tags at any rank)
    clear: set = field(default_factory=set)        # ...the tags it has clearly, for offering and the examples


def _number(value, kind=int):
    try:
        return kind(str(value).replace(",", ""))
    except (TypeError, ValueError):
        return kind(0)


def entry_of(anime, mal_data, anilist_data=None):
    """An anime's facts for the categories, from its MAL and AniList details."""
    release_year = majority_search._year({"aired": mal_data.get("aired"), "release": mal_data.get("release")}) or anime.year
    entry = Entry(anime, anime.members, release_year, _number(mal_data.get("score"), float),
                  _number(mal_data.get("popularity")), _number(mal_data.get("episodes")))
    found = set()
    for kind, name in (("genre", "genres"), ("theme", "themes"), ("demographic", "demographics"),
                       ("studio", "studios")):
        for value in mal_data.get(name) or ():
            found.add((kind, str(value).casefold()))
    for value in (anilist_data or {}).get("genres") or ():
        found.add(("genre", str(value).casefold()))
    for kind in ("source", "type"):
        if mal_data.get(kind):
            found.add((kind, str(mal_data[kind]).casefold()))
    if mal_data.get("season"):
        found.add(("season", " ".join(str(mal_data["season"]).casefold().split())))
    for title in (anime.title, anime.alt):
        initial = title_initial(title)
        if "a" <= initial <= "z":
            found.add(("letter", initial))
    for song in mal_data.get("songs") or ():
        if isinstance(song, dict) and str(song.get("type") or "").upper() in ("OP", "ED"):
            for artist in song.get("artist") or ():
                found.add(("artist", str(artist).casefold()))
    clear = set(found)
    for tag in (anilist_data or {}).get("tags") or ():
        if isinstance(tag, dict) and tag.get("name"):
            found.add(("tag", str(tag["name"]).casefold()))
            if not tag.get("spoiler") and (tag.get("rank") or 0) >= TAG_RANK:
                clear.add(("tag", str(tag["name"]).casefold()))
    entry.facets, entry.clear = found, clear
    return entry


def _numeric(entry, kind, value):
    if kind == "episodes":
        return entry.episodes >= int(value[:-1])
    if kind == "score":
        limit = float(value[:-1])
        return entry.score >= limit if value.endswith("+") else 0 < entry.score < limit
    if kind == "popular":
        return 0 < entry.popularity <= int(value)
    if kind == "years":
        low, high = value.split("-")
        return bool(entry.year) and int(low or 0) <= entry.year <= int(high or 9999)
    return None


def entry_fits(category, entry, clear=False):
    """Whether one anime fits the category (clear: only by the tags it clearly has)."""
    facets = entry.clear if clear else entry.facets
    for alternative in category.rule:
        if all(found if (found := _numeric(entry, kind, value)) is not None else (kind, value) in facets
               for kind, value in alternative):
            return True
    return False


class Index:
    """Every anime the answer search knows from the metadata, with its facts, by franchise."""

    def __init__(self, entries):
        self.entries = {entry.anime.id: entry for entry in entries}
        self.franchises = defaultdict(list)
        for entry in entries:
            self.franchises[entry.anime.franchise].append(entry)

    @classmethod
    def build(cls, catalog=None):
        """From the metadata (on a worker thread): every anime the answer search can give."""
        from core.game_state import state

        catalog = catalog or majority_search.CATALOG
        anilist = {str(data.get("mal_id")): data for data in state.metadata.anilist_metadata.values()
                   if isinstance(data, dict) and data.get("mal_id")}
        entries = []
        for anime, _names in catalog._index():
            mal = anime.id.removeprefix("mal:")
            data = state.metadata.anime_metadata.get(mal)
            if isinstance(data, dict) and catalog._visible(anime):
                entries.append(entry_of(anime, data, anilist.get(mal)))
        return cls(entries)

    def fits(self, category, anime):
        """Whether an answer fits: True or False, or None when it can't be checked (an anime only AniList
        knows, standing alone or asked about by itself)."""
        if category.per_entry:
            entry = self.entries.get(anime.id)
            return entry_fits(category, entry) if self.checkable(category, anime) else None
        members = self.franchises.get(anime.franchise)
        if not members:
            return None
        return any(entry_fits(category, entry) for entry in members)

    def checkable(self, category, anime):
        if not category.per_entry:
            return bool(self.franchises.get(anime.franchise))
        entry = self.entries.get(anime.id)
        if entry is None:
            return False
        kinds = {kind for alternative in category.rule for kind, _value in alternative}
        if kinds.intersection({"year", "years", "season"}) and not entry.year:
            return False
        if "season" in kinds and not any(kind == "season" for kind, _value in entry.facets):
            return False
        return True

    def known(self, category, minimum=WELL_KNOWN):
        """How many well-known franchises clearly fit."""
        return sum(any(entry.members >= minimum and entry_fits(category, entry, clear=True) for entry in members)
                   for members in self.franchises.values())

    def examples(self, category, skip=(), count=EXAMPLES):
        """The best-known anime that clearly fit, one per franchise, leaving out the franchises in skip."""
        best = {}
        for franchise, members in self.franchises.items():
            if franchise in skip:
                continue
            for entry in members:
                if entry_fits(category, entry, clear=True) and (
                        franchise not in best or entry.members > best[franchise].members):
                    best[franchise] = entry
        return [entry.anime for entry in sorted(best.values(), key=lambda entry: -entry.members)[:count]]

    def generated(self, minimum=GENERATED_MINIMUM):
        """Studio and theme-artist categories: any with enough well-known franchises."""
        found = {"studio": defaultdict(set), "artist": defaultdict(set)}
        for franchise, members in self.franchises.items():
            for entry in members:
                if entry.members < WELL_KNOWN:
                    continue
                for kind, value in entry.facets:
                    if kind in found:
                        found[kind][value].add(franchise)
        spelled = self._spellings()
        categories = []
        for kind, values in found.items():
            for value, franchises in sorted(values.items()):
                if len(franchises) < minimum:
                    continue
                name = spelled.get((kind, value), value)
                text = f"Anime animated by {name}" if kind == "studio" else f"Anime with a theme song by {name}"
                categories.append(Category(text, kind, (((kind, value),),)))
        return categories

    def _spellings(self):
        """(kind, casefolded name) -> the name as the metadata spells it, for studios and artists."""
        from core.game_state import state

        spelled = {}
        for entry in self.entries.values():
            data = state.metadata.anime_metadata.get(entry.anime.id.removeprefix("mal:")) or {}
            for studio in data.get("studios") or ():
                spelled.setdefault(("studio", str(studio).casefold()), str(studio))
            for song in data.get("songs") or ():
                if isinstance(song, dict):
                    for artist in song.get("artist") or ():
                        spelled.setdefault(("artist", str(artist).casefold()), str(artist))
        return spelled


# ── offering ─────────────────────────────────────────────────────────────
@dataclass
class Pool:
    """The categories a game offers from, and the index that checks answers against them."""
    categories: list
    index: Index
    past: dict = field(default_factory=dict)        # category key -> age in the playlist's history (1 latest)
    rng: random.Random = field(default_factory=random.Random)

    def __post_init__(self):
        self.offered = set()        # offered this game: not offered again until its kind runs out

    def __len__(self):
        return len(self.categories)

    def _freshest(self, wanted, taken):
        """The freshest category that wanted(category) picks out, of those not in taken."""
        candidates = [category for category in self.categories if wanted(category) and category.key not in taken]
        fresh = [category for category in candidates if category.key not in self.offered]
        if not fresh:       # a long game has offered every one of these: they come round again
            self.offered.difference_update(category.key for category in candidates)
            fresh = candidates
        if not fresh:
            return None
        self.rng.shuffle(fresh)
        # Never played on this playlist first, then the longest ago.
        fresh.sort(key=lambda category: self.past.get(category.key, float("inf")), reverse=True)
        return fresh[0]

    def offer(self, count=OFFERS, avoid=()):
        """Up to count categories: an easy one, then the rest of different kinds, with a tag or genre among
        them if the easy one isn't one (more tags and genres when there aren't enough kinds). The easy ones
        and the rest go round apart, so the harder tags still come up. None of avoid (keys): a re-roll's old
        ones."""
        chosen = []
        avoid = set(avoid)

        def add(wanted):
            category = self._freshest(wanted, avoid | {category.key for category in chosen})
            if category is not None:
                chosen.append(category)
            return category

        easy = add(lambda category: category.easy)
        kinds = [kind for kind in KINDS if kind != getattr(easy, "kind", THEME) or kind == THEME]
        kinds = [kind for kind in kinds if any(c.kind == kind and not c.easy for c in self.categories)]
        self.rng.shuffle(kinds)
        if THEME in kinds and getattr(easy, "kind", None) != THEME:
            kinds.remove(THEME)
            kinds.insert(0, THEME)
        for kind in kinds[:count - len(chosen)]:
            add(lambda category, kind=kind: category.kind == kind and not category.easy)
        while len(chosen) < count and add(lambda category: category.kind == THEME and not category.easy):
            pass
        while len(chosen) < count and add(lambda category: category.kind == THEME):
            pass
        self.rng.shuffle(chosen)
        self.offered.update(category.key for category in chosen)
        return chosen

    # Answers, through the index.
    def fits(self, category, anime):
        return self.index.fits(category, anime)

    def checkable(self, category, anime):
        return self.index.checkable(category, anime)

    def examples(self, category, skip=(), count=EXAMPLES):
        return self.index.examples(category, skip, count)


def build_pool(today=None, past=None, catalog=None, index=None):
    """Every category that enough well-known anime fit, with its count (on a worker thread)."""
    today = today or datetime.date.today()
    index = index or Index.build(catalog)
    categories = []
    for category in [dated(category, today) for category in load_categories()] + index.generated():
        recent = any(kind == "season" for alternative in category.rule for kind, _value in alternative)
        known = index.known(category, RECENT_KNOWN if recent else WELL_KNOWN)
        minimum = LETTER_MINIMUM if category.specific_search else OFFER_MINIMUM
        if known >= minimum:
            categories.append(replace(category, known=known, easy=category.easy and known >= EASY_KNOWN))
    return Pool(categories, index, dict(past or {}))
