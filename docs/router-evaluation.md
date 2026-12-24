# PCB router evaluation

Evaluation of open-source PCB routers for `hardware/tools/modular_pcb.py route-unlocked` on one capture-board variant. The default router is unchanged.

## Scope

Specctra DSN does not carry KiCad copper-pour connectivity rules, which is why `route-unlocked` still stitches GND pours after SES import. The measurements below use a full unlocked rip-up of variant A: every unlocked track and via was removed, locked RF copper was kept, and each router had to reconnect the open non-RF nets around those locked traces and the 4-layer ground pours. That start state is a harder whole-board unlocked reroute than a localized module edit.

This evaluation asks whether another open-source router handles that unlocked reroute better than Freerouting 2.6+. Circuit topology, part values, locked RF copper, and `modular_pcb.py` were left unchanged.

## Method

- Board: variant A (`hardware/variant-a-455/`), KiCad 10.0.9.
- Start state: the committed board with all 303 locked RF items kept and 712 unlocked tracks/vias removed. After that rip-up the board had 0 DRC violations, 131 unconnected items (31 on GND), and 0 GND vias.
- Specctra routers consumed the same KiCad DSN export. Native routers consumed the ripped `.kicad_pcb` plus its `.kicad_pro`.
- Locked RF copper was compared by net, layer, endpoints, width, drill, and lock flag against the ripped start state.
- DRC used `kicad-cli pcb drc --severity-all` against the original project rules, after a zone refill. `--refill-zones` was not used to hide unfilled copper; fills were written before the check.
- Specctra results were measured twice: immediately after SES import, and again after the post-SES path used by `route-unlocked` at the time of the runs (width clamp, dangling-stub removal, GND stitch, zone fill).
- Runtime is wall-clock on a 4-core Linux machine. Freerouting used `-mp 20 -mt 3`, matching `route-unlocked`.
- The committed variant A board is the reference: 0 DRC violations, 0 unconnected items, 135 GND vias.

Public 2-layer benchmarks were used only to choose candidates. They were not treated as results for this board.

## Candidates

| Router | Version | Input | Role in this evaluation |
| --- | --- | --- | --- |
| Freerouting | 2.6.0 CLI | Specctra DSN/SES | Current default baseline |
| fastroute | 0.2.0 | Specctra DSN/SES | Freerouting-compatible Specctra router |
| fab_router | main, 2026-12-24 | Specctra DSN/SES | Specctra router with a DRC-clean invariant |
| Tracewright | 0.1.1 | Specctra DSN/SES and native `.kicad_pcb` | Drop-in Specctra CLI plus native KiCad route |
| TraceMaker | 0.12.1 | Native `.kicad_pcb` | Native KiCad router; inner layers kept as planes |
| KiCadRoutingTools | 0.24.19 | Native `.kicad_pcb` | Native KiCad router; locked copper treated as immutable |
| Trouting | 0.5.2 | Native `.kicad_pcb` | Native KiCad router with pour stitching |
| pcb-route | source only | Specctra DSN/SES | Not run: needs Mojo 1.1 and has no release binary |

## Results

Times are router wall-clock only. DRC and unconnected counts are KiCad checks against the original variant A rules.

| Router | Mode | Time (s) | Locked RF preserved | GND vias | DRC | Unconnected | After current post-process |
| --- | --- | ---: | --- | ---: | ---: | ---: | --- |
| Freerouting 2.6.0 | Specctra | 159.5 | yes | 33 | 2 | 1 | 2 DRC, 1 unconnected, 90 GND vias |
| fastroute 0.2.0 | Specctra | 15.7 | yes | 0 | 0 | 28 | 0 DRC, 1 unconnected, 68 GND vias |
| fab_router | Specctra | 25.6 | yes | 0 | 0 | 28 | 0 DRC, 5 unconnected, 70 GND vias |
| Tracewright 0.1.1 | Specctra | 0.0 | — | — | — | — | DSN parse panic; no SES written |
| Tracewright 0.1.1 | Native | 65.8 | yes | 38 | 0 | 0 | not required |
| TraceMaker 0.12.1 | Native, 600 s cap | 610.5 | yes | 29 | 0 | 7 | not applied |
| KiCadRoutingTools 0.24.19 | Native, default fab-tier | 59.7 | yes | 9 | 9 | 0 | not applied |
| KiCadRoutingTools 0.24.19 | Native, strict sizes | 62.5 | yes | 6 | 0 | 0 | not required |
| Trouting 0.5.2 | Native | 336.5 | yes | 79 | 0 | 0 | not required |

