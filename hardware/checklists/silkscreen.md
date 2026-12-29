# Silkscreen and PCB art

See [`INDEX.md`](INDEX.md) for completion order, scoring rules (`pass`/`fail` vs. `pass`/`fix`/`accept-risk`), shared notes, and skill pointers.

- [ ] **Top-side silkscreen only (A, B)** — Inspect bottom-legend Gerbers and confirm they contain no drawn features.
  - **Why:** A second silkscreen side adds cost and is unused when all parts sit on the top side.
- [ ] **Part, module, and mounting-hole labels (A, B)** — Part, variant-title, and module labels are visible, legible, and cleanly placed on `F.Silkscreen`, module boundaries or groupings are marked, and mounting-hole labels sit on a fabrication or silkscreen layer readable for assembly and debug. Hiding the reference-designator silkscreen labels (`visible: false`) on the 3.3 V MCU header, the separate 5 V fallback header, and the printed 27.195 MHz loop antenna is an intentional design choice because those features use explicit functional silkscreen labels instead.
  - **Why:** Assembly and debug need to identify each part, module, and mounting hole on the finished board, while omitting redundant reference designators on the functionally labeled pin headers and non-placed printed loop keeps silkscreen uncluttered.
- [ ] **Header and jumper pin-label alignment (A, B)** — Silkscreen labels align with the physical pins they name on the MCU 3.3 V header, the separate 5 V input header, and the solder jumpers, and both pin headers intentionally hide their reference-designator labels (`visible: false`) in favor of explicit per-pin functional labels. Check those labels against the PCB.
  - **Why:** A misaligned power label can put 5 V on the wrong pin; hiding header reference designators is intentional so per-pin power and signal legends stay unambiguous.
- [ ] **Printed 27.195 MHz loop antenna and printed copper features (A, B)** — The printed loop antenna intentionally hides its reference-designator silkscreen label (`visible: false`, by design) and carries functional/branding silkscreen art inside the loop, while test pads, solder jumpers, and the external wire-antenna pad retain legible silkscreen labels clear of exposed copper.
  - **Check:** Inspect `F.Silkscreen` and Gerbers to verify the printed loop hides its reference-designator label (`visible: false`), and verify jumper, test-pad, and wire-pad silkscreen identifiers remain legible and clear of pads and solder-mask openings.
  - **Criteria:** `pass` if the loop is absent from BOM and CPL, hides its reference-designator silkscreen label (`visible: false`), and all jumper/test-pad/wire-pad legends are legible and clear of exposed copper; `fix` if the printed loop prints a reference designator or any bare-copper legend overlaps copper.
  - **Why:** Reference-designator silkscreen on a non-placed printed antenna confuses assembly and inspection, whereas functional markings aid bench tuning.
- [ ] **PCB art, logos, and non-label markings (A, B)** — Confirm any required markings are present (and clear of pads), or confirm their absence.
  - **Why:** Prevents unexpected art from covering pads or required identification markings from being omitted.
