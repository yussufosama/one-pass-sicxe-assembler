"""
overlay.py - arrows drawn on top of the whole window             [Member 3]

When a forward reference is resolved, an arrow grows from the symbol's row
in SYMTAB to every place being patched (the memory cell and the bytes in
the object program). This is THE idea of a one-pass assembler: the address
arrives late and travels back to the instructions that waited for it.

Tkinter widgets cannot be drawn over each other, so the arrows live in a
borderless window whose background color is made transparent (Windows).
On other systems the arrows are skipped; the flashes still show.
"""

import sys
import tkinter as tk

KEY = "#ff00fe"     # this exact color becomes fully transparent


class ArrowOverlay:
    def __init__(self, root, app):
        self.root, self.app = root, app
        self.win = None
        self.ok = sys.platform == "win32"

    def _ensure(self):
        if self.win is not None or not self.ok:
            return
        try:
            self.win = tk.Toplevel(self.root)
            self.win.overrideredirect(True)
            self.win.attributes("-transparentcolor", KEY)
            self.win.attributes("-disabled", True)       # clicks go through
            self.win.transient(self.root)
            self.canvas = tk.Canvas(self.win, bg=KEY, highlightthickness=0)
            self.canvas.pack(fill="both", expand=True)
            self.win.withdraw()
        except tk.TclError:
            self.ok, self.win = False, None

    def arrows(self, src, targets, color, ms, done):
        """Grow arrows from src to each target (screen coordinates)."""
        targets = [p for p in targets if p]
        self._ensure()
        if not self.ok or not src or not targets or ms <= 10:
            done()
            return
        r = self.root
        x0, y0 = r.winfo_rootx(), r.winfo_rooty()
        w, h = r.winfo_width(), r.winfo_height()
        self.win.geometry(f"{w}x{h}+{x0}+{y0}")
        self.win.deiconify()
        self.win.lift()
        c = self.canvas
        c.delete("all")
        sx, sy = src[0] - x0, src[1] - y0
        c.create_oval(sx - 5, sy - 5, sx + 5, sy + 5, fill=color, outline="")
        lines = []
        for tx, ty in targets:
            tx, ty = tx - x0, ty - y0
            item = c.create_line(sx, sy, sx, sy, fill=color, width=3, arrow="last",
                                 arrowshape=(12, 14, 5), smooth=True, capstyle="round")
            lines.append((item, tx, ty))

        def frame(k):
            for item, tx, ty in lines:
                mx = (sx + tx) / 2
                my = min(sy, ty) - 40          # a gentle curve
                ex, ey = sx + (tx - sx) * k, sy + (ty - sy) * k
                cx, cy = sx + (mx - sx) * k, sy + (my - sy) * k
                c.coords(item, sx, sy, cx, cy, ex, ey)

        gen = self.app.anim._generation

        def finish():
            def later():
                if gen == self.app.anim._generation:     # not cancelled meanwhile
                    self.hide()
                    done()
            self.root.after(int(ms * 0.6), later)
        self.app.anim.tween(ms, frame, finish)

    def hide(self):
        if self.win is not None:
            self.canvas.delete("all")
            self.win.withdraw()

    def destroy(self):
        if self.win is not None:
            self.win.destroy()
            self.win = None
