"""
objprog_view.py - the object program, record by record          [Member 4]

  H  header     T  text record     ↻ T  CORRECTION record     E  end record

Every field shows a tooltip (start address, length, mask...). Bytes are
linked to the source: click a byte to see the line it came from.
Dummy-zero bytes are amber while they wait, and turn teal + struck through
once a correction record has rewritten them. (This project uses correction
T records and the mask instead of M records, PDF R4/R6.)
"""

import tkinter as tk
from tkinter import ttk

from .animate import blend
from .theme import FONT_MONO, FONT_SMALL


class ObjectProgramView(tk.Frame):
    def __init__(self, parent, app):
        self.app, self.t = app, app.t
        t = self.t
        super().__init__(parent, bg=t.panel)
        self.text = tk.Text(self, font=FONT_MONO, bg=t.panel, fg=t.text, wrap="none",
                            relief="flat", padx=10, pady=6, cursor="arrow",
                            insertbackground=t.text, selectbackground=t.select,
                            highlightthickness=0, spacing1=3, spacing3=3)
        ys = ttk.Scrollbar(self, orient="vertical", command=self.text.yview)
        xs = ttk.Scrollbar(self, orient="horizontal", command=self.text.xview)
        self.text.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        ys.pack(side="right", fill="y")
        xs.pack(side="bottom", fill="x")
        self.text.pack(fill="both", expand=True)

        tx = self.text
        tx.tag_configure("note", foreground=t.faint, font=FONT_SMALL)
        tx.tag_configure("H", foreground=t.rec_H)
        tx.tag_configure("T", foreground=t.rec_T)
        tx.tag_configure("C", foreground=t.rec_C)
        tx.tag_configure("E", foreground=t.rec_E)
        tx.tag_configure("type", font=("Consolas", 11, "bold"))
        tx.tag_configure("head", foreground=t.muted)
        tx.tag_configure("pending", foreground=t.pending)
        tx.tag_configure("patched", foreground=t.patched, overstrike=True)
        tx.tag_configure("open", background=blend(t.panel, t.accent, .10))
        tx.tag_configure("marker", foreground=t.muted, font=FONT_SMALL)
        tx.tag_configure("linked", background=t.linked)
        tx.tag_configure("flash", background=t.panel)
        tx.tag_raise("linked")
        tx.tag_raise("flash")
        tx.bind("<Motion>", self._motion)
        tx.bind("<Leave>", lambda e: app.tip.hide())
        tx.bind("<Button-1>", self._click)

        self.tips = {}          # tag -> tooltip text
        self.bytes = {}         # tag -> (addr, source line, record kind)
        self.addr_tags = {}     # (addr, 'T' | 'C') -> [tags]
        self.record_line = {}   # record index -> text line number

    # ------------------------------------------------------------ render
    def render(self, records, ctx):
        tx, t = self.text, self.t
        tx.config(state="normal")
        tx.delete("1.0", "end")
        self.tips, self.bytes, self.addr_tags, self.record_line = {}, {}, {}, {}
        tx.insert("end", "spaces added between fields and items for reading\n", ("note",))
        if not records:
            tx.insert("end", "\n(nothing yet)", ("note",))

        for k, r in enumerate(records):
            self.record_line[k] = int(tx.index("end-1c").split(".")[0])
            kind = r["kind"]
            if kind == "H":
                self._seg("   ", (), "")
                self._seg("H", ("H", "type"), "H = header record")
                self._seg(f" {r['name'][:6]:<6}", ("H",), f"program name '{r['name']}'")
                self._seg(f" {r['start']:06X}", ("H",), f"start address {r['start']:06X}")
                self._seg(f" {r['length']:06X}", ("H",),
                          f"program length {r['length']:06X} = {r['length']} bytes"
                          + ("" if r["length"] else " (known only at END)"))
            elif kind in ("T", "C"):
                is_c = kind == "C"
                opened = r.get("open")
                self._seg("↻  " if is_c else ("▸  " if opened else "   "), ("marker",),
                          "correction record" if is_c else ("open T record (still being filled)"
                                                           if opened else ""))
                tip_t = ("correction T record: one whole instruction rewritten at its own "
                         "address - the loader overwrites the earlier dummy bytes" if is_c
                         else "T = text record")
                self._seg("T", (kind, "type"), tip_t)
                self._seg(f" {r['start']:06X}", (kind, "head"), f"start address {r['start']:06X}")
                self._seg(f" {r['length']:02X}", (kind, "head"),
                          f"length {r['length']:02X} = {r['length']} bytes")
                mask = r["mask"]
                bits = bin(int(mask, 16))[2:].zfill(12)
                self._seg(f" {mask}", (kind, "head"),
                          f"mask {mask} = {bits[:4]} {bits[4:8]} {bits[8:]}\n" +
                          ("nothing in this record needs relocation" if mask == "000" else
                           f"the last {bits.count('1')} hex digits hold an address the loader "
                           f"must relocate (counted from the end of the record)"))
                tx.insert("end", " ")
                code = r["code"]
                for i in range(r["length"]):
                    a = r["start"] + i
                    if i and not is_c and a in ctx["item_starts"]:
                        tx.insert("end", " ")
                    line = r["line"] if is_c else ctx["addr_line"].get(a)
                    tag = f"b{k}_{i}"
                    tags = [kind, tag]
                    if not is_c and a in ctx["patched"]:
                        tags.append("patched")
                    elif not is_c and a in ctx["pending"]:
                        tags.append("pending")
                    if a in ctx["linked"]:
                        tags.append("linked")
                    if opened:
                        tags.append("open")
                    tx.insert("end", code[2 * i:2 * i + 2], tuple(tags))
                    self.bytes[tag] = (a, line, kind)
                    self.addr_tags.setdefault((a, kind), []).append(tag)
                if opened:
                    tx.insert("end", "   ← open", ("marker",))
            elif kind == "E":
                self._seg("   ", (), "")
                self._seg("E", ("E", "type"), "E = end record")
                self._seg(f" {r['entry']:06X}", ("E",),
                          f"entry point {r['entry']:06X}: where execution starts (END operand)")
            tx.insert("end", "\n")
        tx.config(state="disabled")

    def _seg(self, text, tags, tip):
        tag = f"f{len(self.tips)}"
        self.tips[tag] = tip
        self.text.insert("end", text, tuple(tags) + (tag,))

    # ------------------------------------------------------------ geometry / flashes
    def point(self, addr, kind="T"):
        """Screen position of the byte at addr in a record of this kind."""
        tags = self.addr_tags.get((addr, kind))
        if not tags:
            return None
        rng = self.text.tag_ranges(tags[-1])
        if not rng:
            return None
        self.text.see(rng[0])
        self.text.update_idletasks()
        box = self.text.bbox(rng[0])
        if not box:
            return None
        x, y, w, h = box
        return self.text.winfo_rootx() + x + w, self.text.winfo_rooty() + y + h // 2

    def flash(self, addrs, color, kind=None, ms=520):
        tx = self.text
        tx.tag_remove("flash", "1.0", "end")
        for (a, k), tags in self.addr_tags.items():
            if a in addrs and (kind is None or k == kind):
                for tag in tags:
                    for start, end in zip(*[iter(tx.tag_ranges(tag))] * 2):
                        tx.tag_add("flash", start, end)
        self.app.anim.flash(lambda c: tx.tag_configure("flash", background=c),
                            color, self.t.panel, ms)

    def flash_record(self, index, color):
        line = self.record_line.get(index)
        if line is None:
            return
        tx = self.text
        tx.tag_remove("flash", "1.0", "end")
        tx.tag_add("flash", f"{line}.0", f"{line}.end")
        tx.see(f"{line}.0")
        self.app.anim.flash(lambda c: tx.tag_configure("flash", background=c),
                            color, self.t.panel, 600)

    def scroll_end(self):
        self.text.see("end")

    # ------------------------------------------------------------ mouse
    def _tags_at(self, e):
        return self.text.tag_names(f"@{e.x},{e.y}")

    def _motion(self, e):
        for tag in self._tags_at(e):
            if tag in self.bytes:
                a, line, kind = self.bytes[tag]
                extra = ""
                if "patched" in self._tags_at(e):
                    extra = "\nDummy zeros here were rewritten later by a correction record."
                elif "pending" in self._tags_at(e):
                    extra = "\nDummy zeros: still waiting for a correction record."
                src = f"line {line}" if line else "?"
                self.app.tip.show(e.x_root, e.y_root,
                                  f"address {a:06X} - from source {src} - click to link{extra}")
                return
            if tag in self.tips and self.tips[tag]:
                self.app.tip.show(e.x_root, e.y_root, self.tips[tag])
                return
        self.app.tip.hide()

    def _click(self, e):
        for tag in self._tags_at(e):
            if tag in self.bytes:
                a, line, kind = self.bytes[tag]
                self.app.link_address(a, line, kind)
                return
