"""What the party games have used lately on each playlist, so the next game there prefers something fresh.

Kept in the playlist (saved with it, like the lightning rounds' history): {game: [keys, oldest first]}. A game
never refuses something for having been used; it just deals the freshest first. Majority keeps its prompts in
its own history (majority_prompts).
"""

HISTORY_KEY = "party_history"
LIMIT = 600             # keys kept per game; older ones count as fresh again


def recent(playlist, game):
    """{key: age} for what this game used lately on the playlist: 1 is the latest."""
    history = playlist.get(HISTORY_KEY)
    keys = history.get(game) if isinstance(history, dict) else None
    if not isinstance(keys, list):
        return {}
    return {key: len(keys) - index for index, key in enumerate(keys) if isinstance(key, str)}


def remember(playlist, game, keys):
    """Note keys as just used (each moves to the latest place)."""
    keys = [key for key in keys if isinstance(key, str) and key]
    if not keys:
        return
    history = playlist.get(HISTORY_KEY)
    if not isinstance(history, dict):
        history = playlist[HISTORY_KEY] = {}
    used = [key for key in history.get(game) or () if isinstance(key, str) and key not in keys]
    history[game] = (used + list(dict.fromkeys(keys)))[-LIMIT:]


def freshest_last(items, key, ages):
    """items sorted (stably) so the least recently used come last: for piles dealt from the end."""
    return sorted(items, key=lambda item: ages.get(key(item), float("inf")))


def rested(items, key, ages, share=.4):
    """The items not used lately, if they're at least this share of them; otherwise all of them."""
    fresh = [item for item in items if key(item) not in ages]
    return fresh if items and len(fresh) >= max(2, len(items) * share) else items
