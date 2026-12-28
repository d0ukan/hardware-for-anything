"""Pin map for firmware from the netlist of any EDA tool (SCH-17).

Used by `projectctl.py pinmap`. Reads a KiCad netlist (.net), a Protel/Tango netlist
(Altium, EasyEDA, OrCAD and others export it) or a CSV with part, pin and net columns, and
writes one table plus a C header for the chosen MCU/module. Standard library only; it
never opens or changes design files.
"""

import csv
import io
import re
from collections import Counter, defaultdict

COLUMNS = ("Ref", "Pin", "Pin name", "Net", "Macro")
CSV_ALIASES = {
    "ref": ("ref", "reference", "designator", "refdes", "component", "part"),
    "pin": ("pin", "pin number", "pin no", "pinnumber", "number", "pad"),
    "name": ("pin name", "pinname", "pin function", "pinfunction", "function", "name"),
    "net": ("net", "net name", "netname", "signal"),
}
TOKEN = re.compile(r'"((?:\\.|[^"\\])*)"|([()])|([^\s()"]+)')
GPIO = re.compile(r"(?<![A-Za-z0-9])(?:GPIO|IO|GP)_?(\d{1,3})(?![0-9])")
PORT_PIN = re.compile(r"(?<![A-Za-z0-9])P(\d)\.(\d{1,2})(?![0-9])")
PORT_NAME = re.compile(r"(?<![A-Za-z0-9])([PR][A-K]\d{1,2})(?![0-9])")
POWER = re.compile(r"^(?:[+-].*|[APD]?GND\w*|V(?:CC|DD|SS|EE|BUS|BAT|IN|SYS|REF)\w*|\d+V\d*\w*|EARTH|CHASSIS\w*)$", re.I)


def _sexpr(text):
    """Parse an S-expression into nested lists of strings."""
    root = []
    stack = [root]
    for quoted, paren, word in TOKEN.findall(text):
        if paren == "(":
            item = []
            stack[-1].append(item)
            stack.append(item)
        elif paren == ")":
            if len(stack) == 1:
                raise ValueError("Netlist is damaged: unexpected ')'.")
            stack.pop()
        else:
            stack[-1].append(word or re.sub(r"\\(.)", lambda m: {"n": "\n"}.get(m[1], m[1]), quoted))
    if len(stack) != 1:
        raise ValueError("Netlist is damaged or cut off: missing ')'.")
    return root


def _items(node, key):
    return [x for x in node if isinstance(x, list) and x and x[0] == key]


def _field(node, key):
    found = _items(node, key)
    return found[0][1] if found and len(found[0]) > 1 and isinstance(found[0][1], str) else ""


def _read_kicad(text):
    rows = []
    for nets in _items(_sexpr(text)[0], "nets"):
        for net in _items(nets, "net"):
            for node in _items(net, "node"):
                rows.append([_field(node, "ref"), _field(node, "pin"), _field(node, "pinfunction"),
                             _field(net, "name"), _field(node, "pintype")])
    # Newer KiCad appends "_<pin number>" to every pin name; remove it only if all names have it.
    named = [r for r in rows if r[2]]
    if named and all(r[2].endswith("_" + r[1]) for r in named):
        for row in named:
            row[2] = row[2][:-len(row[1]) - 1]
    return rows


def _read_protel(text):
    rows = []
    for block in re.findall(r"^\(\s*\n(.*?)^\)", text, re.S | re.M):
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        for line in lines[1:]:
            ref, sep, pin = line.split()[0].rpartition("-")
            if sep and ref and pin:
                rows.append([ref, pin, "", lines[0], ""])
    return rows


def _read_csv(text):
    lines = text.splitlines()
    if not lines:
        return []
    delimiter = max("\t;,", key=lines[0].count)
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    header = [cell.strip().lower() for cell in next(reader)]
    index = {}
    for key, names in CSV_ALIASES.items():
        index[key] = next((header.index(n) for n in names if n in header), None)
    missing = [key for key in ("ref", "pin", "net") if index[key] is None]
    if missing:
        raise ValueError(f"Unknown netlist columns: {', '.join(header)}. Needed: part (Ref), pin (Pin) and net (Net); "
                         "optional: Pin name.")

    def cell(row, key):
        i = index[key]
        return row[i].strip() if i is not None and i < len(row) else ""
    return [[cell(r, "ref"), cell(r, "pin"), cell(r, "name"), cell(r, "net"), ""] for r in reader if any(r)]


def read_netlist(path):
    """Return rows [ref, pin, pin name, net, pin type] from any supported netlist."""
    raw = path.read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = raw.decode("utf-16")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252", errors="replace")
    text = text.replace("\r\n", "\n")
    start = text.lstrip()
    if start.startswith("(export"):
        rows = _read_kicad(text)
    elif start.startswith(("[", "(")):
        rows = _read_protel(text)
    else:
        rows = _read_csv(text)
    rows = [r for r in rows if r[0] and r[1]]
    if not rows:
        raise ValueError(f"No pins found in {path.name}. Give a KiCad netlist, a Protel netlist or a CSV with Ref, Pin, Net.")
    return rows


def _unconnected(net):
    return not net or net.lower().startswith(("unconnected-", "no connect", "nc_"))


def _unnamed(net):
    """Names the EDA tool made up, e.g. Net-(U1-IO4) or NetU1_4."""
    return bool(re.match(r"^(?:Net-\(|Net[A-Z]+\d+_|N\$?\d+$)", net.rsplit("/", 1)[-1]))


def _is_power(net, pintype):
    return pintype in ("power_in", "power_out") or bool(POWER.match(net.rsplit("/", 1)[-1]))


