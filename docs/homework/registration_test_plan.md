# Registration test plan

Companion to `docs/homework/registration.md` (section numbers below refer to it, unless marked "TP").

Rules for every test:
- The pipeline under test receives only simulated measurements (encoders, IMU, points, tag detections). Ground truth goes only to the offline scorer.
- All randomness is seeded. Each case runs at least 20 seeds; report median, p95 and failure rate, not a single run.
- The aircraft mesh under `data/official/` is used only to generate synthetic scans in the simulator, never inside the pipeline.
- Metric names refer to §6 of the design.

## TP1. Harness and guard tests

| ID | Test | Pass condition |
|---|---|---|
| H1 | Lint: pipeline package imports no ground-truth module and accepts no `gt_*`/`truth_*` argument or field | Static check and a runtime schema check both pass |
| H2 | Zero-noise sanity: perfect sensors, perfect priors | Pose error < 1e-6 m / 1e-6 rad; the graph returns the input |
| H3 | Determinism: same seed twice | Bitwise-identical accepted-edge list and poses within 1e-9 |
| H4 | Frame convention: transform a known cloud by a known chain `T_W_B·T_B_S` and invert | Round trip error < 1e-9 |
| H5 | Format reference: read `data/official/scan.ply` read-only, assert 297,459 points, finite, extent as in design §1, file hash unchanged after the run | Passes; hash identical before/after |

## TP2. Noise model (sweep, applied to all object cases)

Levels (initial values; replace with the real sensor specs when known):

| Level | Range noise σ | Pose-prior noise (per scan) | Outlier points | Notes |
|---|---|---|---|---|
| N0 | 0 | 0 | 0% | Reference |
| N1 | 1 mm + 0.1% of range | 2 mm, 0.05° | 0.5% | Optimistic |
| N2 | 3 mm + 0.3% of range | 1 cm, 0.2° | 2% | Nominal |
| N3 | 10 mm + 1% of range | 5 cm, 0.5° | 5% | Pessimistic |
| N4 | N3 plus a 0.05°/m heading drift and a 5 ms timestamp offset | | | Drift stress |

Also inject: mixed-pixel edge points, a few spurious floating clusters, and a 1° extrinsic error on one sensor.

## TP3. Covariance calibration
Run each case at N2. For every ICP edge, compute the Mahalanobis error of the estimated relative pose against the ground-truth relative pose (offline scorer). Find the inflation factor k so the 95th percentile of the normalized error is at chi² 95% for 6 DoF (12.6). Report k per object class. Pass: calibrated Σ gives coverage between 90% and 98%.

## TP4. Object cases

Common outputs per case: pose error per scan (translation, rotation), cloud-to-mesh accuracy (p50/p95), completeness at 2×voxel, gate pass/fail log, count of rescan triggers, run time.

### C1. Small object (≈ 0.3–1 m, e.g. a bracket or panel)
- Setup: 8–12 views on one ground arm, 60–70% overlap, with the object on the floor and two tags in view.
- Variants: (a) with tags, (b) tags hidden, (c) turntable-like pure rotation about the object, (d) feature-poor smooth part.
- Expected: tags available → translation error ≤ 1 mm-class at N1 and ≤ 3 mm at N2 (targets are [Rec]; fix them after the first baseline run). Without tags the pipeline must still hold within the prior spread, and flag degeneracy for (d).
- Risks tested: floor dominating ICP (check with and without floor removal), rotation about a symmetric axis.

### C2. Aircraft-scale object (≈ 60 m span, 12 m high; compare the extent of `data/official/scan.ply`)
- Setup: crane ring (five cameras) plus two ground arms, plus lidar search. 80–200 keyframes. Platforms see the object from different sides, with at least 4 tags around the hangar floor and walls.
- Variants: (a) full loop around the object; (b) open trajectory without return; (c) one platform loses odometry (bias 0.5°); (d) only the crane sees the upper fuselage; (e) tags occluded for half the run.
- Metrics added: loop residual before/after optimization, cross-platform overlap distance p50/p95, surface thickness on the fuselage, floor flatness.
- Expected: after optimization the loop residual in (a) drops by at least a factor of 5 compared with odometry only; cross-platform overlap distance p95 ≤ 3 × sensor σ at N2 (initial targets). In (b) and (e) the final report must show growing uncertainty and the pipeline must request tags or loop-closing scans.
- Scale risks: float precision (use the local-origin check), long-baseline heading error (check lateral error vs. range at 30 m).

### C3. Symmetric geometry
- Shapes: sphere (fully symmetric), cylinder/fuselage tube (rotational and translational symmetry), a flat plate, a box with identical faces, and an aircraft-like object with left/right symmetry.
- Procedure: scan pairs related by (i) rotation about the symmetry axis, (ii) sliding along the axis, (iii) a 180° flip between the two symmetric halves. Give prior errors of 0.5×, 1× and 3× the symmetry period or feature scale.
- Expected: Hessian conditioning and normal-diversity gates must fire on cylinder, plate and sphere. With a good prior, the result stays at the prior in the degenerate DoF (the estimate must not drift further than the prior spread). With a prior error larger than the half symmetry period, the pipeline must report ambiguity (two or more multi-start clusters) and request a tag/asymmetric landmark instead of silently picking one.
- Negative control: ICP without regularization should show the slide. Record how far.
- Pass: no accepted edge has error > 3σ of its reported Σ; every wrong-but-confident result is counted as a failure of the test.

