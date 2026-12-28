"""Measured lengths, widths and gaps of controlled lines on a KiCad board (LAY-28, DIF-05, DIF-11).

Used by `projectctl.py check-length`. Reads the routed copper of a .kicad_pcb, finds differential
pairs by name (DIF-09) and the lines of the stack-up record, and reports for each: length with via
heights, delay, difference inside the pair against its limit, group matching, the width and gap
drawn on each layer against the record or against the target impedance, and the layer changes.
For lines of the record it also looks under the line: filled plane on the reference layer, no
split crossed, a return via beside each layer change and the via stub. The board is only read.
"""

import math
import re
from collections import Counter, defaultdict
from pathlib import Path

try:
    import impedance
    from pinmap import _items, _sexpr
except ImportError:
    from scripts import impedance
    from scripts.pinmap import _items, _sexpr

PAIR = re.compile(r"^(.*?)(_[PN]|[+-]|(?<=[0-9A-Z])[PN])$")
EXACT = 0.006        # mm; a drawn width or gap this close to the record is the same
STACK_TOL = 0.006    # mm; board file stack-up against the record
COUPLED = 1.6        # a piece is coupled when its gap is at most this times the usual gap
ARC_RADIUS = 3.0     # smallest arc radius of a curved line, in trace widths (RF-06)
CORNER = 2.0         # degrees; two straight pieces that meet at more than this make a corner
SAMPLE = 0.25        # mm between the points looked at under a line
OPEN = 1.0           # mm of a line that may lie over no plane (pad and via clearances)
OWN = 1.2            # mm around the line's own vias and ends that is not looked at
RETURN = 2.0         # mm from a layer change to the nearest return via
STUB = 3.0           # the stub of a via must resonate above this times the highest frequency
GROUND = re.compile(r"(^|/)[ADP]?GND|VSS|EARTH", re.I)


def _xy(node, key):
    return tuple(float(v) for v in _items(node, key)[0][1:3])


def _arc_length(a, m, b):
    ax, ay, mx, my, bx, by = *a, *m, *b
    d = 2 * (ax * (my - by) + mx * (by - ay) + bx * (ay - my))
    if abs(d) < 1e-12:
        return math.dist(a, b)
    ux = ((ax * ax + ay * ay) * (my - by) + (mx * mx + my * my) * (by - ay) + (bx * bx + by * by) * (ay - my)) / d
    uy = ((ax * ax + ay * ay) * (bx - mx) + (mx * mx + my * my) * (ax - bx) + (bx * bx + by * by) * (mx - ax)) / d
    r = math.dist((ux, uy), a)
    half = [2 * math.asin(min(1.0, math.dist(p, q) / (2 * r))) for p, q in ((a, m), (m, b))]
    return r * sum(half)


def _arc_radius(a, m, b):
    d = 2 * (a[0] * (m[1] - b[1]) + m[0] * (b[1] - a[1]) + b[0] * (a[1] - m[1]))
    if abs(d) < 1e-12:
        return math.inf
    sq = [p[0] ** 2 + p[1] ** 2 for p in (a, m, b)]
    ux = (sq[0] * (m[1] - b[1]) + sq[1] * (b[1] - a[1]) + sq[2] * (a[1] - m[1])) / d
    uy = (sq[0] * (b[0] - m[0]) + sq[1] * (a[0] - b[0]) + sq[2] * (m[0] - a[0])) / d
    return math.dist((ux, uy), a)


def corners(board, net):
    """(sharp corners [(x, y, degrees)], tight arcs [(x, y, radius, width)]) of a line that must curve."""
    curved = {(round(p[0], 3), round(p[1], 3)) for a, b, _, _ in board.arcs.get(net, ()) for p in (a, b)}
    ends = defaultdict(list)
    for layer, _, length, a, b in board.tracks[net]:
        if length > 1e-6 and not any(arc[0] == a and arc[1] == b for arc in board.arcs.get(net, ())):
            for here, there in ((a, b), (b, a)):
                ends[(layer, round(here[0], 3), round(here[1], 3))].append(math.atan2(there[1] - here[1], there[0] - here[0]))
    sharp = []
    for (layer, x, y), found in sorted(ends.items()):
        if len(found) == 2 and (x, y) not in curved:
            turn = 180 - abs(math.degrees((found[0] - found[1] + math.pi) % (2 * math.pi) - math.pi))
            if turn > CORNER:
                sharp.append((x, y, turn))
    tight = [(a[0], a[1], radius, width) for a, _, radius, width in board.arcs.get(net, ()) if radius < ARC_RADIUS * width - 1e-6]
    return sharp, tight


