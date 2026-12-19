# Model assets for shortlisted hardware

Date: 2026-12-18. Status: sourcing only. No product is selected. No prototype code was edited.
Files are in `assets/models/<repo>/` with the upstream folder layout. Each repo's `LICENSE` is copied beside its files.
Pinned commits are in `assets/models/_sources.txt`.
Verification: every STL was loaded with trimesh from `.venv` (counts and extents below). URDF/xacro files were copied but not run through xacro (no ROS install).

## 1. What was downloaded

| Product | Maker-official? | Source (repo, commit) | License | Files |
|---|---|---|---|---|
| Zivid 2+ (M130/MR130, M60/MR60, L110/LR110) and Zivid 3 XL250 | Yes, Zivid AS | [zivid/zivid-ros](https://github.com/zivid/zivid-ros), `1c67a65a6230bb8cacb58d92b47a483bd4ab5d32` | BSD-3-Clause (Zivid AS, 2019) | `zivid-ros/meshes/visual/zivid_2_plus.stl`, `zivid_3.stl`; `collision/*_convex_hull.stl`; `field_of_view/zivid_2_plus_{m130,m60,l110}_fov.stl`, `zivid_3_xl250_fov.stl`; `urdf/macros/zivid_camera.xacro`, `zivid_camera.urdf.xacro`, `zivid_materials.xacro` |
| Photoneo PhoXi 3D Scanner S and M (older family, NOT MotionCam) | Yes, Photoneo s.r.o. | [photoneo/phoxi_camera](https://github.com/photoneo/phoxi_camera), `690aa291e08d7e84431b673976c79e29e06659c4` | MIT (Photoneo, 2019) | `phoxi_camera/meshes/visual/PhoXi_{S,M}.f.STL`; `collision/PhoXi_{S,M}.c.STL`; `urdf/PhoXi3Dscanner*.xacro` |
| MiR250 base | No. Community port by DFKI | [DFKI-NI/mir_robot](https://github.com/DFKI-NI/mir_robot), `0f32785392019e19dc8919e573f63ab3c85b5c0c` | BSD-3-Clause (DFKI GmbH and contributors) | `mir_robot/meshes/visual/mir_250_base.stl`, `wheel.stl`, `caster_wheel_base.stl`; `collision/mir_250_base.stl`, `caster_wheel_base.stl`; `urdf/include/mir_v1.urdf.xacro`, `common_properties.urdf.xacro`, `urdf/mir.urdf.xacro` |

The `mir_robot` repo is not published by MiR, so it is not "manufacturer-authorized". Its BSD license covers the repo's own files. It does not say MiR granted rights to the shape. It is kept because the license permits redistribution. Treat it as a risk (see section 4, open question 2).

## 2. Units, scale, geometry (measured)

| File | Units | Triangles | Bounding box (x, y, z) | Notes |
|---|---|---|---|---|
| `zivid_2_plus.stl` visual | m | 4,520 | 0.169 x 0.120 x 0.057 | Closed mesh. One body for all 2+ variants (datasheet 169x124x56 mm). |
| `zivid_3.stl` visual | m | 7,276 | 0.336 x 0.133 x 0.070 | Closed mesh (datasheet 336x133x70 mm). |
| `zivid_2_plus_convex_hull.stl`, `zivid_3_convex_hull.stl` | m | 296 / 196 | same as visual | Collision. |
| `zivid_2_plus_m130_fov.stl` | m | 288 | 1.22 x 1.20 x 1.02 | FOV volume, open shell. Optical center in xacro (0.040, 0.031, 0.0295) m. |
| `zivid_2_plus_m60_fov.stl` | m | 260 | 1.10 x 0.80 x 0.88 | optical center (0.049, 0.03202, 0.0295) m, tilt 2.5 deg. |
| `zivid_2_plus_l110_fov.stl` | m | 264 | 1.69 x 1.00 x 1.35 | same optical center and tilt as M60. |
| `zivid_3_xl250_fov.stl` | m | 244 | 3.54 x 3.70 x 3.54 | optical center (0.047, 0.1005, 0.0365) m. |
| `PhoXi_S.f.STL` / `PhoXi_M.f.STL` visual | **mm** (xacro applies 0.001) | 74,724 / 74,984 | 76.6 x 67.9 x 295.6 / 415.6 mm | Open shells. Collision meshes are 5,000 triangles. |
| `mir_250_base.stl` visual | m | 23,208 | 0.800 x 0.580 x 0.269, z from 0.034 | Matches 800 x 580 mm. Height with wheels about 0.30 m. Open shell. |
| `mir_250_base.stl` collision | m | 4,442 | 0.800 x 0.580 x 0.266 | |
| `wheel.stl`, `caster_wheel_base.stl` | m | 620 / 18,121 | 0.125 dia x 0.032; 0.091 x 0.059 x 0.122 | |

Zivid and MiR files follow ROS REP-103 (x forward, z up, meters). The Zivid xacro takes `model` values such as `ZIVID_2_PLUS_MR130` and picks the FOV file.

## 3. Joints and meshes that are missing

| Product | Joints in the URDF | Gaps |
|---|---|---|
| Zivid 2+ / 3 | Fixed only (base link, optical frame). Right for a rigid camera. | No separate lens or projector parts. MR130, MR60 and LR110 differ only by FOV file. FOV meshes are open shells, so they need caps to act as closed volumes. |
| Photoneo PhoXi S/M | Fixed only. | **Not MotionCam-3D.** The shortlist names MotionCam-3D Color S+ and M. No MotionCam mesh is in the repo. PhoXi S/M is a different body. Use only as a look-alike. No FOV mesh. Visual meshes are open shells. |
| MiR250 | Two drive wheels (continuous), two casters (rotation and wheel, continuous), fixed IMU and laser links. | Visual mesh has no top module, cart or sensor-mast mount. `sick_lms-100.stl` was not copied. The mesh is a community model, not a MiR CAD export. |

## 4. Gaps, with the exact reason

| Item | What I checked | Result | Procedural placeholder (NOT RULE-COMPLIANT, not a deliverable) |
|---|---|---|---|
| Photoneo MotionCam-3D Color S+ and M | `photoneo/phoxi_camera` tree; [Photoneo product page](https://www.photoneo.com/motioncam-3d-color/) | No URDF, STEP or mesh in the repo. Product-page CAD downloads were not fetched (possible form gate; not bypassed). | Box (308 mm wide for S+, 428 mm wide for M, other dims unknown), or the PhoXi S/M mesh as look-alike. NOT RULE-COMPLIANT. |
| Zivid STEP/STL on zivid.com/downloads | Page text was empty in the shortlist pass. | Not needed: the BSD repo already has meshes. The site's own CAD terms stay unknown. | none needed |
| Leica RTC360, BLK360 G2, AT960, T-Mac | Vendor sites | No public URDF or mesh. Leica CAD sits behind registration. Not scraped. | Box or cylinder at RTC360 size, 5.35 kg. NOT RULE-COMPLIANT. |
| FARO Focus Premium Max, Vantage S6 | Vendor sites | No public asset found. | Box. NOT RULE-COMPLIANT. |
| API Radian + Smart Track Sensor | Vendor site | No public asset found. | Box. NOT RULE-COMPLIANT. |
| OTTO 100 | Vendor site | No URDF or CAD found. | Box 740 x 550 x 308 mm. NOT RULE-COMPLIANT. |
| AgileX Ranger Mini 3.0 | [agilexrobotics/ranger_ros2](https://github.com/agilexrobotics/ranger_ros2) at `30acf919fd733c0f81a7596675bd41733dc83c47` | The repo license is BSD-3-Clause. This corrects the shortlist: "All rights reserved" is the standard line inside the BSD header. But the repo has **no URDF or meshes** (drivers and messages only). A community repo, [acachathuranga/ranger_mini_v2_description](https://github.com/acachathuranga/ranger_mini_v2_description) (BSD-2-Clause), has a URDF and two 17 MB `.dae` wheel meshes. It is not by AgileX and covers Mini V2, not 3.0, so it was **not downloaded**. | Box 720 x 500 x 345 mm plus four wheel cylinders. NOT RULE-COMPLIANT. |
| Crane, crane head, ring, bridge | Searched the vendor repos above. | Nothing to source: the crane is the team's own design. | Parameterized box/ring built in code. This is design geometry, not a product substitute. |
| STEP files | None of the upstream repos publish STEP. | Mesh (STL) only. | none |
| MJCF / USD | None published by the repos above. | Convert from URDF if the simulator needs it. | none |

Open questions for a person:
1. The three downloaded repos are permissive (BSD/MIT). They need only their notice kept; the LICENSE files are copied next to the assets.
2. MiR250 mesh: is a community mesh acceptable for the submission?
3. Photoneo MotionCam CAD: request from Photoneo, or use the PhoXi look-alike labelled as such.

## 5. Suggested use in the prototype

| Role | Use now | Source |
|---|---|---|
| Crane and ground fine sensor (Zivid variant) | Zivid 2+ visual, collision and FOV meshes | Official, BSD |
| Crane and ground fine sensor (Photoneo variant) | PhoXi S/M mesh labelled "look-alike" | Official, MIT, wrong product |
| Ground AMR | MiR250 base with wheel and caster joints | Community, BSD |
| TLS, tracker, Ranger Mini, OTTO | Placeholders. NOT RULE-COMPLIANT | none |
| Crane head | Own design, built in code | n/a |

## 6. Stand-in list (browser check, 2026-12-19)

From `docs/design/viewer_browser_check.md`. Free licensed fallbacks were searched for in earlier passes (section 4) and none exists for the items below, so **no fallback model was added**.

| Item | In viewer now | Status |
|---|---|---|
| Photoneo MotionCam-3D (crane and ground) | "NO MODEL" marker + FOV wireframe | No public URDF/mesh. PhoXi S/M (MIT) is only a look-alike and is not wired into runs. |
| MiR250 AMR base | Community MiR250 mesh, labelled stand-in | BSD-3-Clause, not manufacturer-authorized. |
| Crane head, bridge, hoist, cable | "NO MODEL" marker | Own design, not built. |
| Fiducials (TLS station) | Green marker "(no model)" | No model. |
| Laser tracker, safety lidar, SMR targets | Not drawn | Unmodeled. |
