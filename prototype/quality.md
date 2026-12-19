# Prototype quality and rule-boundary checks

Test file: `prototype/tests/test_boundaries.py` (static, AST-based; docstrings and comments are ignored so prose describing a rule does not trip it).

## Checks

| Check | Scope |
|---|---|
| No `simcore` import | every `.py` under `prototype/estimation` and `prototype/planner` |
| No object STL access (`.stl` string constants, `*stl*` identifiers) | same |
| No `actual_pose` reference | same |
| `actual_pose` only in allowlisted simulator/evaluation modules | all prototype modules outside `tests/` and `outputs/` |
| Allowlist has no stale paths | `ALLOWED_ACTUAL_POSE` in the test file |
| `selected` is `false` for every candidate, `selection_status == none_selected` | `prototype/config/sensor_models.json` |
| Parses as JSON | `prototype/config/small.json` |
| Every module imports | all prototype modules outside `tests/` and `outputs/` |

Allowlist: `simcore/__init__.py`, `sensors/__init__.py`, `integration.py`, `run_small.py`, `streaming.py`. Adding a module that mentions `actual_pose` requires adding it there deliberately.

Note: the task named `config/sensor_models.json`; the file lives at `prototype/config/sensor_models.json` (no top-level `config/` exists).

## Results (2026-12-18, `.venv\Scripts\python.exe -m pytest prototype/tests -q`)

- `test_boundaries.py`: 20 passed.
- Full prototype suite: 86 passed, 0 failed (13.6 s).

## Violations

None in the final run. One transient failure was seen in an earlier run: `prototype/paths.py`, which is not mine and was being written concurrently, contained literal `\n` sequences at line 167 (`SyntaxError`), failing the import check and the AST scan. It was fixed by its author before the final run. `paths.py` is not in the `actual_pose` allowlist and passes.

## Limits

- Static checks do not catch dynamic access (`getattr(c, "act"+"ual_pose")`, `importlib.import_module(name)`).
- STL check keys on `.stl` strings and `stl` identifier tokens; a path built from config at runtime is not detected.
- `paths.py` and `experiments/` are covered by the `actual_pose` and import checks but not by the estimation/planner restrictions.
