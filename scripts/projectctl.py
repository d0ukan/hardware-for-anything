"""Dependency-free workflow checks and record keeping.

Checks never export or change design files. Record commands (set, deliverables,
approve, revoke, review, block, unblock) only update project/workflow-state.json
after validating it. The manifest command only writes Manufacturing/<rev>/MANIFEST.sha256.
The name command prints the output file prefix, e.g. DR00627-R01 or DR00627-AV-R01.
check-bom checks BOM/PnP files; next prints the next missing step and its command.
export-bom writes the release BOM files (grouped CSV always; XLSX/PDF from the
templates when openpyxl / LibreOffice are installed) into Manufacturing/<rev>/;
export-pnp does the same for a PnP/CPL export from any EDA tool; collect-outputs
copies Gerber/drill, STEP and PDFs exported by any EDA tool into the standard
names (optionally exporting them first with kicad-cli). autoroute runs the Freerouting
autorouter on a Specctra .dsn exported by any EDA tool and writes the .ses (LAY-14).
pinmap writes the firmware pin table
and C header from a netlist (SCH-17). check-silk finds unreadable silkscreen text on a KiCad
board and suggests a free position (LAY-30). sch-pdf makes one schematic PDF with the cover
first (SCH-15). block-diagram draws the block diagram in the fixed style (INT-26).
check-sch finds hard to follow wires and labels (SCH-10/11); make-symbol draws ICs with their
inner function (SCH-18). sparam and sim-plot draw simulation results with their limits (VER-08, RF-09).
check-current, check-netlist and cost check power traces, schematic against board and parts cost.
derating and tolerance check part stress and worst-case corners (VER-07); diff lists what changed between two
revisions; bring-up writes the first power-up plan (VER-09); check-route finds wandering traces and ragged pours (LAY-23); analysis-report puts every result on one page and pattern / field-map draw an antenna pattern and a field map (VER-08); stop and audit record and list the user stops (AI-02).
impedance gives trace width and gap from the manufacturer's stack-up
(DIF-03/04); check-length measures length matching, widths, gaps, the plane under the line and return vias on a KiCad board (DIF-11).
check-place measures decoupling distance and test point coverage; power-budget adds up the power tree; gerber-preview
draws the manufacturing files. They never change design files, except check-sch --list-into on the sheet you name.

When the project is a git repository, approvals and reviews also store the git
commit they were recorded at. They always store SHA-256 hashes of the design
files under Hardware/ as well, so the check still works without git (plain
folder, ZIP download) and when git is missing later. The manufacturing review stores the
manifest hash. Export and release checks then fail if design files under
Hardware/ (tracked or new) changed after the record, or if the release files
changed after the manufacturing review, so a review cannot silently cover a
later change. This tool never commits or pushes.
"""

import argparse
import csv
import datetime
import unicodedata
import fnmatch
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_STATE = ROOT / "project" / "workflow-state.json"
DEFAULT_MANUFACTURING = ROOT / "Manufacturing"
MANIFEST_NAME = "MANIFEST.sha256"

APPROVAL_STATES = {"PENDING", "APPROVED"}
REVIEW_STATES = {"PENDING", "PASS", "REWORK", "BLOCKED"}
REVIEW_KEYS = ("schematic", "pcb", "manufacturing")
SECOND_REVIEW_KEYS = {"schematic": "schematic_2", "pcb": "pcb_2"}
REVIEW_DEPTHS = ("Light", "Medium", "High")
DEFAULT_REVIEW_DEPTH = "Medium"
TEXT_FIELDS = ("project_name", "requirements_revision", "pcb_requirements_revision", "design_revision")
OPTIONAL_TEXT_FIELDS = ("project_code", "review_depth")
SETTABLE_FIELDS = TEXT_FIELDS + OPTIONAL_TEXT_FIELDS
HASH_FIELDS = {"schematic": "schematic_sha256", "design": "design_sha256"}
OPTIONAL_RECORD_FIELDS = ("recorded_on", "recorded_by", "commit", "manifest_sha256") + tuple(HASH_FIELDS.values())
GATES = {"G0": "input_approval", "G0.5": "pcb_input_approval", "G1": "export_approval"}
# User stops between the gates (AI-02): name -> (what the user is shown or asked, what it unlocks).
STOPS = {
    "block-diagram": ("Block diagram and main parts shown, user OK (SCH-15, AI-02)", "the schematic review"),
    "schematic": ("User asked whether to check the schematic (SCH-08)", "G0.5"),
    "placement": ("Placement shown with images, user OK before routing (LAY-35)", "the PCB review"),
    "pcb": ("User asked whether to check the PCB (LAY-32)", "G1"),
}
STOP_STATES = ("PENDING", "OK", "SKIPPED")
RESERVED_RELEASE_NAMES = {"templates"}
JUNK_FILES = {"thumbs.db", "desktop.ini", ".ds_store"}

DESIGN_DIR = "Hardware"
SCHEMATIC_GLOBS = ("*.kicad_sch", "*.SchDoc", "*.sch")
# Output-job files that EDA tools rewrite during export; not design changes.
DESIGN_EXCLUDE_GLOBS = ("*.OutJob",)
# Without git: local EDA files that are not design content (mirrors .gitignore).
HASH_IGNORE_FILES = ("*.kicad_prl", "*.kicad_sch-bak", "*.kicad_pcb-bak", "*.lck", "*.tmp", "*.bak", "*~",
                     "_autosave-*", "fp-info-cache", "*.dsn", "*.ses", "*.PcbDocPreview", "*.SchDocPreview",
                     "*.LdrDocPreview", "*.PrjPcbStructure") + DESIGN_EXCLUDE_GLOBS
HASH_IGNORE_DIRS = ("*-backups", "History", "__Previews", "logs", "Project Logs for*", "Project Outputs for*",
                    ".git", "#auto_saved_files#")

NAME_PART = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.]*$")
VARIANT = re.compile(r"^[A-Z]$")
COMMIT = re.compile(r"^[0-9a-f]{7,64}$")
SHA256 = re.compile(r"^[0-9a-f]{64}$")


class StateError(ValueError):
    """Invalid or unreadable workflow-state file."""


class InputError(StateError):
    """Unreadable or malformed input file other than the state (BOM, PnP, manifest)."""


def nonempty_text(value):
    return isinstance(value, str) and bool(value.strip())


# --- State schema -------------------------------------------------------------

def validate_state(state):
    """Validate the schema without treating a new, pending project as invalid."""
    if not isinstance(state, dict):
        raise StateError("State must be a JSON object.")
    if type(state.get("schema_version")) is not int or state["schema_version"] != 2:
        raise StateError("Unsupported or missing schema_version (expected 2; see project/README.md).")

    for key in TEXT_FIELDS:
        if key not in state or (state[key] is not None and not nonempty_text(state[key])):
            raise StateError(f"{key} must be a nonempty string or null.")
    code = state.get("project_code")
    if code is not None and not (isinstance(code, str) and NAME_PART.match(code)):
        raise StateError("project_code must use letters, digits, '_' or '.' (e.g. DR00627) or be null.")
    deliverables = state.get("deliverables")
    if deliverables is not None and not (
        isinstance(deliverables, list)
        and all(isinstance(d, str) and NAME_PART.match(d) for d in deliverables)
        and len({d.lower() for d in deliverables}) == len(deliverables)
    ):
        raise StateError("deliverables must be a list of unique names like BOM, PnP, Gerber, or null.")
    depth = state.get("review_depth")
    if depth is not None and depth not in REVIEW_DEPTHS:
        raise StateError("review_depth must be Light, Medium, High or null (null means Medium).")

    def validate_record(record, name, statuses, accepted):
        if not isinstance(record, dict):
            raise StateError(f"{name} must be an object.")
        status = record.get("status")
        if not isinstance(status, str) or status not in statuses:
            raise StateError(f"{name}.status is invalid.")
        for field in ("revision", "evidence"):
            if field not in record or (record[field] is not None and not nonempty_text(record[field])):
                raise StateError(f"{name}.{field} must be a nonempty string or null.")
        for field in OPTIONAL_RECORD_FIELDS:
            if field in record and record[field] is not None and not nonempty_text(record[field]):
                raise StateError(f"{name}.{field} must be a nonempty string or null.")
        if record.get("commit") is not None and not COMMIT.match(record["commit"]):
            raise StateError(f"{name}.commit must be a hexadecimal git commit id.")
        for field in ("manifest_sha256",) + tuple(HASH_FIELDS.values()):
            if record.get(field) is not None and not SHA256.match(record[field]):
                raise StateError(f"{name}.{field} must be a SHA-256 hex digest.")
        if status == accepted and not (nonempty_text(record["revision"]) and nonempty_text(record["evidence"])):
            raise StateError(f"{name} {accepted} requires a revision and evidence.")

    validate_record(state.get("input_approval"), "input_approval", APPROVAL_STATES, "APPROVED")
    validate_record(state.get("pcb_input_approval"), "pcb_input_approval", APPROVAL_STATES, "APPROVED")
    validate_record(state.get("export_approval"), "export_approval", APPROVAL_STATES, "APPROVED")
    reviews = state.get("reviews")
    if not isinstance(reviews, dict):
        raise StateError("reviews must be an object.")
    for key in REVIEW_KEYS:
        validate_record(reviews.get(key), f"reviews.{key}", REVIEW_STATES, "PASS")
    for key in SECOND_REVIEW_KEYS.values():
        if key in reviews:
            validate_record(reviews[key], f"reviews.{key}", REVIEW_STATES, "PASS")

    stops = state.get("stops")
    if stops is not None:
        if not isinstance(stops, dict) or set(stops) - set(STOPS):
            raise StateError(f"stops must be an object with: {', '.join(STOPS)}.")
        for key, record in stops.items():
            validate_record(record, f"stops.{key}", STOP_STATES, "OK")
            if record["status"] == "SKIPPED" and not (nonempty_text(record["revision"]) and nonempty_text(record["evidence"])):
                raise StateError(f"stops.{key} SKIPPED requires a revision and evidence (the user's words).")

    blockers = state.get("blocking_issues")
    if not isinstance(blockers, list) or not all(nonempty_text(x) for x in blockers):
        raise StateError("blocking_issues must be an array of nonempty issue IDs.")
    if len(blockers) != len(set(blockers)):
        raise StateError("blocking_issues contains duplicate IDs.")
    return state


def load_state(path):
    """Load a valid UTF-8 state file."""
    try:
        with Path(path).open(encoding="utf-8") as handle:
            state = json.load(handle)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise StateError(f"Cannot read state: {exc}") from exc
    return validate_state(state)


def save_state(path, state):
    """Validate, then atomically write the state file (UTF-8, LF, 2-space indent)."""
    validate_state(state)
    path = Path(path)
    text = json.dumps(state, indent=2, ensure_ascii=False) + "\n"
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".state-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


# --- Gates --------------------------------------------------------------------

def review_depth(state):
    return state.get("review_depth") or DEFAULT_REVIEW_DEPTH


def _pending():
    return {"status": "PENDING", "revision": None, "evidence": None}


def second_review_errors(state, kind, revision, scope, changed=None):
    """High review depth: a second, independent PASS by a different reviewer."""
    if review_depth(state) != "High":
        return []
    first = state["reviews"][kind]
    second = state["reviews"].get(SECOND_REVIEW_KEYS[kind]) or _pending()
    label = "Second schematic review (High depth)" if kind == "schematic" else "Second PCB review (High depth)"
    problem = record_problem(second, label, "PASS", revision, scope, changed)
    if problem:
        return [problem]
    a, b = first.get("recorded_by"), second.get("recorded_by")
    if not (nonempty_text(a) and nonempty_text(b)):
        return [f"{label}: record both reviewers with --by."]
    if a.strip().lower() == b.strip().lower():
        return [f"{label}: must be a different reviewer than the first review."]
    return []


def record_problem(record, label, expected_status, revision, scope=None, changed=None):
    """Return the first problem with one approval/review record, or None."""
    if record["status"] != expected_status:
        return f"{label}: requires {expected_status}."
    if not nonempty_text(revision) or record["revision"] != revision:
        return f"{label}: revision does not match the current revision."
    check = changed(record, scope) if scope and changed else None
    if check is not None:
        result, ref = check
        if result is None:
            return f"{label}: cannot verify design files against {ref}."
        if result:
            return f"{label}: design files changed after {ref}; review again."
    return None


def stop_errors(state, names=tuple(STOPS)):
    """Missing user stops; a project whose state has no "stops" (started before v1.99) is not checked."""
    stops, design = state.get("stops"), state["design_revision"]
    if stops is None:
        return []
    found = []
    for name in names:
        record = stops.get(name) or {}
        if record.get("status") not in ("OK", "SKIPPED") or record.get("revision") != design:
            found.append(f"User stop '{name}' is not recorded for {design or 'this revision'}: {STOPS[name][0]}. "
                         f'Do it, then: projectctl.py stop {name} OK --evidence "<what the user said>"')
    return found


def record_stop(state, name, status, evidence, by=None):
    if name not in STOPS:
        raise StateError(f"Unknown stop: {name}")
    if not nonempty_text(state["design_revision"]):
        raise StateError("Set design_revision first.")
    record = {}
    _set_record(record, status, status, state["design_revision"] if status != "PENDING" else None,
                evidence if status != "PENDING" else None, by)
    state.setdefault("stops", {})[name] = record
    return validate_state(state)


