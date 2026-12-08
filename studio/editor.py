"""
editor.py - source editor with syntax highlighting               [Member 1]

  * line numbers in a gutter, red dots on lines with errors (hover = message)
  * colors: label, mnemonic, directive, operand, literal, number, comment,
    and the prefixes + & # @ ,X
  * the line being assembled is highlighted and scrolled into view
  * clicking a line links it to its bytes in the object program and memory

The highlighter reuses the assembler's own parser (sicxe/parser.py), so the
colors always match how the assembler reads the line.
"""

import tkinter as tk
from tkinter import ttk

from sicxe.optab import OPTAB, DIRECTIVES
from sicxe.parser import parse_line

from .theme import FONT_MONO, FONT_MONO_S


class CodeEditor(tk.Frame):
    def __init__(self, parent, app, readonly=False, on_click=None, gutter_extra=False):
        self.app, self.t = app, app.t
        t = self.t
        super().__init__(parent, bg=t.panel)
        self.readonly = readonly
        self.on_click = on_click
        self.errors = {}              # line -> [messages]
        self.current = None
        self.gutter_extra = {}        # line -> short text shown in the gutter (LOCCTR)

        self.gutter = tk.Canvas(self, width=112 if gutter_extra else 46, bg=t.panel,
                                highlightthickness=0)
        self.text = tk.Text(self, font=FONT_MONO, bg=t.panel, fg=t.text, wrap="none",
                            undo=True, relief="flat", padx=8, pady=6, highlightthickness=0,
                            insertbackground=t.accent, selectbackground=t.select,
                            tabs=("8c",), spacing1=2, spacing3=2)
        ys = ttk.Scrollbar(self, orient="vertical", command=self._yview)
        xs = ttk.Scrollbar(self, orient="horizontal", command=self.text.xview)
        self.text.configure(yscrollcommand=lambda a, b: (ys.set(a, b), self._redraw_gutter()),
                            xscrollcommand=xs.set)
        ys.pack(side="right", fill="y")
        xs.pack(side="bottom", fill="x")
        self.gutter.pack(side="left", fill="y")
        self.text.pack(side="left", fill="both", expand=True)

        tx = self.text
        for tag, color in (("label", t.syn_label), ("mnemonic", t.syn_mnemonic),
                           ("directive", t.syn_directive), ("operand", t.syn_operand),
                           ("prefix", t.syn_prefix), ("literal", t.syn_literal),
                           ("number", t.syn_number), ("comment", t.syn_comment),
                           ("unknown", t.error)):
            tx.tag_configure(tag, foreground=color)
        tx.tag_configure("current", background=t.current)
        tx.tag_configure("linked", background=t.linked)
        tx.tag_configure("errline", background="")
        try:
            tx.tag_configure("errline", underline=True, underlinefg=t.error)
        except tk.TclError:                       # older Tk: plain underline
            tx.tag_configure("errline", underline=True)
        tx.tag_configure("flash", background=t.panel)
        tx.tag_lower("current")
        tx.tag_raise("linked")

        self._job = None
        tx.bind("<<Modified>>", self._modified)
        tx.bind("<Button-1>", self._clicked, add="+")
        tx.bind("<Configure>", lambda e: self._redraw_gutter())
        # Ctrl+O would insert a line in a Text widget: let the app handle it
        for key in ("<Control-o>", "<Control-s>"):
            tx.bind(key, lambda e: "break")
        self.gutter.bind("<Motion>", self._gutter_motion)
        self.gutter.bind("<Leave>", lambda e: app.tip.hide())
        if readonly:
            tx.configure(state="disabled", cursor="arrow")

    # ------------------------------------------------------------ content
    def get(self):
        return self.text.get("1.0", "end-1c")

    def set(self, content):
        tx = self.text
        tx.configure(state="normal")
        tx.delete("1.0", "end")
        tx.insert("1.0", content)
        tx.edit_reset()
        tx.edit_modified(False)
        self.highlight()
        if self.readonly:
            tx.configure(state="disabled")

    def _yview(self, *args):
        self.text.yview(*args)
        self._redraw_gutter()

    def _modified(self, _e):
        if not self.text.edit_modified():
            return
        self.text.edit_modified(False)
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(180, self.highlight)
        if not self.readonly:
            self.app.source_changed()

    # ------------------------------------------------------------ highlighting
    def highlight(self):
        tx = self.text
        for tag in ("label", "mnemonic", "directive", "operand", "prefix", "literal",
                    "number", "comment", "unknown"):
            tx.tag_remove(tag, "1.0", "end")
        for n, text in enumerate(self.get().split("\n"), start=1):
            for tag, a, b in spans(text):
                tx.tag_add(tag, f"{n}.{a}", f"{n}.{b}")
        self._redraw_gutter()

    # ------------------------------------------------------------ markers
    def set_errors(self, errors):
        """errors: {line: [messages]}"""
        self.errors = errors
        tx = self.text
        tx.tag_remove("errline", "1.0", "end")
        for line in errors:
            tx.tag_add("errline", f"{line}.0", f"{line}.end")
        self._redraw_gutter()

    def set_current(self, line):
        tx = self.text
        tx.tag_remove("current", "1.0", "end")
        self.current = line
        if line:
            tx.tag_add("current", f"{line}.0", f"{line}.0 lineend+1c")
            tx.see(f"{line}.0")
        self._redraw_gutter()

    def set_linked(self, lines):
        tx = self.text
        tx.tag_remove("linked", "1.0", "end")
        for line in lines:
            tx.tag_add("linked", f"{line}.0", f"{line}.0 lineend+1c")
        if lines:
            tx.see(f"{min(lines)}.0")

    def flash_line(self, line, color):
        tx = self.text
        tx.tag_remove("flash", "1.0", "end")
        tx.tag_add("flash", f"{line}.0", f"{line}.0 lineend+1c")
        tx.tag_raise("flash")
        tx.see(f"{line}.0")
        self.app.anim.flash(lambda c: tx.tag_configure("flash", background=c),
                            color, self.t.panel, 700)

    def _redraw_gutter(self):
        g, t, tx = self.gutter, self.t, self.text
        g.delete("all")
        index = tx.index("@0,0")
        while True:
            info = tx.dlineinfo(index)
            if info is None:
                break
            y = info[1] + info[3] / 2
            n = int(index.split(".")[0])
            is_cur = n == self.current
            g.create_text(40, y, anchor="e", text=str(n), font=FONT_MONO_S,
                          fill=t.text if is_cur else t.faint)
            if is_cur:
                g.create_text(6, y, anchor="w", text="▶", fill=t.accent, font=FONT_MONO_S)
            if n in self.errors:
                g.create_oval(4, y - 4, 12, y + 4, fill=t.error, outline="")
            if self.gutter_extra.get(n):
                g.create_text(50, y, anchor="w", text=self.gutter_extra[n], font=FONT_MONO_S,
                              fill=t.accent if is_cur else t.muted)
            nxt = tx.index(f"{index}+1line")
            if int(nxt.split(".")[0]) == n:          # last line reached
                break
            index = nxt

    def _gutter_motion(self, e):
        index = self.text.index(f"@0,{e.y}")
        n = int(index.split(".")[0])
        if n in self.errors:
            self.app.tip.show(e.x_root, e.y_root, "\n".join(self.errors[n]))
        else:
            self.app.tip.hide()

    def _clicked(self, e):
        n = int(self.text.index(f"@{e.x},{e.y}").split(".")[0])
        if self.on_click:
            self.after(1, lambda: self.on_click(n))


