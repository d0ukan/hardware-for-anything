import contextlib
import csv
import io
import tempfile
import unittest
from pathlib import Path

from scripts import projectctl
from tests.test_autoroute import state

import json


def kicad(suffix=True):
    def node(ref, pin, name, kind):
        return f'(node (ref "{ref}") (pin "{pin}") (pinfunction "{name}{"_" + pin if suffix else ""}") (pintype "{kind}"))'
    nets = [
        ("+3V3", node("U1", "1", "VDD", "power_in")),
        ("/MCU/I2C_SDA", node("U1", "2", "GPIO21/SDA", "bidirectional") + node("U2", "5", "SDA", "bidirectional")),
        ("/MCU/~{RESET}", node("U1", "3", "PA5", "input")),
        ("/RADIO/IRQ", node("U1", "4", "P1.04/AIN0", "bidirectional")),
        ("/IMU/IRQ", node("U1", "5", "IO7", "bidirectional")),
        ("Net-(U1-IO9)", node("U1", "6", "IO9", "bidirectional")),
        ("unconnected-(U1-IO10-Pad10)", node("U1", "10", "IO10", "bidirectional")),
        ("USB_D-", node("U1", "7", "DM", "bidirectional")),
    ]
    return '(export (version "E") (nets ' + " ".join(f'(net (code "1") (name "{n}") {p})' for n, p in nets) + "))"


class PinMapTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.state = self.tmp / "workflow-state.json"
        self.state.write_text(json.dumps(state()), encoding="utf-8")

    def cli(self, text, *args, name="board.net", encoding="utf-8"):
        path = self.tmp / name
        path.write_text(text, encoding=encoding)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = projectctl.main(["pinmap", str(path), *args, "--out", str(self.tmp / "out"), "--state", str(self.state)])
        return code, out.getvalue(), err.getvalue()

    def table(self):
        with (self.tmp / "out" / "DR00099-R01_PinMap.csv").open(encoding="utf-8", newline="") as handle:
            return {row["Pin"]: row for row in csv.DictReader(handle)}

    def header(self):
        return (self.tmp / "out" / "DR00099-R01_pins.h").read_text(encoding="utf-8")

    def test_kicad_netlist(self):
        for suffix in (True, False):
            with self.subTest(suffix=suffix):
                code, out, err = self.cli(kicad(suffix), "--ref", "U1", "--force")
                self.assertEqual(code, 0, err)
                rows, text = self.table(), self.header()
                self.assertEqual(rows["2"]["Pin name"], "GPIO21/SDA")
                self.assertEqual(rows["1"]["Macro"], "")  # supply pin
                self.assertEqual(rows["10"]["Net"], "")  # not connected
                self.assertEqual(list(rows), ["1", "2", "3", "4", "5", "6", "7", "10"])
                self.assertIn("#define PIN_I2C_SDA 21 ", text)
                self.assertIn("#define PIN_RESET_N PA5 ", text)
                self.assertIn("#define PIN_RADIO_IRQ_PORT 1 ", text)  # same name on two sheets: full path
                self.assertIn("#define PIN_RADIO_IRQ_PIN 4", text)
                self.assertIn("#define PIN_IMU_IRQ 7 ", text)
                self.assertIn("/* PIN_USB_D_N: no GPIO number", text)
                self.assertIn("U1.6", out)  # net without a name is reported

    def test_protel_netlist(self):
        text = "[\nU1\nQFN\nMCU\n]\n(\nSDA\nU1-2\nU2-5\n)\n(\nGND\nU1-1\n)\n"
        code, _, err = self.cli(text, "--ref", "U1")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.table()["2"]["Macro"], "PIN_SDA")
        self.assertEqual(self.table()["1"]["Macro"], "")

    def test_csv_netlist_semicolon_utf16(self):
        text = "Designator;Pin Number;Pin Name;Net Name\nU1;2;IO21;SDA\nU1;3;IO22;SCL\n"
        code, _, err = self.cli(text, "--ref", "U1", name="pins.csv", encoding="utf-16")
        self.assertEqual(code, 0, err)
        self.assertIn("#define PIN_SCL 22 ", self.header())

    def test_one_net_on_two_pins_gives_unique_macros(self):
        text = "Ref,Pin,Pin name,Net\nU1,2,IO1,LED\nU1,3,IO2,LED\n"
        self.assertEqual(self.cli(text, "--ref", "U1", name="p.csv")[0], 0)
        self.assertIn("#define PIN_LED_2 1 ", self.header())
        self.assertIn("#define PIN_LED_3 2 ", self.header())

    def test_clear_errors(self):
        code, _, err = self.cli(kicad(), "--ref", "U9")
        self.assertEqual(code, 2)
        self.assertIn("U1 (8 pins)", err)
        self.assertIn("missing ')'", self.cli(kicad()[:-5], "--ref", "U1")[2])
        self.assertIn("Unknown netlist columns", self.cli("a,b\n1,2\n", "--ref", "U1", name="x.csv")[2])
        self.assertEqual(self.cli(kicad(), "--ref", "U1")[0], 0)
        self.assertIn("--force", self.cli(kicad(), "--ref", "U1")[2])


if __name__ == "__main__":
    unittest.main()