def gate_errors(state, *, layout=False, release=False, changed=None):
    """Return unmet conditions for layout, export or final manufacturing release.

    changed(commit, scope) -> True/False/None reports whether design files
    (scope "schematic" or "design") changed since a recorded commit; None means
    it could not be verified. Records without a commit are not checked.
    """
    if layout and release:
        raise ValueError("Choose one gate.")
    validate_state(state)
    errors = []
    requirements = state["requirements_revision"]
    pcb_requirements = state["pcb_requirements_revision"]
    design = state["design_revision"]
    if not nonempty_text(state["project_name"]):
        errors.append("Project name is missing.")
    if not nonempty_text(requirements):
        errors.append("Requirements revision is missing.")
    if not nonempty_text(pcb_requirements):
        errors.append("PCB requirements revision is missing.")
    if not nonempty_text(design):
        errors.append("Design revision is missing.")
    if not layout and not nonempty_text(state.get("project_code")):
        errors.append("Project code is missing (needed to name outputs).")

    checks = [
        (state["input_approval"], "G0 input approval", "APPROVED", requirements, None),
        (state["pcb_input_approval"], "G0.5 PCB input approval", "APPROVED", pcb_requirements, None),
        (state["reviews"]["schematic"], "Schematic review", "PASS", design, "schematic"),
    ]
    if not layout:
        checks += [
            (state["reviews"]["pcb"], "PCB review", "PASS", design, "design"),
            (state["export_approval"], "G1 export approval", "APPROVED", design, "design"),
        ]
    if release:
        checks.append((state["reviews"]["manufacturing"], "Manufacturing review", "PASS", design, "design"))
        if not state.get("deliverables"):
            errors.append("Deliverables are not set (e.g. projectctl.py deliverables BOM PnP Gerber SCH ASSY FAB).")
    for record, label, status, revision, scope in checks:
        problem = record_problem(record, label, status, revision, scope, changed)
        if problem:
            errors.append(problem)
    errors += second_review_errors(state, "schematic", design, "schematic", changed)
    if not layout:
        errors += second_review_errors(state, "pcb", design, "design", changed)
    errors += stop_errors(state, ("block-diagram", "schematic") if layout else tuple(STOPS))
    if state["blocking_issues"]:
        errors.append("Open blocking issues: " + ", ".join(state["blocking_issues"]))
    return errors


# --- Git helpers (optional; everything works without git) --------------------

def _git(repo_root, *args, timeout=60):
    try:
        # core.fsmonitor off: never run hooks from an untrusted repo's config while only reading.
        return subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(repo_root), *args],
                              capture_output=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None


def default_repo_root(state_path):
    """Project root for a state file: the parent of project/, else its own folder."""
    folder = Path(state_path).resolve().parent
    return folder.parent if folder.name == "project" else folder


def git_head(repo_root):
    """Return the current commit hash, or None when git or the repo is missing."""
    out = _git(repo_root, "rev-parse", "HEAD", timeout=20)
    head = out.stdout.decode().strip() if out else ""
    return head if out and out.returncode == 0 and COMMIT.match(head) else None


def _design_paths(scope):
    if scope == "schematic":
        return [f":(glob){DESIGN_DIR}/**/{g}" for g in SCHEMATIC_GLOBS]
    return [DESIGN_DIR] + [f":(exclude,glob){DESIGN_DIR}/**/{g}" for g in DESIGN_EXCLUDE_GLOBS]


def design_dirty(repo_root):
    """True when Hardware/ has uncommitted or untracked changes; None without git."""
    if git_head(repo_root) is None:
        return None
    out = _git(repo_root, "status", "--porcelain", "--untracked-files=all", "--", *_design_paths("design"))
    if out is None or out.returncode != 0:
        return None
    return bool(out.stdout.strip())


def git_change_detector(repo_root):
    """Return changed(commit, scope) for gate_errors, or None without git."""
    if git_head(repo_root) is None:
        return None

    def changed(commit, scope):
        if not COMMIT.match(commit or ""):
            return None
        paths = _design_paths(scope)
        diff = _git(repo_root, "diff", "--quiet", commit, "--", *paths)
        if diff is None or diff.returncode not in (0, 1):
            return None
        if diff.returncode == 1:
            return True
        new = _git(repo_root, "ls-files", "--others", "--exclude-standard", "--", *paths)
        if new is None or new.returncode != 0:
            return None
        return bool(new.stdout.strip())

    return changed


def _match(name, patterns):
    """Case-insensitive glob match, the same on Windows, macOS and Linux."""
    name = name.lower()
    return any(fnmatch.fnmatchcase(name, p.lower()) for p in patterns)


def _hash_ignored(name, patterns):
    return name.lower() in JUNK_FILES or _match(name, patterns)


def design_hashes(repo_root):
    """SHA-256 over the design files under Hardware/ (no git needed), per scope."""
    base = Path(repo_root) / DESIGN_DIR
    files = []
    if base.is_dir():
        for folder, dirs, names in os.walk(base):
            dirs[:] = sorted(d for d in dirs if not _hash_ignored(d, HASH_IGNORE_DIRS))
            for name in names:
                path = Path(folder) / name
                if not _hash_ignored(name, HASH_IGNORE_FILES) and path.is_file():
                    rel = unicodedata.normalize("NFC", path.relative_to(base).as_posix())
                    files.append((rel, path))
    files.sort()
    result = {}
    for scope, globs in (("schematic", SCHEMATIC_GLOBS), ("design", None)):
        digest = hashlib.sha256()
        for rel, path in files:
            if globs and not _match(path.name, globs):
                continue
            digest.update(rel.encode("utf-8", "surrogatepass") + b"\0" + _sha256(path).encode("ascii") + b"\n")
        result[scope] = digest.hexdigest()
    return result


def change_detector(repo_root):
    """Return changed(record, scope) -> None or (True/False/None, reference).

    Records with a git commit are checked with git; records with file hashes
    (recorded without git) are checked against the current design file hashes.
    """
    git_changed = git_change_detector(repo_root)
    cache = {}

    def changed(record, scope):
        commit = record.get("commit")
        if nonempty_text(commit) and git_changed:
            return git_changed(commit, scope), f"commit {commit[:12]}"
        stored = record.get(HASH_FIELDS.get(scope, ""))
        if nonempty_text(stored):
            if "hashes" not in cache:
                cache["hashes"] = design_hashes(repo_root)
            return cache["hashes"][scope] != stored, "the recorded design file hash"
        if nonempty_text(commit):
            # Recorded with git, but git (or the repo) is not available now: do not pass silently.
            return None, f"commit {commit[:12]} (git is not available; restore the git repo or review again)"
        return None

    return changed


# --- Record updates (pure functions on a state dict) -------------------------

def _today():
    return datetime.datetime.now(datetime.timezone.utc).date().isoformat()


def _set_record(record, status, accepted, revision, evidence, by, commit=None, extra=None):
    for field in OPTIONAL_RECORD_FIELDS:
        record.pop(field, None)
    if status == "PENDING":
        record.update(status="PENDING", revision=None, evidence=None)
        return
    if status == accepted and not (nonempty_text(revision) and nonempty_text(evidence)):
        raise StateError(f"{status} requires --revision and --evidence.")
    record.update(
        status=status,
        revision=revision if nonempty_text(revision) else None,
        evidence=evidence if nonempty_text(evidence) else None,
        recorded_on=_today(),
        recorded_by=by if nonempty_text(by) else None,
    )
    if nonempty_text(commit):
        record["commit"] = commit
    for key, value in (extra or {}).items():
        if value is not None:
            record[key] = value


def set_field(state, field, value):
    if field not in SETTABLE_FIELDS:
        raise StateError(f"Unknown field: {field}")
    if field == "review_depth" and nonempty_text(value):
        value = value.strip().capitalize()
    state[field] = value if nonempty_text(value) else None
    return validate_state(state)


def set_deliverables(state, names):
    state["deliverables"] = list(names) or None
    return validate_state(state)


def _hash_extra(hashes):
    return {HASH_FIELDS[k]: v for k, v in (hashes or {}).items() if k in HASH_FIELDS}


def approve(state, gate, revision, evidence, by=None, commit=None, hashes=None):
    _set_record(state[GATES[gate]], "APPROVED", "APPROVED", revision, evidence, by, commit, _hash_extra(hashes))
    return validate_state(state)


def revoke(state, gate):
    _set_record(state[GATES[gate]], "PENDING", "APPROVED", None, None, None)
    return validate_state(state)


def record_review(state, kind, status, revision=None, evidence=None, by=None, commit=None, manifest_sha256=None,
                  second=False, hashes=None):
    if kind not in REVIEW_KEYS:
        raise StateError(f"Unknown review: {kind}")
    if status not in REVIEW_STATES:
        raise StateError(f"Unknown review status: {status}")
    key = kind
    if second:
        if kind not in SECOND_REVIEW_KEYS:
            raise StateError("A second review exists only for schematic and pcb.")
        key = SECOND_REVIEW_KEYS[kind]
        state["reviews"].setdefault(key, _pending())
    _set_record(state["reviews"][key], status, "PASS", revision, evidence, by, commit,
                {"manifest_sha256": manifest_sha256, **_hash_extra(hashes)})
    return validate_state(state)


def block(state, issue_id):
    if not nonempty_text(issue_id):
        raise StateError("Issue ID must be nonempty.")
    if issue_id not in state["blocking_issues"]:
        state["blocking_issues"].append(issue_id)
    return validate_state(state)


def unblock(state, issue_id):
    if issue_id not in state["blocking_issues"]:
        raise StateError(f"{issue_id} is not an open blocking issue.")
    state["blocking_issues"].remove(issue_id)
    return validate_state(state)


# --- Output naming -----------------------------------------------------------

def output_name(state, variant=None):
    """Return the output prefix: <code>-<rev> or <code>-<variant>V-<rev>."""
    code, rev = state.get("project_code"), state["design_revision"]
    if not nonempty_text(code):
        raise StateError("project_code is not set.")
    if not (nonempty_text(rev) and NAME_PART.match(rev)):
        raise StateError("design_revision is not set or cannot be used in a file name.")
    if variant is None:
        return f"{code}-{rev}"
    if not VARIANT.match(variant):
        raise StateError("Variant must be one capital letter (A-Z).")
    return f"{code}-{variant}V-{rev}"


def naming_errors(folder, state):
    """Release files must start with the project code.

    Files inside a folder whose name starts with the code (for example an
    unzipped DR00627-R01_Gerber/ folder) are accepted as they are. Board-ID
    folders of multi-PCB releases are checked like the top level.
    """
    code = state.get("project_code")
    folder = Path(folder)
    if not nonempty_text(code) or not folder.is_dir():
        return []
    prefix = code + "-"
    return [
        f"File name does not start with project code {code}: {rel}"
        for rel in _release_files(folder)
        if not any(part.startswith(prefix) for part in rel.split("/"))
    ]


def deliverable_errors(folder, state):
    """Every deliverable (e.g. BOM, Gerber) must exist as <code>-..._<name>.* in the release."""
    names = state.get("deliverables") or []
    code = state.get("project_code")
    folder = Path(folder)
    if not names or not nonempty_text(code):
        return []
    files = [rel.split("/")[-1].lower() for rel in _release_files(folder)] if folder.is_dir() else []
    folders = [p.name.lower() for p in folder.rglob("*") if p.is_dir()] if folder.is_dir() else []
    errors = []
    for name in names:
        tag = re.compile(rf"_{re.escape(name.lower())}(\.[^.]*)?$")
        found = any(entry.startswith(code.lower() + "-") and tag.search(entry) for entry in files + folders)
        if not found:
            errors.append(f"Deliverable missing: {code}-..._{name}.* (see deliverables in workflow-state.json)")
    return errors


# --- BOM / PnP checks ---------------------------------------------------------

BOM_REQUIRED = ("Designator", "Qty", "MPN", "DNP", "Alternate MPN")
PNP_REQUIRED = ("Designator", "Mid X", "Mid Y", "Layer", "Rotation")
DNP_TRUE = {"yes", "y", "true", "1", "dnp", "x"}
NO_ALTERNATE = ("muadil yok", "no alternate")
RISKY_LIFECYCLE = ("nrnd", "ltb", "last time buy", "eol", "obsolete", "end of life", "not recommended")
RANGE = re.compile(r"^([A-Za-z]+)(\d+)-(?:\1)?(\d+)$")


def _read_csv(path):
    """Return (header, [(line_number, row_dict)]) with stripped names; skip blank rows."""
    name = Path(path).name
    try:
        with Path(path).open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle)
            header = [h.strip() for h in next(reader, [])]
            rows = []
            for raw in reader:
                if not any(cell.strip() for cell in raw):
                    continue
                rows.append((reader.line_num, dict(zip(header, (c.strip() for c in raw)))))
    except UnicodeError as exc:
        raise InputError(f"{name}: not UTF-8 text; save the CSV as UTF-8 ({exc.reason}).") from exc
    except (OSError, csv.Error) as exc:
        raise InputError(f"Cannot read {name}: {exc}") from exc
    if len(header) == 1 and ";" in header[0]:
        raise InputError(f"{name}: columns are separated by ';'; save the CSV with ',' separators.")
    return header, rows


def _designators(text):
    refs = []
    for token in (t for t in re.split(r"[,;\s]+", text or "") if t):
        match = RANGE.match(token)
        if match and int(match.group(2)) <= int(match.group(3)) and int(match.group(3)) - int(match.group(2)) < 1000:
            refs += [f"{match.group(1)}{n}" for n in range(int(match.group(2)), int(match.group(3)) + 1)]
        else:
            refs.append(token)
    return refs


def _number(text):
    value = (text or "").strip().lower()
    if value.endswith("mm"):
        value = value[:-2].strip()
    try:
        return math.isfinite(float(value))
    except ValueError:
        return False


