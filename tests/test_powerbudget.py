import contextlib
import copy
import io
import json
import tempfile
import unittest
from pathlib import Path

from scripts import powerbudget, projectctl

RECORD = json.loads(powerbudget.EXAMPLE.read_text(encoding="utf-8"))


class PowerBudgetTests(unittest.TestCase):
    def problems(self, change):
        data = copy.deepcopy(RECORD)
        change(data)
        return " | ".join(powerbudget.validate(data)) or " | ".join(f"{w}: {t}" for w, t, _ in powerbudget.budget(data)[1])

    def test_example_adds_up_from_the_loads_to_the_input(self):
        self.assertEqual(powerbudget.validate(RECORD), [])
        rows, problems = powerbudget.budget(RECORD)
        by_name = {row[0]: row for row in rows}
        self.assertEqual(problems, [])
        self.assertAlmostEqual(by_name["+3V3"][2], 0.18)
        self.assertAlmostEqual(by_name["+3V3"][7], 1.7 * 0.18 + 5 * 0.00006, places=4)
        self.assertAlmostEqual(by_name["+3V3"][8], 40 + 60 * by_name["+3V3"][7], places=3)
        self.assertAlmostEqual(by_name["VIN"][2], 5 * (0.06 + 0.18006) / (0.88 * 12), places=4)
        self.assertIn("| +5V | 5 | 0.240 |", powerbudget.table(rows))

    def test_faults_are_named(self):
        self.assertIn("uses 85 % of 0.8 A", self.problems(lambda d: d["loads"][0].update(a=0.62, peak_a=0.62)))
        self.assertIn("peak load 1.150 A is above the 0.8 A limit of U2", self.problems(lambda d: d["loads"][0].update(peak_a=1.0)))
        self.assertIn("junction at 40 °C ambient", self.problems(lambda d: d["rails"][1].update(theta_ja=250)))
        self.assertIn("plus the 0.3 V dropout", self.problems(lambda d: d["rails"][0].update(v=3.5)))
        self.assertIn("peak input", self.problems(lambda d: d["input"].update(max_a=0.2)))
        self.assertIn('needs "eff"', self.problems(lambda d: d["rails"][0].pop("eff")))
        self.assertIn('"from" must name', self.problems(lambda d: d["rails"][1].update({"from": "+9V"})))
        self.assertIn("a known rail", self.problems(lambda d: d["loads"][0].update(rail="+1V8")))

    def test_command(self):
        tmp = Path(tempfile.mkdtemp())
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            self.assertEqual(projectctl.main(["power-budget", str(powerbudget.EXAMPLE), "--report", str(tmp / "p.md")]), 0)
            bad = copy.deepcopy(RECORD)
            bad["loads"][0]["peak_a"] = 3
            (tmp / "bad.json").write_text(json.dumps(bad), encoding="utf-8")
            self.assertEqual(projectctl.main(["power-budget", str(tmp / "bad.json")]), 1)
        self.assertIn("POWER OK", out.getvalue())
        self.assertIn("| +3V3_RF |", (tmp / "p.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
