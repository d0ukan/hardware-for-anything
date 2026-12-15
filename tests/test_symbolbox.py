import copy
import json
import tempfile
import unittest
from pathlib import Path

from scripts import projectctl, symbolbox
from scripts.credit import KEYWORDS, tag_pdf
from scripts.pinmap import _items, _sexpr
from tests.test_schpdf import kids, pdf

EXAMPLE = Path(__file__).resolve().parents[1] / "Hardware-Library" / "sheet-templates" / "symbols.example.json"


class SymbolTests(unittest.TestCase):
    def setUp(self):
        self.buck = json.loads(EXAMPLE.read_text(encoding="utf-8"))[0]

    def error(self, change):
        data = copy.deepcopy(self.buck)
        change(data)
        with self.assertRaises(ValueError) as caught:
            symbolbox.to_kicad(data)
        return str(caught.exception)

    def test_examples_give_a_library_with_pins_on_the_grid(self):
        out = Path(tempfile.mkdtemp()) / "f.kicad_sym"
        self.assertEqual(projectctl.main(["make-symbol", str(EXAMPLE), "--out", str(out)]), 0)
        symbols = _items(_sexpr(out.read_text(encoding="utf-8"))[0], "symbol")
        self.assertEqual(len(symbols), 3)
        pins = [p for s in symbols for u in _items(s, "symbol") for p in _items(u, "pin")]
        self.assertEqual(len(pins), 5 + 7 + 4)
        for pin in pins:
            for value in _items(pin, "at")[0][1:3]:
                self.assertAlmostEqual(float(value) / 2.54, round(float(value) / 2.54), places=3)

    def test_unreadable_symbols_are_refused(self):
        self.assertIn("not straight", self.error(lambda d: d["links"].append(["EN", "LS.g"])))
        self.assertIn("runs through", self.error(lambda d: d["links"].append(["EN", "SW"])))
        self.assertIn("no port 'HS.x'", self.error(lambda d: d["links"].append(["EN", "HS.x"])))
        self.assertIn("used twice", self.error(lambda d: d["left"].append([8, "1", "X", "input"])))
        self.assertIn("does not fit", self.error(lambda d: d["inside"]["CTRL"].update(text="Controller")))
        self.assertIn("at most 8", self.error(lambda d: d["inside"].update({f"B{i}": {"kind": "box"} for i in range(9)})))


class PdfCreditTests(unittest.TestCase):
    def test_keywords_are_added_once_and_pages_stay(self):
        tagged = tag_pdf(pdf(3))
        self.assertIn(KEYWORDS.encode(), tagged)
        self.assertTrue(tagged.startswith(pdf(3)))
        self.assertEqual(kids(tagged), [1, 2, 3])
        self.assertEqual(tag_pdf(tagged), tagged)

    def test_signed_and_other_files_stay_untouched(self):
        signed = pdf(1, b"/ByteRange [0 1] ")
        self.assertEqual(tag_pdf(signed), signed)
        self.assertEqual(tag_pdf(b"text"), b"text")


if __name__ == "__main__":
    unittest.main()