def bom_problems(bom_path, pnp_path=None):
    """Return (errors, warnings) for a BOM and its optional PnP file."""
    errors, warnings = [], []
    bom_name = Path(bom_path).name
    header, rows = _read_csv(bom_path)
    missing = [c for c in BOM_REQUIRED if c not in header]
    if missing:
        return [f"{bom_name}: missing columns: {', '.join(missing)}"], warnings
    seen, fitted, dnp = set(), set(), set()
    for line, row in rows:
        refs = _designators(row.get("Designator"))
        if not refs:
            errors.append(f"{bom_name}:{line}: empty Designator.")
            continue
        for ref in refs:
            if ref in seen:
                errors.append(f"{bom_name}:{line}: duplicate designator {ref}.")
            seen.add(ref)
        qty = row.get("Qty") or ""
        if not (qty.isascii() and qty.isdecimal()) or int(qty) != len(refs):
            errors.append(f"{bom_name}:{line}: Qty {qty or '(empty)'} does not match {len(refs)} designators.")
        is_dnp = (row.get("DNP") or "").lower() in DNP_TRUE
        (dnp if is_dnp else fitted).update(refs)
        if not is_dnp and not row.get("MPN"):
            errors.append(f"{bom_name}:{line}: fitted part without MPN ({', '.join(refs)}).")
        notes = (row.get("Notes") or "").lower()
        if not is_dnp and not row.get("Alternate MPN") and not any(n in notes for n in NO_ALTERNATE):
            warnings.append(f"{bom_name}:{line}: no Alternate MPN and no 'no alternate' note ({', '.join(refs)}).")
        if not is_dnp and "Lifecycle" in header:
            life = (row.get("Lifecycle") or "").strip().lower()
            if not life:
                warnings.append(f"{bom_name}:{line}: no Lifecycle status (DFM-17) ({', '.join(refs)}).")
            elif any(r in life for r in RISKY_LIFECYCLE) and "user approved" not in notes:
                warnings.append(f"{bom_name}:{line}: {row['Lifecycle']} part without 'user approved' note (DFM-17) "
                                f"({', '.join(refs)}).")
        if not is_dnp and "Stock" in header:
            stock = (row.get("Stock") or "").strip()
            counts = [int(n.replace(",", "").replace(".", "")) for n in re.findall(r"\d[\d.,]*", stock)]
            if not stock:
                warnings.append(f"{bom_name}:{line}: no Stock checked (DFM-17) ({', '.join(refs)}).")
            elif counts and max(counts) == 0 and "lead time" not in notes and "user approved" not in notes:
                warnings.append(f"{bom_name}:{line}: no stock and no 'lead time' or 'user approved' note (DFM-17) "
                                f"({', '.join(refs)}).")
    if pnp_path is None:
        return errors, warnings
    pnp_name = Path(pnp_path).name
    pheader, prow = _read_csv(pnp_path)
    missing = [c for c in PNP_REQUIRED if c not in pheader]
    if missing:
        return errors + [f"{pnp_name}: missing columns: {', '.join(missing)}"], warnings
    placed = set()
    for line, row in prow:
        ref = row.get("Designator") or ""
        if not ref:
            errors.append(f"{pnp_name}:{line}: empty Designator.")
            continue
        if ref in placed:
            errors.append(f"{pnp_name}:{line}: duplicate designator {ref}.")
        placed.add(ref)
        if (row.get("Layer") or "").lower() not in ("top", "bottom"):
            errors.append(f"{pnp_name}:{line}: Layer must be Top or Bottom.")
        for col in ("Mid X", "Mid Y", "Rotation"):
            if not _number(row.get(col)):
                errors.append(f"{pnp_name}:{line}: {col} is not a finite number.")
    for ref in sorted(placed & dnp):
        errors.append(f"{pnp_name}: DNP part {ref} must not be in PnP.")
    for ref in sorted(fitted - placed):
        errors.append(f"{pnp_name}: fitted part {ref} missing from PnP.")
    for ref in sorted(placed - fitted - dnp):
        errors.append(f"{pnp_name}: {ref} is not in the BOM.")
    return errors, warnings


def release_bom_problems(folder, require=False):
    """Check every *_BOM.csv in a release folder with its matching *_PnP.csv."""
    errors, warnings = [], []
    folder = Path(folder)
    boms = sorted(p for p in folder.rglob("*") if p.is_file() and p.name.lower().endswith("_bom.csv")) \
        if folder.is_dir() else []
    if require and not boms:
        return [f"No *_BOM.csv found in {folder}"], warnings
    for bom in boms:
        stem = bom.name[: -len("_BOM.csv")].lower()
        pnp = next((p for p in bom.parent.iterdir()
                    if p.is_file() and p.name.lower() == f"{stem}_pnp.csv"), None)
        e, w = bom_problems(bom, pnp)
        errors += e
        warnings += w
    return errors, warnings


# --- Manufacturing manifest --------------------------------------------------

def release_dir(manufacturing_dir, revision):
    if not nonempty_text(revision):
        raise StateError("design_revision is not set.")
    if any(ch in revision for ch in "/\\:") or revision in (".", ".."):
        raise StateError("design_revision cannot be used as a folder name.")
    if revision.lower() in RESERVED_RELEASE_NAMES:
        raise StateError(f"design_revision '{revision}' is a reserved folder name.")
    return Path(manufacturing_dir) / revision


def _sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _release_files(folder):
    return sorted(
        p.relative_to(folder).as_posix()
        for p in Path(folder).rglob("*")
        if p.is_file() and p.name != MANIFEST_NAME and p.name.lower() not in JUNK_FILES
    )


def write_manifest(folder):
    """Write MANIFEST.sha256 (sha256sum format) for every file in folder."""
    folder = Path(folder)
    if not folder.is_dir():
        raise StateError(f"Release folder not found: {folder}")
    files = _release_files(folder)
    if not files:
        raise StateError(f"Release folder is empty: {folder}")
    lines = [f"{_sha256(folder / rel)}  {rel}" for rel in files]
    with (folder / MANIFEST_NAME).open("w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")
    return len(files)


def manifest_hash(folder):
    manifest = Path(folder) / MANIFEST_NAME
    return _sha256(manifest) if manifest.is_file() else None


def manifest_errors(folder):
    """Return problems with the release folder's manifest; empty list means OK."""
    folder = Path(folder)
    manifest = folder / MANIFEST_NAME
    if not manifest.is_file():
        return [f"Manifest missing: {manifest}"]
    try:
        text = manifest.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        return [f"Manifest unreadable: {exc}"]
    listed = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        digest, sep, rel = line.partition("  ")
        parts = rel.replace("\\", "/").split("/")
        if not sep or not SHA256.match(digest) or rel.startswith(("/", "\\")) or ".." in parts or ":" in rel:
            return [f"Malformed manifest line: {line}"]
        if rel in listed:
            return [f"Duplicate manifest line: {rel}"]
        listed[rel] = digest
    errors = []
    for rel, digest in listed.items():
        path = folder / rel
        if not path.is_file():
            errors.append(f"Listed file missing: {rel}")
        elif _sha256(path) != digest:
            errors.append(f"Checksum mismatch: {rel}")
    for rel in _release_files(folder):
        if rel not in listed:
            errors.append(f"File not in manifest: {rel}")
    return errors


def manufacturing_review_errors(folder, state):
    """The manufacturing PASS must cover the current manifest."""
    record = state["reviews"]["manufacturing"]
    if record["status"] != "PASS" or not record.get("manifest_sha256"):
        return []
    if manifest_hash(folder) != record["manifest_sha256"]:
        return ["Manufacturing review: release files or manifest changed after the review; review again."]
    return []


# --- Next step ----------------------------------------------------------------

def next_step(state, folder, changed=None):
    """Return (who, what, command) for the first missing workflow step, or None."""
    design = state["design_revision"] or "<R01>"
    steps = [
        (not nonempty_text(state["project_name"]), "Manager", "Record the project name",
         'python scripts/projectctl.py set project_name "<name>"'),
        (not nonempty_text(state.get("project_code")), "Manager", "Record the project code",
         "python scripts/projectctl.py set project_code <DR00627>"),
        (not nonempty_text(state["design_revision"]), "Manager", "Record the design revision",
         "python scripts/projectctl.py set design_revision <R01>"),
        (not nonempty_text(state["requirements_revision"]), "Manager", "Record the requirements revision",
         "python scripts/projectctl.py set requirements_revision <REQ-1>"),
        (not state.get("review_depth") and state["input_approval"]["status"] != "APPROVED", "Manager",
         "Ask the user for the review depth (INT-53: Light / Medium / High)",
         "python scripts/projectctl.py set review_depth <Medium>"),
    ]
    for cond, who, what, cmd in steps:
        if cond:
            return who, what, cmd
    req, pcb = state["requirements_revision"], state["pcb_requirements_revision"]

    def stop(name, do):
        if stop_errors(state, (name,)):
            return "Manager", f"STOP and ask the user: {do}", f'python scripts/projectctl.py stop {name} OK --evidence "<what the user said>"'
        return None
    ordered = [
        (state["input_approval"], "G0 input approval", "APPROVED", req, None,
         "Manager", "Record the user's G0 approval",
         f'python scripts/projectctl.py approve G0 --revision {req} --evidence "<approval reference>"'),
    ]
    for record, label, status, rev, scope, who, what, cmd in ordered:
        if record_problem(record, label, status, rev, scope, changed):
            return who, what, cmd
    asked = stop("block-diagram", "show the block diagram and main parts, wait for the OK (SCH-15, AI-02)")
    if asked:
        return asked
    if record_problem(state["reviews"]["schematic"], "Schematic review", "PASS", design, "schematic", changed):
        return ("Reviewer", "Review the schematic; commit the design; record the result",
                f'python scripts/projectctl.py review schematic PASS --revision {design} --evidence "REVIEW_LOG.md#..."')
    if second_review_errors(state, "schematic", design, "schematic", changed):
        return "Reviewer 2", "Independent second schematic review (VER-13, clean context)", \
            f'python scripts/projectctl.py review schematic PASS --second --by "<reviewer 2>" --revision {design} --evidence "REVIEW_LOG.md#..."'
    if not nonempty_text(pcb):
        return "Manager", "Record the PCB input revision (G0.5 questions)", \
            "python scripts/projectctl.py set pcb_requirements_revision <PCB-1>"
    asked = stop("schematic", "do you want to check the schematic before the PCB? (SCH-08; SKIPPED if the user says no)")
    if asked:
        return asked
    if record_problem(state["pcb_input_approval"], "G0.5", "APPROVED", pcb, None, changed):
        return ("Manager", "Ask if the user wants to check the schematic (SCH-08); record the user's G0.5 approval; then layout",
                f'python scripts/projectctl.py approve G0.5 --revision {pcb} --evidence "<approval reference>"')
    asked = stop("placement", "show the placement images and suggestions, wait for the OK before routing (LAY-35)")
    if asked:
        return asked
    ordered = [
        (state["pcb_input_approval"], "G0.5", "APPROVED", pcb, None,
         "Manager", "Ask if the user wants to check the schematic (SCH-08); record the user's G0.5 approval; then layout",
         f'python scripts/projectctl.py approve G0.5 --revision {pcb} --evidence "<approval reference>"'),
        (state["reviews"]["pcb"], "PCB review", "PASS", design, "design",
         "Designer/Reviewer", "Place first and route only after the user's placement OK (LAY-35); then review the "
         "PCB, commit the design and record the result",
         f'python scripts/projectctl.py review pcb PASS --revision {design} --evidence "REVIEW_LOG.md#..."'),
    ]
    for record, label, status, rev, scope, who, what, cmd in ordered:
        if record_problem(record, label, status, rev, scope, changed):
            return who, what, cmd
    if second_review_errors(state, "pcb", design, "design", changed):
        return "Reviewer 2", "Independent second PCB review (VER-13, clean context)", \
            f'python scripts/projectctl.py review pcb PASS --second --by "<reviewer 2>" --revision {design} --evidence "REVIEW_LOG.md#..."'
    asked = stop("pcb", "do you want to check the PCB before export? (LAY-32; SKIPPED if the user says no)")
    if asked:
        return asked
    if record_problem(state["export_approval"], "G1", "APPROVED", design, "design", changed):
        return ("Manager", "Ask if the user wants to check the PCB (LAY-32); record the user's G1 export approval",
                f'python scripts/projectctl.py approve G1 --revision {design} --evidence "<approval reference>"')

    if not state.get("deliverables"):
        return "Manager", "Record the deliverables (INT-25)", \
            "python scripts/projectctl.py deliverables BOM PnP Gerber SCH ASSY FAB"
    if deliverable_errors(folder, state) or not Path(folder).is_dir():
        return "Designer", "Create the outputs in Manufacturing/<rev>/ with the prefix; then check-bom", \
            "python scripts/projectctl.py check-bom"
    if manifest_errors(folder):
        return "Designer", "Write the manifest (last export step)", "python scripts/projectctl.py manifest"
    if record_problem(state["reviews"]["manufacturing"], "Manufacturing review", "PASS", design, "design", changed) \
            or manufacturing_review_errors(folder, state):
        return "Reviewer", "Review the manufacturing files; the Manager records the result", \
            f'python scripts/projectctl.py review manufacturing PASS --revision {design} --evidence "REVIEW_LOG.md#..."'
    if state["blocking_issues"]:
        return "Designer", "Close the open blocking findings", "python scripts/projectctl.py unblock <F-001>"
    return None


# --- CLI ---------------------------------------------------------------------

def _add_common(parser, suppress=False):
    default = (lambda value: argparse.SUPPRESS) if suppress else (lambda value: value)
    parser.add_argument("--state", type=Path, default=default(DEFAULT_STATE), help="Path to workflow-state.json")
    parser.add_argument("--manufacturing-dir", type=Path, default=default(None),
                        help="Path to the Manufacturing folder (default: next to the project)")
    parser.add_argument("--repo-root", type=Path, default=default(None),
                        help="Git repository root used to bind records to commits (default: the project root)")


