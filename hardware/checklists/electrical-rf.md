# Electrical, RF, and circuit checks

See [`INDEX.md`](INDEX.md) for completion order, scoring rules (`pass`/`fail` vs. `pass`/`fix`/`accept-risk`), shared notes, and skill pointers. Use stored datasheets in [`docs/reference/part-specs/`](../../docs/reference/part-specs/INDEX.md); the datasheets and SPICE skills in [`INDEX.md`](INDEX.md) cover extraction and simulation procedure.

## Power and host interface

- [ ] **External ESP32-C3 interface (A, B, C)** — Confirm the boards keep the external 3.3 V ESP32-C3 header in `header_power` with no onboard MCU or USB-C ([`docs/requirements.md`](../../docs/requirements.md)), checking [`hardware/README.md`](../README.md) for the interface the boards implement.
  - **Record:** Exact board model and revision, exposed 3.3 V GPIO/ADC pinout, physical header layout, and 3.3 V regulator current margin.
  - **Why:** A mismatched pinout, header gender, or regulator budget makes the capture board unusable even if the RF path works.
- [ ] **Default 3.3 V-only supply operation (A, B, C)** — Confirm default bench operation runs from the 3.3 V header supply (`+3V3_HDR` / `+3V3`) only, with the separate 5 V fallback header unpowered by default.
  - **Check:** Verify no fitted RF or envelope stage depends on the fallback `+5V` rail in the default stuffing, and verify regulator/header current margin for all fitted `3.3 V` loads.
  - **Why:** If any fitted receive or envelope stage requires `+5V`, default 3.3 V-only bench operation fails silently.
- [ ] **Accidental 5 V protection on `+3V3_HDR` (A, B, C)** — Confirm protection or keying so a 5 V USB jumper cannot reach the 3.3 V ICs via the MCU 3.3 V header (`+3V3_HDR`); the separate 5 V input header is the intended 5 V entry.
  - **Why:** 5 V on the 3.3 V header can destroy the Si5351, switches, MC3361, and op-amps and force a second order.
- [ ] **Low-frequency filtering on `+3V3_RF` and `+3V3_A` (A, B, C)** — Check the ferrite beads on the RF and analog 3.3 V rails against [`hardware/parts.md`](../parts.md) and the stored ferrite datasheet, and confirm filtering is adequate below 100 MHz.
  - **Why:** Ferrite beads mainly impede VHF noise; ESP32 and digital switching noise below 100 MHz can still reach the RF and analog rails.
  - **Criteria:** `pass` if remaining low-frequency ripple is small relative to the RF and ADC signals; `fix` with extra bulk or RC filtering if not.
- [ ] **Analog and interface signal levels (A, B, C)** — Check audio and conditioned analog outputs (`ADC_AUDIO`, `ADC_ENV`, `ADC_SPARE`, `ADC_Q`) against the external 3.3 V ESP32-C3 ADC's configured attenuation range.
  - **Check:** DC bias midpoint, peak-to-peak swing, source impedance/drive current, clipping margin, and overvoltage safety (no pin driven above 3.3 V or below ground). The repo target is a 0–2.5 V effective range ([`hardware/README.md`](../README.md)); actual measurable range depends on the configured ADC attenuation, and an unverified ceiling above 3.3 V must not be assumed.
  - **Why:** A clipped, unloaded, or over-range analog pin cannot be captured by the external ADC.

## Clock and RF front end

- [ ] **Si5351 crystal load (A, B, C)** — Confirm the fitted 25 MHz crystal in `si5351_clock` against [`hardware/parts.md`](../parts.md) and the stored crystal datasheet.
  - **Check:** Match total effective load capacitance (`C_internal + C_ext/2 + C_stray`) to the crystal's specified `C_L`. Per the Si5351A datasheet ([`docs/reference/part-specs/`](../../docs/reference/part-specs/INDEX.md)), use internal load capacitance when it covers the crystal and stay within the datasheet limit on added external equivalent load (`C_ext/2` plus stray capacitance). When external crystal load capacitors are disabled or depopulated, verify zero open-stub capacitance remains on `XTAL_A` and `XTAL_B`.
  - **Why:** Ensures reliable 25 MHz oscillator startup margin, avoids stub detuning, and keeps the 27.195 MHz LO/TX clocks within the frequency-accuracy and pulling-error budget.
