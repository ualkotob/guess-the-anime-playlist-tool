"""Overlap's rules: the curated lists each ring draws its hidden rule from, and how each one judges an anime.

Three rule types, each with Easy, Medium and Hard lists (docs/overlap-design.md has the widths on the main playlist):
- title rules read the title as shown: words are runs of characters between spaces, letters are A–Z with accents
  ignored, and Y counts as a consonant;
- year rules read the year it started airing;
- tag rules read its strong tags (genres, and AniList tags ranked 60+ that aren't spoilers, as Bingo reads them), and
  MyAnimeList's demographic (Shounen, Seinen...), which marks far more anime than AniList's tags do.
  "X or Y" is a themed pair: either tag fits.

Each game measures the lists on its own playlist (in_play): a rule on too few or too many of its anime sits out, and so
does one that almost always agrees with an earlier rule in its list, since the board could never tell them apart.
"""

from dataclasses import dataclass, field
import itertools
import re
import unicodedata


KINDS = ("title", "year", "tag")
KIND_NAMES = {"title": "Title", "year": "Year", "tag": "Tag"}
LEVELS = ("Easy", "Medium", "Hard")
MIN_SHARE = .08             # a rule needs at least this share of the playlist's anime...
MAX_SHARE = .85             # ...and at most this
TWIN = .06                  # two rules in a list that disagree on less than this share can't be told apart
MIN_RULES = 3               # a list with fewer rules in play isn't used: the nearest difficulty plays instead
VOWELS = "aeiou"


@dataclass(frozen=True)
class Rule:
    kind: str               # title, year or tag
    level: int              # 0 Easy, 1 Medium, 2 Hard
    text: str               # what it says on the page and the screen
    test: object = field(compare=False, repr=False)     # the anime's own value (title, year or tags) -> fits
    tags: tuple = ()        # a tag rule's tags

    def fits(self, card):
        value = card.title if self.kind == "title" else card.year if self.kind == "year" else card.tags
        return bool(value) and bool(self.test(value))


# ── reading a title ──────────────────────────────────────────────────────
def plain(text):
    """Accents off, lowercase: "Pokémon" reads "pokemon"."""
    return "".join(char for char in unicodedata.normalize("NFKD", str(text)) if not unicodedata.combining(char)).casefold()


def letters(title):
    return [char for char in plain(title) if "a" <= char <= "z"]


def words(title):
    """Runs of characters between spaces that have a letter or a number in them ("Kaguya-sama:" is one word)."""
    return [word for word in str(title).split() if any(char.isalnum() for char in word)]


def word_letters(word):
    return len(letters(word))


def bare(word):
    return "".join(char for char in plain(word) if char.isalnum())


def first_char(title):
    """The title's first letter or number, lowercase ("" for none)."""
    return next((char for char in plain(title) if char.isalnum()), "")


def starts(low, high):
    return lambda title: "a" <= first_char(title) <= "z" and low <= first_char(title) <= high


def _ends_vowel(title):
    found = letters(title)
    return bool(found) and found[-1] in VOWELS


def _consonant_ends(title):
    found = letters(title)
    return bool(found) and found[0] not in VOWELS and found[-1] not in VOWELS


def _shared_initial(title):
    initials = [next((char for char in plain(word) if char.isalnum()), "") for word in words(title)]
    return len(set(initials)) < len(initials)


