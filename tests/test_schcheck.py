import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from scripts import projectctl, schcheck

LIBRARY = """(lib_symbols
 (symbol "R" (symbol "R_0_1" (rectangle (start -1 2.5) (end 1 -2.5)))
  (symbol "R_1_1" (pin passive line (at 0 3.81 270) (length 1.27) (name "~") (number "1"))
                  (pin passive line (at 0 -3.81 90) (length 1.27) (name "~") (number "2"))))
 (symbol "GND" (symbol "GND_0_1" (polyline (pts (xy 0 0) (xy 0 -1.27) (xy 1.27 -1.27) (xy 0 -2.54) (xy -1.27 -1.27) (xy 0 -1.27))))
  (symbol "GND_1_1" (pin power_in line (at 0 0 270) (length 0) (name "~") (number "1"))))
 (symbol "FET" (symbol "FET_0_1" (rectangle (start -5 5) (end 5 -5)))
  (symbol "FET_1_1" (pin input line (at -7.62 0 0) (length 2.54) (name "G") (number "4"))
   (pin passive line (at 7.62 2.54 180) (length 2.54) (name "S") (number "1"))
   (pin passive line (at 7.62 0 180) (length 2.54) (name "S") (number "2"))
   (pin passive line (at 7.62 -2.54 180) (length 2.54) (name "S") (number "3")))))"""


def part(lib, ref, x, y, angle=0, value="1k"):
    return (f'(symbol (lib_id "{lib}") (at {x} {y} {angle}) (unit 1) '
            f'(property "Reference" "{ref}" (at {x + 8} {y - 7} 0) (effects (font (size 1.27 1.27)) (justify left))) '
            f'(property "Value" "{value}" (at {x + 8} {y + 7} 0) (effects (font (size 1.27 1.27)) (justify left))))')


def wire(*points):
    return " ".join(f"(wire (pts (xy {a} {b}) (xy {c} {d})))" for (a, b), (c, d) in zip(points, points[1:]))


def label(name, x, y, angle=0):
    side = "right" if angle == 180 else "left"
    return f'(label "{name}" (at {x} {y} {angle}) (effects (font (size 1.27 1.27)) (justify {side} bottom)))'