def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    _add_common(common, suppress=True)

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    _add_common(parser)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("status", "validate", "check-layout", "check-export", "check-release", "manifest", "next"):
        sub.add_parser(name, parents=[common])

    p = sub.add_parser("set", parents=[common], help="Set a revision, project name or code (omit value to clear)")
    p.add_argument("field", choices=SETTABLE_FIELDS)
    p.add_argument("value", nargs="?")

    p = sub.add_parser("deliverables", parents=[common],
                       help="Set the required outputs, e.g. BOM PnP Gerber SCH ASSY FAB (none clears)")
    p.add_argument("names", nargs="*")

    p = sub.add_parser("approve", parents=[common], help="Record a real user approval")
    p.add_argument("gate", choices=tuple(GATES))
    p.add_argument("--revision", required=True)
    p.add_argument("--evidence", required=True)
    p.add_argument("--by")

    p = sub.add_parser("stop", parents=[common],
                       help="Record that the user was shown or asked at a stop (AI-02); later steps are refused without it")
    p.add_argument("name", choices=tuple(STOPS))
    p.add_argument("status", choices=STOP_STATES, help="OK: user agreed · SKIPPED: user said to skip it · PENDING: reset")
    p.add_argument("--evidence", help="What the user said, in their words or a reference to it")
    p.add_argument("--by")

    sub.add_parser("audit", parents=[common],
                   help="One list of every gate, review, user stop and evidence file: what is done, missing or outdated")

    p = sub.add_parser("revoke", parents=[common], help="Reset an approval to PENDING")
    p.add_argument("gate", choices=tuple(GATES))

    p = sub.add_parser("review", parents=[common], help="Record a Reviewer result")
    p.add_argument("kind", choices=REVIEW_KEYS)
    p.add_argument("status", choices=sorted(REVIEW_STATES))
    p.add_argument("--revision")
    p.add_argument("--evidence")
    p.add_argument("--by")
    p.add_argument("--second", action="store_true",
                   help="Record the independent second review (review_depth High; schematic or pcb)")

    p = sub.add_parser("check-bom", parents=[common],
                       help="Check a BOM (and PnP); without arguments, every BOM in Manufacturing/<rev>/")
    p.add_argument("bom", nargs="?", type=Path)
    p.add_argument("--pnp", type=Path)

    p = sub.add_parser("export-bom", parents=[common],
                       help="Write <prefix>_BOM.csv/.xlsx/.pdf and _BOM_Supplier.csv/.xlsx from a checked BOM CSV")
    p.add_argument("bom", type=Path, help="Source BOM CSV (bom.csv template columns; one row per part or grouped)")
    p.add_argument("--variant", help="Variant letter, e.g. A")
    p.add_argument("--out", type=Path, help="Output folder (default: Manufacturing/<rev>/)")
    p.add_argument("--logo", type=Path, help="User's logo/icon/signature image for the header box (PNG/JPG)")
    p.add_argument("--info", action="append", default=[], metavar="FIELD=VALUE",
                   help='Header field, repeatable: "Designed=Dogu", "Checked=…", "Build qty=5", "Currency=USD", '
                        '"Company=…", "Signature=…", "Document no=…", "Date=2026-11-30", "Variant=Full"')
    p.add_argument("--no-pdf", action="store_true", help="Do not convert the XLSX to PDF")
    p.add_argument("--force", action="store_true", help="Overwrite existing output files")

    p = sub.add_parser("export-pnp", parents=[common],
                       help="Write <prefix>_PnP.csv/.txt/.xlsx/.pdf from a PnP/CPL/.pos export of any EDA tool")
    p.add_argument("pnp", type=Path, nargs="+", help="PnP export(s): KiCad .pos/.csv, Altium, EasyEDA, OrCAD/Allegro, "
                   "Eagle/Fusion .mnt/.mnb or any CSV/TXT with designator, X, Y, rotation, side columns")
    p.add_argument("--bom", type=Path, help="Checked BOM CSV: removes DNP parts, adds description/package, "
                   "and checks BOM against PnP")
    p.add_argument("--layer", choices=("Top", "Bottom"), help="Side for files without a side column (e.g. .mnt)")
    p.add_argument("--variant", help="Variant letter, e.g. A")
    p.add_argument("--out", type=Path, help="Output folder (default: Manufacturing/<rev>/)")
    p.add_argument("--logo", type=Path, help="User's logo/icon/signature image for the header box (PNG/JPG)")
    p.add_argument("--info", action="append", default=[], metavar="FIELD=VALUE", help="Header field, repeatable")
    p.add_argument("--no-pdf", action="store_true", help="Do not convert the XLSX to PDF")
    p.add_argument("--force", action="store_true", help="Overwrite existing output files")

    p = sub.add_parser("collect-outputs", parents=[common],
                       help="Copy EDA exports into the standard names: _Gerber.zip, .step, _SCH.pdf, _ASSY.pdf, _FAB")
    p.add_argument("--gerber", type=Path, help="Folder with the Gerber + drill files, or a .zip (any EDA)")
    p.add_argument("--step", type=Path, help="3D model .step/.stp")
    p.add_argument("--sch", type=Path, help="Schematic PDF")
    p.add_argument("--assy", type=Path, help="Assembly drawing PDF")
    p.add_argument("--fab", type=Path, help="Fab note (.md or .pdf)")
    p.add_argument("--render", type=Path, nargs="+", metavar="PNG",
                   help="3D images in order iso [top [bottom]]; go to Review/<rev>/ (LAY-32, SCH-15 cover)")
    p.add_argument("--kicad-pcb", type=Path, help="Optional: export Gerber, drill, STEP and 3D renders with kicad-cli")
    p.add_argument("--kicad-sch", type=Path, help="Optional: export the schematic PDF with kicad-cli")
    p.add_argument("--variant", help="Variant letter, e.g. A")
    p.add_argument("--out", type=Path, help="Release folder (default: Manufacturing/<rev>/)")
    p.add_argument("--force", action="store_true", help="Overwrite existing output files")

    p = sub.add_parser("autoroute", parents=[common],
                       help="Run Freerouting on a Specctra .dsn from any EDA tool and write the .ses (LAY-14)")
    p.add_argument("dsn", type=Path, help="Specctra DSN exported from the EDA tool, critical nets already routed "
                   "and locked")
    p.add_argument("--ses", type=Path, help="Output session file (default: next to the DSN)")
    p.add_argument("--jar", type=Path, help="freerouting JAR (default: FREEROUTING_JAR or ~/.kicad-mcp/freerouting.jar)")
    p.add_argument("--passes", type=int, default=20, help="Maximum routing passes (default 20)")
    p.add_argument("--timeout", type=int, default=600, help="Seconds before giving up (default 600)")
    p.add_argument("--force", action="store_true", help="Overwrite an existing .ses")

    p = sub.add_parser("pinmap", parents=[common],
                       help="Write the firmware pin table and C header from a netlist of any EDA tool (SCH-17)")
    p.add_argument("netlist", type=Path, help="KiCad .net, Protel netlist, or CSV with Ref, Pin, Pin name, Net")
    p.add_argument("--ref", action="append", default=[], help="MCU or module, e.g. U1 (repeatable)")
    p.add_argument("--connectors", action="store_true", help="Also write <prefix>_Connectors.md: pin and net of every connector")
    p.add_argument("--variant", help="Variant letter for the file prefix")
    p.add_argument("--out", type=Path, help="Output folder (default: Review/<rev>/)")
    p.add_argument("--force", action="store_true", help="Overwrite existing files")

    p = sub.add_parser("check-silk", parents=[common],
                       help="Find silkscreen text on pads, under parts or on other text, with a free position (LAY-30)")
    p.add_argument("board", type=Path, help="KiCad board file (.kicad_pcb); it is only read")
    p.add_argument("--order", default="above,right,left,below", help="Position order from PCB-20")
    p.add_argument("--inside", action="store_true", help="Designators inside their own part outline are allowed (PCB-20)")

    for name, text in (("sparam", "Smith chart, dB plot and limit table from a Touchstone file (.s1p/.s2p; RF-09, VER-08)"),
                       ("sim-plot", "Curves, measured values and limit table from a SPICE result table (VER-08)"),
                       ("pattern", "Radiation pattern from an angle / dBi table (cuts) or a theta / phi / dBi table (3D) (RF-07)"),
                       ("field-map", "Field, surface current or temperature map from an x / y / value table (VER-08)")):
        p = sub.add_parser(name, parents=[common], help=text)
        p.add_argument("source", type=Path, help="Result file; the pictures are written beside it")
        p.add_argument("--limit", action="append", default=[],
                       help="Pass limit, repeatable: 'S11<-10@860M-876M', 'S21>-2@860M-876M', 'V(out)<3.4', 'V(out)>3.2@1m-5m'")
        p.add_argument("--title", help="Block and case, e.g. 'Antenna match, nominal' (default: file name)")
        if name == "field-map":
            p.add_argument("--unit", default="", help="Unit of the value, e.g. A/m, V/m, °C")
            p.add_argument("--max", type=float, metavar="VALUE", help="Highest value that passes")
        if name == "pattern":
            p.add_argument("--series", help="Cuts to draw, e.g. 'E-plane,H-plane' (default: all, up to 4)")
            p.add_argument("--min-peak", type=float, metavar="DBI", help="Lowest peak gain that passes")
        if name == "sim-plot":
            p.add_argument("--series", help="Curves to draw, e.g. 'V(out),I(L1)' (default: all, up to 4)")
            p.add_argument("--unit", default="", help="Unit of the curves, e.g. V, A, dB")
            p.add_argument("--logx", action="store_true", help="Logarithmic x axis (AC analysis)")
        p.add_argument("--variant", help="Variant letter, if any")
        p.add_argument("--out", type=Path, help="Output folder (default: the folder of the result file)")
        p.add_argument("--logo", type=Path, help="Company logo for the title box")
        p.add_argument("--info", action="append", default=[], metavar="FIELD=VALUE", help="Title box field, repeatable")
        p.add_argument("--force", action="store_true", help="Overwrite existing files")
        p.add_argument("--stage", choices=("pre-layout", "post-layout", "measured"),
                       help="What the data is: simulated before routing, with the routed copper, or measured (HS-04)")

    p = sub.add_parser("check-current", parents=[common],
                       help="Are the power traces and vias of a KiCad board wide enough for their current (LAY-15)")
    p.add_argument("board", type=Path, help="KiCad board file (.kicad_pcb); it is only read")
    p.add_argument("--net", action="append", default=[], metavar="NAME=AMPS", help="Current of a net, repeatable; * allowed, e.g. '+5V*=2.5'")
    p.add_argument("--currents", type=Path, help='JSON file: {"rise": 10, "nets": {"+5V": 2.5}}')
    p.add_argument("--rise", type=float, help="Allowed temperature rise in °C (default 10)")
    p.add_argument("--stackup", type=Path, help="Stack-up record for the copper thickness (default: stackup.json beside the board)")

    p = sub.add_parser("gerber-preview", parents=[common], help="Draw the Gerber and drill files of a folder, top and bottom, and name what is missing (VER-04)")
    p.add_argument("folder", type=Path, help="Folder with the Gerber and drill files; they are only read")
    p.add_argument("--variant", help="Variant letter for the file prefix")
    p.add_argument("--out", type=Path, help="Output folder (default: Review/<rev>/)")
    p.add_argument("--force", action="store_true", help="Overwrite existing files")

    p = sub.add_parser("power-budget", parents=[common], help="Power tree: rail loads, regulator margin, heat and junction temperature (SCH-03, VER-07)")
    p.add_argument("record", type=Path, nargs="?", help="Power tree record (default: Hardware/power-tree.json)")
    p.add_argument("--report", type=Path, help="Write the power tree table to this Markdown file")

    for name, text in (("derating", "Part stress against the derating limits from Hardware/derating.json (VER-07)"),
                       ("tolerance", "Worst-case corners of dividers, filters and thresholds from Hardware/tolerance.json (VER-07)")):
        p = sub.add_parser(name, parents=[common], help=text)
        p.add_argument("record", type=Path, nargs="?", help=f"Record (default: Hardware/{name}.json)")
        p.add_argument("--report", type=Path, help="Write the table to this Markdown file")

    p = sub.add_parser("analysis-report", parents=[common],
                       help="One HTML page with every simulation picture and calculation table and its PASS / FAIL (VER-08)")
    p.add_argument("--out", type=Path, help="Output folder (default: Review/<rev>/)")
    p.add_argument("--info", action="append", default=[], metavar="FIELD=VALUE", help="Header field, e.g. Designed=...")
    p.add_argument("--variant")

    p = sub.add_parser("bring-up", parents=[common], help="Write the first power-up plan with expected values from the power tree (VER-09)")
    p.add_argument("record", type=Path, nargs="?", help="Power tree record (default: Hardware/power-tree.json)")
    p.add_argument("--board", type=Path, help="KiCad board: names the test point or pin of every rail; it is only read")
    p.add_argument("--out", type=Path, help="Output folder (default: Review/<rev>/)")
    p.add_argument("--force", action="store_true", help="Overwrite an existing plan")

    p = sub.add_parser("diff", parents=[common], help="What changed between two netlists, two BOM CSVs or two KiCad boards (REV-08, LAY-33)")
    p.add_argument("old", type=Path)
    p.add_argument("new", type=Path)
    p.add_argument("--report", type=Path, help="Write the change table to this Markdown file")

    p = sub.add_parser("check-place", parents=[common],
                       help="Decoupling capacitor distance, test point coverage and missing 3D models of a KiCad board (LAY-25, LAY-06, LAY-34)")
    p.add_argument("board", type=Path, help="KiCad board file (.kicad_pcb); it is only read")
    p.add_argument("--max", type=float, help="Longest way from a supply pin to its capacitor in mm (default 5)")
    p.add_argument("--need", action="append", default=[], help="Net that is a supply or needs a test point too (repeatable, * allowed)")
    p.add_argument("--edge", type=float, help="Smallest distance from a pad to the board edge in mm (PCB-24: 3 without rails, 1 with rails or a panel)")

    p = sub.add_parser("check-netlist", parents=[common],
                       help="Does the KiCad board connect the same pins as the schematic netlist (LAY-29)")
    p.add_argument("netlist", type=Path, help="Netlist from the schematic: KiCad .net, Protel or CSV (as for pinmap)")
    p.add_argument("board", type=Path, help="KiCad board file (.kicad_pcb); it is only read")

    p = sub.add_parser("cost", parents=[common], help="Parts cost per board and per build from the BOM (DFM-17)")
    p.add_argument("bom", type=Path, help="BOM CSV with Qty and Unit Price; optional column Price Breaks, e.g. 10:0.08;100:0.05")
    p.add_argument("--qty", default="1,10,100", help="Build quantities (default 1,10,100)")
    p.add_argument("--currency", default="", help="Currency text for the output, e.g. USD")
    p.add_argument("--report", type=Path, help="Write the table to this Markdown file")

    p = sub.add_parser("impedance", parents=[common],
                       help="Width and gap of the controlled lines from the manufacturer's stack-up (DIF-03, DIF-04, RF-03)")
    p.add_argument("record", type=Path, nargs="?", default=Path("Hardware/stackup.json"), help="Stack-up record (default: Hardware/stackup.json)")
    p.add_argument("--from-board", type=Path, help="Start the record from the stack-up in a KiCad board file")
    p.add_argument("--force", action="store_true", help="Overwrite an existing record")

    p = sub.add_parser("check-length", parents=[common],
                       help="Measure length matching, widths and gaps of the controlled lines on a KiCad board (LAY-28, DIF-11)")
    p.add_argument("board", type=Path, help="KiCad board file (.kicad_pcb); it is only read")
    p.add_argument("--stackup", type=Path, help="Stack-up record (default: stackup.json beside the board)")
    p.add_argument("--report", type=Path, help="Write the line table (DIF-11) to this Markdown file")

    p = sub.add_parser("check-route", parents=[common],
                       help="Wandering traces, staircases and ragged pours on a KiCad board (LAY-23, GND-08)")
    p.add_argument("board", type=Path, help="KiCad board file (.kicad_pcb); it is only read")
    p.add_argument("--ratio", type=float, default=1.5, help="Routed length / direct length that is still fine (default 1.5)")
    p.add_argument("--skip", action="append", default=[], metavar="NET", help="Net left out, repeatable; * allowed (length-matched nets)")

    p = sub.add_parser("check-sch", parents=[common], help="Readability check of KiCad schematic sheets (SCH-10, SCH-11, SCH-18)")
    p.add_argument("sheet", type=Path, help="Root .kicad_sch (sheets below it are checked too)")
    p.add_argument("--only", action="store_true", help="Check this sheet only")
    p.add_argument("--ignore", default="", help="Parts whose empty box is fine (MCU, FPGA), e.g. U1,U4")
    p.add_argument("--stackup", type=Path, help="Stack-up record: controlled lines must be marked (default: stackup.json beside the sheet)")
    p.add_argument("--list-into", type=Path, help="Write the controlled line list as a text into this sheet (the Contents sheet)")

    p = sub.add_parser("make-symbol", parents=[common], help="Draw KiCad symbols that show the inner function of the IC (SCH-18)")
    p.add_argument("source", type=Path, nargs="+",
                   help="JSON, see Hardware-Library/sheet-templates/symbols.example.json")
    p.add_argument("--out", type=Path, required=True, help="Library to write, e.g. Hardware/functional.kicad_sym")
    p.add_argument("--force", action="store_true", help="Overwrite an existing library")

    p = sub.add_parser("block-diagram", parents=[common],
                       help="Draw the block diagram in the fixed style: SVG, PNG and KiCad sheet (INT-26)")
    p.add_argument("source", type=Path, help="JSON, see Hardware-Library/sheet-templates/block-diagram.example.json")
    p.add_argument("--kicad", type=Path, metavar="SHEET", help="Also write it as this .kicad_sch sheet")
    p.add_argument("--variant", help="Variant letter for the file prefix")
    p.add_argument("--out", type=Path, help="Output folder (default: Review/<rev>/)")
    p.add_argument("--logo", type=Path, help="User's logo for the title box (PNG/JPG)")
    p.add_argument("--info", action="append", default=[], metavar="FIELD=VALUE",
                   help='Title box field, repeatable: "Designed=Dogu", "Checked=…", "Date=2026-11-30"')
    p.add_argument("--force", action="store_true", help="Overwrite existing files")

    p = sub.add_parser("control-diagram", parents=[common],
                       help="Draw control loops, a flow chart and an RF signal chain in the block diagram style (INT-26)")
    p.add_argument("source", type=Path, help="JSON, see Hardware-Library/sheet-templates/control-diagram.example.json")
    p.add_argument("--kicad", type=Path, metavar="FOLDER", help="Also write control-loops, control-flow and rf-chain .kicad_sch there")
    p.add_argument("--variant", help="Variant letter for the file prefix")
    p.add_argument("--out", type=Path, help="Output folder (default: Review/<rev>/)")
    p.add_argument("--logo", type=Path, help="User's logo for the title box (PNG/JPG)")
    p.add_argument("--info", action="append", default=[], metavar="FIELD=VALUE",
                   help='Title box field, repeatable: "Designed=Dogu", "Checked=…", "Date=2026-11-30"')
    p.add_argument("--force", action="store_true", help="Overwrite existing files")

    p = sub.add_parser("sch-pdf", parents=[common],
                       help="One schematic PDF in sheet order, cover first (SCH-08, SCH-15)")
    p.add_argument("source", type=Path, help="KiCad root .kicad_sch, or a schematic PDF from any EDA tool")
    p.add_argument("--order", help="For a PDF: its pages in the wanted order, e.g. 2,3,1,4,5")
    p.add_argument("--variant", help="Variant letter for the file prefix")
    p.add_argument("--out", type=Path, help="Output folder (default: Review/<rev>/)")
    p.add_argument("--force", action="store_true", help="Overwrite an existing file")

    p = sub.add_parser("name", parents=[common], help="Print the output file prefix")
    p.add_argument("--variant", help="Variant letter, e.g. A -> <code>-AV-<rev>")

    for name in ("block", "unblock"):
        p = sub.add_parser(name, parents=[common])
        p.add_argument("issue_id")
    return parser


