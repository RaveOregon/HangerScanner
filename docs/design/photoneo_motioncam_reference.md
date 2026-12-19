# Photoneo MotionCam-3D reference for the Hangar Scan Challenge

Research and US price snapshot checked **December 19, 2026**. The main source is [Photoneo’s v1.18 datasheet library][spec], including its dimensioned scan-volume drawings. The calibration row cites earlier sheets separately. Graftek prices are public listings in USD per unit, checked on the product pages. They are neither binding quotes nor confirmed manufacturer MSRP.

**Reading the table.** Each column is one MotionCam-3D model. R and B indicate red and blue projectors on RGB-capable cameras. A and B on non-color models identify housing versions. Triples run from near to optimal to far. Areas are width × height. Dynamic means Camera mode and static means Scanner mode. NF means no verified published figure found. N/A means the field does not apply.

| Specification | Color S+ | Color M | Color M+ | M+ non-color | L non-color |
|---|---:|---:|---:|---:|---:|
| Minimum distance (mm) | 630 | 497 | 630 | 630 | 778 |
| **Optimal distance (mm)** | **907** | **653** | **907** | **907** | **1,252** |
| Maximum distance (mm) | 1,574 | 939 | 1,574 | 1,574 | 3,034 |
| Near area (mm) | R 518 × 432<br>B 518 × 459 | R 376 × 354<br>B 376 × 366 | R 493 × 432<br>B 493 × 459 | 493 × 432 | 450 × 536 |
| Optimal area (mm) | R 828 × 610<br>B 828 × 649 | R 588 × 444¹<br>B 588 × 473 | R 841 × 610<br>B 841 × 649 | 841 × 610 | 1,027 × 836 |
| Far area (mm) | R 1,368 × 1,041<br>B 1,368 × 1,107 | R 857 × 628<br>B 857 × 668 | R 1,330 × 1,041<br>B 1,330 × 1,107 | 1,330 × 1,041 | 2,501 × 1,989 |
| [Point spacing][spec] at 2 MP, both modes (mm) | 0.36 / 0.52 / 0.91 | 0.28 / 0.37 / 0.54 | 0.36 / 0.52 / 0.91 | 0.36 / 0.52 / 0.91 | 0.45 / 0.72 / 1.75 |
| Point spacing at 0.9 MP, dynamic (mm) | 0.54 / 0.78 / 1.36 | 0.43 / 0.56 / 0.81 | 0.54 / 0.78 / 1.36 | 0.54 / 0.78 / 1.36 | 0.67 / 1.09 / 2.63 |
| **Dynamic temporal Z-noise (mm)** | 0.06 / 0.12 / 0.27 | 0.03 / 0.04 / 0.07 | 0.04 / 0.09 / 0.21 | 0.04 / 0.09 / 0.21 | 0.03 / 0.12 / 0.48 |
| Static temporal Z-noise (mm) | 0.08 / 0.12 / 0.21 | 0.03 / 0.04 / 0.06 | 0.05 / 0.08 / 0.16 | 0.05 / 0.08 / 0.16 | 0.07 / 0.12 / 0.32 |
| Legacy dynamic calibration accuracy, 1σ (mm)² | 1.000 | 0.500 | 0.600 | 0.600 | 1.250 |
| Legacy static calibration accuracy, 1σ (mm)² | 0.500 | 0.250 | 0.300 | 0.300 | 0.900 |
| Current relative distance accuracy, dynamic | 2.75‰ | 1.60‰ | 2.50‰ | 2.50‰ | 2.00‰ |
| Current relative distance accuracy, static | 2.00‰ | 1.35‰ | 1.75‰ | 1.75‰ | 1.75‰ |
| Max object or camera speed, dynamic | [40 m/s][graf] | [40 m/s][graf] | [40 m/s][graf] | [40 m/s][mp] | [40 m/s][large] |
| [Dynamic 3D exposure][pxc] | 10–100 ms | 10–100 ms | 10–100 ms | 10–100 ms | 10–100 ms³ |
| [Independent RGB exposure][pxc] | 0.32–100 ms | 0.32–100 ms | 0.32–100 ms | N/A | N/A |
| Minimum total scanning time | 60 ms | 60 ms | 60 ms | 60 ms | 60 ms |
| Maximum dynamic frame rate | 20 fps | 20 fps | 20 fps | 20 fps | 20 fps |
| Maximum dynamic depth resolution | 1680 × 1200 | 1680 × 1200 | 1680 × 1200 | 1680 × 1200 | 1680 × 1200 |
| **Dimensions (mm)⁴** | 319 × 68 × 85 | 439 × 68 × 85 | 439 × 68 × 85 | A 428 × 68 × 86<br>B 426 × 68 × 90 | A 628 × 68 × 86<br>B 626 × 68 × 90 |
| Weight (g) | 1,000 | 1,050 | 1,050 | A 1,050<br>B 1,400 | A 1,150<br>B 1,500 |
| Optical baseline (mm) | 230 | 350 | 350 | 350 | 550 |
| **Camera power draw (W)** | NF | NF | NF | NF | NF |
| [Power supply][hw] | PoE or 24 V DC | PoE or 24 V DC | PoE or 24 V DC | PoE or 24 V DC | PoE or 24 V DC |
| [Interface][hw] | 1 Gb Ethernet | 1 Gb Ethernet | 1 Gb Ethernet | 1 Gb Ethernet | 1 Gb Ethernet |
| GigE Vision | Yes | Yes | Yes | Yes | Yes |
| [Hardware trigger in/out][hw] | Yes | Yes | Yes | Yes | Yes |
| [Software trigger and free-run][pxc] | Yes | Yes | Yes | Yes | Yes |
| [PTP clock synchronization][fw] | Yes | Yes | Yes | Yes | Yes |
| Environmental rating | IP65 | IP65 | IP65 | IP65 | IP65 |
| **Graftek Red USD, Dec 19, 2026** | [$16,317.00](https://graftek.com/product/motioncam-3d-color-splus/) | [$17,083.50](https://graftek.com/product/motioncam-3d-color-m/) | [$17,566.50](https://graftek.com/product/motioncam-3d-color-mplus/) | N/A | N/A |
| **Graftek Blue USD, Dec 19, 2026** | [$16,852.50](https://graftek.com/product/motioncam-3d-color-s-blue/) | [$19,404.00](https://graftek.com/product/motioncam-3d-color-m-blue/) | [$19,425.00](https://graftek.com/product/motioncam-3d-color-m-blue-2/) | N/A | N/A |
| **Non-color USD, Dec 19, 2026** | N/A | N/A | N/A | [NF, quote only](https://machinevisionstore.com/catalog/details/23312) | [NF, quote only](https://machinevisionstore.com/Catalog/details/23314) |
| Manufacturer specifications | [Color S+ tab][spec] | [Red PDF](https://www.photoneo.com/files/dw/dw/devices/datasheet/MotionCam-3D-Color-M%28Red%29-Datasheet-01-2026-v1.0.pdf) · [Blue PDF](https://www.photoneo.com/files/dw/dw/devices/datasheet/MotionCam-3D-Color-M%28Blue%29-Datasheet-01-2026-v1.0.pdf) | [Color M+ tab][spec] | [Jan 2026 PDF](https://www.photoneo.com/files/dw/dw/devices/datasheet/MotionCam-3DMp-Datasheet01-2026-v1.0.pdf) | [Jan 2026 PDF](https://www.photoneo.com/files/dw/dw/devices/datasheet/MotionCam-3DL-Datasheet01-2026-v1.0.pdf) |
| Photoneo scan-volume drawings | R [width](https://docs.photoneo.com/_images/MCCSpR_ScanningVolumeTop1.svg) · [height](https://docs.photoneo.com/_images/MCCSpR_ScanningVolumeSide1.svg)<br>B [width](https://docs.photoneo.com/_images/MCCSpB_ScanningVolumeTop1.svg) · [height](https://docs.photoneo.com/_images/MCCSpB_ScanningVolumeSide1.svg) | R [width](https://docs.photoneo.com/_images/MCCMR_ScanningVolumeTop1.svg) · [height](https://docs.photoneo.com/_images/MCCMR_ScanningVolumeSide1.svg)<br>B [width](https://docs.photoneo.com/_images/MCCMB_ScanningVolumeTop1.svg) · [height](https://docs.photoneo.com/_images/MCCMB_ScanningVolumeSide1.svg) | R [width](https://docs.photoneo.com/_images/MCCMpR_ScanningVolumeTop1.svg) · [height](https://docs.photoneo.com/_images/MCCMpR_ScanningVolumeSide1.svg)<br>B [width](https://docs.photoneo.com/_images/MCCMpB_ScanningVolumeTop1.svg) · [height](https://docs.photoneo.com/_images/MCCMpB_ScanningVolumeSide1.svg) | [width](https://docs.photoneo.com/_images/MCMp_ScanningVolumeTop1.svg) · [height](https://docs.photoneo.com/_images/MCMp_ScanningVolumeSide1.svg) | [width](https://docs.photoneo.com/_images/MCL_ScanningVolumeTop1.svg) · [height](https://docs.photoneo.com/_images/MCL_ScanningVolumeSide1.svg) |
| Legacy calibration sources² | [Aug 2022 PDF](https://atx-robotics.com/wp-content/uploads/2023/03/MotionCam-3D-Color-S-Datasheet-08-2022-1.pdf) | [Aug 2022 PDF](https://atx-robotics.com/wp-content/uploads/2023/03/MotionCam-3D-Color-M-Datasheet-08-2022-1.pdf) | [Dec 2023 PDF](https://www.photoneo.com/files/dw/dw/devices/datasheet/MotionCam-3DColorMp-Datasheet-12-2023.pdf) | [Dec 2023 PDF](https://www.photoneo.com/files/dw/dw/devices/datasheet/MotionCam-3D-Mp-Datasheet-12-2023.pdf) | [Dec 2023 PDF](https://www.photoneo.com/files/dw/dw/devices/datasheet/MotionCam-3D-L-Datasheet-12-2023.pdf) |

### How to read the specifications

1. The Color M Red parameter table gives an optimal height of 444 mm. Its [side drawing](https://docs.photoneo.com/_images/MCCMR_ScanningVolumeSide1.svg) gives 445 mm. Near and far dimensions above come straight from the drawings.
2. The earlier sheets give calibration accuracy at focus in millimeters at 1σ. Treat the figures as historical, with no separate confirmation for current Blue models. Current relative distance accuracy is the 68th percentile of relative errors in the distance between two points at a given depth. Temporal Z-noise measures depth repeatability. These quantities are distinct. Keep calibration, random noise and pose error separate in simulation.
3. The [older L page][large] gives 20 ms acquisition. The Jan 2026 L sheet gives a minimum of 10 ms. The [PhoXi Control manual][pxc] gives the 10–100 ms dynamic exposure range for both families. Total scan time includes processing and transfer. Peak frame rate and maximum resolution are separate limits. Earlier sheets for both M+ models and L specify 20 fps at 0.9 MP and 5 fps at 2 MP. Check the selected hardware and output mode before combining timing assumptions.
4. [Photoneo’s January 2026 design notice](https://www.photoneo.com/downloads/device-resources/) warns of mixed deliveries of the Red housing. Use the updated design for new installations and confirm the delivered revision. The table prioritizes current manufacturer dimensions over older [Graftek catalog][graf] figures.

## 1. Can the camera move on a crane at 0.5 m/s?

**Yes for all five in Camera mode.** The [hardware manual][hw] explicitly allows moving structures and robotic arms. Scanner mode requires a stationary camera and scene. The published 40 m/s limit is 80 times the proposed crane speed. That speed rating alone does not establish the accuracy of a stitched cloud.

The laser sweeps across the scene during acquisition. At a constant 0.5 m/s, the camera travels **5 mm in 10 ms**, **10 mm in 20 ms** and **50 mm in 100 ms**. These are calculated travel distances. Actual point errors depend on motion, timing and reconstruction.

The [Event Map section of the PhoXi Control manual][pxc] describes per-point acquisition times and the risk of geometric distortion. For the hangar trial, use the shortest practical exposure and combine the time for each point with synchronized crane position and orientation. Test the result against the [challenge’s 3 mm coverage criterion](../homework/requirements.md) and a stationary baseline. Validate tracker lock and timing separately using the [project tracking analysis](tracker_in_motion.md).

## 2. Can several cameras work side by side?

**Yes, with coordinated projection when views overlap.**

- **Simultaneous Red and Blue.** [Photoneo’s Vision 2024 demonstration](https://www.photoneo.com/photoneo-at-vision-2024/) used one Color Red and one Color Blue to capture the same scene simultaneously. Distinct wavelengths allowed the two projectors to operate together.
- **Staggered triggering.** For overlapping projections of the same wavelength, use timed PLC outputs or a daisy chain. The [hardware manual][hw] lists a 5–24 V trigger input, selectable rising, falling or both edges, and an acquisition-active output. The [PhoXi Control manual][pxc] covers single-pass and looping chains. A moving platform changes position between exposures, so record each acquisition’s pose.
- **PTP synchronization.** The [firmware release notes][fw] document network clock synchronization and GigE Vision PTP controls added in firmware 1.14.0. The [software manual][pxc] lists a PTP-synchronized acquisition-start timestamp. Clock alignment alone cannot prevent projector interference.

For a two-camera crane head with overlapping views, a Red/Blue pair is a candidate for simultaneous capture. If more cameras overlap, map which projectors share the same surface and schedule conflicting exposures separately.

## 3. Is a ROS driver available and how is it licensed?

**Yes.** Photoneo’s maintained [ROS 2 driver](https://github.com/photoneo-3d/PhoXi-ROS-API) uses the [MIT License](https://github.com/photoneo-3d/PhoXi-ROS-API/blob/main/LICENSE). The README lists Humble, Jazzy, Kilted and newer ROS 2 distributions. It requires PhoXi Control installed and running. The driver exposes point clouds, depth, RGB, confidence and MotionCam Event Maps. Use separate driver instances for multiple cameras.

Photoneo archived its [MIT-licensed ROS 1 driver](https://github.com/photoneo/phoxi_camera) on December 1, 2026. PhoXi Control has separate licensing terms.

## 4. Are engineering models available and how are they licensed?

**Yes.** [Photoneo’s CAD library](https://docs.photoneo.com/docs/3d_sensors/1.18/hardware/devices/CAD_models/cad_models.html) provides STEP, STL and IGS files. The checked ZIP archives include housing and viewing/projection geometry, with mounting and camera origin options.

- **Color S+** — [Red ZIP](https://www.photoneo.com/files/dw/dw/devices/cad/MotionCam-3D-Color-Sp-%28Red%29-env-fov-cones-11-2025.zip) · [Blue ZIP](https://www.photoneo.com/files/dw/dw/devices/cad/MotionCam-3D-Color-Sp-%28Blue%29-env-fov-cones.zip)
- **Color M** — [Red ZIP](https://www.photoneo.com/files/dw/dw/devices/cad/MotionCam-3D-Color-M-%28Red%29-env-fov-cones-11-2025.zip) · [Blue ZIP](https://www.photoneo.com/files/dw/dw/devices/cad/MotionCam-3D-Color-M-%28Blue%29-env-fov-cones.zip)
- **Color M+** — [Red ZIP](https://www.photoneo.com/files/dw/dw/devices/cad/MotionCam-3D-Color-Mp-%28Red%29-env-fov-cones-11-2025.zip) · [Blue ZIP](https://www.photoneo.com/files/dw/dw/devices/cad/MotionCam-3D-Color-Mp-%28Blue%29-env-fov-cones.zip)
- **M+ non-color** — [Gen3 ZIP](https://www.photoneo.com/files/dw/dw/devices/cad/MotionCam-3D-Mp-gen3-env-fov-cones.zip) · [Gen2 ZIP](https://www.photoneo.com/files/dw/dw/devices/cad/MotionCam-3D-Mp-gen2-env-fov-cones.zip)
- **L non-color** — [Gen3 ZIP](https://www.photoneo.com/files/dw/dw/devices/cad/MotionCam-3D-L-gen3-env-fov-cones.zip) · [Gen2 ZIP](https://www.photoneo.com/files/dw/dw/devices/cad/MotionCam-3D-L-gen2-env-fov-cones.zip)

**Standalone CAD license unverified.** Photoneo describes designing mounts, enclosures and robot cells. The archive readmes gave no explicit modification or redistribution license. The ROS repository separately provides [visual and collision STL meshes](https://github.com/photoneo-3d/PhoXi-ROS-API/tree/main/phoxi_camera_description/meshes) in a [package declaring MIT](https://github.com/photoneo-3d/PhoXi-ROS-API/blob/main/phoxi_camera_description/package.xml). Check the exact mesh and housing before use. Do not assume the ROS package license covers the engineering ZIPs.

## Unverified items

- **Actual operating and peak power draw** for all five. The [33.6 W figure][hw] rates the supplied PoE injector.
- **US prices for non-color M+ and L.** Machine Vision Store provides quote requests. Automation Distribution also lists [M+](https://automationdistribution.com/photoneo-motioncam-3d-m-1/) and [L](https://automationdistribution.com/photoneo-motioncam-3d-l/) without public prices.
- **Manufacturer MSRP, listing effective dates and delivered prices.** The date above records when the Graftek pages were checked.
- **Current absolute calibration accuracy in millimeters** for each housing and projector variant. Historical results are labeled in the table.
- **Guaranteed moving accuracy at 0.5 m/s**, including crane vibration, timing, difficult surfaces and registration across passes. The project brief assumes plain matte objects.
- **Interference-free simultaneous projection from three or more units** on the same area. The verified demonstration covers one Red/Blue pair.
- **Guaranteed PTP precision, scheduled exposure timing and end-to-end camera/tracker synchronization** for the intended installation.
- **Redistribution and modification rights for the standalone CAD archives.**

[spec]: https://docs.photoneo.com/docs/3d_sensors/1.18/hardware/devices/Datasheets/datasheets.html
[hw]: https://docs.photoneo.com/docs/3d_sensors/1.18/hardware/devices/Device_manual/3DSensorsUserManual.html
[pxc]: https://docs.photoneo.com/docs/3d_sensors/1.18/software/PXC/PXC_manual.html
[fw]: https://docs.photoneo.com/docs/3d_sensors/1.18/software/FW/FW_RN.html
[graf]: https://graftek.com/product-category/cameras-and-framegrabbers/3d-cameras/photoneo-3d-cameras/motioncam-3d-color/
[mp]: https://www.photoneo.com/products/motioncam-3d-m-plus/
[large]: https://www.photoneo.com/products/motioncam-3d-l/
