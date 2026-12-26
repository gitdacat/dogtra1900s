# Clearance checklist (4-layer, 1.6 mm, 1 oz outer, JLCPCB / PCBWay)

See [`INDEX.md`](INDEX.md) for completion order, scoring rules (`pass`/`fail` vs. `pass`/`fix`/`accept-risk`), shared notes, and skill pointers. Layout checks that enforce these targets are in [`drc-and-layout.md`](drc-and-layout.md).

- Applies alongside component-specific footprint clearances. High-voltage creepage/clearance rules do not apply (low-voltage 3.3 V / 5 V board only).
- Checks refer to modules and component roles, not board-specific reference labels. The IF discriminator bypass jumper is **Variant A only**; `LIM_IN` and the quadrature tank (`QUAD`) are **Variants A and B only**.

## Fabrication

- [ ] **Trace width and copper-to-copper spacing:** `>= 0.15 mm` (6 mil) conservative design floor.
  - **JLCPCB:** Standard 4-layer 1 oz minimum is `0.09 mm` (3.5 mil), with no 3.0–3.5 mil surcharge note on the live page.
  - **PCBWay:** Standard is `0.10 mm` (4 mil); Advanced 1 oz outer Normal process is `>= 5/6 mil` (`0.127 / 0.1524 mm`), which is `0.0024 mm` above the `0.15 mm` spacing floor.
- [ ] **Copper / pad / zone to board edge:** `>= 0.30 mm` to routed edge (JLCPCB `>= 0.20 mm`); `>= 0.40 mm` to V-cut edge (JLCPCB `>= 0.40 mm`).
- [ ] **Plated drill diameter:** `>= 0.30 mm` conservative shared floor.
  - **JLCPCB:** Live capabilities list extra cost for `0.10 / 0.15 mm` holes (any pad) and for `0.20 / 0.25 mm` holes with via diameter `< 0.45 mm`; preferred minimum via hole is `0.20 mm`.
  - **PCBWay:** Desktop capabilities list `0.15 mm` minimum drill and extra charge below `0.20 mm`.
- [ ] **Via annular ring:** `>= 0.15 mm` (6 mil) shared absolute floor (e.g., `0.60 mm` via / `0.30 mm` drill = `0.15 mm`).
  - **Fabricator notes:** Matches PCBWay's minimum annular ring. JLCPCB's `0.20 mm` recommendation (`0.15 mm` absolute minimum) is for PTH component-hole annular ring, not via annular ring, where JLCPCB allows `0.10 mm` minimum / `0.15 mm` preferred pad-over-drill (`0.05 / 0.075 mm` ring).
- [ ] **Hole to unrelated copper:** `>= 0.25 mm` for via holes; `>= 0.30 mm` for component PTH holes, including inner-plane pullback.
  - **JLCPCB:** Via-hole-to-track and inner-layer clearance is `0.20 mm`; PTH-to-track is `0.28 mm` minimum / `0.35 mm` recommended; inner PTH hole-to-copper is `0.30 mm`.
- [ ] **Hole-to-hole spacing:** `>= 0.28 mm` between vias (PCBWay `11 mil` floor; JLCPCB `0.2 mm`); `>= 0.45 mm` between component holes (JLCPCB pad hole-to-hole `0.45 mm`; PCBWay `16 mil` / `0.41 mm`).
- [ ] **Solder mask bridge (dam) between adjacent pads:** `>= 0.10 mm` for 1 oz green and for JLCPCB red/yellow/blue/purple; `>= 0.13 mm` for JLCPCB black/white; `>= 4.5 mil` (`0.114 mm`) for PCBWay `< 2 oz` variegated/black.
  - **Focus parts:** Check fine-pitch parts such as the Si5351 clock generator IC and the antenna / analog SPDT switches.
- [ ] **Silkscreen line width:** `>= 0.15 mm`.
- [ ] **Silkscreen text height:** `>= 1.0 mm` for JLCPCB standard legend (PCBWay minimum is `0.8 mm`). Use `1.0 mm` unless a high-precision legend option is selected.
- [ ] **Silkscreen to exposed pad / solder-mask opening:** `>= 0.15 mm` (avoids clipping).

## Signal, RF, and grounding (27.195 MHz + IF + digital)

