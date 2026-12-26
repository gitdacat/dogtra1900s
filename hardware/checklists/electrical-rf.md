# Electrical, RF, and circuit checks

See [`INDEX.md`](INDEX.md) for completion order, scoring rules (`pass`/`fail` vs. `pass`/`fix`/`accept-risk`), shared notes, and skill pointers. Use stored datasheets in [`docs/reference/part-specs/`](../../docs/reference/part-specs/INDEX.md); the datasheets and SPICE skills in [`INDEX.md`](INDEX.md) cover extraction and simulation procedure.

## Power and host interface

- [ ] **External ESP32-C3 interface (A, B, C)** — Confirm the boards keep the external 3.3 V ESP32-C3 header in `header_power` with no onboard MCU or USB-C ([`docs/requirements.md`](../../docs/requirements.md)), checking [`hardware/README.md`](../README.md) for the interface the boards implement.
  - **Record:** Exact board model and revision, exposed 3.3 V GPIO/ADC pinout, physical header layout, and 3.3 V regulator current margin.
  - **Why:** A mismatched pinout, header gender, or regulator budget makes the capture board unusable even if the RF path works.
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
  - **Check:** Match total effective load capacitance (`C_internal + C_ext/2 + C_stray`) to the crystal's specified `C_L`. For the fitted `10 pF` crystal, confirm the external crystal load capacitor pads remain DNP so firmware selects the Si5351 internal `10 pF` load (register 183) within the datasheet `<= 2 pF` external stray limit.
  - **Why:** Ensures reliable 25 MHz oscillator startup margin and keeps the 27.195 MHz LO/TX clocks within the frequency-accuracy and pulling-error budget.
- [ ] **Si5351 square-wave harmonics and TX drive budget (A, B, C)** — Confirm harmonics on the TX and LO paths (`LO_RX`, `TX_TONE0`, `TX_TONE1`, `TX_SW`, `TX_LPF1`, `TX_RF`) are filtered or attenuated enough for the receive and transmit circuits and that TX drive stays within Si5351 output current ratings.
  - **Check:** Verify the `100 Ω` TX series damping resistor in `si5351_clock` holds tuned Si5351 clock RMS current below `8 mA` (with detuned bursts `~9.4 mA` remaining thermally safe for the `50 Ω` output stage), verify the 5th-order ~35 MHz TX low-pass harmonic filter (with orthogonal inductors) in `antenna_rf` attenuates 3rd and 5th square-wave harmonics (`81.6 MHz`, `136 MHz`) before the T/R switch and loop, and verify `LO_RX` harmonics neither desense the superhet mixer nor leak backward onto `RX_IN` / `ANT` on Variant C.
  - **Why:** Unfiltered square-wave harmonics can radiate from the antenna, spur the mixer, or overload the envelope tap, while low series damping over-drives the Si5351 output stage into a capacitive filter input.
  - **Criteria:** `pass` if TX harmonics at the loop are strongly attenuated (`>= 40 dB` filter stopband at 3rd harmonic), clock current stays within datasheet limits, and LO harmonic energy is acceptable for nearby capture; `fix` if a harmonic falls in-band, over-drives the clock IC, or radiates excess power.
- [ ] **Printed 27.195 MHz loop load (A, B, C)** — Check the printed loop, fitted shunt tuning capacitor, trimmer capacitor, and pre-assembled solder-jumper-selectable fixed tuning capacitors in `antenna_rf`.
  - **Check:**
    - Confirm a complete inductive 1-turn return path from `ANT` to `GND` (not an open or single-node ring) with rounded corners on the printed loop and rounded or mitered bends along `ANT` (retaining `>= 98.5%` enclosed area while avoiding sharp 90° L-bends).
    - Quantify 4-layer ground-pour eddy-current inductance reduction and keepout proximity loading alongside nearby wire and ground stray capacitance.
    - Verify pre-assembled solder-jumper-selectable fixed capacitor coverage (`TUNE_A`, `TUNE_B`, `TUNE_C`, `TUNE_D`, `TUNE_E`) plus the trimmer capacitor span `27.195 MHz` resonance without requiring loose DNP parts to be hand-soldered later.
  - **Why:** A small printed loop with eddy-current inductance reduction must tune onto `27.195 MHz` using only built-in pre-assembled tuning options and the trimmer, with smooth corner geometry to minimize corner loss and current crowding.
  - **Criteria:** `pass` if the rounded 1-turn `ANT`-to-`GND` loop plus pre-assembled jumper-selectable capacitors and trimmer span `27.195 MHz` with positive step overlap after eddy-current and stray loading; `fix` if resonance falls outside that pre-assembled span or requires hand-soldered DNP swaps.
- [ ] **External wire-antenna pad strain relief (A, B, C)** — Confirm the external wire-antenna pad in `antenna_rf` uses a plated through-hole solder barrel paired with an adjacent unplated (`NPTH`) strain-relief anchor hole, keeping `F.Paste` excluded and meeting hole-to-hole and board-edge clearances.
  - **Why:** Threading the insulated wire through the unplated anchor hole before soldering into the through-hole pad prevents a tugged bench wire from lifting copper or cracking the solder joint.
