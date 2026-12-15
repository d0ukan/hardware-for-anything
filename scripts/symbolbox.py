"""KiCad symbols that show what is inside the IC, in one fixed style (SCH-18).

Used by `projectctl.py make-symbol`. The AI writes the pins and a few inner elements (switch,
amplifier, driver, control box …) from the datasheet's functional block diagram as JSON; this
module draws the symbol. Too many elements, long texts, loose, slanted or crossing inner lines
are refused, so the symbol stays readable. Grid: 1 unit = 2.54 mm, x to the right, y down from
the top left corner of the body.
"""

import json
from pathlib import Path

U = 2.54
PIN_LENGTH, PIN_TEXT, TEXT, SMALL = 2.54, 1.27, 1.27, 1.0
MAX_ELEMENTS, MAX_PINS, MAX_LABEL, MAX_DATA = 8, 48, 12, 3
PIN_TYPES = ("input", "output", "bidirectional", "tri_state", "passive", "free", "unspecified", "power_in", "power_out",
             "open_collector", "open_emitter", "no_connect")
SIDES = {"left": 0, "right": 180, "top": 270, "bottom": 90}
THIN, THICK = 0.2, 0.35


def _width(text, size=TEXT):
    return 0.95 * size * len(text) / U


def _box(w, h):
    return [("rect", -w / 2, -h / 2, w / 2, h / 2)], (w / 2, h / 2)


def _triangle(inputs, bubble=False):
    art = [("line", [(-0.8, -0.8), (-0.8, 0.8), (0.8, 0), (-0.8, -0.8)])]
    art += [("line", [(-1, y), (-0.8, y)]) for y in inputs]
    art += [("dot", 0.9, 0, 0.1, False)] if bubble else [("line", [(0.8, 0), (1, 0)])]
    return art


def _mosfet(p_channel):
    arrow = [(-0.3, 0), (0.0, -0.16), (0.0, 0.16), (-0.3, 0)] if not p_channel else [(0.3, 0), (0.0, -0.16), (0.0, 0.16), (0.3, 0)]
    return [("line", [(-1, 0), (-0.6, 0)]), ("line", [(-0.6, -0.5), (-0.6, 0.5)]), ("bar", [(-0.4, -0.65), (-0.4, -0.35)]),
            ("bar", [(-0.4, -0.15), (-0.4, 0.15)]), ("bar", [(-0.4, 0.35), (-0.4, 0.65)]),
            ("line", [(-0.4, -0.5), (0, -0.5), (0, -1)]), ("line", [(-0.4, 0.5), (0, 0.5), (0, 1)]),
            ("line", [(-0.4, 0), (0.15 if p_channel else 0, 0), (0.15 if p_channel else 0, 0.5 if not p_channel else 0)]),
            ("fill", [(x - (0.1 if not p_channel else 0.25), y) for x, y in arrow])]


def _diode(zener):
    bar = [(-0.35, -0.3), (0.35, -0.3)]
    return [("line", [(0, -1), (0, 1)]), ("fill", [(-0.3, 0.25), (0.3, 0.25), (0, -0.3), (-0.3, 0.25)]),
            ("line", ([(-0.35, -0.15)] + bar + [(0.35, -0.45)]) if zener else bar)]


ENDS = {"t": (0, -1), "b": (0, 1)}
ELEMENTS = {  # kind: (art, ports, half size)
    "nmos": (_mosfet(False), {"d": (0, -1), "s": (0, 1), "g": (-1, 0)}, (0.6, 0.7)),
    "pmos": (_mosfet(True), {"s": (0, -1), "d": (0, 1), "g": (-1, 0)}, (0.6, 0.7)),
    "diode": (_diode(False), {"k": (0, -1), "a": (0, 1)}, (0.4, 0.5)),
    "zener": (_diode(True), {"k": (0, -1), "a": (0, 1)}, (0.4, 0.5)),
    "res": ([("rect", -0.25, -0.65, 0.25, 0.65), ("line", [(0, -1), (0, -0.65)]), ("line", [(0, 0.65), (0, 1)])], ENDS, (0.3, 0.7)),
    "cap": ([("line", [(0, -1), (0, -0.12)]), ("line", [(0, 0.12), (0, 1)]), ("bar", [(-0.45, -0.12), (0.45, -0.12)]),
             ("bar", [(-0.45, 0.12), (0.45, 0.12)])], ENDS, (0.45, 0.4)),
    "switch": ([("line", [(-1, 0), (-0.4, 0)]), ("line", [(0.4, 0), (1, 0)]), ("line", [(-0.4, 0), (0.4, -0.45)]), ("line", [(0, -0.22), (0, 0.5)]),
                ("dot", -0.4, 0, 0.07, True), ("dot", 0.4, 0, 0.07, True)], {"l": (-1, 0), "r": (1, 0), "ctrl": (0, 0.5)}, (0.5, 0.5)),
    "amp": (_triangle((-0.5, 0.5)) + [("text", -0.55, -0.45, "+", SMALL), ("text", -0.55, 0.45, "-", SMALL)],
            {"+": (-1, -0.5), "-": (-1, 0.5), "out": (1, 0)}, (0.8, 0.8)),
    "buffer": (_triangle((0,)), {"in": (-1, 0), "out": (1, 0)}, (0.8, 0.8)),
    "inverter": (_triangle((0,), True), {"in": (-1, 0), "out": (1, 0)}, (0.8, 0.8)),
}
DEFAULT_BOX = (3, 2)


