"""Write the release BOM files from one checked BOM CSV (section 09 layout).

Used by `projectctl.py export-bom`. Always writes the grouped CSV files with the
standard library. Writes the XLSX files from Manufacturing/templates/*.xlsx when
the optional `openpyxl` package is installed (logo also needs `Pillow`), and the
PDFs when LibreOffice is installed. Missing optional tools never fail the
command; it prints what was skipped and how to add it.
"""

import csv
import re
import shutil
import subprocess
from pathlib import Path

TEMPLATES = Path(__file__).resolve().parents[1] / "Manufacturing" / "templates"
FIRST_ROW = 10  # first data row in the XLSX templates
DNP_TRUE = {"yes", "y", "true", "1", "dnp", "x"}
GROUP_KEEP = ("Comment", "Description", "Footprint", "Package", "Manufacturer", "Alternate MPN",
              "Alternate Manufacturer", "LCSC Part #", "Supplier", "Supplier PN", "Lifecycle", "Stock", "Checked",
              "Notes", "Unit Price", "Link")
# XLSX column -> input CSV column(s), first non-empty wins
XLSX_MAP = {
    "Designator": ("Designator",), "Description": ("Description", "Comment"), "Package": ("Package", "Footprint"),
    "Qty": ("Qty",), "Manufacturer#1": ("Manufacturer",), "Manufacturer#1 PN": ("MPN",),
    "Manufacturer#2": ("Alternate Manufacturer",), "Manufacturer#2 PN": ("Alternate MPN",),
    "Lifecycle": ("Lifecycle",), "Stock": ("Stock",), "Unit price": ("Unit Price", "Unit price"),
    "Checked on": ("Checked",), "DNP": ("DNP",), "Notes": ("Notes",), "LCSC Part #": ("LCSC Part #",),
}
LINK_COLUMNS = ("Link", "URL", "Supplier Link")
KNOWN = {c for cols in XLSX_MAP.values() for c in cols} | set(LINK_COLUMNS) | {"Supplier", "Supplier PN"}
SUPPLIER_CSV = ("Designator", "Manufacturer", "MPN", "Qty")
SUPPLIER_ALT = ("Alternate Manufacturer", "Alternate MPN")
NO_ALT = {"", "n/a", "na", "-", "—", "no alternate", "muadil yok"}
GREY = "D9D9D9"


def natural_key(ref):
    match = re.match(r"^([A-Za-z_]*)(\d*)(.*)$", ref)
    prefix, number, rest = match.groups()
    return (prefix.upper(), int(number) if number else -1, rest)


def is_dnp(row):
    return (row.get("DNP") or "").strip().lower() in DNP_TRUE


def group_rows(header, rows, split):
    """One row per (MPN, DNP); designators merged in natural order; Qty = count."""
    groups, order = {}, []
    warnings = []
    for line, row in rows:
        mpn = (row.get("MPN") or "").strip()
        refs = split(row.get("Designator"))
        key = (mpn.upper() or f"#line{line}", is_dnp(row))
        if key not in groups:
            groups[key] = {"row": dict(row), "refs": []}
            order.append(key)
        else:
            first = groups[key]["row"]
            for col in GROUP_KEEP:
                a, b = (first.get(col) or "").strip(), (row.get(col) or "").strip()
                if a and b and a != b:
                    warnings.append(f"line {line}: {mpn} has a different {col} ({b!r} vs {a!r}); kept the first.")
                elif b and not a:
                    first[col] = b
        groups[key]["refs"] += refs
    out = []
    for key in order:
        row = groups[key]["row"]
        refs = sorted(dict.fromkeys(groups[key]["refs"]), key=natural_key)
        row["Designator"] = ", ".join(refs)
        row["Qty"] = str(len(refs))
        out.append(row)
    out.sort(key=lambda r: (is_dnp(r), natural_key(r["Designator"].split(",")[0].strip())))
    return [h for h in header], out, warnings


def has_alternate(row):
    return (row.get("Alternate MPN") or "").strip().lower() not in NO_ALT


def write_csv(path, header, rows):
    with Path(path).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        for row in rows:
            writer.writerow([row.get(h, "") for h in header])


def supplier_rows(rows):
    fitted = [dict(r) for r in rows if not is_dnp(r)]
    with_alt = any(has_alternate(r) for r in fitted)
    if with_alt:
        for r in fitted:
            if not has_alternate(r):
                r["Alternate Manufacturer"] = r["Alternate MPN"] = "N/A"
    return list(SUPPLIER_CSV + (SUPPLIER_ALT if with_alt else ())), fitted


# ---------------------------------------------------------------- XLSX
PNP_MAP = {"Designator": ("Designator",), "Description": ("Description",), "Package": ("Package",),
           "Mid X (mm)": ("Mid X",), "Mid Y (mm)": ("Mid Y",), "Rotation (°)": ("Rotation",), "Layer": ("Layer",)}
