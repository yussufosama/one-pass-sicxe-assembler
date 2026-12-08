"""
Run all tests:   python -m unittest discover tests      (from the project folder)
"""

import unittest
from pathlib import Path

from sicxe import run
from sicxe.encoder import (AsmError, encode_format3, encode_format4,
                           encode_format5, encode_format6, encode_word,
                           byte_constant)
from sicxe.records import make_mask, ObjectWriter

HERE = Path(__file__).parent
ROOT = HERE.parent


class TestTESTFW(unittest.TestCase):
    """The official test: our object file must equal the teacher's."""

    def test_object_program_matches_expected(self):
        _, _, asm = run((ROOT / "TESTFW.txt").read_text(), verbose=False)
        expected = (HERE / "TESTFW_expected_obj.txt").read_text().split()
        self.assertEqual(asm.obj.object_program().split(), expected)
        self.assertEqual(asm.errors, [])


class TestEncoding(unittest.TestCase):
    def test_pdf_examples(self):
        self.assertEqual(encode_format5(0xF8, "X,5"), "F81005")      # ADDK X,5
        self.assertEqual(encode_format6(0x00, 0x1000), "001000")     # &LDA RESULT
        self.assertEqual(encode_format4(0x0C, 1, 1, 0, 2), "0F100002")
        self.assertEqual(encode_format3(0x00, 0, 1, 0, 0, 0, 5), "010005")
        self.assertEqual(encode_word(-1), "FFFFFF")
        self.assertEqual(byte_constant("C'OK'").hex().upper(), "4F4B")

    def test_format5_errors(self):
        with self.assertRaises(AsmError):
            encode_format5(0xF8, "F,5")          # register not allowed
        with self.assertRaises(AsmError):
            encode_format5(0xF8, "A,256")        # constant too big

    def test_format6_address_above_ffff(self):
        with self.assertRaises(AsmError):
            encode_format6(0x00, 0x10000)

    def test_odd_hex(self):
        with self.assertRaises(AsmError):
            byte_constant("X'ABC'")


class TestRecords(unittest.TestCase):
    def test_masks(self):
        self.assertEqual(make_mask(5), "01F")    # format 4
        self.assertEqual(make_mask(4), "00F")    # format 6
        self.assertEqual(make_mask(6), "03F")    # WORD
        self.assertEqual(make_mask(0), "000")

    def test_pdf_mask_example(self):
        w = ObjectWriter()
        w.add(0x1003, "010005")
        w.add(0x1006, "0F100000")
        w.add(0x100A, "0F101000", 5)
        self.assertEqual(w.t_records, ["T0010030B01F0100050F1000000F101000"])


class TestRearrangement(unittest.TestCase):
    def test_blocked_and_moved(self):
        src = (HERE / "TESTALL.txt").read_text()
        _, report, _ = run(src, verbose=False)
        by_name = {e["name"]: e for e in report}
        self.assertTrue(by_name["COUNT"]["moved"])
        self.assertFalse(by_name["COUNT2"]["moved"])
        self.assertIn("LDA COUNT2", by_name["COUNT2"]["reason"])
        self.assertFalse(by_name["PTR"]["moved"])


class TestErrors(unittest.TestCase):
    def test_error_lines_generate_no_code_but_advance_locctr(self):
        src = (HERE / "TESTALL.txt").read_text()
        _, _, asm = run(src, verbose=False)
        messages = " | ".join(m for _, m in asm.errors)
        for word in ("register", "constant", "# or @", ",X", "prefix",
                     "unknown instruction", "duplicate label", "odd number",
                     "undefined symbol", "out of range"):
            self.assertIn(word, messages)
        # 'LDA MISSING' comes after the error lines; its address shows that
        # LOCCTR advanced by the size of each wrong statement
        first_bad = next(s for s in asm.snapshots if "ADDK" in s["statement"])
        missing = next(s for s in asm.snapshots if "MISSING" in s["statement"]
                       and "LDA" in s["statement"])
        # ADDK 3 + SUBK 3 + &LDA 3 + &LDA 3 + +CLEAR 2 + FOO 3 + LDA 3 + BYTE 2
        self.assertEqual(missing["loc"] - first_bad["loc"], 22)
        for s in asm.snapshots:
            if s["errors"] and "MISSING" not in s["statement"] \
                    and "END" not in s["statement"]:
                self.assertEqual(s["code"], [], s["statement"])


class TestBugFixes(unittest.TestCase):
    def _asm(self, body):
        return run("P       START   0\n" + body + "        END\n", verbose=False)[2]

    def test_non_ascii_is_an_error_not_a_crash(self):
        asm = self._asm("A       BYTE    C'é'\n")
        self.assertIn("non-ASCII", asm.errors[0][1])

    def test_negative_resw_does_not_move_locctr_back(self):
        asm = self._asm("        RESW    -5\nB       RSUB\n")
        self.assertEqual(asm.symtab.get("B").address, 0)

    def test_duplicate_label_on_ltorg_still_places_pool(self):
        asm = self._asm("A       LDA     =X'01'\nA       LTORG\n")
        self.assertTrue(asm.littab.get("=X'01'").placed)
        self.assertEqual(asm.littab.get("=X'01'").address, 3)

    def test_correction_error_is_reported_on_the_using_line(self):
        asm = self._asm("        LDA     FAR\n        RESB    3000\nFAR     RSUB\n")
        self.assertEqual(asm.errors[0][0], 2)          # line of 'LDA FAR'

    def test_unclosed_quote_keeps_fields(self):
        asm = self._asm("        BYTE    C'AB   comment\nN       RSUB\n")
        self.assertIn("bad operand", asm.errors[0][1])
        self.assertEqual(asm.symtab.get("N").address, 2)   # C'AB counts 2 bytes


class TestEvents(unittest.TestCase):
    def test_event_trace(self):
        _, _, asm = run((ROOT / "TESTFW.txt").read_text(), verbose=False)
        kinds = [e.kind for e in asm.events]
        self.assertEqual(kinds.count("FORWARD_REF_ADDED"), 4)
        self.assertEqual(kinds.count("FORWARD_REF_RESOLVED"), 4)
        self.assertEqual(kinds[-1], "END_RECORD")
        resolved = [e for e in asm.events if e.kind == "FORWARD_REF_RESOLVED"]
        self.assertEqual(resolved[0].data["record"], "T0000120300F0C0024")
        # the state after the last event holds the full object program
        texts = [r["text"] for r in asm.events[-1].state["records"]]
        self.assertEqual(texts, asm.obj.object_program().split())


if __name__ == "__main__":
    unittest.main()