class Symbol:
    def __init__(self, data):
        self.data, self.errors, self.pins, self.ports, self.boxes, self.art, self.lines = data, [], {}, {}, {}, [], []
        self.w, self.h = data["size"]
        self._pins()
        self._elements()
        self._links()

    def _pins(self):
        numbers = set()
        for side in SIDES:
            for pos, number, name, kind in self.data.get(side, []):
                if kind not in PIN_TYPES:
                    self.errors.append(f"pin {number} {name}: type must be one of {', '.join(PIN_TYPES)}.")
                limit = self.h if side in ("left", "right") else self.w
                if pos != int(pos) or not 0 < pos < limit:
                    self.errors.append(f"pin {number} {name}: position {pos} must be a whole number between 1 and {limit - 1}.")
                if number in numbers:
                    self.errors.append(f"pin number {number} is used twice.")
                numbers.add(number)
                x, y = {"left": (0, pos), "right": (self.w, pos), "top": (pos, 0), "bottom": (pos, self.h)}[side]
                if any((p[1], p[2], p[0]) == (x, y, side) for p in self.pins.values()):
                    self.errors.append(f"pin {number} {name}: another pin has the same place.")
                depth = _width(name, PIN_TEXT) + 0.45
                inner = {"left": (depth, y), "right": (self.w - depth, y), "top": (x, depth), "bottom": (x, self.h - depth)}[side]
                self.pins[str(number)] = (side, x, y, name, kind, inner)
                self.ports.setdefault(name, inner)
        if len(numbers) > MAX_PINS:
            self.errors.append(f"{len(numbers)} pins: MCU, FPGA and other large parts get no inner drawing (SCH-18).")

    def _elements(self):
        inside = self.data.get("inside", {})
        if not inside:
            self.errors.append('"inside" is empty: add the main functions from the datasheet block diagram.')
        if len(inside) > MAX_ELEMENTS:
            self.errors.append(f"{len(inside)} inner elements; at most {MAX_ELEMENTS}. Show the main path only.")
        for ref, element in inside.items():
            kind, (cx, cy) = element.get("kind"), element.get("at", (0, 0))
            label, side = element.get("text", ""), -1 if element.get("flip") else 1
            if len(label) > MAX_LABEL:
                self.errors.append(f"{ref}: {label!r} is longer than {MAX_LABEL} characters.")
            if kind == "box":
                w, h = element.get("size", DEFAULT_BOX)
                art, half = _box(w, h)
                if _width(label) > w - 0.2:
                    self.errors.append(f"{ref}: {label!r} does not fit; make the box at least {_width(label) + 0.3:.1f} wide.")
                art = art + [("text", 0, 0, label, TEXT)]
                for row in range(int((cy - h / 2) * 2), int((cy + h / 2) * 2) + 1):
                    self.ports[f"{ref}.l{row / 2:g}"], self.ports[f"{ref}.r{row / 2:g}"] = (cx - w / 2, row / 2), (cx + w / 2, row / 2)
                for col in range(int((cx - w / 2) * 2), int((cx + w / 2) * 2) + 1):
                    self.ports[f"{ref}.t{col / 2:g}"], self.ports[f"{ref}.b{col / 2:g}"] = (col / 2, cy - h / 2), (col / 2, cy + h / 2)
            elif kind in ELEMENTS:
                art, ports, half = ELEMENTS[kind]
                for name, (x, y) in ports.items():
                    self.ports[f"{ref}.{name}"] = (cx + side * x, cy + y)
                if label:
                    art = art + [("text", 0, half[1] + 0.35, label, SMALL)]
            else:
                self.errors.append(f"{ref}: kind must be box, {', '.join(ELEMENTS)}.")
                continue
            for item in art:
                self.art.append(self._place(item, cx, cy, side))
            box = (cx - half[0], cy - half[1], cx + half[0], cy + half[1])
            if box[0] < 0.2 or box[1] < 0.2 or box[2] > self.w - 0.2 or box[3] > self.h - 0.2:
                self.errors.append(f"{ref}: lies outside the body.")
            for other, b in self.boxes.items():
                if box[0] < b[2] and b[0] < box[2] and box[1] < b[3] and b[1] < box[3]:
                    self.errors.append(f"{ref} lies on {other}.")
            for side_name, x, y, name, _, inner in self.pins.values():
                tx1, tx2 = sorted((x, inner[0])) if side_name in ("left", "right") else (x - 0.3, x + 0.3)
                ty1, ty2 = sorted((y, inner[1])) if side_name in ("top", "bottom") else (y - 0.3, y + 0.3)
                if box[0] < tx2 and tx1 < box[2] and box[1] < ty2 and ty1 < box[3]:
                    self.errors.append(f"{ref} lies on the pin name {name}; move it or widen the body.")
            self.boxes[ref] = box

    @staticmethod
    def _place(item, cx, cy, side):
        kind = item[0]
        if kind == "rect":
            return kind, cx + item[1], cy + item[2], cx + item[3], cy + item[4]
        if kind in ("dot", "text"):
            return (kind, cx + side * item[1], cy + item[2], *item[3:])
        return kind, [(cx + side * x, cy + y) for x, y in item[1]]

    def _links(self):
        used = {}
        for link in self.data.get("links", []):
            a, b, *way = link
            missing = [p for p in (a, b) if p not in self.ports]
            if missing:
                known = sorted(p for p in self.ports if p.split(".")[0] == missing[0].split(".")[0]) or sorted(self.ports)[:20]
                self.errors.append(f"link {a} - {b}: no port {missing[0]!r}. Ports: {', '.join(known[:20])}.")
                continue
            (x1, y1), (x2, y2) = self.ports[a], self.ports[b]
            if abs(x1 - x2) < 0.01 or abs(y1 - y2) < 0.01:
                points = [(x1, y1), (x2, y2)]
            elif way == ["hv"]:
                points = [(x1, y1), (x2, y1), (x2, y2)]
            elif way == ["vh"]:
                points = [(x1, y1), (x1, y2), (x2, y2)]
            elif way and isinstance(way[0], (int, float)):
                points = [(x1, y1), (way[0], y1), (way[0], y2), (x2, y2)]
            else:
                self.errors.append(f"link {a} - {b} is not straight: align the parts, or add \"hv\", \"vh\" or a column number.")
                continue
            self.lines.append((f"{a} - {b}", points))
            for port in {self.ports[a], self.ports[b]}:
                used[port] = used.get(port, 0) + 1
        for ref in self.data.get("inside", {}):
            if not any(end.startswith(f"{ref}.") for link in self.data.get("links", []) for end in map(str, link[:2])):
                self.errors.append(f"{ref} is not linked to anything.")
        pairs = [(name, pair) for name, points in self.lines for pair in zip(points, points[1:])]
        for i, (name, (p, q)) in enumerate(pairs):
            for ref, box in self.boxes.items():
                if min(p[0], q[0]) < box[2] - 0.05 and max(p[0], q[0]) > box[0] + 0.05 and \
                        min(p[1], q[1]) < box[3] - 0.05 and max(p[1], q[1]) > box[1] + 0.05:
                    self.errors.append(f"link {name} runs through {ref}.")
            for other, (r, s) in pairs[i + 1:]:
                if other == name:
                    continue
                for (a, b), (c, d) in (((p, q), (r, s)), ((r, s), (p, q))):
                    if a[1] == b[1] and c[0] == d[0] and min(a[0], b[0]) < c[0] - 0.01 < c[0] + 0.01 < max(a[0], b[0]) and \
                            min(c[1], d[1]) < a[1] - 0.01 < a[1] + 0.01 < max(c[1], d[1]):
                        self.errors.append(f"links {name} and {other} cross.")
        corners = [pt for _, points in self.lines for pt in points]
        for port, count in used.items():
            through = sum(1 for _, (p, q) in pairs if port not in (p, q) and
                          min(p[0], q[0]) - 0.01 <= port[0] <= max(p[0], q[0]) + 0.01 and min(p[1], q[1]) - 0.01 <= port[1] <= max(p[1], q[1]) + 0.01)
            inner = any(port == p for name, p in self.ports.items() if "." in name)
            if count + through + (1 if inner and corners.count(port) else 0) >= 3 or through:
                self.art.append(("dot", *port, 0.13, True))


