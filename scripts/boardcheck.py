"""Two checks of a KiCad board against what it must do (LAY-15, LAY-29).

`check-current`: is every power trace wide enough, and are there enough vias, for the current it
carries (IPC-2221 formula for the allowed temperature rise). `check-netlist`: does the board
connect the same pins as the schematic netlist (KiCad, Protel or CSV netlist, read by pinmap).
Copper pours are judged by their narrowest place between a pad and the body of the pour, a grid
estimate. The board is only read; the EDA's own DRC stays the first check.
"""

import heapq
import math
import re
from collections import defaultdict
from fnmatch import fnmatchcase
from pathlib import Path

try:
    import impedance
    import lengthcheck
    from pinmap import _items, _sexpr, read_netlist
except ImportError:
    from scripts import impedance, lengthcheck
    from scripts.pinmap import _items, _sexpr, read_netlist

MIL2 = 6.4516e-4      # mm² in one square mil
PLATING = 0.02        # mm of copper in a via barrel
SHORT = 1.0           # mm; a narrower piece up to this length (a neck at a pad) is not judged
DEFAULT_RISE = 10.0   # °C
MAX_SHOWN = 30
GRID = 0.2            # mm; cell of the pour picture
MAX_CELLS = 250000
DECAP = 5.0           # mm from a supply pin to its nearest capacitor (LAY-25)
SUPPLY = re.compile(r"^\+|^V(CC|DD|IN|BAT|BUS|SYS|REF|PP|IO)|^[AD]VDD|^\d+V\d*|\dV\d", re.I)
FIDUCIAL = re.compile(r"(FID|FD)\d", re.I)
CHASSIS = re.compile(r"chassis|shield|earth|frame|(^|[/_])pe$", re.I)
RING_PITCH, RING_MIN = 3.0, 20.0  # stitching via spacing (GND-02); shortest copper that counts as a ring
RING_REACH, RING_SHELL, RING_GAP = 3.0, 5.0, 5.0  # ring copper / chassis pad this close to the board edge closes it; shortest opening named
NO_BODY = re.compile(r"testpoint|fiducial|mountinghole|solderjumper|nettie|logo|symbol", re.I)  # footprints that need no 3D model
RINGS = (0.2, 0.4, 0.6)  # mm outside a pad where the copper that joins it to the pour is counted


def capacity(width, thickness, rise, inner):
    """Current in A that a trace carries for a temperature rise (IPC-2221)."""
    return (0.024 if inner else 0.048) * rise ** 0.44 * (width * thickness / MIL2) ** 0.725


def width_for(current, thickness, rise, inner):
    return (current / ((0.024 if inner else 0.048) * rise ** 0.44)) ** (1 / 0.725) * MIL2 / thickness


def parse_currents(items, path=None):
    """{net pattern: amps} and the temperature rise from --net NAME=AMPS and an optional JSON file."""
    nets, rise = {}, None
    if path:
        data = impedance.load(path)
        rise = data.get("rise")
        nets.update(data.get("nets") or {})
    for item in items or ():
        name, sep, value = item.rpartition("=")
        try:
            nets[name.strip()] = float(value.replace("A", "").replace(",", "."))
        except ValueError:
            sep = ""
        if not sep or not name.strip():
            raise ValueError(f"--net needs NAME=AMPS, e.g. +5V=2.5; got {item!r}.")
    for name, amps in nets.items():
        if not (isinstance(amps, (int, float)) and not isinstance(amps, bool) and amps > 0):
            raise ValueError(f"Current of {name} must be a number of amperes above 0.")
    if not nets:
        raise ValueError('Give the currents: --net "+5V=2.5" (repeatable) or --currents file.json with {"nets": {"+5V": 2.5}}.')
    return nets, rise


def _tree(path):
    tree = _sexpr(Path(path).read_text(encoding="utf-8-sig"))
    if not tree or not isinstance(tree[0], list) or tree[0][0] != "kicad_pcb":
        raise ValueError(f"{Path(path).name}: give a KiCad board (.kicad_pcb).")
    return tree[0]


