"""Fill every [[787_QUALIFYING: <name>]] placeholder in the submission docs from a finished server run.

  python prototype/tools/fill_submission.py --job-dir <folder> [--dry-run] [--pdf]
  python prototype/tools/fill_submission.py --download <job_id> [--server http://34.122.83.14] [--out <folder>] [--dry-run] [--pdf]

<folder> holds the files a web job serves: run_log.json, score.json, and when present collision_log.json, regions.json,
battery_report.json, acceptance.json, job.json (GET /jobs/<id>), cloud.ply (or ply_size.json). Only the standard library is used.
Refuses to fill unless the run qualifies (see check_qualifies). Exit codes: 0 ok, 2 refused, 3 bad input/download.
Docs are rewritten in place only when every field needed by a placeholder found in them was available, unless --allow-gaps.
"""
import argparse
import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PH = re.compile(r"\[\[787_QUALIFYING:\s*([A-Za-z0-9_]+)\s*\]\]")
ROW = re.compile(r"^\|\s*\[\[787_QUALIFYING:\s*([A-Za-z0-9_]+)\s*\]\]\s*\|")  # glossary table row: keep the name beside the value
FILES = ["run_log", "score", "collision_log", "regions", "battery_report", "acceptance", "job"]  # <name>.json
SCAN = ["README.md", "docs", "prototype/web"]  # where placeholders are replaced
SKIP = ("docs/handoff/", "docs/design/", "docs/submission/fill_numbers.md")  # notes that only describe placeholders
TEXT = {".md", ".txt", ".html", ".py", ".json"}


class Gap(Exception):
    """A field a placeholder needs is not in the run files."""


def load_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8-sig")) if p.is_file() else None


def load_run(d: Path, extra: dict | None = None) -> dict:
    run = {n: load_json(d / f"{n}.json") for n in FILES}
    if run["run_log"] is None or run["score"] is None:
        raise FileNotFoundError(f"{d}: run_log.json and score.json are required")
    log = run["run_log"]
    ev = {}
    for e in log:  # last event of each kind wins
        ev[e.get("event")] = e
    run["ev"] = ev
    run["result"] = (ev.get("done") or {}).get("result") or {}
    run["capture"] = ev.get("capture_summary") or {}
    run["dir"] = d
    ply = d / "cloud.ply"
    run["ply_bytes"] = ply.stat().st_size if ply.is_file() else (load_json(d / "ply_size.json") or {}).get("bytes")
    run["extra"] = extra or {}
    return run


def check_qualifies(run: dict) -> list[str]:
    """Reasons the run does not qualify (empty list = qualifies). Missing evidence counts as a reason."""
    why, r, s = [], run["result"], run["score"]
    if not r:
        return ["run_log.json has no 'done' event"]
    job = run["job"]
    if job is None:
        why.append("job.json missing: exit code not verifiable")
    elif job.get("returncode") != 0 or job.get("status") != "done":
        why.append(f"job status {job.get('status')!r}, returncode {job.get('returncode')!r} (need done / 0)")
    if r.get("mission_failed"):
        why.append("mission_failed is true")
    if r.get("failure_reasons"):
        why.append(f"failure_reasons: {r['failure_reasons']}")
    if r.get("partial") or s.get("partial") or run["capture"].get("partial"):
        why.append(f"partial run: {r.get('partial_reasons') or s.get('partial_reasons')}")
    cl = run["collision_log"]
    if cl is None:
        why.append("collision_log.json missing: contact audit did not run")
    else:
        n = (cl.get("summary") or {}).get("n_unplanned")
        if n is None or n != 0:
            why.append(f"unplanned contacts: {n}")
    ok = [r.get("unit_separation", {}).get("ok"), (r.get("ground_separation") or {}).get("ok", True),
          (r.get("separation_verdict") or {}).get("ok", True)]
    if not all(ok):
        why.append(f"separation not ok: unit/ground/verdict = {ok}")
    ac = run["acceptance"]
    if ac is not None and not ac.get("qualifying"):
        why.append(f"acceptance.json says NOT QUALIFYING: {ac.get('reasons')}")
    return why


def need(*keys):
    """Pull a nested value or raise Gap naming the path."""
    def get(o):
        cur = o
        for k in keys:
            if not isinstance(cur, dict) or cur.get(k) is None:
                raise Gap(".".join(map(str, keys)))
            cur = cur[k]
        return cur
    return get


def pct(x):
    return f"{100 * x:.2f}%"


def hm(sec):
    return f"{sec / 3600:.2f} h ({sec / 60:.0f} min)"


# ---- placeholder -> text. Each takes the run dict; raises Gap when a field is missing. ----
def f_run_folder(run):
    return str(run["extra"].get("run_folder") or run["dir"])


