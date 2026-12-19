# Submission packet (owner checklist)

Written 2026-12-19, docs only. Nothing was run. Repo: `C:\Users\steve\Documents\HangerScanner`, branch master, **no git remote** (`git remote -v` is empty). Uncommitted edits exist in `.gitignore`, `README.md`, `prototype/integration.py`, `prototype/coverage_planner.py` and two tests. Commit or drop them before you push.

**Deadline:** about 2026-12-20 19:20:09 UTC (2:20 PM EST Sunday). The repo only has an estimate (`docs/homework/requirements.md:25`). Re-read the timer on the gate page.

**Upload form fields:** not in the repo. The repo has no copy of the Upload Submissions page. The only record is rule D7: "Upload Submissions page checklist completed before sending" (`docs/homework/requirements.md:89`, `docs/homework/definition_of_done.md:22`). Open the form on submission day and tick each item. The brief's list (D1 to D7) is below.

## 1. Deliverables

State: **ready** = exists and checked. **final 787** = exists, needs the last 787 numbers. **missing** = not there.

| ID | Deliverable | Path or URL | State | Owner of the gap |
|---|---|---|---|---|
| D1 | BOM PDF with prices, sources, Notes column | `docs/submission/bom_h_draft.pdf` (10 pages, from `bom_h_draft.md`, built by `build_bom_pdf.py`) | final 787. Rebuild after the camera is frozen and text is updated. Checked by text only, not by eye. | Owner (camera M+ vs S+/M, `[HC]`/`[E]` prices) |
| D2 | Write-up at the end of the PDF | `docs/submission/writeup_draft.md` (pages 7 to 10 of the PDF) | final 787. No 787 result in it. Check `:100` AI-tools text and that the "planned" items match the code. | Owner for AI list. Planner for the 787 numbers. |
| D3 | Sensor config with datasheet links | `docs/submission/sensor_config_draft.json`, `prototype/config/sensor_models.json`. A copy must sit in the public repo. | final 787. Must match BOM and sim. `config_report.py` was added for this. | Owner (freeze hardware) |
| D4 | GitHub repo, run locally, makes PLY | `README.md`, `LICENSE`, `THIRD_PARTY.md`, `docs/provenance.md`. Not pushed. | **missing** (no remote). Clean-clone check done on a cube only (`clean_install_check.md`). No Linux check. | Owner (create public repo, push) |
| D5 | Shareable link, upload STL, download PLY, up 120 h | `http://34.122.83.14/` (GCP VM `hangar-small`, project `haangerscannerdemo`, `docs/design/gcp_deploy_check.md`) | ready for a cube (386 s, PLY 17.9 MB). Not tested with a 787 or 120 h uptime. Redeploy needed to carry the final code. | Owner (billing, redeploy). Planner (787 job must finish in the 4 h job cap). |
| D6 | Demo video (optional, points lost without) | `docs/submission/demo_script.md`, `demo_shots/` | **missing**. Script only. Beat 7 (787 result) is empty. | Owner (record, upload or link) |
| D7 | Submission checklist | The form itself | **missing**. Form not in repo. | Owner |
| Sim viewer | Playback, FOV, collisions, heatmap | `prototype/viewer/`, served at `/viewer/index.html?run=...` | ready for cubes. A real run's crane poses move, but no 787 run was viewed. Vendor CAD is not used, only proxies. | Owner (accept), planner |
| Local run steps | Judges run 5 of 10 objects locally | `README.md` (`run_small.py --stl <file>`) | final 787. `[TODO]` at `README.md:67` (787 wall time, RAM). embreex on Linux unconfirmed. | Planner (timing) |
| Collision log | R17 | `collision_log.json` next to `cloud.ply` | ready on cubes. Not run on a 787. | Planner |
| AI tools (R14) | Listed use of AI | `docs/provenance.md`, `writeup_draft.md:100` | Owner must confirm the list is full and true. | Owner |
| Hangar file | Hangar STL | `data/official/` is in `.gitignore`. It is baked into the private image only. | Keep out of the public repo until GMR says it may be shared. | Owner |

Open rule gaps behind this (from `docs/submission/compliance_reaudit_v3.md`, HEAD `aa92813`): 2 PASS, 14 PARTIAL, 1 FAIL (R6, no live link then). The top gap is no valid, safe, uncapped 787 baseline (R11, R9, R17, X4, R10). Later commits may have moved some rows. Re-read that doc, then re-audit once after the final run.

## 2. The 787 PLY size

