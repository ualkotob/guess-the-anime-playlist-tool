"""Whichever party game (Storyteller, Timeline, Imposter, Crossover, Higher or Lower, Majority, Fake Title) is queued or running, for transport, the menu and the UI.

Only one party game is queued or played at a time; these calls go to that one.
"""

from _app_scripts.queue_round import crossover, fake_title, higher_lower, imposter, majority, storyteller, timeline
from _app_scripts.queue_round.party_session import PartyMode, online  # noqa: F401  (re-exported for the menu)


MODES = (storyteller.MODE, timeline.MODE, imposter.MODE, crossover.MODE, higher_lower.MODE, majority.MODE,
         fake_title.MODE)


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


def dismiss():
    if mode := running():
        mode.dismiss()


def close_window():
    if mode := running():
        mode.close_window()


def click(x, y):
    mode = running()
    return bool(mode and mode.click(x, y))
