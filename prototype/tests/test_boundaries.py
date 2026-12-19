"""Static rule-boundary and quality checks for the design prototype.

Rebuilt 2026-12-18 after the file was overwritten with a pickle (11:10 PM and again 11:17 PM). Cause found:
prototype/experiments/body_clearance_plan.py calls main(sys.argv[1]) at import time with no __main__ guard; under
`pytest prototype/tests/test_boundaries.py` sys.argv[1] IS this file, so importing that script (test_module_imports)
re-planned the b787 and pickled the result over this file. test_module_imports now never imports a script with
top-level side effects; test_experiment_scripts_have_main_guard reports them instead.

Recovered from the compiled prototype/tests/__pycache__/test_boundaries.cpython-312-pytest-9.2.0.pyc (5:09 PM:
function names, helpers, allowlist, messages), web_hardening_tests.json and the boundary reports (37 tests).
See RECOVERY at the bottom for what could not be recovered.

Rules enforced (AST based, so docstrings and comments that merely describe the rule do not trip them):
  * estimation/, planner/ and the sensed-side planner/search modules never import simcore.
  * the same code never reads object STL paths.
  * actual_pose (simulator truth) is referenced only in simulator/evaluation modules (ALLOWED_ACTUAL_POSE).
  * the web path never passes --no-truth-gate or --no-routing to the runner.
  * no .py file starts with a UTF-8 BOM, and every .py file is text (not a pickle).
  * config/sensor_models.json: every candidate has selected == false.
  * config/small.json (and medium.json) parse.
  * every prototype module imports (scripts with import-time side effects are reported, not imported).
"""
import ast
import importlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PROTO = ROOT / "prototype"
sys.path.insert(0, str(ROOT))

# Modules allowed to touch simulator truth (simulator or evaluation roles).
ALLOWED_ACTUAL_POSE = {
    "prototype/simcore/__init__.py",
    "prototype/sensors/__init__.py",       # simulator-side capture producer
    "prototype/integration.py",            # evaluation / score harness (Simulator, logging of pose error)
    "prototype/run_small.py",              # evaluation driver
    "prototype/streaming.py",              # simulator-side capture stream
    "prototype/experiments/diag_continuous.py",  # truth-side diagnostic: logs estimated-vs-simulator pose error per capture
}
RESTRICTED_PKGS = ("estimation", "planner")
# sensed-side modules outside the two packages: they plan or search from sensed data only
RESTRICTED_MODULES = ("coverage_planner.py", "search_stage.py", "paths.py", "continuous_adapter.py", "floor_crop.py",
                      "search_pipeline.py", "search_scan.py")
WEB = PROTO / "web"
FORBIDDEN_WEB_FLAGS = ("--no-truth-gate", "--no-routing")


def _rel(p):
    return Path(p).relative_to(ROOT).as_posix()


def _py_files(sub):
    return sorted(p for p in (PROTO / sub).rglob("*.py") if "__pycache__" not in p.parts)


def _all_py():
    return sorted(p for p in PROTO.rglob("*.py")
                  if not {"__pycache__", "tests", "outputs"} & set(p.parts))


def _tree(p):
    # utf-8-sig: a BOM is reported by test_no_bom_in_py_files, it must not hide the other checks
    return ast.parse(Path(p).read_text(encoding="utf-8-sig"), filename=str(p))


def _docstring_nodes(tree):
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            body = getattr(node, "body", [])
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                out.add(id(body[0].value))
    return out


def _imported_modules(tree):
    mods = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = ("." * node.level) + (node.module or "")
            mods.append(base)
            mods += [f"{base}.{a.name}" if not base.endswith(".") else f"{base}{a.name}" for a in node.names]
    return mods


def _code_strings(tree):
    doc = _docstring_nodes(tree)
    return [n.value for n in ast.walk(tree)
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in doc]


def _names_used(tree):
    out = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Name):
            out.append(n.id)
        elif isinstance(n, ast.Attribute):
            out.append(n.attr)
        elif isinstance(n, ast.keyword) and n.arg:
            out.append(n.arg)
    return out


def _is_text_py(p):
    b = Path(p).read_bytes()
    return b"\x00" not in b and not b.startswith(b"\x80")


