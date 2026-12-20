"""Plan-only check of the b787 web job: search + planning + frozen-plan truth check, no capture, no scoring, no audit.

    python prototype/experiments/plan_only_787.py --stl data/official/b787_10.stl --output-dir out
        [--config prototype/config/medium_h.json] [--seed 11] [--mode continuous]

Same pipeline as the web job (run_small.py --stl --seed --config --mode continuous), through integration.main.
integration.py is not edited: the capture stage starts by building integration._CloudSink, so that name is replaced by a
function that raises _StopBeforeCapture. Everything before it (search, plan, separation verdict, truth_evaluate) runs
as in the real job. The stage timers wrap module functions by name; a name a commit lacks is skipped.
Writes <output-dir>/plan_summary.json (also on a failure) and run_log.json (integration writes it).
shortcut: stage times are inclusive (route_and_gate runs inside plan), and a run that raises before the plan has no plan numbers.
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from prototype import coverage_planner, integration, run_small  # noqa: E402


class _StopBeforeCapture(BaseException):
    """Raised where the real run would start capturing."""


def _git_sha():
    for p in ("/app/GIT_SHA", str(Path(__file__).resolve().parents[2] / "GIT_SHA")):
        if Path(p).is_file():
            return Path(p).read_text().strip()
    return None


def _timed(mod, name, stages):
    fn = getattr(mod, name, None)
    if fn is None:
        return

    def w(*a, **k):
        t = time.perf_counter()
        try:
            return fn(*a, **k)
        finally:
            stages[name] = round(stages.get(name, 0.0) + time.perf_counter() - t, 1)
    setattr(mod, name, w)


def _rss_mb():
    try:
        import resource    # Linux only; the image is Linux
        return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
    except ImportError:
        return None


def summarize(log, stages, wall_s, outcome, error, sha, args):
    ev = {}
    for e in log:
        ev.setdefault(e["event"], []).append(e)
    plan = (ev.get("plan") or [None])[-1]
    s = {"commit": sha, "args": vars(args), "outcome": outcome, "error": error,
         "planning_wall_s": round(wall_s, 1), "stage_wall_s": stages,
         "peak_rss_mb": _rss_mb()}
    if plan:
        rt = plan.get("routing") or {}
        cr = rt.get("crane_rejects") or {}
        fin = rt.get("final") or {}
        s.update(
            crane_views_flown=plan["n_crane_views"], ground_views_flown=plan["n_ground_views"],
            views_raw=plan["views_raw"], views_in_routing=rt.get("views_in"), views_routed=rt.get("views_routed"),
            rejected_by_reason=fin.get("rejected_reasons"),
            crane_rejects_n=cr.get("n"), crane_rejects_by_detour_rule_voxel=cr.get("by_detour_rule_voxel"),
            modelled_mission_time_s=plan["full_path_time_s"], unit_time_s=plan.get("unit_time_s"),
            plan_digest=plan.get("plan_digest"))
        pr = next((e for e in ev.get("probe_unseen_lift", [])), None)
        if pr:
            s["probe"] = {k: pr.get(k) for k in ("wall_s", "time_s", "accepted", "views_before", "views_after",
                                                  "crane_before", "crane_after")}
        s["probe_time_s"] = (pr or {}).get("time_s")
        s["separation_ok"] = ((plan.get("unit_separation") or {}).get("verdict") or {}).get("ok")
    te = (ev.get("truth_evaluation") or [None])[-1]
    if te:
        s["truth_check"] = {k: te[k] for k in ("t_first_violation_s", "n_legs", "n_legs_colliding", "n_eyes",
                                                "n_eyes_too_close")}
    return s


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--stl", required=True)
    ap.add_argument("--output-dir", required=True)
    ap.add_argument("--config", default=str(Path(integration.DEFAULT_CONFIG).parent / "medium_h.json"))   # the web job default
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--mode", default="continuous")
    args = ap.parse_args(argv)
    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)
    stages = {}
    for mod, names in ((integration, ("Simulator", "search", "plan", "route_and_gate", "probe_unseen_lift",
                                      "separate_units", "truth_evaluate")),
                       (coverage_planner, ("plan_coverage_views",))):
        for n in names:
            if n != "Simulator":
                _timed(mod, n, stages)
    sim_cls = integration.Simulator

    class _Sim(sim_cls):    # constructor time = loading the meshes
        def __init__(self, *a, **k):
            t = time.perf_counter()
            super().__init__(*a, **k)
            stages["Simulator_init"] = round(time.perf_counter() - t, 1)
    integration.Simulator = _Sim

    def stop(*a, **k):
        raise _StopBeforeCapture()
    integration._CloudSink = stop
    argv2 = run_small.prepare(["--stl", args.stl, "--output-dir", str(out), "--seed", str(args.seed),
                               "--config", args.config, "--mode", args.mode])
    t0, outcome, error = time.perf_counter(), "plan_done", None
    try:
        integration.main(argv2)
    except _StopBeforeCapture:
        pass
    except integration.UnsafeRouteError as e:
        outcome, error = "unsafe_mission_rejected", str(e)[:500]
    except BaseException as e:   # keep the timings of a run that died
        outcome, error = "error", f"{type(e).__name__}: {e}"[:500]
    wall = time.perf_counter() - t0
    log_f = out / "run_log.json"
    log = json.loads(log_f.read_text(encoding="utf-8")) if log_f.is_file() else []
    s = summarize(log, stages, wall, outcome, error, _git_sha(), args)
    (out / "plan_summary.json").write_text(json.dumps(s, indent=1, default=str), encoding="utf-8")
    print(json.dumps(s, indent=1, default=str))
    return 0 if outcome == "plan_done" else 3


if __name__ == "__main__":
    sys.exit(main())