TITLE = (
    (("Starts with A–M", starts("a", "m")),
     ("Starts with N–Z", starts("n", "z")),
     ("One or two words", lambda title: len(words(title)) <= 2),
     ("Three or more words", lambda title: len(words(title)) >= 3),
     ("Five or more words", lambda title: len(words(title)) >= 5),
     ("Has punctuation", lambda title: any(not char.isalnum() and not char.isspace() for char in str(title))),
     ("Has the word “The”", lambda title: any(bare(word) == "the" for word in words(title)))),
    (("Starts with A–F", starts("a", "f")),
     ("Starts with G–R", starts("g", "r")),
     ("Starts with S–Z", starts("s", "z")),
     ("Exactly two words", lambda title: len(words(title)) == 2),
     ("Has a K", lambda title: "k" in letters(title)),
     ("Has a Y", lambda title: "y" in letters(title)),
     ("Has a Z, X, Q or J", lambda title: bool(set("zxqj") & set(letters(title)))),
     ("Has a colon", lambda title: ":" in str(title))),
    (("Has a double letter", lambda title: bool(re.search(r"([a-z])\1", plain(title)))),
     ("Ends in a vowel", _ends_vowel),
     ("Starts and ends with a consonant", _consonant_ends),
     ("Two words start with the same letter", _shared_initial),
     ("Has no letter E", lambda title: bool(letters(title)) and "e" not in letters(title)),
     ("A word with 8 or more letters", lambda title: any(word_letters(word) >= 8 for word in words(title))),
     ("Starts with a vowel", lambda title: first_char(title) in VOWELS and first_char(title) != ""),
     ("Every word has 5 letters or fewer", lambda title: all(word_letters(word) <= 5 for word in words(title)))),
)


def _between(low, high):
    return lambda year: low <= year <= high


YEAR = (
    (("Aired before 2010", lambda year: year < 2010),
     ("Aired in the 2010s", _between(2010, 2019)),
     ("Aired in the 2020s", lambda year: year >= 2020),
     ("Aired before 2015", lambda year: year < 2015),
     ("Aired 2015 or later", lambda year: year >= 2015),
     ("Aired 2010 or later", lambda year: year >= 2010)),
    (("Aired 2005–2014", _between(2005, 2014)),
     ("Aired 2010–2014", _between(2010, 2014)),
     ("Aired 2015–2019", _between(2015, 2019)),
     ("Aired 2012–2017", _between(2012, 2017)),
     ("Aired 2016–2021", _between(2016, 2021)),
     ("Aired 2018 or later", lambda year: year >= 2018),
     ("Aired before 2013", lambda year: year < 2013)),
    (("Aired in an even year", lambda year: year % 2 == 0),
     ("Aired in an odd year", lambda year: year % 2 == 1),
     ("Year ends in 0–4", lambda year: year % 10 <= 4),
     ("Year ends in 5–9", lambda year: year % 10 >= 5),
     ("Year is a multiple of 3", lambda year: year % 3 == 0),
     ("Leap year", lambda year: year % 4 == 0),
     ("Year ends in 7, 8 or 9", lambda year: year % 10 >= 7)),
)

# (text, the tags it looks for): a tag's name on the page is its rule's text, or its half of a pair's.
TAG = (
    (("Action", ("action",)), ("Comedy", ("comedy",)), ("Drama", ("drama",)), ("Fantasy", ("fantasy",)),
     ("Romance", ("romance",)), ("School", ("school",)), ("Male protagonist", ("male protagonist",)),
     ("Female protagonist", ("female protagonist",))),
    (("Adventure", ("adventure",)), ("Slice of Life", ("slice of life",)), ("Sci-Fi", ("sci-fi",)),
     ("Magic", ("magic",)), ("Supernatural", ("supernatural",)), ("Mostly female cast", ("primarily female cast",)),
     ("Mostly adult cast", ("primarily adult cast",)), ("Shounen", ("shounen",)),
     ("Mystery or Thriller", ("mystery", "thriller"))),
    (("Ensemble Cast", ("ensemble cast",)), ("Urban Fantasy", ("urban fantasy",)), ("Coming of Age", ("coming of age",)),
     ("Episodic", ("episodic",)), ("Super Power", ("super power",)), ("Seinen", ("seinen",)),
     ("Swordplay", ("swordplay",)), ("Philosophy or Psychological", ("philosophy", "psychological")),
     ("Iyashikei or Cute Girls Doing Cute Things", ("iyashikei", "cute girls doing cute things")),
     ("Isekai or Video Games", ("isekai", "video games"))),
)


