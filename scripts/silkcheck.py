"""Silkscreen text check for a KiCad board (LAY-30), with a free position for each bad designator.

Used by `projectctl.py check-silk`. DRC reports silk on pads and silk on silk, but not a
designator hidden under a neighbouring part or one that reads as another part's name. This
module reads the .kicad_pcb text only (standard library, no KiCad needed) and never changes it.
Text sizes are estimated from the stroke font, so DRC and a render stay the final check.
"""

import math
from collections import Counter, namedtuple

try:
    from pinmap import _field, _items, _sexpr
except ImportError:
    from scripts.pinmap import _field, _items, _sexpr

CLEARANCE = 0.15  # silk to pad / mask opening, section 01
TEXT_GAP = 0.1  # text to other silk
SIDES = ("above", "right", "left", "below")
NARROW = {"I": 0.5, "L": 0.85, "F": 0.88, "1": 0.95, "J": 0.8, "-": 1.2, ".": 0.5, " ": 0.8, "l": 0.5, "i": 0.5}
MIN_HEIGHT = STANDARD = 0.8  # smallest silk text and the designator standard, PCB-20
Text = namedtuple("Text", "owner kind value side x y angle w h stroke poly face", defaults=("",))
Board = namedtuple("Board", "lines edge openings")  # silk lines, outline segments, free mask openings


class Part:
    def __init__(self, ref, side, angle=0.0):
        self.ref, self.side, self.angle = ref, side, angle
        self.pads, self.body, self.lines, self.box = [], None, [], None


# --- geometry: every shape is a convex polygon (list of points), y down -------------------------

def rect(cx, cy, w, h, angle=0.0):
    a = math.radians(angle)
    c, s = math.cos(a), math.sin(a)
    return [(cx + x * c + y * s, cy - x * s + y * c)
            for x, y in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2))]


def bounds(points):
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def _edges(poly):
    return list(zip(poly, poly[1:] + poly[:1])) if len(poly) > 2 else [(poly[0], poly[-1])]


def _point_segment(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = dx * dx + dy * dy
    t = 0 if not length else max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def _inside(p, poly):
    if len(poly) < 3:
        return False
    signs = [(b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]) for a, b in _edges(poly)]
    return all(s >= 0 for s in signs) or all(s <= 0 for s in signs)


def _cross(a, b, c, d):
    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0


def distance(p, q, limit=None):
    """Distance between two convex polygons or segments; 0 if they touch or overlap."""
    if limit is not None:
        a, b = bounds(p), bounds(q)
        gap = max(a[0] - b[2], b[0] - a[2], a[1] - b[3], b[1] - a[3])
        if gap > limit:
            return gap
    if _inside(p[0], q) or _inside(q[0], p):
        return 0.0
    best = float("inf")
    for a, b in _edges(p):
        for c, d in _edges(q):
            if _cross(a, b, c, d):
                return 0.0
            best = min(best, _point_segment(a, c, d), _point_segment(b, c, d),
                       _point_segment(c, a, b), _point_segment(d, a, b))
    return best


# --- reading the board ---------------------------------------------------------------------------

def _numbers(node, key):
    found = _items(node, key)
    return [float(v) for v in found[0][1:] if isinstance(v, str) and _is_number(v)] if found else []


def _is_number(value):
    try:
        float(value)
    except ValueError:
        return False
    return True


def _place(at, x, y):
    a = math.radians(at[2])
    return at[0] + x * math.cos(a) + y * math.sin(a), at[1] - x * math.sin(a) + y * math.cos(a)


def _silk_side(layer):
    return {"F.SilkS": "Top", "F.Silkscreen": "Top", "B.SilkS": "Bottom", "B.Silkscreen": "Bottom"}.get(layer)


def _width(node, default):
    found = _numbers(node, "width") or [w for s in _items(node, "stroke") for w in _numbers(s, "width")]
    return found[0] if found else default