def _net_name(node, names):
    named = _items(node, "net_name")
    if named and len(named[0]) > 1:
        return named[0][1]
    found = _items(node, "net")
    if not found or len(found[0]) < 2:
        return ""
    return found[0][2] if len(found[0]) > 2 else names.get(found[0][1], found[0][1])


def check_current(path, currents, rise=None, record=None):
    """Return (rows, problems, notes); rows are (net, amps, layer, width, capacity, needed width)."""
    rise = rise or DEFAULT_RISE
    board, tree = lengthcheck.Board(path), _tree(path)
    names = {n[1]: n[2] for n in _items(tree, "net") if len(n) > 2}
    stack = (record or {}).get("layers") or board.stack
    copper = {layer["copper"]: layer["t"] for layer in stack if "copper" in layer}
    order = [layer["copper"] for layer in stack if "copper" in layer]
    notes = [] if copper else ["No stack-up: 0.035 mm copper outside and 0.0175 mm inside assumed. Give --stackup for the real values."]
    pours, drills = defaultdict(set), defaultdict(list)
    for zone in _items(tree, "zone"):
        for key in ("layer", "layers"):
            for found in _items(zone, key):
                pours[_net_name(zone, names)].update(found[1:])
    for via in _items(tree, "via"):
        drills[_net_name(via, names)].append(float((_items(via, "drill") or [[0, 0.3]])[0][1]))
    rows, problems, poured = [], [], set()
    for pattern, amps in currents.items():
        matched = [n for n in set(board.nets()) | set(pours) if n and (fnmatchcase(n, pattern) or fnmatchcase(n.rsplit("/", 1)[-1], pattern))]
        if not matched:
            notes.append(f"{pattern}: no such net on the board.")
        for net in sorted(matched):
            by_width = defaultdict(float)
            for layer, width, length, _, _ in board.tracks.get(net, ()):
                by_width[(layer, round(width, 4))] += length
            for layer in sorted({name for name, zones in board.zones.items() if any(z[0] == net for z in zones)}):
                ends = [x for x in _terminals(tree, names, net) if x[3] is None or layer in x[3]]
                necks = pour_neck([z[2] for z in board.zones[layer] if z[0] == net], ends)
                if not necks:
                    continue
                neck = necks[0]
                inner = bool(order) and layer not in (order[0], order[-1]) or (not order and layer not in ("F.Cu", "B.Cu"))
                thick = copper.get(layer, 0.0175 if inner else 0.035)
                can, need = capacity(neck[0], thick, rise, inner), width_for(amps, thick, rise, inner)
                rows.append((net, amps, f"{layer} pour", round(neck[0], 2), can, need))
                poured.add(net)
                if can < amps * 0.999:
                    where = f"where {neck[1]} joins it (thermal spokes)" if neck[3] else f"at x={neck[2][0]:.1f} y={neck[2][1]:.1f} on the way to {neck[1]}"
                    thin = sum(1 for n in necks if n[0] < need)
                    problems.append((f"{net} pour on {layer}", f"{thin} of {len(necks)} pads and vias reach it through less than {need:.2f} mm; "
                                     f"narrowest {neck[0]:.2f} mm {where}: about {can:.2f} A at {rise:g} °C rise, {amps:g} A needed",
                                     "widen it where the current flows (solid pad connection, wider neck or a second layer); "
                                     "an estimate: ways side by side and traces to the same pad are not added"))
            if not by_width and net not in poured:
                notes.append(f"{net}: no trace and no filled pour to judge; refill the zones or check it by hand.")
            for layer in sorted({layer for layer, _ in by_width}):
                inner = bool(order) and layer not in (order[0], order[-1]) or (not order and layer not in ("F.Cu", "B.Cu"))
                thick = copper.get(layer, 0.0175 if inner else 0.035)
                judged = [w for (lay, w), length in by_width.items() if lay == layer and length > SHORT] or \
                    [w for (lay, w), _ in by_width.items() if lay == layer]
                width, need = min(judged), width_for(amps, thick, rise, inner)
                can = capacity(width, thick, rise, inner)
                rows.append((net, amps, layer, width, can, need))
                if can < amps * 0.999:
                    pour = " A copper pour on this layer may carry part of it." if layer in pours.get(net, ()) else ""
                    problems.append((f"{net} on {layer}", f"{width:g} mm carries about {can:.2f} A at {rise:g} °C rise, {amps:g} A needed",
                                     f"widen to {need:.2f} mm or more, or use a copper pour (LAY-15).{pour}"))
            layers = {layer for layer, _ in by_width}
            if drills.get(net) and len(layers) > 1:
                drill = min(drills[net])
                each = capacity(math.pi * (drill + PLATING), PLATING, rise, False)
                need = math.ceil(amps / each - 1e-9)
                if len(drills[net]) < need:
                    problems.append((net, f"{len(drills[net])} vias of {drill:g} mm drill, each about {each:.2f} A; "
                                     f"{amps:g} A needs {need} at every layer change", f"add vias until each layer change has {need}"))
    return rows, problems, notes


