"""Two checks of a KiCad board against what it must do (LAY-15, LAY-29).

`check-current`: is every power trace wide enough, and are there enough vias, for the current it
carries (IPC-2221 formula for the allowed temperature rise). `check-netlist`: does the board
connect the same pins as the schematic netlist (KiCad, Protel or CSV netlist, read by pinmap).
The board is only read. Copper pours are not calculated; the EDA's own DRC stays the first check.
"""

import math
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
    rows, problems = [], []
    for pattern, amps in currents.items():
        matched = [n for n in set(board.nets()) | set(pours) if n and (fnmatchcase(n, pattern) or fnmatchcase(n.rsplit("/", 1)[-1], pattern))]
        if not matched:
            notes.append(f"{pattern}: no such net on the board.")
        for net in sorted(matched):
            by_width = defaultdict(float)
            for layer, width, length, _, _ in board.tracks.get(net, ()):
                by_width[(layer, round(width, 4))] += length
            if not by_width:
                notes.append(f"{net}: no trace, only copper pour or pads; not calculated.")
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
