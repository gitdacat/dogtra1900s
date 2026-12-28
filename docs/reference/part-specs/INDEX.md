# Capture-board part specifications

Datasheets for parts used or considered as alternates on the capture boards. The part list comes from the variant BOM CSV files and from [hardware/parts.md](../../../hardware/parts.md).

Most files were taken from the LCSC product datasheet linked to each LCSC number. C1002 has no LCSC retail product page; JLCPCB lists that number as Sunlord GZ1608D601TF, and the stored file is the Sunlord GZ series datasheet.

Where several LCSC numbers share one manufacturer series document, that PDF is stored once.

A stored file is listed only when the LCSC number, catalog part, and BOM part match. If they do not match, the spec is skipped and marked missing.

The fitted A filter HCCF2-455.000-LTCAUL has a 3-page product specification that names that model. Five other Hangjing filters and the discriminator do not have a stored datasheet that names the exact ordering code. See [Exact-part datasheet not found](#exact-part-datasheet-not-found).

## Downloaded

| LCSC | BOM / part name | Manufacturer and model | Use | File |
| --- | --- | --- | --- | --- |
| C1002 | 600R@100MHz | Sunlord GZ1608D601TF | fitted A/B/C | [C1002-GZ1608D601TF.pdf](C1002-GZ1608D601TF.pdf) |
| C1588 | 1nF (X7R) | Samsung Electro-Mechanics CL10B102KB8NNNC | fitted A/B/C | [samsung-CL-MLCC-catalog.pdf](samsung-CL-MLCC-catalog.pdf) |
| C1647 | 18pF | Samsung Electro-Mechanics CL10C180JB8NNNC | DNP A/B/C (`C203`, `C204`) | [samsung-CL-MLCC-catalog.pdf](samsung-CL-MLCC-catalog.pdf) |
| C1653 | 22pF | Samsung Electro-Mechanics CL10C220JB8NNNC | fitted A/B/C | [samsung-CL-MLCC-catalog.pdf](samsung-CL-MLCC-catalog.pdf) |
| C1656 | 27pF | Samsung Electro-Mechanics CL10C270JB8NNNC | alternate | [samsung-CL-MLCC-catalog.pdf](samsung-CL-MLCC-catalog.pdf) |
| C1663 | 33pF | Samsung Electro-Mechanics CL10C330JB8NNNC | fitted A/B/C; DNP B (`C802`) | [samsung-CL-MLCC-catalog.pdf](samsung-CL-MLCC-catalog.pdf) |
| C1671 | 47pF | Samsung Electro-Mechanics CL10C470JB8NNNC | fitted B/C; alternate A | [samsung-CL-MLCC-catalog.pdf](samsung-CL-MLCC-catalog.pdf) |
| C2286 | LED | Hubei KENTO Elec KT-0603R | fitted A/B/C | [C2286-KT-0603R.pdf](C2286-KT-0603R.pdf) |
| C4184 | 20k | UNI-ROYAL 0603WAF2002T5E | fitted A/B/C | [uni-royal-0603WAF.pdf](uni-royal-0603WAF.pdf) |
| C7302 | MC3361BPG-S16-R | UTC MC3361BPG-S16-R | fitted A | [C7302-MC3361BPG-S16-R.pdf](C7302-MC3361BPG-S16-R.pdf) |
| C7864 | SN74LVC74ADR | TI SN74LVC74ADR | fitted B (`U801`) | [C7864-SN74LVC74ADR.pdf](C7864-SN74LVC74ADR.pdf) |
| C9006 | alternate 25 MHz crystal, 12 pF | YXC Crystal Oscillators X322525MOB4SI | alternate | [yxc-YSX321SL.pdf](yxc-YSX321SL.pdf) |
| C10426 | SN74LVC1G3157 | TI SN74LVC1G3157DBVR | fitted A/B/C | [C10426-SN74LVC1G3157DBVR.pdf](C10426-SN74LVC1G3157DBVR.pdf) |
| C14663 | 100nF | YAGEO CC0603KRX7R9BB104 | fitted A/B/C | [C14663-CC0603KRX7R9BB104.pdf](C14663-CC0603KRX7R9BB104.pdf) |
| C14858 | 100pF | Samsung Electro-Mechanics CL10C101JB8NNNC | fitted A/B/C; DNP A (`C702`) | [samsung-CL-MLCC-catalog.pdf](samsung-CL-MLCC-catalog.pdf) |
| C15849 | 1uF | Samsung Electro-Mechanics CL10A105KB8NNNC | fitted A/B/C | [samsung-CL-MLCC-catalog.pdf](samsung-CL-MLCC-catalog.pdf) |
| C15850 | 10uF0805 | Samsung Electro-Mechanics CL21A106KAYNNNE | fitted A/B/C | [samsung-CL-MLCC-catalog.pdf](samsung-CL-MLCC-catalog.pdf) |
| C19702 | 10uF | Samsung Electro-Mechanics CL10A106KP8NNNC | fitted A/B/C | [samsung-CL-MLCC-catalog.pdf](samsung-CL-MLCC-catalog.pdf) |
| C20526 | MMBT3904 | Jiangsu Changjing Electronics Technology MMBT3904 | fitted A/B/C | [C20526-MMBT3904.pdf](C20526-MMBT3904.pdf) |
| C21189 | 0R | UNI-ROYAL 0603WAF0000T5E | fitted A/B; DNP A/B/C | [C21189-0603WAF0000T5E.pdf](C21189-0603WAF0000T5E.pdf) |
| C21190 | 1k | UNI-ROYAL 0603WAF1001T5E | fitted A/B/C | [uni-royal-0603WAF.pdf](uni-royal-0603WAF.pdf) |
| C22775 | 100R | UNI-ROYAL 0603WAF1000T5E | fitted A/B/C | [uni-royal-0603WAF.pdf](uni-royal-0603WAF.pdf) |
| C22808 | 150R | UNI-ROYAL 0603WAF1500T5E | fitted A/B/C | [uni-royal-0603WAF.pdf](uni-royal-0603WAF.pdf) |
| C22843 | 1.5k | UNI-ROYAL 0603WAF1501T5E | fitted A | [uni-royal-0603WAF.pdf](uni-royal-0603WAF.pdf) |
| C23138 | 330R | UNI-ROYAL 0603WAF3300T5E | fitted A/B/C | [uni-royal-0603WAF.pdf](uni-royal-0603WAF.pdf) |
| C23162 | 4.7k | UNI-ROYAL 0603WAF4701T5E | fitted A/B/C | [uni-royal-0603WAF.pdf](uni-royal-0603WAF.pdf) |
| C23231 | 68k | UNI-ROYAL 0603WAF6802T5E | fitted A/B | [uni-royal-0603WAF.pdf](uni-royal-0603WAF.pdf) |
| C23345 | 22R | UNI-ROYAL 0603WAF220JT5E | superseded (`R201` updated to 100R `C22775`) | [uni-royal-0603WAF.pdf](uni-royal-0603WAF.pdf) |
| C25803 | 100k | UNI-ROYAL 0603WAF1003T5E | fitted A/B/C | [uni-royal-0603WAF.pdf](uni-royal-0603WAF.pdf) |
| C25804 | 10k | UNI-ROYAL 0603WAF1002T5E | fitted A/B/C | [uni-royal-0603WAF.pdf](uni-royal-0603WAF.pdf) |
| C25819 | 47k | UNI-ROYAL 0603WAF4702T5E | fitted A/B/C | [uni-royal-0603WAF.pdf](uni-royal-0603WAF.pdf) |
| C27675 | 220pF | Samsung Electro-Mechanics CL10C221JB8NNNC | fitted A/B/C | [samsung-CL-MLCC-catalog.pdf](samsung-CL-MLCC-catalog.pdf) |
| C28262 | 68pF | Samsung Electro-Mechanics CL10C680JB8NNNC | fitted A/B/C | [samsung-CL-MLCC-catalog.pdf](samsung-CL-MLCC-catalog.pdf) |
| C47546 | BAT54S | Nexperia BAT54S,215 | fitted A/B/C | [C47546-BAT54S215.pdf](C47546-BAT54S215.pdf) |
| C57112 | 10nF | FH 0603B103K500NT | fitted A/B/C | [fh-general-MLCC.pdf](fh-general-MLCC.pdf) |
| C70582 | 25MHz | YXC Crystal Oscillators X322525MMB4SI | fitted A/B/C | [yxc-YSX321SL.pdf](yxc-YSX321SL.pdf) |
| C82942 | ME6211C33M5G-N | MICRONE ME6211C33M5G-N | fitted A/B/C | [C82942-ME6211C33M5G-N.pdf](C82942-ME6211C33M5G-N.pdf) |
| C109318 | 10R | YAGEO RC0603FR-0710RL | superseded (unused after TX PA removal) | [C109318-RC0603FR-0710RL.pdf](C109318-RC0603FR-0710RL.pdf) |
| C116490 | MCP6001T-I/OT | MICROCHIP MCP6001T-I/OT | fitted A/B/C | [C116490-MCP6001T-I-OT.pdf](C116490-MCP6001T-I-OT.pdf) |
| C124184 | 180pF | FH 0603CG181J500NT | fitted A | [fh-general-MLCC.pdf](fh-general-MLCC.pdf) |
| C125363 | 7-50pF | muRata TZB4R500AB10R00 | superseded (out of stock; replaced by `C3273268`) | [C125363-TZB4R500AB10R00.pdf](C125363-TZB4R500AB10R00.pdf) |
| C163508 | 1nF C0G | Samsung Electro-Mechanics CL10C102JB8NNNC | fitted A/B (`C311`, `C804`, `C820`, `C825`) | [samsung-CL-MLCC-catalog.pdf](samsung-CL-MLCC-catalog.pdf) |
| C295109 | 470uH | TDK NLV32T-471J-EF | fitted A (`L701`) | [C295109-NLV32T-471J-EF.pdf](C295109-NLV32T-471J-EF.pdf) |
| C395005 | 1uH | FH CMP160808UE1R0MT | blacklisted (retired with Variant C, `#112`) | [C395005-CMP160808UE1R0MT.pdf](C395005-CMP160808UE1R0MT.pdf) |
| C398355 | TLV9062IDR | TI TLV9062IDR | fitted B (`U804`) | [C398355-TLV9062IDR.pdf](C398355-TLV9062IDR.pdf) |
| C502010 | 330nH | TDK MLJ1608WR33JT000 | fitted A/B (`L303`, `L304`, `L801`) | [C502010-MLJ1608WR33JT000.pdf](C502010-MLJ1608WR33JT000.pdf) |
| C504891 | SI5351A-B-GTR | SILICON LABS SI5351A-B-GTR | fitted A/B | [C504891-SI5351A-B-GTR.pdf](C504891-SI5351A-B-GTR.pdf) |
| C724310 | 680uH | YJYCOIN YP0403-681M | blacklisted (replaced by `C295109` on A `L701`, `#114`, `#128`) | [C724310-YP0403-681M.pdf](C724310-YP0403-681M.pdf) |
| C2921054 | 4.7uH | DDY WI0603LD4R7KST-C-HF | blacklisted (retired with 10.7 MHz Variant B, `#116`, `#129`) | [C2921054-WI0603LD4R7KST-C-HF.pdf](C2921054-WI0603LD4R7KST-C-HF.pdf) |
| C2991685 | 330pF | FH 0603CG331J101NT | fitted A/B (`C302`) | [fh-general-MLCC.pdf](fh-general-MLCC.pdf) |
| C3193259 | GALI-21+ | Mini-Circuits GALI-21+ | rejected (3.3 V bias incompatible; replaced by `C20526`) | [C3193259-GALI-21+.pdf](C3193259-GALI-21+.pdf) |
| C3273268 | 8-40pF | Knowles Voltronics JZ400HV | fitted A/B (`CV301`) | [C3273268-JZ400HV.pdf](C3273268-JZ400HV.pdf) |
| C6585890 | wider 455 kHz filter LTC455BW | Transko LTC455BW | alternate | [C6585890-LTC455BW.pdf](C6585890-LTC455BW.pdf) |
| C7501268 | ESP32-C3 3V3 | Megastar ZX-PZ2.54-1-12PZZ | fitted A/B | [C7501268-ZX-PZ2.54-1-12PZZ.pdf](C7501268-ZX-PZ2.54-1-12PZZ.pdf) |
| C19186009 | CDBC455 DNP | HCI HCCD1-455.000-CDBC28L | blacklisted (dead DNP fallback `FL702` removed, `#111`, `#128`) | [C19186009-HCCD1-455.000-CDBC28L.pdf](C19186009-HCCD1-455.000-CDBC28L.pdf) |
| C19191232 | HCCF3-10.7 180kHz | HCI HCCF3-10.700-LTCVS3L | archived / unused (retired 10.7 MHz Variant B) | [C19191232-HCCF3-10.700-LTCVS3L.pdf](C19191232-HCCF3-10.700-LTCVS3L.pdf) |
| C27985187 | 5V IN | Hong Cheng HC-PZ254-11.5L-1x2PZ | fitted A/B | [C27985187-HC-PZ254-11.5L-1x2PZ.pdf](C27985187-HC-PZ254-11.5L-1x2PZ.pdf) |
| C42392417 | narrower 455 kHz 10 kHz filter | HCI HCCF2-455.000-LTWCDL | alternate | [C42392417-HCCF2-455.000-LTWCDL.pdf](C42392417-HCCF2-455.000-LTWCDL.pdf) |
| C42392419 | alternate 10.7 MHz 150 kHz filter | HCI HCFF3-10.700-F150IL10AL | alternate | [hci-10.7MHz-ceramic-filter.pdf](hci-10.7MHz-ceramic-filter.pdf) |
| C55862935 | HCCF2-455 17.5kHz | HCI HCCF2-455.000-LTCAUL | fitted A | [C55862935-HCCF2-455.000-LTCAUL.pdf](C55862935-HCCF2-455.000-LTCAUL.pdf) |

## Exact-part datasheet not found

Checked LCSC, JLCPCB, Hangjing/HCI product pages, and the manufacturer series PDFs those catalogs attach. Rechecked 27 Dec 2026: LCSC still attaches the same series PDFs already stored, and no product specification that names the exact ordering code was found for the five parts below. Alternate copies found on LCSC, the manufacturer site, and distributor mirrors are the same series sheets already stored, or another series sheet that still does not name the exact part. Those files were not replaced.

The fitted A filter `HCCF2-455.000-LTCAUL` already has its own 3-page specification that names the model.

| LCSC | Exact part | Stored file | What the stored sheet lists | Exact-part datasheet |
| --- | --- | --- | --- | --- |
| C19191232 | HCCF3-10.700-LTCVS3L | [C19191232-HCCF3-10.700-LTCVS3L.pdf](C19191232-HCCF3-10.700-LTCVS3L.pdf) | HCCF3 series table with models such as HCCFV10.7MS3 at 180±40 kHz and 4.0±2.0 dB. The sheet does not name HCCF3-10.700-LTCVS3L. | Not found |
| C42392418 | HCCF3-10.700-F280IL03A5L | [hci-10.7MHz-ceramic-filter.pdf](hci-10.7MHz-ceramic-filter.pdf) | HCCF3 series table with LTCA/LTCV/LTCS model names, including 280 kHz rows. The sheet does not name HCCF3-10.700-F280IL03A5L. | Not found |
| C42392419 | HCFF3-10.700-F150IL10AL | [hci-10.7MHz-ceramic-filter.pdf](hci-10.7MHz-ceramic-filter.pdf) | Same HCCF3 series sheet, including LTCA10.7MJ at 150±40 kHz and 10 dB. The sheet does not name HCFF3-10.700-F150IL10AL. | Not found |
| C42392417 | HCCF2-455.000-LTWCDL | [C42392417-HCCF2-455.000-LTWCDL.pdf](C42392417-HCCF2-455.000-LTWCDL.pdf) | HCCF2 series table with LTWC450 and LTWC455 rows, including LTWC455D at ±10 kHz and 6 dB. The sheet does not name HCCF2-455.000-LTWCDL. | Not found |
| C19186009 | HCCD1-455.000-CDBC28L | [C19186009-HCCD1-455.000-CDBC28L.pdf](C19186009-HCCD1-455.000-CDBC28L.pdf) | HCCD1 series table with CDBM455 and CDBB455 models, including CDBM455C28 and CDBB455C28. The sheet does not name HCCD1-455.000-CDBC28L or a CDBC model. | Not found |

LCSC catalog pages list bandwidth and insertion loss for these ordering codes. Those catalog values are not a substitute for a datasheet that names the exact part.

## Spec not stored

| Item | Reason |
| --- | --- |
| `AE301` printed 27.195 MHz loop antenna | PCB copper feature. No purchased part and no manufacturer datasheet. |
| `J301` wire-antenna pad | PCB through-hole pad + NPTH strain-relief hole. No purchased part and no manufacturer datasheet. |
| `JP101`, `JP301`–`JP305`, `JP401`, `JP501`, `JP502`, `JP701`–`JP706`, `JP801`, `JP802` solder jumpers | PCB copper jumpers. No purchased part and no manufacturer datasheet. |
| DNP `FL802` 10.7 MHz 280 kHz (retired 10.7 MHz Variant B) | Listed LCSC `C42392418` is HCI `HCCF3-10.700-F280IL03A5L`, SMD-4P 3.5 × 3.1 mm. The `FL802` footprint was 3-pin 7.0 × 3.0 mm. `C51932972` stays blacklisted because listings of that same LCSC number disagree. JLCPCB `C56588728` is not a confirmed match: catalog package is SMD-3P 7x3 mm, with no frequency or bandwidth, stock 0, and no LCSC retail page. Matching LCSC number and matching public spec: missing. |

Parts checked and rejected for the design (listed in [hardware/parts.md](../../../hardware/parts.md)) are not stored in this folder beyond superseded/rejected reference sheets already retained above.
