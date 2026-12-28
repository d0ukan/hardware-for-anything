import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from scripts import gerberview, pinmap, projectctl

HEAD = "%FSLAX46Y46*%\n%MOMM*%\n%ADD10C,0.200000*%\n%ADD11R,1.000000X2.000000*%\n"
EDGE = HEAD + "D10*\nX0Y0D02*\nX20000000Y0D01*\nX20000000Y10000000D01*\nX0Y10000000D01*\nX0Y0D01*\nM02*\n"
COPPER = HEAD + ("D10*\nX2000000Y2000000D02*\nX8000000Y2000000D01*\nD11*\nX5000000Y5000000D03*\n"
                 "G36*\nX10000000Y1000000D02*\nG01*\nX12000000Y1000000D01*\nX12000000Y3000000D01*\nX10000000Y1000000D01*\nG37*\n"
                 "D10*\nG75*\nX15000000Y5000000D02*\nG03*\nX17000000Y5000000I1000000J0D01*\nM02*\n")
DRILL = "M48\nMETRIC\nT1C0.300\n%\nT1\nX5.0Y5.0\nX25.0Y5.0\nM30\n"
STATE = str(Path(projectctl.__file__).parents[1] / "examples" / "DR00001-usb-c-led" / "workflow-state.json")


class GerberViewTests(unittest.TestCase):
    def folder(self, **files):
        tmp = Path(tempfile.mkdtemp())
        for name, text in files.items():
            (tmp / name.replace("_", ".", 1)).write_text(text, encoding="utf-8")
        return tmp

    def test_shapes_arcs_and_regions_are_read(self):
        shapes = gerberview.read_gerber(COPPER)
        self.assertEqual(shapes[0], ("line", 2.0, 2.0, 8.0, 2.0, 0.2))
        self.assertEqual(shapes[1], ("dot", 5.0, 5.0, 1.0, 2.0, False))
        self.assertEqual(shapes[2][0], "poly")
        self.assertEqual(len(shapes[2][1]), 4)
        arc = [s for s in shapes if s[0] == "line"][1:]
        self.assertGreater(len(arc), 10)
        self.assertAlmostEqual(min(s[2] for s in arc), 4.0, places=1)  # counter-clockwise half circle through y = 4
        self.assertEqual(gerberview.read_drill(DRILL)[0], ("dot", 5.0, 5.0, 0.3, 0.3, True))
        self.assertEqual(gerberview.role_of(Path("x.gbr"), "%TF.FileFunction,Copper,L2,Bot*%"), "copper-bottom")
        self.assertEqual(gerberview.role_of(Path("board-F_Mask.gbr"), ""), "mask-top")

    def test_missing_layers_and_shapes_outside_the_outline(self):
        layers, files, problems, notes = gerberview.load(self.folder(b_gtl=COPPER, b_gm1=EDGE, b_drl=DRILL, b_txt="hello"))
        text = " | ".join(f"{where}: {what}" for where, what, _ in problems)
        self.assertIn("copper-bottom: no file", text)
        self.assertIn("b.drl: reaches outside the board outline", text)
        self.assertNotIn("b.gtl: reaches", text)
        self.assertIn("Board 20.20 × 10.20 mm, 2 holes.", notes)
        self.assertIn("<svg", gerberview.to_svg(layers, "bottom"))

    def test_command_and_connector_table(self):
        good = DRILL.replace("X25.0", "X15.0")
        folder = self.folder(b_gtl=COPPER, b_gbl=COPPER, b_gts=COPPER, b_gbs=COPPER, b_gm1=EDGE, b_drl=good)
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            self.assertEqual(projectctl.main(["gerber-preview", str(folder), "--out", str(folder / "o"), "--state", STATE]), 0)
            self.assertEqual(projectctl.main(["gerber-preview", str(folder), "--out", str(folder / "o"), "--state", STATE]), 2)
            (folder / "n.csv").write_text("Ref,Pin,Pin name,Net\nJ2,2,,GND\nJ2,1,VBUS,+5V\nJ10,1,,unconnected-(J10-Pad1)\nU1,1,,+5V\n", encoding="utf-8")
            self.assertEqual(projectctl.main(["pinmap", str(folder / "n.csv"), "--connectors", "--out", str(folder / "o"), "--state", STATE]), 0)
            (folder / "b.PcbDoc").write_text("not a board", encoding="utf-8")
            self.assertEqual(projectctl.main(["check-place", str(folder / "b.PcbDoc"), "--state", STATE]), 2)
        self.assertIn("GERBER OK", out.getvalue())
        self.assertTrue((folder / "o" / "DR00001-R01_GERBER-top.svg").is_file())
        text, count = pinmap.connectors(pinmap.read_netlist(folder / "n.csv"))
        self.assertEqual(count, 2)
        self.assertLess(text.index("## J2"), text.index("## J10"))
        self.assertIn("| 1 | VBUS | +5V |\n| 2 |  | GND |", text)
        self.assertIn("| 1 |  | — |", text)


if __name__ == "__main__":
    unittest.main()
