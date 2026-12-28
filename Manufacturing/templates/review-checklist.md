# <prefix> — Stage review checklist (Reviewer)

Short checklist; details are in the relevant `rules/` section. Write findings in the `REVIEW_LOG.md` format and report the result as PASS / REWORK / BLOCKED. Apply the recorded review depth (VER-13).

## Schematic (rules/04, SCH)
- [ ] Pinout and footprint match the datasheet (SCH-02, VER-01)
- [ ] Power tree, decoupling, filters (SCH-03, SCH-04)
- [ ] Termination, pull-ups, ESD, strapping pins (SCH-05)
- [ ] Constraints and differential pairs marked (SCH-06); DNP/0 Ω options marked (SCH-07)
- [ ] ERC clean or exceptions justified (VER-02)
- [ ] Readable drawing (REV-15); sheet template, title block, sheet order (REV-18)
- [ ] Differential pairs shown and named as pairs (SCH-13, DIF-09)
- [ ] User-supplied parts match the exact product (REV-16)

## PCB (rules/02, 04, 05)
- [ ] G0.5 decisions applied (outline, stack-up, ring, silkscreen PCB-17…21)
- [ ] Layout: reference layout, input protection, switching loop, crystal (LAY-08…13)
- [ ] Routing: shortest path, no split planes, power/HV rules (LAY-14…24)
- [ ] SI/PI: decoupling loop, impedance, length/delay matching (LAY-25…29, DIF/HS/RF)
- [ ] Pairs routed coupled; pair table matches the board (REV-17)
- [ ] Silkscreen without overlaps, no text under a part or next to the wrong part, `check-silk` run (LAY-30); DRC clean (VER-02)

## EMC (only if INT-08 names EMC or the board is sold)
- [ ] Every connector: protection and filter right at the entry, before anything else (LAY-09, AVI-06 where it applies)
- [ ] Switching loops smallest, switch node small, no sensitive trace near it (LAY-10)
- [ ] Clocks and fast edges short, series resistor position at the driver, away from the board edge and connectors (SCH-05, LAY-18)
- [ ] No signal over a split or gap of its plane; return via at each layer change (LAY-17, `check-length`)
- [ ] One continuous GND; chassis and cable shield connection as approved (GND-04, GND-08)
- [ ] Crystal with its capacitors at the pin, nothing routed under it (LAY-11)
- [ ] Decoupling at every supply pin (LAY-25, `check-place`); filtered analog, PLL and RF rails (SCH-03)
- [ ] Free copper is tied to GND with vias, no floating islands (GND-05, GND-08)
- [ ] A lab measures; none of this proves compliance (INT-08)

## Manufacturing (rules/09)
- [ ] File names match the prefix, each variant has its own BOM/PnP (REL-03)
- [ ] `projectctl.py check-bom` clean; alternate parts checked (DFM-14); user-supplied parts DNP in BOM, not in PnP (DFM-16)
- [ ] Gerber/drill layers and board outline correct (VER-04); `_ASSY.pdf` and fab note present
- [ ] The `MANIFEST.sha256` written by the Designer matches the reviewed files; the Manager records the PASS, then `check-release` runs (REL-04)
