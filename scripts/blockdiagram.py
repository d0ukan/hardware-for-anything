"""Block diagram in one fixed style for every project (INT-26, SCH-15).

Used by `projectctl.py block-diagram`. The AI writes only a short JSON list of blocks, power
links, rails and signals; this module does the layout, so every project looks the same:

  POWER band   source -> protection -> regulators -> rail pills, left to right
  SYSTEM band  main IC in the middle, blocks beside it, connectors at the outer edges

Blocks show the rails they use as small colored tags instead of many power arrows. Signal
arrows are always straight and horizontal, start and end on a block and carry a short label.
Anything that would break this (loose end, crossing, long text, too many blocks) is an error
with a hint, never a messy picture. Output: SVG, PNG (needs Pillow) and a native KiCad sheet.
"""

import base64
import json
import uuid
from collections import namedtuple
from html import escape
from pathlib import Path

try:
    from credit import COLOR as CREDIT_COLOR, CREDIT
except ImportError:
    from scripts.credit import COLOR as CREDIT_COLOR, CREDIT

INK, MUTED, PAPER = "#1F2937", "#5B6472", "#FFFFFF"
KINDS = {  # kind: (legend text, fill, border)
    "power": ("Power", "#FDE8E6", "#B42318"),
    "control": ("Control", "#E3EEFF", "#1D4ED8"),
    "comm": ("Communication", "#E2F5EA", "#15803D"),
    "rf": ("Wireless / RF", "#F1E8FD", "#7C3AED"),
    "sensor": ("Sensor / analog", "#FFF4D6", "#B7791F"),
    "storage": ("Memory / logic", "#EEF1F5", "#475467"),
    "electromech": ("Electromechanical", "#E2F6F8", "#0E7490"),
    "connector": ("Connector", None, "#1F2937"),
}
SIGNALS = {  # type: (legend text, color, line width, arrow on both ends by default)
    "bus": ("Data bus", "#1D4ED8", 0.5, True),
    "control": ("Control / GPIO", "#475467", 0.4, False),
    "analog": ("Analog", "#B7791F", 0.4, False),
    "rf": ("RF", "#7C3AED", 0.5, True),
}
POWER_LINE = ("#B42318", 0.7)
RAIL_COLORS = ("#B42318", "#C2410C", "#A21CAF", "#0F766E", "#4D7C0F", "#1E40AF", "#6D28D9", "#92400E")
LEFT_KINDS = ("sensor", "electromech")
NEEDS_RAIL = ("control", "comm", "rf", "sensor", "storage")
# Cap heights and sizes in mm; fixed, so text has the same size in every project.
NAME, SUB, LABEL, TAG = 2.2, 1.7, 1.7, 1.5
LIMITS = {"name": 20, "part": 24, "label": 20, "rail": 8}
MAX_BLOCKS = 20
PAGES = {"A4": (297, 210), "A3": (420, 297)}
MARGIN, HEAD = 12, 2.2
TITLE_BOX = (100, 25)
NARROW = "iljtfrI.,:;'|!()[] 1"

Box = namedtuple("Box", "x y w h")


def text_width(text, height, bold=False):
    """Width estimate that covers the KiCad stroke font, the widest of the fonts used."""
    return sum(0.6 if ch in NARROW else 1.15 if ch in "MWmw@%" else 0.95 for ch in text) * height * (1.06 if bold else 1)


# --- input ---------------------------------------------------------------------------------------

def load(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"{Path(path).name} is not valid JSON: {exc}") from exc
    problems = validate(data)
    if problems:
        raise ValueError("Block diagram not drawn:\n- " + "\n- ".join(problems))
    return data