NUMERIC = ("Stock", "Unit price", "Qty", "Mid X (mm)", "Mid Y (mm)", "Rotation (°)")


def _value(row, col, mapping=None):
    for name in (mapping or XLSX_MAP).get(col, ()):
        text = (row.get(name) or "").strip()
        if text:
            return text
    return ""


def _number(text):
    try:
        return float(text.replace(",", "")) if text else None
    except ValueError:
        return None


def _header_cells(ws):
    """Map identity labels (Project, Code, …) to the value cell to the right of each label."""
    cells = {}
    for row in ws.iter_rows(min_row=2, max_row=FIRST_ROW - 3):
        for cell in row:
            if isinstance(cell.value, str) and cell.font and cell.font.b and cell.column > 2:
                cells[cell.value.strip()] = ws.cell(cell.row, cell.column + 1)
    return cells


def _fill_xlsx(template, out_path, info, rows, logo, kind):
    """Fill a copy of an XLSX template (kind: bom, supplier, pnp) and save it to out_path."""
    import openpyxl
    from openpyxl.styles import Font, PatternFill

    wb = openpyxl.load_workbook(template)
    ws = wb.active
    for label, cell in _header_cells(ws).items():
        if label in info and info[label] not in (None, ""):
            cell.value = info[label]
        elif isinstance(cell.value, str) and cell.value.startswith("<"):
            cell.value = None  # clear placeholders that were not given
    cols = [ws.cell(FIRST_ROW - 1, c).value for c in range(1, ws.max_column + 1)]
    cols = [c for c in cols if c]
    has_totals = ws.cell(ws.max_row, 1).value == "Total"
    last_template = ws.max_row - 1 if has_totals else ws.max_row  # last prepared data row
    mapping = PNP_MAP if kind == "pnp" else XLSX_MAP
    # extra input columns (e.g. AVI-11) go to the right, styled like the header
    extras = []
    if kind == "bom":
        extras = [c for c in (rows[0].keys() if rows else []) if c and c not in KNOWN and c not in
                  ("Designator", "Qty", "Comment", "Footprint", "MPN")]
        head = ws.cell(FIRST_ROW - 1, len(cols))
        for i, name in enumerate(extras, 1):
            cell = ws.cell(FIRST_ROW - 1, len(cols) + i, name)
            cell._style = head._style
            ws.column_dimensions[openpyxl.utils.get_column_letter(len(cols) + i)].width = max(12, len(name) + 5)
    grey = PatternFill("solid", fgColor=GREY)
    extra_rows = FIRST_ROW + len(rows) - 1 - last_template
    if extra_rows > 0:  # more parts than prepared rows: add rows styled like the last one
        ws.insert_rows(last_template + 1, extra_rows)
        for r in range(last_template + 1, last_template + 1 + extra_rows):
            for c in range(1, len(cols) + 1):
                src = ws.cell(last_template, c)
                ws.cell(r, c)._style = src._style
                if isinstance(src.value, str) and src.value.startswith("="):
                    ws.cell(r, c).value = re.sub(rf"(?<![0-9$]){last_template}(?![0-9])", str(r), src.value)
        last_template += extra_rows
    for i, row in enumerate(rows):
        r = FIRST_ROW + i
        dnp = is_dnp(row)
        for j, col in enumerate(cols, 1):
            cell = ws.cell(r, j)
            if col == "#":
                cell.value = i + 1
            elif col == "Line total":
                if dnp:
                    cell.value = None  # not fitted, not bought
                    cell.fill = grey
                continue  # template formula
            elif col == "Supplier / link":
                text = " ".join(x for x in ((row.get("Supplier") or "").strip(), (row.get("Supplier PN") or "").strip())
                                if x)
                link = next(((row.get(c) or "").strip() for c in LINK_COLUMNS if (row.get(c) or "").strip()), "")
                cell.value = text or (link and "link") or None
                if link:
                    cell.hyperlink = link
                    cell.font = Font(color="0563C1", underline="single")
            elif col in ("Manufacturer#2", "Manufacturer#2 PN"):
                cell.value = _value(row, col) if has_alternate(row) else "N/A"
            elif col in NUMERIC:
                text = _value(row, col, mapping)
                num = _number(text)
                cell.value = num if num is not None else (text or None)
                if col == "Qty" and num is not None:
                    cell.value = int(num)
            elif col == "DNP" and kind != "pnp":
                cell.value = "DNP" if dnp else None
            else:
                cell.value = _value(row, col, mapping) or None
            if dnp:
                cell.fill = grey
        for k, name in enumerate(extras, 1):
            cell = ws.cell(r, len(cols) + k, (row.get(name) or "").strip() or None)
            cell._style = ws.cell(r, len(cols))._style
    used = FIRST_ROW + max(len(rows), 1) - 1
    unused = last_template - used
    if unused > 0:
        ws.delete_rows(used + 1, unused)
    totals = used + 1 if has_totals else used
    pattern = re.compile(r"(\$?[A-Z]+)\$?\d+:(\$?[A-Z]+)\$?\d+")
    for cell in (ws[totals] if has_totals else ()):
        if isinstance(cell.value, str) and cell.value.startswith("="):
            cell.value = pattern.sub(lambda m: f"{m.group(1)}{FIRST_ROW}:{m.group(2)}{used}", cell.value)
    last_col = openpyxl.utils.get_column_letter(len(cols) + len(extras))
    ws.auto_filter.ref = f"A{FIRST_ROW - 1}:{last_col}{used}"
    ws.print_area = f"A1:{last_col}{totals}"
    note = None
    ws["A1"].value = None  # template hint; the box stays an empty frame without a logo (section 09)
    if logo:
        try:
            from openpyxl.drawing.image import Image
            img = Image(str(logo))
            box_w = sum((ws.column_dimensions[c].width or 8.43) for c in ("A", "B")) * 7
            box_h = sum((ws.row_dimensions[r].height or 15) for r in range(1, FIRST_ROW - 2)) * 4 / 3
            scale = min((box_w - 12) / img.width, (box_h - 12) / img.height, 1)
            img.width, img.height = int(img.width * scale), int(img.height * scale)
            ws["A1"].value = None
            ws.add_image(img, "A1")
        except ImportError:
            note = "logo skipped: install Pillow (pip install pillow) to place images."
        except OSError as exc:
            note = f"logo skipped: {exc}"
    wb.properties.creator = str(info.get("Designed") or "")
    wb.properties.keywords = _credit().KEYWORDS
    wb.save(out_path)
    return note


