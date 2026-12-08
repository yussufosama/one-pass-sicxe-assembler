"""
explainer.py - "why is this the object code?" panel             [Member 2]

Shows one piece of object code split into its fields:
    opcode bits | n i x b p e flags (colored toggles) | disp / address
plus HOW the address field was calculated (e.g. PC-relative TA - PC) and
WHY this format / addressing mode was chosen. All the text comes from the
engine (sicxe/explain.py + assembler.py): the GUI only draws it.
"""

import tkinter as tk
from tkinter import ttk

from .animate import blend
from .theme import FONT_BIG, FONT_MONO_S, FONT_SMALL, FONT_TITLE, FONT_UI_B

FORMAT_NAMES = {1: "Format 1", 2: "Format 2", 3: "Format 3", 4: "Format 4",
                5: "Format 5", 6: "Format 6", "word": "WORD data", "byte": "BYTE data",
                "literal": "Literal pool"}


class Explainer(tk.Frame):
    def __init__(self, parent, app):
        self.app, self.t = app, app.t
        super().__init__(parent, bg=self.t.panel)
        self.canvas = tk.Canvas(self, bg=self.t.panel, highlightthickness=0)
        sb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.canvas.pack(fill="both", expand=True)
        self.info, self.title, self.note = None, "", ""
        self.tips = {}
        c = self.canvas
        c.bind("<Configure>", lambda e: self._draw())
        c.bind("<Motion>", self._motion)
        c.bind("<Leave>", lambda e: app.tip.hide())
        c.bind("<MouseWheel>", lambda e: c.yview_scroll(int(-e.delta / 120), "units"))

    def show(self, info, title, note=""):
        self.info, self.title, self.note = info, title, note
        self._draw()

    def clear(self, text="Step through the program, or click any object code, to see it "
                         "explained here."):
        self.info, self.title, self.note = None, text, ""
        self._draw()

    # ------------------------------------------------------------ drawing
    def _tip(self, text):
        tag = f"tip{len(self.tips)}"
        self.tips[tag] = text
        return tag

    def _draw(self):
        c, t = self.canvas, self.t
        c.delete("all")
        self.tips = {}
        w = max(c.winfo_width(), 300)
        if self.info is None:
            c.create_text(14, 18, text=self.title, anchor="nw", width=w - 28,
                          fill=t.muted, font=FONT_SMALL)
            return
        info = self.info
        y = 10
        c.create_text(14, y, text=self.title, anchor="nw", fill=t.text, font=FONT_UI_B,
                      width=w - 28)
        y += 26
        # ---- the object code itself + badges
        code_id = c.create_text(14, y, text=info["code"], anchor="nw",
                                fill=t.pending if info["dummy"] else t.text, font=FONT_BIG)
        x = 14
        y = c.bbox(code_id)[3] + 6
        badges = [(FORMAT_NAMES.get(info["format"], str(info["format"])), t.accent,
                   "how many bytes and which layout")]
        if info["dummy"]:
            badges.append(("dummy zeros", t.pending,
                           "The address is not known yet: zeros now, a correction record "
                           "will rewrite this instruction later."))
        badges.append((f"mask {info['mask']}", t.patched if info["reloc"] else t.muted,
                       "Relocation mask of this item: "
                       + (f"the last {info['reloc']} hex digits are an address the loader "
                          f"must relocate" if info["reloc"] else "nothing to relocate")))
        by = y
        for text, color, tip in badges:
            tag = self._tip(tip)
            tid = c.create_text(x + 7, by, text=text, anchor="nw", fill=color,
                                font=FONT_TITLE, tags=(tag,))
            x0, y0, x1, y1 = c.bbox(tid)
            if x1 > w - 10 and x > 14:                 # wrap the badge row
                x, by = 14, y1 + 8
                c.coords(tid, x + 7, by)
                x0, y0, x1, y1 = c.bbox(tid)
            rid = c.create_rectangle(x0 - 7, y0 - 3, x1 + 7, y1 + 3,
                                     fill=blend(t.panel, color, .16),
                                     outline=blend(t.panel, color, .5), tags=(tag,))
            c.tag_lower(rid, tid)
            x = x1 + 16
        y = c.bbox("all")[3] + 16

        # ---- bit strip
        y = self._bits(info, y, w)

        # ---- how / why
        y = self._block("HOW IT WAS CALCULATED", [info["calc"]] if info["calc"] else [], y, w,
                        t.text)
        y = self._block("WHY THIS ENCODING", info["why"], y, w, t.text, bullets=True)
        if self.note:
            y = self._block("NOTE", [self.note], y, w, t.muted)
        c.configure(scrollregion=(0, 0, w, y + 10))

    def _bits(self, info, y, w):
        c, t = self.canvas, self.t
        bw = self.app.cw                       # width of one bit character
        lh = self.app.lh
        box = lh + 8                           # height of a bit box / flag toggle
        label_h = lh + 2
        row_h = label_h + box + lh + 14
        x, row_top = 14, y
        colors = {"opcode": t.accent, "addr": t.pending if info["dummy"] else t.patched,
                  "reg": t.syn_label, "data": t.syn_literal, "flags": t.muted}
        for f in info["fields"]:
            if f["kind"] == "flags" and info["flags"]:
                width = 6 * (box + 4)
            else:
                width = len(f["bits"]) * bw + 14
            if x + width > w - 14 and x > 14:            # wrap to a new row
                x, row_top = 14, row_top + row_h
            ty = row_top
            by0, by1 = ty + label_h, ty + label_h + box
            c.create_text(x, ty, text=f["name"], anchor="nw", fill=t.muted, font=FONT_TITLE)
            if f["kind"] == "flags" and info["flags"]:
                for k, flag in enumerate(info["flags"]):
                    tag = self._tip(f"{flag['name']} = {flag['on']}\n{flag['tip']}")
                    fx = x + k * (box + 4)
                    on = flag["on"]
                    c.create_rectangle(fx, by0, fx + box, by1,
                                       fill=t.bit_on if on else t.bit_off,
                                       outline=t.bit_on if on else t.border, tags=(tag,))
                    c.create_text(fx + box / 2, (by0 + by1) / 2, text=flag["name"], tags=(tag,),
                                  fill=t.on_accent if on else t.muted, font=FONT_UI_B)
                    c.create_text(fx + box / 2, by1 + 4, text=str(on), anchor="n",
                                  fill=t.muted, font=FONT_SMALL)
            else:
                color = colors.get(f["kind"], t.text)
                tag = self._tip(f"{f['name']}: {f['tip']}")
                c.create_rectangle(x, by0, x + width - 4, by1,
                                   fill=blend(t.panel, color, .12),
                                   outline=blend(t.panel, color, .6), tags=(tag,))
                c.create_text(x + (width - 4) / 2, (by0 + by1) / 2, text=f["bits"], fill=t.text,
                              font=FONT_MONO_S, tags=(tag,))
                c.create_text(x + (width - 4) / 2, by1 + 4, anchor="n",
                              text=f"= {f['value']}" if f["value"] else "",
                              fill=color, font=FONT_SMALL)
            x += width + 8
        return row_top + row_h + 4

    def _block(self, title, lines, y, w, color, bullets=False):
        c, t = self.canvas, self.t
        if not lines:
            return y
        c.create_text(14, y, text=title, anchor="nw", fill=t.muted, font=FONT_TITLE)
        y += 20
        for line in lines:
            tid = c.create_text(30 if bullets else 14, y, text=line, anchor="nw", fill=color,
                                font=FONT_MONO_S if not bullets else FONT_SMALL,
                                width=w - (46 if bullets else 30))
            if bullets:
                c.create_oval(17, y + 6, 22, y + 11, fill=t.accent, outline="")
            y = c.bbox(tid)[3] + 6
        return y + 8

    # ------------------------------------------------------------ tooltips
    def _motion(self, e):
        c = self.canvas
        x, y = c.canvasx(e.x), c.canvasy(e.y)
        for item in reversed(c.find_overlapping(x, y, x, y)):
            for tag in c.gettags(item):
                if tag in self.tips:
                    self.app.tip.show(e.x_root, e.y_root, self.tips[tag])
                    return
        self.app.tip.hide()