def f_mode(run):
    r = run["result"]
    return f"{need('mode')(r)}, sensor {need('sensor_mode')(r)}, pose {need('pose_scenario')(r)}, seed {need('seed')(r)}"


def f_cov3(run):
    return pct(need("coverage_3mm")(run["score"]))


def f_cov100(run):
    return pct(need("coverage_100mm")(run["score"]))


def f_floor(run):
    s = run["score"]
    n, fl = need("n_samples")(s), need("n_floor_contact_samples")(s)
    fc = s.get("floor_crop") or run["result"].get("floor_crop") or {}
    return (f"{n:,} area-weighted surface samples, {fl:,} floor-contact samples, {n - fl:,} included"
            f" (coverage excluding floor contact: 3 mm {pct(need('coverage_3mm_excl_floor_contact')(s))},"
            f" 100 mm {pct(need('coverage_100mm_excl_floor_contact')(s))}); floor crop: {fc.get('floor_crop', 'n/a')}, world frame (z up, floor plane fitted)")


def f_rms(run):
    s = run["score"]
    return (f"{need('rms_point_to_mesh_mm')(s):.2f} mm point-to-mesh over a seeded sample of {need('n_point_to_mesh_samples')(s):,}"
            f" cloud points (sample-to-cloud RMS {need('rms_sample_to_cloud_mm')(s):.2f} mm over surface samples within 100 mm)")


def f_views_captured(run):
    c = run["capture"]
    return f"{need('n_views_captured')(c)} viewpoints ({need('n_captures')(c)} sensor frames)"


def f_views_planned(run):
    c = run["capture"]
    return (f"{need('n_views_planned')(c)} viewpoints ({need('n_views_not_attempted')(c)} not attempted,"
            f" {need('n_views_skipped_collision')(c)} skipped for collision)")


def f_mission_time(run):
    r = run["result"]
    return f"{hm(need('total_time_s')(r))} including {need('serial_overhead_s')(r):.0f} s serial overhead (path {need('path_time_s')(r):.0f} s)"


def f_wall(run):
    return f"{need('wall_time_s')(run['job'] or {}) / 60:.1f} min"


def f_peak_ram(run):
    mb = need("peak_working_set_mb")(run["capture"])
    return f"{mb / 1024:.2f} GiB (process peak working set sampled by run_small)"


def f_registration(run):
    crop = run["result"].get("crop") or {}  # CropReport.report(): registration is None when registration was off
    if "registration" not in crop:
        raise Gap("result.crop.registration")
    reg = crop["registration"]
    if reg is None:
        return "off (no registration or refinement ran)"
    return f"on: {reg.get('blocks')} blocks, {reg.get('refined_sequential')} sequential refined, {reg.get('final_refined')} final refined, {reg.get('failed')} failed"


def f_overlap(run):
    for k in ("overlap_error_mm", "crane_ground_overlap_mm"):
        if k in run["result"]:
            return f"{run['result'][k]} mm"
    raise Gap("result.overlap_error_mm (no run field records crane-to-ground overlap error)")


def f_unplanned(run):
    s = need("summary")(run["collision_log"] or {})
    return (f"{need('n_unplanned')(s)} unplanned ({need('n_planned')(s)} planned) over the full planned path;"
            f" parts audited: sensor head, cable, chassis, wheels, mast; unmodeled: {', '.join(s.get('unmodeled_parts', []))}")


def f_contacts_by_type(run):
    s = need("summary")(run["collision_log"] or {})
    return f"object {need('n_object')(s)}, hangar {need('n_hangar')(s)}, unit-unit {need('n_unit_unit')(s)}"


def f_min_clearance(run):
    st = need("safety_truth")(run["result"])
    return (f"{need('min_head_clearance_m')(st):.3f} m crane head to object mesh (required {need('min_clearance_required_m')(st)} m;"
            f" {need('n_eyes_below_min_clearance')(st)} eyes below; sampled-surface estimate, object mesh only)")


def f_min_sep(run):
    u = need("unit_separation")(run["result"])
    w = need("worst")(u)
    return (f"{need('gap_m')(w):.2f} m envelope gap ({'-'.join(need('units')(w))} at t={need('t')(w):.0f} s;"
            f" required {need('rule', 'gap_m')(u)} m; sampled audit, checks between samples not covered)")


def f_cable(run):
    cl = run["collision_log"] or {}
    st = need("settings")(cl)
    parts = [e for e in cl.get("events", []) if e.get("part") == "crane_cable"]
    return (f"crane_cable audited over the full planned path at step {need('step_m')(st)} m, {need('cable_anchor_m')(st)} m anchor zone skipped;"
            f" {sum(not e.get('planned') for e in parts)} unplanned cable contacts. No worst-margin field is recorded")


