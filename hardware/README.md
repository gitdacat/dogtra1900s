# Dogtra 1900S capture hardware

PCB and hardware files only. No firmware is included.

Each board is a 27.195 MHz RF section with a labeled 2.54 mm header for the owner's external ESP32-C3 board. There is no ESP32 module and no USB-C connector on these PCBs. The exact model of the owner's ESP32-C3 board is unknown, so the interface is a generic pin header rather than a footprint for one development board.

The ESP32-C3 radio is 2.4 GHz only. It does not receive or transmit 27.195 MHz.

## Chosen hardware approach and tools

- **Design and verification tools:** **KiCad 10** (`kicad-cli`, Schematic/PCB Editors, PCB Design Blocks, and bundled Python `pcbnew`) is the chosen CAD toolset, paired with **Grok Build** for board reviews (see [`docs/tools.md`](../docs/tools.md)). Committed files in `variant-*/` and `lib/` are in KiCad 10 format.
- **External ESP32-C3 over generic header:** The RF capture boards currently connect to an external 3.3 V ESP32-C3 board over a labeled 1×12 2.54 mm header (`J101`) carrying 3.3 V power, ground, I2C, TX/RX control signals, and 0–2.5 V conditioned analog outputs, with no onboard ESP32 or USB-C. Revisiting external header vs. onboard MCU ([#50](https://github.com/gitdacat/dogtra1900s/issues/50)) and confirming the exact ESP32-C3 board model and 3.3 V current budget ([#51](https://github.com/gitdacat/dogtra1900s/issues/51)) are tracked separately.
- **Single-order pre-assembled multi-variant coverage:** The capture-board design finishes in a single JLCPCB or PCBWay pre-assembled order with no reorder, ordering the minimum order of each variant as separate designs in one checkout. Pre-assembled option parts gated by bare-copper solder jumpers handle minor circuit options on one board, while separate board variants cover incompatible receive architectures: Variant A (`variant-a-455/`, stem `dogtra-rx-a455`, 455 kHz MC3361B superhet) and Variant B (`variant-b-iq/`, stem `dogtra-rx-biq`, high-gain quadrature I/Q SDR, replacing the retired 10.7 MHz `variant-b-10m7/`; Variant C `variant-c-dc/` was deleted; the number of variants is not fixed).
- **Board outline:** Currently **75 mm × 100 mm** (width × height). If modular placement or RF routing requires more area, a larger outline within JLCPCB and PCBWay manufacturing and assembly capability may be used.
- **4-layer stackup:** 4 copper layers at 1.6 mm thickness (`F.Cu` top signal, `In1.Cu GND` plane, `In2.Cu GND2` plane, `B.Cu` bottom signal) targeting JLCPCB `JLC04161H-7628` and the regular PCBWay 4-layer 1.6 mm stackup, with split 4-layer keepouts under the printed loop and its `ANT` feed bus while the shunt tuning capacitor bank sits over the ground planes for clean pad returns (fixing the `.kicad_pcb` / `.gbrjob` stackup metadata is tracked in [#17](https://github.com/gitdacat/dogtra1900s/issues/17)).
- **Module-at-a-time layout and locked RF routing:** Edits target one functional module at a time across variants using shared hierarchical `.kicad_sch` sub-sheets and reusable PCB module definitions in [`modules/`](modules/), KiCad 10 `PCB_GROUP` containers (`mod_*`), locked (`SetLocked(True)`) RF/LO/crystal/IF copper, and incremental in-place updates via [`tools/modular_pcb.py`](tools/modular_pcb.py) with bounded Freerouting 2.6+ only on unlocked non-RF glue nets (workflow details in [`docs/tools.md`](../docs/tools.md)).

## Folder layout

- [`README.md`](README.md) — board stackup, variants, power, header pinout, circuit and performance overview, default stuffing, ERC/DRC/parity status, and fabrication files.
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

The capture-board design is finished in a single order. There must never be a reorder. More than one board variant is included so that the one order covers the cases that could fail. The number of variants is not fixed. Differences that a solder jumper can cover stay on one board; incompatible receive architectures use separate boards. Separate designs cost more in setup and assembly fees than one design, and that extra cost is accepted so the single order covers the cases that could fail.

The verified 2-variant lineup (replacing the retired 10.7 MHz `variant-b-10m7/` superhet and deleted `variant-c-dc/` diode detector) contains:

| Variant | Folder / stem | Receive path | Why it exists |
| --- | --- | --- | --- |
| A (`a455`) | `variant-a-455/` (`dogtra-rx-a455`) | MC3361B superhet, 455 kHz IF, `>= 35 kHz` (`+/-17.5 kHz @ -6 dB`) ceramic filter `FL701` (`C55862935`), `470 µH +/-5%` quadrature tank `L701` (`C295109`), plus jumper-selectable wider-IF bypass fallback | Dedicated hardware FM limiting-IF discriminator. The SWN-1900S filing lists a 20 dB bandwidth of ~8.27 kHz, which fits inside `FL701`'s guaranteed `>= 35 kHz` passband with margin; an uncharacterized ~122 kHz tank-only bench fallback is selectable via bare-copper solder jumpers if tone spacing exceeds `FL701`. |
| B (`biq`) | `variant-b-iq/` (`dogtra-rx-biq`) | Filterless high-gain quadrature I/Q SDR (`L801`/`C801` 27.195 MHz LC preselector, `Q801` unilateral RF buffer, `SN74LVC74ADR` ÷4 Johnson quadrature divider, dual `SN74LVC1G3157` commutating mixers, `TLV9062IDR` `G = 100` baseband amplifiers) | Non-MC3361, ceramic-filter-free, modulation-agnostic direct-conversion / low-IF complex I/Q receiver (`21.6 kHz` `-3 dB` / `32.6 kHz` `-6 dB` mixer-loaded end-to-end complex BW for ESP32-C3 interleaved `~41.7 kS/s`/ch `ADC1`). Covers arbitrary FSK/OOK/ASK modulation or MC3361 discriminator assumptions in software. |

`UA31136` / LCSC `C127028` was out of stock and uses TSSOP-16 rather than SOIC-16 `MC3361B`; it is blacklisted and unused.

## Power

`J101` pin 1 expects **3.3 V** from the external ESP32-C3 board, with ground on pins 2 and 12. Do not feed 5 V into `J101`.

The default supply is `J101` 3.3 V through solder jumper `JP101`, bridged from pad 1 to pad 2. `J102` is a separate 5 V input; `ME6211C33M5G-N` `U101` (`500 mA`) makes a local 3.3 V rail from that 5 V. To use the fallback, cut the `JP101` 1–2 trace and bridge pads 2–3. Do not bridge all three pads, and do not connect both 3.3 V sources together.

Header or LDO 3.3 V enters `+3V3`. Ferrite `FB101` (`200 mA` rated) feeds the RF rail `+3V3_RF`. Ferrite `FB102` (`200 mA` rated) feeds the analog rail `+3V3_A`. Keep the external MCU and capture-board grounds common.

Verified 3.3 V current budgets:

| Variant | RX current (typ / max) | TX current (typ / max) | Supply margin |
| --- | --- | --- | --- |
| A (`a455`) | `35.2 mA / 60.4 mA` | `39.1 mA / 77.2 mA` | `< 100 mA` `J101` header budget, `< 41%` of `200 mA` `FB101`/`FB102`, `< 18%` of `500 mA` `ME6211` `U101` |
| B (`biq`) | `53.8 mA / 86.3 mA` | `38.8 mA / 67.3 mA` | `< 100 mA` `J101` header budget, `< 41%` of `200 mA` `FB101`/`FB102`, `< 18%` of `500 mA` `ME6211` `U101` |

## Header pinout

The `J101` pinout is identical on Variants A and B. Pin 1 is the square pad, marked on the silkscreen.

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
- Shared antenna through `SN74LVC1G3157` `U301` followed by post-switch `1 nF` C0G DC-blocking capacitor `C311` (`ANT_SW` to `ANT`), eliminating DC current into the grounded 1-turn loop and keeping `U301` centered inside `[0, 3.3 V]` during TX (firmware should disable `CLK1`/`CLK2` low `>= 2 µs` before deasserting `TX_EN` to prevent TX-to-RX discharge transients into `RX_IN`).
- Printed 27 MHz 1-turn `ANT`-to-`GND` loop (`AE301`, `28 × 18 mm` centerline / `29 × 19 mm` outer copper, `1.0 mm` 1 oz trace with `R = 2.5 mm` rounded corners, `498.63 mm²` centerline area, `87.71 mm` centerline perimeter) with rounded/mitered `ANT` bends and 4-layer ground/routing keepouts. Grover/Paul flat-strip inductance scaled for `R = 2.5 mm` corners gives free-space `L_0 ≈ 67.4 nH` (`C_res ≈ 509 pF` at `27.195 MHz`), or `L_eff ≈ 54–61 nH` (`C_res ≈ 565–636 pF`) with `10–20%` eddy-current reduction from surrounding ground pours.
- Pre-assembled tuning bank: trimmer `CV301` (`8–40 pF`, `JZ400HV`, `C3273268`), fixed `C302` (`330 pF`), and five pre-assembled 0603 C0G capacitors (`C303` `22 pF`, `C304` `33 pF`, `C305` `220 pF`, `C309` `68 pF`, `C310` `100 pF`) selectable via open solder jumpers `JP301`–`JP305` (`338–813 pF` total, zero loose-part soldering), resonating `42.1–101.3 nH` at `27.195 MHz` with `+10 pF` minimum step overlap.
- Through-hole wire-antenna pad `J301` (`WIRE_PAD`, `2.2 mm` pad / `1.0 mm` PTH drill) paired with an adjacent `1.6 mm` NPTH strain-relief anchor hole for multi-metre `λ/4` wire reception.
- Test pads (`TP101`–`TP109` for `3V3`, `GND`, `SDA`, `SCL`, `AUDIO`, `ENV`, `TXEN`, `FSK`, `MUTE`, plus `TP301` `TUNE` on `ANT`) and 3.3 V power LED `D101`.

## Variant receive architectures and verified budgets

### Variant A (`a455` — 455 kHz MC3361B superhet)

- **Default filtered mode (datasheet-guaranteed):** `Si5351A CLK0` (`LO_RX`) feeds `U501` pin 1 (`OSC1`) through an AC-coupled external LO attenuator (`R508 = 1 kOhm`, `R509 = 330 Ohm`, `C505 = 1 nF C0G` -> `~298 mVrms`, `0 nA` DC pull), while `FL701` (`HCCF2-455.000-LTCAUL`, `C55862935`) provides `>= 35 kHz` (`+/-17.5 kHz @ -6 dB`) passband with AC-coupled `10 kOhm` input/output terminations (`C707`/`R701` and `C708`/`R702`, `100 nF` + `10 kOhm` -> `1525.4 Ohm` input and `1331.9 Ohm` output with `C507` envelope tap at `455 kHz`, `0 nA` DC pull on `MC3361B` mixer/limiter pins). Quadrature discriminator coil `L701 = 470 µH +/-5%` (`TDK NLV32T-471J-EF`, `C295109`, `Inductor_SMD:L_TDK_NLV32_3.2x2.5mm`) returns directly to `+3V3_RF` with local `100 nF` decoupling `C706`, paired with fixed `C701 = 180 pF` C0G, pre-assembled C0G trimming bank `JP702`–`JP705` (`C702 = 68 pF` pre-bridged, `C703 = 22 pF`, `C704 = 33 pF`, `C705 = 47 pF` open), and default `R703 = 20 kOhm` damping (`f_0 = 456.1 kHz`, `Q_L = 7.47`, `-3 dB BW = 61.1 kHz`). `U501` pin 9 (`AUDIO_RAW`) drives `R506 = 1 kOhm` into `AUDIO_FILT` (`U501` pins 10–11 unity-parked via `R505 = 68 kOhm`; `U501` pin 14 mutes `AUDIO_FILT` by `42.3 dB` when `RX_MUTE` pulls pin 12 LOW) and `audio_superhet` biases `ADC_AUDIO` and `ADC_SPARE` at `1.10 V` (`83 Hz` HPF, `4.01 kHz` `-3 dB` LPF on `ADC_AUDIO`).
- **Bypassed wider-IF bench fallback (estimated, uncharacterized in MC3361B datasheet):** Bridging `JP502` routes `MIX_OUT` to `LIM_IN` through `C508 = 100 nF` (`0.0003 dB` insertion loss, `0 nA` DC pull), cutting `JP701` disconnects `FL701` pin 3 from `GND`, and bridging `JP706` parallels `R704 = 10 kOhm` across `R703` (`Q_L = 3.74`, `-3 dB BW = 122.3 kHz`, `~60–80 kHz` estimated linear FM capture range; `MC3361B` datasheet characterizes discriminator linearity at narrow IF only).

### Variant B (`biq` — quadrature I/Q SDR)

- **RF front-end (`mod_rx_iq_sdr`, `801+`):** `27.195 MHz` parallel LC preselector (`L801 = 330 nH` `C502010` || `C801 = 100 pF` `C14858`, `f_0 = 26.41 MHz`, `-3 dB BW = 12.86 MHz`, `32.6 dB` rejection at `1 MHz`, `15.2 dB` rejection at `81.6 MHz` 3rd LO harmonic with `C804` envelope tap and mixer load) AC-coupled via `C802 = 47 pF` C0G into `Q801` (`MMBT3904`) unilateral common-emitter RF buffer (`+6.9 dB` unloaded / `-1.5 dB` mixer-loaded stage gain, `27.2 dB` reverse LO-to-antenna isolation). `C804 = 1 nF C0G` (`C163508`) taps `RX_IN` into the shared `envelope` module (`ENV_SRC`).
- **Quadrature LO and commutating mixers:** `Si5351A CLK0` runs at `4 × f_LO ≈ 108.78 MHz` into `U801` (`SN74LVC74ADR`, `C7864`, `SOIC-14`, datasheet-guaranteed `f_max >= 150 MHz` at `3.3 V`, `-40..85 °C`) wired as a ÷4 Johnson quadrature divider (`LO_I` `0°`, `LO_Q` `90°`), driving matched `SN74LVC1G3157` (`U802`, `U803`, `C10426`) differential commutating sampling mixers (`R806`/`R807 = 330 Ohm`, `C810`–`C813 = 10 nF`, with optional symmetric `-17.5 dB` strong-signal attenuators `R810`/`R811 = 150 Ohm` behind open jumpers `JP801`/`JP802`).
- **Baseband conditioning and verified balance:** `U805` (`MCP6001T-I/OT`, `C116490`) buffers the `1.65 V` `VREF_IQ` rail; `U804` (`TLV9062IDR`, `C398355`, `10 MHz` RRIO dual CMOS op-amp) provides `G = 100` (`40 dB`), `HPF = 155 Hz`, and `LPF = 14.0 kHz` at the op-amp (`11.3 kHz` `-3 dB` after post-amp `1 nF C0G` `C820`/`C825`; `10.8 kHz` `-3 dB` / `16.3 kHz` `-6 dB` mixer-loaded end-to-end -> `21.6 kHz` `-3 dB` / `32.6 kHz` `-6 dB` two-sided complex BW for ESP32-C3 interleaved `~41.7 kS/s`/ch `ADC1`, with `20.2 dB` end-to-end rejection at `41.7 kHz` and `35.7 dB` at `83.3 kHz`). Verified SPICE I/Q amplitude balance is `0.004 dB`, quadrature phase is `91.05°`, and RF-generator-to-ADC voltage gain is `+30.8 dB` (`+32.8 dB` per channel from `RX_IN`).

### Verified 10 m TX/RX link budgets

- **TX (`AE301` printed loop at 10 m, shared A and B):** `35.49 dBµV/m` Peak (`+18.49 dB` link margin over `17 dBµV/m` collar threshold; `+16.55 dB` margin with eddy-current derating; `-52.9 dB` below the FCC 47 CFR §15.227 limit of `80 dBµV/m` Avg / `100 dBµV/m` Peak at 3 m).
- **RX Variant A (`a455`):** `J301` `λ/4` wire provides `+13.32 dB` margin over `22 dBµV/m` Peak at `10 m`; `AE301` printed loop provides `+6.33 dB` bench margin at `0.5 m`.
- **RX Variant B (`biq`):** `AE301` printed loop provides `+6.79 dB` bench margin at `0.25 m` and `+7.39 dB` at `0.5 m`; `J301` `λ/4` wire provides `+13.58` to `+19.84 dB` multi-metre margin.

## Default stuffing and DNP parts

Both Variant A (`dogtra-rx-a455`) and Variant B (`dogtra-rx-biq`) have **zero DNP component footprints** in their schematics, PCBs, and BOMs. Every placed component is pre-assembled by default, and bench tuning or fallback options switch pre-assembled parts in or out via bare-copper solder jumpers (`exclude_from_pos_files exclude_from_bom`, `F.Paste` cleared). Part selection, archived/blacklisted parts, and settled catalog notes are in [`parts.md`](parts.md); component datasheets are in [`docs/reference/part-specs/`](../docs/reference/part-specs/INDEX.md).

Populated by default:

- **Shared (`header_power`, `si5351_clock`, `antenna_rf`, `envelope`):** `ME6211C33M5G-N` `U101` 5 V fallback regulator (isolated until `JP101` is moved to pads 2–3), `Si5351A` `U201` + `10 pF` `25 MHz` crystal `Y201`, TX switches `U202`/`U203` + `R201 = 100 Ohm` + 5th-order TX LPF (`C312`–`C314`, `L303`–`L304`), T/R switch `U301` + `C311 = 1 nF C0G`, `CV301` (`8–40 pF`) + `C302` (`330 pF`) + pre-assembled C0G tuning bank `C303`–`C305`, `C309`–`C310` (gated by open `JP301`–`JP305`), and the two-stage 3.3 V `MMBT3904` envelope front-end (`Q402`/`Q401`, `R411`, `R413`, `C407`, open bypass `JP401`) + `BAT54S` Greinacher doubler `D401` + `MCP6001T-I/OT` `U402`.
- **Variant A (`a455`):** `MC3361BPG-S16-R` `U501`, `FL701 = HCCF2-455.000-LTCAUL` (`C55862935`, `>= 35 kHz`, pin 3 grounded via default-bridged `JP701`) with AC-coupled `10 kOhm` terminations (`C707`/`R701`, `C708`/`R702`), bypass cap `C508 = 100 nF` (gated by open `JP502`), `L701 = 470 µH +/-5%` (`TDK NLV32T-471J-EF`, `C295109`), `C701 = 180 pF` + pre-assembled C0G cap-bank `C702`–`C705` (`68/22/33/47 pF` gated by pre-bridged `JP702` and open `JP703`–`JP705`), `R703 = 20 kOhm` default damping + `R704 = 10 kOhm` wider-IF damping (gated by open `JP706`), and `MCP6001T-I/OT` `U601` audio LPF.
- **Variant B (`biq`):** `L801 = 330 nH` (`C502010`) + `C801 = 100 pF` (`C14858`) preselector, `Q801` (`MMBT3904`) RF buffer, `C804 = 1 nF C0G` (`C163508`) envelope tap, `U801` (`SN74LVC74ADR`, `C7864`) ÷4 quadrature divider, `U802`/`U803` (`SN74LVC1G3157`, `C10426`) commutating mixers + pre-assembled `R810`/`R811 = 150 Ohm` attenuators (gated by open `JP801`/`JP802`), `U805` (`MCP6001T-I/OT`, `C116490`) `VREF_IQ` buffer, and `U804` (`TLV9062IDR`, `C398355`) dual baseband amplifier.

Eliminated legacy DNP footprints:

- `FL702` (`C19186009`, narrow `+/-4 kHz` ceramic discriminator with mismatched triangular package — blacklisted and removed) and old `L701` (`C724310`, `+/-20%` power inductor — blacklisted and replaced by populated `C295109`).
- `C203`, `C204` (`C1647`, `18 pF` external Si5351A crystal load caps — archived and removed).
- `R405`, `R507`, `R502` (`0 Ohm` DNP bypass/tap resistors — converted to bare-copper solder jumpers `JP401`, `JP501`, and `JP502`).

## ERC, DRC, and schematic parity

Verified in KiCad 10.0.9 (`kicad-cli sch erc` and `kicad-cli pcb drc --severity-all --schematic-parity`) and `python3 hardware/tools/check_parts.py check --strict`:

| Variant | Folder / stem | ERC | DRC | Unconnected pads | Schematic parity |
| --- | --- | --- | --- | --- | --- |
| A (`a455`) | `variant-a-455/dogtra-rx-a455` | 0 errors, 6 warnings | 0 violations | 0 | 0 errors |
| B (`biq`) | `variant-b-iq/dogtra-rx-biq` | 0 errors, 6 warnings | 0 violations | 0 | 0 errors |

- The 6 pre-existing ERC warnings on each variant are `lib_symbol_mismatch` on cached root-sheet `Jumper` symbols (`JP101`, `JP301`–`JP305`), kept unchanged to preserve wired pin coordinates.
- `python3 hardware/tools/check_parts.py check --strict` passes with `43 active parts, 4 archived parts, 17 blacklisted entries, 0 errors, 0 warnings`.
- Reports: `variant-a-455/erc.rpt`, `variant-a-455/drc.rpt`, `variant-b-iq/erc.rpt`, and `variant-b-iq/drc.rpt`.

## Fabrication files

Each variant folder (`variant-a-455/fab/`, `variant-b-iq/fab/`) contains Gerbers (including inner ground layers `*-GND.g1` and `*-GND2.g2`), Excellon drill files, `*-BOM.csv`, and `*-CPL.csv`.

- `*-CPL.csv` is exported with `--exclude-dnp` using KiCad's Y-axis sign convention (matching JLCPCB's KiCad CPL option) and omits non-placed copper features (`AE*`, `TP*`, `JP*`, `J301`).
- `*-BOM.csv` uses `Comment,Designator,Footprint,LCSC,Qty,DNP` columns; all rows on Variants A and B are populated (`0` DNP rows).
- Upload each variant as a separate PCB + assembly order in one checkout (do not panel the variants together), ordering the minimum order of each variant.
- Pre-ordering, clearance, and ordering checks are in [`checklists/`](checklists/INDEX.md).

## Renders

Top and bottom renders are in [`renders/`](renders/).
