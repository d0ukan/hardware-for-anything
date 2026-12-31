"""Wandering traces and ragged copper shapes on a KiCad board (LAY-23, GND-08).

Used by `projectctl.py check-route`. For every routed net without a pour it compares the routed
length with the shortest tree that joins its pads, and counts the bends. For every pour it looks at
the outline that was drawn: corners, edges off the 45° grid, and how ragged it is. These are
estimates that point at places to look at; the render and DRC stay the judge. The board is only read.
"""

import fnmatch
import math
from collections import defaultdict

try:
    from boardcheck import CHASSIS, _items, _net_name, _tree
except ImportError:
    from scripts.boardcheck import CHASSIS, _items, _net_name, _tree

RATIO = 1.5        # routed length / direct length (LAY-23)
MIN_EXTRA = 3.0    # mm of extra length before a net is named
MIN_LENGTH = 5.0   # mm; shorter nets are not judged
BENDS = (8, 4.0)   # at least this many bends and this many per 10 mm: a staircase
JOG = 1.0          # mm; a shorter step between two parallel runs is a jog
MAX_PADS = 80
CORNERS = 24       # drawn outline corners of a pour
RAGGED = 1.5       # outline length / outline of its bounding box
SHOWN = 30
PAIR = ("_p", "_n", "+", "-", "_dp", "_dn", "_dm")


def _xy(node, key):
    found = _items(node, key)
    return (float(found[0][1]), float(found[0][2])) if found else None


def _pads(tree, names):
    nets = defaultdict(list)
    for footprint in _items(tree, "footprint") + _items(tree, "module"):
        at = _items(footprint, "at")[0]
        fx, fy, turn = float(at[1]), float(at[2]), math.radians(float(at[3])) if len(at) > 3 else 0.0
        for pad in _items(footprint, "pad"):
            net, pos = _net_name(pad, names), _xy(pad, "at")
            if net and pos:
                nets[net].append((fx + pos[0] * math.cos(turn) + pos[1] * math.sin(turn), fy - pos[0] * math.sin(turn) + pos[1] * math.cos(turn)))
    return nets


def _tree_length(points):
    """Length of the shortest tree joining the points (Prim)."""
    points = list(dict.fromkeys((round(x, 3), round(y, 3)) for x, y in points))
    if len(points) < 2:
        return 0.0
    best = {p: math.dist(p, points[0]) for p in points[1:]}
    total = 0.0
    while best:
        nearest = min(best, key=best.get)
        total += best.pop(nearest)
        for p in best:
            best[p] = min(best[p], math.dist(p, nearest))
    return total


def _turn(a, b):
    """Angle in degrees between going along a and then along b."""
    return abs(math.degrees(math.atan2(a[0] * b[1] - a[1] * b[0], a[0] * b[0] + a[1] * b[1])))


def _bends(segments):
    """(corners where exactly two pieces of one layer meet at an angle, short jogs in an otherwise straight run)."""
    ends = defaultdict(list)
    for index, (a, b, layer) in enumerate(segments):
        for here, there in ((a, b), (b, a)):
            ends[(round(here[0], 3), round(here[1], 3), layer)].append(((there[0] - here[0], there[1] - here[1]), index))
    bends = sum(1 for pieces in ends.values() if len(pieces) == 2 and all(math.hypot(*p[0]) > 1e-6 for p in pieces)
                and _turn((-pieces[0][0][0], -pieces[0][0][1]), pieces[1][0]) > 5)
    jogs = 0
    for index, (a, b, layer) in enumerate(segments):
        if not 1e-6 < math.dist(a, b) < JOG:
            continue
        sides = [[v for v, i in ends[(round(p[0], 3), round(p[1], 3), layer)] if i != index] for p in (a, b)]
        if len(sides[0]) == 1 and len(sides[1]) == 1 and all(math.hypot(*s[0]) >= JOG for s in sides):
            before, step, after = (-sides[0][0][0], -sides[0][0][1]), (b[0] - a[0], b[1] - a[1]), sides[1][0]
            jogs += _turn(before, after) < 10 and _turn(before, step) > 5
    return bends, jogs


