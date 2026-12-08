# One-Pass SIC/XE Assembler

A one-pass assembler, written in Python, for the modified SIC/XE machine from the course project. It supports formats 1–6, literals, forward references with correction records, and a half-byte relocation mask. It first rearranges the source (R1), then reads the rearranged source once and writes the object program and a trace file.

## Requirements

* Python 3.8 or newer. Only the standard library is used; `tkinter` is needed for the GUI and comes with the normal Windows/macOS Python installer.
* Nothing needs to be built or installed.

## How to run

From this folder:

```
python main.py TESTFW.txt
```

This writes three files next to the source:

| File | Content |
|---|---|
| `TESTFW_rearranged.txt` | the rearranged source (R1) |
| `TESTFW_obj.txt` | the object program (H, T, E records) |
| `TESTFW_trace.txt` | the rearrangement report and the state after every line (R7) |

Other options:

```
python main.py TESTFW.txt --tag student     # TESTFW_student_rearranged.txt / _obj / _trace
python main.py TESTFW.txt -o output         # write the files into ./output
python main.py --gui                        # Assembler Studio (bonus GUI, interactive teaching tool)
python main.py --gui TESTFW.txt             # same, opens TESTFW.txt
python main.py --classic TESTFW.txt         # the first, simpler GUI
python -m unittest discover tests           # run the tests
```

### Assembler Studio (bonus GUI)

The engine records every step as an **event** (line read, LOCCTR change, symbol defined, forward reference added or resolved, object code, literal placed, T record opened/closed, error). The studio only replays these events, so it always shows exactly what the real assembler did.

| Key | Action |
|---|---|
| F10 / Shift+F10 | one step forward / back |
| Ctrl+F10 | jump to the next source line |
| F5 | run / pause (speed slider in the toolbar) |
| Esc | pause |
| Ctrl+O / Ctrl+S | open / save a source file |

What you can see while stepping: the current line highlighted in the editor, LOCCTR counting up, SYMTAB rows appearing (amber "pending" with their reference list, green "defined"), arrows from a label to every waiting instruction when it gets defined, the object code explained bit by bit (click a field or a flag for an explanation), the object program with dummy bytes and correction records, and memory as the loader would fill it. Clicking a byte in the object program or memory jumps to the source line that made it. The **Samples** menu has five ready programs (teacher test, many forward references, literals, rearrangement, all error types). Dark/light theme and animations can be switched in the toolbar.

Errors are printed on the console with their line number and are also listed in the trace file.

## Project layout

| File | Purpose | Owner |
|---|---|---|
| `sicxe/parser.py` | splits a source line into label / opcode / operand / comment | Member 1 |
| `sicxe/rearrange.py` | R1: moves variable definitions to the top, writes the report | Member 1 |
| `gui.py` | first (classic) GUI | Member 1 |
| `studio/theme.py`, `animate.py`, `widgets.py`, `editor.py` | studio: colours, animations, tooltips, source editor with highlighting and error marks | Member 1 |
| `sicxe/optab.py` | opcode table (formats, opcodes) and register numbers | Member 2 |
| `sicxe/encoder.py` | R3/R8: encodes formats 1–6, WORD, BYTE, literals; checks errors | Member 2 |
| `sicxe/explain.py`, `studio/explainer.py` | splits object code into its bit fields and explains it (engine + panel) | Member 2 |
| `sicxe/tables.py` | R2: SYMTAB and literal table with forward-reference lists | Member 3 |
| `sicxe/assembler.py` | R4/R5: the one-pass loop, forward references, corrections, literal pools | Member 3 |
| `sicxe/events.py`, `studio/symtab_view.py`, `studio/overlay.py` | event trace; animated SYMTAB/LITTAB; resolve arrows | Member 3 |
| `sicxe/records.py` | R6: H/T/E records, T-record cutting, relocation mask | Member 4 |
| `sicxe/trace.py` | R7: trace file | Member 4 |
| `main.py`, `sicxe/__init__.py` | command line and the full pipeline | Member 4 |
| `studio/app.py`, `player.py`, `objprog_view.py`, `memory_view.py`, `samples/` | studio main window, step/run/back player, object program and memory views | Member 4 |
| `tests/` | unit tests, the teacher's expected output, and an extra test file with every error case | everyone |

The full explanation is in `docs/Documentation_Guide.pdf`.

## Regenerating the documentation PDF

After editing `docs/Documentation_Guide.html` (for example, to put in the team members' names), open it in Edge or Chrome and use Print → Save as PDF, or run:

```
& "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" --headless=new --no-pdf-header-footer --print-to-pdf="docs\Documentation_Guide.pdf" "docs\Documentation_Guide.html"
```
