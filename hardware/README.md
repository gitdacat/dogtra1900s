# Dogtra 1900S capture hardware

PCB and hardware files only. No firmware is included.

Each board is a 27.195 MHz RF section with a labeled 2.54 mm header for the owner's external ESP32-C3 board. There is no ESP32 module and no USB-C connector on these PCBs. The exact model of the owner's ESP32-C3 board is unknown, so the interface is a generic pin header rather than a footprint for one development board.

The ESP32-C3 radio is 2.4 GHz only. It does not receive or transmit 27.195 MHz.

## Chosen hardware approach and tools

- **Design and verification tools:** **KiCad 10** (`kicad-cli`, Schematic/PCB Editors, PCB Design Blocks, and bundled Python `pcbnew`) is the chosen CAD toolset, paired with **Grok Build** for board reviews (see [`docs/tools.md`](../docs/tools.md)). Committed files in `variant-*/` and `lib/` are in KiCad 10 format.
- **External ESP32-C3 over generic header:** The RF capture boards currently connect to an external 3.3 V ESP32-C3 board over a labeled 1×12 2.54 mm header (`J101`) carrying 3.3 V power, ground, I2C, TX/RX control signals, and 0–2.5 V conditioned analog outputs, with no onboard ESP32 or USB-C. Revisiting external header vs. onboard MCU ([#50](https://github.com/gitdacat/dogtra1900s/issues/50)) and confirming the exact ESP32-C3 board model and 3.3 V current budget ([#51](https://github.com/gitdacat/dogtra1900s/issues/51)) are tracked separately.
- **Single-order pre-assembled multi-variant coverage:** The capture-board design finishes in a single pre-assembled order with no reorder, pinned to **JLCPCB** as the primary vendor (with **PCBWay** kept as backup), ordering the minimum order of each variant as separate designs in one checkout. Pre-assembled option parts gated by bare-copper solder jumpers handle minor circuit options on one board, while separate board variants cover incompatible receive architectures: Variant A (`variant-a-455/`, stem `dogtra-rx-a455`, 455 kHz MC3361B superhet) and Variant B (`variant-b-iq/`, stem `dogtra-rx-biq`, high-gain quadrature I/Q SDR, replacing the retired 10.7 MHz `variant-b-10m7/`; Variant C `variant-c-dc/` was deleted; the number of variants is not fixed).
- **Board outline:** Variant A and Variant B stay **75 mm × 100 mm** (width × height). The both-fitted board is **110 mm × 100 mm**. If modular placement or RF routing requires more area, a larger outline within JLCPCB (primary) and PCBWay (backup) manufacturing and assembly capability may be used.
- **4-layer stackup:** 4 copper layers at 1.6 mm thickness (`F.Cu` top signal, `In1.Cu GND` plane, `In2.Cu GND2` plane, `B.Cu` bottom signal) pinned to **JLCPCB `JLC04161H-7628`** (`0.035 mm` outer Cu, `0.2104 mm` 7628 prepreg `εr = 4.4`, `0.0152 mm` inner Cu, `1.065 mm` core `εr = 4.43`) in both `.kicad_pcb` board setups and all RF/EMC/impedance analyses, with `fab/*-job.gbrjob` exporting the copper and dielectric thicknesses only (`dielectric_constraints no`, so `.gbrjob` omits `DielectricConstant` and does not assert `ImpedanceControlled: true`), and with split 4-layer keepouts under the printed loop and its `ANT` feed bus while the shunt tuning capacitor bank sits over the ground planes for clean pad returns. PCBWay's regular 4-layer 1.6 mm stackup (`1 oz` inner Cu) is kept as a backup option only (update `.kicad_pcb` stackup and re-export `.gbrjob` before ordering if switching to PCBWay).
- **Module-at-a-time layout and locked RF routing:** Edits target one functional module at a time across variants using shared hierarchical `.kicad_sch` sub-sheets and reusable PCB module definitions in [`modules/`](modules/), KiCad 10 `PCB_GROUP` containers (`mod_*`), locked (`SetLocked(True)`) RF/LO/crystal/IF copper, and incremental in-place updates via [`tools/modular_pcb.py`](tools/modular_pcb.py) with bounded Freerouting 2.6+ only on unlocked non-RF glue nets (workflow details in [`docs/tools.md`](../docs/tools.md)).

## Folder layout

- [`README.md`](README.md) — board stackup, variants, power, header pinout, circuit and performance overview, default stuffing, solder-jumper options, ERC/DRC/parity status, and fabrication files.
- [`parts.md`](parts.md) and [`parts.json`](parts.json) — active, archived, and blacklisted part registry, verification sources, settled catalog conflicts, and variant BOM summaries.
- [`checklists/`](checklists/INDEX.md) — pre-production, clearance, and ordering checklists for Variants A and B.
- [`modules/`](modules/) — shared hierarchical schematic sub-sheets (`*.kicad_sch`), module registry ([`manifest.json`](modules/manifest.json)), and relative-coordinate PCB module definitions (`pcb/*.json`).
- `variant-a-455/`, `variant-b-iq/` — KiCad 10 projects (`dogtra-rx-a455`, `dogtra-rx-biq`), hierarchical root schematics, variant-specific sub-sheets, PCBs, `erc.rpt` / `drc.rpt` reports, and `fab/` manufacturing outputs for each variant.
- [`lib/`](lib/) — custom KiCad symbol (`dogtra.kicad_sym`) and footprint (`dogtra.pretty/`) libraries shared across variants.
- [`renders/`](renders/) — top and bottom 3D board renders (`*-top.png`, `*-bottom.png`).
- [`tools/`](tools/) — incremental modular PCB CLI ([`modular_pcb.py`](tools/modular_pcb.py)), part specification linter and registry sync ([`check_parts.py`](tools/check_parts.py)), non-mutating RF/keepout/SPICE validator ([`validate_rf.py`](tools/validate_rf.py)), and checklist linter ([`check_checklists.py`](tools/check_checklists.py)).
- [`erc-drc-summary.json`](erc-drc-summary.json) — combined ERC/DRC output summary updated per variant by `modular_pcb.py build`.

## Modular structure

Each variant's root schematic (`variant-*/dogtra-rx-*.kicad_sch`) instantiates shared hierarchical sub-sheets from [`modules/`](modules/) plus its own variant-specific sub-sheets. On the PCB, every module maps to a named KiCad `PCB_GROUP` (`mod_<module>`) and a relative-coordinate definition in `modules/pcb/<module>.json`, while all RF/LO/crystal/tuning/IF/I-Q tracks and vias stay locked (`SetLocked(True)`) so Specctra DSN exports them as `(type fix)`.

| Module | Ref block | Schematic sub-sheet | PCB group | Used by |
| --- | --- | --- | --- | --- |
| Header and power | `101+` | `modules/header_power.kicad_sch` | `mod_header_power` | A, B |
| Si5351 clock and TX switches | `201+` | `modules/si5351_clock.kicad_sch` | `mod_si5351_clock` | A, B |
| Antenna loop, switches, and tuning | `301+` | `modules/antenna_rf.kicad_sch` | `mod_antenna_rf` | A, B |
| Envelope detector | `401+` | `modules/envelope.kicad_sch` | `mod_envelope` | A, B |
| MC3361 superhet core | `501+` | `modules/mc3361_core.kicad_sch` | `mod_mc3361_core` | A |
| Superhet audio conditioning | `601+` | `modules/audio_superhet.kicad_sch` | `mod_audio_superhet` | A |
| 455 kHz IF filter and discriminator | `701+` | `variant-a-455/if_455.kicad_sch` | `mod_if_455` | A |
| Quadrature I/Q SDR receiver | `801+` | `variant-b-iq/rx_iq_sdr.kicad_sch` | `mod_rx_iq_sdr` | B |

Board-level and legacy locked RF tracks/vias (`locked_rf_nets`) stay locked (`SetLocked(True)`) in `mod_rf_locked` until moved into a shared module's deliberate copper. Module boundaries, origins, and `locked_rf_nets` are tracked in [`modules/manifest.json`](modules/manifest.json), and `modular_pcb.py verify-modules` checks that every variant matches its module definitions with zero unlocked RF copper.

## Board size and stackup

Each board is currently 75 mm × 100 mm (width × height); a larger size within JLCPCB (primary) and PCBWay (backup) manufacturing and assembly capability may be used if layout requires it. The printed 27 MHz loop is 28 mm × 18 mm.

The boards are 4 copper layers and 1.6 mm thick, pinned to the primary **JLCPCB `JLC04161H-7628`** stackup (verified by `validate_rf.py audit`). Both `.kicad_pcb` board setups and engineering analyses store the layer thicknesses and dielectric constants (`εr = 4.4` for `7628` prepreg, `εr = 4.43` for the `1.065 mm` core, `tan δ = 0.02`); `fab/*-job.gbrjob` records the copper and dielectric thicknesses only (no `DielectricConstant` field, keeping `dielectric_constraints no` so `ImpedanceControlled` is not set):

| Layer | Name | Material / thickness (`JLC04161H-7628`, `.kicad_pcb` `εr`) | Role |
| --- | --- | --- | --- |
| L1 | `F.Cu` | 1 oz copper (`0.035 mm`) | Top signal |
| Prepreg 1–2 | `F.Cu/GND` | `7628×1` FR4 (`0.2104 mm`, `.kicad_pcb` `εr = 4.4`, `tan δ = 0.02`) | Outer dielectric |
| L2 | `In1.Cu` (`GND`) | 0.5 oz copper (`0.0152 mm`) | Solid ground plane |
| Core 2–3 | `GND/GND2` | FR4 core (`1.065 mm`, `.kicad_pcb` `εr = 4.43`, `tan δ = 0.02`) | Inner core |
| L3 | `In2.Cu` (`GND2`) | 0.5 oz copper (`0.0152 mm`) | Solid ground plane |
| Prepreg 3–4 | `GND2/B.Cu` | `7628×1` FR4 (`0.2104 mm`, `.kicad_pcb` `εr = 4.4`, `tan δ = 0.02`) | Outer dielectric |
| L4 | `B.Cu` | 1 oz copper (`0.035 mm`) | Bottom signal |

*Backup vendor note:* If falling back to **PCBWay**, their regular 4-layer 1.6 mm build uses 1 oz inner copper (`0.035 mm`) and `0.1855 mm` post-lamination `7628` prepreg (`εr = 4.74`) over a `1.030 mm` core (`εr = 4.6`) for `>60%` inner residual copper; update `.kicad_pcb` stackup settings and re-export `.gbrjob` before ordering from PCBWay.

Ground is poured on all four copper layers. Split 4-layer keepouts under the printed loop (`loop_keepout_planes_back` on `In1.Cu`/`In2.Cu`/`B.Cu` with `no_tracks: true`, plus `loop_keepout_fcu` on `F.Cu` enforced by `.kicad_dru` rule `loop_keepout_fcu_no_rogue_tracks`) keep ground planes, vias, and non-antenna tracks out of the loop area on all four layers.

## Variants

The capture-board design is finished in a single order. There must never be a reorder. More than one board variant is included so that the one order covers the cases that could fail. The number of variants is not fixed. Differences that a solder jumper can cover stay on one board; incompatible receive architectures use separate boards. Separate designs cost more in setup and assembly fees than one design, and that extra cost is accepted so the single order covers the cases that could fail.

The verified 2-variant lineup (replacing the retired 10.7 MHz `variant-b-10m7/` superhet and deleted `variant-c-dc/` diode detector) contains:

| Variant | Folder / stem | Receive path | Why it exists |
| --- | --- | --- | --- |
| A (`a455`) | `variant-a-455/` (`dogtra-rx-a455`) | MC3361B superhet, 455 kHz IF, `>= 35 kHz` (`+/-17.5 kHz @ -6 dB`) ceramic filter `FL701` (`C55862935`), `470 µH +/-5%` quadrature tank `L701` (`C295109`), plus jumper-selectable wider-IF bypass fallback | Dedicated hardware FM limiting-IF discriminator. The SWN-1900S filing lists a 20 dB bandwidth of ~8.27 kHz, which fits inside `FL701`'s guaranteed `>= 35 kHz` passband with margin; an uncharacterized ~122 kHz tank-only bench fallback is selectable via bare-copper solder jumpers if tone spacing exceeds `FL701`. |
| B (`biq`) | `variant-b-iq/` (`dogtra-rx-biq`) | Filterless high-gain quadrature I/Q SDR (`L801`/`C801` 27.195 MHz LC preselector, `Q801` unilateral RF buffer, `SN74LVC74ADR` ÷4 Johnson quadrature divider, dual `SN74LVC1G3157` commutating mixers, `TLV9062IDR` `G = 100` baseband amplifiers) | Non-MC3361, ceramic-filter-free, modulation-agnostic direct-conversion / low-IF complex I/Q receiver (`21.6 kHz` `-3 dB` / `32.6 kHz` `-6 dB` mixer-loaded end-to-end complex BW for ESP32-C3 interleaved `~41.7 kS/s`/ch `ADC1`). Covers arbitrary FSK/OOK/ASK modulation or MC3361 discriminator assumptions in software. |
| both | `variant-both/` (`dogtra-rx-both`) | Both receive paths fitted on one 110 mm × 100 mm board. A 2-position DIP switch selects the path and `TX_EN`. | Keeps both receive architectures available in the single order. Default is the 455 kHz superhet path. The unused path is unpowered. `J101` stays the same 12-pin header. There is no path-select strap; the host must match the selected path. |

`UA31136` / LCSC `C127028` was out of stock and uses TSSOP-16 rather than SOIC-16 `MC3361B`; it is blacklisted and unused.

## Both-fitted path and TX_EN selection

The both-fitted board uses one 2-position DIP switch. Position 1 selects the receive path. Off is the default 455 kHz superhet path. On selects the quadrature I/Q path. One select line drives break-before-make analog switches for `RX_IN`, `LO_RX`, `ENV_SRC`, `ADC_AUDIO`, `ADC_Q`, `ADC_SPARE`, and `RX_MUTE`, and high-side switches that power only the selected path rails. The two path settings are complementary, so a DIP position cannot power both paths or tie both path outputs together.

Position 2 selects `TX_EN`. Off leaves `TX_EN` under header GPIO control through a series resistor, with the default pulldown keeping receive. On forces `TX_EN` to 3.3 V. The series resistor keeps a GPIO driven low from fighting that forced level.

## Power

`J101` pin 1 expects **3.3 V** from the external ESP32-C3 board, with ground on pins 2 and 12. Do not feed 5 V into `J101`.

The default supply is `J101` 3.3 V through solder jumper `JP101`, bridged from pad 1 to pad 2. `J102` is a separate 5 V input; `ME6211C33M5G-N` `U101` (`500 mA`) makes a local 3.3 V rail from that 5 V. To use the fallback, cut the `JP101` 1–2 trace and bridge pads 2–3. Do not bridge all three pads, and do not connect both 3.3 V sources together.

Header or LDO 3.3 V enters `+3V3`. Resistor `R108` (`1 Ω`) feeds the RF rail `+3V3_RF`. Resistor `R106` (`10 Ω`) feeds the analog rail `+3V3_A`. Keep the external MCU and capture-board grounds common.

Both rails use RC filters so low-frequency noise is attenuated without an LC peak. `+3V3_RF` uses `R108` with `C106`/`C107` and bulk capacitor `C111` (`22 µF` `25 V`). At `80.5 mA` max the DC drop is `81.3 mV`. Worst-case attenuation is `-4.8 dB` at `10 kHz`. `+3V3_A` uses `R106` with `C109`/`C110`. Analog current is at most `2.67 mA`, so the DC drop is at most `26.7 mV`, and worst-case attenuation is `-11.8 dB` at `10 kHz`.

A `10 Ω` series resistor on `+3V3_RF` would drop hundreds of millivolts at the RF-rail current, so that rail uses `1 Ω`. The analog rail can use `10 Ω` because its current is only a few milliamps. A second 3.3 V LDO fed from the header rail is not usable: `ME6211` dropout is `110–280 mV` at `100 mA`. `J102` plus `U101` remains the clean 3.3 V fallback when the host 3.3 V rail is noisy. A lower-voltage LDO from the 3.3 V header would break 3.3 V I/O compatibility.

Verified 3.3 V current budgets:

| Variant | RX current (typ / max) | TX current (typ / max) | Supply margin |
| --- | --- | --- | --- |
| A (`a455`) | `37.1 mA / 63.3 mA` | `38.9 mA / 80.1 mA` | `< 100 mA` `J101` header budget, `+3V3_RF` RC drop `< 82 mV`, `< 18%` of `500 mA` `ME6211` `U101` |
| B (`biq`) | `53.7 mA / 86.3 mA` | `38.6 mA / 67.3 mA` | `< 100 mA` `J101` header budget, `+3V3_RF` RC drop `< 82 mV`, `< 18%` of `500 mA` `ME6211` `U101` |

## Header pinout

The `J101` pinout is identical on Variants A and B. Pin 1 is the square pad, marked on the silkscreen. Hiding the reference-designator silkscreen labels on `J101` and `J102` (`visible: false`) is an intentional design choice because both headers use explicit per-pin functional silkscreen labels (`3V3`..`GND` and `5V`/`GND`) instead.

| Pin | Label | Net | Use |
| --- | --- | --- | --- |
| 1 | 3V3 | `+3V3` | 3.3 V input from the external ESP32-C3 board |
| 2 | GND | `GND` | Ground |
| 3 | SDA | `I2C_SDA` | I2C data to the Si5351A, 4.7 kOhm pull-up on this board |
| 4 | SCL | `I2C_SCL` | I2C clock to the Si5351A, 4.7 kOhm pull-up on this board |
| 5 | AUDIO | `ADC_AUDIO` | Variant A: buffered/filtered discriminator audio. Variant B: conditioned in-phase (`I`) baseband output |
| 6 | ENV | `ADC_ENV` | Envelope / amplitude detector output, divided into `[0, 2.20] V` |
| 7 | FSK | `FSK_SEL` | Selects transmit tone 0 or tone 1, pulled up (`10 kOhm`) |
| 8 | TXEN | `TX_EN` | Enables the transmit path, pulled down (`10 kOhm`) so the default is receive |
| 9 | MUTE | `RX_MUTE` | Variant A: active-LOW MC3361B audio mute input (`R504 = 10 kOhm` to pin 12, pulled up to `+3V3_RF` via `R503 = 100 kOhm` so default is unmuted; driving LOW closes pin 14 `10 Ohm` switch to mute `AUDIO_FILT` by `42.3 dB`). Variant B: pulled to `GND` via `10 kOhm` `R830` (not a radio control) |
| 10 | SPARE | `ADC_SPARE` | Variant A: raw MC3361B pin-9 discriminator audio. Variant B: `1.10 V` midpoint reference |
| 11 | Q | `ADC_Q` | Variant A: spare ADC biased at `1.10 V`. Variant B: conditioned quadrature (`Q`) baseband output |
| 12 | GND | `GND` | Ground |

Wire these signals to 3.3 V GPIOs on the external board using 2.54 mm jumper wires, matching 3.3 V, ground, and the signal names on the silkscreen. `AUDIO`, `ENV`, `SPARE`, and `Q` are analog outputs conditioned for a 3.3 V ESP32-C3 `ADC1` (`0–2.5 V` effective range, hard-clamped `<= 2.20 V`, never driven above 3.3 V).

## Analog levels at the header

MC3361B pin 13 is Scan Control, not RSSI. The datasheet gives scan low as 0 to 0.4 V and scan high as at least 3.0 V (typically 3.5 V at `VCC = 4.0 V`, or ~0.5 V below supply at 3.3 V). That output is left unconnected on Variant A.

| Pin | Variant A (`a455` superhet) | Variant B (`biq` quadrature I/Q SDR) |
| --- | --- | --- |
| `AUDIO` (`ADC_AUDIO`) | Filtered discriminator audio (`AUDIO_RAW` through `R506 = 1 kOhm` into `audio_superhet`, `83 Hz` HPF, `4.01 kHz` `-3 dB` LPF), AC-coupled and biased at `1.10 V` (`0.369×` passband divider, `0.52–1.68 V` under full `±1.65 V` pin-9 drive). | Conditioned `I` baseband channel (`TLV9062IDR` `U804`, `G = 100`, `HPF = 155 Hz`, `11.3 kHz` `-3 dB` LPF after `1 nF C0G` `C820`, `10.8 kHz` mixer-loaded end-to-end) scaled by a `10 kOhm / 20 kOhm` divider (`R818`/`R819`): `1.10 V` midpoint, hard-clamped to `[0.00, 2.20] V`. |
| `ENV` (`ADC_ENV`) | Default tap is `LIM_IN` (`10 nF` `C507`) after the mixer and IF filter, referenced to `GND` by `100 kOhm` bleed `R411` (open solder jumper `JP501` selects the `RX_IN` fallback). Two-stage 3.3 V `MMBT3904` front-end (`Q402` emitter follower + `150 Ohm` `R413` + `Q401` common-emitter stage, `+3V3_RF` decoupling `C407`, open bypass jumper `JP401`) drives `BAT54S` Greinacher doubler `D401`, `MCP6001T-I/OT` `U402`, and a `10 kOhm / 20 kOhm` divider (`<= 2.20 V`). | Identical `envelope` module (`Q402`/`Q401` two-stage 3.3 V front-end, open bypass `JP401`, `BAT54S` Greinacher doubler `D401`, `U402`, and `10 kOhm / 20 kOhm` divider `<= 2.20 V`), tapping `RX_IN` through `C804 = 1 nF C0G` (`C163508`). |
| `SPARE` (`ADC_SPARE`) | Raw MC3361B pin-9 audio (`AUDIO_RAW`, unmuted even when `RX_MUTE` is LOW), AC-coupled and biased at `1.10 V` (`0.391×` passband divider, `~0.5 dB` higher than `ADC_AUDIO`). | `1.10 V` DC midpoint reference (`R828 = 10 kOhm` / `R829 = 20 kOhm` divider from buffered `1.65 V` `VREF_IQ`) for differential software subtraction of common-mode supply drift. |
| `Q` (`ADC_Q`) | Unused spare ADC input biased at `1.10 V` (`20 kOhm / 10 kOhm`). | Conditioned `Q` baseband channel matched to `AUDIO` (`U804`, `G = 100`, `HPF = 155 Hz`, `11.3 kHz` `-3 dB` LPF after `1 nF C0G` `C825`, `10 kOhm / 20 kOhm` divider `R824`/`R825`): `1.10 V` midpoint, hard-clamped to `[0.00, 2.20] V`. |

The `ENV` pin is an uncalibrated amplitude envelope indicator, not a logarithmic RSSI meter.

## What is common

Background design notes (Si5351A I2C timing, LO/IF planning, antenna sizing) are in [`docs/design-notes.md`](../docs/design-notes.md).

- Si5351A clock generator (`U201`, `C504891`) with `10 pF` `25 MHz` crystal `Y201` (`C70582`). External crystal load capacitors (`C203`/`C204`) are omitted so firmware selects the Si5351A internal `10 pF` load in register 183. `CLK0` drives `LO_RX` (`f_LO = 27.195 MHz ± 455 kHz` on Variant A; `4 × f_LO ≈ 108.78 MHz` into `U801` on Variant B). `CLK1` and `CLK2` generate the two later transmit tones.
- `FSK_SEL` switches `CLK1`/`CLK2` through `SN74LVC1G3157` `U202` (`C10426`), so fast FSK bit transitions do not wait for an I2C register write.
- `TX_EN` enables the transmit path through `SN74LVC1G3157` `U203`, `100 Ohm` series damping resistor `R201` (holding Si5351A `CLK1`/`CLK2` RMS current below `8 mA` when tuned — `~5.8 mA` tuned, `~9.4 mA` detuned, thermally safe for the `50 Ohm` driver), and a 5th-order ~35 MHz 0603 TX low-pass harmonic filter (`C312`/`C314` `100 pF`, `C313` `220 pF`, orthogonal `L303`/`L304` `330 nH`) before T/R switch `U301`. Default is receive; transmit stays unused until captures are decoded.
- Shared antenna through `SN74LVC1G3157` T/R switch `U301` paired with a `TX_EN`-driven shunt-to-`GND` RX isolation switch `U303` (`SN74LVC1G3157`, `C10426`, bypassed by `100 nF` `C315`, lifting TX-to-RX isolation at `27.195 MHz` by `+31.9 dB` to `-58.1 dB` at `RX_IN` / `-52.7 dB` at `U501.16` with `0 Ohm` series RX loss and only `5.2 pF` off-capacitance before `R301`) and post-switch `1 nF` C0G DC-blocking capacitor `C311` (`ANT_SW` to `ANT`), eliminating DC current into the grounded 1-turn loop and keeping `U301` centered inside `[0, 3.3 V]` during TX (firmware should disable `CLK1`/`CLK2` low `>= 2 µs` before deasserting `TX_EN` to keep TX-to-RX transients `~4.8 mVpk`).
- Printed 27 MHz 1-turn `ANT`-to-`GND` loop (`AE301`, `28 × 18 mm` centerline / `29 × 19 mm` outer copper, `1.0 mm` 1 oz trace with `R = 2.5 mm` rounded corners, `498.63 mm²` centerline area, `87.71 mm` centerline perimeter) with rounded/mitered `ANT` bends and 4-layer ground/routing keepouts; hiding the `AE301` reference-designator silkscreen label (`visible: false`) is an intentional design choice for this non-placed printed copper feature. Grover/Paul flat-strip inductance scaled for `R = 2.5 mm` corners gives free-space `L_0 ≈ 67.4 nH` (`C_res ≈ 509 pF` at `27.195 MHz`), or `L_eff ≈ 54–61 nH` (`C_res ≈ 565–636 pF`) with `10–20%` eddy-current reduction from surrounding ground pours.
- Pre-assembled tuning bank: trimmer `CV301` (`8–40 pF`, `JZ400HV`, `C3273268`), fixed `C302` (`330 pF`), and five pre-assembled 0603 C0G capacitors (`C303` `22 pF`, `C304` `33 pF`, `C305` `220 pF`, `C309` `68 pF`, `C310` `100 pF`) selectable via open solder jumpers `JP301`–`JP305` routed strictly inline along `ANT` with zero open-branch stubs (`~0.38 pF` residual pad capacitance per open jumper on `JLC04161H-7628`, `~1.9 pF` total, absorbed by `CV301`; `338–813 pF` total, zero loose-part soldering), resonating `42.1–101.3 nH` at `27.195 MHz` with `+10 pF` minimum step overlap.
- Through-hole wire-antenna pad `J301` (`WIRE_PAD`, `2.2 mm` pad / `1.0 mm` PTH drill) paired with an adjacent `1.6 mm` NPTH strain-relief anchor hole for multi-metre `λ/4` wire reception.
- Test pads (`TP101`–`TP109` for `3V3`, `GND`, `SDA`, `SCL`, `AUDIO`, `ENV`, `TXEN`, `FSK`, `MUTE`, plus `TP301` `TUNE` on `ANT`) and 3.3 V power LED `D101` (`C94869` `LTST-C190KRKT`, pad 1 cathode on `GND`, pad 2 anode on `LED_A`, cathode silk mark on the cathode pad).

## Variant receive architectures and verified budgets

### Variant A (`a455` — 455 kHz MC3361B superhet)

- **Default filtered mode (datasheet-guaranteed):** `RX_IN` routes inline through open `JP501` (zero branch stub) into a 27.195 MHz capacitive-tap resonant preselector and AC coupling network (`R501 = 100 kOhm` DC bleed, `C509 = 180 pF` C0G, `C510 = 220 pF` C0G, `L501 = 330 nH +/-5%` `C502010`, and `C511 = 1 nF C0G` to `U501` pin 16 `MC_RF_IN`: `Z(RX_IN) ≈ 349 - j106 Ohm`, `f_0 = 26.65 MHz`, `-3 dB BW = 4.13 MHz`, `63.5 dB` rejection at `455 kHz` IF, `53.9 dB` at `1 MHz`, `25.3 dB` at `81.6 MHz`, `0 nA` DC pull on pin 16). `Si5351A CLK0` (`LO_RX`) feeds `U501` pin 1 (`OSC1`) through a 3rd-order LC Pi harmonic low-pass filter and AC coupling (`R508 = 330 Ohm`, `C512 = 100 pF` C0G, `L502 = 330 nH` orthogonal to `L501` and `23.4 mm` away, `C513 = 100 pF` C0G, `R509 = 330 Ohm`, `C505 = 1 nF C0G` -> `208.6 mVrms` sine wave, `-35.6 dBc` H3, `-55.9 dBc` H5, `4.74 mArms` `CLK0` load, `0 nA` DC pull). `FL701` (`HCCF2-455.000-LTCAUL`, `C55862935`) provides `>= 35 kHz` (`+/-17.5 kHz @ -6 dB`) passband with AC-coupled `10 kOhm` input/output terminations (`C707`/`R701` and `C708`/`R702`, `100 nF` + `10 kOhm` -> `1525.4 Ohm` input and `1331.9 Ohm` output with `C507` envelope tap at `455 kHz`, `0 nA` DC pull on `MC3361B` mixer/limiter pins). Quadrature discriminator coil `L701 = 470 µH +/-5%` (`TDK NLV32T-471J-EF`, `C295109`, `Inductor_SMD:L_TDK_NLV32_3.2x2.5mm`) returns directly to `+3V3_RF` with local `100 nF` decoupling `C706`, paired with fixed `C701 = 180 pF` C0G, pre-assembled C0G trimming bank `JP702`–`JP705` (`C702 = 68 pF` pre-bridged, `C703 = 22 pF`, `C704 = 33 pF`, `C705 = 47 pF` open), and default `R703 = 20 kOhm` damping (`f_0 = 456.1 kHz`, `Q_L = 7.47`, `-3 dB BW = 61.1 kHz`). `U501` pin 9 (`AUDIO_RAW`) drives `R506 = 1 kOhm` into `AUDIO_FILT` (`U501` pins 10–11 unity-parked via `R505 = 68 kOhm`; `U501` pin 14 mutes `AUDIO_FILT` by `42.3 dB` when `RX_MUTE` pulls pin 12 LOW) and `audio_superhet` biases `ADC_AUDIO` and `ADC_SPARE` at `1.10 V` (`83 Hz` HPF, `4.01 kHz` `-3 dB` LPF on `ADC_AUDIO`).
- **Bypassed wider-IF bench fallback (estimated, uncharacterized in MC3361B datasheet):** Bridging `JP502` routes `MIX_OUT` to `LIM_IN` through `C508 = 100 nF` (`0.0003 dB` insertion loss, `0 nA` DC pull), cutting `JP701` disconnects `FL701` pin 3 from `GND`, and bridging `JP706` parallels `R704 = 10 kOhm` across `R703` (`Q_L = 3.74`, `-3 dB BW = 122.3 kHz`, `~60–80 kHz` estimated linear FM capture range; `MC3361B` datasheet characterizes discriminator linearity at narrow IF only).

### Variant B (`biq` — quadrature I/Q SDR)

- **RF front-end (`mod_rx_iq_sdr`, `801+`):** `27.195 MHz` parallel LC preselector (`L801 = 330 nH` `C502010` || `C801 = 100 pF` `C14858`, `f_0 = 26.41 MHz`, `-3 dB BW = 12.86 MHz`, `32.6 dB` rejection at `1 MHz`, `15.2 dB` rejection at `81.6 MHz` 3rd LO harmonic with `C804` envelope tap and mixer load) AC-coupled via `C802 = 47 pF` C0G into `Q801` (`MMBT3904`) unilateral common-emitter RF buffer (`+6.9 dB` unloaded / `-1.5 dB` mixer-loaded stage gain, `27.2 dB` reverse LO-to-antenna isolation). `C804 = 1 nF C0G` (`C163508`) taps `RX_IN` into the shared `envelope` module (`ENV_SRC`).
- **Quadrature LO and commutating mixers:** `Si5351A CLK0` runs unfiltered directly from the `Si5351A` `~50 Ohm` internal CMOS output driver (no discrete series resistor) at `4 × f_LO ≈ 108.78 MHz` (`[0.001, 3.299] V` monotonic swing, `0.50 ns` `0.8–2.0 V` rise) into `U801` (`SN74LVC74ADR`, `C7864`, `SOIC-14`, datasheet-guaranteed `f_max >= 150 MHz` at `3.3 V`, `-40..85 °C`, requiring fast `<= 10 ns/V` digital clock edges) wired as a ÷4 Johnson quadrature divider (`LO_I` `0°`, `LO_Q` `90°`), driving matched `SN74LVC1G3157` (`U802`, `U803`, `C10426`) differential commutating sampling mixers (`R806`/`R807 = 330 Ohm`, `C810`–`C813 = 10 nF`, with optional symmetric `-17.5 dB` strong-signal attenuators `R810`/`R811 = 150 Ohm` behind open jumpers `JP801`/`JP802`).
- **Baseband conditioning and verified balance:** `U805` (`MCP6001T-I/OT`, `C116490`) buffers the `1.65 V` `VREF_IQ` rail; `U804` (`TLV9062IDR`, `C398355`, `10 MHz` RRIO dual CMOS op-amp) provides `G = 100` (`40 dB`), `HPF = 155 Hz`, and `LPF = 14.0 kHz` at the op-amp (`11.3 kHz` `-3 dB` after post-amp `1 nF C0G` `C820`/`C825`; `10.8 kHz` `-3 dB` / `16.3 kHz` `-6 dB` mixer-loaded end-to-end -> `21.6 kHz` `-3 dB` / `32.6 kHz` `-6 dB` two-sided complex BW for ESP32-C3 interleaved `~41.7 kS/s`/ch `ADC1`, with `20.2 dB` end-to-end rejection at `41.7 kHz` and `35.7 dB` at `83.3 kHz`). Verified SPICE I/Q amplitude balance is `0.004 dB`, quadrature phase is `91.05°`, and RF-generator-to-ADC voltage gain is `+30.8 dB` (`+32.8 dB` per channel from `RX_IN`).

### Verified 10 m TX/RX link budgets

- **TX (`AE301` printed loop at 10 m, shared A and B):** `35.49 dBµV/m` Peak (`+18.49 dB` link margin over `17 dBµV/m` collar threshold; `+16.55 dB` margin with eddy-current derating; `-52.9 dB` below the FCC 47 CFR §15.227 limit of `80 dBµV/m` Avg / `100 dBµV/m` Peak at 3 m).
- **RX Variant A (`a455`):** `J301` `λ/4` wire provides `+18.77 dB` margin over `22 dBµV/m` Peak at `10 m`; `AE301` printed loop provides `+12.25 dB` bench margin at `0.5 m` (`+20.91 dB` at `0.3 m`).
- **RX Variant B (`biq`):** `AE301` printed loop provides `+6.59 dB` bench margin at `0.25 m` and `+7.19 dB` at `0.5 m`; `J301` `λ/4` wire provides `+13.39` to `+19.64 dB` multi-metre margin.

## Default stuffing and DNP parts

Both Variant A (`dogtra-rx-a455`) and Variant B (`dogtra-rx-biq`) have **zero DNP component footprints** in their schematics, PCBs, and BOMs. Every placed component is pre-assembled by default, and bench tuning or fallback options switch pre-assembled parts in or out via bare-copper solder jumpers (`exclude_from_pos_files exclude_from_bom`, `F.Paste` cleared). Part selection, archived/blacklisted parts, and settled catalog notes are in [`parts.md`](parts.md); component datasheets are in [`docs/reference/part-specs/`](../docs/reference/part-specs/INDEX.md).

Populated by default:

- **Shared (`header_power`, `si5351_clock`, `antenna_rf`, `envelope`):** `ME6211C33M5G-N` `U101` 5 V fallback regulator (isolated until `JP101` is moved to pads 2–3), `Si5351A` `U201` + `10 pF` `25 MHz` crystal `Y201`, TX switches `U202`/`U203` + `R201 = 100 Ohm` + 5th-order TX LPF (`C312`–`C314`, `L303`–`L304`), T/R switch `U301` + shunt RX isolation switch `U303`/`C315` + `C311 = 1 nF C0G`, `CV301` (`8–40 pF`) + `C302` (`330 pF`) + pre-assembled C0G tuning bank `C303`–`C305`, `C309`–`C310` (gated by inline open `JP301`–`JP305`), and the two-stage 3.3 V `MMBT3904` envelope front-end (`Q402`/`Q401`, `R411`, `R413`, `C407`, open bypass `JP401`) + `BAT54S` Greinacher doubler `D401` + `MCP6001T-I/OT` `U402`.
- **Variant A (`a455`):** `MC3361BPG-S16-R` `U501`, 27.195 MHz C-tap preselector + DC block (`R501 = 100 kOhm`, `C509 = 180 pF`, `C510 = 220 pF`, `L501 = 330 nH`, `C511 = 1 nF C0G`), 3rd-order `LO_RX` Pi LPF (`R508 = 330 Ohm`, `C512 = 100 pF`, `L502 = 330 nH`, `C513 = 100 pF`, `R509 = 330 Ohm`, `C505 = 1 nF C0G`), `FL701 = HCCF2-455.000-LTCAUL` (`C55862935`, `>= 35 kHz`, pin 3 grounded via default-bridged `JP701`) with AC-coupled `10 kOhm` terminations (`C707`/`R701`, `C708`/`R702`), bypass cap `C508 = 100 nF` (gated by open `JP502`), `L701 = 470 µH +/-5%` (`TDK NLV32T-471J-EF`, `C295109`), `C701 = 180 pF` + pre-assembled C0G cap-bank `C702`–`C705` (`68/22/33/47 pF` gated by pre-bridged `JP702` and open `JP703`–`JP705`), `R703 = 20 kOhm` default damping + `R704 = 10 kOhm` wider-IF damping (gated by open `JP706`), and `MCP6001T-I/OT` `U601` audio LPF.
- **Variant B (`biq`):** `L801 = 330 nH` (`C502010`) + `C801 = 100 pF` (`C14858`) preselector, `Q801` (`MMBT3904`) RF buffer, `C804 = 1 nF C0G` (`C163508`) envelope tap, `U801` (`SN74LVC74ADR`, `C7864`) ÷4 quadrature divider, `U802`/`U803` (`SN74LVC1G3157`, `C10426`) commutating mixers + pre-assembled `R810`/`R811 = 150 Ohm` attenuators (gated by open `JP801`/`JP802`), `U805` (`MCP6001T-I/OT`, `C116490`) `VREF_IQ` buffer, and `U804` (`TLV9062IDR`, `C398355`) dual baseband amplifier.

Eliminated legacy DNP footprints:

- `FL702` (`C19186009`, narrow `+/-4 kHz` ceramic discriminator with mismatched triangular package — blacklisted and removed) and old `L701` (`C724310`, `+/-20%` power inductor — blacklisted and replaced by populated `C295109`).
- `C203`, `C204` (`C1647`, `18 pF` external Si5351A crystal load caps — archived and removed).
- `R405`, `R507`, `R502` (`0 Ohm` DNP bypass/tap resistors — converted to bare-copper solder jumpers `JP401`, `JP501`, and `JP502`).

## Solder-jumper options

Variant A (`dogtra-rx-a455`) carries **15** bare-copper solder jumpers (`7` shared + `8` Variant-A-only: `3` pre-bridged with cuttable `F.Cu` ties and `12` open), and Variant B (`dogtra-rx-biq`) carries **9** bare-copper solder jumpers (`7` shared + `2` Variant-B-only: `1` pre-bridged with a cuttable `F.Cu` tie and `8` open). Every solder jumper has `F.Cu` and `F.Mask` pads only (**zero `F.Paste` apertures**) and carries `exclude_from_pos_files exclude_from_bom` (omitted from `*-BOM.csv` and `*-CPL.csv`).

| Ref | Module | Variants | Type / Default | Footprint & Paste/BOM | Bench Usage & Safety Rules |
| --- | --- | --- | --- | --- | --- |
| `JP101` | `header_power` | A, B | 3-pad, **bridged 1–2** (cuttable) | `Jumper:SolderJumper-3_P1.3mm_Bridged12_Pad1.0x1.5mm` (`0` `F.Paste`, excluded from BOM/CPL) | Pads 1–2 (`+3V3_HDR` -> `+3V3`) select external header `J101` 3.3 V (default). Cut 1–2 copper tie and bridge 2–3 (`+3V3_LDO` -> `+3V3`) to use local `ME6211C33M5G-N` `U101` 3.3 V LDO from `J102` 5 V fallback. **Safety:** Never bridge all 3 pads; never connect two 3.3 V sources together. |
| `JP301` | `antenna_rf` | A, B | 2-pad, **open** | `Jumper:SolderJumper-2_P1.3mm_Open_Pad1.0x1.5mm` (`0` `F.Paste`, excluded from BOM/CPL) | Connects pre-assembled 0603 C0G shunt tuning capacitor `C303` (`22 pF`, `ANT` -> `TUNE_A` -> `GND`) across `AE301`. With `JP302`–`JP305`, fixed `C302` (`330 pF`), and trimmer `CV301` (`8–40 pF`), tunes `AE301` across `338–813 pF` (`42.1–101.3 nH` at `27.195 MHz`). |
| `JP302` | `antenna_rf` | A, B | 2-pad, **open** | `Jumper:SolderJumper-2_P1.3mm_Open_Pad1.0x1.5mm` (`0` `F.Paste`, excluded from BOM/CPL) | Connects pre-assembled 0603 C0G shunt tuning capacitor `C304` (`33 pF`, `ANT` -> `TUNE_B` -> `GND`) across `AE301`. |
| `JP303` | `antenna_rf` | A, B | 2-pad, **open** | `Jumper:SolderJumper-2_P1.3mm_Open_Pad1.0x1.5mm` (`0` `F.Paste`, excluded from BOM/CPL) | Connects pre-assembled 0603 C0G shunt tuning capacitor `C305` (`220 pF`, `ANT` -> `TUNE_C` -> `GND`) across `AE301`. |
| `JP304` | `antenna_rf` | A, B | 2-pad, **open** | `Jumper:SolderJumper-2_P1.3mm_Open_Pad1.0x1.5mm` (`0` `F.Paste`, excluded from BOM/CPL) | Connects pre-assembled 0603 C0G shunt tuning capacitor `C309` (`68 pF`, `ANT` -> `TUNE_D` -> `GND`) across `AE301`. |
| `JP305` | `antenna_rf` | A, B | 2-pad, **open** | `Jumper:SolderJumper-2_P1.3mm_Open_Pad1.0x1.5mm` (`0` `F.Paste`, excluded from BOM/CPL) | Connects pre-assembled 0603 C0G shunt tuning capacitor `C310` (`100 pF`, `ANT` -> `TUNE_E` -> `GND`) across `AE301`. |
| `JP401` | `envelope` | A, B | 2-pad, **open** | `Jumper:SolderJumper-2_P1.3mm_Open_Pad1.0x1.5mm` (`0` `F.Paste`, excluded from BOM/CPL) | Bridge (`ENV_SRC` -> `ENV_RF`) to bypass the 2-stage `MMBT3904` envelope front-end (`Q402`/`Q401`) directly into `BAT54S` doubler `D401` if a very close bench signal saturates `ADC_ENV`. |
| `JP501` | `mc3361_core` | A (`a455`) | 2-pad, **open** | `Jumper:SolderJumper-2_P1.3mm_Open_Pad1.0x1.5mm` (`0` `F.Paste`, excluded from BOM/CPL) | Bridge (`RX_IN` -> `ENV_SRC`) to tap `ENV_SRC` directly from `RX_IN` instead of relying only on the default IF-filtered `LIM_IN` tap (`C507`). |
| `JP502` | `mc3361_core` | A (`a455`) | 2-pad, **open** | `Jumper:SolderJumper-2_P1.3mm_Open_Pad1.0x1.5mm` (`0` `F.Paste`, excluded from BOM/CPL) | Bridge (`MIX_OUT` -> `IF_BYP`) to AC-couple `MIX_OUT` -> `LIM_IN` via pre-assembled `C508` (`100 nF`, `0.0003 dB` IL at `455 kHz`, `0 nA` DC pull, preserving pin 3/5 DC bias) for wider-IF bench testing. **Pair with cutting `JP701` (and optionally bridging `JP706`).** |
| `JP701` | `if_455` | A (`a455`) | 2-pad, **pre-bridged** (cuttable) | `Jumper:SolderJumper-2_P1.3mm_Bridged_Pad1.0x1.5mm` (`0` `F.Paste`, excluded from BOM/CPL) | `FL701` pin-3 ground disconnect (`FL701_GND` -> `GND`). Cut the copper bridge when bridging `JP502` so `FL701` does not shunt the bypassed IF path to ground. |
| `JP702` | `if_455` | A (`a455`) | 2-pad, **pre-bridged** (cuttable) | `Jumper:SolderJumper-2_P1.3mm_Bridged_Pad1.0x1.5mm` (`0` `F.Paste`, excluded from BOM/CPL) | Selects pre-assembled `C702` (`68 pF` 0603 C0G, `QUAD` -> `QUAD_C2` -> `+3V3_RF`) across `L701` (`QUAD` to `+3V3_RF`) in parallel with fixed `C701` (`180 pF` C0G) for default `248 pF` external tank capacitance (`456.1 kHz` with `~12 pF` stray). Cut only if shifting the tank higher when `L701` is on the high side of tolerance. |
| `JP703` | `if_455` | A (`a455`) | 2-pad, **open** | `Jumper:SolderJumper-2_P1.3mm_Open_Pad1.0x1.5mm` (`0` `F.Paste`, excluded from BOM/CPL) | Selects pre-assembled `C703` (`22 pF` 0603 C0G, `QUAD` -> `QUAD_C3` -> `+3V3_RF`) across `L701`. |
| `JP704` | `if_455` | A (`a455`) | 2-pad, **open** | `Jumper:SolderJumper-2_P1.3mm_Open_Pad1.0x1.5mm` (`0` `F.Paste`, excluded from BOM/CPL) | Selects pre-assembled `C704` (`33 pF` 0603 C0G, `QUAD` -> `QUAD_C4` -> `+3V3_RF`) across `L701`. |
| `JP705` | `if_455` | A (`a455`) | 2-pad, **open** | `Jumper:SolderJumper-2_P1.3mm_Open_Pad1.0x1.5mm` (`0` `F.Paste`, excluded from BOM/CPL) | Selects pre-assembled `C705` (`47 pF` 0603 C0G, `QUAD` -> `QUAD_C5` -> `+3V3_RF`) across `L701`. Together with `C701` (`180 pF`) and `JP702`–`JP704`, spans `180–350 pF` external capacitance with `<= 14 pF` steps across `202–328 pF`. |
| `JP706` | `if_455` | A (`a455`) | 2-pad, **open** | `Jumper:SolderJumper-2_P1.3mm_Open_Pad1.0x1.5mm` (`0` `F.Paste`, excluded from BOM/CPL) | Bridge (`QUAD` -> `QUAD_DAMP`) alongside `JP502` / cut `JP701` to add pre-assembled `R704` (`10 kOhm`) in parallel with `R703` (`20 kOhm`, net `6.67 kOhm`), dropping tank `Q_L` from `7.47` (`61.1 kHz` `-3 dB` BW) to `3.74` (`122.3 kHz` `-3 dB` BW, `~60–80 kHz` estimated linear FM). |
| `JP801` | `rx_iq_sdr` | B (`biq`) | 2-pad, **open** (default high-gain) | `Jumper:SolderJumper-2_P1.3mm_Open_Pad1.0x1.5mm` (`0` `F.Paste`, excluded from BOM/CPL) | Bridge (`MIX_IP` -> `IQ_ATT_I`) to connect pre-assembled `R810` (`150 Ohm`) differentially across `MIX_IP`–`MIX_IN`, stepping I-channel gain down symmetrically by `-17.5 dB` without disturbing DC bias, CMRR, or `-3 dB` cutoff (`~11.3 kHz`; `41.7 kHz` stopband shifts from `20.2 dB` to `16.1 dB`) if a very close remote clips `ADC_AUDIO`. **Keep `JP801` and `JP802` matched.** |
| `JP802` | `rx_iq_sdr` | B (`biq`) | 2-pad, **open** (default high-gain) | `Jumper:SolderJumper-2_P1.3mm_Open_Pad1.0x1.5mm` (`0` `F.Paste`, excluded from BOM/CPL) | Bridge (`MIX_QP` -> `IQ_ATT_Q`) to connect pre-assembled `R811` (`150 Ohm`) differentially across `MIX_QP`–`MIX_QN`, stepping Q-channel gain down symmetrically by `-17.5 dB` if a very close remote clips `ADC_Q`. **Keep `JP801` and `JP802` matched (both open or both bridged) to preserve I/Q balance.** |

## ERC, DRC, and schematic parity

Verified in KiCad 10.0.9 (`kicad-cli sch erc` and `kicad-cli pcb drc --severity-all --schematic-parity`) and `python3 hardware/tools/check_parts.py check --strict`:

| Variant | Folder / stem | ERC | DRC | Unconnected pads | Schematic parity |
| --- | --- | --- | --- | --- | --- |
| A (`a455`) | `variant-a-455/dogtra-rx-a455` | 0 errors, 6 warnings | 0 violations | 0 | 0 errors |
| B (`biq`) | `variant-b-iq/dogtra-rx-biq` | 0 errors, 6 warnings | 0 violations | 0 | 0 errors |

- The 6 pre-existing ERC warnings on each variant are `lib_symbol_mismatch` on cached root-sheet `Jumper` symbols (`JP101`, `JP301`–`JP305`), kept unchanged to preserve wired pin coordinates.
- `python3 hardware/tools/check_parts.py check` reports `45` active parts, `9` archived parts, `17` blacklisted entries, `0` errors, and `1` warning for archived `C281107`, whose summary series sheet is not marked accepted. `check --strict` still reports that unused-part warning and does not fail on it.
- Reports: `variant-a-455/erc.rpt`, `variant-a-455/drc.rpt`, `variant-b-iq/erc.rpt`, and `variant-b-iq/drc.rpt`.

## Fabrication files

Each variant folder (`variant-a-455/fab/`, `variant-b-iq/fab/`) contains Gerbers (including inner ground layers `*-GND.g1` and `*-GND2.g2`), Gerber job metadata (`*-job.gbrjob`, exporting primary JLCPCB `JLC04161H-7628` layer thicknesses only without `DielectricConstant`), Excellon drill files, `*-BOM.csv`, and `*-CPL.csv`.

- `*-CPL.csv` is exported with `--exclude-dnp` using KiCad's Y-axis sign convention (matching JLCPCB's KiCad CPL option) and omits non-placed copper features (`AE*`, `TP*`, `JP*`, `J301`).
- `*-BOM.csv` uses `Comment,Designator,Footprint,LCSC,Qty,DNP` columns for primary JLCPCB assembly; all rows on Variants A and B are populated (`0` DNP rows).
- Upload each variant to JLCPCB (primary; or PCBWay backup after updating stackup metadata and BOM format) as a separate PCB + assembly order in one checkout (do not panel the variants together), ordering the minimum order of each variant.
- Pre-ordering, clearance, and ordering checks are in [`checklists/`](checklists/INDEX.md).

## Renders

Top and bottom renders are in [`renders/`](renders/).
