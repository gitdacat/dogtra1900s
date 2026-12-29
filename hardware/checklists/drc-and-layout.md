# Schematic, DRC, parity, and layout

See [`INDEX.md`](INDEX.md) for completion order, scoring rules (`pass`/`fail` vs. `pass`/`fix`/`accept-risk`), shared notes, and skill pointers. Clearance targets are in [`clearance.md`](clearance.md).

> **How to run:** Run scriptable checks on one variant at a time (commands are in [`docs/tools.md`](../../docs/tools.md) and [`AGENTS.md`](../../AGENTS.md)). Copy `hardware/` into a temporary directory before running `kicad-cli pcb drc --schematic-parity`, because that command can mutate sibling project files.

## Scriptable checks

- [ ] **ERC — 0 errors (A, B)** — Inspect the committed reports in `variant-a-455/erc.rpt`, `variant-b-iq/erc.rpt`, and [`erc-drc-summary.json`](../erc-drc-summary.json), and review any remaining warnings against [`hardware/README.md`](../README.md) (KiCad 10.0.9 verified baseline: `0` errors and `6` pre-existing `Jumper` `lib_symbol_mismatch` warnings on both `a455` and `biq`).
  - **Why:** Catches unconnected or conflicting schematic pins before fabrication.
- [ ] **DRC — 0 violations, 0 unconnected items (A, B)** — Run using saved zone fills on `variant-a-455/dogtra-rx-a455.kicad_pcb` and `variant-b-iq/dogtra-rx-biq.kicad_pcb`, inspect the committed DRC reports and [`erc-drc-summary.json`](../erc-drc-summary.json), and resolve any violation or unconnected pad before ordering.
  - **Why:** Prevents copper, hole, and connectivity errors from reaching the fabricator.
- [ ] **Schematic-to-PCB parity passes (A, B)** — Run `kicad-cli pcb drc --schematic-parity` in a temporary copy of `hardware/` and confirm `0` parity errors on both `a455` and `biq`.
  - **Criteria:** `pass` when PCB footprints use library prefixes, custom fields such as `LCSC` match the schematic, mounting holes are accepted, and unconnected-pin net names match between schematic and PCB (including unused regulator pins in `header_power`).
  - **Why:** Ensures the PCB matches the schematic described by the BOM and assembly files.