def _terminals(tree, names, net):
    """Pads and vias of a net: (name, (x, y), radius, layers or None for every layer)."""
    found = []
    for footprint in _items(tree, "footprint") + _items(tree, "module"):
        at = _items(footprint, "at")[0]
        fx, fy, turn = float(at[1]), float(at[2]), math.radians(float(at[3])) if len(at) > 3 else 0.0
        ref = next((p[2] for p in _items(footprint, "property") if p[1] == "Reference"), None) or \
            next((x[2] for x in _items(footprint, "fp_text") if x[1] == "reference"), "?")
        for pad in _items(footprint, "pad"):
            if _net_name(pad, names) != net or not _items(pad, "size"):
                continue
            px, py = (float(v) for v in _items(pad, "at")[0][1:3])
            size = _items(pad, "size")[0]
            layers = (_items(pad, "layers") or [[0]])[0][1:]
            found.append((f"{ref}.{pad[1]}", (fx + px * math.cos(turn) + py * math.sin(turn), fy - px * math.sin(turn) + py * math.cos(turn)),
                          max(float(size[1]), float(size[2])) / 2, None if any("*" in x or "&" in x for x in layers) else layers))
    for via in _items(tree, "via"):
        if _net_name(via, names) == net:
            at = tuple(float(v) for v in _items(via, "at")[0][1:3])
            found.append((f"via x={at[0]:.2f} y={at[1]:.2f}", at, float((_items(via, "size") or [[0, 0.6]])[0][1]) / 2, None))
    return found


