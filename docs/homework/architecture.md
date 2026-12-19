# Simulator Architecture Comparison

Scope: local simulator and shareable-link simulator. No implementation code; no hardware product research. Source URLs are the project pages as known when written. Re-check versions and licenses before release.

## Requirements
STL upload; autonomous run; PLY download; real product URDF/model display; moving joints and mobile paths; sensor FOV frustums; fiducials; collision display and log; live mode with fast-forward, plus background mode; local reproducibility; 120-hour hosting.

## Options
### A. Python ray casting + FastAPI + Three.js
- Server: trimesh (MIT) loads STL and builds the ray scene; embree backend via `embreex`/pyembree is optional for speed. FastAPI (MIT) provides REST and WebSocket. Open3D (MIT) or `plyfile` writes PLY.
- Browser: Three.js (MIT) plus `urdf-loader` (Apache-2.0) displays URDF with moving joints. Frustums are line/mesh primitives built from sensor intrinsics. Fiducials are textured quads or marker meshes.
- Collisions: `python-fcl` or trimesh's collision manager (FCL, BSD). Link-vs-part checks run along each pose step, with the log written server-side.
- Strengths: one language, pip-only on Windows, a single container on Linux, full control of sensor models (structured light, laser line, lidar). Deterministic given seed and sim clock.
- Weaknesses: you write the kinematics stepping (Python URDF parsing via `yourdfpy`, MIT) and the sensor physics. Ray throughput is bounded by Python and embree. Mitigation: batch rays in numpy.

### B. PyBullet / MuJoCo + Python web viewer
- PyBullet (zlib) and MuJoCo (Apache-2.0) give URDF loading, joint control and contact collision. Rays: `rayTestBatch` (PyBullet) and `mj_ray` (MuJoCo) are plain ray casts. Neither has a structured-light or lidar sensor model.
- A web viewer is still required, so the Three.js work is the same as in A. Physics adds little for a scan-planning task, where geometric collision checks are enough.
- Risk: engine state leaks into autonomy code. URDF import quirks (mesh scaling, inertial requirements) cost time.

### C. ROS 2 + Gazebo
- Apache-2.0. Strong ecosystem, robot drivers, lidar and camera sensor plugins, and natural node isolation of autonomy.
- Windows is a secondary platform (WSL2 in practice). Cloud rendering and headless GPU are extra work. Web display needs rosbridge or Foxglove, with JSON/CDR overhead for large clouds. Fast-forward depends on real-time-factor tuning. This is the highest 48-hour risk.

## Assessment (1-5, higher is better; delivery risk is stated as risk)
| Criterion | A | B | C |
|---|---|---|---|
| Windows development | 5 | 4 | 2 |
| Linux deployment | 5 | 4 | 4 |
| Browser performance | 5 | 3 | 2 |
| Large point clouds | 4 | 3 | 3 |
| Truth/autonomy review boundary | 5 | 3 | 5 |
| Testing | 5 | 4 | 4 |
| 48-hour delivery risk | Low | Medium | High |

Large clouds: send binary typed arrays (float32 xyz, optional uint8 color) in chunks over WebSocket, decimate for display (voxel or octree level of detail), and keep the full-resolution cloud server-side for PLY export. Render with `THREE.Points` on a preallocated BufferGeometry. Budget roughly 1-5M displayed points.

## Recommendation
**Baseline: A.** It is the only option where every requirement (URDF display, frustums, fiducials, collision log, fast-forward, PLY) sits in one language and one deploy unit, and it runs identically on Windows and Linux.
**Fallback: B**, adopted only if collision or dynamics fidelity proves insufficient. Keep A's sensor and viewer layers and swap in PyBullet/MuJoCo behind the `Kinematics` and `Collision` interfaces below. C is rejected for this window.

## Truth vs autonomy boundary (review rule)
Two packages with a one-way dependency: `autonomy` imports only `contracts`. Only `simcore` imports the part mesh, ground-truth poses and the collision geometry. Autonomy receives sensor returns, joint states and fiducial detections; it sends motion commands. A test (import-linter or a grep-style test) enforces that `autonomy` never imports `simcore`. Reviewers can then review the two sides separately.

