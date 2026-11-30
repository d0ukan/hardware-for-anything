import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts import bom_export, projectctl

try:
    import openpyxl
except ImportError:  # optional; CSV path is always tested
    openpyxl = None

HEADER = ("Designator,Qty,Comment,Description,Footprint,MPN,Manufacturer,Alternate MPN,Alternate Manufacturer,"
          "LCSC Part #,Supplier,Supplier PN,Lifecycle,Stock,Checked,DNP,Notes\n")
SOURCE = HEADER + (
    "C10,1,100nF,CAP_CER_100nF_50V_X7R_10%_0402,0402,CL05B104KB5NNNC,Samsung,GRM155R71H104KE14D,Murata,,LCSC,C1525,"
    "Active,1000,2026-11-30,,\n"
    "C2,1,100nF,CAP_CER_100nF_50V_X7R_10%_0402,0402,CL05B104KB5NNNC,Samsung,GRM155R71H104KE14D,Murata,,LCSC,C1525,"
    "Active,1000,2026-11-30,,\n"
    "R1,1,10k,RES_TF_10k_1%_0.063W_0402,0402,RC0402FR-0710KL,Yageo,,,,,,Active,500,2026-11-30,,no alternate\n"
    "C1,1,10uF,CAP_CER_10uF_10V_X5R_10%_0805,0805,CL21A106KPFNNNE,Samsung,GRM21BR61A106KE19L,Murata,,,,Active,"
    "50,2026-11-30,Yes,option\n"
)


def state():
    return {"schema_version": 2, "project_name": "Test board", "project_code": "DR00099",
            "requirements_revision": "REQ-1", "pcb_requirements_revision": "PCB-1", "design_revision": "R01",
            "input_approval": {"status": "PENDING", "revision": None, "evidence": None},
            "pcb_input_approval": {"status": "PENDING", "revision": None, "evidence": None},
            "reviews": {k: {"status": "PENDING", "revision": None, "evidence": None}
                        for k in ("schematic", "pcb", "manufacturing")},
            "export_approval": {"status": "PENDING", "revision": None, "evidence": None},
            "blocking_issues": []}


class ExportBomTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.src = self.tmp / "source_bom.csv"
        self.src.write_text(SOURCE, encoding="utf-8")
        self.state = self.tmp / "workflow-state.json"
        self.state.write_text(json.dumps(state()), encoding="utf-8")
        self.out = self.tmp / "out"

    def run_cli(self, *extra):
        err, out = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = projectctl.main(["export-bom", str(self.src), "--state", str(self.state), "--out", str(self.out),
                                    "--no-pdf", "--info", "Designed=Dogu", "--info", "Build qty=5", *extra])
        return code, out.getvalue(), err.getvalue()

    def test_grouped_sorted_csv(self):
        code, _, err = self.run_cli()
        self.assertEqual(code, 0, err)
        _, rows = projectctl._read_csv(self.out / "DR00099-R01_BOM.csv")
        refs = [r["Designator"] for _, r in rows]
        self.assertEqual(refs, ["C2, C10", "R1", "C1"])  # natural order, DNP last
        self.assertEqual(rows[0][1]["Qty"], "2")
        self.assertEqual(projectctl.bom_problems(self.out / "DR00099-R01_BOM.csv")[0], [])

    def test_supplier_csv_only_fitted_with_na(self):
        self.run_cli()
        header, rows = projectctl._read_csv(self.out / "DR00099-R01_BOM_Supplier.csv")
        self.assertEqual(header, ["Designator", "Manufacturer", "MPN", "Qty", "Alternate Manufacturer",
                                  "Alternate MPN"])
        self.assertEqual([r["Designator"] for _, r in rows], ["C2, C10", "R1"])
        self.assertEqual(rows[1][1]["Alternate MPN"], "N/A")

    def test_refuses_overwrite_without_force(self):
        self.assertEqual(self.run_cli()[0], 0)
        code, _, err = self.run_cli()
        self.assertEqual(code, 2)
        self.assertIn("--force", err)
        self.assertEqual(self.run_cli("--force")[0], 0)

    def test_bad_source_bom_is_blocked(self):
        self.src.write_text(HEADER.replace("MPN,", "PartNo,", 1) + "R1,1\n", encoding="utf-8")
        code, _, err = self.run_cli()
        self.assertEqual(code, 1)
        self.assertFalse(self.out.exists())

    def test_without_openpyxl_writes_csv_and_explains(self):
        with mock.patch.dict(sys.modules, {"openpyxl": None}):
            code, out, err = self.run_cli()
        self.assertEqual(code, 0, err)
        self.assertIn("pip install openpyxl", out)
        self.assertTrue((self.out / "DR00099-R01_BOM.csv").exists())
        self.assertFalse((self.out / "DR00099-R01_BOM.xlsx").exists())

    def test_natural_key(self):
        self.assertEqual(sorted(["C10", "C2", "R1", "C1"], key=bom_export.natural_key), ["C1", "C2", "C10", "R1"])

    @unittest.skipUnless(openpyxl, "openpyxl not installed")
    def test_xlsx_filled_from_template(self):
        code, _, err = self.run_cli()
        self.assertEqual(code, 0, err)
        ws = openpyxl.load_workbook(self.out / "DR00099-R01_BOM.xlsx").active
        values = {ws.cell(r, c).value for r in range(2, 8) for c in range(1, ws.max_column + 1)}
        self.assertTrue({"Test board", "DR00099", "R01", "Dogu", 5} <= values)
        self.assertEqual(ws["B10"].value, "C2, C10")
        self.assertEqual(ws["H11"].value, "N/A")  # R1 has no alternate
        self.assertEqual(ws["P12"].value, "DNP")
        total = [c.value for c in ws[13]]
        self.assertEqual(total[0], "Total")
        self.assertIn("E10:E12", total[4])
        self.assertFalse(any(isinstance(v, str) and v.startswith("<") for v in values))


if __name__ == "__main__":
    unittest.main()