- [ ] **Module sync passes (A, B)** — Run `modular_pcb.py verify-modules` (using KiCad's bundled Python) and confirm both `a455` and `biq` match their module definitions with RF/LO/crystal/tuning/IF/I-Q copper locked.
  - **Why:** Keeps shared and variant-specific RF copper deliberate and out of the autorouter.
- [ ] **Automated RF, keepout, SPICE, budget, parts, and checklist regression checks pass (A, B)** — Run `validate_rf.py all` (using KiCad's bundled Python), `python3 hardware/tools/check_parts.py check --strict`, and `python3 hardware/tools/check_checklists.py`.
  - **Why:** Re-verifies loop geometry, paste exclusion, strain relief, 3.3 V envelope/doubler biasing, TX LPF/DC block, Variant A 455 kHz IF/quad tank, Variant B quadrature I/Q SDR chain, keepout rogue-track blocking on `F.Cu` and `B.Cu`, 3.3 V power and 10 m link budgets, strict part provenance, and designator-free checklist lint in non-mutating passes.

## Manual checks

- [ ] **Board outline, stackup, and antenna edge (A, B)** — Each board outline is 75 mm × 100 mm (width × height), or a larger outline within JLCPCB (primary) and PCBWay (backup) fabrication and assembly capability, using the pinned 4-layer 1.6 mm JLCPCB `JLC04161H-7628` stackup in `.kicad_pcb` and analyses (with layer thicknesses exported to `.gbrjob`), and placing the printed 27.195 MHz loop antenna (`antenna_rf`) on an edge that keeps its keepout, shunt tuning capacitors, trimmer capacitor, and external wire-antenna pad usable.
  - **Why:** Keeps the loop clear of nearby copper while preserving the wire-antenna fallback.
- [ ] **Module floorplanning and compact RF placement (A, B)** — Floorplanning is tidy, RF placement is compact enough that RF traces stay short, and shared modules (`header_power`, `si5351_clock`, `antenna_rf`, `envelope`) keep the same relative placement across Variants A and B.
  - **Why:** Long RF runs pick up digital noise and add stray capacitance that detunes 27.195 MHz nodes.
  - **Criteria:** `pass` if RF blocks sit next to the parts they feed; `fix` if an RF net must detour around unrelated circuitry; `accept-risk` only if a remaining longer run stays over unbroken ground and clear of clocks and I2C.
- [ ] **Cross-variant designator uniqueness (A, B)** — The same designator is used across variants only for the same part in both function and specification, and in the same shared module (`header_power`, `si5351_clock`, `antenna_rf`, `envelope`).
  - **Variant-only blocks:** `mc3361_core` (`501+`), `audio_superhet` (`601+`), and `if_455` (`701+`) on Variant A (`a455`); `rx_iq_sdr` (`801+`) on Variant B (`biq`).
  - **Why:** Prevents a shared designator from hiding a different part on the other variant.
- [ ] **Locked RF copper and autorouter boundaries (A, B)** — Deliberate RF, LO (`LO_RX`, `LO_I`, `LO_Q`, `LO_QB`), crystal, loop, tuning, IF, and I/Q RF feed tracks and vias are locked with `SetLocked(True)` and placed in their module `PCB_GROUP` (`mod_*` or `mod_rf_locked`).
  - **Check:** Specctra DSN exports `(type fix)` from `item.IsLocked()`, not from group membership alone. Reusable RF copper lives in `hardware/modules/pcb/*.json` rather than remaining unlocked for autorouting; autorouting runs only on remaining unlocked non-RF nets.
  - **Why:** Unlocked RF copper can be rerouted into longer or noisier paths.
- [ ] **Antenna-loop keepouts (A, B)** — Meet the split 4-layer keepout rules in [`clearance.md`](clearance.md).
  - **Check:** Verify `hardware/modules/pcb/antenna_rf.json` defines `loop_keepout_planes_back` (`In1.Cu`/`In2.Cu`/`B.Cu`, `no_tracks: true`) and `loop_keepout_fcu` (`F.Cu`, enforced by `.kicad_dru` rule `loop_keepout_fcu_no_rogue_tracks`), and verify `validate_rf.py keepout-proof` passes.
- [ ] **Clearances and `.kicad_pro` rule minima (A, B)** — Meet the targets and KiCad Board Setup rule checks in [`clearance.md`](clearance.md).
  - **Why:** DRC minima looser than the fabrication floor will not catch a fab reject.
- [ ] **Part-to-part SMD spacing (A, B)** — Check component spacing against fabricator guidance:
  - **JLCPCB (primary)** ([Minimum Spacing Requirements for SMD Components](https://jlcpcb.com/help/article/minimum-spacing-for-smd-components)): live recommended minima include `0.15 mm` for 0201/0402 pairs, `0.18 mm` for 0603–0603, `0.5 mm` for SOP/SOIC–SOP/SOIC, and `1.0 mm` beside QFN.
  - **PCBWay (backup):** [Assembly capabilities](https://www.pcbway.com/assembly-capabilities.html) still publish no part-to-part clearance. A [PCBWay layout article](https://www.pcbway.com/blog/PCB_Design_Layout/12_PCB_Layout_Guidelines_for_Better_Component_Placement_2801c08b.html) cites `0.3 mm` between same-type SMT parts as a preliminary reference and states that it is not a manufacturing standard.
  - **Why:** Parts placed too close together can tombstone, bridge, or block rework.
- [ ] **IC ground-pad connectivity (A, B)** — Every IC ground pad connects to an inner ground plane with no open islands (check the current PCB and [`hardware/README.md`](../README.md)).
  - **Why:** An ungrounded IC will not run.
- [ ] **4-layer grounding priority (A, B)** — Inner reference planes and outer-layer pours meet the inner-plane and outer-island rules in [`clearance.md`](clearance.md).
- [ ] **Decoupling capacitor placement (A, B)** — Capacitors sit directly beside their IC or active-stage supply and ground pins:
  - Local 3.3 V regulator (`header_power`), `Si5351A` clock generator and TX/FSK switches (`si5351_clock`), T/R switch (`antenna_rf`), envelope RF stage (`+3V3_RF`) and op-amp (`envelope`), Variant A `MC3361B` receiver, `470 µH` quadrature tank `+3V3_RF` return, and audio op-amp (`mc3361_core`, `if_455`, `audio_superhet`), and Variant B RF buffer, `SN74LVC74ADR` quadrature divider, `SN74LVC1G3157` commutating mixers, `MCP6001T-I/OT` `VREF_IQ` buffer, and `TLV9062IDR` dual baseband op-amp (`rx_iq_sdr`).
  - **Why:** A long supply loop lets switching current modulate the RF and analog rails.
  - **Criteria:** `pass` if each capacitor is at the pin pair it serves; `fix` if it sits on the far side of the IC or shares a long common feed.
- [ ] **RF, LO, and IF/I-Q feed traces (A, B)** — Keep feed traces short, over an unbroken ground reference with adjacent ground return-path stitching vias at RF layer transitions, and clear of clocks, I2C, and digital control lines:
  - **Nets:** Shared `RX_ANT`, `RX_IN`, `LO_RX`, `ANT_SW`, `TX_SW`, `TX_LPF1`, `TX_RF`, `ENV_SRC`, `ENV_BUF_IN`, `ENV_BUF_E`, `LNA_IN`, `LNA_E`, `LNA_OUT`, `ENV_RF`; Variant A `LO_ATT`, `MC_OSC1`, `MC_OSC2`, `MIX_OUT`, `LIM_IN`, `IF_BYP`, `IF_TERM_IN`, `IF_TERM_OUT`, `QUAD`, `QUAD_DAMP`, plus quadrature capacitor-bank and filter-ground jumper nodes; and Variant B `BUF_IN`, `BUF_E`, `BUF_OUT`, `RF_MIX`, `MIX_I_RF`, `MIX_Q_RF`, `MIX_IP`, `MIX_IN`, `MIX_QP`, `MIX_QN`, `LO_I`, `LO_Q`, `LO_QB`. Keep them separate from the printed loop and its `ANT` feed bus, where the 4-layer keepouts intentionally clear inner and back copper (while the shunt tuning bank sits over solid ground planes for clean pad returns).
  - **Why:** Extra length, missing return vias, and nearby digital edges add loss, coupling, and LO leakage into the receive path.
  - **Criteria:** `pass` if feed nets take the short path over solid `GND`/`GND2` with return vias near RF layer transitions; `fix` if they run beside `I2C_SDA`, `I2C_SCL`, `FSK_SEL`, `TX_EN`, or `RX_MUTE` without extra spacing.
- [ ] **No open stubs on RF bypass or attenuator solder jumpers (A, B)** — Confirm dead RF/IF DNP footprints stay eliminated and compact bare-copper solder jumpers sit inline or symmetrically without 27.195 MHz dead-end stubs.
  - **Check:** Confirm the unfitted transmit amplifier stage is absent from `antenna_rf`, archived crystal load capacitors are absent from `si5351_clock`, the blacklisted ceramic discriminator is absent from `if_455`, the `envelope` amplifier bypass solder jumper sits inline on `ENV_SRC` and `ENV_RF`, Variant A's `RX_IN` fallback envelope-tap jumper and `MIX_OUT`-to-`LIM_IN` IF-bypass jumper add negligible stub loading, and Variant B's optional `-17.5 dB` mixer step-attenuator jumpers sit symmetrically on the differential baseband outputs `MIX_IP`/`MIX_IN` and `MIX_QP`/`MIX_QN`.
  - **Why:** An open 27.195 MHz stub or asymmetric mixer branch adds stray capacitance, unintended coupling, or I/Q phase imbalance.
  - **Criteria:** `pass` if 27.195 MHz jumper pads sit inline or symmetrically with negligible loading and dead DNP footprints remain removed; `fix` if a 27.195 MHz pad hangs off an RF net as an asymmetric dead-end spur.
- [ ] **Mounting-hole hardware clearance (A, B)** — Screw heads and standoffs clear copper, vias, SMD bodies, and the antenna-loop keepouts (check any mounting hole beside the loop keepout).
  - **Why:** A screw or washer can short copper, crack a nearby ceramic part, or add metal beside the loop and shift resonance.
