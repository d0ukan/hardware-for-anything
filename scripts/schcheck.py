"""Readability check of KiCad schematic sheets (SCH-10, SCH-11, SCH-18).

Used by `projectctl.py check-sch`. Finds what makes a drawing hard to follow: small steps in a
wire that should be straight, too many bends, detours, long or uneven label stubs, the same
label on neighboring pins, labels hanging at a corner, upside-down GND, wires through parts, text on text, parts or wires, mixed fonts and
empty IC boxes. Files are only read. Connections are ERC's job, not checked here.
"""

import json
import math
import re
import uuid
from collections import Counter, defaultdict
from fnmatch import fnmatchcase
from pathlib import Path

try:
    from impedance import find_line
    from pinmap import _field, _items, _sexpr
except ImportError:
    from scripts.impedance import find_line
    from scripts.pinmap import _field, _items, _sexpr

STEP = 7.62       # a sideways step up to this size is a kink, not a route
MAX_BENDS = 2
STUB = 15.24      # longest wire between a pin and its label
DETOUR = 1.5      # wire length against the direct right-angled way
TEXT = 1.27
MANY_PINS = 5
NOTE_LINES, NOTE_CHARS = 3, 120   # longest free text note on a circuit sheet
TITLE_CHARS = 30                  # a one-line text up to this length is a block title, not a note
MAX_NOTES, MAX_NOTE_CHARS = 6, 500  # notes per circuit sheet
MAX_FIELDS = 2                    # visible fields of a part: reference and value
GENERAL_PIN = re.compile(r"^(?:GPIO|IO|GP|P[A-K]|P)_?\d", re.I)
LABELS = ("label", "global_label", "hierarchical_label")
OHM = r"\s*(?:Ω|Ω|ohms?\b|R\b)"
KINDS = {"diff": "diff", "gcpw": "RF", "single": "single"}
NEAR = 60.0         # an impedance note this close to a label of its line is beside it
LIST_TITLE = "CONTROLLED LINES"


def _num(values):
    return [float(v) for v in values]


def _key(x, y):
    return round(x, 2), round(y, 2)


def _transform(angle, mirror):
    """Library coordinates (y up) to sheet offsets (y down)."""
    a = math.radians(angle)
    cos, sin = round(math.cos(a)), round(math.sin(a))

    def apply(x, y):
        y = -y
        x, y = x * cos + y * sin, -x * sin + y * cos
        return (x, -y) if mirror == "x" else (-x, y) if mirror == "y" else (x, y)
    return apply


def _bounds(points):
    xs, ys = zip(*points)
    return min(xs), min(ys), max(xs), max(ys)


def _overlap(a, b, gap=0.0):
    return a[0] + gap < b[2] and b[0] + gap < a[2] and a[1] + gap < b[3] and b[1] + gap < a[3]


def _width(text, size):
    return sum(0.5 if c in "iljtI1.,:;|'!()[] " else 1.1 if c in "MWmw" else 0.86 for c in text) * size


def _effects(node):
    effects = (_items(node, "effects") or [[]])[0]
    font = (_items(effects, "font") or [[]])[0]
    size = (_items(font, "size") or [["size", str(TEXT), str(TEXT)]])[0]
    justify = (_items(effects, "justify") or [[]])[0][1:]
    hidden = any(isinstance(x, str) and x == "hide" for x in effects + node) or \
        any(_field(n, "hide") == "yes" for n in (node, effects))
    return float(size[1]), justify, hidden, _field(font, "face")


def _library(tree):
    """lib_id -> list of (unit, body style, node) with inherited graphics resolved."""
    found = {}
    for library in _items(tree, "lib_symbols"):
        for symbol in _items(library, "symbol"):
            units = []
            for sub in _items(symbol, "symbol"):
                match = re.search(r"_(\d+)_(\d+)$", sub[1])
                units.append((int(match[1]), int(match[2]), sub) if match else (0, 0, sub))
            found[symbol[1]] = units
    return found


def _shape_points(node):
    points = []
    for shape in node:
        if not isinstance(shape, list) or not shape:
            continue
        if shape[0] in ("rectangle", "arc"):
            points += [tuple(_num(p[1:3])) for key in ("start", "mid", "end") for p in _items(shape, key)]
        elif shape[0] == "circle":
            (x, y), r = _num(_items(shape, "center")[0][1:3]), float(_field(shape, "radius") or 0)
            points += [(x - r, y - r), (x + r, y + r)]
        elif shape[0] in ("polyline", "bezier"):
            points += [tuple(_num(p[1:3])) for pts in _items(shape, "pts") for p in _items(pts, "xy")]
    return points


