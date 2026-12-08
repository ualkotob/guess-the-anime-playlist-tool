import tkinter as tk
import tkinter.font as tkfont

import pytest

from _app_scripts.ui.main_window import TK_SCALING_96_DPI, pin_tk_scaling


@pytest.fixture
def root():
    try:
        window = tk.Tk()
    except tk.TclError:
        pytest.skip("Tk is unavailable")
    window.withdraw()
    yield window
    window.destroy()


def test_pinned_scaling_ignores_windows_display_scaling(root):
    root.tk.call("tk", "scaling", TK_SCALING_96_DPI)
    designed = tkfont.Font(root=root, family="Arial", size=70).measure("Synopsis")

    # What Tk reads on a 4K screen at 150% once pyautogui makes the process DPI-aware.
    root.tk.call("tk", "scaling", 144 / 72)
    assert root.winfo_fpixels("1i") == pytest.approx(144, abs=1)

    pin_tk_scaling(root)
    assert root.winfo_fpixels("1i") == pytest.approx(96, abs=1)
    assert tkfont.Font(root=root, family="Arial", size=70).measure("Synopsis") == designed
    default = tkfont.nametofont("TkDefaultFont", root=root)
    assert default.metrics("linespace") < 20
