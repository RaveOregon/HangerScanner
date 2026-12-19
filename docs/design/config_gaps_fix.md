# Config gaps fix

Fixes the three gaps from `config_report.py` (commit 01ec478, `docs/submission/sensor_config_audit.md`).
Cameras and sensor models are unchanged (the M+ vs S+/M pick is still the owner's).

## 1. Passive targets in the config

Added a `passive_targets` block to `prototype/config/medium_h.json` (layout H) and
`docs/submission/sensor_config_draft.json`. Each item has `count_toward_20: 0`.

| id | kind | BOM row (bom_h_draft.md section 3) | Qty |
|---|---|---|---|
| survey_nests_spheres | TLS / tracker target | Surveyed targets: 1.5 in magnetic nests and spheres | 12 to 24 |
| fiducial_tags | AprilTag-style plate | Printed fiducial tags and mounts | 40 |

Prices are the BOM estimates ([E]), copied into the draft. Positions are still not defined in any config or run log
(playback_export lists this as a gap). The T-Mac 6DoF target stays a sensor row, because it is active.
`config_report.py` now checks each item counts 0 and names a real BOM row (`passive_check`, report key `passive_targets`).

## 2. small.json total_sensors: 8 was wrong, 7 is right

Unit list in `small.json` layout: tls_search 1 + crane_fine 2 + ground_fine 4 = 7.
`ground_bots` (4) are carriers, not sensors. `crane_tracker_candidate` (1) is the optional 6DoF target, so 7 + 1 = 8
is the "if active target counts" figure. The old file had 8 and 9, which counted the target as a sensor in the base case.
The draft (7, 8 with target) already matched the unit list. Changed `total_sensors` 8 -> 7 and
`total_if_active_target_counts` 9 -> 8, and put the sum in the layout note.

## 3. F6 render rate

F6 (docs/homework/requirements.md): low frame rate is allowed; time to full scan must come from real speeds;
check "sim clock independent of render rate".
The only rate setting in the code is `hz` in `playback_export.build_playback` (pose sample rate for playback).
The planner and scorer have no rate or timestep setting; they read capture poses, not frames.
New test `prototype/experiments/test_render_rate.py` exports the same synthetic mission (3 units, no STL) at 2 Hz and 10 Hz and
asserts: end time within 1 ms, capture times and dwell identical, planned paths identical, poses at shared times within 1 mm,
and that the pose count really rose. Passes. Limit: it covers the export path only, not a full mission, and
`integration.py` collision-audit step `dt` was not varied (that file is off limits here).

## Results

- `config_report.py` re-run: `json_vs_draft_agree` true for small and medium_h (small was false before), `flags` empty,
  passive targets counted 0, no missing BOM rows. Output: `prototype/experiments/results/config_report.json`.
- Tests: test_render_rate, test_config_report (4), test_battery_report, tests/test_battery, test_boundaries,
  test_playback_export: 333 passed in the combined run, 0 failed.
- Not run: any b787 mission.