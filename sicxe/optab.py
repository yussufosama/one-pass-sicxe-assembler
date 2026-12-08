"""
optab.py - Operation table and register table            [Member 2]

The OPTAB is the standard SIC/XE instruction set WITHOUT SIO, HIO and TIO,
plus the two new format-5 instructions ADDK and SUBK.

Each entry:  MNEMONIC -> (opcode, format, operand_style)

  format         1, 2, 3 (means "3 or 4 or 6", chosen by the prefix), or 5
  operand_style  how the operand field must look:
      "none"   no operand                         (FIX, FLOAT, NORM, RSUB)
      "m"      memory operand                     (LDA BUFFER, +JSUB X, &STA Y)
      "r1"     one register                       (CLEAR X, TIXR T)
      "r1r2"   two registers                      (ADDR A,S)
      "r1n"    register and count 1..16           (SHIFTL A,4)
      "n"      a number 0..15                     (SVC 2)
      "rk"     register and constant 0..255       (ADDK X,5)  - format 5
"""

OPTAB = {
    # ---------- format 3/4 (and 6 with the & prefix) ----------
    "ADD":   (0x18, 3, "m"),  "ADDF":  (0x58, 3, "m"),
    "AND":   (0x40, 3, "m"),  "COMP":  (0x28, 3, "m"),
    "COMPF": (0x88, 3, "m"),  "DIV":   (0x24, 3, "m"),
    "DIVF":  (0x64, 3, "m"),  "J":     (0x3C, 3, "m"),
    "JEQ":   (0x30, 3, "m"),  "JGT":   (0x34, 3, "m"),
    "JLT":   (0x38, 3, "m"),  "JSUB":  (0x48, 3, "m"),
    "LDA":   (0x00, 3, "m"),  "LDB":   (0x68, 3, "m"),
    "LDCH":  (0x50, 3, "m"),  "LDF":   (0x70, 3, "m"),
    "LDL":   (0x08, 3, "m"),  "LDS":   (0x6C, 3, "m"),
    "LDT":   (0x74, 3, "m"),  "LDX":   (0x04, 3, "m"),
    "LPS":   (0xD0, 3, "m"),  "MUL":   (0x20, 3, "m"),
    "MULF":  (0x60, 3, "m"),  "OR":    (0x44, 3, "m"),
    "RD":    (0xD8, 3, "m"),  "RSUB":  (0x4C, 3, "none"),
    "SSK":   (0xEC, 3, "m"),  "STA":   (0x0C, 3, "m"),
    "STB":   (0x78, 3, "m"),  "STCH":  (0x54, 3, "m"),
    "STF":   (0x80, 3, "m"),  "STI":   (0xD4, 3, "m"),
    "STL":   (0x14, 3, "m"),  "STS":   (0x7C, 3, "m"),
    "STSW":  (0xE8, 3, "m"),  "STT":   (0x84, 3, "m"),
    "STX":   (0x10, 3, "m"),  "SUB":   (0x1C, 3, "m"),
    "SUBF":  (0x5C, 3, "m"),  "TD":    (0xE0, 3, "m"),
    "TIX":   (0x2C, 3, "m"),  "WD":    (0xDC, 3, "m"),
    # ---------- format 2 ----------
    "ADDR":   (0x90, 2, "r1r2"), "CLEAR":  (0xB4, 2, "r1"),
    "COMPR":  (0xA0, 2, "r1r2"), "DIVR":   (0x9C, 2, "r1r2"),
    "MULR":   (0x98, 2, "r1r2"), "RMO":    (0xAC, 2, "r1r2"),
    "SHIFTL": (0xA4, 2, "r1n"),  "SHIFTR": (0xA8, 2, "r1n"),
    "SUBR":   (0x94, 2, "r1r2"), "SVC":    (0xB0, 2, "n"),
    "TIXR":   (0xB8, 2, "r1"),
    # ---------- format 1 ----------
    "FIX":   (0xC4, 1, "none"), "FLOAT": (0xC0, 1, "none"),
    "NORM":  (0xC8, 1, "none"),
    # ---------- format 5 (new) ----------
    "ADDK":  (0xF8, 5, "rk"),   "SUBK":  (0xF9, 5, "rk"),
}

# Register numbers used in format 2 and format 5.
REGISTERS = {"A": 0, "X": 1, "L": 2, "B": 3, "S": 4, "T": 5, "F": 6,
             "PC": 8, "SW": 9}

# Format 5 only accepts these registers (PDF section 3).
FORMAT5_REGISTERS = {"A", "X", "L", "B", "S", "T"}

# Assembler directives supported by this project.
DIRECTIVES = {"START", "END", "LTORG", "RESW", "RESB", "WORD", "BYTE"}


def is_instruction(mnemonic):
    return mnemonic in OPTAB


def instruction_size(mnemonic, prefix):
    """Size in bytes of an instruction, from its format and prefix.

    + selects format 4 (4 bytes), & selects format 6 (3 bytes).
    A prefix on a format 1/2/5 instruction is an error, but the size is still
    the size of the instruction's own format (so LOCCTR stays correct).
    """
    _, fmt, _ = OPTAB[mnemonic]
    if fmt == 3:
        return 4 if prefix == "+" else 3
    if fmt == 5:
        return 3
    return fmt  # format 1 -> 1 byte, format 2 -> 2 bytes
