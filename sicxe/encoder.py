"""
encoder.py - Turning one statement into object code bytes      [Member 2]

Covers requirement R3 (encode the six formats and the data directives) and
most of the checks of R8 (errors). Every function here is "pure": it gets
numbers in and gives a hex string out. It does not know about SYMTAB,
forward references or T records - that is the job of assembler.py.

Format summary (PDF section 3)

  1  1 byte   opcode(8)
  2  2 bytes  opcode(8) r1(4) r2(4)
  3  3 bytes  opcode(6) n i x b p e(6) disp(12)          LDA  X
  4  4 bytes  opcode(6) n i x b p e(6) address(20)       +LDA X
  5  3 bytes  opcode(8) reg(4) 0000(4) constant(8)       ADDK X,5
  6  3 bytes  opcode(6) 00(2) address(16)                &LDA X
"""

from .optab import OPTAB, REGISTERS, FORMAT5_REGISTERS, instruction_size


class AsmError(Exception):
    """An error in one statement. The statement then generates no code."""


# ---------------------------------------------------------------- numbers

def parse_int(text):
    """Decimal integer (may be negative). Raises AsmError if not a number."""
    try:
        return int(text, 10)
    except (ValueError, TypeError):
        raise AsmError(f"bad operand: '{text}' is not a decimal number")


def is_number(text):
    t = text[1:] if text[:1] == "-" else text
    return t.isdigit()


# ---------------------------------------------------- BYTE / literal data

def byte_constant(text):
    """C'...' or X'...'  ->  bytes.

    C'EOF' -> b'EOF'      X'F1' -> b'\\xf1'
    An odd number of hex digits in X'...' is an error (R8).
    """
    if len(text) >= 3 and text[1] == "'" and text.endswith("'"):
        kind, body = text[0].upper(), text[2:-1]
        if kind == "C" and body:
            try:
                return body.encode("ascii")
            except UnicodeEncodeError:
                # BUG FIX: used to crash the whole program
                raise AsmError(f"bad operand: non-ASCII character in {text}")
        if kind == "X" and body:
            if len(body) % 2 == 1:
                raise AsmError(f"odd number of hex digits in {text}")
            try:
                return bytes.fromhex(body)
            except ValueError:
                raise AsmError(f"bad hex constant {text}")
    raise AsmError(f"bad operand: '{text}' is not C'...' or X'...'")


def literal_bytes(literal):
    """=C'..' / =X'..'  ->  bytes (the value stored in the literal pool)."""
    return byte_constant(literal[1:])


def byte_constant_length(text):
    """Length of a BYTE constant, or a best guess if it has an error.

    Used to keep LOCCTR right even when the statement is in error (R8).
    """
    try:
        return len(byte_constant(text))
    except AsmError:
        if len(text) >= 3 and text[1] == "'":
            body = text[2:-1] if text.endswith("'") else text[2:]
            return len(body) if text[0].upper() == "C" else (len(body) + 1) // 2
        return 1


# ----------------------------------------------------- statement sizes

def statement_size(line):
    """Bytes a statement occupies (literal pools are NOT included here).

    Also used for statements in error, so that LOCCTR still advances by the
    size the statement would have had (R8).
    """
    m = line.mnemonic
    if line.is_comment or m in ("", "START", "END", "LTORG"):
        return 0
    if m == "WORD":
        return 3
    # BUG FIX: only non-negative counts; "RESW -5" used to move LOCCTR backwards
    if m == "RESW":
        return 3 * int(line.operand) if line.operand.isdigit() else 0
    if m == "RESB":
        return int(line.operand) if line.operand.isdigit() else 0
    if m == "BYTE":
        return byte_constant_length(line.operand)
    if m in OPTAB:
        return instruction_size(m, line.prefix)
    # Unknown instruction: we cannot know its real size, assume a
    # normal 3-byte instruction (4 if written with '+').
    return 4 if line.prefix == "+" else 3


# ---------------------------------------------------- operand analysis

