"""Turn files exported by any EDA tool into the standard release files (section 09).

Used by `projectctl.py export-pnp` and `projectctl.py collect-outputs`. Standard
library only; XLSX/PDF use the optional helpers in bom_export.py. Nothing here
opens or changes design files. The only tool this runs is kicad-cli, and only
with `collect-outputs --kicad-pcb/--kicad-sch`; every other EDA exports by hand
(or with its own job file) and this module collects and renames the result.
"""

import csv
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

# --------------------------------------------------------------------- PnP
# Column aliases seen in KiCad, Altium, EasyEDA (Std/Pro), OrCAD/Allegro, Eagle/Fusion
# CSV/TXT exports and in generic assembler templates. Compared lower-case without
# spaces, underscores, dashes, dots and unit brackets.
PNP_ALIASES = {
    "Designator": ("designator", "ref", "refdes", "reference", "part", "partname", "component"),
    "Mid X": ("midx", "centerx", "centrex", "posx", "x", "locationx", "xmm", "placementx", "symx", "refx"),
    "Mid Y": ("midy", "centery", "centrey", "posy", "y", "locationy", "ymm", "placementy", "symy", "refy"),
    "Rotation": ("rotation", "rot", "angle", "orientation", "rotate", "symrotate", "theta"),
    "Layer": ("layer", "side", "tb", "mirror", "symmirror", "placementside", "boardside"),
    "Description": ("description", "comment", "val", "value", "partvalue"),
    "Package": ("package", "footprint", "pattern", "pcbfootprint", "symbolname", "case"),
}
# Prefer centre columns over reference/pad columns when a file has both.
PNP_PREFER = {"Mid X": ("midx", "centerx", "centrex"), "Mid Y": ("midy", "centery", "centrey")}
TOP = {"top", "t", "toplayer", "front", "f", "fcu", "f.cu", "component", "cmp"}
BOTTOM = {"bottom", "bot", "b", "bottomlayer", "back", "bcu", "b.cu", "solder", "sol"}
MIRRORED = {"yes", "y", "1", "true", "mirrored", "m"}
PNP_CSV = ("Designator", "Mid X", "Mid Y", "Layer", "Rotation")
PNP_EXTRA = ("Description", "Package")


def _norm(name):
    name = re.sub(r"\(.*?\)|\[.*?\]", "", name or "")
    return re.sub(r"[\s_\-.\"'#]", "", name).lower()


def _unit_of(name):
    text = (name or "").lower()
    if "mil" in text:
        return "mil"
    if re.search(r"\(in(ch)?\)|\[in(ch)?\]", text):
        return "in"
    return "mm"


def _decode(raw):
    for enc in ("utf-8-sig", "utf-16"):
        try:
            text = raw.decode(enc)
            if enc == "utf-16" or "\x00" not in text:
                return text
        except UnicodeError:
            continue
    return raw.decode("latin-1")


def _split(line, delim):
    if delim == "ws":
        return line.split()
    return next(csv.reader([line], delimiter=delim), [])


def _find_columns(cells):
    """Map our column names to indexes in one header line, or None if it is not a PnP header."""
    names = [_norm(c) for c in cells]
    found = {}
    for ours, aliases in PNP_ALIASES.items():
        preferred = PNP_PREFER.get(ours, ())
        for alias in preferred + aliases:
            if alias in names:
                found[ours] = names.index(alias)
                break
    if all(k in found for k in ("Designator", "Mid X", "Mid Y")):
        return found
    return None


def _number(text, unit):
    value = (text or "").strip().lower().replace(" ", "")
    if "," in value and "." not in value:  # decimal comma (e.g. 12,70)
        value = value.replace(",", ".")
    for suffix, factor in (("mm", 1.0), ("mil", 0.0254), ("in", 25.4)):
        if value.endswith(suffix):
            return float(value[: -len(suffix)]) * factor
    return float(value) * {"mm": 1.0, "mil": 0.0254, "in": 25.4}[unit]