def export_bom(args, state, manufacturing):
    """Check the source BOM, then write the grouped release BOM files (section 09)."""
    bom_export = _import("bom_export")
    errors, warnings = bom_problems(args.bom)
    if _print_problems("SOURCE BOM", errors, warnings):
        return 1
    info = _header_info(args, state)
    out = args.out or release_dir(manufacturing, state["design_revision"])
    try:
        written, notes = bom_export.export(args.bom, out, output_name(state, args.variant), info, _read_csv,
                                           _designators, args.logo, not args.no_pdf, args.force)
    except (FileExistsError, ValueError) as exc:
        raise InputError(str(exc)) from exc
    for note in notes:
        print(f"NOTE: {note}")
    for path in written:
        print(f"WROTE: {path}")
    bom_csv = next(p for p in written if p.name.endswith("_BOM.csv"))
    errors, warnings = bom_problems(bom_csv)
    return _print_problems("EXPORTED BOM", errors, warnings) or 0


def _import(name):
    try:  # python scripts/projectctl.py (scripts/ on sys.path) or import scripts.projectctl
        return __import__(name)
    except ImportError:
        return getattr(__import__(f"scripts.{name}"), name)


def _header_info(args, state):
    """XLSX header fields from the state, then --info FIELD=VALUE."""
    info = {"Project": state.get("project_name"), "Code": state.get("project_code"),
            "Revision": state.get("design_revision"), "Variant": args.variant or "—", "Date": _today()}
    for item in args.info:
        key, sep, value = item.partition("=")
        if not sep or not key.strip():
            raise InputError(f"--info needs FIELD=VALUE, got {item!r}.")
        value = value.strip()
        info[key.strip()] = int(value) if key.strip() == "Build qty" and value.isdigit() else value
    return info


def _bom_lookup(bom_path):
    """Designator -> {dnp, description, package} from a BOM CSV."""
    _, rows = _read_csv(bom_path)
    lookup = {}
    for _, row in rows:
        entry = {"dnp": (row.get("DNP") or "").lower() in DNP_TRUE,
                 "description": row.get("Description") or row.get("Comment") or "",
                 "package": row.get("Package") or row.get("Footprint") or ""}
        for ref in _designators(row.get("Designator")):
            lookup[ref] = entry
    return lookup


def export_pnp(args, state, manufacturing):
    """Normalize a PnP export of any EDA tool into the release PnP files (section 09)."""
    bom_export, release_export = _import("bom_export"), _import("release_export")
    lookup = None
    if args.bom:
        errors, warnings = bom_problems(args.bom)
        if _print_problems("BOM", errors, warnings):
            return 1
        lookup = _bom_lookup(args.bom)
    out = args.out or release_dir(manufacturing, state["design_revision"])
    template = bom_export.TEMPLATES / "pnp.xlsx"
    try:
        written, notes = release_export.export_pnp(
            args.pnp, out, output_name(state, args.variant), _header_info(args, state), bom_export.natural_key,
            lookup, args.layer, args.logo, not args.no_pdf, args.force,
            fill_xlsx=lambda path, info, rows, logo: bom_export._fill_xlsx(template, path, info, rows, logo, "pnp"),
            to_pdf=bom_export.to_pdf)
    except (FileExistsError, ValueError, OSError) as exc:
        raise InputError(str(exc)) from exc
    for note in notes:
        print(f"NOTE: {note}")
    for path in written:
        print(f"WROTE: {path}")
    pnp_csv = written[0]
    if args.bom:
        errors, warnings = bom_problems(args.bom, pnp_csv)
    else:
        warnings = ["no --bom given: DNP parts and the BOM/PnP match were not checked."]
        _, rows = _read_csv(pnp_csv)
        errors = [f"{pnp_csv.name}:{line}: Layer must be Top or Bottom (use --layer)."
                  for line, row in rows if row.get("Layer") not in ("Top", "Bottom")]
    return _print_problems("EXPORTED PnP", errors, warnings) or 0


def collect_outputs(args, state, manufacturing):
    """Copy exports of any EDA tool into the standard release names (optionally kicad-cli first)."""
    release_export = _import("release_export")
    sources = {k: v for k, v in (("gerber", args.gerber), ("step", args.step), ("sch", args.sch),
                                 ("assy", args.assy), ("fab", args.fab)) if v}
    for role, path in zip(("render-iso", "render-top", "render-bottom"), args.render or []):
        sources[role] = path
    notes = []
    if args.kicad_pcb or args.kicad_sch:
        work = release_export.make_work_dir()
        try:
            found, notes = release_export.kicad_export(args.kicad_pcb, args.kicad_sch, work)
        except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
            raise InputError(str(exc)) from exc
        for role, path in found.items():
            sources.setdefault(role, path)  # files given by hand win
    if not sources:
        raise InputError("Nothing to collect: give --gerber/--step/--sch/--assy/--fab/--render "
                         "or --kicad-pcb/--kicad-sch.")
    rev = state["design_revision"]
    out = args.out or release_dir(manufacturing, rev)
    review = default_repo_root(args.state) / "Review" / rev
    try:
        written, more = release_export.collect(sources, out, review, output_name(state, args.variant), args.force)
    except (FileExistsError, ValueError, OSError) as exc:
        raise InputError(str(exc)) from exc
    for note in notes + more:
        print(f"NOTE: {note}")
    for path in written:
        print(f"WROTE: {path}")
    print("Next: look at every file (REL-05), then run check-bom and manifest.")
    return 0


def autoroute_cmd(args):
    """Run Freerouting on a DSN; the EDA tool imports the SES and the checks follow (LAY-14)."""
    autoroute = _import("autoroute")
    try:
        ses, notes = autoroute.run(args.dsn, args.ses, args.jar, args.passes, args.timeout, args.force)
    except ValueError as exc:
        raise InputError(str(exc)) from exc
    for note in notes:
        print(f"NOTE: {note}")
    print(f"WROTE: {ses}")
    print("Next: import the .ses in the EDA tool, run track cleanup and DRC, repour polygons, check LAY-15/17/23, "
          "then the routing review (REV-22).")
    return 0


def pinmap_cmd(args, state):
    """Firmware pin table and C header from the netlist (SCH-17)."""
    pinmap = _import("pinmap")
    out = args.out or default_repo_root(args.state) / "Review" / state["design_revision"]
    try:
        paths, notes = ([], []) if args.connectors and not args.ref else \
            pinmap.export(args.netlist, args.ref, out, output_name(state, args.variant), args.force)
        if args.connectors:
            text, count = pinmap.connectors(pinmap.read_netlist(args.netlist))
            target = out / f"{output_name(state, args.variant)}_Connectors.md"
            if target.exists() and not args.force:
                raise ValueError(f"Already there: {target.name}. Use --force to overwrite.")
            if not count:
                raise ValueError("No connector (J, P, X, CN) in this netlist.")
            out.mkdir(parents=True, exist_ok=True)
            target.write_text(f"# Connector pins\n\n{text}", encoding="utf-8")
            paths.append(target)
            notes.append(f"{count} connectors. Check the mating half and the cable against this table (DFM-13).")
    except (ValueError, OSError) as exc:
        raise InputError(str(exc)) from exc
    for note in notes:
        print(f"NOTE: {note}")
    for path in paths:
        print(f"WROTE: {path}")
    return 0


def check_silk(args):
    """Silkscreen text check with suggested positions (LAY-30)."""
    silkcheck = _import("silkcheck")
    order = tuple(s.strip().lower() for s in args.order.split(",") if s.strip())
    if not order or set(order) - set(silkcheck.SIDES):
        raise InputError(f"--order takes: {', '.join(silkcheck.SIDES)}.")
    try:
        problems, total, notes = silkcheck.check(args.board, order, args.inside)
    except (ValueError, OSError) as exc:
        raise InputError(str(exc)) from exc
    for note in notes:
        print(f"NOTE: {note}")
    for value, side, reasons, spot, kind in problems:
        if spot:
            fix = f"move {spot[0]}: x={spot[2]} y={spot[3]} rot={spot[1]}"
        else:
            fix = "no free place: needs more room" if kind == "ref" else "move by hand"
        print(f"{value!r} ({side}): {'; '.join(reasons)} -> {fix}")
    if problems:
        print(f"SILK: {len(problems)} of {total} texts are hard to read. Apply the moves, then run again, DRC and look at a render.")
        return 1
    print(f"SILK OK: {total} texts. Still run DRC and look at a render (LAY-30).")
    return 0


