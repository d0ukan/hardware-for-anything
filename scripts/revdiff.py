"""What changed between two revisions: netlist, BOM or KiCad board (REV-08, LAY-33).

Used by `projectctl.py diff <old> <new>`. Both files are only read. The kind is taken from the
file: a `.kicad_pcb` gives the placement changes, a CSV with a Designator column the BOM changes,
anything else is read as a netlist (KiCad, Protel or CSV, as for `pinmap`).
"""

import csv
import io
import math
import re

try:
    from pinmap import _field, _items, _sexpr, read_netlist
except ImportError:
    from scripts.pinmap import _field, _items, _sexpr, read_netlist

BOM_FIELDS = ("Comment", "Footprint", "MPN", "Manufacturer", "DNP")
AUTO_NET = re.compile(r"^(Net-\(|unconnected-|N\$|NetC|NetR|NetU|N\d)", re.I)
MOVE = 0.01  # mm


def _text(path):
    raw = path.read_bytes()
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def kind_of(path):
    if path.suffix.lower() == ".kicad_pcb":
        return "board"
    first = _text(path).lstrip().split("\n", 1)[0].lower()
    return "bom" if "designator" in first and path.suffix.lower() in (".csv", ".tsv", ".txt") else "netlist"


def _natural(ref):
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", ref)]


def _netlist(path):
    return {(r[0], r[1]): r[3] for r in read_netlist(path)}


def diff_netlist(old, new):
    a, b = _netlist(old), _netlist(new)
    parts_a, parts_b = {k[0] for k in a}, {k[0] for k in b}
    rows = [("part removed", ref, "") for ref in parts_a - parts_b] + [("part added", ref, "") for ref in parts_b - parts_a]
    renamed = {}
    for key in a.keys() & b.keys():
        if a[key] != b[key]:
            renamed.setdefault((a[key], b[key]), []).append(key)
    for (before, after), pins in renamed.items():
        whole = sum(1 for k, n in a.items() if n == before and k[0] in parts_b) == len(pins) \
            and sum(1 for k, n in b.items() if n == after and k[0] in parts_a) == len(pins)
        if whole and AUTO_NET.match(before) and AUTO_NET.match(after):
            continue  # an unnamed net that only got a new automatic name
        if whole:
            rows.append(("net renamed", before, f"now {after} ({len(pins)} pins)"))
        else:
            rows += [("pin moved", f"{ref}.{pin}", f"{before or 'open'} -> {after or 'open'}") for ref, pin in pins]
    for key in a.keys() ^ b.keys():
        if key[0] in parts_a and key[0] in parts_b:
            rows.append(("pin added" if key in b else "pin removed", f"{key[0]}.{key[1]}", (b if key in b else a)[key]))
    return rows


def _bom(path):
    text = _text(path)
    reader = csv.DictReader(io.StringIO(text), delimiter=max("\t;,", key=text.split("\n", 1)[0].count))
    parts = {}
    for row in reader:
        clean = {(k or "").strip(): (v or "").strip() for k, v in row.items()}
        for ref in re.split(r"[,\s]+", clean.get("Designator", "")):
            if ref:
                parts[ref] = clean
    if not parts:
        raise ValueError(f"No Designator rows found in {path.name}.")
    return parts


def diff_bom(old, new):
    a, b = _bom(old), _bom(new)
    rows = [("part removed", ref, a[ref].get("MPN") or a[ref].get("Comment", "")) for ref in a.keys() - b.keys()]
    rows += [("part added", ref, b[ref].get("MPN") or b[ref].get("Comment", "")) for ref in b.keys() - a.keys()]
    for ref in a.keys() & b.keys():
        for field in BOM_FIELDS:
            before, after = a[ref].get(field, ""), b[ref].get(field, "")
            if before != after:
                rows.append((f"{field} changed", ref, f"{before or '-'} -> {after or '-'}"))
    return rows


def _board(path):
    tree = _sexpr(_text(path))
    if not tree or tree[0][0] != "kicad_pcb":
        raise ValueError(f"{path.name}: give a KiCad board (.kicad_pcb).")
    parts = {}
    for footprint in _items(tree[0], "footprint") + _items(tree[0], "module"):
        ref = next((p[2] for p in _items(footprint, "property") if p[1] == "Reference"), None) or \
            next((t[2] for t in _items(footprint, "fp_text") if t[1] == "reference"), "?")
        at = [float(v) for v in (_items(footprint, "at") or [["at", 0, 0]])[0][1:4]] + [0.0]
        parts[ref] = (at[0], at[1], at[2] % 360, "Bottom" if _field(footprint, "layer") == "B.Cu" else "Top", str(footprint[1]))
    return parts


def diff_board(old, new):
    a, b = _board(old), _board(new)
    rows = [("part removed", ref, a[ref][4]) for ref in a.keys() - b.keys()] + [("part added", ref, b[ref][4]) for ref in b.keys() - a.keys()]
    for ref in a.keys() & b.keys():
        p, q = a[ref], b[ref]
        if p[4] != q[4]:
            rows.append(("footprint changed", ref, f"{p[4]} -> {q[4]}"))
        if p[3] != q[3]:
            rows.append(("side changed", ref, f"{p[3]} -> {q[3]}"))
        if math.dist(p[:2], q[:2]) > MOVE:
            rows.append(("moved", ref, f"{math.dist(p[:2], q[:2]):.2f} mm to {q[0]:g}, {q[1]:g}"))
        if abs(p[2] - q[2]) > 0.01:
            rows.append(("turned", ref, f"{p[2]:g}° -> {q[2]:g}°"))
    return rows


def diff(old, new):
    """Return (kind, rows); a row is (change, item, detail), sorted by change then item."""
    kind = kind_of(new)
    if kind_of(old) != kind:
        raise ValueError(f"{old.name} and {new.name} are not the same kind of file (netlist, BOM or board).")
    rows = {"board": diff_board, "bom": diff_bom, "netlist": diff_netlist}[kind](old, new)
    return kind, sorted(rows, key=lambda r: (r[0], _natural(r[1])))


def table(kind, old, new, rows):
    lines = [f"# {kind.capitalize()} changes: {old.name} -> {new.name}", "",
             "| Change | Item | Detail |", "| :-- | :-- | :-- |"]
    lines += [f"| {c} | {i} | {d} |" for c, i, d in rows] or ["| none | | |"]
    return "\n".join(lines) + "\n"