def find_soffice():
    for name in ("soffice", "libreoffice"):
        path = shutil.which(name)
        if path:
            return path
    for path in (r"C:\Program Files\LibreOffice\program\soffice.exe",
                 r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
                 "/Applications/LibreOffice.app/Contents/MacOS/soffice"):
        if Path(path).exists():
            return path
    return None


def _credit():
    try:
        import credit
    except ImportError:
        from scripts import credit
    return credit


def to_pdf(xlsx_paths, out_dir):
    soffice = find_soffice()
    if not soffice:
        return "PDF skipped: LibreOffice not found; export the PDF from the XLSX in Excel/LibreOffice."
    try:
        subprocess.run([soffice, "--headless", "--convert-to", "pdf", "--outdir", str(out_dir)]
                       + [str(p) for p in xlsx_paths], check=True, capture_output=True, timeout=180)
    except (OSError, subprocess.SubprocessError) as exc:
        return f"PDF skipped: LibreOffice failed ({exc})."
    for path in xlsx_paths:
        pdf = Path(out_dir) / f"{Path(path).stem}.pdf"
        if pdf.exists():
            _credit().tag_pdf_file(pdf)
    return None


def export(bom_csv, out_dir, prefix, info, read_csv, split, logo=None, pdf=True, force=False):
    """Write <prefix>_BOM.csv/.xlsx/.pdf and <prefix>_BOM_Supplier.csv/.xlsx; return (written, notes)."""
    header, rows = read_csv(bom_csv)
    header, grouped, notes = group_rows(header, rows, split)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {k: out_dir / f"{prefix}{k}" for k in
             ("_BOM.csv", "_BOM.xlsx", "_BOM.pdf", "_BOM_Supplier.csv", "_BOM_Supplier.xlsx")}
    if Path(bom_csv).resolve() in {p.resolve() for p in paths.values()}:
        raise ValueError("Input and output are the same file; keep the source BOM outside the output names.")
    existing = [p.name for p in paths.values() if p.exists()]
    if existing and not force:
        raise FileExistsError(f"Already there: {', '.join(existing)}. Use --force to overwrite.")
    written = []
    write_csv(paths["_BOM.csv"], header, grouped)
    s_cols, s_rows = supplier_rows(grouped)
    write_csv(paths["_BOM_Supplier.csv"], s_cols, s_rows)
    written += [paths["_BOM.csv"], paths["_BOM_Supplier.csv"]]
    try:
        import openpyxl  # noqa: F401
    except ImportError:
        notes.append("XLSX skipped: install openpyxl (pip install openpyxl), or paste the CSV into "
                     "Manufacturing/templates/bom.xlsx at row 10.")
        return written, notes
    for key, template, data, kind in (("_BOM.xlsx", "bom.xlsx", grouped, "bom"),
                                      ("_BOM_Supplier.xlsx", "bom-supplier.xlsx", s_rows, "supplier")):
        note = _fill_xlsx(TEMPLATES / template, paths[key], info, data, logo, kind)
        written.append(paths[key])
        if note and note not in notes:
            notes.append(note)
    if pdf:
        note = to_pdf([paths["_BOM.xlsx"]], out_dir)
        if note:
            notes.append(note)
        elif paths["_BOM.pdf"].exists():
            written.append(paths["_BOM.pdf"])
    return written, notes