def _hidden(node):
    effects = _items(node, "effects")
    return "hide" in node or _field(node, "hide") == "yes" or any(
        "hide" in e or _field(e, "hide") == "yes" for e in effects)


def text_size(value, width, height, stroke):
    lines = value.split("\n")
    w = max(sum(NARROW.get(ch, 0.95) for ch in line) for line in lines) * width
    return w + stroke - 0.1 * width, height * (1 + 1.6 * (len(lines) - 1)) + stroke


def _make_text(owner, kind, value, side, x, y, angle, width, height, stroke, justify=(), face=""):
    w, h = text_size(value, width, height, stroke)
    shift_x = (w / 2 if "left" in justify else -w / 2 if "right" in justify else 0) * (-1 if "mirror" in justify else 1)
    shift_y = h / 2 if "top" in justify else -h / 2 if "bottom" in justify else 0
    cx, cy = _place((x, y, angle), shift_x, shift_y)
    return Text(owner, kind, value, side, cx, cy, angle % 180, width, height, stroke, rect(cx, cy, w, h, angle), face)


def _read_text(node, kind, value, at, owner):
    side = _silk_side(_field(node, "layer"))
    if not side or _hidden(node) or not value.strip():
        return None
    pos = _numbers(node, "at") + [0, 0, 0]
    font = (_items(_items(node, "effects")[0], "font") if _items(node, "effects") else []) or [["font"]]
    size = _numbers(font[0], "size") or [1.0, 1.0]
    stroke = (_numbers(font[0], "thickness") or [0.15 * size[0]])[0]
    justify = next((j for e in _items(node, "effects") for j in _items(e, "justify")), [])
    x, y = _place(at, pos[0], pos[1]) if at else (pos[0], pos[1])
    style = [_field(font[0], "face")] + [k for k in ("bold", "italic") if k in font[0] or _field(font[0], k) == "yes"]
    style += ["knockout"] if any("knockout" in layer for layer in _items(node, "layer")) else []
    return _make_text(owner, kind, value, side, x, y, pos[2], size[1], size[0], stroke, justify, " ".join(s for s in style if s))


def _shape(node):
    """Segments of a graphic item in its own coordinates."""
    kind = node[0].split("_")[-1]
    start, end = _numbers(node, "start"), _numbers(node, "end")
    if kind == "line" and start and end:
        return [[tuple(start), tuple(end)]]
    if kind == "rect" and start and end:
        corners = [(start[0], start[1]), (end[0], start[1]), (end[0], end[1]), (start[0], end[1])]
        return [list(e) for e in _edges(corners)]
    if kind == "circle" and _numbers(node, "center") and end:
        cx, cy = _numbers(node, "center")
        r = math.hypot(end[0] - cx, end[1] - cy)
        ring = [(cx + r * math.cos(i * math.pi / 8), cy + r * math.sin(i * math.pi / 8)) for i in range(16)]
        return [list(e) for e in _edges(ring)]
    if kind == "arc" and start and end and _numbers(node, "mid"):
        mid = tuple(_numbers(node, "mid"))
        return [[tuple(start), mid], [mid, tuple(end)]]
    if kind == "poly" and _items(node, "pts"):
        points = [tuple(float(v) for v in xy[1:3]) for xy in _items(_items(node, "pts")[0], "xy")]
        return [list(e) for e in _edges(points)] if len(points) > 2 else []
    return []


