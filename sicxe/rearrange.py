"""
rearrange.py - R1: source rearrangement before assembling      [Member 1]

Goal: move variable definitions to the top of the program (just after START)
so that most references to them become BACKWARD references, and the one-pass
assembler needs fewer dummy zeros and correction records.

Rules (PDF R1):
 1. START stays first, END stays last. Instructions and LTORG keep their order.
 2. A "variable definition" is a LABELED  RESW / RESB / BYTE / WORD <number>.
    WORD <label> is not moved, unlabeled data stays where it is.
 3. A variable is moved only if no format 3 instruction changes the way it is
    assembled: an instruction that was in PC-relative range (-2048..2047)
    in the original layout must still be in range after the move.
 5. The report says, for every variable, if it moved and, if not, why.

Algorithm (greedy, in original order):
    accepted = []
    for each candidate variable V:
        try the layout "START, accepted + V, everything else"
        if some format-3 instruction was in range before and is out of range
        now -> V stays, and that instruction is reported as the reason
        else -> accept V
"""

from .encoder import (statement_size, literal_bytes, analyze_operand,
                      pc_relative, is_number, AsmError)
from .optab import OPTAB
from .parser import format_line

DATA_DIRECTIVES = ("RESW", "RESB", "WORD", "BYTE")


# ------------------------------------------------------------ helpers

def _is_variable_candidate(line):
    """Labeled RESW/RESB/BYTE, or labeled WORD with a decimal constant."""
    if line.is_comment or not line.label or line.mnemonic not in DATA_DIRECTIVES:
        return False
    if line.mnemonic == "WORD":
        return is_number(line.operand)
    return True


def _format3_target(line):
    """If line is a format 3 instruction with a symbol/literal operand,
    return that symbol or literal text; otherwise None."""
    if line.is_comment or line.prefix or line.mnemonic not in OPTAB:
        return None
    _, fmt, style = OPTAB[line.mnemonic]
    if fmt != 3 or style != "m" or not line.operand:
        return None
    try:
        op = analyze_operand(line.operand)
    except AsmError:
        return None
    return op["target"] if op["kind"] in ("symbol", "literal") else None


def _literal_of(line):
    """The literal used by an instruction (any format), or None."""
    if line.mnemonic not in OPTAB or OPTAB[line.mnemonic][2] != "m" or not line.operand:
        return None
    try:
        op = analyze_operand(line.operand)
    except AsmError:
        return None
    return op["target"] if op["kind"] == "literal" else None


def compute_layout(lines):
    """Assign addresses exactly like the assembler will.

    Returns (stmt_addr, symbols, literals):
      stmt_addr  {id(line): address of the statement}
      symbols    {label: address}
      literals   {literal text: address of the literal in its pool}
    """
    loc, stmt_addr, symbols, literals, pending = 0, {}, {}, {}, []
    for line in lines:
        if line.is_comment:
            continue
        if line.mnemonic == "START":
            try:
                loc = int(line.operand or "0", 16)
            except ValueError:
                loc = 0
            stmt_addr[id(line)] = loc
            continue
        stmt_addr[id(line)] = loc
        if line.label and line.label not in symbols:
            symbols[line.label] = loc
        lit = _literal_of(line)
        if lit and lit not in literals and lit not in pending:
            pending.append(lit)
        if line.mnemonic in ("LTORG", "END"):           # place the pool
            for lit in pending:
                literals[lit] = loc
                try:
                    loc += len(literal_bytes(lit))
                except AsmError:
                    loc += 1
            pending = []
        loc += statement_size(line)
    return stmt_addr, symbols, literals


def _range_status(lines):
    """{id(instruction): True/False in range} for every format 3 reference
    whose target has an address."""
    stmt_addr, symbols, literals = compute_layout(lines)
    status = {}
    for line in lines:
        target = _format3_target(line)
        if target is None:
            continue
        addr = literals.get(target) if target.startswith("=") else symbols.get(target)
        if addr is None:
            continue
        status[id(line)] = pc_relative(addr, stmt_addr[id(line)] + 3) is not None
    return status


def _stmt(line):
    """Statement text without its comment."""
    return " ".join(p for p in (line.label, line.opcode_field, line.operand) if p)


def _build_order(lines, moved):
    """START (and anything before it), then the moved variables, then the rest."""
    moved_ids = {id(v) for v in moved}
    start_idx = next((k for k, l in enumerate(lines) if l.mnemonic == "START"), -1)
    head = lines[:start_idx + 1]
    rest = [l for l in lines[start_idx + 1:] if id(l) not in moved_ids]
    return head + list(moved) + rest


# ------------------------------------------------------------ main step

def rearrange(lines):
    """Rearrange a parsed program.

    Returns (new_lines, report) where report is a list of dicts:
        {name, line, statement, moved, reason, old_addr, new_addr}
    """
    original_status = _range_status(lines)
    by_id = {id(l): l for l in lines}
    orig_addr, _, _ = compute_layout(lines)
    accepted, report = [], []

    for line in lines:
        if line.is_comment or line.mnemonic not in DATA_DIRECTIVES:
            continue
        entry = {"name": line.label or "(no label)", "line": line.number,
                 "statement": _stmt(line), "moved": False,
                 "reason": "", "old_addr": orig_addr.get(id(line)), "new_addr": None}
        report.append(entry)

        if not line.label:
            entry["reason"] = "unlabeled data stays where it is"
            continue
        if line.mnemonic == "WORD" and not is_number(line.operand):
            entry["reason"] = ("WORD whose operand is a label is never moved "
                               "(it could turn a backward reference into a forward one)")
            continue

        trial = _build_order(lines, accepted + [line])
        status = _range_status(trial)
        blocker = None
        for instr_id, was_ok in original_status.items():
            if was_ok and not status.get(instr_id, True):
                blocker = by_id[instr_id]
                break
        if blocker is not None:
            entry["reason"] = (f"prevented by line {blocker.number}: "
                               f"'{_stmt(blocker)}' would be out of "
                               f"PC-relative range after the move")
        else:
            accepted.append(line)
            entry["moved"] = True

    new_lines = _build_order(lines, accepted)
    new_addr, _, _ = compute_layout(new_lines)
    for entry, line in zip(report, [l for l in lines if not l.is_comment
                                    and l.mnemonic in DATA_DIRECTIVES]):
        entry["new_addr"] = new_addr.get(id(line))
    return new_lines, report


def report_text(report):
    """The rearrangement report as text (top of the trace file)."""
    out = ["REARRANGEMENT REPORT (R1)", "=" * 78]
    if not report:
        out.append("No data definitions in the program.")
    for e in report:
        old = f"{e['old_addr']:06X}" if e["old_addr"] is not None else "------"
        new = f"{e['new_addr']:06X}" if e["new_addr"] is not None else "------"
        if e["moved"]:
            status = f"MOVED      (address {old} -> {new})"
            if old == new:
                status = f"MOVED      (already at the top, address {new})"
        else:
            status = f"NOT MOVED  ({e['reason']})"
        out.append(f"  {e['name']:<8} (source line {e['line']:>3}: {e['statement']})")
        out.append(f"           -> {status}")
    out.append("")
    return "\n".join(out)