class Part:
    def __init__(self, node, library):
        x, y, *angle = _num(_items(node, "at")[0][1:])
        self.at, turn = (x, y), _transform(angle[0] if angle else 0, _field(node, "mirror"))
        unit, style = int(_field(node, "unit") or 1), int(_field(node, "body_style") or _field(node, "convert") or 1)
        units = [n for u, s, n in library.get(_field(node, "lib_name") or _field(node, "lib_id"), [])
                 if u in (0, unit) and s in (0, style)]
        fields = {p[1]: p for p in _items(node, "property")}
        self.ref = fields.get("Reference", [0, 0, "?"])[2]
        self.power = self.ref.startswith("#")
        self.pins, names = {}, []
        for sub in units:
            for pin in _items(sub, "pin"):
                px, py = _num(_items(pin, "at")[0][1:3])
                dx, dy = turn(px, py)
                self.pins[_key(x + dx, y + dy)] = float((_items(pin, "at")[0] + ["0"])[3])
                names.append(_field(pin, "name"))
        shapes = [p for sub in units for p in _shape_points(sub)]
        self.body = _bounds([(x + dx, y + dy) for dx, dy in (turn(*p) for p in shapes)]) if shapes else None
        kinds = Counter(s[0] for sub in units for s in sub if isinstance(s, list) and s[0] in
                        ("rectangle", "polyline", "circle", "arc", "bezier", "text"))
        self.empty = kinds == {"rectangle": 1} and len(self.pins) >= 3 and \
            re.match(r"(?:U|IC|Q|D|T|M)\d", self.ref) is not None and len(self.pins) <= 48 and \
            sum(bool(GENERAL_PIN.match(n)) for n in names) < 4
        self.texts = []
        for prop in fields.values():
            size, justify, hidden, face = _effects(prop)
            if hidden or not prop[2] or prop[2] == "~" or not _items(prop, "at"):
                continue
            fx, fy, *fa = _num(_items(prop, "at")[0][1:])
            w = _width(prop[2], size)
            left = 0 if "left" in justify else -w if "right" in justify else -w / 2
            low = 0 if "bottom" in justify else -size if "top" in justify else -size / 2
            corners = [(left, low), (left + w, low + size)]
            if fa and round(fa[0]) % 180 == 90:
                corners = [(-b, a) for a, b in corners]
            box = _bounds([(fx + dx, fy + dy) for dx, dy in (turn(*c) for c in corners)])
            self.texts.append((prop[2], box, size, face, self))


def _note(node):
    """Free text or text box -> (first words, box, size, face, lines, characters, is a frame box)."""
    lines = [line for line in str(node[1]).replace("\\n", "\n").split("\n")]
    size, justify, _, face = _effects(node)
    x, y, *angle = _num(_items(node, "at")[0][1:])
    shown = " ".join(lines)[:28] + ("…" if len(" ".join(lines)) > 28 else "")
    chars = sum(len(line.strip()) for line in lines)
    if node[0] == "text_box":
        w, h = _num(_items(node, "size")[0][1:3])
        return shown, (min(x, x + w), min(y, y + h), max(x, x + w), max(y, y + h)), size, face, len(lines), chars, True
    w, h = max(_width(line, size) for line in lines), size * (1.62 * len(lines) - 0.62)
    left = 0 if "left" in justify else -w if "right" in justify else -w / 2
    low = -h if "bottom" in justify else 0 if "top" in justify else -h / 2
    corners = [(left, low), (left + w, low + h)]
    if angle and round(angle[0]) % 180 == 90:
        corners = [(b, -a) for a, b in corners]
    return shown, _bounds([(x + dx, y + dy) for dx, dy in corners]), size, face, len(lines), chars, False


