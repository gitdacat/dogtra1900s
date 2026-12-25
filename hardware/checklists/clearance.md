# Clearance checklist (4-layer, 1.6 mm, 1 oz outer, JLCPCB / PCBWay)

Applies alongside component-specific footprint clearances. Because this board is low-voltage (3.3 V / 5 V only), high-voltage creepage/clearance rules do not apply. The checklist index is [`INDEX.md`](INDEX.md). Layout checks that use these targets are in [`drc-and-layout.md`](drc-and-layout.md). Where a check is a judgment rather than a numeric rule, record pass, fix, or accept-risk against the stated goal.

Refer to modules and component roles, not board-specific reference labels. The IF discriminator bypass jumper is Variant A only. `LIM_IN` and the quadrature tank (`QUAD`) are on Variants A and B only.

## Fabrication (both fabs, no surcharge)

- [ ] Trace width & copper-to-copper spacing: >= 0.15 mm (6 mil) — safe cost-saving floor for both (JLCPCB 4L 1 oz limit: 0.09 mm; PCBWay limit: 0.10 mm, recommends >= 0.15 mm)
- [ ] Copper / pad / zone to board edge: >= 0.30 mm (more for V-cut panelized edges)
- [ ] Plated drill diameter: >= 0.30 mm (avoids PCBWay extra charge for drills < 0.30 mm)
- [ ] Via annular ring: >= 0.15 mm (6 mil) — e.g. 0.60 mm via / 0.30 mm drill (matches PCBWay min annular ring)
- [ ] Copper-to-hole (non-connected via/pad hole to other copper): >= 0.25 mm (check inner-plane pullback around component holes too)
- [ ] Hole-to-hole spacing: >= 0.28 mm between vias, >= 0.41 mm between component holes
- [ ] Solder mask bridge (dam) between adjacent pads: >= 0.10 mm (4 mil; check fine-pitch parts such as the Si5351 clock generator IC and the antenna / analog SPDT switches)
- [ ] Silkscreen line width: >= 0.15 mm
- [ ] Silkscreen text height: >= 0.8 mm (1.0 mm preferred for cleaner print)
- [ ] Silkscreen to exposed pad / solder-mask opening: >= 0.15 mm (avoids clipping)

## Signal, RF, and grounding (27.195 MHz + IF + digital)

- [ ] Antenna-loop and tuning keepouts distinguish intentional `F.Cu` RF copper from prohibited copper. The antenna-loop keepout allows only the printed 27.195 MHz loop antenna copper itself on `F.Cu`. The tuning-trace keepout allows only the intentional tuning traces, tuning solder jumpers, and tuning test pad on `F.Cu`. Prohibited on all 4 layers (`F.Cu`, `In1.Cu`, `In2.Cu`, `B.Cu`): `GND`/power pours, vias, and any non-antenna / non-tuning tracks. Nearby copper or vias detune the 27.195 MHz loop inductance and lower Q.
- [ ] RF / LO nets (`ANT`, `RX_IN`, `TX_RF`, `TX_SW`, `PA_IN`, `PA_OUT`, `LO_RX`, `TX_TONE0`, `TX_TONE1`): extra spacing from unrelated signals (aim >= 0.3–0.5 mm / ~2–3× trace width where space allows). Goal: close digital or power copper couples noise and LO energy into the RF path.
- [ ] Sensitive analog / IF nets (`ADC_AUDIO`, `ADC_ENV`, `LIM_IN` on Variants A and B, quadrature tank `QUAD` on Variants A and B): separated from switching digital lines (`I2C_SDA`, `I2C_SCL`, `FSK_SEL`, `TX_EN`, `RX_MUTE`). Goal: digital edges on those lines show up as audio or envelope noise.
- [ ] High-impedance / tuning nodes (printed loop antenna, shunt tuning capacitors, and trimmer capacitor): short leads and minimal stray coupling to neighboring copper/planes. Goal: extra capacitance or coupling shifts 27.195 MHz resonance and lowers loop Q.
- [ ] Return-path continuity: `In1.Cu` (`GND`) and `In2.Cu` (`GND2`) stay unbroken solid reference planes beneath RF, clock, and IF traces, with no split planes or unrelated slots directly under those traces. Ground vias stitch `F.Cu`, `In1.Cu`, `In2.Cu`, and `B.Cu` together across signal crossings and around keepout and board edges. Broken inner planes disrupt return current. Outer-layer (`F.Cu` / `B.Cu`) pours may have small gaps from normal track, pad, via, and mounting-hole clearances and from the intentional antenna/tuning keepouts. Any detached or floating outer-layer `GND` island is either stitched to the inner planes with ground vias or removed. Floating islands can act as stray resonators or stubs near 27.195 MHz and shift coupling.

## Mechanical, assembly, and rework

- [ ] Component courtyard-to-courtyard clearance: no overlaps across all parts (including DNP footprints if you may hand-solder them later). Goal: overlapping courtyards block placement or later hand fitting.
- [ ] Tall/edge parts and connectors (MCU 3.3 V header, separate 5 V input header, external wire-antenna pad, and trimmer capacitor): clear access for headers, wire leads, and a tuning screwdriver on the trimmer. Goal: a blocked trimmer or header cannot be wired or tuned after assembly.
- [ ] Solder jumpers (power-select jumper, tuning solder jumpers, and Variant A IF discriminator bypass jumper): space around pads for cutting traces and soldering without hitting adjacent parts. Goal: a crowded jumper cannot be opened or bridged cleanly.
- [ ] Mounting holes: screw-head / standoff / washer keepout clear of copper, vias, and SMD bodies. Goal: hardware can short copper or crack a nearby ceramic part.
- [ ] Test points: probe clearance from neighboring components and board edge. Goal: a probe must reach the pad without shorting a neighbor or slipping off the board.
- [ ] SMT-to-board-edge margin: keep ceramic caps and fragile parts back from routed/V-cut edges to avoid flex cracking during depaneling.

## References

- [JLCPCB 4-layer capabilities](https://jlcpcb.com/features/4-layer-pcb)
- [PCBWay capabilities](https://m.pcbway.com/capabilities.html)

## KiCad Board Setup rules to check

On Variants A, B, and C, compare the `.kicad_pro` Board Setup minima and defaults against the targets above. Check at least:

- `min_track_width` and `min_clearance` against the trace-width and copper-spacing floor
- `min_copper_edge_clearance` against the board-edge floor
- `min_via_annular_width` and `min_via_diameter` against the via annular-ring floor
- `min_hole_clearance` against the copper-to-hole floor
- `min_hole_to_hole` against the via and component-hole spacing floors
- `min_through_hole_diameter` against the plated-drill floor
- `min_silk_clearance` against the silkscreen-to-pad floor
- `min_text_height` and `min_text_thickness` against the silkscreen text floors
- default `silk_line_width` against the silkscreen line-width floor
- whether a solder-mask bridge minimum is stored

If a project minimum is looser than the matching checklist target, DRC will not enforce that floor.
