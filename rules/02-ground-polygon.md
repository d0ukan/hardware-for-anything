<!-- Part of Hardware-Rules.md (index). Rule IDs are global. -->
## 02 · Chassis, Ground & Polygon

- [ ] **GND-01** — Only if CHASSIS_GND ring use was explicitly approved in section 00B, create a CHASSIS_GND copper ring at least **1.50 mm** wide around the board edge on all applicable copper layers. **The ring goes all the way round:** it follows the outline through every corner and notch. At an edge connector it runs up to the connector and joins its shell and mounting pads when they are on the chassis net, so the shell carries the ring across. It is open only at an antenna keepout or an isolation gap the user approved; write each opening and its reason in `Project-README.md`. KiCad: `projectctl.py check-netlist` names every opening of 5 mm or more. If the user does not want it, this item and GND-02/GND-03 are N/A.
- [ ] **GND-02** — When the CHASSIS_GND ring is used, connect the rings with stitching vias of **0.80 mm** drill diameter at **3.00 mm** spacing, along the whole ring and on every piece of it. A ring without its vias is not finished: KiCad: `projectctl.py check-netlist` reports ring copper with no via within 6 mm (LAY-29); look at the top and bottom render as well.
- [ ] **GND-03** — When the CHASSIS_GND ring is used, keep the ring on the top and bottom layers free of solder mask. Preserve PCB edge clearances and a suitable surface finish. **It looks like a frame:** one width all the way round, bare plated metal (ENIG recommended, so it stays bright and contacts the enclosure), the vias of GND-02 in one centred, evenly spaced row, corners following the outline, and the mounting holes inside the ring and joined to it. No silkscreen on the ring.
- [ ] **GND-04** — Treat the CHASSIS_GND and circuit GND nets separately. Apply the connection or isolation architecture approved in section 00. If isolation is required, maintain the project-approved clearance and creepage values on all relevant layers and connections. Do not merge the nets without user approval.
- [ ] **GND-05** — Fill suitable free copper areas on all layers with the relevant GND polygons. Preserve isolated nets, dedicated power layers and required clearances to other nets. Polygon gap and via fence next to RF or controlled-impedance lines follow section 05; do not leave an uncalculated pour next to the line, and do not pour copper into the antenna keepout area.
- [ ] **GND-06** — Use **Thermal Relief** on component pads connected to the GND polygon to ease soldering and assembly. **Exception:** RF component GND pads, high-current pads and exposed/thermal pads use Direct Connect (section 05 RF-05, LAY-02); verify the solderability of these pads separately for the assembly method.
- [ ] **GND-07** — Use **Direct Connect** for GND via connections to polygons and planes; do not apply Thermal Relief to vias.
- [ ] **GND-08** — Do not interrupt GND return paths. Handle islands as chosen at PCB-27 (default: remove; a kept island is stitched to GND with vias). After every repour look at each layer: no unexplained voids or gaps, no slivers or necks narrower than the polygon minimum width, no cut-off GND under a signal, no starved thermal (fewer than 2 spokes), and no ragged, wavy or stepped outline (LAY-20, `check-route`). Fix with via/trace moves, stitching vias or polygon priority, not by ignoring it.

### Polygon connection summary

| Element | Connection type |
| :--- | :--- |
| Component GND pad | Thermal Relief |
| RF / high-current / exposed pad | Direct Connect |
| GND via | Direct Connect |
| CHASSIS_GND stitching via | Direct Connect |