def _tag_test(names):
    wanted = frozenset(names)
    return lambda tags: bool(wanted & tags)


def _build():
    lists = {"title": [], "year": [], "tag": []}
    for level, rules in enumerate(TITLE):
        lists["title"].append(tuple(Rule("title", level, text, test) for text, test in rules))
    for level, rules in enumerate(YEAR):
        lists["year"].append(tuple(Rule("year", level, text, test) for text, test in rules))
    for level, rules in enumerate(TAG):
        lists["tag"].append(tuple(Rule("tag", level, text, _tag_test(names), names) for text, names in rules))
    return lists


LISTS = _build()


def _tag_names():
    names = {}
    for rules in TAG:
        for text, tags in rules:
            parts = text.split(" or ") if len(tags) > 1 else [text]
            for tag, part in zip(tags, parts):
                names.setdefault(tag, part)
    return names


TAG_NAMES = _tag_names()        # tag -> its name on the page and the screen


def shown_tags(card, rules):
    """The anime's tags that a tag ring's list looks for, by their names, in the list's order."""
    names = []
    for rule in rules:
        for tag in rule.tags:
            if tag in card.tags and TAG_NAMES[tag] not in names:
                names.append(TAG_NAMES[tag])
    return names


def in_play(cards):
    """{kind: {level: [rules]}}: the rules this playlist's anime can tell apart. A list left with too few rules isn't
    there."""
    total = len(cards)
    found = {kind: {} for kind in KINDS}
    if not total:
        return found
    for kind in KINDS:
        for level, rules in enumerate(LISTS[kind]):
            kept, kept_fits = [], []
            for rule in rules:
                fits = frozenset(index for index, card in enumerate(cards) if rule.fits(card))
                if not MIN_SHARE <= len(fits) / total <= MAX_SHARE:
                    continue
                if any(len(fits ^ other) / total < TWIN for other in kept_fits):
                    continue
                kept.append(rule)
                kept_fits.append(fits)
            if len(kept) >= MIN_RULES:
                found[kind][level] = kept
    return found


MEDIUM = 1                  # the difficulty a balanced board averages (an index into LEVELS)


def balanced_levels(play, kinds, wanted, rng, last=None):
    """Each ring's difficulty (an index into LEVELS): the one wanted where it names one (the nearest this playlist has),
    and the rest at random, balanced so the board averages Medium as near as the playlist allows. Three random rings
    are one each of Easy, Medium and Hard in any order, or all Medium; two are Easy and Hard, or both Medium. A
    different mix from last (the last set's [(kind, level)]) when there is one."""
    levels = [None if level is None else level_for(play, kind, level, rng) for kind, level in zip(kinds, wanted)]
    free = [index for index, level in enumerate(levels) if level is None]
    fixed = sum(level for level in levels if level is not None)
    target = MEDIUM * len(kinds)
    combos = list(itertools.product(*(sorted(play.get(kinds[index], {})) for index in free)))
    if not combos:
        return levels
    nearest = min(abs(fixed + sum(combo) - target) for combo in combos)
    balanced = [combo for combo in combos if abs(fixed + sum(combo) - target) == nearest]

    def filled(combo):
        board = list(levels)
        for index, level in zip(free, combo):
            board[index] = level
        return board

    fresh = [combo for combo in balanced if last is None or list(zip(kinds, filled(combo))) != list(last)]
    return filled(rng.choice(fresh or balanced))


def level_for(play, kind, wanted, rng):
    """The difficulty a ring of this kind plays: the one asked for (None for random), or the nearest one this playlist
    has (the easier of two as near). None if it has none."""
    have = sorted(play.get(kind, {}))
    if not have:
        return None
    if wanted is None:
        return rng.choice(have)
    return min(have, key=lambda level: (abs(level - wanted), level))