def analyze_operand(operand):
    """Split a memory operand into its parts.

    Returns a dict:
        mode     'simple' | 'immediate' (#) | 'indirect' (@)
        indexed  True if the operand ends with ,X
        target   what is left: a symbol name, a literal or a number
        kind     'symbol' | 'literal' | 'number'
    """
    mode = "simple"
    text = operand.strip()
    if text.startswith("#"):
        mode, text = "immediate", text[1:]
    elif text.startswith("@"):
        mode, text = "indirect", text[1:]

    indexed = False
    if text.upper().endswith(",X") and not text.startswith("="):
        indexed, text = True, text[:-2]
    elif text.startswith("=") and text.upper().endswith("',X"):
        indexed, text = True, text[:-2]

    if not text:
        raise AsmError("bad operand: missing operand")
    if text.startswith("="):
        kind = "literal"
    elif is_number(text):
        kind = "number"
    elif text[0].isalpha() and all(c.isalnum() or c == "_" for c in text):
        kind = "symbol"
    else:
        raise AsmError(f"bad operand '{operand}'")
    return {"mode": mode, "indexed": indexed, "target": text, "kind": kind}


def ni_bits(mode):
    """n and i bits for formats 3 and 4."""
    return {"simple": (1, 1), "immediate": (0, 1), "indirect": (1, 0)}[mode]


# ------------------------------------------------------------ encoders

def encode_format1(opcode):
    return f"{opcode:02X}"


def _register(name, allowed=None):
    name = name.strip().upper()
    if name not in REGISTERS or (allowed and name not in allowed):
        raise AsmError(f"bad register '{name}'")
    return REGISTERS[name]


def encode_format2(opcode, style, operand):
    parts = [p.strip() for p in operand.split(",")] if operand else []
    if style == "r1" and len(parts) == 1:
        r1, r2 = _register(parts[0]), 0
    elif style == "r1r2" and len(parts) == 2:
        r1, r2 = _register(parts[0]), _register(parts[1])
    elif style == "r1n" and len(parts) == 2:
        r1, n = _register(parts[0]), parse_int(parts[1])
        if not 1 <= n <= 16:
            raise AsmError(f"bad operand: shift count {n} not in 1..16")
        r2 = n - 1
    elif style == "n" and len(parts) == 1:
        r1, r2 = parse_int(parts[0]), 0
        if not 0 <= r1 <= 15:
            raise AsmError(f"bad operand: {r1} not in 0..15")
    else:
        raise AsmError(f"bad operand '{operand}' for a format 2 instruction")
    return f"{opcode:02X}{r1:X}{r2:X}"


def encode_format3(opcode, n, i, x, b, p, disp):
    """disp may be negative: it is stored as 12-bit two's complement."""
    first = (opcode & 0xFC) | (n << 1) | i
    flags = (x << 3) | (b << 2) | (p << 1) | 0          # e = 0
    return f"{first:02X}{flags:X}{disp & 0xFFF:03X}"


def encode_format4(opcode, n, i, x, address):
    first = (opcode & 0xFC) | (n << 1) | i
    flags = (x << 3) | 1                                # b = p = 0, e = 1
    return f"{first:02X}{flags:X}{address & 0xFFFFF:05X}"


def encode_format5(opcode, operand):
    """ADDK r,k / SUBK r,k  ->  opcode, reg, 0, constant (0..255)."""
    parts = [p.strip() for p in operand.split(",")] if operand else []
    if len(parts) != 2:
        raise AsmError(f"format 5 error: operand must be REGISTER,CONSTANT")
    reg = parts[0].upper()
    if reg not in FORMAT5_REGISTERS:
        raise AsmError(f"format 5 register error: '{parts[0]}' "
                       f"(allowed: A, X, L, B, S, T)")
    if not is_number(parts[1]):
        raise AsmError(f"format 5 constant error: '{parts[1]}' is not a number")
    k = int(parts[1])
    if not 0 <= k <= 255:
        raise AsmError(f"format 5 constant error: {k} not in 0..255")
    return f"{opcode:02X}{REGISTERS[reg]:X}0{k:02X}"


def encode_format6(opcode, address):
    """Byte 1 = opcode with n = i = 0, then a 16-bit address."""
    if not 0 <= address <= 0xFFFF:
        raise AsmError(f"format 6 address {address:X} is above FFFF")
    return f"{opcode & 0xFC:02X}{address:04X}"


def encode_word(value):
    """WORD -> 3 bytes, negative numbers in 24-bit two's complement."""
    if not -(1 << 23) <= value < (1 << 24):
        raise AsmError(f"WORD value {value} does not fit in 3 bytes")
    return f"{value & 0xFFFFFF:06X}"


def pc_relative(target, pc):
    """Displacement for PC-relative format 3, or None if out of range."""
    disp = target - pc
    return disp if -2048 <= disp <= 2047 else None