def _macro(net):
    name = re.sub(r"~\{([^}]*)\}", r"\1_N", net).strip("/")
    name = name.replace("+", "_P").replace("#", "_N")
    name = re.sub(r"-$", "_N", name)
    return re.sub(r"_+", "_", re.sub(r"[^A-Za-z0-9]", "_", name)).strip("_").upper()


def build(rows, refs):
    """Select the parts and name a macro for every connected, named signal pin."""
    counts = Counter(r[0] for r in rows)
    unknown = [ref for ref in refs if ref not in counts]
    if unknown or not refs:
        biggest = ", ".join(f"{ref} ({n} pins)" for ref, n in counts.most_common(5))
        what = f"Not in the netlist: {', '.join(unknown)}." if unknown else "Give the MCU or module with --ref."
        raise ValueError(f"{what} Parts with the most pins: {biggest}.")
    chosen = [r for r in rows if r[0] in refs]
    chosen.sort(key=lambda r: (refs.index(r[0]), [(0, int(t), "") if t.isdigit() else (1, 0, t)
                                                  for t in re.findall(r"\d+|\D+", r[1])]))
    signals = [not (_unconnected(r[3]) or _unnamed(r[3]) or _is_power(r[3], r[4])) for r in chosen]
    short = defaultdict(set)
    for row, signal in zip(chosen, signals):
        if signal:
            short[_macro(row[3].rsplit("/", 1)[-1])].add(row[3])
    names = []
    for row, signal in zip(chosen, signals):
        name = ""
        if signal:
            name = _macro(row[3].rsplit("/", 1)[-1])
            if len(short[name]) > 1:  # same local name on different sheets: use the full path
                name = _macro(row[3])
            if len(refs) > 1:
                name = f"{_macro(row[0])}_{name}"
        names.append(name)
    repeated = Counter(n for n in names if n)
    out = []
    for row, name in zip(chosen, names):
        if name and repeated[name] > 1:  # one net on several pins, or two nets that still clash
            name = f"{name}_{_macro(row[1])}"
        net = "" if _unconnected(row[3]) else row[3]
        out.append([row[0], row[1], row[2], net, f"PIN_{name}" if name else ""])
    return out


def header(table, prefix):
    """C header text: a number or SDK pin name where the pin name gives one, else a comment."""
    guard = re.sub(r"[^A-Za-z0-9]", "_", f"{prefix}_PINS_H").upper()
    guard = f"H_{guard}" if guard[0].isdigit() else guard
    lines = [f"/* {prefix}: pin map from the schematic netlist. Do not edit; run pinmap again. */",
             f"#ifndef {guard}", f"#define {guard}", ""]
    unresolved = []
    for ref, pin, name, net, macro in table:
        if not macro:
            continue
        note = f"/* {ref} pin {pin}{', ' + name if name else ''}, net {net} */".replace("*/*", "* / *")
        gpio, port, token = GPIO.search(name), PORT_PIN.search(name), PORT_NAME.search(name)
        if gpio:
            lines.append(f"#define {macro} {int(gpio.group(1))} {note}")
        elif port:
            lines.append(f"#define {macro}_PORT {port.group(1)} {note}")
            lines.append(f"#define {macro}_PIN {int(port.group(2))}")
        elif token:
            lines.append(f"#define {macro} {token.group(1)} {note}")
        else:
            lines.append(f"/* {macro}: no GPIO number in the pin name */ {note}")
            unresolved.append(macro)
    return "\n".join(lines + ["", f"#endif /* {guard} */", ""]), unresolved


def connectors(rows):
    """Pin table of every connector (J, P, X, CN) as Markdown, for cables and the user."""
    found = {}
    for ref, pin, name, net, *_ in rows:
        if re.match(r"(J|P|X|CN|CON)\d", ref):
            found.setdefault(ref, []).append((pin, name, net))
    out = []
    for ref in sorted(found, key=lambda r: (re.sub(r"\d+$", "", r), int(re.search(r"\d+", r)[0]))):
        out += [f"## {ref}", "", "| Pin | Pin name | Net |", "| :--- | :--- | :--- |"]
        for pin, name, net in sorted(found[ref], key=lambda p: (not p[0].isdigit(), int(p[0]) if p[0].isdigit() else 0, p[0])):
            out.append(f"| {pin} | {'' if name in ('~', pin) else name} | {'—' if _unconnected(net) else net.rsplit('/', 1)[-1]} |")
        out.append("")
    return "\n".join(out), len(found)


def export(netlist, refs, out_dir, prefix, force=False):
    """Write <prefix>_PinMap.csv and <prefix>_pins.h; return (paths, notes)."""
    table = build(read_netlist(netlist), refs)
    paths = [out_dir / f"{prefix}_PinMap.csv", out_dir / f"{prefix}_pins.h"]
    existing = [p.name for p in paths if p.exists()]
    if existing and not force:
        raise ValueError(f"Already there: {', '.join(existing)}. Use --force to overwrite.")
    text, unresolved = header(table, prefix)
    out_dir.mkdir(parents=True, exist_ok=True)
    with paths[0].open("w", encoding="utf-8", newline="") as handle:
        csv.writer(handle, lineterminator="\n").writerows([COLUMNS, *table])
    with paths[1].open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    named = sum(1 for row in table if row[4])
    notes = [f"{len(table)} pins, {named} named signals, {sum(1 for r in table if not r[3])} not connected."]
    auto = [f"{r[0]}.{r[1]}" for r in table if r[3] and _unnamed(r[3])]
    if auto:
        notes.append(f"No net name in the schematic, not in the header: {', '.join(auto[:15])}{' …' if len(auto) > 15 else ''}.")
    if unresolved:
        notes.append(f"No GPIO number found for {len(unresolved)} signals; add it by hand from the datasheet pin table.")
    return paths, notes