def read_pnp(path, default_layer=None):
    """Read a PnP/CPL/.pos/.mnt export; return ([row dicts with PNP_CSV + PNP_EXTRA], notes).

    Accepts comma, semicolon, tab or space separated files with title lines before
    the header (Altium, EasyEDA), UTF-16 (EasyEDA), units in the header or values
    (mm, mil, inch), and header-less Eagle .mnt/.mnb files (default_layer).
    """
    path = Path(path)
    text = _decode(path.read_bytes())
    lines = [ln.rstrip("\r\n") for ln in text.splitlines()]
    notes = []
    header_at, columns, delim, cells = None, None, None, None
    for i, line in enumerate(lines[:60]):
        stripped = line.lstrip("#").strip()
        if not stripped:
            continue
        for d in ("\t", ",", ";", "ws"):
            cells = _split(stripped, d)
            if len(cells) >= 3:
                columns = _find_columns(cells)
                if columns:
                    header_at, delim = i, d
                    break
        if columns:
            break
    rows = []
    if columns is None:
        # Eagle/Fusion mountsmd: "R1 12.70 5.08 90 10k 0603" without a header
        for line in lines:
            cells = line.split()
            if len(cells) >= 4 and not line.startswith("#"):
                try:
                    [float(c) for c in cells[1:4]]
                except ValueError:
                    if not rows:  # a text line before the data: an unknown header, not a mount file
                        raise ValueError(f"{path.name}: unknown PnP columns ({line.strip()[:80]}); rename them to "
                                         "Designator, Mid X, Mid Y, Layer, Rotation.") from None
                    continue
                rows.append({"Designator": cells[0], "Mid X": cells[1], "Mid Y": cells[2], "Rotation": cells[3],
                             "Layer": default_layer or "", "Description": cells[4] if len(cells) > 4 else "",
                             "Package": cells[5] if len(cells) > 5 else ""})
        if not rows:
            raise ValueError(f"{path.name}: no PnP header found (need designator, X and Y columns).")
        notes.append(f"{path.name}: no header; read as Eagle/Fusion mount file (designator x y rotation value package).")
        header_cells = None
    else:
        header_cells = _split(lines[header_at].lstrip("#").strip(), delim)
        units = {k: _unit_of(header_cells[i]) for k, i in columns.items() if k in ("Mid X", "Mid Y")}
        for line in lines[header_at + 1:]:
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            cells = _split(line.strip(), delim)
            if delim == "ws" and len(cells) > len(header_cells):  # KiCad .pos: values may hold spaces
                extra = len(cells) - len(header_cells)
                ival = columns.get("Description")
                if ival is not None:
                    cells[ival:ival + extra + 1] = [" ".join(cells[ival:ival + extra + 1])]
            row = {k: (cells[i].strip() if i < len(cells) else "") for k, i in columns.items()}
            row["_units"] = units
            rows.append(row)
    out = []
    for row in rows:
        units = row.pop("_units", {})
        ref = row.get("Designator", "").strip()
        if not ref or ref.lower().startswith("total"):
            continue
        layer_raw = (row.get("Layer") or default_layer or "").strip().lower().replace(" ", "")
        if columns and "Layer" in columns and "mirror" in _norm(header_cells[columns["Layer"]]):
            layer_raw = "bottom" if layer_raw in MIRRORED else "top"
        layer = "Top" if layer_raw in TOP else "Bottom" if layer_raw in BOTTOM else ""
        rec = {"Designator": ref, "Layer": layer,
               "Description": row.get("Description", "").strip(), "Package": row.get("Package", "").strip()}
        try:
            for k in ("Mid X", "Mid Y"):
                rec[k] = f"{_number(row.get(k), units.get(k, 'mm')):.4f}".rstrip("0").rstrip(".")
            rot = _number(row.get("Rotation") or "0", "mm") % 360
            rec["Rotation"] = f"{rot:.2f}".rstrip("0").rstrip(".")
        except ValueError:
            raise ValueError(f"{path.name}: {ref} has a non-numeric X, Y or rotation.") from None
        out.append(rec)
    if any(_unit_of(c) != "mm" for c in (header_cells or []) if _norm(c) in ("midx", "centerx", "posx", "x")):
        notes.append(f"{path.name}: coordinates converted to mm.")
    return out, notes


def _sort_key(row, natural_key):
    return (row["Layer"] != "Top", natural_key(row["Designator"]))


