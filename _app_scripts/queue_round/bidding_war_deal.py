"""Bidding War's deal: every player's two goals and the lots to auction, made together so the game is fair.

1. A pool of candidate lots about three times the lot count, freshest on the playlist first, in a popularity mix
   (about a quarter well known, a fifth middling, the rest deeper cuts), one per franchise.
2. Goal pairs the pool supports: one easy-to-see goal and one hard-to-see goal, never a pair where one mostly holds
   the other, and at least one anime in the pool fitting both. Goals on too much of the pool are left out, so a
   broad genre can't take over the auction.
3. A pair for each player, no two the same. Single goals are shared on purpose (two players at most in a small room,
   three in a big one), so rivals want the same lots.
4. The lots, chosen from the pool to fit those goals: each player's double match first, then whatever brings the
   players furthest behind towards about a third of the lots, keeping the popularity mix, with at most two lots
   that fit nobody.
5. Of many tries, the deal where the players' fair shares are closest: each lot's points for a player, divided among
   everyone it scores for.
6. The order: the double matches and the well-known anime spread through the auction.

No fair deal at the lot count: fewer lots, down to MIN_LOTS. None at all: deal() returns None.
"""

from collections import Counter
from dataclasses import dataclass
import time

from _app_scripts.queue_round.bidding_war_goals import NESTED, is_easy


MIN_LOTS = 8
POOL_FACTOR = 3         # candidate lots for each lot dealt
TIER_SHARE = (.25, .2)  # well known, middling; the rest are deeper cuts
GOAL_SHARE = .4         # a goal on more of the pool than this is too broad to deal
MOST_DEAD = 2           # lots that fit nobody's goals
TRIES = 150
BUDGET = 0.35           # seconds to look for a fairer deal, once there's one


@dataclass(frozen=True)
class Deal:
    lots: tuple             # card ids, in auction order
    goals: tuple            # (easy, hard) for each player, in the order given
    spread: float = 0.0     # how far apart the players' fair shares are (0 is even)


def lot_count(players, setting=0):
    """The lots in a game: the setting, or twice the players (at least 12)."""
    return setting or max(12, 2 * players)


def _quotas(total):
    popular, middling = (round(total * share) for share in TIER_SHARE)
    return [popular, middling, total - popular - middling]


def _pool(cards, size):
    """Up to size candidates in the popularity mix, the freshest first (cards come freshest last)."""
    quota = _quotas(size)
    tiers, taken, pool, seen = Counter(), set(), [], set()
    for strict in (True, False):
        for card in reversed(cards):
            if len(pool) >= size:
                return pool
            if card.id in seen or len(card.goals) < 2 or card.franchises & taken:
                continue
            tier = min(card.tier, 2)
            if strict and tiers[tier] >= quota[tier]:
                continue
            pool.append(card)
            seen.add(card.id)
            tiers[tier] += 1
            taken |= card.franchises
    return pool


def _pairs(pool):
    counts = Counter(goal for card in pool for goal in card.goals)
    usable = sorted(goal for goal, count in counts.items() if 3 <= count <= len(pool) * GOAL_SHARE)
    easy = [goal for goal in usable if is_easy(goal)]
    hard = [goal for goal in usable if not is_easy(goal)]
    return [(e, h) for e in easy for h in hard if frozenset((e, h)) not in NESTED
            and any(e in card.goals and h in card.goals for card in pool)]


def _assign(pairs, players, rng):
    share = 2 if players <= 6 else 3
    use, chosen = Counter(), []
    for easy, hard in rng.sample(pairs, len(pairs)):
        if use[easy] < share and use[hard] < share:
            chosen.append((easy, hard))
            use.update((easy, hard))
            if len(chosen) == players:
                return chosen
    return None


