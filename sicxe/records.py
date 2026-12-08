"""
records.py - R6: H / T / E records and the relocation mask      [Member 4]

T record layout:   T  start(6 hex)  length(2 hex)  mask(3 hex)  object code

When the open T record is written out ("flushed") and a new one started:
  * the next item does not fit (a T record holds at most 30 bytes)
  * the next item is not right after the previous one (RESW / RESB gap)
  * IMMEDIATELY AFTER any item whose relocation bit is 1
  * before correction records (a symbol was just defined / a pool placed)

The mask works in HALF-BYTES (hex digits) and is counted from the END of the
record. Only the last item of a record can need relocation (the record is cut
right after it), so the mask is simply "n ones" at the right:

    format 4 address  = last 5 hex digits  ->  mask 01F  (0000 0001 1111)
    format 6 address  = last 4 hex digits  ->  mask 00F  (0000 0000 1111)
    WORD   address    = all  6 hex digits  ->  mask 03F  (0000 0011 1111)
    nothing to change                      ->  mask 000

The writer can report what it does to a listener (the assembler), which turns
it into T_RECORD_OPENED / T_RECORD_CLOSED events for the GUI.
"""

MAX_T_BYTES = 30


def make_mask(reloc_digits):
    """Number of hex digits to relocate (at the end) -> 3-hex-digit mask."""
    return f"{(1 << reloc_digits) - 1:03X}"


def t_record(start, code, reloc_digits=0):
    return f"T{start:06X}{len(code) // 2:02X}{make_mask(reloc_digits)}{code}"


class ObjectWriter:
    def __init__(self, listener=None):
        self.listener = listener    # listener(kind, message, data) or None
        self.name = ""
        self.start = 0
        self.length = None          # known only at END
        self.t_records = []         # finished T records (text), in order
        self.t_info = []            # same records, as dicts (for the GUI)
        self.end_record = None
        self.entry = None
        self.open_start = None      # the T record being filled
        self.open_code = ""
        self.produced = []          # records finished during the current line

    def _tell(self, kind, message, **data):
        if self.listener:
            self.listener(kind, message, data)

    # ---------------------------------------------------------- H and E
    def header(self, name, start):
        self.name, self.start = name, start

    def h_record(self):
        length = self.length if self.length is not None else 0
        return f"H{self.name[:6]:<6}{self.start:06X}{length:06X}"

    def finish(self, length, entry):
        self.flush("END: the last T record is written out")
        self.length, self.entry = length, entry
        self.end_record = f"E{entry:06X}"
        self.produced.append(self.end_record)

    # ---------------------------------------------------------- T records
    def _emit(self, start, code, reloc_digits, kind="T", line=None, reason=""):
        record = t_record(start, code, reloc_digits)
        self.t_records.append(record)
        self.t_info.append({"kind": kind, "text": record, "start": start,
                            "length": len(code) // 2, "mask": make_mask(reloc_digits),
                            "code": code, "line": line})
        self.produced.append(record)
        if kind == "T":
            self._tell("T_RECORD_CLOSED", f"T record written: {record}  ({reason})",
                       record=record, reason=reason)
        return record

    def flush(self, reason="closed"):
        """Write out the open T record (if it holds anything)."""
        if self.open_code:
            self._emit(self.open_start, self.open_code, 0, reason=reason)
        self.open_start, self.open_code = None, ""

    def append(self, addr, code):
        """Put one item into the open T record (no relocation cut)."""
        if self.open_code:
            if self.open_start + len(self.open_code) // 2 != addr:
                self.flush("the next item is not contiguous (RESW/RESB gap)")
            elif len(self.open_code) // 2 + len(code) // 2 > MAX_T_BYTES:
                self.flush("full: a T record holds at most 30 bytes")
        if not self.open_code:
            self.open_start = addr
            self._tell("T_RECORD_OPENED", f"New T record started at {addr:06X}", start=addr)
        self.open_code += code

    def cut_relocatable(self, reloc_digits):
        """The last item holds a final address: cut the record right after
        it; its mask marks the last reloc_digits hex digits."""
        self._emit(self.open_start, self.open_code, reloc_digits,
                   reason=f"the last item holds a final address -> mask "
                          f"{make_mask(reloc_digits)}, cut right after it")
        self.open_start, self.open_code = None, ""

    def add(self, addr, code, reloc_digits=0):
        """append() + cut if the item needs relocation."""
        self.append(addr, code)
        if reloc_digits:
            self.cut_relocatable(reloc_digits)

    def correction(self, addr, code, reloc_digits=0, line=None):
        """A correction T record: one whole instruction, its own record."""
        self.flush("closed before correction records")
        return self._emit(addr, code, reloc_digits, kind="C", line=line)

    # ---------------------------------------------------------- listing
    def open_record(self):
        if not self.open_code:
            return None
        return t_record(self.open_start, self.open_code)

    def all_records(self, mark_open=True):
        """Every record so far: H, T..., the open T record, E."""
        out = [self.h_record()] + list(self.t_records)
        if self.open_record():
            out.append(self.open_record() + ("   <-- open" if mark_open else ""))
        if self.end_record:
            out.append(self.end_record)
        return out

    def structured(self):
        """The same records as dicts, for the GUI."""
        out = [{"kind": "H", "text": self.h_record(), "name": self.name,
                "start": self.start, "length": self.length or 0}]
        out += [dict(r) for r in self.t_info]
        if self.open_code:
            out.append({"kind": "T", "text": self.open_record(), "start": self.open_start,
                        "length": len(self.open_code) // 2, "mask": "000",
                        "code": self.open_code, "line": None, "open": True})
        if self.end_record:
            out.append({"kind": "E", "text": self.end_record, "entry": self.entry})
        return out

    def object_program(self):
        return "\n".join(self.all_records(mark_open=False)) + "\n"