def _point_segment(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = dx * dx + dy * dy
    t = 0 if n == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / n))
    return math.dist(p, (a[0] + t * dx, a[1] + t * dy))


class Board:
    """Routed copper by net: tracks (layer, width, length, start, end) and vias (at, layers)."""

    def __init__(self, path):
        tree = _sexpr(Path(path).read_text(encoding="utf-8-sig"))
        if not tree or not isinstance(tree[0], list) or tree[0][0] != "kicad_pcb":
            raise ValueError(f"{Path(path).name}: give a KiCad board (.kicad_pcb).")
        tree = tree[0]
        names = {n[1]: n[2] for n in _items(tree, "net") if len(n) > 2}

        def net(node):
            found = _items(node, "net")
            return names.get(found[0][1], found[0][1]) if found and len(found[0]) > 1 else ""
        self.tracks, self.vias, self.arcs = defaultdict(list), defaultdict(list), defaultdict(list)
        for kind in ("segment", "arc"):
            for node in _items(tree, kind):
                a, b = _xy(node, "start"), _xy(node, "end")
                length = _arc_length(a, _xy(node, "mid"), b) if kind == "arc" else math.dist(a, b)
                self.tracks[net(node)].append((_items(node, "layer")[0][1], float(_items(node, "width")[0][1]), length, a, b))
                if kind == "arc":
                    self.arcs[net(node)].append((a, b, _arc_radius(a, _xy(node, "mid"), b), float(_items(node, "width")[0][1])))
        for node in _items(tree, "via"):
            self.vias[net(node)].append((_xy(node, "at"), _items(node, "layers")[0][1:]))
        self.stack = impedance.from_board(tree)
        self.zones, self.unfilled = defaultdict(list), set()
        for node in _items(tree, "zone"):
            if not net(node):
                continue
            filled = _items(node, "filled_polygon")
            for poly in filled:
                pts = [(float(p[1]), float(p[2])) for p in _items(_items(poly, "pts")[0], "xy")]
                if len(pts) > 2:
                    xs, ys = zip(*pts)
                    self.zones[_items(poly, "layer")[0][1]].append((net(node), (min(xs), min(ys), max(xs), max(ys)), pts))
            if not filled:
                self.unfilled |= {name for key in ("layer", "layers") for found in _items(node, key) for name in found[1:]}

    def nets(self):
        return [n for n in self.tracks if n]


def _inside(point, pts):
    x, y, hit = point[0], point[1], False
    for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            hit = not hit
    return hit


def _plane_at(board, layer, point):
    for name, box, pts in board.zones.get(layer, ()):
        if box[0] <= point[0] <= box[2] and box[1] <= point[1] <= box[3] and _inside(point, pts):
            return name
    return None


def under(board, net, layer, plane):
    """What lies on `plane` under the net's tracks on `layer`: (open mm, first open point, plane nets in order)."""
    ends = Counter((round(p[0], 3), round(p[1], 3)) for t in board.tracks[net] for p in t[3:5])
    skip = [at for at, _ in board.vias.get(net, ())] + [p for p, n in ends.items() if n == 1]
    missing, first, seen = 0.0, None, []
    for where, _, length, a, b in board.tracks[net]:
        if where != layer or length < 1e-6:
            continue
        steps = max(1, round(math.dist(a, b) / SAMPLE))
        for i in range(steps + 1):
            p = (a[0] + (b[0] - a[0]) * i / steps, a[1] + (b[1] - a[1]) * i / steps)
            if any(math.dist(p, q) < OWN for q in skip):
                continue
            name = _plane_at(board, plane, p)
            if name is None:
                missing += math.dist(a, b) / steps
                first = first or p
            elif not seen or seen[-1][0] != name:
                seen.append((name, p))
    return missing, first, seen


def reference(order, depth, layer):
    """Copper layers that can carry the return current of `layer`, nearest first."""
    i = order.index(layer)
    near = [order[j] for j in (i - 1, i + 1) if 0 <= j < len(order)]
    return sorted(near, key=lambda name: abs(depth[name] - depth[layer]))


