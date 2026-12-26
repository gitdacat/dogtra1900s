# Schematic, DRC, parity, and layout

See [`INDEX.md`](INDEX.md) for completion order, scoring rules (`pass`/`fail` vs. `pass`/`fix`/`accept-risk`), shared notes, and skill pointers. Clearance targets are in [`clearance.md`](clearance.md).

> **How to run:** Run scriptable checks on one variant at a time (commands are in [`docs/tools.md`](../../docs/tools.md) and [`AGENTS.md`](../../AGENTS.md)). Copy `hardware/` into a temporary directory before running `kicad-cli pcb drc --schematic-parity`, because that command can mutate sibling project files.

## Scriptable checks

- [ ] **ERC — 0 errors (A, B, C)** — Inspect the committed reports in `variant-*/erc.rpt` and [`erc-drc-summary.json`](../erc-drc-summary.json), and review any remaining warnings against [`hardware/README.md`](../README.md).
  - **Why:** Catches unconnected or conflicting schematic pins before fabrication.
- [ ] **DRC — 0 violations, 0 unconnected items (A, B, C)** — Run using saved zone fills, inspect the committed DRC reports and [`erc-drc-summary.json`](../erc-drc-summary.json), and resolve any unconnected item before ordering.
  - **Why:** Prevents copper, hole, and connectivity errors from reaching the fabricator.
- [ ] **Schematic-to-PCB parity passes (A, B, C)** — Run `kicad-cli pcb drc --schematic-parity` in a temporary copy of `hardware/`.
  - **Criteria:** `pass` when PCB footprints use library prefixes, custom fields such as `LCSC` match the schematic, mounting holes are accepted, and unconnected-pin net names match between schematic and PCB (including unused regulator pins in `header_power`).
  - **Why:** Ensures the PCB matches the schematic described by the BOM and assembly files.
- [ ] **Module sync passes (A, B, C)** — Run `python3 hardware/tools/modular_pcb.py verify-modules` and confirm every variant matches its module definitions with RF/LO/crystal/tuning/IF copper locked.
  - **Why:** Keeps shared RF copper deliberate and out of the autorouter.
