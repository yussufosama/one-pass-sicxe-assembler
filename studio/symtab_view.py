"""
symtab_view.py - live SYMTAB and literal table                  [Member 3]

Shows the two tables of R2 as they are AFTER the current event:
  * a defined symbol has a green bar and a "defined" badge
  * an undefined symbol (forward reference) has an amber bar and a badge
    counting its pending references; click it to see the addresses that
    are waiting to be patched (its forward-reference list)
New rows slide in; rows flash when something happens to them.
"""

import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

from .animate import blend
from .theme import FONT_MONO_B, FONT_MONO_S, FONT_SMALL, FONT_TITLE



class SymbolPanel(tk.Frame):
    def __init__(self, parent, app):
        self.app, self.t = app, app.t
        super().__init__(parent, bg=self.t.panel)
        global ROW_H, SUB_H
        ROW_H, SUB_H = int(app.lh * 1.55), app.lh + 2
        self.badge_font = tkfont.Font(font=FONT_TITLE)
        self.canvas = tk.Canvas(self, bg=self.t.panel, highlightthickness=0)
        sb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.canvas.pack(fill="both", expand=True)

        self.state = None
        self.expanded = set()
        self.prev_keys = set()
        self.rows = []            # (y0, y1, key, tooltip)
        self.row_y = {}           # key -> y of the row center (canvas coords)
        self.row_bg = {}          # key -> rectangle id
        self.tags = {}

        c = self.canvas
        c.bind("<Button-1>", self._click)
        c.bind("<Motion>", self._motion)
        c.bind("<Leave>", lambda e: app.tip.hide())
        c.bind("<Configure>", lambda e: self._draw())
        c.bind("<MouseWheel>", lambda e: c.yview_scroll(int(-e.delta / 120), "units"))

    # ------------------------------------------------------------ render
    def render(self, state, animate_new=False):
        keys = {s["name"] for s in state["symtab"]} | {l["text"] for l in state["littab"]}
        new = (keys - self.prev_keys) if animate_new else set()
        self.prev_keys = keys
        self.state = state
        self._draw(new)

    def _tag(self, key):
        if key not in self.tags:
            self.tags[key] = f"r{len(self.tags)}"
        return self.tags[key]

    def _draw(self, new=()):
        c, t = self.canvas, self.t
        c.delete("all")
        self.rows, self.row_y, self.row_bg = [], {}, {}
        if self.state is None:
            return
        w = max(c.winfo_width(), 260)
        y = self._section("SYMTAB", 8, w)
        if not self.state["symtab"]:
            c.create_text(16, y + 10, text="(empty)", anchor="w", fill=t.faint, font=FONT_SMALL)
            y += 24
        for s in self.state["symtab"]:
            y = self._row(s["name"], s["address"], s["defined"], s["refs"], y, w, new)

        y = self._section("LITERAL TABLE", y + 10, w)
        if not self.state["littab"]:
            c.create_text(16, y + 10, text="(empty)", anchor="w", fill=t.faint, font=FONT_SMALL)
            y += 24
        for l in self.state["littab"]:
            y = self._row(l["text"], l["address"], l["placed"], l["refs"], y, w, new,
                          literal=l)
        c.configure(scrollregion=(0, 0, w, y + 10))

    def _section(self, title, y, w):
        c, t = self.canvas, self.t
        c.create_text(12, y + 8, text=title, anchor="w", fill=t.muted, font=FONT_TITLE)
        c.create_text(w - 12, y + 8, text="address", anchor="e", fill=t.faint, font=FONT_TITLE)
        c.create_line(12, y + 20, w - 12, y + 20, fill=t.border)
        return y + 26

    def _row(self, key, addr, ok, refs, y, w, new, literal=None):
        c, t = self.canvas, self.t
        tag = self._tag(key)
        open_ = key in self.expanded and refs
        bg = t.panel2 if open_ else t.panel
        self.row_bg[key] = c.create_rectangle(4, y, w - 4, y + ROW_H - 2, fill=bg, outline="",
                                              tags=(tag,))
        c.create_rectangle(4, y, 7, y + ROW_H - 2, fill=t.defined if ok else t.pending,
                           outline="", tags=(tag,))
        c.create_text(16, y + ROW_H / 2, text=key, anchor="w", fill=t.text,
                      font=FONT_MONO_B, tags=(tag,))
        addr_txt = f"{addr:06X}" if addr is not None else "------"
        c.create_text(w - 14, y + ROW_H / 2, text=addr_txt, anchor="e",
                      fill=t.text if addr is not None else t.faint, font=FONT_MONO_S, tags=(tag,))

        # status badge
        if ok:
            label, color = ("placed" if literal else "defined"), t.defined
        elif refs:
            label, color = f"{len(refs)} pending {'▾' if open_ else '▸'}", t.pending
        else:
            label, color = "pending", t.pending
        bx = w - 7 * self.app.cw - 22
        tw = self.badge_font.measure(label) + 16
        c.create_rectangle(bx - tw, y + 5, bx, y + ROW_H - 7, fill=blend(t.panel, color, .18),
                           outline=blend(t.panel, color, .55), tags=(tag,))
        c.create_text(bx - tw / 2, y + ROW_H / 2 - 1, text=label, fill=color, font=FONT_TITLE,
                      tags=(tag,))
        if literal:
            c.create_text(bx - tw - 8, y + ROW_H / 2, text=f"{literal['length']} B",
                          anchor="e", fill=t.muted, font=FONT_SMALL, tags=(tag,))

        if ok:
            tip = f"{key} = {addr:06X}" + (" (literal, placed in its pool)" if literal else
                                         " - defined, every reference is now backward")
        else:
            waiting = "\n".join(f"  {r['addr']:06X}  ({r['kind']}, line {r['line']})" for r in refs)
            tip = (f"{key} has no address yet. These instructions hold dummy zeros and wait "
                   f"to be patched:\n{waiting}\nClick to {'collapse' if open_ else 'expand'}.")
        self.rows.append((y, y + ROW_H, key, tip))
        self.row_y[key] = y + ROW_H / 2
        y += ROW_H

        if open_:
            for r in refs:
                c.create_text(30, y + SUB_H / 2, anchor="w", font=FONT_MONO_S, fill=t.pending,
                              text=f"↳ {r['addr']:06X}   {r['kind']:<4}  line {r['line']}",
                              tags=(tag,))
                y += SUB_H
            y += 4

        if key in new:                                   # slide in from the right
            self._slide(tag, key)
        return y

    # ------------------------------------------------------------ animation
    def _slide(self, tag, key):
        c, t = self.canvas, self.t
        offset = [36]
        c.move(tag, 36, 0)
        rect = self.row_bg.get(key)

        def frame(k):
            want = 36 * (1 - k)
            c.move(tag, want - offset[0], 0)
            offset[0] = want
            if rect and c.type(rect):
                c.itemconfig(rect, fill=blend(t.select, t.panel, k))
        self.app.anim.tween(260, frame)

    def flash_row(self, key, color):
        rect = self.row_bg.get(key)
        if rect is None:
            return
        base = self.canvas.itemcget(rect, "fill")
        self.app.anim.flash(lambda col: self.canvas.type(rect) and
                            self.canvas.itemconfig(rect, fill=col), color, base, 420)

    def anchor(self, key):
        """Screen position of the right side of a row (start of arrows)."""
        if key not in self.row_y:
            return None
        c = self.canvas
        y = self.row_y[key] - c.canvasy(0)
        if not 0 <= y <= c.winfo_height():
            return None
        return c.winfo_rootx() + c.winfo_width() - 8, c.winfo_rooty() + int(y)

    # ------------------------------------------------------------ mouse
    def _find(self, y):
        y = self.canvas.canvasy(y)
        for y0, y1, key, tip in self.rows:
            if y0 <= y < y1:
                return key, tip
        return None, None

    def _click(self, e):
        key, _ = self._find(e.y)
        if key is None:
            return
        self.expanded ^= {key}
        self._draw()

    def _motion(self, e):
        key, tip = self._find(e.y)
        if key:
            self.app.tip.show(e.x_root, e.y_root, tip)
        else:
            self.app.tip.hide()