def sim_picture(args, state, cmd):
    """Write <prefix>_SIM-<name>.svg/.png beside a simulation or measurement result (VER-08, RF-09)."""
    simplot, blockdiagram = _import("simplot"), _import("blockdiagram")
    out = args.out or args.source.parent
    svg = out / f"{output_name(state, args.variant)}_SIM-{args.source.stem}.svg"
    existing = [p.name for p in (svg, svg.with_suffix(".png")) if p.exists()]
    if existing and not args.force:
        raise InputError(f"Already there: {', '.join(existing)}. Use --force to overwrite.")
    try:
        limits, title, view = simplot.parse_limits(args.limit), args.title or args.source.name, None
        title += f" · {args.stage}" if args.stage else ""
        if cmd == "sparam":
            drawing, rows = simplot.layout_sparam(*simplot.touchstone(args.source), limits, title)
        else:
            x_name, xs, curves = simplot.table(args.source)
            sphere = cmd == "pattern" and _import("field3d").is_sphere(x_name, curves)
            if (sphere or cmd == "field-map") and limits:
                raise ValueError("--limit does not apply to this table; use " + ("--max." if cmd == "field-map" else "--min-peak, or a cut table for limits over an angle range."))
            if getattr(args, "series", None) and not sphere:
                wanted = [s.strip() for s in args.series.split(",") if s.strip()]
                missing = [s for s in wanted if s.lower() not in {k.lower() for k in curves}]
                if missing:
                    raise ValueError(f"Not in the data: {', '.join(missing)}. There is: {', '.join(curves)}.")
                curves = {k: v for k, v in curves.items() if k.lower() in {s.lower() for s in wanted}}
            if cmd == "field-map":
                drawing, rows, view = _import("field3d").layout_field(x_name, xs, curves, title, args.unit, args.max)
            elif sphere:
                drawing, rows, view = _import("field3d").layout_balloon(x_name, xs, curves, title, args.min_peak)
            elif cmd == "pattern":
                drawing, rows = simplot.layout_pattern(x_name, xs, curves, limits, title, args.min_peak)
            else:
                drawing, rows = simplot.layout_curves(x_name, xs, curves, limits, title, args.logx, args.unit)
        info = {k: str(v) for k, v in _header_info(args, state).items() if v}
        out.mkdir(parents=True, exist_ok=True)
        picture = blockdiagram.to_svg(simplot.PAGE, drawing, info, args.logo)
        cut = picture.rfind("</svg>")
        svg.write_text(picture[:cut] + _import("analysisreport").embed(rows, view, args.stage) + picture[cut:], encoding="utf-8")
        note = blockdiagram.to_png(simplot.PAGE, drawing, info, svg.with_suffix(".png"), args.logo)
    except (ValueError, OSError) as exc:
        raise InputError(str(exc)) from exc
    print(f"WROTE: {svg}")
    print(f"NOTE: {note}" if note else f"WROTE: {svg.with_suffix('.png')}")
    for text, worst, passed in rows:
        print(f"  {'PASS' if passed else 'FAIL'}: {text} (worst {worst})")
    failed = sum(1 for row in rows if not row[2])
    if failed:
        print(f"SIM: {failed} of {len(rows)} limits fail. Change the circuit, simulate again; never widen a limit to pass (VER-08).")
        return 1
    print("Next: run analysis-report and show that one page to the user; record block, model source, limits and result in REVIEW_LOG.md."
          if rows else "NOTE: no --limit given, nothing was judged. Set the pass limits before the run (VER-08).")
    return 0


def check_current(args):
    """Trace width and via count against the current of each power net (LAY-15)."""
    boardcheck, impedance = _import("boardcheck"), _import("impedance")
    record_path = args.stackup or args.board.parent / "stackup.json"
    try:
        currents, rise = boardcheck.parse_currents(args.net, args.currents)
        record = impedance.load(record_path) if args.stackup or record_path.is_file() else None
        rows, problems, notes = boardcheck.check_current(args.board, currents, args.rise or rise, record)
    except (ValueError, OSError) as exc:
        raise InputError(str(exc)) from exc
    for note in notes:
        print(f"NOTE: {note}")
    for net, amps, layer, width, can, need in rows:
        print(f"  {net} · {layer}: {width:g} mm carries about {can:.2f} A, {amps:g} A needed (min {need:.2f} mm)")
    for where, what, fix in problems:
        print(f"{where}: {what} -> {fix}")
    if problems:
        print(f"CURRENT: {len(problems)} problems. Fix them, then run again and DRC.")
        return 1
    print(f"CURRENT OK: {len(rows)} net and layer pairs (IPC-2221 formula). Pours are a grid estimate; connectors are not calculated."
          if rows else "CURRENT: nothing to check.")
    return 0


def gerber_preview(args, state):
    """Write <prefix>_GERBER-top/-bottom .svg and .png from the real manufacturing files (VER-04)."""
    gerberview = _import("gerberview")
    out = args.out or default_repo_root(args.state) / "Review" / state["design_revision"]
    try:
        if not args.folder.is_dir():
            raise ValueError(f"{args.folder} is not a folder.")
        layers, files, problems, notes = gerberview.load(args.folder)
        if not any(layers.values()):
            raise ValueError(f"No Gerber or drill file with content in {args.folder}.")
        targets = [out / f"{output_name(state, args.variant)}_GERBER-{side}.svg" for side in ("top", "bottom")]
        existing = [p.name for svg in targets for p in (svg, svg.with_suffix(".png")) if p.exists()]
        if existing and not args.force:
            raise InputError(f"Already there: {', '.join(existing)}. Use --force to overwrite.")
        out.mkdir(parents=True, exist_ok=True)
        for svg, side in zip(targets, ("top", "bottom")):
            svg.write_text(gerberview.to_svg(layers, side), encoding="utf-8")
            note = gerberview.to_png(layers, side, svg.with_suffix(".png"))
            print(f"WROTE: {svg}" + ("" if note else f" and {svg.with_suffix('.png').name}"))
        if note:
            notes.append(note)
    except (ValueError, OSError) as exc:
        raise InputError(str(exc)) from exc
    for note in notes:
        print(f"NOTE: {note}")
    for where, what, fix in problems:
        print(f"{where}: {what} -> {fix}")
    if problems:
        print(f"GERBER: {len(problems)} problems. Fix the export, then run again.")
        return 1
    print("GERBER OK: every needed layer is there and inside the outline. Look at both pictures, then at the manufacturer's viewer (VER-04).")
    return 0


def power_budget(args):
    """Power tree with margin and heat (SCH-03, VER-07)."""
    powerbudget = _import("powerbudget")
    path = args.record or default_repo_root(args.state) / "Hardware" / "power-tree.json"
    try:
        data = powerbudget.load(path)
        errors = powerbudget.validate(data)
        if errors:
            return _print_problems("POWER TREE", errors)
        rows, problems = powerbudget.budget(data)
        text = powerbudget.table(rows)
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(text, encoding="utf-8")
    except (ValueError, OSError, KeyError, TypeError) as exc:
        raise InputError(str(exc)) from exc
    print(text, end="")
    for where, what, fix in problems:
        print(f"{where}: {what} -> {fix}")
    if args.report:
        print(f"WROTE: {args.report}")
    if problems:
        print(f"POWER: {len(problems)} problems. Fix the design or the record, then run again.")
        return 1
    print("POWER OK: every rail has margin. The currents are as good as the datasheet values in the record; measure them at bring-up (VER-09).")
    return 0


def calc_cmd(args, cmd):
    """Derating or tolerance table from its record (VER-07)."""
    designcalc = _import("designcalc")
    path = args.record or default_repo_root(args.state) / "Hardware" / f"{cmd}.json"
    try:
        data = designcalc.load(path, f"{cmd}.example.json")
        rows, problems = getattr(designcalc, cmd)(data)
        text = getattr(designcalc, f"{cmd}_table")(rows)
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(text, encoding="utf-8")
    except (ValueError, OSError, KeyError, TypeError) as exc:
        raise InputError(str(exc)) from exc
    print(text, end="")
    for where, what, fix in problems:
        print(f"{where}: {what} -> {fix}")
    if args.report:
        print(f"WROTE: {args.report}")
    label = cmd.upper()
    if problems:
        print(f"{label}: {len(problems)} problems. Fix the design or the record, then run again.")
        return 1
    print(f"{label} OK: {len(rows)} rows inside their limits. The result is as good as the values in the record.")
    return 0


def bring_up(args, state):
    """Bring-up plan from the power tree (VER-09)."""
    powerbudget = _import("powerbudget")
    path = args.record or default_repo_root(args.state) / "Hardware" / "power-tree.json"
    prefix = output_name(state)
    out = (args.out or default_repo_root(args.state) / "Review" / state["design_revision"]) / f"{prefix}_BringUp.md"
    if out.exists() and not args.force:
        raise InputError(f"{out} exists; use --force to overwrite it (measured values in it would be lost).")
    try:
        data = powerbudget.load(path)
        errors = powerbudget.validate(data)
        if errors:
            return _print_problems("POWER TREE", errors)
        rows, problems = powerbudget.budget(data)
        probes = _import("boardcheck").probe_points(args.board) if args.board else None
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(powerbudget.bring_up(data, rows, probes, prefix), encoding="utf-8")
    except (ValueError, OSError, KeyError, TypeError) as exc:
        raise InputError(str(exc)) from exc
    print(f"WROTE: {out} ({len(rows)} rails" + (", measuring points from the board" if probes else "") + ").")
    if problems:
        print(f"NOTE: the power tree has {len(problems)} open problems; run power-budget first.")
    return 0


def analysis_report(args, state):
    """Every analysis result of the project on one page (VER-08)."""
    report = _import("analysisreport")
    root = default_repo_root(args.state)
    out = (args.out or root / "Review" / state["design_revision"]) / f"{output_name(state, args.variant)}_ANALYSIS.html"
    try:
        sections = report.collect(root, state["design_revision"])
        if not sections:
            raise InputError("Nothing to show yet: no *_SIM-* picture under Simulation/ or Review/<rev>/ and no "
                             "power-tree.json, derating.json or tolerance.json under Hardware/.")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(report.page(sections, {k: v for k, v in _header_info(args, state).items() if v}), encoding="utf-8")
    except (ValueError, OSError) as exc:
        raise InputError(str(exc)) from exc
    for title, kind, verdict, _, source in sections:
        print(f"  {report.WORDS[verdict]}: {title} ({source})")
    print(f"WROTE: {out}")
    failed = sum(1 for s in sections if s[2] == "FAIL")
    print(f"ANALYSIS: {failed} of {len(sections)} results fail. Show the page to the user as it is." if failed else
          f"ANALYSIS: {len(sections)} results on one page. Show it to the user.")
    return 1 if failed else 0


def diff_cmd(args):
    """Changes between two revisions of a netlist, BOM or board (REV-08, LAY-33)."""
    revdiff = _import("revdiff")
    try:
        kind, rows = revdiff.diff(args.old, args.new)
        text = revdiff.table(kind, args.old, args.new, rows)
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(text, encoding="utf-8")
    except (ValueError, OSError) as exc:
        raise InputError(str(exc)) from exc
    for change, item, detail in rows[:60]:
        print(f"{change}: {item}" + (f" ({detail})" if detail else ""))
    if len(rows) > 60:
        print(f"... and {len(rows) - 60} more" + ("." if args.report else "; use --report for the whole table."))
    if args.report:
        print(f"WROTE: {args.report}")
    print(f"DIFF ({kind}): {len(rows)} changes." if rows else f"DIFF ({kind}): no change.")
    return 0


def check_place(args):
    """Decoupling distance and test point coverage (LAY-25, LAY-06)."""
    boardcheck = _import("boardcheck")
    try:
        rows, problems, notes = boardcheck.check_place(args.board, args.max, args.need, args.edge)
    except (ValueError, OSError) as exc:
        raise InputError(str(exc)) from exc
    for note in notes:
        print(f"NOTE: {note}")
    for where, what, fix in problems[:boardcheck.MAX_SHOWN]:
        print(f"{where}: {what} -> {fix}")
    if len(problems) > boardcheck.MAX_SHOWN:
        print(f"... and {len(problems) - boardcheck.MAX_SHOWN} more.")
    if problems:
        print(f"PLACE: {len(problems)} problems, {len(rows)} supply pins measured. Fix them, then run again.")
        return 1
    far = max(rows, key=lambda r: r[3], default=None)
    print(f"PLACE OK: {len(rows)} supply pins have a capacitor close by" + (f" (farthest {far[0]} to {far[2]}: {far[3]:.1f} mm)" if far else "")
          + ". Which capacitor serves which pin is still looked at by eye (LAY-25).")
    return 0


def check_netlist(args):
    """Schematic netlist against the pads of the board (LAY-29)."""
    boardcheck = _import("boardcheck")
    try:
        problems, (parts, pins, nets) = boardcheck.check_netlist(args.netlist, args.board)
        ring = boardcheck.check_ring(args.board)
    except (ValueError, OSError) as exc:
        raise InputError(str(exc)) from exc
    for where, what, fix in problems[:boardcheck.MAX_SHOWN]:
        print(f"{where}: {what} -> {fix}")
    if len(problems) > boardcheck.MAX_SHOWN:
        print(f"... and {len(problems) - boardcheck.MAX_SHOWN} more.")
    for where, what, fix in ring:
        print(f"{where}: {what} -> {fix}")
    drops, vias = boardcheck.teardrops(args.board)
    if vias:
        print(f"Teardrops: {drops} found." if drops else "NOTE: no teardrops on the board. LAY-22 wants them where a thin trace "
              "meets a via or drilled pad (not on RF / impedance lines); add them last and rerun DRC.")
    if problems:
        print(f"NETLIST: {len(problems)} differences between schematic and board. Fix them, then run again.")
        return 1
    if ring:
        print(f"NETLIST OK ({parts} parts, {pins} pins, {nets} nets match), but the ring is open or not stitched.")
        return 1
    print(f"NETLIST OK: {parts} parts, {pins} pins, {nets} nets match. Unrouted connections are DRC's job (LAY-29).")
    return 0


def _price(text):
    found = re.search(r"\d+(?:[.,]\d+)?", (text or "").replace(" ", ""))
    return float(found[0].replace(",", ".")) if found else None


