"""Picture of the real manufacturing files: Gerber layers and drill holes (VER-04).

Used by `projectctl.py gerber-preview`. Reads the RS-274X and Excellon files of a folder, draws
the top and the bottom view and names what is missing or lies outside the board outline. It is a
plain reader for a look before ordering: clear (negative) polarity and macro apertures other than
rounded rectangles are drawn simplified. The manufacturer's own viewer stays the final check.
"""

import math
import re
from pathlib import Path

try:
    from credit import COLOR as CREDIT_COLOR, CREDIT, stamp_image
except ImportError:
    from scripts.credit import COLOR as CREDIT_COLOR, CREDIT, stamp_image

ROLES = {"copper-top": ("gtl",), "copper-bottom": ("gbl",), "mask-top": ("gts",), "mask-bottom": ("gbs",),
         "silk-top": ("gto",), "silk-bottom": ("gbo",), "outline": ("gm1", "gko", "gml")}
NAMES = (("copper-top", r"F[._]Cu|top[._ -]?copper|toplayer"), ("copper-bottom", r"B[._]Cu|bottom[._ -]?copper|bottomlayer"),
         ("mask-top", r"F[._]Mask|top.?solder.?mask"), ("mask-bottom", r"B[._]Mask|bottom.?solder.?mask"),
         ("silk-top", r"F[._]Silk|top.?silk"), ("silk-bottom", r"B[._]Silk|bottom.?silk"),
         ("outline", r"Edge[._]Cuts|outline|profile|board.?edge"))
NEEDED = ("copper-top", "copper-bottom", "mask-top", "mask-bottom", "outline", "drill")
COLORS = {"board": "#1E5B3C", "copper": "#C9A24B", "mask": "#D9DCE0", "silk": "#FFFFFF", "outline": "#FFD23F", "drill": "#101418"}
ARC_STEP = math.radians(6)


def role_of(path, text):
    """Which layer a file is, from its X2 attribute, its extension or its name."""
    found = re.search(r"%TF\.FileFunction,([^*]+)\*%", text)
    if found:
        what = found[1].split(",")
        side = "top" if "Top" in what or "L1" in what and "Top" in what else "bottom" if "Bot" in what else ""
        kind = {"Copper": "copper", "Soldermask": "mask", "Legend": "silk", "Profile": "outline"}.get(what[0])
        if kind == "outline":
            return "outline"
        if kind and side:
            return f"{kind}-{side}"
        if kind:
            return None  # inner copper layer
    suffix = path.suffix.lower().lstrip(".")
    for role, endings in ROLES.items():
        if suffix in endings:
            return role
    if suffix in ("drl", "xln", "drd") or text.lstrip().startswith("M48"):
        return "drill"
    for role, pattern in NAMES:
        if re.search(pattern, path.stem, re.I):
            return role
    return None


def _aperture(code, macros):
    """Aperture definition -> (round, width, height)."""
    shape, _, numbers = code.partition(",")
    values = [float(v) for v in re.findall(r"-?\d*\.?\d+(?:[eE][-+]?\d+)?", numbers)]
    if shape == "C" and values:
        return True, values[0], values[0]
    if shape in ("R", "O") and len(values) > 1:
        return shape == "O", values[0], values[1]
    if shape == "RoundRect" and len(values) >= 9:
        xs, ys = values[1:9:2], values[2:9:2]
        return False, max(xs) - min(xs) + 2 * values[0], max(ys) - min(ys) + 2 * values[0]
    return True, (values[0] if values else 0.2), (values[0] if values else 0.2)