def _choose_lots(pool, goals, lots, rng):
    """Pool indexes for the lots, or None: every player's double match, then the players furthest behind."""
    players = len(goals)
    target = max(3, round(lots / 3))
    most = target + 2
    fits = [[p for p, (e, h) in enumerate(goals) if e in card.goals or h in card.goals] for card in pool]
    doubles = [[p for p, (e, h) in enumerate(goals) if e in card.goals and h in card.goals] for card in pool]
    quota = _quotas(lots)
    tiers, count, has_double = Counter(), [0] * players, [False] * players
    chosen, dead = [], 0

    def add(index):
        nonlocal dead
        chosen.append(index)
        tiers[min(pool[index].tier, 2)] += 1
        for p in fits[index]:
            count[p] += 1
        for p in doubles[index]:
            has_double[p] = True
        dead += not fits[index]

    for p in rng.sample(range(players), players):
        if has_double[p]:
            continue
        options = [i for i in range(len(pool)) if p in doubles[i] and i not in chosen]
        if not options or len(chosen) >= lots:
            return None
        add(min(options, key=lambda i: (len(fits[i]), rng.random())))      # the least contested one
    while len(chosen) < lots:
        best = None
        for i in range(len(pool)):
            if i in chosen:
                continue
            if fits[i]:
                gain = sum(max(0, target - count[p]) for p in fits[i])
                over = sum(count[p] >= most for p in fits[i])
                score = 10 * gain - 15 * over + 1
            else:
                score = .5 if dead < MOST_DEAD else -100
            if tiers[min(pool[i].tier, 2)] < quota[min(pool[i].tier, 2)]:
                score += 4
            score += rng.random()
            if best is None or score > best[0]:
                best = (score, i)
        if best is None:
            return None
        add(best[1])
    low = max(3, round(lots / 4))
    if dead > MOST_DEAD or not all(has_double) or any(not low <= c <= most + 1 for c in count):
        return None
    return chosen


def _spread(pool, chosen, goals, points):
    """How far apart the players' fair shares are: each lot's points for a player, divided among everyone it fits."""
    easy_points, hard_points = points
    shares = [0.0] * len(goals)
    for index in chosen:
        card = pool[index]
        values = [easy_points * (e in card.goals) + hard_points * (h in card.goals) for e, h in goals]
        interested = sum(value > 0 for value in values)
        for p, value in enumerate(values):
            if value:
                shares[p] += value / interested
    return max(shares) - min(shares)


def _order(cards, goals, rng, tries=40):
    """Shuffle the lots so the double matches and the well-known anime are spread through the auction."""
    def lumpiness(order, marked):
        positions = [i for i, card in enumerate(order) if marked(card)]
        if not positions:
            return 0.0
        ideal = len(order) / (len(positions) + 1)
        edges = [-1, *positions, len(order)]
        return sum((b - a - ideal) ** 2 for a, b in zip(edges, edges[1:]))

    def double(card):
        return any(e in card.goals and h in card.goals for e, h in goals)

    best = None
    for _ in range(tries):
        order = rng.sample(cards, len(cards))
        score = lumpiness(order, double) + lumpiness(order, lambda card: card.tier == 0)
        if best is None or score < best[0]:
            best = (score, order)
    return best[1]


def deal(cards, players, lots, rng, points=(2, 3), tries=TRIES, budget=BUDGET):
    """The fairest deal found for this many players, or None. cards come freshest last (dealt from the end); each
    has id, tier, goals and franchises."""
    for count in range(lots, MIN_LOTS - 1, -2):
        pool = _pool(cards, count * POOL_FACTOR)
        if len(pool) < count:
            continue
        pairs = _pairs(pool)
        if len(pairs) < players:
            continue
        best = None
        started = time.perf_counter()
        for _ in range(tries):
            goals = _assign(pairs, players, rng)
            if goals is None:
                continue
            chosen = _choose_lots(pool, goals, count, rng)
            if chosen is None:
                continue
            spread = _spread(pool, chosen, goals, points)
            if best is None or spread < best[0]:
                best = (spread, chosen, goals)
            if budget is not None and time.perf_counter() - started > budget:
                break
        if best is not None:
            spread, chosen, goals = best
            order = _order([pool[index] for index in chosen], goals, rng)
            return Deal(tuple(card.id for card in order), tuple(goals), spread)
    return None