def pour_neck(polygons, terminals):
    """Narrowest copper from each pad or via to the body of a filled pour: [(mm, name, (x, y), by spokes)], narrowest first."""
    xs = [x for pts in polygons for x, _ in pts]
    ys = [y for pts in polygons for _, y in pts]
    if not xs:
        return []
    x0, y0, grid = min(xs), min(ys), GRID
    grid = max(grid, math.sqrt((max(xs) - x0) * (max(ys) - y0) / MAX_CELLS))
    nx, ny = int((max(xs) - x0) / grid) + 2, int((max(ys) - y0) / grid) + 2
    copper = [bytearray(nx) for _ in range(ny)]
    for pts in polygons:
        edges = [(a, b) for a, b in zip(pts, pts[1:] + pts[:1]) if a[1] != b[1]]
        for j in range(ny):
            y = y0 + (j + 0.5) * grid
            cuts = sorted(a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1]) for a, b in edges if (a[1] > y) != (b[1] > y))
            for left, right in zip(cuts[::2], cuts[1::2]):
                for i in range(max(0, math.ceil((left - x0) / grid - 0.5)), min(nx, int((right - x0) / grid - 0.5) + 1)):
                    copper[j][i] = 1

    def cell(x, y):
        i, j = int((x - x0) / grid), int((y - y0) / grid)
        return (i, j) if 0 <= i < nx and 0 <= j < ny else None
    joined = []
    for name, (x, y), radius, _ in terminals:
        widths = []
        for extra in RINGS:
            r = radius + extra
            count = max(16, int(2 * math.pi * r / (grid / 2)))
            hits = [cell(x + r * math.cos(2 * math.pi * k / count), y + r * math.sin(2 * math.pi * k / count)) for k in range(count)]
            widths.append(2 * math.pi * r * sum(1 for h in hits if h and copper[h[1]][h[0]]) / count)
        if min(widths) > 0:
            joined.append((name, (x, y), radius, min(widths)))
    if not joined:
        return []
    for _, (x, y), radius, _ in joined:  # close the pad cut-outs: the joint is judged by its ring
        reach = int((radius + 0.8) / grid) + 1
        ci, cj = int((x - x0) / grid), int((y - y0) / grid)
        for j in range(max(0, cj - reach), min(ny, cj + reach + 1)):
            for i in range(max(0, ci - reach), min(nx, ci + reach + 1)):
                if (i - ci) ** 2 + (j - cj) ** 2 <= reach * reach:
                    copper[j][i] = 1
    far = float(nx + ny)
    edge = [[far if c else 0.0 for c in row] for row in copper]
    for rows, cols, dj in ((range(ny), range(nx), -1), (range(ny - 1, -1, -1), range(nx - 1, -1, -1), 1)):
        for j in rows:
            for i in cols:
                if edge[j][i]:
                    best = edge[j][i]
                    for di, dj2, cost in ((dj, 0, 1.0), (0, dj, 1.0), (dj, dj, 1.414), (-dj, dj, 1.414)):
                        a, b = i + di, j + dj2
                        best = min(best, (edge[b][a] if 0 <= a < nx and 0 <= b < ny else 0.0) + cost)
                    edge[j][i] = best
    start = max(((edge[j][i], i, j) for j in range(ny) for i in range(nx)), key=lambda c: c[0])
    reach, heap = {}, [(-start[0], start[1], start[2], start[1], start[2])]
    while heap:  # widest way from the body of the pour to every cell
        value, i, j, wi, wj = heapq.heappop(heap)
        if (i, j) in reach:
            continue
        reach[(i, j)] = (-value, wi, wj)
        for a, b in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
            if 0 <= a < nx and 0 <= b < ny and edge[b][a] and (a, b) not in reach:
                narrow = edge[b][a] < -value
                heapq.heappush(heap, (-edge[b][a], a, b, a, b) if narrow else (value, a, b, wi, wj))
    necks = []
    for name, (x, y), _, ring in joined:
        got = reach.get(cell(x, y))
        if not got:
            continue  # another island of the pour
        body = max(grid, (2 * got[0] - 1) * grid)
        necks.append((ring, name, (x, y), True) if ring < body else
                     (body, name, (x0 + (got[1] + 0.5) * grid, y0 + (got[2] + 0.5) * grid), False))
    return sorted(necks, key=lambda n: n[0])


def _parts(tree, names):
    """[(reference, footprint name, [(pad, (x, y), net, through hole)])] of the board."""
    found = []
    for footprint in _items(tree, "footprint") + _items(tree, "module"):
        at = _items(footprint, "at")[0]
        fx, fy, turn = float(at[1]), float(at[2]), math.radians(float(at[3])) if len(at) > 3 else 0.0
        ref = next((p[2] for p in _items(footprint, "property") if p[1] == "Reference"), None) or \
            next((x[2] for x in _items(footprint, "fp_text") if x[1] == "reference"), "?")
        pads = []
        for pad in _items(footprint, "pad"):
            px, py = (float(v) for v in _items(pad, "at")[0][1:3])
            pads.append((pad[1], (fx + px * math.cos(turn) + py * math.sin(turn), fy - px * math.sin(turn) + py * math.cos(turn)),
                         _net_name(pad, names), len(pad) > 2 and pad[2] == "thru_hole"))
        found.append((ref, str(footprint[1]), pads))
    return found


