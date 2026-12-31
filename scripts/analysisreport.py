"""One page with every analysis result of the project: pictures, tables, PASS / FAIL (VER-08, REL-05).

Used by `projectctl.py analysis-report`. Collects the simulation pictures made by `sim-plot` and
`sparam` (`*_SIM-*.svg`, with the results stored in them) and the tables of `power-budget`,
`derating` and `tolerance`, and writes one self-contained HTML file. Standard library only.
"""

import base64
import html
import json
import re
from pathlib import Path

try:
    import designcalc
    import powerbudget
    from credit import COLOR, CREDIT, KEYWORDS
except ImportError:
    from scripts import designcalc, powerbudget
    from scripts.credit import COLOR, CREDIT, KEYWORDS

MARK, MARK3D, STAGE = "hfa-results:", "hfa-3d:", "hfa-stage:"
STAGES = {"pre-layout": "simulation before routing", "post-layout": "simulation with the routed copper", "measured": "measurement"}
WORDS = {"PASS": "PASS", "FAIL": "FAIL", "NOTE": "NOT JUDGED", "VIEW": "PICTURE"}
IMAGES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
MAX_IMAGE = 8 * 1024 * 1024
STYLE = """body{font-family:Arial,Helvetica,sans-serif;color:#1F2937;background:#F4F5F7;margin:0}
main{max-width:1100px;margin:0 auto;padding:24px}
h1{font-size:22px;margin:0 0 4px}h2{font-size:16px;margin:28px 0 8px;border-bottom:2px solid #1F2937;padding-bottom:4px}
p.meta{color:#5B6572;margin:0 0 16px;font-size:13px}
table{border-collapse:collapse;width:100%;background:#fff;font-size:13px;margin:8px 0}
th,td{border:1px solid #D5D9E0;padding:5px 8px;text-align:left}th{background:#E9ECF1}
td.n{text-align:right;font-variant-numeric:tabular-nums}
.PASS{color:#15803D;font-weight:700}.FAIL{color:#B42318;font-weight:700}.NOTE{color:#B45309;font-weight:700}.VIEW{color:#5B6572;font-weight:700}figure img{max-width:100%;display:block;margin:0 auto}canvas.v3{width:100%;height:auto;display:block;cursor:grab;touch-action:none}
figure{margin:8px 0 20px;background:#fff;border:1px solid #D5D9E0;padding:8px}figure svg{width:100%;height:auto;display:block}
figcaption{font-size:12px;color:#5B6572;margin-top:6px}footer{color:COLOR;font-size:9px;margin-top:24px}
@media print{body{background:#fff}figure{break-inside:avoid}}""".replace("COLOR", COLOR)


def embed(rows, view=None, stage=None):
    """Comments that keep the judged limits [(text, worst, passed)] and the 3D data inside a simulation picture."""
    text = "<!-- " + MARK + json.dumps([[t, w, bool(p)] for t, w, p in rows]).replace("--", "- -") + " -->"
    text += f"<!-- {STAGE}{stage} -->" if stage else ""
    return text + ("<!-- " + MARK3D + json.dumps(view, separators=(",", ":")).replace("--", "- -") + " -->" if view else "")


def _view(svg):
    found = re.search(r"<!-- " + MARK3D + r"(.*?) -->", svg, re.S)
    try:
        return json.loads(found[1].replace("- -", "--")) if found else None
    except ValueError:
        return None


def _results(svg):
    found = re.search(r"<!-- " + MARK + r"(.*?) -->", svg, re.S)
    try:
        return [tuple(r) for r in json.loads(found[1].replace("- -", "--"))] if found else None
    except (ValueError, TypeError):
        return None


def _table(markdown):
    """A pipe table from the other helpers as HTML."""
    lines = [line.strip().strip("|").split("|") for line in markdown.strip().splitlines() if line.strip().startswith("|")]
    if len(lines) < 2:
        return ""
    right = [":" not in cell.strip()[:1] and cell.strip().endswith(":") for cell in lines[1]]
    out = ["<table><tr>" + "".join(f"<th>{html.escape(c.strip())}</th>" for c in lines[0]) + "</tr>"]
    for row in lines[2:]:
        out.append("<tr>" + "".join(f'<td{" class=n" if i < len(right) and right[i] else ""}>{html.escape(c.strip())}</td>'
                                    for i, c in enumerate(row)) + "</tr>")
    return "\n".join(out) + "</table>"


def _problems(problems):
    return "".join(f'<p><span class="FAIL">FAIL</span> {html.escape(str(a))}: {html.escape(str(b))} → {html.escape(str(c))}</p>'
                   for a, b, c in problems)


