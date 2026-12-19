# Sensor error envelope for 3 mm coverage

Status: design research only. No hardware chosen, no submission code. Date: 2026-12-18. Files: this README and `sensors.csv` (25 rows: 5 sensors x 5 distances, with per-field basis and unverified notes).

## Sources

| ID | Document | Used for |
|---|---|---|
| S1 | Zivid 2+ LR110 datasheet rev 1.2 (11/24), https://www.zivid.com/hubfs/Zivid%202+%20LR110%20Datasheet.pdf (pp. 3, 4, 10, 11 read; PDF is image-only, read visually) | FOV, range, resolution, precision, trueness, capture time |
| S2 | Zivid 2+ MR130 datasheet, https://www.zivid.com/hubfs/Zivid%202+%20MR130%20Datasheet.pdf (pp. 3, 4, 11 read) | FOV, range, resolution, precision chart |
| S3 | https://www.zivid.com/zivid-2-plus-lr110 | cross-check: 70-170 cm, 0.44 mm at 110 cm, 109 x 85 cm |
| S4 | Leica RTC360 product specifications 872750-10.25, https://leica-geosystems.com/-/media/files/leicageosystems/products/datasheets/leica-rtc360-ds-872750-1025-en.pdf | range, FOV, spacing setting, noise, accuracy, rate |
| S5 | Livox Mid-360 specs, https://www.livoxtech.com/mid-360/specs | FOV, range, precision, point rate |
| S6 | Ouster OS0 datasheet Rev7 FW 3.1.x, https://data.ouster.io/downloads/datasheets/datasheet-rev7-v3p1-os0.pdf | FOV, range, precision, resolution, point rate |
| S7 | Repo: `docs/design_decision.md`, `docs/homework/methods.md`, `docs/design/layout_review/README.md` | targets, Small/Medium definitions, sample surface 2,128 m2, view-count model |

FARO Focus was not used: the FARO site returned HTTP 429 to every request. Leica stands as the terrestrial-scanner class.

## Verified specifications (manufacturer)

| Sensor | Class | FOV | Working range | Resolution / spacing | Range noise (1 sigma) | Accuracy | Rate |
|---|---|---|---|---|---|---|---|
| Zivid 2+ LR110 | fine, structured light | 1090 x 850 mm @1.1 m (52.9 x 42.5 deg, derived) | 0.7-1.7 m (optimal 0.8-1.4) | 2448 x 2048; 0.44 mm @1.1 m = 4.07e-4 mm per mm | point precision 0.26 mm @1.1 m; local planarity 0.35 mm | global planarity trueness <0.33 mm; dimension trueness <0.35% (70th percentile, 5-50 cm references) | acquisition 15 ms-0.8 s; capture 30 ms-1.0 s |
| Zivid 2+ MR130 | fine, structured light | 790 x 650 mm @1.3 m (33.9 x 28.4 deg, derived) | 0.8-2.7 m (optimal 1.0-1.4 Omni, 1.0-1.6 other) | 2448 x 2048; 0.32 mm @1.3 m = 2.49e-4 mm per mm | Fig 8 chart only (below) | not read | same as LR110 (family table) |
| Leica RTC360 | fine, terrestrial laser scanner | 360 x 300 deg | 0.5-130 m | 3 / 6 / 12 mm selectable @10 m; 18 arcsec angular accuracy | 0.4 mm @10 m, 0.5 mm @20 m (single shot, 89% albedo) | range 1.0 mm + 10 ppm; 3D point 1.9 mm @10 m, 2.9 @20 m, 5.3 @40 m | 2,000,000 pts/s; full dome at 6 mm@10 m plus HDR image <2 min |
| Livox Mid-360 | wide search lidar | 360 x 59 deg (-7 to +52) | 0.1-70 m (40 m @10% refl.) | non-repetitive; no spacing figure | <=2 cm @10 m, <=3 cm @0.2 m | not stated | 200,000 pts/s, 10 Hz |
| Ouster OS0 | wide search lidar | 360 x 90.8 deg | 0.5-75 m (35 m @10% refl.) | 512/1024/2048 columns x 32/64/128 channels | 0.8-4 cm (targets beyond 1 m) | +/-2.5 cm Lambertian | up to 5.24 M pts/s, 10/20 Hz |

