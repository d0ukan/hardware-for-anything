"""Simulation and measurement results as pictures in the fixed style (VER-08, RF-09).

Used by `projectctl.py sparam` and `projectctl.py sim-plot`. `sparam` reads a Touchstone file
(.s1p/.s2p from a simulator, a VNA or a part manufacturer) and draws a Smith chart of S11/S22, the
magnitudes in dB over frequency and a table of the limits with pass or fail. `sim-plot` draws the
curves of a SPICE result table (LTspice text export, ngspice wrdata with a header) with their
minimum, maximum and end value and the same limit table. Only the standard library is needed for
the SVG; the PNG needs Pillow. Nothing is simulated here: the pictures show the given data.
"""

import cmath
import math
import re
from pathlib import Path

try:
    from blockdiagram import Box, Drawing, INK, MARGIN, MUTED, PAGES, SUB, TITLE_BOX, text_width
except ImportError:
    from scripts.blockdiagram import Box, Drawing, INK, MARGIN, MUTED, PAGES, SUB, TITLE_BOX, text_width

PAGE = "A4"
GRID, AXIS, FAIL, PASS = "#D5DAE1", "#98A2B3", "#B42318", "#15803D"
COLORS = {"S11": "#1D4ED8", "S22": "#7C3AED", "S21": "#15803D", "S12": "#B45309"}
SERIES = ("#1D4ED8", "#15803D", "#B45309", "#7C3AED")
SMALL = 1.5
MAX_LIMITS, MAX_SERIES = 6, 4
PREFIX = {"": 1.0, "f": 1e-15, "p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "m": 1e-3, "k": 1e3, "K": 1e3, "M": 1e6, "G": 1e9,
          "Meg": 1e6, "meg": 1e6}
NUMBER = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"
LIMIT = re.compile(rf"^\s*(.+?)\s*([<>])\s*({NUMBER})\s*(?:@\s*({NUMBER})\s*([a-zA-Zµ]*?)\s*-\s*({NUMBER})\s*([a-zA-Zµ]*?))?\s*$")


def _scale(text, unit):
    unit = re.sub(r"(?i)(hz|s|v|a)$", "", unit)
    if unit not in PREFIX:
        raise ValueError(f"Unknown unit in a limit: {unit!r}. Use k, M, G (or m, u, n for small values).")
    return float(text) * PREFIX[unit]


def parse_limits(texts):
    """'S11<-10@860M-876M' or 'V(out)<3.4' -> (name, operator, value, from, to)."""
    found = []
    for text in texts or ():
        match = LIMIT.match(text)
        if not match:
            raise ValueError(f"Limit not understood: {text!r}. Write e.g. S11<-10@860M-876M or V(out)>3.2@1m-5m.")
        name, op, value, a, ua, b, ub = match.groups()
        low, high = (_scale(a, ua or ub), _scale(b, ub or ua)) if a else (None, None)
        if a and low >= high and not ua:  # "10-1k": the first value has no prefix of its own
            low = _scale(a, "")
        if a and low >= high:
            raise ValueError(f"Limit {text!r}: the range must go from the lower to the higher value.")
        found.append((name, op, float(value), low, high))
    if len(found) > MAX_LIMITS:
        raise ValueError(f"At most {MAX_LIMITS} limits fit on the page.")
    return found


def si(value, unit="", digits=3):
    if value == 0:
        return f"0 {unit}".strip()
    for prefix, factor in (("G", 1e9), ("M", 1e6), ("k", 1e3), ("", 1.0), ("m", 1e-3), ("µ", 1e-6), ("n", 1e-9), ("p", 1e-12)):
        if abs(value) >= factor * 0.9995 or prefix == "p":
            return f"{value / factor:.{digits}g} {prefix}{unit}".strip()
    return f"{value:g} {unit}".strip()