def _label(node):
    x, y, *angle = _num(_items(node, "at")[0][1:])
    size, _, _, face = _effects(node)
    angle = round(angle[0]) % 360 if angle else 0
    flag = node[0] != "label"
    w = _width(node[1], size) + (2 * size if flag else 0)
    low, high = (-size * 0.7, size * 0.7) if flag else (-size * 1.3, -size * 0.2)
    box = {0: (x, y + low, x + w, y + high), 180: (x - w, y + low, x, y + high),
           90: (x + low, y - w, x + high, y), 270: (x + low, y, x + high, y + w)}.get(angle)
    return node[1], box or (x, y, x, y), size, face, _key(x, y)


def _on(point, a, b):
    """Point strictly inside a horizontal or vertical segment."""
    x, y = point
    if abs(a[0] - b[0]) < 0.01:
        return abs(x - a[0]) < 0.01 and min(a[1], b[1]) + 0.01 < y < max(a[1], b[1]) - 0.01
    return abs(a[1] - b[1]) < 0.01 and abs(y - a[1]) < 0.01 and min(a[0], b[0]) + 0.01 < x < max(a[0], b[0]) - 0.01


def _crossing(s, t):
    """Two right-angled segments crossing inside both."""
    for (a, b), (c, d) in ((s, t), (t, s)):
        if abs(a[1] - b[1]) < 0.01 and abs(c[0] - d[0]) < 0.01:
            return _on((c[0], a[1]), a, b) and _on((c[0], a[1]), c, d)
    return False


def _chains(wires, stops):
    """Wire runs between pins, labels, junctions and loose ends, as lists of corner points."""
    near = defaultdict(list)
    for a, b in wires:
        inside = sorted((p for p in stops if _on(p, a, b)), key=lambda p: math.dist(a, p))
        path = [a, *inside, b]
        for p, q in zip(path, path[1:]):
            if p != q:
                near[p].append(q)
                near[q].append(p)
    ends = {p for p, q in near.items() if p in stops or len(q) != 2}
    chains, used = [], set()
    for start in sorted(ends):
        for nxt in near[start]:
            if (start, nxt) in used:
                continue
            path = [start, nxt]
            used |= {(start, nxt), (nxt, start)}
            while path[-1] not in ends:
                step = next((q for q in near[path[-1]] if (path[-1], q) not in used), None)
                if step is None:
                    break
                used |= {(path[-1], step), (step, path[-1])}
                path.append(step)
            corners = [path[0]] + [b for a, b, c in zip(path, path[1:], path[2:])
                                   if not (abs(a[0] - c[0]) < 0.01 or abs(a[1] - c[1]) < 0.01)] + [path[-1]]
            chains.append(corners)
    return chains


def _mm(point):
    return f"x={point[0]:g} y={point[1]:g}"


