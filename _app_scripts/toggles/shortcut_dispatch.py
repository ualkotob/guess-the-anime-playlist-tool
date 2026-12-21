"""Runtime keyboard + mouse shortcut dispatch.

Owns the pynput on_press/on_release/on_mouse_* handlers and the in-flight
mouse-drag animation state (grow overlay + zoom filter). Reads cross-cutting
state (`disable_shortcuts` from state.controls; list_loaded, playlist, etc.)
directly from `state`; sibling collaborators are imported directly. The
playback-hub fns (seek_to/stop/play_pause/play_next/play_previous) are called on
the `transport` sibling directly. The runtime dispatch table
(built by `menu_builder.rebuild_shortcut_dispatch`) lives in
`state.shortcuts.dispatch`.
"""

import sys
import threading
import time
from collections import deque
import tkinter as tk
from core.app_logging import log_exception
from core.game_state import state
from pynput import keyboard, mouse

import _app_scripts.file.modal_guard as modal_guard
from _app_scripts.popout import popout_window
from _app_scripts.queue_round.lightning_rounds import (
    grow_overlay,
    peek_overlay,
    edge_overlay,
    filter_overlay,
    peek_dispatch,
)
from _app_scripts.search import search as search_ops
from _app_scripts.playlists import infinite as infinite
from _app_scripts.playback import transport
from _app_scripts.information import information_popup
from _app_scripts.toggles import shortcut_editor
from _app_scripts.ui import lists, menu_builder

# Mouse-drag animation state (owned here; grow_overlay resets via direct attr
# write — see grow_overlay.toggle_grow_overlay destroy path).
mouse_left_pressed = False
mouse_dragging_grow_overlay = False
mouse_dragging_zoom_filter = False
target_mouse_position = None
animation_after_id = None
zoom_filter_animation_after_id = None

_NAMED_SHORTCUT_KEYS = {
    keyboard.Key.backspace: "BackSpace",
    keyboard.Key.delete: "Delete",
    keyboard.Key.enter: "Return",
    keyboard.Key.space: " ",
    keyboard.Key.tab: "Tab",
}


def toggle_disable_shortcuts():
    state.controls.disable_shortcuts = not state.controls.disable_shortcuts
    print("Keyboard Shortcuts Disabled: " + str(state.controls.disable_shortcuts))
    # Close the search list if open so typed text doesn't trigger a search
    if state.lists.list_loaded in ["search", "search_add"]:
        lists._close_list(state.widgets.right_column)


def _keyboard_shortcuts_blocked():
    """Defer to dialogs, text inputs, and the editor's Tk key capture."""
    if modal_guard.is_modal_dialog_open() or popout_window.popout_searching:
        return True
    try:
        focused = state.widgets.root.focus_get()
    except (KeyError, tk.TclError):
        return False
    return focused is not None and (
        isinstance(focused, tk.Entry)
        or focused.winfo_toplevel().winfo_class() == shortcut_editor.WINDOW_CLASS
    )


def _shortcut_key(key):
    if isinstance(key, keyboard.KeyCode):
        # pynput can report Windows VK_NUMPAD0 through VK_NUMPAD9 without a char.
        if sys.platform == "win32" and key.vk is not None and 0x60 <= key.vk <= 0x69:
            return str(key.vk - 0x60)
        return key.char
    return _NAMED_SHORTCUT_KEYS.get(key)


def on_press(key):
    try:
        if _keyboard_shortcuts_blocked() or state.controls.disable_shortcuts:
            return
        if grow_overlay.grow_overlay_boxes:
            move_amount = 10  # pixels per key press
            if key == keyboard.Key.up:
                grow_overlay.move_grow_position(0, -move_amount)
            elif key == keyboard.Key.down:
                grow_overlay.move_grow_position(0, move_amount)
            elif key == keyboard.Key.left:
                grow_overlay.move_grow_position(-move_amount, 0)
            elif key == keyboard.Key.right:
                grow_overlay.move_grow_position(move_amount, 0)
        elif key == keyboard.Key.up:
            lists.list_move(-1)
        elif key == keyboard.Key.down:
            lists.list_move(1)

        shortcut = _shortcut_key(key)
        if (
            shortcut in ('-', '+')
            and shortcut not in state.shortcuts.dispatch
            and state.lists.list_loaded not in ("search", "search_add")
            and not state.metadata.playlist.get("infinite", False)
        ):
            offset = -1000 if shortcut == '-' else 1000
            state.widgets.player.set_time(state.widgets.player.get_time() + offset)
    except AttributeError as e:
        print(f"Error: {e}")


