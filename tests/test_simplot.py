import cmath
import contextlib
import io
import json
import math
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from scripts import projectctl, simplot
from scripts.credit import CREDIT
from tests.test_export_bom import HEADER, state


def s2p(form="RI"):
    """A 20 dB matched pad with a mismatch that grows with frequency."""
    rows = [f"! test data\n# MHz S {form} R 50"]
    for i in range(21):
        f = 800 + 10 * i
        s11 = cmath.rect(0.05 + 0.02 * i, math.radians(30 + 6 * i))
        values = (s11, 0.9, 0.01, s11 / 2)
        if form == "RI":
            cells = [f"{v.real:.6f} {v.imag:.6f}" for v in map(complex, values)]
        elif form == "MA":
            cells = [f"{abs(v):.6f} {math.degrees(cmath.phase(v)):.4f}" for v in map(complex, values)]
        else:
            cells = [f"{20 * math.log10(abs(v)):.6f} {math.degrees(cmath.phase(v)):.4f}" for v in map(complex, values)]
        rows.append(f"{f} " + " ".join(cells))
    return "\n".join(rows) + "\n"


class SimPlotTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "s.json").write_text(json.dumps(state()), encoding="utf-8")

    def run_cmd(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = projectctl.main([*args, "--state", str(self.tmp / "s.json")])
        return code, out.getvalue()

    def test_touchstone_formats_give_the_same_values(self):
        found = []
        for form in ("RI", "MA", "DB"):
            path = self.tmp / f"{form}.s2p"
            path.write_text(s2p(form), encoding="utf-8")
            freqs, data, ref = simplot.touchstone(path)
            found.append(data)
            self.assertEqual((freqs[0], freqs[-1], len(freqs), ref), (800e6, 1000e6, 21, 50.0))
        for name in ("S11", "S21", "S12", "S22"):
            self.assertAlmostEqual(abs(found[0][name][5] - found[1][name][5]), 0, places=4)
            self.assertAlmostEqual(abs(found[0][name][5] - found[2][name][5]), 0, places=4)
        (self.tmp / "y.s2p").write_text("# GHz Y RI R 50\n1 0 0 0 0 0 0 0 0\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "export S parameters"):
            simplot.touchstone(self.tmp / "y.s2p")

    def test_limits_are_judged_inside_their_band(self):
        path = self.tmp / "pad.s2p"
        path.write_text(s2p(), encoding="utf-8")
        freqs, data, ref = simplot.touchstone(path)
        limits = simplot.parse_limits(["S11<-10@800M-900MHz", "S11 < -10 @ 800M-1G", "S21>-1", "S12<-30"])
        _, rows = simplot.layout_sparam(freqs, data, ref, limits, "pad")
        self.assertEqual([row[2] for row in rows], [True, False, True, True])
        self.assertIn("from 800 MHz to 900 MHz", rows[0][0])
        self.assertAlmostEqual(float(rows[0][1].split()[0]), 20 * math.log10(0.25), places=1)
        for bad, hint in (("S11=-10", "not understood"), ("S11<-10@900M-800M", "lower to the higher"), ("S11<-10@1x-2x", "Unknown unit")):
            with self.assertRaisesRegex(ValueError, hint):
                simplot.parse_limits([bad])
        with self.assertRaisesRegex(ValueError, "not in the data"):
            simplot.layout_sparam(freqs, data, ref, simplot.parse_limits(["S33<-10"]), "pad")

    def test_sparam_command_writes_the_picture_and_fails_on_a_broken_limit(self):
        path = self.tmp / "match" / "pad.s2p"
        path.parent.mkdir()
        path.write_text(s2p(), encoding="utf-8")
        code, out = self.run_cmd("sparam", str(path), "--limit", "S11<-10@800M-900M", "--title", "Pad")
        self.assertEqual(code, 0, out)
        svg = (path.parent / "DR00099-R01_SIM-pad.svg").read_text(encoding="utf-8")
        ET.fromstring(svg)
        for text in ("S PARAMETERS", "MARKERS (S11)", "PASS", "best match", CREDIT):
            self.assertIn(text, svg)
        self.assertIn("--force", self.run_cmd("sparam", str(path))[1])
        code, out = self.run_cmd("sparam", str(path), "--limit", "S11<-10", "--force")
        self.assertEqual(code, 1)
        self.assertIn("FAIL: S11 < -10 dB", out)
        self.assertIn("nothing was judged", self.run_cmd("sparam", str(path), "--force")[1])

    def test_spice_table_curves_and_limits(self):
        path = self.tmp / "step.txt"
        path.write_text("time\tV(out)\tI(L1)\n" + "".join(f"{i * 1e-4:.4e}\t{3.3 * (1 - math.exp(-i / 5)):.5f}\t{0.5 + i / 100:.4f}\n"
                                                         for i in range(60)), encoding="utf-8")
        x_name, xs, curves = simplot.table(path)
        self.assertEqual((x_name, list(curves), len(xs)), ("time", ["V(out)", "I(L1)"], 60))
        code, out = self.run_cmd("sim-plot", str(path), "--series", "v(out)", "--unit", "V", "--limit", "V(out)<3.4",
                                 "--limit", "V(out)>3.2@3m-5.9m")
        self.assertEqual(code, 0, out)
        self.assertIn("PASS: V(out) > 3.2 V from 3 ms to 5.9 ms", out)
        svg = (self.tmp / "DR00099-R01_SIM-step.svg").read_text(encoding="utf-8")
        self.assertIn("SIMULATION RESULT", svg)
        self.assertNotIn("I(L1)", svg)
        self.assertIn("Not in the data: V(x)", self.run_cmd("sim-plot", str(path), "--series", "V(x)", "--force")[1])
        ac = self.tmp / "ac.txt"
        ac.write_text("Freq.\tV(out)\n" + "".join(f"{10 ** (1 + i / 10):.5e}\t({-i / 4:.3f}dB,{-i:.2f}°)\n" for i in range(50)),
                      encoding="utf-8")
        self.assertEqual(simplot.table(ac)[2]["V(out)"][4], -1.0)
        self.assertEqual(self.run_cmd("sim-plot", str(ac), "--logx", "--unit", "dB", "--limit", "V(out)>-6@10-1k")[0], 0)
        bare = self.tmp / "bare.txt"
        bare.write_text("0 1\n1 2\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "header line"):
            simplot.table(bare)

    def test_bom_warns_about_missing_stock(self):
        def warnings(stock, notes=""):
            bom = self.tmp / "bom.csv"
            bom.write_text(HEADER + f"J1,1,USB-C,CONN_USB_C_16P,USB-C,TYPE-C-31-M-12,Korean Hroparts,,,,LCSC,C165948,Active,"
                           f"{stock},2026-12-28,,no alternate {notes}\n", encoding="utf-8")
            return "\n".join(projectctl.bom_problems(bom)[1])
        self.assertEqual(warnings("LCSC 1200"), "")
        self.assertIn("no Stock checked", warnings(""))
        self.assertIn("no stock and no 'lead time'", warnings("LCSC 0"))
        self.assertEqual(warnings("0", "lead time 12 weeks user approved"), "")


if __name__ == "__main__":
    unittest.main()
