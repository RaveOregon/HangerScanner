# Requirements and Test Matrix: GMR Hangar Scan Challenge

Source: Brief, Environment, Sample Submission, FAQ and Results pages as pasted by the participant on 2026-12-18, plus official files in `data/official/`. No implementation is described here. IDs (R1..R17, F*, D*, S*, X*) are stable and are referenced by `risk_register.md` and `definition_of_done.md`.

## 0. Hard boundary (read first)

| Component | May load the object STL? |
|---|---|
| Simulator scene builder, ray caster (simulated sensor data), collision checker | **Yes** |
| Judge/score script (coverage, RMS, collision audit; ours is a local stand-in) | **Yes** |
| Planner, search/exploration, world model | **No** |
| Registration, pose estimation, stitching, filtering | **No** |
| Point cloud generation/export | **No** (every point must come from a simulated sensor measurement) |
| Hangar STL | Yes, everywhere (it is the map) |

Violation of the "No" rows is immediate disqualification (R7, R12). The simulator must hand the autonomy stack only (a) simulated sensor returns with realistic noise and (b) noisy pose estimates it derives itself. The b787_10.stl is a development asset only; autonomy code must never read it (also recorded in `docs/assumptions.md`).

## 1. Scope facts

- Hangar: clear floor 80 x 72 m, 24 m to eaves, 31 m to ridge. The hangar STL is the map; nothing passes through it. Cameras/structures may be added anywhere feasible (each goes in the BOM).
- One unknown object per test (small part to large structure); unknown pose; all surfaces plain and matte. Do not move or flip it. Manipulation only to move sensors.
- Judging: 10 unseen objects. 5 via the shareable link, 5 locally from the GitHub repo. Top entries are rebuilt from the repo.
- Out of scope: sanding or other surface processes.
- Output: one stitched PLY point cloud, one world frame.
- Window: 48 h asynchronous. Gate showed 47 h 25 min left at about 2026-12-18 19:55 UTC, so the deadline is approximately 2026-12-20 19:20 UTC (re-check on the gate page; do not rely on this estimate).

## 2. The 17 rules

| ID | Rule | Testable requirement |
|---|---|---|
| R1 | Real hardware only | Every robot, platform, sensor, added structure is a commercially available product with make/model in BOM. No hypothetical devices. |
| R2 | Real specifications in simulation | Each sensor modeled with actual FOV, range, resolution, noise (realistic tolerances, not best-case datasheet). Each robot/drone has actual reach, payload, joint limits, speeds, accelerations. Sensor config file lists these with datasheet links. |
| R3 | Real batteries | Actual battery life and charge time modeled for every battery-powered robot, drone, sensor. Charging/return-to-charger shown for drones (FAQ). |
| R4 | Max 20 perception sensors | Fixed + mobile total <= 20. One commercial product = one sensor even if multi-camera. |
| R5 | Any combination of platforms | No constraint; allowed: drones, humanoids, quadrupeds, rovers, arms on rails, gantries, fixed scanners. |
| R6 | Any simulator | Must run behind the shareable link AND locally from the GitHub repo (full simulation). |
| R7 | No STL shortcuts | Object STL vertices/faces never used to make, triangulate or seed the cloud; each point is from a simulated sensor measurement. Disqualification. |
| R8 | No ground-truth positions | Robot/sensor poses used for stitching are estimated (SLAM, fiducials, noisy odometry), not simulator truth. |
| R9 | You stitch the point cloud | Our code registers individual scans and merges them into one cloud. |
| R10 | Fully autonomous | No human input from STL upload to PLY; no per-object settings. |
| R11 | Do not touch the object | No move/flip. Unplanned contact = collision = penalty. Planned contact (e.g. crawler wheels) allowed and must be declared in the write-up. |
| R12 | Code review | Full codebase submitted; reviewed for STL-replaces-search. No code sharing between participants; duplicate-code comparison across all entries. |
| R13 | Prices for all hardware | BOM with price and source for each robot, platform, sensor and added structure (gantries, rails, pillars, mounts; tentative OK for structures). Justification per premium item. |
| R14 | AI tools permitted | Any LLM/assistant tools allowed. Record usage for provenance (section 6). |
| R15 | Open services permitted | Open-source libs, public APIs, web hosts, serverless, GPU, DB, object storage allowed. |
| R16 | Show the real system | Real product models (URDF or MJCF/USD, no spheres/boxes) for each robot/drone/platform/sensor; joint motion, drone flight, mobile paths; sensor FOV; fiducial positions. Low frame rate acceptable. |
| R17 | Collision detection | Detect, show in 3D and log (time + touching parts) each collision with object, hangar or another robot. A robot passing through object/wall silently is not acceptable. |