def read_gerber(text):
    """Shapes of one layer in mm: ('line', x1, y1, x2, y2, w), ('dot', x, y, w, h, round), ('poly', [(x, y) …])."""
    unit, digits, shapes, tools, macros = 1.0, 6, [], {}, set()
    x = y = 0.0
    tool, mode, region, path, down = None, 1, False, [], False
    for block in re.findall(r"%[^%]*%|[^*%]+\*", text.replace("\n", "").replace("\r", "")):
        block = block.strip("%").rstrip("*")
        if block.startswith("MO"):
            unit = 25.4 if block[2:4] == "IN" else 1.0
        elif block.startswith("FS"):
            digits = int((re.search(r"X\d(\d)", block) or [0, "6"])[1])
        elif block.startswith("ADD"):
            found = re.match(r"ADD(\d+)(.*)", block)
            tools[int(found[1])] = _aperture(found[2], macros)
        elif block.startswith("G36"):
            region, path = True, []
        elif block.startswith("G37"):
            if len(path) > 2:
                shapes.append(("poly", path))
            region, path = False, []
        else:
            for command in block.split("*"):
                found = re.match(r"^(?:G0?([123]))?(?:X(-?\d+))?(?:Y(-?\d+))?(?:I(-?\d+))?(?:J(-?\d+))?(?:D0?([123]))?$", command)
                if not found:
                    select = re.match(r"^(?:G54)?D(\d+)$", command)
                    if select and int(select[1]) >= 10:
                        tool = tools.get(int(select[1]))
                    continue
                g, nx, ny, ni, nj, d = found.groups()
                if g:
                    mode = int(g)
                if not (nx or ny or d):
                    continue
                scale = unit / 10 ** digits
                tx, ty = (int(nx) * scale if nx else x), (int(ny) * scale if ny else y)
                d = int(d) if d else (1 if down else 2)
                down = d == 1
                points = [(tx, ty)]
                if d == 1 and mode in (2, 3) and (ni or nj):
                    cx, cy = x + int(ni or 0) * scale, y + int(nj or 0) * scale
                    a, b, r = math.atan2(y - cy, x - cx), math.atan2(ty - cy, tx - cx), math.hypot(x - cx, y - cy)
                    sweep = (a - b) % (2 * math.pi) if mode == 2 else (b - a) % (2 * math.pi)
                    sweep = sweep or 2 * math.pi
                    steps = max(2, int(sweep / ARC_STEP))
                    turn = -1 if mode == 2 else 1
                    points = [(cx + r * math.cos(a + turn * sweep * k / steps), cy + r * math.sin(a + turn * sweep * k / steps))
                              for k in range(1, steps)] + [(tx, ty)]
                if region:
                    if d == 2 and len(path) > 2:
                        shapes.append(("poly", path))
                    path = [(tx, ty)] if d == 2 else (path or [(x, y)]) + points
                elif d == 1 and tool:
                    last = (x, y)
                    for point in points:
                        shapes.append(("line", last[0], last[1], point[0], point[1], tool[1] * unit))
                        last = point
                elif d == 3 and tool:
                    shapes.append(("dot", tx, ty, tool[1] * unit, tool[2] * unit, tool[0]))
                x, y = tx, ty
    return shapes


def read_drill(text):
    """Holes of an Excellon file: [('dot', x, y, d, d, True)]."""
    unit, tools, size, holes, places = 1.0, {}, 0.3, [], 3
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("INCH"):
            unit, places = 25.4, 4
        elif line.startswith("METRIC"):
            unit, places = 1.0, 3
        found = re.match(r"^T(\d+)C([\d.]+)", line)
        if found:
            tools[int(found[1])] = float(found[2]) * unit
        elif re.match(r"^T\d+$", line):
            size = tools.get(int(line[1:]), size)
        elif re.match(r"^(G85)?X-?[\d.]+Y-?[\d.]+", line):
            first = re.match(r"^X(-?[\d.]+)Y(-?[\d.]+)", line)
            if first:
                value = [float(v) if "." in v else int(v) / 10 ** places for v in first.groups()]
                holes.append(("dot", value[0] * unit, value[1] * unit, size, size, True))
    return holes


def _box(shapes):
    xs, ys = [], []
    for shape in shapes:
        if shape[0] == "line":
            xs += [shape[1] - shape[5] / 2, shape[3] + shape[5] / 2, shape[1] + shape[5] / 2, shape[3] - shape[5] / 2]
            ys += [shape[2] - shape[5] / 2, shape[4] + shape[5] / 2, shape[2] + shape[5] / 2, shape[4] - shape[5] / 2]
        elif shape[0] == "dot":
            xs += [shape[1] - shape[3] / 2, shape[1] + shape[3] / 2]
            ys += [shape[2] - shape[4] / 2, shape[2] + shape[4] / 2]
        else:
            xs += [p[0] for p in shape[1]]
            ys += [p[1] for p in shape[1]]
    return (min(xs), min(ys), max(xs), max(ys)) if xs else None


def load(folder):
    """Return ({role: shapes}, {role: file name}, problems, notes) for the files of a folder."""
    layers, files, problems, notes, skipped = {}, {}, [], [], []
    for path in sorted(Path(folder).iterdir()):
        if not path.is_file() or path.suffix.lower() in (".zip", ".csv", ".pdf", ".png", ".svg", ".md", ".json", ".xlsx", ".step", ".sha256"):
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if not (text.lstrip().startswith("M48") or "%FS" in text[:4000] or re.search(r"%MO(MM|IN)\*%", text[:4000])):
            continue
        role = role_of(path, text)
        if not role:
            skipped.append(path.name)
            continue
        shapes = read_drill(text) if role == "drill" else read_gerber(text)
        if "%LPC" in text:
            notes.append(f"{path.name}: has clear (negative) areas; they are drawn as copper.")
        if role in layers and role != "drill":
            notes.append(f"{path.name}: second file for {role}; {files[role]} is drawn.")
            continue
        layers[role] = layers.get(role, []) + shapes
        files[role] = path.name
        if not shapes and role in NEEDED:
            problems.append((path.name, "nothing drawn in this file", "export it again (VER-04)"))
    if skipped:
        notes.append(f"{len(skipped)} files not drawn (inner layers, paste, drawings): {', '.join(skipped[:4])}" + (" …" if len(skipped) > 4 else "") + ".")
    for role in NEEDED:
        if role not in layers:
            problems.append((role, "no file for it in this folder", "export it; a one-sided board still needs both copper and mask files"))
    edge = _box(layers.get("outline", []))
    if edge:
        for role, shapes in layers.items():
            box = _box(shapes)
            if role in NEEDED and role != "outline" and box and (box[0] < edge[0] - 0.2 or box[1] < edge[1] - 0.2 or box[2] > edge[2] + 0.2 or box[3] > edge[3] + 0.2):
                problems.append((files[role], f"reaches outside the board outline ({box[2] - box[0]:.1f} × {box[3] - box[1]:.1f} mm against "
                                 f"{edge[2] - edge[0]:.1f} × {edge[3] - edge[1]:.1f} mm)", "same origin and units for every file; export all in one run"))
        notes.append(f"Board {edge[2] - edge[0]:.2f} × {edge[3] - edge[1]:.2f} mm, {len(layers.get('drill', []))} holes.")
    return layers, files, problems, notes