def check(path, ratio=RATIO, skip=()):
    """Return (rows, problems, notes); a row is (net, routed mm, direct mm, bends, vias)."""
    tree = _tree(path)
    names = {n[1]: n[2] for n in _items(tree, "net") if len(n) > 2}
    pads = _pads(tree, names)
    tracks, lengths, vias = defaultdict(list), defaultdict(float), defaultdict(int)
    for node in _items(tree, "segment") + _items(tree, "arc"):
        net, a, b, mid = _net_name(node, names), _xy(node, "start"), _xy(node, "end"), _xy(node, "mid")
        if not net or not a or not b:
            continue
        layer = (_items(node, "layer") or [[0, ""]])[0][1]
        for p, q in ((a, mid), (mid, b)) if mid else ((a, b),):
            lengths[net] += math.dist(p, q)
        if not mid:
            tracks[net].append((a, b, layer))
    for via in _items(tree, "via"):
        vias[_net_name(via, names)] += 1
    poured = {_net_name(z, names) for z in _items(tree, "zone") if not _items(z, "keepout")}
    rows, problems, notes, pairs = [], [], [], 0
    for net, length in lengths.items():
        if net in poured or CHASSIS.search(net) or len(pads[net]) < 2 or len(pads[net]) > MAX_PADS or length < MIN_LENGTH \
                or any(fnmatch.fnmatchcase(net.lower(), s.lower()) for s in skip):
            continue
        if net.lower().endswith(PAIR):
            pairs += 1
            continue
        direct, (bends, jogs) = _tree_length(pads[net]), _bends(tracks[net])
        rows.append((net, length, direct, bends, vias[net]))
        if direct > 0 and length > ratio * direct and length - direct > MIN_EXTRA:
            problems.append((net, f"{length:.1f} mm routed for {direct:.1f} mm between its pads ({length / direct:.1f}×), "
                             f"{bends} bends, {vias[net]} vias", "route it straight through the free area, or move or turn the part (LAY-23)"))
        elif bends >= BENDS[0] and bends / length * 10 > BENDS[1]:
            problems.append((net, f"{bends} bends in {length:.1f} mm (a staircase)", "replace the steps with one straight or one 45° run (LAY-23)"))
        elif jogs:
            problems.append((net, f"{jogs} short jog{'s' if jogs > 1 else ''} (a step under {JOG:g} mm in a straight run)",
                             "make the run one line: shift the trace, the via or the neighbour (LAY-23)"))
    problems.sort(key=lambda p: p[0])
    rows.sort(key=lambda r: -(r[1] - r[2]))
    if pairs:
        notes.append(f"{pairs} pair nets (…_P/_N, …+/−) are left to check-length, where meanders are on purpose.")
    for zone in _items(tree, "zone"):
        if _items(zone, "keepout"):
            continue
        net = _net_name(zone, names) or "(no net)"
        layer = " ".join(str(v) for key in ("layer", "layers") for found in _items(zone, key) for v in found[1:])
        for polygon in _items(zone, "polygon"):
            points = [(float(xy[1]), float(xy[2])) for xy in _items(_items(polygon, "pts")[0], "xy")] if _items(polygon, "pts") else []
            if len(points) < 3:
                continue
            edges = [(points[i], points[(i + 1) % len(points)]) for i in range(len(points))]
            odd = sum(1 for a, b in edges if math.dist(a, b) > 0.5
                      and min(math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 45, 45 - math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 45) > 2)
            xs, ys = [p[0] for p in points], [p[1] for p in points]
            box = 2 * ((max(xs) - min(xs)) + (max(ys) - min(ys)))
            ragged = sum(math.dist(a, b) for a, b in edges) / box if box else 0.0
            faults = ([f"{len(points)} corners"] if len(points) > CORNERS else []) + ([f"{odd} edges off the 45° grid"] if odd else []) \
                + ([f"outline {ragged:.1f}× its bounding box"] if ragged > RAGGED else [])
            if faults:
                problems.append((f"pour {net} on {layer} at x={min(xs):.1f} y={min(ys):.1f}", ", ".join(faults),
                                 "redraw it as a simple shape with straight 45° / 90° edges (GND-08)"))
    return rows, problems, notes