def export_pnp(pnp_files, out_dir, prefix, info, natural_key, bom_rows=None, layer=None, logo=None, pdf=True,
               force=False, fill_xlsx=None, to_pdf=None):
    """Write <prefix>_PnP.csv/.txt/.xlsx/.pdf; return (written, notes)."""
    notes, rows = [], []
    for path in pnp_files:
        part, n = read_pnp(path, layer)
        rows += part
        notes += n
    bom = bom_rows or {}
    removed = []
    if bom:
        keep = []
        for row in rows:
            info_row = bom.get(row["Designator"])
            if info_row and info_row["dnp"]:
                removed.append(row["Designator"])
                continue
            if info_row:
                row["Description"] = info_row["description"] or row["Description"]
                row["Package"] = info_row["package"] or row["Package"]
            keep.append(row)
        rows = keep
    if removed:
        notes.append(f"DNP removed from PnP (REL-03): {', '.join(sorted(removed, key=natural_key))}.")
    rows.sort(key=lambda r: _sort_key(r, natural_key))
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {k: out_dir / f"{prefix}_PnP{k}" for k in (".csv", ".txt", ".xlsx", ".pdf")}
    sources = {Path(p).resolve() for p in pnp_files}
    if sources & {p.resolve() for p in paths.values()}:
        raise ValueError("Input and output are the same file; keep the EDA export outside the output names.")
    existing = [p.name for p in paths.values() if p.exists()]
    if existing and not force:
        raise FileExistsError(f"Already there: {', '.join(existing)}. Use --force to overwrite.")
    header = list(PNP_CSV) + [c for c in PNP_EXTRA if any(r.get(c) for r in rows)]
    for key, delim in ((".csv", ","), (".txt", "\t")):
        with paths[key].open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, delimiter=delim)
            writer.writerow(header)
            for row in rows:
                writer.writerow([row.get(h, "") for h in header])
    written = [paths[".csv"], paths[".txt"]]
    try:
        import openpyxl  # noqa: F401
    except ImportError:
        notes.append("XLSX skipped: install openpyxl (pip install openpyxl), or paste the CSV into "
                     "Manufacturing/templates/pnp.xlsx at row 10.")
        return written, notes
    note = fill_xlsx(paths[".xlsx"], info, rows, logo)
    written.append(paths[".xlsx"])
    if note:
        notes.append(note)
    if pdf:
        note = to_pdf([paths[".xlsx"]], out_dir)
        if note:
            notes.append(note)
        elif paths[".pdf"].exists():
            written.append(paths[".pdf"])
    return written, notes


# ----------------------------------------------------------- Gerber check
# Layer roles by file extension (Protel/Altium/EasyEDA/Eagle/OrCAD) or name part (KiCad, Gerber X2).
GERBER_ROLES = {
    "copper top": (".gtl", "f_cu", "-f.cu", "copper_top", "toplayer", "top_layer", ".cmp"),
    "copper bottom": (".gbl", "b_cu", "-b.cu", "copper_bottom", "bottomlayer", "bottom_layer", ".sol"),
    "outline": (".gko", ".gm1", ".gml", "edge_cuts", "edge.cuts", "outline", "boardoutline", ".dim", "profile",
                "mechanical1", ".gm"),
    "drill": (".drl", ".xln", ".exc", ".drd", "drill", ".ncd", "-pth", "-npth", ".txt"),
}


def gerber_problems(names):
    """Return the missing basic layers in a list of Gerber/drill file names (warnings, not errors)."""
    low = [n.lower() for n in names]
    return [role for role, keys in GERBER_ROLES.items() if not any(k in n for n in low for k in keys)]


def _zip_dir(folder, zip_path):
    files = sorted(p for p in Path(folder).rglob("*") if p.is_file())
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in files:
            zf.write(p, p.relative_to(folder).as_posix())
    return [p.name for p in files]


# ------------------------------------------------------------- KiCad (optional)
def _schpdf():
    try:
        import schpdf
    except ImportError:
        from scripts import schpdf
    return schpdf


def _credit():
    try:
        import credit
    except ImportError:
        from scripts import credit
    return credit


def find_kicad_cli():
    path = shutil.which("kicad-cli")
    if path:
        return path
    candidates = [Path(r"C:\Program Files\KiCad") / v / "bin" / "kicad-cli.exe" for v in ("10.0", "9.0", "8.0")]
    candidates += [Path("/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli")]
    return next((str(p) for p in candidates if p.exists()), None)


def _run(cmd):
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if result.returncode != 0:
        raise RuntimeError(f"{Path(cmd[0]).name} {cmd[1]} {cmd[2]} failed: "
                           f"{(result.stderr or result.stdout).strip()[:300]}")