def validate(data):
    """Problems in plain words; an empty list means it can be drawn."""
    if not isinstance(data, dict) or not isinstance(data.get("blocks"), dict) or not data["blocks"]:
        return ['"blocks" is missing: {"U1": {"name": "MCU", "part": "...", "kind": "control", "rails": ["3V3"]}}.']
    blocks, found = data["blocks"], []
    power, signals, rails = data.get("power", []), data.get("signals", []), data.get("rails", {})

    def too_long(text, limit, where):
        if len(str(text)) > LIMITS[limit]:
            found.append(f"{where}: {text!r} is longer than {LIMITS[limit]} characters; shorten it.")
    if len(blocks) > MAX_BLOCKS:
        found.append(f"{len(blocks)} blocks; at most {MAX_BLOCKS}. Join small parts or draw a second diagram.")
    for ref, block in blocks.items():
        if not block.get("name"):
            found.append(f"{ref}: name is missing (what it does, e.g. 'Buck 3.3 V').")
        if block.get("kind") not in KINDS:
            found.append(f"{ref}: kind must be one of {', '.join(KINDS)}.")
        if block.get("side") not in (None, "left", "right"):
            found.append(f"{ref}: side must be left or right.")
        too_long(block.get("name", ""), "name", ref)
        too_long(f"{ref} · {block.get('part', '')}", "part", ref)
        for rail in block.get("rails", []):
            if rail not in rails:
                found.append(f"{ref}: rail {rail!r} is not in \"rails\".")
        if block.get("kind") in NEEDS_RAIL and not block.get("rails"):
            found.append(f"{ref}: no supply; add its rails.")
    used = {rail for block in blocks.values() for rail in block.get("rails", [])}
    for name, rail in rails.items():
        too_long(name, "rail", f"rail {name}")
        if rail.get("from") not in blocks:
            found.append(f"rail {name}: \"from\" must be the block that makes it.")
        if name not in used:
            found.append(f"rail {name}: no block uses it.")
    linked = {rail.get("from") for rail in rails.values()}
    for title, links in (("power", power), ("signal", signals)):
        for link in links:
            where = f"{title} {link.get('from')} -> {link.get('to')}"
            for end in ("from", "to"):
                if link.get(end) not in blocks:
                    found.append(f"{where}: block {link.get(end)!r} does not exist (loose arrow).")
            if not str(link.get("label", "")).strip():
                found.append(f"{where}: label is missing ({'voltage · current' if title == 'power' else 'interface name'}).")
            if title == "signal" and link.get("type") not in SIGNALS:
                found.append(f"{where}: type must be one of {', '.join(SIGNALS)}.")
            too_long(link.get("label", ""), "label", where)
            linked |= {link.get("from"), link.get("to")}
    for ref, block in blocks.items():
        if ref not in linked and not block.get("rails"):
            found.append(f"{ref}: not connected to anything.")
    if signals and data.get("main") not in blocks:
        found.append('"main" must name the main IC in the middle, e.g. "U1".')
    return found


# --- layout ----------------------------------------------------------------------------------------

def _block_width(ref, block, least=30):
    sub = f"{ref} · {block['part']}" if block.get("part") else ref
    tags = sum(text_width(r, TAG) + 3.6 for r in block.get("rails", []))
    bar = 3.2 if block["kind"] == "connector" else 0
    return bar + max(least - bar, text_width(block["name"], NAME, True) + 6, text_width(sub, SUB) + 6, tags + 4)


def _block_height(block, lines=1):
    return max(17 if block.get("rails") else 13, 6 * lines + 4)


def _power_layout(data):
    """Columns left to right by distance from the source; children beside their parents."""
    links = [(p["from"], p["to"], p["label"]) for p in data.get("power", [])]
    links += [(rail["from"], ("rail", name), "") for name, rail in data.get("rails", {}).items()]
    talking = {s[end] for s in data.get("signals", []) for end in ("from", "to")}
    links += [(("rail", rail), ref, "") for ref, block in data["blocks"].items() if ref not in talking
              for rail in block.get("rails", [])]  # supply only (power LED, fan, second regulator)
    nodes = list(dict.fromkeys(n for a, b, _ in links for n in (a, b)))
    rank = {n: 0 for n in nodes}
    for _ in nodes:
        for a, b, _label in links:
            rank[b] = max(rank[b], rank[a] + 1)
    if nodes and max(rank.values()) >= len(nodes):
        raise ValueError("Block diagram not drawn: the power links form a loop.")
    children = {n: [b for a, b, _ in links if a == n] for n in nodes}
    row, free = {}, [0.0]

    def place(node):
        if node in row:
            return
        row[node] = None  # being placed
        fresh = [c for c in children[node] if c not in row]
        for child in fresh:
            place(child)
        if fresh:
            row[node] = sum(row[c] for c in fresh) / len(fresh)
        else:
            same = [row[n] for n in nodes if rank[n] == rank[node] and row.get(n) is not None]
            # a second source sits right below the first one; every other end takes a new row
            row[node] = max(same) + 1 if children[node] and same else free[0]
            free[0] = max(free[0], row[node] + 1)
    for node in sorted(nodes, key=lambda n: rank[n]):
        place(node)
    for level in set(rank.values()):  # two sources feeding one block: keep them apart
        last = None
        for node in sorted((n for n in nodes if rank[n] == level), key=lambda n: row[n]):
            if last is not None and row[node] < last + 1:
                row[node] = last + 1
            last = row[node]
    return links, nodes, rank, row