## Module outline
- `contracts`: pydantic schemas and enums (below).
- `simcore`: scene (STL part, fiducials), robot (URDF kinematics, mobile base), sensors (FOV, ray casting, noise, seeded), collision, clock (live, fast-forward, background), recorder (event log).
- `autonomy`: planner and scan-view selection; consumes contracts only.
- `server`: FastAPI. Routes: `POST /jobs` (STL upload and config), `GET /jobs/{id}`, `WS /jobs/{id}/stream`, `GET /jobs/{id}/cloud.ply`, `GET /jobs/{id}/log`, `POST /jobs/{id}/control` (play, pause, speed).
- `web`: static Three.js app (urdf-loader, point cloud, frustums, collision highlights, timeline).
- `runner`: a CLI that runs a job headless with the same code path (local reproducibility, background mode).

## Data contracts (fields)
- `JobConfig`: part STL id, seed, robot/URDF id, sensor set, speed mode, time limit.
- `RobotState` (t, joint positions, base pose, tool pose).
- `SensorSpec` (id, mount frame, FOV h/v, range, resolution, noise).
- `ScanFrame` (t, sensor id, pose, points float32[N,3], optional intensity).
- `FiducialObs` (t, id, pose estimate, covariance).
- `CollisionEvent` (t, link, other body, depth, pose snapshot).
- `Command` (t, target joint or base waypoint).
- `Event log`: JSONL, one record per sim tick, a replayable and diffable run artifact. Same seed plus same STL gives the same hash.

## Deployment options (120-hour hosting)
1. Single Linux VM (EC2 or similar) running one container with uvicorn behind a reverse proxy (Caddy for automatic TLS). Job workers are subprocesses using `runner`. Simplest; fixed cost for 120 hours.
2. Container service (ECS Fargate or similar) with the web app on S3/CloudFront. Adds moving parts; only if autoscaling is needed.
3. Tunnel from a local machine (cloudflared/ngrok). Fastest fallback for the shareable link, but it depends on that machine staying up.
Controls: upload size cap, job timeouts, per-job worker limit, no authentication beyond an unguessable link token, auto-expire jobs and delete uploads after 120 hours.
Local reproducibility: pinned lockfile, `runner` CLI, `docker compose up` equivalent to the venv path.

## 48-hour plan risk notes
- Highest risk: URDF/mesh asset licensing and format for the real product model, and sensor-model fidelity. Decide the asset set first.
- Cut order if late: collision log detail, then fiducial pose covariance, then LOD streaming. Never cut PLY export or the truth/autonomy split.

## Sources
- trimesh: https://trimesh.org (MIT) and https://github.com/mikedh/trimesh
- embreex: https://github.com/trimesh/embreex (Apache-2.0)
- FastAPI: https://fastapi.tiangolo.com (MIT)
- Three.js: https://threejs.org and https://github.com/mrdoob/three.js (MIT)
- urdf-loader: https://github.com/gkjohnson/urdf-loaders (Apache-2.0)
- yourdfpy: https://github.com/clemense/yourdfpy (MIT)
- python-fcl / FCL: https://github.com/BerkeleyAutomation/python-fcl (BSD)
- Open3D: https://www.open3d.org (MIT)
- PyBullet: https://pybullet.org and https://github.com/bulletphysics/bullet3 (zlib)
- MuJoCo: https://mujoco.readthedocs.io and https://github.com/google-deepmind/mujoco (Apache-2.0)
- ROS 2 platform support: https://www.ros.org/reps/rep-2000.html (Windows listed as Tier 3 on current distros)
- Gazebo: https://gazebosim.org (Apache-2.0)
- rosbridge: https://github.com/RobotWebTools/rosbridge_suite (BSD)

Note: these sources were not fetched in this session; licenses and platform tiers come from prior knowledge and must be verified before release.
