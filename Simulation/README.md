# Simulation

One folder per simulated or measured block (VER-08, RF-09): `Simulation/<block>/`.

| File | Content |
| :--- | :--- |
| Netlist or model (`.cir`, `.asc`, openEMS script) | What was run; the source of every model |
| Result (`.s1p`, `.s2p`, exported table) | Raw result, unchanged |
| `<prefix>_SIM-<name>.svg/.png` | Picture with the limits and PASS/FAIL, made by `projectctl.py sparam` or `sim-plot` |

Name each case in the file name (`nominal`, `hot-low-vin` …). Measured files from bring-up go here too, named `measured`.
