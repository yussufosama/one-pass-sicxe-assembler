"""
gui.py - Graphical interface (bonus)                           [Member 1]

Shows the same information as the trace file, but interactively:
step through the rearranged source line by line and watch LOCCTR, SYMTAB,
the literal table and the T records change.

    python main.py --gui TESTFW.txt      or      python gui.py

Uses only tkinter (part of the standard Python installation).
"""

import tkinter as tk
from pathlib import Path
from tkinter import ttk, filedialog, messagebox

from sicxe import run, run_file
from sicxe.rearrange import report_text
from sicxe.trace import build_trace

MONO = ("Consolas", 10)


class AssemblerGUI(tk.Tk):
    def __init__(self, path=None):
        super().__init__()
        self.title("One-Pass SIC/XE Assembler")
        self.geometry("1280x780")
        self.minsize(1000, 600)
        self.path = None
        self.asm = None
        self.report = None
        self.index = 0
        self._build()
        if path:
            self.load(path)

    # ------------------------------------------------------------ layout
    def _build(self):
        bar = ttk.Frame(self, padding=6)
        bar.pack(fill="x")
        ttk.Button(bar, text="Open source...", command=self.open_file).pack(side="left")
        ttk.Button(bar, text="Save output files", command=self.save).pack(side="left", padx=6)
        self.file_label = ttk.Label(bar, text="No file loaded")
        self.file_label.pack(side="left", padx=12)
        self.status = ttk.Label(bar, text="", foreground="#b00020")
        self.status.pack(side="right")

        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        self._build_step_tab()
        self.report_box = self._text_tab("Rearrangement report (R1)")
        self.rearranged_box = self._text_tab("Rearranged source")
        self.obj_box = self._text_tab("Object program")
        self.trace_box = self._text_tab("Trace file")

        for key, fn in (("<Right>", self.next), ("<Left>", self.prev),
                        ("<Home>", self.first), ("<End>", self.last)):
            self.bind(key, lambda e, f=fn: f())

    def _text_tab(self, title):
        frame = ttk.Frame(self.tabs)
        self.tabs.add(frame, text=title)
        box = tk.Text(frame, font=MONO, wrap="none")
        ys = ttk.Scrollbar(frame, orient="vertical", command=box.yview)
        xs = ttk.Scrollbar(frame, orient="horizontal", command=box.xview)
        box.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        ys.pack(side="right", fill="y")
        xs.pack(side="bottom", fill="x")
        box.pack(fill="both", expand=True)
        return box

    def _build_step_tab(self):
        frame = ttk.Frame(self.tabs)
        self.tabs.add(frame, text="Step by step")
        panes = ttk.PanedWindow(frame, orient="horizontal")
        panes.pack(fill="both", expand=True)

        # left: the source listing + navigation
        left = ttk.Frame(panes, padding=4)
        panes.add(left, weight=2)
        nav = ttk.Frame(left)
        nav.pack(fill="x", pady=(0, 4))
        for text, fn in (("|<", self.first), ("< Prev", self.prev),
                         ("Next >", self.next), (">|", self.last)):
            ttk.Button(nav, text=text, width=7, command=fn).pack(side="left", padx=1)
        self.pos_label = ttk.Label(nav, text="")
        self.pos_label.pack(side="left", padx=8)

        ttk.Style(self).configure("Mono.Treeview", font=MONO, rowheight=20)
        self.listing = ttk.Treeview(left, columns=("line", "loc", "stmt"),
                                    show="headings", selectmode="browse",
                                    style="Mono.Treeview")
        for col, text, w in (("line", "Line", 45), ("loc", "LOCCTR", 70),
                             ("stmt", "Statement", 330)):
            self.listing.heading(col, text=text)
            self.listing.column(col, width=w, stretch=(col == "stmt"))
        self.listing.tag_configure("error", foreground="#b00020")
        self.listing.tag_configure("comment", foreground="#888888")
        self.listing.pack(fill="both", expand=True)
        self.listing.bind("<<TreeviewSelect>>", self._on_select)

        # right: state after the selected line
        right = ttk.Frame(panes, padding=4)
        panes.add(right, weight=3)

        self.header = ttk.Label(right, font=("Segoe UI", 11, "bold"))
        self.header.pack(anchor="w")

        ttk.Label(right, text="Object code produced by this line").pack(anchor="w", pady=(6, 0))
        self.code_box = tk.Text(right, font=MONO, height=5, wrap="none")
        self.code_box.tag_configure("err", foreground="#b00020")
        self.code_box.pack(fill="x")

        ttk.Label(right, text="SYMTAB").pack(anchor="w", pady=(6, 0))
        self.symtab = self._table(right, ("Name", "Address", "Defined", "Pending references"),
                                  (90, 80, 70, 330), 6)
        ttk.Label(right, text="Literal table").pack(anchor="w", pady=(6, 0))
        self.littab = self._table(right, ("Literal", "Length", "Address", "Placed",
                                          "Pending references"), (90, 60, 80, 60, 280), 4)

        ttk.Label(right, text="Object program so far "
                              "(green = written by this line, blue = open T record)"
                  ).pack(anchor="w", pady=(6, 0))
        self.records_box = tk.Text(right, font=MONO, height=10, wrap="none")
        self.records_box.tag_configure("new", background="#d8f5d8")
        self.records_box.tag_configure("open", background="#dbe8ff")
        self.records_box.pack(fill="both", expand=True)

    def _table(self, parent, headers, widths, height):
        tree = ttk.Treeview(parent, columns=headers, show="headings", height=height)
        for h, w in zip(headers, widths):
            tree.heading(h, text=h)
            tree.column(h, width=w, stretch=(h == headers[-1]))
        tree.tag_configure("undef", foreground="#b00020")
        tree.pack(fill="x")
        return tree

    # ------------------------------------------------------------ actions
    def open_file(self):
        path = filedialog.askopenfilename(
            title="Open SIC/XE source", filetypes=[("Text files", "*.txt"), ("All", "*.*")])
        if path:
            self.load(path)

    def load(self, path):
        self.path = Path(path)
        try:
            text = self.path.read_text()
        except OSError as e:
            messagebox.showerror("Cannot open file", str(e))
            return
        rearranged, self.report, self.asm = run(text, self.path.name, verbose=False)
        self.file_label.config(text=str(self.path))
        n = len(self.asm.errors)
        self.status.config(text=f"{n} error(s)" if n else "No errors",
                           foreground="#b00020" if n else "#1b7f1b")

        self._fill(self.report_box, report_text(self.report))
        self._fill(self.rearranged_box, "\n".join(
            f"{k:>3}  {l}" for k, l in enumerate(rearranged.splitlines(), 1)))
        self._fill(self.obj_box, self.asm.obj.object_program())
        self._fill(self.trace_box, build_trace(self.path.name, self.report, self.asm))

        self.listing.delete(*self.listing.get_children())
        for k, s in enumerate(self.asm.snapshots):
            tag = "error" if s["errors"] else ("comment" if s["is_comment"] else "")
            loc = "" if s["is_comment"] else f"{s['loc']:06X}"
            self.listing.insert("", "end", iid=str(k), values=(s["line"], loc, s["statement"]),
                                tags=(tag,))
        self.show(0)

    def save(self):
        if not self.path:
            messagebox.showinfo("Nothing to save", "Open a source file first.")
            return
        files, _, _ = run_file(self.path, verbose=False)
        messagebox.showinfo("Saved", "\n".join(str(f) for f in files.values()))

    # ------------------------------------------------------------ navigation
    def first(self): self.show(0)
    def last(self): self.show(len(self.asm.snapshots) - 1 if self.asm else 0)
    def next(self): self.show(self.index + 1)
    def prev(self): self.show(self.index - 1)

    def _on_select(self, _event):
        sel = self.listing.selection()
        if sel and int(sel[0]) != self.index:
            self.show(int(sel[0]))

    def show(self, k):
        if not self.asm or not self.asm.snapshots:
            return
        k = max(0, min(k, len(self.asm.snapshots) - 1))
        self.index = k
        s = self.asm.snapshots[k]
        self.listing.selection_set(str(k))
        self.listing.see(str(k))
        self.pos_label.config(text=f"line {k + 1} of {len(self.asm.snapshots)}")

        loc = f"LOCCTR {s['loc']:06X}"
        if s["next_loc"] != s["loc"]:
            loc += f" -> {s['next_loc']:06X}"
        self.header.config(text=f"Line {s['line']}   {loc}   |   {s['statement'].strip()}")

        self.code_box.delete("1.0", "end")
        for c in s["code"] or ["(none)"]:
            self.code_box.insert("end", c + "\n")
        for e in s["errors"]:
            self.code_box.insert("end", f"ERROR: {e}\n", "err")

        for tree, rows in ((self.symtab, s["symtab"]), (self.littab, s["littab"])):
            tree.delete(*tree.get_children())
            for r in rows:
                undefined = r[2] == "no" if tree is self.symtab else r[3] == "no"
                tree.insert("", "end", values=r, tags=("undef",) if undefined else ())

        self.records_box.delete("1.0", "end")
        new = set(s["new_records"])
        for r in s["records"]:
            tag = "open" if r.endswith("<-- open") else ("new" if r in new else "")
            self.records_box.insert("end", r + "\n", tag)
        self.records_box.see("end")

    @staticmethod
    def _fill(box, text):
        box.delete("1.0", "end")
        box.insert("1.0", text)


def launch(path=None):
    if path is None:
        default = Path(__file__).parent / "TESTFW.txt"
        path = default if default.exists() else None
    AssemblerGUI(path).mainloop()


if __name__ == "__main__":
    import sys
    launch(sys.argv[1] if len(sys.argv) > 1 else None)