## 3. FAQ additions (binding detail for R16/R17 and R4)

| ID | FAQ item | Requirement |
|---|---|---|
| F1 | Real models | URDF/MJCF/USD showing real shape, links, joints. No sphere/box stand-ins. Reviewer must identify the product and how it moves. |
| F2 | Humanoid/quadruped | Show leg/arm/joint motion while walking. A model sliding on the floor fails. Same for arm joints, rovers, gantries, pan-tilt, within real limits and speeds (R2). |
| F3 | Drone | Full flight path with real roll/pitch/yaw each step; show take-off, landing, return to charger. Propellers need not spin. |
| F4 | Trajectories | 3D line for every mobile robot, drone, mobile sensor, start to end; planned path also shown if planner pre-computes. |
| F5 | Sensors/fiducials | Model of real product at real mount; FOV (frustum/cone) shown while recording; show every fixed lidar/scanner/external camera and each fiducial; all consistent with sensor config file and BOM. |
| F6 | Low frame rate | Allowed (and low pose sample rate) but must be followable. Time to full scan must still come from real speeds (R2). |
| F7 | Collision detection | Detect any part vs object, hangar structure, other robot; show in 3D; log time and parts; object collision = penalty (R11). |
| F8 | Simulator may use object STL for scene, sensor simulation, collisions | Yes. Planner, registration, cloud code may not (R7). Boundary must be clear in code; reviewed (R12). |
| F9 | Planned contact | Not a collision, no penalty (e.g. crawler on surface). Must not move/flip the object. Unplanned contact is a collision. Write-up names parts that touch by plan. |
| F10 | 20-sensor limit | Commercial product = 1 sensor; built-in IMU/GPS/cameras do not add. Fiducials/survey targets are not sensors but must be shown and (R13) priced if added. |
| F11 | Time-to-scan scoring | Compared with other entries, GMR baselines, and cost (cost/time ratio); no published formula. Write-up must justify hardware and scan plan. Long scan with creative hardware can still score well. |

## 4. Scoring weights and judge behavior

| Criterion | Weight | Evidence we control |
|---|---|---|
| Point cloud coverage | 30% | Fraction of object surface with a cloud point within **3 mm**. Points > 100 mm from surface discarded; points 3-100 mm do not cover but count in RMS. |
| Creative hardware and sensor use | 25% | BOM, sensor config, write-up rationale. Cost-effectiveness also considered. |
| Time to full scan | 20% | Simulated time from real speeds; compared to peers/baselines and cost. |
| Output quality | 10% | RMS point error to ground truth, density, alignment across platforms. |
| Solution presentation | 15% | Playback, heatmap, BOM, write-up, downloads, working STL upload, demo video (optional). Sample lost points for no video and no upload. |

Penalty: object collision. Disqualification: STL shortcut. Judges also check: realistic (not best-case) tolerances; cross-platform alignment; planning for unseen geometry (SLAM-like, no map); unknown layout across tests; BOM prices with sources (secondhand OK).

Reference points (Results page, 2026-12-09, 8 submissions): mean time 48.1 min (sd 39.1), mean coverage@100 mm 73.8%, mean RMS 8.2 mm, mean cost about $575k. GMR sample scored an illustrative 44.6/100 with 0.13% coverage at 3 mm, 5.2 h, RMS about 20 mm. Treat these as context, not targets.

## 5. Deliverables (submit at hour 48)

