"""Part stress (derating) and tolerance corners from small records (VER-07).

Used by `projectctl.py derating` and `projectctl.py tolerance`. Standard library only.

`Hardware/derating.json`: what each stressed part is rated for and what the circuit puts on it.
`Hardware/tolerance.json`: a formula per circuit with the tolerance of every value in it; the
result is given at its nominal value and at the two worst corners.
"""

import ast
import itertools
import json
import math
from pathlib import Path

LIBRARY = Path(__file__).resolve().parents[1] / "Hardware-Library" / "drc-rules"
# Highest share of the rating in %, (standard, high reliability). Common practice; a record may set its own "limits".
LIMITS = {
    "ceramic-voltage": (60, 50), "electrolytic-voltage": (80, 70), "tantalum-voltage": (50, 50), "film-voltage": (80, 60),
    "resistor-power": (60, 50), "resistor-voltage": (80, 70), "inductor-current": (80, 70), "ferrite-current": (70, 50),
    "diode-current": (75, 60), "diode-voltage": (80, 70), "transistor-current": (75, 60), "transistor-voltage": (80, 70),
    "led-current": (75, 60), "fuse-current": (75, 60), "connector-current": (75, 60), "tvs-standoff": (100, 90),
    "ic-voltage": (90, 80), "ic-current": (80, 70),
}
PROFILES = ("standard", "high")
MAX_VALUES = 12
FUNCTIONS = {"sqrt": math.sqrt, "log": math.log, "log10": math.log10, "exp": math.exp, "abs": abs, "min": min, "max": max, "pi": math.pi}