def kicad_export(pcb, sch, work, renders=True):
    """Export raw files with kicad-cli into work/; return ({role: path}, notes)."""
    cli = find_kicad_cli()
    if not cli:
        raise RuntimeError("kicad-cli not found; install KiCad 8+ or export by hand and use --gerber/--sch/--step.")
    work = Path(work)
    found, notes = {}, []
    if pcb:
        gerb = work / "gerber"
        gerb.mkdir(parents=True, exist_ok=True)
        _run([cli, "pcb", "export", "gerbers", "--output", str(gerb) + "/", str(pcb)])
        _run([cli, "pcb", "export", "drill", "--output", str(gerb) + "/", "--format", "excellon",
              "--excellon-separate-th", "--generate-map", "--map-format", "gerberx2", str(pcb)])
        found["gerber"] = gerb
        step = work / "board.step"
        try:
            _run([cli, "pcb", "export", "step", "--subst-models", "--output", str(step), str(pcb)])
            found["step"] = step
        except RuntimeError as exc:
            notes.append(f"STEP skipped: {exc}")
        if renders:
            for role, args in (("render-iso", ["--side", "top", "--rotate", "-35,0,25", "--perspective"]),
                               ("render-top", ["--side", "top"]), ("render-bottom", ["--side", "bottom"])):
                png = work / f"{role}.png"
                try:  # KiCad 9+
                    _run([cli, "pcb", "render", *args, "--quality", "high", "--width", "1920", "--height", "1080",
                          "--output", str(png), str(pcb)])
                    _credit().stamp_image(png)
                    found[role] = png
                except RuntimeError:
                    notes.append("3D renders skipped: needs KiCad 9+ (kicad-cli pcb render).")
                    break
    if sch:
        pdf = work / "sch.pdf"
        try:
            _schpdf().kicad_pdf(cli, _run, sch, pdf)
        except ValueError as exc:  # still a complete PDF, only not in SCH-15 order
            if not pdf.exists():
                _run([cli, "sch", "export", "pdf", "--output", str(pdf), str(sch)])
            notes.append(f"Schematic PDF order not fixed: {exc}")
        found["sch"] = pdf
    return found, notes


# ------------------------------------------------------------- collect
COLLECT = {  # role -> (output suffix, folder)
    "gerber": ("_Gerber.zip", "release"), "step": (".step", "release"), "sch": ("_SCH.pdf", "release"),
    "assy": ("_ASSY.pdf", "release"), "fab": ("_FAB{ext}", "release"),
    "render-iso": ("_PCB-3D-iso.png", "review"), "render-top": ("_PCB-3D-top.png", "review"),
    "render-bottom": ("_PCB-3D-bottom.png", "review"),
}


def collect(sources, release, review, prefix, force=False):
    """Copy/zip {role: path} into the standard names; return (written, notes)."""
    plan, notes = {}, []
    for role, src in sources.items():
        src = Path(src)
        if not src.exists():
            raise ValueError(f"{role}: {src} not found.")
        suffix, where = COLLECT[role]
        suffix = suffix.replace("{ext}", src.suffix.lower() or ".pdf")
        if role == "step" and src.suffix.lower() not in (".step", ".stp"):
            raise ValueError(f"step: {src.name} is not a .step/.stp file.")
        if role in ("sch", "assy") and src.suffix.lower() != ".pdf":
            raise ValueError(f"{role}: {src.name} is not a PDF.")
        plan[role] = (src, Path(release if where == "release" else review) / f"{prefix}{suffix}")
    existing = [dst.name for _, dst in plan.values() if dst.exists()]
    if existing and not force:
        raise FileExistsError(f"Already there: {', '.join(existing)}. Use --force to overwrite.")
    written = []
    for role, (src, dst) in plan.items():
        dst.parent.mkdir(parents=True, exist_ok=True)
        if role == "gerber":
            if src.is_dir():
                names = _zip_dir(src, dst)
            elif src.suffix.lower() == ".zip":
                with zipfile.ZipFile(src) as zf:
                    names = [Path(n).name for n in zf.namelist() if not n.endswith("/")]
                shutil.copyfile(src, dst)
            else:
                raise ValueError("gerber: give the folder with the Gerber and drill files, or a .zip.")
            if not names:
                raise ValueError("gerber: no files found.")
            missing = gerber_problems(names)
            if missing:
                notes.append(f"Gerber set may be incomplete, not found: {', '.join(missing)}. "
                             "Check the manufacturer's layer list (REL-03).")
        else:
            shutil.copyfile(src, dst)
            if dst.suffix.lower() == ".pdf":
                _credit().tag_pdf_file(dst)
        written.append(dst)
    return written, notes


def make_work_dir():
    return Path(tempfile.mkdtemp(prefix="hfa-export-"))
