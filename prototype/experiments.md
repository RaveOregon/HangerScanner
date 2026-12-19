# Small prototype experiment matrix

Design only. No submission code. Config: `prototype/config/small.json` (all numbers below are read from it). Date: 2026-12-18.

## Scope and sources

Layout (prototype/README.md): 1 TLS/search unit, 2 crane fine, 4 ground fine on 4 low bots, 1 crane tracker candidate; ground poses down to 0.4 m. The time model's own "S" (2 search, 3 crane, 2 ground bots) differs, so its minutes are not comparable. T3 reruns its formulas with this layout.

Inputs reused:
- Sensor budget (docs/design/sensor_error): 3 mm coverage rule, sigma_total 1.32 mm = sensor 0.8 + pose 1.05 (RSS), spacing <= 2 mm.
- Time (docs/design/time_model): equations, coverable 0.85, rescan 1.15, kill thresholds, 48/30 min.
- Visibility (docs/design/visibility): 787 crane+fixed 58.3% to 81.0% with ground (+22.7 pp), underside 0 to 96-100% with ground, low (0.4 m) poses decide gaps under objects.
- Pose (docs/design/pose_options.md): anchor bar p95 1.5 mm (Small), TLS vs tracker decision rule.
- Continuous (docs/design/external_reports/continuous_scanning.md): MotionCam-like can move, Zivid-like cannot, skew = v x acquisition, sync error = v x dt.

Assumptions that are mine, not measured (each is a config key, so each can be swept):
- MotionCam-like noise (vendor "accuracy" <0.6 mm used as a sigma bound), range 0.5-1.6 m, footprint reference distance 1.6 m, angular spacing 4.0e-4.
- Anchor sigma slopes: TLS 0.35 + 0.04 d mm, tracker 0.35 + 0.01 d mm. Chosen so the TLS p95 is 1.5 mm at 10 m (the Small bar) and tracker p95 about 1.3 mm at 30 m. T4 tests sensitivity to them, and the on-site test in pose_options.md section 4 must replace them.
- Scorer is nearest-point within 3 mm, coverage target 80%. Confirm against the real scorer.

## Rules for every test

- Simulation truth (STL, `actual_pose`) lives in simcore and the scorer only. estimation and planner get estimated poses and sensor points.
- Seeds: master 20261218, set {11, 23, 37, 41, 53}. Sub-seed = sha256(master:seed:test:cell) mod 2^32, one Generator per cell. Medium set adds 61, 73, 89, 97, 101.
- A threshold applies to the median over seeds unless it says "worst seed". Any kill threshold hit in any seed is a kill.
- Total Small runtime budget 25 min on a laptop (T1 3, T2 8, T3 1, T4 3, T5 10). Use numpy, scipy, trimesh, pyembree; subsample samples (10k synthetic, 50k 787) as in the visibility study.
- Output directory `prototype/results/small/{run_id}/`, run_id = `small_{git_short_sha}_{timestamp}`. Files are listed at the end.

## Parameter ranges (summary)

| Group | Zivid-like (LR110) | MotionCam-like (M+) |
|---|---|---|
| Stand-off sweep (m) | 0.7, 1.0, 1.2, 1.5, 1.7 | 0.5, 0.8, 1.0, 1.3, 1.6 |
| Range limit (m) | 0.7-1.7 | 0.5-1.6 (assumed) |
| Footprint at ref | 1.09 x 0.85 m at 1.1 m | 1.317 x 0.951 m at 1.6 m (assumed) |
| Sigma (mm) | dark 0.10/0.21/0.50 and 750 lux 0.16/0.43/1.75 at 0.7/1.0/1.5 m | 0.30 / 0.45 / 0.60 base-scaled with distance; lux multiplier 1.0/1.5/2.5 |
| Spacing (mm per m) | 0.407 | 0.40 (assumed) |
| Acquisition / capture | 0.015-0.8 s / 0.03-1.0 s, base 0.2 / 0.5 | 10 ms / 50 ms frame |
| Moves during capture | no | yes; skew corrected / partial / uncorrected |
| Incidence | <= 60 deg, sigma/cos capped 2x | same |

| Path | Crane | Ground |
|---|---|---|
| Family | lawnmower along x or y, overshoot 0.65 m off object | floor grid 2 m, ring 1.5 m, underside entry lanes |
| Speed (m/s) | 0.2, 0.35, 0.5, 0.67 | 0.3, 0.5, 0.8 |
| Accel (m/s2) | 0.15, 0.2, 0.35 | 0.3 |
| Settle (s) | rigid 2-8, hung 5-15 | 0.3-1.0 |
| Heights / stand-off | 1.0, 1.5 m above local top | 0.4, 1.0, 2.0 m |
| Overlap | 0.25, 0.30, 0.40 | same |
| Clearance | 0.3 m, clear column above | 0.3 m, bot separation 1.0 m |

