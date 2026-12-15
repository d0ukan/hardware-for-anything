import contextlib
import copy
import io
import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from scripts import blockdiagram, projectctl
from scripts.credit import CREDIT
from scripts.pinmap import _items, _sexpr
from tests.test_autoroute import state

REPO = Path(__file__).resolve().parents[1]
EXAMPLE = REPO / "Hardware-Library" / "sheet-templates" / "block-diagram.example.json"


class BlockDiagramTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(EXAMPLE.read_text(encoding="utf-8"))

    def test_example_fits_a4_and_every_arrow_ends_on_a_block(self):
        page, drawing = blockdiagram.layout(self.data)
        self.assertEqual(page, "A4")
        for signal in self.data["signals"]:
            name = f"{signal['from']} -> {signal['to']}"
            points = next(p for n, p in drawing.wires if n == name)
            self.assertEqual(points[0][1], points[1][1], "signal arrows are horizontal")
            edges = [x for ref in (signal["from"], signal["to"])
                     for x in (drawing.boxes[ref].x, drawing.boxes[ref].x + drawing.boxes[ref].w)]
            for x, _ in points:
                self.assertLessEqual(min(abs(x - e) for e in edges), blockdiagram.HEAD)

    def test_blocks_do_not_overlap_and_stay_on_the_page(self):
        page, drawing = blockdiagram.layout(self.data)
        w, h = blockdiagram.PAGES[page]
        boxes = list(drawing.boxes.values())
        for i, a in enumerate(boxes):
            self.assertTrue(a.x >= 12 and a.y >= 12 and a.x + a.w <= w - 12 and a.y + a.h <= h - 12)
            for b in boxes[i + 1:]:
                self.assertTrue(a.x + a.w <= b.x or b.x + b.w <= a.x or a.y + a.h <= b.y or b.y + b.h <= a.y)

    def test_bad_input_is_refused_with_a_hint(self):
        def problems(change):
            data = copy.deepcopy(self.data)
            change(data)
            return " ".join(blockdiagram.validate(data))
        self.assertIn("loose arrow", problems(lambda d: d["signals"][0].update(to="U99")))
        self.assertIn("label is missing", problems(lambda d: d["signals"][0].update(label="")))
        self.assertIn("longer than", problems(lambda d: d["blocks"]["U1"].update(name="A very long name for one block")))
        self.assertIn("no supply", problems(lambda d: d["blocks"]["U5"].pop("rails")))
        self.assertIn("not connected", problems(lambda d: d["blocks"].update(X1={"name": "X", "kind": "connector"})))
        self.assertEqual(problems(lambda d: None), "")

    def test_small_board_without_signals(self):
        data = {"blocks": {"J1": {"name": "USB-C", "kind": "connector"}, "U1": {"name": "LDO", "kind": "power"},
                           "D1": {"name": "Power LED", "kind": "electromech", "rails": ["3V3"]}},
                "power": [{"from": "J1", "to": "U1", "label": "5 V"}], "rails": {"3V3": {"from": "U1"}}}
        self.assertEqual(blockdiagram.validate(data), [])
        _, drawing = blockdiagram.layout(data)
        self.assertIn("power D1", drawing.boxes)

    def test_loops_and_far_blocks_are_refused(self):
        self.data["power"].append({"from": "U3", "to": "U2", "label": "x"})
        self.assertRaisesRegex(ValueError, "loop", blockdiagram.layout, self.data)
        self.data["power"].pop()
        self.data["signals"].append({"from": "J2", "to": "J9", "label": "x", "type": "bus"})
        self.data["blocks"]["J9"] = {"name": "Far", "kind": "connector"}
        self.assertRaisesRegex(ValueError, "more than two steps", blockdiagram.layout, self.data)

    def test_command_writes_the_same_drawing_every_time(self):
        tmp = Path(tempfile.mkdtemp())
        (tmp / "s.json").write_text(json.dumps(state()), encoding="utf-8")
        sheet = tmp / "block-diagram.kicad_sch"

        def run(*extra):
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                code = projectctl.main(["block-diagram", str(EXAMPLE), "--out", str(tmp), "--kicad", str(sheet),
                                        "--info", "Designed=A & B", "--state", str(tmp / "s.json"), *extra])
            return code, out.getvalue()
        code, out = run()
        self.assertEqual(code, 0, out)
        svg = tmp / "DR00099-R01_BLOCK.svg"
        first = svg.read_bytes(), sheet.read_bytes()
        ET.fromstring(first[0])
        self.assertIn(CREDIT.encode(), first[0])
        self.assertTrue(_items(_sexpr(first[1].decode())[0], "rectangle"))
        self.assertIn("--force", run()[1])
        self.assertEqual(run("--force")[0], 0)
        self.assertEqual((svg.read_bytes(), sheet.read_bytes()), first)


class CreditTests(unittest.TestCase):
    def test_templates_carry_the_credit(self):
        import zipfile
        templates = REPO / "Manufacturing" / "templates"
        self.assertIn(CREDIT, (EXAMPLE.parent / "hfa-title-block.kicad_wks").read_text(encoding="utf-8"))
        for name in ("bom.xlsx", "bom-supplier.xlsx", "pnp.xlsx"):
            with zipfile.ZipFile(templates / name) as book:
                self.assertIn(CREDIT.encode(), book.read("xl/worksheets/sheet1.xml"), name)
        for name in ("bom.csv", "pnp.csv"):
            self.assertNotIn(CREDIT, (templates / name).read_text(encoding="utf-8-sig"))


if __name__ == "__main__":
    unittest.main()
