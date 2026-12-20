# Plan-only 787 check (search + planning + frozen-plan truth check, no capture)

Answers "how long does planning take and how many crane views are flown" for one commit without capture, scoring or the collision audit. Runs on its own VM, `hangar-plan`. It never touches `hangar-small`, its `:latest` image or its jobs.

## What it runs

`prototype/experiments/plan_only_787.py` calls `integration.main` with the web job's arguments: `--stl data/official/b787_10.stl --seed 11 --mode continuous --config prototype/config/medium_h.json` (through `run_small.prepare`, as the web job does). `integration.py` is not edited. The capture stage starts by building `integration._CloudSink`; the script replaces that name with a function that raises, so everything before it runs as in the real job: search, plan (coverage planner, routing, probe, separation verdict) and `truth_evaluate`. Stage timers wrap module functions by name (inclusive: `route_and_gate` runs inside `plan`). Output: `plan_summary.json` (planning wall time per stage, crane/ground views flown, rejects by reason, probe time and wall, modelled mission time per unit, truth check, peak RSS) and `run_log.json`.

Limit: stage times are wall-clock on a shared 2-vCPU VM. Two runs at once are fine; three ran out of memory (the 61d3b93 run peaked at 5.7 GB RSS, so run at most two at once on 8 GB, one when the commit has the probe).

## How to run

```
# 1. image for one commit (Cloud Build, tag hangar-plan:<sha>, committed code + the current plan_only_787.py)
.\prototype\experiments\plan_only_build.ps1 -Commit <sha>
# 2. copy the run helper once, then start a run in the background on the VM
gcloud compute scp prototype/experiments/plan_only_run.sh hangar-plan:/home/steve/plan_run.sh --zone=us-central1-a
gcloud compute ssh hangar-plan --zone=us-central1-a --command="bash plan_run.sh <sha>"
# 3. fetch the result (output in /home/steve/plan/m<sha>/ on the VM)
gcloud compute scp hangar-plan:/home/steve/plan/m<sha>/plan_summary.json . --zone=us-central1-a
```

`docker ps` on the VM shows whether the container is still running. The image tag is the commit; rebuilding the same commit overwrites its tag.

## Results (seed 11, medium_h.json, continuous)

| Commit | What | Planning wall | Crane views flown | Ground views | Crane rejected | Modelled mission | Truth check |
|---|---|---|---|---|---|---|---|
| 61d3b93 (52ac86c routing speedup) | VM with 2 runs at once, 3 at the start | 2,841 s (47 min) | 672 | 2,181 | 250 unroutable, 2 stuck | 2,258 s | clean (0 legs, 0 eyes) |
| b3907df (run 6b code) | see note | pending | pending | | | | |
| ccae0dd (master before speedup) | see note | pending | pending | | | | |

61d3b93 stages (s): coverage planner 1,375, route_and_gate 367 (route1 200, probe 14, route2 167), separate_units 735, truth_evaluate 268, search 10. Probe accepted: crane views 165 before the probe, 672 after; probe flight time 1,782 s. Rejects: 249 `exit_B_blocked|unseen_space|UNKNOWN`, 1 `...|OCCUPIED`. Peak RSS 5.7 GB.

Note: b3907df and ccae0dd were started after a first pass with the wrong config (the script defaulted to `small.json`; fixed to `medium_h.json`). The `small.json` numbers (985 crane views, about 1,050 s) are not 787 web-job numbers and are not used. The rows marked pending are filled in `prototype/outputs/plan_only/summary_<sha>.json` when the runs end; ccae0dd was expected to be slow (run 7 was in planning for more than 1 h 46 min).

## Cost and teardown

e2-standard-2 in us-central1: about $0.067/h, plus 30 GB pd-balanced about $0.004/h and an ephemeral external IP about $0.005/h, so about $0.08/h (about $1.9/day). Prices are from memory, not read from the billing page.

```
gcloud compute instances delete hangar-plan --zone=us-central1-a --project=haangerscannerdemo
# optional, remove the plan images (keeps :latest and hangar-small):
gcloud artifacts docker images delete us-central1-docker.pkg.dev/haangerscannerdemo/hangar/hangar-plan:<sha> --delete-tags
```

`gcloud compute instances stop hangar-plan --zone=us-central1-a` pauses VM billing and keeps the disk.