- **The brief states no size or format limit** for the submitted PLY or the download. The repo has none either (searched `docs/homework`, `gmr_questions.md`, `requirements.md`). Rule text only says "one stitched PLY point cloud, one world frame" (`requirements.md:24`).
- The sample entry's PLY was binary little-endian, 297,459 points, 3.9 MB (`docs/homework/registration.md:9`). Ours would be about 800 times larger.
- Our writer is binary little-endian (`prototype/integration.py:1544`). At 3.2 GB that is about 13 bytes a point, so about 250 million points.
- **Flag these:**
  1. A 3.2 GB file is unlikely to open in a judge's tool or to be accepted by an upload form. Ask GMR (the gate or the form) whether there is a limit. If not answered, plan a thinned copy (for example voxel-thinned to 5 to 20 M points) as the submitted file. Keep the full file as a note. Do this thinning outside the sim, after the run.
  2. The web download streams the file as is (`prototype/web/app.py:263`, `FileResponse`). Egress from GCP is billed. Plain HTTP, no resume.
  3. The VM has a 50 GB disk and 24 h TTL (`deploy/GCP.md`). A 3.2 GB file per job fits. A judge on a slow line may fail to finish the download. Judges may retry, so TTL must cover the full 120 h window for the link, not for the files.
  4. Job time: web job cap is 4 h (`SMALL_WEB_TIMEOUT_S=14400`). A 787 run is estimated at 50 to 100 min (`web_job_timing.md:39`) up to 3.2 h (`small_round2_review.md`). Not measured on the VM. RAM on the 8 GB VM was never measured for a 787. Check before submission.
  5. Local limit: the repo's own X4 target is 30 min wall-clock (`requirements.md:98`). It is our assumption. The official limit is not stated.

## 3. Submission-day order

Do these in order. Stop and fix if any step fails. Start no later than about 12 hours before the deadline (about 07:00 EST Sunday). The plan says submit by about hour 44 (`definition_of_done.md:56`).

1. Re-read the deadline on the gate page. Write it down.
2. Freeze hardware (camera choice). Update BOM, config and sim together.
3. Run the final 787 (moving mode), one process, with nothing else running. Save wall time, peak RAM, score, `collision_log.json`, `cloud.ply` size.
4. Fill the placeholders in section 4 below from that run. Remove `[TODO]` markers.
5. Regenerate the PDF: `python docs/submission/build_bom_pdf.py` (see `bom_pdf_build.md`). Open it and read every page by eye. Check totals and the Notes column.
6. Run the quick tests (`prototype/tests`, `prototype/web/tests`). Run `config_report.py`. Fix a failure first.
7. Commit. Check `git status`: no `data/official`, no secrets, no run outputs, no tokens.
8. Create the public GitHub repo. `git remote add origin <url>`, `git push -u origin master`. Open the repo in a private window and check it is public.
9. Fresh clone on another folder or machine. Follow `README.md` only. Make a PLY from a cube.
10. Redeploy the server with the final commit: `deploy/gcp/05-update.ps1`. Then `deploy/gcp/04-health.ps1`. Upload a cube from another network and download the PLY. Then upload a 787 (or the biggest test) and watch it finish. Leave the VM running.
11. Record or finish the demo video (beat 7 with the 787 result). Upload it or get a link.
12. Open the Upload Submissions page. Put in: the PDF, the repo URL, the live link (use the same link you checked), the video link. Tick every checklist item (D7). Submit before the deadline.
13. After submit: check the link at +24 h, +72 h and +119 h (`hosting_runbook.md`). Run `04-health.ps1` each day.
14. **After the 120 h window ends** (submission time + 120 h), and not before: `deploy/gcp/99-teardown.ps1`. Then delete uploads and outputs and remove or rotate secrets (X5). Teardown early breaks the link and fails D5.

Risk: the link is plain HTTP on a static IP. The VM bills until deleted (about $10 for 120 h, from memory, unchecked).

## 4. Placeholders to fill after the 787 run

Found by search of `docs/`, `README.md`, `deploy/` and `prototype/config/` on 2026-12-19. Lines drift when a file is edited, so re-run: `Select-String -Path docs\*\*.md,README.md -Pattern 'candidate|TBD|pending|TODO|placeholder'`.

**787 result and run numbers (fill from the run)**

