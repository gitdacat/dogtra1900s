# Requirements

Functional, signaling, interface, power, and manufacturing requirements for the Dogtra 1900S capture and control hardware.

## Goal

- Reverse-engineer the 27.195 MHz radio protocol of the Dogtra 1900S starting from receive captures.
- Support later transmission of decoded commands from a computer to control the collar.

## RF and signaling

- Provide a separate 27.195 MHz RF path. The external ESP32-C3 radio is 2.4 GHz only and cannot receive or transmit at 27.195 MHz.
- Support a 10 m transmit range; receive range can be shorter. Kilometre-scale range is not required, so do not over-engineer signal strength beyond what is needed to meet the range with margin.
- Precalculated conservative reference (not a separate user requirement, derived from the stored FCC transmitter filings so the sources do not need to be re-read or recalculated later, taking the safer filing in each direction to avoid a reorder):
  - Basis: Both figures use **Peak** (active-burst carrier) field strength at 3 m rather than Average. `SWN-1900S` measured a modulated burst signal (`59.35 dBµV/m` Peak vs. `40.13 dBµV/m` Average, a `19.22 dB` gap from ~10.9% burst duty), whereas the remote in hand (`SWN-ARCHANDSFREE`) was tested with a continuous carrier (`43.40 dBµV/m` Peak vs. `42.67 dBµV/m` Average). Both directions apply the filing's FCC measurement uncertainty and the 6 dB rule of thumb, rounded to the safer side.
  - Transmit: `17 dBµV/m` Peak at 10 m, matching the stronger transmitter filing (`SWN-1900S`, `59.35 dBµV/m` Peak at 3 m) at the 3/4-mile (`1207 m`) manual range (`-52.09 dB` to `+7.26 dBµV/m`) plus its `3.56 dB` measurement uncertainty and 6 dB margin (`16.82 dBµV/m`, rounded up; `14 dBµV/m` before measurement uncertainty). Note that FCC chamber tests omit human-body counterpoise, so extra headroom remains valuable.
  - Receive: `22 dBµV/m` Peak at 10 m (worst case for the official transmitter within 10 m), from the weaker transmitter filing (`SWN-ARCHANDSFREE`, `43.40 dBµV/m` Peak at 3 m) scaled to 10 m (`-10.46 dB` to `32.94 dBµV/m`) minus its `4.32 dB` measurement uncertainty and 6 dB margin (`22.62 dBµV/m`, rounded down; `26 dBµV/m` at 10 m before measurement uncertainty, or `33 dBµV/m` / `37 dBµV/m` at 3 m).
- Meet the transmit and receive range requirement, including margin, on at least one board variant in the single order; if a chosen part or antenna path cannot meet that range, replace it before ordering.
- Support receive first while keeping later transmit possible on the same board; transmit must stay disabled by default.
- Isolate transmit from receive on any shared antenna path so transmit does not feed directly into the receiver.
- Remain useful if the initial guess about the modulation or keying is wrong:
  - Support decoding both FM / FSK tones and on-off keying (OOK / amplitude envelope) in software.
  - Expose discriminator or detector audio and an envelope / amplitude indication (a calibrated RSSI meter is not required) for capture by the external MCU's ADC.
  - Pass at least roughly 8.27 kHz 20 dB signal bandwidth in narrowband receive (the reference figure from the related `SWN-1900S` filing; the remote in hand has not been measured), while covering wider unknown modulation and tone spacing across variants.
- Support later 27.195 MHz transmit signaling for FSK and on-off keying under external MCU control, including frequency programming from firmware and tone switching fast enough for short symbol periods.

## Host interface

- Interface with an external 3.3 V ESP32-C3 board (ADC inputs, no DAC) through a labeled 2.54 mm header.
- Do not put an onboard ESP32 module or USB-C connector on the capture boards.
- Provide a 3.3 V I2C interface for configuring the RF clock / synthesizer.
- Provide 3.3 V digital control lines for transmit enable (defaulting to receive) and transmit signaling control, plus receiver mute where supported.
- Keep all analog outputs within the external 3.3 V ESP32-C3 ADC input range (never driven above 3.3 V).

## Power

- Keep the design low power and low budget.
- Accept 3.3 V power and shared ground from the external ESP32-C3 board over the header.
- Keep any alternate 3.3 V power source mutually exclusive with the header 3.3 V supply so two 3.3 V sources cannot be connected together.
- Filter RF and analog 3.3 V power from digital 3.3 V noise.

## Manufacturing and variant coverage

- Pin **JLCPCB** as the primary PCB fabrication and pre-assembly vendor, keeping **PCBWay** as a backup vendor.
- Use parts available from JLCPCB/LCSC and orderable pre-assembled (with MPNs kept so PCBWay turnkey remains viable as backup); parts are not ordered separately.
- Keep all pre-assembled components on a single side (top side) of the PCB.
- Finish the capture-board design in a single order with no reorder:
  - Order the minimum order of each variant as separate PCB + assembly orders in one checkout (variants are not paneled together).
  - Use multiple board variants (the number of variants is not fixed) so the single order covers all open questions and uncertainties in modulation, bandwidth, and receive architecture.
  - Ensure at least one board variant covers the worst-case transmit and receive range with margin (at least the 6 dB rule of thumb).
  - Keep minor differences on one board through jumpers or DNP footprints rather than extra board variants.
- Use the 4-layer, 1.6 mm JLCPCB `JLC04161H-7628` stackup (`0.035 mm` outer copper, `0.2104 mm` 7628 prepreg `εr = 4.4`, `0.0152 mm` inner copper, `1.065 mm` core `εr = 4.43`) as the primary baseline: store the full layer thicknesses and dielectric constants in KiCad `.kicad_pcb` board setups and engineering analyses (RF, impedance, parasitic, EMC, and DFM), while exporting the `JLC04161H-7628` copper and dielectric thicknesses only in `fab/*-job.gbrjob` (no `DielectricConstant` or `ImpedanceControlled: true`, keeping `dielectric_constraints no`). Keep the board size and conservative layout rules within JLCPCB (primary) and PCBWay (backup) manufacturing and assembly capability; if switching to PCBWay as backup, update the stackup metadata and MPN turnkey BOM before exporting and ordering.

## Out of scope for the first hardware design

- An I2C display and an I2C digit keypad are out of scope for the first hardware/PCB design.

## Intended use

- The board starts in receive mode to capture and reverse-engineer the protocol, then switches to transmit once the protocol is decoded.
- Debugging may switch back and forth between receive and transmit a few times; once verified, the board stays in transmit mode.