Notes on the failing or incomplete runs:

- Freerouting 2.6.0 finished with 0 unrouted items in its own log and 2 clearance violations. After SES import, KiCad reported two 0.12 mm tracks against the 0.15 mm minimum. The current width clamp removed those width errors and left two 0.1445 mm clearance errors on `FSK_SEL` beside U5 pad 5. The remaining unconnected item was a GND pour island.
- fastroute and fab_router left GND pads and pour islands unstitched. The current post-process closed most of those opens. fastroute still left one F.Cu GND island open. fab_router still left 5 unconnected items, 3 of them on GND.
- Tracewright 0.1.1 panicked while reading KiCad's DSN (`range start index 1 out of range for slice of length 0`). The native path completed 128/128 connections.
- TraceMaker left `+3V3` at JP1 and `GND` at Y1.2 unrouted after both a 180 s run and a 600 s run. KiCad DRC after refill reported 0 violations and 7 unconnected items on the 600 s board.
- KiCadRoutingTools with `--fab-tier auto` connected every net, then wrote a lower via diameter and hole minimum into the output `.kicad_pro`. Against the original rules the board had 5 via-diameter errors and 4 hole-size errors. The strict run (`--fab-tier standard --escalation off --strict-sizes --no-fix-drc-settings`) kept the original minima and finished with 0 DRC violations and 0 unconnected items. That run still placed vias in SMD pads.
- Trouting needed the board's inner layer names `GND` and `GND2`. With `--keep-tracks --plane-layers GND,GND2 --plane-cost 1000` it finished with 0 DRC violations and 0 unconnected items.

Every completed run preserved all 303 locked RF items. No completed run placed signal tracks on the inner ground layers.

## Ground-pour connectivity

The ripped start board had 65 SMD GND pads, 3 PTH GND pads, and no GND vias. Inner `GND` and `GND2` fills stayed one island each on every completed run.

Specctra routers did not restore pour connectivity by themselves, except Freerouting, which placed 33 GND vias and still left 1 GND open. The current stitch pass is still required after Freerouting, fastroute, and fab_router, and even then those three Specctra runs did not match the committed board's 0 unconnected count.

Tracewright, KiCadRoutingTools, and Trouting connected GND through the existing pours without that stitch pass. KiCadRoutingTools used the fewest GND vias (6) because it treated the pours as the GND conductor. Trouting placed 79 GND vias. The committed board has 135 GND vias.

## Conclusion

On this variant A reroute, Tracewright native, KiCadRoutingTools with strict sizes, and Trouting produced boards with 0 DRC violations and 0 unconnected items while preserving locked RF copper. Freerouting 2.6.0 plus the current post-SES path did not.

Freerouting 2.6+ stays the default `route-unlocked` router. The current CLI is a Specctra DSN/SES path with locked-RF checks, a wall-clock timeout, and post-SES GND stitching. The routers that finished clean on this board need a native KiCad integration, and two of them need extra guards: Tracewright's Specctra mode crashed on this DSN, and KiCadRoutingTools' default fab-tier run rewrote the project minima. One variant and one ripped start state are not enough to replace the default router. A later tooling change can adopt a native router if that integration is scoped on its own.

`modular_pcb.py` is unchanged. `--dsn-only` / `--import-ses` remain the way to try another Specctra router without changing the default.
