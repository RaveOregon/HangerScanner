# Pose-anchoring experiment (design simulation)

Design simulation with explicit assumptions. It is not hardware validation.

Run: `.venv\Scripts\python.exe prototype/experiments/pose_anchor.py` (about 85 s; `--quick` about 9 s).
Tests: `.venv\Scripts\python.exe -m pytest prototype/tests/test_pose_anchor.py`.
Outputs in `prototype/experiments/results/`: `pose_anchor_grid.csv` (main grid), `pose_anchor_incidence.csv`,
`pose_anchor_smr_baseline.csv`, `pose_anchor_summary.json` (thresholds and assumptions).

## Model

- Scene: featureless flat panel (plane z = 0). A 0.2 x 0.2 m patch is scanned from stand-off L (the lever arm) at
  incidence 45 degrees. Sensor ray noise 0.8 mm. The `Stitcher` places points with the ESTIMATED pose only.
- Metric: rigid normal offset = mean z of the stitched patch, |.| over 400 trials per cell, p50 and p95.
  On a featureless plane lateral slip is unobservable, so only normal motion counts.
- Coverage: `estimation.score_cloud` 3 mm coverage of the patch footprint, mean of 20 trials per cell
  (each trial is nearly all-or-nothing, so cell values are noisy at about +-0.05).
- TLS-like patch anchoring: `inject_pose_noise(sigma_t = f*(0.35+0.04 d) mm, sigma_r = theta)`. The anchor acts at the patch,
  so it does not grow with L. It has no tilt term from the TLS patch fit, so it is optimistic on tilt.
- 3-SMR tracker: three SMRs on the sensor head (0.5 m triangle, centroid 0.15 m behind the sensor origin), each measured
  with isotropic sigma = f*(0.35+0.01 d) mm, independent between SMRs. Pose = Kabsch fit, then the same theta term.
- f is the anchor-error factor (0.5 to 4). theta is extra orientation error (0.01 or 0.03 deg). Distances 5, 10, 20, 30 m.
- The anchor sigma slopes are the design assumptions from `prototype/experiments.md` (T4), not measurements.
- Pass = p95 <= 1.5 mm (Small pose bar) and mean 3 mm coverage >= 0.80.

## Measured thresholds (anchor factor 1, 45 deg incidence)

Largest tested distance where every distance up to it passes (0 = fails at 5 m):

| lever arm | TLS theta 0.01 | TLS theta 0.03 | tracker theta 0.01 | tracker theta 0.03 |
|---|---|---|---|---|
| 0.5 m | 10 m | 5 m | 10 m | 10 m |
| 1 m | 10 m | 5 m | 0 | 0 |
| 2 m | 5 m | 0 | 0 | 0 |
| 4 m | 5 m | 0 | 0 | 0 |

Lever 2 m, p50 / p95 mm (theta 0.01 | 0.03):

| d | TLS | tracker |
|---|---|---|
| 5 m | 0.38 / 1.09 \| 0.60 / 1.73 | 1.10 / 3.23 \| 1.32 / 3.48 |
| 10 m | 0.54 / 1.62 \| 0.61 / 2.13 | 1.37 / 3.80 \| 1.36 / 3.96 |
| 20 m | 0.80 / 2.35 \| 0.91 / 2.65 | 1.67 / 4.63 \| 1.82 / 5.08 |
| 30 m | 1.07 / 2.89 \| 1.07 / 3.23 | 1.99 / 5.24 \| 1.93 / 5.87 |

- TLS p95 is set by the anchor term (about 2 sigma). Lever arm adds little at 0.5 to 1 m and 0.1 to 0.2 mm p95 at 2 to 4 m
  (orientation term); theta 0.03 raises TLS p95 by 0.4 to 0.6 mm at 5 to 10 m (0.01: 1.09/1.62; 0.03: 1.73/2.13 at 2 m).
- Tracker error is dominated by the SMR triangle: sigma_SMR / baseline gives rotation error, multiplied by the lever arm.
  At 2 m and a 0.5 m triangle it is 3.2 to 5.2 mm p95, worse than TLS at every distance, and it does not reach 3 mm
  coverage 0.80 at 30 m. At 10 m and 2 m lever, SMR baseline sweep (p95 mm, theta 0.01): 0.25 m 6.96, 0.5 m 3.96, 1 m 2.13, 2 m 1.18.
  At 30 m: 10.1, 5.6, 2.7, 1.7. Only a roughly 2 m triangle gets the tracker near the bar, which is not a Small crane head.
- Orientation sensitivity (lever 2 m, 10 m, 45 deg): TLS p95 1.48 (0.01) vs 2.08 (0.03); at normal incidence 1.47 vs 1.40
  (the effect needs oblique viewing, 60 deg gives 1.56 vs 2.34). Tracker is insensitive to theta here (4.09 vs 4.09) because the SMR term dominates.
- Break-even anchor factor (`pose_anchor_summary.json`): TLS at theta 0.01, lever 0.5 m passes up to f = 1.0 at 10 m and 0.5 at 20 to 30 m.
  At lever 2 m, f = 0.5 at 10 to 20 m. The tracker at lever 2 m passes at no tested factor.

## Verdict (under these assumptions)

- Small TLS-only survives only conditionally: within 10 m with lever arm <= 1 m and orientation error <= 0.01 deg,
  or within 5 m at lever 2 to 4 m. It fails at 0.03 deg with lever >= 2 m, and beyond 10 m at factor 1 (p95 2.1 to 2.9 mm at 20 to 30 m).
- Tracker anchoring does not survive with a 0.5 m 3-SMR triangle at lever >= 1 m. It survives only at 0.5 m lever, within 10 m.
  It is not better than TLS at 10 m or less.
- Not tested: correlated tracker errors, SMR line-of-sight loss, TLS tilt error, ICP refinement, real panel reflectivity, multiple patches.
  Tracker result depends strongly on the assumed SMR geometry and independent-SMR noise.
