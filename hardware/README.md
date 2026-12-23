# Dogtra 1900S capture hardware

PCB and hardware files only. No firmware is included.

Each board is a 27.195 MHz RF section with a labeled 2.54 mm header for the owner's external ESP32-C3 board. There is no ESP32 module and no USB-C connector on these PCBs. The exact model of the owner's ESP32-C3 board is unknown, so the interface is a generic pin header rather than a footprint for one development board.

The ESP32-C3 radio is 2.4 GHz only. It does not receive or transmit 27.195 MHz.

## Variants

Three boards are in this order because the receive architecture is still uncertain. Differences that a jumper, a DNP footprint, or a loose spare part can cover were kept on one board.

| Variant | Folder | Receive path | Why it exists |
| --- | --- | --- | --- |
| A | `variant-a-455/` | MC3361 superhet, 455 kHz IF, 17.5 kHz ceramic filter | Narrow IF. The 1900S 20 dB bandwidth is about 8.27 kHz, so 17.5 kHz passes that signal with some margin. |
| B | `variant-b-10m7/` | MC3361 superhet, 10.7 MHz IF, 180 kHz ceramic filter | Wide IF. Covers unknown tone spacing if 17.5 kHz is too narrow. Image rejection is weaker; that is acceptable for a nearby bench capture. |
| C | `variant-c-dc/` | Direct conversion: diode product detector plus envelope detector | Does not depend on MC3361, a ceramic IF filter, or a discriminator. Useful if the superhet guess is wrong, or if the keying is on-off. |

UA31136 / LCSC C127028 was out of stock and is TSSOP-16, not a drop-in for the SOIC-16 MC3361. It is not a fourth board.

## Power

J1 pin 1 expects **3.3 V** from the external ESP32-C3 board, with ground on pins 2 and 12. Do not feed 5 V into the header.

The ME6211 3.3 V regulator is removed. USB-C was the only 5 V source, and a 3.3 V LDO cannot regulate a 3.3 V input. Header 3.3 V enters `+3V3`, then a 600 ohm ferrite bead `FB1` and local decoupling feed the RF rail `+3V3_RF` used by the Si5351, the antenna switch, and the receiver.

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
| 6 | RSSI | `ADC_RSSI` | RSSI on A and B, envelope on C |
| 7 | FSK | `FSK_SEL` | Selects transmit tone 0 or tone 1, pulled up |
| 8 | TXEN | `TX_EN` | Enables the transmit path, pulled down so the default is receive |
| 9 | MUTE | `RX_MUTE` | MC3361 mute on A and B. On C the pin is pulled to ground and is not a radio control |
| 10 | SPARE | `ADC_SPARE` | Raw discriminator or detector audio before the buffer |
| 11 | Q | `ADC_Q` | Spare ADC, biased to mid-rail |
| 12 | GND | `GND` | Ground |

Wire these signals to 3.3 V GPIOs on the external board. The audio, RSSI, spare, and Q pins are biased for an ADC input.

## What is common

- Si5351A clock generator. CLK0 is the receive local oscillator. CLK1 and CLK2 are the two later transmit tones.
- `FSK_SEL` switches CLK1/CLK2 through a 74LVC1G3157, so a short bit does not have to wait for an I2C frequency write.
- `TX_EN` enables the transmit path. Default is receive. Transmit stays unused until captures are decoded.
- Shared antenna through a 74LVC1G3157 so transmit does not feed straight into the receiver.
- Printed 27 MHz loop, loading-capacitor pads, and a hand-solder pad for a short wire fallback.
- Discriminator or detector audio and RSSI or envelope, AC-coupled and biased into the ADC range.
- Test pads: 3V3, GND, SDA, SCL, AUDIO, RSSI, TXEN, FSK, MUTE.
- A power LED on the 3.3 V rail.

## Default stuffing and DNP parts

Populated by default:

- Variant A: FL1 = HCCF2-455.000-LTCAUL, 17.5 kHz, C55862935. L2 = 680 µH quadrature inductor.
- Variant B: FL1 = HCCF3-10.700-LTCVS3L, 180 kHz, C19191232. L2 = 4.7 µH quadrature inductor.
- Variant C: no MC3361 and no ceramic IF filter.

Unpopulated by default:

- R15: 0 Ω IF-filter bypass, if the fitted filter is too narrow.
- C19: alternate antenna loading capacitor.
- L1: optional antenna shunt inductor.
- Variant A FL2 and FL3: alternate filter and ceramic discriminator footprints. The 30 kHz LTC455BW is a different package and is ordered as a loose hand-fit part, not as a drop-in for FL2.
- Variant A C26: alternate quadrature capacitor.
- Variant B FL2: 280 kHz 10.7 MHz filter footprint.

## How to order

See [ORDER.md](ORDER.md). Upload the three designs as separate JLCPCB PCB + assembly orders in one checkout so they ship together. Do not panel them: the three layouts differ, and a panel would force one outline.

Order 5 pieces of each variant, which is JLCPCB's usual assembly minimum. Confirm every LCSC number and stock line on the day of the order. Stock checked for this design is recorded in ORDER.md and can change.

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
| A | 0 errors, 0 warnings | 0 errors, 0 unconnected items; 4 silkscreen-over-mask warnings |
| B | 0 errors, 0 warnings | 0 errors, 0 unconnected items; 1 silkscreen-over-mask warning |
| C | 0 errors, 0 warnings | 0 errors, 0 unconnected items; 1 silkscreen-over-mask warning |

The silkscreen warnings are footprint outlines clipped by solder mask on the antenna and, on variant A, on the filter and quadrature-inductor outlines. They do not change copper or the circuit. The earlier unconnected GND pour islands are gone, and the dangling `LO_RX` track on variant B is gone.

Reports: `variant-*/erc.rpt` and `variant-*/drc.rpt`.

## Renders

Top and bottom renders are in [`renders/`](renders/).
