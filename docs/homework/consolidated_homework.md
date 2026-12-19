# Homework pass 1: consolidated findings

Date: 2026-12-18. Status: research only. No submission implementation has
started. The 13 per-repository reviews are a separate pass.

## Recommendation

Build a reliable submission first, then optimize it. The best current design
hypothesis is a hybrid:

1. Fixed wide-area sensors find the unknown object.
2. An overhead crane carrier scans upper surfaces.
3. Ground carriers scan sides and undersides.
4. A shared coverage map finds gaps and assigns rescan views.
5. Fiducials, kinematic priors, robust ICP, and a pose graph stitch the scans.

This is a hypothesis to test, not a hardware decision. Hardware selection is
the next phase after the method and repository reviews.

## What the official sample shows

The GMR sample scored 44.6/100. It reports 10.9% coverage within 100 mm, 0.13%
within 3 mm, about 5.2 simulated hours, and 297,459 output points. Its ground
arm cost the most and added no coverage. Its crane sensor produced nearly all
of the cloud. Pose error of 5-15 mm and 1 degree heading error overwhelmed the
3 mm coverage threshold. Its 20 mm median point spacing also works against
fine coverage.

The BOM teardown is complete. Independent cloud statistics and coverage
rescoring were not completed, so those published figures remain unverified.
The sample is a useful weak baseline, not a design to copy.

## Public entries: useful benchmarks, not reusable code

Thirteen public entries were found. Most declare no license. Their code,
meshes, text, and assets remain learn-only. High-level ideas can be
independently reimplemented. The table below is self-reported and has not yet
been reproduced.

| Entry | Reported 3 mm coverage | Reported time | Reported cost | Lesson |
|---|---:|---:|---:|---|
| S02 revanthavulapati1 | 88.1% | 76.5 min | $275.6k | Strong balance; registration acceptance gates |
| S04 YogeshGutta01 | 78.1% | 30.4 min | $319.8k | Fast two-round ground plan |
| S05 dzavrack | 90.1% | 327 min | See repo review | Strong coverage, too slow; external pose tracking |
| S09 Vjkg-07 | 72.4% | 10.3 min | $345k | Fast crane-as-gantry method |
| S12 TechIntegrationLabs | 94.8% | 122.4 min | See repo review | Best reported coverage/accuracy; track the sensor |
| S11 lchin10 | Not stated at 3 mm | 167-236 s | $93.2k | Cheap and fast, but 23-24 mm RMS is a warning |

S02, S04, S09, and S12 are the most useful benchmark designs so far. S05 is
useful for verification and pose ideas. S11 shows why 100 mm coverage and fast
runs do not imply good 3 mm coverage. Per-repo agents are checking BOMs,
runnability, artifacts, and code quality before any idea is adopted.

## Method findings

All candidate methods share one core:

- Render expected hangar depth and treat closer returns as object evidence.
- Build a coarse object hull from sensed points only.
- Track unknown, free, surface, and covered space in a voxel map.
- Generate reachable sensor views and score new surface per second.
- Treat unknown space as occupied for mobile-robot safety.
- Add explicit underside views and a second gap-filling pass.
- Stop on marginal coverage gain, coverage target, or time cap.

Fixed-only sensing is fast but loses undersides and suffers long-range noise.
Crane-only sensing sees upper surfaces but not enough lower surfaces. Ground
mobile sensing reaches sides and undersides but has reach and occlusion
limits. A drone is a possible residual-gap tool, not the baseline, because of
indoor localization and collision risk.

The main time driver is the mix of wide search sensors and close fine
sensors. Fine-only coverage estimates exceed the 48-minute mean. Parallel
carriers and wide/fine task splitting are required. The 90-98% coverage and
35-48 minute hybrid figures are unvalidated estimates and must not be used as
claims.

## Reuse and architecture

No maintained, clearly licensed, end-to-end aircraft-scanning system was
found. General building blocks are available:

- `trimesh` for mesh I/O and ray casting.
- Open3D for point clouds and registration.
- Pinocchio or PyBullet for kinematics and collision support.
- OMPL only if installation is clean; otherwise use a small local planner.
- Three.js and `urdf-loader` for the browser view.

ROS 2, MoveIt 2, Gazebo, GPU-only stacks, and unlicensed planners are poor
baseline dependencies. License and maintenance details still need direct
verification before use.

The recommended baseline is Python ray casting with FastAPI and Three.js.
It has the lowest delivery risk and works on Windows and in one Linux
container. PyBullet or MuJoCo is the fallback if collision or dynamics
fidelity falls short. The simulator may know truth geometry. Autonomy may
not import it. Binary chunked point streaming should keep the browser usable.

## Pose and stitching

The baseline registration design is:

- Per-scan pose from kinematics, IMU gravity, and surveyed fiducials.
- Covariance attached to every pose.
- Floor-plane fit before object registration.
- Multi-scale robust point-to-plane ICP with normal and overlap gates.
- Prior regularization so weak directions stay at the prior.
- A factor graph over kinematic priors, tag priors, floor factors, ICP edges,
  and verified loop closures.
- Cross-platform alignment through shared tags and floor first, then ICP on
  overlap.
- Global registration only as a fallback.

Acceptance gates should use overlap, inlier error, Hessian conditioning,
normal diversity, prior consistency, bidirectional ICP, and perturbation
tests. No gate may use ground truth. Failures should trigger an intermediate
view, a better viewpoint, or a rescan.

## Rule gates and top risks

The rule audit covers all 17 rules, the FAQ, deliverables, and six completion
gates. The disqualification gates are the object-STL boundary, estimated-pose
stitching, autonomous operation, and collision detection.

The top risks are:

1. Noise and drift destroy 3 mm coverage.
2. The hosted link fails during its 120-hour life.
3. An unknown judge STL breaks the pipeline.
4. Runtime exceeds the judge or host budget.
5. Object geometry leaks into autonomy.
6. Truth poses leak into stitching.
7. The deadline is missed.

The official STL has 34,156 triangles while the page states 35,794. The file
is the source of truth. This assumption belongs in the README, write-up, and
BOM notes. Gated assets are excluded from git until redistribution is
cleared.

## Next homework step

Finish the 13 repository reviews. Rank them by evidence, not claims. Then run
a second wave only on the best designs, with deeper run tests and BOM checks.
Only after that should the method and hardware shortlist be chosen.
