# Requirements

Functional, signaling, interface, power, manufacturing, and operational requirements for the Dogtra 1900S capture and control hardware.

## Goal

- Reverse-engineer the 27.195 MHz radio protocol of the Dogtra 1900S starting from receive captures.
- Support later transmission of decoded commands from a computer to control the collar.

## RF and signaling

- Provide a separate 27.195 MHz RF path. The external ESP32-C3 radio is 2.4 GHz only and cannot receive or transmit at 27.195 MHz.
- Support a working range of about 10 metres. Kilometre-scale range is not required.
- Transmit range is 10 m. Receive range can be shorter.
- Precalculated reference, not a separate user requirement: a transmit field of -3 dBµV/m at 10 m, and a receive field of 37 dBµV/m. These figures are derived from the `SWN-ARCHANDSFREE` FCC filing (43.40 dBµV/m at 3 m), the 3/4-mile manual range, and the 6 dB rule of thumb, so the sources do not need to be looked up and the calculation does not need to be redone later.
- The design must meet the transmit and receive range requirement, including the worst-case margin. If a chosen part cannot meet that range, a different part must be chosen.
- Support receive first while keeping later transmit possible on the same board; transmit must stay disabled by default and unused until receive captures are decoded.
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
- Accept 3.3 V power and shared ground from the external ESP32-C3 board over the header; do not feed 5 V into the 3.3 V header pin.
- Keep any alternate 3.3 V power source mutually exclusive with the header 3.3 V supply so two 3.3 V sources cannot be connected together.
- Filter RF and analog 3.3 V power from digital 3.3 V noise.

## Manufacturing and variant coverage

- Use parts available from JLCPCB or PCBWay and orderable pre-assembled; parts are not ordered separately.
- Keep all pre-assembled components on a single side (top side) of the PCB.
- Finish the capture-board design in a single order with no reorder:
  - Order the minimum order of each variant as separate PCB + assembly orders in one checkout (variants are not paneled together).
  - Use multiple board variants (the number of variants is not fixed) so the single order covers all open questions and uncertainties in modulation, bandwidth, and receive architecture.
  - The PCB is ordered only once. At least one board variant must meet the worst-case transmit and receive range, including the 6 dB rule of thumb.
  - Keep minor differences on one board through jumpers or DNP footprints rather than extra board variants.
- Use a 4-layer, 1.6 mm stackup within JLCPCB and PCBWay manufacturing and assembly capability. The current board size is 75 mm × 100 mm (width × height); a larger size within JLCPCB and PCBWay capability may be used if layout requires it.

## Out of scope for the first hardware design

- An I2C display and an I2C digit keypad are out of scope for the first hardware/PCB design.

## Intended use

- Transmit is aimed at reverse engineering. The board switches to transmit once the protocol is cracked.
- Debugging may switch back and forth between receive and transmit a few times. Once everything is sorted out, the board stays in transmit.
- Transmit range is 10 m. Receive range can be shorter.
- Do not over-engineer the signal strength.
