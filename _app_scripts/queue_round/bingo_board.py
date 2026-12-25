"""Bingo's squares and boards: which anime fit a square, how a board is chosen and laid out, and which anime is called
next.

A square fits an anime by the called anime's own MAL and AniList details (bingo_category_list). Each game measures every
square on its playlist: the share of calls it fits, under the calls' popularity mix, puts it in a band (broad, medium,
specific or rare). A board takes 6 broad, 10 medium and 8 specific squares, at most 2 of those rare, around the wildcard
middle:
- no line with more than 2 broad squares, so no line fills itself;
- no two squares where most of the anime that fit one fit the other too (2010s and 2015–2019);
- at most 3 squares from a family, 2 studios and 1 theme artist, from at least 6 families;
- only squares enough of the playlist's anime fit, so every square can be filled;
- squares the game has shown least first, so boards vary.
Then the squares are swapped about until no line is much quicker to finish than the rest: a line's speed comes from how
often its squares fit and how easy each is to spot (the list's seen / known / trivia).

Each call fits at least one square on the board, leaning toward squares nobody has filled yet.
"""

from collections import Counter
from dataclasses import dataclass, field
import math
import re
import statistics

SIZE = 5
MID = 12                    # the wildcard middle square: any anime, once
CELLS = SIZE * SIZE
LINES = tuple([tuple(r * SIZE + c for c in range(SIZE)) for r in range(SIZE)]
              + [tuple(r * SIZE + c for r in range(SIZE)) for c in range(SIZE)]
              + [tuple(i * (SIZE + 1) for i in range(SIZE)), tuple((i + 1) * (SIZE - 1) for i in range(SIZE))])
MIX = {0: .25, 1: .20, 2: .55}      # the calls: well known, middling, deeper cuts (as Bidding War and Not This Year)
SPOT = {"seen": .9, "known": .6, "trivia": .35}     # the chance a player spots a fit, for balancing the lines
BANDS = (("broad", .20), ("medium", .09), ("specific", .03), ("rare", 0.0))    # a band from this share of calls up
TOO_BROAD = .5              # squares fitting more than half the calls make lines too easy
BOARD_MIX = (("broad", 6), ("medium", 10), ("specific", 8))
RARE_MOST = 2               # rare squares take specific places, at most this many
MIN_FITS = 5                # anime on the playlist that must fit a square for it to go on a board
OVERLAP = .8                # squares can't share a board when this share of one's anime fit the other too
FAMILY_MOST = 3
FAMILY_CAPS = {"Studio": 2, "Theme artist": 1}
FAMILIES_LEAST = 6
BROAD_PER_LINE = 2
STUDIO_LEAST = 8            # playlist anime a studio or artist needs for a square of its own
SWAPS = 400                 # layout tries for evening out the lines
CANDIDATES = 12             # anime weighed for each call
KINDS = ("seen", "known", "trivia")
RULE_KINDS = ("tag", "genre", "theme", "demographic", "source", "type", "episodes", "openings", "score", "popular",
              "years", "year", "studio", "artist")


@dataclass(frozen=True)
class Square:
    key: str                # its identity: its rule, so a reworded square stays the same one
    text: str
    family: str
    kind: str               # seen, known or trivia
    rule: tuple = ()        # alternatives, each a tuple of must-haves (kind, value)


@dataclass(frozen=True)
class Facts:
    """What the squares check about one anime."""
    clear: frozenset = frozenset()      # (kind, value): genres, MAL fields, strong AniList tags, studios, artists
    year: int = 0
    score: float = 0.0
    popularity: int = 0
    episodes: int = 0
    openings: int = 0


# ── the list ─────────────────────────────────────────────────────────────
def _rule(text, line_number):
    alternatives = []
    for alternative in text.split(";"):
        musts = []
        for must in alternative.split("&"):
            kind, sep, value = must.partition(":")
            kind, value = kind.strip().casefold(), " ".join(value.split()).casefold()
            if not sep or kind not in RULE_KINDS or not value:
                raise ValueError(f"Bingo square line {line_number}: can't read “{must.strip()}”")
            if ((kind == "episodes" and not re.fullmatch(r"\d+-(\d+)?", value))
                    or (kind == "openings" and not re.fullmatch(r"\d+\+", value))
                    or (kind == "score" and not re.fullmatch(r"\d+(\.\d+)?[+-]", value))
                    or (kind == "popular" and not value.isdigit())
                    or (kind == "years" and not re.fullmatch(r"(\d{4})?-(\d{4})?", value))
                    or (kind == "year" and value not in ("last", "this"))):
                raise ValueError(f"Bingo square line {line_number}: “{must.strip()}” isn't a value it takes")
            musts.append((kind, value))
        alternatives.append(tuple(musts))
    return tuple(alternatives)


