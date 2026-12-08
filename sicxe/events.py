"""
events.py - the ordered event trace of one assembly run          [Member 3]

While the assembler works it appends an Event for every important step.
The GUI ("studio") only REPLAYS this list: it never assembles anything itself.
That keeps all assembler logic in one place (the engine) and lets the GUI
step forward/back freely.

Every event carries:
    kind     one of the constants below
    line     line number in the REARRANGED source (what the assembler reads)
    message  one plain-English sentence for the status bar
    data     details for the views (addresses, object code, explanation...)
    state    a snapshot of LOCCTR, SYMTAB, LITTAB and the records AFTER the
             event, so "step back" just shows the previous snapshot
"""

from dataclasses import dataclass, field

LINE_READ = "LINE_READ"                      # a new source line is processed
LOCCTR_UPDATE = "LOCCTR_UPDATE"              # LOCCTR moved
SYMBOL_DEFINED = "SYMBOL_DEFINED"            # a label got its address
FORWARD_REF_ADDED = "FORWARD_REF_ADDED"      # dummy zeros + reference stored
FORWARD_REF_RESOLVED = "FORWARD_REF_RESOLVED"  # correction T record written
OBJCODE_GENERATED = "OBJCODE_GENERATED"      # bytes written into a T record
LITERAL_PLACED = "LITERAL_PLACED"            # a literal got its pool address
T_RECORD_OPENED = "T_RECORD_OPENED"          # a new T record started
T_RECORD_CLOSED = "T_RECORD_CLOSED"          # a T record was written out
END_RECORD = "END_RECORD"                    # E record, program length known
ERROR = "ERROR"                              # an error was reported

# Note: this project has no M records (PDF R6). Their job is done by the
# relocation MASK of a T record, and patching is done by CORRECTION T records,
# which are reported by FORWARD_REF_RESOLVED.


@dataclass
class Event:
    kind: str
    line: int
    message: str
    data: dict = field(default_factory=dict)
    state: dict = None
