import contextlib
import io
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts import projectctl, schpdf
from tests.test_autoroute import state

import sys


def pdf(pages, extra=b""):
    """A small classic PDF; page object 10+i stands for printed page i."""
    objects = {1: b"<< /Type /Pages /Kids [" + b" ".join(b"%d 0 R" % (10 + i) for i in range(1, pages + 1))
               + b"] /Count %d >>" % pages, 2: b"<< /Type /Catalog /Pages 1 0 R >>"}
    objects.update({10 + i: b"<< /Type /Page /Parent 1 0 R /MediaBox [0 0 %d 100] >>" % (100 + i)
                    for i in range(1, pages + 1)})
    data, offsets = b"%PDF-1.5\n", {}
    for number, body in objects.items():
        offsets[number] = len(data)
        data += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(data)
    data += b"xref\n0 1\n0000000000 65535 f \n"
    for number, offset in offsets.items():
        data += b"%d 1\n%010d 00000 n \n" % (number, offset)
    return data + b"trailer\n<< /Size 99 /Root 2 0 R " + extra + b">>\nstartxref\n%d\n%%%%EOF\n" % xref


def kids(data):
    """Page objects in reading order, through the last xref section."""
    xref = int(re.findall(rb"startxref\s+(\d+)", data)[-1])
    found = None
    while not found:  # follow /Prev to the section that holds object 1
        found = re.search(rb"\n1 1\n(\d{10})", data[xref:data.index(b"trailer", xref)])
        xref = xref if found else int(re.search(rb"/Prev (\d+)", data[xref:]).group(1))
    offset = int(found.group(1))
    body = data[offset:data.index(b"endobj", offset)]
    return [int(n) - 10 for n in re.findall(rb"(\d+) 0 R", body.split(b"/Kids")[1])]


def sheet(uuid, name, page, project="board"):
    return (f'(sheet (uuid "{uuid}") (property "Sheetname" "{name}") (property "Sheetfile" "{name}.kicad_sch") '
            f'(instances (project "{project}" (path "/r" (page "{page}")))))')


class SchematicPdfTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.state = self.tmp / "workflow-state.json"
        self.state.write_text(json.dumps(state()), encoding="utf-8")
        self.root = self.tmp / "board.kicad_sch"

    def schematic(self, *sheets, page="4"):
        self.root.write_text(f'(kicad_sch {" ".join(sheets)} (sheet_instances (path "/" (page "{page}"))))', encoding="utf-8")

    def cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = projectctl.main(["sch-pdf", *map(str, args), "--out", str(self.tmp / "out"), "--state", str(self.state)])
        return code, out.getvalue()

    def test_kicad_root_sheet_moves_behind_the_cover(self):
        self.schematic(sheet("a", "cover", 1), sheet("b", "history", 10), sheet("c", "contents", 2),
                       sheet("d", "block", 3), sheet("e", "power", 5))
        # KiCad prints: root(4), 1, 2, 3, 5, 10
        self.assertEqual(schpdf.kicad_order(self.root), [2, 3, 4, 1, 5, 6])

        def run(cmd):
            Path(cmd[cmd.index("--output") + 1]).write_bytes(pdf(6))
        with mock.patch("scripts.release_export.find_kicad_cli", return_value="kicad-cli"), \
                mock.patch("scripts.release_export._run", side_effect=run), \
                mock.patch.dict(sys.modules, {"release_export": sys.modules["scripts.release_export"]}):
            code, out = self.cli(self.root)
        self.assertEqual(code, 0, out)
        self.assertEqual(kids((self.tmp / "out" / "DR00099-R01_SCH-draft.pdf").read_bytes()), [2, 3, 4, 1, 5, 6])

    def test_nested_sheets_and_stale_project_names(self):
        self.schematic(sheet("a", "cover", 1), sheet("b", "power", 3), page="2")
        (self.tmp / "power.kicad_sch").write_text(
            f'(kicad_sch {sheet("x", "ldo", 4)} {sheet("y", "old", 9, project="other")})', encoding="utf-8")
        self.assertEqual(schpdf.kicad_order(self.root), [2, 1, 3, 4])

    def test_page_number_errors(self):
        self.schematic(sheet("a", "cover", 1), sheet("b", "power", 1))
        self.assertRaisesRegex(ValueError, "used twice: 1", schpdf.kicad_order, self.root)
        self.schematic(sheet("a", "cover", ""))
        self.assertRaisesRegex(ValueError, "no page number", schpdf.kicad_order, self.root)

    def test_pdf_from_any_tool(self):
        source = self.tmp / "altium.pdf"
        source.write_bytes(pdf(3))
        self.assertIn("--order", self.cli(source)[1])
        self.assertIn("has 3 pages", self.cli(source, "--order", "1,2")[1])
        code, out = self.cli(source, "--order", "2,3,1")
        self.assertEqual(code, 0, out)
        result = (self.tmp / "out" / "DR00099-R01_SCH-draft.pdf").read_bytes()
        self.assertTrue(result.startswith(pdf(3)))  # the original content is untouched
        self.assertEqual(kids(result), [2, 3, 1])
        self.assertEqual(kids(schpdf.reorder(result, [3, 1, 2])), [1, 2, 3])  # a second update works too
        self.assertIn("--force", self.cli(source, "--order", "2,3,1")[1])

    def test_unsupported_pdf_is_explained(self):
        self.assertRaisesRegex(ValueError, "Not a PDF", schpdf.reorder, b"hello", [1])
        with mock.patch.dict(sys.modules, {"pypdf": None}):
            self.assertRaisesRegex(ValueError, "pip install pypdf", schpdf.reorder, pdf(2, b"/Encrypt 5 0 R "), [2, 1])


if __name__ == "__main__":
    unittest.main()
