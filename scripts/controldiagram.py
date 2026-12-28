"""Control diagrams in the same fixed style as the block diagram (INT-26, SCH-15).

Used by `projectctl.py control-diagram`. Only made when the board needs them. The AI writes a
short JSON file; this module does the layout, so every project looks the same:

  "loops"  closed control loops, one row each:
           setpoint -> (sum) -> controller -> actuator -> plant -> output, sensor feeding back
  "flow"   a flow chart: steps top to bottom, decisions as diamonds, the side branch to the right
  "rf"     an RF signal chain with the usual symbols (antenna, amplifier, filter, mixer, LO):
           receive path left to right on top, transmit path right to left below

Arrows are straight, start and end on a shape and never cross. Anything that would break this
(unknown step, long text, too many steps) is an error with a hint, never a messy picture.
Output: SVG, PNG (needs Pillow) and native KiCad sheets, through `blockdiagram`.
"""

import json
import math
from pathlib import Path

try:
    from blockdiagram import (Box, Drawing, HEAD, INK, KINDS, LABEL, MARGIN, MUTED, NAME, PAGES, SUB, TITLE_BOX,
                              check_wires, text_width)
except ImportError:
    from scripts.blockdiagram import (Box, Drawing, HEAD, INK, KINDS, LABEL, MARGIN, MUTED, NAME, PAGES, SUB,
                                      TITLE_BOX, check_wires, text_width)

FORWARD, FEEDBACK = ("#475467", 0.5), ("#0E7490", 0.5)
STAGES = {  # stage: (legend text, block kind for the colors)
    "controller": ("Controller", "control"),
    "actuator": ("Actuator / driver", "electromech"),
    "plant": ("Plant / load", "storage"),
    "sensor": ("Sensor / feedback", "sensor"),
}
STEPS = {  # step type: (legend text, block kind for the colors)
    "start": ("Start / end", "storage"),
    "end": ("Start / end", "storage"),
    "step": ("Action", "control"),
    "decision": ("Decision", "sensor"),
    "fault": ("Fault action", "power"),
}
RF_LINE = ("#7C3AED", 0.5)
RF_TYPES = {  # type: block kind for the colors; "block" is a plain box with its name inside
    "amp": "rf", "filter": "rf", "mixer": "rf", "att": "rf", "switch": "rf", "block": "storage",
}
LIMITS = {"name": 24, "part": 24, "label": 20, "text": 28, "stage": 16}
MAX_LOOPS, MAX_STEPS, MAX_STAGES = 4, 14, 8


def load(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"{Path(path).name} is not valid JSON: {exc}") from exc
    problems = validate(data)
    if problems:
        raise ValueError("Control diagram not drawn:\n- " + "\n- ".join(problems))
    return data


