import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from scripts import designcalc, powerbudget, projectctl, revdiff

LIBRARY = Path(__file__).resolve().parents[1] / "Hardware-Library" / "drc-rules"


class DesignCalcTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def write(self, name, text):
        path = self.tmp / name
        path.write_text(text, encoding="utf-8")
        return path

    def run_cmd(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = projectctl.main(list(args))
        return code, out.getvalue()

    def test_derating_names_the_overstressed_part(self):
        self.assertEqual(self.run_cmd("derating", str(LIBRARY / "derating.example.json"))[0], 0)
        data = {"parts": [{"ref": "C1", "kind": "ceramic-voltage", "rated": 16, "applied": 12},
                          {"ref": "C2", "kind": "tantalum-voltage", "rated": 16, "applied": 5},
                          {"ref": "R1", "kind": "resistor-power", "rated": 0.1, "applied": 0.055},
                          {"ref": "X1", "kind": "magic", "rated": 1, "applied": 1}]}
        rows, problems = designcalc.derating(data)
        text = " | ".join(f"{a}: {b} -> {c}" for a, b, c in problems)
        self.assertIn("C1: ceramic-voltage: 12 on a rating of 16 is 75 %, limit 60 %", text)
        self.assertIn("take a part rated 20 or more", text)
        self.assertIn("X1: \"kind\" 'magic' is not known", text)
        self.assertEqual([r[0] for r in rows], ["C1", "C2", "R1"])
        data["profile"] = "high"
        self.assertIn("R1: resistor-power", " ".join(p[0] + ": " + p[1] for p in designcalc.derating(data)[1]))
        data["limits"] = {"ceramic-voltage": 80, "resistor-power": 60, "magic": 100}
        self.assertEqual(designcalc.derating(data)[1], [])

    def test_tolerance_gives_the_worst_corners(self):
        self.assertEqual(self.run_cmd("tolerance", str(LIBRARY / "tolerance.example.json"))[0], 0)
        item = {"name": "FB", "unit": "V", "formula": "vref * (1 + rt / rb)",
                "values": {"vref": [0.8, 1.5], "rt": [31600, 1], "rb": [10000, 1]}, "min": 3.2, "max": 3.4}
        rows, problems = designcalc.tolerance({"circuits": [item]})
        self.assertAlmostEqual(rows[0][3], 3.328, places=3)
        self.assertAlmostEqual(rows[0][2], 0.788 * (1 + 31284 / 10100), places=4)
        self.assertAlmostEqual(rows[0][4], 0.812 * (1 + 31916 / 9900), places=4)
        self.assertEqual(rows[0][7], "vref")
        self.assertIn("worst case 3.43 V is above the limit 3.4", problems[0][1])
        for formula in ("__import__('os')", "vref.real", "open('x')", "rt[0]", "missing * 2"):
            self.assertIn("cannot be worked out", designcalc.tolerance({"circuits": [dict(item, formula=formula)]})[1][0][1])

    def test_bring_up_plan_uses_the_power_tree(self):
        data = powerbudget.load(LIBRARY / "power-tree.example.json")
        text = powerbudget.bring_up(data, powerbudget.budget(data)[0], {"+3V3": "TP2"}, "DR1-R01")
        self.assertIn("| Voltage of +3V3 (made by U2) | TP2 | 3.13 … 3.46 V |", text)
        self.assertIn("Supply set to 12 V, current limit 0.17 A", text)
        self.assertIn("Voltage of +5V (made by U1) | test point or pin of this net | 4.75 … 5.25 V", text)

    def test_diff_of_netlists_boms_and_boards(self):
        old = self.write("a.csv", "Ref,Pin,Net\nU1,1,+3V3\nU1,2,GND\nU1,3,SDA\nR1,1,SDA\nR1,2,+3V3\nC1,1,+3V3\nC1,2,GND\n")
        new = self.write("b.csv", "Ref,Pin,Net\nU1,1,+3V3\nU1,2,GND\nU1,3,I2C_SDA\nR1,1,I2C_SDA\nR1,2,+5V\nR2,1,+5V\nR2,2,GND\n")
        rows = revdiff.diff(old, new)[1]
        self.assertIn(("net renamed", "SDA", "now I2C_SDA (2 pins)"), rows)
        self.assertIn(("pin moved", "R1.2", "+3V3 -> +5V"), rows)
        self.assertIn(("part added", "R2", ""), rows)
        self.assertIn(("part removed", "C1", ""), rows)
        bom = "Designator,Qty,Comment,Footprint,MPN\n\"R1, R2\",2,10k,0402,RC0402-10K\nC1,1,100n,0402,CL05\n"
        kind, rows = revdiff.diff(self.write("x.csv", bom), self.write("y.csv", bom.replace("\"R1, R2\",2,10k", "R1,1,4k7").replace("CL05", "GRM155")))
        self.assertEqual(kind, "bom")
        self.assertEqual(rows, [("Comment changed", "R1", "10k -> 4k7"), ("MPN changed", "C1", "CL05 -> GRM155"), ("part removed", "R2", "RC0402-10K")])
        part = '(footprint "lib:R" (layer "F.Cu") (at 10 10 0) (property "Reference" "R1" (at 0 0 0)))'
        a = self.write("a.kicad_pcb", f"(kicad_pcb {part})")
        b = self.write("b.kicad_pcb", f"(kicad_pcb {part.replace('(at 10 10 0)', '(at 13 14 90)').replace('F.Cu', 'B.Cu')})")
        self.assertEqual(revdiff.diff(a, b)[1], [("moved", "R1", "5.00 mm to 13, 14"), ("side changed", "R1", "Top -> Bottom"), ("turned", "R1", "0° -> 90°")])
        code, text = self.run_cmd("diff", str(a), str(b), "--report", str(self.tmp / "d.md"))
        self.assertEqual(code, 0)
        self.assertIn("DIFF (board): 3 changes.", text)
        self.assertIn("| moved | R1 |", (self.tmp / "d.md").read_text(encoding="utf-8"))
        self.assertEqual(self.run_cmd("diff", str(old), str(a))[0], 2)

    def test_analysis_report_puts_every_result_on_one_page(self):
        import json
        state = json.loads((LIBRARY.parents[1] / "examples" / "DR00001-usb-c-led" / "workflow-state.json").read_text(encoding="utf-8"))
        self.write("workflow-state.json", json.dumps(state))
        args = ("--state", str(self.tmp / "workflow-state.json"))
        self.assertIn("Nothing to show yet", self.run_cmd("analysis-report", *args)[1])
        (self.tmp / "Hardware").mkdir()
        (self.tmp / "Simulation" / "ldo").mkdir(parents=True)
        (self.tmp / "Hardware" / "power-tree.json").write_text((LIBRARY / "power-tree.example.json").read_text(encoding="utf-8"), encoding="utf-8")
        (self.tmp / "Hardware" / "derating.json").write_text('{"parts": [{"ref": "C1", "kind": "ceramic-voltage", "rated": 6.3, "applied": 5}]}', encoding="utf-8")
        table = self.tmp / "Simulation" / "ldo" / "step.csv"
        table.write_text("time,V(out)\n0,3.30\n1e-3,3.21\n2e-3,3.30\n", encoding="utf-8")
        self.assertEqual(self.run_cmd("sim-plot", str(table), "--unit", "V", "--limit", "V(out)>3.2", "--stage", "post-layout", *args)[0], 0)
        code, text = self.run_cmd("analysis-report", *args)
        self.assertEqual(code, 1)  # the derating record fails
        self.assertIn("PASS: step", text)
        self.assertIn("FAIL: Part stress (derating)", text)
        page = (self.tmp / "Review" / "R01" / "DR00001-R01_ANALYSIS.html").read_text(encoding="utf-8")
        self.assertIn("<svg", page)
        self.assertIn("simulation with the routed copper", page)
        self.assertIn("1 fail", page)
        self.assertIn("V(out) &gt; 3.2 V", page)
        self.assertIn("TA2DOU d0ukan", page)
        self.assertNotIn("<script", page)
        cut = self.tmp / "Simulation" / "far.csv"
        cut.write_text("angle,E\n" + "".join(f"{a},{5 - abs(a - 180) / 6:.2f}\n" for a in range(0, 361, 10)), encoding="utf-8")
        code, text = self.run_cmd("pattern", str(cut), "--min-peak", "6", *args)
        self.assertEqual(code, 1)
        self.assertIn("FAIL: peak gain > 6 dBi (worst 5 dBi)", text)
        (self.tmp / "Simulation" / "DR00001-R01_SIM-patch-current.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        text = self.run_cmd("analysis-report", *args)[1]
        self.assertIn("PICTURE: patch-current", text)
        self.assertIn("FAIL: far", text)
        sphere = self.tmp / "Simulation" / "sphere.csv"
        sphere.write_text("theta,phi,gain\n" + "".join(f"{t},{p},{6 - t / 10:.1f}\n" for t in range(0, 181, 30) for p in range(0, 361, 45)), encoding="utf-8")
        code, text = self.run_cmd("pattern", str(sphere), "--min-peak", "5", *args)
        self.assertEqual((code, "PASS: peak gain > 5 dBi (worst 6 dBi)" in text), (0, True))
        self.assertIn("--min-peak", self.run_cmd("pattern", str(sphere), "--limit", "gain>0", "--force", *args)[1])
        field = self.tmp / "Simulation" / "heat.csv"
        field.write_text("x,y,T\n" + "".join(f"{x},{y},{25 + x + y}\n" for x in range(0, 31, 10) for y in range(0, 21, 10)), encoding="utf-8")
        code, text = self.run_cmd("field-map", str(field), "--unit", "°C", "--max", "70", *args)
        self.assertEqual(code, 1)
        self.assertIn("FAIL: T < 70 °C (worst 75 °C)", text)
        self.assertIn("needs three columns", self.run_cmd("field-map", str(cut), "--force", *args)[1])
        self.run_cmd("analysis-report", *args)
        page = (self.tmp / "Review" / "R01" / "DR00001-R01_ANALYSIS.html").read_text(encoding="utf-8")
        self.assertEqual(page.count('<canvas class="v3"'), 2)
        self.assertIn("<script>", page)
        self.assertIn("data:image/png;base64,", (self.tmp / "Review" / "R01" / "DR00001-R01_ANALYSIS.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
