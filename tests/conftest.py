"""Shared pytest setup: make the repo root importable.

The app is run from the repo root (guess_the_anime.py chdirs there), so all
imports are rooted at the repo. Tests must see the same layout regardless of
where pytest is invoked from.
"""

import os
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

# Boards drawn in tests set off their real effects: SDL's dummy device plays them to nobody. Set before anything
# imports the app, which opens pygame's mixer as it loads.
os.environ["SDL_AUDIODRIVER"] = "dummy"


def _use_hidden_desktop():
    """Tests open real Tk windows: on Windows they go to a desktop of their own that's never shown, so none pops up or
    takes the keyboard from whoever is at the computer. Has to come before this thread's first window."""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.CreateDesktopW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_void_p, wintypes.DWORD,
                                      wintypes.DWORD, ctypes.c_void_p]
    user32.CreateDesktopW.restype = wintypes.HANDLE
    user32.SetThreadDesktop.argtypes = [wintypes.HANDLE]
    generic_all = 0x10000000
    desktop = user32.CreateDesktopW(f"gta-tests-{os.getpid()}", None, None, 0, generic_all, None)
    if not desktop or not user32.SetThreadDesktop(desktop):
        print(f"Test windows will show: no hidden desktop (error {ctypes.get_last_error()})", file=sys.stderr)


if sys.platform == "win32":
    _use_hidden_desktop()


import pytest


@pytest.fixture(autouse=True)
def _seats_in_join_order(monkeypatch):
    """Party games with a turn role shuffle the seats as they start; tests keep join order (seat0 first) unless
    they turn the shuffle back on (tests/test_party_seat_shuffle.py)."""
    from _app_scripts.queue_round.party_game import PartyGame

    monkeypatch.setattr(PartyGame, "SHUFFLE_SEATS", False)


@pytest.fixture(autouse=True)
def _no_scoreboard_teams(monkeypatch):
    """Party sessions look for the scoreboard's teams; tests never reach a real scoreboard, and teams never carry over
    from one test to the next (tests/test_party_teams.py brings back the real lookup with a stand-in scoreboard)."""
    from _app_scripts.queue_round import party_teams

    party_teams.reset()
    monkeypatch.setattr(party_teams, "_scoreboard", lambda now: (False, {}))
    yield
    party_teams.reset()
