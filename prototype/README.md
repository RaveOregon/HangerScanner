# Small design prototype

Design prototype only. This is not the submission pipeline.

## Small candidate

- 1 TLS/search unit.
- 2 crane fine sensors.
- 4 ground fine sensors on 4 low bots.
- 1 crane tracker candidate.
- 8 total, or 9 if the active target counts.
- Ground poses down to 0.4 m for underside views.

## Module contracts

- simcore: load hangar/object for the simulator only; raycast and clearance.
- sensors: sensor specs, noise, capture and motion models.
- estimation: pose-noise injection, registration, PLY export and scoring.
  It must never import simulator truth or read the object STL.
- planner: search from captures and plan Small crane/ground views without
  object geometry.

## Shared data

- Pose: 4x4 numpy array in metres.
- Capture: sensor_id, points_sensor Nx3, estimated 4x4 pose, timestamp,
  sensor_type, and simulator-only actual_pose.
- The stitcher receives estimated poses only. actual_pose is for logging and
  evaluation only.

## Experiments

1. Sensor spacing and noise at working range.
2. Visibility and ground gain for the canonical Small poses.
3. Pose/registration error and world anchoring.
4. Continuous versus stop-and-go time.
5. End-to-end Small run on the official 787 and synthetic shapes.

Use numpy, scipy, trimesh and pyembree from .venv. Keep tests small and fast.
