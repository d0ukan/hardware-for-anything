# Changelog

## v2.09 — 2026-12-31

- `check-route` also names short jogs: a step under 1 mm in an otherwise straight run (LAY-23).
- LAY-14: copper order. With the critical routing only RF fences, return vias and switching-loop areas; then all traces; then power areas and GND pours; general stitching, ring vias and island vias last, after the repour.

## v2.08 — 2026-12-31

- New `check-route` (LAY-23, GND-08): routed length against the direct distance between the pads of each net, staircases of short steps, and pours with a ragged drawn outline.
- LAY-23: no trace around free area or along another part's pads, no staircase. LAY-20: a power area is a drawn simple shape with straight edges, full width along its length, no wide moat. GND-08 and the review checklist point to it.

## v2.07 — 2026-12-31

- LAY-30, font table, PCB parameters: inverted function labels use narrow letters, 1.0 mm high × 0.75 mm wide with 0.2 mm line, directly beside their part.

## v2.06 — 2026-12-31

- LAY-30, PCB-19: function labels (LED, button, connector, rail, board name) are inverted by default: filled silk box, text cut out, stroke font in bold, 1.0 mm. Silk colour follows the mask.
- PCB-20, font table, PCB parameters: designators 0.8 × 0.8 mm, line 0.15 mm (was 1.0 mm), larger only if the manufacturer's minimum is.
- GND-03: the chassis ring looks like a frame: bare plated metal, one width, an even centred via row, mounting holes inside and joined, no silkscreen on it.
- `check-silk`: notes labels that are not inverted and designators above 0.8 mm; bold is allowed on inverted labels.

## v2.05 — 2026-12-31

- HS-04: field simulation in two stages, before routing to size the structure and after routing with the routed copper; a pre-layout result is never reported as the board's; without a solver the gap is recorded and accepted by the user before G1. Review checklist line added.
- `--stage pre-layout|post-layout|measured` on `sparam`, `sim-plot`, `pattern`, `field-map`; `analysis-report` shows it.
- LAY-22: teardrops spelled out (where, where not, added last, DRC after); `check-netlist` counts them and notes a board without any.

## v2.04 — 2026-12-31

- `MCP-SETUP.md`: scikit-rf named as an optional tool for S-parameter files (cascading, de-embedding, stability factor); the template's own scripts still need only the standard library.

## v2.03 — 2026-12-31

- `MCP-SETUP.md`: Qucs-S named as the free circuit-level RF simulator (S-parameters, Smith chart); the user runs it, `sparam` judges the exported `.s2p`.

## v2.02 — 2026-12-31