| ID | Deliverable | Acceptance |
|---|---|---|
| D1 | BOM PDF | Make/model, price, price source per robot/platform/sensor/structure; Notes column has premium-item cost justification (not a separate file); tentative prices for structures OK; system write-up appended at end. |
| D2 | System write-up (end of BOM PDF) | Architecture, scan strategy, pose estimation method, registration/merge method, planned-contact parts (F9), hardware and scan-plan rationale (F11), hangar triangle assumption (section 7). |
| D3 | Sensor config file (in GitHub repo) | Per sensor: FOV, range, resolution, noise, datasheet link. Matches BOM and sim models. |
| D4 | GitHub repo | Full codebase plus instructions to run the full simulation locally; local run outputs stitched PLY. |
| D5 | Shareable-link simulation | Judges upload an STL and download PLY. Live for **120 hours after submission**. Mode: background (run in background, report by email or download when done) OR live with fast-forward. Shows real models, joints, paths, FOV, fiducials (R16); detects, shows, records collisions (R17). |
| D6 | Optional demo video/recording | Upload or cloud link. Sample lost points for none, so treat as strongly recommended. |
| D7 | Submission checklist pass | Upload Submissions page checklist completed before sending. |

## 6. Non-functional requirements (derived)

| ID | Requirement |
|---|---|
| X1 Security/privacy of uploaded STLs | Treat judge STLs as confidential. Validate on upload (size cap, STL parse only, reject non-STL, no archive extraction, no path from filename). Store under random job IDs with restrictive permissions, never in git, never sent to third-party services/LLMs/analytics, never logged beyond metadata (hash, size, triangle count). Per-job isolation; no cross-job reads. Download URLs are unguessable and expire. Delete uploaded STL, intermediates and PLY after a retention window (default: STL deleted at job end; PLY kept until downloaded or 7 days max) unless the judge-visible link needs it for the 120 h window; document retention in the write-up. Email reports (background mode) carry a link or the PLY only to the address the uploader provided, with address not stored after send. |
| X2 Credentials | Participant ID/email and gate tokens never in repo, logs or hosted app (consistent with `scripts/fetch_official.py`). Hosting secrets in env/secret store. |
| X3 Code and asset license provenance | Maintain `docs/provenance.md`/`THIRD_PARTY.md` listing every library, URDF/mesh/model, dataset, snippet, and AI-generated block with source URL, version, license, and use. Only license-compatible assets (permissive or clearly redistributable); robot/sensor models taken from vendor/ROS-Industrial/open repos with license noted; no vendor CAD that forbids redistribution; no code copied from other entrants (R12). Study of public submissions limited to ideas; log any such influence. Repo needs its own LICENSE. |
| X4 Runtime budget | Local run completes unattended on a typical laptop-class computer (F6 low frame rate rationale). Define and publish targets: default objective <= 30 min wall-clock per object locally, and the hosted job within host limits; hard cap with graceful partial PLY output. Hosted run must handle 5 consecutive judge tests without manual restart. (Targets are our assumption; official limit not stated.) |
| X5 Cleanup | Job working dirs, uploaded STLs, caches and temp files removed after each run (success, failure, timeout). Local run does not leave processes or large files outside `outputs/`. After the 120 h window, shut down the service, delete uploads/outputs, rotate/remove secrets. Repo contains no data dumps beyond official public assets decision (section 7). |
| X6 Determinism/robustness | Fixed seed option for reproducibility; stochastic noise seeded per run; no per-object tuning (R10); handles small part through large structure and arbitrary pose. |
| X7 Disqualification guard | Static check (CI/grep/AST) that planner/registration/cloud packages cannot import the object loader; runtime test that autonomy processes cannot open the object STL path. |

## 7. Submission assumptions

