"""Cash Out's categories and decks.

The anime come from the whole collection, not just the playlist (as Majority's answers do): every TV series, film,
OVA, ONA or special with cover art, a title and a theme to play. Anything MAL rates Hentai or Erotica is left out
unless the playlist itself has it.

A category is a fact the metadata knows: the year it aired, a MAL score cut-off, how it started (manga, light novel,
original, game), its studio, or how long it ran. Each round's deck is a set number of anime that fit the category
and a set number that don't, shuffled, with nothing rigged: chance decides how far the round goes.

The ones that don't fit are meant to be hard to spot:
  - the year and score categories only deal anime close to the line (a couple of years off, a few tenths of a
    score), on both sides of it;
  - every misfit is matched to a fitting anime in the deck: the same popularity group, aired within a few years,
    sharing a genre and its format where it can.
The fitting ones take the popularity groups in turn (well known, middling, obscure), so a deck is a mix, each the
freshest from a franchise not dealt yet this game. An anime whose title gives the category away (a year in its
title for a year category, the studio's name for a studio) is never dealt for it.
"""

from collections import Counter
from dataclasses import dataclass, field
import math
import re


ANIME_TYPES = {"tv", "movie", "ova", "ona", "special", "tv special"}
BLOCKED_GENRES = {"hentai", "erotica"}
TIERS = 3                   # popularity groups: 0 well known, 1 middling, 2 obscure
MIN_FITS = 30               # franchises that must fit a category (and as many that don't) for it to be dealt
YEAR_SPREAD = 2             # a year category deals anime up to this many years either side of its year
ERA_SPREAD = 5              # an "or later" / "before" category: this many years either side of its line
SCORE_SPREAD = 0.6          # a score category: this far either side of its cut-off
LOOKALIKE_YEARS = 3         # a misfit's year within this many of the fitting anime it's matched to
VALUES = (1, 2, 3, 4, 5, 5, 7, 7, 9, 11, 11, 13, 14, 15, 17)    # coins on the covers, as Incan Gold's treasure

MANGA = {"manga", "4-koma manga", "web manga"}
NOVEL = {"light novel", "novel", "web novel"}
GAME = {"game", "visual novel", "card game"}
SOURCES = {"manga": "manga", "novel": "light novel / novel", "original": "original", "game": "game / visual novel"}
SOURCE_TITLES = {"manga": "ADAPTED FROM A MANGA", "novel": "BASED ON A LIGHT NOVEL OR NOVEL",
                 "original": "AN ORIGINAL ANIME", "game": "BASED ON A GAME OR VISUAL NOVEL"}
SOURCE_RULES = {"manga": "MAL lists its source as a manga (web manga and 4-koma too).",
                "novel": "MAL lists its source as a light novel, novel or web novel.",
                "original": "MAL lists it as an original: not adapted from anything.",
                "game": "MAL lists its source as a video game, visual novel or card game."}
# Studios a room might recognise, with work across the years (MAL's spelling).
# Studios with fewer franchises than MIN_FITS (Kyoto Animation, ufotable, Trigger...) would deal the same few
# anime every game, so the collection leaves them out.
STUDIOS = ("Madhouse", "Sunrise", "J.C.Staff", "Toei Animation", "Production I.G", "A-1 Pictures", "Bones",
           "Kyoto Animation", "Shaft", "MAPPA", "P.A. Works", "Doga Kobo", "Wit Studio", "Studio Pierrot",
           "CloverWorks", "SILVER LINK.", "feel.", "Brain's Base", "Studio Deen", "TMS Entertainment", "Gonzo",
           "Xebec", "Satelight", "LIDENFILMS", "Tatsunoko Production", "OLM", "Shin-Ei Animation", "AIC", "Zexcs")
ERA_LINES = (2000, 2005, 2010, 2015, 2020)
SCORE_LINES = (6.5, 7.0, 7.5, 8.0)
GROUPS = ("year", "era", "score", "source", "studio", "episodes")   # a round's category kind, each in turn
YEAR_IN_TITLE = re.compile(r"(?<!\d)(?:19|20)\d\d(?!\d)")


@dataclass(frozen=True)
class Card:
    id: str                 # "mal:<id>": the playlist history's key for it too
    title: str
    cover: str
    franchise: str
    tier: int = 2
    year: int = 0
    score: float = 0.0      # MAL score; 0 for none
    episodes: int = 0       # 0 for unknown
    kind: str = ""          # TV, Movie, OVA...
    source: str = ""        # "manga", "novel", "original", "game", or "" for anything else
    studios: tuple = ()
    genres: frozenset = frozenset()
    names: tuple = ()       # every title it goes by, to keep ones that give a category away out of its deck
    tracks: tuple = ()
    metadata_entry: str | None = None