def read_board(path):
    """Return (parts, texts, Board) of a .kicad_pcb."""
    tree = _sexpr(path.read_text(encoding="utf-8-sig"))
    if not tree or not isinstance(tree[0], list) or tree[0][0] != "kicad_pcb":
        raise ValueError(f"{path.name}: give a KiCad board file (.kicad_pcb).")
    board = tree[0]
    parts, texts, info = [], [], Board([], [], [])
    for fp in _items(board, "footprint") + _items(board, "module"):
        at = (_numbers(fp, "at") + [0, 0, 0])[:3]
        side = "Bottom" if _field(fp, "layer") == "B.Cu" else "Top"
        properties = {p[1]: p for p in _items(fp, "property") if len(p) > 2}
        ref = properties["Reference"][2] if "Reference" in properties else next(
            (t[2] for t in _items(fp, "fp_text") if t[1] == "reference"), "?")
        part = Part(ref, side, at[2])
        for node in _items(fp, "property"):
            if len(node) > 2 and isinstance(node[2], str):
                texts.append(_read_text(node, "ref" if node[1] == "Reference" else "text", node[2], at, part))
        for node in _items(fp, "fp_text"):
            is_ref = node[1] == "reference" or node[2] in ("${REFERENCE}", "%R")
            texts.append(_read_text(node, "ref" if is_ref else "text", ref if is_ref else node[2], at, part))
        points = {"CrtYd": [], "Fab": []}
        for node in fp:
            if not isinstance(node, list) or not str(node[0]).startswith("fp_") or node[0].startswith("fp_text"):
                continue
            layer = _field(node, "layer")
            segments = _shape(node)
            if layer == "Edge.Cuts":
                info.edge.extend([_place(at, *p) for p in segment] for segment in segments)
            if _silk_side(layer):
                width = _width(node, 0.12)
                for segment in segments:
                    part.lines.append((_silk_side(layer), [_place(at, *p) for p in segment], width))
            for name in points:
                if layer.endswith(name) or (name == "CrtYd" and layer.endswith("Courtyard")):
                    points[name] += [p for segment in segments for p in segment]
        for pad in _items(fp, "pad"):
            pos, size = _numbers(pad, "at") + [0, 0, 0], _numbers(pad, "size") + [0, 0]
            x, y = _place(at, pos[0], pos[1])
            layers = " ".join(v for v in (_items(pad, "layers") or [[""]])[0][1:])
            for name, key in (("Top", "F."), ("Bottom", "B.")):
                if "*." in layers or key + "Cu" in layers or key + "Mask" in layers:
                    part.pads.append((name, rect(x, y, size[0], size[1], pos[2])))
        shape, shrink = (points["Fab"], 0) if points["Fab"] else (points["CrtYd"], 0.25)
        if shape:
            x0, y0, x1, y1 = bounds(shape)
            corners = [(x0 + shrink, y0 + shrink), (x1 - shrink, y0 + shrink), (x1 - shrink, y1 - shrink), (x0 + shrink, y1 - shrink)]
            if x1 - x0 > 2 * shrink and y1 - y0 > 2 * shrink:
                part.body = [_place(at, *p) for p in corners]
        around = [p for s, poly in part.pads if s == side for p in poly] + (part.body or [])
        around += [p for s, segment, _ in part.lines if s == side for p in segment]
        part.box = bounds(around) if around else (at[0], at[1], at[0], at[1])
        parts.append(part)
    for node in _items(board, "gr_text"):
        texts.append(_read_text(node, "text", node[1], None, None))
    for node in board:
        if isinstance(node, list) and str(node[0]).startswith("gr_") and node[0] != "gr_text":
            layer, side = _field(node, "layer"), _silk_side(_field(node, "layer"))
            if side:
                info.lines.extend((side, segment, _width(node, 0.12)) for segment in _shape(node))
            elif layer == "Edge.Cuts":
                info.edge.extend(_shape(node))
            elif layer in ("F.Mask", "B.Mask"):
                filled = node[0] == "gr_poly" or _field(node, "fill") in ("yes", "solid")
                info.openings.append(("Top" if layer == "F.Mask" else "Bottom", _shape(node), _width(node, 0), filled))
    for zone in _items(board, "zone"):
        names = [_field(zone, "layer")] + [v for n in _items(zone, "layers") for v in n[1:]]
        for name, side in (("F.Mask", "Top"), ("B.Mask", "Bottom")):
            if name in names or "*.Mask" in names:
                for poly in _items(zone, "filled_polygon") or _items(zone, "polygon"):
                    if not _field(poly, "layer") or _field(poly, "layer") == name:
                        info.openings.append((side, _shape(["gr_poly", *poly[1:]]), 0, True))
    return parts, [t for t in texts if t], info


