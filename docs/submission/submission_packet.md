# Submission packet (owner checklist)

Written 2026-12-19, docs only. Nothing was run. Repo: this repository, branch master, **no git remote** (`git remote -v` is empty). Uncommitted edits exist in `.gitignore`, `README.md`, `prototype/integration.py`, `prototype/coverage_planner.py` and two tests. Commit or drop them before you push.

**Deadline:** about 2026-12-20 19:20:09 UTC (2:20 PM EST Sunday). The repo only has an estimate (`docs/homework/requirements.md:25`). Re-read the timer on the gate page.

**Upload form fields:** not in the repo. The repo has no copy of the Upload Submissions page. The only record is rule D7: "Upload Submissions page checklist completed before sending" (`docs/homework/requirements.md:89`, `docs/homework/definition_of_done.md:22`). Open the form on submission day and tick each item. The brief's list (D1 to D7) is below.

## 1. Deliverables

**787 decision - run 9b is the entry.** Run 9b qualifies (exit 0, 0 unplanned contacts, 0 truth flags, 672 crane views): 43.45% at 3 mm, 81.51% at 100 mm, mission 89.1 min. The laser scanner points go into the cloud and do most of the 3 mm work; the cameras fill gaps. Runs 8 (16.55% and 20.56%, cameras only) and 6b are earlier runs. The open limit is crane reach aft of x = -9.5 m (only the scanner covers it), and 250 of 3,105 in-reach views were unroutable. Run 9b ran on its own VM, not on the public link. An older saved stop-and-go planner used the object mesh; its numbers are diagnostic only. "Ready" applies only to the stated check. "Missing" means the deliverable is absent.

| ID | Deliverable | Path or URL | State | Owner of the gap |
|---|---|---|---|---|
| D1 | BOM PDF with prices, sources, Notes column | `docs/submission/bom_h_draft.pdf` (10 pages, from `bom_h_draft.md`, built by `build_bom_pdf.py`) | final 787. Rebuild after the camera is frozen and text is updated. Checked by text only, not by eye. | Owner (camera M+ vs S+/M, `[HC]`/`[E]` prices) |
| D2 | Write-up at the end of the PDF | `docs/submission/writeup_draft.md` (pages 7 to 10 of the existing PDF) | final 787. The draft now cites run 9b as the entry and has a limits paragraph. PDF rebuilt. | Owner confirms AI list and implementation status. Run 9b evidence is in `prototype/outputs/server_b787_run9b/`. |
| D3 | Sensor config with datasheet links | `docs/submission/sensor_config_draft.json`, `prototype/config/sensor_models.json`. A copy must sit in the public repo. | final 787. Must match BOM and sim. `config_report.py` was added for this. | Owner (freeze hardware) |
| D4 | GitHub repo, run locally, makes PLY | `README.md`, `LICENSE`, `THIRD_PARTY.md`, `docs/provenance.md`. Not pushed. | **missing** (no remote). Clean-clone check done on a cube only (`clean_install_check.md`). No Linux check. | Owner (create public repo, push) |
| D5 | Shareable link, upload STL, download PLY, up 120 h | `http://34.122.83.14/` (GCP VM `hangar-small`, project `<your-gcp-project>`, `docs/design/gcp_deploy_check.md`) | ready. A cube ran in 386 s. The 787 camera-only run 8 (job 1a8493a1...) completed on this server in 129.7 min (4 h cap), PLY 949,010,000 bytes. The entry, run 9b, ran on a separate 16 GB VM with the same code, config `medium_h_tls.json` (wall 106.2 min, PLY 1,593,089,647 bytes). The link default config is still `medium_h.json` (no scanner points in the cloud) until `SMALL_WEB_CONFIG` points at `medium_h_tls.json`. A GET of `/` returned 200. 120 h uptime remains unverified. | Owner (billing, redeploy, link config). Keep the VM up until judging ends, then tear it down. |
| D6 | Demo video (optional, points lost without) | `docs/submission/demo_script.md`, `demo_shots/` | **missing**. Script only. Beat 7 cites run 9b. | Owner (record, upload or link) |
| D7 | Submission checklist | The form itself | **missing**. Form not in repo. | Owner |
| Sim viewer | Playback, FOV, collisions, heatmap | `prototype/viewer/`, served at `/viewer/index.html?run=...` | ready for cubes. A real run's crane poses move, but no 787 run was viewed. Vendor CAD is not used, only proxies. | Owner (accept), planner |
| Local run steps | Judges run 5 of 10 objects locally | `README.md` (`run_small.py --stl <file>`) | final 787. Use the qualifying local wall-time and RAM fields in README section 8. The earlier timing TODO is outside that section. embreex on Linux unconfirmed. | Planner (timing) |
| Collision log | R17 | `collision_log.json` next to `cloud.ply` | **present for run 9b** (`prototype/outputs/server_b787_run9b/collision_log.json`: 0 unplanned, 10 planned). The audit is sampled and covers the camera path; the 9 ground scanner stops are not audited. Continuous unit separation, cable sway and unmodeled parts remain open.| Planner |
| AI tools (R14) | Listed use of AI | `docs/provenance.md`, `writeup_draft.md` (AI tools used) | Owner must confirm the list is full and true. | Owner |
| Hangar file | Hangar STL | `data/official/` is in `.gitignore`. It is baked into the private image only. | Keep out of the public repo until GMR says it may be shared. | Owner |

