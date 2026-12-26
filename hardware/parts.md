# Part selection and availability

The capture boards target JLCPCB or PCBWay pre-assembly rather than separate loose-part procurement. Per-variant bills of materials live in each variant's `fab/*-BOM.csv`, and component datasheets live in [`docs/reference/part-specs/`](../docs/reference/part-specs/INDEX.md).

This file tracks key part selections, alternate part candidates, rejected parts, pre-assembly availability notes, and BOM/LCSC discrepancies.

## Key parts by variant

| Variant | BOM | Primary receive-path parts |
| --- | --- | --- |
| A (455 kHz superhet) | [`variant-a-455/fab/dogtra-rx-a455-BOM.csv`](variant-a-455/fab/dogtra-rx-a455-BOM.csv) | MC3361BPG-S16-R (`C7302`), HCCF2-455.000-LTCAUL 17.5 kHz filter (`C55862935`), 680 µH inductor (`C724310`), BAT54S (`C47546`) |
| B (10.7 MHz superhet) | [`variant-b-10m7/fab/dogtra-rx-b107-BOM.csv`](variant-b-10m7/fab/dogtra-rx-b107-BOM.csv) | MC3361BPG-S16-R (`C7302`), HCCF3-10.700-LTCVS3L 180 kHz filter (`C19191232`), 4.7 µH inductor (`C2921054`), BAT54S (`C47546`) |
| C (direct conversion) | [`variant-c-dc/fab/dogtra-rx-cdc-BOM.csv`](variant-c-dc/fab/dogtra-rx-cdc-BOM.csv) | BAT54S (`C47546`, two), MCP6001T-I/OT (`C116490`), 1 µH inductor (`C395005`) |

## Common active and specialty parts

| Function | Part | LCSC | Notes |
| --- | --- | --- | --- |
| ESP32-C3 header (J101) | ZX-PZ2.54-1-12PZZ, 1x12, 2.54 mm | `C7501268` | Through-hole; verify whether the chosen pre-assembly service places THT parts. |
| 5 V fallback header (J102) | HC-PZ254-11.5L-1x2PZ, 1x2, 2.54 mm | `C27985187` | Through-hole; optional 5 V input for U101. |
| Clock generator | SI5351A-B-GTR | `C504891` | MSOP-10. Preferred over `C529366` for stock availability. |
| 25 MHz crystal | X322525MMB4SI | `C70582` | 10 pF load capacitance; `C203`/`C204` external load caps are DNP so firmware selects the Si5351 internal 10 pF load (register 183). |
| RF switch | SN74LVC1G3157DBVR | `C10426` | Three per board (antenna T/R, FSK tone select, TX enable). |
| TX harmonic LPF inductors (L303, L304) | MLJ1608WR33JT000, 330 nH (TDK) | `C502010` | 0603 RF inductor (`Q = 15 min / ~35 typ @ 25 MHz`, `320 mΩ` DCR, `230 MHz` min SRF, `500 mA`), paired orthogonally with 0603 C0G `100 pF` (`C14858`) and `220 pF` (`C27675`) in a 5th-order ~35 MHz TX LPF, `100 Ω` TX damping `R201` (`C22775`), and `1 nF` C0G (`C163508`) post-switch DC block `C311`. |
| RF coupling / DC-block C0G capacitor (`C311`; `C904` on C) | CL10C102JB8NNNC, 1 nF 50 V C0G 0603 (Samsung) | `C163508` | C0G 0603 capacitor for post-switch antenna DC block `C311` (low transient discharge energy, zero X7R bias/temp drift) and Variant C `RX_IN` envelope tap `C904`. |
| Op-amp | MCP6001T-I/OT | `C116490` | Audio bias buffer / envelope buffer. |
| Envelope / detector diode | BAT54S | `C47546` | Dual series Schottky diode: Greinacher voltage doubler on `D401` (A, B, C); single-diode DC-biased product detector on `D901` (C). |
| Local 3.3 V regulator (U101) | ME6211C33M5G-N | `C82942` | Active only when solder jumper JP101 selects the 5 V fallback. |
| Envelope / Variant C RF buffer transistor (`Q401`, `Q402`; `Q901` on C) | MMBT3904 | `C20526` | JLCPCB Basic SOT-23 NPN transistor biased from `+3V3_RF`: `Q402` high-`Z_in` emitter-follower buffer + `Q401` common-emitter envelope amplifier on A/B/C (replaces `GALI-21+` `U401` and `L401`), plus `Q901` unilateral RF isolation buffer on C (`-20 dB` `LO_RX` backward leakage). |
| Antenna trimmer (CV301) | JZ400HV, 8–40 pF (Knowles Voltronics) | `C3273268` | SMD 4.5 × 3.2 mm (`C_Trimmer_Voltronics_JZ`); replaces out-of-stock `C125363` (`TZB4R500AB10R00`). Pad 1 (chamfered) is rotor (`GND`), pad 2 is stator (`ANT`). |
| Antenna tuning C0G bank (C302–C305, C309–C310) | 0603 C0G: 330 pF (`C2991685`), 22 pF (`C1653`), 33 pF (`C1663`), 220 pF (`C27675`), 68 pF (`C28262`), 100 pF (`C14858`) | See part list | Pre-assembled fixed `C302` (`330 pF`) plus 5 open-solder-jumper-selectable capacitors (`JP301`–`JP305`) covering `338–813 pF` with `CV301` (`+10 pF` min step overlap, zero loose-part soldering). |
| Power LED | KT-0603R | `C2286` | 3.3 V rail indicator; pad 1 is cathode. |
| Ferrite bead (FB101, FB102) | GZ1608D601TF, 600 Ω @ 100 MHz | `C1002` | JLCPCB library part (no LCSC retail page). |
| 0 Ω jumper | 0603 0 Ω | `C21189` | Unfitted filter/envelope fallback footprints (`R405`, `R502`, `R507`) and `R506` audio link. |