@dataclass(frozen=True)
class Category:
    key: str                # for the playlist's history: "year:2016"
    group: str              # one of GROUPS
    kind: str               # year, since, before, score_up, score_down, long, short, source, studio
    value: object = None
    title: str = ""         # on the screen's header: "AIRED IN 2016"
    rule: str = ""          # one line saying exactly what fits

    def test(self, card):
        """True if the card fits, False if it doesn't, None if it isn't dealt for this category at all."""
        kind, value = self.kind, self.value
        if kind == "year":
            if not card.year or abs(card.year - value) > YEAR_SPREAD:
                return None
            return card.year == value
        if kind in ("since", "before"):
            if not card.year or not value - ERA_SPREAD <= card.year < value + ERA_SPREAD:
                return None
            return (card.year >= value) == (kind == "since")
        if kind in ("score_up", "score_down"):
            if not card.score or not value - SCORE_SPREAD <= card.score < value + SCORE_SPREAD:
                return None
            return (card.score >= value) == (kind == "score_up")
        if kind in ("long", "short"):
            if card.kind != "TV" or not 10 <= card.episodes <= 26:
                return None
            return (card.episodes > 13) == (kind == "long")
        if kind == "source":
            return card.source == value if card.source else None
        if kind == "studio":
            return value in card.studios if card.studios else None
        return None

    def gives_away(self, card):
        """Whether one of its titles tells the room the answer."""
        if self.group in ("year", "era"):
            return any(YEAR_IN_TITLE.search(name) for name in card.names)
        if self.kind == "studio":
            word = _plain(self.value)
            return bool(word) and any(word in _plain(name) for name in card.names)
        return False

    def fact(self, card):
        """What the verdict shows about the card for this category, in sentence case (the screen shows it in
        capitals; the player page as it is, so studio names keep MAL's spelling)."""
        if self.group in ("year", "era"):
            return f"Aired {card.year}"
        if self.group == "score":
            return f"MAL score {card.score:.2f}"
        if self.group == "episodes":
            return f"{card.episodes} episodes"
        if self.group == "source":
            return f"Source: {SOURCES.get(card.source, 'other')}"
        if self.group == "studio":
            return "Made by " + ", ".join(studio.rstrip(".") for studio in card.studios[:2])
        return ""


def _plain(text):
    return re.sub(r"[^0-9a-z]+", "", str(text).casefold())


def categories():
    """Every category there is, before the collection decides which have enough anime."""
    found = []
    for year in range(1990, 2031):
        found.append(Category(f"year:{year}", "year", "year", year, f"AIRED IN {year}",
                              f"It first aired in {year} (a film: came out in {year})."))
    for line in ERA_LINES:
        found.append(Category(f"since:{line}", "era", "since", line, f"AIRED IN {line} OR LATER",
                              f"It first aired in {line} or any year after."))
        found.append(Category(f"before:{line}", "era", "before", line, f"AIRED BEFORE {line}",
                              f"It first aired in {line - 1} or earlier."))
    for line in SCORE_LINES:
        found.append(Category(f"score_up:{line}", "score", "score_up", line, f"MAL SCORE {line:.1f} OR HIGHER",
                              f"Its score on MyAnimeList is {line:.2f} or higher."))
        found.append(Category(f"score_down:{line}", "score", "score_down", line, f"MAL SCORE UNDER {line:.1f}",
                              f"Its score on MyAnimeList is under {line:.2f}."))
    found.append(Category("long", "episodes", "long", None, "MORE THAN 13 EPISODES",
                          "A TV series that ran for 14 episodes or more."))
    found.append(Category("short", "episodes", "short", None, "13 EPISODES OR FEWER",
                          "A TV series that ran for 13 episodes or fewer."))
    for source, title in SOURCE_TITLES.items():
        found.append(Category(f"source:{source}", "source", "source", source, title, SOURCE_RULES[source]))
    for studio in STUDIOS:
        found.append(Category(f"studio:{studio}", "studio", "studio", studio,
                              f"MADE BY {studio.rstrip('.').upper()}",
                              f"{studio.rstrip('.')} is one of the studios MAL lists for it."))
    return found


class Pool:
    """The collection's anime that can be dealt, and the categories they make good decks for."""

    def __init__(self, cards, need=MIN_FITS):
        self.cards = list(cards)
        self.by_id = {card.id: card for card in self.cards}
        self.categories = []
        for category in categories():
            fits, misses = set(), set()
            for card in self.cards:
                verdict = category.test(card)
                if verdict is None or category.gives_away(card):
                    continue
                (fits if verdict else misses).add(card.franchise)
            if len(fits) >= need and len(misses) >= need:
                self.categories.append(category)

    def __len__(self):
        return len(self.cards)


@dataclass
class Deal:
    """A round's deck: (card id, coins, fits) in the order they turn up."""
    category: Category
    covers: list = field(default_factory=list)


def _freshest(cards, rng, ages):
    """A random one of the cards used longest ago on this playlist (never used counts as longest)."""
    best = max(ages.get(card.id, math.inf) for card in cards)
    return rng.choice([card for card in cards if ages.get(card.id, math.inf) == best])


