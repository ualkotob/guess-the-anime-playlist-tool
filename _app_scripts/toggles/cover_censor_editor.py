"""The cover censor editor: the video censor editor's counterpart for anime covers (format in cover_censors).

The cover shows large on the left: drag on it to draw a box, click a box to pick it, drag it to move it, drag
its corner to resize it; Delete removes it and the arrow keys nudge it. On the right, each box's size, shape,
position and colour, as in the censor editor. Start from the anime playing now, search for one, or step
through the covers nobody has checked yet. SAVE stores your entry (checked); "No title" saves the cover as
checked with no boxes.
"""

import copy
import threading
import tkinter as tk
from io import BytesIO
from tkinter import colorchooser, messagebox

import requests
from PIL import Image, ImageDraw, ImageTk

from core.game_state import state
from _app_scripts.toggles import cover_censors

CANVAS_H = 640
FONT = ("Arial", 13)
SMALL = ("Arial", 11)
FG, BG = "white", "black"
SELECTED = "#ffc428"
OUTLINE = "#ff4060"
HANDLE = 10             # px around a picked box's bottom-right corner that resize it

_editor = None


def open_cover_censor_editor(mal_id=None):
    """Open the editor (on the anime playing now, unless given one); a second call brings it to the front."""
    global _editor
    if _editor is not None and _editor.window.winfo_exists():
        _editor.window.lift()
        if mal_id:
            _editor.load(str(mal_id))
        return
    _editor = CoverCensorEditor(mal_id)