- New `pattern` (RF-07, VER-08): polar radiation pattern from an angle / dBi table, with peak gain, 3 dB beamwidth and limits (`--min-peak`, `--limit`); a theta / phi / dBi table gives the 3D shape.
- New `field-map` (VER-08): colour map of a field, surface current or temperature from an x / y / value table, with the highest point and `--max`.
- `analysis-report`: 3D pattern and field map as a view that turns with the mouse (own small script, no internet; pages without 3D data stay script-free).
- VER-08: a 3D field simulation also leaves pictures of the simulated model, the field or surface current and, for an antenna, the radiation pattern; `analysis-report` shows `<prefix>_SIM-*.png` pictures on the same page.
- `MCP-SETUP.md`: ParaView named for rendering field pictures (optional, after the user's yes).

## v2.01 — 2026-12-31

- New `analysis-report` (VER-08): one HTML page, `Review/<rev>/<prefix>_ANALYSIS.html`, with every simulation and measurement picture and the power, derating and tolerance tables, their real values and PASS / FAIL / not judged. `sim-plot` and `sparam` keep their judged limits inside the SVG for it.

## v2.00 — 2026-12-30

- New `derating` (VER-07): rating against stress of each part from `Hardware/derating.json`, limits by part kind and profile.
- New `tolerance` (VER-07): worst corners of a formula with the tolerance of each value from `Hardware/tolerance.json`.
- New `diff` (REV-08, LAY-33): changes between two netlists, two BOM CSVs or two KiCad boards.
- New `bring-up` (VER-09): first power-up plan from the power tree, with measuring points from the board.
- `check-place --edge <mm>` (PCB-24): parts closer to the board edge than the limit; connectors are listed as a note.
- Examples: `derating.example.json`, `tolerance.example.json` in `Hardware-Library/drc-rules/`.

## v1.99 — 2026-12-30

- User stops are enforced by the tool: `projectctl.py stop <block-diagram|schematic|placement|pcb> OK|SKIPPED --evidence "…"`; the schematic review, G0.5, the PCB review and G1 are refused without their stops; `next` and `status` show them. New projects have them on; a project without `stops` in its state works as before.
- New `projectctl.py audit`: one list of every gate, review, stop and evidence file that is done, missing or outdated.
- `AGENTS.md` starts with a six-line "stop and ask" list; `Project-README.md` has a "User preferences" table that is read at every stage; AI-02 asks for a five-line summary at every stop.
- Chassis ring (GND-01): follows every corner and notch and joins the connector shell pads; `check-netlist` walks the real board outline and counts chassis pads as closing the ring.

## v1.98 — 2026-12-30

- REV-08: every schematic change after its review is re-reviewed by a separate agent, one, two or three by the size of the change; `check-sch`, ERC, `power-budget` and `pinmap` run again where they apply.
- VER-08: calculations and simulations of a changed block are outdated until they are run again with the same limits; untouched blocks are not repeated.

## v1.97 — 2026-12-30

- GND-01: the chassis ring goes all the way round; openings only at an antenna keepout, an edge connector or an approved isolation gap, each recorded. `check-netlist` names every opening of 5 mm or more along the board edge (keepout areas are left out).

## v1.96 — 2026-12-30

- `check-netlist` also checks the chassis ring (GND-02): ring copper (chassis net, or long open solder mask shapes) with no stitching via within 6 mm is reported. GND-02, LAY-29 and the review checklist name it.

## v1.95 — 2026-12-30

- LAY-35, LAY-34: the placement is not finished while a placed part has no checked 3D model; the placement OK and routing wait, unless the user accepts a named part without one.
- `check-place` lists the parts without a 3D model (test points, fiducials, mounting holes, jumpers and logos are left out).

## v1.94 — 2026-12-30

- RF-03…RF-09 extended, no new rule: laminate and loss (RF-03), RF via transition and unstitched ground (RF-04), PA heat, bias feed and DC block (RF-05), plane cutout under wide pads (RF-06), printed and chip antennas, ESD on RF ports (RF-07), test connector and thru line (RF-09).
- Review checklist: RF part.

## v1.93 — 2026-12-30

- RF-10: printed inductors and capacitors are named (small values, from about 1 GHz, value/Q/self-resonance from simulation); phase and length meanders get a spacing and symmetry rule.

## v1.92 — 2026-12-30

- REV-22, LAY-35: after placement and before the user sees it, a separate agent takes one quick look at the placement for routability (ratsnest crossings, escape room, parts in the way of critical paths, block order, decoupling); clear findings are fixed, the rest are shown with the placement images.

## v1.91 — 2026-12-28

- One font standard for every project: table in `Hardware-Library/sheet-templates/README.md` (schematic, silkscreen, drawn outputs, documents); SCH-11, LAY-30, REL-05 and the PCB parameter table point to it.
- `check-silk` reports silkscreen text that is not in the EDA's own stroke font (other font, bold, italic) or lower than 0.8 mm.
- `gerber-preview` SVG uses the standard font.

## v1.90 — 2026-12-28

- `check-sch`: the impedance note must be beside its line (within 60 mm) and the nets need a net class (KiCad project file or a directive label); `--list-into <sheet>` writes the controlled line list onto the Contents sheet (SCH-06).
- `check-length` (DIF-05, LAY-17): for every line of the record it looks at the reference layer under the line (filled plane, uncovered length, crossing from one plane to another), wants a return via within 2 mm of each layer change and gives the via stub with its resonance; optional `"fmax"` (GHz) per line makes the stub a pass/fail.
- `check-current` (LAY-15): copper pours are judged by their narrowest place between a pad or via and the body of the pour (grid estimate; thermal spokes counted together).
- New `check-place` (LAY-25, LAY-06, DFM-06): way from every supply pin to its nearest capacitor, supply rails without a test point, fiducial count.
- New `power-budget` (SCH-03, VER-07): `Hardware/power-tree.json` gives rail loads, regulator margin, heat and junction temperature; example in `Hardware-Library/drc-rules/`.
- New `gerber-preview` (VER-04): draws the real Gerber and drill files, top and bottom, and names missing layers and layers outside the outline.
- `pinmap --connectors` writes the pin table of every connector (SCH-17).
- Board checks take Altium, Eagle, PADS, CADSTAR and P-CAD boards when KiCad 10 is installed (converted copy, original only read).
- EMC part in `Manufacturing/templates/review-checklist.md` (INT-08).
- `scripts/powerbudget.py`, `scripts/gerberview.py`.

## v1.89 — 2026-12-28

- SCH-06: every net whose impedance matters (RF, clock, single-ended high-speed, differential) carries its value in the schematic ("50 Ω RF", "90 Ω diff") and is listed on the Contents sheet.
- `projectctl.py check-sch` reads the stack-up record (`stackup.json` beside the sheet or `--stackup`): a controlled line without nets in the schematic or without its impedance note is reported, an impedance note without a line in the record is noted, and the line list is printed.
- DIF-04: boards with controlled lines are ordered as impedance controlled with the manufacturer's impedance report; until a report or measurement the line is "calculated, not measured".

## v1.88 — 2026-12-28

- LAY-15: new `projectctl.py check-current` checks drawn trace widths and via counts of a KiCad board against the current of each power net (IPC-2221 formula, copper thickness from the stack-up record).
- LAY-29: new `projectctl.py check-netlist` compares the schematic netlist (KiCad, Protel or CSV) with the board pads by connection: missing parts, open pins, split nets, shorts.
- DFM-17: new `projectctl.py cost` gives the parts cost per board for several build quantities, with optional `Price Breaks` in the BOM.
- `scripts/boardcheck.py`.

## v1.87 — 2026-12-28

- RF-08: shield cans. Type (frame with lid, clips or one piece), inside height, footprint with segmented pads and gaps for traces, lowest cavity resonance above the band, heat under the can, BOM and 3D model, first measurement without lid.

## v1.86 — 2026-12-28

- RF layout: RF-03 (solder mask open over RF copper, ENIG or immersion silver), RF-04 (via stitching of the RF area and board edge), RF-06 (smooth arcs, radius at least 3× the width, on RF-B and RF-C), RF-08 (compartments: closed frames of exposed ground with a via row for the shield can or housing wall, identical channels), new RF-10 (printed RF structures: filter, divider, coupler, stub; simulated, drawn as exact copper, locked).
- `check-length`: for lines with `"bends": "arc"` in the stack-up record it reports 45°/90° corners and arcs tighter than 3× the width.

## v1.85 — 2026-12-28

- VER-08, RF-09: simulation results are kept, shown and reviewed. New `projectctl.py sparam` (Smith chart, dB plot, markers with VSWR and impedance, PASS/FAIL per limit from `.s1p`/`.s2p`) and `projectctl.py sim-plot` (SPICE curves with measured values and limits), in the fixed style. Files go to `Simulation/<block>/`. An own RF circuit needs S-parameter limits and the Smith chart. A separate simulation reviewer checks models, setup, limits and results. `scripts/simplot.py`.
- DFM-17, REV-20: stock, lifecycle and lead time for every part, also connectors and electromechanical parts; checked on the day, never from memory. `export-bom` warns about parts without a stock check or without stock.

## v1.84 — 2026-12-28

- DIF-03, DIF-04, DIF-11, LAY-28: controlled lines are calculated and measured, not estimated. `Hardware/stackup.json` records the manufacturer's stack-up (every layer's thickness and Er) and the lines. New `projectctl.py impedance` gives width, gap and delay per layer (microstrip, stripline, coplanar with ground; formulas within about 6 % of a 2D field solve in 22 compared cases). New `projectctl.py check-length` measures a KiCad board: pair and group matching, delay, drawn width and gap against the record, stack-up in the board file against the record, and writes the DIF-11 table. `scripts/impedance.py`, `scripts/lengthcheck.py`, example record.

## v1.83 — 2026-12-28

- INT-26, SCH-15: optional control diagrams in the block diagram style, only when the board needs them. New `projectctl.py control-diagram` draws control loops (setpoint, controller, actuator, plant, sensor feedback), a flow chart (decisions, side branches, back arrows) and an RF signal chain (antenna, switch, amplifier, filter, mixer, LO) from one short JSON file as SVG, PNG and KiCad sheets. `scripts/controldiagram.py`, example input and pictures.
- SCH-11: little text on circuit sheets (block titles and at most 6 short notes; reasoning goes to the Contents sheet or `Project-README.md`; parts show reference and value only). `check-sch` now also checks free text notes: on a part, wire or other text, too long, too many, extra fields shown. `sch-pdf` warns when the sheets are not clean.

## v1.82 — 2026-12-23

Less to read and fewer questions, after a fresh-eyes audit. No rule ID removed.

