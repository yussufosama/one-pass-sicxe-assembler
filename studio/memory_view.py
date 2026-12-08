"""
memory_view.py - memory after loading, filled byte by byte       [Member 4]

The grid shows what the loader would put in memory if it loaded the object
records produced SO FAR. Correction records overwrite earlier bytes, exactly
like the loader does. Long empty areas (RESW/RESB) are collapsed.

    ··  nothing loaded here (yet)       amber  dummy zeros, waiting
    teal  patched by a correction        highlight  linked to the selected line
"""

import tkinter as tk
from tkinter import ttk

from .animate import blend
from .theme import FONT_MONO_S, FONT_SMALL, FONT_TITLE


class MemoryView(tk.Frame):
    def __init__(self, parent, app):
        self.app, self.t = app, app.t
        super().__init__(parent, bg=self.t.panel)
        # cell sizes from the real font size (sharp on high-DPI screens)
        self.CW, self.CH = 2 * app.cw + 9, app.lh + 3
        self.LEFT, self.TOP = 6 * app.cw + 18, app.lh + 6
        self.canvas = tk.Canvas(self, bg=self.t.panel, highlightthickness=0)
        sb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.canvas.pack(fill="both", expand=True)
        self.cells = {}            # addr -> (rect id, text id)
        self.item_addr = {}        # canvas item -> addr
        self.base = {}             # addr -> current base fill color
        c = self.canvas
        c.bind("<Button-1>", self._click)
        c.bind("<Motion>", self._motion)
        c.bind("<Leave>", lambda e: app.tip.hide())
        c.bind("<MouseWheel>", lambda e: c.yview_scroll(int(-e.delta / 120), "units"))

    def layout(self, start, end, final_memory):
        """Build the grid once per assembly (positions stay stable while stepping)."""
        c, t = self.canvas, self.t
        CW, CH, LEFT, TOP = self.CW, self.CH, self.LEFT, self.TOP
        c.delete("all")
        self.cells, self.base, self.item_addr = {}, {}, {}
        for k in range(16):
            c.create_text(LEFT + k * CW + CW / 2, TOP / 2, text=f"{k:X}", fill=t.faint,
                          font=FONT_TITLE)
        if end <= start:
            c.create_text(12, TOP + 12, text="(empty program)", anchor="w", fill=t.faint,
                          font=FONT_SMALL)
            return
        first_row, last_row = start // 16, (end - 1) // 16
        used = {a // 16 for a in final_memory}
        y, row = TOP, first_row
        while row <= last_row:
            if row not in used:                       # collapse a run of empty rows
                run_end = row
                while run_end + 1 <= last_row and run_end + 1 not in used:
                    run_end += 1
                if run_end - row >= 1:
                    size = (run_end - row + 1) * 16
                    c.create_text(LEFT, y + CH / 2, anchor="w", fill=t.faint, font=FONT_SMALL,
                                  text=f"···  {row * 16:06X}-{run_end * 16 + 15:06X}  "
                                       f"({size} bytes, nothing loaded: RESW/RESB)  ···")
                    y += CH + 2
                    row = run_end + 1
                    continue
            c.create_text(LEFT - 8, y + CH / 2, text=f"{row * 16:06X}", anchor="e",
                          fill=t.muted, font=FONT_MONO_S)
            for k in range(16):
                a = row * 16 + k
                x = LEFT + k * CW
                inside = start <= a < end
                r = c.create_rectangle(x + 1, y + 1, x + CW - 1, y + CH - 1,
                                       fill=t.panel2 if inside else t.panel, outline="")
                tx = c.create_text(x + CW / 2, y + CH / 2, text="··" if inside else "",
                                   fill=t.faint, font=FONT_MONO_S)
                if inside:
                    self.cells[a] = (r, tx)
                    self.item_addr[r] = self.item_addr[tx] = a
                    self.base[a] = t.panel2
            y += CH + 2
            row += 1
        c.configure(scrollregion=(0, 0, LEFT + 16 * CW + 10, y + 6))

    def update(self, memory, pending, patched, linked):
        c, t = self.canvas, self.t
        for a, (r, tx) in self.cells.items():
            if a in memory:
                if a in linked:
                    fill, fg = t.linked, t.text
                elif a in pending:
                    fill, fg = blend(t.panel2, t.pending, .22), t.pending
                elif a in patched:
                    fill, fg = blend(t.panel2, t.patched, .22), t.patched
                else:
                    fill, fg = t.panel2, t.text
                c.itemconfig(r, fill=fill)
                c.itemconfig(tx, text=memory[a], fill=fg)
            else:
                fill = t.linked if a in linked else t.panel2
                c.itemconfig(r, fill=fill)
                c.itemconfig(tx, text="··", fill=t.faint)
            self.base[a] = fill

    def flash(self, addrs, color, ms=520):
        c = self.canvas
        targets = [(self.cells[a][0], self.base[a]) for a in addrs if a in self.cells]
        if not targets:
            return
        self.see(min(addrs))

        def frame(k):
            for rect, base in targets:
                c.itemconfig(rect, fill=blend(color, base, k))
        self.app.anim.tween(ms, frame)

    def see(self, addr):
        if addr not in self.cells:
            return
        c = self.canvas
        y0 = c.coords(self.cells[addr][0])[1]
        top, bottom = c.canvasy(0), c.canvasy(c.winfo_height())
        if not top + 10 <= y0 <= bottom - 30:
            region = c.cget("scrollregion").split()
            if region:
                total = float(region[3]) or 1
                c.yview_moveto(max(0, (y0 - c.winfo_height() / 3) / total))

    def point(self, addr):
        if addr not in self.cells:
            return None
        self.see(addr)
        self.canvas.update_idletasks()
        x0, y0, x1, y1 = self.canvas.coords(self.cells[addr][0])
        c = self.canvas
        return (c.winfo_rootx() + int(x0 - c.canvasx(0)) + 2,
                c.winfo_rooty() + int((y0 + y1) / 2 - c.canvasy(0)))

    # ------------------------------------------------------------ mouse
    def _addr_at(self, e):
        c = self.canvas
        x, y = c.canvasx(e.x), c.canvasy(e.y)
        for item in c.find_overlapping(x, y, x, y):
            if item in self.item_addr:
                return self.item_addr[item]
        return None

    def _click(self, e):
        a = self._addr_at(e)
        if a is not None:
            self.app.link_address(a, None, "M")

    def _motion(self, e):
        a = self._addr_at(e)
        if a is None:
            self.app.tip.hide()
            return
        val = self.canvas.itemcget(self.cells[a][1], "text")
        line = self.app.addr_line_final.get(a)
        self.app.tip.show(e.x_root, e.y_root, f"address {a:06X} = {val}"
                          + (f"\nfrom source line {line}" if line else ""))
