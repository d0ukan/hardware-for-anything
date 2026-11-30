import contextlib
import io
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from scripts import projectctl, release_export

try:
    import openpyxl
except ImportError:  # optional; CSV path is always tested
    openpyxl = None

BOM = ("Designator,Qty,Comment,Description,Footprint,MPN,Manufacturer,Alternate MPN,DNP,Notes\n"
       "R1 R2,2,10k,RES_TF_10k_1%_0402,0402,RC0402FR-0710KL,Yageo,,,no alternate\n"
       "U1,1,LDO,IC_LDO_3V3_SOT-23-5,SOT-23-5,AP2112K-3.3,Diodes,,,no alternate\n"
       "C9,1,10uF,CAP_CER_10uF_0805,0805,GRM21,Murata,,Yes,option\n")

# The same four parts as exported by different EDA tools.
FORMATS = {
    "kicad.pos": ("### Footprint positions\n## Unit = mm, Angle = deg.\n"
                  "# Ref     Val       Package        PosX       PosY       Rot  Side\n"
                  "C9        10uF      C_0805      12.0000    -4.0000    0.0000  top\n"
                  "R1        10k       R_0402      10.0000    -5.0000   90.0000  top\n"
                  "R2        10k       R_0402      10.0000    -7.0000  270.0000  bottom\n"
                  "U1        LDO       SOT-23-5    20.0000    -5.5000  180.0000  top\n## End\n"),
    "kicad.csv": ("Ref,Val,Package,PosX,PosY,Rot,Side\n\"C9\",\"10uF\",\"C_0805\",12,-4,0,top\n"
                  "\"R1\",\"10k\",\"R_0402\",10,-5,90,top\n\"R2\",\"10k\",\"R_0402\",10,-7,-90,bottom\n"
                  "\"U1\",\"LDO\",\"SOT-23-5\",20,-5.5,180,top\n"),
    "altium.csv": ("Altium Designer Pick and Place Locations\nDR00099.PcbDoc\n\n"
                   "========================================================\n\nUnits used in the file: mm\n\n"
                   "\"Designator\",\"Comment\",\"Layer\",\"Footprint\",\"Center-X(mm)\",\"Center-Y(mm)\","
                   "\"Rotation\",\"Description\"\n"
                   "\"C9\",\"10uF\",\"TopLayer\",\"0805\",\"12.00\",\"-4.00\",\"0\",\"\"\n"
                   "\"R1\",\"10k\",\"TopLayer\",\"0402\",\"10.00\",\"-5.00\",\"90\",\"\"\n"
                   "\"R2\",\"10k\",\"BottomLayer\",\"0402\",\"10.00\",\"-7.00\",\"270\",\"\"\n"
                   "\"U1\",\"LDO\",\"TopLayer\",\"SOT-23-5\",\"20.00\",\"-5.50\",\"180\",\"\"\n"),
    "easyeda.tsv": ("Designator\tFootprint\tMid X\tMid Y\tRef X\tRef Y\tPad X\tPad Y\tLayer\tRotation\tComment\n"
                    "C9\tC0805\t12mm\t-4mm\t0\t0\t0\t0\tT\t0\t10uF\n"
                    "R1\tR0402\t10mm\t-5mm\t0\t0\t0\t0\tT\t90\t10k\n"
                    "R2\tR0402\t10mm\t-7mm\t0\t0\t0\t0\tB\t270\t10k\n"
                    "U1\tSOT-23-5\t20mm\t-5.5mm\t0\t0\t0\t0\tT\t180\tLDO\n"),
    "orcad_mil.txt": ("REFDES  SYM_X(mil)  SYM_Y(mil)  ROTATION  SIDE\n"
                      "C9 472.441 -157.480 0 TOP\nR1 393.701 -196.850 90 TOP\n"
                      "R2 393.701 -275.591 270 BOTTOM\nU1 787.402 -216.535 180 TOP\n"),
}


def state():
    s = {"schema_version": 2, "project_name": "Test board", "project_code": "DR00099",
         "requirements_revision": "REQ-1", "pcb_requirements_revision": "PCB-1", "design_revision": "R01",
         "input_approval": {"status": "PENDING", "revision": None, "evidence": None},
         "pcb_input_approval": {"status": "PENDING", "revision": None, "evidence": None},
         "reviews": {k: {"status": "PENDING", "revision": None, "evidence": None}
                     for k in ("schematic", "pcb", "manufacturing")},
         "export_approval": {"status": "PENDING", "revision": None, "evidence": None},
         "blocking_issues": []}
    return s


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "project").mkdir()
        self.state = self.tmp / "project" / "workflow-state.json"
        self.state.write_text(json.dumps(state()), encoding="utf-8")
        self.bom = self.tmp / "bom.csv"
        self.bom.write_text(BOM, encoding="utf-8")
        self.out = self.tmp / "out"

    def cli(self, *args):
        err, out = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = projectctl.main([*args, "--state", str(self.state)])
        return code, out.getvalue(), err.getvalue()


