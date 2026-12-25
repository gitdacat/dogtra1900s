# Clearance checklist (4-layer, 1.6 mm, 1 oz outer, JLCPCB / PCBWay)

Applies alongside component-specific footprint clearances. Because this board is low-voltage (3.3 V / 5 V only), high-voltage creepage/clearance rules do not apply. The full pre-ordering sequence is in [`checklist-pre-ordering.md`](checklist-pre-ordering.md).

Designators and net names below match the capture-board files on `main` after the module-block renumbering. `JP701` is Variant A only. `LIM_IN` and the quadrature tank (`QUAD`) are on Variants A and B only.

## Fabrication (both fabs, no surcharge)

- [ ] Trace width & copper-to-copper spacing: >= 0.15 mm (6 mil) — safe cost-saving floor for both (JLCPCB 4L 1 oz limit: 0.09 mm; PCBWay limit: 0.10 mm, recommends >= 0.15 mm)
- [ ] Copper / pad / zone to board edge: >= 0.30 mm (more for V-cut panelized edges)
- [ ] Plated drill diameter: >= 0.30 mm (avoids PCBWay extra charge for drills < 0.30 mm)
- [ ] Via annular ring: >= 0.15 mm (6 mil) — e.g. 0.60 mm via / 0.30 mm drill (matches PCBWay min annular ring)
- [ ] Copper-to-hole (non-connected via/pad hole to other copper): >= 0.25 mm (check inner-plane pullback around component holes too)
- [ ] Hole-to-hole spacing: >= 0.28 mm between vias, >= 0.41 mm between component holes
- [ ] Solder mask bridge (dam) between adjacent pads: >= 0.10 mm (4 mil; check fine-pitch parts such as Si5351A `U201` and SN74LVC1G3157 `U202`, `U203`, and `U301`)
- [ ] Silkscreen line width: >= 0.15 mm
- [ ] Silkscreen text height: >= 0.8 mm (1.0 mm preferred for cleaner print)
- [ ] Silkscreen to exposed pad / solder-mask opening: >= 0.15 mm (avoids clipping)

## Signal, RF, and grounding (27.195 MHz + IF + digital)

- [ ] Antenna loop (`AE301`) and tuning traces (`JP301`–`JP303`): keepout clear of GND/power pours, vias, and unrelated traces on all 4 layers
- [ ] RF / LO nets (`ANT`, `RX_IN`, `TX_RF`, `TX_SW`, `PA_IN`, `PA_OUT`, `LO_RX`, `TX_TONE0`, `TX_TONE1`): extra spacing from unrelated signals (aim >= 0.3–0.5 mm / ~2–3× trace width where space allows)
- [ ] Sensitive analog / IF nets (`ADC_AUDIO`, `ADC_ENV`, `LIM_IN` on A and B, quadrature tank `QUAD` on A and B): separated from switching digital lines (`I2C_SDA`, `I2C_SCL`, `FSK_SEL`, `TX_EN`, `RX_MUTE`)
- [ ] High-impedance / tuning nodes (`AE301`, `C302`–`C305`, `CV301`): short leads and minimal stray coupling to neighboring copper/planes
- [ ] Return-path continuity: no split planes or unrelated slots directly beneath RF, clock, or IF traces

## Mechanical, assembly, and rework

- [ ] Component courtyard-to-courtyard clearance: no overlaps across all parts (including DNP footprints if you may hand-solder them later)
- [ ] Tall/edge parts and connectors (`J101`, `J102`, `J301`, `CV301`): clear access for headers, wire leads, and tuning screwdriver on `CV301`
- [ ] Solder jumpers (`JP101`, `JP301`–`JP303`, and Variant A `JP701`): space around pads for cutting traces and soldering without hitting adjacent parts
- [ ] Mounting holes (`H1`–`H4`): screw-head / standoff / washer keepout clear of copper, vias, and SMD bodies
- [ ] Test points (`TP101`–`TP109`, `TP301`): probe clearance from neighboring components and board edge
- [ ] SMT-to-board-edge margin: keep ceramic caps and fragile parts back from routed/V-cut edges to avoid flex cracking during depaneling

## References

- [JLCPCB 4-layer capabilities](https://jlcpcb.com/features/4-layer-pcb)
- [PCBWay capabilities](https://m.pcbway.com/capabilities.html)

## Current `.kicad_pro` gaps on `main`

Variants A, B, and C share the same Board Setup minima. These values are tighter than the targets above, so DRC on the committed projects does not enforce every checklist floor:

- `min_via_annular_width`: 0.10 mm (checklist via annular ring >= 0.15 mm). Default net-class via is 0.60 mm / 0.30 mm drill; `min_via_diameter` is 0.50 mm.
- `min_silk_clearance`: 0.00 mm (checklist silkscreen to exposed pad >= 0.15 mm)
- `min_text_thickness`: 0.08 mm (checklist silkscreen line width >= 0.15 mm). Default `silk_line_width` is 0.10 mm.
- `min_hole_to_hole`: 0.25 mm (checklist >= 0.28 mm between vias and >= 0.41 mm between component holes). `hole_to_hole` severity is `warning`.
- `min_through_hole_diameter`: 0.20 mm (checklist plated drill >= 0.30 mm). Default net-class `via_drill` is 0.30 mm.

These project rules already match the fabrication floors in this checklist: `min_track_width` 0.15 mm, `min_clearance` 0.15 mm, `min_copper_edge_clearance` 0.30 mm, `min_hole_clearance` 0.25 mm, and `min_text_height` 0.80 mm. The `.kicad_pro` files do not store a solder-mask bridge minimum.