def parse(text, this_year):
    """The squares in the list's text, with this year and last filled in; a line it can't read raises ValueError."""
    squares, family, seen = [], "", set()
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            family = line[1:-1].strip()
            continue
        parts = [part.strip() for part in line.split("|")]
        if len(parts) != 3 or not parts[0] or parts[2] not in KINDS:
            raise ValueError(f"Bingo square line {number}: needs words | rule | seen, known or trivia")
        words, rule, kind = parts
        rule = tuple(tuple(("years", f"{this_year - (value == 'last')}-{this_year - (value == 'last')}")
                           if must == "year" else (must, value) for must, value in alternative)
                     for alternative in _rule(rule, number))
        words = words.replace("{year}", str(this_year)).replace("{last year}", str(this_year - 1))
        key = ";".join("&".join(f"{must}:{value}" for must, value in alternative) for alternative in rule)
        if key not in seen:
            seen.add(key)
            squares.append(Square(key, words, family, kind, rule))
    return squares


def load_squares(this_year):
    from _app_scripts.queue_round.bingo_category_list import SQUARES
    return parse(SQUARES, this_year)


def generated(facts, spellings, least=STUDIO_LEAST):
    """Squares for the studios and theme artists with enough of the playlist's anime (facts: one per anime)."""
    counts = {"studio": Counter(), "artist": Counter()}
    for found in facts:
        for kind, value in found.clear:
            if kind in counts:
                counts[kind][value] += 1
    squares = []
    for kind, family, words in (("studio", "Studio", "Animated by {}"), ("artist", "Theme artist", "Theme by {}")):
        for value, count in sorted(counts[kind].items(), key=lambda item: (-item[1], item[0])):
            if count >= least:
                squares.append(Square(f"{kind}:{value}", words.format(spellings.get((kind, value), value)), family,
                                      "trivia", (((kind, value),),)))
    return squares


# ── which anime fit ──────────────────────────────────────────────────────
def _number(value, kind=int):
    try:
        return kind(str(value).replace(",", ""))
    except (TypeError, ValueError):
        return kind(0)


def facts_of(data, anilist=None, year=0):
    """An anime's facts from its MAL details (data) and AniList entry: tags count only when strong (ranked 60+, no
    spoiler)."""
    from _app_scripts.queue_round.bidding_war_goals import RANK

    found = set()
    for kind, name in (("genre", "genres"), ("theme", "themes"), ("demographic", "demographics"),
                       ("studio", "studios")):
        for value in data.get(name) or ():
            found.add((kind, " ".join(str(value).split()).casefold()))
    for value in (anilist or {}).get("genres") or ():
        found.add(("genre", str(value).casefold()))
    for kind in ("source", "type"):
        if data.get(kind):
            found.add((kind, str(data[kind]).casefold()))
    openings = 0
    for song in data.get("songs") or ():
        if isinstance(song, dict) and str(song.get("type") or "").upper() in ("OP", "ED"):
            openings += str(song.get("type")).upper() == "OP"
            for artist in song.get("artist") or ():
                found.add(("artist", " ".join(str(artist).split()).casefold()))
    for tag in (anilist or {}).get("tags") or ():
        if isinstance(tag, dict) and tag.get("name") and not tag.get("spoiler") and (tag.get("rank") or 0) >= RANK:
            found.add(("tag", str(tag["name"]).casefold()))
    return Facts(frozenset(found), year, _number(data.get("score"), float), _number(data.get("popularity")),
                 _number(data.get("episodes")), openings)