def validate(data):
    """Problems in plain words; an empty list means it can be drawn."""
    if not isinstance(data, dict) or not (data.get("loops") or data.get("flow") or data.get("rf")):
        return ['give "loops" (closed control loops), "flow" (a flow chart) and/or "rf" (an RF signal chain); '
                'see control-diagram.example.json.']
    found = []

    def too_long(text, limit, where):
        if len(str(text)) > LIMITS[limit]:
            found.append(f"{where}: {text!r} is longer than {LIMITS[limit]} characters; shorten it.")
    loops = data.get("loops", [])
    if len(loops) > MAX_LOOPS:
        found.append(f"{len(loops)} loops; at most {MAX_LOOPS} on one page.")
    for i, loop in enumerate(loops, 1):
        where = f"loop {loop.get('name') or i}"
        too_long(loop.get("name", ""), "name", where)
        for key in ("name", "setpoint", "output"):
            if not str(loop.get(key, "")).strip():
                found.append(f"{where}: \"{key}\" is missing.")
        for stage in STAGES:
            block = loop.get(stage)
            if block is None and stage == "actuator":
                continue
            if not isinstance(block, dict) or not block.get("name"):
                found.append(f"{where}: \"{stage}\" needs {{\"name\": …, \"part\": …}}.")
                continue
            too_long(block["name"], "name", f"{where} {stage}")
            too_long(block.get("part", ""), "part", f"{where} {stage}")
        for key in ("setpoint", "error", "drive", "effort", "output", "feedback", "disturbance"):
            too_long(loop.get(key, ""), "label", f"{where} {key}")
    flow = data.get("flow")
    if flow is not None:
        steps = flow.get("steps") if isinstance(flow, dict) else None
        if not isinstance(steps, list) or len(steps) < 2:
            return found + ['flow: "steps" needs at least two entries: {"id": "on", "text": "Power applied", "type": "start"}.']
        if len(steps) > MAX_STEPS:
            found.append(f"flow: {len(steps)} steps; at most {MAX_STEPS}. Join steps or split the chart.")
        ids = [s.get("id") for s in steps]
        for i, step in enumerate(steps):
            where = f"flow step {step.get('id') or i + 1}"
            if not step.get("id") or ids.count(step.get("id")) > 1:
                found.append(f"{where}: every step needs its own \"id\".")
            if not str(step.get("text", "")).strip():
                found.append(f"{where}: \"text\" is missing.")
            too_long(step.get("text", ""), "text", where)
            kind = step.get("type", "step")
            if kind not in ("start", "end", "step", "decision"):
                found.append(f"{where}: type must be start, step, decision or end.")
            sides = [k for k in ("yes", "no") if k in step]
            if kind == "decision":
                if len(sides) != 1:
                    found.append(f"{where}: a decision gives exactly one side branch, \"yes\" or \"no\"; the other goes down.")
                    continue
                side = step[sides[0]]
                if not isinstance(side, dict) or not side.get("text"):
                    found.append(f"{where}: the side branch needs {{\"text\": …}} and may name \"to\".")
                    continue
                too_long(side["text"], "text", f"{where} side branch")
                if side.get("to") is not None and side["to"] not in ids:
                    found.append(f"{where}: \"to\" {side['to']!r} is not a step (loose arrow).")
                if i == len(steps) - 1:
                    found.append(f"{where}: a decision cannot be the last step.")
            elif sides:
                found.append(f"{where}: only a decision has a \"yes\" or \"no\" branch.")
    rf = data.get("rf")
    if rf is not None:
        rx, tx = (rf.get(k) or [] for k in ("rx", "tx")) if isinstance(rf, dict) else ([], [])
        if not rx and not tx:
            return found + ['rf: give "rx" and/or "tx", each a list in signal order: {"type": "amp", "name": "LNA", "part": "U3"}.']
        if not isinstance(rf.get("antenna"), dict) or not rf["antenna"].get("name"):
            found.append('rf: "antenna" needs {"name": …, "part": …} (antenna or RF connector).')
        if rx and tx and not rf.get("switch"):
            found.append('rf: rx and tx share the antenna; give "switch" (T/R switch, duplexer or diplexer).')
        for key, stages in (("rx", rx), ("tx", tx)):
            if len(stages) > MAX_STAGES:
                found.append(f"rf {key}: {len(stages)} stages; at most {MAX_STAGES}. Join small parts.")
            for stage in stages:
                if stage.get("type") not in RF_TYPES:
                    found.append(f"rf {key} {stage.get('name')}: type must be one of {', '.join(RF_TYPES)}.")
        for where, stage in [("antenna", rf.get("antenna")), ("switch", rf.get("switch")), ("lo", rf.get("lo"))] + \
                [(key, s) for key in ("rx", "tx") for s in rf.get(key) or []]:
            if isinstance(stage, dict):
                if not stage.get("name"):
                    found.append(f"rf {where}: name is missing.")
                too_long(stage.get("name", ""), "stage", f"rf {where}")
                too_long(stage.get("part", ""), "label", f"rf {where}")
        if rf.get("lo") and not any(s.get("type") == "mixer" for s in rx + tx):
            found.append('rf: "lo" needs a stage of type "mixer" to feed.')
    return found


# --- shapes ----------------------------------------------------------------------------------------

def _outline(d, points, fill, stroke, width=0.45):
    if fill:
        d.items.append(("poly", points, fill))
    d.line(points + [points[0]], stroke, width)


def _circle(d, x, y, r, stroke):
    _outline(d, [(x + r * math.cos(a * math.pi / 12), y + r * math.sin(a * math.pi / 12)) for a in range(24)], None, stroke)


