import contextlib
import copy
import io
import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from scripts import controldiagram, projectctl
from scripts.credit import CREDIT
from tests.test_autoroute import state

REPO = Path(__file__).resolve().parents[1]
EXAMPLE = REPO / "Hardware-Library" / "sheet-templates" / "control-diagram.example.json"


class ControlDiagramTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(EXAMPLE.read_text(encoding="utf-8"))

    def test_example_fits_a4_in_all_three_kinds(self):
        self.assertEqual(controldiagram.validate(self.data), [])
        for make in (controldiagram.layout_loops, controldiagram.layout_flow, controldiagram.layout_rf):
            page, drawing = make(self.data)
            self.assertEqual(page, "A4", make.__name__)
            for name, points in drawing.wires:
                for (ax, ay), (bx, by) in zip(points, points[1:]):
                    self.assertTrue(abs(ax - bx) < 0.01 or abs(ay - by) < 0.01 or name == "", f"{name} is not straight")

    def test_loop_without_actuator_and_single_rf_row(self):
        data = copy.deepcopy(self.data)
        del data["rf"]["tx"], data["rf"]["switch"]
        self.assertEqual(controldiagram.validate(data), [])
        _, drawing = controldiagram.layout_rf(data)
        self.assertIn("rf lo", drawing.boxes)
        self.assertNotIn("loop1 actuator", controldiagram.layout_loops(data)[1].boxes)
        data["rf"] = {"antenna": {"name": "Antenna"}, "tx": self.data["rf"]["tx"]}
        self.assertEqual(controldiagram.layout_rf(data)[0], "A4")

    def test_bad_input_is_refused_with_a_hint(self):
        def problems(change):
            data = copy.deepcopy(self.data)
            change(data)
            return "\n".join(controldiagram.validate(data))
        self.assertIn("loose arrow", problems(lambda d: d["flow"]["steps"][1]["no"].update(to="nowhere")))
        self.assertIn("exactly one side branch", problems(lambda d: d["flow"]["steps"][1].update(yes={"text": "x"})))
        self.assertIn("longer than", problems(lambda d: d["flow"]["steps"][0].update(text="x" * 40)))
        self.assertIn('"sensor" needs', problems(lambda d: d["loops"][0].pop("sensor")))
        self.assertIn("share the antenna", problems(lambda d: d["rf"].pop("switch")))
        self.assertIn("type must be one of", problems(lambda d: d["rf"]["rx"][0].update(type="magic")))
        self.assertIn('needs a stage of type "mixer"', problems(
            lambda d: d["rf"].update(rx=[d["rf"]["rx"][0]], tx=[d["rf"]["tx"][-1]])))
        self.assertIn('"loops"', "\n".join(controldiagram.validate({})))

    def test_command_writes_only_the_kinds_that_are_given(self):
        tmp = Path(tempfile.mkdtemp())
        (tmp / "s.json").write_text(json.dumps(state()), encoding="utf-8")
        source = tmp / "control.json"
        source.write_text(json.dumps({"flow": self.data["flow"]}), encoding="utf-8")

        def run(path, *extra):
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                code = projectctl.main(["control-diagram", str(path), "--out", str(tmp), "--kicad", str(tmp),
                                        "--state", str(tmp / "s.json"), *extra])
            return code, out.getvalue()
        code, out = run(source)
        self.assertEqual(code, 0, out)
        svg = (tmp / "DR00099-R01_FLOW.svg").read_text(encoding="utf-8")
        ET.fromstring(svg)
        self.assertIn(CREDIT, svg)
        self.assertTrue((tmp / "control-flow.kicad_sch").is_file())
        self.assertFalse((tmp / "DR00099-R01_CONTROL.svg").exists())
        self.assertFalse((tmp / "DR00099-R01_RF.svg").exists())
        self.assertIn("--force", run(source)[1])
        self.assertEqual(run(EXAMPLE, "--force")[0], 0)
        for name in ("CONTROL", "RF"):
            self.assertTrue((tmp / f"DR00099-R01_{name}.svg").is_file())


if __name__ == "__main__":
    unittest.main()
