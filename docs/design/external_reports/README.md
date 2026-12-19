# External reports index

Three saved research reports support the design direction in `docs/design_decision.md`. They were produced by an outside research pass, not by us.

**Evidence caveat.** Most figures are vendor specifications or secondary citations. Times, settle values and layout BOMs are first-order estimates built from those specs. Nothing here was measured on our hardware or in a hangar, and no single claim should be treated as verified until checked against a quote, a datasheet or a test. Each report lists its own caveats and quote-only items.

| Report | File | Covers |
|---|---|---|
| World-frame tracking | `world_frame_tracking.md` | How to register all scans to one world frame at millimetre level in an 80 x 72 x 31 m hangar. |
| Hardware catalog | `hardware_catalog.md` | Sensors, carriers, sensor classes, sensor-only BOMs, and open vendor and organizer questions. |
| Continuous scanning | `continuous_scanning.md` | Continuous vs stop-and-settle scanning, settle times, equations, and Small/Medium/Large time estimates. |

## Main design impacts

- **Pose is the binding constraint.** Only laser-tracker-referenced registration fits the 2 mm p95 budget. UWB, SLAM and AprilTags are cm-class. Orientation error grows with range (0.35 mm at 2 m, 5.2 mm at 30 m), so scan close to the surface.
- **Tracker count drives cost versus time.** A tracker follows one target. Continuous tracking of the crane head and 6 robots needs about 7 trackers; 2 to 4 trackers need stop-and-go. Metrology is estimated at $0.2M to $2.0M.
- **Final cloud comes from structured light.** Zivid 2+ and Photoneo MotionCam-3D class sensors meet 3 mm at practical standoffs. Spinning lidars, RealSense and similar sensors are navigation or search only. Dimension trueness (0.35 to 0.60 %) can use up the 3 mm budget without in-field correction.
- **TLS is useful for search and pose.** Whether its points count in the final cloud is an open organizer question.
- **Scan time depends on the mode.** Continuous constant-velocity scanning with snapshot sensors fits the 30 min target at Small size. The crane is the critical path (estimates: about 11, 43 and 110 min for Small, Medium and Large). Stop-and-go is much slower because crane settle time is long.
- **Sensor-only BOM estimates.** About $134k to $151k (Small, 7 sensors), $218k to $303k (Medium, 13) and $337k to $435k (Large, 19), with several quote-only items.
- **Open questions.** Organizer questions are in `docs/design/gmr_questions.md`.
