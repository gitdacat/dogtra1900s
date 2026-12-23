# Combined order list

One checkout, three assembled designs, plus loose fallback parts. Prices are not listed here because they change. Confirm stock on the order day.

## Ordering approach

1. Create three JLCPCB orders, one per variant folder.
2. For each order upload:
   - Gerbers and drill from `variant-*/fab/`
   - BOM CSV from `variant-*/fab/*-BOM.csv`
   - CPL CSV from `variant-*/fab/*-CPL.csv`
3. Put all three orders in one payment / one shipment if the cart allows it. If the site ships each order separately, place them together on the same day and ask for combined shipping.
4. Do not panel the three boards. The layouts and outlines are the same size, but the copper and parts differ, so a panel would mix designs.
5. Quantity: 5 assembled boards of each variant. That is the usual JLCPCB assembly minimum and gives a spare of each receive architecture.
6. PCB: 2 layers, 1.6 mm, 150 mm × 100 mm. Confirm the CPL Y sign when uploading. The KiCad position file uses KiCad's Y convention; JLCPCB's KiCad CPL option is the matching choice.
7. Mark DNP lines as do-not-place. Leave those footprints empty.

Separate designs cost more in setup and assembly fees than one design. That is the cost of not waiting on a second shipment if the first receive guess is wrong. A single flexible board would be cheaper, but the three receive paths are different circuits, not stuffing options.

## Assembled boards

| Design | Files | Default populated receive parts |
| --- | --- | --- |
| A, 455 kHz superhet | `variant-a-455/` | MC3361 C7302, 17.5 kHz filter C55862935, 680 µH C724310 |
| B, 10.7 MHz superhet | `variant-b-10m7/` | MC3361 C7302, 180 kHz filter C19191232, 4.7 µH C2921054 |
| C, direct conversion | `variant-c-dc/` | BAT54S C47546, MCP6001 C116490, 1 µH C395005 |

Common assembled parts on every board:

| Function | Part | LCSC | Notes |
| --- | --- | --- | --- |
| MCU module | ESP32-C3-WROOM-02-N4 | C2934560 | In stock when checked. Self-contained; the owner's existing C3 board is not required. |
| Clock generator | SI5351A-B-GTR | C504891 | In stock. Same MSOP-10 as SI5351A-B-GT C529366, which was the earlier lead and had mixed stock. |
| 25 MHz crystal | X322525MMB4SI | C70582 | 10 pF load. |
| USB-C | TYPE-C-31-M-12 | C165948 | |
| 3.3 V LDO | ME6211C33M5G-N | C82942 | |
| RF switch | SN74LVC1G3157DBVR | C10426 | Three per board. |
| Op-amp | MCP6001T-I/OT | C116490 | Audio bias buffer. |
| Buttons | TS-1187A-B-A-B | C318884 | RESET and BOOT. |

## Loose parts in the same shipment

Buy these from LCSC, or from JLCPCB as a parts order if that option is available, and put them in the same shipment as the boards.

| Part | LCSC | Qty | Why |
| --- | --- | --- | --- |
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
| Short wire, about 20 to 40 cm | — | 3 | Wire-antenna fallback. Not an LCSC PCB part. |

## Parts checked and not ordered for assembly

| Part | LCSC | Status when checked | Decision |
| --- | --- | --- | --- |
| UA31136G-P16-R | C127028 | Out of stock, TSSOP-16 | Not a stuffing option on the MC3361 board |
| SI5351A-B-GT | C529366 | Mixed / out of stock on LCSC | Use C504891, same package |
| SA612A | C1526039 | Needs about 4.5 V; this board is 3.3 V | Not used |
| SA636 | C729172 | Out of stock / discontinued | Not used |
| SN74CBT3253 | C424399 | 5 V part | Not used on the 3.3 V board |

## Hand-soldered or hand-fitted items

- Wire antenna on pad J2.
- Any DNP 0 Ω bypass, loading capacitor, or spare filter that does not match the fitted footprint.
- LTC455BW, if used, because its package is not the FL1 footprint.

## Stock check notes

Checked 23 Dec 2026 against LCSC / JLCPCB public pages:

- In stock: MC3361 C7302, SI5351A-B-GTR C504891, ESP32-C3-WROOM-02-N4 C2934560, 455 kHz 17.5 kHz filter C55862935, 10.7 MHz 180 kHz filter C19191232, 10.7 MHz 280 kHz filter C42392418.
- Out of stock: UA31136 C127028, LTC455BW C6585890, SA636 C729172.
- C1002 ferrite is a JLCPCB library part and may not have an LCSC retail page.

Re-check every line before paying. Do not invent a substitute LCSC number at checkout without matching the footprint.