def spans(text):
    """Syntax colors for one line: [(tag, start column, end column)]."""
    out = []
    line = parse_line(1, text)
    if line.is_comment:
        if text.strip():
            out.append(("comment", 0, len(text)))
        return out
    pos = 0

    def find(word, tag):
        nonlocal pos
        if not word:
            return None
        k = text.find(word, pos)
        if k < 0:
            return None
        out.append((tag, k, k + len(word)))
        pos = k + len(word)
        return k

    if line.label:
        find(line.label, "label")
    if line.mnemonic:
        k = text.find(line.opcode_field, pos)
        if k >= 0:
            if line.prefix:
                out.append(("prefix", k, k + 1))
            m = line.mnemonic
            tag = "directive" if m in DIRECTIVES else "mnemonic" if m in OPTAB else "unknown"
            out.append((tag, k + len(line.prefix), k + len(line.opcode_field)))
            pos = k + len(line.opcode_field)
    if line.operand:
        k = text.find(line.operand, pos)
        if k >= 0:
            op = line.operand
            start, end = k, k + len(op)
            if op[0] in "#@":
                out.append(("prefix", start, start + 1))
                start += 1
            if op.upper().endswith(",X") and not op.startswith("="):
                out.append(("prefix", end - 2, end))
                end -= 2
            body = text[start:end]
            if body.startswith("="):
                tag = "literal"
            elif body.lstrip("-").isdigit():
                tag = "number"
            elif len(body) > 2 and body[1] == "'" and body[0].upper() in "CX":
                tag = "literal"
            else:
                tag = "operand"
            out.append((tag, start, end))
            pos = k + len(op)
    if line.comment:
        k = text.find(line.comment, pos)
        if k >= 0:
            out.append(("comment", k, len(text)))
    return out
