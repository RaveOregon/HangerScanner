# Final rule check on run 8

Entry: server run 8, job `1a8493a12d304b4f98e5906ed45f7649`. Files: `prototype/outputs/server_b787_run8/`.
Brief: `data/official/` holds only the STL files, `sample-bom.pdf` and `scan.ply`. It has no brief text. Rule text is `docs/homework/requirements.md`, as in `compliance_reaudit_v3.md`.

## Run 8 numbers used in every doc

| Item | Value | Source |
|---|---|---|
| Qualifying | yes, exit 0, 0 unplanned contacts (10 planned), 0 truth flags | `acceptance.json`, `job.json` |
| Crane views | 672 flown | `docs/design/server_b787_run.md` |
| Coverage | 16.55% at 3 mm, 20.56% at 100 mm | `score.json` |
| Mission time | 82.7 min = 4,960 s (path 2,258 + sweep and probe 2,402 + serial 300) | `server_b787_run.md` |
| Server wall time | 129.7 min (7,784.6 s) | `job.json` |
| Peak RAM | 5,722 MB = 5.59 GiB (process peak working set) | `score.json` |
| cloud.ply | 949,010,000 bytes on the VM, not downloaded. 67,786,418 scored points | `server_file_sizes.txt` |

One mismatch to know: `run_log.json` says `total_time_s` 4,986 s (83.1 min). The 82.7 min is from the server report. The docs use 82.7 and show its parts.

## Live checks done now

| Check | Result |
|---|---|
| GET `http://34.122.83.14/` (one GET, no upload) | 200, text/html, 4,651 bytes, title "Small runner" |
| `prototype/tests/test_truth_independence.py` (one process, 4 GB free) | 3 passed in 6.9 s |
| Sensor count | `medium_h.json` has 13 sensors, 14 with the tracker target. The limit is 20. |
| BOM total (`bom_h_draft.md`) | $366,238 to $596,300 without compute. $376,238 to $622,300 with compute. |
| BOM PDF | rebuilt with `build_bom_pdf.py`: 10 pages, 34,989 bytes. Not read by eye (owner step). |
| Screenshot | taken with the installed headless Edge: `docs/submission/demo_shots/run8_viewer.png`, data `run8.json`. Shows the run 8 heatmap, 16.6% and 20.5% in the panel. |

## Rule table

| Rule | Verdict | Evidence |
|---|---|---|
| R1 Real hardware | partly | All products are candidates (`bom_h_draft.md`, `sensor_models.json`). Camera is provisional. |
| R2 Real specs | partly | `sensor_config_audit.md`. A few values are [E]. |
| R3 Real batteries | partly | `prototype/battery.py` and `battery_report.json` in run 8. The model is not validated. |
| R4 At most 20 sensors | pass | 13 sensors, 14 with the target (config count above). No generated count report. |
| R5 Any platform | pass | No constraint. |
| R6 Same sim behind link and repo | partly | Run 8 ran on the live link (GET 200, job done in 129.7 min). The repo is not pushed. |
| R7 No STL shortcuts | partly | `test_truth_independence.py` 3 passed. `test_boundaries.py` cannot prove runtime independence. |
| R8 No truth poses | partly | Pose is simulated noise, not a measured pose. Stitching uses estimated poses. |
| R9 One world frame | partly | Registration was on in run 8 (18,675 blocks, 4 failed). Overlap error measured on run 8's cloud, ground vs crane, sidecar script: median 1.52 mm, RMS 1.84 mm, p95 3.00 mm, max 6.03 mm over 58,825 points (`docs/design/server_b787_run9.md`). Not the repo scorer. |
| R10 Autonomous, no per-object tuning | partly | 787 run 8 qualifies. Three other shapes ran (`three_stl_proof.json`). |
| R11 Do not touch object | partly | 0 unplanned contacts, min head clearance 0.478 m. The audit is sampled. Crane arm and cable sway are not modeled. |
| R12 Code review | partly | README, LICENSE, THIRD_PARTY, provenance exist. No public repo yet. |
| R13 Prices | partly | BOM and PDF have prices and sources. [HC] and [E] tags remain. |
| R14 AI tools | pass | Listed in `docs/provenance.md` and in the write-up (the TODO is gone). The owner confirms it is complete. |
| R15 Open services | pass | No constraint. |
| R16 Show real system | partly | Viewer works on run 8. Most sensor models are proxies. |
| R17 Collisions | partly | `collision_log.json` for run 8: 0 unplanned, 10 planned. Sampled. |

Count: 3 pass, 14 partly, 0 fail. No rule failed on evidence. "Partly" means the evidence exists and has a stated gap.

## Deliverables (from `submission_packet.md`)

| ID | Deliverable | State |
|---|---|---|
| D1 | BOM PDF | built, 10 pages. Eye check is the owner's. |
| D2 | Write-up at end of PDF | done: cites run 8, limits paragraph added. |
| D3 | Sensor config | `sensor_config_draft.json`. Must be in the public repo. |
| D4 | GitHub repo | missing. No remote, nothing pushed. |
| D5 | Shareable link | live, GET 200. Run 8 completed on it. |
| D6 | Demo video | missing. Script only. Beat 7 cites run 8. |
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
| `docs/interview-brief.md` (opening, intro, "Reviewed H run", time table, closing) | NO-GO, four 37-47 / 170 / 170-174 min rows, "1.39 h" | run 8 opening and close, one measured 82.7 min row, older run labelled |

Left as is on purpose, because they are labelled older, estimate or not qualifying: the 60.6% / 75.2% and 26.1 h rows in `demo_script.md`, `submission_packet.md` section 4 and `interview-brief.md`. Also the historical files `compliance_reaudit*.md`, `writeup_changes.md`, `writeup_factcheck.md` and `fill_numbers.md`.
No `[[787_QUALIFYING: ...]]` placeholder is left. No doc claims crane TLS or corner cameras as part of the entry. They appear only as future work.

## Limits paragraph

Added to `writeup_draft.md` section 6 and `README.md` section 8. It covers the crane reach (x -9.5 m, 548 m2, about 26%), 250 unroutable views, 789 m2 missed in reach, the low ground band (9.7% covered, 354 m2), and links to `crane_tls_v2.md`, `corner_search.md`, `run9_coverage_fix.md`, `run9_probe_nn.md`.

## Left for the owner

1. Push to GitHub (public repo). Nothing is pushed. Add the sensor config copy.
2. License: `LICENSE` exists. Confirm the choice. Keep `data/official/` out of the public repo (it is in `.gitignore`).
3. Read the BOM PDF by eye (10 pages, page 2 and the limits paragraph on page 10).
4. Download `cloud.ply` (949 MB) from the VM if you want a local copy. Its size is the server file size.
5. Demo video (optional). The screenshot is done.
6. Submit by Sun 2:20 PM EST.
7. Tear down the VM `hangar-small` after judging.

Overlap error was added from `docs/design/server_b787_run9.md` (commit 804ea02) in a later pass. Not done: the PDF text was not checked by a text extractor (no pypdf here).
