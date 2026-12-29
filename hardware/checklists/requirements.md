# Requirements, variant coverage, and board outline

See [`INDEX.md`](INDEX.md) for completion order, scoring rules (`pass`/`fail` vs. `pass`/`fix`/`accept-risk`), shared notes, and skill pointers.

This checklist states the **baseline requirements** that the boards must meet or exceed, not the boards' current simulated SPICE performance data (see [`hardware/README.md`](../README.md) and `validate_rf.py` for current simulated values).

- [ ] **Variant coverage and core requirements (A, B)** — Variant A (`variant-a-455/`, stem `dogtra-rx-a455`, 455 kHz `MC3361B` superhet) and Variant B (`variant-b-iq/`, stem `dogtra-rx-biq`, high-gain quadrature I/Q SDR) together cover the intended receive paths in [`hardware/README.md`](../README.md) and meet [`docs/requirements.md`](../../docs/requirements.md):
  - Separate 27.195 MHz RF path, receive-first operation (TX disabled by default), shared-antenna isolation, and 10 m link-budget requirements from [`docs/requirements.md`](../../docs/requirements.md) (`validate_rf.py budgets` passes): at least one variant meets the `17 dBµV/m` Peak at 10 m transmit reference (within FCC 47 CFR §15.227) and the `22 dBµV/m` Peak at 10 m receive reference with margin (receive range may be shorter on other variants).
  - FM/FSK discriminator audio, complex baseband I/Q, and OOK envelope capture outputs (`ADC_AUDIO`, `ADC_Q`, `ADC_SPARE`, `ADC_ENV`) kept within the external 3.3 V ESP32-C3 ADC range.
  - Narrowband receive coverage of at least roughly `8.27 kHz` 20 dB signal bandwidth (plus a wider-IF bench fallback on Variant A) paired with wider, modulation-agnostic direct-conversion / low-IF quadrature I/Q coverage on Variant B so unknown modulation and tone spacing are still captured.
  - Identical 3.3 V external ESP32-C3 header pinout (`< 100 mA` header current budget across RX and TX on both variants) and single-order pre-assembly with zero loose DNP parts required.
  - **Why:** The single order must still capture the unpublished 1900S signal if the narrowband `MC3361B` superhet assumption or 455 kHz ceramic filter bandwidth guess is wrong.
- [ ] **Board outline, stackup, and antenna edge (A, B)** — Each board outline is 75 mm × 100 mm (width × height), or a larger outline within JLCPCB (primary) and PCBWay (backup) fabrication and assembly capability, using the pinned 4-layer 1.6 mm JLCPCB `JLC04161H-7628` stackup in `.kicad_pcb` and analyses (with layer thicknesses exported to `.gbrjob`), and placing the printed 27.195 MHz loop antenna (`antenna_rf`) on an edge that keeps its keepout, shunt tuning capacitors, trimmer capacitor, and external wire-antenna pad usable.
  - **Why:** Keeps the loop clear of nearby copper while preserving the wire-antenna fallback.
- [ ] **Module floorplanning and compact RF placement (A, B)** — Floorplanning is tidy, RF placement is compact enough that RF traces stay short, and shared modules (`header_power`, `si5351_clock`, `antenna_rf`, `envelope`) keep the same relative placement across Variants A and B.
  - **Why:** Long RF runs pick up digital noise and add stray capacitance that detunes 27.195 MHz nodes.
  - **Criteria:** `pass` if RF blocks sit next to the parts they feed; `fix` if an RF net must detour around unrelated circuitry; `accept-risk` only if a remaining longer run stays over unbroken ground and clear of clocks and I2C.