def structure(board, net, depth, er=4.3, fmax=None):
    """Problems (what, fix) and notes of one controlled net: plane under it, return vias, via stubs."""
    order, problems, notes = sorted(depth, key=depth.get), [], []
    mine = {t[0] for t in board.tracks[net]}
    planes = Counter()
    for layer in sorted(mine & set(order)):
        best = None
        for plane in reference(order, depth, layer):
            if board.zones.get(plane):
                found = under(board, net, layer, plane)
                if best is None or found[0] < best[1][0]:
                    best = (plane, found)
        if best is None:
            near = reference(order, depth, layer)
            empty = bool(set(near) & board.unfilled)
            problems.append((f"no plane on {' or '.join(near)} under the line on {layer}" + ("; the zone there is not filled" if empty else ""),
                             ("refill all zones and save the board" if empty else "draw a ground plane there") + " (DIF-05)"))
            continue
        plane, (missing, first, seen) = best
        planes.update(name for name, _ in seen)
        if missing > OPEN:
            problems.append((f"{missing:.1f} mm on {layer} run over no copper of {plane}, first at x={first[0]:.2f} y={first[1]:.2f}",
                             "close the gap in the plane or move the line (DIF-05)"))
        if len({name for name, _ in seen}) > 1:
            name, p = seen[1]
            problems.append((f"on {layer} it crosses from the {seen[0][0]} plane to the {name} plane on {plane} at x={p[0]:.2f} y={p[1]:.2f}",
                             "keep the line over one plane; where it must cross, put a stitching capacitor beside it (LAY-17)"))
    back = planes.most_common(1)[0][0] if planes else None
    ground = [at for name, vias in board.vias.items() if name != net and (name == back or GROUND.search(name)) for at, _ in vias]
    far, stub = [], (0.0, None)
    for at, span in board.vias.get(net, ()):
        used = [depth[t[0]] for t in board.tracks[net] if t[0] in depth and min(math.dist(t[3], at), math.dist(t[4], at)) < 0.02]
        if len(set(used)) < 2:
            continue
        gap = min((math.dist(at, g) for g in ground), default=math.inf)
        if gap > RETURN:
            far.append((at, gap))
        ends = [depth[name] for name in span if name in depth]
        if len(ends) == 2:
            stub = max(stub, (max(min(used) - min(ends), max(ends) - max(used)), at), key=lambda s: s[0])
    if far:
        at, gap = max(far, key=lambda f: f[1])
        how = "none on the board" if math.isinf(gap) else f"nearest {gap:.1f} mm away"
        problems.append((f"{len(far)} layer changes without a return via within {RETURN:g} mm; x={at[0]:.2f} y={at[1]:.2f}: {how}",
                         "place a ground via beside each signal via (LAY-17)"))
    if stub[0] > 0.05:
        ghz = 299.79 / (4 * stub[0] * math.sqrt(er))
        text = f"via stub {stub[0]:.2f} mm at x={stub[1][0]:.2f} y={stub[1][1]:.2f} resonates near {ghz:.0f} GHz"
        if fmax and ghz < STUB * fmax:
            problems.append((f"{text}; the line carries {fmax:g} GHz", "change layers so that the via is used end to end, or back-drill / use a blind via"))
        elif not fmax:
            notes.append(f"{text}; fine while the signal stays below about {ghz / STUB:.0f} GHz (give \"fmax\" in the record to have it checked).")
    return problems, notes


def _heights(stack):
    """Depth of the middle of every copper layer, from the stack-up layers."""
    depth, found = 0.0, {}
    for layer in stack:
        if "copper" in layer:
            found[layer["copper"]] = depth + layer["t"] / 2
        depth += layer["t"]
    return found


def measure(board, net, depth):
    """(length with vias, {layer: (length, usual width)}, via count, via length) of one net."""
    by_layer, widths = Counter(), defaultdict(Counter)
    for layer, width, length, _, _ in board.tracks[net]:
        by_layer[layer] += length
        widths[layer][round(width, 4)] += length
    via_length = 0.0
    for at, _ in board.vias.get(net, ()):
        used = [depth[layer] for layer, _, _, a, b in board.tracks[net]
                if layer in depth and (math.dist(a, at) < 0.02 or math.dist(b, at) < 0.02)]
        via_length += max(used) - min(used) if len(used) > 1 else 0.0
    layers = {layer: (length, widths[layer].most_common(1)[0][0]) for layer, length in by_layer.items()}
    return sum(by_layer.values()) + via_length, layers, len(board.vias.get(net, ())), via_length