- [ ] **Antenna / analog SPDT switch DC blocking, transients, and isolation (A, B, C)** — Verify T/R switch operating voltages, post-switch DC blocking, switching transients, and off-isolation at 27.195 MHz when unused clocks are disabled during receive.
  - **Check:**
    - Confirm the post-switch `1 nF` C0G DC-blocking capacitor between `ANT_SW` and `ANT` eliminates DC current into the grounded 1-turn loop, keeps the T/R switch port centered inside `[0, 3.3 V]` during TX (no ESD-clamp forward biasing), and stays below receiver input abs-max during sequenced `TX_EN` transitions (firmware disables TX clocks low `>= 2 µs` before deasserting `TX_EN`).
    - Confirm Variant C's unilateral RF buffer in `rx_direct_conv` isolates `LO_RX` from leaking backward onto `RX_IN` (the `ENV_SRC` tap) and `ANT`.
  - **Why:** A DC short into the grounded loop or ESD-clamp clipping distorts TX and stresses the switch, a large X7R blocking capacitor can discharge a transient into the receiver input on TX-to-RX switchover, and backward LO leakage radiates from the antenna and desenses Variant C's envelope detector.
  - **Criteria:** `pass` if loop DC current is zero, T/R switch swing stays within `[0, 3.3 V]`, sequenced `TX_EN` switchover stays below receiver abs-max, and residual TX/LO leakage is well below receive levels at bench range; `fix` if DC shorts, clamps, spikes, or swamps the receiver.

## Receive, amplification, and demodulation

- [ ] **Envelope-amplifier bias, input loading, and stability from 3.3 V (A, B, C)** — Check the 3.3 V two-stage NPN front-end (emitter-follower buffer, interstage damping resistor, common-emitter gain stage, `ENV_SRC` DC bleed resistor, and local `+3V3_RF` decoupling) in `envelope`, and confirm no unbiasable 3.3 V MMIC stage remains in `envelope` or `antenna_rf`.
  - **Why:** The capture boards run from 3.3 V by default (`+3V3_RF`) with the separate 5 V header unpowered; a high-headroom 40 mA MMIC cannot hold bias from 3.3 V, and an unbuffered common-emitter stage loads the ceramic IF filters and Variant C's 27.195 MHz tank with heavy Miller capacitance.
  - **Check:**
    - Operating point and corner stability on `+3V3_RF` (high input impedance `|Z_in| >= 1 kΩ` across `455 kHz–27.195 MHz`, unconditional stability `Re(Z_in) > 0`, modest total supply current `~5 mA`, and `100 kΩ` DC bleed referencing `ENV_SRC` to `GND`).
    - Stage coupling-capacitor reactance (`100 nF`, `X_C << Z_in` down to `455 kHz`) and variant tap values (`10 nF` from `LIM_IN` on Variants A and B; `1 nF` C0G from `RX_IN` on Variant C).
  - **Criteria:** `pass` if the 3.3 V two-stage NPN front-end meets bias headroom, supply-current budget, unconditional stability, usable sensitivity, and light front-end loading on all three variants without requiring `+5V`; `fix` if any variant oscillates, loses sensitivity, or loads its tap.
- [ ] **MC3361 mixer input match (Variants A, B) and image rejection (Variant B)** — Check the mixer series resistor, mixer input capacitor, and antenna-path series resistor on Variants A and B; on Variant B only, decide whether 10.7 MHz image rejection or preselection is required.
  - **Why:** A poor match loses signal into the mixer. Variant B's 10.7 MHz IF places the image 21.4 MHz away from 27.195 MHz (near `5.8 MHz` for low-side LO or `48.6 MHz` for high-side LO), so out-of-band energy near the image can fold into the IF if preselection is weak.
  - **Criteria:** `pass` if the match is acceptable for a nearby bench capture; `fix` or add preselection if image energy would swamp the intended signal.
- [ ] **Ceramic IF filter behavior and bypass (Variant A)** — Check 455 kHz ceramic IF filter behavior and ground/bypass handling if the IF-filter bypass resistor is populated.
  - **Why:** Bypassing the 455 kHz filter changes bandwidth and can lift the filter ground or leave an unused filter loading the IF path.
- [ ] **Ceramic discriminator stuffing (Variant A)** — Check bandwidth and amplitude against the receive path (the discriminator reaches the audio path only if the IF discriminator bypass jumper is bridged).
  - **Why:** A discriminator narrower than the received tone spacing, or with too little audio amplitude, cannot recover FSK.
  - **Criteria:** `pass` if the chosen stuffing recovers the intended audio; otherwise record the stuffing decision (keep-DNP, a wider-bandwidth LCSC part, or leaving the footprint unfitted).
- [ ] **BAT54S Schottky dual-diode configuration (A, B, C; direct-conversion on C)** — Confirm the `envelope` detector uses both series diodes as a Greinacher voltage doubler (anode to `GND`, midpoint to `ENV_RF`, cathode to `ENV_RAW`), and confirm Variant C's direct-conversion product detector in `rx_direct_conv` intentionally uses single-diode wiring under `LO_RX` DC bias.
  - **Why:** Behind the output coupling capacitor in `envelope`, wiring the first diode from `GND` to `ENV_RF` provides the required DC clamping return and doubles low-signal amplitude; in `rx_direct_conv`, `LO_RX` carries DC bias so tying the anode to ground would short the LO bias path.
