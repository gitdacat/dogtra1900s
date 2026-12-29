# Vendor order placement (JLCPCB primary / PCBWay backup)

See [`INDEX.md`](INDEX.md) for completion order, scoring rules (`pass`/`fail` vs. `pass`/`fix`/`accept-risk`), shared notes, and skill pointers. Do not write a numeric assembled-board quantity into the hardware documentation.

- **Primary vendor:** **JLCPCB** (`JLC04161H-7628` 4-layer 1.6 mm stackup, LCSC BOM + KiCad CPL).
- **Backup vendor:** **PCBWay** (only if JLCPCB cannot fulfill the order; update `.kicad_pcb` stackup from `JLC04161H-7628` to PCBWay's regular 4-layer 1.6 mm 1 oz inner stackup, re-export `.gbrjob`, and prepare an MPN-based turnkey BOM before checkout).

- [ ] **Live stock, pricing, and lead time (A, B)** — Check every fitted part across Variants A (`variant-a-455/`) and B (`variant-b-iq/`) before checkout, rechecking the 455 kHz ceramic filter, `470 µH` quadrature inductor, through-hole headers, antenna trimmer capacitor, `10 µH` inductors on `+3V3_RF` and `+3V3_A`, and quadrature I/Q logic and op-amps against [`hardware/parts.md`](../parts.md) and `python3 hardware/tools/check_parts.py check --strict`.
  - **Why:** An out-of-stock fitted part stops the single order.
- [ ] **Footprint and pin-1 preview (A, B)** — Preview every placed part in the fabricator assembly viewer.
  - **Why:** A rotated IC, diode, or LED will not work after assembly.
- [ ] **Through-hole vs. SMD assembly (A, B)** — Confirm whether the MCU 3.3 V header and the separate 5 V input header are factory-fitted or left for hand soldering.
  - **Why:** An unplanned THT process can leave headers unfitted or add unexpected assembly cost.
- [ ] **Separate variant orders in one checkout (A, B)** — Upload Variant A and Variant B as separate PCB + assembly orders (not paneled together), in one checkout, at the fabricator minimum order.
  - **Why:** Panelizing unlike variants mixes BOMs and Gerbers; ordering outside one checkout risks a second order.

## References

- [JLCPCB 4-layer capabilities](https://jlcpcb.com/features/4-layer-pcb)
- [JLCPCB SMD spacing](https://jlcpcb.com/help/article/minimum-spacing-for-smd-components)
- [PCBWay capabilities](https://www.pcbway.com/capabilities.html)
- [PCBWay assembly capabilities](https://www.pcbway.com/assembly-capabilities.html)