def pair_gap(board, a, b, layer):
    """(usual gap, coupled share of the length) between two nets on one layer."""
    mine = [t for t in board.tracks[a] if t[0] == layer]
    other = [t for t in board.tracks[b] if t[0] == layer]
    if not mine or not other:
        return None, 0.0
    gaps = []
    for _, width, length, p, q in mine:
        middle = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
        near = min(other, key=lambda t: _point_segment(middle, t[3], t[4]))
        gaps.append((_point_segment(middle, near[3], near[4]) - (width + near[1]) / 2, length))
    count = Counter()
    for gap, length in gaps:
        count[round(gap, 2)] += length
    usual = count.most_common(1)[0][0]
    total = sum(length for _, length in gaps) or 1.0
    return usual, sum(length for gap, length in gaps if gap <= max(usual, 0.05) * COUPLED) / total


def find_pairs(nets):
    """{base name: (positive net, negative net)} for nets named as a pair (DIF-09)."""
    sides = defaultdict(dict)
    for net in nets:
        match = PAIR.match(net)
        if match:
            sides[match[1] + ("_" if match[2].startswith("_") else "")]["PN"["N-".find(match[2][-1]) >= 0]] = net
    return {base.rstrip("_").rsplit("/", 1)[-1] or base: (found["P"], found["N"])
            for base, found in sides.items() if len(found) == 2}


def compare_stack(board, record):
    """Problems where the stack-up in the board file differs from the record."""
    if not board.stack:
        return [], ["The board file has no stack-up (Board Setup > Physical Stackup); via heights and the "
                    "stack-up comparison use the record only."]
    mine, theirs = [(("copper" in x), x["t"]) for x in board.stack], [(("copper" in x), x["t"]) for x in record["layers"]]
    if len(mine) != len(theirs) or any(a[0] != b[0] for a, b in zip(mine, theirs)):
        return [("stack-up", f"the board file has {sum(a for a, _ in mine)} copper layers in another order than the record",
                 "set Board Setup > Physical Stackup to the record")], []
    problems = []
    for i, (a, b, layer) in enumerate(zip(mine, theirs, record["layers"]), 1):
        if abs(a[1] - b[1]) > STACK_TOL:
            problems.append(("stack-up", f"layer {i} ({layer.get('copper') or layer.get('dielectric')}): the board file says "
                             f"{a[1]:g} mm, the record {b[1]:g} mm", "make them the same; the manufacturer's value counts"))
    return problems, []