def on_release(key):
    try:
        if _keyboard_shortcuts_blocked():
            return

        shortcut = _shortcut_key(key)
        if state.controls.disable_shortcuts:
            if shortcut and shortcut == menu_builder.get_shortcut("enable_shortcuts"):
                toggle_disable_shortcuts()
            return

        if state.lists.list_loaded in ("search", "search_add"):
            if key == keyboard.Key.esc:
                search_ops.search(add=state.metadata.playlist.get("infinite", False))
            elif key == keyboard.Key.backspace:
                if search_ops.search_term != "":
                    search_ops.search_term = search_ops.search_term[:-1]
                search_ops.search(True, add=state.metadata.playlist.get("infinite", False))
            elif key == keyboard.Key.space:
                search_ops.search_term = search_ops.search_term + " "
                search_ops.search(True, add=state.metadata.playlist.get("infinite", False))
            elif key == keyboard.Key.enter:
                lists.list_select()
                search_ops.search_term = ""
                lists.list_unload(state.widgets.right_column)
            elif isinstance(key, keyboard.KeyCode) and shortcut:
                search_ops.search_term = search_ops.search_term + shortcut
                search_ops.search(True, add=state.metadata.playlist.get("infinite", False))
            return

        cmd = state.shortcuts.dispatch.get(shortcut)
        if cmd:
            if (
                key == keyboard.Key.backspace
                and shortcut == menu_builder.get_shortcut("blind")
                and (peek_overlay.peek_overlay1 or edge_overlay.edge_overlay_box
                     or grow_overlay.grow_overlay_boxes or filter_overlay.filter_vf_active)
            ):
                peek_dispatch.toggle_peek()
            else:
                cmd()
        elif key == keyboard.Key.right and not grow_overlay.grow_overlay_boxes:
            transport.play_next()
        elif key == keyboard.Key.left and not grow_overlay.grow_overlay_boxes:
            transport.play_previous()
        elif key == keyboard.Key.space:
            transport.play_pause()
        elif key == keyboard.Key.esc:
            transport.stop()
        elif key == keyboard.Key.tab:
            state.widgets.player.toggle_fullscreen()
        elif key == keyboard.Key.enter:
            lists.list_select()
        elif shortcut == '+':
            peek_dispatch.toggle_peek()
        elif shortcut and len(shortcut) == 1 and shortcut.isdecimal():
            # Unassigned digits select list entries or seek in 10% increments.
            digit = int(shortcut)
            if state.lists.list_loaded and state.lists.list_loaded != "playlist":
                state.lists.list_index = digit - 1
                lists.list_select()
            else:
                transport.seek_to(state.widgets.player.get_length() * digit // 10)
        elif state.metadata.playlist.get("infinite") and shortcut in ('<', ','):
            if state.metadata.playlist["difficulty"] > 0:
                state.metadata.playlist["difficulty"] -= 1
                state.playlist_ui.difficulty_dropdown.current(state.metadata.playlist["difficulty"])
                infinite.select_difficulty()
        elif state.metadata.playlist.get("infinite") and shortcut in ('>', '.'):
            if state.metadata.playlist["difficulty"] < len(state.playlist_ui.difficulty_options) - 1:
                state.metadata.playlist["difficulty"] += 1
                state.playlist_ui.difficulty_dropdown.current(state.metadata.playlist["difficulty"])
                infinite.select_difficulty()
    except AttributeError as e:
        print(f"Error: {e}")


def smooth_move_zoom_filter_overlay():
    """Smoothly animate the zoom crop centre toward the target mouse position."""
    global zoom_filter_animation_after_id
    if not mouse_dragging_zoom_filter or not target_mouse_position:
        zoom_filter_animation_after_id = None
        return
    tx, ty = target_mouse_position
    # Normalise relative to the mpv player window so windowed mode works correctly
    try:
        mx, my, mw, mh = information_popup._get_mpv_window_rect()
    except Exception:
        mx, my, mw, mh = 0, 0, state.widgets.root.winfo_screenwidth(), state.widgets.root.winfo_screenheight()
    if mw <= 0 or mh <= 0:
        mx, my, mw, mh = 0, 0, state.widgets.root.winfo_screenwidth(), state.widgets.root.winfo_screenheight()
    norm_x = (tx - mx) / mw - 0.5
    norm_y = (ty - my) / mh - 0.5
    norm_x = max(-0.45, min(0.45, norm_x))
    norm_y = max(-0.45, min(0.45, norm_y))
    lerp = 0.15
    filter_overlay._filter_zoom_offset[0] += (norm_x - filter_overlay._filter_zoom_offset[0]) * lerp
    filter_overlay._filter_zoom_offset[1] += (norm_y - filter_overlay._filter_zoom_offset[1]) * lerp
    # force cache miss so vf is actually updated
    filter_overlay._filter_vf_last = None
    try:
        filter_overlay.toggle_filter_vf(filter_overlay._filter_vf_variant, filter_overlay._filter_vf_last_progress[0])
    except Exception:
        pass
    dist = ((norm_x - filter_overlay._filter_zoom_offset[0])**2 + (norm_y - filter_overlay._filter_zoom_offset[1])**2) ** 0.5
    if mouse_dragging_zoom_filter and dist > 0.003:
        zoom_filter_animation_after_id = state.widgets.root.after(16, smooth_move_zoom_filter_overlay)
    else:
        zoom_filter_animation_after_id = None


def smooth_move_grow_overlay():
    """Smoothly animate the grow overlay toward the target mouse position."""
    global animation_after_id

    if not mouse_dragging_grow_overlay or not target_mouse_position:
        animation_after_id = None
        return

    current_x, current_y = grow_overlay.grow_position if grow_overlay.grow_position else (0, 0)
    raw_target_x, raw_target_y = target_mouse_position

    # Convert screen coordinates to OSD (mpv client area) coordinates
    try:
        mpv_ox, mpv_oy, mpv_ow, mpv_oh = information_popup._get_mpv_window_rect()
    except Exception:
        mpv_ox, mpv_oy = 0, 0
    osd_target_x = raw_target_x - mpv_ox
    osd_target_y = raw_target_y - mpv_oy

    lerp_factor = 0.15  # Adjust this value: lower = smoother/slower, higher = faster
    new_x = current_x + (osd_target_x - current_x) * lerp_factor
    new_y = current_y + (osd_target_y - current_y) * lerp_factor

    # Update position
    grow_overlay.grow_position = (int(new_x), int(new_y))
    grow_overlay.toggle_grow_overlay(block_percent=grow_overlay.last_grow_block_percent, position=grow_overlay.grow_position)

    distance = ((osd_target_x - new_x) ** 2 + (osd_target_y - new_y) ** 2) ** 0.5
    if mouse_dragging_grow_overlay and distance > 2:  # Stop when very close
        animation_after_id = state.widgets.root.after(16, smooth_move_grow_overlay)  # ~60 FPS
    else:
        animation_after_id = None


def on_mouse_click(x, y, button, pressed):
    """Handle mouse click events."""
    global mouse_left_pressed, mouse_dragging_grow_overlay, mouse_dragging_zoom_filter, target_mouse_position, animation_after_id

    if pressed:
        if button == mouse.Button.left:
            mouse_left_pressed = True
            if grow_overlay.grow_overlay_boxes:
                mx, my, mw, mh = information_popup._get_mpv_window_rect()
                if mx <= x < mx + mw and my <= y < my + mh:
                    mouse_dragging_grow_overlay = True
                    target_mouse_position = (x, y)
                    if animation_after_id is None:
                        smooth_move_grow_overlay()
            elif filter_overlay.filter_vf_active and filter_overlay._filter_vf_variant == 'zoom':
                mx, my, mw, mh = information_popup._get_mpv_window_rect()
                if mx <= x < mx + mw and my <= y < my + mh:
                    mouse_dragging_zoom_filter = True
                    target_mouse_position = (x, y)
                    if zoom_filter_animation_after_id is None:
                        smooth_move_zoom_filter_overlay()

        elif button == mouse.Button.right:
            peek_dispatch.widen_peek()
    else:
        if button == mouse.Button.left:
            mouse_left_pressed = False
            mouse_dragging_grow_overlay = False
            mouse_dragging_zoom_filter = False
            target_mouse_position = None
            # Cancel animation
            if animation_after_id:
                state.widgets.root.after_cancel(animation_after_id)
                animation_after_id = None
        # Add your mouse release handling logic here


def on_mouse_move(x, y):
    """Handle mouse move events - set target position for smooth animation."""
    global target_mouse_position

    # If left mouse is pressed and we're dragging the grow overlay
    if mouse_dragging_grow_overlay and mouse_left_pressed:
        mx, my, mw, mh = information_popup._get_mpv_window_rect()
        if mx <= x < mx + mw and my <= y < my + mh:
            target_mouse_position = (x, y)
            if animation_after_id is None:
                smooth_move_grow_overlay()
    elif mouse_dragging_zoom_filter and mouse_left_pressed:
        mx, my, mw, mh = information_popup._get_mpv_window_rect()
        if mx <= x < mx + mw and my <= y < my + mh:
            target_mouse_position = (x, y)
            if zoom_filter_animation_after_id is None:
                smooth_move_zoom_filter_overlay()


_input_events = deque()
_input_lock = threading.Lock()


def _queue_input(handler, *args):
    # Windows waits for global hooks to return before delivering input to
    # other programs. Even root.after() can block here while Tk is busy.
    if handler in (on_press, on_release) and modal_guard.is_modal_dialog_open():
        return
    with _input_lock:
        if handler is on_mouse_move and _input_events and _input_events[-1][0] is on_mouse_move:
            _input_events.pop()
        _input_events.append((handler, args))


def _queue_mouse_move(x, y):
    if grow_overlay.grow_overlay_boxes or filter_overlay.filter_vf_active:
        _queue_input(on_mouse_move, x, y)


def _dispatch_input():
    # A shortcut can open a nested Tk event loop for a modal dialog.
    state.widgets.root.after(16, _dispatch_input)
    deadline = time.monotonic() + 0.008
    try:
        while time.monotonic() < deadline:
            with _input_lock:
                if not _input_events:
                    break
                handler, args = _input_events.popleft()
            handler(*args)
    except Exception:
        log_exception("Failed to dispatch a global input event")


# Module-level refs keep the pynput listener threads alive for the app's lifetime.
keyboard_listener = None
mouse_listener = None


def start_listeners():
    """Start the global input hooks and their dispatching. Called once at startup from guess_the_anime.py."""
    start_hooks()
    state.widgets.root.after(16, _dispatch_input)


def stop_hooks():
    """Take the global hooks out for a while, so the app can't hold up the PC's input. Shortcuts don't work meanwhile."""
    global keyboard_listener, mouse_listener
    for listener in (keyboard_listener, mouse_listener):
        if listener is not None:
            listener.stop()
    keyboard_listener = mouse_listener = None


def start_hooks():
    """Create and start the global pynput keyboard + mouse listeners.

    The listeners run in their own threads and dispatch to the
    on_press/on_release/on_mouse_* handlers in this module.
    """
    global keyboard_listener, mouse_listener
    keyboard_listener = keyboard.Listener(
        on_press=lambda key: _queue_input(on_press, key),
        on_release=lambda key: _queue_input(on_release, key))
    keyboard_listener.start()

    mouse_listener = mouse.Listener(
        on_click=lambda x, y, button, pressed: _queue_input(on_mouse_click, x, y, button, pressed),
        on_move=_queue_mouse_move)
    mouse_listener.start()
