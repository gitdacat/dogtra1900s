# Silkscreen and PCB art

See [`INDEX.md`](INDEX.md) for completion order, shared notes, related documents, and skill pointers. Where a check is a judgment rather than a numeric rule, record pass, fix, or accept-risk against the stated goal.

- [ ] Silkscreen is on one side of the board only. Inspect the bottom-legend Gerbers and confirm they contain no drawn features. Goal: a second silk side adds cost and is unused if all parts are on top.
- [ ] Module reference labels are visible, legible, and cleanly placed on `F.Silkscreen`. Module boundaries or groupings are marked. Confirm mounting-hole labels are on a fabrication or silkscreen layer that assembly and debug can read. Goal: assembly and debug need to identify each part and module on the finished board.
- [ ] Header and jumper silkscreen labels align with the physical pins they name. Check the MCU 3.3 V header, the separate 5 V input header, and the solder jumpers on A, B, and C against the PCB. Goal: a misaligned power label can put 5 V on the wrong pin.
- [ ] The printed 27.195 MHz loop antenna is excluded from BOM and CPL. Confirm whether its silkscreen reference is removed, and whether the loop identity text stays. Goal: a BOM-excluded copper feature should not look like a placed part, while the loop still needs a readable identity if the reference is removed.
- [ ] Any required PCB art, logos, or non-label markings are present, or their absence is confirmed. Goal: unexpected art can cover pads or be omitted when it was required for identification.