The historical audit (`docs/submission/compliance_reaudit_v3.md`, commit `aa92813`) counted 2 PASS, 14 PARTIAL and 1 FAIL (R6 at that time). Reassess against the actual submission. H needs independent sensor-based planning, confirmed floor-contact scoring, a complete motion audit and documented alignment. Registration was off. A completed simulation or a sampled “safe” flag does not close these gaps.

## 2. The 787 PLY size

- **The brief states no size or format limit** for the submitted PLY or the download. The repo has none either (searched `docs/homework`, `gmr_questions.md`, `requirements.md`). Rule text only says "one stitched PLY point cloud, one world frame" (`requirements.md:24`).
- The sample entry's PLY was binary little-endian, 297,459 points, 3.9 MB (`docs/homework/registration.md:9`). The diagnostic H export was about 830 times that size.
- The [saved H export](../design/b787_cloud_size.md) contains 231,172,802 points, 3,236,419,377 bytes (about 3.24 GB). This is the nonqualifying artifact. The qualifying PLY (run 9b) is 1,593,089,647 bytes (file size on the VM disk) and was not downloaded here; its score used 113,792,107 points. Run 8's was 949,010,000 bytes (67,786,418 points).
- **Flag these:**
  1. A 3.2 GB file is unlikely to open in a judge's tool or to be accepted by an upload form. Ask GMR (the gate or the form) whether there is a limit. If not answered, plan a thinned copy (for example voxel-thinned to 5 to 20 M points) as the submitted file. Keep the full file as a note. If thinning changes the submitted cloud, rescore that exact file and label its coverage and RMS separately.
  2. The web download streams the file as is (`prototype/web/app.py:263`, `FileResponse`). Egress from GCP is billed. Plain HTTP, no resume.
  3. The VM has a 50 GB disk and 24 h TTL (`deploy/GCP.md`). A 3.2 GB file per job fits. A judge on a slow line may fail to finish the download. Judges may retry, so TTL must cover the full 120 h window for the link, not for the files.
   4. The 4 h web cap (`SMALL_WEB_TIMEOUT_S=14400`) applies to computer wall time. Earlier estimates range from 50–100 min (`web_job_timing.md:39`) to 3.2 h (`small_round2_review.md`). The [server samples](../design/server_b787_mem_samples.txt) provide a lower bound on peak memory during observation. They do not establish completion or the final peak on the 8 GB VM. Run 9b wall time 106.2 min on a 4-vCPU, 16 GB VM, peak RAM 5.67 GiB (process peak working set sampled by run_small). Run 8 on the 8 GB link VM: 129.7 min, 5.59 GiB.
  5. Local limit: the repo's own X4 target is 30 min wall-clock (`requirements.md:98`). It is our assumption. The official limit is not stated.

## 3. Submission-day order

Do these in order. Stop and fix if any step fails. Start no later than about 12 hours before the deadline (about 07:00 EST Sunday). The plan says submit by about hour 44 (`definition_of_done.md:56`).