class CoverCensorEditor:
    def __init__(self, mal_id=None):
        from _app_scripts.ui import windowing

        self.window = tk.Toplevel(state.widgets.root, bg=state.colors.BACKGROUND_COLOR)
        self.window.title("Cover Censor Editor")
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.mal_id = None
        self.cover_url = ""
        self.image = None           # the cover, full size
        self.scale = 1.0
        self.boxes = []
        self.selected = None
        self.drag = None            # ("new" | "move" | "resize", start x, start y, box before)
        self.photo = None
        self.order = None           # every cover, most-watched first, for "next unchecked"
        self.load_token = 0
        self._build()
        windowing.get_window_position_and_setup(self.window)
        self.load(str(mal_id) if mal_id else self._playing_mal())

    # ── layout ────────────────────────────────────────────────────────────
    def _button(self, parent, text, command, **options):
        style = {"font": FONT, "bg": BG, "fg": FG, "activebackground": "#333", "activeforeground": FG}
        return tk.Button(parent, text=text, command=command, **{**style, **options})

    def _build(self):
        window = self.window
        top = tk.Frame(window, bg=window["bg"])
        top.grid(row=0, column=0, columnspan=2, sticky="ew", padx=10, pady=(10, 4))
        self.title_label = tk.Label(top, text="", font=("Arial", 15, "bold"), bg=window["bg"], fg=FG, anchor="w")
        self.title_label.pack(side="left", fill="x", expand=True)
        self._button(top, "NOW PLAYING", lambda: self.load(self._playing_mal())).pack(side="left", padx=2)
        self._button(top, "SEARCH", self.open_search).pack(side="left", padx=2)
        self._button(top, "NEXT UNCHECKED ►", self.next_unchecked).pack(side="left", padx=2)

        self.canvas = tk.Canvas(window, width=round(CANVAS_H * .7), height=CANVAS_H, bg="#111", highlightthickness=0)
        self.canvas.grid(row=1, column=0, padx=10, pady=4, sticky="n")
        self.canvas.bind("<ButtonPress-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._motion)
        self.canvas.bind("<ButtonRelease-1>", self._release)
        window.bind("<Delete>", lambda _event: self.delete_box(self.selected))
        for key, (dx, dy) in {"<Left>": (-.5, 0), "<Right>": (.5, 0), "<Up>": (0, -.5), "<Down>": (0, .5)}.items():
            window.bind(key, lambda _event, dx=dx, dy=dy: self.nudge(dx, dy))

        side = tk.Frame(window, bg=window["bg"])
        side.grid(row=1, column=1, padx=(0, 10), pady=4, sticky="nsew")
        self.status = tk.Label(side, text="", font=SMALL, bg=window["bg"], fg="#bbb", justify="left", anchor="w",
                               wraplength=430)
        self.status.pack(fill="x", pady=(0, 6))
        self.preview = tk.BooleanVar(value=True)
        tk.Checkbutton(side, text="Show the censored cover", variable=self.preview, command=self.redraw, font=SMALL,
                       bg=window["bg"], fg=FG, selectcolor="#252525", activebackground=window["bg"]).pack(anchor="w")
        self.rows = tk.Frame(side, bg=window["bg"])
        self.rows.pack(fill="x", pady=6)
        actions = tk.Frame(side, bg=window["bg"])
        actions.pack(fill="x", pady=(8, 0))
        self._button(actions, "+ ADD BOX", self.add_box).pack(side="left", padx=2)
        self._button(actions, "NO TITLE", self.save_no_title).pack(side="left", padx=2)
        self._button(actions, "USE SHIPPED", self.use_shipped).pack(side="left", padx=2)
        self._button(actions, "SAVE", self.save, bg="#226622").pack(side="right", padx=2)

    # ── which cover ───────────────────────────────────────────────────────
    @staticmethod
    def _playing_mal():
        data = state.playback.currently_playing.get("data") or {}
        return str(data.get("mal") or "") or None

    def _title(self, data):
        from _app_scripts.file.metadata import metadata_display
        return metadata_display.get_display_title(data)

    def load(self, mal_id):
        data = state.metadata.anime_metadata.get(str(mal_id)) if mal_id else None
        if not data or not data.get("cover"):
            self.title_label.config(text="No anime (play one, or use SEARCH)")
            return
        self.mal_id, self.cover_url = str(mal_id), data["cover"]
        self.title_label.config(text=f"{self._title(data)}  ·  MAL {mal_id}")
        found = cover_censors.entries().get(self.mal_id)
        fresh = cover_censors.entry(self.mal_id, self.cover_url)
        self.boxes = copy.deepcopy((fresh or {}).get("boxes") or [])
        self.selected = 0 if self.boxes else None
        mine = self.mal_id in cover_censors.own_entries()
        if found and not fresh:
            note = "Its censors were drawn on an older cover (MAL replaced it): draw them again."
        elif fresh:
            note = (("Your entry" if mine else "Shipped entry") + (", checked." if fresh.get("checked") else ", not checked yet.")
                    + ("" if fresh.get("boxes") else " No title on this cover."))
        else:
            note = "No censors yet."
        self.status.config(text=note)
        self.image = None
        self.redraw()
        self.load_token += 1
        token, url = self.load_token, self.cover_url

        def fetch():
            try:
                response = requests.get(url, timeout=20)
                response.raise_for_status()
                image = Image.open(BytesIO(response.content)).convert("RGB")
            except Exception as error:
                image = error
            state.widgets.root.after(0, lambda: self._loaded(token, image))
        threading.Thread(target=fetch, daemon=True).start()

    def _loaded(self, token, image):
        if token != self.load_token or not self.window.winfo_exists():
            return
        if isinstance(image, Exception):
            self.status.config(text=f"Couldn't load the cover: {image}")
            return
        self.image = image
        self.scale = CANVAS_H / image.height
        self.canvas.config(width=round(image.width * self.scale), height=CANVAS_H)
        self.redraw()

    def next_unchecked(self):
        if self.order is None:      # the most-watched first: they come up in cover rounds most
            def members(data):
                try:
                    return int(str(data.get("members") or 0).replace(",", ""))
                except ValueError:
                    return 0
            self.order = sorted((key for key, data in state.metadata.anime_metadata.items() if data.get("cover")),
                                key=lambda key: -members(state.metadata.anime_metadata[key]))
        start = self.order.index(self.mal_id) + 1 if self.mal_id in self.order else 0
        for key in self.order[start:] + self.order[:start]:
            if not cover_censors.is_checked(key, state.metadata.anime_metadata[key].get("cover")):
                self.load(key)
                return
        messagebox.showinfo("Cover Censor Editor", "Every cover has been checked.", parent=self.window)

    def open_search(self):
        popup = tk.Toplevel(self.window, bg=self.window["bg"])
        popup.title("Find an anime")
        query = tk.StringVar()
        entry = tk.Entry(popup, textvariable=query, font=FONT, width=40, bg="#222", fg=FG, insertbackground=FG)
        entry.pack(padx=10, pady=(10, 4), fill="x")
        results = tk.Listbox(popup, font=SMALL, width=60, height=16, bg="#111", fg=FG, selectbackground="#3a7abf")
        results.pack(padx=10, pady=(0, 10), fill="both", expand=True)
        found = []

        def refresh(*_args):
            text = query.get().strip().casefold()
            found.clear()
            results.delete(0, "end")
            if len(text) < 2:
                return
            for key, data in state.metadata.anime_metadata.items():
                names = [data.get("eng_title"), data.get("title"), *(data.get("synonyms") or ())]
                if data.get("cover") and any(text in str(name or "").casefold() for name in names):
                    found.append(key)
                    checked = "✓ " if cover_censors.is_checked(key, data["cover"]) else ""
                    results.insert("end", f"{checked}{self._title(data)}  ({data.get('season') or data.get('type') or ''})")
                    if len(found) >= 60:
                        break

        def choose(_event=None):
            picked = results.curselection()
            if picked:
                self.load(found[picked[0]])
                popup.destroy()
        query.trace_add("write", refresh)
        results.bind("<Double-Button-1>", choose)
        results.bind("<Return>", choose)
        results.bind("<KP_Enter>", choose)
        entry.bind("<Return>", lambda _event: (results.selection_set(0), choose()) if found else None)
        entry.bind("<KP_Enter>", lambda _event: (results.selection_set(0), choose()) if found else None)
        entry.focus_set()

    # ── boxes on the canvas ───────────────────────────────────────────────
    def _rect(self, box):
        """A box's corners on the canvas."""
        left, top, right, bottom = cover_censors.box_rect(box, self.image.width, self.image.height)
        return left * self.scale, top * self.scale, right * self.scale, bottom * self.scale

    def _box_from(self, left, top, right, bottom):
        """A box (in the stored format) from corners on the canvas, keeping the current one's colour and shape."""
        width, height = self.image.width, self.image.height
        left, right = sorted((max(0, min(left, right) / self.scale), min(width, max(left, right) / self.scale)))
        top, bottom = sorted((max(0, min(top, bottom) / self.scale), min(height, max(top, bottom) / self.scale)))
        box_w, box_h = right - left, bottom - top
        return {"size_w": round(100 * box_w / width, 2), "size_h": round(100 * box_h / height, 2),
                "pos_x": round(100 * left / (width - box_w), 2) if width - box_w > .5 else 50.0,
                "pos_y": round(100 * top / (height - box_h), 2) if height - box_h > .5 else 50.0}

    def redraw(self):
        self.canvas.delete("all")
        if self.image is None:
            self.canvas.create_text(int(self.canvas["width"]) / 2, CANVAS_H / 2, text="Loading the cover…",
                                    fill="#888", font=FONT)
            self._rows()
            return
        shown = cover_censors.draw_boxes(self.image, self.boxes) if self.preview.get() else self.image.convert("RGBA")
        shown = shown.resize((round(self.image.width * self.scale), CANVAS_H), Image.Resampling.LANCZOS)
        if not self.preview.get() and self.boxes:      # outlines only: the title stays readable underneath
            draw = ImageDraw.Draw(shown)
            for box in self.boxes:
                draw.rectangle(self._rect(box), outline=OUTLINE, width=2)
        self.photo = ImageTk.PhotoImage(shown)
        self.canvas.create_image(0, 0, image=self.photo, anchor="nw")
        for index, box in enumerate(self.boxes):
            left, top, right, bottom = self._rect(box)
            color = SELECTED if index == self.selected else OUTLINE
            self.canvas.create_rectangle(left, top, right, bottom, outline=color, width=2, dash=None if index == self.selected else (4, 3))
            if index == self.selected:
                self.canvas.create_rectangle(right - HANDLE, bottom - HANDLE, right, bottom, fill=SELECTED, outline="")
        self._rows()

    def _hit(self, x, y):
        for index in reversed(range(len(self.boxes))):
            left, top, right, bottom = self._rect(self.boxes[index])
            if left <= x <= right and top <= y <= bottom:
                return index
        return None

    def _press(self, event):
        if self.image is None:
            return
        if self.selected is not None and self.selected < len(self.boxes):
            _left, _top, right, bottom = self._rect(self.boxes[self.selected])
            if right - HANDLE <= event.x <= right + 3 and bottom - HANDLE <= event.y <= bottom + 3:
                self.drag = ("resize", event.x, event.y, dict(self.boxes[self.selected]))
                return
        hit = self._hit(event.x, event.y)
        if hit is not None:
            self.selected = hit
            self.drag = ("move", event.x, event.y, dict(self.boxes[hit]))
        else:
            self.drag = ("new", event.x, event.y, None)
        self.redraw()

    def _motion(self, event):
        if not self.drag or self.image is None:
            return
        kind, start_x, start_y, before = self.drag
        if kind == "new":
            self.canvas.delete("rubber")
            self.canvas.create_rectangle(start_x, start_y, event.x, event.y, outline=SELECTED, width=2, tags="rubber")
            return
        left, top, right, bottom = self._rect(before)
        if kind == "move":
            dx, dy = event.x - start_x, event.y - start_y
            dx = max(-left, min(dx, self.image.width * self.scale - right))
            dy = max(-top, min(dy, CANVAS_H - bottom))
            corners = (left + dx, top + dy, right + dx, bottom + dy)
        else:
            corners = (left, top, max(left + 4, event.x), max(top + 4, event.y))
        self.boxes[self.selected] = {**before, **self._box_from(*corners)}
        self.redraw()

    def _release(self, event):
        if not self.drag:
            return
        kind, start_x, start_y, _before = self.drag
        self.drag = None
        if kind == "new" and abs(event.x - start_x) > 4 and abs(event.y - start_y) > 4:
            self.boxes.append({**self._box_from(start_x, start_y, event.x, event.y), "color": None, "shape": None,
                               "rotation": None})
            self.selected = len(self.boxes) - 1
        self.redraw()

    def nudge(self, dx, dy):
        if self.selected is None or self.selected >= len(self.boxes) or self.image is None:
            return
        box = self.boxes[self.selected]
        box["pos_x"] = round(min(100.0, max(0.0, float(box.get("pos_x") or 0) + dx)), 2)
        box["pos_y"] = round(min(100.0, max(0.0, float(box.get("pos_y") or 0) + dy)), 2)
        self.redraw()

    # ── the box rows ──────────────────────────────────────────────────────
    def _rows(self):
        for widget in self.rows.winfo_children():
            widget.destroy()
        background = self.window["bg"]
        if not self.boxes:
            tk.Label(self.rows, text="No boxes. Drag on the cover to draw one.", font=SMALL, bg=background,
                     fg="#888").pack(anchor="w")
            return
        for index, box in enumerate(self.boxes):
            row = tk.Frame(self.rows, bg=background, highlightthickness=2,
                           highlightbackground=SELECTED if index == self.selected else background)
            row.pack(fill="x", pady=2)
            size = tk.StringVar(value=f"{box.get('size_w', 0)}x{box.get('size_h', 0)}")
            where = tk.StringVar(value=f"{box.get('pos_x', 0)}, {box.get('pos_y', 0)}, {box.get('rotation') or 0}")
            tk.Label(row, text=f"{index + 1}.", font=FONT, bg=background, fg=FG).pack(side="left", padx=(4, 2))
            size_entry = tk.Entry(row, textvariable=size, width=10, font=FONT, justify="center", bg=BG, fg=FG,
                                  insertbackground=FG)
            size_entry.pack(side="left", padx=2)
            shape = tk.Button(row, text="⬭" if box.get("shape") == "ellipse" else "▭", width=2, font=FONT,
                              bg=BG, fg=FG, command=lambda i=index: self.toggle_shape(i))
            shape.pack(side="left", padx=2)
            where_entry = tk.Entry(row, textvariable=where, width=13, font=FONT, justify="center", bg=BG, fg=FG,
                                   insertbackground=FG)
            where_entry.pack(side="left", padx=2)
            color = box.get("color")
            tk.Label(row, text="" if color else "AUTO", width=5, font=SMALL, bg=color or "#333", fg=FG,
                     relief="groove").pack(side="left", padx=2)
            tk.Button(row, text="PICK", font=SMALL, bg=BG, fg=FG, command=lambda i=index: self.pick_color(i)).pack(side="left")
            tk.Button(row, text="⟳", font=SMALL, bg=BG, fg=FG, command=lambda i=index: self.auto_color(i)).pack(side="left")
            tk.Button(row, text="❌", font=SMALL, bg=BG, fg="red", command=lambda i=index: self.delete_box(i)).pack(side="left", padx=2)
            for widget in (size_entry, where_entry):
                widget.bind("<Return>", lambda _event, i=index, s=size, w=where: self.apply_fields(i, s, w))
                widget.bind("<KP_Enter>", lambda _event, i=index, s=size, w=where: self.apply_fields(i, s, w))
                widget.bind("<FocusOut>", lambda _event, i=index, s=size, w=where: self.apply_fields(i, s, w))
            row.bind("<Button-1>", lambda _event, i=index: self.select(i))

    def apply_fields(self, index, size, where):
        if index >= len(self.boxes):
            return
        try:
            width, height = (float(part) for part in size.get().lower().replace(" ", "").split("x"))
            parts = [float(part) for part in where.get().replace(" ", "").split(",")]
            x, y, rotation = (parts + [0, 0, 0])[:3]
        except ValueError:
            self.redraw()
            return
        box = self.boxes[index]
        box.update(size_w=round(min(100, max(.1, width)), 2), size_h=round(min(100, max(.1, height)), 2),
                   pos_x=round(min(100, max(0, x)), 2), pos_y=round(min(100, max(0, y)), 2),
                   rotation=round(rotation, 2) or None)
        self.redraw()

    def select(self, index):
        self.selected = index
        self.redraw()

    def add_box(self):
        self.boxes.append({"pos_x": 50.0, "pos_y": 90.0, "size_w": 70.0, "size_h": 12.0, "color": None, "shape": None,
                           "rotation": None})
        self.selected = len(self.boxes) - 1
        self.redraw()

    def delete_box(self, index):
        if index is None or index >= len(self.boxes):
            return
        del self.boxes[index]
        self.selected = (min(index, len(self.boxes) - 1)) if self.boxes else None
        self.redraw()

    def toggle_shape(self, index):
        box = self.boxes[index]
        box["shape"] = None if box.get("shape") == "ellipse" else "ellipse"
        self.redraw()

    def pick_color(self, index):
        picked = colorchooser.askcolor(color=self.boxes[index].get("color") or "#808080", parent=self.window)
        if picked and picked[1]:
            self.boxes[index]["color"] = picked[1]
            self.redraw()

    def auto_color(self, index):
        self.boxes[index]["color"] = None
        self.redraw()

    # ── saving ────────────────────────────────────────────────────────────
    def save(self):
        if not self.mal_id:
            return
        cover_censors.save(self.mal_id, {"cover": self.cover_url, "checked": True, "boxes": self.boxes})
        self.status.config(text=f"Saved: your entry, checked, {len(self.boxes)} box(es).")

    def save_no_title(self):
        self.boxes, self.selected = [], None
        self.save()
        self.redraw()

    def use_shipped(self):
        if self.mal_id and self.mal_id in cover_censors.own_entries():
            if messagebox.askyesno("Cover Censor Editor", "Remove your entry for this cover, so the shipped one "
                                   "(if any) counts again?", parent=self.window):
                cover_censors.save(self.mal_id, None)
                self.load(self.mal_id)

    def close(self):
        global _editor
        self.window.destroy()
        _editor = None
