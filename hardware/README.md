# Dogtra 1900S capture hardware

PCB and hardware files only. No firmware is included.

Each board is a 27.195 MHz RF section with a labeled 2.54 mm header for the owner's external ESP32-C3 board. There is no ESP32 module and no USB-C connector on these PCBs. The exact model of the owner's ESP32-C3 board is unknown, so the interface is a generic pin header rather than a footprint for one development board.

The ESP32-C3 radio is 2.4 GHz only. It does not receive or transmit 27.195 MHz.

## Chosen hardware approach and tools

- **Design and verification tools:** **KiCad 10** (`kicad-cli`, Schematic/PCB Editors, PCB Design Blocks, and bundled Python `pcbnew`) is the chosen CAD toolset, paired with **Grok Build** for board reviews (see [`docs/tools.md`](../docs/tools.md)). Committed files in `variant-*/` and `lib/` are in KiCad 10 format.
- **External ESP32-C3 over generic header:** The RF capture boards currently connect to an external 3.3 V ESP32-C3 board over a labeled 1×12 2.54 mm header (`J101`) carrying 3.3 V power, ground, I2C, TX/RX control signals, and 0–2.5 V conditioned analog outputs, with no onboard ESP32 or USB-C. Revisiting external header vs. onboard MCU ([#50](https://github.com/gitdacat/dogtra1900s/issues/50)) and confirming the exact ESP32-C3 board model and 3.3 V current budget ([#51](https://github.com/gitdacat/dogtra1900s/issues/51)) are tracked separately.
- **Single-order pre-assembled multi-variant coverage:** The capture-board design finishes in a single JLCPCB or PCBWay pre-assembled order with no reorder, ordering the minimum order of each variant as separate designs in one checkout. Solder jumpers and DNP footprints handle minor circuit options on one board, while separate board variants cover incompatible receive architectures (currently three variants: A 455 kHz narrow-IF superhet, B 10.7 MHz wide-IF superhet, and C direct conversion; the number of variants is not fixed).
- **Board outline:** Currently **75 mm × 100 mm** (width × height). If modular placement or RF routing requires more area, a larger outline within JLCPCB and PCBWay manufacturing and assembly capability may be used.
- **4-layer stackup:** 4 copper layers at 1.6 mm thickness (`F.Cu` top signal, `In1.Cu GND` plane, `In2.Cu GND2` plane, `B.Cu` bottom signal) targeting JLCPCB `JLC04161H-7628` and the regular PCBWay 4-layer 1.6 mm stackup, with split 4-layer keepouts under the printed loop and its `ANT` feed bus while the shunt tuning capacitor bank sits over the ground planes for clean pad returns (fixing the `.kicad_pcb` / `.gbrjob` stackup metadata is tracked in [#17](https://github.com/gitdacat/dogtra1900s/issues/17)).
- **Module-at-a-time layout and locked RF routing:** Edits target one functional module at a time across variants using shared hierarchical `.kicad_sch` sub-sheets and reusable PCB module definitions in [`modules/`](modules/), KiCad 10 `PCB_GROUP` containers (`mod_*`), locked (`SetLocked(True)`) RF/LO/crystal/IF copper, and incremental in-place updates via [`tools/modular_pcb.py`](tools/modular_pcb.py) with bounded Freerouting 2.6+ only on unlocked non-RF glue nets (workflow details in [`docs/tools.md`](../docs/tools.md)).

## Folder layout

- [`README.md`](README.md) — board stackup, variants, power, header pinout, circuit overview, stuffing/DNP roles, ERC/DRC status, and fabrication files.
- [`parts.md`](parts.md) — component selection, alternate candidates, rejected parts, pre-assembly availability notes, and BOM/LCSC discrepancies.
- [`checklists/`](checklists/INDEX.md) — pre-production, clearance, and ordering checklists for Variants A, B, and C.
- [`modules/`](modules/) — shared hierarchical schematic sub-sheets (`*.kicad_sch`), module registry ([`manifest.json`](modules/manifest.json)), and relative-coordinate PCB module definitions (`pcb/*.json`).
- `variant-a-455/`, `variant-b-10m7/`, `variant-c-dc/` — KiCad 10 projects, hierarchical root schematics, variant-specific sub-sheets, PCBs, `erc.rpt` / `drc.rpt` reports, and `fab/` manufacturing outputs for each variant.
- [`lib/`](lib/) — custom KiCad symbol (`dogtra.kicad_sym`) and footprint (`dogtra.pretty/`) libraries shared across variants.
- [`renders/`](renders/) — top and bottom 3D board renders (`*-top.png`, `*-bottom.png`).
- [`tools/`](tools/) — incremental modular PCB CLI ([`modular_pcb.py`](tools/modular_pcb.py)), non-mutating RF/keepout/SPICE validator ([`validate_rf.py`](tools/validate_rf.py)), and checklist linter ([`check_checklists.py`](tools/check_checklists.py)).
- [`erc-drc-summary.json`](erc-drc-summary.json) — combined ERC/DRC output summary updated per variant by `modular_pcb.py build`.

## Modular structure

Each variant's root schematic (`variant-*/dogtra-rx-*.kicad_sch`) instantiates shared hierarchical sub-sheets from [`modules/`](modules/) plus its own variant-specific sub-sheets. On the PCB, every module maps to a named KiCad `PCB_GROUP` (`mod_<module>`) and a relative-coordinate definition in `modules/pcb/<module>.json`, while all RF/LO/crystal/tuning/IF tracks and vias stay locked (`SetLocked(True)`) so Specctra DSN exports them as `(type fix)`.

| Module | Ref block | Schematic sub-sheet | PCB group | Used by |
| --- | --- | --- | --- | --- |
| Header and power | `101+` | `modules/header_power.kicad_sch` | `mod_header_power` | A, B, C |
| Si5351 clock and TX switches | `201+` | `modules/si5351_clock.kicad_sch` | `mod_si5351_clock` | A, B, C |
| Antenna loop, switches, and tuning | `301+` | `modules/antenna_rf.kicad_sch` | `mod_antenna_rf` | A, B, C |
| Envelope detector | `401+` | `modules/envelope.kicad_sch` | `mod_envelope` | A, B, C |
| MC3361 superhet core | `501+` | `modules/mc3361_core.kicad_sch` | `mod_mc3361_core` | A, B |
| Superhet audio conditioning | `601+` | `modules/audio_superhet.kicad_sch` | `mod_audio_superhet` | A, B |
| 455 kHz IF filter and discriminator | `701+` | `variant-a-455/if_455.kicad_sch` | `mod_if_455` | A |
| 10.7 MHz IF filter and quadrature tank | `801+` | `variant-b-10m7/if_10m7.kicad_sch` | `mod_if_10m7` | B |
| Direct conversion detector | `901+` | `variant-c-dc/rx_direct_conv.kicad_sch` | `mod_rx_direct_conv` | C |
| Direct conversion audio conditioning | `951+` | `variant-c-dc/audio_dc.kicad_sch` | `mod_audio_dc` | C |

Board-level and legacy locked RF tracks/vias (`locked_rf_nets`) stay locked (`SetLocked(True)`) in `mod_rf_locked` until moved into a shared module's deliberate copper. Module boundaries, origins, and `locked_rf_nets` are tracked in [`modules/manifest.json`](modules/manifest.json), and `modular_pcb.py verify-modules` checks that every variant matches its module definitions with zero unlocked RF copper.

## Board size and stackup

Each board is currently 75 mm × 100 mm (width × height); a larger size within JLCPCB and PCBWay manufacturing and assembly capability may be used if layout requires it. The printed 27 MHz loop is 28 mm × 18 mm.

The boards are 4 copper layers and 1.6 mm thick, matching the JLCPCB `JLC04161H-7628` stackup and the regular PCBWay 4-layer 1.6 mm stackup:

| Layer | Name | Copper | Role |
| --- | --- | --- | --- |
| L1 | F.Cu | 1 oz | Top signal |
| L2 | In1.Cu | 0.5 oz or 1 oz | Ground plane, named GND |
| L3 | In2.Cu | 0.5 oz or 1 oz | Ground plane, named GND2 |
| L4 | B.Cu | 1 oz | Bottom signal |

Ground is poured on all four copper layers. Split 4-layer keepouts under the printed loop (`loop_keepout_planes_back` on `In1.Cu`/`In2.Cu`/`B.Cu` with `no_tracks: true`, plus `loop_keepout_fcu` on `F.Cu` enforced by `.kicad_dru` rule `loop_keepout_fcu_no_rogue_tracks`) keep ground planes, vias, and non-antenna tracks out of the loop area on all four layers.

## Variants

The capture-board design is finished in a single order. There must never be a reorder. More than one board variant is included so that the one order covers the cases that could fail. The number of variants is not fixed. There can be more or fewer than three. Differences that a jumper or a DNP footprint can cover stay on one board; receive paths that stuffing options cannot cover need separate circuits. Separate designs cost more in setup and assembly fees than one design, and that extra cost is accepted so the single order covers the cases that could fail.

The current hardware files contain these variants:

| Variant | Folder | Receive path | Why it exists |
| --- | --- | --- | --- |
| A | `variant-a-455/` | MC3361 superhet, 455 kHz IF, 17.5 kHz ceramic filter | Narrow IF. The SWN-1900S filing lists a 20 dB bandwidth of about 8.27 kHz, so 17.5 kHz passes that listed signal with some margin. The remote in hand has not been measured. |
| B | `variant-b-10m7/` | MC3361 superhet, 10.7 MHz IF, 180 kHz ceramic filter | Wide IF. Covers unknown tone spacing if 17.5 kHz is too narrow. Image rejection is weaker; that is acceptable for a nearby bench capture. |
| C | `variant-c-dc/` | Direct conversion: diode product detector plus envelope detector | Does not depend on MC3361, a ceramic IF filter, or a discriminator. Useful if the superhet guess is wrong, or if the keying is on-off. |

UA31136 / LCSC C127028 was out of stock and is TSSOP-16, not a drop-in for the SOIC-16 MC3361. It is not a fourth board.

## Power

J101 pin 1 expects **3.3 V** from the external ESP32-C3 board, with ground on pins 2 and 12. Do not feed 5 V into J101.

The default supply is J101 3.3 V through solder jumper JP101, bridged from pad 1 to pad 2. J102 is a separate 5 V input. ME6211 U101 makes a local 3.3 V rail from that 5 V. To use the fallback, move the JP101 bridge from pads 1-2 to pads 2-3. Do not bridge all three pads, and do not feed 5 V into J101. The two 3.3 V sources must not be connected together.

Header or LDO 3.3 V enters `+3V3`. Ferrite `FB101` feeds the RF rail `+3V3_RF`. Ferrite `FB102` feeds the analog rail `+3V3_A`.

The external board must be able to supply the radio section. Keep the two grounds common.

## Header pinout

The pinout is the same on variants A, B, and C. Pin 1 is the square pad, marked on the silkscreen.

| Pin | Label | Net | Use |
| --- | --- | --- | --- |
| 1 | 3V3 | `+3V3` | 3.3 V input from the external ESP32-C3 board |
| 2 | GND | `GND` | Ground |
| 3 | SDA | `I2C_SDA` | I2C data to the Si5351, 4.7 kOhm pull-up on this board |
| 4 | SCL | `I2C_SCL` | I2C clock to the Si5351, 4.7 kOhm pull-up on this board |
| 5 | AUDIO | `ADC_AUDIO` | Buffered discriminator or detector output |
| 6 | ENV | `ADC_ENV` | Envelope / amplitude detector, divided into the ADC range |
| 7 | FSK | `FSK_SEL` | Selects transmit tone 0 or tone 1, pulled up |
| 8 | TXEN | `TX_EN` | Enables the transmit path, pulled down so the default is receive |
| 9 | MUTE | `RX_MUTE` | MC3361 mute on A and B. On C the pin is pulled to ground and is not a radio control |
| 10 | SPARE | `ADC_SPARE` | Raw discriminator or detector audio before the buffer |
| 11 | Q | `ADC_Q` | Spare ADC, biased at 1.10 V |
| 12 | GND | `GND` | Ground |

Wire these signals to 3.3 V GPIOs on the external board using 2.54 mm jumper wires, matching 3.3 V, ground, and the signal names on the silkscreen. AUDIO, ENV, SPARE, and Q are analog outputs for a 3.3 V ESP32-C3 ADC. The ADC effective range used here is 0 to 2.5 V, and none of these pins is driven above 3.3 V.

## Analog levels at the header

MC3361B pin 13 is Scan Control, not RSSI. The datasheet gives scan low as 0 to 0.4 V and scan high as at least 3.0 V, typically 3.5 V at VCC 4.0 V. At 3.3 V the same pin rises to about 0.5 V below the supply. That output is left unconnected. A divider would have made the voltage safer, but it still would not have been signal strength.

| Pin | A and B | C |
| --- | --- | --- |
| AUDIO | Filtered discriminator audio, AC-coupled and biased at 1.10 V. Typical filtered audio is 800 mVpp, so the header sits near 0.70 to 1.50 V. | Product-detector audio, AC-coupled, attenuated, and biased at 1.10 V. The series resistor keeps a large detector swing inside 0 to 2.5 V. |
| ENV | Default tap is `LIM_IN` (`10 nF` `C507`), after the mixer and IF filter, referenced to `GND` by `100 kΩ` bleed `R411`. A 3.3 V two-stage `MMBT3904` front-end (`Q402` emitter-follower buffer + `150 Ω` `R413` + `Q401` common-emitter gain stage, locally decoupled on `+3V3_RF` by `C407`, `100 nF` coupling) feeds the `BAT54S` Greinacher voltage-doubler detector (`D401`), then an op-amp (`U402`) and a 10 kOhm / 20 kOhm divider. `R507` is the `RX_IN` fallback and is open by default. `R405` bypasses the NPN stage inline on both `ENV_SRC` and `ENV_RF` and is open by default. The divider keeps the header at or below 2.20 V. | Same 3.3 V two-stage `MMBT3904` front-end, `BAT54S` voltage-doubler detector, and divider, tapping `RX_IN` through `1 nF` C0G (`C904`). |
| SPARE | Raw pin-9 audio, AC-coupled and biased at 1.10 V. Typical pin-9 audio is 1.4 Vpp, so the header sits near 0.40 to 1.80 V. | Detector audio, AC-coupled, attenuated, and biased at 1.10 V. |
| Q | Unused, biased at 1.10 V by 20 kOhm / 10 kOhm. | Unused, biased at 1.10 V. |

The envelope pin is an amplitude indication. It is not a calibrated RSSI meter.

## What is common

Background design notes (Si5351 I2C timing, LO/IF notes, antenna sizing) are in [`docs/design-notes.md`](../docs/design-notes.md).

- Si5351A clock generator with 10 pF 25 MHz crystal `Y201` (external load caps `C203`/`C204` DNP; firmware must select the Si5351 internal 10 pF load in register 183). CLK0 is the receive local oscillator. CLK1 and CLK2 are the two later transmit tones.
- `FSK_SEL` switches CLK1/CLK2 through a 74LVC1G3157, so a short bit does not have to wait for an I2C frequency write.
- `TX_EN` enables the transmit path through `100 Ω` series damping resistor `R201` (holding Si5351A `CLK1`/`CLK2` RMS current below `8 mA` when tuned — `~5.8 mA` tuned, `~9.4 mA` detuned, thermally safe for the `50 Ω` driver) and a 5th-order ~35 MHz 0603 TX low-pass harmonic filter (`C312`/`C314` `100 pF`, `C313` `220 pF`, orthogonal `L303`/`L304` `330 nH`) before T/R switch `U301`. Default is receive. Transmit stays unused until captures are decoded.
- Shared antenna through 74LVC1G3157 `U301` followed by post-switch `1 nF` C0G DC-blocking capacitor `C311` (`ANT_SW` to `ANT`), eliminating DC current into the grounded 1-turn loop and keeping `U301` centered inside `[0, 3.3 V]` during TX (firmware should disable `CLK1`/`CLK2` low `>= 2 µs` before deasserting `TX_EN` to eliminate TX-to-RX discharge transients into `RX_IN`).
- Printed 27 MHz 1-turn `ANT`-to-`GND` loop (`AE301`, `28 × 18 mm` centerline / `29 × 19 mm` outer copper, `1.0 mm` 1 oz trace with `R = 2.5 mm` rounded corners, `498.63 mm²` centerline area, `87.71 mm` centerline perimeter) with rounded/mitered `ANT` bends. Ground is kept out under the printed loop on all four copper layers. Using the Grover/Paul flat-strip rectangular-loop formula on the `28 × 18 mm` centerline (`~69.6 nH` sharp-corner RF) scaled for `R = 2.5 mm` rounded corners gives free-space `L_0 ≈ 67.4 nH` (`C_res ≈ 509 pF` at `27.195 MHz`); accounting for `10–20%` eddy-current inductance reduction from the surrounding 4-layer ground pours outside the keepout yields `L_eff ≈ 54–61 nH` (`C_res ≈ 565–636 pF`).
- Pre-assembled tuning bank: trimmer `CV301` (`8–40 pF`, `JZ400HV`, `C3273268`), fixed `C302` (`330 pF`), and five pre-assembled 0603 C0G capacitors (`C303` `22 pF`, `C304` `33 pF`, `C305` `220 pF`, `C309` `68 pF`, `C310` `100 pF`) selectable via open solder jumpers `JP301`–`JP305` (`338–813 pF` total, zero loose-part soldering). At `27.195 MHz`, `338–813 pF` resonates `42.1–101.3 nH` with `+10 pF` minimum step overlap, bracketing both the free-space (`509 pF`) and loaded (`565–636 pF`) loop estimates with margin for board/stray tolerances.
- Through-hole wire-antenna fallback pad `J301` (`WIRE_PAD`, `2.2 mm` pad / `1.0 mm` PTH drill) paired with an adjacent `1.6 mm` NPTH strain-relief anchor hole (loop insulated wire through the NPTH hole before soldering into the PTH pad).
- Discriminator or detector audio, a raw audio spare, and an envelope detector, all conditioned for the ESP32-C3 ADC range.
- Test pads: 3V3, GND, SDA, SCL, AUDIO, ENV, TXEN, FSK, MUTE.
- A power LED on the 3.3 V rail.

## Default stuffing and DNP parts

This section tracks circuit-level stuffing and DNP roles by designator. Part selection, alternate MPN/LCSC candidates, rejected parts, availability notes, and BOM/LCSC discrepancies are in [parts.md](parts.md); component datasheets are in [`docs/reference/part-specs/`](../docs/reference/part-specs/INDEX.md).

Populated by default:

- Variant A: FL701 = HCCF2-455.000-LTCAUL, 17.5 kHz, C55862935. The footprint lands input and output on the top corners and ground on the bottom center. L701 = 680 µH quadrature inductor.
- Variant B: FL801 = HCCF3-10.700-LTCVS3L, 180 kHz, C19191232. L801 = 4.7 µH quadrature inductor.
- Variant A and B: two-stage `MMBT3904` 3.3 V envelope front-end (`Q402` emitter-follower buffer + `R413` `150 Ω` + `Q401` common-emitter stage + `R411` `100 kΩ` bleed + `C407` `+3V3_RF` decoupling) and `BAT54S` Greinacher voltage-doubler detector (`D401`: pin 1 to `GND`, pin 3 to `ENV_RF`, pin 2 to `ENV_RAW`) on the `LIM_IN` path (`10 nF` `C507`). `R507` is the `RX_IN` fallback and is open by default.
- Variant C: no MC3361 and no ceramic IF filter. `Q901` (`MMBT3904`, `R905`–`R908`, `C902`/`C905`) provides unilateral RF buffering from `RX_IN` into the diode mixer, reducing backward `LO_RX` leakage onto `RX_IN` and `ANT` by ~20 dB. `D401` is wired as the same `BAT54S` Greinacher voltage doubler behind `Q402`/`Q401` on the `1 nF` C0G (`C904`) `RX_IN` tap; `D901` intentionally ties pins 2 and 3 as a single-diode product detector because `LO_RX` supplies DC bias through `R901`/`R904`.

Unpopulated by default:

- C203, C204 (Variants A, B, and C): 18 pF Si5351 external crystal load capacitors (unfitted because `Y201` is 10 pF and firmware must select the Si5351 internal 10 pF load in register 183; `F.Paste` cleared on pads).

- R502 (Variants A and B): 0 Ω IF-filter bypass, if the fitted filter is too narrow.
- R507 (Variants A and B): 0 Ω `RX_IN` envelope-detector fallback tap (routed inline on `RX_IN`).
- R405: 0 Ω envelope-amplifier bypass (routed inline on both `ENV_SRC` and `ENV_RF`).
- Variant A FL702: ceramic discriminator, unfitted. Pad 3 is the audio output and reaches the audio path only if JP701 is bridged.
- Variant A C702 and Variant B C802: alternate quadrature capacitor (100 pF on A, 33 pF on B).
- Variant B FL802: 280 kHz 10.7 MHz filter footprint (pad 1 routed inline on `MIX_OUT`).

## ERC and DRC

KiCad 10.0.9.

| Variant | ERC | DRC |
| --- | --- | --- |
| A | 0 errors, 7 warnings | 0 violations, 0 unconnected items |
| B | 0 errors, 6 warnings | 0 violations, 0 unconnected items |
| C | 0 errors, 6 warnings | 0 violations, 0 unconnected items |

The ERC warnings are `lib_symbol_mismatch` on the `Jumper` symbols. The schematic copies keep the pin positions already wired on these sheets. KiCad 10's stock jumper symbols place those pins farther from the body, so the cached copies are left unchanged.

All three variants have every pad and ground plane connected with zero DRC violations.

Reports: `variant-*/erc.rpt` and `variant-*/drc.rpt`.

## Fabrication files

Each variant folder has a `fab/` directory containing Gerbers (including inner ground layers `*-GND.g1` and `*-GND2.g2`), Excellon drill files, `*-BOM.csv`, and `*-CPL.csv`.

- `*-CPL.csv` excludes DNP parts (`--exclude-dnp`) and uses KiCad's Y-axis sign convention (matching JLCPCB's KiCad CPL option).
- `*-BOM.csv` still lists unpopulated footprints with `DNP` in the final column; mark those lines as do-not-place when uploading for assembly so those footprints stay empty.
- Upload each variant as a separate PCB + assembly order in one checkout (do not panel the variants together), ordering the minimum order of each variant.
- Pre-ordering, clearance, and ordering checks are in [`checklists/`](checklists/INDEX.md).

## Renders

Top and bottom renders are in [`renders/`](renders/).
