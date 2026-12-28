# Clearance checklist (4-layer, 1.6 mm, 1 oz outer, JLCPCB primary / PCBWay backup)

See [`INDEX.md`](INDEX.md) for completion order, scoring rules (`pass`/`fail` vs. `pass`/`fix`/`accept-risk`), shared notes, and skill pointers. Layout checks that enforce these targets are in [`drc-and-layout.md`](drc-and-layout.md).

- **Vendor baseline:** JLCPCB (`JLC04161H-7628`) is the primary vendor and analysis baseline; PCBWay backup notes are retained so conservative shared floors keep backup ordering viable without layout rework.

- Applies alongside component-specific footprint clearances. High-voltage creepage/clearance rules do not apply (low-voltage 3.3 V / 5 V board only).
- Checks refer to modules and component roles, not board-specific reference labels. Superhet IF and quadrature tank nets (`MIX_OUT`, `LIM_IN`, `QUAD`, `MC_OSC2`) are **Variant A (`a455`) only**; quadrature LO, commutating mixer, and complex baseband I/Q nets (`BUF_IN`, `BUF_E`, `BUF_OUT`, `RF_MIX`, `MIX_I_RF`, `MIX_Q_RF`, `LO_I`, `LO_Q`, `LO_QB`, `MIX_IP`, `MIX_IN`, `MIX_QP`, `MIX_QN`, `IQ_I_OUT`, `IQ_Q_OUT`, `VREF_IQ`) are **Variant B (`biq`) only**.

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
  - **Focus parts:** Check fine-pitch parts such as the `Si5351A` clock generator IC (`MSOP-10`) and the antenna, TX/FSK, and Variant B commutating I/Q `SN74LVC1G3157` SPDT switches.
- [ ] **Silkscreen line width:** `>= 0.15 mm`.
- [ ] **Silkscreen text height:** `>= 1.0 mm` for JLCPCB standard legend (PCBWay minimum is `0.8 mm`). Use `1.0 mm` unless a high-precision legend option is selected.
- [ ] **Silkscreen to exposed pad / solder-mask opening:** `>= 0.15 mm` (avoids clipping).

## Signal, RF, and grounding (27.195 MHz + IF/I-Q + digital)

- [ ] **Antenna-loop keepouts (4 layers)** — Split 4-layer rule areas in `antenna_rf` separate intentional `F.Cu` loop copper from prohibited copper and are enforced by DRC:
  - **`loop_keepout_planes_back` (`In1.Cu`, `In2.Cu`, `B.Cu`):** `no_tracks`, `no_vias`, and `no_zone_fills` enabled so KiCad DRC and Specctra export natively block all tracks, vias, and pours under the loop.
  - **`loop_keepout_fcu` (`F.Cu`):** `no_vias` and `no_zone_fills` enabled, paired with custom `.kicad_dru` rule `loop_keepout_fcu_no_rogue_tracks` (`disallow track` for any `F.Cu` track other than `ANT` or `GND`), while Specctra export upgrades `F.Cu` to a full wire keepout for unlocked routing.
  - **Why:** Nearby copper, vias, or rogue tracks detune the 27.195 MHz loop inductance and lower Q.
- [ ] **RF / LO net spacing (enforced by `.kicad_dru`)** — Maintain `>= 0.30 mm` clearance from unrelated non-`GND` tracks and vias (`rf_wide_track_clearance` checking RF tracks, vias, and pads; `rf_clock_track_clearance` checking clock tracks and vias) and `>= 0.50 mm` around `ANT` (`ant_feed_clearance`).
  - **Nets:** `ANT`, `ANT_SW`, `TUNE_A`–`TUNE_E`, `RX_ANT`, `RX_IN`, `TX_SW`, `TX_LPF1`, `TX_RF`, `TX_RAW`, `TX_DRV`, `LO_RX`, `XTAL_A`, `XTAL_B`, `TX_TONE0`, `TX_TONE1`, `ENV_BUF_IN`, `ENV_BUF_E`, `LNA_IN`, `LNA_E`, `LNA_OUT`, `ENV_RF`, plus `MC_OSC2` on Variant A and `BUF_IN`, `BUF_E`, `BUF_OUT`, `RF_MIX`, `MIX_I_RF`, `MIX_Q_RF`, `LO_I`, `LO_Q`, `LO_QB` on Variant B.
  - **Why:** Nearby digital or power copper couples noise and LO energy into the RF path.
