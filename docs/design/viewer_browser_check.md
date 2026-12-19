# Viewer browser check (Rule 16 / FAQ, gap #8)

Headless Edge (swiftshader WebGL) drove `prototype/viewer/index.html` through CDP with `prototype/experiments/edge_layers.py` (new, modelled on `edge_check.py`). Server: `python -m http.server 8765` on the repo root. Both runs used `?run=...&pb=1` and the "Load playback + models" button. One browser at a time; all browsers and the server were closed afterwards. Screenshots (git-ignored): `prototype/outputs/viewer_check/` (`*.png`, plus `demo.json` and `chk.json` with the panel text for each shot).

Two runs, because no single output has everything:

| Run | Has | Lacks |
|---|---|---|
| `prototype/outputs/playback_demo` (synthetic, 52 s) | crane0 + 2 ground tracks that move; collision log | heatmap, regions |
| `prototype/outputs/run_outputs_check/run` (real, 1.2 s) | 4 ground tracks, heatmap (200,000 samples), 6 regions, collisions | crane; poses do not move |

## Screenshots

`demo_t5.0.png`, `demo_t26.0.png`, `demo_t50.0.png` (playback_demo): crane0 at (-1.5, 0, 4.0), then (0, -1.5, 4.0), then (0, 1.5, 3.0). Ground units move too (ground0 (-1.5,-1.5) to (1.5,1.5); ground1 (1.5,1.5) to (-1.5,-0.5)). The panel says CAPTURING (FOV on) at t=5 and t=50, not at t=26. **Poses change over time: yes.** Orange wireframe is the planned path/FOV of the sensor, blue wireframe is the FOV volume of the capturing unit. Collision spheres (red = unplanned, grey = planned) and their text labels fill the view; collisions read 63 unplanned / 4 planned.

`chk_t0.1.png`, `chk_t0.6.png`, `chk_t1.2.png` (run_outputs_check): four grey MiR250 bases around the heatmapped table (red = not covered, per legend). Region table shows TOTAL 5.9 % at 3 mm and 86.4 % at 100 mm. At t=0.6 all four units say CAPTURING and blue FOV pyramids appear. **Poses do not change** (ground0 stays (-1.05,-0.28,1.66) at 0.1, 0.6, 1.2 s); only the capture state does. The real 1.2 s run is a single stop per unit, so it cannot show motion. Collisions: 7 unplanned / 4 planned.

Layer-off shots at the middle time (`*_off_models`, `_off_paths`, `_off_fov`, `_off_fiducials`, `_off_heatmap`, `_off_collisions`): each toggle ran without a page error and changed the image, except as noted below. The bytes of `chk_off_paths` and `chk_off_fiducials` equal `chk_t0.6`, so those two toggles change nothing in the real run (no drawn path beyond the poses; fiducial off-screen, see below).

## What is real, what is a stand-in

| Unit | Shown as | Real product model? |
|---|---|---|
| Ground base (all) | MiR250 mesh, label "(stand-in MiR250)" | Mesh is real (community port, BSD-3), but the product is not the planned AMR. Stand-in. |
| Ground sensor (Photoneo MotionCam-3D) | Orange "NO MODEL: groundN" marker + FOV wireframe | **No.** Panel: "no URDF/mesh in the model pack". |
| Crane sensor (MotionCam) | "NO MODEL" marker, FOV wireframe | **No.** |
| Crane head / bridge / hoist / cable | "NO MODEL: crane0 crane head" marker | **No.** Own design, not drawn. |
| Fiducials (tls0, kind tls_station) | Green marker "(no model)" at (-38, -34, 1) | **No.** Position is 50 m from the scene, so the default framing does not show it. |
| Laser tracker, safety lidar, SMR targets | Not drawn (panel lists them as unmodeled) | **No.** |
| Zivid 2+/3, PhoXi S/M | Only in the "Model test scene", not in these runs | Yes (official), but no run uses them. |

Joints: only MiR250 wheel joints move, derived from travel distance. Sensor URDFs have fixed joints only, so no sensor joint motion exists.

## Findings

1. Rule 16 evidence is partial: paths, FOV-while-capturing, playback and collisions work in a real browser. Real product models show only for the AMR base.
2. The real run does not move. Motion is shown only by the synthetic demo.
3. Fiducials are drawn but off-screen at default framing. Not checked: a zoomed view of the tls0 marker.
4. Collision labels clutter the demo view. Turn Labels off for clean images.
5. Not checked: other orbit angles, sliders by mouse, the `?scene=models` page (covered by `model_viewer_browser_*.png`).
