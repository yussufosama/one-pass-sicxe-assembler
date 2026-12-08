"""
explain.py - turns one piece of object code back into labeled fields  [Member 2]

Used by the GUI's "object code explainer". The assembler calls explain()
right after it encodes something, and passes WHY it chose that encoding
(the 'calc' and 'why' texts). This module only splits the bits into fields.
"""

FLAG_TIPS = {
    "n": "n (indirect bit). n i = 1 1 simple, 1 0 indirect (@), 0 1 immediate (#)",
    "i": "i (immediate bit). n i = 1 1 simple, 1 0 indirect (@), 0 1 immediate (#)",
    "x": "x = 1: indexed addressing (,X): target address += register X",
    "b": "b = 1 would mean base-relative. Never used here: BASE is not "
         "supported in this project (PDF section 2)",
    "p": "p = 1: PC-relative: target address = PC + disp (PC = address of the "
         "next instruction)",
    "e": "e = 1: extended format 4 (+), 20-bit address",
}

REG_NAMES = {0: "A", 1: "X", 2: "L", 3: "B", 4: "S", 5: "T", 6: "F", 8: "PC", 9: "SW"}


def _bits(code, total):
    return bin(int(code, 16))[2:].zfill(total)


def _field(name, bits, tip, kind="field"):
    return {"name": name, "bits": bits, "value": f"{int(bits, 2):X}" if bits else "",
            "tip": tip, "kind": kind}


def explain(fmt, code, calc="", why=(), reloc=0, dummy=False, opcode_name=""):
    """fmt: 1..6, 'word', 'byte' or 'literal'.  Returns a dict for the GUI."""
    out = {"format": fmt, "code": code, "fields": [], "flags": None,
           "calc": calc, "why": list(why), "dummy": dummy,
           "reloc": reloc, "mask": f"{(1 << reloc) - 1:03X}"}
    f = out["fields"]

    if fmt in (3, 4):
        total = 24 if fmt == 3 else 32
        b = _bits(code, total)
        f.append(_field("opcode", b[:6], f"{opcode_name}: first 6 bits of the opcode", "opcode"))
        out["flags"] = [{"name": c, "on": int(b[6 + k]), "tip": FLAG_TIPS[c]}
                        for k, c in enumerate("nixbpe")]
        f.append(_field("n i x b p e", b[6:12], "the six addressing flags", "flags"))
        if fmt == 3:
            f.append(_field("disp", b[12:], "12-bit displacement (two's complement)", "addr"))
        else:
            f.append(_field("address", b[12:], "20-bit target address", "addr"))
    elif fmt == 6:
        b = _bits(code, 24)
        f.append(_field("opcode", b[:6], f"{opcode_name}: first 6 bits of the opcode", "opcode"))
        f.append(_field("n i", b[6:8], "always 0 0: this is what marks format 6", "flags"))
        f.append(_field("address", b[8:], "16-bit direct address (0000-FFFF)", "addr"))
    elif fmt == 5:
        b = _bits(code, 24)
        f.append(_field("opcode", b[:8], f"{opcode_name}: full 8-bit opcode (no n/i bits)", "opcode"))
        reg = int(b[8:12], 2)
        f.append(_field("register", b[8:12], f"register {REG_NAMES.get(reg, reg)} = {reg}", "reg"))
        f.append(_field("0000", b[12:16], "always zero", "flags"))
        f.append(_field("constant", b[16:], f"constant {int(b[16:], 2)} (0..255)", "addr"))
    elif fmt == 2:
        b = _bits(code, 16)
        f.append(_field("opcode", b[:8], f"{opcode_name}: 8-bit opcode", "opcode"))
        for name, part in (("r1", b[8:12]), ("r2", b[12:])):
            r = int(part, 2)
            f.append(_field(name, part, f"{name} = {r} ({REG_NAMES.get(r, 'number')})", "reg"))
    elif fmt == 1:
        f.append(_field("opcode", _bits(code, 8), f"{opcode_name}: 8-bit opcode", "opcode"))
    else:                                    # WORD / BYTE / literal data
        for k in range(0, len(code), 2):
            byte = code[k:k + 2]
            ch = chr(int(byte, 16))
            shown = f"'{ch}'" if ch.isprintable() and ch != " " else ""
            f.append(_field(f"byte {k // 2}", _bits(byte, 8), f"{byte} {shown}".strip(), "data"))
    return out