def _sides(data):
    """Groups of (inner blocks, outer blocks) for the left and the right of the main IC."""
    blocks, main = data["blocks"], data.get("main")
    near = {}
    for link in data.get("signals", []):
        near.setdefault(link["from"], []).append(link["to"])
        near.setdefault(link["to"], []).append(link["from"])
    direct = list(dict.fromkeys(near.get(main, [])))
    groups, done = [], {main}
    for ref in direct:
        if ref in done:
            continue
        inner, outer, todo = [], [], [ref]
        while todo:
            node = todo.pop(0)
            if node in done:
                continue
            done.add(node)
            (inner if node in direct else outer).append(node)
            todo += [n for n in near[node] if n not in done]
        loose = [o for o in outer if not set(near[o]) & set(inner)]
        if loose:
            raise ValueError(f"Block diagram not drawn: {', '.join(loose)} is more than two steps from {main}; "
                             "join it with its neighbor (e.g. 'CAN + ESD').")
        if any(b in inner for a in inner for b in near[a]) or any(b in outer for a in outer for b in near[a]) \
                or (len(inner) > 1 and len(outer) > 1):
            raise ValueError(f"Block diagram not drawn: {', '.join(inner + outer)} are linked across each other; "
                             "keep the main links only or join blocks.")
        groups.append((inner, outer))
    missing = [r for r in near if r not in done]
    if missing:
        raise ValueError(f"Block diagram not drawn: {', '.join(missing)} has no signal path to {main}.")
    sides = {"left": [], "right": []}
    for group in groups:
        first = blocks[group[0][0]]
        wish = next((blocks[r]["side"] for r in group[0] + group[1] if blocks[r].get("side")), None)
        sides[wish or ("left" if first["kind"] in LEFT_KINDS else "right")].append((group, bool(wish)))

    def size(side):
        return sum(max(len(g[0]), len(g[1])) for g, _ in sides[side])
    for many, few in (("left", "right"), ("right", "left")):  # balance, but respect a given side
        while size(many) > size(few) + 1:
            movable = [g for g in sides[many] if not g[1]]
            if not movable or size(many) - size(few) <= max(len(movable[-1][0][0]), len(movable[-1][0][1])):
                break
            sides[many].remove(movable[-1])
            sides[few].append(movable[-1])
    return {side: [g for g, _ in found] for side, found in sides.items()}


def _between(signals, a, b):
    return [s for s in signals if {s["from"], s["to"]} == {a, b}]


class Drawing:
    """Shapes in mm. Filled shapes never overlap: KiCad does not keep the order of fills."""

    def __init__(self):
        self.items, self.boxes, self.wires = [], {}, []

    def rect(self, box, fill, stroke=None, width=0.3):
        self.items.append(("rect", box, fill, stroke, width))

    def line(self, points, color, width, name=None):
        self.items.append(("line", points, color, width))
        if name:
            self.wires.append((name, points))

    def text(self, x, y, value, height, color=INK, bold=False, align="middle"):
        self.items.append(("text", x, y, value, height, color, bold, align))

    def head(self, x, y, direction, color):
        self.items.append(("poly", [(x, y), (x - direction * HEAD, y - HEAD * 0.42), (x - direction * HEAD, y + HEAD * 0.42)], color))


