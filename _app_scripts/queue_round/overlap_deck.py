"""Overlap's sets: each set's hidden rules, and the deck of anime it plays, stacked so Outside isn't the safe guess.

The rules come one per ring from the lists in play (overlap_rules), re-drawn until every area of the board holds at
least MIN_AREA of the playlist's anime, so every area can come up.

The deck is DECK anime, sampled so each ring holds about the share asked for (40% by default). Three rings at the real
game's 30% each would leave about a third of the anime Outside, so it would be the safe guess. Stacking leans the
sample, ring by ring, toward the anime inside each ring, the way the real game's designer aimed each rule at a share of
its cards. Within that, the sample leans to well-known anime (MIX), leaves out anime this game has shown while there
are enough others, and prefers ones the last games on the playlist haven't shown. The deck is shuffled, and its first
CLUES anime from different areas start on the board.
"""

from dataclasses import dataclass


DECK = 60               # anime in each set's deck (the prototype's 60 "felt right")
CLUES = 3               # on the board when a set starts, each in a different area (Outside counts)
MIN_AREA = 3            # the playlist's anime every area needs for a set's rules
MIX = (.4, .35, .25)    # well known, middling, deeper cuts: placing an anime is easier when you know it
RECENT_WEIGHT = .35     # an anime the last games on the playlist showed is this much less likely
TILT_ROUNDS = 30
RULE_TRIES = 200


@dataclass(frozen=True)
class Card:
    id: str                 # "m<MAL id>", short, since the board sends it often
    title: str              # as shown: without a bracketed year
    cover: str
    year: int
    tags: frozenset = frozenset()   # strong tags and genres, lowercase
    tier: int = 2           # popularity group: 0 well known, 1 middling, 2 deeper cuts
    tracks: tuple = ()
    metadata_entry: str | None = None
    key: str = ""           # the anime's lasting name, for the playlist's history
    season: str = ""        # "Fall 2011", for the session log


def area_of(rules, card):
    """The area an anime belongs in: one bit per ring it fits, in ring order (0 is Outside)."""
    return sum(1 << index for index, rule in enumerate(rules) if rule.fits(card))


def areas_needed(rules):
    return 1 << len(rules)


def choose_rules(play, rings, cards, rng, avoid=()):
    """One rule per ring: rings is [(kind, level)]. Re-drawn until every area holds MIN_AREA of the anime; a rule
    from avoid (the last set's) only if nothing else will do. None if no draw works."""
    lists = [play[kind][level] for kind, level in rings]
    best = None
    for attempt in range(RULE_TRIES):
        rules = [rng.choice(rules) for rules in lists]
        if attempt < RULE_TRIES // 2 and any(rule.text in avoid for rule in rules):
            continue
        counts = [0] * areas_needed(rules)
        for card in cards:
            counts[area_of(rules, card)] += 1
        if min(counts) >= MIN_AREA:
            return rules
        if best is None or min(counts) > best[0]:
            best = (min(counts), rules)
    return best[1] if best and best[0] > 0 else None


def stack_weights(areas, base, rings, share):
    """Each anime's weight in the sample: base, leaned ring by ring until each ring holds about share of the weight
    (no lean for share 0)."""
    if not share:
        return list(base)
    lean = [[1.0, 1.0] for _ in range(rings)]

    def weights():
        out = []
        for area, weight in zip(areas, base):
            for ring in range(rings):
                weight *= lean[ring][(area >> ring) & 1]
            out.append(weight)
        return out

    for _ in range(TILT_ROUNDS):
        for ring in range(rings):
            current = weights()
            total = sum(current)
            inside = sum(weight for weight, area in zip(current, areas) if (area >> ring) & 1)
            if total <= 0 or not 0 < inside < total:
                continue
            held = inside / total
            lean[ring][1] *= share / held
            lean[ring][0] *= (1 - share) / (1 - held)
    return weights()


def deal(cards, rules, share, rng, ages=None, shown=()):
    """A set's deck: (clue card ids, the rest in play order). ages: {key: age} of anime the last games on the playlist
    showed; shown: card ids this game has shown already."""
    ages = ages or {}
    fresh = [card for card in cards if card.id not in shown]
    pool = fresh if len(fresh) >= DECK * 2 else list(cards)
    tiers = [sum(1 for card in pool if min(card.tier, 2) == tier) for tier in range(3)]
    present = [MIX[tier] for tier in range(3) if tiers[tier]]
    base = []
    for card in pool:
        tier = min(card.tier, 2)
        weight = MIX[tier] / sum(present) / tiers[tier]
        if card.key in ages:
            weight *= RECENT_WEIGHT
        base.append(weight)
    areas = [area_of(rules, card) for card in pool]
    weights = stack_weights(areas, base, len(rules), share)
    # A weighted sample without replacement (Efraimidis–Spirakis), then shuffled.
    keyed = sorted(((rng.random() ** (1 / weight) if weight > 0 else 0.0, index) for index, weight in enumerate(weights)),
                   reverse=True)
    deck = [pool[index] for _key, index in keyed[:DECK]]
    rng.shuffle(deck)
    clues, seen = [], set()
    for card in list(deck):
        area = area_of(rules, card)
        if area not in seen:
            seen.add(area)
            clues.append(card)
            deck.remove(card)
            if len(clues) == CLUES:
                break
    return [card.id for card in clues], [card.id for card in deck]