def check(path, record=None):
    """Return (rows, problems, notes); rows are dicts for the pair table (DIF-11)."""
    board = Board(path)
    problems, notes = [], []
    if record:
        found, extra = compare_stack(board, record)
        problems += found
        notes += extra
    stack = (record or {}).get("layers") or board.stack
    depth = _heights(stack) if stack else {}
    if not depth:
        notes.append("No stack-up: via heights are not counted and widths are not checked. Give --stackup.")
    nets = board.nets()
    pairs = find_pairs(nets)
    in_pair = {net: base for base, both in pairs.items() for net in both}

    def delay(layers, line):
        if not (record and line):
            return None
        total = 0.0
        for layer, (length, width) in layers.items():
            if layer not in depth:
                return None
            model = impedance.layer_model(record, layer)
            kind = "single" if line["type"] == "diff" else line["type"]
            if kind == "gcpw" and model["inner"]:
                kind = "single"
            total += length * math.sqrt(impedance.line_z(model, kind, width, line.get("gap"))[1]) / impedance.C_MM_PS
        return total

    def geometry(name, line, layer, width, gap):
        """Compare what is drawn on one layer with the record."""
        if not (record and line) or layer not in depth:
            return ""
        model, use = impedance.layer_model(record, layer), (line.get("use") or {}).get(layer)
        if line.get("layers") and layer not in line["layers"] and not use:
            problems.append((name, f"runs on {layer}, which the record does not allow for {line['name']}",
                             f"route it on {', '.join(line['layers'])} or add the layer with its geometry"))
            return ""
        if use:
            wrong = [f"{what} {drawn:g} mm, record {want:g} mm" for what, drawn, want in
                     (("width", width, use["w"]), ("gap", gap, use.get("s"))) if want and drawn is not None and abs(drawn - want) > EXACT]
            if wrong:
                problems.append((f"{name} on {layer}", "; ".join(wrong), "use the recorded geometry (net class, DIF-04)"))
            return "as recorded" if not wrong else "differs"
        kind = line["type"]
        if kind == "gcpw" and model["inner"]:
            return ""
        gap = gap if kind == "diff" else line.get("gap")
        if not line.get("z") or (kind != "single" and not gap):
            return ""
        z = impedance.line_z(model, kind, width, gap)[0]
        tol = line.get("tol", impedance.DEFAULT_TOL)
        if abs(z - line["z"]) > line["z"] * tol / 100:
            want = impedance.width_for(model, kind, line["z"], gap)
            problems.append((f"{name} on {layer}", f"about {z:.0f} ohm with width {width:g} mm"
                             + (f" and gap {gap:g} mm" if kind != "single" else "")
                             + f"; target {line['z']:g} ohm ±{tol:g} %",
                             (f"about {want:.3f} mm wide on this layer; " if want else "") + "confirm with the manufacturer's calculator"))
        return f"≈{z:.0f} Ω"

    def curves(name, line, members):
        if (line or {}).get("bends") != "arc":
            return
        for net in members:
            sharp, tight = corners(board, net)
            if sharp:
                where = ", ".join(f"x={x:g} y={y:g} ({turn:.0f}°)" for x, y, turn in sharp[:3])
                problems.append((name, f"{len(sharp)} corners on a line that must curve: {where}" + (" …" if len(sharp) > 3 else ""),
                                 f"bend with arcs of radius {ARC_RADIUS:g}× the width or more (RF-06)"))
            if tight:
                x, y, radius, width = min(tight, key=lambda t: t[2])
                problems.append((name, f"{len(tight)} arcs tighter than {ARC_RADIUS:g}× the width; smallest radius {radius:.2f} mm at "
                                 f"x={x:g} y={y:g} for width {width:g} mm", f"use a radius of {ARC_RADIUS * width:.2f} mm or more (RF-06)"))

    ers = [x["er"] for x in stack or () if x.get("er")]

    def below(name, line, members):
        if not (line and depth):
            return
        for net in members:
            found, extra = structure(board, net, depth, sum(ers) / len(ers) if ers else 4.3, line.get("fmax"))
            problems.extend((f"{name} ({net.rsplit('/', 1)[-1]})" if len(members) > 1 else name, what, fix) for what, fix in found)
            notes.extend(f"{net.rsplit('/', 1)[-1]}: {text}" for text in extra)

    rows, groups = [], defaultdict(list)
    for base, (pos, neg) in sorted(pairs.items()):
        line = impedance.find_line(record, pos) if record else None
        a, b = measure(board, pos, depth), measure(board, neg, depth)
        curves(base, line, (pos, neg))
        below(base, line, (pos, neg))
        skew = abs(a[0] - b[0])
        limit = (line or {}).get("skew")
        shapes = []
        for layer in sorted(set(a[1]) | set(b[1])):
            width = (a[1].get(layer) or b[1].get(layer))[1]
            gap, coupled = pair_gap(board, pos, neg, layer)
            got = geometry(base, line, layer, width, gap)
            shapes.append(f"{layer} {width:g}/{gap:g}" + (f" {got}" if got else "") if gap is not None else f"{layer} {width:g}/one side only")
            apart = (1 - coupled) * a[1].get(layer, (0,))[0]
            if gap is not None and apart > 3 + 0.25 * a[1][layer][0]:  # breakouts at the pads may be apart
                problems.append((f"{base} on {layer}", f"{apart:.1f} mm of {a[1][layer][0]:.1f} mm do not run as a pair",
                                 "route the two lines together with the pair router (DIF-10)"))
            if layer in a[1] and layer in b[1] and abs(a[1][layer][1] - b[1][layer][1]) > EXACT:
                problems.append((f"{base} on {layer}", f"the two lines have different widths ({a[1][layer][1]:g} and {b[1][layer][1]:g} mm)",
                                 "use one width for the pair"))
        if set(a[1]) != set(b[1]) or a[2] != b[2]:
            problems.append((base, f"the two lines change layers differently ({a[2]} and {b[2]} vias)",
                             "place the vias as a symmetric pair (DIF-10)"))
        if limit is not None and skew > limit + 1e-6:
            short = pos if a[0] < b[0] else neg
            problems.append((base, f"length difference {skew:.3f} mm, limit {limit:g} mm",
                             f"add {skew:.3f} mm to {short} near the mismatch (DIF-10)"))
        da, db = delay(a[1], line), delay(b[1], line)
        rows.append({"name": base, "line": (line or {}).get("name", "—"), "target": (line or {}).get("z"), "kind": "pair",
                     "length": (a[0] + b[0]) / 2, "skew": skew, "limit": limit, "shape": "; ".join(shapes), "vias": max(a[2], b[2]),
                     "delay": (da + db) / 2 if da and db else None, "skew_ps": abs(da - db) if da and db else None})
        if line and "match" in line:
            groups[line["name"]].append((base, (a[0] + b[0]) / 2, (da + db) / 2 if da and db else None, line))
        if not line and record:
            notes.append(f"Pair {base} is not in the stack-up record: no target, no limit checked.")
    for net in sorted(nets):
        line = impedance.find_line(record, net) if record else None
        if net in in_pair or not line:
            continue
        if line["type"] == "diff":
            problems.append((net, f"belongs to {line['name']} but has no partner net",
                             "name both nets as a pair (+/-, _P/_N; DIF-09)"))
            continue
        total, layers, vias, _ = measure(board, net, depth)
        curves(net.rsplit("/", 1)[-1], line, (net,))
        below(net.rsplit("/", 1)[-1], line, (net,))
        shapes = []
        for layer, (_, width) in sorted(layers.items()):
            got = geometry(net.rsplit("/", 1)[-1], line, layer, width, line.get("gap"))
            shapes.append(f"{layer} {width:g}" + (f" {got}" if got else ""))
        d = delay(layers, line)
        rows.append({"name": net.rsplit("/", 1)[-1], "line": line["name"], "target": line.get("z"), "kind": line["type"],
                     "length": total, "skew": None, "limit": None, "shape": "; ".join(shapes), "vias": vias, "delay": d, "skew_ps": None})
        if "match" in line:
            groups[line["name"]].append((net.rsplit("/", 1)[-1], total, d, line))
    for name, members in groups.items():
        line = members[0][3]
        layers_differ = len({row["shape"].split(" ")[0] for row in rows if row["line"] == name}) > 1
        by_delay = layers_differ and all(m[2] for m in members)
        longest = max(members, key=lambda m: m[2] if by_delay else m[1])
        for member in members:
            if by_delay:  # LAY-28: other layers, other speed; compare delay and give the fix as a length
                missing = (longest[2] - member[2]) * member[1] / member[2]
            else:
                missing = longest[1] - member[1]
            if missing > line["match"] + 1e-6:
                problems.append((member[0], f"{missing:.2f} mm shorter than {longest[0]} in group {name}"
                                 + (" (by delay)" if by_delay else "") + f", limit {line['match']:g} mm",
                                 f"add about {missing:.2f} mm"))
    if record:
        for line in record.get("lines") or []:
            if not any(row["line"] == line["name"] for row in rows):
                notes.append(f"Line {line['name']}: no routed net matches {', '.join(line['nets'])}.")
    return rows, problems, notes


def table(rows):
    """The pair table of DIF-11 as Markdown."""
    def mm(value, digits=2):
        return "—" if value is None else f"{value:.{digits}f}"
    out = ["| Line | Class | Target | Layer width/gap (mm) | Length (mm) | Delay (ps) | Difference (mm) | Limit (mm) | Vias |",
           "| :--- | :--- | ---: | :--- | ---: | ---: | ---: | ---: | ---: |"]
    for row in rows:
        target = "—" if not row["target"] else f"{row['target']:g} Ω"
        out.append(f"| {row['name']} | {row['line']} | {target} | {row['shape']} | {mm(row['length'])} | {mm(row['delay'], 0)} | "
                   f"{mm(row['skew'], 3)} | {mm(row['limit'], 3)} | {row['vias']} |")
    return "\n".join(out) + "\n"
