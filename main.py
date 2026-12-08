"""
main.py - command line entry point                              [Member 4]

    python main.py TESTFW.txt                 -> TESTFW_rearranged/_obj/_trace.txt
    python main.py TESTFW.txt --tag student   -> TESTFW_student_rearranged/_obj/_trace.txt
    python main.py TESTFW.txt -o output       -> write the files into ./output
    python main.py --gui [TESTFW.txt]         -> open the interactive studio (GUI)
    python main.py --classic [TESTFW.txt]     -> the first, simple GUI
"""

import argparse
import sys

from sicxe import run_file


def main():
    ap = argparse.ArgumentParser(description="One-pass SIC/XE assembler")
    ap.add_argument("source", nargs="?", help="assembly source file")
    ap.add_argument("-o", "--out-dir", help="folder for the output files")
    ap.add_argument("--tag", default="",
                    help="extra word in the output names, e.g. 'student'")
    ap.add_argument("--gui", action="store_true", help="open the interactive studio")
    ap.add_argument("--classic", action="store_true", help="open the first, simple GUI")
    args = ap.parse_args()

    if args.gui:
        from studio import launch
        launch(args.source)
        return 0
    if args.classic:
        from gui import launch
        launch(args.source)
        return 0
    if not args.source:
        ap.error("a source file is required (or use --gui)")

    files, report, asm = run_file(args.source, args.out_dir, args.tag)
    print()
    print(asm.obj.object_program(), end="")
    print()
    for f in files.values():
        print(f"wrote {f}")
    print(f"{len(asm.errors)} error(s)")
    return 1 if asm.errors else 0


if __name__ == "__main__":
    sys.exit(main())
