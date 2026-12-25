# Pre-ordering checklist

Complete this checklist on Variants A, B, and C before placing the single capture-board order. Each item is a pass/fail check. Fabrication, RF, and assembly clearance targets live in [`clearance-checklist.md`](clearance-checklist.md) and are not repeated here.

Designators, net names, and file paths below match the current capture-board files. Variant scope is marked where a check does not apply to every board.

Related repository documents:

- [`docs/requirements.md`](../docs/requirements.md) — functional, interface, power, and manufacturing requirements
- [`hardware/README.md`](README.md) — variants, stackup, stuffing, ERC/DRC status, and fabrication files
- [`hardware/parts.md`](parts.md) — part selection, availability, and BOM/LCSC discrepancies
- [`docs/tools.md`](../docs/tools.md) — KiCad CLI commands and modular layout workflow
- [`docs/reference/part-specs/`](../docs/reference/part-specs/README.md) — stored datasheets

Repo skills that cover procedures used by this checklist:

- [`.agents/skills/kicad/SKILL.md`](../.agents/skills/kicad/SKILL.md) — schematic, PCB, ERC, DRC, and Gerber review
- [`.agents/skills/bom/SKILL.md`](../.agents/skills/bom/SKILL.md) — BOM fields, DNP rows, and LCSC coverage
- [`.agents/skills/lcsc/SKILL.md`](../.agents/skills/lcsc/SKILL.md) — LCSC stock, package, and JLCPCB library status
- [`.agents/skills/datasheets/SKILL.md`](../.agents/skills/datasheets/SKILL.md) — pin and limit data from stored PDFs
- [`.agents/skills/spice/SKILL.md`](../.agents/skills/spice/SKILL.md) — analog subcircuit checks when ngspice is available
- [`.agents/skills/emc/SKILL.md`](../.agents/skills/emc/SKILL.md) — decoupling, return path, and clock/RF layout screening
- [`.agents/skills/jlcpcb/SKILL.md`](../.agents/skills/jlcpcb/SKILL.md) and [`.agents/skills/pcbway/SKILL.md`](../.agents/skills/pcbway/SKILL.md) — fabricator capability and file format
- [`.agents/skills/jlc-production-review/SKILL.md`](../.agents/skills/jlc-production-review/SKILL.md) — BOM/CPL consistency

Do not place an order from this checklist alone. Passing ERC or DRC is not a substitute for the board review.

## A. Requirements, variant coverage, and board outline

- [ ] Variants A (`variant-a-455/`), B (`variant-b-10m7/`), and C (`variant-c-dc/`) together cover the intended receive fallbacks in [`hardware/README.md`](README.md) and meet [`docs/requirements.md`](../docs/requirements.md): separate 27.195 MHz path, receive first, shared-antenna isolation, FM/FSK and OOK capture outputs, about 8.27 kHz narrowband coverage plus wider and direct-conversion fallbacks, 3.3 V header interface, and single-order pre-assembly.
- [ ] Each board outline is 75 mm × 100 mm (width × height), or a larger outline that both JLCPCB and PCBWay can fabricate and assemble. The printed RF loop sits on a board edge that leaves the keepout, tuning parts, and `J301` usable.
- [ ] Module floorplanning is tidy and RF placement is compact enough that RF traces stay short. Shared modules keep the same relative placement across the variants that use them.

## B. Schematic, DRC, parity, and modularity

Run scriptable checks on one variant at a time. Copy `hardware/` into a temporary directory before `kicad-cli pcb drc --schematic-parity`, because that command can mutate sibling project files. Commands are in [`docs/tools.md`](../docs/tools.md) and [`AGENTS.md`](../AGENTS.md).

### Scriptable checks