- [ ] **Antenna-loop and tuning keepouts (4 layers)** — Keepouts separate intentional `F.Cu` RF copper from prohibited copper:
  - **Allowed on `F.Cu`:** Antenna-loop keepout allows only the printed 27.195 MHz loop antenna copper itself; tuning-trace keepout allows only the intentional tuning traces, tuning solder jumpers, and tuning test pad.
  - **Prohibited on all 4 layers (`F.Cu`, `In1.Cu`, `In2.Cu`, `B.Cu`):** `GND`/power pours, vias, and any non-antenna / non-tuning tracks.
  - **Radial clearance to pours, vias, and hardware:** Verify adequate radial keepout clearance from loop and tuning copper to 4-layer ground pours, stitching vias, and mounting hardware.
  - **Why:** Nearby copper, stitching vias, or hardware induce eddy currents that reduce loop inductance, detune `27.195 MHz` resonance, and lower Q.
- [ ] **RF / LO net spacing** — Enforce numeric clearance targets from non-`GND` copper (tracks, pads, and vias):
  - **`ANT` feed clearance (`>= 0.50 mm`, `pass`/`fail`):** `ANT` tracks maintain `>= 0.50 mm` to all non-`GND` copper (tracks, pads, and vias).
  - **Fine-pitch clock, crystal, and RF track clearance (`>= 0.30 mm`, `pass`/`fail`):** `LO_RX`, `XTAL_A`, `XTAL_B`, `TX_TONE0`, `TX_TONE1`, `TX_RF`, `TX_SW`, `TX_RAW`, `TX_DRV`, `RX_IN`, `PA_IN`, and `PA_OUT` maintain `>= 0.30 mm` to non-`GND` copper; explicitly check fine-pitch `si5351_clock` digital breakout micro-stubs (`I2C_SCL`, `I2C_SDA`) next to clock/crystal pins.
  - **Remaining internal RF nets (`>= 0.30 mm` target where pad pitch allows):** `RX_ANT`, `PA_BIAS`, `MC_OSC2`, `MIX_RF`, `MIX_LO`, `MIX_SUM`, `LNA_IN`, `LNA_OUT`, and `ENV_RF` keep `>= 0.30 mm` separation from unrelated non-`GND` signals wherever component pad pitch permits.
  - **Why:** Nearby digital or power copper couples noise and LO energy into the RF path.
- [ ] **Sensitive analog / IF separation (`>= 0.30 mm`)** — Separate `ADC_AUDIO`, `ADC_ENV`, `ADC_SPARE`, `ADC_Q`, `ENV_SRC`, plus `MIX_OUT`, `LIM_IN`, and quadrature tank `QUAD` (Variants A and B) by `>= 0.30 mm` from switching digital lines (`I2C_SDA`, `I2C_SCL`, `FSK_SEL`, `TX_EN`, `RX_MUTE`).
  - **Why:** Digital edges on those lines show up as audio, IF, or envelope noise.
- [ ] **High-impedance / tuning nodes** — Keep leads short with minimal stray coupling to neighboring copper or planes on the printed loop antenna, shunt tuning capacitors, and trimmer capacitor.
  - **Why:** Extra capacitance or coupling shifts 27.195 MHz resonance and lowers loop Q.
- [ ] **Return-path continuity and outer-layer pours** — Maintain solid reference planes and clean outer ground stitching:
  - **Inner planes:** `In1.Cu` (`GND`) and `In2.Cu` (`GND2`) stay unbroken solid reference planes beneath RF, clock, and IF feed traces, with no split planes or unrelated slots directly under those traces (broken inner planes disrupt return current). The printed loop and tuning copper intentionally stay inside their keepouts with no inner plane.
  - **Via stitching:** Ground vias stitch `F.Cu`, `In1.Cu`, `In2.Cu`, and `B.Cu` together across signal crossings and around keepout and board edges.
  - **Outer pours:** Small gaps on `F.Cu` / `B.Cu` from normal track, pad, via, mounting-hole, and intentional antenna/tuning keepout clearances are expected. Stitch any detached or floating outer-layer `GND` island to the inner planes with ground vias, or remove it.
  - **Why:** Floating islands can act as stray resonators or stubs near 27.195 MHz and shift coupling.

## Mechanical, assembly, and rework

