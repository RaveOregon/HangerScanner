# Prior art and reuse shortlist

Access date for all sources: 2026-12-18. Detail per candidate is in `reuse_candidates.csv`.

## Method and limits
- Metadata (license, language, last push, stars) came from the GitHub REST API and raw `LICENSE` files. The API rate limit (60/hour unauthenticated) ran out partway, so rows marked "not verified" lack a last-push date. Re-check before relying on them.
- The GitHub API reports `NOASSERTION` for OMPL, PCL, FCL, Coal and bullet3. The LICENSE files say BSD (OMPL 3-clause, PCL, FCL 3-clause era files, Coal) and zlib (Bullet). The CSV records the file text.
- No challenge rule on third-party libraries was found in `docs/`. Confirm with the organizers whether open-source dependencies, pip installs and network access are allowed. Until then treat every dependency as a risk to disclose.
- I did not find or verify any public participant submissions. The only submission-like item is the organizer's GMR sample, listed as learn-only.

## General open-source building blocks (not submissions)
| Need | Best candidate | License | Verdict |
|---|---|---|---|
| Mesh IO, ray casting, sampling | trimesh https://github.com/mikedh/trimesh | MIT | Reuse |
| Point clouds, registration, TSDF | Open3D https://github.com/isl-org/Open3D | MIT | Reuse |
| Fast GICP refinement | small_gicp https://github.com/koide3/small_gicp | MIT | Reuse if needed |
| Global registration | TEASER++ https://github.com/MIT-SPARK/TEASER-plusplus | MIT | Optional |
| URDF kinematics | Pinocchio https://github.com/stack-of-tasks/pinocchio | BSD-2-Clause | Reuse |
| Collision | Coal https://github.com/coal-library/coal (via Pinocchio) or PyBullet https://github.com/bulletphysics/bullet3 | BSD-2 / zlib | Reuse one |
| Sampling planners | OMPL https://github.com/ompl/ompl | BSD-3-Clause | Reuse if wheels install |
| Full planning framework | MoveIt 2 https://github.com/moveit/moveit2 | BSD-3-Clause | Learn from; heavy |
| Occupancy semantics | OctoMap https://github.com/OctoMap/octomap, UFOMap https://github.com/danielduberg/UFOMap | BSD-3 / BSD-2 | Learn; reimplement in numpy |
| Next-best-view | nbvplanner https://github.com/ethz-asl/nbvplanner | license unclear | Learn only |
| Browser rendering | three.js https://github.com/mrdoob/three.js, urdf-loaders https://github.com/gkjohnson/urdf-loaders | MIT / Apache-2.0 | Reuse |
| Simulators | MuJoCo https://github.com/google-deepmind/mujoco, Gazebo https://github.com/gazebosim/gz-sim | Apache-2.0 | Learn; too heavy for a share link |

## Complete scanning systems
- No maintained, license-clear, end-to-end "robot scans a large aircraft" open-source system turned up. Closest are research NBV planners (nbvplanner, ROS1, stale since 2020) and ROS-Industrial scan-and-plan work (industrial_calibration https://github.com/ros-industrial/industrial_calibration, Apache-2.0; Tesseract https://github.com/tesseract-robotics/tesseract, mixed Apache/BSD). Use them as design references, not dependencies.
- Voxblox (https://github.com/ethz-asl/voxblox, BSD-3, stale since 2024) and nvblox (license not verified, CUDA) show TSDF mapping designs.

## Key technical takeaways
1. Coverage should track four voxel states: unknown, free, occupied-surface, and covered-surface. UFOMap and OctoMap model unknown vs free explicitly, which is what a coverage score needs. A numpy or Open3D raycast on a voxel grid is enough; no C++ dependency required.
2. For a known hangar and aircraft mesh, view planning can be done offline against the mesh: sample candidate sensor poses, ray-cast frusta with trimesh or Open3D, and pick views by greedy set cover with a collision check. NBV papers' volumetric gain is the same greedy rule applied online.
3. Registration is easy when robot poses are known (forward kinematics gives transforms). ICP or GICP only refines. Open3D covers this; add small_gicp only if speed matters.
4. Collision logging can use Pinocchio+Coal or PyBullet on the same URDF. PyBullet is simpler to install on Linux; the Windows wheel can need MSVC build tools, so verify early.
5. Browser view: export URDF meshes and per-frame joint states as JSON/GLB and replay in three.js with urdf-loaders. No ROS or simulator server is needed for a shareable link.

## Recommended reuse stack (research view, hardware not chosen)
- Python core: numpy, trimesh, Open3D, Pinocchio (+Coal) or PyBullet, optionally OMPL.
- Own code: voxel coverage grid, candidate view sampler and greedy planner, path/time cost model, scoring harness, log format.
- Browser: three.js + urdf-loaders reading the logged trajectory, frusta, voxel states and collision events.
- Dev-only: PyVista or Polyscope for debugging.
- Skip: ROS/MoveIt/Gazebo as runtime dependencies, nbvplanner code, GPU stacks (nvblox, cuRobo).

## Build vs reuse
| Piece | Choice | Reason |
|---|---|---|
| Mesh/pointcloud IO, ICP, ray casting | Reuse | Mature, MIT, cross-platform |
| URDF kinematics and collision | Reuse | Correctness matters, license clean |
| Coverage grid and view planner | Build | Scoring-specific; libraries add unknown-space handling we would have to bend |
| Sampling-based arm planning | Reuse OMPL or a simple own RRT-Connect | Decide after wheel install test; own version is about a day of work |
| Browser viewer | Build on three.js | Needs custom playback of frusta and logs |
| ROS/MoveIt | Avoid for deliverable | Windows support weak, heavy install, hurts a shareable link; use as design reference |

## License and rule risks
- Permissive licenses (MIT, BSD, Apache-2.0, zlib) allow use with notice retention. Keep a third-party notices file.
- Avoid GPL parts (octovis viewer). Do not copy nbvplanner (license unclear) or the GMR sample (no license stated).
- Robot URDFs and meshes carry their own licenses; check each before redistributing in a shared link.
- Zivid or other vendor SDKs are proprietary; use only published specs for simulation.
- Rule check pending: whether external libraries, pre-built wheels or network use are permitted by the challenge.

## Sources (accessed 2026-12-18)
GitHub repos and LICENSE files linked in the tables and CSV, read through api.github.com and raw.githubusercontent.com.
