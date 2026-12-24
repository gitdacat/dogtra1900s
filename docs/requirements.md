# User requirements

This document records the user requirements and discussion collected so far for the Dogtra 1900S project.

It is split into:

- **Confirmed facts** — known about the product, the radio, and related public work
- **Requirements** — what the project must do or satisfy
- **Design choices discussed but not frozen** — options that were talked through and are not decided
- **Out of scope for the first design** — items discussed earlier that the first hardware/PCB design does not need
- **Open questions** — still unknown or undecided

The 1900S bit timing, tone spacing, and frame format are not known. Nothing in this document should be read as a decode of the 1900S protocol.

## Confirmed facts

### Product and radio

- The target device is a Dogtra 1900S.
- FCC ID recorded earlier: `SWN-1900S`.
- The remote in hand is labelled FCC ID `SWN-ARCHANDSFREE`.
- The radio uses one channel at 27.195 MHz.
- The SWN-1900S FCC test report lists modulation FSK, emission type F1D, 20 dB bandwidth about 8.27 kHz, and 99% bandwidth about 7.709 kHz.
- The remote in hand carries FCC ID `SWN-ARCHANDSFREE`. That filing lists modulation "FM" and a 20 dB bandwidth of 262 kHz, measured with 100 kHz resolution bandwidth, so 262 kHz is treated as unreliable.
- The modulation and signal bandwidth of the remote in hand have not been measured.
- The 20 dB bandwidth is the width of the transmitted signal. It is not a range figure.
- There is no public schematic. FCC schematics, PCB layout, block diagram, parts list, and operational description were filed as confidential.
- There is no published decode of the 1900S protocol itself.
- The 1900S bit length is unpublished.

### Related public work

The following public work is a hint only. It is not assumed to match the 1900S.

