# Definition of Done: GMR Hangar Scan Challenge submission

A submission is done only when every box is checked and the evidence is recorded. IDs refer to `requirements.md`. Disqualification gates come first: any failure there stops everything.

## Gate A: Disqualification and penalty (must all pass)

- [ ] R7/R12/F8: Planner, registration, search and cloud-generation code never load the object STL; CI import-graph guard green; runtime file-access trace shows zero object-STL opens by autonomy.
- [ ] R7: Every PLY point carries a simulated sensor id and timestamp; no point is created from mesh vertices/faces. Simulator ray casting, collision checks and scorer may use the object STL; that is the only permitted use.
- [ ] R8: Stitching uses estimated poses only; truth poses are not importable by stitching; run works with truth feed removed.
- [ ] R10: One command/endpoint runs STL upload to PLY with no human input and no per-object settings (tested on >= 3 different STLs with identical config).
- [ ] R11/R17: Dev suite shows 0 unplanned object collisions; deliberate-collision tests prove detection of object, hangar and robot-robot contacts, shown in 3D and logged with time and parts.

## Gate B: Required deliverables

- [ ] D1 BOM PDF: make/model, price, price source for every robot, platform, sensor and added structure; Notes column holds premium-item cost justification (no separate file); totals verified.
- [ ] D2 System write-up appended at the end of the BOM PDF: architecture, scan strategy, pose estimation method, registration/merge method, planned-contact parts, hardware/scan-plan rationale, cost vs time, hangar triangle assumption.
- [ ] D3 Sensor config file in the repo: FOV, range, resolution, realistic noise, datasheet link per sensor; consistent with BOM and sim models; schema test green.
- [ ] D4 GitHub repo: full codebase, README with local run instructions, produces stitched PLY; verified on a clean clone following README only; repo has LICENSE and `THIRD_PARTY.md`.
- [ ] D5 Shareable link: judge uploads STL and downloads PLY; background mode (email/download report) and/or live mode with fast-forward works; shows real product models, joint motion, paths, FOV, fiducials, collisions; verified with at least two different uploaded STLs after final deploy.
- [ ] D5 Lifetime: link live for **120 hours after submission**; host capacity/credits confirmed through submission + 120 h + margin; uptime monitor armed; restart runbook written.
- [ ] D6 Demo video or recorded run uploaded or linked (optional, treated as required for presentation score).
- [ ] D7 Every item of the Upload Submissions checklist ticked.

## Gate C: Rules compliance evidence

- [ ] R1/R13: every item is a commercially available product with a price source.
- [ ] R2: sensor FOV/range/resolution/realistic noise and robot reach/payload/joint limits/speeds/accelerations modeled and unit-tested; no ideal sensors.
- [ ] R3: battery life and charge time modeled and included in time-to-scan; drones show take-off, landing, return to charger.
- [ ] R4/F10: perception sensor count <= 20 (count report attached); fiducials not counted but shown and priced.
- [ ] R6: same simulator code behind the link and in the repo.
- [ ] R9: individual scans registered and merged into one cloud in one world frame; cross-platform alignment test green.
- [ ] R16/F1-F6: real URDF/MJCF/USD per product (no primitives), joint motion, drone attitude, trajectories (planned and executed), sensor FOV frustums, fiducial positions; sim clock independent of render rate.
- [ ] R14/R15: AI tool and external service use recorded; no uploaded STL sent to a third-party service.

## Gate D: Quality bar (score drivers)

- [ ] Local scorer reports coverage at 3 mm and 100 mm, RMS error, time to full scan (sim clock incl. charging), collisions, cost and cost/time ratio, on the dev suite (Boeing, small part, large structure, rotated and off-center cases). The scorer may read the object STL; its output never feeds the planner.
- [ ] Coverage at 3 mm is measured and reported honestly; results beyond the 100 mm limit are not claimed as coverage.
- [ ] Unknown-object search succeeds on all dev objects without any object geometry prior.
- [ ] Presentation: playback, coverage heatmap, BOM and write-up, downloads, working STL upload.

## Gate E: Security, privacy, provenance, runtime, cleanup

- [ ] X1 Uploaded STL handling: size cap, STL-only parsing, random job ids, isolated storage, unguessable expiring download links, no third-party egress, minimal logging, deletion after job and retention statement published; upload-validation tests (oversized, malformed, wrong type, path tricks) green.
- [ ] X2: no participant ID/email/tokens or hosting secrets in repo, history, logs or hosted app; secret scan clean.
- [ ] X3: every library, model, mesh, dataset, snippet and AI-assisted block listed with source, version, license, use; licenses compatible; no code taken from other entrants; official gated assets handled per decision (not redistributed unless confirmed permitted).
- [ ] X4: runtime budget met (local <= 30 min per object on a typical laptop, hosted within host limit, graceful partial PLY on timeout), measured and recorded; 5 consecutive hosted tests pass without restart.
- [ ] X5: cleanup test shows no residual uploads, temp files or processes after success, failure and timeout; teardown plan for after the 120 h window (shut down service, delete uploads/outputs, rotate secrets).
- [ ] Assumption: Hangar_model.stl has 34,156 triangles (size check 84 + 50 x N bytes) while the Environment page states 35,794. Recorded in the write-up, README and `docs/assumptions.md` as a submission assumption; the simulator uses the official file unchanged.

## Gate F: Final dry run (>= 4 h before deadline)

- [ ] Fresh clone on a clean machine/VM: setup, run, PLY produced.
- [ ] Hosted link tested from an outside network with a new STL; PLY downloaded and opened.
- [ ] BOM PDF opened and checked page by page (columns, sources, Notes, write-up at end).
- [ ] Submission checklist walked item by item; deadline timestamp re-checked on the gate page; submit by about hour 44.
- [ ] Post-submission: uptime monitor running; plan to test link again at +24 h, +72 h, +119 h.

## Evidence record

Each checked item stores its evidence (test name, log path, screenshot or command output) in `docs/homework/evidence/` (create when implementation starts). An item without evidence is unchecked.