def probe_points(path):
    """{net name without sheet path: test point, or a through-hole pin} for the bring-up plan."""
    tree = _tree(path)
    found = {}
    for ref, name, pads in _parts(tree, {n[1]: n[2] for n in _items(tree, "net") if len(n) > 2}):
        probe = bool(re.match(r"TP\d", ref)) or "testpoint" in name.lower().replace("_", "")
        for pad, _, net, through in pads:
            short = net.rsplit("/", 1)[-1]
            if short and (probe or through) and (probe or short not in found):
                found[short] = ref if probe else f"{ref}.{pad}"
    return found


def _to_segment(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = 0.0 if not (dx or dy) else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy)))
    return math.dist(p, (a[0] + t * dx, a[1] + t * dy))


def teardrops(path):
    """(teardrop count, via count) of a KiCad board (LAY-22)."""
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    return len(re.findall(r"\(teardrop\s*\(type|\$teardrop_", text)), len(re.findall(r"\(via\b", text))


def check_place(path, limit=None, need=(), edge=None):
    """Decoupling distance (LAY-25), test point coverage (LAY-06), 3D models (LAY-34): (rows, problems, notes)."""
    tree = _tree(path)
    limit = limit or DECAP
    sides, bare_parts = [], []
    for footprint in _items(tree, "footprint") + _items(tree, "module"):
        ref = next((p[2] for p in _items(footprint, "property") if p[1] == "Reference"), "?")
        pads = _items(footprint, "pad")
        kind = "smd" if any(len(p) > 2 and p[2] == "smd" for p in pads) and not any(len(p) > 2 and p[2] == "thru_hole" for p in pads) else "other"
        sides.append((ref, str(footprint[1]), (_items(footprint, "layer") or [[0, ""]])[0][1], kind))
        flags = [v for a in _items(footprint, "attr") for v in a[1:]]
        if pads and not _items(footprint, "model") and "board_only" not in flags and not FIDUCIAL.match(ref) \
                and not re.match(r"TP\d", ref) and not NO_BODY.search(str(footprint[1]).replace("_", "")):
            bare_parts.append(ref)
    parts = _parts(tree, {n[1]: n[2] for n in _items(tree, "net") if len(n) > 2})
    short = lambda net: net.rsplit("/", 1)[-1]
    ground = lambda net: bool(lengthcheck.GROUND.search(net))
    caps = defaultdict(list)  # supply net -> [(capacitor, pad position)]
    for ref, _, pads in parts:
        if re.match(r"C\d", ref) and len(pads) == 2 and any(ground(p[2]) for p in pads):
            for _, at, net, _ in pads:
                if net and not ground(net):
                    caps[net].append((ref, at))
    rows, problems, notes = [], [], []
    for ref, _, pads in sorted(parts):
        if not re.match(r"(U|IC)\d", ref):
            continue
        for pad, at, net, _ in pads:
            if not net or ground(net) or not (SUPPLY.search(short(net)) or any(fnmatchcase(short(net), n) for n in need)):
                continue
            if not caps.get(net):
                problems.append((f"{ref}.{pad} ({short(net)})", "no capacitor to ground on this net", "add the decoupling capacitor of this pin (SCH-04)"))
                continue
            name, where = min(caps[net], key=lambda c: math.dist(c[1], at))
            rows.append((f"{ref}.{pad}", short(net), name, math.dist(where, at)))
            if math.dist(where, at) > limit:
                problems.append((f"{ref}.{pad} ({short(net)})", f"nearest capacitor {name} is {math.dist(where, at):.1f} mm away",
                                 f"place its capacitor within {limit:g} mm of the pin, GND via beside it (LAY-25)"))
    if bare_parts:
        bare_parts.sort()
        problems.append((", ".join(bare_parts[:12]) + (f" and {len(bare_parts) - 12} more" if len(bare_parts) > 12 else ""),
                         "no 3D model", "add the checked model before the placement is shown (LAY-34, LAY-35)"))
    if edge:
        outline = [(a, b) for n in tree if isinstance(n, list) and str(n[0]).startswith("gr_") and n[0] != "gr_circle"
                   and any(v == "Edge.Cuts" for k in ("layer", "layers") for x in _items(n, k) for v in x[1:])
                   for pts in [_outline(n)] for a, b in zip(pts, pts[1:])]
        close, meant = [], []
        for ref, name, pads in parts:
            gap = min((_to_segment(at, a, b) for _, at, _, _ in pads for a, b in outline), default=None)
            if gap is not None and gap < edge and not FIDUCIAL.match(ref) and not NO_BODY.search(name.replace("_", "")):
                (meant if re.match(r"(J|P|CN|X|USB|ANT|SW|BT)\d", ref) else close).append((gap, ref))
        if close:
            close.sort()
            problems.append((", ".join(f"{ref} ({gap:.1f} mm)" for gap, ref in close[:12]) + (f" and {len(close) - 12} more" if len(close) > 12 else ""),
                             f"pad closer than {edge:g} mm to the board edge", "move it in, or use edge rails / a panel and record it (PCB-24, LAY-13)"))
        if meant:
            notes.append(f"At the edge on purpose (connector, switch, antenna)? {', '.join(ref for _, ref in sorted(meant)[:12])}. "
                         "Check them against the panel rails and V-cut (PCB-24).")
    probes, reach = defaultdict(list), set()
    for ref, name, pads in parts:
        for _, _, net, through in pads:
            if re.match(r"TP\d", ref) or "testpoint" in name.lower().replace("_", ""):
                probes[net].append(ref)
            elif through:
                reach.add(net)
    nets = {p[2] for _, _, pads in parts for p in pads if p[2] and not p[2].lower().startswith(("unconnected-", "no_connect", "nc-"))}
    must = sorted(n for n in nets if ground(n) or n in caps and SUPPLY.search(short(n)) or any(fnmatchcase(short(n), x) for x in need))
    for net in must:
        if not probes.get(net):
            hole = "; a through-hole pin of this net can be probed meanwhile" if net in reach else ""
            problems.append((short(net), "no test point" + hole, "add a test pad on this net (LAY-06, INT-58)"))
    bare = sorted(short(n) for n in nets if n not in probes and n not in reach and n not in must)
    notes.append(f"Test points on {sum(1 for n in nets if probes.get(n))} of {len(nets)} nets; {len(bare)} nets have neither a test point nor a through-hole pin"
                 + (f": {', '.join(bare[:12])}" + (" …" if len(bare) > 12 else "") if bare else "") + ". Make a net required with --need NAME.")
    for side, layer in (("Top", "F.Cu"), ("Bottom", "B.Cu")):
        smd = sum(1 for ref, _, layers, kind in sides if layer in layers and kind == "smd" and not FIDUCIAL.match(ref))
        marks = sum(1 for ref, name, layers, _ in sides if layer in layers and (FIDUCIAL.match(ref) or "fiducial" in name.lower()))
        if smd and marks < 3:
            notes.append(f"{side}: {smd} SMD parts, {marks} fiducials. Machine assembly wants 3 per assembled side unless the assembler "
                         "puts its own on the panel rails; ask (DFM-06).")
    return rows, problems, notes


