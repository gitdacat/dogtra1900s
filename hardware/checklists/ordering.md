# Vendor order placement

See [`INDEX.md`](INDEX.md) for completion order, scoring rules (`pass`/`fail` vs. `pass`/`fix`/`accept-risk`), shared notes, and skill pointers. Do not write a numeric assembled-board quantity into the hardware documentation.

- [ ] **Live stock, pricing, and lead time (A, B, C)** — Check every fitted part before checkout, rechecking through-hole headers, the antenna trimmer capacitor, and the ferrite beads on the RF and analog 3.3 V rails against [`hardware/parts.md`](../parts.md).
  - **Why:** An out-of-stock fitted part stops the single order.
- [ ] **Footprint and pin-1 preview (A, B, C)** — Preview every placed part in the fabricator assembly viewer.
  - **Why:** A rotated IC, diode, or LED will not work after assembly.
- [ ] **Through-hole vs. SMD assembly (A, B, C)** — Confirm whether the MCU 3.3 V header and the separate 5 V input header are factory-fitted or left for hand soldering.
  - **Why:** An unplanned THT process can leave headers unfitted or add unexpected assembly cost.
- [ ] **Separate variant orders in one checkout (A, B, C)** — Upload each variant as a separate PCB + assembly order (not paneled with the other variants), in one checkout, at the fabricator minimum order quantity.
  - **Why:** Panelizing unlike variants mixes BOMs and Gerbers; ordering outside one checkout risks a second order.

## References

- [JLCPCB 4-layer capabilities](https://jlcpcb.com/features/4-layer-pcb)
- [JLCPCB SMD spacing](https://jlcpcb.com/help/article/minimum-spacing-for-smd-components)
- [PCBWay capabilities](https://www.pcbway.com/capabilities.html)
- [PCBWay assembly capabilities](https://www.pcbway.com/assembly-capabilities.html)