| Pose scenario | Anchor sigma (normal / lateral, mm) | Notes |
|---|---|---|
| P0 perfect | 0 / 0 | isolates sensor and visibility |
| P1 TLS + targets | 0.35+0.04d / 0.5+0.06d, d in 5, 10, 20, 30 m | 5% slide events, drift 0.05 mm/sqrt(m), orientation 0.005 deg |
| P2 tracker stop-and-go | 0.35+0.01d / same, d in 10, 20, 30, 60 m | needs line of sight, 10-30 s per stop, 0.01 deg |
| P3 dead reckoning + ICP | ground 60 mm / 4 deg, crane 15 mm | negative control, must fail |
| P4 stress | P1 x 2, 0.03 deg | break-even sweep factors 0.5 to 4 |

Noise extras: timestamp error 1 us / 1 ms / 10 ms, angular error 0 / 0.005 / 0.01 / 0.03 deg, ambient dark / 750 lux.

Objects: b787_10 (primary), table_overhang x2, hollow_side_cave x2, tall_pole x2, L_shape x2 (stress), small_cube x1 and flat_plate x1 (controls where ground should add nothing).

## Tests

### T1 Sensor spacing and noise

Question: which sensor mode and stand-off give sigma_s <= 0.8 mm and spacing <= 2 mm with a usable view area?

Scene: 1 x 1 m plane. Grid: mode x stand-off (5) x incidence (0, 30, 45, 60) x ambient (2) x sigma scale (low/base/high) x 5 seeds, 200k points per cell. Search lidar is included as a control.

Metrics, per cell:
- `sigma_s_mm`: std of normal residual after plane fit.
- `spacing_p95_mm`: 95th percentile nearest-neighbour distance in the plane.
- `footprint_m2`: projected FOV area at stand-off, clipped to range.
- `plane_coverage_3mm`: fraction of plane samples with an output point within 3 mm.
- `plane_rms_mm`: RMS point-to-plane distance.

Pass (incidence <= 45): sigma_s <= 0.8 mm, spacing_p95 <= 2.0 mm, plane_coverage_3mm >= 0.99, plane_rms <= 0.8 mm. Cell kill: sigma_s > 1.2 mm or plane_coverage_3mm < 0.95. A cell is "usable" if it passes in dark at base sigma; passing only at 750 lux-free conditions is tagged conditional (lighting unknown).

Mode kill: no usable cell with view area >= 1.0 m2 (below that, the time model puts Small far beyond 48 min even at best settle). Search lidar must score plane_coverage_3mm < 0.05 (sanity control). View area >= 1.9 m2 is needed for 48 min with stop-and-go (time_model: S needs ~2 m2); smaller views require continuous capture to reach 48 min.

Prediction to check: LR110 passes in dark to about 1.5 m (footprint ~1.7 m2) and to about 1.1 m at 750 lux (~1.1 m2). A failure of either is a finding.

### T2 Visibility

Question: do the Small sensor set and poses reach enough surface, and does the ground layer earn its place?

Poses: crane lawnmower grid at stand-off 1.0 and 1.5 m, nadir plus four 40 degree obliques; ground ring and floor grid at 0.4 / 1.0 / 2.0 m, directions inward / up45 / down45 (grid also up90). Visible = in range, in FOV, incidence <= 60 deg, ray not blocked by object or hangar (Embree), pose >= 0.3 m from geometry. Sensor ranges come from T1 usable cells. P0 only.

Variants: crane_only, crane_plus_ground, ground_low_only (0.4 m), ground_no_low (1.0 and 2.0 m). Also a TLS check: 3 stations, fraction of anchor targets visible.

Metrics: `fine_visible_frac` (area-weighted), `ground_add_pp` = crane_plus_ground minus crane_only, `underside_frac` (normal z < -0.5), per-height add, `collisions`, `tls_target_visibility_frac`.