def _box(d, box, kind, name, part=None, bold=True):
    _, fill, stroke = KINDS[kind]
    d.rect(box, fill, stroke, 0.45)
    cx, cy = box.x + box.w / 2, box.y + box.h / 2
    d.text(cx, cy - (2.1 if part else 0), name, NAME, INK, bold)
    if part:
        d.text(cx, cy + 2.1, part, SUB, MUTED)


def _wire(d, points, style, name, label=None, label_at=None):
    """Polyline with an arrowhead at its end; the line stops short of the head."""
    (px, py), (ex, ey) = points[-2], points[-1]
    color, width = style
    if abs(py - ey) < 0.01:
        direction = 1 if ex > px else -1
        d.line(points[:-1] + [(ex - direction * HEAD * 0.8, ey)], color, width, name)
        d.head(ex, ey, direction, color)
    else:
        direction = 1 if ey > py else -1
        d.line(points[:-1] + [(ex, ey - direction * HEAD * 0.8)], color, width, name)
        d.items.append(("poly", [(ex, ey), (ex - HEAD * 0.42, ey - direction * HEAD), (ex + HEAD * 0.42, ey - direction * HEAD)], color))
    if label:
        x, y = label_at or ((points[0][0] + points[1][0]) / 2, points[0][1] - 1.9)
        d.text(x, y, label, LABEL)


def _legend(d, entries, x, y, width):
    cx = x
    for shape, text, a, b in entries:
        w = 9 + text_width(text, SUB) + 5
        if cx + w > x + width:
            cx, y = x, y + 5.5
        if shape == "box":
            d.rect(Box(cx, y - 1.6, 6, 3.2), a, b, 0.35)
        else:
            d.line([(cx, y), (cx + 4.5, y)], a, b)
            d.head(cx + 6.5, y, 1, a)
        d.text(cx + 8.5, y, text, SUB, MUTED, False, "start")
        cx += w


def _pages(title, draw):
    """Try A4, then A3; `draw(d, width, height)` returns False when it does not fit."""
    for page, (page_w, page_h) in PAGES.items():
        d = Drawing()
        d.text(MARGIN, MARGIN + 4, title, 3.6, INK, True, "start")
        legend = draw(d, page_w - 2 * MARGIN, page_h - 2 * MARGIN - 10 - TITLE_BOX[1] - 3)
        if legend is False:
            continue
        check_wires(d)
        _legend(d, legend, MARGIN, page_h - MARGIN - TITLE_BOX[1] + 4, page_w - 2 * MARGIN - TITLE_BOX[0] - 6)
        return page, d
    raise ValueError(f"Control diagram not drawn: {title.lower()} does not fit on A3. Shorten texts or split it.")


# --- loops -----------------------------------------------------------------------------------------

def _stage_width(block):
    return max(30, text_width(block["name"], NAME, True) + 6, text_width(block.get("part", ""), SUB) + 6)


def _gap(label, least=14):
    return max(least, text_width(label or "", LABEL) + 2 * HEAD + 3)