| Where | What it says |
|---|---|
| `README.md:67` | `[TODO: add measured wall time and peak RAM.]` |
| `README.md:129` | No full 787 score at final settings. Only 0.28% at 3 mm (59 views). Replace. |
| `README.md:3` | "No mission was run to write this." Stale. |
| `README.md:118`, `:123`, `:133` | Boundary test scope, "every sensor still..." and "crane head is a placeholder cylinder". Re-check each. |
| `README.md:137` | AI tools line. Owner confirms. |
| `docs/submission/README_draft.md:65`, `:75`, `:126`, `:135` | Older copy of the same items. Delete the draft after README is final, or keep in sync. |
| `docs/submission/demo_script.md:3`, `:30`, `:35`, `:43` | "787 RESULT (EMPTY...)" slot and "No 787 result yet" fallback line. |
| `docs/submission/writeup_draft.md:58` | Synthetic test numbers, not 787. Add a 787 item. |
| `docs/submission/writeup_draft.md:51` | Registration "not yet wired into the run". Update if wired. |
| `docs/submission/writeup_draft.md:100` | AI tools text. Owner confirms. |
| `docs/submission/writeup_factcheck.md:19` | "not yet confirmed on a full 787 cloud". |
| `docs/submission/hosting_runbook.md:75`, `:77` | Unknown 787 wall time on the server. |
| `docs/submission/bom_pdf_build.md:29` | "no full 787 result exists". |
| `docs/design/gcp_deploy_check.md` (Not checked) | No 787 upload on the VM. |
| `deploy/GCP.md` ("A 787 job is unmeasured (guess 2 to 4 GB)") | Replace with the measured RAM. |

**Hardware still "candidate" or "TBD" (fill when the owner freezes hardware)**

| Where | What it says |
|---|---|
| `docs/submission/bom_h_draft.md:1`, `:3` | Title and status "Candidate... No hardware is selected". |
| `docs/submission/bom_h_draft.md:20-25` | Each product row says "Candidate". Lines 24-25: camera "provisional, pending spec check". |
| `docs/submission/bom_h_draft.md:103` | "Layout H candidate total". |
| `docs/submission/bom_h_draft.md:115`, `:135` | Camera "provisional, pending spec check". |
| `docs/submission/writeup_draft.md:2`, `:4`, `:10`, `:12`, `:17`, `:18`, `:65`, `:71`, `:98` | Title "DRAFT", "candidate" roles, camera provisional, estimated totals. |
| `docs/submission/bom_draft.md:3`, `:39`, `:46`, `:47`, `:79`, `:86`, `:87`, `:106` | Older BOM (layouts Small and Medium). Structures "TBD". Not the submitted BOM. Remove or label. |
| `docs/design/structure_costs.md:3`, `:66` | "Structures allowance: TBD, $0" to be replaced with $19,900 to $80,400. Check that `bom_h_draft.md` carries the figure. |
| `docs/design/camera_splus_switch.md:3`, `:9`, `:12`, `:42` | Camera "provisional, pending spec check". |
| `docs/submission/bom_pdf_build.md:1`, `:23` | "candidate", "Camera model not frozen". |
| `docs/submission/demo_script.md:30` | "Layout H is a candidate". |
| `docs/submission/compliance_reaudit_v3.md:22` | R1 row. Re-audit. |
| `prototype/config/sensor_models.json:3` | "Sourced CANDIDATE sensor parameters". |
| `prototype/config/medium_h.json:14` | Status "CANDIDATE layout H ... Not selected". |
| `prototype/config/medium_h.json:70, 127, 154, 330, 332, 399, 477, 487, 572, 1184, 1185, 1192` | `"placeholder": true` and "PLACEHOLDER numbers" (head clearance, head offsets, tracker). |
| `prototype/config/medium_h.json:289` | "vendor confirmation pending". |
| `prototype/config/small.json:46, 65, 121, 146, 169` and `medium.json` (same keys) | Same flags. Only needed if `small.json` or `medium.json` are shipped as the submitted config. |
| `prototype/README.md:5`, `:10` | "Small candidate", "tracker candidate". |
| `docs/design/proxy_models_check.md:7` | Tracker station is a PLACEHOLDER position. |
| `docs/design/model_assets.md:46`, `:71` | Procedural placeholders for TLS, tracker, Ranger Mini, OTTO. Not rule-compliant (R16). |

**Not done by this packet:** nothing was run, no PDF was opened, no live check of the server, the GCP bill or the GitHub state. The 3.2 GB figure and the 250 M point count are from the brief you gave me and the writer's format, not from a file on disk. Line numbers are from 2026-12-19 and drift.
