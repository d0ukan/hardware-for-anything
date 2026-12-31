<p align="center"><img src="docs/assets/banner.svg" alt="Hardware for Anything" width="100%"></p>

# Hardware for Anything · AI-Agnostic Hardware Design Template

**English** · [Türkçe](README.tr.md)

**A reproducible, model- and platform-independent hardware (PCB) design project; the cost/performance balance follows each project's goal.**

<p align="center"><img src="docs/assets/demo.gif" alt="From your description to a block diagram, readable schematics, one ordered PDF and your approval at each gate" width="820"></p>

[![tests](https://github.com/d0ukan/hardware-for-anything/actions/workflows/tests.yml/badge.svg)](https://github.com/d0ukan/hardware-for-anything/actions/workflows/tests.yml) · License: [MIT](LICENSE) · Version: v2.08 ([changelog](CHANGELOG.md))

[![Template](https://img.shields.io/badge/GitHub-template-2ea44f?logo=github)](https://github.com/d0ukan/hardware-for-anything/generate) ![EDA](https://img.shields.io/badge/EDA-KiCad%20%C2%B7%20Altium%20%C2%B7%20EasyEDA-2b7bbf) ![AI](https://img.shields.io/badge/AI-any%20assistant-6b5bd6) ![Python](https://img.shields.io/badge/python-3.10%2B-3776ab?logo=python&logoColor=white) ![OS](https://img.shields.io/badge/OS-Windows%20%C2%B7%20macOS%20%C2%B7%20Linux-555)

One manager agent and two specialist roles take a board from schematic to PCB, with independent review, a shared hardware library and controlled manufacturing outputs. All rule and role files are in English; AI assistants answer in your language.

| Role | Portable role file | Job |
| :--- | :--- | :--- |
| Hardware Manager | `agents/Manager.md` | Requirements, decisions, tasks and approvals |
| Hardware Designer | `agents/Designer.md` | Schematic, footprints, 3D models, PCB and fixes |
| Hardware Reviewer | `agents/Reviewer.md` | Independent design and manufacturing-output checks |

<p align="center"><img src="docs/assets/pipeline.svg" alt="Intake, schematic, PCB, outputs and release with approval gates G0, G0.5 and G1" width="100%"></p>

## At a glance

| | | | |
| :---: | :--- | :---: | :--- |
| 🤖 | **Any AI, any EDA, any OS:** Claude, Codex, Gemini …; KiCad, Altium, EasyEDA; Windows, macOS, Linux | 🚦 | **You approve each gate:** requirements G0, PCB inputs G0.5, export G1 |
| 🔍 | **Independent review:** Light, Medium or High (two Reviewers) | 📐 | **Readable schematics:** wires, power symbols, standard sheets |
| 🔌 | **MCP setup offered:** for this project or all projects, only after your yes | 🌍 | **Local sourcing:** your country, user-supplied modules, drop-in alternates |
| 📡 | **Diff pairs and RF:** visible in the schematic, routed as pairs | 📦 | **Release checks:** BOM/PnP, manifest hash, change binding with or without git |

### How the team works

```mermaid
flowchart LR
    U(["👤 You"]) <-->|"questions · approvals"| M["🧭 Manager"]
    M -->|"task"| D["🛠️ Designer"]
    D -->|"schematic · PCB · outputs"| R["🔍 Reviewer"]
    R -->|"PASS / REWORK"| M
    M -.->|"High depth"| R2["🔍 Reviewer 2"]
    M --- S[("workflow-state.json")]
    classDef you fill:#efe9ff,stroke:#6b5bd6,color:#1f2328
    classDef mgr fill:#fff4d6,stroke:#d9a441,color:#1f2328
    classDef des fill:#e7f5ee,stroke:#2f9e6b,color:#1f2328
    classDef rev fill:#e6f0fa,stroke:#2b7bbf,color:#1f2328
    class U you
    class M mgr
    class D des
    class R,R2 rev
```

## Start in any AI chat with the repo link

The shortest path: give any AI assistant the repo link and write:

> Inspect this repo (start with AGENTS.md and llms.txt). I want to design a board using it.

The AI then ([AGENTS.md](AGENTS.md), section "AI started from a repo link"):
- Does not read every rule up front; it uses the index and the per-stage reading set, which saves tokens and credits.
- Asks you to create your own copy with GitHub's **Use this template**.
- Without file access (web chat) it keeps decisions in the chat, gives you content to paste into files and commands to run, and never reports a check that did not run. Paste the output of `projectctl.py next` and it continues from there.
- Asks the first questions in short steps, in the order under "First questions" below.
- Requires a qualified human engineer's sign-off for mains/high voltage, multi-cell lithium, patient-connected medical or aerospace DAL A/B work (AI-09).

In a tool with file and EDA access (Claude Code, Codex, Gemini CLI, …) open your copy and follow the quick start below.

## Quick start

1. Copy this repo with **Use this template** on GitHub (or unzip it). The repo owner enables the button under **Settings → General → Template repository**.
2. Open the project folder in your AI development tool. Check file and EDA access, permissions and agent support.
3. Tell the AI:

   > Apply AGENTS.md and agents/Manager.md. Check the current state in Project-README.md and project/workflow-state.json. If this is a new project, ask the Project Intake questions; otherwise continue where we left off. Do not start a design stage before I approve it.

4. The Manager records decisions in `Project-README.md` and approvals/reviews in `project/workflow-state.json`. Requirements are approved before G0; PCB inputs at G0.5 before layout.
5. Work is handed to the Designer or Reviewer only when needed. Next step and its command: `python scripts/projectctl.py next`.

## First questions

```mermaid
flowchart TB
    subgraph r1[" "]
        direction LR
        a["💬 Answer style<br/>quick · balanced · detailed"] --> b["💡 Project idea"] --> c["🏷️ Name · code · rev"] --> d["🖥️ EDA + MCP"]
    end
    subgraph r2[" "]
        direction LR
        e["🎯 Purpose · size"] --> f["⭐ Profile · goal"] --> g["🔧 Technical · sourcing"] --> h["🔍 Review depth"] --> G0{{"✅ G0"}}
    end
    r1 --> r2
    classDef gate fill:#fff4d6,stroke:#d9a441,color:#1f2328
    class G0 gate
    style r1 fill:none,stroke:none
    style r2 fill:none,stroke:none
```

## Project identity and output names

<p align="center"><img src="docs/assets/outputs.svg" alt="Manufacturing package per revision: Gerber, BOM, supplier BOM, PnP, schematic, assembly drawing, fab note, 3D, all with the same title block" width="100%"></p>

After the answer style and the project idea (INT-55), the Manager asks for the project name, project code, revision and any variant (INT-49). You choose the code format. Every output is named from it:

| Case | Prefix | Example files |
| :--- | :--- | :--- |
| Revision | `DR00627-R01` | `DR00627-R01_BOM.csv`, `_PnP.csv`, `_SCH.pdf`, `_ASSY.pdf`, `_Gerber.zip` |
| Variant A | `DR00627-AV-R01` | `DR00627-AV-R01_BOM.csv`, `DR00627-AV-R01_PnP.csv` |

<details><summary><b>All details (46 items)</b></summary>

- Copper, outline or stack-up changes → new **revision**; only fitted parts change → **variant** (REL-01).
- On a revision bump the user is asked "what changed, and why?" and the answer goes to `REVISION-HISTORY.md` (REL-02).
- The AI asks "What would you like to build? Or shall I suggest some ideas?" If you want ideas, it offers 3–5 ideas based on your earlier projects and interests (INT-55). It never starts a project you did not pick.
- Early questions include the **size limit** (max L × W × H incl. connectors, or "as small as possible" / "no limit", INT-19) and the **layer count**: your target, or the AI picks the lowest suitable count (2, 4, 6 …) and says why (INT-20).
- **Check the design yourself (optional):** after the schematic review the AI asks "The schematic is done. Do you want to check it?" On yes it shows the schematic as PDF and images and asks you to open it in your EDA tool; on no it continues. The same for the PCB with 3D images before G1 (SCH-08, LAY-32).
- **The AI cannot skip you:** four stops between the gates (block diagram, schematic check, placement, PCB check) are recorded with your own words; the tool refuses the next review or gate without the record. A short "stop and ask" list sits at the top of `AGENTS.md`, your preferences are kept in one table and read at every stage, and `projectctl.py audit` lists everything missing or outdated (AI-02).
- **Placement first, routing after your OK:** the AI does not place and route in one go. It asks your placement preference, places the parts only, a separate agent takes a quick look at it for routability (crossing connections, escape room, parts in the way of critical paths; REV-22), then it shows top, bottom, side and angled 3D images with a short summary and its own suggestions (e.g. "move J2 to the left edge for a shorter power path"). The placement is not finished while a part has no 3D model. Routing starts only after you say the placement is OK (LAY-35).
- **Faster routing with fewer tokens (hybrid):** with your placement OK the AI also asks how to route. Default when an autorouter is available: the AI routes the critical nets (power, switching, crystal, RF, diff pairs) by hand and locks them, Freerouting (free, local) or your EDA tool's own router does the rest, then cleanup, DRC and the routing review check everything. Problems are shown as images and the AI asks whether it fixes them or you do; only the bad part is re-routed. Cloud routers only if you ask (LAY-14, REV-22).
- **Tool versions checked at project start:** EDA tool, MCP server and Freerouting are compared with their latest release; updates only with your OK (INT-54).
- **Show, then ask:** at every important step (main parts, schematic, stack-up, placement, critical routing, polygons, outputs) the AI shows images or files with a short summary and its suggestions and continues after your OK. You choose how closely to follow: every important step, only the main checks (default), or only the gates (AI-02).
- **Schematics a human can read** (SCH-09…12): real wires inside blocks, power symbols for supplies, few net labels, no overlapping text, left-to-right flow. The AI checks a PNG of its own drawing, runs ERC and lists the nets; the Reviewer returns REWORK if it is hard to read (REV-15). Many-pin parts get long straight wires and free space, so nets do not tangle (SCH-10).
- Every component gets at least one drop-in alternate where possible (DFM-14).
- **Parts on one side or both** is asked before layout (PCB-22); default one side (cheaper).
- **Component density** is asked too (PCB-23): High (compact) · Medium (balanced, default) · Low (spacious). A size limit or enclosure sets it automatically, and you are told.
- **Mounting is asked** (PCB-26): screws, standoffs, enclosure slot, DIN rail, board-to-board or none; screw size, plated or not, holes placed by the AI, by you or by the enclosure; stacking for multi-PCB, bend and stiffeners for flex. Give your STEP / DWG / DXF files and the board follows them (outline, holes, cut-outs, height), checked in 3D.
- **Tidy test points** (LAY-06): grouped by function, in a row or grid with equal spacing, each labelled with its net name, a GND point in every group.
- **Clean traces, silk and polygons:** a trace keeps one width from pad to pad, also across vias, enforced by DRC (LAY-15, KiCad rule example in `Hardware-Library/drc-rules/`); designators all on one chosen side, same style and same rotation, all shown if you chose visible; all silk text reads the same way; LEDs and buttons labelled with their real function, optionally in inverse contrast (PCB-19/20); dead copper removed or stitched as you choose, no unexplained voids (PCB-27, GND-08). Reviewers check each of these.
- **Edge distance and via tenting are asked** (PCB-24, PCB-25): default 3 mm parts-to-edge; vias tented by default, power vias may be larger and untented.
- **Clean silkscreen and full 3D:** no text on pads, under parts or next to the wrong part (DRC, the `check-silk` command and a render), and every part gets a 3D model. Models come from the libraries, the manufacturer or model sites (SnapMagic, Ultra Librarian, LCSC …) and are checked against the datasheet. Missing models are reported to you with a choice: you share the STEP, the AI draws it in your CAD tool, or (with your OK) in FreeCAD via an MCP (LAY-30, LAY-34).
- **Test points are asked early** (INT-58): none, probe pads (default 1.5 × 1.5 mm SMD, 1.0 mm on small boards) or a pogo-pin fixture (≥ 1.0 mm pads, 2.54 mm spacing, one side, tooling holes); plus which nets.
- **One ordered schematic PDF** (SCH-08, SCH-15): when the schematic is done you always get a single PDF: cover (your logo, project data, angled 3D render), contents, block diagram, TOP LEVEL, the circuit sheets, revision history last. Same templates in every project, so all projects share one look.
- **Your identity on every output:** logo/icon/symbol/signature, your name, project code, revision, variant and date on the schematic, PCB, BOM, PnP and every PDF (REL-05); ready Excel templates in `Manufacturing/templates/` (`bom.xlsx`, `bom-supplier.xlsx`, `pnp.xlsx`) with a bordered header block; the AI copies and fills them, never rebuilds them. Without XLSX support (e.g. web chat) you get the CSV to paste into the template. Excel is the main file, CSV is added next to it.
- **Outputs for the factory:** BOM as CSV + Excel + PDF (Excel and PDF with your title block, logo and signature; Excel also with price, stock and totals); PnP as CSV + `.txt` + Excel + PDF; a short supplier BOM to share as Excel + CSV (only designator, manufacturer, MPN, qty and alternates if any); every BOM in one clean layout: one row per part with grouped designators, a standard description (`CAP_CER_100nF_50V_X7R_10%_0402`), Manufacturer#1 / #2 columns, header with your logo, icon or signature top left (section 09); a JLCPCB-format BOM only with LCSC/Asia sourcing, never for Aerospace (section 09).
- **Aerospace BOM for FMECA:** authorized distributor, CoC/lot, qualification (MIL/QML/AEC-Q, VID/SMD), FIT, MTBF with source; IC errata checked (AVI-11, AVI-12).
- **Full clearance table** (section 01): trace, copper, via, annular ring, PTH/NPTH, hole-to-hole, hole-to-copper, pad, mask, silkscreen and edge, a little above the JLCPCB/PCBWay limits so there is no extra cost.
- **Your name and logo on the documents:** the AI asks your name or nickname for Designer / Checked by and puts it, with your logo/icon, signature or document number, in the title block of the schematic and every PDF/drawing; it never writes "AI" (INT-49, SCH-14, REL-05).
- **Publish only your project:** before your project's first commit the AI adds `project/project.gitignore` so the template files stay out of your repository (AI-12).
- **Quick, balanced or detailed start** (INT-60): if you already described the board, the AI starts quick: one message with only what is missing (what it does, supply, size, EDA tool), then one table of its choices with the block diagram; your OK starts the design. Balanced adds what you will see on the board (connectors, LEDs, layers, mounting, silkscreen …); detailed asks everything that applies. Safety questions are never skipped.
- **Assembly and packages asked first** (INT-18, INT-59): hand soldering, stencil or PCBA; then, as multiple choice, the smallest passive size (01005 … 1206, THT) and the allowed IC packages (leaded, QFN, LGA, BGA, THT).
- **Block diagram you can read at a glance** (INT-26): power path, rails, main IC, communication, sensors, RF, electromechanical parts and connectors, always in the same layout and colors. A script draws it, so there are no loose or crossing arrows. You approve it before the schematic starts.
- **Simulation where it pays off** (VER-08): the AI offers to simulate risky blocks (power, filter, stability, RF) with LTspice/ngspice, and openEMS in RF / high-speed projects; it installs what is missing after your yes, or gives you the circuit for TINA-TI and similar tools ([MCP-SETUP.md](MCP-SETUP.md)).
- **Pin map for firmware** (SCH-17): a pin table and a C header (`_pins.h`) from the netlist, not from memory.
- **First test together** (VER-09): when the boards arrive the AI guides you step by step, what to measure and what to expect.
- **Learns from mistakes** (VER-14): faults and corrections go to `Hardware-Library/catalog/lessons.csv`; the next project checks it first.
- **A short summary before every approval** (MGR-18): done, decisions, risks, next; a block diagram and key parts list before the schematic, a board sketch before the PCB, cost and stock before the outputs.
- **Schematic changes are checked again:** every change after the review is re-checked by a separate agent: one for a small change, two for a critical block, three for a structural change. Calculations and simulations of the touched block are run again; the old result counts as outdated (REV-08, VER-08).
- **Routing review by depth:** one separate routing pass at Light; at Medium and High two independent agents go over the layout net by net (needless bends, detours, stubs, loops…); shared findings are fixed, disagreements are argued once and the Manager or you decide (REV-22).
- **Clean output documents:** one standard look with the same title block on every page and your logo, name, signature or document number if you give them; you choose the language (default English); every PDF and drawing layer is rendered and checked for overlapping text (REL-05).
- **Only parts you can buy:** no NRND / Last Time Buy / EOL / Obsolete parts without your OK; stock is checked, written into the BOM (`Lifecycle`, `Stock`, `Checked`) and re-checked before G1; `check-bom` warns on risky parts (DFM-17, REV-20).
- **Step by step, schematic then PCB:** the schematic ends with short PCB notes. If layout finds a schematic problem, the AI goes back to the schematic, fixes it, tells you what changed and why (and shows it for your OK if you chose the schematic check), gets it re-reviewed and continues the PCB (SCH-16, LAY-33).
- **Schematics you can follow by eye** (SCH-10, SCH-11, SCH-18): straight wires, net names on their wire, fixed colors and one font standard in every project (schematic, silkscreen, diagrams; table in `Hardware-Library/sheet-templates/README.md`), ICs drawn with their inner function.
- **Standard schematic sheets:** every sheet uses the same template (A4 landscape, KiCad `.kicad_wks` in `Hardware-Library/sheet-templates/`) with a full title block (name, code, revision, variant, sheet x/y, date, designer, reviewer) and a fixed sheet order: cover → contents → block diagram → TOP LEVEL → power → regulators → MCU → interfaces → connectors → revision history (SCH-14, SCH-15, REV-18).

```mermaid
flowchart LR
    s1["1 · Cover"] --> s2["2 · Contents"] --> s3["3 · Block<br/>diagram"] --> s4["4 · TOP<br/>LEVEL"] --> s5["5… · Power, MCU,<br/>interfaces, connectors"] --> s6["Last · Revision<br/>history"]
```

- **Impedance is written in the schematic:** every RF, clock, single-ended high-speed and differential line carries its value beside it ("50 Ω RF", "90 Ω diff") and is listed on the Contents sheet; `check-sch` compares them with the stack-up record. A calculated line counts as "calculated, not measured" until the manufacturer's impedance report or a measurement is there (SCH-06, DIF-04).
- **Differential pairs are clear and routed as pairs:** in the schematic they are drawn side by side with a note like "USB D+/D− · 90 Ω diff" and named so the EDA recognizes them; on the PCB they are routed with the diff pair router at constant spacing, and a pair table (impedance, length difference) goes to the Reviewer (SCH-13, DIF-09…11, REV-17).
- **Local sourcing for modules:** the AI asks your country and where the board is assembled. For a module or part the PCBA house does not stock, it asks where you can buy it (and checks local shops if it can), uses a stocked socket where possible, draws the footprint from the exact product you buy (clones often differ) and marks it USER-SUPPLIED / DNP in the PCBA BOM (INT-56, INT-57, DFM-16).
- **Review depth** is asked last before G0 (INT-53). Risky boards (Aerospace, RF, battery, above SELV) need at least Medium.

  | Depth | Reviewers | Checks |
  | :--- | :---: | :--- |
  | 🟢 **Light** | 1 | Critical checks only |
  | 🟡 **Medium** (default) | 1 | Full checklist |
  | 🔴 **High** | 2 independent | Full checklist twice; both must PASS |

- Non-critical questions (logo, silkscreen text, designators, signature) offer **"decide later"**; anything on the board is settled by G0.5 at the latest (INT-51).
- Silkscreen questions (PCB-17…21): logo/icon, board code (silk/copper, top/bottom), connector labels (pin number/net name), designators (visible/hidden, size, position), signature/easter egg. Silkscreen never overlaps on either side (LAY-30).
- Output set (section 09): Gerber, BOM, PnP, schematic PDF, Draftsman-style assembly drawing (`_ASSY.pdf`), fab notes. Empty templates live in `Manufacturing/templates/`, with bring-up and review checklists.

</details>

## Quality profiles

The Manager asks for the board's level at the start. The profile sets how strict the rules are; every default can be changed.

| Profile | For | What changes |
| :--- | :--- | :--- |
| 🧪 **Hobby** | Personal projects, prototypes, lowest cost | JLCPCB/PCBWay standard process, fewest layers, cheap and easy sourcing |
| 🏭 **Industrial** | Reliable long-term field use | −40…+85 °C parts, input protection, long-life multi-source parts |
| ✈️ **Aerospace** | Flight, military, high reliability | Section 08: IPC Class 3, derating, DO-160/MIL-STD requirements, traceability |

**A design goal is also chosen (INT-48):** cost first, balanced (price/performance) or performance first. Suggested defaults: Hobby → cost, Industrial → balanced, Aerospace/military → performance (unless a cost target is given). No goal ever cuts reliability or verification to save money.

**RF, battery and aerospace sections are optional.** If they don't apply, their rules and questions are skipped. With RF the band is asked: RF-A (< 1 GHz), RF-B (1–6 GHz), RF-C (> 6 GHz).

## Repository layout

| File / folder | Purpose |
| :--- | :--- |
| `README.md`, `README.tr.md` | English and Turkish overview |
| `AGENTS.md` | Shared instructions for every AI system, including the "repo link only" entry |
| `llms.txt` | Entry files for AI tools |
| `agents/` | Platform-independent role and hand-off instructions |
| `.codex/`, `CLAUDE.md`, `.claude/agents/`, `GEMINI.md` | Optional Codex, Claude Code and Gemini CLI adapters |
| `Hardware-Rules.md` | Rule index and per-stage reading set |
| `rules/` | Technical rules split by section (00 intake … 10 battery) |
| `Hardware-Roles.md` | Roles, workflow, review and token policy |
| `examples/` | Filled example project (`DR00001` USB-C LED board); CI checks it on every push |
| `Simulation/` | One folder per simulated or measured block: netlist, raw result, picture with limits |
| `Hardware-Library/` | Verified symbols, footprints, 3D models, circuit blocks the standard schematic sheet template (`sheet-templates/`) and DRC rule examples (`drc-rules/`) |
| `Hardware/` | Native EDA project (KiCad, Altium, …) |
| `Mechanical/` | Project-specific mechanical sources and optional full CAD assembly |
| `Review/` | Draft PDFs/images for the optional user check (SCH-08, LAY-32); git-ignored |
| `docs/` | README images |
| `Manufacturing/` | Outputs created after approval; `templates/` holds empty BOM, PnP, schematic-output, assembly-drawing, fab-notes templates and checklists |
| `Project-README.md` | Project facts, requirements and decisions; kept current by the Manager |
| `REVIEW_LOG.md` | Independent review findings (`F-001` …) |
| `REVISION-HISTORY.md` | Revision history: what changed, why, errata |
| `project/workflow-state.json` | Machine-checkable workflow state |
| `scripts/projectctl.py` | Model-free approval, commit binding, BOM/PnP, deliverables and release checks; `next` |
| `scripts/check_repo.py` | Template consistency: rule IDs, index ranges, links, versions, CSV |
| `tests/`, `.github/workflows/` | Automated tests and CI |
| `MCP-SETUP.md`, `examples/mcp/` | MCP setup per EDA tool and AI client, example config |
| `CHANGELOG.md`, `LICENSE`, `CONTRIBUTING.md` | Version history, MIT license, contribution rules |

## Workflow

```mermaid
flowchart TD
    I["Project Intake"] --> A{"User approval G0"}
    A -->|"Approved"| D["Designer: schematic"]
    D --> S["Reviewer: schematic check"]
    S -->|"REWORK"| D
    S -->|"PASS"| US["Check the schematic? yes: PDF/PNG + open in EDA"]
    US -->|"changes"| D
    US -->|"OK / no check"| B{"PCB Intake approval G0.5"}
    B -->|"Approved"| P["Designer: PCB"]
    P --> R["Reviewer: PCB check"]
    R -->|"REWORK"| P
    R -->|"PASS"| UP["Check the PCB? yes: PDF/3D images + open in EDA"]
    UP -->|"changes"| P
    UP -->|"OK / no check"| G{"User export approval G1"}
    G -->|"Approved"| E["Designer: outputs + check-bom + manifest"]
    E --> V["Reviewer: manufacturing check"]
    V -->|"REWORK: output error only"| E
    V -->|"REWORK: layout must change"| P
    P -.->|"schematic change during PCB (LAY-33)"| D
    R -.->|"REWORK: schematic error (rare)"| D
    V -.->|"REWORK: schematic error (rare)"| D
    V -->|"PASS"| H["Manager: record review + check-release + deliver"]
    classDef gate fill:#fff4d6,stroke:#d9a441,color:#1f2328
    classDef des fill:#e7f5ee,stroke:#2f9e6b,color:#1f2328
    classDef rev fill:#e6f0fa,stroke:#2b7bbf,color:#1f2328
    classDef user fill:#efe9ff,stroke:#6b5bd6,color:#1f2328
    classDef done fill:#fde8ec,stroke:#c0455a,color:#1f2328
    class A,B,G gate
    class D,P,E des
    class S,R,V rev
    class I,US,UP user
    class H done
```

Every Reviewer check ends in `PASS`, `REWORK` or `BLOCKED`. On `REWORK` the Designer fixes and the Reviewer re-checks the affected areas. If only an output is wrong, only outputs are regenerated; if the layout must change, work returns to PCB and G1 is approved again. If the PCB or manufacturing check finds a schematic error (rare, dashed arrows), work returns to the schematic: schematic review, PCB update and review, and G1 are redone (`projectctl` invalidates the old records when schematic files change). `BLOCKED` stops the flow until the missing information, tool or approval arrives.

**Release order (REL-04):** the Manager records the deliverables → the Designer creates the outputs, runs `check-bom` and finally `manifest` → the Reviewer checks them → the Manager records `review manufacturing PASS` (the manifest hash is stored) → `check-release`.

## Tokens and price/performance

- The main session is the Manager; it starts only the Designer and Reviewer (a second Reviewer only at depth High).
- At each stage the AI reads only the files in the "Reading set by stage" table in `Hardware-Rules.md`.
- Simple work is done first with deterministic tools (`projectctl.py`, `check-bom`).
- The default model/effort is economical; harder technical work moves to a stronger model.
- Verified library entries are reused; reports stay short.

### Model choice and platform adapters

No model names or providers are fixed. Map Economy, Standard and Advanced tiers to what your client offers.

| Environment | Use |
| :--- | :--- |
| Codex | Optional `.codex/` settings; Manager as the main session, Designer/Reviewer as custom agents. |
| Claude Code | `CLAUDE.md` imports the shared rules; `.claude/agents/` points to the same specialist roles. |
| Gemini CLI | `GEMINI.md` imports the shared rules. |
| DeepSeek and others | Use the same role files if the client supports agents/tools; otherwise the manual hand-off in [agents/README.md](agents/README.md). |

The Reviewer not writing is a role rule, not an OS sandbox. Official adapter references: [Codex subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents), [Claude Code subagents](https://code.claude.com/docs/en/sub-agents), [Claude Code project instructions](https://code.claude.com/docs/en/memory), [Gemini CLI context files](https://geminicli.com/docs/cli/gemini-md/).

### Switching AI and continuing

The project stays in one conversation; the AI never asks you to open a new chat (AI-10). If you switch AI yourself, the new session works from `AGENTS.md`, the assigned role and the current `Project-README.md`, `project/workflow-state.json` and `REVIEW_LOG.md`; `projectctl.py next` names the next step. You can use one model as Designer and another as Reviewer; earlier approvals and real review records stay valid.

## EDA & MCP integration

The template does not depend on one EDA tool or MCP server. MCP, native CLI, scripting/API or GUI all work. The AI asks your EDA tool first and offers to set up the matching MCP server, for this project only or for all projects; it installs only after your yes, and uses one EDA MCP server per project (INT-54). Steps: [MCP-SETUP.md](MCP-SETUP.md).

| EDA | Integration options and sources |
| :--- | :--- |
| KiCad | [Native CLI](https://docs.kicad.org/10.0/en/cli/cli.html), [IPC API](https://dev-docs.kicad.org/en/apis-and-binding/ipc-api/index.html), [KiCAD-MCP-Server](https://github.com/mixelpixx/KiCAD-MCP-Server), [Seeed kicad-mcp-server](https://github.com/Seeed-Studio/kicad-mcp-server) |
| Altium Designer | [Official MCP Server](https://docs.developer.altium.com/ad-mcp-docs/), [altium-mcp](https://github.com/coffeenmusic/altium-mcp), [scripting](https://www.altium.com/documentation/altium-designer/scripting) |
| KiCad or Altium (optional, needs an account, not fully local) | [CopperPilot CLI](https://github.com/CopperPilot/copper-pilot-cli) |
| EasyEDA Pro | [Official Extension API](https://prodocs.easyeda.com/en/api/guide/) and a [third-party MCP example](https://github.com/vlab-software/easyeda_mcp) |
| Autodesk EAGLE (legacy) | Autodesk discontinued EAGLE in June 2026. Use it only to read existing projects or migrate them to KiCad/Fusion. |

The MCP version, EDA compatibility and real tool functions are verified at project start. A Reviewer using MCP works only with read tools (REV-13).

**With [KiCAD-MCP-Server](https://github.com/mixelpixx/KiCAD-MCP-Server):**
- Use the `stable` branch, v2.9 or newer.
- Start with `KICAD_MCP_TOOLBOXES=core` to save tokens.
- Reviewer: `KICAD_MCP_OPERATING_MODE=readonly`; export only: `manufacturing`.
- Hybrid routing (LAY-14): critical nets by hand and locked, the rest with the autorouter (Freerouting) via `autoroute` with `routeNets`/`excludeNets`; `check_freerouting` first.
- Keep the schematic closed in KiCad while it is edited.
- `KICAD_MCP_DEV=1` writes session logs to `logs/`, which is in `.gitignore`.

**With [altium-mcp](https://github.com/coffeenmusic/altium-mcp):**
- There is no read-only mode; the Reviewer uses only `get_*`, `check_*`, `run_drc`, ERC, `preview_eco`, `compare_netlist`.
- Stack-up, impedance, diff-pair and length-matching rules are entered in Altium by hand.
- `route_connections` is an autorouter; never on critical nets (LAY-14). `run_altium_script` needs user approval each time.
- Save and close documents before `git pull`/`checkout`. Point OutJob outputs at `Manufacturing/<rev>/`; changes to `*.OutJob` do not count as design changes.
- Altium design files are binary; only one person edits a file at a time.

## Placement and routing

<p align="center"><img src="docs/assets/layout-rules.svg" alt="Avoid and do examples: trace width across vias, routing, silkscreen, polygons" width="100%"></p>

Section 04 (`rules/04-schematic-layout.md`):

| Group | Rules | In short |
| :--- | :--- | :--- |
| Schematic | SCH-01…SCH-18 | Blocks, datasheets, power tree (PI), per-pin decoupling, SI preparation, constraint marking, 0 Ω / DNP options, user check, readability, diff pairs, sheet template and order, PCB notes |
| General | LAY-01…LAY-07 | Decoupling, power traces, partitioning, reference plane, 45°, test points, silkscreen |
| Placement | LAY-08…LAY-13, LAY-35 | Reference layout, placement order, input protection, switching loop, crystal, thermal, alignment; placement shown to you first, routing only after your OK |
| Routing | LAY-14…LAY-24 | Routing order, net classes and IPC-2152, layer use, split planes, clock spacing (3W center-to-center), analog ground, power distribution, high voltage, pad entry/teardrops, shortest direct path, approved free-angle routing |
| SI / PI | LAY-25…LAY-29 | Decoupling loop, critical length, impedance matching, length/delay matching, final check |
| Silkscreen, 3D and changes | LAY-30…LAY-34 | Overlap-free silkscreen on each side; applying the marking decisions; user PCB check; schematic change during layout; 3D model for every part |

Without special manufacturing needs, JLCPCB and/or PCBWay standard capabilities are the baseline (DFM-00).

## Battery, RF and high-speed

- **Battery (section 10, BAT-01…08):** enabled when the board runs from or charges a battery: protection, charger IC, NTC, layout, sleep current, tests.
- **RF and high-speed (section 05):** controlled impedance, SI/PI profile and band-tiered RF rules (RF-01…RF-10). N/A for slow boards. The template alone does not guarantee RF performance.

## Local check commands

Python 3.10+ is enough; no packages, API keys or LLM calls. Works the same on **Windows, macOS and Linux** (CI runs every push on all three).

<details><summary><b>Show the commands</b></summary>

| OS | Install Python | Command |
| :--- | :--- | :--- |
| 🪟 Windows | python.org installer or `winget install Python.Python.3.12` | `python` (or `py`) |
| 🍎 macOS | `brew install python` or python.org installer | `python3` |
| 🐧 Linux | distro package (`apt install python3`, `dnf install python3`) | `python3` |

The examples below use `python`; on macOS/Linux type `python3` if `python` is not found.

```bash
python scripts/projectctl.py next            # next missing step and its command
python scripts/projectctl.py status
python scripts/projectctl.py check-layout
python scripts/projectctl.py check-export
python scripts/projectctl.py check-bom
python scripts/projectctl.py export-bom Review/R01/DR00627-R01_BOM_source.csv --logo logo.png --info "Designed=Dogu" --info "Build qty=5"
python scripts/projectctl.py export-pnp Review/R01/board-pos.csv --bom Manufacturing/R01/DR00627-R01_BOM.csv --logo logo.png
python scripts/projectctl.py collect-outputs --gerber Review/R01/gerber --step Review/R01/board.step --sch Review/R01/sch.pdf
python scripts/projectctl.py autoroute Review/R01/board.dsn --passes 20
python scripts/projectctl.py pinmap Review/R01/board.net --ref U1
python scripts/projectctl.py block-diagram Hardware/block-diagram.json --kicad Hardware/block-diagram.kicad_sch
python scripts/projectctl.py control-diagram Hardware/control-diagram.json --kicad Hardware/
python scripts/projectctl.py make-symbol Hardware/symbols.json --out Hardware/functional.kicad_sym
python scripts/projectctl.py check-sch Hardware/board.kicad_sch
python scripts/projectctl.py sch-pdf Hardware/board.kicad_sch
python scripts/projectctl.py check-silk Hardware/board.kicad_pcb
python scripts/projectctl.py sparam Simulation/match/match.s2p --limit "S11<-10@860M-876M"
python scripts/projectctl.py sim-plot Simulation/buck/startup.txt --unit V --limit "V(out)<3.6"
python scripts/projectctl.py check-current Hardware/board.kicad_pcb --net "+5V=2.5" --net "VIN=3"
python scripts/projectctl.py check-netlist Hardware/board.net Hardware/board.kicad_pcb
python scripts/projectctl.py cost Hardware/bom.csv --qty 1,10,100
python scripts/projectctl.py check-place Hardware/board.kicad_pcb --edge 3
python scripts/projectctl.py pattern Simulation/antenna/far-field.csv --min-peak 2
python scripts/projectctl.py field-map Simulation/antenna/current.csv --unit A/m
python scripts/projectctl.py analysis-report
python scripts/projectctl.py derating
python scripts/projectctl.py tolerance
python scripts/projectctl.py bring-up --board Hardware/board.kicad_pcb
python scripts/projectctl.py diff old.net new.net
python scripts/projectctl.py power-budget Hardware/power-tree.json
python scripts/projectctl.py gerber-preview Review/R01/gerber
python scripts/projectctl.py impedance Hardware/stackup.json
python scripts/projectctl.py check-length Hardware/board.kicad_pcb --stackup Hardware/stackup.json
python scripts/projectctl.py check-release
python -m unittest discover -s tests -v
python scripts/check_repo.py
```

Never edit the JSON by hand; use the commands. `--revision` always equals `design_revision` (e.g. `R01`). The full order is in [project/README.md](project/README.md); short version:

```bash
python scripts/projectctl.py set project_name "Sensor board"
python scripts/projectctl.py set project_code DR00627
python scripts/projectctl.py set design_revision R01
python scripts/projectctl.py set requirements_revision REQ-1
python scripts/projectctl.py set review_depth Medium
python scripts/projectctl.py approve G0 --revision REQ-1 --evidence "User approval" --by "<name>"
python scripts/projectctl.py stop block-diagram OK --evidence "User: block diagram is fine"
python scripts/projectctl.py review schematic PASS --revision R01 --evidence "REVIEW_LOG.md, R01 schematic"
python scripts/projectctl.py set pcb_requirements_revision PCB-1
python scripts/projectctl.py approve G0.5 --revision PCB-1 --evidence "User PCB approval"
python scripts/projectctl.py review pcb PASS --revision R01 --evidence "REVIEW_LOG.md, R01 PCB"
python scripts/projectctl.py audit
python scripts/projectctl.py approve G1 --revision R01 --evidence "User export approval"
python scripts/projectctl.py deliverables BOM PnP Gerber SCH ASSY FAB
python scripts/projectctl.py manifest
python scripts/projectctl.py review manufacturing PASS --revision R01 --evidence "REVIEW_LOG.md, R01 manufacturing"
python scripts/projectctl.py check-release
python scripts/projectctl.py block F-001
python scripts/projectctl.py revoke G1     # reset an approval to PENDING
```

- **Commit binding:** in a git repository, `approve` and `review` store the current commit. If anything under `Hardware/` changes afterwards, including new untracked files, the gate closes. `review ... PASS` and `approve G1` are refused while the design has uncommitted changes.
- **Without git:** the project also works in a plain local folder (zip download, no git), with an AI client or just a terminal. Records always store SHA-256 hashes of the design files too, so a later change still closes the gate, also when git is removed later. EDA backups and lock files are ignored.
- **No automatic commits:** `projectctl.py` never commits or pushes, and the AI asks you before any commit and pushes only when you ask (AI-11). Commits carry only your own name; the AI never adds itself as author or co-author, so no AI shows up as a contributor.
- **Manifest binding:** `review manufacturing PASS` stores the manifest hash; regenerating the manifest later makes `check-release` ask for a new review.
- **Deliverables:** every item in `deliverables` (`<code>-..._BOM.csv`, `_Gerber.zip`, …) must exist in the release.
- **`check-bom`:** BOM/PnP match, Qty, DNP, MPN, `R1-R3` ranges, numeric coordinates; warns on missing alternates. Gives a clear error for semicolon-separated or non-UTF-8 CSV files.

On a new project `check-layout`, `check-export` and `check-release` fail; that is expected. The tool checks that records are consistent; it does not prove an approval is genuine or the board is electrically correct, and it does not create Gerber or PnP files from the design (the optional helpers below only convert and rename files your EDA exported).

**`export-bom` (optional helper):** turns one checked BOM CSV into the release BOM set in the section 09 layout: grouped rows, natural designator order, DNP last, supplier BOM with only designator, manufacturer, MPN, qty and alternates. CSVs need nothing extra; the Excel files from the templates need `pip install openpyxl` (logo: `pip install pillow`); the PDF needs LibreOffice. Missing parts are skipped with a note, never an error, so every AI and OS still works; without a terminal the AI fills the templates by hand. It refuses to overwrite existing files unless `--force`.

**`export-pnp` and `collect-outputs` (optional helpers, any EDA tool):** `export-pnp` reads the pick-and-place export of KiCad (`.pos`/`.csv`), Altium, EasyEDA, OrCAD/Allegro, Eagle/Fusion (`.mnt`/`.mnb`) or any CSV/TXT with designator, X, Y, rotation and side columns (mm, mil or inch; title lines and UTF-16 are fine). With `--bom` it removes DNP parts, takes description and package from the BOM and checks that BOM and PnP match; it writes `_PnP.csv/.txt/.xlsx/.pdf` (Top first, natural order). Rotations are kept as the EDA exported them; check the assembler's preview. `collect-outputs` takes what your EDA exported (Gerber + drill folder or zip, STEP, schematic/assembly PDF, fab note, 3D images) and stores it under the standard names: `_Gerber.zip` (warns if top/bottom copper, outline or drill are missing), `.step`, `_SCH.pdf`, `_ASSY.pdf`, `_FAB`, and the 3D images in `Review/<rev>/`. Only with KiCad can it export them itself (`--kicad-pcb`, `--kicad-sch`, uses `kicad-cli`; renders need KiCad 9+). Neither tool opens or changes design files.

**`autoroute` (optional helper, any EDA tool):** runs Freerouting headless on a Specctra `.dsn` you (or the MCP server) exported and writes the `.ses` to import back; reports how many nets got routes and the via count. Always runs Freerouting offline (no usage data sent). Needs the Freerouting JAR and its Java (2.4+ Java 25, older Java 21; the command reads this from the JAR) (`--jar`, `FREEROUTING_JAR` or `~/.kicad-mcp/freerouting.jar`); it downloads nothing and explains what is missing. To re-route only a bad part: delete those segments, lock the rest, export the DSN again and re-run.

**`pinmap` (optional helper, any EDA tool):** reads a KiCad netlist, a Protel netlist (Altium, EasyEDA, OrCAD …) or a CSV with Ref, Pin, Pin name and Net, and writes `<prefix>_PinMap.csv` and `<prefix>_pins.h` for the chosen part. GPIO numbers come from the pin names (`IO21`, `PA5`, `P1.04`); a pin without one is left as a comment, never guessed. Protel netlists have no pin names, so use the CSV if you want the numbers. `--connectors` writes `<prefix>_Connectors.md`, the pin and net table of every connector for cables and mating parts.

**`check-current`, `check-netlist`, `cost`:** `check-current` checks whether the power traces and vias of a KiCad board are wide enough for their currents (IPC-2221 formula). `check-netlist` compares the schematic netlist with the board pin by pin: missing parts, open pins, split nets, shorts; it also reports a chassis ring that is open somewhere (a corner or notch it does not follow; connector shell pads on the chassis net count as closed) or whose stitching vias are missing. `cost` adds up the parts cost per board for several build quantities from the BOM. `check-current` also judges each copper pour by its narrowest place between a pad and the body of the pour (a grid estimate).

**`analysis-report` (all results on one page):** collects every simulation and measurement picture (`sim-plot`, `sparam`) and the power, derating and tolerance tables into one HTML file, `Review/<rev>/<prefix>_ANALYSIS.html`: a summary table on top, then each result with its real values and PASS / FAIL. No internet, no scripts; opens in any browser and prints to PDF. Pictures named `<prefix>_SIM-*.png` (simulated 3D model, field, surface current) are shown on the same page.

**`pattern` (antenna radiation pattern):** draws a polar plot from an angle / dBi table (for example the far-field output of openEMS), with peak gain, 3 dB beamwidth and PASS / FAIL: `pattern far-field.csv --min-peak 2 --limit "E-plane<-10@150-210"`. A theta / phi / dBi table gives the 3D shape instead.

**`field-map` (field, current or temperature on the board):** draws a colour map from an x / y / value table, marks the highest point and judges `--max`. In the analysis report the 3D pattern and the field map can be turned with the mouse (no internet needed).

**Before and after routing (HS-04):** a field simulation is run twice, once to size the structure and once with the routed copper; `--stage pre-layout|post-layout|measured` on `sparam`, `sim-plot`, `pattern` and `field-map` labels the result in the report. `check-netlist` also counts teardrops (LAY-22).

**`check-route` (wandering traces, ragged copper):** compares each routed net with the direct distance between its pads (above 1.5× is named), finds staircases of short steps, and pours whose drawn outline has many corners or edges off the 45° grid: `check-route board.kicad_pcb --skip "DDR_*"`.

**Silkscreen look (LAY-30):** function labels (LED, button, connector, rail, board name) are inverted, a filled box with narrow letters (1.0 × 0.75 mm) cut out; designators are plain and small, 0.8 × 0.8 mm. `check-silk` notes plain labels and larger designators. The chassis ring looks like a frame: bare plated metal, one width, an even via row, mounting holes joined (GND-03).

**`derating`, `tolerance`, `diff`, `bring-up`:** `derating` compares what each stressed part is rated for with what the circuit puts on it (`Hardware/derating.json`). `tolerance` works out dividers, filters and thresholds at their worst corners from a formula and the tolerance of each value (`Hardware/tolerance.json`). `diff <old> <new>` lists what changed between two netlists, two BOMs or two KiCad boards. `bring-up` writes the first power-up plan with expected voltages, current limit and measuring points from the power tree. `check-place --edge 3` lists parts too close to the board edge.

**`check-place`, `power-budget`, `gerber-preview`:** `check-place` measures the way from every supply pin to its nearest capacitor, lists supply rails without a test point and parts without a 3D model, and counts fiducials (KiCad board). `power-budget` adds up `Hardware/power-tree.json` from the loads to the input: rail load, regulator margin, heat and junction temperature. `gerber-preview` draws the real Gerber and drill files of a folder, top and bottom, and names missing layers and layers outside the outline (any EDA tool).

**Boards of other EDA tools:** the board checks (`check-length`, `check-current`, `check-netlist`, `check-place`, `check-silk`) also take an Altium, Eagle, PADS, CADSTAR or P-CAD board when KiCad 10 is installed: it is converted to a temporary KiCad copy and the original is only read. EasyEDA: export as Altium first.

**`sparam` and `sim-plot` (simulation results):** `sparam` draws a Smith chart, the dB plot and a PASS/FAIL table from a Touchstone file (`.s1p`, `.s2p`: simulation, manufacturer data or VNA); `sim-plot` draws SPICE curves with their limits. Same fixed style; files stay in `Simulation/<block>/`, and a separate reviewer checks the simulation (VER-08, RF-09).

![S-parameter example](docs/assets/sparam-example.svg)

**`impedance` and `check-length` (controlled lines):** `Hardware/stackup.json` holds the manufacturer's real stack-up (every layer's thickness and Er) and the lines with their targets. `impedance` gives width and gap per layer (microstrip outside, stripline inside, coplanar with ground) as a first value to confirm with the manufacturer's calculator. `check-length` measures a KiCad board: pair and group length matching, delay, drawn width and gap against the record, and writes the line table. For RF lines marked `"bends": "arc"` it also finds 45°/90° corners and arcs tighter than 3× the width. RF rules also cover open solder mask over RF copper, printed filters, dividers, phase meanders and printed L/C, bias feed and DC block, RF via transitions, plane cutouts under wide pads, printed antennas, laminate choice, PA heat, ESD on RF ports, test connectors and thru lines, shielded compartments, shield cans and via stitching (RF-03…RF-10). `check-length` also looks under each line of the record: filled plane on the reference layer, no split crossed, a return via within 2 mm of every layer change, and the via stub with its resonance.

**`check-silk` (optional helper, KiCad boards):** finds silkscreen text on pads, under parts, on other text, at the board edge, on bare copper or closer to another part, and gives a free position for each designator in your PCB-20 order. It only reads the `.kicad_pcb`. It also reports text that is not in the standard font or lower than 0.8 mm. Text sizes are estimated, so DRC and a render stay the final check.

**`block-diagram`:** draws the block diagram from a short JSON list as SVG, PNG (needs `pip install pillow`) and a KiCad sheet. Other EDA tools use the SVG or PNG.

**`control-diagram`:** only when the board needs it, in the same style: control loops (setpoint, controller, plant, sensor feedback), a flow chart (power-up and fault decisions) and an RF signal chain (antenna, LNA, filter, mixer, LO, PA).

![RF signal chain example](docs/assets/rf-chain-example.svg)

![Block diagram example](docs/assets/block-diagram-example.svg)

**Template credit:** drawings, BOM/PnP files and 3D renders made with these templates carry a tiny gray `TA2DOU d0ukan` (the template author), also in the file properties (PDF, XLSX, PNG). It is never on the board, in Gerber, STEP or CSV files.

**`check-sch` (optional helper, KiCad):** finds steps in wires that should be straight, detours, net names that hang beside their wire, upside-down GND, text on text, notes that lie on parts or wires, too much or too long note text and empty IC boxes, with a fix for each. With a stack-up record (`stackup.json` beside the sheet or `--stackup`) it also checks that every controlled line is in the schematic with its impedance note ("50 Ω RF", "90 Ω diff", SCH-06) and prints the line list for the Contents sheet. `sch-pdf` warns when the sheets are not clean. The impedance note must be beside its line (within 60 mm), the nets need a net class, and `--list-into contents.kicad_sch` writes the line list onto the Contents sheet (the only case where a helper changes a design file).

**`make-symbol` (KiCad):** draws IC symbols that show what is inside, so you need the datasheet less often:

![IC symbols with their inner function](docs/assets/symbol-example.png)

**`sch-pdf` (optional helper):** one schematic PDF with the cover first. KiCad always prints the root sheet first; this command exports with `kicad-cli` and puts the pages in page number order. For any other EDA tool give the exported PDF and the order: `sch-pdf file.pdf --order 2,3,1,4`. Some PDFs need `pip install pypdf`; the command says so.

</details>

## Large files

When STEP models and zipped outputs grow, consider Git LFS in your project copy: `git lfs install` and `git lfs track "*.step" "*.zip"`. The template does not enable LFS by default.

## Growing the hardware library

Add only verified, properly licensed, reusable assets, following [Hardware-Library/README.md](Hardware-Library/README.md) and the shared footprint layer map (DFM-15).

> This template is not a finished PCB design. EDA tool, manufacturer, components, electrical design and real verification are decided per project. The AI's permissions are limited to the current session and the user's decisions.