## Alternate part candidates

Alternate MPN/LCSC candidates considered for filter, crystal, and antenna tuning options (including both non-BOM alternates and DNP footprint options). For the full circuit-level list of DNP designators, see [README.md](README.md#default-stuffing-and-dnp-parts). Datasheets for these parts are stored in [`docs/reference/part-specs/`](../docs/reference/part-specs/INDEX.md).

| Part | LCSC | Role / notes |
| --- | --- | --- |
| HCCF2-455.000-LTWCDL (10 kHz) | `C42392417` | Narrower 455 kHz filter option for Variant A (close to the ~8.27 kHz listed 20 dB bandwidth; use only after measuring). |
| LTC455BW (~30 kHz) | `C6585890` | Wider 455 kHz filter option. Out of stock when checked; package differs from Variant A `FL701` (would require hand-fit). |
| HCCD1-455.000-CDBC28L | `C19186009` | Variant A `FL702` ceramic discriminator (DNP). Listed 4 kHz bandwidth is narrower than 8.27 kHz. |
| HCFF3-10.700-F150IL10AL (150 kHz) | `C42392419` | Alternate 10.7 MHz filter bandwidth. |
| X322525MOB4SI (25 MHz, 12 pF) | `C9006` | Alternate crystal load capacitance for the Si5351. |
| 0603 antenna-load capacitors (47 pF, 150 pF, 470 pF) | `C1671`, `C37298`, `C36252` | Alternate 0603 C0G small-loop loading values (`C302`–`C305`, `C309`–`C310` are now pre-assembled behind `JP301`–`JP305`). |

## Rejected parts

| Part | LCSC | Reason not used |
| --- | --- | --- |
| UA31136G-P16-R | `C127028` | Out of stock; TSSOP-16 package is not a drop-in match for SOIC-16 MC3361. |
| SI5351A-B-GT | `C529366` | Mixed / out of stock on LCSC; replaced by `C504891` in the same MSOP-10 package. |
| SA612A | `C1526039` | Requires ~4.5 V supply; the capture boards are 3.3 V. |
| SA636 | `C729172` | Out of stock / discontinued. |
| SN74CBT3253 | `C424399` | 5 V part; unsuitable for a 3.3 V board. |
| GALI-21+ | `C3193259` | Requires 3.0–4.1 V (typical 3.5 V at 40 mA) biased through a drop resistor from a higher supply (`>= 7 V`); cannot be biased from 3.3 V and its 40 mA draw burdens the external ESP32-C3 3.3 V regulator. Replaced by `MMBT3904` (`C20526`) in `envelope` and removed from the transmit path (`U302`). |

## Availability notes

Checked 23 Dec 2026 against LCSC / JLCPCB public pages:

- **In stock when checked (26 Dec 2026):** `C163508` (`CL10C102JB8NNNC` 1 nF 0603 C0G), `C22808` (`0603WAF1500T5E` 150 Ω 0603 Basic), `C502010` (`MLJ1608WR33JT000` 330 nH 0603 RF inductor), `C124184` (`0603CG181J500NT` 180 pF 0603 C0G), `C20526` (`MMBT3904` Basic SOT-23), `C3273268` (`JZ400HV` `CV301` trimmer), `C1653` (22 pF Basic), `C1663` (33 pF Basic), `C28262` (68 pF 0603 C0G), `C14858` (100 pF Basic), `C27675` (220 pF), `C2991685` (330 pF), plus previously checked `C7302`, `C504891`, `C55862935`, `C19191232`.
- **Listed on LCSC (stock not confirmed in-stock):** `C7501268` (1x12 through-hole header) needs stock re-checking.
- **Out of stock when checked:** `C125363` (`TZB4R500AB10R00`, replaced by `C3273268`), `C127028` (UA31136), `C6585890` (LTC455BW), `C729172` (SA636).
- **JLCPCB library-only part:** `C1002` ferrite bead (`GZ1608D601TF`) has no LCSC retail page.

## BOM vs LCSC listing discrepancies

Checked 24 Dec 2026 against LCSC and JLCPCB catalog pages and updated 26 Dec 2026:

- Resolved fitted parts: `C305` (`220 pF` 0603 C0G → `C27675`), `C505` (`68 pF` 0603 C0G → `C28262`), and `C701` (`180 pF` 0603 C0G → `C124184`). All fitted parts on Variants A, B, and C now have verified in-stock LCSC numbers matching value and footprint.
- Remaining DNP-only discrepancy — `FL802` on B: 10.7 MHz 280 kHz, footprint `dogtra:CF_SMD_3P_7.0x3.0mm`. Listed `C42392418` is SMD-4P 3.5 × 3.1 mm. `C51932972` catalog fields conflict: LCSC and JLCPCB list SMD-4P 3.5 × 3.1 mm and ±330 kHz, while the LCSC photos show a 3-terminal body about 7 × 3 mm marked A5 and the Chinese LCSC title says 7x3x1.5, 280±50 kHz, 4P. JLCPCB `C56588728` lists SMD-3P 7x3 mm, with no frequency or bandwidth, stock 0, pre-order only, and no LCSC retail page. Neither candidate is confirmed as the matching part. Matching LCSC number: missing.
