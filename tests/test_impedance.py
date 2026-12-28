import contextlib
import copy
import io
import json
import math
import tempfile
import unittest
from pathlib import Path

from scripts import impedance, lengthcheck, projectctl

RECORD = json.loads(impedance.EXAMPLE.read_text(encoding="utf-8"))
STACK = ('(setup (stackup (layer "F.Cu" (type "copper") (thickness 0.035)) '
         '(layer "dielectric 1" (type "prepreg") (thickness 0.2104) (material "FR4") (epsilon_r 4.4)) '
         '(layer "In1.Cu" (type "copper") (thickness 0.0152)) (layer "dielectric 2" (type "core") (thickness 1.065) (epsilon_r 4.6)) '
         '(layer "In2.Cu" (type "copper") (thickness 0.0152)) (layer "dielectric 3" (type "prepreg") (thickness 0.2104) (epsilon_r 4.4)) '
         '(layer "B.Cu" (type "copper") (thickness 0.035))))')


def seg(net, x1, y1, x2, y2, width=0.283, layer="F.Cu"):
    return f'(segment (start {x1} {y1}) (end {x2} {y2}) (width {width}) (layer "{layer}") (net "{net}"))'


def via(net, x, y):
    return f'(via (at {x} {y}) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net "{net}"))'


def plane(layer, net="GND", x1=-20, y1=-20, x2=80, y2=80, fill=True):
    pts = f"(pts (xy {x1} {y1}) (xy {x2} {y1}) (xy {x2} {y2}) (xy {x1} {y2}))"
    return f'(zone (net "{net}") (layer "{layer}") (polygon {pts})' + (f' (filled_polygon (layer "{layer}") {pts}))' if fill else ")")


PLANES = (plane("In1.Cu"), plane("In2.Cu"))


def usb(extra=0.0, gap=0.17, width=0.283):
    pitch = gap + width
    return [seg("/USB_D+", 0, 0, 20, 0, width), seg("/USB_D-", 0, pitch, 20 + extra, pitch, width)]


