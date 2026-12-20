# Run 9b fill (replaces run 8)

Run 9b: full 787, config `medium_h_tls.json`, qualifying (exit 0, `acceptance.json` QUALIFYING, 0 unplanned contacts). Files: `prototype/outputs/server_b787_run9b/`. It ran on its own 4-vCPU, 16 GB VM, not on the public link, so there is no `job.json`.

## How it was filled

- `fill_submission.py` only replaces placeholders, and the docs hold run 8 values, so each value was swapped by hand. The values come from the script's own `load_run` and `compute` on the run 8 and run 9b folders (one Python process, stdlib only).
- `check_qualifies` on 9b returned one reason: `job.json missing: exit code not verifiable`. Exit 0 was read from the container (`docker inspect`, exit 0) and `acceptance.json` says qualifying. No other reason.
- Hand values: PLY size 1,593,089,647 bytes (VM disk, `ply_size.json` added to the run folder, which is not tracked), wall time 106.2 min (container start 14:22:04 UTC, exit 16:08:14 UTC), up/down split from `score.json`, aft-of-beams and region numbers from `heatmap.json` (same 200,000 samples as run 8).
- `docs/submission/build_bom_pdf.py` rebuilt `bom_h_draft.pdf` (11 pages now, was 10). The PDF text was not extracted or read by eye.
- Mission time: `total_time_s` 5,346.6 s = 89.1 min = path 2,257.6 + sweep and probe 2,401.8 + serial 300 + replan 19.3 + ground scanner stops 367.9. Run 8 by the same sum: 4,986 s (83.1 min). The older docs used 82.7 min (4,960 s, no replan term); the "82.7" strings are gone from the entry docs.
- Camera plan identical to run 8 (same `plan_digest`, 3,636 raw views, 3,105 in routing, 2,853 routed, 672 crane, 250 unroutable, min clearance 0.478 m, min separation 0.48 m, 10 planned contacts). Those values were left as they were.

## Values changed (old = run 8, new = run 9b)

| Value | Old | New | Files |
|---|---|---|---|
| coverage 3 mm / 100 mm | 16.55% / 20.56% | 43.45% / 81.51% | README, writeup, demo_script, submission_packet, final_rule_check, bom_h_draft |
| down-facing 3 mm / 100 mm | 2.7% / 5.9% (not in docs) | 49.6% / 92.2% | README, writeup, demo_script, final_rule_check |
| up-facing 3 mm / 100 mm | 22.7% / 28.3% (not in docs) | 24.2% / 57.6% | same |
| point-to-mesh RMS | 0.68 mm | 0.99 mm | README, writeup, submission_packet |
| sample-to-cloud RMS | 19.13 mm | 16.52 mm | writeup, submission_packet |
| floor-excluded coverage | 16.55% / 20.56% | 43.45% / 81.51% (0 floor-contact samples) | writeup, submission_packet |
| mission time | 82.7 min, 4,960 s (1.39 h in the glossary) | 89.1 min, 5,347 s (1.49 h) | README, writeup (x3), demo_script (x3), submission_packet (x2), final_rule_check, bom_h_draft (x2) |
| wall time | 129.7 min (hosted link) | 106.2 min (own VM) | README, writeup, demo_script (x2), submission_packet (x4), final_rule_check |
| peak RAM | 5.59 GiB (5,722 MB) | 5.67 GiB (5,810 MB) | README, writeup, submission_packet, final_rule_check |
| PLY size / points | 949,010,000 B / 67,786,418 | 1,593,089,647 B / 113,792,107 | writeup, submission_packet (x2), final_rule_check |
| run folder | `server_b787_run8` | `server_b787_run9b` | demo_script, submission_packet, final_rule_check |
| entry name | "server run 8", job 1a8493a1... | "run 9b", no job id | all six docs |
| registration | on, 18,675 blocks, 4 failed | same camera numbers, now "for the camera scans"; scanner blocks not registered | README, writeup, demo_script, submission_packet, final_rule_check |
| unplanned contacts | 0 (10 planned) full path | 0 (10 planned) camera path; ground scanner stops not audited | README, writeup, submission_packet, final_rule_check |
| overlap error | measured on run 8 | unchanged numbers, now labelled run 8's cloud, not re-measured on 9b | writeup, submission_packet, final_rule_check |
| screenshot | `run8_viewer.png` | none for 9b; run 8 file named as run 8's | demo_script, submission_packet, final_rule_check |
| aft of x = -9.5 m (548 m2) | 0.4% covered | 36.3% at 3 mm, 83.3% at 100 mm (scanner only) | writeup limits, README, demo_script |
| weakest regions (limits) | ground band 9.7%, 789 m2 in reach | htail_upper 0.9% / 22.7%, fin 22.9% (3 mm), wing_upper 55.0% (100 mm) | README, writeup |
| sensor count | 13 (14 with target) | 15 (16 with target) | README, writeup, bom_h_draft, final_rule_check |
| RTC360 count | 1 | 3 (search + 2 on ground carriers) | README, writeup, bom_h_draft |
| BOM sensor subtotal | 254,338 / 390,400 | 330,884 / 540,400 | bom_h_draft |
| BOM total, no compute | 366,238 / 596,300 | 442,784 / 746,300 | bom_h_draft, writeup, demo_script, final_rule_check |
| BOM total, with compute | 376,238 / 622,300 | 452,784 / 772,300 | bom_h_draft, writeup, final_rule_check |
| ground scanner BOM line (new) | none | 2 x RTC360, 38,273 / 75,000 each, 76,546 / 150,000 | bom_h_draft |
| demo_script totals line | $350k to $583k (older value) | $443k to $746k | demo_script |

Wording changes: the entry docs now say the laser scanner points go into the cloud and do most of the 3 mm work, the cameras fill gaps, and crane reach aft of the roof beams is the open limit (only the scanner covers that part). Runs 8 and 6b appear as earlier runs. The limits paragraph lists the unaudited ground scanner stops and the open organizer question on scanner points in the scored cloud. The final_rule_check change table from the run 8 pass was left as history.

## Gaps and risks left

- The BOM PDF text was not checked by an extractor or by eye. It is 11 pages.
- No run 9b screenshot. Overlap error was not re-measured on 9b (cheap only with the 1.6 GB cloud on this PC; skipped).
- The public link still serves `medium_h.json` (no scanner points in the cloud). The link needs `medium_h_tls.json` before judging if a run on the link is wanted. Not touched here.
- `prototype/config` and the run 9a / 9c docs were not touched.
- RTC360 lift columns and mounts are not priced; that line is marked [E] in the BOM.
- The old text in `docs/design/tls_in_cloud.md` said wall time 2 h 0 min and 1.7 GB; corrected to 106.2 min and 5.67 GiB in the same commit.
- Left as before on purpose: the 60.6% / 75.2% non-qualifying older run, the author line in the AI-tools paragraph, and the run 8 change table in `final_rule_check.md`.