1. Re-read the deadline on the gate page. Write it down.
2. Freeze hardware (camera choice). Update BOM, config and sim together.
3. Target moving mode for the qualifying 787 attempt. Record the actual mode and use one uncapped process. Verify that no object-mesh answers influence planning, retries or capture selection. Audit the frozen plan independently. Save the config, run log, score, full contact log, PLY, wall time and memory evidence.
4. Check the floor denominator, separation between samples, cable travel, registration setting and alignment evidence. Keep the pending fields if these checks remain open. Fill the register from the qualifying artifacts only.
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

## 4. Older saved H run (not the entry)

**Older saved run.** Run 9b is the entry. This section keeps the older run only for the record. In `prototype/outputs/step5_b787_medium_h/`, `run_log.json` records `oracle: true`. The object mesh affected viewpoint and route acceptance. The following numbers are **not qualifying**.

| Evidence | Scope and limit |
|---|---|
| Sampled coverage | 60.6% at 3 mm and 75.2% at 100 mm over 199,694 surface samples. Zero samples were tagged as floor contact. Check which samples belong in the denominator independently of cropping the output cloud. |
| Planner bound | 83.9% after filtering is an upper bound on sensed-cell coverage. It cannot replace the surface score. |
| Modeled time | Older stop-and-go path 26.1 h, 26.3 h with overhead (not the entry). Run 9b measured 89.1 min (run 8: 83.1 min). The earlier 37-47 min, 170 min and 170-174 min figures were estimates and are not results. |
| Sampled safety | Minimum proxy head clearance 0.309 m at crane viewpoints. The closest sampled crane–ground envelope gap was 0.999 m in checks spaced 0.25 s apart. Zero sampled violations leave continuous separation and cable clearance during travel unresolved. |
| Registration | Off in H. The pose-only merge and synthetic registration tests supply no measured crane-to-ground alignment for a qualifying 787 scan. |

**Where to update the evidence**

| Where | Action |
|---|---|
| `README.md` sections 4 and 8 | Replace the section 8 fields with qualifying results. Reconcile the older section 4 timing TODO during final preparation. |
| `README.md` opening and sections 1, 6 and 7 | Recheck the scope of STL access, boundary tests, sensor choices and earlier “no mission” wording before publication. |
| `README.md` section 8 | Verify model status and the owner’s AI tools list. |
| `docs/submission/README_draft.md` | Keep the older draft in sync or retire it when README is final. |
| `docs/submission/demo_script.md`, beat 7 | Use the fallback until all qualifying evidence exists. Use a screenshot from that run. |
| `docs/submission/writeup_draft.md`, sections 4 and 6 | Keep synthetic tests separate. Verify registration status, overlap error and floor treatment, and confirm the AI list. |
| `docs/submission/writeup_factcheck.md` and `bom_pdf_build.md` | Reconcile the older crop and run-status notes when rebuilding. |
| `docs/submission/hosting_runbook.md`, `docs/design/gcp_deploy_check.md` and `deploy/GCP.md` | Replace estimates only with the corresponding hosted measurements. |

**Hardware still "candidate" or "TBD" (fill when the owner freezes hardware)**

| Where | What it says |
|---|---|
| `docs/submission/bom_h_draft.md:1`, `:3` | Title and status "Candidate... No hardware is selected". |
| `docs/submission/bom_h_draft.md:20-25` | Each product row says "Candidate". Lines 24-25: camera "provisional, pending spec check". |
| `docs/submission/bom_h_draft.md:103` | "Layout H candidate total". |
| `docs/submission/bom_h_draft.md:115`, `:135` | Camera "provisional, pending spec check". |
| `docs/submission/writeup_draft.md` opening and sections 1, 5 and 6 | Title, candidate roles, provisional camera and estimated totals. |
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

**Scope of this edit.** Documentation only. No new mission, test, PDF build, deployment or live check. The H export figures come from the saved diagnostic artifact. The qualifying result remains open.

## 5. Complete qualifying 787 placeholder register

Use one value per key everywhere. Include units and audit limits. Keep local and hosted measurements separate. Record the scoring details here when qualifying evidence is available.

