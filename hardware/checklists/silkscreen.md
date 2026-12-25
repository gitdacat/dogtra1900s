# Silkscreen and PCB art

See [`README.md`](README.md) for completion order, shared notes, related documents, and skill pointers. Where a check is a judgment rather than a numeric rule, record pass, fix, or accept-risk against the stated goal.

- [ ] Silkscreen is on one side of the board only. Current bottom-legend Gerbers (`variant-*/fab/*-B_Silkscreen.gbo`) contain no drawn features. Goal: a second silk side adds cost and is unused if all parts are on top.
- [ ] Module reference designators are visible, legible, and cleanly placed on `F.Silkscreen`. Module boundaries or groupings are marked. `H1`–`H4` references currently sit on `F.Fab`. Goal: assembly and debug need to identify each part and module on the finished board.
- [ ] Header and jumper silkscreen labels align with the physical pins they name. On A, B, and C, `J102` is at y = 46 mm with 2.54 mm pitch, while the `5V` and `GND` labels are at y = 43.2 mm and y = 51.2 mm. Goal: a misaligned power label can put 5 V on the wrong pin.
- [ ] `AE301` is a printed copper loop, excluded from BOM and CPL. Confirm whether the `AE301` silkscreen reference is removed, and whether the `27MHz LOOP` text stays. Goal: a BOM-excluded copper feature should not look like a placed part, while the loop still needs a readable identity if the reference is removed.
- [ ] Any required PCB art, logos, or non-label markings are present, or their absence is confirmed. Goal: unexpected art can cover pads or be omitted when it was required for identification.
