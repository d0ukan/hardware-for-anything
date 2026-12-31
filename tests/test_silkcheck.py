import contextlib
import io
import json
import re
import tempfile
import unittest
from pathlib import Path

from scripts import projectctl, silkcheck
from tests.test_autoroute import state


def part(ref, x, y, text_at=(0, -1.6, 0), w=1.6, h=0.8, side="F", extra="", angle=0):
    tx, ty, ta = text_at
    return (f'(footprint "lib:{ref}" (layer "{side}.Cu") (at {x} {y} {angle}) '
            f'(property "Reference" "{ref}" (at {tx} {ty} {ta}) (layer "{side}.SilkS") '
            f'(effects (font (size 1 1) (thickness 0.15)))) '
            f'(fp_rect (start {-w / 2} {-h / 2}) (end {w / 2} {h / 2}) (stroke (width 0.1)) (layer "{side}.Fab")) '
            f'(pad "1" smd rect (at {-w / 2} 0 {angle}) (size 0.8 0.9) (layers "{side}.Cu" "{side}.Mask")) '
            f'(pad "2" smd rect (at {w / 2} 0 {angle}) (size 0.8 0.9) (layers "{side}.Cu" "{side}.Mask")) {extra})')


def board(*items, size=40):
    return (f'(kicad_pcb (version 20240108) {" ".join(items)} '
            f'(gr_rect (start 0 0) (end {size} {size}) (stroke (width 0.1)) (layer "Edge.Cuts")))')


class SilkCheckTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.path = self.tmp / "board.kicad_pcb"

    def check(self, *items, **options):
        self.path.write_text(board(*items), encoding="utf-8")
        problems, _, notes = silkcheck.check(self.path, **options)
        return {p[0]: p for p in problems}, notes

    def test_clean_board(self):
        self.assertEqual(self.check(part("C1", 10, 10), part("C2", 20, 10))[0], {})

    def test_text_shifted_onto_the_neighbours(self):
        """Like a capacitor column whose designators all slid onto the next part."""
        column = [part(f"C{i}", 10, 10 + 2 * i, (0, 2, 0)) for i in range(1, 5)]
        found, _ = self.check(*column)
        reasons = "; ".join(found["C1"][2])
        self.assertIn("on C2 pads", reasons)
        self.assertIn("under C2 body", reasons)
        self.assertIn("reads as its name", reasons)
        self.assertEqual(found["C1"][3][0], "above")
        for ref in ("C2", "C3"):
            self.assertIn(found[ref][3][0], ("left", "right"))  # no room above in a tight column

    def test_suggested_places_are_clean(self):
        column = [part(f"C{i}", 10, 10 + 2 * i, (0, 2, 0)) for i in range(1, 5)]
        found, _ = self.check(*column)
        fixed = []
        for i, text in enumerate(column, 1):
            spot = found.get(f"C{i}", [None] * 4)[3]
            if spot:
                _, angle, x, y = spot
                text = re.sub(r'("C\d" \(at )[^)]*', rf"\g<1>{x - 10:.2f} {y - 10 - 2 * i:.2f} {angle}", text)
            fixed.append(text)
        self.assertEqual(self.check(*fixed)[0], {})

    def test_text_on_text_edge_angle_and_open_mask(self):
        found, _ = self.check(part("C1", 10, 10), '(gr_text "REV" (at 10 8.4 0) (layer "F.SilkS") '
                              '(effects (font (size 1 1) (thickness 0.15))))')
        self.assertIn("on text 'REV'", found["C1"][2])
        self.assertIsNone(found["REV"][3])
        self.assertIn("at or over the board edge", self.check(part("C1", 10, 1.5))[0]["C1"][2])
        self.assertIn("angle 30° (use 0° or 90°)", self.check(part("C1", 10, 10, (0, -2, 30)))[0]["C1"][2])
        ring = '(gr_line (start 0 8.4) (end 40 8.4) (stroke (width 1)) (layer "F.Mask"))'
        self.assertIn("on open solder mask (bare copper)", self.check(part("C1", 10, 10), ring)[0]["C1"][2])

    def test_sides_hidden_text_and_parts_below_a_module(self):
        hidden = part("C2", 20, 10, (0, 0, 0)).replace('(layer "F.SilkS")', '(layer "F.SilkS") (hide yes)', 1)
        module = part("U1", 30, 30, (0, -8.6, 0), w=14, h=14)
        found, _ = self.check(part("C1", 10, 10), part("C9", 10, 8.4, side="B"), hidden, module, part("C3", 30, 30))
        self.assertEqual(found, {})

    def test_text_inside_its_own_part_and_mixed_sizes(self):
        big = part("U1", 20, 20, (0, 0, 0), w=10, h=6)
        self.assertIn("under its own body", self.check(big)[0]["U1"][2])
        self.assertEqual(self.check(big, inside=True)[0], {})
        small = part("C1", 10, 10).replace("(size 1 1)", "(size 0.8 0.8)")
        self.assertIn("different sizes", self.check(small, part("C2", 20, 10))[1][0])

    def test_other_font_and_tiny_text(self):
        self.assertEqual(self.check(part("C1", 10, 10).replace("(size 1 1)", "(size 0.8 0.8)"))[1], [])
        self.assertIn("Designators are 1 mm high", " ".join(self.check(part("C1", 10, 10))[1]))
        label = '(gr_text "PWR" (at 30 30) (layer "F.SilkS"{}) (effects (font (size 1 1) (thickness 0.15){})))'
        self.assertIn("1 labels are not inverted: PWR", " ".join(self.check(label.format("", ""))[1]))
        self.assertEqual(self.check(label.format(" knockout", " (bold yes)"))[1], [])
        odd = part("C1", 10, 10).replace("(font (size 1 1)", '(font (face "Impact") (size 0.6 0.6) (bold yes)')
        notes = " ".join(self.check(odd)[1])
        self.assertIn("Impact bold (1)", notes)
        self.assertIn("lower than 0.8 mm: C1", notes)

    def test_tilted_part_geometry(self):
        self.assertEqual(self.check(part("C1", 10, 10, (0, -1.6, 45), angle=45))[0], {})

    def test_cli(self):
        (self.tmp / "workflow-state.json").write_text(json.dumps(state()), encoding="utf-8")
        for text, args, code, expected in (
                (board(part("C1", 10, 10)), [], 0, "SILK OK: 1 texts"),
                (board(part("C1", 10, 10, (0, 0, 0))), [], 1, "move above: x="),
                (board(part("C1", 10, 10, (0, 0, 0))), ["--order", "below"], 1, "move below: x="),
                (board(), ["--order", "up"], 2, "--order takes"),
                ("(export)", [], 2, ".kicad_pcb")):
            self.path.write_text(text, encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                result = projectctl.main(["check-silk", str(self.path), *args, "--state", str(self.tmp / "workflow-state.json")])
            self.assertEqual(result, code, out.getvalue())
            self.assertIn(expected, out.getvalue())


if __name__ == "__main__":
    unittest.main()