def _stack(layers, side):
    return [(layers.get(f"copper-{side}", []), COLORS["copper"]), (layers.get(f"mask-{side}", []), COLORS["mask"]),
            (layers.get(f"silk-{side}", []), COLORS["silk"]), (layers.get("outline", []), COLORS["outline"]),
            (layers.get("drill", []), COLORS["drill"])]


def to_svg(layers, side):
    box = _box([s for shapes in layers.values() for s in shapes])
    x0, y0, w, h = box[0] - 2, box[1] - 2, box[2] - box[0] + 4, box[3] - box[1] + 4
    flip = f"translate({2 * x0 + w:.3f},{2 * y0 + h:.3f}) scale(-1,-1)" if side == "bottom" else f"translate(0,{2 * y0 + h:.3f}) scale(1,-1)"
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0:.3f} {y0:.3f} {w:.3f} {h:.3f}" width="{w * 8:.0f}" height="{h * 8:.0f}" font-family="Arial, Helvetica, sans-serif">',
           f'<rect x="{x0:.3f}" y="{y0:.3f}" width="{w:.3f}" height="{h:.3f}" fill="{COLORS["board"]}"/>', f'<g transform="{flip}">']
    for shapes, color in _stack(layers, side):
        out.append(f'<g fill="{color}" stroke="{color}" stroke-linecap="round" stroke-linejoin="round">')
        for shape in shapes:
            if shape[0] == "line":
                out.append(f'<path d="M{shape[1]:.3f} {shape[2]:.3f}L{shape[3]:.3f} {shape[4]:.3f}" stroke-width="{max(shape[5], 0.05):.3f}" fill="none"/>')
            elif shape[0] == "dot" and shape[5]:
                out.append(f'<rect x="{shape[1] - shape[3] / 2:.3f}" y="{shape[2] - shape[4] / 2:.3f}" width="{shape[3]:.3f}" height="{shape[4]:.3f}" '
                           f'rx="{min(shape[3], shape[4]) / 2:.3f}" stroke="none"/>')
            elif shape[0] == "dot":
                out.append(f'<rect x="{shape[1] - shape[3] / 2:.3f}" y="{shape[2] - shape[4] / 2:.3f}" width="{shape[3]:.3f}" height="{shape[4]:.3f}" stroke="none"/>')
            else:
                out.append('<path d="M' + "L".join(f"{x:.3f} {y:.3f}" for x, y in shape[1]) + 'Z" stroke="none"/>')
        out.append("</g>")
    out += ["</g>", f'<text x="{x0 + 0.5:.3f}" y="{y0 + h - 0.5:.3f}" font-size="1" fill="{CREDIT_COLOR}">{CREDIT}</text>', "</svg>"]
    return "\n".join(out) + "\n"


def to_png(layers, side, path, width=2000):
    """Draw the same view with Pillow; returns a note when Pillow is missing."""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return "PNG skipped: Pillow is not installed (pip install pillow)."
    box = _box([s for shapes in layers.values() for s in shapes])
    x0, y0, w, h = box[0] - 2, box[1] - 2, box[2] - box[0] + 4, box[3] - box[1] + 4
    k = min(width / w, 40.0)
    image = Image.new("RGB", (max(1, round(w * k)), max(1, round(h * k))), COLORS["board"])
    draw = ImageDraw.Draw(image)

    def px(x, y):
        return ((x0 + w - x) if side == "bottom" else (x - x0)) * k, (y0 + h - y) * k
    for shapes, color in _stack(layers, side):
        for shape in shapes:
            if shape[0] == "line":
                a, b, r = px(shape[1], shape[2]), px(shape[3], shape[4]), max(shape[5] * k / 2, 0.5)
                draw.line([a, b], fill=color, width=max(1, round(2 * r)))
                for p in (a, b):
                    draw.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=color)
            elif shape[0] == "dot":
                c, rw, rh = px(shape[1], shape[2]), shape[3] * k / 2, shape[4] * k / 2
                area = [c[0] - rw, c[1] - rh, c[0] + rw, c[1] + rh]
                if shape[5] and abs(rw - rh) < 0.01:
                    draw.ellipse(area, fill=color)
                elif shape[5]:
                    draw.rounded_rectangle(area, radius=min(rw, rh), fill=color)
                else:
                    draw.rectangle(area, fill=color)
            else:
                draw.polygon([px(x, y) for x, y in shape[1]], fill=color)
    image.save(path)
    stamp_image(path)
    return ""
