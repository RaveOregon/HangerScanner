# Canonical Small / Medium / Large layouts (CANDIDATE, NOT SELECTED)

Status: design research, 2026-12-18. No submission code, no hardware selected, nothing simulated. Every layout below is a candidate class mix. Product names appear only as examples of a class, taken from `external_reports/hardware_catalog.md`. Table in machine-readable form: `canonical_layouts.csv`.

Purpose: replace the conflicting Small/Medium/Large definitions in earlier documents with one set for the next model run.

## Canonical table

"Bots" are ground carriers. Every layout also has one crane head, a second carrier type that holds the crane fine sensors and, where present, the safety lidar. Carrier count below is bots + 1 crane head.

| Layout | Total | Role | Count | Carrier | Candidate sensor classes (examples only) | Sensor-only cost (USD) |
|---|---|---|---|---|---|---|
| Small | 7 | Wide TLS / search | 1 | fixed station | TLS (RTC360-class, used) | 38.3k-41.6k |
| Small | | Crane fine | 2 | crane head | structured light, 0.5-1.6 m standoff (MotionCam S+, Zivid MR130 class) | 31.1k-32.1k |
| Small | | Ground fine | 4 | 4 bots, 1 each | close-range structured light (MotionCam M class) | 65.1k-77.6k |
| Small | | Safety lidar / pose unit | 0 | n/a | none | 0 |
| Small | | **Total** | **7** | **4 bots + crane head (5)** | | **134.4k-151.3k** |
| Medium | 13 | TLS / search | 1 | fixed station | TLS (RTC360-class) | 38.3k-41.6k |
| Medium | | Safety lidar | 1 | crane head | spinning lidar (XT32 class) | 3.5k-6.3k |
| Medium | | Tracker / pose unit | 1 | fixed station, tracks crane head | absolute laser tracker (AT960-XR class), 6DoF target extra | 16.9k-74.9k, plus target |
| Medium | | Crane fine | 4 | crane head | as Small crane fine | 62.2k-64.2k |
| Medium | | Ground fine | 6 | 5 bots (one bot carries 2) | as Small ground fine | 97.6k-116.4k |
| Medium | | **Total** | **13** | **5 bots + crane head (6)** | | **218.5k-303.3k + target** |
| Large | 19 | TLS / search | 2 | fixed stations, one per hangar half | 2 TLS, or 1 TLS + 1 budget TLS (BLK360 G2 class) | 76.5k-83.1k |
| Large | | Safety lidar | 1 | crane head | spinning lidar | 3.5k-6.3k |
| Large | | Pose unit | 1 | fixed station, tracks crane head | absolute laser tracker, 6DoF target extra | 16.9k-74.9k, plus target |
| Large | | Crane fine | 6 | crane head | structured light mix, incl. one longer-standoff class | 93.2k-96.3k |
| Large | | Ground fine | 9 | 6 bots (3 carry 2) | close-range structured light mix | 146.4k-174.6k |
| Large | | **Total** | **19** | **6 bots + crane head (7)** | | **336.6k-435.2k + target** |

Sensor-only ranges are the arithmetic of the catalog's low and high distributor/used prices. They exclude: tracker 6DoF targets (quote only), Zivid and Ensenso units (quote only), new-unit TLS prices (a new RTC360 is about $80k, quote required, and raises Small to about $176k-$190k), compute, cabling, mounts and integration labour.

## Carrier cost status

Not selected, not quoted. Bot examples from the catalog: Ranger Mini 3.0 $10.8k-$17.5k, Husky A300 $19k-$29.3k, MiR250 quote only. Bot-only arithmetic, excluding mast/arm, power, compute and safety stop: 4 bots $43k-$117k, 5 bots $54k-$147k, 6 bots $65k-$176k. Crane head: no catalog price; the sample BOM put one at about $38k (`layout_review/README.md`), which is unverified for this design. Crane, facility power and integration labour ($60k-$150k in the sample) are excluded everywhere. Sensor plus bot cost can exceed the $450k design target for Large (sensor high $435k alone, plus target, plus carriers).

## Pose dependency

| Layout | Ground bot pose | Crane head pose | Notes |
|---|---|---|---|
| Small | TLS-anchored, 4 independent pose chains, no per-bot tracker | No tracker or safety lidar; head pose from crane telemetry plus TLS registration | Fewest carriers but crane pose is unmeasured. Highest rigid-offset risk on the crane half |
| Medium | TLS-anchored, 5 chains | Tracker measures head pose; lidar for safety only | 4 crane sensors share one rigid pose. Adds one pose chain per extra bot versus Small |
| Large | TLS-anchored, 6 chains, two TLS for both hangar halves | Tracker as Medium | Most pose chains; two TLS need a shared frame |

Pose error (5-15 mm per block, 15 mm xy bot stop noise in the sample, 1 deg crane heading) is 5-15x the 1.05 mm registration allowance in `sensor_error/README.md`. No layout fixes this by adding sensors. Sensor choice affects at most 0.8 mm sigma plus 2 mm of the 3 mm (`sensor_error`).

## Deviations from the requested definitions

The counts, roles and bot numbers match the requested definitions exactly. These are the places the earlier documents forced a choice:

