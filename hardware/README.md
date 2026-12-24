# Dogtra 1900S capture hardware

PCB and hardware files only. No firmware is included.

Each board is a 27.195 MHz RF section with a labeled 2.54 mm header for the owner's external ESP32-C3 board. There is no ESP32 module and no USB-C connector on these PCBs. The exact model of the owner's ESP32-C3 board is unknown, so the interface is a generic pin header rather than a footprint for one development board.

The ESP32-C3 radio is 2.4 GHz only. It does not receive or transmit 27.195 MHz.

## Board size and stackup

Each board is 75 mm × 100 mm, which is half the area of the original 150 mm × 100 mm outline. The printed 27 MHz loop stays 28 mm × 18 mm.

The boards are 4 copper layers and 1.6 mm thick, matching the JLCPCB `JLC04161H-7628` stackup and the regular PCBWay 4-layer 1.6 mm stackup:

| Layer | Name | Copper | Role |
| --- | --- | --- | --- |
| L1 | F.Cu | 1 oz | Top signal |
| L2 | In1.Cu | 0.5 oz or 1 oz | Ground plane, named GND |
| L3 | In2.Cu | 0.5 oz or 1 oz | Ground plane, named GND2 |
| L4 | B.Cu | 1 oz | Bottom signal |

Ground is poured on all four copper layers. The keepout under the printed loop and the printed tuning traces is on F.Cu, In1.Cu, In2.Cu, and B.Cu, so the inner planes do not sit under the antenna.

## Variants

The capture-board design is finished in a single order. There must never be a reorder. More than one board variant is included so that the one order covers the cases that could fail. The number of variants is not fixed. There can be more or fewer than three. Differences that a jumper, a DNP footprint, or a loose spare part can cover stay on one board.

The current hardware files contain these variants:

| Variant | Folder | Receive path | Why it exists |
| --- | --- | --- | --- |
| A | `variant-a-455/` | MC3361 superhet, 455 kHz IF, 17.5 kHz ceramic filter | Narrow IF. The SWN-1900S filing lists a 20 dB bandwidth of about 8.27 kHz, so 17.5 kHz passes that listed signal with some margin. The remote in hand has not been measured. |
| B | `variant-b-10m7/` | MC3361 superhet, 10.7 MHz IF, 180 kHz ceramic filter | Wide IF. Covers unknown tone spacing if 17.5 kHz is too narrow. Image rejection is weaker; that is acceptable for a nearby bench capture. |
| C | `variant-c-dc/` | Direct conversion: diode product detector plus envelope detector | Does not depend on MC3361, a ceramic IF filter, or a discriminator. Useful if the superhet guess is wrong, or if the keying is on-off. |

UA31136 / LCSC C127028 was out of stock and is TSSOP-16, not a drop-in for the SOIC-16 MC3361. It is not a fourth board.

## Power

J1 pin 1 expects **3.3 V** from the external ESP32-C3 board, with ground on pins 2 and 12. Do not feed 5 V into J1.

The default supply is J1 3.3 V through solder jumper JP1, bridged from pad 1 to pad 2. J3 is a separate 5 V input. ME6211 U3 makes a local 3.3 V rail from that 5 V. To use the fallback, move the JP1 bridge from pads 1-2 to pads 2-3. Do not bridge all three pads, and do not feed 5 V into J1. The two 3.3 V sources must not be connected together.

Header or LDO 3.3 V enters `+3V3`. Ferrite `FB1` feeds the RF rail `+3V3_RF`. Ferrite `FB2` feeds the analog rail `+3V3_A`.

The external board must be able to supply the radio section. Keep the two grounds common.

## Header pinout

The pinout is the same on variants A, B, and C. Pin 1 is the square pad, marked on the silkscreen.

| Pin | Label | Net | Use |
| --- | --- | --- | --- |
| 1 | 3V3 | `+3V3` | 3.3 V input from the external ESP32-C3 board |
| 2 | GND | `GND` | Ground |
| 3 | SDA | `I2C_SDA` | I2C data to the Si5351, 4.7 kOhm pull-up on this board |
| 4 | SCL | `I2C_SCL` | I2C clock to the Si5351, 4.7 kOhm pull-up on this board |
| 5 | AUDIO | `ADC_AUDIO` | Buffered discriminator or detector output |
| 6 | ENV | `ADC_ENV` | Envelope / amplitude detector, divided into the ADC range |
| 7 | FSK | `FSK_SEL` | Selects transmit tone 0 or tone 1, pulled up |
| 8 | TXEN | `TX_EN` | Enables the transmit path, pulled down so the default is receive |
| 9 | MUTE | `RX_MUTE` | MC3361 mute on A and B. On C the pin is pulled to ground and is not a radio control |
| 10 | SPARE | `ADC_SPARE` | Raw discriminator or detector audio before the buffer |
| 11 | Q | `ADC_Q` | Spare ADC, biased at 1.10 V |
| 12 | GND | `GND` | Ground |

Wire these signals to 3.3 V GPIOs on the external board. AUDIO, ENV, SPARE, and Q are analog outputs for a 3.3 V ESP32-C3 ADC. The ADC effective range used here is 0 to 2.5 V, and none of these pins is driven above 3.3 V.

## Analog levels at the header

MC3361B pin 13 is Scan Control, not RSSI. The datasheet gives scan low as 0 to 0.4 V and scan high as at least 3.0 V, typically 3.5 V at VCC 4.0 V. At 3.3 V the same pin rises to about 0.5 V below the supply. That output is left unconnected. A divider would have made the voltage safer, but it still would not have been signal strength.

