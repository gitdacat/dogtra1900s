# Dogtra 1900S capture hardware

PCB and hardware files only. No firmware is included.

The boards are self-contained. Each one has an ESP32-C3-WROOM-02-N4, USB-C power and programming, a 3.3 V regulator, and a 27.195 MHz RF section. The owner's existing ESP32-C3 board is not required. That choice keeps the one-order goal: one assembled shipment, one USB cable, no extra wiring harness.

The ESP32-C3 radio is 2.4 GHz only. It does not receive or transmit 27.195 MHz.

## Variants

Three boards are in this order because the receive architecture is still uncertain. Differences that a jumper, a DNP footprint, or a loose spare part can cover were kept on one board.

| Variant | Folder | Receive path | Why it exists |
| --- | --- | --- | --- |
| A | `variant-a-455/` | MC3361 superhet, 455 kHz IF, 17.5 kHz ceramic filter | Narrow IF. The 1900S 20 dB bandwidth is about 8.27 kHz, so 17.5 kHz passes that signal with some margin. |
| B | `variant-b-10m7/` | MC3361 superhet, 10.7 MHz IF, 180 kHz ceramic filter | Wide IF. Covers unknown tone spacing if 17.5 kHz is too narrow. Image rejection is weaker; that is acceptable for a nearby bench capture. |
| C | `variant-c-dc/` | Direct conversion: diode product detector plus envelope detector | Does not depend on MC3361, a ceramic IF filter, or a discriminator. Useful if the superhet guess is wrong, or if the keying is on-off. |

UA31136 / LCSC C127028 was out of stock and is TSSOP-16, not a drop-in for the SOIC-16 MC3361. It is not a fourth board.

## What is common

- USB-C, ME6211 3.3 V LDO, ferrite bead between digital 3.3 V and RF 3.3 V, shared ground.
- Si5351A clock generator. CLK0 is the receive local oscillator. CLK1 and CLK2 are the two later transmit tones.
- GPIO `FSK_SEL` switches CLK1/CLK2 through a 74LVC1G3157, so a short bit does not have to wait for an I2C frequency write.
- GPIO `TX_EN` enables the transmit path. Default is receive. Transmit stays unused until captures are decoded.
- Shared antenna through a 74LVC1G3157 so transmit does not feed straight into the receiver.
- Printed 27 MHz loop, loading-capacitor pads, and a hand-solder pad for a short wire fallback.
- Discriminator or detector audio and RSSI or envelope, AC-coupled and biased into the ESP32-C3 ADC range.
- Test pads: 3V3, GND, SDA, SCL, AUDIO, RSSI, TXEN, UART TX, UART RX.
- RESET and BOOT buttons. No keypad and no display.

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

- Short wire on the WIRE pad if the printed loop is weak.
- Optional DNP parts listed above.
- Loose spare filters, crystals, and the out-of-stock alternates listed in ORDER.md.

## ERC and DRC

KiCad 9.0.9.

| Variant | ERC | DRC |
| --- | --- | --- |
| A | 0 errors, 0 warnings | 12 unconnected GND copper islands; 4 silkscreen-over-mask warnings |
| B | 0 errors, 0 warnings | 12 unconnected GND copper islands; 1 dangling LO_RX track warning; 1 silkscreen warning |
| C | 0 errors, 0 warnings | 12 unconnected GND copper islands; 1 silkscreen warning |

The unconnected items are isolated pieces of the GND pour, not open signal nets. Freerouting completed the signal connections. Before fabrication, stitch those GND islands with vias and re-run DRC. Do not treat the current DRC as clean.

Reports: `variant-*/erc.rpt` and `variant-*/drc.rpt`.

## GPIO map

| GPIO | Use |
| --- | --- |
| GPIO0 | ADC audio / detector output |
| GPIO1 | ADC RSSI or envelope |
| GPIO3 | ADC spare |
| GPIO4 | spare ADC, biased on these boards |
| GPIO5 | TX_EN, pulled down |
| GPIO6 | I2C SDA |
| GPIO7 | I2C SCL |
| GPIO8 | FSK_SEL, pulled up |
| GPIO9 | BOOT button |
| GPIO10 | RX mute on the superhet boards |
| GPIO18 / GPIO19 | USB D- / D+ |

GPIO2 is brought to a test pad and is otherwise unused.

## Renders

Top and bottom renders are in [`renders/`](renders/).
