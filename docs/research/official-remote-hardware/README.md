# Official Dogtra 1900S Handsfree remote hardware

This document collects what is currently known about the real Dogtra 1900S Handsfree remote (transmitter) hardware. It is based on teardown photos of one opened remote, the public FCC filings for FCC IDs SWN-ARCHANDSFREE and SWN-1900S, and public related projects.

Nothing here decodes the 1900S radio protocol. The bit timing, tone spacing, and frame format of the 1900S are still unknown. Chip markings are recorded as they appear in the photos. A marking is not a part number unless it is stated to be one, and every chip whose part could not be established is marked **unidentified**.

Photos named below are listed in [photo-index.md](photo-index.md). FCC documents are in [`docs/reference/fcc/`](../../reference/fcc/) in this repository.

## 1. The remote in hand

Source: back-label photo `photos/label-back-fcc-id.jpg`.

- Label text: "dogtra 1900S HANDSFREE".
- FCC ID on the label: **SWN-ARCHANDSFREE**.
- Serial number: **113208**.
- "Made in Korea".
- A second label lists US patent numbers 6,135,060, 6,131,535, 6,222,506 and 6,474,269, and "Dogtra 310-534-0101".
- The antenna is a short screw-on helical antenna at the top of the case.
- The remote was opened and the board photographed on 23 December 2026.

The remote is sold as a 1900S Handsfree, but its FCC ID is SWN-ARCHANDSFREE (ARC Handsfree), not SWN-1900S. Both filings are covered in section 4.

## 2. Board

Sources: teardown photos `photos/board-silk-arc-tx-hf.jpg`, `photos/board-hf-0628-and-nearby-chips.jpg`, `photos/board-chip-side-overview.jpg`, `photos/rf-coils-and-trimmer.jpg`.

- Board silk: **ARC_Tx+HF_Rev0.2**. The middle of the text is partly hidden by wires in the photos, but the visible parts match this reading.
- A second silk marking, **1608**, sits under the board name. It is probably a date code, but that is not confirmed.
- Another silk marking near the RF coils and test points reads **J21020J**. Its meaning is unknown.
- Other readable silk includes reference designators, test points TP1 to TP4, BATT, and a connector outline marked JACK.
- The RF section at the antenna end has several air-core coils (one large coil, a smaller coil, and a coil with a hollow core that looks like a trimmer), discrete transistors and passive parts. No integrated radio chip is visible. This is consistent with a discrete, crystal-controlled transmitter, but the circuit itself is not documented.
- The board carries a rechargeable battery pack (green wrap, in the FCC internal photos). Both FCC test reports list the power source as DC 7.4 V.

## 3. Components and markings

| Item | Marking as read | Package / location | Identification | Photo |
|---|---|---|---|---|
| Large IC | `HF` / `0628` | Large square QFP, centre of the chip side | **Unidentified.** Probably the main controller, but that is inferred from size and position only. | `chip-hf-0628-closeup.jpg`, `chip-hf-0628-marking.jpg`, `board-hf-0628-and-nearby-chips.jpg` |
| Small square IC | `S6S` / `G70Z` / `21H01` | Small square leaded package near the white connector | **Unidentified.** The middle line could also be read as `G6PZ`. | `chip-s6s-and-power-package.jpg` |
| Leaded IC | `Z3HI` / `2049` / `595` | Small leaded package near the edge of the board | **Unidentified.** The marking is faint. | `chip-z3hi-closeup.jpg` |
| Power package | Not readable | Larger package next to the S6S chip, near the connector | **Unidentified.** The marking is too worn to read. | `chip-s6s-and-power-package.jpg` |
| Crystal X1 | `ZQM07021` / `E27.19M` | Metal can near the RF section, silk X1 | 27.19 MHz crystal, matching the 27.195 MHz transmit frequency. The first line has also been read as `Z0W07021`; `ZQM07021` is the better reading. | `crystal-x1-27-19mhz.jpg` |
| Crystal or resonator X2 | `400.B` | Narrow metal can beside the HF 0628 chip, silk X2 | Probably a 4.00 MHz clock for the controller. This is **inferred** from the marking and position, not measured. | `crystal-x2-400b.jpg` |

No datasheet has been matched to any of the unidentified chips yet.

## 4. FCC filings

Both filings are public and already in the repository under [`docs/reference/fcc/`](../../reference/fcc/). In both cases the schematics, block diagram, parts list, PCB layout and operational description were filed as confidential, so no circuit information is public.

