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
- [ ] **Module sync passes (A, B, C)** — Run `python3 hardware/tools/modular_pcb.py verify-modules` and confirm every variant matches both per-module JSON definitions (`hardware/modules/pcb/*.json`) and inter-module locked RF copper (`hardware/modules/pcb/inter_rf.json`) with zero unlocked `locked_rf_nets` items.
  - **Why:** Keeps both intra-module and inter-module RF/LO/crystal/tuning/IF copper deliberate and out of the autorouter.

## Manual checks

- [ ] **Cross-variant designator uniqueness (A, B, C)** — The same designator is used across variants only for the same part in both function and specification, and in the same module where applicable.
  - **Variant-only blocks:** `if_455` (Variant A), `if_10m7` (Variant B), and `rx_direct_conv` / `audio_dc` (Variant C).
  - **Why:** Prevents a shared designator from hiding a different part on another variant.
- [ ] **Locked RF copper and autorouter boundaries (A, B, C)** — Deliberate RF, LO, crystal, loop, and tuning tracks and vias are locked with `SetLocked(True)` and placed in their module `PCB_GROUP` (`mod_*` or `mod_rf_locked`).
  - **Check:** Specctra DSN exports `(type fix)` from `item.IsLocked()`, not from group membership alone. Reusable shared and inter-module RF copper lives in `hardware/modules/pcb/*.json` and `hardware/modules/pcb/inter_rf.json` rather than remaining unlocked for autorouting; autorouting runs only on remaining unlocked non-RF nets.
  - **Why:** Unlocked RF copper can be rerouted into longer or noisier paths.
- [ ] **Antenna-loop and tuning keepouts (A, B, C)** — Meet the keepout rules in [`clearance.md`](clearance.md).
  - **Check:** Verify keepout settings in `hardware/modules/pcb/antenna_rf.json` and on each PCB; native KiCad DRC must enforce track blocking on `In1.Cu`, `In2.Cu`, `B.Cu`, and non-antenna / non-tuning `F.Cu` nets (in addition to blocking vias and zone fills), rather than relying on Specctra DSN post-processing alone.
- [ ] **Loop corner, RF bend, and arc preservation (A, B, C)** — Rounded or chamfered printed loop corners and `ANT` bends maintain loop keepouts and `>= 0.50 mm` `ANT` feed clearance, and any true arcs survive module extraction/application and routing intact.
  - **Check:** Verify rounded/chamfered corners and `ANT` bends do not infringe keepouts or `ANT` clearance targets; if true arcs are used, confirm `modular_pcb.py` JSON serialization and Specctra DSN round-trips preserve curved/arc geometry without flattening or breaking locks.
  - **Why:** Sharp bends or silently altered arc geometry shift loop inductance, violate feed clearances, or break locked RF copper.
- [ ] **Clearances and `.kicad_pro` rule minima (A, B, C)** — Meet the targets, KiCad Board Setup rule checks, and `.kicad_dru` rule sync checks in [`clearance.md`](clearance.md).
  - **Why:** DRC minima looser than the fabrication or RF floor will not catch a fab reject or clearance violation.
- [ ] **Part-to-part SMD spacing (A, B, C)** — Check component spacing against fabricator guidance across both standard SMD parts and odd-form/custom footprints (trimmer capacitor, ceramic IF filters, quadrature inductors, headers, and external wire-antenna pad):
  - **JLCPCB** ([Minimum Spacing Requirements for SMD Components](https://jlcpcb.com/help/article/minimum-spacing-for-smd-components)): live recommended minima include `0.15 mm` for 0201/0402 pairs, `0.18 mm` for 0603–0603, `0.5 mm` for SOP/SOIC–SOP/SOIC, and `1.0 mm` beside QFN.
  - **PCBWay:** [Assembly capabilities](https://www.pcbway.com/assembly-capabilities.html) still publish no part-to-part clearance. A [PCBWay layout article](https://www.pcbway.com/blog/PCB_Design_Layout/12_PCB_Layout_Guidelines_for_Better_Component_Placement_2801c08b.html) cites `0.3 mm` between same-type SMT parts as a preliminary reference and states that it is not a manufacturing standard.
  - **Why:** Parts placed too close together can tombstone, bridge, or block rework.
- [ ] **IC ground-pad connectivity (A, B, C)** — Every IC ground pad connects to an inner ground plane with no open islands (check the current PCB and [`hardware/README.md`](../README.md)).
  - **Why:** An ungrounded IC will not run.
- [ ] **4-layer grounding priority (A, B, C)** — Inner reference planes and outer-layer pours meet the inner-plane and outer-island rules in [`clearance.md`](clearance.md).
- [ ] **Decoupling capacitor placement (A, B, C)** — Capacitors sit directly beside their IC supply and ground pins:
  - Local 3.3 V regulator (`header_power`), Si5351 clock generator IC (`si5351_clock`), envelope and audio op-amps (`envelope`, `audio_superhet`, `audio_dc`), MC3361 receiver (`mc3361_core` on Variants A and B), and antenna / analog SPDT switches.
  - **Why:** A long supply loop lets switching current modulate the RF and analog rails.
  - **Criteria:** `pass` if each capacitor is at the pin pair it serves; `fix` if it sits on the far side of the IC or shares a long common feed.
- [ ] **RF, LO, and IF feed traces (A, B, C)** — Keep feed traces short, over an unbroken ground reference, and clear of clocks, I2C, and digital control lines:
  - **Nets:** `RX_IN`, `LO_RX`, `TX_RF`, `TX_SW`, `PA_IN`, `PA_OUT`, plus `MIX_OUT` and `LIM_IN` on Variants A and B. Keep them separate from the printed loop and tuning copper (`ANT` / tuning nets), which intentionally stay inside their keepouts with no inner plane.
  - **Why:** Extra length and nearby digital edges add loss, coupling, and LO leakage into the receive path.
  - **Criteria:** `pass` if feed nets take the short path over solid `GND`/`GND2`; `fix` if they run beside `I2C_SDA`, `I2C_SCL`, `FSK_SEL`, `TX_EN`, or `RX_MUTE` without extra spacing.
- [ ] **No open stubs on RF DNP footprints and open jumpers (A, B, C)** — DNP pads and open solder-jumper branches on RF/crystal nets stay in the circuit path or isolate cleanly rather than leaving open stubs.
  - **Check:** Variant A ceramic discriminator, Variants A and B IF-filter bypass resistor, unfitted shunt tuning capacitors, open tuning solder-jumper branches (`TUNE_A`, `TUNE_B`, `TUNE_C`), unpopulated crystal load capacitor pads (`XTAL_A`, `XTAL_B`), and unfitted transmit amplifier stage with its bias/coupling pads.
  - **Why:** An open RF or crystal stub adds stray capacitance, shifts resonance, or acts as a dead-end spur near 27.195 MHz.
  - **Criteria:** `pass` if the RF/crystal net continues past or is isolated from unused pads without dead-end spurs; `fix` if an unpopulated pad or open jumper branch hangs off the active net as an open stub.
- [ ] **Mounting-hole hardware clearance (A, B, C)** — Screw heads and standoffs clear copper, vias, SMD bodies, and the antenna/tuning keepouts (check any mounting hole beside the tuning keepout).
  - **Why:** A screw or washer can short copper, crack a nearby ceramic part, or add metal beside the loop and shift resonance.
