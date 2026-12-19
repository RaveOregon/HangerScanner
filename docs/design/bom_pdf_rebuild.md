# BOM PDF rebuild after the claims pass

Date: 2026-12-19. Write-up source: `docs/submission/writeup_draft.md` (Codex pass, b60b270).

## What was done
- Ran `.\.venv\Scripts\python.exe docs\submission\build_bom_pdf.py` (defaults: `bom_h_draft.md` + `writeup_draft.md`).
- `bom_h_draft.md` was not edited. No prototype/ code or writeup_draft.md was touched.
- Output: `docs/submission/bom_h_draft.pdf`, 10 pages (same as before): BOM on pages 1-6, write-up on pages 7-10.

## What changed (old PDF vs new PDF, text extracted)
- Pages 1-6 (BOM): text identical on every page.
- Pages 7-10 (write-up): replaced. Page 7 now opens "Layout H on the 787 is NO-GO". Page 10 has the "787 evidence" paragraph: 60.6% / 75.2% reported and marked "not qualifying" (planner used the truth oracle), plus the visible `[[787_QUALIFYING: ...]]` placeholders (coverage_3mm, coverage_100mm, floor_denominator, rms_mm, mission_time, overlap_error).
- Old write-up claims "37-47 min" (pages 7, 9, 10) are gone.

## Checks
- BOM totals on page 5 unchanged: H without computers $366,238-$596,300; with computers $376,238-$622,300.
- Page count 10; every page stream decoded (ASCII85+Flate), so the file opens structurally. Not viewed in a PDF reader.
- Text extraction: "60.6%" appears only once (p.10), next to "not qualifying". No other write-up claim of it.
- Text extraction: "37-47 min" appears once, on BOM page 2 (the tracker row Notes in `bom_h_draft.md`): "about 37-47 min against about 170 min stop-and-go (estimate)". It is labeled estimate but not marked "not qualifying". Left unchanged because the task kept the BOM pages fixed. Owner decision: reword that Notes cell in `bom_h_draft.md`, then rebuild.
- Memory: ~3.9 GB free before the build. Extraction used a small stdlib script in TEMP (no PDF library is installed). Wide Notes cells were not checked by eye.