def check_sheet(path):
    """Return (problems, notes, sheet files below this one); problems are (where, what, fix)."""
    tree = _sexpr(Path(path).read_text(encoding="utf-8-sig"))
    if not tree or not isinstance(tree[0], list) or tree[0][0] != "kicad_sch":
        raise ValueError(f"{Path(path).name}: give a KiCad schematic (.kicad_sch).")
    tree = tree[0]
    library = _library(tree)
    parts = [Part(n, library) for n in _items(tree, "symbol")]
    labels = [_label(n) for kind in LABELS for n in _items(tree, kind)]
    wires = []
    for wire in _items(tree, "wire"):
        a, b = (_key(*_num(p[1:3])) for p in _items(_items(wire, "pts")[0], "xy")[:2])
        wires.append((a, b))
    owner = {pin: part for part in parts for pin in part.pins}
    by_label = defaultdict(list)
    for label in labels:
        by_label[label[4]].append(label)
    stops = set(owner) | set(by_label) | {_key(*_num(_items(j, "at")[0][1:3])) for j in _items(tree, "junction")}
    children = []
    for sheet in _items(tree, "sheet"):
        stops |= {_key(*_num(_items(p, "at")[0][1:3])) for p in _items(sheet, "pin")}
        children += [p[2] for p in _items(sheet, "property") if p[1] in ("Sheetfile", "Sheet file")]

    def name(point):
        if point in owner and not owner[point].power:
            return owner[point].ref
        return by_label[point][0][0] if point in by_label else owner[point].texts[0][0] if point in owner and \
            owner[point].texts else "junction"
    problems, chains = [], _chains(wires, stops)
    stubs = defaultdict(list)
    for c in chains:
        where = f"{name(c[0])} - {name(c[-1])} ({_mm(c[0])})"
        length = sum(math.dist(a, b) for a, b in zip(c, c[1:]))
        direct = abs(c[0][0] - c[-1][0]) + abs(c[0][1] - c[-1][1])
        fixed = all(p in owner and len(owner[p].pins) >= MANY_PINS for p in (c[0], c[-1]))
        steps = [(b, d) for a, b, d, e in zip(c, c[1:], c[2:], c[3:]) if math.dist(b, d) <= STEP + 0.01 and
                 (b[0] - a[0]) * (e[0] - d[0]) + (b[1] - a[1]) * (e[1] - d[1]) > 0]
        if len(c) - 2 > MAX_BENDS:
            problems.append((where, f"{len(c) - 2} bends", "turn or move the parts: series parts in one line, one bend at most"))
        elif steps and not fixed:
            b, d = steps[0]
            problems.append((where, f"not straight: {math.dist(b, d):.2f} mm step at {_mm(b)}",
                             "move the part or label by this step so that the wire runs straight"))
        elif length > DETOUR * direct + 10.16:
            problems.append((where, f"detour: {length:.0f} mm for a {direct:.0f} mm way", "take the direct way or move the part"))
        for pin, end in ((c[0], c[-1]), (c[-1], c[0])):
            if pin in owner and end in by_label and end not in owner and not owner[pin].power and len(c) == 2:
                stubs[(id(owner[pin]), abs(pin[0] - end[0]) < 0.01, end[0] + end[1] > pin[0] + pin[1])].append((pin, end, length))
    for (_, upright, _), group in stubs.items():
        part = owner[group[0][0]]
        longest = max(group, key=lambda g: g[2])
        limit = max(STUB, 2.54 * math.ceil(max(_width(name(g[1]), TEXT) for g in group) / 2.54 + 1))
        if longest[2] > limit + 0.01:
            problems.append((f"{part.ref} - {name(longest[1])} ({_mm(longest[0])})", f"label stub is {longest[2]:.1f} mm long",
                             f"shorten it to {limit:g} mm or less"))
        axis = 1 if upright else 0
        rows = Counter(round(end[axis], 2) for pin, end, _ in group)
        if len(rows) > 1 and len(part.pins) >= 3:
            problems.append((f"{part.ref}: {', '.join(name(g[1]) for g in group[:5])}", "labels end at different distances",
                             "end all stubs of this side in one line"))
        same = Counter(name(g[1]) for g in group)
        for net, count in same.items():
            if count > 1:
                problems.append((f"{part.ref}: {net}", f"same label on {count} pins of one side",
                                 "join these pins with a wire and use one label"))
    for i, c in enumerate(chains):  # UVG1 case: a wire that wraps around its own part
        mine = {id(owner[p]) for p in (c[0], c[-1]) if p in owner and not owner[p].power}
        for other in chains[i + 1:]:
            shared = [owner[p].ref for p in (other[0], other[-1]) if p in owner and id(owner[p]) in mine]
            if shared and any(_crossing(s, t) for s in zip(c, c[1:]) for t in zip(other, other[1:])):
                problems.append((shared[0], "its own wires cross each other", "mirror or turn the part, or swap the routes"))
                break
    ways = defaultdict(list)
    for a, b in wires:
        for p in by_label:
            if p in (a, b) or _on(p, a, b):
                ways[p] += [q for q in (a, b) if q != p]
    local = {_label(n)[4] for n in _items(tree, "label")}
    beside = []
    for p, found in by_label.items():
        text, box, *_ = found[0]
        if p not in local or not ways[p]:
            continue
        middle = (box[0] + box[2]) / 2 - p[0], (box[1] + box[3]) / 2 - p[1]
        side = (math.copysign(1, middle[0]), 0) if box[2] - box[0] > box[3] - box[1] else (0, math.copysign(1, middle[1]))
        along = max((q[0] - p[0]) * side[0] + (q[1] - p[1]) * side[1] for q in ways[p])
        if along > 0.6 * max(box[2] - box[0], box[3] - box[1]):
            continue
        if len(ways[p]) == 1:
            beside.append(text)
        else:
            problems.append((f"label {text} ({_mm(p)})", "hangs at a corner, off its wire",
                             "put it on a straight, horizontal piece of the wire so that the text sits on the line"))
    if beside:
        names = sorted(set(beside))
        problems.append((f"labels {', '.join(names[:8])}" + (f" and {len(names) - 8} more" if len(names) > 8 else ""),
                         "name written past the end of the wire", "turn the label so that the name sits on its own wire"))
    for part in parts:
        if part.power and part.body and part.texts and re.search(r"GND|VSS|EARTH", part.texts[-1][0], re.I) and part.pins:
            pin = next(iter(part.pins))
            if (part.body[1] + part.body[3]) / 2 < pin[1] - 0.5:
                net = next((c[-1] if c[0] == pin else c[0] for c in chains if pin in (c[0], c[-1])), pin)
                problems.append((f"{name(net)} ({_mm(pin)})", "GND points up", "turn the part so that GND is at the bottom"))
    real = [p for p in parts if p.body and not p.power]
    for a, b in wires:
        line = (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))
        for part in real:
            x1, y1, x2, y2 = part.body
            if x2 - x1 > 1 and y2 - y1 > 1 and _overlap((line[0] - 0.01, line[1] - 0.01, line[2] + 0.01, line[3] + 0.01),
                                                        (x1 + 0.4, y1 + 0.4, x2 - 0.4, y2 - 0.4)) \
                    and not (a in part.pins or b in part.pins):
                problems.append((f"wire at {_mm(a)}", f"runs through {part.ref}", "route it around the part"))
    texts = [t for p in parts for t in p.texts] + [(*label[:4], None) for label in labels]
    for i, (text, box, _, _, part) in enumerate(texts):
        hits = [f"{t!r}" for t, other, *_ in texts[i + 1:] if _overlap(box, other, 0.25)]
        hits += [p.ref for p in real if p is not part and _overlap(box, p.body, 0.25)]
        if part:
            hits += [f"a wire at {_mm(a)}" for a, b in wires if
                     _overlap(box, (min(a[0], b[0]) - 0.01, min(a[1], b[1]) - 0.01, max(a[0], b[0]) + 0.01, max(a[1], b[1]) + 0.01), 0.25)][:1]
        if hits:
            owner_name = f" of {part.ref}" if part and part.ref != text and not part.power else ""
            problems.append((f"text {text!r}{owner_name}", f"lies on {', '.join(hits[:3])}", "move the text or give the parts more room"))
    for part in {p.ref: p for p in parts if p.empty}.values():
        problems.append((part.ref, "empty box", "show the inner function (SCH-18)"))
    free = [_note(n) for kind in ("text", "text_box") for n in _items(tree, kind) if len(n) > 1 and str(n[1]).strip()]
    for i, (shown, box, _, _, lines, chars, frame) in enumerate(free):
        inside = [p for p in real if frame and box[0] <= p.body[0] and box[1] <= p.body[1] and p.body[2] <= box[2] and p.body[3] <= box[3]]
        if not inside:  # a text box drawn around parts is a frame, not a note lying on them
            hits = [p.ref for p in real if _overlap(box, p.body, 0.25)]
            hits += [f"{t!r}" for t, other, *_ in texts if _overlap(box, other, 0.25)]
            hits += [f"note {t!r}" for t, other, *rest in free[i + 1:] if _overlap(box, other, 0.25)]
            hits += [f"a wire at {_mm(a)}" for a, b in wires if
                     _overlap(box, (min(a[0], b[0]) - 0.01, min(a[1], b[1]) - 0.01, max(a[0], b[0]) + 0.01, max(a[1], b[1]) + 0.01), 0.25)][:1]
            if hits:
                problems.append((f"note {shown!r} ({_mm(box[:2])})", f"lies on {', '.join(hits[:3])}",
                                 "move it to free space, shorten it or give the parts more room"))
        if real and (lines > NOTE_LINES or chars > NOTE_CHARS):
            problems.append((f"note {shown!r} ({_mm(box[:2])})", f"{lines} lines, {chars} characters",
                             f"keep at most {NOTE_LINES} short lines on the sheet; the explanation goes to the Contents sheet or Project-README"))
    wordy = [n for n in free if n[4] > 1 or n[5] > TITLE_CHARS]
    if real and (len(wordy) > MAX_NOTES or sum(n[5] for n in wordy) > MAX_NOTE_CHARS):
        problems.append((f"{len(wordy)} notes, {sum(n[5] for n in wordy)} characters", "too much text on this sheet",
                         f"keep block titles and the few notes a reader needs (at most {MAX_NOTES}); move the rest to the Contents sheet or Project-README"))
    crowded = sorted({p.ref for p in real if len(p.texts) > MAX_FIELDS})
    if crowded:
        problems.append((", ".join(crowded[:8]) + (f" and {len(crowded) - 8} more" if len(crowded) > 8 else ""),
                         "more than reference and value shown", "hide the other fields (footprint, MPN, datasheet …)"))
    notes = []
    texts = texts + [(n[0], n[1], n[2], n[3], None) for n in free]
    fonts = Counter((t[3] or "EDA default", t[2]) for t in texts)
    if real and (len({f for f, _ in fonts}) > 1 or any(abs(s - TEXT) > 0.02 for _, s in fonts)):
        notes.append("mixed text: " + ", ".join(f"{f} {s:g} mm ({n}x)" for (f, s), n in fonts.most_common(4))
                     + f"; use one font and {TEXT} mm (SCH-11)")
    return problems, notes, children


