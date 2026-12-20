# Final rule check on run 9b

Entry: run 9b (config `medium_h_tls.json`, ran on its own 16 GB VM, not the public link). Files: `prototype/outputs/server_b787_run9b/`. Earlier runs: run 8 (job `1a8493a12d304b4f98e5906ed45f7649`, cameras only) and 6b. The change table near the end is from the run 8 fill; the run 9b changes are in `docs/design/run9b_fill.md`.
Brief: `data/official/` holds only the STL files, `sample-bom.pdf` and `scan.ply`. It has no brief text. Rule text is `docs/homework/requirements.md`, as in `compliance_reaudit_v3.md`.

## Run 9b numbers used in every doc (run 8 in brackets)

| Item | Value | Source |
|---|---|---|
| Qualifying | yes, exit 0, 0 unplanned contacts (10 planned), 0 truth flags | `acceptance.json`, `collision_log.json` |
| Crane views | 672 flown | `docs/design/server_b787_run.md` |
| Coverage | 43.45% at 3 mm, 81.51% at 100 mm [run 8: 16.55%, 20.56%]. Down-facing 49.6% / 92.2%, up-facing 24.2% / 57.6% | `score.json` |
| Mission time | 89.1 min = 5,347 s (path 2,258 + sweep and probe 2,402 + serial 300 + replan 19 + ground scanner stops 368) [run 8: 4,986 s = 83.1 min by the same sum] | `run_log.json` `total_time_s` |
| Wall time | 106.2 min (4-vCPU, 16 GB VM; container start to exit) [run 8: 129.7 min on the link] | VM container timestamps |
| Peak RAM | 5,810 MB = 5.67 GiB (process peak working set) [run 8: 5.59 GiB] | `score.json` |
| cloud.ply | 1,593,089,647 bytes on the VM, not downloaded. 113,792,107 scored points [run 8: 949,010,000 bytes, 67,786,418 points] | `server_file_sizes.txt` |

Run 8 note: `run_log.json` said `total_time_s` 4,986 s (83.1 min); the older docs used 82.7 min (4,960 s, without the 26.8 s replan). The docs now use the `total_time_s` of run 9b, 5,347 s, and show its parts.

## Live checks done now

| Check | Result |
|---|---|
| GET `http://34.122.83.14/` (one GET, no upload) | 200, text/html, 4,651 bytes, title "Small runner" |
| `prototype/tests/test_truth_independence.py` (one process, 4 GB free) | 3 passed in 6.9 s |
| Sensor count | `medium_h.json` has 13 sensors, 14 with the tracker target. Run 9b adds 2 RTC360 on ground carriers (counted by hand, not in the fleet config): 15, or 16 with the target. The limit is 20. |
| BOM total (`bom_h_draft.md`) | $442,784 to $746,300 without compute. $452,784 to $772,300 with compute (adds 2 RTC360: $76,546 to $150,000). |
| BOM PDF | rebuilt with `build_bom_pdf.py` from the run 9b text. Not read by eye (owner step). |
| Screenshot | none for run 9b. `docs/submission/demo_shots/run8_viewer.png` shows the run 8 heatmap (16.6% and 20.5%). |

## Rule table

| Rule | Verdict | Evidence |
|---|---|---|
| R1 Real hardware | partly | All products are candidates (`bom_h_draft.md`, `sensor_models.json`). Camera is provisional. |
| R2 Real specs | partly | `sensor_config_audit.md`. A few values are [E]. |
| R3 Real batteries | partly | `prototype/battery.py` and `battery_report.json` in run 9b. The model is not validated. |
| R4 At most 20 sensors | pass | 15 sensors, 16 with the target (13 in the config plus 2 RTC360 counted by hand). No generated count report. |
| R5 Any platform | pass | No constraint. |
| R6 Same sim behind link and repo | partly | Run 8 ran on the live link (GET 200, job done in 129.7 min). Run 9b ran on a separate VM with the same container code and `medium_h_tls.json`; the link default config is still `medium_h.json`. The repo is not pushed. |
| R7 No STL shortcuts | partly | `test_truth_independence.py` 3 passed. `test_boundaries.py` cannot prove runtime independence. |
| R8 No truth poses | partly | Pose is simulated noise, not a measured pose. Stitching uses estimated poses. |
| R9 One world frame | partly | Registration was on for the camera scans in run 9b (18,675 blocks, 4 failed); scanner blocks use their estimated station pose. Overlap error measured on run 8's cloud (same camera scans, not re-measured on 9b), ground vs crane, sidecar script: median 1.52 mm, RMS 1.84 mm, p95 3.00 mm, max 6.03 mm over 58,825 points (`docs/design/server_b787_run9.md`). Not the repo scorer. |
| R10 Autonomous, no per-object tuning | partly | 787 run 9b qualifies. Three other shapes ran (`three_stl_proof.json`). |
| R11 Do not touch object | partly | 0 unplanned contacts, min head clearance 0.478 m. The audit is sampled and covers the camera path, not the 9 ground scanner stops. Crane arm and cable sway are not modeled. |
| R12 Code review | partly | README, LICENSE, THIRD_PARTY, provenance exist. No public repo yet. |
| R13 Prices | partly | BOM and PDF have prices and sources. [HC] and [E] tags remain. |
| R14 AI tools | pass | Listed in `docs/provenance.md` and in the write-up (the TODO is gone). The owner confirms it is complete. |
| R15 Open services | pass | No constraint. |
| R16 Show real system | partly | Viewer works on run 8 (not re-checked on 9b). Most sensor models are proxies. |
| R17 Collisions | partly | `collision_log.json` for run 9b: 0 unplanned, 10 planned. Sampled; ground scanner stops not audited. |

