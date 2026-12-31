# Sheet templates

Standard schematic sheet layout for every project (SCH-14).

## KiCad

File: [hfa-title-block.kicad_wks](hfa-title-block.kicad_wks), the drawing sheet with border and title block.

1. Copy it into the project folder under `Hardware/`.
2. Schematic Editor → File → Page Settings → Drawing sheet → pick the file. Paper: A4 landscape (A3 for crowded sheets).
3. Fill the title block fields (Page Settings, "apply to all sheets"):

| Field | Value |
| :--- | :--- |
| Title | project name (`project_name`) |
| Revision | design revision (`design_revision`), e.g. `R01` |
| Issue date | date of this revision |
| Company | company or owner (optional) |
| Comment 1 | project code (`project_code`), e.g. `DR00627` |
| Comment 2 | variant letter, or `—` |
| Comment 3 | designer: the user's name or nickname (INT-49), never "AI" |
| Comment 4 | checked by: the user's name, or the reviewer name the user gives |

Sheet name and "Sheet x/y" fill themselves. The title block is compact: 100 × 25 mm, 4 mm rows, 1.2 mm text (title 2 mm); the logo goes at the right of the title row.

Written to the KiCad 7+ drawing sheet format and not yet opened in every KiCad version. If KiCad reports an error or the layout looks wrong, fix it in the Drawing Sheet Editor (`pl_editor`) and save it back here.

## Cover, Contents, Block diagram, TOP LEVEL and Revision history (SCH-15)

The same title block is on every sheet. These sheets look the same in every project (A4 landscape, positions from the top left inside the border, 277 × 190 mm):

| Sheet | Content and position |
| :--- | :--- |
| Cover | Logo/icon box 40 × 25 mm at 5,5 · project name 8 mm bold centered at y 45 · `code  Rev  Variant` 4 mm at y 57 · company and date 3 mm at y 65 · 3D render box 160 × 85 mm centered, y 75–160 (angled 3D render after the PCB review, SCH-15) |
| Contents | Table: sheet no · sheet name · content, 2.5 mm text; general notes under it |
| Block diagram | Made by `projectctl.py block-diagram Hardware/block-diagram.json --kicad Hardware/block-diagram.kicad_sch` (INT-26); do not edit by hand |
| Control diagrams (optional) | Made by `projectctl.py control-diagram Hardware/control-diagram.json --kicad Hardware/` from [control-diagram.example.json](control-diagram.example.json): `loops` → [control loops](../../docs/assets/control-loops-example.svg), `flow` → [flow chart](../../docs/assets/control-flow-example.svg), `rf` → [RF signal chain](../../docs/assets/rf-chain-example.svg). Only the keys given are drawn; do not edit by hand |
| TOP LEVEL | One sheet symbol (block) per functional sheet, power flowing left to right, interface nets named on the links |
| Revision history (last sheet) | Table: revision · date · what changed · why · approved by, 2.5 mm text, newest first; short lines, details stay in `REVISION-HISTORY.md`; a second sheet when full |

KiCad page numbers: Cover 1, Contents 2, Block diagram 3, TOP LEVEL (root) 4, then the functional sheets, Revision history last. KiCad's own PDF starts with the root sheet anyway; `projectctl.py sch-pdf` puts the pages in number order.

## Block diagram style (INT-26)

Input: [block-diagram.example.json](block-diagram.example.json). The style is fixed in `scripts/blockdiagram.py`, the same in every project:

- POWER band: source → protection/charger → regulators → rails with max current. SYSTEM band: main IC in the middle, blocks beside it, connectors outside.
- Colors: power red · control blue · communication green · RF purple · sensor/analog yellow · memory gray · electromechanical teal · connector white with a black bar. Legend always at the bottom.
- `kind` sets the color, `rails` the supply tags, `side` (`left`/`right`, optional) the place; signal `type` is `bus`, `control`, `analog` or `rf`, with `"both": true/false` for the arrow direction.

## Colors and font (SCH-11, SCH-14)

[hfa-colors.json](hfa-colors.json) is the KiCad color theme for every project. `sch-pdf` uses it without touching your KiCad settings. To see the same colors in the editor, copy it to `%APPDATA%\kicad\<version>\colors\` (Linux `~/.config/kicad/<version>/colors/`, macOS `~/Library/Preferences/kicad/<version>/colors/`), then Preferences → Schematic Editor → Colors → "HFA Standard".

| Wire | Net name | Sheet port | Global label | Part, pin, reference | Value, pin number | Note | No connect |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| `#15803D` | `#1D4ED8` | `#C2410C` | `#7C3AED` | `#1F2937` | `#5B6572` | `#0E7490` | `#B42318` |

**Font standard** (the same in every project; never a decorative, condensed or system-only font such as Impact):

| Where | Font | Size |
| :-- | :-- | :-- |
| Schematic: references, values, net names, notes | the EDA's own standard font (KiCad: default stroke font, no font name set) | 1.27 mm |
| Board designators and Fab/Assembly text (LAY-30) | the EDA's own stroke font, not bold, not italic | 0.8 × 0.8 mm, line 0.15 mm (PCB-20) |
| Board function labels: LED, button, connector, rail, board name (LAY-30) | the EDA's own stroke font, bold, inverted (filled box, text cut out) | 1.0 mm high × 0.75 mm wide, line 0.2 mm (KiCad: `(size 1 0.75)`, height first) |
| Drawn outputs: block and control diagram, plots, previews | Arial (if missing: DejaVu Sans, Liberation Sans) | set by the helper |
| XLSX and other documents (REL-05) | the font of the repository template | as in the template |

`check-sch` and `check-silk` report another font or size.

## Functional IC symbols (SCH-18)

Input: [symbols.example.json](symbols.example.json) (buck, CAN transceiver, load switch; examples, not real parts). Grid 1 unit = 2.54 mm, x to the right, y down from the top left corner of the body.

- Pins per side: `[position, "number", "name", "type"]`. `inside`: `box` (with `text`, `size`), `nmos`, `pmos`, `diode`, `zener`, `res`, `cap`, `switch`, `amp`, `buffer`, `inverter`; `at` is the center, `flip` mirrors it.
- `links` join pin names and ports: `HS.d`, `EA.out`, `CTRL.l4` (box, left side, row 4; also `r`, `t`, `b`). Straight, or with `"hv"`, `"vh"` or the column of the vertical piece.
- Crossing lines, long texts and overlaps are refused with a hint.

## Altium Designer

Use a sheet template with the same fields: `Title`, `Revision`, `Date`, `DocumentNumber` (project code), `Variant`, `DrawnBy`, `CheckedBy`, `SheetNumber`/`SheetTotal`. Set them in Project Options → Parameters so every sheet shows the same values.

## Other EDA

Same fields (SCH-14), the same sheet order and the same Cover, Contents, Block diagram, TOP LEVEL and Revision history sheets (SCH-15). If the tool has no template, write the fields as text in the bottom right corner.

**Cover 3D render (SCH-15):** KiCad 9+: `kicad-cli pcb render --side top --rotate "-35,0,25" --perspective --quality high`, or the 3D viewer.