def collect(root, revision):
    """Return sections [(title, kind, verdict, detail html, source)] found in the project."""
    sections = []
    pictures = sorted({p.resolve() for folder in (root / "Simulation", root / "Review" / (revision or "_"))
                       if folder.is_dir() for p in folder.rglob("*_SIM-*.svg")})
    for path in pictures:
        svg = path.read_text(encoding="utf-8", errors="replace")
        rows = _results(svg)
        view = _view(svg)
        turning = (f'<figure><canvas class="v3" width="1000" height="600" data-d="{html.escape(json.dumps(view, separators=(",", ":")))}"></canvas>'
                   "<figcaption>3D view of the same data: drag to turn, wheel to zoom.</figcaption></figure>") if view else ""
        verdict = "VIEW" if not rows and view and view.get("kind") == "field" else "NOTE" if not rows else "FAIL" if any(not r[2] for r in rows) else "PASS"
        limits = "".join(f'<tr><td class="{"PASS" if ok else "FAIL"}">{"PASS" if ok else "FAIL"}</td><td>{html.escape(str(text))}</td>'
                         f'<td>{html.escape(str(worst))}</td></tr>' for text, worst, ok in rows or [])
        table = f"<table><tr><th>Result</th><th>Limit</th><th>Worst value</th></tr>{limits}</table>" if limits else "" if verdict == "VIEW" else \
            '<p><span class="NOTE">NOT JUDGED</span> no limit was set for this result (VER-08).</p>'
        picture = re.sub(r"^<\?xml.*?\?>\s*", "", svg, flags=re.S)
        picture = re.sub(r'(<svg\b[^>]*?)\s(?:width|height)="[^"]*"', r"\1", picture, count=2)
        name = path.stem.split("_SIM-", 1)[1]
        stage = re.search(r"<!-- " + STAGE + r"([a-z-]+) -->", svg)
        sections.append((name, STAGES.get(stage[1] if stage else "", "simulation or measurement"), verdict,
                         f"{table}<figure>{picture}<figcaption>{html.escape(path.relative_to(root).as_posix())}</figcaption></figure>{turning}",
                         path.relative_to(root).as_posix()))
    folders = [f for f in (root / "Simulation", root / "Review" / (revision or "_")) if f.is_dir()]
    for path in sorted({p.resolve() for f in folders for p in f.rglob("*_SIM-*") if p.suffix.lower() in IMAGES}):
        if path.with_suffix(".svg").exists():
            continue  # the PNG twin of a judged picture
        where = path.relative_to(root).as_posix()
        if path.stat().st_size > MAX_IMAGE:
            body = f"<p>{html.escape(where)} is larger than 8 MB and is not embedded; open the file.</p>"
        else:
            data = base64.b64encode(path.read_bytes()).decode("ascii")
            body = (f'<figure><img alt="{html.escape(path.stem)}" src="data:{IMAGES[path.suffix.lower()]};base64,{data}">'
                    f"<figcaption>{html.escape(where)}</figcaption></figure>")
        sections.append((path.stem.split("_SIM-", 1)[1], "field, current or model picture", "VIEW", body, where))
    records = (("Power tree", "power-tree.json", lambda d: _power(d)),
               ("Part stress (derating)", "derating.json", lambda d: _calc(d, "derating")),
               ("Tolerance, worst case", "tolerance.json", lambda d: _calc(d, "tolerance")))
    for title, name, work in records:
        path = root / "Hardware" / name
        if not path.is_file():
            continue
        try:
            text, problems = work(json.loads(path.read_text(encoding="utf-8-sig")))
            sections.append((title, "calculation", "FAIL" if problems else "PASS", _table(text) + _problems(problems), f"Hardware/{name}"))
        except (ValueError, KeyError, TypeError) as exc:
            sections.append((title, "calculation", "FAIL", f"<p>{html.escape(name)} cannot be read: {html.escape(str(exc))}</p>", f"Hardware/{name}"))
    return sections


def _power(data):
    errors = powerbudget.validate(data)
    if errors:
        return "", [("record", e, "fix Hardware/power-tree.json") for e in errors]
    rows, problems = powerbudget.budget(data)
    return powerbudget.table(rows), problems


def _calc(data, kind):
    rows, problems = getattr(designcalc, kind)(data)
    return getattr(designcalc, f"{kind}_table")(rows), problems


def page(sections, info):
    """The whole report as one HTML text."""
    count = {v: sum(1 for s in sections if s[2] == v) for v in ("PASS", "FAIL", "NOTE")}
    title = " ".join(str(v) for v in (info.get("Code"), info.get("Revision")) if v) or "Project"
    meta = " · ".join(f"{html.escape(k)}: {html.escape(str(v))}" for k, v in info.items() if v and v != "—")
    words = WORDS
    rows = "".join(f'<tr><td>{i}</td><td><a href="#s{i}">{html.escape(s[0])}</a></td><td>{s[1]}</td>'
                   f'<td class="{s[2]}">{words[s[2]]}</td><td>{html.escape(s[4])}</td></tr>' for i, s in enumerate(sections, 1))
    body = "".join(f'<h2 id="s{i}">{i}. {html.escape(s[0])} <span class="{s[2]}">{words[s[2]]}</span></h2>{s[3]}'
                   for i, s in enumerate(sections, 1))
    return (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>{html.escape(title)} analysis results</title>'
            f'<meta name="keywords" content="{KEYWORDS}"><meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<style>{STYLE}</style></head><body><main><h1>{html.escape(title)} — analysis results</h1><p class=meta>{meta}</p>"
            f'<p><span class="PASS">{count["PASS"]} pass</span> · <span class="FAIL">{count["FAIL"]} fail</span> · '
            f'<span class="NOTE">{count["NOTE"]} not judged</span> · {sum(1 for s in sections if s[2] == "VIEW")} pictures. Calculated or simulated is not measured: the first boards are measured (VER-09).</p>'
            f"<table><tr><th>#</th><th>Result</th><th>Kind</th><th>Verdict</th><th>Source</th></tr>{rows}</table>{body}"
            f"<footer>{CREDIT}</footer></main>" + (f"<script>{_viewer()}</script>" if 'class="v3"' in body else "") + "</body></html>\n")


def _viewer():
    try:
        from field3d import VIEWER
    except ImportError:
        from scripts.field3d import VIEWER
    return VIEWER
