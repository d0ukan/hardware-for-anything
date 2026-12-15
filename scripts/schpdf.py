"""One schematic PDF in the SCH-15 sheet order, cover first.

Used by `projectctl.py sch-pdf` and `collect-outputs`. KiCad always prints the root sheet
(TOP LEVEL) first and only the other sheets by page number, so the PDF would not start with
the cover. For other EDA tools an exported PDF and the wanted page order are given by hand.
Pages are only re-ordered (the content stays byte for byte); design files are only read.
"""

import contextlib
import io
import os
import re
import shutil
import tempfile
from pathlib import Path

try:
    from credit import tag_pdf, update_pdf
    from pinmap import _field, _items, _sexpr
except ImportError:
    from scripts.credit import tag_pdf, update_pdf
    from scripts.pinmap import _field, _items, _sexpr

THEME = Path(__file__).resolve().parents[1] / "Hardware-Library" / "sheet-templates" / "hfa-colors.json"


def _natural(text):
    return [(0, int(t), "") if t.isdigit() else (1, 0, t.lower()) for t in re.findall(r"\d+|\D+", text)]


def kicad_pages(root):
    """Return (page number of the root sheet, page numbers of all other sheets)."""
    root = Path(root)
    root_page, others, seen, todo = "", {}, set(), [root]
    while todo:
        path = todo.pop()
        if path in seen or not path.is_file():
            continue
        seen.add(path)
        tree = _sexpr(path.read_text(encoding="utf-8-sig"))
        if not tree or not isinstance(tree[0], list) or tree[0][0] != "kicad_sch":
            raise ValueError(f"{path.name}: give a KiCad schematic (.kicad_sch).")
        if path == root:
            root_page = next((_field(p, "page") for s in _items(tree[0], "sheet_instances")
                              for p in _items(s, "path") if p[1] == "/"), "")
        for sheet in _items(tree[0], "sheet"):
            for prop in _items(sheet, "property"):
                if prop[1] in ("Sheetfile", "Sheet file"):
                    todo.append(path.parent / prop[2])
            for instances in _items(sheet, "instances"):
                for project in _items(instances, "project"):
                    if project[1] in (root.stem, ""):
                        for p in _items(project, "path"):
                            others[(p[1], _field(sheet, "uuid"))] = _field(p, "page")
    return root_page, list(others.values())


def kicad_order(root):
    """1-based positions in KiCad's PDF (root first, then by number) that give the numbered order."""
    root_page, others = kicad_pages(root)
    numbers = [root_page, *others]
    if not all(numbers):
        raise ValueError("Some sheets have no page number; set them in KiCad (Edit Sheet Page Number).")
    double = sorted({n for n in numbers if numbers.count(n) > 1}, key=_natural)
    if double:
        raise ValueError(f"Page number used twice: {', '.join(double)}. Fix it in KiCad (Edit Sheet Page Number).")
    printed = [root_page, *sorted(others, key=_natural)]
    return [printed.index(n) + 1 for n in sorted(numbers, key=_natural)]


def _reorder_plain(data, order):
    """Append a new page list as an incremental update; None if the PDF is not a simple one."""
    nodes = list(re.finditer(rb"(?<!\d)(\d+) 0 obj\s*(<<(?:(?!endobj).)*?/Type\s*/Pages\b.*?)\s*endobj", data, re.S))
    if len({n.group(1) for n in nodes}) != 1:
        return None  # nested page tree
    node = nodes[-1]  # an updated PDF holds older copies first
    kids = re.search(rb"/Kids\s*\[([^\]]*)\]", node.group(2))
    pages = re.findall(rb"\d+ \d+ R", kids.group(1)) if kids else []
    if not pages:
        return None
    _check(order, len(pages))
    body = node.group(2)
    body = body[:kids.start(1)] + b" " + b" ".join(pages[i - 1] for i in order) + b" " + body[kids.end(1):]
    return update_pdf(data, {int(node.group(1)): body})


def _check(order, count):
    if sorted(order) != list(range(1, count + 1)):
        raise ValueError(f"The PDF has {count} pages; the order must name each page once, got: "
                         f"{','.join(map(str, order))}.")


def reorder(data, order):
    """Return the PDF bytes with the pages in the given 1-based order."""
    if not data.startswith(b"%PDF"):
        raise ValueError("Not a PDF file.")
    result = _reorder_plain(data, order)
    if result is not None:
        return result
    try:
        from pypdf import PdfReader, PdfWriter
    except ImportError:
        raise ValueError("This PDF cannot be re-ordered without pypdf: pip install pypdf (with the user's OK), "
                         "or set the sheet order in the EDA tool's print settings.") from None
    reader, writer = PdfReader(io.BytesIO(data)), PdfWriter()
    _check(order, len(reader.pages))
    for i in order:
        writer.add_page(reader.pages[i - 1])
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


@contextlib.contextmanager
def standard_colors():
    """Let kicad-cli use the repository color theme (SCH-14) without touching the user's KiCad settings."""
    home = os.environ.get("KICAD_CONFIG_HOME")
    bases = [Path(home)] if home else [Path(os.environ.get("APPDATA") or "~/.config").expanduser() / "kicad",
                                       Path("~/Library/Preferences/kicad").expanduser()]
    with tempfile.TemporaryDirectory(prefix="hfa-kicad-") as tmp:
        for version in ("8.0", "9.0", "10.0", "11.0"):
            colors = Path(tmp) / version / "colors"
            colors.mkdir(parents=True)
            shutil.copy(THEME, colors)
            for base in bases:  # path variables, e.g. of the drawing sheet
                if (base / version / "kicad_common.json").is_file():
                    shutil.copy(base / version / "kicad_common.json", colors.parent)
        os.environ["KICAD_CONFIG_HOME"] = tmp
        try:
            yield
        finally:
            os.environ.pop("KICAD_CONFIG_HOME")
            if home:
                os.environ["KICAD_CONFIG_HOME"] = home


def kicad_pdf(cli, run, schematic, target):
    """Export the schematic with kicad-cli and put the sheets in page number order."""
    order = kicad_order(schematic)
    with standard_colors():
        run([cli, "sch", "export", "pdf", "--theme", THEME.stem, "--no-background-color",
             "--output", str(target), str(schematic)])
    data = target.read_bytes()
    target.write_bytes(tag_pdf(reorder(data, order) if order != sorted(order) else data))
    return len(order)