- [ ] **Automated RF, keepout, SPICE, and checklist regression checks pass (A, B, C)** — Run `python3 hardware/tools/validate_rf.py all` (using KiCad's bundled Python) and `python3 hardware/tools/check_checklists.py`.
  - **Why:** Re-verifies loop geometry, paste exclusion, strain relief, 3.3 V envelope/doubler biasing, TX LPF/DC block, keepout rogue-track blocking on `F.Cu` and `B.Cu`, and designator-free checklist lint in one non-mutating pass.

## Manual checks

- [ ] **Cross-variant designator uniqueness (A, B, C)** — The same designator is used across variants only for the same part in both function and specification, and in the same module where applicable.
  - **Variant-only blocks:** `if_455` (Variant A), `if_10m7` (Variant B), and `rx_direct_conv` / `audio_dc` (Variant C).
  - **Why:** Prevents a shared designator from hiding a different part on another variant.
- [ ] **Locked RF copper and autorouter boundaries (A, B, C)** — Deliberate RF, LO, crystal, loop, and tuning tracks and vias are locked with `SetLocked(True)` and placed in their module `PCB_GROUP` (`mod_*` or `mod_rf_locked`).
  - **Check:** Specctra DSN exports `(type fix)` from `item.IsLocked()`, not from group membership alone. Reusable shared RF copper lives in `hardware/modules/pcb/*.json` rather than remaining unlocked for autorouting; autorouting runs only on remaining unlocked non-RF nets.
  - **Why:** Unlocked RF copper can be rerouted into longer or noisier paths.
- [ ] **Antenna-loop keepouts (A, B, C)** — Meet the split 4-layer keepout rules in [`clearance.md`](clearance.md).
  - **Check:** Verify `hardware/modules/pcb/antenna_rf.json` defines `loop_keepout_planes_back` (`In1.Cu`/`In2.Cu`/`B.Cu`, `no_tracks: true`) and `loop_keepout_fcu` (`F.Cu`, enforced by `.kicad_dru` rule `loop_keepout_fcu_no_rogue_tracks`), and verify `validate_rf.py keepout-proof` passes.
- [ ] **Clearances and `.kicad_pro` rule minima (A, B, C)** — Meet the targets and KiCad Board Setup rule checks in [`clearance.md`](clearance.md).
  - **Why:** DRC minima looser than the fabrication floor will not catch a fab reject.
- [ ] **Part-to-part SMD spacing (A, B, C)** — Check component spacing against fabricator guidance:
  - **JLCPCB** ([Minimum Spacing Requirements for SMD Components](https://jlcpcb.com/help/article/minimum-spacing-for-smd-components)): live recommended minima include `0.15 mm` for 0201/0402 pairs, `0.18 mm` for 0603–0603, `0.5 mm` for SOP/SOIC–SOP/SOIC, and `1.0 mm` beside QFN.
  - **PCBWay:** [Assembly capabilities](https://www.pcbway.com/assembly-capabilities.html) still publish no part-to-part clearance. A [PCBWay layout article](https://www.pcbway.com/blog/PCB_Design_Layout/12_PCB_Layout_Guidelines_for_Better_Component_Placement_2801c08b.html) cites `0.3 mm` between same-type SMT parts as a preliminary reference and states that it is not a manufacturing standard.
  - **Why:** Parts placed too close together can tombstone, bridge, or block rework.
- [ ] **IC ground-pad connectivity (A, B, C)** — Every IC ground pad connects to an inner ground plane with no open islands (check the current PCB and [`hardware/README.md`](../README.md)).
  - **Why:** An ungrounded IC will not run.
- [ ] **4-layer grounding priority (A, B, C)** — Inner reference planes and outer-layer pours meet the inner-plane and outer-island rules in [`clearance.md`](clearance.md).
- [ ] **Decoupling capacitor placement (A, B, C)** — Capacitors sit directly beside their IC or active-stage supply and ground pins:
  - Local 3.3 V regulator (`header_power`), Si5351 clock generator IC (`si5351_clock`), envelope RF stage (`+3V3_RF`) and op-amps (`envelope`, `audio_superhet`, `audio_dc`), MC3361 receiver (`mc3361_core` on Variants A and B), and antenna / analog SPDT switches.
  - **Why:** A long supply loop lets switching current modulate the RF and analog rails.
  - **Criteria:** `pass` if each capacitor is at the pin pair it serves; `fix` if it sits on the far side of the IC or shares a long common feed.
- [ ] **RF, LO, and IF feed traces (A, B, C)** — Keep feed traces short, over an unbroken ground reference with adjacent ground return-path stitching vias at RF layer transitions, and clear of clocks, I2C, and digital control lines:
  - **Nets:** `RX_ANT`, `RX_IN`, `LO_RX`, `ANT_SW`, `TX_SW`, `TX_LPF1`, `TX_RF`, `MC_OSC2`, `ENV_BUF_IN`, `ENV_BUF_E`, `LNA_IN`, `LNA_E`, `LNA_OUT`, `ENV_RF`, plus `MIX_OUT` and `LIM_IN` on Variants A and B and `BUF_IN`, `BUF_E`, `BUF_OUT`, `MIX_RF`, `MIX_LO`, `MIX_SUM` on Variant C. Keep them separate from the printed loop and its `ANT` feed bus, where the 4-layer keepouts intentionally clear inner and back copper (while the shunt tuning bank sits over solid ground planes for clean pad returns).
  - **Why:** Extra length, missing return vias, and nearby digital edges add loss, coupling, and LO leakage into the receive path.
  - **Criteria:** `pass` if feed nets take the short path over solid `GND`/`GND2` with return vias near RF layer transitions; `fix` if they run beside `I2C_SDA`, `I2C_SCL`, `FSK_SEL`, `TX_EN`, or `RX_MUTE` without extra spacing.
- [ ] **No open stubs on RF DNP footprints (A, B, C)** — Retained DNP pads on RF nets stay inline or electrically negligible rather than leaving 27.195 MHz open stubs.
  - **Check:** Confirm the unfitted transmit amplifier stage is absent from `antenna_rf`, the `envelope` bypass resistor sits inline on both `ENV_SRC` and `ENV_RF`, the Variants A and B `RX_IN` fallback tap sits inline on `RX_IN`, and retained lower-frequency IF DNP footprints (Variant A ceramic discriminator and Variants A/B IF-filter options) have negligible capacitive loading (`<< 0.01 λ_g`).
  - **Why:** An open 27.195 MHz stub adds stray capacitance and unintended coupling on the RF path.
  - **Criteria:** `pass` if 27.195 MHz DNP pads are routed inline (or removed) and IF-band DNP pads add negligible loading; `fix` if a 27.195 MHz DNP pad hangs off an RF net as a dead-end spur.
- [ ] **Mounting-hole hardware clearance (A, B, C)** — Screw heads and standoffs clear copper, vias, SMD bodies, and the antenna/tuning keepouts (check any mounting hole beside the tuning keepout).
  - **Why:** A screw or washer can short copper, crack a nearby ceramic part, or add metal beside the loop and shift resonance.