def _take_fits(fits, count, taken, rng, ages):
    """count fitting anime, one per franchise, from whichever popularity group the deck has fewest of so far."""
    chosen = []
    by_tier = {tier: [card for card in fits if card.tier == tier] for tier in range(TIERS)}
    while len(chosen) < count:
        counts = Counter(card.tier for card in chosen)
        order = sorted(range(TIERS), key=lambda tier: (counts[tier], tier))
        pick = None
        for tier in order:
            left = [card for card in by_tier[tier] if card.franchise not in taken]
            if left:
                pick = _freshest(left, rng, ages)
                break
        if pick is None:
            break
        chosen.append(pick)
        taken.add(pick.franchise)
    return chosen


def _lookalike(model, misses, taken, rng, ages):
    """A misfit as like the fitting anime as the collection has: the same popularity group, a near year, a shared
    genre and format; each loosened in turn when nothing is left."""
    left = [card for card in misses if card.franchise not in taken]
    if not left:
        return None
    tests = (
        lambda card: card.tier == model.tier and _near(card, model) and card.genres & model.genres
        and card.kind == model.kind,
        lambda card: card.tier == model.tier and _near(card, model) and card.genres & model.genres,
        lambda card: card.tier == model.tier and _near(card, model),
        lambda card: card.tier == model.tier,
        lambda card: True,
    )
    for test in tests:
        found = [card for card in left if test(card)]
        if found:
            return _freshest(found, rng, ages)
    return None


def _near(card, model):
    return bool(card.year and model.year) and abs(card.year - model.year) <= LOOKALIKE_YEARS


def deal(pool, category, fits_count, hazards_count, rng, dealt=(), ages=None):
    """A shuffled deck for the category. dealt: franchises already used this game, kept out while enough others are
    left. Each cover carries coins from VALUES, whether it fits or not, so the coins never give it away."""
    ages = ages or {}
    fits, misses = [], []
    for card in pool.cards:
        verdict = category.test(card)
        if verdict is None or category.gives_away(card):
            continue
        (fits if verdict else misses).append(card)
    for blocked in (set(dealt), set()):     # a game long enough to use most of them: everything back in
        taken = set(blocked)
        chosen = _take_fits(fits, fits_count, taken, rng, ages)
        models = list(chosen)
        rng.shuffle(models)
        hazards = []
        for index in range(hazards_count):
            if not models:
                break
            card = _lookalike(models[index % len(models)], misses, taken, rng, ages)
            if card is None:
                break
            hazards.append(card)
            taken.add(card.franchise)
        if len(chosen) == fits_count and len(hazards) == hazards_count:
            break
    values = list(VALUES) * math.ceil((len(chosen) + len(hazards)) / len(VALUES))
    rng.shuffle(values)
    covers = [(card.id, True) for card in chosen] + [(card.id, False) for card in hazards]
    rng.shuffle(covers)
    return Deal(category, [(card_id, values[index], fits) for index, (card_id, fits) in enumerate(covers)])


# ── the collection ────────────────────────────────────────────────────────
def _int(value):
    try:
        return int(str(value).replace(",", ""))
    except (TypeError, ValueError):
        return 0


def _float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _year(data):
    match = YEAR_IN_TITLE.search(str(data.get("season") or data.get("aired") or ""))
    return int(match.group()) if match else 0


def _source(data):
    source = str(data.get("source") or "").casefold()
    if source in MANGA:
        return "manga"
    if source in NOVEL:
        return "novel"
    if source in GAME:
        return "game"
    return "original" if source == "original" else ""


def card_from(key, data, tier, tracks):
    """A Card for one anime in the metadata, or None if it can't be dealt."""
    from _app_scripts.file.metadata import metadata_display

    title = metadata_display.get_display_title(data)
    cover = data.get("cover")
    if title == "No Title Found" or not isinstance(cover, str) or not cover.startswith(("https://", "http://")):
        return None
    series = [str(name).casefold().strip() for name in metadata_display.series_list(data, fallback_title=False)]
    series = [name for name in series if name not in ("", "n/a", "none", "unknown")]
    names = tuple(dict.fromkeys(str(name) for name in (title, data.get("title"), data.get("eng_title"),
                                                       *(data.get("synonyms") or ())) if name))
    return Card(f"mal:{key}", title, cover, f"series:{series[0]}" if series else f"mal:{key}", tier, _year(data),
                _float(data.get("score")), _int(data.get("episodes")), str(data.get("type") or ""), _source(data),
                tuple(str(studio) for studio in data.get("studios") or ()),
                frozenset(str(genre) for genre in data.get("genres") or ()), names, tracks,
                tracks[0] if tracks else None)


def collection(anime_metadata, allowed, ranges, themes_of):
    """The cards for every anime in the collection that can be dealt: the right kind, art, a title and a theme, and
    not Hentai or Erotica unless allowed (the playlist has it)."""
    from _app_scripts.queue_round.party_session import tier_of

    cards = []
    for key, data in list(anime_metadata.items()):
        if not isinstance(data, dict) or str(data.get("type") or "").casefold() not in ANIME_TYPES:
            continue
        if ({str(genre).casefold() for genre in data.get("genres") or ()} & BLOCKED_GENRES
                and f"mal:{key}" not in allowed):
            continue
        tracks = themes_of(key)
        if not tracks:
            continue
        card = card_from(key, data, tier_of(data, ranges), tracks)
        if card is not None:
            cards.append(card)
    return cards
