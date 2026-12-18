"""Whichever party game (Storyteller, Timeline, Imposter, Crossover, Higher or Lower, Majority, Fake Title, Fan Art, Hot Takes, Who'd Win?, Safe Bet, Plot Points, Vibe Check, Bidding War, Witness, Casting) is queued or running, for transport, the menu and the UI.

Only one party game is queued or played at a time; these calls go to that one.
"""

from _app_scripts.queue_round import (bidding_war, casting, crossover, fake_title, fan_art, higher_lower, hot_takes,
                                      imposter, majority, plot_points, safe_bet, storyteller, timeline, vibe_check,
                                      whod_win, witness)
from _app_scripts.queue_round.party_session import PartyMode, online  # noqa: F401  (re-exported for the menu)


# Crossover is retired for Plot Points: it's in no menu or list, so it can't be queued. Its mode stays registered (and
# its settings saved) until its code is removed.
MODES = (storyteller.MODE, timeline.MODE, imposter.MODE, crossover.MODE, higher_lower.MODE, majority.MODE,
         fake_title.MODE, fan_art.MODE, hot_takes.MODE, whod_win.MODE, safe_bet.MODE, plot_points.MODE,
         vibe_check.MODE, bidding_war.MODE, witness.MODE, casting.MODE)


def running():
    return next((mode for mode in PartyMode.registry if mode.active()), None)


def upcoming():
    return next((mode for mode in PartyMode.registry if mode.queued() or mode.queue_pending()), None)


def active():
    return running() is not None


def finished():
    mode = running()
    return bool(mode and mode.finished())


def playing():
    mode = running()
    return bool(mode and mode.playing())


def queued():
    return any(mode.queued() for mode in PartyMode.registry)


def queue_pending():
    return any(mode.queue_pending() for mode in PartyMode.registry)


def queued_title():
    """The queued game's name for "up next", while it's queued or its deck is being built."""
    mode = upcoming()
    return mode.title if mode else None


def start(next_index):
    next(mode for mode in PartyMode.registry if mode.queued()).start(next_index)


def clear_queue():
    for mode in PartyMode.registry:
        mode.clear_queue()


def pause():
    if mode := running():
        mode.pause()


def advance():
    if mode := running():
        mode.advance()


def finish():
    if mode := running():
        mode.finish()


def end_after_round():
    if mode := running():
        mode.end_after_round()


def can_end_game():
    mode = running()
    return bool(mode and mode.can_end_game())


def open_end_game():
    if mode := running():
        mode.open_end_game()


def dismiss():
    if mode := running():
        mode.dismiss()


def close_window():
    if mode := running():
        mode.close_window()


def click(x, y):
    mode = running()
    return bool(mode and mode.click(x, y))
