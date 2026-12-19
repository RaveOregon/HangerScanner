# BOM PDF build (layout H, candidate)

## Command

```
.\.venv\Scripts\python.exe docs\submission\build_bom_pdf.py
```

Defaults: input `docs/submission/bom_h_draft.md`, write-up `docs/submission/writeup_draft.md` (appended after a page break), output `docs/submission/bom_h_draft.pdf`. `--writeup ""` skips the write-up. Needs `reportlab` (in the repo venv).

## Result

- `bom_h_draft.pdf`: 10 pages, landscape letter, 31,125 bytes.
- Pages 1-6: BOM. Sections 1-9: sensors (now with a Notes column), carriers, structures, compute, totals, premium-item notes, exclusions, assumptions, open items.
- Pages 7-10: system write-up (architecture, scan strategy incl. new "Planned contact" paragraph, pose, registration, Notes-column cost-vs-benefit for TLS, tracker, crane sensors and ground sensors, assumptions, exclusions, AI-tools TODO).
- Text check with pypdf 7.4.2 (installed in TEMP, not in the repo): tables and Notes header found on pages 1-4; "System Write-up" starts on page 7; "Planned contact", T-Mac, S+, M, "Layout H candidate total" all present.

## Changes

- `build_bom_pdf.py`: defaults switched to the H files; appends the write-up; 10-column table widths.
- `bom_h_draft.md`: Notes column added to the section 1 hardware table (TLS, lidar, tracker, T-Mac, crane S+, ground M); section 9 placeholder replaced by a pointer to the appended write-up.
- `writeup_draft.md`: "Planned contact" paragraph in section 2 (wheels on floor only; nothing touches the object by plan).
- Products, prices and totals unchanged. All products still "candidate". Camera model (M+ vs S+/M) not frozen; the ground-sensor note says so.

## Open items

- PDF checked by text only, not by eye. Wide Notes cells may look cramped.
- Section 5 of the write-up is a near copy of BOM section 5 and the new Notes column; they can drift. Update all three together.
- Write-up still has the owner TODO for AI tools (R14), and no full 787 result exists.
- The BOM md status line still says "Built from bom_draft.md" (kept as source history).
- The older `bom_draft.pdf` (two-layout draft) is untouched.