def check(root, only=False):
    """Check a sheet and the sheets below it; return [(file name, problems, notes)]."""
    todo, seen, result = [Path(root)], set(), []
    while todo:
        path = todo.pop(0)
        if path.resolve() in seen or not path.is_file():
            if path == Path(root) and not seen:
                raise ValueError(f"{path} not found.")
            continue
        seen.add(path.resolve())
        problems, notes, children = check_sheet(path)
        result.append((path.name, problems, notes))
        if not only:
            todo += [path.parent / c for c in children]
    return result


def line_mark(line):
    """The short note a controlled line carries in the schematic, e.g. '90 Ω diff' (SCH-06)."""
    return f"{line['z']:g} Ω {KINDS.get(line.get('type'), '')}".strip() if line.get("z") else ""


def _class_patterns(root):
    """Net class patterns of the KiCad project beside the root sheet, or None without a project file."""
    project = Path(root).with_suffix(".kicad_pro")
    if not project.is_file():
        return None
    try:
        nets = json.loads(project.read_text(encoding="utf-8-sig")).get("net_settings") or {}
    except ValueError:
        return None
    found = [p.get("pattern", "") for p in nets.get("netclass_patterns") or [] if p.get("netclass") not in ("", "Default")]
    return found + [n for n, c in (nets.get("netclass_assignments") or {}).items() if c]