# --- checks --------------------------------------------------------------------------------------

def _box_distance(x, y, box):
    return math.hypot(max(box[0] - x, 0, x - box[2]), max(box[1] - y, 0, y - box[3]))


def _stacked(part, over):
    """True if `part` sits under `over` on purpose, e.g. small parts below a socketed module."""
    if part is None or part is over or not over.body:
        return False
    center = ((part.box[0] + part.box[2]) / 2, (part.box[1] + part.box[3]) / 2)
    return _inside(center, over.body)


def _within(point, segments):
    """Even-odd test: is the point inside the closed outline made of these segments (any order)?"""
    x, y = point
    return sum(1 for a, b in segments if (a[1] > y) != (b[1] > y)
               and x < a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1])) % 2 == 1


def _board_problems(text, info):
    found = []
    if info.edge and (any(distance(text.poly, e, CLEARANCE) < CLEARANCE for e in info.edge)
                      or not _within((text.x, text.y), info.edge)):
        found.append("at or over the board edge")
    for side, segments, width, filled in info.openings:
        reach = width / 2 + CLEARANCE
        if side == text.side and (any(distance(text.poly, e, reach) < reach for e in segments)
                                  or filled and _within((text.x, text.y), segments)):
            found.append("on open solder mask (bare copper)")
            break
    return found


def _tilt(angle):
    return min(angle % 90, 90 - angle % 90)


def text_problems(text, parts, texts, info, inside=False):
    """Reasons why this text is hard to read where it is."""
    found = _board_problems(text, info)
    stroke = []
    for part in parts:
        own = part is text.owner
        name = "its own" if own else f"{part.ref}"
        if any(s == text.side and distance(text.poly, p, CLEARANCE) < CLEARANCE - 1e-6 for s, p in part.pads):
            found.append(f"on {name} pads")
        hidden = part.body and part.side == text.side and distance(text.poly, part.body, 0) <= 0
        if hidden and not (own and (inside or text.kind != "ref")) and not _stacked(text.owner, part):
            found.append(f"under {name} body")
        stroke += [(s, seg, w, name) for s, seg, w in part.lines]
    for side, segment, width, name in stroke + [(s, seg, w, "board") for s, seg, w in info.lines]:
        if side == text.side and distance(text.poly, segment, width / 2) < width / 2:
            found.append(f"on {name} silk line")
    for other in texts:
        if other is not text and other.side == text.side and distance(text.poly, other.poly, TEXT_GAP) < TEXT_GAP:
            found.append(f"on text {other.value!r}")
    if text.kind == "ref" and text.owner:
        own = _box_distance(text.x, text.y, text.owner.box)
        near = [(d, p.ref) for p in parts if p is not text.owner and p.side == text.owner.side and not _stacked(text.owner, p)
                for d in [_box_distance(text.x, text.y, p.box)] if d < own - 0.05]
        if near:
            found.append(f"closer to {min(near)[1]}, reads as its name")
        if _tilt(text.angle) > 0.5 and _tilt(text.angle - text.owner.angle) > 0.5:  # along a tilted part is fine
            found.append(f"angle {text.angle:g}° (use 0° or 90°)")
    return list(dict.fromkeys(found))


def _candidates(text, order, gap=0.2):
    x0, y0, x1, y1 = text.owner.box
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    w, h = text_size(text.value, text.w, text.h, text.stroke)
    for angle, tw, th in ((0, w, h), (90, h, w)):
        for slide in (0, 0.5, -0.5, 1, -1):
            for side in order:
                if side in ("above", "below"):
                    sign = -1 if side == "above" else 1
                    yield side, angle, cx + slide * tw / 2, (y0 if sign < 0 else y1) + sign * (th / 2 + gap)
                else:
                    sign = -1 if side == "left" else 1
                    yield side, angle, (x0 if sign < 0 else x1) + sign * (tw / 2 + gap), cy + slide * th / 2


