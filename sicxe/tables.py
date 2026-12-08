"""
tables.py - R2: SYMTAB and the literal table                    [Member 3]

SYMTAB entry  : name, address, defined?, forward-reference list
LITTAB entry  : text, length, address, placed?, forward-reference list

A forward-reference list holds Ref objects, oldest first. A Ref remembers
everything needed to rebuild the WHOLE instruction later, because a
correction T record contains the complete instruction, not only the address.
"""

from dataclasses import dataclass, field

from .encoder import literal_bytes


@dataclass
class Ref:
    """One instruction (or WORD) that is waiting for an address."""
    addr: int          # address of the instruction that needs the correction
    kind: str          # 'f3' | 'f4' | 'f6' | 'word'
    line: int          # source line number (for messages and the trace)
    opcode: int = 0
    n: int = 0
    i: int = 0
    x: int = 0
    mnemonic: str = ""   # only for explanations in the GUI

    def as_dict(self):
        return {"addr": self.addr, "kind": self.kind, "line": self.line}

    def __str__(self):
        return f"{self.addr:06X}({self.kind},L{self.line})"


@dataclass
class Symbol:
    name: str
    address: int = None
    defined: bool = False
    refs: list = field(default_factory=list)


@dataclass
class Literal:
    text: str                  # e.g. =X'01'
    value: bytes = b""
    address: int = None
    placed: bool = False
    refs: list = field(default_factory=list)

    @property
    def length(self):
        return len(self.value)

    @property
    def hex(self):
        return self.value.hex().upper()


class SymbolTable:
    def __init__(self):
        self.entries = {}          # name -> Symbol, in order of first appearance

    def get(self, name):
        return self.entries.get(name)

    def lookup_or_create(self, name):
        """Used when a symbol is referenced: create it as undefined if new."""
        if name not in self.entries:
            self.entries[name] = Symbol(name)
        return self.entries[name]

    def undefined(self):
        return [s for s in self.entries.values() if not s.defined]

    def rows(self):
        """Table rows for the trace / GUI."""
        return [(s.name,
                 f"{s.address:06X}" if s.address is not None else "------",
                 "yes" if s.defined else "no",
                 " ".join(str(r) for r in s.refs) or "-")
                for s in self.entries.values()]


class LiteralTable:
    def __init__(self):
        self.entries = {}          # text -> Literal, in order of first use

    def get(self, text):
        return self.entries.get(text)

    def lookup_or_create(self, text):
        """Same text = same literal (one entry). Raises AsmError if invalid."""
        if text not in self.entries:
            self.entries[text] = Literal(text, literal_bytes(text))
        return self.entries[text]

    def unplaced(self):
        """The literals of the next pool, in order of first use."""
        return [l for l in self.entries.values() if not l.placed]

    def rows(self):
        return [(l.text, str(l.length),
                 f"{l.address:06X}" if l.address is not None else "------",
                 "yes" if l.placed else "no",
                 " ".join(str(r) for r in l.refs) or "-")
                for l in self.entries.values()]