def cost_cmd(args):
    """Parts cost per board for each build quantity; price breaks are used when the BOM has them."""
    try:
        builds = sorted({int(q) for q in args.qty.split(",") if q.strip()})
    except ValueError:
        raise InputError("--qty takes whole numbers, e.g. 1,10,100.") from None
    if not builds or builds[0] < 1:
        raise InputError("--qty takes whole numbers above 0, e.g. 1,10,100.")
    header, rows = _read_csv(args.bom)
    if "Qty" not in header or not ({"Unit Price", "Unit price"} & set(header)):
        raise InputError(f"{args.bom.name}: needs the columns Qty and Unit Price.")
    lines, unpriced = [], []
    for _, row in rows:
        if (row.get("DNP") or "").lower() in DNP_TRUE or not (row.get("Qty") or "").isdecimal():
            continue
        unit = _price(row.get("Unit Price") or row.get("Unit price"))
        breaks = sorted((int(q), _price(p)) for q, _, p in (b.partition(":") for b in (row.get("Price Breaks") or "").split(";"))
                        if q.strip().isdecimal() and _price(p) is not None)
        name = row.get("MPN") or row.get("Designator") or "?"
        if unit is None and not breaks:
            unpriced.append(name)
            continue
        lines.append((name, int(row["Qty"]), unit, breaks))
    cur = f" {args.currency}" if args.currency else ""
    out = ["| Boards | Parts per board | Parts total |", "| ---: | ---: | ---: |"]
    first = {}
    for build in builds:
        per_board = 0.0
        for name, qty, unit, breaks in lines:
            price = next((p for q, p in reversed(breaks) if q <= qty * build), unit if unit is not None else breaks[0][1])
            per_board += qty * price
            first.setdefault(name, qty * price)
        out.append(f"| {build} | {per_board:.2f}{cur} | {per_board * build:.2f}{cur} |")
        print(f"  {build} boards: {per_board:.2f}{cur} per board, {per_board * build:.2f}{cur} in total")
    top = sorted(first.items(), key=lambda item: -item[1])[:5]
    if top:
        print("  Most expensive per board: " + ", ".join(f"{name} {value:.2f}" for name, value in top))
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text("\n".join(out) + "\n\nParts only: no PCB, assembly, shipping or tax.\n", encoding="utf-8")
        print(f"WROTE: {args.report}")
    if unpriced:
        print(f"COST: {len(unpriced)} fitted lines have no price, so the sums are too low: {', '.join(unpriced[:8])}"
              + (" …" if len(unpriced) > 8 else ""))
        return 1
    print(f"COST: {len(lines)} lines, parts only: no PCB, assembly, shipping or tax. Prices are as old as the BOM's Checked date.")
    return 0


def impedance_cmd(args):
    """Stack-up record -> structure, width, gap and delay of each controlled line."""
    impedance = _import("impedance")
    try:
        if args.from_board:
            if args.record.exists() and not args.force:
                raise InputError(f"Already there: {args.record}. Use --force to overwrite.")
            tree = _import("pinmap")._sexpr(args.from_board.read_text(encoding="utf-8-sig"))
            layers = impedance.from_board(tree[0] if tree else [])
            if not layers:
                raise ValueError(f"{args.from_board.name} has no stack-up (Board Setup > Physical Stackup). "
                                 f"Copy {impedance.EXAMPLE.name} from Hardware-Library/drc-rules/ instead.")
            args.record.parent.mkdir(parents=True, exist_ok=True)
            args.record.write_text(json.dumps({"manufacturer": "", "stackup": "", "source": "", "checked": "",
                                               "layers": layers, "lines": []}, indent=2) + "\n", encoding="utf-8")
            print(f"WROTE: {args.record}")
            print("Next: fill manufacturer, stackup, source and checked, compare every thickness and Er with the "
                  "manufacturer's data, add the lines, then run impedance again (DIF-03).")
            return 0
        data = impedance.load(args.record)
        problems = impedance.validate(data)
        if problems:
            return _print_problems("STACK-UP", problems)
        rows = impedance.plan(data)
    except (ValueError, OSError) as exc:
        raise InputError(str(exc)) from exc
    print(f"Stack-up: {data['manufacturer']} · {data['stackup']} · checked {data['checked']}")
    bad = 0
    for name, layer, structure, width, gap, z, target, tol, delay, confirmed, note in rows:
        shape = "no geometry" if not width else f"width {width:.3f} mm" + (f", gap {gap:.3f} mm" if gap else "")
        value = "" if not z else f" -> {z:.1f} ohm" + (f" (target {target:g} ±{tol:g} %)" if target else "") + f", {delay:.2f} ps/mm"
        print(f"  {name} · {layer} · {structure}: {shape}{value} · "
              f"{'confirmed by the manufacturer' if confirmed else 'formula only'}" + (f" · {note}" if note else ""))
        bad += bool(note)
    if not rows:
        print('  No lines yet: add them under "lines" (name, type, z, nets).')
    open_rows = sum(1 for row in rows if not row[9])
    if bad:
        print(f"IMPEDANCE: {bad} lines do not reach their target. Change the layer, the gap or the stack-up.")
        return 1
    if open_rows:
        print(f"IMPEDANCE: {open_rows} lines are formula values (about 6 % off, solder mask not counted). Confirm each with the "
              'manufacturer\'s calculator, write the result under "use" with "from", then route (DIF-06).')
    else:
        print("IMPEDANCE OK: every line carries the manufacturer's geometry. Set it in the net classes (DIF-04).")
    return 0


def check_route(args):
    """Routed length against the direct distance, bends, and the drawn shape of the pours (LAY-23, GND-08)."""
    routecheck = _import("routecheck")
    try:
        rows, problems, notes = routecheck.check(args.board, args.ratio, args.skip)
    except (ValueError, OSError) as exc:
        raise InputError(str(exc)) from exc
    for note in notes:
        print(f"NOTE: {note}")
    for where, what, fix in problems[:routecheck.SHOWN]:
        print(f"{where}: {what} -> {fix}")
    if len(problems) > routecheck.SHOWN:
        print(f"... and {len(problems) - routecheck.SHOWN} more.")
    if problems:
        print(f"ROUTE: {len(problems)} places to fix in {len(rows)} routed nets. Fix them, or record the reason for each one kept; "
              "then run again and DRC.")
        return 1
    print(f"ROUTE OK: {len(rows)} routed nets are direct and the pours are simple shapes. Look at each layer as well (GND-08).")
    return 0


def check_length(args):
    """Measured lengths, widths and gaps of the controlled lines (LAY-28, DIF-05, DIF-11)."""
    lengthcheck, impedance = _import("lengthcheck"), _import("impedance")
    record_path = args.stackup or args.board.parent / "stackup.json"
    try:
        record = None
        if args.stackup or record_path.is_file():
            record = impedance.load(record_path)
            problems = impedance.validate(record)
            if problems:
                return _print_problems("STACK-UP", problems)
        rows, problems, notes = lengthcheck.check(args.board, record)
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(lengthcheck.table(rows), encoding="utf-8")
    except (ValueError, OSError) as exc:
        raise InputError(str(exc)) from exc
    for note in notes:
        print(f"NOTE: {note}")
    for row in rows:
        skew = "" if row["skew"] is None else f", difference {row['skew']:.3f} mm" + \
            (f" (limit {row['limit']:g})" if row["limit"] is not None else " (no limit given)")
        delay = "" if row["delay"] is None else f", {row['delay']:.0f} ps"
        print(f"  {row['name']} [{row['line']}]: {row['length']:.2f} mm{delay}{skew}, {row['vias']} vias · {row['shape']}")
    for where, what, fix in problems:
        print(f"{where}: {what} -> {fix}")
    if args.report:
        print(f"WROTE: {args.report}")
    if problems:
        print(f"LENGTH: {len(problems)} problems in {len(rows)} lines. Fix them, then run again and DRC.")
        return 1
    if not rows:
        print("LENGTH: no pair and no line of the record found on this board.")
        return 0
    print(f"LENGTH OK: {len(rows)} lines. Reference plane, stubs and return vias are not checked here (DIF-10, LAY-17).")
    return 0


def check_sch(args):
    """Schematic readability (SCH-10, SCH-11, SCH-18)."""
    schcheck = _import("schcheck")
    ignore = {s.strip() for s in args.ignore.split(",")}
    record = args.stackup or args.sheet.parent / "stackup.json"
    try:
        sheets = schcheck.check(args.sheet, args.only)
        if args.stackup or record.is_file():
            impedance = _import("impedance")
            data = impedance.load(record)
            errors = impedance.validate(data)
            if errors:
                raise ValueError(f"{record.name}: {errors[0]}")
            rows, marks, notes = schcheck.controlled(args.sheet, data, args.only)
            sheets.append((f"controlled lines ({record.name})", marks, notes))
            if rows:  # the list for the Contents sheet (SCH-06)
                print("Controlled lines:")
                for name, mark, nets, files in rows:
                    print(f"  {name} | {mark or 'see record'} | {', '.join(nets) or '-'} | {', '.join(files) or '-'}")
            if rows and args.list_into:
                low = schcheck.write_list(args.list_into, rows)
                print(f"WROTE: line list into {args.list_into.name}" + (" (it runs off an A4 sheet: move it)" if low > 190 else ""))
        elif args.list_into:
            raise ValueError("--list-into needs a stack-up record (--stackup).")
    except (ValueError, OSError, KeyError, TypeError) as exc:
        raise InputError(str(exc)) from exc
    total = 0
    for name, problems, notes in sheets:
        problems = [p for p in problems if not (p[1] == "empty box" and p[0] in ignore)]
        total += len(problems)
        if problems or notes:
            print(f"{name}:")
        for note in notes:
            print(f"  NOTE: {note}")
        for where, what, fix in problems:
            print(f"  {where}: {what} -> {fix}")
    if total:
        print(f"SCH: {total} places to fix. Fix them, then run again and ERC, and look at the sheet.")
        return 1
    print(f"SCH OK: {len(sheets)} sheets. Still run ERC and look at each sheet (SCH-12).")
    return 0


def make_symbol(args):
    """Write a KiCad library with functional symbols (SCH-18)."""
    if args.out.suffix != ".kicad_sym":
        raise InputError("--out needs a .kicad_sym file name.")
    if args.out.exists() and not args.force:
        raise InputError(f"Already there: {args.out.name}. Use --force to overwrite.")
    try:
        text, names = _import("symbolbox").library(args.source)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    except (ValueError, OSError, KeyError, TypeError) as exc:
        raise InputError(str(exc)) from exc
    print(f"WROTE: {args.out} ({', '.join(names)})")
    print("Next: check every pin number, name and type against the datasheet, look at the symbol (kicad-cli sym export svg).")
    return 0


def control_diagram(args, state):
    """Write <prefix>_CONTROL (loops), _FLOW (flow chart) and _RF (RF chain) .svg/.png and, if asked, KiCad sheets."""
    blockdiagram, controldiagram = _import("blockdiagram"), _import("controldiagram")
    out = args.out or default_repo_root(args.state) / "Review" / state["design_revision"]
    try:
        data = controldiagram.load(args.source)
        jobs = [(key, name, sheet, make) for key, name, sheet, make in (
            ("loops", "CONTROL", "control-loops.kicad_sch", controldiagram.layout_loops),
            ("flow", "FLOW", "control-flow.kicad_sch", controldiagram.layout_flow),
            ("rf", "RF", "rf-chain.kicad_sch", controldiagram.layout_rf)) if data.get(key)]
        files = [(out / f"{output_name(state, args.variant)}_{name}.svg", args.kicad / sheet if args.kicad else None, make)
                 for _, name, sheet, make in jobs]
        existing = [p.name for svg, sheet, _ in files for p in (svg, svg.with_suffix(".png"), sheet) if p and p.exists()]
        if existing and not args.force:
            raise InputError(f"Already there: {', '.join(existing)}. Use --force to overwrite.")
        info = {k: str(v) for k, v in _header_info(args, state).items() if v}
        out.mkdir(parents=True, exist_ok=True)
        for svg, sheet, make in files:
            page, drawing = make(data)
            svg.write_text(blockdiagram.to_svg(page, drawing, info, args.logo), encoding="utf-8")
            note = blockdiagram.to_png(page, drawing, info, svg.with_suffix(".png"), args.logo)
            if sheet:
                sheet.parent.mkdir(parents=True, exist_ok=True)
                sheet.write_text(blockdiagram.to_kicad(page, drawing, info, f"hfa-{sheet.stem}"), encoding="utf-8")
            for path in (svg, None if note else svg.with_suffix(".png"), sheet):
                if path:
                    print(f"WROTE: {path} ({page})" if path == svg else f"WROTE: {path}")
            if note:
                print(f"NOTE: {note}")
    except (ValueError, OSError) as exc:
        raise InputError(str(exc)) from exc
    print("Next: look at the pictures and place the sheets after the block diagram sheet (SCH-15).")
    return 0


def block_diagram(args, state):
    """Write <prefix>_BLOCK.svg/.png and, if asked, the KiCad block diagram sheet."""
    blockdiagram = _import("blockdiagram")
    out = args.out or default_repo_root(args.state) / "Review" / state["design_revision"]
    svg = out / f"{output_name(state, args.variant)}_BLOCK.svg"
    png = svg.with_suffix(".png")
    if args.kicad and args.kicad.suffix != ".kicad_sch":
        raise InputError("--kicad needs a .kicad_sch file name.")
    existing = [p.name for p in (svg, png, args.kicad) if p and p.exists()]
    if existing and not args.force:
        raise InputError(f"Already there: {', '.join(existing)}. Use --force to overwrite.")
    try:
        page, drawing = blockdiagram.layout(blockdiagram.load(args.source))
        info = {k: str(v) for k, v in _header_info(args, state).items() if v}
        out.mkdir(parents=True, exist_ok=True)
        svg.write_text(blockdiagram.to_svg(page, drawing, info, args.logo), encoding="utf-8")
        note = blockdiagram.to_png(page, drawing, info, png, args.logo)
        if args.kicad:
            args.kicad.parent.mkdir(parents=True, exist_ok=True)
            args.kicad.write_text(blockdiagram.to_kicad(page, drawing, info), encoding="utf-8")
    except (ValueError, OSError) as exc:
        raise InputError(str(exc)) from exc
    for path in (svg, None if note else png, args.kicad):
        if path:
            print(f"WROTE: {path}")
    if note:
        print(f"NOTE: {note}")
    print(f"Next: look at it ({page}), show it to the user and ask if the architecture is right (INT-26).")
    return 0