def _draw_block(d, data, colors, ref, box):
    block = data["blocks"][ref]
    _, fill, stroke = KINDS[block["kind"]]
    d.rect(box, fill, stroke, 0.45)
    if block["kind"] == "connector":
        d.rect(Box(box.x, box.y, 1.6, box.h), stroke)
    cx, rails = box.x + box.w / 2 + (0.8 if block["kind"] == "connector" else 0), block.get("rails", [])
    top = box.y + box.h / 2 - (3.9 if rails else 2.1)
    d.text(cx, top, block["name"], NAME, INK, True)
    d.text(cx, top + 4.2, f"{ref} · {block['part']}" if block.get("part") else ref, SUB, MUTED)
    widths = [text_width(r, TAG) + 2.6 for r in rails]
    x = cx - (sum(widths) + len(rails) - 1) / 2
    for rail, w in zip(rails, widths):
        d.rect(Box(x, top + 6.9, w, 3.2), None, colors[rail], 0.3)
        d.text(x + w / 2, top + 8.5, rail, TAG, colors[rail], True)
        x += w + 1


def _arrow(d, x1, x2, y, signal, forward):
    """Straight arrow from x1 to x2; `forward` says whether the signal runs in that direction."""
    _, color, width, both = SIGNALS[signal["type"]]
    both = signal.get("both", both)
    direction = 1 if x2 > x1 else -1
    at_end, at_start = both or forward, both or not forward
    a = x1 + (direction * HEAD * 0.8 if at_start else 0)
    b = x2 - (direction * HEAD * 0.8 if at_end else 0)
    d.line([(a, y), (b, y)], color, width, f"{signal['from']} -> {signal['to']}")
    if at_end:
        d.head(x2, y, direction, color)
    if at_start:
        d.head(x1, y, -direction, color)
    d.text((x1 + x2) / 2, y - 1.9, signal["label"], LABEL)


def _band(d, x, y, w, h, title):
    d.rect(Box(x, y, w, h), None, "#C4CAD4", 0.2)
    d.text(x + 3, y + 3.4, title, SUB, MUTED, True, "start")


def _draw_power(d, data, colors, x0, y0, width):
    links, nodes, rank, row = _power_layout(data)
    if not nodes:
        return 0
    levels = range(max(rank.values()) + 1)

    def node_width(n):
        if isinstance(n, tuple):
            text = f"{n[1]}  {data['rails'][n[1]].get('max', '')}".strip()
            return text_width(text, SUB, True) + 6
        return _block_width(n, {**data["blocks"][n], "rails": []}, 28)
    widths = [max(node_width(n) for n in nodes if rank[n] == level) for level in levels]
    gaps = [max([text_width(label, LABEL) + 11 for a, b, label in links if rank[b] == level + 1] + [10]) for level in levels][:-1]
    spare = width - 8 - sum(widths) - sum(gaps)
    if spare < 0:
        return None
    extra = min(spare / max(1, len(gaps)), 24)
    xs, x = [], x0 + 4
    for level in levels:
        xs.append(x)
        x += widths[level] + (gaps[level] + extra if level < len(gaps) else 0)
    pitch, top = 17, y0 + 7
    height = 7 + (max(row.values()) + 1) * pitch
    _band(d, x0, y0, width, height, "POWER")
    boxes = {}
    for n in nodes:
        h = 6.5 if isinstance(n, tuple) else 13
        w = node_width(n) if isinstance(n, tuple) else widths[rank[n]]
        boxes[n] = Box(xs[rank[n]], top + row[n] * pitch + (13 - h) / 2, w, h)
    color, thick = POWER_LINE
    for a, b, label in links:
        incoming = sorted((l for l in links if l[1] == b), key=lambda l: row[l[0]])
        sources = [l[0] for l in incoming]
        start, end = boxes[a], boxes[b]
        y1 = start.y + start.h / 2
        y2 = end.y + end.h / 2 + (sources.index(a) - (len(sources) - 1) / 2) * 5
        x1, x2 = start.x + start.w, end.x
        if abs(y1 - y2) < start.h / 2 - 2 and sum(1 for l in links if l[0] == a) == 1:
            y1 = y2  # leave the block at the height of the port: no small kink
        bend = xs[rank[b] - 1] + widths[rank[b] - 1] + 3 + sources.index(a) * 1.5
        points = [(x1, y1), (x2 - HEAD * 0.8, y2)] if abs(y1 - y2) < 0.01 else \
            [(x1, y1), (bend, y1), (bend, y2), (x2 - HEAD * 0.8, y2)]
        name = a if len(sources) == 1 else f"{a} -> {b}"
        rail = next((n[1] for n in (b, a) if isinstance(n, tuple)), None)
        d.line(points, colors[rail] if rail else color, thick, f"power {name}")
        d.head(x2, y2, 1, colors[rail] if rail else color)
        if label:
            left = bend if len(points) > 2 else x1
            d.text((left + x2) / 2, y2 - 1.9, label, LABEL)
    for n, box in boxes.items():
        if isinstance(n, tuple):
            d.rect(box, colors[n[1]])
            d.text(box.x + box.w / 2, box.y + box.h / 2, f"{n[1]}  {data['rails'][n[1]].get('max', '')}".strip(), SUB, PAPER, True)
        else:
            shown = {**data, "blocks": {**data["blocks"], n: {**data["blocks"][n], "rails": []}}}
            _draw_block(d, shown, colors, n, box)
        d.boxes[f"power {n}"] = box
    return height