def layout_loops(data):
    loops = data["loops"]

    def draw(d, width, height):
        y = MARGIN + 10
        for n, loop in enumerate(loops):
            forward = [s for s in ("controller", "actuator", "plant") if loop.get(s)]
            widths = [_stage_width(loop[s]) for s in forward]
            labels = [loop.get("error", "error"), loop.get("drive", ""), loop.get("effort", "")][:len(forward)]
            if len(forward) == 2:
                labels = [labels[0], loop.get("drive", "")]
            gaps = [_gap(text) for text in labels]
            lead, tail, r = text_width(loop["setpoint"], LABEL) + 8, _gap(loop["output"], 20) + 8, 4
            sensor_w = _stage_width(loop["sensor"])
            total = lead + 2 * r + sum(widths) + sum(gaps) + tail
            top = 8 + (9 if loop.get("disturbance") else 0)
            band = top + 13 + 11 + 13 + 6
            if total > width - 8 or y + band > MARGIN + 10 + height:
                return False
            d.rect(Box(MARGIN, y, width, band), None, "#C4CAD4", 0.2)
            d.text(MARGIN + 3, y + 3.4, loop["name"].upper(), SUB, MUTED, True, "start")
            x = MARGIN + (width - total) / 2
            mid, low = y + top + 6.5, y + top + 13 + 11 + 6.5
            sx = x + lead + r
            _wire(d, [(x, mid), (sx - r, mid)], FORWARD, f"loop{n} setpoint")
            d.text(x + (lead - 2) / 2, mid - 1.9, loop["setpoint"], LABEL)
            _circle(d, sx, mid, r, INK)
            d.text(sx, mid, "Σ", NAME, INK, True)
            d.text(sx - r - 1.4, mid + 2.4, "+", SUB, INK, True)
            d.text(sx + 2.2, mid + r + 2.2, "−", SUB, INK, True)
            d.boxes[f"loop{n} sum"] = Box(sx - r, mid - r, 2 * r, 2 * r)
            at, boxes = sx + r, {}
            for stage, w, gap, label in zip(forward, widths, gaps, labels):
                box = Box(at + gap, mid - 6.5, w, 13)
                _wire(d, [(at, mid), (box.x, mid)], FORWARD, f"loop{n} to {stage}", label)
                boxes[stage] = box
                at = box.x + w
            end = at + tail
            _wire(d, [(at, mid), (end, mid)], FORWARD, f"loop{n} output", loop["output"],
                  (at + 8 + (tail - 8) / 2, mid - 1.9))
            tap = at + 5
            d.items.append(("poly", [(tap - 0.7, mid), (tap, mid - 0.7), (tap + 0.7, mid), (tap, mid + 0.7)], FEEDBACK[0]))
            sensor_x = min(max(boxes["plant"].x + boxes["plant"].w / 2 - sensor_w / 2, sx + r + 8), tap - 8 - sensor_w)
            sensor = Box(sensor_x, low - 6.5, sensor_w, 13)
            if sensor.x < sx + r + 4:
                return False
            boxes["sensor"] = sensor
            _wire(d, [(tap, mid + 0.7), (tap, low), (sensor.x + sensor.w, low)], FEEDBACK, f"loop{n} measure")
            _wire(d, [(sensor.x, low), (sx, low), (sx, mid + r)], FEEDBACK, f"loop{n} feedback",
                  loop.get("feedback"), ((sensor.x + sx) / 2, low - 1.9))
            if loop.get("disturbance"):
                plant = boxes["plant"]
                px = plant.x + plant.w / 2
                _wire(d, [(px, plant.y - 8), (px, plant.y)], FORWARD, f"loop{n} disturbance")
                d.text(px, plant.y - 10, loop["disturbance"], LABEL)
            for stage, box in boxes.items():
                _box(d, box, STAGES[stage][1], loop[stage]["name"], loop[stage].get("part"))
                d.boxes[f"loop{n} {stage}"] = box
            y += band + 4
        used = [s for s in STAGES if any(loop.get(s) for loop in loops)]
        return [("box", STAGES[s][0], *KINDS[STAGES[s][1]][1:]) for s in used] + \
            [("line", "Forward path", *FORWARD), ("line", "Feedback", *FEEDBACK)]
    return _pages("CONTROL LOOPS", draw)


# --- flow chart ------------------------------------------------------------------------------------