- [ ] **Si5351 square-wave harmonics (A, B, C)** — Separately verify transmit harmonic filtering and receive LO harmonic behavior on `si5351_clock` and `antenna_rf`.
  - **Check:**
    - **Transmit path (`TX_TONE0`, `TX_TONE1`, `TX_RAW`, `TX_DRV`, `TX_SW`, `TX_RF`, `ANT`):** Confirm fundamental and odd-harmonic (`3f0`, `5f0`) filtering or attenuation before radiation from the antenna.
    - **Receive LO path (`LO_RX`):** Confirm mixer drive level and odd-harmonic mixing/spur behavior into the MC3361 (Variants A and B) or direct-conversion detector (Variant C).
  - **Why:** Unfiltered TX harmonics violate spectral cleanliness and radiate spurs, while excessive or poorly terminated LO harmonics spur the mixer or leak backward.
  - **Criteria:** `pass` if `TX_RF`/`ANT` harmonic emission is adequately attenuated and `LO_RX` drive/spurs sit within mixer margin; `fix` if `3f0`/`5f0` radiates excessively or LO harmonics overload or spur the front end.
- [ ] **Printed 27.195 MHz loop load (A, B, C)** — Check the printed loop, fitted shunt tuning capacitor, trimmer capacitor, pre-assembled solder-jumper-selectable fixed tuning capacitors, optional shunt inductor, and any DNP load options in `antenna_rf`.
  - **Check:**
    - Confirm a complete inductive 1-turn return path from `ANT` to `GND` (not an open or single-node ring).
    - Quantify 4-layer ground-pour eddy-current inductance reduction and keepout proximity loading alongside nearby wire and ground stray capacitance.
    - Verify pre-assembled solder-jumper-selectable fixed capacitor coverage (`TUNE_A`, `TUNE_B`, `TUNE_C`) plus the trimmer capacitor span `27.195 MHz` resonance without requiring loose DNP parts to be hand-soldered later.
  - **Why:** A small printed loop with eddy-current inductance reduction must tune onto `27.195 MHz` using only built-in pre-assembled tuning options and the trimmer.
  - **Criteria:** `pass` if the closed `ANT`-to-`GND` loop plus pre-assembled jumper-selectable capacitors and trimmer span `27.195 MHz` after eddy-current and stray loading; `fix` if resonance falls outside that pre-assembled span or requires hand-soldered DNP swaps.
- [ ] **External wire-antenna pad strain relief (A, B, C)** — Confirm mechanical strain relief for the attached external wire lead in `antenna_rf`.
  - **Check:** Inspect pad anchoring, clean board-edge exit, and clearance to nearby component courtyards and tuning copper.
  - **Why:** A tugged wire on an unanchored pad can lift copper or crack nearby loop traces.
  - **Criteria:** `pass` if the pad provides mechanical through-hole or weave strain relief with clean edge exit and courtyard clearance; `fix` if it is an unanchored SMD-only pad.
- [ ] **Antenna / analog SPDT switch isolation and voltage swing (A, B, C)** — Verify TX-to-RX isolation, backward LO leakage, and DC blocking across the antenna and clock SPDT switches (`antenna_rf`, `si5351_clock`).
  - **Check:**
    - Check TX-to-RX switch isolation at `27.195 MHz` when unused TX clocks are disabled during receive.
    - Check backward `LO_RX`-to-`ANT` leakage during receive (especially Variant C `rx_direct_conv`, where `LO_RX` sits on-channel).
    - Verify DC blocking and voltage swing so every switch RF/control I/O pin stays within `0 V` to `V_CC` without forward-biasing internal clamp diodes or dumping DC bias into the grounded loop.
  - **Why:** Finite switch isolation, backward `LO_RX` radiation, or clipped switch clamp diodes desense the receiver or corrupt demodulation.
  - **Criteria:** `pass` if TX-to-RX and `LO_RX`-to-`ANT` leakage sit safely below bench receive levels and all switch I/O pins stay within `0 V` to `V_CC` with DC blocked from `ANT`; `fix` if leakage desenses receive or switch swing forward-biases clamp diodes or shorts DC to ground.

## Receive, amplification, and demodulation