def _draw_system(d, data, colors, x0, y0, width):
    signals, blocks, main = data.get("signals", []), data["blocks"], data.get("main")
    if not signals:
        return 0
    sides = _sides(data)
    gap_y = 5
    heights, stacks = {}, {}
    for side, groups in sides.items():
        y, places = 0, []
        for inner, outer in groups:
            for ref in inner:
                lines = max([len(_between(signals, main, ref))] + [len(_between(signals, ref, o)) for o in outer])
                heights[ref] = _block_height(blocks[ref], lines)
            for ref in outer:
                heights[ref] = _block_height(blocks[ref], max(len(_between(signals, ref, i)) for i in inner))
            many, one = (inner, outer) if len(inner) > 1 or not outer else (outer, inner)
            start = y
            for ref in many:
                places.append((ref, ref in outer or (not outer and blocks[ref]["kind"] == "connector"), y, heights[ref]))
                y += heights[ref] + gap_y
            if one:
                span = y - gap_y - start
                if len(many) == 1:
                    span = max(span, heights[one[0]])
                    ref, out, _, _ = places.pop()
                    places.append((ref, out, start, span))
                    y = start + span + gap_y
                places.append((one[0], one[0] in outer, start, span))
        stacks[side] = (places, max(0, y - gap_y))
    body = max([s[1] for s in stacks.values()] + [34])
    main_width = _block_width(main, blocks[main], 38)

    # column widths and label gaps: [left outer] [left inner] MAIN [right inner] [right outer]
    plan = {}
    for side, (places, _) in stacks.items():
        outer = [p[0] for p in places if p[1]]
        inner = [p[0] for p in places if not p[1]]
        w_out = max([_block_width(r, blocks[r], 28) for r in outer] + [0])
        w_in = max([_block_width(r, blocks[r]) for r in inner] + [0])

        def need(pairs):
            return max([text_width(s["label"], LABEL) + 2 * HEAD + 3 for a, b in pairs for s in _between(signals, a, b)] + [0])
        g_main = need([(main, r) for r in inner]) if inner else 0
        g_out = need([(i, o) for i in inner for o in outer]) if inner and outer else 0
        direct = need([(main, r) for r in outer])
        if inner and outer:
            g_main = max(g_main, direct - w_in - g_out)
            g_out = max(g_out, 12)
        elif outer:
            g_main = direct
        plan[side] = [w_out, g_out, w_in, g_main]
    total = main_width + sum(sum(p) for p in plan.values()) + 8
    if total > width:
        return None
    gaps = sum(1 for p in plan.values() for g in (p[1], p[3]) if g)
    extra = min((width - total) / max(1, gaps), 16)
    for p in plan.values():
        p[1] += extra if p[1] else 0
        p[3] += extra if p[3] else 0
    used = main_width + sum(sum(p) for p in plan.values())
    height = body + 12
    _band(d, x0, y0, width, height, "SYSTEM")
    left = x0 + (width - used) / 2
    top = y0 + 8
    main_box = Box(left + sum(plan["left"]), top, main_width, body)
    boxes = {main: main_box}
    for side, (places, size) in stacks.items():
        w_out, g_out, w_in, g_main = plan[side]
        shift = top + (body - size) / 2
        for ref, is_outer, y, h in places:
            if side == "left":
                x = left if is_outer else left + w_out + g_out
            else:
                x = main_box.x + main_width + g_main + (w_in + g_out if is_outer else 0)
            boxes[ref] = Box(x, shift + y, w_out if is_outer else w_in, h)
    done = set()
    for signal in signals:
        pair = frozenset((signal["from"], signal["to"]))
        if pair in done:
            continue
        done.add(pair)
        a, b = sorted(pair, key=lambda r: boxes[r].x)
        lines = _between(signals, a, b)
        small = min((boxes[a], boxes[b]), key=lambda box: box.h)
        for i, line in enumerate(lines):
            y = small.y + small.h / 2 + (i - (len(lines) - 1) / 2) * 6 + (0.9 if len(lines) > 1 else 0)
            _arrow(d, boxes[a].x + boxes[a].w, boxes[b].x, y, line, line["from"] == a)
    for ref, box in boxes.items():
        _draw_block(d, data, colors, ref, box)
        d.boxes[ref] = box
    return height