def layout_flow(data):
    flow = data["flow"]
    steps, title = flow["steps"], str(flow.get("name") or "").strip()

    def side_of(step):
        key = "yes" if "yes" in step else "no"
        return key, step[key]

    def draw(d, width, height):
        gap, heights = 7, [16 if s.get("type") == "decision" else 11 for s in steps]
        if sum(heights) + gap * (len(steps) - 1) + (8 if title else 0) > height - 4:
            return False
        main_w = max(max(text_width(s["text"], NAME, s.get("type") != "decision") + (16 if s.get("type") == "decision" else 8)
                         for s in steps), 44)
        sides = [side_of(s)[1] for s in steps if s.get("type") == "decision"]
        side_w = max([text_width(s["text"], NAME) + 8 for s in sides] + [0])
        lanes = sum(1 for s in sides if s.get("to"))
        total = main_w + (18 + side_w + 6 + 4 * lanes if sides else 0)
        if total > width - 8:
            return False
        left = MARGIN + (width - total) / 2
        cx, side_x = left + main_w / 2, left + main_w + 18
        y, boxes = MARGIN + 10 + (8 if title else 0), {}
        if title:
            d.text(MARGIN, MARGIN + 10.5, title, NAME, MUTED, True, "start")
        for step, h in zip(steps, heights):
            w = main_w if step.get("type") == "decision" else max(44, text_width(step["text"], NAME, True) + 8)
            boxes[step["id"]] = Box(cx - w / 2, y, w, h)
            y += h + gap
        returns = []
        for i, step in enumerate(steps):
            box, kind = boxes[step["id"]], step.get("type", "step")
            mid = box.y + box.h / 2
            if kind == "decision":
                _outline(d, [(cx, box.y), (box.x + box.w, mid), (cx, box.y + box.h), (box.x, mid)], *KINDS["sensor"][1:])
                d.text(cx, mid, step["text"], NAME, INK)
                key, side = side_of(step)
                target = Box(side_x, mid - 5.5, side_w, 11)
                _wire(d, [(box.x + box.w, mid), (target.x, mid)], FORWARD, f"{step['id']} {key}", key.capitalize())
                _box(d, target, "power" if side.get("fault") else "control", side["text"], bold=False)
                d.boxes[f"{step['id']} {key} branch"] = target
                if side.get("to"):
                    returns.append((abs(boxes[side["to"]].y - box.y), step["id"], side["to"], mid))
                d.text(cx + 2.2, box.y + box.h + 2.6, "No" if key == "yes" else "Yes", LABEL, INK, False, "start")
            else:
                _box(d, box, STEPS[kind][1], step["text"])
            d.boxes[step["id"]] = box
            if i + 1 < len(steps):
                _wire(d, [(cx, box.y + box.h), (cx, box.y + box.h + gap)], FORWARD, f"{step['id']} next")
        branched = {s["id"] for s in steps if s.get("type") == "decision"}
        for lane, (_, origin, to, mid) in enumerate(sorted(returns)):
            x, goal = side_x + side_w + 6 + 4 * lane, boxes[to]
            if (to in branched or to == origin) and to != steps[0]["id"]:
                points = [(side_x + side_w, mid), (x, mid), (x, goal.y - 2.2), (cx + 0.3, goal.y - 2.2)]
            else:
                points = [(side_x + side_w, mid), (x, mid), (x, goal.y + goal.h / 2), (goal.x + goal.w, goal.y + goal.h / 2)]
            _wire(d, points, FEEDBACK, f"{origin} back to {to}")
        kinds = ["start", "step", "decision"] + ["fault"] * any(s.get("fault") for s in sides)
        return [("box", STEPS[k][0], *KINDS[STEPS[k][1]][1:]) for k in kinds] + \
            [("line", "Next step", *FORWARD)] + [("line", "Back to a step", *FEEDBACK)] * bool(returns)
    return _pages("CONTROL FLOW", draw)


# --- RF signal chain -------------------------------------------------------------------------------

def _wave(x, y, w, amp=1.0, steps=12):
    return [(x - w / 2 + w * i / steps, y - amp * math.sin(2 * math.pi * i / steps)) for i in range(steps + 1)]


def _rf_half(stage, kind):
    if kind == "block":
        return max(8, text_width(stage["name"], NAME, True) / 2 + 3)
    return 6