def _in_class(net, patterns):
    for pattern in patterns:
        tail = pattern.rsplit("/", 1)[-1]
        if fnmatchcase(net, pattern) or fnmatchcase(net, tail):
            return True
        try:
            if re.fullmatch(pattern, net) or re.fullmatch(tail, net):
                return True
        except re.error:
            pass
    return False


def _gap(box, point):
    return math.hypot(max(box[0] - point[0], 0, point[0] - box[2]), max(box[1] - point[1], 0, point[1] - box[3]))


def controlled(root, record, only=False):
    """Controlled lines of the stack-up record against the schematic: (rows, problems, notes).

    A row is (line name, mark, net names, sheet files). A line needs its nets in the schematic,
    a note with its impedance beside them and a net class.
    """
    todo, seen, sheets = [Path(root)], set(), []
    while todo:
        path = todo.pop(0)
        if path.resolve() in seen or not path.is_file():
            continue
        seen.add(path.resolve())
        tree = _sexpr(path.read_text(encoding="utf-8-sig"))[0]
        places = defaultdict(list)
        for kind in LABELS:
            for n in _items(tree, kind):
                places[n[1]].append(tuple(_num(_items(n, "at")[0][1:3])))
        free = [(str(n[1]), _note(n)[1]) for kind in ("text", "text_box") for n in _items(tree, kind)
                if len(n) > 1 and str(n[1]).strip() and not str(n[1]).startswith(LIST_TITLE)]
        flags = any(_items(tree, kind) for kind in ("netclass_flag", "directive_label"))
        sheets.append((path.name, places, free, flags))
        if not only:
            todo += [path.parent / p[2] for sheet in _items(tree, "sheet") for p in _items(sheet, "property")
                     if p[1] in ("Sheetfile", "Sheet file")]
    patterns = _class_patterns(root)
    rows, problems, notes, known = [], [], [], set()
    if patterns is None and not any(s[3] for s in sheets):
        notes.append("net classes not checked: no KiCad project file beside the root sheet")
    for line in record.get("lines") or []:
        mark = line_mark(line)
        here = [(f, {n for n in places if find_line({"lines": [line]}, n)}, places, free, flags)
                for f, places, free, flags in sheets]
        here = [h for h in here if h[1]]
        nets = sorted({n for h in here for n in h[1]})
        rows.append((line["name"], mark, nets, [h[0] for h in here]))
        where = f"line {line['name']}" + (f" ({', '.join(nets[:4])})" if nets else "")
        if not nets:
            problems.append((where, f"no net named {', '.join(line['nets'])} in the schematic",
                             "name the nets as the stack-up record says, or correct the record (DIF-09)"))
            continue
        if not any(h[4] for h in here) and patterns is not None and not all(_in_class(n, patterns) for n in nets):
            problems.append((where, "no net class", f"give these nets their net class, e.g. {KINDS.get(line.get('type'), 'RF')} (SCH-06)"))
        if not line.get("z"):
            continue
        known.add(f"{line['z']:g}")
        value = re.compile(rf"(?<![\d.,]){re.escape(format(line['z'], 'g'))}{OHM}", re.I)
        for name, found, places, free, _ in here:
            gaps = [min(_gap(box, p) for n in found for p in places[n]) for text, box in free if value.search(text)]
            if not gaps:
                problems.append((where, f"no impedance note on {name}", f"write '{mark}' beside the line (SCH-06)"))
            elif min(gaps) > NEAR:
                problems.append((where, f"its impedance note on {name} is {min(gaps):.0f} mm away",
                                 f"move the note beside the line (within {NEAR:g} mm)"))
    for name, _, free, _ in sheets:
        text = " \n ".join(t for t, _ in free)
        for value in sorted(set(re.findall(rf"(?<![\d.,])(\d+(?:\.\d+)?){OHM}\s*(?:diff|single|RF|imp)", text, re.I))):
            if f"{float(value):g}" not in known:
                notes.append(f"{name}: the note '{value} Ω' has no line with this impedance in the stack-up record (DIF-03)")
    return rows, problems, notes


