"""Power tree and heat of the regulators from one record (SCH-03, VER-07).

Used by `projectctl.py power-budget`. Reads `Hardware/power-tree.json`: the input, the rails with
their regulator (LDO, buck, boost or a plain switch) and the loads. Adds up each rail from the
loads upward, and gives input current, regulator margin, heat and junction temperature.
"""

import json
from pathlib import Path

EXAMPLE = Path(__file__).resolve().parents[1] / "Hardware-Library" / "drc-rules" / "power-tree.example.json"
TYPES = ("ldo", "buck", "boost", "switch")
MARGIN = 20.0      # % of the regulator limit kept free at the usual load
TJ_MARGIN = 20.0   # °C kept below the highest junction temperature


def load(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise ValueError(f"{path} not found. Copy {EXAMPLE.name} from Hardware-Library/drc-rules/ and fill it in.") from None
    except json.JSONDecodeError as exc:
        raise ValueError(f"{Path(path).name} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"{Path(path).name}: the top level must be an object.")
    return data


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def validate(data):
    """Problems in plain words; an empty list means the record can be used."""
    problems = []
    source = data.get("input")
    if not (isinstance(source, dict) and source.get("name") and _number(source.get("v")) and source["v"] > 0):
        return ['"input" needs "name" and "v" (volts), e.g. {"name": "VIN", "v": 12, "max_a": 1.0}.']
    names = {source["name"]}
    for i, rail in enumerate(data.get("rails") or [], 1):
        name = rail.get("name") if isinstance(rail, dict) else None
        if not name or name in names:
            problems.append(f"rail {i}: needs a \"name\" that is used once.")
            continue
        names.add(name)
        if rail.get("type") not in TYPES:
            problems.append(f'rail {name}: "type" must be one of {", ".join(TYPES)}.')
        if not (_number(rail.get("v")) and rail["v"] > 0):
            problems.append(f'rail {name}: "v" is the output voltage, above 0.')
        if rail.get("type") in ("buck", "boost") and not (_number(rail.get("eff")) and 0 < rail["eff"] <= 1):
            problems.append(f'rail {name}: a {rail["type"]} needs "eff" between 0 and 1 from the datasheet curve at this load.')
    known = [r for r in data.get("rails") or [] if isinstance(r, dict) and r.get("name")]
    for rail in known:
        if rail.get("from") not in names or rail.get("from") == rail["name"]:
            problems.append(f'rail {rail["name"]}: "from" must name the input or another rail.')
    for i, item in enumerate(data.get("loads") or [], 1):
        if not (isinstance(item, dict) and item.get("rail") in names and _number(item.get("a")) and item["a"] >= 0):
            problems.append(f'load {i}: needs "name", "rail" (a known rail) and "a" (usual current in A).')
    if not data.get("loads"):
        problems.append('"loads" is empty: list what each rail feeds.')
    return problems


def budget(data):
    """Return (rows, problems). A row: name, volts, usual A, peak A, limit A, used %, input A, heat W, junction °C, part."""
    source, rails = data["input"], data.get("rails") or []
    ambient = data.get("ambient", 25)
    volts = {source["name"]: source["v"], **{r["name"]: r["v"] for r in rails}}
    done = {}

    def draw(name, trail=()):
        """(usual, peak) current drawn from this rail by its loads and the rails below it."""
        if name in trail:
            raise ValueError(f"The rails form a loop at {name}.")
        if name not in done:
            usual = sum(x["a"] for x in data["loads"] if x["rail"] == name)
            peak = sum(x.get("peak_a", x["a"]) for x in data["loads"] if x["rail"] == name)
            for rail in rails:
                if rail["from"] == name:
                    u, p = draw(rail["name"], trail + (name,))
                    usual, peak = usual + taken(rail, u), peak + taken(rail, p)
            done[name] = (usual, peak)
        return done[name]

    def taken(rail, amps):
        """Input current of a regulator for an output current."""
        quiet = rail.get("iq_ma", 0) / 1000
        if rail["type"] in ("buck", "boost"):
            return rail["v"] * amps / (rail["eff"] * volts[rail["from"]]) + quiet
        return amps + quiet

    rows, problems = [], []
    for rail in rails:
        usual, peak = draw(rail["name"])
        vin = volts[rail["from"]]
        if rail["type"] == "ldo":
            heat = (vin - rail["v"]) * usual + vin * rail.get("iq_ma", 0) / 1000
            if vin - rail["v"] < rail.get("dropout", 0):
                problems.append((rail["name"], f"{vin:g} V in is less than {rail['v']:g} V plus the {rail['dropout']:g} V dropout",
                                 "raise the input, lower the output or take a regulator with less dropout"))
            elif vin <= rail["v"]:
                problems.append((rail["name"], f"an LDO cannot make {rail['v']:g} V from {vin:g} V", "use a boost converter or another input"))
        elif rail["type"] in ("buck", "boost"):
            heat = rail["v"] * usual * (1 / rail["eff"] - 1)
            if (rail["type"] == "buck") != (vin > rail["v"]):
                problems.append((rail["name"], f"a {rail['type']} cannot make {rail['v']:g} V from {vin:g} V", "choose the other converter type"))
        else:
            heat = usual ** 2 * rail.get("r_ohm", 0)
        limit = rail.get("limit_a")
        used = 100 * usual / limit if limit else None
        hot = ambient + heat * rail["theta_ja"] if rail.get("theta_ja") else None
        rows.append((rail["name"], rail["v"], usual, peak, limit, used, taken(rail, usual), heat, hot, rail.get("part", "")))
        if limit and peak > limit:
            problems.append((rail["name"], f"peak load {peak:.3f} A is above the {limit:g} A limit of {rail.get('part') or 'the regulator'}",
                             "take a stronger regulator or move loads to another rail"))
        elif limit and used > 100 - MARGIN:
            problems.append((rail["name"], f"usual load {usual:.3f} A uses {used:.0f} % of {limit:g} A; {MARGIN:g} % must stay free",
                             "take a stronger regulator or reduce the load (SCH-03)"))
        elif not limit:
            problems.append((rail["name"], 'no "limit_a"', "write the regulator's output current limit from the datasheet"))
        tj = rail.get("tj_max", 125)
        if hot is not None and hot > tj - TJ_MARGIN:
            problems.append((rail["name"], f"{rail.get('part') or 'regulator'} turns {heat:.2f} W into heat: about {hot:.0f} °C junction at "
                             f"{ambient:g} °C ambient, limit {tj:g} °C less {TJ_MARGIN:g} °C",
                             "more copper or a bigger package, a switching regulator, or less voltage drop (LAY-12)"))
        elif hot is None and heat > 0.25:
            problems.append((rail["name"], f"{heat:.2f} W of heat but no \"theta_ja\"", "write the junction-to-ambient value (°C/W) from the datasheet"))
    usual, peak = draw(source["name"])
    rows.insert(0, (source["name"], source["v"], usual, peak, source.get("max_a"), 100 * usual / source["max_a"] if source.get("max_a") else None,
                    usual, None, None, "input"))
    if source.get("max_a") and peak > source["max_a"]:
        problems.append((source["name"], f"peak input {peak:.3f} A is above the {source['max_a']:g} A the source gives",
                         "reduce the load or ask for a stronger source (INT-05)"))
    return rows, problems


def bring_up(data, rows, probes=None, title=""):
    """First power-up steps with expected values from the power tree (VER-09); probes: {net: where to measure}."""
    source, probes = data["input"], probes or {}
    where = lambda net: probes.get(net) or probes.get(net.lstrip("+")) or "test point or pin of this net"
    rails = {r["name"]: r for r in data.get("rails") or []}
    rows = [r for r in rows if r[0] in rails]
    first = sum(r[6] for r in rows if rails[r[0]]["from"] == source["name"]) + sum(x["a"] for x in data["loads"] if x["rail"] == source["name"])
    limit = max(0.05, round(first * 1.5, 2))
    steps = [("Look at the board: bridges, turned or missing parts, polarity", "whole board", "no fault")]
    steps += [(f"Power off: resistance {name} to GND", where(name), "not a short (well above 10 Ω)")
              for name in [source["name"]] + [r[0] for r in rows]]
    steps.append((f"Supply set to {source['v']:g} V, current limit {limit:g} A, then power on", where(source["name"]),
                  f"about {first:.3f} A or less; at the limit: power off"))
    for row in rows:
        rail = rails[row[0]]
        tol = rail.get("tol", 5)
        steps.append((f"Voltage of {row[0]} (made by {row[9] or rail['type']})", where(row[0]),
                      f"{row[1] * (1 - tol / 100):.3g} … {row[1] * (1 + tol / 100):.3g} V"))
    warm = [f"{r[9] or r[0]} about {r[7]:.2f} W" + (f", {r[8]:.0f} °C inside" if r[8] is not None else "") for r in rows if r[7] >= 0.1]
    steps.append(("After 5 minutes: hot parts (finger near it, or thermal camera)", ", ".join(warm) or "regulators", "warm at most; nothing too hot to touch"))
    steps += [("Reset and clock (crystal or oscillator)", "", "running"), ("Programming / debug connection, if any", "", "connects"),
              ("Interface and function tests (INT-24 acceptance criteria)", "", "passed"),
              ("Write the measured values into REVIEW_LOG.md", "", "recorded")]
    lines = [f"# {title} Bring-up plan (VER-09)".replace("#  ", "# "), "",
             "Go in order. Write what you measured; a step not done stays \"not verified\". Out of limits: power off first.", "",
             "| # | Step | Where | Expected | Measured |", "| --: | :-- | :-- | :-- | :-- |"]
    lines += [f"| {i} | {step} | {place} | {expect} | |" for i, (step, place, expect) in enumerate(steps, 1)]
    return "\n".join(lines) + "\n"


def table(rows):
    """The power tree as a Markdown table (SCH-03)."""
    def cell(value, digits=3, unit=""):
        return "—" if value is None else f"{value:.{digits}f}{unit}"
    out = ["| Rail | V | Usual (A) | Peak (A) | Limit (A) | Used | In (A) | Heat (W) | Junction | Part |",
           "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |"]
    for name, v, usual, peak, limit, used, inp, heat, hot, part in rows:
        out.append(f"| {name} | {v:g} | {cell(usual)} | {cell(peak)} | {cell(limit, 2)} | {cell(used, 0, ' %')} | {cell(inp)} | "
                   f"{cell(heat, 2)} | {cell(hot, 0, ' °C')} | {part} |")
    return "\n".join(out) + "\n"
