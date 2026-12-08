"""
parser.py - Reading source lines into fields                [Member 1]

A source line has the layout used in TESTFW.txt:

    LABEL   OPCODE  OPERAND   comment...
    ^col 1  ^col 9  ^col 17

* A line that starts with a space/tab has no label.
* A line whose first non-blank character is '.' is a full comment line.
* Anything after the operand is a comment.
* The opcode may carry a prefix: '+' (format 4) or '&' (format 6).
* Quoted constants such as C'HELLO WORLD' may contain spaces.

Fields are separated by whitespace, so both spaces and tabs work.
"""

from dataclasses import dataclass

from .optab import OPTAB, DIRECTIVES


@dataclass
class Line:
    number: int            # line number in the file it was read from (1-based)
    text: str              # the original text, without the newline
    label: str = ""
    prefix: str = ""       # "", "+" or "&"
    mnemonic: str = ""     # opcode / directive name, upper case, no prefix
    operand: str = ""
    comment: str = ""
    is_comment: bool = False   # True for blank lines and '.' comment lines

    @property
    def opcode_field(self):
        """The opcode as written: prefix + mnemonic (e.g. '+STA')."""
        return self.prefix + self.mnemonic


def _tokenize(text):
    """Split on whitespace, but keep anything inside quotes together.

    "BYTE C'A B'  note"  ->  ["BYTE", "C'A B'", "note"]
    """
    tokens, current, in_quote = [], "", False
    for ch in text:
        if ch == "'":
            in_quote = not in_quote
            current += ch
        elif ch.isspace() and not in_quote:
            if current:
                tokens.append(current)
                current = ""
        else:
            current += ch
    if current:
        tokens.append(current)
    if in_quote:
        # BUG FIX: an unclosed quote (e.g. C'ABC) used to swallow the rest of
        # the line. Fall back to a plain split; the bad constant is then
        # reported as an error by the encoder.
        return text.split()
    return tokens


def _is_opcode_word(word):
    """True if word (with an optional prefix) is a known instruction/directive."""
    w = word.upper().lstrip("+&")
    return w in OPTAB or w in DIRECTIVES


def _takes_operand(mnemonic):
    """Instructions/directives that never have an operand."""
    if mnemonic == "LTORG":
        return False
    if mnemonic in OPTAB and OPTAB[mnemonic][2] == "none":
        return False
    return True


def parse_line(number, text):
    """Turn one text line into a Line object."""
    text = text.rstrip("\r\n")
    line = Line(number=number, text=text)

    stripped = text.strip()
    if not stripped or stripped.startswith("."):
        line.is_comment = True
        line.comment = stripped
        return line

    tokens = _tokenize(text)

    # Label: present only if the line does not start with whitespace.
    # (Exception: a lone word such as "LTORG" typed in column 1.)
    if not text[0].isspace():
        if not (len(tokens) == 1 and _is_opcode_word(tokens[0])):
            line.label = tokens.pop(0)

    if not tokens:                      # a label alone on a line
        return line

    op = tokens.pop(0)
    if op[0] in "+&":
        line.prefix, op = op[0], op[1:]
    line.mnemonic = op.upper()

    if tokens and _takes_operand(line.mnemonic):
        operand = tokens.pop(0)
        # allow "X, 5" written with a space after the comma
        while operand.endswith(",") and tokens:
            operand += tokens.pop(0)
        line.operand = operand

    line.comment = " ".join(tokens)
    return line


def parse_source(text):
    """Parse a whole source file (a string) into a list of Line objects."""
    return [parse_line(i, t) for i, t in enumerate(text.splitlines(), start=1)]


def format_line(line):
    """Write a Line back as text in the TESTFW column layout."""
    if line.is_comment:
        return line.comment
    out = f"{line.label:<8}{line.opcode_field:<8}{line.operand}"
    if line.comment:
        out = f"{out:<26}{line.comment}"
    return out.rstrip()