def _nearby(items, box, reach, get):
    return [i for i in items if not (get(i)[0] > box[2] + reach or get(i)[2] < box[0] - reach
                                     or get(i)[1] > box[3] + reach or get(i)[3] < box[1] - reach)]


def check(path, order=SIDES, inside=False):
    """Return (problems, number of texts, notes); a problem is (text, side, reasons, suggestion or None, kind)."""
    parts, texts, info = read_board(path)
    bad = [(t, r) for t in texts for r in [text_problems(t, parts, texts, info, inside)] if r]
    moved = {id(t) for t, _ in bad if t.kind == "ref" and t.owner}
    placed = [t for t in texts if id(t) not in moved]  # good texts stay; bad ones get a new place one by one
    results = []
    # parts with the least free room first
    for text, reasons in sorted(bad, key=lambda b: -sum(1 for p in parts if b[0].owner and _box_distance(
            *[(b[0].owner.box[i] + b[0].owner.box[i + 2]) / 2 for i in (0, 1)], p.box) < 3)):
        spot = None
        if id(text) in moved:
            reach = 2 * max(text_size(text.value, text.w, text.h, text.stroke)) + 2
            near_parts = _nearby(parts, text.owner.box, reach, lambda p: p.box)
            near_texts = _nearby(placed, text.owner.box, reach, lambda t: bounds(t.poly))
            for side, angle, x, y in _candidates(text, order):
                trial = _make_text(text.owner, "ref", text.value, text.side, x, y, angle, text.w, text.h, text.stroke)
                if not text_problems(trial, near_parts, near_texts, info, inside):
                    spot = (side, angle, round(x, 2), round(y, 2))
                    placed.append(trial)
                    break
            if not spot:
                placed.append(text)  # it stays for now, so keep the others off it
        results.append((text.value, text.side, reasons, spot, text.kind))
    notes = []
    styles = Counter((t.w, t.h, t.stroke) for t in texts if t.kind == "ref")
    if len(styles) > 1:
        notes.append("Designators have different sizes: " + ", ".join(
            f"{h:g}x{w:g}/{s:g} mm ({n})" for (w, h, s), n in styles.most_common(4)) + "; use one style.")
    inverted = {id(t) for t in texts if "knockout" in t.face.split()}
    faces = Counter(f for t in texts for f in [" ".join(
        w for w in t.face.split() if w != "knockout" and not (w == "bold" and id(t) in inverted and t.kind != "ref"))] if f)
    plain = sorted({t.value for t in texts if t.kind != "ref" and id(t) not in inverted and not t.value.startswith("${")})
    if plain:
        notes.append(f"{len(plain)} labels are not inverted: " + ", ".join(plain[:8]) + "; function labels (LED, button, connector, "
                     "rail, board name) are a filled box with the text cut out (LAY-30); notes, board code and signature may stay plain.")
    large = sorted({h for (w, h, s) in styles if h > STANDARD + 0.01})
    if large:
        notes.append(f"Designators are {large[-1]:g} mm high; the standard is {STANDARD} mm unless the manufacturer needs more (PCB-20).")
    if faces:
        notes.append("Not the EDA's own stroke font: " + ", ".join(f"{f} ({n})" for f, n in faces.most_common(4))
                     + "; set these texts back to the standard font (LAY-30).")
    tiny = sorted({t.value for t in texts if t.h < MIN_HEIGHT - 0.01})
    if tiny:
        notes.append(f"{len(tiny)} texts are lower than {MIN_HEIGHT} mm: " + ", ".join(tiny[:8]) + f"; the smallest allowed is {MIN_HEIGHT} mm (PCB-20).")
    results.sort(key=lambda r: (r[1] != "Top", r[4] != "ref", r[0]))
    return results, len(texts), notes