def _must(kind, value, facts):
    if kind == "episodes":
        low, _sep, high = value.partition("-")
        return bool(facts.episodes) and int(low) <= facts.episodes <= (int(high) if high else 10**6)
    if kind == "openings":
        return facts.openings >= int(value[:-1])
    if kind == "score":
        limit = float(value[:-1])
        return facts.score >= limit if value.endswith("+") else 0 < facts.score < limit
    if kind == "popular":
        return 0 < facts.popularity <= int(value)
    if kind == "years":
        low, high = value.split("-")
        return bool(facts.year) and int(low or 0) <= facts.year <= int(high or 9999)
    return (kind, value) in facts.clear


def fits(square, facts):
    return any(all(_must(kind, value, facts) for kind, value in alternative) for alternative in square.rule)


# ── the playlist's squares, measured ─────────────────────────────────────
@dataclass
class Catalog:
    """Every square with enough of the playlist's anime, the anime each fits, its share of calls and its band."""
    squares: dict = field(default_factory=dict)     # key -> Square
    fit: dict = field(default_factory=dict)         # key -> frozenset of card ids
    rate: dict = field(default_factory=dict)        # key -> share of calls it fits, under the calls' mix
    band: dict = field(default_factory=dict)        # key -> broad, medium, specific or rare

    def ease(self, key):
        """How quickly a square fills for a typical player: how often it fits, times how easy a fit is to spot."""
        return self.rate[key] * SPOT[self.squares[key].kind]


def band_of(rate):
    if rate > TOO_BROAD or rate <= 0:
        return None
    return next(name for name, least in BANDS if rate >= least)


def measure(squares, cards):
    """cards: (id, tier, keys of the squares it fits). Squares too broad, or that too few anime fit, are left out."""
    by_tier = Counter(min(tier, 2) for _id, tier, _keys in cards)
    weights = {tier: MIX[tier] / by_tier[tier] for tier in by_tier}
    total = sum(MIX[tier] for tier in by_tier) or 1
    fit, rate = {}, Counter()
    for card_id, tier, keys in cards:
        for key in keys:
            fit.setdefault(key, set()).add(card_id)
            rate[key] += weights[min(tier, 2)] / total
    catalog = Catalog()
    for square in squares:
        found = fit.get(square.key, ())
        band = band_of(rate[square.key])
        if len(found) >= MIN_FITS and band:
            catalog.squares[square.key] = square
            catalog.fit[square.key] = frozenset(found)
            catalog.rate[square.key] = rate[square.key]
            catalog.band[square.key] = band
    return catalog


# ── a board ──────────────────────────────────────────────────────────────
def _overlaps(catalog, a, b):
    one, other = catalog.fit[a], catalog.fit[b]
    return len(one & other) >= OVERLAP * min(len(one), len(other))


def _choose(catalog, rng, uses):
    """24 squares for a board (6 broad, 10 medium, 8 specific of which up to 2 rare), or None if the playlist can't
    give them under the rules."""
    rare = rng.choice(range(RARE_MOST + 1))
    wanted = [("broad", 6), ("medium", 10), ("specific", 8 - rare), ("rare", rare)]
    pools = {}
    for band, _count in wanted:
        keys = [key for key, found in catalog.band.items() if found == band]
        rng.shuffle(keys)
        keys.sort(key=lambda key: uses.get(key, 0))     # the squares shown least first (stable: random among equals)
        pools[band] = keys
    chosen, families = [], Counter()
    for band, count in wanted:
        got = 0
        spare = pools["specific"] if band == "rare" else []      # too few rare ones: specific squares instead
        for key in pools[band] + spare:
            if got == count:
                break
            if key in chosen:
                continue
            family = catalog.squares[key].family
            if families[family] >= FAMILY_CAPS.get(family, FAMILY_MOST):
                continue
            if any(_overlaps(catalog, key, other) for other in chosen):
                continue
            chosen.append(key)
            families[family] += 1
            got += 1
        if got < count:
            return None
    return chosen if len(families) >= FAMILIES_LEAST else None


def _broad_ok(catalog, layout):
    return all(sum(layout[cell] is not None and catalog.band[layout[cell]] == "broad" for cell in line)
               <= BROAD_PER_LINE for line in LINES)