### SWN-ARCHANDSFREE (ARC Handsfree)

This is the FCC ID on the remote in hand.

- Model: ARC Handsfree. Usage: dog training device using 27.195 MHz.
- Operated frequency **27.195 MHz**, **1** channel.
- Modulation type listed as **FM**.
- 20 dB bandwidth: **262 kHz**. The report sets the resolution bandwidth to 100 kHz for this measurement, so 262 kHz is not a reliable figure for the signal width.
- Antenna: screwed helical antenna, 0.5 dBi.
- Power source: DC 7.4 V. Maximum fundamental field strength 43.40 dBµV/m.
- Confidential exhibits: block diagram, circuit description, operational description, part list, PCB layout/schematics.
- The internal photos show a board with the same general layout as the remote in hand: large QFP in the same place, air-core coils, and two metal cans. The board silk in the filing reads `ARC_Tx+HF_Rev0.2` with **170327** under it, while the remote in hand has **1608** under the same board name. The filing board is therefore a different production batch or build, but the same board revision name.

### SWN-1900S (1900S)

This is a related but different filing.

- Model: 1900S. Family model: 1902S (declared electrically identical).
- Operated frequency **27.195 MHz**, **1** channel.
- Modulation type **FSK**, emission type **F1D**.
- 20 dB bandwidth **8.270 kHz**, 99% bandwidth **7.709 kHz**.
- Antenna: special screw type monopole, 0 dBi.
- Power source: DC 7.4 V rechargeable Li-ion battery. Maximum fundamental field strength 59.35 dBµV/m.
- Confidential exhibits: part list, PCB layout, schematics, operational description, block diagram, antenna specification.
- The internal photos show a **different board**: silk `ARC,1900S_Tx_Rev2.` with `150624`, and a large QFP marked **1900 / V3**. This board does not match the remote in hand.

### What the two filings mean together

- Both products transmit on one channel at 27.195 MHz.
- The 20 dB bandwidth is the spectral width of the transmitted signal (not a range figure).
- The modulation is described differently: "FM" for the ARC Handsfree and "FSK (F1D)" for the 1900S. The 1900S bandwidth figures (about 8 kHz) are consistent with narrow FSK. The ARC Handsfree bandwidth figure is unreliable because of the measurement setting, so it does not show whether the ARC Handsfree modulation differs.
- The remote in hand is labelled 1900S Handsfree but carries the ARC Handsfree FCC ID and the ARC board. Its modulation and signal bandwidth have not been measured.

## 5. Owner's manual information

From the FCC-filed user manuals:

- ARC Handsfree manual: levels 0 to 127, 3/4 mile range, Nick / Constant / pager modes, LCD screen, 2-hour rapid-charge batteries. A separate Handsfree controller works with the handheld transmitter within about 5 meters. The manual says the digital microprocessor offers thousands of unique codes.
- 1900S manual: 3/4 mile range, LCD screen, pager and stimulation buttons for two collars.

These describe functions only. They do not describe the radio protocol.

## 6. Related projects (hints only)

These projects cover other Dogtra models. None of them decodes the 1900S or the ARC Handsfree, and none of their timings should be assumed to apply.

- [biribiribiri/sparky](https://github.com/biribiribiri/sparky): decodes a Dogtra 2300NCP. It describes binary continuous-phase FSK at 27.15 MHz, symbols of 0.75 ms, demodulated tones of about 6.29 kHz and 1.76 kHz, and a frame of a fixed prefix followed by repeated command, collar ID and intensity fields.
- [remoshock/remoshock](https://github.com/remoshock/remoshock): supports Dogtra 200NCP and 600NCP. Its transmitter settings use 1500 samples per symbol at 2 MS/s (0.75 ms) for one and 1200 samples per symbol at 2 MS/s (0.60 ms) for the other, with different carriers and tone offsets. It notes that Dogtra models use incompatible protocols.
- [makyo/dogtra-py](https://github.com/makyo/dogtra-py): a placeholder repository with no protocol code.

Published Dogtra bit lengths found so far are 0.60 ms and 0.75 ms.

## 7. Open questions

- Which parts are the HF 0628, S6S, and Z3HI chips, and the worn power package?
- Is X2 a 4.00 MHz clock?
- What modulation and bandwidth does the remote in hand actually transmit?
- What are the 1900S / ARC Handsfree bit timing, tone spacing and frame format?
- What do the silk markings 1608 and J21020J mean?