| Placeholder | Required evidence |
|---|---|
| run_folder = prototype\outputs\server_b787_run9b | Folder containing the final run log, score, config, PLY and audit evidence. |
| mode = continuous, sensor motioncam, pose P1_tls_targets+P5_tracker_continuous, seed 11 | Capture mode recorded in the run log. |
| coverage_3mm = 43.45% | Surface coverage within 3 mm (%) using the documented denominator. |
| coverage_100mm = 81.51% | Surface coverage within 100 mm (%) using the same denominator. |
| floor_denominator = 200,000 area-weighted surface samples, 0 floor-contact samples, 200,000 included (coverage excluding floor contact: 3 mm 43.45%, 100 mm 81.51%); floor crop: applied, world frame (z up, floor plane fitted) | Total, floor-contact and included sample counts, with the floor rule and coordinate frame. |
| rms_mm = 0.99 mm point-to-mesh over a seeded sample of 20,000 cloud points (sample-to-cloud RMS 16.52 mm over surface samples within 100 mm) | Point-to-mesh RMS (mm), with sampling method and outlier cutoff stated. |
| views_captured = 2853 viewpoints (18675 sensor frames) | Captured views, counting viewpoints separately from sensor frames. |
| views_planned = 2853 viewpoints (0 not attempted, 0 skipped for collision) | Planned views from the same run, with skipped views accounted for. |
| mission_time = 1.49 h (89 min; 5,347 s) including 300 s serial overhead, 19 s replan and 368 s ground scanner stops (path 2258 s) | Modeled mission duration including overhead (h or min). |
| wall_time = 106.2 min (own 4-vCPU, 16 GB VM; run 8 on the link: 129.7 min) | Run 9b did not run on the public link. |
| peak_ram = 5.67 GiB (process peak working set sampled by run_small; run 8: 5.59 GiB) | Run 9b ran on its own VM; see server_peak_ram. |
| registration = on for the camera scans: 18675 blocks, 9480 sequential refined, 10417 final refined, 4 failed (scanner blocks are placed by their estimated station pose, not registered) | Actual registration setting and whether refinement ran. |
| overlap_error = ground-to-crane point-to-plane error over 58,825 overlap points: median 1.52 mm, mean 1.62 mm, RMS 1.84 mm, p95 3.00 mm, max 6.03 mm. Measured on run 8's cloud (same camera scans as 9b, not re-measured on 9b), ground vs crane overlap, sidecar script `prototype/experiments/overlap_error_run8.py`, not the repo scorer ([server_b787_run9.md](../design/server_b787_run9.md)) | Crane-to-ground alignment error on shared surfaces (mm), with statistic and sample count. |
| unplanned_collisions = 0 unplanned (10 planned) over the full planned camera path (the 9 ground scanner stops are not audited); parts audited: sensor head, cable, chassis, wheels, mast; unmodeled: crane_arm, crane_tracker, ground_arm, cable sway, MotionCam CAD, ground sensor offset/heading | Unplanned events recorded in the complete contact audit, with the audit scope. |
| min_clearance = 0.478 m crane head to object mesh (required 0.3 m; 0 eyes below; sampled-surface estimate, object mesh only) | Minimum equipment clearance (m), identifying the parts, time and sampling limits. |
| min_separation = 0.48 m envelope gap (ground1-ground3 at t=1342 s; required 0.2 m; sampled audit, checks between samples not covered) | Minimum inter-unit envelope gap (m), with closest pair, time and checks between samples. |
| cable_travel = crane_cable audited over the full planned path at step 0.08 m, 1.0 m anchor zone skipped; 0 unplanned cable contacts. No worst-margin field is recorded | Cable clearance evidence over complete travel legs, including worst location and margin. |
| ply_size = 1,593,089,647 bytes (file size on the VM disk, not downloaded here); 113,792,107 points scored | Size of the scored PLY (bytes) and its point count. |
| server_wall_time = 106.2 min (own VM, not the public link; run 8 on the link: 129.7 min) | Elapsed upload-to-completion time (min) for a matching hosted job. |
| server_peak_ram = 5.67 GiB (process peak working set sampled by run_small; run 8: 5.59 GiB) | Peak hosted job memory (GiB), with method and sampling limits. |
| screenshot = none captured for run 9b (docs/submission/demo_shots/run8_viewer.png shows run 8) | Path to the screenshot from the qualifying run. |