def _cross(p, q):
    """True if an axis-parallel segment p touches or crosses q (both as point pairs)."""
    (ax, ay), (bx, by) = p
    (cx, cy), (dx, dy) = q
    return min(ax, bx) <= max(cx, dx) and max(ax, bx) >= min(cx, dx) and min(ay, by) <= max(cy, dy) and max(ay, by) >= min(cy, dy)


def check_wires(d):
    """Safety net: no arrow may cross another arrow or run through a block."""
    segments = [(name, pair) for name, points in d.wires for pair in zip(points, points[1:])]
    for i, (name, seg) in enumerate(segments):
        for other, seg2 in segments[i + 1:]:
            if name != other and _cross(seg, seg2):
                raise ValueError(f"Block diagram not drawn: arrows cross ({name} and {other}). Change the order of the "
                                 "entries or join blocks.")
        for ref, box in d.boxes.items():
            inner = ((box.x + 0.2, box.y + 0.2), (box.x + box.w - 0.2, box.y + box.h - 0.2))
            if _cross(seg, inner):
                raise ValueError(f"Block diagram not drawn: arrow {name} runs through {ref}. Give \"side\" or change the order.")


def _draw_legend(d, data, x, y, width):
    kinds = [k for k in KINDS if any(b["kind"] == k for b in data["blocks"].values())]
    types = [t for t in SIGNALS if any(s["type"] == t for s in data.get("signals", []))]
    entries = [("box", KINDS[k]) for k in kinds] + [("line", ("Power", *POWER_LINE))] * bool(data.get("power"))
    entries += [("line", SIGNALS[t][:3]) for t in types] + [("tag", ("Uses this rail", "#B42318"))] * bool(data.get("rails"))
    cx = x
    for shape, info in entries:
        w = 9 + text_width(info[0], SUB) + 5
        if cx + w > x + width:
            cx, y = x, y + 5.5
        if shape == "box":
            d.rect(Box(cx, y - 1.6, 6, 3.2), info[1], info[2], 0.35)
            if info is KINDS["connector"]:
                d.rect(Box(cx, y - 1.6, 1.2, 3.2), info[2])
        elif shape == "line":
            d.line([(cx, y), (cx + 4.5, y)], info[1], info[2])
            d.head(cx + 6.5, y, 1, info[1])
        else:
            d.rect(Box(cx, y - 1.6, 6, 3.2), None, info[1], 0.3)
            d.text(cx + 3, y, "3V3", 1.2, info[1], True)
        d.text(cx + 8.5, y, info[0], SUB, MUTED, False, "start")
        cx += w


def layout(data):
    """Return (page name, Drawing); A4 when it fits, else A3."""
    colors = {name: RAIL_COLORS[i % len(RAIL_COLORS)] for i, name in enumerate(data.get("rails", {}))}
    for page, (page_w, page_h) in PAGES.items():
        d = Drawing()
        width = page_w - 2 * MARGIN
        d.text(MARGIN, MARGIN + 4, "BLOCK DIAGRAM", 3.6, INK, True, "start")
        y = MARGIN + 10
        power = _draw_power(d, data, colors, MARGIN, y, width)
        if power is None:
            continue
        y += power + (4 if power else 0)
        system = _draw_system(d, data, colors, MARGIN, y, width)
        if system is None or y + system > page_h - MARGIN - TITLE_BOX[1] - 3:
            continue
        check_wires(d)
        _draw_legend(d, data, MARGIN, page_h - MARGIN - TITLE_BOX[1] + 4, width - TITLE_BOX[0] - 6)
        return page, d
    raise ValueError("Block diagram not drawn: it does not fit on A3. Join small blocks or make a power and a signal diagram.")