def f_ply_size(run):
    if run["ply_bytes"] is None:
        raise Gap("cloud.ply size (download with --with-ply or ply_size.json)")
    return f"{run['ply_bytes']:,} bytes, {need('n_points')(run['score']):,} points"


def f_server_wall(run):
    return f_wall(run)


def f_server_ram(run):
    return f_peak_ram(run)


def f_screenshot(run):
    if not run["extra"].get("screenshot"):
        raise Gap("--screenshot <path> not given")
    return run["extra"]["screenshot"]


def f_battery(run):
    b = run["battery_report"]
    if b is None:
        b = run["result"].get("battery")
    if not b:
        raise Gap("battery_report.json")
    return (f"{b.get('n_over_budget', 'n/a')} units over budget, added time {b.get('added_time_s', 0)} s,"
            f" makespan {b.get('makespan_after_s', 0):.0f} s [E estimates]")


def f_region_table(run):
    rg = need("regions")(run["regions"] or {})
    return "; ".join(f"{k}: {v['covered_3mm_pct']:.1f}% / {v['covered_100mm_pct']:.1f}% ({v['area_m2']:.0f} m2)" for k, v in rg.items())


def f_cloud_points(run):
    return f"{need('n_points')(run['score']):,}"


FIELDS = {
    "run_folder": f_run_folder, "mode": f_mode, "coverage_3mm": f_cov3, "coverage_100mm": f_cov100,
    "floor_denominator": f_floor, "rms_mm": f_rms, "views_captured": f_views_captured, "views_planned": f_views_planned,
    "mission_time": f_mission_time, "wall_time": f_wall, "peak_ram": f_peak_ram, "registration": f_registration,
    "overlap_error": f_overlap, "unplanned_collisions": f_unplanned, "min_clearance": f_min_clearance,
    "min_separation": f_min_sep, "cable_travel": f_cable, "ply_size": f_ply_size, "server_wall_time": f_server_wall,
    "server_peak_ram": f_server_ram, "screenshot": f_screenshot,
    # not in the docs today; ready if a doc adds the placeholder
    "contacts_by_type": f_contacts_by_type, "battery": f_battery, "region_table": f_region_table, "cloud_points": f_cloud_points,
}


def compute(run: dict, names) -> tuple[dict, dict]:
    """(values, gaps) for the placeholder names asked for."""
    vals, gaps = {}, {}
    for n in sorted(names):
        fn = FIELDS.get(n)
        if fn is None:
            gaps[n] = "no mapping for this placeholder name"
            continue
        try:
            vals[n] = fn(run)
        except Gap as g:
            gaps[n] = f"missing field {g}"
    return vals, gaps


def doc_files(root: Path):
    for s in SCAN:
        p = root / s
        files = [p] if p.is_file() else sorted(p.rglob("*")) if p.is_dir() else []
        for f in files:
            rel = f.relative_to(root).as_posix()
            if f.is_file() and f.suffix.lower() in TEXT and not rel.startswith(SKIP) and "__pycache__" not in rel:
                yield f, rel


def scan(root: Path) -> dict:
    """{path: text} for each doc holding at least one placeholder."""
    found = {}
    for f, rel in doc_files(root):
        t = f.read_bytes().decode("utf-8")  # bytes: keep CRLF as is
        if PH.search(t):
            found[f] = t
    return found


def substitute(text: str, vals: dict) -> str:
    out = []
    for line in text.split("\n"):
        m = ROW.match(line)
        if m and m.group(1) in vals:  # glossary row: keep the name, show the value beside it
            line = PH.sub(lambda x: f"{x.group(1)} = {vals[x.group(1)]}" if x.group(1) in vals else x.group(0), line, count=1)
        line = PH.sub(lambda x: vals.get(x.group(1), x.group(0)), line)
        out.append(line)
    return "\n".join(out)