1. Medium and Large "pose unit" is interpreted as an absolute laser tracker watching the crane head (class from the catalog). A tag camera or on-head IMU/SLAM unit would also fit the class. Not decided.
2. The tracker's active 6DoF target (T-Mac class) is not counted among the 13/19 sensors, per the catalog. If the organizer counts it, Medium would be 14 and Large 20. See organizer questions.
3. Small has no safety lidar and no tracker, so no safety coverage on the crane head. This follows the request; it is a risk, not a recommendation.
4. The catalog's Large budget notes "1 slot spare" against a 20-sensor limit. Canonical Large uses 19 and no spare.
5. The TLS in Small is described as a "wide TLS/search" (also the pose anchor). Medium keeps one TLS, so Small and Medium have the same search coverage and Large doubles it.
6. Bot count equals the request. Fine-sensor multiples per bot (Medium: one bot with 2; Large: three bots with 2) are my allocation to reach the requested ground-fine counts. The request fixes only totals.

## Organizer questions (open, not resolved here)

- **Active targets:** does a tracker's 6DoF target (T-Mac, STS or reflector set) count as a sensor toward the Small 7 / Medium 13 / Large 19 total?
- **Lidar counting:** does a safety lidar count as a sensor toward the limit? Does it count if it is not used for the final cloud? Does a TLS used only for search/pose anchoring count?
- **Spare slots:** may the sensor budget be under-filled, and does a bot's mast or arm counted as a sensor?
- Does the "sensor count" include sensors that are not on the final cloud path (search, safety, tracker)?

These must be answered before cost or count figures are final. Until then Medium and Large are 13 and 19 only if both the safety lidar and the tracker count.

## Comparison with earlier layouts

All earlier layouts are generic compositions, not candidate-class mixes. Fine = crane fine + ground fine.

| Source | Small | Medium | Large |
|---|---|---|---|
| `layout_review/README.md` and `layout_scorecard.csv` | 7: 2 crane fine, 2 ground fine (2 bots), 2 fixed search, 1 spare/tracker (4 fine, 2 search) | 13: 3 crane fine, ~6 ground fine (4 bots), 3 fixed search, 1 tracker/tag (9 fine, 3 search) | 18-20: 5-7 crane fine, 12 ground fine (6 bots), 3-4 search, optional tracker (17-19 fine) |
| `time_model/README.md` | S: 2 search, 3 crane, 2 bots, 2 ground (5 fine) | M: 2 search, 5 crane, 6 bots, 6 ground (11 fine) | L8: 3 search, 7 crane, 6 bots, 8 ground (15 fine); L10: 3, 7, 6, 10 (17 fine) |
| `sensor_error/README.md` | 4 fine, 2 search, taken from layout_review | ~9 fine, 3 search, taken from layout_review | not defined |
| `pose_budget/README.md` | Defined as an object size (up to about 3 m), not a layout | Object size (about 3-15 m), crane added | not defined |
| `external_reports/hardware_catalog.md` BOM | Same as canonical Small | Same as canonical Medium | Same as canonical Large |
| **Canonical (this file)** | 7: 1 TLS, 2 crane fine, 4 ground fine (4 bots), 0 lidar, 0 tracker (6 fine, 1 search) | 13: 1 TLS, 1 lidar, 1 tracker, 4 crane fine, 6 ground fine (5 bots) (10 fine, 1 search) | 19: 2 TLS, 1 lidar, 1 pose, 6 crane fine, 9 ground fine (6 bots) (15 fine, 2 search) |

Main shifts: (a) search units fall from 2-4 fixed units to 1-2 TLS, and the sensor classes change from generic "fixed search" to a TLS that also anchors pose; (b) a safety lidar and a pose unit are now named roles and appear in Medium and Large (the earlier Medium had only an optional tracker); (c) Small gets more fine sensors (6 versus 4-5), and 4 bots (versus 2); (d) Medium has 10 fine (versus 9 in layout_review, 11 in the time model) and 5 bots (4 in layout_review, 6 in time model); (e) Large has 15 fine versus 17-19 in layout_review and 15-17 in the time model.

Implications for earlier results: the time model's fine-view counts and bot-efficiency factor (1 - 0.04 x (bots - 1)) used 2/6/6 bots. With 4/5/6 bots, the ground-efficiency factors become 0.88/0.84/0.80. Time results (S ~142, M ~79, L ~59 min at baseline) are not valid for the canonical layouts and must be rerun. The scorecard ratings are also stale because Small's bot count changed from 2 to 4.

## Open assumptions

1. Active-target and lidar counting (organizer question above). Biggest swing: it changes whether Medium and Large fit their counts.
2. The pose unit measures crane head pose to well under 1 mm at 30-60 m lever arm. The tracker's 6DoF range is unconfirmed (brochure wording differs, 60 m diameter versus radius).
3. TLS in Small can serve as search, global reference and pose anchor at the same time, with accuracy of 1.9 mm at 10 m and 5.3 mm at 40 m (`sensor_error`). It is search-grade at hangar range, not 3 mm fine.
4. Fine sensors can hold 3 mm at the standoffs implied by the time model. A 2.0 m2 view needs about 1.4 m footprint; only certain classes support that and ambient light affects noise.
5. Ground bots can enter free space under the aircraft and clear 0.3 m clearance. The visibility run was partial (19 of 29 cases) and showed ground adds 22.7 pp on the 787 but 0 on compact objects.
6. Per-bot sensor multiples (a bot carrying 2 heads) fit payload, interference and projector crosstalk limits. Unchecked.
7. Prices are distributor, used or list values from the catalog, not quotes. Zivid, Ensenso and the tracker target are quote only.
8. Battery, charging and deconfliction are not modelled.

## Biggest unresolved assumption

Counting rules: whether the safety lidar, TLS search units and the tracker's active target count toward the 7/13/19 limits. The whole canonical structure depends on that ruling, because Medium and Large reach their totals only by counting non-imaging roles. If those roles do not count, Medium and Large each hold fewer imaging sensors than assumed, or the layouts must be redefined.

**Candidate, not selected.** No product, carrier or layout is chosen by this document.