Pass: b787 fine_visible_frac >= 0.75; ground_add_pp >= 15; underside_frac >= 0.90 on table, cave, L_shape x2; controls add <= 1 pp; collisions = 0; TLS target visibility >= 0.95.
Kill: b787 fine_visible < 0.65 or ground_add < 5 pp (the visibility study's gate); underside < 0.50; any collision.

Reference: the prior study had 20 fixed sensors, so Small crane_only is expected below its 58.3%. Treat 0.75 as the whole-set requirement, not a regression target. The underside entry protocol is unvalidated; T2 only tests geometric reachability.

### T3 Continuous versus stop-and-go timing

Question: which pairing meets 48 min (stretch 30) at the Small layout, and is continuous scanning valid and worth it?

Pairings: Z_stop (Zivid-like everywhere, stop-and-go), M_stop, M_cont, hybrid (MotionCam-like crane continuous, Zivid-like ground stop-and-go), Z_cont (negative control, expected invalid).

Model (from time_model and continuous_scanning):
- Stop: N x (t_move + settle + capture) x 1.1 + transit, t_move = d/v + v/a if d >= v^2/a else 2 sqrt(d/a). Step = sqrt(view area) x (1 - overlap).
- Continuous: L/v + turns x turn_time + segments x (v/a + shaping), ramps discarded.
- Crane share 0.5 or 0.6; crane efficiency 0.85; ground deconfliction 0.88 for 4 bots; rescan 1.15; coverable 0.85; serial 120 s search + 60 s plan + 120 s registration + 10 s per 100 M points. Scan time = max(crane, ground) + serial.
- View area from T1 footprint x 0.75.

Grid: crane speed (3) x crane settle (4) x ground settle (3) x overlap (3) x skew correction (3) x timestamp error (3) x crane share (2) x turn time (3), per pairing.

Metrics: `total_min`, `crane_min`, `ground_min`, `n_views`, `skew_mm` = v x acquisition x residual fraction, `ts_pose_mm` = v x dt, `discard_frac`, `speedup_vs_stop`, `valid`.

Pass: total <= 48 min (stretch 30). Continuous is valid only if skew_mm <= 0.3, ts_pose_mm <= 0.3, discard_frac <= 0.35.
Kill: continuous when speedup vs stop-and-go < 1.5, or MotionCam-like skew > 1.0 mm; Zivid-like continuous always; stop-and-go when total > 48 min at every grid point with best settle.

Prediction to check: the continuous report claims crane time drops 5-7x. A speedup under 3 on this layout contradicts it and goes in the gate report.

### T4 TLS versus tracker anchoring

Question: which anchor reference keeps the world-anchor term within the pose budget, and how much margin is there?

Scene: b787 patches, plus a 1 x 1 m featureless flat panel and a curved panel. Scenarios P1, P2, P3, P4. 30 patches per distance bin, bins 5/10/20/30 m (TLS) and 10/20/30/60 m (tracker), target blocking 0% and 30%, anchor sigma factors 0.5-4, 5 seeds. Tracker runs use ray line-of-sight against object and hangar.

Metrics: `p95_normal_offset_mm` per bin, `max_run_mm`, `slide_gt_1mm_frac`, `los_fail_frac`, `stop_overhead_s`, `break_even_factor` (largest sigma factor at which T5 coverage still passes, run on a reduced T5 on b787 only).

Pass: TLS p95 <= 1.5 mm within 10 m, max run <= 2.5 mm, slide fraction <= 0.10. Tracker p95 <= 1.3 mm to 30 m, los_fail <= 0.20, stop overhead <= 30 s.
Kill: TLS p95 > 2.5 mm within 10 m or slide fraction > 0.20. Tracker los_fail > 0.35 or p95 > 2.0 mm at 30 m. P3 must fail, which confirms anchoring is needed.

Decision (from pose_options.md): TLS for Small if it passes. Tracker if TLS p95 exceeds 2 mm anywhere, with tracker stops <= 30 s and SMR-frame error <= 1 mm. If both fail, re-scope Small. The simulation checks consequences of assumed sigmas; real sigmas still need the on-site measurement.

### T5 End-to-end coverage, RMS, collisions

Question: does a planned Small run produce a cloud that scores?

Runs (each x 7 objects x 5 seeds): E_base_cont_P1, E_base_stop_P1, E_hybrid_P1, E_best_P2, E_best_P0, E_best_P3 (best pairing from T3).

Pipeline: planner uses search lidar only (no truth). Sensors produce points with T1 noise and the scenario pose noise. Estimation gets estimated poses, registers (ICP on overlap plus anchor), voxel-downsamples to 3 mm, writes PLY. The scorer reads truth afterwards.

Metrics:
- `coverage_3mm`: truth samples (non-floor) with nearest output point <= 3 mm.
- `coverage_3mm_visible`: same over samples visible per T2 (separates planner/registration loss from unreachable surface).
- `rms_mm`: RMS distance of output points within 10 mm of truth.
- `p95_mm`, `outlier_frac` (> 10 mm).
- `collisions`: poses or swept segments under 0.3 m clearance or intersecting object, hangar or another bot.
- `scan_min` (from T3 model), `peak_ram_gb`.

Pass: coverage_3mm median >= 0.80, worst seed >= 0.75; rms median <= 1.3 mm, worst seed <= 1.6 mm; p95 <= 2.6 mm; outlier_frac <= 0.02; collisions = 0; scan_min <= 48; peak RAM <= 8 GB. At least b787 and 4 of 6 synthetic objects.
Kill: coverage median < 0.60; rms median > 2.0 mm; any collision in any seed; scan_min > 60.
Controls: P3 coverage must fall below 0.60. Attribution: P0 pass with P1 fail means anchoring; P0 fail means sensor, visibility or planner.

## Execution order

1. T1 sensor spacing and noise (analytic plus small raycast, 3 min, no geometry load).
2. T2 visibility, using T1 stand-offs.
3. **Gate G1** (after T1 and T2).
4. T3 timing, using T1 view areas.
5. Gate G2.
6. T4 anchoring.
7. Gate G3.
8. T5 end-to-end, with the T3 best pairing and the T4 chosen anchor.
9. Gate G4, then escalation check.

T1 and T2 come first because they are cheap and every later test uses their stand-offs and view areas. T3 precedes T4 because it can kill a whole sensor/mode family before any pose modelling. T5 runs last because it is the only test that consumes everything.

## First decision gate (G1)

Run T1 and T2. Continue only if all hold:
- At least one mode has a usable T1 cell (dark, base sigma) with view area >= 1.0 m2.
- 787 fine_visible_frac >= 0.75 and ground_add_pp >= 15.
- underside_frac >= 0.90 on table, cave and L_shape x2 with 0.4 m poses.
- collisions = 0.

Kill: no 1.0 m2 usable cell; or 787 fine-visible < 0.65 or ground add < 5 pp; or any collision. On kill, fix stand-off or poses and rerun T1 and T2 once, then re-scope Small. The time model already says Small needs about 2 m2 views for 48 min with stop-and-go, so a G1 pass with views only 1.0-1.9 m2 moves the decision to T3: Small then survives only with a continuous-capable mode.

## Escalation to Medium

All must hold on the Small seed set:
- G1 to G4 continue, with no kill threshold hit in any seed.
- T5 coverage_3mm median >= 0.85 on b787 under P1 or P2 (5 pp margin).
- T4 break-even anchor sigma factor >= 2.0.
- peak RAM <= 4 GB (Medium raw volume is roughly 2x).

Then author `prototype/config/medium.json` as small.json with these deltas:
- Layout: 3 search, 5 crane fine, 6 ground bots with 6 ground fine, 2 tracker candidates. The time model's M is 13 sensors (2 search); reconcile with the organizers' Medium first.
- Seeds: the 10-seed medium set.
- Objects: b787 plus x4 synthetic stress objects.
- Anchor: bar p95 normal 1.2 mm, anchor distance up to 15 m.
- Crane stand-off 1.5, 2.0, 3.0 m. Neither fine-sensor family is specified at 3 m, so stand-offs above 1.7 m need a TLS-class sensor or a close-range positioner, otherwise stay at <= 1.7 m.
- Pass: scan_min <= 48, coverage median >= 0.80, rms median <= 1.2 mm.

If any precondition fails, stay in Small and change one parameter group before rerunning only the affected test.

## Output files (`prototype/results/small/{run_id}/`)

- `run_manifest.json`: config hash, seeds, git sha, library versions, wall time per test.
- `t1_sensor_cells.csv`, `t1_usable_modes.json`.
- `t2_visibility.csv`, `t2_poses.csv`.
- `t3_timing.csv`.
- `t4_anchoring.csv`, `t4_summary.json`.
- `t5_end_to_end.csv`, `t5_collisions.csv`, `t5_merged_b787_10_seed11.ply`.
- `gate_report.json`: per gate, measured values, thresholds, verdict (continue / kill), median and worst seed.
- `escalation.json`: only when G1 to G4 all continue.

Column lists are in `outputs.files` in small.json.

## Not covered

- No hardware measurement; every sigma slope, MotionCam-like range and footprint is an assumption listed above.
- Battery, charging, planning latency, bot-to-bot deconfliction beyond a 1 m separation, and the underside entry safety protocol are not modelled.
- The real scorer and the organizers' Small/Medium definitions are unconfirmed.
- Thresholds not taken from a repo document (coverage 0.75 visible, RMS 1.3/1.6 mm, p95 2.6 mm, 8 GB, skew/timestamp 0.3 mm, discard 0.35, speedup 1.5) are my choices derived from the 1.32 mm sigma budget and should be reviewed before the first run.
