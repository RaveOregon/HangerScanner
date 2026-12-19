# Local b787 medium_h run, 2026-12-19 (diagnostic only)

One run, before the Codex NO-GO fixes. **The plan used the truth oracle** (old route_and_gate with _TruthOracle), so these numbers are not a qualifying result. The qualifying 787 runs on the server after steps 1-4.

| Field | Value |
|---|---|
| Code | e04f176 working tree (step 5), config prototype/config/medium_h.json, M+ camera |
| Command | `run_small.py --object b787_10 --mode stop_and_go --seed 11 --config prototype/config/medium_h.json` |
| Scan mode | stop_and_go (pose scenario P1_tls_targets+P2_tracker_stop_and_go) |
| Run + score wall time | 12:26:33 to 12:46:49 (20.3 min); scoring 106.5 s of that |
| Whole process wall time | 5,817.5 s (to 14:03:30), the rest in the post-run collision audit |
| Peak RAM | 3,353 MiB (PeakWorkingSet over the process tree; max sampled working set 3,286 MiB) |
| Coverage | c3 0.606, c100 0.752 (up faces 0.802 / 0.918, down faces 0.317 / 0.536) |
| Captures | 19,083; views planned 8,721, kept 8,235, dropped 486; 1,203 saved by alternatives |
| Path time (modelled) | 93,972 s (about 26 h) |
| Truth safety (score.json) | 3,374 crane eyes, min head clearance 0.309 m, 0 below 0.3 m; 18,054 segments, 0 hit the mesh |
| Unit separation | ok: crane-ground min centre 2.29 m (gap 1.00 m), ground-ground 3.55 m, 0 violation samples |
| cloud.ply | 3.2 GB, never committed (outputs are git-ignored); deleted 14:04 as asked |

## Collision audit (contacts by type): no result

The post-run collision_log audit ran single-core for about 77 minutes on the 26 h trajectory and ended at 14:03:30 without writing anything: no audit file, empty stdout and stderr, exit code not captured by the measuring script. My request to stop it was refused by the permission check, so it was not stopped by me; the cause is unknown. **Unplanned contacts by type are therefore not available for this run.** The small-shape audits are the evidence for contacts until the server run.

Note for the server run: the audit is the long pole (about 4x the mission+score time here). It is not in my files.
