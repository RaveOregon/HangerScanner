# Git binary check

## .gitattributes
Added at repo root. Marks as `binary`: *.pdf, *.png, *.jpg, *.ply, *.stl, *.STL, *.glb, *.npz, *.npy, *.pkl.
`*.STL` is added because git attribute patterns are case-sensitive and `assets/models/phoxi_camera` has upper-case `.STL` files.

## Blob vs working file
Compared `git cat-file blob HEAD:<path>` bytes with the working file in Python for every tracked file with those extensions.

- Files checked: 64 (includes docs/submission/bom_h_draft.pdf and bom_draft.pdf).
- Files that differ: 0.
- The PDF blob in HEAD (c083894) is byte-identical to the working file. The "LF will be replaced by CRLF" warning did not change the stored bytes.
- `git add --renormalize .` after adding the attributes staged nothing else. No binary needed re-adding. Re-check after renormalize: still 0 differ.

## Light test of f42f88c (report only, no edits to integration.py or coverage_planner.py)
Run one file at a time with the repo .venv Python.

| File | Result |
|---|---|
| prototype/experiments/test_floor_fallback.py | 5 passed, 1 warning |
| prototype/tests/test_boundaries.py | 318 passed, 1 warning |
| prototype/tests/test_integration.py | 63 passed, 1 warning (186 s) |

The warning is a trimesh `pkgutil.find_loader` deprecation. No failures. No b787 runs. Nothing written under prototype/tests.
