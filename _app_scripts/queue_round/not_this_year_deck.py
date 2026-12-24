"""Not This Year's deck: one anime for each of the last 33 years, in a popularity mix like Bidding War's.

The years are a window that moves with the calendar: the newest year the playlist has enough anime for, and the
32 before it. A playlist missing a year in the window takes that year from the whole collection.

Each deck deals one anime per year, each from a franchise not dealt yet in that deck. About a quarter are well known,
a fifth middling and the rest deeper cuts, so the room can't simply read the year off most of them. Years with few
choices are dealt first, so the mix still comes out right when the thin years only have one kind. Within a year
and a group, the freshest anime is dealt: ones the last games on this playlist (and this game's earlier decks)
haven't shown.

A title with its year in brackets loses it ("Hunter x Hunter (2011)" reads "Hunter x Hunter"). An anime whose
title still names a year after that is never dealt: it would give its card away.
"""

from collections import Counter
from dataclasses import dataclass
import re


YEARS = 33              # No Thanks!'s deck: cards 3 to 35
SET_ASIDE = 9           # ...9 of them taken out unseen
LOWEST = 3              # the oldest year's cost
TIER_SHARE = (.25, .2)  # well known, middling; the rest are deeper cuts (Bidding War's mix)
MIN_NEWEST = 2          # anime the newest year needs before the window starts from it
YEAR_IN_TITLE = re.compile(r"(?<!\d)(?:19|20)\d\d(?!\d)")
BRACKETED_YEAR = re.compile(r"\s*[(\[](?:19|20)\d\d[)\]]")


@dataclass(frozen=True)
class Card:
    id: str                 # "mal:<id>": the playlist history's key for it too
    title: str              # without a bracketed year
    cover: str
    year: int
    franchises: frozenset = frozenset()
    tracks: tuple = ()
    metadata_entry: str | None = None
    tier: int = 2           # popularity group: 0 well known, 1 middling, 2 deeper cuts
    season: str = ""        # "Fall 2011", for the session log


@dataclass(frozen=True)
class Pool:
    """Every anime that can be dealt, and the window's oldest year."""
    cards: tuple
    first: int

    def years(self):
        return {card.year for card in self.cards}

    def __len__(self):
        """The window's years that have an anime to deal (a deck needs all YEARS of them)."""
        return len({year for year in self.years() if self.first <= year < self.first + YEARS})


def clean_title(title):
    """The title without a bracketed year, or None if it still names a year."""
    title = BRACKETED_YEAR.sub("", str(title)).strip()
    return None if not title or YEAR_IN_TITLE.search(title) else title


def cost(year, first):
    """What a year costs: the oldest LOWEST, each year after it one more."""
    return year - first + LOWEST


def runs(years):
    """Years in a row, grouped, oldest first: [[2009, 2010, 2011], [2014]]."""
    groups = []
    for year in sorted(years):
        if groups and year == groups[-1][-1] + 1:
            groups[-1].append(year)
        else:
            groups.append([year])
    return groups


def cards_total(years, first):
    """A collection's cost: each run's oldest card."""
    return sum(cost(run[0], first) for run in runs(years))


def newest_year(years, this_year):
    """The newest year with at least MIN_NEWEST anime, not after this year; None if there's none."""
    counts = Counter(year for year in years if year <= this_year)
    enough = [year for year, count in counts.items() if count >= MIN_NEWEST]
    return max(enough) if enough else max(counts, default=None)


def quotas(total=YEARS):
    popular, middling = (round(total * share) for share in TIER_SHARE)
    return [popular, middling, total - popular - middling]


def deal(cards, first, rng, ages=None):
    """One card id per year of the window, in a popularity mix, one per franchise where possible, the freshest
    first. ages: {card id: age} of anime shown lately (1 the latest; unlisted ones are fresh). Returns {year: id},
    missing years the pool has no anime for."""
    ages = ages or {}
    by_year = {}
    for card in cards:
        if first <= card.year < first + YEARS:
            by_year.setdefault(card.year, []).append(card)
    quota = quotas(YEARS)
    used = Counter()
    taken = set()
    chosen = {}

    def tiers(year):
        return {min(card.tier, 2) for card in by_year[year] if not card.franchises & taken}

    # The years with the fewest kinds to choose from first, so they get what they have.
    order = sorted(by_year, key=lambda year: (len({min(card.tier, 2) for card in by_year[year]}), rng.random()))
    for year in order:
        open_tiers = tiers(year)
        candidates = [card for card in by_year[year] if not card.franchises & taken] or by_year[year]
        if not open_tiers:
            open_tiers = {min(card.tier, 2) for card in candidates}
        tier = max(sorted(open_tiers), key=lambda t: (quota[t] - used[t], rng.random()))
        group = [card for card in candidates if min(card.tier, 2) == tier]
        freshest = max(ages.get(card.id, float("inf")) for card in group)
        card = rng.choice([card for card in group if ages.get(card.id, float("inf")) == freshest])
        chosen[year] = card.id
        used[tier] += 1
        taken |= card.franchises
    return chosen