- [biribiribiri/sparky](https://github.com/biribiribiri/sparky) decoded a Dogtra 2300NCP: continuous-phase FSK at 27.15 MHz, about 0.75 ms per bit, a fixed prefix, then repeated command, collar ID, and intensity fields. Symbol tones were described as about 6.29 kHz and 1.76 kHz after demodulation.
- [remoshock/remoshock](https://github.com/remoshock/remoshock) supports Dogtra 200NCP at 0.75 ms per symbol and 600NCP at 0.60 ms per symbol. It notes that Dogtra models use incompatible protocols.
- [makyo/dogtra-py](https://github.com/makyo/dogtra-py) is a placeholder with no protocol code.
- Published Dogtra bit lengths found so far are 0.60 ms and 0.75 ms.

### Hardware already on hand

- The owner already has an ESP32-C3 board.
- The ESP32 radio is 2.4 GHz only and cannot receive or transmit 27 MHz by itself.
- The ESP32-C3 has no DAC.

### Owner offer

- The owner offered photos of the opened remote. Chip markings may be masked.
- On 23 Dec 2026 the owner opened the transmitter and photographed the PCB. The physical remote is labelled FCC ID `SWN-ARCHANDSFREE` (ARC Handsfree). An earlier note used FCC ID `SWN-1900S`. Both are 27.195 MHz.
- The ARC Handsfree test report lists modulation "FM" and a 20 dB bandwidth of 262 kHz. That bandwidth was measured with 100 kHz resolution bandwidth, so 262 kHz is treated as unreliable.
- Teardown markings, with uncertainty kept: crystal X1 marked ZQM07021 and E27.19M, the 27.19 MHz transmitter crystal; second metal can X2 beside the MCU marked 400.B, likely a 4.00 MHz MCU clock; large QFP marked only HF and 0628, unidentified; leaded right-side IC marked Z3HI / 2049 / 595, unconfirmed; small square QFN near the connector marked S6S, G70Z or G6PZ, 21H01, unidentified; large black power package too worn to name; board silk ARC_Tx+HF with a 1608 date code.
- The RF section uses air-core coils and a trimmer around the antenna, consistent with a discrete crystal-controlled transmitter rather than an integrated radio chip.
- None of the unidentified chips changes the receive-first plan.

## Requirements

### Goal

- The project shall reverse engineer the radio protocol of a Dogtra 1900S.
- After the protocol is understood, the project may control the collar from a computer.

### Constraints

- The project shall stay low budget and low power.
- Parts shall be available from JLCPCB or PCBWay and orderable pre-assembled.
- The hardware shall stay useful if the first guess about the keying is wrong.
- The working range of interest is about 10 metres. The kilometre range the product was designed for is not a requirement.

### Protocol knowledge

- The 1900S bit length shall be measured from a capture. It shall not be assumed from other Dogtra models.
- Related public Dogtra work shall be treated as hints only, not as the 1900S protocol.

### Receive and transmit order

- Work shall start receive-only.
- Captures shall be made while pressing one button at a time, at a couple of intensity levels, and on each dog channel.
- Transmit shall happen only after the receive decode is solid, with low power and the collar nearby.
- A stimulation command shall not be put on a dog while testing.

### First step

- The first step is hardware/PCB that is flexible enough for later protocol work.
- The first hardware/PCB design does not need an I2C display or an I2C digit keypad.

### Hardware capability

- The ESP32-C3 shall not be treated as a 27 MHz radio. Reception and transmission at 27.195 MHz need a separate RF path.
- Receive shall come first.
- The hardware shall stay useful if the first guess about the keying is wrong.
- Discriminator or detector audio and an envelope or amplitude indication shall be exposed so FSK tones or an on-off envelope can be decoded in software. The envelope indication is not a calibrated RSSI meter.
- The hardware shall be able to decode either FSK tones or an on-off envelope in software, so a wrong first guess about the keying does not make the board useless.
- The receiver filter bandwidth shall pass at least the roughly 8.27 kHz 20 dB bandwidth listed in the SWN-1900S filing. The remote in hand has not been measured.
- Later transmit shall remain possible on the same board.
- Transmit shall stay unused until captures are decoded.

## Design choices discussed but not frozen

These items were discussed. They are not frozen design decisions, and they are not a request to implement firmware or to draw a schematic or PCB. The later PCB decision section, together with the files under `hardware/`, records the current boards.

### One-board direction

- A proposed direction is one board with the ESP32-C3, a narrowband FM receiver, and a Si5351.
- Receiver candidates named: MC3361 (JLCPCB C7302) or UA31136 (LCSC C127028).
- Clock-generator candidate named: Si5351A (JLCPCB C529366).
- One board for receive and transmit is acceptable.
- Later, the Si5351 can be the transmitter: shifting between FSK tones, or switching on and off if the keying is on-off.
- One antenna can be shared through a simple switch or resistors so transmit does not feed straight into the receiver.

### Receive path

- Discriminator audio and RSSI can be brought to the ESP32 ADC so FSK tones or an on-off envelope can be decoded in software.
- A somewhat wider filter than 8.27 kHz can cover uncertainty about tone spacing.
- For a typical 455 kHz IF, the receive local oscillator is about 455 kHz above or below 27.195 MHz. The exact IF is not chosen.
- A shared Si5351 crystal keeps this board's transmit and receive reference in step. It does not align the board with the Dogtra, which has its own crystal.
- Frequency is set in firmware.
- A printed antenna or a discriminator coil may still need physical adjustment.

### Antenna

- A printed antenna can be considered for the 10 metre range, with a pad for a wire antenna as fallback.
- A quarter-wave at 27.195 MHz is about 2.7 metres, so a printed antenna would be a small loop or a loaded meander.

### Power and bench wiring

- Power discussed: USB on the ESP32-C3 board, with 3.3 V and shared ground to the RF section.
- No external supply or ground isolation is required for bench use.
- Digital 3.3 V should be filtered from RF 3.3 V.
- A header discussed: 3.3 V, GND, SDA, SCL, audio, RSSI.

### Transmit control

- Transmit does not use the ADC or the audio line.
- The ESP32 commands the Si5351 over I2C, and the Si5351 generates the RF.
- I2C frequency changes are fast enough for about 0.75 ms bits only if the PLL stays fixed and only the output divider changes, with a burst write at 400 kHz.
- Measured changes were about 0.25 to 0.4 ms.
- A 0.60 ms bit leaves little spare.
- If bits are shorter than about 0.4 ms, preset two tones and switch between them with one short write or a GPIO switch.
- These timing notes are about Si5351 control. They do not establish the 1900S bit length.

## Out of scope for the first design

- An I2C display and an I2C digit keypad were discussed earlier. They are out of scope for the first hardware/PCB design.

## Open questions

- What are the 1900S bit timing, tone spacing, and frame format?
- What modulation and bandwidth does the remote in hand actually transmit?
- Which parts are the unidentified chips on the opened remote?
- Do the IF, filter, and discriminator choices in the current hardware files cover the unpublished 1900S receive architecture?
- Which of the discussed hardware options, if any, will be frozen for a later design?

## PCB decision, 23 Dec 2026

The first hardware drop is PCB only, not firmware. The design is finished in a single order that contains everything needed. There must never be a reorder. More than one board variant is used so that the one order covers the cases that could fail. The number of variants is not fixed. There can be more or fewer than three.

The hardware files are in [`hardware/`](../hardware/). The current files record:

- Capture boards that connect to the external ESP32-C3 board through a labeled 2.54 mm header. The boards have no onboard ESP32 module and no USB-C connector. The header expects 3.3 V.
- Each board is 75 mm × 100 mm, 4 copper layers, and 1.6 mm thick.
- Variant A: MC3361, 455 kHz IF, 17.5 kHz filter.
- Variant B: MC3361, 10.7 MHz IF, 180 kHz filter.
- Variant C: direct-conversion detector, with no MC3361 and no ceramic IF filter.
- Differences that jumpers, DNP footprints, or loose spare parts can cover stay on the same board.
- UA31136 was not given its own board because LCSC C127028 was out of stock and the package does not match MC3361.

This section records the PCB decision. It does not decode the 1900S protocol.
