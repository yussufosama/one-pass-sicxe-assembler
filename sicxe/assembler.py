"""
assembler.py - The one-pass assembler (R4, R5, R8)             [Member 3]

The source is read ONCE, line by line. For each line:

  1. If it has a label, the label is DEFINED now (before the statement is
     assembled). If the symbol had forward references waiting:
        flush the open T record, then write one correction T record per
        reference, oldest first.
  2. The statement is assembled:
        - symbol already defined   -> real address / displacement
        - symbol not defined yet   -> DUMMY ZEROS, and the reference is
                                      appended to the symbol's list
        - literal not placed yet   -> dummy zeros, reference on the
                                      literal's list
  3. LTORG / END place the literal pool, then flush and write the literal
     corrections (literal by literal, reference by reference).
  4. A snapshot of all tables and records is saved for the trace file, and
     an ordered list of EVENTS (events.py) is saved for the GUI.

A statement with an error generates no code, but LOCCTR still advances by
the size the statement would have had.
"""

from . import events as ev
from .encoder import (AsmError, analyze_operand, ni_bits, statement_size,
                      parse_int, is_number, byte_constant, pc_relative,
                      encode_format1, encode_format2, encode_format3,
                      encode_format4, encode_format5, encode_format6,
                      encode_word)
from .events import Event
from .explain import explain
from .optab import OPTAB
from .parser import format_line
from .records import ObjectWriter, make_mask
from .tables import SymbolTable, LiteralTable, Ref

# relocation size (in hex digits) of an item that holds a final address
RELOC_DIGITS = {"f3": 0, "f4": 5, "f6": 4, "word": 6}
FORMAT_OF_KIND = {"f3": 3, "f4": 4, "f6": 6, "word": "word"}

MODE_TEXT = {"simple": "no # or @ -> simple addressing: n i = 1 1",
             "immediate": "# -> immediate: n i = 0 1 (the value itself, no memory access)",
             "indirect": "@ -> indirect: n i = 1 0 (the word at TA holds the address)"}