- [ ] **MMIC envelope-amplifier bias from 3.3 V (A, B, C; plus unfitted TX stage if kept)** — Check the amplifier and bias/coupling network in `envelope` (and the unfitted transmit amplifier option in `antenna_rf` if kept).
  - **Why:** Default bench operation uses the 3.3 V header supply only (the fallback `+5V` header may be unpowered), and 3.3 V is below the GALI-21+ typical 3.5 V operating voltage at 40 mA (`3.0–4.1 V` min–max; Mini-Circuits' required `R_bias` table starts at `7 V` Vcc), leaving negative headroom for `R_bias` at 3.3 V.
  - **Check:**
    - Operating point (bias current, gain, and linearity across corners on `+3V3` alone without relying on the unpowered fallback `+5V` rail) and extra supply current against the external ESP32-C3 board's 3.3 V regulator budget.
    - Coupling-capacitor reactance (`X_C << 50 Ω`) and RF bias-choke reactance (`X_L >> 50 Ω`) at each variant's operating frequency — `455 kHz` (Variant A), `10.7 MHz` (Variant B), and `27.195 MHz` (Variant C) — to avoid insertion loss, low-frequency roll-off, or AC shorting of `LNA_IN`/`LNA_OUT`/`ENV_RF`.
    - Confirm the unfitted transmit amplifier option (`PA_IN`, `PA_OUT`, `PA_BIAS`) in `antenna_rf` either has a valid `3.3 V` bias path if ever stuffed or is removed rather than leaving unbiasable stubs.
  - **Criteria:** `pass` if `3.3 V`-only bias current, gain, linearity, supply current, and coupling/choke impedance are verified across A, B, and C, and any unfitted TX amplifier stage works on `3.3 V` or is removed; `fix` if the fitted envelope stage relies on `+5V` or leaves unbiasable stubs.
- [ ] **MC3361 mixer input match (Variants A, B) and image rejection (Variant B)** — Check the mixer series resistor, mixer input capacitor, and antenna-path series resistor on Variants A and B; on Variant B only, decide whether 10.7 MHz image rejection or preselection is required.
  - **Why:** A poor match loses signal into the mixer. Variant B's 10.7 MHz IF places the image 21.4 MHz away from 27.195 MHz (near `5.8 MHz` for low-side LO or `48.6 MHz` for high-side LO), so out-of-band energy near the image can fold into the IF if preselection is weak.
  - **Criteria:** `pass` if the match is acceptable for a nearby bench capture; `fix` or add preselection if image energy would swamp the intended signal.
- [ ] **Ceramic IF filter behavior and bypass (Variant A)** — Check 455 kHz ceramic IF filter behavior and ground/bypass handling if the IF-filter bypass resistor is populated.
  - **Why:** Bypassing the 455 kHz filter changes bandwidth and can lift the filter ground or leave an unused filter loading the IF path.
- [ ] **Ceramic discriminator stuffing (Variant A)** — Check bandwidth and amplitude against the receive path (the discriminator reaches the audio path only if the IF discriminator bypass jumper is bridged).
  - **Why:** A discriminator narrower than the received tone spacing, or with too little audio amplitude, cannot recover FSK.
  - **Criteria:** `pass` if the chosen stuffing recovers the intended audio; otherwise record the stuffing decision (keep-DNP, a wider-bandwidth LCSC part, or leaving the footprint unfitted).
- [ ] **BAT54S Schottky dual-diode configuration (A, B, C; direct-conversion on C)** — Confirm the dual-diode topology and DC return path on the envelope detector (`envelope` on A, B, C) and the direct-conversion detector (`rx_direct_conv` on Variant C only).
  - **Check:**
    - Verify a complete **DC return path** across the envelope detector dual Schottky diode (for example, a voltage-doubler topology) when the envelope-amplifier bypass resistor is unpopulated (`ENV_RF` AC-coupled into the detector).
    - Confirm whether any shorted or single-diode wiring on `envelope` or `rx_direct_conv` is intentional single-diode operation versus a dual-diode or doubler option.
  - **Why:** Without a DC return path when the bypass resistor is DNP, an AC-coupled detector diode charges its coupling capacitor and blocks demodulation; shorting the second diode also discards a doubler option without a recorded decision.