# --- output ----------------------------------------------------------------------------------------

def _title_box(page, info):
    """Drawn only in SVG/PNG; on the KiCad sheet the drawing sheet template has it."""
    w, h = PAGES[page]
    x, y = w - MARGIN - TITLE_BOX[0], h - MARGIN - TITLE_BOX[1]
    d = Drawing()
    d.rect(Box(x, y, *TITLE_BOX), PAPER, INK, 0.3)
    d.line([(x, y + 9), (x + TITLE_BOX[0], y + 9)], INK, 0.2)
    d.text(x + 3, y + 4.6, info.get("Project", ""), NAME, INK, True, "start")
    d.text(MARGIN, h - MARGIN + 0.8, CREDIT, 0.7, CREDIT_COLOR, False, "start")
    cells = [(k, v) for k, v in info.items() if k != "Project" and v][:6]
    for i, (key, value) in enumerate(cells):
        d.text(x + 3 + (i % 2) * 50, y + 12.5 + (i // 2) * 4.6, f"{key}: {value}", 1.6, MUTED, False, "start")
    return d, Box(x + TITLE_BOX[0] - 27, y + 1, 26, 7)


def to_svg(page, drawing, info, logo=None):
    w, h = PAGES[page]
    extra, logo_box = _title_box(page, info)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}mm" height="{h}mm" '
           'font-family="Arial, Helvetica, sans-serif">', f'<rect width="{w}" height="{h}" fill="{PAPER}"/>']
    for item in drawing.items + extra.items:
        if item[0] == "rect":
            _, b, fill, stroke, width = item
            line = f' stroke="{stroke}" stroke-width="{width}"' if stroke else ""
            out.append(f'<rect x="{b.x:.2f}" y="{b.y:.2f}" width="{b.w:.2f}" height="{b.h:.2f}" rx="0.8" fill="{fill or "none"}"{line}/>')
        elif item[0] == "line":
            points = " ".join(f"{x:.2f},{y:.2f}" for x, y in item[1])
            out.append(f'<polyline points="{points}" fill="none" stroke="{item[2]}" stroke-width="{item[3]}"/>')
        elif item[0] == "poly":
            out.append(f'<polygon points="{" ".join(f"{x:.2f},{y:.2f}" for x, y in item[1])}" fill="{item[2]}"/>')
        else:
            _, x, y, value, height, color, bold, align = item
            out.append(f'<text x="{x:.2f}" y="{y + height / 2:.2f}" font-size="{height / 0.716:.2f}" fill="{color}" '
                       f'text-anchor="{align}"{" font-weight=" + chr(34) + "700" + chr(34) if bold else ""}>{escape(value)}</text>')
    if logo:
        kind = {".svg": "svg+xml", ".jpg": "jpeg", ".jpeg": "jpeg"}.get(Path(logo).suffix.lower(), "png")
        data = base64.b64encode(Path(logo).read_bytes()).decode()
        out.append(f'<image x="{logo_box.x}" y="{logo_box.y}" width="{logo_box.w}" height="{logo_box.h}" '
                   f'preserveAspectRatio="xMaxYMid meet" href="data:image/{kind};base64,{data}"/>')
    return "\n".join(out + ["</svg>", ""])