- [ ] **Component courtyard-to-courtyard clearance** — No overlaps across any parts, including DNP footprints that may be hand-soldered later.
  - **Why:** Overlapping courtyards block placement or later hand fitting.
- [ ] **Tall / edge parts and connectors** — Leave clear access around the MCU 3.3 V header, separate 5 V input header, external wire-antenna pad, and trimmer capacitor for headers, wire leads, and a tuning screwdriver.
  - **Why:** A blocked trimmer or header cannot be wired or tuned after assembly.
- [ ] **Solder jumpers** — Leave space around the power-select jumper, tuning solder jumpers, and Variant A IF discriminator bypass jumper to cut traces and solder without hitting adjacent parts.
  - **Why:** A crowded jumper cannot be opened or bridged cleanly.
- [ ] **Mounting holes** — Keep screw-head, standoff, and washer keepouts clear of copper, vias, and SMD bodies.
  - **Why:** Hardware can short copper or crack a nearby ceramic part.
- [ ] **Test points** — Leave probe clearance from neighboring components and the board edge.
  - **Why:** A probe must reach the pad without shorting a neighbor or slipping off the board.
- [ ] **SMT-to-board-edge margin** — Keep ceramic capacitors and fragile parts back from routed and V-cut edges.
  - **Why:** Prevents flex cracking during depaneling.

## KiCad Board Setup rules to check (A, B, C)

Compare `.kicad_pro` Board Setup minima and defaults against the targets above. If a project minimum is looser than the matching checklist target, DRC will not enforce that floor.

- [ ] `min_track_width` and `min_clearance` vs. trace-width and copper-spacing floor
- [ ] `min_copper_edge_clearance` vs. routed-edge and V-cut board-edge floors
- [ ] `min_via_annular_width` vs. via annular-ring floor
- [ ] Default via diameter and drill vs. plated-drill and annular-ring floors
- [ ] `min_hole_clearance` vs. via-hole and component-hole copper-clearance floors
- [ ] `min_hole_to_hole` vs. via and component-hole spacing floors
- [ ] `min_through_hole_diameter` vs. plated-drill floor
- [ ] `min_silk_clearance` vs. silkscreen-to-pad floor
- [ ] `min_text_height` vs. silkscreen text-height floor
- [ ] `min_text_thickness` and default `silk_line_width` vs. `0.15 mm` silkscreen line-width floor
- [ ] Confirm whether a solder-mask bridge minimum is stored

## KiCad `.kicad_dru` custom DRC rule sync (A, B, C)

Verify custom DRC rules in `variant-*/*.kicad_dru` and severity settings in `variant-*/*.kicad_pro` match the checklist targets across all three variants (keep rule names functional and free of component designators):

- [ ] `0.50 mm` `ANT` feed clearance to all non-`GND` copper (tracks, pads, and vias)
- [ ] `0.30 mm` fine-pitch clock/crystal/LO track clearance in `.kicad_dru` (`LO_RX`, `XTAL_A`, `XTAL_B`, `TX_TONE0`, `TX_TONE1` vs. non-`GND`, keeping the rule name designator-free if renamed)
- [ ] `0.30 mm` wide-RF track clearance (`ANT`, `RX_IN`, `TX_RF`, `TX_SW`, `PA_IN`, `PA_OUT`, `TX_RAW`, `TX_DRV` vs. non-`GND`)
- [ ] `0.30 mm` analog/IF-vs-digital clearance covering all analog and IF nets (`ADC_AUDIO`, `ADC_ENV`, `ADC_SPARE`, `ADC_Q`, `ENV_SRC`, `MIX_OUT`, `LIM_IN`, `QUAD`, and intermediate audio/envelope nets) against `I2C_SDA`, `I2C_SCL`, `FSK_SEL`, `TX_EN`, `RX_MUTE`
- [ ] `0.45 mm` JLCPCB / `0.41 mm` PCBWay component hole-to-hole floor
- [ ] `1.00 mm` pad-to-edge clearance
- [ ] Native `F.Cu` keepout track-disallow rules (plus inner-layer and `B.Cu` keepouts)
- [ ] `.kicad_pro` `rule_severities` do not silently downgrade any required custom or standard DRC check

## References

- [JLCPCB 4-layer capabilities](https://jlcpcb.com/features/4-layer-pcb)
- [PCBWay capabilities](https://www.pcbway.com/capabilities.html)
