# Requirements, variant coverage, and board outline

See [`INDEX.md`](INDEX.md) for completion order, scoring rules (`pass`/`fail` vs. `pass`/`fix`/`accept-risk`), shared notes, and skill pointers.

- [ ] **Variant coverage and core requirements (A, B, C)** — Variants A (`variant-a-455/`), B (`variant-b-10m7/`), and C (`variant-c-dc/`) together cover the intended receive fallbacks in [`hardware/README.md`](../README.md) and meet [`docs/requirements.md`](../../docs/requirements.md):
  - Separate 27.195 MHz RF path, receive-first operation, and shared-antenna isolation.
  - FM/FSK and OOK capture outputs.
  - About 8.27 kHz narrowband coverage plus wider-IF and direct-conversion fallbacks.
  - 3.3 V header interface and single-order pre-assembly.
  - **Why:** The single order must still capture the unpublished 1900S signal if the first receive guess is wrong.
- [ ] **Board outline and antenna edge (A, B, C)** — Each board outline is 75 mm × 100 mm (width × height), or a larger outline that both JLCPCB and PCBWay can fabricate and assemble, with the printed 27.195 MHz loop antenna (`antenna_rf`) on an edge that keeps its keepout, shunt tuning capacitors, trimmer capacitor, and external wire-antenna pad usable.
  - **Why:** Keeps the loop clear of nearby copper while preserving the wire-antenna fallback.
- [ ] **Module floorplanning and compact RF placement (A, B, C)** — Floorplanning is tidy, RF placement is compact enough that RF traces stay short, and shared modules keep the same relative placement across the variants that use them.
  - **Why:** Long RF runs pick up digital noise and add stray capacitance that detunes 27.195 MHz nodes.
  - **Criteria:** `pass` if RF blocks sit next to the parts they feed; `fix` if an RF net must detour around unrelated circuitry; `accept-risk` only if a remaining longer run stays over unbroken ground and clear of clocks and I2C.
