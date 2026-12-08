"""
trace.py - R7: the trace file                                  [Member 4]

Layout of the trace file:
  1. the rearrangement report (R1)
  2. for EVERY line of the rearranged source:
       line number, LOCCTR, statement
       object code produced by the line (items, literal pool, corrections)
       errors of the line
       the full SYMTAB       (name, address, defined, pending references)
       the literal table     (text, length, address, placed, pending refs)
       all H / T records so far (open T record marked), E at END
  3. an error summary
"""

from .rearrange import report_text


def _table(headers, rows):
    """Simple fixed-width text table."""
    if not rows:
        return ["    (empty)"]
    widths = [max(len(str(h)), *(len(str(r[k])) for r in rows))
              for k, h in enumerate(headers)]
    fmt = "    " + "  ".join(f"{{:<{w}}}" for w in widths)
    out = [fmt.format(*headers), fmt.format(*("-" * w for w in widths))]
    out += [fmt.format(*r) for r in rows]
    return [o.rstrip() for o in out]


def format_snapshot(s):
    out = []
    head = f"LINE {s['line']:>3}   LOCCTR {s['loc']:06X}"
    if s["next_loc"] != s["loc"]:
        head += f" -> {s['next_loc']:06X}"
    out.append(head + f"   |  {s['statement']}")
    out.append("-" * 78)
    if s["is_comment"]:
        out.append("  (comment line - nothing to do)")
        return out

    out.append("  Object code produced:")
    out += [f"    {c}" for c in s["code"]] or ["    (none)"]
    if s["errors"]:
        out.append("  ERRORS:")
        out += [f"    *** {e}" for e in s["errors"]]

    out.append("  SYMTAB:")
    out += _table(("Name", "Address", "Defined", "Pending references"), s["symtab"])
    out.append("  LITTAB:")
    out += _table(("Literal", "Length", "Address", "Placed", "Pending references"),
                  s["littab"])
    out.append("  Object program so far:")
    out += [f"    {r}" for r in s["records"]]
    return out


def build_trace(source_name, report, asm):
    out = [f"ONE-PASS SIC/XE ASSEMBLER - TRACE OF {source_name}", "=" * 78, "",
           report_text(report), "",
           "ASSEMBLY TRACE (state after every line of the rearranged source)",
           "Ref format in the tables:  address(kind,Lline)   kind = f3 | f4 | f6 | word",
           "=" * 78, ""]
    for s in asm.snapshots:
        out += format_snapshot(s)
        out.append("")
    out.append("=" * 78)
    if asm.errors:
        out.append(f"ERRORS: {len(asm.errors)}")
        out += [f"  line {n}: {msg}" for n, msg in asm.errors]
    else:
        out.append("No errors.")
    return "\n".join(out) + "\n"
