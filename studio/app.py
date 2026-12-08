"""
app.py - One-Pass SIC/XE Studio: the main window               [Member 4]

The studio NEVER assembles anything itself. It
  1. runs the engine once (sicxe.run) to get the ordered event trace,
  2. replays that trace one event at a time with the Player,
  3. draws the state saved in each event (LOCCTR, SYMTAB, LITTAB, records)
     and animates what changed.

Layout
  toolbar  : files, Reset / Back / Step / Line / Run / End, speed, animations, theme
  status   : one plain-English sentence for the current event
  top      : [ source editor | LOCCTR + SYMTAB/LITTAB | object code explainer ]
  bottom   : [ object program | memory | errors / summary ]

Shortcuts: F5 run/pause, F10 step, Shift+F10 step back, Ctrl+F10 next line,
           Esc pause, Ctrl+O open, Ctrl+S save
"""

import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from sicxe import run
from sicxe import events as ev
from sicxe.assembler import OnePassAssembler
from sicxe.parser import parse_line
from sicxe.rearrange import report_text
from sicxe.trace import build_trace

from . import theme
from .animate import Animator, blend
from .editor import CodeEditor
from .explainer import Explainer
from .memory_view import MemoryView
from .objprog_view import ObjectProgramView
from .overlay import ArrowOverlay
from .player import Player
from .symtab_view import SymbolPanel
from .widgets import Tooltip, dot_legend, panel_header

SAMPLES = Path(__file__).parent / "samples"
EMPTY = {"locctr": 0, "symtab": [], "littab": [], "records": []}

KIND_LABEL = {
    ev.LINE_READ: "READ LINE", ev.LOCCTR_UPDATE: "LOCCTR", ev.SYMBOL_DEFINED: "SYMBOL DEFINED",
    ev.FORWARD_REF_ADDED: "FORWARD REF", ev.FORWARD_REF_RESOLVED: "PATCHED",
    ev.OBJCODE_GENERATED: "OBJECT CODE", ev.LITERAL_PLACED: "LITERAL POOL",
    ev.T_RECORD_OPENED: "T RECORD", ev.T_RECORD_CLOSED: "T RECORD", ev.END_RECORD: "END",
    ev.ERROR: "ERROR",
}