def line_slowness(catalog, layout, line):
    """Roughly how many calls a line takes: its squares' expected waits added up (the wildcard is quick)."""
    return sum(1.0 if layout[cell] is None else 1 / max(catalog.ease(layout[cell]), 1e-3) for cell in line)


def spread(catalog, layout):
    """How uneven the lines are: a line much quicker than the rest costs most, then the spread of the others."""
    slowness = [math.log(line_slowness(catalog, layout, line)) for line in LINES]
    mean = statistics.fmean(slowness)
    return 3 * max(0.0, mean - min(slowness)) + statistics.pstdev(slowness)


def _with_middle(keys):
    layout = list(keys)
    layout.insert(MID, None)
    return layout


def _layout(catalog, keys, rng):
    """The squares placed so no line has more than 2 broad squares, then swapped about to even out the lines."""
    for _ in range(500):
        rng.shuffle(keys)
        layout = _with_middle(keys)
        if _broad_ok(catalog, layout):
            break
    else:
        return None
    score = spread(catalog, layout)
    cells = [cell for cell in range(CELLS) if cell != MID]
    for _ in range(SWAPS):
        a, b = rng.sample(cells, 2)
        layout[a], layout[b] = layout[b], layout[a]
        if _broad_ok(catalog, layout):
            changed = spread(catalog, layout)
            if changed <= score:
                score = changed
                continue
        layout[a], layout[b] = layout[b], layout[a]
    return layout


def make_board(catalog, rng, uses=None, tries=60):
    """A new board: 25 square keys in reading order, None for the wildcard middle; None if the playlist can't fill one."""
    uses = uses or {}
    for _ in range(tries):
        keys = _choose(catalog, rng, uses)
        if keys is not None:
            layout = _layout(catalog, keys, rng)
            if layout is not None:
                return layout
    return None


# ── lines ────────────────────────────────────────────────────────────────
def complete_lines(filled):
    """The lines a grid has filled (indexes into LINES)."""
    return [index for index, line in enumerate(LINES) if all(cell in filled for cell in line)]


def one_away(filled):
    """The lines a grid is one square from finishing."""
    return [index for index, line in enumerate(LINES) if sum(cell in filled for cell in line) == SIZE - 1]


# ── the calls ────────────────────────────────────────────────────────────
def next_call(cards, layout, used, open_cells, rng, ages=None):
    """The next anime to call: one not called this game that fits at least one square on the board, leaning toward
    squares nobody has filled yet (open_cells), mostly from deeper cuts as the popularity mix says, and fresh ones
    (not shown in recent games on the playlist, ages: card id -> age) first. cards: id -> card with .tier and .squares.
    None when nothing left fits."""
    ages = ages or {}
    on_board = {key: cell for cell, key in enumerate(layout) if key is not None}
    tiers = {}
    for card_id, card in cards.items():
        if card_id in used:
            continue
        hits = [on_board[key] for key in card.squares if key in on_board]
        if hits:
            tiers.setdefault(min(card.tier, 2), []).append((card_id, hits))
    if not tiers:
        return None
    candidates = []
    for _ in range(CANDIDATES):
        tier = rng.choices(list(tiers), [MIX[tier] for tier in tiers])[0]
        candidates.append(rng.choice(tiers[tier]))
    weights = []
    for card_id, hits in candidates:
        weight = 1 + 2 * sum(cell in open_cells for cell in hits)
        age = ages.get(card_id)
        if age is not None:         # shown in a recent game on this playlist: less likely, the more recent
            weight *= min(1.0, .15 + age * .1)
        weights.append(weight)
    return rng.choices(candidates, weights)[0][0]


# ── the deck ─────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Card:
    id: str                 # "mal:<id>": the playlist history's key for it too
    title: str              # without a bracketed year
    cover: str
    tier: int = 2           # popularity group: 0 well known, 1 middling, 2 deeper cuts
    squares: frozenset = frozenset()    # keys of the squares it fits
    facts: tuple = ()       # its facts for the reveal: ("2016", "Original", "Movie", "CoMix Wave Films")
    genres: str = ""        # "Drama, Romance, Supernatural", under the facts
    tracks: tuple = ()
    metadata_entry: str | None = None


@dataclass(frozen=True)
class Pool:
    cards: tuple
    catalog: Catalog

    def __len__(self):
        return len(self.cards)