## Footprint and native point spacing at the five distances

Zivid footprint comes from the datasheet FOV drawings, scaled linearly (W = 0.9955 z, H = 0.7785 z for LR110; W = 0.61 z, H = 0.506 z for MR130). Cells marked (X) are outside the datasheet working range, so they are extrapolations that the manufacturer does not specify. Lidars: spacing is derived (see assumptions).

| Distance | LR110 footprint (m) | LR110 spacing | MR130 footprint (m) | MR130 spacing | RTC360 spacing (3 / 6 / 12 mm setting) | Mid-360 mean spacing | OS0 spacing (h x v) |
|---|---|---|---|---|---|---|---|
| 0.7 m | 0.70 x 0.55 | 0.29 mm | (X) 0.43 x 0.35 | (X) 0.17 mm | 0.21 / 0.42 / 0.84 mm | 11.8 mm | 2.2 x 8.7 mm |
| 1.0 m | 1.00 x 0.78 | 0.41 mm | 0.61 x 0.51 | 0.25 mm | 0.30 / 0.60 / 1.2 mm | 16.9 mm | 3.1 x 12.4 mm |
| 1.5 m | 1.49 x 1.17 | 0.61 mm | 0.92 x 0.76 | 0.37 mm | 0.45 / 0.90 / 1.8 mm | 25.4 mm | 4.6 x 18.6 mm |
| 2.0 m | (X) 1.99 x 1.56 | (X) 0.81 mm | 1.22 x 1.01 | 0.50 mm | 0.60 / 1.2 / 2.4 mm | 33.8 mm | 6.1 x 24.8 mm |
| 3.0 m | (X) 2.99 x 2.34 | (X) 1.22 mm | (X) 1.83 x 1.52 | (X) 0.75 mm | 0.90 / 1.8 / 3.6 mm | 50.7 mm | 9.2 x 37.1 mm |

Lidar footprints: RTC360 covers a 360 x 300 deg dome per station, so a surface patch depends on incidence (radius d tan 60 deg = 1.2 m at 0.7 m, 5.2 m at 3 m for a 60 deg incidence limit). Mid-360 vertical swath on a wall is 1.40 d. OS0 is 2.03 d.

## Range noise at the five distances (1 sigma, mm)

| Distance | LR110 dark | LR110 750 lux | MR130 dark | MR130 750 lux | RTC360 | Mid-360 | OS0 |
|---|---|---|---|---|---|---|---|
| 0.7 m | 0.10 | 0.16 | (X) | (X) | <=0.4 (assumed) | 20-30 | not specified <1 m |
| 1.0 m | 0.21 | 0.43 | 0.15 | 0.24 | <=0.4 (assumed) | 20-30 | 8-40 |
| 1.5 m | 0.50 | 1.75 | 0.27 | 0.85 | <=0.4 (assumed) | 20-30 | 8-40 |
| 2.0 m | (X) | (X) | 0.55 | 1.8 | <=0.4 (assumed) | 20-30 | 8-40 |
| 3.0 m | (X) | (X) | (X) | (X) | <=0.4 (assumed) | 20-30 | 8-40 |

Zivid values are read off the datasheet point-precision-versus-distance log chart (Fig 8, typical, unfiltered, ambient light 0 and 750 lux). Read error is about +/-15%. The chart agrees with the tabulated 0.26 mm at 1.1 m. Ambient light matters: LR110 noise at 1.5 m rises 3.5x between 0 and 750 lux. A hangar's lighting level is not known, so both columns are carried.

## 3 mm error budget

Assumed scoring rule (confirm against the real scorer): a surface point counts when the nearest output point lies within 3 mm. Nearest distance is d = sqrt(l^2 + n^2), where l is lateral offset to the nearest sample and n is normal error.

