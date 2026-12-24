# Design notes

Design discussion, technical notes, and open design questions collected for the Dogtra 1900S capture hardware.

Items in the first section were discussed as options and are **not** frozen requirements. Confirmed requirements (including first-design scope exclusions) are in [`docs/requirements.md`](requirements.md), and the current capture-board implementation is recorded in [`hardware/README.md`](../hardware/README.md).

## Design choices discussed (not frozen)

### One-board direction

- One board combining a narrowband FM receiver and a Si5351 clock generator, connected to the external ESP32-C3 board.
- Receiver IC candidates discussed: MC3361 (JLCPCB `C7302`) or UA31136 (LCSC `C127028`).
- Clock-generator candidate discussed: Si5351A (earlier lead `C529366`, later `C504891`).
- One board for both receive and transmit is acceptable.
- Later, the Si5351 can act as the transmitter: shifting between FSK tones, or switching on and off if the keying is on-off.
- One antenna can be shared through a simple switch or resistors so transmit does not feed straight into the receiver.

### Receive path

- Discriminator or detector audio and an envelope/amplitude indication can be brought to the ESP32-C3 ADC so FSK tones or an on-off envelope can be decoded in software.
- A somewhat wider filter than 8.27 kHz can cover uncertainty about tone spacing.
- For a typical 455 kHz IF, the receive local oscillator is about 455 kHz above or below 27.195 MHz.
- A shared Si5351 crystal keeps this board's transmit and receive reference in step. It does not align the board with the Dogtra remote, which has its own crystal.
- Frequency is set in firmware.
- A printed antenna or a discriminator coil may still need physical adjustment on the bench.

### Antenna

- A printed antenna can be used for the ~10 metre range, with a pad for a wire antenna as fallback.
- A quarter-wave at 27.195 MHz is about 2.7 metres, so a printed antenna is a small loop or a loaded meander.

### Power and bench wiring

- USB powers the external ESP32-C3 board, with 3.3 V and shared ground fed to the RF board.
- No external power supply or ground isolation is required for bench use.
- Digital 3.3 V should be filtered from RF 3.3 V.

### Transmit control (Si5351 timing)

- Transmit does not use the ADC or the audio line.
- The ESP32-C3 commands the Si5351 over I2C, and the Si5351 generates the RF.
- I2C frequency changes are fast enough for about 0.75 ms bits only if the PLL stays fixed and only the output divider changes, with a burst write at 400 kHz.
- Measured I2C changes were about 0.25 to 0.4 ms; a 0.60 ms bit leaves little margin.
- If bits are shorter than about 0.4 ms, preset two tones and switch between them with one short write or a GPIO switch.
- These timing notes are about Si5351 control; they do not establish the 1900S bit length.

## Open design questions

- Do the IF, filter, and discriminator choices in the current [`hardware/`](../hardware/) files cover the unpublished 1900S receive architecture?
- Which of the discussed hardware options, if any, will be frozen for a later design?

(Open questions about the real Dogtra remote hardware and protocol are tracked in [`docs/research/official-remote-hardware/README.md`](research/official-remote-hardware/README.md#7-open-questions).)
