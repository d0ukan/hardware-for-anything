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

## Cover, Contents and TOP LEVEL (SCH-15)

The same title block is on every sheet. The first three sheets look the same in every project (A4 landscape, positions from the top left inside the border, 277 × 190 mm):

| Sheet | Content and position |
| :--- | :--- |
| Cover | Logo/icon box 40 × 25 mm at 5,5 · project name 8 mm bold centered at y 45 · `code  Rev  Variant` 4 mm at y 57 · company and date 3 mm at y 65 · 3D render box 160 × 85 mm centered, y 75–160 (angled 3D render after the PCB review, SCH-15) · revision history table bottom left |
| Contents | Table: sheet no · sheet name · content, 2.5 mm text; general notes under it |
| TOP LEVEL | One sheet symbol (block) per functional sheet, power flowing left to right, interface nets named on the links |

## Altium Designer

Use a sheet template with the same fields: `Title`, `Revision`, `Date`, `DocumentNumber` (project code), `Variant`, `DrawnBy`, `CheckedBy`, `SheetNumber`/`SheetTotal`. Set them in Project Options → Parameters so every sheet shows the same values.

## Other EDA

Same fields (SCH-14), the same sheet order and the same Cover, Contents and TOP LEVEL sheets (SCH-15). If the tool has no template, write the fields as text in the bottom right corner.
