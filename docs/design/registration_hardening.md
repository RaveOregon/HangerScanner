# Registration hardening (Codex review M1)

Owner files: `prototype/estimation/registration.py`, `prototype/tests/test_registration.py`.

## Changes in registration.py
- Never raises on bad input. Nonfinite points are dropped. A block with a nonfinite pose, bad sigma, too few points, or a failed solve (LinAlgError, ValueError, FloatingPointError) keeps its prior and counts in `n_failed`. A graph failure falls back to the sequential poses (`graph_failed`).
- No graph pairs, no graph correction. A block with zero pairs keeps its sequential pose (a low_overlap block therefore stays at the prior). Floor-only correction runs only with `RegistrationConfig(graph_floor_only=True)` and is logged as `pose_source = "graph_floor_only"`.
- Per-block status: `report["blocks"][i]` has `pose_source` (prior / sequential / graph / graph_floor_only), `reason`, `failed`, `graph_pairs`. Report totals: `n_failed`, `graph_failed`, `n_final_refined`, `n_final_prior`.
- Still batch-local (no global graph). Not changed.

## Tests (prototype/tests/test_registration.py, 11 pass, run alone)
nonfinite points dropped; all-NaN and too-few-point blocks keep prior; nonfinite pose, zero sigma, NaN sigma, missing keys; ICP exception; graph exception; low overlap with no pairs (no correction, and floor-only when enabled); pose_source consistent with returned poses.

## Patches (git apply --check passes on the working tree)
- `prototype/experiments/results/registration_cloudsink_report.patch`: adds a `registration` block (blocks, refined_sequential, final_refined, failed, graph_failed_batches, graph_pairs) to `_CloudSink.report()`.
- `prototype/experiments/results/medium_h_register_on.patch`: sets `cloud_crop.register: true` in `config/medium_h.json`.

## Off / on comparison
Scratch worktree at HEAD with both patches and the new registration.py. Synthetic scene (floor, box, sphere, wall), 12 blocks, 0.5 mm sensor noise, prior pose noise 3 mm / 0.2 deg, 2 mm voxel, true floor plane given. Reference = the same points at true poses. Raw: `prototype/experiments/results/registration_off_on.json`.

| | off | on |
|---|---|---|
| RMS cloud to reference (mm) | 7.55 | 4.90 |
| Coverage within 3 mm (%) | 17.05 | 71.74 |

On: 4 of 12 blocks refined in the sequential pass, 9 of 12 end with a refined pose, 28 graph pairs, 0 failed.

Limits: one seed, one small shape, not b787. RMS includes sensor noise and voxel effects, so it is a relative number only. Truth appears only in the comparison script, not in registration.

Not done: global (cross-batch) graph; b787 run with register on.