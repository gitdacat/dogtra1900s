# Official Dogtra 1900S Handsfree remote hardware

This document collects what is currently known about the real Dogtra 1900S Handsfree remote (transmitter) hardware. It is based on teardown photos of one opened remote, the public FCC filings for FCC IDs SWN-ARCHANDSFREE and SWN-1900S, and public related projects.

Nothing here decodes the 1900S radio protocol. The bit timing, tone spacing, and frame format of the 1900S are still unknown. Chip markings are recorded as they appear in the photos. A marking is not a part number unless it is stated to be one, and every chip whose part could not be established is marked **unidentified**.

Photos named below are listed in [photo-index.md](photo-index.md). FCC documents are in [`docs/reference/fcc/`](../../reference/fcc/) in this repository.

## 1. The remote in hand

Sources: back-label photo `photos/label-back-fcc-id.jpg`, overview photo `photos/board-chip-side-overview.jpg`, and FCC external/internal photos (`docs/reference/fcc/`).

- Upper label text: `dogtra® 1900S HANDSFREE`, `FCC ID: SWN-ARCHANDSFREE`, serial number **`113208`**, `CE` and WEEE crossed-out wheeled-bin marks, and `Made in Korea` (no ISED/IC ID or charger rating appears on the back labels).
- Lower patent label: `MFD UNDER ONE OR MORE OF THE FOLLOWING U.S. PATENT NUMBERS: 6,135,060; 6,131,535; 6,222,506; 6,474,269` and `Dogtra 310-534-0101` (Dogtra's Torrance, CA telephone number).
- Dimensions (from the steel rulers in `SWN-1900S/External-Photos-4225958.pdf` after subtracting the 15 mm L-square base offset): case body ~100 mm × 46 mm × 33 mm (~115 mm to the top of the dial; ~155 mm overall with the ~55 mm exposed screw-on helical antenna).
- Top-mounted `0–127` Rheostat dial is a chassis-mounted **3-wire analog potentiometer** (`Blue / Red / Black` wires to board header `LEVEL`), not a rotary encoder.
- Bottom elastomer flap (retained by one silver Phillips screw) covers a coaxial DC charging barrel port (`JACK`). A round permanent magnet is glued inside the bottom boss of the rear shell behind the external red dot to actuate magnetic-reed collar switches.
- Five perimeter screws open the rear shell. On 23 December 2026 the rear shell was removed and the chip/coil side of the PCB was photographed; the PCB remained screwed into the front shell, so the front LCD/button side of this specific unit has not been photographed.

The remote is sold as a 1900S Handsfree, but its FCC ID is SWN-ARCHANDSFREE (ARC Handsfree), not SWN-1900S. Both filings are covered in section 4.

## 2. Board

Sources: teardown photos `photos/board-silk-arc-tx-hf.jpg`, `photos/board-hf-0628-and-nearby-chips.jpg`, `photos/board-chip-side-overview.jpg`, `photos/rf-coils-and-trimmer.jpg`, and FCC internal photos `SWN-ARCHANDSFREE/Internal-Photos-3508388.pdf` and `SWN-1900S/Internal-Photos-4225959.pdf`.

- **Board revision silk:** **`ARC_Tx+HF_R[ev]0.4`**. The middle letters are covered by wires, and the trailing revision digit is clearly **`.4`** (newer than `ARC_Tx+HF_Rev0.2` in the 2017 `SWN-ARCHANDSFREE` filing).
- **Date and PCB vendor markings:** Below `.4`, the visible characters are **`...608`** preceded by a curved stroke partly hidden under the wires, matching Dogtra's 6-digit `YYMMDD` artwork date format (`150624` on `SWN-1900S`, `170327` on `SWN-ARCHANDSFREE` `Rev0.2`). Further down sit a stylized `S®` bare-PCB vendor mark, the UL recognition symbol (`ЯU`) with a vendor triangle and `JDH-1...`, and **`J21020J`** (a bare-PCB UL/lot code; `2102` aligns with the `2049` date code on `U6`).
- **Debug pads, connectors, and switches:**
  - `Rev0.4` places a vertical 4-pad column **`TP1`–`TP4`** (each routed left into a dedicated via) above the round **`BATT`** pad, plus **`Q10`**, an adjacent `SOT-23`, **`C37`**, and the **`R26`/`C36`** network (two `0603` pads unpopulated) in the upper-right area. Earlier `Rev0.2` (`3508388` p. 2) lacked `TP1`–`TP4` and `Q10`/`C37` and instead labeled mid-board debug pads **`SWC`**, **`SWD`**, and **`P3`** (ARM Serial Wire Debug naming) plus `3.3V` beside `LEVEL`.
  - Bottom-left (`JACK` area): unpopulated `2×3` female socket **`P1`** (absent on `SWN-1900S`, which has only a 2-pin `DATA` / `5V` header) and a 2-pin shrouded DC charger header (unplugged during teardown).
  - Bottom-right: 2-pin battery header (`P6`) wired (`Red` / `Black`) to the green-wrapped **DC 7.4 V** (2S Li-Po) battery pack.
  - Five tactile switches are populated across all three boards: 2 right-angle side switches straddling `LEVEL` (`SW1` = `Nick`, lower = `Constant`), 1 right-angle switch on the opposite edge (`On/Off`), and—visible on the FCC LCD/button-side photos—2 front dome switches (`Pager` upper, 2nd-dog lower hidden behind the 1-dog front housing) plus 3 unpopulated through-hole pads for the `1902S` `Nick/Constant` toggle switch.
- **Two separate RF sections across the PCB:**
  1. **27.195 MHz collar transmitter (chip/coil side, shared with `SWN-1900S`):** 6-pad SMD `X1` (`27.19 MHz` mark) feeds `SOT-89` stage `Q1`, ~9-turn horizontal choke `L1`, and a **side-mounted through-hole `TO-220` final PA `Q2`** (supply-switched from `BATT` via `Q3` and `R9 = 100 Ω`). Following `Q2` are three **mutually orthogonal air-core copper coils**—vertical open-bore `L2` (~3.5–4 turns, Z-axis; bare green solder mask is visible inside the bore with **no tuning slug**), `L3` (11 turns, Y-axis), and `L4` (10 turns, X-axis)—forming a 3-axis harmonic low-pass / matching filter into fixed green axial inductor `L5` and the bolted antenna L-bracket. No integrated 27 MHz radio IC is present.
  2. **Short-range `+HF` Handsfree receiver (LCD/button side on `ARC_Tx+HF_Rev0.2`, absent on `SWN-1900S`):** `SWN-ARCHANDSFREE/Internal-Photos-3508388.pdf` (p. 1) shows an etched **5-turn PCB meander antenna (`Ant1`)**, a **~28/32-pin QFN wireless IC (`U7`)**, a **4-pad SMD crystal (`X4`)**, and passive matching network (`L10`, `C40`–`C53`) between the two front dome switches; on `SWN-1900S` (`4225959` p. 4) that entire region is bare ground plane. This subsystem receives button presses (~5 m range) from the `HF10U` Handsfree strap unit. Whether `Rev0.4` keeps the exact same front-side `U7`/`Ant1` layout has not been verified visually because the front side of `Rev0.4` was not unscrewed.

## 3. Components and markings

| Designator / Item | Marking as read | Package / location | Identification & connections | Source |
|---|---|---|---|---|
| `U3` (main IC) | `HF` / `0628` (on adhesive sticker) | **64-pin LQFP (`16 × 4`)**, Pin-1 dimple at bottom-right | **Unidentified.** `HF / 0628` (like `1900 / V3` on `SWN-1900S`) is printed on an off-white sticker covering the epoxy body. Directly drives the **13 (`7 + 6`) through-hole pins** of `LCD1` (plus 2 backlight pins at `P7`/`D5`). | `chip-hf-0628-closeup.jpg`, `chip-hf-0628-marking.jpg`, `board-hf-0628-and-nearby-chips.jpg` |
| `U6` | `Z3HI` / `2049` / `• 595` | **10-pin MSOP-10 / VSSOP-10** above the 2-pin battery plug | **Unidentified.** `chip-s6s-and-power-package.jpg` and `chip-z3hi-closeup.jpg` show **this same physical IC** rotated 180° (`S6S` / `G70Z` / `21H01` was an upside-down reading of `• 595` / `2049` / `Z3HI`). Only 10 pins, so not a 16-pin `*595` shift register; `2049` matches a `YYWW` date code. Wired between `JACK`/`D3`, `10-25L`, and the 7.4 V battery header (`U6` was an 8-pin `SOIC-8` on `SWN-1900S`); a 2S charger/protection IC is an unconfirmed candidate role. | `chip-z3hi-closeup.jpg`, `chip-s6s-and-power-package.jpg`, `chip-hf-0628-closeup.jpg` |
| `U7` + `X4` (`Rev0.2` front) | Unreadable in FCC photo | ~28/32-pin QFN + 4-pad SMD crystal on LCD/button face, wired to meander `Ant1` | **Unidentified.** Short-range wireless receiver IC for the 5 m `HF10U` Handsfree strap button (present on `SWN-ARCHANDSFREE` `Rev0.2`; absent on `SWN-1900S`). | `SWN-ARCHANDSFREE/Internal-Photos-3508388.pdf` p. 1 |
| `Q1` | Worn / unreadable | `SOT-89` above `X1` | **Unidentified.** 27.195 MHz RF pre-driver / oscillator stage between `X1` and `L1`/`Q2`. | `board-hf-0628-and-nearby-chips.jpg`, `3508388` p. 2 |
| `Q2` | Hidden (tab faces case wall) | Through-hole **`TO-220`** on upper-left edge beside `L1`–`L4` | **Unidentified.** 27.195 MHz final RF power transistor. | `board-silk-arc-tx-hf.jpg`, `3508388` pp. 2–3, `4225959` pp. 2–3 |
| `Q3` | `•DY` / `104` | `SOT-89` (1 left tab, 3 right leads) below `BATT` | **Unidentified.** Sits between `BATT`, `R9` (`101` = `100 Ω`), and the RF stage supply. | `rf-coils-and-trimmer.jpg`, `board-silk-arc-tx-hf.jpg` |
| `U4`, `U2`, `U5` | `U4` & `U2` faint; `U5` = `PD7` | `U4`: `SOT-23-5` above-right of `U3`; `U2`: `SOT-23-6` above `C20`; `U5`: `SOT-23/323` left of lower LCD pins | **Unidentified.** Also on the LCD/button face (`3508388` p. 1, `4225959` p. 4) is a DC-DC converter cluster (`U1` `SOT-23-5/6`, diode, `C1`, and square SMD inductor). | `board-chip-side-overview.jpg`, `rf-coils-and-trimmer.jpg`, `chip-hf-0628-closeup.jpg` |
| `Q8` (+ twin), `Q10` (+ twin), `Q5` | `Q8` & twin = `NH` / `C7`; others faint/blank | `SOT-23` / `SOT-323` packages around `U3`, `JACK`, and `TP1`–`TP4` | **Unidentified.** | `chip-hf-0628-closeup.jpg`, `rf-coils-and-trimmer.jpg` |
| `D3` & tantalum caps | `D3` worn; caps = `10-25L` (`H4 ⊕` left, `N1 ⊕` right) | 2-pin flat-lead diode beside `JACK`; two Case-B molded SMD tantalums at bottom-left and bottom-right | `D3` is **unidentified** (charger/battery protection diode next to `JACK`—the worn 2-pin part in `chip-s6s-and-power-package.jpg`). The two `10-25L` parts are `10 µF, 25 V` tantalum capacitors supporting the `10 V` charger input. | `chip-s6s-and-power-package.jpg`, `board-chip-side-overview.jpg` |
| `X1` | `ZQM07021` / `• E27.19M` | **6-pad `5.0 × 3.2 mm` SMD** seam-sealed package, silk `X1` | 27.195 MHz transmit reference (`E27.19M` is a 7-character lid truncation; same `...27.19M` 6-pad part appears on `SWN-1900S`). Center pads 2 & 5 tie to GND; Pad 1 (`•`) routes into an RC/divider bank (`R12 = 100 kΩ`, `R11 = 82 kΩ`, `C17`, `R14`, `R15`) toward `U3`; Pad 3 routes to `3.3 kΩ` (`332`). Whether `X1` is a 6-pin VCXO or a passive crystal is unconfirmed. | `crystal-x1-27-19mhz.jpg`, `crystal-x2-400b.jpg` |
| `X2` | `400.B` | **6-pad (3-terminal, center-grounded) SMD** ceramic-base/metal-cap package, silk `X2` | Probably a 4.00 MHz clock for `U3` (**inferred**, not measured). Outer terminals connect to `U3` **Pin 37** and **Pin 41** (`Pin 38` grounded), with **two external `0603` load capacitors (`C34`, `C35`) populated to GND**. | `crystal-x2-400b.jpg`, `chip-hf-0628-closeup.jpg` |

Confirmed SMD resistor markings on the teardown board: `R29 = 1R0` (`1.0 Ω`, left of `X1`), `R9 = 101` (`100 Ω`, below `L2`), `332` (`3.3 kΩ`, on `X1` Pad 3), `R11 = 823` (`82 kΩ`) and `R12 = 104` (`100 kΩ`, below `X1`), `R34 = 472` (`4.7 kΩ`, below `Q8`), and `103` (`10 kΩ`) on `R2`–`R4` and on the right-edge `U3` bank (`R19`, `R22`–`R25`, `R27`, `R33`, `R35`, `R36`). No datasheet has been matched to any of the unidentified semiconductors.

## 4. FCC filings

Both filings are public and in [`docs/reference/fcc/`](../../reference/fcc/). Both were tested at 3 m by KOSTEC Co., Ltd. under **47 CFR Part 15 Subpart C §15.227** (`26.96–27.28 MHz` unlicensed band; 3 m limits `100 dBµV/m` Peak and `80 dBµV/m` Average). In both cases the schematics, block diagram, parts list, PCB layout, and operational description were filed as confidential.

### SWN-ARCHANDSFREE (ARC Handsfree, 2017)

This is the FCC ID on the remote in hand (`Test-Report-3508384.pdf`, FCC-only filing, tested `2017-07-07` on prototype hardware `ARC_Tx+HF_Rev0.2` / `170327`).

- **Frequency & test mode:** `27.195 MHz` (1 channel), modulation listed as **FM**, tested *"Constantly transmitting with a carrier at maximum power"*, worst-case `X`-axis, Vertical loop polarization.
- **Fundamental field strength at 3 m (p. 12):** **`43.40 dBµV/m` Peak** and **`42.67 dBµV/m` Average** (**`PK − AV = 0.73 dB`**, showing a continuous constant-envelope test carrier during this measurement rather than burst gating or OOK).
- **20 dB bandwidth plot (p. 17):** `261.9 kHz` (reported as `262 kHz`), `M1 = 27.1936 MHz`, `T1 = 27.0648 MHz`, `T2 = 27.3267 MHz`, measured with `RBW = 100 kHz`, `VBW = 300 kHz`, `Span = 1.0 MHz`. Because a `100 kHz` Gaussian RBW filter alone has a theoretical `-20 dB` width of ~258 kHz, this plot reflects the analyzer filter shape and does not resolve the signal's true bandwidth or tone structure.
- **Harmonics & spurious emissions (`30–1000 MHz`, p. 12):** 2nd harmonic at `54.39 MHz` (printed as `35.54 dBµV/m`, though the raw table columns sum to `36.54 dBµV/m` against the `40.00 dBµV/m` limit), 5th harmonic at `135.97 MHz` (`27.81 dBµV/m`), and a **non-harmonic spur at `414.54 MHz` (`30.36 dBµV/m`)** consistent with UHF local-oscillator leakage from the front-side `+HF` wireless receiver (`U7`).
- **MPE, antenna & charger:** Screwed helical antenna (`0.5 dBi`); DC 7.4 V battery; wall adapter `HK-AW-100A150-US` rated **`10 V DC, 1.5 A`** center-positive (`External-Photos-3508387.pdf` p. 4). `MPE-Calculation-3508385.pdf` back-calculates radiated `EIRP = 0.000013 mW` (`-48.86 dBm` at `+3 dB` tolerance) from the 3 m field strength without accounting for electrically small helix mismatch loss; actual PA power from `Q2` is much higher.

### SWN-1900S (1900S / 1902S, 2019)

This is a joint **FCC Part 15.227 + ISED Canada (`RSS-310` / `RSS-GEN`)** filing (`Test-Report-4225955.pdf`, tested `2019-02-07` to `2019-02-08`). `RSS-GEN` §6.7 required reporting 99% Occupied Bandwidth and an ITU emission designator, which accounts for `F1D` appearing here while `SWN-ARCHANDSFREE` listed `FM`. Family model `1902S` (2-dog) is declared electrically identical (`Declaration-of-Similarity-4225945.pdf`).

- **Frequency & test mode:** `27.195 MHz` (1 channel), modulation **FSK**, emission designator **`F1D`** (single-channel digital frequency modulation, no subcarrier), tested *"Constantly transmitting with a modulated carrier at maximum power"*, worst-case `X`-axis, Horizontal loop polarization.
- **20 dB & 99% OBW plot (p. 11, Agilent `N9010A`, `CF = 27.195000 MHz`, `Span = 50 kHz`, `RBW = 1.0 kHz`, `VBW = 3 kHz`):**
  - **99% Occupied Bandwidth:** **`7.709 kHz`**; **-20 dB Bandwidth:** **`8.270 kHz`**; **Transmit Freq Error:** **`+560 Hz`** (power centroid at **`27.195560 MHz`**, `+20.6 ppm`).
  - **Spectral shape:** Forms a **single unimodal rounded peak** (`-3 dB` width ~2.5–3.0 kHz, `-10 dB` width ~5.0–5.5 kHz, `-30 dB` width ~10.5–11 kHz, subtle shoulders near ±6.5–7.5 kHz at ~33–35 dB down). Separate FSK tone peaks are not resolved at `RBW = 1.0 kHz`, showing that the tone spacing is compact enough to merge within a ~3 kHz main lobe while keeping 99% of RF energy inside `7.709 kHz`.
- **Modulated fundamental Peak vs. Average at 3 m (p. 15):** **`59.35 dBµV/m` Peak** vs **`40.13 dBµV/m` Average** (**`PK − AV = 19.22 dB`**). Because the entire `7.709 kHz` spectrum sits inside the `9 kHz` CISPR Band B receiver bandwidth, a `19.22 dB` linear-average drop corresponds to an **`~10.9%` ($10^{-19.22/20}$) on-air RF burst duty factor**, indicating periodic FSK command bursts rather than a continuous 100%-duty carrier.
- **Harmonics & board comparison (`Internal-Photos-4225959.pdf`):** Harmonics appear at `54.43 MHz` (`23.19 dBµV/m` QP), `81.60 MHz` (`20.41 dBµV/m` QP), and `135.98 MHz` (`10.24 dBµV/m` QP), with **no `414.54 MHz` spur**. The board (`ARC,1900S_Tx_Rev2.`, `150624`, `LQFP-64` `U3` stickered `1900 / V3`) shares the core 27.195 MHz transmitter layout with `ARC_Tx+HF` ("ARC" and "1900S" share that base PCB) and omits only the `+HF` front-side `Ant1` / `U7` / `X4` receiver and `P1` socket.

### What the two filings mean together

- Both products share the same core discrete `27.195 MHz` transmitter architecture (`X1` → `Q1` → `TO-220` `Q2` → orthogonal `L2`/`L3`/`L4` + `L5`) driven by an `LQFP-64` controller `U3`; `ARC_Tx+HF` adds a separate UHF (~414.54 MHz LO) receiver (`U7` + `X4` + `Ant1`) on the button/LCD face for the 5 m `HF10U` Handsfree button.
- In modulated `SWN-1900S` operation, the 27.195 MHz signal is compact narrowband FSK (`7.709 kHz` 99% OBW, `+560 Hz` centroid offset) transmitted in bursts averaging ~10.9% RF duty cycle (`PK − AV = 19.22 dB`).
- The remote in hand (`dogtra® 1900S HANDSFREE`, `SWN-ARCHANDSFREE`, `ARC_Tx+HF_Rev0.4`) was tested in 2017 (`Rev0.2`) only with a continuous unmodulated carrier (`PK − AV = 0.73 dB`) at `100 kHz` RBW, so its modulated spectrum, exact tone spacing, and burst timing still must be measured from captures.

## 5. Owner's manual information

From `SWN-ARCHANDSFREE/User-Manual-3508390.pdf` and `SWN-1900S/User-Manual-4225961.pdf`:

- **Modes & 12-second safety cutoffs:** `Nick` emits a momentary *"single pulse"* (*"fraction of a second"*); both `Constant` and `Pager` transmit while held up to a **12-second safety cutoff** (button must be released to re-trigger). Turning the `0–127` analog Rheostat dial *while holding `Constant`* updates collar stimulation immediately in real time—even in cold (`≤ 10 °F`) when LCD digits freeze—showing that `Constant` sends repeated frames carrying the live intensity reading rather than a single start/stop command.
- **Simplex link & factory-fixed 27.195 MHz codes:** Both manuals state the digital microprocessor offers *"thousands of unique codes"*, **no user TX-to-collar pairing procedure exists** (27.195 MHz collar IDs are factory-bound), and there is no return RF channel from the collar (the handheld 3-bar LCD shows handheld battery only; the collar LED blinks every `4 s` for its own battery state). Charging (`10 V` adapter with splitter cable, 2-hour Li-Po rapid charge) automatically disables the transmitter; a short press on `On/Off` toggles the LCD backlight.
- **`HF10U` Handsfree strap button (`3508390` pp. 11–13):** Works within ~5 m of the handheld (blocked by the human body; `-20 °C to +60 °C`; replaceable battery rated 7–10 years at `100 × 12 s`/day). Pairing binds `HF10U` to the handheld's `U7` receiver and maps it to one function: start with handheld **OFF**, hold `Power` (for `Constant`), `Power + Nick` (for `Nick`), or `Power + Pager` (for `Pager`) until rapid LED blink, then hold the `HF10U` button for `2 s`.
- **`1900S` / `1902S` vs `ARC Handsfree`:** The `1900S` collar uses a mechanical `On/Off` push-button (`≥ 35 lbs` dogs), whereas the `ARC` collar uses a magnetic reed switch (`≥ 15 lbs` dogs). `1902S` exposes the 2nd front button and adds a 2-position `Nick/Constant` toggle switch on the same `ARC,1900S_Tx_Rev2.` PCB.

These describe behavior and controls only; they do not disclose bit timing, tone frequencies, burst period, or frame format.

## 6. Related projects (hints only)

These projects cover other Dogtra models. None of them decodes the 1900S or the ARC Handsfree, and none of their timings should be assumed to apply.

- [biribiribiri/sparky](https://github.com/biribiribiri/sparky): decodes a Dogtra 2300NCP. It describes binary continuous-phase FSK at 27.15 MHz, symbols of 0.75 ms, demodulated tones of about 6.29 kHz and 1.76 kHz, and a frame of a fixed prefix followed by repeated command, collar ID and intensity fields.
- [remoshock/remoshock](https://github.com/remoshock/remoshock): supports Dogtra 200NCP and 600NCP. Its transmitter settings use 1500 samples per symbol at 2 MS/s (0.75 ms) for one and 1200 samples per symbol at 2 MS/s (0.60 ms) for the other, with different carriers and tone offsets. It notes that Dogtra models use incompatible protocols.
- [makyo/dogtra-py](https://github.com/makyo/dogtra-py): a placeholder repository with no protocol code.

Published Dogtra bit lengths found so far are 0.60 ms and 0.75 ms.

## 7. Open questions

- Which silicon parts are `LQFP-64` `U3` (under the `HF / 0628` and `1900 / V3` stickers), `MSOP-10` `U6` (`Z3HI / 2049 / • 595`), front-side QFN `U7` (`+HF` receiver), `Q1`–`Q3` (`Q3` marked `•DY / 104`), `U2`, `U4`, `U5` (`PD7`), `Q8` (`NH / C7`), and worn diode `D3`?
- Is 6-pad `X1` (`ZQM07021 / • E27.19M`) an integrated VCXO or a passive 27.195 MHz crystal pulled externally, and is `X2` (`400.B`) confirmed at 4.00 MHz on the bench?
- Does `ARC_Tx+HF_Rev0.4` retain the same front-side `U7` + `X4` + `Ant1` `+HF` receiver layout seen on `Rev0.2`, and what is the role of the added `Q10` / `C37` / `R26` / `C36` network on `Rev0.4`?
- What modulated bandwidth, tone spacing, bit timing, burst repetition period (~10.9% duty factor in `SWN-1900S`), and frame format does the `1900S Handsfree` remote in hand actually transmit?