- Intake split: `rules/00-intake.md` (start, about half the size) and new `rules/00a-intake-detail.md` (question groups A–F, opened only on demand).
- INT-60: a real Quick start. If the user already described the board: one message with the missing basics, then one table of defaults with the block diagram; its OK is G0.
- REV-22: routing review by depth (one pass at Light, two reviewers at Medium and High); the conflict with the review depth table is gone.
- AI-02: default follow level is now "only the main checks"; AI-11: one standing OK for checkpoint commits is possible; LAY-35: placement preferences are asked with G0.5.
- SCH-15: with one or two functional sheets, Contents and TOP LEVEL may be left out if the user agrees.
- Tool details moved out of the general rules into `MCP-SETUP.md` and the sheet-templates README (LAY-14, LAY-34, REV-13, AI-10, SCH-15).
- `AGENTS.md`, roles and role cards: restated rules shortened to pointers. READMEs: the two long lists are collapsed.

## v1.81 — 2026-12-23

- INT-54: one EDA MCP server per project, never two for the same EDA tool at once; a tool's own guide never overrides this repo's rules.

## v1.80 — 2026-12-22

- `MCP-SETUP.md`, README: CopperPilot CLI listed as an optional MCP server for KiCad and Altium, with the note that it needs an account and is not fully local (LAY-14).

## v1.79 — 2026-12-21

- `autoroute`: Freerouting always runs offline (no telemetry, no update check); the needed Java is read from the JAR, with a clear hint when the installed Java is too old.
- `MCP-SETUP.md`: new Freerouting section (version and Java, privacy, its own MCP server only in local mode); tool versions checked 2026-12.
- README: short animation of the workflow at the top (EN and TR).
- INT-54, LAY-14: when a newer tool needs something the PC lacks, ask once; never send the board to an online router without the user's OK.

## v1.78 — 2026-12-15

- SCH-10/11: straight wires, series parts in one line, net names on their own wire, one font. New `projectctl.py check-sch` finds the faults in KiCad sheets and names the fix.
- SCH-14: fixed schematic colors in every project (`hfa-colors.json`); `sch-pdf` applies them without touching the user's KiCad settings.
- SCH-18 (new): ICs show their inner function, discrete parts their real symbol. New `projectctl.py make-symbol` draws such KiCad symbols from a short JSON file.
- REL-05: the template credit is also written to the PDF, XLSX and PNG properties.

## v1.77 — 2026-12-15

- INT-26: the block diagram is no longer drawn by hand. New `projectctl.py block-diagram` draws it from a short JSON file in one fixed style (SVG, PNG, KiCad sheet) and refuses loose, crossing or unlabeled arrows and long texts. `scripts/blockdiagram.py`, example input and picture.
- SCH-15: TOP LEVEL uses the same block names and arrangement as the block diagram.
- REL-05: same look for every export in every project; the schematic PDF always uses fixed colors on white. Tiny template credit `TA2DOU d0ukan` on drawings, BOM/PnP footers and 3D renders, never on the board or in Gerber, STEP or CSV.

## v1.76 — 2026-12-15

- SCH-08: a single PDF of the whole schematic is always made and given to the user after the schematic review.
- SCH-15: sheet order is now cover, contents, block diagram, TOP LEVEL, functional sheets, connectors, revision history last (own sheet, no longer on the cover).
- New `projectctl.py sch-pdf`: puts the pages in that order (KiCad prints the root sheet first); also re-orders a PDF from any EDA tool. `collect-outputs --kicad-sch` uses it too. `scripts/schpdf.py`, 5 new tests.

## v1.75 — 2026-12-15

- LAY-30: designators must not sit under a part and must be closest to their own part; they are placed with the parts, before routing (LAY-35). New `projectctl.py check-silk <board.kicad_pcb>` finds such texts and gives a free position for each; `scripts/silkcheck.py`, 8 new tests. REV-21 and the review checklist use it.
- INT-60: three start modes: quick, balanced (default) and detailed.

## v1.74 — 2026-12-15

- New INT-60: quick or detailed start. Quick asks about 7 topics and shows the rest as one table of defaults; safety questions, gates and the placement check are never skipped.
- New SCH-17 and `projectctl.py pinmap`: firmware pin table and C header from a KiCad/Protel netlist or CSV; `scripts/pinmap.py`, 5 new tests.
- New VER-14: lessons learned in `Hardware-Library/catalog/lessons.csv`, searched by tag at the start of each stage. VER-09: guided first test when the boards arrive.
- LAY-34: 3D model search order with model sites and a datasheet check before anything is drawn.
- Added to existing questions: delivery date (INT-03), expansion (INT-06), sale and approvals (INT-08), firmware (INT-23), battery run time (INT-52).

## v1.73 — 2026-12-15

- HS-04: in RF / high-speed projects the AI offers a field simulation where a calculator is not enough, and installs openEMS and mcp-openems after the user's yes.
- `MCP-SETUP.md`: openEMS steps added; corrected: Windows has a ready package, no build from source.

## v1.72 — 2026-12-15

- New INT-59: package preferences asked with the assembly method (INT-18) before choosing parts: smallest passive size and allowed IC packages (leaded, QFN, LGA, BGA, THT), multiple choice with defaults; DFM-09 checks the BOM against them.
- SCH-10/12, REV-15: long straight wires, spacing and free room around many-pin parts, pins ordered by function, large symbols split into units; checked on a zoomed image.
- INT-26: block diagram content fixed (parts, voltage/current, interfaces, colors) and approved before the schematic; new template in `Project-README.md`.
- VER-08: simulation offered once for the blocks that need it, with a token-saving method; `MCP-SETUP.md` gained a Simulation section (ltspice-mcp, ngspice, mcp-openems, tools without MCP); a missing simulator is installed too, after the user's yes.

## v1.71 — 2026-12-02

