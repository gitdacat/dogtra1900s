---
name: jlc-production-review
description: Check capture-board BOM and CPL files, and review fabricator production files against the submitted Gerbers when those files exist. Use when checking BOM/CPL consistency, comparing a factory CAM package with the files that were sent, or reviewing parts-placement confirmation. Do not confirm production, send messages, or change the design.
---

# Fabrication file and production-file review

Adapted from the `jlc-production-review` skill. This copy keeps the BOM/CPL consistency check and the production-file review procedure. It drops Gmail, browser-automation, and CAM raster scripts that need extra packages.

## This repository

- Read `AGENTS.md`, `hardware/README.md`, and `hardware/parts.md` first.
- Check one variant at a time.
- Committed BOM columns are `Comment,Designator,Footprint,LCSC,Qty,DNP`.
- Committed CPL columns are `Ref,Val,Package,PosX,PosY,Rot,Side`, in millimetres, with DNP parts excluded.
- DNP rows stay on the BOM and must not appear on the CPL.
- Do not download fabricator files, confirm production, confirm placement, send messages, or change hardware files unless the current task asks for that and any required approval is given.
- Do not treat a clean comparison as approval to manufacture.
- PCBWay production packages may use different file names from JLCPCB. Identify the submitted package and the factory-modified package before comparing.

## BOM and CPL check

```sh
python3 -I .agents/skills/jlc-production-review/scripts/check_bom_cpl.py \
  --bom hardware/variant-a-455/fab/dogtra-rx-a455-BOM.csv \
  --cpl hardware/variant-a-455/fab/dogtra-rx-a455-CPL.csv
```

The script accepts this repository's BOM/CPL headers and the common JLCPCB upload headers. Exit code 0 is `PASS`, 1 is `WARNING`, and 2 is `INCOMPLETE` or `ERROR`.

The check covers designator sets, duplicate designators, LCSC number shape, numeric placement, and side. It does not check rotation polarity, stock, or Gerber agreement.

## Production-file review

Use this only after an order exists and factory files are available.

1. Use the files that were actually submitted, not a newer working tree.
2. Record a SHA-256 of the factory archive.
3. Confirm the factory received that submitted package.
4. Compare copper, drill, mask, silk, and outline layers against the submitted Gerbers. Prefer visual inspection in a Gerber viewer plus `kicad-cli` when a layer export is needed. Do not install extra CAM packages unless a later task approves them.
5. Classify each difference as expected CAM handling, a question for the fabricator, or a design error.
6. For assembly placement, check designator, LCSC or MPN, position, rotation, pin 1, and polarity against the submitted CPL and assembly notes.
7. Write the findings and stop. Confirmation and any message to the fabricator wait for approval.

## Stop conditions

- Missing submitted files or factory files: stop and report the gap.
- A suspicious missing hole, swapped layer, or polarity error: stop with a question list.
- A request to click Confirm Production or Confirm Parts Placement: stop.