def to_png(page, drawing, info, path, logo=None, scale=8):
    """PNG through Pillow; returns a note instead when Pillow or a font is missing."""
    try:
        from PIL import Image, ImageDraw, ImageFont
        from PIL.PngImagePlugin import PngInfo
    except ImportError:
        return "PNG skipped: needs Pillow (pip install pillow)."
    fonts = {}

    def font(height, bold):
        key = (round(height * scale / 0.716), bold)
        if key not in fonts:
            names = ("arialbd.ttf", "Arial Bold.ttf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf") if bold else \
                ("arial.ttf", "Arial.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf")
            for name in names:
                try:
                    fonts[key] = ImageFont.truetype(name, key[0])
                    break
                except OSError:
                    continue
            else:
                raise LookupError
        return fonts[key]
    w, h = PAGES[page]
    image = Image.new("RGB", (w * scale, h * scale), PAPER)
    pen = ImageDraw.Draw(image)
    extra, logo_box = _title_box(page, info)
    try:
        for item in drawing.items + extra.items:
            if item[0] == "rect":
                _, b, fill, stroke, width = item
                pen.rounded_rectangle([b.x * scale, b.y * scale, (b.x + b.w) * scale, (b.y + b.h) * scale], 0.8 * scale, fill,
                                      stroke, max(1, round(width * scale)) if stroke else 0)
            elif item[0] == "line":
                pen.line([(x * scale, y * scale) for x, y in item[1]], item[2], max(1, round(item[3] * scale)), "curve")
            elif item[0] == "poly":
                pen.polygon([(x * scale, y * scale) for x, y in item[1]], item[2])
            else:
                _, x, y, value, height, color, bold, align = item
                pen.text((x * scale, (y + height / 2) * scale), value, color, font(height, bold),
                         "ls" if align == "start" else "ms")
    except LookupError:
        return "PNG skipped: no Arial, DejaVu Sans or Liberation Sans font found; use the SVG."
    if logo and Path(logo).suffix.lower() != ".svg":
        with Image.open(logo) as picture:
            picture = picture.convert("RGBA")
            picture.thumbnail((int(logo_box.w * scale), int(logo_box.h * scale)))
            image.paste(picture, (int((logo_box.x + logo_box.w) * scale) - picture.width,
                                  int(logo_box.y * scale)), picture)
    tag = PngInfo()
    tag.add_text("Template", CREDIT)
    image.save(path, dpi=(scale * 25.4, scale * 25.4), pnginfo=tag)
    return None


def _kicad_color(value):
    return " ".join(str(int(value[i:i + 2], 16)) for i in (1, 3, 5)) + " 1"


def to_kicad(page, drawing, info, name="hfa-block-diagram"):
    """Native KiCad schematic sheet (graphics and text only, no symbols or nets)."""
    space = uuid.uuid5(uuid.NAMESPACE_URL, name)
    count = iter(range(10 ** 6))

    def new_id():
        return f'(uuid "{uuid.uuid5(space, str(next(count)))}")'

    def quote(value):
        return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"') + '"'
    title = [("title", info.get("Project")), ("date", info.get("Date")), ("rev", info.get("Revision"))]
    comments = [info.get("Code"), info.get("Variant") or "—", info.get("Designed"), info.get("Checked")]
    out = ['(kicad_sch (version 20231120) (generator "eeschema")', f"  {new_id()}", f'  (paper "{page}")', "  (title_block",
           *[f"    ({key} {quote(value)})" for key, value in title if value],
           *[f"    (comment {i} {quote(value)})" for i, value in enumerate(comments, 1) if value], "  )", "  (lib_symbols)"]
    for item in drawing.items:
        if item[0] == "rect":
            _, b, fill, stroke, width = item
            paint = f"(type color) (color {_kicad_color(fill)})" if fill else "(type none)"
            out.append(f"  (rectangle (start {b.x:.2f} {b.y:.2f}) (end {b.x + b.w:.2f} {b.y + b.h:.2f}) "
                       f"(stroke (width {width if stroke else 0.1}) (type solid) (color {_kicad_color(stroke or fill)})) "
                       f"(fill {paint}) {new_id()})")
        elif item[0] in ("line", "poly"):
            points = item[1] + ([item[1][0]] if item[0] == "poly" else [])
            xy = " ".join(f"(xy {x:.2f} {y:.2f})" for x, y in points)
            fill = f"(fill (type color) (color {_kicad_color(item[2])}))" if item[0] == "poly" else "(fill (type none))"
            out.append(f"  (polyline (pts {xy}) (stroke (width {item[3] if item[0] == 'line' else 0.1}) (type solid) "
                       f"(color {_kicad_color(item[2])})) {fill} {new_id()})")
        else:
            _, x, y, value, height, color, bold, align = item
            justify = " (justify left)" if align == "start" else ""
            weight = f" (thickness {height * 0.18:.2f}) (bold yes)" if bold else ""
            out.append(f"  (text {quote(value)} (exclude_from_sim yes) (at {x:.2f} {y:.2f} 0) (effects (font (size {height} {height})"
                       f"{weight} (color {_kicad_color(color)})){justify}) {new_id()})")
    return "\n".join(out + [")", ""])