- LAY-14: routing method asked with the placement OK (LAY-35): hybrid (default with an autorouter: critical nets by hand and locked, the rest by Freerouting or the EDA tool's own router; cloud routers only on request), all by the AI, or the user routes. After autorouting: cleanup, DRC, LAY-15/17/23, repour, REV-22; findings shown as images, the user chooses who fixes, only the bad part is re-routed.
- REV-22 covers autorouted nets; INT-54: tool versions (EDA, MCP, Freerouting) checked at every project start, updates only with the user's OK.
- New optional `projectctl.py autoroute <board.dsn>`: runs Freerouting headless on a Specctra DSN from any EDA tool, writes the SES and reports routed nets and vias; downloads nothing. Code in `scripts/autoroute.py`, 6 new tests.

## v1.70 — 2026-12-01

- New LAY-35: placement first, then routing. The AI asks the user's placement preference, places only, shows 2D top/bottom with ratsnest plus angled, top, bottom and side 3D images with a summary and its own marked suggestions, and starts routing only after the user's OK. DES-04, AGENTS.md, Designer agent and the flow diagram follow it.
- AI-02: show, then ask at every important step (images/files, summary, marked suggestions, continue after the user's OK); the user picks every important step (default), only the main checks or only the gates.

## v1.69 — 2026-11-30

- New optional `projectctl.py export-pnp`: reads the PnP export of any EDA tool (KiCad `.pos`/`.csv`, Altium, EasyEDA incl. UTF-16, OrCAD/Allegro, Eagle/Fusion `.mnt`/`.mnb`, generic CSV/TXT; mm/mil/inch), removes DNP parts with `--bom`, adds description and package, checks BOM against PnP and writes `_PnP.csv/.txt/.xlsx/.pdf` from the template.
- New optional `projectctl.py collect-outputs`: stores Gerber + drill (zipped, basic layer check), STEP, SCH/ASSY PDFs, fab note and 3D images from any EDA tool under the section 09 names; `--kicad-pcb`/`--kicad-sch` export them first with `kicad-cli`.
- XLSX outputs: the logo box stays an empty frame when no logo is given.
- Code in `scripts/release_export.py`, 9 new tests.

## v1.68 — 2026-11-30

- AI-11: commits, tags, PR and release texts carry only the user's own name and email; no `Co-Authored-By` or "Generated with" lines, no AI or bot accounts, so no AI shows up as a contributor. README and Manager agent note it.

## v1.67 — 2026-11-30

- New optional `projectctl.py export-bom`: checks a source BOM CSV, groups it (one row per MPN and DNP state, natural designator order, DNP last) and writes `_BOM.csv`, `_BOM_Supplier.csv` and, from the templates, `_BOM.xlsx`, `_BOM_Supplier.xlsx` and `_BOM.pdf` with the logo and header fields. `openpyxl`, `Pillow` and LibreOffice are optional: anything missing is skipped with a note, CSVs are always written. Refuses to overwrite without `--force`. Code in `scripts/bom_export.py`, 7 new tests.
- BOM template totals: total parts count fitted parts only; cost label shows the build quantity.
- Section 09: rows sorted by designator letter, then by the first designator number.

## v1.66 — 2026-11-30

- LAY-06: test points grouped by function in an easy-to-reach area, aligned in a row or grid with equal spacing (≥ 2.54 mm or fixture pitch), labelled with net names in the same reading direction, a GND point in every group. REV-21 checks it.

## v1.65 — 2026-11-30

- Excel templates rebuilt: bordered header block (logo box, title, project, code, revision, variant, date, document no, designed, checked, signature, company, build qty, currency), bordered table from row 10, number formats, totals row, A4 landscape print with file name and page footer.
- Section 09: copy and fill the templates, never rebuild them; delete unused rows; short supplier link text with hyperlink; short notes; CSV-to-template fallback when the AI cannot write XLSX.
- SCH-15: the cover 3D render is an angled view (about 30–40° tilt, 20–30° turn, perspective), not straight from the top; `_PCB-3D-iso.png` added to LAY-32.

## v1.64 — 2026-11-30

- SCH-15: every schematic starts with a Cover page (logo, project data, 3D render of the PCB placed after the PCB review and updated each revision, revision history), a Contents sheet and a TOP LEVEL block sheet; always present, also on small boards. Positions in the sheet template README.
- SCH-14: the user's logo/icon/symbol on every sheet. SCH-09: as few net names as possible, short, unique and meaningful. SCH-13: diff pairs also marked on TOP LEVEL and at sheet ports.
- REL-05: one design language in every project through the repository templates.

## v1.63 — 2026-11-30

- REL-05: every output carries the user's identity (logo/icon/symbol/signature, names, project code, revision, variant, date): schematic, PCB, drawings, BOM, Supplier BOM, PnP; CSV, Gerber and STEP in the file name.
- Excel is the main BOM, Supplier BOM and PnP file; CSV is the plain copy next to it. New templates `Manufacturing/templates/bom.xlsx`, `bom-supplier.xlsx`, `pnp.xlsx` with the logo box, header fields, tinted columns, formulas and print setup.

## v1.62 — 2026-11-30

- Section 09 BOM layout for BOM and Supplier BOM: header with the user's logo, icon, symbol or signature in the top left box; one row per unique part with grouped, naturally sorted designators; standard description (`CAP_CER_100nF_50V_X7R_10%_0402`); Manufacturer#1 / #2 columns plus lifecycle, stock, price, supplier, DNP, notes (AVI-11 columns for Aerospace); tinted manufacturer columns, alternating rows, `N/A` for no alternate, totals, PDF landscape with repeated header.

## v1.61 — 2026-11-30

- Supplier BOM is delivered as Excel (`_BOM_Supplier.xlsx`, with the title block) plus CSV.

## v1.60 — 2026-11-30

- Supplier BOM (`_BOM_Supplier.csv`) trimmed to what is shared: Designator, Manufacturer, MPN, Qty, plus Alternate Manufacturer and Alternate MPN only when a part has an alternate.

## v1.59 — 2026-11-30

- README (EN/TR): two new pictures, `docs/assets/layout-rules.svg` (avoid/do for trace width, routing, silkscreen, polygons) and `docs/assets/outputs.svg` (the manufacturing package and the shared title block).

## v1.58 — 2026-11-30

- LAY-15: a trace keeps its net-class width from pad to pad, also through vias and layer changes; any width change needs a recorded reason (pad neck-down, inner-layer current, per-layer impedance). LAY-29 and REV-22 check it, and DRC enforces it (min = max width per net class; KiCad example `Hardware-Library/drc-rules/hfa-netclass-width.kicad_dru`).
- PCB-19/20, LAY-30: designators in one style on one chosen side (default above, fixed fallback order) and the same rotation (0° default, 90° only where needed, never upside down); all other silk text (board name, code, signature, labels) reads the same way where space allows; with visible designators chosen, every designator is shown, hidden only with the user's OK; LEDs and buttons labelled with their real function from the schematic, optionally inverse contrast.
- PCB-27, GND-08: ask how dead copper is handled (remove by default, or keep stitched to GND); after every repour no unexplained voids, slivers or starved thermals. REV-21 checks silk style, LED labels and polygons.

## v1.57 — 2026-11-30

- KiCad title block `hfa-title-block.kicad_wks` made compact: 100 × 25 mm (was 120 × 38), 4 mm rows, 1.2 mm text, 2 mm title; logo at the right of the title row.

## v1.56 — 2026-11-30

- PnP is always delivered as CSV (checked) + `.txt` + XLSX + PDF with the same rows; XLSX and PDF carry the REL-05 title block.

## v1.55 — 2026-11-30

- The main BOM is always delivered as CSV (checked) + XLSX + PDF with the same rows. XLSX and PDF carry the REL-05 title block (logo/icon, project code, revision, variant, date, designer, checked by, signature); the XLSX also has price, stock and totals. The separate on-request detailed Excel BOM is merged into it.

## v1.54 — 2026-11-30

- PCB-06: first ask whether rounded corners are wanted and, if so, which radius; no fixed default radius is applied without the user's answer.

## v1.53 — 2026-11-30

- SCH-14 and REL-05: the user's name (INT-49) and logo/icon, signature or document number (INT-25, PCB-17) go into the title block of the schematic and every PDF/drawing output; never "AI".

## v1.52 — 2026-11-30

- INT-49 asks the user's name or nickname for Designer / Checked by; title blocks and documents never say "AI" (SCH-14, sheet template README).
- AI-12 and `project/project.gitignore`: when the user publishes their own project, the template files are ignored; a template clone is never pushed back to the template, a new repository is created with the user's OK.

## v1.51 — 2026-11-30

- PCB-26: ask for mechanical files (STEP, DWG/DXF, IGES, PDF drawing); outline, holes, cut-outs, keep-outs and height limits come from them, and the fit is checked in 3D before G1.

## v1.50 — 2026-11-30

- PCB-26: ask how the board is mounted (screws, standoffs, enclosure slot/snap-fit, DIN rail/card guide, board-to-board, adhesive/none). For screws: size and hole (M3 → Ø3.2 mm default), plated or not, holes placed by the AI (corners, ≥ 4 mm from edge, extra every ~100 mm), by the user or by the enclosure; keep-out around each hole. Multi-PCB stacking and rigid-flex bend/stiffener questions included. INT-19 points to it.

## v1.49 — 2026-11-30

- MGR-18: one-screen gate summary before G0, G0.5 and G1 (done, decisions, risks, next). G0 adds a block diagram and the key parts list before the schematic; G0.5 a board sketch; G1 board facts, review results, BOM cost/stock and the output files.
- INT-26: a block diagram is always drawn; `Project-README.md` has a Mermaid block diagram placeholder.

## v1.48 — 2026-11-27

- Section 01 table completed and re-checked against the JLCPCB and PCBWay capability pages: V-cut edge, via annular ring, PTH hole and ring, NPTH hole, hole-to-hole, via/PTH/NPTH to copper, pad to pad, solder mask expansion and dam, silkscreen line/height and silk-to-pad. Defaults stay a little above the limits.

## v1.47 — 2026-11-27

- REV-22: every PCB review includes a routing review by two independent reviewers, net by net; shared findings go to REWORK, disagreements are argued once with evidence, then the Manager (or the user, if design intent changes) decides. Both lists go into `REVIEW_LOG.md`.
- LAY-23: if the target pad or via is in line, route straight; every bend needs a reason.

## v1.46 — 2026-11-27

- LAY-22: the no-trace-between-pads limit is now 0402 or smaller (was 0603).

## v1.45 — 2026-11-27

- LAY-22: no other net between the pads of a 0603 or smaller part on the same layer.
- LAY-29: run the EDA track cleanup (no dangling, duplicate or looping segments, no extra branch to an already connected pad) and zoom over every part on each side before review.

## v1.44 — 2026-11-27

- New output `<prefix>_BOM_Supplier.csv`: a short BOM to share with the assembler or supplier (designators, quantities, part and alternate part with manufacturer); fitted parts only, no price, stock or internal notes.

## v1.43 — 2026-11-27

- REL-05: all output documents share one look (SCH-14 title block on every PDF page, same font and layout, same header in the Excel BOM) with the user's logo, company name, signature or document number if given. INT-25 asks for them.

## v1.42 — 2026-11-27

- INT-25 asks the language(s) of the manufacturing documents (default English).
- REL-05: render and check every output document and drawing layer; no text over text, parts, outlines, dimensions or marked areas. REV-06 includes it.

## v1.41 — 2026-11-27

- JLCPCB BOM only with LCSC/Asia sourcing; never in the Aerospace profile (no CoC/lot traceability).
- AVI-11: Aerospace BOM columns for FMECA: Distributor, CoC/Lot, Qualification (MIL/QML/AEC-Q, VID/SMD), FIT, MTBF, Rel. Source; real values only.
- AVI-12: check each IC's errata sheet for the used revision and record design-relevant items.

## v1.40 — 2026-11-27

- PnP is delivered as CSV plus a tab-separated `.txt` copy (many PCBA houses ask for it); the example project has both.
- Optional outputs: `<prefix>_BOM_JLC.csv` (JLCPCB format) and `<prefix>_BOM.xlsx` (price, stock, line and BOM totals, source and date). INT-25 asks for them; the CSV BOM stays the checked one.

## v1.39 — 2026-11-26

- LAY-34: a missing 3D model is reported to the user with three choices: user shares the STEP · AI draws it in an installed CAD tool · AI installs FreeCAD + a FreeCAD MCP (only with the user's OK).

## v1.38 — 2026-11-26

- PCB-23: minimum part-to-part gap per density (0.25 / 0.5 / 1.0 mm), courtyards never overlap.
- PCB-24: ask the parts-to-board-edge distance (default 3 mm without edge rails, 1 mm with rails/panel).
- PCB-25: ask via tenting (all / except chosen nets / per net class); via size per net class, power vias larger and optionally untented. DFM-04 follows it.
- LAY-30: silk-to-pad/mask/silk DRC checks set to error plus a top/bottom render; designators that do not fit are moved or follow PCB-20.
- LAY-34: every part, module and mechanical part has a 3D model; missing ones are drawn from datasheet dimensions. REV-21 for the Reviewer.

## v1.37 — 2026-11-26

- PCB-23: ask component density before layout: High · Medium (default) · Low. A size limit or enclosure sets it automatically and the user is told. LAY-13 follows it.

## v1.36 — 2026-11-26

- PCB-22: ask before layout whether parts go on one side (Top) or both sides; default one side. If both, which parts may go on the bottom. LAY-13 follows the answer.

## v1.35 — 2026-11-26

- INT-58: test point options are now explicit: No · Probe pads (1.5 × 1.5 mm default) · Pogo-pin fixture (≥ 1.0 mm pads, ≥ 2.54 mm spacing, one side, 2–3 tooling holes, pin type).

## v1.34 — 2026-11-26

- INT-58: ask early whether test points are wanted, on which nets and with which pad size (default 1.5 × 1.5 mm SMD; 1.0 mm on small boards; pogo fixtures ≥ 1.0 mm at ≥ 2.54 mm, one side). LAY-06 uses the answer.
- `Manufacturing/templates/README.md` shows example BOM and PnP tables (incl. manufacturer and alternate manufacturer, user-supplied module row).
- PnP: CSV is the checked format; `.txt` / `.pos` / `.xlsx` copies only on request (REL-03 table).

## v1.33 — 2026-11-26

- DFM-17: no NRND / Last Time Buy / EOL / Obsolete parts without the user's OK ("user approved" in the BOM); stock of several times the build quantity, ideally multi-source; whole BOM re-checked before G1.
- BOM template and example BOMs get `Lifecycle`, `Stock`, `Checked` columns; `check-bom` warns on a fitted part with no lifecycle or a risky lifecycle without approval. REV-20 for the Reviewer.

## v1.32 — 2026-11-26

- Simpler, strictly sequential flow: the parallel PCB prep rule from v1.31 is removed; PCB work starts only after the schematic and G0.5. The PCB notes rule is now SCH-16.
- LAY-33: on a schematic problem found during layout, go back to the schematic stage, fix it and tell the user what changed and why; show it for their OK if they chose the SCH-08 check; re-review, then continue the PCB.

## v1.31 — 2026-11-26

- SCH-16: netlist-free PCB prep (outline, holes, connector positions, stack-up/impedance, footprints, G0.5 questions) may run while the schematic is finished; no placement or routing before G0.5.
- SCH-17: the schematic ends with short PCB notes in `Project-README.md` (critical loops, grouped parts, diff pairs, hot parts, analog, connectors, test points); the PCB review checks the layout against them.
- LAY-33: schematic change during layout: change and record it, inform the user (show and wait for OK if they chose the SCH-08 check), schematic re-review of the changed area, update the PCB and continue; G0.5 again only if PCB inputs change.
- DES-16, REV-19, role files, workflow charts and both READMEs updated. One Designer still owns schematic and PCB (no hand-off loss, fewer tokens).

## v1.30 — 2026-11-26

Full repo review fixes.

- projectctl: records always store design file hashes too, so a record made with git is still checked when git is missing later (ZIP download, `.git` removed, untrusted drive); a commit-only record without git now reports "cannot verify" instead of passing. Hashing is the same on Windows, macOS and Linux (case-insensitive patterns, NFC names), skips Altium previews/`.PrjPcbStructure` and KiCad `#auto_saved_files#`, and never crashes on odd file names. File errors give a clean message (exit 2). Deliverables work with dotted revisions (`R1.2`); BOM Qty accepts only ASCII digits; duplicate manifest lines are rejected; `next` validates the revision folder; git runs with `core.fsmonitor=false`.
- `.gitattributes`: files under any `Manufacturing/` folder keep their exact bytes, so `MANIFEST.sha256` matches on every computer.
- CI: Python 3.13 added; a no-git end-to-end step checks that a design change is detected. No-git tests now run even when git is not installed (72 tests).
- Docs: first-question order kept in one place (`rules/00-intake.md`) and referenced elsewhere (shorter AGENTS.md and Manager.md); stale rule ranges and question order in READMEs fixed; profile name "Aerospace" everywhere (section 08 stays "Aviation rules"); "DNP in the BOM, omitted from the PnP" for user-supplied parts; commit notes point to AI-11; INT-56 refers to INT-18 for assembly; SCH-06 refers to DIF-09.
- New role duties: MGR-17 (INT-53…57, AI-11), DES-12…15 (readable schematics and sheets, diff pairs, user-supplied parts and alternates, silkscreen). Reading set, templates (review checklist, Project-README, assembly drawing, schematic outputs, BOM convention) and repository layout updated.

## v1.29 — 2026-11-26

- Works without git: in a plain local folder, approvals and reviews store SHA-256 hashes of the schematic files and of all design files under `Hardware/` (new optional record fields `schematic_sha256`, `design_sha256`). A later design change closes the gate as with git; EDA backups, locks and local settings are ignored.
- AI-11: the AI never commits, pushes, runs `git init` or changes branches on its own; it asks before any commit and pushes only when the user asks. `projectctl.py` never commits or pushes. AGENTS.md updated.
- Tests: the git binding tests also run without git (67 tests).

## v1.28 — 2026-11-26

- Cross-platform: CI now runs on Linux, Windows and macOS. Scripts always print UTF-8 (Turkish or other non-ASCII project names work on any console, also when piped).
- READMEs: per-OS Python table (`python` / `python3` / `py`) and an OS badge. AGENTS.md tells the AI to use the user's OS syntax and `python3` when `python` is missing.
- GitHub language stats now count Markdown (the rules), not only Python.

## v1.27 — 2026-11-26

- READMEs: banner and workflow images (`docs/assets/`, English and Turkish), badges, an "At a glance" table, team, first-question and sheet-order diagrams, a review depth table and colored workflow chart. No rule changes.

## v1.26 — 2026-11-26

- SCH-14: standard schematic sheet: A4 landscape, one template for all sheets, full title block (name, code, revision, variant, sheet name, sheet x/y, date, designer, reviewer), EDA default styles.
- SCH-15: fixed sheet order: cover (block diagram, revision history, notes) → power input → regulators → MCU → interfaces/RF/sensors → connectors, mechanical, test points; one block per sheet.
- New `Hardware-Library/sheet-templates/` with a KiCad drawing sheet (`hfa-title-block.kicad_wks`) and field mapping for KiCad and Altium. Not yet opened in every KiCad version; fix in `pl_editor` if needed.
- REV-18: the Reviewer checks template, title block and sheet order. Role files and both READMEs updated.

## v1.25 — 2026-11-26

- SCH-13: differential pairs are visible in the schematic: drawn side by side, series parts as matching pairs, and a note with interface and impedance (e.g. "USB D+/D− · 90 Ω diff").
- DIF-09: pair net names the EDA recognizes (KiCad `+`/`-` or `P`/`N`, Altium diff pair directive); checked after netlist import.
- DIF-10: route with the EDA's diff pair router, constant width/spacing, symmetric vias with GND return via, no stubs, local length tuning.
- DIF-11 and REV-17: a pair table (impedance, width/spacing, length difference) as review evidence, checked by the Reviewer. Role files and both READMEs updated.

## v1.24 — 2026-11-26

- INT-56: ask the user's country/region and where the board is assembled (PCBA house or by hand).
- INT-57: for a ready module, header module or part the PCBA house does not stock, ask where the user buys it, check local availability when possible, offer socket/header vs. castellated mounting, and get the exact product (clones often differ in pinout, pitch or row spacing).
- DFM-16: user-supplied parts are marked in the BOM (supplier, USER-SUPPLIED note), DNP in the PCBA BOM/PnP, shown in the assembly drawing; the footprint follows the exact product.
- REV-16: the Reviewer checks user-supplied parts. Designer/Reviewer role files and both READMEs updated.

## v1.23 — 2026-11-26

- Schematic readability rules SCH-09…12: real wires inside blocks and few net labels (harness/global labels only when needed), power symbols for supplies, left-to-right flow and grouped blocks on grid with junction dots, no overlapping text, and an AI self-check after each drawing step (PNG review, ERC, short net list).
- REV-15: the Reviewer returns REWORK when the schematic is hard for a human to read. The SCH-08 user check now includes the net list. Designer/Reviewer role files and both READMEs updated.

## v1.22 — 2026-11-26

- AI-10: the project stays in one conversation. The AI never asks the user to open a new session or chat. Roles run as in-session subagents, or the main session does the Designer work; for the independent review the AI asks the user how it should be done.
- MCP tools that load only at client start: set them up at project start and resume the same conversation after a restart (INT-54, MCP-SETUP.md).
- AGENTS.md, Hardware-Roles.md (CTX-15, review depth), agents/README.md, Manager.md and both READMEs updated.

## v1.21 — 2026-11-26

- SCH-08 (optional): after the schematic review PASS the AI asks "The schematic is done. Do you want to check it?" On no it notes it and continues. On yes the Designer exports a draft schematic PDF and per-sheet PNGs to `Review/<rev>/`, shows them in the chat and asks the user to open the schematic in the EDA tool; the user's OK or skip goes into the G0.5 evidence. Skipping never skips the G0.5 / G1 approval.
- LAY-32 (optional): the same for the PCB before G1, with PDF, 3D top/bottom and layer images.
- DES-11, workflow charts, AGENTS.md, role files and `next` messages updated; `Review/` is git-ignored.

## v1.20 — 2026-11-26

- INT-19 moved right after the project purpose and made explicit: maximum envelope L × W × H in mm including connectors, mating cables and the tallest part, or "as small as possible" / "no limit"; shape, mounting holes and enclosure STEP.
- INT-20: "Do you have a target layer count, or shall I choose (2, 4, 6, 8 …)?" The AI picks the lowest suitable count and gives a one-line reason; PCB-09 confirms it at G0.5.

## v1.19 — 2026-11-26

- INT-55: the AI no longer proposes projects on its own. It asks in one question "What would you like to build? Or shall I suggest some ideas?"; only if the user wants ideas does it suggest 3–5, based on the user's earlier projects in the repo and stated interests (no searching other files without permission). The user always picks.

## v1.18 — 2026-11-26

- EDA question moved to the start (INT-04, right after project identity).
- INT-54: the AI offers to set up the matching MCP server (KiCad, Altium, EasyEDA), asks the scope (this project only or all projects), installs only after the user's yes and verifies the connection.
- New `MCP-SETUP.md` (per EDA and AI client, Reviewer read-only entry) and `examples/mcp/kicad.mcp.example.json`.
- `.gitignore` ignores local `.mcp.json` and `.cursor/mcp.json`; `llms.txt` no longer says the template is in Turkish.

## v1.17 — 2026-11-26

- Workflow charts (README.md, README.tr.md, Hardware-Roles.md): added the rare return path from the PCB review and the manufacturing review to the schematic (dashed arrows). The note says what is redone: schematic review, PCB update and review, G1.

## v1.16 — 2026-11-25

- Review depth (INT-53): the user picks Light, Medium (default) or High at the start; recorded with `projectctl.py set review_depth`. Risky boards (Aerospace, RF, battery, above SELV) need at least Medium.
- High uses two independent Reviewers (VER-13): clean context, preferably different models; `review schematic|pcb ... --second --by <name>` records Reviewer 2. Layout and G1 are blocked until both PASS records exist with different reviewer names.
- `next` asks for the review depth before G0 and names the second-review steps; `status` shows the depth.
- Roles, AGENTS.md, project/README.md and both READMEs updated; 4 new tests (58 total).

## v1.15 — 2026-11-25

- All rule, role, template and example files translated to English for the public repo. `README.tr.md` stays as the Turkish overview.
- Example BOM notes, workflow state and Codex agent instructions in English; example manifest and its review hash regenerated.
- `check_repo.py` reads the `**Version**` rows; the BOM warning now names the `no alternate` note (`muadil yok` is still accepted).

## v1.14 — 2026-11-25

Fixed the findings of two independent reviews and one external AI review.

**projectctl (security and correctness)**
- New design files not yet added to Git also count as changes.
- The `commit` field must be hex (it cannot be passed to git as an option).
- The default git root is now the state file's project (a project in another folder looks at the right repo).
- `review ... PASS` and `approve G1` are rejected until the design is committed.
- `review manufacturing PASS` requires a valid manifest and stores its hash; if the manifest changes later, `check-release` requires a new review.
- Deliverables: `deliverables` command and field; every output must be present at release. `check-bom` fails at release if there is no BOM.
- `next` command: the next missing step, who does it, and the exact command.
- BOM/PnP: header whitespace, blank lines, real line numbers, `R1-R3` ranges, `nan`/`inf` rejection, clear errors for semicolon and non-UTF-8 CSV, case-insensitive file lookup.
- Manifest: corrupt files and `../` entries give a clean error; `Thumbs.db`, `desktop.ini`, `.DS_Store` are ignored.
- A `*.OutJob` change does not count as a design change. Options such as `--state` can also be written before the subcommand. Input file errors are reported separately as `INPUT ERROR`.
- 13 new tests (54 total).

**check_repo**
- Rule ranges in the index are compared with the actual rules; rules marked `[x]` are counted; prefixes are derived from defined rules; the link check handles code blocks, `%20` and root-relative links correctly; non-UTF-8 CSV gives a clean error; the version lines of both READMEs are checked.

**Rules and docs**
- Fixed commands in the docs (`--revision R01`); `project/README.md` has the full command sequence from G0 to release.
- Release order clarified (REL-04): the Designer writes the manifest, the Manager records the PASS, then `check-release`.
- Finding IDs are `F-001` (so they are not confused with rule ID `REV-01`).
- Index: INT-52, battery trigger wording, "Reading set by stage" table; section 07 once in the first session.
- AI-09: stop conditions (voltage above mains/SELV, multi-cell lithium, medical, DAL A/B) require human engineer approval.
- Question order in one place; INT-49 also records `project_name`; deferred board decisions by G0.5 at the latest.
- 3W rule clarified (3W center-to-center, ≥ 2W edge-to-edge). G0.5 added to the Roles workflow diagram. REL-02: which approvals stay valid in a new revision.
- Last-checked date on `rules/01` limits; smaller Manager reading set; web chat flow and `next` in AGENTS.

**Example project**
- R4 is now a fitted series bridge (the LED did not light while it was DNP); R3 = 1.5 kΩ (~2 mA); removed the wrong alternate part for the green LED ("no alternate"); added a real DNP option (C1); added `REVIEW_LOG.md` and deliverables.

**README**
- The main `README.md` is now English; the Turkish version is `README.tr.md`. Repo name updated to `hardware-for-anything`.

## v1.13 — 2026-11-25

**Use with AI and tokens**
- `Hardware-Rules.md` is now an index; the rules are split into 11 section files under `rules/` (content and rule IDs unchanged). The AI reads only the relevant section.
- `AGENTS.md`: "AI starting from the repo link" section (what to read, own copy, web chat without file access, first questions).
- Added `llms.txt`; English summary at the top of the README and a "Starting from the repo link in an AI chat" section.

**projectctl**
- Commit binding: `approve`/`review` records the git commit; if design files change after a review, `check-export`/`check-release` stop (schematic review looks only at schematic files).
- `check-bom`: BOM/PnP designator match, Qty, DNP, MPN; warning if an alternate part is missing. `check-release` also runs it.
- File name check extended to subfolders (contents of prefixed folders are free); `templates` is forbidden as a revision name. 7 new tests (41 total).
- `scripts/check_repo.py`: rule ID collisions, undefined references, broken links, version lines, CSV columns.

**Rules and templates**
- Section 10 (BAT-01…08): battery and charging, conditional; triggered by INT-52.
- `Manufacturing/templates/`: `bring-up-checklist.md`, `review-checklist.md`.
- `examples/DR00001-usb-c-led/`: filled example project (two variants, BOM/PnP, manifest); CI checks it end to end.

**Repo**
- CI: `check_repo.py` and example project steps.
- `CONTRIBUTING.md`, issue and PR templates; Git LFS note in `.gitattributes` and the README.

## v1.12 — 2026-11-25

**Project identity and outputs**
- INT-49/50: The first task asks for the project name, code, revision and variant; outputs are named with the `<code>-<rev>` or `<code>-<letter>V-<rev>` prefix (e.g. `DR00627-R01`, `DR00627-AV-R01`).
- `projectctl.py`: `project_code` field (compatible with old state files), `name [--variant X]` command; `check-export` requires a project code, `check-release` checks that root file names start with the project code. 7 new tests (34 total).
- Section 09 (REL-01…04): revision/variant distinction, "what changed, and why?" record at a revision change, output set and names.
- Added `REVISION-HISTORY.md` and `Manufacturing/templates/`: `bom.csv`, `pnp.csv`, `schematic-outputs.md`, `assembly-drawing.md` (Draftsman-style `_ASSY.pdf`), `fab-notes.md`.

**Rules**
- INT-51: "Decide later" option for non-critical questions; a deferred decision is asked again at the relevant gate, with a safe default if there is no answer.
- PCB-17…21: questions on logo/icon, board code (silk/copper, side, date), connector label, designator (shown/hidden, size, position), signature/easter egg.
- LAY-30/31: Silkscreen without overlaps on each side; applying the marking decisions.
- DFM-14: At least 1 drop-in alternate part for each component where possible. DFM-15: Common footprint layer map (KiCad KLC, Altium fixed mechanical map).
- Roles: MGR-15/16, REV-13 (Reviewer is read-only in MCP), REV-14 (output set check).

**MCP and Git**
- README: KiCAD-MCP-Server and altium-mcp usage notes.
- `.gitignore`: KiCad `fp-info-cache`, MCP `logs/`, Freerouting `*.dsn/*.ses`, Altium preview/log/output folders.
- `.gitattributes`: Altium design files `binary`, `.PrjPcb`/`.OutJob` CRLF, EasyEDA `.epro` binary.

## v1.11.1 — 2026-11-25

- `README.md`: Added REWORK loops for the schematic and manufacturing checks to the workflow diagram; explained the G1 re-approval rule.

## v1.11 — 2026-11-25

**Rules (`Hardware-Rules.md`)**
- INT-48: Added design target choice (Cost first / Balanced / Performance first). For aerospace/military projects with no cost target, the default is Performance. DFM-00, DFM-10, INT-16, the section 03 note and header priority are tied to this target; updated `Project-README.md`, `AGENTS.md`, MGR-14 and `agents/Manager.md`.

## v1.10 — 2026-11-25

**Rules (`Hardware-Rules.md`)**
- Section 04 split into subsections: General, Layout, Routing, SI / PI.
- Added SCH-03…SCH-07 schematic rules: power tree and rail filters (PI), per-pin decoupling, SI preparation (series termination, I²C pull-up, low-capacitance ESD, strapping pins), marking constraints in the schematic, 0 Ω / DNP option footprint.
- DFM-00: Unless specially requested, JLCPCB/PCBWay standard capability and stack-up are the baseline.
- Added LAY-08…LAY-13 layout rules: datasheet/app note reference layout, placement order, input protection, switching regulator loop, crystal, thermal, alignment and access.
- Added LAY-14…LAY-24 routing rules: routing order, net class and IPC-2152, layer usage, split plane and return via, clock/3W, analog GND, power distribution and Kelvin, high voltage, pad entry/teardrop/acid trap, shortest and most direct path (meandering traces forbidden, fix the placement first), user-approved free-angle/organic routing.
- Added LAY-25…LAY-29 SI/PI rules: decoupling loop, critical length (`tr × 2.5 cm`), impedance matching, length/delay matching, final check.
- `README.md`: Added a "Layout and routing" section.

## v1.9 — 2026-11-25

**Rules (`Hardware-Rules.md`)**
- INT-47: Added quality profile choice: Hobby / Industrial / Aerospace.
- Section 05: RF rules made optional and tiered by band (RF-A < 1 GHz, RF-B 1–6 GHz, RF-C > 6 GHz; RF-01…RF-09). Without RF, the section is N/A.
- Section 08: Added the Aerospace/Avionics conditional profile (AVI-01…AVI-10: standards, IPC Class 3, derating, components, power input, EMC, environment, traceability, analyses).
- GND-05/GND-06/LAY-05: Added RF, high-current and exposed pad exceptions.

**Roles and templates**
- `Hardware-Roles.md`: MGR-14 (profile question), MGR-09 and REV-11 updated.
- `AGENTS.md`, `agents/*.md`, `Project-README.md`: Added profile, RF band and Aerospace fields.
- `components.csv`: Added `temp_range`, `lifecycle`, `qualification`, `alternates`, `msl`, `rohs` columns.

**Tools**
- `projectctl.py`: `set`, `approve`, `revoke`, `review`, `block`, `unblock` record commands; `recorded_on` / `recorded_by` fields.
- `projectctl.py manifest`: SHA-256 manifest for manufacturing outputs; `check-release` verifies the manifest.
- GitHub Actions CI (Ubuntu + Windows, Python 3.10/3.12), MIT license.

## v1.8

- First published template.
