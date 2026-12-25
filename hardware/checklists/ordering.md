# Vendor order placement

See [`README.md`](README.md) for completion order, shared notes, related documents, and skill pointers. Where a check is a judgment rather than a numeric rule, record pass, fix, or accept-risk against the stated goal.

- [ ] Live stock, pricing, and lead time are checked for every fitted part on A, B, and C. Recheck `C7501268` (`J101`), `C125363` (`CV301`), and JLCPCB library-only `C1002` (`FB101` / `FB102`) against [`hardware/parts.md`](../parts.md). Goal: an out-of-stock fitted part stops the single order.
- [ ] Footprint and pin-1 orientation are previewed in the fabricator assembly viewer for every placed part. Goal: a rotated IC, diode, or LED will not work after assembly.
- [ ] Through-hole versus SMD assembly is confirmed, including whether `J101` and `J102` are factory-fitted or left for hand soldering. Goal: an unplanned THT process can leave headers unfitted or add unexpected assembly cost.
- [ ] Each variant is uploaded as a separate PCB + assembly order, not paneled with the other variants, in one checkout, at the fabricator minimum order quantity. Do not write a numeric assembled-board quantity into the hardware documentation. Goal: panelizing unlike variants mixes BOMs and Gerbers; ordering outside one checkout risks a second order.

## References

- [JLCPCB 4-layer capabilities](https://jlcpcb.com/features/4-layer-pcb)
- [JLCPCB SMD spacing](https://jlcpcb.com/help/article/minimum-spacing-for-smd-components)
- [PCBWay capabilities](https://m.pcbway.com/capabilities.html)
- [PCBWay assembly capabilities](https://www.pcbway.com/assembly-capabilities.html)