- **Hangar triangle count discrepancy.** The Environment page states 35,794 triangles; `data/official/Hangar_model.stl` read from its binary header has **34,156**. Assumption: the downloaded file is the source of truth; the simulator uses that file unchanged. State this in the write-up and README as a noted assumption (also in `docs/assumptions.md`). Test: header count equals file-size-derived count (84 + 50 x N bytes).
- b787_10.stl (107,074 triangles) is approximate development geometry and is never read by autonomy code.
- Real test objects are unpublished; no tuning to the Boeing.
- Illustrative sample score card is not a judged result.

## 8. Requirement -> evidence -> test -> pass/fail matrix

Legend: Auto = automated test in repo; Man = manual/review step; both noted where relevant.

| Req | Evidence artifact | Test | Pass | Fail |
|---|---|---|---|---|
| R1 | BOM PDF rows; sensor config `model`/`vendor` | Auto: every sim model id resolves to a BOM row and a config entry. Man: each item has a live vendor/product page. | 100% of items matched and purchasable (new or secondhand with source) | Any unmatched, discontinued-with-no-source, or custom item |
| R2 | `sensors.yaml` (or equivalent), robot specs file, datasheet URLs | Auto: schema check (FOV, range, resolution, noise, datasheet_url all present; URL format). Auto: sim samples per-sensor noise distribution vs configured sigma; robot joint speed/accel/limit clamp test. Man: spot check 100% of premium sensors vs datasheet. | All fields present; measured noise within 10% of configured; no commanded joint beyond limit | Missing field, ideal/zero noise, limit violation, datasheet mismatch |
| R3 | Battery table in config; run log of battery state | Auto: simulate run > battery life, assert robot returns/charges and charge time consumes sim clock. | Battery drains from real capacity/draw; recharge time included in time-to-scan | Infinite battery or instant recharge |
| R4 | Sensor count report generated from config | Auto: count products with `perception: true` <= 20; fiducials excluded; embedded IMU not counted separately. | Count <= 20 (target well below) | Count > 20 |
| R5 | Config shows platform types | Man: confirm no unsupported assumption. | n/a (no constraint) | n/a |
| R6 | Repo run instructions; hosted URL | Auto: clean-clone local run; Man: hosted run with same STL, compare cloud stats. | Both produce valid PLY from same simulator code | Either path fails or diverges materially |
| R7 | Import graph, grep/AST report, run trace | Auto: autonomy packages have no dependency on object loader; file-access trace shows autonomy never opens object STL; cloud points cross-checked as sensor-origin (each point has sensor id and ray timestamp). Adversarial test: replace object STL with a different one mid-run-input; autonomy code path unchanged. | Zero object-STL reads from autonomy; every PLY point has sensor tag | Any read/vertex-derived point |
| R8 | Pose estimator module; truth-vs-estimate log | Auto: stitching input poses come from estimator (assert truth pose API not importable from stitching); measured pose error nonzero and consistent with configured sensor noise. Test with truth feed disabled still produces cloud. | Stitching uses only estimated poses; error reported | Truth pose used or zero error |
| R9 | Registration/merge module, per-block report | Auto: ICP/pose-graph run on synthetic blocks reduces misalignment; multi-platform (e.g. two systems) alignment test; output single world frame. | One merged cloud, one frame; alignment RMS reported | Unmerged or per-platform clouds |
| R10 | Entry-point script/API | Auto: single command/endpoint from STL to PLY with no prompts, no per-object config; test with 3+ different STLs (small, large, rotated) with identical settings. | Runs end to end unattended | Prompt, manual step, per-object flag |
| R11 | Collision log; truth-side audit | Auto: run suite of objects; object-collision count == 0 (or penalty documented); regression test that deliberately steers into object is logged. | 0 unplanned object collisions on all dev objects | Any unlogged or unplanned contact |
| R12 | Full repo; `THIRD_PARTY.md`; README boundary section | Man: read-through of `sim/` vs `autonomy/` split; Auto: duplicate-code scan against our own licensed deps only; confirm no entrant code. | Clear boundary; no copied entrant code | Ambiguous boundary or copied code |
| R13 | BOM PDF with price + source columns | Man: each line has price, source URL/basis, Notes justification for premium; structures included. Auto: totals sum correctly. | 100% rows sourced; premium notes present | Missing source/notes or missing structure |
| R14 | `docs/provenance.md` AI usage note | Man: AI use recorded (permitted, for transparency). | Recorded | n/a |
| R15 | Third-party service list | Man: each service listed with data-handling note (X1). | Listed | Undeclared service receiving uploaded STLs |
| R16/F1 | Viewer capture, model file list | Auto: each product id maps to URDF/MJCF/USD with mesh and joints; reject primitive geometry (no sphere/box visual for products). Man: screenshot per robot. | Real meshes and joint trees for all items | Primitive stand-in |
| F2 | Replay | Auto: joint trajectories vary over time for each articulated robot; legged robots show leg motion. Man: viewer check. | Joint motion visible, within limits | Rigid sliding |
| F3 | Replay | Auto: drone attitude series non-trivial; take-off/landing/return events logged. | Present | Missing events |
| F4 | Viewer | Auto: path polyline exists for every mobile base/drone/mobile sensor; planned path layer where applicable. | All present start to end | Missing path |
| F5 | Viewer; config consistency check | Auto: every fixed sensor/fiducial in scene is in config and BOM; FOV geometry matches config. Man: FOV visible while recording. | Consistent and visible | Mismatch or hidden |
| F6 | Playback settings | Man: followable at configured rate; Auto: sim clock independent of render rate. | Time-to-scan from real speeds | Time scaled by render rate |
| R17/F7 | Run log schema | Auto: inject test collisions (robot vs object, vs wall, vs other robot); each appears in 3D flag and log with time + both parts. | All three types detected | Any missed or unlogged |
| F8 | Code layout, README | Man/Auto per R7/R12. | Boundary enforced in code | Boundary only documented |
| F9 | Write-up planned-contact list; log tag | Auto: planned contact flagged `planned=true`; unflagged contact counts as collision. | Distinguished | Planned contact penalized or unplanned ignored |
| F10 | Count report | See R4. | See R4 | See R4 |
| F11 | Write-up | Man: rationale for hardware and plan present. | Present | Missing |
| D1 | BOM PDF | Man: open PDF; check columns and write-up appended at end. | Complete | Separate files for justification/write-up |
| D3 | Config file in repo | Auto: schema test (R2). | Present and valid | Missing/off-repo |
| D4 | Repo | Auto: fresh clone on clean machine/VM, follow README only, produce PLY. | Succeeds without private files | Needs undocumented step/secret |
| D5 | Hosted URL | Man+Auto: upload sample STL (and a second, different STL), get PLY, view real models/FOV/collisions; verify uptime for 120 h (monitor). Both modes functionally selected. | Works end to end repeatedly | Fail, timeout, unavailable at any time in window |
| D5-live | Link uptime | Auto: scheduled health check every 15 min from submission to submission + 120 h with alert. | 100% up (target >= 99.9%) | Gap |
| D6 | Video | Man. | Uploaded/linked | Missing (score risk only) |
| D7 | Checklist | Man: tick every item on Upload Submissions page. | All ticked | Any unticked |
| Cov (30%) | Our scorer: coverage @3 mm and @100 mm, RMS | Auto: score script (may read object STL) runs on dev objects; regression thresholds tracked, never fed back to planner. | Metrics reproduced per run; no leakage | Score script output used by planner |
| Time (20%) | Run log sim-clock | Auto: time from real speeds incl. battery charge; report. | Reported | Wall-clock substituted |
| Quality (10%) | RMS, spacing, alignment | Auto: RMS and density stats. | Reported | Unreported |
| X1-X5 | Security/provenance/runtime/cleanup docs and tests | Auto: upload validation tests (oversized, malformed, non-STL); cleanup test (no residual job dir/STL after success/fail/timeout); secret scan (e.g. gitleaks) clean; license report complete; runtime test on target hardware. Man: privacy statement. | All pass | Residual uploads, secrets in repo, unknown license |
| Assump | Header vs claimed triangle count | Auto: parse binary STL count (84 + 50N size check) = 34,156; docs mention 35,794 discrepancy. | Match and documented | Undocumented |