| Pin | A and B | C |
| --- | --- | --- |
| AUDIO | Filtered discriminator audio, AC-coupled and biased at 1.10 V. Typical filtered audio is 800 mVpp, so the header sits near 0.70 to 1.50 V. | Product-detector audio, AC-coupled, attenuated, and biased at 1.10 V. The series resistor keeps a large detector swing inside 0 to 2.5 V. |
| ENV | Default tap is LIM_IN, after the mixer and IF filter. A GALI-21 amplifier feeds the BAT54S detector, then an op-amp and a 10 kOhm / 20 kOhm divider. R33 is the RX_IN fallback and is open by default. R35 bypasses the amplifier and is open by default. The divider keeps the header at or below 2.20 V. | Same amplifier, detector, and divider, tapping RX_IN. |
| SPARE | Raw pin-9 audio, AC-coupled and biased at 1.10 V. Typical pin-9 audio is 1.4 Vpp, so the header sits near 0.40 to 1.80 V. | Detector audio, AC-coupled, attenuated, and biased at 1.10 V. |
| Q | Unused, biased at 1.10 V by 20 kOhm / 10 kOhm. | Unused, biased at 1.10 V. |

The envelope pin is an amplitude indication. It is not a calibrated RSSI meter.

## What is common

- Si5351A clock generator. CLK0 is the receive local oscillator. CLK1 and CLK2 are the two later transmit tones.
- `FSK_SEL` switches CLK1/CLK2 through a 74LVC1G3157, so a short bit does not have to wait for an I2C frequency write.
- `TX_EN` enables the transmit path. Default is receive. Transmit stays unused until captures are decoded.
- Shared antenna through a 74LVC1G3157 so transmit does not feed straight into the receiver.
- Printed 27 MHz loop, kept at the same size after the board outline was reduced. Ground is kept out under the loop and under the printed tuning traces on all four copper layers.
- Trimmer CV1, 7 to 50 pF, in parallel with the loading capacitors. C36 100 pF and C37 220 pF are unfitted pads for a larger load.
- Printed tuning traces JP2, JP3, and JP4, open by default. Bridge one jumper to add that section.
- Hand-solder pad J2 for a wire antenna.
- Discriminator or detector audio, a raw audio spare, and an envelope detector, all conditioned for the ESP32-C3 ADC range.
- Test pads: 3V3, GND, SDA, SCL, AUDIO, ENV, TXEN, FSK, MUTE.
- A power LED on the 3.3 V rail.

## Default stuffing and DNP parts

Populated by default:

- Variant A: FL1 = HCCF2-455.000-LTCAUL, 17.5 kHz, C55862935. The footprint lands input and output on the top corners and ground on the bottom center. L2 = 680 µH quadrature inductor.
- Variant B: FL1 = HCCF3-10.700-LTCVS3L, 180 kHz, C19191232. L2 = 4.7 µH quadrature inductor.
- Variant A and B: BAT54S envelope detector D3 on the amplified `LIM_IN` path. R33 is the `RX_IN` fallback and is open by default.
- Variant C: no MC3361 and no ceramic IF filter. D2 and D3 are BAT54S, with pin 1 as the anode and pin 3 as the cathode.

Unpopulated by default:

- R15: 0 Ω IF-filter bypass, if the fitted filter is too narrow.
- C19: alternate antenna loading capacitor.
- L1: optional antenna shunt inductor.
- Variant A FL3: ceramic discriminator, unfitted. Pad 3 is the audio output and reaches the audio path only if JP5 is bridged. FL2 was removed because the listed 30 kHz part does not match that footprint.
- Variant A C26: alternate quadrature capacitor.
- Variant B FL2: 280 kHz 10.7 MHz filter footprint.
- U9 GALI-21 transmit amplifier and its bias parts. R31 is the fitted 0 ohm bypass. Remove R31 before using U9.

## How to order

See [ORDER.md](ORDER.md). Upload each variant design as a separate JLCPCB PCB + assembly order in one checkout so they ship together. Do not panel them: the variant layouts differ, and a panel would force one outline.

Assembly quantity is not decided in these notes. Confirm every LCSC number and stock line on the day of the order. Stock checked for this design is recorded in ORDER.md and can change.

Hand work after delivery:

- Solder the 1x12 pin header J1 if the assembly order does not place through-hole parts.
- Jumper wires from J1 to the owner's ESP32-C3 board. Match 3.3 V, ground, and the signal names on the silkscreen.
- Short wire on the WIRE pad if the printed loop is weak.
- Optional DNP parts listed above.
- Loose spare filters, crystals, and the out-of-stock alternates listed in ORDER.md.

## ERC and DRC

KiCad 9.0.9.

| Variant | ERC | DRC |
| --- | --- | --- |
| A | 0 errors, 0 warnings | 0 violations, 0 unconnected items |
| B | 0 errors, 0 warnings | 0 violations, 1 unconnected item |
| C | 0 errors, 0 warnings | 0 violations, 2 unconnected items |

Variant A has every ground pad connected. Variant B still has U2 pin 8 open. Variant C still has U2 pin 8 and U8 pin 2 open. Those pads sit between neighboring pins, and a via beside them hits a nearby track or the back-layer copper.

The earlier silkscreen-over-mask warnings came from footprint outline rectangles on the antenna, filters, and quadrature inductor. Those outlines are now on the fabrication layer, so the warnings are gone.

Reports: `variant-*/erc.rpt` and `variant-*/drc.rpt`.

## Renders

Top and bottom renders are in [`renders/`](renders/).
