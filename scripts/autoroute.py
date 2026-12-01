"""Run the Freerouting autorouter on a Specctra DSN file (LAY-14), any EDA tool.

Used by `projectctl.py autoroute`. The EDA tool (or its MCP server) exports the
board as .dsn and imports the routed .ses; this module only runs Freerouting in
between and reports what came back. It never opens or changes design files and
never downloads anything. Needs Java and a Freerouting JAR the user installed.
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

JAR_ENV = "FREEROUTING_JAR"
DEFAULT_JAR = Path.home() / ".kicad-mcp" / "freerouting.jar"  # same place KiCAD-MCP-Server uses
MIN_JAVA = 21
INSTALL_HINT = ("Freerouting not found. With the user's OK download the executable JAR from "
                "https://github.com/freerouting/freerouting/releases and pass --jar, set FREEROUTING_JAR "
                f"or save it as {DEFAULT_JAR}.")


def find_jar(jar=None):
    for candidate in (jar, os.environ.get(JAR_ENV), DEFAULT_JAR):
        if candidate and Path(candidate).is_file():
            return Path(candidate)
    return None


def find_java():
    home = os.environ.get("JAVA_HOME")
    if home:
        for name in ("java.exe", "java"):
            path = Path(home) / "bin" / name
            if path.is_file():
                return str(path)
    return shutil.which("java")


def _exec(cmd, timeout):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def java_version(java):
    """Return the major Java version, or None if it cannot be read."""
    try:
        out = _exec([java, "-version"], 30)
    except (OSError, subprocess.SubprocessError):
        return None
    match = re.search(r'version "(\d+)(?:\.(\d+))?', (out.stderr or "") + (out.stdout or ""))
    if not match:
        return None
    major = int(match.group(1))
    return int(match.group(2) or 0) if major == 1 else major  # "1.8" -> 8


def _names(text, block):
    """Net names inside (network (net NAME ...)) of a DSN or (routes (network_out (net NAME ...)) of a SES."""
    start = text.find(f"({block}")
    if start < 0:
        return set()
    return set(re.findall(r'\(net\s+("[^"]*"|[^\s()]+)', text[start:]))


def summary(dsn_path, ses_path):
    """Compare the DSN net list with the routed SES: (nets, routed, wires, vias, not_routed names)."""
    dsn = Path(dsn_path).read_text(encoding="utf-8", errors="replace")
    ses = Path(ses_path).read_text(encoding="utf-8", errors="replace")
    nets = _names(dsn, "network")
    routed = _names(ses, "network_out")
    wires = len(re.findall(r"\(wire\b", ses))
    vias = len(re.findall(r"\(via\b", ses))
    missing = sorted(n.strip('"') for n in nets - routed)
    return len(nets), len(routed), wires, vias, missing


def run(dsn, ses=None, jar=None, passes=20, timeout=600, force=False):
    """Run Freerouting headless; return (ses_path, notes). Raises ValueError with a clear reason."""
    dsn = Path(dsn)
    if not dsn.is_file() or dsn.suffix.lower() != ".dsn":
        raise ValueError(f"{dsn}: give the Specctra .dsn file exported from the EDA tool.")
    ses = Path(ses) if ses else dsn.with_suffix(".ses")
    if ses.exists() and not force:
        raise ValueError(f"Already there: {ses.name}. Use --force to overwrite.")
    jar_path = find_jar(jar)
    if not jar_path:
        raise ValueError(INSTALL_HINT)
    java = find_java()
    if not java:
        raise ValueError(f"Java not found. Freerouting needs Java {MIN_JAVA}+ (newer releases Java 25); "
                         "install it with the user's OK or set JAVA_HOME.")
    version = java_version(java)
    if version is not None and version < MIN_JAVA:
        raise ValueError(f"Java {version} found; Freerouting needs Java {MIN_JAVA}+ (newer releases Java 25).")
    ses.parent.mkdir(parents=True, exist_ok=True)
    cmd = [java, "-jar", str(jar_path), "-de", str(dsn), "-do", str(ses), "--gui.enabled=false", "-mp", str(passes)]
    try:
        result = _exec(cmd, timeout)
    except subprocess.TimeoutExpired:
        raise ValueError(f"Freerouting did not finish in {timeout} s; raise --timeout or lower --passes.") from None
    except OSError as exc:
        raise ValueError(f"Cannot start Java: {exc}") from exc
    if result.returncode != 0 or not ses.is_file():
        tail = ((result.stderr or "") + (result.stdout or "")).strip().splitlines()[-3:]
        raise ValueError("Freerouting failed" + (": " + " | ".join(tail) if tail else ".")
                         + " (a newer Freerouting may need a newer Java).")
    notes = []
    nets, routed, wires, vias, missing = summary(dsn, ses)
    notes.append(f"{routed} of {nets} nets have routes in the session ({wires} wires, {vias} vias).")
    if missing:
        shown = ", ".join(missing[:15]) + (" …" if len(missing) > 15 else "")
        notes.append(f"No route in the session for: {shown} (already routed/locked, single-pin, or left unrouted).")
    return ses, notes