Count: 3 pass, 14 partly, 0 fail. No rule failed on evidence. "Partly" means the evidence exists and has a stated gap.

## Deliverables (from `submission_packet.md`)

| ID | Deliverable | State |
|---|---|---|
| D1 | BOM PDF | built, 10 pages. Eye check is the owner's. |
| D2 | Write-up at end of PDF | done: cites run 9b, limits paragraph updated. |
| D3 | Sensor config | `sensor_config_draft.json`. Must be in the public repo. |
| D4 | GitHub repo | missing. No remote, nothing pushed. |
| D5 | Shareable link | live, GET 200. Run 8 completed on it. Run 9b did not (own VM); the link config still needs `medium_h_tls.json`. |
| D6 | Demo video | missing. Script only. Beat 7 cites run 9b. |
| D7 | Submission form | owner. |

## Edits (file: old -> new)

| File | Old | New |
|---|---|---|
| `docs/submission/bom_h_draft.md` (sensor row, "World pose") | "about 37-47 min against about 170 min stop-and-go (estimate)" | "run 8 mission time 82.7 min, measured in the server run, continuous mode" |
| `docs/submission/bom_h_draft.md` (assumptions) | "performance (coverage, time) is not measured. ... 37 to 47 minutes is arithmetic only" | measured in simulation in run 8: 16.55%, 20.56%, 82.7 min |
| `docs/submission/bom_h_draft.pdf` | page 2 said "37-47 min (estimate)" | rebuilt, says 82.7 min (measured, run 8) |
| `docs/submission/writeup_draft.md` (header, line 4) | "Layout H on the 787 is NO-GO" | run 8 is the entry, with its numbers, limits pointer |
| `writeup_draft.md` (coverage planner, capture mode, clearance, separation) | old H run views, 37-47 min / 170 min / 26.1 h, 0.309 m, 0.999 m | run 8: 3,636 planned views, 82.7 min, 0 unplanned, 0.478 m, 0.48 m |
| `writeup_draft.md` (registration, floor crop) | "off in the reviewed H run", 87,329,345 points removed | on in run 8 (18,675 blocks, 4 failed). 0 floor-contact samples |
| `writeup_draft.md` (tracker note, truth boundary, assumptions) | 37-47 / 170 min estimates, saved H run as the run | older stop-and-go run named as older. Run 8 passed the qualification check |
| `writeup_draft.md` ("787 evidence") | 60.6% / 75.2% as 787 evidence | labelled "older saved run (not the entry)" |
| `writeup_draft.md` (run 8 paragraph) | "1.39 h (83 min) ... path 2258 s" | 82.7 min with its three parts, PLY size, plus a new **Limits** paragraph and four future-work links |
| `writeup_draft.md` (totals) | $350k-$583k, $360k-$609k | $366k-$596k, $376k-$622k (match the BOM) |
| `README.md` section 8 (5 bullets) | NO-GO, 26.1 h, 37-47 / 170 min, "registration was off", sampled-only checks | run 8 is the entry, limits and future-work links, 82.7 min, registration on, run 8 audit |
| `README.md` (intro, run time) | "No mission was run", "[TODO: add measured wall time and peak RAM.]" | run 8 numbers: 129.7 min, 5.59 GiB |
| `docs/submission/submission_packet.md` (decision, D2, D5, D6, collision row, step 4, section 4) | NO-GO, "ready for a cube", "missing for reviewed H", "Evidence required before replacing" | run 8 is the entry. Collision log present. Section 4 is "Older saved H run (not the entry)". Modeled-time row says 82.7 min |
| `submission_packet.md` (screenshot row) | "none captured for run 8" | `demo_shots/run8_viewer.png` |
| `docs/submission/demo_script.md` (status, beat 7, mission time, closing line, limits, totals, screenshot) | NO-GO, "37-47 minutes ... 170 minutes", "1.39 h", $350k-$583k, "Registration was off" | run 8 wording, 82.7 min, $366k-$596k, registration on, screenshot path |

Left as is on purpose, because they are labelled older, estimate or not qualifying: the 60.6% / 75.2% and 26.1 h rows in `demo_script.md` and `submission_packet.md` section 4. Also the historical files `compliance_reaudit*.md`, `writeup_changes.md`, `writeup_factcheck.md` and `fill_numbers.md`.
No `[[787_QUALIFYING: ...]]` placeholder is left. No doc claims crane TLS or corner cameras as part of the entry. They appear only as future work.

## Limits paragraph

Added to `writeup_draft.md` section 6 and `README.md` section 8. It covers the crane reach (x -9.5 m, 548 m2, about 26%; the scanner covers it at 83.3% at 100 mm in run 9b), 250 unroutable views, the weakest regions (htail_upper, fin, wing_upper), the unaudited ground scanner stops, the open organizer question on scanner points in the scored cloud, and links to `crane_tls_v2.md`, `corner_search.md`, `run9_coverage_fix.md`, `run9_probe_nn.md`.

## Left for the owner

1. Push to GitHub (public repo). Nothing is pushed. Add the sensor config copy.
2. License: `LICENSE` exists. Confirm the choice. Keep `data/official/` out of the public repo (it is in `.gitignore`).
3. Read the BOM PDF by eye (10 pages, page 2 and the limits paragraph on page 10).
4. Download `cloud.ply` (1.59 GB) from the run 9b VM if you want a local copy. Its size is the file size on the VM disk. Decide the link config (`medium_h_tls.json`) before judging.
5. Demo video (optional). The screenshot is done.
6. Submit by Sun 2:20 PM EST.
7. Tear down the VM `hangar-small` after judging.

Overlap error was added from `docs/design/server_b787_run9.md` (commit 804ea02) in a later pass. Not done: the PDF text was not checked by a text extractor (no pypdf here).
