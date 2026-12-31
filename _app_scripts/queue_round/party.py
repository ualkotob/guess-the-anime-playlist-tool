"""Whichever party game (Abridged, Storyteller, Timeline, Imposter, Crossover, Higher or Lower, Majority, Fake Title, Fan Art, Hot Takes, Who'd Win?, Safe Bet, Plot Points, Vibe Check, Bidding War, Witness, Casting, Cash Out, Doodle Chain, Getting Warmer, Ranking, Not This Year, Bingo, Overlap, Key Frame) is queued or running, for transport, the menu and the UI.

Only one party game is queued or played at a time; these calls go to that one.
"""

from core.game_state import state
from _app_scripts.queue_round import (abridged, bidding_war, bingo, cash_out, casting, crossover, doodle_chain, fake_title, fan_art,
                                      getting_warmer,
                                      higher_lower, hot_takes, imposter, key_frame, majority, not_this_year, overlap, plot_points, ranking,
                                      safe_bet, storyteller, timeline, vibe_check, whod_win, witness)
from _app_scripts.queue_round.party_session import PartyMode, online  # noqa: F401  (re-exported for the menu)


# Retired modes stay registered so they can be played when the host chooses to show them.
MODES = (storyteller.MODE, timeline.MODE, imposter.MODE, crossover.MODE, higher_lower.MODE, majority.MODE,
         fake_title.MODE, fan_art.MODE, hot_takes.MODE, whod_win.MODE, safe_bet.MODE, plot_points.MODE,
         vibe_check.MODE, bidding_war.MODE, witness.MODE, casting.MODE, cash_out.MODE, getting_warmer.MODE,
         ranking.MODE, not_this_year.MODE, bingo.MODE, abridged.MODE, overlap.MODE, doodle_chain.MODE,
         key_frame.MODE)


def game_options():
    """Visible game choices for the web host, including any retired game in use."""
    return [{"key": mode.key, "label": mode.title, "retired": mode.retired,
             "status": "playing" if mode.active() else "queued" if mode.queued()
             else "preparing" if mode.queue_pending() else ""}
            for mode in sorted(MODES, key=lambda mode: mode.title.casefold()) if mode.visible()]


def set_show_retired_games(show):
    """Save the shared desktop/browser visibility preference."""
    if show == state.config.show_retired_party_games:
        return
    from _app_scripts.data import config_io
    from _app_scripts.bonus import answers

    state.config.show_retired_party_games = show
    config_io.save_config()
    answers._push_web_toggles()


def toggle_show_retired_games():
    set_show_retired_games(not state.config.show_retired_party_games)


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