def load(path, example):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise ValueError(f"{path} not found. Copy {example} from Hardware-Library/drc-rules/ and fill it in.") from None
    except json.JSONDecodeError as exc:
        raise ValueError(f"{Path(path).name} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"{Path(path).name}: the top level must be an object.")
    return data


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def derating(data):
    """Return (rows, problems). A row: ref, kind, rated, applied, used %, limit %."""
    profile = data.get("profile", "standard")
    if profile not in PROFILES:
        raise ValueError(f'"profile" must be one of {", ".join(PROFILES)}.')
    own = data.get("limits") or {}
    rows, problems = [], []
    for i, part in enumerate(data.get("parts") or [], 1):
        ref, kind = (part.get("ref"), part.get("kind")) if isinstance(part, dict) else (None, None)
        limit = own.get(kind, LIMITS.get(kind, (None, None))[PROFILES.index(profile)]) if isinstance(kind, str) else None
        if not ref or not _number(limit):
            problems.append((f"part {i}" if not ref else ref, f'"kind" {kind!r} is not known',
                             f'use one of {", ".join(sorted(LIMITS))} or give it a value under "limits"'))
            continue
        if not (_number(part.get("rated")) and part["rated"] > 0 and _number(part.get("applied")) and part["applied"] >= 0):
            problems.append((ref, '"rated" and "applied" must be numbers in the same unit', "take the rating from the datasheet"))
            continue
        used = 100 * part["applied"] / part["rated"]
        rows.append((ref, kind, part["rated"], part["applied"], used, limit))
        if used > limit:
            need = part["applied"] * 100 / limit
            problems.append((ref, f"{kind}: {part['applied']:g} on a rating of {part['rated']:g} is {used:.0f} %, limit {limit:g} %",
                             f"take a part rated {need:.3g} or more, or lower the stress (VER-07)"))
    if not data.get("parts"):
        problems.append(("record", '"parts" is empty', "list the stressed parts: supply and bulk capacitors, power resistors, diodes, switches, inductors, fuses"))
    return rows, problems


def derating_table(rows):
    lines = ["| Part | Kind | Rated | Applied | Used % | Limit % |", "| :-- | :-- | --: | --: | --: | --: |"]
    lines += [f"| {r} | {k} | {a:g} | {b:g} | {u:.0f} | {limit:g} |" for r, k, a, b, u, limit in sorted(rows, key=lambda x: -x[4] / x[5])]
    return "\n".join(lines) + "\n"


def _formula(text, names):
    """Check the formula once: only numbers, the given names, + - * / ** and the functions above."""
    tree = ast.parse(text, mode="eval")
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            if node.id not in names and node.id not in FUNCTIONS:
                raise ValueError(f"{node.id!r} is not in \"values\".")
        elif isinstance(node, ast.Call):
            if not (isinstance(node.func, ast.Name) and node.func.id in FUNCTIONS and not node.keywords):
                raise ValueError("only sqrt, log, log10, exp, abs, min and max can be called.")
        elif not isinstance(node, (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant, ast.Load, ast.Add, ast.Sub, ast.Mult,
                                   ast.Div, ast.Pow, ast.USub, ast.UAdd)):
            raise ValueError(f"{type(node).__name__} is not allowed in a formula.")
        elif isinstance(node, ast.Constant) and not _number(node.value):
            raise ValueError("only numbers are allowed in a formula.")
    return compile(tree, "<formula>", "eval")


def tolerance(data):
    """Return (rows, problems). A row: name, unit, lowest, nominal, highest, min, max, the value that moves it most."""
    rows, problems = [], []
    for i, item in enumerate(data.get("circuits") or [], 1):
        name = item.get("name") if isinstance(item, dict) else None
        values = item.get("values") if isinstance(item, dict) else None
        where = name or f"circuit {i}"
        if not (name and isinstance(item.get("formula"), str) and isinstance(values, dict) and values):
            problems.append((where, 'needs "name", "formula" and "values"', 'e.g. "formula": "vref * (1 + rt / rb)", "values": {"vref": [0.8, 1.5], "rt": [31600, 1], "rb": [10000, 1]}'))
            continue
        pairs = {}
        for key, value in values.items():
            pair = value if isinstance(value, list) else [value, 0]
            if not (len(pair) == 2 and _number(pair[0]) and _number(pair[1]) and pair[1] >= 0):
                problems.append((where, f'value "{key}" must be [nominal, tolerance in %]', "add temperature drift and ageing to the tolerance"))
                pairs = None
                break
            pairs[key] = pair
        if pairs is None:
            continue
        if len(pairs) > MAX_VALUES:
            problems.append((where, f"more than {MAX_VALUES} values", "split the circuit into two formulas"))
            continue
        try:
            code = _formula(item["formula"], pairs)
            run = lambda env: float(eval(code, {"__builtins__": {}}, {**FUNCTIONS, **env}))  # noqa: S307 - checked by _formula
            nominal = run({k: v[0] for k, v in pairs.items()})
            keys = list(pairs)
            corners = [(run({k: pairs[k][0] * (1 + s * pairs[k][1] / 100) for k, s in zip(keys, signs)}), signs)
                       for signs in itertools.product((-1, 1), repeat=len(keys))]
        except (ValueError, SyntaxError, ZeroDivisionError, OverflowError, TypeError) as exc:
            problems.append((where, f"formula cannot be worked out: {exc}", "check the formula and the values"))
            continue
        low, high = min(c[0] for c in corners), max(c[0] for c in corners)
        swing = {k: abs(run({**{x: pairs[x][0] for x in keys}, k: pairs[k][0] * (1 + pairs[k][1] / 100)}) - nominal) for k in keys}
        worst = max(swing, key=swing.get)
        rows.append((name, item.get("unit", ""), low, nominal, high, item.get("min"), item.get("max"), worst))
        for bound, value, word in ((item.get("min"), low, "below"), (item.get("max"), high, "above")):
            if _number(bound) and (value < bound if word == "below" else value > bound):
                problems.append((name, f"worst case {value:.4g} {item.get('unit', '')} is {word} the limit {bound:g}".replace("  ", " "),
                                 f"tighten {worst} (it moves the result most) or change the nominal values (VER-07)"))
        if not (_number(item.get("min")) or _number(item.get("max"))):
            problems.append((name, 'no "min" or "max"', "write the limit the circuit must keep (from the datasheet or the requirement)"))
    if not data.get("circuits"):
        problems.append(("record", '"circuits" is empty', "list dividers, filters, thresholds and current limits whose value matters"))
    return rows, problems


def tolerance_table(rows):
    lines = ["| Circuit | Lowest | Nominal | Highest | Limit | Moves it most |", "| :-- | --: | --: | --: | :-- | :-- |"]
    for name, unit, low, nominal, high, least, most, worst in rows:
        limit = " … ".join(f"{v:g}" if _number(v) else "" for v in (least, most))
        lines.append(f"| {name} | {low:.4g} | {nominal:.4g} | {high:.4g} | {limit} {unit} | {worst} |")
    return "\n".join(lines) + "\n"
