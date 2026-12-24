# Combined order list

One checkout of the assembled variant designs, plus loose fallback parts. Prices are not listed here because they change. Confirm stock on the order day.

The capture-board design is finished in a single order. There must never be a reorder. More than one variant is ordered together so that the one order covers the cases that could fail. The number of variants is not fixed. There can be more or fewer than three.

These boards do not include an ESP32 module or a USB-C connector. The owner's external ESP32-C3 board supplies 3.3 V through header J1.

## Ordering approach

1. Create one JLCPCB order per variant folder.
2. For each order upload:
   - Gerbers and drill from `variant-*/fab/`
   - BOM CSV from `variant-*/fab/*-BOM.csv`
   - CPL CSV from `variant-*/fab/*-CPL.csv`
3. Put all variant orders in one payment / one shipment if the cart allows it. If the site ships each order separately, place them together on the same day and ask for combined shipping.
4. Do not panel the variant boards. The layouts and outlines are the same size, but the copper and parts differ, so a panel would mix designs.
5. Assembly quantity is not decided in these notes. Confirm what JLCPCB and PCBWay can assemble on the order day.
6. PCB: 4 layers, 1.6 mm, 75 mm × 100 mm. That is half the area of the original 150 mm × 100 mm outline. Use the JLCPCB `JLC04161H-7628` stackup, or the PCBWay regular 4-layer 1.6 mm stackup: L1 top signal, L2 ground, L3 ground, L4 bottom signal. Upload the inner-layer Gerbers `*-GND.g1` and `*-GND2.g2` with the outer layers. Confirm the CPL Y sign when uploading. The KiCad position file uses KiCad's Y convention; JLCPCB's KiCad CPL option is the matching choice.
7. Mark DNP lines as do-not-place. Leave those footprints empty.
8. J1 is a through-hole 1x12 header. If the assembly quote does not place through-hole parts, leave J1 off the assembly and solder it after delivery. The loose headers below cover that case.

Separate designs cost more in setup and assembly fees than one design. That extra cost is accepted so the single order can cover the cases that could fail. There must never be a reorder. Receive paths that stuffing options cannot cover need separate circuits.

## Assembled boards

| Design | Files | Default populated receive parts |
| --- | --- | --- |
| A, 455 kHz superhet | `variant-a-455/` | MC3361 C7302, 17.5 kHz filter C55862935, 680 µH C724310, envelope detector BAT54S C47546 |
| B, 10.7 MHz superhet | `variant-b-10m7/` | MC3361 C7302, 180 kHz filter C19191232, 4.7 µH C2921054, envelope detector BAT54S C47546 |
| C, direct conversion | `variant-c-dc/` | BAT54S C47546, MCP6001 C116490, 1 µH C395005 |

Common assembled parts on every board:

| Function | Part | LCSC | Notes |
| --- | --- | --- | --- |
| ESP32-C3 header | ZX-PZ2.54-1-12PZZ, 1x12, 2.54 mm | C7501268 | Through-hole. Hand-solder if assembly does not place it. Expects 3.3 V. |
| Clock generator | SI5351A-B-GTR | C504891 | In stock when checked. Same MSOP-10 as SI5351A-B-GT C529366, which was the earlier lead and had mixed stock. |
| 25 MHz crystal | X322525MMB4SI | C70582 | 10 pF load. |
| RF switch | SN74LVC1G3157DBVR | C10426 | Three per board. |
| Op-amp | MCP6001T-I/OT | C116490 | Audio bias buffer. |
| Envelope diode, A and B | BAT54S | C47546 | One per superhet board. Variant C already uses two. |
| Power LED | KT-0603R | C2286 | Shows that the 3.3 V rail is present. Pad 1 is the cathode. |
| 5 V input header | HC-PZ254-11.5L-1x2PZ, 1x2, 2.54 mm | C27985187 | J3. Through-hole. Hand-solder if assembly does not place it. |
| 3.3 V regulator | ME6211C33M5G-N | C82942 | U3. Used only when JP1 selects the local regulator. |
| Envelope amplifier | GALI-21+ | C3193259 | U10 on every board. |
| Antenna trimmer | TZB4R500AB10R00, 7-50 pF | C125363 | CV1. Re-check stock before paying. |
| 0 ohm jumper | 0603 0 ohm | C21189 | R31 transmit bypass, and the unfitted envelope fallbacks. |

Removed from the previous boards, and not ordered: ESP32-C3-WROOM-02-N4 C2934560, USB-C C165948, RESET/BOOT buttons C318884, and the USB and module-support passives.

## Loose parts in the same shipment

Buy these from LCSC, or from JLCPCB as a parts order if that option is available, and put them in the same shipment as the boards.