| Term | Allocation | Basis |
|---|---|---|
| Point spacing s (lateral) | worst-case l = s/sqrt(2) <= 1.4 mm, so s <= 2.0 mm | square grid worst case; mean offset is about 0.38 s |
| Left for normal error at 2 sigma | sqrt(3^2 - 1.41^2) = 2.65 mm, so total sigma <= 1.32 mm | 2 sigma gives about 95% of points inside |
| Sensor noise, sigma_s | <= 0.8 mm | my allocation |
| Registration, pose, calibration, trueness, sigma_p | <= 1.05 mm (RSS: sqrt(1.32^2 - 0.8^2)) | residual |

Reading the budget:
- Spacing is not the limiting term for any fine sensor in range. The Zivid units stay below 1 mm to 2 m and RTC360 below 2 mm even in its 12 mm setting out to 1.5 m.
- Sensor noise limits Zivid stand-off. Pass at sigma_s <= 0.8 mm: LR110 to about 1.5 m in the dark and about 1.1 m at 750 lux; MR130 to about 2.0 m in the dark and about 1.5 m at 750 lux (0.85 mm, marginal).
- The registration term is only 1.05 mm sigma. The repo's sample noise (5-15 mm per block, 15 mm xy stop noise in `docs/design/layout_review/README.md`) is 5-15x that. Sensor choice cannot recover this, so every layout depends on the separate pose budget.
- Zivid dimension trueness is <0.35% (LR110, 5-50 cm references). That is 1.75 mm on a 0.5 m span and 3.5 mm over a 1 m footprint. If it applies at footprint scale, it consumes most of the sigma_p allocation alone. The datasheet does not validate it beyond 50 cm, so treat it as an open risk.
- Normal incidence is assumed. Noise grows at grazing angles, so the table is best case.

## Search sensors versus final-cloud sensors

| | Search class (Mid-360, OS0) | Fine class (Zivid, RTC360) |
|---|---|---|
| Noise sigma | 8-40 mm | 0.1-1.8 mm (Zivid, in range); <=0.4 mm (RTC360, at 10 m) |
| Against 0.8 mm sensor budget | 10-50x over | pass within the stand-off limits above |
| Spacing at 1 m | 3-17 mm | 0.25-0.41 mm (Zivid), 0.3-1.2 mm (RTC360) |
| Use | find the object, coarse hull, free-space, collision map (needs a few cm) | final cloud scored at 3 mm |

No search-class lidar can supply points that score within 3 mm at any distance in 0.7-3 m. At 1 m its noise alone is 13-27x the whole 3 mm limit (2 sigma = 40-80 mm vs 3 mm; the Mid-360 alone is 40-60 mm). It counts toward finding and planning, not toward coverage. This supports the existing rule in `docs/design_decision.md`.

## Implications for Small and Medium layouts

Layout definitions are taken from `docs/design/layout_review/README.md`: Small = 7 sensors with 4 fine and 2 search; Medium = 13 sensors with about 9 fine and 3 search. Time uses the `docs/homework/methods.md` model: surface 2,128 m2 (sample 787-10), redundancy 1.5, 25% overlap, 0.7 mean incidence factor, 4 s per view per fine sensor (that 4 s is an assumption, not a datasheet value), all fine sensors working in parallel. The view count is N = 2128 x 1.5 / (W x H x 0.75 x 0.7). Time = N x 4 s / fine sensors. The benchmark is 48 minutes, with 30 minutes as a stretch target.

| Fine sensor and stand-off | Views N | Small (4 fine) | Medium (9 fine) | Noise vs 0.8 mm (dark / 750 lux) |
|---|---|---|---|---|
| LR110 @0.7 m | 16,000 | 267 min | 119 min | pass / pass |
| LR110 @1.0 m | 7,850 | 131 min | 58 min | pass / pass |
| LR110 @1.5 m | 3,490 | 58 min | 26 min | pass / fail |
| MR130 @1.0 m | 19,700 | 328 min | 146 min | pass / pass |
| MR130 @1.5 m | 8,760 | 146 min | 65 min | pass / marginal |
| MR130 @2.0 m | 4,930 | 82 min | 37 min | pass / fail |
| Any Zivid @3.0 m | n/a | out of specification | out of specification | not specified |
| RTC360 @1-3 m (static stations) | n/a | noise and spacing pass | noise and spacing pass | scan time per station not stated for the 3 mm setting; 65 s of laser time minimum |