def _import_side_effects(p):
    """Top-level statements that run work at import: calls (other than sys.path edits) or uses of sys.argv,
    outside `if __name__ == "__main__":`. Static only."""
    if not _is_text_py(p):
        return ["not python text"]
    bad = []
    for st in _tree(p).body:
        if isinstance(st, ast.If) and "__main__" in ast.unparse(st.test):
            continue
        if isinstance(st, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        src = ast.unparse(st)
        if "sys.argv" in src:
            bad.append(f"line {st.lineno}: uses sys.argv at import")
            continue
        calls = [n for n in ast.walk(st) if isinstance(n, ast.Call)]
        heavy = [ast.unparse(c.func) for c in calls
                 if ast.unparse(c.func) not in ("sys.path.insert", "sys.path.append", "str", "Path", "float", "int",
                                                "frozenset", "set", "dict", "tuple", "list", "np.array", "np.dtype",
                                                "dataclass", "field", "Path(__file__).resolve", "range", "len",
                                                "math.radians", "math.cos", "math.sin", "math.tan", "math.sqrt",
                                                "math.hypot", "math.degrees", "np.linspace", "np.eye", "np.zeros",
                                                "np.ones", "np.full", "re.compile", "logging.getLogger", "object",
                                                "TypeVar", "namedtuple", "NamedTuple", "os.environ.get")
                 and not ast.unparse(c.func).endswith((".resolve", ".parents", "Path", "__file__"))]
        if heavy and isinstance(st, ast.Expr):
            bad.append(f"line {st.lineno}: top-level call {heavy[0]}")
        elif heavy and any(h.split(".")[0] in ("I", "integration", "main", "run", "trimesh", "open", "np.load")
                           or h in ("main", "run", "open") for h in heavy):
            bad.append(f"line {st.lineno}: top-level work {heavy[0]}")
    return bad


RESTRICTED_FILES = [p for sub in RESTRICTED_PKGS for p in _py_files(sub)] + \
    [PROTO / m for m in RESTRICTED_MODULES if (PROTO / m).exists()]


def test_restricted_packages_exist():
    assert RESTRICTED_FILES, "estimation/planner sources not found"
    assert any("estimation" in p.parts for p in RESTRICTED_FILES) and any("planner" in p.parts for p in RESTRICTED_FILES)


@pytest.mark.parametrize("path", RESTRICTED_FILES, ids=_rel)
def test_no_simcore_import(path):
    bad = [m for m in _imported_modules(_tree(path)) if "simcore" in m.split(".")]
    assert not bad, f"{_rel(path)} imports simcore: {bad}"


@pytest.mark.parametrize("path", RESTRICTED_FILES, ids=_rel)
def test_no_object_stl_access(path):
    tree = _tree(path)
    strings = [s for s in _code_strings(tree) if ".stl" in s.lower() or "object_stl" in s]
    names = [n for n in _names_used(tree) if n == "object_stl" or "stl" in n.lower().split("_")]
    assert not strings and not names, f"{_rel(path)} touches object STL: {strings + names}"


@pytest.mark.parametrize("path", RESTRICTED_FILES, ids=_rel)
def test_no_actual_pose_in_estimation_planner(path):
    tree = _tree(path)
    hits = [n for n in _names_used(tree) if n == "actual_pose"]
    hits += [s for s in _code_strings(tree) if "actual_pose" in s]
    assert not hits, f"{_rel(path)} references actual_pose"


def test_stitching_ignores_actual_pose():
    """stitch_estimated must place points with the estimated pose; a wrong actual_pose must change nothing."""
    import numpy as np
    from types import SimpleNamespace
    from prototype import integration
    pts = np.array([[1.0, 0.0, 0.0], [0.0, 2.0, 0.0], [0.0, 0.0, 3.0]])
    est = np.eye(4)
    est[:3, 3] = [10.0, 0.0, 0.0]
    lie = np.eye(4)
    lie[:3, 3] = [-500.0, 7.0, 9.0]
    cap = SimpleNamespace(sensor_id="s0", points_sensor=pts, pose=est, actual_pose=lie)
    out, _, _ = integration.stitch_estimated([cap], 0.0, None)
    assert np.allclose(np.sort(out, axis=0), np.sort(pts + [10.0, 0.0, 0.0], axis=0))
    cap2 = SimpleNamespace(sensor_id="s0", points_sensor=pts, pose=est)  # no actual_pose attribute at all
    out2, _, _ = integration.stitch_estimated([cap2], 0.0, None)
    assert np.allclose(out, out2)


def test_actual_pose_only_in_allowed_modules():
    offenders = []
    for p in _all_py():
        if _rel(p) in ALLOWED_ACTUAL_POSE or not _is_text_py(p):
            continue
        t = _tree(p)
        if any(n == "actual_pose" for n in _names_used(t)) or any("actual_pose" in s for s in _code_strings(t)):
            offenders.append(_rel(p))
    assert not offenders, f"actual_pose referenced outside allowed modules: {offenders}"


def test_allowed_actual_pose_list_has_no_stale_paths():
    missing = [m for m in ALLOWED_ACTUAL_POSE if not (ROOT / m).exists()]
    assert not missing, f"stale allowlist entries: {missing}"


# ---- web path (added by the web hardening work; exact original names not recoverable)
WEB_TEXT = [p for p in (WEB.rglob("*") if WEB.exists() else [])
            if p.is_file() and p.suffix in (".py", ".html", ".js", ".json") and "tests" not in p.parts
            and "__pycache__" not in p.parts]


@pytest.mark.skipif(not WEB_TEXT, reason="no prototype/web sources")
@pytest.mark.parametrize("path", WEB_TEXT, ids=_rel)
def test_web_path_never_disables_truth_gate_or_routing(path):
    text = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix == ".py":
        tree = _tree(path)
        deny = set()   # a blocklist that names the flags (e.g. FORBIDDEN_FLAGS = (...)) is the guard, not a use
        for st in ast.walk(tree):
            if isinstance(st, ast.Assign) and any(isinstance(t, ast.Name) and any(w in t.id.upper() for w in
                                                  ("FORBID", "BLOCK", "DENY", "REJECT")) for t in st.targets):
                deny |= {id(n) for n in ast.walk(st.value) if isinstance(n, ast.Constant)}
        doc = _docstring_nodes(tree)
        found = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
                 and id(n) not in doc and id(n) not in deny and any(f in n.value for f in FORBIDDEN_WEB_FLAGS)]
        found += [n for n in _names_used(_tree(path)) if n in ("truth_gate", "routing")]
    else:
        found = [f for f in FORBIDDEN_WEB_FLAGS if f in text]
    assert not found, f"{_rel(path)} can disable the truth gate or routing: {found}"