def _outline(node):
    """Corner points of a segment, line, rectangle, arc or polygon node."""
    xy = lambda key: [(float(n[1]), float(n[2])) for n in _items(node, key)]
    if node[0] in ("gr_rect", "fp_rect") and xy("start") and xy("end"):
        (x0, y0), (x1, y1) = xy("start")[0], xy("end")[0]
        return [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
    pts = [(float(p[1]), float(p[2])) for group in _items(node, "pts") for p in _items(group, "xy")]
    if not pts:
        for outline in _items(node, "polygon"):
            pts += _outline(outline)
    return pts + pts[:1] if pts else xy("start") + xy("mid") + xy("end")


def check_ring(path):
    """Stitching vias (GND-02) and openings (GND-01) of a chassis ring: [(where, what, fix)].

    The ring is the copper of a chassis net, or else long solder mask openings drawn on the board.
    """
    tree = _tree(path)
    names = {n[1]: n[2] for n in _items(tree, "net") if len(n) > 2}
    short = lambda node: _net_name(node, names).rsplit("/", 1)[-1]
    layers = lambda node: [v for key in ("layer", "layers") for n in _items(node, key) for v in n[1:]]
    copper = [_outline(n) for key in ("segment", "arc", "zone") for n in _items(tree, key)
              if CHASSIS.search(short(n)) and any(v.endswith(".Cu") for v in layers(n))]
    on_net = bool(copper)
    if not on_net:
        copper = [_outline(n) for n in tree if isinstance(n, list) and (str(n[0]).startswith("gr_") or n[0] == "zone")
                  and n[0] != "gr_text" and any(v.endswith(".Mask") for v in layers(n))]
    samples = []
    for pts in copper:
        for a, b in zip(pts, pts[1:]):
            steps = max(1, int(math.dist(a, b)))
            samples += [(a[0] + (b[0] - a[0]) * i / steps, a[1] + (b[1] - a[1]) * i / steps) for i in range(steps)]
    if len(samples) < RING_MIN:
        return []
    vias = [(float(a[1]), float(a[2])) for v in _items(tree, "via") if not on_net or CHASSIS.search(short(v)) for a in _items(v, "at")]
    if on_net:
        vias += [at for _, _, pads in _parts(tree, names) for _, at, net, through in pads if through and CHASSIS.search(net.rsplit("/", 1)[-1])]
    limit = 2 * RING_PITCH
    far = [p for p in samples if all(math.dist(p, v) > limit for v in vias)]
    what = "chassis net" if on_net else "open solder mask"
    found = [(f"ring ({what}) at {far[0][0]:.1f}, {far[0][1]:.1f}",
              f"about {len(far)} of {len(samples)} mm have no stitching via within {limit:g} mm ({len(vias)} vias found)",
              f"add stitching vias every {RING_PITCH:g} mm along the ring (GND-02)")] if far else []
    edge = [_outline(n) for n in tree if isinstance(n, list) and str(n[0]).startswith("gr_") and n[0] != "gr_circle"
            and "Edge.Cuts" in layers(n)]
    boxes = []  # keepout areas (antenna): no ring is expected there
    for zone in _items(tree, "zone"):
        pts = _outline(zone) if _items(zone, "keepout") else []
        if pts:
            boxes.append((min(p[0] for p in pts) - 2, min(p[1] for p in pts) - 2, max(p[0] for p in pts) + 2, max(p[1] for p in pts) + 2))
    # a connector shell or mounting pad on the chassis net carries the ring across its place
    shell = [at for _, _, pads in _parts(tree, names) for _, at, net, _ in pads if CHASSIS.search(net.rsplit("/", 1)[-1])] if on_net else []
    bare = []  # outline points with no ring copper near them, one per mm
    for pts in edge:
        for a, b in zip(pts, pts[1:]):
            steps = max(1, int(math.dist(a, b)))
            for i in range(steps + 1):
                p = (a[0] + (b[0] - a[0]) * i / steps, a[1] + (b[1] - a[1]) * i / steps)
                if not any(k[0] <= p[0] <= k[2] and k[1] <= p[1] <= k[3] for k in boxes) \
                        and all(math.dist(p, s) > RING_REACH for s in samples) and all(math.dist(p, s) > RING_SHELL for s in shell):
                    bare.append(p)
    while bare:  # neighbouring points make one opening, whatever the order of the outline pieces
        group, rest = [bare[0]], bare[1:]
        grown = True
        while grown:
            near = [p for p in rest if any(math.dist(p, g) <= 1.5 for g in group[-40:])]
            grown = bool(near)
            group += near
            rest = [p for p in rest if p not in near]
        bare = rest
        size = len(set((round(x), round(y)) for x, y in group))
        if size >= RING_GAP:
            xs, ys = [g[0] for g in group], [g[1] for g in group]
            found.append((f"ring, board edge from {min(xs):.1f}, {min(ys):.1f} to {max(xs):.1f}, {max(ys):.1f}", f"open for about {size} mm",
                          "take the ring round this corner or notch, join it to the connector shell pads there, "
                          "or record why it is open (antenna keepout, approved isolation; GND-01)"))
    return found


def board_pads(path):
    """{reference: {pad number: set of net names}} of every footprint; '' means not connected."""
    tree = _tree(path)
    names = {n[1]: n[2] for n in _items(tree, "net") if len(n) > 2}
    found = {}
    for footprint in _items(tree, "footprint") + _items(tree, "module"):
        ref = next((p[2] for p in _items(footprint, "property") if p[1] == "Reference"), None) or \
            next((t[2] for t in _items(footprint, "fp_text") if t[1] == "reference"), "")
        pads = found.setdefault(ref, {})
        for pad in _items(footprint, "pad"):
            pads.setdefault(pad[1], set()).add(_net_name(pad, names))
    return found


def _free(net):
    return not net or net.lower().startswith(("unconnected-", "no_connect", "nc-"))


def check_netlist(netlist, board):
    """Return (problems, counts): pins the board connects differently from the schematic netlist."""
    rows = read_netlist(Path(netlist))
    pads = board_pads(board)
    problems = []
    schematic = defaultdict(set)
    for ref, pin, _, net, *_ in rows:
        schematic[ref].add(pin)
    missing = sorted(set(schematic) - set(pads))
    if missing:
        problems.append((", ".join(missing[:12]) + (f" and {len(missing) - 12} more" if len(missing) > 12 else ""),
                         "in the schematic, not on the board", "update the board from the schematic"))
    extra = sorted(ref for ref, found in pads.items() if ref not in schematic and not ref.startswith(("#", "REF**")) and
                   any(not _free(n) for nets in found.values() for n in nets))
    if extra:
        problems.append((", ".join(extra[:12]) + (f" and {len(extra) - 12} more" if len(extra) > 12 else ""),
                         "on the board with connections, not in the schematic", "remove them or add them to the schematic"))
    on_board, by_board = defaultdict(lambda: defaultdict(list)), defaultdict(lambda: defaultdict(list))
    for ref, pin, _, net, *_ in rows:
        if ref not in pads:
            continue
        if pin not in pads[ref]:
            problems.append((f"{ref} pin {pin}", "the footprint has no pad with this number", "fix the footprint or the symbol pin number"))
            continue
        for found in pads[ref][pin]:
            if _free(net) and _free(found):
                continue
            on_board[net]["" if _free(found) else found].append(f"{ref}.{pin}")
            if not _free(found):
                by_board[found]["" if _free(net) else net].append(f"{ref}.{pin}")
    for net, found in sorted(on_board.items()):
        if _free(net):
            continue
        if "" in found:
            problems.append((f"net {net}", f"not connected on the board: {', '.join(found[''][:6])}", "update the board from the schematic and route it"))
        real = {k: v for k, v in found.items() if k}
        if len(real) > 1:
            parts = "; ".join(f"{', '.join(v[:4])} on {k}" for k, v in sorted(real.items()))
            problems.append((f"net {net}", f"split into {len(real)} nets on the board: {parts}", "update the board from the schematic"))
    for net, found in sorted(by_board.items()):
        real = {k: v for k, v in found.items() if k}
        if len(real) > 1:
            problems.append((f"board net {net}", f"joins schematic nets {', '.join(sorted(real))}", "a short: update the board from the schematic"))
        if "" in found:
            problems.append((f"board net {net}", f"connects pins the schematic leaves open: {', '.join(found[''][:6])}",
                             "update the board from the schematic"))
    return problems, (len(schematic), len(rows), len(on_board))