Pass/fail, stated as envelope conditions:

1. A 3 mm final cloud built from search lidars fails in both layouts. It needs fine-class sensors for every surface that is scored.
2. Small (4 fine) fails 48 min for every Zivid configuration in the table (best 58 min, and that only with LR110 at 1.5 m, which needs low ambient light). Small passes only if fine sensors cover a fraction of the surface, or only if the object is smaller than the sample (time scales linearly with area). Whether 80% coverage within 3 mm then holds is not shown by this study.
3. Medium (9 fine) can meet 48 min only with the wide-footprint stand-offs: LR110 at about 1.5 m (26 min) or MR130 at about 2.0 m (37 min). Both also need ambient light near dark to keep sigma_s <= 0.8 mm, so the pass is conditional on lighting. At 1.0 m the LR110 gives 58 min and fails the benchmark. Nothing in the table reaches 30 min except LR110 at 1.5 m, which is conditional on lighting.
4. A fine sensor held at 2-3 m is a stand-off the Zivid family does not support (LR110 stops at 1.7 m, MR130 at 2.7 m). Layouts that need sensors at 3 m on masts or the crane (overhead stand-off is 3-12 m per `methods.md`) must use a terrestrial scanner class, or add a close-range positioner that gets the Zivid to <=1.5-2 m from the surface. A TLS station is static and slower per surface patch, which hurts Small more than Medium.
5. For both layouts, sensor noise and spacing take at most 0.8 mm sigma and 2 mm of the 3 mm. The pose and registration term, which gets 1.05 mm sigma, is where Small and Medium actually fail or pass. Added ground carriers in Medium add pose chains (see `docs/design/pose_budget/`), so Medium's extra parallelism helps time but not the 3 mm term.

## Assumptions

- 3 mm coverage is nearest-point distance, as defined above. The 0.8 / 1.05 / 2.0 mm split is my allocation, not derived from a requirement.
- Zivid footprint is linear in distance (verified at five datasheet points to within 0.5%). Spacing uses the datasheet's spatial resolution slope at full 2448 x 2048 sampling; downsampling would increase it.
- RTC360 spacing is stated by Leica at 10 m only. I scaled by angle (0.3 mrad for the 3 mm setting), which holds if the angular step is constant. Noise below 10 m is assumed no worse than 0.4 mm.
- Mid-360 spacing is the mean for one 0.1 s frame. A non-repetitive pattern fills in with longer dwell. Noise between 0.2 m and 10 m is bracketed at 20-30 mm.
- OS0 vertical spacing assumes evenly spaced beams over 90.8 deg.
- Per-view time of 4 s, 25% overlap, 0.7 incidence factor, 1.5 redundancy come from `methods.md` and are not measured.

## Unverified fields

- MR130: typical point precision, planarity, trueness and per-view capture-time table not read. Only the family capture-time range and Fig 8 chart.
- Zivid noise values are chart-read to +/-15%. No chart exists beyond the working range; no extrapolation made.
- RTC360 noise, 3D accuracy and registration quality below 10 m; scan time for the 3 mm setting; per-station time including HDR imaging.
- Mid-360 angular precision (blank in the page extract) and range accuracy.
- OS0 noise below 1 m; real beam spacing; which channel-count variant a buyer would get.
- Any Zivid or lidar behaviour on aircraft skin (painted, glossy, curved), incidence angles above 0, motion blur, warm-up (Zivid: 10 min) and thermal drift.
- Whether Zivid dimension trueness (<0.35%) applies at footprint scale.
- FARO Focus: not checked (site blocked).