- [ ] ERC on A, B, and C reports 0 errors. Current committed reports are in `variant-*/erc.rpt` and [`erc-drc-summary.json`](erc-drc-summary.json). Remaining `lib_symbol_mismatch` warnings on `Jumper` symbols are recorded in [`hardware/README.md`](README.md).
- [ ] DRC on A, B, and C reports 0 violations and 0 unconnected items, using saved zone fills. Current committed DRC: A has 0 unconnected items; B has 1; C has 2. Those unconnected items match the open ground pads listed below.
- [ ] `kicad-cli pcb drc --schematic-parity` passes on A, B, and C. Pass means PCB footprints use library prefixes, custom fields such as `LCSC` match the schematic, mounting holes `H1`–`H4` are accepted, and unconnected-pin net names match, including `U101` pad 4 (`unconnected-(U101-NC-Pad4)` on the schematic versus `<no net>` on the PCB if still mismatched).
- [ ] `python3 hardware/tools/modular_pcb.py verify-modules` reports that every variant matches its module definitions, with RF/LO/crystal/tuning/IF copper locked.

### Manual checks

- [ ] Cross-variant designator uniqueness: the same designator is used on more than one variant only for the same part in both function and specification, and in the same module where that applies. Variant-only parts stay in their own blocks (`FL701` / `FL702` / `JP701` / `C701` on A; `FL801` / `FL802` / `C802` on B; `D901` / `U951` on C).
- [ ] Deliberate RF, LO, crystal, loop, and tuning copper is locked (`SetLocked(True)`) or sits in a locked `PCB_GROUP` (`mod_*` or `mod_rf_locked`). Shared RF copper that is meant to be reused lives in `hardware/modules/pcb/*.json` rather than remaining unlocked for autorouting. Autorouting is used only on remaining unlocked non-RF nets.
- [ ] Antenna-loop and tuning 4-layer keepouts block non-antenna tracks, vias, and zone fills on `F.Cu`, `In1.Cu`, `In2.Cu`, and `B.Cu`. Current keepouts in `hardware/modules/pcb/antenna_rf.json` and on each PCB still have tracks allowed (`no_tracks`: false / `(tracks allowed)`), so this item fails until those keepouts block tracks.
- [ ] Clearances and `.kicad_pro` rule minima meet [`clearance-checklist.md`](clearance-checklist.md), including the recorded Board Setup gaps.
- [ ] Part-to-part SMD spacing is checked on A, B, and C. JLCPCB publishes recommended SMD spacing: [Minimum Spacing Requirements for SMD Components](https://jlcpcb.com/help/article/minimum-spacing-for-smd-components). PCBWay [assembly capabilities](https://www.pcbway.com/assembly-capabilities.html) do not list a part-to-part clearance. A [PCBWay layout article](https://www.pcbway.com/blog/PCB_Design_Layout/12_PCB_Layout_Guidelines_for_Better_Component_Placement_2801c08b.html) gives 0.3 mm between same-type SMT parts as a preliminary reference and states that the figure is not a manufacturing standard.
- [ ] Every IC ground pad connects to an inner ground plane, with no open islands. Specifically confirm `U201` pin 8 on B and C, and `U951` pin 2 on C. [`hardware/README.md`](README.md) currently records those pads as open.
- [ ] Outer-layer ground pours have no leftover islands on `F.Cu` or `B.Cu`. Ground vias stitch across signal crossings so return current is not forced around a split.
- [ ] Decoupling capacitors sit directly beside their IC supply and ground pins: `U101`, `U201`, `U402`, `U501` (A and B), `U601` (A and B) or `U951` (C), and the `SN74LVC1G3157` switches (`U202`, `U203`, `U301`).
- [ ] RF, LO, and IF traces are short, run over an unbroken ground reference, and stay clear of clocks, I2C, and digital control lines. Check `RX_IN`, `LO_RX`, `ANT`, `TX_RF`, `TX_SW`, `PA_IN`, `PA_OUT`, and, on A and B, `MIX_OUT` and `LIM_IN`.
- [ ] DNP footprints on RF nets stay in the circuit path where possible, rather than leaving open stubs. Check Variant A `FL702`, Variants A and B `R502`, `C303`–`C305`, and the unfitted transmit-amplifier pads (`U302`, `C306`, `C307`, `C308`, `L302`, `R303`).
- [ ] Mounting holes `H1`–`H4` leave screw-head and standoff clearance to copper, vias, SMD bodies, and the antenna/tuning keepouts. Check `H2` beside the tuning keepout on A, B, and C.

## C. Electrical, RF, and circuit checks

Use stored datasheets in [`docs/reference/part-specs/`](../docs/reference/part-specs/README.md). The datasheets and SPICE skills above cover extraction and simulation procedure.

- [ ] Si5351 `U201` crystal load on A, B, and C: fitted crystal `Y201` is `X322525MMB4SI` (`C70582`, 10 pF). Confirm the Si5351 internal load setting against that crystal. Datasheet guidance for 6 pF, 8 pF, and 10 pF crystals is to use the internal load and keep external capacitors at or below 2 pF. Current boards fit 18 pF `C203` and `C204`.
- [ ] `GALI-21+` bias from 3.3 V: envelope amplifier `U401` (`R404`, `L401`, `C403` / `C404`) on A, B, and C, and unfitted TX amplifier `U302` (`R303`, `L302`) if that option is kept. Confirm operating point, coupling-capacitor impedance at 455 kHz on Variant A, and current versus the external ESP32-C3 board 3.3 V regulator.
- [ ] External ESP32-C3 interface: confirm the current `J101` header versus a socketed footprint versus an onboard MCU and USB-C; record the exact board model and revision, exposed 3.3 V GPIO/ADC pinout, physical header layout, and 3.3 V regulator current margin. [`hardware/README.md`](README.md) currently uses a generic 1×12 header because the board model is unknown.
- [ ] Accidental 5 V on `J101`: `J101` pin 1 is `+3V3_HDR`. Confirm protection or keying so a 5 V USB jumper cannot reach the 3.3 V ICs. `J102` is the separate 5 V input.
- [ ] Printed 27.195 MHz loop load on A, B, and C: `C302`, `CV301`, DNP `C303`–`C305`, and DNP `L301`. Confirm loop inductance, capacitance range for resonance, and the effect of copper, clearance, nearby wire, and grounding. Confirm any DNP jumper options that change that load.
- [ ] `J301` external wire-antenna pad has mechanical strain relief for the attached lead.
- [ ] MC3361 mixer input match on A and B (`R501`, `C505`, `R301`). On Variant B, decide whether 10.7 MHz image rejection or preselection is required.
- [ ] Variant A ceramic discriminator `FL702`: check bandwidth and amplitude against the receive path. Decide keep DNP, fit a wider-bandwidth LCSC part, or drop the footprint. `FL702` reaches the audio path only if `JP701` is bridged.
- [ ] Variant A `FL701` behavior and ground/bypass handling if `R502` is populated.
- [ ] `BAT54S` second diode shorted on `D401` (A, B, and C) and `D901` (C): confirm intentional single-diode use versus a dual-diode or doubler option.
- [ ] Si5351 square-wave harmonics on the TX and LO paths (`LO_RX`, `TX_TONE0`, `TX_TONE1`) are filtered or attenuated enough for the receive and transmit circuits.
- [ ] Low-frequency filtering on `+3V3_RF` and `+3V3_A`: `FB101` and `FB102` are 600 Ω at 100 MHz. Confirm whether that filtering is enough below 100 MHz.
- [ ] Antenna switch `U301` (`SN74LVC1G3157`) off-isolation at 27.195 MHz when unused clocks are disabled during receive.

## D. Silkscreen and PCB art

- [ ] Silkscreen is on one side of the board only. Current bottom-legend Gerbers (`variant-*/fab/*-B_Silkscreen.gbo`) contain no drawn features.
- [ ] Module reference designators are visible, legible, and cleanly placed on `F.Silkscreen`. Module boundaries or groupings are marked. `H1`–`H4` references currently sit on `F.Fab`.
- [ ] Header and jumper silkscreen labels align with the physical pins they name. On A, B, and C, `J102` is at y = 46 mm with 2.54 mm pitch, while the `5V` and `GND` labels are at y = 43.2 mm and y = 51.2 mm.
- [ ] `AE301` is a printed copper loop, excluded from BOM and CPL. Confirm whether the `AE301` silkscreen reference is removed, and whether the `27MHz LOOP` text stays.
- [ ] Any required PCB art, logos, or non-label markings are present, or their absence is confirmed.

## E. Stackup, manufacturing outputs, and part verification

- [ ] Each project is 4 copper layers and 1.6 mm, with `In1.Cu` named `GND` and `In2.Cu` named `GND2`. KiCad stackup and `variant-*/fab/*-job.gbrjob` dielectric and copper thicknesses match the intended fabricator. For JLCPCB `JLC04161H-7628` that is 0.2104 mm prepreg, 1.065 mm core, and 0.0152 mm inner copper. Current job files still use KiCad’s equal 0.48 mm dielectrics and 0.035 mm copper on every layer. If ordering from PCBWay, compare against PCBWay’s standard 4-layer 1.6 mm stackup.
- [ ] Multi-source part validation: existing parts are checked against more than one independent source; new parts are compared across sources before they are added; any specification conflict is resolved and recorded at the use site in [`hardware/parts.md`](parts.md) or [`docs/reference/part-specs/README.md`](../docs/reference/part-specs/README.md) so a later review does not re-flag a settled conflict; parts with unresolved conflicts are not used. Use the BOM, LCSC, and datasheet skills above for the lookup procedure.
- [ ] Every fitted part, and every intended DNP part, has a confirmed LCSC number, MPN, value, and package that match the footprint. Current BOM LCSC fields are empty for DNP `C305` (220 pF 0603, A/B/C), fitted `C701` (180 pF 0603, Variant A), fitted `C505` (68 pF 0603, Variants A and B), and DNP `FL802` (10.7 MHz 280 kHz, 3-pin 7.0 × 3.0 mm, Variant B). Details are in [`hardware/parts.md`](parts.md).
- [ ] Gerbers, drill files, `.gbrjob`, BOM, and CPL for A, B, and C are exported and inspected. DNP footprints are excluded from CPL (`--exclude-dnp`) and marked do-not-place on BOM upload. CPL uses KiCad’s Y-axis sign, matching the fabricator KiCad import option. BOM columns remain `Comment,Designator,Footprint,LCSC,Qty,DNP`. The production-review skill checks BOM/CPL consistency.
- [ ] Solder-jumper defaults: `JP101` pre-bridged pads 1–2; `JP301`–`JP303` open; Variant A `JP701` open.

## F. Vendor order placement

- [ ] Live stock, pricing, and lead time are checked for every fitted part on A, B, and C. Recheck `C7501268` (`J101`), `C125363` (`CV301`), and JLCPCB library-only `C1002` (`FB101` / `FB102`) against [`hardware/parts.md`](parts.md).
- [ ] Footprint and pin-1 orientation are previewed in the fabricator assembly viewer for every placed part.
- [ ] Through-hole versus SMD assembly is confirmed, including whether `J101` and `J102` are factory-fitted or left for hand soldering.
- [ ] Each variant is uploaded as a separate PCB + assembly order, not paneled with the other variants, in one checkout, at the fabricator minimum order quantity. Do not write a numeric assembled-board quantity into the hardware documentation.

## References

- [JLCPCB 4-layer capabilities](https://jlcpcb.com/features/4-layer-pcb)
- [JLCPCB SMD spacing](https://jlcpcb.com/help/article/minimum-spacing-for-smd-components)
- [PCBWay capabilities](https://m.pcbway.com/capabilities.html)
- [PCBWay assembly capabilities](https://www.pcbway.com/assembly-capabilities.html)