def write_list(sheet, rows):
    """Put the line list as one text on a KiCad sheet (the Contents sheet); an older list is replaced."""
    path = Path(sheet)
    raw = path.read_text(encoding="utf-8-sig")
    tree = _sexpr(raw)[0]
    if tree[0] != "kicad_sch":
        raise ValueError(f"{path.name}: give a KiCad schematic sheet (.kicad_sch).")
    start = raw.find(f'(text "{LIST_TITLE}')
    if start >= 0:  # cut the old list: walk to its closing bracket
        depth, quoted, i = 0, False, start
        while i < len(raw):
            c = raw[i]
            if quoted:
                i += c == "\\"
                quoted = c != '"'
            elif c == '"':
                quoted = True
            elif c in "()":
                depth += 1 if c == "(" else -1
                if not depth:
                    break
            i += 1
        raw = raw[:start].rstrip(" \t") + raw[i + 1:].lstrip("\r\n")
        tree = _sexpr(raw)[0]
    boxes = [_note(n)[1] for kind in ("text", "text_box") for n in _items(tree, kind) if len(n) > 1 and str(n[1]).strip()]
    x, y = (min(b[0] for b in boxes), max(b[3] for b in boxes) + 8) if boxes else (20, 30)
    lines = [LIST_TITLE] + [f"{name} · {mark or 'see record'} · {', '.join(nets) or '-'}" for name, mark, nets, _ in rows]
    text = "\\n".join(line.replace("\\", "\\\\").replace('"', '\\"') for line in lines)
    item = (f'\t(text "{text}"\n\t\t(exclude_from_sim no)\n\t\t(at {x:g} {y:g} 0)\n\t\t(effects\n\t\t\t(font\n\t\t\t\t(size {TEXT} {TEXT})\n'
            f'\t\t\t)\n\t\t\t(justify left top)\n\t\t)\n\t\t(uuid "{uuid.uuid4()}")\n\t)\n')
    end = raw.rstrip().rfind(")")
    path.write_text(raw[:end].rstrip(" \t") + ("" if raw[:end].rstrip(" \t").endswith("\n") else "\n") + item + ")\n",
                    encoding="utf-8", newline="\n")
    return y + TEXT * 1.62 * len(lines)
