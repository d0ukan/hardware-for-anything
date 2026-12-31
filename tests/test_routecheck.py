import tempfile
import unittest
from pathlib import Path

from scripts import routecheck


def pad(ref, x, y, net):
    return (f'(footprint "lib:{ref}" (layer "F.Cu") (at {x} {y}) (property "Reference" "{ref}") '
            f'(pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu") (net "{net}")))')


def track(net, *points):
    return " ".join(f'(segment (start {a[0]} {a[1]}) (end {b[0]} {b[1]}) (width 0.2) (layer "F.Cu") (net "{net}"))'
                    for a, b in zip(points, points[1:]))


class RouteCheckTests(unittest.TestCase):
    def check(self, *items):
        path = Path(tempfile.mkdtemp()) / "b.kicad_pcb"
        path.write_text("(kicad_pcb (version 20241229) " + " ".join(items) + ")", encoding="utf-8")
        return routecheck.check(path)

    def test_direct_detour_and_staircase(self):
        ends = [pad("R1", 0, 0, "SIG"), pad("R2", 20, 0, "SIG")]
        self.assertEqual(self.check(*ends, track("SIG", (0, 0), (20, 0)))[1], [])
        problems = self.check(*ends, track("SIG", (0, 0), (0, 15), (20, 15), (20, 0)))[1]
        self.assertIn("50.0 mm routed for 20.0 mm", problems[0][1])
        steps = [(i, i // 2 * 0.5) for i in range(21)]
        self.assertIn("staircase", self.check(*ends, track("SIG", *steps, (20, 0)))[1][0][1])
        jog = self.check(*ends, track("SIG", (0, 0), (10, 0), (10.4, 0.4), (20, 0.4), (20, 0)))[1]
        self.assertIn("1 short jog", jog[0][1])
        self.assertEqual(self.check(pad("R1", 0, 0, "CHASSIS_GND"), pad("R2", 20, 0, "CHASSIS_GND"),
                                    track("CHASSIS_GND", (0, 0), (0, 15), (20, 15), (20, 0)))[1], [])

    def test_pour_outline(self):
        def zone(points):
            return ('(zone (net "+5V") (layer "F.Cu") (polygon (pts ' + " ".join(f"(xy {x} {y})" for x, y in points) + ")))")
        self.assertEqual(self.check(zone([(0, 0), (10, 0), (10, 5), (0, 5)]))[1], [])
        problems = self.check(zone([(0, 0), (10, 1.3), (11, 5), (0, 5)]))[1]
        self.assertIn("2 edges off the 45° grid", problems[0][1])


if __name__ == "__main__":
    unittest.main()
