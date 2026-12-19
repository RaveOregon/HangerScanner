# License / reuse audit

Audit date: 2026-12-18. Method: fetched each project's LICENSE file from its raw GitHub URL (branch noted below). Branch HEAD, not a pinned release or commit, so re-verify at the commit you pin. The machine-readable table is `license_audit.csv`.

## Results

| Component | License | URL read | Status | Risk |
|---|---|---|---|---|
| trimesh | MIT | https://raw.githubusercontent.com/mikedh/trimesh/main/LICENSE.md | Verified | Low |
| Open3D | MIT | https://raw.githubusercontent.com/isl-org/Open3D/main/LICENSE | Verified (top level only) | Low-Med: binaries bundle many 3rdparty libs, not audited |
| small_gicp | MIT | https://raw.githubusercontent.com/koide3/small_gicp/master/LICENSE | Verified | Low |
| TEASER++ | MIT | https://raw.githubusercontent.com/MIT-SPARK/TEASER-plusplus/master/LICENSE | Verified | Low-Med: build deps not audited |
| Pinocchio | BSD-2-Clause | https://raw.githubusercontent.com/stack-of-tasks/pinocchio/devel/LICENSE | Verified | Low |
| Coal | BSD-3-Clause | https://raw.githubusercontent.com/coal-library/coal/devel/LICENSE | Verified | Low |
| PyBullet (bullet3) | zlib, except `Extras/` and `examples/ThirdPartyLibs` | https://raw.githubusercontent.com/bulletphysics/bullet3/master/LICENSE.txt | Verified | Low-Med: pybullet_data assets are mixed, not audited |
| OMPL | BSD-3-Clause | https://raw.githubusercontent.com/ompl/ompl/main/LICENSE | Verified | Low |
| three.js | MIT | https://raw.githubusercontent.com/mrdoob/three.js/dev/LICENSE | Verified | Low (examples/ assets separate) |
| urdf-loaders | Apache-2.0 | https://raw.githubusercontent.com/gkjohnson/urdf-loaders/master/LICENSE (+ javascript/package.json) | Verified header; full text/NOTICE not read | Low; do not copy bundled example robots |
| OctoMap (`octomap/`) | BSD-3-Clause | https://raw.githubusercontent.com/OctoMap/octomap/devel/octomap/LICENSE.txt | Verified | Low |
| OctoMap `octovis` | GPL (per README; octovis/LICENSE.txt not read) | https://raw.githubusercontent.com/OctoMap/octomap/devel/README.md | Verified from README only | **High: exclude** |
| UFOMap | BSD-2-Clause | https://raw.githubusercontent.com/UnknownFreeOccupied/ufomap/master/LICENSE | Verified on `master`; `main` returned 404 | Low-Med: pin a commit |
| MuJoCo | Apache-2.0 | https://raw.githubusercontent.com/google-deepmind/mujoco/main/LICENSE | Verified header; full text truncated; NOTICE 404 | Low-Med: model_menagerie assets per-model |
| Gazebo (gz-sim) | Apache-2.0 | https://raw.githubusercontent.com/gazebosim/gz-sim/main/LICENSE | Partial: gz-sim only | Medium: suite of repos, plugins' deps, Fuel models per-model |

## Required notices (by license family)

- MIT / BSD / zlib: retain the copyright and permission/conditions text. BSD binaries must reproduce it in documentation or other materials. Coal and OMPL, OctoMap add no-endorsement clauses. zlib: mark altered source, do not remove notice.
- Apache-2.0: ship a copy of the license, retain any NOTICE file, and mark modified files. Includes a patent grant.
- Practical step: generate a `THIRD_PARTY_NOTICES` file from the pinned versions at build time.

## Code reuse vs learn-only

- Code reuse as dependencies (install/link, don't copy source): trimesh, Open3D, small_gicp, TEASER++, Pinocchio, Coal, PyBullet, OMPL, three.js, urdf-loader, OctoMap (`octomap/` only), UFOMap, MuJoCo.
- Gazebo: use as an external tool; do not vendor.
- Learn-only: `octovis`, GPL, anything unverified, Gazebo Fuel models, vendor CAD/datasheets, all participant submissions.
- Participant submissions: normally have no license, so default copyright applies and they are not reusable. Read for ideas and re-implement independently. Treat one as reusable only if it has an explicit license file naming terms you've read.

## What to check for robot URDFs/meshes and vendor sensor models

1. License of the URDF and of each mesh separately (`package.xml <license>`, `LICENSE`, README, per-folder files). They often differ; meshes are commonly proprietary or "for visualization/simulation only".
2. Terms that block reuse: CC-BY-NC, CC-BY-SA (share-alike), ND, EULA with no-redistribution, unstated license.
3. Attribution wording required by CC-BY / Apache / BSD, and trademark or logo on meshes.
4. Provenance: derivative of vendor CAD? Vendor download terms usually forbid redistribution.
5. Datasheets: copyrighted documents, but numeric specs (FOV, range, rate, noise) can be re-entered as parameters with a citation. Prefer own parametric sensor models.
6. Sources with mixed per-asset licenses: pybullet_data, MuJoCo model_menagerie, Gazebo Fuel, ROS-Industrial vendor packages.
7. Record per asset: source URL, commit, license, attribution text, date checked.

## Safe baseline dependencies

trimesh, Open3D (core), small_gicp, TEASER++, Pinocchio, Coal, OMPL, three.js, urdf-loader, `octomap` library only, UFOMap (pinned commit), PyBullet code (zlib), MuJoCo code (Apache-2.0). All permissive; the only obligation is notices.

## Unresolved risks

1. OctoMap `octovis` is GPL: never link or vendor it.
2. Transitive and bundled dependencies (Open3D wheels, Eigen, Boost, PCL, TBB, URDF/ASSIMP/OGRE, pybind11) were not audited.
3. Apache-2.0 texts (urdf-loaders, MuJoCo, Gazebo) were truncated in fetch, so appendix and any NOTICE were not read; MuJoCo NOTICE returned 404.
4. Gazebo: only gz-sim checked; other gz-* libs and Fuel models not checked.
5. UFOMap: `main` returned 404, `master` license verified; ownership/branch layout looks unstable, so pin a commit.
6. Robot URDF/mesh and vendor sensor assets are unverified; no specific assets were named.
7. Checks were against branch HEAD; reread LICENSE at the pinned commit/release and in the PyPI/npm package artifact actually shipped.
8. This is an engineering review, not legal advice.