class SchematicCheckTests(unittest.TestCase):
    def check(self, *items):
        path = Path(tempfile.mkdtemp()) / "s.kicad_sch"
        path.write_text(f"(kicad_sch {LIBRARY} {' '.join(items)})", encoding="utf-8")
        self.path = path
        return " | ".join(f"{where}: {what}" for where, what, _ in schcheck.check_sheet(path)[0])

    def test_clean_sheet(self):
        self.assertEqual(self.check(part("R", "R1", 50, 50), part("R", "R2", 50, 70), wire((50, 53.81), (50, 66.19))), "")

    def test_small_step_where_the_wire_should_be_straight(self):
        found = self.check(part("R", "R1", 50, 50), part("R", "R2", 52.54, 70),
                           wire((50, 53.81), (50, 60), (52.54, 60), (52.54, 66.19)))
        self.assertIn("R1 - R2", found)
        self.assertIn("not straight: 2.54 mm step", found)

    def test_snake_between_series_parts(self):
        found = self.check(part("R", "R1", 50, 50), part("R", "R2", 80, 50),
                           wire((50, 53.81), (50, 60), (65, 60), (65, 40), (80, 40), (80, 46.19)))
        self.assertIn("4 bends", found)

    def test_wires_of_one_part_crossing(self):
        found = self.check(part("FET", "X1", 50, 50), wire((57.62, 47.46), (70, 47.46), (70, 60)),
                           wire((57.62, 52.54), (65, 52.54), (65, 40)))
        self.assertIn("X1: its own wires cross", found)

    def test_net_name_beside_the_wire_or_at_a_corner(self):
        r1 = part("R", "R1", 50, 50)
        self.assertIn("past the end", self.check(r1, wire((50, 46.19), (50, 40)), label("UVG", 50, 40, 90)))
        self.assertIn("hangs at a corner", self.check(r1, wire((50, 46.19), (50, 40), (70, 40)), label("UVG", 50, 40, 90)))
        self.assertEqual(self.check(r1, wire((50, 46.19), (50, 40), (70, 40)), label("UVG", 55, 40)), "")

    def test_ground_upside_down(self):
        gnd = '(symbol (lib_id "GND") (at 50 40 180) (unit 1) (property "Reference" "#PWR1" (at 0 0 0) (hide yes)) ' \
              '(property "Value" "GND" (at 50 35 0) (effects (font (size 1.27 1.27)))))'
        self.assertIn("GND points up", self.check(part("R", "R1", 50, 50), gnd, wire((50, 46.19), (50, 40))))
        self.assertNotIn("GND", self.check(part("R", "R1", 50, 30), gnd.replace("40 180", "40 0").replace("50 35", "50 45"),
                                           wire((50, 33.81), (50, 40))))

    def test_box_fet_with_ragged_labels(self):
        found = self.check(part("FET", "Q3", 50, 50), *(wire((57.62, y), (x, y)) + label("SW2", x, y)
                                                         for x, y in ((68, 47.46), (62, 50), (65, 52.54))))
        self.assertIn("Q3: empty box", found)
        self.assertIn("same label on 3 pins", found)
        self.assertIn("different distances", found)

    def test_text_on_a_part(self):
        self.assertIn("text 'R1': lies on R2", self.check(part("R", "R1", 50, 50), part("R", "R2", 58.5, 43)))

    def test_notes_on_parts_long_notes_and_too_much_text(self):
        def note(text, x, y):
            return f'(text "{text}" (at {x} {y} 0) (effects (font (size 1.27 1.27)) (justify left bottom)))'
        r1 = part("R", "R1", 50, 50)
        self.assertEqual(self.check(r1, note("POWER INPUT", 30, 30)), "")
        self.assertRegex(self.check(r1, note("Pull-up for I2C", 49, 51)), r"note 'Pull-up for I2C' \(.*\): lies on R1")
        long = self.check(r1, note("line one\\nline two\\nline three\\nline four", 100, 100))
        self.assertIn("4 lines", long)
        many = self.check(r1, *[note("This note explains one more design choice", 100, 20 + 6 * i) for i in range(7)])
        self.assertIn("7 notes", many)
        self.assertIn("too much text on this sheet", many)
        self.assertEqual(self.check(*[note("Cover page text that may be long " * 4, 20, 20 + 6 * i) for i in range(9)]), "")
        frame = '(text_box "MCU" (at 30 30 0) (size 60 60) (effects (font (size 1.27 1.27))))'
        self.assertEqual(self.check(r1, frame), "")
        shown = r1[:-1] + ' (property "Footprint" "R_0402" (at 58 60 0) (effects (font (size 1.27 1.27)) (justify left))))'
        self.assertIn("R1: more than reference and value shown", self.check(shown))

    def test_command(self):
        self.check(part("FET", "U1", 50, 50))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(projectctl.main(["check-sch", str(self.path)]), 1)
            self.assertEqual(projectctl.main(["check-sch", str(self.path), "--ignore", "U1"]), 0)
        self.assertIn("show the inner function", out.getvalue())

    def test_controlled_lines_are_marked(self):
        record = {"lines": [{"name": "USB", "type": "diff", "z": 90, "nets": ["USB_D*"]},
                            {"name": "RF 50", "type": "gcpw", "z": 50, "nets": ["RF_*"]},
                            {"name": "Clock", "type": "single", "z": 50, "nets": ["CLK*"]}]}
        note = '(text "USB D+/D- · 90 Ω diff" (at 80 40 0) (effects (font (size 1.27 1.27))))'
        self.check(label("USB_D+", 60, 50), label("USB_D-", 60, 55), label("RF_OUT", 60, 70), note,
                   '(text "LVDS 100 ohm diff" (at 80 90 0) (effects (font (size 1.27 1.27))))')
        rows, problems, notes = schcheck.controlled(self.path, record)
        self.assertEqual(rows[0], ("USB", "90 Ω diff", ["USB_D+", "USB_D-"], ["s.kicad_sch"]))
        self.assertEqual([where for where, _, _ in problems], ["line RF 50 (RF_OUT)", "line Clock"])
        self.assertIn("write '50 Ω RF'", problems[0][2])
        self.assertIn("no net named CLK*", problems[1][1])
        self.assertEqual(len(notes), 2)
        self.assertIn("net classes not checked", notes[0])
        self.assertIn("'100 Ω'", notes[1])
        self.path.with_suffix(".kicad_pro").write_text(
            '{"net_settings": {"netclass_patterns": [{"netclass": "RF", "pattern": "RF_*"}]}}', encoding="utf-8")
        self.path.write_text(self.path.read_text(encoding="utf-8").replace("(at 80 40 0)", "(at 250 180 0)"), encoding="utf-8")
        rows, problems, notes = schcheck.controlled(self.path, record)
        self.assertEqual([what.split(" on ")[0] for _, what, _ in problems],
                         ["no net class", "its impedance note", "no impedance note", "no net named CLK* in the schematic"])
        low = schcheck.write_list(self.path, rows)
        schcheck.write_list(self.path, rows)
        text = self.path.read_text(encoding="utf-8")
        self.assertEqual(text.count("CONTROLLED LINES"), 1)
        self.assertIn("USB · 90 Ω diff · USB_D+, USB_D-", text)
        self.assertGreater(low, 180)
        self.assertEqual(len(schcheck.controlled(self.path, record)[1]), 4)
        out = io.StringIO()
        stack = self.path.parent / "stackup.json"
        example = Path(projectctl.__file__).parents[1] / "Hardware-Library" / "drc-rules" / "stackup.example.json"
        stack.write_text(example.read_text(encoding="utf-8"), encoding="utf-8")
        with contextlib.redirect_stdout(out):
            self.assertEqual(projectctl.main(["check-sch", str(self.path)]), 1)
        self.assertIn("USB | 90 Ω diff | USB_D+, USB_D-", out.getvalue())
        self.assertIn("line RF 50 (RF_OUT): no impedance note", out.getvalue())


if __name__ == "__main__":
    unittest.main()