- [ ] **Sensitive analog / IF / I-Q separation (enforced by `.kicad_dru`)** — Maintain `>= 0.30 mm` spacing (`analog_if_vs_digital`, checking analog/IF/I-Q tracks, vias, and pads against digital tracks and vias) between `ADC_AUDIO`, `ADC_ENV`, `ADC_SPARE`, `ADC_Q`, `ENV_SRC`, `ENV_RAW`, `ENV_AMP`, plus `AUDIO_RAW`, `AUDIO_FILT`, `AUDIO_AC`, `AUDIO_BIAS`, `LIM_IN`, `MIX_OUT`, and `QUAD` on Variant A, and `MIX_IP`, `MIX_IN`, `MIX_QP`, `MIX_QN`, `IQ_I_OUT`, `IQ_Q_OUT`, and `VREF_IQ` on Variant B, and switching digital lines (`I2C_SDA`, `I2C_SCL`, `FSK_SEL`, `TX_EN`, `RX_MUTE`).
  - **Why:** Digital edges on those lines show up as audio, complex I/Q, or envelope noise.
- [ ] **High-impedance / tuning nodes** — Keep leads short with minimal stray coupling to neighboring copper on the printed loop antenna, shunt tuning capacitors, trimmer capacitor, Variant A `470 µH` quadrature tank / C0G bank, and Variant B `27.195 MHz` LC preselector.
  - **Why:** Extra capacitance or coupling shifts resonance and lowers tank Q.
- [ ] **Return-path continuity and outer-layer pours** — Maintain solid reference planes and clean outer ground stitching:
  - **Inner planes:** `In1.Cu` (`GND`) and `In2.Cu` (`GND2`) stay unbroken solid reference planes beneath RF, clock, IF, and I/Q feed traces, and beneath the shunt tuning capacitor bank (for clean ground returns). The 4-layer keepouts protect the printed loop antenna and its `ANT` feed bus, where inner and back copper are intentionally cleared.
  - **Via stitching:** Ground vias stitch `F.Cu`, `In1.Cu`, `In2.Cu`, and `B.Cu` together across signal crossings and around keepout and board edges.
  - **Outer pours:** Small gaps on `F.Cu` / `B.Cu` from normal track, pad, via, mounting-hole, and intentional antenna-loop keepout clearances are expected. Stitch any detached or floating outer-layer `GND` island to the inner planes with ground vias, or remove it.
  - **Why:** Floating islands can act as stray resonators or stubs near 27.195 MHz and shift coupling.

## Mechanical, assembly, and rework

- [ ] **Component courtyard-to-courtyard clearance** — No overlaps across any parts or bare-copper jumper footprints.
  - **Why:** Overlapping courtyards block placement or bench rework.
- [ ] **Tall / edge parts and connectors** — Leave clear access around the MCU 3.3 V header, separate 5 V input header, external wire-antenna pad, and trimmer capacitor for headers, wire leads, and a tuning screwdriver.
  - **Why:** A blocked trimmer or header cannot be wired or tuned after assembly.
- [ ] **Solder jumpers** — Leave space around the power-select jumper, antenna tuning jumpers, envelope/pre-IF bypass jumpers, Variant A IF-bypass / filter-ground / quadrature-bank jumpers, and Variant B step-attenuator jumpers to cut traces and solder without hitting adjacent parts.
  - **Why:** A crowded jumper cannot be opened or bridged cleanly.
- [ ] **Mounting holes** — Keep screw-head, standoff, and washer keepouts clear of copper, vias, and SMD bodies.
  - **Why:** Hardware can short copper or crack a nearby ceramic part.
- [ ] **Test points** — Leave probe clearance from neighboring components and the board edge.
  - **Why:** A probe must reach the pad without shorting a neighbor or slipping off the board.
- [ ] **SMT-to-board-edge margin** — Keep ceramic capacitors and fragile parts back from routed and V-cut edges.
  - **Why:** Prevents flex cracking during depaneling.

## KiCad Board Setup rules to check (A, B)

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
- [ ] Confirm custom `.kicad_dru` enforces all 9 automated rules across Variants A and B: `component_hole_to_hole` (`0.45 mm`), `via_hole_clearance` (`0.25 mm`), `pth_hole_clearance` (`0.30 mm`), `pad_edge_clearance` (`1.00 mm`), `rf_wide_track_clearance` (`0.30 mm`), `rf_clock_track_clearance` (`0.30 mm`), `analog_if_vs_digital` (`0.30 mm`, including `ADC_SPARE`, `ADC_Q`, and Variant B baseband I/Q nets), `ant_feed_clearance` (`0.50 mm`), and `loop_keepout_fcu_no_rogue_tracks` (`disallow track`).

## References

- [JLCPCB 4-layer capabilities](https://jlcpcb.com/features/4-layer-pcb)
- [PCBWay capabilities](https://www.pcbway.com/capabilities.html)
