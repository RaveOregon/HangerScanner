# Pose estimation and scan stitching for unknown objects

Scope: how the pipeline recovers sensor/robot poses and stitches multi-view, multi-platform scans of an unknown object under realistic noise. Hard rule: **ground-truth robot and sensor poses are never available to the pipeline.** Only the simulator's noisy measurements (encoders, IMU, lidar/camera returns, fiducial detections) and the pipeline's own estimates may be used. Ground truth is allowed only in the offline scorer.

Labels: **[Measured]** = observed in this repo in this session. **[Source]** = claim taken from the cited literature. **[Rec]** = recommendation or design decision, not yet validated here.

## 1. Measured facts about `data/official/scan.ply` (read-only inspection)

- **[Measured]** Binary little-endian PLY, 297,459 vertices, fields `x,y,z` (float32) and `sensor` (uint8). All values finite. File size 3,867,171 bytes. No normals, no per-point timestamps, no per-point pose.
- **[Measured]** Extent: x −33.01…29.20 (62.2), y −2.16…2.44 (4.6), z 4.44…17.02 (12.6). Units are not stated in the header; metre scale is assumed because the 62 m span matches an aircraft-scale object. **[Rec]** Confirm units in the task statement.
- **[Measured]** `sensor` takes values 0 (1,113 points) and 1 (296,346 points). Sensor 0 sits in a small box (x −29.5…−28.6, y −0.97…−0.32, z 4.44…5.21). Sensor 1 spans the whole extent. Z is strongly clustered: 282,466 points in z 6.95–8.21, 13,470 in 5.69–6.95, 1,113 in 4.44–5.69, 410 above 15.76, and none in 8.2–15.8.
- **[Measured]** Nearest-neighbour spacing (20,000 random samples, k=2): median 0.0204, mean 0.0210, p10 0.0152, p90 0.0298, p99 0.0301. So the cloud is roughly 2 cm spaced, with a tight upper bound near 3 cm. That suggests a regular scan pattern, not random sampling.
- **[Rec]** Treat the file as a format and density reference only (the repo's `assumptions.md` calls it a sample submission). It tells us a final output at about 2 cm spacing over a 60 m object is about 3×10^5 points, so voxel sizes of 2–5 cm are appropriate for registration, and a point-to-plane normal needs at least 5–10 points within about 10 cm.
- **[Measured, from `docs/assumptions.md`]** The sample 787 mesh is approximate and must never be read at test time. The registration design therefore cannot use any object CAD prior.

## 2. Coordinate frames

| Frame | Definition | Notes |
|---|---|---|
| `W` (world/hangar) | Z up, origin fixed by the hangar floor and a surveyed or fiducial datum | Final output frame. Gravity is known (from IMU or floor). |
| `F_i` | Fiducial i (AprilTag-style marker, floor or wall mounted) | Pose in `W` is either surveyed or estimated by the SLAM graph. |
| `B_k` | Robot/platform k body (crane carriage, ground arm base, drone) | Pose `T_W_Bk(t)` is the estimated quantity. Never read from the simulator. |
| `S_k,j` | Sensor j on platform k (lidar, Zivid, line scanner) | Extrinsic `T_Bk_Skj` is calibrated once and refined in the graph. |
| `O` (object) | Arbitrary frame set by the first accepted scan | Object is unknown, so no object CAD frame. Mapped to `W` through the same graph. |

Per-scan transform chain: `p_W = T_W_Bk(t) · T_Bk_Skj · p_S`. Errors compound: base-pose error, extrinsic error and time-sync error all land in `p_W`. At 30 m range, 0.1° of heading error is about 5 cm of lateral error. **[Rec]** Budget the heading error explicitly; it dominates for long baselines.

## 3. Methods compared

Numbers marked [Source] are typical published ranges, not measured here.

### 3.1 Fiducial localization
- AprilTag/ArUco-style tags give a full 6-DoF pose per detection with no drift. [Source: Olson 2011; Wang & Olson 2016]. Accuracy falls with range and with viewing angle; the out-of-plane rotation is the weak axis (planar-pose ambiguity) [Source: Wang & Olson 2016; Schweighofer & Pinz 2006].
- Strong for cross-platform alignment: every platform that sees the same tag shares a drift-free anchor.
- Weak: tags need line of sight, may be occluded by the object, and a single tag far away gives centimetre-to-decimetre rotation error.
- **[Rec]** Use tags as graph priors with a covariance that grows with range and obliquity, never as hard constraints. Reject ambiguous detections (two near-equal reprojection minima). Place at least 4 tags non-coplanar-ish (floor plus wall) so all 6 DoF are constrained.

### 3.2 Odometry
- **Wheel/joint encoders:** smooth and high-rate, but slip and calibration error cause unbounded drift. Rotation error is the main problem. For a fixed-base arm or a crane on a rail, forward kinematics is far better than wheel odometry, with the error limited to calibration and joint backlash. **[Rec]** Treat kinematic chains as measurements with calibrated covariance, and estimate the kinematic calibration terms in the graph.
- **Visual/visual-inertial odometry:** good on textured scenes; poor on a bare hangar floor and smooth fuselage. Scale is observable with IMU [Source: Forster et al. 2017 preintegration].
- **Lidar/LiDAR-inertial odometry (LOAM, LIO-SAM, FAST-LIO2):** robust to lighting; drift is typically a small percentage of distance travelled [Source: Zhang & Singh 2014; Shan et al. 2020; Xu et al. 2022]. Degrades in featureless corridors/open floors (degeneracy) [Source: Zhang, Kaess, Singh 2016].
- **[Rec]** Baseline uses kinematics plus IMU-gravity plus tags. The upgrade adds lidar-inertial odometry as an extra relative-pose factor, not as the single source of truth.

### 3.3 SLAM
Full SLAM jointly estimates trajectory and map. Filter-based (EKF, ESKF) are cheap but linearize early. Smoothing-based (factor graphs, iSAM2, g2o, GTSAM) relinearize and handle loop closures better [Source: Kaess 2012; Kümmerle 2011; Dellaert & Kaess 2017]. **[Rec]** Use a factor graph, because scans are a small number of keyframes (tens to hundreds), not a real-time stream, so batch Levenberg-Marquardt is affordable.

### 3.4 Pairwise fine registration
| Method | Strength | Weakness |
|---|---|---|
| Point-to-point ICP [Besl & McKay 1992] | Simple | Slow convergence, sensitive to outliers |
| Point-to-plane ICP [Chen & Medioni 1992; Rusinkiewicz & Levoy 2001] | Faster convergence, good on smooth surfaces | Needs normals; slides along planes and cylinders |
| Generalized-ICP [Segal et al. 2009] | Plane-to-plane, robust to normal noise, supplies a covariance-like term | Heavier; parameter k |
| NDT [Magnusson 2007] | Smooth cost, wide basin | Cell-size tuning |
| Colored/multi-scale ICP [Park et al. 2017] | Resolves sliding using colour | Needs reliable colour |

**[Rec]** Use multi-scale (coarse-to-fine voxel 20→10→5→2.5 cm) point-to-plane ICP with a robust kernel (Tukey or Huber), a correspondence distance schedule tied to the prior uncertainty, and normal-compatibility gating (reject pairs above about 30–45° normal angle).

### 3.5 Global (coarse) registration
- FPFH features plus RANSAC [Source: Rusu et al. 2009; Fischler & Bolles 1981]. Works on distinctive geometry; fails on repeated structure and large outlier fraction.
- Fast Global Registration [Zhou et al. 2016]: faster, graduated non-convexity; sensitive to noise.
- TEASER++ [Yang et al. 2020]: certifiable, tolerates >95% outlier correspondences; needs putative correspondences.
- 4PCS/Super4PCS [Aiger 2008; Mellado 2014]: no features, works on low-structure clouds, slower.
- **[Rec]** When a prior (kinematics/tags) exists, **do not run global registration first**. Use the prior as the initial guess and run global registration only as a fallback when ICP fails its checks, or between non-adjacent scans for loop closure. The prior shrinks the search from 6-DoF to a small ball.

### 3.6 Pose-graph refinement and loop closure
- Nodes: keyframe poses. Edges: odometry/kinematic, ICP relative poses (with covariance), fiducial priors, floor-plane priors, loop closures [Source: Grisetti et al. 2010; Kümmerle 2011].
- Robust backends guard against false loop closures: switchable constraints [Sünderhauf & Protzel 2012], max-mixtures [Olson & Agarwal 2013], graduated non-convexity [Yang et al. 2020b], consistency checks such as PCM [Mangelson 2018].
- Multiway registration with a pose graph and line processes is available in Open3D [Choi, Zhou, Koltun 2015].
- **[Rec]** Every ICP edge enters with a Huber/Cauchy kernel. Loop closures are added only after a geometric verification pass (overlap, residual, covariance consistency) and are accepted only if consistent with the other loops.

### 3.7 Floor-plane constraint
- Hangar floor is flat and known to be horizontal in `W` (the hangar STL is an official asset and may be used as environment prior; it is not the object). A plane factor on floor points constrains z, roll and pitch of every scan that sees the floor, which are exactly the DoF that lidar/ICP drift most in. It does not constrain x, y, yaw.
- **[Rec]** Fit the floor per scan (RANSAC, then least squares) and add a plane-to-plane factor on `(n, d)`. Use gravity from the IMU as a second independent check. Remove floor points before object ICP, because large floor patches dominate ICP and lock it into sliding along the plane.

### 3.8 Uncertainty-regularized registration
- Problem: ICP is under-determined along flat/cylindrical directions. Degeneracy shows up as small eigenvalues of the Gauss-Newton Hessian `H = JᵀJ` [Source: Zhang, Kaess, Singh 2016; Gelfand et al. 2003 on geometric stability; Censi 2007 on ICP covariance].
- Regularization: solve `(H + λ·P⁻¹) δ = −g`, where `P` is the prior covariance from kinematics/tags. In well-constrained directions the data wins; in degenerate directions the solution stays at the prior (a "solution remapping" or projection approach, [Source: Zhang 2016; Hinduja 2019; Tuna et al. 2023 X-ICP]).
- Output of each registration: `(T, Σ, flags)` with Σ from the Hessian. Mis-scaled Σ over-trusts ICP. **[Rec]** Inflate Σ by an empirical factor (calibrated in the test plan, §3 of the test plan), because ICP's analytic covariance is known to be optimistic [Source: Censi 2007; Brossard et al. 2020].

### 3.9 Summary of fit to this problem

| Technique | Role | Drift-free | Needs object features | Handles weak geometry |
|---|---|---|---|---|
| Fiducials | Absolute anchor, cross-platform | Yes | No | Yes (independent of the object) |
| Kinematics/IMU | Initial guess, prior covariance | No (bounded for fixed arms) | No | Yes |
| Lidar odometry | Relative pose | No | Environment features | Partly |
| Point-to-plane ICP | Fine pairwise | No | Yes | No, unless regularized |
| FPFH/TEASER | Recovery, loop closure | n/a | Yes | No |
| Floor plane | z/roll/pitch | Yes | No | Yes for 3 DoF |
| Pose graph | Fuse all | Reduces | n/a | Yes if priors present |

## 4. Baseline pipeline (recommended first implementation)

**Principle:** priors from kinematics and fiducials give each scan a good starting pose and a covariance. Registration refines only inside that uncertainty. A pose graph fuses everything. The pipeline is deterministic and has no learned parts.

### Data flow

```
raw sensor stream k (points, timestamps, encoders, IMU, tag detections)
  │
  ├─ 1 Preprocess per sensor
  │    deskew by motion during sweep, range gate, remove self-hits (robot mask),
  │    statistical + radius outlier removal, voxel downsample (2.5-5 cm),
  │    normals (k≈20-30 or radius 3×voxel), curvature, per-point sensor id
  │
  ├─ 2 Prior pose per scan: T_W_Bk(t) ~ N(μ, P)
  │    μ from forward kinematics + extrinsic calibration (+ IMU gravity)
  │    P from calibrated joint/encoder noise, grown with distance travelled
  │    tag detections in the same frame: PnP pose → fused into μ, P (§3.1)
  │
  ├─ 3 Separate floor/structure from object
  │    RANSAC plane (floor, normal within 5° of gravity) → floor factor (n,d)
  │    remove floor + known hangar structure using official STL of the *hangar* only
  │    remaining points = object candidates in frame W (using μ)
  │
  ├─ 4 Pairwise registration for neighbours in the scan plan
  │    init = relative prior; multi-scale point-to-plane ICP, robust kernel,
  │    normal gating; regularized by P (§3.8)
  │    outputs T_ij, Σ_ij, fitness, inlier RMSE, overlap, eigen-spectrum of H
  │    accept / reject by metrics in §6
  │
  ├─ 5 Pose graph (GTSAM or g2o; Open3D pose-graph for a first cut)
  │    nodes: keyframe poses (+ per-platform extrinsic offsets as optional nodes)
  │    factors: kinematic prior, tag, floor plane, ICP edges (Huber),
  │             loop closures (after verification, switchable)
  │    batch LM; recompute marginals
  │
  ├─ 6 Re-fuse
  │    transform each scan with the optimized pose, merge, voxel dedupe,
  │    optional final colored / point-to-plane polish on the merged cloud
  │
  └─ 7 QA and rescan decisions (§6, §7) → output cloud in W + per-scan quality report
```

### Cross-platform alignment (ground arm vs. crane vs. drone)
- Each platform has its own odometry and drift, so the platforms are tied together only through shared observations: common fiducials, the common floor plane and overlapping object geometry.
- **[Rec]** Order: (1) align every platform to `W` through tags and the floor; (2) register each platform's object scans to the others by ICP restricted to their overlap, with the prior from step 1; (3) add cross-platform edges to the graph with a larger kernel scale than same-platform edges (different sensors have different noise and density); (4) estimate a per-platform residual bias term only if cross-platform residuals show a consistent offset after graph optimization.
- Different sensors differ in density and noise. Resample both clouds to a common voxel size and weight residuals by the sensor's σ (point-to-plane residual variance = σ_sensor² + σ_pose-projected²).

### Noise and outlier handling
- Range-dependent noise: weight each point by `1/σ(r)²` (structured-light σ grows roughly with r²; time-of-flight lidar σ is roughly constant [Source: general sensor models; verify against the chosen sensor datasheets]).
- Outlier layers: sensor-level (mixed pixels, edge points, multipath: remove points with grazing incidence > ~75° or at depth discontinuities), correspondence-level (distance and normal gating), residual-level (Tukey kernel with scale from MAD), edge-level (switchable constraints, PCM).
- Dynamic or spurious objects (people, ladders): temporal consistency check across scans; points seen once and not confirmed by a second view are tagged low-confidence.

### Weak geometry
Detect with: (a) smallest eigenvalue of the normalized point-to-plane Hessian, (b) condition number, (c) the count of normals in each of the principal directions (a flat wall gives only one). If degenerate: constrain the weak direction with the prior covariance, fiducials, floor plane, or a different viewpoint (rescan with a viewpoint that adds normals along the weak axis).

## 5. Higher-performance option

Used when the baseline's quality gates fail or the object is large and weakly featured.

1. **Lidar-inertial odometry** (FAST-LIO2 or LIO-SAM) running on the search lidars for continuous relative-motion edges between object scans, with degeneracy-aware updates [Source: Xu 2022; Shan 2020; Zhang 2016].
2. **Global registration with verification** (FPFH + TEASER++, or Super4PCS on low-feature objects) for loop closure candidates. Candidates come from place recognition on the *environment*, not the object (Scan Context [Kim & Kim 2018]), plus overlap prediction from current poses.
3. **Joint extrinsic and kinematic calibration in the graph**, so systematic errors do not appear as scan-to-scan drift.
4. **Robust back end:** switchable constraints or GNC, with PCM to prune inconsistent loop sets.
5. **Hessian-aware (uncertainty-regularized) ICP with learned or calibrated covariance inflation**, and a Mahalanobis gate on every edge.
6. **Surface-level global refinement:** after the graph converges, run multiway colored/point-to-plane ICP over all overlapping scan pairs (Open3D multiway) or a bundle-adjustment-style joint refinement of all poses against the fused surface (surface-based consistency, similar to elastic fusion/"map-centric" methods [Whelan et al. 2015]).
7. **Next-best-view planning:** a view planner that picks the next pose to maximise the information gain of weak directions (the smallest Hessian eigenvectors) and coverage.

Cost: more code, more tuning, higher risk of false loop closures. **[Rec]** Ship the baseline first, then enable items one at a time and keep each only if the test plan shows a gain on the metrics in §6.

## 6. Quality metrics and acceptance gates

Per-pair registration (all computed without ground truth):

| Metric | Definition | Starting gate [Rec, tune in tests] |
|---|---|---|
| Fitness / overlap | inlier correspondences / points in the smaller cloud, at distance τ | ≥ 0.3 for adjacent scans, ≥ 0.15 for loop closure |
| Inlier RMSE | RMS point-to-plane residual of inliers | ≤ 1.5 × sensor noise at the median range |
| Overlap area | area of the overlap patch in m² | ≥ 0.25 m² (small object) or ≥ 2 m² (aircraft scale) |
| Hessian conditioning | λ_min/λ_max of normalized 6×6 point-to-plane Hessian | flag below 1e-3; degenerate below 1e-4 |
| Normal diversity | share of normals in each of the 3 principal axes | flag if any axis has < 10% of the normal mass |
| Prior consistency | Mahalanobis distance of (T_ICP vs. T_prior) under P | ≤ chi² 99% for 6 DoF (16.8); larger = suspect |
| Bidirectional check | register A→B and B→A, compare | rotation < 0.2°, translation < 1 cm |
| Perturbation test | ICP from 8 random starts within ±P | all converge within 1 cm / 0.2° of each other |
| Edge residual in the graph | whitened residual after optimization | χ² per edge < 3σ equivalent; edges above are switched off and logged |

Global:

| Metric | Definition |
|---|---|
| Loop residual | translation/rotation gap around a closed trajectory, before and after optimization |
| Tag reprojection residual | difference between fiducial-implied and graph-optimized pose |
| Floor flatness | RMS of floor points to the fitted plane in the fused map; thickness of the floor layer |
| Surface thickness | std dev of fused points along the local normal on well-sampled planar patches (double-wall / ghosting indicator) |
| Overlap consistency | cloud-to-cloud distance between independent platforms in their overlap (p50/p95) |
| Coverage | fraction of the object's convex hull surface with ≥ N observations at required density |
| Evaluation only (offline, with ground truth) | per-scan pose error, cloud-to-mesh distance, completeness, accuracy |

Gate values above are **initial recommendations**. The test plan includes experiments to calibrate them on simulated noise, with scoring done only by the offline scorer.

## 7. Failure detection and rescan triggers

| Condition | Detection | Action |
|---|---|---|
| ICP stuck in a local minimum or slid along a surface | Perturbation test disagrees; high prior Mahalanobis distance; low-eigenvalue direction moved most | Fall back to prior pose for that DoF; add fiducial/floor constraint; if still degenerate, rescan |
| Weak geometry | Hessian conditioning or normal diversity gates fail | Rescan from a viewpoint that adds normals along the weak axis (smallest eigenvector direction); add a fiducial or reference target in view |
| Low overlap | Overlap area or fitness below gate | Insert intermediate scan(s) to restore ≥ required overlap; do not accept the edge |
| Drift | Loop residual or tag/floor residual exceeds threshold; graph needs large corrections | Add loop-closure scan pair, revisit a tag, re-anchor |
| False loop closure | PCM/switchable weights low; residual inconsistent with others | Switch the loop off, log it, keep odometry edge |
| Symmetry/ambiguity | Multiple distinct transforms with similar cost (multi-start clustering gives ≥2 clusters), or global registration returns multiple high-score hypotheses | Break ambiguity with priors (tags, kinematics, order of scanning); never choose by ICP score alone; rescan with an asymmetric landmark or marker in view |
| Bad sensor data | Point count, range histogram, or noise (plane-fit residual) outside the sensor's normal | Discard scan, retake |
| Time-sync error | Residual correlated with platform speed | Slow the platform during capture, estimate time offset |
| Coverage hole | Coverage metric below target | Plan targeted rescan of the hole |
| Divergent graph | Final χ² far above expected, or marginal covariances exploding | Drop to baseline (priors only) for the affected subgraph and flag the region as low-confidence in the report |

Each failure writes a record `(scan ids, metric, value, threshold, action)`. Rescan requests carry a desired viewpoint region, not just a "retry".

## 8. Implementation notes
- Libraries: Open3D (ICP, FPFH, multiway pose graph), GTSAM or g2o (graph), TEASER++ (global), numpy/scipy. Keep one transform convention (`T_A_B` maps B-frame points into A) and one rotation representation at the interfaces.
- Everything randomized takes a seed. Every accepted/rejected edge is logged so a run can be audited.
- Interfaces must not accept any `ground_truth_*` field. A lint test in the test plan enforces that.
- Floating-point: with coordinates up to 30 m, keep float32 clouds but do the math in float64, and subtract a local origin before building Hessians.

## 9. Open questions
- Units and sensor noise parameters of the simulator (needed to set σ and gates).
- Whether drone and ground-arm platforms share any fiducials or only the object.
- Whether the hangar STL may be used as the floor/wall prior (current reading of `docs/assumptions.md`: yes for the environment, no for the aircraft).
- Whether scan timestamps and encoder streams are available per point or per scan.

## 10. Sources
1. Besl & McKay, "A method for registration of 3-D shapes," IEEE TPAMI 1992.
2. Chen & Medioni, "Object modelling by registration of multiple range images," Image and Vision Computing 1992.
3. Rusinkiewicz & Levoy, "Efficient variants of the ICP algorithm," 3DIM 2001.
4. Segal, Haehnel, Thrun, "Generalized-ICP," RSS 2009.
5. Magnusson, Lilienthal, Duckett, "Scan registration for autonomous mining vehicles using 3D-NDT," JFR 2007.
6. Park, Zhou, Koltun, "Colored point cloud registration revisited," ICCV 2017.
7. Rusu, Blodow, Beetz, "Fast Point Feature Histograms (FPFH)," ICRA 2009.
8. Fischler & Bolles, "Random sample consensus," CACM 1981.
9. Zhou, Park, Koltun, "Fast Global Registration," ECCV 2016.
10. Yang, Shi, Carlone, "TEASER: Fast and certifiable point cloud registration," IEEE T-RO 2020. arXiv:2001.07715.
11. Yang, Antonante, Tzoumas, Carlone, "Graduated non-convexity for robust spatial perception," RA-L 2020.
12. Aiger, Mitra, Cohen-Or, "4-Points Congruent Sets," SIGGRAPH 2008; Mellado, Aiger, Mitra, "Super 4PCS," CGF 2014.
13. Choi, Zhou, Koltun, "Robust reconstruction of indoor scenes," CVPR 2015.
14. Grisetti, Kümmerle, Stachniss, Burgard, "A tutorial on graph-based SLAM," IEEE ITS Magazine 2010.
15. Kümmerle et al., "g2o: A general framework for graph optimization," ICRA 2011.
16. Kaess et al., "iSAM2: Incremental smoothing and mapping using the Bayes tree," IJRR 2012.
17. Dellaert & Kaess, "Factor graphs for robot perception," Foundations and Trends in Robotics 2017 (GTSAM, https://gtsam.org).
18. Sünderhauf & Protzel, "Switchable constraints for robust SLAM back-ends," IROS 2012.
19. Olson & Agarwal, "Inference on networks of mixtures for robust robot mapping," IJRR 2013.
20. Mangelson et al., "Pairwise consistent measurement set maximization (PCM)," ICRA 2018.
21. Olson, "AprilTag: A robust and flexible visual fiducial system," ICRA 2011; Wang & Olson, "AprilTag 2," IROS 2016.
22. Schweighofer & Pinz, "Robust pose estimation from a planar target," TPAMI 2006.
23. Forster et al., "On-manifold preintegration for real-time visual-inertial odometry," T-RO 2017.
24. Zhang & Singh, "LOAM: Lidar odometry and mapping in real-time," RSS 2014.
25. Shan et al., "LIO-SAM," IROS 2020. Xu et al., "FAST-LIO2," T-RO 2022.
26. Zhang, Kaess, Singh, "On degeneracy of optimization-based state estimation problems," ICRA 2016.
27. Gelfand, Ikemoto, Rusinkiewicz, Levoy, "Geometrically stable sampling for the ICP algorithm," 3DIM 2003.
28. Censi, "An accurate closed-form estimate of ICP's covariance," ICRA 2007.
29. Brossard, Bonnabel, Barrau, "A new approach to 3D ICP covariance estimation," RA-L 2020.
30. Tuna et al., "X-ICP: Localizability-aware LiDAR registration," T-RO 2024 (arXiv 2023); Hinduja, Ho, Kaess, "Degeneracy-aware factors with applications to underwater SLAM," IROS 2019.
31. Kim & Kim, "Scan Context," IROS 2018.
32. Whelan et al., "ElasticFusion," RSS 2015.
33. Open3D documentation: ICP, global registration, multiway registration, http://www.open3d.org/docs.

Limitation: sources were cited from the author's knowledge of the literature and were not re-fetched in this session; numeric ranges labelled [Source] are typical, and exact venues/years should be checked before external publication.