def validate(data):
    if not isinstance(data, dict) or not data.get("name") or len(data.get("size", [])) != 2:
        raise ValueError('Symbol not drawn: "name" and "size": [width, height] are needed (1 unit = 2.54 mm).')
    symbol = Symbol(data)
    lines = data.get("data", [])
    if len(lines) > MAX_DATA or any(len(t) > 40 for t in lines):
        symbol.errors.append(f'"data": at most {MAX_DATA} lines of 40 characters; the rest is in the datasheet.')
    if symbol.errors:
        raise ValueError(f"Symbol {data['name']} not drawn:\n- " + "\n- ".join(dict.fromkeys(symbol.errors)))
    return symbol


def _quote(text):
    return '"' + str(text).replace("\\", "\\\\").replace('"', '\\"') + '"'


def to_kicad(data):
    """Return one `(symbol …)` block for a .kicad_sym library."""
    symbol = validate(data)
    ox, oy = symbol.w // 2, symbol.h // 2  # keeps the pins on the 2.54 mm grid

    def xy(x, y):
        return f"{(x - ox) * U:.3f} {(oy - y) * U:.3f}"

    def font(size, extra=""):
        return f"(effects (font (size {size} {size})){extra})"
    top, bottom = -0.6 - (1 if data.get("top") else 0), symbol.h + 0.6 + (1 if data.get("bottom") else 0)
    left = " (justify left)"
    fields = [("Reference", data.get("ref", "U"), xy(0, top), ""), ("Value", data["name"], xy(0, bottom), ""),
              ("Footprint", data.get("footprint", ""), "0 0", " (hide yes)"), ("Datasheet", data.get("datasheet", ""), "0 0", " (hide yes)"),
              ("Description", data.get("description", ""), "0 0", " (hide yes)")]
    out = [f"  (symbol {_quote(data['name'])} (pin_names (offset 0.508)) (exclude_from_sim no) (in_bom yes) (on_board yes)"]
    out += [f"    (property {_quote(k)} {_quote(v)} (at {at} 0) {font(TEXT, left + hide)})" for k, v, at, hide in fields]
    out.append(f"    (symbol {_quote(data['name'] + '_0_1')}")
    out.append(f"      (rectangle (start {xy(0, 0)}) (end {xy(symbol.w, symbol.h)}) (stroke (width 0.254) (type default)) (fill (type background)))")
    for item in symbol.art + [("line", points) for _, points in symbol.lines]:
        if item[0] == "rect":
            out.append(f"      (rectangle (start {xy(*item[1:3])}) (end {xy(*item[3:5])}) (stroke (width {THIN}) (type default)) (fill (type none)))")
        elif item[0] == "dot":
            out.append(f"      (circle (center {xy(*item[1:3])}) (radius {item[3] * U:.3f}) (stroke (width {THIN}) (type default)) "
                       f"(fill (type {'outline' if item[4] else 'none'})))")
        elif item[0] == "text":
            if item[3]:
                out.append(f"      (text {_quote(item[3])} (at {xy(*item[1:3])} 0) {font(item[4])})")
        else:
            points = " ".join(f"(xy {xy(*p)})" for p in item[1])
            out.append(f"      (polyline (pts {points}) (stroke (width {THICK if item[0] == 'bar' else THIN}) (type default)) "
                       f"(fill (type {'outline' if item[0] == 'fill' else 'none'})))")
    for i, line in enumerate(data.get("data", [])):
        out.append(f"      (text {_quote(line)} (at {xy(0, bottom + 0.8 + i * 0.65)} 0) {font(SMALL, left)})")
    out += ["    )", f"    (symbol {_quote(data['name'] + '_1_1')}"]
    for number, (side, x, y, name, kind, _) in symbol.pins.items():
        dx, dy = {"left": (-1, 0), "right": (1, 0), "top": (0, -1), "bottom": (0, 1)}[side]
        out.append(f"      (pin {kind} line (at {xy(x + dx, y + dy)} {SIDES[side]}) (length {PIN_LENGTH}) "
                   f"(name {_quote(name)} {font(PIN_TEXT)}) (number {_quote(number)} {font(PIN_TEXT)}))")
    return "\n".join(out + ["    )", "  )"])


def library(paths):
    """Build a .kicad_sym library from JSON files (one symbol each, or a list)."""
    symbols = []
    for path in paths:
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"{Path(path).name} is not valid JSON: {exc}") from exc
        symbols += data if isinstance(data, list) else [data]
    names = [s.get("name") for s in symbols if isinstance(s, dict)]
    if len(set(names)) != len(names):
        raise ValueError("Two symbols have the same name.")
    blocks = [to_kicad(data) for data in symbols]
    return "\n".join(['(kicad_symbol_lib (version 20231120) (generator "hfa_symbol")', *blocks, ")", ""]), names