def touchstone(path):
    """Return (frequencies in Hz, {name: [complex]}, reference ohm) of a .s1p or .s2p file."""
    path = Path(path)
    ports = {".s1p": 1, ".s2p": 2}.get(path.suffix.lower())
    if not ports:
        raise ValueError(f"{path.name}: give a Touchstone file with one or two ports (.s1p, .s2p).")
    unit, form, ref, numbers = 1e9, "MA", 50.0, []
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.split("!")[0].strip()
        if line.startswith("#"):
            words = line[1:].upper().split()
            for i, word in enumerate(words):
                if word in ("HZ", "KHZ", "MHZ", "GHZ"):
                    unit = {"HZ": 1.0, "KHZ": 1e3, "MHZ": 1e6, "GHZ": 1e9}[word]
                elif word in ("MA", "DB", "RI"):
                    form = word
                elif word in ("Y", "Z", "H", "G"):
                    raise ValueError(f"{path.name} holds {word} parameters; export S parameters.")
                elif word == "R" and i + 1 < len(words):
                    ref = float(words[i + 1])
        elif line and not line.startswith("["):
            try:
                numbers += [float(x) for x in line.replace(",", " ").split()]
            except ValueError:
                raise ValueError(f"{path.name}: not a number in {line[:40]!r}.") from None
    step = 1 + 2 * ports * ports
    names = ("S11",) if ports == 1 else ("S11", "S21", "S12", "S22")
    freqs, data = [], {name: [] for name in names}
    for i in range(0, len(numbers) - step + 1, step):
        f = numbers[i] * unit
        if freqs and f <= freqs[-1]:
            break  # noise data follows the S parameters
        freqs.append(f)
        for k, name in enumerate(names):
            a, b = numbers[i + 1 + 2 * k], numbers[i + 2 + 2 * k]
            data[name].append(complex(a, b) if form == "RI" else
                              cmath.rect(10 ** (a / 20) if form == "DB" else a, math.radians(b)))
    if len(freqs) < 2:
        raise ValueError(f"{path.name}: fewer than two frequency points found.")
    return freqs, data, ref


def table(path):
    """Return (x name, x values, {series: values}) of a SPICE result table with a header line."""
    rows = [r.strip() for r in Path(path).read_text(encoding="utf-8", errors="replace").splitlines() if r.strip()]
    if not rows:
        raise ValueError(f"{Path(path).name} is empty.")
    head = [h.strip() for h in re.split(r"[\t,;]| {2,}", rows[0]) if h.strip()]
    if len(head) < 2 and " " in rows[0]:
        head = rows[0].split()
    if len(head) < 2 or re.fullmatch(NUMBER, head[0]):
        raise ValueError(f"{Path(path).name} needs a header line with the names (LTspice: File > Export data as text; "
                         f"ngspice: set wr_vecnames and set wr_singlescale before wrdata).")
    columns = [[] for _ in head]
    for row in rows[1:]:
        cells = [c for c in re.split(r"[\t;]|,(?![^(]*\))| +", row) if c.strip()]
        if len(cells) < len(head):
            continue
        for column, cell in zip(columns, cells):
            match = re.search(NUMBER, cell)  # LTspice AC data: (magnitude dB, phase)
            if not match:
                raise ValueError(f"{Path(path).name}: not a number: {cell[:20]!r}.")
            column.append(float(match[0]))
    if len(columns[0]) < 2:
        raise ValueError(f"{Path(path).name}: fewer than two data rows found.")
    return head[0], columns[0], dict(zip(head[1:], columns[1:]))


def _db(value):
    return 20 * math.log10(max(abs(value), 1e-12))


def _within(xs, ys, low, high):
    """Values of a curve inside a range, with the two edge values interpolated."""
    low, high = xs[0] if low is None else low, xs[-1] if high is None else high
    found = [y for x, y in zip(xs, ys) if low <= x <= high]
    for edge in (low, high):
        for (x1, y1), (x2, y2) in zip(zip(xs, ys), zip(xs[1:], ys[1:])):
            if x1 < edge < x2:
                found.append(y1 + (y2 - y1) * (edge - x1) / (x2 - x1))
    return found