class ExportPnpTests(Base):
    def test_every_eda_format_gives_the_same_rows(self):
        for name, text in FORMATS.items():
            with self.subTest(name):
                src = self.tmp / name
                src.write_bytes(text.encode("utf-16" if name.startswith("easyeda") else "utf-8"))
                out = self.out / name
                code, _, err = self.cli("export-pnp", str(src), "--bom", str(self.bom), "--out", str(out),
                                        "--no-pdf")
                self.assertEqual(code, 0, err)
                _, rows = projectctl._read_csv(out / "DR00099-R01_PnP.csv")
                got = [(r["Designator"], r["Layer"], r["Rotation"], round(float(r["Mid X"]), 2)) for _, r in rows]
                self.assertEqual(got, [("R1", "Top", "90", 10.0), ("U1", "Top", "180", 20.0),
                                       ("R2", "Bottom", "270", 10.0)])  # DNP C9 removed, Top first
                self.assertEqual(rows[1][1]["Description"], "IC_LDO_3V3_SOT-23-5")  # from the BOM
                txt = (out / "DR00099-R01_PnP.txt").read_text(encoding="utf-8")
                self.assertIn("R1\t", txt)

    def test_mount_file_without_header_needs_layer(self):
        src = self.tmp / "board.mnt"
        src.write_text("R1 10.00 -5.00 90 10k R0402\nR2 10.00 -7.00 270 10k R0402\nU1 20 -5.5 180 LDO SOT23\n",
                       encoding="utf-8")
        code, _, err = self.cli("export-pnp", str(src), "--out", str(self.out), "--no-pdf")
        self.assertEqual(code, 1)
        self.assertIn("--layer", err)
        code, out, err = self.cli("export-pnp", str(src), "--bom", str(self.bom), "--layer", "Top", "--out",
                                  str(self.out), "--no-pdf", "--force")
        self.assertEqual(code, 0, err)

    def test_missing_part_is_blocked(self):
        src = self.tmp / "kicad.csv"
        src.write_text(FORMATS["kicad.csv"].replace('"U1","LDO","SOT-23-5",20,-5.5,180,top\n', ""), encoding="utf-8")
        code, _, err = self.cli("export-pnp", str(src), "--bom", str(self.bom), "--out", str(self.out), "--no-pdf")
        self.assertEqual(code, 1)
        self.assertIn("fitted part U1 missing from PnP", err)

    def test_refuses_overwrite_and_runs_without_openpyxl(self):
        src = self.tmp / "kicad.csv"
        src.write_text(FORMATS["kicad.csv"], encoding="utf-8")
        args = ("export-pnp", str(src), "--bom", str(self.bom), "--out", str(self.out), "--no-pdf")
        with mock.patch.dict(sys.modules, {"openpyxl": None}):
            code, out, err = self.cli(*args)
        self.assertEqual(code, 0, err)
        self.assertIn("pip install openpyxl", out)
        self.assertEqual(self.cli(*args)[0], 2)

    @unittest.skipUnless(openpyxl, "openpyxl not installed")
    def test_xlsx_from_template(self):
        src = self.tmp / "kicad.csv"
        src.write_text(FORMATS["kicad.csv"], encoding="utf-8")
        code, _, err = self.cli("export-pnp", str(src), "--bom", str(self.bom), "--out", str(self.out), "--no-pdf",
                                "--info", "Designed=Dogu")
        self.assertEqual(code, 0, err)
        ws = openpyxl.load_workbook(self.out / "DR00099-R01_PnP.xlsx").active
        self.assertEqual([ws.cell(r, 2).value for r in (10, 11, 12)], ["R1", "U1", "R2"])
        self.assertEqual(ws.cell(10, 5).value, 10)
        self.assertEqual(ws.max_row, 12)  # unused template rows removed


class CollectTests(Base):
    def gerbers(self, names):
        folder = self.tmp / "gerb"
        folder.mkdir(exist_ok=True)
        for n in names:
            (folder / n).write_text("G04*", encoding="utf-8")
        return folder

    def test_collects_any_eda_names(self):
        folder = self.gerbers(["board.GTL", "board.GBL", "board.GKO", "board.DRL", "board.GTO"])
        step = self.tmp / "Board.STP"
        step.write_text("ISO-10303-21;", encoding="utf-8")
        sch = self.tmp / "schematic.pdf"
        sch.write_bytes(b"%PDF-1.4")
        iso = self.tmp / "iso.png"
        iso.write_bytes(b"png")
        code, out, err = self.cli("collect-outputs", "--gerber", str(folder), "--step", str(step), "--sch", str(sch),
                                  "--render", str(iso), "--out", str(self.out))
        self.assertEqual(code, 0, err)
        self.assertNotIn("incomplete", out)
        with zipfile.ZipFile(self.out / "DR00099-R01_Gerber.zip") as zf:
            self.assertEqual(len(zf.namelist()), 5)
        self.assertTrue((self.out / "DR00099-R01.step").exists())
        self.assertTrue((self.out / "DR00099-R01_SCH.pdf").exists())
        self.assertTrue((self.tmp / "Review" / "R01" / "DR00099-R01_PCB-3D-iso.png").exists())
        self.assertEqual(self.cli("collect-outputs", "--sch", str(sch), "--out", str(self.out))[0], 2)

    def test_warns_on_incomplete_gerber_set(self):
        folder = self.gerbers(["board-F_Cu.gbr", "board-Edge_Cuts.gbr"])
        code, out, _ = self.cli("collect-outputs", "--gerber", str(folder), "--out", str(self.out))
        self.assertEqual(code, 0)
        self.assertIn("copper bottom, drill", out)

    def test_wrong_file_type_and_nothing_given(self):
        bad = self.tmp / "sch.png"
        bad.write_bytes(b"x")
        self.assertEqual(self.cli("collect-outputs", "--sch", str(bad), "--out", str(self.out))[0], 2)
        self.assertEqual(self.cli("collect-outputs", "--out", str(self.out))[0], 2)

    def test_kicad_cli_missing_is_explained(self):
        with mock.patch.object(release_export, "find_kicad_cli", return_value=None):
            code, _, err = self.cli("collect-outputs", "--kicad-pcb", "board.kicad_pcb", "--out", str(self.out))
        self.assertEqual(code, 2)
        self.assertIn("export by hand", err)


if __name__ == "__main__":
    unittest.main()