def _rf_stage(d, stage, kind, x, y, direction, text_side):
    """One symbol centered on (x, y); its texts go above (-1) or below (+1), never on the signal line."""
    _, fill, stroke = KINDS["sensor" if kind == "lo" else RF_TYPES.get(kind, "rf")]
    half, lines = _rf_half(stage, kind), [stage["name"], stage.get("part")]
    if kind == "amp":
        _outline(d, [(x - 6 * direction, y - 6), (x + 6 * direction, y), (x - 6 * direction, y + 6)], fill, stroke)
    elif kind in ("mixer", "lo"):
        _outline(d, [(x + 6 * math.cos(a * math.pi / 12), y + 6 * math.sin(a * math.pi / 12)) for a in range(24)], fill, stroke)
        if kind == "mixer":
            d.line([(x - 4.2, y - 4.2), (x + 4.2, y + 4.2)], stroke, 0.4)
            d.line([(x - 4.2, y + 4.2), (x + 4.2, y - 4.2)], stroke, 0.4)
        else:
            d.line(_wave(x, y, 7, 1.8), stroke, 0.4)
    elif kind == "antenna":
        _outline(d, [(x - 5, y - 9), (x + 5, y - 9), (x, y - 2)], None, stroke)
        d.line([(x, y - 2), (x, y)], stroke, 0.45)
    else:
        d.rect(Box(x - half, y - 6, 2 * half, 12), fill, stroke, 0.45)
        if kind == "filter":
            for dy in (-3, 0, 3):
                d.line(_wave(x, y + dy, 7), stroke, 0.35)
        elif kind == "att":
            d.text(x, y, "dB", SUB, INK, True)
        elif kind == "switch":
            d.line([(x - 4, y), (x - 1, y), (x + 3.5, y - 3)], stroke, 0.4)
            d.line([(x + 2.5, y + 3), (x + 4, y + 3)], stroke, 0.4)
        else:
            d.text(x, y, stage["name"], NAME, INK, True)
            lines = [stage.get("part")]
    lines = [text for text in lines if text]
    if kind == "lo":
        for i, text in enumerate(lines):
            d.text(x + 8.5, y + (i - (len(lines) - 1) / 2) * 3.8, text, LABEL if i == 0 else SUB, INK if i == 0 else MUTED, i == 0, "start")
    else:
        first = y + text_side * 9.2 - (3.8 * (len(lines) - 1) if text_side < 0 else 0)
        for i, text in enumerate(lines):
            name = text == stage["name"]
            d.text(x, first + i * 3.8, text, LABEL if name else SUB, INK if name else MUTED, name)
    return Box(x - 5, y - 9, 10, 7) if kind == "antenna" else Box(x - half, y - 6, 2 * half, 12)


