"""One-pass SIC/XE assembler (modified machine with formats 5 and 6)."""

from pathlib import Path

from .parser import parse_source, format_line
from .rearrange import rearrange
from .assembler import OnePassAssembler
from .trace import build_trace


def run(source_text, source_name="PROGRAM", verbose=True):
    """Full pipeline: rearrange (R1) then assemble the rearranged text once.

    Returns (rearranged_text, report, assembler).
    """
    lines = parse_source(source_text)
    new_lines, report = rearrange(lines)
    rearranged_text = "\n".join(format_line(l) for l in new_lines) + "\n"
    # the assembler reads the REARRANGED source, so line numbers in the
    # trace are line numbers of the rearranged file
    asm = OnePassAssembler(verbose=verbose).assemble(parse_source(rearranged_text))
    # rearranged line number -> line number in the original source (for the GUI)
    asm.line_map = {k: l.number for k, l in enumerate(new_lines, start=1)}
    return rearranged_text, report, asm


def run_file(path, out_dir=None, tag="", verbose=True):
    """Assemble a file and write <name>[_tag]_rearranged / _obj / _trace .txt"""
    path = Path(path)
    out_dir = Path(out_dir) if out_dir else path.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    base = path.stem + (f"_{tag}" if tag else "")

    rearranged, report, asm = run(path.read_text(), path.name, verbose)
    files = {
        "rearranged": out_dir / f"{base}_rearranged.txt",
        "obj": out_dir / f"{base}_obj.txt",
        "trace": out_dir / f"{base}_trace.txt",
    }
    files["rearranged"].write_text(rearranged)
    files["obj"].write_text(asm.obj.object_program())
    files["trace"].write_text(build_trace(path.name, report, asm))
    return files, report, asm