def judge(limits, xs, curves, unit, x_unit):
    """Rows (text, worst value text, passed) for the limit table; unknown names are an error."""
    rows = []
    for name, op, value, low, high in limits:
        key = next((k for k in curves if k.lower() == name.lower()), None)
        if key is None:
            raise ValueError(f"Limit on {name}: not in the data. There is: {', '.join(curves)}.")
        inside = _within(xs, curves[key], low, high)
        if not inside:
            raise ValueError(f"Limit on {name}: no data from {si(low, x_unit)} to {si(high, x_unit)}.")
        worst = max(inside) if op == "<" else min(inside)
        span = f" from {si(low, x_unit)} to {si(high, x_unit)}" if low is not None else ""
        rows.append((f"{key} {op} {value:g} {unit}{span}".replace("  ", " "), f"{worst:.3g} {unit}".strip(),
                     worst < value if op == "<" else worst > value))
    return rows


def _ticks(low, high, count=6):
    span = (high - low) or abs(high) or 1.0
    raw = span / count
    size = 10 ** math.floor(math.log10(raw))
    step = next(m * size for m in (1, 2, 5, 10) if m * size >= raw)
    first = math.ceil(low / step - 1e-9) * step
    return [round(first + i * step, 12) for i in range(int((high - first) / step + 1e-9) + 1)], step