class StudioApp(tk.Tk):
    def __init__(self, path=None):
        enable_high_dpi()
        super().__init__()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{int(sw * 0.94)}x{int(sh * 0.86)}+{int(sw * 0.03)}+8")
        self.minsize(min(1100, sw - 40), min(640, sh - 80))
        # open maximized (fills the screen, taskbar stays visible); F11 = true full screen
        try:
            self.state("zoomed")
        except tk.TclError:
            self.attributes("-zoomed", True)        # Linux
        self.theme_name = "dark"
        self.anim = Animator(self)
        self.player = Player(self)
        self.speed = tk.IntVar(value=6)
        self.anim_on = tk.BooleanVar(value=True)
        self.file_path = None
        self.asm = None
        self.report = []
        self.stale = True
        self.index = -1
        self.linked_addrs = set()
        self.addr_line_final = {}
        self.card = None
        self.build_ui()
        self._bind_keys()
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        if path:
            self.load_file(Path(path))
        else:
            self.load_sample(sorted(SAMPLES.glob("*.txt"))[0])

    # ================================================================ UI
    def build_ui(self):
        self.t = t = theme.get(self.theme_name)
        theme.apply_ttk(self, t)
        self.configure(bg=t.bg)
        mono = tkfont.Font(font=theme.FONT_MONO_S)        # real pixel sizes (DPI aware)
        self.cw, self.lh = mono.measure("0"), mono.metrics("linespace")
        self.tip = Tooltip(self, t)
        self.overlay = ArrowOverlay(self, self)
        self._menu()

        # ---------- toolbar
        bar = ttk.Frame(self, style="Bar.TFrame", padding=(8, 6))
        bar.pack(fill="x")
        self._btn(bar, "Open", self.open_file, "Open a source file (Ctrl+O)")
        self._btn(bar, "Save", self.save_file, "Save the source (Ctrl+S)")
        self._sep(bar)
        self._btn(bar, "Reset", self.player_reset, "Back to the start")
        self._btn(bar, "◀ Back", self.step_back, "Step back one event (Shift+F10)")
        self._btn(bar, "Step ▶", self.step, "Step forward one event (F10)", "Accent.TButton")
        self._btn(bar, "Next line", self.step_line, "Run to the next source line (Ctrl+F10)")
        self.run_btn = self._btn(bar, "▶ Run", self.run_toggle, "Run all / pause (F5)")
        self._btn(bar, "End", self.to_end, "Jump to the end")
        self._sep(bar)
        ttk.Label(bar, text="Speed", style="Bar.TLabel").pack(side="left", padx=(4, 6))
        ttk.Scale(bar, from_=1, to=10, variable=self.speed, length=110,
                  command=lambda v: self.speed.set(round(float(v)))).pack(side="left")
        ttk.Checkbutton(bar, text="Animations", variable=self.anim_on,
                        command=self._anim_toggle).pack(side="left", padx=12)
        self._btn(bar, "☀ Light" if self.theme_name == "dark" else "☾ Dark",
                  self.toggle_theme, "Switch light / dark theme")
        self.file_label = ttk.Label(bar, text="", style="Bar.TLabel")
        self.file_label.pack(side="right", padx=8)

        # ---------- status line
        st = tk.Frame(self, bg=t.panel)
        st.pack(fill="x", padx=6, pady=(6, 0))
        self.chip = tk.Label(st, text="READY", font=theme.FONT_TITLE, bg=t.panel2, fg=t.muted,
                             padx=8, pady=2)
        self.chip.pack(side="left", padx=(8, 8), pady=8)
        self.status = tk.Label(st, text="", font=theme.FONT_STATUS, bg=t.panel, fg=t.text,
                               anchor="w")
        self.status.pack(side="left", fill="x", expand=True)
        self.progress_label = tk.Label(st, text="", font=theme.FONT_SMALL, bg=t.panel, fg=t.muted)
        self.progress_label.pack(side="right", padx=10)
        self.progress = tk.Canvas(self, height=3, bg=t.panel, highlightthickness=0)
        self.progress.pack(fill="x", padx=6)

        # ---------- panes
        main = ttk.PanedWindow(self, orient="vertical")
        main.pack(fill="both", expand=True, padx=6, pady=6)
        top = ttk.PanedWindow(main, orient="horizontal")
        bottom = ttk.PanedWindow(main, orient="horizontal")
        main.add(top, weight=3)
        main.add(bottom, weight=2)
        # start with 60 % of the height for the top row, once the real size is known
        def init_sash(e):
            if e.height > 200 and not getattr(main, "sash_done", False):
                main.sash_done = True
                main.sashpos(0, int(e.height * 0.6))
        main.bind("<Configure>", init_sash, add="+")

        left = ttk.Frame(top)
        top.add(left, weight=3)
        self.nb_left = ttk.Notebook(left)
        self.nb_left.pack(fill="both", expand=True)
        self.editor = CodeEditor(self.nb_left, self, on_click=self.link_source_line)
        self.nb_left.add(self.editor, text="Source")
        self.listing = CodeEditor(self.nb_left, self, readonly=True,
                                  on_click=self.link_listing_line, gutter_extra=True)
        self.nb_left.add(self.listing, text="Assembled order (after R1)")
        r1 = ttk.Frame(self.nb_left)
        self.r1_text = tk.Text(r1, font=theme.FONT_MONO_S, bg=t.panel, fg=t.text, relief="flat",
                               wrap="word", padx=12, pady=10, highlightthickness=0)
        self.r1_text.pack(fill="both", expand=True)
        self.nb_left.add(r1, text="R1 report")

        mid = ttk.Frame(top)
        top.add(mid, weight=2)
        panel_header(mid, "Location counter (LOCCTR)", t)
        self.loc_label = tk.Label(mid, text="000000", font=theme.FONT_BIG, bg=t.panel,
                                  fg=t.accent, anchor="w")
        self.loc_label.pack(fill="x", padx=12)
        dot_legend(mid, [(t.defined, "defined"), (t.pending, "pending"),
                         (t.patched, "patched"), (t.error, "error")], t).pack(anchor="w", padx=4,
                                                                             pady=(2, 4))
        self.symtab = SymbolPanel(mid, self)
        self.symtab.pack(fill="both", expand=True)

        right = ttk.Frame(top)
        top.add(right, weight=3)
        panel_header(right, "Object code explainer", t)
        self.explainer = Explainer(right, self)
        self.explainer.pack(fill="both", expand=True)

        ob = ttk.Frame(bottom)
        bottom.add(ob, weight=3)
        panel_header(ob, "Object program   H · T · ↻ correction · E", t)
        self.objprog = ObjectProgramView(ob, self)
        self.objprog.pack(fill="both", expand=True)

        mem = ttk.Frame(bottom)
        bottom.add(mem, weight=3)
        panel_header(mem, "Memory after loading these records", t)
        self.memory = MemoryView(mem, self)
        self.memory.pack(fill="both", expand=True)

        side = ttk.Frame(bottom)
        bottom.add(side, weight=2)
        self.nb_side = ttk.Notebook(side)
        self.nb_side.pack(fill="both", expand=True)
        ef = ttk.Frame(self.nb_side)
        self.err_tree = ttk.Treeview(ef, columns=("line", "msg"), show="headings")
        self.err_tree.heading("line", text="Line")
        self.err_tree.heading("msg", text="Message (click to jump)")
        self.err_tree.column("line", width=46, stretch=False, anchor="center")
        self.err_tree.column("msg", width=300)
        self.err_tree.tag_configure("err", foreground=t.error)
        self.err_tree.pack(fill="both", expand=True)
        self.err_tree.bind("<<TreeviewSelect>>", self._error_clicked)
        self.nb_side.add(ef, text="Errors")
        self.summary_frame = tk.Frame(self.nb_side, bg=t.panel)
        self.nb_side.add(self.summary_frame, text="Summary")

    def _btn(self, parent, text, cmd, tip, style="TButton"):
        b = ttk.Button(parent, text=text, command=cmd, style=style, takefocus=False)
        b.pack(side="left", padx=2)
        b.bind("<Enter>", lambda e: self.tip.show(e.x_root, e.y_root, tip))
        b.bind("<Leave>", lambda e: self.tip.hide())
        return b

    def _sep(self, parent):
        tk.Frame(parent, width=1, height=22, bg=self.t.border).pack(side="left", padx=8)

    def _menu(self):
        m = tk.Menu(self)
        f = tk.Menu(m, tearoff=False)
        f.add_command(label="Open...", accelerator="Ctrl+O", command=self.open_file)
        f.add_command(label="Save", accelerator="Ctrl+S", command=self.save_file)
        f.add_command(label="Save as...", command=self.save_as)
        f.add_separator()
        f.add_command(label="Export object program...", command=self.export_obj)
        f.add_command(label="Export listing / trace...", command=self.export_trace)
        f.add_separator()
        f.add_command(label="Exit", command=self.destroy)
        m.add_cascade(label="File", menu=f)
        s = tk.Menu(m, tearoff=False)
        for p in sorted(SAMPLES.glob("*.txt")):
            s.add_command(label=self._sample_name(p), command=lambda p=p: self.load_sample(p))
        m.add_cascade(label="Samples", menu=s)
        r = tk.Menu(m, tearoff=False)
        r.add_command(label="Run / pause", accelerator="F5", command=self.run_toggle)
        r.add_command(label="Step", accelerator="F10", command=self.step)
        r.add_command(label="Step back", accelerator="Shift+F10", command=self.step_back)
        r.add_command(label="Next line", accelerator="Ctrl+F10", command=self.step_line)
        r.add_command(label="Reset", command=self.player_reset)
        r.add_command(label="Jump to end", command=self.to_end)
        m.add_cascade(label="Run", menu=r)
        v = tk.Menu(m, tearoff=False)
        v.add_command(label="Toggle light / dark", command=self.toggle_theme)
        v.add_checkbutton(label="Animations", variable=self.anim_on, command=self._anim_toggle)
        v.add_command(label="Full screen", accelerator="F11", command=self.toggle_fullscreen)
        m.add_cascade(label="View", menu=v)
        self.config(menu=m)

    def _bind_keys(self):
        def k(fn):
            return lambda e: (fn(), "break")[1]
        self.bind_all("<F5>", k(self.run_toggle))
        self.bind_all("<F10>", k(self.step))
        self.bind_all("<Shift-F10>", k(self.step_back))
        self.bind_all("<Control-F10>", k(self.step_line))
        self.bind_all("<Escape>", k(self._escape))
        self.bind_all("<F11>", k(self.toggle_fullscreen))
        self.bind_all("<Control-o>", k(self.open_file))
        self.bind_all("<Control-s>", k(self.save_file))

    def toggle_fullscreen(self):
        self.attributes("-fullscreen", not self.attributes("-fullscreen"))

    def _escape(self):
        self.player.pause()
        if self.attributes("-fullscreen"):
            self.attributes("-fullscreen", False)

    @staticmethod
    def _sample_name(p):
        return p.stem.split("_", 1)[-1].replace("_", " ")

    # ================================================================ files
    def _set_title(self, name):
        self.title(f"One-Pass SIC/XE Studio - {name}")
        self.file_label.config(text=name)

    def load_file(self, path):
        try:
            text = path.read_text()
        except OSError as e:
            messagebox.showerror("Cannot open", str(e))
            return
        self.file_path = path
        self._set_title(path.name)
        self.editor.set(text)
        self.assemble()

    def load_sample(self, path):
        self.file_path = None
        self._set_title(f"sample: {self._sample_name(path)}")
        self.editor.set(path.read_text())
        self.assemble()

    def open_file(self):
        p = filedialog.askopenfilename(title="Open SIC/XE source",
                                       filetypes=[("Assembly", "*.asm *.txt"), ("All", "*.*")])
        if p:
            self.load_file(Path(p))

    def save_file(self):
        if self.file_path is None:
            return self.save_as()
        self.file_path.write_text(self.editor.get())
        self.set_status("Saved " + str(self.file_path), None)

    def save_as(self):
        p = filedialog.asksaveasfilename(defaultextension=".asm",
                                         filetypes=[("Assembly", "*.asm"), ("Text", "*.txt")])
        if p:
            self.file_path = Path(p)
            self._set_title(self.file_path.name)
            self.save_file()

    def _ready(self):
        return not self.stale or self.assemble()

    def export_obj(self):
        if not self._ready():
            return
        stem = self.file_path.stem if self.file_path else "PROGRAM"
        p = filedialog.asksaveasfilename(initialfile=f"{stem}_obj.txt", defaultextension=".txt")
        if p:
            Path(p).write_text(self.asm.obj.object_program())

    def export_trace(self):
        if not self._ready():
            return
        stem = self.file_path.stem if self.file_path else "PROGRAM"
        p = filedialog.asksaveasfilename(initialfile=f"{stem}_trace.txt", defaultextension=".txt")
        if p:
            Path(p).write_text(build_trace(stem, self.report, self.asm))

    # ================================================================ assemble
    def source_changed(self):
        if not self.stale:
            self.stale = True
            self.player.pause()
            self.set_status("Source changed. Press F10 or F5: it will be assembled again.",
                            None)

    def assemble(self):
        """Run the ENGINE once and load its event trace into the player."""
        text = self.editor.get()
        try:
            rearranged, report, asm = run(text, "source", verbose=False)
        except Exception as e:                       # should never happen
            messagebox.showerror("Assembler error", repr(e))
            return False
        self.asm, self.report, self.stale = asm, report, False
        self.events = asm.events
        self.line_map = asm.line_map                       # assembled line -> source line
        self.orig_to_asm = {o: a for a, o in self.line_map.items()}
        self.statements = {s["line"]: OnePassAssembler._stmt(parse_line(s["line"], s["statement"]))
                           for s in asm.snapshots}
        final = self.replay(len(self.events) - 1)
        self.addr_line_final = final["addr_line"]
        self.linked_addrs = set()

        self.listing.set(rearranged)
        self.listing.gutter_extra = {s["line"]: f"{s['loc']:06X}" for s in asm.snapshots
                                     if not s["is_comment"]}
        self.listing._redraw_gutter()
        self.r1_text.config(state="normal")
        self.r1_text.delete("1.0", "end")
        self.r1_text.insert("1.0", report_text(report))
        self.r1_text.config(state="disabled")
        self.memory.layout(asm.start, asm.locctr, final["memory"])
        self._load_errors()
        self._fill_summary()
        self.player.load(self.events)
        self.show_event(-1, animate=False)
        n = len(asm.errors)
        self.set_status(f"Assembled into {len(self.events)} steps"
                        + (f" with {n} error(s)" if n else "")
                        + ". Press F10 to step, F5 to run.", ev.ERROR if n else None)
        return True

    def replay(self, upto):
        """View-model of memory after events[0..upto]: which bytes are loaded,
        which are dummy zeros, which were patched. (No assembling: it only
        copies bytes the engine reported.)"""
        mem, pending, patched = {}, set(), set()
        addr_line, item_starts, item_size, last = {}, set(), {}, None
        for e in self.events[:upto + 1]:
            d = e.data
            if e.kind in (ev.OBJCODE_GENERATED, ev.LITERAL_PLACED):
                a, code = d["addr"], d["code"]
                item_starts.add(a)
                item_size[a] = d["size"]
                for i in range(d["size"]):
                    mem[a + i] = code[2 * i:2 * i + 2]
                    addr_line[a + i] = e.line
                    if d.get("dummy"):
                        pending.add(a + i)
            elif e.kind == ev.FORWARD_REF_RESOLVED:
                a, code = d["ref_addr"], d["code"]
                for i in range(d["size"]):
                    mem[a + i] = code[2 * i:2 * i + 2]
                    pending.discard(a + i)
                    patched.add(a + i)
            if d.get("explain"):
                last = e
        return {"memory": mem, "pending": pending, "patched": patched, "addr_line": addr_line,
                "item_starts": item_starts, "item_size": item_size, "last": last}

    # ================================================================ errors / summary
    def _load_errors(self):
        tree = self.err_tree
        tree.delete(*tree.get_children())
        marks, listing_marks = {}, {}
        for e in self.events:
            if e.kind != ev.ERROR:
                continue
            line = e.data["error_line"]
            orig = self.line_map.get(line, line)
            marks.setdefault(orig, []).append(e.data["text"])
            listing_marks.setdefault(line, []).append(e.data["text"])
            for r in e.data.get("related", []):
                o = self.line_map.get(r, r)
                marks.setdefault(o, []).append(e.data["text"])
                listing_marks.setdefault(r, []).append(e.data["text"])
            tree.insert("", "end", values=(orig, e.data["text"]), tags=("err",))
        if not self.asm.errors:
            tree.insert("", "end", values=("", "No errors. Nice!"))
        self.editor.set_errors(marks)
        self.listing.set_errors(listing_marks)

    def _error_clicked(self, _e):
        sel = self.err_tree.selection()
        if not sel:
            return
        line = self.err_tree.item(sel[0], "values")[0]
        if str(line).isdigit():
            self.nb_left.select(self.editor)
            self.editor.flash_line(int(line), self.t.error)

    def stats(self):
        a = self.asm
        kinds = [e.kind for e in self.events]
        return [
            ("Program length", f"{(a.obj.length or 0):06X}  ({a.obj.length or 0} bytes)"),
            ("Symbols", str(len(a.symtab.entries))),
            ("Literals", str(len(a.littab.entries))),
            ("Forward refs resolved", f"{kinds.count(ev.FORWARD_REF_RESOLVED)} of "
                                      f"{kinds.count(ev.FORWARD_REF_ADDED)}"),
            ("T records", str(sum(1 for r in a.obj.t_info if r['kind'] == 'T'))),
            ("Correction records", str(sum(1 for r in a.obj.t_info if r['kind'] == 'C'))),
            ("Errors", str(len(a.errors))),
        ]

    def _fill_summary(self):
        f, t = self.summary_frame, self.t
        for w in f.winfo_children():
            w.destroy()
        ok = not self.asm.errors
        tk.Label(f, text="✓ Assembled successfully" if ok else
                 f"✗ {len(self.asm.errors)} error(s) to fix", font=theme.FONT_UI_B, bg=t.panel,
                 fg=t.defined if ok else t.error).pack(anchor="w", padx=12, pady=(10, 6))
        for k, (name, value) in enumerate(self.stats()):
            row = tk.Frame(f, bg=t.panel)
            row.pack(fill="x", padx=12, pady=1)
            tk.Label(row, text=name, bg=t.panel, fg=t.muted, font=theme.FONT_SMALL).pack(side="left")
            tk.Label(row, text=value, bg=t.panel, fg=t.text, font=theme.FONT_MONO_S).pack(side="right")

    # ================================================================ player hooks
    def _anim_toggle(self):
        self.anim.enabled = self.anim_on.get()

    def step(self):
        if self.stale and not self.assemble():
            return
        self.hide_card()
        self.player.pause()
        self.player.step()
        if self.player.at_end:
            self.finished()

    def step_back(self):
        if self.stale:
            return
        self.hide_card()
        self.player.back()

    def step_line(self):
        if self.stale and not self.assemble():
            return
        self.hide_card()
        self.player.step_line()
        if self.player.at_end:
            self.finished()

    def run_toggle(self):
        if self.player.playing:
            self.player.pause()
            return
        if self.stale and not self.assemble():
            return
        self.hide_card()
        self.player.run()

    def player_reset(self):
        if self.stale and not self.assemble():
            return
        self.hide_card()
        self.player.reset()

    def to_end(self):
        if self.stale and not self.assemble():
            return
        self.player.to_end()

    def playing_changed(self, playing):
        self.run_btn.config(text="❚❚ Pause" if playing else "▶ Run")

    # ================================================================ drawing one event
    def set_status(self, text, kind):
        t = self.t
        color = {ev.ERROR: t.error, ev.FORWARD_REF_ADDED: t.pending,
                 ev.FORWARD_REF_RESOLVED: t.patched, ev.SYMBOL_DEFINED: t.defined,
                 ev.END_RECORD: t.defined}.get(kind, t.accent)
        self.chip.config(text=KIND_LABEL.get(kind, "READY") if kind else "INFO",
                         fg=color, bg=blend(t.panel, color, .15))
        self.status.config(text=text)

    def show_event(self, index, animate=True):
        self.anim.cancel_all()
        self.overlay.hide()
        self.index = index
        delay = self.player.delay() if self.player.playing else 1000
        self.anim.scale = min(1.0, max(0.0, (delay - 30) / 500)) if self.player.playing else 1.0

        e = self.events[index] if 0 <= index < len(self.events) else None
        state = e.state if e else EMPTY
        cur = self.replay(index)

        # status + progress
        if e:
            self.set_status(e.message, e.kind)
        else:
            self.set_status("Ready. Press F10 to step through the assembly, or F5 to run it.",
                            None)
        total = len(self.events)
        self.progress_label.config(text=f"step {index + 1} / {total}")
        self.progress.delete("all")
        w = self.progress.winfo_width()
        self.progress.create_rectangle(0, 0, w * (index + 1) / max(1, total), 3,
                                       fill=self.t.accent, outline="")

        # current line
        if e:
            self.listing.set_current(e.line)
            self.editor.set_current(self.line_map.get(e.line))
        else:
            self.listing.set_current(None)
            self.editor.set_current(None)

        # LOCCTR (counts up smoothly)
        show_loc = lambda v: self.loc_label.config(text=f"{v:06X}")
        if animate and e and e.kind == ev.LOCCTR_UPDATE:
            self.anim.count(280, e.data["old"], e.data["new"], show_loc)
        else:
            show_loc(state["locctr"])

        # tables, object program, memory
        self.symtab.render(state, animate_new=animate)
        self._render_views(state, cur)
        self._show_explain(e if e and e.data.get("explain") else cur["last"])

        if animate and e:
            self._animate(e, state, cur)

    def _ctx(self, cur):
        return {"addr_line": cur["addr_line"], "item_starts": cur["item_starts"],
                "pending": cur["pending"], "patched": cur["patched"],
                "linked": self.linked_addrs}

    def _render_views(self, state, cur, memory_from=None):
        self.objprog.render(state["records"], self._ctx(cur))
        src = memory_from or cur
        self.memory.update(src["memory"], src["pending"], src["patched"], self.linked_addrs)

    def _show_explain(self, e):
        if e is None:
            self.explainer.clear()
            return
        if e.kind == ev.FORWARD_REF_RESOLVED:
            ref_line = e.data["ref_line"]
            title = (f"Correction for line {self.line_map.get(ref_line, ref_line)}: "
                     f"{self.statements.get(ref_line, '')}")
            note = (f"Written when {e.data['name']} got its address "
                    f"(line {self.line_map.get(e.line, e.line)}).")
        else:
            title = f"Line {self.line_map.get(e.line, e.line)}: {self.statements.get(e.line, '')}"
            note = ""
        self.explainer.show(e.data["explain"], title, note)

    def _animate(self, e, state, cur):
        t, d = self.t, e.data
        if e.kind in (ev.OBJCODE_GENERATED, ev.LITERAL_PLACED):
            addrs = set(range(d["addr"], d["addr"] + d["size"]))
            color = t.pending if d.get("dummy") else t.accent
            self.memory.flash(addrs, color)
            self.objprog.flash(addrs, color, kind="T")
        elif e.kind == ev.FORWARD_REF_ADDED:
            self.symtab.flash_row(d["name"], t.pending)
        elif e.kind == ev.SYMBOL_DEFINED:
            self.symtab.flash_row(d["name"], t.defined)
        elif e.kind == ev.T_RECORD_CLOSED:
            recs = state["records"]
            for k in range(len(recs) - 1, -1, -1):
                if recs[k].get("text") == d["record"]:
                    self.objprog.flash_record(k, blend(t.panel, t.accent, .45))
                    break
        elif e.kind == ev.FORWARD_REF_RESOLVED:
            self._animate_patch(e, state, cur)
        elif e.kind == ev.ERROR:
            line = self.line_map.get(d["error_line"], d["error_line"])
            self.editor.flash_line(line, t.error)
            self.anim.flash(lambda c: self.status.config(bg=c), blend(t.panel, t.error, .35),
                            t.panel, 600)
        elif e.kind == ev.END_RECORD:
            self.objprog.scroll_end()

    def _animate_patch(self, e, state, cur):
        """THE one-pass moment: the address arrives, an arrow travels back to
        every place that waited for it, the bytes change in place, green flash."""
        t, d = self.t, e.data
        before = self.replay(self.index - 1)
        self.memory.update(before["memory"], before["pending"], before["patched"],
                           self.linked_addrs)                       # old bytes first
        addrs = set(range(d["ref_addr"], d["ref_addr"] + d["size"]))
        self.symtab.flash_row(d["name"], t.patched)
        src = self.symtab.anchor(d["name"])
        targets = [self.memory.point(d["ref_addr"]), self.objprog.point(d["ref_addr"], "T"),
                   self.objprog.point(d["ref_addr"], "C")]

        def land():
            self.memory.update(cur["memory"], cur["pending"], cur["patched"], self.linked_addrs)
            self.memory.flash(addrs, t.defined, 600)
            self.objprog.flash(addrs, blend(t.panel, t.defined, .6), ms=700)
        self.overlay.arrows(src, targets, t.patched, 300, land)

    # ================================================================ linking
    def link_lines(self, asm_line, explain_event=None):
        """Highlight one assembled line everywhere: source, listing, bytes, memory."""
        if self.stale or asm_line is None:
            return
        self.linked_addrs = {a for a, l in self.addr_line_final.items() if l == asm_line}
        orig = self.line_map.get(asm_line)
        self.editor.set_linked({orig} if orig else set())
        self.listing.set_linked({asm_line})
        e = self.events[self.index] if self.index >= 0 else None
        state = e.state if e else EMPTY
        self._render_views(state, self.replay(self.index))
        if explain_event is None:
            for ev_ in reversed(self.events):
                if ev_.line == asm_line and ev_.data.get("explain") and \
                        ev_.kind != ev.FORWARD_REF_RESOLVED:
                    explain_event = ev_
                    break
        if explain_event:
            self._show_explain(explain_event)
        else:
            self.explainer.clear(f"Line {orig}: {self.statements.get(asm_line, '')}\n\n"
                                 "This line produces no object code (directive, RESW/RESB, "
                                 "comment or error).")

    def link_source_line(self, orig_line):
        self.link_lines(self.orig_to_asm.get(orig_line) if not self.stale else None)

    def link_listing_line(self, asm_line):
        self.link_lines(asm_line)

    def link_address(self, addr, line, kind):
        """Click on a byte (object program or memory)."""
        if self.stale:
            return
        explain_event = None
        if kind == "C":                                     # a correction record
            for e in self.events:
                if e.kind == ev.FORWARD_REF_RESOLVED and \
                        e.data["ref_addr"] <= addr < e.data["ref_addr"] + e.data["size"]:
                    explain_event = e
        line = line or self.addr_line_final.get(addr)
        self.link_lines(line, explain_event)

    # ================================================================ finish card
    def finished(self):
        if self.stale or self.index < len(self.events) - 1:
            return
        self.show_card()

    def show_card(self):
        self.hide_card()
        t = self.t
        ok = not self.asm.errors
        color = t.defined if ok else t.error
        card = tk.Frame(self, bg=t.panel2, highlightthickness=2, highlightbackground=color)
        self.card = card
        tk.Label(card, text="✓  Assembly complete" if ok else
                 f"✗  {len(self.asm.errors)} error(s) to fix", font=("Segoe UI Semibold", 15),
                 bg=t.panel2, fg=color).pack(anchor="w", padx=20, pady=(16, 2))
        tk.Label(card, text="Every forward reference found its address." if ok else
                 "Click an error to jump to its line.", font=theme.FONT_SMALL, bg=t.panel2,
                 fg=t.muted).pack(anchor="w", padx=20, pady=(0, 10))
        grid = tk.Frame(card, bg=t.panel2)
        grid.pack(fill="x", padx=20)
        for k, (name, value) in enumerate(self.stats()):
            tk.Label(grid, text=name, bg=t.panel2, fg=t.muted, font=theme.FONT_SMALL
                     ).grid(row=k, column=0, sticky="w", pady=1)
            tk.Label(grid, text=value, bg=t.panel2, fg=t.text, font=theme.FONT_MONO_S
                     ).grid(row=k, column=1, sticky="e", padx=(30, 0), pady=1)
        if not ok:
            for line, msg in self.asm.errors[:5]:
                orig = self.line_map.get(line, line)
                lab = tk.Label(card, text=f"line {orig}: {msg}", bg=t.panel2, fg=t.error,
                               font=theme.FONT_SMALL, cursor="hand2", wraplength=380,
                               justify="left")
                lab.pack(anchor="w", padx=20, pady=1)
                lab.bind("<Button-1>", lambda e, o=orig: (self.nb_left.select(self.editor),
                                                          self.editor.flash_line(o, t.error)))
        ttk.Button(card, text="Close", command=self.hide_card).pack(anchor="e", padx=20,
                                                                    pady=(12, 16))
        card.update_idletasks()
        target = 150

        def frame(k):
            if self.card is card:
                card.place(relx=0.5, y=int(-card.winfo_reqheight() + (target +
                                                                       card.winfo_reqheight()) * k),
                           anchor="n")
        self.anim.tween(300, frame)
        self.nb_side.select(self.summary_frame)

    def hide_card(self):
        if self.card is not None:
            self.card.destroy()
            self.card = None

    # ================================================================ theme
    def toggle_theme(self):
        text, index, stale, path = self.editor.get(), self.index, self.stale, self.file_path
        title = self.file_label.cget("text")
        self.player.pause()
        self.anim.cancel_all()
        self.tip.destroy()
        self.overlay.destroy()
        self.hide_card()
        for w in self.winfo_children():
            w.destroy()
        self.theme_name = "light" if self.theme_name == "dark" else "dark"
        self.build_ui()
        self.file_path = path
        self._set_title(title)
        self.editor.set(text)
        if not stale:
            self.assemble()
            self.player.index = index
            self.show_event(index, animate=False)


def enable_high_dpi():
    """Sharp text on Windows high-DPI screens (otherwise Windows blurs it)."""
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


def launch(path=None):
    StudioApp(path).mainloop()
