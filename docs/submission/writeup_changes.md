# Changes to writeup_draft.md from writeup_factcheck.md

Docs only. Nothing was run. Section numbers refer to the write-up.

## Stale or wrong claims (2)
1. **Battery (2.10).** Removed "battery life" from "not yet modeled". Replaced "Battery and charging model: not built" with "model exists (`prototype/battery.py`), not validated". Not checked: whether the run calls it.
2. **Stitch-without-truth test (4.8).** Removed "still to be written". Now cites `test_stitching_ignores_actual_pose` in `tests/test_boundaries.py`. Its body was not read in full.

## Claims not in code
3. **587 of 3,600 views (2.9).** Sentence deleted. No source run was found.
4. **ICP (4.2, 4.2b).** Kept, marked **in progress**. Says no ICP runs today and the stitcher only has a refine hook.
5. **Pose graph (4.3).** Kept, marked **in progress**. Says no global solve exists today.
6. Added a section 4 status paragraph and a "In progress / Planned" label line at the top.

## Reworded to match the code
7. **Section 1.** "An estimator joins the scans" is now "A stitcher places each scan using its pose estimate". "Real range" is now "range". Added: products are class examples, config marks all unselected.
8. **Section 2.** Continuous capture marked simulated; 0.5 m/s cap said to be from config; 37-47 / 170 min said to come from time models with no 787 run. "Planned contact" defined as wheels on floor only.
9. **Section 3.** Added status: pose error is simulated (planned pose plus noise). Tracker, TLS-target and odometry measurement marked **planned**. "Streams at up to 1000 Hz" is now vendor spec [V], not implemented. 0.4 ms limit attributed to `docs/design/tracker_in_motion.md`. 0.2 m/s and NTP rules marked as design rules not in code. Odometry start guess marked planned. Budget: states 1.05 mm as the design figure and the config `budget_total_sigma` as 1.32 mm. One-tracker-one-target marked a design choice.
10. **Section 4.1.** Pose prior reworded as planned pose plus noise.
11. **Section 4.4.** Floor crop: fit uses live TLS returns matching the empty-hangar survey; applied only when the fit succeeds.
12. **Section 4.5.** Runner thins per batch; global streaming downsampler is separate and unused by the runner. 700 M points labelled [E]. Default voxel 1 mm added.

## Kept as is
- AI-tools line: stays a clear **TODO (owner)**, now with text saying what to list.
- Sections 5 and 6 (vendor and price items, not code), BOM totals, triangle-count note.

## Still open (from the fact-check, not changed)
- 0.28% / 0.52% run file and the 34,156 triangle count not re-verified.
- Python 3.12 not confirmed in `requirements.txt`.
- Update section 4 when ICP and the pose graph land.
