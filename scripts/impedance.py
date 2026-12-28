"""Trace impedance from the manufacturer's stack-up (DIF-03, DIF-04, RF-03, HS-02).

Used by `projectctl.py impedance`. The stack-up record (`Hardware/stackup.json`) lists every copper
and dielectric layer with thickness and Er as the PCB manufacturer gives them, and the controlled
lines of the board. From it this module gives, layer by layer, the structure (microstrip on an outer
layer, stripline on an inner layer, coplanar with ground), the width and gap for the target and the
delay per mm. Closed formulas (Hammerstad-Jensen, Cohn/Wheeler, conformal mapping; the copper
thickness term of the coplanar line is fitted): within about 6 % of a 2D field solve in the 22
FR-4 cases compared (0.1-0.75 mm wide, 0.1-0.5 mm dielectric). Good for a first geometry and for
finding gross errors; solder mask is not counted. The manufacturer's calculator decides (DIF-06).
"""

import json
import math
from fnmatch import fnmatchcase
from pathlib import Path

ETA0 = 376.730313668
C_MM_PS = 0.299792458          # speed of light, mm per ps
TYPES = ("single", "diff", "gcpw")
MIN_WIDTH, MAX_WIDTH = 0.05, 6.0
DEFAULT_TOL = 10.0             # percent
EXAMPLE = Path(__file__).resolve().parents[1] / "Hardware-Library" / "drc-rules" / "stackup.example.json"


def _z_air(u):
    f = 6 + (2 * math.pi - 6) * math.exp(-((30.666 / u) ** 0.7528))
    return ETA0 / (2 * math.pi) * math.log(f / u + math.sqrt(1 + (2 / u) ** 2))


def _eeff(u, er):
    a = 1 + math.log((u ** 4 + (u / 52) ** 2) / (u ** 4 + 0.432)) / 49 + math.log(1 + (u / 18.1) ** 3) / 18.7
    b = 0.564 * ((er - 0.9) / (er + 3)) ** 0.053
    return (er + 1) / 2 + (er - 1) / 2 * (1 + 10 / u) ** (-a * b)


def microstrip(w, h, t, er):
    """(Z0 in ohm, effective Er) of a trace on an outer layer; Hammerstad-Jensen with thickness."""
    u, th = w / h, max(t, 1e-6) / h
    d1 = th / math.pi * math.log(1 + 4 * math.e / (th / math.tanh(math.sqrt(6.517 * u)) ** 2))
    dr = 0.5 * (1 + 1 / math.cosh(math.sqrt(er - 1))) * d1
    e = _eeff(u + dr, er)
    return _z_air(u + dr) / math.sqrt(e), e * (_z_air(u + d1) / _z_air(u + dr)) ** 2


def _centered(w, b, t, er):
    """Stripline in the middle between two planes that are b apart (Cohn, Wheeler)."""
    x = min(max(t, 1e-6) / b, 0.9)
    m = 2 / (1 + 2 * x / (3 * (1 - x)))
    dw = x / (math.pi * (1 - x)) * (1 - 0.5 * math.log((x / (2 - x)) ** 2 + (0.0796 * x / (w / b + 1.1 * x)) ** m)) * (b - t)
    a = 4 * (b - t) / (math.pi * (w + dw))
    return 30 / math.sqrt(er) * math.log(1 + a * (2 * a + math.sqrt(4 * a * a + 6.27)))


def stripline(w, h1, h2, t, er):
    """(Z0, Er) of a trace between two planes, h1 below and h2 above the copper."""
    z1, z2 = _centered(w, 2 * h1 + t, t, er), _centered(w, 2 * h2 + t, t, er)
    return 2 * z1 * z2 / (z1 + z2), er


def _k_ratio(k):
    """K(k) / K(k') of the complete elliptic integrals."""
    k = min(max(k, 1e-9), 1 - 1e-12)
    kp = math.sqrt(1 - k * k)
    if k <= 1 / math.sqrt(2):
        return math.pi / math.log(2 * (1 + math.sqrt(kp)) / (1 - math.sqrt(kp)))
    return math.log(2 * (1 + math.sqrt(k)) / (1 - math.sqrt(k))) / math.pi


def gcpw(w, gap, h, t, er):
    """(Z0, effective Er) of a coplanar line with ground beside and below it."""
    grow = min(0.7 * t / math.pi * (1 + math.log(4 * math.pi * w / t)), 0.8 * gap) if t > 0 else 0.0
    a, b = (w + grow) / 2, w / 2 + gap  # copper thickness acts like a wider trace and a smaller gap
    q = _k_ratio(math.tanh(math.pi * a / (2 * h)) / math.tanh(math.pi * b / (2 * h))) / _k_ratio(a / b)
    e = (1 + er * q) / (1 + q)
    z, plain = 60 * math.pi / math.sqrt(e) / (_k_ratio(a / b) * (1 + q)), microstrip(w, h, t, er)
    return (z, e) if z < plain[0] else plain  # ground beside the trace can only lower the impedance


