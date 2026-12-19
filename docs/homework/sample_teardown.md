# Sample submission teardown (GMR sample, benchmark)

Sources: `data/official/sample-bom.pdf` (7 pages, read with pypdf), PLY header of `data/official/scan.ply`, `docs/assumptions.md`. Official assets were not modified.

**Status: partial.** BOM and write-up extraction is complete. The independent cloud statistics (bounds, spacing, sensor split) and the 3 mm / 100 mm coverage computation were NOT completed; the analysis script produced no output and was stopped on instruction. Every number below marked "published" is from the BOM write-up, not independently verified.

## BOM format
- 7-page PDF, dated 2026-11-20. Columns: Item, Make and model, Qty, Unit price (with low-high range), Extended, Basis (list / estimate / distributor / quote required / secondhand), Source, Notes (justification and price rationale).
- Summary: point estimate $335,595, range $216,156 to $525,546, 31 line items, 19 lines with no public price (77% of value).
- Section subtotals: Ground $249,830; Crane $37,811; Compute and networking $6,884; Safety and calibration $18,070; Integration and fabrication $23,000. These sum to $335,595.
- Excluded: the hangar crane, facility power, transport/duties/tax, and integration labour ($60k-$150k at 400-1,000 h, $150/h). EUR converted at 1.1127 USD (ECB, 2026-11-11). Single-distributor lines carry +/-15%; two search-index prices (Gocator, Zivid LR110) carry +/-20%.

## Hardware groups and key prices
- Ground: Slip Robotics SlipBot $150,000 (about 45% of total, quote required, placeholder); FANUC M-710iC/20L with R-30iB Plus $42,500 (used); Gudel 4 m track $32,000; Zivid 2+ LR110 $13,909; mount $445; cables $323; 3x EG4 48 V 100 Ah $3,597; 3x Victron Quattro $5,556; rack/DC $1,500.
- Crane: LMI Gocator 2490-2 $14,343; Movella MTi-630R IMU $1,990; 2x SICK DL100 $8,128; hoist encoder $900; four-fall reeving kit $12,000; head battery $450.
- Compute: Neousys Nuvo-9160GC $1,750; RTX 2000 Ada $708; RAM/NVMe/NIC $900; 10 GbE switch $1,200; 2x Moxa client $1,326; Moxa AP $1,000.
- Safety/calibration: 2x SICK microScan3 $11,158; FANUC DCS $4,000; wireless e-stop $1,500; 4 e-stops $600; Zivid cal board $412; AprilTag targets $400.
- Integration: deck adapter $8,000; sensor head frame $6,000; electrical $5,000; crane load test $4,000.

## Sensor setup
- Ground: Zivid 2+ LR110 on the arm; about 1.09 x 0.85 m field of view at 1.1 m, 5 MP, 0.26 mm point precision. Arm reach 3.11 m, 4 m track, max 14 views per station from a pose library.
- Crane: Gocator 2490-2 line profiler, 2.0 m line, 1,920 points, 370 Hz, usable range 0.35-1.875 m, hung on a four-fall inverted-pyramid reeving with IMU. Ground stays below 5.3 m; head stays above 6.0 m; 0.25 m clearance from anything not sensed free.
- Shared occupancy map, 15 cm voxels, unknown = occupied.

## Run
- 5.20 h simulated; 54 ground stations, 83 Zivid captures, 13 crane lanes, 159 crane passes, 64 blocks. Budgets: ground 1500 s or 60 stations; crane 14 lanes or 30,000 s. Ground first hit the aircraft at 1011.8 s.
- Excludes wheel wells, nacelle interiors, landing gear.

## Registration
- Per block (station or pass): point-to-plane ICP, pose-uncertainty regularised, robust weight beyond 12 mm, accepted only if RMS drops 10% or more and the correction is within 3 sigma. Online ICP kept 6 of 64 blocks.
- Then a joint adjustment over block-pair overlaps, pose priors, and the floor plane (stations only).
- Merge: crop to hangar interior (2.2 m inside walls, below 18 m), RANSAC floor removal (25 mm), 3 cm voxel grid, statistical outlier filter removed 3,085 points.

## Noise model (published)
- Platform per stop: sigma 15 mm x/y, 2 mm z; 0.2 deg yaw, 0.02 deg roll/pitch.
- Crane per pass (constant): 5 mm x/y, 3 mm z; 0.2 deg roll/pitch, 1.0 deg heading; plus 2 mm sway.

## Reported results vs. our checks
| Figure | Published | Independently checked |
|---|---|---|
| Coverage within 100 mm | 10.9% (all Gocator; Zivid adds 0.0%) | Not completed |
| Coverage within 3 mm | 0.13% | Not completed |
| RMS alignment error | 20.15 mm odometry, 20.13 mm online ICP, 20.76 mm joint (Gocator alone 13.3 to 15.3 mm) | Not completed (needs true sensor poses we do not have) |
| Point count | 297,459 | Header of scan.ply declares 297,459 vertices, properties float x, y, z and uchar sensor (13 bytes/point). Matches. |
| Median spacing | 20 mm | Not completed |

Expected explanations for later: 3 mm coverage is far below 100 mm coverage because pose noise (5-15 mm, 1 deg heading) exceeds 3 mm; the 20 mm spacing matches a 3 cm voxel grid. Alignment error is measured against true poses, so it cannot be reproduced from the PLY alone.

## Hangar triangle-count mismatch
The Environment page states 35,794 triangles. `docs/assumptions.md` records 34,156 read from the binary STL header of `Hangar_model.stl`. We use the STL file as the source of truth and note the mismatch in the submission. (Not re-verified in this pass.)

## Takeaways for our design
- The benchmark is weak (10.9% / 0.13%), so beating it needs surface-accurate registration, not just reach.
- The Zivid ground arm contributed nothing; the sample's biggest cost line (SlipBot, 45%) bought no coverage.
- Ground truth stays in the offline evaluation only, never in autonomy code.
