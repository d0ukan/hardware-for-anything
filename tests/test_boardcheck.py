import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from scripts import boardcheck, projectctl

NETLIST = "Ref,Pin,Pin name,Net\nU1,1,VIN,VIN\nU1,2,GND,GND\nU1,3,OUT,+5V\nC1,1,,+5V\nC1,2,,GND\nJ1,1,,VIN\nJ1,2,,GND\n"


def footprint(ref, *pads):
    body = " ".join(f'(pad "{n}" smd rect (at {i} 0) (size 1 1) (layers "F.Cu") (net "{net}"))' for i, (n, net) in enumerate(pads))
    return f'(footprint "lib:{ref}" (layer "F.Cu") (at 0 0) (property "Reference" "{ref}" (at 0 0 0)) {body})'


def track(net, width, length=20.0, layer="F.Cu", y=0):
    return f'(segment (start 0 {y}) (end {length} {y}) (width {width}) (layer "{layer}") (net "{net}"))'


PARTS = (footprint("U1", ("1", "VIN"), ("2", "GND"), ("3", "+5V")), footprint("C1", ("1", "+5V"), ("2", "GND")),
         footprint("J1", ("1", "VIN"), ("2", "GND")))


class BoardCheckTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "sch.csv").write_text(NETLIST, encoding="utf-8")

    def board(self, *items):
        path = self.tmp / "b.kicad_pcb"
        path.write_text(f"(kicad_pcb (version 20240108) {' '.join(items)})", encoding="utf-8")
        return path

    def run_cmd(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = projectctl.main(list(args))
        return code, out.getvalue()

    def test_ipc_2221_values(self):
        self.assertAlmostEqual(boardcheck.capacity(0.254, 0.035, 10, False), 0.9, delta=0.1)
        self.assertAlmostEqual(boardcheck.capacity(0.254, 0.035, 10, True), 0.45, delta=0.05)
        self.assertAlmostEqual(boardcheck.capacity(boardcheck.width_for(3, 0.035, 20, False), 0.035, 20, False), 3)

    def test_pour_is_judged_by_its_narrowest_place(self):
        def pour(neck):
            lo, hi = 5 - neck / 2, 5 + neck / 2
            pts = " ".join(f"(xy {x} {y})" for x, y in ((0, 0), (10, 0), (10, lo), (20, lo), (20, 0), (30, 0), (30, 10),
                                                         (20, 10), (20, hi), (10, hi), (10, 10), (0, 10)))
            pads = " ".join(f'(footprint "lib:J" (layer "F.Cu") (at {x} 5) (property "Reference" "{ref}" (at 0 0 0)) '
                            f'(pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu") (net "+5V")))' for ref, x in (("J1", 5), ("J2", 25)))
            return self.board(pads, f'(zone (net "+5V") (layer "F.Cu") (filled_polygon (layer "F.Cu") (pts {pts})))')
        rows, problems, _ = boardcheck.check_current(pour(1.0), {"+5V": 3.0})
        self.assertEqual(rows[0][2], "F.Cu pour")
        self.assertAlmostEqual(rows[0][3], 1.0, delta=0.25)
        self.assertIn("1 of 2 pads and vias reach it through less than", problems[0][1])
        self.assertEqual(boardcheck.check_current(pour(4.0), {"+5V": 3.0})[1], [])

    def test_decoupling_distance_and_test_points(self):
        def part(ref, x, *pads, kind="smd", lib="lib"):
            body = " ".join(f'(pad "{n}" {kind} rect (at 0 {i}) (size 1 1) (layers "F.Cu") (net "{net}"))' for i, (n, net) in enumerate(pads))
            return f'(footprint "{lib}:{ref}" (layer "F.Cu") (at {x} 0) (property "Reference" "{ref}" (at 0 0 0)) {body} (model "{ref}.step"))'
        ic = part("U1", 0, ("1", "+3V3"), ("2", "GND"), ("3", "VDDA"), ("4", "SIG"))
        rows, problems, notes = boardcheck.check_place(self.board(ic, part("C1", 9, ("1", "+3V3"), ("2", "GND"))))
        text = " | ".join(f"{where}: {what}" for where, what, _ in problems)
        self.assertIn("U1.1 (+3V3): nearest capacitor C1 is 9.0 mm away", text)
        self.assertIn("U1.3 (VDDA): no capacitor to ground", text)
        self.assertIn("+3V3: no test point", text)
        self.assertIn("GND: no test point", text)
        good = self.board(ic.replace('"VDDA"', '"+3V3"'), part("C1", 2, ("1", "+3V3"), ("2", "GND")), part("TP1", 20, ("1", "+3V3")),
                          part("J1", 30, ("1", "GND"), kind="thru_hole", lib="TestPoint"))
        rows, problems, notes = boardcheck.check_place(good)
        self.assertEqual(problems, [])
        self.assertEqual(len(rows), 2)
        self.assertIn("1 nets have neither a test point nor a through-hole pin: SIG", notes[0])
        self.assertIn("SIG: no test point", self.run_cmd("check-place", str(good), "--need", "SIG")[1])
        self.assertEqual(self.run_cmd("check-place", str(good))[0], 0)
        bare = self.board(*(p.replace(' (model "C1.step")', "").replace(' (model "TP1.step")', "") for p in (
            ic, part("C1", 2, ("1", "+3V3"), ("2", "GND")), part("TP1", 20, ("1", "+3V3")), part("TP2", 25, ("1", "GND")))))
        self.assertEqual([(w, t) for w, t, _ in boardcheck.check_place(bare)[1] if "3D" in t], [("C1", "no 3D model")])

    def test_narrow_trace_inner_layer_and_too_few_vias(self):
        path = self.board(track("+5V", 0.3), track("+5V", 1.5, layer="In1.Cu", y=2), track("+5V", 1.5, layer="B.Cu", y=4),
                          track("+5V", 0.2, 0.5, y=6), '(via (at 20 0) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net "+5V"))',
                          track("GND", 0.2, y=8))
        rows, problems, notes = boardcheck.check_current(path, {"+5V": 3.0})
        text = " | ".join(f"{where}: {what}" for where, what, _ in problems)
        self.assertIn("+5V on F.Cu: 0.3 mm carries about 1.00 A at 10 °C rise, 3 A needed", text)
        self.assertIn("+5V on In1.Cu: 1.5 mm carries about", text)
        self.assertNotIn("B.Cu", text)
        self.assertNotIn("0.2 mm", text)
        self.assertIn("1 vias of 0.3 mm drill", text)
        self.assertIn("0.035 mm copper outside", notes[0])
        self.assertIn("no such net", " ".join(boardcheck.check_current(path, {"VBAT": 1})[2]))
        code, out = self.run_cmd("check-current", str(path), "--net", "+5V=0.5", "--net", "GND=0.2")
        self.assertEqual(code, 0, out)
        self.assertIn("CURRENT OK", out)
        self.assertIn("NAME=AMPS", self.run_cmd("check-current", str(path), "--net", "+5V")[1])
        self.assertIn("Give the currents", self.run_cmd("check-current", str(path))[1])

    def test_parts_too_close_to_the_board_edge(self):
        edge = '(gr_rect (start 0 0) (end 40 30) (stroke (width 0.1)) (layer "Edge.Cuts"))'
        near = footprint("R1", ("1", "A"), ("2", "B")).replace("(at 0 0) (property", "(at 1.5 15) (property")
        plug = footprint("J1", ("1", "A"), ("2", "GND")).replace("(at 0 0) (property", "(at 20 1) (property")
        inside = footprint("R2", ("1", "A"), ("2", "B")).replace("(at 0 0) (property", "(at 20 15) (property")
        board = self.board(edge, near, plug, inside)
        _, problems, notes = boardcheck.check_place(board, edge=3)
        self.assertIn(("R1 (1.5 mm)", "pad closer than 3 mm to the board edge"), [(w, t) for w, t, _ in problems])
        self.assertIn("At the edge on purpose (connector, switch, antenna)? J1.", " ".join(notes))
        self.assertNotIn("board edge", " ".join(t for _, t, _ in boardcheck.check_place(board)[1]))

    def test_chassis_ring_needs_its_stitching_vias(self):
        ring = '(gr_rect (start 0 0) (end 40 30) (stroke (width 1.5)) (layer "F.Mask"))'
        via = lambda x, y, net="GND": f'(via (at {x} {y}) (size 1.2) (drill 0.8) (layers "F.Cu" "B.Cu") (net "{net}"))'
        around = [via(x, y) for x in range(0, 41, 4) for y in (0, 30)] + [via(x, y) for y in range(0, 31, 5) for x in (0, 40)]
        self.assertEqual(boardcheck.check_ring(self.board(*PARTS)), [])
        self.assertEqual(boardcheck.check_ring(self.board(ring, *around)), [])
        found = boardcheck.check_ring(self.board(ring, *[v for v in around if "(at 40 " not in v]))
        self.assertIn("open solder mask", found[0][0])
        self.assertIn("21 of 140 mm", found[0][1])
        track = '(segment (start 0 0) (end 30 0) (width 1.5) (layer "F.Cu") (net "CHASSIS_GND"))'
        self.assertIn("0 vias found", boardcheck.check_ring(self.board(track, via(5, 0)))[0][1])
        self.assertEqual(boardcheck.check_ring(self.board(track, *(via(x, 0, "CHASSIS_GND") for x in range(0, 31, 3)))), [])
        code, text = self.run_cmd("check-netlist", str(self.tmp / "sch.csv"), str(self.board(*PARTS, track)))
        self.assertEqual(code, 1)
        self.assertIn("the ring is open or not stitched", text)

    def test_chassis_ring_goes_all_the_way_round(self):
        edge = '(gr_rect (start 0 0) (end 40 30) (stroke (width 0.1)) (layer "Edge.Cuts"))'
        via = lambda x, y: f'(via (at {x} {y}) (size 1.2) (drill 0.8) (layers "F.Cu" "B.Cu") (net "CHASSIS"))'
        def ring(*corners):
            lines = [f'(segment (start {a[0]} {a[1]}) (end {b[0]} {b[1]}) (width 1.5) (layer "F.Cu") (net "CHASSIS"))' for a, b in zip(corners, corners[1:])]
            return lines + [via(a[0] + (b[0] - a[0]) * i / 14, a[1] + (b[1] - a[1]) * i / 14) for a, b in zip(corners, corners[1:]) for i in range(15)]
        full = ring((1, 1), (39, 1), (39, 29), (1, 29), (1, 1))
        self.assertEqual(boardcheck.check_ring(self.board(edge, *full)), [])
        part = ring((1, 1), (20, 1)) + ring((39, 1), (39, 29), (1, 29), (1, 1))
        found = boardcheck.check_ring(self.board(edge, *part))
        self.assertEqual([(w, t) for w, t, _ in found], [("ring, board edge from 22.0, 0.0 to 36.0, 0.0", "open for about 15 mm")])
        shell = footprint("J1", ("S1", "CHASSIS"), ("S2", "CHASSIS")).replace("(at 0 0) (property", "(at 26 1) (property").replace("(at 1 0)", "(at 6 0)")
        self.assertEqual(boardcheck.check_ring(self.board(edge, shell, *part)), [])
        corner = ring((6, 1), (39, 1), (39, 29), (1, 29), (1, 6))
        self.assertIn("open for about 8 mm", boardcheck.check_ring(self.board(edge, *corner))[0][1])
        keepout = '(zone (net 0) (layer "F.Cu") (keepout (copperpour not_allowed)) (polygon (pts (xy 22 0) (xy 38 0) (xy 38 8) (xy 22 8))))'
        self.assertEqual(boardcheck.check_ring(self.board(edge, keepout, *part)), [])

    def test_netlist_matches_or_names_the_difference(self):
        self.assertEqual(self.run_cmd("check-netlist", str(self.tmp / "sch.csv"), str(self.board(*PARTS)))[0], 0)
        renamed = [p.replace('"+5V"', '"Net-(U1-OUT)"') for p in PARTS]
        self.assertEqual(boardcheck.check_netlist(self.tmp / "sch.csv", self.board(*renamed))[0], [])

        def found(*parts):
            return " | ".join(f"{a}: {b}" for a, b, _ in boardcheck.check_netlist(self.tmp / "sch.csv", self.board(*parts))[0])
        self.assertIn("board net VIN: joins schematic nets +5V, VIN", found(*(p.replace('"+5V"', '"VIN"') for p in PARTS)))
        self.assertIn("net +5V: split into 2 nets", found(PARTS[0], footprint("C1", ("1", "X"), ("2", "GND")), PARTS[2]))
        self.assertIn("net +5V: not connected on the board: C1.1", found(PARTS[0], footprint("C1", ("1", ""), ("2", "GND")), PARTS[2]))
        self.assertIn("J1: in the schematic, not on the board", found(*PARTS[:2]))
        self.assertIn("R9: on the board with connections, not in the schematic", found(*PARTS, footprint("R9", ("1", "GND"))))
        self.assertIn("U1 pin 3: the footprint has no pad", found(footprint("U1", ("1", "VIN"), ("2", "GND")), *PARTS[1:]))
        self.assertNotIn("H1", found(*PARTS, footprint("H1", ("1", ""))))

    def test_cost_uses_price_breaks_and_names_missing_prices(self):
        bom = self.tmp / "bom.csv"
        bom.write_text("Designator,Qty,MPN,DNP,Alternate MPN,Unit Price,Price Breaks\n"
                       "C1-C10,10,CAP,,,0.10,100:0.05;1000:0.02\nU1,1,MCU,,,$4.00,\nR1,1,RES,Yes,,9.00,\n", encoding="utf-8")
        code, out = self.run_cmd("cost", str(bom), "--qty", "1,10,100", "--currency", "USD", "--report", str(self.tmp / "cost.md"))
        self.assertEqual(code, 0, out)
        self.assertIn("1 boards: 5.00 USD per board, 5.00 USD in total", out)
        self.assertIn("10 boards: 4.50 USD per board, 45.00 USD in total", out)
        self.assertIn("100 boards: 4.20 USD per board, 420.00 USD in total", out)
        self.assertIn("MCU 4.00", out)
        self.assertIn("| 100 | 4.20 USD | 420.00 USD |", (self.tmp / "cost.md").read_text(encoding="utf-8"))
        bom.write_text("Designator,Qty,MPN,DNP,Alternate MPN,Unit Price\nU1,1,MCU,,,\n", encoding="utf-8")
        code, out = self.run_cmd("cost", str(bom))
        self.assertEqual(code, 1)
        self.assertIn("1 fitted lines have no price", out)
        self.assertIn("whole numbers", self.run_cmd("cost", str(bom), "--qty", "a")[1])


if __name__ == "__main__":
    unittest.main()
