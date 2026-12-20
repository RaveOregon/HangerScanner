# Repo publish check

Scope: git history of HangerScanner (46 commits, all refs, local only, no remote). Read-only checks. History was not rewritten.

## 1. Secrets (all 46 commits)
Scanned with `git grep -I -i` over every commit for: api key, secret, password, token assignments, AKIA / ghp_ / sk- keys, PEM private keys, ya29 OAuth tokens, gcloud/application_default credentials, email addresses, "invite", `SMALL_WEB_TOKEN`.

| Finding | Where | Verdict |
|---|---|---|
| Token literals, API keys, private keys | none | clean |
| `SMALL_WEB_TOKEN` | `deploy/gcp/startup.sh:28` (commit 3061430 and later), `prototype/web/app.py`, `prototype/web/tests/*`, docs. Only `${TOKEN:+-e SMALL_WEB_TOKEN="$TOKEN"}` and test dummy values; no real value | clean |
| Owner email / HSC invite ID | none. `scripts/fetch_official.py` reads `HSC_ID` and `HSC_EMAIL` from env | clean |
| `...-compute@developer.gserviceaccount.com` | `deploy/gcp/01-setup.ps1:16`, in 16 commits. It uses `$pn` (project number variable); no literal | clean |
| GCP project id (now written as `<your-gcp-project>`), VM IP `34.122.83.14` | `docs/design/gcp_deploy_check.md` (HEAD) | not secret. The IP is the public demo link |
| Commit author | `Ergo <ergo@localhost>` | no personal email |
| gcloud credential files | none tracked | clean |

Note: the live VM has no `SMALL_WEB_TOKEN` in git. If you set one on the VM, keep it out of the repo.

## 2. Gated files
`git log --all --name-only` searched for `data/official`, `Hangar_model`, `b787_10`, `scan.ply`, `sample-bom`: **no matches in any commit.** `data/official/` is in `.gitignore`.
The Docker image on the VM was built from a worktree with `Hangar_model.stl` copied in. That image is not in git. Do not publish it.

## 3. Size
- Loose objects: 888, 13.76 MiB total. No packs.
- Largest blob: 3.75 MB (`assets/models/phoxi_camera/.../PhoXi_M.f.STL`). **No file over 1 MB except the top 4 meshes; nothing near 50 or 100 MB.**
- No `.ply`, `.npz`, `.pkl`, `.venv`, `__pycache__`, `prof.out` or `outputs/` in any commit.

Top 20 blobs (bytes):
3749284 phoxi_camera/PhoXi_M.f.STL; 3736284 phoxi_camera/PhoXi_S.f.STL; 1160484 mir_robot/mir_250_base.stl; 906134 mir_robot/caster_wheel_base.stl; 790942 docs/design/time_model/time_model.csv; 639684 h/ranger_mini_v2_body.stl; 363884 zivid-ros/zivid_3.stl; 300084 h/motioncam_3d_color_m.stl; 291489 results/model_viewer_browser_12_after_orbit.png; 250084 x3 (phoxi collision PhoXi_M.c, PhoXi_S.c, h/hesai_xt32); 232973 demo_shots/c3_crane_demo_t26.0.png; 228544 model_viewer_browser_06; 226084 zivid_2_plus.stl; 225868 model_viewer_browser_03; 225839 model_viewer_browser_13; 222313 demo_shots/c3_crane_demo_t8.0.png; 222184 mir_robot collision mir_250_base.stl; 219889 model_viewer_browser_08.

## 4. .gitignore
Already covered: `.venv/`, `.venv_clean/`, `__pycache__/`, `*.pyc`, `outputs/`, `prototype/outputs/`, `*.ply`, `*.npz`, `*.pkl`, `data/official/`.
Added: `prof.out` (was untracked and unignored), `out/`, `output/`.
Still untracked, not mine to commit: `docs/design/photoneo_motioncam_reference.md`, `docs/design/server_b787_mem_samples.txt`.
Uncommitted edits by other agents: `prototype/integration.py`, `prototype/coverage_planner.py`, two tests. Not touched.

## 5. README vs CLI (`run_small.py --help`)
Checked: `--stl`, `--output-dir`, `--seed`, `--config`, `--mode`, `--max-views`, `--max-rays`, `--planner`, `--mission-time-cap-s`; `score_run.py --cloud --object-stl --out`; collision log name `collision_log.json` (matches `collision_log.FILE_NAME`, written next to `cloud.ply`); web job command line.
All flags exist. Defaults confirmed in `integration.py`: config `prototype/config/small.json`, `--mode continuous`, `--planner coverage`, `--object b787_10`.
Fixed in README.md:
- Defaults line now names `--mode continuous`, `--mode stop_and_go`, `--object b787_10`, and says `--stl` needs `--output-dir` and writes `config_used.json`.
- "Dockerfile has not been built yet" was stale: Cloud Build succeeded (see `docs/design/gcp_deploy_check.md`).
- Added live link http://34.122.83.14/ above section 1.
Not verified: the live link was not opened in this task; no mission run.

## 6. Licensing
Present: `LICENSE` (all rights reserved, judges may clone/run/evaluate), `THIRD_PARTY.md`, `docs/provenance.md`, per-mesh `LICENSE` files in `assets/models/*`.
Consistent: yes. Still unknown:
- psutil license not read (expected BSD-3-Clause).
- Transitive dependencies not audited.
- embreex / Embree license text not read in full (metadata only).
- Per-mesh licenses inside upstream repos not checked beyond top-level LICENSE.
- MiR250 mesh repo (DFKI-NI/mir_robot) is not published by MiR.
- three.js loads from a CDN (needs internet).
Owner choice before going public: "All rights reserved" is not open source. Change `LICENSE` if you want an open license.