| Part | LCSC | Qty | Why |
| --- | --- | --- | --- |
| ZX-PZ2.54-1-12PZZ, 1x12 2.54 mm header | C7501268 | not decided | J1, if assembly does not place through-hole parts. Count follows the assembled-board quantity, which is not decided. |
| HC-PZ254-11.5L-1x2PZ, 1x2 2.54 mm header | C27985187 | not decided | J3, if the 5 V fallback header is not placed by assembly. Count follows the assembled-board quantity, which is not decided. |
| ME6211C33M5G-N | C82942 | 5 | Spare local regulators. |
| GALI-21+ | C3193259 | 6 | Spare envelope amplifiers, plus the unfitted transmit amplifiers. |
| TZB4R500AB10R00 trimmer | C125363 | 5 | Spare antenna trimmers. |
| 0603 0 ohm | C21189 | 20 | Filter bypass, transmit bypass, and envelope fallbacks. |
| 100 pF, 220 pF, 330 pF 0603 | C14858, C1604, C2991685 | 10 each | Larger antenna loads for the small loop. |
| HCCF2-455.000-LTCAUL, 17.5 kHz | C55862935 | 5 | Spare for variant A |
| HCCF2-455.000-LTWCDL, 10 kHz | C42392417 | 2 | Narrower fallback if 17.5 kHz is too wide. 10 kHz is close to the 8.27 kHz signal, so use it only after measuring. |
| LTC455BW, about 30 kHz | C6585890 | 3 | Wider 455 kHz filter. Out of stock at LCSC when checked; buy only if stock has returned. Different package from FL1, hand-fit. |
| HCCD1-455.000-CDBC28L discriminator | C19186009 | 3 | Variant A FL3. Its listed bandwidth is 4 kHz, narrower than the 8.27 kHz signal, so it is a spare only. |
| HCCF3-10.700-LTCVS3L, 180 kHz | C19191232 | 5 | Spare for variant B |
| HCCF3-10.700-F280IL03A5L, 280 kHz | C42392418 | 3 | Wider 10.7 MHz fallback for variant B FL2 |
| HCFF3-10.700-F150IL10AL, 150 kHz | C42392419 | 2 | Alternate 10.7 MHz bandwidth |
| X322525MMB4SI, 25 MHz | C70582 | 5 | Spare Si5351 crystals |
| X322525MOB4SI, 25 MHz 12 pF | C9006 | 3 | Alternate crystal load |
| 680 µH | C724310 | 3 | Spare variant A quadrature inductor |
| 4.7 µH 0603 | C2921054 | 5 | Spare variant B quadrature inductor |
| 1 µH 0603 | C395005 | 5 | Spare RF inductor |
| 27 pF, 33 pF, 47 pF, 68 pF, 100 pF 0603 | C1656, C1663, C1671, C1790, C14858 | 10 each | Antenna and quadrature tweaks |
| MC3361BPG-S16-R | C7302 | 3 | Spare receiver ICs. Stock was a few hundred when checked. |
| SI5351A-B-GTR | C504891 | 2 | Spare clock generators |
| Female jumper wires, 2.54 mm | — | 12 | Connect J1 to the owner's ESP32-C3 board. Not an LCSC PCB part. |
| Short wire, about 20 to 40 cm | — | 3 | Wire-antenna fallback. Not an LCSC PCB part. |
| Wire, about 1 m | — | 3 | Longer wire-antenna fallback. Not an LCSC PCB part. |

## Parts checked and not ordered for assembly

| Part | LCSC | Status when checked | Decision |
| --- | --- | --- | --- |
| UA31136G-P16-R | C127028 | Out of stock, TSSOP-16 | Not a stuffing option on the MC3361 board |
| SI5351A-B-GT | C529366 | Mixed / out of stock on LCSC | Use C504891, same package |
| SA612A | C1526039 | Needs about 4.5 V; this board is 3.3 V | Not used |
| SA636 | C729172 | Out of stock / discontinued | Not used |
| SN74CBT3253 | C424399 | 5 V part | Not used on the 3.3 V board |
| ESP32-C3-WROOM-02-N4 | C2934560 | Previously used | Removed. The owner is using an external ESP32-C3 board. |
| TYPE-C-31-M-12 | C165948 | Previously used | Removed with the onboard module. |
| ME6211C33M5G-N | C82942 | Used again | Restored as the selectable 5 V fallback. Default power is still header 3.3 V. |

## Hand-soldered or hand-fitted items

- Pin header J1, if it is not placed by assembly.
- Jumper wires from J1 to the external ESP32-C3 board. Pin 1 is 3.3 V. Do not connect 5 V.
- Wire antenna on pad J2.
- Any DNP 0 Ω bypass, loading capacitor, or spare filter that does not match the fitted footprint.
- LTC455BW, if used, because its package is not the FL1 footprint.

## Stock check notes

Checked 23 Dec 2026 against LCSC / JLCPCB public pages:

- In stock when previously checked: MC3361 C7302, SI5351A-B-GTR C504891, 455 kHz 17.5 kHz filter C55862935, 10.7 MHz 180 kHz filter C19191232, 10.7 MHz 280 kHz filter C42392418.
- Header C7501268 is a 1x12 2.54 mm through-hole part listed on LCSC. Re-check stock before paying.
- Out of stock: UA31136 C127028, LTC455BW C6585890, SA636 C729172.
- C1002 ferrite is a JLCPCB library part and may not have an LCSC retail page.

Re-check every line before paying. Do not invent a substitute LCSC number at checkout without matching the footprint.