def pair(z0, gap, h, inner):
    """Differential impedance of an edge coupled pair from the single line value (IPC-2141 type)."""
    return 2 * z0 * (1 - (0.347 * math.exp(-2.9 * gap / h) if inner else 0.48 * math.exp(-0.96 * gap / h)))


def load(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise ValueError(f"{path} not found. Copy {EXAMPLE.name} from Hardware-Library/drc-rules/ and fill it "
                         f"with the manufacturer's values.") from None
    except json.JSONDecodeError as exc:
        raise ValueError(f"{Path(path).name} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"{Path(path).name}: the top level must be an object.")
    return data


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0


def validate(data):
    """Problems in plain words; an empty list means the record can be used."""
    problems = [f'"{key}" is missing: say where the stack-up comes from (DIF-03).'
                for key in ("manufacturer", "stackup", "source", "checked") if not str(data.get(key) or "").strip()]
    layers = data.get("layers")
    if not isinstance(layers, list) or len(layers) < 3:
        return problems + ['"layers" needs the copper and dielectric layers from top to bottom.']
    last = None
    for i, layer in enumerate(layers, 1):
        kind = "copper" if isinstance(layer, dict) and "copper" in layer else \
            "dielectric" if isinstance(layer, dict) and "dielectric" in layer else None
        if not kind:
            problems.append(f'layer {i}: needs "copper" (layer name) or "dielectric" (material).')
            continue
        if not _number(layer.get("t")):
            problems.append(f'layer {i} ({layer[kind]}): "t" needs the thickness in mm.')
        elif layer["t"] > (0.3 if kind == "copper" else 5):
            problems.append(f'layer {i} ({layer[kind]}): {layer["t"]} mm is too thick; thickness is in mm.')
        if kind == "dielectric" and not (_number(layer.get("er")) and 1 < layer["er"] < 15):
            problems.append(f'layer {i} ({layer[kind]}): "er" needs the dielectric constant from the manufacturer.')
        if kind == "copper" and last == "copper":
            problems.append(f"layer {i} ({layer[kind]}): two copper layers without a dielectric between them.")
        last = kind
    if "copper" not in layers[0] or "copper" not in layers[-1]:
        problems.append("The first and the last layer must be copper (solder mask is not listed).")
    names = [layer["copper"] for layer in layers if isinstance(layer, dict) and "copper" in layer]
    if len(set(names)) != len(names):
        problems.append("Copper layer names must be unique.")
    for line in data.get("lines") or []:
        name = line.get("name") if isinstance(line, dict) else None
        if not name:
            problems.append('every line needs a "name".')
            continue
        if line.get("type") not in TYPES:
            problems.append(f'line {name}: "type" must be one of {", ".join(TYPES)}.')
        if "z" in line and not _number(line["z"]):
            problems.append(f'line {name}: "z" needs the target impedance in ohm.')
        if not line.get("nets") or not isinstance(line["nets"], list):
            problems.append(f'line {name}: "nets" needs the net names or patterns, e.g. ["USB_D*"].')
        if line.get("type") == "gcpw" and not _number(line.get("gap")):
            problems.append(f'line {name}: a coplanar line needs "gap", the distance to the ground copper in mm.')
        for layer in list(line.get("layers") or []) + list(line.get("use") or {}):
            if layer not in names:
                problems.append(f"line {name}: layer {layer} is not in the stack-up.")
        for layer, use in (line.get("use") or {}).items():
            if not (isinstance(use, dict) and _number(use.get("w"))):
                problems.append(f'line {name}: "use" for {layer} needs "w" (and "s" for a pair) in mm.')
        if "fmax" in line and not (isinstance(line["fmax"], (int, float)) and line["fmax"] > 0):
            problems.append(f'line {name}: "fmax" is the highest frequency on the line in GHz, a positive number.')
        if line.get("bends", "arc") != "arc":
            problems.append(f'line {name}: "bends" can only be "arc" (smooth curves, RF-06); leave it out otherwise.')
        for key in ("skew", "match"):
            if key in line and not (isinstance(line[key], (int, float)) and line[key] >= 0):
                problems.append(f'line {name}: "{key}" needs a length in mm.')
    return problems


def layer_model(data, name):
    """Geometry of one copper layer: inner, copper thickness, distance(s) to the next copper, Er."""
    layers = data["layers"]
    at = next(i for i, layer in enumerate(layers) if layer.get("copper") == name)

    def side(step):
        height, weighted, i = 0.0, 0.0, at + step
        while 0 <= i < len(layers) and "dielectric" in layers[i]:
            height += layers[i]["t"]
            weighted += layers[i]["t"] * layers[i]["er"]
            i += step
        return (height, weighted / height, layers[i]["copper"]) if height and 0 <= i < len(layers) else None
    above, below = side(-1), side(1)
    return {"name": name, "t": layers[at]["t"], "above": above, "below": below, "inner": bool(above and below)}


def line_z(model, kind, w, gap=None):
    """(impedance, Er seen by the signal) of a width (and gap) on a layer; diff gives Zdiff."""
    if model["inner"]:
        (h1, e1, _), (h2, e2, _) = model["above"], model["below"]
        er = (e1 * h1 + e2 * h2) / (h1 + h2)
        z, e = stripline(w, h1, h2, model["t"], er)
        h = h1 + h2 + model["t"]
    else:
        h, er, _ = model["above"] or model["below"]
        z, e = gcpw(w, gap, h, model["t"], er) if kind == "gcpw" else microstrip(w, h, model["t"], er)
    return (pair(z, gap, h, model["inner"]) if kind == "diff" else z), e


def width_for(model, kind, target, gap=None):
    """Width that gives the target, or None when no width between the limits does."""
    low, high = MIN_WIDTH, MAX_WIDTH
    if not line_z(model, kind, low, gap)[0] >= target >= line_z(model, kind, high, gap)[0]:
        return None
    for _ in range(60):
        mid = (low + high) / 2
        low, high = (mid, high) if line_z(model, kind, mid, gap)[0] > target else (low, mid)
    return (low + high) / 2


def structure(model, kind):
    refs = " and ".join(side[2] for side in (model["above"], model["below"]) if side)
    return f"{'stripline' if model['inner'] else 'coplanar with ground' if kind == 'gcpw' else 'microstrip'} over {refs}"


def line_layers(data, line):
    names = [layer["copper"] for layer in data["layers"] if "copper" in layer]
    return list(line.get("layers") or line.get("use") or (names[0], names[-1]))


def plan(data):
    """Rows (line, layer, structure, width, gap, impedance, target, tolerance %, delay ps/mm, confirmed, note)."""
    rows = []
    for line in data.get("lines") or []:
        kind, target, tol = line["type"], line.get("z"), line.get("tol", DEFAULT_TOL)
        for name in line_layers(data, line):
            model, use = layer_model(data, name), (line.get("use") or {}).get(name)
            if kind == "gcpw" and model["inner"]:
                rows.append((line["name"], name, structure(model, kind), None, None, None, target, tol, None, False,
                             "coplanar lines belong on an outer layer"))
                continue
            gap = (use or {}).get("s") or line.get("gap")
            if kind == "diff" and not gap:
                gap = 2 * model["t"] + 0.1 if not use else None
            if use:
                width, note = use["w"], ""
            elif target:
                width = width_for(model, kind, target, gap)
                note = "" if width else f"no width from {MIN_WIDTH} to {MAX_WIDTH} mm gives the target on this layer"
            else:
                width, note = None, 'give "z" or "use"'
            if kind == "diff" and width and not gap:
                width, note = None, f'"use" for {name} needs "s", the gap of the pair'
            z, e = line_z(model, kind, width, gap) if width else (None, None)
            if z and target and abs(z - target) > target * tol / 100:
                note = f"{z:.0f} ohm is outside {target:g} ohm ±{tol:g} %"
            rows.append((line["name"], name, structure(model, kind), width, gap if kind != "single" else None, z, target,
                         tol, math.sqrt(e) / C_MM_PS if e else None, bool(use and line.get("from")), note))
    return rows


def find_line(data, net):
    """The line of the record that a net belongs to; the folder part of a net name is ignored."""
    short = net.rsplit("/", 1)[-1]
    for line in data.get("lines") or []:
        if any(fnmatchcase(net, p) or fnmatchcase(short, p) for p in line["nets"]):
            return line
    return None


def from_board(tree):
    """Stack-up layers as the KiCad board file holds them (Board Setup > Physical Stackup)."""
    layers = []
    for setup in (n for n in tree if isinstance(n, list) and n and n[0] == "setup"):
        for stack in (n for n in setup if isinstance(n, list) and n and n[0] == "stackup"):
            for layer in (n for n in stack if isinstance(n, list) and n and n[0] == "layer"):
                fields = {n[0]: n[1] for n in layer[2:] if isinstance(n, list) and len(n) > 1}
                kind = fields.get("type", "")
                if kind == "copper":
                    layers.append({"copper": layer[1], "t": float(fields.get("thickness", 0.035))})
                elif kind in ("core", "prepreg") and "thickness" in fields:
                    layers.append({"dielectric": " ".join(x for x in (kind, fields.get("material", "")) if x),
                                   "t": float(fields["thickness"]), "er": float(fields.get("epsilon_r", 0) or 0)})
    return layers