### C4. Low overlap
- Setup: two or more scans of the C1 and C2 objects with overlap swept 5%, 10%, 20%, 30%, 50%, 70% (computed by the harness).
- Include one case where the overlap patch is planar and one where it is feature-rich.
- Expected: at ≥ 30% fitness gates pass and ICP is accurate; at 10–20% accept only when conditioning and prior-consistency gates pass; at ≤ 10% the edge must be rejected and an intermediate scan requested. Report the overlap level where error exceeds 3× the N0 error.
- Chain test: 20 scans in a row at 20% overlap with no loop closure, then with one tag revisit. Report drift growth per scan and recovery after the revisit.

## TP5. Component tests

| ID | Component | Test | Pass |
|---|---|---|---|
| K1 | Fiducials | Tag pose vs. range (2–40 m) and viewing angle (0–80°) | Error model fit; ambiguous detections rejected; covariance grows with range |
| K2 | Kinematics/odometry | Integrate with calibrated noise over a 100 m path | Drift matches modelled covariance within 2× |
| K3 | Floor plane | Tilt platform by 0–3°; add 2 cm floor texture | z/roll/pitch recovered to within 0.1°; floor removal leaves object points intact (> 99% retained) |
| K4 | Normals | Noise sweep N0–N3 | Normal angle error p95 < 15° at N2 for voxel ≥ 2.5 cm |
| K5 | ICP | Basin of convergence: random initial error 0–30 cm, 0–10° | Report success rate vs. initial error; compare point-to-point, point-to-plane, GICP, regularized |
| K6 | Global registration | FPFH+RANSAC, FGR, TEASER++ on C1 and C2 with 0–90% outlier correspondences | Report success rate and time; used only as fallback |
| K7 | Robust kernels | Add 0–20% outlier points | Error vs. outlier fraction curve; Tukey/Huber compared |
| K8 | Pose graph | Inject 1–5 false loop closures | Switchable/PCM rejects ≥ 95% of false ones and keeps ≥ 90% of true ones |
| K9 | Regularization | Sweep λ in `(H + λP⁻¹)` on C3 cases | Pick λ that gives no slide in degenerate DoF and < 10% accuracy loss in well-conditioned DoF |
| K10 | Time sync | Offsets of 0–50 ms at 1 m/s | Report error growth; check the residual-vs-speed detector |
| K11 | Extrinsics | 0–2° / 0–5 cm sensor extrinsic error | Graph-estimated offset recovers within 30% when enabled |

## TP6. Failure detection and rescan tests
For each row in §7 of the design, inject the fault and check detection and action:

| Fault | Injection | Expected detection | Expected action |
|---|---|---|---|
| Local minimum | Prior offset 40 cm, 15° | Perturbation test disagrees | Reject edge or fall back to prior |
| Weak geometry | Scan of a flat wall only | Conditioning flag | Rescan request with a viewpoint along the weak axis |
| Low overlap | See C4 | Overlap gate | Intermediate-scan request |
| False loop | Wrong global registration result | PCM/switchable | Loop off, logged |
| Symmetry | See C3 | Multi-start clusters ≥ 2 | Ambiguity report plus landmark request |
| Bad data | Drop 80% of points, or add heavy noise | Point count/noise gate | Discard, retake |
| Drift | 0.1°/m heading bias | Loop/tag residual | Loop-closing scan request |
| Coverage hole | Remove a view | Coverage metric | Targeted rescan |

Pass criteria: ≥ 95% of injected faults detected; false-alarm rate on clean N1/N2 runs ≤ 5% of edges; every request names a viewpoint region and the metric that triggered it. Also measure rescan efficiency: number of rescans to reach coverage and accuracy targets, versus a fixed full-rescan strategy.

## TP7. Baseline vs. higher-performance option (ablation)

Run C1–C4 under N2 and N3 for: (B0) priors only, no registration; (B1) baseline without floor/tag factors; (B2) baseline (design §4); (B3) B2 plus lidar-inertial odometry; (B4) B3 plus global registration loop closure; (B5) B4 plus joint extrinsic calibration and multiway refinement. Report accuracy, completeness, failure rate, run time per scan. Adopt an option only if it improves p95 error or failure rate by a margin larger than the seed-to-seed spread, and does not raise the false-closure rate.

## TP8. Reporting
- One table per case: median/p95 pose error, cloud-to-mesh accuracy and completeness, loop residual, gate-failure counts, rescans, time.
- Plots: error vs. overlap, error vs. initial offset, error vs. noise level, covariance coverage, Hessian eigenvalue spectrum for symmetric cases.
- Archive per run: seed, config, accepted/rejected edge log, final graph, quality report.
- Initial numeric targets in this plan are recommendations, to be re-set after the first baseline run and the covariance calibration (TP3).

## TP9. Facts used from the sample scan
Measured read-only from `data/official/scan.ply`: 297,459 points, extent about 62.2 × 4.6 × 12.6 (units assumed metres), median nearest-neighbour spacing 2.0 cm, p99 3.0 cm, two sensor ids (1,113 and 296,346 points). Use these only to size voxel (2.5–5 cm), density and extent in C2, not as an accuracy reference.