def test_web_default_command_runs_the_gated_runner():
    if not (WEB / "app.py").exists():
        pytest.skip("no prototype/web/app.py")
    app = importlib.import_module("prototype.web.app")
    cmd = " ".join(map(str, getattr(app, "DEFAULT_CMD", [])))
    assert "run_small.py" in cmd and not any(f in cmd for f in FORBIDDEN_WEB_FLAGS)
    block = getattr(app, "FORBIDDEN_FLAGS", None)
    if block is not None:   # the app's own blocklist must name both flags
        assert set(FORBIDDEN_WEB_FLAGS) <= set(block)


# ---- encoding / file integrity
ALL_PY_ANY = sorted(p for p in PROTO.rglob("*.py") if not {"__pycache__", "outputs"} & set(p.parts))


@pytest.mark.parametrize("path", ALL_PY_ANY, ids=_rel)
def test_no_bom_in_py_files(path):
    assert path.read_bytes()[:3] != b"\xef\xbb\xbf", f"{_rel(path)} starts with a UTF-8 BOM"


@pytest.mark.parametrize("path", ALL_PY_ANY, ids=_rel)
def test_py_files_are_text(path):
    assert _is_text_py(path), f"{_rel(path)} is not Python text (pickle/binary?)"


# ---- config
def test_sensor_candidates_not_selected():
    data = json.loads((PROTO / "config" / "sensor_models.json").read_text(encoding="utf-8"))
    sensors = data["sensors"]
    assert sensors, "no candidates"
    selected = [s.get("id") for s in sensors if s.get("selected") is not False]
    assert selected == [], f"candidates marked selected: {selected}"


def test_small_config_parses():
    data = json.loads((PROTO / "config" / "small.json").read_text(encoding="utf-8"))
    assert isinstance(data, dict) and "layout" in data


def test_medium_config_parses():
    p = PROTO / "config" / "medium.json"
    if not p.exists():
        pytest.skip("no medium.json")
    data = json.loads(p.read_text(encoding="utf-8"))
    assert isinstance(data, dict) and "layout" in data


# ---- imports
SCRIPTS = [p for p in _all_py() if "experiments" in p.parts]


@pytest.mark.parametrize("path", SCRIPTS, ids=_rel)
def test_experiment_scripts_have_main_guard(path):
    bad = _import_side_effects(path)
    assert not bad, f"{_rel(path)} runs work at import (put it under if __name__ == '__main__'): {bad}"


IMPORTABLE = [p for p in _all_py() if p.name != "__main__.py"]


@pytest.mark.parametrize("path", IMPORTABLE, ids=_rel)
def test_module_imports(path):
    side = _import_side_effects(path)
    if side:   # never import it: it would run (a b787 plan, a pickle written to sys.argv[1], ...)
        pytest.skip(f"not imported: import-time side effects {side[:1]} (see test_experiment_scripts_have_main_guard)")
    parts = list(path.relative_to(ROOT).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    importlib.import_module(".".join(parts))


RECOVERY = {
    "recovered_from_pyc": ["test_restricted_packages_exist", "test_no_simcore_import", "test_no_object_stl_access",
                           "test_no_actual_pose_in_estimation_planner", "test_actual_pose_only_in_allowed_modules",
                           "test_allowed_actual_pose_list_has_no_stale_paths", "test_sensor_candidates_not_selected",
                           "test_small_config_parses", "test_module_imports"],
    "new_names_for_lost_tests": ["test_web_path_never_disables_truth_gate_or_routing",
                                 "test_web_default_command_runs_the_gated_runner", "test_no_bom_in_py_files",
                                 "test_py_files_are_text", "test_medium_config_parses",
                                 "test_experiment_scripts_have_main_guard"],
    "not_recoverable": "tests added after 5:09 PM (the 37/43-test versions) left no compiled copy; their exact names and "
                       "bodies are unknown. Their reported rules (BOM, web flags) are re-covered by the new names above.",
}
