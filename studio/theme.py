"""
theme.py - colors and fonts of the studio                       [Member 1]

One color per MEANING, used everywhere in the same way:
    defined  green   a symbol that has its address
    pending  amber   a forward reference still waiting (dummy zeros)
    patched  teal    bytes fixed later by a correction record
    error    red     anything wrong
"""

from types import SimpleNamespace
from tkinter import ttk

DARK = dict(
    name="dark",
    bg="#0f1218", panel="#161a22", panel2="#1d222c", border="#2a3140",
    text="#e3e7f0", muted="#8790a5", faint="#4a5263", accent="#7ea6ff",
    current="#24314b", select="#2f3f63", linked="#3a3260",
    defined="#4cc38a", pending="#f0b429", patched="#2fd3c0", error="#ff6b6b",
    rec_H="#7ea6ff", rec_T="#e3e7f0", rec_C="#f0b429", rec_E="#c59bff",
    syn_label="#7ee0b4", syn_mnemonic="#7ea6ff", syn_directive="#c59bff",
    syn_operand="#e3e7f0", syn_prefix="#f0b429", syn_literal="#ffaa80",
    syn_number="#ffd479", syn_comment="#5f687c",
    bit_on="#7ea6ff", bit_off="#262c38", on_accent="#0f1218",
)

LIGHT = dict(
    name="light",
    bg="#e9ecf2", panel="#ffffff", panel2="#f1f3f7", border="#d5dae3",
    text="#1b2030", muted="#5f6880", faint="#aab1c0", accent="#2f5bd3",
    current="#e1e9ff", select="#cddbff", linked="#e6dcff",
    defined="#1e8a5a", pending="#b7791f", patched="#0f9488", error="#d33a3a",
    rec_H="#2f5bd3", rec_T="#1b2030", rec_C="#b7791f", rec_E="#7c4ccf",
    syn_label="#11795a", syn_mnemonic="#2f5bd3", syn_directive="#7c4ccf",
    syn_operand="#1b2030", syn_prefix="#b7791f", syn_literal="#c2541f",
    syn_number="#9a6700", syn_comment="#8b93a5",
    bit_on="#2f5bd3", bit_off="#e3e7ee", on_accent="#ffffff",
)

FONT_UI = ("Segoe UI", 10)
FONT_UI_B = ("Segoe UI Semibold", 10)
FONT_SMALL = ("Segoe UI", 9)
FONT_TITLE = ("Segoe UI Semibold", 9)
FONT_STATUS = ("Segoe UI", 11)
FONT_MONO = ("Consolas", 11)
FONT_MONO_S = ("Consolas", 10)
FONT_MONO_B = ("Consolas", 11, "bold")
FONT_BIG = ("Consolas", 24, "bold")
FONT_HUGE = ("Consolas", 18, "bold")


def get(name):
    return SimpleNamespace(**(DARK if name == "dark" else LIGHT))


def apply_ttk(root, t):
    """Style the ttk widgets with the palette (the 'clam' theme accepts colors)."""
    s = ttk.Style(root)
    s.theme_use("clam")
    s.configure(".", background=t.panel, foreground=t.text, fieldbackground=t.panel2,
                bordercolor=t.border, lightcolor=t.panel, darkcolor=t.panel,
                troughcolor=t.panel2, font=FONT_UI, focuscolor=t.panel)
    s.configure("TFrame", background=t.panel)
    s.configure("Bg.TFrame", background=t.bg)
    s.configure("Bar.TFrame", background=t.panel2)
    s.configure("TLabel", background=t.panel, foreground=t.text)
    s.configure("Bar.TLabel", background=t.panel2, foreground=t.text)
    s.configure("Muted.TLabel", background=t.panel, foreground=t.muted)
    s.configure("Title.TLabel", background=t.panel, foreground=t.muted, font=FONT_TITLE)
    s.configure("TButton", background=t.panel, foreground=t.text, borderwidth=1,
                bordercolor=t.border, padding=(8, 2), relief="flat")
    s.map("TButton", background=[("pressed", t.select), ("active", t.current)],
          bordercolor=[("active", t.accent)])
    s.configure("Accent.TButton", background=t.accent, foreground=t.on_accent,
                bordercolor=t.accent, font=FONT_UI_B)
    s.map("Accent.TButton", background=[("active", t.accent)], foreground=[("active", t.on_accent)])
    s.configure("TCheckbutton", background=t.panel2, foreground=t.text, indicatorbackground=t.panel,
                indicatorforeground=t.accent)
    s.map("TCheckbutton", background=[("active", t.panel2)])
    s.configure("TNotebook", background=t.panel, borderwidth=0, tabmargins=(4, 4, 4, 0))
    s.configure("TNotebook.Tab", background=t.panel2, foreground=t.muted, padding=(12, 4),
                borderwidth=0, font=FONT_SMALL)
    s.map("TNotebook.Tab", background=[("selected", t.panel)], foreground=[("selected", t.text)])
    s.configure("TPanedwindow", background=t.bg)
    s.configure("Sash", sashthickness=6, gripcount=0, background=t.bg, lightcolor=t.bg,
                bordercolor=t.bg)
    for orient in ("Vertical", "Horizontal"):
        s.configure(f"{orient}.TScrollbar", background=t.panel2, troughcolor=t.panel,
                    arrowcolor=t.muted, bordercolor=t.panel, lightcolor=t.panel2,
                    darkcolor=t.panel2, gripcount=0)
    s.configure("Horizontal.TScale", background=t.accent, troughcolor=t.border,
                bordercolor=t.panel2, lightcolor=t.accent, darkcolor=t.accent)
    s.configure("Treeview", background=t.panel, fieldbackground=t.panel, foreground=t.text,
                rowheight=24, borderwidth=0, font=FONT_SMALL)
    s.configure("Treeview.Heading", background=t.panel2, foreground=t.muted, relief="flat",
                font=FONT_TITLE)
    s.map("Treeview", background=[("selected", t.select)], foreground=[("selected", t.text)])
