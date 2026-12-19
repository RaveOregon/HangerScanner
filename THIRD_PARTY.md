# Third-party components

Versions are the pins in `requirements.txt` and `deploy/requirements.txt`. Licenses were read from the installed package metadata (PyPI) or the LICENSE file copied beside each asset. Nothing here is vendored source except the model assets in `assets/models/`. Re-check licenses before any public release.

## Python libraries

| Name | Version | License | URL |
|---|---|---|---|
| fastapi | 0.168.3 | MIT | https://github.com/fastapi/fastapi |
| uvicorn | 0.58.0 | BSD-3-Clause | https://github.com/Kludex/uvicorn |
| python-multipart | 0.0.37 | Apache-2.0 | https://github.com/Kludex/python-multipart |
| starlette | 1.11.0 | BSD-3-Clause | https://github.com/Kludex/starlette |
| pydantic | 2.14.4 | MIT | https://github.com/pydantic/pydantic |
| numpy | 1.26.4 | BSD-3-Clause (wheel also bundles other permissive licenses) | https://github.com/numpy/numpy |
| scipy | 1.17.1 | BSD-3-Clause (wheel also bundles other permissive licenses) | https://github.com/scipy/scipy |
| trimesh | 3.23.5 | MIT | https://github.com/mikedh/trimesh |
| rtree | 1.4.1 | MIT (needs the libspatialindex C library, MIT) | https://github.com/Toblerity/rtree |
| shapely | 2.2.0 | BSD-3-Clause (wheel bundles GEOS, LGPL-2.1) | https://github.com/shapely/shapely |
| networkx | 3.7 | BSD-3-Clause | https://github.com/networkx/networkx |
| lxml | 6.2.1 | BSD-3-Clause (wheel bundles libxml2 and libxslt, MIT) | https://github.com/lxml/lxml |
| pillow | 13.0.0 | MIT-CMU (HPND) | https://github.com/python-pillow/Pillow |
| embreex | 4.4.0.post1 | BSD-3-Clause (Anthony Scopatz; wheel bundles Intel Embree, Apache-2.0) | https://github.com/trimesh/embreex |
| psutil | unpinned | **UNKNOWN: not installed here, license not read.** Expected BSD-3-Clause; verify. | https://github.com/giampaolo/psutil |
| reportlab | 5.1.3 (installed; unpinned) | BSD (reportlab license.txt) | https://www.reportlab.com/ |
| pytest | 9.2.0 (installed; unpinned) | MIT | https://github.com/pytest-dev/pytest |

Notes:
- GEOS (inside the shapely wheel) is LGPL-2.1. It is used as a shared library, not modified.
- The embreex license text and the bundled Embree license were not read in full. Marked from package metadata only.
- Transitive dependencies (for example h11, anyio, typing-extensions, pydantic-core) are not listed. **UNKNOWN: not audited.**
- three.js 0.160.0 (MIT, https://github.com/mrdoob/three.js) is loaded by the viewer from the jsDelivr CDN (`prototype/viewer/index.html`). It is not vendored. The viewer needs internet access.

## Product models and meshes (`assets/models/`)

Records: `prototype/viewer/models_manifest.json` (license block per product) and the LICENSE file copied into each folder. Meshes are used only by the viewer. The simulator does not read them.

| Product | Source repo and commit | License | Holder | Maker-official |
|---|---|---|---|---|
| Zivid 2+ M130, Zivid 2+ M60, Zivid 2+ L110, Zivid 3 XL250 | https://github.com/zivid/zivid-ros at `1c67a65a6230bb8cacb58d92b47a483bd4ab5d32` (`assets/models/zivid-ros/LICENSE`) | BSD-3-Clause | Zivid AS | yes |
| PhoXi S, PhoXi M | https://github.com/photoneo/phoxi_camera at `690aa291e08d7e84431b673976c79e29e06659c4` (`assets/models/phoxi_camera/LICENSE`) | MIT | Photoneo s.r.o. | yes |
| Photoneo MotionCam-3D Color M (visual STL) | https://github.com/photoneo-3d/PhoXi-ROS-API at `614aba7d66461ebc13c8e8a66b6cec19a0a54459` (`assets/models/h/PHOXI_ROS_API_LICENSE.txt`) | MIT | Photoneo s. r. o. | yes |
| MiR250 | https://github.com/DFKI-NI/mir_robot at `0f32785392019e19dc8919e573f63ab3c85b5c0c` (`assets/models/mir_robot/LICENSE`) | BSD-3-Clause | DFKI GmbH and contributors | **no** |

Flags:
- **MiR250:** the repo is not published by MiR. Its BSD license covers the repo's own files. It does not say MiR granted rights to the robot's shape or trademark. Kept because the license permits redistribution. Treat as a risk. See `docs/design/model_assets.md`.
- Per-mesh licenses inside each repo were not checked beyond the top-level LICENSE file. **UNKNOWN.**
- No model files exist for the crane, crane head, laser scanner (TLS), tracker, safety lidar or OTTO 100. The viewer draws placeholders. No license is needed for those.

## Hardware datasheets

Sensor numbers in `prototype/config/sensor_models.json` were re-entered from vendor datasheets as parameters, with links, and some are marked `assumed`. No datasheet text or vendor CAD is copied into the repo.

## Organizer files

`data/official/` (hangar STL, sample files) belongs to the challenge organizers. It is not in the repo and is fetched with the participant's own login (`scripts/fetch_official.py`).