class OnePassAssembler:
    def __init__(self, verbose=True):
        self.verbose = verbose            # print errors on the console
        self.locctr = 0
        self.start = 0
        self.symtab = SymbolTable()
        self.littab = LiteralTable()
        self.obj = ObjectWriter(listener=self._writer_event)
        self.errors = []                  # (line number, message)
        self.snapshots = []               # one per source line (trace file)
        self.events = []                  # ordered event trace (GUI)
        self.line_map = {}                # rearranged line -> original line
        self.first_exec = None            # address of the first instruction
        self.ended = False
        # per-line scratch data
        self._line = None
        self._code = []                   # object code produced by this line
        self._line_errors = []
        self._shown_loc = 0               # LOCCTR as the GUI should show it

    # ================================================================ driver
    def assemble(self, lines):
        for line in lines:
            self.assemble_line(line)
        if not self.ended:
            self._line = lines[-1] if lines else None
            self.error("missing END statement")
        return self

    def assemble_line(self, line):
        self._line, self._code, self._line_errors = line, [], []
        self.obj.produced = []
        loc_before = self.locctr

        if not line.is_comment and not self.ended:
            self._shown_loc = self.locctr
            self._event(ev.LINE_READ, f"Line {line.number}: {self._stmt(line)}",
                        statement=self._stmt(line))
            try:
                self._statement(line)
            except AsmError as e:
                self.error(str(e))
                # no code, but LOCCTR moves as if the statement were correct
                self.locctr = loc_before + statement_size(line)
            self._shown_loc = self.locctr
            if line.mnemonic == "START":
                loc_before = self.locctr
                self._event(ev.LOCCTR_UPDATE,
                            f"START: LOCCTR = {self.locctr:06X}, program name '{line.label}'",
                            old=0, new=self.locctr)
            elif self.locctr != loc_before:
                extra = " (the statement has an error, but LOCCTR still advances)" \
                    if self._line_errors else ""
                self._event(ev.LOCCTR_UPDATE,
                            f"LOCCTR {loc_before:06X} -> {self.locctr:06X} "
                            f"(+{self.locctr - loc_before} bytes){extra}",
                            old=loc_before, new=self.locctr)

        self._snapshot(line, loc_before)

    def _statement(self, line):
        m = line.mnemonic
        if m == "START":
            self._start(line)
            return

        if line.label and m != "END":
            try:
                self.define_label(line.label)
            except AsmError as e:
                if m != "LTORG":
                    raise
                # BUG FIX: a duplicate label on LTORG must not skip the pool
                self.error(str(e))

        if line.prefix and m and m[0] in "+&":       # e.g. &+LDA
            raise AsmError(f"wrong prefix '{line.prefix}{m[0]}' on '{line.opcode_field}'")
        if m == "END":
            self._end(line)
        elif m == "LTORG":
            self.place_literal_pool()
        elif m in ("RESW", "RESB"):
            self._reserve(line)
        elif m == "WORD":
            self._word(line)
        elif m == "BYTE":
            self._byte(line)
        elif m in OPTAB:
            if self.first_exec is None:
                self.first_exec = self.locctr
            self._instruction(line)
        elif m == "":
            pass                                     # a label alone
        else:
            raise AsmError(f"unknown instruction '{line.opcode_field}'")

    # ============================================================ events
    @staticmethod
    def _stmt(line):
        return " ".join(p for p in (line.label, line.opcode_field, line.operand) if p)

    def _state(self):
        """Snapshot of everything the GUI shows, after the current event."""
        return {
            "locctr": self._shown_loc,
            "symtab": [{"name": s.name, "address": s.address, "defined": s.defined,
                        "refs": [r.as_dict() for r in s.refs]}
                       for s in self.symtab.entries.values()],
            "littab": [{"text": l.text, "length": l.length, "address": l.address,
                        "placed": l.placed, "hex": l.hex,
                        "refs": [r.as_dict() for r in l.refs]}
                       for l in self.littab.entries.values()],
            "records": self.obj.structured(),
        }

    def _event(self, event_kind, message, **data):
        number = self._line.number if self._line else 0
        self.events.append(Event(event_kind, number, message, data, self._state()))

    def _writer_event(self, kind, message, data):
        self._event(kind, message, **data)

    # ============================================================ helpers
    def error(self, message, line=None, related=()):
        number = line if line is not None else (self._line.number if self._line else 0)
        self.errors.append((number, message))
        self._line_errors.append(message)
        if self.verbose:
            print(f"Line {number}: ERROR: {message}")
        self._event(ev.ERROR, f"Error (line {number}): {message}",
                    error_line=number, related=list(related), text=message)

    def emit(self, code, reloc_digits=0, note="", info=None, message=None,
             kind=ev.OBJCODE_GENERATED):
        """Write one item at LOCCTR into the open T record."""
        addr = self.locctr
        self.obj.append(addr, code)
        self._code.append(f"{addr:06X}: {code}" + (f"   {note}" if note else ""))
        self.locctr += len(code) // 2
        self._event(kind, message or f"{self._stmt(self._line)} -> {code}",
                    addr=addr, code=code, size=len(code) // 2, explain=info,
                    dummy=bool(info and info.get("dummy")))
        if reloc_digits:
            self.obj.cut_relocatable(reloc_digits)

    # ========================================================= labels (R4)
    def define_label(self, name):
        sym = self.symtab.get(name)
        if sym is not None and sym.defined:
            raise AsmError(f"duplicate label '{name}'")
        sym = self.symtab.lookup_or_create(name)
        sym.address, sym.defined = self.locctr, True
        waiting = len(sym.refs)
        if waiting:
            msg = (f"{name} defined at {sym.address:06X}: {waiting} forward reference(s) "
                   f"waiting -> close the open T record and write the corrections")
        else:
            msg = f"{name} defined at {sym.address:06X}"
        self._event(ev.SYMBOL_DEFINED, msg, name=name, address=sym.address, pending=waiting)
        if waiting:
            self.obj.flush(f"{name} was just defined: corrections must come AFTER the dummy bytes")
            while sym.refs:                       # oldest reference first
                self.write_correction(sym.refs.pop(0), sym.address, name)

    def write_correction(self, ref, target, what):
        """Rebuild the whole referencing instruction with the real address."""
        name = ref.mnemonic or "WORD"
        try:
            if ref.kind == "f3":
                pc = ref.addr + 3
                disp = pc_relative(target, pc)
                if disp is None:
                    raise AsmError(f"format 3 displacement out of range for {what} "
                                   f"(instruction at {ref.addr:06X}); no correction "
                                   f"written (found when {what} got its address)")
                code = encode_format3(ref.opcode, ref.n, ref.i, ref.x, 0, 1, disp)
                calc = (f"PC-relative: TA {target:06X} - PC {pc:06X} = {disp:+d} "
                        f"-> disp {disp & 0xFFF:03X}")
                why = [f"{what} is now known: rebuild the whole instruction",
                       "Format 3 correction: PC-relative, mask 000 (a displacement "
                       "never needs relocation)"]
            elif ref.kind == "f4":
                code = encode_format4(ref.opcode, ref.n, ref.i, ref.x, target)
                calc = f"address = {target:05X}"
                why = [f"{what} is now known: rebuild the whole instruction",
                       "Format 4 holds a final address -> the loader relocates its "
                       "last 5 hex digits -> mask 01F"]
            elif ref.kind == "f6":
                if target > 0xFFFF:
                    raise AsmError(f"format 6 address {target:X} above FFFF for {what}; "
                                   f"no correction written")
                code = encode_format6(ref.opcode, target)
                calc = f"address = {target:04X}"
                why = [f"{what} is now known: rebuild the whole instruction",
                       "Format 6 holds a final 16-bit address -> mask 00F"]
            else:                                      # WORD
                code = encode_word(target)
                calc = f"value = address of {what} = {target:06X}"
                why = [f"{what} is now known: write the full 3 bytes",
                       "WORD holding an address -> all 6 hex digits relocated -> mask 03F"]
        except AsmError as e:
            # BUG FIX: the error is reported on the line that USES the symbol
            self.error(str(e), line=ref.line)
            return
        reloc = RELOC_DIGITS[ref.kind]
        record = self.obj.correction(ref.addr, code, reloc, line=ref.line)
        info = explain(FORMAT_OF_KIND[ref.kind], code, calc, why, reloc, opcode_name=name)
        self._code.append(f"correction {ref.addr:06X}: {code}   ({what}, line {ref.line})")
        self._event(ev.FORWARD_REF_RESOLVED,
                    f"Patched {ref.addr:06X} (line {ref.line}): {what} = {target:06X} "
                    f"-> correction record {record}",
                    name=what, ref_addr=ref.addr, ref_line=ref.line, kind=ref.kind,
                    code=code, record=record, target=target, size=len(code) // 2,
                    mask=make_mask(reloc), explain=info)

    # ======================================================= literals (R5)
    def place_literal_pool(self):
        pool = self.littab.unplaced()
        if not pool:
            return
        for lit in pool:                               # bytes of the pool
            lit.address, lit.placed = self.locctr, True
            info = explain("literal", lit.hex, f"{lit.text} stored at {lit.address:06X}",
                           ["Literal pool: each literal is stored once, in order of first "
                            "use", "Pool bytes never need relocation (mask 000)"])
            self.emit(lit.hex, 0, f"literal {lit.text}", info,
                      f"{lit.text} placed in the literal pool at {lit.address:06X} "
                      f"({lit.length} byte(s))", kind=ev.LITERAL_PLACED)
        self.obj.flush("literal pool placed: corrections come next")
        for lit in pool:                               # then the corrections
            while lit.refs:
                self.write_correction(lit.refs.pop(0), lit.address, lit.text)

    # ===================================================== directives
    def _start(self, line):
        try:
            self.start = int(line.operand or "0", 16)
        except ValueError:
            raise AsmError(f"bad operand: START address '{line.operand}' is not hex")
        self.locctr = self.start
        self.obj.header(line.label, self.start)

    def _end(self, line):
        self.place_literal_pool()
        for sym in self.symtab.undefined():
            lines = [r.line for r in sym.refs]
            self.error(f"undefined symbol '{sym.name}' at END (used on line "
                       f"{', '.join(map(str, lines))})", related=lines)
        if line.operand:
            sym = self.symtab.get(line.operand)
            if sym is None or not sym.defined:
                self.error(f"undefined symbol '{line.operand}' in END")
                entry = self.start
            else:
                entry = sym.address
        else:
            entry = self.first_exec if self.first_exec is not None else self.start
        length = self.locctr - self.start
        self.obj.finish(length, entry)
        self._code.append(f"E record, entry point {entry:06X}, program length {length:06X}")
        self.ended = True
        self._event(ev.END_RECORD,
                    f"END: program length {length:06X}, entry point {entry:06X} "
                    f"-> {self.obj.end_record}",
                    record=self.obj.end_record, length=length, entry=entry)

    def _reserve(self, line):
        if not line.operand.isdigit():
            raise AsmError(f"bad operand '{line.operand}' for {line.mnemonic}")
        self.obj.flush(f"{line.mnemonic} leaves a gap: the T record ends here")
        self.locctr += statement_size(line)

    def _word(self, line):
        operand = line.operand
        if is_number(operand):
            code = encode_word(parse_int(operand))
            self.emit(code, info=explain("word", code, f"WORD {operand} = {code} "
                                         f"(24-bit two's complement)",
                                         ["A decimal constant: nothing to relocate (mask 000)"]))
            return
        op = analyze_operand(operand)
        if op["kind"] != "symbol" or op["mode"] != "simple" or op["indexed"]:
            raise AsmError(f"bad operand '{operand}' for WORD")
        name = op["target"]
        sym = self.symtab.get(name)
        if sym is not None and sym.defined:
            code = encode_word(sym.address)
            self.emit(code, RELOC_DIGITS["word"],
                      info=explain("word", code, f"value = address of {name} = {sym.address:06X}",
                                   [f"{name} is already defined (backward reference)",
                                    "WORD holding an address -> all 6 hex digits relocated "
                                    "-> mask 03F, record cut after it"], 6))
        else:
            ref = Ref(self.locctr, "word", line.number, mnemonic="WORD")
            self.emit("000000", 0, f"dummy zeros, forward reference to {name}",
                      explain("word", "000000", "000000 for now (dummy zeros)",
                              [f"{name} is not defined yet -> forward reference",
                               "Dummy zeros have relocation bit 0 (mask 000); the "
                               "correction will carry mask 03F"], dummy=True))
            self.symtab.lookup_or_create(name).refs.append(ref)
            self._forward_added(name, ref)

    def _byte(self, line):
        code = byte_constant(line.operand).hex().upper()
        kind = "one ASCII byte per character" if line.operand[:1].upper() == "C" \
            else "two hex digits per byte"
        self.emit(code, info=explain("byte", code, f"{line.operand} -> {code} ({kind})",
                                     ["Constant data: nothing to relocate (mask 000)"]))

    def _forward_added(self, name, ref):
        what = "literal" if name.startswith("=") else "symbol"
        reason = "its pool is not placed yet (LTORG/END)" if what == "literal" \
            else "not defined yet"
        self._event(ev.FORWARD_REF_ADDED,
                    f"{self._stmt(self._line)}: {name} {reason} -> dummy zeros "
                    f"written, forward reference added at {ref.addr:06X}",
                    name=name, ref_addr=ref.addr, kind=ref.kind, what=what)

    # ===================================================== instructions
    def _instruction(self, line):
        opcode, fmt, style = OPTAB[line.mnemonic]
        prefix = line.prefix
        m = line.mnemonic

        if fmt in (1, 2, 5) and prefix:
            raise AsmError(f"prefix '{prefix}' not allowed on format {fmt} "
                           f"instruction {line.mnemonic}")
        if fmt == 1:
            code = encode_format1(opcode)
            self.emit(code, info=explain(1, code, f"opcode {m} = {opcode:02X}",
                                         ["Format 1: just the 8-bit opcode (1 byte)"], opcode_name=m))
        elif fmt == 2:
            code = encode_format2(opcode, style, line.operand)
            self.emit(code, info=explain(2, code, f"{m} {line.operand}: registers as numbers",
                                         ["Format 2: opcode + two 4-bit register fields "
                                          "(2 bytes)"], opcode_name=m))
        elif fmt == 5:
            code = encode_format5(opcode, line.operand)
            self.emit(code, info=explain(5, code, f"{m} {line.operand}",
                                         ["ADDK/SUBK are format 5 by definition (no prefix)",
                                          "8-bit opcode, register, 0000, 8-bit constant"],
                                         opcode_name=m))
        elif style == "none":                           # RSUB
            if prefix == "+":
                code, f = encode_format4(opcode, 1, 1, 0, 0), 4
            elif prefix == "&":
                code, f = encode_format6(opcode, 0), 6
            else:
                code, f = encode_format3(opcode, 1, 1, 0, 0, 0, 0), 3
            self.emit(code, info=explain(f, code, "no operand: address field = 0",
                                         [f"{m} has no operand"], opcode_name=m))
        elif prefix == "&":
            self._format6(line, opcode)
        else:
            self._format34(line, opcode, prefix == "+")

    def _resolve(self, op):
        """Address of a symbol/literal if it is already known, else None.
        Raises AsmError for an invalid literal."""
        if op["kind"] == "literal":
            lit = self.littab.lookup_or_create(op["target"])
            return lit.address if lit.placed else None
        sym = self.symtab.get(op["target"])
        return sym.address if sym is not None and sym.defined else None

    def _add_forward_ref(self, op, ref):
        """Append a reference to the symbol's / literal's list (oldest first)."""
        if op["kind"] == "literal":
            self.littab.lookup_or_create(op["target"]).refs.append(ref)
        else:
            self.symtab.lookup_or_create(op["target"]).refs.append(ref)
        self._forward_added(op["target"], ref)

    def _format34(self, line, opcode, extended):
        m = line.mnemonic
        op = analyze_operand(line.operand)
        n, i = ni_bits(op["mode"])
        x = 1 if op["indexed"] else 0
        if op["kind"] == "literal" and op["mode"] != "simple":
            raise AsmError(f"bad operand '{line.operand}': # or @ with a literal")
        if x and op["mode"] != "simple":
            raise AsmError(f"bad operand '{line.operand}': ,X with # or @")

        fmt = 4 if extended else 3
        why = ["'+' prefix -> format 4 (4 bytes, e = 1, 20-bit address, never PC-relative)"
               if extended else "no prefix -> format 3 (3 bytes)", MODE_TEXT[op["mode"]]]
        if x:
            why.append(",X -> indexed: x = 1")

        # ---- constant operand (e.g. LDA #5, +LDT #1000): no relocation
        if op["kind"] == "number":
            value = int(op["target"])
            if extended:
                if not 0 <= value <= 0xFFFFF:
                    raise AsmError(f"bad operand: {value} does not fit in 20 bits")
                code = encode_format4(opcode, n, i, x, value)
                calc = f"constant: address field = {value} = {value:05X}"
            else:
                if not 0 <= value <= 0xFFF:
                    raise AsmError(f"bad operand: {value} does not fit in 12 bits")
                code = encode_format3(opcode, n, i, x, 0, 0, value)
                calc = f"constant: disp = {value} = {value:03X} (b = p = 0, no address)"
            why.append("A constant, not an address -> nothing to relocate (mask 000)")
            self.emit(code, info=explain(fmt, code, calc, why, opcode_name=m))
            return

        name = op["target"]
        target = self._resolve(op)
        if target is not None:                               # backward reference
            why.append(f"{name} is already known at {target:06X} -> backward reference")
            if extended:
                code = encode_format4(opcode, n, i, x, target)
                why.append("final address -> last 5 hex digits relocated -> mask 01F, "
                           "record cut after it")
                self.emit(code, RELOC_DIGITS["f4"],
                          info=explain(4, code, f"address = {target:05X}", why, 5, opcode_name=m))
            else:
                pc = self.locctr + 3
                disp = pc_relative(target, pc)
                if disp is None:
                    raise AsmError(f"format 3 displacement out of range "
                                   f"({target - pc}) for {name}")
                code = encode_format3(opcode, n, i, x, 0, 1, disp)
                why.append(f"disp {disp:+d} is within -2048..+2047 -> PC-relative (p = 1)")
                self.emit(code, info=explain(3, code,
                                             f"PC-relative: TA {target:06X} - PC {pc:06X} = "
                                             f"{disp:+d} -> disp {disp & 0xFFF:03X}",
                                             why, opcode_name=m))
            return

        # forward reference: dummy zeros + reference list
        kind = "f4" if extended else "f3"
        ref = Ref(self.locctr, kind, line.number, opcode, n, i, x, mnemonic=m)
        if extended:
            code = encode_format4(opcode, n, i, x, 0)
        else:
            code = encode_format3(opcode, n, i, x, 0, 1, 0)
        why += [f"{name} is not known yet -> forward reference: dummy zeros now, a "
                f"correction record later",
                "Dummy zeros have relocation bit 0 (mask 000)"]
        calc = "address field = 0 for now (dummy zeros)" + ("" if extended else
                                                            "; p = 1 for the later correction")
        self.emit(code, 0, f"dummy zeros, forward reference to {name}",
                  explain(fmt, code, calc, why, dummy=True, opcode_name=m))
        self._add_forward_ref(op, ref)

    def _format6(self, line, opcode):
        m = line.mnemonic
        op = analyze_operand(line.operand)
        if op["mode"] != "simple":
            raise AsmError(f"format 6 error: # or @ not allowed ('{line.operand}')")
        if op["indexed"]:
            raise AsmError(f"format 6 error: ,X (indexed) not allowed ('{line.operand}')")
        why = ["'&' prefix -> format 6 (3 bytes): opcode with n = i = 0, then a 16-bit "
               "direct address"]

        if op["kind"] == "number":
            code = encode_format6(opcode, int(op["target"]))
            self.emit(code, info=explain(6, code, f"constant address {int(op['target']):04X}",
                                         why + ["a constant: mask 000"], opcode_name=m))
            return
        name = op["target"]
        target = self._resolve(op)
        if target is not None:
            code = encode_format6(opcode, target)
            why += [f"{name} is already known at {target:06X} -> backward reference",
                    "final address -> last 4 hex digits relocated -> mask 00F, record cut"]
            self.emit(code, RELOC_DIGITS["f6"],
                      info=explain(6, code, f"address = {target:04X}", why, 4, opcode_name=m))
            return
        ref = Ref(self.locctr, "f6", line.number, opcode, mnemonic=m)
        code = encode_format6(opcode, 0)
        why += [f"{name} is not known yet -> dummy zeros, correction later (mask 00F)"]
        self.emit(code, 0, f"dummy zeros, forward reference to {name}",
                  explain(6, code, "address = 0000 for now (dummy zeros)", why,
                          dummy=True, opcode_name=m))
        self._add_forward_ref(op, ref)

    # ========================================================= snapshot (R7)
    def _snapshot(self, line, loc_before):
        self.snapshots.append({
            "line": line.number,
            "loc": loc_before,
            "next_loc": self.locctr,
            "statement": format_line(line),
            "is_comment": line.is_comment,
            "code": list(self._code),
            "new_records": list(self.obj.produced),
            "errors": list(self._line_errors),
            "symtab": self.symtab.rows(),
            "littab": self.littab.rows(),
            "records": self.obj.all_records(mark_open=True),
        })