def download(base: str, jid: str, out: Path, with_ply: bool):
    out.mkdir(parents=True, exist_ok=True)
    base = base.rstrip("/")
    if not re.fullmatch(r"[0-9a-f]{8,64}", jid):
        raise ValueError("job id must be hex")

    def get(url, dst):
        with urllib.request.urlopen(url, timeout=60) as r, open(dst, "wb") as f:
            while chunk := r.read(1 << 20):
                f.write(chunk)

    get(f"{base}/jobs/{jid}", out / "job.json")
    missing = []
    for kind, name in (("run_log", "run_log.json"), ("score", "score.json"), ("collision_log", "collision_log.json"),
                       ("regions", "regions.json"), ("acceptance", "acceptance.json"), ("playback", "playback.json")):
        try:
            get(f"{base}/jobs/{jid}/files/{kind}", out / name)
        except Exception as e:  # 404 for an optional file is normal
            missing.append(f"{kind}: {e}")
    try:  # size of the PLY without pulling 3 GB
        rq = urllib.request.Request(f"{base}/jobs/{jid}/files/ply", method="HEAD")
        with urllib.request.urlopen(rq, timeout=60) as r:
            n = r.headers.get("Content-Length")
        if n:
            (out / "ply_size.json").write_text(json.dumps({"bytes": int(n)}), encoding="utf-8")
        if with_ply:
            get(f"{base}/jobs/{jid}/files/ply", out / "cloud.ply")
    except Exception as e:
        missing.append(f"ply: {e}")
    return missing


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--job-dir", type=Path)
    ap.add_argument("--download", metavar="JOB_ID")
    ap.add_argument("--server", default="http://34.122.83.14")
    ap.add_argument("--out", type=Path, help="download folder (default prototype/outputs/server_b787_final_<job>)")
    ap.add_argument("--with-ply", action="store_true", help="also download the full cloud.ply")
    ap.add_argument("--dry-run", action="store_true", help="print the before/after table, write nothing")
    ap.add_argument("--pdf", action="store_true", help="rebuild docs/submission/bom_h_draft.pdf after filling")
    ap.add_argument("--allow-gaps", action="store_true", help="fill what is available even if some placeholders have no field")
    ap.add_argument("--screenshot", help="path text for [[787_QUALIFYING: screenshot]]")
    ap.add_argument("--run-folder", help="text for run_folder (default: the job folder)")
    ap.add_argument("--local-wall-min", type=float, help="local wall time (min); overrides wall_time")
    ap.add_argument("--local-peak-gib", type=float, help="local peak RAM (GiB); overrides peak_ram")
    ap.add_argument("--root", type=Path, default=ROOT, help="repo root holding README.md and docs/ (tests use a temp copy)")
    a = ap.parse_args(argv)
    if bool(a.job_dir) == bool(a.download):
        ap.error("give exactly one of --job-dir or --download")
    d = a.job_dir
    if a.download:
        d = a.out or ROOT / "prototype" / "outputs" / f"server_b787_final_{a.download[:8]}"
        try:
            miss = download(a.server, a.download, d, a.with_ply)
        except Exception as e:
            print(f"download failed: {e}", file=sys.stderr)
            return 3
        for m in miss:
            print(f"not downloaded: {m}")
    try:
        run = load_run(d, {"screenshot": a.screenshot, "run_folder": a.run_folder})
    except (OSError, ValueError) as e:
        print(f"cannot read run files: {e}", file=sys.stderr)
        return 3
    why = check_qualifies(run)
    if why:
        print("REFUSED: run does not qualify, nothing written:")
        for w in why:
            print(f"  - {w}")
        return 2
    if a.local_wall_min is not None:
        FIELDS["wall_time"] = lambda r: f"{a.local_wall_min:.1f} min"
    if a.local_peak_gib is not None:
        FIELDS["peak_ram"] = lambda r: f"{a.local_peak_gib:.2f} GiB"
    docs = scan(a.root)
    names = {m.group(1) for t in docs.values() for m in PH.finditer(t)}
    vals, gaps = compute(run, names)
    print(f"{'placeholder':22} {'files':>5}  value")
    for n in sorted(names):
        print(f"{n:22} {sum(n in t for t in docs.values()):>5}  {vals.get(n) or '<<GAP: ' + gaps[n] + '>>'}")
    print(f"\nfiles with placeholders: {', '.join(f.relative_to(a.root).as_posix() for f in docs) or 'none'}")
    unused = sorted(set(FIELDS) - names)
    print(f"mapped but not used in any doc: {', '.join(unused) or 'none'}")
    if gaps:
        print(f"\nGAPS ({len(gaps)}): " + "; ".join(f"{k} -> {v}" for k, v in gaps.items()))
    if a.dry_run:
        print("\ndry run: nothing written")
        return 0
    if gaps and not a.allow_gaps:
        print("\nNothing written: gaps above. Fix them or rerun with --allow-gaps.")
        return 2
    for f, t in docs.items():
        f.write_bytes(substitute(t, vals).encode("utf-8"))
    left = [f.relative_to(a.root).as_posix() for f, _ in doc_files(a.root) if PH.search(f.read_bytes().decode("utf-8"))]
    print(f"\nwrote {len(docs)} files; placeholders left in: {', '.join(left) or 'none'}")
    if a.pdf:
        r = subprocess.run([sys.executable, str(a.root / "docs" / "submission" / "build_bom_pdf.py")], capture_output=True, text=True)
        print(r.stdout.strip() or r.stderr.strip())
        if r.returncode:
            return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