def layout_rf(data):
    rf = data["rf"]
    rx, tx, switch, lo = rf.get("rx") or [], rf.get("tx") or [], rf.get("switch"), rf.get("lo")
    name = str(rf.get("name") or "").strip()

    def need(stage, kind):
        outside = [stage.get("part", "")] if kind == "block" else [stage["name"], stage.get("part", "")]
        return max([2 * _rf_half(stage, kind)] + [text_width(text, LABEL, True) for text in outside]) + 7

    def draw(d, width, height):
        both, lead = bool(rx and tx), 1 + bool(switch)
        # a block at the right end of its row grows outward, so it does not widen every column
        ends = [row[i] for row, i in ((rx, -1), (tx, 0 if both else None)) if row and i is not None and row[i]["type"] == "block"]
        everything = [(s, s["type"]) for s in rx + tx if not any(s is e for e in ends)] + [(rf["antenna"], "antenna")] + \
            ([(switch, "switch")] if switch else [])
        pitch = max([26] + [need(s, k) for s, k in everything] + [text_width(e.get("part", ""), LABEL, True) + 7 for e in ends])
        grow = max([2 * _rf_half(e, "block") - 6 - pitch / 2 for e in ends] + [0])

        def mixer(stages):
            return next((i for i, s in enumerate(stages) if s["type"] == "mixer"), None)
        shift = {"rx": 0, "tx": 0}
        cols = {"rx": [lead + i for i in range(len(rx))], "tx": [lead + len(tx) - 1 - i for i in range(len(tx))]}
        if both and lo and mixer(rx) is not None and mixer(tx) is not None:
            gap = cols["rx"][mixer(rx)] - cols["tx"][mixer(tx)]
            shift["tx" if gap > 0 else "rx"] = abs(gap)
        if not both:  # one row, always left to right; a transmitter ends in the antenna
            cols = {"rx": [lead + i for i in range(len(rx))], "tx": list(range(len(tx)))}
        last = max([c + shift[k] for k in cols for c in cols[k]] + [0]) + (lead if not rx else 0)
        total = last * pitch + pitch + grow
        band = 12 + 20 + 12 + ((28 + 12 + 20) if both else (24 if lo else 12)) + 4
        if total > width - 8 or band > height:
            return False
        y0 = MARGIN + 10
        d.rect(Box(MARGIN, y0, width, band), None, "#C4CAD4", 0.2)
        if name:
            d.text(MARGIN + 3, y0 + 3.4, name.upper(), SUB, MUTED, True, "start")
        x0 = MARGIN + (width - total) / 2 + pitch / 2
        top = y0 + 12 + 20 + 6
        low = top + 40 if both else top
        mid = (top + low) / 2
        boxes = {}

        def put(key, stage, kind, col, y, direction, side):
            out = _rf_half(stage, kind) - 6 if any(stage is e for e in ends) else 0
            boxes[key] = _rf_stage(d, stage, kind, x0 + col * pitch + out, y, direction, side)
            d.boxes[f"rf {key}"] = boxes[key]

        def join(a, b, y, label):
            (left, right), forward = sorted((boxes[a], boxes[b]), key=lambda box: box.x), boxes[a].x < boxes[b].x
            points = [(left.x + left.w, y), (right.x, y)]
            _wire(d, points if forward else points[::-1], RF_LINE, label)
        if both:
            put("antenna", rf["antenna"], "antenna", 0, mid, 1, 1)
            put("switch", switch, "switch", 1, mid, 1, 1)
            d.line([(x0, mid), (boxes["switch"].x, mid)], RF_LINE[0], RF_LINE[1], "rf antenna")
            for i, stage in enumerate(rx):
                put(f"rx{i}", stage, stage["type"], cols["rx"][i] + shift["rx"], top, 1, -1)
            for i, stage in enumerate(tx):
                put(f"tx{i}", stage, stage["type"], cols["tx"][i] + shift["tx"], low, -1, 1)
            edge = boxes["switch"].x + boxes["switch"].w
            _wire(d, [(edge, mid - 3), (edge + 4, mid - 3), (edge + 4, top), (boxes["rx0"].x, top)], RF_LINE, "rf to rx")
            end = boxes[f"tx{len(tx) - 1}"]
            _wire(d, [(end.x, low), (edge + 4, low), (edge + 4, mid + 3), (edge, mid + 3)], RF_LINE, "rf from tx")
        else:
            row, key = (rx, "rx") if rx else (tx, "tx")
            front = [("antenna", rf["antenna"], "antenna")] + ([("switch", switch, "switch")] if switch else [])
            if tx:
                front = front[::-1]
            for i, (ref, stage, kind) in enumerate(front):
                put(ref, stage, kind, i if rx else len(tx) + i, top, 1, 1)
            for i, stage in enumerate(row):
                put(f"{key}{i}", stage, stage["type"], cols[key][i], top, 1, -1)
            chain = [f[0] for f in front] + ["rx%d" % i for i in range(len(rx))] if rx else \
                ["tx%d" % i for i in range(len(tx))] + [f[0] for f in front]
            for a, b in zip(chain, chain[1:]):
                if "antenna" in (a, b):
                    ant = boxes["antenna"].x + 5
                    other = boxes[b if a == "antenna" else a]
                    ends = [(ant, top), (other.x, top)] if a == "antenna" else [(other.x + other.w, top), (ant, top)]
                    _wire(d, ends, RF_LINE, f"rf {a} {b}")
                else:
                    join(a, b, top, f"rf {a} {b}")
        for key, stages in (("rx", rx), ("tx", tx)):
            if both:
                for i in range(len(stages) - 1):
                    join(f"{key}{i}", f"{key}{i + 1}", top if key == "rx" else low, f"rf {key}{i}")
        if lo:
            feeds = [(k, mixer(s)) for k, s in (("rx", rx), ("tx", tx)) if mixer(s) is not None]
            first = boxes[f"{feeds[0][0]}{feeds[0][1]}"]
            x, y = first.x + 6, mid if both else top + 24
            if both and len(feeds) == 1:
                y = top + 20 if feeds[0][0] == "rx" else low - 20
            boxes["lo"] = _rf_stage(d, lo, "lo", x, y, 1, 1)
            d.boxes["rf lo"] = boxes["lo"]
            for key, index in feeds:
                goal = boxes[f"{key}{index}"]
                up = goal.y < y
                _wire(d, [(x, y - 6 if up else y + 6), (x, goal.y + 12 if up else goal.y)], RF_LINE, f"rf lo {key}")
        kinds = sorted({RF_TYPES[s["type"]] for s in rx + tx} | {"rf"})
        names = {"rf": "RF stage", "storage": "Block / IC"}
        return [("box", names[k], *KINDS[k][1:]) for k in ("rf", "storage") if k in kinds] + \
            [("box", "Oscillator", *KINDS["sensor"][1:])] * bool(lo) + [("line", "Signal direction", *RF_LINE)]
    return _pages("RF SIGNAL CHAIN", draw)
