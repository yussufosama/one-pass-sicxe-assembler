"""
widgets.py - small shared widgets: tooltip and panel header      [Member 1]
"""

import tkinter as tk
from tkinter import ttk

from .theme import FONT_SMALL, FONT_TITLE


class Tooltip:
    """One floating tooltip window shared by the whole application."""

    def __init__(self, root, theme):
        self.root, self.t = root, theme
        self.win = None
        self.text = None

    def show(self, x_root, y_root, text):
        if not text:
            self.hide()
            return
        if self.win is None:
            self.win = tk.Toplevel(self.root)
            self.win.overrideredirect(True)
            self.win.attributes("-topmost", True)
            self.label = tk.Label(self.win, justify="left", font=FONT_SMALL, padx=8, pady=5,
                                  bg=self.t.panel2, fg=self.t.text, wraplength=380,
                                  highlightthickness=1, highlightbackground=self.t.border)
            self.label.pack()
        if text != self.text:
            self.label.config(text=text)
            self.text = text
        self.win.geometry(f"+{x_root + 14}+{y_root + 16}")
        self.win.deiconify()

    def hide(self):
        if self.win is not None:
            self.win.withdraw()
            self.text = None

    def destroy(self):
        if self.win is not None:
            self.win.destroy()
            self.win = None


def panel_header(parent, title, theme):
    """A small uppercase title row at the top of a panel. Returns the frame
    so callers can add widgets on the right."""
    bar = ttk.Frame(parent)
    bar.pack(fill="x", padx=10, pady=(8, 4))
    ttk.Label(bar, text=title.upper(), style="Title.TLabel").pack(side="left")
    return bar


def dot_legend(parent, items, theme):
    """A row of colored dots with labels: [(color, text), ...]"""
    row = tk.Frame(parent, bg=theme.panel)
    for color, text in items:
        c = tk.Canvas(row, width=10, height=10, bg=theme.panel, highlightthickness=0)
        c.create_oval(1, 1, 9, 9, fill=color, outline="")
        c.pack(side="left", padx=(8, 3))
        tk.Label(row, text=text, bg=theme.panel, fg=theme.muted, font=FONT_TITLE).pack(side="left")
    return row