def sch_pdf(args, state):
    """Write Review/<rev>/<prefix>_SCH-draft.pdf with the sheets in SCH-15 order."""
    schpdf, release_export = _import("schpdf"), _import("release_export")
    out = args.out or default_repo_root(args.state) / "Review" / state["design_revision"]
    target = out / f"{output_name(state, args.variant)}_SCH-draft.pdf"
    if target.exists() and not args.force:
        raise InputError(f"Already there: {target.name}. Use --force to overwrite.")
    try:
        if args.source.suffix.lower() == ".pdf":
            if not args.order:
                raise ValueError("Give the page order for a PDF, e.g. --order 2,3,1,4,5.")
            data = schpdf.reorder(args.source.read_bytes(), [int(n) for n in args.order.split(",")])
            out.mkdir(parents=True, exist_ok=True)
            target.write_bytes(schpdf.tag_pdf(data))
        else:
            cli = release_export.find_kicad_cli()
            if not cli:
                raise ValueError("kicad-cli not found; export the PDF in the EDA tool and give it with --order.")
            schpdf.kicad_order(args.source)  # clear error before anything is written
            out.mkdir(parents=True, exist_ok=True)
            count = schpdf.kicad_pdf(cli, release_export._run, args.source, target)
            print(f"NOTE: {count} sheets in page number order.")
            try:  # the PDF is what the user reads: say so when text is on parts or there is too much of it
                found = sum(len(problems) for _, problems, _ in _import("schcheck").check(args.source))
            except (ValueError, OSError, IndexError, KeyError, TypeError):
                found = 0
            if found:
                print(f"WARNING: check-sch finds {found} places that are hard to read (text on parts, long notes, bent "
                      f"wires). Run check-sch, fix them and make the PDF again before showing it (SCH-11).")
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        raise InputError(str(exc)) from exc
    print(f"WROTE: {target}")
    print("Next: look at every page, then show it to the user (SCH-08).")
    return 0


BOARD_COMMANDS = ("check-length", "check-current", "check-netlist", "check-place", "check-silk", "check-route")


def _board_file(args):
    """A board of another EDA tool is converted to a KiCad copy in a temp folder; the original is only read."""
    board = args.board
    if board.suffix.lower() == ".kicad_pcb" or not board.is_file():
        return
    cli = _import("release_export").find_kicad_cli()
    if not cli:
        raise InputError(f"{board.name} is not a KiCad board. With KiCad 10 installed it is converted for the check "
                         "(Altium, Eagle, PADS, CADSTAR, P-CAD); EasyEDA: export as Altium first.")
    target = Path(tempfile.mkdtemp()) / f"{board.stem}.kicad_pcb"
    done = subprocess.run([cli, "pcb", "import", "-o", str(target), str(board)], capture_output=True, text=True, check=False)
    if not target.is_file():
        raise InputError(f"kicad-cli could not convert {board.name} (needs KiCad 10): {(done.stderr or done.stdout).strip()[:200]}")
    if hasattr(args, "stackup") and not args.stackup and (board.parent / "stackup.json").is_file():
        args.stackup = board.parent / "stackup.json"
    args.board = target
    print(f"NOTE: {board.name} converted with kicad-cli for this check; zone fills, stack-up and net classes may differ from the original.")


def _print_problems(label, errors, warnings=()):
    for warning in warnings:
        print(f"WARNING: {warning}")
    if errors:
        print(f"{label} BLOCKED:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    return 0


def audit(state, root, manufacturing, changed):
    """Print every record and evidence file with OK / MISSING / OUTDATED; exit 1 when something is missing."""
    design, prefix = state["design_revision"], None
    try:
        prefix = output_name(state, None)
    except StateError:
        pass
    rows = []

    def add(what, problem, hint=""):
        rows.append(("OK" if not problem else "OUTDATED" if "changed" in problem or "revision does" in problem else "MISSING", what, problem or hint))
    for gate, key in GATES.items():
        rev = {"G0": state["requirements_revision"], "G0.5": state["pcb_requirements_revision"]}.get(gate, design)
        add(f"{gate} approval", record_problem(state[key], gate, "APPROVED", rev, "design" if gate == "G1" else None, changed),
            state[key].get("evidence") or "")
    for kind, scope in (("schematic", "schematic"), ("pcb", "design"), ("manufacturing", "design")):
        add(f"{kind} review", record_problem(state["reviews"][kind], kind, "PASS", design, scope, changed), state["reviews"][kind].get("evidence") or "")
    for kind, scope in (("schematic", "schematic"), ("pcb", "design")):
        for problem in second_review_errors(state, kind, design, scope, changed):
            add(f"second {kind} review", problem)
    if state.get("stops") is None:
        rows.append(("NOTE", "user stops", "not tracked in this project; record one with `stop` to turn them on"))
    else:
        for name in STOPS:
            record = state["stops"].get(name) or {}
            add(f"stop {name}", f"not recorded for {design}: {STOPS[name][0]}" if stop_errors(state, (name,)) else None,
                f"{record.get('status', '')}: {record.get('evidence') or ''}")
    review = root / "Review" / (design or "_")
    placed = (state.get("stops") or {}).get("placement", {}).get("status") == "OK"
    files = [(root / "Project-README.md", True), (root / "REVIEW_LOG.md", state["reviews"]["schematic"]["status"] != "PENDING")]
    if prefix:
        files += [(review / f"{prefix}_PLACE-{name}.png", placed) for name in ("top", "bottom", "3D-iso")]
    for path, needed in files:
        if needed:
            add(f"file {path.relative_to(root).as_posix()}", None if path.is_file() else "not found")
    if state["blocking_issues"]:
        rows.append(("MISSING", "blocking issues", ", ".join(state["blocking_issues"])))
    for status, what, detail in rows:
        print(f"{status:9}{what}" + (f": {detail}" if detail else ""))
    bad = sum(1 for r in rows if r[0] in ("MISSING", "OUTDATED"))
    print(f"AUDIT: {bad} of {len(rows)} items missing or outdated." if bad else f"AUDIT OK: {len(rows)} items.")
    return 1 if bad else 0


def main(argv=None):
    args = build_parser().parse_args(argv)
    project_root = default_repo_root(args.state)
    repo_root = args.repo_root or project_root
    manufacturing = args.manufacturing_dir or (project_root / "Manufacturing")
    try:
        state = load_state(args.state)
        cmd = args.command
        changed = change_detector(repo_root)
        if cmd in BOARD_COMMANDS:
            _board_file(args)

        if cmd == "validate":
            print("VALID: workflow state schema.")
            return 0
        if cmd == "status":
            print("Project:", state["project_name"] or "not started")
            print("Project code:", state.get("project_code") or "not set")
            print("Requirements revision:", state["requirements_revision"] or "not set")
            print("PCB requirements revision:", state["pcb_requirements_revision"] or "not set")
            print("Design revision:", state["design_revision"] or "not set")
            print("Deliverables:", " ".join(state.get("deliverables") or []) or "not set")
            print("Review depth:", state.get("review_depth") or f"not set ({DEFAULT_REVIEW_DEPTH})")
            print("Layout gate:", "BLOCKED" if gate_errors(state, layout=True, changed=changed) else "READY")
            print("Export gate:", "BLOCKED" if gate_errors(state, changed=changed) else "READY")
            print("Release gate:", "BLOCKED" if gate_errors(state, release=True, changed=changed) else "READY")
            print("Blocking issues:", ", ".join(state["blocking_issues"]) or "none")
            if state.get("stops") is not None:
                print("User stops:", ", ".join(f"{n} {(state['stops'].get(n) or {}).get('status', 'PENDING')}" for n in STOPS))
            return 0

        if cmd == "next":
            try:
                folder = release_dir(manufacturing, state["design_revision"])
            except StateError:
                folder = manufacturing / "_"
            step = next_step(state, folder, changed)
            if step is None:
                print("NEXT: nothing missing; run check-release to confirm.")
            else:
                who, what, command = step
                print(f"NEXT ({who}): {what}\n  {command}")
            return 0

        if cmd == "check-bom":
            if args.bom:
                errors, warnings = bom_problems(args.bom, args.pnp)
            else:
                errors, warnings = release_bom_problems(
                    release_dir(manufacturing, state["design_revision"]), require=True)
            if _print_problems("BOM", errors, warnings):
                return 1
            print("BOM OK.")
            return 0

        if cmd == "stop":
            record_stop(state, args.name, args.status, args.evidence, args.by)
            save_state(args.state, state)
            print(f"UPDATED: stop {args.name} {args.status} recorded in {args.state.name}.")
            return 0
        if cmd == "audit":
            return audit(state, project_root, manufacturing, changed)
        needs = {("review", "schematic"): ("block-diagram",), ("approve", "G0.5"): ("block-diagram", "schematic"),
                 ("review", "pcb"): ("block-diagram", "schematic", "placement"), ("approve", "G1"): tuple(STOPS)}
        key = (cmd, getattr(args, "kind", None) or getattr(args, "gate", None))
        if key in needs and getattr(args, "status", "PASS") == "PASS":
            missing = stop_errors(state, needs[key])
            if missing:
                raise StateError("Not recorded yet, the user comes first:\n- " + "\n- ".join(missing))

        if cmd in ("set", "deliverables", "approve", "revoke", "review", "block", "unblock"):
            commit = git_head(repo_root)
            hashes = design_hashes(repo_root) if cmd in ("approve", "review") else None
            design_record = (cmd == "review" and args.status == "PASS") or (cmd == "approve" and args.gate == "G1")
            if design_record and design_dirty(repo_root):
                raise StateError(f"Uncommitted changes under {DESIGN_DIR}/; commit the reviewed design first "
                                 "(ask the user before committing).")
            if cmd == "set":
                set_field(state, args.field, args.value)
            elif cmd == "deliverables":
                set_deliverables(state, args.names)
            elif cmd == "approve":
                approve(state, args.gate, args.revision, args.evidence, args.by, commit, hashes)
            elif cmd == "revoke":
                revoke(state, args.gate)
            elif cmd == "review":
                digest = None
                if args.kind == "manufacturing" and args.status == "PASS":
                    folder = release_dir(manufacturing, state["design_revision"])
                    if manifest_errors(folder):
                        raise StateError("Write a valid manifest before the manufacturing PASS "
                                         "(projectctl.py manifest), then review those files.")
                    digest = manifest_hash(folder)
                record_review(state, args.kind, args.status, args.revision, args.evidence, args.by, commit, digest,
                              args.second, hashes)
            elif cmd == "block":
                block(state, args.issue_id)
            else:
                unblock(state, args.issue_id)
            save_state(args.state, state)
            print(f"UPDATED: {cmd} recorded in {args.state.name}.")
            return 0

        if cmd == "name":
            print(output_name(state, args.variant))
            return 0

        if cmd == "export-bom":
            return export_bom(args, state, manufacturing)
        if cmd == "export-pnp":
            return export_pnp(args, state, manufacturing)
        if cmd == "collect-outputs":
            return collect_outputs(args, state, manufacturing)
        if cmd == "autoroute":
            return autoroute_cmd(args)
        if cmd == "control-diagram":
            return control_diagram(args, state)
        if cmd == "block-diagram":
            return block_diagram(args, state)
        if cmd == "sch-pdf":
            return sch_pdf(args, state)
        if cmd == "check-silk":
            return check_silk(args)
        if cmd == "check-sch":
            return check_sch(args)
        if cmd in ("sparam", "sim-plot", "pattern", "field-map"):
            return sim_picture(args, state, cmd)
        if cmd == "check-current":
            return check_current(args)
        if cmd == "gerber-preview":
            return gerber_preview(args, state)
        if cmd in ("derating", "tolerance"):
            return calc_cmd(args, cmd)
        if cmd == "bring-up":
            return bring_up(args, state)
        if cmd == "analysis-report":
            return analysis_report(args, state)
        if cmd == "diff":
            return diff_cmd(args)
        if cmd == "power-budget":
            return power_budget(args)
        if cmd == "check-place":
            return check_place(args)
        if cmd == "check-netlist":
            return check_netlist(args)
        if cmd == "cost":
            return cost_cmd(args)
        if cmd == "impedance":
            return impedance_cmd(args)
        if cmd == "check-length":
            return check_length(args)
        if cmd == "check-route":
            return check_route(args)
        if cmd == "make-symbol":
            return make_symbol(args)
        if cmd == "pinmap":
            return pinmap_cmd(args, state)

        if cmd == "manifest":
            folder = release_dir(manufacturing, state["design_revision"])
            count = write_manifest(folder)
            print(f"MANIFEST: {count} files hashed in {folder / MANIFEST_NAME}.")
            return 0

        layout = cmd == "check-layout"
        release = cmd == "check-release"
        errors = gate_errors(state, layout=layout, release=release, changed=changed)
        warnings = []
        if release and nonempty_text(state["design_revision"]):
            folder = release_dir(manufacturing, state["design_revision"])
            bom_errors, warnings = release_bom_problems(folder)
            errors += (naming_errors(folder, state) + deliverable_errors(folder, state) + bom_errors
                       + manifest_errors(folder) + manufacturing_review_errors(folder, state))
        label = "LAYOUT" if layout else ("RELEASE" if release else "EXPORT")
        if _print_problems(label, errors, warnings):
            return 1
        print(f"{label} READY: recorded approvals and review revisions are consistent.")
        return 0
    except InputError as exc:
        print(f"INPUT ERROR: {exc}", file=sys.stderr)
        return 2
    except StateError as exc:
        print(f"INVALID STATE: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"FILE ERROR: {exc} (close the file in other programs, check permissions, then retry)",
              file=sys.stderr)
        return 2


if __name__ == "__main__":
    for _stream in (sys.stdout, sys.stderr):
        try:  # same UTF-8 output on Windows, macOS and Linux, also when piped
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    raise SystemExit(main())