def _panel(d, box, xs, curves, colors, x_unit, y_unit, log_x, marks=()):
    """Draw the axes and curves of one plot; `marks` are (from, to, level, color) limit lines."""
    values = [v for ys in curves.values() for v in ys] + [m[2] for m in marks]
    ticks, step = _ticks(min(values), max(values))
    low, high = min(ticks[0], min(values)), max(ticks[-1], max(values))
    if low < ticks[0]:
        ticks.insert(0, round(ticks[0] - step, 12))
        low = ticks[0]
    if high > ticks[-1]:
        ticks.append(round(ticks[-1] + step, 12))
        high = ticks[-1]
    if high == low:
        low, high = low - 1, high + 1
    log_x = log_x and xs[0] > 0

    def px(x):
        part = (math.log10(x / xs[0]) / math.log10(xs[-1] / xs[0])) if log_x else (x - xs[0]) / (xs[-1] - xs[0])
        return box.x + box.w * min(max(part, 0.0), 1.0)

    def py(y):
        return box.y + box.h * (1 - (y - low) / (high - low))
    for tick in ticks:
        d.line([(box.x, py(tick)), (box.x + box.w, py(tick))], GRID, 0.15)
        d.text(box.x - 2.5, py(tick), f"{tick:g}", SMALL, MUTED, False, "end")
    if log_x:
        decade = 10 ** math.floor(math.log10(xs[0]))
        x_ticks = [m * decade * 10 ** k for k in range(12) for m in (1, 2, 5) if xs[0] <= m * decade * 10 ** k <= xs[-1]]
    else:
        x_ticks = [t for t in _ticks(xs[0], xs[-1], 6)[0] if xs[0] <= t <= xs[-1]]
    for tick in x_ticks:
        d.line([(px(tick), box.y), (px(tick), box.y + box.h)], GRID, 0.15)
        d.text(px(tick), box.y + box.h + 3, si(tick, x_unit), SMALL, MUTED)
    d.line([(box.x, box.y), (box.x, box.y + box.h), (box.x + box.w, box.y + box.h)], AXIS, 0.3)
    if y_unit:
        d.text(box.x, box.y - 3, y_unit, SMALL, MUTED, False, "start")
    keep = max(1, len(xs) // 600)  # enough points for the page, small files
    for (name, ys), color in zip(curves.items(), colors):
        points = [(px(x), py(y)) for x, y in list(zip(xs, ys))[::keep]]
        if (len(xs) - 1) % keep:
            points.append((px(xs[-1]), py(ys[-1])))
        d.line(points, color, 0.4)
    for start, end, level, color in marks:
        d.line([(px(xs[0] if start is None else start), py(level)), (px(xs[-1] if end is None else end), py(level))], color, 0.5)


def _results(d, x, y, rows, width):
    if not rows:
        d.text(x, y, "No limits given: nothing was judged.", SUB, MUTED, False, "start")
        return
    for i, (text, worst, passed) in enumerate(rows):
        row = y + 5 * i
        d.text(x, row, text, SUB, INK, False, "start")
        d.text(x + width - 16, row, worst, SUB, INK, False, "end")
        d.text(x + width, row, "PASS" if passed else "FAIL", SUB, PASS if passed else FAIL, True, "end")


def _key(d, entries):
    cx, y = MARGIN, PAGES[PAGE][1] - MARGIN - TITLE_BOX[1] + 4
    for text, color in entries:
        d.line([(cx, y), (cx + 6, y)], color, 0.5)
        d.text(cx + 8, y, text, SUB, MUTED, False, "start")
        cx += 13 + text_width(text, SUB)


def _smith(d, cx, cy, r, ref):
    def at(z):
        g = (z - 1) / (z + 1)
        return cx + r * g.real, cy - r * g.imag
    angles = [math.pi * (i / 60 - 0.5) for i in range(1, 60)]
    for value in (0.2, 0.5, 1, 2, 5):
        d.line([at(complex(value, math.tan(a))) for a in angles] + [(cx + r, cy)], GRID, 0.15)
        for sign in (1, -1):
            d.line([at(complex(math.tan(a), sign * value)) for a in [math.pi / 2 * i / 40 for i in range(40)]] + [(cx + r, cy)], GRID, 0.15)
            x, y = at(complex(0, sign * value))
            edge = math.hypot(x - cx, y - cy) or 1
            d.text(cx + (x - cx) * (1 + 3.4 / edge), cy + (y - cy) * (1 + 3.4 / edge), f"{'+' if sign > 0 else '−'}j{value * ref:g}", SMALL, MUTED)
        d.text(at(complex(value, 0))[0] + 0.6, cy - 1.4, f"{value * ref:g}", SMALL, MUTED, False, "start")
    d.line([(cx - r, cy), (cx + r, cy)], GRID, 0.15)
    d.line([(cx + r * math.cos(a), cy + r * math.sin(a)) for a in [2 * math.pi * i / 120 for i in range(121)]], AXIS, 0.3)
    d.text(cx - r - 1.5, cy, "0", SMALL, MUTED, False, "end")
    d.text(cx + r + 1.5, cy, "∞", SMALL, MUTED, False, "start")


def layout_sparam(freqs, data, ref, limits, title):
    """Page with the Smith chart, the dB plot and the limit table; returns (drawing, limit rows)."""
    width, height = PAGES[PAGE]
    d = Drawing()
    d.text(MARGIN, MARGIN + 4, "S PARAMETERS", 3.6, INK, True, "start")
    d.text(MARGIN, MARGIN + 10, f"{title} · {si(freqs[0], 'Hz')} to {si(freqs[-1], 'Hz')} · {len(freqs)} points · Z0 {ref:g} Ω",
           SUB, MUTED, False, "start")
    radius, cx, cy = 56, MARGIN + 66, MARGIN + 80
    _smith(d, cx, cy, radius, ref)
    dbs = {name: [_db(v) for v in values] for name, values in data.items()}
    rows = judge(limits, freqs, dbs, "dB", "Hz")
    keep = max(1, len(freqs) // 400)
    for name in ("S11", "S22"):
        if name in data:
            points = [(cx + radius * min(abs(g), 1.0) * math.cos(cmath.phase(g)), cy - radius * min(abs(g), 1.0) * math.sin(cmath.phase(g)))
                      for g in data[name][::keep]]
            d.line(points, COLORS[name], 0.45)
    marks = sorted({f for _, _, _, low, high in limits for f in (low, high) if f and freqs[0] <= f <= freqs[-1]})
    best = min(range(len(freqs)), key=lambda i: abs(data["S11"][i]))
    marks = (marks or [freqs[0], freqs[-1]])[:4] + [freqs[best]]
    left = cx + radius + 22
    plot = Box(left + 8, MARGIN + 20, width - MARGIN - left - 10, 58)
    _panel(d, plot, freqs, dbs, [COLORS[n] for n in dbs], "Hz", "dB", freqs[-1] / freqs[0] > 100,
           [(low, high, value, FAIL) for _, _, value, low, high in limits])
    y = plot.y + plot.h + 12
    d.text(left, y, "MARKERS (S11)", SMALL, MUTED, True, "start")
    for n, f in enumerate(sorted(set(marks)), 1):
        i = min(range(len(freqs)), key=lambda k: abs(freqs[k] - f))
        g = data["S11"][i]
        z = ref * (1 + g) / (1 - g) if abs(1 - g) > 1e-9 else complex(math.inf, 0)
        x, yy = cx + radius * min(abs(g), 1.0) * math.cos(cmath.phase(g)), cy - radius * min(abs(g), 1.0) * math.sin(cmath.phase(g))
        d.rect(Box(x - 0.7, yy - 0.7, 1.4, 1.4), INK)
        d.text(x + 1.4 if n % 2 else x - 1.4, yy - 2 if n % 2 else yy + 2, str(n), SMALL, INK, True, "start" if n % 2 else "end")
        vswr = (1 + abs(g)) / (1 - abs(g)) if abs(g) < 1 else math.inf
        d.text(left, y + 5 * n, f"{n} · {si(freqs[i], 'Hz', 4)} · {dbs['S11'][i]:.1f} dB · VSWR {vswr:.2f} · "
               f"{z.real:.1f} {'+' if z.imag >= 0 else '−'} j{abs(z.imag):.1f} Ω" + (" · best match" if i == best else ""),
               SUB, INK, False, "start")
    y += 5 * len(set(marks)) + 9
    d.text(left, y, "LIMITS", SMALL, MUTED, True, "start")
    _results(d, left, y + 5, rows, width - MARGIN - left)
    _key(d, [(name, COLORS[name]) for name in dbs] + ([("Limit", FAIL)] if limits else []))
    return d, rows


def _beam(angles, gains):
    """(peak, its angle, 3 dB beamwidth or None when the cut never drops 3 dB)."""
    top = max(range(len(gains)), key=gains.__getitem__)
    n, width = len(gains), 0.0
    for step in (1, -1):
        i = top
        for _ in range(n):
            j = (i + step) % n
            if gains[j] < gains[top] - 3:
                break
            width += abs(angles[j] - angles[i]) if abs(angles[j] - angles[i]) < 180 else 0.0
            i = j
        else:
            return gains[top], angles[top], None
    return gains[top], angles[top], width


def layout_pattern(x_name, angles, curves, limits, title, min_peak=None):
    """Page with the polar radiation pattern (dBi over angle in degrees), peak, beamwidth and limits."""
    width, _ = PAGES[PAGE]
    if len(curves) > MAX_SERIES:
        raise ValueError(f"{len(curves)} cuts are too many for one picture; pick up to {MAX_SERIES} with --series.")
    if max(angles) - min(angles) > 360.5 or max(angles) - min(angles) < 10:
        raise ValueError("The first column must be the angle in degrees (a span of 10 to 360).")
    d = Drawing()
    d.text(MARGIN, MARGIN + 4, "RADIATION PATTERN", 3.6, INK, True, "start")
    d.text(MARGIN, MARGIN + 10, f"{title} · {x_name} {min(angles):g}° to {max(angles):g}° · {len(angles)} points · gain in dBi",
           SUB, MUTED, False, "start")
    rows = judge(limits, angles, curves, "dBi", "°")
    beams = {name: _beam(angles, ys) for name, ys in curves.items()}
    if min_peak is not None:
        best = max(b[0] for b in beams.values())
        rows.append((f"peak gain > {min_peak:g} dBi", f"{best:.3g} dBi", best > min_peak))
    top = 5 * math.ceil(max(b[0] for b in beams.values()) / 5)
    floor, radius, cx, cy = top - 30, 56, MARGIN + 66, MARGIN + 80

    def at(angle, gain):
        r = radius * min(max((gain - floor) / 30, 0.0), 1.0)
        return cx + r * math.sin(math.radians(angle)), cy - r * math.cos(math.radians(angle))
    for ring in range(1, 4):
        d.line([at(a, floor + 10 * ring) for a in range(0, 361, 3)], AXIS if ring == 3 else GRID, 0.3 if ring == 3 else 0.15)
        d.text(cx + 0.8, cy - radius * ring / 3 + 1.8, f"{floor + 10 * ring:g}", SMALL, MUTED, False, "start")
    for spoke in range(0, 360, 30):
        d.line([(cx, cy), at(spoke, top)], GRID, 0.15)
        x, y = at(spoke, top)
        d.text(cx + (x - cx) * (1 + 4.2 / radius), cy + (y - cy) * (1 + 4.2 / radius) + 0.5, f"{spoke}°", SMALL, MUTED)
    for i, (name, ys) in enumerate(curves.items()):
        d.line([at(a, g) for a, g in zip(angles, ys)], SERIES[i], 0.45)
    left = cx + radius + 22
    d.text(left, MARGIN + 24, "MEASURED", SMALL, MUTED, True, "start")
    for i, (name, (peak, angle, beam)) in enumerate(beams.items()):
        y = MARGIN + 30 + 11 * i
        d.line([(left, y), (left + 5, y)], SERIES[i], 0.5)
        d.text(left + 7, y, name[:28], SUB, INK, True, "start")
        d.text(left + 7, y + 4.5, f"peak {peak:.3g} dBi at {angle:g}° · min {min(curves[name]):.3g} dBi · 3 dB beamwidth "
               + ("none (never 3 dB down)" if beam is None else f"{beam:.0f}°"), SUB, MUTED, False, "start")
    y = MARGIN + 38 + 11 * len(curves)
    d.text(left, y, "LIMITS", SMALL, MUTED, True, "start")
    _results(d, left, y + 5, rows, width - MARGIN - left)
    d.text(left, y + 12 + 5 * max(len(rows), 1), f"Scale: outer ring {top:g} dBi, 10 dB per ring, centre {floor:g} dBi or less. 0° is up, clockwise.",
           SMALL, MUTED, False, "start")
    _key(d, [(name[:28], SERIES[i]) for i, name in enumerate(curves)])
    return d, rows


def layout_curves(x_name, xs, curves, limits, title, log_x=False, y_unit=""):
    """Page with the curves of a SPICE table, their min / max / end values and the limit table."""
    width, _ = PAGES[PAGE]
    if len(curves) > MAX_SERIES:
        raise ValueError(f"{len(curves)} curves are too many for one picture; pick up to {MAX_SERIES} with --series.")
    x_unit = "s" if x_name.lower().startswith("time") else "Hz" if x_name.lower().startswith("freq") else ""
    d = Drawing()
    d.text(MARGIN, MARGIN + 4, "SIMULATION RESULT", 3.6, INK, True, "start")
    d.text(MARGIN, MARGIN + 10, f"{title} · {x_name} {si(xs[0], x_unit)} to {si(xs[-1], x_unit)} · {len(xs)} points",
           SUB, MUTED, False, "start")
    rows = judge(limits, xs, curves, y_unit, x_unit)
    plot = Box(MARGIN + 14, MARGIN + 20, width - 2 * MARGIN - 110, 112)
    _panel(d, plot, xs, curves, SERIES, x_unit, y_unit, log_x, [(low, high, value, FAIL) for _, _, value, low, high in limits])
    left = plot.x + plot.w + 10
    d.text(left, plot.y, "MEASURED", SMALL, MUTED, True, "start")
    for i, (name, ys) in enumerate(curves.items()):
        d.line([(left, plot.y + 6 + 11 * i), (left + 5, plot.y + 6 + 11 * i)], SERIES[i], 0.5)
        d.text(left + 7, plot.y + 6 + 11 * i, name[:28], SUB, INK, True, "start")
        d.text(left + 7, plot.y + 10.5 + 11 * i, f"min {min(ys):.4g} · max {max(ys):.4g} · end {ys[-1]:.4g} {y_unit}".strip(),
               SUB, MUTED, False, "start")
    y = plot.y + 14 + 11 * len(curves)
    d.text(left, y, "LIMITS", SMALL, MUTED, True, "start")
    _results(d, left, y + 5, rows, width - MARGIN - left)
    _key(d, [(name[:28], SERIES[i]) for i, name in enumerate(curves)] + ([("Limit", FAIL)] if limits else []))
    return d, rows
