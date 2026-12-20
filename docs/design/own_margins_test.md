# Easing our own safety margins (787, run 9a)

Status 2026-12-20 10:00 EST, written while run 9a runs. Code: `898d8cb` (flags), `f66bf27` (configs), `2baa19f` (run 9a config). Not pushed. Rows marked **measured** come from a plan-only or wing run, **pending** rows are filled when the run ends, **estimated** rows are reasoning only.

Rules (docs/homework/requirements.md R7, R8, R11, R17, F7-F9): no STL or truth poses in planning (disqualification), unplanned contact is a penalty, every contact is logged. They set no clearance, no unit spacing and no rule on unseen space. The knobs below are our own.

## 1. Knobs (medium_h.json, integration.py)

| Knob | Where | Value | Why we set it | Eased value |
|---|---|---|---|---|
| crane min clearance | medium_h.json `crane.min_clearance_m`, read in integration.py `planner_head`, `router_margin`, `grid_space_ok`, `_Sim._too_close` | 0.3 m (+0.267 m skin allowance in the planner) | truth gate asked 0.3 m | 0.05 m (skin allowance stays: cell half-diagonal + audit error) |
| ground min clearance | `ground.head_clearance.min_clearance_m` | 0.3 m | same | 0.05 m |
| ground head margin | `coverage_planner.ground_head_margin_m` | 0.15 m | extra skin | 0.0 (skin allowance stays) |
| route margin | `routing.margin_m` | 0.3 m (router uses max(this, clearance + cell skin)) | leg margin | 0.05 m |
| truth gate | integration.py `truth_evaluate`, call in `_run` (`truth_violation`, exit 3) | any head under min clearance fails the mission | caught near misses | new default-off `truth_gate.contact_only_m` = 0.05: closer is a failure, between 0.05 m and the old limit it is a counted warning (`n_near_miss_warnings`); the simulator stop uses it too |
| unseen-space eye rule | `coverage_planner.unseen_space_rule` (default on, integration.py ~1440) | on | no head in never-seen-free space | off |
| unseen-space legs and probe | `routing.unseen_space_legs` | on | no crane leg through unseen space (878-918 crane views lost on runs 4-5, 250 on run 8) | off (this also ends the probe flight) |
| unknown-top margin | `routing.unknown_top_margins_m` | [1, 2, 4] | lift above unseen tops | [0.3, 1.0] |
| above-top exemption | new default-off `routing.space_exempt_above_top_m` | off | | not used in the eased config |
| unit spacing | `unit_separation.min_center_m`, `gap_m` | 1.0 m, 0.2 m | keep units apart | 0.5 m, 0.05 m |
| second-search step | `second_search.step_m` | 0.1 m (2,401.8 s of run 8's 83.1 min) | shrink unseen space for the unseen-space rule | 1.0 m (the sweep off was also tested) |

Configs: `prototype/config/medium_h_eased.json` (all easings, step 0.1), `medium_h_eased_tls.json` (eased + step 1.0 + tls_in_cloud and ground stations from tls_in_cloud.md, used for run 9a), `eased_tests/{B_margins,U_unseen,E_step1,E_nosweep}.json` (ablations). Generator: `prototype/experiments/make_eased_configs.py`. `medium_h.json` is not edited.

## 2. Wing (wing_x3, plan-only, seed 11, continuous) — measured

| Config | Crane flown | Ground flown | Planned mission time | Rejects | Truth check (legs colliding / eyes too close) |
|---|---|---|---|---|---|
| base (medium_h) | 348 | 67 | 699 s | 51 unroutable | 0 / 0 |
| B margins only | 448 | 93 | 1,112 s | 34 | 0 / 0 |
| U unseen only | 417 | 125 | 786 s | 0 | 0 / 0 |
| E eased, step 0.1 | 526 | 138 | 1,022 s | 0 | 0 / 0 |
| E eased, step 1.0 | **561** | 151 | 1,005 s | 0 | 0 / 0 |
| E eased, sweep off | 215 | 91 | 622 s | 0 | **62 / 60, first at 160 s** |

With the sweep off the crane no longer has a sensed path and flies into the object, so the sweep stays; step 1.0 is safe on the wing and flies more views than 0.1.

## 3. 787 plan-only (VM hangar-plan2, commit f66bf27) — measured

| Config | Crane flown | Ground flown | Planned time | Rejects | Truth check |
|---|---|---|---|---|---|
| run 8 base (61d3b93 plan-only) | 672 | 2,181 | 2,258 s | 250 unroutable | clean |
| E eased, sweep off | 1,186 | 544 | 6,378 s (crane0 only) | 150 | **582 legs colliding, 567 eyes too close, first at 71 s** |
| E eased, step 1.0 | 2,244 | 5,303 | 7,239 s | 160 unroutable | **272 legs colliding, 263 eyes too close, first at 230 s** |
| B margins only (unseen rules on) | 330 | 4,078 | 2,608 s | 1,392 unroutable | 5 legs / 5 eyes, first at 1 s |

Reading: without the sweep the easing flies many more views but through the object (contact threshold 0.05 m), so those views would be penalties and an exit 3. With the sweep on and step 1.0 the crane flies 2,244 views (run 8: 672), but 263 eyes and 272 legs are inside the 0.05 m contact threshold of the true mesh, first at 230 s. Plan-only cannot say how many are real touches; they are the contact risk. Margins alone (B) flew fewer crane views than run 8 (330), so the gain comes from dropping the unseen-space rules, and so does the contact risk. Planning wall for E step 1.0: 5,218 s (87 min).

## 4. Run 9a (full run, config medium_h_eased_tls.json) — measured, stopped before the audit finished

Started 09:33 EST on VM hangar-plan2, image `hangar-plan:2baa19f`. Capture ended at about 11:10 EST; the collision audit was still running at 12:23 and was stopped by the owner's ruling, so no acceptance file, no collision_log and no mission time exist. Files kept: `prototype/outputs/server_b787_run9a/{score.json,run_log.json,config_used.json}`. PLY on the VM disk: 843,212,532 bytes (`/home/steve/run9a/cloud.ply`, not downloaded).

| | Run 9a (eased + TLS) | Run 9b (TLS, normal margins) | Run 8 |
|---|---|---|---|
| c3 / c100 | **31.89% / 75.72%** | 43.45% (c3, from the owner) | 16.55% / 20.56% |
| Captures | 2,466 (60.2 M points) | | 672 crane views |
| Outcome | partial, `execution_stopped` (truth violation at 230 s) | | |
| Truth-side safety (score.json) | 11 crane eyes under 0.05 m (min 0.0 m), 14 segments hit the mesh, `safe=false` | | |
| Plan truth check | 272 legs colliding, 263 eyes too close | | |

Contacts by type from collision_log: not available (audit not finished). Mission time: not available.

**Ruling (owner, 12:3x EST): the eased margins give touches and lower coverage, so they stay off.** Run 9a cannot replace run 9b.

## 5. What plan-only can and cannot show

It shows views flown, planned time and the truth-side check of the frozen plan (legs and eyes against the mesh, contact threshold 0.05 m). It does not fly, so it cannot count contacts of the executed run (collision_log), pose-error effects, or the capture-time simulator stop. Contact risk is estimated from the near-miss distances in `truth_evaluation.events`; the capture-time pose error is about 1.5 mm to a few mm, small against 0.05 m.

## 6. Verdict

**NO-GO for medium_h_eased.json (and medium_h_eased_tls.json) on run 9.** Dropping the unseen-space rules lets the crane fly 2,244 views in the plan, but the true-mesh check finds touches (14 segments hit the mesh, 11 eyes inside 0.05 m) and the run stops at the first violation, so coverage ends lower than the same TLS flags with normal margins (9a c3 31.89% vs 9b 43.45%). The sweep stays on (wing: sweep off gave 62 colliding legs). The flags are default-off in `integration.py` and the configs are kept for reference only. Estimated, not measured: that fewer eased easings (for example step 1.0 alone, not tested) would be safe.

Skipped / unchecked: other small shapes were not run; the audit, contacts by type and mission time of run 9a; test_truth_independence.py passes (3 passed) after the flags.