class ImpedanceTests(unittest.TestCase):
    def test_formulas_give_the_known_values(self):
        self.assertAlmostEqual(impedance.microstrip(3.0, 1.6, 0.035, 4.5)[0], 50, delta=2.5)
        self.assertAlmostEqual(impedance.microstrip(0.35, 0.2104, 0.035, 4.4)[0], 50, delta=3)
        self.assertAlmostEqual(impedance.stripline(0.15, 0.2, 0.2, 0.0175, 4.4)[0], 50, delta=3)
        low, high = impedance.stripline(0.15, 0.1, 0.3, 0.0175, 4.4)[0], impedance.stripline(0.15, 0.2, 0.2, 0.0175, 4.4)[0]
        self.assertLess(low, high)
        self.assertLess(impedance.gcpw(0.35, 0.15, 0.2104, 0.035, 4.4)[0], impedance.microstrip(0.35, 0.2104, 0.035, 4.4)[0])
        self.assertAlmostEqual(impedance.gcpw(0.35, 5.0, 0.2104, 0.0, 4.4)[0], impedance.microstrip(0.35, 0.2104, 0.0, 4.4)[0], delta=4)
        self.assertLess(impedance.pair(50, 0.1, 0.2, False), impedance.pair(50, 0.4, 0.2, False))

    def test_example_record_gives_a_geometry_for_every_line(self):
        self.assertEqual(impedance.validate(RECORD), [])
        rows = {row[0]: row for row in impedance.plan(RECORD)}
        self.assertEqual(set(rows), {"USB", "RF 50", "Clock"})
        for name, layer, structure, width, gap, z, target, tol, delay, confirmed, note in rows.values():
            self.assertEqual(note, "", name)
            self.assertAlmostEqual(z, target, delta=target * tol / 100)
            self.assertTrue(4.5 < delay < 7.5)
        self.assertTrue(rows["Clock"][9])
        self.assertFalse(rows["USB"][9])
        self.assertIn("microstrip over In1.Cu", rows["USB"][2])
        inner = impedance.layer_model(RECORD, "In1.Cu")
        self.assertTrue(inner["inner"])
        self.assertEqual(impedance.structure(inner, "single"), "stripline over F.Cu and In2.Cu")

    def test_thicker_dielectric_needs_a_wider_trace(self):
        thick = copy.deepcopy(RECORD)
        thick["layers"][1]["t"] = 0.0994
        a = impedance.width_for(impedance.layer_model(RECORD, "F.Cu"), "single", 50)
        b = impedance.width_for(impedance.layer_model(thick, "F.Cu"), "single", 50)
        self.assertGreater(a, 1.8 * b)

    def test_record_problems_are_named(self):
        def problems(change):
            data = copy.deepcopy(RECORD)
            change(data)
            return "\n".join(impedance.validate(data))
        self.assertIn('"source" is missing', problems(lambda d: d.pop("source")))
        self.assertIn('"er" needs', problems(lambda d: d["layers"][1].pop("er")))
        self.assertIn("thickness is in mm", problems(lambda d: d["layers"][0].update(t=35)))
        self.assertIn("not in the stack-up", problems(lambda d: d["lines"][0].update(layers=["In9.Cu"])))
        self.assertIn('needs "gap"', problems(lambda d: d["lines"][1].pop("gap")))
        self.assertIn('"type" must be', problems(lambda d: d["lines"][0].update(type="pair")))

    def check(self, *items, record=RECORD, stack=STACK, planes=PLANES):
        path = Path(tempfile.mkdtemp()) / "b.kicad_pcb"
        path.write_text(f"(kicad_pcb (version 20240108) {stack} {' '.join(items + tuple(planes))})", encoding="utf-8")
        self.path = path
        rows, problems, notes = lengthcheck.check(path, record)
        return rows, " | ".join(f"{where}: {what}" for where, what, _ in problems), notes

    def test_matched_pair_is_clean_and_measured(self):
        rows, problems, _ = self.check(*usb())
        self.assertEqual(problems, "")
        self.assertEqual(rows[0]["name"], "USB_D")
        self.assertAlmostEqual(rows[0]["length"], 20)
        self.assertIn("F.Cu 0.283/0.17 ≈90 Ω", rows[0]["shape"])
        self.assertIn("| USB_D | USB | 90 Ω |", lengthcheck.table(rows))

    def test_length_difference_width_and_layer_faults(self):
        self.assertIn("USB_D: length difference 0.400 mm, limit 0.15 mm", self.check(*usb(extra=0.4))[1])
        self.assertIn("ohm with width 0.15 mm and gap 0.17 mm; target 90 ohm", self.check(*usb(width=0.15))[1])
        back = [s.replace("F.Cu", "B.Cu") for s in usb()]
        self.assertIn("runs on B.Cu, which the record does not allow", self.check(*back)[1])
        self.assertIn("has no partner net", self.check(seg("/USB_D+", 0, 0, 20, 0))[1])
        apart = usb() + [seg("/USB_D+", 20, 0, 40, 0), seg("/USB_D-", 20, 0.453, 20, 6), seg("/USB_D-", 20, 6, 40, 6)]
        self.assertIn("do not run as a pair", self.check(*apart)[1])

    def test_recorded_geometry_and_group_matching(self):
        rows, problems, _ = self.check(seg("CLK_A", 0, 0, 30, 0, 0.35), seg("CLK_B", 0, 5, 28, 5, 0.3))
        self.assertIn("CLK_B on F.Cu: width 0.3 mm, record 0.35 mm", problems)
        self.assertIn("CLK_B: 2.00 mm shorter than CLK_A in group Clock, limit 1 mm", problems)
        self.assertIn("as recorded", rows[0]["shape"])

    def test_vias_arcs_old_net_numbers_and_stackup_mismatch(self):
        record = copy.deepcopy(RECORD)
        record["lines"] = [{"name": "Any", "type": "single", "nets": ["SIG"]}]
        old = ('(net 1 "SIG") (segment (start 0 0) (end 10 0) (width 0.2) (layer "F.Cu") (net 1)) '
               '(via (at 10 0) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net 1)) (net 2 "GND") '
               '(via (at 10 1) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net 2)) '
               '(segment (start 10 0) (end 20 0) (width 0.2) (layer "B.Cu") (net 1)) '
               '(arc (start 20 0) (mid 20.7071 0.2929) (end 21 1) (width 0.2) (layer "B.Cu") (net 1))')
        rows, problems, _ = self.check(old, record=record)
        self.assertEqual(problems, "")
        self.assertAlmostEqual(rows[0]["length"], 20 + math.pi / 2 + 1.5862 - 0.035, places=2)
        self.assertEqual(rows[0]["vias"], 1)
        thin = STACK.replace("(thickness 0.2104) (material", "(thickness 0.0994) (material")
        self.assertIn("the board file says 0.0994 mm, the record 0.2104 mm", self.check(*usb(), stack=thin)[1])
        self.assertIn("no stack-up", " ".join(self.check(*usb(), stack="")[2]))

    def test_rf_line_must_bend_with_wide_arcs(self):
        def rf(*items):
            return self.check(*(s.replace("0.283", "0.34") for s in items))[1]
        corner = [seg("RF_IN", 0, 0, 10, 0), seg("RF_IN", 10, 0, 15, 5)]
        self.assertIn("RF_IN: 1 corners on a line that must curve: x=10 y=0 (45°)", rf(*corner))
        arc = '(arc (start 10 0) (mid {m} {m2}) (end {e} {e}) (width 0.34) (layer "F.Cu") (net "RF_IN"))'
        wide = [seg("RF_IN", 0, 0, 10, 0), arc.format(m=11.4142, m2=0.5858, e=12).replace("(end 12 12)", "(end 12 2)"),
                seg("RF_IN", 12, 2, 12, 10)]
        self.assertEqual(rf(*wide), "")
        tight = [seg("RF_IN", 0, 0, 10, 0), '(arc (start 10 0) (mid 10.3536 0.1464) (end 10.5 0.5) (width 0.34) (layer "F.Cu") (net "RF_IN"))',
                 seg("RF_IN", 10.5, 0.5, 10.5, 10)]
        self.assertIn("1 arcs tighter than 3× the width; smallest radius 0.50 mm", rf(*tight))
        self.assertEqual(self.check(seg("CLK_A", 0, 0, 10, 0, 0.35), seg("CLK_A", 10, 0, 15, 5, 0.35))[1], "")

    def test_plane_under_the_line_return_via_and_stub(self):
        clk = [seg("CLK1", 0, 0, 20, 0, 0.35)]
        self.assertEqual(self.check(*clk)[1], "")
        self.assertIn("CLK1: no plane on In1.Cu under the line on F.Cu", self.check(*clk, planes=())[1])
        self.assertIn("the zone there is not filled", self.check(*clk, planes=[plane("In1.Cu", fill=False)])[1])
        self.assertIn("CLK1: 4.0 mm on F.Cu run over no copper of In1.Cu, first at x=15.00",
                      self.check(*clk, planes=[plane("In1.Cu", x2=15)])[1])
        split = [plane("In1.Cu", x2=10), plane("In1.Cu", "+3V3", x1=10)]
        self.assertIn("crosses from the GND plane to the +3V3 plane on In1.Cu at x=10", self.check(*clk, planes=split)[1])
        inner = clk + ['(via (at 20 0) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net "CLK1"))',
                       seg("CLK1", 20, 0, 40, 0, 0.35, "In1.Cu")]
        record = copy.deepcopy(RECORD)
        record["lines"][2].update(layers=["F.Cu", "In1.Cu"], use=None)
        rows, problems, notes = self.check(*inner, record=record, planes=PLANES + (plane("F.Cu"),))
        self.assertIn("1 layer changes without a return via within 2 mm; x=20.00 y=0.00: none on the board", problems)
        self.assertTrue(any("via stub 1.32 mm" in n and "resonates near 27 GHz" in n for n in notes), notes)
        record["lines"][2]["fmax"] = 10
        _, problems, _ = self.check(*inner, via("GND", 21, 0), record=record, planes=PLANES + (plane("F.Cu"),))
        self.assertNotIn("return via", problems)
        self.assertIn("the line carries 10 GHz", problems)

    def test_commands(self):
        tmp = Path(tempfile.mkdtemp())

        def run(*args):
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                code = projectctl.main(list(args))
            return code, out.getvalue()
        code, out = run("impedance", str(impedance.EXAMPLE))
        self.assertEqual(code, 0, out)
        self.assertIn("formula only", out)
        self.assertIn("DIF-06", out)
        self.check(*usb(extra=0.4))
        record = tmp / "stackup.json"
        self.assertEqual(run("impedance", str(record), "--from-board", str(self.path))[0], 0)
        self.assertEqual(len(json.loads(record.read_text(encoding="utf-8"))["layers"]), 7)
        self.assertIn("STACK-UP BLOCKED", run("impedance", str(record))[1])
        self.assertIn("--force", run("impedance", str(record), "--from-board", str(self.path))[1])
        code, out = run("check-length", str(self.path), "--stackup", str(impedance.EXAMPLE), "--report", str(tmp / "lines.md"))
        self.assertEqual(code, 1)
        self.assertIn("add 0.400 mm to /USB_D+", out)
        self.assertIn("| USB_D |", (tmp / "lines.md").read_text(encoding="utf-8"))
        self.assertIn("not found", run("impedance", str(tmp / "none.json"))[1])


if __name__ == "__main__":
    unittest.main()
